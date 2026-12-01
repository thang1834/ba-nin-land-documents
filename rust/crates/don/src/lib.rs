//! Đơn đăng ký đất đai và Thông báo kết quả đăng ký: cùng file Word (so từng phần XML chuẩn hóa), cùng HTML, cùng số với bản Python.
//!
//! Ô đơn vào dạng [`loi::gia::Tu`] (dict Python hay JSON đã lưu). Cấu hình địa bàn ([`MacDinh`]), ngày hôm nay, mẫu Word, bảng tra Bước 1
//! là tham số. Chỗ bản Python ném lỗi khác ValueError hay không chắc làm trùng thì trả [`loi::Loi::KhongChac`].

pub mod chu;
pub mod don_word;
mod html;
pub mod json;
pub mod so_dt;
pub mod so_tb;
pub mod thong_bao;
mod xuat;

pub use docx::TaiLieu;
pub use don_dang_ky::tao_don;
pub use html::html_don;
pub use thong_bao::{gop, tao_thong_bao};
pub use xuat::{DauVao, Xuat, xuat};

mod don_dang_ky;

/// Mẫu trắng mặc định của python-docx (`Document()`) — tài liệu dựng từ đầu (Thông báo, phiếu kê thửa của trang Nhập đơn).
pub const MAU_TRANG: &[u8] = include_bytes!("mac_dinh.docx");

use loi::ngay::Ngay;

/// Ba giá trị lấy khi ô đơn để trống: theo địa bàn và ngày làm đơn.
#[derive(Debug, Clone)]
pub struct MacDinh {
    pub kinh_gui: String,
    pub dia_danh: String,
    pub hom_nay: Ngay,
}
