"""Đăng nhập / đăng xuất / tôi là ai (trung_tam/xac_thuc.py).

POST /api/v1/dang-nhap/google   {id_token, thiet_bi: {ten, loai}, thiet_bi_id?, cookie?} → {phien, het_han_luc, thiet_bi_id, nguoi}.
                                cookie: true (bản web trong trình duyệt, BM-8 bước hai 01/12/2026): chỉ thiết bị `web`, chỉ từ chính trang
                                của máy chủ (xac_thuc.kiem_dang_nhap_cookie) — chuỗi về bằng cookie HttpOnly, thân trả lời KHÔNG có `phien`
POST /api/v1/dang-xuat          kết thúc phiên đang dùng (đi bằng cookie: bao_mat.LopBaoMat xóa cookie, kể cả khi phiên đã hết)
POST /api/v1/phien-web/cookie   phiên web cũ gửi bằng header (chuỗi trong localStorage / sessionStorage trước 01/12/2026) → đổi chuỗi mới
                                trả bằng cookie, chuỗi cũ còn 10 phút rồi hết (xac_thuc.doi_sang_cookie) → {ok, nguoi}
GET  /api/v1/toi                người, thiết bị đang dùng, quyền theo địa bàn, các thiết bị còn hiệu lực của mình
POST /api/v1/ma-ghep            đã đăng nhập — {dia_ban_id?, goc?, trang?, muc_dich?} → {ma, het_han_luc, giay, lien_ket?, qr?}: mã ghép MỘT lần,
                                hạn 10 phút (mã QR trên trang Tiếp nhận / Nhập đơn) để điện thoại vào bằng tài khoản của chính người tạo
                                mã; `goc` = địa chỉ máy chủ app đang dùng → `lien_ket` + `qr` (PNG data URI, segno). lien_ket:
                                <goc>/?ghep=<mã> (không `trang`: camera thường mở trang đầu, app Bá Nin Quét quét trong app); trang
                                'chup' (Nhập đơn, 18/11/2026) → <goc>/lam-viec/chup?ghep=<mã>: camera thường mở trang Điện thoại của
                                bản web (ui/web/src/components/chup/) ở mục CCCD + ký; trang 'ho_so' (Tiếp nhận, 19/11/2026 — iPhone
                                chưa có app) → <goc>/lam-viec/chup?muc=ho_so&ghep=<mã>: cùng trang, mở ở mục Hồ sơ (chụp GCN / GT).
                                App Bá Nin Quét chỉ lấy scheme://host[:port] + ghep= nên vẫn ghép được bằng mọi liên kết.
                                muc_dich (28/11/2026, BM-5): 'dien_thoai' (mặc định) hay 'cai_may_tho' — mã cho bộ cài máy thợ banin-cai,
                                chỉ quản trị viên tạo được (trang Quản trị → Thiết bị), người khác 403
POST /api/v1/dang-nhap/ma-ghep  {ma, thiet_bi: {ten, loai}, thiet_bi_id?, cookie?} → như dang-nhap/google (+ dia_ban_id của mã); cookie
                                của phiên điện thoại là cookie phiên trình duyệt (không Max-Age); mã sai / đã dùng
                                / hết hạn → 401 token_sai. Điện thoại không cần đăng nhập Google; thu hồi như mọi thiết bị. Từ 28/11/2026
                                (BM-5) quyền của phiên theo mục đích của mã (không theo loại thiết bị máy khách khai): mã điện thoại →
                                phiên điện thoại, chỉ gọi được xac_thuc.TUYEN_CUA_DIEN_THOAI, hạn 72 giờ tính từ lần dùng cuối; mã cài máy
                                thợ → phiên tạm của bộ cài, chỉ gọi được xac_thuc.TUYEN_CUA_CAI_MAY_THO, hạn 1 giờ"""

import secrets
from contextlib import contextmanager
from datetime import timedelta
from typing import Literal

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from trung_tam import mo_hinh as M
from trung_tam import bao_mat, nhat_ky, xac_thuc
from trung_tam.csdl import PHIEN
from trung_tam.loi import CHUA_DUOC_CAP, KHONG_CO, TOKEN_SAI, LoiApi
from trung_tam.xac_thuc import DANG_NHAP, NguoiHienTai

HAN_MA_GHEP = timedelta(minutes=10)
TRANG_CHUP = '/lam-viec/chup'                    # trang Điện thoại của bản web: hồ sơ Tiếp nhận, CCCD + ký, ký bù, tripod
LIEN_KET_TRANG = {None: '/?', 'chup': f'{TRANG_CHUP}?', 'ho_so': f'{TRANG_CHUP}?muc=ho_so&'}

router = APIRouter()


# đăng nhập không khai được `tho`: khóa máy thợ chỉ cấp ở POST /quan-tri/may-tho (quản trị viên) — 28/11/2026, trước đó ai đăng nhập
# Google / mã ghép khai `tho` cũng có thiết bị máy thợ của mình
LOAI_DANG_NHAP = tuple(x for x in M.LOAI_THIET_BI if x != 'tho')


class ThietBiVao(BaseModel):
    ten: str = Field(min_length=1, max_length=200)
    loai: Literal[LOAI_DANG_NHAP]


class DangNhapVao(BaseModel):
    id_token: str = Field(min_length=10, max_length=8000)
    thiet_bi: ThietBiVao
    thiet_bi_id: int | None = None
    cookie: bool = False                    # bản web: giữ phiên bằng cookie HttpOnly (cửa Rust: có trường này thì nhường Python)


def ra_nguoi(nd):
    return {'id': nd.id, 'email': nd.email, 'ho_ten': nd.ho_ten, 'vai': nd.vai, 'khoa': nd.khoa, 'phien_ban': nd.phien_ban}


def ra_thiet_bi(tb):
    return {'id': tb.id, 'ten': tb.ten, 'loai': tb.loai, 'ban_app': tb.ban_app, 'tao_luc': tb.tao_luc.isoformat(),
            'dung_cuoi_luc': tb.dung_cuoi_luc.isoformat(), 'thu_hoi_luc': tb.thu_hoi_luc.isoformat() if tb.thu_hoi_luc else None}


@contextmanager
def _ghi_hong(request, phien, cach, thiet_bi):
    """Lượt đăng nhập bị từ chối (token / mã ghép sai, Gmail chưa được cấp, người bị khóa) → một dòng nhat_ky 'dang_nhap_hong' kèm IP, ở
    phiên CSDL riêng vì giao dịch của yêu cầu bị bỏ. `email` của dict trả ra: nơi gọi điền SAU khi token / mã đã kiểm — token chưa xác
    minh thì không ghi email nào. Lượt bị 429 (bao_mat.py) không tới đây."""
    tt = {'email': None}
    try:
        yield tt
    except LoiApi as e:
        if e.ma in (TOKEN_SAI, CHUA_DUOC_CAP):
            phien.rollback()                        # nhả kết nối + khóa của yêu cầu trước khi mở phiên thứ hai
            with request.app.state.nha_may_phien.begin() as p:
                p.add(M.NhatKy(hanh_dong='dang_nhap_hong', doi_tuong='dang_nhap', email=tt['email'], nguon='tay',
                               sau={'cach': cach, 'ly_do': e.ma, 'cau': e.loi, 'ip': bao_mat.ip_that(request.scope), 'loai': thiet_bi.loai}))
        raise


def _tra_dang_nhap(response, vao, chuoi, pdn, nd, tb, **them):
    """Thân trả lời của hai tuyến đăng nhập; `cookie`: chuỗi vào Set-Cookie, thân không mang chuỗi."""
    kq = {'phien': chuoi, 'het_han_luc': pdn.het_han_luc.isoformat(), 'thiet_bi_id': tb.id, 'nguoi': ra_nguoi(nd), **them}
    if vao.cookie:
        xac_thuc.dat_cookie(response, kq.pop('phien'), pdn.chi_dien_thoai)
    return kq


@router.post('/api/v1/dang-nhap/google')
def dang_nhap_google(vao: DangNhapVao, request: Request, response: Response, phien: Session = PHIEN):
    if vao.cookie:
        xac_thuc.kiem_dang_nhap_cookie(request, vao.thiet_bi.loai)
    ban = xac_thuc.kiem_ban_app(request)
    cfg = request.app.state.cau_hinh
    with _ghi_hong(request, phien, 'google', vao.thiet_bi) as hong:
        claims = xac_thuc.kiem_google(vao.id_token, cfg.google_client_ids)
        hong['email'] = claims['email'].strip().lower()[:320]
        chuoi, pdn, nd, tb = xac_thuc.dang_nhap(phien, cfg, claims, vao.thiet_bi.ten, vao.thiet_bi.loai, vao.thiet_bi_id, ban)
    return _tra_dang_nhap(response, vao, chuoi, pdn, nd, tb)


@router.post('/api/v1/dang-xuat')
def dang_xuat(ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN):
    phien.execute(update(M.PhienDangNhap).where(M.PhienDangNhap.id == ai.phien_id).values(ket_thuc_luc=func.now()))
    nhat_ky.ghi(phien, ai, 'dang_xuat', 'thiet_bi', ai.thiet_bi.id)
    return {'ok': True}


@router.post('/api/v1/phien-web/cookie')
def phien_web_cookie(request: Request, response: Response, ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN):
    xac_thuc.doi_sang_cookie(request, response, phien, ai)
    return {'ok': True, 'nguoi': ra_nguoi(ai.nguoi)}


@router.get('/api/v1/toi')
def toi(ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN):
    quyen = phien.execute(select(M.DiaBan.ma, M.DiaBan.ten_xa, M.QuyenDiaBan.vai)
                          .join(M.QuyenDiaBan, M.QuyenDiaBan.dia_ban_id == M.DiaBan.id)
                          .where(M.QuyenDiaBan.nguoi_dung_id == ai.nguoi.id, M.DiaBan.cat_luc.is_(None)).order_by(M.DiaBan.ma)).all()
    cac_tb = phien.execute(select(M.ThietBi).where(M.ThietBi.nguoi_dung_id == ai.nguoi.id, M.ThietBi.thu_hoi_luc.is_(None))
                           .order_by(M.ThietBi.id)).scalars()
    return {'nguoi': ra_nguoi(ai.nguoi), 'thiet_bi': ra_thiet_bi(ai.thiet_bi),
            'quyen': [{'dia_ban': ma, 'ten_xa': ten, 'vai': vai} for ma, ten, vai in quyen],
            'cac_thiet_bi': [ra_thiet_bi(tb) for tb in cac_tb]}


class MaGhepVao(BaseModel):
    dia_ban_id: int | None = None
    goc: str | None = Field(default=None, max_length=200, pattern=r'^https?://[A-Za-z0-9.\-]+(:\d{1,5})?$')
    trang: Literal['chup', 'ho_so'] | None = None
    muc_dich: Literal[xac_thuc.MUC_DICH_MA_GHEP] = 'dien_thoai'


class DangNhapMaVao(BaseModel):
    ma: str = Field(min_length=20, max_length=100)
    thiet_bi: ThietBiVao
    thiet_bi_id: int | None = None
    cookie: bool = False


@router.post('/api/v1/ma-ghep', status_code=201)
def tao_ma_ghep(vao: MaGhepVao, ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN):
    if vao.dia_ban_id is not None:
        if phien.get(M.DiaBan, vao.dia_ban_id) is None:
            raise LoiApi(404, KHONG_CO, 'Không có địa bàn này.')
        xac_thuc.kiem_quyen(phien, ai, vao.dia_ban_id, 'xem')
    cai = vao.muc_dich == 'cai_may_tho'
    if cai:
        xac_thuc.chi_admin(ai)
    chuoi = secrets.token_urlsafe(24)
    mg = M.MaGhep(bam=xac_thuc.bam(chuoi), nguoi_dung_id=ai.nguoi.id, tao_boi_thiet_bi_id=ai.thiet_bi.id, dia_ban_id=vao.dia_ban_id,
                  het_han_luc=func.now() + HAN_MA_GHEP, muc_dich=vao.muc_dich)
    phien.add(mg)
    phien.flush()
    phien.refresh(mg)
    nhat_ky.ghi(phien, ai, 'tao_ma_ghep', 'ma_ghep', mg.id, dia_ban_id=vao.dia_ban_id, sau={'muc_dich': mg.muc_dich} if cai else None)
    kq = {'ma': chuoi, 'het_han_luc': mg.het_han_luc.isoformat(), 'giay': int(HAN_MA_GHEP.total_seconds())}
    if vao.goc:
        import base64
        from trung_tam import tiep_nhan
        tiep_nhan.loi()
        from may_chu import mang
        kq['lien_ket'] = f'{vao.goc}{LIEN_KET_TRANG[vao.trang]}ghep={chuoi}'
        kq['qr'] = 'data:image/png;base64,' + base64.b64encode(mang.qr_png(kq['lien_ket'])).decode()
    return kq


@router.post('/api/v1/dang-nhap/ma-ghep')
def dang_nhap_ma_ghep(vao: DangNhapMaVao, request: Request, response: Response, phien: Session = PHIEN):
    if vao.cookie:
        xac_thuc.kiem_dang_nhap_cookie(request, vao.thiet_bi.loai)
    ban = xac_thuc.kiem_ban_app(request)
    with _ghi_hong(request, phien, 'ma_ghep', vao.thiet_bi) as hong:
        mg = phien.execute(select(M.MaGhep).where(M.MaGhep.bam == xac_thuc.bam(vao.ma), M.MaGhep.dung_luc.is_(None),
                                                  M.MaGhep.het_han_luc > func.now()).with_for_update()).scalar()
        if mg is None:
            raise LoiApi(401, TOKEN_SAI, 'Mã ghép sai, đã dùng hoặc đã hết hạn — tạo mã mới trên app máy tính rồi quét lại.')
        nd = phien.get(M.NguoiDung, mg.nguoi_dung_id)
        hong['email'] = nd.email
        chuoi, pdn, nd, tb = xac_thuc.dang_nhap(phien, request.app.state.cau_hinh, {'email': nd.email}, vao.thiet_bi.ten,
                                                vao.thiet_bi.loai, vao.thiet_bi_id, ban, ma_ghep=mg.muc_dich)
    mg.dung_luc, mg.thiet_bi_id = func.now(), tb.id
    return _tra_dang_nhap(response, vao, chuoi, pdn, nd, tb, dia_ban_id=mg.dia_ban_id)
