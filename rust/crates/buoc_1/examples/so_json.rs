//! Chạy ca Bước 1 từ stdin: `{"danh_muc": {mã: tên}, "ca": [ca, …]}` → stdout `[kết quả, …]` (JSON, cùng dạng `ca/py_b1.py`).
//! Ca bản Rust không chắc làm trùng → `{"khong_chac": "lý do"}`. Dùng bởi `ca/so_ngau_nhien.py`.

use std::io::Read;

use buoc_1::cua::{danh_muc, goi};
use buoc_1::j::J;
use buoc_1::{DanhMuc, Loi};

fn main() -> std::process::ExitCode {
    let mut vao = String::new();
    if std::io::stdin().read_to_string(&mut vao).is_err() {
        eprintln!("không đọc được stdin");
        return std::process::ExitCode::FAILURE;
    }
    let Ok(j) = serde_json::from_str::<J>(&vao) else {
        eprintln!("stdin không phải JSON");
        return std::process::ExitCode::FAILURE;
    };
    let dm = j
        .lay("danh_muc")
        .map(danh_muc)
        .transpose()
        .ok()
        .flatten()
        .unwrap_or_else(DanhMuc::default);
    let ra: Vec<J> = j
        .lay("ca")
        .map(J::ds)
        .unwrap_or_default()
        .iter()
        .map(|ca| match goi(ca, &dm) {
            Ok(k) => k,
            Err(Loi::KhongChac(l)) => J::Dict(vec![("khong_chac".into(), J::Str(l.into()))]),
            Err(Loi::GiaTri(c)) => J::Dict(vec![("gia_tri".into(), J::Str(c))]),
        })
        .collect();
    match serde_json::to_string(&J::List(ra)) {
        Ok(s) => {
            println!("{s}");
            std::process::ExitCode::SUCCESS
        }
        Err(_) => std::process::ExitCode::FAILURE,
    }
}
