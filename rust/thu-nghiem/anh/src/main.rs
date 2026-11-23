//! Thử nghiệm dò góc giấy, dò thẻ, làm rõ ảnh, đọc QR bằng Rust thuần. Chương trình đọc lệnh từ stdin, trả lời ra stdout — điểm ảnh và
//! ảnh đi qua ống, không ghi ra đĩa.
//!
//! Mỗi lệnh: một dòng JSON {"lenh": …, "w", "h", "c", "so": […], "n": [số byte từng mảng theo sau]} rồi các mảng byte. Mỗi trả lời: một
//! dòng JSON {…, "n": số byte theo sau} rồi n byte. `kiem_phep.py`, `so_sanh.py` là bên gọi.

mod anh;
mod da_giac;
mod duong;
mod giay;
mod grabcut;
mod hinh;
mod lam_ro;
mod lsd;
mod mat_na;
mod phep;
mod pil;
mod qr;
mod the;

#[cfg(test)]
mod kiem;

use std::io::{BufRead, Read, Write};
use std::time::Instant;

use anyhow::Result;
use serde::Deserialize;
use serde_json::json;

#[derive(Deserialize)]
pub struct Lenh {
    pub lenh: String,
    #[serde(default)]
    pub n: Vec<usize>,
    #[serde(default)]
    pub w: usize,
    #[serde(default)]
    pub h: usize,
    #[serde(default)]
    pub c: usize,
    #[serde(default)]
    pub so: Vec<f64>,
    /// Việc con và số luồng của lệnh "loat".
    #[serde(default)]
    pub viec: String,
    #[serde(default)]
    pub luong: usize,
}

fn main() -> Result<()> {
    let mut vao = std::io::stdin().lock();
    let mut ra = std::io::BufWriter::new(std::io::stdout().lock());
    let mut dong = String::new();
    loop {
        dong.clear();
        if vao.read_line(&mut dong)? == 0 {
            return Ok(());
        }
        let l: Lenh = serde_json::from_str(&dong)?;
        let mut mang = vec![];
        for n in &l.n {
            let mut b = vec![0u8; *n];
            vao.read_exact(&mut b)?;
            mang.push(b);
        }
        let t = Instant::now();
        let (mut tra, byte) = match phep::chay(&l, mang) {
            Ok(v) => v,
            Err(e) => (json!({"loi": format!("{e:#}")}), vec![]),
        };
        tra["giay"] = json!(t.elapsed().as_secs_f64());
        tra["n"] = json!(byte.len());
        writeln!(ra, "{tra}")?;
        ra.write_all(&byte)?;
        ra.flush()?;
    }
}
