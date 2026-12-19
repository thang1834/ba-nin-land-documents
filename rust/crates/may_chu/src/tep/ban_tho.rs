//! Bộ nhị phân Rust Windows cho máy thợ tự cập nhật (routers/goi_ma.py `ban_rust` / `tep_ban_rust`, trung_tam/ban_tho.py — 28/11/2026):
//! quản trị viên và khóa thợ (`cho_tho` — xac_thuc.TUYEN_CUA_THO). Đọc thư mục `<TRUNG_TAM_GOI_MA>/ban_tho/` như `ban_tho.doc_bo`;
//! NGUON có byte ngoài ASCII in được (Python `str.strip()` theo Unicode) → nhường.

use std::path::{Path, PathBuf};

use hyper::StatusCode;
use hyper::header::{self, HeaderValue};
use sha2::{Digest, Sha256};

use super::{TraTep, YeuCau, file_response, xong};
use crate::UngDung;
use crate::json_py::J;
use crate::loi_api::{KHONG_CO, Kq, Loi, api};

const THU_MUC: &str = "ban_tho";
const TEN_HIEN_TAI: &str = "HIEN_TAI";
const TEN_KE: &str = "SHA256SUMS";
const TEN_NGUON: &str = "NGUON";
const CAN: [&str; 2] = ["banin-tho.exe", "banin-tho-nen.exe"];

/// Khoảng trắng ASCII của `str.strip()`.
fn trang(c: char) -> bool {
    matches!(c, ' ' | '\t' | '\n' | '\r' | '\x0b' | '\x0c' | '\x1c'..='\x1f')
}

fn la_hex(s: &str, n: usize) -> bool {
    s.len() == n && s.bytes().all(|b| b.is_ascii_digit() || (b'a'..=b'f').contains(&b))
}

fn ten_dung(t: &str) -> bool {
    let mut c = t.chars();
    c.next().is_some_and(|d| d.is_ascii_alphanumeric()) && c.all(|x| x.is_ascii_alphanumeric() || matches!(x, '.' | '_' | '-'))
}

/// ban_tho.doc_ke
fn doc_ke(b: &[u8]) -> Option<Vec<(String, String)>> {
    let chu = std::str::from_utf8(b).ok().filter(|_| b.is_ascii())?;
    let mut dong: Vec<&str> = chu.split('\n').collect();
    if dong.last() == Some(&"") {
        dong.pop();
    }
    let mut ke: Vec<(String, String)> = Vec::new();
    for d in dong {
        let (sha, ten) = d.split_once("  ")?;
        if !la_hex(sha, 64) || !ten_dung(ten) || ten == TEN_KE || ke.iter().any(|(t, _)| t == ten) {
            return None;
        }
        ke.push((ten.to_string(), sha.to_string()));
    }
    (!ke.is_empty()).then_some(ke)
}

/// ban_tho.doc_nguon (khóa lặp: lần cuối). Không phải UTF-8 → {} như Python; ASCII có ký tự điều khiển / ngoài ASCII → nhường.
fn doc_nguon(b: &[u8]) -> Kq<Vec<(String, String)>> {
    let Ok(chu) = std::str::from_utf8(b) else { return Ok(Vec::new()) };
    if !b.iter().all(|&x| (0x20..0x7f).contains(&x) || matches!(x, b'\n' | b'\r' | b'\t')) {
        return Err(Loi::Nhuong("NGUON có ký tự lạ"));
    }
    let mut out: Vec<(String, String)> = Vec::new();
    for d in chu.split('\n') {
        if let Some((k, v)) = d.split_once('=') {
            let (k, v) = (k.trim_matches(trang).to_string(), v.trim_matches(trang).to_string());
            match out.iter_mut().find(|(x, _)| *x == k) {
                Some(cu) => cu.1 = v,
                None => out.push((k, v)),
            }
        }
    }
    Ok(out)
}

struct Bo {
    ban: String,
    dau: String,
    commit: String,
    cay_rust: String,
    /// (tên, sha256, cỡ) theo thứ tự SHA256SUMS
    tep: Vec<(String, String, u64)>,
    thu_muc: PathBuf,
}

fn la_tep(p: &Path) -> Option<u64> {
    std::fs::metadata(p).ok().filter(std::fs::Metadata::is_file).map(|m| m.len())
}

/// Tệp của bộ ghi trong SHA256SUMS: tệp thường, không phải liên kết tượng trưng (`p.is_symlink() or not p.is_file()` của bản Python).
fn la_tep_cua_bo(p: &Path) -> Option<u64> {
    let m = std::fs::symlink_metadata(p).ok()?;
    if m.file_type().is_symlink() {
        return None;
    }
    la_tep(p)
}

/// ban_tho.doc_bo: chưa cấu hình / chưa phát / hỏng / thiếu tệp → None.
fn doc_bo(app: &UngDung, ban: Option<&str>) -> Kq<Option<Bo>> {
    let Some(goc) = app.cau_hinh.goi_ma.as_ref().filter(|g| !g.as_os_str().is_empty()) else {
        return Ok(None);
    };
    let thu_muc = goc.join(THU_MUC);
    let ban = match ban {
        Some(b) => b.to_string(),
        None => {
            let Ok(b) = std::fs::read(thu_muc.join(TEN_HIEN_TAI)) else {
                return Ok(None);
            };
            if !b.is_ascii() {
                return Ok(None);
            }
            String::from_utf8_lossy(&b).trim_matches(trang).to_string()
        }
    };
    if !la_hex(&ban, 12) {
        return Ok(None);
    }
    let bo = thu_muc.join(&ban);
    let Ok(ke_byte) = std::fs::read(bo.join(TEN_KE)) else {
        return Ok(None);
    };
    let dau = hex(&Sha256::digest(&ke_byte));
    let Some(ke) = doc_ke(&ke_byte) else { return Ok(None) };
    if dau.get(..12) != Some(ban.as_str()) || CAN.iter().any(|c| !ke.iter().any(|(t, _)| t == c)) {
        return Ok(None);
    }
    let mut tep = Vec::new();
    for (ten, sha) in ke {
        let Some(co) = la_tep_cua_bo(&bo.join(&ten)) else { return Ok(None) };
        tep.push((ten, sha, co));
    }
    let nguon = match la_tep(&bo.join(TEN_NGUON)) {
        Some(_) => {
            let Ok(b) = std::fs::read(bo.join(TEN_NGUON)) else {
                return Ok(None);
            };
            doc_nguon(&b)?
        }
        None => Vec::new(),
    };
    let lay = |k: &str| nguon.iter().find(|(x, _)| x == k).map(|x| x.1.clone()).unwrap_or_default();
    Ok(Some(Bo {
        ban,
        dau,
        commit: lay("commit"),
        cay_rust: lay("cay_rust"),
        tep,
        thu_muc: bo,
    }))
}

fn hex(b: &[u8]) -> String {
    b.iter().map(|x| format!("{x:02x}")).collect()
}

/// GET /api/v1/tho/ban-rust
pub async fn ban_rust(yc: &YeuCau<'_>) -> Kq<TraTep> {
    let (kn, ai) = yc.vao().await?;
    ai.chi_admin()?;
    let Some(bo) = doc_bo(yc.app, None)? else {
        return Err(api(
            StatusCode::NOT_FOUND,
            KHONG_CO,
            "Máy chủ chưa phát bộ nhị phân Rust cho máy thợ.",
            None,
        ));
    };
    let goc = yc.goc_url_for()?;
    let tep = bo
        .tep
        .iter()
        .map(|(ten, sha, co)| {
            J::Dict(vec![
                ("ten".into(), J::Chu(ten.clone())),
                ("sha256".into(), J::Chu(sha.clone())),
                ("co".into(), J::So(co.to_string())),
                ("url".into(), J::Chu(format!("{goc}/api/v1/tho/ban-rust/{}/tep/{ten}", bo.ban))),
            ])
        })
        .collect();
    let than = J::Dict(vec![
        ("ban".into(), J::Chu(bo.ban.clone())),
        ("dau".into(), J::Chu(bo.dau.clone())),
        ("commit".into(), J::Chu(bo.commit.clone())),
        ("cay_rust".into(), J::Chu(bo.cay_rust.clone())),
        ("tep".into(), J::Ds(tep)),
    ]);
    let than = serde_json::to_vec(&than).map_err(|_| Loi::Nhuong("không viết được JSON"))?;
    xong(kn).await?;
    Ok(TraTep::json(StatusCode::OK, than))
}

/// GET /api/v1/tho/ban-rust/{ban}/tep/{ten}
pub async fn tep(yc: &YeuCau<'_>) -> Kq<TraTep> {
    yc.khong_range()?;
    let (kn, ai) = yc.vao().await?;
    ai.chi_admin()?;
    let ten = yc.phan(1)?;
    let duong = doc_bo(yc.app, Some(yc.phan(0)?))?
        .filter(|b| ten == TEN_KE || b.tep.iter().any(|(t, ..)| t == ten))
        .map(|b| b.thu_muc.join(ten));
    let Some(duong) = duong else {
        return Err(api(
            StatusCode::NOT_FOUND,
            KHONG_CO,
            "Không có tệp này trong bộ nhị phân Rust của máy thợ.",
            None,
        ));
    };
    let f = std::fs::File::open(&duong).map_err(|_| Loi::Nhuong("không mở được tệp của bộ máy thợ"))?;
    // #1034: bộ nhị phân thợ tải có đăng nhập/khóa thợ không đệm, như routers/goi_ma.py tep_ban_rust
    let tl = file_response(f, "application/octet-stream", Some(("attachment", ten)))?
        .dau(header::CACHE_CONTROL, HeaderValue::from_static("private, no-store"));
    xong(kn).await?;
    Ok(tl)
}

#[cfg(test)]
mod test {
    use super::*;

    #[test]
    fn doc_ke_va_nguon_nhu_python() {
        let a = "a".repeat(64);
        assert_eq!(doc_ke(format!("{a}  x.exe\n").as_bytes()).map(|k| k.len()), Some(1));
        for la in [
            "",
            "\n",
            &format!("{a}  x.exe\r\n"),
            &format!("{a}  SHA256SUMS\n"),
            &format!("{a}  x\n{a}  x\n"),
        ] {
            assert!(doc_ke(la.as_bytes()).is_none(), "{la:?}");
        }
        let n = doc_nguon(b"commit = c1 \r\ncay_rust=r\nx\ncommit=c2\n").unwrap();
        assert_eq!(n, vec![("commit".into(), "c2".into()), ("cay_rust".into(), "r".into())]);
        assert!(doc_nguon(b"\xff").unwrap().is_empty());
        assert!(doc_nguon("commit=á".as_bytes()).is_err() && doc_nguon(b"commit=\x01").is_err());
    }
}
