//! Đọc / sửa / tạo file xlsx cho mọi bước Excel (kế hoạch Rust GĐ3).
//!
//! Sửa THẲNG XML trong gói zip: phần không đụng tới giữ nguyên từng byte, ô không sửa chép nguyên đoạn XML. Cách hiểu ô, kiểu ô, vùng
//! gộp, thêm / xóa dòng, sao sheet theo đúng openpyxl — bản Python là chuẩn; chỗ chưa làm trùng được thì trả lỗi để nơi gọi dùng Python.
//!
//! [`So`] + [`Sheet`] + [`Kieu`] là bề mặt thường dùng. [`goi`], [`xml`], [`o`] là phần dưới, cho nơi phải quét sheet rất lớn theo luồng
//! (`phu_phan_loai`).

pub mod cong_thuc;
pub mod doc_nhanh;
pub mod excel_io;
pub mod goi;
pub mod kieu;
mod loi;
pub mod ngay;
pub mod o;
mod sheet;
mod so;
pub mod toa_do;
pub mod xml;

pub use self::kieu::{Canh, Cua, Doi, Kieu, Nen, Phong, Vien};
pub use self::loi::{Kq, Loi, loi};
pub use self::ngay::Luc;
pub use self::o::{GiaTri, sach};
pub use self::sheet::{KiemDuLieu, Sheet, chep_phong_vien};
pub use self::so::{MucSheet, So};
pub use self::toa_do::{CacVung, Vung, chu_cot, so_cot, ten_o, toa_do};
