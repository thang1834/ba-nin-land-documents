//! Giá trị một ô như Python thấy (openpyxl / pandas trả) và các hàm chữ của script: `str()`, `text`, `chuan_so`, `_s`.

use loi::py;

/// Giá trị một ô / một phần tử của cột pandas.
///
/// `Thuc(NaN)` là NaN của pandas (ô trống đã đọc, ô lỗi) — Python không phân biệt `float('nan')` với `np.nan`. `NaT` là ô trống của cột
/// ngày (datetime64). Ngày giờ giữ dạng chữ ISO như `datetime.isoformat()` (có `T`), giờ như `time.isoformat()`.
#[derive(Debug, Clone, PartialEq)]
pub enum O {
    /// `None`
    Trong,
    Chu(String),
    Nguyen(i64),
    Thuc(f64),
    Bool(bool),
    /// `datetime` / `Timestamp`, chữ ISO có `T`
    Ngay(String),
    /// `time`, chữ ISO
    Gio(String),
    /// ô lỗi của Excel (`#N/A`…): openpyxl đọc là chữ, pandas đọc là NaN
    Loi(String),
    NaT,
}

impl O {
    pub fn chu(s: impl Into<String>) -> O {
        O::Chu(s.into())
    }

    /// `v is None or (isinstance(v, float) and pd.isna(v))`
    pub fn la_rong(&self) -> bool {
        matches!(self, O::Trong) || matches!(self, O::Thuc(x) if x.is_nan())
    }

    /// `pd.isna(v)` (None, NaN, NaT)
    pub fn la_na(&self) -> bool {
        self.la_rong() || matches!(self, O::NaT)
    }

    /// `v in (None, '')` — so bằng `==` của Python (0 khác '', False khác None).
    pub fn trong_hoac_rong(&self) -> bool {
        matches!(self, O::Trong) || matches!(self, O::Chu(s) if s.is_empty())
    }

    /// `str(v)`
    pub fn str_py(&self) -> String {
        match self {
            O::Trong => "None".to_string(),
            O::Chu(s) | O::Loi(s) | O::Gio(s) => s.clone(),
            O::Nguyen(n) => n.to_string(),
            O::Thuc(x) => py::repr(*x),
            O::Bool(b) => if *b { "True" } else { "False" }.to_string(),
            O::Ngay(s) => s.replacen('T', " ", 1),
            O::NaT => "NaT".to_string(),
        }
    }
}

/// `text(v)` của script: None / NaN → '', còn lại `str(v).strip()` bỏ đuôi ".0" khi phần trước là chữ số (`isdigit`, mọi bộ chữ số).
pub fn text(v: &O) -> String {
    if v.la_rong() {
        return String::new();
    }
    let s = v.str_py();
    let s = py::cat(&s);
    if let Some(dau) = s.strip_suffix(".0")
        && py::isdigit(dau)
    {
        return dau.to_string();
    }
    s.to_string()
}

/// `chuan_so(v)` = NFC của `text(v)`.
pub fn chuan_so(v: &O) -> String {
    py::nfc(&text(v)).into_owned()
}

/// `_s(v)`: None → '', còn lại NFC của `str(v)` rồi bỏ khoảng trắng hai đầu (NaN → "nan").
pub fn s(v: &O) -> String {
    if matches!(v, O::Trong) {
        return String::new();
    }
    py::cat(&py::nfc(&v.str_py())).to_string()
}

/// `config.nfc_o`: chuỗi → NFC + bỏ khoảng trắng hai đầu; kiểu khác giữ nguyên.
pub fn nfc_o(v: &O) -> O {
    match v {
        O::Chu(s) => O::Chu(loi::chu::nfc(s)),
        _ => v.clone(),
    }
}
