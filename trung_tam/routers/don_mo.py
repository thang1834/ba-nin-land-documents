"""Đơn đang mở trên trang Nhập đơn của app máy tính (Nơi làm = Máy chủ trung tâm) — thay phiên đơn của máy chủ 8510 (scripts/may_chu/
don.py, GET/POST /api/don…): điện thoại Bá Nin Quét ghép bằng mã (phiên của CÙNG người dùng với app máy tính) gửi ảnh mặt trước / mặt
sau CCCD và chữ ký vào đơn đang mở; máy chủ chỉ giữ ảnh gốc. App máy tính tải ảnh gốc về, xử lý bằng chính mã của trang trên máy (cắt
thẻ, nắn phẳng, đọc QR / chữ — may_chu/don.KhoDon.save_image, chuẩn hóa chữ ký) rồi ghi kết quả (cắt được thẻ chưa, lời nhắc, họ tên /
số đọc được) để điện thoại hiện như với 8510. Ảnh CCCD là dữ liệu cá nhân. Từ 27/11/2026 (người dùng chốt "mọi người trong địa
bàn xem hồ sơ của nhau — theo quyền địa bàn", như hồ sơ Tiếp nhận / đơn ĐKĐĐ từ 24/11): đơn đang mở của người khác cùng địa bàn xem được
với quyền xem, sửa (gửi / xóa ảnh, ghi kết quả, đặt lại là đơn đang mở) với quyền sửa; ĐÓNG chỉ người mở + quản trị viên (như Hủy đơn).
Mọi lệnh ghi có nhật ký (đối tượng don_mo, không ghi số / họ tên CCCD); mỗi lượt xem ảnh gốc ghi `xem_giay_to` (gộp theo người + đơn +
loại ảnh + giờ — nhat_ky.ghi_xem, BM-7). Người ở địa bàn khác → 403 (kiem_quyen), đơn không có → 404.

POST   /api/v1/dia-ban/{id}/don-mo            quyền sửa — {id?}: app máy tính mở đơn mới hoặc đặt lại đơn `id` (ở địa bàn này, chưa đóng) là
                                              đơn đang mở → trạng thái đầy đủ
GET    /api/v1/dia-ban/{id}/don-mo            quyền sửa — điện thoại: đơn đang mở của CHÍNH người dùng ở địa bàn (đơn điện thoại gửi ảnh vào —
                                              giữ theo người, không mở cho người khác; khuôn GET /api/don của 8510: {id, rev, anh {loại:
                                              {cat, canh_bao}}, cccd {so, ho_ten, nguon}}), không có → {id: null}
GET    /api/v1/don-mo/{id}                    quyền xem — trạng thái đầy đủ (+ ảnh gốc: sha256, lúc gửi, đã đóng chưa)
POST   /api/v1/don-mo/{id}/anh                quyền sửa — multipart anh (JPEG / PNG ≤ 25 MB), loai truoc | sau | chu_ky → trạng thái
GET    /api/v1/don-mo/{id}/anh/{loai}         quyền xem — ảnh gốc
DELETE /api/v1/don-mo/{id}/anh/{loai}         quyền sửa
PUT    /api/v1/don-mo/{id}/ket-qua            quyền sửa — {anh: {loại: {sha256, cat, canh_bao}}, cccd?}: kết quả app máy tính xử lý (bỏ qua
                                              mục của ảnh đã bị thay — sha256 lệch)
POST   /api/v1/don-mo/{id}/dong               người mở + quản trị viên (người khác 403 khong_du_quyen) — đóng (Đơn mới, Lưu xong; bản web:
                                              cả lúc rời / tải lại trang khi bản nháp không giữ đơn — fetch keepalive lúc pagehide, vẫn
                                              header Authorization)

Mỗi thay đổi tăng `rev` và phát sự kiện `don_mo` (app máy tính nghe để tải ảnh mới ngay).
Bản Rust (rust/crates/may_chu/src/tuyen_ghi/don_mo.rs, tuyen/don.rs) theo cùng quy tắc: đổi ở đây thì đổi ở đó.

Hết hạn (18/11/2026): đơn chưa đóng mà `sua_luc` (lần đổi cuối — mở lại, ảnh, kết quả) cũ hơn HET_HAN (24 giờ, bằng hạn bản nháp đơn của
trang — don.ts NHAP_HAN_MS) là đơn bỏ dở: điện thoại không thấy nữa (GET …/don-mo), lần mở đơn kế tiếp (POST …/don-mo, nhap-don/phien)
đóng hết các đơn đó (dong_het_han). Trước đó rời tab / F5 không đóng đơn nên đơn mở tồn mãi (30/39 dòng ngày 18/11)."""

import hashlib
from datetime import datetime, timedelta
from typing import Literal

from fastapi import APIRouter, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified
from starlette.requests import Request

from trung_tam import dong_bo
from trung_tam import mo_hinh as M
from trung_tam import nhat_ky as NK
from trung_tam import tai_len as TL
from trung_tam import tiep_nhan as TN
from trung_tam.csdl import SESSION, release
from trung_tam.kho_tep import NoFile
from trung_tam.loi import NOT_FOUND, INSUFFICIENT_PERMISSION, ApiError
from trung_tam.routers.don_dkdd import _record_upload, _file_store
from trung_tam.xac_thuc import SIGN_IN, CurrentUser, check_permission

router = APIRouter(prefix='/api/v1')
EVENT_OBJECT = 'don_mo'
IMAGE_KINDS = ('truoc', 'sau', 'chu_ky')
MAX_IMAGE_BYTES = 25 * 1024 * 1024
OPEN_FORM_TTL = timedelta(hours=24)
IMAGE_LABELS = {'truoc': 'Mặt trước CCCD', 'sau': 'Mặt sau CCCD', 'chu_ky': 'Chữ ký'}


class MoVao(BaseModel):
    id: int | None = None


class KetQuaAnh(BaseModel):
    sha256: str = Field(pattern=r'^[0-9a-f]{64}$')
    cat: bool = False
    canh_bao: list[str] = Field(default=[], max_length=10)


class KetQuaVao(BaseModel):
    anh: dict[Literal['truoc', 'sau', 'chu_ky'], KetQuaAnh] = {}
    cccd: dict[Literal['so', 'ho_ten', 'nguon'], str] | None = None


def gon(d):
    """Khuôn GET /api/don của 8510 cho điện thoại: ảnh nào đã có (cắt được thẻ chưa, lời nhắc chụp lại) + rev + họ tên / số đã đọc. Ảnh
    app máy tính chưa xử lý xong → cat false, không lời nhắc."""
    if d is None:
        return {'id': None}
    kq = (d.ket_qua or {}).get('anh') or {}
    anh = {}
    for loai, goc in (d.anh or {}).items():
        x = kq.get(loai) if (kq.get(loai) or {}).get('sha256') == goc.get('sha256') else None
        anh[loai] = {'cat': bool(x and x.get('cat')), **({'canh_bao': x['canh_bao']} if x and x.get('canh_bao') else {})}
    c = (d.ket_qua or {}).get('cccd') or {}
    return {'id': d.id, 'rev': d.phien_ban, 'anh': anh, 'cccd': {k: c.get(k, '') for k in ('so', 'ho_ten', 'nguon')}}


def day_du(d):
    return {**gon(d), 'dia_ban_id': d.dia_ban_id, 'dong': d.dong_luc is not None,
            'anh_goc': {k: {'sha256': v.get('sha256'), 'luc': v.get('luc')} for k, v in (d.anh or {}).items()}}


def _touch_open_form(session, form):
    form.phien_ban, form.sua_luc = form.phien_ban + 1, func.now()
    session.flush()
    dong_bo.emit(session, 'sua', EVENT_OBJECT, form.id, form.dia_ban_id, {'phien_ban': form.phien_ban})


def _require_locality(session, user, id_):
    if session.get(M.Locality, id_) is None:
        raise ApiError(404, NOT_FOUND, 'Không có địa bàn này.')
    check_permission(session, user, id_, 'sua')


def _require_open_form(session, user, id_, lock=False, permission='sua'):
    """Đơn đang mở `id_`, người dùng có quyền `quyen` ở địa bàn của đơn (của ai cũng được — 27/11/2026)."""
    query = select(M.OpenForm).where(M.OpenForm.id == id_)
    form = session.execute(query.with_for_update() if lock else query).scalar()
    if form is None:
        raise ApiError(404, NOT_FOUND, 'Không có đơn đang mở này.')
    check_permission(session, user, form.dia_ban_id, permission)
    return form


def con_han():
    """Điều kiện SQL: đơn có đổi trong HET_HAN vừa qua (đơn đang mở bỏ dở lâu hơn thì coi như đã đóng)."""
    return M.OpenForm.sua_luc > func.now() - OPEN_FORM_TTL


def dong_het_han(session):
    """Đóng mọi đơn đang mở quá hạn (mọi người — bảng nhỏ, chỉ chạy lúc mở đơn). Không phát sự kiện: không ai còn chờ đơn đó."""
    session.execute(update(M.OpenForm).where(M.OpenForm.dong_luc.is_(None), ~con_han())
                  .values(dong_luc=func.now(), phien_ban=M.OpenForm.phien_ban + 1).execution_options(synchronize_session=False))


def _require_still_open(form):
    if form.dong_luc is not None:
        raise ApiError(409, 'da_dong', 'Đơn này đã đóng trên máy tính — mở lại màn CCCD + chữ ký để lấy đơn đang mở.')


@router.post('/dia-ban/{id_}/don-mo')
def mo(id_: int, payload: MoVao, user: CurrentUser = SIGN_IN, session: Session = SESSION):
    _require_locality(session, user, id_)
    dong_het_han(session)                                       # đơn của mình quá hạn cũng đóng ở đây → `id` cũ quá hạn nhận đơn mới
    d = None
    if payload.id is not None:
        d = session.execute(select(M.OpenForm).where(M.OpenForm.id == payload.id, M.OpenForm.dia_ban_id == id_, M.OpenForm.dong_luc.is_(None))
                          .with_for_update()).scalar()
    if d is None:
        d = M.OpenForm(dia_ban_id=id_, nguoi_dung_id=user.user.id, thiet_bi_id=user.device.id)
        session.add(d)
        session.flush()
        session.refresh(d)
        dong_bo.emit(session, 'them', EVENT_OBJECT, d.id, id_, {'phien_ban': d.phien_ban})
        NK.write(session, user, 'them', EVENT_OBJECT, d.id, locality_id=id_)
    else:
        d.mo_luc = func.now()
        _touch_open_form(session, d)
        session.refresh(d)
        NK.write(session, user, 'mo_lai', EVENT_OBJECT, d.id, locality_id=id_)
    return day_du(d)


@router.get('/dia-ban/{id_}/don-mo')
def dang_mo(id_: int, user: CurrentUser = SIGN_IN, session: Session = SESSION):
    _require_locality(session, user, id_)
    d = session.execute(select(M.OpenForm).where(M.OpenForm.dia_ban_id == id_, M.OpenForm.nguoi_dung_id == user.user.id, M.OpenForm.dong_luc.is_(None), con_han())
                      .order_by(M.OpenForm.mo_luc.desc(), M.OpenForm.id.desc()).limit(1)).scalar()
    return gon(d)


@router.get('/don-mo/{id_}')
def xem(id_: int, user: CurrentUser = SIGN_IN, session: Session = SESSION):
    return day_du(_require_open_form(session, user, id_, permission='xem'))


class _ImageForm(TL.Form):
    anh: UploadFile
    loai: Literal['truoc', 'sau', 'chu_ky']


@router.post('/don-mo/{id_}/anh')
async def gui_anh(id_: int, request: Request, user: CurrentUser = SIGN_IN, session: Session = SESSION):
    """Đơn không có / không quyền sửa → 404 / 403 TRƯỚC khi nhận ảnh (BM-11, trung_tam/tai_len)."""
    store = _file_store(request)
    await run_in_threadpool(_require_open_form, session, user, id_)
    await run_in_threadpool(release, session)                     # ảnh tới 25 MB từ điện thoại: không giữ kết nối CSDL trong lúc nhận
    async with TL.receive(request, _ImageForm) as payload:
        return await run_in_threadpool(_save_image, session, user, store, id_, payload.anh, payload.loai)


def _save_image(session, user, store, id_, image, kind):
    du_lieu = image.file.read(MAX_IMAGE_BYTES + 1)
    if len(du_lieu) > MAX_IMAGE_BYTES:
        raise ApiError(413, 'qua_lon', 'Ảnh quá lớn (tối đa 25 MB).')
    if not (du_lieu[:3] == b'\xff\xd8\xff' or du_lieu[:8] == b'\x89PNG\r\n\x1a\n'):
        raise ApiError(415, 'anh_sai', 'Chỉ nhận ảnh JPEG hoặc PNG.', truong='anh')
    form = _require_open_form(session, user, id_, lock=True)
    return gon(nhan_anh(session, store, user, form, kind, du_lieu))


def nhan_anh(session, store, user, d, loai, du_lieu):
    """Ghi ảnh gốc một loại vào đơn đang mở `d` (đã khóa hàng) — điện thoại gửi, hoặc ảnh tripod máy tính ra lệnh chụp (routers/tripod)."""
    _require_still_open(d)
    sha = hashlib.sha256(du_lieu).hexdigest()
    store.receive_file(sha, [du_lieu])
    _record_upload(session, user, d.dia_ban_id, sha, len(du_lieu))
    tid = TN.file_id(session, sha, len(du_lieu))
    d.anh = {**(d.anh or {}), loai: {'tep_id': tid, 'sha256': sha, 'luc': datetime.now(TN.VN_TIME).isoformat(timespec='seconds')}}
    _touch_open_form(session, d)
    NK.write(session, user, 'gui_anh', EVENT_OBJECT, d.id, after={'anh': IMAGE_LABELS[loai]}, locality_id=d.dia_ban_id)
    return d


@router.get('/don-mo/{id_}/anh/{loai}')
def xem_anh(id_: int, loai: Literal['truoc', 'sau', 'chu_ky'], request: Request, user: CurrentUser = SIGN_IN, session: Session = SESSION):
    store = _file_store(request)
    d = _require_open_form(session, user, id_, permission='xem')
    goc = (d.anh or {}).get(loai)
    if not goc:
        raise ApiError(404, NOT_FOUND, 'Đơn chưa có ảnh này.')
    try:
        du_lieu = store.open_file(goc['sha256']).read_bytes()
    except NoFile:
        raise ApiError(404, 'chua_co_tep', 'Ảnh không còn trong kho tệp của máy chủ.') from None
    NK.write_view(session, user, EVENT_OBJECT, d.id, IMAGE_LABELS[loai], d.dia_ban_id)        # ai xem ảnh CCCD, giờ nào (BM-7, gộp theo giờ)
    kieu = 'image/png' if du_lieu[:4] == b'\x89PNG' else 'image/jpeg'
    return Response(du_lieu, media_type=kieu, headers={'Cache-Control': 'private, no-store', 'X-BaNin-Sha256': goc['sha256']})


@router.delete('/don-mo/{id_}/anh/{loai}')
def xoa_anh(id_: int, loai: Literal['truoc', 'sau', 'chu_ky'], user: CurrentUser = SIGN_IN, session: Session = SESSION):
    d = _require_open_form(session, user, id_, lock=True)
    _require_still_open(d)
    if loai in (d.anh or {}):
        d.anh = {k: v for k, v in d.anh.items() if k != loai}
        kq = dict(d.ket_qua or {})
        kq['anh'] = {k: v for k, v in (kq.get('anh') or {}).items() if k != loai}
        if loai == 'truoc':
            kq.pop('cccd', None)
        d.ket_qua = kq
        _touch_open_form(session, d)
        NK.write(session, user, 'xoa_anh', EVENT_OBJECT, d.id, before={'anh': IMAGE_LABELS[loai]}, locality_id=d.dia_ban_id)
    return gon(d)


@router.put('/don-mo/{id_}/ket-qua')
def ghi_ket_qua(id_: int, payload: KetQuaVao, user: CurrentUser = SIGN_IN, session: Session = SESSION):
    d = _require_open_form(session, user, id_, lock=True)
    kq = dict(d.ket_qua or {})
    anh = dict(kq.get('anh') or {})
    for loai, x in payload.anh.items():
        if ((d.anh or {}).get(loai) or {}).get('sha256') == x.sha256:       # ảnh đã bị thay trong lúc máy tính xử lý → bỏ kết quả cũ
            anh[loai] = x.model_dump()
    kq['anh'] = anh
    if payload.cccd is not None:
        kq['cccd'] = payload.cccd
    d.ket_qua = kq
    flag_modified(d, 'ket_qua')
    _touch_open_form(session, d)
    # chỉ tên ảnh đã xử lý + có đọc được thẻ không — không ghi số / họ tên CCCD vào nhật ký
    NK.write(session, user, 'ghi_ket_qua', EVENT_OBJECT, d.id, after={'anh': [IMAGE_LABELS[l] for l in IMAGE_KINDS if l in payload.anh],
                                                         'doc_the': payload.cccd is not None},
           locality_id=d.dia_ban_id)
    return day_du(d)


@router.post('/don-mo/{id_}/dong')
def dong(id_: int, user: CurrentUser = SIGN_IN, session: Session = SESSION):
    d = _require_open_form(session, user, id_, lock=True)
    if not (user.is_admin or d.nguoi_dung_id == user.user.id):      # như Hủy đơn: người cùng địa bàn sửa được, không đóng phiên của nhau
        raise ApiError(403, INSUFFICIENT_PERMISSION, 'Chỉ người mở đơn này hoặc quản trị viên mới đóng được.')
    if d.dong_luc is None:
        d.dong_luc = func.now()
        _touch_open_form(session, d)
        NK.write(session, user, 'dong', EVENT_OBJECT, d.id, locality_id=d.dia_ban_id)
    return {'ok': True}
