//! Cây dữ liệu và cấu hình địa bàn cho các lệnh Rust: cùng đường dẫn, cùng bảng, cùng câu lỗi, cùng byte JSON với bản Python
//! (scripts/config.py, da_lam.py, ban_giao.py, tinh_trang.py, phần tên file của ocr/ingest.py). Chữ, mã, tờ / thửa, địa chỉ: crates/loi.
//!
//! JSON có BOM: như Python, coi là file hỏng (đọc → như không có; sửa → `JsonHong`, không ghi đè).

pub mod ban_giao;
pub mod bang_tinh;
mod cau_hinh;
pub mod da_lam;
pub mod duong_dan;
pub mod json;
pub mod khai_bao;
mod loi;
pub mod nguon;
pub mod pdf;
pub mod phien;
pub mod python;
pub mod tep;
pub mod tinh_trang;

pub use cau_hinh::*;
pub use loi::{Kq, Loi};
