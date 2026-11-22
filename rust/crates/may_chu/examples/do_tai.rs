//! Đo độ trễ và luồng sự kiện: gọi cùng đường dẫn nhiều lần qua nhiều kết nối giữ sẵn, in p50 / p95 / p99 và số yêu cầu mỗi giây.
//!
//!   cargo run --release -p may_chu --example do_tai -- goi <http://máy:cổng/đường> <file chuỗi phiên | -> <số kết nối> <số lần mỗi kết nối>
//!   cargo run --release -p may_chu --example do_tai -- sse <http://máy:cổng/api/v1/su-kien> <file chuỗi phiên> <số kết nối> <giây>
#![allow(clippy::unwrap_used, clippy::panic)]

use std::time::{Duration, Instant};

use axum::body::{Body, to_bytes};
use http_body::Body as _;
use hyper::{Request, Uri};
use hyper_util::client::legacy::Client;
use hyper_util::client::legacy::connect::HttpConnector;
use hyper_util::rt::TokioExecutor;

fn khach() -> Client<HttpConnector, Body> {
    let mut noi = HttpConnector::new();
    noi.set_nodelay(true);
    Client::builder(TokioExecutor::new()).build(noi)
}

fn yeu_cau(url: &str, phien: &str) -> Request<Body> {
    let mut yc = Request::get(url.parse::<Uri>().unwrap());
    if !phien.is_empty() {
        yc = yc.header("authorization", format!("Bearer {phien}"));
    }
    yc.body(Body::empty()).unwrap()
}

#[tokio::main]
async fn main() {
    let ts: Vec<String> = std::env::args().skip(1).collect();
    let [kieu, url, tep, so_noi, so] = ts.as_slice() else {
        panic!("cần 5 tham số")
    };
    let phien = if tep == "-" {
        String::new()
    } else {
        std::fs::read_to_string(tep).unwrap().trim().to_string()
    };
    let (so_noi, so): (usize, u64) = (so_noi.parse().unwrap(), so.parse().unwrap());
    match kieu.as_str() {
        "goi" => goi(url, &phien, so_noi, so).await,
        "sse" => sse(url, &phien, so_noi, Duration::from_secs(so)).await,
        _ => panic!("goi | sse"),
    }
}

async fn goi(url: &str, phien: &str, so_noi: usize, so: u64) {
    let luc = Instant::now();
    let mut viec = Vec::new();
    for _ in 0..so_noi {
        let (url, phien) = (url.to_string(), phien.to_string());
        viec.push(tokio::spawn(async move {
            let kh = khach();
            let mut giay = Vec::new();
            let mut hong = 0;
            for i in 0..so + so / 10 {
                let t = Instant::now();
                let tl = kh.request(yeu_cau(&url, &phien)).await.unwrap();
                hong += usize::from(tl.status() != 200);
                to_bytes(Body::new(tl.into_body()), usize::MAX).await.unwrap();
                if i >= so / 10 {
                    giay.push(t.elapsed().as_secs_f64() * 1000.0); // bỏ 10 % đầu
                }
            }
            (giay, hong)
        }));
    }
    let (mut ms, mut hong) = (Vec::new(), 0);
    for v in viec {
        let (g, h) = v.await.unwrap();
        ms.extend(g);
        hong += h;
    }
    ms.sort_by(f64::total_cmp);
    let p = |x: f64| ms[((ms.len() - 1) as f64 * x) as usize];
    println!(
        "{so_noi} kết nối, {} lần: p50 {:.2} ms, p95 {:.2} ms, p99 {:.2} ms, {:.0} yêu cầu/giây, {hong} hỏng",
        ms.len(),
        p(0.5),
        p(0.95),
        p(0.99),
        (ms.len() as f64 * 1.1) / luc.elapsed().as_secs_f64()
    );
}

/// Mở `so_noi` luồng sự kiện rồi giữ `lau`: bao nhiêu luồng nhận được gì, tới sau bao lâu, bao nhiêu bị cắt.
/// Mở cách nhau 20 ms: mở cùng một lúc là đo chỗ nghẽn khác (bể kết nối CSDL của Python cạn khi hàng trăm luồng cùng xác thực).
async fn sse(url: &str, phien: &str, so_noi: usize, lau: Duration) {
    let mut viec = Vec::new();
    for _ in 0..so_noi {
        tokio::time::sleep(Duration::from_millis(20)).await;
        let (url, phien) = (url.to_string(), phien.to_string());
        viec.push(tokio::spawn(async move {
            let luc = Instant::now();
            let tl = khach().request(yeu_cau(&url, &phien)).await.ok()?;
            if tl.status() != 200 {
                return None;
            }
            let mo = luc.elapsed();
            let mut than = tl.into_body();
            let (mut khuc, mut cat) = (0u32, false);
            let het = tokio::time::Instant::now() + lau;
            while let Ok(k) = tokio::time::timeout_at(het, std::future::poll_fn(|cx| std::pin::Pin::new(&mut than).poll_frame(cx))).await {
                match k {
                    Some(Ok(_)) => khuc += 1,
                    _ => {
                        cat = true;
                        break;
                    }
                }
            }
            Some((mo, khuc, cat))
        }));
    }
    let (mut mo, mut khuc, mut cat, mut hong) = (Vec::new(), 0, 0, 0);
    for v in viec {
        match v.await.unwrap() {
            Some((m, k, c)) => {
                mo.push(m.as_secs_f64() * 1000.0);
                khuc += k;
                cat += usize::from(c);
            }
            None => hong += 1,
        }
    }
    mo.sort_by(f64::total_cmp);
    println!(
        "{} luồng mở (lâu nhất {:.0} ms), {khuc} khúc nhận được, {cat} bị cắt, {hong} không mở được",
        mo.len(),
        mo.last().copied().unwrap_or_default()
    );
}
