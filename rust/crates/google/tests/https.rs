//! `Https` và `ThuLai` trên máy chủ giả: lỗi mạng mang tên lớp lỗi requests, thử lại 429 / 5xx / 403 hạn mức như drive_rest.

#![allow(clippy::unwrap_used, clippy::panic)] // hàm phụ của test nằm ngoài #[test]

mod chung;

use std::sync::Arc;
use std::sync::atomic::{AtomicUsize, Ordering};
use std::time::{Duration, Instant};

use chung::{TraLoi, chay, cong_dong, ngu_ghi};
use google::{CauHinh, Goc, Https, KieuMang, Loi, ThuLai, YeuCau};
use serde_json::json;

fn thu_lai_gia() -> (ThuLai, Arc<std::sync::Mutex<Vec<Duration>>>) {
    let (ngu, ghi) = ngu_ghi();
    (ThuLai { ngu, ..ThuLai::default() }, ghi)
}

#[tokio::test]
async fn gui_nhan_header_than_query() {
    let may = chay(|y, _| {
        assert_eq!(y.phuong_thuc, "POST");
        assert_eq!(y.duong_dan, "/drive/v3/files?fields=id%2Cname");
        assert_eq!(y.header("content-type"), Some("application/json"));
        assert_eq!(y.header("x-thu"), Some("1"));
        assert_eq!(y.than, br#"{"name":"a"}"#);
        TraLoi::json(200, json!({"id": "x"})).header("X-Tra", "2")
    })
    .await;
    let h = may.https();
    let y = YeuCau::post(format!("{}/drive/v3/files", h.goc().www))
        .query([("fields", "id,name")])
        .header("X-Thu", "1")
        .json(&json!({"name": "a"}));
    let p = h.gui(y).await.unwrap();
    assert_eq!(p.ma, 200);
    assert_eq!(p.header_chu("x-tra"), Some("2"));
    assert_eq!(p.json().unwrap(), json!({"id": "x"}));
}

#[tokio::test]
async fn ma_loi_http_khong_phai_err() {
    let may = chay(|_, _| TraLoi::moi(404, "không có")).await;
    let p = may.https().gui(YeuCau::get(format!("{}/a", may.goc))).await.unwrap();
    assert_eq!(p.ma, 404);
    assert_eq!(p.chu(), "không có");
}

#[tokio::test]
async fn khong_ket_noi_duoc_la_connection_error() {
    let goc = cong_dong().await;
    let h = Https::moi(CauHinh {
        goc: Goc::mot_cho(&goc),
        ..CauHinh::default()
    })
    .unwrap();
    match h.gui(YeuCau::get(format!("{goc}/a"))).await {
        Err(Loi::Mang {
            kieu: KieuMang::ConnectionError,
            da_nhan_header: false,
            ..
        }) => {}
        khac => panic!("{khac:?}"),
    }
}

#[tokio::test]
async fn cho_byte_qua_lau_la_read_timeout() {
    let may = chay(|_, _| TraLoi::moi(200, "x").cho(Duration::from_secs(3))).await;
    let h = may.https_voi(|c| c.doc = Duration::from_millis(300));
    match h.gui(YeuCau::get(format!("{}/a", may.goc))).await {
        Err(Loi::Mang {
            kieu: KieuMang::ReadTimeout,
            ..
        }) => {}
        khac => panic!("{khac:?}"),
    }
}

#[tokio::test]
async fn bat_tay_tls_hong_la_ssl_error() {
    // máy "HTTPS" trả lời chữ thường ngay khi nối: rustls đọc được bản ghi TLS hỏng
    let nghe = tokio::net::TcpListener::bind("127.0.0.1:0").await.unwrap();
    let dc = nghe.local_addr().unwrap();
    tokio::spawn(async move {
        use tokio::io::{AsyncReadExt, AsyncWriteExt};
        while let Ok((mut s, _)) = nghe.accept().await {
            tokio::spawn(async move {
                // nhận ClientHello rồi mới trả, giữ kết nối mở (đóng ngay thì Windows gửi RST → thành ConnectionError)
                let mut buf = [0u8; 4096];
                let _ = s.read(&mut buf).await;
                let _ = s.write_all(b"HTTP/1.1 400 Bad Request\r\nContent-Length: 0\r\n\r\n").await;
                tokio::time::sleep(Duration::from_secs(5)).await;
            });
        }
    });
    let h = Https::moi(CauHinh::default()).unwrap();
    match h.gui(YeuCau::get(format!("https://{dc}/a"))).await {
        Err(Loi::Mang {
            kieu: KieuMang::SSLError,
            chi_tiet,
            ..
        }) => assert!(!chi_tiet.is_empty()),
        khac => panic!("{khac:?}"),
    }
}

#[tokio::test]
async fn tran_luot_dong_thoi() {
    // 6 lượt × 150 ms với trần 2 lượt cùng lúc: ít nhất 3 đợt nối nhau (không trần thì ~150 ms)
    let may = chay(|_, _| TraLoi::moi(200, "").cho(Duration::from_millis(150))).await;
    let h = may.https_voi(|c| c.so_luong = 2);
    let bd = Instant::now();
    let viec: Vec<_> = (0..6)
        .map(|_| {
            let (h, url) = (h.clone(), format!("{}/a", may.goc));
            tokio::spawn(async move { h.gui(YeuCau::get(url)).await.map(|p| p.ma) })
        })
        .collect();
    for v in viec {
        assert_eq!(v.await.unwrap().unwrap(), 200);
    }
    assert!(bd.elapsed() >= Duration::from_millis(440), "{:?}", bd.elapsed());
}

#[tokio::test]
async fn thu_lai_429_theo_retry_after() {
    let may = chay(|_, i| {
        if i == 0 {
            TraLoi::moi(429, "").header("Retry-After", "3")
        } else {
            TraLoi::moi(200, "ok")
        }
    })
    .await;
    let (t, ghi) = thu_lai_gia();
    let h = may.https();
    let url = format!("{}/a", may.goc);
    let p = t.chay(&[200], || h.gui(YeuCau::get(&url))).await.unwrap();
    assert_eq!(p.chu(), "ok");
    assert_eq!(may.da_nhan().len(), 2);
    assert_eq!(*ghi.lock().unwrap(), vec![Duration::from_secs(3)]);
}

#[tokio::test]
async fn thu_lai_5xx_cho_mu_hai() {
    let may = chay(|_, i| {
        if i < 3 {
            TraLoi::moi([500, 503, 502][i], "")
        } else {
            TraLoi::moi(204, "")
        }
    })
    .await;
    let (t, ghi) = thu_lai_gia();
    let h = may.https();
    let url = format!("{}/a", may.goc);
    let p = t.chay(&[200, 204], || h.gui(YeuCau::get(&url))).await.unwrap();
    assert_eq!(p.ma, 204);
    let cho: Vec<f64> = ghi.lock().unwrap().iter().map(Duration::as_secs_f64).collect();
    assert_eq!(cho.len(), 3);
    for (lan, d) in cho.iter().enumerate() {
        let co_so = 2f64.powi(lan as i32);
        assert!(*d >= co_so && *d < co_so + 1.0, "lần {lan}: {d}");
    }
}

#[tokio::test]
async fn thu_lai_403_han_muc_con_403_quyen_thi_thoi() {
    let may = chay(|_, i| {
        let ly_do = if i == 0 {
            "userRateLimitExceeded"
        } else {
            "insufficientFilePermissions"
        };
        TraLoi::json(403, json!({"error": {"errors": [{"reason": ly_do}], "code": 403}}))
    })
    .await;
    let (t, ghi) = thu_lai_gia();
    let h = may.https();
    let url = format!("{}/a", may.goc);
    match t.chay(&[200], || h.gui(YeuCau::get(&url))).await {
        Err(Loi::Http {
            ma: 403,
            ly_do: Some(l),
            chi_tiet,
        }) => {
            assert_eq!(l, "insufficientFilePermissions");
            assert!(chi_tiet.contains("insufficientFilePermissions"));
        }
        khac => panic!("{khac:?}"),
    }
    assert_eq!(may.da_nhan().len(), 2);
    assert_eq!(ghi.lock().unwrap().len(), 1);
}

#[tokio::test]
async fn loi_4xx_khac_khong_thu_lai() {
    let may = chay(|_, _| TraLoi::json(404, json!({"error": {"errors": [{"reason": "notFound"}]}}))).await;
    let (t, ghi) = thu_lai_gia();
    let h = may.https();
    let url = format!("{}/a", may.goc);
    assert!(matches!(
        t.chay(&[200], || h.gui(YeuCau::get(&url))).await,
        Err(Loi::Http { ma: 404, .. })
    ));
    assert_eq!(may.da_nhan().len(), 1);
    assert!(ghi.lock().unwrap().is_empty());
}

#[tokio::test]
async fn het_8_lan_429_la_qua_han_muc() {
    let may = chay(|_, _| TraLoi::moi(429, "chậm lại")).await;
    let (t, ghi) = thu_lai_gia();
    let h = may.https();
    let url = format!("{}/a", may.goc);
    match t.chay(&[200], || h.gui(YeuCau::get(&url))).await {
        Err(Loi::HetLanThu {
            so_lan: 8,
            han_muc: true,
            cuoi,
        }) => assert!(matches!(*cuoi, Loi::Http { ma: 429, .. })),
        khac => panic!("{khac:?}"),
    }
    assert_eq!(may.da_nhan().len(), 8);
    // như drive_rest: lần cuối hỏng vẫn chờ một lượt
    assert_eq!(ghi.lock().unwrap().len(), 8);
}

#[tokio::test]
async fn het_lan_vi_mat_mang() {
    let goc = cong_dong().await;
    let h = Https::moi(CauHinh {
        goc: Goc::mot_cho(&goc),
        ..CauHinh::default()
    })
    .unwrap();
    let (t, ghi) = thu_lai_gia();
    let t = ThuLai { so_lan: 3, ..t };
    let url = format!("{goc}/a");
    match t.chay(&[200], || h.gui(YeuCau::get(&url))).await {
        Err(Loi::HetLanThu {
            so_lan: 3,
            han_muc: false,
            cuoi,
        }) => {
            assert!(matches!(
                *cuoi,
                Loi::Mang {
                    kieu: KieuMang::ConnectionError,
                    ..
                }
            ))
        }
        khac => panic!("{khac:?}"),
    }
    assert_eq!(ghi.lock().unwrap().len(), 3);
}

#[tokio::test]
async fn mat_mang_roi_co_lai() {
    let may = chay(|_, _| TraLoi::moi(200, "ok")).await;
    let goc_dong = cong_dong().await;
    let h = may.https();
    let (t, _) = thu_lai_gia();
    let lan = AtomicUsize::new(0);
    let p = t
        .chay(&[200], || {
            let url = if lan.fetch_add(1, Ordering::SeqCst) == 0 {
                format!("{goc_dong}/a")
            } else {
                format!("{}/a", may.goc)
            };
            h.gui(YeuCau::get(url))
        })
        .await
        .unwrap();
    assert_eq!(p.chu(), "ok");
}
