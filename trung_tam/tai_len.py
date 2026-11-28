"""Nhận thân multipart của tuyến tải tệp SAU khi kiểm quyền (BM-11, 28/11/2026 — docs/bao-mat-luu-tru.md mục 6).

FastAPI đọc hết form (tham số File / Form của hàm tuyến) TRƯỚC mọi dependency, kể cả xác thực: ai gửi header Authorization (đúng hay
sai) cũng bắt máy chủ nhận và ghi ra đĩa tới bao_mat.TRAN_THAN rồi mới bị 401 / 403. Tuyến nhận tệp vì vậy không khai File / Form:
dependency xác thực chạy trước (không cần thân), hàm tuyến kiểm quyền địa bàn / đối tượng, trả kết nối CSDL (csdl.nha — điện thoại mạng
chậm gửi 25 MB không giữ kết nối), rồi mới `async with nhan(request, Mau) as vao:` — đọc form như FastAPI: cùng trần của Starlette,
multipart hỏng → 400 `du_lieu_sai`, trường thiếu / sai kiểu → 422 cùng câu + `truong` như loi._du_lieu_sai; ra khỏi khối thì đóng tệp tạm.
Mau: lớp con của Form, khai trường theo thứ tự tham số cũ; trường tệp kiểu UploadFile (list[UploadFile] khi nhận nhiều tệp)."""

from contextlib import asynccontextmanager
from typing import get_origin

from fastapi.exceptions import RequestValidationError
from pydantic import BaseModel, ConfigDict, ValidationError
from starlette.exceptions import HTTPException


class Form(BaseModel):
    model_config = ConfigDict(arbitrary_types_allowed=True)


def _kiem(form, Mau):
    """FormData → Mau. Như FastAPI (_get_multidict_value): trường một giá trị lấy giá trị cuối, chuỗi rỗng coi như không gửi; trường
    danh sách lấy mọi giá trị. Lỗi → RequestValidationError vị trí ('body', tên trường, …)."""
    vao = {}
    for ten, truong in Mau.model_fields.items():
        if get_origin(truong.annotation) is list:
            v = form.getlist(ten)
            if v:
                vao[ten] = v
        else:
            v = form.get(ten)
            if v is not None and v != '':
                vao[ten] = v
    try:
        return Mau.model_validate(vao)
    except ValidationError as e:
        raise RequestValidationError([{**x, 'loc': ('body', *x['loc'])} for x in e.errors()]) from None


@asynccontextmanager
async def nhan(request, Mau):
    """Đọc form của yêu cầu (gọi SAU khi đã kiểm quyền) → Mau đã kiểm; ra khỏi khối thì đóng các tệp tạm của form."""
    try:
        form = await request.form()
    except HTTPException:
        raise
    except Exception:  # noqa: BLE001 — như FastAPI: thân form đọc không được → 400
        raise HTTPException(400, 'There was an error parsing the body') from None
    try:
        yield _kiem(form, Mau)
    finally:
        await form.close()
