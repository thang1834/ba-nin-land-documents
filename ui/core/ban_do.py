"""
Trang Bản đồ: đọc tờ đã đọc từ DGN (data/<địa bàn>/ban_do/<bộ>/<tờ>.json; nhiều BỘ bản đồ — mỗi xã cũ một bộ, bộ chính là bộ
gắn Bước 1 + cập nhật), ghép với KẾT QUẢ BƯỚC 1 (PHAN_LOAI_DAT.xlsx của một đợt)
theo "Mã tờ-thửa", phủ thêm quy chủ nhập từ bản đồ — chế độ máy: ghi thẳng cột Tên chủ / Ghi chú của file phân loại Bước 1, nhật ký
ban_do/nhat_ky_quy_chu.xlsx (scripts/quy_chu.py, từ 05/11/2026; overlay_journal phủ giá trị chưa kịp ghi vào file), gán trạng thái + màu, dựng GeoJSON cho bản đồ (máy chủ giao diện: ui/api/routers/ban_do.py), ghép thửa hai bộ. Python thuần, có test.
Bước 2 (sổ theo dõi) và Bước 3 không bắt buộc với trang này.
"""

import json
import re
import shutil
import unicodedata
from collections import Counter
from datetime import datetime
from pathlib import Path

import pandas as pd

from core import paths
import loi_rust
from ban_do import hinh_hoc  # scripts/ đã trong sys.path qua core.paths

S1 = paths.load_script('1_process_land_data.py')
T = paths.load_script('2_gcn_tracker.py')          # chỉ mượn normalize_register() để giá trị khớp sổ theo dõi

# Trạng thái → màu (thứ tự ưu tiên khi xét: đã xác minh trên bản đồ trước, rồi theo sheet Bước 1)
STATUS_COLORS = {
    'Đã xác minh': '#2962ff',
    'Có chủ': '#00c853',
    'Chưa có chủ': '#ff9100',
    'Đất UBND': '#aa00ff',
    'Cần rà soát': '#e91e63',
    'Khác': '#8d6e63',
    'Không có trong danh sách phân loại': '#9e9e9e',          # trước 04/11/2026 'Không có trong Bước 1' (người dùng đổi chữ)
    'TDP khác': '#cfd8dc',          # thửa có trong Bước 1 của TỔ DÂN PHỐ khác với TDP đang chọn ở thanh bên (ngoài phạm vi làm việc)
}
AREA_DIFF_M2 = 1.0
AREA_DIFF_RATIO = 0.01

# Sheet Bước 1 đọc vào bản đồ (header hai dòng → header=1); "Cần rà soát" chỉ lấy cột Lý do gắn thêm
STEP1_SHEETS = ['Đất ở - Có chủ', 'Đất ở - Chưa có chủ', 'NN - Có chủ', 'NN - Chưa có chủ', 'Đất UBND', 'Đất khác']
STEP1_REVIEW_SHEET = 'Cần rà soát'
STEP1_COLUMNS = ['Mã tờ-thửa', 'Số tờ bản đồ', 'Số thứ tự thửa đất', 'Tên chủ', 'Thông tin chủ', 'Địa chỉ thửa đất chi tiết',
           'Diện tích', 'Mã loại đất', 'Tên loại đất', 'Ghi chú']


# ---------------------------------------------------------------- bộ bản đồ (mỗi xã cũ một bộ)
def map_sets():
    """{'chinh': mã, 'bo': {mã: {'ten', 'mau'}}} của địa bàn (config.read_map_set)."""
    return paths.map_set_config()


def main_set():
    return map_sets()['chinh']


def _set_dir(set_code=None):
    return paths.config.map_set_folder(set_code or main_set() or paths.config.default_map_set()[0])


SYSTEM_DIRS = ('raw', 'sao_luu')        # thư mục hệ thống dưới ban_do/ (raw/ cũ, sao_luu/ = MAP_BACKUP): không bao giờ là mã bộ


def set_code_from_name(name, existing_codes=()):
    """Mã bộ (tên thư mục) tự sinh từ tên hiển thị: bỏ dấu, chữ thường, '_' ("Đan Hội-Ở" → "dan_hoi_o", "Đất ở" → "residential_land");
    trùng mã đã có hoặc thư mục hệ thống (SYSTEM_DIRS: "Sao lưu" → "sao_luu_2") thì thêm _2, _3… Tên rỗng/không có chữ số → ValueError."""
    code = paths.config.normalize_name(name or '')[:40].strip('_')
    if not code:
        raise ValueError('Tên bộ phải có ít nhất một chữ hoặc số')
    base, index = code, 2
    while code in existing_codes or code in SYSTEM_DIRS:
        code, index = f'{base}_{index}', index + 1
    return code


def _edit_set(edit):
    """Đọc cấu hình bộ, ham(cấu hình) sửa tại chỗ, ghi lại. → (cấu hình mới, giá trị ham trả): config.edit_map_set
    (khóa + ghi tạm + os.replace; bo_ban_do.json hỏng → config.JsonHong, không ghi đè)."""
    return paths.config.edit_map_set(edit)


def _check_color(color):
    """Màu bộ phải dạng #rrggbb (như trung_tam/quan_tri_ban_do._check_color) — màu ghép vào style của bản đồ,
    không nhận chữ tự do kiểu `red;position:fixed` (CSS injection, #1032). Rỗng/None = màu mặc định."""
    if color and not re.fullmatch(r'#[0-9a-fA-F]{6}\n?', color):
        raise ValueError('Màu phải dạng #rrggbb.')
    return color


def create_set(name, color=None):
    """Tạo bộ mới từ TÊN HIỂN THỊ (mã thư mục tự sinh bằng set_code_from_name), thư mục .dgn + JSON, ghi cấu hình;
    bộ đầu tiên thành bộ chính (đổi được trên trang). → (mã bộ, cấu hình mới).
    Tên lưu dạng NFC gọn khoảng trắng; trùng tên xét bằng config.normalize_tdp (không phân biệt hoa/thường, cách gõ dấu)."""
    _check_color(color)
    name = ' '.join(paths.config.nfc(name).split())
    name_key = paths.config.normalize_tdp(name)

    def edit(config):
        if any(paths.config.normalize_tdp(entry['ten']) == name_key for entry in config['bo'].values()):
            raise ValueError(f'Đã có bộ tên "{name}"')
        code = set_code_from_name(name, config['bo'])
        config['bo'][code] = {'ten': name, 'mau': color or paths.config.MAP_SET_COLORS[len(config['bo']) % len(paths.config.MAP_SET_COLORS)]}
        if not config['chinh']:
            config['chinh'] = code
        return code
    config, code = _edit_set(edit)
    dirs = _set_dir(code)
    dirs['DGN'].mkdir(parents=True, exist_ok=True)
    dirs['JSON'].mkdir(parents=True, exist_ok=True)
    return code, config


def update_set(code, name=None, color=None, old_commune=None):
    """Sửa tên / màu / xã cũ của bộ (None = giữ nguyên; xa_cu '' = bộ không thuộc xã cũ nào)."""
    _check_color(color)
    def edit(config):
        if code not in config['bo']:
            raise KeyError(code)
        if name is not None and name.strip():
            config['bo'][code]['ten'] = ' '.join(paths.config.nfc(name).split())
        if color:
            config['bo'][code]['mau'] = color
        if old_commune is not None:
            config['bo'][code]['xa_cu'] = paths.config.nfc(old_commune)
    return _edit_set(edit)[0]


# ---------------------------------------------------------------- cách xem "tờ 2 cấp": bộ của xã cũ → số tờ sau sáp nhập
def old_commune_of_set(sets, conversion):
    """{mã bộ: mục xã cũ của config.SHEET_CONVERSION[địa bàn]['xa_cu'] ({'ten', 'to_tu', 'to_den', 'cong'…}) hoặc None}. Bộ đã ghi "xa_cu" trong
    bo_ban_do.json thì theo đó ('' = không thuộc xã cũ nào); chưa ghi thì nhận theo tên: tên bộ bỏ dấu là tên xã cũ hoặc bắt đầu bằng tên
    xã cũ ("Đan hội-NN" → Đan Hội; tên dài xét trước). Một xã cũ có thể có nhiều mục (nhiều khoảng tờ, vd Minh Đức 1–95 +230,
    101–106 +225, 97 +0): hàm này trả mục ĐẦU TIÊN của xã cũ đó (đủ để lấy tên), two_level_sheets xét mọi mục cùng tên (14/12/2026)."""
    entries_by_name = {}
    for entry in (conversion or {}).get('xa_cu', ()):
        entries_by_name.setdefault(entry['ten'], entry)
    name_keys = sorted(((paths.config.normalize_name(entry_name), entry_name) for entry_name in entries_by_name), key=lambda pair: -len(pair[0]))
    out = {}
    for code, entry in sets['bo'].items():
        if 'xa_cu' in entry:
            out[code] = entries_by_name.get(entry['xa_cu'])
        else:
            name = paths.config.normalize_name(entry.get('ten') or code)
            out[code] = next((entries_by_name[entry_name] for normalized, entry_name in name_keys if name == normalized or name.startswith(normalized + '_')), None)
    return out


def two_level_sheets(sets, sheets_by_set, conversion):
    """{tờ 2 cấp: [{'bo': mã bộ, 'to_cu': số tờ trong bộ, 'xa_cu': tên xã cũ}, …]} — tờ sau sáp nhập ← bản vẽ của các bộ xã cũ. Tờ 2 cấp
    = tờ cũ + 'cong' khi tờ cũ trong [to_tu, to_den] của một mục xã cũ cùng tên (một xã cũ nhiều khoảng tờ thì xét từng khoảng,
    khoảng đầu khớp thắng), ngoài mọi khoảng / không phải số thì giữ nguyên (như validate.sheet_parcel_bddc).
    Nguồn xếp theo thứ tự bộ trong bo_ban_do.json: nguồn đầu là lớp chính của tờ, các nguồn sau để so sánh. theo_bo: {mã bộ: [tờ]}.
    {} khi địa bàn không có bảng xã cũ hoặc không bộ nào thuộc xã cũ."""
    entries_by_name = {}
    for entry in (conversion or {}).get('xa_cu', ()):
        entries_by_name.setdefault(entry['ten'], []).append(entry)
    out = {}
    for code, first_entry in old_commune_of_set(sets, conversion).items():
        if not first_entry:
            continue
        entries = entries_by_name.get(first_entry['ten'], [first_entry])
        for sheet in sheets_by_set.get(code, ()):
            sheet = str(sheet)
            entry = next((candidate for candidate in entries if int(candidate['to_tu']) <= int(sheet) <= int(candidate['to_den'])), None) if sheet.isdigit() else None
            new_sheet = str(int(sheet) + int(entry.get('cong') or 0)) if entry else sheet
            out.setdefault(new_sheet, []).append({'bo': code, 'to_cu': sheet, 'xa_cu': first_entry['ten']})
    return out


def sheet_parcel_pairs(conversion):
    """Tập tờ 2 cấp đã đánh lại số thửa sau sáp nhập (SHEET_CONVERSION 'sheet_parcel_pairs') — số thửa trên bản vẽ xã cũ có thể lệch Bước 1."""
    return {str(sheet) for entry in (conversion or {}).get('xa_cu', ()) for sheet in entry.get('to_doi_thua', ())}


def set_main_set(code):
    def edit(config):
        if code not in config['bo']:
            raise KeyError(code)
        config['chinh'] = code
    return _edit_set(edit)[0]


def _old_dir(dgn_directory):
    """dau_vao/ban_do/_cu_<giờ>/ — nơi dời file .dgn bỏ khỏi bộ (thu_muc_dgn = dau_vao/ban_do/<bộ>/; không xóa file người dùng đưa
    vào dau_vao/). Thư mục bắt đầu bằng '_' không bị coi là bộ."""
    return Path(dgn_directory).parent / f'_cu_{datetime.now():%Y%m%d_%H%M%S}'


def delete_set(code):
    """Bỏ bộ: dời cả thư mục .dgn của bộ sang dau_vao/ban_do/_cu_<giờ>/<bộ>/ (không xóa), xóa thư mục tờ đã đọc (JSON — đọc lại được
    từ .dgn). Không bỏ bộ chính khi còn bộ khác (đổi bộ chính trước); bộ mang mã thư mục hệ thống (SYSTEM_DIRS, ghi từ trước khi
    chặn tên) thì từ chối — thư mục tờ của nó là ban_do/sao_luu/ hay raw/. → cấu hình mới."""
    def edit(config):
        if code not in config['bo']:
            raise KeyError(code)
        if code == config['chinh'] and len(config['bo']) > 1:
            raise ValueError('Đang là bộ chính: chọn bộ khác làm bộ chính rồi mới xóa')
        if code in SYSTEM_DIRS:
            raise ValueError(f'Bộ "{code}" trùng thư mục hệ thống ban_do/{code}/ (sao lưu / dữ liệu thô) — không bỏ từ trang; '
                             'sửa tay ban_do/bo_ban_do.json')
        dirs = _set_dir(code)
        if dirs['DGN'].exists():
            old_directory = _old_dir(dirs['DGN'])
            old_directory.mkdir(parents=True, exist_ok=True)
            shutil.move(str(dirs['DGN']), str(old_directory / dirs['DGN'].name))
        if dirs['JSON'].exists():
            shutil.rmtree(dirs['JSON'])
        config['bo'].pop(code)
        if config['chinh'] == code:
            config['chinh'] = next(iter(config['bo']), None)
    return _edit_set(edit)[0]


def load_sheet(sheet, set_code=None, directory=None):
    file_path = (Path(directory) if directory else _set_dir(set_code)['JSON']) / f'{sheet}.json'
    return json.loads(file_path.read_text(encoding='utf-8'))


def parcel_key(sheet, parcel):
    return S1.make_key(sheet, parcel) if parcel is not None else ''


# ---------------------------------------------------------------- Bước 1
def load_step1(path):
    """PHAN_LOAI_DAT.xlsx → {Mã tờ-thửa: dict chuỗi theo STEP1_COLUMNS + 'Sheet nguồn' + 'Lý do rà soát'}. Khóa lặp giữa sheet giữ dòng đầu."""
    out = {}
    workbook = pd.ExcelFile(path)
    for sheet in STEP1_SHEETS:
        if sheet not in workbook.sheet_names:
            continue
        frame = workbook.parse(sheet, header=1).dropna(how='all')
        for _, row in frame.iterrows():
            key = T.normalize_register(row.get('Mã tờ-thửa'))                 # biên đọc Excel: chuỗi NFC (file Bước 1 cũ có thể còn dấu rời)
            if not key or key in out:
                continue
            record = {column: T.normalize_register(row.get(column)) for column in STEP1_COLUMNS}
            record['Sheet nguồn'] = sheet
            record['Lý do rà soát'] = ''
            out[key] = record
    if STEP1_REVIEW_SHEET in workbook.sheet_names:
        frame = workbook.parse(STEP1_REVIEW_SHEET, header=1).dropna(how='all')
        for _, row in frame.iterrows():
            key = T.normalize_register(row.get('Mã tờ-thửa'))
            if key in out:
                out[key]['Lý do rà soát'] = T.normalize_register(row.get('Lý do'))
    workbook.close()
    return out


def step1_path(session_code):
    return paths.batch_dirs(session_code)['CLASSIFICATION'] / paths.config.CLASSIFICATION_FILE


def load_step1_by_tdp(sources, selected_tdp=''):
    """Gộp Bước 1 của nhiều đợt — mỗi TDP một đợt: cac = [(tdp, đường dẫn PHAN_LOAI_DAT), …] (tdp '' = đợt chưa gắn TDP).
    Mỗi bản ghi thêm 'TDP'. Thửa có ở ≥2 TDP: giữ bản của tdp_chon (so bằng config.normalize_tdp — khác hoa/thường, cách gõ dấu vẫn là
    một TDP; không thì bản gặp trước), ghi 'Trùng TDP' = các TDP còn lại."""
    return merge_step1_by_tdp([(tdp, load_step1(path)) for tdp, path in sources], selected_tdp)


def merge_step1_by_tdp(sources, selected_tdp=''):
    """Như load_step1_by_tdp với từng file đã đọc sẵn: cac = [(tdp, {Mã tờ-thửa: dòng} của load_step1), …] — trang Bản đồ nhớ phần đọc
    file theo file + phiên bản, đổi TDP chỉ gộp lại (không đọc file). Không sửa các dict đầu vào."""
    config = paths.config
    out, duplicates = {}, {}
    for tdp, records in sources:
        for key, record in records.items():
            record = dict(record, TDP=tdp)
            if key in out:
                duplicates.setdefault(key, [out[key]['TDP']]).append(tdp)
                if selected_tdp and config.normalize_tdp(tdp) == config.normalize_tdp(selected_tdp) and config.normalize_tdp(out[key]['TDP']) != config.normalize_tdp(selected_tdp):
                    out[key] = record
                continue
            out[key] = record
    for key, records in duplicates.items():
        out[key]['Trùng TDP'] = ', '.join(dict.fromkeys([duplicate_tdp or '(chưa gắn TDP)' for duplicate_tdp in records if duplicate_tdp != out[key]['TDP']]))
    return out


def out_of_scope(record, selected_tdp=''):
    """Thửa Bước 1 thuộc TDP khác TDP đang chọn (đợt chưa gắn TDP coi như trong phạm vi)."""
    config = paths.config
    return bool(selected_tdp and record and record.get('TDP') and config.normalize_tdp(record['TDP']) != config.normalize_tdp(selected_tdp))


# ---------------------------------------------------------------- quy chủ chế độ máy: nhật ký → file phân loại (scripts/quy_chu.py)
def overlay_journal(step1, latest):
    """gd1 phủ giá trị mới nhất trong nhật ký quy chủ (moi = quy_chu.moi_nhat): cột Tên chủ / Ghi chú (sửa trên bản đồ), Trạng thái đơn /
    In lại / Ghi chú đơn (tab Tiến độ đơn, 13/12/2026) và Thông tin chủ (lưu đơn ở trang Nhập đơn đăng ký — core/don_chu) của thửa cùng
    TDP (dòng nhật ký hay thửa chưa gắn TDP coi là khớp) — trang thấy ngay ô vừa sửa, không chờ luồng nền ghi xong file phân loại. Không
    sửa gd1."""
    config = paths.config
    out = dict(step1)
    for key, entry in latest.items():
        row = out.get(key)
        if row is None or (entry.get('TDP') and row.get('TDP') and config.normalize_tdp(entry['TDP']) != config.normalize_tdp(row['TDP'])):
            continue
        out[key] = {**row, **{column: entry[column] for column in ('Tên chủ', 'Ghi chú', 'Thông tin chủ', 'Trạng thái đơn', 'In lại', 'Ghi chú đơn') if column in entry}}
    return out


def updates_from_journal(latest):
    """Nhật ký quy chủ (quy_chu.moi_nhat) → dạng bảng cập nhật của merge_parcels / owner_assignment_list ({Mã tờ-thửa: {'Chủ sử dụng xác minh',
    'Ghi chú', 'Cập nhật lúc'}}): thửa đã sửa trên bản đồ có viền nét đứt, lọc "chưa cập nhật" như trước. Thửa chỉ có dòng nhật ký
    Thông tin chủ (lưu đơn ở trang Nhập đơn đăng ký tự điền) không phải sửa trên bản đồ — không tính."""
    return {key: {'Chủ sử dụng xác minh': entry.get('Tên chủ', ''), 'Ghi chú': entry.get('Ghi chú', ''), 'Cập nhật lúc': entry.get('Thời điểm', '')}
            for key, entry in latest.items() if 'Tên chủ' in entry or 'Ghi chú' in entry}


def machine_updates(latest, outside, step1):
    """Bảng cập nhật của trang Bản đồ chế độ máy / máy chủ trung tâm: updates_from_journal(moi) thêm tên quy chủ của thửa KHÔNG có trong
    danh sách phân loại gd1 (ngoai = quy_chu.outside_list, 18/11/2026 — chỉ để nhận diện: nhãn, tooltip, tìm theo tên; trạng thái vẫn
    "Không có trong danh sách phân loại", không vào Cần quy chủ). Thửa nay đã có trong gd1 (Bước 1 chạy lại có thửa) thì bỏ tên đó."""
    return {**updates_from_journal(latest), **{key: value for key, value in updates_from_journal(outside or {}).items() if key not in step1}}


# ---------------------------------------------------------------- ghép
def parcel_status(record, update=None, selected_tdp=''):
    """rec: dòng Bước 1 (dict) hoặc None; cn: dòng cập nhật từ bản đồ (dict) hoặc None; tdp_chon: TDP đang làm ('' = cả xã)."""
    if out_of_scope(record, selected_tdp):
        return 'TDP khác'
    if update and T.normalize_register(update.get('Xác minh chủ')) == 'Đã xác minh':
        return 'Đã xác minh'
    if record is None:
        return 'Không có trong danh sách phân loại'
    if record.get('Lý do rà soát'):
        return 'Cần rà soát'
    source = record.get('Sheet nguồn') or ''
    if 'Chưa có chủ' in source:
        return 'Chưa có chủ'
    if 'Có chủ' in source:
        return 'Có chủ'
    if 'UBND' in source:
        return 'Đất UBND'
    return 'Khác'


def merge_parcels(sheet_json, step1, updates=None, selected_tdp=''):
    """to_json: dict tờ đã xuất; gd1: {khóa: dòng Bước 1}; cap_nhat: {khóa: dòng cập nhật}; tdp_chon: TDP đang làm → danh sách thửa đã ghép."""
    sheet = sheet_json['to']
    updates = updates or {}
    out = []
    for parcel in sheet_json['thua']:
        key = parcel_key(sheet, parcel['so_thua'])
        record = step1.get(key) if key else None
        update = updates.get(key) if key else None
        status = parcel_status(record, update, selected_tdp)
        row, update_values = record or {}, update or {}
        out.append({
            **parcel, 'to': sheet, 'ma_to_thua': key, 'trang_thai': status, 'mau': STATUS_COLORS[status],
            'tdp': row.get('TDP', ''), 'trung_tdp': row.get('Trùng TDP', ''),
            'sheet_nguon': row.get('Sheet nguồn', ''), 'ly_do_ra_soat': row.get('Lý do rà soát', ''),
            'chu_gd1': row.get('Tên chủ', '') or row.get('Thông tin chủ', ''),
            'loai_dat_gd1': row.get('Mã loại đất', ''), 'ten_loai_dat_gd1': row.get('Tên loại đất', ''),
            'dien_tich_gd1': row.get('Diện tích', ''), 'dia_chi_gd1': row.get('Địa chỉ thửa đất chi tiết', ''),
            'da_cap_nhat': bool(update),
            'chu_xac_minh': update_values.get('Chủ sử dụng xác minh', ''), 'xac_minh': update_values.get('Xác minh chủ', ''),
            'tinh_trang_gcn': update_values.get('Tình trạng cấp GCN', ''), 'dien_thoai': update_values.get('Số điện thoại', ''),
            'ghi_chu_cap_nhat': update_values.get('Ghi chú', ''), 'cap_nhat_luc': update_values.get('Cập nhật lúc', ''),
            'trang_thai_don': row.get('Trạng thái đơn', ''), 'in_lai': row.get('In lại', ''), 'ghi_chu_don': row.get('Ghi chú đơn', ''),
        })
    return out


OWNER_SHEETS = ('Đất ở - Chưa có chủ', 'NN - Chưa có chủ', 'Đất khác')


def _sort_key(key):
    first, _, second = str(key).partition('_')
    return (int(first) if first.isdigit() else 10**9, first, int(second) if second.isdigit() else 10**9, second)


def owner_assignment_list(step1, updates=None, selected_tdp='', map_edited=()):
    """Thửa Bước 1 cần quy chủ ở thực địa: sheet "Đất ở / NN - Chưa có chủ", và "Đất khác" không có Tên chủ lẫn Thông tin chủ;
    chỉ thửa trong phạm vi tdp_chon. → danh sách dict phẳng theo tờ, thửa. tu_ban_do = tập mã đã sửa Tên chủ trên bản đồ; gd1 đã phủ
    nhật ký (overlay_journal): 'Đã quy chủ' = cột Tên chủ có tên; thửa "Đất khác" quy chủ trên bản đồ vẫn trong danh sách dù file phân loại
    giờ đã có Tên chủ."""
    updates = updates or {}
    out = []
    for key, row in step1.items():
        sheet = row.get('Sheet nguồn') or ''
        edited_on_map = key in map_edited
        if (sheet not in OWNER_SHEETS or out_of_scope(row, selected_tdp)
                or (sheet == 'Đất khác' and (row.get('Tên chủ') or row.get('Thông tin chủ')) and not edited_on_map)):
            continue
        update = updates.get(key) or {}
        owner = row.get('Tên chủ') or ''
        out.append({'Mã tờ-thửa': key, 'Tờ': row.get('Số tờ bản đồ', ''), 'Thửa': row.get('Số thứ tự thửa đất', ''), 'TDP': row.get('TDP', ''),
                    'Loại đất': row.get('Mã loại đất', ''), 'Diện tích': row.get('Diện tích', ''), 'Sheet': sheet,
                    'Chủ xác minh': owner, 'Xác minh': update.get('Xác minh chủ') or '', 'Cập nhật lúc': update.get('Cập nhật lúc') or '',
                    'Đã quy chủ': bool(owner)})
    return sorted(out, key=lambda row: _sort_key(row['Mã tờ-thửa']))


@loi_rust.choose('khong_dau_gon')
def strip_accents(text):
    """Chữ thường bỏ dấu (đ → d), khoảng trắng gộp một — so tên chủ khi tìm."""
    text = unicodedata.normalize('NFD', str(text or '').casefold())
    return ' '.join(''.join(character for character in text if unicodedata.category(character) != 'Mn').replace('đ', 'd').split())


@loi_rust.choose('tim_theo_chu')
def search_by_owner(step1, updates=None, query='', limit=200):
    """Thửa Bước 1 (mọi TDP) có tên chủ chứa mọi từ của chuoi — không phân biệt dấu / hoa thường, một phần tên ("van tuan") được. Tên so
    gồm chủ xác minh (bảng cập nhật), Tên chủ, Thông tin chủ (gd1 chế độ máy đã phủ nhật ký quy chủ). → (tối đa toi_da dòng theo tờ, thửa,
    tổng số khớp); mỗi dòng {'ma', 'to', 'thua', 'chu', 'loai_dat', 'dien_tich', 'tdp', 'trang_thai_don', 'in_lai', 'ghi_chu_don'} — 'chu' là tên như thẻ thửa hiện. Thửa không có
    trong gd1 mà có tên quy chủ trong cap_nhat (thửa ngoài danh sách phân loại — machine_updates) cũng tìm được."""
    words = strip_accents(query).split()
    if not words:
        return [], 0
    updates = updates or {}
    outside = {key: {} for key in updates if key not in step1}
    out = []
    for key, row in [*step1.items(), *outside.items()]:
        update = updates.get(key) or {}
        names = [update.get('Chủ sử dụng xác minh') or '', row.get('Tên chủ') or '', row.get('Thông tin chủ') or '']
        haystack = strip_accents(' '.join(names))
        if not all(word in haystack for word in words):
            continue
        sheet, _, parcel = key.partition('_')                               # khóa đã chuẩn hóa (make_key) — số tờ khớp danh sách tờ bản đồ
        out.append({'ma': key, 'to': sheet, 'thua': parcel, 'chu': next((candidate for candidate in names if candidate), ''),
                    'loai_dat': row.get('Mã loại đất') or '', 'dien_tich': row.get('Diện tích') or '', 'tdp': row.get('TDP') or '',
                    'trang_thai_don': row.get('Trạng thái đơn') or '', 'in_lai': row.get('In lại') or '',
                    'ghi_chu_don': row.get('Ghi chú đơn') or ''})
    out.sort(key=lambda d: _sort_key(d['ma']))
    return out[:limit], len(out)


def search_field_names(sheets, query='', limit=50):
    """Xứ đồng khớp mọi từ của chuoi (không dấu cũng được) trong [(tờ hiện, [{'ten', 'tam'}])] → tối đa toi_da
    [{'ten', 'to', 'tam': [kinh độ, vĩ độ]}] theo tờ rồi tên; trùng (tờ, tên chuẩn hóa) chỉ lấy mục đầu."""
    words = strip_accents(query).split()
    if not words:
        return []
    seen, out = set(), []
    for sheet, entries in sheets:
        for entry in entries or []:
            name = entry.get('ten') or ''
            if not all(word in strip_accents(name) for word in words):
                continue
            key = (str(sheet), _field_key(name))
            if key in seen:
                continue
            seen.add(key)
            out.append({'ten': name, 'to': str(sheet), 'tam': list(entry.get('tam') or [])})
    out.sort(key=lambda d: (_sort_key(d['to'] + '_0'), strip_accents(d['ten'])))
    return out[:limit]


# ---------------------------------------------------------------- hai bộ bản đồ: ghép thửa, so sánh
CENTER_SHIFT_M = 0.5          # m: tâm thửa dịch quá mức này coi là ranh khác


def _differs(main_parcel, secondary_parcel):
    """Lý do thửa a (bộ chính) khác thửa b (bộ phụ): loại đất, chủ, diện tích, ranh."""
    reasons = []
    if (main_parcel.get('ma_loai_dat') or '') != (secondary_parcel.get('ma_loai_dat') or ''):
        reasons.append(f'loại đất {secondary_parcel.get("ma_loai_dat") or "—"} → {main_parcel.get("ma_loai_dat") or "—"}')
    if paths.config.normalize_tdp(main_parcel.get('chu')) != paths.config.normalize_tdp(secondary_parcel.get('chu')):      # NFC, không phân biệt hoa/thường, khoảng trắng
        reasons.append(f'chủ "{secondary_parcel.get("chu") or "—"}" → "{main_parcel.get("chu") or "—"}"')
    main_area, secondary_area = main_parcel.get('dien_tich_tinh'), secondary_parcel.get('dien_tich_tinh')
    area_differs = main_area is not None and secondary_area is not None and abs(main_area - secondary_area) > AREA_DIFF_M2 and abs(main_area - secondary_area) > AREA_DIFF_RATIO * max(main_area, secondary_area)
    if area_differs:
        reasons.append(f'diện tích {secondary_area:g} → {main_area:g} m²')
    if main_parcel.get('vn2000') and secondary_parcel.get('vn2000'):
        (x1, y1), (x2, y2) = hinh_hoc.center(main_parcel['vn2000']), hinh_hoc.center(secondary_parcel['vn2000'])
        if ((x1 - x2) ** 2 + (y1 - y2) ** 2) ** 0.5 > CENTER_SHIFT_M and not area_differs:
            reasons.append('ranh khác (tâm dịch)')
    return reasons


def merge_two_sets(main_parcels, secondary_parcels):
    """
    Ghép thửa bộ chính với bộ phụ trên cùng một tờ: cùng số thửa trước; còn lại theo vị trí (tâm thửa này nằm trong đa giác thửa kia).
    Gắn vào mỗi thửa chính 'doi_ung' = {'so_thua', 'cach': 'so'|'vi_tri', 'khac': [...], 'chu', 'ma_loai_dat', 'dien_tich',
    'dien_tich_tinh', 'so_khac', 'canh_bao'} hoặc None. → danh sách thửa phụ không ghép được (chỉ có ở bộ phụ).
    """
    by_number = {}
    for secondary in secondary_parcels:
        if secondary.get('so_thua') is not None:
            by_number.setdefault(secondary['so_thua'], secondary)
    remaining = {id(secondary): secondary for secondary in secondary_parcels}
    for parcel in main_parcels:
        match, method = None, None
        if parcel.get('so_thua') is not None and parcel['so_thua'] in by_number:
            match, method = by_number[parcel['so_thua']], 'so'
        elif parcel.get('vn2000'):
            center = hinh_hoc.center(parcel['vn2000'])
            for secondary in remaining.values():
                if secondary.get('vn2000') and (hinh_hoc.point_in_polygon(center, secondary['vn2000']) or hinh_hoc.point_in_polygon(hinh_hoc.center(secondary['vn2000']), parcel['vn2000'])):
                    match, method = secondary, 'vi_tri'
                    break
        if match is None:
            parcel['doi_ung'] = None
            continue
        remaining.pop(id(match), None)
        differences = _differs(parcel, match)
        parcel['doi_ung'] = {'so_thua': match.get('so_thua'), 'cach': method, 'khac': differences, 'chu': match.get('chu') or '',
                        'ma_loai_dat': match.get('ma_loai_dat') or '', 'dien_tich': match.get('dien_tich'), 'dien_tich_tinh': match.get('dien_tich_tinh'),
                        'so_khac': ', '.join(str(x) for x in match.get('so_khac', [])), 'canh_bao': match.get('canh_bao') or ''}
        match['doi_ung'] = {'so_thua': parcel.get('so_thua'), 'cach': method, 'khac': differences}       # chiều ngược, để lớp bản phụ lọc "chỉ thửa khác nhau"
    for secondary in remaining.values():
        secondary['doi_ung'] = None
    return list(remaining.values())


def geojson(parcels, set_code=''):
    """Thửa đã ghép → FeatureCollection (tọa độ WGS84 [lon, lat]) với thuộc tính để tô màu / tooltip / thẻ thửa.
    bo: mã bộ bản đồ ghi vào thuộc tính; 'doi_ung' là thửa tương ứng ở bộ kia (merge_two_sets) hoặc None."""
    features = []
    for parcel in parcels:
        if not parcel.get('wgs84'):
            continue
        ring = [list(point) for point in parcel['wgs84']] + [list(parcel['wgs84'][0])]
        features.append({
            'type': 'Feature',
            'geometry': {'type': 'Polygon', 'coordinates': [ring]},
            'properties': {
                'bo': set_code, 'doi_ung': parcel.get('doi_ung'), 'khac': '; '.join((parcel.get('doi_ung') or {}).get('khac') or []),
                'to': parcel['to'], 'so_thua': parcel['so_thua'] if parcel['so_thua'] is not None else '',
                'ma_to_thua': parcel['ma_to_thua'], 'trang_thai': parcel['trang_thai'], 'mau': parcel['mau'], 'tdp': parcel.get('tdp', ''), 'trung_tdp': parcel.get('trung_tdp', ''),
                'chu': parcel['chu_xac_minh'] or parcel['chu_gd1'] or parcel['chu'] or '', 'chu_ban_do': parcel['chu'] or '', 'chu_gd1': parcel['chu_gd1'] or '',
                'sheet_nguon': parcel['sheet_nguon'], 'ly_do_ra_soat': parcel['ly_do_ra_soat'],
                'loai_dat': parcel['ma_loai_dat'] or '', 'loai_dat_gd1': parcel['loai_dat_gd1'] or '', 'ten_loai_dat_gd1': parcel['ten_loai_dat_gd1'] or '',
                'dien_tich': parcel['dien_tich'] if parcel['dien_tich'] is not None else '', 'dien_tich_tinh': parcel['dien_tich_tinh'],
                'dien_tich_gd1': parcel['dien_tich_gd1'] or '', 'dia_chi': parcel['dia_chi_gd1'] or parcel['dia_chi'] or '',
                'so_khac': ', '.join(str(x) for x in parcel.get('so_khac', [])), 'ghi_chu': parcel.get('ghi_chu', ''),
                'canh_bao': parcel['canh_bao'] or '', 'tam_lon': parcel['tam'][0], 'tam_lat': parcel['tam'][1],
                'da_cap_nhat': parcel['da_cap_nhat'], 'chu_xac_minh': parcel['chu_xac_minh'], 'xac_minh': parcel['xac_minh'],
                'tinh_trang_gcn': parcel['tinh_trang_gcn'], 'dien_thoai': parcel['dien_thoai'], 'ghi_chu_cap_nhat': parcel['ghi_chu_cap_nhat'],
                'cap_nhat_luc': parcel['cap_nhat_luc'], 'trang_thai_don': parcel.get('trang_thai_don', ''), 'in_lai': parcel.get('in_lai', ''),
                'ghi_chu_don': parcel.get('ghi_chu_don', ''),
            },
        })
    return {'type': 'FeatureCollection', 'features': features}


def geojson_compact(parcels):
    """Thửa đã ghép (merge_parcels) → FeatureCollection chỉ gồm thuộc tính lớp tất cả tờ cần: tô màu, lọc, chú thích nổi, nhãn, mở thửa. Giá trị
    từng khóa như geojson (test giữ hai bên khớp) — thẻ thửa lấy đủ thuộc tính khi trang mở tờ đó. Dùng chung cho máy chủ giao diện
    (ui/api/routers/ban_do.py) và máy chủ trung tâm (trung_tam/ban_do.py)."""
    features = []
    for parcel in parcels:
        ring_points = parcel.get('wgs84')
        if not ring_points:
            continue
        features.append({'type': 'Feature', 'geometry': {'type': 'Polygon', 'coordinates': [[*ring_points, ring_points[0]]]}, 'properties': {
            'to': parcel['to'], 'so_thua': parcel['so_thua'] if parcel['so_thua'] is not None else '', 'ma_to_thua': parcel['ma_to_thua'],
            'trang_thai': parcel['trang_thai'], 'mau': parcel['mau'], 'tdp': parcel.get('tdp', ''),
            'chu': parcel['chu_xac_minh'] or parcel['chu_gd1'] or parcel['chu'] or '', 'loai_dat': parcel['ma_loai_dat'] or '',
            'dien_tich': parcel['dien_tich'] if parcel['dien_tich'] is not None else '', 'dien_tich_tinh': parcel['dien_tich_tinh'],
            'tam_lon': parcel['tam'][0], 'tam_lat': parcel['tam'][1], 'da_cap_nhat': parcel['da_cap_nhat'], 'cap_nhat_luc': parcel['cap_nhat_luc']}})
    return {'type': 'FeatureCollection', 'features': features}


# ---------------------------------------------------------------- nhãn tờ / bộ của trang (dùng chung hai máy chủ)
def set_name(sets, code):
    return sets['bo'].get(code, {}).get('ten', code or '')


def sheet_number_from_json(sheet):
    return int(sheet) if str(sheet).isdigit() else sheet


def two_level_sheet(sheet_json, sheet):
    """JSON tờ của bộ xã cũ mang số tờ 2 cấp (bản sao nông — JSON nhớ đệm giữ nguyên)."""
    return {**sheet_json, 'to': sheet_number_from_json(sheet)}


_FIELD_SURNAMES = ('nguyễn', 'trần', 'lê', 'phạm', 'vũ', 'đỗ', 'đặng', 'bùi', 'hoàng', 'ngô', 'dương', 'đinh', 'lý')
_FIELD_RE = re.compile(r'^(xứ đồng|đồng|xứ)\b', re.I)
_FIELD_PREFIX_RE = re.compile(r'^(xứ đồng|đồng|xứ)\b\s*', re.I)


def _is_field_name(value):
    """Giá trị thửa có phải tên xứ đồng không (quy tắc khảo sát 12/12/2026 trên 313 tờ Việt Yên):
    bắt đầu bằng 'xứ đồng' / 'đồng' / 'xứ' hoặc đúng 'giữa đồng'; loại tên người mở đầu bằng họ thường."""
    text = (value or '').strip()
    if not text:
        return False
    lowered = text.lower()
    if lowered.startswith(_FIELD_SURNAMES):
        return False
    return bool(_FIELD_RE.match(lowered)) or lowered == 'giữa đồng'


def _field_key(name):
    """Khóa gom tên xứ đồng: NFC, chữ thường, bỏ tiền tố 'xứ đồng' / 'đồng' / 'xứ', gộp khoảng trắng."""
    text = _FIELD_PREFIX_RE.sub('', unicodedata.normalize('NFC', name.strip().casefold()))
    return ' '.join(text.split())


def field_name_of_parcel(parcels):
    """Tên xứ đồng từ thửa của tờ đã xuất → [{'ten', 'tam', 'ranh'}] (ranh None: chưa có ranh đa giác).
    Tên lấy từ ghi_chu (tách ';'), chu, dia_chi của thửa — cùng quy tắc khảo sát 12/12/2026; gom theo khóa chuẩn hóa
    (hoa/thường + tiền tố, vd 'Đồng Thóc' / 'ĐỒNG THÓC' / 'Xứ đồng Bãi Cháy' / 'Đồng Bãi Cháy' là một); tên hiện là
    dạng viết thường gặp nhất trong nhóm; tam = tâm có trọng số diện tích của các thửa mang tên (WGS84 [kinh độ, vĩ độ]);
    sắp xếp theo khóa chuẩn hóa để thứ tự ổn định. Dùng khi tờ chưa có lớp xứ đồng từ bộ xuất (tờ xuất trước bản mới)."""
    groups = {}
    for parcel in parcels or []:
        center = parcel.get('tam')
        if not center:
            continue
        values = [part.strip() for part in (parcel.get('ghi_chu') or '').split(';') if part.strip()]
        for field in ('chu', 'dia_chi'):
            if (parcel.get(field) or '').strip():
                values.append(parcel[field].strip())
        area = parcel.get('dien_tich_tinh') or 0
        weight = area if isinstance(area, (int, float)) and area > 0 else 1.0
        for value in values:
            if not _is_field_name(value):
                continue
            field = _field_key(value)
            if not field:
                continue
            group = groups.setdefault(field, {'ten': Counter(), 'x': 0.0, 'y': 0.0, 'w': 0.0})
            group['ten'][value.strip()] += 1
            group['x'] += center[0] * weight
            group['y'] += center[1] * weight
            group['w'] += weight
    result = []
    for field, group in groups.items():
        name = sorted(group['ten'].items(), key=lambda item: (-item[1], item[0]))[0][0]
        result.append({'ten': name, 'tam': (round(group['x'] / group['w'], 7), round(group['y'] / group['w'], 7)), 'ranh': None})
    return sorted(result, key=lambda entry: _field_key(entry['ten']))


def sheet_label(sheet, sets, sheets_by_set, tdp, parcel_counts):
    """'81 (cả 2 bộ)' / '82 (chỉ Vũ Xá)' / '81' + ' · N thửa <TDP>' (V:1341–1347)."""
    present_codes = [set_code for set_code in sets['bo'] if sheet in sheets_by_set[set_code]]
    suffix = '' if len(sets['bo']) < 2 else f' (cả {len(present_codes)} bộ)' if len(present_codes) == len(sets['bo']) else f' (chỉ {", ".join(set_name(sets, set_code) for set_code in present_codes)})'
    return f'{sheet}{suffix}' + (f' · {parcel_counts.get(str(sheet), 0)} thửa {tdp}' if tdp else '')


def two_level_sheet_label(sheet, sources, tdp, parcel_counts):
    """'236 · Đan Hội 60' / '12 · Cẩm Lý' (tờ cũ cùng số) + ' · N thửa <TDP>'."""
    first_source = sources[0]
    return f'{sheet} · {first_source["xa_cu"]}' + ('' if first_source['to_cu'] == sheet else f' {first_source["to_cu"]}') + (f' · {parcel_counts.get(str(sheet), 0)} thửa {tdp}' if tdp else '')


def bounds_wgs84(parcels):
    """→ [[lat_min, lon_min], [lat_max, lon_max]] cho folium fit_bounds; None nếu không có thửa."""
    points = [point for parcel in parcels for point in parcel.get('wgs84', [])]
    if not points:
        return None
    lons = [point[0] for point in points]
    lats = [point[1] for point in points]
    return [[min(lats), min(lons)], [max(lats), max(lons)]]


# ---------------------------------------------------------------- file DGN của địa bàn: liệt kê, trạng thái, xóa, tiến độ đọc


def list_dgn(input_dir=None, map_directory=None, set_code=None):
    """
    Một bộ bản đồ (ma_bo, mặc định bộ chính; hoặc hai thư mục truyền thẳng cho test).
    → (danh sách file .dgn, danh sách tờ không rõ nguồn). Mỗi file: ten, kich_thuoc (byte), sua_luc (datetime), to (tờ đọc từ file,
    theo trường 'nguon' trong JSON tờ), parcel_status: 'Đã đọc' | 'Chưa đọc' | 'Cần đọc lại' (nội dung .dgn khác lúc đọc — so sha256 'sha_nguon'
    của tờ; tờ không ghi sha thì file .dgn mới hơn lần đọc) | 'Lỗi',
    doc_luc (chuỗi ISO lần đọc mới nhất), loi (danh sách thông báo lỗi của các tờ). Tờ không rõ nguồn: JSON tờ mà file nguồn không còn.
    """
    if input_dir is None or map_directory is None:
        dirs = _set_dir(set_code)
        input_dir, map_directory = input_dir or dirs['DGN'], map_directory or dirs['JSON']
    input_dir, map_directory = Path(input_dir), Path(map_directory)
    by_source = {}
    if map_directory.exists():
        for json_path in map_directory.glob('*.json'):
            try:
                sheet_json = json.loads(json_path.read_text(encoding='utf-8'))
            except (OSError, ValueError):
                continue
            by_source.setdefault(sheet_json.get('nguon') or '', []).append(
                {'to': json_path.stem, 'xuat_luc': sheet_json.get('xuat_luc') or '', 'loi': sheet_json.get('loi') or '', 'so_thua': (sheet_json.get('thong_ke') or {}).get('so_da_giac', 0),
                 'sha': sheet_json.get('sha_nguon') or ''})
    files = sorted(input_dir.glob('*.dgn'), key=lambda p: p.name.lower()) if input_dir.exists() else []
    from kho import to_ban_do as dgn_status                  # luật trạng thái dùng chung với máy chủ trung tâm
    from kho.drive_rest import file_sha256

    def _sha(file_path, modified_at):
        """sha256 của .dgn chỉ khi cần: tờ của nó có ghi sha_nguon (đọc từ 04/11/2026) và file sửa sau lần đọc — chép / kéo dữ liệu về
        máy đổi giờ sửa mà nội dung giữ nguyên, so sha thì vẫn "Đã đọc" (trước chỉ so giờ: 01/11/2026 kéo Cẩm Lý từ Drive về, cả bộ
        báo "Cần đọc lại"). Tờ đọc trước đó không có sha_nguon → so giờ như cũ."""
        sheets = by_source.get(file_path.name) or []
        if not any(sheet['sha'] for sheet in sheets):
            return None
        try:
            newer = modified_at > datetime.fromisoformat(max(sheet['xuat_luc'] for sheet in sheets))
        except ValueError:
            newer = True
        return file_sha256(file_path) if newer else None

    file_rows = []
    for file_path in files:
        stat_result = file_path.stat()
        modified_at = datetime.fromtimestamp(stat_result.st_mtime)
        file_rows.append((file_path.name, stat_result.st_size, modified_at, _sha(file_path, modified_at)))
    return dgn_status.sort_dgn(file_rows, by_source)


def delete_sheet(sheet, map_directory=None, set_code=None):
    """Xóa JSON và raw của một tờ trong một bộ. → số file đã xóa."""
    map_directory = Path(map_directory) if map_directory else _set_dir(set_code)['JSON']
    deleted = 0
    for candidate in (map_directory / f'{sheet}.json', map_directory / 'raw' / f'{sheet}.raw.json'):
        if candidate.exists():
            candidate.unlink()
            deleted += 1
    return deleted


def read_progress(log):
    """
    Đọc log của xuat_ban_do.py → {'giai_doan': 1|2|0, 'xong': i, 'tong': n, 'dong': dòng mô tả hiện tại, 'to_xong': [tờ đã dựng xong]}.
    Giai đoạn 1 đọc từng file qua MicroStation ("[i/n] [file] tờ X"), giai đoạn 2 dựng thửa ("  [i/n] tờ X (file): …").
    """
    stage, done, total, current_line, done_sheets = 0, 0, 0, '', []
    for line in (log or '').splitlines():
        text = line.strip()
        if text.startswith('GIAI ĐOẠN 1'):
            stage, done, total = 1, 0, 0
        elif text.startswith('GIAI ĐOẠN 2'):
            stage, done, total = 2, 0, 0
        elif text.startswith('[') and ']' in text:
            first, _, second = text[1:text.index(']')].partition('/')
            if first.isdigit() and second.isdigit():
                done, total, current_line = int(first), int(second), text
                if stage == 2 and '✗' not in text:
                    rest = text[text.index(']') + 1:].strip()
                    if rest.startswith('tờ '):
                        done_sheets.append(rest[3:].split(' ', 1)[0])
        elif text.startswith('XONG'):
            current_line = text
    if stage == 1 and done and ' — phiên ' not in current_line:
        done -= 1                       # tuần tự: dòng "[i/n]" in ra lúc bắt đầu file i → mới xong i-1; song song in khi xong (có "— phiên k")
    return {'giai_doan': stage, 'xong': done, 'tong': total, 'dong': current_line, 'to_xong': done_sheets}


# ---------------------------------------------------------------- thông báo khi đọc .dgn: pha, câu cho người dùng, kết quả, log gọn
# Đọc từ log của xuat_ban_do.py. Log giữ nguyên dòng gốc; chỉ phần hiện lên giao diện được viết lại thành câu thường.
READ_PHASES = (('doc', 'Đọc (MicroStation)'), ('dung', 'Dựng thửa'))
READ_FILE_RE = re.compile(r'^\[(\d+)/(\d+)\] \[(.+?)\] tờ (\S+)')                      # giai đoạn 1: "[i/n] [dc79.dgn] tờ 79 (ứng viên …)"
BUILD_SHEET_RE = re.compile(r'^(?:\[\d+/\d+\] )?tờ (\S+) \((.+?)\): level "[^"]*", (\d+) thửa, (\d+) có số thửa(?:.*?, (\d+) cảnh báo)?'
                        r'(?:.*?, tờ ghi (\d+) thửa(?: \(thiếu (\d+) số, (\d+) số mới, (\d+) không số, (\d+) trùng\))?)?')
BUILD_ERROR_RE = re.compile(r'^(?:\[\d+/\d+\] )?✗ tờ (\S+) \((.+?)\): (.+)$')
DONE_RE = re.compile(r'^XONG: (\d+)/(\d+) tờ')
ERROR_HINTS = (('không đoán được số tờ', 'đổi tên file cho có số tờ (dc79.dgn), hoặc tải lại riêng file đó và gõ ô Số tờ'),
             ('không có đoạn nào làm ranh', 'mở file trong MicroStation kiểm tra: file trống, chỉ có khung tờ, hoặc nhầm file'),
             ('MicroStation đang mở', ''),               # câu của doc_dgn.MicroStationAlreadyOpen đã nói cách đóng / Hủy / Task Manager
             ('không phải Windows', 'đọc ở máy Windows có MicroStation V8i (tờ đọc xong chép thư mục ban_do/<bộ>/ sang)'),
             ('thiếu thư viện pywin32', ''),
             ('MicroStation', 'kiểm MicroStation V8i trên máy này (mở tay được không, còn giấy phép không) rồi đọc lại'),
             ('Không có file .dgn', 'tải file .dgn lên bộ này trước'))


def _short_number(number):
    return f'{number:,}'.replace(',', '.')


def read_job(argv):
    """argv của việc Đọc bản đồ (runner.status()['argv']) → (mã bộ, [tên file .dgn] | None = mọi file của bộ)."""
    argv, set_code, file_names, index = list(argv), None, None, 0
    while index < len(argv):
        if argv[index] == '--bo' and index + 1 < len(argv):
            set_code, index = argv[index + 1], index + 2
        elif argv[index] == '--dgn':
            file_names, index = [], index + 1
            while index < len(argv) and not argv[index].startswith('--'):
                file_names.append(re.split(r'[\\/:]', argv[index])[-1])
                index += 1
        else:
            index += 1
    return set_code, file_names


def read_status(log):
    """Log lần đọc đang chạy → {'pha': 'doc'|'dung', 'dai_pha': '● Đọc (MicroStation) → ○ Dựng thửa', 'cau': câu nói đang làm gì,
    'ti_le': 0..1 khi đếm được (đọc file i/N, dựng tờ i/N) | None — pha không đếm được thì không vẽ thanh đứng 0 % hay đầy 100 %}."""
    from core.tien_trinh import status_symbol
    phase, sub_phase = 'doc', 'ms'
    for line in (log or '').splitlines():
        text = line.strip()
        if text.startswith('GIAI ĐOẠN 1'):
            phase, sub_phase = 'doc', 'ms'
        elif text.startswith('GIAI ĐOẠN 2'):
            phase, sub_phase = 'dung', ''
        elif text.startswith('XONG'):
            phase, sub_phase = 'dung', 'xong'
        elif 'khởi động MicroStation' in text:
            sub_phase = 'ms_mo'
        elif text.startswith('MicroStation đã mở file') or 'sẵn sàng (ustation' in text:
            sub_phase = 'quet'
    progress = read_progress(log)
    ratio = progress['xong'] / progress['tong'] if progress['tong'] and progress['giai_doan'] == {'doc': 1, 'dung': 2}.get(phase) else None
    if phase == 'doc':
        match = READ_FILE_RE.match(progress['dong']) if progress['giai_doan'] == 1 else None
        if match and ' — phiên ' in progress['dong']:         # song song: dòng "[i/n]" in lúc file xong
            message = f'MicroStation đang đọc {match[2]} file song song — xong {progress["xong"]}/{match[2]}'
        elif match and sub_phase != 'ms_mo':
            message = f'Đang đọc {match[3]} (tờ {match[4]}) — file {match[1]}/{match[2]}'
        else:
            message = 'Đang mở MicroStation ngầm (lần đầu mất khoảng 30 giây)…' + (f' rồi đọc {match[3]}' if match else '')
    elif sub_phase == 'xong':
        message, ratio = 'Dựng thửa xong, đang kết thúc…', None
    else:
        sheets = read_result(log)['to']
        message = ((f'Đang dựng thửa — xong {progress["xong"]}/{progress["tong"]} tờ' if progress['tong'] else 'Đang dựng thửa…')
               + (f' · tờ {sheets[-1]["to"]}: {_short_number(sheets[-1]["so_thua"])} thửa' if sheets else ''))
    shown = len(READ_PHASES) if sub_phase == 'xong' else [k for k, _ in READ_PHASES].index(phase)
    phase_bar = ' → '.join(f'{status_symbol("xong" if position < shown else "dang" if position == shown else "chua")} {label}' for position, (_, label) in enumerate(READ_PHASES))
    return {'pha': phase, 'dai_pha': phase_bar, 'cau': message, 'ti_le': ratio}


def _read_error(name, reason):
    return {'ten': name, 'ly_do': reason, 'goi_y': next((hint for needle, hint in ERROR_HINTS if needle in reason), '')}


def read_result(log):
    """Log lần đọc → {'to': [{'to', 'file', 'so_thua', 'co_so', 'canh_bao', 'tong_ghi', 'thieu', 'so_moi', 'khong_so', 'trung', 'loi'}]
    (tờ dựng xong, theo thứ tự xong; tong_ghi: "Tổng số thửa" ghi dưới khung tờ, None nếu tờ không ghi; thieu / so_moi / khong_so /
    trung: tách độ lệch so với tong_ghi — xuat_ban_do.number_deviation, None khi log không có), 'loi': [{'ten',
    'ly_do', 'goi_y'}] (file / tờ lỗi, dòng cuối traceback), 'ok', 'tong' (dòng XONG; None khi script chưa tới đó), 'huy': bool}."""
    from core.tien_trinh import PYTHON_ERROR_RE
    sheets, errors, ok, total, cancelled = [], [], None, None, False
    stage, current_file, current_sheet, traceback = 0, '', '', False
    for line in (log or '').splitlines():
        text = line.strip()
        if text.startswith('GIAI ĐOẠN 1'):
            stage = 1
        elif text.startswith('GIAI ĐOẠN 2'):
            stage = 2
        elif match := DONE_RE.match(text):
            ok, total = int(match[1]), int(match[2])
        elif text == '--- đã dừng theo yêu cầu ---':
            cancelled = True
        elif text.startswith('Không có file .dgn'):
            errors.append(_read_error('Đọc bản đồ', text))
        elif text.startswith('✗ Máy này'):                 # doc_dgn.can_read: lỗi chung của lượt đọc, không gắn vào file nào
            errors.append(_read_error('Đọc bản đồ', text[2:]))
        elif text.startswith('Traceback'):
            traceback = True
        elif traceback and PYTHON_ERROR_RE.match(text):
            from core import thong_bao
            errors.append(_read_error('Lỗi chương trình', thong_bao.message_from_text(text)))   # bỏ tên lớp lỗi Python (03/11/2026)
        elif stage == 1 and (match := READ_FILE_RE.match(text)):
            current_file, current_sheet = match[3], match[4]
        elif stage == 2 and (match := BUILD_SHEET_RE.match(text)):
            sheets.append({'to': match[1], 'file': match[2], 'so_thua': int(match[3]), 'co_so': int(match[4]), 'canh_bao': int(match[5] or 0),
                       'tong_ghi': int(match[6]) if match[6] else None,
                       **{field: int(match[index]) if match[index] else None for index, field in enumerate(('thieu', 'so_moi', 'khong_so', 'trung'), 7)}, 'loi': ''})
            if '✗' in text:                                # dựng lại tuần tự: lỗi in cùng dòng
                sheets[-1]['loi'] = text.split('✗', 1)[1].strip()
                errors.append(_read_error(f'Tờ {match[1]} ({match[2]})', sheets[-1]['loi']))
        elif stage == 2 and (match := BUILD_ERROR_RE.match(text)):
            errors.append(_read_error(f'Tờ {match[1]} ({match[2]})', match[3]))
        elif text.startswith('✗ '):
            if stage == 2 and sheets:
                sheets[-1]['loi'] = text[2:]
                name = f'Tờ {sheets[-1]["to"]} ({sheets[-1]["file"]})'
            elif current_file:
                name = current_file + (f' (tờ {current_sheet})' if current_sheet not in ('', 'None') else '')
            else:
                name = 'Đọc bản đồ'
            errors.append(_read_error(name, text[2:]))
    return {'to': sheets, 'loi': errors, 'ok': ok, 'tong': total, 'huy': cancelled}


def result_summary(result, exit_code):
    """Kết quả read_result + mã thoát → (câu một dòng, mức 'success'|'warning'|'error') cho khung kết quả và thông báo nổi."""
    sheets, error_count = result['to'], len(result['loi'])
    parcel_text = (f'{_short_number(sum(sheet["so_thua"] for sheet in sheets))} thửa ({_short_number(sum(sheet["co_so"] for sheet in sheets))} có số)'
            + (f', {_short_number(sum(sheet["canh_bao"] for sheet in sheets))} cảnh báo' if any(sheet['canh_bao'] for sheet in sheets) else ''))
    total = result['tong'] if result['tong'] is not None else len(sheets)
    if result['huy']:
        message = 'Đã hủy' + (f' — {len(sheets)} tờ dựng xong trước đó vẫn giữ' if sheets else '')
    elif not sheets:
        message = 'Không đọc được tờ nào' + (' — xem Log' if exit_code and not error_count else '')
    elif len(sheets) == 1 and total == 1:
        message = f'Đọc xong tờ {sheets[0]["to"]}: {parcel_text}'
    else:
        message = f'Đọc xong {len(sheets)}/{total} tờ: {parcel_text}'
    if error_count:
        message += f' · {error_count} lỗi (xem bên dưới)'
    level = 'error' if not sheets and not result['huy'] else 'warning' if error_count or exit_code or result['huy'] else 'success'
    return message, level


def compact_log(log):
    """Log lần đọc chỉ còn dòng mốc và dòng lỗi / cảnh báo: GIAI ĐOẠN, [i/n], ✗ / ⚠, XONG, khởi động MicroStation,
    traceback, dòng kết thúc — bỏ dòng chi tiết (đã quét N phần tử, phiên MicroStation, bỏ qua phần tử lỗi…)."""
    from core.tien_trinh import PYTHON_ERROR_RE
    out = []
    for line in (log or '').splitlines():
        text = line.strip()
        if (text.startswith(('GIAI ĐOẠN', 'XONG', '---', 'Traceback', 'Không có file')) or re.match(r'\[\d+/\d+\]', text) or '✗' in text
                or '⚠' in text or 'khởi động MicroStation' in text
                or PYTHON_ERROR_RE.match(text)):
            out.append(line)
    return '\n'.join(out)
