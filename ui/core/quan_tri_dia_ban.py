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

ARCHIVE_DIR = '_cu_'        # data/_cu_/<tỉnh>/<xã>_<ngày giờ>/ — thư mục cấp tỉnh bắt đầu bằng '_' nên config.liet_ke_dia_ban bỏ qua


def so_lieu(root, dia_ban):
    """Khai báo + khối lượng của một địa bàn TRÊN MÁY (bảng Các địa bàn): số thôn trong thon.json, số tờ bản đồ đã gán cho thôn, số hồ
    sơ quét (thư mục <Mã>/ trong dau_vao/ho_so_quet/<đơn vị>/), số phiên trong dot/, mã xã, file danh sách đã làm, đã có bảng quy đổi tờ /
    địa chỉ 2 cấp chưa, các xã cũ của địa chỉ 2 cấp (hộp Sửa xã).
    Địa bàn chưa có thư mục trên máy → các số bằng 0, 'tren_may' False."""
    paths_map = config.duong_dan(root, dia_ban)
    records_dir, sessions_dir = paths_map['INPUT_HO_SO'], paths_map['DOT_DIR']
    record_count = sum(sum(1 for sub in entry.iterdir() if sub.is_dir()) for entry in records_dir.iterdir() if entry.is_dir() and not entry.name.startswith('_')) if records_dir.is_dir() else 0
    declaration = da_lam.doc_khai_bao(paths_map['DIA_BAN_PATH'])
    address = config.dia_chi_2_cap(dia_ban, paths_map['DIA_BAN_PATH']) or {}
    return {'so_thon': len(config.doc_thon(paths_map['THON_PATH'])), 'so_ho_so': record_count,
            'so_to': len({sheet for sheets in config.doc_to_thon(paths_map['THON_PATH']).values() for sheet in sheets}),
            'so_phien': sum(1 for entry in sessions_dir.iterdir() if entry.is_dir()) if sessions_dir.is_dir() else 0,
            'ma_xa': config.doc_ma_xa(paths_map['DIA_BAN_PATH'], dia_ban), 'da_lam': (declaration or {}).get('file') or '',
            'quy_doi_to': bool(config.quy_doi_to(dia_ban, paths_map['DIA_BAN_PATH'])),
            'dia_chi_2_cap': bool(address), 'xa_cu': list(address.get('xa_cu') or []), 'tren_may': paths_map['DIA_BAN_DIR'].is_dir()}


def cat(root, dia_ban, luc=None):
    """Cất địa bàn không làm nữa: ĐỔI TÊN thư mục data/<tỉnh>/<xã> thành data/_cu_/<tỉnh>/<xã>_<YYYYMMDD_HHMMSS> — không xóa gì (quy ước
    29/10/2026), muốn dùng lại thì đổi tên về chỗ cũ. → đường dẫn mới. Chưa có thư mục → FileNotFoundError; thư mục / file đang mở ở
    chương trình khác (Windows) → OSError, chưa đổi gì."""
    province, commune = config._tach_dia_ban(dia_ban)
    source = Path(root) / 'data' / province / commune
    if not source.is_dir():
        raise FileNotFoundError(f'chưa có thư mục data/{province}/{commune}')
    dest = Path(root) / 'data' / ARCHIVE_DIR / province / f'{commune}_{(luc or datetime.now()):%Y%m%d_%H%M%S}'
    dest.parent.mkdir(parents=True, exist_ok=True)
    os.rename(source, dest)
    return dest


def ghi_chu_to(to_thon, to_da_doc, thon_chu='thôn'):
    """Ghi chú về tờ bản đồ của bảng thôn (không chặn Lưu): tờ gán cho từ hai thôn trở lên (tờ chung — thửa của tờ tính cho mọi thôn có
    tờ đó) và tờ đã đọc bản đồ (mục Bộ bản đồ) mà chưa gán cho thôn nào (thửa của tờ không về thôn nào). to_thon {thôn: [tờ]}, to_da_doc [tờ]."""
    by_sheet = {}
    for hamlet, sheets in to_thon.items():
        for sheet in sheets:
            by_sheet.setdefault(config.chuan_to(sheet), []).append(hamlet)
    shared = {sheet: sheets for sheet, sheets in by_sheet.items() if len(sheets) > 1}
    unassigned = [sheet for sheet in dict.fromkeys([config.chuan_to(raw) for raw in to_da_doc]) if sheet and sheet not in by_sheet]
    notes = []
    if shared:
        sorted_sheets = sorted(shared, key=lambda sheet: (not sheet.isdigit(), int(sheet) if sheet.isdigit() else 0, sheet))
        notes.append(f'{len(shared)} tờ gán cho nhiều {thon_chu} (thửa của tờ tính cho mọi {thon_chu} có tờ đó): '
                   + '; '.join(f'{sheet} ({", ".join(shared[sheet])})' for sheet in sorted_sheets))
    if unassigned:
        notes.append(f'{len(unassigned)} tờ đã đọc bản đồ chưa gán {thon_chu} nào (thửa của tờ không về {thon_chu} nào): {config.chuoi_day_to(unassigned)}')
    return notes


# ---------------------------------------------------------------- mục Tờ bản đồ (13/11/2026): bảng nhìn từ phía TỜ, ngược với bảng thôn
def _sheet_key(sheet):
    return (not str(sheet).isdigit(), int(sheet) if str(sheet).isdigit() else 0, str(sheet))


def nguon_to(bang, to):
    """Tờ BĐĐC `to` là tờ nào ghi trên GCN cũ theo bảng quy đổi tờ của địa bàn (chiều ngược của validate.to_thua_bddc) → ['Vũ Xá 1'] (bảng
    theo xã cũ: tên xã cũ + số tờ cũ) hoặc ['1'] (một bảng chung). Chỉ tính khoảng có số cộng khác 0 — khoảng giữ nguyên số không phải
    là quy đổi. Không có bảng / tờ không phải số / ngoài mọi khoảng → []."""
    if not bang or not str(to).isdigit():
        return []
    number, result = int(to), []
    for entry in bang.get('xa_cu') or bang.get('mac_dinh') or []:
        offset = int(entry.get('cong') or 0)
        if offset and int(entry['to_tu']) <= number - offset <= int(entry['to_den']):
            result.append(f'{entry["ten"]} {number - offset}' if entry.get('ten') else str(number - offset))
    return result


def bang_to(to_thon, to_theo_bo, bang_quy_doi):
    """Bảng tờ bản đồ của địa bàn: mỗi tờ một dòng {'to', 'thon' [thôn có tờ — theo thứ tự thôn], 'bo' [tên bộ bản đồ đã đọc tờ — rỗng =
    chưa đọc], 'tu' [nguon_to]}, xếp theo số tờ. Tờ = mọi tờ đã đọc bản đồ + mọi tờ đã gán cho thôn.
    to_thon {thôn: [tờ]} (config.doc_to_thon), to_theo_bo {tên bộ: [tờ]}."""
    by_sheet, by_set = {}, {}
    for hamlet, sheets in to_thon.items():
        for sheet in sheets:
            by_sheet.setdefault(config.chuan_to(sheet), []).append(hamlet)
    for set_name, sheets in to_theo_bo.items():
        for sheet in sheets:
            by_set.setdefault(config.chuan_to(sheet), []).append(set_name)
    return [{'to': sheet, 'thon': by_sheet.get(sheet, []), 'bo': by_set.get(sheet, []), 'tu': nguon_to(bang_quy_doi, sheet)}
            for sheet in sorted({*by_sheet, *by_set} - {''}, key=_sheet_key)]


def to_thon_tu_bang(dong, ds_thon, thon_chu='thôn'):
    """Bảng tờ người sửa [(tờ hoặc dãy "234-236", [thôn])] → ({thôn: [tờ xếp theo số]} để ghi thon.json "to_ban_do", [câu lỗi]). Thôn phải
    có trong ds_thon (so theo config.chuan_tdp); một tờ khai ở hai dòng thì gộp thôn của cả hai. Có lỗi → dict rỗng."""
    by_key, errors, by_hamlet = {config.chuan_tdp(t): t for t in ds_thon}, [], {}
    for sheet, hamlets in dong:
        try:
            sheets = config.doc_day_to([sheet])
        except ValueError as err:
            errors.append(f'Tờ "{sheet}": {err}')
            continue
        for raw_name in hamlets:
            hamlet_name = by_key.get(config.chuan_tdp(config.ten_don_vi(str(raw_name))))
            if hamlet_name is None:
                errors.append(f'Tờ {sheet}: không có {thon_chu} "{raw_name}" trong danh sách {thon_chu}')
                continue
            for t in sheets:
                by_hamlet.setdefault(hamlet_name, set()).add(t)
    return ({} if errors else {t: sorted(by_hamlet[t], key=_sheet_key) for t in ds_thon if t in by_hamlet}), errors


# ---------------------------------------------------------------- mục Tỉnh / thành phố (13/11/2026)
def doi_tinh(root, ds_dia_ban, ten, cap):
    """Đặt tên có dấu `ten` và chữ cấp `cap` ('Tỉnh' / 'Thành phố'; '' = không đụng tới) của một tỉnh cho MỌI xã của tỉnh đó trong
    ds_dia_ban ['bac_ninh/cam_ly', …] — tỉnh không có file riêng: tên nằm ở dia_ban.json "ten"[0] của từng xã (config.luu_ten, tên xã giữ
    như đang hiện), chữ cấp là chữ đầu 'tinh_moi' trong cấu hình địa chỉ 2 cấp của từng xã (config.cap_tinh). 'tinh_moi' (in trên báo cáo, đơn)
    ghi lại thành "<cấp> <tên>" (14/11/2026 — trước giữ phần tên riêng, sửa ở khối Địa chỉ 2 cấp nay đã bỏ); xã chưa có cấu hình địa chỉ 2
    cấp thì không có chỗ ghi cấp → bỏ qua.
    Chỉ ghi file của xã có đổi. → {'doi_ten': [địa bàn], 'doi_cap': [địa bàn]}. Tên rỗng / cấp lạ → ValueError, chưa ghi gì."""
    ten = config.ten_don_vi(ten)
    if not ten:
        raise ValueError('Tên tỉnh / thành phố không được để trống')
    if cap and cap not in config.CAP_TINH:
        raise ValueError(f'Cấp phải là một trong: {", ".join(config.CAP_TINH)}')
    result = {'doi_ten': [], 'doi_cap': []}
    for locality in ds_dia_ban:
        locality_file = config.duong_dan(root, locality)['DIA_BAN_PATH']
        old_province, commune_name = config.ten_co_dau(locality, root=root)
        if old_province != ten:
            config.luu_ten(ten, commune_name, locality_file)
            result['doi_ten'].append(locality)
        address = config.dia_chi_2_cap(locality, locality_file) or {}
        old_level = config._cap_dau(address.get('tinh_moi'), config.CAP_TINH)
        new_province = f'{cap or old_level} {ten}'
        if old_level and ' '.join(config.nfc(address['tinh_moi']).split()) != new_province:
            config.luu_dia_chi_2_cap({**{key: address[key] for key in ('xa_moi', 'xa_cu', 'thon_doi') if key in address}, 'tinh_moi': new_province}, locality_file)
            if cap and cap != old_level:
                result['doi_cap'].append(locality)
    return result


# Bản ghi riêng của tỉnh (13/11/2026, người dùng: mục Tỉnh / thành phố "dùng để thêm tỉnh / thành phố", chọn "Thêm tỉnh, bỏ Thêm xã ở
# dòng"): tỉnh thêm trước khi có xã nào cần chỗ nhớ tên có dấu + chữ cấp → data/<mã tỉnh>/tinh.json {"ten", "cap"}, đi theo thư mục tỉnh
# như dia_ban.json đi theo thư mục xã. Tỉnh đã có xã: tên trong file này là tên chuẩn của tỉnh (xã nào ghi khác thì mục Tỉnh nhắc thống
# nhất), cấp trong file là cấp của tỉnh khi chưa xã nào khai Địa chỉ 2 cấp.
PROVINCE_FILE = 'tinh.json'


def tinh_path(root, ma):
    return Path(root) / 'data' / ma / PROVINCE_FILE


def doc_tinh(root, ma):
    """Bản ghi riêng của tỉnh `ma` → {'ten', 'cap'} (tên NFC gọn, cấp '' khi không phải Tỉnh / Thành phố); chưa có file, file hỏng hay
    sai dạng → {} (lệnh ghi đọc qua cau_hinh.doc_json để file hỏng ra 422)."""
    try:
        data = json.loads(tinh_path(root, ma).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict):
        return {}
    name = config.ten_don_vi(data['ten']) if isinstance(data.get('ten'), str) else ''
    return {'ten': name, 'cap': data.get('cap') if data.get('cap') in config.CAP_TINH else ''}


def ds_tinh_rieng(root):
    """Mã các tỉnh có bản ghi riêng (data/<mã>/tinh.json) — kể cả tỉnh chưa có xã nào — theo tên thư mục; bỏ thư mục hệ thống và thư
    mục bắt đầu bằng '_' (như config.liet_ke_dia_ban)."""
    data_dir = Path(root) / 'data'
    if not data_dir.is_dir():
        return []
    return [entry.name for entry in sorted(data_dir.iterdir()) if entry.is_dir() and not entry.name.startswith('_')
            and entry.name not in config._TEN_KHONG_DIA_BAN and (entry / PROVINCE_FILE).is_file()]


def luu_tinh(root, ma, ten, cap):
    """Ghi tinh.json của tỉnh `ma` (tạo thư mục data/<ma>/ nếu chưa có) qua file tạm rồi thay — không để lại file ghi dở."""
    province_file = tinh_path(root, ma)
    province_file.parent.mkdir(parents=True, exist_ok=True)
    temp = province_file.with_name(f'.{PROVINCE_FILE}.tam')
    temp.write_text(json.dumps({'ten': ten, 'cap': cap}, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    os.replace(temp, province_file)


def tao_tinh(root, ten, cap, da_co):
    """Thêm tỉnh / thành phố chưa có xã: mã thư mục = config.chuan_hoa_ten(tên) như lúc thêm địa bàn, ghi data/<mã>/tinh.json. → mã.
    Tên rỗng, cấp không phải Tỉnh / Thành phố, mã trùng thư mục hệ thống hay trùng tỉnh đã có (da_co — mã các tỉnh đang có) → ValueError,
    chưa ghi gì."""
    ten = config.ten_don_vi(ten)
    if not ten:
        raise ValueError('Gõ tên tỉnh / thành phố')
    if cap not in config.CAP_TINH:
        raise ValueError(f'Cấp phải là một trong: {", ".join(config.CAP_TINH)}')
    code = config.chuan_hoa_ten(ten)
    if not code:
        raise ValueError('Tên tỉnh / thành phố phải có chữ hoặc số')
    if code in config._TEN_KHONG_DIA_BAN:
        raise ValueError(f'Tên tỉnh "{ten}" trùng thư mục hệ thống của chương trình — đặt tên khác')
    if code in da_co:
        raise ValueError(f'Đã có tỉnh / thành phố "{ten}" trong danh sách')
    luu_tinh(root, code, ten, cap)
    return code


# ---------------------------------------------------------------- mục Thôn / TDP trên mọi xã (13/11/2026)
# Người dùng: trang quản trị chung cho mọi địa bàn → bảng thôn của MỌI xã, hộp Thêm thôn chọn xã. core.paths đọc theo địa bàn ĐANG LÀM
# (biến của cả tiến trình); ở đây là cùng phép tính cho địa bàn bất kỳ theo bộ đường dẫn dd = config.duong_dan(root, địa bàn), chỉ đọc
# file trên máy.
def so_ho_so_thon(dd, ten):
    """Số hồ sơ (thư mục <Mã>/) trong dau_vao/ho_so_quet/<thôn>/ của địa bàn dd — như paths.so_ho_so_thon; tên sai / chưa có → 0."""
    if config.loi_don_vi(ten):
        return 0
    records_dir = config.thu_muc_nguon_ocr(ten, input_ho_so=dd['INPUT_HO_SO'])
    return sum(1 for p in records_dir.iterdir() if p.is_dir()) if records_dir.is_dir() else 0


def to_da_doc(dd):
    """Mọi số tờ đã đọc bản đồ (mọi bộ) của địa bàn dd, tăng dần theo số — như paths.list_to_dia_ban ở chế độ máy."""
    sheets = set()
    for map_set in config.doc_bo_ban_do(ban_do_dir=dd['BAN_DO_DIR'])['bo']:
        json_dir = config.thu_muc_bo_ban_do(map_set, input_ban_do=dd['INPUT_BAN_DO'], ban_do_dir=dd['BAN_DO_DIR'])['JSON']
        if json_dir.is_dir():
            sheets |= {entry.stem for entry in json_dir.glob('*.json')}
    return paths.sap_xep_to(sheets)


def tdp_buoc_1(dd):
    """TDP của các phiên Bước 1 trên máy của địa bàn dd (dot/<phiên>/ đã có bảng phân loại), phiên chạy Bước 1 gần nhất trước, mỗi tên
    một lần (config.chuan_tdp) — như các khóa của paths.list_tdp."""
    sessions_dir, found = dd['DOT_DIR'], []
    for entry in (sessions_dir.iterdir() if sessions_dir and sessions_dir.is_dir() else []):
        if not entry.is_dir():
            continue
        session_paths = config.thu_muc_dot(entry.name, sessions_dir)
        classification_file = session_paths['PHAN_LOAI'] / config.PHAN_LOAI_FILE
        tdp_name = paths.tdp_cua_dot(session_paths)[0] if classification_file.exists() else ''
        if tdp_name:
            found.append((classification_file.stat().st_mtime, tdp_name))
    result, seen = [], set()
    for _, found_name in sorted(found, key=lambda x: x[0], reverse=True):
        if config.chuan_tdp(found_name) not in seen:
            seen.add(config.chuan_tdp(found_name))
            result.append(found_name)
    return result


def goi_y_thon(dd, dia_ban, ds_thon):
    """Tên gợi ý cho hộp thêm thôn của địa bàn dd — như paths.goi_y_thon: thư mục con của dau_vao/ho_so_quet/ đã chứa thư mục hồ sơ và TDP
    của các phiên Bước 1, bỏ tên đã có trong ds_thon, tên trùng thư mục xã (thư mục cả xã), thư mục bắt đầu bằng '_' và tên không dùng được
    làm đơn vị OCR."""
    records_base, commune_code = dd['INPUT_HO_SO'], dia_ban.split('/')[-1]
    candidates = [entry.name for entry in sorted(records_base.iterdir()) if entry.is_dir() and not entry.name.startswith('_')
           and any(child.is_dir() for child in entry.iterdir())] if records_base.is_dir() else []
    seen, result = {config.chuan_tdp(candidate) for candidate in ds_thon}, []
    for candidate in candidates + tdp_buoc_1(dd):
        candidate = config.ten_don_vi(candidate)
        if candidate and not config.loi_don_vi(candidate) and config.chuan_hoa_ten(candidate) != commune_code and config.chuan_tdp(candidate) not in seen:
            seen.add(config.chuan_tdp(candidate))
            result.append(candidate)
    return result


# ---------------------------------------------------------------- phần kiểm thuần dùng chung hai máy chủ (16/11/2026)
# Giao diện trên máy (ui/api/routers/quan_tri_dia_ban.py — file trên máy) và bản web (trung_tam/routers/quan_tri_dia_ban.py — CSDL máy
# chủ trung tâm) kiểm tên và bảng thôn bằng cùng các hàm dưới: cùng quy tắc, cùng câu báo.
NAME_CHARS = ' .,-()'
CAU_TEN_SAI = 'Tên tỉnh / phường chỉ gồm chữ, số, dấu cách và . , - ( )'


def ten_go(s):
    """Tên tỉnh / phường gõ → (tên NFC gọn dấu cách, hợp lệ?): chỉ chữ (có dấu), số và ' . , - ( )' (tên thành tên thư mục trên Drive
    và nằm trong yêu cầu gửi quản trị)."""
    s = ' '.join(unicodedata.normalize('NFC', s or '').split())
    return s, all(char.isalnum() or char in NAME_CHARS for char in s)


def cap_doi(dc):
    """Các cặp (thôn cũ, thôn mới) của "thon_doi" trong Địa chỉ 2 cấp (thôn cũ tách về nhiều thôn mới → mỗi thôn mới một cặp)."""
    return [(old, new_hamlet) for old, new_value in (dc.get('thon_doi') or {}).items() for new_hamlet in ([new_value] if isinstance(new_value, str) else new_value)]


def thon_doi_moi(than, goc, dc):
    """"thon_doi" mới theo bảng thôn đang gửi (14/11/2026, người dùng: "phần thôn cũ cho vào thôn" — ô Tên thôn cũ trong địa chỉ của hộp
    Sửa thôn): mỗi dòng gửi 'ten_cu' thì các thôn cũ đó → thôn của dòng (đổi tên thôn thì đi theo tên mới, bỏ thôn thì bỏ theo); cặp trỏ
    vào thôn không có trong danh sách thôn đang có (goc — không hiện được trên bảng) giữ nguyên. → (thon_doi mới | None khi không dòng nào
    gửi 'ten_cu' hoặc không đổi gì, lỗi [câu]). Xã chưa khai Địa chỉ 2 cấp mà có tên cũ → lỗi (chưa có xã / tỉnh mới để ghi)."""
    if not any(row.ten_cu is not None for row in than.dong):
        return None, []
    existing = {config.chuan_tdp(hamlet_name) for hamlet_name in goc}
    pairs = [(old, new_hamlet) for old, new_hamlet in cap_doi(dc) if config.chuan_tdp(new_hamlet) not in existing]
    for row in than.dong:
        hamlet_name = config.ten_don_vi(row.ten or '')
        if hamlet_name:
            pairs += [(config.ten_don_vi(old), hamlet_name) for old in row.ten_cu or [] if config.ten_don_vi(old)]
    key_set = lambda items: {(config.chuan_tdp(old), config.chuan_tdp(new_hamlet)) for old, new_hamlet in items}      # noqa: E731
    if key_set(pairs) == key_set(cap_doi(dc)):
        return None, []
    if not dc:
        return None, ['Tên thôn cũ trong địa chỉ: xã chưa khai Địa chỉ 2 cấp — chọn Cấp xã trong hộp Sửa ở mục Xã / phường trước.']
    renamed = {}
    for old, new_hamlet in pairs:
        renamed.setdefault(old, []).append(new_hamlet)
    return renamed, []


def kiem_thon(than, ds_thon, so_ho_so, chon_them, thon_chu='thôn'):
    """→ (tên, {tên: [tờ]}, lỗi [câu], trùng [tên], cảnh báo [câu], thôn cũ {tên: {thôn cũ: [tờ]}} | None) theo đúng câu của ui/app.py
    _hop_sua_thon (01 mục 4.2). Thôn cũ None khi không dòng nào gửi 'thon_cu' (giữ phần đang có). ds_thon, so_ho_so: thôn đang có và hàm
    đếm hồ sơ của địa bàn của bảng — cảnh báo bỏ / đổi tên thôn đã có hồ sơ. chon_them(tên): tên trong `than.them` phải là một gợi ý của
    máy chủ → tên máy chủ giữ (lạ thì hàm đó tự báo lỗi). `than`: .dong [.ten, .to_ban_do, .thon_cu [.ten, .to] | None, .ten_cu], .them."""
    names, sheets_by_name, sheet_errors, old_by_name = [], {}, [], {}
    has_old = any(row.thon_cu is not None for row in than.dong)
    for row in than.dong:
        if not (row.ten or '').strip():
            continue
        name = config.ten_don_vi(row.ten)
        names.append(name)
        try:
            sheets_by_name[name] = config.doc_day_to(list(row.to_ban_do))
        except ValueError as err:
            sheet_errors.append(f'"{name}" — Tờ bản đồ: {err}')
        for old_row in row.thon_cu or []:
            old_name = config.ten_don_vi(old_row.ten)
            if not old_name:
                if old_row.to:
                    sheet_errors.append(f'"{name}" — Thôn cũ: có tờ mà chưa có tên thôn cũ')
                continue
            try:
                old_by_name.setdefault(name, {})[old_name] = config.doc_day_to(list(old_row.to))
            except ValueError as err:
                sheet_errors.append(f'"{name}" — Thôn cũ "{old_name}": {err}')
    for candidate in than.them:
        names.append(chon_them(candidate))
    errors = [f'"{name}": {err}' for name in names if (err := config.loi_don_vi(name))] + sheet_errors
    remaining_keys = {config.chuan_tdp(name) for name in names}
    duplicates = list(dict.fromkeys([name for index, name in enumerate(names) if config.chuan_tdp(name) in {config.chuan_tdp(candidate) for candidate in names[:index]}]))
    warnings = (['Trùng tên (chỉ giữ một): ' + ', '.join(duplicates)] if duplicates else [])
    for name in ds_thon:
        record_count = so_ho_so(name)
        if config.chuan_tdp(name) not in remaining_keys and record_count:
            warnings.append(f'Bỏ / đổi tên "{name}": {record_count} hồ sơ trong `dau_vao/ho_so_quet/{name}/` và phiên OCR của {thon_chu} vẫn giữ nguyên, chỉ không '
                            'còn trong ô Thôn / TDP.')
    return names, sheets_by_name, errors, duplicates, warnings, (old_by_name if has_old else None)


def dia_chi_xa(c, ten, tinh, cap, xa_cu, cap_tinh_rieng, cap_tinh_khac):
    """Địa chỉ 2 cấp ghi kèm hộp Sửa xã (14/11/2026, người dùng: "phần xã cũ cho vào xã") → cấu hình để ghi, hoặc None khi xã chưa khai và
    hộp không chọn cấp (không có gì để ghi). c: cấu hình đang có ({} = chưa khai); ten / tinh: tên xã trong hộp, tên chuẩn của tỉnh; cap:
    cấp xã gõ ('' = giữ cấp đang khai); xa_cu: các xã cũ (None = giữ). Tên xã mới = tên kèm chữ cấp; tỉnh mới = tên tỉnh kèm cấp của tỉnh
    (bản ghi riêng của tỉnh > cấp đang khai của xã > cấp tỉnh theo xã khác cùng tỉnh); thôn cũ → thôn mới giữ nguyên (khai ở mục Thôn /
    TDP). Thiếu / sai cấp → ValueError (câu cho người dùng, ô cap_xa)."""
    cap = (cap or '').strip()
    if cap and cap not in config.CAP_XA:
        raise ValueError(f'Cấp xã phải là một trong: {", ".join(config.CAP_XA)}')
    cap = cap or config._cap_dau(c.get('xa_moi'), config.CAP_XA)
    xa_cu = (c.get('xa_cu') or []) if xa_cu is None else xa_cu
    if not cap:
        if xa_cu:
            raise ValueError('Chọn cấp xã (Xã / Phường / Đặc khu) trước khi khai các xã cũ.')
        return None
    province_level = cap_tinh_rieng or config._cap_dau(c.get('tinh_moi'), config.CAP_TINH) or cap_tinh_khac
    if not province_level:
        raise ValueError('Tỉnh / thành phố của xã chưa có cấp — chọn cấp ở mục Tỉnh / thành phố (nút Sửa) trước.')
    commune_name = ten if config._cap_dau(ten, config.CAP_XA) == cap else f'{cap} {ten}'      # tên gõ kèm chữ cấp ("Phường P") thì không lặp
    return {'xa_moi': commune_name, 'tinh_moi': f'{province_level} {tinh}', 'xa_cu': xa_cu, 'thon_doi': c.get('thon_doi') or {}}
