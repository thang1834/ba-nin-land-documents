"""Quản trị người dùng, quyền địa bàn, thiết bị — chỉ admin. Mọi lần ghi có một dòng nhật ký (trước / sau) cùng giao dịch.

GET    /api/v1/quan-tri/nguoi-dung                          danh sách người + quyền
POST   /api/v1/quan-tri/nguoi-dung                          {email, ho_ten?, vai?} → 201; email đã có → 409 da_co
PATCH  /api/v1/quan-tri/nguoi-dung/{id}                     {phien_ban, ho_ten?, vai?, khoa?} — lệch phien_ban → 409 du_lieu_doi
PUT    /api/v1/quan-tri/nguoi-dung/{id}/quyen/{dia_ban}     {vai: sua|xem} — cấp / đổi quyền một địa bàn (`dia_ban` = mã, có '/')
DELETE /api/v1/quan-tri/nguoi-dung/{id}/quyen/{dia_ban}     bỏ quyền
GET    /api/v1/quan-tri/thiet-bi?nguoi_dung_id=             thiết bị (cả đã thu hồi)
POST   /api/v1/quan-tri/thiet-bi/{id}/thu-hoi               thu hồi: mọi phiên của thiết bị hết hiệu lực ngay

Admin không tự khóa / tự bỏ vai admin của chính mình (tránh không còn ai vào được trang quản trị)."""

from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from trung_tam import mo_hinh as M
from trung_tam import nhat_ky
from trung_tam.csdl import PHIEN
from trung_tam.dong_bo import cap_nhat
from trung_tam.loi import DA_CO, DU_LIEU_SAI, KHONG_CO, KHONG_DU_QUYEN, LoiApi
from trung_tam.routers.dang_nhap import ra_nguoi, ra_thiet_bi
from trung_tam.xac_thuc import ADMIN, NguoiHienTai

router = APIRouter(prefix='/api/v1/quan-tri')
USER_COLUMNS = ('email', 'ho_ten', 'vai', 'khoa')


class CreateUserRequest(BaseModel):
    email: str = Field(min_length=3, max_length=320, pattern=r'^[^@\s]+@[^@\s]+$')
    ho_ten: str = Field(default='', max_length=200)
    vai: Literal[M.VAI_NGUOI] = 'nhan_vien'


class UpdateUserRequest(BaseModel):
    phien_ban: int
    ho_ten: str | None = Field(default=None, max_length=200)
    vai: Literal[M.VAI_NGUOI] | None = None
    khoa: bool | None = None


class SetPermissionRequest(BaseModel):
    vai: Literal[M.VAI_DIA_BAN]


def _require_user(session, id_):
    user = session.get(M.NguoiDung, id_)
    if user is None:
        raise LoiApi(404, KHONG_CO, 'Không có người dùng này.')
    return user


def _require_locality(session, code):
    locality = session.execute(select(M.DiaBan).where(M.DiaBan.ma == code)).scalar()
    if locality is None:
        raise LoiApi(404, KHONG_CO, 'Không có địa bàn này.')
    return locality


@router.get('/nguoi-dung')
def danh_sach(actor: NguoiHienTai = ADMIN, session: Session = PHIEN):
    permissions = {}
    for user_id, code, role in session.execute(select(M.QuyenDiaBan.nguoi_dung_id, M.DiaBan.ma, M.QuyenDiaBan.vai)
                                        .join(M.DiaBan, M.DiaBan.id == M.QuyenDiaBan.dia_ban_id).order_by(M.DiaBan.ma)):
        permissions.setdefault(user_id, []).append({'dia_ban': code, 'vai': role})
    return [{**ra_nguoi(user), 'quyen': permissions.get(user.id, [])}
            for user in session.execute(select(M.NguoiDung).order_by(M.NguoiDung.email)).scalars()]


@router.post('/nguoi-dung', status_code=201)
def them(payload: CreateUserRequest, actor: NguoiHienTai = ADMIN, session: Session = PHIEN):
    user = M.NguoiDung(email=payload.email.strip().lower(), ho_ten=payload.ho_ten.strip(), vai=payload.vai)
    savepoint = session.begin_nested()
    session.add(user)
    try:
        savepoint.commit()
    except IntegrityError:
        savepoint.rollback()
        raise LoiApi(409, DA_CO, 'Gmail này đã có trong danh sách người dùng.') from None
    session.refresh(user)
    nhat_ky.ghi(session, actor, 'them', 'nguoi_dung', user.id, sau=nhat_ky.anh(user, USER_COLUMNS))
    return ra_nguoi(user)


@router.patch('/nguoi-dung/{id_}')
def sua(id_: int, payload: UpdateUserRequest, actor: NguoiHienTai = ADMIN, session: Session = PHIEN):
    changes = {k: v for k, v in payload.model_dump(exclude={'phien_ban'}).items() if v is not None}
    if id_ == actor.nguoi.id and (changes.get('khoa') or changes.get('vai', 'admin') != 'admin'):
        raise LoiApi(422, DU_LIEU_SAI, 'Không tự khóa hay tự bỏ quyền quản trị của chính mình — nhờ quản trị khác làm.')
    before = nhat_ky.anh(_require_user(session, id_), USER_COLUMNS)
    user = cap_nhat(session, M.NguoiDung, id_, payload.phien_ban, changes, ra_nguoi)
    nhat_ky.ghi(session, actor, 'sua', 'nguoi_dung', id_, truoc=before, sau=nhat_ky.anh(user, USER_COLUMNS))
    return ra_nguoi(user)


@router.put('/nguoi-dung/{id_}/quyen/{dia_ban:path}')
def cap_quyen(id_: int, dia_ban: str, payload: SetPermissionRequest, actor: NguoiHienTai = ADMIN, session: Session = PHIEN):
    user, locality = _require_user(session, id_), _require_locality(session, dia_ban)
    permission = session.execute(select(M.QuyenDiaBan).where(M.QuyenDiaBan.nguoi_dung_id == user.id, M.QuyenDiaBan.dia_ban_id == locality.id)
                      .with_for_update()).scalar()
    before = {'vai': permission.vai} if permission else None
    if permission is None:
        session.add(M.QuyenDiaBan(nguoi_dung_id=user.id, dia_ban_id=locality.id, vai=payload.vai))
    else:
        permission.vai = payload.vai
    nhat_ky.ghi(session, actor, 'cap_quyen', 'quyen_dia_ban', f'{user.id}:{locality.ma}', truoc=before, sau={'vai': payload.vai}, dia_ban_id=locality.id)
    return {'nguoi_dung_id': user.id, 'dia_ban': locality.ma, 'vai': payload.vai}


@router.delete('/nguoi-dung/{id_}/quyen/{dia_ban:path}')
def bo_quyen(id_: int, dia_ban: str, actor: NguoiHienTai = ADMIN, session: Session = PHIEN):
    user, locality = _require_user(session, id_), _require_locality(session, dia_ban)
    permission = session.execute(select(M.QuyenDiaBan).where(M.QuyenDiaBan.nguoi_dung_id == user.id, M.QuyenDiaBan.dia_ban_id == locality.id)).scalar()
    if permission is None:
        raise LoiApi(404, KHONG_CO, 'Người này không có quyền ở địa bàn này.')
    nhat_ky.ghi(session, actor, 'bo_quyen', 'quyen_dia_ban', f'{user.id}:{locality.ma}', truoc={'vai': permission.vai}, dia_ban_id=locality.id)
    session.delete(permission)
    return {'ok': True}


@router.get('/thiet-bi')
def thiet_bi(nguoi_dung_id: int | None = None, actor: NguoiHienTai = ADMIN, session: Session = PHIEN):
    query = select(M.ThietBi).order_by(M.ThietBi.id)
    if nguoi_dung_id is not None:
        query = query.where(M.ThietBi.nguoi_dung_id == nguoi_dung_id)
    return [{**ra_thiet_bi(device), 'nguoi_dung_id': device.nguoi_dung_id} for device in session.execute(query).scalars()]


INSTALLER_REVOKE_MESSAGE = 'Mã cài máy thợ chỉ thu hồi được máy thợ vừa cấp bằng chính mã đó — thiết bị khác thu hồi ở trang Quản trị.'


@router.post('/thiet-bi/{id_}/thu-hoi')
def thu_hoi(id_: int, actor: NguoiHienTai = ADMIN, session: Session = PHIEN):
    device = session.get(M.ThietBi, id_, with_for_update=True)
    if device is None:
        raise LoiApi(404, KHONG_CO, 'Không có thiết bị này.')
    # Installer session (BM-5): only the worker device this very session just issued (the key cannot be stored, so the
    # installer revokes it). An installer-session device is always new (xac_thuc.dang_nhap never reuses thiet_bi_id), so
    # that device's cap_khoa_tho log row belongs to this session.
    if actor.chi_cai_may_tho and not (device.loai == 'tho' and session.execute(select(M.NhatKy.id).where(
            M.NhatKy.hanh_dong == 'cap_khoa_tho', M.NhatKy.doi_tuong == 'thiet_bi', M.NhatKy.doi_tuong_id == str(device.id),
            M.NhatKy.thiet_bi_id == actor.thiet_bi.id).limit(1)).scalar() is not None):
        raise LoiApi(403, KHONG_DU_QUYEN, INSTALLER_REVOKE_MESSAGE)
    if device.thu_hoi_luc is None:
        device.thu_hoi_luc = func.now()
        nhat_ky.ghi(session, actor, 'thu_hoi', 'thiet_bi', device.id, sau={'ten': device.ten, 'nguoi_dung_id': device.nguoi_dung_id})
    session.flush()
    session.refresh(device)
    return {**ra_thiet_bi(device), 'nguoi_dung_id': device.nguoi_dung_id}
