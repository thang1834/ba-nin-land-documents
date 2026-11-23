//! Sửa thẳng file Word (gói zip + cây XML), không dựng mô hình trung gian: phần không đụng tới giữ nguyên từng byte.
//!
//! Mọi hàm cùng kết quả với hàm python-docx 1.2 tương ứng (chữ của run / đoạn, thay chữ, thêm đoạn / bảng / ảnh, thứ tự phần tử…). Chỗ
//! nào không chắc trùng — file hỏng, tiền tố XML lạ, ảnh không phải PNG / JPEG… — trả [`loi::Loi::KhongChac`] để người gọi dùng bản Python.

pub mod anh;
pub mod bang;
pub mod chu;
pub mod goi;
mod tai_lieu;
pub mod xml;

pub use loi::{Kq, Loi};
pub use tai_lieu::{TaiLieu, do_dai, vi_tri_con};

pub fn khong_chac<T>(vi_sao: &'static str) -> Kq<T> {
    Err(Loi::KhongChac(vi_sao))
}

/// `Length.twips` của python-docx: EMU → twip, nửa về số chẵn.
#[allow(clippy::cast_possible_truncation, clippy::cast_precision_loss)]
pub fn twip(emu: i64) -> i64 {
    (emu as f64 / 635.0).round_ties_even() as i64
}

/// `Mm(x)` của python-docx: EMU nguyên.
#[allow(clippy::cast_possible_truncation)]
pub fn mm(x: f64) -> i64 {
    (x * 36000.0) as i64
}

/// `Pt(x)` của python-docx.
#[allow(clippy::cast_possible_truncation)]
pub fn pt(x: f64) -> i64 {
    (x * 12700.0) as i64
}
