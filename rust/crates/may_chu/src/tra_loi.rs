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
    gan_du(app, &mut tl);
    tl
}

/// Lỗi của chính cửa (thân quá lớn, Python không trả lời) — đủ header như trả lời tuyến (#1034: đường lỗi
/// trước thiếu Referrer-Policy/COOP/CORP/Cache-Control/x-banin-cua so với Python bao_mat.LopBaoMat).
pub fn loi(app: &UngDung, headers: &HeaderMap, status: StatusCode, ma: &str, cau: &str) -> Response<Body> {
    let mut tl = tho(app, headers, status, json!({"loi": cau, "ma": ma}).to_string().into_bytes());
    gan_du(app, &mut tl);
    tl
}

/// 503 `qua_tai` của trần đồng thời thân lớn (#1029, than_lon.rs) — đúng thân lỗi `loi.qua_tai()` của Python
/// (kèm `thu_lai_sau`) + header `Retry-After` như `bao_mat.LopBaoMat` trả khi hết chỗ.
pub fn qua_tai(app: &UngDung, headers: &HeaderMap) -> Response<Body> {
    let than = json!({"loi": "Máy chủ đang bận — đợi vài giây rồi thử lại.", "ma": "qua_tai", "thu_lai_sau": 3});
    let mut tl = tho(app, headers, StatusCode::SERVICE_UNAVAILABLE, than.to_string().into_bytes());
    tl.headers_mut().insert(header::RETRY_AFTER, HeaderValue::from_static("3"));
    gan_du(app, &mut tl);
    tl
}

fn gan_du(app: &UngDung, tl: &mut Response<Body>) {
    let status = tl.status();
    let h = tl.headers_mut();
    h.insert(header::REFERRER_POLICY, HeaderValue::from_static("same-origin"));
    for (ten, gt) in [COOP, CORP] {
        h.insert(ten, gt);
    }
    // JSON API không nằm lại bộ nhớ đệm (bao_mat gắn no-store chỉ cho application/json — #1034); 204 không thân/kiểu như Python.
    // Thân ở đây luôn JSON; đường đổi sang tệp không JSON (tra_loi_tep, bao_cao_ngay::dau_tep) tự bỏ header này nếu tuyến không đặt.
    if status != StatusCode::NO_CONTENT {
        h.insert(header::CACHE_CONTROL, HeaderValue::from_static("no-store"));
    }
    h.insert(HEADER_CUA, HeaderValue::from_static("rust"));
    if let Ok(ma) = HeaderValue::from_str(&app.ban_web.ma())
        && !ma.is_empty()
    {
        h.insert(HeaderName::from_static("x-banin-ban-web"), ma);
    }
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
