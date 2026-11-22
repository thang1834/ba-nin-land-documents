//! Phủ quy chủ lên danh sách phân loại (PHAN_LOAI_DAT.xlsx của một phiên Bước 1) — bản Rust của `trung_tam/phan_loai_phu.py`, cùng
//! đầu vào, cùng kết quả từng ô. Quy tắc nghiệp vụ đọc ở docstring file Python đó.
//!
//! Sửa THẲNG XML trong gói zip: chỉ những dòng có quy chủ / hồ sơ được viết lại, mọi thứ khác của file (dòng khác, công thức kèm giá trị
//! đã tính, lọc, vùng gộp, định dạng có điều kiện, kiểm tra dữ liệu, ghi chú…) chép nguyên từng byte.
//!
//! Chỗ nào không chắc làm trùng openpyxl (ô gộp ở dòng phải sửa, công thức dùng chung, XML lạ…) thì trả lỗi: `_phu` của
//! `trung_tam/phan_loai_sheet.py` lùi về bản Python.

mod goi;
mod kieu;
mod loi;
mod phu;
mod quy_chu;
mod sheet;
mod so_lam_viec;
mod tab;
mod xml;

pub use loi::Loi;
pub use phu::{KetQua, phu};
pub use quy_chu::QuyChu;
