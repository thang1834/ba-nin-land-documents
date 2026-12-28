//! Trần đồng thời thân lớn ở cửa Rust (#1029) — bản chép của `bao_mat.LopBaoMat` phần cỡ thân: thân > [`TRAN_KHONG_DANG_NHAP`]
//! phải giữ một trong [`SO_THAN_LON`] chỗ, hết chỗ → `503 qua_tai` + `Retry-After` như bản Python. Trước đây chỉ bản Python đếm:
//! tuyến Rust xử lý trực tiếp (thân JSON máy quản trị / máy thợ gom tới 64 MB ở `tuyen_ghi::doc_than`, form ảnh 26 MB, thân thô
//! stream tới 300 MB ra đĩa) không qua `LopBaoMat` nên mở được vô hạn thân lớn cùng lúc, header `Authorization` giả cũng nâng
//! được trần thân. Nay cửa đếm trước mọi tuyến (kể cả chuyển tiếp Python — tổng qua cửa là [`SO_THAN_LON`], không phải
//! [`SO_THAN_LON`] × số tiến trình Python), chỗ giữ tới khi thân trả lời gửi xong như Python giữ tới hết `await app`.
//!
//! Thứ tự lỗi như Python: thân khai quá trần theo phiên ([`TRAN_THAN`] có `Authorization` / cookie phiên, không thì
//! [`TRAN_KHONG_DANG_NHAP`]) không xin chỗ — downstream trả `413 qua_lon` trước; hai tuyến đăng nhập giới hạn tần suất miễn ở
//! cửa vì Python đếm lần gọi trước khi xét cỡ thân (tuyến đăng nhập hai bản vẫn tự xét trần 1 MB). Thân chunked không khai độ
//! dài thì đếm byte thực khi đọc, vượt ngưỡng mới xin chỗ; hết chỗ thì ngắt thân và thay trả lời của tuyến bằng 503 (Python
//! trả disconnect rồi thay trả lời ở lớp gửi). Khúc nhảy thẳng qua trần thân thì không xin chỗ, để downstream trả 413.

use std::pin::Pin;
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::{Arc, LazyLock, Mutex, PoisonError};
use std::task::{Context, Poll};
use std::time::Duration;

use axum::body::{Body, Bytes};
use http_body::{Body as _, Frame, SizeHint};
use hyper::header::{self, HeaderMap};
use hyper::{Method, Request, Response};
use tokio::sync::{OwnedSemaphorePermit, Semaphore};

use crate::{UngDung, tra_loi};

/// bao_mat.SO_THAN_LON
pub const SO_THAN_LON: usize = 6;
/// bao_mat.TRAN_THAN, BODY_LIMIT, TRAN_KHONG_DANG_NHAP
const TRAN_THAN: u64 = 300 * 1024 * 1024;
const BODY_LIMIT: u64 = 64 * 1024 * 1024;
const TRAN_KHONG_DANG_NHAP: u64 = 1024 * 1024;

/// bao_mat.body_limit (#1029): không phiên 1 MB; có phiên 64 MB, trừ hai tuyến thân thô stream ra đĩa giữ 300 MB
/// (PUT tệp kho nhap/tep, PUT ZIP hồ sơ quét) — header giả không còn nâng mọi tuyến JSON lên 300 MB.
pub fn body_limit(method: &Method, path: &str, has_session: bool) -> u64 {
    if !has_session {
        return TRAN_KHONG_DANG_NHAP;
    }
    let large = *method == Method::PUT
        && ((path.strip_prefix("/api/v1/nhap/tep/").is_some_and(|rest| !rest.contains('/')))
            || (path.starts_with("/api/v1/dia-ban/") && path.ends_with("/ho-so-quet/zip")));
    if large { TRAN_THAN } else { BODY_LIMIT }
}
/// Đọc bỏ phần đầu thân khi hết chỗ trước khi trả 503 (như chuyen_tiep::DOC_BO trước 413: đóng kết nối khi còn byte chưa đọc
/// thì phía gọi nhận RST, mất luôn câu báo).
const DOC_BO: u64 = 16 * 1024 * 1024;
/// bao_mat.TUYEN_GIOI_HAN: Python đếm số lần trước khi xét cỡ thân.
const TUYEN_GIOI_HAN: [&str; 2] = ["/api/v1/dang-nhap/google", "/api/v1/dang-nhap/ma-ghep"];

static CHO: LazyLock<Arc<Semaphore>> = LazyLock::new(|| Arc::new(Semaphore::new(SO_THAN_LON)));

/// Chỗ thân lớn của một yêu cầu: permit (xin ngay khi khai độ dài, hay khi thân chunked vượt ngưỡng) + cờ hết chỗ giữa chừng.
/// Permit nằm trong ô chung để thân chunked xin được sau khi yêu cầu đã đi tiếp; [`Cho::boc_tra_loi`] chuyển ô vào body trả
/// lời nên chỗ chỉ nhả khi trả lời gửi xong / bị bỏ.
pub struct Cho {
    permit: Arc<Mutex<Option<OwnedSemaphorePermit>>>,
    het_cho: Arc<AtomicBool>,
}

impl Cho {
    fn trong() -> Self {
        Self {
            permit: Arc::default(),
            het_cho: Arc::default(),
        }
    }

    /// Gắn vào trả lời: hết chỗ giữa chừng (thân chunked) → thay bằng 503 như Python; còn lại bọc body giữ chỗ tới lúc gửi xong.
    pub fn boc_tra_loi(self, app: &UngDung, dau: &HeaderMap, tl: Response<Body>) -> Response<Body> {
        if self.het_cho.load(Ordering::Relaxed) {
            return tra_loi::qua_tai(app, dau);
        }
        let (dau_tl, than) = tl.into_parts();
        Response::from_parts(
            dau_tl,
            Body::new(GiuCho {
                than,
                _permit: self.permit,
            }),
        )
    }
}

/// Vào cửa: xin chỗ cho thân lớn khai độ dài, bọc thân chunked để đếm. Hết chỗ ngay → Err(503) sau khi đọc bỏ phần đầu thân.
#[allow(clippy::result_large_err)]
pub async fn vao(app: &UngDung, yeu_cau: Request<Body>) -> Result<(Request<Body>, Cho), Response<Body>> {
    vao_voi(&CHO, app, yeu_cau).await
}

#[allow(clippy::result_large_err)]
async fn vao_voi(cho: &Arc<Semaphore>, app: &UngDung, yeu_cau: Request<Body>) -> Result<(Request<Body>, Cho), Response<Body>> {
    if *yeu_cau.method() == Method::POST && TUYEN_GIOI_HAN.contains(&yeu_cau.uri().path()) {
        return Ok((yeu_cau, Cho::trong()));
    }
    let tran = body_limit(yeu_cau.method(), yeu_cau.uri().path(), crate::xac_thuc::co_phien(yeu_cau.headers()));
    let dai = yeu_cau
        .headers()
        .get(header::CONTENT_LENGTH)
        .and_then(|v| v.to_str().ok())
        .and_then(|v| v.trim().parse::<u64>().ok());
    let (dau, than) = yeu_cau.into_parts();
    match dai {
        // Khai quá trần: 413 của downstream đi trước, không xin chỗ (như Python). Khai ≤ ngưỡng: không cần chỗ.
        Some(d) if d <= TRAN_KHONG_DANG_NHAP || d > tran => Ok((Request::from_parts(dau, than), Cho::trong())),
        Some(_) => match Arc::clone(cho).try_acquire_owned() {
            Ok(permit) => {
                let giu = Cho {
                    permit: Arc::new(Mutex::new(Some(permit))),
                    het_cho: Arc::default(),
                };
                Ok((Request::from_parts(dau, than), giu))
            }
            Err(_) => {
                let _ = tokio::time::timeout(Duration::from_secs(2), doc_bo(than)).await;
                Err(tra_loi::qua_tai(app, &dau.headers))
            }
        },
        // Không khai độ dài (chunked): đếm khi đọc, vượt ngưỡng mới xin chỗ.
        None => {
            let giu = Cho::trong();
            let than = Body::new(DemThan {
                than,
                tran,
                da_doc: 0,
                cho: Arc::clone(cho),
                permit: Arc::clone(&giu.permit),
                het_cho: Arc::clone(&giu.het_cho),
            });
            Ok((Request::from_parts(dau, than), giu))
        }
    }
}

/// Đọc rồi bỏ phần đầu của thân (chuyen_tiep::doc_bo).
async fn doc_bo(mut than: Body) {
    let mut con = DOC_BO;
    while let Some(Ok(f)) = std::future::poll_fn(|cx| Pin::new(&mut than).poll_frame(cx)).await {
        let Some(c) = con.checked_sub(f.data_ref().map_or(0, |b| b.len() as u64)) else {
            return;
        };
        con = c;
    }
}

/// Thân chunked: đếm byte thực; vượt ngưỡng (nhưng chưa qua trần thân) thì xin một chỗ, hết chỗ thì ngắt thân + dựng cờ để
/// [`Cho::boc_tra_loi`] thay trả lời bằng 503. Khúc nhảy thẳng qua trần thân không xin chỗ — downstream trả 413 như Python.
struct DemThan {
    than: Body,
    tran: u64,
    da_doc: u64,
    cho: Arc<Semaphore>,
    permit: Arc<Mutex<Option<OwnedSemaphorePermit>>>,
    het_cho: Arc<AtomicBool>,
}

impl http_body::Body for DemThan {
    type Data = Bytes;
    type Error = axum::Error;

    fn poll_frame(mut self: Pin<&mut Self>, cx: &mut Context<'_>) -> Poll<Option<Result<Frame<Bytes>, axum::Error>>> {
        if self.het_cho.load(Ordering::Relaxed) {
            return Poll::Ready(Some(Err(axum::Error::new(std::io::Error::other("hết chỗ thân lớn")))));
        }
        let khuc = std::task::ready!(Pin::new(&mut self.than).poll_frame(cx));
        if let Some(Ok(f)) = &khuc
            && let Some(b) = f.data_ref()
        {
            self.da_doc = self.da_doc.saturating_add(b.len() as u64);
            if self.da_doc > TRAN_KHONG_DANG_NHAP && self.da_doc <= self.tran {
                let mut permit = self.permit.lock().unwrap_or_else(PoisonError::into_inner);
                if permit.is_none() {
                    match Arc::clone(&self.cho).try_acquire_owned() {
                        Ok(p) => *permit = Some(p),
                        Err(_) => {
                            self.het_cho.store(true, Ordering::Relaxed);
                            return Poll::Ready(Some(Err(axum::Error::new(std::io::Error::other("hết chỗ thân lớn")))));
                        }
                    }
                }
            }
        }
        Poll::Ready(khuc)
    }

    fn is_end_stream(&self) -> bool {
        self.than.is_end_stream()
    }

    fn size_hint(&self) -> SizeHint {
        self.than.size_hint()
    }
}

/// Body trả lời giữ chỗ thân lớn tới khi gửi xong / bị bỏ.
struct GiuCho {
    than: Body,
    _permit: Arc<Mutex<Option<OwnedSemaphorePermit>>>,
}

impl http_body::Body for GiuCho {
    type Data = Bytes;
    type Error = axum::Error;

    fn poll_frame(mut self: Pin<&mut Self>, cx: &mut Context<'_>) -> Poll<Option<Result<Frame<Bytes>, axum::Error>>> {
        Pin::new(&mut self.than).poll_frame(cx)
    }

    fn is_end_stream(&self) -> bool {
        self.than.is_end_stream()
    }

    fn size_hint(&self) -> SizeHint {
        self.than.size_hint()
    }
}

#[cfg(test)]
mod test {
    use axum::body::to_bytes;
    use futures_util::stream;
    use hyper::StatusCode;

    use super::*;

    fn app() -> Arc<UngDung> {
        let ch = crate::cau_hinh::CauHinh {
            nghe: "127.0.0.1:1".parse().unwrap(),
            python: "127.0.0.1:2".parse().unwrap(),
            db_url: "postgresql:///x".into(),
            ban_toi_thieu: 0,
            han_phien_web_gio: 168,
            han_phien_ngay: 30,
            google_client_ids: vec![],
            nguon_goc: vec![],
            google_web_client_id: String::new(),
            co_drive: false,
            kho_drive_token: None,
            kho_tep: None,
            web_dist: "x".into(),
            web_dist_cu: "x".into(),
            web_goc: String::new(),
            ban_app: None,
            goi_ma: None,
            tep_cong_tac: None,
            cong_tac: String::new(),
            so_ket_noi: 1,
            han_tra_loi: Duration::from_secs(1),
            mui_gio: None,
            cham_ms: 0,
        };
        UngDung::moi(ch).unwrap()
    }

    fn yeu_cau(duong: &str, dai: Option<u64>, than: Body) -> Request<Body> {
        let mut b = Request::post(duong).header(header::AUTHORIZATION, "Bearer gia");
        if let Some(d) = dai {
            b = b.header(header::CONTENT_LENGTH, d);
        }
        b.body(than).unwrap()
    }

    #[test]
    fn tran_than_theo_tuyen_1029() {
        // #1029: tuyến thường có phiên 64 MB; chỉ hai tuyến thân thô giữ 300 MB; không phiên 1 MB.
        assert_eq!(body_limit(&Method::POST, "/api/v1/don", true), BODY_LIMIT);
        assert_eq!(body_limit(&Method::PUT, "/api/v1/nhap/tep/abc", true), TRAN_THAN);
        assert_eq!(body_limit(&Method::PUT, "/api/v1/dia-ban/9/ho-so-quet/zip", true), TRAN_THAN);
        assert_eq!(body_limit(&Method::POST, "/api/v1/nhap/tep/abc", true), BODY_LIMIT);
        assert_eq!(body_limit(&Method::PUT, "/api/v1/nhap/tep/a/b", true), BODY_LIMIT);
        assert_eq!(body_limit(&Method::PUT, "/api/v1/nhap/tep/abc", false), TRAN_KHONG_DANG_NHAP);
    }

    #[tokio::test]
    async fn het_cho_than_lon_khai_do_dai_503() {
        let app = app();
        let cho = Arc::new(Semaphore::new(SO_THAN_LON));
        let _giu: Vec<_> = (0..SO_THAN_LON).map(|_| Arc::clone(&cho).try_acquire_owned().unwrap()).collect();
        // Thân lớn khai độ dài, hết chỗ → 503 qua_tai + Retry-After + thu_lai_sau như loi.qua_tai() của Python.
        let yc = yeu_cau("/api/v1/nhap/tep/abc", Some(TRAN_KHONG_DANG_NHAP + 1), Body::from(vec![b'x'; 8]));
        let Err(tl) = vao_voi(&cho, &app, yc).await else {
            panic!("phải hết chỗ")
        };
        assert_eq!(tl.status(), StatusCode::SERVICE_UNAVAILABLE);
        assert_eq!(tl.headers()[header::RETRY_AFTER], "3");
        let than = to_bytes(tl.into_body(), usize::MAX).await.unwrap();
        assert_eq!(
            serde_json::from_slice::<serde_json::Value>(&than).unwrap(),
            serde_json::json!({"loi": "Máy chủ đang bận — đợi vài giây rồi thử lại.", "ma": "qua_tai", "thu_lai_sau": 3})
        );
        // Thân nhỏ không cần chỗ; thân khai quá trần để downstream trả 413; tuyến đăng nhập miễn ở cửa.
        for (duong, dai) in [
            ("/api/v1/don", TRAN_KHONG_DANG_NHAP),
            ("/api/v1/nhap/tep/abc", TRAN_THAN + 1),
            ("/api/v1/dang-nhap/google", TRAN_KHONG_DANG_NHAP + 1),
        ] {
            assert!(
                vao_voi(&cho, &app, yeu_cau(duong, Some(dai), Body::empty())).await.is_ok(),
                "{duong} {dai}"
            );
        }
    }

    #[tokio::test]
    async fn chunked_vuot_nguong_het_cho_ngat_va_thay_503() {
        let app = app();
        let cho = Arc::new(Semaphore::new(1));
        let _giu = Arc::clone(&cho).try_acquire_owned().unwrap();
        let khuc = vec![
            Ok::<_, std::io::Error>(Bytes::from(vec![b'x'; 600_000])),
            Ok(Bytes::from(vec![b'y'; 600_000])),
        ];
        let yc = yeu_cau("/api/v1/nhap/dia-ban", None, Body::from_stream(stream::iter(khuc)));
        let (yc, giu) = vao_voi(&cho, &app, yc).await.unwrap();
        let dau = yc.headers().clone();
        // Đọc thân: khúc đầu qua, khúc làm vượt 1 MB bị ngắt vì hết chỗ.
        assert!(to_bytes(yc.into_body(), usize::MAX).await.is_err());
        let tl = giu.boc_tra_loi(&app, &dau, Response::new(Body::from("{}")));
        assert_eq!(tl.status(), StatusCode::SERVICE_UNAVAILABLE);
    }

    #[tokio::test]
    async fn chunked_con_cho_giu_toi_het_tra_loi() {
        let app = app();
        let cho = Arc::new(Semaphore::new(1));
        let khuc = vec![
            Ok::<_, std::io::Error>(Bytes::from(vec![b'x'; 600_000])),
            Ok(Bytes::from(vec![b'y'; 600_000])),
        ];
        let yc = yeu_cau("/api/v1/nhap/dia-ban", None, Body::from_stream(stream::iter(khuc)));
        let (yc, giu) = vao_voi(&cho, &app, yc).await.unwrap();
        let dau = yc.headers().clone();
        assert_eq!(to_bytes(yc.into_body(), usize::MAX).await.unwrap().len(), 1_200_000);
        assert_eq!(cho.available_permits(), 0, "chỗ giữ trong lúc xử lý");
        let tl = giu.boc_tra_loi(&app, &dau, Response::new(Body::from("{}")));
        assert_eq!(cho.available_permits(), 0, "chỗ giữ tới khi thân trả lời gửi xong");
        drop(tl);
        assert_eq!(cho.available_permits(), 1, "bỏ trả lời thì nhả chỗ");
    }
}
