use std::fmt;

/// Lỗi như bản Python ném ra. Câu lỗi là đúng câu của script (có tên cột / tên file như script in), không thêm giá trị ô.
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum Loi {
    /// `SystemExit(câu)`: script in câu ra stderr, thoát mã 1.
    Thoat(String),
    /// `KeyError(câu)`; `str(e)` của Python là `repr` của câu — [`Loi::cau_py`].
    KeyError(String),
    /// `OldRegisterStructure` (ValueError) của `danh_dau_da_thu`.
    CauTrucCu(String),
    /// Đầu vào ngoài phạm vi bản Rust làm trùng: dùng bản Python. Không mang giá trị.
    KhongChac(&'static str),
}

pub type Kq<T> = Result<T, Loi>;

impl Loi {
    /// `f'{type(e).__name__}: {e}'` như Bước 5 in khi không cập nhật được sổ.
    pub fn cau_py(&self) -> String {
        match self {
            Loi::Thoat(c) => c.clone(),
            Loi::KeyError(c) => format!("KeyError: {}", loi::py::repr_ds(&[c]).trim_start_matches('[').trim_end_matches(']')),
            Loi::CauTrucCu(c) => format!("OldRegisterStructure: {c}"),
            Loi::KhongChac(c) => (*c).to_string(),
        }
    }
}

impl fmt::Display for Loi {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Loi::Thoat(c) | Loi::KeyError(c) | Loi::CauTrucCu(c) => f.write_str(c),
            Loi::KhongChac(c) => f.write_str(c),
        }
    }
}

impl std::error::Error for Loi {}

pub(crate) fn khong_chac<T>(vi_sao: &'static str) -> Kq<T> {
    Err(Loi::KhongChac(vi_sao))
}
