"""Kiểm trùng xuyên trang (28/11/2026 — docs/ke-hoach-cai-thien.md CN-5): POST /api/v1/dia-ban/{id}/kiem-trung (thân JSON; GET ?ma=&sheet_parcel= không nhận cccd — routers/kiem_trung.py).
Một mã GCN / một tờ–thửa / một số CCCD → những nơi CÙNG địa bàn đã có đúng khóa đó ở trang khác, kèm khóa để mở bản kia. Năm nhóm, mã nhóm là mã
trang của giao diện: Tiếp nhận hồ sơ (`tiep_nhan`, chỉ theo mã), Nhập đơn đăng ký (`nhap_don`: mã, tờ–thửa, CCCD), Rà soát OCR (`ra_soat_ocr`: mã hồ sơ /
ô C, tờ–thửa V/W hoặc T/U, ô I), Sổ theo dõi (`so_theo_doi`: mã hồ sơ GCN/GT / mã đơn, tờ–thửa; sổ không giữ số CCCD), danh sách đã làm / Biểu 1
(`da_lam`: mã, tờ–thửa). Chỉ đọc; dựa trên cách của trung_tam/tim.py (tìm toàn cục) nhưng KHỚP ĐỦ khóa, không khớp một phần.

- `ma`: chuẩn hóa như config.dossier_code_key, so bỏ khoảng trắng. `sheet_parcel`: "12/45", "12-45", "tờ 12 thửa 45"… như tim.doan_kieu.
- `cccd`: chỉ khớp ĐỦ số (9 số CMND hoặc 12 số CCCD, bỏ khoảng trắng / dấu chấm / gạch), không khớp một phần. Mỗi lượt hỏi theo CCCD ghi MỘT dòng nhật ký
  (`tim_cccd`) — số chỉ ghi bốn số cuối, không lưu cả số vào nhật ký.
- Hồ sơ / đơn đã hủy không tính. Mỗi nhóm tối đa SO_MOI_NHOM kết quả + cờ `con_nua`. `bo_qua_don` / `bo_qua_tn`: id đơn / hồ sơ tiếp nhận đang mở (khỏi
  tự báo trùng với chính nó)."""

import re

from sqlalchemy import Text, any_, cast, func, literal, or_, select, text
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, JSONPATH
from sqlalchemy.exc import OperationalError

from trung_tam import ban_do as BDT
from trung_tam import mo_hinh as M
from trung_tam import nhat_ky
from trung_tam import so_sach as SS
from trung_tam import theo_doi as TD
from trung_tam import tim as TIM
from trung_tam.loi import overloaded

GROUP = ('tiep_nhan', 'nhap_don', 'ra_soat_ocr', 'so_theo_doi', 'da_lam')
PER_GROUP = TIM.PER_GROUP
QUERY_LIMIT = '3s'  # statement_timeout của giao dịch tuyến (jsonb_path_exists / ô JSON của rà soát không có chỉ mục): quá hạn → 503 qua_tai
_ID_NUMBER_RE = re.compile(r'\d{9}|\d{12}')
# số CCCD trên đơn: đơn làm ở trang Nhập đơn (form.than.du_lieu.cccd; đơn nhiều người: cac_nguoi[*]) / điện thoại (form.form.idNumber) / kết quả đọc thẻ (form.cccd.so)
_KEY_CCCD = ('cccd', 'idNumber')                 # khóa JSON chứa số CCCD ở bất kỳ tầng nào của form


class WrongKey(ValueError):
    """Khóa gửi lên không dùng được (tờ–thửa không đọc ra, CCCD không đủ số) — tuyến trả 422 kèm tên tham số."""

    def __init__(self, field, message):
        super().__init__(message)
        self.field, self.message = field, message


def normalize_key(code, map_parcel, id_number):
    """(ma, sheet_parcel, cccd) chuỗi gửi lên (trống = không hỏi) → {'ma': khóa bỏ khoảng trắng, 'sheet_parcel': (tờ, thửa), 'cccd': đủ số}; không hỏi gì → KhoaSai."""
    keys = {}
    code = ' '.join((code or '').split())
    if code:
        key = TIM._config().dossier_code_key(code).replace(' ', '')
        if not key:
            raise WrongKey('ma', 'Mã hồ sơ không đọc được.')
        keys['ma'] = key
    parcel_text = ' '.join((map_parcel or '').split())
    if parcel_text:
        match = TIM._SHEET_PARCEL_RE.fullmatch(' '.join(TIM._config().unaccented(parcel_text).split()))
        if not match:
            raise WrongKey('to_thua', 'Tờ–thửa gõ dạng 12/45.')
        keys['to_thua'] = (match.group(1), match.group(2))
    number = re.sub(r'[\s.\-]', '', id_number or '')
    if number:
        if not _ID_NUMBER_RE.fullmatch(number):
            raise WrongKey('cccd', 'Số CCCD phải đủ 12 số (CMND 9 số).')
        keys['cccd'] = number
    if not keys:
        raise WrongKey('ma', 'Cho ít nhất một trong mã hồ sơ, tờ–thửa, số CCCD.')
    return keys


def mask_cccd(number):
    return '*' * (len(number) - 4) + number[-4:]


def _merge(results_by_kind):
    """{kiểu: [(khóa dòng, dict)]} → ([{…, 'khop': [kiểu…]}] tối đa SO_MOI_NHOM theo thứ tự gặp, còn nữa)."""
    merged = {}
    for kind, items in results_by_kind.items():
        for key, row in items:
            merged.setdefault(key, {**row, 'khop': []})['khop'].append(kind)
    items = list(merged.values())
    return items[:PER_GROUP], len(items) > PER_GROUP


def _intake(session, locality_id, keys, skip):
    if 'ma' not in keys:
        return {}
    T = M.IntakeDossier
    conds = [T.dia_ban_id == locality_id, T.trang_thai != 'huy', TIM._strip_spaces(T.khoa_ma) == keys['ma']]
    if skip.get('tn'):
        conds.append(T.id != skip['tn'])
    rows = session.execute(select(T.id, T.ngay, T.ma, T.thon, T.trang_thai).where(*conds).order_by(T.ngay.desc(), T.id.desc()).limit(PER_GROUP + 1)).all()
    return {'ma': [(h.id, {'id': h.id, 'ngay': h.ngay.isoformat(), 'nhan': h.ma or '',
                           'phu': TIM._join_parts(TIM._format_date(h.ngay), h.thon, TIM.INTAKE_STATUS.get(h.trang_thai))}) for h in rows]}


def _forms(session, locality_id, keys, skip):
    D = M.RegistrationForm
    conditions = {}
    if 'ma' in keys:
        conditions['ma'] = TIM._strip_spaces(D.khoa_ma) == keys['ma']
    if 'to_thua' in keys:
        map_sheet, parcel = keys['to_thua']
        path_vars = {'t': map_sheet, 'n': parcel, 'tn': int(map_sheet) if map_sheet.isdigit() else map_sheet, 'nn': int(parcel) if parcel.isdigit() else parcel}
        conditions['to_thua'] = func.jsonb_path_exists(D.form, TIM._PARCEL_JSONPATH, literal(path_vars, JSONB))
    if 'cccd' in keys:
        # số lưu có thể có khoảng trắng / chấm / gạch giữa các chữ số: so bằng like_regex dựng từ chính các chữ số (đã kiểm \d{9}|\d{12})
        pattern = '^\\\\s*' + '[\\\\s.-]*'.join(keys['cccd']) + '\\\\s*$'
        conditions['cccd'] = or_(*(func.jsonb_path_exists(D.form, cast(literal(f'$.**.{key} ? (@ like_regex "{pattern}")'), JSONPATH)) for key in _KEY_CCCD),
                         func.jsonb_path_exists(D.form, cast(literal(f'$.cccd.so ? (@ like_regex "{pattern}")'), JSONPATH)))
    results_by_kind = {}
    for kind, conds in conditions.items():
        where_conds = [D.dia_ban_id == locality_id, D.trang_thai != 'huy', conds]
        if skip.get('don'):
            where_conds.append(D.id != skip['don'])
        rows = session.execute(select(D.id, D.ma, D.ho_ten, D.thon, D.ngay_luu, D.trang_thai).where(*where_conds)
                             .order_by(D.ngay_luu.desc(), D.id.desc()).limit(PER_GROUP + 1)).all()
        results_by_kind[kind] = [(row.id, {'id': row.id, 'nhan': row.ho_ten or row.ma, 'phu': TIM._join_parts(row.ma if row.ho_ten else '', row.thon, TIM._format_date(row.ngay_luu),
                                                                              TIM.FORM_STATUS.get(row.trang_thai))}) for row in rows]
    return results_by_kind


def _review(session, locality_id, keys, skip):
    R, P = M.ReviewRow, M.OcrSession
    cell = lambda cell_col: R.gia_tri[cell_col].astext                                 # noqa: E731
    conditions = {}
    if 'ma' in keys:
        conditions['ma'] = or_(TIM._strip_spaces(func.lower(R.ma_ho_so)) == keys['ma'], TIM._strip_spaces(func.lower(cell('C'))) == keys['ma'])
    if 'to_thua' in keys:
        map_sheet, parcel = TIM._normalize_number(keys['to_thua'][0]), TIM._normalize_number(keys['to_thua'][1])
        conditions['to_thua'] = or_(*((TIM._normalize_number_sql(cell(map_col)) == map_sheet) & (TIM._normalize_number_sql(cell(parcel_col)) == parcel) for map_col, parcel_col in (('V', 'W'), ('T', 'U'))))
    if 'cccd' in keys:
        # ô I một số (có thể ngăn bằng khoảng trắng / chấm / gạch) hoặc nhiều số cách nhau bằng dấu không phải số: cả ô bỏ chữ không phải số == số, hoặc số đứng riêng một dãy chữ số
        conditions['cccd'] = or_((func.length(cell('I')) <= 30) & (func.regexp_replace(cell('I'), '[^0-9]', '', 'g') == keys['cccd']),
                         cell('I').op('~')(f'(^|[^0-9]){keys["cccd"]}([^0-9]|$)'))
    config, results_by_kind = TIM._config(), {}
    for kind, conds in conditions.items():
        rows = session.execute(select(R.ma_dong, R.bang, R.ma_ho_so, R.trang_thai, cell('H').label('h'), cell('O').label('o'), P.ma.label('phien'),
                                    P.manifest['don_vi'].astext.label('don_vi'))
                             .join(P, P.id == R.phien_ocr_id).where(P.dia_ban_id == locality_id, R.trang_thai != 'Loại bỏ', conds).order_by(P.id.desc(), R.id).limit(PER_GROUP + 1)).all()
        results_by_kind[kind] = [((r.phien, r.bang, r.ma_dong), {'phien': r.phien, 'bang': r.bang, 'dong': r.ma_dong, 'nhan': r.h or r.o or r.ma_ho_so,
                                                    'phu': TIM._join_parts(r.ma_ho_so, config.session_name(r.phien, r.don_vi), r.trang_thai)}) for r in rows]
    return results_by_kind


def _tracking(session, locality_id, keys, skip):
    T = M.ParcelTracking
    tracking_core, _ = TD.error()
    conditions = {}
    if 'ma' in keys:
        # ô có thể ghi nhiều mã (ngăn bằng dấu phẩy / chấm phẩy / xuống dòng): tách từng mã, bỏ khoảng trắng, so đủ ngay trong SQL; lọc thô khoa_tim trước cho rẻ
        def code_in(column):
            compact = func.regexp_replace(func.regexp_replace(func.lower(T.gia_tri[column].astext), '[\\n\\r;]+', ',', 'g'), '[ \\t]', '', 'g')
            return literal(keys['ma']) == any_(func.regexp_split_to_array(compact, ',', type_=ARRAY(Text)))
        conditions['ma'] = (TIM._strip_spaces(T.khoa_tim).contains(keys['ma'], autoescape=True)) & or_(code_in('Hồ sơ GCN/GT'), code_in('Đơn ĐKĐĐ'))
    if 'to_thua' in keys:
        key = BDT.error()[0].parcel_key(*keys['to_thua'])
        if key:
            conditions['to_thua'] = T.ma_to_thua == key
    results_by_kind = {}
    for kind, conds in conditions.items():
        rows = session.execute(select(T.tab, T.ma_to_thua, T.gia_tri['Số tờ bản đồ'].astext.label('to'), T.gia_tri['Số thứ tự thửa đất'].astext.label('thua'),
                                    T.gia_tri['Chủ sử dụng xác minh'].astext.label('xm'), T.gia_tri['Thông tin chủ'].astext.label('chu'))
                             .where(T.dia_ban_id == locality_id, conds).order_by(T.tab.desc(), T.thu_tu, T.id).limit(PER_GROUP + 1)).all()
        results_by_kind[kind] = [((r.tab, r.ma_to_thua), {'tab': r.tab, 'ma_to_thua': r.ma_to_thua, 'nhan': f'Tờ {r.to} thửa {r.thua}' if r.to and r.thua else r.ma_to_thua,
                                             'phu': TIM._join_parts(r.xm or r.chu, tracking_core.SHEET_LABELS.get(r.tab, r.tab))}) for r in rows]
    return results_by_kind


def _done_list(session, locality_id, keys, skip):
    L = M.DoneRow
    conditions = {}
    if 'ma' in keys:
        conditions['ma'] = TIM._strip_spaces(L.khoa_ma) == keys['ma']
    if 'to_thua' in keys:
        key = SS.error()[2].parcel_key(*keys['to_thua'])
        if key:
            conditions['to_thua'] = L.to_thua == key
    results_by_kind = {}
    for kind, conds in conditions.items():
        rows = session.execute(select(L.dong, L.ma, L.to_thua, L.chu).where(L.dia_ban_id == locality_id, conds).order_by(L.dong).limit(PER_GROUP + 1)).all()
        results_by_kind[kind] = [(h.dong, {'dong': h.dong, 'nhan': h.ma or h.to_thua or '', 'phu': TIM._join_parts(h.chu, f'dòng {h.dong}')}) for h in rows]
    return results_by_kind


_HANDLERS = {'tiep_nhan': _intake, 'nhap_don': _forms, 'ra_soat_ocr': _review, 'so_theo_doi': _tracking, 'da_lam': _done_list}


def duplicate_check(session, actor, locality_id, keys, skip=None):
    """→ {'khoa': {…, 'cccd': đã che}, 'nhom': [{'ma', 'ds', 'con_nua'}] theo NHOM}. Hỏi theo CCCD → ghi một dòng nhật ký `tim_cccd` (cùng giao dịch)."""
    groups = []
    session.execute(text("SELECT set_config('statement_timeout', :v, true)"), {'v': QUERY_LIMIT})     # hết giao dịch của tuyến là hết hiệu lực
    try:
        for code in GROUP:
            items, more = _merge(_HANDLERS[code](session, locality_id, keys, skip or {}))
            groups.append({'ma': code, 'ds': items, 'con_nua': more})
    except OperationalError as e:
        if getattr(e.orig, 'sqlstate', None) != '57014':        # query_canceled: quá HAN_TRUY_VAN
            raise
        raise overloaded() from None
    shown = {key: v for key, v in keys.items() if key != 'cccd'}
    if 'cccd' in keys:
        shown['cccd'] = mask_cccd(keys['cccd'])
        nhat_ky.write(session, actor, 'tim_cccd', 'kiem_trung', shown['cccd'], after={'so_cccd': shown['cccd'], 'so_ket_qua': sum(len(n['ds']) for n in groups)}, locality_id=locality_id)
    if 'to_thua' in shown:
        shown['to_thua'] = list(shown['to_thua'])
    return {'khoa': shown, 'nhom': groups}
