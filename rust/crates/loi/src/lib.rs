//! Lõi nghiệp vụ thuần của Bá Nin: cùng đầu vào thì cùng kết quả với bản Python (scripts/, ui/core) ở mọi ca trong `ca/*.json`.
//!
//! Không đọc ghi file, không biến môi trường, không biến toàn cục: cấu hình địa bàn (bảng quy đổi tờ, địa chỉ 2 cấp, danh sách thôn…) là
//! tham số. Chỗ Python và Rust khác nhau gom ở [`py`]; đầu vào mà bản Rust không chắc làm trùng thì trả [`Loi::KhongChac`] để người gọi
//! dùng bản Python, không đoán.

pub mod chu;
pub mod dia_chi;
pub mod hinh_hoc;
mod loi;
pub mod ma;
pub mod ngay;
pub mod nhan;
pub mod py;
pub mod quy_doi;
pub mod so;
mod tap;
pub mod thon;
pub mod to;

pub use loi::{Kq, Loi};
