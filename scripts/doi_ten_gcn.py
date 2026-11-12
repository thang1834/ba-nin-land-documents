"""Đổi tên PDF hồ sơ quét theo mã GCN — THÍ ĐIỂM (10/11/2026; trang Đổi tên theo mã GCN — ui/api/routers/doi_ten_gcn.py, chưa nối vào Bước 0 / Bước 4).

Người dùng: hồ sơ quét về mang tên số thứ tự / tên sai ("061.pdf") → đặt lại theo số phát hành GCN ("CI540241.pdf"), có nhật ký.
Mỗi PDF nằm NGAY trong thư mục là một hồ sơ quét gộp (GCN + đơn + giấy tờ khác): không tách file, không vào thư mục con, không sửa nội
dung.

Đọc mã (doc_ma_pdf): dựng trang 1 (không ra mã thì trang 2) cạnh dài CANH px → may_chu/goi_y_ma.doc_ma (RapidOCR bỏ phiếu đa biến thể,
offline) → cắt ảnh quanh dòng mã (kq['khung']) cho người so bằng mắt. Đo 10/11/2026 trên 62 PDF quét thật (GCN mẫu 2009, trang quét A3
mở đôi, ~6 s/file): mã đề xuất đúng 61/62; ca sai lại là ca "chắc" 4/4 phiếu — chữ I mất chân đọc thành L ("CI 540198" → "CL 540198"),
3 ca cùng kiểu khác được bắt là nhiều ứng viên. Người dùng chốt 10/11/2026: RapidOCR vẫn là máy đọc CHÍNH (mã đề xuất luôn là mã
RapidOCR), LLM tắt sẵn, chỉ bật để so sánh. Hai lớp chặn:
- doi_chieu_llm (tùy chọn): gửi RIÊNG ảnh cắt dòng mã (chỉ có số sê-ri, không có tên / CCCD) cho LLM đọc lại (ocr/llm_ocr.transcribe,
  1–2 s/ảnh; 6/6 ca thử đọc đúng, kể cả ca RapidOCR sai). Hai máy đọc trùng → chắc; khác → cần kiểm, ghi chú nêu mã LLM đọc.
- tien_to_le: chữ đầu mã chỉ gặp MỘT lần trong thư mục trong khi chữ đầu khác gặp ≥ TIEN_TO_PHO_BIEN lần → cần kiểm (bắt "CL" giữa
  57 "CI" khi không có LLM).
Đổi tên (doi_ten): os.rename trong cùng thư mục, KHÔNG ghi đè (đích đã có → bỏ qua, ghi lý do); tên mới <Mã>.pdf, bật Nối -GCN vào tên
thì <Mã>-GCN.pdf; nhiều file cùng mã mà file nào cũng chắc → một file giữ tên, các file còn lại chuyển vào thư mục con _trung thành
<Mã> (2).pdf… (_xu_ly_trung); MỖI LẦN bấm Đổi tên ghi một file nhật ký riêng nhat_ky_doi_ten_<ngày>_<giờ>.xlsx ngay trong thư mục (mỗi file một dòng:
tên cũ → tên mới, mã, nguồn mã, máy đọc gì). Kết quả đọc nhớ ở data/_he_thong/doi_ten/<băm đường dẫn>.json theo (tên, cỡ, mtime) kèm
thời gian đọc: mở lại trang không OCR lại, cuối trang có nhật ký đọc mã (nhat_ky_doc). Đọc song song (doc_thu_muc song_song=k) bằng k tiến
trình con; cau_hinh_may / goi_y_song_song cho trang gợi ý số luồng đọc theo CPU và RAM của máy — k không quá toa_do.tien_trinh_toi_da
(10/11/2026: CPU nửa số luồng CPU, không để đọc chiếm hết CPU; GPU config.RAPIDOCR_GPU_TIEN_TRINH, mỗi tiến trình ~1 GB bộ nhớ GPU; 11/11/2026 DirectML — gói phát hành đọc bằng GPU)."""

import base64
import contextlib
import hashlib
import io
import json
import os
import pickle
import re
import struct
import sys
import tempfile
import time
from collections import Counter
from concurrent.futures import BrokenExecutor, ProcessPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path

import openpyxl
from openpyxl.styles import Font, PatternFill

import config
from may_chu import goi_y_ma
from ocr import toa_do
from quy_chu import ten_may

TIEN_TO_NHAT_KY = 'nhat_ky_doi_ten'       # mỗi lần bấm Đổi tên một file <tiền tố>_<ngày>_<giờ>.xlsx trong thư mục
SHEET = 'NHAT KY'
COT = ['Thời điểm', 'Máy', 'Tên cũ', 'Tên mới', 'Mã GCN', 'Nguồn mã', 'Máy đọc', 'Kết quả']
SO_TRANG_THU = 2                    # bìa GCN thường ở trang 1; người quét lật mặt trong trước thì ở trang 2
CANH = 2800                         # cạnh dài ảnh trang dựng từ PDF: trang quét A3 mở đôi (bìa ở nửa phải) cần gấp đôi 1.400 px của bìa A4
TIEN_TO_PHO_BIEN = 3
RAM_MOI_TIEN_TRINH_GB = 0.6         # đo 10/11/2026: mỗi tiến trình đọc (RapidOCR + trang 2.800 px) đỉnh ~565 MB
RAM_DU_TRU_GB = 1.5                 # chừa cho Windows, trình duyệt, giao diện khi tính số luồng đọc tối đa
SO_FILE_DO_TOC_DO = 10              # lượt đọc từ chừng này file trở lên mới được ghi vào số đo tốc độ của máy (toc_do.json)
# Gợi ý số luồng đọc: mỗi NHÂN THẬT của CPU một luồng đọc, mỗi luồng đọc 1 luồng onnxruntime — cho tới khi chính máy đang chạy có số đo
# của ít nhất hai mức luồng thì gợi ý theo mức nhanh nhất đã đo (goi_y_song_song). Số đo gốc của quy tắc "mỗi nhân thật một luồng đọc":
# Đo 10/11/2026 trên Ryzen 9 5900HS (8 nhân / 16 luồng), 16–48 file, giây/file: 1 tiến trình (onnxruntime tự chọn luồng) 4,88;
# 2 × 8 luồng 5,33; 4 × 4 5,46; 4 × 2 5,13; 8 × 2 4,94; 8 × 1 4,32 (nhanh nhất, +13 %); 16 × 1 4,72 — một tiến trình đã dùng gần hết CPU
# nên song song chỉ lợi ít, và chỉ khi tổng số luồng onnxruntime không vượt số nhân thật.
MA_RE = re.compile(r'([A-ZĐ]{1,2})\s*(\d{6}|\d{8})')
_MA_TRONG_CAU_RE = re.compile(r'(?<![A-ZĐ0-9])([A-ZĐ]{1,2})\s?(\d{6}|\d{8})(?!\d)')     # mã trong câu trả lời của LLM: không cắt từ dãy 7 / 9 chữ số
PROMPT_MA = ('Ảnh là số phát hành (số sê-ri) in trên bìa Giấy chứng nhận quyền sử dụng đất của Việt Nam: 1–2 chữ cái in hoa rồi 6 hoặc '
             '8 chữ số. Chép lại đúng từng ký tự nhìn thấy, chỉ trả lời mã, không giải thích.')
TEN_LY_DO = {**goi_y_ma.TEN_LY_DO, 'trang_noi_dung': 'Hai trang đầu không thấy bìa GCN có mã',
             'khong_doc_duoc': 'Không đọc được mã ở hai trang đầu', 'pdf_loi': 'Không mở được file PDF',
             'llm_khac': 'Model OCR đọc khác', 'tien_to_le': 'Chữ đầu mã chỉ gặp một lần trong thư mục — kiểm lại'}
THU_MUC_TRUNG = '_trung'                # hồ sơ trùng mã chuyển vào thư mục con này (người dùng chốt 10/11/2026)
TEN_TINH_TRANG = {'chua_doc': 'Chưa đọc', 'da_dung': 'Đã đúng tên', 'chac': 'Chắc', 'can_kiem': 'Cần kiểm', 'khong_ma': 'Chưa có mã',
                  'sua_tay': 'Sửa tay', 'ma_sai': 'Mã gõ sai dạng', 'trung': 'Trùng tên mới',
                  'trung_chuyen': f'Trùng mã — chuyển vào {THU_MUC_TRUNG}'}
DOI_DUOC = ('chac', 'can_kiem', 'sua_tay', 'trung_chuyen')   # tình trạng được phép đổi tên (cần kiểm: khi người dùng tick)


def chuan_ma(s):
    """'ci540241' / ' CI 540241 ' → 'CI 540241'; không đúng dạng mã GCN (1–2 chữ cái + 6 hoặc 8 chữ số) → ''."""
    m = MA_RE.fullmatch(config.nfc(s).upper())
    return f'{m[1]} {m[2]}' if m else ''


def ten_theo_ma(ma, gcn=False):
    """'CI 540241' → 'CI540241.pdf'; gcn=True (công tắc Nối -GCN vào tên trên trang) → 'CI540241-GCN.pdf' — đúng cú pháp <Mã>-GCN.pdf
    của ocr/ingest.NAME_RE. Người dùng chốt 10/11/2026 sau khi thử: mặc định KHÔNG nối, ai muốn thì bật."""
    return ma.replace(' ', '') + ('-GCN.pdf' if gcn else '.pdf')


def ds_pdf(thu_muc):
    """PDF nằm ngay trong thư mục (không vào thư mục con), xếp tên kiểu tự nhiên ("9.pdf" trước "10.pdf")."""
    khoa = lambda p: [int(x) if x.isdigit() else x.lower() for x in re.split(r'(\d+)', p.name)]
    return sorted((p for p in Path(thu_muc).iterdir() if p.is_file() and p.suffix.lower() == '.pdf'), key=khoa)


# ---------------------------------------------------------------- bộ nhớ kết quả đọc
def thu_muc_gan_nhat(moi=None):
    """Thư mục dùng lần trước trên máy này (trang điền sẵn sau F5); moi: ghi thư mục vừa dùng."""
    f = config.HE_THONG_DIR / 'doi_ten' / 'gan_nhat.txt'
    if moi is None:
        try:
            return f.read_text(encoding='utf-8').strip()
        except OSError:
            return ''
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(str(moi), encoding='utf-8')
    return str(moi)


def tep_kho_nho(thu_muc):
    khoa = hashlib.sha1(os.path.normcase(str(Path(thu_muc).resolve())).encode('utf-8')).hexdigest()[:16]
    return config.HE_THONG_DIR / 'doi_ten' / f'{khoa}.json'


def doc_kho_nho(thu_muc):
    """{tên file: mục đã đọc}; chưa có / file hỏng → {}."""
    try:
        d = json.loads(tep_kho_nho(thu_muc).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}
    return d if isinstance(d, dict) else {}


def _luu_kho_nho(thu_muc, kho):
    f = tep_kho_nho(thu_muc)
    f.parent.mkdir(parents=True, exist_ok=True)
    tam = f.with_name(f'{f.name}.{os.getpid()}.tmp')
    tam.write_text(json.dumps(kho, ensure_ascii=False), encoding='utf-8')
    os.replace(tam, f)


def doc_lai_tu_dau(thu_muc):
    """Bỏ dấu (cỡ, mtime) của mọi mục trong bộ nhớ của thư mục → mọi file thành Chưa đọc, lần Đọc mã sau đọc lại cả thư mục (thử số
    luồng đọc song song khác, đo lại thời gian). Mã người dùng đã duyệt khi đổi tên ('chot') được giữ và chép sang kết quả đọc mới.
    → số mục đã bỏ dấu."""
    kho = doc_kho_nho(thu_muc)
    for muc in kho.values():
        muc.pop('dau', None)
    if kho:
        _luu_kho_nho(thu_muc, kho)
    return len(kho)


def _dau(p):
    st = p.stat()
    return [st.st_size, st.st_mtime_ns]


def _con_dung(p, muc):
    return bool(muc) and muc.get('dau') == _dau(p)


# ---------------------------------------------------------------- đọc mã
def _anh_ma(img, khung):
    """JPEG cắt quanh dòng mã (khung 0–1 của doc_ma) để người xem so bằng mắt và để gửi LLM; không có khung → cả trang thu nhỏ."""
    w, h = img.size
    if khung:
        x0, y0, x1, y1 = khung
        dx, dy = (x1 - x0) * 0.25, (y1 - y0) * 0.6
        a = img.crop((int(max(0, x0 - dx) * w), int(max(0, y0 - dy) * h), int(min(1, x1 + dx) * w), int(min(1, y1 + dy) * h)))
        a.thumbnail((640, 200))
    else:
        a = img.copy()
        a.thumbnail((900, 900))
    ra = io.BytesIO()
    a.save(ra, 'JPEG', quality=85)
    return ra.getvalue()


def doc_ma_pdf(pdf, luong=None):
    """Mã GCN của một PDF → {'ma', 'can_kiem', 'ly_do', 'ung_vien', 'phieu', 'trang', 'khung', 'anh' (bytes JPEG)}: trang đầu tiên
    trong SO_TRANG_THU trang đầu đọc ra mã; không trang nào ra → kết quả của trang 1 (ma None). PDF không mở được → 'pdf_loi'."""
    import pypdfium2 as pdfium
    try:
        with config.KHOA_PDFIUM:                        # pypdfium2 không an toàn đa luồng: trang Đổi tên đọc trong tiến trình giao diện (11/11/2026)
            doc = pdfium.PdfDocument(str(pdf))
    except Exception:                                   # pdfium ném PdfiumError / lỗi riêng theo bản — file hỏng, có mật khẩu
        return {'ma': None, 'can_kiem': True, 'ly_do': 'pdf_loi', 'ung_vien': [], 'phieu': {}, 'trang': None, 'khung': None, 'anh': b''}
    try:
        dau = None
        for trang in range(min(SO_TRANG_THU, len(doc))):
            with config.KHOA_PDFIUM:
                w, h = doc[trang].get_size()
                img = doc[trang].render(scale=CANH / max(w, h, 1.0)).to_pil().convert('RGB')
            kq = goi_y_ma.doc_ma(img, luong)
            kq = {**kq, 'trang': trang + 1, 'khung': kq.get('khung'), 'anh': _anh_ma(img, kq.get('khung'))}
            if kq['ma']:
                return kq
            dau = dau or kq
        return dau or {'ma': None, 'can_kiem': True, 'ly_do': 'pdf_loi', 'ung_vien': [], 'phieu': {}, 'trang': None, 'khung': None, 'anh': b''}
    finally:
        doc.close()


def doi_chieu_llm(anh, transcribe=None):
    """Ảnh cắt dòng mã (bytes JPEG) → mã LLM đọc ('CI 540198'), '' khi LLM trả lời nhưng không ra dạng mã, None khi LLM không trả lời
    (mất kết nối, hết hạn mức…)."""
    if transcribe is None:
        from ocr import llm_ocr
        transcribe = llm_ocr.transcribe
    fd, tam = tempfile.mkstemp(suffix='.jpg')
    try:
        with os.fdopen(fd, 'wb') as f:
            f.write(anh)
        text, _ = transcribe(tam, prompt=PROMPT_MA)
    finally:
        if os.path.exists(tam):
            os.remove(tam)
    if text is None:
        return None
    m = _MA_TRONG_CAU_RE.search(config.nfc(text).upper())
    return f'{m[1]} {m[2]}' if m else ''


def so_nhan_that():
    """Số nhân thật của CPU (không tính luồng ảo; CPU có nhân lớn / nhân nhỏ thì đếm cả hai loại) — Windows:
    GetLogicalProcessorInformationEx(RelationProcessorCore), mỗi mục một nhân. Không đọc được / hệ điều hành khác → None."""
    if sys.platform != 'win32':
        return None
    try:
        import ctypes
        ham = ctypes.windll.kernel32.GetLogicalProcessorInformationEx
        can = ctypes.c_ulong(0)
        ham(0, None, ctypes.byref(can))                  # 0 = RelationProcessorCore; lần gọi đầu chỉ để lấy cỡ vùng đệm
        if not can.value:
            return None
        bo = ctypes.create_string_buffer(can.value)
        if not ham(0, bo, ctypes.byref(can)):
            return None
        n, i = 0, 0
        while i + 8 <= can.value:
            quan_he, co = struct.unpack_from('II', bo.raw, i)          # DWORD Relationship, DWORD Size của từng mục
            if co <= 0:
                break
            n += quan_he == 0
            i += co
        return n or None
    except (OSError, AttributeError, struct.error):
        return None


def cau_hinh_may():
    """Cấu hình của CHÍNH MÁY ĐANG CHẠY cho gợi ý đọc song song (đọc lại mỗi lần gọi): {'cpu': tên CPU | '', 'nhan': số nhân thật |
    None, 'luong': số luồng CPU (os.cpu_count), 'ram_gb': RAM tổng | None, 'ram_trong_gb': RAM đang trống | None}. Windows: tên CPU
    từ registry, nhân thật từ so_nhan_that, RAM từ GlobalMemoryStatusEx (không cần psutil)."""
    ten, tong, trong = '', None, None
    if sys.platform == 'win32':
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r'HARDWARE\DESCRIPTION\System\CentralProcessor\0') as khoa:
                ten = ' '.join(str(winreg.QueryValueEx(khoa, 'ProcessorNameString')[0]).split())
        except OSError:
            pass
        try:
            import ctypes

            class BoNho(ctypes.Structure):
                _fields_ = [('dwLength', ctypes.c_ulong), ('dwMemoryLoad', ctypes.c_ulong)] + [
                    (t, ctypes.c_ulonglong) for t in ('ullTotalPhys', 'ullAvailPhys', 'ullTotalPageFile', 'ullAvailPageFile',
                                                     'ullTotalVirtual', 'ullAvailVirtual', 'ullAvailExtendedVirtual')]
            bn = BoNho()
            bn.dwLength = ctypes.sizeof(bn)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(bn)):
                tong, trong = bn.ullTotalPhys / 2**30, bn.ullAvailPhys / 2**30
        except (OSError, AttributeError):
            pass
    else:
        try:
            trang = os.sysconf('SC_PAGE_SIZE')
            tong, trong = os.sysconf('SC_PHYS_PAGES') * trang / 2**30, os.sysconf('SC_AVPHYS_PAGES') * trang / 2**30
        except (ValueError, OSError, AttributeError):
            pass
    return {'cpu': ten, 'nhan': so_nhan_that(), 'luong': os.cpu_count() or 1, 'ram_gb': tong and round(tong, 1),
            'ram_trong_gb': trong and round(trong, 1)}


def _nhan_uoc(may):
    """Số nhân thật dùng để tính: đọc được thì lấy, không thì ước nửa số luồng CPU (CPU chia đôi luồng), ít nhất 1."""
    return max(1, may.get('nhan') or may['luong'] // 2)


# ---------------------------------------------------------------- tốc độ đọc đo thật trên máy này
def _tep_toc_do():
    # toc_do.json cũ đo khi mỗi luồng đọc dùng (nhân thật ÷ số luồng đọc) luồng onnxruntime — không so được với cách mới (mỗi luồng đọc
    # một nhân, 10/11/2026) nên đổi tên file: máy đo lại từ đầu. Đọc bằng GPU (11/11/2026) nhanh gấp mấy lần CPU: số đo riêng một file,
    # cài / gỡ bộ đọc GPU thì gợi ý theo đúng số đo của máy đọc đang dùng
    return config.HE_THONG_DIR / 'doi_ten' / ('toc_do_gpu.json' if toa_do.co_gpu() else 'toc_do_mot_nhan.json')


def doc_toc_do():
    """Số đo tốc độ đọc của CHÍNH MÁY NÀY, cộng dồn qua các lượt đọc: {số luồng đọc (int): {'file': số file, 'giay': tổng giây thực}};
    chưa có / file hỏng → {}. data/_he_thong không theo mã nguồn / không theo gói nên mỗi máy tự có số đo của mình."""
    try:
        d = json.loads(_tep_toc_do().read_text(encoding='utf-8'))
        return {int(k): {'file': int(v['file']), 'giay': float(v['giay'])} for k, v in d.items() if int(v['file']) > 0 and float(v['giay']) > 0}
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        return {}


def ghi_toc_do(so_luong, so_file, giay):
    """Cộng một lượt đọc (so_luong luồng đọc, so_file file, giay giây thực) vào số đo của máy; lượt dưới SO_FILE_DO_TOC_DO file không
    ghi (thời gian khởi động tiến trình đọc chiếm phần lớn)."""
    if so_file < SO_FILE_DO_TOC_DO or giay <= 0:
        return
    d = doc_toc_do()
    cu = d.get(int(so_luong), {'file': 0, 'giay': 0.0})
    d[int(so_luong)] = {'file': cu['file'] + int(so_file), 'giay': round(cu['giay'] + float(giay), 1)}
    f = _tep_toc_do()
    f.parent.mkdir(parents=True, exist_ok=True)
    tam = f.with_name(f'{f.name}.{os.getpid()}.tmp')
    tam.write_text(json.dumps({str(k): v for k, v in sorted(d.items())}, ensure_ascii=False), encoding='utf-8')
    os.replace(tam, f)


def goi_y_song_song(may, so_file=None, toc_do=None):
    """(gợi ý, tối đa) số luồng đọc song song cho máy `may` (cau_hinh_may). Tối đa: toa_do.tien_trinh_toi_da — CPU: nửa số luồng
    CPU (mỗi luồng đọc ít nhất một luồng CPU, nửa kia để máy còn làm việc khác), GPU (DirectML / CUDA): config.RAPIDOCR_GPU_TIEN_TRINH (~1 GB bộ
    nhớ GPU mỗi luồng đọc); và RAM_MOI_TIEN_TRINH_GB RAM trong phần RAM đang trống (chừa RAM_DU_TRU_GB cho Windows / trình duyệt);
    không quá số file phải đọc. Gợi ý: máy đã có số đo (toc_do — doc_toc_do) của ít nhất HAI mức luồng thì lấy mức nhanh nhất đã đo;
    chưa thì mỗi nhân thật một luồng đọc (_nhan_uoc); không vượt mức tối đa."""
    toi_da = max(1, min(may['luong'], toa_do.tien_trinh_toi_da(may['luong'])))
    if may.get('ram_trong_gb') is not None:
        toi_da = max(1, min(toi_da, int((may['ram_trong_gb'] - RAM_DU_TRU_GB) / RAM_MOI_TIEN_TRINH_GB)))
    if so_file is not None:
        toi_da = max(1, min(toi_da, so_file))
    goi_y = _nhan_uoc(may)
    if toc_do and len(toc_do) >= 2:
        goi_y = min(toc_do, key=lambda k: toc_do[k]['giay'] / toc_do[k]['file'])
    return max(1, min(toi_da, goi_y)), toi_da


_LUONG_TIEN_TRINH = None            # số luồng onnxruntime của tiến trình con đọc song song (đặt trong _khoi_dong_tien_trinh)


@contextlib.contextmanager
def _khong_nap_lai_module_chinh():
    """Tiến trình con kiểu spawn (Windows) nạp lại module __main__ của tiến trình cha theo __file__ / __spec__ — dưới máy chủ giao diện
    __main__ là cả ứng dụng, tức MỖI tiến trình con chạy lại nó (giao diện Streamlit cũ, log 10/11/2026: hàng trăm dòng "missing
    ScriptRunContext"). Hàm
    đọc mã nằm trong module này nên tiến trình con không cần __main__ của cha: giấu __file__ / __spec__ trong lúc tạo tiến trình con."""
    chinh = sys.modules.get('__main__')
    if chinh is None:
        yield
        return
    cu = {k: chinh.__dict__[k] for k in ('__file__', '__spec__') if k in chinh.__dict__}
    chinh.__dict__.pop('__file__', None)
    chinh.__dict__['__spec__'] = None
    try:
        yield
    finally:
        chinh.__dict__.pop('__spec__', None)
        chinh.__dict__.update(cu)


def _khoi_dong_tien_trinh(luong):
    global _LUONG_TIEN_TRINH
    _LUONG_TIEN_TRINH = luong
    try:                                                 # OpenCV trong RapidOCR mặc định cũng mở luồng theo số nhân của máy
        import cv2
        cv2.setNumThreads(int(luong))
    except (ImportError, AttributeError):
        pass


def _doc_trong_tien_trinh(duong_dan):
    """Chạy trong tiến trình con: đọc mã một PDF → (kết quả doc_ma_pdf, số giây)."""
    t0 = time.perf_counter()
    kq = doc_ma_pdf(Path(duong_dan), _LUONG_TIEN_TRINH)
    return kq, time.perf_counter() - t0


def doc_thu_muc(thu_muc, llm=False, tien_do=None, transcribe=None, luong=None, sau=None, song_song=1, thong_ke=None):
    """Đọc mã các PDF chưa có trong bộ nhớ (hoặc đã đổi cỡ / mtime); llm=True: hỏi thêm LLM cho mục có ảnh cắt dòng mã mà chưa hỏi. Ghi
    bộ nhớ sau TỪNG file (ngắt giữa chừng không mất phần đã đọc), kèm thời gian cho nhật ký đọc mã: 'giay' (riêng file đó, RapidOCR),
    'giay_llm' (LLM), 'giay_thuc' (thời gian thực trôi qua tính cho file đó — đọc song song thì nhỏ hơn 'giay'), 'luc' (giờ đọc);
    tien_do(i, n, tên) gọi trước mỗi file đọc lần lượt, sau(i, n, tên, mục) gọi khi một file xong. LLM không trả lời một lần → ngừng
    hỏi LLM cho phần còn lại (không chờ thử lại từng file). song_song > 1: đọc bằng chừng ấy TIẾN TRÌNH con (RapidOCR giữ khóa cả tiến
    trình nên luồng trong một tiến trình không chạy song song được), không quá toa_do.tien_trinh_toi_da (CPU: nửa số luồng CPU; GPU:
    RAPIDOCR_GPU_TIEN_TRINH); tiến trình con không chạy được → phần còn lại đọc lần lượt, thong_ke['song_song_hong'] = True. MỖI LUỒNG
    ĐỌC MỘT LUỒNG onnxruntime (luong, mặc định 1) — kể cả đọc lần lượt — nên song_song chính là số nhân CPU bị chiếm: người dùng
    10/11/2026 báo đồng nghiệp "full 100 % CPU kể cả giảm luồng" (trước đó mỗi tiến trình nhận nhân thật ÷ song_song luồng, đọc lần
    lượt thì onnxruntime tự lấy mọi nhân → giảm số luồng đọc không giảm CPU). Chạy GPU thì CPU còn nhẹ hơn. → (bộ nhớ, số file LLM
    không trả lời)."""
    thu_muc = Path(thu_muc)
    luong = luong or 1
    tep = ds_pdf(thu_muc)
    kho = {t: m for t, m in doc_kho_nho(thu_muc).items() if (thu_muc / t).is_file()}
    can = [p for p in tep if not _con_dung(p, kho.get(p.name)) or (llm and kho[p.name].get('khung') and kho[p.name].get('llm') is None)]
    bat_dau = time.perf_counter()
    dem = {'llm_hong': 0, 'xong': 0, 'moc': bat_dau}

    def muc_moi(p, kq, giay):
        chot = (kho.get(p.name) or {}).get('chot')       # đọc lại (doc_lai_tu_dau): giữ mã người dùng đã duyệt
        return {'dau': _dau(p), **{k: kq[k] for k in ('ma', 'can_kiem', 'ly_do', 'ung_vien', 'phieu', 'trang')},
                'khung': bool(kq['khung']), 'anh': base64.b64encode(kq['anh']).decode('ascii'), 'llm': None,
                'giay': round(giay, 1), 'luc': datetime.now().strftime('%Y-%m-%d %H:%M:%S'), **({'chot': chot} if chot else {})}

    def xong(p, muc):
        """Một file xong phần RapidOCR: hỏi LLM (nếu bật), cộng thời gian thực, ghi bộ nhớ, gọi lại trang."""
        if llm and muc['khung'] and muc['llm'] is None:
            if dem['llm_hong']:
                dem['llm_hong'] += 1
            else:
                t0 = time.perf_counter()
                muc['llm'] = doi_chieu_llm(base64.b64decode(muc['anh']), transcribe)
                muc['giay_llm'] = round(time.perf_counter() - t0, 1)
                dem['llm_hong'] += muc['llm'] is None
        luc = time.perf_counter()
        muc['giay_thuc'] = round(muc.get('giay_thuc', 0) + luc - dem['moc'], 1)
        dem['moc'] = luc
        kho[p.name] = muc
        _luu_kho_nho(thu_muc, kho)
        if sau:
            sau(dem['xong'], len(can), p.name, muc)
        dem['xong'] += 1

    phai_doc = [p for p in can if not _con_dung(p, kho.get(p.name))]
    k = max(1, min(int(song_song or 1), len(phai_doc)))
    da_xong, hong = set(), False
    if k > 1:
        so_luong = cau_hinh_may()['luong']
        k = max(1, min(k, toa_do.tien_trinh_toi_da(so_luong)))
    if k > 1:
        try:
            pool = ProcessPoolExecutor(max_workers=k, initializer=_khoi_dong_tien_trinh, initargs=(luong,))
        except (OSError, ValueError):
            pool, hong = None, True
        if pool is not None:
            try:
                with _khong_nap_lai_module_chinh():      # tiến trình con được tạo dần trong các lần submit đầu
                    viec = {pool.submit(_doc_trong_tien_trinh, str(p)): p for p in phai_doc}
                for f in as_completed(viec):
                    try:
                        kq, giay = f.result()
                    except (BrokenExecutor, OSError, ImportError, pickle.PicklingError):
                        hong = True                      # tiến trình con không chạy được: phần còn lại đọc lần lượt bên dưới
                        break
                    xong(viec[f], muc_moi(viec[f], kq, giay))      # OSError ở đây là lỗi GHI kho nhớ (đĩa đầy…): ném ra, không đổ cho tiến trình con (11/11/2026)
                    da_xong.add(viec[f].name)
            except (BrokenExecutor, OSError, ImportError, pickle.PicklingError):
                hong = True                              # lỗi ngay lúc submit (tiến trình con không khởi động được)
            finally:
                pool.shutdown(wait=False, cancel_futures=True)
    for p in can:
        if p.name in da_xong:
            continue
        if tien_do:
            tien_do(dem['xong'], len(can), p.name)
        muc = kho.get(p.name)
        if not _con_dung(p, muc):
            t0 = time.perf_counter()
            kq = doc_ma_pdf(p, luong)
            muc = muc_moi(p, kq, time.perf_counter() - t0)
        xong(p, muc)
    giay = time.perf_counter() - bat_dau
    if phai_doc and not llm and not hong:                # số đo tốc độ của máy: chỉ lượt đọc trọn bằng RapidOCR, không lẫn thời gian model OCR
        ghi_toc_do(k, len(phai_doc), giay)
    if thong_ke is not None:
        thong_ke.update(song_song=k, song_song_hong=hong, so_file=len(phai_doc), giay=round(giay, 1))
    return kho, dem['llm_hong']


# ---------------------------------------------------------------- kế hoạch đổi tên
def tien_to_le(cac_ma):
    """{tên: mã} → tập tên có chữ đầu mã chỉ gặp MỘT lần trong lô trong khi có chữ đầu khác gặp ≥ TIEN_TO_PHO_BIEN lần."""
    dem = Counter(m.split()[0] for m in cac_ma.values() if m)
    if not dem or max(dem.values()) < TIEN_TO_PHO_BIEN:
        return set()
    return {t for t, m in cac_ma.items() if m and dem[m.split()[0]] == 1}


def _de_xuat(kho):
    """Bộ nhớ → {tên: (mã đề xuất | '', cần kiểm, lý do, mô tả máy đọc)}: mã RapidOCR, so với LLM (nếu đã hỏi) và xét tiền tố lẻ. Mục có
    'chot' (mã người dùng đã duyệt ở lần đổi tên trước, kể cả mã sửa tay) → đề xuất đúng mã đó, không hỏi lại."""
    ra = {}
    for ten, m in kho.items():
        ma, kiem, ly_do, llm = m.get('ma') or '', bool(m.get('can_kiem')), m.get('ly_do') or '', m.get('llm')
        p = (m.get('phieu') or {}).get(ma) or {}
        mo_ta = f'RapidOCR: {ma} ({p.get("phieu", 0)} phiếu, điểm {p.get("diem", 0)})' if ma else 'RapidOCR: không ra mã'
        if ma and llm:
            mo_ta += f' · LLM: {llm}'
            kiem, ly_do = (False, '') if llm == ma else (True, 'llm_khac')   # khác nhau: mã đề xuất VẪN là mã RapidOCR, LLM chỉ để so sánh
        ra[ten] = [m['chot'], False, '', mo_ta, True] if m.get('chot') else [ma, kiem, ly_do, mo_ta, bool(ma and llm)]
    for t in tien_to_le({t: v[0] for t, v in ra.items()}):
        if not ra[t][1] and not ra[t][4]:                                   # mục LLM đã đọc trùng / người đã duyệt: không xét tiền tố lẻ
            ra[t][1:3] = True, 'tien_to_le'
    return {t: tuple(v[:4]) for t, v in ra.items()}


def _ghi_chu(ly_do, muc):
    """Câu lý do cần kiểm / không ra mã; 'llm_khac' kèm mã LLM đọc."""
    return TEN_LY_DO.get(ly_do, '') + (f': {muc.get("llm")}' if ly_do == 'llm_khac' else '')


def ke_hoach(thu_muc, kho, sua=None, gcn=False):
    """Mỗi PDF một dòng {'ten', 'ma_may' (đề xuất), 'ma' (đang dùng), 'ten_moi', 'tinh_trang' (khóa TEN_TINH_TRANG), 'ghi_chu', 'doi',
    'nguon', 'may_doc', 'anh' (base64 JPEG | '')}. sua: {tên: {'ma': chữ người gõ, 'doi': bool ô tick}} từ bảng trên trang — gõ mã
    khác đề xuất = Sửa tay; sửa mã ở dòng chưa tick sẵn thì coi là đồng ý đổi. Mặc định chỉ dòng Chắc được tick. gcn: tên mới có đuôi
    "-GCN" (ten_theo_ma) — Đã đúng tên / Trùng tên mới tính theo kiểu tên đang chọn."""
    thu_muc = Path(thu_muc)
    de_xuat = _de_xuat(kho)
    dong = []
    for p in ds_pdf(thu_muc):
        ten, muc, s = p.name, kho.get(p.name), (sua or {}).get(p.name) or {}
        d = {'ten': ten, 'ma_may': '', 'ma': '', 'ten_moi': '', 'tinh_trang': 'chua_doc', 'ghi_chu': '', 'doi': False,
             'nguon': 'Máy đọc', 'may_doc': '', 'anh': '', '_chac': False}
        dong.append(d)
        if not _con_dung(p, muc):
            continue
        ma, kiem, ly_do, d['may_doc'] = de_xuat[ten]
        d.update(ma_may=ma, ma=ma, anh=muc.get('anh') or '', tinh_trang='khong_ma' if not ma else 'can_kiem' if kiem else 'chac',
                 ghi_chu=_ghi_chu(ly_do, muc) if kiem else '')
        tick_san = bool(ma) and not kiem and ten_theo_ma(ma, gcn) != ten      # dòng Chắc (chưa đúng tên) được tick sẵn trên bảng
        go = config.nfc(s['ma']) if 'ma' in s else ma
        da_sua = go.replace(' ', '').upper() != ma.replace(' ', '')
        if da_sua:
            d.update(ma=chuan_ma(go), nguon='Sửa tay', tinh_trang='sua_tay' if chuan_ma(go) else 'ma_sai' if go else 'khong_ma',
                     ghi_chu='' if chuan_ma(go) or not go else 'Mã gồm 1–2 chữ cái rồi 6 hoặc 8 chữ số, ví dụ CI 540241')
        d['doi'] = True if da_sua and not tick_san else bool(s.get('doi', tick_san))
        # điều kiện tự xử lý trùng mã: máy đọc chắc, người gõ mã, hoặc dòng Cần kiểm người dùng đã xem ảnh và tick
        d['_chac'] = d['tinh_trang'] in ('chac', 'sua_tay') or (d['tinh_trang'] == 'can_kiem' and d['doi'])
        if d['ma']:
            d['ten_moi'] = ten_theo_ma(d['ma'], gcn)
            if d['ten_moi'] == ten:
                d.update(tinh_trang='da_dung', ghi_chu='')
    _xu_ly_trung(thu_muc, dong)
    for d in dong:
        del d['_chac']
        if d['tinh_trang'] not in DOI_DUOC:
            d['doi'] = False
    return dong


def _xu_ly_trung(thu_muc, dong):
    """Nhiều file cùng tên mới (cùng mã). Người dùng chốt 10/11/2026: MỘT file giữ tên <Mã>.pdf (file đang mang sẵn tên đó, không thì
    file đứng trước theo thứ tự tên), các file còn lại chuyển vào thư mục con THU_MUC_TRUNG thành '<Mã> (2).pdf', '<Mã> (3).pdf'… và nhật ký
    ghi Trùng — CHỈ khi mọi file trong nhóm đều chắc (Chắc / Sửa tay / Cần kiểm đã tick / Đã đúng tên mà máy đọc chắc): hai file cùng mã
    có thể do máy đọc sai một file, file Cần kiểm chưa ai xem không được giấu vào _trung. Còn lại (có file Cần kiểm, file giữ tên bị bỏ tick, tên bị một file khác
    chưa đọc / sắp đổi đi chiếm) → 'trung', không đổi, người xem."""
    nhom = {}
    for d in dong:
        if d['ten_moi']:
            nhom.setdefault(d['ten_moi'].lower(), []).append(d)
    theo_ten = {d['ten'].lower(): d for d in dong}
    trung_dir = thu_muc / THU_MUC_TRUNG
    da_co = {p.name.lower() for p in trung_dir.iterdir()} if trung_dir.is_dir() else set()
    for moi, ds in nhom.items():
        chu = theo_ten.get(moi)                                              # file đang mang đúng tên này (nếu có)
        if chu is not None and chu not in ds:                                # file đó đọc ra mã khác / chưa đọc: không ghi đè
            for d in ds:
                d.update(tinh_trang='trung', ghi_chu=f'Thư mục đã có file {d["ten_moi"]}')
            continue
        if len(ds) == 1:
            continue
        giu = chu or ds[0]
        if not all(d['_chac'] for d in ds) or (giu is not chu and not giu['doi']):
            for d in ds:
                if d['tinh_trang'] != 'da_dung':
                    khac = [x['ten'] for x in ds if x is not d]
                    d.update(tinh_trang='trung', ghi_chu=f'Cùng mã với {", ".join(khac)}')
            continue
        goc_ten, so = Path(giu['ten_moi']).stem, 2
        for d in ds:
            if d is giu:
                continue
            while (ten := f'{goc_ten} ({so}).pdf').lower() in da_co:
                so += 1
            da_co.add(ten.lower())
            d.update(tinh_trang='trung_chuyen', ten_moi=f'{THU_MUC_TRUNG}/{ten}', giu=giu['ten_moi'],
                     ghi_chu=f'Cùng mã với {giu["ten"]} — chuyển vào {THU_MUC_TRUNG}')


# ---------------------------------------------------------------- nhật ký đọc mã (hiện ở cuối trang, lấy từ bộ nhớ)
def thoi_gian(giay):
    """Số giây → '42 giây' / '5 phút 10 giây' / '1 giờ 3 phút'."""
    g = int(round(giay))
    if g < 60:
        return f'{g} giây'
    if g < 3600:
        return f'{g // 60} phút {g % 60} giây'
    return f'{g // 3600} giờ {g % 3600 // 60} phút'


def dong_doc(ten, muc, ket_qua=None):
    """Một dòng nhật ký đọc mã của một file: mã RapidOCR đọc, kết quả, số phiếu / điểm, trang ra mã, mã model OCR đọc, số giây (RapidOCR
    + model), giờ đọc. ket_qua None → theo riêng RapidOCR (bảng chạy trực tiếp lúc đang đọc, chưa xét cả lô)."""
    ma = muc.get('ma') or ''
    p = (muc.get('phieu') or {}).get(ma) or {}
    if ket_qua is None:
        ly = _ghi_chu(muc.get('ly_do') or '', muc)
        ket_qua = ('Cần kiểm' if muc.get('can_kiem') else 'Chắc') if ma else 'Chưa có mã'
        ket_qua += f': {ly}' if ly and (muc.get('can_kiem') or not ma) else ''
    giay = muc.get('giay')
    return {'Tên file': ten, 'Mã máy đọc': ma, 'Kết quả': ket_qua, 'Phiếu': p.get('phieu') if ma else None, 'Điểm': p.get('diem') if ma else None,
            'Trang': muc.get('trang'), 'Model OCR đọc': muc.get('llm') or '',
            'Giây': None if giay is None else round(giay + (muc.get('giay_llm') or 0), 1), 'Đọc lúc': muc.get('luc') or ''}


def nhat_ky_doc(thu_muc, kho):
    """Nhật ký đọc mã các PDF đang có trong thư mục, lấy từ bộ nhớ (còn nguyên sau F5 và sau khi đổi tên) → (tóm tắt, dòng từng file).
    Tóm tắt: 'tep' (số PDF), 'da_doc', 'ra_ma' / 'khong_ma' (RapidOCR có đọc ra mã không), 'chac' / 'can_kiem' (sau khi so model OCR và
    xét tiền tố lẻ; file đã đổi tên theo mã đã duyệt tính là chắc), 'giay' (tổng thời gian các file có số đo), 'co_giay' (số file có
    số đo — file đọc trước khi có nhật ký thì không có)."""
    thu_muc = Path(thu_muc)
    de, tt, dong = _de_xuat(kho), Counter(), []
    for p in ds_pdf(thu_muc):
        tt['tep'] += 1
        muc = kho.get(p.name)
        if not _con_dung(p, muc):
            continue
        ma, kiem, ly_do, _ = de[p.name]
        tt['da_doc'] += 1
        tt['ra_ma' if muc.get('ma') else 'khong_ma'] += 1
        if ma:
            tt['can_kiem' if kiem else 'chac'] += 1
        if muc.get('giay') is not None:
            tt['co_giay'] += 1
            tt['giay'] += muc.get('giay_thuc', muc['giay'] + (muc.get('giay_llm') or 0))      # thời gian thực (đọc song song: nhỏ hơn tổng từng file)
        if muc.get('chot'):
            ket_qua = f'Đã đổi tên theo mã {muc["chot"]}'
        elif ma:
            ket_qua = f'Cần kiểm: {_ghi_chu(ly_do, muc)}' if kiem else 'Chắc'
        else:
            ket_qua = 'Chưa có mã' + (f': {_ghi_chu(muc.get("ly_do") or "", muc)}' if muc.get('ly_do') else '')
        dong.append(dong_doc(p.name, muc, ket_qua))
    return {k: tt[k] for k in ('tep', 'da_doc', 'ra_ma', 'khong_ma', 'chac', 'can_kiem', 'giay', 'co_giay')}, dong


# ---------------------------------------------------------------- nhật ký + đổi tên
def ds_nhat_ky(thu_muc):
    """Các file nhật ký đổi tên trong thư mục, mới nhất trước. Mỗi lần bấm Đổi tên ghi MỘT file riêng
    nhat_ky_doi_ten_<YYYYMMDD>_<HHMMSS>.xlsx (người dùng chốt 10/11/2026 sau khi thử); bản thí điểm đầu ghi nối vào một file
    nhat_ky_doi_ten.xlsx — vẫn đọc, xếp cuối."""
    ds = [f for f in Path(thu_muc).iterdir() if f.is_file() and f.suffix.lower() == '.xlsx' and f.name.lower().startswith(TIEN_TO_NHAT_KY)]
    return sorted(ds, key=lambda f: f.name.lower(), reverse=True)


def _doc_mot_nhat_ky(f):
    """Dòng của một file nhật ký (dict theo COT, đúng thứ tự ghi); file hỏng / đang ghi dở / không đúng mẫu → None."""
    try:
        wb = openpyxl.load_workbook(f, read_only=True, data_only=True)
    except Exception:                                    # zip hỏng, không phải Excel, đang bị chương trình khác khóa
        return None
    try:
        if SHEET not in wb.sheetnames:
            return None
        hang = wb[SHEET].iter_rows(values_only=True)
        dau = [config.nfc(c) for c in next(hang, ())]
        return [{c: config.nfc(r[dau.index(c)]) if c in dau and dau.index(c) < len(r) else '' for c in COT}
                for r in hang if r and any(v not in (None, '') for v in r)]
    finally:
        wb.close()


def doc_nhat_ky(thu_muc):
    """Dòng nhật ký của mọi lần đổi tên trong thư mục (dict theo COT + 'File nhật ký'), mới nhất trước; file không đọc được thì bỏ qua."""
    ra = []
    for f in ds_nhat_ky(thu_muc):
        for d in (_doc_mot_nhat_ky(f) or [])[::-1]:
            ra.append({**d, 'File nhật ký': f.name})
    return ra


def _luu_nhat_ky(tam, dong):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = SHEET
    ws.append(COT)
    for c in ws[1]:
        c.font = Font(bold=True)
        c.fill = PatternFill('solid', fgColor='DDEBF7')
    for chu_cot, rong in zip('ABCDEFGH', (20, 14, 28, 28, 14, 12, 52, 40)):
        ws.column_dimensions[chu_cot].width = rong
    ws.freeze_panes = 'A2'
    for d in dong:
        ws.append([d.get(c, '') for c in COT])
    wb.save(tam)


class DaDoiChuaGhiDu(Exception):
    """Đổi tên đã chạy (kq: file nào đổi thật, file nào không) nhưng ghi bộ nhớ mã đã duyệt / file nhật ký SAU khi đổi bị lỗi. Không phải
    OSError: trang bắt OSError báo "Chưa đổi tên file nào" — sai, vì file đã đổi (10/11/2026). str(e) là câu tiếng Việt cho người dùng."""

    def __init__(self, cau, kq, ten_nk):
        super().__init__(cau)
        self.kq, self.ten_nk = kq, ten_nk


def doi_ten(thu_muc, cac_dong):
    """Đổi tên các dòng kế hoạch có 'doi' (os.rename trong cùng thư mục, không ghi đè), chuyển mục bộ nhớ sang tên mới kèm 'chot' = mã
    đã dùng, và ghi MỘT file nhật ký riêng cho lần bấm này (mỗi dòng một file được đổi / không đổi được kèm lý do). Dòng trùng mã
    (trung_chuyen) làm SAU các dòng đổi tên, chuyển vào THU_MUC_TRUNG chỉ khi file giữ tên đã mang tên đó (file giữ tên đổi hỏng → để
    nguyên, ghi lý do); bộ nhớ bỏ mục của file đã chuyển.
    → ([(tên cũ, tên mới, lỗi | '')], tên file nhật ký | None khi không có dòng nào để đổi). Thư mục không ghi được → OSError, CHƯA đổi
    file nào (file nhật ký tạm được tạo trước khi đổi). Đã đổi được ít nhất một file mà ghi bộ nhớ / nhật ký sau đó lỗi → DaDoiChuaGhiDu
    mang kết quả thật (vẫn thử ghi phần còn lại); không file nào đổi được thì lỗi ghi ném nguyên như cũ."""
    thu_muc = Path(thu_muc)
    viec = sorted((d for d in cac_dong if d.get('doi') and d.get('tinh_trang') in DOI_DUOC), key=lambda d: d['tinh_trang'] == 'trung_chuyen')
    if not viec:
        return [], None
    bay_gio = datetime.now()
    fd, tam = tempfile.mkstemp(dir=thu_muc, prefix=TIEN_TO_NHAT_KY + '.', suffix='.tmp')
    os.close(fd)
    try:
        kho = doc_kho_nho(thu_muc)
        luc, may, kq, nhat_ky = bay_gio.strftime('%Y-%m-%d %H:%M:%S'), ten_may(), [], []
        for d in viec:
            nguon, dich = thu_muc / d['ten'], thu_muc / d['ten_moi']
            chuyen = d['tinh_trang'] == 'trung_chuyen'
            loi = ''
            if not nguon.is_file():
                loi = 'không còn file này trong thư mục'
            elif chuyen and not (thu_muc / d['giu']).is_file():
                loi = f'chưa có file {d["giu"]} giữ mã này nên chưa chuyển'
            elif dich.exists() and not os.path.samefile(nguon, dich):
                loi = f'thư mục {THU_MUC_TRUNG} đã có file cùng tên' if chuyen else 'thư mục đã có file cùng tên'
            else:
                try:
                    if chuyen:
                        dich.parent.mkdir(exist_ok=True)
                    os.rename(nguon, dich)
                except PermissionError:
                    loi = 'file đang mở ở chương trình khác'
                except OSError:
                    loi = 'máy không cho đổi tên file'
            if not loi and d['ten'] in kho:
                muc = kho.pop(d['ten'])
                if not chuyen:                                               # file chuyển vào _trung: ra khỏi thư mục, bỏ khỏi bộ nhớ
                    kho[d['ten_moi']] = {**muc, 'chot': d['ma']}             # nhớ mã đã duyệt: lần sau không đề xuất lại mã máy đọc
            kq.append((d['ten'], d['ten_moi'], loi))
            xong = f'Trùng mã với {d["giu"]} — đã chuyển vào {THU_MUC_TRUNG}' if chuyen else 'Đã đổi'
            nhat_ky.append({'Thời điểm': luc, 'Máy': may, 'Tên cũ': d['ten'], 'Tên mới': d['ten_moi'], 'Mã GCN': d['ma'],
                            'Nguồn mã': d['nguon'], 'Máy đọc': d['may_doc'], 'Kết quả': f'Không đổi: {loi}' if loi else xong})
        da_doi = sum(1 for _, _, loi in kq if not loi)
        thieu, loi_dau = [], None
        try:
            _luu_kho_nho(thu_muc, kho)
        except OSError as e:
            thieu.append('bộ nhớ mã đã duyệt (lần đọc sau máy sẽ đề xuất lại mã máy đọc cho các file vừa đổi)')
            loi_dau = e
        ten_nk = None
        try:
            _luu_nhat_ky(tam, nhat_ky)
            goc_ten, so = f'{TIEN_TO_NHAT_KY}_{bay_gio:%Y%m%d_%H%M%S}', 1
            while (thu_muc / (ten := f'{goc_ten}{"" if so == 1 else f"_{so}"}.xlsx')).exists():      # hai lần bấm trong cùng một giây
                so += 1
            os.replace(tam, thu_muc / ten)
            ten_nk = ten
        except OSError as e:
            thieu.append('file nhật ký của lần này')
            loi_dau = loi_dau or e
        if thieu:
            if not da_doi:
                raise loi_dau
            raise DaDoiChuaGhiDu(f'Đã đổi tên {da_doi} file nhưng chưa ghi được ' + ' và '.join(thieu)
                                 + ' — thư mục / ổ đĩa không ghi được (đầy, chỉ đọc, file đang mở)', kq, ten_nk) from loi_dau
    finally:
        if os.path.exists(tam):
            os.remove(tam)
    return kq, ten_nk
