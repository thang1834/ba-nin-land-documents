//! Giá trị kiểu Python cho kết quả đọc giấy tờ: dict lồng nhau giữ thứ tự khóa như bản Python (JSON hồ sơ, dòng rà soát).

use std::borrow::Cow;
use std::sync::Arc;

use crate::loi::{Kq, khong_chac};
use crate::ngay::Ngay;
use crate::py;

#[derive(Debug, Clone, Default)]
pub enum V {
    #[default]
    Rong,
    Dung(bool),
    So(i64),
    Thuc(f64),
    Chu(String),
    Ngay(Ngay),
    Ds(Vec<V>),
    Bo(Vec<V>),
    Tu(Tu),
    /// Một đối tượng Python nằm ở nhiều chỗ của kết quả.
    Chung(Arc<V>),
}

/// dict khóa chuỗi.
#[derive(Debug, Clone, Default)]
pub struct Tu(pub Vec<(Cow<'static, str>, V)>);

/// `tu! { "raw" => x, … }`
macro_rules! tu {
    ($($k:expr => $v:expr),* $(,)?) => {
        $crate::gia::V::Tu($crate::gia::Tu(vec![$((std::borrow::Cow::Borrowed($k), $crate::gia::V::from($v))),*]))
    };
}
pub(crate) use tu;

impl From<bool> for V {
    fn from(x: bool) -> V {
        V::Dung(x)
    }
}
impl From<i64> for V {
    fn from(x: i64) -> V {
        V::So(x)
    }
}
impl From<f64> for V {
    fn from(x: f64) -> V {
        V::Thuc(x)
    }
}
impl From<&str> for V {
    fn from(x: &str) -> V {
        V::Chu(x.to_string())
    }
}
impl From<String> for V {
    fn from(x: String) -> V {
        V::Chu(x)
    }
}
impl From<Ngay> for V {
    fn from(x: Ngay) -> V {
        V::Ngay(x)
    }
}
impl From<Vec<V>> for V {
    fn from(x: Vec<V>) -> V {
        V::Ds(x)
    }
}
impl From<Vec<String>> for V {
    fn from(x: Vec<String>) -> V {
        V::Ds(x.into_iter().map(V::Chu).collect())
    }
}
impl<T: Into<V>> From<Option<T>> for V {
    fn from(x: Option<T>) -> V {
        x.map_or(V::Rong, Into::into)
    }
}

impl Tu {
    pub fn lay(&self, k: &str) -> Option<&V> {
        self.0.iter().find(|(x, _)| x == k).map(|(_, v)| v)
    }

    /// `d[k] = v`: khóa đã có giữ chỗ.
    pub fn dat(&mut self, k: &'static str, v: impl Into<V>) {
        let v = v.into();
        match self.0.iter_mut().find(|(x, _)| x == k) {
            Some((_, cu)) => *cu = v,
            None => self.0.push((Cow::Borrowed(k), v)),
        }
    }
}

impl V {
    /// Bỏ lớp dùng chung.
    pub fn that(&self) -> &V {
        match self {
            V::Chung(v) => v.that(),
            v => v,
        }
    }

    /// `bool(v)`
    pub fn co(&self) -> bool {
        match self.that() {
            V::Rong => false,
            V::Dung(b) => *b,
            V::So(n) => *n != 0,
            V::Thuc(x) => *x != 0.0,
            V::Chu(s) => !s.is_empty(),
            V::Ds(d) | V::Bo(d) => !d.is_empty(),
            V::Tu(t) => !t.0.is_empty(),
            V::Ngay(_) | V::Chung(_) => true,
        }
    }

    /// `v in ('', None)`
    pub fn trong(&self) -> bool {
        match self.that() {
            V::Rong => true,
            V::Chu(s) => s.is_empty(),
            _ => false,
        }
    }

    pub fn rong(&self) -> bool {
        matches!(self.that(), V::Rong)
    }

    /// `d.get(k)` (None của Python coi như thiếu); không phải dict → thiếu.
    pub fn lay(&self, k: &str) -> Option<&V> {
        match self.that() {
            V::Tu(t) => t.lay(k).filter(|v| !v.rong()),
            _ => None,
        }
    }

    /// `d.get(k)` dùng như bool.
    pub fn co_khoa(&self, k: &str) -> bool {
        self.lay(k).is_some_and(V::co)
    }

    /// `d[k]`
    pub fn o(&self, k: &str) -> Kq<&V> {
        match self.that() {
            V::Tu(t) => t.lay(k).map_or_else(|| khong_chac("thiếu khóa"), Ok),
            _ => khong_chac("không phải dict"),
        }
    }

    /// `d[k]['value']`
    pub fn gia_tri(&self, k: &str) -> Kq<&V> {
        self.o(k)?.o("value")
    }

    /// Chuỗi; kiểu khác → None.
    pub fn chu(&self) -> Option<&str> {
        match self.that() {
            V::Chu(s) => Some(s),
            _ => None,
        }
    }

    /// Chuỗi của `d.get(k) or ''`; kiểu khác chuỗi → KhongChac.
    pub fn chu_khoa(&self, k: &str) -> Kq<&str> {
        match self.lay(k) {
            None => Ok(""),
            Some(v) if v.trong() => Ok(""),
            Some(v) => v.chu().map_or_else(|| khong_chac("ô không phải chuỗi"), Ok),
        }
    }

    pub fn ds(&self) -> Kq<&[V]> {
        match self.that() {
            V::Ds(d) | V::Bo(d) => Ok(d),
            _ => khong_chac("không phải danh sách"),
        }
    }

    pub fn ngay(&self) -> Option<Ngay> {
        match self.that() {
            V::Ngay(n) => Some(*n),
            _ => None,
        }
    }

    pub fn dat(&mut self, k: &'static str, v: impl Into<V>) {
        if let V::Tu(t) = self {
            t.dat(k, v);
        }
    }

    /// `d[k]` để sửa tại chỗ.
    pub fn sua(&mut self, k: &str) -> Option<&mut V> {
        match self {
            V::Tu(t) => t.0.iter_mut().find(|(x, _)| x == k).map(|(_, v)| v),
            _ => None,
        }
    }

    /// `str(v)`; danh sách / dict → KhongChac.
    pub fn str(&self) -> Kq<String> {
        Ok(match self.that() {
            V::Rong => "None".to_string(),
            V::Dung(b) => if *b { "True" } else { "False" }.to_string(),
            V::So(n) => n.to_string(),
            V::Thuc(x) => py::repr(*x),
            V::Chu(s) => s.clone(),
            V::Ngay(n) => n.iso(),
            _ => return khong_chac("str của danh sách / dict"),
        })
    }

    /// `str(v or '')`
    pub fn str_hoac(&self) -> Kq<String> {
        if self.co() { self.str() } else { Ok(String::new()) }
    }

    /// `a == b` của Python với giá trị đơn (1 == 1.0); danh sách / dict → KhongChac.
    pub fn bang(&self, khac: &V) -> Kq<bool> {
        let so = |v: &V| match v {
            V::Dung(b) => Some(f64::from(u8::from(*b))),
            #[allow(clippy::cast_precision_loss)]
            V::So(n) if n.unsigned_abs() < 1 << 53 => Some(*n as f64),
            V::Thuc(x) => Some(*x),
            _ => None,
        };
        Ok(match (self.that(), khac.that()) {
            (V::Rong, V::Rong) => true,
            (V::Chu(a), V::Chu(b)) => a == b,
            (V::Ngay(a), V::Ngay(b)) => a == b,
            (V::Ds(_) | V::Bo(_) | V::Tu(_), _) | (_, V::Ds(_) | V::Bo(_) | V::Tu(_)) => return khong_chac("so danh sách / dict"),
            (V::So(a), V::So(b)) => a == b,
            (a @ (V::Dung(_) | V::So(_) | V::Thuc(_)), b @ (V::Dung(_) | V::So(_) | V::Thuc(_))) => match (so(a), so(b)) {
                (Some(x), Some(y)) => x == y,
                _ => return khong_chac("số quá lớn"),
            },
            _ => false,
        })
    }
}
