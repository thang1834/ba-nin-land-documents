//! Báo cáo Bước 5: điền dòng người–thửa vào mẫu Excel (BIEU 01, "Chưa đạt chuẩn", DoiChieu) và kiểm bản đã tính lại. Bản Rust của
//! `scripts/ocr/excel_report.py`, cùng đầu vào, cùng kết quả từng ô; quy tắc nghiệp vụ đọc ở docstring file Python đó. Phần mở LibreOffice
//! để tính lại nằm ở `xlsx::excel_io`.

mod doi_chieu;
mod ghi;
mod kiem;
mod mau;

use std::fmt;

pub use ghi::{ThongKe, ThongTin, ghi};
pub use kiem::kiem_tinh_lai;
pub use mau::{Mau, kiem_mau};

pub const SHEET_DATA: &str = "BIEU 01";
pub const SHEET_DOI_CHIEU: &str = "DoiChieu";
pub const SHEET_CACH_NHAP: &str = "CachNhap";
pub const SHEET_TRANG_THAI: &str = "TrangThaiXacThucSoGiayTo";
pub const SHEET_CHUA_DAT: &str = "Chưa đạt chuẩn";
/// Dòng dữ liệu đầu tiên của BIEU 01.
pub const DONG_DAU: u32 = 5;
/// Cột công thức của mẫu: không gõ đè.
pub const COT_CONG_THUC: [&str; 14] = ["Y", "AC", "AD", "AH", "AI", "AM", "AN", "AX", "BA", "BC", "BD", "BG", "BI", "BJ"];
/// Công thức chỉ giữ khi I là CCCD 12 số.
pub const COT_CCCD: [&str; 2] = ["BC", "BD"];

#[derive(Debug)]
pub enum Loi {
    /// Mẫu không đạt cổng kiểm.
    Mau(Vec<String>),
    /// Đầu vào ngoài phạm vi bản Rust làm trùng, hay file hỏng: dùng bản Python. Câu không mang giá trị ô.
    KhongChac(String),
}

pub type Kq<T> = Result<T, Loi>;

impl fmt::Display for Loi {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Loi::Mau(ds) => write!(f, "Mẫu không đạt cổng kiểm:\n  - {}", ds.join("\n  - ")),
            Loi::KhongChac(s) => f.write_str(s),
        }
    }
}

impl std::error::Error for Loi {}

impl From<xlsx::Loi> for Loi {
    fn from(e: xlsx::Loi) -> Self {
        Loi::KhongChac(e.0)
    }
}

impl From<loi::Loi> for Loi {
    fn from(e: loi::Loi) -> Self {
        Loi::KhongChac(match e {
            loi::Loi::KhongChac(s) => s.to_string(),
            // câu ValueError có thể mang giá trị ô
            loi::Loi::GiaTri(_) => "giá trị không đọc được".to_string(),
        })
    }
}

fn khong_chac<T>(cau: &str) -> Kq<T> {
    Err(Loi::KhongChac(cau.to_string()))
}

/// `list(dict.fromkeys(ds))`
fn noi_khac(ds: impl IntoIterator<Item = String>) -> Vec<String> {
    let mut ra: Vec<String> = Vec::new();
    for s in ds {
        if !ra.contains(&s) {
            ra.push(s);
        }
    }
    ra
}
