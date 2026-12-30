"""Đổi tên PDF hồ sơ quét theo mã GCN — THÍ ĐIỂM (10/11/2026; trang Đổi tên theo mã GCN — ui/api/routers/doi_ten_gcn.py, chưa nối vào Bước 0 / Bước 4).

Người dùng: hồ sơ quét về mang tên số thứ tự / tên sai ("061.pdf") → đặt lại theo số phát hành GCN ("CI540241.pdf"), có nhật ký.
Mỗi PDF nằm NGAY trong thư mục là một hồ sơ quét gộp (GCN + đơn + giấy tờ khác): không tách file, không vào thư mục con, không sửa nội
dung.

Đọc mã (read_pdf_code): dựng TỪNG trang cạnh dài CANH px, một lượt RapidOCR để nhận trang bìa GCN (_page_kind: dòng tiêu đề "GIẤY CHỨNG
NHẬN" đứng riêng, hoặc có số phát hành); trang bìa → may_chu/code_suggestion.read_code (RapidOCR bỏ phiếu đa biến thể, offline) → cắt ảnh quanh
dòng mã (kq['khung']) cho người so bằng mắt. Người dùng 13/11/2026: GCN nằm lẫn ở giữa / cuối file hồ sơ (đơn, quyết định, biên bản
đứng trước), có file gộp nhiều GCN (một file 346 trang = 173 GCN) → quét mọi trang, không chỉ hai trang đầu. Mỗi GCN = trang bìa + các
trang mặt trong liền sau. File có MỘT GCN: đổi tên cả file như trước (giữ đủ giấy tờ). File có TỪ HAI GCN: mỗi GCN một dòng kế hoạch
(khóa '<tên file>|<thứ tự>'), bấm Đổi tên thì cắt riêng các trang của GCN đó thành <Mã>.pdf (_split_page — chép nguyên trang, không nén
lại ảnh, không sửa file gốc); file gốc tách đủ mọi GCN thì chuyển vào thư mục con ROOT_FOLDER. Đo 13/11/2026 (GPU): ~0,9 s/trang để
nhận bìa + ~2 s mỗi bìa để đọc mã; file 346 trang nhận đủ 173/173 bìa, 172/173 trang mặt trong (trang còn lại quá nhiễu — trang liền
sau bìa chỉ cần một từ khóa). Đo 10/11/2026 trên 62 PDF quét thật (GCN mẫu 2009, trang quét A3
mở đôi): mã đề xuất đúng 61/62; ca sai lại là ca "chắc" 4/4 phiếu — chữ I mất chân đọc thành L ("CI 540198" → "CL 540198"),
3 ca cùng kiểu khác được bắt là nhiều ứng viên. Người dùng chốt 10/11/2026: RapidOCR vẫn là máy đọc CHÍNH (mã đề xuất luôn là mã
RapidOCR), LLM tắt sẵn, chỉ bật để so sánh. Hai lớp chặn:
- reconcile_llm (tùy chọn): gửi RIÊNG ảnh cắt dòng mã (chỉ có số sê-ri, không có tên / CCCD) cho LLM đọc lại (ocr/llm_ocr.transcribe,
  1–2 s/ảnh; 6/6 ca thử đọc đúng, kể cả ca RapidOCR sai). Hai máy đọc trùng → chắc; khác → cần kiểm, ghi chú nêu mã LLM đọc.
- odd_prefix: chữ đầu mã chỉ gặp MỘT lần trong thư mục trong khi chữ đầu khác gặp ≥ COMMON_PREFIX lần → cần kiểm (bắt "CL" giữa
  57 "CI" khi không có LLM).
Đổi tên (rename): os.rename trong cùng thư mục, KHÔNG ghi đè (đích đã có → bỏ qua, ghi lý do); tên mới <Mã>.pdf, bật Nối -GCN vào tên
thì <Mã>-GCN.pdf; nhiều file cùng mã mà file nào cũng chắc → một file giữ tên, các file còn lại chuyển vào thư mục con _trung thành
<Mã> (2).pdf… (_process_duplicates); MỖI LẦN bấm Đổi tên ghi một file nhật ký riêng nhat_ky_doi_ten_<ngày>_<giờ>.xlsx ngay trong thư mục (mỗi file một dòng:
tên cũ → tên mới, mã, nguồn mã, máy đọc gì; GCN tách ra thêm cột Trang, file gốc chuyển vào ROOT_FOLDER một dòng). MỖI LƯỢT Đọc mã cũng
ghi một file nhat_ky_doc_ma_<ngày>_<giờ>.xlsx trong thư mục (người dùng 13/11/2026: mọi thay đổi, mọi lần chạy đều ghi ra Excel).
Kết quả đọc nhớ ở data/_he_thong/doi_ten/<băm đường dẫn>.json theo (tên, cỡ, mtime) kèm
thời gian đọc: mở lại trang không OCR lại, cuối trang có nhật ký đọc mã (read_journal). Đọc song song (read_folder song_song=k) bằng k tiến
trình con; machine_config / parallel_suggestion cho trang gợi ý số luồng đọc theo CPU và RAM của máy — k không quá toa_do.max_processes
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
from quy_chu import name_machine

JOURNAL_PREFIX = 'nhat_ky_doi_ten'       # mỗi lần bấm Đổi tên một file <tiền tố>_<ngày>_<giờ>.xlsx trong thư mục
READ_JOURNAL_PREFIX = 'nhat_ky_doc_ma'    # mỗi lượt Đọc mã một file <tiền tố>_<ngày>_<giờ>.xlsx trong thư mục (13/11/2026)
SHEET = 'NHAT KY'
COLUMN = ['Thời điểm', 'Máy', 'Tên cũ', 'Trang', 'Tên mới', 'Mã GCN', 'Nguồn mã', 'Máy đọc', 'Kết quả']     # Trang: các trang GCN cắt ra từ file Tên cũ
READ_JOURNAL_COLUMN = ['Thời điểm', 'Máy', 'Tên file', 'Trang', 'Mã máy đọc', 'Kết quả', 'Phiếu', 'Điểm', 'Model OCR đọc', 'Giây']
READ_KIND = 2                        # dấu của mục bộ nhớ đọc theo cách quét MỌI trang (13/11/2026); mục kiểu cũ (chỉ 2 trang đầu) mà không ra mã → đọc lại
EDGE = 2800                         # cạnh dài ảnh trang dựng từ PDF: trang quét A3 mở đôi (bìa ở nửa phải) cần gấp đôi 1.400 px của bìa A4
COMMON_PREFIX = 3
RAM_PER_PROCESS_GB = 0.6         # đọc bằng CPU, đo 10/11/2026: mỗi tiến trình đọc (RapidOCR + trang 2.800 px) đỉnh ~565 MB
RAM_GPU_PER_PROCESS_GB = {'CUDA': 1.5, 'DirectML': 0.8}     # đọc bằng GPU, đo 13/11/2026: thư viện CUDA / cuDNN nạp vào RAM từng tiến trình (đỉnh 1,46 GB); DirectML 0,79 GB
RAM_RESERVE_GB = 1.5                 # chừa cho Windows, trình duyệt, giao diện khi tính số luồng đọc tối đa
GPU_GB_PER_PROCESS = {'CUDA': 1.3, 'DirectML': 1.5}         # bộ nhớ card một tiến trình đọc chiếm — đo 13/11/2026 trên RTX 3070: CUDA 1,22 GB (274 trang / 10 file, không phình), DirectML 1,43 GB
GPU_GB_RESERVE = 1.5                 # bộ nhớ card chừa cho Windows, trình duyệt, chương trình khác (máy đo: các chương trình khác đang giữ ~1,1 GB)
SPEED_FILE_COUNT = 10              # lượt đọc từ chừng này file trở lên mới được ghi vào số đo tốc độ của máy (toc_do.json)
PAGES_PER_SEGMENT = 12                 # đọc song song: file dài hơn chừng này trang chia thành các đoạn bấy nhiêu trang cho các tiến trình cùng đọc (13/11/2026)
# Gợi ý số luồng đọc: mỗi NHÂN THẬT của CPU một luồng đọc, mỗi luồng đọc 1 luồng onnxruntime — cho tới khi chính máy đang chạy có số đo
# của ít nhất hai mức luồng thì gợi ý theo mức nhanh nhất đã đo (parallel_suggestion). Số đo gốc của quy tắc "mỗi nhân thật một luồng đọc":
# Đo 10/11/2026 trên Ryzen 9 5900HS (8 nhân / 16 luồng), 16–48 file, giây/file: 1 tiến trình (onnxruntime tự chọn luồng) 4,88;
# 2 × 8 luồng 5,33; 4 × 4 5,46; 4 × 2 5,13; 8 × 2 4,94; 8 × 1 4,32 (nhanh nhất, +13 %); 16 × 1 4,72 — một tiến trình đã dùng gần hết CPU
# nên song song chỉ lợi ít, và chỉ khi tổng số luồng onnxruntime không vượt số nhân thật.
CODE_REGEX = re.compile(r'([A-ZĐ]{1,2})\s*(\d{6}|\d{8})')
_CODE_IN_REGEX_SENTENCE = re.compile(r'(?<![A-ZĐ0-9])([A-ZĐ]{1,2})\s?(\d{6}|\d{8})(?!\d)')     # mã trong câu trả lời của LLM: không cắt từ dãy 7 / 9 chữ số
PROMPT_CODE = ('Ảnh là số phát hành (số sê-ri) in trên bìa Giấy chứng nhận quyền sử dụng đất của Việt Nam: 1–2 chữ cái in hoa rồi 6 hoặc '
             '8 chữ số. Chép lại đúng từng ký tự nhìn thấy, chỉ trả lời mã, không giải thích.')
REASON_NAME = {**goi_y_ma.REASON_NAME, 'trang_noi_dung': 'Thấy bìa GCN nhưng không đọc được mã',
             'khong_doc_duoc': 'Thấy bìa GCN nhưng không đọc được mã', 'khong_thay_bia': 'Không thấy bìa GCN ở trang nào của file',
             'pdf_loi': 'Không mở được file PDF', 'mot_trang': 'GCN này chỉ thấy trang bìa, không thấy trang mặt trong liền sau — kiểm lại',
             'nhieu_trang': 'GCN này có hơn 2 trang — kiểm lại các trang',
             'llm_khac': 'Model OCR đọc khác', 'tien_to_le': 'Chữ đầu mã chỉ gặp một lần trong thư mục — kiểm lại'}
DUPLICATE_FOLDER = '_trung'                # hồ sơ trùng mã chuyển vào thư mục con này (người dùng chốt 10/11/2026)
ROOT_FOLDER = '_goc'                    # file gốc đã tách đủ mọi GCN chuyển vào thư mục con này, giữ nguyên nội dung (người dùng chốt 13/11/2026)
STATUS_NAME = {'chua_doc': 'Chưa đọc', 'da_dung': 'Đã đúng tên', 'chac': 'Chắc', 'can_kiem': 'Cần kiểm', 'khong_ma': 'Chưa có mã',
                  'sua_tay': 'Sửa tay', 'ma_sai': 'Mã gõ sai dạng', 'trung': 'Trùng tên mới',
                  'trung_chuyen': f'Trùng mã — chuyển vào {DUPLICATE_FOLDER}', 'da_tach': 'Đã tách'}
RENAMEABLE = ('chac', 'can_kiem', 'sua_tay', 'trung_chuyen')   # tình trạng được phép đổi tên (cần kiểm: khi người dùng tick)
# thứ tự dòng trên bảng (theo tình trạng của kế hoạch NỀN — không nhảy khi sửa): dòng cần người xem lên trên, đã đúng tên / đã tách
# xuống cuối. Chỉ để HIỆN: recalculate / plan vẫn chạy theo thứ tự tên file (file giữ tên khi trùng mã là file đứng trước theo tên).
TABLE_ORDER = {'ma_sai': 0, 'trung': 0, 'khong_ma': 1, 'can_kiem': 1, 'sua_tay': 2, 'trung_chuyen': 2, 'chac': 3, 'chua_doc': 4,
               'da_tach': 5, 'da_dung': 5}


def normalize_code(s):
    """'ci540241' / ' CI 540241 ' → 'CI 540241'; không đúng dạng mã GCN (1–2 chữ cái + 6 hoặc 8 chữ số) → ''."""
    m = CODE_REGEX.fullmatch(config.nfc(s).upper())
    return f'{m[1]} {m[2]}' if m else ''


def name_by_code(code, gcn=False):
    """'CI 540241' → 'CI540241.pdf'; gcn=True (công tắc Nối -GCN vào tên trên trang) → 'CI540241-GCN.pdf' — đúng cú pháp <Mã>-GCN.pdf
    của ocr/ingest.NAME_RE. Người dùng chốt 10/11/2026 sau khi thử: mặc định KHÔNG nối, ai muốn thì bật."""
    return code.replace(' ', '') + ('-GCN.pdf' if gcn else '.pdf')


def list_pdf(folder):
    """PDF nằm ngay trong thư mục (không vào thư mục con), xếp tên kiểu tự nhiên ("9.pdf" trước "10.pdf")."""
    key = lambda p: [int(x) if x.isdigit() else x.lower() for x in re.split(r'(\d+)', p.name)]
    return sorted((p for p in Path(folder).iterdir() if p.is_file() and p.suffix.lower() == '.pdf'), key=key)


# ---------------------------------------------------------------- bộ nhớ kết quả đọc
def nearest_folder(new=None):
    """Thư mục dùng lần trước trên máy này (trang điền sẵn sau F5); moi: ghi thư mục vừa dùng."""
    f = config.SYSTEM_DIR / 'doi_ten' / 'gan_nhat.txt'
    if new is None:
        try:
            return f.read_text(encoding='utf-8').strip()
        except OSError:
            return ''
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(str(new), encoding='utf-8')
    return str(new)


def cache_file(folder):
    key = hashlib.sha1(os.path.normcase(str(Path(folder).resolve())).encode('utf-8'), usedforsecurity=False).hexdigest()[:16]  # nosemgrep: python.lang.security.insecure-hash-algorithms.insecure-hash-algorithm-sha1 -- khóa/dấu định danh tương thích dữ liệu cũ (Drive/appProperties), không dùng cho bảo mật
    return config.SYSTEM_DIR / 'doi_ten' / f'{key}.json'


def read_cache(folder):
    """{tên file: mục đã đọc}; chưa có / file hỏng → {}."""
    try:
        d = json.loads(cache_file(folder).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}
    return d if isinstance(d, dict) else {}


def _save_cache(folder, store):
    f = cache_file(folder)
    f.parent.mkdir(parents=True, exist_ok=True)
    temp = f.with_name(f'{f.name}.{os.getpid()}.tmp')
    temp.write_text(json.dumps(store, ensure_ascii=False), encoding='utf-8')
    os.replace(temp, f)


def reread_from_start(folder):
    """Bỏ dấu (cỡ, mtime) của mọi mục trong bộ nhớ của thư mục → mọi file thành Chưa đọc, lần Đọc mã sau đọc lại cả thư mục (thử số
    luồng đọc song song khác, đo lại thời gian). Mã người dùng đã duyệt khi đổi tên ('chot') được giữ và chép sang kết quả đọc mới.
    → số mục đã bỏ dấu."""
    store = read_cache(folder)
    for item in store.values():
        item.pop('dau', None)
    if store:
        _save_cache(folder, store)
    return len(store)


def _first(p):
    st = p.stat()
    return [st.st_size, st.st_mtime_ns]


def _still_used(p, item):
    """Mục bộ nhớ còn dùng được cho file p: file chưa đổi (cỡ, mtime) và mục đọc theo cách quét mọi trang — mục kiểu cũ (chỉ xem 2 trang
    đầu) còn dùng khi đã có mã (máy đọc ra hoặc người đã duyệt); kiểu cũ mà không ra mã → coi là chưa đọc, đọc lại cả file."""
    return bool(item) and item.get('dau') == _first(p) and bool(item.get('kieu') == READ_KIND or item.get('ma') or item.get('chot'))


def _unit(store):
    """Bộ nhớ → {khóa dòng: mục}: file thường một dòng, khóa = tên file; file có từ hai GCN (mục có 'gcn') mỗi GCN một dòng, khóa
    '<tên file>|<thứ tự>' ('|' không có trong tên file Windows)."""
    out = {}
    for name, m in store.items():
        if m.get('gcn'):
            out.update({f'{name}|{k}': g for k, g in enumerate(m['gcn'])})
        else:
            out[name] = m
    return out


def item_of(store, key):
    """Mục bộ nhớ của một dòng kế hoạch theo khóa dòng (_don_vi); không có → None."""
    if key in store:
        return store[key]
    name, _, k = key.rpartition('|')
    gcn = (store.get(name) or {}).get('gcn') or []
    return gcn[int(k)] if k.isdigit() and int(k) < len(gcn) else None


def _page_range(pages):
    """[9, 10] → '9–10'; [9] → '9'; [] → ''."""
    if not pages:
        return ''
    return str(pages[0]) if len(pages) == 1 else f'{pages[0]}–{pages[-1]}'


# ---------------------------------------------------------------- đọc mã
def _code_image(img, frame, root_cover=False):
    """JPEG cắt quanh dòng mã (khung 0–1 của read_code) để người xem so bằng mắt và để gửi LLM; không có khung → cả trang thu nhỏ.
    goc_bia: trang bìa quét ngang mà không khoanh được dòng mã → góc dưới phải của trang (nơi in số phát hành trên bìa GCN mẫu 2009
    trở đi) — cả trang A3 mở đôi thu về 900 px thì số phát hành không đọc nổi bằng mắt để gõ tay (13/11/2026)."""
    w, h = img.size
    if frame:
        x0, y0, x1, y1 = frame
        dx, dy = (x1 - x0) * 0.25, (y1 - y0) * 0.6
        a = img.crop((int(max(0, x0 - dx) * w), int(max(0, y0 - dy) * h), int(min(1, x1 + dx) * w), int(min(1, y1 + dy) * h)))
        a.thumbnail((640, 200))
    elif root_cover and w > h:
        a = img.crop((w // 2, int(h * 0.55), w, h))
        a.thumbnail((900, 900))
    else:
        a = img.copy()
        a.thumbnail((900, 900))
    out = io.BytesIO()
    a.save(out, 'JPEG', quality=85)
    return out.getvalue()


# Nhận trang GCN từ MỘT lượt RapidOCR cả trang (toa_do.row_frames). RapidOCR không có bộ chữ tiếng Việt: chữ có dấu hay rụng mất
# ("Giấy chứng nhận" → "giy chng nhn"), nên mẫu chỉ bám phụ âm và cho mất / thừa vài ký tự. Đo 13/11/2026 trên 5 file quét thật (411
# trang): bìa 180/180, không trang giấy tờ nào (đơn, quyết định, biên bản, bảng diện tích, CCCD) bị nhận là bìa.
_TITLE_REGEX = re.compile(r'gi.{0,2}y ch.{0,5}ng nh.{0,2}n')          # dòng tiêu đề "GIẤY CHỨNG NHẬN" ĐỨNG RIÊNG trên bìa (văn bản khác chỉ nhắc trong câu)
_KEYWORD_IN = (r'c\w*p gcn\b', r'cay lau nam', r'cong trinh xay', r'r\w*ng s\w*n xu\w*t la r', r'so d\w* th\w*a d', r'ngu\w*n g\w*c s',
                  r'ghi ch', r'th\w*a d\w*t s\w*:', r'thay d\w*i sau khi c\w*p')     # các mục của trang mặt trong GCN (II, III, IV, số vào sổ)
KEYWORD_IN_COUNT = 2                # trang có ≥ 2 mục trên → trang mặt trong; trang liền sau bìa chỉ cần 1 (bản quét nhiễu đọc sót chữ)


def _page_kind(row):
    """Dòng khung_dong của một trang → ('bia' | 'trong' | 'khac', số từ khóa mặt trong). Bìa: có dòng tiêu đề GIẤY CHỨNG NHẬN đứng
    riêng, hoặc có số phát hành đọc sạch (không tính số CCCD 12 chữ số, dòng "số vào sổ", dòng mã máy đọc "<<" / ">>" của CCCD) mà không
    phải trang mặt trong."""
    owner = ' '.join(config.unaccented(' '.join(str(d[0]) for d in row)).split())
    inside = sum(1 for k in _KEYWORD_IN if re.search(k, owner))
    title = any(_TITLE_REGEX.fullmatch(config.unaccented(d[0]).strip()) for d in row)
    # dòng mã máy đọc ở mặt sau CCCD ("7>>>>>>>>>>>A01020106" — đo 13/11/2026: ra "A 01020106", trang CCCD thành bìa) không phải số phát hành
    has_code = any(set(m[2]) != {'0'} for d in row if not re.fullmatch(r'\D*\d{12}\D*', str(d[0]).strip()) and 'vao so' not in config.unaccented(d[0])
                and not re.search(r'[<>]{2}', str(d[0]))
                for m in goi_y_ma.CODE_GCN_CHEAP.finditer(str(d[0]).upper()))
    return ('bia' if title or (has_code and inside < KEYWORD_IN_COUNT) else 'trong' if inside >= KEYWORD_IN_COUNT else 'khac'), inside


def _page_label(img, flow=None):
    """Một lượt RapidOCR cả trang → _page_kind. Máy đọc lỗi → ném lỗi của nó."""
    return _page_kind(toa_do.row_frames(img, flow))


try:                                              # BANIN_MA_RUST=1 / so: RapidOCR + nhận loại trang bằng Rust (scripts/ocr_rust.py); tắt thì nguyên hàm
    import ocr_rust as _ocr_rust
    _page_label = _ocr_rust.choose_receive_page(_page_label, namespace=vars(toa_do))
except ImportError:
    pass


def _no_code(reason, image=b''):
    return {'ma': None, 'can_kiem': True, 'ly_do': reason, 'ung_vien': [], 'phieu': {}, 'trang': None, 'cac_trang': [], 'khung': None,
            'anh': image, 'so_trang': 0, 'gcn': []}


def _open_pdf(pdf):
    """PdfDocument của pypdfium2, None khi file không mở được (hỏng, có mật khẩu — pdfium ném PdfiumError / lỗi riêng theo bản)."""
    import pypdfium2 as pdfium
    try:
        with config.PDFIUM_LOCK:                        # pypdfium2 không an toàn đa luồng: trang Đổi tên đọc trong tiến trình giao diện (11/11/2026)
            return pdfium.PdfDocument(str(pdf))
    except Exception:
        return None


def pdf_page_count(pdf):
    """Số trang của PDF; không mở được → 0."""
    read = _open_pdf(pdf)
    if read is None:
        return 0
    try:
        return len(read)
    finally:
        read.close()


def read_job_count(items_pdf, enough=64):
    """Số việc giao được cho các tiến trình đọc song song: file tới PAGES_PER_SEGMENT trang là một việc, file dài hơn mỗi đoạn
    PAGES_PER_SEGMENT trang một việc. Đếm tới `du` thì thôi (không mở cả nghìn PDF chỉ để biết "nhiều hơn số luồng của máy")."""
    count = 0
    for p in items_pdf:
        count += max(1, -(-pdf_page_count(p) // PAGES_PER_SEGMENT))
        if count >= enough:
            break
    return count


def _use_page(read, i, side):
    with config.PDFIUM_LOCK:
        w, h = read[i].get_size()
        return read[i].render(scale=side / max(w, h, 1.0)).to_pil().convert('RGB')


def _read_page(read, i, flow=None):
    """Đọc MỘT trang (chỉ số từ 0) → {'loai' ('bia' | 'trong' | 'khac'), 'tu_khoa', 'loi' (máy đọc lỗi ở trang này), 'bia' (kết quả
    code_suggestion.read_code + 'anh' — chỉ trang bìa), 'anh_dau' (JPEG cả trang thu nhỏ — chỉ trang đầu file)}. Lượt nhận loại trang dựng thẳng
    cạnh toa_do.IMAGE_SIDE (khung_dong đằng nào cũng thu về cỡ đó — dựng 2.800 px rồi thu nhỏ tốn thêm ~0,1 giây mỗi trang, đo 13/11/2026);
    chỉ trang bìa mới dựng lại cạnh CANH để đọc mã đủ biến thể. Kết quả từng trang không phụ thuộc trang khác nên chia được cho nhiều
    tiến trình (read_folder), ghép lại bằng _join_gcn."""
    img = _use_page(read, i, toa_do.IMAGE_SIDE)
    out = {'loai': 'khac', 'tu_khoa': 0, 'loi': False, 'bia': None}
    try:
        out['loai'], out['tu_khoa'] = _page_label(img, flow)
    except Exception:                                   # model lỗi / trang lạ: bỏ trang này, không dừng cả file
        out['loi'] = True
    if i == 0:
        out['anh_dau'] = _code_image(img, None)
    if out['loai'] == 'bia':
        img = _use_page(read, i, EDGE)
        result = goi_y_ma.read_code(img, flow)
        out['bia'] = {**result, 'khung': result.get('khung'), 'anh': _code_image(img, result.get('khung'), root_cover=True)}
    return out


def _join_gcn(pages):
    """Kết quả _read_page của MỌI trang một file (theo thứ tự trang) → kết quả read_pdf_code."""
    n, gcn = len(pages), []
    for i, t in enumerate(pages):
        if t['loai'] == 'bia':
            gcn.append({**t['bia'], 'trang': i + 1, 'cac_trang': [i + 1]})
        elif gcn and gcn[-1]['cac_trang'][-1] == i and (t['loai'] == 'trong' or (t['tu_khoa'] and len(gcn[-1]['cac_trang']) == 1)):
            gcn[-1]['cac_trang'].append(i + 1)
    if not gcn:
        image_first = pages[0].get('anh_dau', b'') if pages else b''
        return {**_no_code('bien_the_loi' if any(t['loi'] for t in pages) else 'khong_thay_bia', image_first), 'so_trang': n}
    if len(gcn) > 1:
        for g in gcn:
            if g['ma'] and not g['can_kiem'] and len(g['cac_trang']) != 2:
                g.update(can_kiem=True, ly_do='mot_trang' if len(g['cac_trang']) == 1 else 'nhieu_trang')
    return {**gcn[0], 'so_trang': n, 'gcn': gcn if len(gcn) > 1 else []}


def read_pdf_code(pdf, flow=None, report_page=None):
    """Các GCN trong một PDF. Quét MỌI trang: một lượt RapidOCR mỗi trang để nhận bìa (_page_kind); trang bìa → code_suggestion.read_code đọc mã
    (đủ biến thể) + ảnh cắt dòng mã. Mỗi GCN = trang bìa + các trang mặt trong LIỀN SAU (trang ngay sau bìa: có ≥ 1 từ khóa mặt trong;
    các trang sau nữa: ≥ KEYWORD_IN_COUNT) — giấy tờ khác đứng trước / sau / xen giữa không thuộc GCN nào.
    → {'ma', 'can_kiem', 'ly_do', 'ung_vien', 'phieu', 'trang' (trang bìa, từ 1), 'cac_trang', 'khung', 'anh' (bytes JPEG), 'so_trang',
    'gcn'}: các khóa đầu là của GCN đầu tiên; 'gcn' = danh sách MỌI GCN (cùng các khóa đó) khi file có TỪ HAI GCN, [] khi có một / không
    có. File từ hai GCN: GCN đọc chắc mà số trang khác 2 → cần kiểm ('mot_trang' / 'nhieu_trang'). Không thấy bìa nào → ma None,
    'khong_thay_bia', ảnh trang 1. PDF không mở được → 'pdf_loi'. bao_trang(i, n) gọi trước mỗi trang (tiến độ / Dừng — ngoại lệ nó ném
    đi thẳng ra ngoài)."""
    if not toa_do.has_rapidocr():
        return _no_code('khong_rapidocr')
    read = _open_pdf(pdf)
    if read is None:
        return _no_code('pdf_loi')
    try:
        n, pages = len(read), []
        for i in range(n):
            if report_page:
                report_page(i, n)
            pages.append(_read_page(read, i, flow))
        return _join_gcn(pages)
    finally:
        read.close()


def _small_part(g):
    """Phần ghi bộ nhớ của một GCN (kết quả read_pdf_code / một mục trong 'gcn' của nó): ảnh thành base64, khung thành có / không."""
    return {**{k: g[k] for k in ('ma', 'can_kiem', 'ly_do', 'ung_vien', 'phieu', 'trang')},
            'cac_trang': list(g.get('cac_trang') or ([g['trang']] if g.get('trang') else [])),
            'khung': bool(g['khung']), 'anh': base64.b64encode(g['anh']).decode('ascii'), 'llm': None}


def _llm_not_asked(item):
    """Các phần của một mục bộ nhớ (chính nó, hoặc từng GCN của file nhiều GCN) có ảnh cắt dòng mã mà chưa hỏi LLM."""
    return [g for g in (item.get('gcn') or [item]) if g.get('khung') and g.get('llm') is None and not g.get('da_tach')]


def reconcile_llm(image, transcribe=None):
    """Ảnh cắt dòng mã (bytes JPEG) → mã LLM đọc ('CI 540198'), '' khi LLM trả lời nhưng không ra dạng mã, None khi LLM không trả lời
    (mất kết nối, hết hạn mức…). Ảnh gửi đi là phần cắt của GCN: loại 'gcn' (config.LLM_SEND_ALLOWED)."""
    if transcribe is None:
        from ocr import llm_ocr
        transcribe = partial(llm_ocr.transcribe, image_type='gcn')
    fd, temp = tempfile.mkstemp(suffix='.jpg')
    try:
        with os.fdopen(fd, 'wb') as f:
            f.write(image)
        text, _ = transcribe(temp, prompt=PROMPT_CODE)
    finally:
        if os.path.exists(temp):
            os.remove(temp)
    if text is None:
        return None
    m = _CODE_IN_REGEX_SENTENCE.search(config.nfc(text).upper())
    return f'{m[1]} {m[2]}' if m else ''


def real_label_count():
    """Số nhân thật của CPU (không tính luồng ảo; CPU có nhân lớn / nhân nhỏ thì đếm cả hai loại) — Windows:
    GetLogicalProcessorInformationEx(RelationProcessorCore), mỗi mục một nhân. Không đọc được / hệ điều hành khác → None."""
    if sys.platform != 'win32':
        return None
    try:
        import ctypes
        function = ctypes.windll.kernel32.GetLogicalProcessorInformationEx
        need = ctypes.c_ulong(0)
        function(0, None, ctypes.byref(need))                  # 0 = RelationProcessorCore; lần gọi đầu chỉ để lấy cỡ vùng đệm
        if not need.value:
            return None
        remove = ctypes.create_string_buffer(need.value)
        if not function(0, remove, ctypes.byref(need)):
            return None
        n, i = 0, 0
        while i + 8 <= need.value:
            manage_system, has = struct.unpack_from('II', remove.raw, i)          # DWORD Relationship, DWORD Size của từng mục
            if has <= 0:
                break
            n += manage_system == 0
            i += has
        return n or None
    except (OSError, AttributeError, struct.error):
        return None


def machine_config():
    """Cấu hình của CHÍNH MÁY ĐANG CHẠY cho gợi ý đọc song song (đọc lại mỗi lần gọi): {'cpu': tên CPU | '', 'nhan': số nhân thật |
    None, 'luong': số luồng CPU (os.cpu_count), 'ram_gb': RAM tổng | None, 'ram_trong_gb': RAM đang trống | None}. Windows: tên CPU
    từ registry, nhân thật từ real_label_count, RAM từ GlobalMemoryStatusEx (không cần psutil)."""
    name, total, inside = '', None, None
    if sys.platform == 'win32':
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r'HARDWARE\DESCRIPTION\System\CentralProcessor\0') as key:
                name = ' '.join(str(winreg.QueryValueEx(key, 'ProcessorNameString')[0]).split())
        except OSError:
            pass
        try:
            import ctypes

            class Memory(ctypes.Structure):
                _fields_ = [('dwLength', ctypes.c_ulong), ('dwMemoryLoad', ctypes.c_ulong)] + [
                    (t, ctypes.c_ulonglong) for t in ('ullTotalPhys', 'ullAvailPhys', 'ullTotalPageFile', 'ullAvailPageFile',
                                                     'ullTotalVirtual', 'ullAvailVirtual', 'ullAvailExtendedVirtual')]
            bn = Memory()
            bn.dwLength = ctypes.sizeof(bn)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(bn)):
                total, inside = bn.ullTotalPhys / 2**30, bn.ullAvailPhys / 2**30
        except (OSError, AttributeError):
            pass
    else:
        try:
            page = os.sysconf('SC_PAGE_SIZE')
            total, inside = os.sysconf('SC_PHYS_PAGES') * page / 2**30, os.sysconf('SC_AVPHYS_PAGES') * page / 2**30
        except (ValueError, OSError, AttributeError):
            pass
    return {'cpu': name, 'nhan': real_label_count(), 'luong': os.cpu_count() or 1, 'ram_gb': total and round(total, 1),
            'ram_trong_gb': inside and round(inside, 1)}


def _label_estimate(machine):
    """Số nhân thật dùng để tính: đọc được thì lấy, không thì ước nửa số luồng CPU (CPU chia đôi luồng), ít nhất 1."""
    return max(1, machine.get('nhan') or machine['luong'] // 2)


# ---------------------------------------------------------------- tốc độ đọc đo thật trên máy này
def _speed_file():
    # toc_do.json cũ đo khi mỗi luồng đọc dùng (nhân thật ÷ số luồng đọc) luồng onnxruntime — không so được với cách mới (mỗi luồng đọc
    # một nhân, 10/11/2026) nên đổi tên file: máy đo lại từ đầu. Đọc bằng GPU (11/11/2026) nhanh gấp mấy lần CPU: số đo riêng một file,
    # cài / gỡ bộ đọc GPU thì gợi ý theo đúng số đo của máy đọc đang dùng
    return config.SYSTEM_DIR / 'doi_ten' / ('toc_do_gpu.json' if toa_do.has_gpu() else 'toc_do_mot_nhan.json')


def read_speed():
    """Số đo tốc độ đọc của CHÍNH MÁY NÀY, cộng dồn qua các lượt đọc: {số luồng đọc (int): {'file': số file, 'giay': tổng giây thực,
    'trang': tổng số trang — chỉ khi MỌI lượt cộng vào mức đó đều biết số trang}}; chưa có / file hỏng → {}. data/_he_thong không theo
    mã nguồn / không theo gói nên mỗi máy tự có số đo của mình."""
    try:
        d = json.loads(_speed_file().read_text(encoding='utf-8'))
        return {int(k): {'file': int(v['file']), 'giay': float(v['giay']), **({'trang': int(v['trang'])} if int(v.get('trang') or 0) > 0 else {})}
                for k, v in d.items() if int(v['file']) > 0 and float(v['giay']) > 0}
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        return {}


def _seconds_per_unit(speed):
    """{số luồng đọc: giây mỗi TRANG} khi mọi mức đều có số trang (file 12 trang với file 346 trang không so được theo file — người dùng
    13/11/2026: "trung bình tận 44 giây"), không thì giây mỗi file → (bảng, 'trang' | 'file')."""
    unit = 'trang' if speed and all(v.get('trang') for v in speed.values()) else 'file'
    return {k: v['giay'] / v[unit] for k, v in speed.items()}, unit


def write_speed(parallel, file_count, seconds, page_count=0):
    """Cộng một lượt đọc (so_luong luồng đọc, so_file file, giay giây thực, so_trang trang — 0 = không biết) vào số đo của máy; lượt
    dưới SPEED_FILE_COUNT file không ghi (thời gian khởi động tiến trình đọc chiếm phần lớn)."""
    if file_count < SPEED_FILE_COUNT or seconds <= 0:
        return
    d = read_speed()
    old = d.get(int(parallel), {'file': 0, 'giay': 0.0})
    has_page = page_count > 0 and (not old['file'] or 'trang' in old)       # mức đã có lượt không biết số trang: giữ số đo theo file
    d[int(parallel)] = {'file': old['file'] + int(file_count), 'giay': round(old['giay'] + float(seconds), 1),
                        **({'trang': old.get('trang', 0) + int(page_count)} if has_page else {})}
    f = _speed_file()
    f.parent.mkdir(parents=True, exist_ok=True)
    temp = f.with_name(f'{f.name}.{os.getpid()}.tmp')
    temp.write_text(json.dumps({str(k): v for k, v in sorted(d.items())}, ensure_ascii=False), encoding='utf-8')
    os.replace(temp, f)


def gpu_ceiling():
    """Số tiến trình đọc tối đa khi đọc bằng GPU, theo BỘ NHỚ CARD của chính máy đang chạy (người dùng 13/11/2026: "những máy dùng
    gpu, cpu khác thì sao"): (bộ nhớ card − GPU_GB_RESERVE) ÷ GPU_GB_PER_PROCESS của loại GPU đang dùng, không quá
    config.RENAME_GPU_PROCESSES, không dưới config.RAPIDOCR_GPU_PROCESSES (mức dùng trước đó — card tích hợp mượn RAM máy nên bộ nhớ
    riêng báo rất nhỏ; không đọc được bộ nhớ card cũng về mức này). Card 8 GB → 4, card 6 GB → 3, card 4 GB → 2 (CUDA lẫn DirectML).
    Bộ nhớ card bị đầy thì đọc chậm hẳn (đo 13/11/2026: 3 tiến trình mỗi tiến trình 2,5 GB trên card 8 GB — cả lô 1.078 trang chậm
    hơn đọc 2 tiến trình), nên trần tính theo bộ nhớ chứ không cho thẳng 4."""
    ready = max(1, int(getattr(config, 'RAPIDOCR_GPU_PROCESSES', 2)))
    gb = toa_do.gpu_memory_gb()
    by_card = int((gb - GPU_GB_RESERVE) / GPU_GB_PER_PROCESS.get(toa_do.gpu_type(), max(GPU_GB_PER_PROCESS.values()))) if gb else 0
    return max(1, min(int(getattr(config, 'RENAME_GPU_PROCESSES', ready)), max(ready, by_card)))


def ram_per_process():
    """RAM (GB) một tiến trình đọc chiếm trên máy này: đọc bằng CPU RAM_PER_PROCESS_GB, bằng GPU theo loại (RAM_GPU_PER_PROCESS_GB)."""
    return RAM_GPU_PER_PROCESS_GB.get(toa_do.gpu_type(), RAM_PER_PROCESS_GB) if toa_do.has_gpu() else RAM_PER_PROCESS_GB


def _max_processes(quantity_cpu):
    """toa_do.max_processes với trần GPU của trang Đổi tên (tran_gpu — đọc bằng CPU thì không dùng tới)."""
    return toa_do.max_processes(quantity_cpu, gpu_ceiling())


def parallel_suggestion(machine, file_count=None, speed=None):
    """(gợi ý, tối đa) số luồng đọc song song cho máy `may` (machine_config). Tối đa: CPU: nửa số luồng CPU (mỗi luồng đọc ít nhất một
    luồng CPU, nửa kia để máy còn làm việc khác), GPU (DirectML / CUDA): tran_gpu — theo bộ nhớ card của máy; và RAM mỗi luồng đọc
    (RAM_PER_PROCESS_GB, đọc GPU: RAM_GPU_PER_PROCESS_GB) trong phần RAM đang trống (chừa RAM_RESERVE_GB cho Windows / trình duyệt);
    không quá số việc phải đọc (so_file — read_job_count: file dài tính mỗi đoạn trang một việc). Gợi ý: máy đã có số đo (toc_do —
    read_speed) của ít nhất HAI mức luồng thì lấy mức nhanh nhất đã đo (theo giây/trang khi có số trang — _seconds_per_unit); chưa thì
    mỗi nhân thật một luồng đọc (_label_estimate); không vượt mức tối đa."""
    maximum = max(1, min(machine['luong'], _max_processes(machine['luong'])))
    if machine.get('ram_trong_gb') is not None:
        maximum = max(1, min(maximum, int((machine['ram_trong_gb'] - RAM_RESERVE_GB) / ram_per_process())))
    if file_count is not None:
        maximum = max(1, min(maximum, file_count))
    suggestion = _label_estimate(machine)
    if speed and len(speed) >= 2:
        table = _seconds_per_unit(speed)[0]
        suggestion = min(table, key=table.get)
    return max(1, min(maximum, suggestion)), maximum


def table_order(customer):
    """Khóa dòng của kế hoạch theo thứ tự hiện trên bảng (TABLE_ORDER, giữ thứ tự tên trong cùng nhóm) — trang trên máy và bản web
    (máy thợ trả `thu_tu` kèm kế hoạch) xếp bảng giống nhau."""
    return [d['khoa'] for d in sorted(customer, key=lambda d: TABLE_ORDER.get(d['tinh_trang'], 9))]


def _number(x):
    return f'{x:.1f}'.replace('.', ',').removesuffix(',0')            # 1.5 → '1,5'; 2.0 → '2'


def _thousand(n):
    return f'{n:,}'.replace(',', '.')                                   # 1078 → '1.078'


def machine_sentence(machine, speed, suggestion, maximum, owner='Máy này'):
    """Dòng cấu hình máy + gợi ý số luồng + số đo tốc độ (ba biến thể nguyên văn — DT-32) dưới hàng nút Đọc mã; máy có bộ đọc GPU thì
    ghi rõ đọc mã bằng card màn hình. `chu`: máy được nói tới — 'Máy này' (trang trên máy) / 'Máy thợ' (máy thợ trả lên bản web,
    17/11/2026). may: machine_config(); toc_do: read_speed(); goi_y / toi_da: parallel_suggestion."""
    receive = f'{machine["nhan"]} nhân / ' if machine.get('nhan') else ''
    gpu = toa_do.gpu_type()
    that = toa_do.reader_machine()                          # phiên onnxruntime thật (engine đã dựng); '' = chưa đọc file nào trong tiến trình này
    if gpu and that.startswith('CPU'):
        gpu = f' · có gói GPU ({gpu}) nhưng đang đọc bằng **CPU** — thiếu thư viện CUDA / cuDNN hay card không hỗ trợ (docs/cai-dat.md)'
    elif gpu:
        gpu = f' · đọc mã bằng **card màn hình (GPU, {gpu})**, CPU nhẹ'
    ram = f' · RAM {_number(machine["ram_gb"])} GB (đang trống {_number(machine["ram_trong_gb"])} GB)' if machine['ram_gb'] and machine['ram_trong_gb'] is not None else ''
    if speed:
        table, unit = _seconds_per_unit(speed)      # theo trang khi mọi mức đều biết số trang (file dài ngắn khác nhau không so được theo file)
        done_measure = ' · '.join(f'{k} luồng {_number(table[k])} giây/{unit} ({_thousand(v[unit])} {unit})' for k, v in sorted(speed.items()))
        sentence_measure = f' Đã đo trên {owner.lower()}: {done_measure}.' + (' Gợi ý lấy mức nhanh nhất đã đo.' if len(speed) > 1 else
                                                         ' Muốn biết mức nào nhanh nhất thì đọc lại với số luồng khác.')
    else:
        sentence_measure = (f' {owner} chưa có số đo tốc độ: gợi ý tạm tính mỗi nhân CPU một luồng đọc; đọc xong một lượt từ {SPEED_FILE_COUNT} file '
                  'trở lên trang sẽ ghi tốc độ thật của máy.')
    return (f'{owner}: {machine["cpu"] or "CPU"} · {receive}{machine["luong"]} luồng CPU{ram}{gpu}. Gợi ý đọc **{suggestion}** luồng song song, tối đa '
            f'**{maximum}** (mỗi luồng đọc chiếm khoảng một nhân CPU và {_number(ram_per_process())} GB RAM — máy cần làm việc khác thì '
            f'giảm xuống, đọc chậm hơn).{sentence_measure}')


def read_warning(notice_list, llm_broken, button='nút đối chiếu'):
    """Câu cảnh báo sau một lượt Đọc mã (thong_ke của read_folder, số file model OCR không trả lời): không ghi được file nhật ký đọc
    mã, model OCR không trả lời, không chạy được các luồng đọc song song. `nut`: nút bấm để hỏi tiếp model OCR — trang trên máy có nút
    đối chiếu riêng, bản web bấm Đọc mã."""
    report = []
    if not notice_list.get('nhat_ky') and notice_list.get('so_file'):
        report.append('Không ghi được file nhật ký đọc mã vào thư mục này (thư mục / ổ đĩa không ghi được) — kết quả đọc vẫn được nhớ.')
    if llm_broken:
        report.append(f'Model OCR không trả lời nên {llm_broken} file chưa được đối chiếu — các file đó chỉ có kết quả máy đọc; khi model OCR gọi '
                   f'lại được thì bấm {button} để hỏi tiếp.')
    if notice_list.get('song_song_hong'):
        report.append('Máy không chạy được các luồng đọc song song nên phần còn lại đã đọc lần lượt từng file.')
    return report


_PROCESS_FLOW = None            # số luồng onnxruntime của tiến trình con đọc song song (đặt trong _start_process)


@contextlib.contextmanager
def _no_reload_main_module():
    """Tiến trình con kiểu spawn (Windows) nạp lại module __main__ của tiến trình cha theo __file__ / __spec__ — dưới máy chủ giao diện
    __main__ là cả ứng dụng, tức MỖI tiến trình con chạy lại nó (giao diện Streamlit cũ, log 10/11/2026: hàng trăm dòng "missing
    ScriptRunContext"). Hàm
    đọc mã nằm trong module này nên tiến trình con không cần __main__ của cha: giấu __file__ / __spec__ trong lúc tạo tiến trình con."""
    main = sys.modules.get('__main__')
    if main is None:
        yield
        return
    old = {k: main.__dict__[k] for k in ('__file__', '__spec__') if k in main.__dict__}
    main.__dict__.pop('__file__', None)
    main.__dict__['__spec__'] = None
    try:
        yield
    finally:
        main.__dict__.pop('__spec__', None)
        main.__dict__.update(old)


def _start_process(flow):
    global _PROCESS_FLOW
    _PROCESS_FLOW = flow
    try:                                                 # OpenCV trong RapidOCR mặc định cũng mở luồng theo số nhân của máy
        import cv2
        cv2.setNumThreads(int(flow))
    except (ImportError, AttributeError):
        pass


def _read_in_process(paths):
    """Chạy trong tiến trình con: đọc mã một PDF → (kết quả read_pdf_code, số giây)."""
    t0 = time.perf_counter()
    result = read_pdf_code(Path(paths), _PROCESS_FLOW)
    return result, time.perf_counter() - t0


def _read_segment_in_process(paths, from_value, to):
    """Chạy trong tiến trình con: đọc các trang [tu, den) (chỉ số từ 0) của một PDF dài → ([kết quả _read_page] | None khi không đọc
    được: PDF không mở được / máy không có RapidOCR, số giây)."""
    t0 = time.perf_counter()
    read = _open_pdf(paths) if toa_do.has_rapidocr() else None
    if read is None:
        return None, time.perf_counter() - t0
    try:
        return [_read_page(read, i, _PROCESS_FLOW) for i in range(from_value, min(to, len(read)))], time.perf_counter() - t0
    finally:
        read.close()


def read_folder(folder, llm=False, progress=None, transcribe=None, flow=None, after=None, parallel=1, notice_list=None, page=None):
    """Đọc mã các PDF chưa có trong bộ nhớ (hoặc đã đổi cỡ / mtime); llm=True: hỏi thêm LLM cho mục có ảnh cắt dòng mã mà chưa hỏi. Ghi
    bộ nhớ sau TỪNG file (ngắt giữa chừng không mất phần đã đọc), kèm thời gian cho nhật ký đọc mã: 'giay' (riêng file đó, RapidOCR),
    'giay_llm' (LLM), 'giay_thuc' (thời gian thực trôi qua tính cho file đó — đọc song song thì nhỏ hơn 'giay'), 'luc' (giờ đọc);
    tien_do(i, n, tên) gọi trước mỗi file đọc lần lượt, sau(i, n, tên, mục) gọi khi một file xong. LLM không trả lời một lần → ngừng
    hỏi LLM cho phần còn lại (không chờ thử lại từng file). song_song > 1: đọc bằng chừng ấy TIẾN TRÌNH con (RapidOCR giữ khóa cả tiến
    trình nên luồng trong một tiến trình không chạy song song được), không quá toa_do.max_processes (CPU: nửa số luồng CPU; GPU:
    tran_gpu — theo bộ nhớ card) và không quá số việc; file dài hơn PAGES_PER_SEGMENT trang chia thành các đoạn trang, mỗi đoạn một việc — MỘT
    file gộp hàng trăm trang cũng được các tiến trình cùng đọc (đo 13/11/2026, GPU CUDA: 2 tiến trình nhanh gấp ~1,6 lần đọc lần
    lượt); tiến trình con không chạy được → phần còn lại đọc lần lượt, thong_ke['song_song_hong'] = True. MỖI LUỒNG
    ĐỌC MỘT LUỒNG onnxruntime (luong, mặc định 1) — kể cả đọc lần lượt — nên song_song chính là số nhân CPU bị chiếm: người dùng
    10/11/2026 báo đồng nghiệp "full 100 % CPU kể cả giảm luồng" (trước đó mỗi tiến trình nhận nhân thật ÷ song_song luồng, đọc lần
    lượt thì onnxruntime tự lấy mọi nhân → giảm số luồng đọc không giảm CPU). Chạy GPU thì CPU còn nhẹ hơn. trang(tên, i, n): gọi trước
    mỗi TRANG của file đang đọc lần lượt (file gộp hàng trăm trang: tiến độ + Dừng giữa file); đọc song song: gọi mỗi khi xong một
    đoạn của file dài, i + 1 = số trang đã đọc xong. Kết thúc
    lượt (kể cả bị dừng / lỗi giữa chừng) ghi một file nhật ký đọc mã Excel trong thư mục cho các file vừa đọc (_save_read_journal):
    thong_ke['nhat_ky'] = tên file | None. → (bộ nhớ, số file LLM không trả lời)."""
    folder = Path(folder)
    flow = flow or 1
    file = list_pdf(folder)
    store = {t: m for t, m in read_cache(folder).items() if (folder / t).is_file()}
    need = [p for p in file if not _still_used(p, store.get(p.name)) or (llm and _llm_not_asked(store[p.name]))]
    start = time.perf_counter()
    count = {'llm_hong': 0, 'xong': 0, 'moc': start}
    just_read = []

    def item_new(p, result, paper):
        old = store.get(p.name) or {}
        finalize = old.get('chot')                            # đọc lại (reread_from_start): giữ mã người dùng đã duyệt
        item = {'dau': _first(p), 'kieu': READ_KIND, **_small_part(result), 'so_trang': result.get('so_trang'),
               'giay': round(paper, 1), 'luc': datetime.now().strftime('%Y-%m-%d %H:%M:%S'), **({'chot': finalize} if finalize else {})}
        if result.get('gcn'):
            done_split = {g.get('trang'): g for g in old.get('gcn') or [] if g.get('da_tach')}     # đọc lại: GCN đã tách ra file riêng vẫn là đã tách
            item['gcn'] = [{**_small_part(g), **{k: done_split[g['trang']][k] for k in ('da_tach', 'chot') if g['trang'] in done_split and k in done_split[g['trang']]}}
                          for g in result['gcn']]
        return item

    def done_2(p, item):
        """Một file xong phần RapidOCR: hỏi LLM (nếu bật), cộng thời gian thực, ghi bộ nhớ, gọi lại trang."""
        for g in _llm_not_asked(item) if llm else ():
            if not count['llm_hong']:
                t0 = time.perf_counter()
                g['llm'] = reconcile_llm(base64.b64decode(g['anh']), transcribe)
                item['giay_llm'] = round(item.get('giay_llm', 0) + time.perf_counter() - t0, 1)
            if count['llm_hong'] or g['llm'] is None:      # LLM không trả lời: file này (và các file sau) tính là chưa đối chiếu, không hỏi tiếp
                count['llm_hong'] += 1
                break
        now = time.perf_counter()
        item['giay_thuc'] = round(item.get('giay_thuc', 0) + now - count['moc'], 1)
        count['moc'] = now
        store[p.name] = item
        _save_cache(folder, store)
        just_read.append(p.name)
        if after:
            after(count['xong'], len(need), p.name, item)
        count['xong'] += 1

    right_read = [p for p in need if not _still_used(p, store.get(p.name))]
    k = max(1, min(int(parallel or 1), _max_processes(machine_config()['luong']))) if int(parallel or 1) > 1 and right_read else 1
    page_of = {p.name: pdf_page_count(p) for p in right_read} if k > 1 else {}      # file dài chia đoạn: cần số trang trước khi giao việc
    k = max(1, min(k, sum(max(1, -(-n // PAGES_PER_SEGMENT)) for n in page_of.values())))
    done, broken = set(), False
    try:
        if k > 1:
            try:
                pool = ProcessPoolExecutor(max_workers=k, initializer=_start_process, initargs=(flow,))
            except (OSError, ValueError):
                pool, broken = None, True
            if pool is not None:
                try:
                    work, length = {}, {}                   # dai: tên file dài → {'n': số trang, 'doan': {trang đầu: kết quả đoạn}, 'so_doan', 'giay'}
                    with _no_reload_main_module():  # tiến trình con được tạo dần trong các lần submit đầu
                        for p in right_read:
                            n = page_of[p.name]
                            if n > PAGES_PER_SEGMENT:       # file dài (file gộp 346 trang, 13/11/2026): mỗi đoạn trang một việc, các tiến trình cùng đọc
                                length[p.name] = {'n': n, 'doan': {}, 'so_doan': len(range(0, n, PAGES_PER_SEGMENT)), 'giay': 0.0}
                                for from_value in range(0, n, PAGES_PER_SEGMENT):
                                    work[pool.submit(_read_segment_in_process, str(p), from_value, from_value + PAGES_PER_SEGMENT)] = (p, from_value)
                            else:
                                work[pool.submit(_read_in_process, str(p))] = (p, None)
                    for f in as_completed(work):
                        p, from_value = work[f]
                        try:
                            result, paper = f.result()
                        except (BrokenExecutor, OSError, ImportError, pickle.PicklingError):
                            broken = True                  # tiến trình con không chạy được: phần còn lại đọc lần lượt bên dưới
                            break
                        if from_value is not None:
                            d = length[p.name]
                            d['doan'][from_value] = result
                            d['giay'] += paper
                            if len(d['doan']) < d['so_doan']:
                                if page:                # tiến độ + Dừng giữa file dài: số trang đã đọc xong (các đoạn xong không theo thứ tự)
                                    page(p.name, sum(len(x or ()) for x in d['doan'].values()) - 1, d['n'])
                                continue
                            items = [d['doan'][t] for t in sorted(d['doan'])]
                            paper = d['giay']
                            result = (_no_code('pdf_loi' if toa_do.has_rapidocr() else 'khong_rapidocr') if any(c is None for c in items)
                                  else _join_gcn([t for c in items for t in c]))
                        done_2(p, item_new(p, result, paper))    # OSError ở đây là lỗi GHI kho nhớ (đĩa đầy…): ném ra, không đổ cho tiến trình con (11/11/2026)
                        done.add(p.name)
                except (BrokenExecutor, OSError, ImportError, pickle.PicklingError):
                    broken = True                          # lỗi ngay lúc submit (tiến trình con không khởi động được)
                finally:
                    pool.shutdown(wait=False, cancel_futures=True)
        for p in need:
            if p.name in done:
                continue
            if progress:
                progress(count['xong'], len(need), p.name)
            item = store.get(p.name)
            if not _still_used(p, item):
                t0 = time.perf_counter()
                result = read_pdf_code(p, flow, **({'bao_trang': lambda i, n, name=p.name: page(name, i, n)} if page else {}))
                item = item_new(p, result, time.perf_counter() - t0)
            done_2(p, item)
    finally:                                             # dừng / lỗi giữa chừng: phần đã đọc vẫn có nhật ký
        name_nk = None
        if just_read:
            try:
                name_nk = _save_read_journal(folder, store, just_read)
            except OSError:                              # thư mục không ghi được: việc đọc vẫn xong, bộ nhớ đã có kết quả
                pass
        if notice_list is not None:
            notice_list['nhat_ky'] = name_nk
    paper = time.perf_counter() - start
    if right_read and not llm and not broken:                # số đo tốc độ của máy: chỉ lượt đọc trọn bằng RapidOCR, không lẫn thời gian model OCR
        page_count = [(store.get(p.name) or {}).get('so_trang') or 0 for p in right_read]
        write_speed(k, len(right_read), paper, sum(page_count) if all(page_count) else 0)
    if notice_list is not None:
        notice_list.update(song_song=k, song_song_hong=broken, so_file=len(right_read), giay=round(paper, 1))
    return store, count['llm_hong']


# ---------------------------------------------------------------- kế hoạch đổi tên
def odd_prefix(items_code):
    """{tên: mã} → tập tên có chữ đầu mã chỉ gặp MỘT lần trong lô trong khi có chữ đầu khác gặp ≥ COMMON_PREFIX lần."""
    count = Counter(m.split()[0] for m in items_code.values() if m)
    if not count or max(count.values()) < COMMON_PREFIX:
        return set()
    return {t for t, m in items_code.items() if m and count[m.split()[0]] == 1}


def _propose(store):
    """Bộ nhớ → {khóa dòng (_don_vi): (mã đề xuất | '', cần kiểm, lý do, mô tả máy đọc)}: mã RapidOCR, so với LLM (nếu đã hỏi) và xét
    tiền tố lẻ (tính trên mọi GCN của thư mục, kể cả từng GCN trong file gộp). Mục có 'chot' (mã người dùng đã duyệt ở lần đổi tên /
    tách trước, kể cả mã sửa tay) → đề xuất đúng mã đó, không hỏi lại."""
    out = {}
    for name, m in _unit(store).items():
        code, check, reason, llm = m.get('ma') or '', bool(m.get('can_kiem')), m.get('ly_do') or '', m.get('llm')
        p = (m.get('phieu') or {}).get(code) or {}
        describe = f'RapidOCR: {code} ({p.get("phieu", 0)} phiếu, điểm {p.get("diem", 0)})' if code else 'RapidOCR: không ra mã'
        if code and llm:
            describe += f' · LLM: {llm}'
            check, reason = (False, '') if llm == code else (True, 'llm_khac')   # khác nhau: mã đề xuất VẪN là mã RapidOCR, LLM chỉ để so sánh
        out[name] = [m['chot'], False, '', describe, True] if m.get('chot') else [code, check, reason, describe, bool(code and llm)]
    for t in odd_prefix({t: v[0] for t, v in out.items()}):
        if not out[t][1] and not out[t][4]:                                   # mục LLM đã đọc trùng / người đã duyệt: không xét tiền tố lẻ
            out[t][1:3] = True, 'tien_to_le'
    return {t: tuple(v[:4]) for t, v in out.items()}


def _note(reason, item):
    """Câu lý do cần kiểm / không ra mã; 'llm_khac' kèm mã LLM đọc."""
    return REASON_NAME.get(reason, '') + (f': {item.get("llm")}' if reason == 'llm_khac' else '')


def plan(folder, store, edits=None, gcn=False):
    """Mỗi PDF một dòng — file có từ hai GCN thì MỖI GCN một dòng ('tach': True: bấm Đổi tên là cắt các trang 'cac_trang' của GCN đó ra
    file <Mã>.pdf) — {'ten' (file đang có), 'khoa' (khóa dòng: tên file, dòng tách '<tên>|<thứ tự>'), 'tach', 'trang' ('9–10' | ''),
    'cac_trang', 'ma_may' (đề xuất), 'ma' (đang dùng), 'ten_moi', 'tinh_trang' (khóa STATUS_NAME), 'ghi_chu', 'doi', 'nguon',
    'may_doc', 'anh' (base64 JPEG | '')}. sua: {khóa dòng: {'ma': chữ người gõ, 'doi': bool ô tick}} từ bảng trên trang — gõ mã
    khác đề xuất = Sửa tay; sửa mã ở dòng chưa tick sẵn thì coi là đồng ý đổi. Mặc định chỉ dòng Chắc được tick. gcn: tên mới có đuôi
    "-GCN" (name_by_code) — Đã đúng tên / Trùng tên mới tính theo kiểu tên đang chọn. GCN đã tách ở lần trước → 'da_tach'. Mỗi dòng còn
    mang các khóa NEN (phần chỉ thư mục + bộ nhớ đọc mã cho biết) — recalculate dựng lại kế hoạch với ô sửa khác từ chính các dòng này."""
    return recalculate(_base_rows(folder, store), edits, gcn, name_in_duplicate(folder))


BASE_FIELDS = ('ten', 'khoa', 'tach', 'cac_trang', 'anh', 'may_doc', 'ma_may', 'da_doc', 'da_tach', 'kiem', 'ghi_chu_may')


def _base_rows(folder, store):
    """Phần của ke_hoach phải có thư mục + bộ nhớ đọc mã: mỗi dòng kế hoạch một dict theo NEN — 'ma_may' (mã đề xuất; GCN đã tách: mã đã
    dùng), 'da_doc' (file có mục bộ nhớ còn dùng được), 'da_tach' (tên file đã tách ra | ''), 'kiem' (đề xuất cần kiểm), 'ghi_chu_may'
    (lý do cần kiểm) — chưa xét ô sửa, kiểu tên, trùng tên (recalculate làm nốt)."""
    folder = Path(folder)
    propose = _propose(store)
    rows = []

    def one_row(name, key, item, split):
        d = {'ten': name, 'khoa': key, 'tach': split, 'cac_trang': [], 'anh': '', 'may_doc': '', 'ma_may': '', 'da_doc': item is not None,
             'da_tach': '', 'kiem': False, 'ghi_chu_may': ''}
        rows.append(d)
        if item is None:
            return
        d['cac_trang'] = list(item.get('cac_trang') or ([item['trang']] if split and item.get('trang') else []))
        d['anh'] = item.get('anh') or ''
        if item.get('da_tach'):
            d.update(da_tach=item['da_tach'], ma_may=item.get('chot') or item.get('ma') or '')
            return
        d['ma_may'], d['kiem'], reason, d['may_doc'] = propose[key]
        d['ghi_chu_may'] = _note(reason, item) if d['kiem'] else ''

    for p in list_pdf(folder):
        item = store.get(p.name) if _still_used(p, store.get(p.name)) else None
        if item and item.get('gcn'):
            for k, g in enumerate(item['gcn']):
                one_row(p.name, f'{p.name}|{k}', g, True)
        else:
            one_row(p.name, p.name, item, False)
    return rows


def name_in_duplicate(folder):
    """Tên (chữ thường) các file đang nằm trong thư mục con DUPLICATE_FOLDER — file trùng mã chuyển vào đó không được đè lên."""
    center_dir = Path(folder) / DUPLICATE_FOLDER
    return {p.name.lower() for p in center_dir.iterdir()} if center_dir.is_dir() else set()


def recalculate(base_rows, edits=None, gcn=False, duplicate_existing=()):
    """ke_hoach không cần thư mục: `nen` là dòng của _base_rows, hoặc chính các dòng của một kế hoạch đã lập (chúng giữ nguyên các khóa
    NEN) — máy chủ trung tâm tính lại kế hoạch theo ô sửa trên bảng trong khi thư mục nằm ở máy thợ (17/11/2026). trung_da_co: tên file
    đang có trong DUPLICATE_FOLDER (name_in_duplicate). Cùng quy tắc, cùng kết quả với ke_hoach."""
    row = []
    for n in base_rows:
        name, key, split, code, check = n['ten'], n['khoa'], n['tach'], n['ma_may'], n['kiem']
        s = (edits or {}).get(key) or {}
        d = {**{k: n[k] for k in BASE_FIELDS}, 'cac_trang': list(n['cac_trang']), 'trang': _page_range(n['cac_trang']), 'ma': '', 'ten_moi': '',
             'tinh_trang': 'chua_doc', 'ghi_chu': '', 'doi': False, 'nguon': 'Máy đọc', '_chac': False}
        row.append(d)
        if not n['da_doc']:
            continue
        if n['da_tach']:
            d.update(ma=code, tinh_trang='da_tach', ghi_chu=f'Đã tách thành {n["da_tach"]}')
            continue
        d.update(ma=code, tinh_trang='khong_ma' if not code else 'can_kiem' if check else 'chac', ghi_chu=n['ghi_chu_may'])
        tick_ready = bool(code) and not check and (split or name_by_code(code, gcn) != name)      # dòng Chắc (chưa đúng tên) được tick sẵn trên bảng
        remove = config.nfc(s['ma']) if 'ma' in s else code
        done_edit = remove.replace(' ', '').upper() != code.replace(' ', '')
        if done_edit:
            d.update(ma=normalize_code(remove), nguon='Sửa tay', tinh_trang='sua_tay' if normalize_code(remove) else 'ma_sai' if remove else 'khong_ma',
                     ghi_chu='' if normalize_code(remove) or not remove else 'Mã gồm 1–2 chữ cái rồi 6 hoặc 8 chữ số, ví dụ CI 540241')
        d['doi'] = True if done_edit and not tick_ready else bool(s.get('doi', tick_ready))
        # điều kiện tự xử lý trùng mã: máy đọc chắc, người gõ mã, hoặc dòng Cần kiểm người dùng đã xem ảnh và tick
        d['_chac'] = d['tinh_trang'] in ('chac', 'sua_tay') or (d['tinh_trang'] == 'can_kiem' and d['doi'])
        if d['ma']:
            d['ten_moi'] = name_by_code(d['ma'], gcn)
            if not split and d['ten_moi'] == name:
                d.update(tinh_trang='da_dung', ghi_chu='')
    _process_duplicates({str(t).lower() for t in duplicate_existing}, row)
    for d in row:
        del d['_chac']
        if d['tinh_trang'] not in RENAMEABLE:
            d['doi'] = False
    return row


def _process_duplicates(existing, row):
    """Nhiều file cùng tên mới (cùng mã). Người dùng chốt 10/11/2026: MỘT file giữ tên <Mã>.pdf (file đang mang sẵn tên đó, không thì
    file đứng trước theo thứ tự tên), các file còn lại chuyển vào thư mục con DUPLICATE_FOLDER thành '<Mã> (2).pdf', '<Mã> (3).pdf'… và nhật ký
    ghi Trùng — CHỈ khi mọi file trong nhóm đều chắc (Chắc / Sửa tay / Cần kiểm đã tick / Đã đúng tên mà máy đọc chắc): hai file cùng mã
    có thể do máy đọc sai một file, file Cần kiểm chưa ai xem không được giấu vào _trung. Còn lại (có file Cần kiểm, file giữ tên bị bỏ tick, tên bị một file khác
    chưa đọc / sắp đổi đi chiếm) → 'trung', không đổi, người xem. Nhóm có dòng TÁCH (GCN cắt ra từ file gộp) không tự chuyển vào _trung:
    hai GCN cùng mã trong một file gộp gần như chắc là máy đọc nhầm một bìa → 'trung', người sửa mã. GCN đã tách không tính.
    da_co: tập tên (chữ thường) đang có trong DUPLICATE_FOLDER (name_in_duplicate) — hàm thêm tên mới cấp vào tập này."""
    group = {}
    for d in row:
        if d['ten_moi'] and d['tinh_trang'] != 'da_tach':
            group.setdefault(d['ten_moi'].lower(), []).append(d)
    by_name = {d['ten'].lower(): {} if d['tach'] else d for d in row}       # file gộp không phải một dòng: {} không nằm trong nhóm nào
    receive = lambda x: x['ten'] + (f' (trang {x["trang"]})' if x['tach'] else '')
    for new, items in group.items():
        owner = by_name.get(new)                                              # file đang mang đúng tên này (nếu có)
        if owner is not None and owner not in items:                                # file đó đọc ra mã khác / chưa đọc: không ghi đè
            for d in items:
                d.update(tinh_trang='trung', ghi_chu=f'Thư mục đã có file {d["ten_moi"]}')
            continue
        if len(items) == 1:
            continue
        keep = owner or items[0]
        if any(d['tach'] for d in items) or not all(d['_chac'] for d in items) or (keep is not owner and not keep['doi']):
            for d in items:
                if d['tinh_trang'] != 'da_dung':
                    other = [receive(x) for x in items if x is not d]
                    d.update(tinh_trang='trung', ghi_chu=f'Cùng mã với {", ".join(other)}')
            continue
        root_name, number = Path(keep['ten_moi']).stem, 2
        for d in items:
            if d is keep:
                continue
            while (name := f'{root_name} ({number}).pdf').lower() in existing:
                number += 1
            existing.add(name.lower())
            d.update(tinh_trang='trung_chuyen', ten_moi=f'{DUPLICATE_FOLDER}/{name}', giu=keep['ten_moi'],
                     ghi_chu=f'Cùng mã với {keep["ten"]} — chuyển vào {DUPLICATE_FOLDER}')


def label_row(d):
    """Tên hiện tại của một dòng kế hoạch: tên file; GCN trong file gộp kèm trang ('001.pdf (trang 3–4)')."""
    return d['ten'] + (f' (trang {d["trang"]})' if d['tach'] else '')


def plan_summary(customer):
    """Kế hoạch → khối đổi tên dưới bảng: {'summary' (câu markdown "Sẽ đổi tên **K** file · …"), 'chu_thich' ([{ten, ghi_chu}] của dòng
    Mã gõ sai dạng / Trùng tên mới), 'se_doi', 'so_tach', 'xem_truoc' ([{ten, ten_moi, nguon}] các dòng sẽ đổi)} — dùng chung cho trang
    trên máy (ui/api/routers/doi_ten_gcn.py) và bản chạy ở máy thợ (trung_tam/may_tho.py)."""
    will_change = [d for d in customer if d['doi']]
    number_split = sum(1 for d in will_change if d['tach'])
    count = Counter(d['tinh_trang'] for d in customer)
    pending_tick = sum(1 for d in customer if d['tinh_trang'] == 'can_kiem' and not d['doi'])
    number_convert = sum(1 for d in will_change if d['tinh_trang'] == 'trung_chuyen')
    part = [f'Sẽ đổi tên **{len(will_change) - number_convert - number_split}** file']
    if number_split:
        part.append(f'tách **{number_split}** GCN ra file riêng (file gốc tách đủ mọi GCN thì chuyển vào thư mục {ROOT_FOLDER})')
    if number_convert:
        part.append(f'chuyển **{number_convert}** file trùng mã vào thư mục {DUPLICATE_FOLDER}')
    if pending_tick:
        part.append(f'{pending_tick} dòng Cần kiểm chưa tick')
    for k, sentence in (('khong_ma', 'chưa có mã'), ('ma_sai', 'mã gõ sai dạng'), ('trung', 'trùng tên mới'), ('da_dung', 'đã đúng tên'),
                   ('da_tach', 'GCN đã tách'), ('chua_doc', 'chưa đọc')):
        if count[k]:
            part.append(f'{count[k]} {sentence}')
    return {'tom_tat': ' · '.join(part), 'se_doi': len(will_change), 'so_tach': number_split,
            'chu_thich': [{'ten': label_row(d), 'ghi_chu': d['ghi_chu']} for d in customer if d['tinh_trang'] in ('ma_sai', 'trung')],
            'xem_truoc': [{'ten': label_row(d), 'ten_moi': d['ten_moi'], 'nguon': d['nguon']} for d in will_change]}


# ---------------------------------------------------------------- nhật ký đọc mã (hiện ở cuối trang, lấy từ bộ nhớ)
def duration_text(paper):
    """Số giây → '42 giây' / '5 phút 10 giây' / '1 giờ 3 phút'."""
    g = int(round(paper))
    if g < 60:
        return f'{g} giây'
    if g < 3600:
        return f'{g // 60} phút {g % 60} giây'
    return f'{g // 3600} giờ {g % 3600 // 60} phút'


def read_row(name, item, result=None):
    """Một dòng nhật ký đọc mã của một file: mã RapidOCR đọc, kết quả, số phiếu / điểm, trang ra mã, mã model OCR đọc, số giây (RapidOCR
    + model), giờ đọc. ket_qua None → theo riêng RapidOCR (bảng chạy trực tiếp lúc đang đọc, chưa xét cả lô). File có từ hai GCN (mục
    có 'gcn', bảng chạy trực tiếp) → một dòng tóm tắt: thấy bao nhiêu GCN, bao nhiêu đọc ra mã."""
    if item.get('gcn'):
        has_code = sum(1 for g in item['gcn'] if g.get('ma'))
        certain = sum(1 for g in item['gcn'] if g.get('ma') and not g.get('can_kiem'))
        return {'Tên file': name, 'Mã máy đọc': f'{len(item["gcn"])} GCN', 'Phiếu': None, 'Điểm': None, 'Trang': f'{item.get("so_trang") or ""} trang',
                'Kết quả': f'File gộp {len(item["gcn"])} GCN — đọc ra mã {has_code} (chắc {certain}); mỗi GCN một dòng ở bảng dưới',
                'Model OCR đọc': '', 'Giây': item.get('giay'), 'Đọc lúc': item.get('luc') or ''}
    code = item.get('ma') or ''
    p = (item.get('phieu') or {}).get(code) or {}
    if result is None:
        process = _note(item.get('ly_do') or '', item)
        result = ('Cần kiểm' if item.get('can_kiem') else 'Chắc') if code else 'Chưa có mã'
        result += f': {process}' if process and (item.get('can_kiem') or not code) else ''
    paper = item.get('giay')
    return {'Tên file': name, 'Mã máy đọc': code, 'Kết quả': result, 'Phiếu': p.get('phieu') if code else None, 'Điểm': p.get('diem') if code else None,
            'Trang': _page_range(item['cac_trang']) if len(item.get('cac_trang') or ()) > 1 else item.get('trang'),     # '9–10'; một trang: số
            'Model OCR đọc': item.get('llm') or '',
            'Giây': None if paper is None else round(paper + (item.get('giay_llm') or 0), 1), 'Đọc lúc': item.get('luc') or ''}


def read_journal_rows(folder, store):
    """Nhật ký đọc mã các PDF đang có trong thư mục, lấy từ bộ nhớ (còn nguyên sau F5 và sau khi đổi tên) → (tóm tắt, dòng từng file).
    Tóm tắt: 'tep' (số PDF), 'da_doc', 'ra_ma' / 'khong_ma' (RapidOCR có đọc ra mã không), 'chac' / 'can_kiem' (sau khi so model OCR và
    xét tiền tố lẻ; file đã đổi tên theo mã đã duyệt tính là chắc), 'giay' (tổng thời gian các file có số đo), 'co_giay' (số file có
    số đo — file đọc trước khi có nhật ký thì không có), 'trang' / 'giay_trang' (tổng số trang và tổng thời gian của các file có cả
    số đo lẫn số trang — để tính giây mỗi TRANG: file 12 trang với file 346 trang không so được theo file). File có từ hai GCN: 'tep' / 'da_doc' / thời gian vẫn đếm theo FILE, còn
    'ra_ma' / 'khong_ma' / 'chac' / 'can_kiem' và các dòng đếm theo từng GCN (số giây của file ghi ở dòng GCN đầu)."""
    folder = Path(folder)
    title, status, row = _propose(store), Counter(), []
    for p in list_pdf(folder):
        status['tep'] += 1
        item = store.get(p.name)
        if not _still_used(p, item):
            continue
        status['da_doc'] += 1
        if item.get('giay') is not None:
            paper = item.get('giay_thuc', item['giay'] + (item.get('giay_llm') or 0))             # thời gian thực (đọc song song: nhỏ hơn tổng từng file)
            status['co_giay'] += 1
            status['giay'] += paper
            if item.get('so_trang'):
                status['trang'] += item['so_trang']
                status['giay_trang'] += paper
        for k, g in enumerate(item.get('gcn') or [item]):
            code, check, reason, _ = title[f'{p.name}|{k}' if item.get('gcn') else p.name]
            status['ra_ma' if g.get('ma') else 'khong_ma'] += 1
            if code:
                status['can_kiem' if check and not g.get('da_tach') else 'chac'] += 1
            if g.get('da_tach'):
                result = f'Đã tách thành {g["da_tach"]}'
            elif g.get('chot'):
                result = f'Đã đổi tên theo mã {g["chot"]}'
            elif code:
                result = f'Cần kiểm: {_note(reason, g)}' if check else 'Chắc'
            else:
                result = 'Chưa có mã' + (f': {_note(g.get("ly_do") or "", g)}' if g.get('ly_do') else '')
            row.append(read_row(p.name, g if g is item else {**g, 'giay': None if k else item.get('giay'), 'luc': item.get('luc')}, result))
    return {k: status[k] for k in ('tep', 'da_doc', 'ra_ma', 'khong_ma', 'chac', 'can_kiem', 'giay', 'co_giay', 'trang', 'giay_trang')}, row


def read_journal_summary(status):
    """Tóm tắt của read_journal → câu "**Nhật ký đọc mã** — đã đọc **M/N** file · ra mã … · không ra mã … · tổng …, trung bình …" trên
    khối Kết quả đọc từng file (trang trên máy; máy thợ trả lên bản web — 17/11/2026)."""
    part = [f'đã đọc **{status["da_doc"]}/{status["tep"]}** file', f'ra mã **{status["ra_ma"]}** (Chắc {status["chac"]}, Cần kiểm {status["can_kiem"]})',
            f'không ra mã **{status["khong_ma"]}**']
    if status['co_giay']:
        # theo TRANG khi biết số trang (người dùng 13/11/2026: "trung bình tận 44 giây" — lô có file 346 trang); mục đọc kiểu cũ: theo file
        notice = (f'{_number(status["giay_trang"] / status["trang"])} giây/trang ({_thousand(status["trang"])} trang)' if status['trang'] else
              f'{status["giay"] / status["co_giay"]:.1f}'.replace('.', ',') + ' giây/file')
        part.append(f'tổng **{duration_text(status["giay"])}**, trung bình {notice}'
                    + (f' ({status["da_doc"] - status["co_giay"]} file đọc trước đó chưa đo thời gian)' if status['co_giay'] != status['da_doc'] else ''))
    else:
        part.append('thời gian: các file này đọc trước khi có số đo')
    return '**Nhật ký đọc mã** — ' + ' · '.join(part)


def _save_read_journal(folder, store, items_name):
    """Ghi nhật ký của MỘT lượt Đọc mã ra Excel ngay trong thư mục: nhat_ky_doc_ma_<YYYYMMDD>_<HHMMSS>.xlsx, mỗi file vừa đọc một dòng
    (file có từ hai GCN: mỗi GCN một dòng kèm Trang) theo READ_JOURNAL_COLUMN → tên file nhật ký. Thư mục không ghi được → OSError."""
    fly_hour, machine, items_name = datetime.now(), name_machine(), set(items_name)
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = SHEET
    ws.append(READ_JOURNAL_COLUMN)
    for c in ws[1]:
        c.font = Font(bold=True)
        c.fill = PatternFill('solid', fgColor='DDEBF7')
    for owner_column, width in zip('ABCDEFGHIJ', (20, 14, 28, 10, 14, 52, 8, 8, 16, 8)):
        ws.column_dimensions[owner_column].width = width
    ws.freeze_panes = 'A2'
    for d in read_journal_rows(folder, store)[1]:
        if d['Tên file'] in items_name:
            ws.append(excel_io.text_row(ws, [{'Thời điểm': d['Đọc lúc'] or f'{fly_hour:%Y-%m-%d %H:%M:%S}', 'Máy': machine, **d}.get(c, '')
                                             for c in READ_JOURNAL_COLUMN]))          # tên file / mã '=…' là ô chữ, không thành công thức
    root_name, number = f'{READ_JOURNAL_PREFIX}_{fly_hour:%Y%m%d_%H%M%S}', 1
    while (folder / (name := f'{root_name}{"" if number == 1 else f"_{number}"}.xlsx')).exists():          # hai lượt đọc trong cùng một giây
        number += 1
    wb.save(folder / name)
    return name


# ---------------------------------------------------------------- nhật ký + đổi tên
def journal_list(folder):
    """Các file nhật ký đổi tên trong thư mục, mới nhất trước. Mỗi lần bấm Đổi tên ghi MỘT file riêng
    nhat_ky_doi_ten_<YYYYMMDD>_<HHMMSS>.xlsx (người dùng chốt 10/11/2026 sau khi thử); bản thí điểm đầu ghi nối vào một file
    nhat_ky_doi_ten.xlsx — vẫn đọc, xếp cuối."""
    items = [f for f in Path(folder).iterdir() if f.is_file() and f.suffix.lower() == '.xlsx' and f.name.lower().startswith(JOURNAL_PREFIX)]
    return sorted(items, key=lambda f: f.name.lower(), reverse=True)


def _read_one_journal(f):
    """Dòng của một file nhật ký (dict theo COT, đúng thứ tự ghi); file hỏng / đang ghi dở / không đúng mẫu → None."""
    try:
        wb = openpyxl.load_workbook(f, read_only=True, data_only=True)
    except Exception:                                    # zip hỏng, không phải Excel, đang bị chương trình khác khóa
        return None
    try:
        if SHEET not in wb.sheetnames:
            return None
        row = wb[SHEET].iter_rows(values_only=True)
        first = [config.nfc(c) for c in next(row, ())]
        return [{c: config.nfc(r[first.index(c)]) if c in first and first.index(c) < len(r) else '' for c in COLUMN}
                for r in row if r and any(v not in (None, '') for v in r)]
    finally:
        wb.close()


def read_journal(folder):
    """Dòng nhật ký của mọi lần đổi tên trong thư mục (dict theo COT + 'File nhật ký'), mới nhất trước; file không đọc được thì bỏ qua."""
    out = []
    for f in journal_list(folder):
        for d in (_read_one_journal(f) or [])[::-1]:
            out.append({**d, 'File nhật ký': f.name})
    return out


def _save_journal(temp, row):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = SHEET
    ws.append(COLUMN)
    for c in ws[1]:
        c.font = Font(bold=True)
        c.fill = PatternFill('solid', fgColor='DDEBF7')
    for owner_column, width in zip('ABCDEFGHI', (20, 14, 28, 10, 28, 14, 12, 52, 40)):
        ws.column_dimensions[owner_column].width = width
    ws.freeze_panes = 'A2'
    for d in row:
        ws.append(excel_io.text_row(ws, [d.get(c, '') for c in COLUMN]))     # tên file / mã '=…' là ô chữ: đọc lại không thành ô trống
    wb.save(temp)


class RenamedNotFullyWritten(Exception):
    """Đổi tên đã chạy (kq: file nào đổi thật, file nào không) nhưng ghi bộ nhớ mã đã duyệt / file nhật ký SAU khi đổi bị lỗi. Không phải
    OSError: trang bắt OSError báo "Chưa đổi tên file nào" — sai, vì file đã đổi (10/11/2026). str(e) là câu tiếng Việt cho người dùng."""

    def __init__(self, sentence, result, name_nk):
        super().__init__(sentence)
        self.result, self.name_nk = result, name_nk


def _split_page(source, target, pages, in_progress_open):
    """Chép các trang cac_trang (số trang từ 1) của PDF nguon thành file mới dich: chép nguyên đối tượng trang (ảnh quét không nén lại,
    đo 13/11/2026: 2 trang ~2 MB, 0,02 s), không sửa file nguồn, KHÔNG ghi đè (ghi file tạm cùng thư mục rồi os.rename — đích đã có thì
    lỗi). dang_mo: {đường dẫn: PdfDocument đang mở} — file gộp 173 GCN chỉ mở một lần; người gọi đóng."""
    import pypdfium2 as pdfium
    with config.PDFIUM_LOCK:
        root = in_progress_open.get(source)
        if root is None:
            root = in_progress_open[source] = pdfium.PdfDocument(str(source))
        new = pdfium.PdfDocument.new()
        fd, temp = tempfile.mkstemp(dir=target.parent, prefix='tach.', suffix='.tmp')
        os.close(fd)
        try:
            new.import_pages(root, [t - 1 for t in pages])
            if not pages or len(new) != len(pages):
                raise ValueError('không chép đủ trang')
            new.save(temp)
            if target.exists():
                raise FileExistsError(str(target))
            os.rename(temp, target)
        finally:
            new.close()
            if os.path.exists(temp):
                os.remove(temp)


def rename(folder, rows):
    """Đổi tên các dòng kế hoạch có 'doi' (os.rename trong cùng thư mục, không ghi đè), chuyển mục bộ nhớ sang tên mới kèm 'chot' = mã
    đã dùng, và ghi MỘT file nhật ký riêng cho lần bấm này (mỗi dòng một file được đổi / không đổi được kèm lý do). Dòng TÁCH ('tach' —
    GCN trong file có từ hai GCN): cắt các trang 'cac_trang' của file 'ten' thành file 'ten_moi' (_split_page), ghi 'da_tach' vào mục
    GCN đó trong bộ nhớ và thêm mục cho file mới (đã chốt mã — lần sau là Đã đúng tên, không đọc lại); file gốc mà MỌI GCN đã tách thì
    chuyển nguyên vẹn vào ROOT_FOLDER (một dòng nhật ký), còn GCN chưa tách thì ở lại để tách tiếp. Dòng trùng mã
    (trung_chuyen) làm SAU các dòng đổi tên, chuyển vào DUPLICATE_FOLDER chỉ khi file giữ tên đã mang tên đó (file giữ tên đổi hỏng → để
    nguyên, ghi lý do); bộ nhớ bỏ mục của file đã chuyển.
    → ([(tên cũ, tên mới, lỗi | '')], tên file nhật ký | None khi không có dòng nào để đổi) — dòng tách: tên cũ là file gộp, file gốc
    chuyển đi: tên mới '<ROOT_FOLDER>/<tên>'. Thư mục không ghi được → OSError, CHƯA đổi
    file nào (file nhật ký tạm được tạo trước khi đổi). Đã đổi được ít nhất một file mà ghi bộ nhớ / nhật ký sau đó lỗi → DaDoiChuaGhiDu
    mang kết quả thật (vẫn thử ghi phần còn lại); không file nào đổi được thì lỗi ghi ném nguyên như cũ."""
    folder = Path(folder)
    order = lambda d: 2 if d['tinh_trang'] == 'trung_chuyen' else 1 if d.get('tach') else 0
    work = sorted((d for d in rows if d.get('doi') and d.get('tinh_trang') in RENAMEABLE), key=order)
    if not work:
        return [], None
    fly_hour = datetime.now()
    fd, temp = tempfile.mkstemp(dir=folder, prefix=JOURNAL_PREFIX + '.', suffix='.tmp')
    os.close(fd)
    in_progress_open = {}
    try:
        store = read_cache(folder)
        time, machine, result, journal = fly_hour.strftime('%Y-%m-%d %H:%M:%S'), name_machine(), [], []
        for d in work:
            source, target = folder / d['ten'], folder / d['ten_moi']
            convert, split = d['tinh_trang'] == 'trung_chuyen', bool(d.get('tach'))
            error = ''
            if not source.is_file():
                error = 'không còn file này trong thư mục'
            elif convert and not (folder / d['giu']).is_file():
                error = f'chưa có file {d["giu"]} giữ mã này nên chưa chuyển'
            elif target.exists() and (split or not os.path.samefile(source, target)):
                error = f'thư mục {DUPLICATE_FOLDER} đã có file cùng tên' if convert else 'thư mục đã có file cùng tên'
            elif split:
                try:
                    _split_page(source, target, d['cac_trang'], in_progress_open)
                except PermissionError:
                    error = 'file đang mở ở chương trình khác'
                except Exception:                                            # pdfium ném lỗi riêng theo bản; file hỏng, đĩa đầy
                    error = 'không cắt được các trang này ra file mới'
            else:
                try:
                    if convert:
                        target.parent.mkdir(exist_ok=True)
                    os.rename(source, target)
                except PermissionError:
                    error = 'file đang mở ở chương trình khác'
                except OSError:
                    error = 'máy không cho đổi tên file'
            if not error and split:
                g = item_of(store, d['khoa'])
                if g is not None and g is not store.get(d['khoa']):
                    g.update(da_tach=d['ten_moi'], chot=d['ma'])
                    store[d['ten_moi']] = {**g, 'dau': _first(target), 'kieu': READ_KIND, 'trang': 1, 'luc': time, 'so_trang': len(d['cac_trang']),
                                         'cac_trang': list(range(1, len(d['cac_trang']) + 1))}
                    del store[d['ten_moi']]['da_tach']
            elif not error and d['ten'] in store:
                item = store.pop(d['ten'])
                if not convert:                                               # file chuyển vào _trung: ra khỏi thư mục, bỏ khỏi bộ nhớ
                    store[d['ten_moi']] = {**item, 'chot': d['ma']}             # nhớ mã đã duyệt: lần sau không đề xuất lại mã máy đọc
            result.append((d['ten'], d['ten_moi'], error))
            done = f'Trùng mã với {d["giu"]} — đã chuyển vào {DUPLICATE_FOLDER}' if convert else 'Đã tách ra file riêng' if split else 'Đã đổi'
            journal.append({'Thời điểm': time, 'Máy': machine, 'Tên cũ': d['ten'], 'Trang': d['trang'] if split else '', 'Tên mới': d['ten_moi'],
                            'Mã GCN': d['ma'], 'Nguồn mã': d['nguon'], 'Máy đọc': d['may_doc'],
                            'Kết quả': f'Không {"tách" if split else "đổi"}: {error}' if error else done})
        with config.PDFIUM_LOCK:                                             # đóng file gộp trước khi chuyển nó đi (Windows khóa file đang mở)
            for read in in_progress_open.values():
                read.close()
            in_progress_open.clear()
        for name in dict.fromkeys([d['ten'] for d in work if d.get('tach')]):     # file gộp vừa tách: đủ mọi GCN → chuyển file gốc vào _goc
            gcn = (store.get(name) or {}).get('gcn') or []
            if not gcn or not all(g.get('da_tach') for g in gcn) or not (folder / name).is_file():
                continue
            root_dir, number, name_root = folder / ROOT_FOLDER, 2, name
            while (root_dir / name_root).exists():
                name_root, number = f'{Path(name).stem} ({number}){Path(name).suffix}', number + 1
            error = ''
            try:
                root_dir.mkdir(exist_ok=True)
                os.rename(folder / name, root_dir / name_root)
                del store[name]
            except PermissionError:
                error = 'file đang mở ở chương trình khác'
            except OSError:
                error = 'máy không cho chuyển file'
            result.append((name, f'{ROOT_FOLDER}/{name_root}', error))
            journal.append({'Thời điểm': time, 'Máy': machine, 'Tên cũ': name, 'Trang': '', 'Tên mới': f'{ROOT_FOLDER}/{name_root}', 'Mã GCN': '',
                            'Nguồn mã': '', 'Máy đọc': '', 'Kết quả': f'Đã tách đủ {len(gcn)} GCN nhưng không chuyển được file gốc: {error}' if error
                            else f'Đã tách đủ {len(gcn)} GCN — file gốc chuyển vào {ROOT_FOLDER}'})
        done_change = sum(1 for _, _, error in result if not error)
        missing, error_first = [], None
        try:
            _save_cache(folder, store)
        except OSError as e:
            missing.append('bộ nhớ mã đã duyệt (lần đọc sau máy sẽ đề xuất lại mã máy đọc cho các file vừa đổi)')
            error_first = e
        name_nk = None
        try:
            _save_journal(temp, journal)
            root_name, number = f'{JOURNAL_PREFIX}_{fly_hour:%Y%m%d_%H%M%S}', 1
            while (folder / (name := f'{root_name}{"" if number == 1 else f"_{number}"}.xlsx')).exists():      # hai lần bấm trong cùng một giây
                number += 1
            os.replace(temp, folder / name)
            name_nk = name
        except OSError as e:
            missing.append('file nhật ký của lần này')
            error_first = error_first or e
        if missing:
            if not done_change:
                raise error_first
            raise RenamedNotFullyWritten(f'Đã đổi tên {done_change} file nhưng chưa ghi được ' + ' và '.join(missing)
                                 + ' — thư mục / ổ đĩa không ghi được (đầy, chỉ đọc, file đang mở)', result, name_nk) from error_first
    finally:
        with config.PDFIUM_LOCK:
            for read in in_progress_open.values():
                read.close()
        if os.path.exists(temp):
            os.remove(temp)
    return result, name_nk


def rename_result_sentence(customer, result, name_nk, side_report=''):
    """Kết quả rename (kq, tên file nhật ký) của kế hoạch kh → câu cho người dùng {'thanh_cong' ('' khi không file nào đổi được),
    'canh_bao' (câu của DaDoiChuaGhiDu), 'loi': [mỗi file không đổi / tách / chuyển được một câu]} — dùng chung cho trang trên máy
    (ui/api/routers/doi_ten_gcn.py) và bản chạy ở máy thợ (trung_tam/tho_doi_ten.py)."""
    done, broken = [k for k in result if not k[2]], [k for k in result if k[2]]
    level_split = {(d['ten'], d['ten_moi']) for d in customer if d['tach']}
    convert = sum(1 for k in done if k[1].startswith(DUPLICATE_FOLDER + '/'))
    root = sum(1 for k in done if k[1].startswith(ROOT_FOLDER + '/'))
    split = sum(1 for k in done if tuple(k[:2]) in level_split)
    change = len(done) - convert - root - split
    part = [f'Đã đổi tên {change} file'] if change or not split else []
    if split:
        part.append(('tách' if part else 'Đã tách') + f' {split} GCN ra file riêng'
                    + (f' (chuyển {root} file gốc đã tách đủ vào thư mục {ROOT_FOLDER})' if root else ''))
    if convert:
        part.append(f'chuyển {convert} file trùng mã vào thư mục {DUPLICATE_FOLDER}')
    kind_work = lambda old, new: 'tách' if (old, new) in level_split else 'chuyển' if new.startswith(ROOT_FOLDER + '/') else 'đổi'
    return {'thanh_cong': (', '.join(part) + (f' — nhật ký của lần này: {name_nk}.' if name_nk else '.')) if done else '',
            'canh_bao': side_report + '.' if side_report else '',
            'loi': [f'Không {kind_work(old, new)} được {old} → {new}: {reason}.' for old, new, reason in broken]}
