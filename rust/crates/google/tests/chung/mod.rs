//! Máy chủ Google giả cho test: HTTP/1.1 trên 127.0.0.1, mỗi kết nối một yêu cầu (`Connection: close`), ghi lại mọi yêu cầu nhận
//! được, trả lời theo hàm của test.
#![allow(dead_code, clippy::unwrap_used, clippy::panic)]

use std::sync::{Arc, Mutex};
use std::time::Duration;

use google::{CauHinh, Goc, Https, Ngu};
use tokio::io::{AsyncReadExt, AsyncWriteExt};
use tokio::net::{TcpListener, TcpStream};

#[derive(Debug, Clone)]
pub struct YeuCauGia {
    pub phuong_thuc: String,
    pub duong_dan: String,
    pub header: Vec<(String, String)>,
    pub than: Vec<u8>,
}

impl YeuCauGia {
    pub fn header(&self, ten: &str) -> Option<&str> {
        self.header
            .iter()
            .find(|(k, _)| k.eq_ignore_ascii_case(ten))
            .map(|(_, v)| v.as_str())
    }

    pub fn form(&self) -> Vec<(String, String)> {
        form_urlencoded::parse(&self.than).into_owned().collect()
    }
}

pub struct TraLoi {
    pub ma: u16,
    pub header: Vec<(String, String)>,
    pub than: Vec<u8>,
    /// Chờ trước khi trả lời (thử hết giờ đọc).
    pub cho: Duration,
}

impl TraLoi {
    pub fn moi(ma: u16, than: &str) -> Self {
        TraLoi {
            ma,
            header: Vec::new(),
            than: than.as_bytes().to_vec(),
            cho: Duration::ZERO,
        }
    }

    pub fn json(ma: u16, v: serde_json::Value) -> Self {
        TraLoi::moi(ma, &v.to_string()).header("Content-Type", "application/json")
    }

    pub fn header(mut self, k: &str, v: &str) -> Self {
        self.header.push((k.into(), v.into()));
        self
    }

    pub fn cho(mut self, d: Duration) -> Self {
        self.cho = d;
        self
    }
}

type XuLy = dyn Fn(&YeuCauGia, usize) -> TraLoi + Send + Sync;

pub struct MayGia {
    pub goc: String,
    pub da_nhan: Arc<Mutex<Vec<YeuCauGia>>>,
}

impl MayGia {
    pub fn da_nhan(&self) -> Vec<YeuCauGia> {
        self.da_nhan.lock().unwrap().clone()
    }

    pub fn so_lan(&self, duong_dan: &str) -> usize {
        self.da_nhan()
            .iter()
            .filter(|y| y.duong_dan.split('?').next() == Some(duong_dan))
            .count()
    }

    pub fn https(&self) -> Https {
        self.https_voi(|_| {})
    }

    pub fn https_voi(&self, sua: impl FnOnce(&mut CauHinh)) -> Https {
        let mut c = CauHinh {
            goc: Goc::mot_cho(&self.goc),
            ..CauHinh::default()
        };
        sua(&mut c);
        Https::moi(c).unwrap()
    }
}

/// Chạy máy giả; `xu_ly(yêu cầu, thứ tự từ 0)`.
pub async fn chay(xu_ly: impl Fn(&YeuCauGia, usize) -> TraLoi + Send + Sync + 'static) -> MayGia {
    let nghe = TcpListener::bind("127.0.0.1:0").await.unwrap();
    let goc = format!("http://{}", nghe.local_addr().unwrap());
    let da_nhan = Arc::new(Mutex::new(Vec::new()));
    let xu_ly: Arc<XuLy> = Arc::new(xu_ly);
    let dn = Arc::clone(&da_nhan);
    tokio::spawn(async move {
        loop {
            let Ok((s, _)) = nghe.accept().await else { return };
            let (dn, xu_ly) = (Arc::clone(&dn), Arc::clone(&xu_ly));
            tokio::spawn(async move {
                let _ = phuc_vu(s, dn, xu_ly).await;
            });
        }
    });
    MayGia { goc, da_nhan }
}

async fn phuc_vu(mut s: TcpStream, dn: Arc<Mutex<Vec<YeuCauGia>>>, xu_ly: Arc<XuLy>) -> std::io::Result<()> {
    let mut buf = Vec::new();
    let mut tam = [0u8; 8192];
    let het_dau = loop {
        if let Some(i) = buf.windows(4).position(|w| w == b"\r\n\r\n") {
            break i;
        }
        let n = s.read(&mut tam).await?;
        if n == 0 {
            return Ok(());
        }
        buf.extend_from_slice(&tam[..n]);
    };
    let dau = String::from_utf8_lossy(&buf[..het_dau]).into_owned();
    let mut dong = dau.split("\r\n");
    let mut dau_dong = dong.next().unwrap_or("").split(' ');
    let phuong_thuc = dau_dong.next().unwrap_or("").to_string();
    let duong_dan = dau_dong.next().unwrap_or("").to_string();
    let header: Vec<(String, String)> = dong
        .filter_map(|d| d.split_once(':'))
        .map(|(k, v)| (k.trim().to_string(), v.trim().to_string()))
        .collect();
    let do_dai: usize = header
        .iter()
        .find(|(k, _)| k.eq_ignore_ascii_case("content-length"))
        .and_then(|(_, v)| v.parse().ok())
        .unwrap_or(0);
    let mut than = buf[het_dau + 4..].to_vec();
    while than.len() < do_dai {
        let n = s.read(&mut tam).await?;
        if n == 0 {
            break;
        }
        than.extend_from_slice(&tam[..n]);
    }
    let y = YeuCauGia {
        phuong_thuc,
        duong_dan,
        header,
        than,
    };
    let thu_tu = {
        let mut d = dn.lock().unwrap();
        d.push(y.clone());
        d.len() - 1
    };
    let tl = xu_ly(&y, thu_tu);
    if !tl.cho.is_zero() {
        tokio::time::sleep(tl.cho).await;
    }
    let mut ra = format!("HTTP/1.1 {} X\r\nContent-Length: {}\r\nConnection: close\r\n", tl.ma, tl.than.len());
    for (k, v) in &tl.header {
        ra.push_str(&format!("{k}: {v}\r\n"));
    }
    ra.push_str("\r\n");
    s.write_all(ra.as_bytes()).await?;
    s.write_all(&tl.than).await?;
    s.shutdown().await
}

/// Hàm ngủ không chờ thật, ghi lại thời gian xin chờ.
pub fn ngu_ghi() -> (Ngu, Arc<Mutex<Vec<Duration>>>) {
    let ghi = Arc::new(Mutex::new(Vec::new()));
    let g = Arc::clone(&ghi);
    let ngu: Ngu = Arc::new(move |d| {
        g.lock().unwrap().push(d);
        Box::pin(async {})
    });
    (ngu, ghi)
}

/// Cổng 127.0.0.1 không có ai nghe.
pub async fn cong_dong() -> String {
    let nghe = TcpListener::bind("127.0.0.1:0").await.unwrap();
    let dc = nghe.local_addr().unwrap();
    drop(nghe);
    format!("http://{dc}")
}
