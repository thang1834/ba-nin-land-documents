//! Tuyến ghi đã chuyển (docs/may-chu-trung-tam.md mục 10). Cách làm giống bản Python từng bước:
//!
//! - Một giao dịch mỗi yêu cầu (`trung_tam/csdl.py`): xác thực, đặt ngữ cảnh `banin.*` cho trigger lịch sử / nhật ký (`lich_su.dat` ở
//!   `xac_thuc._nguoi`), việc của tuyến, nhật ký (`nhat_ky.ghi`), sự kiện (`dong_bo.phat`), lưu phản hồi cho `Idempotency-Key`
//!   (`dong_bo.tra_loi`) — commit xong mới trả lời. Lỗi ở bước nào thì rollback hết.
//! - Thứ tự kiểm như FastAPI: xác thực và quyền admin (dependency) → header `Idempotency-Key` (dependency `KHOA_LAP`) → tham số / thân
//!   (422 gộp) → thân hàm tuyến.
//! - Nhường Python: thân / tham số bản Rust không chắc đọc trùng pydantic, lỗi CSDL, quá giờ — CHỈ trước khi commit (rollback rồi chuyển
//!   nguyên yêu cầu, Python làm lại từ đầu). Commit hỏng thì trả 500 như Python (không chuyển: có thể đã ghi).

mod anh_goc;
mod ban_giao;
mod bao_cao;
pub(crate) mod bao_cao_ngay;
mod chia_gop;
pub(crate) mod chu_don;
mod da_lam_tep;
mod dang_nhap;
mod dang_nhap_vao;
mod dia_ban;
mod doi_ten_ke_hoach;
mod don;
mod don_chuyen;
mod don_in;
mod don_ky_cho;
mod don_mo;
mod don_tep;
mod dong_bo_sheet;
mod gioi_han;
mod google_sheet;
pub(crate) mod kho;
mod khoi_phuc;
mod kiem_trung;
mod nguoi;
mod nhap;
mod nhap_ban_giao;
mod nhap_bang_ra_soat;
mod nhap_bao_cao;
mod nhap_chung;
mod nhap_da_lam;
mod nhap_dia_ban;
mod nhap_don_anh;
mod nhap_don_chi_in;
mod nhap_don_doc_phieu;
mod nhap_don_giay;
mod nhap_don_ho_so;
mod nhap_don_luu;
mod nhap_don_may;
mod nhap_don_phien;
mod nhap_don_phieu;
pub(crate) mod nhap_hau_kiem;
mod nhap_ho_so_quet;
mod nhap_keo_bang;
mod nhap_phan_loai;
mod nhap_so_theo_doi;
mod nhap_tep;
mod nhat_ky_xuat;
mod nhieu_phan;
mod pdf_in;
pub(crate) mod quan_tri_ban_do;
pub(crate) mod quan_tri_dia_ban;
mod quan_tri_xoa;
mod quy_chu;
mod ra_soat;
mod so_theo_doi;
mod tep_excel;
mod than;
mod tho;
mod tho_anh;
mod tho_anh_don;
mod tho_buoc_1;
mod tho_cay;
mod tho_ocr;
mod tho_ocr_xong;
mod tho_tep_xong;
mod tho_xep;
mod tien_do_moc;
mod tiep_nhan;
mod tiep_nhan_anh;
mod tiep_nhan_chuyen;
mod tiep_nhan_doc_vung;
mod tiep_nhan_hoan_tac;
mod tiep_nhan_trang;
mod tra_v;
mod trang_thai_don;
mod tripod;
mod tripod_anh;
mod tripod_loi;
mod vbdlis_tien_do;
mod ve_tai;
mod viec;
mod zip_ho_so_quet;

use std::pin::Pin;
use std::sync::Arc;
use std::task::{Context, Poll};

use axum::body::{Body, Bytes};
use http_body::{Body as _, Frame, SizeHint};
use hyper::header::{self, HeaderValue};
use hyper::http::request::Parts;
use hyper::{Method, Request, Response, StatusCode};
use serde::Serialize;
use sqlx::types::Json;
use sqlx::{PgConnection, Postgres, Row, Transaction};

use crate::ban_web::bam_hex_phan;
use crate::loi_api::{Kq, Loi, api, cam, loai_csdl};
use crate::xac_thuc::{self, Ai};
use crate::{HAN_TUYEN, UngDung, chuyen_tiep, ghi, tra_loi, tuyen};

pub use dang_nhap_vao::ip_that;
pub use than::Than;

/// Thân JSON tối đa bản Rust đọc; lớn hơn thì chuyển nguyên sang Python (trần của nó lớn hơn nhiều — bao_mat.TRAN_THAN).
const TRAN_THAN: usize = 1024 * 1024;
/// Thân tuyến nhận ảnh: ảnh tối đa 25 MB (don_mo.MAX_IMAGE_BYTES) cộng phần khung multipart.
const TRAN_ANH: usize = don_mo::ANH_TOI_DA + 1024 * 1024;
/// Thân JSON lớn của tuyến máy quản trị đẩy lên (lô hồ sơ, tờ bản đồ, cây tệp): lớn hơn thì Python (trần 300 MB của nó).
const TRAN_DAY_LEN: usize = 64 * 1024 * 1024;
/// dong_bo.KHOA_SU_KIEN
pub(crate) const KHOA_SU_KIEN: i64 = 731_420_001;
const HEADER_KHOA_LAP: &str = "idempotency-key";
const KHOA_LAP_TOI_DA: usize = 100;
/// Chữ cho mã lỗi 500 (loi._CHU_MA).
const CHU_MA: &[u8] = b"ABCDEFGHJKMNPQRSTUVWXYZ23456789";

pub type KetQua<'a> = Pin<Box<dyn Future<Output = Kq<TraLoi>> + Send + 'a>>;

pub struct TuyenGhi {
    pub phuong_thuc: Method,
    /// Mẫu đường dẫn: `{id}` khớp số nguyên không âm; `{ma}` (chỉ ở cuối) khớp phần còn lại gồm a-z 0-9 _ / (mã địa bàn); `{ten}` khớp một
    /// đoạn gồm A-Z a-z 0-9 _ . - (không phải "." / "..") — dạng khác → Python. `{ma}` / `{ten}` có trong mẫu thì `Ghi::ma` là phần đó.
    pub duong: &'static str,
    /// Tên trong file công tắc.
    pub ten: &'static str,
    /// Hàm của tuyến có tham số thân (mô hình pydantic) — FastAPI đọc JSON trước khi xác thực.
    pub co_than: bool,
    /// Thiết bị máy thợ được gọi (xac_thuc.TUYEN_CUA_THO); lệnh ghi của nó mang nguồn lịch sử `ocr`.
    pub cho_tho: bool,
    /// Thân lớn hơn mức này thì chuyển nguyên sang Python (tuyến nhận ảnh: lớn hơn [`TRAN_THAN`]).
    pub tran_than: usize,
    /// Tuyến nhận tệp (multipart) — form dạng lạ nhường Python trước khi xác thực (nhieu_phan::hong_truoc_xac_thuc).
    pub form: bool,
    /// Trả lời thành công là tệp (thân dựng bằng [`tra_tep`]: header riêng rồi byte), không phải JSON.
    pub tep: bool,
    /// Tuyến CHỈ có bản Rust (bản Python không có): luôn chạy ở cửa bất kể file công tắc; chỗ một tuyến thường nhường Python thì trả 503
    /// `chua_xu_ly_duoc` (máy thợ gửi lại cùng Idempotency-Key) — không bao giờ chuyển sang Python (Python trả 404).
    pub chi_rust: bool,
    pub lam: for<'a> fn(&'a mut Ghi<'a>) -> KetQua<'a>,
}

macro_rules! tuyen_ghi {
    ($pt:ident, $duong:literal, $lam:path) => {
        tuyen_ghi!($pt, $duong, $lam, true)
    };
    ($pt:ident, $duong:literal, $lam:path, $than:literal) => {
        tuyen_ghi!(@ $pt, $duong, $lam, $than, TRAN_THAN, false, false, false, false)
    };
    // trả lời là tệp (tra_tep), không tham số thân
    ($pt:ident, $duong:literal, $lam:path, tep) => {
        tuyen_ghi!(@ $pt, $duong, $lam, false, TRAN_THAN, false, false, true, false)
    };
    // thân JSON, trả lời có header riêng (tra_tep)
    ($pt:ident, $duong:literal, $lam:path, than tep) => {
        tuyen_ghi!(@ $pt, $duong, $lam, true, TRAN_THAN, false, false, true, false)
    };
    // tuyến trong TUYEN_CUA_THO của bản Python: thiết bị máy thợ gọi được
    ($pt:ident, $duong:literal, $lam:path, $than:literal, tho) => {
        tuyen_ghi!(@ $pt, $duong, $lam, $than, TRAN_THAN, false, true, false, false)
    };
    // tuyến của máy thợ, thân JSON, trần riêng
    ($pt:ident, $duong:literal, $lam:path, than $tran:expr, tho) => {
        tuyen_ghi!(@ $pt, $duong, $lam, true, $tran, false, true, false, false)
    };
    // tuyến của máy thợ CHỈ có bản Rust (không có bản Python), thân JSON, trần riêng
    ($pt:ident, $duong:literal, $lam:path, than $tran:expr, tho, chi_rust) => {
        tuyen_ghi!(@ $pt, $duong, $lam, true, $tran, false, true, false, true)
    };
    // thân JSON, trần riêng
    ($pt:ident, $duong:literal, $lam:path, than $tran:expr) => {
        tuyen_ghi!(@ $pt, $duong, $lam, true, $tran, false, false, false, false)
    };
    // tuyến nhận tệp (multipart): thân không phải JSON, trần riêng
    ($pt:ident, $duong:literal, $lam:path, form $tran:expr) => {
        tuyen_ghi!(@ $pt, $duong, $lam, false, $tran, true, false, false, false)
    };
    // tuyến nhận tệp (multipart), trả lời có header riêng (tra_tep)
    ($pt:ident, $duong:literal, $lam:path, form $tran:expr, tep) => {
        tuyen_ghi!(@ $pt, $duong, $lam, false, $tran, true, false, true, false)
    };
    (@ $pt:ident, $duong:literal, $lam:path, $than:literal, $tran:expr, $form:literal, $tho:literal, $tep:literal, $chi:literal) => {
        TuyenGhi {
            phuong_thuc: Method::$pt,
            duong: $duong,
            ten: concat!(stringify!($pt), " ", $duong),
            co_than: $than,
            cho_tho: $tho,
            tran_than: $tran,
            form: $form,
            tep: $tep,
            chi_rust: $chi,
            lam: |g| Box::pin($lam(g)),
        }
    };
}

/// Tuyến ghi không cần quy tắc của ui/core.
pub const BANG: &[TuyenGhi] = &[
    tuyen_ghi!(POST, "/api/v1/quan-tri/nguoi-dung", nguoi::them),
    tuyen_ghi!(PATCH, "/api/v1/quan-tri/nguoi-dung/{id}", nguoi::sua),
    tuyen_ghi!(PUT, "/api/v1/quan-tri/nguoi-dung/{id}/quyen/{ma}", nguoi::cap_quyen),
    tuyen_ghi!(DELETE, "/api/v1/quan-tri/nguoi-dung/{id}/quyen/{ma}", nguoi::bo_quyen, false),
    tuyen_ghi!(POST, "/api/v1/quan-tri/thiet-bi/{id}/thu-hoi", nguoi::thu_hoi, false),
    tuyen_ghi!(POST, "/api/v1/dia-ban", dia_ban::them_dia_ban),
    tuyen_ghi!(PATCH, "/api/v1/dia-ban/{id}", dia_ban::sua_dia_ban),
    tuyen_ghi!(POST, "/api/v1/dia-ban/{id}/thon", dia_ban::them_thon),
    tuyen_ghi!(PATCH, "/api/v1/thon/{id}", dia_ban::sua_thon),
    tuyen_ghi!(DELETE, "/api/v1/thon/{id}", dia_ban::xoa_thon, false),
    tuyen_ghi!(POST, "/api/v1/quan-tri-dia-ban/cat", dia_ban::cat),
    tuyen_ghi!(POST, "/api/v1/dang-xuat", dang_nhap::dang_xuat, false),
    // phiên web cũ (chuỗi trong header) đổi sang cookie (than tep: thân JSON + Set-Cookie + Cache-Control: no-store)
    tuyen_ghi!(POST, "/api/v1/phien-web/cookie", dang_nhap::doi_sang_cookie, than tep),
    tuyen_ghi!(POST, "/api/v1/ma-ghep", dang_nhap::tao_ma_ghep),
    // đăng nhập (không cần phiên; giới hạn tần suất chung bảng gioi_han_dang_nhap với Python): chạy ở dang_nhap_vao::xu_ly
    tuyen_ghi!(POST, "/api/v1/dang-nhap/google", dang_nhap_vao::khong_dung, false),
    tuyen_ghi!(POST, "/api/v1/dang-nhap/ma-ghep", dang_nhap_vao::khong_dung, false),
    tuyen_ghi!(PATCH, "/api/v1/so-theo-doi/{id}", so_theo_doi::sua_dong),
    tuyen_ghi!(PUT, "/api/v1/dia-ban/{id}/da-lam", da_lam_tep::luu),
    tuyen_ghi!(POST, "/api/v1/dia-ban/{id}/tep/thieu", don::tep_thieu),
    tuyen_ghi!(POST, "/api/v1/dia-ban/{id}/don", don::luu),
    tuyen_ghi!(GET, "/api/v1/dia-ban/{id}/don/in", don_in::in_ca_ngay, tep),
    tuyen_ghi!(POST, "/api/v1/don/{id}/ky-bu", don::ky_bu),
    tuyen_ghi!(POST, "/api/v1/don/{id}/bo-sung-cccd", don::bo_sung_cccd),
    tuyen_ghi!(DELETE, "/api/v1/don/{id}", don::huy, false),
    tuyen_ghi!(POST, "/api/v1/dia-ban/{id}/don/chuyen", don_chuyen::chuyen),
    tuyen_ghi!(POST, "/api/v1/don/{id}/chu-ky-cho", don_ky_cho::chu_ky_cho, form TRAN_ANH),
    tuyen_ghi!(PUT, "/api/v1/dia-ban/{id}/tep/{ten}", don_tep::khong_dung, false),
    tuyen_ghi!(PUT, "/api/v1/dia-ban/{id}/ban-do/quy-chu", quy_chu::luu),
    tuyen_ghi!(PUT, "/api/v1/dia-ban/{id}/ban-do/trang-thai-don", trang_thai_don::luu),
    tuyen_ghi!(
        PUT,
        "/api/v1/dia-ban/{id}/ban-do/trang-thai-don/hang-loat",
        trang_thai_don::hang_loat
    ),
    // sheet TDP trên Drive (tuyen_ghi/dong_bo_sheet.rs): mở file + đồng bộ hai chiều — chỉ bật bằng dòng đích danh (CHI_DICH_DANH)
    tuyen_ghi!(GET, "/api/v1/dia-ban/{id}/ban-do/sheet-drive", dong_bo_sheet::sheet_drive, false),
    tuyen_ghi!(POST, "/api/v1/dia-ban/{id}/ban-do/dong-bo-sheet", dong_bo_sheet::dong_bo_sheet),
    tuyen_ghi!(
        POST,
        "/api/v1/dia-ban/{id}/nhap-don/doi-chieu-chu/dung-ten-don",
        chu_don::dung_ten_don
    ),
    tuyen_ghi!(POST, "/api/v1/dia-ban/{id}/nhap-don/doi-chieu-chu/giu-nguyen", chu_don::giu_nguyen),
    // Tiếp nhận (tuyen_ghi/tiep_nhan.rs, Chỉnh 4 góc / Thu hồi / Dọn ảnh: tiep_nhan_anh.rs, Chuyển: tiep_nhan_chuyen.rs)
    tuyen_ghi!(POST, "/api/v1/dia-ban/{id}/tiep-nhan", tiep_nhan::tao),
    tuyen_ghi!(PUT, "/api/v1/tiep-nhan/{id}/ma", tiep_nhan::dat_ma),
    tuyen_ghi!(PUT, "/api/v1/tiep-nhan/{id}/thon", tiep_nhan::doi_thon),
    tuyen_ghi!(POST, "/api/v1/tiep-nhan/{id}/hoan-tat", tiep_nhan::hoan_tat),
    tuyen_ghi!(POST, "/api/v1/tiep-nhan/{id}/mo-lai", tiep_nhan::mo_lai),
    tuyen_ghi!(DELETE, "/api/v1/tiep-nhan/{id}", tiep_nhan::huy, false),
    tuyen_ghi!(POST, "/api/v1/tiep-nhan/{id}/trang/{id}/xoay", tiep_nhan::xoay),
    tuyen_ghi!(POST, "/api/v1/tiep-nhan/{id}/trang/{id}/sua", tiep_nhan::sua_trang),
    tuyen_ghi!(POST, "/api/v1/tiep-nhan/{id}/doi-nhom", tiep_nhan::doi_nhom),
    tuyen_ghi!(DELETE, "/api/v1/tiep-nhan/{id}/trang/{id}", tiep_nhan::xoa_trang, false),
    tuyen_ghi!(POST, "/api/v1/tiep-nhan/{id}/gt-tu/{id}", tiep_nhan::gt_tu),
    tuyen_ghi!(POST, "/api/v1/tiep-nhan/{id}/trang", tiep_nhan_trang::gui_trang, form TRAN_ANH),
    tuyen_ghi!(POST, "/api/v1/tiep-nhan/{id}/trang/{id}/nan", tiep_nhan_anh::nan),
    tuyen_ghi!(POST, "/api/v1/tiep-nhan/{id}/trang/{id}/doc-vung", tiep_nhan_doc_vung::doc_vung),
    tuyen_ghi!(POST, "/api/v1/tiep-nhan/{id}/thu-hoi", tiep_nhan_anh::thu_hoi),
    tuyen_ghi!(POST, "/api/v1/tiep-nhan/{id}/hoan-tac", tiep_nhan_hoan_tac::hoan_tac),
    tuyen_ghi!(POST, "/api/v1/dia-ban/{id}/tiep-nhan/don-anh", tiep_nhan_anh::don_anh),
    tuyen_ghi!(POST, "/api/v1/dia-ban/{id}/tiep-nhan/chuyen", tiep_nhan_chuyen::chuyen),
    // Đơn đang mở (tuyen_ghi/don_mo.rs)
    tuyen_ghi!(POST, "/api/v1/dia-ban/{id}/don-mo", don_mo::mo),
    tuyen_ghi!(POST, "/api/v1/don-mo/{id}/anh", don_mo::gui_anh, form TRAN_ANH),
    tuyen_ghi!(DELETE, "/api/v1/don-mo/{id}/anh/{ma}", don_mo::xoa_anh, false),
    tuyen_ghi!(PUT, "/api/v1/don-mo/{id}/ket-qua", don_mo::ket_qua),
    tuyen_ghi!(POST, "/api/v1/don-mo/{id}/dong", don_mo::dong, false),
    // Tripod (tuyen_ghi/tripod.rs, báo lỗi tripod_loi.rs, ảnh của lệnh đơn đang mở tripod_anh.rs — lệnh của hồ sơ ở lại Python)
    tuyen_ghi!(POST, "/api/v1/dia-ban/{id}/tripod/bat", tripod::bat),
    tuyen_ghi!(POST, "/api/v1/dia-ban/{id}/tripod/tat", tripod::tat, false),
    tuyen_ghi!(GET, "/api/v1/dia-ban/{id}/tripod/lenh", tripod::lenh, false),
    tuyen_ghi!(POST, "/api/v1/dia-ban/{id}/tripod/chup", tripod::chup),
    tuyen_ghi!(POST, "/api/v1/tripod/lenh/{ten}/loi", tripod_loi::bao_loi),
    tuyen_ghi!(POST, "/api/v1/tripod/lenh/{ten}/anh", tripod_anh::anh, form TRAN_ANH),
    tuyen_ghi!(PATCH, "/api/v1/ra-soat-dong/{id}", ra_soat::luu),
    tuyen_ghi!(POST, "/api/v1/ra-soat-dong/{id}/chep", ra_soat::them_dong_chep),
    tuyen_ghi!(DELETE, "/api/v1/ra-soat-dong/{id}", ra_soat::xoa_dong, false),
    tuyen_ghi!(PUT, "/api/v1/dia-ban/{id}/dang-lam", ra_soat::dang_lam),
    tuyen_ghi!(DELETE, "/api/v1/dia-ban/{id}/dang-lam", ra_soat::roi_dang_lam, false),
    tuyen_ghi!(POST, "/api/v1/ra-soat-dong/{id}/khoi-phuc", khoi_phuc::khoi_phuc_o),
    tuyen_ghi!(POST, "/api/v1/phien-ocr/{id}/khoi-phuc-dong", khoi_phuc::khoi_phuc_dong),
    tuyen_ghi!(POST, "/api/v1/phien-ocr/{id}/khoi-phuc-luot", khoi_phuc::khoi_phuc_luot),
    tuyen_ghi!(POST, "/api/v1/phien-ocr/{id}/chia-gop/chia", chia_gop::chia),
    tuyen_ghi!(POST, "/api/v1/phien-ocr/{id}/chia-gop/{ten}/ve-tai", chia_gop::cap_ve_tai),
    tuyen_ghi!(PUT, "/api/v1/phien-ocr/{id}/chia-gop/nap", chia_gop::khong_dung, false),
    tuyen_ghi!(POST, "/api/v1/phien-ocr/{id}/chia-gop/so-sanh", chia_gop::so_sanh),
    tuyen_ghi!(POST, "/api/v1/phien-ocr/{id}/chia-gop/ghi", chia_gop::ghi),
    tuyen_ghi!(POST, "/api/v1/quan-tri-dia-ban/tinh", quan_tri_dia_ban::them_tinh),
    tuyen_ghi!(PUT, "/api/v1/quan-tri-dia-ban/tinh", quan_tri_dia_ban::luu_tinh),
    tuyen_ghi!(POST, "/api/v1/quan-tri-dia-ban/kiem-ten", quan_tri_dia_ban::kiem),
    tuyen_ghi!(POST, "/api/v1/quan-tri-dia-ban/tao", quan_tri_dia_ban::tao),
    tuyen_ghi!(PUT, "/api/v1/quan-tri-dia-ban/xa", quan_tri_dia_ban::sua_xa),
    tuyen_ghi!(POST, "/api/v1/quan-tri-dia-ban/thon/kiem", quan_tri_dia_ban::thon_kiem),
    tuyen_ghi!(PUT, "/api/v1/quan-tri-dia-ban/thon", quan_tri_dia_ban::thon_luu),
    tuyen_ghi!(PUT, "/api/v1/quan-tri-dia-ban/to", quan_tri_dia_ban::to_luu),
    tuyen_ghi!(PUT, "/api/v1/quan-tri-dia-ban/quy-doi-to", quan_tri_dia_ban::luu_quy_doi_to),
    tuyen_ghi!(POST, "/api/v1/quan-tri-dia-ban/quy-doi-to/thu", quan_tri_dia_ban::thu_quy_doi_to),
    tuyen_ghi!(PUT, "/api/v1/quan-tri-dia-ban/vbdlis/cau-hinh", quan_tri_dia_ban::sua_vbdlis),
    // tiến độ VBDLIS theo TB (tuyen_ghi/vbdlis_tien_do.rs): POST ghi + GET xem/xuất CSV — cả ba chỉ bật bằng dòng đích danh
    // (CHI_DICH_DANH), `rust ghi *` / `so *` của production không tự bật
    tuyen_ghi!(POST, "/api/v1/dia-ban/{id}/vbdlis/tien-do", vbdlis_tien_do::day_tien_do),
    tuyen_ghi!(GET, "/api/v1/dia-ban/{id}/vbdlis/tien-do", vbdlis_tien_do::xem_tien_do, false),
    tuyen_ghi!(GET, "/api/v1/dia-ban/{id}/vbdlis/tien-do/xuat", vbdlis_tien_do::xuat_csv, tep),
    // trang Quản trị → Hạn lưu (tuyen_ghi/quan_tri_xoa.rs): xem trước Xóa theo hồ sơ (xóa thật ở lại Python), Xóa ảnh đã bàn giao
    tuyen_ghi!(POST, "/api/v1/quan-tri/dia-ban/{id}/xoa-ho-so", quan_tri_xoa::xoa_ho_so),
    tuyen_ghi!(
        POST,
        "/api/v1/quan-tri/dia-ban/{id}/xoa-anh-ban-giao",
        quan_tri_xoa::xoa_anh_ban_giao
    ),
    tuyen_ghi!(POST, "/api/v1/dia-ban/{id}/quan-tri-ban-do/bo", quan_tri_ban_do::tao_bo),
    tuyen_ghi!(PUT, "/api/v1/dia-ban/{id}/quan-tri-ban-do/bo", quan_tri_ban_do::sua_bo),
    tuyen_ghi!(PUT, "/api/v1/dia-ban/{id}/quan-tri-ban-do/bo-chinh", quan_tri_ban_do::dat_bo_chinh),
    tuyen_ghi!(DELETE, "/api/v1/dia-ban/{id}/quan-tri-ban-do/bo", quan_tri_ban_do::bo_bo, false),
    tuyen_ghi!(POST, "/api/v1/dia-ban/{id}/quan-tri-ban-do/doc", quan_tri_ban_do::doc),
    tuyen_ghi!(
        DELETE,
        "/api/v1/dia-ban/{id}/quan-tri-ban-do/to-khong-ro-nguon",
        quan_tri_ban_do::xoa_khong_ro,
        false
    ),
    tuyen_ghi!(POST, "/api/v1/dia-ban/{id}/viec", viec::tao),
    tuyen_ghi!(POST, "/api/v1/viec/nhan", viec::nhan, true, tho),
    tuyen_ghi!(POST, "/api/v1/viec/{id}/huy", viec::huy, false),
    tuyen_ghi!(POST, "/api/v1/viec/{id}/gia-han", viec::gia_han, true, tho),
    tuyen_ghi!(POST, "/api/v1/viec/{id}/xong", viec::xong, true, tho),
    tuyen_ghi!(POST, "/api/v1/viec/{id}/loi", viec::bao_loi, true, tho),
    tuyen_ghi!(POST, "/api/v1/tho/viec/{id}/nhat-ky", tho::nhat_ky, true, tho),
    // máy thợ báo xong việc OCR: phiên, bảng rà soát (gộp ba chiều theo ô), thư mục nguồn (tuyen_ghi/tho_ocr_xong.rs)
    tuyen_ghi!(POST, "/api/v1/tho/viec/{id}/ocr-xong", tho_ocr_xong::ocr_xong, than TRAN_DAY_LEN, tho),
    // máy thợ báo xong việc ảnh một trang Tiếp nhận — CHỈ bản Rust, bản Python không có (tuyen_ghi/tho_anh.rs; GĐ A đẩy ảnh sang máy thợ)
    tuyen_ghi!(POST, "/api/v1/tho/viec/{id}/anh-xong", tho_anh::anh_xong, than TRAN_THAN, tho, chi_rust),
    // máy thợ gửi kết quả việc ảnh chạy song song (GĐ B) — chỉ ghi vào việc, không đổi hồ sơ; CHỈ bản Rust (tuyen_ghi/tho_anh.rs)
    tuyen_ghi!(POST, "/api/v1/tho/viec/{id}/anh-so", tho_anh::anh_so, than TRAN_THAN, tho, chi_rust),
    // máy thợ báo xong việc đọc phiếu kê thửa (`doc_phieu`) — tuyến CHỈ có bản Rust như anh-xong (nhap_don_doc_phieu.rs)
    tuyen_ghi!(POST, "/api/v1/tho/viec/{id}/doc-phieu-xong", nhap_don_doc_phieu::xong, than TRAN_THAN, tho, chi_rust),
    // máy thợ đọc bản đồ báo xong: file kết quả vào cây tệp, tờ vào bảng bản đồ (tuyen_ghi/tho_tep_xong.rs; việc Bước 1 nhường Python)
    tuyen_ghi!(POST, "/api/v1/tho/viec/{id}/tep-xong", tho_tep_xong::tep_xong, than TRAN_DAY_LEN, tho),
    tuyen_ghi!(PUT, "/api/v1/tho/thong-tin", tho::thong_tin, true, tho),
    tuyen_ghi!(POST, "/api/v1/quan-tri/may-tho", tho::cap_khoa),
    // người dùng đưa tệp đã tải lên địa bàn vào hồ sơ quét chờ OCR / cây tệp của bộ bản đồ (tuyen_ghi/tho_cay.rs)
    tuyen_ghi!(PUT, "/api/v1/dia-ban/{id}/ho-so-quet", tho_cay::ho_so_quet, than TRAN_DAY_LEN),
    // trang Chạy bước OCR đưa file .zip hồ sơ quét lên (tuyen_ghi/zip_ho_so_quet.rs) — thân là ZIP, nhận ở đó
    tuyen_ghi!(PUT, "/api/v1/dia-ban/{id}/ho-so-quet/zip", zip_ho_so_quet::khong_dung, false),
    tuyen_ghi!(PUT, "/api/v1/dia-ban/{id}/ban-do/dgn", tho_cay::dgn),
    // trang Chạy bước Excel đưa file TDP lên cây tệp — thân là tệp, nhận ở tuyen_ghi/tep_excel.rs
    tuyen_ghi!(PUT, "/api/v1/dia-ban/{id}/tep-excel", tep_excel::khong_dung, false),
    // xếp việc máy thợ không cần quy tắc Bước 4 / Bước 1 (tuyen_ghi/tho_xep.rs)
    tuyen_ghi!(POST, "/api/v1/dia-ban/{id}/day-len", tho_xep::day_len),
    tuyen_ghi!(POST, "/api/v1/dia-ban/{id}/ocr", tho_ocr::xep_ocr),
    tuyen_ghi!(POST, "/api/v1/dia-ban/{id}/ocr/tao-lai", tho_xep::tao_lai),
    tuyen_ghi!(POST, "/api/v1/dia-ban/{id}/ban-do/doc", tho_xep::doc_ban_do),
    tuyen_ghi!(POST, "/api/v1/dia-ban/{id}/doi-ten/doc", tho_xep::doi_ten_doc),
    tuyen_ghi!(POST, "/api/v1/dia-ban/{id}/doi-ten/doi", tho_xep::doi_ten_doi),
    // Bước 1 trên máy chủ — kiểm lựa chọn, xếp việc (tuyen_ghi/tho_buoc_1.rs; ngữ cảnh ở tuyen/buoc_1.rs)
    tuyen_ghi!(POST, "/api/v1/dia-ban/{id}/buoc-1/kiem", tho_buoc_1::kiem),
    tuyen_ghi!(POST, "/api/v1/dia-ban/{id}/buoc-1", tho_buoc_1::xep_buoc_1),
    // bảng kế hoạch đổi tên theo mã GCN tính lại theo ô sửa (không ghi gì — tuyen_ghi/doi_ten_ke_hoach.rs)
    tuyen_ghi!(POST, "/api/v1/viec/{id}/doi-ten/ke-hoach", doi_ten_ke_hoach::ke_hoach),
    // Sổ bàn giao, xếp việc xuất báo cáo Bước 5 (tuyen_ghi/ban_giao.rs, bao_cao.rs); tải báo cáo / thông báo ở tep/bao_cao.rs
    tuyen_ghi!(POST, "/api/v1/dia-ban/{id}/ban-giao", ban_giao::danh_dau_dia_ban),
    tuyen_ghi!(DELETE, "/api/v1/dia-ban/{id}/ban-giao", ban_giao::bo_danh_dau_dia_ban, false),
    tuyen_ghi!(POST, "/api/v1/bao-cao/{id}/ban-giao", ban_giao::danh_dau_bao_cao),
    tuyen_ghi!(DELETE, "/api/v1/bao-cao/{id}/ban-giao", ban_giao::bo_danh_dau_bao_cao, false),
    tuyen_ghi!(POST, "/api/v1/phien-ocr/{id}/bao-cao", bao_cao::xuat),
    tuyen_ghi!(POST, "/api/v1/dia-ban/{id}/bao-cao-gom", bao_cao::xuat_gom),
    tuyen_ghi!(POST, "/api/v1/dia-ban/{id}/kiem-trung", kiem_trung::kiem),
    tuyen_ghi!(POST, "/api/v1/bao-cao/{id}/ho-so/ve-tai", ve_tai::cap_ve_ho_so, false),
    // Máy quản trị đẩy dữ liệu lên (tuyen_ghi/nhap*.rs)
    tuyen_ghi!(PUT, "/api/v1/nhap/dia-ban", nhap_dia_ban::dia_ban, than TRAN_DAY_LEN),
    tuyen_ghi!(PUT, "/api/v1/nhap/dia-ban/{id}/don", nhap_don_may::so_don, than TRAN_DAY_LEN),
    tuyen_ghi!(POST, "/api/v1/nhap/tep/thieu", nhap::tep_thieu),
    tuyen_ghi!(PUT, "/api/v1/nhap/tep/{ma}", nhap_tep::khong_dung, false),
    tuyen_ghi!(PUT, "/api/v1/nhap/dia-ban/{id}/phien-ocr/{ten}", nhap::phien_ocr),
    tuyen_ghi!(PUT, "/api/v1/nhap/phien-ocr/{id}/ho-so", nhap::ho_so, than TRAN_DAY_LEN),
    tuyen_ghi!(PUT, "/api/v1/nhap/dia-ban/{id}/tien-do-moc", nhap::tien_do_moc, than TRAN_DAY_LEN),
    tuyen_ghi!(PUT, "/api/v1/nhap/dia-ban/{id}/ban-do/bo", nhap::ban_do_bo, than TRAN_DAY_LEN),
    tuyen_ghi!(POST, "/api/v1/nhap/dia-ban/{id}/ban-do/to-khac", nhap::to_khac, than TRAN_DAY_LEN),
    tuyen_ghi!(PUT, "/api/v1/nhap/dia-ban/{id}/ban-do/to", nhap::ban_do_to, than TRAN_DAY_LEN),
    tuyen_ghi!(PUT, "/api/v1/nhap/dia-ban/{id}/ho-so-quet", nhap::ho_so_quet, than TRAN_DAY_LEN),
    tuyen_ghi!(PUT, "/api/v1/nhap/dia-ban/{id}/tep", nhap::tep_dia_ban, than TRAN_DAY_LEN),
    tuyen_ghi!(PUT, "/api/v1/nhap/dia-ban/{id}/da-lam", nhap_da_lam::da_lam, than TRAN_DAY_LEN),
    tuyen_ghi!(PUT, "/api/v1/nhap/dia-ban/{id}/ban-giao", nhap_ban_giao::ban_giao, than TRAN_DAY_LEN),
    tuyen_ghi!(PUT, "/api/v1/nhap/phien-ocr/{id}/bang/{ten}", nhap_bang_ra_soat::bang_ra_soat, than TRAN_DAY_LEN),
    tuyen_ghi!(GET, "/api/v1/nhap/phien-ocr/{id}/bang/{ten}", nhap_keo_bang::keo, false),
    tuyen_ghi!(PUT, "/api/v1/nhap/dia-ban/{id}/ban-do/phan-loai", nhap_phan_loai::phan_loai, than TRAN_DAY_LEN),
    tuyen_ghi!(PUT, "/api/v1/nhap/dia-ban/{id}/so-theo-doi", nhap_so_theo_doi::so_theo_doi, than TRAN_DAY_LEN),
    tuyen_ghi!(PUT, "/api/v1/nhap/dia-ban/{id}/bao-cao", nhap_bao_cao::bao_cao, than TRAN_DAY_LEN),
    // Báo cáo ngày (tuyen_ghi/bao_cao_ngay.rs) — Google Sheet / chia sẻ ở tuyen_ghi/google_sheet.rs
    tuyen_ghi!(GET, "/api/v1/dia-ban/{id}/bao-cao-ngay/tai-file", bao_cao_ngay::tai_file, false),
    tuyen_ghi!(POST, "/api/v1/dia-ban/{id}/bao-cao-ngay/tao-file", bao_cao_ngay::tao_file, false),
    tuyen_ghi!(PUT, "/api/v1/dia-ban/{id}/bao-cao-ngay/nhap-tay", bao_cao_ngay::nhap_tay),
    tuyen_ghi!(PUT, "/api/v1/dia-ban/{id}/bao-cao-ngay/ky-theo-doi", bao_cao_ngay::ky_theo_doi),
    tuyen_ghi!(POST, "/api/v1/dia-ban/{id}/bao-cao-ngay/cap-nhat", bao_cao_ngay::cap_nhat, false),
    // lặt vặt: xuất Excel nhật ký (GET có ghi nhật ký), chụp mốc Tiến độ
    tuyen_ghi!(GET, "/api/v1/nhat-ky/xuat", nhat_ky_xuat::xuat, tep),
    tuyen_ghi!(POST, "/api/v1/tien-do/moc", tien_do_moc::chup, false),
    // Nhập đơn — dựng giấy (tuyen_ghi/nhap_don_giay.rs), phiên ảnh, mở đơn đã lưu / dựng đơn (nhap_don_luu.rs), lưu vào hồ sơ đơn ĐKĐĐ (nhap_don_ho_so.rs)
    tuyen_ghi!(POST, "/api/v1/dia-ban/{id}/nhap-don/xem-truoc", nhap_don_giay::xem_truoc, than tep),
    tuyen_ghi!(POST, "/api/v1/dia-ban/{id}/nhap-don/word", nhap_don_giay::word, than tep),
    tuyen_ghi!(POST, "/api/v1/dia-ban/{id}/nhap-don/pdf", nhap_don_giay::pdf, than tep),
    tuyen_ghi!(POST, "/api/v1/dia-ban/{id}/nhap-don/thua", nhap_don_giay::thua, than tep),
    tuyen_ghi!(
        GET,
        "/api/v1/dia-ban/{id}/nhap-don/da-luu/{id}/word",
        nhap_don_giay::word_da_luu,
        tep
    ),
    tuyen_ghi!(GET, "/api/v1/dia-ban/{id}/nhap-don/phien", nhap_don_phien::hoi, tep),
    tuyen_ghi!(POST, "/api/v1/dia-ban/{id}/nhap-don/phien", nhap_don_phien::mo, than tep),
    tuyen_ghi!(POST, "/api/v1/dia-ban/{id}/nhap-don/anh", nhap_don_anh::nap, form TRAN_ANH, tep),
    tuyen_ghi!(POST, "/api/v1/dia-ban/{id}/nhap-don/phieu-ke-thua", nhap_don_phieu::phieu, than tep),
    tuyen_ghi!(POST, "/api/v1/dia-ban/{id}/nhap-don/phieu-ke-thua/pdf", nhap_don_phieu::pdf, than tep),
    tuyen_ghi!(POST, "/api/v1/dia-ban/{id}/nhap-don/phieu-ke-thua/word", nhap_don_phieu::word, than tep),
    // đọc phiếu đã ghi: bản Rust xếp việc doc_phieu cho máy thợ (202 {viec}) — chỉ bật bằng dòng đích danh (CHI_DICH_DANH)
    tuyen_ghi!(POST, "/api/v1/dia-ban/{id}/nhap-don/phieu-ke-thua/doc", nhap_don_doc_phieu::doc, form TRAN_ANH),
    tuyen_ghi!(POST, "/api/v1/dia-ban/{id}/nhap-don/mo-da-luu", nhap_don_luu::mo_da_luu, than tep),
    tuyen_ghi!(POST, "/api/v1/dia-ban/{id}/nhap-don/dung-don", nhap_don_luu::dung_don, than tep),
    tuyen_ghi!(POST, "/api/v1/dia-ban/{id}/nhap-don/luu-ho-so", nhap_don_ho_so::luu_ho_so),
    // Chỉ in CCCD (tuyen_ghi/nhap_don_chi_in.rs): ảnh mặt thẻ đã cắt, PDF mỗi người một trang, Lưu kèm người — cả ba chỉ bật
    // bằng dòng đích danh (CHI_DICH_DANH), `rust ghi *` / `so *` của production không tự bật
    tuyen_ghi!(GET, "/api/v1/dia-ban/{id}/nhap-don/anh-the/{ten}", nhap_don_chi_in::anh_the, tep),
    tuyen_ghi!(POST, "/api/v1/dia-ban/{id}/nhap-don/chi-in-cccd/pdf", nhap_don_chi_in::pdf, than tep),
    tuyen_ghi!(POST, "/api/v1/dia-ban/{id}/nhap-don/chi-in-cccd/gan", nhap_don_chi_in::gan),
    // Mở trên Google Sheets + Chia sẻ: Sổ theo dõi theo thôn, Báo cáo ngày, Danh sách phân loại (tuyen_ghi/google_sheet.rs)
    tuyen_ghi!(POST, "/api/v1/dia-ban/{id}/so-theo-doi/google-sheet", google_sheet::so_mo, false),
    tuyen_ghi!(GET, "/api/v1/dia-ban/{id}/so-theo-doi/chia-se", google_sheet::so_xem, false),
    tuyen_ghi!(POST, "/api/v1/dia-ban/{id}/so-theo-doi/chia-se", google_sheet::so_them),
    tuyen_ghi!(DELETE, "/api/v1/dia-ban/{id}/so-theo-doi/chia-se", google_sheet::so_bo, false),
    tuyen_ghi!(POST, "/api/v1/dia-ban/{id}/bao-cao-ngay/google-sheet", google_sheet::bcn_mo, false),
    tuyen_ghi!(GET, "/api/v1/dia-ban/{id}/bao-cao-ngay/chia-se", google_sheet::bcn_xem, false),
    tuyen_ghi!(POST, "/api/v1/dia-ban/{id}/bao-cao-ngay/chia-se", google_sheet::bcn_them),
    tuyen_ghi!(DELETE, "/api/v1/dia-ban/{id}/bao-cao-ngay/chia-se", google_sheet::bcn_bo, false),
    tuyen_ghi!(POST, "/api/v1/dia-ban/{id}/buoc-1/google-sheet", google_sheet::pl_mo),
    tuyen_ghi!(GET, "/api/v1/dia-ban/{id}/buoc-1/google-sheet/chia-se", google_sheet::pl_xem, false),
    tuyen_ghi!(POST, "/api/v1/dia-ban/{id}/buoc-1/google-sheet/chia-se", google_sheet::pl_them),
    tuyen_ghi!(
        DELETE,
        "/api/v1/dia-ban/{id}/buoc-1/google-sheet/chia-se",
        google_sheet::pl_bo,
        false
    ),
];

/// Tuyến GET có trong bảng này (GET có ghi CSDL — lượt chờ lệnh tripod): công tắc coi là tuyến ghi (mặc định Python, `so` → Python).
/// Tuyến ghi chỉ bật bằng dòng đích danh `rust <tuyến>` trong file công tắc, không theo `rust ghi *` (cong_tac.rs):
/// - đọc phiếu kê thửa: bản Rust trả lời KHÁC DẠNG bản Python (xếp việc cho máy thợ thay vì làm ngay) — bật sau khi đã cài máy thợ;
/// - nạp ảnh Nhập đơn: bật thì trang web đổi cách gửi (cắt thẻ + vùng QR, HEADER_ANH_DON) — người dùng chốt 02/12/2026 chỉ bật sau
///   khi đo trên điện thoại thật tỉ lệ đọc được mã QR không kém bản Python;
/// - sheet TDP trên Drive (mở file + đồng bộ hai chiều, lát 3 gỡ Python 24/12/2026): bản Rust ghi thẳng file sheet thật
///   qua service account — chỉ bật từng tuyến bằng dòng đích danh sau khi đẩy thử có kiểm chứng trên sheet thật (#1290),
///   không theo `rust ghi *` / `rust *`.
/// - tiến độ VBDLIS (đẩy/xem/xuất CSV, 24/12/2026): parity với bản Python nhưng chưa đo trên dữ liệu thật — Walter chốt bật
///   đích danh từng tuyến sau khi đo, `rust ghi *` / `so *` của production không tự bật (GET ở bảng này nên `so *` cũng
///   không chạy kèm; tên file CSV mang giờ nên so kèm cũng nhiễu);
/// - Chỉ in CCCD (ảnh mặt thẻ / PDF / Lưu kèm người, #1767): parity với bản Python nhưng chưa đo trên dữ liệu thật — Walter
///   chốt bật đích danh từng tuyến sau khi đo; lượt Lưu kèm người bản Rust nhường Python xử lý/đọc lại thẻ (nhap_don_chi_in.rs).
pub const CHI_DICH_DANH: &[&str] = &[
    "POST /api/v1/dia-ban/{id}/nhap-don/phieu-ke-thua/doc",
    "POST /api/v1/dia-ban/{id}/nhap-don/anh",
    "GET /api/v1/dia-ban/{id}/ban-do/sheet-drive",
    "POST /api/v1/dia-ban/{id}/ban-do/dong-bo-sheet",
    "POST /api/v1/dia-ban/{id}/vbdlis/tien-do",
    "GET /api/v1/dia-ban/{id}/vbdlis/tien-do",
    "GET /api/v1/dia-ban/{id}/vbdlis/tien-do/xuat",
    "GET /api/v1/dia-ban/{id}/nhap-don/anh-the/{ten}",
    "POST /api/v1/dia-ban/{id}/nhap-don/chi-in-cccd/pdf",
    "POST /api/v1/dia-ban/{id}/nhap-don/chi-in-cccd/gan",
];

pub fn la_get_ghi(ten: &str) -> bool {
    ten.starts_with("GET ") && BANG.iter().any(|t| t.ten == ten)
}

/// Tuyến ghi khớp phương thức + đường dẫn (nguyên văn) → (chỗ trong BANG, các số `{id}`, phần `{ma}`).
pub fn tim<'d>(pt: &Method, duong: &'d str) -> Option<(usize, Vec<i64>, Option<&'d str>)> {
    BANG.iter().enumerate().filter(|(_, t)| t.phuong_thuc == pt).find_map(|(i, t)| {
        let (so, ma) = khop(t.duong, duong)?;
        Some((i, so, ma))
    })
}

fn khop<'d>(mau: &str, duong: &'d str) -> Option<(Vec<i64>, Option<&'d str>)> {
    let mut so = Vec::new();
    let mut ten = None;
    let mut vi_tri = 0; // đầu đoạn đang xét trong `duong`
    for m in mau.split('/') {
        let con = duong.get(vi_tri..)?;
        if m == "{ma}" {
            let hop = |b: u8| b.is_ascii_lowercase() || b.is_ascii_digit() || b == b'_' || b == b'/';
            return (!con.is_empty() && con.bytes().all(hop)).then_some((so, Some(con)));
        }
        let doan = con.split('/').next()?;
        match m {
            "{id}" => so.push(so_thuan(doan)?),
            "{ten}" => ten = Some(ten_thuan(doan)?),
            _ if m == doan => {}
            _ => return None,
        }
        vi_tri += doan.len() + 1;
    }
    (vi_tri == duong.len() + 1).then_some((so, ten))
}

/// Đoạn `{ten}`: chỉ chữ cái / chữ số ASCII, `_`, `.`, `-` (không có `%` — đường dẫn chưa giải mã giống hệt bản FastAPI đọc), không phải
/// "." / "..".
fn ten_thuan(s: &str) -> Option<&str> {
    let hop = |b: u8| b.is_ascii_alphanumeric() || matches!(b, b'_' | b'.' | b'-');
    (!s.is_empty() && s != "." && s != ".." && s.bytes().all(hop)).then_some(s)
}

/// Như tuyen::so_thuan: số viết bằng chữ số thường, vừa bigint; dạng khác pydantic tự hiểu, để Python đọc.
fn so_thuan(s: &str) -> Option<i64> {
    (!s.is_empty() && s.len() <= 18 && s.bytes().all(|b| b.is_ascii_digit()))
        .then(|| s.parse().ok())
        .flatten()
}

/// Header cửa gắn vào MỌI trả lời khi `POST /api/v1/dia-ban/{id}/nhap-don/anh` đang chạy bản Rust theo file công tắc (người dùng chốt
/// 02/12/2026 "giữ ảnh gốc tới khi bật Rust"): trang web chỉ cắt thẻ + gửi vùng mã QR khi thấy header này (`api/anh-don.ts`); không có
/// (bản Python đứng một mình, hay dòng công tắc chưa bật) thì gửi ảnh chụp gốc như trước.
pub const HEADER_ANH_DON: header::HeaderName = header::HeaderName::from_static("x-banin-anh-don");
const TEN_NAP_ANH: &str = "POST /api/v1/dia-ban/{id}/nhap-don/anh";

/// Tuyến nạp ảnh của Nhập đơn đang chạy bản Rust (file công tắc đọc lại khi đổi — không cần khởi động lại cửa).
pub fn nap_anh_rust(app: &UngDung) -> bool {
    static I: std::sync::OnceLock<Option<usize>> = std::sync::OnceLock::new();
    I.get_or_init(|| BANG.iter().position(|t| t.ten == TEN_NAP_ANH))
        .is_some_and(|i| app.cong_tac.che_do(tuyen::BANG.len() + i) == crate::cong_tac::CheDo::Rust)
}

/// Yêu cầu không phải GET: tuyến ghi đang bật thì bản Rust làm, còn lại (kể cả chế độ `so`) chuyển Python.
pub async fn xu_ly(app: Arc<UngDung>, yeu_cau: Request<Body>) -> Response<Body> {
    let Some((i, so, ma)) = tim(yeu_cau.method(), yeu_cau.uri().path()) else {
        return chuyen_tiep::chuyen(&app, yeu_cau).await;
    };
    let ma = ma.map(str::to_string);
    let chi_rust = BANG.get(i).is_some_and(|t| t.chi_rust);
    if !chi_rust && app.cong_tac.che_do(tuyen::BANG.len() + i) != crate::cong_tac::CheDo::Rust {
        return chuyen_tiep::chuyen(&app, yeu_cau).await;
    }
    if let Some(t) = BANG.get(i).filter(|t| dang_nhap_vao::la_tuyen(t.ten)) {
        return dang_nhap_vao::xu_ly(&app, yeu_cau, t.ten).await; // không cần phiên, đếm lần gọi mỗi IP
    }
    if BANG.get(i).is_some_and(|t| t.ten == nhap_tep::TEN) {
        return nhap_tep::xu_ly(&app, yeu_cau, ma.as_deref().unwrap_or_default()).await; // thân dạng luồng, không gom
    }
    if BANG.get(i).is_some_and(|t| t.ten == tep_excel::TEN) {
        return tep_excel::xu_ly(&app, yeu_cau, so.first().copied()).await;
    }
    if BANG.get(i).is_some_and(|t| t.ten == don_tep::TEN) {
        return don_tep::xu_ly(&app, yeu_cau, so.first().copied(), ma.as_deref().unwrap_or_default()).await;
    }
    if BANG.get(i).is_some_and(|t| t.ten == zip_ho_so_quet::TEN) {
        return zip_ho_so_quet::xu_ly(&app, yeu_cau, so.first().copied()).await; // thân là ZIP, không gom
    }
    if BANG.get(i).is_some_and(|t| t.ten == chia_gop::TEN) {
        return chia_gop::xu_ly(&app, yeu_cau, so.first().copied()).await; // thân là .xlsx, không gom
    }
    let (dau, than) = yeu_cau.into_parts();
    // không có Authorization / cookie phiên thì trần của bản Python là 1 MB (bao_mat.TRAN_KHONG_DANG_NHAP): lớn hơn thì chuyển để Python
    // trả 413
    let tran = BANG.get(i).map_or(TRAN_THAN, |t| t.tran_than);
    let tran = if crate::xac_thuc::co_phien(&dau.headers) {
        tran
    } else {
        tran.min(TRAN_THAN)
    };
    let than = match doc_than(than, &dau, tran).await {
        Ok(b) => b,
        Err(DocThan::Nhuong(_)) if chi_rust => return chua_xu_ly_duoc(&app, &dau),
        Err(DocThan::Nhuong(con)) => return chuyen_tiep::chuyen(&app, Request::from_parts(dau, con)).await,
        Err(DocThan::Ngat) => {
            return tra_loi::loi(&app, &dau.headers, StatusCode::BAD_REQUEST, "du_lieu_sai", "Yêu cầu không hợp lệ.");
        }
    };
    match chay(&app, i, so, ma.as_deref(), &dau, &than).await {
        Some(tl) => tl,
        None if chi_rust => chua_xu_ly_duoc(&app, &dau),
        None => chuyen_tiep::chuyen(&app, Request::from_parts(dau, Body::from(than))).await,
    }
}

/// Tuyến chỉ-Rust gặp chỗ tuyến thường nhường Python (thân quá trần / JSON lạ trước xác thực, CSDL quá giờ, dạng dữ liệu bản Rust không
/// chắc): không có bản Python để chuyển — 503, giao dịch đã bỏ, gửi lại sau.
fn chua_xu_ly_duoc(app: &UngDung, dau: &Parts) -> Response<Body> {
    tra_loi::loi(
        app,
        &dau.headers,
        StatusCode::SERVICE_UNAVAILABLE,
        "chua_xu_ly_duoc",
        "Máy chủ chưa xử lý được yêu cầu này — gửi lại sau.",
    )
}

enum DocThan {
    /// Quá trần: thân để chuyển nguyên (phần đã đọc + phần còn lại).
    Nhuong(Body),
    /// Phía gọi ngắt giữa chừng.
    Ngat,
}

async fn doc_than(mut than: Body, dau: &Parts, tran: usize) -> Result<Bytes, DocThan> {
    let dai = dau
        .headers
        .get(header::CONTENT_LENGTH)
        .and_then(|v| v.to_str().ok())
        .and_then(|v| v.trim().parse::<u64>().ok());
    if dai.is_some_and(|d| d > tran as u64) {
        return Err(DocThan::Nhuong(than));
    }
    let mut gom: Vec<u8> = Vec::new();
    while let Some(khuc) = std::future::poll_fn(|cx| Pin::new(&mut than).poll_frame(cx)).await {
        let Ok(f) = khuc else { return Err(DocThan::Ngat) };
        if let Some(b) = f.data_ref() {
            gom.extend_from_slice(b);
            if gom.len() > tran {
                return Err(DocThan::Nhuong(Body::new(NoiThan {
                    dau: Some(Bytes::from(gom)),
                    con: than,
                })));
            }
        }
    }
    Ok(Bytes::from(gom))
}

/// Phần thân đã đọc rồi tới phần còn lại.
struct NoiThan {
    dau: Option<Bytes>,
    con: Body,
}

impl http_body::Body for NoiThan {
    type Data = Bytes;
    type Error = axum::Error;

    fn poll_frame(mut self: Pin<&mut Self>, cx: &mut Context<'_>) -> Poll<Option<Result<Frame<Bytes>, axum::Error>>> {
        if let Some(b) = self.dau.take() {
            return Poll::Ready(Some(Ok(Frame::data(b))));
        }
        Pin::new(&mut self.con).poll_frame(cx)
    }

    fn is_end_stream(&self) -> bool {
        self.dau.is_none() && self.con.is_end_stream()
    }

    fn size_hint(&self) -> SizeHint {
        let mut h = self.con.size_hint();
        let them = self.dau.as_ref().map_or(0, |b| b.len() as u64);
        h.set_lower(h.lower().saturating_add(them));
        if let Some(t) = h.upper() {
            h.set_upper(t.saturating_add(them));
        }
        h
    }
}

/// Trả lời của tuyến ghi, đã sẵn sàng gửi sau commit.
pub struct TraLoi {
    status: StatusCode,
    than: Vec<u8>,
    /// Lần gửi lại cùng Idempotency-Key: trả phản hồi đã lưu.
    phat_lai: bool,
    /// Lỗi chủ động mà thân phải giữ thứ tự khóa (Loi::Api mang serde_json::Value, xếp lại khóa): trả lời nhưng rollback.
    huy: bool,
    /// Phần chạy SAU commit, ngoài hạn [`HAN_TUYEN`] (lượt chờ của tripod) — trả lời thật là kết quả của nó. Khách ngắt thì bị bỏ giữa
    /// chừng như mọi tương lai của yêu cầu; việc phải làm cho xong dù khách đã đi thì tự `tokio::spawn`.
    sau: Option<Sau>,
}

/// Phần sau commit của một tuyến: → (mã, thân JSON). Lỗi chủ động thì trả lỗi đó; lỗi khác (CSDL…) thì 500 như bản Python — đã commit,
/// không chuyển sang Python được nữa.
pub type Sau = Pin<Box<dyn Future<Output = Kq<(StatusCode, Vec<u8>)>> + Send + 'static>>;

/// Chạy tuyến → trả lời, hoặc None khi phải nhường Python (đã rollback, đã ghi nhật ký).
async fn chay(app: &UngDung, i: usize, so: Vec<i64>, ma: Option<&str>, dau: &Parts, than: &[u8]) -> Option<Response<Body>> {
    let t = BANG.get(i)?;
    if t.co_than
        && let Err(Loi::Nhuong(vi)) = than::json_hong_truoc_xac_thuc(dau, than)
    {
        ghi!("{} nhường Python: {vi}", t.ten);
        return None;
    }
    if t.form
        && let Err(Loi::Nhuong(vi)) = nhieu_phan::hong_truoc_xac_thuc(&dau.headers, than)
    {
        ghi!("{} nhường Python: {vi}", t.ten);
        return None;
    }
    // phần trước commit quá HAN_TUYEN thì bỏ (rollback), nhường Python; câu SQL đang chạy cũng bị PostgreSQL hủy (statement_timeout)
    let ly_do = match tokio::time::timeout(HAN_TUYEN, truoc_commit(app, t, so, ma, dau, than)).await {
        Ok(Ok((gd, tl))) if tl.huy => {
            let _ = gd.rollback().await;
            return Some(tra_loi::cua_tuyen(app, dau, tl.status, tl.than));
        }
        Ok(Ok((gd, tl))) => {
            return Some(match gd.commit().await {
                Ok(()) if tl.sau.is_some() => match sau_commit(app, dau, t, tl.sau).await {
                    Some(r) => r,
                    None => {
                        ghi!(
                            "{} nhường Python sau commit (chưa làm lệnh ghi nào Python làm lại thành khác)",
                            t.ten
                        );
                        return None;
                    }
                },
                Ok(()) if t.tep && tl.status.is_success() && !tl.phat_lai => tra_loi_tep(app, dau, tl.status, &tl.than),
                Ok(()) => {
                    let mut r = tra_loi::cua_tuyen(app, dau, tl.status, tl.than);
                    if tl.phat_lai {
                        r.headers_mut().insert("idempotent-replayed", HeaderValue::from_static("true"));
                    }
                    if t.ten == bao_cao_ngay::TAI_FILE {
                        bao_cao_ngay::dau_tep(&mut r); // Response(nd, media_type=xlsx, Content-Disposition)
                    }
                    if tl.status == StatusCode::NO_CONTENT {
                        r.headers_mut().remove(header::CONTENT_TYPE); // Response(status_code=204) của Starlette: không thân, không kiểu
                    }
                    r
                }
                Err(e) => loi_500(app, dau, t.ten, &format!("commit hỏng ({})", loai_csdl(&e))),
            });
        }
        Ok(Err(Loi::Api { status, than })) => return Some(tra_loi::cua_tuyen(app, dau, status, than.to_string().into_bytes())),
        Ok(Err(Loi::Nhuong(vi))) => vi.to_string(),
        Ok(Err(Loi::Csdl(e))) => format!("CSDL — {}", loai_csdl(&e)),
        Err(_) => "quá giờ".to_string(),
    };
    ghi!("{} nhường Python: {ly_do}", t.ten);
    None
}

/// Thân dựng bằng [`tra_tep`] → trả lời: các header riêng (thay Content-Type JSON) rồi byte của tệp.
fn tra_loi_tep(app: &UngDung, dau: &Parts, status: StatusCode, than: &[u8]) -> Response<Body> {
    let (mut dau_rieng, mut con) = (Vec::new(), than);
    while let Some(i) = con.iter().position(|b| *b == b'\n') {
        let (dong, sau) = (&con[..i], &con[i + 1..]);
        con = sau;
        if dong.is_empty() {
            break;
        }
        dau_rieng.push(dong);
    }
    let mut r = tra_loi::cua_tuyen(app, dau, status, con.to_vec());
    let mut co_cache = false;
    for dong in dau_rieng {
        let mut tach = dong.splitn(2, |b| *b == b':');
        if let (Some(ten), Some(gt)) = (tach.next(), tach.next())
            && let (Ok(ten), Ok(gt)) = (header::HeaderName::from_bytes(ten), HeaderValue::from_bytes(gt.trim_ascii()))
        {
            co_cache |= ten == header::CACHE_CONTROL;
            r.headers_mut().insert(ten, gt);
        }
    }
    // bao_mat chỉ gắn no-store cho application/json (#1034): tệp không JSON mà tuyến không tự đặt Cache-Control
    // (PDF in cả ngày) thì bỏ cái gan_du đã gắn lúc thân còn mang kiểu JSON mặc định, khớp bản Python.
    let la_json = r
        .headers()
        .get(header::CONTENT_TYPE)
        .and_then(|v| v.to_str().ok())
        .is_some_and(|v| v.starts_with("application/json"));
    if !co_cache && !la_json {
        r.headers_mut().remove(header::CACHE_CONTROL);
    }
    // bao_mat gắn CSP `sandbox` cho mọi trả lời image/* chưa tự đặt CSP (#1033, bao_mat.CSP_IMAGE) — ở đây Content-Type
    // chỉ thành image/* sau khi header riêng đè lên kiểu JSON mặc định nên phải gắn tại chỗ này (anh-the Chỉ in CCCD #1767).
    let la_anh = r
        .headers()
        .get(header::CONTENT_TYPE)
        .and_then(|v| v.to_str().ok())
        .is_some_and(|v| v.to_ascii_lowercase().starts_with("image/"));
    if la_anh && !r.headers().contains_key(header::CONTENT_SECURITY_POLICY) {
        r.headers_mut()
            .insert(header::CONTENT_SECURITY_POLICY, HeaderValue::from_static("sandbox"));
    }
    r
}

/// Trả lời mà toàn bộ phần còn lại chạy SAU commit, ngoài hạn [`HAN_TUYEN`] (in PDF bằng Chromium tới 60 + 90 giây): giao dịch chỉ đọc /
/// khóa dòng nên commit sớm, nhả khóa. Tuyến trả tệp thì phần sau trả thân dựng bằng [`tra_tep`].
fn tra_sau(sau: Sau) -> TraLoi {
    TraLoi {
        status: StatusCode::OK,
        than: Vec::new(),
        phat_lai: false,
        huy: false,
        sau: Some(sau),
    }
}

/// Trả lời là tệp: `dau` = (tên header viết thường, giá trị không xuống dòng) — Content-Type, Content-Disposition…
fn tra_tep(dau: Vec<(&'static str, String)>, than: Vec<u8>) -> TraLoi {
    let mut b = Vec::with_capacity(than.len() + 256);
    for (ten, gt) in dau {
        b.extend_from_slice(format!("{ten}: {gt}\n").as_bytes());
    }
    b.push(b'\n');
    b.extend_from_slice(&than);
    TraLoi {
        status: StatusCode::OK,
        than: b,
        phat_lai: false,
        huy: false,
        sau: None,
    }
}

/// Phần sau commit trả `Loi::Nhuong(NHUONG_SAU)`: mọi lệnh ghi đã làm đều là loại bản Python làm lại thì không đổi gì (lệnh ghi của xác
/// thực; đồng bộ Sheet theo dấu), nên chuyển nguyên yêu cầu sang Python được — tuyến Google Sheet: dạng lạ gặp lúc dựng Sheet hay đọc
/// danh sách quyền, trước lần cấp / bỏ quyền.
pub(crate) const NHUONG_SAU: &str = "nhường Python sau commit";

/// Chạy phần sau commit của tuyến → trả lời; None khi phần đó nhường ([`NHUONG_SAU`]). Tuyến trả tệp (`tep`): thân thành công dựng bằng
/// [`tra_tep`] (header riêng rồi byte của tệp — in PDF của trang Nhập đơn).
async fn sau_commit(app: &UngDung, dau: &Parts, t: &TuyenGhi, sau: Option<Sau>) -> Option<Response<Body>> {
    let ten = t.ten;
    let Some(sau) = sau else {
        return Some(tra_loi::cua_tuyen(app, dau, StatusCode::NO_CONTENT, Vec::new()));
    };
    Some(match sau.await {
        Ok((status, than)) if t.tep && status.is_success() => tra_loi_tep(app, dau, status, &than),
        Ok((status, than)) => tra_loi::cua_tuyen(app, dau, status, than),
        Err(Loi::Api { status, than }) => tra_loi::cua_tuyen(app, dau, status, than.to_string().into_bytes()),
        Err(Loi::Csdl(e)) => loi_500(app, dau, ten, &loai_csdl(&e)),
        Err(Loi::Nhuong(vi)) if vi == NHUONG_SAU => return None,
        Err(Loi::Nhuong(vi)) => loi_500(app, dau, ten, vi),
    })
}

/// Mở giao dịch, làm mọi thứ trừ commit. Lỗi thì rollback ngay (nhả khóa dòng trước khi Python làm lại).
async fn truoc_commit(
    app: &UngDung,
    t: &TuyenGhi,
    so: Vec<i64>,
    ma: Option<&str>,
    dau: &Parts,
    than: &[u8],
) -> Kq<(Transaction<'static, Postgres>, TraLoi)> {
    let mut gd = crate::csdl::bat_dau(&app.be, &app.so_do).await?;
    match lam(app, t, so, ma, dau, than, &mut gd).await {
        Ok(tl) => Ok((gd, tl)),
        Err(e) => {
            let _ = gd.rollback().await;
            Err(e)
        }
    }
}

async fn lam(app: &UngDung, t: &TuyenGhi, so: Vec<i64>, ma: Option<&str>, dau: &Parts, than: &[u8], kn: &mut PgConnection) -> Kq<TraLoi> {
    let (ai, phien_id, tho) = xac_thuc::vao_ghi(app, dau, &mut *kn, t.cho_tho).await?;
    dat_ngu_canh(&mut *kn, &ai, if tho { "ocr" } else { "tay" }).await?;
    let mut g = Ghi {
        app,
        dau,
        than,
        so,
        ma,
        kn,
        ai,
        phien_id,
        tho,
    };
    (t.lam)(&mut g).await
}

/// lich_su.dat(phien, ai, nguon='ocr' nếu thiết bị máy thợ, không thì 'tay') — biến của giao dịch (set_config(…, true)); lượt mới mỗi yêu cầu.
pub(crate) async fn dat_ngu_canh(kn: &mut PgConnection, ai: &Ai, nguon: &str) -> Kq<()> {
    sqlx::query(
        "SELECT set_config('banin.nguoi_dung_id', $1, true), set_config('banin.email', $2, true),
                set_config('banin.thiet_bi_id', $3, true), set_config('banin.nguon', $5, true), set_config('banin.luot', $4, true),
                set_config('banin.bo_them', '', true)",
    )
    .bind(ai.nguoi_id.to_string())
    .bind(&ai.email)
    .bind(ai.thiet_bi_id.to_string())
    .bind(uuid4_hex()?)
    .bind(nguon)
    .execute(kn)
    .await?;
    Ok(())
}

fn ngau_nhien<const N: usize>() -> Kq<[u8; N]> {
    let mut b = [0u8; N];
    getrandom::fill(&mut b).map_err(|_| Loi::Nhuong("không lấy được số ngẫu nhiên"))?;
    Ok(b)
}

/// uuid.uuid4().hex
pub(crate) fn uuid4_hex() -> Kq<String> {
    let mut b = ngau_nhien::<16>()?;
    b[6] = (b[6] & 0x0f) | 0x40;
    b[8] = (b[8] & 0x3f) | 0x80;
    Ok(b.iter().map(|x| format!("{x:02x}")).collect())
}

/// Commit hỏng (mất kết nối, ràng buộc hoãn), lỗi ở phần sau commit: như lỗi không lường trước của bản Python (loi.py) — 500 kèm mã lỗi
/// để tra nhật ký.
fn loi_500(app: &UngDung, dau: &Parts, ten: &str, vi: &str) -> Response<Body> {
    let ma = ma_loi();
    ghi!("lỗi {ma} · {ten}: {vi}");
    tra_loi::cua_tuyen(app, dau, StatusCode::INTERNAL_SERVER_ERROR, than_500(&ma).to_string().into_bytes())
}

/// Mã lỗi ngẫu nhiên (loi._ma_loi).
fn ma_loi() -> String {
    ngau_nhien::<6>()
        .unwrap_or_default()
        .iter()
        .map(|b| char::from(CHU_MA.get(usize::from(*b) % CHU_MA.len()).copied().unwrap_or(b'X')))
        .collect()
}

fn than_500(ma: &str) -> serde_json::Value {
    serde_json::json!({
        "loi": format!("Máy chủ gặp lỗi không lường trước — mã lỗi {ma}"),
        "ma": "loi_chuong_trinh",
        "ma_loi": ma,
    })
}

/// Thân của [`loi_500`] cho tuyến tệp có ghi (tep::chay): commit hỏng sau khi đã ghi.
pub(crate) fn than_loi_500(vi: &str) -> Vec<u8> {
    let ma = ma_loi();
    ghi!("lỗi {ma} · {vi}");
    than_500(&ma).to_string().into_bytes()
}

/// Một yêu cầu ghi đang chạy trong giao dịch của nó.
pub struct Ghi<'a> {
    pub app: &'a UngDung,
    pub dau: &'a Parts,
    than: &'a [u8],
    so: Vec<i64>,
    ma: Option<&'a str>,
    pub kn: &'a mut PgConnection,
    pub ai: Ai,
    pub phien_id: i64,
    /// Người gọi là thiết bị máy thợ (`thiet_bi.loai = 'tho'`).
    pub tho: bool,
}

/// Idempotency-Key của yêu cầu (dong_bo.YeuCauLap): khóa + băm phương thức, đường, thân; id chỗ đã giữ.
pub struct Lap {
    khoa: Option<String>,
    bam: String,
    id: Option<i64>,
}

impl<'a> Ghi<'a> {
    fn id(&self) -> Kq<i64> {
        self.so.first().copied().ok_or(Loi::Nhuong("thiếu id"))
    }

    fn ma(&self) -> Kq<&'a str> {
        self.ma.ok_or(Loi::Nhuong("thiếu mã"))
    }

    /// Thân JSON của tuyến có tham số thân là một mô hình pydantic.
    fn than(&self) -> Kq<Than> {
        Than::doc(self.dau, self.than)
    }

    /// Tham số truy vấn kiểu int bắt buộc (FastAPI lấy giá trị cuối khi lặp). Thiếu → lỗi 422 của trường; dạng khác số thường → Python.
    fn so_truy_van(&self, ten: &'static str, than: &mut Than) -> Kq<i64> {
        let gt = form_urlencoded::parse(self.dau.uri.query().unwrap_or_default().as_bytes())
            .filter(|(k, _)| k == ten)
            .last()
            .map(|(_, v)| v.into_owned());
        match gt {
            None => {
                than.sai(ten);
                Ok(0)
            }
            Some(v) => so_thuan(&v)
                .filter(|s| i32::try_from(*s).is_ok())
                .ok_or(Loi::Nhuong("tham số không phải số thường")),
        }
    }

    /// dong_bo.doc_khoa_lap (dependency): đọc header, kiểm độ dài.
    fn doc_khoa_lap(&self) -> Kq<Lap> {
        let Some(v) = self.dau.headers.get(HEADER_KHOA_LAP) else {
            return Ok(Lap {
                khoa: None,
                bam: String::new(),
                id: None,
            });
        };
        let khoa = v.to_str().map_err(|_| Loi::Nhuong("Idempotency-Key không phải ASCII"))?;
        let khoa = khoa.trim_matches([' ', '\t']);
        if khoa.is_empty() || khoa.len() > KHOA_LAP_TOI_DA {
            let cau = format!("Idempotency-Key phải có 1–{KHOA_LAP_TOI_DA} ký tự.");
            return Err(api(StatusCode::UNPROCESSABLE_ENTITY, "du_lieu_sai", &cau, None));
        }
        // Băm tăng dần (#1029): nối đầu băm + thân sao chép cả thân (tới 64 MB ở tuyến TRAN_DAY_LEN) chỉ để băm.
        let dau_bam = format!("{} {}\n", self.dau.method, self.dau.uri.path());
        Ok(Lap {
            khoa: Some(khoa.to_string()),
            bam: bam_hex_phan(&[dau_bam.as_bytes(), self.than]),
            id: None,
        })
    }

    /// dong_bo.lap_lai: gửi lại thì → phản hồi lần đầu; lần đầu thì giữ chỗ khóa (chờ ở ràng buộc duy nhất nếu lần khác đang làm).
    async fn lap_lai(&mut self, lap: &mut Lap) -> Kq<Option<TraLoi>> {
        let Some(khoa) = &lap.khoa else { return Ok(None) };
        let nd = self.ai.nguoi_id;
        sqlx::query("DELETE FROM khoa_lap WHERE nguoi_dung_id = $1 AND tao_luc < now() - interval '2 days'")
            .bind(nd)
            .execute(&mut *self.kn)
            .await?;
        lap.id = sqlx::query_scalar(
            "INSERT INTO khoa_lap (nguoi_dung_id, khoa, bam_than, ma_http) VALUES ($1, $2, $3, 0)
             ON CONFLICT (nguoi_dung_id, khoa) DO NOTHING RETURNING id",
        )
        .bind(nd)
        .bind(khoa)
        .bind(&lap.bam)
        .fetch_optional(&mut *self.kn)
        .await?;
        if lap.id.is_some() {
            return Ok(None);
        }
        let cu = sqlx::query("SELECT bam_than, ma_http, than_phan_hoi::text AS than FROM khoa_lap WHERE nguoi_dung_id = $1 AND khoa = $2")
            .bind(nd)
            .bind(khoa)
            .fetch_one(&mut *self.kn)
            .await?;
        if cu.try_get::<String, _>("bam_than")? != lap.bam {
            let cau = "Khóa gửi lại này đã dùng cho một thao tác khác — app phải sinh khóa mới cho mỗi thao tác.";
            return Err(api(StatusCode::UNPROCESSABLE_ENTITY, "khoa_lap_khac", cau, None));
        }
        let ma: i32 = cu.try_get("ma_http")?;
        let status = u16::try_from(ma)
            .ok()
            .and_then(|m| StatusCode::from_u16(m).ok())
            .filter(|s| s.as_u16() >= 200)
            .ok_or(Loi::Nhuong("phản hồi đã lưu có mã lạ"))?;
        let than: Option<String> = cu.try_get("than")?;
        Ok(Some(TraLoi {
            status,
            than: than_gon(than.as_deref().unwrap_or("null"))?.into_bytes(),
            phat_lai: true,
            huy: false,
            sau: None,
        }))
    }

    /// dong_bo.tra_loi: lưu phản hồi vào chỗ đã giữ (cùng giao dịch) → trả lời.
    async fn tra_lap<T: Serialize + Sync>(&mut self, lap: &Lap, status: StatusCode, than: &T) -> Kq<TraLoi> {
        if let (Some(_), Some(id)) = (&lap.khoa, lap.id) {
            sqlx::query("UPDATE khoa_lap SET ma_http = $2, than_phan_hoi = $3 WHERE id = $1")
                .bind(id)
                .bind(i32::from(status.as_u16()))
                .bind(Json(than))
                .execute(&mut *self.kn)
                .await?;
        }
        tra(status, than)
    }

    /// nhat_ky.ghi — trước / sau None là JSON null như cột JSONB của bản Python (should_evaluate_none). email, nguon, luot, ma: trigger điền.
    async fn nhat_ky<T: Serialize + Sync, S: Serialize + Sync>(&mut self, viec: NhatKy<'_, T, S>) -> Kq<()> {
        sqlx::query(
            "INSERT INTO nhat_ky (nguoi_dung_id, thiet_bi_id, dia_ban_id, hanh_dong, doi_tuong, doi_tuong_id, truoc, sau)
             VALUES ($1, $2, $3, $4, $5, $6, $7, $8)",
        )
        .bind(self.ai.nguoi_id)
        .bind(self.ai.thiet_bi_id)
        .bind(viec.dia_ban_id)
        .bind(viec.hanh_dong)
        .bind(viec.doi_tuong)
        .bind(viec.doi_tuong_id)
        .bind(Json(viec.truoc))
        .bind(Json(viec.sau))
        .execute(&mut *self.kn)
        .await?;
        Ok(())
    }

    /// dong_bo.phat: khóa tư vấn của giao dịch (giữ tới commit — id sự kiện tăng theo thứ tự commit) rồi thêm sự kiện.
    async fn phat<T: Serialize + Sync>(&mut self, loai: &str, doi_tuong: &str, id: i64, dia_ban_id: i64, du_lieu: &T) -> Kq<()> {
        sqlx::query("SELECT pg_advisory_xact_lock($1)")
            .bind(KHOA_SU_KIEN)
            .execute(&mut *self.kn)
            .await?;
        sqlx::query("INSERT INTO su_kien (dia_ban_id, loai, doi_tuong, doi_tuong_id, du_lieu) VALUES ($1, $2, $3, $4, $5)")
            .bind(dia_ban_id)
            .bind(loai)
            .bind(doi_tuong)
            .bind(id.to_string())
            .bind(Json(du_lieu))
            .execute(&mut *self.kn)
            .await?;
        Ok(())
    }

    /// xac_thuc.kiem_quyen: admin được mọi địa bàn; không thì 403.
    async fn kiem_quyen(&mut self, dia_ban_id: i64, can_sua: bool) -> Kq<()> {
        if self.ai.la_admin() {
            return Ok(());
        }
        let vai: Option<String> = sqlx::query_scalar("SELECT vai FROM quyen_dia_ban WHERE nguoi_dung_id = $1 AND dia_ban_id = $2")
            .bind(self.ai.nguoi_id)
            .bind(dia_ban_id)
            .fetch_optional(&mut *self.kn)
            .await?;
        match vai.as_deref() {
            Some("sua") => Ok(()),
            Some(_) if !can_sua => Ok(()),
            _ if can_sua => Err(cam("Bạn không có quyền sửa ở địa bàn này.")),
            _ => Err(cam("Bạn không có quyền xem ở địa bàn này.")),
        }
    }
}

/// Một dòng nhật ký: `None` ở trước / sau ghi thành JSON null.
struct NhatKy<'a, T, S> {
    hanh_dong: &'a str,
    doi_tuong: &'a str,
    doi_tuong_id: Option<String>,
    truoc: Option<T>,
    sau: Option<S>,
    dia_ban_id: Option<i64>,
}

/// Không có trước / sau (kiểu cho None).
type Rong = ();

/// Phản hồi đã lưu (chữ của JSONB: `", "`, `": "`) → như JSONResponse(cu.than_phan_hoi) của bản Python: json.loads rồi
/// json.dumps(separators=(',', ':'), ensure_ascii=False) — số qua int / float của Python (`1.10` → `1.1`).
fn than_gon(chu: &str) -> Kq<String> {
    fn viet(v: &J, ra: &mut String) -> Kq<()> {
        let chu = |s: &str| serde_json::to_string(s).map_err(|_| Loi::Nhuong("không viết được JSON"));
        match v {
            J::Trong => ra.push_str("null"),
            J::Dung(b) => ra.push_str(if *b { "true" } else { "false" }),
            J::So(s) => ra.push_str(&crate::json_py::chu_so(s)?),
            J::Chu(s) => ra.push_str(&chu(s)?),
            J::Ds(ds) => {
                ra.push('[');
                for (i, x) in ds.iter().enumerate() {
                    if i > 0 {
                        ra.push(',');
                    }
                    viet(x, ra)?;
                }
                ra.push(']');
            }
            J::Dict(ds) => {
                ra.push('{');
                for (i, (k, x)) in ds.iter().enumerate() {
                    if i > 0 {
                        ra.push(',');
                    }
                    ra.push_str(&chu(k)?);
                    ra.push(':');
                    viet(x, ra)?;
                }
                ra.push('}');
            }
        }
        Ok(())
    }
    use crate::json_py::J;
    let mut ra = String::with_capacity(chu.len());
    viet(&J::doc(chu)?, &mut ra)?;
    Ok(ra)
}

fn tra<T: Serialize>(status: StatusCode, than: &T) -> Kq<TraLoi> {
    Ok(TraLoi {
        status,
        than: serde_json::to_vec(than).map_err(|_| Loi::Nhuong("không viết được JSON"))?,
        phat_lai: false,
        huy: false,
        sau: None,
    })
}

/// 409 du_lieu_doi kèm `hien_tai` = bản mới nhất (dong_bo._con_khong), giữ thứ tự khóa của bản ghi (thôn cũ); giao dịch rollback.
fn du_lieu_doi<T: Serialize>(hien: &T) -> Kq<TraLoi> {
    xung_dot(
        "du_lieu_doi",
        "Dữ liệu vừa được người khác sửa — chưa ghi; xem bản mới rồi sửa lại.",
        hien,
    )
}

/// LoiApi(409, ma, cau, hien_tai=…) — thân `{loi, ma, hien_tai}` đúng thứ tự khóa của bản ghi; giao dịch rollback.
fn xung_dot<T: Serialize>(ma: &str, cau: &str, hien: &T) -> Kq<TraLoi> {
    #[derive(Serialize)]
    struct Than<'a, T> {
        loi: &'a str,
        ma: &'a str,
        hien_tai: &'a T,
    }
    let than = Than {
        loi: cau,
        ma,
        hien_tai: hien,
    };
    Ok(TraLoi {
        huy: true,
        ..tra(StatusCode::CONFLICT, &than)?
    })
}

/// Lỗi ràng buộc của CSDL (lớp SQLSTATE 23 — IntegrityError của SQLAlchemy): trùng, khóa ngoại, NOT NULL, CHECK.
fn vi_pham_rang_buoc(e: &sqlx::Error) -> bool {
    matches!(e, sqlx::Error::Database(d) if d.code().is_some_and(|c| c.starts_with("23")))
}

#[cfg(test)]
mod test {
    use super::*;

    #[test]
    fn khop_duong_dan_ghi() {
        let tim = |pt: Method, d| tim(&pt, d).map(|(i, so, ma)| (BANG[i].ten, so, ma));
        assert_eq!(
            tim(Method::PATCH, "/api/v1/thon/12"),
            Some(("PATCH /api/v1/thon/{id}", vec![12], None))
        );
        assert_eq!(
            tim(Method::PUT, "/api/v1/quan-tri/nguoi-dung/3/quyen/bac_ninh/cam_ly"),
            Some(("PUT /api/v1/quan-tri/nguoi-dung/{id}/quyen/{ma}", vec![3], Some("bac_ninh/cam_ly")))
        );
        assert_eq!(tim(Method::POST, "/api/v1/dia-ban"), Some(("POST /api/v1/dia-ban", vec![], None)));
        assert_eq!(
            tim(Method::PUT, "/api/v1/nhap/dia-ban/4/phien-ocr/Phien_2026-11.24"),
            Some(("PUT /api/v1/nhap/dia-ban/{id}/phien-ocr/{ten}", vec![4], Some("Phien_2026-11.24")))
        );
        for (pt, d) in [
            (Method::GET, "/api/v1/thon/12"),
            (Method::PUT, "/api/v1/thon/12"),
            (Method::PATCH, "/api/v1/thon/12/"),
            (Method::PATCH, "/api/v1/thon/-1"),
            (Method::PATCH, "/api/v1/thon/1%32"),
            (Method::POST, "/api/v1/dia-ban/"),
            (Method::POST, "/api/v1/dia-ban/5/thon/x"),
            (Method::PUT, "/api/v1/quan-tri/nguoi-dung/3/quyen/"),
            (Method::PUT, "/api/v1/quan-tri/nguoi-dung/3/quyen/bac_ninh%2Fcam_ly"),
            (Method::PUT, "/api/v1/quan-tri/nguoi-dung/3/quyen/Bac/x"),
            (Method::DELETE, "/api/v1/quan-tri/nguoi-dung/x/quyen/a/b"),
            (Method::POST, "/api/v1/toi"),
            (Method::PUT, "/api/v1/nhap/dia-ban/1/phien-ocr/.."),
            (Method::PUT, "/api/v1/nhap/dia-ban/1/phien-ocr/a%20b"),
            (Method::PUT, "/api/v1/nhap/dia-ban/1/phien-ocr/a/b"),
            (Method::PUT, "/api/v1/nhap/dia-ban/1/phien-ocr/"),
        ] {
            assert_eq!(tim(pt.clone(), d), None, "{pt} {d}");
        }
    }

    #[test]
    fn ten_cong_tac_khong_trung_va_la_tuyen_ghi() {
        let mut ten: Vec<_> = BANG.iter().map(|t| t.ten).collect();
        // GET ở bảng này là GET có ghi (lượt chờ lệnh của tripod): công tắc coi là tuyến ghi; không trùng bảng tuyến đọc
        assert!(ten.iter().all(|t| !t.starts_with("GET ") || la_get_ghi(t)));
        assert!(crate::tuyen::BANG.iter().all(|t| !ten.contains(&t.ten)));
        ten.sort_unstable();
        ten.dedup();
        assert_eq!(ten.len(), BANG.len());
    }

    #[test]
    fn phan_hoi_da_luu_viet_gon_nhu_jsonresponse() {
        let jsonb = r#"{"b": [1, 1.10, -0.0, 100000000000000000000], "a": {"c": "Á \"x\"\n\u0001", "d": null, "e": true}}"#;
        assert_eq!(
            than_gon(jsonb).unwrap(),
            r#"{"b":[1,1.1,-0.0,100000000000000000000],"a":{"c":"Á \"x\"\n\u0001","d":null,"e":true}}"#
        );
        assert_eq!(than_gon("null").unwrap(), "null");
    }

    #[test]
    fn uuid_va_ma_ngau_nhien() {
        let u = uuid4_hex().unwrap();
        assert_eq!((u.len(), &u[12..13]), (32, "4"));
        assert!(matches!(&u[16..17], "8" | "9" | "a" | "b"));
        assert_ne!(u, uuid4_hex().unwrap());
    }

    #[tokio::test]
    async fn than_qua_tran_chuyen_nguyen_ca_phan_da_doc() {
        use futures_util::stream;
        let khuc: Vec<Result<Bytes, std::io::Error>> = vec![Ok(Bytes::from(vec![b'a'; TRAN_THAN])), Ok(Bytes::from_static(b"bc"))];
        let dau = Request::post("/").body(()).unwrap().into_parts().0;
        let Err(DocThan::Nhuong(con)) = doc_than(Body::from_stream(stream::iter(khuc)), &dau, TRAN_THAN).await else {
            panic!("phải nhường");
        };
        let b = axum::body::to_bytes(con, usize::MAX).await.unwrap();
        assert_eq!((b.len(), &b[b.len() - 2..]), (TRAN_THAN + 2, &b"bc"[..]));
        let nho = doc_than(Body::from("{}"), &dau, TRAN_THAN).await.ok().unwrap();
        assert_eq!(&nho[..], b"{}");
    }
}
