//! Ca chuẩn của `toa_do.find_frame` và phần dòng của `gan_khung` (bản Python, dữ liệu giả — `ca/sinh_toa_do.py`) chạy qua bản Rust.

#![allow(clippy::unwrap_used, clippy::panic)]

use std::borrow::Cow;

use loi::Loi;
use loi::gia::{Tu, V};
use loi::toa_do::{TrangKhung, gan_o, tim_khung};
use serde_json::Value;

fn doc() -> Value {
    let f = format!("{}/ca/toa_do.json", env!("CARGO_MANIFEST_DIR"));
    serde_json::from_str(&std::fs::read_to_string(&f).unwrap()).unwrap()
}

fn gia(v: &Value) -> V {
    match v {
        Value::Null => V::Rong,
        Value::Bool(b) => V::Dung(*b),
        Value::Number(n) => n.as_i64().map_or_else(|| V::Thuc(n.as_f64().unwrap()), V::So),
        Value::String(s) => V::Chu(s.clone()),
        Value::Array(ds) => V::Ds(ds.iter().map(gia).collect()),
        Value::Object(o) => V::Tu(Tu(o.iter().map(|(k, x)| (Cow::Owned(k.clone()), gia(x))).collect())),
    }
}

fn ra(v: &V) -> Value {
    match v.that() {
        V::Rong => Value::Null,
        V::Dung(b) => Value::Bool(*b),
        V::So(n) => Value::from(*n),
        V::Thuc(x) => serde_json::Number::from_f64(*x).map_or(Value::Null, Value::Number),
        V::Chu(s) => Value::String(s.clone()),
        V::Ds(d) | V::Bo(d) => Value::Array(d.iter().map(ra).collect()),
        V::Tu(t) => Value::Object(t.0.iter().map(|(k, x)| (k.to_string(), ra(x))).collect()),
        V::Ngay(n) => Value::String(n.iso()),
        V::Chung(_) => unreachable!(),
    }
}

fn la_loi(v: &Value) -> bool {
    v.get("$loi").is_some()
}

/// Thứ tự khóa của dict cũng phải trùng (bản Python sửa tại chỗ): so cả danh sách khóa.
fn khoa(v: &Value) -> Vec<Vec<String>> {
    match v {
        Value::Array(ds) => ds
            .iter()
            .map(|x| x.as_object().map(|o| o.keys().cloned().collect()).unwrap_or_default())
            .collect(),
        _ => Vec::new(),
    }
}

#[test]
fn tim_khung_trung_ban_python() {
    let ca = doc();
    let (mut sai, mut nhuong) = (Vec::new(), 0);
    for (i, c) in ca["tim_khung"].as_array().unwrap().iter().enumerate() {
        let [cot, v, khung, mong] = c.as_array().unwrap().as_slice() else {
            panic!("ca hỏng")
        };
        match tim_khung(cot.as_str().unwrap(), &gia(v), &gia(khung)) {
            Err(Loi::KhongChac(_)) if la_loi(mong) => {}
            Err(Loi::KhongChac(_)) => nhuong += 1,
            Err(e) => sai.push(format!("ca {i}: lỗi {e}")),
            Ok(_) if la_loi(mong) => sai.push(format!("ca {i}: Python ném {mong}, Rust không")),
            Ok(kq) => {
                let kq = kq.as_ref().map_or(Value::Null, ra);
                if &kq != mong {
                    sai.push(format!("ca {i} cột {cot}: {kq} ≠ {mong}"));
                }
            }
        }
    }
    assert!(sai.is_empty(), "{} ca lệch:\n{}", sai.len(), sai[..sai.len().min(20)].join("\n"));
    assert_eq!(nhuong, 0, "Rust nhường ở ca Python không lỗi");
}

#[test]
fn gan_o_trung_ban_python() {
    let ca = doc();
    let mut sai = Vec::new();
    for (i, c) in ca["gan_o"].as_array().unwrap().iter().enumerate() {
        let [rows, trang, cot_bo, mong] = c.as_array().unwrap().as_slice() else {
            panic!("ca hỏng")
        };
        let rows: Vec<V> = rows.as_array().unwrap().iter().map(gia).collect();
        let trang: Vec<(V, V, V, V)> = trang
            .as_array()
            .unwrap()
            .iter()
            .map(|t| (gia(&t[0][0]), gia(&t[0][1]), gia(&t[1][0]), gia(&t[1][1])))
            .collect();
        let tk: Vec<TrangKhung<'_>> = trang
            .iter()
            .map(|(file, page, loai, khung)| TrangKhung { file, page, loai, khung })
            .collect();
        let cot_bo: Vec<String> = cot_bo.as_array().unwrap().iter().map(|x| x.as_str().unwrap().to_string()).collect();
        match gan_o(&rows, &tk, &cot_bo) {
            Err(_) if la_loi(mong) => {}
            Err(e) => sai.push(format!("ca {i}: lỗi {e}")),
            Ok(_) if la_loi(mong) => sai.push(format!("ca {i}: Python ném {mong}, Rust không")),
            Ok(kq) => {
                let kq = Value::Array(kq.iter().map(ra).collect());
                if &kq != mong || khoa(&kq) != khoa(mong) {
                    sai.push(format!("ca {i}: {kq} ≠ {mong}"));
                }
            }
        }
    }
    assert!(sai.is_empty(), "{} ca lệch:\n{}", sai.len(), sai[..sai.len().min(10)].join("\n"));
}
