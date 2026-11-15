"""Báo cáo Bước 5 trên máy chủ trung tâm (trung_tam/bo_chay.py): ai có quyền sửa địa bàn cũng xuất được báo cáo của một phiên, mọi
người tải về và đánh dấu đã bàn giao.

POST   /api/v1/phien-ocr/{id}/bao-cao    quyền sửa — xếp việc xuất báo cáo: {bang?, tach_chua_dat?, pham_vi?} → 201 việc (theo dõi ở
                                         GET /api/v1/viec/{id}; xong thì `ket_qua.bao_cao_id`). Phiên đang có việc xuất → 409 da_co
GET    /api/v1/phien-ocr/{id}/bao-cao    quyền xem — báo cáo đã xuất của phiên (mới nhất trước) + trạng thái bàn giao từng báo cáo
GET    /api/v1/bao-cao/{id}/tai          quyền xem — tải file xlsx
POST   /api/v1/bao-cao/{id}/ban-giao     quyền sửa — đánh dấu báo cáo đã bàn giao: {ngay?, ghi_chu?} (danh sách hồ sơ lấy từ báo cáo)
DELETE /api/v1/bao-cao/{id}/ban-giao     quyền sửa — bỏ đánh dấu

`pham_vi` như ô Phạm vi của Bước 5 trên máy: chua-ban-giao (mặc định — bỏ hồ sơ đã bàn giao), tat-ca, sua-sau-ban-giao (bản bổ sung).
Việc do tiến trình `python -m trung_tam.lam_viec` làm; chưa chạy tiến trình đó thì việc nằm ở trạng thái chờ."""

from datetime import date
from typing import Literal

from fastapi import APIRouter
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session
from starlette.requests import Request

from trung_tam import bo_chay, dong_bo, nhat_ky
from trung_tam import mo_hinh as M
from trung_tam import ra_soat as RS
from trung_tam import so_sach as SS
from trung_tam import viec as V
from trung_tam.csdl import PHIEN
from trung_tam.dong_bo import KHOA_LAP, YeuCauLap
from trung_tam.kho_tep import KhongCoTep
from trung_tam.loi import DU_LIEU_SAI, KHONG_CO, LoiApi
from trung_tam.xac_thuc import DANG_NHAP, NguoiHienTai, kiem_quyen

router = APIRouter(prefix='/api/v1')
XLSX = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'


class XuatVao(BaseModel):
    bang: str = Field(default='', max_length=200)
    tach_chua_dat: bool = False
    pham_vi: Literal['chua-ban-giao', 'tat-ca', 'sua-sau-ban-giao'] = 'chua-ban-giao'


class BanGiaoVao(BaseModel):
    ngay: date | None = None
    ghi_chu: str = Field(default='', max_length=1000)


def _phien_ocr(phien, ai, id_, can):
    po = phien.get(M.PhienOcr, id_)
    if po is None:
        raise LoiApi(404, KHONG_CO, 'Không có phiên OCR này.')
    kiem_quyen(phien, ai, po.dia_ban_id, can)
    return po


def _bao_cao(phien, ai, id_, can):
    bc = phien.get(M.BaoCao, id_)
    if bc is None:
        raise LoiApi(404, KHONG_CO, 'Không có báo cáo này.')
    kiem_quyen(phien, ai, bc.dia_ban_id, can)
    return bc


def _kho(request):
    kho = request.app.state.kho_tep
    if kho is None:
        raise LoiApi(503, 'chua_co_kho_tep', 'Máy chủ chưa đặt thư mục kho tệp nên chưa xuất / tải được báo cáo — báo quản trị viên.')
    return kho


@router.post('/phien-ocr/{id_}/bao-cao')
def xuat_bao_cao(id_: int, vao: XuatVao, request: Request, ai: NguoiHienTai = DANG_NHAP, lap: YeuCauLap = KHOA_LAP,
                 phien: Session = PHIEN):
    po = _phien_ocr(phien, ai, id_, 'sua')
    _kho(request)
    if (cu := dong_bo.lap_lai(phien, ai, lap)) is not None:
        return cu
    cac_bang = [b['ten'] for b in RS.cac_bang(phien, [po.id]).get(po.id, [])]
    bang = vao.bang or bo_chay.BANG_MAC_DINH
    if bang not in cac_bang:
        raise LoiApi(422, DU_LIEU_SAI, 'Phiên này không có bảng rà soát đó trên máy chủ.', truong='bang')
    v = V.tao(phien, ai.nguoi.id, po.dia_ban_id, bo_chay.LOAI_VIEC,
              {'bang': bang, 'tach_chua_dat': vao.tach_chua_dat, 'pham_vi': vao.pham_vi}, po.id, f'{bo_chay.LOAI_VIEC}:{po.id}')
    nhat_ky.ghi(phien, ai, 'them', 'viec', v.id, sau={'loai': v.loai, 'phien': po.ma, 'tham_so': v.tham_so}, dia_ban_id=po.dia_ban_id)
    return dong_bo.tra_loi(phien, lap, 201, V.ra_viec(v))


@router.get('/phien-ocr/{id_}/bao-cao')
def danh_sach_bao_cao(id_: int, ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN):
    po = _phien_ocr(phien, ai, id_, 'xem')
    _, bg, _ = SS.loi()
    da_giao = bg.cac_bao_cao([SS.dong_so(b) for b in SS.doc_so(phien, po.dia_ban_id)])
    ds = phien.execute(select(M.BaoCao).where(M.BaoCao.phien_ocr_id == po.id).order_by(M.BaoCao.id.desc())).scalars()
    return [bo_chay.ra_bao_cao(bc, da_giao.get(bc.duong_dan)) for bc in ds]


@router.get('/bao-cao/{id_}/tai')
def tai_bao_cao(id_: int, request: Request, ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN):
    bc = _bao_cao(phien, ai, id_, 'xem')
    try:
        duong = _kho(request).mo(phien.get(M.Tep, bc.tep_id).sha256)
    except KhongCoTep:
        raise LoiApi(404, 'chua_co_tep', 'File báo cáo này không còn trong kho tệp của máy chủ — xuất lại báo cáo.') from None
    return FileResponse(duong, media_type=XLSX, filename=bc.ten)


@router.post('/bao-cao/{id_}/ban-giao')
def danh_dau_ban_giao(id_: int, vao: BanGiaoVao, ai: NguoiHienTai = DANG_NHAP, lap: YeuCauLap = KHOA_LAP, phien: Session = PHIEN):
    bc = _bao_cao(phien, ai, id_, 'sua')
    if (cu := dong_bo.lap_lai(phien, ai, lap)) is not None:
        return cu
    ho_so = (bc.kiem or {}).get('ho_so') or {}
    if not ho_so:
        raise LoiApi(422, DU_LIEU_SAI, 'Báo cáo này không có hồ sơ nào trong BIEU 01 nên không có gì để bàn giao.')
    ngay = vao.ngay or date.today()
    n = SS.danh_dau(phien, ai, bc.dia_ban_id, bc.duong_dan, ho_so, ngay, vao.ghi_chu)
    return dong_bo.tra_loi(phien, lap, 200, {'bao_cao': bc.duong_dan, 'ngay': ngay.isoformat(), 'so_ho_so': n})


@router.delete('/bao-cao/{id_}/ban-giao')
def bo_danh_dau_ban_giao(id_: int, ai: NguoiHienTai = DANG_NHAP, lap: YeuCauLap = KHOA_LAP, phien: Session = PHIEN):
    bc = _bao_cao(phien, ai, id_, 'sua')
    if (cu := dong_bo.lap_lai(phien, ai, lap)) is not None:
        return cu
    return dong_bo.tra_loi(phien, lap, 200, {'bao_cao': bc.duong_dan, 'so_ho_so': SS.bo_danh_dau(phien, ai, bc.dia_ban_id, bc.duong_dan)})
