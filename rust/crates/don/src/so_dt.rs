//! Diện tích (don_word.so_dien_tich / in_dien_tich): số thập phân như `Decimal`, làm tròn một chữ số, nửa ra xa số 0.

use std::sync::LazyLock;

use docx::khong_chac;
use loi::{Kq, py};
use regex::Regex;

/// Số thập phân, 12 chữ số sau dấu phẩy.
#[derive(Debug, Clone, Copy, PartialEq, Eq, PartialOrd, Ord)]
pub struct So(i128);

const LE: usize = 12;
const DON_VI: i128 = 1_000_000_000_000;

#[allow(clippy::expect_used)] // chỉ nhận mẫu viết sẵn trong mã
pub(crate) fn mau(s: &str) -> Regex {
    Regex::new(s).expect("mẫu regex viết sẵn")
}

static THUONG: LazyLock<Regex> = LazyLock::new(|| mau(r"^([+-]?)([0-9]*)(?:\.([0-9]*))?$"));
/// Dạng khác mà `Decimal` của Python cũng nhận.
static KHAC: LazyLock<Regex> = LazyLock::new(|| mau(r"^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$"));
static VO_CUNG: LazyLock<Regex> = LazyLock::new(|| mau(r"^[+-]?(?i:inf(?:inity)?|s?nan\d*)$"));

/// `so_dien_tich(s)`: "1436,3", "1436.3", "1.436,3", "300" → số; không phải số / trống → None.
pub fn doc(s: &str) -> Kq<Option<So>> {
    let mut s = py::cat(&py::nfc(s)).replace(' ', "");
    if s.is_empty() {
        return Ok(None);
    }
    let truoc_phay = matches!((s.find('.'), s.find(',')), (Some(a), Some(b)) if a < b);
    if s.matches('.').count() > 1 || truoc_phay {
        s = s.replace('.', "");
    }
    let s = s.replace(',', ".");
    let s = py::cat(&s).replace('_', "");
    if let Some(m) = THUONG.captures(&s) {
        let nhom = |i| m.get(i).map_or("", |x| x.as_str());
        let (am, nguyen, le) = (nhom(1) == "-", nhom(2), nhom(3));
        if nguyen.is_empty() && le.is_empty() {
            return Ok(None);
        }
        if nguyen.len() > 14 || le.len() > LE {
            return khong_chac("diện tích quá nhiều chữ số");
        }
        let so = |t: &str| t.bytes().fold(0i128, |a, c| a * 10 + i128::from(c - b'0'));
        let v = so(nguyen) * DON_VI + so(&format!("{le:0<LE$}"));
        if am && v == 0 {
            return khong_chac("diện tích âm 0");
        }
        return Ok(Some(So(if am { -v } else { v })));
    }
    if VO_CUNG.is_match(&s) {
        return Ok(None);
    }
    if KHAC.is_match(&s) {
        return khong_chac("diện tích viết dạng lạ");
    }
    Ok(None)
}

impl So {
    /// `in_dien_tich`: '300,0'
    pub fn chu(self) -> String {
        let phan_muoi = (self.0.abs() + DON_VI / 20) / (DON_VI / 10);
        format!("{}{},{}", if self.0 < 0 { "-" } else { "" }, phan_muoi / 10, phan_muoi % 10)
    }

    pub fn tru(self, b: So) -> So {
        So(self.0 - b.0)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn doc_va_in() {
        let t = |s: &str| doc(s).unwrap().map(So::chu);
        for (vao, ra) in [
            ("1436,3", "1436,3"),
            ("1436.35", "1436,4"),
            ("1.436,3", "1436,3"),
            ("1.436.300", "1436300,0"),
            ("300", "300,0"),
            (" 3 00 ", "300,0"),
            ("0,05", "0,1"),
            ("0,04", "0,0"),
            ("-5,25", "-5,3"),
            ("-0,04", "-0,0"),
            (",5", "0,5"),
            ("5,", "5,0"),
            ("1_0", "10,0"),
            ("1,436.3", ""),
        ] {
            assert_eq!(t(vao).unwrap_or_default(), ra, "{vao}");
        }
        for s in ["", "khoảng 300", "1,2,3", "+", ".", "nan", "Infinity", "1e", "3m2"] {
            assert_eq!(t(s), None, "{s}");
        }
        for s in ["1e3", "٣", "123456789012345", "0,1234567890123", "-0"] {
            assert!(doc(s).is_err(), "{s}");
        }
    }

    #[test]
    fn tru_va_so_sanh() {
        let s = |x: &str| doc(x).unwrap().unwrap();
        assert_eq!(s("1436,35").tru(s("36,3")).chu(), "1400,1");
        assert!(s("10") > s("9,99"));
    }
}
