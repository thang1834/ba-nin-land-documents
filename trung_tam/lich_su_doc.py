"""Đọc lịch sử từng ô (bảng lich_su — trigger của CSDL ghi, xem lich_su.py) cho nút Lịch sử: gộp theo lượt (mỗi yêu cầu ghi một lượt), đổi
giá trị thô thành chữ như trên form, tên cột người đọc được; phần chọn dòng / ô để khôi phục. Không dính FastAPI (routers/lich_su.py).

Lịch sử của một bảng rà soát: dòng còn trong bảng thì theo id của nó (bảng đổi tên — Ép chạy lại cất bảng cũ — vẫn theo được); dòng không còn
thì theo tên bảng lúc ghi (`nhom`). Lần sửa trước 23/11/2026 không biết của phiên nào (phien_ocr_id trống) chỉ hiện khi xem theo hồ sơ / dòng."""

import re
from datetime import date, datetime

from sqlalchemy import and_, func, literal, or_, select, text
from sqlalchemy.orm import aliased

from trung_tam import mo_hinh as MODELS
from trung_tam import ra_soat as REVIEW
from trung_tam.so_sach import VN_TIME as VN_TZ

ROW_COUNT_PAGE = 100                     # số dòng lich_su mỗi trang (lượt dài hơn thì trang sau nối tiếp cùng mã lượt)
MAX_CHARS = 300                        # số chữ hiện của một ô
DELETED_ROW_MAXIMUM = 500
TABLE_OF = {'theo_doi': 'theo_doi_thua', 'quy_chu': 'quy_chu_sua', 'don': 'don_dkdd'}
NAME_REVIEW = {'trang_thai': 'Trạng thái', 'ghi_chu': 'Ghi chú người kiểm'}
# ô không hiện: khóa của dòng, phần phụ; của đơn: bản sao ô nhập / bản ghi gốc điện thoại (nội dung đã có ở form.than), dấu nội bộ
HIDDEN_CELLS = {'ra_soat_dong': {'bang', 'ma_dong', 'ma_ho_so', 'phien_ocr_id'}, 'theo_doi_thua': {'tab', 'ma_to_thua'},
      'quy_chu_sua': {'ma_to_thua', 'luc', 'TDP', 'Phiên', 'Sheet'}, 'don_dkdd': {'form.o_nhap', 'form.dien_thoai', 'form.may_quan_tri'}}
APPLICATION_LABELS = {'ma': 'Mã hồ sơ', 'thon': 'Thôn', 'ho_ten': 'Họ và tên', 'mau': 'Mẫu đơn', 'so_thua': 'Số thửa', 'ngay_luu': 'Ngày lưu',
           'ky_bu_luc': 'Ký bù lúc', 'trang_thai': 'Trạng thái', 'nguon': 'Nơi làm', 'tep_don_id': 'File đơn', 'tep_cccd_id': 'File CCCD',
           'tep_chu_ky_id': 'Chữ ký', 'tep_truoc_id': 'Ảnh mặt trước thẻ', 'tep_sau_id': 'Ảnh mặt sau thẻ'}
APPLICATION_VALUE_LABELS = {'trang_thai': {'da_luu': 'Đã lưu', 'da_chuyen': 'Đã chuyển vào OCR', 'huy': 'Đã hủy'},
           'nguon': {'may_tinh': 'Máy tính', 'dien_thoai': 'Điện thoại'},
           'mau': {'dat_o': 'Đất ở', 'nn1': 'Nông nghiệp 1 thửa', 'nnN': 'Nông nghiệp nhiều thửa'}}
# khóa con của form đơn: form.than.du_lieu (trang Nhập đơn), form.form (app điện thoại), form.cccd (kết quả đọc thẻ)
APPLICATION_FIELD_LABELS = {'ho_ten': 'Họ và tên', 'nam_sinh': 'Năm sinh', 'cccd': 'CCCD', 'dia_chi': 'Địa chỉ', 'dien_thoai': 'Điện thoại', 'email': 'Email',
                'giay_to': 'Giấy tờ nộp kèm', 'thua': 'Thửa', 'to': 'Tờ', 'dia_chi_thua': 'Địa chỉ thửa', 'dien_tich': 'Diện tích',
                'dt_chung': 'Diện tích chung', 'loai_dat': 'Loại đất', 'thoi_diem': 'Thời điểm sử dụng',
                'thoi_diem_ngay': 'Thời điểm sử dụng (ngày)', 'thoi_han': 'Thời hạn', 'nguon_goc': 'Nguồn gốc', 'cac_thua': 'Dòng thửa',
                'so': 'Số định danh', 'ngay_sinh': 'Ngày sinh', 'gioi_tinh': 'Giới tính', 'nguon': 'Đọc từ', 'mau': 'Mẫu đơn',
                'ngay_don': 'Ngày trên đơn', 'fullName': 'Họ và tên', 'idNumber': 'CCCD', 'address': 'Địa chỉ', 'phone': 'Điện thoại',
                'attachments': 'Giấy tờ nộp kèm', 'parcel': '', 'parcels': 'Dòng thửa', 'number': 'Thửa', 'sheet': 'Tờ', 'area': 'Diện tích',
                'landUse': 'Loại đất', 'term': 'Thời hạn', 'origin': 'Nguồn gốc', 'since': 'Thời điểm sử dụng', 'template': 'Mẫu đơn',
                'year': 'Năm', 'month': 'Tháng', 'day': 'Ngày'}
VISIBLE_FORM_BRANCHES = {'form.than': ('du_lieu',), 'form.form': None, 'form.cccd': None, 'form.ngay_don': None}      # nhánh của form được hiện
DATE_RE = re.compile(r'(\d{4})-(\d\d)-(\d\d)')
DATETIME_RE = re.compile(r'\d{4}-\d\d-\d\d[T ]\d\d:\d\d.*')


# ------------------------------------------------------------------------------------------------------------ giá trị, tên cột
def review_column():
    """{cột: tên} của ô rà soát người sửa được — cột dữ liệu của bảng (trừ cột '_…' của máy), Trạng thái, Ghi chú người kiểm."""
    _, review = REVIEW.error()
    return {**{c: t for c, t in review.DATA_COLUMNS if not c.startswith('_')}, **NAME_REVIEW}


def _text(v):
    if v is None:
        return ''
    if isinstance(v, bool):
        return 'Có' if v else 'Không'
    if isinstance(v, (int, float)):
        return f'{v:.10g}'
    if isinstance(v, dict) and set(v) == {'ngay'}:
        return date.fromisoformat(v['ngay']).strftime('%d/%m/%Y')
    if isinstance(v, (dict, list)):
        v = ', '.join(s for x in (v.values() if isinstance(v, dict) else v) if (s := _text(x)))
    return v if len(v) <= MAX_CHARS else v[:MAX_CHARS] + '…'


def show_cell(column, v):
    """Giá trị thô của một ô rà soát (dạng JSONB) → chữ như trên form."""
    review_module, _ = REVIEW.error()
    return v if isinstance(v, str) else _text(v) if column in NAME_REVIEW or v is None else review_module.gia_tri_widget(column, REVIEW.decode(v)) or _text(v)


def _application_text(column, v):
    if v is None:
        return ''
    if column.startswith('tep_'):
        return 'Có'                                         # không đưa khóa tệp ra ngoài
    if column in APPLICATION_VALUE_LABELS and isinstance(v, str):
        return APPLICATION_VALUE_LABELS[column].get(v, v)
    s = _text(v)
    if DATETIME_RE.fullmatch(s):
        try:
            return datetime.fromisoformat(s).astimezone(VN_TZ).strftime('%d/%m/%Y %H:%M')
        except ValueError:
            return s
    m = DATE_RE.fullmatch(s)
    return f'{m[3]}/{m[2]}/{m[1]}' if m else s


def _leaves(v, path=()):
    """Cây JSON → {đường dẫn: giá trị lá}; danh sách chữ là một lá; lá trống bỏ."""
    if isinstance(v, dict):
        pairs = v.items()
    elif isinstance(v, list) and any(isinstance(x, (dict, list)) for x in v):
        pairs = enumerate(v, 1)
    else:
        return {path: v} if _text(v) else {}
    return {k: x for a, b in pairs for k, x in _leaves(b, (*path, a)).items()}


def _application_field_name(path):
    """Đường dẫn trong form → tên ngắn: ('du_lieu', 'cac_thua', 2, 'dien_tich') → 'Dòng thửa 2 · Diện tích'."""
    parts = []
    for p in path:
        if isinstance(p, int):
            parts[-1:] = [f'{parts[-1] if parts else "Mục"} {p}']
        elif p != 'du_lieu' and (t := APPLICATION_FIELD_LABELS.get(p, p)):
            parts.append(t)
    return ' · '.join(parts)


def _application_leaves(snapshot):
    """before / after phẳng của một đơn → {(khóa gốc, …đường dẫn): (tên, chữ)}."""
    result = {}
    for k, v in (snapshot or {}).items():
        if k in APPLICATION_LABELS:
            result[(k,)] = (APPLICATION_LABELS[k], _application_text(k, v))
        elif k in VISIBLE_FORM_BRANCHES:
            if VISIBLE_FORM_BRANCHES[k] is not None and isinstance(v, dict):
                v = {a: b for a, b in v.items() if a in VISIBLE_FORM_BRANCHES[k]}
            root = k.partition('.')[2]
            for d, x in _leaves(v).items():
                name = _application_field_name(d or (root,))
                result[(k, *d)] = (f'Thẻ CCCD · {name}' if root == 'cccd' else name, _application_text(d[-1] if d and isinstance(d[-1], str) else root, x))
    return result


def _application_cells(before, after):
    old, new = _application_leaves(before), _application_leaves(after)
    result = []
    for k in {**old, **new}:
        a, b = old.get(k, ('', ''))[1], new.get(k, ('', ''))[1]
        replaced = a == b and a and k[0].startswith('tep_')      # cùng là 'Có': file khác
        if a != b or replaced:
            result.append({'cot': '.'.join(str(x) for x in k), 'ten': (old.get(k) or new[k])[0], 'cu': a, 'moi': 'Đã thay' if replaced else b})
    return result


def cells(table, before, after):
    """[{cot, ten, cu, moi}] của một dòng lich_su — chỉ ô người xem cần."""
    before, after = before or {}, after or {}
    if table == 'don_dkdd':
        return _application_cells(before, after)
    if table == 'ra_soat_dong':
        columns, formatter = review_column(), show_cell
    else:
        columns, formatter = {c: c for c in {**before, **after} if c not in HIDDEN_CELLS[table] and not c.startswith('_')}, lambda _c, v: _text(v)
    pairs = [(c, t, formatter(c, before.get(c)), formatter(c, after.get(c))) for c, t in columns.items() if c in before or c in after]
    return [{'cot': c, 'ten': t, 'cu': a, 'moi': b} for c, t, a, b in pairs if a != b]


# ------------------------------------------------------------------------------------------------------------ lượt
def _person_name(full_name, email):
    return (full_name or '').strip() or (email or '').partition('@')[0]


def _timestamp(moment):
    return moment.astimezone(VN_TZ).replace(tzinfo=None).isoformat(timespec='seconds')


# lần sửa có ít nhất một ô hiện được — bỏ các lần chỉ phần máy đổi (OCR cập nhật cảnh báo cả bảng)
_HAS_VISIBLE_CELL_SQL = ("(lich_su.viec <> 'sua' OR EXISTS (SELECT 1 FROM jsonb_object_keys(coalesce(lich_su.truoc, '{}') || coalesce(lich_su.sau, '{}')) AS k(cot) "
             "WHERE left(k.cot, 1) <> '_' AND k.cot <> ALL (:an)))")


def passes(session, conditions, before_id=None, limit=ROW_COUNT_PAGE):
    """→ {luot: [mới nhất trước], truoc_id: con trỏ trang sau (None: hết)}. conditions: danh sách điều kiện trên LichSu (người gọi đã giới
    hạn theo địa bàn / phiên được xem)."""
    query = (select(MODELS.History, MODELS.User.ho_ten, MODELS.Device.ten).outerjoin(MODELS.User, MODELS.User.id == MODELS.History.nguoi_dung_id)
           .outerjoin(MODELS.Device, MODELS.Device.id == MODELS.History.thiet_bi_id)
           .where(*conditions, text(_HAS_VISIBLE_CELL_SQL).bindparams(an=sorted(set().union(*HIDDEN_CELLS.values())))))
    if before_id is not None:
        query = query.where(MODELS.History.id < before_id)
    items = session.execute(query.order_by(MODELS.History.id.desc()).limit(limit + 1)).all()
    has_more, items = len(items) > limit, items[:limit]
    batches = {}
    for entry, full_name, device_name in items:
        cell = cells(entry.bang, entry.truoc, entry.sau)
        if entry.viec == 'sua' and not cell:
            continue
        batch = batches.setdefault(entry.luot, {'luot': entry.luot, 'luc': _timestamp(entry.luc), 'email': entry.email or '', 'ten': _person_name(full_name, entry.email),
                                      'nguon': entry.nguon, 'thiet_bi': device_name or '', 'cac_dong': []})
        batch['cac_dong'].append({'lich_su_id': entry.id, 'viec': entry.viec, 'ma_dong': entry.ma or '', 'ma_ho_so': entry.ma_ho_so or '',
                              'ban_ghi_id': entry.ban_ghi_id, 'nhom': entry.nhom or '', 'phien_ocr_id': entry.phien_ocr_id, 'o': cell})
    return {'luot': list(batches.values()), 'truoc_id': items[-1][0].id if has_more else None}


# ------------------------------------------------------------------------------------------------------------ rà soát
def review_condition(ocr_session, table='', record_code='', row_code=''):
    """Điều kiện trên LichSu của một phiên OCR (bảng / hồ sơ / dòng), gồm cả dòng đã xóa."""
    L = MODELS.History
    scope = L.phien_ocr_id == ocr_session.id
    if table:
        aliased_row = aliased(MODELS.ReviewRow)
        scope = and_(scope, func.coalesce(select(aliased_row.bang).where(aliased_row.id == L.ban_ghi_id).scalar_subquery(), L.nhom) == table)
    if record_code or row_code:                                     # lần sửa cũ không rõ phiên: cùng địa bàn, cùng hồ sơ / dòng
        scope = or_(scope, and_(L.phien_ocr_id.is_(None), L.dia_ban_id == ocr_session.dia_ban_id))
    return [L.bang == 'ra_soat_dong', scope, *([L.ma_ho_so == record_code] if record_code else []), *([L.ma == row_code] if row_code else [])]


_EDITED_CELLS_SQL = text("""
SELECT DISTINCT ON (d.ma_dong, k.cot) d.ma_dong, k.cot, l.luc, l.nguon, l.email, n.ho_ten, l.truoc -> k.cot AS cu
FROM lich_su l JOIN ra_soat_dong d ON d.phien_ocr_id = l.phien_ocr_id AND d.ma_dong = l.ma
LEFT JOIN ra_soat_dong x ON x.id = l.ban_ghi_id
LEFT JOIN nguoi_dung n ON n.id = l.nguoi_dung_id
CROSS JOIN LATERAL jsonb_object_keys(coalesce(l.truoc, '{}') || coalesce(l.sau, '{}')) AS k(cot)
WHERE l.phien_ocr_id = :po AND l.bang = 'ra_soat_dong' AND l.viec = 'sua' AND l.nguon <> 'ocr' AND d.phien_ocr_id = :po AND d.bang = :bang
  AND (x.id = d.id OR (x.id IS NULL AND l.nhom = d.bang)) AND k.cot = ANY (:cot)
ORDER BY d.ma_dong, k.cot, l.id DESC""")


def edited_cell(session, ocr_session, table):
    """{mã dòng: {cột: {luc, ai, nguon, cu}}} — lần sửa cuối (không phải máy đọc) của từng ô các dòng đang có trong bảng."""
    result = {}
    for r in session.execute(_EDITED_CELLS_SQL, {'po': ocr_session.id, 'bang': table, 'cot': list(review_column())}):
        result.setdefault(r.ma_dong, {})[r.cot] = {'luc': _timestamp(r.luc), 'ai': _person_name(r.ho_ten, r.email), 'nguon': r.nguon, 'cu': show_cell(r.cot, r.cu)}
    return result


def deleted_row(session, ocr_session, table):
    """Dòng đã xóa khỏi bảng mà mã dòng đó nay không có trong bảng — mỗi mã lần xóa cuối, mới xóa trước."""
    L, D = MODELS.History, MODELS.ReviewRow
    still_present = select(literal(1)).where(D.phien_ocr_id == ocr_session.id, D.bang == table, D.ma_dong == L.ma).exists()
    latest_ids = select(func.max(L.id)).where(L.phien_ocr_id == ocr_session.id, L.bang == 'ra_soat_dong', L.viec == 'xoa', L.nhom == table, ~still_present).group_by(L.ma)
    items = session.execute(select(L, MODELS.User.ho_ten).outerjoin(MODELS.User, MODELS.User.id == L.nguoi_dung_id).where(L.id.in_(latest_ids))
                       .order_by(L.id.desc()).limit(DELETED_ROW_MAXIMUM)).all()
    return [{'lich_su_id': entry.id, 'luc': _timestamp(entry.luc), 'email': entry.email or '', 'ten': _person_name(full_name, entry.email), 'nguon': entry.nguon,
             'ma_dong': entry.ma or '', 'ma_ho_so': entry.ma_ho_so or '', 'ho_ten': _text((entry.truoc or {}).get('H')),
             'o': cells(entry.bang, entry.truoc, None)} for entry, full_name in items]


# ------------------------------------------------------------------------------------------------------------ khôi phục
def raw_value(bg):
    """Ô người sửa được của một dòng rà soát, dạng như truoc / sau của lich_su."""
    return {**bg.gia_tri, 'trang_thai': bg.trang_thai, 'ghi_chu': bg.ghi_chu}


def equal(a, b):
    return a == b or (a in (None, '') and b in (None, ''))


def cell_of_pass(entry):
    """Cột người sửa được mà lần sửa `entry` đã đổi."""
    return [c for c in review_column() if c in (entry.truoc or {}) or c in (entry.sau or {})]


def row_part(entry):
    """before của lần xóa → các cột của dòng để thêm lại đúng như lúc xóa (gia_tri, may, trang_thai, ghi_chu)."""
    _, review = REVIEW.error()
    columns, t = {c for c, _ in review.DATA_COLUMNS}, dict(entry.truoc or {})
    status, note = t.pop('trang_thai', None) or review.STATUS_PENDING, t.pop('ghi_chu', None) or ''
    cell = {k: v for k, v in t.items() if k not in HIDDEN_CELLS['ra_soat_dong']}
    return {'gia_tri': {k: v for k, v in cell.items() if k in columns}, 'may': {k: v for k, v in cell.items() if k not in columns},
            'trang_thai': status, 'ghi_chu': note}
