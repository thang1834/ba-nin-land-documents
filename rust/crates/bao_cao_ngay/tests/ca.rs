//! Chạy mọi ca chuẩn trong `ca/ham.json`, `ca/so.json` (kết quả bản Python, sinh bằng `ca/sinh_ca.py`) qua bản Rust.
//!
//! Ca hàm trên workbook kiểm thêm: áp lại danh sách sửa (`So::cac_sua`) lên sổ đầu vào ra đúng sổ kết quả.

#![allow(clippy::unwrap_used, clippy::expect_used, clippy::panic)]

use bao_cao_ngay::cua::{chay, chup};
use loi::Loi;
use serde_json::Value;

fn doc(tep: &str) -> Vec<Value> {
    let f = format!("{}/ca/{tep}", env!("CARGO_MANIFEST_DIR"));
    serde_json::from_str::<Value>(&std::fs::read_to_string(&f).unwrap())
        .unwrap()
        .as_array()
        .unwrap()
        .clone()
}

/// Phần so của kết quả: bỏ "sua" (bản Python không có)
fn phan_so(v: &Value) -> Value {
    let mut v = v.clone();
    if let Some(o) = v.as_object_mut() {
        o.remove("sua");
    }
    v
}

fn so_tep(tep: &str) -> (usize, usize) {
    let (mut lech, mut nhuong) = (Vec::new(), Vec::new());
    let ds = doc(tep);
    for (i, ca) in ds.iter().enumerate() {
        let (ham, vao, ra) = (ca[0].as_str().unwrap(), &ca[1], &ca[2]);
        match chay(ham, vao) {
            Err(Loi::KhongChac(vi_sao)) => {
                let py_loi = ra.get("$loi").and_then(|l| l[0].as_str()).unwrap_or("không lỗi");
                let cau = format!("{tep}#{i} {ham}: {vi_sao} (Python: {py_loi})");
                // Nhường được khi bản Python ném ngoại lệ khác ValueError (chương trình dừng), hay số nguyên vượt i64 ở ô số
                if (py_loi != "không lỗi" && py_loi != "ValueError") || matches!(ham, "so" | "so_tay") {
                    nhuong.push(cau);
                } else {
                    lech.push(format!("nhường không được phép — {cau}"));
                }
            }
            Err(e) => lech.push(format!("{tep}#{i} {ham}: lỗi {e}")),
            Ok(kq) => {
                if phan_so(&kq.ra) != *ra {
                    let a = serde_json::to_string(&phan_so(&kq.ra)).unwrap();
                    let b = serde_json::to_string(ra).unwrap();
                    let dau = a.chars().zip(b.chars()).take_while(|(x, y)| x == y).count();
                    let cat = |s: &str| s.chars().skip(dau.saturating_sub(150)).take(400).collect::<String>();
                    lech.push(format!("{tep}#{i} {ham}:\n  rust: …{}\n  py:   …{}", cat(&a), cat(&b)));
                }
                if let (Some(vao_so), Some(ra_so)) = (kq.so_vao, kq.so_ra) {
                    let mut lai = vao_so.clone();
                    for s in ra_so.cac_sua() {
                        lai.ap(s.clone()).unwrap();
                    }
                    if chup(&lai) != chup(&ra_so) {
                        lech.push(format!("{tep}#{i} {ham}: áp lại danh sách sửa không ra cùng sổ"));
                    }
                }
            }
        }
    }
    for x in &nhuong {
        println!("nhường: {x}");
    }
    assert!(lech.is_empty(), "{} / {} ca lệch:\n{}", lech.len(), ds.len(), lech.join("\n"));
    (ds.len(), nhuong.len())
}

#[test]
fn ham_thuan_va_nguon() {
    let (n, nhuong) = so_tep("ham.json");
    println!("ham.json: {n} ca, {nhuong} nhường");
}

#[test]
fn ham_tren_workbook() {
    let (n, nhuong) = so_tep("so.json");
    println!("so.json: {n} ca, {nhuong} nhường");
}
