//! JSON đọc và ghi đúng như module json của Python: thứ tự khóa, int khác float, NaN / Infinity, số nguyên lớn, dấu thoát, thụt dòng.

use std::collections::{HashMap, HashSet};

use loi::py;

/// Giá trị JSON. Số nguyên ngoài i64 giữ nguyên chữ số.
#[derive(Debug, Clone, PartialEq, Default)]
pub enum J {
    #[default]
    Rong,
    Dung(bool),
    Nguyen(i64),
    Lon(String),
    Thuc(f64),
    Chu(String),
    Ds(Vec<J>),
    Tu(Tu),
}

/// dict khóa chuỗi, giữ thứ tự chèn.
#[derive(Debug, Clone, PartialEq, Default)]
pub struct Tu(pub Vec<(String, J)>);

impl From<bool> for J {
    fn from(x: bool) -> J {
        J::Dung(x)
    }
}
impl From<i64> for J {
    fn from(x: i64) -> J {
        J::Nguyen(x)
    }
}
impl From<usize> for J {
    fn from(x: usize) -> J {
        i64::try_from(x).map_or_else(|_| J::Lon(x.to_string()), J::Nguyen)
    }
}
impl From<&str> for J {
    fn from(x: &str) -> J {
        J::Chu(x.to_string())
    }
}
impl From<String> for J {
    fn from(x: String) -> J {
        J::Chu(x)
    }
}
impl From<Tu> for J {
    fn from(x: Tu) -> J {
        J::Tu(x)
    }
}
impl<T: Into<J>> From<Vec<T>> for J {
    fn from(x: Vec<T>) -> J {
        J::Ds(x.into_iter().map(Into::into).collect())
    }
}
impl<T: Into<J>> From<Option<T>> for J {
    fn from(x: Option<T>) -> J {
        x.map_or(J::Rong, Into::into)
    }
}

impl Tu {
    pub fn lay(&self, k: &str) -> Option<&J> {
        self.0.iter().find(|(x, _)| x == k).map(|(_, v)| v)
    }

    /// `d[k] = v`: khóa đã có giữ chỗ.
    pub fn dat(&mut self, k: &str, v: impl Into<J>) {
        let v = v.into();
        match self.0.iter_mut().find(|(x, _)| x == k) {
            Some((_, cu)) => *cu = v,
            None => self.0.push((k.to_string(), v)),
        }
    }

    /// `d.pop(k, None)`
    pub fn bo(&mut self, k: &str) {
        self.0.retain(|(x, _)| x != k);
    }
}

impl J {
    /// `d.get(k)`; không phải dict → None.
    pub fn lay(&self, k: &str) -> Option<&J> {
        match self {
            J::Tu(t) => t.lay(k),
            _ => None,
        }
    }

    pub fn tu(&self) -> Option<&Tu> {
        match self {
            J::Tu(t) => Some(t),
            _ => None,
        }
    }

    pub fn ds(&self) -> Option<&[J]> {
        match self {
            J::Ds(d) => Some(d),
            _ => None,
        }
    }

    pub fn chu(&self) -> Option<&str> {
        match self {
            J::Chu(s) => Some(s),
            _ => None,
        }
    }

    /// `bool(v)`
    pub fn co(&self) -> bool {
        match self {
            J::Rong => false,
            J::Dung(b) => *b,
            J::Nguyen(n) => *n != 0,
            J::Lon(_) => true,
            J::Thuc(x) => *x != 0.0,
            J::Chu(s) => !s.is_empty(),
            J::Ds(d) => !d.is_empty(),
            J::Tu(t) => !t.0.is_empty(),
        }
    }

    /// `str(v)`
    pub fn str(&self) -> String {
        match self {
            J::Chu(s) => s.clone(),
            v => v.repr(),
        }
    }

    /// `str(v or '')`; None / thiếu → ''.
    pub fn str_hoac(v: Option<&J>) -> String {
        v.filter(|v| v.co()).map_or_else(String::new, J::str)
    }

    /// `repr(v)`
    pub fn repr(&self) -> String {
        match self {
            J::Rong => "None".to_string(),
            J::Dung(b) => if *b { "True" } else { "False" }.to_string(),
            J::Nguyen(n) => n.to_string(),
            J::Lon(s) => s.clone(),
            J::Thuc(x) => py::repr(*x),
            J::Chu(s) => repr_chu(s),
            J::Ds(d) => format!("[{}]", d.iter().map(J::repr).collect::<Vec<_>>().join(", ")),
            J::Tu(t) => {
                let cac: Vec<String> = t.0.iter().map(|(k, v)| format!("{}: {}", repr_chu(k), v.repr())).collect();
                format!("{{{}}}", cac.join(", "))
            }
        }
    }
}

/// `repr(s)` của chuỗi
pub fn repr_chu(s: &str) -> String {
    let r = py::repr_ds(&[s]);
    r.get(1..r.len() - 1).unwrap_or_default().to_string()
}

// ---------------------------------------------------------------- đọc
/// Vì sao không đọc được (không mang nội dung).
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct Hong(pub &'static str);

const SAU_TOI_DA: usize = 900; // giới hạn đệ quy của Python ~1000

struct Doc<'a> {
    b: &'a [u8],
    s: &'a str,
    i: usize,
}

/// `json.loads(s)` với s là chữ file (đã giải UTF-8, còn nguyên BOM).
pub fn doc(s: &str) -> Result<J, Hong> {
    if s.starts_with('\u{feff}') {
        return Err(Hong("có BOM"));
    }
    let mut d = Doc { b: s.as_bytes(), s, i: 0 };
    d.trang();
    let v = d.gia_tri(0)?;
    d.trang();
    if d.i == d.b.len() { Ok(v) } else { Err(Hong("thừa dữ liệu")) }
}

/// `json.loads(b.decode('utf-8'))`
pub fn doc_byte(b: &[u8]) -> Result<J, Hong> {
    doc(std::str::from_utf8(b).map_err(|_| Hong("không phải UTF-8"))?)
}

impl Doc<'_> {
    fn trang(&mut self) {
        while matches!(self.b.get(self.i), Some(b' ' | b'\t' | b'\n' | b'\r')) {
            self.i += 1;
        }
    }

    fn la(&mut self, chu: &str) -> bool {
        let co = self.s.get(self.i..).is_some_and(|c| c.starts_with(chu));
        if co {
            self.i += chu.len();
        }
        co
    }

    fn gia_tri(&mut self, sau: usize) -> Result<J, Hong> {
        if sau > SAU_TOI_DA {
            return Err(Hong("lồng quá sâu"));
        }
        match self.b.get(self.i) {
            Some(b'"') => Ok(J::Chu(self.chuoi()?)),
            Some(b'{') => self.tu(sau),
            Some(b'[') => self.ds(sau),
            Some(b'-' | b'0'..=b'9') => {
                if self.la("-Infinity") {
                    return Ok(J::Thuc(f64::NEG_INFINITY));
                }
                self.so()
            }
            _ if self.la("null") => Ok(J::Rong),
            _ if self.la("true") => Ok(J::Dung(true)),
            _ if self.la("false") => Ok(J::Dung(false)),
            _ if self.la("NaN") => Ok(J::Thuc(f64::NAN)),
            _ if self.la("Infinity") => Ok(J::Thuc(f64::INFINITY)),
            _ => Err(Hong("thiếu giá trị")),
        }
    }

    fn cac_so(&mut self) -> usize {
        let dau = self.i;
        while self.b.get(self.i).is_some_and(u8::is_ascii_digit) {
            self.i += 1;
        }
        self.i - dau
    }

    fn so(&mut self) -> Result<J, Hong> {
        let dau = self.i;
        if self.b.get(self.i) == Some(&b'-') {
            self.i += 1;
        }
        if self.b.get(self.i) == Some(&b'0') {
            self.i += 1;
        } else if self.cac_so() == 0 {
            return Err(Hong("số hỏng"));
        }
        let mut thuc = false;
        let cu = self.i;
        if self.b.get(self.i) == Some(&b'.') {
            self.i += 1;
            thuc = self.cac_so() > 0;
            if !thuc {
                self.i = cu;
            }
        }
        let cu = self.i;
        if matches!(self.b.get(self.i), Some(b'e' | b'E')) {
            self.i += 1;
            if matches!(self.b.get(self.i), Some(b'+' | b'-')) {
                self.i += 1;
            }
            if self.cac_so() > 0 {
                thuc = true;
            } else {
                self.i = cu;
            }
        }
        let chu = self.s.get(dau..self.i).unwrap_or_default();
        if thuc {
            return chu.parse().map(J::Thuc).map_err(|_| Hong("số hỏng"));
        }
        match chu.parse() {
            Ok(n) => Ok(J::Nguyen(n)),
            // giới hạn chữ số của int(), không tính dấu
            Err(_) if chu.trim_start_matches('-').len() > 4300 => Err(Hong("số quá dài")),
            Err(_) => Ok(J::Lon(chu.to_string())),
        }
    }

    fn hex4(&mut self) -> Result<u32, Hong> {
        let h = self.b.get(self.i..self.i + 4).filter(|h| h.iter().all(u8::is_ascii_hexdigit));
        let h = h.and_then(|h| std::str::from_utf8(h).ok()).ok_or(Hong("\\u hỏng"))?;
        self.i += 4;
        u32::from_str_radix(h, 16).map_err(|_| Hong("\\u hỏng"))
    }

    fn chuoi(&mut self) -> Result<String, Hong> {
        self.i += 1;
        let mut ra = String::new();
        loop {
            let dau = self.i;
            while self.b.get(self.i).is_some_and(|&c| c != b'"' && c != b'\\' && c >= b' ') {
                self.i += 1;
            }
            ra += self.s.get(dau..self.i).unwrap_or_default();
            match self.b.get(self.i) {
                Some(b'"') => {
                    self.i += 1;
                    return Ok(ra);
                }
                Some(b'\\') => {
                    let x = self.b.get(self.i + 1).copied();
                    self.i += 2;
                    ra.push(match x {
                        Some(c @ (b'"' | b'\\' | b'/')) => char::from(c),
                        Some(b'b') => '\u{8}',
                        Some(b'f') => '\u{c}',
                        Some(b'n') => '\n',
                        Some(b'r') => '\r',
                        Some(b't') => '\t',
                        Some(b'u') => {
                            let mut m = self.hex4()?;
                            if (0xd800..0xdc00).contains(&m) && self.la("\\u") {
                                let thap = self.hex4()?;
                                if !(0xdc00..0xe000).contains(&thap) {
                                    return Err(Hong("surrogate lẻ"));
                                }
                                m = 0x10000 + ((m - 0xd800) << 10) + (thap - 0xdc00);
                            }
                            char::from_u32(m).ok_or(Hong("surrogate lẻ"))?
                        }
                        _ => return Err(Hong("dấu thoát hỏng")),
                    });
                }
                _ => return Err(Hong("chuỗi hỏng")),
            }
        }
    }

    fn ds(&mut self, sau: usize) -> Result<J, Hong> {
        self.i += 1;
        let mut ra = Vec::new();
        self.trang();
        if self.la("]") {
            return Ok(J::Ds(ra));
        }
        loop {
            ra.push(self.gia_tri(sau + 1)?);
            self.trang();
            if self.la("]") {
                return Ok(J::Ds(ra));
            }
            if !self.la(",") {
                return Err(Hong("thiếu dấu phẩy"));
            }
            self.trang();
        }
    }

    fn tu(&mut self, sau: usize) -> Result<J, Hong> {
        self.i += 1;
        let mut ra: Vec<(String, J)> = Vec::new();
        self.trang();
        if self.la("}") {
            return Ok(J::Tu(Tu(ra)));
        }
        loop {
            if self.b.get(self.i) != Some(&b'"') {
                return Err(Hong("thiếu tên khóa"));
            }
            let k = self.chuoi()?;
            self.trang();
            if !self.la(":") {
                return Err(Hong("thiếu dấu hai chấm"));
            }
            self.trang();
            ra.push((k, self.gia_tri(sau + 1)?));
            self.trang();
            if self.la("}") {
                return Ok(J::Tu(Tu(bo_trung(ra))));
            }
            if !self.la(",") {
                return Err(Hong("thiếu dấu phẩy"));
            }
            self.trang();
        }
    }
}

/// Khóa lặp: giữ chỗ đầu, lấy giá trị cuối.
fn bo_trung(ds: Vec<(String, J)>) -> Vec<(String, J)> {
    let mut da = HashSet::new();
    if ds.iter().all(|(k, _)| da.insert(k.as_str())) {
        return ds;
    }
    let mut cho: HashMap<String, usize> = HashMap::new();
    let mut ra: Vec<(String, J)> = Vec::new();
    for (k, v) in ds {
        if let Some(x) = cho.get(&k).and_then(|&i| ra.get_mut(i)) {
            x.1 = v;
        } else {
            cho.insert(k.clone(), ra.len());
            ra.push((k, v));
        }
    }
    ra
}

// ---------------------------------------------------------------- ghi
/// `json.dumps(v, ensure_ascii=ascii, indent=thut)`
pub fn ghi(v: &J, thut: Option<usize>, ascii: bool) -> String {
    let mut ra = String::new();
    ghi_vao(v, thut, ascii, 0, &mut ra);
    ra
}

fn ghi_vao(v: &J, thut: Option<usize>, ascii: bool, cap: usize, ra: &mut String) {
    let xuong = |ra: &mut String, cap: usize| {
        if let Some(n) = thut {
            ra.push('\n');
            ra.extend(std::iter::repeat_n(' ', n * cap));
        }
    };
    let cach = if thut.is_some() { "," } else { ", " };
    match v {
        J::Rong => ra.push_str("null"),
        J::Dung(b) => ra.push_str(if *b { "true" } else { "false" }),
        J::Nguyen(n) => *ra += &n.to_string(),
        J::Lon(s) => *ra += s,
        J::Thuc(x) if x.is_nan() => ra.push_str("NaN"),
        J::Thuc(x) if x.is_infinite() => ra.push_str(if *x > 0.0 { "Infinity" } else { "-Infinity" }),
        J::Thuc(x) => *ra += &py::repr(*x),
        J::Chu(s) => ghi_chuoi(s, ascii, ra),
        J::Ds(d) if d.is_empty() => ra.push_str("[]"),
        J::Tu(t) if t.0.is_empty() => ra.push_str("{}"),
        J::Ds(d) => {
            ra.push('[');
            for (i, x) in d.iter().enumerate() {
                if i > 0 {
                    ra.push_str(cach);
                }
                xuong(ra, cap + 1);
                ghi_vao(x, thut, ascii, cap + 1, ra);
            }
            xuong(ra, cap);
            ra.push(']');
        }
        J::Tu(t) => {
            ra.push('{');
            for (i, (k, x)) in t.0.iter().enumerate() {
                if i > 0 {
                    ra.push_str(cach);
                }
                xuong(ra, cap + 1);
                ghi_chuoi(k, ascii, ra);
                ra.push_str(": ");
                ghi_vao(x, thut, ascii, cap + 1, ra);
            }
            xuong(ra, cap);
            ra.push('}');
        }
    }
}

fn ghi_chuoi(s: &str, ascii: bool, ra: &mut String) {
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
            c if c < ' ' => *ra += &format!("\\u{:04x}", u32::from(c)),
            c if ascii && !(' '..='~').contains(&c) => {
                for m in c.encode_utf16(&mut [0; 2]) {
                    *ra += &format!("\\u{m:04x}");
                }
            }
            c => ra.push(c),
        }
    }
    ra.push('"');
}

#[cfg(test)]
mod test {
    use super::*;

    #[test]
    fn doc_ghi_nhu_python() {
        let ca = [
            (
                "[1.0, 1e16, 1E-7, -0, -0.0, 123456789012345678901234567890, 1e400, NaN, -Infinity]",
                "[1.0, 1e+16, 1e-07, 0, -0.0, 123456789012345678901234567890, Infinity, NaN, -Infinity]",
            ),
            (r#"{"a": 1, "b": [], "a": {"c": {}}}"#, r#"{"a": {"c": {}}, "b": []}"#),
            (r#""\u0111\ud83d\ude00\u007f\/\u0001""#, "\"đ😀\u{7f}/\\u0001\""),
        ];
        for (vao, ra) in ca {
            assert_eq!(ghi(&doc(vao).unwrap(), None, false), ra);
        }
        assert_eq!(ghi(&doc(r#""đ😀\u007f""#).unwrap(), None, true), r#""\u0111\ud83d\ude00\u007f""#);
        assert_eq!(
            ghi(&doc(r#"{"a":[1,{"b":null}],"c":[]}"#).unwrap(), Some(1), false),
            "{\n \"a\": [\n  1,\n  {\n   \"b\": null\n  }\n ],\n \"c\": []\n}"
        );
    }

    #[test]
    fn hong() {
        for s in [
            "",
            "01",
            "1.",
            "[1,]",
            "{\"a\":1,}",
            "'a'",
            "\u{feff}{}",
            "{}x",
            "\"\\ud800\"",
            "\"\n\"",
            "nul",
            "-",
            "[1 2]",
            "{1:2}",
            "\"\\x\"",
        ] {
            assert!(doc(s).is_err(), "{s}");
        }
        assert!(doc(&"[".repeat(5000)).is_err());
        let am = |n: usize| format!("-{}", "9".repeat(n));
        assert!(matches!(doc(&am(4300)), Ok(J::Lon(_))) && doc(&am(4301)).is_err());
        assert!(doc_byte(b"\xff\xfe").is_err());
    }
}
