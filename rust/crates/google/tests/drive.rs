//! `Drive`: đứt giữa lúc nhận thân (đã có header) không thử lại — như `drive_rest._goi` (requests báo ChunkedEncodingError, không nằm
//! trong lỗi mạng được thử lại): gửi lại một lần tạo file / tải lên đã tới Drive sẽ tạo bản trùng.
#![allow(clippy::unwrap_used, clippy::panic)]

use std::sync::Arc;
use std::sync::atomic::{AtomicUsize, Ordering};

use google::drive::Drive;
use google::{CauHinh, Goc, Https, Loi, NguonToken};
use tokio::io::{AsyncReadExt, AsyncWriteExt};
use tokio::net::TcpListener;

struct TokenCo;

impl NguonToken for TokenCo {
    async fn token(&self, _bi_tu_choi: Option<&str>) -> Result<String, Loi> {
        Ok("tk".into())
    }
}

#[tokio::test]
async fn dut_giua_than_khong_gui_lai() {
    let nghe = TcpListener::bind("127.0.0.1:0").await.unwrap();
    let cong = nghe.local_addr().unwrap().port();
    let so_lan = Arc::new(AtomicUsize::new(0));
    let dem = Arc::clone(&so_lan);
    tokio::spawn(async move {
        loop {
            let Ok((mut s, _)) = nghe.accept().await else { return };
            dem.fetch_add(1, Ordering::SeqCst);
            let mut b = vec![0u8; 65536];
            let _ = s.read(&mut b).await;
            // hứa 100 byte, gửi 1 rồi đóng
            let _ = s
                .write_all(b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: 100\r\n\r\n{")
                .await;
            let _ = s.shutdown().await;
        }
    });
    let http = Https::moi(CauHinh {
        goc: Goc::mot_cho(&format!("http://127.0.0.1:{cong}")),
        ..CauHinh::default()
    })
    .unwrap();
    let dr = Drive::moi(http, Arc::new(TokenCo));
    let e = dr.tao(&serde_json::json!({"name": "x"}), "id").await.err().unwrap();
    assert_eq!(e.ten(), "ChunkedEncodingError");
    assert_eq!(so_lan.load(Ordering::SeqCst), 1);
}
