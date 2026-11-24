//! JSON giữ thứ tự khóa như `dict` của Python: đọc file trạng thái bản Python ghi, ghi lại đúng byte `json.dumps` sẽ ghi
//! (`ensure_ascii`, `indent`, dấu phân cách mặc định). Số giữ nguyên chữ khi là số nguyên; số thực in lại bằng `repr`.

use crate::py::repr_f64;

#[derive(Debug, Clone, PartialEq)]
pub enum Gt {
    Null,
    Bool(bool),
    /// chữ của số (nguyên giữ nguyên; thực chuẩn hóa như `repr(float)`)
    So(String),
    Chuoi(String),
    Mang(Vec<Gt>),
    Doi(Vec<(String, Gt)>),
}

impl Gt {
    pub fn doi() -> Gt {
        Gt::Doi(Vec::new())
    }

    pub fn thuc(x: f64) -> Gt {
        Gt::So(repr_f64(x))
    }

    pub fn nguyen(n: i64) -> Gt {
        Gt::So(n.to_string())
    }

    pub fn chuoi(s: impl Into<String>) -> Gt {
        Gt::Chuoi(s.into())
    }

    /// `d.get(k)`
    pub fn lay(&self, k: &str) -> Option<&Gt> {
        match self {
            Gt::Doi(ds) => ds.iter().find(|(x, _)| x == k).map(|(_, v)| v),
            _ => None,
        }
    }

    /// `d[k] = v` (khóa đã có thì giữ chỗ cũ, như dict)
    pub fn dat(&mut self, k: &str, v: Gt) {
        if let Gt::Doi(ds) = self {
            match ds.iter_mut().find(|(x, _)| x == k) {
                Some((_, cu)) => *cu = v,
                None => ds.push((k.to_string(), v)),
            }
        }
    }

    pub fn la_doi(&self) -> bool {
        matches!(self, Gt::Doi(_))
    }

    #[cfg(test)]
    pub fn khoa(&self) -> Vec<&str> {
        match self {
            Gt::Doi(ds) => ds.iter().map(|(k, _)| k.as_str()).collect(),
            _ => Vec::new(),
        }
    }

    pub fn chu(&self) -> Option<&str> {
        match self {
            Gt::Chuoi(s) => Some(s),
            _ => None,
        }
    }

    pub fn so(&self) -> Option<f64> {
        match self {
            Gt::So(s) => s.parse().ok(),
            Gt::Bool(b) => Some(if *b { 1.0 } else { 0.0 }),
            _ => None,
        }
    }

    pub fn mang(&self) -> &[Gt] {
        match self {
            Gt::Mang(v) => v,
            _ => &[],
        }
    }

    /// `bool(x)` của Python
    pub fn dung(&self) -> bool {
        match self {
            Gt::Null => false,
            Gt::Bool(b) => *b,
            Gt::So(_) => self.so().is_some_and(|x| x != 0.0),
            Gt::Chuoi(s) => !s.is_empty(),
            Gt::Mang(v) => !v.is_empty(),
            Gt::Doi(d) => !d.is_empty(),
        }
    }

    /// `str(x)` khi x là chuỗi; số / None như Python in ra
    pub fn str_py(&self) -> String {
        match self {
            Gt::Null => "None".into(),
            Gt::Bool(b) => if *b { "True" } else { "False" }.into(),
            Gt::So(s) => s.clone(),
            Gt::Chuoi(s) => s.clone(),
            _ => dumps(self, false, None),
        }
    }
}

// ---------- đọc ----------

pub fn loads(s: &str) -> Option<Gt> {
    let b = s.as_bytes();
    let mut i = 0;
    bo_trang(b, &mut i);
    let v = doc(b, &mut i)?;
    bo_trang(b, &mut i);
    (i == b.len()).then_some(v)
}

fn bo_trang(b: &[u8], i: &mut usize) {
    while *i < b.len() && matches!(b[*i], b' ' | b'\t' | b'\n' | b'\r') {
        *i += 1;
    }
}

fn doc(b: &[u8], i: &mut usize) -> Option<Gt> {
    match *b.get(*i)? {
        b'{' => {
            *i += 1;
            let mut ds: Vec<(String, Gt)> = Vec::new();
            bo_trang(b, i);
            if b.get(*i) == Some(&b'}') {
                *i += 1;
                return Some(Gt::Doi(ds));
            }
            loop {
                bo_trang(b, i);
                if b.get(*i) != Some(&b'"') {
                    return None;
                }
                let k = doc_chuoi(b, i)?;
                bo_trang(b, i);
                if b.get(*i) != Some(&b':') {
                    return None;
                }
                *i += 1;
                bo_trang(b, i);
                let v = doc(b, i)?;
                match ds.iter_mut().find(|(x, _)| *x == k) {
                    Some((_, cu)) => *cu = v,
                    None => ds.push((k, v)),
                }
                bo_trang(b, i);
                match b.get(*i)? {
                    b',' => *i += 1,
                    b'}' => {
                        *i += 1;
                        return Some(Gt::Doi(ds));
                    }
                    _ => return None,
                }
            }
        }
        b'[' => {
            *i += 1;
            let mut v = Vec::new();
            bo_trang(b, i);
            if b.get(*i) == Some(&b']') {
                *i += 1;
                return Some(Gt::Mang(v));
            }
            loop {
                bo_trang(b, i);
                v.push(doc(b, i)?);
                bo_trang(b, i);
                match b.get(*i)? {
                    b',' => *i += 1,
                    b']' => {
                        *i += 1;
                        return Some(Gt::Mang(v));
                    }
                    _ => return None,
                }
            }
        }
        b'"' => doc_chuoi(b, i).map(Gt::Chuoi),
        b't' => tu(b, i, "true", Gt::Bool(true)),
        b'f' => tu(b, i, "false", Gt::Bool(false)),
        b'n' => tu(b, i, "null", Gt::Null),
        b'N' => tu(b, i, "NaN", Gt::So("nan".into())),
        b'I' => tu(b, i, "Infinity", Gt::So("inf".into())),
        _ => doc_so(b, i),
    }
}

fn tu(b: &[u8], i: &mut usize, chu: &str, v: Gt) -> Option<Gt> {
    if b.get(*i..*i + chu.len())? == chu.as_bytes() {
        *i += chu.len();
        Some(v)
    } else {
        None
    }
}

fn doc_so(b: &[u8], i: &mut usize) -> Option<Gt> {
    let dau = *i;
    if b.get(*i) == Some(&b'-') {
        *i += 1;
        if b.get(*i) == Some(&b'I') {
            *i += 8;
            return (b.get(dau..*i)? == b"-Infinity").then(|| Gt::So("-inf".into()));
        }
    }
    let so_dau = *i;
    while *i < b.len() && b[*i].is_ascii_digit() {
        *i += 1;
    }
    if *i == so_dau || (b[so_dau] == b'0' && *i - so_dau > 1) {
        return None;
    }
    let mut thuc = false;
    if b.get(*i) == Some(&b'.') {
        thuc = true;
        *i += 1;
        let d = *i;
        while *i < b.len() && b[*i].is_ascii_digit() {
            *i += 1;
        }
        if *i == d {
            return None;
        }
    }
    if matches!(b.get(*i), Some(b'e' | b'E')) {
        thuc = true;
        *i += 1;
        if matches!(b.get(*i), Some(b'+' | b'-')) {
            *i += 1;
        }
        let d = *i;
        while *i < b.len() && b[*i].is_ascii_digit() {
            *i += 1;
        }
        if *i == d {
            return None;
        }
    }
    let chu = std::str::from_utf8(b.get(dau..*i)?).ok()?;
    if thuc {
        chu.parse::<f64>().ok().map(Gt::thuc)
    } else {
        Some(Gt::So(chu.to_string()))
    }
}

fn doc_chuoi(b: &[u8], i: &mut usize) -> Option<String> {
    *i += 1;
    let mut ra: Vec<u8> = Vec::new();
    loop {
        let c = *b.get(*i)?;
        *i += 1;
        match c {
            b'"' => return String::from_utf8(ra).ok(),
            b'\\' => {
                let e = *b.get(*i)?;
                *i += 1;
                match e {
                    b'"' => ra.push(b'"'),
                    b'\\' => ra.push(b'\\'),
                    b'/' => ra.push(b'/'),
                    b'b' => ra.push(8),
                    b'f' => ra.push(12),
                    b'n' => ra.push(b'\n'),
                    b'r' => ra.push(b'\r'),
                    b't' => ra.push(b'\t'),
                    b'u' => {
                        let mut n = hex4(b, i)?;
                        if (0xd800..0xdc00).contains(&n) && b.get(*i..*i + 2) == Some(b"\\u") {
                            let mut j = *i + 2;
                            let thap = hex4(b, &mut j)?;
                            if (0xdc00..0xe000).contains(&thap) {
                                n = 0x10000 + ((n - 0xd800) << 10) + (thap - 0xdc00);
                                *i = j;
                            }
                        }
                        let c = char::from_u32(n).unwrap_or('\u{fffd}');
                        let mut buf = [0u8; 4];
                        ra.extend_from_slice(c.encode_utf8(&mut buf).as_bytes());
                    }
                    _ => return None,
                }
            }
            c if c < 0x20 => return None,
            c => ra.push(c),
        }
    }
}

fn hex4(b: &[u8], i: &mut usize) -> Option<u32> {
    let s = std::str::from_utf8(b.get(*i..*i + 4)?).ok()?;
    *i += 4;
    u32::from_str_radix(s, 16).ok()
}

// ---------- ghi ----------

/// `json.dumps(v, ensure_ascii=…, indent=…)` (dấu phân cách mặc định: `', '` / `': '`, có indent thì `','`).
pub fn dumps(v: &Gt, ensure_ascii: bool, indent: Option<usize>) -> String {
    let mut ra = String::new();
    ghi(v, ensure_ascii, indent, 0, &mut ra);
    ra
}

fn ghi(v: &Gt, ascii: bool, indent: Option<usize>, muc: usize, ra: &mut String) {
    match v {
        Gt::Null => ra.push_str("null"),
        Gt::Bool(b) => ra.push_str(if *b { "true" } else { "false" }),
        Gt::So(s) => ra.push_str(match s.as_str() {
            "nan" => "NaN",
            "inf" => "Infinity",
            "-inf" => "-Infinity",
            s => s,
        }),
        Gt::Chuoi(s) => chuoi(s, ascii, ra),
        Gt::Mang(ds) => {
            if ds.is_empty() {
                ra.push_str("[]");
                return;
            }
            ra.push('[');
            for (n, x) in ds.iter().enumerate() {
                phan_cach(n, indent, muc + 1, ra);
                ghi(x, ascii, indent, muc + 1, ra);
            }
            dong(indent, muc, ra);
            ra.push(']');
        }
        Gt::Doi(ds) => {
            if ds.is_empty() {
                ra.push_str("{}");
                return;
            }
            ra.push('{');
            for (n, (k, x)) in ds.iter().enumerate() {
                phan_cach(n, indent, muc + 1, ra);
                chuoi(k, ascii, ra);
                ra.push_str(": ");
                ghi(x, ascii, indent, muc + 1, ra);
            }
            dong(indent, muc, ra);
            ra.push('}');
        }
    }
}

fn phan_cach(n: usize, indent: Option<usize>, muc: usize, ra: &mut String) {
    match indent {
        Some(k) => {
            if n > 0 {
                ra.push(',');
            }
            ra.push('\n');
            ra.push_str(&" ".repeat(k * muc));
        }
        None => {
            if n > 0 {
                ra.push_str(", ");
            }
        }
    }
}

fn dong(indent: Option<usize>, muc: usize, ra: &mut String) {
    if let Some(k) = indent {
        ra.push('\n');
        ra.push_str(&" ".repeat(k * muc));
    }
}

fn chuoi(s: &str, ascii: bool, ra: &mut String) {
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
            c if (c as u32) < 0x20 => ra.push_str(&format!("\\u{:04x}", c as u32)),
            c if ascii && (c as u32) > 0x7e => {
                let mut buf = [0u16; 2];
                for x in c.encode_utf16(&mut buf) {
                    ra.push_str(&format!("\\u{:04x}", x));
                }
            }
            c => ra.push(c),
        }
    }
    ra.push('"');
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn doc_ghi_giu_thu_tu_nhu_python() {
        let s = r#"{"z": 1, "a": [1.5, "đĩa", null, true], "luc": 1763812345.123456, "e": {}}"#;
        let v = loads(s).unwrap_or(Gt::Null);
        assert_eq!(v.khoa(), vec!["z", "a", "luc", "e"]);
        assert_eq!(dumps(&v, false, None), s);
        assert_eq!(
            dumps(&v, true, Some(1)),
            "{\n \"z\": 1,\n \"a\": [\n  1.5,\n  \"\\u0111\\u0129a\",\n  null,\n  true\n ],\n \"luc\": 1763812345.123456,\n \"e\": {}\n}"
        );
        assert_eq!(dumps(&Gt::chuoi("a\u{1}\u{7f}🙂"), true, None), "\"a\\u0001\\u007f\\ud83d\\ude42\"");
        assert_eq!(loads(r#""🙂""#), Some(Gt::chuoi("🙂")));
        assert_eq!(loads("1e3"), Some(Gt::So("1000.0".into())));
        assert!(loads("{hỏng").is_none());
        assert!(loads("01").is_none());
    }
}
