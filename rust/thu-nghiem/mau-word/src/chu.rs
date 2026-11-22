//! Quy tắc chữ của ui/core/don_dang_ky.py + scripts/don_word.py (phần thuần, dùng cho cả đơn và thông báo).

use crate::xml::Kq;
use regex::Regex;
use rust_decimal::{Decimal, RoundingStrategy};
use serde_json::{Map, Value};
use std::sync::LazyLock;
use unicode_normalization::UnicodeNormalization;

pub type Don = Map<String, Value>;

pub const SO_TB: &str = "TB-ĐKĐĐ";

// biên dịch mẫu một lần: gọi lại cho từng thửa × 4 mức trình bày thì riêng việc biên dịch đã chậm hơn mọi thứ khác
type Mau = LazyLock<Result<Regex, regex::Error>>;
static HAN: Mau = LazyLock::new(|| {
    Regex::new(r"(?i)^(?:đến\s+ngày\s*)?(\d{1,2})\s*[/.-]\s*(\d{1,2})\s*[/.-]\s*(\d{4})$")
});
static NAM: Mau = LazyLock::new(|| Regex::new(r"^\d{1,2}[/.-]\d{1,2}[/.-](\d{4})$"));
static UBND: Mau = LazyLock::new(|| Regex::new(r"^(?i)(?:ủy|uỷ) ban nhân dân\s+(.+)"));

fn mau(m: &'static Mau) -> Kq<&'static Regex> {
    m.as_ref().map_err(|e| e.to_string().into())
}

pub fn cham(n: usize) -> String {
    "…".repeat(n)
}
pub fn cho_dai() -> String {
    cham(24)
}
pub fn cho_ngan() -> String {
    cham(8)
}
pub fn cho_cccd() -> String {
    cham(20)
}
pub fn cho_hep() -> String {
    cham(6)
}
pub fn dong_cham() -> String {
    ".".repeat(136)
}

fn chu(v: Option<&Value>) -> String {
    match v {
        None | Some(Value::Null) => String::new(),
        Some(Value::String(s)) => s.clone(),
        // ngày chọn trên lịch của ca thử: {"ngay": "yyyy-mm-dd"}
        Some(Value::Object(o)) => o
            .get("ngay")
            .and_then(Value::as_str)
            .and_then(Ngay::doc)
            .map(|n| n.dd_mm_yyyy())
            .unwrap_or_default(),
        Some(x) => x.to_string(),
    }
}

/// _gon: NFC, gộp khoảng trắng.
pub fn gon_s(s: &str) -> String {
    let s: String = s.nfc().collect();
    s.split_whitespace().collect::<Vec<_>>().join(" ")
}

pub fn gon(v: Option<&Value>) -> String {
    gon_s(&chu(v))
}

pub fn hoac(s: String, cho: String) -> String {
    if s.is_empty() { cho } else { s }
}

/// Ô nhiều dòng → các dòng có chữ.
pub fn gon_dong(v: Option<&Value>) -> Vec<String> {
    chu(v)
        .lines()
        .map(gon_s)
        .filter(|s| !s.is_empty())
        .collect()
}

pub fn ma(v: Option<&Value>) -> String {
    let s = gon(v);
    let p: Vec<&str> = s.split('+').map(str::trim).collect();
    if p.iter()
        .all(|p| (2..=4).contains(&p.len()) && p.bytes().all(|b| b.is_ascii_alphabetic()))
    {
        p.join("+").to_uppercase()
    } else {
        s
    }
}

pub fn so_dien_tich(s: &str) -> Option<Decimal> {
    let mut s = s.replace(' ', "");
    if s.is_empty() {
        return None;
    }
    let cham_dau = s.find('.');
    if s.matches('.').count() > 1 || matches!((cham_dau, s.find(',')), (Some(a), Some(b)) if a < b)
    {
        s = s.replace('.', "");
    }
    let s = s.replace(',', ".");
    s.parse().ok().or_else(|| Decimal::from_scientific(&s).ok())
}

pub fn in_dien_tich(x: Decimal) -> String {
    format!(
        "{:.1}",
        x.round_dp_with_strategy(1, RoundingStrategy::MidpointAwayFromZero)
    )
    .replace('.', ",")
}

pub fn dien_tich(v: Option<&Value>) -> String {
    let s = gon(v);
    so_dien_tich(&s).map_or(s, in_dien_tich)
}

/// (sử dụng chung, sử dụng riêng).
pub fn chung_rieng(tong: Option<&Value>, chung: Option<&Value>) -> (String, String) {
    let (st, sc) = (gon(tong), gon(chung));
    let (xt, xc) = (so_dien_tich(&st), so_dien_tich(&sc));
    if sc.is_empty() {
        return (cham(3), hoac(xt.map_or(st, in_dien_tich), cho_hep()));
    }
    match (xt, xc) {
        (Some(t), Some(c)) if c <= t => (in_dien_tich(c), in_dien_tich(t - c)),
        _ => (hoac(dien_tich(chung), cham(3)), cho_hep()),
    }
}

pub fn thoi_han(v: Option<&Value>) -> Kq<String> {
    let s = gon(v);
    let r = mau(&HAN)?;
    Ok(match r.captures(&s) {
        Some(m) => format!(
            "đến ngày {:0>2}/{:0>2}/{}",
            m[1].trim_start_matches('0'),
            m[2].trim_start_matches('0'),
            &m[3]
        ),
        None => s,
    })
}

pub fn nam_sinh(v: Option<&Value>) -> Kq<String> {
    let s = gon(v);
    let r = mau(&NAM)?;
    Ok(r.captures(&s).map_or(s.clone(), |m| m[1].to_string()))
}

/// Họ tên trên thông báo: chữ in hoa + năm sinh.
pub fn ten_in(d: &Don) -> Kq<String> {
    let ns = nam_sinh(d.get("nam_sinh"))?;
    let ten = hoac(gon(d.get("ho_ten")), cho_dai()).to_uppercase();
    Ok(if ns.is_empty() {
        ten
    } else {
        format!("{ten}, năm sinh: {ns}")
    })
}

/// Các dòng thửa đã nhập (có chữ ngoài các ô điền sẵn).
pub fn cac_thua(d: &Don) -> Vec<Don> {
    let Some(Value::Array(a)) = d.get("cac_thua") else {
        return vec![];
    };
    a.iter()
        .filter_map(Value::as_object)
        .filter(|t| {
            t.iter().any(|(k, v)| {
                !["dia_chi", "thoi_han", "nguon_goc"].contains(&k.as_str())
                    && !gon(Some(v)).is_empty()
            })
        })
        .cloned()
        .collect()
}

pub fn danh_sach(v: Option<&Value>) -> Vec<String> {
    match v {
        Some(Value::Array(a)) => a.iter().map(|x| gon(Some(x))).collect(),
        _ => vec![],
    }
}

pub fn giay_to_da_nop(d: &Don) -> Vec<String> {
    danh_sach(d.get("giay_to"))
        .into_iter()
        .filter(|s| !s.is_empty())
        .collect()
}

pub fn co_quan_xa(kinh_gui: &str) -> Kq<(String, String)> {
    let s = gon_s(kinh_gui);
    let r = mau(&UBND)?;
    Ok(match r.captures(&s) {
        Some(m) => ("ỦY BAN NHÂN DÂN".into(), m[1].to_uppercase()),
        None => (s.to_uppercase(), String::new()),
    })
}

pub fn xac_nhan_mac_dinh(d: &Don, ngay_dk: &str) -> Vec<String> {
    let mut gt = vec!["Đơn đăng ký đất đai".to_string()];
    gt.extend(giay_to_da_nop(d));
    vec![
        format!("- Thời điểm đăng ký đất đai: ngày {ngay_dk}."),
        format!(
            "- Thành phần hồ sơ đã kê khai, nộp để đăng ký: {}.",
            gt.join("; ")
        ),
        "- Tình trạng tranh chấp: không có tranh chấp.".to_string(),
    ]
}

pub fn muc_dich(mau: &str, v: Option<&Value>) -> String {
    let m = ma(v);
    if m.is_empty() || mau != "dat_o" {
        m
    } else {
        format!("Đất ở ({m})")
    }
}

#[derive(Clone, Copy)]
pub struct Ngay {
    pub d: u32,
    pub m: u32,
    pub y: u32,
}

impl Ngay {
    pub fn doc(s: &str) -> Option<Ngay> {
        let p: Vec<u32> = s.split('-').filter_map(|x| x.parse().ok()).collect();
        match p[..] {
            [y, m, d] => Some(Ngay { d, m, y }),
            _ => None,
        }
    }

    pub fn cua(v: Option<&Value>) -> Kq<Ngay> {
        v.and_then(|v| v.get("ngay"))
            .and_then(Value::as_str)
            .and_then(Ngay::doc)
            .ok_or_else(|| "ca thử thiếu ngày".into())
    }

    pub fn dd_mm_yyyy(&self) -> String {
        format!("{:02}/{:02}/{}", self.d, self.m, self.y)
    }

    /// NĐ 30/2020: ngày < 10 thêm số 0.
    pub fn so_ngay(&self) -> String {
        format!("{:02}", self.d)
    }

    /// NĐ 30/2020: tháng 1, 2 thêm số 0.
    pub fn so_thang(&self) -> String {
        if self.m < 3 {
            format!("{:02}", self.m)
        } else {
            self.m.to_string()
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn dien_tich_mot_chu_so() {
        let t = |s: &str| dien_tich(Some(&Value::from(s)));
        assert_eq!(t("1.436,35"), "1436,4");
        assert_eq!(t("300"), "300,0");
        assert_eq!(t("0,05"), "0,1");
        assert_eq!(t("khoảng 300"), "khoảng 300");
    }

    #[test]
    fn han() -> Kq<()> {
        let t = |s: &str| thoi_han(Some(&Value::from(s)));
        assert_eq!(t("5/1/2043")?, "đến ngày 05/01/2043");
        assert_eq!(t("Đến ngày 15.10.2043")?, "đến ngày 15/10/2043");
        assert_eq!(t("Lâu dài")?, "Lâu dài");
        Ok(())
    }
}
