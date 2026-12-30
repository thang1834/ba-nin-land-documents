"""Bảng "Đối chiếu chủ" của trang Nhập đơn đăng ký trên máy chủ trung tâm (17/11/2026 — bản web; phần không dính FastAPI ở
trung_tam/chu_don.py, quy tắc so tên ở ui/core/doi_chieu_chu.py): họ tên trên các đơn đã lưu khác cột Thông tin chủ của danh sách phân
loại (Bước 1 + quy chủ trên máy chủ). CÙNG KHUÔN với /api/nhap-don/doi-chieu-chu của 8501 (ui/api/routers/nhap_don_doi_chieu.py) để hộp
Đối chiếu chủ của trang dùng một màn hình.

GET  /api/v1/dia-ban/{id}/nhap-don/doi-chieu-chu                quyền sửa — {dong, dem, da_giu, kieu}
POST /api/v1/dia-ban/{id}/nhap-don/doi-chieu-chu/dung-ten-don   quyền sửa — {ids}: ghi tên trên đơn vào ô Thông tin chủ (một dòng hoặc áp
                                                                hàng loạt) → {so_thua, bo_qua}; hai tên cho một thửa → 422
POST /api/v1/dia-ban/{id}/nhap-don/doi-chieu-chu/giu-nguyen     quyền sửa — {ids}: ẩn dòng tới khi một trong hai tên đổi → {row_count, bo_qua}

Ghi qua ban_do.ghi_quy_chu_sua (bảng quy_chu_sua — nhật ký, sự kiện 'quy_chu'); hai tuyến ghi nhận Idempotency-Key. Họ tên là dữ liệu cá
nhân: trả lời no-store, không ghi log."""

from typing import Annotated

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy.orm import Session

from trung_tam import chu_don, dong_bo
from trung_tam import mo_hinh as M
from trung_tam.csdl import PHIEN
from trung_tam.dong_bo import KHOA_LAP, YeuCauLap
from trung_tam.loi import KHONG_CO, LoiApi
from trung_tam.xac_thuc import DANG_NHAP, NguoiHienTai, kiem_quyen

router = APIRouter(prefix='/api/v1/dia-ban/{id_}/nhap-don/doi-chieu-chu')
NO_STORE_HEADERS = {'Cache-Control': 'private, no-store'}
RowId = Annotated[str, StringConstraints(max_length=200)]


class RowIdsRequest(BaseModel):
    ids: list[RowId] = Field(..., min_length=1, max_length=5000)


def _require_locality(session, actor, id_):
    if session.get(M.DiaBan, id_) is None:
        raise LoiApi(404, KHONG_CO, 'Không có địa bàn này.')
    kiem_quyen(session, actor, id_, 'sua')


@router.get('')
def owner_comparison_table(id_: int, actor: NguoiHienTai = DANG_NHAP, session: Session = PHIEN):
    _require_locality(session, actor, id_)
    return JSONResponse(chu_don.ra_bang(session, id_, actor), headers=NO_STORE_HEADERS)


@router.post('/dung-ten-don')
def use_form_owner_name(id_: int, payload: RowIdsRequest, actor: NguoiHienTai = DANG_NHAP, session: Session = PHIEN, replay: YeuCauLap = KHOA_LAP):
    _require_locality(session, actor, id_)
    if (cached := dong_bo.lap_lai(session, actor, replay)) is not None:
        return cached
    return dong_bo.tra_loi(session, replay, 200, chu_don.dung_ten_don(session, actor, id_, payload.ids))


@router.post('/giu-nguyen')
def keep_current_owner_name(id_: int, payload: RowIdsRequest, actor: NguoiHienTai = DANG_NHAP, session: Session = PHIEN, replay: YeuCauLap = KHOA_LAP):
    _require_locality(session, actor, id_)
    if (cached := dong_bo.lap_lai(session, actor, replay)) is not None:
        return cached
    return dong_bo.tra_loi(session, replay, 200, chu_don.giu_nguyen(session, actor, id_, payload.ids))
