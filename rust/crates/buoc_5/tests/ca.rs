//! Chạy mọi ca chuẩn trong `ca/*.json` (kết quả bản Python, sinh bằng `ca/sinh_ca.py`) qua bản Rust.

#![allow(clippy::unwrap_used, clippy::expect_used, clippy::panic)]

mod chung;

use std::collections::BTreeMap;

use serde_json::Value;

/// Ca sinh trên Linux mang đường dẫn giả kiểu POSIX ('/tmp/buoc5_ca_gia/…'); trên Windows bản Rust nối thêm bằng '\' (như
/// `WindowsPath` của Python): so sau khi đổi '\' về '/'.
fn chuan(v: &Value) -> String {
    let s = v.to_string();
    if cfg!(windows) { s.replace("\\\\", "/") } else { s }
}

#[test]
fn moi_ca_trung_ban_python() {
    let thu_muc = format!("{}/ca", env!("CARGO_MANIFEST_DIR"));
    let mut tep: Vec<_> = std::fs::read_dir(&thu_muc)
        .unwrap()
        .map(|e| e.unwrap().path())
        .filter(|p| p.extension().is_some_and(|d| d == "json"))
        .collect();
    tep.sort();
    assert!(!tep.is_empty(), "chưa có ca: chạy python -X utf8 rust/crates/buoc_5/ca/sinh_ca.py");
    let (mut so_ca, mut lech, mut nhuong) = (0, Vec::new(), BTreeMap::<String, usize>::new());
    for p in tep {
        let ca: Vec<Value> = serde_json::from_str(&std::fs::read_to_string(&p).unwrap()).unwrap();
        for c in ca {
            let (ham, vao, mong) = (c[0].as_str().unwrap(), c[1].as_array().unwrap(), &c[2]);
            so_ca += 1;
            let ra = chung::goi(ham, vao);
            if ra.get("$khong_chac").is_some() {
                // Python ném lỗi (TypeError, int('²')…) mà Rust nhường: cả hai cùng không ra kết quả
                let py_loi = mong.get("$loi").is_some();
                *nhuong
                    .entry(format!("{ham}{}", if py_loi { " (Python cũng lỗi)" } else { "" }))
                    .or_default() += 1;
                continue;
            }
            if chuan(&ra) != chuan(mong) {
                lech.push(format!("{ham} (ca {so_ca}):\n  Python: {mong}\n  Rust:   {ra}"));
            }
        }
    }
    eprintln!("{so_ca} ca, {} lệch, nhường Python: {nhuong:?}", lech.len());
    let n: usize = nhuong.iter().filter(|(k, _)| !k.ends_with("lỗi)")).map(|(_, v)| v).sum();
    assert!(
        lech.is_empty(),
        "{} ca lệch:\n{}",
        lech.len(),
        lech.iter().take(5).cloned().collect::<Vec<_>>().join("\n")
    );
    assert!(n * 50 <= so_ca, "quá nhiều ca nhường Python: {nhuong:?}");
}
