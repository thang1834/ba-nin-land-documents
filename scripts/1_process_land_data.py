"""
Bước 1: Chuẩn hóa, gộp, lọc và phân loại dữ liệu đất đai.

Luồng:
  Excel gốc → chuẩn hóa khóa tờ_thửa, gộp file ưu tiên (--moi) với file cũ (--cu), báo khác biệt
  → lọc thu hồi → tách UBND (từ khóa trong tên chủ: "Tên chủ" — tổ ghi — trước, trống thì "Thông tin chủ") → lọc thửa phường đã xử lý (--da-xu-ly)
  → phân loại đất ở / nông nghiệp / khác và có / thiếu thông tin chủ → xuất Excel + log.

Cách chạy (đường dẫn file nguồn luôn truyền qua tham số, không có mặc định — mỗi tổ một bộ file):
  python scripts/1_process_land_data.py --moi "data/<địa bàn>/dau_vao/excel/<file TDP mới>.xlsx" --cu "data/<địa bàn>/dau_vao/excel/<file TDP cũ>.xlsx" \
      --da-xu-ly "data/<địa bàn>/dau_vao/excel/<file tổng hợp đã xử lý>.xlsx" --dot <mã phiên> --tdp "<tên tổ dân phố>"
  --tdp: tổ dân phố của phiên (ghi cột TDP và phan_loai.json; mỗi TDP một phiên). Bỏ thì suy từ tên file --moi
      ("TDP Bích Động_1.xlsx" → Bích Động; chỉ bỏ hậu tố bản sao _N/(N)/năm, "TDP Hùng Lãm 1" giữ số 1); không suy được thì dừng.
  --cu và --da-xu-ly có thể bỏ (tổ chỉ có một file / chưa có danh sách đã xử lý); bước tương ứng được bỏ qua và ghi log.
  Excel đọc bằng openpyxl; file .xls/.ods hoặc .xlsx có công thức chưa lưu giá trị được LibreOffice chuyển/tính lại trước (excel_io.py).

Kết quả: data/<địa bàn>/dot/<mã phiên>/phan_loai/PHAN_LOAI_DAT.xlsx và data/<địa bàn>/dot/<mã phiên>/phan_loai/phan_loai.json

Tách theo thôn (12/11/2026) — không gộp / lọc / phân loại lại, chỉ đọc PHAN_LOAI_DAT.xlsx đã có của phiên (kể cả tên đã quy chủ):
  python -X utf8 scripts/1_process_land_data.py --tach-theo-thon --dot <mã phiên>
  Mỗi thôn có khai tờ bản đồ trong thon.json ("to_ban_do" — khai ở trang Quản trị địa bàn, cột Tờ bản đồ) một file
  data/<địa bàn>/dot/<mã phiên>/phan_loai/theo_thon/<thôn> phân loại đất.xlsx đủ các sheet như file gốc; thửa về thôn theo số tờ 2 cấp.
  Tờ chung nhiều thôn: thửa vào file của MỌI thôn có tờ đó, cột "Tờ chung với" ghi các thôn kia (tổng các thôn lớn hơn tổng cả địa bàn).
  Cột "Thôn cũ": thôn cũ của thôn ("old_village" trong thon.json) có số tờ 3 cấp của thửa. Tờ chưa gán thôn nào → "Chưa gán thôn phân loại đất.xlsx".
  Thôn cũ tách (13/11/2026): một thôn cũ khai cùng tên ở từ hai thôn mới trở lên (Hoàng Lạt cũ: một phần về Vũ Xá, một phần về Hoàng
  Lạt) → thửa ở tờ của thôn cũ ấy vào file của MỌI thôn mới có khai nó, cột "Tờ chung với" ghi các thôn mới kia (khai tờ ở một thôn là đủ).
  Chạy lại ghi đè file của từng thôn (chạy lại sau khi quy chủ thêm hoặc sửa tờ của thôn).

Tách theo thôn cũ (13/11/2026) — như trên nhưng mỗi THÔN CŨ một file:
  python -X utf8 scripts/1_process_land_data.py --tach-theo-thon-cu --dot <mã phiên>
  data/<địa bàn>/dot/<mã phiên>/phan_loai/theo_thon_cu/<thôn cũ> phân loại đất.xlsx. Thửa về thôn cũ khi tờ 2 cấp thuộc thôn mới chứa
  thôn cũ ấy VÀ tờ 3 cấp có trong danh sách tờ của thôn cũ ("old_village" trong thon.json — tờ theo số của xã cũ). Tờ chung nhiều thôn cũ:
  thửa vào file của MỌI thôn cũ có tờ đó, cột "Tờ chung với" ghi các thôn cũ kia; cột "Thôn mới" ghi thôn mới của thôn cũ. Thửa không
  về thôn cũ nào (tờ chưa gán thôn, hoặc tờ của thôn mới mà không thôn cũ nào khai) → "Chưa gán thôn cũ phân loại đất.xlsx".
  Thôn cũ tách (khai cùng tên ở nhiều thôn mới) vẫn một file; cột "Thôn mới" ghi đủ các thôn mới có khai nó.

Lọc theo chủ khi tách (13/11/2026) — thêm vào một trong hai lệnh tách: --loc-chu co_chu | can_quy_chu (mặc định tat_ca)
  co_chu: chỉ thửa đã có tên ở cột "Thông tin chủ" (hoặc "Tên chủ"); can_quy_chu: chỉ thửa cả hai cột còn trống. Mọi sheet đều lọc.
  File ghi riêng, không đè bản đủ: "<thôn> phân loại đất - đã có chủ.xlsx" / "<thôn> phân loại đất - cần quy chủ.xlsx" cùng thư mục.
"""

import argparse
import json
import os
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
import loi_rust  # noqa: E402

COL_TO = 'Số tờ bản đồ'
COL_PARCEL = 'Số thứ tự thửa đất'
COL_TO_3 = 'Số tờ bản đồ (3 cấp)'
COL_PARCEL_3 = 'Số thứ tự thửa đất (3 cấp)'
COL_OWNER = 'Thông tin chủ'          # Tham khảo từ BĐĐC (bắt buộc có)
COL_NAME_OWNER = 'Tên chủ'            # Tổ ghi khi điều tra (tùy chọn); ưu tiên khi xét có chủ / UBND
COL_ADDRESS = 'Địa chỉ thửa đất chi tiết'
COL_AREA = 'Diện tích'
COL_CODE = 'Mã loại đất'
COL_REVOKE = 'Đã thu hồi'
COL_SOURCE = 'Nguồn'
COL_TDP = 'TDP'                 # tổ dân phố của đợt (--tdp, hoặc suy từ tên file --moi): phạm vi làm việc trên giao diện
REQUIRED_COLUMNS = ['Xã 2 cấp', 'Xã 3 cấp', COL_TO, COL_PARCEL, COL_OWNER, COL_ADDRESS, COL_AREA, COL_CODE]

# Tách theo thôn (--tach-theo-thon, thư mục config.CLASSIFICATION_BY_VILLAGE): hai cột thêm ở cuối mỗi sheet, tên file của thửa ở tờ chưa gán thôn
COL_OLD_VILLAGE = 'Thôn cũ'
COL_SHEET_COMMON = 'Tờ chung với'
PENDING_ASSIGN_VILLAGE = 'Chưa gán thôn'
# Tách theo thôn cũ (--tach-theo-thon-cu, thư mục config.CLASSIFICATION_BY_OLD_VILLAGE): cột đầu trong hai cột thêm là thôn mới của thôn cũ
COL_NEW_VILLAGE = 'Thôn mới'
PENDING_ASSIGN_OLD_VILLAGE = 'Chưa gán thôn cũ'
# Lọc theo chủ khi tách (--loc-chu, người dùng 13/11/2026: "quy chủ rồi là có Thông tin chủ"): giá trị → nhãn (cũng là hậu tố tên file).
# Có chủ = cột Thông tin chủ hoặc Tên chủ có tên; ô coi như trống theo NO_OWNER — cùng tập với ui/core/tien_do.NO_OWNER_VALUES (trang Tiến
# độ đếm "còn cần quy chủ" theo đó). Không dùng cột "Có chủ": cột ấy giữ kết quả lúc phân loại, không đổi khi quy chủ sau này.
FILTER_OWNER = {'co_chu': 'đã có chủ', 'can_quy_chu': 'cần quy chủ'}
NO_OWNER = {'', '#n/a', 'vắng chủ', 'nan', 'none'}

# Cột đối chiếu trong file đã xử lý: hệ bản đồ địa chính (đã chốt với người dùng); tên sheet qua --da-xu-ly-sheet
DONE_PROCESS_SHEET_DEFAULT = 'BIEU 01'
DONE_PROCESS_COL_SHEET = 'Số hiệu tờ trên bản đồ địa chính'
DONE_PROCESS_COL_PARCEL = 'Số thứ tự thửa trên bản đồ địa chính'
DONE_PROCESS_COL_ADDRESS = 'Địa chỉ thửa đất'

RESIDENTIAL_LAND_CODES = {'OTC', 'ONT', 'ODT'}
AGRICULTURE_PROFESSION_CODES = {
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


def make_key(to, parcel):
    """Khóa tờ_thửa đã chuẩn hóa; trả '' nếu thiếu một trong hai."""
    a, b = norm_number_text(to), norm_number_text(parcel)
    if not a or not b:
        return ''
    return f'{a}_{b}'


def get_plot_key(row):
    """Ghép số tờ và số thửa 2 cấp; để trống nếu thiếu một trong hai."""
    return make_key(row.get(COL_TO), row.get(COL_PARCEL))


def is_revoke(value):
    """Thu hồi khi giá trị là số 1 hoặc chuỗi '1' (kể cả có khoảng trắng)."""
    return norm_number_text(value) == '1'


@loi_rust.choose('primary_land_code')
def primary_land_code(code_kind_set):
    """'ODT+CLN', 'ODT(100)+CLN(227.3)' → 'ODT'. Giá trị gốc được giữ ở cột Mã loại đất."""
    if code_kind_set is None or (isinstance(code_kind_set, float) and pd.isna(code_kind_set)):
        return ''
    text = str(code_kind_set).strip().upper()
    first = re.split(r'[+,;/ ]', text, maxsplit=1)[0]
    return re.sub(r'\(.*', '', first).strip()


@loi_rust.choose('get_land_category')
def get_land_category(code_kind_set):
    """Đất ở / Đất nông nghiệp / Đất khác theo mã chính. Không suy ra UBND từ mã."""
    code = primary_land_code(code_kind_set)
    if code in RESIDENTIAL_LAND_CODES:
        return 'Đất ở'
    if code in AGRICULTURE_PROFESSION_CODES:
        return 'Đất nông nghiệp'
    return 'Đất khác'


def has_owner_info(value):
    """Có thông tin chủ khi ô không trống."""
    return value is not None and not (isinstance(value, float) and pd.isna(value)) and str(value).strip() != ''


def is_ubnd(value):
    return has_owner_info(value) and config.UBND_KEYWORDS in str(value).upper()


def owner_value(row):
    """Giá trị chủ dùng để xét có chủ / UBND: 'Tên chủ' (tổ ghi) trước, trống thì 'Thông tin chủ' (BĐĐC).
    Chốt với người dùng 22/10/2026."""
    name = row.get(COL_NAME_OWNER)
    return name if has_owner_info(name) else row.get(COL_OWNER)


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
data_bounds = excel_io.data_bounds        # (dòng cuối, cột cuối) có giá trị thật — chuyển sang excel_io 07/11/2026
normalize_name_column = excel_io.normalize_name_column    # tên cột / sheet đã chuẩn hóa NFC, gộp khoảng trắng


ROW_COUNT_FIND_NAME_COLUMN = 30      # tìm dòng tên cột trong chừng này dòng đầu (file có dòng tiêu đề "BIỂU…" phía trên header)


def find_row_name_column(ws, max_r=None, max_c=None):
    """Dòng chứa tên cột của sheet TDP: dòng (trong 30 dòng đầu) có nhiều tên cột bắt buộc nhất, ít nhất 3; không thấy → 2 (bố cục
    chuẩn: dòng 1 nhóm cột, dòng 2 tên cột). File Cẩm Lý 26/10/2026: tên cột đúng nhưng không ở dòng 2 nên Bước 0 báo thiếu mọi cột."""
    if max_r is None or max_c is None:
        max_r, max_c = data_bounds(ws)
    need = {normalize_name_column(c) for c in REQUIRED_COLUMNS}
    good, point_good = 2, 0
    for r in range(1, min(max_r, ROW_COUNT_FIND_NAME_COLUMN) + 1):
        point = sum(1 for c in range(1, max_c + 1) if normalize_name_column(ws.cell(r, c).value) in need)
        if point > point_good:
            good, point_good = r, point
    return good if point_good >= 3 else 2


def read_two_row_header_sheet(ws):
    """
    Đọc sheet có header hai dòng: tên cột lấy ở dòng tên cột (find_row_name_column, thường là dòng 2), nếu trống thì lấy dòng ngay
    trên (ô gộp dọc như 'Đã thu hồi', 'STT'). Cặp 'Số tờ/Số thứ tự' thứ hai được đặt tên '(3 cấp)'. Cột không có tên ở cả hai dòng
    được đặt là 'Cột <chữ>'. Tên cột đã chuẩn hóa (normalize_name_column). Dữ liệu từ dòng kế sau dòng tên cột; chỉ xét tới ô có giá trị
    thật (data_bounds). Ô chuỗi về NFC và bỏ khoảng trắng hai đầu (config.nfc_cell): ô gõ dấu tổ hợp (11 ô ở file Cẩm Lý 28/10/2026)
    ra kết quả giống ô gõ dấu gộp, Bước 2 không còn báo xung đột giả.
    """
    headers = []
    seen = {}
    max_r, max_c = data_bounds(ws)
    r2 = find_row_name_column(ws, max_r, max_c)
    r1 = r2 - 1
    for c in range(1, max_c + 1):
        h2 = normalize_name_column(ws.cell(r2, c).value)
        h1 = normalize_name_column(ws.cell(r1, c).value) if r1 >= 1 else ''
        name = h2 or h1
        if not name:
            name = f'Cột {get_column_letter(c)}'
        if name in seen:
            seen[name] += 1
            name = f'{name} (3 cấp)' if name in (COL_TO, COL_PARCEL) else f'{name} ({seen[name]})'
        else:
            seen[name] = 1
        headers.append(name)
    rows = []
    for r in range(r2 + 1, max_r + 1):
        values = [config.nfc_cell(ws.cell(r, c).value) for c in range(1, max_c + 1)]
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
    source_name = path.name
    entry.update({'sheet_chinh': main_ws.title, 'so_dong': len(df), 'cot': list(df.columns)})

    missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    if missing:
        raise SystemExit(f'✗ {path.name} (sheet {main_ws.title}) thiếu cột bắt buộc: {missing}. Dừng, không xử lý tiếp.')

    # Bỏ cột phụ của file nguồn: cột khóa không tên (A), ô "Tổng"/số đếm, "Loại đất pkhai", cột trống không tên
    junk = [c for c in df.columns
            if c.startswith('Cột ') or c.replace('.', '').isdigit() or c.lower().startswith('tổng')
            or 'pkhai' in c.lower()]
    df = df.drop(columns=junk)
    entry['cot_bo'] = junk
    if COL_NAME_OWNER not in df.columns:
        df[COL_NAME_OWNER] = None
        entry['ten_chu'] = f'không có cột "{COL_NAME_OWNER}" — xét chủ theo "{COL_OWNER}"'
        print(f'   - {path.name}: không có cột "{COL_NAME_OWNER}", xét chủ theo "{COL_OWNER}"')
    df[COL_SOURCE] = source_name
    df['_key'] = [make_key(r[COL_TO], r[COL_PARCEL]) for _, r in df.iterrows()]

    if COL_REVOKE in df.columns:
        entry['thu_hoi'] = {'nguon': f'cột "{COL_REVOKE}" sheet {main_ws.title}'}
    else:
        # Sheet chính không có cột; tìm cờ ở các sheet con cùng file và ghép theo khóa.
        flags = {}
        for ws in wb.worksheets[1:]:
            sub = read_two_row_header_sheet(ws)
            if COL_REVOKE not in sub.columns or COL_TO not in sub.columns:
                continue
            for _, r in sub.iterrows():
                if is_revoke(r[COL_REVOKE]):
                    flags[make_key(r[COL_TO], r[COL_PARCEL])] = ws.title
        if flags:
            df[COL_REVOKE] = df['_key'].map(lambda k: 1 if k in flags else None)
            not_in_main = sorted(k for k in flags if k not in set(df['_key']))
            entry['thu_hoi'] = {
                'nguon': f'ghép từ sheet con {sorted(set(flags.values()))} theo khóa tờ_thửa',
                'so_co_ghep': int(len(flags)), 'khoa_khong_co_trong_sheet_chinh': not_in_main,
            }
            print(f'   ⚠ {path.name}: sheet chính không có cột "{COL_REVOKE}", ghép {len(flags)} cờ từ sheet con')
        else:
            df[COL_REVOKE] = None
            entry['thu_hoi'] = {'nguon': None, 'canh_bao': 'KHÔNG có cột thu hồi ở sheet nào — chưa lọc thu hồi cho file này'}
            print(f'   ⚠ {path.name}: KHÔNG tìm thấy cột "{COL_REVOKE}" — chưa lọc thu hồi cho file này')
    log['doc_file'].append(entry)
    return df


def read_processed_keys(path, log, sheet=DONE_PROCESS_SHEET_DEFAULT):
    """Khóa tờ_thửa của thửa đã xử lý (hệ bản đồ địa chính) kèm địa chỉ để báo cáo. Tên sheet (--da-xu-ly-sheet) và tiêu đề cột so sau
    khi chuẩn hóa như tên cột (NFC, gộp khoảng trắng). Đọc bằng da_lam.doc_file (07/11/2026): dòng tiêu đề tự tìm — mẫu BIEU 01 hiện
    hành tiêu đề ở dòng 2, dòng 4 là số thứ tự cột (trước đó chỉ đọc tiêu đề dòng 1 nên file theo mẫu mới bị báo thiếu cột)."""
    import da_lam
    sheet = normalize_name_column(sheet)
    entry = {'file': str(path), 'sheet': sheet}
    try:
        data = da_lam.read_file(path, sheet, entry)
    except da_lam.MissingSheet as e:
        raise SystemExit(f'✗ {e}; chỉ định bằng --da-xu-ly-sheet')
    except da_lam.DoneListError as e:
        raise SystemExit(f'✗ {e}')
    keys = {k: [{'dong': d['dong'], 'dia_chi': d['dia_chi']} for d in items] for k, items in data.sheet_parcel.items()}
    entry.update({'cot_khoa': [DONE_PROCESS_COL_SHEET, DONE_PROCESS_COL_PARCEL], 'so_dong_co_khoa': data.row_count_has_key, 'so_khoa': len(keys)})
    log['da_xu_ly'] = entry
    return keys


# ----------------------------------------------------------------------------
# Xuất Excel (giữ định dạng đã thống nhất)
# ----------------------------------------------------------------------------
def export_land_sheet(df, writer, sheet_name):
    """Chuẩn bị cột hiển thị riêng, không thay đổi dữ liệu dùng để phân loại."""
    drop_cols = ['STT', 'Mã tờ-thửa', 'Tên loại đất', '_key', '_chu', COL_REVOKE]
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
    if COL_CODE in output.columns:
        position = output.columns.get_loc(COL_CODE) + 1
        output.insert(position, 'Tên loại đất', output[COL_CODE].apply(get_land_name))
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
    sheet_number_cols = sorted(idx for name, idx in col_map.items() if COL_TO in str(name))
    parcel_number_cols = sorted(idx for name, idx in col_map.items() if COL_PARCEL in str(name))
    notice_info_owner_col = col_map.get(COL_OWNER)
    address_col = col_map.get(COL_ADDRESS)

    # === DÒNG 1: Header cấp 1 (merge) ===
    if xa2_col and xa3_col:
        ws.merge_cells(start_row=1, start_column=xa2_col, end_row=1, end_column=xa3_col)
        ws.cell(row=1, column=xa2_col).value = 'Tên đơn vị hành chính cấp xã'
    if len(sheet_number_cols) >= 2 and len(parcel_number_cols) >= 2:
        ws.merge_cells(start_row=1, start_column=sheet_number_cols[0], end_row=1, end_column=parcel_number_cols[0])
        ws.cell(row=1, column=sheet_number_cols[0]).value = 'Thửa đất 2 cấp'
        ws.merge_cells(start_row=1, start_column=sheet_number_cols[1], end_row=1, end_column=parcel_number_cols[1])
        ws.cell(row=1, column=sheet_number_cols[1]).value = 'Thửa đất 3 cấp'
    if notice_info_owner_col:
        ws.merge_cells(start_row=1, start_column=notice_info_owner_col, end_row=1, end_column=max_col)
        ws.cell(row=1, column=notice_info_owner_col).value = 'Thông tin bổ sung tham khảo'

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
    left_columns = {COL_OWNER, COL_ADDRESS, 'Tên loại đất', 'Loại đất', 'Lý do', 'Khác biệt'}
    left_align = Alignment(horizontal='left', vertical='center', wrap_text=True)
    address_align = Alignment(horizontal='left', vertical='center', wrap_text=False)
    for row in ws.iter_rows(min_row=3, max_row=ws.max_row, max_col=max_col):
        for cell in row:
            name = col_names[cell.column - 1]
            if name == COL_ADDRESS:
                cell.alignment = address_align
            else:
                cell.alignment = left_align if name in left_columns else center_align

    ws.row_dimensions[1].height = 40
    ws.row_dimensions[2].height = 30

    col_widths = {
        'STT': 7, 'Mã tờ-thửa': 16, 'Tên loại đất': 36,
        'Xã 2 cấp': 12, 'Xã 3 cấp': 12,
        COL_TO: 12, COL_PARCEL: 14,
        COL_OWNER: 25, COL_ADDRESS: 30,
        COL_AREA: 12, COL_CODE: 12,
        'Loại đất': 15, 'Có chủ': 10, 'Lý do': 40, 'Khác biệt': 60, COL_SOURCE: 22, COL_TDP: 16,
    }
    for name, idx in col_map.items():
        for key, width in col_widths.items():
            if key in str(name):
                ws.column_dimensions[get_column_letter(idx)].width = width
                break
        else:
            ws.column_dimensions[get_column_letter(idx)].width = 12

    if address_col:
        address_width = max(
            [30] + [len(str(ws.cell(row, address_col).value or '')) + 4
                    for row in range(3, ws.max_row + 1)]
        )
        ws.column_dimensions[get_column_letter(address_col)].width = min(255, address_width)
    for letter in ['C', 'D']:
        ws.column_dimensions[letter].width *= 1.5


# ----------------------------------------------------------------------------
# Tách danh sách phân loại theo thôn (--tach-theo-thon)
# ----------------------------------------------------------------------------
def filename_village(village, filter_owner=None):
    after_sheet = f' - {FILTER_OWNER[filter_owner]}' if filter_owner else ''
    return re.sub(r'[\\/:*?"<>|]', '_', f'{village} phân loại đất{after_sheet}.xlsx')     # tên thôn cũ là chữ gõ tự do trong thon.json


def has_name_owner(v):
    return config.nfc(str(v if v is not None else '')).strip().casefold() not in NO_OWNER


def split_by_village(source, out_dir, sheet_village, old_village, by_old=False, filter_owner=None):
    """PHAN_LOAI_DAT.xlsx `nguon` → mỗi thôn một file trong `out_dir` (người dùng chốt 12/11/2026: 9 thôn mới, mỗi thôn một file đủ
    sheet, thửa ở tờ chung vào mọi thôn có tờ đó). sheet_village = config.read_sheet_villages ({thôn: [tờ 2 cấp]}), old_village = config.read_old_villages
    ({thôn: {thôn cũ: [tờ 3 cấp]}}). Lấy mọi sheet đang hiện có cột "Số tờ bản đồ" ở dòng tên cột (dòng 2); sheet khác (Khác biệt trùng
    khóa, Đã xử lý - loại, _DANH_MUC) bỏ. Mỗi dòng thêm hai cột cuối: Thôn cũ, Tờ chung với; STT đánh lại theo từng sheet. Tờ không
    thuộc thôn nào (kể cả trống) → file PENDING_ASSIGN_VILLAGE. Thôn không có dòng nào thì không tạo file. Ghi file tạm rồi đổi tên.
    theo_cu (13/11/2026, --tach-theo-thon-cu): mỗi THÔN CŨ một file — thửa về thôn cũ khi tờ 2 cấp thuộc thôn mới chứa thôn cũ ấy và tờ
    3 cấp có trong tờ của thôn cũ (số tờ xã cũ trùng nhau giữa các xã cũ nên phải qua thôn mới); hai cột cuối: Thôn mới, Tờ chung với
    (các thôn cũ kia); thửa không về thôn cũ nào → file PENDING_ASSIGN_OLD_VILLAGE (cột Thôn mới vẫn ghi thôn mới có tờ đó).
    Thôn cũ tách (cùng tên, khai ở nhiều thôn mới — config.old_village_by_new_village; người dùng chốt 13/11/2026 "vào cả hai file"): thửa đã khớp
    thôn cũ ấy ở MỘT thôn mới thì vào file của mọi thôn mới có khai nó (kể cả thôn mới không có tờ 2 cấp đó, thôn mới khai thôn cũ ấy
    không kèm tờ), cột Thôn cũ ghi thôn cũ ấy, cột Tờ chung với ghi các thôn mới kia; theo_cu: cột Thôn mới ghi đủ các thôn mới ấy.
    loc_chu (13/11/2026, --loc-chu; khóa của FILTER_OWNER hoặc None = tất cả): 'co_chu' chỉ giữ dòng có tên ở Thông tin chủ / Tên chủ
    (has_name_owner), 'can_quy_chu' chỉ giữ dòng cả hai cột trống — lọc ở mọi sheet; tên file thêm hậu tố (filename_village), không đè bản đủ.
    → [(thôn, file, {sheet: số dòng}, {sheet: số dòng ở tờ chung})] theo thứ tự sheet_village (theo_cu: thứ tự old_village), file chưa gán cuối."""
    pending = PENDING_ASSIGN_OLD_VILLAGE if by_old else PENDING_ASSIGN_VILLAGE
    village_of = config.village_by_sheet(sheet_village)
    content_declare = config.old_village_by_new_village(sheet_village, old_village)
    wb = openpyxl.load_workbook(source, read_only=True, data_only=True)
    sheets, part, common = [], {}, {}           # [(tên sheet, tên cột)], {thôn: {tên sheet: [dòng]}}, {thôn: {tên sheet: số dòng ở tờ chung}}
    try:
        for ws in wb.worksheets:
            if ws.sheet_state != 'visible':
                continue
            rows = ws.iter_rows(min_row=2, values_only=True)
            column = list(next(rows, ()))
            while column and column[-1] is None:
                column.pop()
            if COL_TO not in column:
                continue
            sheets.append((ws.title, column))
            i_to, i_ordinal = column.index(COL_TO), column.index('STT') if 'STT' in column else None
            i_to3 = column.index(COL_TO_3) if COL_TO_3 in column else None
            i_owner = [column.index(c) for c in (COL_OWNER, COL_NAME_OWNER) if c in column]
            for r in rows:
                r = list(r[:len(column)]) + [None] * (len(column) - len(r))
                if all(v is None for v in r):
                    continue
                if filter_owner and any(has_name_owner(r[i]) for i in i_owner) != (filter_owner == 'co_chu'):
                    continue
                items = village_of.get(config.normalize_sheet(r[i_to])) or []
                to3 = config.normalize_sheet(r[i_to3]) if i_to3 is not None else ''
                # nhom: tên file → giá trị cột kèm — thôn mới → [thôn cũ]; theo_cu: thôn cũ → [thôn mới] (quy tắc ở config.village_of_parcel —
                # báo cáo ngày đếm Tổng phân khai theo thôn bằng chính hàm đó)
                group = config.village_of_parcel(items, to3, old_village, content_declare, by_old) or {pending: items}
                for th, attached in group.items():
                    items = part.setdefault(th, {}).setdefault(ws.title, [])
                    d = r + [', '.join(attached) or None, ', '.join(x for x in group if x != th) or None]
                    if i_ordinal is not None:
                        d[i_ordinal] = len(items) + 1
                    items.append(d)
                    if len(group) > 1:
                        common.setdefault(th, {})[ws.title] = common.get(th, {}).get(ws.title, 0) + 1
    finally:
        wb.close()
    out_dir.mkdir(parents=True, exist_ok=True)
    result = []
    order = dict.fromkeys([c for th in sheet_village for c in old_village.get(th, {})]) if by_old else sheet_village
    for th in [*order, pending]:
        if th not in part:
            continue
        new = openpyxl.Workbook()
        new.remove(new.active)
        for name, column in sheets:
            ws = new.create_sheet(name)
            ws.append(column + [COL_NEW_VILLAGE if by_old else COL_OLD_VILLAGE, COL_SHEET_COMMON])
            for d in part[th].get(name, ()):
                ws.append(d)
            format_sheet_header(ws)
            for c in (len(column) + 1, len(column) + 2):
                ws.column_dimensions[get_column_letter(c)].width = 24
        add_sheet_dropdowns(new, list(new.worksheets))
        for ws in new.worksheets:                   # như _write_classification: chữ nguồn '=…' là ô chữ
            excel_io.text_sheet(ws)
        target = out_dir / filename_village(th, filter_owner)
        temp = target.with_name(f'{target.stem}.{os.getpid()}.tmp')
        try:
            new.save(temp)
            os.replace(temp, target)
        finally:
            temp.unlink(missing_ok=True)
        result.append((th, target, {name: len(part[th].get(name, ())) for name, _ in sheets}, common.get(th, {})))
    return result


def run_split_by_village(source, by_old=False, filter_owner=None):
    """--tach-theo-thon / --tach-theo-thon-cu (theo_cu): kiểm đầu vào (file Bước 1 của phiên, tờ bản đồ của thôn — và thôn cũ — trong
    thon.json), tách, in kết quả từng thôn. loc_chu: khóa của FILTER_OWNER (--loc-chu) hoặc None = mọi thửa."""
    name = 'THÔN CŨ' if by_old else 'THÔN'
    print('=' * 80)
    print(f'BƯỚC 1: TÁCH DANH SÁCH PHÂN LOẠI THEO {name}')
    print('=' * 80)
    if not source.exists():
        raise SystemExit(f'✗ Phiên chưa có kết quả Bước 1 ({source.name}) — chạy Bước 1 trước, hoặc chọn phiên đã có')
    sheet_village = config.read_sheet_villages()
    if not sheet_village:
        raise SystemExit(f'✗ Chưa thôn nào khai tờ bản đồ — {config.declared_locality_sentence("to")}')
    old_village = config.read_old_villages()
    if by_old and not old_village:
        raise SystemExit(f'✗ Chưa thôn nào khai thôn cũ — {config.declared_locality_sentence("thon_cu")}')
    missing = [t for t in config.read_villages() if t not in sheet_village]
    if missing:
        print(f'   ⚠ Thôn chưa khai tờ bản đồ (không có file): {", ".join(missing)}')
    out_dir = source.parent / (config.CLASSIFICATION_BY_OLD_VILLAGE if by_old else config.CLASSIFICATION_BY_VILLAGE)
    if by_old:
        list_village = list(dict.fromkeys([c for th in sheet_village for c in old_village.get(th, {})]))
        print(f'\nĐọc {source.name} và tách theo số tờ của {len(list_village)} thôn cũ (tờ 2 cấp của thôn mới + tờ 3 cấp của thôn cũ)...')
    else:
        list_village = list(sheet_village)
        print(f'\nĐọc {source.name} và tách theo số tờ 2 cấp của {len(sheet_village)} thôn...')
    for c, content in config.old_village_by_new_village(sheet_village, old_village).items():
        if len(content) > 1:
            print(f'   Thôn cũ {c} tách về {", ".join(content)}: thửa ở tờ của thôn cũ này '
                  + ('ghi đủ các thôn mới ấy ở cột Thôn mới' if by_old else 'vào file của cả các thôn ấy'))
    if filter_owner:
        print(f'   Lọc: chỉ thửa {FILTER_OWNER[filter_owner]} — cột {COL_OWNER} / {COL_NAME_OWNER} '
              + ('có tên' if filter_owner == 'co_chu' else 'còn trống') + f'; file thêm hậu tố " - {FILTER_OWNER[filter_owner]}"')
    result = split_by_village(source, out_dir, sheet_village, old_village, by_old, filter_owner)
    for th, f, count, common in result:
        main = [f'{sheet_name} {count[sheet_name]}' + (f' ({common[sheet_name]} ở tờ chung)' if common.get(sheet_name) else '')
                 for sheet_name in ('TỔNG HỢP', 'Đất UBND') if sheet_name in count] or [f'{sum(count.values())} dòng']
        print(f'   ✓ {th}: {", ".join(main)} → {f.name}')
    absent = [t for t in list_village if t not in {k[0] for k in result}]
    if absent:
        print(f'   - Không có thửa nào{" " + FILTER_OWNER[filter_owner] if filter_owner else ""} ở tờ của: {", ".join(absent)}')
    print('\n' + '=' * 80)
    print(f'✅ HOÀN THÀNH TÁCH THEO {name}: {len(result)} file')
    print(f'📁 Kết quả: {out_dir}')
    ca = config.whole_commune_owner(config.commune_level_name(config.LOCALITY))   # cả xã / cả phường / cả đặc khu theo cấp địa bàn (#1677)
    print(f'   Lưu ý: thửa ở tờ chung nằm trong file của mọi {name.lower()} có tờ đó — không cộng các {name.lower()} để ra tổng {ca}.')
    print('=' * 80)


# ----------------------------------------------------------------------------
# Xử lý chính
# ----------------------------------------------------------------------------
def main():
    parser = argparse.ArgumentParser(description='Bước 1: gộp, lọc, phân loại dữ liệu đất đai')
    parser.add_argument('--moi', default=None,
                        help='File TDP ưu tiên khi trùng khóa (bắt buộc, trừ khi --tach-theo-thon / --tach-theo-thon-cu)')
    parser.add_argument('--cu', default=None, help='File TDP cũ để gộp (bỏ nếu tổ chỉ có một file)')
    parser.add_argument('--da-xu-ly', default=None, help='File tổng hợp thửa phường đã xử lý (bỏ nếu chưa có)')
    parser.add_argument('--da-xu-ly-sheet', default=DONE_PROCESS_SHEET_DEFAULT, help='Tên sheet trong file đã xử lý')
    parser.add_argument('--dot', '--phien', '--run-id', dest='run_id', default=datetime.now().strftime('%Y%m%d_%H%M%S'),
                        help='Mã phiên (dùng chung Bước 1–5); kết quả vào data/<dia_ban>/dot/<mã phiên>/phan_loai/')
    parser.add_argument('--tdp', default=None,
                        help='Tổ dân phố của phiên (ghi vào cột TDP và phan_loai.json); bỏ thì suy từ tên file --moi ("TDP Bích Động_1.xlsx" → "Bích Động")')
    parser.add_argument('--out-dir', default=None, help='Thư mục kết quả (mặc định dot/<mã phiên>/phan_loai/)')
    parser.add_argument('--log-dir', default=None, help='Thư mục log (mặc định cùng thư mục kết quả)')
    parser.add_argument('--tach-theo-thon', action='store_true',
                        help='Không phân loại lại: tách PHAN_LOAI_DAT.xlsx đã có của phiên (--dot) thành mỗi thôn một file trong '
                             'phan_loai/theo_thon/ theo tờ bản đồ của thôn trong thon.json')
    parser.add_argument('--tach-theo-thon-cu', action='store_true',
                        help='Như --tach-theo-thon nhưng mỗi thôn cũ một file trong phan_loai/theo_thon_cu/ theo tờ của thôn cũ '
                             '("thon_cu" trong thon.json, số tờ của xã cũ)')
    parser.add_argument('--loc-chu', choices=['tat_ca', *FILTER_OWNER], default='tat_ca',
                        help='Chỉ cùng --tach-theo-thon / --tach-theo-thon-cu: co_chu = chỉ thửa đã có tên ở cột Thông tin chủ / Tên chủ, '
                             'can_quy_chu = chỉ thửa hai cột ấy còn trống; file thêm hậu tố " - đã có chủ" / " - cần quy chủ" '
                             '(mặc định tat_ca: mọi thửa)')
    parser.add_argument('--roi-buoc-2', action='store_true',
                        help='Phân loại xong thì chạy luôn Bước 2 (thêm thửa mới vào sổ theo dõi) với kết quả vừa ra — trang Chạy bước '
                             'Excel luôn bật (16/11/2026); không dùng cùng --tach-theo-thon / --tach-theo-thon-cu')
    config.add_locality_argument(parser)
    args = parser.parse_args()
    split = args.tach_theo_thon or args.tach_theo_thon_cu
    if args.roi_buoc_2 and split:
        parser.error('--roi-buoc-2 chỉ dùng ở chế độ phân loại (không cùng --tach-theo-thon / --tach-theo-thon-cu)')
    if not args.moi and not split:
        parser.error('cần --moi (file TDP mới), hoặc --tach-theo-thon / --tach-theo-thon-cu để tách kết quả đã có theo thôn')
    if args.loc_chu != 'tat_ca' and not split:
        parser.error('--loc-chu chỉ dùng cùng --tach-theo-thon / --tach-theo-thon-cu')
    if split or not (args.out_dir and args.log_dir):
        config.apply_locality(args)

    out_dir = Path(args.out_dir) if args.out_dir else config.batch_folder(args.run_id)['CLASSIFICATION']
    if split:
        return run_split_by_village(out_dir / 'PHAN_LOAI_DAT.xlsx', by_old=args.tach_theo_thon_cu,
                                   filter_owner=None if args.loc_chu == 'tat_ca' else args.loc_chu)
    log_dir = Path(args.log_dir) if args.log_dir else out_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    log_dir.mkdir(parents=True, exist_ok=True)
    tdp = ' '.join(config.nfc(args.tdp).split()) or config.tdp_from_filename(args.moi)     # NFC, gộp khoảng trắng như tên suy từ file
    if not tdp:
        raise SystemExit(f'✗ Không suy được tên tổ dân phố từ tên file "{Path(args.moi).name}"; thêm --tdp "<tên TDP>"')
    log = {'run_id': args.run_id, 'tdp': tdp, 'thoi_gian': datetime.now().isoformat(timespec='seconds'),
           'doc_file': [], 'buoc': {}}
    print(f'   Tổ dân phố: {tdp}' + ('' if args.tdp else ' (suy từ tên file --moi)'))

    print('=' * 80)
    print('BƯỚC 1: XỬ LÝ DỮ LIỆU ĐẤT ĐAI - BÁ NIN LAND DOCUMENTS')
    print('=' * 80)

    # 1. Đọc — excel_io in một dòng trước mỗi pha chậm (kiểm công thức, chuyển bằng LibreOffice); lỗi LibreOffice → ✗ và thoát 1
    print('\n[BƯỚC 1] Đọc file nguồn...')
    path_new = Path(args.moi)
    try:
        df_new = read_raw_file(path_new, log)
        df_new[COL_TDP] = tdp
        print(f'   ✓ {path_new.name}: {len(df_new)} dòng (ưu tiên khi trùng khóa)')
        if args.cu:
            path_old = Path(args.cu)
            df_old = read_raw_file(path_old, log)
            df_old[COL_TDP] = tdp
            print(f'   ✓ {path_old.name}: {len(df_old)} dòng')
        else:
            path_old = None
            df_old = df_new.iloc[0:0].copy()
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
    print(f'\n[BƯỚC 2] Gộp và loại trùng theo khóa tờ_thửa (ưu tiên {path_new.name})...')
    compare_cols = [COL_NAME_OWNER, COL_OWNER, COL_AREA, COL_CODE, COL_REVOKE]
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

    df_new, d1 = dedup_within(df_new, path_new.name)
    df_old, d2 = dedup_within(df_old, path_old.name if path_old else '')
    new_keys = {k: i for i, k in zip(df_new.index, df_new['_key']) if k}
    cross_dropped = []
    for idx, row in df_old.iterrows():
        k = row['_key']
        if k and k in new_keys:
            first = df_new.loc[new_keys[k]]
            diffs = [f'{c}: {first.get(c)!r} ≠ {row.get(c)!r}' for c in compare_cols
                     if str(first.get(c) or '').strip() != str(row.get(c) or '').strip()]
            diff_rows.append({'Mã tờ-thửa': k, 'Giữ (nguồn)': path_new.name,
                              'Loại (nguồn)': path_old.name,
                              'Khác biệt': '; '.join(diffs) if diffs else 'Trùng hoàn toàn'})
            cross_dropped.append(idx)
    df_old = df_old.drop(index=cross_dropped)
    df = pd.concat([df_new, df_old], ignore_index=True)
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
    mask_th = df[COL_REVOKE].apply(is_revoke)
    odd = df[~mask_th & df[COL_REVOKE].apply(has_owner_info)]
    for _, row in odd.iterrows():
        review_rows.append((row, f'Giá trị lạ ở cột "{COL_REVOKE}": {row[COL_REVOKE]!r} (không coi là thu hồi)'))
    df = df[~mask_th]
    log['buoc']['thu_hoi'] = {'loai': int(mask_th.sum()), 'gia_tri_la': len(odd), 'con_lai': len(df)}
    print(f'   ✓ Loại {int(mask_th.sum())} dòng thu hồi (giá trị lạ: {len(odd)}); còn {len(df)}')

    # 4. Tách UBND (trước khi lọc đã xử lý; sheet UBND có thể chứa thửa phường đã làm)
    print('\n[BƯỚC 4] Tách đất UBND theo từ khóa trong tên chủ (Tên chủ trước, trống thì Thông tin chủ)...')
    df['_chu'] = df.apply(owner_value, axis=1)
    mask_ubnd = df['_chu'].apply(is_ubnd)
    df_ubnd = df[mask_ubnd].copy()
    df = df[~mask_ubnd]
    log['buoc']['ubnd'] = {'tach': len(df_ubnd), 'con_lai': len(df)}
    print(f'   ✓ Tách {len(df_ubnd)} dòng UBND (sheet riêng); còn {len(df)}')

    # 5. Lọc đã xử lý
    print('\n[BƯỚC 5] Lọc thửa phường đã xử lý...')
    mask_done = df['_key'].apply(lambda k: bool(k) and k in processed_keys)
    done_rows = []
    for _, row in df[mask_done].iterrows():
        for hit in processed_keys[row['_key']]:
            done_rows.append({'Mã tờ-thửa': row['_key'], 'Nguồn TDP': row[COL_SOURCE], COL_OWNER: row[COL_OWNER],
                              COL_AREA: row[COL_AREA], COL_CODE: row[COL_CODE],
                              'Dòng trong file đã xử lý': hit['dong'], 'Địa chỉ thửa (đã xử lý)': hit['dia_chi']})
    df = df[~mask_done]
    log['buoc']['da_xu_ly'] = {'loai': int(mask_done.sum()), 'con_lai': len(df)}
    print(f'   ✓ Loại {int(mask_done.sum())} dòng đã xử lý; còn {len(df)}')

    # 6. Phân loại
    print('\n[BƯỚC 6] Phân loại đất và có/thiếu thông tin chủ...')
    df = df.copy()
    df['Loại đất'] = df[COL_CODE].apply(get_land_category)
    df['Có chủ'] = df['_chu'].apply(has_owner_info)
    for _, row in df.iterrows():
        code_raw = str(row[COL_CODE] or '').strip()
        code = primary_land_code(code_raw)
        if code_raw and code != code_raw.upper():
            review_rows.append((row, f'Mã loại đất ghép "{code_raw}": phân loại theo mã đầu "{code}", cần xác nhận'))
        elif code and code not in land_names:
            review_rows.append((row, f'Mã loại đất "{code_raw}" không có trong danh mục'))
        elif not code:
            review_rows.append((row, 'Trống mã loại đất'))
    stats = {}
    for kind in sorted(df['Loại đất'].unique()):
        subset = df[df['Loại đất'] == kind]
        stats[kind] = {'tong': len(subset), 'co_chu': int(subset['Có chủ'].sum()),
                       'chua_co_chu': int((~subset['Có chủ']).sum())}
        print(f'   - {kind}: {len(subset)} (có chủ {stats[kind]["co_chu"]}, thiếu chủ {stats[kind]["chua_co_chu"]})')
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
    # Ghi file tạm rồi đổi tên: ExcelWriter mở file 'wb' ngay khi tạo (cắt về 0 byte) và chỉ ghi lúc đóng — chạy lại cùng phiên rồi
    # Dừng giữa pha xuất từng để PHAN_LOAI_DAT.xlsx 0 byte, trang Bản đồ / Bước 2 / báo cáo ngày đọc lỗi (rà soát T1-304, 29/10/2026)
    temp = output_file.with_name(f'{output_file.stem}.{os.getpid()}.tmp')
    try:
        _write_classification(temp, sheets, df, review_rows, diff_rows, done_rows)
        os.replace(temp, output_file)
    finally:
        temp.unlink(missing_ok=True)           # xuất lỗi giữa chừng không để .tmp nằm lại (Bước 0 từng coi .tmp là "đã có kết quả", 11/11/2026)
    # Quy chủ trên trang Bản đồ (chế độ máy) ghi thẳng cột Tên chủ / Ghi chú của file này kèm nhật ký: dựng lại file thì áp lại từ
    # nhật ký, tên đã quy chủ không mất (người dùng chốt 05/11/2026 — scripts/quy_chu.py)
    if config.MAP_JOURNAL and Path(config.MAP_JOURNAL).exists():
        import quy_chu
        result = quy_chu.apply_use(output_file, config.MAP_JOURNAL, tdp)
        print(f'   ✓ Áp lại quy chủ trên bản đồ ({Path(config.MAP_JOURNAL).name}): {result["o"]} ô của {result["thua"]} thửa')
        if result['thieu']:
            print(f'   ⚠ {len(result["thieu"])} thửa đã quy chủ trên bản đồ không có trong kết quả mới (không áp): '
                  + ', '.join(result['thieu'][:20]) + (' …' if len(result['thieu']) > 20 else ''))

    log['ket_qua'] = {'file': str(output_file), 'tong_hop': len(df), 'ubnd': len(df_ubnd), 'can_ra_soat': len(review_rows)}
    # ghi nguyên tử như PHAN_LOAI_DAT.xlsx: phan_loai.json cụt làm báo cáo ngày không gán thôn, tinh_trang báo thiếu log (11/11/2026)
    config.write_json(log_dir / 'phan_loai.json', json.loads(json.dumps(log, default=str)))

    print('\n' + '=' * 80)
    print('✅ HOÀN THÀNH')
    print(f'📁 Kết quả: {output_file}')
    print(f'📄 Log:     {log_dir / "phan_loai.json"}')
    print(f'📊 TỔNG HỢP {len(df)} dòng (UBND riêng {len(df_ubnd)}; cần rà soát {len(review_rows)})')
    print('   Lưu ý: không cộng sheet TỔNG HỢP với các sheet con khi đếm thửa.')
    print('=' * 80)
    if args.roi_buoc_2:
        run_step2(output_file)


def run_step2(classification):
    """Bước 2 ngay sau Bước 1 (16/11/2026, người dùng: "bước 1 có kết quả thì cứ chạy luôn bước 2" — trang Chạy bước Excel không còn
    Bước 2 riêng): tiến trình con 2_gcn_tracker.py --input <PHAN_LOAI_DAT vừa ghi>, cùng địa bàn, cùng môi trường. Lỗi → thoát khác 0, kết quả
    Bước 1 vẫn còn."""
    import subprocess
    command = [sys.executable, '-X', 'utf8', str(Path(__file__).with_name('2_gcn_tracker.py')), '--input', str(classification)]
    if getattr(config, 'LOCALITY', None):
        command += ['--dia-ban', config.LOCALITY]
    print('\n▶ Chạy tiếp Bước 2 — thêm thửa mới vào sổ theo dõi', flush=True)
    code = subprocess.run(command, stdin=subprocess.DEVNULL).returncode
    if code:
        raise SystemExit(f'✗ Bước 1 đã xong nhưng Bước 2 (sổ theo dõi) lỗi (mã {code}) — xem log phía trên; chạy lại Bước 1 để cập nhật sổ')


def _write_classification(temp, sheets, df, review_rows, diff_rows, done_rows):
    """Xuất mọi sheet của PHAN_LOAI_DAT vào file tạm `tam` (người gọi đổi tên sang file đích khi xong)."""
    with open(temp, 'wb') as fh, pd.ExcelWriter(fh, engine='openpyxl') as writer:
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
        pd.DataFrame(done_rows, columns=['Mã tờ-thửa', 'Nguồn TDP', COL_OWNER, COL_AREA, COL_CODE,
                                         'Dòng trong file đã xử lý', 'Địa chỉ thửa (đã xử lý)']) \
            .to_excel(writer, sheet_name='Đã xử lý - loại', index=False)
        data_sheets = []
        for ws in writer.book.worksheets:
            format_sheet_header(ws)
            if ws.title in [s[0] for s in sheets] + ['Cần rà soát']:
                data_sheets.append(ws)
        add_sheet_dropdowns(writer.book, data_sheets)
        for ws in writer.book.worksheets:           # Bước 1 không ghi công thức nào: chữ nguồn '=…' (tên chủ, ghi chú, địa chỉ) là ô chữ,
            excel_io.text_sheet(ws)                  # không thành công thức khi mở file, không mất khi đọc lại (excel_io.as_text)


if __name__ == '__main__':
    main()
