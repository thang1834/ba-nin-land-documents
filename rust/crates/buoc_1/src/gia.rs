//! Giá trị ô và giá trị Python trong bảng kiểu pandas: `str()`, `repr()`, `bool()`, `pd.isna`, `==` như Python.

use loi::{Kq, Loi};

use crate::j::J;

/// `datetime.datetime` không múi giờ (openpyxl trả cho ô số có định dạng ngày).
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct NgayGio {
    pub nam: i32,
    pub thang: u32,
    pub ngay: u32,
    pub gio: u32,
    pub phut: u32,
    pub giay: u32,
    pub micro: u32,
}

/// `datetime.time`
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct Gio {
    pub gio: u32,
    pub phut: u32,
    pub giay: u32,
    pub micro: u32,
}

fn so(s: &str) -> Option<u32> {
    if s.is_empty() || !s.bytes().all(|b| b.is_ascii_digit()) {
        return None;
    }
    s.parse().ok()
}

impl Gio {
    /// "HH:MM:SS[.ffffff]" (`time.isoformat()`)
    pub fn doc(s: &str) -> Option<Gio> {
        let (chinh, le) = match s.split_once('.') {
            Some((a, b)) if b.len() == 6 => (a, so(b)?),
            Some(_) => return None,
            None => (s, 0),
        };
        let p: Vec<&str> = chinh.split(':').collect();
        let [h, m, g] = p.as_slice() else { return None };
        let g = Gio {
            gio: so(h)?,
            phut: so(m)?,
            giay: so(g)?,
            micro: le,
        };
        (g.gio < 24 && g.phut < 60 && g.giay < 60).then_some(g)
    }

    fn iso(&self) -> String {
        let mut s = format!("{:02}:{:02}:{:02}", self.gio, self.phut, self.giay);
        if self.micro != 0 {
            s += &format!(".{:06}", self.micro);
        }
        s
    }

    /// `repr(time)`: datetime.time(1, 2[, 3[, 4]])
    fn repr(&self) -> String {
        let mut s = format!("datetime.time({}, {}", self.gio, self.phut);
        if self.giay != 0 || self.micro != 0 {
            s += &format!(", {}", self.giay);
        }
        if self.micro != 0 {
            s += &format!(", {}", self.micro);
        }
        s.push(')');
        s
    }
}

impl NgayGio {
    /// "YYYY-MM-DDTHH:MM:SS[.ffffff]" (`datetime.isoformat()`)
    pub fn doc(s: &str) -> Option<NgayGio> {
        let (ngay, gio) = s.split_once('T')?;
        let p: Vec<&str> = ngay.split('-').collect();
        let [y, m, d] = p.as_slice() else { return None };
        if y.len() != 4 || m.len() != 2 || d.len() != 2 {
            return None;
        }
        let g = Gio::doc(gio)?;
        let nam = i32::try_from(so(y)?).ok()?;
        let (thang, ngay) = (so(m)?, so(d)?);
        let nhuan = (nam % 4 == 0 && nam % 100 != 0) || nam % 400 == 0;
        let toi_da = match thang {
            1 | 3 | 5 | 7 | 8 | 10 | 12 => 31,
            4 | 6 | 9 | 11 => 30,
            2 if nhuan => 29,
            2 => 28,
            _ => return None,
        };
        if nam < 1 || ngay < 1 || ngay > toi_da {
            return None;
        }
        Some(NgayGio {
            nam,
            thang,
            ngay,
            gio: g.gio,
            phut: g.phut,
            giay: g.giay,
            micro: g.micro,
        })
    }

    fn gio(&self) -> Gio {
        Gio {
            gio: self.gio,
            phut: self.phut,
            giay: self.giay,
            micro: self.micro,
        }
    }

    pub fn iso(&self) -> String {
        format!("{:04}-{:02}-{:02}T{}", self.nam, self.thang, self.ngay, self.gio().iso())
    }

    /// `str(datetime)` = `str(Timestamp)`
    fn str(&self) -> String {
        format!("{:04}-{:02}-{:02} {}", self.nam, self.thang, self.ngay, self.gio().iso())
    }

    /// `repr(datetime.datetime)`
    fn repr_dt(&self) -> String {
        let mut s = format!(
            "datetime.datetime({}, {}, {}, {}, {}",
            self.nam, self.thang, self.ngay, self.gio, self.phut
        );
        if self.giay != 0 || self.micro != 0 {
            s += &format!(", {}", self.giay);
        }
        if self.micro != 0 {
            s += &format!(", {}", self.micro);
        }
        s.push(')');
        s
    }
}

/// Giá trị một ô như openpyxl trả (đọc, `data_only`) và như ghi vào sổ. Chuỗi rỗng là ô có giá trị '' (pandas ghi ô thiếu như vậy).
#[derive(Debug, Clone, PartialEq)]
pub enum O {
    Trong,
    Chu(String),
    Nguyen(i64),
    Thuc(f64),
    Dung(bool),
    Ngay(NgayGio),
    Gio(Gio),
}

impl O {
    /// Đọc từ JSON ca: null, chuỗi, số, đúng / sai, {"$gio": iso} (datetime), {"$thoi": iso} (time).
    pub fn tu_j(j: &J) -> Kq<O> {
        Ok(match j {
            J::Null => O::Trong,
            J::Str(s) => O::Chu(s.clone()),
            J::Int(n) => O::Nguyen(*n),
            J::Float(x) if x.is_finite() => O::Thuc(*x),
            J::Bool(b) => O::Dung(*b),
            J::Dict(_) => {
                if let Some(s) = j.lay("$gio").and_then(J::chu) {
                    O::Ngay(NgayGio::doc(s).ok_or(Loi::KhongChac("ngày giờ không đọc được"))?)
                } else if let Some(s) = j.lay("$thoi").and_then(J::chu) {
                    O::Gio(Gio::doc(s).ok_or(Loi::KhongChac("giờ không đọc được"))?)
                } else {
                    return Err(Loi::KhongChac("giá trị ô lạ"));
                }
            }
            _ => return Err(Loi::KhongChac("giá trị ô lạ")),
        })
    }

    pub fn j(&self) -> J {
        match self {
            O::Trong => J::Null,
            O::Chu(s) => J::Str(s.clone()),
            O::Nguyen(n) => J::Int(*n),
            O::Thuc(x) => J::Float(*x),
            O::Dung(b) => J::Bool(*b),
            O::Ngay(d) => J::Dict(vec![("$gio".to_string(), J::Str(d.iso()))]),
            O::Gio(g) => J::Dict(vec![("$thoi".to_string(), J::Str(g.iso()))]),
        }
    }

    /// `str(v)` (None → 'None')
    pub fn str(&self) -> String {
        P::tu_o(self).str()
    }

    /// `v == chuỗi` của Python
    pub fn la(&self, s: &str) -> bool {
        matches!(self, O::Chu(x) if x == s)
    }

    /// Số của `==` giữa số Python (bool là 0 / 1): (phần nguyên chính xác, hoặc số thực)
    fn so(&self) -> Option<Result<i128, f64>> {
        match self {
            O::Nguyen(n) => Some(Ok(i128::from(*n))),
            O::Dung(b) => Some(Ok(i128::from(*b))),
            O::Thuc(x) => Some(Err(*x)),
            _ => None,
        }
    }

    /// `a == b` của Python (1 == 1.0 == True; khác kiểu → False)
    pub fn bang(&self, khac: &O) -> bool {
        match (self, khac) {
            (O::Trong, O::Trong) => true,
            (O::Chu(a), O::Chu(b)) => a == b,
            (O::Ngay(a), O::Ngay(b)) => a == b,
            (O::Gio(a), O::Gio(b)) => a == b,
            _ => match (self.so(), khac.so()) {
                (Some(Ok(a)), Some(Ok(b))) => a == b,
                (Some(Err(a)), Some(Err(b))) => a == b,
                (Some(Ok(n)), Some(Err(x))) | (Some(Err(x)), Some(Ok(n))) => nguyen_bang_thuc(n, x),
                _ => false,
            },
        }
    }
}

/// int == float của Python: so chính xác
fn nguyen_bang_thuc(n: i128, x: f64) -> bool {
    if !x.is_finite() || x.fract() != 0.0 || x.abs() >= 1.8e19 {
        return false;
    }
    #[allow(clippy::cast_possible_truncation)] // đã kiểm là số nguyên, |x| < 2^64
    let m = x as i128;
    m == n
}

/// Giá trị Python trong bảng pandas. `Np*` là vô hướng numpy (`df.loc[nhãn]` trên cột số), repr khác vô hướng Python.
#[derive(Debug, Clone, PartialEq)]
pub enum P {
    None,
    /// float('nan') — ô thiếu của cột số / cột chuỗi
    Nan,
    NaT,
    Chu(String),
    Nguyen(i64),
    Thuc(f64),
    Dung(bool),
    /// pandas.Timestamp (cột datetime64)
    Ts(NgayGio),
    /// datetime.datetime (cột object)
    Dt(NgayGio),
    Gio(Gio),
    NpNguyen(i64),
    NpThuc(f64),
    NpDung(bool),
}

impl P {
    pub fn tu_o(o: &O) -> P {
        match o {
            O::Trong => P::None,
            O::Chu(s) => P::Chu(s.clone()),
            O::Nguyen(n) => P::Nguyen(*n),
            O::Thuc(x) => P::Thuc(*x),
            O::Dung(b) => P::Dung(*b),
            O::Ngay(d) => P::Dt(*d),
            O::Gio(g) => P::Gio(*g),
        }
    }

    pub fn chu(s: &str) -> P {
        P::Chu(s.to_string())
    }

    /// Bỏ lớp numpy (giá trị Python cùng nghĩa)
    pub fn py(&self) -> P {
        match self {
            P::NpNguyen(n) => P::Nguyen(*n),
            P::NpThuc(x) if x.is_nan() => P::Nan,
            P::NpThuc(x) => P::Thuc(*x),
            P::NpDung(b) => P::Dung(*b),
            x => x.clone(),
        }
    }

    /// `pd.isna(v)`
    pub fn la_na(&self) -> bool {
        match self {
            P::None | P::Nan | P::NaT => true,
            P::NpThuc(x) | P::Thuc(x) => x.is_nan(),
            _ => false,
        }
    }

    /// `v is None or (isinstance(v, float) and pd.isna(v))` (np.float64 là float)
    pub fn rong_hay_nan(&self) -> bool {
        matches!(self, P::None | P::Nan) || matches!(self, P::NpThuc(x) | P::Thuc(x) if x.is_nan())
    }

    /// `bool(v)`
    pub fn dung(&self) -> bool {
        match self {
            P::None => false,
            P::Chu(s) => !s.is_empty(),
            P::Nguyen(n) | P::NpNguyen(n) => *n != 0,
            P::Thuc(x) | P::NpThuc(x) => *x != 0.0, // nan → True
            P::Dung(b) | P::NpDung(b) => *b,
            P::Nan | P::NaT | P::Ts(_) | P::Dt(_) | P::Gio(_) => true,
        }
    }

    /// `str(v)`
    pub fn str(&self) -> String {
        match self {
            P::None => "None".into(),
            P::Nan => "nan".into(),
            P::NaT => "NaT".into(),
            P::Chu(s) => s.clone(),
            P::Nguyen(n) | P::NpNguyen(n) => n.to_string(),
            P::Thuc(x) | P::NpThuc(x) => loi::py::repr(*x),
            P::Dung(b) | P::NpDung(b) => if *b { "True" } else { "False" }.into(),
            P::Ts(d) | P::Dt(d) => d.str(),
            P::Gio(g) => g.iso(),
        }
    }

    /// `repr(v)`
    pub fn repr(&self) -> String {
        match self {
            P::Chu(s) => repr_chu(s),
            P::Ts(d) => format!("Timestamp('{}')", d.str()),
            P::Dt(d) => d.repr_dt(),
            P::Gio(g) => g.repr(),
            P::NpNguyen(n) => format!("np.int64({n})"),
            P::NpThuc(x) => format!("np.float64({})", loi::py::repr(*x)),
            P::NpDung(b) => if *b { "np.True_" } else { "np.False_" }.into(),
            x => x.str(),
        }
    }

    /// `str(v or '')`
    pub fn str_hoac_rong(&self) -> String {
        if self.dung() { self.str() } else { String::new() }
    }
}

/// `repr(chuỗi)` — dùng `repr_ds` của crate loi (một phần tử) cho khỏi viết lại luật thoát ký tự.
pub fn repr_chu(s: &str) -> String {
    let ds = loi::py::repr_ds(&[s]);
    ds.strip_prefix('[').and_then(|x| x.strip_suffix(']')).unwrap_or(&ds).to_string()
}

/// `repr(list chuỗi)`
pub fn repr_ds(ds: &[String]) -> String {
    loi::py::repr_ds(ds)
}

#[cfg(test)]
mod test {
    use super::*;

    #[test]
    fn repr_nhu_python() {
        let d = NgayGio::doc("2024-01-02T03:04:00").unwrap();
        assert_eq!(P::Dt(d).repr(), "datetime.datetime(2024, 1, 2, 3, 4)");
        assert_eq!(P::Ts(d).repr(), "Timestamp('2024-01-02 03:04:00')");
        let d = NgayGio::doc("2023-01-02T00:00:00.123000").unwrap();
        assert_eq!(P::Dt(d).repr(), "datetime.datetime(2023, 1, 2, 0, 0, 0, 123000)");
        assert_eq!(P::Dt(d).str(), "2023-01-02 00:00:00.123000");
        assert_eq!(P::Gio(Gio::doc("10:20:00").unwrap()).repr(), "datetime.time(10, 20)");
        assert_eq!(P::NpThuc(120.5).repr(), "np.float64(120.5)");
        assert_eq!(P::NpThuc(f64::NAN).repr(), "np.float64(nan)");
        assert_eq!(P::NpDung(true).repr(), "np.True_");
        assert_eq!(P::chu("it's").repr(), "\"it's\"");
        assert_eq!(P::chu("a\nb'\"").repr(), "'a\\nb\\'\"'");
        assert!(NgayGio::doc("2023-02-29T00:00:00").is_none());
    }

    #[test]
    fn bang_va_dung_nhu_python() {
        assert!(O::Nguyen(1).bang(&O::Thuc(1.0)) && O::Dung(true).bang(&O::Nguyen(1)));
        assert!(!O::Nguyen(9_007_199_254_740_993).bang(&O::Thuc(9_007_199_254_740_992.0)));
        assert!(!O::Chu("1".into()).bang(&O::Nguyen(1)));
        assert!(P::Nan.dung() && P::NaT.dung() && !P::Thuc(-0.0).dung() && !P::chu("").dung());
        assert_eq!(P::Nan.str_hoac_rong(), "nan");
        assert_eq!(P::None.str_hoac_rong(), "");
    }
}
