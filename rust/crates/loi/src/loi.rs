use std::fmt;

#[derive(Debug, Clone, PartialEq, Eq)]
pub enum Loi {
    /// ValueError của bản Python, cùng câu.
    GiaTri(String),
    /// Đầu vào ngoài phạm vi bản Rust làm trùng (số quá lớn, đường dẫn…): dùng bản Python. Không mang giá trị.
    KhongChac(&'static str),
}

pub type Kq<T> = Result<T, Loi>;

impl fmt::Display for Loi {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Loi::GiaTri(cau) => f.write_str(cau),
            Loi::KhongChac(vi_sao) => f.write_str(vi_sao),
        }
    }
}

impl std::error::Error for Loi {}

pub(crate) fn khong_chac<T>(vi_sao: &'static str) -> Kq<T> {
    Err(Loi::KhongChac(vi_sao))
}
