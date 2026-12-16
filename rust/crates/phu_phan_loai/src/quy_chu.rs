//! quy_chu.json: {can: {mã: {cột: giá trị, 'Thời điểm': …}}, ngoai: như vậy, ho_so: {mã: mã hồ sơ}}.

use std::collections::{HashMap, HashSet};

use serde_json::{Map, Value};
use unicode_normalization::UnicodeNormalization;
use xlsx::{Kq, Loi, loi};

pub const COT_MA: &str = "Mã tờ-thửa";
/// Cột quy chủ ghi đè (= trung_tam/phan_loai_phu.COT_SUA).
pub const COT_SUA: [&str; 3] = ["Tên chủ", "Ghi chú", "Thông tin chủ"];
pub const COT_HO_SO: &str = "Tên hồ sơ";

pub struct QuyChu {
    pub can: HashMap<String, Map<String, Value>>,
    pub ngoai: Vec<(String, Map<String, Value>)>,
    pub ho_so: HashMap<String, String>,
    /// Có khóa mà ô kiểu ngày / lỗi ngày của openpyxl đọc ra chuỗi có thể trùng — xem `sheet::khoa`.
    pub khoa_giong_ngay: bool,
    pub khoa_giong_cong_thuc: bool,
}

/// str.strip() của Python: khoảng trắng Unicode và bốn ký tự phân cách U+001C…U+001F.
pub fn cat(s: &str) -> &str {
    s.trim_matches(|c: char| c.is_whitespace() || ('\u{1c}'..='\u{1f}').contains(&c))
}

/// `_chu` của bản Python: NFC rồi bỏ khoảng trắng hai đầu.
pub fn chu(s: &str) -> String {
    cat(&s.nfc().collect::<String>()).to_string()
}

/// `_chu(v)` với v lấy từ JSON (Python: str(v)).
pub fn chu_json(v: Option<&Value>) -> Kq<String> {
    Ok(match v {
        None | Some(Value::Null) => String::new(),
        Some(Value::String(s)) => chu(s),
        Some(Value::Bool(b)) => if *b { "True" } else { "False" }.to_string(),
        Some(Value::Number(n)) => match n.as_f64() {
            // số nguyên vượt u64 / "-0": serde_json đọc thành số thực, json của Python giữ số nguyên
            Some(f) if n.is_f64() && f.fract() == 0.0 && (f.abs() >= 9.2e18 || f.is_sign_negative() && f == 0.0) => {
                return loi("quy chủ: số không chắc đọc như Python");
            }
            Some(f) if n.is_f64() => repr(f),
            _ => n.to_string(),
        },
        Some(Value::Array(_) | Value::Object(_)) => return loi("quy chủ: giá trị không phải chữ / số"),
    })
}

/// repr(float) của Python.
pub fn repr(f: f64) -> String {
    if !f.is_finite() {
        return if f.is_nan() {
            "nan"
        } else if f > 0.0 {
            "inf"
        } else {
            "-inf"
        }
        .to_string();
    }
    let s = format!("{f:e}");
    let (so, mu) = s.split_once('e').unwrap_or((&s, "0"));
    let mu: i32 = mu.parse().unwrap_or(0);
    if (-4..16).contains(&mu) {
        let t = format!("{f}");
        return if t.contains('.') { t } else { format!("{t}.0") };
    }
    format!("{so}e{}{:02}", if mu < 0 { '-' } else { '+' }, mu.abs())
}

/// `qc.get(khóa) or {}`.
fn bang(qc: &Map<String, Value>, khoa: &str) -> Kq<Map<String, Value>> {
    match qc.get(khoa) {
        None | Some(Value::Null | Value::Bool(false)) => Ok(Map::new()),
        Some(Value::Object(m)) => Ok(m.clone()),
        Some(Value::Array(a)) if a.is_empty() => Ok(Map::new()),
        Some(_) => loi(format!("quy chủ: \"{khoa}\" không phải bảng")),
    }
}

fn dong(v: Value) -> Kq<Map<String, Value>> {
    match v {
        Value::Object(m) => Ok(m),
        _ => loi("quy chủ: thửa không phải bảng"),
    }
}

impl QuyChu {
    pub fn doc(b: &[u8]) -> Kq<Self> {
        let Value::Object(qc) = serde_json::from_slice(b).map_err(|e| Loi(format!("JSON quy chủ: {e}")))? else {
            return loi("quy chủ: JSON không phải bảng");
        };
        let mut can = HashMap::new();
        // serde_json::Map duyệt theo thứ tự khóa, dict của Python theo thứ tự trong file: hai mã trùng sau _chu thì không biết mã nào thắng
        for (m, v) in bang(&qc, "can")? {
            if can.insert(chu(&m), dong(v)?).is_some() {
                return loi("quy chủ: hai mã trùng nhau sau chuẩn hóa");
            }
        }
        let ngoai = bang(&qc, "ngoai")?
            .into_iter()
            .map(|(m, v)| Ok((chu(&m), dong(v)?)))
            .collect::<Kq<Vec<_>>>()?;
        let mut ho_so = HashMap::new();
        for (m, v) in bang(&qc, "ho_so")? {
            if ho_so.insert(chu(&m), chu_json(Some(&v))?).is_some() {
                return loi("quy chủ: hai mã hồ sơ trùng nhau sau chuẩn hóa");
            }
        }
        let khoa: HashSet<&String> = can.keys().chain(ho_so.keys()).collect();
        if khoa.iter().any(|k| k.is_empty()) {
            // openpyxl coi mọi dòng trống (cả dòng không có trong XML) là thửa này
            return loi("quy chủ: mã thửa rỗng");
        }
        let khoa_giong_ngay = khoa.iter().any(|k| giong_ngay(k));
        let khoa_giong_cong_thuc = khoa.iter().any(|k| k.starts_with('='));
        Ok(QuyChu {
            can,
            ngoai,
            ho_so,
            khoa_giong_ngay,
            khoa_giong_cong_thuc,
        })
    }

    pub fn co(&self, ma: &str) -> bool {
        self.can.contains_key(ma) || self.ho_so.contains_key(ma)
    }
}

/// Chuỗi có thể là str() của một ngày / giờ (luôn có ":") hay ô ngày ngoài giới hạn của openpyxl.
pub fn giong_ngay(s: &str) -> bool {
    s.contains(':') || s == "#VALUE!"
}

/// Giá trị ghi vào ô như Cell.value của openpyxl: cắt 32.767 ký tự, từ chối ký tự điều khiển; mã lỗi Excel thành ô lỗi.
pub struct OMoi {
    pub chu: String,
    pub la_loi: bool,
}

impl OMoi {
    pub fn tu(s: &str) -> Kq<Self> {
        let chu: String = s.chars().take(32_767).collect();
        if chu
            .chars()
            .any(|c| (c < ' ' && !matches!(c, '\t' | '\n' | '\r')) || matches!(c, '\u{fffe}' | '\u{ffff}'))
        {
            return loi("quy chủ: giá trị có ký tự không ghi được vào Excel");
        }
        let la_loi = matches!(
            chu.as_str(),
            "#NULL!" | "#DIV/0!" | "#VALUE!" | "#REF!" | "#NAME?" | "#NUM!" | "#N/A"
        );
        Ok(OMoi { chu, la_loi })
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn chu_nhu_python() {
        assert_eq!(chu("\u{1c} To\u{302}\u{323}\u{a0}\u{3000}"), "Tộ");
        assert_eq!(chu(" 1_2\n"), "1_2");
    }

    #[test]
    fn repr_nhu_python() {
        for (f, s) in [
            (1.0, "1.0"),
            (0.1, "0.1"),
            (1e16, "1e+16"),
            (1.5e15, "1500000000000000.0"),
            (0.0001, "0.0001"),
            (1.25e-5, "1.25e-05"),
        ] {
            assert_eq!(repr(f), s);
        }
    }

    #[test]
    fn doc_json() {
        let q = QuyChu::doc(r#"{"can":{" 1_2 ":{"Tên chủ":null}},"ngoai":null,"ho_so":{"1_3":5}}"#.as_bytes()).unwrap();
        assert!(q.co("1_2") && q.co("1_3") && q.ngoai.is_empty());
        assert_eq!(q.ho_so["1_3"], "5");
        assert!(QuyChu::doc(r#"{"can":{" ":{}}}"#.as_bytes()).is_err());
        assert!(QuyChu::doc(r#"{"can":{"1":[]}}"#.as_bytes()).is_err());
        assert!(QuyChu::doc(b"[]").is_err());
        // trùng sau NFC / bỏ khoảng trắng: thứ tự khóa của Python quyết định giá trị nào thắng
        assert!(QuyChu::doc(r#"{"can":{"1_2 ":{"Tên chủ":"a"},"1_2":{"Tên chủ":"b"}}}"#.as_bytes()).is_err());
        assert!(QuyChu::doc("{\"ho_so\":{\"T\u{1ed9}\":\"a\",\"To\u{302}\u{323}\":\"b\"}}".as_bytes()).is_err());
        // số nguyên lớn / -0: json của Python giữ số nguyên
        for so in ["100000000000000000000", "-0", "1e19"] {
            assert!(QuyChu::doc(format!(r#"{{"ho_so":{{"1_2":{so}}}}}"#).as_bytes()).is_err(), "{so}");
        }
        assert_eq!(QuyChu::doc(br#"{"ho_so":{"1_2":-5,"1_3":2.5}}"#).unwrap().ho_so["1_2"], "-5");
    }

    #[test]
    fn gia_tri_o() {
        assert!(OMoi::tu("#N/A").unwrap().la_loi);
        assert!(!OMoi::tu("=A1").unwrap().la_loi);
        assert!(OMoi::tu("a\u{b}").is_err());
        assert_eq!(OMoi::tu(&"ạ".repeat(40_000)).unwrap().chu.chars().count(), 32_767);
    }
}
