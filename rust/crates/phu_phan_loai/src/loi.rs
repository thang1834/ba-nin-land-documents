use std::fmt;

/// Lỗi kèm câu nói rõ chỗ hỏng. Không mang giá trị ô (họ tên, CCCD): câu này vào nhật ký máy chủ.
#[derive(Debug)]
pub struct Loi(pub String);

pub type Kq<T> = Result<T, Loi>;

impl fmt::Display for Loi {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.write_str(&self.0)
    }
}

impl std::error::Error for Loi {}

macro_rules! tu_loi {
    ($($kieu:ty => $ten:literal),* $(,)?) => {
        $(impl From<$kieu> for Loi {
            fn from(e: $kieu) -> Self {
                Loi(format!("{}: {e}", $ten))
            }
        })*
    };
}

tu_loi! {
    std::io::Error => "đọc / ghi",
    zip::result::ZipError => "gói xlsx",
    quick_xml::Error => "XML",
    quick_xml::events::attributes::AttrError => "thuộc tính XML",
    std::string::FromUtf8Error => "XML không phải UTF-8",
    serde_json::Error => "JSON quy chủ",
}

/// `Err` với câu đã định dạng.
pub fn loi<T>(cau: impl Into<String>) -> Kq<T> {
    Err(Loi(cau.into()))
}
