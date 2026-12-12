//! routers/suc_khoe.py — máy chủ sống không, tới được CSDL không, CSDL đang ở bản cấu trúc nào (sqlx). Không cần đăng nhập.

use serde::Serialize;
use sqlx::Row;

use super::YeuCau;
use crate::loi_api::{Kq, Loi};

/// Câu của routers/suc_khoe.py (CAU_BAN): bản migration sqlx cao nhất đã chạy thành công, dạng "sqlx-NNNN"
/// (chưa chạy migration nào thì NULL).
const CAU: &str = "SELECT 'sqlx-' || lpad(max(version)::text, 4, '0') AS ban_csdl FROM _sqlx_migrations WHERE success";

#[derive(Serialize)]
struct Ra {
    ok: bool,
    ban_csdl: Option<String>,
}

/// GET /api/v1/suc-khoe — không đăng nhập, không qua cổng phiên CSDL của bản Python (như bản Python dùng phiên riêng):
/// lấy một kết nối khỏi bể của cửa. CSDL lỗi (không tới được, chưa có bảng) thì nhường Python — nó trả 503 như trước.
pub async fn suc_khoe(yc: &YeuCau<'_>) -> Kq<Vec<u8>> {
    let mut kn = crate::csdl::lay(&yc.app.be, &yc.app.so_do).await?;
    let ban: Option<String> = sqlx::query(CAU).fetch_one(&mut *kn).await?.try_get("ban_csdl")?;
    serde_json::to_vec(&Ra { ok: true, ban_csdl: ban }).map_err(|_| Loi::Nhuong("không viết được JSON"))
}
