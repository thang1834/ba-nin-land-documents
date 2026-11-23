//! Cách đọc dict / ô kiểu Python dùng chung cho các file của `ui_core`.

use std::borrow::Cow;
use std::collections::{HashMap, HashSet};

use crate::gia::{Tu, V};
use crate::loi::{Kq, khong_chac};
use crate::ngay::Ngay;
use crate::py::{self, cat};
use crate::ui_core::gio::{Gio, tap};

/// dict của V; kiểu khác → KhongChac.
pub fn tu(v: &V) -> Kq<&Tu> {
    match v.that() {
        V::Tu(t) => Ok(t),
        _ => khong_chac("không phải dict"),
    }
}

/// `{}`
pub const TRONG: &Tu = &Tu(Vec::new());
/// `''`
pub const CHU_TRONG: &V = &V::Chu(String::new());

/// `v or {}`
pub fn tu_hoac(v: &V) -> Kq<&Tu> {
    if v.co() { tu(v) } else { Ok(TRONG) }
}

/// `v or []`
pub fn ds_hoac(v: &V) -> Kq<&[V]> {
    if v.co() { v.ds() } else { Ok(&[]) }
}

/// `d.get(k)`: thiếu khóa như None.
pub fn get<'a>(d: &'a Tu, k: &str) -> &'a V {
    d.lay(k).unwrap_or(&V::Rong)
}

/// `d.get(k, '')`
pub fn get_chu(d: &Tu, k: &str) -> V {
    d.lay(k).cloned().unwrap_or_else(|| V::from(""))
}

/// `d[k]`; thiếu khóa (KeyError) → KhongChac. None là giá trị.
pub fn o<'a>(d: &'a Tu, k: &str) -> Kq<&'a V> {
    d.lay(k).map_or_else(|| khong_chac("thiếu khóa"), Ok)
}

/// `d[k]` là chuỗi.
pub fn o_chu<'a>(d: &'a Tu, k: &str) -> Kq<&'a str> {
    chi_chu(o(d, k)?)
}

/// Chuỗi; kiểu khác → KhongChac.
pub fn chi_chu(v: &V) -> Kq<&str> {
    v.chu().map_or_else(|| khong_chac("không phải chuỗi"), Ok)
}

/// `str(d.get(k) or '')`
pub fn chu(d: &Tu, k: &str) -> Kq<String> {
    get(d, k).str_hoac()
}

/// `'' if v is None else str(v)`
pub fn chu_none(v: &V) -> Kq<String> {
    if v.rong() { Ok(String::new()) } else { v.str() }
}

/// `unicodedata.normalize('NFC', str(v or '')).strip()`
pub fn nfc_hoac(v: &V) -> Kq<String> {
    Ok(cat(&py::nfc(&v.str_hoac()?)).to_string())
}

/// `'' if v is None else unicodedata.normalize('NFC', str(v)).strip()` (cũng là `config.nfc`)
pub fn nfc_none(v: &V) -> Kq<String> {
    Ok(cat(&py::nfc(&chu_none(v)?)).to_string())
}

/// `a or b`
pub fn hoac<'a>(a: &'a V, b: &'a V) -> &'a V {
    if a.co() { a } else { b }
}

/// `v or ''`
pub fn hoac_chu(v: &V) -> V {
    if v.co() { v.clone() } else { V::from("") }
}

/// date (kể cả datetime).
pub fn la_ngay(v: &V) -> Kq<Option<Ngay>> {
    match v.ngay() {
        Some(n) => Ok(Some(n)),
        None => Ok(Gio::tu_v(v)?.map(|g| g.ngay)),
    }
}

/// int / float, không tính bool.
#[allow(clippy::cast_precision_loss)]
pub fn so(v: &V) -> Option<f64> {
    match v.that() {
        V::So(n) => Some(*n as f64),
        V::Thuc(x) => Some(*x),
        _ => None,
    }
}

/// int; kiểu khác → KhongChac.
pub fn nguyen(v: &V) -> Kq<i64> {
    match v.that() {
        V::So(n) => Ok(*n),
        _ => khong_chac("không phải số nguyên"),
    }
}

/// `v or 0` của số nguyên.
pub fn nguyen_hoac(v: &V) -> Kq<i64> {
    if v.co() { nguyen(v) } else { Ok(0) }
}

/// `a + b` của hai số nguyên Python: tràn i64 → KhongChac (int của Python không tràn; bản dựng release không kiểm tràn).
pub fn cong_so(a: i64, b: i64) -> Kq<i64> {
    a.checked_add(b).map_or_else(|| khong_chac("tràn số nguyên"), Ok)
}

/// `int(s)` với chuỗi `isdigit`; số mũ, số quá dài → KhongChac.
pub fn int_chu(s: &str) -> Kq<i64> {
    py::so_nguyen(s).map_or_else(|| khong_chac("số quá dài hay số mũ"), Ok)
}

pub fn so_dem(n: usize) -> V {
    V::So(i64::try_from(n).unwrap_or(i64::MAX))
}

/// `d[k] = v`: khóa đã có giữ chỗ. Dict vài chục khóa; nhiều hơn thì [`Dict`].
pub fn dat(d: &mut Tu, k: &str, v: impl Into<V>) {
    let v = v.into();
    match d.0.iter_mut().find(|(x, _)| x == k) {
        Some((_, cu)) => *cu = v,
        None => d.0.push((Cow::Owned(k.to_string()), v)),
    }
}

/// `v in ds`, so như Python.
pub fn trong_ds(v: &V, ds: &[V]) -> Kq<bool> {
    for x in ds {
        if v.bang(x)? {
            return Ok(true);
        }
    }
    Ok(false)
}

/// Các chuỗi của danh sách / set; phần tử kiểu khác → KhongChac.
pub fn cac_chu(v: &V) -> Kq<Vec<&str>> {
    tap(v)?.iter().map(chi_chu).collect()
}

pub fn ds_chu<S: Into<String>>(ds: impl IntoIterator<Item = S>) -> V {
    V::Ds(ds.into_iter().map(|s| V::Chu(s.into())).collect())
}

/// Bỏ trùng, giữ thứ tự gặp (`list(dict.fromkeys(ds))`).
pub fn bo_trung<'a>(ds: impl IntoIterator<Item = &'a str>) -> Vec<&'a str> {
    let mut co = HashSet::new();
    ds.into_iter().filter(|x| co.insert(*x)).collect()
}

/// Bảng tra một dict lớn.
pub fn muc_luc(d: &Tu) -> HashMap<&str, &V> {
    d.0.iter().map(|(k, v)| (k.as_ref(), v)).collect()
}

/// `n` ký tự đầu (`s[:n]`).
pub fn dau(s: &str, n: usize) -> &str {
    s.char_indices().nth(n).map_or(s, |(i, _)| s.get(..i).unwrap_or(s))
}

/// `f'{x:.10g}'`
pub fn g10(x: f64) -> String {
    py::dang_g_n(x, 10)
}

/// dict đang dựng: giữ thứ tự chèn, khóa đã có giữ chỗ.
pub struct Dict<T> {
    pub ds: Vec<(String, T)>,
    vt: HashMap<String, usize>,
}

impl<T> Default for Dict<T> {
    fn default() -> Self {
        Dict {
            ds: Vec::new(),
            vt: HashMap::new(),
        }
    }
}

impl<T> Dict<T> {
    pub fn co(&self, k: &str) -> bool {
        self.vt.contains_key(k)
    }

    pub fn lay(&self, k: &str) -> Option<&T> {
        self.ds.get(*self.vt.get(k)?).map(|x| &x.1)
    }

    pub fn dat(&mut self, k: &str, v: T) {
        match self.vt.get(k).and_then(|&i| self.ds.get_mut(i)) {
            Some(o) => o.1 = v,
            None => {
                self.vt.insert(k.to_string(), self.ds.len());
                self.ds.push((k.to_string(), v));
            }
        }
    }

    /// `d.setdefault(k, v())`
    pub fn mac_dinh(&mut self, k: &str, v: impl FnOnce() -> T) -> &mut T {
        let n = self.ds.len();
        let i = *self.vt.entry(k.to_string()).or_insert(n);
        if i == n {
            self.ds.push((k.to_string(), v()));
        }
        &mut self.ds[i].1
    }
}

impl Dict<V> {
    pub fn v(self) -> V {
        V::Tu(Tu(self.ds.into_iter().map(|(k, v)| (Cow::Owned(k), v)).collect()))
    }
}
