"""Đăng nhập / đăng xuất / tôi là ai (trung_tam/xac_thuc.py).

POST /api/v1/dang-nhap/google   {id_token, thiet_bi: {ten, loai}, thiet_bi_id?} → {phien, het_han_luc, thiet_bi_id, nguoi}
POST /api/v1/dang-xuat          kết thúc phiên đang dùng
GET  /api/v1/toi                người, thiết bị đang dùng, quyền theo địa bàn, các thiết bị còn hiệu lực của mình
POST /api/v1/ma-ghep            đã đăng nhập — {dia_ban_id?, goc?} → {ma, het_han_luc, giay, lien_ket?, qr?}: mã ghép MỘT lần, hạn 10 phút
                                (mã QR trên trang Tiếp nhận / Nhập đơn của app) để điện thoại vào bằng tài khoản của chính người tạo mã;
                                `goc` = địa chỉ máy chủ app đang dùng → `lien_ket` <goc>/?ghep=<mã> + `qr` (PNG data URI, segno)
POST /api/v1/dang-nhap/ma-ghep  {ma, thiet_bi: {ten, loai}, thiet_bi_id?} → như dang-nhap/google (+ dia_ban_id của mã); mã sai / đã dùng
                                / hết hạn → 401 token_sai. Điện thoại không cần đăng nhập Google; thu hồi như mọi thiết bị
Hai tuyến đăng nhập: mỗi địa chỉ IP tối đa SO_LAN_DANG_NHAP lần / CUA_SO_GIAY giây (đếm trong bộ nhớ — máy chủ chạy một tiến trình;
sau Caddy địa chỉ là của máy khách nhờ header chuyển tiếp uvicorn tin từ 127.0.0.1) → 429 qua_nhieu. Chặn dò mã ghép / dội token khi
máy chủ mở ra Internet cho bản web (docs/ban-web.md mục 3)."""

import secrets
import time
from datetime import timedelta
from typing import Literal

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from trung_tam import mo_hinh as M
from trung_tam import nhat_ky, xac_thuc
from trung_tam.csdl import PHIEN
from trung_tam.loi import KHONG_CO, QUA_NHIEU, TOKEN_SAI, LoiApi
from trung_tam.xac_thuc import DANG_NHAP, NguoiHienTai

HAN_MA_GHEP = timedelta(minutes=10)
SO_LAN_DANG_NHAP = 10
CUA_SO_GIAY = 60

router = APIRouter()


def gioi_han_dang_nhap(request: Request):
    """Dependency của hai tuyến đăng nhập: quá SO_LAN_DANG_NHAP lần trong CUA_SO_GIAY giây từ một địa chỉ → 429."""
    st = request.app.state
    if not hasattr(st, 'lan_dang_nhap'):
        st.lan_dang_nhap = {}
    bay_gio = time.monotonic()
    if len(st.lan_dang_nhap) > 5000:                     # dọn địa chỉ đã im lâu, sổ không lớn mãi
        st.lan_dang_nhap = {k: v for k, v in st.lan_dang_nhap.items() if v and bay_gio - v[-1] < CUA_SO_GIAY}
    ip = request.client.host if request.client else '?'
    ds = [t for t in st.lan_dang_nhap.get(ip, ()) if bay_gio - t < CUA_SO_GIAY]
    if len(ds) >= SO_LAN_DANG_NHAP:
        st.lan_dang_nhap[ip] = ds
        raise LoiApi(429, QUA_NHIEU, 'Đăng nhập quá nhiều lần trong một phút — chờ một lúc rồi thử lại.')
    st.lan_dang_nhap[ip] = [*ds, bay_gio]


GIOI_HAN = Depends(gioi_han_dang_nhap)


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
def dang_nhap_google(vao: DangNhapVao, request: Request, phien: Session = PHIEN, _gh: None = GIOI_HAN):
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


class MaGhepVao(BaseModel):
    dia_ban_id: int | None = None
    goc: str | None = Field(default=None, max_length=200, pattern=r'^https?://[A-Za-z0-9.\-]+(:\d{1,5})?$')


class DangNhapMaVao(BaseModel):
    ma: str = Field(min_length=20, max_length=100)
    thiet_bi: ThietBiVao
    thiet_bi_id: int | None = None


@router.post('/api/v1/ma-ghep', status_code=201)
def tao_ma_ghep(vao: MaGhepVao, ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN):
    if vao.dia_ban_id is not None:
        if phien.get(M.DiaBan, vao.dia_ban_id) is None:
            raise LoiApi(404, KHONG_CO, 'Không có địa bàn này.')
        xac_thuc.kiem_quyen(phien, ai, vao.dia_ban_id, 'xem')
    chuoi = secrets.token_urlsafe(24)
    mg = M.MaGhep(bam=xac_thuc.bam(chuoi), nguoi_dung_id=ai.nguoi.id, tao_boi_thiet_bi_id=ai.thiet_bi.id, dia_ban_id=vao.dia_ban_id,
                  het_han_luc=func.now() + HAN_MA_GHEP)
    phien.add(mg)
    phien.flush()
    phien.refresh(mg)
    nhat_ky.ghi(phien, ai, 'tao_ma_ghep', 'ma_ghep', mg.id, dia_ban_id=vao.dia_ban_id)
    kq = {'ma': chuoi, 'het_han_luc': mg.het_han_luc.isoformat(), 'giay': int(HAN_MA_GHEP.total_seconds())}
    if vao.goc:
        import base64
        from trung_tam import tiep_nhan
        tiep_nhan.loi()
        from may_chu import mang
        kq['lien_ket'] = f'{vao.goc}/?ghep={chuoi}'
        kq['qr'] = 'data:image/png;base64,' + base64.b64encode(mang.qr_png(kq['lien_ket'])).decode()
    return kq


@router.post('/api/v1/dang-nhap/ma-ghep')
def dang_nhap_ma_ghep(vao: DangNhapMaVao, request: Request, phien: Session = PHIEN, _gh: None = GIOI_HAN):
    ban = xac_thuc.kiem_ban_app(request)
    mg = phien.execute(select(M.MaGhep).where(M.MaGhep.bam == xac_thuc.bam(vao.ma), M.MaGhep.dung_luc.is_(None),
                                              M.MaGhep.het_han_luc > func.now()).with_for_update()).scalar()
    if mg is None:
        raise LoiApi(401, TOKEN_SAI, 'Mã ghép sai, đã dùng hoặc đã hết hạn — tạo mã mới trên app máy tính rồi quét lại.')
    nd = phien.get(M.NguoiDung, mg.nguoi_dung_id)
    chuoi, pdn, nd, tb = xac_thuc.dang_nhap(phien, request.app.state.cau_hinh, {'email': nd.email}, vao.thiet_bi.ten,
                                            vao.thiet_bi.loai, vao.thiet_bi_id, ban)
    mg.dung_luc, mg.thiet_bi_id = func.now(), tb.id
    return {'phien': chuoi, 'het_han_luc': pdn.het_han_luc.isoformat(), 'thiet_bi_id': tb.id, 'nguoi': ra_nguoi(nd),
            'dia_ban_id': mg.dia_ban_id}
