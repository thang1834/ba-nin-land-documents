//! Chạy kèm để so (chế độ `so` của công tắc): người dùng nhận trả lời của Python; bản Rust chạy song song, không ghi gì, chỗ lệch ghi nhật ký
//! (chỉ tuyến, mã, đường dẫn trong JSON — không ghi giá trị). Lệch ở lần chạy song song thì chạy lại sau khi Python xong: cả hai lần lệch mới
//! báo (dữ liệu đổi đúng lúc đọc thì lần sau khớp).

use std::pin::Pin;
use std::sync::Arc;
use std::task::{Context, Poll};

use axum::body::{Body, Bytes, to_bytes};
use http_body::{Body as _, Frame, SizeHint};
use hyper::{Request, Response, StatusCode};
use serde_json::Value;

use crate::{UngDung, chay, chuyen_tiep, ghi, tuyen};

const TRAN_SO: usize = 16 * 1024 * 1024;
const SO_CHO_LECH: usize = 8;

pub async fn chay_kem(app: Arc<UngDung>, i: usize, so: Vec<i64>, yeu_cau: Request<Body>) -> Response<Body> {
    let (dau, than) = yeu_cau.into_parts();
    let (a, d, s) = (app.clone(), dau.clone(), so.clone());
    // tác vụ mới không mang mã yêu cầu theo: gắn lại để dòng nhường Python của lần chạy song song cũng có mã
    let ma_yc = crate::ma_yeu_cau::hien_tai();
    let rust = tokio::spawn(crate::ma_yeu_cau::trong(ma_yc.clone(), async move {
        doc(chay(&a, i, s, &d, true).await).await
    }));
    let (dau_tl, than_tl) = chuyen_tiep::chuyen(&app, Request::from_parts(dau.clone(), than)).await.into_parts();
    let b = match gom(than_tl).await {
        Gom::Du(b) => b,
        // trả lời lớn: người dùng vẫn nhận nguyên trả lời của Python, chỉ không so
        Gom::Qua(dau_than, con) => {
            ghi!(
                "{}: trả lời quá {} MB, không so",
                tuyen::BANG.get(i).map_or("?", |t| t.ten),
                TRAN_SO >> 20
            );
            return Response::from_parts(dau_tl, Body::new(Noi { dau: Some(dau_than), con }));
        }
        Gom::Hong => {
            let cau = "Máy chủ ngắt giữa chừng — thử lại.";
            return crate::tra_loi::loi(&app, &dau.headers, StatusCode::BAD_GATEWAY, "may_chu_dang_ban", cau);
        }
    };
    let (ma_py, tl_py) = (dau_tl.status, b.clone());
    tokio::spawn(crate::ma_yeu_cau::trong(ma_yc, async move {
        let Some(t) = tuyen::BANG.get(i) else { return };
        let lech_1 = rust.await.ok().flatten().map(|r| so_hai(ma_py, &tl_py, r.0, &r.1));
        if lech_1.as_ref().is_some_and(Vec::is_empty) {
            return;
        }
        let Some((ma, than)) = doc(chay(&app, i, so, &dau, true).await).await else {
            return;
        };
        let lech = so_hai(ma_py, &tl_py, ma, &than);
        if !lech.is_empty() {
            ghi!("LỆCH {}: {}", t.ten, lech.join(", "));
        }
    }));
    Response::from_parts(dau_tl, Body::from(b))
}

enum Gom {
    Du(Bytes),
    /// Phần đã đọc (vượt TRAN_SO) và phần thân còn lại.
    Qua(Bytes, Body),
    Hong,
}

/// Đọc thân tới TRAN_SO.
async fn gom(mut than: Body) -> Gom {
    let mut b = Vec::new();
    loop {
        match std::future::poll_fn(|cx| Pin::new(&mut than).poll_frame(cx)).await {
            None => return Gom::Du(b.into()),
            Some(Err(_)) => return Gom::Hong,
            Some(Ok(f)) => {
                if let Some(d) = f.data_ref() {
                    b.extend_from_slice(d);
                    if b.len() > TRAN_SO {
                        return Gom::Qua(b.into(), than);
                    }
                }
            }
        }
    }
}

/// Phần đã đọc rồi tới phần còn lại.
struct Noi {
    dau: Option<Bytes>,
    con: Body,
}

impl http_body::Body for Noi {
    type Data = Bytes;
    type Error = axum::Error;

    fn poll_frame(mut self: Pin<&mut Self>, cx: &mut Context<'_>) -> Poll<Option<Result<Frame<Bytes>, axum::Error>>> {
        if let Some(d) = self.dau.take() {
            return Poll::Ready(Some(Ok(Frame::data(d))));
        }
        Pin::new(&mut self.con).poll_frame(cx)
    }

    fn is_end_stream(&self) -> bool {
        self.dau.is_none() && self.con.is_end_stream()
    }

    fn size_hint(&self) -> SizeHint {
        let con = self.con.size_hint();
        let n = self.dau.as_ref().map_or(0, |d| d.len() as u64);
        let mut h = SizeHint::new();
        if let Some(c) = con.upper() {
            h.set_upper(c + n); // trước set_lower: cận dưới không được vượt cận trên
        }
        h.set_lower(con.lower() + n);
        h
    }
}

async fn doc(tl: Option<Response<Body>>) -> Option<(StatusCode, Vec<u8>)> {
    let (dau, than) = tl?.into_parts();
    Some((dau.status, to_bytes(than, TRAN_SO).await.ok()?.to_vec()))
}

/// Chỗ lệch của hai trả lời (tối đa SO_CHO_LECH chỗ).
fn so_hai(ma_a: StatusCode, a: &[u8], ma_b: StatusCode, b: &[u8]) -> Vec<String> {
    if ma_a != ma_b {
        return vec![format!("mã {} / {}", ma_a.as_u16(), ma_b.as_u16())];
    }
    let mut ra = Vec::new();
    match (serde_json::from_slice::<Value>(a), serde_json::from_slice::<Value>(b)) {
        (Ok(a), Ok(b)) => lech(&a, &b, "$", &mut ra),
        _ if a != b => ra.push("thân không phải JSON".into()),
        _ => {}
    }
    ra
}

fn lech(a: &Value, b: &Value, duong: &str, ra: &mut Vec<String>) {
    if ra.len() >= SO_CHO_LECH || a == b {
        return;
    }
    match (a, b) {
        (Value::Object(x), Value::Object(y)) => {
            for k in x.keys().chain(y.keys().filter(|k| !x.contains_key(*k))) {
                match (x.get(k), y.get(k)) {
                    (Some(p), Some(q)) => lech(p, q, &format!("{duong}.{k}"), ra),
                    _ => ra.push(format!("{duong}.{k} chỉ có ở một bên")),
                }
            }
        }
        (Value::Array(x), Value::Array(y)) if x.len() == y.len() => {
            for (i, (p, q)) in x.iter().zip(y).enumerate() {
                lech(p, q, &format!("{duong}[{i}]"), ra);
            }
        }
        (Value::Array(x), Value::Array(y)) => ra.push(format!("{duong} dài {} / {}", x.len(), y.len())),
        _ => ra.push(duong.to_string()),
    }
}

#[cfg(test)]
mod test {
    use super::*;

    #[test]
    fn chi_ra_cho_lech_khong_lo_gia_tri() {
        let s = |a: &str, b: &str| so_hai(StatusCode::OK, a.as_bytes(), StatusCode::OK, b.as_bytes());
        assert!(s(r#"{"a": 1.10, "b": [1]}"#, r#"{"b":[1],"a":1.1}"#).is_empty());
        assert_eq!(s(r#"{"a": 1}"#, r#"{"a": 1.0}"#), ["$.a"]);
        assert_eq!(
            s(r#"[{"ten": "x"}]"#, r#"[{"ten": "y", "them": 1}]"#),
            ["$[0].ten", "$[0].them chỉ có ở một bên"]
        );
        assert_eq!(s("[1]", "[]"), ["$ dài 1 / 0"]);
        assert_eq!(so_hai(StatusCode::OK, b"", StatusCode::NOT_FOUND, b""), ["mã 200 / 404"]);
    }
}
