//! Diện tích và số viết tay (scripts/ocr/extract.py).

use crate::py::{self, cat, re};

re!(KIEU_VIET, r"^\d{1,3}(?:\.\d{3})+,\d+$");
re!(KIEU_ANH, r"^\d{1,3}(?:,\d{3})+\.\d+$");
re!(NGHIN, r"^[1-9]\d{0,2}(?:\.\d{3})+$");

/// `extract.parse_area`: '1.751,1' → 1751.1; mơ hồ → None
pub fn parse_area(raw: &str) -> Option<f64> {
    let s = cat(raw).replace(' ', "");
    if s.is_empty() {
        return None;
    }
    let dem = |c| s.matches(c).count();
    let (phay, cham) = (dem(','), dem('.'));
    let t = if phay > 0 && cham > 0 {
        if KIEU_VIET.is_match(&s) {
            s.replace('.', "").replace(',', ".")
        } else if KIEU_ANH.is_match(&s) {
            s.replace(',', "")
        } else {
            return None;
        }
    } else if phay == 1 {
        s.replace(',', ".")
    } else if NGHIN.is_match(&s) {
        s.replace('.', "")
    } else if phay > 1 || cham > 1 {
        return None;
    } else {
        s
    };
    py::float(&t)
}
