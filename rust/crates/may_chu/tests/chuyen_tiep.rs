//! Cửa chuyển tiếp nguyên vẹn (máy chủ phía sau giả, không cần CSDL). So với bản Python thật: tests/may_chu_trung_tam.

#![allow(clippy::unwrap_used)]

use std::net::SocketAddr;
use std::path::PathBuf;
use std::sync::Arc;
use std::sync::atomic::{AtomicBool, AtomicUsize, Ordering};
use std::time::{Duration, Instant};

use axum::Router;
use axum::body::{Body, Bytes, to_bytes};
use axum::extract::State;
use axum::routing::{any, get};
use futures_util::stream;
use http_body::Body as _;
use hyper::{Request, Response, StatusCode};
use hyper_util::client::legacy::Client;
use hyper_util::client::legacy::connect::HttpConnector;
use hyper_util::rt::TokioExecutor;
use may_chu::cau_hinh::CauHinh;
use may_chu::{UngDung, may};
use tokio::io::{AsyncReadExt, AsyncWriteExt};
use tokio::net::TcpListener;
use tokio::sync::oneshot;

fn cau_hinh(python: SocketAddr, han_tra_loi: Duration) -> CauHinh {
    CauHinh {
        nghe: python,
        python: python.to_string().parse().unwrap(),
        db_url: "postgresql://khong:co@127.0.0.1:1/khong".into(),
        ban_toi_thieu: 0,
        han_phien_web_gio: 168,
        han_phien_ngay: 30,
        google_client_ids: vec![],
        nguon_goc: vec!["http://tauri.localhost".into()],
        google_web_client_id: String::new(),
        co_drive: false,
        kho_drive_token: None,
        kho_tep: None,
        web_dist: PathBuf::from("khong-co"),
        web_dist_cu: "x".into(),
        web_goc: String::new(),
        ban_app: None,
        goi_ma: None,
        tep_cong_tac: None,
        cong_tac: String::new(),
        so_ket_noi: 1,
        han_tra_loi,
        mui_gio: None,
        cham_ms: 0,
    }
}

struct Cua {
    dia_chi: SocketAddr,
    tat: Option<oneshot::Sender<()>>,
    xong: tokio::task::JoinHandle<()>,
}

async fn bat_cua(python: SocketAddr, han: Duration) -> Cua {
    bat_cua_voi(cau_hinh(python, han)).await
}

async fn bat_cua_voi(ch: CauHinh) -> Cua {
    let app = UngDung::moi(ch).unwrap();
    let nghe = TcpListener::bind("127.0.0.1:0").await.unwrap();
    let dia_chi = nghe.local_addr().unwrap();
    let (tat, nhan) = oneshot::channel::<()>();
    let xong = tokio::spawn(may::chay(app, nghe, async {
        let _ = nhan.await;
    }));
    Cua {
        dia_chi,
        tat: Some(tat),
        xong,
    }
}

/// Điều máy chủ phía sau thấy.
#[derive(Default)]
struct Thay {
    so_lan: AtomicUsize,
    byte_than: AtomicUsize,
    than_loi: AtomicBool,
    da_ngat: AtomicBool,
}

struct KhiBo(Arc<Thay>);
impl Drop for KhiBo {
    fn drop(&mut self) {
        self.0.da_ngat.store(true, Ordering::SeqCst);
    }
}

async fn phia_sau() -> (SocketAddr, Arc<Thay>) {
    let thay = Arc::new(Thay::default());
    let r = Router::new()
        .route(
            "/noi-lai",
            any(|State(t): State<Arc<Thay>>, yc: Request<Body>| async move {
                t.so_lan.fetch_add(1, Ordering::SeqCst);
                let (d, than) = yc.into_parts();
                let n = to_bytes(than, usize::MAX).await.map(|b| b.len()).unwrap_or(0);
                let header: String = d
                    .headers
                    .iter()
                    .map(|(k, v)| format!("{k}: {}\n", v.to_str().unwrap_or("?")))
                    .collect();
                Response::builder()
                    .header("set-cookie", "a=1")
                    .header("set-cookie", "b=2")
                    .header("connection", "x-rieng")
                    .header("x-rieng", "chỉ chặng này".as_bytes())
                    .body(Body::from(format!("{} {}\n{header}than: {n}\n", d.method, d.uri)))
                    .unwrap()
            }),
        )
        .route(
            "/luong",
            get(|| async {
                let khuc = stream::unfold(0, |i| async move {
                    match i {
                        0 => {}
                        1 => tokio::time::sleep(Duration::from_secs(1)).await,
                        _ => return None,
                    }
                    Some((Ok::<_, std::io::Error>(Bytes::from(format!("id: {i}\n\n"))), i + 1))
                });
                Response::builder()
                    .header("content-type", "text/event-stream")
                    .body(Body::from_stream(khuc))
                    .unwrap()
            }),
        )
        .route(
            "/mai",
            get(|State(t): State<Arc<Thay>>| async move {
                let khuc = stream::unfold(KhiBo(t), |k| async move {
                    tokio::time::sleep(Duration::from_millis(50)).await;
                    Some((Ok::<_, std::io::Error>(Bytes::from_static(b": ping\n\n")), k))
                });
                Body::from_stream(khuc)
            }),
        )
        .route(
            "/cho",
            get(|State(t): State<Arc<Thay>>| async move {
                let _k = KhiBo(Arc::clone(&t));
                t.so_lan.fetch_add(1, Ordering::SeqCst);
                std::future::pending::<()>().await;
            }),
        )
        .route(
            "/dut",
            get(|| async {
                let khuc = stream::unfold(0, |i| async move {
                    if i == 0 {
                        return Some((Ok(Bytes::from_static(b"mot nua")), 1));
                    }
                    tokio::time::sleep(Duration::from_millis(200)).await;
                    Some((Err(std::io::Error::other("đứt")), 2))
                });
                Response::builder()
                    .header("content-length", "100")
                    .body(Body::from_stream(khuc))
                    .unwrap()
            }),
        )
        .route(
            "/nhan",
            any(|State(t): State<Arc<Thay>>, than: Body| async move {
                let mut than = than;
                loop {
                    match std::future::poll_fn(|cx| std::pin::Pin::new(&mut than).poll_frame(cx)).await {
                        None => return "xong",
                        Some(Ok(f)) => {
                            t.byte_than.fetch_add(f.data_ref().map_or(0, Bytes::len), Ordering::SeqCst);
                        }
                        Some(Err(_)) => {
                            t.than_loi.store(true, Ordering::SeqCst);
                            return "đứt";
                        }
                    }
                }
            }),
        )
        .route(
            "/som",
            // như uvicorn: trả lời ngay, phần thân còn lại đọc rồi bỏ (không đóng kết nối khi còn byte chưa đọc)
            any(|yc: Request<Body>| async move {
                tokio::spawn(to_bytes(yc.into_body(), usize::MAX));
                (StatusCode::PAYLOAD_TOO_LARGE, "câu của Python")
            }),
        )
        .route(
            "/206",
            get(|yc: Request<Body>| async move {
                let khoang = yc
                    .headers()
                    .get("range")
                    .and_then(|v| v.to_str().ok())
                    .unwrap_or_default()
                    .to_string();
                Response::builder()
                    .status(206)
                    .header("content-range", "bytes 2-4/10")
                    .header("accept-ranges", "bytes")
                    .header("x-khoang", khoang)
                    .body(Body::from("abc"))
                    .unwrap()
            }),
        )
        .with_state(Arc::clone(&thay));
    let nghe = TcpListener::bind("127.0.0.1:0").await.unwrap();
    let dia_chi = nghe.local_addr().unwrap();
    tokio::spawn(async move { axum::serve(nghe, r).await.unwrap() });
    (dia_chi, thay)
}

fn khach() -> Client<HttpConnector, Body> {
    Client::builder(TokioExecutor::new()).build_http()
}

async fn cho(dk: impl Fn() -> bool) -> bool {
    let het = Instant::now() + Duration::from_secs(5);
    while !dk() && Instant::now() < het {
        tokio::time::sleep(Duration::from_millis(20)).await;
    }
    dk()
}

async fn chu(tl: Response<hyper::body::Incoming>) -> String {
    String::from_utf8(to_bytes(Body::new(tl.into_body()), usize::MAX).await.unwrap().to_vec()).unwrap()
}

async fn khuc_dau(than: &mut hyper::body::Incoming) -> Option<Result<Bytes, hyper::Error>> {
    let f = std::future::poll_fn(|cx| std::pin::Pin::new(&mut *than).poll_frame(cx)).await;
    f.map(|r| r.map(|f| f.into_data().unwrap_or_default()))
}

const GIO: Duration = Duration::from_secs(30);

#[tokio::test]
async fn yeu_cau_va_tra_loi_nguyen_ven() {
    let (sau, thay) = phia_sau().await;
    let cua = bat_cua(sau, GIO).await;
    for pt in ["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"] {
        let yc = Request::builder()
            .method(pt)
            .uri(format!("http://{}/noi-lai?a=%2F&b=+x&c&%C4%91=1&a=2", cua.dia_chi))
            .header("host", "app.banin.id.vn")
            .header("x-forwarded-for", "203.0.113.9")
            .header("x-forwarded-proto", "https")
            .header("x-forwarded-host", "app.banin.id.vn")
            .header("authorization", "Bearer abc")
            .header("x-lap", "1")
            .header("x-lap", "2")
            .header("connection", "x-chang")
            .header("x-chang", "bỏ".as_bytes())
            .header("te", "trailers")
            .body(if pt == "GET" { Body::empty() } else { Body::from("12345") })
            .unwrap();
        let tl = khach().request(yc).await.unwrap();
        assert_eq!(tl.status(), 200);
        assert_eq!(tl.headers().get_all("set-cookie").iter().count(), 2);
        assert!(tl.headers().get("x-rieng").is_none() && tl.headers().get("x-banin-cua").is_none());
        let t = chu(tl).await;
        assert!(t.starts_with(&format!("{pt} /noi-lai?a=%2F&b=+x&c&%C4%91=1&a=2\n")), "{t}");
        for dong in [
            "host: app.banin.id.vn",
            "x-forwarded-for: 203.0.113.9",
            "x-forwarded-proto: https",
            "x-lap: 1\nx-lap: 2",
            "authorization: Bearer abc",
        ] {
            assert!(t.contains(&format!("{dong}\n")), "thiếu {dong}: {t}");
        }
        for bo in ["x-chang", "te:", "transfer-encoding"] {
            assert!(!t.contains(bo), "còn {bo}: {t}");
        }
        assert!(t.ends_with(if pt == "GET" { "than: 0\n" } else { "than: 5\n" }), "{t}");
    }
    let tl = khach()
        .request(
            Request::head(format!("http://{}/noi-lai", cua.dia_chi))
                .body(Body::empty())
                .unwrap(),
        )
        .await
        .unwrap();
    assert!(tl.status() == 200 && tl.headers()["content-length"] != "0");
    assert_eq!(thay.so_lan.load(Ordering::SeqCst), 7);
}

#[tokio::test]
async fn ma_yeu_cau_sang_python_va_tra_lai() {
    let (sau, _) = phia_sau().await;
    let cua = bat_cua(sau, GIO).await;
    for (gui, giu) in [
        (None, false),
        (Some("ab-1.C_2"), true),
        (Some("có dấu"), false),
        (Some("a b"), false),
    ] {
        let mut yc = Request::get(format!("http://{}/noi-lai", cua.dia_chi));
        if let Some(g) = gui {
            yc = yc.header("x-request-id", g.as_bytes());
        }
        let tl = khach().request(yc.body(Body::empty()).unwrap()).await.unwrap();
        let ma = tl.headers()["x-request-id"].to_str().unwrap().to_string();
        assert_eq!(tl.headers().get_all("x-request-id").iter().count(), 1);
        if giu {
            assert_eq!(Some(ma.as_str()), gui);
        } else {
            assert!(ma.len() == 16 && ma.bytes().all(|b| b.is_ascii_hexdigit()), "{ma}");
        }
        let t = chu(tl).await;
        assert!(
            t.contains(&format!("x-request-id: {ma}\n")),
            "Python phải nhận đúng mã của cửa: {t}"
        );
    }
}

#[tokio::test]
async fn khoang_byte_206() {
    let (sau, _) = phia_sau().await;
    let cua = bat_cua(sau, GIO).await;
    let yc = Request::get(format!("http://{}/206", cua.dia_chi))
        .header("range", "bytes=2-4")
        .body(Body::empty())
        .unwrap();
    let tl = khach().request(yc).await.unwrap();
    assert_eq!(
        (
            tl.status().as_u16(),
            &tl.headers()["content-range"],
            &tl.headers()["content-length"]
        ),
        (206, &"bytes 2-4/10".parse().unwrap(), &"3".parse().unwrap())
    );
    assert_eq!(tl.headers()["x-khoang"], "bytes=2-4");
    assert_eq!(chu(tl).await, "abc");
}

#[tokio::test]
async fn luong_su_kien_khong_bi_dem() {
    let (sau, _) = phia_sau().await;
    let cua = bat_cua(sau, GIO).await;
    let luc = Instant::now();
    let mut than = khach()
        .get(format!("http://{}/luong", cua.dia_chi).parse().unwrap())
        .await
        .unwrap()
        .into_body();
    assert_eq!(khuc_dau(&mut than).await.unwrap().unwrap(), "id: 0\n\n");
    assert!(luc.elapsed() < Duration::from_millis(700), "khúc đầu về sau {:?}", luc.elapsed());
    assert_eq!(khuc_dau(&mut than).await.unwrap().unwrap(), "id: 1\n\n");
    assert!(luc.elapsed() >= Duration::from_millis(900));
    assert!(khuc_dau(&mut than).await.is_none());
}

#[tokio::test]
async fn nguoi_goi_ngat_thi_phia_sau_ngat_theo() {
    let (sau, thay) = phia_sau().await;
    let cua = bat_cua(sau, GIO).await;
    // giữa luồng
    let kh = khach();
    let mut than = kh
        .get(format!("http://{}/mai", cua.dia_chi).parse().unwrap())
        .await
        .unwrap()
        .into_body();
    assert!(khuc_dau(&mut than).await.unwrap().is_ok());
    assert!(!thay.da_ngat.load(Ordering::SeqCst));
    drop(than);
    drop(kh);
    assert!(cho(|| thay.da_ngat.load(Ordering::SeqCst)).await, "phía sau vẫn gửi luồng");
    // đang chờ trả lời
    thay.da_ngat.store(false, Ordering::SeqCst);
    let mut s = tokio::net::TcpStream::connect(cua.dia_chi).await.unwrap();
    s.write_all(b"GET /cho HTTP/1.1\r\nHost: x\r\n\r\n").await.unwrap();
    assert!(cho(|| thay.so_lan.load(Ordering::SeqCst) == 1).await);
    drop(s);
    assert!(cho(|| thay.da_ngat.load(Ordering::SeqCst)).await, "phía sau vẫn chạy yêu cầu đã bỏ");
    // đang gửi thân
    let mut s = tokio::net::TcpStream::connect(cua.dia_chi).await.unwrap();
    s.write_all(b"PUT /nhan HTTP/1.1\r\nHost: x\r\nContent-Length: 1000\r\n\r\nabc")
        .await
        .unwrap();
    assert!(
        cho(|| thay.byte_than.load(Ordering::SeqCst) == 3).await,
        "thân phải tới ngay, không chờ đủ"
    );
    drop(s);
    assert!(
        cho(|| thay.than_loi.load(Ordering::SeqCst)).await,
        "phía sau không biết thân bị đứt"
    );
}

#[tokio::test]
async fn phia_sau_dut_giua_chung_thi_nguoi_goi_biet() {
    let (sau, _) = phia_sau().await;
    let cua = bat_cua(sau, GIO).await;
    let mut than = khach()
        .get(format!("http://{}/dut", cua.dia_chi).parse().unwrap())
        .await
        .unwrap()
        .into_body();
    let mut loi = false;
    while let Some(k) = khuc_dau(&mut than).await {
        loi |= k.is_err();
        if loi {
            break;
        }
    }
    assert!(loi, "thân thiếu mà người gọi không thấy lỗi");
}

#[tokio::test]
async fn than_lon_di_tung_khuc() {
    let (sau, thay) = phia_sau().await;
    let cua = bat_cua(sau, GIO).await;
    let khuc = stream::iter((0..256).map(|_| Ok::<_, std::io::Error>(Bytes::from(vec![7u8; 128 * 1024]))));
    let yc = Request::put(format!("http://{}/nhan", cua.dia_chi))
        .header("authorization", "Bearer x")
        .body(Body::from_stream(khuc))
        .unwrap();
    assert_eq!(chu(khach().request(yc).await.unwrap()).await, "xong");
    assert_eq!(thay.byte_than.load(Ordering::SeqCst), 32 * 1024 * 1024);
}

#[tokio::test]
async fn than_qua_tran() {
    let (sau, thay) = phia_sau().await;
    let cua = bat_cua(sau, GIO).await;
    let url = format!("http://{}/nhan", cua.dia_chi);
    let lon = || vec![1u8; 1024 * 1024 + 1];
    // có Content-Length: không tới phía sau
    let yc = Request::post(&url)
        .header("origin", "http://tauri.localhost")
        .body(Body::from(lon()))
        .unwrap();
    let tl = khach().request(yc).await.unwrap();
    assert_eq!(
        (tl.status(), &tl.headers()["access-control-allow-origin"]),
        (StatusCode::PAYLOAD_TOO_LARGE, &"http://tauri.localhost".parse().unwrap())
    );
    assert_eq!(chu(tl).await, r#"{"loi":"Yêu cầu quá lớn (tối đa 1 MB).","ma":"qua_lon"}"#);
    assert_eq!(thay.byte_than.load(Ordering::SeqCst), 0);
    // không khai độ dài
    let khuc = || stream::iter((0..40).map(|_| Ok::<_, std::io::Error>(Bytes::from(vec![7u8; 64 * 1024]))));
    let tl = khach()
        .request(Request::post(&url).body(Body::from_stream(khuc())).unwrap())
        .await
        .unwrap();
    assert_eq!(tl.status(), StatusCode::PAYLOAD_TOO_LARGE);
    // có đăng nhập: trần 300 MB
    let yc = Request::post(&url)
        .header("authorization", "Bearer x")
        .body(Body::from(lon()))
        .unwrap();
    assert_eq!(khach().request(yc).await.unwrap().status(), 200);
    // phía sau tự từ chối khi chưa đọc thân: trả lời của nó tới được người gọi
    for _ in 0..20 {
        let yc = Request::post(format!("http://{}/som", cua.dia_chi))
            .header("authorization", "Bearer x")
            .body(Body::from(vec![1u8; 200_000]))
            .unwrap();
        let tl = khach().request(yc).await.unwrap();
        assert_eq!(tl.status(), StatusCode::PAYLOAD_TOO_LARGE);
        assert_eq!(chu(tl).await, "câu của Python");
    }
}

#[tokio::test]
async fn phia_sau_chet_hay_qua_lau() {
    let trong = TcpListener::bind("127.0.0.1:0").await.unwrap();
    let dia_chi = trong.local_addr().unwrap();
    drop(trong);
    let cua = bat_cua(dia_chi, GIO).await;
    let tl = khach()
        .get(format!("http://{}/api/v1/khac", cua.dia_chi).parse().unwrap())
        .await
        .unwrap();
    assert_eq!(
        (tl.status(), &tl.headers()["content-type"]),
        (StatusCode::BAD_GATEWAY, &"application/json".parse().unwrap())
    );

    let (sau, _) = phia_sau().await;
    let cua = bat_cua(sau, Duration::from_millis(300)).await;
    let tl = khach().get(format!("http://{}/cho", cua.dia_chi).parse().unwrap()).await.unwrap();
    assert_eq!(tl.status(), StatusCode::GATEWAY_TIMEOUT);
}

/// Python đóng kết nối giữ sẵn đúng lúc cửa dùng lại nó: GET được gửi lại, người gọi không thấy lỗi.
#[tokio::test]
async fn get_gui_lai_khi_ket_noi_giu_san_bi_dong() {
    let nghe = TcpListener::bind("127.0.0.1:0").await.unwrap();
    let sau = nghe.local_addr().unwrap();
    tokio::spawn(async move {
        let mut lan = 0;
        loop {
            let (mut s, _) = nghe.accept().await.unwrap();
            lan += 1;
            let mot_lan = lan == 1;
            tokio::spawn(async move {
                let mut b = [0; 4096];
                let mut so = 0;
                while s.read(&mut b).await.unwrap_or(0) > 0 {
                    so += 1;
                    if mot_lan && so == 2 {
                        return; // đóng không trả lời
                    }
                    s.write_all(b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\n\r\nok").await.unwrap();
                }
            });
        }
    });
    let cua = bat_cua(sau, GIO).await;
    for _ in 0..3 {
        let tl = khach().get(format!("http://{}/x", cua.dia_chi).parse().unwrap()).await.unwrap();
        assert_eq!((tl.status().as_u16(), chu(tl).await), (200, "ok".to_string()));
    }
}

#[tokio::test]
async fn tat_em() {
    let (sau, _) = phia_sau().await;
    let mut cua = bat_cua(sau, GIO).await;
    let kh = khach();
    // yêu cầu đang dở được làm nốt, kết nối mới bị từ chối, luồng mở mãi bị cắt sau vài giây
    let mut than = kh
        .get(format!("http://{}/luong", cua.dia_chi).parse().unwrap())
        .await
        .unwrap()
        .into_body();
    let mai = kh.get(format!("http://{}/mai", cua.dia_chi).parse().unwrap()).await.unwrap();
    let luc = Instant::now();
    let _ = cua.tat.take().unwrap().send(());
    tokio::time::sleep(Duration::from_millis(100)).await;
    assert!(tokio::net::TcpStream::connect(cua.dia_chi).await.is_err());
    assert!(khuc_dau(&mut than).await.unwrap().is_ok());
    assert_eq!(khuc_dau(&mut than).await.unwrap().unwrap(), "id: 1\n\n");
    cua.xong.await.unwrap();
    assert!(
        luc.elapsed() > Duration::from_secs(4) && luc.elapsed() < Duration::from_secs(7),
        "{:?}",
        luc.elapsed()
    );
    drop(mai);
}

/// Tuyến của cửa gặp CSDL chết: chuyển sang phía sau.
#[tokio::test]
async fn csdl_chet_thi_ve_phia_sau() {
    let nghe = TcpListener::bind("127.0.0.1:0").await.unwrap();
    let sau = nghe.local_addr().unwrap();
    let r = Router::new().fallback(any(|| async { "Python" }));
    tokio::spawn(async move { axum::serve(nghe, r).await.unwrap() });
    let cua = bat_cua(sau, GIO).await;
    let goi = |duong: &str, dau: Option<&str>| {
        let mut yc = Request::get(format!("http://{}{duong}", cua.dia_chi));
        if let Some(d) = dau {
            yc = yc.header("authorization", d);
        }
        khach().request(yc.body(Body::empty()).unwrap())
    };
    assert_eq!(chu(goi("/api/v1/toi", Some("Bearer abc")).await.unwrap()).await, "Python");
    // không cần CSDL: bản Rust trả lời
    let tl = goi("/api/v1/toi", None).await.unwrap();
    assert_eq!(
        (tl.status(), &tl.headers()["x-banin-cua"]),
        (StatusCode::UNAUTHORIZED, &"rust".parse().unwrap())
    );
    assert_eq!(chu(goi("/api/v1/toi?x=1", Some("Bearer abc")).await.unwrap()).await, "Python");
    assert_eq!(chu(goi("/api/v1/viec/1%32", None).await.unwrap()).await, "Python");
}

/// Tải tệp lớn trên mạng chậm: hạn chờ Python tính từ khúc thân cuối, không tính thời gian tải lên (uvicorn không có hạn này).
#[tokio::test]
async fn tai_len_cham_khong_bi_cat() {
    let (sau, thay) = phia_sau().await;
    let cua = bat_cua(sau, Duration::from_millis(500)).await;
    let khuc = stream::unfold(0, |i| async move {
        if i == 8 {
            return None;
        }
        tokio::time::sleep(Duration::from_millis(200)).await;
        Some((Ok::<_, std::io::Error>(Bytes::from(vec![7u8; 1000])), i + 1))
    });
    let yc = Request::put(format!("http://{}/nhan", cua.dia_chi))
        .header("authorization", "Bearer x")
        .header("content-length", "8000")
        .body(Body::from_stream(khuc))
        .unwrap();
    let tl = khach().request(yc).await.unwrap();
    assert_eq!((tl.status(), chu(tl).await), (StatusCode::OK, "xong".to_string()));
    assert_eq!(thay.byte_than.load(Ordering::SeqCst), 8000);
}

/// Chế độ so: trả lời của Python lớn hơn phần cửa giữ lại để so thì người dùng vẫn nhận đủ, không thành 502.
#[tokio::test]
async fn so_tra_loi_lon_van_nguyen_ven() {
    const CO: usize = 17 * 1024 * 1024;
    let nghe = TcpListener::bind("127.0.0.1:0").await.unwrap();
    let sau = nghe.local_addr().unwrap();
    let r = Router::new().fallback(any(|| async { vec![b'a'; CO] }));
    tokio::spawn(async move { axum::serve(nghe, r).await.unwrap() });
    let mut ch = cau_hinh(sau, GIO);
    ch.cong_tac = "so *".into();
    let cua = bat_cua_voi(ch).await;
    let tl = khach()
        .get(format!("http://{}/api/v1/web/ban", cua.dia_chi).parse().unwrap())
        .await
        .unwrap();
    assert_eq!(tl.status(), StatusCode::OK);
    let b = to_bytes(Body::new(tl.into_body()), usize::MAX).await.unwrap();
    assert!(b.len() == CO && b.iter().all(|&x| x == b'a'));
}
