"""GET /api/v1/suc-khoe — máy chủ sống không, tới được CSDL không, CSDL đang ở bản cấu trúc nào (sqlx). Không cần đăng nhập."""

from fastapi import APIRouter
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from starlette.requests import Request

from trung_tam.loi import CSDL_LOI, LoiApi

#: Bản migration sqlx cao nhất đã chạy thành công, dạng "sqlx-NNNN" (chưa chạy migration nào thì NULL) — cùng câu với CAU của
#: rust/crates/may_chu/src/tuyen/suc_khoe.rs.
CAU_BAN = "SELECT 'sqlx-' || lpad(max(version)::text, 4, '0') AS ban_csdl FROM _sqlx_migrations WHERE success"

router = APIRouter()


@router.get('/api/v1/suc-khoe')
def suc_khoe(request: Request):
    # phiên riêng, không qua PHIEN: cổng của phiên CSDL đang đầy (csdl.Cong) thì tự kiểm / cap_nhat.sh vẫn nhận được trả lời
    try:
        with request.app.state.nha_may_phien() as phien:
            ban = phien.execute(text(CAU_BAN)).scalar()
    except SQLAlchemyError:
        raise LoiApi(503, CSDL_LOI, 'Máy chủ chưa tới được cơ sở dữ liệu, hoặc cơ sở dữ liệu chưa tạo bảng.') from None
    return {'ok': True, 'ban_csdl': ban}
