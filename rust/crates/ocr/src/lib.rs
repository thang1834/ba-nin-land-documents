//! RapidOCR bằng Rust (GĐ5 của docs/ke-hoach-rust.md): `toa_do.khung_dong` — phát hiện dòng, xoay dòng, nhận chữ — với đúng mô hình
//! và tham số của `scripts/ocr/toa_do.py` (gói rapidocr 3.10), viết lại số học Pillow / OpenCV để mô hình nhận cùng điểm ảnh (thử
//! nghiệm `rust/thu-nghiem/ocr`: 34 trang thật trùng 998/998 dòng trên CPU).
//!
//! onnxruntime nạp động từ đường dẫn tuyệt đối (`CauHinh::ort`, tính năng `load-dynamic` của `ort`): không tải gì lúc dựng, không dựng
//! mã C; dùng chính `onnxruntime.dll` / `libonnxruntime.so` và mô hình của gói Python đang cài. Nạp động cần glibc: không chạy được
//! trong nhị phân musl tĩnh, nên crate này không nằm trong `default-members` (máy chủ Oracle dùng qua module Python `banin_loi`, dựng
//! đích gnu).

pub mod anh;
pub mod hinh;
pub mod ma_bia;
pub mod ocr;

#[cfg(test)]
mod kiem;

pub use anh::Anh;
pub use ocr::{CauHinh, DongKhung, May, MayDoc};

/// Lỗi nạp / chạy mô hình (câu không mang chữ đọc được).
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Loi(pub String);

impl std::fmt::Display for Loi {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        f.write_str(&self.0)
    }
}

impl std::error::Error for Loi {}

impl From<ort::Error> for Loi {
    fn from(e: ort::Error) -> Self {
        Self(format!("onnxruntime: {e}"))
    }
}

impl From<ort::LoadDynamicError> for Loi {
    fn from(e: ort::LoadDynamicError) -> Self {
        Self(format!("nạp onnxruntime: {e}"))
    }
}
