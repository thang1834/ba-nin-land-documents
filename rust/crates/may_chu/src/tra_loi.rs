//! Trả lời do cửa tự viết, đủ header mà các lớp của bản Python gắn (ung_dung.py: CORS, bao_mat.LopBaoMat, web.GanMaBanWeb).

use axum::body::Body;
use hyper::header::{self, HeaderMap, HeaderName, HeaderValue};
use hyper::http::request::Parts;
use hyper::{Response, StatusCode};
use serde_json::json;

use crate::UngDung;

const JSON: HeaderValue = HeaderValue::from_static("application/json");
const NOSNIFF: HeaderValue = HeaderValue::from_static("nosniff");
/// Đánh dấu trả lời của bản Rust (bộ so, test, người vận hành xem ai đang trả lời).
pub const HEADER_CUA: HeaderName = HeaderName::from_static("x-banin-cua");
/// bao_mat.COOP / bao_mat.CORP — LopBaoMat gắn vào mọi trả lời của tuyến (setdefault). Python đổi thì test_cua_rust.py báo.
pub const COOP: (HeaderName, HeaderValue) = (
    HeaderName::from_static("cross-origin-opener-policy"),
    HeaderValue::from_static("same-origin-allow-popups"),
);
pub const CORP: (HeaderName, HeaderValue) = (
    HeaderName::from_static("cross-origin-resource-policy"),
    HeaderValue::from_static("same-origin"),
);

/// Trả lời của một tuyến Rust.
pub fn cua_tuyen(app: &UngDung, dau: &Parts, status: StatusCode, than: Vec<u8>) -> Response<Body> {
    let mut tl = tho(app, &dau.headers, status, than);
    let h = tl.headers_mut();
    h.insert(header::REFERRER_POLICY, HeaderValue::from_static("same-origin"));
    for (ten, gt) in [COOP, CORP] {
        h.insert(ten, gt);
    }
    h.insert(HEADER_CUA, HeaderValue::from_static("rust"));
    if let Ok(ma) = HeaderValue::from_str(&app.ban_web.ma())
        && !ma.is_empty()
    {
        h.insert(HeaderName::from_static("x-banin-ban-web"), ma);
    }
    tl
}

/// Lỗi của chính cửa (thân quá lớn, Python không trả lời).
pub fn loi(app: &UngDung, headers: &HeaderMap, status: StatusCode, ma: &str, cau: &str) -> Response<Body> {
    tho(app, headers, status, json!({"loi": cau, "ma": ma}).to_string().into_bytes())
}

fn tho(app: &UngDung, headers: &HeaderMap, status: StatusCode, than: Vec<u8>) -> Response<Body> {
    let mut tl = Response::new(Body::from(than));
    *tl.status_mut() = status;
    let h = tl.headers_mut();
    h.insert(header::CONTENT_TYPE, JSON);
    h.insert(header::X_CONTENT_TYPE_OPTIONS, NOSNIFF);
    h.insert(header::VARY, HeaderValue::from_static("Origin"));
    if let Some(nguon) = headers.get(header::ORIGIN)
        && app.cau_hinh.nguon_goc.iter().any(|n| n.as_bytes() == nguon.as_bytes())
    {
        h.insert(header::ACCESS_CONTROL_ALLOW_ORIGIN, nguon.clone());
    }
    tl
}
