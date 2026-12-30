//! Giá trị kiểu Python của dòng báo cáo (`loi::gia::V`): `str`, `float`, so sánh, ngày ISO — các hàm nhỏ của script
//! (`_same`, `_fmt`, `_restore_dates`) và chỗ Python lạ cần làm theo.

use std::borrow::Cow;
use std::path::Path;

use chrono::{Datelike, NaiveDate};
use loi::gia::{Tu, V};
use loi::ngay::Ngay;
use loi::py;

use crate::sai::{Kq, khong_chac};

/// `str(v)`; danh sách / dict → KhongChac
pub fn str_py(v: &V) -> Kq<String> {
    Ok(v.str()?)
}

/// `str(v or '')`
pub fn str_hoac(v: Option<&V>) -> Kq<String> {
    match v {
        Some(v) if v.co() => str_py(v),
        _ => Ok(String::new()),
    }
}

/// `d.get(k)`: thiếu khóa hay None → None
pub fn lay<'a>(t: &'a Tu, k: &str) -> Option<&'a V> {
    t.lay(k).filter(|v| !v.rong())
}

/// `bool(d.get(k))`
pub fn co(t: &Tu, k: &str) -> bool {
    lay(t, k).is_some_and(V::co)
}

/// `d[k] = v` với khóa bất kỳ: khóa đã có giữ chỗ.
pub fn dat(t: &mut Tu, k: &str, v: impl Into<V>) {
    let v = v.into();
    match t.0.iter_mut().find(|(x, _)| x == k) {
        Some((_, cu)) => *cu = v,
        None => t.0.push((Cow::Owned(k.to_string()), v)),
    }
}

/// `d.setdefault(k, v)`
pub fn dat_neu_chua(t: &mut Tu, k: &str, v: impl FnOnce() -> V) {
    if t.lay(k).is_none() {
        dat(t, k, v());
    }
}

/// `{k: v, …}` theo thứ tự
pub fn tu(cap: Vec<(&str, V)>) -> Tu {
    Tu(cap.into_iter().map(|(k, v)| (Cow::Owned(k.to_string()), v)).collect())
}

/// `v in ('', None)`
pub fn trong(v: Option<&V>) -> bool {
    v.is_none_or(V::trong)
}

/// Ngày theo `strftime('%d/%m/%Y')` (năm dưới 1000 không thêm số 0 như glibc)
pub fn ngay_vn(n: Ngay) -> String {
    format!("{:02}/{:02}/{}", n.ngay, n.thang, n.nam)
}

/// `_fmt`: '' / None → '(trống)', ngày → dd/mm/yyyy, còn lại `str(v)`
pub fn fmt(v: Option<&V>) -> Kq<String> {
    match v {
        None => Ok("(trống)".to_string()),
        Some(v) if v.trong() => Ok("(trống)".to_string()),
        Some(v) => match v.ngay() {
            Some(n) => Ok(ngay_vn(n)),
            None => str_py(v),
        },
    }
}

/// `float(v)`; None = TypeError / ValueError
pub fn float_py(v: &V) -> Option<f64> {
    match v.that() {
        V::Dung(b) => Some(f64::from(u8::from(*b))),
        #[allow(clippy::cast_precision_loss)] // int → float của Python cũng làm tròn về số gần nhất
        V::So(n) => Some(*n as f64),
        V::Thuc(x) => Some(*x),
        V::Chu(s) => py::float(s),
        _ => None,
    }
}

/// `_same`: giá trị máy đọc và giá trị bảng rà soát cùng nghĩa? Số thực so lệch dưới 1e-9; chuỗi so sau NFC. Quirk giữ như Python:
/// None so với chữ "None" là cùng (`str(None)`).
pub fn same(a: &V, b: &V) -> Kq<bool> {
    if a.trong() && b.trong() {
        return Ok(true);
    }
    if matches!(a.that(), V::Thuc(_)) || matches!(b.that(), V::Thuc(_)) {
        return Ok(match (float_py(a), float_py(b)) {
            (Some(x), Some(y)) => (x - y).abs() < 1e-9,
            _ => false,
        });
    }
    Ok(py::nfc(&str_py(a)?) == py::nfc(&str_py(b)?))
}

/// `date.fromisoformat(s)` của CPython 3.11+: dài 7 / 8 / 10 byte UTF-8; YYYY-MM-DD, YYYYMMDD, tuần ISO YYYY-Www(-D) / YYYYWww(D).
/// Làm theo cả chỗ lạ: dạng không gạch dài 10 byte bỏ qua hai byte cuối ('20201231ab' → 31/12/2020).
pub fn tu_iso(s: &str) -> Option<Ngay> {
    let b = s.as_bytes();
    let dai = b.len();
    if !matches!(dai, 7 | 8 | 10) {
        return None;
    }
    let at = |i: usize| b.get(i).copied().unwrap_or(0);
    let so = |p: &mut usize, n: usize| -> Option<i64> {
        let mut v = 0;
        for _ in 0..n {
            let c = at(*p);
            if !c.is_ascii_digit() {
                return None;
            }
            v = v * 10 + i64::from(c - b'0');
            *p += 1;
        }
        Some(v)
    };
    let mut p = 0;
    let nam = so(&mut p, 4)?;
    let gach = at(p) == b'-';
    if gach {
        p += 1;
    }
    if at(p) == b'W' {
        p += 1;
        let tuan = so(&mut p, 2)?;
        let thu = if p < dai {
            if gach {
                if at(p) != b'-' {
                    return None;
                }
                p += 1;
            }
            so(&mut p, 1)?
        } else {
            1
        };
        return tuan_iso(nam, tuan, thu);
    }
    let thang = so(&mut p, 2)?;
    if gach {
        if at(p) != b'-' {
            return None;
        }
        p += 1;
    }
    let ngay = so(&mut p, 2)?;
    Ngay::moi(nam, thang, ngay)
}

/// `iso_to_ymd` của CPython
fn tuan_iso(nam: i64, tuan: i64, thu: i64) -> Option<Ngay> {
    if !(1..=9999).contains(&nam) {
        return None;
    }
    let nam32 = i32::try_from(nam).ok()?;
    let mot_mot = NaiveDate::from_ymd_opt(nam32, 1, 1)?;
    let dau = i64::from(mot_mot.num_days_from_ce());
    let thu_dau = (dau + 6) % 7;
    if !(1..53).contains(&tuan) {
        let nhuan = nam % 4 == 0 && (nam % 100 != 0 || nam % 400 == 0);
        if !(tuan == 53 && (thu_dau == 3 || (thu_dau == 2 && nhuan))) {
            return None;
        }
    }
    if !(1..8).contains(&thu) {
        return None;
    }
    let mut thu_hai = dau - thu_dau;
    if thu_dau > 3 {
        thu_hai += 7;
    }
    let so_ngay = i32::try_from(thu_hai + (tuan - 1) * 7 + thu - 1).ok()?;
    let d = NaiveDate::from_num_days_from_ce_opt(so_ngay)?;
    Ngay::moi(i64::from(d.year()), i64::from(d.month()), i64::from(d.day()))
}

/// `_restore_dates`: D / J dạng chuỗi 'YYYY-MM-DD' (10 ký tự, ký tự thứ 5 là '-') → ngày
pub fn restore_dates(row: &mut Tu) {
    for k in ["D", "J"] {
        let moi = match row.lay(k).and_then(V::chu) {
            Some(s) if s.chars().count() == 10 && s.chars().nth(4) == Some('-') => tu_iso(s),
            _ => None,
        };
        if let Some(n) = moi {
            dat(row, k, n);
        }
    }
}

/// `openpyxl ILLEGAL_CHARACTERS_RE`: \x00-\x08, \x0b, \x0c, \x0e-\x1f
fn ky_tu_cam(c: char) -> bool {
    matches!(c, '\u{0}'..='\u{8}' | '\u{b}' | '\u{c}' | '\u{e}'..='\u{1f}')
}

/// `review.deep_clean`: bỏ ký tự điều khiển trong mọi chuỗi (giá trị của dict, phần tử danh sách)
pub fn sach_sau(v: &V) -> V {
    match v {
        V::Chu(s) if s.chars().any(ky_tu_cam) => V::Chu(s.chars().filter(|c| !ky_tu_cam(*c)).collect()),
        V::Ds(d) => V::Ds(d.iter().map(sach_sau).collect()),
        V::Bo(d) => V::Bo(d.iter().map(sach_sau).collect()),
        V::Tu(t) => V::Tu(Tu(t.0.iter().map(|(k, x)| (k.clone(), sach_sau(x))).collect())),
        V::Chung(x) => sach_sau(x),
        v => v.clone(),
    }
}

/// `Path(s).name`
pub fn ten_tep(p: &Path) -> String {
    cau_hinh::tep::ten(p)
}

/// `Path(ten).stem`
pub fn than(ten: &str) -> &str {
    cau_hinh::tep::than(ten)
}

/// `Path(ten).suffix`
pub fn duoi(ten: &str) -> &str {
    ten.get(than(ten).len()..).unwrap_or_default()
}

/// `str(Path)`
pub fn duong(p: &Path) -> String {
    cau_hinh::tep::chu(p)
}

/// So hai giá trị số nguyên kiểu Python (`int(chữ số) < x`): chữ số Unicode, có thể rất dài.
pub(crate) fn so_nguyen_nho_hon(chu_so: &str, x: &V) -> Kq<bool> {
    let so: String = chu_so
        .chars()
        .filter_map(py::gia_tri_so)
        .map(|d| char::from(b'0' + d as u8))
        .collect();
    let so = so.trim_start_matches('0');
    let Ok(n) = (if so.is_empty() { Ok(0) } else { so.parse::<i64>() }) else {
        return khong_chac("số quá lớn");
    };
    Ok(match x.that() {
        V::So(m) => n < *m,
        V::Dung(b) => n < i64::from(*b),
        #[allow(clippy::cast_precision_loss)]
        V::Thuc(f) if n.unsigned_abs() < 1 << 53 => (n as f64) < *f,
        _ => return khong_chac("so số với kiểu lạ"),
    })
}
