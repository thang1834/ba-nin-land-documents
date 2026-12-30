//! Đọc ngày (scripts/ocr/validate.to_date, extract.parse_date, review.birth_year; ui/core/ra_soat.doc_ngay).

use std::fmt;

use regex::{Captures, Regex};

use crate::loi::{Kq, Loi};
use crate::py::{self, cat, re};

#[derive(Debug, Clone, Copy, PartialEq, Eq, PartialOrd, Ord)]
pub struct Ngay {
    pub nam: i32,
    pub thang: u8,
    pub ngay: u8,
}

impl Ngay {
    /// `date(y, m, d)`; None = ValueError
    pub fn moi(nam: i64, thang: i64, ngay: i64) -> Option<Ngay> {
        let nhuan = nam % 4 == 0 && (nam % 100 != 0 || nam % 400 == 0);
        let dai = match thang {
            1 | 3 | 5 | 7 | 8 | 10 | 12 => 31,
            4 | 6 | 9 | 11 => 30,
            2 if nhuan => 29,
            2 => 28,
            _ => return None,
        };
        if !(1..=9999).contains(&nam) || !(1..=dai).contains(&ngay) {
            return None;
        }
        Some(Ngay {
            nam: i32::try_from(nam).ok()?,
            thang: u8::try_from(thang).ok()?,
            ngay: u8::try_from(ngay).ok()?,
        })
    }

    /// `str(d)`
    pub fn iso(self) -> String {
        format!("{:04}-{:02}-{:02}", self.nam, self.thang, self.ngay)
    }
}

/// `f'{d:%d/%m/%Y}'`
impl fmt::Display for Ngay {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(f, "{:02}/{:02}/{:04}", self.ngay, self.thang, self.nam)
    }
}

/// Ba nhóm số của mẫu, theo thứ tự trong chuỗi.
fn ba_so(rx: &Regex, s: &str) -> Option<[i64; 3]> {
    let m: Captures = rx.captures(s)?;
    let so = |i| m.get(i).and_then(|x| py::so_nguyen(x.as_str()));
    Some([so(1)?, so(2)?, so(3)?])
}

re!(DMY, r"^~*(\d{1,2})~*[/.\-]~*(\d{1,2})~*[/.\-]~*(\d{4})~*$");
re!(DMY_GACH, r"^(\d{1,2})~*/~*(\d{1,2})~*/~*(\d{4})$");
re!(ISO, r"^([0-9]{4})-([0-9]{2})-([0-9]{2})$");

/// `extract.parse_date`
pub fn parse_date(raw: &str) -> Option<Ngay> {
    let [d, m, y] = ba_so(&DMY, raw)?;
    Ngay::moi(y, m, d)
}

/// `validate.to_date` với chuỗi
pub fn ngay(v: &str) -> Option<Ngay> {
    let s = cat(v);
    if let Some([d, m, y]) = ba_so(&DMY_GACH, s) {
        return Ngay::moi(y, m, d);
    }
    let [y, m, d] = ba_so(&ISO, s)?;
    Ngay::moi(y, m, d)
}

/// `review.birth_year` với chuỗi: năm trơn 18xx–20xx → chính nó, khác → ''
pub fn nam_sinh(v: &str) -> &str {
    let s = cat(v);
    let hai = s
        .strip_prefix("18")
        .or_else(|| s.strip_prefix("19"))
        .or_else(|| s.strip_prefix("20"));
    if hai.is_some_and(|t| t.chars().all(py::la_d) && py::dai(t) == 2) {
        s
    } else {
        ""
    }
}

/// Kết quả `ra_soat.doc_ngay`.
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum OoNgay {
    Trong,
    Ngay(Ngay),
    Nam(String),
}

re!(NAM_TRUOC, r"^(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})(?:[ T]\d{1,2}:\d{2}(?::\d{2})?)?$");
re!(NGAY_TRUOC, r"^(\d{1,2})~*[-/.~]~*(\d{1,2})~*[-/.~]~*(\d{4})$");
re!(LIEN, r"^(\d{2})(\d{2})(\d{4})$");
re!(CHU, r"^(?i:ng[àa]y)~*(\d{1,2})~*(?i:th[áa]ng)~*(\d{1,2})~*(?i:n[ăa]m)~*(\d{4})$");

/// `ra_soat.doc_ngay`
pub fn doc_ngay(s: &str, nam: bool) -> Kq<OoNgay> {
    let s = cat(&py::nfc(s)).to_string();
    if s.is_empty() {
        return Ok(OoNgay::Trong);
    }
    if nam && !nam_sinh(&s).is_empty() {
        return Ok(OoNgay::Nam(s));
    }
    let nmt = ba_so(&NAM_TRUOC, &s).or_else(|| {
        let [d, m, y] = ba_so(&NGAY_TRUOC, &s).or_else(|| ba_so(&LIEN, &s)).or_else(|| ba_so(&CHU, &s))?;
        Some([y, m, d])
    });
    let Some([y, m, d]) = nmt else {
        let them = if nam { " hay năm sinh yyyy" } else { "" };
        return Err(Loi::GiaTri(format!("\"{s}\" không phải ngày đầy đủ dd/mm/yyyy{them}")));
    };
    match Ngay::moi(y, m, d).filter(|_| (1800..=2100).contains(&y)) {
        Some(n) => Ok(OoNgay::Ngay(n)),
        None => Err(Loi::GiaTri(format!("\"{s}\" không phải ngày có thật (dd/mm/yyyy)"))),
    }
}
