"""Hai sổ của địa bàn (trung_tam/so_sach.py): danh sách đã làm (Biểu 1) và sổ bàn giao báo cáo Bước 5.

GET    /api/v1/dia-ban/{id}/da-lam                quyền xem — đã nhập chưa, tên file, sheet, số mã GCN / số thửa / số dòng, lúc nhập
PUT    /api/v1/dia-ban/{id}/da-lam                quyền sửa — {tep, sheet?}: file Excel dau_vao/excel/<tên> trong cây tệp của địa bàn thành
                                                  danh sách đã làm (ô Tổng hợp thửa đã xử lý của bản web — thay cả danh sách) → {ten, sheet,
                                                  so_dong, so_ma, so_thua}; không đọc được file → 422, không ghi
GET    /api/v1/dia-ban/{id}/ban-giao              quyền xem — các báo cáo đã bàn giao (mới nhất trước) + số hồ sơ đã bàn giao
GET    /api/v1/dia-ban/{id}/ban-giao/ho-so        quyền xem — dòng sổ (mọi dòng, hoặc ?bao_cao=<tên> của một báo cáo)
POST   /api/v1/dia-ban/{id}/ban-giao              quyền sửa — đánh dấu một báo cáo đã bàn giao: {bao_cao, ngay?, ghi_chu?, ho_so: {mã:
                                                  {phien?, thon?, dong?, dau?}}}; báo cáo đã đánh dấu thì thay
DELETE /api/v1/dia-ban/{id}/ban-giao?bao_cao=…    quyền sửa — bỏ đánh dấu (xóa các dòng của báo cáo đó; bản cũ còn trong nhật ký)

Danh sách đã làm còn nhập được bằng lệnh quản trị (nhap-da-lam) và lệnh đẩy của máy quản trị (day_len). `ho_so` của lệnh đánh dấu là mục "ho_so" trong <tên báo cáo>_kiem.json
Bước 5 ghi — app gửi kèm cho tới khi báo cáo cũng nằm trên máy chủ. Ghi sổ của một địa bàn đi lần lượt (khóa tư vấn theo địa bàn)."""

from datetime import date

from fastapi import APIRouter
from starlette.requests import Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from trung_tam import dong_bo
from trung_tam import mo_hinh as M
from trung_tam import so_sach as SS
from trung_tam.csdl import PHIEN
from trung_tam.dong_bo import KHOA_LAP, YeuCauLap
from trung_tam.loi import DU_LIEU_SAI, KHONG_CO, LoiApi
from trung_tam.xac_thuc import DANG_NHAP, NguoiHienTai, kiem_quyen

router = APIRouter(prefix='/api/v1')


class HoSoBanGiao(BaseModel):
    phien: str = Field(default='', max_length=120)
    thon: str = Field(default='', max_length=200)
    dong: int | None = Field(default=None, ge=0)
    dau: str = Field(default='', max_length=40)


class DanhDauVao(BaseModel):
    bao_cao: str = Field(min_length=1, max_length=500)
    ngay: date | None = None
    ghi_chu: str = Field(default='', max_length=1000)
    ho_so: dict[str, HoSoBanGiao] = Field(min_length=1)


def _quyen(phien, ai, id_, can):
    if phien.get(M.DiaBan, id_) is None:
        raise LoiApi(404, KHONG_CO, 'Không có địa bàn này.')
    kiem_quyen(phien, ai, id_, can)


@router.get('/dia-ban/{id_}/da-lam')
def da_lam(id_: int, ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN):
    _quyen(phien, ai, id_, 'xem')
    dl, ng = SS.doc_da_lam(phien, id_)
    if dl is None:
        return {'co': False, 'ten': '', 'sheet': '', 'so_ma': 0, 'so_thua': 0, 'so_dong': 0, 'luc': None}
    return {'co': True, 'ten': ng.ten, 'sheet': ng.sheet, 'so_ma': len(dl.ma), 'so_thua': len(dl.to_thua), 'so_dong': ng.so_dong,
            'luc': ng.tao_luc.isoformat(timespec='seconds')}


class DaLamTuTep(BaseModel):
    tep: str = Field(min_length=1, max_length=600)
    sheet: str = Field(default='', max_length=100)


@router.put('/dia-ban/{id_}/da-lam')
def luu_da_lam(id_: int, vao: DaLamTuTep, request: Request, ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN):
    """Ô Tổng hợp thửa đã xử lý của bản web: lưu file Excel đã tải lên làm danh sách đã làm của địa bàn (so_sach.luu_da_lam_tu_tep).
    Bản Rust: rust/crates/may_chu/src/tuyen_ghi/da_lam_tep.rs (đổi ở đây thì đổi ở đó)."""
    _quyen(phien, ai, id_, 'sua')
    kho = request.app.state.kho_tep
    if kho is None:
        raise LoiApi(503, 'chua_co_kho_tep', 'Máy chủ chưa đặt thư mục kho tệp — đặt TRUNG_TAM_KHO_TEP.')
    return SS.luu_da_lam_tu_tep(phien, kho, ai, phien.get(M.DiaBan, id_), vao.tep, vao.sheet)


@router.get('/dia-ban/{id_}/ban-giao')
def ban_giao(id_: int, ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN):
    _quyen(phien, ai, id_, 'xem')
    _, bg, _ = SS.loi()
    dong = [SS.dong_so(b) for b in SS.doc_so(phien, id_)]
    bao_cao = [{'bao_cao': ten, **x} for ten, x in bg.cac_bao_cao(dong).items()]
    return {'bao_cao': sorted(bao_cao, key=lambda x: (x['luc'], x['bao_cao']), reverse=True), 'so_ho_so': len(bg.theo_ma(dong))}


@router.get('/dia-ban/{id_}/ban-giao/ho-so')
def ho_so_ban_giao(id_: int, bao_cao: str | None = None, ai: NguoiHienTai = DANG_NHAP, phien: Session = PHIEN):
    _quyen(phien, ai, id_, 'xem')
    return [{**SS.dong_so(b), 'nguoi_dung_id': b.nguoi_dung_id} for b in SS.doc_so(phien, id_, bao_cao)]


@router.post('/dia-ban/{id_}/ban-giao')
def danh_dau(id_: int, vao: DanhDauVao, ai: NguoiHienTai = DANG_NHAP, lap: YeuCauLap = KHOA_LAP, phien: Session = PHIEN):
    _quyen(phien, ai, id_, 'sua')
    if (cu := dong_bo.lap_lai(phien, ai, lap)) is not None:
        return cu
    if any(not ma.strip() or len(ma) > 250 for ma in vao.ho_so):
        raise LoiApi(422, DU_LIEU_SAI, 'Mã hồ sơ trong danh sách bàn giao phải có 1–250 ký tự.', truong='ho_so')
    ngay = vao.ngay or date.today()
    n = SS.danh_dau(phien, ai, id_, vao.bao_cao, {ma: h.model_dump() for ma, h in vao.ho_so.items()}, ngay, vao.ghi_chu)
    return dong_bo.tra_loi(phien, lap, 200, {'bao_cao': vao.bao_cao, 'ngay': ngay.isoformat(), 'so_ho_so': n})


@router.delete('/dia-ban/{id_}/ban-giao')
def bo_danh_dau(id_: int, bao_cao: str, ai: NguoiHienTai = DANG_NHAP, lap: YeuCauLap = KHOA_LAP, phien: Session = PHIEN):
    _quyen(phien, ai, id_, 'sua')
    if (cu := dong_bo.lap_lai(phien, ai, lap)) is not None:
        return cu
    return dong_bo.tra_loi(phien, lap, 200, {'bao_cao': bao_cao, 'so_ho_so': SS.bo_danh_dau(phien, ai, id_, bao_cao)})
