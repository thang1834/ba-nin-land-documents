"""Đăng nhập / đăng xuất / tôi là ai (trung_tam/xac_thuc.py).

POST /api/v1/dang-nhap/google   {id_token, thiet_bi: {ten, loai}, thiet_bi_id?} → {phien, het_han_luc, thiet_bi_id, nguoi}
POST /api/v1/dang-xuat          kết thúc phiên đang dùng
GET  /api/v1/toi                người, thiết bị đang dùng, quyền theo địa bàn, các thiết bị còn hiệu lực của mình"""

from typing import Literal

from fastapi import APIRouter, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from trung_tam import mo_hinh as M
from trung_tam import nhat_ky, xac_thuc
from trung_tam.csdl import PHIEN
from trung_tam.xac_thuc import DANG_NHAP, NguoiHienTai

router = APIRouter()


class ThietBiVao(BaseModel):
    ten: str = Field(min_length=1, max_length=200)
    loai: Literal[M.LOAI_THIET_BI]


class DangNhapVao(BaseModel):
    id_token: str = Field(min_length=10, max_length=8000)
    thiet_bi: ThietBiVao
    thiet_bi_id: int | None = None


def ra_nguoi(nd):
    return {'id': nd.id, 'email': nd.email, 'ho_ten': nd.ho_ten, 'vai': nd.vai, 'khoa': nd.khoa, 'phien_ban': nd.phien_ban}


def ra_thiet_bi(tb):
    return {'id': tb.id, 'ten': tb.ten, 'loai': tb.loai, 'ban_app': tb.ban_app, 'tao_luc': tb.tao_luc.isoformat(),
            'dung_cuoi_luc': tb.dung_cuoi_luc.isoformat(), 'thu_hoi_luc': tb.thu_hoi_luc.isoformat() if tb.thu_hoi_luc else None}


@router.post('/api/v1/dang-nhap/google')
def dang_nhap_google(vao: DangNhapVao, request: Request, phien: Session = PHIEN):
    ban = xac_thuc.kiem_ban_app(request)
    cfg = request.app.state.cau_hinh
    claims = xac_thuc.kiem_google(vao.id_token, cfg.google_client_ids)
    chuoi, pdn, nd, tb = xac_thuc.dang_nhap(phien, cfg, claims, vao.thiet_bi.ten, vao.thiet_bi.loai, vao.thiet_bi_id, ban)
    return {'phien': chuoi, 'het_han_luc': pdn.het_han_luc.isoformat(), 'thiet_bi_id': tb.id, 'nguoi': ra_nguoi(nd)}


@router.post('/api/v1/dang-xuat')
def dang_xuat(ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN):
    phien.execute(update(M.PhienDangNhap).where(M.PhienDangNhap.id == ai.phien_id).values(ket_thuc_luc=func.now()))
    nhat_ky.ghi(phien, ai, 'dang_xuat', 'thiet_bi', ai.thiet_bi.id)
    return {'ok': True}


@router.get('/api/v1/toi')
def toi(ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN):
    quyen = phien.execute(select(M.DiaBan.ma, M.DiaBan.ten_xa, M.QuyenDiaBan.vai)
                          .join(M.QuyenDiaBan, M.QuyenDiaBan.dia_ban_id == M.DiaBan.id)
                          .where(M.QuyenDiaBan.nguoi_dung_id == ai.nguoi.id).order_by(M.DiaBan.ma)).all()
    cac_tb = phien.execute(select(M.ThietBi).where(M.ThietBi.nguoi_dung_id == ai.nguoi.id, M.ThietBi.thu_hoi_luc.is_(None))
                           .order_by(M.ThietBi.id)).scalars()
    return {'nguoi': ra_nguoi(ai.nguoi), 'thiet_bi': ra_thiet_bi(ai.thiet_bi),
            'quyen': [{'dia_ban': ma, 'ten_xa': ten, 'vai': vai} for ma, ten, vai in quyen],
            'cac_thiet_bi': [ra_thiet_bi(tb) for tb in cac_tb]}
