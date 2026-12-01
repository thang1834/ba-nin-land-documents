//! Giờ như `datetime` của Python: mốc micro giây UTC, `isoformat`, `fromisoformat`, nhãn giờ Việt Nam trong tên bản sao lưu.

use std::time::{SystemTime, UNIX_EPOCH};

/// Một thời điểm, micro giây từ 1970-01-01 UTC (độ phân giải của `datetime`).
#[derive(Debug, Clone, Copy, PartialEq, Eq, PartialOrd, Ord)]
pub struct Luc(pub i64);

impl Luc {
    /// `datetime.now(timezone.utc)`
    pub fn bay_gio() -> Luc {
        let d = SystemTime::now().duration_since(UNIX_EPOCH).unwrap_or_default();
        Luc(d.as_secs() as i64 * 1_000_000 + i64::from(d.subsec_micros()))
    }

    /// `.timestamp()`: micro giây / 1e6 (chia đúng như CPython)
    pub fn timestamp(self) -> f64 {
        self.0 as f64 / 1e6
    }

    /// `.isoformat()` của datetime có múi giờ UTC: micro giây chỉ in khi khác 0.
    pub fn isoformat(self) -> String {
        let (giay, us) = (self.0.div_euclid(1_000_000), self.0.rem_euclid(1_000_000));
        let (y, m, d, gio, phut, s) = tach(giay);
        let mut ra = format!("{y:04}-{m:02}-{d:02}T{gio:02}:{phut:02}:{s:02}");
        if us != 0 {
            ra.push_str(&format!(".{us:06}"));
        }
        ra.push_str("+00:00");
        ra
    }

    /// `(luc + timedelta(hours=7)).strftime('%Y-%m-%d_%H%M')`
    pub fn nhan_gio(self) -> String {
        let (y, m, d, gio, phut, _) = tach(self.0.div_euclid(1_000_000) + 7 * 3600);
        format!("{y:04}-{m:02}-{d:02}_{gio:02}{phut:02}")
    }
}

/// `thu_hai(luc)` của van_hanh: ngày thứ Hai (giờ Việt Nam) của tuần chứa `luc` — 'yyyy-mm-dd'.
pub fn thu_hai(luc: Luc) -> String {
    let ngay = (luc.0.div_euclid(1_000_000) + 7 * 3600).div_euclid(86400);
    let (y, m, d) = lich(ngay - (ngay + 3).rem_euclid(7));
    format!("{y:04}-{m:02}-{d:02}")
}

/// Giây từ 1970 → (năm, tháng, ngày, giờ, phút, giây) UTC.
fn tach(giay: i64) -> (i64, i64, i64, i64, i64, i64) {
    let ngay = giay.div_euclid(86400);
    let trong = giay.rem_euclid(86400);
    let (y, m, d) = lich(ngay);
    (y, m, d, trong / 3600, trong % 3600 / 60, trong % 60)
}

/// Số ngày từ 1970-01-01 → (năm, tháng, ngày) theo lịch Gregory (thuật toán của Howard Hinnant).
fn lich(z: i64) -> (i64, i64, i64) {
    let z = z + 719_468;
    let era = z.div_euclid(146_097);
    let doe = z - era * 146_097;
    let yoe = (doe - doe / 1460 + doe / 36524 - doe / 146_096) / 365;
    let y = yoe + era * 400;
    let doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
    let mp = (5 * doy + 2) / 153;
    let d = doy - (153 * mp + 2) / 5 + 1;
    let m = if mp < 10 { mp + 3 } else { mp - 9 };
    (if m <= 2 { y + 1 } else { y }, m, d)
}

/// (năm, tháng, ngày) → số ngày từ 1970-01-01.
fn so_ngay(y: i64, m: i64, d: i64) -> i64 {
    let y = if m <= 2 { y - 1 } else { y };
    let era = y.div_euclid(400);
    let yoe = y - era * 400;
    let mp = if m > 2 { m - 3 } else { m + 9 };
    let doy = (153 * mp + 2) / 5 + d - 1;
    let doe = yoe * 365 + yoe / 4 - yoe / 100 + doy;
    era * 146_097 + doe - 719_468
}

/// Kết quả `datetime.fromisoformat`: có múi giờ (→ mốc UTC) hay không.
pub enum IsoDoc {
    CoMui(Luc),
    KhongMui,
}

/// `datetime.fromisoformat(s)` cho dạng `YYYY-MM-DD[T| ]HH:MM[:SS[.ffffff]][Z|±HH:MM]` (dạng bản Python ghi). Sai dạng → None
/// (Python: ValueError).
pub fn tu_iso(s: &str) -> Option<IsoDoc> {
    let b = s.as_bytes();
    let so = |a: usize, n: usize| -> Option<i64> {
        let t = std::str::from_utf8(b.get(a..a + n)?).ok()?;
        t.bytes().all(|c| c.is_ascii_digit()).then(|| t.parse().ok())?
    };
    let (y, m, d) = (so(0, 4)?, so(5, 2)?, so(8, 2)?);
    if b.get(4) != Some(&b'-') || b.get(7) != Some(&b'-') || !(1..=12).contains(&m) || !(1..=31).contains(&d) {
        return None;
    }
    let mut giay = so_ngay(y, m, d) * 86400;
    let mut us = 0i64;
    let mut i = 10;
    if b.len() > 10 {
        if !matches!(b[10], b'T' | b' ') {
            return None;
        }
        let (gio, phut) = (so(11, 2)?, so(14, 2)?);
        if b.get(13) != Some(&b':') || gio > 23 || phut > 59 {
            return None;
        }
        giay += gio * 3600 + phut * 60;
        i = 16;
        if b.get(16) == Some(&b':') {
            let s = so(17, 2)?;
            if s > 59 {
                return None;
            }
            giay += s;
            i = 19;
            if matches!(b.get(19), Some(b'.' | b',')) {
                let dau = 20;
                let mut j = dau;
                while j < b.len() && b[j].is_ascii_digit() {
                    j += 1;
                }
                let phan = std::str::from_utf8(b.get(dau..j)?).ok()?;
                if !matches!(phan.len(), 3 | 6) && phan.len() < 6 {
                    return None;
                }
                let sau: String = phan.chars().chain(std::iter::repeat('0')).take(6).collect();
                us = sau.parse().ok()?;
                i = j;
            }
        }
    }
    let mui = &s[i..];
    if mui.is_empty() {
        return Some(IsoDoc::KhongMui);
    }
    let lech = if mui == "Z" {
        0
    } else {
        let dau = match mui.as_bytes().first()? {
            b'+' => 1,
            b'-' => -1,
            _ => return None,
        };
        let t = &mui[1..];
        let (h, p) = t.split_once(':').unwrap_or((t.get(..2)?, t.get(2..)?));
        let p = p.split(':').next().unwrap_or(p);
        dau * (h.parse::<i64>().ok()? * 3600 + p.parse::<i64>().ok()? * 60)
    };
    Some(IsoDoc::CoMui(Luc((giay - lech) * 1_000_000 + us)))
}

/// `ssl.cert_time_to_seconds('Nov 30 12:00:00 2026 GMT')` (dạng `notAfter` của chứng thư).
pub fn giay_chung_thu(s: &str) -> Option<i64> {
    let p: Vec<&str> = s.split_whitespace().collect();
    if p.len() != 5 || p[4] != "GMT" {
        return None;
    }
    const THANG: [&str; 12] = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
    let m = THANG.iter().position(|t| *t == p[0])? as i64 + 1;
    let d: i64 = p[1].parse().ok()?;
    let y: i64 = p[3].parse().ok()?;
    let hms: Vec<i64> = p[2].split(':').map(|x| x.parse().ok()).collect::<Option<_>>()?;
    let [h, mi, s] = hms[..] else { return None };
    Some(so_ngay(y, m, d) * 86400 + h * 3600 + mi * 60 + s)
}

/// Mốc giờ hệ thống của một file: `st_mtime` (giây + nano giây * 1e-9, như CPython tính).
pub fn mtime(p: &std::path::Path) -> std::io::Result<f64> {
    let t = std::fs::metadata(p)?.modified()?;
    Ok(match t.duration_since(UNIX_EPOCH) {
        Ok(d) => d.as_secs() as f64 + f64::from(d.subsec_nanos()) * 1e-9,
        Err(e) => -(e.duration().as_secs() as f64 + f64::from(e.duration().subsec_nanos()) * 1e-9),
    })
}

/// `time.time()`
pub fn time() -> f64 {
    let d = SystemTime::now().duration_since(UNIX_EPOCH).unwrap_or_default();
    d.as_secs() as f64 + f64::from(d.subsec_nanos()) * 1e-9
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn nhu_datetime() {
        // datetime(2026, 11, 15, 19, 5, tzinfo=timezone.utc)
        let luc = Luc((so_ngay(2026, 11, 15) * 86400 + 19 * 3600 + 5 * 60) * 1_000_000);
        assert_eq!(luc.nhan_gio(), "2026-11-16_0205");
        assert_eq!(luc.isoformat(), "2026-11-15T19:05:00+00:00");
        assert_eq!(Luc(luc.0 + 12).isoformat(), "2026-11-15T19:05:00.000012+00:00");
        assert_eq!(luc.timestamp(), 1794769500.0);
        let Some(IsoDoc::CoMui(l)) = tu_iso("2026-11-16T02:05:00.000012+07:00") else {
            panic!()
        };
        assert_eq!(l, Luc(luc.0 + 12));
        assert!(matches!(tu_iso("2026-11-15T19:05:00"), Some(IsoDoc::KhongMui)));
        assert!(tu_iso("hỏng").is_none());
        assert_eq!(giay_chung_thu("Jan  5 00:00:00 2027 GMT"), Some(so_ngay(2027, 1, 5) * 86400));
        assert_eq!(lich(so_ngay(2024, 2, 29)), (2024, 2, 29));
    }
}
