//! Chuyển tiếp nguyên vẹn sang Python: mọi phương thức, header (trừ header từng chặng), truy vấn, thân và trả lời dạng luồng (không gom vào bộ
//! nhớ — SSE, tải tệp lớn, 206). Hai phía ngắt thì phía kia ngắt theo: bỏ future / thân là đóng kết nối.

use std::pin::Pin;
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::{Arc, Mutex, PoisonError};
use std::task::{Context, Poll};
use std::time::Duration;

use axum::body::{Body, Bytes};
use http_body::{Body as _, Frame, SizeHint};
use hyper::header::{self, HeaderMap, HeaderName, HeaderValue};
use hyper::http::request::Parts;
use hyper::http::uri::{PathAndQuery, Scheme};
use hyper::{Method, Request, Response, StatusCode, Uri, Version};
use hyper_util::client::legacy::Client;
use hyper_util::client::legacy::connect::HttpConnector;
use hyper_util::rt::{TokioExecutor, TokioTimer};
use tokio::time::Instant;

use crate::{TuIp, UngDung, ghi, tra_loi};

pub type Khach = Client<HttpConnector, Body>;

/// bao_mat.TRAN_THAN, TRAN_KHONG_DANG_NHAP
const TRAN_THAN: u64 = 300 * 1024 * 1024;
const TRAN_KHONG_DANG_NHAP: u64 = 1024 * 1024;
const DOC_BO: u64 = 16 * 1024 * 1024;
/// bao_mat.TUYEN_GIOI_HAN: Python đếm số lần trước khi xét cỡ thân.
const TUYEN_GIOI_HAN: [&str; 2] = ["/api/v1/dang-nhap/google", "/api/v1/dang-nhap/ma-ghep"];
/// Dưới hạn giữ kết nối của uvicorn (5 giây): không dùng lại kết nối Python sắp đóng.
const GIU_KET_NOI: Duration = Duration::from_secs(2);

/// Header từng chặng (RFC 9110 mục 7.6.1), không chuyển sang chặng sau; `expect` do cửa tự trả lời khi đọc thân.
const TUNG_CHANG: [HeaderName; 10] = [
    header::CONNECTION,
    HeaderName::from_static("keep-alive"),
    HeaderName::from_static("proxy-connection"),
    header::PROXY_AUTHENTICATE,
    header::PROXY_AUTHORIZATION,
    header::TE,
    header::TRAILER,
    header::TRANSFER_ENCODING,
    header::UPGRADE,
    header::EXPECT,
];

pub fn khach() -> Khach {
    let mut noi = HttpConnector::new();
    noi.set_nodelay(true);
    noi.set_connect_timeout(Some(Duration::from_secs(5)));
    Client::builder(TokioExecutor::new())
        .pool_timer(TokioTimer::new())
        .pool_idle_timeout(GIU_KET_NOI)
        .build(noi)
}

pub async fn chuyen(app: &UngDung, yeu_cau: Request<Body>) -> Response<Body> {
    let (dau, than) = yeu_cau.into_parts();
    let co_dang_nhap = crate::xac_thuc::co_phien(&dau.headers);
    let tran = if co_dang_nhap { TRAN_THAN } else { TRAN_KHONG_DANG_NHAP };
    let dai = dau
        .headers
        .get(header::CONTENT_LENGTH)
        .and_then(|v| v.to_str().ok())
        .and_then(|v| v.parse::<u64>().ok());
    if dai.is_some_and(|d| d > tran) && !TUYEN_GIOI_HAN.contains(&dau.uri.path()) {
        let _ = tokio::time::timeout(Duration::from_secs(2), doc_bo(than)).await;
        return qua_lon(app, &dau, tran);
    }
    let Some(gui) = dau_sang_python(app, &dau) else {
        return tra_loi::loi(app, &dau.headers, StatusCode::BAD_REQUEST, "du_lieu_sai", "Yêu cầu không hợp lệ.");
    };

    let qua = Arc::new(AtomicBool::new(false));
    let nhip = Arc::new(Mutex::new(Instant::now()));
    let khong_than = than.is_end_stream();
    let than = if khong_than {
        than
    } else {
        Body::new(DemThan {
            than,
            // có Content-Length thì hyper đã chặn thân dài hơn: chỉ đếm khi không khai độ dài
            con: if dai.is_none() { tran } else { u64::MAX },
            bo: DOC_BO,
            qua: Arc::clone(&qua),
            nhip: Arc::clone(&nhip),
        })
    };
    // GET / HEAD không thân gặp kết nối giữ sẵn vừa bị Python đóng: gửi lại một lần
    let gui_lai = (khong_than && matches!(dau.method, Method::GET | Method::HEAD)).then(|| gui.clone());

    let han = app.cau_hinh.han_tra_loi;
    let mut kq = cho_tra_loi(han, &nhip, app.khach.request(Request::from_parts(gui, than))).await;
    if let (Ok(Err(e)), Some(gui)) = (&kq, gui_lai)
        && !e.is_connect()
    {
        kq = tokio::time::timeout(han, app.khach.request(Request::from_parts(gui, Body::empty())))
            .await
            .map_err(|_| ());
    }
    match kq {
        Ok(Ok(tl)) => {
            let (mut dau_tl, than) = tl.into_parts();
            bo_header_tung_chang(&mut dau_tl.headers);
            dau_tl.version = Version::HTTP_11;
            Response::from_parts(dau_tl, Body::new(than))
        }
        _ if qua.load(Ordering::Relaxed) => qua_lon(app, &dau, tran),
        Ok(Err(e)) => {
            ghi!(
                "{} {} → Python không trả lời ({})",
                dau.method,
                an_ve(dau.uri.path()),
                if e.is_connect() {
                    "không nối được"
                } else {
                    "ngắt giữa chừng"
                }
            );
            let cau = "Máy chủ đang khởi động lại — thử lại sau ít giây.";
            tra_loi::loi(app, &dau.headers, StatusCode::BAD_GATEWAY, "may_chu_dang_ban", cau)
        }
        Err(_) => {
            ghi!(
                "{} {} → Python quá {} giây chưa trả lời",
                dau.method,
                an_ve(dau.uri.path()),
                han.as_secs()
            );
            let cau = "Máy chủ xử lý quá lâu — thử lại sau.";
            tra_loi::loi(app, &dau.headers, StatusCode::GATEWAY_TIMEOUT, "may_chu_dang_ban", cau)
        }
    }
}

/// Chờ trả lời của Python: quá `han` kể từ byte thân cuối cùng người gọi gửi (như uvicorn không đặt hạn cho việc tải lên) → Err.
async fn cho_tra_loi<F: Future>(han: Duration, nhip: &Mutex<Instant>, tl: F) -> Result<F::Output, ()> {
    tokio::pin!(tl);
    loop {
        let cuoi = *nhip.lock().unwrap_or_else(PoisonError::into_inner);
        tokio::select! {
            r = &mut tl => return Ok(r),
            () = tokio::time::sleep_until(cuoi + han) => {
                if nhip.lock().unwrap_or_else(PoisonError::into_inner).elapsed() >= han {
                    return Err(());
                }
            }
        }
    }
}

/// Phần đầu yêu cầu gửi Python: cùng đường dẫn + truy vấn nguyên văn, cùng Host.
fn dau_sang_python(app: &UngDung, dau: &Parts) -> Option<Parts> {
    let duong = dau.uri.path_and_query().cloned().unwrap_or_else(|| PathAndQuery::from_static("/"));
    let uri = Uri::builder()
        .scheme(Scheme::HTTP)
        .authority(app.cau_hinh.python.clone())
        .path_and_query(duong)
        .build()
        .ok()?;
    let mut gui = Request::new(()).into_parts().0;
    gui.method = dau.method.clone();
    gui.uri = uri;
    gui.headers = dau.headers.clone();
    bo_header_tung_chang(&mut gui.headers);
    // Caddy trên cùng máy đã đặt X-Forwarded-*: giữ nguyên. Kết nối từ máy khác (cửa không đứng sau Caddy): bỏ thứ người gọi tự khai.
    if let Some(TuIp(ip)) = dau.extensions.get::<TuIp>()
        && !ip.to_canonical().is_loopback()
    {
        gui.headers.remove("x-forwarded-host");
        gui.headers.insert("x-forwarded-proto", HeaderValue::from_static("http"));
        gui.headers
            .insert("x-forwarded-for", HeaderValue::from_str(&ip.to_canonical().to_string()).ok()?);
    }
    Some(gui)
}

fn bo_header_tung_chang(h: &mut HeaderMap) {
    let them: Vec<HeaderName> = h
        .get_all(header::CONNECTION)
        .iter()
        .filter_map(|v| v.to_str().ok())
        .flat_map(|v| v.split(','))
        .filter_map(|t| t.trim().parse().ok())
        .collect();
    for ten in TUNG_CHANG.iter().chain(&them) {
        h.remove(ten);
    }
}

fn qua_lon(app: &UngDung, dau: &Parts, tran: u64) -> Response<Body> {
    let cau = format!("Yêu cầu quá lớn (tối đa {} MB).", tran / (1024 * 1024));
    tra_loi::loi(app, &dau.headers, StatusCode::PAYLOAD_TOO_LARGE, "qua_lon", &cau)
}

/// Đọc rồi bỏ phần đầu của thân quá lớn: đóng kết nối khi còn byte chưa đọc thì phía gọi nhận RST, mất luôn câu báo 413.
async fn doc_bo(mut than: Body) {
    let mut con = DOC_BO;
    while let Some(Ok(f)) = std::future::poll_fn(|cx| Pin::new(&mut than).poll_frame(cx)).await {
        let Some(c) = con.checked_sub(f.data_ref().map_or(0, |b| b.len() as u64)) else {
            return;
        };
        con = c;
    }
}

/// Thân yêu cầu: ghi lúc nhận mỗi khúc (hạn chờ Python tính từ đó). Không khai độ dài thì còn đếm: quá trần thì đọc bỏ thêm tối đa DOC_BO
/// rồi ngắt (chuyen() trả 413).
struct DemThan {
    than: Body,
    con: u64,
    bo: u64,
    qua: Arc<AtomicBool>,
    nhip: Arc<Mutex<Instant>>,
}

impl http_body::Body for DemThan {
    type Data = Bytes;
    type Error = axum::Error;

    fn poll_frame(mut self: Pin<&mut Self>, cx: &mut Context<'_>) -> Poll<Option<Result<Frame<Bytes>, axum::Error>>> {
        loop {
            let khuc = std::task::ready!(Pin::new(&mut self.than).poll_frame(cx));
            *self.nhip.lock().unwrap_or_else(PoisonError::into_inner) = Instant::now();
            let dai = match &khuc {
                Some(Ok(f)) => f.data_ref().map_or(0, |b| b.len() as u64),
                _ => 0,
            };
            if !self.qua.load(Ordering::Relaxed) {
                match self.con.checked_sub(dai) {
                    Some(con) => {
                        self.con = con;
                        return Poll::Ready(khuc);
                    }
                    None => self.qua.store(true, Ordering::Relaxed),
                }
            }
            match (&khuc, self.bo.checked_sub(dai)) {
                (Some(Ok(_)), Some(bo)) => self.bo = bo,
                _ => return Poll::Ready(Some(Err(axum::Error::new(std::io::Error::other("thân quá lớn"))))),
            }
        }
    }

    fn is_end_stream(&self) -> bool {
        self.than.is_end_stream()
    }

    fn size_hint(&self) -> SizeHint {
        self.than.size_hint()
    }
}

/// Vé tải nằm trong đường dẫn (`/api/v1/tai-zip-ho-so/{vé}`, `/tai-zip-chia/{vé}`) dùng được 12 giờ: nhật ký thay vé bằng "…" như
/// ve_tai.AnVeTrongNhatKy của bản Python.
pub fn an_ve(duong: &str) -> std::borrow::Cow<'_, str> {
    for dau in ["/api/v1/tai-zip-ho-so/", "/api/v1/tai-zip-chia/"] {
        if let Some(i) = duong.find(dau) {
            let sau = i + dau.len();
            let het = duong[sau..].find('/').map_or(duong.len(), |j| sau + j);
            return format!("{}…{}", &duong[..sau], &duong[het..]).into();
        }
    }
    duong.into()
}

#[cfg(test)]
mod test {
    use std::net::IpAddr;

    use super::*;

    #[tokio::test]
    async fn ket_noi_tu_may_khac_khong_duoc_tu_khai_ip() {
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
        let app = UngDung::moi(ch).unwrap();
        let gui = |tu: &str| {
            let mut yc = Request::get("/a?b")
                .header("x-forwarded-for", "1.2.3.4")
                .header("x-forwarded-host", "gia")
                .body(())
                .unwrap();
            yc.extensions_mut().insert(TuIp(tu.parse::<IpAddr>().unwrap()));
            dau_sang_python(&app, &yc.into_parts().0).unwrap()
        };
        let d = gui("::ffff:127.0.0.1");
        assert_eq!(
            (&d.headers["x-forwarded-for"], &d.headers["x-forwarded-host"]),
            (&"1.2.3.4".parse().unwrap(), &"gia".parse().unwrap())
        );
        let d = gui("203.0.113.5");
        assert_eq!(
            (&d.headers["x-forwarded-for"], &d.headers["x-forwarded-proto"]),
            (&"203.0.113.5".parse().unwrap(), &"http".parse().unwrap())
        );
        assert!(!d.headers.contains_key("x-forwarded-host"));
        assert_eq!(d.uri, "http://127.0.0.1:2/a?b");
    }

    #[test]
    fn an_ve_nhu_python() {
        // ve_tai._TICKET_IN_PATH
        for (vao, ra) in [
            ("/api/v1/tai-zip-ho-so/abc-_9", "/api/v1/tai-zip-ho-so/…"),
            ("/api/v1/tai-zip-chia/abc/x", "/api/v1/tai-zip-chia/…/x"),
            ("/api/v1/bao-cao/3/ho-so", "/api/v1/bao-cao/3/ho-so"),
            ("/api/v1/tai-zip-khac/abc", "/api/v1/tai-zip-khac/abc"),
        ] {
            assert_eq!(an_ve(vao), ra, "{vao}");
        }
    }
}
