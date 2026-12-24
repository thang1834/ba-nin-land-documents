//! routers/suc_khoe.py — máy chủ sống không, tới được CSDL không, CSDL đang ở bản cấu trúc nào (sqlx). Không cần đăng nhập.

use serde::Serialize;
use sqlx::Row;

use super::YeuCau;
use crate::loi_api::{Kq, Loi};

/// Câu của routers/suc_khoe.py (VERSION_QUERY): bản migration sqlx cao nhất đã chạy thành công, dạng "sqlx-NNNN"
/// (chưa chạy migration nào thì NULL).
const CAU: &str = "SELECT 'sqlx-' || lpad(max(version)::text, 4, '0') AS ban_csdl FROM _sqlx_migrations WHERE success";

#[derive(Serialize)]
struct Ra {
    ok: bool,
    /// #1034: yêu cầu qua proxy từ ngoài (X-Forwarded-For phần tử cuối không phải loopback) không
    /// thấy ban_csdl — bỏ hẳn khóa như bản Python; nội bộ vẫn có khóa (null khi chưa migration nào).
    #[serde(skip_serializing_if = "Option::is_none", default)]
    ban_csdl: Option<Option<String>>,
}

/// routers/suc_khoe.py `_is_internal`: không X-Forwarded-For (gọi thẳng cổng nội bộ, cap_nhat.sh) hoặc
/// phần tử cuối (Caddy ghi IP khách thật) là loopback thì nội bộ.
fn noi_bo(dau: &hyper::http::request::Parts) -> bool {
    let xff = dau.headers.get("x-forwarded-for").and_then(|v| v.to_str().ok()).unwrap_or("");
    let cuoi = xff.rsplit(',').next().unwrap_or("").trim();
    cuoi.is_empty() || cuoi == "127.0.0.1" || cuoi == "::1"
}

/// GET /api/v1/suc-khoe — không đăng nhập, không qua cổng phiên CSDL của bản Python (như bản Python dùng phiên riêng):
/// lấy một kết nối khỏi bể của cửa. CSDL lỗi (không tới được, chưa có bảng) thì nhường Python — nó trả 503 như trước.
pub async fn suc_khoe(yc: &YeuCau<'_>) -> Kq<Vec<u8>> {
    let mut kn = crate::csdl::lay(&yc.app.be, &yc.app.so_do).await?;
    let ban: Option<String> = sqlx::query(CAU).fetch_one(&mut *kn).await?.try_get("ban_csdl")?;
    serde_json::to_vec(&Ra {
        ok: true,
        ban_csdl: noi_bo(yc.dau).then_some(ban),
    })
    .map_err(|_| Loi::Nhuong("không viết được JSON"))
}
