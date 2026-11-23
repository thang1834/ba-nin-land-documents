//! Cây JSON đọc từ cột JSONB, giữ thứ tự khóa và nguyên chữ của số: quy tắc của bản Python phân biệt số nguyên / số thực và đi theo thứ tự khóa.

use loi::py;
use serde::{Serialize, Serializer, ser::SerializeMap};
use serde_json::value::RawValue;

use crate::loi_api::{Kq, Loi};

const SAU_NHAT: usize = 200;
const HONG: Loi = Loi::Nhuong("JSON dạng lạ");

#[derive(Debug, Clone, PartialEq)]
pub enum J {
    Trong,
    Dung(bool),
    /// Chữ của số như trong JSONB.
    So(String),
    Chu(String),
    Ds(Vec<J>),
    Dict(Vec<(String, J)>),
}

impl J {
    pub fn doc(s: &str) -> Kq<J> {
        let mut d = Doc { s, i: 0 };
        let v = d.gia(0)?;
        d.trang();
        if d.i == s.len() { Ok(v) } else { Err(HONG) }
    }

    /// Cột JSONB (NULL thành [`J::Trong`]).
    pub fn cot(v: Option<Box<RawValue>>) -> Kq<J> {
        v.map_or(Ok(J::Trong), |v| J::doc(v.get()))
    }

    /// `v.get(khoa)` của dict; không có khóa, hay không phải dict → [`J::Trong`].
    pub fn lay(&self, khoa: &str) -> &J {
        match self {
            J::Dict(ds) => ds.iter().find(|(k, _)| k == khoa).map_or(&J::Trong, |(_, v)| v),
            _ => &J::Trong,
        }
    }

    pub fn co(&self, khoa: &str) -> bool {
        self.dict().iter().any(|(k, _)| k == khoa)
    }

    /// Các cặp của dict; loại khác → rỗng.
    pub fn dict(&self) -> &[(String, J)] {
        match self {
            J::Dict(ds) => ds,
            _ => &[],
        }
    }

    /// `v or {}` khi v là dict hay không có; loại khác thì bản Python lỗi → nhường.
    pub fn dict_hay_trong(&self) -> Kq<&[(String, J)]> {
        match self {
            J::Dict(_) | J::Trong => Ok(self.dict()),
            _ => Err(Loi::Nhuong("JSON không phải dict")),
        }
    }

    pub fn la_dict(&self) -> bool {
        matches!(self, J::Dict(_))
    }

    /// `bool(v)`
    pub fn dung(&self) -> bool {
        match self {
            J::Trong => false,
            J::Dung(b) => *b,
            J::So(s) => s.parse::<f64>().is_ok_and(|x| x != 0.0),
            J::Chu(s) => !s.is_empty(),
            J::Ds(ds) => !ds.is_empty(),
            J::Dict(ds) => !ds.is_empty(),
        }
    }

    pub fn chu(&self) -> Option<&str> {
        match self {
            J::Chu(s) => Some(s),
            _ => None,
        }
    }

    /// `v or ''` với v là chữ hay trống.
    pub fn chu_hay_rong(&self) -> Kq<&str> {
        match self {
            J::Chu(s) => Ok(s),
            J::Trong => Ok(""),
            _ => Err(Loi::Nhuong("JSON không phải chữ")),
        }
    }

    /// Ngày `{"ngay": "yyyy-mm-dd"}` và không khóa nào khác → chữ ngày.
    pub fn ngay(&self) -> Option<&J> {
        match self {
            J::Dict(ds) if ds.len() == 1 && ds[0].0 == "ngay" => Some(&ds[0].1),
            _ => None,
        }
    }

    /// `json.dumps(v, ensure_ascii=False)`
    pub fn dumps(&self) -> Kq<String> {
        Ok(match self {
            J::Trong => "null".into(),
            J::Dung(b) => b.to_string(),
            J::So(s) => chu_so(s)?,
            J::Chu(s) => chu_json(s)?,
            J::Ds(ds) => format!("[{}]", ds.iter().map(J::dumps).collect::<Kq<Vec<_>>>()?.join(", ")),
            J::Dict(ds) => {
                let cap = ds.iter().map(|(k, v)| Ok(format!("{}: {}", chu_json(k)?, v.dumps()?)));
                format!("{{{}}}", cap.collect::<Kq<Vec<_>>>()?.join(", "))
            }
        })
    }
}

impl Serialize for J {
    fn serialize<S: Serializer>(&self, s: S) -> Result<S::Ok, S::Error> {
        match self {
            J::Trong => s.serialize_unit(),
            J::Dung(b) => s.serialize_bool(*b),
            J::So(so) => RawValue::from_string(so.clone()).map_err(serde::ser::Error::custom)?.serialize(s),
            J::Chu(c) => s.serialize_str(c),
            J::Ds(ds) => ds.serialize(s),
            J::Dict(ds) => {
                let mut m = s.serialize_map(Some(ds.len()))?;
                for (k, v) in ds {
                    m.serialize_entry(k, v)?;
                }
                m.end()
            }
        }
    }
}

fn chu_json(s: &str) -> Kq<String> {
    serde_json::to_string(s).map_err(|_| HONG)
}

pub fn la_thuc(so: &str) -> bool {
    so.contains(['.', 'e', 'E'])
}

/// `str(số)` của Python với chữ số trong JSON.
pub fn chu_so(so: &str) -> Kq<String> {
    if !la_thuc(so) {
        return Ok(if so == "-0" { "0" } else { so }.to_string());
    }
    Ok(py::repr(thuc(so)?))
}

/// `float(số)`; tràn thì nhường.
pub fn thuc(so: &str) -> Kq<f64> {
    so.parse().ok().filter(|x: &f64| x.is_finite()).ok_or(Loi::Nhuong("số quá lớn"))
}

/// `f'{float(x):.10g}'`
pub fn g10(x: f64) -> String {
    if x == 0.0 {
        return if x.is_sign_negative() { "-0" } else { "0" }.into();
    }
    let s = format!("{x:.9e}");
    let (so, mu) = s.split_once('e').unwrap_or((&s, "0"));
    let mu: i32 = mu.parse().unwrap_or(0);
    let gon = |t: &str| {
        let t = if t.contains('.') { t.trim_end_matches('0') } else { t };
        t.trim_end_matches('.').to_string()
    };
    if (-4..10).contains(&mu) {
        return gon(&format!("{x:.*}", usize::try_from(9 - mu).unwrap_or(0)));
    }
    format!("{}e{}{:02}", gon(so), if mu < 0 { '-' } else { '+' }, mu.abs())
}

/// Ngày viết `yyyy-mm-dd` có thật, từ năm 1000 → (năm, tháng, ngày) dạng chữ.
pub fn ngay_thuong(s: &str) -> Option<(&str, &str, &str)> {
    let b = s.as_bytes();
    if b.len() != 10 || !s.is_ascii() || b[4] != b'-' || b[7] != b'-' {
        return None;
    }
    let (y, m, d) = (&s[..4], &s[5..7], &s[8..]);
    let so = |t: &str| t.bytes().all(|c| c.is_ascii_digit()).then(|| t.parse::<u32>().ok()).flatten();
    let (yy, mm, dd) = (so(y)?, so(m)?, so(d)?);
    let cuoi = match mm {
        1 | 3 | 5 | 7 | 8 | 10 | 12 => 31,
        4 | 6 | 9 | 11 => 30,
        2 if yy % 4 == 0 && (yy % 100 != 0 || yy % 400 == 0) => 29,
        2 => 28,
        _ => return None,
    };
    (yy >= 1000 && (1..=cuoi).contains(&dd)).then_some((y, m, d))
}

struct Doc<'a> {
    s: &'a str,
    i: usize,
}

impl Doc<'_> {
    fn trang(&mut self) {
        while self.dau().is_some_and(|c| c.is_ascii_whitespace()) {
            self.i += 1;
        }
    }

    fn dau(&self) -> Option<u8> {
        self.s.as_bytes().get(self.i).copied()
    }

    /// Ký tự kế (bỏ khoảng trắng trước nó) đúng là `c` thì nuốt.
    fn la(&mut self, c: u8) -> bool {
        self.trang();
        let dung = self.dau() == Some(c);
        self.i += usize::from(dung);
        dung
    }

    fn tu(&mut self, tu: &str, v: J) -> Kq<J> {
        let con = self.s.get(self.i..).unwrap_or_default();
        if !con.starts_with(tu) {
            return Err(HONG);
        }
        self.i += tu.len();
        Ok(v)
    }

    fn chuoi(&mut self) -> Kq<String> {
        let dau = self.i;
        let mut thoat = true; // bỏ qua dấu nháy mở
        while let Some(c) = self.dau() {
            self.i += 1;
            match c {
                _ if thoat => thoat = false,
                b'\\' => thoat = true,
                b'"' => return serde_json::from_str(&self.s[dau..self.i]).map_err(|_| HONG),
                _ => {}
            }
        }
        Err(HONG)
    }

    fn gia(&mut self, sau: usize) -> Kq<J> {
        if sau > SAU_NHAT {
            return Err(Loi::Nhuong("JSON lồng quá sâu"));
        }
        self.trang();
        match self.dau() {
            Some(b'{') => {
                self.i += 1;
                let mut ds = Vec::new();
                if self.la(b'}') {
                    return Ok(J::Dict(ds));
                }
                loop {
                    self.trang();
                    let k = self.chuoi()?;
                    if !self.la(b':') {
                        return Err(HONG);
                    }
                    ds.push((k, self.gia(sau + 1)?));
                    if self.la(b'}') {
                        return Ok(J::Dict(ds));
                    }
                    if !self.la(b',') {
                        return Err(HONG);
                    }
                }
            }
            Some(b'[') => {
                self.i += 1;
                let mut ds = Vec::new();
                if self.la(b']') {
                    return Ok(J::Ds(ds));
                }
                loop {
                    ds.push(self.gia(sau + 1)?);
                    if self.la(b']') {
                        return Ok(J::Ds(ds));
                    }
                    if !self.la(b',') {
                        return Err(HONG);
                    }
                }
            }
            Some(b'"') => Ok(J::Chu(self.chuoi()?)),
            Some(b't') => self.tu("true", J::Dung(true)),
            Some(b'f') => self.tu("false", J::Dung(false)),
            Some(b'n') => self.tu("null", J::Trong),
            Some(b'-' | b'0'..=b'9') => {
                let dau = self.i;
                while self
                    .dau()
                    .is_some_and(|c| matches!(c, b'0'..=b'9' | b'+' | b'-' | b'.' | b'e' | b'E'))
                {
                    self.i += 1;
                }
                Ok(J::So(self.s[dau..self.i].to_string()))
            }
            _ => Err(HONG),
        }
    }
}

#[cfg(test)]
mod test {
    use super::*;

    #[test]
    fn doc_giu_thu_tu_va_chu_so() {
        let j = J::doc(r#" {"b": [1, 2.50, -0.0, 12345678901234567890123], "a": {"x\"á": null, "t": true}, "": []} "#).unwrap();
        assert_eq!(
            j.dumps().unwrap(),
            r#"{"b": [1, 2.5, -0.0, 12345678901234567890123], "a": {"x\"á": null, "t": true}, "": []}"#
        );
        assert_eq!(
            serde_json::to_string(&j).unwrap(),
            r#"{"b":[1,2.50,-0.0,12345678901234567890123],"a":{"x\"á":null,"t":true},"":[]}"#
        );
        for s in ["", "{", "[1,]", "{\"a\" 1}", "tru", "1 2", "\"a", "{,}"] {
            assert!(J::doc(s).is_err(), "{s}");
        }
        assert!(J::doc(&"[".repeat(300)).is_err());
    }

    #[test]
    fn so_nhu_python() {
        assert_eq!(chu_so("100.0").unwrap(), "100.0");
        assert_eq!(chu_so("0.0000001").unwrap(), "1e-07");
        assert_eq!(g10(95.0), "95");
        assert_eq!(g10(3.7606), "3.7606");
        assert_eq!(g10(12_345_678_901.0), "1.23456789e+10");
        assert_eq!(g10(0.00001), "1e-05");
        assert_eq!(g10(1234.56789012), "1234.56789");
        assert_eq!(g10(-0.0), "-0");
        assert!(chu_so(&format!("{}.5", "9".repeat(400))).is_err());
    }

    #[test]
    fn ngay_co_that() {
        assert_eq!(ngay_thuong("2028-02-29"), Some(("2028", "02", "29")));
        for s in [
            "2027-02-29",
            "2026-13-01",
            "2026-1-01",
            "0999-01-01",
            "20260101",
            "2026-01-0á",
            "2026-01-00",
        ] {
            assert_eq!(ngay_thuong(s), None, "{s}");
        }
    }
}
