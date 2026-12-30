"""GET /api/v1/suc-khoe — máy chủ sống không, tới được CSDL không. Không cần đăng nhập.

`ban_csdl` (bản cấu trúc CSDL, sqlx-NNNN) chỉ trả cho yêu cầu nội bộ (#1034: không lộ phiên bản ra
Internet): cap_nhat.sh/van_hanh gọi thẳng 127.0.0.1 không qua Caddy nên không có X-Forwarded-For;
yêu cầu từ Internet qua Caddy luôn có X-Forwarded-For mà phần tử cuối là IP thật của máy khách
(Caddy ghi thêm, khách giả phần trước cũng không đổi được phần cuối — bao_mat.ip_that). Phần tử
cuối là loopback (tự kiểm qua tên miền từ chính máy chủ) vẫn thấy ban_csdl. Bản Rust
rust/crates/may_chu/src/tuyen/suc_khoe.rs xét cùng quy tắc trên header."""

from fastapi import APIRouter
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from starlette.requests import Request

from trung_tam.loi import DB_ERROR, ApiError

#: Bản migration sqlx cao nhất đã chạy thành công, dạng "sqlx-NNNN" (chưa chạy migration nào thì NULL) — cùng câu với CAU của
#: rust/crates/may_chu/src/tuyen/suc_khoe.rs.
VERSION_QUERY = "SELECT 'sqlx-' || lpad(max(version)::text, 4, '0') AS ban_csdl FROM _sqlx_migrations WHERE success"

#: IP loopback được thấy ban_csdl khi đi qua proxy (phần tử cuối X-Forwarded-For).
LOOPBACK = frozenset({'127.0.0.1', '::1'})

router = APIRouter()


def _is_internal(x_forwarded_for: str) -> bool:
    """Không qua proxy (không X-Forwarded-For: gọi thẳng cổng nội bộ) hoặc proxy ghi IP khách là loopback."""
    last = x_forwarded_for.rsplit(',', 1)[-1].strip()
    return not last or last in LOOPBACK


@router.get('/api/v1/suc-khoe')
def suc_khoe(request: Request):
    # phiên riêng, không qua PHIEN: cổng của phiên CSDL đang đầy (csdl.Gate) thì tự kiểm / cap_nhat.sh vẫn nhận được trả lời
    try:
        with request.app.state.session_factory() as session:
            version = session.execute(text(VERSION_QUERY)).scalar()
    except SQLAlchemyError:
        raise ApiError(503, DB_ERROR, 'Máy chủ chưa tới được cơ sở dữ liệu, hoặc cơ sở dữ liệu chưa tạo bảng.') from None
    if not _is_internal(request.headers.get('x-forwarded-for', '')):
        return {'ok': True}
    return {'ok': True, 'ban_csdl': version}
