"""
Đọc và ghi sổ theo dõi THEO_DOI_GCN.xlsx cho màn Sổ theo dõi: chỉ sửa cột vàng (MANUAL_COLUMNS) theo khóa
"Mã tờ-thửa", giữ nguyên công thức cột Kiểm tra, dropdown, màu, độ rộng, sheet khác; sao lưu trước khi ghi.
Quy tắc cột/dropdown lấy từ scripts/2_gcn_tracker.py (không chép lại).
"""

import re
import threading
import unicodedata
from pathlib import Path

import openpyxl

from core import paths
import loi_rust
from excel_io import row_nhanh  # noqa: E402 — core.paths đưa scripts/ vào sys.path

T = paths.load_script('2_gcn_tracker.py')
KEY = 'Mã tờ-thửa'


def _text(value):
    """Chuỗi so / ghi: NFC + bỏ khoảng trắng hai đầu — ô sổ gõ dấu tổ hợp khớp dropdown, tiêu đề và giá trị người sửa trên web."""
    return '' if value is None else unicodedata.normalize('NFC', str(value)).strip()


SEARCH_COLUMNS = (KEY, 'Thông tin chủ', 'Chủ sử dụng xác minh', T.DOSSIER_GCN, T.DKDD_FORM)     # ô Tìm của trang Sổ theo dõi


def search_key(record):
    """Khóa cho ô Tìm của trang Sổ theo dõi: COT_TIM (mã tờ-thửa, chủ BĐĐC, chủ xác minh, mã hồ sơ GCN/GT, mã đơn ĐKĐĐ) gấp dấu
    (config.unaccented) — gõ có dấu hay không, dấu gộp hay dấu rời đều khớp; tính một lần lúc nạp (loader có cache)."""
    return paths.config.unaccented(' '.join(str(record.get(column, '') or '') for column in SEARCH_COLUMNS))


# Nhãn sheet và các cột ẩn sẵn của trang Sổ theo dõi — dùng chung cho máy chủ giao diện trên máy (ui/api/routers/so_theo_doi.py) và máy chủ
# trung tâm (trung_tam/routers/so_theo_doi.py trả kèm để trang không chép lại hằng)
SHEET_LABELS = {T.TRACKER_SHEET: 'Thửa phân loại', T.OCR_SHEET: 'Hồ sơ OCR'}
DEFAULT_HIDDEN_COLUMNS = ('Loại đất', 'Sheet nguồn', 'Chủ sử dụng xác minh', 'Tình trạng cấp GCN', T.SESSION_GCN, T.SESSION_DKDD)
SUBMISSION_FILTERS = ['(tất cả)', 'Đã nộp', 'Chưa nộp']     # hai ô lọc của trang Sổ theo dõi (06/11/2026, thay Xác minh chủ / Tình trạng cấp GCN)


def certificate_submitted(record):
    """Thửa đã nộp hồ sơ GCN/GT: có mã ở "Hồ sơ GCN/GT" hoặc "Đã thu GCN" = Đã thu GCN (Bước 5 ghi cả hai; người nhập tay có thể chỉ
    đánh một ô)."""
    return bool(_text(record.get(T.DOSSIER_GCN))) or _text(record.get(T.COLLECTED_GCN)) == T.COLLECTED_GCN


def form_submitted(record):
    """Thửa đã nộp đơn ĐKĐĐ (chưa có GCN): có mã ở "Đơn ĐKĐĐ" hoặc "Đã thu CCCD" = Đã thu CCCD (Bước 5 ghi cả hai cho dòng đơn)."""
    return bool(_text(record.get(T.DKDD_FORM))) or _text(record.get(T.COLLECTED_CCCD)) == T.COLLECTED_CCCD


def matches_submission_filters(record, certificate_filter, form_filter, either=False):
    """Dòng khớp hai ô lọc LOC_NOP của trang Sổ theo dõi (Hồ sơ GCN/GT, Đơn ĐKĐĐ). either (ô tích Một trong hai, 21/11/2026): khớp MỘT
    trong hai ô thay vì cả hai — chỉ khi cả hai ô đều đang lọc (một ô "(tất cả)" thì như thường): Đã nộp + Đã nộp = đã thu ít nhất một
    loại hồ sơ."""
    def matches(filter_value, submitted):
        return filter_value == SUBMISSION_FILTERS[0] or (filter_value == 'Đã nộp') == submitted
    certificate_matches = matches(certificate_filter, certificate_submitted(record))
    form_matches = matches(form_filter, form_submitted(record))
    if either and SUBMISSION_FILTERS[0] not in (certificate_filter, form_filter):
        return certificate_matches or form_matches
    return certificate_matches and form_matches


# Cột Mở hồ sơ (máy) / Xem hồ sơ (máy chủ trung tâm) của trang Sổ theo dõi đọc các cột này — một quy tắc cho cả hai nơi (17/11/2026)
OPEN_RECORD_COLUMNS = (T.DOSSIER_GCN, T.SESSION_GCN, T.DKDD_FORM, T.SESSION_DKDD)


def open_record_target(record):
    """(mã, phiên) để mở bộ hồ sơ của dòng: Hồ sơ GCN/GT + Phiên GCN/GT, không có thì Đơn ĐKĐĐ + Phiên ĐKĐĐ; không mã → None (D.198).
    Tính trên giá trị ĐÃ LƯU (B29)."""
    for code_column, session_column in ((T.DOSSIER_GCN, T.SESSION_GCN), (T.DKDD_FORM, T.SESSION_DKDD)):
        code, session = str(record.get(code_column) or '').strip(), str(record.get(session_column) or '').strip()
        if code:
            return code, session
    return None


# ---- sắp theo cột của trang Sổ theo dõi: dùng chung cho máy chủ giao diện trên máy và máy chủ trung tâm (16/11/2026)
_NUMBER_RE = re.compile(r'^-?\d+(?:[.,]\d+)?$')
_DIGITS_RE = re.compile(r'(\d+)')


@loi_rust.choose('khoa_sap')
def sort_key(value):
    """Khóa sắp một ô (13/11/2026, bảng dùng chung — sắp xếp như BangDuLieu): ô trống → None (luôn xuống cuối, kể cả khi giảm dần);
    số (kể cả "1,5") → (0, số); chữ → (1, chữ không dấu, chữ thường, các đoạn số so theo giá trị: "Tờ 2" trước "Tờ 10")."""
    text = str(value).strip() if value is not None else ''
    if not text:
        return None
    if _NUMBER_RE.match(text):
        return (0, float(text.replace(',', '.')), ())
    return (1, 0.0, tuple((0, int(part), '') if part.isdigit() else (1, 0, part)
                          for part in _DIGITS_RE.split(paths.config.unaccented(text)) if part))


def sort_records(records, column, descending):
    """Sắp các dòng đã lọc theo cột (ổn định: cùng giá trị giữ thứ tự trong sổ); ô trống luôn cuối."""
    keyed = [(sort_key(record.get(column)), index, record) for index, record in enumerate(records)]
    filled = sorted((item for item in keyed if item[0] is not None), key=lambda item: (item[0], item[1]))
    if descending:
        filled = sorted(filled, key=lambda item: item[0], reverse=True)
    return [record for _, _, record in filled] + [record for sort_key, _, record in keyed if sort_key is None]


def missing_columns(headers):
    """Cột của cấu trúc sổ hiện hành (trừ Kiểm tra) không có trong dòng tiêu đề — sổ cấu trúc cũ chưa chạy Bước 2 để chuyển."""
    present = {_text(header) for header in headers}
    return [column for column in T.ALL_COLUMNS if column != T.CHECK_COLUMN and column not in present]


# Các cột check_rules đọc — máy chủ trung tâm chỉ lấy đúng các ô này của cả sổ khi lọc "Chỉ dòng có cảnh báo" / sắp theo cột Kiểm tra
CHECK_COLUMNS = ('Tình trạng cấp GCN', 'Đã thu GCN', 'Tình trạng giấy', 'Lý do chưa thu', 'Xác minh chủ', 'Chủ sử dụng xác minh')


def check_rules(row):
    """Ba quy tắc của công thức cột Kiểm tra trong write_tracker (openpyxl không tính công thức nên tính lại ở đây)."""
    if _text(row.get('Tình trạng cấp GCN')) == 'Chưa cấp' and _text(row.get('Đã thu GCN')) != 'Không áp dụng':
        return 'Chưa cấp GCN → Đã thu GCN phải là Không áp dụng'
    if _text(row.get('Tình trạng giấy')) == 'Báo mất' and _text(row.get('Lý do chưa thu')) == '':
        return 'Báo mất: ghi lý do chưa thu, không đánh Không áp dụng'
    if _text(row.get('Xác minh chủ')) == 'Đã xác minh' and _text(row.get('Chủ sử dụng xác minh')) == '':
        return 'Đã xác minh nhưng trống chủ sử dụng'
    return ''


def parcel_sheets(path):
    """Các sheet thửa có trong sổ .xlsx, theo thứ tự T.SHEETS_PARCEL (THEO DÕI, HỒ SƠ OCR) — ô chọn sheet của trang Sổ theo dõi."""
    workbook = openpyxl.load_workbook(path, read_only=True)
    try:
        return [sheet_name for sheet_name in T.SHEETS_PARCEL if sheet_name in workbook.sheetnames]
    finally:
        workbook.close()


def load(path, missing=None, sheet=None):
    """→ (danh sách dict theo ALL_COLUMNS, mtime) của sheet thửa `sheet` (mặc định THEO DÕI; HỒ SƠ OCR — 06/11/2026). Giá trị chuỗi NFC
    (T.normalize_register, như load_kho đọc Sheet đã NFC); Kiểm tra tính lại bằng check_rules. missing (list): nhận thêm các cột sổ chưa có
    (cot_thieu — sổ cấu trúc cũ; ô của chúng để trống). Sổ không có sheet THEO DÕI (đổi tên / xóa trong Excel) → ValueError có câu
    cách xử lý; không có sheet HỒ SƠ OCR → danh sách rỗng."""
    path = Path(path)
    sheet = sheet or T.TRACKER_SHEET
    workbook = openpyxl.load_workbook(path, read_only=True, data_only=True)
    if sheet not in workbook.sheetnames:
        workbook.close()
        if sheet != T.TRACKER_SHEET:
            return [], path.stat().st_mtime
        raise ValueError(f'Sổ {path.name} không có sheet "{T.TRACKER_SHEET}" (đã đổi tên hoặc xóa trong Excel?) — mở bằng Excel đặt lại '
                         f'tên sheet "{T.TRACKER_SHEET}" (hoặc lấy bản trong theo_doi/sao_luu/) rồi tải lại trang (F5).')
    worksheet = workbook[sheet]
    rows = row_nhanh(workbook, worksheet)
    if rows is None:
        rows = list(worksheet.iter_rows(values_only=True))
    workbook.close()          # read_only giữ file mở → Windows không cho ghi đè sau đó
    if not rows:
        return [], path.stat().st_mtime
    header = [_text(cell) for cell in rows[0]]
    if missing is not None:
        missing += missing_columns(header)
    records = []
    for row in rows[1:]:
        if all(value in (None, '') for value in row):
            continue
        row_by_column = dict(zip(header, row))
        record = {column: T.normalize_register(row_by_column.get(column)) for column in T.ALL_COLUMNS if column != T.CHECK_COLUMN}
        record[T.CHECK_COLUMN] = check_rules(record)
        records.append(record)
    return records, path.stat().st_mtime


def diff(original, edited):
    """So hai danh sách dict (cùng thứ tự, cùng khóa) → {Mã tờ-thửa: {cột vàng: giá trị mới}}."""
    by_key = {record[KEY]: record for record in original}
    changes = {}
    for edited_record in edited:
        original_record = by_key.get(edited_record[KEY])
        if original_record is None:
            continue
        column_changes = {column: _text(edited_record.get(column)) for column in T.MANUAL_COLUMNS
                          if _text(edited_record.get(column)) != _text(original_record.get(column))}
        if column_changes:
            changes[edited_record[KEY]] = column_changes
    return changes


def validate(changes):
    """Từ chối cột không phải cột vàng và giá trị ngoài dropdown. → danh sách lỗi (rỗng = hợp lệ)."""
    errors = []
    for key, column_changes in changes.items():
        for column, value in column_changes.items():
            if column not in T.MANUAL_COLUMNS:
                errors.append(f'{key}: cột "{column}" không được sửa trên web')
            elif column in T.DROPDOWNS and _text(value) and _text(value) not in T.DROPDOWNS[column]:
                errors.append(f'{key}: "{column}" phải là một trong {T.DROPDOWNS[column]}')
    return errors


_WRITE_LOCK = threading.Lock()       # hai tab (hai yêu cầu cùng tiến trình máy chủ) lưu cùng lúc: nạp-sửa-ghi lần lượt, không mất sửa


TrackerChanged = T.RegisterChanged        # apply_changes: sổ bị ghi ở nơi khác (Bước 2 / Bước 5 chạy ngoài app, Excel) trong lúc đang lưu — không ghi


class ExternalChange(RuntimeError):
    """apply_changes(original_values=…): ô sắp ghi không còn giữ giá trị lúc bắt đầu sửa trên bản sổ vừa nạp TRONG khóa ghi (tab khác / Excel / máy
    khác đã sửa đúng ô đó) — không ghi gì. .o = [(Mã tờ-thửa, cột)]."""

    def __init__(self, cells):
        super().__init__(f'{len(cells)} ô đã bị sửa ngoài')
        self.cells = cells


def apply_changes(path, changes, backup_dir=None, sheet=None, original_values=None):
    """Ghi thay đổi vào sheet thửa `sheet` của file (mặc định THEO DÕI; chỉ cột vàng). Mọi lần ghi trong tiến trình đi lần lượt (khóa),
    áp lên bản vừa nạp trong khóa, qua tên tạm riêng mỗi lần rồi os.replace. Sao lưu trước; ném RegisterChanged khi sổ bị ghi ở nơi khác giữa
    lúc nạp và lúc ghi (không đè), PermissionError khi file đang mở; KeyError khi khóa lạ. original_values = {khóa: {cột: giá trị lúc bắt đầu sửa}}
    (giao diện mới, 10/11/2026): so ngay trên bản nạp trong khóa — ô đã khác cả giá trị gốc lẫn giá trị mới → DoiNgoai, không ghi gì
    (05 "Bổ sung sau soát" A10; nơi khác đã ghi đúng giá trị mình gõ thì không coi là xung đột — D.161, B32)."""
    errors = validate(changes)
    if errors:
        raise ValueError('; '.join(errors))
    with _WRITE_LOCK:
        return _write_tracker(Path(path), changes, backup_dir, sheet or T.TRACKER_SHEET, original_values)


def _write_tracker(path, changes, backup_dir, sheet=None, original_values=None):
    """Thân apply_changes (chạy trong khóa ghi). Nạp / ghi ô / lưu dùng chung với Bước 5 (2_gcn_tracker.open_register, set_cell, save_register)."""
    backup_dir = Path(backup_dir) if backup_dir else paths.config.TRACKING_BACKUP
    workbook, worksheet, header_map, row_by_key, stamp = T.open_register(path, sheet or T.TRACKER_SHEET)
    for key in changes:
        if key == '':                              # dòng gõ tay dưới bảng trong Excel: không có khóa để ghi theo
            raise KeyError('Dòng có Mã tờ-thửa trống trong sổ (gõ tay dưới bảng trong Excel?) không lưu được — điền Mã tờ-thửa cho '
                           'dòng đó bằng Excel, hoặc bỏ sửa ở dòng đó ("↻ Đọc lại")')
        if key not in row_by_key:
            raise KeyError(f'Không có thửa "{key}" trong sổ theo dõi — sổ vừa bị sửa ngoài? Bấm "↻ Đọc lại" rồi sửa lại')
    if original_values is not None:
        changed = [(key, column) for key, column_changes in changes.items() for column, value in column_changes.items()
                   if column in header_map
                   and _text(T.normalize_register(worksheet.cell(row_by_key[key], header_map[column]).value))
                   not in (_text(original_values.get(key, {}).get(column)), _text(value))]
        if changed:
            raise ExternalChange(changed)
    for key, column_changes in changes.items():
        for column, value in column_changes.items():
            T.set_cell(worksheet, header_map, row_by_key[key], column, value)
    T.save_register(workbook, path, stamp, backup_dir)
    return len(changes)
