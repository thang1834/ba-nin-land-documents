//! Cửa Rust trước máy chủ trung tâm (docs/ke-hoach-rust.md GĐ4): tuyến có trong [`tuyen::BANG`] (đọc) hay [`tuyen_ghi::BANG`] (ghi) và đang
//! bật thì Rust trả lời, mọi yêu cầu khác chuyển tiếp nguyên vẹn sang Python. Bản Rust không chắc hay gặp lỗi thì cũng chuyển sang Python — cửa chỉ làm nhanh hơn, không làm sai.

#[rustfmt::skip]
pub mod bang_py;
pub mod ban_web;
pub mod cau_hinh;
pub mod chuyen_tiep;
pub mod cong_tac;
pub mod csdl;
pub mod json_py;
pub mod loi_api;
pub mod ma_yeu_cau;
pub mod may;
pub mod pdf_trang;
pub mod so;
pub mod su_kien;
pub mod tep;
pub mod tra_loi;
pub mod tuyen;
pub mod tuyen_ghi;
pub mod viec_chung;
pub mod viec_nen;
pub mod viec_tam;
pub mod xac_thuc;

use std::net::IpAddr;
use std::sync::Arc;
use std::time::Duration;

use axum::Router;
use axum::body::Body;
use axum::extract::State;
use hyper::http::request::Parts;
use hyper::{Method, Request, Response};
use sqlx::postgres::PgPool;

use cau_hinh::CauHinh;
use cong_tac::CheDo;
use loi_api::{Loi, loai_csdl};
use tuyen::{BANG, YeuCau};

/// Một dòng nhật ký (journald tự ghi giờ). Không in chuỗi phiên, truy vấn, giá trị dữ liệu. Trong lúc xử lý một yêu cầu: đuôi ` · mã <mã yêu cầu>`.
#[macro_export]
macro_rules! ghi {
    ($($x:tt)*) => { eprintln!("cửa: {}{}", format_args!($($x)*), $crate::ma_yeu_cau::duoi()) };
}

/// Tuyến Rust chậm quá mức này thì bỏ, nhường Python. Cũng là statement_timeout của mọi kết nối CSDL của cửa (csdl.rs).
pub const HAN_TUYEN: Duration = Duration::from_secs(15);

pub struct UngDung {
    pub cau_hinh: CauHinh,
    pub be: PgPool,
    pub khach: chuyen_tiep::Khach,
    pub cong_tac: cong_tac::CongTac,
    pub ban_web: ban_web::BanWeb,
    /// Tác vụ canh chung của các luồng sự kiện (GET /api/v1/su-kien).
    pub su_kien: Arc<su_kien::Chuong>,
}

/// IP của kết nối tới cửa (Caddy trên cùng máy: 127.0.0.1).
#[derive(Clone, Copy)]
pub struct TuIp(pub IpAddr);

impl UngDung {
    pub fn moi(cau_hinh: CauHinh) -> Result<Arc<Self>, String> {
        Ok(Arc::new(Self {
            be: csdl::be(&cau_hinh)?,
            khach: chuyen_tiep::khach(),
            cong_tac: cong_tac::CongTac::moi(
                cau_hinh.tep_cong_tac.clone(),
                cau_hinh.cong_tac.clone(),
                BANG.iter()
                    .map(|t| t.ten)
                    .chain(tuyen_ghi::BANG.iter().map(|t| t.ten))
                    .chain(tep::BANG.iter().map(|t| t.ten))
                    .collect(),
            ),
            ban_web: ban_web::BanWeb::moi(cau_hinh.web_dist.clone()),
            su_kien: Arc::default(),
            cau_hinh,
        }))
    }
}

pub fn router(app: Arc<UngDung>) -> Router {
    Router::new().fallback(xu_ly).with_state(app)
}

/// Mã yêu cầu (ma_yeu_cau.rs): đặt vào yêu cầu — phần chuyển sang Python mang theo — và vào trả lời; yêu cầu chậm quá TRUNG_TAM_CHAM_MS
/// (tới dòng đầu trả lời, như quan_sat.GanMaYeuCau) thì ghi một dòng.
async fn xu_ly(State(app): State<Arc<UngDung>>, mut yeu_cau: Request<Body>) -> Response<Body> {
    let ma = ma_yeu_cau::nhan(yeu_cau.headers());
    let gia_tri = hyper::header::HeaderValue::from_str(&ma).ok();
    if let Some(v) = &gia_tri {
        yeu_cau.headers_mut().insert(ma_yeu_cau::HEADER, v.clone());
    }
    let (pt, duong) = (yeu_cau.method().clone(), yeu_cau.uri().path().to_string());
    let bat_dau = tokio::time::Instant::now();
    ma_yeu_cau::trong(ma, async move {
        let mut tl = xu_ly_trong(app.clone(), yeu_cau).await;
        if let Some(v) = gia_tri {
            tl.headers_mut().insert(ma_yeu_cau::HEADER, v);
        }
        if tuyen_ghi::nap_anh_rust(&app) {
            // trang Nhập đơn / Điện thoại: tuyến nạp ảnh đang chạy bản Rust → cắt thẻ trên trình duyệt (tuyen_ghi::HEADER_ANH_DON)
            tl.headers_mut()
                .insert(tuyen_ghi::HEADER_ANH_DON, hyper::header::HeaderValue::from_static("rust"));
        }
        let ms = bat_dau.elapsed().as_millis();
        if app.cau_hinh.cham_ms > 0 && ms >= u128::from(app.cau_hinh.cham_ms) {
            ghi!(
                "yêu cầu chậm {ms} ms · {pt} {} → {}",
                chuyen_tiep::an_ve(&duong),
                tl.status().as_u16()
            );
        }
        tl
    })
    .await
}

async fn xu_ly_trong(app: Arc<UngDung>, yeu_cau: Request<Body>) -> Response<Body> {
    if *yeu_cau.method() != Method::GET || tuyen_ghi::tim(&Method::GET, yeu_cau.uri().path()).is_some() {
        return tuyen_ghi::xu_ly(app, yeu_cau).await; // tuyến ghi đã chuyển (cả GET có ghi); HEAD, OPTIONS (CORS), lệnh ghi khác → Python
    }
    if let Some((i, phan)) = tep::tim(yeu_cau.uri().path()) {
        return tep::xu_ly(app, i, phan, yeu_cau).await; // tệp tĩnh, tải tệp
    }
    let Some((i, so)) = tuyen::tim(yeu_cau.uri().path()) else {
        return chuyen_tiep::chuyen(&app, yeu_cau).await;
    };
    if BANG.get(i).is_some_and(|t| t.duong == su_kien::DUONG) {
        // luồng không so được: chế độ `so` cũng là Python
        return match app.cong_tac.che_do(i) {
            CheDo::Rust => su_kien::xu_ly(app, yeu_cau).await,
            CheDo::Python | CheDo::So => chuyen_tiep::chuyen(&app, yeu_cau).await,
        };
    }
    match app.cong_tac.che_do(i) {
        CheDo::Python => chuyen_tiep::chuyen(&app, yeu_cau).await,
        CheDo::So => so::chay_kem(app, i, so, yeu_cau).await,
        CheDo::Rust => {
            let (dau, than) = yeu_cau.into_parts();
            match chay(&app, i, so, &dau, false).await {
                Some(tl) => tl,
                None => chuyen_tiep::chuyen(&app, Request::from_parts(dau, than)).await,
            }
        }
    }
}

/// Chạy tuyến Rust → trả lời (kể cả lỗi chủ động), hoặc None khi phải nhường Python (đã ghi nhật ký).
pub async fn chay(app: &UngDung, i: usize, so: Vec<i64>, dau: &Parts, chi_doc: bool) -> Option<Response<Body>> {
    let t = BANG.get(i)?;
    let yc = YeuCau::moi(app, dau, t, so, chi_doc);
    let ly_do = match tokio::time::timeout(HAN_TUYEN, (t.lam)(&yc)).await {
        Ok(Ok(than)) => {
            let mut tl = tra_loi::cua_tuyen(app, dau, hyper::StatusCode::OK, than);
            for (k, v) in t.dau {
                tl.headers_mut().insert(*k, hyper::header::HeaderValue::from_static(v));
            }
            return Some(tl);
        }
        Ok(Err(Loi::Api { status, than })) => return Some(tra_loi::cua_tuyen(app, dau, status, than.to_string().into_bytes())),
        Ok(Err(Loi::Nhuong(vi))) => vi.to_string(),
        Ok(Err(Loi::Csdl(e))) => format!("CSDL — {}", loai_csdl(&e)),
        Err(_) => "quá giờ".to_string(),
    };
    ghi!("{} nhường Python: {ly_do}", t.ten);
    None
}
