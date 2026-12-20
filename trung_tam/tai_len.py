"""Nhận thân multipart của tuyến tải tệp SAU khi kiểm quyền (BM-11, 28/11/2026 — docs/bao-mat-luu-tru.md mục 6).

FastAPI đọc hết form (tham số File / Form của hàm tuyến) TRƯỚC mọi dependency, kể cả xác thực: ai gửi header Authorization (đúng hay
sai) cũng bắt máy chủ nhận và ghi ra đĩa tới bao_mat.TRAN_THAN rồi mới bị 401 / 403. Tuyến nhận tệp vì vậy không khai File / Form:
dependency xác thực chạy trước (không cần thân), hàm tuyến kiểm quyền địa bàn / đối tượng, trả kết nối CSDL (csdl.nha — điện thoại mạng
chậm gửi 25 MB không giữ kết nối), rồi mới `async with nhan(request, Mau) as vao:` — đọc form như FastAPI: cùng trần của Starlette,
multipart hỏng → 400 `du_lieu_sai`, trường thiếu / sai kiểu → 422 cùng câu + `truong` như loi._du_lieu_sai; ra khỏi khối thì đóng tệp tạm.
Mau: lớp con của Form, khai trường theo thứ tự tham số cũ; trường tệp kiểu UploadFile (list[UploadFile] khi nhận nhiều tệp).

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


def cac_khuc(duong):
    """Đọc một tệp theo khúc 1 MiB — đưa thẳng vào KhoTep.nhan(sha, cac_khuc(f)) không gom cả tệp vào RAM."""
    with open(duong, 'rb') as f:
        while khuc := f.read(1024 * 1024):
            yield khuc


@asynccontextmanager
async def than_tam(request, tran, loi_qua_lon, hau_to=''):
    """Thân thô của yêu cầu → (đường dẫn tệp tạm, số byte, sha256) ghi theo khúc (#1029).

    Đếm byte thực khi nhận (kể cả chunked không Content-Length): vượt `tran` → ném `loi_qua_lon` (LoiApi 413 của tuyến) ngay
    giữa chừng, không đọc/ghi tiếp. Ngắt giữa chừng / lỗi ghi → tệp tạm vẫn bị xóa ở finally. `hau_to` cho tuyến cần đuôi
    tệp thật (vd '.xlsx' để openpyxl mở thẳng tệp tạm)."""
    fd = tempfile.NamedTemporaryFile(prefix='banin_than_', suffix=hau_to, delete=False)
    duong = Path(fd.name)
    try:
        co, bam = 0, hashlib.sha256()
        with fd:
            async for khuc in request.stream():
                co += len(khuc)
                if co > tran:
                    raise loi_qua_lon
                bam.update(khuc)
                fd.write(khuc)
        yield duong, co, bam.hexdigest()
    finally:
        duong.unlink(missing_ok=True)
