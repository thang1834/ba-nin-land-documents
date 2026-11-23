//! Phần tính của Bước 5 (`scripts/5_export_ocr_report.py`): cùng đầu vào thì cùng dòng báo cáo, thống kê, kế hoạch file, câu in và
//! mã thoát với bản Python.
//!
//! Không đọc ghi file: JSON hồ sơ, dòng bảng rà soát, manifest, tổng kết là giá trị trong bộ nhớ (`loi::gia::V`, dict giữ thứ tự khóa
//! như Python); cấu hình địa bàn (mã xã, bảng quy đổi tờ), danh sách đã làm, sổ bàn giao, hàm đánh dấu sổ là tham số. `main()` của
//! script là [`chay::chay`], gọi phần đọc ghi qua trait [`chay::Nguon`] đúng thứ tự như script. Quy tắc trên một dòng (phân loại,
//! quy đổi tờ, nguồn gốc, dòng đơn ĐKĐĐ) lấy ở crate `loi`; đã làm, sổ bàn giao, tên bảng ở crate `cau_hinh`.
//!
//! Đầu vào mà bản Rust không chắc làm trùng (ô kiểu lạ: danh sách / dict ở cột dữ liệu, mã hồ sơ không phải chuỗi, `_issues` không
//! phải danh sách, số quá 18 chữ số…) trả [`Loi::KhongChac`] để người gọi dùng bản Python.

pub mod chay;
pub mod ghep;
pub mod gia_tri;
pub mod ho_so;
pub mod loc;
pub mod nhat_ky;
mod sai;
pub mod so;
pub mod tham_so;

pub use sai::{Kq, Loi};
