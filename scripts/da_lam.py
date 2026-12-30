"""
Danh sách hồ sơ ĐÃ LÀM của địa bàn (07/11/2026): báo cáo BIEU 01 của những hồ sơ GCN đã thu, đã nhập trước đây ("Biểu 1" người dùng
gửi cho Cẩm Lý — 1.693 mã GCN + 4.154 dòng thửa UBND chỉ có tờ/thửa). Hồ sơ có trong danh sách thì không làm nữa:
  - Bước 4 (--don-vi): hồ sơ quét có mã trong danh sách → không OCR (log "• N hồ sơ đã có trong <file> (đã làm) — không OCR"); --ke-ca-da-lam
    để vẫn OCR.
  - Bước 5: dòng có C (số phát hành GCN sau rà soát) hoặc mã hồ sơ trong danh sách → không vào BIEU 01, không đánh dấu sổ, liệt kê ở
    DoiChieu; dòng có tờ/thửa V/W trùng một dòng của danh sách dưới mã khác → chỉ ghi chú (GCN cấp đổi? quy đổi tờ sai?).
  - Trang Rà soát: khung báo hồ sơ của phiên đã có trong danh sách.
  - Bước 0/1 (--da-xu-ly, "Tổng hợp thửa đã xử lý"): cùng cách đọc file (doc_file) — thửa theo tờ/thửa bản đồ địa chính (V/W).

Khai cho địa bàn trong data/<tỉnh>/<xã>/dia_ban.json (cùng file với "ma_xa"):  {"da_lam": {"file": "Bieu 1.xlsx", "sheet": "BIEU 01"}}
— "file" là tên file trong dau_vao/excel/ (chỗ dành cho Tổng hợp thửa đã xử lý của Bước 0/1) hoặc đường dẫn tuyệt đối; sửa ở thanh bên
(trang Quản trị địa bàn → Danh sách đã làm). Chưa khai → doc() trả None, mọi bước chạy như trước. Khai mà file mất / sai sheet / thiếu cột → DaLamLoi (Bước
4/5 chỉ cảnh báo rồi chạy tiếp, không bỏ qua gì).

Bố cục BIEU 01 đọc được: mẫu hiện hành (dòng 1–3 tiêu đề, dòng 4 số thứ tự cột, dữ liệu từ dòng 5 — tiêu đề V/W ở dòng 2) và mẫu cũ (tiêu
đề dòng 1, dữ liệu từ dòng 4). Dòng tiêu đề = dòng đầu (trong 30 dòng) có cả hai tiêu đề "Số hiệu tờ trên bản đồ địa chính" / "Số thứ tự
thửa trên bản đồ địa chính"; dòng số thứ tự cột (ô V/W = số thứ tự của cột đó) và dòng tiêu đề lặp cuối file bị bỏ. Mã GCN so khớp như
config.dossier_code_key (NFC, gộp khoảng trắng, không phân biệt hoa thường); ô C không có chữ số ("UBND xã", trống) là dòng không mã — chỉ
tính khóa tờ/thửa. Khóa tờ/thửa chuẩn hóa như 1_process_land_data.make_key ('047' = '47.0' = '47').
"""

import json
import os
import re
import unicodedata
from pathlib import Path

import config
import excel_io

LOCALITY_KEY = 'da_lam'                                   # khóa trong dia_ban.json
DEFAULT_SHEET = 'BIEU 01'
HEADER_SEARCH_ROWS = 30
CODE_COLUMN = 'Số phát hành GCN'
MAP_SHEET_COLUMN = 'Số hiệu tờ trên bản đồ địa chính'
PARCEL_COLUMN = 'Số thứ tự thửa trên bản đồ địa chính'
ADDRESS_COLUMN = 'Địa chỉ thửa đất'
OWNER_COLUMN = 'Họ và tên chủ sử dụng'                        # tiêu đề thật "Họ và tên chủ sử dụng/ Họ tên người đại diện tổ chức" — so theo đầu chuỗi

_CACHE = {}                                               # (đường dẫn, mtime_ns, cỡ, sheet) → DaLam — thanh bên / trang Rà soát vẽ lại nhiều lần


class DoneListError(RuntimeError):
    """File đã làm khai trong dia_ban.json nhưng không đọc được (mất file, không có sheet, thiếu cột)."""


class MissingSheet(DoneListError):
    pass


class MissingColumn(DoneListError):
    pass


def _normalize_name(s):
    return excel_io.normalize_name_column(s)


def _number_text(v):
    """'47', 47, 47.0, '047', ' 47 ' → '47' (như 1_process_land_data.norm_number_text); không phải số giữ nguyên (strip); None → ''."""
    if v is None:
        return ''
    t = unicodedata.normalize('NFC', str(v)).strip()
    if t.endswith('.0') and t[:-2].lstrip('-').isdigit():
        t = t[:-2]
    if t.isdigit():
        t = t.lstrip('0') or '0'
    return t


def parcel_key(sheet, parcel):
    """'<tờ>_<thửa>' đã chuẩn hóa; thiếu một trong hai → ''."""
    a, b = _number_text(sheet), _number_text(parcel)
    return f'{a}_{b}' if a and b else ''


def key_code(code):
    """Khóa so khớp mã GCN; ô không có chữ số (trống, "UBND xã", tiêu đề lặp) → '' (không phải mã)."""
    s = ' '.join(unicodedata.normalize('NFC', str(code or '')).split())
    return config.dossier_code_key(s) if any(ch.isdigit() for ch in s) else ''


class DoneList:
    """Kết quả đọc một file đã làm: ma {khóa mã → [dòng]}, sheet_parcel {khóa tờ_thửa → [dòng]}; dòng = {'dong', 'ma', 'sheet_parcel', 'chu',
    'dia_chi'} ('dong' là số dòng trong sheet, để người dùng mở file dò lại)."""

    def __init__(self, path, sheet):
        self.path, self.sheet = Path(path), sheet
        self.code, self.sheet_parcel = {}, {}
        self.row_count = 0                  # dòng dữ liệu đã đọc (có mã hoặc có tờ/thửa)
        self.row_count_has_key = 0          # dòng có khóa tờ/thửa (Bước 1 --da-xu-ly ghi log)

    @property
    def name(self):
        return self.path.name

    def __len__(self):
        return len(self.code)

    def has_code(self, code):
        return key_code(code) in self.code

    def row_of_code(self, code):
        return self.code.get(key_code(code), [])

    def by_sheet_parcel(self, sheet, parcel):
        return self.sheet_parcel.get(parcel_key(sheet, parcel), [])

    def summary(self):
        return f'{self.name} ({len(self.code)} hồ sơ GCN, {len(self.sheet_parcel)} thửa)'


def _find_header(ws, max_row, max_col):
    """(dòng tiêu đề, {tên cột chuẩn hóa: số cột}) — dòng đầu trong HEADER_SEARCH_ROWS dòng có cả hai tiêu đề tờ / thửa BĐĐC; không
    có → None."""
    for r in range(1, min(max_row, HEADER_SEARCH_ROWS) + 1):
        headers = {_normalize_name(ws.cell(r, c).value): c for c in range(1, max_col + 1) if ws.cell(r, c).value not in (None, '')}
        if MAP_SHEET_COLUMN in headers and PARCEL_COLUMN in headers:
            return r, headers
    return None


def read_from_wb(wb, sheet, name, path=None):
    """Đọc sheet `sheet` (tên so sau chuẩn hóa) của workbook đã nạp (data_only) → DaLam. KhongCoSheet / ThieuCot khi không đọc được."""
    sheet = _normalize_name(sheet) or DEFAULT_SHEET
    sheet_names = {_normalize_name(s): s for s in wb.sheetnames}
    if sheet not in sheet_names:
        raise MissingSheet(f'{name} không có sheet "{sheet}" (có: {wb.sheetnames})')
    ws = wb[sheet_names[sheet]]
    max_row, max_col = excel_io.data_bounds(ws)
    td = _find_header(ws, max_row, max_col)
    if td is None:
        first_headers = {_normalize_name(ws.cell(1, c).value) for c in range(1, max_col + 1) if ws.cell(1, c).value not in (None, '')}
        missing = next(c for c in (MAP_SHEET_COLUMN, PARCEL_COLUMN) if c not in first_headers)
        raise MissingColumn(f'{name} thiếu cột "{missing}" để đối chiếu')
    header_row, headers = td
    sheet_col, parcel_col, code_col, address_col = headers[MAP_SHEET_COLUMN], headers[PARCEL_COLUMN], headers.get(CODE_COLUMN), headers.get(ADDRESS_COLUMN)
    owner_col = next((c for t, c in headers.items() if t.startswith(OWNER_COLUMN)), None)
    result = DoneList(path or name, sheet_names[sheet])
    header_titles = {MAP_SHEET_COLUMN, PARCEL_COLUMN, CODE_COLUMN}
    for r in range(header_row + 1, max_row + 1):
        sheet_value, parcel_value = ws.cell(r, sheet_col).value, ws.cell(r, parcel_col).value
        code_value = ws.cell(r, code_col).value if code_col else None
        sheet_text, parcel_text = _number_text(sheet_value), _number_text(parcel_value)
        # dòng số thứ tự cột (dòng 4 của mẫu hiện hành: B = 1, C = 2… nên ô cột c ghi c − 1; mẫu khác có thể ghi đúng c): V, W là hai số
        # liền nhau đúng vị trí cột VÀ ô C là số (mã GCN thật luôn có chữ; file không có cột C — mẫu cũ chỉ tờ/thửa — không xét, kẻo bỏ
        # nhầm thửa 1/2 đứng ở cột B/C)
        if (code_col is not None and sheet_text.isdigit() and parcel_text.isdigit() and int(parcel_text) == int(sheet_text) + 1
                and int(sheet_text) in (sheet_col, sheet_col - 1) and _number_text(code_value).isdigit()):
            continue
        if _normalize_name(sheet_value) in header_titles or _normalize_name(code_value) in header_titles:        # tiêu đề lặp (cuối file / mỗi trang in)
            continue
        code_key, map_key = key_code(code_value), parcel_key(sheet_value, parcel_value)
        if not code_key and not map_key:
            continue
        d = {'dong': r, 'ma': ' '.join(str(code_value or '').split()) if code_key else '', 'to_thua': map_key,
             'chu': config.nfc_cell(ws.cell(r, owner_col).value) if owner_col else None,
             'dia_chi': config.nfc_cell(ws.cell(r, address_col).value) if address_col else None}
        result.row_count += 1
        if code_key:
            result.code.setdefault(code_key, []).append(d)
        if map_key:
            result.row_count_has_key += 1
            result.sheet_parcel.setdefault(map_key, []).append(d)
    return result


def _cache_file(path):
    """File đệm JSON của một file đã làm: data/_he_thong/da_lam/<băm đường dẫn>.json (file Biểu 1 thật có 8.000 ô công thức chưa lưu giá
    trị → mỗi tiến trình phải gọi LibreOffice ~10 s nếu không có đệm)."""
    import hashlib
    root = getattr(config, 'DATA_ROOT', None)
    if not root:
        return None
    data_dir = (Path(root) / 'data').resolve()
    if not Path(path).resolve().is_relative_to(data_dir):     # chỉ đệm file trong data/ (dau_vao/excel/): file tạm của test, file ngoài → không ghi
        return None
    return data_dir / '_he_thong' / 'da_lam' / (hashlib.sha1(str(path).encode('utf-8'), usedforsecurity=False).hexdigest()[:16] + '.json')  # nosemgrep: python.lang.security.insecure-hash-algorithms.insecure-hash-algorithm-sha1 -- khóa/dấu định danh tương thích dữ liệu cũ (Drive/appProperties), không dùng cho bảo mật


def read_file(path, sheet=DEFAULT_SHEET, log=None):
    """Đọc file đã làm (xlsx/xlsm; .xls/.ods qua LibreOffice như Bước 1 — excel_io.load_values) → DaLam, nhớ trong tiến trình và trong file
    đệm data/_he_thong/da_lam/ theo (đường dẫn, mtime, cỡ, sheet) — file đổi thì đọc lại. DaLamLoi khi mất file / không có sheet / thiếu cột."""
    path = Path(path)
    try:
        st = path.stat()
    except OSError:
        raise DoneListError(f'Không thấy file đã làm {path}') from None
    path = path.resolve()                 # khóa đệm theo đường dẫn tuyệt đối: dòng lệnh (tương đối) và giao diện (tuyệt đối) dùng chung
    k = (str(path), st.st_mtime_ns, st.st_size, _normalize_name(sheet))
    if k in _CACHE:
        return _CACHE[k]
    cache_path = _cache_file(path)
    result = None
    if cache_path is not None and cache_path.exists():
        try:
            d = json.loads(cache_path.read_text(encoding='utf-8'))
            if tuple(d.get('khoa') or ()) == k:
                result = DoneList(path, d['sheet'])
                result.code, result.sheet_parcel, result.row_count, result.row_count_has_key = d['ma'], d['to_thua'], d['so_dong'], d['so_dong_co_khoa']
        except (OSError, ValueError, KeyError, TypeError):
            result = None
    if result is None:
        try:
            wb = excel_io.load_values(path, log)
        except (SystemExit, RuntimeError) as e:
            raise DoneListError(f'Không đọc được file đã làm {path.name}: {e}') from None
        result = read_from_wb(wb, sheet, path.name, path)
        if cache_path is not None:
            try:
                cache_path.parent.mkdir(parents=True, exist_ok=True)
                temp_path = cache_path.with_name(f'{cache_path.name}.{os.getpid()}.tmp')
                temp_path.write_text(json.dumps({'khoa': list(k), 'file': str(path), 'sheet': result.sheet, 'ma': result.code, 'to_thua': result.sheet_parcel,
                                           'so_dong': result.row_count, 'so_dong_co_khoa': result.row_count_has_key}, ensure_ascii=False), encoding='utf-8')
                os.replace(temp_path, cache_path)
            except OSError:
                pass
    _CACHE.clear()
    _CACHE[k] = result
    return result


# ----------------------------------------------------------------------------
# Khai báo trong dia_ban.json
# ----------------------------------------------------------------------------
def _locality_json(locality_path):
    f = Path(locality_path) if locality_path is not None else getattr(config, 'LOCALITY_PATH', None)
    if not f:
        return None, {}
    try:
        d = json.loads(Path(f).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        d = {}
    return Path(f), d if isinstance(d, dict) else {}


def read_declare_report(locality_path=None):
    """{'file': str, 'sheet': str} đã khai trong dia_ban.json, hoặc None."""
    _, d = _locality_json(locality_path)
    declared = d.get(LOCALITY_KEY)
    if not isinstance(declared, dict) or not str(declared.get('file') or '').strip():
        return None
    return {'file': str(declared['file']).strip(), 'sheet': str(declared.get('sheet') or DEFAULT_SHEET).strip() or DEFAULT_SHEET}


def paths(declared, input_excel=None):
    """Đường dẫn file đã làm: tên file → trong dau_vao/excel/ của địa bàn; đường dẫn tuyệt đối giữ nguyên."""
    p = Path(declared['file'])
    if p.is_absolute():
        return p
    root = Path(input_excel) if input_excel is not None else getattr(config, 'INPUT_EXCEL', None)
    return (root / p) if root else p


def save_declare_report(file, sheet=DEFAULT_SHEET, locality_path=None):
    """Ghi "da_lam" vào dia_ban.json (giữ khóa khác; json_lock + ghi tạm + os.replace như config.save_commune_code). file None / '' → bỏ khai
    báo. file là tên file trong dau_vao/excel/ (chỉ tên) hoặc đường dẫn tuyệt đối. dia_ban.json hỏng → config.JsonHong, không ghi (đọc
    thành rỗng rồi ghi lại sẽ mất "ma_xa"). Trả khai báo đã ghi (None khi bỏ)."""
    f = Path(locality_path if locality_path is not None else getattr(config, 'LOCALITY_PATH', None) or config.require_locality()['LOCALITY_PATH'])
    name = str(file or '').strip()
    with config.json_lock(f):
        d = config.read_json_for_edit(f)
        if name:
            d[LOCALITY_KEY] = {'file': name, 'sheet': _normalize_name(sheet) or DEFAULT_SHEET}
        else:
            d.pop(LOCALITY_KEY, None)
        config.write_json(f, d)
    return d.get(LOCALITY_KEY)


def read(locality_path=None, input_excel=None, log=None):
    """DaLam của địa bàn đang chọn: chưa khai → None; khai mà không đọc được → DaLamLoi."""
    declared = read_declare_report(locality_path)
    if not declared:
        return None
    return read_file(paths(declared, input_excel), declared['sheet'], log)


def hay_none(locality_path=None, input_excel=None):
    """(DaLam | None, câu cảnh báo | '') — cho chỗ chỉ cần cảnh báo rồi chạy tiếp (Bước 4/5, giao diện)."""
    try:
        return read(locality_path, input_excel), ''
    except DoneListError as e:
        return None, f'Danh sách đã làm (dia_ban.json "{LOCALITY_KEY}") không đọc được: {e} — chạy tiếp, KHÔNG bỏ qua hồ sơ đã làm'


def split_by_code(result, codes):
    """{mã: [dòng]} những mã (danh sách, giữ thứ tự) có trong dl."""
    return {code: result.row_of_code(code) for code in codes if result is not None and result.has_code(code)}


def sentence_row(rows, limit=3):
    """'(dòng 5, 6, 7 …)' cho log."""
    numbers = [str(d['dong']) for d in rows]
    return 'dòng ' + ', '.join(numbers[:limit]) + (' …' if len(numbers) > limit else '')
