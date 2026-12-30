"""Tìm toàn cục của bảng lệnh Ctrl K (28/11/2026 — docs/ke-hoach-cai-thien.md CN-2): GET /api/v1/dia-ban/{id}/tim?q= (routers/tim.py).
Một chuỗi gõ → bốn nhóm kết quả của MỘT địa bàn, theo thứ tự trang của luồng hồ sơ: Tiếp nhận hồ sơ (`tiep_nhan`), Nhập đơn đăng ký
(`nhap_don`), Rà soát OCR (`ra_soat_ocr`), Sổ theo dõi (`so_theo_doi`) — mã nhóm là mã trang của giao diện. Mỗi nhóm tối đa SO_MOI_NHOM
kết quả + cờ `con_nua`; mỗi kết quả có nhãn chính / nhãn phụ ngắn và đủ khóa để giao diện mở đúng mục. Chỉ đọc; không bảng, không chỉ
mục mới — mỗi nhóm một câu SQL có LIMIT, lọc theo địa bàn trước (chỉ mục sẵn có có cột dia_ban_id / phien_ocr_id).

Kiểu truy vấn (doan_kieu), xét lần lượt:
- `sheet_parcel`: "12/45", "12-45", "12_45", "tờ 12 thửa 45" (có dấu hay không) → Nhập đơn (tờ / thửa trên đơn), Rà soát (V/W — tờ / thửa
  BĐĐC, hoặc T/U — ghi trên GCN), Sổ theo dõi (Mã tờ-thửa đúng khóa của Bước 1); Tiếp nhận không có tờ / thửa → nhóm rỗng.
- `ma`: chuỗi có chữ số → mã hồ sơ (số phát hành GCN, mã đơn) chuẩn hóa bằng config.dossier_code_key, so bỏ khoảng trắng, khớp một phần
  ("300012" ra "CS 300012"); mã trùng hẳn đứng trước. Sổ theo dõi so trên khóa tìm của ô Tìm (tracker_io.search_key — mã hồ sơ GCN/GT, mã đơn).
- `ten`: còn lại → tên chủ, mọi từ đã gõ đều phải có (như tìm theo tên của trang Bản đồ), không phân biệt hoa thường / dấu: Nhập đơn
  (họ tên người kê khai), Rà soát (H họ tên, O người sử dụng hiện tại), Sổ theo dõi (khóa tìm: Thông tin chủ, chủ xác minh); Tiếp nhận
  không có tên → nhóm rỗng.
So tên không dấu trong SQL bằng biểu thức chính quy: mỗi chữ của từ đã gõ thành lớp mọi chữ có dấu / hoa của nó (dựng từ chính
config.unaccented — bang_bo_dau), sau mỗi chữ cho phép dấu tổ hợp rời (tên lưu dạng NFD) — không cần tiện ích unaccent của PostgreSQL,
không biến đổi cột từng dòng (đo 28/11/2026 trên 24.000 dòng rà soát: translate() với bảng ~600 chữ ~2,4 giây; biểu thức chính quy
40–75 ms).
KHÔNG tìm theo số CCCD (cần nhật ký lượt tìm trước — việc sau). Hồ sơ / đơn đã hủy không ra."""

import re
from functools import lru_cache

from sqlalchemy import func, literal, literal_column, or_, select
from sqlalchemy.dialects.postgresql import JSONB

from trung_tam import ban_do as MAP
from trung_tam import mo_hinh as MODELS
from trung_tam import theo_doi as TRACKING
from trung_tam import tiep_nhan as INTAKE

PER_GROUP = 8
GROUP = ('tiep_nhan', 'nhap_don', 'ra_soat_ocr', 'so_theo_doi')
INTAKE_STATUS = {'dang_chup': 'Đang chụp', 'cho_chuyen': 'Chờ chuyển', 'trung': 'Trùng mã', 'loi_chuyen': 'Lỗi chuyển', 'da_chuyen': 'Đã chuyển'}
FORM_STATUS = {'da_luu': 'Đã lưu', 'da_chuyen': 'Đã chuyển OCR'}
_SHEET_PARCEL_RE = re.compile(r'(?:to\s*)?(\d{1,5}[a-z]?)\s*,?\s*(?:[/_-]|thua)\s*(\d{1,5}[a-z]?)')
# Đường JSON của tờ / thửa trên đơn: đơn làm ở trang Nhập đơn (form.than.du_lieu, mẫu nhiều thửa: …cac_thua[*]) và đơn điện thoại
# (form.form.parcel / parcels[*] — sheet, number) như chu_don.thua_cua
_PARCEL_JSONPATH = literal_column("'$.** ? ((@.to == $t || @.to == $tn || @.sheet == $t || @.sheet == $tn) && "
                             "(@.thua == $n || @.thua == $nn || @.number == $n || @.number == $nn))'::jsonpath")


def _config():
    return INTAKE.error()[0]


@lru_cache(maxsize=1)
def unaccented_table():
    """{chữ thường không dấu: mọi chữ Latin có dấu / hoa đổi ra nó} đúng như config.unaccented ('a' → 'AÀÁ…àá…', 'd' → 'DĐđ')."""
    strip_diacritics = _config().unaccented
    classes = {char: char.upper() for char in 'abcdefghijklmnopqrstuvwxyz'}
    for codepoint in [*range(0xC0, 0x250), *range(0x1E00, 0x1F00)]:
        char = chr(codepoint)
        base = strip_diacritics(char)
        if char != base and len(base) == 1 and base in classes:
            classes[base] += char
    return classes


_COMBINING_MARKS = r'[\u0300-\u036f]*'                 # dấu tổ hợp rời sau một chữ (tên lưu NFD) — cú pháp ARE của PostgreSQL


def word_pattern(word):
    """Một từ không dấu (chữ thường) → biểu thức chính quy ARE khớp mọi cách viết có dấu / hoa / NFD của từ đó."""
    classes = unaccented_table()
    return ''.join(f'[{char}{classes[char]}]{_COMBINING_MARKS}' if char in classes else char if char.isalnum() else '\\' + char for char in word)


def _name_conditions(column, words):
    """Điều kiện SQL: cột chữ chứa mọi từ trong `words` (không dấu), không phân biệt hoa thường / dấu."""
    return [column.op('~')(word_pattern(word)) for word in words]


def _strip_spaces(column):
    return func.replace(column, ' ', '')


def guess_type(query):
    """Chuỗi gõ (đã gộp khoảng trắng, ≥ 2 ký tự) → (kiểu, tham số): ('sheet_parcel', (tờ, thửa)) | ('ma', (khóa mã bỏ khoảng trắng, mã không
    dấu bỏ khoảng trắng)) | ('ten', [từ không dấu])."""
    config = _config()
    normalized = ' '.join(config.unaccented(query).split())
    match = _SHEET_PARCEL_RE.fullmatch(normalized)
    if match:
        return 'to_thua', (match.group(1), match.group(2))
    if any(char.isdigit() for char in query):
        return 'ma', (config.dossier_code_key(query).replace(' ', ''), normalized.replace(' ', ''))
    return 'ten', normalized.split()


def _trim(rows):
    return rows[:PER_GROUP], len(rows) > PER_GROUP


def _format_date(value):
    return value.strftime('%d/%m/%Y') if value else ''


def _join_parts(*parts):
    return ' · '.join(str(part) for part in parts if part)


def _normalize_number(value):
    """Số tờ / thửa để so: chữ thường, bỏ số 0 đầu ("012" ≡ "12")."""
    return (str(value).strip().lower().lstrip('0')) or '0'


def _normalize_number_sql(column):
    return func.lower(func.ltrim(func.btrim(column), '0'))


# ------------------------------------------------------------------------------------------------------------ từng nhóm
def _intake_group(session, locality_id, kind, params):
    if kind != 'ma':
        return [], False
    model = MODELS.IntakeDossier
    key = params[0]
    rows = session.execute(select(model.id, model.ngay, model.ma, model.thon, model.trang_thai)
                         .where(model.dia_ban_id == locality_id, model.trang_thai != 'huy', _strip_spaces(model.khoa_ma).contains(key, autoescape=True))
                         .order_by((_strip_spaces(model.khoa_ma) == key).desc(), model.ngay.desc(), model.id.desc()).limit(PER_GROUP + 1)).all()
    items, has_more = _trim(rows)
    return [{'id': row.id, 'ngay': row.ngay.isoformat(), 'nhan': row.ma or '', 'phu': _join_parts(_format_date(row.ngay), row.thon, INTAKE_STATUS.get(row.trang_thai))}
            for row in items], has_more


def _registration_group(session, locality_id, kind, params):
    model = MODELS.RegistrationForm
    conditions = [model.dia_ban_id == locality_id, model.trang_thai != 'huy']
    if kind == 'ma':
        conditions.append(_strip_spaces(model.khoa_ma).contains(params[0], autoescape=True))
        order = [(_strip_spaces(model.khoa_ma) == params[0]).desc()]
    elif kind == 'ten':
        conditions.extend(_name_conditions(model.ho_ten, params))
        order = []
    else:
        sheet, parcel = params
        variables = {'t': sheet, 'n': parcel, 'tn': int(sheet) if sheet.isdigit() else sheet, 'nn': int(parcel) if parcel.isdigit() else parcel}   # đơn điện thoại: số
        conditions.append(func.jsonb_path_exists(model.form, _PARCEL_JSONPATH, literal(variables, JSONB)))
        order = []
    rows = session.execute(select(model.id, model.ma, model.ho_ten, model.thon, model.ngay_luu, model.trang_thai).where(*conditions)
                         .order_by(*order, model.ngay_luu.desc(), model.id.desc()).limit(PER_GROUP + 1)).all()
    items, has_more = _trim(rows)
    return [{'id': row.id, 'nhan': row.ho_ten or row.ma, 'phu': _join_parts(row.ma if row.ho_ten else '', row.thon, _format_date(row.ngay_luu), FORM_STATUS.get(row.trang_thai))}
            for row in items], has_more


def _review_group(session, locality_id, kind, params):
    row_model, session_model = MODELS.ReviewRow, MODELS.OcrSession
    cell = lambda column_letter: row_model.gia_tri[column_letter].astext                                 # noqa: E731 — ô của dòng (chữ cột báo cáo)
    conditions = [session_model.dia_ban_id == locality_id]
    order = []
    if kind == 'ma':
        conditions.append(or_(_strip_spaces(func.lower(row_model.ma_ho_so)).contains(params[0], autoescape=True), _strip_spaces(func.lower(cell('C'))).contains(params[0], autoescape=True)))
        order = [(_strip_spaces(func.lower(row_model.ma_ho_so)) == params[0]).desc()]
    elif kind == 'ten':
        conditions.extend(_name_conditions(func.concat(cell('H'), ' ', cell('O')), params))
    else:
        sheet, parcel = _normalize_number(params[0]), _normalize_number(params[1])
        conditions.append(or_(*((_normalize_number_sql(cell(sheet_col)) == sheet) & (_normalize_number_sql(cell(parcel_col)) == parcel) for sheet_col, parcel_col in (('V', 'W'), ('T', 'U')))))
    rows = session.execute(select(row_model.ma_dong, row_model.bang, row_model.ma_ho_so, row_model.trang_thai, cell('H').label('h'), cell('O').label('o'), session_model.ma.label('phien'),
                                session_model.manifest['don_vi'].astext.label('don_vi'))
                         .join(session_model, session_model.id == row_model.phien_ocr_id).where(*conditions)
                         .order_by(*order, session_model.id.desc(), row_model.id).limit(PER_GROUP + 1)).all()
    items, has_more = _trim(rows)
    config = _config()
    return [{'phien': row.phien, 'bang': row.bang, 'dong': row.ma_dong, 'nhan': row.h or row.o or row.ma_ho_so,
             'phu': _join_parts(row.ma_ho_so, config.session_name(row.phien, row.don_vi), row.trang_thai)} for row in items], has_more


def _tracking_group(session, locality_id, kind, params):
    model = MODELS.ParcelTracking
    tracker, _ = TRACKING.error()
    conditions = [model.dia_ban_id == locality_id]
    if kind == 'to_thua':
        key = MAP.error()[0].parcel_key(*params)
        if not key:
            return [], False
        conditions.append(model.ma_to_thua == key)
    elif kind == 'ma':
        conditions.append(_strip_spaces(model.khoa_tim).contains(params[1], autoescape=True))
    else:
        conditions.extend(model.khoa_tim.contains(word, autoescape=True) for word in params)
    rows = session.execute(select(model.tab, model.ma_to_thua, model.gia_tri['Số tờ bản đồ'].astext.label('to'), model.gia_tri['Số thứ tự thửa đất'].astext.label('thua'),
                                model.gia_tri['Chủ sử dụng xác minh'].astext.label('xm'), model.gia_tri['Thông tin chủ'].astext.label('chu'))
                         .where(*conditions).order_by(model.tab.desc(), model.thu_tu, model.id).limit(PER_GROUP + 1)).all()
    items, has_more = _trim(rows)
    label = lambda row: f'Tờ {row.to} thửa {row.thua}' if row.to and row.thua else row.ma_to_thua   # noqa: E731
    return [{'tab': row.tab, 'ma_to_thua': row.ma_to_thua, 'nhan': label(row), 'phu': _join_parts(row.xm or row.chu, tracker.SHEET_LABELS.get(row.tab, row.tab))}
            for row in items], has_more


_GROUP_HANDLERS = {'tiep_nhan': _intake_group, 'nhap_don': _registration_group, 'ra_soat_ocr': _review_group, 'so_theo_doi': _tracking_group}


def find(session, locality_id, query):
    """→ {'kieu', 'nhom': [{'ma', 'ds', 'con_nua'}] theo NHOM} — query đã gộp khoảng trắng, ≥ 2 ký tự (tuyến kiểm)."""
    kind, params = guess_type(query)
    groups = []
    for code in GROUP:
        # kiểu tên mà không còn từ nào (chỉ gõ dấu tổ hợp): không có gì để khớp — không trả mọi dòng của địa bàn
        items, has_more = _GROUP_HANDLERS[code](session, locality_id, kind, params) if kind != 'ten' or params else ([], False)
        groups.append({'ma': code, 'ds': items, 'con_nua': has_more})
    return {'kieu': kind, 'nhom': groups}
