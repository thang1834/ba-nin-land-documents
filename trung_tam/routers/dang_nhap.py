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
from trung_tam.csdl import SESSION
from trung_tam.loi import NOT_GRANTED, NOT_FOUND, INVALID_TOKEN, ApiError
from trung_tam.xac_thuc import SIGN_IN, CurrentUser

PAIRING_CODE_TTL = timedelta(minutes=10)
CAPTURE_PAGE = '/lam-viec/chup'                    # trang Điện thoại của bản web: hồ sơ Tiếp nhận, CCCD + ký, ký bù, tripod
PAGE_LINKS = {None: '/?', 'chup': f'{CAPTURE_PAGE}?', 'ho_so': f'{CAPTURE_PAGE}?muc=ho_so&'}

router = APIRouter()


# đăng nhập không khai được `tho`: khóa máy thợ chỉ cấp ở POST /quan-tri/may-tho (quản trị viên) — 28/11/2026, trước đó ai đăng nhập
# Google / mã ghép khai `tho` cũng có thiết bị máy thợ của mình
LOGIN_DEVICE_KINDS = tuple(x for x in M.DEVICE_KIND if x != 'tho')


class ThietBiVao(BaseModel):
    ten: str = Field(min_length=1, max_length=200)
    loai: Literal[LOGIN_DEVICE_KINDS]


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
def _log_failed_login(request, session, method, device):
    """Lượt đăng nhập bị từ chối (token / mã ghép sai, Gmail chưa được cấp, người bị khóa) → một dòng nhat_ky 'dang_nhap_hong' kèm IP, ở
    phiên CSDL riêng vì giao dịch của yêu cầu bị bỏ. `email` của dict trả ra: nơi gọi điền SAU khi token / mã đã kiểm — token chưa xác
    minh thì không ghi email nào. Lượt bị 429 (bao_mat.py) không tới đây."""
    tt = {'email': None}
    try:
        yield tt
    except ApiError as e:
        if e.code in (INVALID_TOKEN, NOT_GRANTED):
            session.rollback()                        # nhả kết nối + khóa của yêu cầu trước khi mở phiên thứ hai
            with request.app.state.session_factory.begin() as p:
                p.add(M.AuditLog(hanh_dong='dang_nhap_hong', doi_tuong='dang_nhap', email=tt['email'], nguon='tay',
                               sau={'cach': method, 'ly_do': e.code, 'cau': e.message, 'ip': bao_mat.real_ip(request.scope), 'loai': device.loai}))
        raise


def _login_response(response, payload, token, login_session, account, device, **extra):
    """Thân trả lời của hai tuyến đăng nhập; `cookie`: chuỗi vào Set-Cookie, thân không mang chuỗi."""
    result = {'phien': token, 'het_han_luc': login_session.het_han_luc.isoformat(), 'thiet_bi_id': device.id, 'nguoi': ra_nguoi(account), **extra}
    if payload.cookie:
        xac_thuc.set_cookie(response, result.pop('phien'), login_session.chi_dien_thoai)
    return result


@router.post('/api/v1/dang-nhap/google')
def dang_nhap_google(payload: DangNhapVao, request: Request, response: Response, session: Session = SESSION):
    if payload.cookie:
        xac_thuc.check_cookie_sign_in(request, payload.thiet_bi.loai)
    ban = xac_thuc.check_app_version(request)
    cfg = request.app.state.config
    with _log_failed_login(request, session, 'google', payload.thiet_bi) as hong:
        claims = xac_thuc.check_google(payload.id_token, cfg.google_client_ids)
        hong['email'] = claims['email'].strip().lower()[:320]
        chuoi, pdn, nd, tb = xac_thuc.sign_in(session, cfg, claims, payload.thiet_bi.ten, payload.thiet_bi.loai, payload.thiet_bi_id, ban)
    return _login_response(response, payload, chuoi, pdn, nd, tb)


@router.post('/api/v1/dang-xuat')
def dang_xuat(user: CurrentUser = SIGN_IN, session: Session = SESSION):
    session.execute(update(M.LoginSession).where(M.LoginSession.id == user.session_id).values(ket_thuc_luc=func.now()))
    nhat_ky.write(session, user, 'dang_xuat', 'thiet_bi', user.device.id)
    return {'ok': True}


@router.post('/api/v1/phien-web/cookie')
def phien_web_cookie(request: Request, response: Response, user: CurrentUser = SIGN_IN, session: Session = SESSION):
    xac_thuc.change_to_cookie(request, response, session, user)
    return {'ok': True, 'nguoi': ra_nguoi(user.user)}


@router.get('/api/v1/toi')
def toi(user: CurrentUser = SIGN_IN, session: Session = SESSION):
    quyen = session.execute(select(M.Locality.ma, M.Locality.ten_xa, M.LocalityPermission.vai)
                          .join(M.LocalityPermission, M.LocalityPermission.dia_ban_id == M.Locality.id)
                          .where(M.LocalityPermission.nguoi_dung_id == user.user.id, M.Locality.cat_luc.is_(None)).order_by(M.Locality.ma)).all()
    cac_tb = session.execute(select(M.Device).where(M.Device.nguoi_dung_id == user.user.id, M.Device.thu_hoi_luc.is_(None))
                           .order_by(M.Device.id)).scalars()
    return {'nguoi': ra_nguoi(user.user), 'thiet_bi': ra_thiet_bi(user.device),
            'quyen': [{'dia_ban': ma, 'ten_xa': ten, 'vai': vai} for ma, ten, vai in quyen],
            'cac_thiet_bi': [ra_thiet_bi(tb) for tb in cac_tb]}


class MaGhepVao(BaseModel):
    dia_ban_id: int | None = None
    goc: str | None = Field(default=None, max_length=200, pattern=r'^https?://[A-Za-z0-9.\-]+(:\d{1,5})?$')
    trang: Literal['chup', 'ho_so'] | None = None
    muc_dich: Literal[xac_thuc.PAIRING_CODE_PURPOSE] = 'dien_thoai'


class DangNhapMaVao(BaseModel):
    ma: str = Field(min_length=20, max_length=100)
    thiet_bi: ThietBiVao
    thiet_bi_id: int | None = None
    cookie: bool = False


@router.post('/api/v1/ma-ghep', status_code=201)
def tao_ma_ghep(payload: MaGhepVao, user: CurrentUser = SIGN_IN, session: Session = SESSION):
    if payload.dia_ban_id is not None:
        if session.get(M.Locality, payload.dia_ban_id) is None:
            raise ApiError(404, NOT_FOUND, 'Không có địa bàn này.')
        xac_thuc.check_permission(session, user, payload.dia_ban_id, 'xem')
    cai = payload.muc_dich == 'cai_may_tho'
    if cai:
        xac_thuc.admin_only(user)
    chuoi = secrets.token_urlsafe(24)
    mg = M.PairingCode(bam=xac_thuc.hash_token(chuoi), nguoi_dung_id=user.user.id, tao_boi_thiet_bi_id=user.device.id, dia_ban_id=payload.dia_ban_id,
                  het_han_luc=func.now() + PAIRING_CODE_TTL, muc_dich=payload.muc_dich)
    session.add(mg)
    session.flush()
    session.refresh(mg)
    nhat_ky.write(session, user, 'tao_ma_ghep', 'ma_ghep', mg.id, locality_id=payload.dia_ban_id, after={'muc_dich': mg.muc_dich} if cai else None)
    kq = {'ma': chuoi, 'het_han_luc': mg.het_han_luc.isoformat(), 'giay': int(PAIRING_CODE_TTL.total_seconds())}
    if payload.goc:
        import base64
        from trung_tam import tiep_nhan
        tiep_nhan.error()
        from may_chu import mang
        kq['lien_ket'] = f'{payload.goc}{PAGE_LINKS[payload.trang]}ghep={chuoi}'
        kq['qr'] = 'data:image/png;base64,' + base64.b64encode(mang.qr_png(kq['lien_ket'])).decode()
    return kq


@router.post('/api/v1/dang-nhap/ma-ghep')
def dang_nhap_ma_ghep(payload: DangNhapMaVao, request: Request, response: Response, session: Session = SESSION):
    if payload.cookie:
        xac_thuc.check_cookie_sign_in(request, payload.thiet_bi.loai)
    ban = xac_thuc.check_app_version(request)
    with _log_failed_login(request, session, 'ma_ghep', payload.thiet_bi) as hong:
        mg = session.execute(select(M.PairingCode).where(M.PairingCode.bam == xac_thuc.hash_token(payload.ma), M.PairingCode.dung_luc.is_(None),
                                                  M.PairingCode.het_han_luc > func.now()).with_for_update()).scalar()
        if mg is None:
            raise ApiError(401, INVALID_TOKEN, 'Mã ghép sai, đã dùng hoặc đã hết hạn — tạo mã mới trên app máy tính rồi quét lại.')
        nd = session.get(M.User, mg.nguoi_dung_id)
        hong['email'] = nd.email
        chuoi, pdn, nd, tb = xac_thuc.sign_in(session, request.app.state.config, {'email': nd.email}, payload.thiet_bi.ten,
                                                payload.thiet_bi.loai, payload.thiet_bi_id, ban, pairing_code=mg.muc_dich)
    mg.dung_luc, mg.thiet_bi_id = func.now(), tb.id
    return _login_response(response, payload, chuoi, pdn, nd, tb, dia_ban_id=mg.dia_ban_id)
