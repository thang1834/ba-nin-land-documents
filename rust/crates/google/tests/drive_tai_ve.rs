//! `Drive::tai_ve` (kiểm chéo #754) so với `scripts/kho/drive_rest.DriveRest.tai_ve`: đứt giữa thân → giữ phần đã nhận, xin tiếp
//! bằng `Range`; `.part` sót chỉ nối khi `.part.json` khớp version / md5 của Drive, khác thì tải lại từ đầu; 206 nối, 200 thay; 416 =
//! đã đủ; lệch sha256 → `StoreShaMismatch`, bỏ `.part` + `.part.json`; mã lỗi đọc thân để báo; 5xx thử lại; 401 → làm mới token; đứt
//! tám lần → `StoreDisconnected` giữ `.part`. Máy giả viết thẳng byte trả lời để cắt thân giữa chừng (máy `tests/chung` luôn gửi đủ).
#![allow(clippy::unwrap_used, clippy::panic)]

use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicUsize, Ordering};
use std::sync::{Arc, Mutex};
use std::time::Duration;

use google::drive::Drive;
use google::{CauHinh, Goc, Https, Loi, Ngu, NguonToken, ThuLai};
use sha2::Digest;
use tokio::io::{AsyncReadExt, AsyncWriteExt};
use tokio::net::TcpListener;

/// Một yêu cầu máy giả nhận: (dòng đầu `GET /…`, header).
#[derive(Clone, Debug)]
struct Nhan {
    dong: String,
    header: Vec<(String, String)>,
}

impl Nhan {
    fn header(&self, k: &str) -> Option<&str> {
        self.header.iter().find(|(x, _)| x.eq_ignore_ascii_case(k)).map(|(_, v)| v.as_str())
    }
    fn la_media(&self) -> bool {
        self.dong.contains("alt=media")
    }
}

type TraLoi = dyn Fn(&Nhan, usize) -> Vec<u8> + Send + Sync;

/// Máy giả: mỗi kết nối một yêu cầu; `tra(yêu cầu, thứ tự yêu cầu media từ 0)` trả nguyên byte phản hồi (có thể cắt thân).
/// Yêu cầu `files.get` (không `alt=media`) trả `{"version": <ban>, "md5Checksum": "m"}`.
async fn may_gia(ban: &'static str, tra: impl Fn(&Nhan, usize) -> Vec<u8> + Send + Sync + 'static) -> (String, Arc<Mutex<Vec<Nhan>>>) {
    let nghe = TcpListener::bind("127.0.0.1:0").await.unwrap();
    let goc = format!("http://{}", nghe.local_addr().unwrap());
    let da_nhan = Arc::new(Mutex::new(Vec::new()));
    let dn = Arc::clone(&da_nhan);
    let tra: Arc<TraLoi> = Arc::new(tra);
    let dem = Arc::new(AtomicUsize::new(0));
    tokio::spawn(async move {
        loop {
            let Ok((mut s, _)) = nghe.accept().await else { return };
            let (dn, tra, dem) = (Arc::clone(&dn), Arc::clone(&tra), Arc::clone(&dem));
            tokio::spawn(async move {
                let mut buf = Vec::new();
                let mut tam = [0u8; 4096];
                while !buf.windows(4).any(|w| w == b"\r\n\r\n") {
                    match s.read(&mut tam).await {
                        Ok(0) | Err(_) => return,
                        Ok(n) => buf.extend_from_slice(&tam[..n]),
                    }
                }
                let chu = String::from_utf8_lossy(&buf).into_owned();
                let mut dong = chu.split("\r\n");
                let dau = dong.next().unwrap_or("").to_string();
                let header = dong
                    .take_while(|d| !d.is_empty())
                    .filter_map(|d| d.split_once(':'))
                    .map(|(k, v)| (k.trim().to_string(), v.trim().to_string()))
                    .collect();
                let y = Nhan { dong: dau, header };
                dn.lock().unwrap().push(y.clone());
                let ra = if y.la_media() {
                    tra(&y, dem.fetch_add(1, Ordering::SeqCst))
                } else {
                    let than = format!("{{\"version\": \"{ban}\", \"md5Checksum\": \"m\"}}");
                    format!(
                        "HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{than}",
                        than.len()
                    )
                    .into_bytes()
                };
                let _ = s.write_all(&ra).await;
                let _ = s.shutdown().await;
            });
        }
    });
    (goc, da_nhan)
}

/// Phản hồi `ma` với thân `than`; `gui` < `than.len()` → hứa đủ Content-Length nhưng chỉ gửi `gui` byte rồi đóng.
fn phan_hoi(ma: u16, header: &[(&str, &str)], than: &[u8], gui: usize) -> Vec<u8> {
    let mut ra = format!("HTTP/1.1 {ma} X\r\nContent-Length: {}\r\nConnection: close\r\n", than.len());
    for (k, v) in header {
        ra.push_str(&format!("{k}: {v}\r\n"));
    }
    ra.push_str("\r\n");
    let mut b = ra.into_bytes();
    b.extend_from_slice(&than[..gui.min(than.len())]);
    b
}

/// `Range: bytes=N-` → N.
fn tu(y: &Nhan) -> Option<usize> {
    y.header("Range")?.strip_prefix("bytes=")?.strip_suffix('-')?.parse().ok()
}

fn noi_dung() -> Vec<u8> {
    (0..3000u32).map(|i| (i * 7 % 251) as u8).collect()
}

fn sha(b: &[u8]) -> String {
    sha2::Sha256::digest(b).iter().map(|x| format!("{x:02x}")).collect()
}

/// Token: lần đầu "a"; bị từ chối thì "b" (đếm số lần làm mới).
struct TokenDoi(AtomicUsize);

impl NguonToken for TokenDoi {
    async fn token(&self, bi_tu_choi: Option<&str>) -> Result<String, Loi> {
        if bi_tu_choi.is_some() {
            self.0.fetch_add(1, Ordering::SeqCst);
            return Ok("b".into());
        }
        Ok("a".into())
    }
}

fn ngu_ghi() -> (Ngu, Arc<Mutex<Vec<Duration>>>) {
    let ghi = Arc::new(Mutex::new(Vec::new()));
    let g = Arc::clone(&ghi);
    let ngu: Ngu = Arc::new(move |d| {
        g.lock().unwrap().push(d);
        Box::pin(async {})
    });
    (ngu, ghi)
}

fn drive(goc: &str) -> (Drive<TokenDoi>, Arc<Mutex<Vec<Duration>>>) {
    let http = Https::moi(CauHinh {
        goc: Goc::mot_cho(goc),
        ..CauHinh::default()
    })
    .unwrap();
    let (ngu, ghi) = ngu_ghi();
    let dr = Drive::moi(http, Arc::new(TokenDoi(AtomicUsize::new(0)))).voi_thu_lai(ThuLai { ngu, ..ThuLai::default() });
    (dr, ghi)
}

/// Thư mục tạm riêng từng ca.
fn thu_muc(ten: &str) -> PathBuf {
    let p = std::env::temp_dir().join(format!("google-tai-ve-{ten}-{}", std::process::id()));
    let _ = std::fs::remove_dir_all(&p);
    std::fs::create_dir_all(&p).unwrap();
    p
}

fn cac_tep(p: &Path) -> Vec<String> {
    let mut v: Vec<String> = std::fs::read_dir(p)
        .unwrap()
        .map(|e| e.unwrap().file_name().to_string_lossy().into_owned())
        .collect();
    v.sort();
    v
}

fn media(nhan: &Arc<Mutex<Vec<Nhan>>>) -> Vec<Nhan> {
    nhan.lock().unwrap().iter().filter(|y| y.la_media()).cloned().collect()
}

#[tokio::test]
async fn dut_giua_than_xin_tiep_bang_range() {
    let nd = noi_dung();
    let n2 = nd.clone();
    let (goc, nhan) = may_gia("2", move |y, i| match (i, tu(y)) {
        (0, None) => phan_hoi(200, &[], &n2, 1000),
        (1, Some(t)) => phan_hoi(206, &[], &n2[t..], usize::MAX),
        _ => phan_hoi(500, &[], b"sai", usize::MAX),
    })
    .await;
    let (dr, cho) = drive(&goc);
    let tm = thu_muc("dut");
    let dich = tm.join("x.bin");
    let s = dr.tai_ve("F", &dich, Some(&sha(&nd).to_uppercase())).await.unwrap();
    assert_eq!(s, sha(&nd));
    assert_eq!(std::fs::read(&dich).unwrap(), nd);
    assert_eq!(cac_tep(&tm), ["x.bin"]);
    let m = media(&nhan);
    assert_eq!(m.len(), 2);
    assert_eq!(m[0].header("Range"), None);
    assert_eq!(m[1].header("Range"), Some("bytes=1000-"));
    assert!(m.iter().all(|y| y.header("Accept-Encoding") == Some("identity")));
    assert!(m.iter().all(|y| y.header("Authorization") == Some("Bearer a")));
    assert_eq!(cho.lock().unwrap().len(), 1);
    let _ = std::fs::remove_dir_all(&tm);
}

#[tokio::test]
async fn part_sot_khac_ban_tai_lai_tu_dau() {
    let nd = noi_dung();
    let n2 = nd.clone();
    let (goc, nhan) = may_gia("2", move |_, _| phan_hoi(200, &[], &n2, usize::MAX)).await;
    let (dr, _) = drive(&goc);
    let tm = thu_muc("khac-ban");
    let dich = tm.join("x.bin");
    std::fs::write(tm.join("x.bin.part"), vec![9u8; 500]).unwrap();
    std::fs::write(tm.join("x.bin.part.json"), r#"{"version": "1", "md5": "m"}"#).unwrap();
    dr.tai_ve("F", &dich, Some(&sha(&nd))).await.unwrap();
    assert_eq!(std::fs::read(&dich).unwrap(), nd);
    assert_eq!(media(&nhan)[0].header("Range"), None);
    assert_eq!(cac_tep(&tm), ["x.bin"]);
    // .part.json hỏng / không phải đối tượng cũng là "không biết bản nào"
    std::fs::write(tm.join("x.bin.part"), vec![9u8; 500]).unwrap();
    std::fs::write(tm.join("x.bin.part.json"), "[1]").unwrap();
    dr.tai_ve("F", &tm.join("x.bin"), Some(&sha(&nd))).await.unwrap();
    assert_eq!(std::fs::read(&dich).unwrap(), nd);
    assert_eq!(media(&nhan)[1].header("Range"), None);
    let _ = std::fs::remove_dir_all(&tm);
}

#[tokio::test]
async fn part_sot_cung_ban_noi_tiep_206_hay_thay_khi_200() {
    let nd = noi_dung();
    let n2 = nd.clone();
    let (goc, nhan) = may_gia("2", move |y, i| match (i, tu(y)) {
        (0, Some(t)) => phan_hoi(206, &[], &n2[t..], usize::MAX),
        // máy bỏ qua Range: trả cả tệp bằng 200 → thay, không nối
        (1, Some(_)) => phan_hoi(200, &[], &n2, usize::MAX),
        _ => phan_hoi(500, &[], b"sai", usize::MAX),
    })
    .await;
    let (dr, _) = drive(&goc);
    let tm = thu_muc("cung-ban");
    let dich = tm.join("x.bin");
    for _ in 0..2 {
        std::fs::write(tm.join("x.bin.part"), &nd[..1000]).unwrap();
        std::fs::write(tm.join("x.bin.part.json"), r#"{"version": "2", "md5": "m"}"#).unwrap();
        assert_eq!(dr.tai_ve("F", &dich, Some(&sha(&nd))).await.unwrap(), sha(&nd));
        assert_eq!(std::fs::read(&dich).unwrap(), nd);
        assert_eq!(cac_tep(&tm), ["x.bin"]);
    }
    let m = media(&nhan);
    assert_eq!(m[0].header("Range"), Some("bytes=1000-"));
    assert_eq!(m[1].header("Range"), Some("bytes=1000-"));
    let _ = std::fs::remove_dir_all(&tm);
}

#[tokio::test]
async fn ma_416_la_part_da_du() {
    let nd = noi_dung();
    let (goc, nhan) = may_gia("2", |_, _| phan_hoi(416, &[], b"", 0)).await;
    let (dr, _) = drive(&goc);
    let tm = thu_muc("416");
    let dich = tm.join("x.bin");
    std::fs::write(tm.join("x.bin.part"), &nd).unwrap();
    std::fs::write(tm.join("x.bin.part.json"), r#"{"version": "2", "md5": "m"}"#).unwrap();
    assert_eq!(dr.tai_ve("F", &dich, None).await.unwrap(), sha(&nd));
    assert_eq!(std::fs::read(&dich).unwrap(), nd);
    assert_eq!(media(&nhan)[0].header("Range"), Some("bytes=3000-"));
    assert_eq!(cac_tep(&tm), ["x.bin"]);
    let _ = std::fs::remove_dir_all(&tm);
}

#[tokio::test]
async fn lech_sha_bo_ban_tai() {
    let nd = noi_dung();
    let (goc, _) = may_gia("2", move |_, _| phan_hoi(200, &[], &nd, usize::MAX)).await;
    let (dr, _) = drive(&goc);
    let tm = thu_muc("lech");
    let dich = tm.join("x.bin");
    let e = dr.tai_ve("F", &dich, Some(&"0".repeat(64))).await.unwrap_err();
    assert_eq!(e.ten(), "StoreShaMismatch");
    assert_eq!(e.to_string(), "Tải về x.bin lệch sha256 so với Drive — đã bỏ bản tải, thử lại");
    assert!(cac_tep(&tm).is_empty());
    let _ = std::fs::remove_dir_all(&tm);
}

#[tokio::test]
async fn ma_loi_doc_than_de_bao_khong_de_rac() {
    let than = br#"{"error": {"errors": [{"reason": "notFound"}], "code": 404}}"#;
    let (goc, nhan) = may_gia("2", move |_, _| phan_hoi(404, &[], than, usize::MAX)).await;
    let (dr, cho) = drive(&goc);
    let tm = thu_muc("404");
    let e = dr.tai_ve("F", &tm.join("x.bin"), None).await.unwrap_err();
    assert_eq!(e.ten(), "StoreHttpError");
    assert_eq!(e.to_string(), format!("Drive HTTP 404 notFound: {}", String::from_utf8_lossy(than)));
    assert_eq!(media(&nhan).len(), 1);
    assert!(cho.lock().unwrap().is_empty());
    // còn .part.json như bản Python (ghi trước khi tải), không còn .part.dang
    assert_eq!(cac_tep(&tm), ["x.bin.part.json"]);
    assert_eq!(
        std::fs::read_to_string(tm.join("x.bin.part.json")).unwrap(),
        r#"{"version": "2", "md5": "m"}"#
    );
    let _ = std::fs::remove_dir_all(&tm);
}

#[tokio::test]
async fn ma_5xx_thu_lai_theo_retry_after_401_lam_moi_token() {
    let nd = noi_dung();
    let n2 = nd.clone();
    let (goc, nhan) = may_gia("2", move |y, i| match i {
        0 => phan_hoi(503, &[("Retry-After", "7")], br#"{"error": {"status": "UNAVAILABLE"}}"#, usize::MAX),
        _ if y.header("Authorization") == Some("Bearer a") => phan_hoi(401, &[], b"{}", usize::MAX),
        _ => phan_hoi(200, &[], &n2, usize::MAX),
    })
    .await;
    let (dr, cho) = drive(&goc);
    let tm = thu_muc("5xx-401");
    let dich = tm.join("x.bin");
    assert_eq!(dr.tai_ve("F", &dich, Some(&sha(&nd))).await.unwrap(), sha(&nd));
    let m = media(&nhan);
    let auth: Vec<_> = m.iter().map(|y| y.header("Authorization").unwrap_or("")).collect();
    assert_eq!(auth, ["Bearer a", "Bearer a", "Bearer b"]);
    assert_eq!(*cho.lock().unwrap(), [Duration::from_secs(7)]);
    assert_eq!(cac_tep(&tm), ["x.bin"]);
    let _ = std::fs::remove_dir_all(&tm);
}

#[tokio::test]
async fn dut_tam_lan_bao_mat_ket_noi_giu_part() {
    let nd = noi_dung();
    let n2 = nd.clone();
    let (goc, nhan) = may_gia("2", move |y, _| match tu(y) {
        None => phan_hoi(200, &[], &n2, 10),
        Some(t) => phan_hoi(206, &[], &n2[t..], 10),
    })
    .await;
    let (dr, cho) = drive(&goc);
    let tm = thu_muc("tam-lan");
    let e = dr.tai_ve("F", &tm.join("x.bin"), None).await.unwrap_err();
    assert_eq!(e.ten(), "StoreDisconnected");
    assert_eq!(e.to_string(), "Tải về x.bin đứt sau 8 lần thử (phần đã tải giữ ở x.bin.part)");
    assert_eq!(media(&nhan).len(), 8);
    assert_eq!(cho.lock().unwrap().len(), 8);
    assert_eq!(std::fs::read(tm.join("x.bin.part")).unwrap(), nd[..80]);
    assert_eq!(cac_tep(&tm), ["x.bin.part", "x.bin.part.json"]);
    // lần chạy sau (Drive vẫn bản đó) nối tiếp từ byte 80
    let (goc2, nhan2) = may_gia("2", move |y, _| phan_hoi(206, &[], &nd[tu(y).unwrap_or(0)..], usize::MAX)).await;
    let (dr2, _) = drive(&goc2);
    dr2.tai_ve("F", &tm.join("x.bin"), None).await.unwrap();
    assert_eq!(media(&nhan2)[0].header("Range"), Some("bytes=80-"));
    assert_eq!(std::fs::read(tm.join("x.bin")).unwrap(), noi_dung());
    let _ = std::fs::remove_dir_all(&tm);
}

#[tokio::test]
async fn tep_rong_van_tao_tep() {
    let (goc, _) = may_gia("2", |_, _| phan_hoi(200, &[], b"", 0)).await;
    let (dr, _) = drive(&goc);
    let tm = thu_muc("rong");
    let dich = tm.join("con").join("x.bin");
    assert_eq!(dr.tai_ve("F", &dich, Some(&sha(b""))).await.unwrap(), sha(b""));
    assert_eq!(std::fs::read(&dich).unwrap(), b"");
    let _ = std::fs::remove_dir_all(&tm);
}
