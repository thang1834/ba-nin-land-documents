"""Máy thợ (GĐ5 — trung_tam/may_tho.py, tiến trình thợ trung_tam/tho.py): cấp khóa thợ, xếp việc OCR, hồ sơ quét chờ OCR, và các tuyến
máy thợ gọi trong lúc làm việc.

POST /api/v1/quan-tri/may-tho                  quản trị viên — {ten} → {khoa, thiet_bi}: khóa chỉ trả một lần; thu hồi = thu hồi thiết bị
GET  /api/v1/quan-tri/may-tho                  quản trị viên — máy thợ còn hiệu lực + việc đang giữ
GET  /api/v1/dia-ban/{id}/ho-so-quet           quyền xem — đơn vị có hồ sơ quét chờ OCR (số tệp, số hồ sơ); ?loai=&don_vi= → danh sách tệp
POST /api/v1/dia-ban/{id}/ocr                  quyền sửa — {don_vi, loai?, ghi_de?, ocr_lai?, ke_ca_da_lam?} → 201 việc `ocr` (Bước 4 trên
                                               máy thợ); phiên đang có việc OCR → 409 da_co; đơn vị chưa có hồ sơ quét → 422
GET  /api/v1/tho/viec/{id}/goi?lan_nhan=       máy đang giữ việc — ZIP vùng tạm (cây data/ + _tho.json)
GET  /api/v1/tho/tep/{sha256}                  quản trị viên / máy thợ — tải một tệp của kho tệp
POST /api/v1/tho/viec/{id}/ocr-xong            máy đang giữ việc — {lan_nhan, manifest?, tong_ket?, thay_bang?, bang?, nguon?, ket_qua?}:
                                               áp bảng rà soát + thư mục nguồn và báo xong trong một giao dịch (Idempotency-Key)"""

import tempfile
import zipfile
from pathlib import Path

from fastapi import APIRouter
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from starlette.background import BackgroundTask
from starlette.requests import Request
from starlette.responses import FileResponse

from trung_tam import dong_bo
from trung_tam import ho_so_quet as HQ
from trung_tam import mo_hinh as M
from trung_tam import may_tho as MT
from trung_tam import viec as V
from trung_tam.csdl import PHIEN
from trung_tam.dong_bo import KHOA_LAP, YeuCauLap
from trung_tam.kho_tep import KhongCoTep
from trung_tam.loi import DU_LIEU_SAI, KHONG_CO, LoiApi
from trung_tam.xac_thuc import ADMIN, DANG_NHAP, NguoiHienTai, kiem_quyen

router = APIRouter(prefix='/api/v1')


class MayThoVao(BaseModel):
    ten: str = Field(min_length=1, max_length=200)


class OcrVao(BaseModel):
    don_vi: str = Field(min_length=1, max_length=200)
    loai: str = Field(default='gcn', pattern='^(gcn|ddk)$')
    ghi_de: bool = False
    ocr_lai: list[str] = Field(default=[], max_length=500)
    ke_ca_da_lam: bool = False


class TepNguon(BaseModel):
    duong: str = Field(min_length=1, max_length=600)
    sha256: str = Field(pattern=r'^[0-9a-f]{64}$')
    co: int = Field(default=0, ge=0)


class DoiNguon(BaseModel):
    bo: list[TepNguon] = []
    them: list[TepNguon] = []


class SuaDong(BaseModel):
    truoc: dict
    sau: dict


class DoiBang(BaseModel):
    them: list[dict] = []
    sua: list[SuaDong] = []


class KetQuaOcr(BaseModel):
    lan_nhan: int
    manifest: dict | None = None
    tong_ket: dict | None = None
    thay_bang: bool = False
    bang: dict[str, DoiBang] = {}
    nguon: DoiNguon = DoiNguon()
    ket_qua: dict = {}


def _dia_ban(phien, id_):
    db = phien.get(M.DiaBan, id_)
    if db is None:
        raise LoiApi(404, KHONG_CO, 'Không có địa bàn này.')
    return db


def _kho(request):
    kho = request.app.state.kho_tep
    if kho is None:
        raise LoiApi(503, 'chua_co_kho_tep', 'Máy chủ chưa đặt thư mục kho tệp — đặt TRUNG_TAM_KHO_TEP.')
    return kho


# ------------------------------------------------------------------------------------------------------------ quản trị máy thợ
@router.post('/quan-tri/may-tho')
def cap_khoa(vao: MayThoVao, ai: NguoiHienTai = ADMIN, phien: Session = PHIEN):
    chuoi, tb = MT.cap_khoa_tho(phien, ai, vao.ten)
    return {'khoa': chuoi, 'thiet_bi': {'id': tb.id, 'ten': tb.ten, 'loai': tb.loai}}


@router.get('/quan-tri/may-tho')
def danh_sach_may_tho(ai: NguoiHienTai = ADMIN, phien: Session = PHIEN):
    return MT.cac_may_tho(phien)


# ------------------------------------------------------------------------------------------------------------ người dùng
@router.get('/dia-ban/{id_}/ho-so-quet')
def ho_so_quet(id_: int, loai: str = '', don_vi: str = '', ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN):
    _dia_ban(phien, id_)
    kiem_quyen(phien, ai, id_, 'xem')
    if not don_vi:
        return HQ.cac_don_vi(phien, id_)
    return [{'duong': d, 'sha256': s, 'co': c} for d, (s, c) in HQ.doc(phien, id_, loai or 'gcn', don_vi).items()]


@router.post('/dia-ban/{id_}/ocr')
def xep_ocr(id_: int, vao: OcrVao, ai: NguoiHienTai = DANG_NHAP, lap: YeuCauLap = KHOA_LAP, phien: Session = PHIEN):
    db = _dia_ban(phien, id_)
    kiem_quyen(phien, ai, id_, 'sua')
    if (cu := dong_bo.lap_lai(phien, ai, lap)) is not None:
        return cu
    v = MT.xep_ocr(phien, ai, db, vao.don_vi, vao.loai, vao.ghi_de, vao.ocr_lai, vao.ke_ca_da_lam)
    from trung_tam import nhat_ky
    nhat_ky.ghi(phien, ai, 'them', 'viec', v.id, sau={'loai': v.loai, 'tham_so': v.tham_so}, dia_ban_id=id_)
    return dong_bo.tra_loi(phien, lap, 201, V.ra_viec(v))


# ------------------------------------------------------------------------------------------------------------ máy thợ
@router.get('/tho/viec/{id_}/goi')
def goi_vung_tam(id_: int, lan_nhan: int, ai: NguoiHienTai = ADMIN, phien: Session = PHIEN):
    v = V._dang_giu(phien, ai.thiet_bi.id, id_, lan_nhan)
    if v.loai != MT.LOAI_OCR:
        raise LoiApi(422, DU_LIEU_SAI, 'Việc này không có gói vùng tạm.')
    MT.chuan_hoa_viec_ocr(phien, v)                     # việc do Tiếp nhận / Nhập đơn xếp: tệp kèm việc → hồ sơ quét của thôn
    phien.commit()                                      # nhả khóa dòng việc của _dang_giu trước khi dựng gói (vài giây)
    v = phien.get(M.Viec, id_)
    with tempfile.TemporaryDirectory(prefix='banin_goi_') as tam:
        goc = Path(tam) / 'goc'
        MT.dung_goi_ocr(phien, v, goc)
        fd = tempfile.NamedTemporaryFile(prefix='banin_goi_', suffix='.zip', delete=False)
        with fd, zipfile.ZipFile(fd, 'w', zipfile.ZIP_DEFLATED, compresslevel=5) as z:
            for f in sorted(goc.rglob('*')):
                if f.is_file():
                    z.write(f, f.relative_to(goc).as_posix())
    phien.rollback()
    return FileResponse(fd.name, media_type='application/zip', filename=f'viec_{id_}.zip',
                        background=BackgroundTask(Path(fd.name).unlink, missing_ok=True))


@router.get('/tho/tep/{sha256}')
def tai_tep(sha256: str, request: Request, ai: NguoiHienTai = ADMIN):
    kho = _kho(request)
    try:
        duong = kho.mo(sha256)
    except ValueError:
        raise LoiApi(422, DU_LIEU_SAI, 'sha256 sai dạng.', truong='sha256') from None
    except KhongCoTep:
        raise LoiApi(404, 'chua_co_tep', 'Kho tệp của máy chủ không có tệp này.') from None
    return FileResponse(duong, media_type='application/octet-stream')


@router.post('/tho/viec/{id_}/ocr-xong')
def ocr_xong(id_: int, vao: KetQuaOcr, ai: NguoiHienTai = ADMIN, lap: YeuCauLap = KHOA_LAP, phien: Session = PHIEN):
    if (cu := dong_bo.lap_lai(phien, ai, lap)) is not None:
        return cu
    try:
        v = MT.ap_ket_qua_ocr(phien, ai, id_, vao.lan_nhan, vao.model_dump())
    except ValueError as e:
        raise LoiApi(422, DU_LIEU_SAI, f'Kết quả gửi lên sai dạng: {e}') from None
    return dong_bo.tra_loi(phien, lap, 200, V.ra_viec(v))
