"""Trang Quản trị địa bàn — phần thuần Python (12/11/2026; không vào gói phát hành — dong_goi.QUAN_TRI): số liệu từng địa bàn cho bảng Các địa
bàn, cất địa bàn không làm nữa, ghi chú về tờ bản đồ của bảng thôn, bản ghi riêng của tỉnh / thành phố (tinh.json — tỉnh chưa có xã), bảng
thôn của một xã bất kỳ trên máy (mục Thôn / TDP làm trên mọi xã). Lệnh HTTP ở ui/api/routers/quan_tri_dia_ban.py.
"""

import json
import os
import unicodedata
from datetime import datetime
from pathlib import Path

import config
import da_lam
from core import paths

ARCHIVE_DIR = '_cu_'        # data/_cu_/<tỉnh>/<xã>_<ngày giờ>/ — thư mục cấp tỉnh bắt đầu bằng '_' nên config.list_localities bỏ qua


def locality_stats(root, locality):
    """Khai báo + khối lượng của một địa bàn TRÊN MÁY (bảng Các địa bàn): số thôn trong thon.json, số tờ bản đồ đã gán cho thôn, số hồ
    sơ quét (thư mục <Mã>/ trong dau_vao/ho_so_quet/<đơn vị>/), số phiên trong dot/, mã xã, file danh sách đã làm, đã có bảng quy đổi tờ /
    địa chỉ 2 cấp chưa, các xã cũ của địa chỉ 2 cấp (hộp Sửa xã).
    Địa bàn chưa có thư mục trên máy → các số bằng 0, 'tren_may' False."""
    paths_map = config.paths(root, locality)
    records_dir, sessions_dir = paths_map['INPUT_DOSSIER'], paths_map['BATCH_DIR']
    record_count = sum(sum(1 for sub in entry.iterdir() if sub.is_dir()) for entry in records_dir.iterdir() if entry.is_dir() and not entry.name.startswith('_')) if records_dir.is_dir() else 0
    declaration = da_lam.read_declare_report(paths_map['LOCALITY_PATH'])
    address = config.two_level_address(locality, paths_map['LOCALITY_PATH']) or {}
    return {'so_thon': len(config.read_villages(paths_map['VILLAGE_PATH'])), 'so_ho_so': record_count,
            'so_to': len({sheet for sheets in config.read_sheet_villages(paths_map['VILLAGE_PATH']).values() for sheet in sheets}),
            'so_phien': sum(1 for entry in sessions_dir.iterdir() if entry.is_dir()) if sessions_dir.is_dir() else 0,
            'ma_xa': config.read_commune_code(paths_map['LOCALITY_PATH'], locality), 'da_lam': (declaration or {}).get('file') or '',
            'quy_doi_to': bool(config.convert_sheet(locality, paths_map['LOCALITY_PATH'])),
            'dia_chi_2_cap': bool(address), 'xa_cu': list(address.get('xa_cu') or []), 'tren_may': paths_map['LOCALITY_DIR'].is_dir()}


def archive_locality(root, locality, when=None):
    """Cất địa bàn không làm nữa: ĐỔI TÊN thư mục data/<tỉnh>/<xã> thành data/_cu_/<tỉnh>/<xã>_<YYYYMMDD_HHMMSS> — không xóa gì (quy ước
    29/10/2026), muốn dùng lại thì đổi tên về chỗ cũ. → đường dẫn mới. Chưa có thư mục → FileNotFoundError; thư mục / file đang mở ở
    chương trình khác (Windows) → OSError, chưa đổi gì."""
    province, commune = config._split_locality(locality)
    source = Path(root) / 'data' / province / commune
    if not source.is_dir():
        raise FileNotFoundError(f'chưa có thư mục data/{province}/{commune}')
    dest = Path(root) / 'data' / ARCHIVE_DIR / province / f'{commune}_{(when or datetime.now()):%Y%m%d_%H%M%S}'
    dest.parent.mkdir(parents=True, exist_ok=True)
    os.rename(source, dest)
    return dest


def sheet_notes(sheets_by_hamlet, read_sheets, hamlet_word='thôn'):
    """Ghi chú về tờ bản đồ của bảng thôn (không chặn Lưu): tờ gán cho từ hai thôn trở lên (tờ chung — thửa của tờ tính cho mọi thôn có
    tờ đó) và tờ đã đọc bản đồ (mục Bộ bản đồ) mà chưa gán cho thôn nào (thửa của tờ không về thôn nào). sheets_by_hamlet {thôn: [tờ]}, read_sheets [tờ]."""
    by_sheet = {}
    for hamlet, sheets in sheets_by_hamlet.items():
        for sheet in sheets:
            by_sheet.setdefault(config.normalize_sheet(sheet), []).append(hamlet)
    shared = {sheet: sheets for sheet, sheets in by_sheet.items() if len(sheets) > 1}
    unassigned = [sheet for sheet in dict.fromkeys([config.normalize_sheet(raw) for raw in read_sheets]) if sheet and sheet not in by_sheet]
    notes = []
    if shared:
        sorted_sheets = sorted(shared, key=lambda sheet: (not sheet.isdigit(), int(sheet) if sheet.isdigit() else 0, sheet))
        notes.append(f'{len(shared)} tờ gán cho nhiều {hamlet_word} (thửa của tờ tính cho mọi {hamlet_word} có tờ đó): '
                   + '; '.join(f'{sheet} ({", ".join(shared[sheet])})' for sheet in sorted_sheets))
    if unassigned:
        notes.append(f'{len(unassigned)} tờ đã đọc bản đồ chưa gán {hamlet_word} nào (thửa của tờ không về {hamlet_word} nào): {config.sheet_range_string(unassigned)}')
    return notes


# ---------------------------------------------------------------- mục Tờ bản đồ (13/11/2026): bảng nhìn từ phía TỜ, ngược với bảng thôn
def _sheet_key(sheet):
    return (not str(sheet).isdigit(), int(sheet) if str(sheet).isdigit() else 0, str(sheet))


def sheet_sources(conversion_table, sheet):
    """Tờ BĐĐC `sheet` là tờ nào ghi trên GCN cũ theo bảng quy đổi tờ của địa bàn (chiều ngược của validate.sheet_parcel_bddc) → ['Vũ Xá 1'] (bảng
    theo xã cũ: tên xã cũ + số tờ cũ) hoặc ['1'] (một bảng chung). Chỉ tính khoảng có số cộng khác 0 — khoảng giữ nguyên số không phải
    là quy đổi. Không có bảng / tờ không phải số / ngoài mọi khoảng → []."""
    if not conversion_table or not str(sheet).isdigit():
        return []
    number, result = int(sheet), []
    for entry in conversion_table.get('xa_cu') or conversion_table.get('mac_dinh') or []:
        offset = int(entry.get('cong') or 0)
        if offset and int(entry['to_tu']) <= number - offset <= int(entry['to_den']):
            result.append(f'{entry["ten"]} {number - offset}' if entry.get('ten') else str(number - offset))
    return result


def sheet_table(sheets_by_hamlet, sheets_by_set, conversion_table):
    """Bảng tờ bản đồ của địa bàn: mỗi tờ một dòng {'to', 'thon' [thôn có tờ — theo thứ tự thôn], 'bo' [tên bộ bản đồ đã đọc tờ — rỗng =
    chưa đọc], 'tu' [nguon_to]}, xếp theo số tờ. Tờ = mọi tờ đã đọc bản đồ + mọi tờ đã gán cho thôn.
    sheets_by_hamlet {thôn: [tờ]} (config.read_sheet_villages), sheets_by_set {tên bộ: [tờ]}."""
    by_sheet, by_set = {}, {}
    for hamlet, sheets in sheets_by_hamlet.items():
        for sheet in sheets:
            by_sheet.setdefault(config.normalize_sheet(sheet), []).append(hamlet)
    for set_name, sheets in sheets_by_set.items():
        for sheet in sheets:
            by_set.setdefault(config.normalize_sheet(sheet), []).append(set_name)
    return [{'to': sheet, 'thon': by_sheet.get(sheet, []), 'bo': by_set.get(sheet, []), 'tu': sheet_sources(conversion_table, sheet)}
            for sheet in sorted({*by_sheet, *by_set} - {''}, key=_sheet_key)]


def hamlet_sheets_from_table(rows, hamlets, hamlet_word='thôn'):
    """Bảng tờ người sửa [(tờ hoặc dãy "234-236", [thôn])] → ({thôn: [tờ xếp theo số]} để ghi thon.json "to_ban_do", [câu lỗi]). Thôn phải
    có trong hamlets (so theo config.normalize_tdp); một tờ khai ở hai dòng thì gộp thôn của cả hai. Có lỗi → dict rỗng."""
    by_key, errors, by_hamlet = {config.normalize_tdp(hamlet): hamlet for hamlet in hamlets}, [], {}
    for sheet, row_hamlets in rows:
        try:
            sheets = config.read_sheet_range([sheet])
        except ValueError as err:
            errors.append(f'Tờ "{sheet}": {err}')
            continue
        for raw_name in row_hamlets:
            hamlet_name = by_key.get(config.normalize_tdp(config.unit_name(str(raw_name))))
            if hamlet_name is None:
                errors.append(f'Tờ {sheet}: không có {hamlet_word} "{raw_name}" trong danh sách {hamlet_word}')
                continue
            for sheet_number in sheets:
                by_hamlet.setdefault(hamlet_name, set()).add(sheet_number)
    return ({} if errors else {hamlet: sorted(by_hamlet[hamlet], key=_sheet_key) for hamlet in hamlets if hamlet in by_hamlet}), errors


# ---------------------------------------------------------------- mục Tỉnh / thành phố (13/11/2026)
def rename_province(root, localities, name, level):
    """Đặt tên có dấu `name` và chữ cấp `level` ('Tỉnh' / 'Thành phố'; '' = không đụng tới) của một tỉnh cho MỌI xã của tỉnh đó trong
    localities ['bac_ninh/cam_ly', …] — tỉnh không có file riêng: tên nằm ở dia_ban.json "ten"[0] của từng xã (config.save_name, tên xã giữ
    như đang hiện), chữ cấp là chữ đầu 'tinh_moi' trong cấu hình địa chỉ 2 cấp của từng xã (config.province_level_name). 'tinh_moi' (in trên báo cáo, đơn)
    ghi lại thành "<cấp> <tên>" (14/11/2026 — trước giữ phần tên riêng, sửa ở khối Địa chỉ 2 cấp nay đã bỏ); xã chưa có cấu hình địa chỉ 2
    cấp thì không có chỗ ghi cấp → bỏ qua.
    Chỉ ghi file của xã có đổi. → {'rename': [địa bàn], 'doi_cap': [địa bàn]}. Tên rỗng / cấp lạ → ValueError, chưa ghi gì."""
    name = config.unit_name(name)
    if not name:
        raise ValueError('Tên tỉnh / thành phố không được để trống')
    if level and level not in config.PROVINCE_LEVEL:
        raise ValueError(f'Cấp phải là một trong: {", ".join(config.PROVINCE_LEVEL)}')
    result = {'doi_ten': [], 'doi_cap': []}
    for locality in localities:
        locality_file = config.paths(root, locality)['LOCALITY_PATH']
        old_province, commune_name = config.accented_name(locality, root=root)
        if old_province != name:
            config.save_name(name, commune_name, locality_file)
            result['doi_ten'].append(locality)
        address = config.two_level_address(locality, locality_file) or {}
        old_level = config._first_level(address.get('tinh_moi'), config.PROVINCE_LEVEL)
        new_province = f'{level or old_level} {name}'
        if old_level and ' '.join(config.nfc(address['tinh_moi']).split()) != new_province:
            config.save_two_level_address({**{key: address[key] for key in ('xa_moi', 'xa_cu', 'thon_doi') if key in address}, 'tinh_moi': new_province}, locality_file)
            if level and level != old_level:
                result['doi_cap'].append(locality)
    return result


# Bản ghi riêng của tỉnh (13/11/2026, người dùng: mục Tỉnh / thành phố "dùng để thêm tỉnh / thành phố", chọn "Thêm tỉnh, bỏ Thêm xã ở
# dòng"): tỉnh thêm trước khi có xã nào cần chỗ nhớ tên có dấu + chữ cấp → data/<mã tỉnh>/tinh.json {"ten", "cap"}, đi theo thư mục tỉnh
# như dia_ban.json đi theo thư mục xã. Tỉnh đã có xã: tên trong file này là tên chuẩn của tỉnh (xã nào ghi khác thì mục Tỉnh nhắc thống
# nhất), cấp trong file là cấp của tỉnh khi chưa xã nào khai Địa chỉ 2 cấp.
PROVINCE_FILE = 'tinh.json'


def province_path(root, code):
    return Path(root) / 'data' / code / PROVINCE_FILE


def read_province(root, code):
    """Bản ghi riêng của tỉnh `code` → {'ten', 'cap'} (tên NFC gọn, cấp '' khi không phải Tỉnh / Thành phố); chưa có file, file hỏng hay
    sai dạng → {} (lệnh ghi đọc qua cau_hinh.doc_json để file hỏng ra 422)."""
    try:
        data = json.loads(province_path(root, code).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict):
        return {}
    name = config.unit_name(data['ten']) if isinstance(data.get('ten'), str) else ''
    return {'ten': name, 'cap': data.get('cap') if data.get('cap') in config.PROVINCE_LEVEL else ''}


def own_province_codes(root):
    """Mã các tỉnh có bản ghi riêng (data/<mã>/tinh.json) — kể cả tỉnh chưa có xã nào — theo tên thư mục; bỏ thư mục hệ thống và thư
    mục bắt đầu bằng '_' (như config.list_localities)."""
    data_dir = Path(root) / 'data'
    if not data_dir.is_dir():
        return []
    return [entry.name for entry in sorted(data_dir.iterdir()) if entry.is_dir() and not entry.name.startswith('_')
            and entry.name not in config._NON_LOCALITY_NAMES and (entry / PROVINCE_FILE).is_file()]


def write_province(root, code, name, level):
    """Ghi tinh.json của tỉnh `code` (tạo thư mục data/<code>/ nếu chưa có) qua file tạm rồi thay — không để lại file ghi dở."""
    province_file = province_path(root, code)
    province_file.parent.mkdir(parents=True, exist_ok=True)
    temp = province_file.with_name(f'.{PROVINCE_FILE}.tam')
    temp.write_text(json.dumps({'ten': name, 'cap': level}, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    os.replace(temp, province_file)


def create_province(root, name, level, existing_codes):
    """Thêm tỉnh / thành phố chưa có xã: mã thư mục = config.normalize_name(tên) như lúc thêm địa bàn, ghi data/<mã>/tinh.json. → mã.
    Tên rỗng, cấp không phải Tỉnh / Thành phố, mã trùng thư mục hệ thống hay trùng tỉnh đã có (existing_codes — mã các tỉnh đang có) → ValueError,
    chưa ghi gì."""
    name = config.unit_name(name)
    if not name:
        raise ValueError('Gõ tên tỉnh / thành phố')
    if level not in config.PROVINCE_LEVEL:
        raise ValueError(f'Cấp phải là một trong: {", ".join(config.PROVINCE_LEVEL)}')
    code = config.normalize_name(name)
    if not code:
        raise ValueError('Tên tỉnh / thành phố phải có chữ hoặc số')
    if code in config._NON_LOCALITY_NAMES:
        raise ValueError(f'Tên tỉnh "{name}" trùng thư mục hệ thống của chương trình — đặt tên khác')
    if code in existing_codes:
        raise ValueError(f'Đã có tỉnh / thành phố "{name}" trong danh sách')
    write_province(root, code, name, level)
    return code


# ---------------------------------------------------------------- mục Thôn / TDP trên mọi xã (13/11/2026)
# Người dùng: trang quản trị chung cho mọi địa bàn → bảng thôn của MỌI xã, hộp Thêm thôn chọn xã. core.paths đọc theo địa bàn ĐANG LÀM
# (biến của cả tiến trình); ở đây là cùng phép tính cho địa bàn bất kỳ theo bộ đường dẫn locality_paths = config.paths(root, địa bàn), chỉ đọc
# file trên máy.
def hamlet_record_count(locality_paths, hamlet_name):
    """Số hồ sơ (thư mục <Mã>/) trong dau_vao/ho_so_quet/<thôn>/ của địa bàn locality_paths — như paths.hamlet_record_count; tên sai / chưa có → 0."""
    if config.unit_error(hamlet_name):
        return 0
    records_dir = config.ocr_source_folder(hamlet_name, input_dossier=locality_paths['INPUT_DOSSIER'])
    return sum(1 for entry in records_dir.iterdir() if entry.is_dir()) if records_dir.is_dir() else 0


def read_sheets(locality_paths):
    """Mọi số tờ đã đọc bản đồ (mọi bộ) của địa bàn locality_paths, tăng dần theo số — như paths.list_locality_sheets ở chế độ máy."""
    sheets = set()
    for map_set in config.read_map_set(map_dir=locality_paths['MAP_DIR'])['bo']:
        json_dir = config.map_set_folder(map_set, input_map=locality_paths['INPUT_MAP'], map_dir=locality_paths['MAP_DIR'])['JSON']
        if json_dir.is_dir():
            sheets |= {entry.stem for entry in json_dir.glob('*.json')}
    return paths.sort_sheets(sheets)


def step1_tdps(locality_paths):
    """TDP của các phiên Bước 1 trên máy của địa bàn locality_paths (dot/<phiên>/ đã có bảng phân loại), phiên chạy Bước 1 gần nhất trước, mỗi tên
    một lần (config.normalize_tdp) — như các khóa của paths.list_tdp."""
    sessions_dir, found = locality_paths['BATCH_DIR'], []
    for entry in (sessions_dir.iterdir() if sessions_dir and sessions_dir.is_dir() else []):
        if not entry.is_dir():
            continue
        session_paths = config.batch_folder(entry.name, sessions_dir)
        classification_file = session_paths['CLASSIFICATION'] / config.CLASSIFICATION_FILE
        tdp_name = paths.batch_tdp(session_paths)[0] if classification_file.exists() else ''
        if tdp_name:
            found.append((classification_file.stat().st_mtime, tdp_name))
    result, seen = [], set()
    for _, found_name in sorted(found, key=lambda item: item[0], reverse=True):
        if config.normalize_tdp(found_name) not in seen:
            seen.add(config.normalize_tdp(found_name))
            result.append(found_name)
    return result


def hamlet_suggestions(locality_paths, locality, hamlets):
    """Tên gợi ý cho hộp thêm thôn của địa bàn locality_paths — như paths.hamlet_suggestions: thư mục con của dau_vao/ho_so_quet/ đã chứa thư mục hồ sơ và TDP
    của các phiên Bước 1, bỏ tên đã có trong hamlets, tên trùng thư mục xã (thư mục cả xã), thư mục bắt đầu bằng '_' và tên không dùng được
    làm đơn vị OCR."""
    records_base, commune_code = locality_paths['INPUT_DOSSIER'], locality.split('/')[-1]
    candidates = [entry.name for entry in sorted(records_base.iterdir()) if entry.is_dir() and not entry.name.startswith('_')
           and any(child.is_dir() for child in entry.iterdir())] if records_base.is_dir() else []
    seen, result = {config.normalize_tdp(candidate) for candidate in hamlets}, []
    for candidate in candidates + step1_tdps(locality_paths):
        candidate = config.unit_name(candidate)
        if candidate and not config.unit_error(candidate) and config.normalize_name(candidate) != commune_code and config.normalize_tdp(candidate) not in seen:
            seen.add(config.normalize_tdp(candidate))
            result.append(candidate)
    return result


# ---------------------------------------------------------------- phần kiểm thuần dùng chung hai máy chủ (16/11/2026)
# Giao diện trên máy (ui/api/routers/quan_tri_dia_ban.py — file trên máy) và bản web (trung_tam/routers/quan_tri_dia_ban.py — CSDL máy
# chủ trung tâm) kiểm tên và bảng thôn bằng cùng các hàm dưới: cùng quy tắc, cùng câu báo.
NAME_CHARS = ' .,-()'
INVALID_NAME_MESSAGE = 'Tên tỉnh / phường chỉ gồm chữ, số, dấu cách và . , - ( )'


def typed_name(raw_name):
    """Tên tỉnh / phường gõ → (tên NFC gọn dấu cách, hợp lệ?): chỉ chữ (có dấu), số và ' . , - ( )' (tên thành tên thư mục trên Drive
    và nằm trong yêu cầu gửi quản trị)."""
    name = ' '.join(unicodedata.normalize('NFC', raw_name or '').split())
    return name, all(char.isalnum() or char in NAME_CHARS for char in name)


def rename_pairs(address_config):
    """Các cặp (thôn cũ, thôn mới) của "thon_doi" trong Địa chỉ 2 cấp (thôn cũ tách về nhiều thôn mới → mỗi thôn mới một cặp)."""
    return [(old, new_hamlet) for old, new_value in (address_config.get('thon_doi') or {}).items() for new_hamlet in ([new_value] if isinstance(new_value, str) else new_value)]


def new_hamlet_renames(body, existing_hamlets, address_config):
    """"thon_doi" mới theo bảng thôn đang gửi (14/11/2026, người dùng: "phần thôn cũ cho vào thôn" — ô Tên thôn cũ trong địa chỉ của hộp
    Sửa thôn): mỗi dòng gửi 'ten_cu' thì các thôn cũ đó → thôn của dòng (đổi tên thôn thì đi theo tên mới, bỏ thôn thì bỏ theo); cặp trỏ
    vào thôn không có trong danh sách thôn đang có (existing_hamlets — không hiện được trên bảng) giữ nguyên. → (thon_doi mới | None khi không dòng nào
    gửi 'ten_cu' hoặc không đổi gì, lỗi [câu]). Xã chưa khai Địa chỉ 2 cấp mà có tên cũ → lỗi (chưa có xã / tỉnh mới để ghi)."""
    if not any(row.ten_cu is not None for row in body.dong):
        return None, []
    existing = {config.normalize_tdp(hamlet_name) for hamlet_name in existing_hamlets}
    pairs = [(old, new_hamlet) for old, new_hamlet in rename_pairs(address_config) if config.normalize_tdp(new_hamlet) not in existing]
    for row in body.dong:
        hamlet_name = config.unit_name(row.ten or '')
        if hamlet_name:
            pairs += [(config.unit_name(old), hamlet_name) for old in row.ten_cu or [] if config.unit_name(old)]
    key_set = lambda items: {(config.normalize_tdp(old), config.normalize_tdp(new_hamlet)) for old, new_hamlet in items}      # noqa: E731
    if key_set(pairs) == key_set(rename_pairs(address_config)):
        return None, []
    if not address_config:
        return None, ['Tên thôn cũ trong địa chỉ: xã chưa khai Địa chỉ 2 cấp — chọn Cấp xã trong hộp Sửa ở mục Xã / phường trước.']
    renamed = {}
    for old, new_hamlet in pairs:
        renamed.setdefault(old, []).append(new_hamlet)
    return renamed, []


def validate_hamlets(body, hamlets, record_counter, resolve_suggestion, hamlet_word='thôn'):
    """→ (tên, {tên: [tờ]}, lỗi [câu], trùng [tên], cảnh báo [câu], thôn cũ {tên: {thôn cũ: [tờ]}} | None) theo đúng câu của ui/app.py
    _hop_sua_thon (01 mục 4.2). Thôn cũ None khi không dòng nào gửi 'old_village' (giữ phần đang có). hamlets, record_counter: thôn đang có và hàm
    đếm hồ sơ của địa bàn của bảng — cảnh báo bỏ / đổi tên thôn đã có hồ sơ. resolve_suggestion(tên): tên trong `body.them` phải là một gợi ý của
    máy chủ → tên máy chủ giữ (lạ thì hàm đó tự báo lỗi). `body`: .dong [.ten, .to_ban_do, .old_village [.ten, .to] | None, .ten_cu], .them."""
    names, sheets_by_name, sheet_errors, old_by_name = [], {}, [], {}
    has_old = any(row.old_village is not None for row in body.dong)
    for row in body.dong:
        if not (row.ten or '').strip():
            continue
        name = config.unit_name(row.ten)
        names.append(name)
        try:
            sheets_by_name[name] = config.read_sheet_range(list(row.to_ban_do))
        except ValueError as err:
            sheet_errors.append(f'"{name}" — Tờ bản đồ: {err}')
        for old_row in row.old_village or []:
            old_name = config.unit_name(old_row.ten)
            if not old_name:
                if old_row.to:
                    sheet_errors.append(f'"{name}" — Thôn cũ: có tờ mà chưa có tên thôn cũ')
                continue
            try:
                old_by_name.setdefault(name, {})[old_name] = config.read_sheet_range(list(old_row.to))
            except ValueError as err:
                sheet_errors.append(f'"{name}" — Thôn cũ "{old_name}": {err}')
    for candidate in body.them:
        names.append(resolve_suggestion(candidate))
    errors = [f'"{name}": {err}' for name in names if (err := config.unit_error(name))] + sheet_errors
    remaining_keys = {config.normalize_tdp(name) for name in names}
    duplicates = list(dict.fromkeys([name for index, name in enumerate(names) if config.normalize_tdp(name) in {config.normalize_tdp(candidate) for candidate in names[:index]}]))
    warnings = (['Trùng tên (chỉ giữ một): ' + ', '.join(duplicates)] if duplicates else [])
    for name in hamlets:
        record_count = record_counter(name)
        if config.normalize_tdp(name) not in remaining_keys and record_count:
            warnings.append(f'Bỏ / đổi tên "{name}": {record_count} hồ sơ trong `dau_vao/ho_so_quet/{name}/` và phiên OCR của {hamlet_word} vẫn giữ nguyên, chỉ không '
                            'còn trong ô Thôn / TDP.')
    return names, sheets_by_name, errors, duplicates, warnings, (old_by_name if has_old else None)


def commune_address_config(current_config, name, province_name, level, old_communes, own_province_level, other_province_level):
    """Địa chỉ 2 cấp ghi kèm hộp Sửa xã (14/11/2026, người dùng: "phần xã cũ cho vào xã") → cấu hình để ghi, hoặc None khi xã chưa khai và
    hộp không chọn cấp (không có gì để ghi). current_config: cấu hình đang có ({} = chưa khai); name / province_name: tên xã trong hộp, tên chuẩn của tỉnh; level:
    cấp xã gõ ('' = giữ cấp đang khai); old_communes: các xã cũ (None = giữ). Tên xã mới = tên kèm chữ cấp; tỉnh mới = tên tỉnh kèm cấp của tỉnh
    (bản ghi riêng của tỉnh > cấp đang khai của xã > cấp tỉnh theo xã khác cùng tỉnh); thôn cũ → thôn mới giữ nguyên (khai ở mục Thôn /
    TDP). Thiếu / sai cấp → ValueError (câu cho người dùng, ô commune_level_name)."""
    level = (level or '').strip()
    if level and level not in config.COMMUNE_LEVEL:
        raise ValueError(f'Cấp xã phải là một trong: {", ".join(config.COMMUNE_LEVEL)}')
    level = level or config._first_level(current_config.get('xa_moi'), config.COMMUNE_LEVEL)
    old_communes = (current_config.get('xa_cu') or []) if old_communes is None else old_communes
    if not level:
        if old_communes:
            raise ValueError('Chọn cấp xã (Xã / Phường / Đặc khu) trước khi khai các xã cũ.')
        return None
    province_level = own_province_level or config._first_level(current_config.get('tinh_moi'), config.PROVINCE_LEVEL) or other_province_level
    if not province_level:
        raise ValueError('Tỉnh / thành phố của xã chưa có cấp — chọn cấp ở mục Tỉnh / thành phố (nút Sửa) trước.')
    commune_name = name if config._first_level(name, config.COMMUNE_LEVEL) == level else f'{level} {name}'      # tên gõ kèm chữ cấp ("Phường P") thì không lặp
    return {'xa_moi': commune_name, 'tinh_moi': f'{province_level} {province_name}', 'xa_cu': old_communes, 'thon_doi': current_config.get('thon_doi') or {}}
