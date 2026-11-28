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
COT_NGUOI = ('email', 'ho_ten', 'vai', 'khoa')


class NguoiVao(BaseModel):
    email: str = Field(min_length=3, max_length=320, pattern=r'^[^@\s]+@[^@\s]+$')
    ho_ten: str = Field(default='', max_length=200)
    vai: Literal[M.VAI_NGUOI] = 'nhan_vien'


class NguoiSua(BaseModel):
    phien_ban: int
    ho_ten: str | None = Field(default=None, max_length=200)
    vai: Literal[M.VAI_NGUOI] | None = None
    khoa: bool | None = None


class QuyenVao(BaseModel):
    vai: Literal[M.VAI_DIA_BAN]


def _nguoi(phien, id_):
    nd = phien.get(M.NguoiDung, id_)
    if nd is None:
        raise LoiApi(404, KHONG_CO, 'Không có người dùng này.')
    return nd


def _dia_ban(phien, ma):
    db = phien.execute(select(M.DiaBan).where(M.DiaBan.ma == ma)).scalar()
    if db is None:
        raise LoiApi(404, KHONG_CO, 'Không có địa bàn này.')
    return db


@router.get('/nguoi-dung')
def danh_sach(ai: NguoiHienTai = ADMIN, phien: Session = PHIEN):
    quyen = {}
    for nd_id, ma, vai in phien.execute(select(M.QuyenDiaBan.nguoi_dung_id, M.DiaBan.ma, M.QuyenDiaBan.vai)
                                        .join(M.DiaBan, M.DiaBan.id == M.QuyenDiaBan.dia_ban_id).order_by(M.DiaBan.ma)):
        quyen.setdefault(nd_id, []).append({'dia_ban': ma, 'vai': vai})
    return [{**ra_nguoi(nd), 'quyen': quyen.get(nd.id, [])}
            for nd in phien.execute(select(M.NguoiDung).order_by(M.NguoiDung.email)).scalars()]


@router.post('/nguoi-dung', status_code=201)
def them(vao: NguoiVao, ai: NguoiHienTai = ADMIN, phien: Session = PHIEN):
    nd = M.NguoiDung(email=vao.email.strip().lower(), ho_ten=vao.ho_ten.strip(), vai=vao.vai)
    lop = phien.begin_nested()
    phien.add(nd)
    try:
        lop.commit()
    except IntegrityError:
        lop.rollback()
        raise LoiApi(409, DA_CO, 'Gmail này đã có trong danh sách người dùng.') from None
    phien.refresh(nd)
    nhat_ky.ghi(phien, ai, 'them', 'nguoi_dung', nd.id, sau=nhat_ky.anh(nd, COT_NGUOI))
    return ra_nguoi(nd)


@router.patch('/nguoi-dung/{id_}')
def sua(id_: int, vao: NguoiSua, ai: NguoiHienTai = ADMIN, phien: Session = PHIEN):
    thay = {k: v for k, v in vao.model_dump(exclude={'phien_ban'}).items() if v is not None}
    if id_ == ai.nguoi.id and (thay.get('khoa') or thay.get('vai', 'admin') != 'admin'):
        raise LoiApi(422, DU_LIEU_SAI, 'Không tự khóa hay tự bỏ quyền quản trị của chính mình — nhờ quản trị khác làm.')
    truoc = nhat_ky.anh(_nguoi(phien, id_), COT_NGUOI)
    nd = cap_nhat(phien, M.NguoiDung, id_, vao.phien_ban, thay, ra_nguoi)
    nhat_ky.ghi(phien, ai, 'sua', 'nguoi_dung', id_, truoc=truoc, sau=nhat_ky.anh(nd, COT_NGUOI))
    return ra_nguoi(nd)


@router.put('/nguoi-dung/{id_}/quyen/{dia_ban:path}')
def cap_quyen(id_: int, dia_ban: str, vao: QuyenVao, ai: NguoiHienTai = ADMIN, phien: Session = PHIEN):
    nd, db = _nguoi(phien, id_), _dia_ban(phien, dia_ban)
    q = phien.execute(select(M.QuyenDiaBan).where(M.QuyenDiaBan.nguoi_dung_id == nd.id, M.QuyenDiaBan.dia_ban_id == db.id)
                      .with_for_update()).scalar()
    truoc = {'vai': q.vai} if q else None
    if q is None:
        phien.add(M.QuyenDiaBan(nguoi_dung_id=nd.id, dia_ban_id=db.id, vai=vao.vai))
    else:
        q.vai = vao.vai
    nhat_ky.ghi(phien, ai, 'cap_quyen', 'quyen_dia_ban', f'{nd.id}:{db.ma}', truoc=truoc, sau={'vai': vao.vai}, dia_ban_id=db.id)
    return {'nguoi_dung_id': nd.id, 'dia_ban': db.ma, 'vai': vao.vai}


@router.delete('/nguoi-dung/{id_}/quyen/{dia_ban:path}')
def bo_quyen(id_: int, dia_ban: str, ai: NguoiHienTai = ADMIN, phien: Session = PHIEN):
    nd, db = _nguoi(phien, id_), _dia_ban(phien, dia_ban)
    q = phien.execute(select(M.QuyenDiaBan).where(M.QuyenDiaBan.nguoi_dung_id == nd.id, M.QuyenDiaBan.dia_ban_id == db.id)).scalar()
    if q is None:
        raise LoiApi(404, KHONG_CO, 'Người này không có quyền ở địa bàn này.')
    nhat_ky.ghi(phien, ai, 'bo_quyen', 'quyen_dia_ban', f'{nd.id}:{db.ma}', truoc={'vai': q.vai}, dia_ban_id=db.id)
    phien.delete(q)
    return {'ok': True}


@router.get('/thiet-bi')
def thiet_bi(nguoi_dung_id: int | None = None, ai: NguoiHienTai = ADMIN, phien: Session = PHIEN):
    cau = select(M.ThietBi).order_by(M.ThietBi.id)
    if nguoi_dung_id is not None:
        cau = cau.where(M.ThietBi.nguoi_dung_id == nguoi_dung_id)
    return [{**ra_thiet_bi(tb), 'nguoi_dung_id': tb.nguoi_dung_id} for tb in phien.execute(cau).scalars()]


CAU_THU_HOI_CAI = 'Mã cài máy thợ chỉ thu hồi được máy thợ vừa cấp bằng chính mã đó — thiết bị khác thu hồi ở trang Quản trị.'


@router.post('/thiet-bi/{id_}/thu-hoi')
def thu_hoi(id_: int, ai: NguoiHienTai = ADMIN, phien: Session = PHIEN):
    tb = phien.get(M.ThietBi, id_, with_for_update=True)
    if tb is None:
        raise LoiApi(404, KHONG_CO, 'Không có thiết bị này.')
    # phiên bộ cài (BM-5): chỉ máy thợ chính phiên này vừa cấp (khóa không lưu được → bộ cài thu hồi). Thiết bị của phiên bộ cài luôn
    # mới (xac_thuc.dang_nhap không dùng lại thiet_bi_id) nên dòng nhật ký cap_khoa_tho của thiết bị đó là của chính phiên này.
    if ai.chi_cai_may_tho and not (tb.loai == 'tho' and phien.execute(select(M.NhatKy.id).where(
            M.NhatKy.hanh_dong == 'cap_khoa_tho', M.NhatKy.doi_tuong == 'thiet_bi', M.NhatKy.doi_tuong_id == str(tb.id),
            M.NhatKy.thiet_bi_id == ai.thiet_bi.id).limit(1)).scalar() is not None):
        raise LoiApi(403, KHONG_DU_QUYEN, CAU_THU_HOI_CAI)
    if tb.thu_hoi_luc is None:
        tb.thu_hoi_luc = func.now()
        nhat_ky.ghi(phien, ai, 'thu_hoi', 'thiet_bi', tb.id, sau={'ten': tb.ten, 'nguoi_dung_id': tb.nguoi_dung_id})
    phien.flush()
    phien.refresh(tb)
    return {**ra_thiet_bi(tb), 'nguoi_dung_id': tb.nguoi_dung_id}
