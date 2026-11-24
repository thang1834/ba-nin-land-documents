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

    /// `str(x)`; KhongChac khi `repr` gặp ký tự bảng Unicode của Python chưa có
    pub(crate) fn str_py(&self) -> Result<String, KhongChac> {
        match self {
            J::Str(s) => Ok(s.clone()),
            _ if self.co_ky_tu_moi() => Err(KhongChac("ký tự Unicode mới hơn bảng của Python")),
            _ => {
                let mut ra = String::new();
                self.repr(&mut ra);
                Ok(ra)
            }
        }
    }

    fn co_ky_tu_moi(&self) -> bool {
        match self {
            J::Str(s) => s.chars().any(moi_hon_python),
            J::Arr(a) => a.iter().any(J::co_ky_tu_moi),
            J::Obj(o) => o.iter().any(|(k, v)| k.chars().any(moi_hon_python) || v.co_ky_tu_moi()),
            _ => false,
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

/// Ký tự crate `unicode-properties` (Unicode 18) đã gán còn `unicodedata` của Python 3.13 (Unicode 15.1) coi là chưa gán (Cn: `repr`
/// thoát) — dựng từ Python; tests/test_llm_rust_kiem_cheo.py::test_repr_moi_ky_tu báo khi một trong hai bảng đổi. Gặp trong giá trị
/// cần `repr` thì bản Rust nhường.
#[rustfmt::skip]
const MOI_HON_PYTHON: &[(char, char)] = &[
    ('\u{558}', '\u{558}'), ('\u{58b}', '\u{58c}'), ('\u{5c8}', '\u{5c9}'), ('\u{88f}', '\u{88f}'), ('\u{897}', '\u{897}'),
    ('\u{b53}', '\u{b54}'), ('\u{c5c}', '\u{c5c}'), ('\u{cdc}', '\u{cdc}'), ('\u{1acf}', '\u{1af0}'), ('\u{1b4e}', '\u{1b4f}'),
    ('\u{1b7f}', '\u{1b7f}'), ('\u{1c89}', '\u{1c8a}'), ('\u{208f}', '\u{208f}'), ('\u{209d}', '\u{209f}'), ('\u{20c1}', '\u{20c4}'),
    ('\u{2427}', '\u{2429}'), ('\u{2b96}', '\u{2b96}'), ('\u{2e60}', '\u{2e63}'), ('\u{31e4}', '\u{31e5}'), ('\u{a7cb}', '\u{a7cf}'),
    ('\u{a7d2}', '\u{a7d2}'), ('\u{a7d4}', '\u{a7d4}'), ('\u{a7da}', '\u{a7dd}'), ('\u{a7e2}', '\u{a7e2}'), ('\u{a7f1}', '\u{a7f1}'),
    ('\u{ab6c}', '\u{ab6d}'), ('\u{fbc3}', '\u{fbd2}'), ('\u{fd90}', '\u{fd91}'), ('\u{fdc8}', '\u{fdce}'), ('\u{105c0}', '\u{105f3}'),
    ('\u{107bb}', '\u{107bf}'), ('\u{10940}', '\u{10959}'), ('\u{10d40}', '\u{10d65}'), ('\u{10d69}', '\u{10d85}'),
    ('\u{10d8e}', '\u{10d8f}'), ('\u{10ec2}', '\u{10ec7}'), ('\u{10ec9}', '\u{10eee}'), ('\u{10ef0}', '\u{10efc}'),
    ('\u{11380}', '\u{11389}'), ('\u{1138b}', '\u{1138b}'), ('\u{1138e}', '\u{1138e}'), ('\u{11390}', '\u{113b5}'),
    ('\u{113b7}', '\u{113c0}'), ('\u{113c2}', '\u{113c2}'), ('\u{113c5}', '\u{113c5}'), ('\u{113c7}', '\u{113ca}'),
    ('\u{113cc}', '\u{113d5}'), ('\u{113d7}', '\u{113d8}'), ('\u{113e1}', '\u{113e2}'), ('\u{116d0}', '\u{116e3}'),
    ('\u{11b0a}', '\u{11b0a}'), ('\u{11b60}', '\u{11b67}'), ('\u{11bc0}', '\u{11be1}'), ('\u{11bf0}', '\u{11bf9}'),
    ('\u{11db0}', '\u{11ddb}'), ('\u{11de0}', '\u{11de9}'), ('\u{11df0}', '\u{11df1}'), ('\u{11f5a}', '\u{11f5a}'),
    ('\u{1246f}', '\u{1246f}'), ('\u{12475}', '\u{1247f}'), ('\u{12550}', '\u{12686}'), ('\u{13460}', '\u{143fa}'),
    ('\u{16100}', '\u{16139}'), ('\u{16d40}', '\u{16d79}'), ('\u{16ea0}', '\u{16eb8}'), ('\u{16ebb}', '\u{16ed3}'),
    ('\u{16ff2}', '\u{16ff6}'), ('\u{187f8}', '\u{187ff}'), ('\u{18cd6}', '\u{18cda}'), ('\u{18cff}', '\u{18cff}'),
    ('\u{18d09}', '\u{18d20}'), ('\u{18d80}', '\u{18df2}'), ('\u{18e00}', '\u{19191}'), ('\u{191a0}', '\u{191d2}'),
    ('\u{1b123}', '\u{1b128}'), ('\u{1b168}', '\u{1b168}'), ('\u{1cc00}', '\u{1ccfc}'), ('\u{1cd00}', '\u{1ceb3}'),
    ('\u{1ceba}', '\u{1ced0}'), ('\u{1ced2}', '\u{1ced4}'), ('\u{1cedd}', '\u{1cefd}'), ('\u{1d127}', '\u{1d128}'),
    ('\u{1d1eb}', '\u{1d1ff}'), ('\u{1d250}', '\u{1d281}'), ('\u{1d6a6}', '\u{1d6a6}'), ('\u{1db00}', '\u{1db1c}'),
    ('\u{1df1f}', '\u{1df24}'), ('\u{1df2b}', '\u{1df81}'), ('\u{1df90}', '\u{1df96}'), ('\u{1dfcd}', '\u{1dfff}'),
    ('\u{1e5d0}', '\u{1e5fa}'), ('\u{1e5ff}', '\u{1e5ff}'), ('\u{1e6c0}', '\u{1e6de}'), ('\u{1e6e0}', '\u{1e6f5}'),
    ('\u{1e6fe}', '\u{1e6ff}'), ('\u{1f1ae}', '\u{1f1ae}'), ('\u{1f6d8}', '\u{1f6d9}'), ('\u{1f777}', '\u{1f77a}'),
    ('\u{1f7da}', '\u{1f7db}'), ('\u{1f7f1}', '\u{1f7ff}'), ('\u{1f8b2}', '\u{1f8bb}'), ('\u{1f8c0}', '\u{1f8c1}'),
    ('\u{1f8d0}', '\u{1f8d8}'), ('\u{1fa54}', '\u{1fa57}'), ('\u{1fa89}', '\u{1fa8f}'), ('\u{1fabe}', '\u{1fabe}'),
    ('\u{1fac6}', '\u{1fac6}'), ('\u{1fac8}', '\u{1fac8}'), ('\u{1facc}', '\u{1facd}'), ('\u{1fadc}', '\u{1fadd}'),
    ('\u{1fadf}', '\u{1fadf}'), ('\u{1fae9}', '\u{1faeb}'), ('\u{1faef}', '\u{1faef}'), ('\u{1faf9}', '\u{1fafa}'),
    ('\u{1fbcb}', '\u{1fbef}'), ('\u{1fbfa}', '\u{1fbfa}'), ('\u{2b73a}', '\u{2b73f}'), ('\u{2b81e}', '\u{2b81e}'),
    ('\u{2cea2}', '\u{2cead}'), ('\u{323b0}', '\u{33479}'), ('\u{3d000}', '\u{3fc3f}'),
];

fn moi_hon_python(c: char) -> bool {
    !c.is_ascii() && MOI_HON_PYTHON.iter().any(|(a, b)| (*a..=*b).contains(&c))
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

/// JSON (đã đọc được) có số nguyên mà serde_json (không `arbitrary_precision`) đọc thành f64 — ngoài [i64::MIN, u64::MAX] hay `-0` —
/// còn Python giữ int: `repr` / `json.dumps` hai bên khác nhau.
fn co_so_nguyen_la(s: &str) -> bool {
    let b = s.as_bytes();
    let (mut i, mut chuoi) = (0, false);
    while i < b.len() {
        let c = b[i];
        if chuoi {
            match c {
                b'\\' => i += 1,
                b'"' => chuoi = false,
                _ => {}
            }
            i += 1;
            continue;
        }
        if c == b'"' {
            chuoi = true;
            i += 1;
            continue;
        }
        if c == b'-' || c.is_ascii_digit() {
            let dau = i;
            while i < b.len() && (b[i].is_ascii_digit() || matches!(b[i], b'.' | b'e' | b'E' | b'+' | b'-')) {
                i += 1;
            }
            let t = &s[dau..i];
            if !t.contains(['.', 'e', 'E']) && (t == "-0" || (t.parse::<i64>().is_err() && t.parse::<u64>().is_err())) {
                return true;
            }
            continue;
        }
        i += 1;
    }
    false
}

/// `json.loads(s)` → Some(giá trị), None khi Python cũng báo ValueError. Thân mà Python đọc được còn serde_json thì không (NaN /
/// Infinity, surrogate lẻ, số tràn, lồng quá sâu) → KhongChac.
pub(crate) fn json_loads(s: &str) -> Result<Option<J>, KhongChac> {
    match serde_json::from_str::<J>(s) {
        Ok(_) if co_so_nguyen_la(s) => Err(KhongChac(
            "số nguyên JSON ngoài i64 / u64 hay -0: Python giữ int, serde_json đọc thành f64",
        )),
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
        // số nguyên Python giữ int còn serde_json đọc thành f64
        for la in [
            "-0",
            "[1, -0]",
            "18446744073709551616",
            "-9223372036854775809",
            r#"{"a": 123456789012345678901234567890}"#,
        ] {
            assert!(json_loads(la).is_err(), "{la}");
        }
        for duoc in [
            "-0.0",
            "0",
            "18446744073709551615",
            "-9223372036854775808",
            r#"["-0", "\"\\", "1e400 -0"]"#,
            "1e5",
        ] {
            assert!(matches!(json_loads(duoc), Ok(Some(_))), "{duoc}");
        }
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
