//! Quy tắc thuần của `ui/core` (trang Rà soát, Sổ theo dõi, Bản đồ, Tiến độ, Nhập đơn). Hàm đọc ghi file ở lại Python.
//!
//! Dòng và bản ghi là dict của [`V`]: cùng khóa, cùng thứ tự khóa với bản Python vì chúng ra thẳng JSON. [`cua::goi`] gọi theo tên với tham
//! số `V` như bản Python — một cửa cho bộ ca và cho module `banin_loi`.

pub mod ban_do;
pub mod chia_gop;
pub mod chu_don;
pub mod cua;
pub mod doc_ban_do;
pub mod gio;
pub mod loc;
pub mod nhap_don;
pub mod o;
pub mod quan_tri_dia_ban;
pub mod ra_soat;
pub mod so_theo_doi;
pub mod tien_do;
pub mod to_ban_do;
pub mod vi_tri;

/// Ô nhập sai (FormSai, LoiForm của bản Python): tên ô và câu cho người dùng; máy chủ đổi thành 422.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct LoiO {
    pub truong: &'static str,
    pub cau: String,
}

impl LoiO {
    pub fn moi(truong: &'static str, cau: impl Into<String>) -> LoiO {
        LoiO { truong, cau: cau.into() }
    }
}
