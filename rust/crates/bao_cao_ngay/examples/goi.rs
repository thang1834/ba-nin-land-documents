//! Gọi bản Rust qua stdin: mỗi dòng một JSON {"ham": tên ca, "vao": tham số} (dạng của `ca/chung.py`), in mỗi dòng một JSON kết quả
//! như bản Python, hoặc {"$nhuong": lý do} khi bản Rust nhường bản Python. Dùng cho `ca/so_ngau_nhien.py`.
//!
//!   cargo build --release -p bao_cao_ngay --example goi

use std::io::{BufRead, Write};

use bao_cao_ngay::cua::goi;
use loi::Loi;
use serde_json::{Value, json};

fn main() -> std::io::Result<()> {
    let stdin = std::io::stdin();
    let mut ra = std::io::BufWriter::new(std::io::stdout().lock());
    for dong in stdin.lock().lines() {
        let dong = dong?;
        if dong.trim().is_empty() {
            continue;
        }
        let kq = match serde_json::from_str::<Value>(&dong) {
            Ok(v) => match goi(v["ham"].as_str().unwrap_or(""), &v["vao"]) {
                Ok(x) => x,
                Err(Loi::KhongChac(vi_sao)) => json!({"$nhuong": vi_sao}),
                Err(e) => json!({"$nhuong": e.to_string()}),
            },
            Err(e) => json!({"$nhuong": format!("JSON sai: {e}")}),
        };
        writeln!(ra, "{kq}")?;
    }
    ra.flush()
}
