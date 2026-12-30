"""Hai sổ của địa bàn (trung_tam/so_sach.py): danh sách đã làm (Biểu 1) và sổ bàn giao báo cáo Bước 5.

GET    /api/v1/dia-ban/{id}/da-lam                quyền xem — đã nhập chưa, tên file, sheet, số mã GCN / số thửa / số dòng, lúc nhập
PUT    /api/v1/dia-ban/{id}/da-lam                quyền sửa — {tep, sheet?}: file Excel dau_vao/excel/<tên> trong cây tệp của địa bàn thành
                                                  danh sách đã làm (ô Tổng hợp thửa đã xử lý của bản web — thay cả danh sách) → {ten, sheet,
                                                  row_count, so_ma, so_thua}; không đọc được file → 422, không ghi
GET    /api/v1/dia-ban/{id}/ban-giao              quyền xem — các báo cáo đã bàn giao (mới nhất trước) + số hồ sơ đã bàn giao
GET    /api/v1/dia-ban/{id}/ban-giao/ho-so        quyền xem — dòng sổ (mọi dòng, hoặc ?bao_cao=<tên> của một báo cáo)
POST   /api/v1/dia-ban/{id}/ban-giao              quyền sửa — đánh dấu một báo cáo đã bàn giao: {bao_cao, ngay?, ghi_chu?, ho_so: {mã:
                                                  {phien?, thon?, dong?, dau?}}}; báo cáo đã đánh dấu thì thay
DELETE /api/v1/dia-ban/{id}/ban-giao?bao_cao=…    quyền sửa — bỏ đánh dấu (xóa các dòng của báo cáo đó; bản cũ còn trong nhật ký)

Danh sách đã làm còn nhập được bằng lệnh quản trị (nhap-da-lam) và lệnh đẩy của máy quản trị (day_len). `ho_so` của lệnh đánh dấu là mục "ho_so" trong <tên báo cáo>_kiem.json
Bước 5 ghi — app gửi kèm cho tới khi báo cáo cũng nằm trên máy chủ. Ghi sổ của một địa bàn đi lần lượt (khóa tư vấn theo địa bàn)."""

from datetime import date, datetime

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


def _require_access(session, user, locality_id, permission):
    if session.get(M.DiaBan, locality_id) is None:
        raise LoiApi(404, KHONG_CO, 'Không có địa bàn này.')
    kiem_quyen(session, user, locality_id, permission)


@router.get('/dia-ban/{id_}/da-lam')
def da_lam(id_: int, user: NguoiHienTai = DANG_NHAP, session: Session = PHIEN):
    _require_access(session, user, id_, 'xem')
    done_list, source = SS.doc_da_lam(session, id_)
    if done_list is None:
        return {'co': False, 'ten': '', 'sheet': '', 'so_ma': 0, 'so_thua': 0, 'so_dong': 0, 'luc': None}
    return {'co': True, 'ten': source.ten, 'sheet': source.sheet, 'so_ma': len(done_list.ma), 'so_thua': len(done_list.sheet_parcel), 'so_dong': source.row_count,
            'luc': source.tao_luc.isoformat(timespec='seconds')}


class DaLamTuTep(BaseModel):
    tep: str = Field(min_length=1, max_length=600)
    sheet: str = Field(default='', max_length=100)


@router.put('/dia-ban/{id_}/da-lam')
def luu_da_lam(id_: int, payload: DaLamTuTep, request: Request, user: NguoiHienTai = DANG_NHAP, session: Session = PHIEN):
    """Ô Tổng hợp thửa đã xử lý của bản web: lưu file Excel đã tải lên làm danh sách đã làm của địa bàn (so_sach.luu_da_lam_tu_tep).
    Bản Rust: rust/crates/may_chu/src/tuyen_ghi/da_lam_tep.rs (đổi ở đây thì đổi ở đó)."""
    _require_access(session, user, id_, 'sua')
    store = request.app.state.kho_tep
    if store is None:
        raise LoiApi(503, 'chua_co_kho_tep', 'Máy chủ chưa đặt thư mục kho tệp — đặt TRUNG_TAM_KHO_TEP.')
    return SS.luu_da_lam_tu_tep(session, store, user, session.get(M.DiaBan, id_), payload.tep, payload.sheet)


@router.get('/dia-ban/{id_}/ban-giao')
def ban_giao(id_: int, user: NguoiHienTai = DANG_NHAP, session: Session = PHIEN):
    _require_access(session, user, id_, 'xem')
    _, handover, _ = SS.loi()
    rows = [SS.dong_so(row) for row in SS.doc_so(session, id_)]
    reports = [{'bao_cao': name, **details} for name, details in handover.report_summaries(rows).items()]
    return {'bao_cao': sorted(reports, key=lambda report: (report['luc'], report['bao_cao']), reverse=True), 'so_ho_so': len(handover.latest_by_record(rows))}


@router.get('/dia-ban/{id_}/ban-giao/ho-so')
def ho_so_ban_giao(id_: int, bao_cao: str | None = None, user: NguoiHienTai = DANG_NHAP, session: Session = PHIEN):
    _require_access(session, user, id_, 'xem')
    return [{**SS.dong_so(row), 'nguoi_dung_id': row.nguoi_dung_id} for row in SS.doc_so(session, id_, bao_cao)]


@router.post('/dia-ban/{id_}/ban-giao')
def danh_dau(id_: int, payload: DanhDauVao, user: NguoiHienTai = DANG_NHAP, replay: YeuCauLap = KHOA_LAP, session: Session = PHIEN):
    _require_access(session, user, id_, 'sua')
    if (cached := dong_bo.lap_lai(session, user, replay)) is not None:
        return cached
    if any(not code.strip() or len(code) > 250 for code in payload.ho_so):
        raise LoiApi(422, DU_LIEU_SAI, 'Mã hồ sơ trong danh sách bàn giao phải có 1–250 ký tự.', truong='ho_so')
    day = payload.ngay or datetime.now(SS.GIO_VN).date()  # ngày Việt Nam, không theo múi giờ máy chủ (#761)
    count = SS.danh_dau(session, user, id_, payload.bao_cao, {code: entry.model_dump() for code, entry in payload.ho_so.items()}, day, payload.ghi_chu)
    return dong_bo.tra_loi(session, replay, 200, {'bao_cao': payload.bao_cao, 'ngay': day.isoformat(), 'so_ho_so': count})


@router.delete('/dia-ban/{id_}/ban-giao')
def bo_danh_dau(id_: int, bao_cao: str, user: NguoiHienTai = DANG_NHAP, replay: YeuCauLap = KHOA_LAP, session: Session = PHIEN):
    _require_access(session, user, id_, 'sua')
    if (cached := dong_bo.lap_lai(session, user, replay)) is not None:
        return cached
    return dong_bo.tra_loi(session, replay, 200, {'bao_cao': bao_cao, 'so_ho_so': SS.bo_danh_dau(session, user, id_, bao_cao)})
