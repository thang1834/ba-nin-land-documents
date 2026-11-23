//! Chạy mọi ca trong `ca/*.json` (mỗi file: `[[ca, kết quả bản Python], …]`, sinh bằng `ca/sinh_ca.py`) và so từng giá trị.
//! Kết quả `{"nhuong": lý do}`: bản Rust phải trả `Loi::KhongChac` (đầu vào ngoài phạm vi, bên gọi dùng bản Python).

#![allow(clippy::panic)] // hàm phụ của test nằm ngoài #[test]

use buoc_1::cua::{danh_muc, goi};
use buoc_1::j::J;

fn doc(ten: &str) -> J {
    let f = format!("{}/ca/{ten}", env!("CARGO_MANIFEST_DIR"));
    let s = std::fs::read_to_string(&f).unwrap_or_else(|e| panic!("{f}: {e}"));
    serde_json::from_str(&s).unwrap_or_else(|e| panic!("{f}: {e}"))
}

/// Chỗ khác đầu tiên (đường dẫn trong JSON)
fn khac(a: &J, b: &J, duong: &str) -> Option<String> {
    match (a, b) {
        (J::List(x), J::List(y)) => {
            for (i, (p, q)) in x.iter().zip(y).enumerate() {
                if let Some(k) = khac(p, q, &format!("{duong}[{i}]")) {
                    return Some(k);
                }
            }
            (x.len() != y.len()).then(|| format!("{duong}: dài {} ≠ {}", x.len(), y.len()))
        }
        (J::Dict(x), J::Dict(y)) => {
            let kx: Vec<&String> = x.iter().map(|(k, _)| k).collect();
            let ky: Vec<&String> = y.iter().map(|(k, _)| k).collect();
            if kx != ky {
                return Some(format!("{duong}: khóa {kx:?} ≠ {ky:?}"));
            }
            x.iter().zip(y).find_map(|((k, p), (_, q))| khac(p, q, &format!("{duong}.{k}")))
        }
        _ => (a != b).then(|| format!("{duong}: Rust {a:?} ≠ Python {b:?}")),
    }
}

#[test]
fn moi_ca_trung_ban_python() {
    let dm = danh_muc(&doc("danh_muc.json")).expect("danh mục");
    let thu_muc = format!("{}/ca", env!("CARGO_MANIFEST_DIR"));
    let mut tep: Vec<String> = std::fs::read_dir(&thu_muc)
        .expect("thư mục ca")
        .filter_map(|e| e.ok().map(|e| e.file_name().to_string_lossy().into_owned()))
        .filter(|t| t.ends_with(".json") && t != "danh_muc.json")
        .collect();
    tep.sort();
    let (mut so, mut lech) = (0, Vec::new());
    for t in &tep {
        for (i, cap) in doc(t).ds().iter().enumerate() {
            let [ca, mong] = cap.ds() else {
                panic!("{t}[{i}]: không phải cặp")
            };
            so += 1;
            let ten = ca.lay("ten").and_then(J::chu).unwrap_or("").to_string();
            let nhuong = mong.lay("nhuong").is_some();
            match goi(ca, &dm) {
                Err(buoc_1::Loi::KhongChac(_)) if nhuong => {}
                Ok(_) if nhuong => lech.push(format!("{t}[{i}] {ten}: phải nhường bản Python")),
                Ok(ra) => {
                    if let Some(k) = khac(&ra, mong, "") {
                        lech.push(format!("{t}[{i}] {ten}: {k}"));
                    }
                }
                Err(e) => lech.push(format!("{t}[{i}] {ten}: lỗi {e}")),
            }
        }
    }
    assert!(so > 0, "không có ca");
    assert!(
        lech.is_empty(),
        "{} / {so} ca lệch:\n{}",
        lech.len(),
        lech.iter().take(30).cloned().collect::<Vec<_>>().join("\n")
    );
}
