"""
Sổ bàn giao báo cáo Bước 5 (14/11/2026, người dùng: "sau mỗi lần tạo báo cáo … tôi sẽ mang đi bàn giao. Tất nhiên có những lần tôi sẽ
chưa bàn giao nhưng vẫn tạo báo cáo … Những cái bàn giao rồi thì lần sau không bàn giao nữa").

- Sổ: data/<địa bàn>/ban_giao/so_ban_giao.xlsx, sheet "Bàn giao", mỗi dòng một HỒ SƠ đã bàn giao (cột COT). Một hồ sơ bàn giao lại
  (bản bổ sung) thì thêm dòng mới — dòng mới nhất theo "Ghi lúc" là lần bàn giao hiện hành của hồ sơ.
- Xuất báo cáo KHÔNG tính là bàn giao: người dùng bấm "Đánh dấu đã bàn giao" cho từng báo cáo (giao diện, trang Chạy bước OCR) → mọi
  hồ sơ trong báo cáo vào sổ (ghi_bao_cao); "Bỏ đánh dấu" xóa các dòng của báo cáo đó (bo_bao_cao).
- Bước 5 (5_export_ocr_report.py) mặc định bỏ hồ sơ đã có trong sổ (như danh sách đã làm — Biểu 1), --ke-ca-da-ban-giao xuất cả,
  --chi-sua-sau-ban-giao chỉ xuất hồ sơ đã bàn giao mà bảng rà soát đổi sau đó (bản bổ sung).
- "Dấu nội dung" (dau_ho_so) của một hồ sơ = băm các dòng của hồ sơ trong bảng rà soát (ID dòng, trạng thái, mọi cột dữ liệu báo cáo; không
  tính ghi chú người kiểm). Bước 5 ghi dấu lúc xuất vào <tên báo cáo>_kiem.json ("ho_so"), đánh dấu bàn giao chép dấu đó vào sổ; dấu hiện
  tại khác dấu trong sổ → hồ sơ "sửa sau bàn giao". Báo cáo xuất trước 14/11/2026 không có dấu: danh sách hồ sơ đọc ở sheet DoiChieu
  (dòng có STT), không xét sửa sau bàn giao.
"""

import hashlib
import io
import json
import os
import platform
import shutil
import tempfile
from datetime import date, datetime
from pathlib import Path

import openpyxl

import config
from excel_io import dong_chu
from ocr import review

SHEET = 'Bàn giao'
FILE = 'so_ban_giao.xlsx'
COT = ['Mã hồ sơ', 'Phiên', 'Thôn', 'Báo cáo', 'Ngày bàn giao', 'Ghi chú', 'Số dòng', 'Dấu nội dung', 'Ghi lúc', 'Máy']
KHOA = {'Mã hồ sơ': 'ma', 'Phiên': 'phien', 'Thôn': 'thon', 'Báo cáo': 'bao_cao', 'Ngày bàn giao': 'ngay', 'Ghi chú': 'ghi_chu',
        'Số dòng': 'dong', 'Dấu nội dung': 'dau', 'Ghi lúc': 'luc', 'Máy': 'may'}
COT_DU_LIEU = [column for column, _ in review.DATA_COLUMNS]


def duong_dan(locality=None):
    """Đường dẫn sổ của địa bàn (dd: config.duong_dan / can_dia_ban; None = địa bàn đang chọn)."""
    return Path((locality or config.can_dia_ban())['DIA_BAN_DIR']) / 'ban_giao' / FILE


def khoa(record_id):
    return config.khoa_ma_ho_so(record_id)


def _text(value):
    if value in (None, ''):
        return ''
    if isinstance(value, datetime):
        return value.isoformat(timespec='seconds')
    if isinstance(value, date):
        return value.isoformat()
    return config.nfc(str(value)).strip()


# ---------------------------------------------------------------- dấu nội dung
def dau_ho_so(reviewed):
    """Dòng bảng rà soát (review.read_review, full hay không) → {mã hồ sơ: dấu}. Dòng không có mã bỏ qua."""
    by_record = {}
    for row in reviewed:
        record_id = row.get('_ma_ho_so')
        if record_id:
            by_record.setdefault(record_id, []).append([_text(row.get('_id')), _text(row.get('_trang_thai'))] + [_text(row.get(column)) for column in COT_DU_LIEU])
    return {record_id: hashlib.sha1(json.dumps(sorted(rows), ensure_ascii=False).encode('utf-8'), usedforsecurity=False).hexdigest()[:16] for record_id, rows in by_record.items()}  # nosemgrep: python.lang.security.insecure-hash-algorithms.insecure-hash-algorithm-sha1 -- khóa/dấu định danh tương thích dữ liệu cũ (Drive/appProperties), không dùng cho bảo mật


# ---------------------------------------------------------------- đọc / ghi sổ
BACKUP_HINT = 'lấy bản trong ban_giao/sao_luu/ của địa bàn'


def doc(path):
    """→ [dict theo KHOA]; chưa có sổ → []. Hỏng / thiếu sheet / thiếu cột → ValueError nêu cách sửa."""
    path = Path(path)
    return doc_noi_dung(path.read_bytes()) if path.exists() else []


def doc_noi_dung(data):
    """Sổ dạng bytes xlsx → [dict theo KHOA]. Hỏng → ValueError nêu cách sửa."""
    try:
        wb = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    except Exception as e:  # noqa: BLE001 — file hỏng / không phải xlsx: một câu cho người dùng
        raise ValueError(f'Sổ bàn giao {FILE} không đọc được ({type(e).__name__}) — {BACKUP_HINT}, hoặc đổi tên file hỏng rồi đánh dấu '
                         'bàn giao lại') from None
    try:
        if SHEET not in wb.sheetnames:
            raise ValueError(f'Sổ bàn giao {FILE} không có sheet "{SHEET}" — {BACKUP_HINT}')
        row_iter = wb[SHEET].iter_rows(values_only=True)
        header = [_text(value) for value in next(row_iter, ())]
        if 'Mã hồ sơ' not in header or 'Báo cáo' not in header:
            raise ValueError(f'Sổ bàn giao {FILE} thiếu cột Mã hồ sơ / Báo cáo — {BACKUP_HINT}')
        out = []
        for record in row_iter:
            entry = {KHOA[title]: _text(record[i]) if i < len(record) else '' for i, title in enumerate(header) if title in KHOA}
            if entry.get('ma'):
                out.append(entry)
        return out
    finally:
        wb.close()


def theo_ma(entries):
    """Dòng sổ → {khoa mã hồ sơ: lần bàn giao mới nhất (theo Ghi lúc)}."""
    out = {}
    for entry in sorted(entries, key=lambda entry: entry.get('luc') or ''):
        out[khoa(entry['ma'])] = entry
    return out


def cac_bao_cao(entries):
    """Dòng sổ → {báo cáo: {'ngay', 'ghi_chu', 'so_ho_so', 'luc'}}."""
    out = {}
    for entry in entries:
        summary = out.setdefault(entry['bao_cao'], {'ngay': entry.get('ngay', ''), 'ghi_chu': entry.get('ghi_chu', ''), 'so_ho_so': 0, 'luc': entry.get('luc', '')})
        summary['so_ho_so'] += 1
    return out


def noi_dung(entries):
    """Dòng sổ → bytes xlsx của cả sổ (sheet SHEET, cột COT)."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = SHEET
    ws.append(COT)
    for entry in entries:
        ws.append(dong_chu(ws, [entry.get(KHOA[column], '') for column in COT]))     # mã hồ sơ / ghi chú "=…" là chữ, không thành công thức
    for column, width in zip('ABCDEFGHIJ', (20, 18, 16, 48, 14, 30, 9, 18, 20, 14)):
        ws.column_dimensions[column].width = width
    ws.freeze_panes = 'A2'
    buffer = io.BytesIO()
    wb.save(buffer)
    return buffer.getvalue()


def _ghi(path, entries):
    """Ghi toàn bộ sổ (sao lưu đầu ngày, file tạm rồi os.replace). PermissionError khi sổ đang mở trong Excel."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        backup = path.parent / 'sao_luu' / f'{path.stem}_{datetime.now():%Y%m%d}.xlsx'
        if not backup.exists():
            backup.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, backup)
    fd, temp_path = tempfile.mkstemp(dir=path.parent, prefix=f'{path.stem}.', suffix='.tmp')
    os.close(fd)
    try:
        Path(temp_path).write_bytes(noi_dung(entries))
        os.replace(temp_path, path)
    finally:
        if os.path.exists(temp_path):
            os.remove(temp_path)


def them_bao_cao(entries, report, records, handover_date, note=''):
    """Dòng sổ + đánh dấu báo cáo `bao_cao` đã bàn giao → (dòng sổ mới, số hồ sơ). Báo cáo đã có trong sổ thì thay các dòng của nó."""
    kept = [entry for entry in entries if entry['bao_cao'] != report]
    recorded_at, machine = datetime.now().isoformat(timespec='seconds'), os.environ.get('GTDD_MAY') or os.environ.get('COMPUTERNAME') or platform.node()
    new_entries = [{'ma': record_id, 'phien': record.get('phien', ''), 'thon': record.get('thon', ''), 'bao_cao': report, 'ngay': handover_date.isoformat(),
            'ghi_chu': ' '.join(str(note or '').split()), 'dong': record.get('dong', ''), 'dau': record.get('dau', ''), 'luc': recorded_at, 'may': machine}
           for record_id, record in sorted(records.items(), key=lambda record_entry: record_entry[0].casefold())]
    return kept + new_entries, len(new_entries)


def bo_khoi(entries, report):
    """Dòng sổ bỏ các dòng của báo cáo `bao_cao` → (dòng sổ còn lại, số hồ sơ đã bỏ)."""
    kept = [entry for entry in entries if entry['bao_cao'] != report]
    return kept, len(entries) - len(kept)


def ghi_bao_cao(path, report, records, handover_date, note=''):
    """Đánh dấu báo cáo `bao_cao` (đường dẫn tương đối từ thư mục địa bàn) đã bàn giao ngày `ngay` (date): mọi hồ sơ của nó
    (ho_so {mã: {'phien', 'thon', 'dong', 'dau'}}) vào sổ; báo cáo đã đánh dấu thì thay (đổi ngày / ghi chú). → số hồ sơ."""
    entries, n = them_bao_cao(doc(path), report, records, handover_date, note)
    _ghi(path, entries)
    return n


def bo_bao_cao(path, report):
    """Bỏ đánh dấu bàn giao của một báo cáo (xóa các dòng của nó). → số hồ sơ đã bỏ."""
    entries, n = bo_khoi(doc(path), report)
    if n:
        _ghi(path, entries)
    return n


# ---------------------------------------------------------------- hồ sơ của một báo cáo
def ho_so_cua_bao_cao(xlsx, check=None):
    """Hồ sơ có dòng trong BIEU 01 của một báo cáo → {mã: {'phien', 'thon', 'dong', 'dau'}}. kiem: nội dung <tên>_kiem.json (có khóa
    "ho_so" từ 14/11/2026); không có → đọc sheet DoiChieu (dòng có STT: cột B mã hồ sơ, ghi chú mở đầu "Thôn: …" ở báo cáo gom), dấu trống.
    xlsx: đường dẫn báo cáo (chỉ đọc khi cần DoiChieu)."""
    check = check or {}
    if isinstance(check.get('ho_so'), dict):
        return {record_id: dict(record) for record_id, record in check['ho_so'].items()}
    session = check.get('batch_id') if isinstance(check.get('batch_id'), str) and ',' not in check.get('batch_id', '') else ''
    from ocr import excel_report
    out = {}
    wb = openpyxl.load_workbook(xlsx, read_only=True, data_only=True)
    try:
        if excel_report.SHEET_DOI_CHIEU not in wb.sheetnames:
            return {}
        for record in wb[excel_report.SHEET_DOI_CHIEU].iter_rows(min_row=excel_report.DOI_CHIEU_FIRST_ROW, values_only=True):
            if not record or not isinstance(record[0], (int, float)) or len(record) < 2 or not record[1]:
                continue
            record_id = _text(record[1])
            note_text = _text(record[12]) if len(record) > 12 else ''
            record_entry = out.setdefault(record_id, {'phien': session, 'thon': note_text[6:].split(' | ')[0].strip() if note_text.startswith('Thôn: ') else '', 'dong': 0,
                                    'dau': ''})
            record_entry['dong'] += 1
    finally:
        wb.close()
    return out
