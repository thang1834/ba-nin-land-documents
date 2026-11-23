//! datetime (không múi giờ) và phép tính ngày của Python cho trang Tiến độ, màn hình Gộp.
//!
//! `V` không có kiểu datetime và set: trong V chúng là dict một khóa, `{"$gio": iso}` và `{"$s": [phần tử]}` — cùng dấu với file ca.

use crate::gia::{Tu, V};
use crate::loi::{Kq, khong_chac};
use crate::ngay::Ngay;

pub const DAU_GIO: &str = "$gio";
pub const DAU_TAP: &str = "$s";

#[derive(Debug, Clone, Copy, PartialEq, Eq, PartialOrd, Ord)]
pub struct Gio {
    pub ngay: Ngay,
    /// giây trong ngày
    pub giay: u32,
    pub micro: u32,
}

/// Hai chữ số ASCII ở vị trí i.
fn hai(b: &[u8], i: usize) -> Option<u32> {
    let so = |j: usize| b.get(j).filter(|c| c.is_ascii_digit()).map(|c| u32::from(c - b'0'));
    Some(so(i)? * 10 + so(i + 1)?)
}

/// `date.fromisoformat(s)`; None = ValueError. Dạng có tuần → KhongChac.
/// Như CPython: độ dài tính theo byte UTF-8 (7, 8 hoặc 10); dạng không gạch dài 10 byte chỉ đọc 8 byte đầu, bỏ qua 2 byte cuối
/// ("19741102 ," → 1974-11-02).
pub fn doc_ngay_iso(s: &str) -> Kq<Option<Ngay>> {
    let b = s.as_bytes();
    if !matches!(b.len(), 7 | 8 | 10) {
        return Ok(None);
    }
    let gach = b.get(4) == Some(&b'-');
    if b.get(if gach { 5 } else { 4 }) == Some(&b'W') {
        return khong_chac("ngày theo tuần");
    }
    let (m, d) = match (gach, b.len()) {
        (false, _) => (4, 6),
        (true, 10) if b.get(7) == Some(&b'-') => (5, 8),
        _ => return Ok(None),
    };
    let so = |i| hai(b, i).map(i64::from);
    let (Some(y1), Some(y2), Some(m), Some(d)) = (so(0), so(2), so(m), so(d)) else {
        return Ok(None);
    };
    Ok(Ngay::moi(y1 * 100 + y2, m, d))
}

impl Gio {
    /// `datetime.fromisoformat(s)` → (giờ, có múi giờ); None = ValueError. Dạng ISO ít gặp (tuần, không gạch, chỉ giờ…) → KhongChac.
    pub fn doc(s: &str) -> Kq<Option<(Gio, bool)>> {
        const LA: &str = "dạng giờ ISO ít gặp";
        let b = s.as_bytes();
        if b.len() < 7 || !b.iter().take(4).all(u8::is_ascii_digit) {
            return Ok(None);
        }
        let (Some(dau), Some(sau)) = (s.get(..10), s.get(10..)) else {
            return khong_chac(LA);
        };
        let d = dau.as_bytes();
        let (Some(y1), Some(y2), Some(thang), Some(ngay)) = (hai(d, 0), hai(d, 2), hai(d, 5), hai(d, 8)) else {
            return khong_chac(LA);
        };
        if d.get(4) != Some(&b'-') || d.get(7) != Some(&b'-') {
            return khong_chac(LA);
        }
        let ngay = Ngay::moi(i64::from(y1 * 100 + y2), i64::from(thang), i64::from(ngay));
        let Some(cach) = sau.chars().next() else {
            return Ok(ngay.map(|ngay| (Gio { ngay, giay: 0, micro: 0 }, false)));
        };
        let gio = sau.get(cach.len_utf8()..).unwrap_or("");
        let (gio, mui) = if let Some(g) = gio.strip_suffix('Z') {
            (g, true)
        } else if let Some(i) = gio.rfind(['+', '-']) {
            let m = gio.as_bytes().get(i + 1..).unwrap_or(&[]);
            let dung = |j, het| hai(m, j).is_some_and(|x| x < het);
            if m.len() != 5 || m.get(2) != Some(&b':') || !dung(0, 24) || !dung(3, 60) {
                return khong_chac(LA);
            }
            (gio.get(..i).unwrap_or(""), true)
        } else {
            (gio, false)
        };
        let g = gio.as_bytes();
        let (Some(h), Some(p)) = (hai(g, 0), hai(g, 3).filter(|_| g.get(2) == Some(&b':'))) else {
            return khong_chac(LA);
        };
        let (mut giay, mut micro) = (0, 0);
        if g.len() > 5 {
            let Some(x) = hai(g, 6).filter(|_| g.get(5) == Some(&b':')) else {
                return khong_chac(LA);
            };
            giay = x;
        }
        if g.len() > 8 {
            let le = g.get(9..).unwrap_or(&[]);
            if !matches!(g.get(8), Some(b'.' | b',')) || le.is_empty() || !le.iter().all(u8::is_ascii_digit) {
                return khong_chac(LA);
            }
            for i in 0..6 {
                micro = micro * 10 + le.get(i).map_or(0, |c| u32::from(c - b'0'));
            }
        }
        if h == 24 {
            return khong_chac(LA); // "24:00" tùy bản Python
        }
        if h > 23 || p > 59 || giay > 59 {
            return Ok(None);
        }
        let giay = h * 3600 + p * 60 + giay;
        Ok(ngay.map(|ngay| (Gio { ngay, giay, micro }, mui)))
    }

    /// Giá trị datetime trong V; kiểu khác → None.
    pub fn tu_v(v: &V) -> Kq<Option<Gio>> {
        match v.that() {
            V::Tu(Tu(ds)) => match ds.as_slice() {
                [(k, x)] if k == DAU_GIO => Ok(Gio::doc(x.chu().unwrap_or(""))?.map(|x| x.0)),
                _ => Ok(None),
            },
            _ => Ok(None),
        }
    }

    pub fn thanh_v(self) -> V {
        V::Tu(Tu(vec![(DAU_GIO.into(), V::Chu(self.iso()))]))
    }

    /// `g.isoformat(timespec='seconds')`
    pub fn iso_giay(self) -> String {
        let g = self.giay;
        format!("{}T{:02}:{:02}:{:02}", self.ngay.iso(), g / 3600, g / 60 % 60, g % 60)
    }

    /// `g.isoformat()`
    pub fn iso(self) -> String {
        let s = self.iso_giay();
        if self.micro == 0 { s } else { format!("{s}.{:06}", self.micro) }
    }

    /// `f'{g:%d/%m/%Y %H:%M}'`
    pub fn hien(self) -> Kq<String> {
        Ok(format!(
            "{} {:02}:{:02}",
            hien_ngay(self.ngay)?,
            self.giay / 3600,
            self.giay / 60 % 60
        ))
    }

    /// Số micro giây từ 01/01/0001.
    pub fn tong_micro(self) -> i64 {
        (so_ngay(self.ngay) * 86_400 + i64::from(self.giay)) * 1_000_000 + i64::from(self.micro)
    }
}

/// `d.strftime('%d/%m/%Y')`; năm dưới 1000: số chữ số của %Y tùy hệ điều hành.
pub fn hien_ngay(n: Ngay) -> Kq<String> {
    if n.nam < 1000 {
        khong_chac("năm dưới 1000")
    } else {
        Ok(n.to_string())
    }
}

/// `d.toordinal()`
pub fn so_ngay(n: Ngay) -> i64 {
    let y = i64::from(n.nam) - 1;
    let m = i64::from(n.thang);
    let nhuan = n.nam % 4 == 0 && (n.nam % 100 != 0 || n.nam % 400 == 0);
    let lui = match (m > 2, nhuan) {
        (false, _) => 0,
        (true, true) => 1,
        (true, false) => 2,
    };
    y * 365 + y / 4 - y / 100 + y / 400 + (367 * m - 362) / 12 + i64::from(n.ngay) - lui
}

/// `d + timedelta(days=k)`, k vài ngày.
pub fn cong_ngay(n: Ngay, k: i64) -> Kq<Ngay> {
    let dich = so_ngay(n) + k;
    let nam = i64::from(n.nam);
    for nam in [nam + 2, nam + 1, nam, nam - 1, nam - 2] {
        for thang in (1..=12).rev() {
            if let Some(dau) = Ngay::moi(nam, thang, 1).map(so_ngay).filter(|&d| d <= dich) {
                return Ngay::moi(nam, thang, dich - dau + 1).map_or_else(|| khong_chac("cộng quá nhiều ngày"), Ok);
            }
        }
    }
    khong_chac("ngày ngoài lịch")
}

/// `d.weekday()`: thứ Hai = 0
pub fn thu(n: Ngay) -> i64 {
    (so_ngay(n) + 6) % 7
}

/// `d.isocalendar()[1]`: tuần thuộc năm của ngày thứ Năm trong tuần.
pub fn tuan_iso(n: Ngay) -> i64 {
    let thu_nam = so_ngay(n) - thu(n) + 3;
    let nam = i64::from(n.nam);
    let dau = [nam + 1, nam, nam - 1]
        .into_iter()
        .filter_map(|y| Ngay::moi(y, 1, 1).map(so_ngay))
        .find(|&d| d <= thu_nam);
    dau.map_or(1, |d| (thu_nam - d) / 7 + 1)
}

/// Phần tử của set, danh sách hay tuple.
pub fn tap(v: &V) -> Kq<&[V]> {
    match v.that() {
        V::Tu(Tu(ds)) => match ds.as_slice() {
            [(k, x)] if k == DAU_TAP => x.ds(),
            _ => khong_chac("không phải set"),
        },
        x => x.ds(),
    }
}

pub fn thanh_tap(ds: Vec<V>) -> V {
    V::Tu(Tu(vec![(DAU_TAP.into(), V::Ds(ds))]))
}

#[cfg(test)]
mod tests {
    use super::*;

    fn d(y: i64, m: i64, n: i64) -> Ngay {
        Ngay::moi(y, m, n).unwrap()
    }

    #[test]
    fn lich_nhu_python() {
        assert_eq!(so_ngay(d(1, 1, 1)), 1);
        assert_eq!(so_ngay(d(2026, 11, 23)), 739_943);
        assert_eq!((thu(d(2026, 11, 23)), thu(d(2026, 11, 22))), (0, 6));
        for (n, t) in [
            (d(2026, 1, 1), 1),
            (d(2027, 1, 1), 53),
            (d(2024, 12, 30), 1),
            (d(2021, 1, 3), 53),
            (d(2026, 11, 23), 48),
        ] {
            assert_eq!(tuan_iso(n), t, "{n}");
        }
        assert_eq!(cong_ngay(d(2026, 12, 28), 7).unwrap(), d(2027, 1, 4));
        assert_eq!(cong_ngay(d(2024, 3, 1), -1).unwrap(), d(2024, 2, 29));
        assert_eq!(cong_ngay(d(2026, 1, 1), -1).unwrap(), d(2025, 12, 31));
        assert_eq!(cong_ngay(d(2000, 2, 28), 366).unwrap(), d(2001, 2, 28));
    }

    #[test]
    fn gio_iso() {
        let g = Gio::doc("2026-11-15T10:20:30.1234567+07:00").unwrap().unwrap();
        assert_eq!((g.0.iso().as_str(), g.1), ("2026-11-15T10:20:30.123456", true));
        assert_eq!(Gio::doc("2026-02-30T10:20").unwrap(), None);
        assert_eq!(Gio::doc("hỏng quá rồi").unwrap(), None);
        assert!(Gio::doc("20261115T102030").is_err());
        assert_eq!(Gio::doc("2026-11-15").unwrap().unwrap().0.hien().unwrap(), "15/11/2026 00:00");
        assert_eq!(Gio::tu_v(&g.0.thanh_v()).unwrap(), Some(g.0));
    }
}
