//! Ngày giờ của Excel như openpyxl đọc / ghi (utils/datetime.py, styles/numbers.py).

use std::fmt;

use loi::ngay::Ngay;

const MS_NGAY: i64 = 86_400_000;
const US_NGAY: i64 = 86_400_000_000;

/// Mốc ngày 0 của sổ (số ngày từ 01/01/1970): 30/12/1899, hay 01/01/1904 của sổ date1904.
pub const MOC_1900: i64 = -25_569;
pub const MOC_1904: i64 = -24_107;

/// datetime.time
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct Gio {
    pub gio: u32,
    pub phut: u32,
    pub giay: u32,
    pub micro: u32,
}

impl Gio {
    fn tu_us(us: i64) -> Gio {
        let s = |x: i64| u32::try_from(x).unwrap_or(0);
        Gio {
            gio: s(us / 3_600_000_000),
            phut: s(us / 60_000_000 % 60),
            giay: s(us / 1_000_000 % 60),
            micro: s(us % 1_000_000),
        }
    }

    /// Phần của ngày (time_to_days).
    fn phan_ngay(self) -> f64 {
        (f64::from(self.gio * 3600) + f64::from(self.phut * 60) + f64::from(self.giay) + f64::from(self.micro) / 1e6) / 86400.0
    }
}

/// `str(datetime.time)`
impl fmt::Display for Gio {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(f, "{:02}:{:02}:{:02}", self.gio, self.phut, self.giay)?;
        if self.micro > 0 {
            write!(f, ".{:06}", self.micro)?;
        }
        Ok(())
    }
}

/// datetime.datetime
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct NgayGio {
    pub ngay: Ngay,
    pub gio: Gio,
}

/// `str(datetime)`
impl fmt::Display for NgayGio {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(f, "{} {}", self.ngay.iso(), self.gio)
    }
}

/// Giá trị ngày / giờ của một ô.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Luc {
    Ngay(Ngay),
    NgayGio(NgayGio),
    Gio(Gio),
    /// timedelta, micro giây (tới 999.999.999 ngày: quá i64)
    Khoang(i128),
}

/// Số ngày từ 01/01/1970 (lịch Gregory).
pub fn so_ngay(n: Ngay) -> i64 {
    let nam = i64::from(n.nam) - i64::from(n.thang <= 2);
    let thang = (i64::from(n.thang) + 9) % 12;
    let (ky, nam_ky) = (nam.div_euclid(400), nam.rem_euclid(400));
    let ngay_nam = (153 * thang + 2) / 5 + i64::from(n.ngay) - 1;
    ky * 146_097 + nam_ky * 365 + nam_ky / 4 - nam_ky / 100 + ngay_nam - 719_468
}

/// Ngược lại; None: ngoài năm 1–9999.
pub fn tu_so_ngay(z: i64) -> Option<Ngay> {
    let z = z.checked_add(719_468)?;
    let (ky, d) = (z.div_euclid(146_097), z.rem_euclid(146_097));
    let nam_ky = (d - d / 1460 + d / 36_524 - d / 146_096) / 365;
    let ngay_nam = d - (365 * nam_ky + nam_ky / 4 - nam_ky / 100);
    let m = (5 * ngay_nam + 2) / 153;
    let thang = if m < 10 { m + 3 } else { m - 9 };
    Ngay::moi(nam_ky + ky * 400 + i64::from(thang <= 2), thang, ngay_nam - (153 * m + 2) / 5 + 1)
}

/// from_excel: số của ô kiểu ngày → giá trị; None: ngoài giới hạn (openpyxl coi là ô lỗi #VALUE!).
#[allow(clippy::cast_possible_truncation, clippy::cast_precision_loss)] // đã kiểm giới hạn trước khi ép
pub fn tu_so(v: f64, moc: i64, khoang: bool) -> Option<Luc> {
    if khoang {
        // timedelta(days=v): phần nguyên ngày + phần lẻ làm tròn micro giây (nửa về chẵn), rồi chính xác tới mili giây; timedelta tới
        // 999.999.999 ngày (quá thì OverflowError, openpyxl coi là ô lỗi)
        if !v.is_finite() || v.abs() > 1e9 {
            return None;
        }
        let ngay = v.trunc();
        let us = ngay as i128 * i128::from(US_NGAY) + ((v - ngay) * 86400.0 * 1e6).round_ties_even() as i128;
        if !(-999_999_999..=999_999_999).contains(&us.div_euclid(i128::from(US_NGAY))) {
            return None;
        }
        let le = us.rem_euclid(1_000_000);
        let le = (le as f64 / 1000.0).round_ties_even() as i128 * 1000;
        return Some(Luc::Khoang(us.div_euclid(1_000_000) * 1_000_000 + le));
    }
    if !v.is_finite() || v.abs() > 4_000_000.0 {
        return None;
    }
    let mut ngay = v.floor();
    let ms = ((v - ngay) * 86400.0 * 1000.0).round_ties_even() as i64;
    if (0.0..1.0).contains(&v) && ms < MS_NGAY {
        return Some(Luc::Gio(Gio::tu_us(ms * 1000)));
    }
    if v > 0.0 && v < 60.0 && moc == MOC_1900 {
        ngay += 1.0;
    }
    Some(Luc::NgayGio(NgayGio {
        ngay: tu_so_ngay(moc + ngay as i64 + ms.div_euclid(MS_NGAY))?,
        gio: Gio::tu_us(ms.rem_euclid(MS_NGAY) * 1000),
    }))
}

impl Luc {
    /// to_excel
    #[allow(clippy::cast_precision_loss)]
    pub fn so(self, moc: i64) -> f64 {
        let ngay = |n: Ngay| {
            let d = so_ngay(n) - moc;
            (if (1..=60).contains(&d) && moc == MOC_1900 { d - 1 } else { d }) as f64
        };
        match self {
            Luc::Ngay(n) => ngay(n),
            Luc::NgayGio(n) => ngay(n.ngay) + n.gio.phan_ngay(),
            Luc::Gio(g) => g.phan_ngay(),
            Luc::Khoang(us) => us as f64 / 1e6 / 86400.0,
        }
    }

    /// Định dạng số openpyxl đặt cho ô chưa có định dạng ngày.
    pub fn dang_so(self) -> &'static str {
        match self {
            Luc::Ngay(_) => "yyyy-mm-dd",
            Luc::NgayGio(_) => "yyyy-mm-dd h:mm:ss",
            Luc::Gio(_) => "h:mm:ss",
            Luc::Khoang(_) => "[hh]:mm:ss",
        }
    }
}

/// `str(v)` của Python.
impl fmt::Display for Luc {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Luc::Ngay(n) => f.write_str(&n.iso()),
            Luc::NgayGio(n) => n.fmt(f),
            Luc::Gio(g) => g.fmt(f),
            Luc::Khoang(us) => {
                let ngay = us.div_euclid(i128::from(US_NGAY));
                let g = Gio::tu_us(i64::try_from(us.rem_euclid(i128::from(US_NGAY))).unwrap_or(0));
                if ngay != 0 {
                    write!(f, "{ngay} day{}, ", if ngay.abs() == 1 { "" } else { "s" })?;
                }
                write!(f, "{}:{:02}:{:02}", g.gio, g.phut, g.giay)?;
                if g.micro > 0 {
                    write!(f, ".{:06}", g.micro)?;
                }
                Ok(())
            }
        }
    }
}

fn chu_so(t: &str, n: usize) -> Option<u32> {
    if t.len() == n && t.bytes().all(|b| b.is_ascii_digit()) {
        t.parse().ok()
    } else {
        None
    }
}

fn iso_ngay(t: &str) -> Option<Ngay> {
    let p: Vec<&str> = t.split('-').collect();
    let [y, m, d] = p[..] else { return None };
    Ngay::moi(chu_so(y, 4)?.into(), chu_so(m, 2)?.into(), chu_so(d, 2)?.into())
}

fn iso_gio(t: &str) -> Option<Gio> {
    let (t, le) = t.split_once('.').unwrap_or((t, ""));
    let p: Vec<&str> = t.split(':').collect();
    let (g, m, s) = match p[..] {
        [g, m] if le.is_empty() => (g, m, "00"),
        [g, m, s] => (g, m, s),
        _ => return None,
    };
    if le.len() > 3 || !le.bytes().all(|b| b.is_ascii_digit()) {
        return None;
    }
    let micro = if le.is_empty() { 0 } else { format!("{le:0<6}").parse().ok()? };
    let (gio, phut, giay) = (chu_so(g, 2)?, chu_so(m, 2)?, chu_so(s, 2)?);
    (gio < 24 && phut < 60 && giay < 60).then_some(Gio { gio, phut, giay, micro })
}

/// from_ISO8601 (ô t="d"); None: dạng không nhận.
pub fn tu_iso(s: &str) -> Option<Luc> {
    let s = s.strip_suffix('Z').unwrap_or(s);
    match s.split_once('T') {
        Some(("", g)) => iso_gio(g).map(Luc::Gio),
        Some((n, "")) => iso_ngay(n).map(Luc::Ngay),
        Some((n, g)) => Some(Luc::NgayGio(NgayGio {
            ngay: iso_ngay(n)?,
            gio: iso_gio(g)?,
        })),
        None => iso_ngay(s).map(Luc::Ngay).or_else(|| iso_gio(s).map(Luc::Gio)),
    }
}

/// "2026-11-23T01:02:03Z" của số giây từ 01/01/1970 UTC.
pub fn iso_utc(giay: i64) -> String {
    let g = Gio::tu_us(giay.rem_euclid(86400) * 1_000_000);
    tu_so_ngay(giay.div_euclid(86400)).map_or_else(String::new, |n| format!("{}T{g}Z", n.iso()))
}

/// Định dạng đầu tiên của mã định dạng số, bỏ phần trong nháy và trong ngoặc vuông (trừ [h] [m] [s]…).
fn rut_dang(ma: &str) -> String {
    let dau: Vec<char> = ma.split(';').next().unwrap_or("").chars().collect();
    let (mut ra, mut i) = (String::new(), 0);
    while i < dau.len() {
        let c = dau[i];
        let dong = |k: char| (i + 1..dau.len()).find(|&j| dau[j] == k);
        let het = match c {
            '"' => dong('"'),
            '[' => dong(']').filter(|&j| {
                let trong: String = dau[i + 1..j].iter().collect();
                !matches!(trong.as_str(), "h" | "hh" | "m" | "mm" | "s" | "ss")
            }),
            _ => None,
        };
        match het {
            Some(j) => i = j + 1,
            None => {
                ra.push(c);
                i += 1;
            }
        }
    }
    ra
}

/// is_date_format
pub fn la_dang_ngay(ma: &str) -> bool {
    let mut truoc = ' ';
    rut_dang(ma).chars().any(|c| {
        let co = "dmhysDMHYS".contains(c) && truoc != '_' && truoc != '\\';
        truoc = c;
        co
    })
}

/// is_timedelta_format
pub fn la_dang_khoang(ma: &str) -> bool {
    let dau = ma.split(';').next().unwrap_or("").to_ascii_lowercase();
    ["[h]", "[hh]", "[m]", "[mm]", "[s]", "[ss]"].iter().any(|t| dau.contains(t))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn so_hai_chieu() {
        for (v, s) in [
            (46024.0, "2026-01-02 00:00:00"),
            (46_024.127_777_777_78, "2026-01-02 03:04:00"),
            (1.0, "1900-01-01 00:00:00"),
            (59.0, "1900-02-28 00:00:00"),
            (60.0, "1900-02-28 00:00:00"),
            (0.5, "12:00:00"),
            (-1.0, "1899-12-29 00:00:00"),
        ] {
            assert_eq!(tu_so(v, MOC_1900, false).unwrap().to_string(), s, "{v}");
        }
        assert_eq!(tu_so(1.5, MOC_1900, true).unwrap().to_string(), "1 day, 12:00:00");
        assert_eq!(tu_so(-0.25, MOC_1900, true).unwrap().to_string(), "-1 day, 18:00:00");
        // tới giới hạn của timedelta, quá i64 micro giây
        assert_eq!(tu_so(9_999_999.0, MOC_1900, true).unwrap().to_string(), "9999999 days, 0:00:00");
        assert_eq!(
            tu_so(999_999_999.5, MOC_1900, true).unwrap().to_string(),
            "999999999 days, 12:00:00"
        );
        assert_eq!(tu_so(1_000_000_000.0, MOC_1900, true), None);
        assert_eq!(tu_so(-999_999_999.5, MOC_1900, true), None);
        assert_eq!(tu_so(3_000_000.0, MOC_1900, false), None);
        assert_eq!(tu_so(0.0, MOC_1904, false).unwrap().to_string(), "00:00:00");
        assert_eq!(tu_so(2.0, MOC_1904, false).unwrap().to_string(), "1904-01-03 00:00:00");
        for d in [-719_163, -719_162, -25_569, 0, 20_000, 2_000_000] {
            assert_eq!(tu_so_ngay(d).map(so_ngay), (d > -719_163).then_some(d));
        }
        assert_eq!(iso_utc(1_763_861_523), "2025-11-23T01:32:03Z");
    }

    #[test]
    fn dang() {
        for s in ["dd/mm/yyyy", "[h]:mm", "General;d", "\"d\"0", "[$-409]0", "_d0", "[Red]0", "h:mm"] {
            // "General" không có d m h y s
            assert_eq!(la_dang_ngay(s), matches!(s, "dd/mm/yyyy" | "[h]:mm" | "h:mm"), "{s}");
        }
        assert!(la_dang_khoang("[HH]:mm:ss") && !la_dang_khoang("hh:mm"));
    }

    #[test]
    fn iso() {
        assert_eq!(tu_iso("2026-01-02T03:04:05.6Z").unwrap().to_string(), "2026-01-02 03:04:05.600000");
        assert_eq!(tu_iso("2026-01-02").unwrap().to_string(), "2026-01-02");
        assert_eq!(tu_iso("03:04").unwrap().to_string(), "03:04:00");
        assert_eq!(tu_iso("x"), None);
    }
}
