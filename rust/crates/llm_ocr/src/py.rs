//! Hành vi chuỗi / JSON của Python mà `llm_ocr.py` dựa vào: khoảng trắng (`str.isspace`), strip / split / splitlines, `json.loads` giữ
//! thứ tự khóa (khóa trùng: giữ chỗ cũ, lấy giá trị sau), `str()` / `repr()` và `json.dumps(ensure_ascii=False)` — các câu lỗi ghép từ
//! thân phản hồi phải trùng bản Python.

use std::fmt::Write as _;

use serde::de::{self, Deserialize, Deserializer, MapAccess, SeqAccess, Visitor};
use unicode_properties::{GeneralCategory, UnicodeGeneralCategory};

use crate::KhongChac;

/// `str.isspace`: khoảng trắng Unicode và thêm \x1c–\x1f.
pub(crate) fn la_trang(c: char) -> bool {
    c.is_whitespace() || ('\u{1c}'..='\u{1f}').contains(&c)
}

/// `s.strip()`
pub(crate) fn strip(s: &str) -> &str {
    s.trim_matches(la_trang)
}

/// `s.lstrip()`
pub(crate) fn lstrip(s: &str) -> &str {
    s.trim_start_matches(la_trang)
}

/// `' '.join(s.split())`
pub(crate) fn gop_trang(s: &str) -> String {
    s.split(la_trang).filter(|t| !t.is_empty()).collect::<Vec<_>>().join(" ")
}

/// `s[:n]` (theo ký tự)
pub(crate) fn dau(s: &str, n: usize) -> &str {
    match s.char_indices().nth(n) {
        Some((i, _)) => &s[..i],
        None => s,
    }
}

/// `s.splitlines()`
pub(crate) fn cac_dong(s: &str) -> Vec<&str> {
    let mut ra = Vec::new();
    let mut tu = 0;
    let mut it = s.char_indices().peekable();
    while let Some((i, c)) = it.next() {
        if matches!(
            c,
            '\n' | '\r' | '\u{b}' | '\u{c}' | '\u{1c}' | '\u{1d}' | '\u{1e}' | '\u{85}' | '\u{2028}' | '\u{2029}'
        ) {
            ra.push(&s[tu..i]);
            tu = i + c.len_utf8();
            if c == '\r' && it.peek().is_some_and(|(_, d)| *d == '\n') {
                it.next();
                tu += 1;
            }
        }
    }
    if tu < s.len() {
        ra.push(&s[tu..]);
    }
    ra
}

/// Giá trị JSON như `json.loads` trả (dict giữ thứ tự khóa).
#[derive(Debug, Clone, PartialEq)]
pub enum J {
    Null,
    Bool(bool),
    Int(i128),
    Float(f64),
    Str(String),
    Arr(Vec<J>),
    Obj(Vec<(String, J)>),
}

impl J {
    /// `bool(x)`
    pub(crate) fn that(&self) -> bool {
        match self {
            J::Null => false,
            J::Bool(b) => *b,
            J::Int(i) => *i != 0,
            J::Float(f) => *f != 0.0,
            J::Str(s) => !s.is_empty(),
            J::Arr(a) => !a.is_empty(),
            J::Obj(o) => !o.is_empty(),
        }
    }

    /// `x[k]` / `x.get(k)` trên dict; không phải dict → None.
    pub(crate) fn get(&self, k: &str) -> Option<&J> {
        match self {
            J::Obj(o) => o.iter().find(|(t, _)| t == k).map(|(_, v)| v),
            _ => None,
        }
    }

    /// `x[0]` rồi tra khóa tiếp: chỉ list không rỗng cho phần tử dùng được (str cho một ký tự, tra khóa trên đó là TypeError).
    pub(crate) fn dau_tien(&self) -> Option<&J> {
        match self {
            J::Arr(a) => a.first(),
            _ => None,
        }
    }

    /// `str(x)`
    pub(crate) fn str_py(&self) -> String {
        match self {
            J::Str(s) => s.clone(),
            _ => {
                let mut ra = String::new();
                self.repr(&mut ra);
                ra
            }
        }
    }

    /// `repr(x)`
    pub(crate) fn repr(&self, ra: &mut String) {
        match self {
            J::Null => ra.push_str("None"),
            J::Bool(true) => ra.push_str("True"),
            J::Bool(false) => ra.push_str("False"),
            J::Int(i) => {
                let _ = write!(ra, "{i}");
            }
            J::Float(f) => ra.push_str(&so_thuc(*f, false)),
            J::Str(s) => repr_chuoi(s, ra),
            J::Arr(a) => {
                ra.push('[');
                for (i, v) in a.iter().enumerate() {
                    if i > 0 {
                        ra.push_str(", ");
                    }
                    v.repr(ra);
                }
                ra.push(']');
            }
            J::Obj(o) => {
                ra.push('{');
                for (i, (k, v)) in o.iter().enumerate() {
                    if i > 0 {
                        ra.push_str(", ");
                    }
                    repr_chuoi(k, ra);
                    ra.push_str(": ");
                    v.repr(ra);
                }
                ra.push('}');
            }
        }
    }

    /// `json.dumps(x, ensure_ascii=False)`
    pub(crate) fn dumps(&self, ra: &mut String) {
        match self {
            J::Null => ra.push_str("null"),
            J::Bool(true) => ra.push_str("true"),
            J::Bool(false) => ra.push_str("false"),
            J::Int(i) => {
                let _ = write!(ra, "{i}");
            }
            J::Float(f) => ra.push_str(&so_thuc(*f, true)),
            J::Str(s) => chuoi_json(s, ra),
            J::Arr(a) => {
                ra.push('[');
                for (i, v) in a.iter().enumerate() {
                    if i > 0 {
                        ra.push_str(", ");
                    }
                    v.dumps(ra);
                }
                ra.push(']');
            }
            J::Obj(o) => {
                ra.push('{');
                for (i, (k, v)) in o.iter().enumerate() {
                    if i > 0 {
                        ra.push_str(", ");
                    }
                    chuoi_json(k, ra);
                    ra.push_str(": ");
                    v.dumps(ra);
                }
                ra.push('}');
            }
        }
    }
}

/// `repr(float)` (json: `json.dumps` — NaN / Infinity)
pub(crate) fn so_thuc(f: f64, json: bool) -> String {
    if f.is_nan() {
        return if json { "NaN" } else { "nan" }.into();
    }
    if f.is_infinite() {
        return match (f > 0.0, json) {
            (true, true) => "Infinity",
            (false, true) => "-Infinity",
            (true, false) => "inf",
            (false, false) => "-inf",
        }
        .into();
    }
    // `{:e}` cho dãy chữ số ngắn nhất đọc lại đúng (như repr của Python), dựng lại theo quy tắc 'r': mũ khi decpt ≤ -4 hoặc > 16
    let e = format!("{f:e}");
    let (am, e) = match e.strip_prefix('-') {
        Some(r) => (true, r),
        None => (false, e.as_str()),
    };
    let (dinh, mu) = e.split_once('e').unwrap_or((e, "0"));
    let mu: i64 = mu.parse().unwrap_or(0);
    let so: String = dinh.chars().filter(|c| *c != '.').collect();
    let decpt = mu + 1;
    let n = so.len() as i64;
    let than = if decpt <= -4 || decpt > 16 {
        let dinh = if so.len() > 1 {
            format!("{}.{}", &so[..1], &so[1..])
        } else {
            so.clone()
        };
        format!("{dinh}e{}{:02}", if mu < 0 { '-' } else { '+' }, mu.abs())
    } else if decpt <= 0 {
        format!("0.{}{so}", "0".repeat((-decpt) as usize))
    } else if decpt >= n {
        format!("{so}{}.0", "0".repeat((decpt - n) as usize))
    } else {
        format!("{}.{}", &so[..decpt as usize], &so[decpt as usize..])
    };
    if am { format!("-{than}") } else { than }
}

/// `str.isprintable` của một ký tự (dấu cách in được)
fn in_duoc(c: char) -> bool {
    c == ' '
        || !matches!(
            c.general_category(),
            GeneralCategory::Control
                | GeneralCategory::Format
                | GeneralCategory::Surrogate
                | GeneralCategory::PrivateUse
                | GeneralCategory::Unassigned
                | GeneralCategory::LineSeparator
                | GeneralCategory::ParagraphSeparator
                | GeneralCategory::SpaceSeparator
        )
}

/// `repr(str)`
fn repr_chuoi(s: &str, ra: &mut String) {
    let ngoac = if s.contains('\'') && !s.contains('"') { '"' } else { '\'' };
    ra.push(ngoac);
    for c in s.chars() {
        match c {
            c if c == ngoac || c == '\\' => {
                ra.push('\\');
                ra.push(c);
            }
            '\t' => ra.push_str("\\t"),
            '\n' => ra.push_str("\\n"),
            '\r' => ra.push_str("\\r"),
            c if (c as u32) < 0x20 || c as u32 == 0x7f => {
                let _ = write!(ra, "\\x{:02x}", c as u32);
            }
            c if c.is_ascii() || in_duoc(c) => ra.push(c),
            c if (c as u32) < 0x100 => {
                let _ = write!(ra, "\\x{:02x}", c as u32);
            }
            c if (c as u32) < 0x10000 => {
                let _ = write!(ra, "\\u{:04x}", c as u32);
            }
            c => {
                let _ = write!(ra, "\\U{:08x}", c as u32);
            }
        }
    }
    ra.push(ngoac);
}

/// Chuỗi của `json.dumps(..., ensure_ascii=False)`
fn chuoi_json(s: &str, ra: &mut String) {
    ra.push('"');
    for c in s.chars() {
        match c {
            '"' => ra.push_str("\\\""),
            '\\' => ra.push_str("\\\\"),
            '\n' => ra.push_str("\\n"),
            '\r' => ra.push_str("\\r"),
            '\t' => ra.push_str("\\t"),
            '\u{8}' => ra.push_str("\\b"),
            '\u{c}' => ra.push_str("\\f"),
            c if (c as u32) < 0x20 => {
                let _ = write!(ra, "\\u{:04x}", c as u32);
            }
            c => ra.push(c),
        }
    }
    ra.push('"');
}

impl<'de> Deserialize<'de> for J {
    fn deserialize<D: Deserializer<'de>>(d: D) -> Result<J, D::Error> {
        d.deserialize_any(Tham)
    }
}

struct Tham;

impl<'de> Visitor<'de> for Tham {
    type Value = J;

    fn expecting(&self, f: &mut std::fmt::Formatter) -> std::fmt::Result {
        f.write_str("JSON")
    }
    fn visit_unit<E: de::Error>(self) -> Result<J, E> {
        Ok(J::Null)
    }
    fn visit_none<E: de::Error>(self) -> Result<J, E> {
        Ok(J::Null)
    }
    fn visit_bool<E: de::Error>(self, v: bool) -> Result<J, E> {
        Ok(J::Bool(v))
    }
    fn visit_i64<E: de::Error>(self, v: i64) -> Result<J, E> {
        Ok(J::Int(v.into()))
    }
    fn visit_u64<E: de::Error>(self, v: u64) -> Result<J, E> {
        Ok(J::Int(v.into()))
    }
    fn visit_f64<E: de::Error>(self, v: f64) -> Result<J, E> {
        Ok(J::Float(v))
    }
    fn visit_str<E: de::Error>(self, v: &str) -> Result<J, E> {
        Ok(J::Str(v.to_string()))
    }
    fn visit_string<E: de::Error>(self, v: String) -> Result<J, E> {
        Ok(J::Str(v))
    }
    fn visit_seq<A: SeqAccess<'de>>(self, mut a: A) -> Result<J, A::Error> {
        let mut ra = Vec::new();
        while let Some(v) = a.next_element()? {
            ra.push(v);
        }
        Ok(J::Arr(ra))
    }
    fn visit_map<A: MapAccess<'de>>(self, mut a: A) -> Result<J, A::Error> {
        let mut ra: Vec<(String, J)> = Vec::new();
        while let Some((k, v)) = a.next_entry::<String, J>()? {
            match ra.iter_mut().find(|(t, _)| *t == k) {
                Some(cu) => cu.1 = v,
                None => ra.push((k, v)),
            }
        }
        Ok(J::Obj(ra))
    }
}

/// Lối thoát \uD800–\uDFFF (surrogate) trong chuỗi JSON
fn co_surrogate(s: &str) -> bool {
    s.as_bytes()
        .windows(4)
        .any(|w| w[0] == b'\\' && w[1] == b'u' && matches!(w[2], b'd' | b'D') && matches!(w[3], b'8'..=b'9' | b'a'..=b'f' | b'A'..=b'F'))
}

/// `json.loads(s)` → Some(giá trị), None khi Python cũng báo ValueError. Thân mà Python đọc được còn serde_json thì không (NaN /
/// Infinity, surrogate lẻ, số tràn, lồng quá sâu) → KhongChac.
pub(crate) fn json_loads(s: &str) -> Result<Option<J>, KhongChac> {
    match serde_json::from_str::<J>(s) {
        Ok(j) => Ok(Some(j)),
        Err(e) => {
            let m = e.to_string();
            if s.contains("NaN") || s.contains("Infinity") || co_surrogate(s) || m.contains("out of range") || m.contains("recursion") {
                Err(KhongChac("JSON Python đọc được mà bản Rust không"))
            } else {
                Ok(None)
            }
        }
    }
}

/// `json.loads('"' + x + '"')` (x không chứa `"` chưa thoát) → Some(chuỗi), None khi Python báo ValueError (ký tự điều khiển, lối
/// thoát sai); surrogate lẻ → KhongChac.
pub(crate) fn giai_chuoi_json(x: &str) -> Result<Option<String>, KhongChac> {
    let mut ra = String::new();
    let mut it = x.chars().peekable();
    while let Some(c) = it.next() {
        if (c as u32) < 0x20 {
            return Ok(None);
        }
        if c != '\\' {
            ra.push(c);
            continue;
        }
        let Some(t) = it.next() else { return Ok(None) };
        match t {
            '"' => ra.push('"'),
            '\\' => ra.push('\\'),
            '/' => ra.push('/'),
            'b' => ra.push('\u{8}'),
            'f' => ra.push('\u{c}'),
            'n' => ra.push('\n'),
            'r' => ra.push('\r'),
            't' => ra.push('\t'),
            'u' => {
                let Some(u) = bon_hex(&mut it) else { return Ok(None) };
                if (0xd800..=0xdbff).contains(&u) {
                    let mut thu = it.clone();
                    if thu.next() == Some('\\')
                        && thu.next() == Some('u')
                        && let Some(v) = bon_hex(&mut thu).filter(|v| (0xdc00..=0xdfff).contains(v))
                    {
                        it = thu;
                        let ma = 0x10000 + ((u - 0xd800) << 10) + (v - 0xdc00);
                        ra.push(char::from_u32(ma).ok_or(KhongChac("surrogate"))?);
                        continue;
                    }
                    return Err(KhongChac("surrogate lẻ"));
                }
                ra.push(char::from_u32(u).ok_or(KhongChac("surrogate lẻ"))?);
            }
            _ => return Ok(None),
        }
    }
    Ok(Some(ra))
}

fn bon_hex(it: &mut std::iter::Peekable<std::str::Chars<'_>>) -> Option<u32> {
    let mut v = 0;
    for _ in 0..4 {
        v = v * 16 + it.next()?.to_digit(16)?;
    }
    Some(v)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn so_thuc_nhu_repr() {
        for (f, s) in [
            (0.0, "0.0"),
            (-0.0, "-0.0"),
            (1.5, "1.5"),
            (100000.0, "100000.0"),
            (1e16, "1e+16"),
            (1e15, "1000000000000000.0"),
            (0.0001, "0.0001"),
            (0.00001, "1e-05"),
            (123.456, "123.456"),
            (-2.5e-300, "-2.5e-300"),
            (0.1 + 0.2, "0.30000000000000004"),
        ] {
            assert_eq!(so_thuc(f, false), s);
        }
    }

    #[test]
    fn repr_va_dumps() {
        let Ok(Some(j)) = json_loads(r#"{"b": 1, "a": [true, null, 2.0, "x'y"], "b": "c\"\né\u0001"}"#) else {
            panic!("json")
        };
        let mut r = String::new();
        j.repr(&mut r);
        assert_eq!(r, r#"{'b': 'c"\né\x01', 'a': [True, None, 2.0, "x'y"]}"#);
        let mut d = String::new();
        j.dumps(&mut d);
        assert_eq!(d, r#"{"b": "c\"\né\u0001", "a": [true, null, 2.0, "x'y"]}"#);
    }

    #[test]
    fn json_python_doc_duoc() {
        assert!(json_loads("[NaN]").is_err());
        assert!(json_loads(r#""\ud800""#).is_err());
        assert!(matches!(json_loads("{x"), Ok(None)));
        assert!(matches!(json_loads(""), Ok(None)));
    }

    #[test]
    fn giai_chuoi() {
        assert_eq!(giai_chuoi_json(r"a\nbé😀").ok().flatten().as_deref(), Some("a\nbé😀"));
        assert_eq!(giai_chuoi_json(r"a\x").ok().flatten(), None);
        assert_eq!(giai_chuoi_json("a\tb").ok().flatten(), None);
        assert!(giai_chuoi_json(r"\udc00").is_err());
    }

    #[test]
    fn dong_va_trang() {
        assert_eq!(cac_dong("a\r\nb\n\nc\u{2028}d\n"), vec!["a", "b", "", "c", "d"]);
        assert_eq!(cac_dong("\n"), vec![""]);
        assert!(cac_dong("").is_empty());
        assert_eq!(gop_trang(" a \u{1f}b\u{a0} c "), "a b c");
        assert_eq!(dau("ắbc", 1), "ắ");
    }
}
