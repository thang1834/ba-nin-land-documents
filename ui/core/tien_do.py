"""Trang Tiến độ, phần thuần Python (có test): số liệu tiến độ của từng địa bàn trong data/ và từng thôn của một địa bàn, chuỗi sự
kiện có mốc giờ để vẽ theo tuần / tháng, và "mốc chụp" hàng ngày cho những số không có mốc giờ.

Chỉ đọc kết quả đã có trong data/<tỉnh>/<xã>/ (chế độ máy), không chạy bước nào. Đường dẫn lấy qua config.paths(root, dia_ban) nên
tính được cho mọi địa bàn mà không đổi địa bàn đang chọn (config.LOCALITY).

Mốc giờ có sẵn (07/11/2026): Bước 1 phan_loai.json 'thoi_gian'; Bước 4 tong_ket.json 'lan_chay' (giờ + hồ sơ mới mỗi lần chạy, theo
thôn); Bước 5 log/<tên báo cáo>_kiem.json 'thoi_gian'. KHÔNG có mốc: trạng thái rà soát (chế độ máy không ghi nhật ký giờ), cột Đã thu
GCN / Đơn ĐKĐĐ của sổ theo dõi → trang chụp mốc mỗi ngày vào <địa bàn>/tien_do/moc_<ngày>.json (chup_moc) rồi dựng chuỗi từ đó.
"""

import json
import re
import zipfile
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import openpyxl

from core import paths

config = paths.config

SNAPSHOT_DIR_NAME = 'tien_do'                 # <địa bàn>/tien_do/moc_YYYY-MM-DD.json
STATUS_COLUMN = 'Trạng thái rà soát'
CHECKED, UNCHECKED, EXCLUDED = 'Đã kiểm', 'Chưa kiểm', 'Loại bỏ'
REVIEW_SHEET = 'Rà soát'
TRACKER_SHEETS = ('THEO DÕI', 'HỒ SƠ OCR')
TRACKER_COLUMNS = ('Mã tờ-thửa', 'Đã thu GCN', 'Đơn ĐKĐĐ', 'Hồ sơ GCN/GT', 'Đã thu CCCD', 'Xã 3 cấp', 'Số tờ bản đồ (3 cấp)')
REPORT_TIME_RE = re.compile(r'_(\d{4})-(\d{2})-(\d{2})_(\d{2})(\d{2})')        # BaoCao_ThuThap_OCR_<đv>_yyyy-mm-dd_HHmm.xlsx (#1041)
OLD_REPORT_TIME_RE = re.compile(r'_(\d{2})-(\d{2})-(\d{4})_(\d{2})h(\d{2})')  # tên cũ ..._dd-mm-yyyy_HHhMM.xlsx, vẫn đọc được
PERIOD_LABELS = {'tuan': 'Tuần', 'thang': 'Tháng'}
# sự kiện có mốc giờ → biểu đồ theo kỳ: (mã, nhãn trục, đơn vị)
XLSX_ERRORS = (OSError, ValueError, KeyError, zipfile.BadZipFile)   # xlsx không đọc được: 0 byte / hỏng (BadZipFile không phải OSError)
EVENT_KINDS = {'ocr': ('Hồ sơ OCR mới', 'hồ sơ'), 'bao_cao': ('Lần xuất báo cáo Bước 5', 'lần'), 'phan_loai': ('Thửa phân loại Bước 1', 'thửa')}


# ----------------------------------------------------------------------------
# Đọc file
# ----------------------------------------------------------------------------
def _json(path):
    try:
        data = json.loads(Path(path).read_text(encoding='utf-8'))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _time(value):
    """Chuỗi ISO (hoặc datetime) → datetime; không đọc được → None."""
    if isinstance(value, datetime):
        return value
    try:
        return datetime.fromisoformat(str(value)[:19]) if value else None
    except ValueError:
        return None


def _mtime(path):
    try:
        return datetime.fromtimestamp(Path(path).stat().st_mtime)
    except OSError:
        return None


def _subdirs(path):
    path = Path(path)
    return sorted((entry for entry in path.iterdir() if entry.is_dir() and not entry.name.startswith('_')), key=lambda entry: entry.name.casefold()) if path.is_dir() else []


def review_status_counts(path, checked_record_codes=None):
    """Số dòng theo cột 'Trạng thái rà soát' của sheet Rà soát → {'Đã kiểm', 'Chưa kiểm', 'Loại bỏ', 'dong'}; trống coi là Chưa kiểm.
    File không có / hỏng / không có sheet → mọi số 0. checked_record_codes (set, tùy chọn — 14/11/2026, đếm chờ bàn giao) nhận mã hồ sơ có ít
    nhất một dòng Đã kiểm."""
    out = {CHECKED: 0, UNCHECKED: 0, EXCLUDED: 0, 'dong': 0}
    try:
        workbook = openpyxl.load_workbook(path, read_only=True, data_only=True)
    except XLSX_ERRORS:
        return out
    try:
        if REVIEW_SHEET not in workbook.sheetnames:
            return out
        rows = workbook[REVIEW_SHEET].iter_rows(values_only=True)
        header = [config.nfc(heading) for heading in next(rows, ())]
        if STATUS_COLUMN not in header:
            return out
        status_index = header.index(STATUS_COLUMN)
        record_index = header.index('Mã hồ sơ') if 'Mã hồ sơ' in header else None
        for row in rows:
            if all(value in (None, '') for value in row):
                continue
            status = config.nfc(str(row[status_index]).strip()) if status_index < len(row) and row[status_index] not in (None, '') else UNCHECKED
            out[status if status in out else UNCHECKED] += 1
            out['dong'] += 1
            if checked_record_codes is not None and status == CHECKED and record_index is not None and record_index < len(row) and row[record_index] not in (None, ''):
                checked_record_codes.add(config.nfc(str(row[record_index]).strip()))
    finally:
        workbook.close()
    return out


def tracker_counts(path, parcels=None):
    """Sổ theo dõi → {'so_thua', 'da_thu_gcn', 'don_da_nop', 'ho_so_gcn' (sheet THEO DÕI — danh sách phân loại ban đầu),
    'ngoai': {'so_thua', 'da_thu_gcn'} (sheet HỒ SƠ OCR — thửa Bước 5 thêm vì có hồ sơ mà không có trong danh sách phân loại; người
    dùng chốt 07/11/2026: ngoài luồng, tính riêng, không gộp vào mẫu số), 'luc'}; không có sổ → None. Chỉ đếm, không đọc hết cột (sổ
    Cẩm Lý 28 nghìn dòng ~3 giây). parcels (dict, 09/11/2026): nhận {Mã tờ-thửa: {'gcn': đã nộp hồ sơ GCN/GT, 'don': đã nộp đơn ĐKĐĐ}} của
    cả hai sheet (cùng quy tắc tracker_io.certificate_submitted / form_submitted) cho thống kê theo thôn / tờ."""
    path = Path(path)
    if not path.is_file():
        return None
    try:
        workbook = openpyxl.load_workbook(path, read_only=True, data_only=True)
    except XLSX_ERRORS:
        return tracker_row_counts((), at=_mtime(path))
    try:
        return tracker_row_counts(_tracker_rows(workbook), parcels, _mtime(path))
    finally:
        workbook.close()


def _tracker_rows(workbook):
    """Dòng có dữ liệu của hai sheet sổ → (tên sheet, {cột của COT_SO: chữ đã cắt khoảng trắng})."""
    for sheet_name in TRACKER_SHEETS:
        if sheet_name not in workbook.sheetnames:
            continue
        rows = workbook[sheet_name].iter_rows(values_only=True)
        header = [config.nfc(heading) for heading in next(rows, ())]
        positions = {column: header.index(column) for column in TRACKER_COLUMNS if column in header}
        for row in rows:
            if all(value in (None, '') for value in row):
                continue
            yield sheet_name, {column: str(row[index]).strip() for column, index in positions.items() if index < len(row) and row[index] is not None}


def tracker_row_counts(rows, parcels=None, at=None):
    """Phần đếm của dem_so_theo_doi từ dòng ĐÃ ĐỌC — rows = [(tên sheet trong SHEET_SO, {cột: chữ})]; `at` = mốc đổi của sổ. Máy
    chủ trung tâm đếm bảng theo_doi_thua bằng chính hàm này (trung_tam/routers/tien_do.py)."""
    out = {'so_thua': 0, 'da_thu_gcn': 0, 'don_da_nop': 0, 'ho_so_gcn': 0, 'ngoai': {'so_thua': 0, 'da_thu_gcn': 0}, 'luc': at}
    for sheet_name, row in rows:
        target = out if sheet_name == TRACKER_SHEETS[0] else out['ngoai']
        target['so_thua'] += 1

        def cell(column):
            return row.get(column) or ''
        target['da_thu_gcn'] += cell('Đã thu GCN') == 'Đã thu GCN'
        if target is out:
            out['don_da_nop'] += bool(cell('Đơn ĐKĐĐ'))
            out['ho_so_gcn'] += bool(cell('Hồ sơ GCN/GT'))
        if parcels is not None and (parcel_code := config.nfc(cell('Mã tờ-thửa'))):
            parcels[parcel_code] = {'gcn': bool(cell('Hồ sơ GCN/GT')) or cell('Đã thu GCN') == 'Đã thu GCN',
                        'don': bool(cell('Đơn ĐKĐĐ')) or cell('Đã thu CCCD') == 'Đã thu CCCD',
                        'xa3': old_commune_name(cell('Xã 3 cấp')), 'to3': config.normalize_sheet(cell('Số tờ bản đồ (3 cấp)'))}
    return out


def report_time_from_name(stem):
    """Giờ xuất trong tên báo cáo Bước 5: mẫu ISO _yyyy-mm-dd_HHmm (từ 21/12/2026, #1041) và mẫu cũ _dd-mm-yyyy_HHhMM
    đều đọc được; lấy mốc xuất hiện đầu tiên trong tên, ngày không có thật → None (người gọi lùi về mtime)."""
    candidates = [(match.start(), True, match) for match in [REPORT_TIME_RE.search(stem)] if match]
    candidates += [(match.start(), False, match) for match in [OLD_REPORT_TIME_RE.search(stem)] if match]
    if not candidates:
        return None
    _, iso, match = min(candidates, key=lambda candidate: candidate[0])
    first, second, third, hour, minute = (int(candidate) for candidate in match.groups())
    year, month, day = (first, second, third) if iso else (third, second, first)
    try:
        return datetime(year, month, day, hour, minute)
    except ValueError:
        return None


def _reports(report_dir, log_dir):
    """Các báo cáo Bước 5 trong một thư mục (bao_cao/ của phiên hoặc bao_cao_ocr/ của địa bàn — kể cả thư mục ngày của nó,
    config.report_file): [{'file', 'luc', 'dong', 'dat', 'chua_kiem'}] theo giờ. Giờ: _kiem.json 'thoi_gian' > giờ trong tên file > mtime;
    'dat' None khi không có file kiểm."""
    out = []
    for report_file in sorted(config.report_file(report_dir)):
        if report_file.name.startswith(('~$', '_')) or report_file.stem.endswith('_recalc_check'):
            continue
        check_data = _json(Path(log_dir) / f'{report_file.stem}_kiem.json')
        when = _time(check_data.get('thoi_gian')) or report_time_from_name(report_file.stem)
        check = check_data.get('kiem_cong_thuc') or {}
        out.append({'file': report_file, 'luc': when or _mtime(report_file), 'dong': check_data.get('dong'), 'dat': check.get('dat') if isinstance(check, dict) else None,
                    'chua_kiem': check_data.get('chua_kiem')})
    return sorted(out, key=lambda report: report['luc'] or datetime.min)


# ----------------------------------------------------------------------------
# Một địa bàn
# ----------------------------------------------------------------------------
def locality_paths(locality, root=None):
    return config.paths(root or config.DATA_ROOT, locality, root_template=config.TEMPLATE_ROOT)


def _session_unit(session_code, summary, manifest):
    """Tên thôn của phiên OCR: tong_ket / manifest 'don_vi'; thiếu thì phần sau tiền tố của mã phiên."""
    unit = summary.get('don_vi') or manifest.get('don_vi')
    if unit:
        return config.nfc(str(unit))
    for prefix in (config.OCR_SESSION_PREFIX, config.DKDD_SESSION_PREFIX):
        if session_code.startswith(prefix):
            return session_code[len(prefix):]
    return session_code


# Phân loại Bước 1 chi tiết (09/11/2026, người dùng yêu cầu bảng / biểu đồ đủ các nhóm): nhóm → (sheet có chủ, sheet cần quy chủ) của
# PHAN_LOAI_DAT.xlsx. Cần quy chủ = đất ở / NN chưa có chủ + UBND (UBND + đất của dân) + đất khác. Đã quy chủ = thửa trong sheet cần quy
# chủ đã có tên ở "Thông tin chủ" hoặc "Tên chủ" (quy chủ trên trang Bản đồ, kể cả còn trong nhật ký chưa ghi file) — thửa giữ nguyên
# sheet, không chuyển sang sheet có chủ (người dùng chốt).
STEP1_GROUPS = (('Đất ở', 'Đất ở - Có chủ', 'Đất ở - Chưa có chủ'), ('Đất nông nghiệp', 'NN - Có chủ', 'NN - Chưa có chủ'),
           ('Đất UBND', None, 'Đất UBND'), ('Đất khác', None, 'Đất khác'))
NO_OWNER_VALUES = {'', '#n/a', 'vắng chủ', 'nan', 'none'}       # ô chủ coi như trống (cách Bước 1 đánh dấu chưa có chủ)


def _has_owner_name(value):
    return config.nfc(str(value if value is not None else '')).strip().casefold() not in NO_OWNER_VALUES


def old_commune_name(value):
    """Tên xã cũ (cột Xã 3 cấp) gọn để hiện: bỏ tiền tố "Xã " / "Phường " / "Thị trấn "; trống → ''."""
    text = ' '.join(config.nfc(str(value if value is not None else '')).split())
    for prefix in ('Xã ', 'Phường ', 'Thị trấn '):
        if text.casefold().startswith(prefix.casefold()):
            return text[len(prefix):]
    return text


def _read_sheet(workbook, sheet_name, owner_log):
    """Một sheet của file Bước 1 (tiêu đề ở dòng 2) → [(Mã tờ-thửa NFC, đã có tên chủ, xã cũ, tờ 3 cấp)]; không có sheet / không có cột
    mã → []. Xã cũ + tờ 3 cấp (cột Xã 3 cấp, Số tờ bản đồ (3 cấp)) là tờ TRƯỚC quy đổi (09/11/2026, trang Tiến độ hiện cả hai cấp)."""
    if sheet_name not in workbook.sheetnames:
        return []
    rows = workbook[sheet_name].iter_rows(values_only=True)
    next(rows, None)
    header = [config.nfc(str(heading)) if heading is not None else '' for heading in next(rows, ())]
    positions = {column: header.index(column) for column in ('Mã tờ-thửa', 'Thông tin chủ', 'Tên chủ', 'Xã 3 cấp', 'Số tờ bản đồ (3 cấp)') if column in header}
    if 'Mã tờ-thửa' not in positions:
        return []

    def cell(row, column):
        index = positions.get(column)
        return None if index is None or index >= len(row) else row[index]
    out = []
    for row in rows:
        parcel_code = cell(row, 'Mã tờ-thửa')
        if parcel_code in (None, ''):
            continue
        out.append(classification_row(parcel_code, cell(row, 'Tên chủ'), cell(row, 'Thông tin chủ'), cell(row, 'Xã 3 cấp'), cell(row, 'Số tờ bản đồ (3 cấp)'), owner_log))
    return out


def classification_row(parcel_code, owner_name, owner_info, old_commune, sheet3, owner_log):
    """Một thửa của file Bước 1 → (Mã tờ-thửa NFC, đã có tên chủ, xã cũ, tờ 3 cấp); nhật ký quy chủ (bản đồ: Tên chủ; lưu đơn: Thông tin
    chủ) mới hơn file nên phủ lên hai ô chủ."""
    parcel_code = config.nfc(str(parcel_code))
    log_entry = owner_log.get(parcel_code) or {}
    owner_name, owner_info = (log_entry[column] if column in log_entry else value for column, value in (('Tên chủ', owner_name), ('Thông tin chủ', owner_info)))
    return parcel_code, bool(_has_owner_name(owner_name) or _has_owner_name(owner_info)), old_commune_name(old_commune), config.normalize_sheet(sheet3)


def classification_row_counts(by_sheet, parcels=None):
    """Phần đếm của dem_phan_loai từ dòng ĐÃ ĐỌC — by_sheet = {tên sheet: [dong_phan_loai(…)]} (sheet thiếu đếm 0). Máy chủ trung tâm
    đếm bảng phan_loai_thua bằng chính hàm này (trung_tam/routers/tien_do.py)."""
    out = []
    for group, owned_sheet, unowned_sheet in STEP1_GROUPS:
        owned = by_sheet.get(owned_sheet) or [] if owned_sheet else []
        unowned = by_sheet.get(unowned_sheet) or []
        if parcels is not None:
            for parcel_code, _, old_commune, sheet3 in owned:
                parcels.setdefault(parcel_code, {'can': False, 'quy': True, 'xa3': old_commune, 'to3': sheet3, 'nhom': group})
            for parcel_code, quy, old_commune, sheet3 in unowned:
                parcels.setdefault(parcel_code, {'can': True, 'quy': quy, 'xa3': old_commune, 'to3': sheet3, 'nhom': group})
        out.append({'nhom': group, 'so_thua': len(owned) + len(unowned), 'co_chu': len(owned), 'can_quy_chu': len(unowned),
                    'da_quy_chu': sum(owned for _, owned, _, _ in unowned)})
    return out


def merge_classification(results):
    """Cộng kết quả dem_phan_loai của nhiều phiên Bước 1 → {'nhom': [...], 'tong': {...}}; không phiên nào → None."""
    merged = None
    for items in results:
        if merged is None:
            merged = items
        else:
            for merged_row, row in zip(merged, items):
                for key in ('so_thua', 'co_chu', 'can_quy_chu', 'da_quy_chu'):
                    merged_row[key] += row[key]
    if merged is None:
        return None
    return {'nhom': merged, 'tong': {key: sum(row[key] for row in merged) for key in ('so_thua', 'co_chu', 'can_quy_chu', 'da_quy_chu')}}


def classification_counts(path, owner_log=None, parcels=None):
    """PHAN_LOAI_DAT.xlsx của một phiên Bước 1 → [{'nhom', 'so_thua', 'co_chu', 'can_quy_chu', 'da_quy_chu'}] theo NHOM_B1 (sheet thiếu
    đếm 0); owner_log = quy_chu.moi_nhat(...) phủ Tên chủ sửa trên bản đồ / Thông tin chủ tự điền khi lưu đơn chưa ghi file. parcels (dict): nhận {Mã tờ-thửa: {'can': thuộc
    sheet cần quy chủ, 'quy': đã có chủ / đã quy chủ, 'xa3': xã cũ, 'to3': tờ 3 cấp, 'nhom': nhóm NHOM_B1}} (thửa lặp giữa sheet giữ lần đầu). File không
    đọc được → None."""
    path = Path(path)
    if not path.is_file():
        return None
    try:
        workbook = openpyxl.load_workbook(path, read_only=True, data_only=True)
    except XLSX_ERRORS:
        return None
    try:
        return classification_row_counts({sheet_name: _read_sheet(workbook, sheet_name, owner_log or {}) for _, *pair in STEP1_GROUPS for sheet_name in pair if sheet_name}, parcels)
    finally:
        workbook.close()


def locality_classification(paths, sessions, parcels=None):
    """Phân loại Bước 1 của địa bàn: cộng dem_phan_loai của mọi phiên Bước 1 (mỗi TDP một phiên) → {'nhom': [...], 'tong': {...}} hay None
    khi không phiên nào đọc được. Nhật ký quy chủ ban_do/nhat_ky_quy_chu.xlsx (chế độ máy) phủ lên."""
    try:
        import quy_chu
        owner_log = quy_chu.latest(quy_chu.read_journal(paths['MAP_JOURNAL']))
    except (OSError, ValueError, KeyError, ImportError):
        owner_log = {}
    results = []
    for session in sessions:
        if not session['phan_loai']:
            continue
        try:
            session_paths = config.batch_folder(session['ma'], paths['BATCH_DIR'])
        except ValueError:
            continue
        items = classification_counts(session_paths['CLASSIFICATION'] / config.CLASSIFICATION_FILE, owner_log, parcels)
        if items is not None:
            results.append(items)
    return merge_classification(results)


def _sheet_key(sheet):
    return (0, int(sheet)) if str(sheet).isdigit() else (1, 0)


def by_sheet_and_hamlet(step1_parcels, tracker_parcels, hamlet_sheets, hamlets=()):
    """Thống kê theo tờ bản đồ và thôn (09/11/2026, người dùng yêu cầu: mỗi thôn có danh sách tờ để quy chủ — xem thôn này, tờ này còn bao
    nhiêu thửa cần quy chủ, thu hồ sơ, đơn ĐKĐĐ). step1_parcels = dem_phan_loai(parcels=), tracker_parcels = dem_so_theo_doi(parcels=), hamlet_sheets =
    config.read_sheet_villages, hamlets = mọi thôn của địa bàn (thôn chưa gán tờ vẫn có dòng 0). Chỉ thửa của file Bước 1 (danh sách phân loại);
    thửa chỉ có trong sổ (sheet HỒ SƠ OCR — người dùng chốt 09/11/2026: không cộng vào tổng) ra bảng riêng 'ngoai'. Tờ = phần trước '_'
    của Mã tờ-thửa (tờ BĐĐC 2 cấp); thôn theo hamlet_sheets, tờ chưa gán → thôn ''. Mỗi dòng: 'so_thua', 'con_quy_chu' (cần quy chủ chưa có
    tên), 'da_thu_gcn', 'da_nop_don', 'con_ho_so' (đã có chủ / đã quy chủ mà sổ chưa thu GCN, chưa nộp đơn); dòng 'ngoai' chỉ 'so_thua',
    'da_thu_gcn', 'da_nop_don'. Mỗi dòng còn 'to3' = {xã cũ: [tờ 3 cấp]} (tờ TRƯỚC quy đổi của các thửa trong tờ / thôn — người dùng
    yêu cầu 09/11/2026 hiện cả hai cấp). → {'to': [dòng tờ theo số tờ], 'thon': [dòng thôn theo thứ tự hamlets rồi hamlet_sheets, cuối là '' nếu
    có tờ chưa gán, kèm 'to': [tờ]], 'ngoai': {'to': [...], 'thon': [chỉ thôn có thửa]}}."""
    hamlet_of = {}
    for hamlet, items in hamlet_sheets.items():
        for sheet in items:
            hamlet_of.setdefault(config.normalize_sheet(sheet), hamlet)

    def sheet_of(parcel_code):
        return config.normalize_sheet(parcel_code.split('_', 1)[0]) if '_' in parcel_code else config.normalize_sheet(parcel_code)

    def add_sheet3(row, data):
        if data.get('to3'):
            items = row['to3'].setdefault(data.get('xa3') or '', [])
            if data['to3'] not in items:
                items.append(data['to3'])
    main_rows, outside = {}, {}
    for parcel_code, step1_row in step1_parcels.items():
        sheet = sheet_of(parcel_code)
        row = main_rows.setdefault(sheet, {'to': sheet, 'thon': hamlet_of.get(sheet, ''), 'so_thua': 0, 'con_quy_chu': 0, 'da_thu_gcn': 0,
                                'da_nop_don': 0, 'con_ho_so': 0, 'to3': {}})
        tracker_row = tracker_parcels.get(parcel_code) or {}
        add_sheet3(row, step1_row)
        row['so_thua'] += 1
        row['con_quy_chu'] += bool(step1_row['can'] and not step1_row['quy'])
        row['da_thu_gcn'] += bool(tracker_row.get('gcn'))
        row['da_nop_don'] += bool(tracker_row.get('don'))
        row['con_ho_so'] += bool(step1_row['quy'] and not tracker_row.get('gcn') and not tracker_row.get('don'))
    for parcel_code, tracker_row in tracker_parcels.items():
        if parcel_code in step1_parcels:
            continue
        sheet = sheet_of(parcel_code)
        row = outside.setdefault(sheet, {'to': sheet, 'thon': hamlet_of.get(sheet, ''), 'so_thua': 0, 'da_thu_gcn': 0, 'da_nop_don': 0, 'to3': {}})
        add_sheet3(row, tracker_row)
        row['so_thua'] += 1
        row['da_thu_gcn'] += bool(tracker_row.get('gcn'))
        row['da_nop_don'] += bool(tracker_row.get('don'))

    def sort_rows(data):
        for row in data.values():
            row['to3'] = {old_commune: sorted(items, key=lambda sheet: _sheet_key(sheet) + (sheet,)) for old_commune, items in sorted(row['to3'].items())}
        return sorted(data.values(), key=lambda row: _sheet_key(row['to']) + (row['to'],))

    def merge_sheet3(items):
        out = {}
        for row in items:
            for old_commune, to3 in row['to3'].items():
                out.setdefault(old_commune, [])
                out[old_commune] += [sheet for sheet in to3 if sheet not in out[old_commune]]
        return {old_commune: sorted(sheets, key=lambda sheet: _sheet_key(sheet) + (sheet,)) for old_commune, sheets in sorted(out.items())}

    def merged(to_rows, columns, include_empty):
        out = []
        for hamlet in list(dict.fromkeys(list(hamlets) + list(hamlet_sheets))) + ['']:
            items = [row for row in to_rows if row['thon'] == hamlet]
            if not items and (not hamlet or not include_empty):
                continue
            out.append({'thon': hamlet, 'to': [row['to'] for row in items] if hamlet == '' else list(hamlet_sheets.get(hamlet, ())), 'to3': merge_sheet3(items),
                        **{key: sum(row[key] for row in items) for key in columns}})
        return out
    to_rows, outside_rows = sort_rows(main_rows), sort_rows(outside)
    return {'to': to_rows, 'thon': merged(to_rows, ('so_thua', 'con_quy_chu', 'da_thu_gcn', 'da_nop_don', 'con_ho_so'), True),
            'ngoai': {'to': outside_rows, 'thon': merged(outside_rows, ('so_thua', 'da_thu_gcn', 'da_nop_don'), False)}}


def sheet3_text(sheet3_by_commune):
    """{xã cũ: [tờ 3 cấp]} → "Đan Hội: 18-19, 22; Vũ Xá: 5" (xã trống → chỉ dãy tờ)."""
    return '; '.join((f'{old_commune}: ' if old_commune else '') + config.sheet_range_string(items) for old_commune, items in sheet3_by_commune.items())


def old_hamlets_text(old_hamlets):
    """{thôn cũ: [tờ trước quy đổi]} (config.read_old_villages) → mỗi thôn cũ một dòng "Triệu: 26-27, 34" (không khai tờ → chỉ tên)."""
    return '\n'.join(name + (f': {config.sheet_range_string(items)}' if items else '') for name, items in old_hamlets.items())


def old_commune_for_old_hamlet(old_sheets, sheet2, conversion=None):
    """Mục 'xa_cu' của bảng quy đổi tờ ứng với một thôn cũ: old_sheets = tờ của thôn cũ (số tờ xã cũ, trước quy đổi), sheet2 = tờ 2 cấp của
    thôn mới chứa nó. Là mục đưa được nhiều tờ của thôn cũ nhất vào sheet2 (bằng nhau → mục đứng trước); địa bàn không có 'xa_cu' /
    không mục nào khớp → None. Sheet tờ bản đồ thôn cũ của báo cáo ngày cũng tra xã cũ bằng hàm này (17/11/2026)."""
    sheet2_set = {config.normalize_sheet(sheet) for sheet in sheet2}
    sheet_numbers = [int(sheet) for sheet in old_sheets if str(sheet).isdigit()]
    matches = [(sum(entry['to_tu'] <= sheet <= entry['to_den'] and str(sheet + entry['cong']) in sheet2_set for sheet in sheet_numbers), entry) for entry in (conversion or {}).get('xa_cu', ())]
    score, old_commune = max(matches, key=lambda match: match[0], default=(0, None))
    return old_commune if score else None


def add_old_hamlet_sheet3(sheet3_by_commune, old_hamlets, sheet2, conversion=None):
    """Tờ của các thôn cũ gộp vào một thôn chính là tờ 3 cấp của thôn đó (người dùng chốt 11/11/2026: cột Tờ 3 cấp phải đủ như cột Thôn
    cũ — trước chỉ gom từ thửa của file Bước 1 nên thiếu tờ không có thửa mang số 3 cấp và tờ chung hai thôn chỉ tính cho thôn đứng
    trước). sheet3_by_commune = {xã cũ: [tờ 3 cấp]} của dòng thôn, old_hamlets = {thôn cũ: [tờ trước quy đổi]}, sheet2 = tờ 2 cấp của thôn, conversion =
    config.SHEET_CONVERSION[địa bàn]. Xã cũ của một thôn cũ theo xa_cu_cua_thon_cu; không mục nào khớp → xã ''. → {xã cũ: [tờ]} đã gộp, xếp
    như theo_to_thon."""
    out = {old_commune: list(items) for old_commune, items in sheet3_by_commune.items()}
    for items in old_hamlets.values():
        old_commune = old_commune_for_old_hamlet(items, sheet2, conversion)
        target = out.setdefault(old_commune['ten'] if old_commune else '', [])
        target += [sheet for sheet in items if sheet not in target]
    return {old_commune: sorted(sheets, key=lambda sheet: _sheet_key(sheet) + (sheet,)) for old_commune, sheets in sorted(out.items()) if sheets}


def _step1_parcels(log):
    """Thửa Bước 1 của một phiên từ phan_loai.json (người dùng chốt 09/11/2026: tính CẢ thửa UBND — trước chỉ `ket_qua.tong_hop`, là số
    sau khi tách UBND, Cẩm Lý 21 517 thay vì 28 631): 'so_thua' = tong_hop + ubnd; 'co_chu' = Đất ở + Đất nông nghiệp có chủ
    (`buoc.phan_loai`; đã xử lý — đi tiếp luồng scan GCN / đơn ĐKĐĐ); 'can_quy_chu' = phần còn lại (Ở / NN chưa có chủ + UBND + Đất khác);
    log cũ không có `buoc.phan_loai` → hai số sau None."""
    result = log.get('ket_qua') if isinstance(log.get('ket_qua'), dict) else {}
    total, ubnd = result.get('tong_hop'), result.get('ubnd')
    if not isinstance(total, int):
        return {'so_thua': None, 'co_chu': None, 'can_quy_chu': None}
    parcel_count = total + (ubnd if isinstance(ubnd, int) else 0)
    classification = (log.get('buoc') or {}).get('phan_loai') if isinstance(log.get('buoc'), dict) else None
    if not isinstance(classification, dict):
        return {'so_thua': parcel_count, 'co_chu': None, 'can_quy_chu': None}
    owned_count = sum(int((classification.get(group) or {}).get('co_chu') or 0) for group in ('Đất ở', 'Đất nông nghiệp'))
    return {'so_thua': parcel_count, 'co_chu': owned_count, 'can_quy_chu': parcel_count - owned_count}


def empty_session(session_code):
    """Khuôn một phiên của cac_phien, chưa có bước nào."""
    return {'ma': session_code, 'loai': None, 'don_vi': '', 'ho_so': 0, 'dang_chay': False, 'lan_chay': [], 'ocr_luc': None,
            'ra_soat': None, 'ra_soat_luc': None, 'bao_cao': [], 'phan_loai': None, 'ma_da_kiem': set()}


def fill_ocr_session(session, summary, manifest, has_summary, count_records, fallback_time):
    """Điền phần Bước 4 của phiên `session` từ tong_ket / manifest ĐÃ ĐỌC (dict; thiếu → {}): loại (ocr / ddk theo tiền tố mã phiên), thôn, số
    hồ sơ (tong_ket 'ho_so', thiếu thì count_records()), các lần chạy, giờ OCR xong (thiếu trong tong_ket → fallback_time); chưa có tong_ket
    = đang chạy. Máy chủ trung tâm điền từ bảng phien_ocr bằng chính hàm này (trung_tam/routers/tien_do.py)."""
    session['loai'] = 'ddk' if session['ma'].startswith(config.DKDD_SESSION_PREFIX) else 'ocr'
    session['don_vi'] = _session_unit(session['ma'], summary, manifest)
    session['dang_chay'] = not has_summary
    session['ho_so'] = summary['ho_so'] if isinstance(summary.get('ho_so'), int) else count_records()
    session['lan_chay'] = [(when, int(run.get('ho_so_moi') or 0)) for run in (summary.get('lan_chay') or manifest.get('lan_chay') or [])
                     if isinstance(run, dict) and (when := _time(run.get('thoi_gian')))]
    session['ocr_luc'] = _time(summary.get('ocr_ket_thuc') or summary.get('thoi_gian')) or fallback_time


def list_sessions(paths):
    """Mọi phiên trong dot/ của địa bàn có Bước 1 hoặc Bước 4: [{'ma', 'loai' ('phan_loai' | 'ocr' | 'ddk'), 'don_vi', 'ho_so', 'dang_chay',
    'lan_chay' [(datetime, hồ sơ mới)], 'ocr_luc', 'ra_soat' {...} | None, 'ra_soat_luc', 'bao_cao' [...], 'phan_loai' {'luc', 'so_thua', 'co_chu', 'can_quy_chu'} | None,
    'ma_da_kiem' {mã hồ sơ có dòng Đã kiểm trong ra_soat.xlsx — đếm chờ bàn giao}}]."""
    out = []
    for entry in _subdirs(paths['BATCH_DIR']) if paths.get('BATCH_DIR') else []:
        try:
            session_paths = config.batch_folder(entry.name, paths['BATCH_DIR'])
        except ValueError:
            continue
        session = empty_session(entry.name)
        step1_file = session_paths['CLASSIFICATION'] / config.CLASSIFICATION_FILE
        if step1_file.is_file():
            log = _json(session_paths['CLASSIFICATION'] / 'phan_loai.json')
            session['loai'] = 'phan_loai'
            session['don_vi'] = config.nfc(str(log.get('tdp') or ''))
            session['phan_loai'] = {'luc': _time(log.get('thoi_gian')) or _mtime(step1_file), **_step1_parcels(log)}
        if session_paths['MANIFEST'].is_file() or session_paths['SUMMARY'].is_file() or session_paths['DOSSIER'].is_dir():
            fill_ocr_session(session, _json(session_paths['SUMMARY']), _json(session_paths['MANIFEST']), session_paths['SUMMARY'].is_file(), lambda: len(_subdirs(session_paths['DOSSIER'])),
                     _mtime(session_paths['SUMMARY']) or _mtime(session_paths['DOSSIER']))
            if session_paths['REVIEW'].is_file():
                session['ra_soat'] = review_status_counts(session_paths['REVIEW'], session['ma_da_kiem'])
                session['ra_soat_luc'] = _mtime(session_paths['REVIEW'])
            session['bao_cao'] = _reports(session_paths['REPORT'], session_paths['LOG'])
        if session['loai']:
            out.append(session)
    return out


def source_record_counts(paths):
    """{thôn: số thư mục hồ sơ} trong dau_vao/ho_so_quet/<thôn>/ (bỏ thư mục _cu_…); PDF rời ngay trong thư mục thôn không tính."""
    return {hamlet_dir.name: len(_subdirs(hamlet_dir)) for hamlet_dir in _subdirs(paths['INPUT_DOSSIER'])} if paths.get('INPUT_DOSSIER') else {}


def next_action(hamlet_row):
    """Câu 'việc tiếp theo' của một dòng thôn (từ theo_thon) — tiếng Việt, chỉ trỏ trang, không lệnh."""
    if hamlet_row['dang_chay']:
        return 'Bước 4 chưa xong — chờ chạy xong hoặc chạy lại ở trang Chạy bước OCR.'
    if not hamlet_row['da_ocr']:
        return f'{hamlet_row["ho_so"]} hồ sơ chưa OCR — chạy Bước 4 ở trang Chạy bước OCR.' if hamlet_row['ho_so'] else 'Chưa có hồ sơ quét.'
    sentences = []
    if hamlet_row['ho_so'] > hamlet_row['da_ocr']:
        sentences.append(f'{hamlet_row["ho_so"] - hamlet_row["da_ocr"]} hồ sơ mới chưa OCR — chạy Bước 4.')
    if hamlet_row['chua_kiem']:
        sentences.append(f'Rà soát {hamlet_row["chua_kiem"]} dòng Chưa kiểm ở trang Rà soát OCR.')
    if not hamlet_row['bao_cao']:
        sentences.append('Chưa xuất báo cáo — Bước 5 ở trang Chạy bước OCR.' if hamlet_row['chua_kiem'] else
                   'Đã rà soát xong — xuất báo cáo Bước 5 ở trang Chạy bước OCR.')
    else:
        report = hamlet_row['bao_cao']
        waiting = hamlet_row.get('cho_ban_giao')           # sổ bàn giao (14/11/2026); None = không có số liệu sổ → câu như trước
        if report['dat'] is False:
            sentences.append('Báo cáo gần nhất chưa đạt — sửa rồi xuất lại Bước 5.')
        elif waiting:
            sentences.append(f'Còn {waiting} hồ sơ đã kiểm chờ bàn giao — xuất Bước 5 (Phạm vi: chỉ hồ sơ chưa bàn giao), mang đi rồi bấm '
                       'Đánh dấu đã bàn giao ở bảng Báo cáo đã xuất.')
        elif hamlet_row['ra_soat_luc'] and report['luc'] and hamlet_row['ra_soat_luc'] > report['luc'] + timedelta(minutes=1):
            sentences.append('Bảng rà soát sửa sau lần xuất báo cáo — xuất lại Bước 5 để báo cáo và sổ theo kịp.')
        elif waiting == 0 and hamlet_row.get('da_ban_giao') and not sentences:
            sentences.append(f'Đã bàn giao hết {hamlet_row["da_ban_giao"]} hồ sơ đã kiểm.')
        elif not sentences:
            sentences.append('Báo cáo đạt — bàn giao file và thư mục hồ sơ.')
    return ' '.join(sentences)


def handover_ledger(paths):
    """Sổ bàn giao báo cáo Bước 5 của địa bàn (scripts/ban_giao.py, 14/11/2026) → ({khoa mã hồ sơ: lần bàn giao mới nhất} | None khi chưa
    có sổ, câu lỗi | ''). Sổ hỏng → (None, câu) — trang chỉ cảnh báo."""
    import ban_giao                              # scripts/ trong sys.path qua core.paths
    ledger_path = ban_giao.ledger_path(paths)
    if not ledger_path.exists():
        return None, ''
    try:
        return ban_giao.latest_by_record(ban_giao.read_entries(ledger_path)), ''
    except ValueError as error:
        return None, str(error)


def hamlet_rows(paths, sessions=None, handover=None):
    """Mỗi thôn (thon.json + thôn có thư mục hồ sơ / phiên OCR) một dòng: {'thon', 'ho_so', 'da_ocr', 'dang_chay', 'dong', 'da_kiem',
    'chua_kiem', 'loai_bo', 'bao_cao' (gần nhất | None), 'so_bao_cao', 'ra_soat_luc', 'ocr_luc', 'phien' [mã], 'don' {'ho_so', 'dong',
    'da_kiem', 'chua_kiem'} | None, 'da_ban_giao', 'cho_ban_giao', 'viec'}. Phiên đơn ĐKĐĐ (ddk_) ghi riêng ở 'don', không cộng vào hồ sơ
    GCN. handover (handover_count, 14/11/2026): 'da_ban_giao' = hồ sơ trong sổ thuộc thôn (cột Thôn của sổ, hoặc Phiên là ocr_ / ddk_ của
    thôn), 'cho_ban_giao' = hồ sơ có dòng Đã kiểm ở phiên ocr_ / ddk_ của thôn mà chưa có trong sổ; handover None → cả hai None."""
    return hamlet_rows_from(config.read_villages(paths['VILLAGE_PATH']), source_record_counts(paths), list_sessions(paths) if sessions is None else sessions, handover)


def hamlet_rows_from(hamlets, source_counts, sessions, handover=None):
    """Phần tính của theo_thon từ dữ liệu ĐÃ ĐỌC: hamlets = thôn khai của địa bàn (config.read_villages), source_counts = ho_so_nguon, sessions =
    cac_phien. Máy chủ trung tâm tính từ CSDL bằng chính hàm này (trung_tam/routers/tien_do.py)."""
    import ban_giao
    names = {}                                     # normalize_tdp → tên hiện (thứ tự: thon.json, thư mục nguồn, phiên)
    for name in list(hamlets) + list(source_counts) + [session['don_vi'] for session in sessions if session['loai'] in ('ocr', 'ddk')]:
        if name:
            names.setdefault(config.normalize_tdp(name), name)
    out = []
    for key, name in names.items():
        row = {'thon': name, 'ho_so': sum(count for hamlet_name, count in source_counts.items() if config.normalize_tdp(hamlet_name) == key), 'da_ocr': 0, 'dang_chay': False,
             'dong': 0, 'da_kiem': 0, 'chua_kiem': 0, 'loai_bo': 0, 'bao_cao': None, 'so_bao_cao': 0, 'ra_soat_luc': None,
             'ocr_luc': None, 'phien': [], 'don': None}
        for session in sessions:
            if session['loai'] not in ('ocr', 'ddk') or config.normalize_tdp(session['don_vi']) != key:
                continue
            row['phien'].append(session['ma'])
            review = session['ra_soat'] or {}
            if session['loai'] == 'ddk':
                row['don'] = {'ho_so': session['ho_so'], 'dong': review.get('dong', 0), 'da_kiem': review.get(CHECKED, 0) + review.get(EXCLUDED, 0),
                            'chua_kiem': review.get(UNCHECKED, 0), 'bao_cao': session['bao_cao'][-1] if session['bao_cao'] else None}
                continue
            row['da_ocr'] += session['ho_so']
            row['dang_chay'] |= session['dang_chay']
            row['dong'] += review.get('dong', 0)
            row['da_kiem'] += review.get(CHECKED, 0)
            row['chua_kiem'] += review.get(UNCHECKED, 0)
            row['loai_bo'] += review.get(EXCLUDED, 0)
            row['so_bao_cao'] += len(session['bao_cao'])
            if session['bao_cao'] and (row['bao_cao'] is None or (session['bao_cao'][-1]['luc'] or datetime.min) > (row['bao_cao']['luc'] or datetime.min)):
                row['bao_cao'] = session['bao_cao'][-1]
            for field in ('ra_soat_luc', 'ocr_luc'):
                if session[field] and (row[field] is None or session[field] > row[field]):
                    row[field] = session[field]
        row['da_ban_giao'] = row['cho_ban_giao'] = None
        if handover is not None:
            session_codes = set(row['phien'])
            row['da_ban_giao'] = sum(1 for entry in handover.values() if config.normalize_tdp(entry.get('thon') or '') == key or entry.get('phien') in session_codes)
            checked = {ban_giao.record_key(code) for session in sessions if session['ma'] in session_codes for code in session.get('ma_da_kiem') or ()}
            row['cho_ban_giao'] = len(checked - set(handover))
        row['viec'] = next_action(row)
        out.append(row)
    return out


def compute_progress(locality, root=None):
    """Số liệu tiến độ đầy đủ của một địa bàn → {'dia_ban', 'ten', 'phien', 'thon', 'so' (dem_so_theo_doi | None), 'bao_cao_gom'
    [báo cáo trong bao_cao_ocr/], 'tong' {... 'da_ban_giao', 'cho_ban_giao' — sổ bàn giao, None khi chưa có sổ}, 'loi_ban_giao' (câu khi
    sổ bàn giao hỏng), 'phan_loai' (phan_loai_dia_ban | None — các nhóm Bước 1 và đã quy chủ, 09/11/2026),
    'theo_to' (theo_to_thon | None — còn quy chủ / thu hồ sơ / đơn theo tờ bản đồ và thôn; thêm 'old_village' = config.read_old_villages, 'to3'
    của dòng thôn gộp thêm tờ của thôn cũ — them_to3_thon_cu),
    'su_kien' [...] (xem su_kien), 'cap_nhat' datetime | None (mốc mới nhất trong các nguồn), 'co_du_lieu' bool}."""
    paths = locality_paths(locality, root)
    sessions = list_sessions(paths)
    handover, handover_error = handover_ledger(paths)
    hamlet_list = hamlet_rows(paths, sessions, handover)
    tracker_parcels, step1_parcels = {}, {}
    tracker = tracker_counts(paths['TRACKING_PATH'], tracker_parcels)
    combined_reports = _reports(paths['OCR_REPORT_DIR'], Path(paths['OCR_REPORT_DIR']) / 'log')
    classification = locality_classification(paths, sessions, step1_parcels)
    by_sheet = locality_by_sheet(step1_parcels, tracker_parcels, config.read_sheet_villages(paths['VILLAGE_PATH']), config.read_villages(paths['VILLAGE_PATH']),
                              config.read_old_villages(paths['VILLAGE_PATH']), config.convert_sheet(locality, paths['LOCALITY_PATH']))
    return assemble_progress(paths['LOCALITY'], ' › '.join(config.accented_name(paths['LOCALITY'], root=root or config.DATA_ROOT)), sessions, hamlet_list, tracker, combined_reports,
                    classification, by_sheet, handover, handover_error)


def locality_by_sheet(step1_parcels, tracker_parcels, hamlet_sheets, hamlets, old_hamlets, conversion):
    """Khối 'theo_to' của tinh() từ dữ liệu ĐÃ ĐỌC: theo_to_thon + 'old_village' (thôn cũ gộp vào từng thôn — config.read_old_villages,
    11/11/2026) + tờ của thôn cũ gộp vào 'to3' của dòng thôn (conversion = config.convert_sheet của địa bàn). Không thửa nào → None."""
    if not (step1_parcels or tracker_parcels):
        return None
    by_sheet = by_sheet_and_hamlet(step1_parcels, tracker_parcels, hamlet_sheets, hamlets)
    by_sheet['thon_cu'] = old_hamlets
    for row in by_sheet['thon']:                                          # tờ của thôn cũ = tờ 3 cấp của thôn
        if old_hamlets.get(row['thon']):
            row['to3'] = add_old_hamlet_sheet3(row['to3'], old_hamlets[row['thon']], row['to'], conversion)
    return by_sheet


def assemble_progress(locality, name, sessions, hamlet_list, tracker, combined_reports, classification_detail, by_sheet, handover, handover_error=''):
    """Kết quả của tinh() từ các phần ĐÃ TÍNH (sessions = cac_phien, hamlet_list = theo_thon, tracker = dem_so_theo_doi, combined_reports = báo cáo gom cả xã,
    classification_detail = phan_loai_dia_ban, by_sheet = theo_to_dia_ban, handover = handover_count). Máy chủ trung tâm dựng các phần đó từ CSDL rồi gọi
    chính hàm này (trung_tam/routers/tien_do.py)."""
    classification = [p['phan_loai'] for p in sessions if p['phan_loai']]
    total = {'thua_buoc1': sum(item['so_thua'] or 0 for item in classification) or None,
            'b1_da_quy_chu': classification_detail['tong']['da_quy_chu'] if classification_detail else None,
            'b1_co_chu': sum(item['co_chu'] or 0 for item in classification) if any(item['co_chu'] is not None for item in classification) else None,
            'b1_can_quy_chu': sum(item['can_quy_chu'] or 0 for item in classification) if any(item['can_quy_chu'] is not None for item in classification) else None,
            'ho_so': sum(row['ho_so'] for row in hamlet_list),
            'da_ocr': sum(row['da_ocr'] for row in hamlet_list), 'dong': sum(row['dong'] for row in hamlet_list), 'da_kiem': sum(row['da_kiem'] for row in hamlet_list),
            'chua_kiem': sum(row['chua_kiem'] for row in hamlet_list), 'loai_bo': sum(row['loai_bo'] for row in hamlet_list),
            'so_bao_cao': sum(row['so_bao_cao'] for row in hamlet_list) + len(combined_reports),
            'thon_co_bao_cao': sum(1 for row in hamlet_list if row['bao_cao']), 'so_thon': len(hamlet_list),
            'don_ho_so': sum(row['don']['ho_so'] for row in hamlet_list if row['don']),
            'don_chua_kiem': sum(row['don']['chua_kiem'] for row in hamlet_list if row['don']),
            'so_thua': tracker['so_thua'] if tracker else None, 'da_thu_gcn': tracker['da_thu_gcn'] if tracker else None,
            'don_da_nop': tracker['don_da_nop'] if tracker else None,
            'ngoai_so_thua': tracker['ngoai']['so_thua'] if tracker else None, 'ngoai_da_thu_gcn': tracker['ngoai']['da_thu_gcn'] if tracker else None,
            # sổ bàn giao (14/11/2026): None khi chưa có sổ / sổ hỏng; đã bàn giao = mọi hồ sơ trong sổ (cả thôn đã bỏ khỏi danh sách)
            'da_ban_giao': len(handover) if handover is not None else None,
            'cho_ban_giao': sum(row['cho_ban_giao'] for row in hamlet_list) if handover is not None else None}
    marks = [item['luc'] for item in classification] + [row['ocr_luc'] for row in hamlet_list] + [row['ra_soat_luc'] for row in hamlet_list] +\
          [report['luc'] for row in hamlet_list for report in ([row['bao_cao']] if row['bao_cao'] else [])] + [report['luc'] for report in combined_reports] + ([tracker['luc']] if tracker else [])
    marks = [mark for mark in marks if mark]
    return {'dia_ban': locality, 'ten': name, 'phien': sessions,
            'thon': hamlet_list, 'so': tracker, 'bao_cao_gom': combined_reports, 'tong': total, 'phan_loai': classification_detail, 'theo_to': by_sheet, 'su_kien': events(sessions, combined_reports), 'cap_nhat': max(marks) if marks else None,
            'co_du_lieu': bool(sessions or tracker or hamlet_list), 'loi_ban_giao': handover_error}


def all_localities_progress(root=None):
    """tinh() cho mọi địa bàn trong data/ (config.list_localities), theo tên."""
    return [compute_progress(locality, root) for locality in config.list_localities(root or config.DATA_ROOT)]


# ----------------------------------------------------------------------------
# Chuỗi thời gian: sự kiện có mốc giờ và gom theo kỳ
# ----------------------------------------------------------------------------
def events(sessions, combined_reports=()):
    """Sự kiện có mốc giờ → [{'luc': datetime, 'loai': 'ocr' | 'bao_cao' | 'phan_loai', 'thon': tên, 'so': n}]. 'ocr': mỗi lần chạy Bước
    4 (hồ sơ mới; phiên đơn ĐKĐĐ ghi thôn '<thôn> (đơn)'); 'bao_cao': mỗi lần xuất báo cáo Bước 5 (so = 1 — cùng một phiên xuất lại
    nhiều lần là cùng những dòng đó, không cộng dòng); 'phan_loai': mỗi phiên Bước 1 (số thửa). Báo cáo gom cả xã ghi thôn '(cả xã)'."""
    out = []
    for session in sessions:
        hamlet = session['don_vi'] + (' (đơn)' if session['loai'] == 'ddk' else '')
        for when, count in session['lan_chay']:
            if count:
                out.append({'luc': when, 'loai': 'ocr', 'thon': hamlet, 'so': count})
        for report in session['bao_cao']:
            if report['luc']:
                out.append({'luc': report['luc'], 'loai': 'bao_cao', 'thon': hamlet, 'so': 1})
        if session['phan_loai'] and session['phan_loai']['luc']:
            out.append({'luc': session['phan_loai']['luc'], 'loai': 'phan_loai', 'thon': session['don_vi'] or '(cả xã)', 'so': session['phan_loai']['so_thua'] or 0})
    for report in combined_reports:
        if report['luc']:
            out.append({'luc': report['luc'], 'loai': 'bao_cao', 'thon': '(cả xã)', 'so': 1})
    return sorted(out, key=lambda event: event['luc'])


def period_start(day, period):
    """Ngày đầu kỳ chứa `day`: tuần = thứ Hai, tháng = mùng 1."""
    day = day.date() if isinstance(day, datetime) else day
    return day - timedelta(days=day.weekday()) if period == 'tuan' else day.replace(day=1)


def period_label(start, period):
    """Nhãn kỳ cho trục: tuần 'T45 · 02/11' (số tuần ISO + thứ Hai), tháng '11/2026'."""
    return f'T{start.isocalendar()[1]:02d} · {start:%d/%m}' if period == 'tuan' else f'{start:%m/%Y}'


def periods_between(start, end, period):
    """Mọi kỳ từ kỳ chứa `start` tới kỳ chứa `end` (kể cả kỳ không có sự kiện, để trục không nhảy cóc)."""
    current, last, out = period_start(start, period), period_start(end, period), []
    while current <= last:
        out.append(current)
        current = current + timedelta(days=7) if period == 'tuan' else (current.replace(month=current.month + 1) if current.month < 12 else current.replace(year=current.year + 1, month=1))
    return out


def group_events(all_events, kind, period, until=None):
    """Sự kiện một loại gom theo kỳ và thôn → {'ky': [nhãn kỳ…], 'thon': [tên…], 'bang': [{'Kỳ', 'Thôn', 'Số'}…] (mọi kỳ × mọi thôn, 0 khi
    không có), 'cong_don': [(nhãn kỳ, tổng cộng dồn)]}; không có sự kiện → None. until: ngày cuối trục (mặc định hôm nay)."""
    events = [event for event in all_events if event['loai'] == kind]
    if not events:
        return None
    until = until or datetime.now(timezone(timedelta(hours=7))).date()
    periods = periods_between(min(event['luc'] for event in events), max(until, max(event['luc'] for event in events).date()), period)
    hamlets = sorted({event['thon'] for event in events}, key=str.casefold)
    counts = Counter()
    for event in events:
        counts[(period_start(event['luc'], period), event['thon'])] += event['so']
    table = [{'Kỳ': period_label(period_begin, period), 'Thôn': hamlet, 'Số': counts[(period_begin, hamlet)]} for period_begin in periods for hamlet in hamlets]
    cumulative, total = [], 0
    for period_begin in periods:
        total += sum(counts[(period_begin, hamlet)] for hamlet in hamlets)
        cumulative.append((period_label(period_begin, period), total))
    return {'ky': [period_label(period_begin, period) for period_begin in periods], 'thon': hamlets, 'bang': table, 'cong_don': cumulative}


# ----------------------------------------------------------------------------
# Mốc chụp hàng ngày cho số không có mốc giờ (rà soát, sổ theo dõi)
# ----------------------------------------------------------------------------
def snapshot_dir(paths):
    return Path(paths['LOCALITY_DIR']) / SNAPSHOT_DIR_NAME


def write_snapshot(result, root=None, today=None):
    """Ghi mốc hôm nay của địa bàn (result = tinh()) vào <địa bàn>/tien_do/moc_<ngày>.json: {'luc', 'tong' {da_kiem, chua_kiem, loai_bo, dong,
    da_ocr, da_thu_gcn, don_da_nop, so_thua (sheet THEO DÕI), ngoai_so_thua, ngoai_da_thu_gcn (sheet HỒ SƠ OCR)}, 'thon' {tên: {da_kiem,
    chua_kiem, da_ocr}}}. Cùng ngày ghi đè (giữ bản mới nhất trong
    ngày); không có dữ liệu thì không ghi. Trả về đường dẫn đã ghi hoặc None. Lỗi ghi (ổ chỉ đọc) bỏ qua — trang vẫn hiện số liệu."""
    if not result['co_du_lieu']:
        return None
    today = today or datetime.now(timezone(timedelta(hours=7))).date()
    snap_dir = snapshot_dir(locality_paths(result['dia_ban'], root))
    try:
        snapshot_file = snap_dir / f'moc_{today:%Y-%m-%d}.json'
        config.write_json(snapshot_file, snapshot_content(result))     # ghi tạm + os.replace: lỗi giữa chừng không để mốc cụt (doc_moc bỏ cả ngày đó)
        return snapshot_file
    except OSError:
        return None


def snapshot_content(result, at=None):
    """Nội dung một mốc chụp của địa bàn (kq = tinh()) — phần của chup_moc không đụng file; `at` = giờ chụp (mặc định giờ máy). Máy chủ
    trung tâm ghi chính nội dung này vào bảng tien_do_moc (trung_tam/routers/tien_do.py)."""
    total = result['tong']
    return {'luc': (at or datetime.now()).isoformat(timespec='seconds'),
            'tong': {key: total[key] for key in ('da_kiem', 'chua_kiem', 'loai_bo', 'dong', 'da_ocr', 'da_thu_gcn', 'don_da_nop', 'so_thua',
                                       'ngoai_so_thua', 'ngoai_da_thu_gcn', 'b1_da_quy_chu')},
            'thon': {row['thon']: {'da_kiem': row['da_kiem'], 'chua_kiem': row['chua_kiem'], 'da_ocr': row['da_ocr']} for row in result['thon']}}


def read_snapshots(paths):
    """Mọi mốc đã chụp của địa bàn → [(date, dict)] theo ngày; file hỏng bỏ qua."""
    snap_dir, out = snapshot_dir(paths), []
    for snapshot_file in sorted(snap_dir.glob('moc_*.json')) if snap_dir.is_dir() else []:
        try:
            day = date.fromisoformat(snapshot_file.stem[4:])
        except ValueError:
            continue
        data = _json(snapshot_file)
        if data.get('tong'):
            out.append((day, data))
    return out


SNAPSHOT_METRICS = (('da_kiem', 'Dòng đã kiểm'), ('da_thu_gcn', 'Thửa đã thu GCN (sổ)'), ('don_da_nop', 'Thửa đã nộp đơn ĐKĐĐ (sổ)'),
              ('da_ocr', 'Hồ sơ đã OCR'), ('b1_da_quy_chu', 'Thửa đã quy chủ (Bước 1)'))


def snapshot_series(marks, period):
    """Mốc đã chụp → chuỗi theo ngày và bảng tăng theo kỳ: {'ngay': [{'Ngày': date, <nhãn chỉ số>: n…}], 'ky': [{'Kỳ', <nhãn>: tăng trong
    kỳ…}]} — tăng = mốc cuối kỳ trừ mốc cuối kỳ trước (kỳ đầu so với 0 không có nghĩa → so với chính mốc đầu, bằng 0). Rỗng → None."""
    if not marks:
        return None
    days = [{'Ngày': day, **{label: (data['tong'].get(key) or 0) for key, label in SNAPSHOT_METRICS}} for day, data in marks]
    last = {}
    for day, data in marks:                                      # mốc cuối của mỗi kỳ
        last[period_start(day, period)] = data['tong']
    previous, table = None, []
    for period_begin in periods_between(marks[0][0], marks[-1][0], period):
        total = last.get(period_begin)
        if total is None:
            continue
        table.append({'Kỳ': period_label(period_begin, period), **{label: (total.get(column) or 0) - ((previous or total).get(column) or 0) for column, label in SNAPSHOT_METRICS}})
        previous = total
    return {'ngay': days, 'ky': table}


def data_fingerprint(locality, root=None):
    """Mốc đổi của dữ liệu địa bàn — khóa nhớ đệm của trang: mtime sổ, thư mục nguồn, từng thư mục phiên và tong_ket / ra_soat / bao_cao
    bên trong (vài chục stat, không đọc file)."""
    paths = locality_paths(locality, root)
    import ban_giao
    items = [paths['TRACKING_PATH'], paths['INPUT_DOSSIER'], paths['VILLAGE_PATH'], paths['OCR_REPORT_DIR'], paths['BATCH_DIR'], ban_giao.ledger_path(paths)]   # + sổ bàn giao
    if paths.get('OCR_REPORT_DIR'):            # báo cáo gom nằm trong thư mục ngày: mỗi lần xuất ghi file kiểm vào bao_cao_ocr/log/
        items.append(Path(paths['OCR_REPORT_DIR']) / 'log')
    for entry in _subdirs(paths['BATCH_DIR']) if paths.get('BATCH_DIR') else []:
        items += [entry, entry / 'tong_ket.json', entry / 'manifest.json', config.review_table(entry), entry / 'bao_cao', entry / 'log', entry / 'phan_loai' / config.CLASSIFICATION_FILE]
    out = []
    for path in items:
        try:
            out.append((str(path), Path(path).stat().st_mtime))
        except OSError:
            pass
    return tuple(out)
