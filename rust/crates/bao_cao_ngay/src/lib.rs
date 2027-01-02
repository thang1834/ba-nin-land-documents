//! Phần TÍNH của báo cáo công việc hằng ngày (`scripts/bao_cao_ngay.py`): số liệu lũy kế từng thôn, nội dung từng sheet của file
//! BAO_CAO_CONG_VIEC.xlsx, đọc lại nội dung cho trang Báo cáo ngày. Cùng đầu vào thì cùng kết quả với bản Python ở mọi ca trong
//! `ca/*.json`.
//!
//! Không đọc ghi file, không gọi LibreOffice, không lịch: workbook đang sửa là [`bang::So`] (dựng từ bảng ô hiện có), mỗi hàm ghi
//! trả về qua `So` danh sách [`bang::Sua`] (đặt giá trị / công thức, kiểu, gộp ô, cao dòng, rộng cột, thêm / xóa sheet…) để crate
//! `xlsx` ghi file — cầu hai bên là [`bang_xlsx`]; `bao_cao_ngay.json` đọc / ghi qua [`tom_tat`] (dùng chung cho lệnh `banin` và cửa
//! máy chủ). Nguồn số liệu (file trên máy hay CSDL máy chủ) là trait [`so_lieu::Nguon`]; câu "khai ở trang Quản trị" của
//! `config.cau_khai_dia_ban` là trait [`CauKhai`]. Đầu vào bản Rust không chắc làm trùng (ghi vào ô bị gộp, tên sheet có dấu
//! đường dẫn kiểu Windows, số quá lớn…) trả `Loi::KhongChac` để nơi gọi dùng bản Python.

pub mod bang;
pub mod bang_xlsx;
pub mod cua;
mod dien;
mod doc;
mod mau;
mod phu;
pub mod so_lieu;
mod ten;
pub mod tom_tat;

pub use dien::{
    KqDien, TuDem, cap_nhat_khung, dien_bao_cao, dien_ky_tu_dong, dien_sheet_thon, dong_tong_cong, dong_tong_hop, ghi_ky, ghi_nhap_tay,
    o_ghi_chu, sheet_tong,
};
pub use doc::{DongDoc, KiemTinhLai, NoiDung, SheetPhu, ThonDoc, doc_noi_dung, doc_sheet_phu, kiem_tinh_lai, la_tu_dem, ngay, so, so_tay};
pub use mau::{chu_thon, tao_mau, tham_chieu};
pub use phu::{cau_phan_khai, dung_sheet_dia_ban, dung_sheet_luu_y, nhom_luu_y, nhom_quy_doi, nhom_thon_cu, so_viet};
pub use ten::{Khop, khoa_tdp, khop_sheet_tdp, ten_sheet};

/// `config.cau_khai_dia_ban(muc)`: mệnh đề chỉ cách khai một mục cấu hình địa bàn ('thon', 'to'…) — bản đủ ở `cau_hinh::CauHinh`.
pub trait CauKhai {
    fn cau_khai_dia_ban(&self, muc: &str) -> String;
    /// Như `cau_khai_dia_ban`, chữ thôn theo cấp địa bàn (#1677 — `config.declared_locality_sentence(muc, cap)`);
    /// mặc định giữ câu cũ cho nơi chưa biết cấp.
    fn cau_khai_dia_ban_cap(&self, muc: &str, _cap_xa: &str) -> String {
        self.cau_khai_dia_ban(muc)
    }
}

// ---------------------------------------------------------------- hằng của bản Python (cùng tên)
pub const OK: &str = "✓";
pub const WARN: &str = "⚠";
pub const ERR: &str = "✗";
pub const SHEET_TONG: &str = "TỔNG HỢP";
pub const TIEN_TO_KY: &str = "Kỳ theo dõi:";
pub const DONG_THON: u32 = 6;
pub const COT_PHAN_KHAI: [u32; 2] = [3, 4];
pub const SO_COT_GOC: u32 = 14;
pub const SO_COT_TONG: u32 = 20;
pub const O_THON_TRONG_TONG: [(u32, &str); 6] = [(6, "D"), (7, "E"), (10, "F"), (11, "G"), (12, "H"), (13, "I")];
pub const O_NGOAI_TRONG_TONG: [(u32, &str); 6] = [(15, "D"), (16, "E"), (17, "F"), (18, "G"), (19, "H"), (20, "I")];
pub const TIEN_TO_GHI_CHU: &str = "Ghi chú:";
pub const SHEET_THON_CU: &str = "TỜ BẢN ĐỒ THÔN CŨ";
pub const SHEET_QUY_DOI: &str = "QUY ĐỔI TỜ BẢN ĐỒ";
pub const SHEET_LUU_Y: &str = "LƯU Ý";
pub const SHEET_PHU: [&str; 3] = [SHEET_THON_CU, SHEET_QUY_DOI, SHEET_LUU_Y];
pub const DONG_COT_PHU: u32 = 4;
pub const CHUA_KHAI: &str = "(chưa khai)";
pub const MA_NGOAI: &str = "ngoai";
pub const LOAI_DAT: [(&str, &str); 7] = [
    ("o_co", "Đất ở có chủ"),
    ("o_khong", "Đất ở không chủ"),
    ("nn_co", "Đất NN có chủ"),
    ("nn_khong", "Đất NN không chủ"),
    ("khac_co", "Đất khác có chủ"),
    ("khac_khong", "Đất khác không có chủ"),
    (MA_NGOAI, "Chưa khớp danh sách phân khai"),
];
pub const DONG_LOAI: u32 = 7;
pub const DONG_TONG: u32 = DONG_LOAI + 7;
pub const DONG_NGOAI: u32 = DONG_TONG - 1;
/// C–G: máy ghi đè mỗi lượt
pub const COT_MAY: [(&str, u32); 5] = [("tong", 3), ("thu_gcn", 4), ("hoan_gcn", 5), ("thu_don", 6), ("hoan_don", 7)];
/// H, I: Đã bàn giao VPĐK — nhập tay / tự đếm
pub const COT_TAY: [(&str, u32); 2] = [("giao_gcn", 8), ("giao_don", 9)];
pub const COT_CON: u32 = 10;
pub const COT_NGAY: u32 = 11;
pub const SO_COT_THON: u32 = 11;
pub const TEN_COT: [(&str, &str); 5] = [
    ("tong", "tổng phải làm"),
    ("thu_gcn", "thu thập GCN"),
    ("hoan_gcn", "hoàn thiện Biểu 01"),
    ("thu_don", "thu thập đơn"),
    ("hoan_don", "hoàn thiện đơn"),
];
/// Vì sao một thửa trên hồ sơ chưa khớp danh sách phân loại: (mã, nhãn ở sheet LƯU Ý, giải thích)
pub const LY_DO_CHUA_KHOP: [(&str, &str, &str); 4] = [
    (
        "thieu",
        "Chưa có tờ / thửa bản đồ địa chính",
        "Ô tờ / thửa bản đồ địa chính của dòng rà soát còn trống (hồ sơ GCN: cột V, W; đơn: cột T, U) nên chưa có gì để so với danh \
         sách — điền ở trang Rà soát OCR rồi cập nhật lại.",
    ),
    (
        "lech_thua",
        "Số thửa không có trên tờ đó của danh sách",
        "Tờ có trong danh sách phân loại nhưng số thửa thì không — thường do số thửa ghi trên GCN cũ không trùng số thửa của bản đồ \
         hiện hành; cần đối chiếu từng hồ sơ.",
    ),
    (
        "lech_to",
        "Tờ không có trong danh sách",
        "Cả tờ bản đồ đó không có trong danh sách phân loại — có thể nằm ngoài phân khai, hoặc số tờ chưa quy đổi về tờ hiện hành.",
    ),
    (
        "thon_khac",
        "Trùng thửa của danh sách nhưng ở tờ của {thon} khác",
        "Số tờ + số thửa trên hồ sơ trùng một thửa của danh sách, nhưng tờ đó thuộc {thon} khác với {thon} đã thu hồ sơ (không phải tờ \
         chung với {thon} ấy) — thường do giấy ghi số tờ theo xã cũ, trùng số với tờ hiện hành của {thon} khác; chưa coi là khớp, cần đối \
         chiếu từng hồ sơ.",
    ),
];
/// Vế của từng lý do trong dòng "Ghi chú: …" của TỔNG HỢP
pub const CAU_LY_DO_CHUA_KHOP: [(&str, &str); 4] = [
    ("thieu", "chưa có tờ / thửa bản đồ địa chính"),
    ("lech_thua", "có số thửa không có trên tờ đó của danh sách"),
    ("lech_to", "ở tờ không có trong danh sách"),
    (
        "thon_khac",
        "trùng thửa của danh sách nhưng ở tờ của thôn khác (có thể là số tờ xã cũ)",
    ),
];
pub const TIEU_DE_TRONG: &str = "Triển khai thực hiện — trong danh sách phân khai";
pub const TIEU_DE_NGOAI: &str = "Chưa khớp danh sách phân khai";
pub const TEN_TOM_TAT: &str = "bao_cao_ngay.json";
pub const PHIEN_BAN: i64 = 3;
pub const FONT: &str = "Times New Roman";
pub const MAU_DAU_BANG: &str = "FAE2D5";
pub const MAU_NHAP: &str = "FFF1D6";
pub const MAU_TONG: &str = "DDF4E5";
pub const MAU_DO: &str = "FF0000";
pub const MAU_TU: &str = "EDEDED";
pub const DD_SO: &str = "#,##0";
pub const DD_NGAY: &str = "d/m/yyyy";
/// `ui/core/tien_do.py`: trạng thái rà soát
pub use loi::ui_core::tien_do::{DA_KIEM, LOAI_BO};

/// Vị trí của mã loại đất trong LOAI_DAT
pub fn vi_tri_loai(ma: &str) -> Option<usize> {
    LOAI_DAT.iter().position(|(m, _)| *m == ma)
}
