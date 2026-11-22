//! Số tờ, số thửa, khóa tờ-thửa, khóa sắp (scripts/config.py, Bước 1, Bước 5, ui/core/tracker_io, ui/core/ban_do).

use crate::chu::{khong_dau, nfc};
use crate::loi::{Kq, Loi, khong_chac};
use crate::py::{self, cat, re};

/// Toàn chữ số thì bỏ số 0 đầu ('047' → '47', '00' → '0'); khác thì giữ.
fn bo_so_0(s: &str) -> &str {
    if !py::isdigit(s) {
        return s;
    }
    let t = s.trim_start_matches('0');
    if t.is_empty() { "0" } else { t }
}

/// Bỏ ".0" cuối; `dau_tru`: phần trước được có dấu trừ (Bước 1, Bước 5).
fn bo_cham_0(s: &str, dau_tru: bool) -> &str {
    match s.strip_suffix(".0") {
        Some(t) if py::isdigit(if dau_tru { t.trim_start_matches('-') } else { t }) => t,
        _ => s,
    }
}

/// `config.chuan_to`
pub fn chuan_to(v: &str) -> String {
    bo_so_0(bo_cham_0(&nfc(v), false)).to_string()
}

/// Bước 1 `norm_number_text`
pub fn norm_number_text(v: &str) -> &str {
    bo_so_0(bo_cham_0(cat(v), true))
}

/// Bước 1 `make_key`
pub fn make_key(to: &str, thua: &str) -> String {
    noi_khoa(norm_number_text(to), norm_number_text(thua))
}

/// Bước 5 `khoa_to_thua` (NFC trước)
pub fn khoa_to_thua(to: &str, thua: &str) -> String {
    noi_khoa(norm_number_text(&py::nfc(to)), norm_number_text(&py::nfc(thua)))
}

fn noi_khoa(a: &str, b: &str) -> String {
    if a.is_empty() || b.is_empty() {
        return String::new();
    }
    format!("{a}_{b}")
}

re!(DAY, r"^(\d+)[-–](\d+)$"); // phần đã tách theo khoảng trắng nên không còn \s quanh gạch

/// `config.doc_day_to` với một chuỗi
pub fn doc_day_to(chuoi: &str) -> Kq<Vec<String>> {
    let s = nfc(chuoi);
    let mut ra: Vec<String> = Vec::new();
    for phan in s.split(|c| c == ',' || c == ';' || py::la_trang(c)).filter(|p| !p.is_empty()) {
        let moi: Vec<String> = if let Some(m) = DAY.captures(phan) {
            let so = |i| m.get(i).and_then(|x| py::so_nguyen(x.as_str()));
            let (Some(a), Some(b)) = (so(1), so(2)) else {
                return khong_chac("số tờ quá dài");
            };
            if a > b || b - a > 500 {
                return Err(Loi::GiaTri(format!("dãy \"{phan}\" không hợp lệ")));
            }
            (a..=b).map(|i| i.to_string()).collect()
        } else if phan.bytes().all(|b| b.is_ascii_alphanumeric()) {
            vec![chuan_to(phan)]
        } else {
            return Err(Loi::GiaTri(format!("\"{phan}\" không phải số tờ (ghi 232, 234-236)")));
        };
        for t in moi {
            if !ra.contains(&t) {
                ra.push(t);
            }
        }
    }
    Ok(ra)
}

/// `config.chuoi_day_to`
pub fn chuoi_day_to<S: AsRef<str>>(ds: &[S]) -> Kq<String> {
    let mut so = std::collections::BTreeSet::new();
    let mut khac: Vec<&str> = Vec::new();
    for t in ds.iter().map(AsRef::as_ref) {
        if py::isdigit(t) {
            match py::so_nguyen(t) {
                Some(n) => so.insert(n),
                None => return khong_chac("số tờ quá dài"),
            };
        } else if !khac.contains(&t) {
            khac.push(t);
        }
    }
    let mut ra: Vec<String> = Vec::new();
    let mut dang: Option<(i64, i64)> = None;
    let mut xong = |d: Option<(i64, i64)>| {
        if let Some((a, b)) = d {
            ra.push(if a == b { a.to_string() } else { format!("{a}-{b}") });
        }
    };
    for n in so {
        dang = match dang {
            Some((a, b)) if b + 1 == n => Some((a, n)),
            d => {
                xong(d);
                Some((n, n))
            }
        };
    }
    xong(dang);
    ra.extend(khac.into_iter().map(str::to_string));
    Ok(ra.join(", "))
}

const XA_NHAT: i64 = 1_000_000_000;

/// `ui/core/ban_do._khoa_sap`: (tờ, chữ tờ, thửa, chữ thửa)
pub fn khoa_sap_to_thua(k: &str) -> Kq<(i64, String, i64, String)> {
    let (a, b) = k.split_once('_').unwrap_or((k, ""));
    let so = |s: &str| match py::so_nguyen(s) {
        Some(n) => Ok(n),
        None if py::isdigit(s) => khong_chac("số quá dài"),
        None => Ok(XA_NHAT),
    };
    Ok((so(a)?, a.to_string(), so(b)?, b.to_string()))
}

/// Đoạn của khóa sắp chữ: số so theo giá trị, chữ so theo mã ký tự; số đứng trước chữ.
#[derive(Debug, Clone, PartialEq, Eq, PartialOrd, Ord)]
pub enum Doan {
    So(i64),
    Chu(String),
}

/// Khóa sắp một ô (`tracker_io.khoa_sap`): số đứng trước chữ.
#[derive(Debug, Clone, PartialEq)]
pub enum KhoaSap {
    So(f64),
    Chu(Vec<Doan>),
}

re!(SO, r"^-?\d+(?:[.,]\d+)?$");

/// `tracker_io.khoa_sap`; ô trống → None
pub fn khoa_sap(v: &str) -> Kq<Option<KhoaSap>> {
    let s = cat(v);
    if s.is_empty() {
        return Ok(None);
    }
    if SO.is_match(s) {
        return match py::float(&s.replace(',', ".")) {
            Some(x) => Ok(Some(KhoaSap::So(x))),
            None => khong_chac("số lạ"),
        };
    }
    let d = khong_dau(s);
    let mut ra = Vec::new();
    let mut con = d.as_str();
    while let Some(c) = con.chars().next() {
        let la_so = py::la_d(c);
        let het = con.find(|x| py::la_d(x) != la_so).unwrap_or(con.len());
        let (dau, sau) = con.split_at(het);
        ra.push(match py::so_nguyen(dau).filter(|_| la_so) {
            Some(n) => Doan::So(n),
            None if py::isdigit(dau) => return khong_chac("số quá dài hay số mũ"),
            None => Doan::Chu(dau.to_string()),
        });
        con = sau;
    }
    Ok(Some(KhoaSap::Chu(ra)))
}
