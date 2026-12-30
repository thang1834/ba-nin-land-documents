"""Bảng rà soát OCR trong CSDL (GĐ3) — phần không dính FastAPI: đổi qua lại giữa bản ghi `ra_soat_dong` và "dòng bảng" của lõi, đọc
bảng, đặt ID dòng thêm tay, đưa bảng xlsx của một phiên vào CSDL.

Quy tắc nghiệp vụ KHÔNG viết lại ở đây: mức cảnh báo, đổi giá trị form (ngày, diện tích, giới tính, loại đất, C của dòng đơn), so
thay đổi, lý do không xóa, dòng chép đều gọi lõi dùng chung với giao diện trên máy — ui/core/ra_soat.py và scripts/ocr/review.py
(`loi()` thêm ui/ và scripts/ vào sys.path khi dùng tới). "Dòng bảng" là dict như review.read_review(full=True) trả:
{'_id', '_ma_ho_so', '_trang_thai', '_ghi_chu_kiem', <cột C…AZ>, '_phan_loai', '_rel', '_issues', '_file_gcn', '_file_gt', '_so_trang',
'_yellow'} — ô ngày là date, diện tích là số, ô trống là ''."""

import re
import sys
from collections import Counter
from datetime import date, datetime
from pathlib import Path

from sqlalchemy import func, select

from trung_tam import dong_bo as SYNC
from trung_tam import mo_hinh as MODELS
from trung_tam import nhat_ky as AUDIT_LOG

PROJECT_ROOT = Path(__file__).resolve().parent.parent
MACHINE_COLUMNS = ('_phan_loai', '_rel', '_issues', '_file_gcn', '_file_gt', '_so_trang')     # phần máy ghi (chữ) trong cột `may`
NO_COLUMN = '_khong_cot'                                                               # cột dữ liệu bảng không có (may_tu_dong)
REL_ADD_MANUAL = 'Dòng người kiểm thêm tay'                                              # như review._write_review ghi cho dòng tay


def error():
    """→ (core.ra_soat, ocr.review) của mã dùng chung với giao diện trên máy."""
    for directory in ('scripts', 'ui'):
        path = str(PROJECT_ROOT / directory)
        if path not in sys.path:
            sys.path.insert(0, path)
    from core import ra_soat
    from ocr import review
    return ra_soat, review


# ------------------------------------------------------------------------------------------------------------ dòng bảng ↔ bản ghi
def encrypt(value):
    """Giá trị ô của dòng bảng → giá trị trong JSONB (None = ô trống, không lưu)."""
    if isinstance(value, datetime):
        value = value.date()
    if isinstance(value, date):
        return {'ngay': value.isoformat()}
    if value in ('', None):
        return None
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) else str(value)


def decode(value):
    if isinstance(value, dict):
        return date.fromisoformat(value['ngay'])
    return '' if value is None else value


def row_to_json(row):
    """Dòng bảng (review.read_review(full=True)) → dict gửi được qua JSON, đọc lại bằng dong_tu_json ra đúng dòng cũ: ngày thành
    {"ngay": …}, tập ô vàng thành danh sách; cột bảng không có vẫn KHÔNG có khóa (may_tu_dong dựa vào đó)."""
    return {key: (sorted(value) if isinstance(value, (set, frozenset)) else encrypt(value) if isinstance(value, (date, datetime)) else value)
            for key, value in row.items() if key != '_row'}


def row_from_json(data):
    return {key: (set(value) if key == '_yellow' else decode(value) if isinstance(value, dict) else value)
            for key, value in data.items()}


def value_from_row(row):
    _, review = error()
    return {column: value for column, _ in review.DATA_COLUMNS if (value := encrypt(row.get(column))) is not None}


def machine_from_row(row):
    """Phần máy ghi của một dòng bảng. '_khong_cot': cột dữ liệu mà BẢNG không có (bảng tạo trước 05/11/2026 thiếu AJ / AK / AL / AZ —
    dòng đọc từ bảng đó không mang khóa của cột). Cột vắng khác ô trống: Bước 5 giữ giá trị máy đọc của cột vắng, còn ô trống là
    người kiểm đã xóa."""
    _, review = error()
    machine = {key: str(row[key]) for key in MACHINE_COLUMNS if row.get(key)}
    if row.get('_yellow'):
        machine['_yellow'] = sorted(row['_yellow'])
    missing = [column for column, _ in review.DATA_COLUMNS if column not in row]
    if missing:
        machine[NO_COLUMN] = missing
    return machine


def row_from_record(record):
    _, review = error()
    row = {'_id': record.ma_dong, '_ma_ho_so': record.ma_ho_so, '_trang_thai': record.trang_thai, '_ghi_chu_kiem': record.ghi_chu}
    missing = record.may.get(NO_COLUMN, ())
    for column, _ in review.DATA_COLUMNS:
        if column not in missing:                       # cột bảng không có: dòng không mang khóa, như review.read_review
            row[column] = decode(record.gia_tri.get(column))
    for key in MACHINE_COLUMNS:
        row[key] = record.may.get(key, '')
    row['_yellow'] = set(record.may.get('_yellow', ()))
    return row


def to_row(record, same_dossier):
    """Bản ghi → JSON gửi app: đúng dạng dòng của giao diện trên máy (ra_soat.row_json) + `id`, `phien_ban` của bản ghi.
    same_dossier: mọi bản ghi cùng hồ sơ trong bảng (để tính lý do không xóa)."""
    core, _ = error()
    return {**core.row_json(row_from_record(record), [row_from_record(item) for item in same_dossier]),
            'id': record.id, 'phien_ban': record.phien_ban}


def snapshot(record):
    """Ảnh đủ một dòng cho nhật ký (dòng bị xóa, dòng mới thêm)."""
    return {'ma_dong': record.ma_dong, 'ma_ho_so': record.ma_ho_so, 'trang_thai': record.trang_thai, 'ghi_chu': record.ghi_chu,
            'gia_tri': record.gia_tri, 'may': record.may}


# ------------------------------------------------------------------------------------------------------------ đọc
def _sort_key(record):
    """Theo mã hồ sơ, dòng máy đọc #n trước, dòng thêm tay #tay<n> sau."""
    match = re.fullmatch(r'.*#(tay)?(\d+)', record.ma_dong)
    return record.ma_ho_so, (1 if match[1] else 0, int(match[2])) if match else (2, 0), record.ma_dong


def read_table(session, ocr_session_id, table):
    records = session.execute(select(MODELS.ReviewRow).where(MODELS.ReviewRow.phien_ocr_id == ocr_session_id,
                                                               MODELS.ReviewRow.bang == table)).scalars().all()
    return sorted(records, key=_sort_key)


def same_dossier(session, record, key=False):
    """Mọi dòng cùng hồ sơ trong bảng của `record` (có cả record nếu còn). khoa=True: giữ khóa các dòng đó tới hết giao dịch — thêm chép / xóa
    của hai người trên cùng hồ sơ đi lần lượt (ID #tay<n> không trùng, không xóa mất dòng máy đọc cuối cùng) — rồi ĐỌC LẠI: câu lệnh
    khóa chờ người trước commit nhưng không thấy dòng họ vừa thêm; câu đọc sau khi có khóa mới thấy (READ COMMITTED)."""
    query = select(MODELS.ReviewRow).where(MODELS.ReviewRow.phien_ocr_id == record.phien_ocr_id,
                                            MODELS.ReviewRow.bang == record.bang,
                                            MODELS.ReviewRow.ma_ho_so == record.ma_ho_so).execution_options(populate_existing=True)
    if key:
        session.execute(query.with_for_update()).all()
    return sorted(session.execute(query).scalars().all(), key=_sort_key)


def manual_row_code(dossier_code, row_codes):
    """ID dòng thêm tay kế tiếp của hồ sơ: số lớn nhất + 1 (đếm số dòng thì xóa #tay1 xong thêm mới trùng #tay2 còn lại)."""
    next_number = max((int(match[1]) for code in row_codes
                       if (match := re.fullmatch(re.escape(dossier_code) + r'#tay(\d+)', code))), default=0) + 1
    return f'{dossier_code}#tay{next_number}'


def tables(session, ocr_session_ids):
    """{id phiên: [{ten, tong, da, loai, chua}]} — bảng ra_soat.xlsx trước, còn lại theo tên."""
    if not ocr_session_ids:
        return {}
    counts = {}
    query = (select(MODELS.ReviewRow.phien_ocr_id, MODELS.ReviewRow.bang, MODELS.ReviewRow.trang_thai, func.count())
             .where(MODELS.ReviewRow.phien_ocr_id.in_(ocr_session_ids))
             .group_by(MODELS.ReviewRow.phien_ocr_id, MODELS.ReviewRow.bang, MODELS.ReviewRow.trang_thai))
    for session_id, table, status, count in session.execute(query):
        counts.setdefault(session_id, {}).setdefault(table, {})[status] = count
    pending, done, excluded = MODELS.REVIEW_STATUS
    return {session_id: [{'ten': table, 'tong': sum(values.values()), 'da': values.get(done, 0),
                          'loai': values.get(excluded, 0), 'chua': values.get(pending, 0)}
                         for table, values in sorted(tables_value.items(), key=lambda item: (item[0] != 'ra_soat.xlsx', item[0]))]
            for session_id, tables_value in counts.items()}


# ------------------------------------------------------------------------------------------------------------ nhập bảng xlsx
def hamlet_address(session, locality):
    """Địa chỉ 2 cấp của từng thôn của địa bàn trong CSDL — gợi ý ô Địa chỉ của form rà soát, đúng như ra_soat.hamlet_addresses() của giao
    diện trên máy: xã / tỉnh mới theo "two_level_address" của dia_ban.json (cột cau_hinh) → config.ADDRESS_2_LEVEL → tên có dấu của địa bàn."""
    core, _ = error()
    config = (locality.cau_hinh or {}).get('dia_chi_2_cap')
    if not isinstance(config, dict):
        config = core.paths.config.ADDRESS_2_LEVEL.get(locality.ma)
    commune, province = (config.get('xa_moi'), config.get('tinh_moi')) if config else (locality.ten_xa, locality.ten_tinh)
    villages = session.execute(select(MODELS.Hamlet.ten).where(MODELS.Hamlet.dia_ban_id == locality.id)
                               .order_by(MODELS.Hamlet.thu_tu, MODELS.Hamlet.id)).scalars().all()
    return core.addresses_for_hamlets(villages, commune, province)


def import_table(session, locality, session_code, table_name, rows, overwrite=False):
    """Đưa các dòng (dạng read_review(full=True)) của một bảng vào CSDL → số dòng. Bảng đã có dòng trong CSDL: ghi_de=False → SystemExit
    (không đè việc người kiểm đã làm trên máy chủ); ghi_de=True → bảng thành đúng các dòng gửi vào: dòng cùng ID sửa khi khác (giữ id,
    tăng phien_ban), dòng mới thêm, dòng không còn xóa — lịch sử từng ô chỉ có phần thật sự đổi. Dòng không có ID (thêm bằng Excel) được
    đặt <mã hồ sơ>#tay<n>. Một dòng nhật ký (kèm số thêm / sửa / xóa) + một sự kiện cho cả bảng."""
    _, review = error()
    ocr_session = session.execute(select(MODELS.OcrSession).where(MODELS.OcrSession.dia_ban_id == locality.id,
                                                                MODELS.OcrSession.ma == session_code)).scalar()
    if ocr_session is None:
        ocr_session = MODELS.OcrSession(dia_ban_id=locality.id, ma=session_code)
        session.add(ocr_session)
        session.flush()
    table_filter = (MODELS.ReviewRow.phien_ocr_id == ocr_session.id, MODELS.ReviewRow.bang == table_name)
    existing_count = session.execute(select(func.count()).select_from(MODELS.ReviewRow).where(*table_filter)).scalar_one()
    if existing_count and not overwrite:
        raise SystemExit(f'Bảng {table_name} của phiên {session_code} đã có {existing_count} dòng trong CSDL — không nhập đè. Muốn bỏ hết dòng trên máy '
                         'chủ (kể cả phần đã kiểm ở đó) và nhập lại từ file: thêm --ghi-de.')
    existing, now = {}, None
    if existing_count:
        existing = {record.ma_dong: record for record in session.execute(
            select(MODELS.ReviewRow).where(*table_filter).order_by(MODELS.ReviewRow.id).with_for_update()
            .execution_options(populate_existing=True)).scalars()}
        now = session.execute(select(func.now())).scalar_one()         # giá trị thay func.now(): các UPDATE gộp được thành lô
    counts = {'them': 0, 'sua': 0, 'xoa': 0}
    existing_codes = {row['_id'] for row in rows if row['_id']}
    duplicates = sorted(code for code, count in Counter(row['_id'] for row in rows if row['_id']).items() if count > 1)
    if duplicates:
        raise SystemExit(f'Bảng {table_name}: ID dòng trùng nhau ({", ".join(duplicates[:5])}{"…" if len(duplicates) > 5 else ""}) — sửa trong '
                         'Excel rồi nhập lại.')
    for row in rows:
        dossier_code = str(row.get('_ma_ho_so') or '').strip()
        if not dossier_code:
            raise SystemExit(f'Bảng {table_name}: có dòng không có Mã hồ sơ (ID "{row["_id"]}") — điền trong Excel rồi nhập lại.')
        if row.get('_trang_thai') not in review.STATUSES:
            raise SystemExit(f'Bảng {table_name}: dòng {row["_id"] or dossier_code} có trạng thái "{row.get("_trang_thai")}" — phải là một trong '
                             f'{", ".join(review.STATUSES)}.')
        row_code = row['_id']
        if not row_code:
            row_code = manual_row_code(dossier_code, existing_codes)
            existing_codes.add(row_code)
        values = {'ma_ho_so': dossier_code, 'trang_thai': row['_trang_thai'], 'ghi_chu': row.get('_ghi_chu_kiem') or '',
                  'gia_tri': value_from_row(row), 'may': machine_from_row(row)}
        record = existing.pop(row_code, None)
        if record is None:
            session.add(MODELS.ReviewRow(phien_ocr_id=ocr_session.id, bang=table_name, ma_dong=row_code, **values))
            counts['them'] += 1
        elif any(getattr(record, column) != value for column, value in values.items()):
            for column, value in values.items():
                setattr(record, column, value)
            record.phien_ban, record.sua_luc = record.phien_ban + 1, now
            counts['sua'] += 1
    for record in existing.values():
        session.delete(record)
        counts['xoa'] += 1
    session.flush()
    summary = {'phien_ocr_id': ocr_session.id, 'phien': session_code, 'bang': table_name, 'so_dong': len(rows),
               'ghi_de': bool(existing_count)}
    AUDIT_LOG.write(session, None, 'nhap', 'ra_soat_bang', ocr_session.id,
                  before={'so_dong': existing_count} if existing_count else None, after={**summary, **counts}, locality_id=locality.id)
    SYNC.emit(session, 'nhap', 'ra_soat_bang', ocr_session.id, locality.id, summary)
    return len(rows)
