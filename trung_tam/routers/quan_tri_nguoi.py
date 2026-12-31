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
from trung_tam.csdl import SESSION
from trung_tam.dong_bo import update_record
from trung_tam.loi import ALREADY_EXISTS, INVALID_DATA, NOT_FOUND, INSUFFICIENT_PERMISSION, ApiError
from trung_tam.routers.dang_nhap import ra_nguoi, ra_thiet_bi
from trung_tam.xac_thuc import ADMIN, CurrentUser

router = APIRouter(prefix='/api/v1/quan-tri')
USER_COLUMNS = ('email', 'ho_ten', 'vai', 'khoa')


class CreateUserRequest(BaseModel):
    email: str = Field(min_length=3, max_length=320, pattern=r'^[^@\s]+@[^@\s]+$')
    ho_ten: str = Field(default='', max_length=200)
    vai: Literal[M.USER_ROLE] = 'nhan_vien'


class UpdateUserRequest(BaseModel):
    phien_ban: int
    ho_ten: str | None = Field(default=None, max_length=200)
    vai: Literal[M.USER_ROLE] | None = None
    khoa: bool | None = None


class SetPermissionRequest(BaseModel):
    vai: Literal[M.LOCALITY_ROLE]


def _require_user(session, id_):
    user = session.get(M.User, id_)
    if user is None:
        raise ApiError(404, NOT_FOUND, 'Không có người dùng này.')
    return user


def _require_locality(session, code):
    locality = session.execute(select(M.Locality).where(M.Locality.ma == code)).scalar()
    if locality is None:
        raise ApiError(404, NOT_FOUND, 'Không có địa bàn này.')
    return locality


@router.get('/nguoi-dung')
def danh_sach(actor: CurrentUser = ADMIN, session: Session = SESSION):
    permissions = {}
    for user_id, code, role in session.execute(select(M.LocalityPermission.nguoi_dung_id, M.Locality.ma, M.LocalityPermission.vai)
                                        .join(M.Locality, M.Locality.id == M.LocalityPermission.dia_ban_id).order_by(M.Locality.ma)):
        permissions.setdefault(user_id, []).append({'dia_ban': code, 'vai': role})
    return [{**ra_nguoi(user), 'quyen': permissions.get(user.id, [])}
            for user in session.execute(select(M.User).order_by(M.User.email)).scalars()]


@router.post('/nguoi-dung', status_code=201)
def them(payload: CreateUserRequest, actor: CurrentUser = ADMIN, session: Session = SESSION):
    user = M.User(email=payload.email.strip().lower(), ho_ten=payload.ho_ten.strip(), vai=payload.vai)
    savepoint = session.begin_nested()
    session.add(user)
    try:
        savepoint.commit()
    except IntegrityError:
        savepoint.rollback()
        raise ApiError(409, ALREADY_EXISTS, 'Gmail này đã có trong danh sách người dùng.') from None
    session.refresh(user)
    nhat_ky.write(session, actor, 'them', 'nguoi_dung', user.id, after=nhat_ky.snapshot(user, USER_COLUMNS))
    return ra_nguoi(user)


@router.patch('/nguoi-dung/{id_}')
def sua(id_: int, payload: UpdateUserRequest, actor: CurrentUser = ADMIN, session: Session = SESSION):
    changes = {k: v for k, v in payload.model_dump(exclude={'phien_ban'}).items() if v is not None}
    if id_ == actor.user.id and (changes.get('khoa') or changes.get('vai', 'admin') != 'admin'):
        raise ApiError(422, INVALID_DATA, 'Không tự khóa hay tự bỏ quyền quản trị của chính mình — nhờ quản trị khác làm.')
    before = nhat_ky.snapshot(_require_user(session, id_), USER_COLUMNS)
    user = update_record(session, M.User, id_, payload.phien_ban, changes, ra_nguoi)
    nhat_ky.write(session, actor, 'sua', 'nguoi_dung', id_, before=before, after=nhat_ky.snapshot(user, USER_COLUMNS))
    return ra_nguoi(user)


@router.put('/nguoi-dung/{id_}/quyen/{dia_ban:path}')
def cap_quyen(id_: int, dia_ban: str, payload: SetPermissionRequest, actor: CurrentUser = ADMIN, session: Session = SESSION):
    user, locality = _require_user(session, id_), _require_locality(session, dia_ban)
    permission = session.execute(select(M.LocalityPermission).where(M.LocalityPermission.nguoi_dung_id == user.id, M.LocalityPermission.dia_ban_id == locality.id)
                      .with_for_update()).scalar()
    before = {'vai': permission.vai} if permission else None
    if permission is None:
        session.add(M.LocalityPermission(nguoi_dung_id=user.id, dia_ban_id=locality.id, vai=payload.vai))
    else:
        permission.vai = payload.vai
    nhat_ky.write(session, actor, 'cap_quyen', 'quyen_dia_ban', f'{user.id}:{locality.ma}', before=before, after={'vai': payload.vai}, locality_id=locality.id)
    return {'nguoi_dung_id': user.id, 'dia_ban': locality.ma, 'vai': payload.vai}


@router.delete('/nguoi-dung/{id_}/quyen/{dia_ban:path}')
def bo_quyen(id_: int, dia_ban: str, actor: CurrentUser = ADMIN, session: Session = SESSION):
    user, locality = _require_user(session, id_), _require_locality(session, dia_ban)
    permission = session.execute(select(M.LocalityPermission).where(M.LocalityPermission.nguoi_dung_id == user.id, M.LocalityPermission.dia_ban_id == locality.id)).scalar()
    if permission is None:
        raise ApiError(404, NOT_FOUND, 'Người này không có quyền ở địa bàn này.')
    nhat_ky.write(session, actor, 'bo_quyen', 'quyen_dia_ban', f'{user.id}:{locality.ma}', before={'vai': permission.vai}, locality_id=locality.id)
    session.delete(permission)
    return {'ok': True}


@router.get('/thiet-bi')
def thiet_bi(nguoi_dung_id: int | None = None, actor: CurrentUser = ADMIN, session: Session = SESSION):
    query = select(M.Device).order_by(M.Device.id)
    if nguoi_dung_id is not None:
        query = query.where(M.Device.nguoi_dung_id == nguoi_dung_id)
    return [{**ra_thiet_bi(device), 'nguoi_dung_id': device.nguoi_dung_id} for device in session.execute(query).scalars()]


INSTALLER_REVOKE_MESSAGE = 'Mã cài máy thợ chỉ thu hồi được máy thợ vừa cấp bằng chính mã đó — thiết bị khác thu hồi ở trang Quản trị.'


@router.post('/thiet-bi/{id_}/thu-hoi')
def thu_hoi(id_: int, actor: CurrentUser = ADMIN, session: Session = SESSION):
    device = session.get(M.Device, id_, with_for_update=True)
    if device is None:
        raise ApiError(404, NOT_FOUND, 'Không có thiết bị này.')
    # Installer session (BM-5): only the worker device this very session just issued (the key cannot be stored, so the
    # installer revokes it). An installer-session device is always new (xac_thuc.dang_nhap never reuses thiet_bi_id), so
    # that device's cap_khoa_tho log row belongs to this session.
    if actor.worker_install_only and not (device.loai == 'tho' and session.execute(select(M.AuditLog.id).where(
            M.AuditLog.hanh_dong == 'cap_khoa_tho', M.AuditLog.doi_tuong == 'thiet_bi', M.AuditLog.doi_tuong_id == str(device.id),
            M.AuditLog.thiet_bi_id == actor.device.id).limit(1)).scalar() is not None):
        raise ApiError(403, INSUFFICIENT_PERMISSION, INSTALLER_REVOKE_MESSAGE)
    if device.thu_hoi_luc is None:
        device.thu_hoi_luc = func.now()
        nhat_ky.write(session, actor, 'thu_hoi', 'thiet_bi', device.id, after={'ten': device.ten, 'nguoi_dung_id': device.nguoi_dung_id})
    session.flush()
    session.refresh(device)
    return {**ra_thiet_bi(device), 'nguoi_dung_id': device.nguoi_dung_id}
