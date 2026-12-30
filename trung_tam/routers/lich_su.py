"""Nút Lịch sử (23/11/2026): xem lịch sử từng ô và khôi phục. Lịch sử do trigger của CSDL ghi (bảng lich_su — trung_tam/lich_su.py); đọc và
đổi ra chữ ở trung_tam/lich_su_doc.py.

GET  /api/v1/phien-ocr/{id}/lich-su?bang=&ma_ho_so=&ma_dong=&truoc_id=   quyền xem — {luot: [{luot, luc (giờ VN), email, ten, nguon, thiet_bi,
                                          cac_dong: [{lich_su_id, viec: them | sua | xoa, ma_dong, ma_ho_so, ban_ghi_id, nhom, phien_ocr_id,
                                          o: [{cot, ten, cu, moi}]}]}], truoc_id, duoc_sua}: lượt mới nhất trước, gồm cả dòng đã xóa;
                                          truoc_id trả về khác null: gửi lại để đọc tiếp (lượt bị cắt thì trang sau nối cùng mã lượt)
GET  /api/v1/phien-ocr/{id}/o-da-sua?bang=      quyền xem — {mã dòng: {cột: {luc, ai, nguon, cu}}}: lần sửa cuối không phải máy đọc của ô
GET  /api/v1/phien-ocr/{id}/dong-da-xoa?bang=   quyền xem — {dong: [{lich_su_id, luc, email, ten, nguon, ma_dong, ma_ho_so, ho_ten, o}],
                                          duoc_sua}: dòng đã xóa mà mã dòng đó nay không có trong bảng
GET  /api/v1/dia-ban/{id}/lich-su?loai=theo_doi|quy_chu|don&ma=&tab=&don_id=&truoc_id=   quyền xem — cùng dạng lượt: một thửa của sổ theo dõi
                                          (tab: sheet của sổ) / thẻ quy chủ, một đơn (cùng địa bàn xem được đơn của nhau). Của
                                          đơn: ô con của form, không trả khóa tệp, chữ ký
POST /api/v1/ra-soat-dong/{id}/khoi-phuc        quyền sửa — {phien_ban, lich_su_id, o: [cột] | null, dong_y}: đặt ô về giá trị TRƯỚC lần sửa
                                          đó (o null: mọi ô của lần đó). Ô nay khác giá trị của lần đó (đã sửa tiếp) → 409 o_da_sua_tiep
                                          kèm `o`; gửi lại dong_y = true thì ghi. Trả như PATCH /ra-soat-dong/{id}
POST /api/v1/phien-ocr/{id}/khoi-phuc-luot      quyền sửa — {luot}: trả mọi ô của lượt đó (chỉ bảng rà soát của phiên này) về trước lượt; ô
                                          đã sửa tiếp bỏ qua và đếm, dòng lượt đó xóa thì thêm lại, dòng lượt đó thêm thì giữ nguyên và
                                          đếm (thêm rồi xóa trong cùng lượt: không thêm lại). Nhiều lần ghi một ô: so trước / sau cả lượt.
                                          Quá 500 dòng → 422 luot_qua_lon
POST /api/v1/phien-ocr/{id}/khoi-phuc-dong      quyền sửa — {lich_su_id}: thêm lại dòng đã xóa (đúng mã dòng, trạng thái, ô, phần máy) → 201;
                                          mã dòng đã có → 409 da_co

Khôi phục đi đúng đường lưu thường của Rà soát OCR (routers/ra_soat._save_row_changes: khóa lạc quan, nhật ký, sự kiện, ghi sổ nền, 423 khi Ép
chạy lại; C của dòng đơn tính lại từ V / W); chính lần khôi phục cũng vào lịch sử, nguồn 'khoi_phuc'. Các tuyến ghi nhận Idempotency-Key."""

from typing import Literal

from fastapi import APIRouter, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from trung_tam import dong_bo, lich_su, may_tho, nhat_ky
from trung_tam import lich_su_doc as LSD
from trung_tam import mo_hinh as M
from trung_tam import ra_soat as RS
from trung_tam import so_nen as SN
from trung_tam.csdl import SESSION
from trung_tam.dong_bo import REPLAY_LOCK, ReplayRequest
from trung_tam.loi import ALREADY_EXISTS, INVALID_DATA, NOT_FOUND, ApiError
from trung_tam.routers import ra_soat as R
from trung_tam.routers.don_dkdd import _require_form, loc_nguoi
from trung_tam.xac_thuc import SIGN_IN, CurrentUser, check_permission

router = APIRouter(prefix='/api/v1')
MAX_RESTORE_ROWS = 500                       # số dòng của một lượt khôi phục được một lần


class KhoiPhucO(BaseModel):
    phien_ban: int
    lich_su_id: int
    o: list[str] | None = Field(None, max_length=100)
    dong_y: bool = False


class KhoiPhucLuot(BaseModel):
    luot: str = Field(min_length=1, max_length=60)


class KhoiPhucDong(BaseModel):
    lich_su_id: int


def _can_edit(session, user, locality_id):
    try:
        check_permission(session, user, locality_id, 'sua')
    except ApiError:
        return False
    return True


def _require_ocr_session(session, user, id_, permission):
    ocr_session = R._require_ocr_session(session, id_)
    check_permission(session, user, ocr_session.dia_ban_id, permission)
    return ocr_session


# ------------------------------------------------------------------------------------------------------------ xem
@router.get('/phien-ocr/{id_}/lich-su')
def lich_su_phien(id_: int, bang: str = '', ma_ho_so: str = '', ma_dong: str = '', truoc_id: int | None = None, user: CurrentUser = SIGN_IN,
                  session: Session = SESSION):
    ocr_session = _require_ocr_session(session, user, id_, 'xem')
    return {**LSD.passes(session, LSD.review_condition(ocr_session, bang, ma_ho_so, ma_dong), truoc_id), 'duoc_sua': _can_edit(session, user, ocr_session.dia_ban_id)}


@router.get('/phien-ocr/{id_}/o-da-sua')
def o_da_sua(id_: int, bang: str = Query(min_length=1), user: CurrentUser = SIGN_IN, session: Session = SESSION):
    return LSD.edited_cell(session, _require_ocr_session(session, user, id_, 'xem'), bang)


@router.get('/phien-ocr/{id_}/dong-da-xoa')
def dong_da_xoa(id_: int, bang: str = Query(min_length=1), user: CurrentUser = SIGN_IN, session: Session = SESSION):
    ocr_session = _require_ocr_session(session, user, id_, 'xem')
    return {'dong': LSD.deleted_row(session, ocr_session, bang), 'duoc_sua': _can_edit(session, user, ocr_session.dia_ban_id)}


@router.get('/dia-ban/{id_}/lich-su')
def lich_su_dia_ban(id_: int, loai: Literal['theo_doi', 'quy_chu', 'don'], ma: str = Query(min_length=1, max_length=300), tab: str = '',
                    don_id: int | None = None, truoc_id: int | None = None, user: CurrentUser = SIGN_IN, session: Session = SESSION):
    if session.get(M.Locality, id_) is None:
        raise ApiError(404, NOT_FOUND, 'Không có địa bàn này.')
    check_permission(session, user, id_, 'xem')
    L = M.History
    dk = [L.bang == LSD.TABLE_OF[loai], L.dia_ban_id == id_]
    if loai != 'don':
        dk.append(L.ma == ma)
        if tab:
            dk.append(or_(L.nhom == tab, L.nhom.is_(None)))
    elif don_id is not None:
        dk.append(L.ban_ghi_id == _require_form(session, user, don_id, 'xem').id)
    else:                                                           # đơn của mọi người ở địa bàn (routers/don_dkdd.py, 24/11/2026)
        cua = loc_nguoi(select(M.RegistrationForm.id).where(M.RegistrationForm.dia_ban_id == id_, M.RegistrationForm.ma == ma), user)
        dk.append(L.ban_ghi_id.in_(cua))
    return {**LSD.passes(session, dk, truoc_id), 'duoc_sua': _can_edit(session, user, id_)}


# ------------------------------------------------------------------------------------------------------------ khôi phục
def _raw_changes(session, record, ocr_session, raw_values):
    """Giá trị thô (dạng lich_su) của các ô sẽ đặt → thay đổi cho R._save_row_changes; dòng đơn: C theo V / W như lưu thường."""
    ra_soat, _ = RS.error()
    goc = RS.row_from_record(record)
    vals = {c: RS.decode(v) for c, v in raw_values.items() if c not in LSD.NAME_REVIEW}
    if ra_soat.is_form_row(goc):
        vals.pop('C', None)
        vals['C'] = ra_soat.form_row_code(vals, goc, session.get(M.Locality, ocr_session.dia_ban_id).ma_xa or '')
    return ra_soat.row_changes(goc, vals, raw_values.get('trang_thai') or record.trang_thai, raw_values.get('ghi_chu', record.ghi_chu) or '')


def _restorable_columns(record, history):
    """Cột của lần sửa đặt lại được trên dòng: C của dòng đơn luôn tự tính nên bỏ."""
    ra_soat, _ = RS.error()
    don = ra_soat.is_form_row(RS.row_from_record(record))
    return [c for c in LSD.cell_of_pass(history) if not (don and c == 'C')]


def _absent_columns(values, edits):
    """Cột của `dat` ({cột: giá trị đặt lại}) mà trước lần sửa bảng không có (RS.may_tu_dong) — khôi phục thì trả về đúng như vậy."""
    vang = {c for ls in edits for c in (ls.truoc or {}).get(RS.NO_COLUMN, ())}
    return [c for c, v in values.items() if v is None and c in vang]


@router.post('/ra-soat-dong/{id_}/khoi-phuc')
def khoi_phuc_o(id_: int, payload: KhoiPhucO, user: CurrentUser = SIGN_IN, replay: ReplayRequest = REPLAY_LOCK, session: Session = SESSION):
    bg, ocr_session = R._require_row(session, id_)
    check_permission(session, user, ocr_session.dia_ban_id, 'sua')
    may_tho.block_when_forcing_rerun(session, ocr_session, bg.bang)
    if (cu := dong_bo.replay(session, user, replay)) is not None:
        return cu
    ls = session.get(M.History, payload.lich_su_id)
    if (ls is None or ls.bang != R.EVENT_OBJECT or ls.viec != 'sua' or ls.phien_ocr_id != ocr_session.id
            or not (ls.ban_ghi_id == bg.id or (ls.ma == bg.ma_dong and ls.nhom == bg.bang))):
        raise ApiError(404, NOT_FOUND, 'Không có lần sửa này của dòng — đọc lại lịch sử.')
    duoc = _restorable_columns(bg, ls)
    if not duoc or any(c not in duoc for c in payload.o or ()):
        raise ApiError(422, INVALID_DATA, 'Lần sửa đó không có ô nào khôi phục được.' if not duoc else 'Có ô không thuộc lần sửa đó.', truong='o')
    cot = duoc if payload.o is None else [c for c in duoc if c in payload.o]
    truoc, sau, hien = ls.truoc or {}, ls.sau or {}, LSD.raw_value(bg)
    ten = LSD.review_column()
    lech = [{'cot': c, 'ten': ten[c], 'hien_tai': LSD.show_cell(c, hien.get(c)), 'sau': LSD.show_cell(c, sau.get(c))}
            for c in cot if not LSD.equal(hien.get(c), sau.get(c)) and not LSD.equal(hien.get(c), truoc.get(c))]
    if lech and not payload.dong_y and payload.phien_ban == bg.phien_ban:
        raise ApiError(409, 'o_da_sua_tiep', f'{len(lech)} ô đã được sửa tiếp sau lần đó ({", ".join(x["ten"] for x in lech)}) — khôi phục sẽ bỏ '
                     'giá trị đang có.', o=lech)
    lich_su.set(session, source='khoi_phuc')
    dat = {c: truoc.get(c) for c in cot}
    thay_doi = _raw_changes(session, bg, ocr_session, dat)
    if not thay_doi:
        return dong_bo.reply(session, replay, 200, {'khong_doi': True, 'thong_bao': 'Các ô đó đang đúng giá trị cũ — không có gì để khôi phục.',
                                                 'dong': RS.to_row(bg, RS.same_dossier(session, bg)), 'so_nen': SN.message_of(session, ocr_session, bg.bang),
                                                 'da_hen_so_nen': False})
    bg = R._save_row_changes(session, user, bg, ocr_session, payload.phien_ban, thay_doi, _absent_columns(dat, [ls]))
    dong = RS.to_row(bg, RS.same_dossier(session, bg))
    dong_bo.emit(session, 'sua', R.EVENT_OBJECT, bg.id, ocr_session.dia_ban_id, R._event_data(bg, dong))
    da_hen, cau_so = R._schedule_ledger_update(session, user, ocr_session, bg.bang, bg.trang_thai)
    return dong_bo.reply(session, replay, 200, {'khong_doi': False, 'thong_bao': f'Đã khôi phục {len(cot)} ô của {bg.ma_dong}', 'dong': dong,
                                             'so_nen': cau_so, 'da_hen_so_nen': da_hen})


def _restore_deleted_row(session, user, ocr_session, history):
    """Thêm lại dòng đã xóa → bản ghi; None khi mã dòng đã có trong bảng."""
    D = M.ReviewRow
    id_ = session.execute(pg_insert(D).values(phien_ocr_id=ocr_session.id, bang=history.nhom, ma_dong=history.ma, ma_ho_so=history.ma_ho_so, **LSD.row_part(history))
                        .on_conflict_do_nothing(index_elements=['phien_ocr_id', 'bang', 'ma_dong']).returning(D.id)).scalar()
    if id_ is None:
        return None
    bg = session.get(D, id_)
    nhat_ky.write(session, user, 'them', R.EVENT_OBJECT, bg.id, after=RS.snapshot(bg), locality_id=ocr_session.dia_ban_id)
    return bg


def _publish_restore(session, user, ocr_session, changed):
    """Báo sự kiện cho các dòng vừa đổi [(loại, bản ghi)] và hẹn ghi sổ nền các bảng đó."""
    for bang in sorted({bg.bang for _, bg in changed}):
        cung = {}
        for d in RS.read_table(session, ocr_session.id, bang):
            cung.setdefault(d.ma_ho_so, []).append(d)
        cua = [(loai, bg) for loai, bg in changed if bg.bang == bang]
        for loai, bg in cua:
            dong_bo.emit(session, loai, R.EVENT_OBJECT, bg.id, ocr_session.dia_ban_id, R._event_data(bg, RS.to_row(bg, cung[bg.ma_ho_so])))
        _, review = RS.error()
        for tt in {bg.trang_thai for _, bg in cua} - {review.STATUS_PENDING}:
            R._schedule_ledger_update(session, user, ocr_session, bang, tt)


@router.post('/phien-ocr/{id_}/khoi-phuc-dong')
def khoi_phuc_dong(id_: int, payload: KhoiPhucDong, user: CurrentUser = SIGN_IN, replay: ReplayRequest = REPLAY_LOCK, session: Session = SESSION):
    ocr_session = _require_ocr_session(session, user, id_, 'sua')
    ls = session.get(M.History, payload.lich_su_id)
    if ls is None or ls.bang != R.EVENT_OBJECT or ls.viec != 'xoa' or ls.phien_ocr_id != ocr_session.id:
        raise ApiError(404, NOT_FOUND, 'Không có dòng đã xóa này ở phiên — đọc lại lịch sử.')
    may_tho.block_when_forcing_rerun(session, ocr_session, ls.nhom)
    if (cu := dong_bo.replay(session, user, replay)) is not None:
        return cu
    lich_su.set(session, source='khoi_phuc')
    bg = _restore_deleted_row(session, user, ocr_session, ls)
    if bg is None:
        raise ApiError(409, ALREADY_EXISTS, f'Dòng {ls.ma} đang có trong bảng — không thêm lại.')
    _publish_restore(session, user, ocr_session, [('them', bg)])
    return dong_bo.reply(session, replay, 201, {'thong_bao': f'Đã thêm lại dòng {bg.ma_dong}', 'dong': RS.to_row(bg, RS.same_dossier(session, bg))})


@router.post('/phien-ocr/{id_}/khoi-phuc-luot')
def khoi_phuc_luot(id_: int, payload: KhoiPhucLuot, user: CurrentUser = SIGN_IN, replay: ReplayRequest = REPLAY_LOCK, session: Session = SESSION):
    ocr_session = _require_ocr_session(session, user, id_, 'sua')
    L, D = M.History, M.ReviewRow
    cua_luot = (L.luot == payload.luot, L.bang == R.EVENT_OBJECT, L.phien_ocr_id == ocr_session.id)
    n = session.execute(select(func.count()).select_from(L).where(*cua_luot)).scalar_one()
    if not n:
        raise ApiError(404, NOT_FOUND, 'Không có lượt này ở phiên — đọc lại lịch sử.')
    if n > MAX_RESTORE_ROWS:
        raise ApiError(422, 'luot_qua_lon', f'Lượt này đổi {n} dòng (tối đa {MAX_RESTORE_ROWS} dòng một lần) — khôi phục từng dòng.')
    if (cu := dong_bo.replay(session, user, replay)) is not None:
        return cu
    ds = session.execute(select(L).where(*cua_luot).order_by(L.id)).scalars().all()
    ban_ghi = session.execute(select(D).where(D.phien_ocr_id == ocr_session.id, or_(D.id.in_({x.ban_ghi_id for x in ds} - {None}),
                                                                          D.ma_dong.in_({x.ma for x in ds})))
                            .order_by(D.id).with_for_update().execution_options(populate_existing=True)).scalars().all()
    theo_id, theo_ma = {d.id: d for d in ban_ghi}, {(d.bang, d.ma_dong): d for d in ban_ghi}
    for bang in {d.bang for d in ban_ghi} | {x.nhom for x in ds if x.viec == 'xoa'}:
        may_tho.block_when_forcing_rerun(session, ocr_session, bang)
    lich_su.set(session, source='khoi_phuc')
    theo_dong = {}                                  # các lần ghi của lượt trên từng dòng, theo thứ tự ghi
    for ls in ds:
        theo_dong.setdefault(ls.ban_ghi_id or (ls.nhom, ls.ma), []).append(ls)
    tho, vang, so_o, bo_qua_o, bo_qua_dong, dong_giu, them_lai = {}, {}, 0, 0, 0, 0, []      # tho: {id: ô sẽ đặt}
    for lan in theo_dong.values():
        cuoi = lan[-1]
        bg = theo_id.get(cuoi.ban_ghi_id) or theo_ma.get((cuoi.nhom, cuoi.ma))
        if lan[0].viec == 'them':                   # trước lượt chưa có dòng này: giữ nguyên (lượt thêm rồi xóa luôn: không thêm lại)
            dong_giu += bg is not None and cuoi.viec != 'xoa'
            continue
        if cuoi.viec == 'xoa':
            bg = None if (cuoi.nhom, cuoi.ma) in theo_ma else _restore_deleted_row(session, user, ocr_session, cuoi)
            if bg is not None:
                theo_ma[cuoi.nhom, cuoi.ma] = bg
                them_lai.append(bg)
        if bg is None:
            bo_qua_dong += 1
            continue
        hien, o = LSD.raw_value(bg), {}           # o: {cột: (trước lượt, sau lượt)}
        for ls in lan:
            for c in _restorable_columns(bg, ls) if ls.viec == 'sua' else ():
                o[c] = (o[c][0] if c in o else (ls.truoc or {}).get(c), (ls.sau or {}).get(c))
        dat = {c: cu for c, (cu, sau) in o.items() if LSD.equal(hien.get(c), sau) and not LSD.equal(cu, sau)}
        bo_qua_o += sum(not LSD.equal(hien.get(c), cu) and not LSD.equal(hien.get(c), sau) for c, (cu, sau) in o.items())
        so_o += len(dat)
        tho[bg.id], vang[bg.id] = dat, _absent_columns(dat, lan)
    them_ids = {bg.id for bg in them_lai}
    doi = []
    for bg in sorted({*ban_ghi, *them_lai}, key=lambda d: d.id):
        thay_doi = _raw_changes(session, bg, ocr_session, tho[bg.id]) if tho.get(bg.id) else {}
        if thay_doi:
            bg = R._save_row_changes(session, user, bg, ocr_session, bg.phien_ban, thay_doi, vang[bg.id])
        if thay_doi or bg.id in them_ids:
            doi.append(('them' if bg.id in them_ids else 'sua', bg))
    _publish_restore(session, user, ocr_session, doi)
    so_dong = sum(loai == 'sua' for loai, _ in doi)
    phan = ([f'khôi phục {so_o} ô của {so_dong} dòng'] if so_dong else []) + ([f'thêm lại {len(them_lai)} dòng'] if them_lai else [])
    con = ([f'{bo_qua_o} ô đã được sửa tiếp, giữ nguyên'] if bo_qua_o else []) + (
        [f'{bo_qua_dong} dòng bỏ qua (dòng không còn, hoặc mã dòng đã có)'] if bo_qua_dong else []) + (
        [f'{dong_giu} dòng lượt đó thêm vẫn để lại'] if dong_giu else [])
    tb = ('Đã ' + ', '.join(phan) if phan else 'Không có ô nào để khôi phục') + ('; ' + '; '.join(con) if con else '') + '.'
    return dong_bo.reply(session, replay, 200, {'thong_bao': tb, 'so_o': so_o, 'so_dong': so_dong, 'them_lai': len(them_lai), 'bo_qua_o': bo_qua_o,
                                             'bo_qua_dong': bo_qua_dong, 'dong_giu': dong_giu})
