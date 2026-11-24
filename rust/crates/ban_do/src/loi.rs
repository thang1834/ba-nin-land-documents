//! Lỗi của phần tính bản đồ.

use std::fmt;

#[derive(Debug, Clone, PartialEq, Eq)]
pub enum Loi {
    /// Đầu vào ngoài phạm vi bản Rust chắc làm trùng (kiểu lạ trong JSON thô, tọa độ quá lớn…): dùng bản Python. Không mang giá trị.
    KhongChac(&'static str),
    /// File DXF hỏng: câu kèm số dòng, không mang nội dung.
    Dxf(String),
}

pub type Kq<T> = Result<T, Loi>;

impl fmt::Display for Loi {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Loi::KhongChac(c) => f.write_str(c),
            Loi::Dxf(c) => f.write_str(c),
        }
    }
}

impl std::error::Error for Loi {}

impl From<loi::Loi> for Loi {
    fn from(e: loi::Loi) -> Loi {
        match e {
            loi::Loi::KhongChac(c) => Loi::KhongChac(c),
            loi::Loi::GiaTri(_) => Loi::KhongChac("lõi báo lỗi giá trị"),
        }
    }
}

pub fn khong_chac<T>(vi_sao: &'static str) -> Kq<T> {
    Err(Loi::KhongChac(vi_sao))
}
