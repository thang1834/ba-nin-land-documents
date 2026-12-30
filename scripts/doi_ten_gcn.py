"""Đổi tên PDF hồ sơ quét theo mã GCN — THÍ ĐIỂM (10/11/2026; trang Đổi tên theo mã GCN — ui/api/routers/doi_ten_gcn.py, chưa nối vào Bước 0 / Bước 4).

Người dùng: hồ sơ quét về mang tên số thứ tự / tên sai ("061.pdf") → đặt lại theo số phát hành GCN ("CI540241.pdf"), có nhật ký.
Mỗi PDF nằm NGAY trong thư mục là một hồ sơ quét gộp (GCN + đơn + giấy tờ khác): không tách file, không vào thư mục con, không sửa nội
dung.

Đọc mã (doc_ma_pdf): dựng TỪNG trang cạnh dài CANH px, một lượt RapidOCR để nhận trang bìa GCN (_loai_trang: dòng tiêu đề "GIẤY CHỨNG
NHẬN" đứng riêng, hoặc có số phát hành); trang bìa → may_chu/goi_y_ma.doc_ma (RapidOCR bỏ phiếu đa biến thể, offline) → cắt ảnh quanh
dòng mã (kq['khung']) cho người so bằng mắt. Người dùng 13/11/2026: GCN nằm lẫn ở giữa / cuối file hồ sơ (đơn, quyết định, biên bản
đứng trước), có file gộp nhiều GCN (một file 346 trang = 173 GCN) → quét mọi trang, không chỉ hai trang đầu. Mỗi GCN = trang bìa + các
trang mặt trong liền sau. File có MỘT GCN: đổi tên cả file như trước (giữ đủ giấy tờ). File có TỪ HAI GCN: mỗi GCN một dòng kế hoạch
(khóa '<tên file>|<thứ tự>'), bấm Đổi tên thì cắt riêng các trang của GCN đó thành <Mã>.pdf (_tach_trang — chép nguyên trang, không nén
lại ảnh, không sửa file gốc); file gốc tách đủ mọi GCN thì chuyển vào thư mục con THU_MUC_GOC. Đo 13/11/2026 (GPU): ~0,9 s/trang để
nhận bìa + ~2 s mỗi bìa để đọc mã; file 346 trang nhận đủ 173/173 bìa, 172/173 trang mặt trong (trang còn lại quá nhiễu — trang liền
sau bìa chỉ cần một từ khóa). Đo 10/11/2026 trên 62 PDF quét thật (GCN mẫu 2009, trang quét A3
mở đôi): mã đề xuất đúng 61/62; ca sai lại là ca "chắc" 4/4 phiếu — chữ I mất chân đọc thành L ("CI 540198" → "CL 540198"),
3 ca cùng kiểu khác được bắt là nhiều ứng viên. Người dùng chốt 10/11/2026: RapidOCR vẫn là máy đọc CHÍNH (mã đề xuất luôn là mã
RapidOCR), LLM tắt sẵn, chỉ bật để so sánh. Hai lớp chặn:
- doi_chieu_llm (tùy chọn): gửi RIÊNG ảnh cắt dòng mã (chỉ có số sê-ri, không có tên / CCCD) cho LLM đọc lại (ocr/llm_ocr.transcribe,
  1–2 s/ảnh; 6/6 ca thử đọc đúng, kể cả ca RapidOCR sai). Hai máy đọc trùng → chắc; khác → cần kiểm, ghi chú nêu mã LLM đọc.
- tien_to_le: chữ đầu mã chỉ gặp MỘT lần trong thư mục trong khi chữ đầu khác gặp ≥ TIEN_TO_PHO_BIEN lần → cần kiểm (bắt "CL" giữa
  57 "CI" khi không có LLM).
Đổi tên (doi_ten): os.rename trong cùng thư mục, KHÔNG ghi đè (đích đã có → bỏ qua, ghi lý do); tên mới <Mã>.pdf, bật Nối -GCN vào tên
thì <Mã>-GCN.pdf; nhiều file cùng mã mà file nào cũng chắc → một file giữ tên, các file còn lại chuyển vào thư mục con _trung thành
<Mã> (2).pdf… (_xu_ly_trung); MỖI LẦN bấm Đổi tên ghi một file nhật ký riêng nhat_ky_doi_ten_<ngày>_<giờ>.xlsx ngay trong thư mục (mỗi file một dòng:
tên cũ → tên mới, mã, nguồn mã, máy đọc gì; GCN tách ra thêm cột Trang, file gốc chuyển vào THU_MUC_GOC một dòng). MỖI LƯỢT Đọc mã cũng
ghi một file nhat_ky_doc_ma_<ngày>_<giờ>.xlsx trong thư mục (người dùng 13/11/2026: mọi thay đổi, mọi lần chạy đều ghi ra Excel).
Kết quả đọc nhớ ở data/_he_thong/doi_ten/<băm đường dẫn>.json theo (tên, cỡ, mtime) kèm
thời gian đọc: mở lại trang không OCR lại, cuối trang có nhật ký đọc mã (nhat_ky_doc). Đọc song song (doc_thu_muc song_song=k) bằng k tiến
trình con; cau_hinh_may / goi_y_song_song cho trang gợi ý số luồng đọc theo CPU và RAM của máy — k không quá toa_do.max_processes
(10/11/2026: CPU nửa số luồng CPU, không để đọc chiếm hết CPU; GPU: tran_gpu — theo bộ nhớ card của từng máy, mỗi tiến trình 1,2–1,5 GB bộ
nhớ card, 13/11/2026; 11/11/2026 DirectML — gói phát hành đọc bằng GPU)."""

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
from functools import partial
from pathlib import Path

import openpyxl
from openpyxl.styles import Font, PatternFill

import config
import excel_io
from may_chu import goi_y_ma
from ocr import toa_do
from quy_chu import ten_may

TIEN_TO_NHAT_KY = 'nhat_ky_doi_ten'       # mỗi lần bấm Đổi tên một file <tiền tố>_<ngày>_<giờ>.xlsx trong thư mục
TIEN_TO_NHAT_KY_DOC = 'nhat_ky_doc_ma'    # mỗi lượt Đọc mã một file <tiền tố>_<ngày>_<giờ>.xlsx trong thư mục (13/11/2026)
SHEET = 'NHAT KY'
COT = ['Thời điểm', 'Máy', 'Tên cũ', 'Trang', 'Tên mới', 'Mã GCN', 'Nguồn mã', 'Máy đọc', 'Kết quả']     # Trang: các trang GCN cắt ra từ file Tên cũ
COT_NHAT_KY_DOC = ['Thời điểm', 'Máy', 'Tên file', 'Trang', 'Mã máy đọc', 'Kết quả', 'Phiếu', 'Điểm', 'Model OCR đọc', 'Giây']
KIEU_DOC = 2                        # dấu của mục bộ nhớ đọc theo cách quét MỌI trang (13/11/2026); mục kiểu cũ (chỉ 2 trang đầu) mà không ra mã → đọc lại
CANH = 2800                         # cạnh dài ảnh trang dựng từ PDF: trang quét A3 mở đôi (bìa ở nửa phải) cần gấp đôi 1.400 px của bìa A4
TIEN_TO_PHO_BIEN = 3
RAM_MOI_TIEN_TRINH_GB = 0.6         # đọc bằng CPU, đo 10/11/2026: mỗi tiến trình đọc (RapidOCR + trang 2.800 px) đỉnh ~565 MB
RAM_MOI_TIEN_TRINH_GPU_GB = {'CUDA': 1.5, 'DirectML': 0.8}     # đọc bằng GPU, đo 13/11/2026: thư viện CUDA / cuDNN nạp vào RAM từng tiến trình (đỉnh 1,46 GB); DirectML 0,79 GB
RAM_DU_TRU_GB = 1.5                 # chừa cho Windows, trình duyệt, giao diện khi tính số luồng đọc tối đa
GPU_GB_MOI_TIEN_TRINH = {'CUDA': 1.3, 'DirectML': 1.5}         # bộ nhớ card một tiến trình đọc chiếm — đo 13/11/2026 trên RTX 3070: CUDA 1,22 GB (274 trang / 10 file, không phình), DirectML 1,43 GB
GPU_GB_DU_TRU = 1.5                 # bộ nhớ card chừa cho Windows, trình duyệt, chương trình khác (máy đo: các chương trình khác đang giữ ~1,1 GB)
SO_FILE_DO_TOC_DO = 10              # lượt đọc từ chừng này file trở lên mới được ghi vào số đo tốc độ của máy (toc_do.json)
TRANG_MOT_DOAN = 12                 # đọc song song: file dài hơn chừng này trang chia thành các đoạn bấy nhiêu trang cho các tiến trình cùng đọc (13/11/2026)
# Gợi ý số luồng đọc: mỗi NHÂN THẬT của CPU một luồng đọc, mỗi luồng đọc 1 luồng onnxruntime — cho tới khi chính máy đang chạy có số đo
# của ít nhất hai mức luồng thì gợi ý theo mức nhanh nhất đã đo (goi_y_song_song). Số đo gốc của quy tắc "mỗi nhân thật một luồng đọc":
# Đo 10/11/2026 trên Ryzen 9 5900HS (8 nhân / 16 luồng), 16–48 file, giây/file: 1 tiến trình (onnxruntime tự chọn luồng) 4,88;
# 2 × 8 luồng 5,33; 4 × 4 5,46; 4 × 2 5,13; 8 × 2 4,94; 8 × 1 4,32 (nhanh nhất, +13 %); 16 × 1 4,72 — một tiến trình đã dùng gần hết CPU
# nên song song chỉ lợi ít, và chỉ khi tổng số luồng onnxruntime không vượt số nhân thật.
MA_RE = re.compile(r'([A-ZĐ]{1,2})\s*(\d{6}|\d{8})')
_MA_TRONG_CAU_RE = re.compile(r'(?<![A-ZĐ0-9])([A-ZĐ]{1,2})\s?(\d{6}|\d{8})(?!\d)')     # mã trong câu trả lời của LLM: không cắt từ dãy 7 / 9 chữ số
PROMPT_MA = ('Ảnh là số phát hành (số sê-ri) in trên bìa Giấy chứng nhận quyền sử dụng đất của Việt Nam: 1–2 chữ cái in hoa rồi 6 hoặc '
             '8 chữ số. Chép lại đúng từng ký tự nhìn thấy, chỉ trả lời mã, không giải thích.')
TEN_LY_DO = {**goi_y_ma.TEN_LY_DO, 'trang_noi_dung': 'Thấy bìa GCN nhưng không đọc được mã',
             'khong_doc_duoc': 'Thấy bìa GCN nhưng không đọc được mã', 'khong_thay_bia': 'Không thấy bìa GCN ở trang nào của file',
             'pdf_loi': 'Không mở được file PDF', 'mot_trang': 'GCN này chỉ thấy trang bìa, không thấy trang mặt trong liền sau — kiểm lại',
             'nhieu_trang': 'GCN này có hơn 2 trang — kiểm lại các trang',
             'llm_khac': 'Model OCR đọc khác', 'tien_to_le': 'Chữ đầu mã chỉ gặp một lần trong thư mục — kiểm lại'}
THU_MUC_TRUNG = '_trung'                # hồ sơ trùng mã chuyển vào thư mục con này (người dùng chốt 10/11/2026)
THU_MUC_GOC = '_goc'                    # file gốc đã tách đủ mọi GCN chuyển vào thư mục con này, giữ nguyên nội dung (người dùng chốt 13/11/2026)
TEN_TINH_TRANG = {'chua_doc': 'Chưa đọc', 'da_dung': 'Đã đúng tên', 'chac': 'Chắc', 'can_kiem': 'Cần kiểm', 'khong_ma': 'Chưa có mã',
                  'sua_tay': 'Sửa tay', 'ma_sai': 'Mã gõ sai dạng', 'trung': 'Trùng tên mới',
                  'trung_chuyen': f'Trùng mã — chuyển vào {THU_MUC_TRUNG}', 'da_tach': 'Đã tách'}
DOI_DUOC = ('chac', 'can_kiem', 'sua_tay', 'trung_chuyen')   # tình trạng được phép đổi tên (cần kiểm: khi người dùng tick)
# thứ tự dòng trên bảng (theo tình trạng của kế hoạch NỀN — không nhảy khi sửa): dòng cần người xem lên trên, đã đúng tên / đã tách
# xuống cuối. Chỉ để HIỆN: tinh_lai / ke_hoach vẫn chạy theo thứ tự tên file (file giữ tên khi trùng mã là file đứng trước theo tên).
THU_TU_BANG = {'ma_sai': 0, 'trung': 0, 'khong_ma': 1, 'can_kiem': 1, 'sua_tay': 2, 'trung_chuyen': 2, 'chac': 3, 'chua_doc': 4,
               'da_tach': 5, 'da_dung': 5}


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
    khoa = hashlib.sha1(os.path.normcase(str(Path(thu_muc).resolve())).encode('utf-8'), usedforsecurity=False).hexdigest()[:16]  # nosemgrep: python.lang.security.insecure-hash-algorithms.insecure-hash-algorithm-sha1 -- khóa/dấu định danh tương thích dữ liệu cũ (Drive/appProperties), không dùng cho bảo mật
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
    """Mục bộ nhớ còn dùng được cho file p: file chưa đổi (cỡ, mtime) và mục đọc theo cách quét mọi trang — mục kiểu cũ (chỉ xem 2 trang
    đầu) còn dùng khi đã có mã (máy đọc ra hoặc người đã duyệt); kiểu cũ mà không ra mã → coi là chưa đọc, đọc lại cả file."""
    return bool(muc) and muc.get('dau') == _dau(p) and bool(muc.get('kieu') == KIEU_DOC or muc.get('ma') or muc.get('chot'))


def _don_vi(kho):
    """Bộ nhớ → {khóa dòng: mục}: file thường một dòng, khóa = tên file; file có từ hai GCN (mục có 'gcn') mỗi GCN một dòng, khóa
    '<tên file>|<thứ tự>' ('|' không có trong tên file Windows)."""
    ra = {}
    for ten, m in kho.items():
        if m.get('gcn'):
            ra.update({f'{ten}|{k}': g for k, g in enumerate(m['gcn'])})
        else:
            ra[ten] = m
    return ra


def muc_cua(kho, khoa):
    """Mục bộ nhớ của một dòng kế hoạch theo khóa dòng (_don_vi); không có → None."""
    if khoa in kho:
        return kho[khoa]
    ten, _, k = khoa.rpartition('|')
    gcn = (kho.get(ten) or {}).get('gcn') or []
    return gcn[int(k)] if k.isdigit() and int(k) < len(gcn) else None


def _khoang_trang(cac_trang):
    """[9, 10] → '9–10'; [9] → '9'; [] → ''."""
    if not cac_trang:
        return ''
    return str(cac_trang[0]) if len(cac_trang) == 1 else f'{cac_trang[0]}–{cac_trang[-1]}'


# ---------------------------------------------------------------- đọc mã
def _anh_ma(img, khung, goc_bia=False):
    """JPEG cắt quanh dòng mã (khung 0–1 của doc_ma) để người xem so bằng mắt và để gửi LLM; không có khung → cả trang thu nhỏ.
    goc_bia: trang bìa quét ngang mà không khoanh được dòng mã → góc dưới phải của trang (nơi in số phát hành trên bìa GCN mẫu 2009
    trở đi) — cả trang A3 mở đôi thu về 900 px thì số phát hành không đọc nổi bằng mắt để gõ tay (13/11/2026)."""
    w, h = img.size
    if khung:
        x0, y0, x1, y1 = khung
        dx, dy = (x1 - x0) * 0.25, (y1 - y0) * 0.6
        a = img.crop((int(max(0, x0 - dx) * w), int(max(0, y0 - dy) * h), int(min(1, x1 + dx) * w), int(min(1, y1 + dy) * h)))
        a.thumbnail((640, 200))
    elif goc_bia and w > h:
        a = img.crop((w // 2, int(h * 0.55), w, h))
        a.thumbnail((900, 900))
    else:
        a = img.copy()
        a.thumbnail((900, 900))
    ra = io.BytesIO()
    a.save(ra, 'JPEG', quality=85)
    return ra.getvalue()


# Nhận trang GCN từ MỘT lượt RapidOCR cả trang (toa_do.row_frames). RapidOCR không có bộ chữ tiếng Việt: chữ có dấu hay rụng mất
# ("Giấy chứng nhận" → "giy chng nhn"), nên mẫu chỉ bám phụ âm và cho mất / thừa vài ký tự. Đo 13/11/2026 trên 5 file quét thật (411
# trang): bìa 180/180, không trang giấy tờ nào (đơn, quyết định, biên bản, bảng diện tích, CCCD) bị nhận là bìa.
_TIEU_DE_RE = re.compile(r'gi.{0,2}y ch.{0,5}ng nh.{0,2}n')          # dòng tiêu đề "GIẤY CHỨNG NHẬN" ĐỨNG RIÊNG trên bìa (văn bản khác chỉ nhắc trong câu)
_TU_KHOA_TRONG = (r'c\w*p gcn\b', r'cay lau nam', r'cong trinh xay', r'r\w*ng s\w*n xu\w*t la r', r'so d\w* th\w*a d', r'ngu\w*n g\w*c s',
                  r'ghi ch', r'th\w*a d\w*t s\w*:', r'thay d\w*i sau khi c\w*p')     # các mục của trang mặt trong GCN (II, III, IV, số vào sổ)
SO_TU_KHOA_TRONG = 2                # trang có ≥ 2 mục trên → trang mặt trong; trang liền sau bìa chỉ cần 1 (bản quét nhiễu đọc sót chữ)


def _loai_trang(dong):
    """Dòng khung_dong của một trang → ('bia' | 'trong' | 'khac', số từ khóa mặt trong). Bìa: có dòng tiêu đề GIẤY CHỨNG NHẬN đứng
    riêng, hoặc có số phát hành đọc sạch (không tính số CCCD 12 chữ số, dòng "số vào sổ", dòng mã máy đọc "<<" / ">>" của CCCD) mà không
    phải trang mặt trong."""
    chu = ' '.join(config.khong_dau(' '.join(str(d[0]) for d in dong)).split())
    trong = sum(1 for k in _TU_KHOA_TRONG if re.search(k, chu))
    tieu_de = any(_TIEU_DE_RE.fullmatch(config.khong_dau(d[0]).strip()) for d in dong)
    # dòng mã máy đọc ở mặt sau CCCD ("7>>>>>>>>>>>A01020106" — đo 13/11/2026: ra "A 01020106", trang CCCD thành bìa) không phải số phát hành
    co_ma = any(set(m[2]) != {'0'} for d in dong if not re.fullmatch(r'\D*\d{12}\D*', str(d[0]).strip()) and 'vao so' not in config.khong_dau(d[0])
                and not re.search(r'[<>]{2}', str(d[0]))
                for m in goi_y_ma.MA_GCN_RE.finditer(str(d[0]).upper()))
    return ('bia' if tieu_de or (co_ma and trong < SO_TU_KHOA_TRONG) else 'trong' if trong >= SO_TU_KHOA_TRONG else 'khac'), trong


def _nhan_trang(img, luong=None):
    """Một lượt RapidOCR cả trang → _loai_trang. Máy đọc lỗi → ném lỗi của nó."""
    return _loai_trang(toa_do.row_frames(img, luong))


try:                                              # BANIN_MA_RUST=1 / so: RapidOCR + nhận loại trang bằng Rust (scripts/ocr_rust.py); tắt thì nguyên hàm
    import ocr_rust as _ocr_rust
    _nhan_trang = _ocr_rust.chon_nhan_trang(_nhan_trang, namespace=vars(toa_do))
except ImportError:
    pass


def _khong_ma(ly_do, anh=b''):
    return {'ma': None, 'can_kiem': True, 'ly_do': ly_do, 'ung_vien': [], 'phieu': {}, 'trang': None, 'cac_trang': [], 'khung': None,
            'anh': anh, 'so_trang': 0, 'gcn': []}


def _mo_pdf(pdf):
    """PdfDocument của pypdfium2, None khi file không mở được (hỏng, có mật khẩu — pdfium ném PdfiumError / lỗi riêng theo bản)."""
    import pypdfium2 as pdfium
    try:
        with config.KHOA_PDFIUM:                        # pypdfium2 không an toàn đa luồng: trang Đổi tên đọc trong tiến trình giao diện (11/11/2026)
            return pdfium.PdfDocument(str(pdf))
    except Exception:
        return None


def so_trang_pdf(pdf):
    """Số trang của PDF; không mở được → 0."""
    doc = _mo_pdf(pdf)
    if doc is None:
        return 0
    try:
        return len(doc)
    finally:
        doc.close()


def so_viec_doc(cac_pdf, du=64):
    """Số việc giao được cho các tiến trình đọc song song: file tới TRANG_MOT_DOAN trang là một việc, file dài hơn mỗi đoạn
    TRANG_MOT_DOAN trang một việc. Đếm tới `du` thì thôi (không mở cả nghìn PDF chỉ để biết "nhiều hơn số luồng của máy")."""
    dem = 0
    for p in cac_pdf:
        dem += max(1, -(-so_trang_pdf(p) // TRANG_MOT_DOAN))
        if dem >= du:
            break
    return dem


def _dung_trang(doc, i, canh):
    with config.KHOA_PDFIUM:
        w, h = doc[i].get_size()
        return doc[i].render(scale=canh / max(w, h, 1.0)).to_pil().convert('RGB')


def _doc_trang(doc, i, luong=None):
    """Đọc MỘT trang (chỉ số từ 0) → {'loai' ('bia' | 'trong' | 'khac'), 'tu_khoa', 'loi' (máy đọc lỗi ở trang này), 'bia' (kết quả
    goi_y_ma.doc_ma + 'anh' — chỉ trang bìa), 'anh_dau' (JPEG cả trang thu nhỏ — chỉ trang đầu file)}. Lượt nhận loại trang dựng thẳng
    cạnh toa_do.IMAGE_SIDE (khung_dong đằng nào cũng thu về cỡ đó — dựng 2.800 px rồi thu nhỏ tốn thêm ~0,1 giây mỗi trang, đo 13/11/2026);
    chỉ trang bìa mới dựng lại cạnh CANH để đọc mã đủ biến thể. Kết quả từng trang không phụ thuộc trang khác nên chia được cho nhiều
    tiến trình (doc_thu_muc), ghép lại bằng _ghep_gcn."""
    img = _dung_trang(doc, i, toa_do.IMAGE_SIDE)
    ra = {'loai': 'khac', 'tu_khoa': 0, 'loi': False, 'bia': None}
    try:
        ra['loai'], ra['tu_khoa'] = _nhan_trang(img, luong)
    except Exception:                                   # model lỗi / trang lạ: bỏ trang này, không dừng cả file
        ra['loi'] = True
    if i == 0:
        ra['anh_dau'] = _anh_ma(img, None)
    if ra['loai'] == 'bia':
        img = _dung_trang(doc, i, CANH)
        kq = goi_y_ma.doc_ma(img, luong)
        ra['bia'] = {**kq, 'khung': kq.get('khung'), 'anh': _anh_ma(img, kq.get('khung'), goc_bia=True)}
    return ra


def _ghep_gcn(cac_trang):
    """Kết quả _doc_trang của MỌI trang một file (theo thứ tự trang) → kết quả doc_ma_pdf."""
    n, gcn = len(cac_trang), []
    for i, t in enumerate(cac_trang):
        if t['loai'] == 'bia':
            gcn.append({**t['bia'], 'trang': i + 1, 'cac_trang': [i + 1]})
        elif gcn and gcn[-1]['cac_trang'][-1] == i and (t['loai'] == 'trong' or (t['tu_khoa'] and len(gcn[-1]['cac_trang']) == 1)):
            gcn[-1]['cac_trang'].append(i + 1)
    if not gcn:
        anh_dau = cac_trang[0].get('anh_dau', b'') if cac_trang else b''
        return {**_khong_ma('bien_the_loi' if any(t['loi'] for t in cac_trang) else 'khong_thay_bia', anh_dau), 'so_trang': n}
    if len(gcn) > 1:
        for g in gcn:
            if g['ma'] and not g['can_kiem'] and len(g['cac_trang']) != 2:
                g.update(can_kiem=True, ly_do='mot_trang' if len(g['cac_trang']) == 1 else 'nhieu_trang')
    return {**gcn[0], 'so_trang': n, 'gcn': gcn if len(gcn) > 1 else []}


def doc_ma_pdf(pdf, luong=None, bao_trang=None):
    """Các GCN trong một PDF. Quét MỌI trang: một lượt RapidOCR mỗi trang để nhận bìa (_loai_trang); trang bìa → goi_y_ma.doc_ma đọc mã
    (đủ biến thể) + ảnh cắt dòng mã. Mỗi GCN = trang bìa + các trang mặt trong LIỀN SAU (trang ngay sau bìa: có ≥ 1 từ khóa mặt trong;
    các trang sau nữa: ≥ SO_TU_KHOA_TRONG) — giấy tờ khác đứng trước / sau / xen giữa không thuộc GCN nào.
    → {'ma', 'can_kiem', 'ly_do', 'ung_vien', 'phieu', 'trang' (trang bìa, từ 1), 'cac_trang', 'khung', 'anh' (bytes JPEG), 'so_trang',
    'gcn'}: các khóa đầu là của GCN đầu tiên; 'gcn' = danh sách MỌI GCN (cùng các khóa đó) khi file có TỪ HAI GCN, [] khi có một / không
    có. File từ hai GCN: GCN đọc chắc mà số trang khác 2 → cần kiểm ('mot_trang' / 'nhieu_trang'). Không thấy bìa nào → ma None,
    'khong_thay_bia', ảnh trang 1. PDF không mở được → 'pdf_loi'. bao_trang(i, n) gọi trước mỗi trang (tiến độ / Dừng — ngoại lệ nó ném
    đi thẳng ra ngoài)."""
    if not toa_do.has_rapidocr():
        return _khong_ma('khong_rapidocr')
    doc = _mo_pdf(pdf)
    if doc is None:
        return _khong_ma('pdf_loi')
    try:
        n, cac_trang = len(doc), []
        for i in range(n):
            if bao_trang:
                bao_trang(i, n)
            cac_trang.append(_doc_trang(doc, i, luong))
        return _ghep_gcn(cac_trang)
    finally:
        doc.close()


def _phan_nho(g):
    """Phần ghi bộ nhớ của một GCN (kết quả doc_ma_pdf / một mục trong 'gcn' của nó): ảnh thành base64, khung thành có / không."""
    return {**{k: g[k] for k in ('ma', 'can_kiem', 'ly_do', 'ung_vien', 'phieu', 'trang')},
            'cac_trang': list(g.get('cac_trang') or ([g['trang']] if g.get('trang') else [])),
            'khung': bool(g['khung']), 'anh': base64.b64encode(g['anh']).decode('ascii'), 'llm': None}


def _chua_hoi_llm(muc):
    """Các phần của một mục bộ nhớ (chính nó, hoặc từng GCN của file nhiều GCN) có ảnh cắt dòng mã mà chưa hỏi LLM."""
    return [g for g in (muc.get('gcn') or [muc]) if g.get('khung') and g.get('llm') is None and not g.get('da_tach')]


def doi_chieu_llm(anh, transcribe=None):
    """Ảnh cắt dòng mã (bytes JPEG) → mã LLM đọc ('CI 540198'), '' khi LLM trả lời nhưng không ra dạng mã, None khi LLM không trả lời
    (mất kết nối, hết hạn mức…). Ảnh gửi đi là phần cắt của GCN: loại 'gcn' (config.LLM_DUOC_GUI)."""
    if transcribe is None:
        from ocr import llm_ocr
        transcribe = partial(llm_ocr.transcribe, image_type='gcn')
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
    return config.HE_THONG_DIR / 'doi_ten' / ('toc_do_gpu.json' if toa_do.has_gpu() else 'toc_do_mot_nhan.json')


def doc_toc_do():
    """Số đo tốc độ đọc của CHÍNH MÁY NÀY, cộng dồn qua các lượt đọc: {số luồng đọc (int): {'file': số file, 'giay': tổng giây thực,
    'trang': tổng số trang — chỉ khi MỌI lượt cộng vào mức đó đều biết số trang}}; chưa có / file hỏng → {}. data/_he_thong không theo
    mã nguồn / không theo gói nên mỗi máy tự có số đo của mình."""
    try:
        d = json.loads(_tep_toc_do().read_text(encoding='utf-8'))
        return {int(k): {'file': int(v['file']), 'giay': float(v['giay']), **({'trang': int(v['trang'])} if int(v.get('trang') or 0) > 0 else {})}
                for k, v in d.items() if int(v['file']) > 0 and float(v['giay']) > 0}
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        return {}


def _giay_mot_don_vi(toc_do):
    """{số luồng đọc: giây mỗi TRANG} khi mọi mức đều có số trang (file 12 trang với file 346 trang không so được theo file — người dùng
    13/11/2026: "trung bình tận 44 giây"), không thì giây mỗi file → (bảng, 'trang' | 'file')."""
    don_vi = 'trang' if toc_do and all(v.get('trang') for v in toc_do.values()) else 'file'
    return {k: v['giay'] / v[don_vi] for k, v in toc_do.items()}, don_vi


def ghi_toc_do(so_luong, so_file, giay, so_trang=0):
    """Cộng một lượt đọc (so_luong luồng đọc, so_file file, giay giây thực, so_trang trang — 0 = không biết) vào số đo của máy; lượt
    dưới SO_FILE_DO_TOC_DO file không ghi (thời gian khởi động tiến trình đọc chiếm phần lớn)."""
    if so_file < SO_FILE_DO_TOC_DO or giay <= 0:
        return
    d = doc_toc_do()
    cu = d.get(int(so_luong), {'file': 0, 'giay': 0.0})
    co_trang = so_trang > 0 and (not cu['file'] or 'trang' in cu)       # mức đã có lượt không biết số trang: giữ số đo theo file
    d[int(so_luong)] = {'file': cu['file'] + int(so_file), 'giay': round(cu['giay'] + float(giay), 1),
                        **({'trang': cu.get('trang', 0) + int(so_trang)} if co_trang else {})}
    f = _tep_toc_do()
    f.parent.mkdir(parents=True, exist_ok=True)
    tam = f.with_name(f'{f.name}.{os.getpid()}.tmp')
    tam.write_text(json.dumps({str(k): v for k, v in sorted(d.items())}, ensure_ascii=False), encoding='utf-8')
    os.replace(tam, f)


def tran_gpu():
    """Số tiến trình đọc tối đa khi đọc bằng GPU, theo BỘ NHỚ CARD của chính máy đang chạy (người dùng 13/11/2026: "những máy dùng
    gpu, cpu khác thì sao"): (bộ nhớ card − GPU_GB_DU_TRU) ÷ GPU_GB_MOI_TIEN_TRINH của loại GPU đang dùng, không quá
    config.DOI_TEN_GPU_TIEN_TRINH, không dưới config.RAPIDOCR_GPU_TIEN_TRINH (mức dùng trước đó — card tích hợp mượn RAM máy nên bộ nhớ
    riêng báo rất nhỏ; không đọc được bộ nhớ card cũng về mức này). Card 8 GB → 4, card 6 GB → 3, card 4 GB → 2 (CUDA lẫn DirectML).
    Bộ nhớ card bị đầy thì đọc chậm hẳn (đo 13/11/2026: 3 tiến trình mỗi tiến trình 2,5 GB trên card 8 GB — cả lô 1.078 trang chậm
    hơn đọc 2 tiến trình), nên trần tính theo bộ nhớ chứ không cho thẳng 4."""
    san = max(1, int(getattr(config, 'RAPIDOCR_GPU_TIEN_TRINH', 2)))
    gb = toa_do.gpu_memory_gb()
    theo_card = int((gb - GPU_GB_DU_TRU) / GPU_GB_MOI_TIEN_TRINH.get(toa_do.gpu_type(), max(GPU_GB_MOI_TIEN_TRINH.values()))) if gb else 0
    return max(1, min(int(getattr(config, 'DOI_TEN_GPU_TIEN_TRINH', san)), max(san, theo_card)))


def ram_moi_tien_trinh():
    """RAM (GB) một tiến trình đọc chiếm trên máy này: đọc bằng CPU RAM_MOI_TIEN_TRINH_GB, bằng GPU theo loại (RAM_MOI_TIEN_TRINH_GPU_GB)."""
    return RAM_MOI_TIEN_TRINH_GPU_GB.get(toa_do.gpu_type(), RAM_MOI_TIEN_TRINH_GB) if toa_do.has_gpu() else RAM_MOI_TIEN_TRINH_GB


def _tien_trinh_toi_da(so_luong_cpu):
    """toa_do.max_processes với trần GPU của trang Đổi tên (tran_gpu — đọc bằng CPU thì không dùng tới)."""
    return toa_do.max_processes(so_luong_cpu, tran_gpu())


def goi_y_song_song(may, so_file=None, toc_do=None):
    """(gợi ý, tối đa) số luồng đọc song song cho máy `may` (cau_hinh_may). Tối đa: CPU: nửa số luồng CPU (mỗi luồng đọc ít nhất một
    luồng CPU, nửa kia để máy còn làm việc khác), GPU (DirectML / CUDA): tran_gpu — theo bộ nhớ card của máy; và RAM mỗi luồng đọc
    (RAM_MOI_TIEN_TRINH_GB, đọc GPU: RAM_MOI_TIEN_TRINH_GPU_GB) trong phần RAM đang trống (chừa RAM_DU_TRU_GB cho Windows / trình duyệt);
    không quá số việc phải đọc (so_file — so_viec_doc: file dài tính mỗi đoạn trang một việc). Gợi ý: máy đã có số đo (toc_do —
    doc_toc_do) của ít nhất HAI mức luồng thì lấy mức nhanh nhất đã đo (theo giây/trang khi có số trang — _giay_mot_don_vi); chưa thì
    mỗi nhân thật một luồng đọc (_nhan_uoc); không vượt mức tối đa."""
    toi_da = max(1, min(may['luong'], _tien_trinh_toi_da(may['luong'])))
    if may.get('ram_trong_gb') is not None:
        toi_da = max(1, min(toi_da, int((may['ram_trong_gb'] - RAM_DU_TRU_GB) / ram_moi_tien_trinh())))
    if so_file is not None:
        toi_da = max(1, min(toi_da, so_file))
    goi_y = _nhan_uoc(may)
    if toc_do and len(toc_do) >= 2:
        bang = _giay_mot_don_vi(toc_do)[0]
        goi_y = min(bang, key=bang.get)
    return max(1, min(toi_da, goi_y)), toi_da


def thu_tu_bang(kh):
    """Khóa dòng của kế hoạch theo thứ tự hiện trên bảng (THU_TU_BANG, giữ thứ tự tên trong cùng nhóm) — trang trên máy và bản web
    (máy thợ trả `thu_tu` kèm kế hoạch) xếp bảng giống nhau."""
    return [d['khoa'] for d in sorted(kh, key=lambda d: THU_TU_BANG.get(d['tinh_trang'], 9))]


def _so(x):
    return f'{x:.1f}'.replace('.', ',').removesuffix(',0')            # 1.5 → '1,5'; 2.0 → '2'


def _nghin(n):
    return f'{n:,}'.replace(',', '.')                                   # 1078 → '1.078'


def cau_may(may, toc_do, goi_y, toi_da, chu='Máy này'):
    """Dòng cấu hình máy + gợi ý số luồng + số đo tốc độ (ba biến thể nguyên văn — DT-32) dưới hàng nút Đọc mã; máy có bộ đọc GPU thì
    ghi rõ đọc mã bằng card màn hình. `chu`: máy được nói tới — 'Máy này' (trang trên máy) / 'Máy thợ' (máy thợ trả lên bản web,
    17/11/2026). may: cau_hinh_may(); toc_do: doc_toc_do(); goi_y / toi_da: goi_y_song_song."""
    nhan = f'{may["nhan"]} nhân / ' if may.get('nhan') else ''
    gpu = toa_do.gpu_type()
    that = toa_do.reader_machine()                          # phiên onnxruntime thật (engine đã dựng); '' = chưa đọc file nào trong tiến trình này
    if gpu and that.startswith('CPU'):
        gpu = f' · có gói GPU ({gpu}) nhưng đang đọc bằng **CPU** — thiếu thư viện CUDA / cuDNN hay card không hỗ trợ (docs/cai-dat.md)'
    elif gpu:
        gpu = f' · đọc mã bằng **card màn hình (GPU, {gpu})**, CPU nhẹ'
    ram = f' · RAM {_so(may["ram_gb"])} GB (đang trống {_so(may["ram_trong_gb"])} GB)' if may['ram_gb'] and may['ram_trong_gb'] is not None else ''
    if toc_do:
        bang, don_vi = _giay_mot_don_vi(toc_do)      # theo trang khi mọi mức đều biết số trang (file dài ngắn khác nhau không so được theo file)
        da_do = ' · '.join(f'{k} luồng {_so(bang[k])} giây/{don_vi} ({_nghin(v[don_vi])} {don_vi})' for k, v in sorted(toc_do.items()))
        cau_do = f' Đã đo trên {chu.lower()}: {da_do}.' + (' Gợi ý lấy mức nhanh nhất đã đo.' if len(toc_do) > 1 else
                                                         ' Muốn biết mức nào nhanh nhất thì đọc lại với số luồng khác.')
    else:
        cau_do = (f' {chu} chưa có số đo tốc độ: gợi ý tạm tính mỗi nhân CPU một luồng đọc; đọc xong một lượt từ {SO_FILE_DO_TOC_DO} file '
                  'trở lên trang sẽ ghi tốc độ thật của máy.')
    return (f'{chu}: {may["cpu"] or "CPU"} · {nhan}{may["luong"]} luồng CPU{ram}{gpu}. Gợi ý đọc **{goi_y}** luồng song song, tối đa '
            f'**{toi_da}** (mỗi luồng đọc chiếm khoảng một nhân CPU và {_so(ram_moi_tien_trinh())} GB RAM — máy cần làm việc khác thì '
            f'giảm xuống, đọc chậm hơn).{cau_do}')


def canh_bao_doc(thong_ke, llm_hong, nut='nút đối chiếu'):
    """Câu cảnh báo sau một lượt Đọc mã (thong_ke của doc_thu_muc, số file model OCR không trả lời): không ghi được file nhật ký đọc
    mã, model OCR không trả lời, không chạy được các luồng đọc song song. `nut`: nút bấm để hỏi tiếp model OCR — trang trên máy có nút
    đối chiếu riêng, bản web bấm Đọc mã."""
    bao = []
    if not thong_ke.get('nhat_ky') and thong_ke.get('so_file'):
        bao.append('Không ghi được file nhật ký đọc mã vào thư mục này (thư mục / ổ đĩa không ghi được) — kết quả đọc vẫn được nhớ.')
    if llm_hong:
        bao.append(f'Model OCR không trả lời nên {llm_hong} file chưa được đối chiếu — các file đó chỉ có kết quả máy đọc; khi model OCR gọi '
                   f'lại được thì bấm {nut} để hỏi tiếp.')
    if thong_ke.get('song_song_hong'):
        bao.append('Máy không chạy được các luồng đọc song song nên phần còn lại đã đọc lần lượt từng file.')
    return bao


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


def _doc_doan_trong_tien_trinh(duong_dan, tu, den):
    """Chạy trong tiến trình con: đọc các trang [tu, den) (chỉ số từ 0) của một PDF dài → ([kết quả _doc_trang] | None khi không đọc
    được: PDF không mở được / máy không có RapidOCR, số giây)."""
    t0 = time.perf_counter()
    doc = _mo_pdf(duong_dan) if toa_do.has_rapidocr() else None
    if doc is None:
        return None, time.perf_counter() - t0
    try:
        return [_doc_trang(doc, i, _LUONG_TIEN_TRINH) for i in range(tu, min(den, len(doc)))], time.perf_counter() - t0
    finally:
        doc.close()


def doc_thu_muc(thu_muc, llm=False, tien_do=None, transcribe=None, luong=None, sau=None, song_song=1, thong_ke=None, trang=None):
    """Đọc mã các PDF chưa có trong bộ nhớ (hoặc đã đổi cỡ / mtime); llm=True: hỏi thêm LLM cho mục có ảnh cắt dòng mã mà chưa hỏi. Ghi
    bộ nhớ sau TỪNG file (ngắt giữa chừng không mất phần đã đọc), kèm thời gian cho nhật ký đọc mã: 'giay' (riêng file đó, RapidOCR),
    'giay_llm' (LLM), 'giay_thuc' (thời gian thực trôi qua tính cho file đó — đọc song song thì nhỏ hơn 'giay'), 'luc' (giờ đọc);
    tien_do(i, n, tên) gọi trước mỗi file đọc lần lượt, sau(i, n, tên, mục) gọi khi một file xong. LLM không trả lời một lần → ngừng
    hỏi LLM cho phần còn lại (không chờ thử lại từng file). song_song > 1: đọc bằng chừng ấy TIẾN TRÌNH con (RapidOCR giữ khóa cả tiến
    trình nên luồng trong một tiến trình không chạy song song được), không quá toa_do.max_processes (CPU: nửa số luồng CPU; GPU:
    tran_gpu — theo bộ nhớ card) và không quá số việc; file dài hơn TRANG_MOT_DOAN trang chia thành các đoạn trang, mỗi đoạn một việc — MỘT
    file gộp hàng trăm trang cũng được các tiến trình cùng đọc (đo 13/11/2026, GPU CUDA: 2 tiến trình nhanh gấp ~1,6 lần đọc lần
    lượt); tiến trình con không chạy được → phần còn lại đọc lần lượt, thong_ke['song_song_hong'] = True. MỖI LUỒNG
    ĐỌC MỘT LUỒNG onnxruntime (luong, mặc định 1) — kể cả đọc lần lượt — nên song_song chính là số nhân CPU bị chiếm: người dùng
    10/11/2026 báo đồng nghiệp "full 100 % CPU kể cả giảm luồng" (trước đó mỗi tiến trình nhận nhân thật ÷ song_song luồng, đọc lần
    lượt thì onnxruntime tự lấy mọi nhân → giảm số luồng đọc không giảm CPU). Chạy GPU thì CPU còn nhẹ hơn. trang(tên, i, n): gọi trước
    mỗi TRANG của file đang đọc lần lượt (file gộp hàng trăm trang: tiến độ + Dừng giữa file); đọc song song: gọi mỗi khi xong một
    đoạn của file dài, i + 1 = số trang đã đọc xong. Kết thúc
    lượt (kể cả bị dừng / lỗi giữa chừng) ghi một file nhật ký đọc mã Excel trong thư mục cho các file vừa đọc (_luu_nhat_ky_doc):
    thong_ke['nhat_ky'] = tên file | None. → (bộ nhớ, số file LLM không trả lời)."""
    thu_muc = Path(thu_muc)
    luong = luong or 1
    tep = ds_pdf(thu_muc)
    kho = {t: m for t, m in doc_kho_nho(thu_muc).items() if (thu_muc / t).is_file()}
    can = [p for p in tep if not _con_dung(p, kho.get(p.name)) or (llm and _chua_hoi_llm(kho[p.name]))]
    bat_dau = time.perf_counter()
    dem = {'llm_hong': 0, 'xong': 0, 'moc': bat_dau}
    vua_doc = []

    def muc_moi(p, kq, giay):
        cu = kho.get(p.name) or {}
        chot = cu.get('chot')                            # đọc lại (doc_lai_tu_dau): giữ mã người dùng đã duyệt
        muc = {'dau': _dau(p), 'kieu': KIEU_DOC, **_phan_nho(kq), 'so_trang': kq.get('so_trang'),
               'giay': round(giay, 1), 'luc': datetime.now().strftime('%Y-%m-%d %H:%M:%S'), **({'chot': chot} if chot else {})}
        if kq.get('gcn'):
            da_tach = {g.get('trang'): g for g in cu.get('gcn') or [] if g.get('da_tach')}     # đọc lại: GCN đã tách ra file riêng vẫn là đã tách
            muc['gcn'] = [{**_phan_nho(g), **{k: da_tach[g['trang']][k] for k in ('da_tach', 'chot') if g['trang'] in da_tach and k in da_tach[g['trang']]}}
                          for g in kq['gcn']]
        return muc

    def xong(p, muc):
        """Một file xong phần RapidOCR: hỏi LLM (nếu bật), cộng thời gian thực, ghi bộ nhớ, gọi lại trang."""
        for g in _chua_hoi_llm(muc) if llm else ():
            if not dem['llm_hong']:
                t0 = time.perf_counter()
                g['llm'] = doi_chieu_llm(base64.b64decode(g['anh']), transcribe)
                muc['giay_llm'] = round(muc.get('giay_llm', 0) + time.perf_counter() - t0, 1)
            if dem['llm_hong'] or g['llm'] is None:      # LLM không trả lời: file này (và các file sau) tính là chưa đối chiếu, không hỏi tiếp
                dem['llm_hong'] += 1
                break
        luc = time.perf_counter()
        muc['giay_thuc'] = round(muc.get('giay_thuc', 0) + luc - dem['moc'], 1)
        dem['moc'] = luc
        kho[p.name] = muc
        _luu_kho_nho(thu_muc, kho)
        vua_doc.append(p.name)
        if sau:
            sau(dem['xong'], len(can), p.name, muc)
        dem['xong'] += 1

    phai_doc = [p for p in can if not _con_dung(p, kho.get(p.name))]
    k = max(1, min(int(song_song or 1), _tien_trinh_toi_da(cau_hinh_may()['luong']))) if int(song_song or 1) > 1 and phai_doc else 1
    trang_cua = {p.name: so_trang_pdf(p) for p in phai_doc} if k > 1 else {}      # file dài chia đoạn: cần số trang trước khi giao việc
    k = max(1, min(k, sum(max(1, -(-n // TRANG_MOT_DOAN)) for n in trang_cua.values())))
    da_xong, hong = set(), False
    try:
        if k > 1:
            try:
                pool = ProcessPoolExecutor(max_workers=k, initializer=_khoi_dong_tien_trinh, initargs=(luong,))
            except (OSError, ValueError):
                pool, hong = None, True
            if pool is not None:
                try:
                    viec, dai = {}, {}                   # dai: tên file dài → {'n': số trang, 'doan': {trang đầu: kết quả đoạn}, 'so_doan', 'giay'}
                    with _khong_nap_lai_module_chinh():  # tiến trình con được tạo dần trong các lần submit đầu
                        for p in phai_doc:
                            n = trang_cua[p.name]
                            if n > TRANG_MOT_DOAN:       # file dài (file gộp 346 trang, 13/11/2026): mỗi đoạn trang một việc, các tiến trình cùng đọc
                                dai[p.name] = {'n': n, 'doan': {}, 'so_doan': len(range(0, n, TRANG_MOT_DOAN)), 'giay': 0.0}
                                for tu in range(0, n, TRANG_MOT_DOAN):
                                    viec[pool.submit(_doc_doan_trong_tien_trinh, str(p), tu, tu + TRANG_MOT_DOAN)] = (p, tu)
                            else:
                                viec[pool.submit(_doc_trong_tien_trinh, str(p))] = (p, None)
                    for f in as_completed(viec):
                        p, tu = viec[f]
                        try:
                            kq, giay = f.result()
                        except (BrokenExecutor, OSError, ImportError, pickle.PicklingError):
                            hong = True                  # tiến trình con không chạy được: phần còn lại đọc lần lượt bên dưới
                            break
                        if tu is not None:
                            d = dai[p.name]
                            d['doan'][tu] = kq
                            d['giay'] += giay
                            if len(d['doan']) < d['so_doan']:
                                if trang:                # tiến độ + Dừng giữa file dài: số trang đã đọc xong (các đoạn xong không theo thứ tự)
                                    trang(p.name, sum(len(x or ()) for x in d['doan'].values()) - 1, d['n'])
                                continue
                            cac = [d['doan'][t] for t in sorted(d['doan'])]
                            giay = d['giay']
                            kq = (_khong_ma('pdf_loi' if toa_do.has_rapidocr() else 'khong_rapidocr') if any(c is None for c in cac)
                                  else _ghep_gcn([t for c in cac for t in c]))
                        xong(p, muc_moi(p, kq, giay))    # OSError ở đây là lỗi GHI kho nhớ (đĩa đầy…): ném ra, không đổ cho tiến trình con (11/11/2026)
                        da_xong.add(p.name)
                except (BrokenExecutor, OSError, ImportError, pickle.PicklingError):
                    hong = True                          # lỗi ngay lúc submit (tiến trình con không khởi động được)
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
                kq = doc_ma_pdf(p, luong, **({'bao_trang': lambda i, n, ten=p.name: trang(ten, i, n)} if trang else {}))
                muc = muc_moi(p, kq, time.perf_counter() - t0)
            xong(p, muc)
    finally:                                             # dừng / lỗi giữa chừng: phần đã đọc vẫn có nhật ký
        ten_nk = None
        if vua_doc:
            try:
                ten_nk = _luu_nhat_ky_doc(thu_muc, kho, vua_doc)
            except OSError:                              # thư mục không ghi được: việc đọc vẫn xong, bộ nhớ đã có kết quả
                pass
        if thong_ke is not None:
            thong_ke['nhat_ky'] = ten_nk
    giay = time.perf_counter() - bat_dau
    if phai_doc and not llm and not hong:                # số đo tốc độ của máy: chỉ lượt đọc trọn bằng RapidOCR, không lẫn thời gian model OCR
        so_trang = [(kho.get(p.name) or {}).get('so_trang') or 0 for p in phai_doc]
        ghi_toc_do(k, len(phai_doc), giay, sum(so_trang) if all(so_trang) else 0)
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
    """Bộ nhớ → {khóa dòng (_don_vi): (mã đề xuất | '', cần kiểm, lý do, mô tả máy đọc)}: mã RapidOCR, so với LLM (nếu đã hỏi) và xét
    tiền tố lẻ (tính trên mọi GCN của thư mục, kể cả từng GCN trong file gộp). Mục có 'chot' (mã người dùng đã duyệt ở lần đổi tên /
    tách trước, kể cả mã sửa tay) → đề xuất đúng mã đó, không hỏi lại."""
    ra = {}
    for ten, m in _don_vi(kho).items():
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
    """Mỗi PDF một dòng — file có từ hai GCN thì MỖI GCN một dòng ('tach': True: bấm Đổi tên là cắt các trang 'cac_trang' của GCN đó ra
    file <Mã>.pdf) — {'ten' (file đang có), 'khoa' (khóa dòng: tên file, dòng tách '<tên>|<thứ tự>'), 'tach', 'trang' ('9–10' | ''),
    'cac_trang', 'ma_may' (đề xuất), 'ma' (đang dùng), 'ten_moi', 'tinh_trang' (khóa TEN_TINH_TRANG), 'ghi_chu', 'doi', 'nguon',
    'may_doc', 'anh' (base64 JPEG | '')}. sua: {khóa dòng: {'ma': chữ người gõ, 'doi': bool ô tick}} từ bảng trên trang — gõ mã
    khác đề xuất = Sửa tay; sửa mã ở dòng chưa tick sẵn thì coi là đồng ý đổi. Mặc định chỉ dòng Chắc được tick. gcn: tên mới có đuôi
    "-GCN" (ten_theo_ma) — Đã đúng tên / Trùng tên mới tính theo kiểu tên đang chọn. GCN đã tách ở lần trước → 'da_tach'. Mỗi dòng còn
    mang các khóa NEN (phần chỉ thư mục + bộ nhớ đọc mã cho biết) — tinh_lai dựng lại kế hoạch với ô sửa khác từ chính các dòng này."""
    return tinh_lai(_dong_nen(thu_muc, kho), sua, gcn, ten_trong_trung(thu_muc))


NEN = ('ten', 'khoa', 'tach', 'cac_trang', 'anh', 'may_doc', 'ma_may', 'da_doc', 'da_tach', 'kiem', 'ghi_chu_may')


def _dong_nen(thu_muc, kho):
    """Phần của ke_hoach phải có thư mục + bộ nhớ đọc mã: mỗi dòng kế hoạch một dict theo NEN — 'ma_may' (mã đề xuất; GCN đã tách: mã đã
    dùng), 'da_doc' (file có mục bộ nhớ còn dùng được), 'da_tach' (tên file đã tách ra | ''), 'kiem' (đề xuất cần kiểm), 'ghi_chu_may'
    (lý do cần kiểm) — chưa xét ô sửa, kiểu tên, trùng tên (tinh_lai làm nốt)."""
    thu_muc = Path(thu_muc)
    de_xuat = _de_xuat(kho)
    nen = []

    def mot_dong(ten, khoa, muc, tach):
        d = {'ten': ten, 'khoa': khoa, 'tach': tach, 'cac_trang': [], 'anh': '', 'may_doc': '', 'ma_may': '', 'da_doc': muc is not None,
             'da_tach': '', 'kiem': False, 'ghi_chu_may': ''}
        nen.append(d)
        if muc is None:
            return
        d['cac_trang'] = list(muc.get('cac_trang') or ([muc['trang']] if tach and muc.get('trang') else []))
        d['anh'] = muc.get('anh') or ''
        if muc.get('da_tach'):
            d.update(da_tach=muc['da_tach'], ma_may=muc.get('chot') or muc.get('ma') or '')
            return
        d['ma_may'], d['kiem'], ly_do, d['may_doc'] = de_xuat[khoa]
        d['ghi_chu_may'] = _ghi_chu(ly_do, muc) if d['kiem'] else ''

    for p in ds_pdf(thu_muc):
        muc = kho.get(p.name) if _con_dung(p, kho.get(p.name)) else None
        if muc and muc.get('gcn'):
            for k, g in enumerate(muc['gcn']):
                mot_dong(p.name, f'{p.name}|{k}', g, True)
        else:
            mot_dong(p.name, p.name, muc, False)
    return nen


def ten_trong_trung(thu_muc):
    """Tên (chữ thường) các file đang nằm trong thư mục con THU_MUC_TRUNG — file trùng mã chuyển vào đó không được đè lên."""
    trung_dir = Path(thu_muc) / THU_MUC_TRUNG
    return {p.name.lower() for p in trung_dir.iterdir()} if trung_dir.is_dir() else set()


def tinh_lai(nen, sua=None, gcn=False, trung_da_co=()):
    """ke_hoach không cần thư mục: `nen` là dòng của _dong_nen, hoặc chính các dòng của một kế hoạch đã lập (chúng giữ nguyên các khóa
    NEN) — máy chủ trung tâm tính lại kế hoạch theo ô sửa trên bảng trong khi thư mục nằm ở máy thợ (17/11/2026). trung_da_co: tên file
    đang có trong THU_MUC_TRUNG (ten_trong_trung). Cùng quy tắc, cùng kết quả với ke_hoach."""
    dong = []
    for n in nen:
        ten, khoa, tach, ma, kiem = n['ten'], n['khoa'], n['tach'], n['ma_may'], n['kiem']
        s = (sua or {}).get(khoa) or {}
        d = {**{k: n[k] for k in NEN}, 'cac_trang': list(n['cac_trang']), 'trang': _khoang_trang(n['cac_trang']), 'ma': '', 'ten_moi': '',
             'tinh_trang': 'chua_doc', 'ghi_chu': '', 'doi': False, 'nguon': 'Máy đọc', '_chac': False}
        dong.append(d)
        if not n['da_doc']:
            continue
        if n['da_tach']:
            d.update(ma=ma, tinh_trang='da_tach', ghi_chu=f'Đã tách thành {n["da_tach"]}')
            continue
        d.update(ma=ma, tinh_trang='khong_ma' if not ma else 'can_kiem' if kiem else 'chac', ghi_chu=n['ghi_chu_may'])
        tick_san = bool(ma) and not kiem and (tach or ten_theo_ma(ma, gcn) != ten)      # dòng Chắc (chưa đúng tên) được tick sẵn trên bảng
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
            if not tach and d['ten_moi'] == ten:
                d.update(tinh_trang='da_dung', ghi_chu='')
    _xu_ly_trung({str(t).lower() for t in trung_da_co}, dong)
    for d in dong:
        del d['_chac']
        if d['tinh_trang'] not in DOI_DUOC:
            d['doi'] = False
    return dong


def _xu_ly_trung(da_co, dong):
    """Nhiều file cùng tên mới (cùng mã). Người dùng chốt 10/11/2026: MỘT file giữ tên <Mã>.pdf (file đang mang sẵn tên đó, không thì
    file đứng trước theo thứ tự tên), các file còn lại chuyển vào thư mục con THU_MUC_TRUNG thành '<Mã> (2).pdf', '<Mã> (3).pdf'… và nhật ký
    ghi Trùng — CHỈ khi mọi file trong nhóm đều chắc (Chắc / Sửa tay / Cần kiểm đã tick / Đã đúng tên mà máy đọc chắc): hai file cùng mã
    có thể do máy đọc sai một file, file Cần kiểm chưa ai xem không được giấu vào _trung. Còn lại (có file Cần kiểm, file giữ tên bị bỏ tick, tên bị một file khác
    chưa đọc / sắp đổi đi chiếm) → 'trung', không đổi, người xem. Nhóm có dòng TÁCH (GCN cắt ra từ file gộp) không tự chuyển vào _trung:
    hai GCN cùng mã trong một file gộp gần như chắc là máy đọc nhầm một bìa → 'trung', người sửa mã. GCN đã tách không tính.
    da_co: tập tên (chữ thường) đang có trong THU_MUC_TRUNG (ten_trong_trung) — hàm thêm tên mới cấp vào tập này."""
    nhom = {}
    for d in dong:
        if d['ten_moi'] and d['tinh_trang'] != 'da_tach':
            nhom.setdefault(d['ten_moi'].lower(), []).append(d)
    theo_ten = {d['ten'].lower(): {} if d['tach'] else d for d in dong}       # file gộp không phải một dòng: {} không nằm trong nhóm nào
    nhan = lambda x: x['ten'] + (f' (trang {x["trang"]})' if x['tach'] else '')
    for moi, ds in nhom.items():
        chu = theo_ten.get(moi)                                              # file đang mang đúng tên này (nếu có)
        if chu is not None and chu not in ds:                                # file đó đọc ra mã khác / chưa đọc: không ghi đè
            for d in ds:
                d.update(tinh_trang='trung', ghi_chu=f'Thư mục đã có file {d["ten_moi"]}')
            continue
        if len(ds) == 1:
            continue
        giu = chu or ds[0]
        if any(d['tach'] for d in ds) or not all(d['_chac'] for d in ds) or (giu is not chu and not giu['doi']):
            for d in ds:
                if d['tinh_trang'] != 'da_dung':
                    khac = [nhan(x) for x in ds if x is not d]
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


def nhan_dong(d):
    """Tên hiện tại của một dòng kế hoạch: tên file; GCN trong file gộp kèm trang ('001.pdf (trang 3–4)')."""
    return d['ten'] + (f' (trang {d["trang"]})' if d['tach'] else '')


def tom_tat_ke_hoach(kh):
    """Kế hoạch → khối đổi tên dưới bảng: {'tom_tat' (câu markdown "Sẽ đổi tên **K** file · …"), 'chu_thich' ([{ten, ghi_chu}] của dòng
    Mã gõ sai dạng / Trùng tên mới), 'se_doi', 'so_tach', 'xem_truoc' ([{ten, ten_moi, nguon}] các dòng sẽ đổi)} — dùng chung cho trang
    trên máy (ui/api/routers/doi_ten_gcn.py) và bản chạy ở máy thợ (trung_tam/may_tho.py)."""
    se_doi = [d for d in kh if d['doi']]
    so_tach = sum(1 for d in se_doi if d['tach'])
    dem = Counter(d['tinh_trang'] for d in kh)
    chua_tick = sum(1 for d in kh if d['tinh_trang'] == 'can_kiem' and not d['doi'])
    so_chuyen = sum(1 for d in se_doi if d['tinh_trang'] == 'trung_chuyen')
    phan = [f'Sẽ đổi tên **{len(se_doi) - so_chuyen - so_tach}** file']
    if so_tach:
        phan.append(f'tách **{so_tach}** GCN ra file riêng (file gốc tách đủ mọi GCN thì chuyển vào thư mục {THU_MUC_GOC})')
    if so_chuyen:
        phan.append(f'chuyển **{so_chuyen}** file trùng mã vào thư mục {THU_MUC_TRUNG}')
    if chua_tick:
        phan.append(f'{chua_tick} dòng Cần kiểm chưa tick')
    for k, cau in (('khong_ma', 'chưa có mã'), ('ma_sai', 'mã gõ sai dạng'), ('trung', 'trùng tên mới'), ('da_dung', 'đã đúng tên'),
                   ('da_tach', 'GCN đã tách'), ('chua_doc', 'chưa đọc')):
        if dem[k]:
            phan.append(f'{dem[k]} {cau}')
    return {'tom_tat': ' · '.join(phan), 'se_doi': len(se_doi), 'so_tach': so_tach,
            'chu_thich': [{'ten': nhan_dong(d), 'ghi_chu': d['ghi_chu']} for d in kh if d['tinh_trang'] in ('ma_sai', 'trung')],
            'xem_truoc': [{'ten': nhan_dong(d), 'ten_moi': d['ten_moi'], 'nguon': d['nguon']} for d in se_doi]}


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
    + model), giờ đọc. ket_qua None → theo riêng RapidOCR (bảng chạy trực tiếp lúc đang đọc, chưa xét cả lô). File có từ hai GCN (mục
    có 'gcn', bảng chạy trực tiếp) → một dòng tóm tắt: thấy bao nhiêu GCN, bao nhiêu đọc ra mã."""
    if muc.get('gcn'):
        co_ma = sum(1 for g in muc['gcn'] if g.get('ma'))
        chac = sum(1 for g in muc['gcn'] if g.get('ma') and not g.get('can_kiem'))
        return {'Tên file': ten, 'Mã máy đọc': f'{len(muc["gcn"])} GCN', 'Phiếu': None, 'Điểm': None, 'Trang': f'{muc.get("so_trang") or ""} trang',
                'Kết quả': f'File gộp {len(muc["gcn"])} GCN — đọc ra mã {co_ma} (chắc {chac}); mỗi GCN một dòng ở bảng dưới',
                'Model OCR đọc': '', 'Giây': muc.get('giay'), 'Đọc lúc': muc.get('luc') or ''}
    ma = muc.get('ma') or ''
    p = (muc.get('phieu') or {}).get(ma) or {}
    if ket_qua is None:
        ly = _ghi_chu(muc.get('ly_do') or '', muc)
        ket_qua = ('Cần kiểm' if muc.get('can_kiem') else 'Chắc') if ma else 'Chưa có mã'
        ket_qua += f': {ly}' if ly and (muc.get('can_kiem') or not ma) else ''
    giay = muc.get('giay')
    return {'Tên file': ten, 'Mã máy đọc': ma, 'Kết quả': ket_qua, 'Phiếu': p.get('phieu') if ma else None, 'Điểm': p.get('diem') if ma else None,
            'Trang': _khoang_trang(muc['cac_trang']) if len(muc.get('cac_trang') or ()) > 1 else muc.get('trang'),     # '9–10'; một trang: số
            'Model OCR đọc': muc.get('llm') or '',
            'Giây': None if giay is None else round(giay + (muc.get('giay_llm') or 0), 1), 'Đọc lúc': muc.get('luc') or ''}


def nhat_ky_doc(thu_muc, kho):
    """Nhật ký đọc mã các PDF đang có trong thư mục, lấy từ bộ nhớ (còn nguyên sau F5 và sau khi đổi tên) → (tóm tắt, dòng từng file).
    Tóm tắt: 'tep' (số PDF), 'da_doc', 'ra_ma' / 'khong_ma' (RapidOCR có đọc ra mã không), 'chac' / 'can_kiem' (sau khi so model OCR và
    xét tiền tố lẻ; file đã đổi tên theo mã đã duyệt tính là chắc), 'giay' (tổng thời gian các file có số đo), 'co_giay' (số file có
    số đo — file đọc trước khi có nhật ký thì không có), 'trang' / 'giay_trang' (tổng số trang và tổng thời gian của các file có cả
    số đo lẫn số trang — để tính giây mỗi TRANG: file 12 trang với file 346 trang không so được theo file). File có từ hai GCN: 'tep' / 'da_doc' / thời gian vẫn đếm theo FILE, còn
    'ra_ma' / 'khong_ma' / 'chac' / 'can_kiem' và các dòng đếm theo từng GCN (số giây của file ghi ở dòng GCN đầu)."""
    thu_muc = Path(thu_muc)
    de, tt, dong = _de_xuat(kho), Counter(), []
    for p in ds_pdf(thu_muc):
        tt['tep'] += 1
        muc = kho.get(p.name)
        if not _con_dung(p, muc):
            continue
        tt['da_doc'] += 1
        if muc.get('giay') is not None:
            giay = muc.get('giay_thuc', muc['giay'] + (muc.get('giay_llm') or 0))             # thời gian thực (đọc song song: nhỏ hơn tổng từng file)
            tt['co_giay'] += 1
            tt['giay'] += giay
            if muc.get('so_trang'):
                tt['trang'] += muc['so_trang']
                tt['giay_trang'] += giay
        for k, g in enumerate(muc.get('gcn') or [muc]):
            ma, kiem, ly_do, _ = de[f'{p.name}|{k}' if muc.get('gcn') else p.name]
            tt['ra_ma' if g.get('ma') else 'khong_ma'] += 1
            if ma:
                tt['can_kiem' if kiem and not g.get('da_tach') else 'chac'] += 1
            if g.get('da_tach'):
                ket_qua = f'Đã tách thành {g["da_tach"]}'
            elif g.get('chot'):
                ket_qua = f'Đã đổi tên theo mã {g["chot"]}'
            elif ma:
                ket_qua = f'Cần kiểm: {_ghi_chu(ly_do, g)}' if kiem else 'Chắc'
            else:
                ket_qua = 'Chưa có mã' + (f': {_ghi_chu(g.get("ly_do") or "", g)}' if g.get('ly_do') else '')
            dong.append(dong_doc(p.name, g if g is muc else {**g, 'giay': None if k else muc.get('giay'), 'luc': muc.get('luc')}, ket_qua))
    return {k: tt[k] for k in ('tep', 'da_doc', 'ra_ma', 'khong_ma', 'chac', 'can_kiem', 'giay', 'co_giay', 'trang', 'giay_trang')}, dong


def tom_tat_nhat_ky_doc(tt):
    """Tóm tắt của nhat_ky_doc → câu "**Nhật ký đọc mã** — đã đọc **M/N** file · ra mã … · không ra mã … · tổng …, trung bình …" trên
    khối Kết quả đọc từng file (trang trên máy; máy thợ trả lên bản web — 17/11/2026)."""
    phan = [f'đã đọc **{tt["da_doc"]}/{tt["tep"]}** file', f'ra mã **{tt["ra_ma"]}** (Chắc {tt["chac"]}, Cần kiểm {tt["can_kiem"]})',
            f'không ra mã **{tt["khong_ma"]}**']
    if tt['co_giay']:
        # theo TRANG khi biết số trang (người dùng 13/11/2026: "trung bình tận 44 giây" — lô có file 346 trang); mục đọc kiểu cũ: theo file
        tb = (f'{_so(tt["giay_trang"] / tt["trang"])} giây/trang ({_nghin(tt["trang"])} trang)' if tt['trang'] else
              f'{tt["giay"] / tt["co_giay"]:.1f}'.replace('.', ',') + ' giây/file')
        phan.append(f'tổng **{thoi_gian(tt["giay"])}**, trung bình {tb}'
                    + (f' ({tt["da_doc"] - tt["co_giay"]} file đọc trước đó chưa đo thời gian)' if tt['co_giay'] != tt['da_doc'] else ''))
    else:
        phan.append('thời gian: các file này đọc trước khi có số đo')
    return '**Nhật ký đọc mã** — ' + ' · '.join(phan)


def _luu_nhat_ky_doc(thu_muc, kho, cac_ten):
    """Ghi nhật ký của MỘT lượt Đọc mã ra Excel ngay trong thư mục: nhat_ky_doc_ma_<YYYYMMDD>_<HHMMSS>.xlsx, mỗi file vừa đọc một dòng
    (file có từ hai GCN: mỗi GCN một dòng kèm Trang) theo COT_NHAT_KY_DOC → tên file nhật ký. Thư mục không ghi được → OSError."""
    bay_gio, may, cac_ten = datetime.now(), ten_may(), set(cac_ten)
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = SHEET
    ws.append(COT_NHAT_KY_DOC)
    for c in ws[1]:
        c.font = Font(bold=True)
        c.fill = PatternFill('solid', fgColor='DDEBF7')
    for chu_cot, rong in zip('ABCDEFGHIJ', (20, 14, 28, 10, 14, 52, 8, 8, 16, 8)):
        ws.column_dimensions[chu_cot].width = rong
    ws.freeze_panes = 'A2'
    for d in nhat_ky_doc(thu_muc, kho)[1]:
        if d['Tên file'] in cac_ten:
            ws.append(excel_io.dong_chu(ws, [{'Thời điểm': d['Đọc lúc'] or f'{bay_gio:%Y-%m-%d %H:%M:%S}', 'Máy': may, **d}.get(c, '')
                                             for c in COT_NHAT_KY_DOC]))          # tên file / mã '=…' là ô chữ, không thành công thức
    goc_ten, so = f'{TIEN_TO_NHAT_KY_DOC}_{bay_gio:%Y%m%d_%H%M%S}', 1
    while (thu_muc / (ten := f'{goc_ten}{"" if so == 1 else f"_{so}"}.xlsx')).exists():          # hai lượt đọc trong cùng một giây
        so += 1
    wb.save(thu_muc / ten)
    return ten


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
    for chu_cot, rong in zip('ABCDEFGHI', (20, 14, 28, 10, 28, 14, 12, 52, 40)):
        ws.column_dimensions[chu_cot].width = rong
    ws.freeze_panes = 'A2'
    for d in dong:
        ws.append(excel_io.dong_chu(ws, [d.get(c, '') for c in COT]))     # tên file / mã '=…' là ô chữ: đọc lại không thành ô trống
    wb.save(tam)


class DaDoiChuaGhiDu(Exception):
    """Đổi tên đã chạy (kq: file nào đổi thật, file nào không) nhưng ghi bộ nhớ mã đã duyệt / file nhật ký SAU khi đổi bị lỗi. Không phải
    OSError: trang bắt OSError báo "Chưa đổi tên file nào" — sai, vì file đã đổi (10/11/2026). str(e) là câu tiếng Việt cho người dùng."""

    def __init__(self, cau, kq, ten_nk):
        super().__init__(cau)
        self.kq, self.ten_nk = kq, ten_nk


def _tach_trang(nguon, dich, cac_trang, dang_mo):
    """Chép các trang cac_trang (số trang từ 1) của PDF nguon thành file mới dich: chép nguyên đối tượng trang (ảnh quét không nén lại,
    đo 13/11/2026: 2 trang ~2 MB, 0,02 s), không sửa file nguồn, KHÔNG ghi đè (ghi file tạm cùng thư mục rồi os.rename — đích đã có thì
    lỗi). dang_mo: {đường dẫn: PdfDocument đang mở} — file gộp 173 GCN chỉ mở một lần; người gọi đóng."""
    import pypdfium2 as pdfium
    with config.KHOA_PDFIUM:
        goc = dang_mo.get(nguon)
        if goc is None:
            goc = dang_mo[nguon] = pdfium.PdfDocument(str(nguon))
        moi = pdfium.PdfDocument.new()
        fd, tam = tempfile.mkstemp(dir=dich.parent, prefix='tach.', suffix='.tmp')
        os.close(fd)
        try:
            moi.import_pages(goc, [t - 1 for t in cac_trang])
            if not cac_trang or len(moi) != len(cac_trang):
                raise ValueError('không chép đủ trang')
            moi.save(tam)
            if dich.exists():
                raise FileExistsError(str(dich))
            os.rename(tam, dich)
        finally:
            moi.close()
            if os.path.exists(tam):
                os.remove(tam)


def doi_ten(thu_muc, cac_dong):
    """Đổi tên các dòng kế hoạch có 'doi' (os.rename trong cùng thư mục, không ghi đè), chuyển mục bộ nhớ sang tên mới kèm 'chot' = mã
    đã dùng, và ghi MỘT file nhật ký riêng cho lần bấm này (mỗi dòng một file được đổi / không đổi được kèm lý do). Dòng TÁCH ('tach' —
    GCN trong file có từ hai GCN): cắt các trang 'cac_trang' của file 'ten' thành file 'ten_moi' (_tach_trang), ghi 'da_tach' vào mục
    GCN đó trong bộ nhớ và thêm mục cho file mới (đã chốt mã — lần sau là Đã đúng tên, không đọc lại); file gốc mà MỌI GCN đã tách thì
    chuyển nguyên vẹn vào THU_MUC_GOC (một dòng nhật ký), còn GCN chưa tách thì ở lại để tách tiếp. Dòng trùng mã
    (trung_chuyen) làm SAU các dòng đổi tên, chuyển vào THU_MUC_TRUNG chỉ khi file giữ tên đã mang tên đó (file giữ tên đổi hỏng → để
    nguyên, ghi lý do); bộ nhớ bỏ mục của file đã chuyển.
    → ([(tên cũ, tên mới, lỗi | '')], tên file nhật ký | None khi không có dòng nào để đổi) — dòng tách: tên cũ là file gộp, file gốc
    chuyển đi: tên mới '<THU_MUC_GOC>/<tên>'. Thư mục không ghi được → OSError, CHƯA đổi
    file nào (file nhật ký tạm được tạo trước khi đổi). Đã đổi được ít nhất một file mà ghi bộ nhớ / nhật ký sau đó lỗi → DaDoiChuaGhiDu
    mang kết quả thật (vẫn thử ghi phần còn lại); không file nào đổi được thì lỗi ghi ném nguyên như cũ."""
    thu_muc = Path(thu_muc)
    thu_tu = lambda d: 2 if d['tinh_trang'] == 'trung_chuyen' else 1 if d.get('tach') else 0
    viec = sorted((d for d in cac_dong if d.get('doi') and d.get('tinh_trang') in DOI_DUOC), key=thu_tu)
    if not viec:
        return [], None
    bay_gio = datetime.now()
    fd, tam = tempfile.mkstemp(dir=thu_muc, prefix=TIEN_TO_NHAT_KY + '.', suffix='.tmp')
    os.close(fd)
    dang_mo = {}
    try:
        kho = doc_kho_nho(thu_muc)
        luc, may, kq, nhat_ky = bay_gio.strftime('%Y-%m-%d %H:%M:%S'), ten_may(), [], []
        for d in viec:
            nguon, dich = thu_muc / d['ten'], thu_muc / d['ten_moi']
            chuyen, tach = d['tinh_trang'] == 'trung_chuyen', bool(d.get('tach'))
            loi = ''
            if not nguon.is_file():
                loi = 'không còn file này trong thư mục'
            elif chuyen and not (thu_muc / d['giu']).is_file():
                loi = f'chưa có file {d["giu"]} giữ mã này nên chưa chuyển'
            elif dich.exists() and (tach or not os.path.samefile(nguon, dich)):
                loi = f'thư mục {THU_MUC_TRUNG} đã có file cùng tên' if chuyen else 'thư mục đã có file cùng tên'
            elif tach:
                try:
                    _tach_trang(nguon, dich, d['cac_trang'], dang_mo)
                except PermissionError:
                    loi = 'file đang mở ở chương trình khác'
                except Exception:                                            # pdfium ném lỗi riêng theo bản; file hỏng, đĩa đầy
                    loi = 'không cắt được các trang này ra file mới'
            else:
                try:
                    if chuyen:
                        dich.parent.mkdir(exist_ok=True)
                    os.rename(nguon, dich)
                except PermissionError:
                    loi = 'file đang mở ở chương trình khác'
                except OSError:
                    loi = 'máy không cho đổi tên file'
            if not loi and tach:
                g = muc_cua(kho, d['khoa'])
                if g is not None and g is not kho.get(d['khoa']):
                    g.update(da_tach=d['ten_moi'], chot=d['ma'])
                    kho[d['ten_moi']] = {**g, 'dau': _dau(dich), 'kieu': KIEU_DOC, 'trang': 1, 'luc': luc, 'so_trang': len(d['cac_trang']),
                                         'cac_trang': list(range(1, len(d['cac_trang']) + 1))}
                    del kho[d['ten_moi']]['da_tach']
            elif not loi and d['ten'] in kho:
                muc = kho.pop(d['ten'])
                if not chuyen:                                               # file chuyển vào _trung: ra khỏi thư mục, bỏ khỏi bộ nhớ
                    kho[d['ten_moi']] = {**muc, 'chot': d['ma']}             # nhớ mã đã duyệt: lần sau không đề xuất lại mã máy đọc
            kq.append((d['ten'], d['ten_moi'], loi))
            xong = f'Trùng mã với {d["giu"]} — đã chuyển vào {THU_MUC_TRUNG}' if chuyen else 'Đã tách ra file riêng' if tach else 'Đã đổi'
            nhat_ky.append({'Thời điểm': luc, 'Máy': may, 'Tên cũ': d['ten'], 'Trang': d['trang'] if tach else '', 'Tên mới': d['ten_moi'],
                            'Mã GCN': d['ma'], 'Nguồn mã': d['nguon'], 'Máy đọc': d['may_doc'],
                            'Kết quả': f'Không {"tách" if tach else "đổi"}: {loi}' if loi else xong})
        with config.KHOA_PDFIUM:                                             # đóng file gộp trước khi chuyển nó đi (Windows khóa file đang mở)
            for doc in dang_mo.values():
                doc.close()
            dang_mo.clear()
        for ten in dict.fromkeys([d['ten'] for d in viec if d.get('tach')]):     # file gộp vừa tách: đủ mọi GCN → chuyển file gốc vào _goc
            gcn = (kho.get(ten) or {}).get('gcn') or []
            if not gcn or not all(g.get('da_tach') for g in gcn) or not (thu_muc / ten).is_file():
                continue
            goc_dir, so, ten_goc = thu_muc / THU_MUC_GOC, 2, ten
            while (goc_dir / ten_goc).exists():
                ten_goc, so = f'{Path(ten).stem} ({so}){Path(ten).suffix}', so + 1
            loi = ''
            try:
                goc_dir.mkdir(exist_ok=True)
                os.rename(thu_muc / ten, goc_dir / ten_goc)
                del kho[ten]
            except PermissionError:
                loi = 'file đang mở ở chương trình khác'
            except OSError:
                loi = 'máy không cho chuyển file'
            kq.append((ten, f'{THU_MUC_GOC}/{ten_goc}', loi))
            nhat_ky.append({'Thời điểm': luc, 'Máy': may, 'Tên cũ': ten, 'Trang': '', 'Tên mới': f'{THU_MUC_GOC}/{ten_goc}', 'Mã GCN': '',
                            'Nguồn mã': '', 'Máy đọc': '', 'Kết quả': f'Đã tách đủ {len(gcn)} GCN nhưng không chuyển được file gốc: {loi}' if loi
                            else f'Đã tách đủ {len(gcn)} GCN — file gốc chuyển vào {THU_MUC_GOC}'})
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
        with config.KHOA_PDFIUM:
            for doc in dang_mo.values():
                doc.close()
        if os.path.exists(tam):
            os.remove(tam)
    return kq, ten_nk


def cau_ket_qua_doi(kh, kq, ten_nk, canh_bao=''):
    """Kết quả doi_ten (kq, tên file nhật ký) của kế hoạch kh → câu cho người dùng {'thanh_cong' ('' khi không file nào đổi được),
    'canh_bao' (câu của DaDoiChuaGhiDu), 'loi': [mỗi file không đổi / tách / chuyển được một câu]} — dùng chung cho trang trên máy
    (ui/api/routers/doi_ten_gcn.py) và bản chạy ở máy thợ (trung_tam/tho_doi_ten.py)."""
    xong, hong = [k for k in kq if not k[2]], [k for k in kq if k[2]]
    cap_tach = {(d['ten'], d['ten_moi']) for d in kh if d['tach']}
    chuyen = sum(1 for k in xong if k[1].startswith(THU_MUC_TRUNG + '/'))
    goc = sum(1 for k in xong if k[1].startswith(THU_MUC_GOC + '/'))
    tach = sum(1 for k in xong if tuple(k[:2]) in cap_tach)
    doi = len(xong) - chuyen - goc - tach
    phan = [f'Đã đổi tên {doi} file'] if doi or not tach else []
    if tach:
        phan.append(('tách' if phan else 'Đã tách') + f' {tach} GCN ra file riêng'
                    + (f' (chuyển {goc} file gốc đã tách đủ vào thư mục {THU_MUC_GOC})' if goc else ''))
    if chuyen:
        phan.append(f'chuyển {chuyen} file trùng mã vào thư mục {THU_MUC_TRUNG}')
    loai_viec = lambda cu, moi: 'tách' if (cu, moi) in cap_tach else 'chuyển' if moi.startswith(THU_MUC_GOC + '/') else 'đổi'
    return {'thanh_cong': (', '.join(phan) + (f' — nhật ký của lần này: {ten_nk}.' if ten_nk else '.')) if xong else '',
            'canh_bao': canh_bao + '.' if canh_bao else '',
            'loi': [f'Không {loai_viec(cu, moi)} được {cu} → {moi}: {ly_do}.' for cu, moi, ly_do in hong]}
