"""Hạn lưu ở trang Quản trị (BM-13, người dùng chốt 29/11/2026) — chỉ quản trị viên; trang hỏi lại hai bước trước khi gửi thu=false.

POST /api/v1/quan-tri/dia-ban/{id}/xoa-ho-so        {ma, ly_do, thu=true} — Xóa theo hồ sơ (dân yêu cầu / nhập nhầm): thu=true chỉ đếm những
                                                    gì của mã (kể cả số dòng nhật ký / lịch sử sẽ bỏ nội dung — không ghi gì); thu=false
                                                    xóa ảnh / PDF trên máy chủ + ẩn danh hàng + một dòng nhật ký "Xóa theo yêu cầu" (ai,
                                                    lúc, lý do) → {dem, cau}. Mã có khóa rỗng (".", "***") → 422; địa bàn có việc OCR chờ /
                                                    đang chạy đụng tới mã → 409 (cả khi xem trước)
POST /api/v1/quan-tri/dia-ban/{id}/xoa-anh-ban-giao {thu=true} — hồ sơ bàn giao xong quá 12 tháng: thu=true → {thang, ho_so: [{ma, tep}],
                                                    bo_qua: {khong_drive | chua_len_drive | dang_ocr: số hồ sơ}}; thu=false xóa tệp (vào
                                                    kho trước lần bàn giao, đã lên Drive) trên máy chủ, giữ hàng → {ho_so, tep_xoa, bo_qua, cau}

Không đụng Drive (bản gốc kho tệp, sao lưu) — câu trả lời nói rõ để quản trị viên xóa tay nếu cần. Chi tiết: trung_tam/xoa_ho_so.py.
Bản Rust: rust/crates/may_chu/src/tuyen_ghi/quan_tri_xoa.rs (02/12/2026) — Xóa ảnh đã bàn giao và phần xem trước của Xóa theo hồ sơ; xóa
thật của Xóa theo hồ sơ (thu=false) cửa nhường bản này."""

from fastapi import APIRouter, BackgroundTasks, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from trung_tam import mo_hinh as M
from trung_tam import xoa_ho_so as XH
from trung_tam.csdl import SESSION
from trung_tam import viec as V
from trung_tam.loi import ALREADY_EXISTS, INVALID_DATA, NOT_FOUND, ApiError
from trung_tam.xac_thuc import ADMIN, CurrentUser

router = APIRouter(prefix='/api/v1/quan-tri')


class DeleteRecordRequest(BaseModel):
    ma: str = Field(min_length=1, max_length=250)
    ly_do: str = Field(min_length=3, max_length=500)
    thu: bool = True


class DeleteDeliveredImagesRequest(BaseModel):
    thu: bool = True


def _require_locality(session, locality_id):
    if session.get(M.Locality, locality_id) is None:
        raise ApiError(404, NOT_FOUND, 'Không có địa bàn này.')


def _after_delete(session, request, background, locality_id, deleted):
    XH.delete_disk(session, background, request.app, locality_id, deleted)


@router.post('/dia-ban/{id_}/xoa-ho-so')
def xoa_ho_so(id_: int, payload: DeleteRecordRequest, request: Request, background: BackgroundTasks, user: CurrentUser = ADMIN, session: Session = SESSION):
    _require_locality(session, id_)
    code = payload.ma.strip()
    if not XH.valid_code(code):
        raise ApiError(422, INVALID_DATA, f'Mã hồ sơ "{code}" không có chữ / số nào — gõ đúng mã.', truong='ma')
    if not payload.thu:
        XH.ocr_lock(session, id_)                           # không ai xếp OCR mới vào giữa lúc kiểm và lúc xóa
    if open_job := XH.open_ocr_job(session, id_, XH._key()(code)):
        raise ApiError(409, ALREADY_EXISTS, f'Địa bàn đang có việc OCR chờ / đang chạy có thể ghi lại hồ sơ "{code}" — chờ xong (hoặc hủy) rồi xóa.',
                     hien_tai=V.job_out(open_job[0]))
    if payload.thu:
        return {'ma': code, 'dem': XH.count(session, XH.find(session, id_, code))}
    counts, deleted = XH.delete_on_request(session, user, id_, code, payload.ly_do.strip())
    if not any(value for value in counts.values()):
        raise ApiError(404, NOT_FOUND, f'Không thấy gì của hồ sơ "{code}" ở địa bàn này.')
    _after_delete(session, request, background, id_, deleted)
    kept_note = f' {counts["tep_giu"]} tệp còn hồ sơ / địa bàn khác dùng nên giữ.' if counts['tep_giu'] else ''
    return {'ma': code, 'dem': counts, 'cau': f'Đã xóa dữ liệu cá nhân của hồ sơ "{code}" trên máy chủ ({counts["tep_xoa"]} tệp).{kept_note} {XH.DRIVE_MESSAGE}'}


@router.post('/dia-ban/{id_}/xoa-anh-ban-giao')
def xoa_anh_ban_giao(id_: int, payload: DeleteDeliveredImagesRequest, request: Request, background: BackgroundTasks, user: CurrentUser = ADMIN,
                     session: Session = SESSION):
    _require_locality(session, id_)
    store = request.app.state.file_store
    if payload.thu:
        return {'thang': XH.HANDOVER_MONTH, **XH.view_handover_image(session, store, id_)}
    summary, deleted = XH.delete_handover_image(session, user, store, id_)
    _after_delete(session, request, background, id_, deleted)
    return {**summary, 'cau': f'Đã xóa {summary["tep_xoa"]} tệp của {summary["ho_so"]} hồ sơ trên máy chủ. {XH.DRIVE_MESSAGE}'}
