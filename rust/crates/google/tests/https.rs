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

// ---- Kiểm chéo PR #737: kiểm chứng thư thật sự bật ----

/// TLV DER.
fn der(tag: u8, noi_dung: &[u8]) -> Vec<u8> {
    let mut ra = vec![tag];
    let n = noi_dung.len();
    if n < 0x80 {
        ra.push(n as u8);
    } else if n < 0x100 {
        ra.extend([0x81, n as u8]);
    } else {
        ra.extend([0x82, (n >> 8) as u8, n as u8]);
    }
    ra.extend_from_slice(noi_dung);
    ra
}

/// Chứng thư X.509 v3 tự ký (ECDSA P-256, SAN IP 127.0.0.1) → (chứng thư DER, khóa PKCS#8 DER).
fn chung_thu_tu_ky() -> (Vec<u8>, Vec<u8>) {
    use graviola::hashing::Sha256;
    use graviola::signing::ecdsa::{P256, SigningKey};
    let khoa = SigningKey::<P256>::generate().unwrap();
    let mut buf = [0u8; 256];
    let spki = khoa.to_spki_der(&mut buf).unwrap().to_vec();
    let ecdsa_sha256 = der(0x30, &der(0x06, &[0x2a, 0x86, 0x48, 0xce, 0x3d, 0x04, 0x03, 0x02]));
    let ten = der(
        0x30,
        &der(0x31, &der(0x30, &[der(0x06, &[0x55, 0x04, 0x03]), der(0x0c, b"thu")].concat())),
    );
    let han = der(0x30, &[der(0x17, b"250101000000Z"), der(0x17, b"491231235959Z")].concat());
    let san = der(
        0x30,
        &[der(0x06, &[0x55, 0x1d, 0x11]), der(0x04, &der(0x30, &der(0x87, &[127, 0, 0, 1])))].concat(),
    );
    let tbs = der(
        0x30,
        &[
            der(0xa0, &der(0x02, &[2])),
            der(0x02, &[1]),
            ecdsa_sha256.clone(),
            ten.clone(),
            han,
            ten,
            spki,
            der(0xa3, &der(0x30, &san)),
        ]
        .concat(),
    );
    let mut sb = [0u8; 128];
    let chu_ky = khoa.sign_asn1::<Sha256>(&[&tbs], &mut sb).unwrap().to_vec();
    let mut bit = vec![0u8];
    bit.extend_from_slice(&chu_ky);
    let cert = der(0x30, &[tbs, ecdsa_sha256, der(0x03, &bit)].concat());
    let mut kb = [0u8; 256];
    (cert, khoa.to_pkcs8_der(&mut kb).unwrap().to_vec())
}

/// Máy chủ HTTPS thử trên 127.0.0.1 dùng chứng thư tự ký; trả 200 "ok".
async fn may_tls(cert: Vec<u8>, khoa: Vec<u8>) -> std::net::SocketAddr {
    use rustls::pki_types::{CertificateDer, PrivateKeyDer, PrivatePkcs8KeyDer};
    use tokio::io::{AsyncReadExt, AsyncWriteExt};
    let mut cfg = rustls::ServerConfig::builder_with_provider(Arc::new(rustls_graviola::default_provider()))
        .with_safe_default_protocol_versions()
        .unwrap()
        .with_no_client_auth()
        .with_single_cert(
            vec![CertificateDer::from(cert)],
            PrivateKeyDer::Pkcs8(PrivatePkcs8KeyDer::from(khoa)),
        )
        .unwrap();
    cfg.alpn_protocols = vec![b"http/1.1".to_vec()];
    let nhan = tokio_rustls::TlsAcceptor::from(Arc::new(cfg));
    let nghe = tokio::net::TcpListener::bind("127.0.0.1:0").await.unwrap();
    let dc = nghe.local_addr().unwrap();
    tokio::spawn(async move {
        while let Ok((s, _)) = nghe.accept().await {
            let nhan = nhan.clone();
            tokio::spawn(async move {
                let Ok(mut s) = nhan.accept(s).await else { return };
                let mut buf = [0u8; 4096];
                let _ = s.read(&mut buf).await;
                let _ = s
                    .write_all(b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\nConnection: close\r\n\r\nok")
                    .await;
                let _ = s.shutdown().await;
            });
        }
    });
    dc
}

#[tokio::test]
async fn chung_thu_khong_thuoc_goc_mozilla_bi_tu_choi() {
    let (cert, khoa) = chung_thu_tu_ky();
    let dc = may_tls(cert.clone(), khoa).await;

    // đối chứng: máy khách tin chính chứng thư này thì bắt tay được và nhận 200 — chứng thư thử hợp lệ
    let mut goc = rustls::RootCertStore::empty();
    goc.add(rustls::pki_types::CertificateDer::from(cert)).unwrap();
    let cfg = rustls::ClientConfig::builder_with_provider(Arc::new(rustls_graviola::default_provider()))
        .with_safe_default_protocol_versions()
        .unwrap()
        .with_root_certificates(goc)
        .with_no_client_auth();
    let kh = reqwest::Client::builder().tls_backend_preconfigured(cfg).build().unwrap();
    let r = kh.get(format!("https://{dc}/a")).send().await.unwrap();
    assert_eq!(r.status().as_u16(), 200);

    // Https thật (gốc Mozilla nhúng) phải từ chối: SSLError, không gửi yêu cầu
    let h = Https::moi(CauHinh::default()).unwrap();
    match h.gui(YeuCau::get(format!("https://{dc}/a"))).await {
        Err(Loi::Mang {
            kieu: KieuMang::SSLError,
            chi_tiet,
            ..
        }) => assert!(chi_tiet.contains("UnknownIssuer"), "{chi_tiet}"),
        khac => panic!("{khac:?}"),
    }
}

#[tokio::test]
async fn tu_choi_cleartext_ngoai_may_gia() {
    let h = Https::moi(CauHinh::default()).unwrap();
    for url in [
        "http://www.googleapis.com/drive/v3/files",
        "http://127.0.0.1.evil.example:8080/a",
        "http://localhost.evil.example:8080/a",
        "ftp://www.googleapis.com/a",
    ] {
        match h.gui(YeuCau::get(url)).await {
            Err(Loi::CauHinh(c)) => assert!(c.contains("cleartext"), "{c}"),
            khac => panic!("{url}: {khac:?}"),
        }
    }
    // gui_tep cũng chặn trước khi tạo tệp đích
    let dich = std::env::temp_dir().join("banin-cleartext-khong-duoc-tao.bin");
    let _ = std::fs::remove_file(&dich);
    assert!(matches!(
        h.gui_tep(YeuCau::get("http://www.googleapis.com/a"), &dich).await,
        Err(Loi::CauHinh(_))
    ));
    assert!(!dich.exists());
}

#[tokio::test]
async fn than_vuot_tran_16mib_bi_chan_1029() {
    // #1029: đúng trần đọc trọn như cũ, hơn trần một byte (Content-Length khai đúng) thì lỗi đã nhận header.
    let may = chay(|y, _| {
        let n = if y.duong_dan == "/dung-tran" {
            google::TRAN_THAN
        } else {
            google::TRAN_THAN + 1
        };
        TraLoi {
            ma: 200,
            header: Vec::new(),
            than: vec![b'x'; n],
            cho: Duration::ZERO,
        }
    })
    .await;
    let p = may.https().gui(YeuCau::get(format!("{}/dung-tran", may.goc))).await.unwrap();
    assert_eq!(p.than.len(), google::TRAN_THAN);
    match may.https().gui(YeuCau::get(format!("{}/vuot-tran", may.goc))).await {
        Err(Loi::Mang {
            da_nhan_header: true,
            chi_tiet,
            ..
        }) => assert!(chi_tiet.contains("16 MiB"), "{chi_tiet}"),
        khac => panic!("{khac:?}"),
    }
}

#[tokio::test]
async fn than_chunked_khong_content_length_van_bi_chan_1029() {
    // #1029: không dựa Content-Length — thân chunked không khai độ dài, đếm byte thực vẫn chặn ở trần.
    use tokio::io::{AsyncReadExt, AsyncWriteExt};
    let nghe = tokio::net::TcpListener::bind("127.0.0.1:0").await.unwrap();
    let dc = nghe.local_addr().unwrap();
    tokio::spawn(async move {
        if let Ok((mut s, _)) = nghe.accept().await {
            let mut buf = [0u8; 4096];
            let _ = s.read(&mut buf).await;
            let _ = s
                .write_all(b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\nConnection: close\r\n\r\n")
                .await;
            let khuc = vec![b'x'; 1024 * 1024];
            for _ in 0..17 {
                if s.write_all(format!("{:x}\r\n", khuc.len()).as_bytes()).await.is_err()
                    || s.write_all(&khuc).await.is_err()
                    || s.write_all(b"\r\n").await.is_err()
                {
                    return;
                }
            }
            let _ = s.write_all(b"0\r\n\r\n").await;
        }
    });
    let goc = format!("http://{dc}");
    let h = Https::moi(CauHinh {
        goc: Goc::mot_cho(&goc),
        ..CauHinh::default()
    })
    .unwrap();
    match h.gui(YeuCau::get(format!("{goc}/a"))).await {
        Err(Loi::Mang {
            da_nhan_header: true,
            chi_tiet,
            ..
        }) => assert!(chi_tiet.contains("16 MiB"), "{chi_tiet}"),
        khac => panic!("{khac:?}"),
    }
}
