//! Phần tính của Bước 2 (`scripts/2_gcn_tracker.py`): không đọc ghi file, không biến môi trường, không biến toàn cục.
//!
//! - Đọc kết quả Bước 1 và sổ cũ từ bảng ô trong bộ nhớ ([`nguon`], theo cách `pd.read_excel` hiểu ô — [`khung`]).
//! - Ghép ([`ghep::merge`]), chuyển sổ cấu trúc cũ, xung đột nguồn.
//! - Sổ ghi ra dạng mô tả từng sheet ([`ghi::SheetRa`]: giá trị, định dạng, danh sách chọn, lọc, khóa khung) để crate `xlsx` ghi file.
//! - Quy tắc đánh dấu của Bước 5 ([`danh_dau::danh_dau`]) trên sổ dòng của máy chủ ([`danh_dau::SoDong`], kèm danh sách ô đổi để áp vào
//!   CSDL) hay bảng ô của file ([`so_bang::SoBang`]).
//! - Một lượt `main()` với cùng dòng in ra, câu lỗi, mã thoát ([`lenh::chay`]).
//!
//! Bản Python là chuẩn: chỗ lạ của script / pandas làm y như vậy (ghi ở README crate). Đầu vào bản Rust không chắc làm trùng trả
//! [`Loi::KhongChac`] để nơi gọi dùng bản Python.

pub mod cot;
pub mod cua;

pub mod danh_dau;
pub mod ghep;
pub mod ghi;
pub mod khung;
pub mod lenh;
mod loi;
pub mod nguon;
pub mod o;
pub mod so_bang;
pub mod tu;

pub use self::loi::{Kq, Loi};
