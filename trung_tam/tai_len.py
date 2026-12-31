"""Nhận thân multipart của tuyến tải tệp SAU khi kiểm quyền (BM-11, 28/11/2026 — docs/bao-mat-luu-tru.md mục 6).

FastAPI đọc hết form (tham số File / Form của hàm tuyến) TRƯỚC mọi dependency, kể cả xác thực: ai gửi header Authorization (đúng hay
sai) cũng bắt máy chủ nhận và ghi ra đĩa tới bao_mat.TRAN_THAN rồi mới bị 401 / 403. Tuyến nhận tệp vì vậy không khai File / Form:
dependency xác thực chạy trước (không cần thân), hàm tuyến kiểm quyền địa bàn / đối tượng, trả kết nối CSDL (csdl.nha — điện thoại mạng
chậm gửi 25 MB không giữ kết nối), rồi mới `async with nhan(request, model) as values:` — đọc form như FastAPI: cùng trần của Starlette,
multipart hỏng → 400 `du_lieu_sai`, trường thiếu / sai kiểu → 422 cùng câu + `truong` như loi._du_lieu_sai; ra khỏi khối thì đóng tệp tạm.
model: lớp con của Form, khai trường theo thứ tự tham số cũ; trường tệp kiểu UploadFile (list[UploadFile] khi nhận nhiều tệp).

Thân thô một tệp (PUT tep/{sha256}, tep-excel, chia-gop/nap — #1029): `than_tam` ghi theo khúc ra tệp tạm, đếm byte thực và băm
trong lúc nhận, vượt trần của tuyến thì dừng ngay (không gom cả thân 30–300 MB vào RAM như `request.body()`); ra khỏi khối thì xóa
tệp tạm. Trần đồng thời SO_THAN_LON của bao_mat vẫn giữ nguyên ở lớp ngoài."""

import hashlib
import tempfile
from contextlib import asynccontextmanager
from pathlib import Path
from typing import get_origin

from fastapi.exceptions import RequestValidationError
from pydantic import BaseModel, ConfigDict, ValidationError
from starlette.exceptions import HTTPException


class Form(BaseModel):
    model_config = ConfigDict(arbitrary_types_allowed=True)


def _validate(form, model):
    """FormData → model. Như FastAPI (_get_multidict_value): trường một giá trị lấy giá trị cuối, chuỗi rỗng coi như không gửi; trường
    danh sách lấy mọi giá trị. Lỗi → RequestValidationError vị trí ('body', tên trường, …)."""
    values = {}
    for name, field in model.model_fields.items():
        if get_origin(field.annotation) is list:
            value = form.getlist(name)
            if value:
                values[name] = value
        else:
            value = form.get(name)
            if value is not None and value != '':
                values[name] = value
    try:
        return model.model_validate(values)
    except ValidationError as error:
        raise RequestValidationError([{**item, 'loc': ('body', *item['loc'])} for item in error.errors()]) from None


@asynccontextmanager
async def receive(request, model):
    """Đọc form của yêu cầu (gọi SAU khi đã kiểm quyền) → model đã kiểm; ra khỏi khối thì đóng các tệp tạm của form."""
    try:
        form = await request.form()
    except HTTPException:
        raise
    except Exception:  # noqa: BLE001 — như FastAPI: thân form đọc không được → 400
        raise HTTPException(400, 'There was an error parsing the body') from None
    try:
        yield _validate(form, model)
    finally:
        await form.close()


def chunks(path):
    """Đọc một tệp theo khúc 1 MiB — đưa thẳng vào FileStore.receive_file(sha, cac_khuc(f)) không gom cả tệp vào RAM."""
    with open(path, 'rb') as stream:
        while chunk := stream.read(1024 * 1024):
            yield chunk


@asynccontextmanager
async def temp_body(request, limit, too_large, suffix=''):
    """Thân thô của yêu cầu → (đường dẫn tệp tạm, số byte, sha256) ghi theo khúc (#1029).

    Đếm byte thực khi nhận (kể cả chunked không Content-Length): vượt `limit` → ném `too_large` (ApiError 413 của tuyến) ngay
    giữa chừng, không đọc/ghi tiếp. Ngắt giữa chừng / lỗi ghi → tệp tạm vẫn bị xóa ở finally. `suffix` cho tuyến cần đuôi
    tệp thật (vd '.xlsx' để openpyxl mở thẳng tệp tạm)."""
    handle = tempfile.NamedTemporaryFile(prefix='banin_than_', suffix=suffix, delete=False)
    path = Path(handle.name)
    try:
        size, digest = 0, hashlib.sha256()
        with handle:
            async for chunk in request.stream():
                size += len(chunk)
                if size > limit:
                    raise too_large
                digest.update(chunk)
                handle.write(chunk)
        yield path, size, digest.hexdigest()
    finally:
        path.unlink(missing_ok=True)
