//! Tọa độ ô, vùng ô. Cột / hàng đếm từ 1.

use std::fmt;

use crate::loi::{Kq, loi};

/// Chữ cột → số cột (A = 1); None khi không phải chữ cột Excel (tối đa XFD).
pub fn so_cot(s: &str) -> Option<u32> {
    if s.is_empty() || s.len() > 3 || !s.bytes().all(|b| b.is_ascii_alphabetic()) {
        return None;
    }
    let n = s.bytes().fold(0, |n, b| n * 26 + u32::from(b.to_ascii_uppercase() - b'A') + 1);
    (n <= 16384).then_some(n)
}

pub fn chu_cot(mut n: u32) -> String {
    let mut s = Vec::new();
    while n > 0 {
        n -= 1;
        s.push(char::from(b'A' + u8::try_from(n % 26).unwrap_or(0)));
        n /= 26;
    }
    s.iter().rev().collect()
}

/// (hàng, cột) → "B12".
pub fn ten_o(hang: u32, cot: u32) -> String {
    format!("{}{hang}", chu_cot(cot))
}

/// "B12" / "$B$12" → (hàng, cột).
pub fn toa_do(s: &str) -> Option<(u32, u32)> {
    let s = s.strip_prefix('$').unwrap_or(s);
    let i = s.find(|c: char| !c.is_ascii_alphabetic())?;
    let hang = &s[i..];
    let hang = hang.strip_prefix('$').unwrap_or(hang);
    if !hang.bytes().all(|b| b.is_ascii_digit()) {
        return None;
    }
    Some((hang.parse().ok().filter(|h| *h > 0)?, so_cot(&s[..i])?))
}

/// Vùng ô "A1:B2" (hay một ô).
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash)]
pub struct Vung {
    pub hang: (u32, u32),
    pub cot: (u32, u32),
}

impl Vung {
    pub fn doc(s: &str) -> Kq<Self> {
        let (a, b) = s.split_once(':').unwrap_or((s, s));
        match (toa_do(a), toa_do(b)) {
            (Some(a), Some(b)) if a.0 <= b.0 && a.1 <= b.1 => Ok(Vung {
                hang: (a.0, b.0),
                cot: (a.1, b.1),
            }),
            _ => loi("vùng ô lạ"),
        }
    }

    pub fn co(&self, hang: u32, cot: u32) -> bool {
        (self.hang.0..=self.hang.1).contains(&hang) && (self.cot.0..=self.cot.1).contains(&cot)
    }

    /// Ô bị gộp vào ô góc trên trái: openpyxl coi là trống.
    pub fn che(&self, hang: u32, cot: u32) -> bool {
        self.co(hang, cot) && (hang, cot) != (self.hang.0, self.cot.0)
    }

    fn chua(&self, v: &Vung) -> bool {
        self.co(v.hang.0, v.cot.0) && self.co(v.hang.1, v.cot.1)
    }
}

impl fmt::Display for Vung {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.write_str(&ten_o(self.hang.0, self.cot.0))?;
        if self.hang.0 != self.hang.1 || self.cot.0 != self.cot.1 {
            write!(f, ":{}", ten_o(self.hang.1, self.cot.1))?;
        }
        Ok(())
    }
}

/// Nhiều vùng (sqref) như openpyxl MultiCellRange.
#[derive(Debug, Clone, Default, PartialEq, Eq)]
pub struct CacVung(Vec<Vung>);

impl CacVung {
    pub fn doc(s: &str) -> Kq<Self> {
        let mut ds = Vec::new();
        for v in s.split_ascii_whitespace() {
            let v = Vung::doc(v)?;
            if !ds.contains(&v) {
                ds.push(v);
            }
        }
        Ok(CacVung(ds))
    }

    pub fn cac(&self) -> &[Vung] {
        &self.0
    }

    pub fn co(&self, v: &Vung) -> bool {
        self.0.iter().any(|x| x.chua(v))
    }

    /// Thêm vùng chưa nằm trong vùng nào sẵn có.
    pub fn them(&mut self, v: Vung) {
        if !self.co(&v) {
            self.0.push(v);
        }
    }
}

impl fmt::Display for CacVung {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        let mut ds = self.0.clone();
        ds.sort_by_key(|v| (v.cot.0, v.hang.0, v.cot.1, v.hang.1));
        for (i, v) in ds.iter().enumerate() {
            write!(f, "{}{v}", if i > 0 { " " } else { "" })?;
        }
        Ok(())
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn hai_chieu() {
        for (s, v) in [
            ("A1", (1, 1)),
            ("Z9", (9, 26)),
            ("AA10", (10, 27)),
            ("XFD1048576", (1_048_576, 16384)),
        ] {
            assert_eq!(toa_do(s), Some(v));
            assert_eq!(ten_o(v.0, v.1), s);
        }
        assert_eq!(toa_do("$B$2"), Some((2, 2)));
        for s in ["12", "A", "A0", "A1B", "XFE1", "A+1"] {
            assert_eq!(toa_do(s), None, "{s}");
        }
    }

    #[test]
    fn vung() {
        let v = Vung::doc("B2:C4").unwrap();
        assert!(v.che(2, 3) && !v.che(2, 2) && !v.che(5, 2));
        assert_eq!(Vung::doc("$B$2").unwrap().to_string(), "B2");
        assert!(Vung::doc("A:B").is_err() && Vung::doc("B2:A1").is_err());
        let mut c = CacVung::doc("Z5:Z9 AE5:AE9 Z5:Z9 A7").unwrap();
        c.them(Vung::doc("Z6").unwrap());
        c.them(Vung::doc("B1:B2").unwrap());
        assert_eq!(c.to_string(), "A7 B1:B2 Z5:Z9 AE5:AE9");
    }
}
