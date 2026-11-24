//! Lõi nghiệp vụ thuần của Bá Nin: cùng đầu vào thì cùng kết quả với bản Python (scripts/, ui/core) ở mọi ca trong `ca/*.json`.
//!
//! Không đọc ghi file, không biến môi trường, không biến toàn cục: cấu hình địa bàn (bảng quy đổi tờ, địa chỉ 2 cấp, danh sách thôn…) là
//! tham số. Chỗ Python và Rust khác nhau gom ở [`py`]; đầu vào mà bản Rust không chắc làm trùng thì trả [`Loi::KhongChac`] để người gọi
//! dùng bản Python, không đoán.

mod bang_gcn;
pub mod buoc4;
pub mod chu;
mod chu_gcn;
pub mod dia_chi;
pub mod don;
pub mod dong;
pub mod gcn;
pub mod gia;
pub mod hinh_hoc;
mod loi;
pub mod ma;
pub mod ma_bia;
mod mau;
pub mod ngay;
pub mod nhan;
pub mod py;
pub mod quy_doi;
pub mod quy_tac;
pub mod so;
mod tap;
pub mod the;
pub mod thon;
pub mod to;
pub mod toa_do;
pub mod trang;
pub mod ui_core;

pub use loi::{Kq, Loi};
