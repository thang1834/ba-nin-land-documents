//! Gọi Google từ Rust (bước 1 của kế hoạch ở `rust/thu-nghiem/https/README.md` mục 3): mọi chỗ gọi Google đi qua crate này.
//!
//! - [`Https`]: `reqwest` trên rustls + graviola + `webpki-roots` (không crate nào dựng mã C — dựng chéo musl ARM64 từ Windows được),
//!   HTTP/2, giữ kết nối, trần lượt gọi đồng thời, [`Goc`] thay được để test trỏ máy chủ giả `http://127.0.0.1`.
//! - [`Loi`]: lỗi mạng mang tên lớp lỗi của `requests`; lỗi HTTP mang lý do `error.errors[0].reason`.
//! - [`ThuLai`]: thử lại như `scripts/kho/drive_rest.py`.
//! - [`TokenDichVu`]: access token service account (JWT RS256 tự ký bằng graviola, như `dong_bo_tdp.DriveServiceAccount`).
//! - [`TokenTep`]: access token từ file `authorized_user` của google-auth, tự làm mới; [`Https::gui_token`] = `AuthorizedSession`.
//! - [`KiemIdToken`]: kiểm ID token đăng nhập Google như `google.oauth2.id_token.verify_oauth2_token`.
//! - [`Drive`]: Drive API v3 như `scripts/kho/drive_rest.DriveRest` (lỗi mang lớp và câu của `kho.loi` — [`LoiDrive`]).
//!
//! Bản Python là chuẩn; chỗ khác ghi ở tài liệu từng mô-đun.

pub mod drive;
mod https;
mod id_token;
mod loi;
mod thu_lai;
mod token;
mod token_dich_vu;

pub use drive::{Drive, LoiDrive};
pub use https::{BIEN_GOOGLE_THU, CauHinh, Goc, Https, Method, PhanHoi, TRAN_THAN, YeuCau, cau_hinh_tls, la_may_gia};
pub use id_token::{KiemIdToken, NOI_CAP};
pub use loi::{KieuMang, Loi, LoiIdToken, LoiToken};
pub use thu_lai::{Ngu, ThuLai, loi_http, ly_do, nen_thu_lai, ngu_that};
pub use token::{NguonToken, TokenTep};
pub use token_dich_vu::TokenDichVu;
