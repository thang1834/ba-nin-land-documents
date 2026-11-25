//! Kiểu nội dung của tệp bản web như `mimetypes.guess_type` của Python (FileResponse không được truyền media_type): bảng mặc định của
//! Python, rồi đè bằng nguồn của hệ điều hành — Linux: các file `mimetypes.knownfiles` (`/etc/mime.types`…) theo thứ tự; Windows: khóa
//! `HKEY_CLASSES_ROOT\.<đuôi>` giá trị `Content Type` (REG_SZ). Bảng mặc định đổi theo bản Python nên bản Rust không chép: đuôi mà nguồn
//! của hệ điều hành không nói tới → nhường Python. Đuôi nén (`.gz`, `.br`…, `.tgz`…: guess_type đọc đuôi bên trong) → nhường.

use std::collections::HashMap;
use std::sync::OnceLock;
#[cfg(windows)]
use std::sync::{Mutex, PoisonError};

use crate::loi_api::{Kq, Loi};

/// suffix_map và encodings_map của mimetypes (so chữ thường — rộng hơn Python một chút, chỉ làm nhường thêm).
const DUOI_NEN: [&str; 11] = [".svgz", ".tgz", ".taz", ".tz", ".tbz2", ".txz", ".gz", ".z", ".bz2", ".xz", ".br"];
const KHONG_CHAC: Loi = Loi::Nhuong("kiểu tệp chưa chắc như mimetypes của Python");

/// Kiểu (chưa thêm charset) của tệp tên `ten` (tên tệp, không kèm thư mục).
pub fn cua(ten: &str) -> Kq<String> {
    let duoi = duoi(ten);
    if duoi.is_empty() {
        return Ok("application/octet-stream".into()); // không đuôi: không bảng nào có khóa ''
    }
    let thuong = duoi.to_ascii_lowercase();
    if !duoi.is_ascii() || DUOI_NEN.contains(&thuong.as_str()) {
        return Err(KHONG_CHAC);
    }
    he_dieu_hanh(&thuong)?.ok_or(KHONG_CHAC)
}

/// os.path.splitext của tên tệp: đuôi từ dấu chấm cuối, bỏ qua các dấu chấm mở đầu tên.
fn duoi(ten: &str) -> &str {
    let than = ten.trim_start_matches('.');
    than.rfind('.').map_or("", |i| &than[i..])
}

/// Linux: các file knownfiles đọc một lần (như mimetypes.init lần đầu gọi guess_type). Some(None): đọc hỏng / dạng lạ → mọi đuôi nhường.
#[cfg(not(windows))]
fn he_dieu_hanh(duoi: &str) -> Kq<Option<String>> {
    static BANG: OnceLock<Option<HashMap<String, String>>> = OnceLock::new();
    let bang = BANG.get_or_init(|| doc_cac_file(&KNOWNFILES)).as_ref().ok_or(KHONG_CHAC)?;
    Ok(bang.get(duoi).cloned())
}

#[cfg(not(windows))]
const KNOWNFILES: [&str; 9] = [
    "/etc/mime.types",
    "/etc/httpd/mime.types",
    "/etc/httpd/conf/mime.types",
    "/etc/apache/mime.types",
    "/etc/apache2/mime.types",
    "/usr/local/etc/httpd/conf/mime.types",
    "/usr/local/lib/netscape/mime.types",
    "/usr/local/etc/httpd/conf/mime.types",
    "/usr/local/etc/mime.types",
];

/// MimeTypes.read của từng file có thật, theo thứ tự (dòng sau đè dòng trước). File không đọc được dạng UTF-8 (Python lỗi), dòng có
/// ký tự mà str.split() của Python coi là khoảng trắng còn Rust không (\x1c–\x1f) → None.
#[cfg_attr(windows, allow(dead_code))]
fn doc_cac_file(cac: &[&str]) -> Option<HashMap<String, String>> {
    let mut bang = HashMap::new();
    for f in cac {
        if !std::path::Path::new(f).is_file() {
            continue;
        }
        let chu = std::fs::read_to_string(f).ok()?;
        doc_mime_types(&chu, &mut bang)?;
    }
    Some(bang)
}

fn doc_mime_types(chu: &str, bang: &mut HashMap<String, String>) -> Option<()> {
    for dong in chu.split(['\n', '\r']) {
        if dong.contains(['\x1c', '\x1d', '\x1e', '\x1f']) {
            return None;
        }
        let tu: Vec<&str> = dong.split_whitespace().take_while(|t| !t.starts_with('#')).collect();
        if let [kieu, duoi @ ..] = tu.as_slice() {
            for d in duoi {
                bang.insert(format!(".{d}"), (*kieu).to_string());
            }
        }
    }
    Some(())
}

/// Windows (máy dev / máy chạy CI): `reg query`, nhớ theo đuôi. Python chỉ nhận khóa tên đúng `.<đuôi>` chữ thường như lúc tra.
#[cfg(windows)]
fn he_dieu_hanh(duoi: &str) -> Kq<Option<String>> {
    static NHO: OnceLock<Mutex<HashMap<String, Option<String>>>> = OnceLock::new();
    let nho = NHO.get_or_init(Mutex::default);
    if let Some(v) = nho.lock().unwrap_or_else(PoisonError::into_inner).get(duoi) {
        return Ok(v.clone());
    }
    if !duoi
        .bytes()
        .all(|b| b == b'.' || b.is_ascii_alphanumeric() || b == b'-' || b == b'_' || b == b'+')
    {
        return Err(KHONG_CHAC);
    }
    let khoa = format!("HKEY_CLASSES_ROOT\\{duoi}");
    let ra = std::process::Command::new("reg")
        .args(["query", &khoa, "/v", "Content Type"])
        .output()
        .map_err(|_| KHONG_CHAC)?;
    let chu = String::from_utf8_lossy(&ra.stdout);
    let mut dong = chu.lines().map(str::trim_end);
    let kieu = if ra.status.success() && dong.any(|d| d == khoa) {
        dong.find_map(|d| d.trim_start().strip_prefix("Content Type")?.trim_start().strip_prefix("REG_SZ"))
            .map(|k| k.trim().to_string())
            .filter(|k| !k.is_empty())
    } else {
        None
    };
    nho.lock()
        .unwrap_or_else(PoisonError::into_inner)
        .insert(duoi.to_string(), kieu.clone());
    Ok(kieu)
}

#[cfg(test)]
mod test {
    use super::*;

    #[test]
    fn duoi_nhu_splitext() {
        for (ten, d) in [
            ("b.js", ".js"),
            ("a.b.CSS", ".CSS"),
            (".hidden", ""),
            ("..x.y", ".y"),
            ("c.", "."),
            ("x", ""),
        ] {
            assert_eq!(duoi(ten), d, "{ten}");
        }
    }

    #[test]
    fn doc_file_mime_types() {
        let mut b = HashMap::new();
        doc_mime_types(
            "# chú\ntext/javascript js mjs # x\r\napplication/a  #b c\n\n  image/x\tq\ntext/javascript2 js\n",
            &mut b,
        )
        .unwrap();
        assert_eq!(b.get(".js").map(String::as_str), Some("text/javascript2"));
        assert_eq!(b.get(".mjs").map(String::as_str), Some("text/javascript"));
        assert_eq!(b.get(".q").map(String::as_str), Some("image/x"));
        assert!(!b.contains_key(".b") && !b.contains_key(".c") && b.len() == 3);
        assert!(doc_mime_types("a/b x\x1fy\n", &mut b).is_none());
    }

    #[test]
    fn duoi_nen_va_khong_duoi() {
        assert_eq!(cua("README").unwrap(), "application/octet-stream");
        for t in ["a.js.gz", "a.tgz", "a.TGZ", "a.Br", "a.Z", "a.ấ"] {
            assert!(cua(t).is_err(), "{t}");
        }
    }
}
