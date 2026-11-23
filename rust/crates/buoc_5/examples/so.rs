//! Chạy ca qua bản Rust: stdin là danh sách `[[tên hàm, [tham số…]], …]` (mã hóa như `ca/sinh_ca.py`), stdout là danh sách kết quả
//! cùng mã hóa. `ca/so_ngau_nhien.py` dùng để so hai bản trên hàng nghìn ca sinh ngẫu nhiên.

#![allow(clippy::unwrap_used, clippy::expect_used, clippy::panic)]

#[path = "../tests/chung/mod.rs"]
mod chung;

use std::io::Read;

use serde_json::Value;

fn main() {
    let mut vao = String::new();
    std::io::stdin().read_to_string(&mut vao).unwrap();
    let ca: Vec<Value> = serde_json::from_str(&vao).unwrap();
    let ra: Vec<Value> = ca
        .iter()
        .map(|c| chung::goi(c[0].as_str().unwrap(), c[1].as_array().unwrap()))
        .collect();
    println!("{}", serde_json::to_string(&ra).unwrap());
}
