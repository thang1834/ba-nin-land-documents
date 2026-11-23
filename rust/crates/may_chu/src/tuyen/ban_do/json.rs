//! JSON như module `json` của Python: đọc vào [`J`] (dict giữ thứ tự khóa, khóa lặp thì giá trị sau thay tại chỗ như `dict`), in [`V`]
//! như `json.dumps(…, ensure_ascii=False, separators=(',', ':'))` — số thực in bằng `repr`, chữ ngoài ASCII để nguyên.
//!
//! [`J`] là bản Send + Sync của [`V`] (`V` có `Rc` nên không nhớ đệm chung giữa các luồng được): dữ liệu nhớ đệm giữ dạng `J`, đổi sang
//! `V` ([`J::v`]) trong phần tính đồng bộ.
//!
//! Số nguyên quá i64, `NaN` / `Infinity` (Python đọc được, JSONB thì không) hay chữ có nửa cặp thay thế lẻ: [`Loi::Nhuong`] — Python trả
//! lời, khỏi đoán.

use std::borrow::Cow;
use std::fmt::Write as _;

use loi::gia::{Tu, V};
use loi::py;
use loi::ui_core::gio::DAU_GIO;

use crate::loi_api::{Kq, Loi};

const SAU_TOI_DA: usize = 200;

#[derive(Debug, Clone, PartialEq)]
pub enum J {
    Rong,
    Dung(bool),
    So(i64),
    Thuc(f64),
    Chu(Box<str>),
    Ds(Vec<J>),
    Tu(Vec<(Box<str>, J)>),
}

impl J {
    pub fn v(&self) -> V {
        match self {
            J::Rong => V::Rong,
            J::Dung(b) => V::Dung(*b),
            J::So(n) => V::So(*n),
            J::Thuc(x) => V::Thuc(*x),
            J::Chu(s) => V::Chu(s.to_string()),
            J::Ds(d) => V::Ds(d.iter().map(J::v).collect()),
            J::Tu(t) => V::Tu(tu_v(t)),
        }
    }

    /// Bản `J` của một giá trị đã tính; ngày / giá trị dùng chung (không có trong dữ liệu bản đồ) → nhường.
    pub fn tu_v(v: &V) -> Kq<J> {
        Ok(match v {
            V::Rong => J::Rong,
            V::Dung(b) => J::Dung(*b),
            V::So(n) => J::So(*n),
            V::Thuc(x) => J::Thuc(*x),
            V::Chu(s) => J::Chu(s.as_str().into()),
            V::Ds(d) | V::Bo(d) => J::Ds(d.iter().map(J::tu_v).collect::<Kq<_>>()?),
            V::Tu(t) => J::Tu(t.0.iter().map(|(k, x)| Ok((k.as_ref().into(), J::tu_v(x)?))).collect::<Kq<_>>()?),
            V::Chung(x) => J::tu_v(x)?,
            V::Ngay(_) => return Err(Loi::Nhuong("ngày trong dữ liệu bản đồ")),
        })
    }

    /// `d.get(k)` của dict (khóa có giá trị null vẫn là có).
    pub fn lay(&self, k: &str) -> Option<&J> {
        match self {
            J::Tu(t) => t.iter().find(|(x, _)| x.as_ref() == k).map(|(_, v)| v),
            _ => None,
        }
    }

    pub fn chu(&self) -> Option<&str> {
        match self {
            J::Chu(s) => Some(s),
            _ => None,
        }
    }
}

pub fn tu_v(t: &[(Box<str>, J)]) -> Tu {
    Tu(t.iter().map(|(k, x)| (Cow::Owned(k.to_string()), x.v())).collect())
}

pub fn doc(b: &[u8]) -> Kq<J> {
    let mut d = Doc { b, i: 0 };
    let v = d.gia_tri(0)?;
    d.trang();
    if d.i == b.len() { Ok(v) } else { Err(sai()) }
}

fn sai() -> Loi {
    Loi::Nhuong("JSON dạng lạ")
}

struct Doc<'a> {
    b: &'a [u8],
    i: usize,
}

impl Doc<'_> {
    fn trang(&mut self) {
        while matches!(self.b.get(self.i), Some(b' ' | b'\t' | b'\n' | b'\r')) {
            self.i += 1;
        }
    }

    fn cho(&mut self, c: u8) -> Kq<()> {
        self.trang();
        if self.b.get(self.i) == Some(&c) {
            self.i += 1;
            Ok(())
        } else {
            Err(sai())
        }
    }

    fn chu_co_dinh(&mut self, chu: &[u8], v: J) -> Kq<J> {
        if self.b.get(self.i..self.i + chu.len()) == Some(chu) {
            self.i += chu.len();
            Ok(v)
        } else {
            Err(sai())
        }
    }

    fn gia_tri(&mut self, sau: usize) -> Kq<J> {
        if sau > SAU_TOI_DA {
            return Err(sai());
        }
        self.trang();
        match self.b.get(self.i) {
            Some(b'{') => {
                self.i += 1;
                let mut tu: Vec<(Box<str>, J)> = Vec::new();
                self.trang();
                if self.b.get(self.i) == Some(&b'}') {
                    self.i += 1;
                    return Ok(J::Tu(tu));
                }
                loop {
                    self.trang();
                    let k = self.chuoi()?;
                    if k == DAU_GIO {
                        // dict một khóa "$gio" là dạng datetime của loi::ui_core (Gio::tu_v): Python thấy dict thường
                        return Err(Loi::Nhuong("JSON có khóa $gio"));
                    }
                    self.cho(b':')?;
                    let v = self.gia_tri(sau + 1)?;
                    match tu.iter_mut().find(|(x, _)| x.as_ref() == k) {
                        Some((_, cu)) => *cu = v,
                        None => tu.push((k.into(), v)),
                    }
                    self.trang();
                    match self.b.get(self.i) {
                        Some(b',') => self.i += 1,
                        Some(b'}') => {
                            self.i += 1;
                            return Ok(J::Tu(tu));
                        }
                        _ => return Err(sai()),
                    }
                }
            }
            Some(b'[') => {
                self.i += 1;
                let mut ds = Vec::new();
                self.trang();
                if self.b.get(self.i) == Some(&b']') {
                    self.i += 1;
                    return Ok(J::Ds(ds));
                }
                loop {
                    ds.push(self.gia_tri(sau + 1)?);
                    self.trang();
                    match self.b.get(self.i) {
                        Some(b',') => self.i += 1,
                        Some(b']') => {
                            self.i += 1;
                            return Ok(J::Ds(ds));
                        }
                        _ => return Err(sai()),
                    }
                }
            }
            Some(b'"') => Ok(J::Chu(self.chuoi()?.into())),
            Some(b't') => self.chu_co_dinh(b"true", J::Dung(true)),
            Some(b'f') => self.chu_co_dinh(b"false", J::Dung(false)),
            Some(b'n') => self.chu_co_dinh(b"null", J::Rong),
            Some(b'-' | b'0'..=b'9') => self.so(),
            _ => Err(sai()),
        }
    }

    fn so(&mut self) -> Kq<J> {
        let dau = self.i;
        if self.b.get(self.i) == Some(&b'-') {
            self.i += 1;
        }
        let chu_so = |d: &mut Self| {
            let tu = d.i;
            while d.b.get(d.i).is_some_and(u8::is_ascii_digit) {
                d.i += 1;
            }
            d.i - tu
        };
        let nguyen = chu_so(self);
        if nguyen == 0 || (nguyen > 1 && self.b.get(self.i - nguyen) == Some(&b'0')) {
            return Err(sai());
        }
        let mut thuc = false;
        if self.b.get(self.i) == Some(&b'.') {
            self.i += 1;
            if chu_so(self) == 0 {
                return Err(sai());
            }
            thuc = true;
        }
        if matches!(self.b.get(self.i), Some(b'e' | b'E')) {
            self.i += 1;
            if matches!(self.b.get(self.i), Some(b'+' | b'-')) {
                self.i += 1;
            }
            if chu_so(self) == 0 {
                return Err(sai());
            }
            thuc = true;
        }
        let t = std::str::from_utf8(self.b.get(dau..self.i).ok_or_else(sai)?).map_err(|_| sai())?;
        if thuc {
            // str::parse làm tròn đúng như float() của Python; tràn thành inf như Python
            let x: f64 = t.parse().map_err(|_| sai())?;
            Ok(J::Thuc(x))
        } else {
            t.parse().map(J::So).map_err(|_| Loi::Nhuong("số nguyên quá lớn"))
        }
    }

    fn hex4(&mut self) -> Kq<u32> {
        let t = self.b.get(self.i..self.i + 4).ok_or_else(sai)?;
        let t = std::str::from_utf8(t).map_err(|_| sai())?;
        self.i += 4;
        u32::from_str_radix(t, 16).map_err(|_| sai())
    }

    fn chuoi(&mut self) -> Kq<String> {
        if self.b.get(self.i) != Some(&b'"') {
            return Err(sai());
        }
        self.i += 1;
        let mut ra: Vec<u8> = Vec::new();
        loop {
            let tu = self.i;
            while self.b.get(self.i).is_some_and(|c| *c != b'"' && *c != b'\\' && *c >= 0x20) {
                self.i += 1;
            }
            ra.extend_from_slice(self.b.get(tu..self.i).ok_or_else(sai)?);
            match self.b.get(self.i) {
                Some(b'"') => {
                    self.i += 1;
                    return String::from_utf8(ra).map_err(|_| sai());
                }
                Some(b'\\') => {
                    self.i += 1;
                    let c = *self.b.get(self.i).ok_or_else(sai)?;
                    self.i += 1;
                    let thay = match c {
                        b'"' => '"',
                        b'\\' => '\\',
                        b'/' => '/',
                        b'b' => '\u{8}',
                        b'f' => '\u{c}',
                        b'n' => '\n',
                        b'r' => '\r',
                        b't' => '\t',
                        b'u' => {
                            let a = self.hex4()?;
                            let ma = if (0xD800..0xDC00).contains(&a) {
                                if self.b.get(self.i..self.i + 2) != Some(b"\\u") {
                                    return Err(Loi::Nhuong("nửa cặp thay thế"));
                                }
                                self.i += 2;
                                let b = self.hex4()?;
                                if !(0xDC00..0xE000).contains(&b) {
                                    return Err(Loi::Nhuong("nửa cặp thay thế"));
                                }
                                0x10000 + ((a - 0xD800) << 10) + (b - 0xDC00)
                            } else {
                                a
                            };
                            char::from_u32(ma).ok_or(Loi::Nhuong("nửa cặp thay thế"))?
                        }
                        _ => return Err(sai()),
                    };
                    let mut o = [0u8; 4];
                    ra.extend_from_slice(thay.encode_utf8(&mut o).as_bytes());
                }
                _ => return Err(sai()), // hết dữ liệu hay ký tự điều khiển (json của Python cũng không nhận)
            }
        }
    }
}

// ------------------------------------------------------------------------------------------------------------ in
pub fn in_ra(v: &V) -> Kq<Vec<u8>> {
    let mut s = String::new();
    viet(&mut s, v)?;
    Ok(s.into_bytes())
}

pub fn viet(s: &mut String, v: &V) -> Kq<()> {
    match v {
        V::Rong => s.push_str("null"),
        V::Dung(b) => s.push_str(if *b { "true" } else { "false" }),
        V::So(n) => {
            let _ = write!(s, "{n}");
        }
        V::Thuc(x) => {
            if !x.is_finite() {
                return Err(Loi::Nhuong("số thực không hữu hạn")); // allow_nan=False của bản Python: ValueError
            }
            viet_thuc(s, *x);
        }
        V::Chu(t) => viet_chu(s, t),
        V::Ngay(_) => return Err(Loi::Nhuong("ngày trong JSON")),
        V::Ds(d) | V::Bo(d) => {
            s.push('[');
            for (i, x) in d.iter().enumerate() {
                if i > 0 {
                    s.push(',');
                }
                viet(s, x)?;
            }
            s.push(']');
        }
        V::Tu(t) => viet_tu(s, t)?,
        V::Chung(x) => viet(s, x)?,
    }
    Ok(())
}

/// `repr(x)` của số thực hữu hạn (như `py::repr`, một lần định dạng, không cấp phát chuỗi trung gian mỗi số).
fn viet_thuc(s: &mut String, x: f64) {
    let mut e = [0u8; 40];
    let mut w = std::io::Cursor::new(&mut e[..]);
    if std::io::Write::write_fmt(&mut w, format_args!("{x:e}")).is_err() {
        s.push_str(&py::repr(x));
        return;
    }
    let n = usize::try_from(w.position()).unwrap_or(0);
    let Some(t) = e.get(..n).and_then(|b| std::str::from_utf8(b).ok()) else {
        s.push_str(&py::repr(x));
        return;
    };
    let (mant, mu) = t.split_once('e').unwrap_or((t, "0"));
    let mu: i32 = mu.parse().unwrap_or(0);
    let (am, mant) = mant.strip_prefix('-').map_or((false, mant), |m| (true, m));
    if !(-4..16).contains(&mu) {
        let _ = write!(
            s,
            "{}{mant}e{}{:02}",
            if am { "-" } else { "" },
            if mu < 0 { '-' } else { '+' },
            mu.unsigned_abs()
        );
        return;
    }
    if am {
        s.push('-');
    }
    let so: String = mant.chars().filter(|c| *c != '.').collect();
    if mu < 0 {
        s.push_str("0.");
        for _ in 0..(-mu - 1) {
            s.push('0');
        }
        s.push_str(&so);
        return;
    }
    let nguyen = usize::try_from(mu).unwrap_or(0) + 1;
    if so.len() <= nguyen {
        s.push_str(&so);
        for _ in so.len()..nguyen {
            s.push('0');
        }
        s.push_str(".0");
    } else {
        s.push_str(so.get(..nguyen).unwrap_or_default());
        s.push('.');
        s.push_str(so.get(nguyen..).unwrap_or_default());
    }
}

pub fn viet_tu(s: &mut String, t: &Tu) -> Kq<()> {
    s.push('{');
    for (i, (k, x)) in t.0.iter().enumerate() {
        if i > 0 {
            s.push(',');
        }
        viet_chu(s, k);
        s.push(':');
        viet(s, x)?;
    }
    s.push('}');
    Ok(())
}

pub fn viet_chu(s: &mut String, t: &str) {
    s.push('"');
    if !t.bytes().any(|b| b < 0x20 || b == b'"' || b == b'\\') {
        s.push_str(t);
        s.push('"');
        return;
    }
    for c in t.chars() {
        match c {
            '"' => s.push_str("\\\""),
            '\\' => s.push_str("\\\\"),
            '\n' => s.push_str("\\n"),
            '\r' => s.push_str("\\r"),
            '\t' => s.push_str("\\t"),
            '\u{8}' => s.push_str("\\b"),
            '\u{c}' => s.push_str("\\f"),
            c if (c as u32) < 0x20 => {
                let _ = write!(s, "\\u{:04x}", c as u32);
            }
            c => s.push(c),
        }
    }
    s.push('"');
}

#[cfg(test)]
mod test {
    use super::*;

    fn vong(t: &str) -> String {
        String::from_utf8(in_ra(&doc(t.as_bytes()).unwrap().v()).unwrap()).unwrap()
    }

    #[test]
    fn so_thuc_nhu_repr() {
        let mut x: u64 = 0x9e37_79b9_7f4a_7c15;
        let mut cac = vec![
            0.0,
            -0.0,
            1.0,
            0.1,
            1e15,
            1e16,
            9999999999999998.0,
            1e-4,
            1e-5,
            0.00012,
            123456.789,
            1.5e300,
            5e-324,
            -2.5,
            21.27,
        ];
        for _ in 0..200_000 {
            x ^= x << 13;
            x ^= x >> 7;
            x ^= x << 17;
            let f = f64::from_bits(x);
            if f.is_finite() {
                cac.push(f);
            }
            cac.push((x % 100_000_000) as f64 / 1e4);
        }
        for f in cac {
            let mut s = String::new();
            viet_thuc(&mut s, f);
            assert_eq!(s, py::repr(f), "{f:e}");
        }
    }

    #[test]
    fn nhu_python() {
        assert_eq!(
            vong(r#" {"a": 1, "b": [1.0, -0.0, 1e16, 1e-5, 0.0001, 123.456], "a": null} "#),
            r#"{"a":null,"b":[1.0,-0.0,1e+16,1e-05,0.0001,123.456]}"#
        );
        assert_eq!(vong(r#""\u0001\u00e1\ud83d\ude00\/\"\b\f\t""#), "\"\\u0001á😀/\\\"\\b\\f\\t\"");
        assert_eq!(vong("[true,false,{}]"), "[true,false,{}]");
        assert_eq!(vong("106.10000000000001"), "106.10000000000001");
        for x in [
            "12345678901234567890",
            "NaN",
            "\"\\ud800\"",
            "01",
            "1.",
            "[1,]",
            "{\"a\":1,}",
            "\"\u{1}\"",
            "1 2",
            r#"{"$gio":"2026-11-10T09:00:00"}"#,
            r#"[{"a":{"b":1,"$gio":"x"}}]"#,
        ] {
            assert!(doc(x.as_bytes()).is_err(), "{x}");
        }
        assert_eq!(vong(r#"{"a":"$gio","$gi":1}"#), r#"{"a":"$gio","$gi":1}"#);
        assert!(in_ra(&doc(b"1E400").unwrap().v()).is_err());
    }
}
