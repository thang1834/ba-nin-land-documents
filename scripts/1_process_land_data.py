"""
Bước 1: Chuẩn hóa, gộp, lọc và phân loại dữ liệu đất đai.

Luồng:
  Excel gốc → chuẩn hóa khóa tờ_thửa, gộp file ưu tiên (--moi) với file cũ (--cu), báo khác biệt
  → lọc thu hồi → tách UBND (theo từ khóa trong "Thông tin chủ", hoặc theo sheet UBND khi --phan-loai-san) → lọc thửa phường đã xử lý (--da-xu-ly)
  → phân loại đất ở / nông nghiệp / khác và có / thiếu thông tin chủ → xuất Excel + log.

Cách chạy (đường dẫn file nguồn luôn truyền qua tham số, không có mặc định — mỗi tổ một bộ file):
  python scripts/1_process_land_data.py --moi "data/<địa bàn>/dau_vao/excel/<file TDP mới>.xlsx" --cu "data/<địa bàn>/dau_vao/excel/<file TDP cũ>.xlsx" \
      --da-xu-ly "data/<địa bàn>/dau_vao/excel/<file tổng hợp đã xử lý>.xlsx" --dot <mã phiên> --tdp "<tên tổ dân phố>"
  --tdp: tổ dân phố của phiên (ghi cột TDP và phan_loai.json; mỗi TDP một phiên). Bỏ thì suy từ tên file --moi
      ("TDP Bích Động_1.xlsx" → Bích Động; chỉ bỏ hậu tố bản sao _N/(N)/năm, "TDP Hùng Lãm 1" giữ số 1); không suy được thì dừng.
  --phan-loai-san: file --moi đã được chia sẵn thành các sheet Ở, Ở-CCC, NN, NN-CCC, UBND, Khác (CCC = chưa có chủ): đọc hết các
      sheet này, lấy loại đất và có/chưa có chủ theo tên sheet, KHÔNG áp quy tắc mã đất / từ khóa UBND / trống chủ; sheet tên khác bị
      bỏ qua (⚠); không dùng cùng --cu. Vẫn lọc trùng khóa, thu hồi, đã xử lý; sheet Khác xét có chủ theo cột chủ như thường.
  --cu và --da-xu-ly có thể bỏ (tổ chỉ có một file / chưa có danh sách đã xử lý); bước tương ứng được bỏ qua và ghi log.
  Excel đọc bằng openpyxl; file .xls/.ods hoặc .xlsx có công thức chưa lưu giá trị được LibreOffice chuyển/tính lại trước (excel_io.py).

Kết quả: data/<địa bàn>/dot/<mã phiên>/phan_loai/PHAN_LOAI_DAT.xlsx và data/<địa bàn>/dot/<mã phiên>/phan_loai/phan_loai.json
"""

import argparse
import json
import re
import sys
import unicodedata
from datetime import datetime
from pathlib import Path

import openpyxl
import pandas as pd
from openpyxl.comments import Comment
from openpyxl.formatting.rule import CellIsRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config  # noqa: E402
import excel_io  # noqa: E402

COL_TO = 'Số tờ bản đồ'
COL_THUA = 'Số thứ tự thửa đất'
COL_TO_3 = 'Số tờ bản đồ (3 cấp)'
COL_THUA_3 = 'Số thứ tự thửa đất (3 cấp)'
COL_CHU = 'Thông tin chủ'          # Tham khảo từ BĐĐC (bắt buộc có)
COL_TEN_CHU = 'Tên chủ'            # Tổ ghi khi điều tra (tùy chọn); ưu tiên khi xét có chủ / UBND
COL_DIA_CHI = 'Địa chỉ thửa đất chi tiết'
COL_DIEN_TICH = 'Diện tích'
COL_MA = 'Mã loại đất'
COL_THU_HOI = 'Đã thu hồi'
COL_NGUON = 'Nguồn'
COL_TDP = 'TDP'                 # tổ dân phố của đợt (--tdp, hoặc suy từ tên file --moi): phạm vi làm việc trên giao diện
REQUIRED_COLUMNS = ['Xã 2 cấp', 'Xã 3 cấp', COL_TO, COL_THUA, COL_CHU, COL_DIA_CHI, COL_DIEN_TICH, COL_MA]

# File đã phân loại sẵn (--phan-loai-san): tên sheet (qua chuan_ten_sheet) → (Loại đất, Có chủ); Có chủ None = xét theo cột chủ như thường
SHEET_PHAN_LOAI_SAN = {
    'Ở': ('Đất ở', True), 'Ở-CCC': ('Đất ở', False),
    'NN': ('Đất nông nghiệp', True), 'NN-CCC': ('Đất nông nghiệp', False),
    'UBND': ('Đất UBND', None), 'KHÁC': ('Đất khác', None),
}

# Cột đối chiếu trong file đã xử lý: hệ bản đồ địa chính (đã chốt với người dùng); tên sheet qua --da-xu-ly-sheet
DA_XU_LY_SHEET_DEFAULT = 'BIEU 01'
DA_XU_LY_COL_TO = 'Số hiệu tờ trên bản đồ địa chính'
DA_XU_LY_COL_THUA = 'Số thứ tự thửa trên bản đồ địa chính'
DA_XU_LY_COL_DIA_CHI = 'Địa chỉ thửa đất'

DAT_O_CODES = {'OTC', 'ONT', 'ODT'}
NONG_NGHIEP_CODES = {
    'NNP', 'CHN', 'LUA', 'LUC', 'LUK', 'HNK', 'CLN', 'LNP', 'RDD', 'RPH', 'RSX', 'RSN',
    'NTS', 'CNT', 'LMU', 'NKH', 'BHK',
}

with open(config.LAND_CODES_JSON, 'r', encoding='utf-8') as f:
    land_codes = json.load(f)


# ----------------------------------------------------------------------------
# Chuẩn hóa
# ----------------------------------------------------------------------------
def norm_number_text(value):
    """'47', 47, 47.0, '047', ' 47 ' → '47'. Giá trị không phải số giữ nguyên (strip)."""
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return ''
    text = str(value).strip()
    if text.endswith('.0') and text[:-2].lstrip('-').isdigit():
        text = text[:-2]
    if text.isdigit():
        text = text.lstrip('0') or '0'
    return text


def make_key(to, thua):
    """Khóa tờ_thửa đã chuẩn hóa; trả '' nếu thiếu một trong hai."""
    a, b = norm_number_text(to), norm_number_text(thua)
    if not a or not b:
        return ''
    return f'{a}_{b}'


def get_plot_key(row):
    """Ghép số tờ và số thửa 2 cấp; để trống nếu thiếu một trong hai."""
    return make_key(row.get(COL_TO), row.get(COL_THUA))


def is_thu_hoi(value):
    """Thu hồi khi giá trị là số 1 hoặc chuỗi '1' (kể cả có khoảng trắng)."""
    return norm_number_text(value) == '1'


def primary_land_code(ma_loai_dat):
    """'ODT+CLN', 'ODT(100)+CLN(227.3)' → 'ODT'. Giá trị gốc được giữ ở cột Mã loại đất."""
    if ma_loai_dat is None or (isinstance(ma_loai_dat, float) and pd.isna(ma_loai_dat)):
        return ''
    text = str(ma_loai_dat).strip().upper()
    first = re.split(r'[+,;/ ]', text, maxsplit=1)[0]
    return re.sub(r'\(.*', '', first).strip()


def get_land_category(ma_loai_dat):
    """Đất ở / Đất nông nghiệp / Đất khác theo mã chính. Không suy ra UBND từ mã."""
    code = primary_land_code(ma_loai_dat)
    if code in DAT_O_CODES:
        return 'Đất ở'
    if code in NONG_NGHIEP_CODES:
        return 'Đất nông nghiệp'
    return 'Đất khác'


def has_owner_info(value):
    """Có thông tin chủ khi ô không trống."""
    return value is not None and not (isinstance(value, float) and pd.isna(value)) and str(value).strip() != ''


def is_ubnd(value):
    return has_owner_info(value) and config.TU_KHOA_UBND in str(value).upper()


def owner_value(row):
    """Giá trị chủ dùng để xét có chủ / UBND: 'Tên chủ' (tổ ghi) trước, trống thì 'Thông tin chủ' (BĐĐC).
    Chốt với người dùng 22/10/2026."""
    ten = row.get(COL_TEN_CHU)
    return ten if has_owner_info(ten) else row.get(COL_CHU)


def collect_land_names(node):
    """Lấy tên mã từ mục A (loại đất), không lấy mã đối tượng sử dụng."""
    names = {}
    if isinstance(node, dict):
        if 'code' in node and 'name' in node:
            names[node['code']] = node['name']
        for value in node.values():
            names.update(collect_land_names(value))
    return names


land_names = collect_land_names(land_codes['landClassificationCodes']['A']['categories'])
# Mã cũ trong dữ liệu và mã ghi chú trong danh mục JSON.
land_names['BHK'] = 'Đất bằng trồng cây hàng năm khác'
land_names['RSN'] = 'Đất rừng sản xuất là rừng tự nhiên'


def get_land_name(code):
    if pd.isna(code) or not str(code).strip():
        return ''
    return land_names.get(primary_land_code(code), 'Chưa có trong danh mục')


# ----------------------------------------------------------------------------
# Đọc file nguồn (header hai dòng)
# ----------------------------------------------------------------------------
def pham_vi_du_lieu(ws):
    """(dòng cuối, cột cuối) có giá trị thật trên sheet. ws.max_row / max_column tính cả ô chỉ có định dạng (sheet kẻ khung tới đáy
    có thể là cả triệu dòng) và ws.cell(r, c) tạo ô mới cho ô chưa có, nên vòng lặp tới max_row trên sheet như vậy vừa chậm vừa tốn RAM
    (Bước 1 "đứng" ở Đọc file nguồn, 26/10/2026). Đọc thẳng bảng ô đã nạp, không tạo ô."""
    cells = getattr(ws, '_cells', None)
    if cells is None:                                   # openpyxl đổi cấu trúc trong → dùng kích thước khai báo như trước
        return ws.max_row, ws.max_column
    r_max = c_max = 0
    for (r, c), cell in cells.items():
        if cell.value not in (None, ''):
            if r > r_max:
                r_max = r
            if c > c_max:
                c_max = c
    return r_max, c_max


def chuan_hoa_ten_cot(s):
    """Tên cột để so khớp: NFC (file gõ kiểu tổ hợp vẫn khớp), khoảng trắng cứng và xuống dòng trong ô thành một dấu cách, bỏ
    khoảng trắng hai đầu. None → ''."""
    if s is None:
        return ''
    s = unicodedata.normalize('NFC', str(s)).replace(' ', ' ')
    return re.sub(r'\s+', ' ', s).strip()


SO_DONG_TIM_TEN_COT = 30      # tìm dòng tên cột trong chừng này dòng đầu (file có dòng tiêu đề "BIỂU…" phía trên header)


def tim_dong_ten_cot(ws, max_r=None, max_c=None):
    """Dòng chứa tên cột của sheet TDP: dòng (trong 30 dòng đầu) có nhiều tên cột bắt buộc nhất, ít nhất 3; không thấy → 2 (bố cục
    chuẩn: dòng 1 nhóm cột, dòng 2 tên cột). File Cẩm Lý 26/10/2026: tên cột đúng nhưng không ở dòng 2 nên Bước 0 báo thiếu mọi cột."""
    if max_r is None or max_c is None:
        max_r, max_c = pham_vi_du_lieu(ws)
    can = {chuan_hoa_ten_cot(c) for c in REQUIRED_COLUMNS}
    tot, diem_tot = 2, 0
    for r in range(1, min(max_r, SO_DONG_TIM_TEN_COT) + 1):
        diem = sum(1 for c in range(1, max_c + 1) if chuan_hoa_ten_cot(ws.cell(r, c).value) in can)
        if diem > diem_tot:
            tot, diem_tot = r, diem
    return tot if diem_tot >= 3 else 2


def read_two_row_header_sheet(ws):
    """
    Đọc sheet có header hai dòng: tên cột lấy ở dòng tên cột (tim_dong_ten_cot, thường là dòng 2), nếu trống thì lấy dòng ngay
    trên (ô gộp dọc như 'Đã thu hồi', 'STT'). Cặp 'Số tờ/Số thứ tự' thứ hai được đặt tên '(3 cấp)'. Cột không có tên ở cả hai dòng
    được đặt là 'Cột <chữ>'. Tên cột đã chuẩn hóa (chuan_hoa_ten_cot). Dữ liệu từ dòng kế sau dòng tên cột; chỉ xét tới ô có giá trị
    thật (pham_vi_du_lieu).
    """
    headers = []
    seen = {}
    max_r, max_c = pham_vi_du_lieu(ws)
    r2 = tim_dong_ten_cot(ws, max_r, max_c)
    r1 = r2 - 1
    for c in range(1, max_c + 1):
        h2 = chuan_hoa_ten_cot(ws.cell(r2, c).value)
        h1 = chuan_hoa_ten_cot(ws.cell(r1, c).value) if r1 >= 1 else ''
        name = h2 or h1
        if not name:
            name = f'Cột {get_column_letter(c)}'
        if name in seen:
            seen[name] += 1
            name = f'{name} (3 cấp)' if name in (COL_TO, COL_THUA) else f'{name} ({seen[name]})'
        else:
            seen[name] = 1
        headers.append(name)
    rows = []
    for r in range(r2 + 1, max_r + 1):
        values = [ws.cell(r, c).value for c in range(1, max_c + 1)]
        if all(v is None or str(v).strip() == '' for v in values):
            continue
        rows.append(dict(zip(headers, values)))
    return pd.DataFrame(rows, columns=headers)


def read_raw_file(path, log):
    """Đọc sheet đầu tiên làm dữ liệu chính; ghép cờ thu hồi từ sheet con nếu sheet chính thiếu cột.
    Cột 'Nguồn' ghi tên file để truy vết."""
    entry = {'file': str(path)}
    wb = excel_io.load_values(path, entry)
    main_ws = wb.worksheets[0]
    df = read_two_row_header_sheet(main_ws)
    entry.update({'sheet_chinh': main_ws.title, 'so_dong': len(df), 'cot': list(df.columns)})

    missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    if missing:
        raise SystemExit(f'✗ {path.name} (sheet {main_ws.title}) thiếu cột bắt buộc: {missing}. Dừng, không xử lý tiếp.')
    return _hoan_thien(df, path, entry, log, main_ws.title, wb.worksheets[1:])


def _hoan_thien(df, path, entry, log, ten_sheet, sheet_con=()):
    """Phần chung sau khi đọc: bỏ cột phụ, bổ sung Tên chủ / Nguồn / khóa, cờ thu hồi (ở sheet đã đọc, không có thì ghép từ sheet_con
    theo khóa)."""
    source_name = path.name
    # Bỏ cột phụ của file nguồn: cột khóa không tên (A), ô "Tổng"/số đếm, "Loại đất pkhai", cột trống không tên
    junk = [c for c in df.columns
            if c.startswith('Cột ') or c.replace('.', '').isdigit() or c.lower().startswith('tổng')
            or 'pkhai' in c.lower()]
    df = df.drop(columns=junk)
    entry['cot_bo'] = junk
    if COL_TEN_CHU not in df.columns:
        df[COL_TEN_CHU] = None
        entry['ten_chu'] = f'không có cột "{COL_TEN_CHU}" — xét chủ theo "{COL_CHU}"'
        print(f'   - {path.name}: không có cột "{COL_TEN_CHU}", xét chủ theo "{COL_CHU}"')
    df[COL_NGUON] = source_name
    df['_key'] = [make_key(r[COL_TO], r[COL_THUA]) for _, r in df.iterrows()]

    if COL_THU_HOI in df.columns:
        entry['thu_hoi'] = {'nguon': f'cột "{COL_THU_HOI}" sheet {ten_sheet}'}
    else:
        # Sheet chính không có cột; tìm cờ ở các sheet con cùng file và ghép theo khóa.
        flags = {}
        for ws in sheet_con:
            sub = read_two_row_header_sheet(ws)
            if COL_THU_HOI not in sub.columns or COL_TO not in sub.columns:
                continue
            for _, r in sub.iterrows():
                if is_thu_hoi(r[COL_THU_HOI]):
                    flags[make_key(r[COL_TO], r[COL_THUA])] = ws.title
        if flags:
            df[COL_THU_HOI] = df['_key'].map(lambda k: 1 if k in flags else None)
            not_in_main = sorted(k for k in flags if k not in set(df['_key']))
            entry['thu_hoi'] = {
                'nguon': f'ghép từ sheet con {sorted(set(flags.values()))} theo khóa tờ_thửa',
                'so_co_ghep': int(len(flags)), 'khoa_khong_co_trong_sheet_chinh': not_in_main,
            }
            print(f'   ⚠ {path.name}: sheet chính không có cột "{COL_THU_HOI}", ghép {len(flags)} cờ từ sheet con')
        else:
            df[COL_THU_HOI] = None
            entry['thu_hoi'] = {'nguon': None, 'canh_bao': 'KHÔNG có cột thu hồi ở sheet nào — chưa lọc thu hồi cho file này'}
            print(f'   ⚠ {path.name}: KHÔNG tìm thấy cột "{COL_THU_HOI}" — chưa lọc thu hồi cho file này')
    log['doc_file'].append(entry)
    return df


def chuan_ten_sheet(ten):
    """Tên sheet để so với SHEET_PHAN_LOAI_SAN: NFC, chữ hoa, một khoảng trắng, bỏ khoảng trắng quanh dấu gạch ('ở - ccc' → 'Ở-CCC')."""
    s = re.sub(r'\s+', ' ', unicodedata.normalize('NFC', str(ten or '')).strip()).upper()
    return re.sub(r'\s*-\s*', '-', s)


def read_phan_loai_san(path, log):
    """File đã phân loại sẵn (--phan-loai-san): đọc mọi sheet có tên trong SHEET_PHAN_LOAI_SAN (cùng bộ đọc header hai dòng, mỗi sheet tự
    tìm dòng tên cột); cột '_sheet' giữ tên sheet đã chuẩn hóa để Bước 4 / 6 lấy loại. Sheet tên khác bỏ qua kèm ⚠; không sheet nào
    nhận ra thì dừng. Cờ thu hồi chỉ lấy ở chính các sheet đã đọc (không ghép từ sheet con)."""
    entry = {'file': str(path), 'phan_loai_san': True, 'sheet': {}, 'bo_qua': []}
    wb = excel_io.load_values(path, entry)
    frames = []
    for ws in wb.worksheets:
        ten = chuan_ten_sheet(ws.title)
        if ten not in SHEET_PHAN_LOAI_SAN:
            entry['bo_qua'].append(ws.title)
            continue
        df = read_two_row_header_sheet(ws)
        missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
        if missing:
            raise SystemExit(f'✗ {path.name} (sheet {ws.title}) thiếu cột bắt buộc: {missing}. Dừng, không xử lý tiếp.')
        df['_sheet'] = ten
        entry['sheet'][ws.title] = len(df)
        frames.append(df)
    if not frames:
        raise SystemExit(f'✗ {path.name}: không có sheet nào tên {"/".join(SHEET_PHAN_LOAI_SAN)} (có: {wb.sheetnames}) — '
                         'file đã phân loại sẵn phải chia theo các sheet này, hoặc bỏ --phan-loai-san')
    for t in entry['bo_qua']:
        print(f'   ⚠ {path.name}: bỏ qua sheet "{t}" (không phải Ở / Ở-CCC / NN / NN-CCC / UBND / Khác)')
    df = pd.concat(frames, ignore_index=True)
    entry.update({'so_dong': len(df), 'cot': [c for c in df.columns if c != '_sheet']})
    return _hoan_thien(df, path, entry, log, ', '.join(entry['sheet']))


def read_processed_keys(path, log, sheet=DA_XU_LY_SHEET_DEFAULT):
    """Khóa tờ_thửa của thửa đã xử lý (hệ bản đồ địa chính) kèm địa chỉ để báo cáo."""
    entry = {'file': str(path), 'sheet': sheet}
    wb = excel_io.load_values(path, entry)
    if sheet not in wb.sheetnames:
        raise SystemExit(f'✗ {path.name} không có sheet "{sheet}" (có: {wb.sheetnames}); chỉ định bằng --da-xu-ly-sheet')
    ws = wb[sheet]
    max_r, max_c = pham_vi_du_lieu(ws)
    header = {str(ws.cell(1, c).value).strip(): c for c in range(1, max_c + 1) if ws.cell(1, c).value}
    for name in (DA_XU_LY_COL_TO, DA_XU_LY_COL_THUA):
        if name not in header:
            raise SystemExit(f'✗ {path.name} thiếu cột "{name}" để đối chiếu')
    c_to, c_thua = header[DA_XU_LY_COL_TO], header[DA_XU_LY_COL_THUA]
    c_addr = header.get(DA_XU_LY_COL_DIA_CHI)
    keys = {}
    n_rows = 0
    for r in range(4, max_r + 1):   # dòng 1-2 header, dòng 3 số thứ tự cột; chỉ tới dòng có giá trị thật
        k = make_key(ws.cell(r, c_to).value, ws.cell(r, c_thua).value)
        if not k:
            continue
        n_rows += 1
        keys.setdefault(k, []).append({'dong': r, 'dia_chi': ws.cell(r, c_addr).value if c_addr else None})
    entry.update({'cot_khoa': [DA_XU_LY_COL_TO, DA_XU_LY_COL_THUA], 'so_dong_co_khoa': n_rows, 'so_khoa': len(keys)})
    log['da_xu_ly'] = entry
    return keys


# ----------------------------------------------------------------------------
# Xuất Excel (giữ định dạng đã thống nhất)
# ----------------------------------------------------------------------------
def export_land_sheet(df, writer, sheet_name):
    """Chuẩn bị cột hiển thị riêng, không thay đổi dữ liệu dùng để phân loại."""
    drop_cols = ['STT', 'Mã tờ-thửa', 'Tên loại đất', '_key', '_chu', '_sheet', COL_THU_HOI]
    if sheet_name in ['Đất ở - Có chủ', 'Đất ở - Chưa có chủ', 'NN - Có chủ', 'NN - Chưa có chủ']:
        drop_cols += ['Loại đất', 'Có chủ']
    elif sheet_name == 'Đất khác':
        drop_cols += ['Loại đất']
    output = df.drop(columns=drop_cols, errors='ignore').copy()
    output.insert(0, 'STT', range(1, len(output) + 1))
    output.insert(1, 'Mã tờ-thửa', [get_plot_key(row) for _, row in output.iterrows()])
    if COL_TDP in output.columns:
        output.insert(2, COL_TDP, output.pop(COL_TDP))
    if 'Có chủ' in output.columns:
        output['Có chủ'] = output['Có chủ'].map({True: 'Đã có', False: 'Chưa có'})
    if COL_MA in output.columns:
        position = output.columns.get_loc(COL_MA) + 1
        output.insert(position, 'Tên loại đất', output[COL_MA].apply(get_land_name))
    output.to_excel(writer, sheet_name=sheet_name, index=False)


def add_sheet_dropdowns(wb, data_sheets):
    """Thêm danh mục ẩn và dropdown sau khi đã tạo header hai cấp."""
    choices = {
        'Mã loại đất': sorted(land_names),
        'Tên loại đất': sorted(set(land_names.values())),
        'Loại đất': ['Đất ở', 'Đất nông nghiệp', 'Đất UBND', 'Đất khác', 'Chưa phân loại'],
        'Có chủ': ['Đã có', 'Chưa có'],
    }
    # Giữ cả các mã ngoài danh mục đang có trong dữ liệu nguồn.
    for ws in data_sheets:
        for cell in ws[2]:
            if cell.value in choices:
                values = choices[cell.value]
                for row in range(3, ws.max_row + 1):
                    value = ws.cell(row, cell.column).value
                    if value is not None and str(value).strip() and value not in values:
                        values.append(value)

    lookup = wb.create_sheet('_DANH_MUC')
    for column, (name, values) in enumerate(choices.items(), 1):
        lookup.cell(1, column, name)
        for row, value in enumerate(values, 2):
            lookup.cell(row, column, value)
    lookup.sheet_state = 'hidden'

    for ws in data_sheets:
        for cell in ws[2]:
            name = cell.value
            if name not in choices:
                continue
            source_col = get_column_letter(list(choices).index(name) + 1)
            source_end = len(choices[name]) + 1
            validation = DataValidation(
                type='list',
                formula1=f'INDIRECT("\'_DANH_MUC\'!${source_col}$2:${source_col}${source_end}")',
                allow_blank=True,
                showDropDown=False,
            )
            validation.showErrorMessage = True
            validation.errorStyle = 'stop'
            validation.errorTitle = 'Giá trị không hợp lệ'
            validation.error = 'Vui lòng chọn giá trị trong danh sách.'
            validation.showInputMessage = True
            validation.promptTitle = name
            validation.prompt = 'Chọn giá trị bằng mũi tên dropdown.'
            ws.add_data_validation(validation)
            letter = get_column_letter(cell.column)
            target = f'{letter}3:{letter}{max(3, ws.max_row)}'
            validation.add(target)
            if name in ['Mã loại đất', 'Tên loại đất']:
                cell.comment = Comment(
                    'Chọn mã và tên tương ứng trong danh mục. Hai dropdown độc lập, '
                    'không tự đồng bộ khi sửa. Các sheet phân loại chỉ được tạo lại khi chạy script.',
                    'Hướng dẫn',
                )
            if name == 'Có chủ':
                cell.comment = Comment('Đã có: xanh; Chưa có: đỏ. Chọn trạng thái trong dropdown.', 'Hướng dẫn')
                for value, background, foreground in [
                    ('Đã có', 'C6EFCE', '006100'),
                    ('Chưa có', 'FFC7CE', '9C0006'),
                ]:
                    ws.conditional_formatting.add(target, CellIsRule(
                        operator='equal', formula=[f'"{value}"'],
                        fill=PatternFill('solid', fgColor=background),
                        font=Font(color=foreground),
                    ))


def format_sheet_header(ws):
    """Format header 2 cấp cho sheet theo mẫu chuẩn"""

    col_names = [cell.value for cell in ws[1]]
    max_col = len(col_names)

    # Chèn 1 dòng trống phía trên làm header cấp 1
    ws.insert_rows(1)

    thin_border = Border(left=Side(style='thin'), right=Side(style='thin'),
                         top=Side(style='thin'), bottom=Side(style='thin'))
    header1_fill = PatternFill(start_color="FFF2CC", end_color="FFF2CC", fill_type="solid")  # Vàng nhạt
    header2_fill = PatternFill(start_color="D6E4F0", end_color="D6E4F0", fill_type="solid")  # Xanh nhạt
    header1_font = Font(bold=True, size=11)
    header2_font = Font(bold=True, size=10)
    center_align = Alignment(horizontal='center', vertical='center', wrap_text=True)

    col_map = {str(name): idx for idx, name in enumerate(col_names, 1) if name is not None}

    xa2_col = col_map.get('Xã 2 cấp')
    xa3_col = col_map.get('Xã 3 cấp')
    so_to_cols = sorted(idx for name, idx in col_map.items() if COL_TO in str(name))
    so_thua_cols = sorted(idx for name, idx in col_map.items() if COL_THUA in str(name))
    thong_tin_chu_col = col_map.get(COL_CHU)
    dia_chi_col = col_map.get(COL_DIA_CHI)

    # === DÒNG 1: Header cấp 1 (merge) ===
    if xa2_col and xa3_col:
        ws.merge_cells(start_row=1, start_column=xa2_col, end_row=1, end_column=xa3_col)
        ws.cell(row=1, column=xa2_col).value = 'Tên đơn vị hành chính cấp xã'
    if len(so_to_cols) >= 2 and len(so_thua_cols) >= 2:
        ws.merge_cells(start_row=1, start_column=so_to_cols[0], end_row=1, end_column=so_thua_cols[0])
        ws.cell(row=1, column=so_to_cols[0]).value = 'Thửa đất 2 cấp'
        ws.merge_cells(start_row=1, start_column=so_to_cols[1], end_row=1, end_column=so_thua_cols[1])
        ws.cell(row=1, column=so_to_cols[1]).value = 'Thửa đất 3 cấp'
    if thong_tin_chu_col:
        ws.merge_cells(start_row=1, start_column=thong_tin_chu_col, end_row=1, end_column=max_col)
        ws.cell(row=1, column=thong_tin_chu_col).value = 'Thông tin bổ sung tham khảo'

    for col in range(1, max_col + 1):
        cell1 = ws.cell(row=1, column=col)
        cell1.font = header1_font
        cell1.alignment = center_align
        cell1.fill = header1_fill
        cell1.border = thin_border
        cell2 = ws.cell(row=2, column=col)
        cell2.font = header2_font
        cell2.alignment = center_align
        cell2.fill = header2_fill
        cell2.border = thin_border

    # Căn dữ liệu: các cột mô tả căn trái, còn lại căn giữa.
    left_columns = {COL_CHU, COL_DIA_CHI, 'Tên loại đất', 'Loại đất', 'Lý do', 'Khác biệt'}
    left_align = Alignment(horizontal='left', vertical='center', wrap_text=True)
    address_align = Alignment(horizontal='left', vertical='center', wrap_text=False)
    for row in ws.iter_rows(min_row=3, max_row=ws.max_row, max_col=max_col):
        for cell in row:
            name = col_names[cell.column - 1]
            if name == COL_DIA_CHI:
                cell.alignment = address_align
            else:
                cell.alignment = left_align if name in left_columns else center_align

    ws.row_dimensions[1].height = 40
    ws.row_dimensions[2].height = 30

    col_widths = {
        'STT': 7, 'Mã tờ-thửa': 16, 'Tên loại đất': 36,
        'Xã 2 cấp': 12, 'Xã 3 cấp': 12,
        COL_TO: 12, COL_THUA: 14,
        COL_CHU: 25, COL_DIA_CHI: 30,
        COL_DIEN_TICH: 12, COL_MA: 12,
        'Loại đất': 15, 'Có chủ': 10, 'Lý do': 40, 'Khác biệt': 60, COL_NGUON: 22, COL_TDP: 16,
    }
    for name, idx in col_map.items():
        for key, width in col_widths.items():
            if key in str(name):
                ws.column_dimensions[get_column_letter(idx)].width = width
                break
        else:
            ws.column_dimensions[get_column_letter(idx)].width = 12

    if dia_chi_col:
        address_width = max(
            [30] + [len(str(ws.cell(row, dia_chi_col).value or '')) + 4
                    for row in range(3, ws.max_row + 1)]
        )
        ws.column_dimensions[get_column_letter(dia_chi_col)].width = min(255, address_width)
    for letter in ['C', 'D']:
        ws.column_dimensions[letter].width *= 1.5


# ----------------------------------------------------------------------------
# Xử lý chính
# ----------------------------------------------------------------------------
def main():
    parser = argparse.ArgumentParser(description='Bước 1: gộp, lọc, phân loại dữ liệu đất đai')
    parser.add_argument('--moi', required=True, help='File TDP ưu tiên khi trùng khóa (bắt buộc)')
    parser.add_argument('--cu', default=None, help='File TDP cũ để gộp (bỏ nếu tổ chỉ có một file)')
    parser.add_argument('--da-xu-ly', default=None, help='File tổng hợp thửa phường đã xử lý (bỏ nếu chưa có)')
    parser.add_argument('--da-xu-ly-sheet', default=DA_XU_LY_SHEET_DEFAULT, help='Tên sheet trong file đã xử lý')
    parser.add_argument('--dot', '--phien', '--run-id', dest='run_id', default=datetime.now().strftime('%Y%m%d_%H%M%S'),
                        help='Mã phiên (dùng chung Bước 1–5); kết quả vào data/<dia_ban>/dot/<mã phiên>/phan_loai/')
    parser.add_argument('--tdp', default=None,
                        help='Tổ dân phố của phiên (ghi vào cột TDP và phan_loai.json); bỏ thì suy từ tên file --moi ("TDP Bích Động_1.xlsx" → "Bích Động")')
    parser.add_argument('--phan-loai-san', action='store_true',
                        help='File --moi đã chia sẵn thành các sheet Ở, Ở-CCC, NN, NN-CCC, UBND, Khác: đọc hết các sheet này, lấy loại đất và '
                             'có/chưa có chủ theo tên sheet, không áp quy tắc mã đất / từ khóa UBND / trống chủ; không dùng cùng --cu')
    parser.add_argument('--out-dir', default=None, help='Thư mục kết quả (mặc định dot/<mã phiên>/phan_loai/)')
    parser.add_argument('--log-dir', default=None, help='Thư mục log (mặc định cùng thư mục kết quả)')
    config.them_tham_so_dia_ban(parser)
    args = parser.parse_args()
    if args.phan_loai_san and args.cu:
        raise SystemExit('✗ --phan-loai-san không dùng cùng --cu: file đã phân loại sẵn là bộ dữ liệu đầy đủ của tổ, không gộp với file cũ')
    if not (args.out_dir and args.log_dir):
        config.ap_dung_dia_ban(args)

    out_dir = Path(args.out_dir) if args.out_dir else config.thu_muc_dot(args.run_id)['PHAN_LOAI']
    log_dir = Path(args.log_dir) if args.log_dir else out_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    log_dir.mkdir(parents=True, exist_ok=True)
    tdp = (args.tdp or '').strip() or config.tdp_tu_ten_file(args.moi)
    if not tdp:
        raise SystemExit(f'✗ Không suy được tên tổ dân phố từ tên file "{Path(args.moi).name}"; thêm --tdp "<tên TDP>"')
    log = {'run_id': args.run_id, 'tdp': tdp, 'thoi_gian': datetime.now().isoformat(timespec='seconds'),
           'phan_loai_san': bool(args.phan_loai_san), 'doc_file': [], 'buoc': {}}
    print(f'   Tổ dân phố: {tdp}' + ('' if args.tdp else ' (suy từ tên file --moi)'))

    print('=' * 80)
    print('BƯỚC 1: XỬ LÝ DỮ LIỆU ĐẤT ĐAI - BÁ NIN LAND DOCUMENTS')
    print('=' * 80)

    # 1. Đọc — excel_io in một dòng trước mỗi pha chậm (kiểm công thức, chuyển bằng LibreOffice); lỗi LibreOffice → ✗ và thoát 1
    print('\n[BƯỚC 1] Đọc file nguồn...')
    path_moi = Path(args.moi)
    try:
        if args.phan_loai_san:
            df_moi = read_phan_loai_san(path_moi, log)
            theo_sheet = ', '.join(f'{t} {n}' for t, n in log['doc_file'][-1]['sheet'].items())
            print(f'   ✓ {path_moi.name}: {len(df_moi)} dòng từ sheet đã phân loại sẵn ({theo_sheet})')
        else:
            df_moi = read_raw_file(path_moi, log)
            print(f'   ✓ {path_moi.name}: {len(df_moi)} dòng (ưu tiên khi trùng khóa)')
        df_moi[COL_TDP] = tdp
        if args.cu:
            path_cu = Path(args.cu)
            df_cu = read_raw_file(path_cu, log)
            df_cu[COL_TDP] = tdp
            print(f'   ✓ {path_cu.name}: {len(df_cu)} dòng')
        else:
            path_cu = None
            df_cu = df_moi.iloc[0:0].copy()
            log['doc_file'].append({'file': None, 'canh_bao': 'Không truyền --cu: chỉ dùng một file, không gộp'})
            print('   - Không có --cu: chỉ dùng một file nguồn')
        if args.da_xu_ly:
            processed_keys = read_processed_keys(Path(args.da_xu_ly), log, args.da_xu_ly_sheet)
            print(f'   ✓ {Path(args.da_xu_ly).name} [{args.da_xu_ly_sheet}]: {len(processed_keys)} khóa đã xử lý (hệ bản đồ địa chính)')
    except RuntimeError as e:                      # LibreOffice thiếu / không chuyển được / không trả lời
        raise SystemExit(f'✗ {e}')
    if not args.da_xu_ly:
        processed_keys = {}
        log['da_xu_ly'] = {'file': None, 'canh_bao': 'Không truyền --da-xu-ly: KHÔNG lọc thửa đã xử lý'}
        print('   ⚠ Không có --da-xu-ly: KHÔNG lọc thửa đã xử lý')

    review_rows = []   # Danh sách cần rà soát: (dòng dữ liệu, lý do)

    # 2. Gộp, loại trùng, báo khác biệt
    print(f'\n[BƯỚC 2] Gộp và loại trùng theo khóa tờ_thửa (ưu tiên {path_moi.name})...')
    compare_cols = [COL_TEN_CHU, COL_CHU, COL_DIEN_TICH, COL_MA, COL_THU_HOI]
    diff_rows = []

    def dedup_within(df, name):
        """Trùng khóa trong cùng file: giữ dòng đầu, báo khác biệt."""
        keep, dropped = [], 0
        seen = {}
        for idx, row in df.iterrows():
            k = row['_key']
            if not k:
                keep.append(idx)
                continue
            if k in seen:
                dropped += 1
                first = df.loc[seen[k]]
                diffs = [f'{c}: {first.get(c)!r} ≠ {row.get(c)!r}' for c in compare_cols
                         if c in df.columns and str(first.get(c) or '').strip() != str(row.get(c) or '').strip()]
                diff_rows.append({'Mã tờ-thửa': k, 'Giữ (nguồn)': name, 'Loại (nguồn)': name,
                                  'Khác biệt': '; '.join(diffs) if diffs else 'Trùng hoàn toàn'})
                continue
            seen[k] = idx
            keep.append(idx)
        return df.loc[keep], dropped

    df_moi, d1 = dedup_within(df_moi, path_moi.name)
    df_cu, d2 = dedup_within(df_cu, path_cu.name if path_cu else '')
    moi_keys = {k: i for i, k in zip(df_moi.index, df_moi['_key']) if k}
    cross_dropped = []
    for idx, row in df_cu.iterrows():
        k = row['_key']
        if k and k in moi_keys:
            first = df_moi.loc[moi_keys[k]]
            diffs = [f'{c}: {first.get(c)!r} ≠ {row.get(c)!r}' for c in compare_cols
                     if str(first.get(c) or '').strip() != str(row.get(c) or '').strip()]
            diff_rows.append({'Mã tờ-thửa': k, 'Giữ (nguồn)': path_moi.name,
                              'Loại (nguồn)': path_cu.name,
                              'Khác biệt': '; '.join(diffs) if diffs else 'Trùng hoàn toàn'})
            cross_dropped.append(idx)
    df_cu = df_cu.drop(index=cross_dropped)
    df = pd.concat([df_moi, df_cu], ignore_index=True)
    n_missing_key = int((df['_key'] == '').sum())
    for _, row in df[df['_key'] == ''].iterrows():
        review_rows.append((row, 'Thiếu số tờ hoặc số thửa (không gom/xóa như trùng)'))
    log['buoc']['gop'] = {'trung_trong_file_moi': d1, 'trung_trong_file_cu': d2,
                          'trung_giua_hai_file': len(cross_dropped), 'khac_biet': diff_rows,
                          'thieu_khoa': n_missing_key, 'sau_gop': len(df)}
    print(f'   - Trùng trong file: {d1 + d2}; trùng giữa hai file: {len(cross_dropped)} '
          f'(có khác biệt: {sum(1 for d in diff_rows if d["Khác biệt"] != "Trùng hoàn toàn")})')
    print(f'   - Thiếu khóa (giữ để rà soát): {n_missing_key}; sau gộp: {len(df)} dòng')

    # 3. Lọc thu hồi
    print('\n[BƯỚC 3] Lọc đất thu hồi...')
    mask_th = df[COL_THU_HOI].apply(is_thu_hoi)
    odd = df[~mask_th & df[COL_THU_HOI].apply(has_owner_info)]
    for _, row in odd.iterrows():
        review_rows.append((row, f'Giá trị lạ ở cột "{COL_THU_HOI}": {row[COL_THU_HOI]!r} (không coi là thu hồi)'))
    df = df[~mask_th]
    log['buoc']['thu_hoi'] = {'loai': int(mask_th.sum()), 'gia_tri_la': len(odd), 'con_lai': len(df)}
    print(f'   ✓ Loại {int(mask_th.sum())} dòng thu hồi (giá trị lạ: {len(odd)}); còn {len(df)}')

    # 4. Tách UBND (trước khi lọc đã xử lý; sheet UBND có thể chứa thửa phường đã làm)
    df['_chu'] = df.apply(owner_value, axis=1)
    if args.phan_loai_san:
        print('\n[BƯỚC 4] Tách đất UBND theo sheet UBND của file (phân loại sẵn)...')
        mask_ubnd = df['_sheet'] == 'UBND'
    else:
        print('\n[BƯỚC 4] Tách đất UBND theo từ khóa trong "Thông tin chủ"...')
        mask_ubnd = df['_chu'].apply(is_ubnd)
    df_ubnd = df[mask_ubnd].copy()
    df = df[~mask_ubnd]
    log['buoc']['ubnd'] = {'tach': len(df_ubnd), 'con_lai': len(df), 'theo': 'sheet UBND' if args.phan_loai_san else 'từ khóa'}
    print(f'   ✓ Tách {len(df_ubnd)} dòng UBND (sheet riêng); còn {len(df)}')

    # 5. Lọc đã xử lý
    print('\n[BƯỚC 5] Lọc thửa phường đã xử lý...')
    mask_done = df['_key'].apply(lambda k: bool(k) and k in processed_keys)
    done_rows = []
    for _, row in df[mask_done].iterrows():
        for hit in processed_keys[row['_key']]:
            done_rows.append({'Mã tờ-thửa': row['_key'], 'Nguồn TDP': row[COL_NGUON], COL_CHU: row[COL_CHU],
                              COL_DIEN_TICH: row[COL_DIEN_TICH], COL_MA: row[COL_MA],
                              'Dòng trong file đã xử lý': hit['dong'], 'Địa chỉ thửa (đã xử lý)': hit['dia_chi']})
    df = df[~mask_done]
    log['buoc']['da_xu_ly'] = {'loai': int(mask_done.sum()), 'con_lai': len(df)}
    print(f'   ✓ Loại {int(mask_done.sum())} dòng đã xử lý; còn {len(df)}')

    # 6. Phân loại
    df = df.copy()
    if args.phan_loai_san:
        print('\n[BƯỚC 6] Phân loại theo tên sheet của file (phân loại sẵn)...')
        df['Loại đất'] = df['_sheet'].map(lambda s: SHEET_PHAN_LOAI_SAN[s][0])
        df['Có chủ'] = [SHEET_PHAN_LOAI_SAN[s][1] if SHEET_PHAN_LOAI_SAN[s][1] is not None else has_owner_info(c)
                        for s, c in zip(df['_sheet'], df['_chu'])]
    else:
        print('\n[BƯỚC 6] Phân loại đất và có/thiếu thông tin chủ...')
        df['Loại đất'] = df[COL_MA].apply(get_land_category)
        df['Có chủ'] = df['_chu'].apply(has_owner_info)
    for _, row in df.iterrows():
        code_raw = str(row[COL_MA] or '').strip()
        code = primary_land_code(code_raw)
        if code_raw and code != code_raw.upper():
            review_rows.append((row, f'Mã loại đất ghép "{code_raw}": ' + ('loại lấy theo sheet của file, chỉ ghi nhận' if args.phan_loai_san
                                                                          else f'phân loại theo mã đầu "{code}", cần xác nhận')))
        elif code and code not in land_names:
            review_rows.append((row, f'Mã loại đất "{code_raw}" không có trong danh mục'))
        elif not code:
            review_rows.append((row, 'Trống mã loại đất'))
    stats = {}
    for loai in sorted(df['Loại đất'].unique()):
        subset = df[df['Loại đất'] == loai]
        stats[loai] = {'tong': len(subset), 'co_chu': int(subset['Có chủ'].sum()),
                       'chua_co_chu': int((~subset['Có chủ']).sum())}
        print(f'   - {loai}: {len(subset)} (có chủ {stats[loai]["co_chu"]}, thiếu chủ {stats[loai]["chua_co_chu"]})')
    log['buoc']['phan_loai'] = stats

    # 7. Xuất
    print('\n[BƯỚC 7] Xuất Excel...')
    output_file = out_dir / 'PHAN_LOAI_DAT.xlsx'
    sheets = [
        ('TỔNG HỢP', df),
        ('Đất ở - Có chủ', df[(df['Loại đất'] == 'Đất ở') & df['Có chủ']]),
        ('Đất ở - Chưa có chủ', df[(df['Loại đất'] == 'Đất ở') & ~df['Có chủ']]),
        ('NN - Có chủ', df[(df['Loại đất'] == 'Đất nông nghiệp') & df['Có chủ']]),
        ('NN - Chưa có chủ', df[(df['Loại đất'] == 'Đất nông nghiệp') & ~df['Có chủ']]),
        ('Đất UBND', df_ubnd),
        ('Đất khác', df[df['Loại đất'] == 'Đất khác']),
    ]
    with pd.ExcelWriter(output_file, engine='openpyxl') as writer:
        for name, part in sheets:
            export_land_sheet(part, writer, name)
            print(f'   ✓ Sheet "{name}": {len(part)} dòng')
        # Cần rà soát: giữ dữ liệu gốc + lý do
        if review_rows:
            rv = pd.DataFrame([dict(r, **{'Lý do': why}) for r, why in review_rows])
        else:
            rv = pd.DataFrame(columns=list(df.columns) + ['Lý do'])
        export_land_sheet(rv, writer, 'Cần rà soát')
        print(f'   ✓ Sheet "Cần rà soát": {len(rv)} dòng')
        pd.DataFrame(diff_rows, columns=['Mã tờ-thửa', 'Giữ (nguồn)', 'Loại (nguồn)', 'Khác biệt']) \
            .to_excel(writer, sheet_name='Khác biệt trùng khóa', index=False)
        pd.DataFrame(done_rows, columns=['Mã tờ-thửa', 'Nguồn TDP', COL_CHU, COL_DIEN_TICH, COL_MA,
                                         'Dòng trong file đã xử lý', 'Địa chỉ thửa (đã xử lý)']) \
            .to_excel(writer, sheet_name='Đã xử lý - loại', index=False)
        data_sheets = []
        for ws in writer.book.worksheets:
            format_sheet_header(ws)
            if ws.title in [s[0] for s in sheets] + ['Cần rà soát']:
                data_sheets.append(ws)
        add_sheet_dropdowns(writer.book, data_sheets)

    log['ket_qua'] = {'file': str(output_file), 'tong_hop': len(df), 'ubnd': len(df_ubnd), 'can_ra_soat': len(review_rows)}
    with open(log_dir / 'phan_loai.json', 'w', encoding='utf-8') as f:
        json.dump(log, f, ensure_ascii=False, indent=1, default=str)

    print('\n' + '=' * 80)
    print('✅ HOÀN THÀNH')
    print(f'📁 Kết quả: {output_file}')
    print(f'📄 Log:     {log_dir / "phan_loai.json"}')
    print(f'📊 TỔNG HỢP {len(df)} dòng (UBND riêng {len(df_ubnd)}; cần rà soát {len(review_rows)})')
    print('   Lưu ý: không cộng sheet TỔNG HỢP với các sheet con khi đếm thửa.')
    print('=' * 80)


if __name__ == '__main__':
    main()
