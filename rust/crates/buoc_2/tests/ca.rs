//! Chạy mọi ca chuẩn trong `ca/sinh.json` (kết quả bản Python, dữ liệu bịa) qua bản Rust (`cua::goi_ca`); sinh lại bằng
//! `python -X utf8 rust/crates/buoc_2/ca/sinh_ca.py`.

#![allow(clippy::unwrap_used, clippy::panic)]

use std::collections::BTreeMap;

use serde_json::Value;

#[test]
fn moi_ca_trung_ban_python() {
    let f = format!("{}/ca/sinh.json", env!("CARGO_MANIFEST_DIR"));
    let ca: Vec<Value> = serde_json::from_str(&std::fs::read_to_string(&f).unwrap()).unwrap();
    let mut dem: BTreeMap<String, (usize, usize, usize)> = BTreeMap::new();
    let mut lech = Vec::new();
    for (i, x) in ca.iter().enumerate() {
        let (vao, mong) = (&x[0], &x[1]);
        let ten = vao[0].as_str().unwrap().to_string();
        let ra = buoc_2::cua::goi_ca(vao);
        let d = dem.entry(ten.clone()).or_default();
        d.0 += 1;
        if ra.get("khong_chac").is_some() && ra.as_object().is_some_and(|m| m.len() == 1) {
            d.2 += 1;
        } else if &ra != mong {
            d.1 += 1;
            if lech.len() < 5 {
                lech.push(format!("ca {i} ({ten}):\n  Python {mong}\n  Rust   {ra}"));
            }
        }
    }
    for (ten, (n, l, k)) in &dem {
        println!("{ten:15} {n:5} ca, lệch {l}, không chắc {k}");
    }
    assert!(lech.is_empty(), "{}", lech.join("\n"));
    assert!(ca.len() > 900, "thiếu ca");
}

#[test]
fn ca_kiem_cheo_trung_ban_python() {
    // lệch gặp ở lượt kiểm chéo độc lập (ca/kiem_cheo.py): bản Rust phải tự làm đúng, không nhường bản Python
    let f = format!("{}/ca/kiem_cheo.json", env!("CARGO_MANIFEST_DIR"));
    let ca: Vec<Value> = serde_json::from_str(&std::fs::read_to_string(&f).unwrap()).unwrap();
    assert!(!ca.is_empty());
    for (i, x) in ca.iter().enumerate() {
        let ra = buoc_2::cua::goi_ca(&x[0]);
        assert_eq!(&ra, &x[1], "ca {i} ({})", x[0][0]);
    }
}

#[test]
fn ca_dung_tay_khong_nhuong() {
    // 23 ca đầu là hằng + ca dựng tay theo từng nhánh của script: bản Rust phải tự làm, không nhường bản Python
    let f = format!("{}/ca/sinh.json", env!("CARGO_MANIFEST_DIR"));
    let ca: Vec<Value> = serde_json::from_str(&std::fs::read_to_string(&f).unwrap()).unwrap();
    for x in ca.iter().take(23) {
        let ra = buoc_2::cua::goi_ca(&x[0]);
        assert!(ra.get("khong_chac").is_none(), "{} nhường bản Python: {ra}", x[0][0]);
    }
}
