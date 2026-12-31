"""Rà soát OCR trên máy chủ trung tâm (GĐ3) — bảng rà soát nằm trong CSDL, khóa lạc quan THEO DÒNG: nhiều người rà soát cùng một bảng
cùng lúc; chỉ khi hai người sửa cùng một dòng thì người sau nhận 409 kèm bản mới. Tuyến ghi theo mẫu routers/dia_ban.py.

GET    /api/v1/dia-ban/{id}/phien-ocr          quyền xem — phiên OCR của địa bàn (mới nhất trước) + bảng của mỗi phiên kèm số dòng
GET    /api/v1/phien-ocr/{id}/ra-soat?bang=    quyền xem — dòng của bảng (dạng ô form như giao diện trên máy + id, phien_ban), thống kê,
                                               gợi ý ô chọn (địa chỉ: đã có trong bảng rồi địa chỉ 2 cấp của từng thôn), bố cục form,
                                               `so_nen` (câu ghi sổ theo dõi nền), `su_kien_id` (con trỏ để nối SSE /api/v1/su-kien?tu=…)
GET    /api/v1/phien-ocr/{id}/so-nen?bang=     quyền xem — {cau}: câu ghi sổ theo dõi nền của bảng lúc này (trang hỏi lại khi việc
                                               `update_number` của phiên đổi trạng thái)
PATCH  /api/v1/ra-soat-dong/{id}               quyền sửa — {phien_ban, form, trang_thai, ghi_chu}: lưu ô đã sửa của một dòng
POST   /api/v1/ra-soat-dong/{id}/chep          quyền sửa — như PATCH, rồi thêm dòng mới chép mọi ô đang có trên form → 201
DELETE /api/v1/ra-soat-dong/{id}?phien_ban=…   quyền sửa — xóa dòng thừa (dòng máy đọc cuối cùng của hồ sơ, dòng chờ #0: 422)
PUT    /api/v1/dia-ban/{id}/dang-lam           quyền xem — {tab, phien_ocr_id, bang, ma_ho_so, ma_dong}: tab này đang mở hồ sơ nào
                                               (phien_ocr_id null = không mở hồ sơ nào) → {nguoi: [người KHÁC đang làm ở địa bàn —
                                               ten, phien_ocr_id, phien, bang, ma_ho_so, ma_dong]}; trang gửi lại mỗi 20 giây
DELETE /api/v1/dia-ban/{id}/dang-lam?tab=…      quyền xem — tab rời trang (204). Chỉ để biết, không khóa (trung_tam/dang_lam.py)

Giá trị form là chữ thô của ô; máy chủ đổi kiểu và tính thay đổi bằng đúng quy tắc của giao diện trên máy (ui/core/ra_soat.py).
Lưu / thêm dòng chép với trạng thái Đã kiểm / Loại bỏ thì hẹn ghi sổ theo dõi nền (trung_tam/so_nen.py — việc `update_number` hẹn giờ);
trả lời kèm `so_nen` (câu trạng thái) như giao diện trên máy.
Chia / gộp bảng: routers/ra_soat_chia_gop.py. Phiên đang có việc OCR *Ép chạy lại* (chờ / đang chạy) thì mọi lệnh ghi vào bảng trả
423 `dang_ep_chay_lai` và bảng trả kèm `canh_bao_phien` (may_tho.chan_khi_ep_chay_lai — trường hợp duy nhất cần chặn; OCR thường, Bước 5
và ghi sổ nền gộp theo ô nên không chặn)."""

import unicodedata

from fastapi import APIRouter, Query
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from trung_tam import dang_lam as DL
from trung_tam import dong_bo, may_tho, nhat_ky
from trung_tam import mo_hinh as M
from trung_tam import ra_soat as RS
from trung_tam import so_nen as SN
from trung_tam import so_sach as SS
from trung_tam.csdl import SESSION
from trung_tam.dong_bo import REPLAY_LOCK, ReplayRequest
from trung_tam.loi import DATA_CHANGED, INVALID_DATA, NOT_FOUND, ApiError
from trung_tam.xac_thuc import SIGN_IN, CurrentUser, check_permission

router = APIRouter(prefix='/api/v1')
EVENT_OBJECT = 'ra_soat_dong'


class Luu(BaseModel):
    phien_ban: int
    form: dict[str, str] = {}
    trang_thai: str
    ghi_chu: str = ''


def _nfc(s):
    return unicodedata.normalize('NFC', str(s if s is not None else '')).strip()


def _require_ocr_session(session, id_):
    ocr_session = session.get(M.OcrSession, id_)
    if ocr_session is None:
        raise ApiError(404, NOT_FOUND, 'Không có phiên OCR này.')
    return ocr_session


def _require_row(session, id_):
    """→ (bản ghi, phiên OCR) hoặc 404."""
    record = session.get(M.ReviewRow, id_)
    if record is None:
        raise ApiError(404, NOT_FOUND, 'Không có dòng rà soát này (có thể đã bị xóa) — đọc lại bảng.')
    return record, session.get(M.OcrSession, record.phien_ocr_id)


def _event_data(record, row=None):
    kq = {'phien_ocr_id': record.phien_ocr_id, 'bang': record.bang, 'id': record.id, 'ma_dong': record.ma_dong}
    return kq if row is None else {**kq, 'dong': row}


# ------------------------------------------------------------------------------------------------------------ đọc
@router.get('/dia-ban/{id_}/phien-ocr')
def danh_sach_phien(id_: int, user: CurrentUser = SIGN_IN, session: Session = SESSION):
    if session.get(M.Locality, id_) is None:
        raise ApiError(404, NOT_FOUND, 'Không có địa bàn này.')
    check_permission(session, user, id_, 'xem')
    ds = session.execute(select(M.OcrSession).where(M.OcrSession.dia_ban_id == id_).order_by(M.OcrSession.id.desc())).scalars().all()
    bang = RS.tables(session, [p.id for p in ds])
    RS.error()                                            # nạp scripts/ vào sys.path
    import config                                       # tên phiên có dấu theo thôn như 8501 (config.session_name)
    return [{'id': p.id, 'ma': p.ma, 'ten': config.session_name(p.ma, (p.manifest or {}).get('don_vi')), 'bang': bang.get(p.id, [])} for p in ds]


@router.get('/phien-ocr/{id_}/ra-soat')
def bang_ra_soat(id_: int, bang: str = '', user: CurrentUser = SIGN_IN, session: Session = SESSION):
    ocr_session = _require_ocr_session(session, id_)
    check_permission(session, user, ocr_session.dia_ban_id, 'xem')
    ra_soat, review = RS.error()
    su_kien_id = dong_bo.latest_event_id(session)                 # đọc TRƯỚC dòng: sự kiện tới sau con trỏ này app nhận qua SSE
    cac = [b['ten'] for b in RS.tables(session, [ocr_session.id]).get(ocr_session.id, [])]
    if not cac:
        raise ApiError(404, 'chua_co_bang', 'Phiên này chưa có bảng rà soát trên máy chủ.')
    ten = bang or cac[0]
    if ten not in cac:
        raise ApiError(404, NOT_FOUND, 'Phiên này không có bảng rà soát tên đó.')
    ds = RS.read_table(session, ocr_session.id, ten)
    dong = [RS.row_from_record(record) for record in ds]
    theo_ma = {}
    for d in dong:
        theo_ma.setdefault(d['_ma_ho_so'], []).append(d)
    da_lam = None
    if dong:                                                        # như giao diện trên máy: hồ sơ của bảng đã có trong danh sách đã làm
        dl = ra_soat.done_list_for_session(dong, source=(SS.read_done(session, ocr_session.dia_ban_id)[0], ''))
        da_lam = {'ten': dl['ten'], 'canh_bao': dl['canh_bao'], 'ma': [[m, d] for m, d in sorted(dl['ma'].items())],
                  'to_thua': [list(x) for x in dl['to_thua']]}
    da = sum(d['_trang_thai'] == review.STATUS_DONE for d in dong)
    loai = sum(d['_trang_thai'] == review.STATUS_REJECTED for d in dong)
    db = session.get(M.Locality, ocr_session.dia_ban_id)
    dc_thon = RS.hamlet_address(session, db)
    ten_thon = session.execute(select(M.Hamlet.ten).where(M.Hamlet.dia_ban_id == db.id).order_by(M.Hamlet.thu_tu, M.Hamlet.id)).scalars().all()
    return {'phien': {'id': ocr_session.id, 'ma': ocr_session.ma, 'dia_ban_id': ocr_session.dia_ban_id}, 'bang': ten, 'cac_bang': cac, 'su_kien_id': su_kien_id,
            'dong': [{**ra_soat.row_json(d, theo_ma[d['_ma_ho_so']]), 'id': record.id, 'phien_ban': record.phien_ban} for record, d in zip(ds, dong)],
            'thong_ke': {'tong': len(dong), 'da': da, 'loai': loai, 'chua': len(dong) - da - loai},
            'goi_y': {'loai_dat': ra_soat.land_type_options('', ra_soat.template_land_type_codes(), ra_soat.land_type_counts(dong)),
                      'dia_chi': ra_soat.address_options(dong, hamlet_address_list=dc_thon),
                      'co_dinh': ra_soat.FIXED_OPTIONS, 'dia_chi_phien': ra_soat.session_address(ocr_session.ma, ten_thon, dc_thon)},
            'ma_xa': db.ma_xa or '',  # trang tính C của dòng đơn ngay khi gõ V / W (19/11/2026)
            'so_nen': SN.message_of(session, ocr_session, ten), 'canh_bao_phien': _session_warning(session, ocr_session, ten), 'da_lam': da_lam, 'ten_cot': {c: t for c, t in review.DATA_COLUMNS if not c.startswith('_')},
            'bo_cuc': {'thuong': [[list(c), list(w)] for c, w in ra_soat.form_layout(False)],
                       'don': [[list(c), list(w)] for c, w in ra_soat.form_layout(True)]}}


def _session_warning(session, ocr_session, table_name):
    v = None if '_cu_' in table_name else may_tho.force_rerun_open(session, ocr_session)
    return may_tho.force_rerun_message(v) if v is not None else ''


@router.get('/phien-ocr/{id_}/so-nen')
def so_nen(id_: int, bang: str = '', user: CurrentUser = SIGN_IN, session: Session = SESSION):
    ocr_session = _require_ocr_session(session, id_)
    check_permission(session, user, ocr_session.dia_ban_id, 'xem')
    return {'cau': SN.message_of(session, ocr_session, bang or SN.STEP_RUNNER.TABLE_DEFAULT)}


def _schedule_ledger_update(session, user, ocr_session, table_name, status):
    """Sau một lần lưu có trạng thái Đã kiểm / Loại bỏ: hẹn ghi sổ theo dõi nền → (đã hẹn?, câu trạng thái ghi sổ của bảng)."""
    _, review = RS.error()
    da_hen = status != review.STATUS_PENDING and SN.schedule_update(session, user, ocr_session, table_name)
    return da_hen, SN.message_of(session, ocr_session, table_name)


# ------------------------------------------------------------------------------------------------------------ lưu / thêm dòng chép
def _validated_changes(session, record, ocr_session, payload):
    """Form thô → (dòng gốc, giá trị sau đổi kiểu, thay đổi so với bản ghi đang có). Sai → 422."""
    ra_soat, review = RS.error()
    if payload.trang_thai not in review.STATUSES:
        raise ApiError(422, INVALID_DATA, f'Trạng thái phải là một trong {", ".join(review.STATUSES)}.', truong='trang_thai')
    goc = RS.row_from_record(record)
    try:
        vals, loi_so = ra_soat.form_values(payload.form, goc, bool(ra_soat.is_form_row(goc)), commune_code=session.get(M.Locality, ocr_session.dia_ban_id).ma_xa or '')
    except ra_soat.FormValueError as e:
        raise ApiError(422, INVALID_DATA, e.message, truong=e.field) from None
    if loi_so:
        raise ApiError(422, INVALID_DATA, 'Chưa lưu — ô diện tích sai: ' + '; '.join(loi_so) + '. Sửa lại rồi Lưu (các ô đã gõ còn trên form).',
                     truong='form')
    return goc, vals, ra_soat.row_changes(goc, vals, payload.trang_thai, _nfc(payload.ghi_chu))


def _save_row_changes(session, user, record, ocr_session, read_version, changes, absent_columns=()):
    """Ghi thay đổi của một dòng đúng phiên bản app đã đọc (lệch → 409 kèm bản mới) + nhật ký trước / sau từng ô đổi → bản ghi mới.
    vang_lai (khôi phục): cột trước lần sửa thuộc nhóm "bảng không có" — ô trống lại thì lại vắng, không thành ô người kiểm đã xóa."""
    if read_version != record.phien_ban:              # giá trị mới dựng từ bản đang có: bản app đọc phải đúng là bản đó
        raise ApiError(409, DATA_CHANGED, 'Dòng này vừa được người khác sửa — chưa ghi; xem bản mới rồi sửa lại.',
                     hien_tai=RS.to_row(record, RS.same_dossier(session, record)))
    gia_tri = dict(record.gia_tri)
    truoc, sau, cot = {}, {}, {}
    for k, v in changes.items():
        if k == '_trang_thai':
            truoc['trang_thai'], sau['trang_thai'], cot['trang_thai'] = record.trang_thai, v, v
        elif k == '_ghi_chu':
            truoc['ghi_chu'], sau['ghi_chu'], cot['ghi_chu'] = record.ghi_chu, v, v
        else:
            moi = RS.encrypt(v)
            truoc[k], sau[k] = gia_tri.get(k), moi
            if moi is None:
                gia_tri.pop(k, None)
            else:
                gia_tri[k] = moi
    vang = [c for c in record.may.get(RS.NO_COLUMN, ()) if c not in gia_tri]
    if set(absent_columns) - set(vang):
        vang = [c for c, _ in RS.error()[1].DATA_COLUMNS if c in vang or c in absent_columns and c not in gia_tri]
    if vang != list(record.may.get(RS.NO_COLUMN, ())):           # người kiểm điền ô của cột bảng không có: từ nay dòng này có cột đó
        cot['may'] = {**{k: v for k, v in record.may.items() if k != RS.NO_COLUMN}, **({RS.NO_COLUMN: vang} if vang else {})}
    moi_bg = dong_bo.update_record(session, M.ReviewRow, record.id, read_version, {**cot, 'gia_tri': gia_tri},
                              lambda x: RS.to_row(x, RS.same_dossier(session, x)))
    nhat_ky.write(session, user, 'sua', EVENT_OBJECT, record.id, before={'ma_dong': record.ma_dong, **truoc}, after=sau, locality_id=ocr_session.dia_ban_id)
    return moi_bg


@router.patch('/ra-soat-dong/{id_}')
def luu(id_: int, payload: Luu, user: CurrentUser = SIGN_IN, replay: ReplayRequest = REPLAY_LOCK, session: Session = SESSION):
    record, ocr_session = _require_row(session, id_)
    check_permission(session, user, ocr_session.dia_ban_id, 'sua')
    may_tho.block_when_forcing_rerun(session, ocr_session, record.bang)
    if (cu := dong_bo.replay(session, user, replay)) is not None:
        return cu
    _, _, changes = _validated_changes(session, record, ocr_session, payload)
    if not changes:
        return dong_bo.reply(session, replay, 200, {'khong_doi': True, 'thong_bao': 'Không có gì thay đổi.',
                                                 'dong': RS.to_row(record, RS.same_dossier(session, record)), 'so_nen': SN.message_of(session, ocr_session, record.bang),
                                                 'da_hen_so_nen': False})
    record = _save_row_changes(session, user, record, ocr_session, payload.phien_ban, changes)
    row = RS.to_row(record, RS.same_dossier(session, record))
    dong_bo.emit(session, 'sua', EVENT_OBJECT, record.id, ocr_session.dia_ban_id, _event_data(record, row))
    tb = f'Đã lưu {record.ma_dong}' + (f' — C thành {changes["C"] or "(trống: thiếu tờ / thửa)"}' if row['la_dong_don'] and 'C' in changes else '')
    da_hen, cau_so = _schedule_ledger_update(session, user, ocr_session, record.bang, payload.trang_thai)
    return dong_bo.reply(session, replay, 200, {'khong_doi': False, 'thong_bao': tb, 'dong': row, 'so_nen': cau_so, 'da_hen_so_nen': da_hen})


@router.post('/ra-soat-dong/{id_}/chep')
def them_dong_chep(id_: int, payload: Luu, user: CurrentUser = SIGN_IN, replay: ReplayRequest = REPLAY_LOCK, session: Session = SESSION):
    record, ocr_session = _require_row(session, id_)
    check_permission(session, user, ocr_session.dia_ban_id, 'sua')
    may_tho.block_when_forcing_rerun(session, ocr_session, record.bang)
    if (cu := dong_bo.replay(session, user, replay)) is not None:
        return cu
    ra_soat, _ = RS.error()
    goc, vals, changes = _validated_changes(session, record, ocr_session, payload)
    if changes:
        record = _save_row_changes(session, user, record, ocr_session, payload.phien_ban, changes)
    cung = RS.same_dossier(session, record, key=True)                      # giữ khóa cả hồ sơ: hai người thêm cùng lúc không trùng #tay<n>
    if record.id not in [x.id for x in cung]:                           # dòng gốc vừa bị người khác xóa trong lúc chờ khóa
        raise ApiError(404, NOT_FOUND, 'Không có dòng rà soát này (có thể đã bị xóa) — đọc lại bảng.')
    chep = ra_soat.copied_row({**goc, **vals}, [RS.row_from_record(x) for x in cung])
    moi = M.ReviewRow(phien_ocr_id=record.phien_ocr_id, bang=record.bang, ma_ho_so=record.ma_ho_so,
                       ma_dong=RS.manual_row_code(record.ma_ho_so, [x.ma_dong for x in cung]), trang_thai=chep['_trang_thai'],
                       ghi_chu=chep['_ghi_chu'], gia_tri=RS.value_from_row(chep),
                       may={'_rel': RS.REL_ADD_MANUAL, **{k: chep[k] for k in ('_file_gcn', '_file_gt') if chep.get(k)}})
    session.add(moi)
    session.flush()
    session.refresh(moi)
    cung = RS.same_dossier(session, record)
    row, dong_moi = RS.to_row(record, cung), RS.to_row(moi, cung)
    nhat_ky.write(session, user, 'them', EVENT_OBJECT, moi.id, after=RS.snapshot(moi), locality_id=ocr_session.dia_ban_id)
    if changes:
        dong_bo.emit(session, 'sua', EVENT_OBJECT, record.id, ocr_session.dia_ban_id, _event_data(record, row))
    dong_bo.emit(session, 'them', EVENT_OBJECT, moi.id, ocr_session.dia_ban_id, _event_data(moi, dong_moi))
    tb = (f'Đã thêm dòng {moi.ma_dong} (chép đủ các ô của {record.ma_dong}' + (', ô đã sửa của dòng này cũng đã lưu' if changes else '')
          + ') — sửa rồi Lưu')
    da_hen, cau_so = _schedule_ledger_update(session, user, ocr_session, record.bang, payload.trang_thai)
    return dong_bo.reply(session, replay, 201, {'thong_bao': tb, 'dong': row, 'dong_moi': dong_moi, 'so_nen': cau_so, 'da_hen_so_nen': da_hen})


# ------------------------------------------------------------------------------------------------------------ xóa dòng
@router.delete('/ra-soat-dong/{id_}')
def xoa_dong(id_: int, phien_ban: int, user: CurrentUser = SIGN_IN, replay: ReplayRequest = REPLAY_LOCK, session: Session = SESSION):
    record, ocr_session = _require_row(session, id_)
    check_permission(session, user, ocr_session.dia_ban_id, 'sua')
    may_tho.block_when_forcing_rerun(session, ocr_session, record.bang)
    if (cu := dong_bo.replay(session, user, replay)) is not None:
        return cu
    ra_soat, _ = RS.error()
    cung = RS.same_dossier(session, record, key=True)                      # lý do không xóa tính trên các dòng đang giữ khóa của hồ sơ
    ly_do = ra_soat.delete_block_reason([RS.row_from_record(x) for x in cung], RS.row_from_record(record))
    if ly_do:
        raise ApiError(422, 'khong_duoc_xoa', ly_do)
    record = dong_bo.delete_record(session, M.ReviewRow, id_, phien_ban, lambda x: RS.to_row(x, RS.same_dossier(session, x)))
    nhat_ky.write(session, user, 'xoa', EVENT_OBJECT, id_, before=RS.snapshot(record), locality_id=ocr_session.dia_ban_id)
    dong_bo.emit(session, 'xoa', EVENT_OBJECT, id_, ocr_session.dia_ban_id, _event_data(record))
    return dong_bo.reply(session, replay, 200, {'ok': True, 'id': id_, 'thong_bao': f'Đã xóa dòng {record.ma_dong}'})


# ------------------------------------------------------------------------------------------------------------ ai đang làm hồ sơ nào
class DangLamVao(BaseModel):
    tab: str = Field(min_length=1, max_length=64)
    phien_ocr_id: int | None = None
    bang: str = Field('', max_length=200)
    ma_ho_so: str = Field('', max_length=200)
    ma_dong: str = Field('', max_length=200)


def _display_name(account):
    return (account.ho_ten or '').strip() or account.email.partition('@')[0]


@router.put('/dia-ban/{id_}/dang-lam')
def dang_lam(id_: int, payload: DangLamVao, user: CurrentUser = SIGN_IN, session: Session = SESSION):
    if session.get(M.Locality, id_) is None:
        raise ApiError(404, NOT_FOUND, 'Không có địa bàn này.')
    check_permission(session, user, id_, 'xem')
    muc = None
    if payload.phien_ocr_id is not None and payload.ma_ho_so:
        ocr_session = session.get(M.OcrSession, payload.phien_ocr_id)
        if ocr_session is None or ocr_session.dia_ban_id != id_:
            raise ApiError(404, NOT_FOUND, 'Không có phiên OCR này ở địa bàn.')
        muc = DL.Entry(_display_name(user.user), ocr_session.id, ocr_session.ma, payload.bang, payload.ma_ho_so, payload.ma_dong)
    DL.set_entry(session, id_, user.user.id, payload.tab, muc)
    return {'nguoi': [{'nguoi_dung_id': m.nguoi_dung_id, 'ten': m.ten, 'phien_ocr_id': m.phien_ocr_id, 'phien': m.phien, 'bang': m.bang,
                       'ma_ho_so': m.ma_ho_so, 'ma_dong': m.ma_dong} for m in DL.of_locality(session, id_, user.user.id)]}


@router.delete('/dia-ban/{id_}/dang-lam', status_code=204)
def roi_dang_lam(id_: int, tab: str = Query(min_length=1, max_length=64), user: CurrentUser = SIGN_IN, session: Session = SESSION):
    if session.get(M.Locality, id_) is None:
        raise ApiError(404, NOT_FOUND, 'Không có địa bàn này.')
    check_permission(session, user, id_, 'xem')
    DL.set_entry(session, id_, user.user.id, tab, None)
    return Response(status_code=204)
