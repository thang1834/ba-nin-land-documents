"""Đơn đang mở trên trang Nhập đơn của app máy tính (Nơi làm = Máy chủ trung tâm) — thay phiên đơn của máy chủ 8510 (scripts/may_chu/
don.py, GET/POST /api/don…): điện thoại Bá Nin Quét ghép bằng mã (phiên của CÙNG người dùng với app máy tính) gửi ảnh mặt trước / mặt
sau CCCD và chữ ký vào đơn đang mở; máy chủ chỉ giữ ảnh gốc. App máy tính tải ảnh gốc về, xử lý bằng chính mã của trang trên máy (cắt
thẻ, nắn phẳng, đọc QR / chữ — may_chu/don.KhoDon.luu_anh, chuẩn hóa chữ ký) rồi ghi kết quả (cắt được thẻ chưa, lời nhắc, họ tên /
số đọc được) để điện thoại hiện như với 8510. Ảnh CCCD là dữ liệu cá nhân. Từ 27/11/2026 (người dùng chốt "mọi người trong địa
bàn xem hồ sơ của nhau — theo quyền địa bàn", như hồ sơ Tiếp nhận / đơn ĐKĐĐ từ 24/11): đơn đang mở của người khác cùng địa bàn xem được
với quyền xem, sửa (gửi / xóa ảnh, ghi kết quả, đặt lại là đơn đang mở) với quyền sửa; ĐÓNG chỉ người mở + quản trị viên (như Hủy đơn).
Mọi lệnh ghi có nhật ký (đối tượng don_mo, không ghi số / họ tên CCCD); xem ảnh gốc đơn của người khác ghi `tai_ve`. Người ở địa bàn khác
→ 403 (kiem_quyen), đơn không có → 404.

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
from trung_tam.csdl import PHIEN, nha
from trung_tam.kho_tep import KhongCoTep
from trung_tam.loi import KHONG_CO, KHONG_DU_QUYEN, LoiApi
from trung_tam.routers.don_dkdd import _ghi_tai_len, _kho
from trung_tam.xac_thuc import DANG_NHAP, NguoiHienTai, kiem_quyen

router = APIRouter(prefix='/api/v1')
DOI_TUONG = 'don_mo'
LOAI = ('truoc', 'sau', 'chu_ky')
ANH_TOI_DA = 25 * 1024 * 1024
HET_HAN = timedelta(hours=24)
TEN_ANH = {'truoc': 'Mặt trước CCCD', 'sau': 'Mặt sau CCCD', 'chu_ky': 'Chữ ký'}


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


def _sua(phien, d):
    d.phien_ban, d.sua_luc = d.phien_ban + 1, func.now()
    phien.flush()
    dong_bo.phat(phien, 'sua', DOI_TUONG, d.id, d.dia_ban_id, {'phien_ban': d.phien_ban})


def _dia_ban(phien, ai, id_):
    if phien.get(M.DiaBan, id_) is None:
        raise LoiApi(404, KHONG_CO, 'Không có địa bàn này.')
    kiem_quyen(phien, ai, id_, 'sua')


def _cua(phien, ai, id_, khoa=False, quyen='sua'):
    """Đơn đang mở `id_`, người dùng có quyền `quyen` ở địa bàn của đơn (của ai cũng được — 27/11/2026)."""
    cau = select(M.DonMo).where(M.DonMo.id == id_)
    d = phien.execute(cau.with_for_update() if khoa else cau).scalar()
    if d is None:
        raise LoiApi(404, KHONG_CO, 'Không có đơn đang mở này.')
    kiem_quyen(phien, ai, d.dia_ban_id, quyen)
    return d


def con_han():
    """Điều kiện SQL: đơn có đổi trong HET_HAN vừa qua (đơn đang mở bỏ dở lâu hơn thì coi như đã đóng)."""
    return M.DonMo.sua_luc > func.now() - HET_HAN


def dong_het_han(phien):
    """Đóng mọi đơn đang mở quá hạn (mọi người — bảng nhỏ, chỉ chạy lúc mở đơn). Không phát sự kiện: không ai còn chờ đơn đó."""
    phien.execute(update(M.DonMo).where(M.DonMo.dong_luc.is_(None), ~con_han())
                  .values(dong_luc=func.now(), phien_ban=M.DonMo.phien_ban + 1).execution_options(synchronize_session=False))


def _con_mo(d):
    if d.dong_luc is not None:
        raise LoiApi(409, 'da_dong', 'Đơn này đã đóng trên máy tính — mở lại màn CCCD + chữ ký để lấy đơn đang mở.')


@router.post('/dia-ban/{id_}/don-mo')
def mo(id_: int, vao: MoVao, ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN):
    _dia_ban(phien, ai, id_)
    dong_het_han(phien)                                       # đơn của mình quá hạn cũng đóng ở đây → `id` cũ quá hạn nhận đơn mới
    d = None
    if vao.id is not None:
        d = phien.execute(select(M.DonMo).where(M.DonMo.id == vao.id, M.DonMo.dia_ban_id == id_, M.DonMo.dong_luc.is_(None))
                          .with_for_update()).scalar()
    if d is None:
        d = M.DonMo(dia_ban_id=id_, nguoi_dung_id=ai.nguoi.id, thiet_bi_id=ai.thiet_bi.id)
        phien.add(d)
        phien.flush()
        phien.refresh(d)
        dong_bo.phat(phien, 'them', DOI_TUONG, d.id, id_, {'phien_ban': d.phien_ban})
        NK.ghi(phien, ai, 'them', DOI_TUONG, d.id, dia_ban_id=id_)
    else:
        d.mo_luc = func.now()
        _sua(phien, d)
        phien.refresh(d)
        NK.ghi(phien, ai, 'mo_lai', DOI_TUONG, d.id, dia_ban_id=id_)
    return day_du(d)


@router.get('/dia-ban/{id_}/don-mo')
def dang_mo(id_: int, ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN):
    _dia_ban(phien, ai, id_)
    d = phien.execute(select(M.DonMo).where(M.DonMo.dia_ban_id == id_, M.DonMo.nguoi_dung_id == ai.nguoi.id, M.DonMo.dong_luc.is_(None), con_han())
                      .order_by(M.DonMo.mo_luc.desc(), M.DonMo.id.desc()).limit(1)).scalar()
    return gon(d)


@router.get('/don-mo/{id_}')
def xem(id_: int, ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN):
    return day_du(_cua(phien, ai, id_, quyen='xem'))


class _AnhVao(TL.Form):
    anh: UploadFile
    loai: Literal['truoc', 'sau', 'chu_ky']


@router.post('/don-mo/{id_}/anh')
async def gui_anh(id_: int, request: Request, ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN):
    """Đơn không có / không quyền sửa → 404 / 403 TRƯỚC khi nhận ảnh (BM-11, trung_tam/tai_len)."""
    kho = _kho(request)
    await run_in_threadpool(_cua, phien, ai, id_)
    await run_in_threadpool(nha, phien)                     # ảnh tới 25 MB từ điện thoại: không giữ kết nối CSDL trong lúc nhận
    async with TL.nhan(request, _AnhVao) as vao:
        return await run_in_threadpool(_gui_anh, phien, ai, kho, id_, vao.anh, vao.loai)


def _gui_anh(phien, ai, kho, id_, anh, loai):
    du_lieu = anh.file.read(ANH_TOI_DA + 1)
    if len(du_lieu) > ANH_TOI_DA:
        raise LoiApi(413, 'qua_lon', 'Ảnh quá lớn (tối đa 25 MB).')
    if not (du_lieu[:3] == b'\xff\xd8\xff' or du_lieu[:8] == b'\x89PNG\r\n\x1a\n'):
        raise LoiApi(415, 'anh_sai', 'Chỉ nhận ảnh JPEG hoặc PNG.', truong='anh')
    d = _cua(phien, ai, id_, khoa=True)
    return gon(nhan_anh(phien, kho, ai, d, loai, du_lieu))


def nhan_anh(phien, kho, ai, d, loai, du_lieu):
    """Ghi ảnh gốc một loại vào đơn đang mở `d` (đã khóa hàng) — điện thoại gửi, hoặc ảnh tripod máy tính ra lệnh chụp (routers/tripod)."""
    _con_mo(d)
    sha = hashlib.sha256(du_lieu).hexdigest()
    kho.nhan(sha, [du_lieu])
    _ghi_tai_len(phien, ai, d.dia_ban_id, sha, len(du_lieu))
    tid = TN.tep_id(phien, sha, len(du_lieu))
    d.anh = {**(d.anh or {}), loai: {'tep_id': tid, 'sha256': sha, 'luc': datetime.now(TN.GIO_VN).isoformat(timespec='seconds')}}
    _sua(phien, d)
    NK.ghi(phien, ai, 'gui_anh', DOI_TUONG, d.id, sau={'anh': TEN_ANH[loai]}, dia_ban_id=d.dia_ban_id)
    return d


@router.get('/don-mo/{id_}/anh/{loai}')
def xem_anh(id_: int, loai: Literal['truoc', 'sau', 'chu_ky'], request: Request, ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN):
    kho = _kho(request)
    d = _cua(phien, ai, id_, quyen='xem')
    goc = (d.anh or {}).get(loai)
    if not goc:
        raise LoiApi(404, KHONG_CO, 'Đơn chưa có ảnh này.')
    try:
        du_lieu = kho.mo(goc['sha256']).read_bytes()
    except KhongCoTep:
        raise LoiApi(404, 'chua_co_tep', 'Ảnh không còn trong kho tệp của máy chủ.') from None
    if d.nguoi_dung_id != ai.nguoi.id:                     # ảnh CCCD của người khác: ai xem, lúc nào
        NK.ghi(phien, ai, 'tai_ve', DOI_TUONG, d.id, sau={'anh': TEN_ANH[loai]}, dia_ban_id=d.dia_ban_id)
    kieu = 'image/png' if du_lieu[:4] == b'\x89PNG' else 'image/jpeg'
    return Response(du_lieu, media_type=kieu, headers={'Cache-Control': 'private, no-store', 'X-BaNin-Sha256': goc['sha256']})


@router.delete('/don-mo/{id_}/anh/{loai}')
def xoa_anh(id_: int, loai: Literal['truoc', 'sau', 'chu_ky'], ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN):
    d = _cua(phien, ai, id_, khoa=True)
    _con_mo(d)
    if loai in (d.anh or {}):
        d.anh = {k: v for k, v in d.anh.items() if k != loai}
        kq = dict(d.ket_qua or {})
        kq['anh'] = {k: v for k, v in (kq.get('anh') or {}).items() if k != loai}
        if loai == 'truoc':
            kq.pop('cccd', None)
        d.ket_qua = kq
        _sua(phien, d)
        NK.ghi(phien, ai, 'xoa_anh', DOI_TUONG, d.id, truoc={'anh': TEN_ANH[loai]}, dia_ban_id=d.dia_ban_id)
    return gon(d)


@router.put('/don-mo/{id_}/ket-qua')
def ghi_ket_qua(id_: int, vao: KetQuaVao, ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN):
    d = _cua(phien, ai, id_, khoa=True)
    kq = dict(d.ket_qua or {})
    anh = dict(kq.get('anh') or {})
    for loai, x in vao.anh.items():
        if ((d.anh or {}).get(loai) or {}).get('sha256') == x.sha256:       # ảnh đã bị thay trong lúc máy tính xử lý → bỏ kết quả cũ
            anh[loai] = x.model_dump()
    kq['anh'] = anh
    if vao.cccd is not None:
        kq['cccd'] = vao.cccd
    d.ket_qua = kq
    flag_modified(d, 'ket_qua')
    _sua(phien, d)
    # chỉ tên ảnh đã xử lý + có đọc được thẻ không — không ghi số / họ tên CCCD vào nhật ký
    NK.ghi(phien, ai, 'ghi_ket_qua', DOI_TUONG, d.id, sau={'anh': [TEN_ANH[l] for l in LOAI if l in vao.anh],
                                                         'doc_the': vao.cccd is not None},
           dia_ban_id=d.dia_ban_id)
    return day_du(d)


@router.post('/don-mo/{id_}/dong')
def dong(id_: int, ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN):
    d = _cua(phien, ai, id_, khoa=True)
    if not (ai.la_admin or d.nguoi_dung_id == ai.nguoi.id):      # như Hủy đơn: người cùng địa bàn sửa được, không đóng phiên của nhau
        raise LoiApi(403, KHONG_DU_QUYEN, 'Chỉ người mở đơn này hoặc quản trị viên mới đóng được.')
    if d.dong_luc is None:
        d.dong_luc = func.now()
        _sua(phien, d)
        NK.ghi(phien, ai, 'dong', DOI_TUONG, d.id, dia_ban_id=d.dia_ban_id)
    return {'ok': True}
