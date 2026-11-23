//! Sổ sách xlsx của các bước, cùng kết quả từng ô và cùng câu lỗi với bản Python:
//!
//! - [`ra_soat`]: bảng rà soát `ra_soat*.xlsx` (scripts/ocr/review.py): đọc, tạo, sửa ô, thêm dòng tay, xóa dòng, nối dòng Bước 4.
//! - [`ban_giao`]: ghi sổ bàn giao (scripts/ban_giao.py `noi_dung`, `_ghi`); phần đọc ở `cau_hinh::ban_giao`.
//! - [`quy_chu`]: nhật ký quy chủ và áp vào PHAN_LOAI_DAT.xlsx (scripts/quy_chu.py); luồng ghi nền vẫn ở bản Python.
//! - [`chia`]: chia bảng rà soát thành ZIP, đọc tab ẩn `_CHIA` (ui/core/chia_gop_ra_soat.py); so ba chiều làm ở nơi khác, kết quả là tham số.
//!
//! Khóa trong tiến trình (`_KHOA_GHI`, `_KHOA_NK`, `_KHOA_FILE` của bản Python) là việc của nơi gọi. File đang mở trong Excel: lỗi
//! [`Loi::Py`] mang `cau_hinh::Loi::Tep` (PermissionError như Python), nơi gọi in câu của mình như bản Python.

pub mod ban_giao;
pub mod chia;
mod gia;
pub mod quy_chu;
pub mod ra_soat;
pub mod tep;

use std::fmt;
use std::path::Path;

pub use gia::{bang, gia_tri_o};

#[derive(Debug)]
pub enum Loi {
    /// Ngoại lệ của bản Python: loại + đúng câu.
    Py(cau_hinh::Loi),
    /// Đầu vào / file ngoài phạm vi bản Rust làm trùng: dùng bản Python. Câu không mang giá trị ô.
    KhongChac(String),
}

pub type Kq<T> = Result<T, Loi>;

impl fmt::Display for Loi {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Loi::Py(e) => e.fmt(f),
            Loi::KhongChac(s) => f.write_str(s),
        }
    }
}

impl std::error::Error for Loi {}

impl From<cau_hinh::Loi> for Loi {
    fn from(e: cau_hinh::Loi) -> Self {
        Loi::Py(e)
    }
}

impl From<xlsx::Loi> for Loi {
    fn from(e: xlsx::Loi) -> Self {
        Loi::KhongChac(e.0)
    }
}

impl From<loi::Loi> for Loi {
    fn from(e: loi::Loi) -> Self {
        Loi::KhongChac(match e {
            loi::Loi::KhongChac(s) => s.to_string(),
            // câu ValueError của lõi có thể mang giá trị ô
            loi::Loi::GiaTri(_) => "giá trị không đọc được".to_string(),
        })
    }
}

impl Loi {
    /// PermissionError: file đang mở trong Excel (hay bị chương trình khác giữ).
    pub fn dang_mo(&self) -> bool {
        matches!(self, Loi::Py(e) if e.ten() == "PermissionError")
    }
}

pub(crate) fn khong_chac<T>(cau: &str) -> Kq<T> {
    Err(Loi::KhongChac(cau.to_string()))
}

/// ValueError
pub(crate) fn gia_tri_loi<T>(cau: String) -> Kq<T> {
    Err(Loi::Py(cau_hinh::Loi::GiaTri(cau)))
}

/// KeyError (câu chưa bọc nháy: `str(KeyError(x))` của Python thêm nháy)
pub(crate) fn khoa_loi<T>(cau: String) -> Kq<T> {
    Err(Loi::Py(cau_hinh::Loi::Khac("KeyError", cau)))
}

/// `.map_err(loi_tep(path))`: OSError của một file.
pub(crate) fn loi_tep(p: &Path) -> impl FnOnce(std::io::Error) -> Loi + use<> {
    let p = p.to_path_buf();
    |e| Loi::Py(cau_hinh::Loi::Tep(p, e))
}

/// `path.name`
pub(crate) fn ten(p: &Path) -> String {
    cau_hinh::tep::ten(p)
}
