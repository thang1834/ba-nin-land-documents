//! routers/web.py: hai tuyến không đăng nhập, không chạm CSDL.

use serde_json::json;

use super::YeuCau;
use crate::loi_api::{Kq, Loi};

pub async fn ban(yc: &YeuCau<'_>) -> Kq<Vec<u8>> {
    ra(&json!({"ban_web": yc.app.ban_web.ma()}))
}

pub async fn cau_hinh(yc: &YeuCau<'_>) -> Kq<Vec<u8>> {
    ra(&json!({"google_client_id": yc.app.cau_hinh.google_web_client_id}))
}

fn ra(v: &serde_json::Value) -> Kq<Vec<u8>> {
    serde_json::to_vec(v).map_err(|_| Loi::Nhuong("không viết được JSON"))
}
