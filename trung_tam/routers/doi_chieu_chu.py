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
from trung_tam.csdl import SESSION
from trung_tam.dong_bo import REPLAY_LOCK, ReplayRequest
from trung_tam.loi import NOT_FOUND, ApiError
from trung_tam.xac_thuc import SIGN_IN, CurrentUser, check_permission

router = APIRouter(prefix='/api/v1/dia-ban/{id_}/nhap-don/doi-chieu-chu')
NO_STORE_HEADERS = {'Cache-Control': 'private, no-store'}
RowId = Annotated[str, StringConstraints(max_length=200)]


class RowIdsRequest(BaseModel):
    ids: list[RowId] = Field(..., min_length=1, max_length=5000)


def _require_locality(session, actor, id_):
    if session.get(M.Locality, id_) is None:
        raise ApiError(404, NOT_FOUND, 'Không có địa bàn này.')
    check_permission(session, actor, id_, 'sua')


@router.get('')
def owner_comparison_table(id_: int, actor: CurrentUser = SIGN_IN, session: Session = SESSION):
    _require_locality(session, actor, id_)
    return JSONResponse(chu_don.to_table(session, id_, actor), headers=NO_STORE_HEADERS)


@router.post('/dung-ten-don')
def use_form_owner_name(id_: int, payload: RowIdsRequest, actor: CurrentUser = SIGN_IN, session: Session = SESSION, replay: ReplayRequest = REPLAY_LOCK):
    _require_locality(session, actor, id_)
    if (cached := dong_bo.replay(session, actor, replay)) is not None:
        return cached
    return dong_bo.reply(session, replay, 200, chu_don.build_form_name(session, actor, id_, payload.ids))


@router.post('/giu-nguyen')
def keep_current_owner_name(id_: int, payload: RowIdsRequest, actor: CurrentUser = SIGN_IN, session: Session = SESSION, replay: ReplayRequest = REPLAY_LOCK):
    _require_locality(session, actor, id_)
    if (cached := dong_bo.replay(session, actor, replay)) is not None:
        return cached
    return dong_bo.reply(session, replay, 200, chu_don.keep_original(session, actor, id_, payload.ids))
