//! Ảnh của Tiếp nhận / Nhập đơn bằng Rust thuần (GĐ5 của docs/ke-hoach-rust.md): dò 4 góc trang GCN (`cat_giay.tim_gcn`) và tấm thẻ
//! (`cccd.tim_the`, `cat_giay._the_kin_khung`), `goc_tu_do` máy chủ gọi khi nhận trang, chiều thẻ (`cccd.xoay_the`), làm rõ thẻ
//! (`cccd.lam_ro_the`), đọc QR CCCD (`cccd.doc_qr`), nắn theo 4 góc (`may_chu/nan.nan`), thumbnail / resize của Pillow, mở ảnh + xoay EXIF.
//!
//! Viết lại đúng số học của OpenCV 5 / Pillow 13 (thử nghiệm `rust/thu-nghiem/anh`: 860 ảnh thật cùng kết luận, lệch góc ≤ 0,00017 px).
//! Ảnh vào là điểm ảnh đã giải nén: giải nén JPEG của crate `image` khác libjpeg-turbo (`pil::mo`), nên cầu Python (`crates/py`) nhận
//! điểm ảnh do OpenCV / Pillow giải nén. Chỗ không chắc trùng bản Python thì trả None / `KhongChac` để bản Python làm.

pub mod anh;
pub mod da_giac;
pub mod duong;
pub mod giay;
pub mod grabcut;
pub mod hinh;
pub mod lam_ro;
pub mod lsd;
pub mod mat_na;
pub mod pil;
pub mod qr;
pub mod the;

#[cfg(test)]
mod kiem;

pub use anh::{M8, Mat};
pub use da_giac::Tu;

/// Ảnh vào sai cỡ (số byte khác rộng × cao × kênh, hay rỗng).
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct CoSai;

impl std::fmt::Display for CoSai {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        f.write_str("ảnh sai cỡ")
    }
}

impl std::error::Error for CoSai {}

/// Ảnh `c` kênh từ mảng byte liền (hàng nối hàng).
pub fn tu_byte(d: Vec<u8>, w: usize, h: usize, c: usize) -> Result<M8, CoSai> {
    if w == 0 || h == 0 || c == 0 || w.checked_mul(h).and_then(|n| n.checked_mul(c)) != Some(d.len()) {
        return Err(CoSai);
    }
    Ok(Mat { w, h, c, d })
}

/// `cat_giay.goc_tu_do` trên ảnh BGR đã giải nén: góc [[x, y] × 4] 0–1 theo ảnh (trái trên, theo chiều kim đồng hồ, làm tròn 4 chữ
/// số như `nan.kiem_goc`), None khi không chắc / ảnh đã cắt sẵn. `gt`: trang GT (tấm thẻ), không thì trang GCN.
pub fn goc_tu_do(bgr: &M8, gt: bool) -> Option<Tu> {
    giay::goc_tu_do(bgr, gt)
}

/// Ảnh dải hẹp bản Python ném lỗi ở `goc_tu_do` (thu về còn cạnh 0): người gọi nhường bản Python thay vì nhận None.
pub fn goc_tu_do_nhuong(bgr: &M8, gt: bool) -> bool {
    giay::goc_tu_do_nhuong(bgr, gt)
}

/// `cccd.xoay_the` trên ảnh thẻ BGR đã cắt: số độ xoay theo chiều kim đồng hồ; None khi không chắc trùng bản Python (mã QR không giải
/// được mà phải dựa vào vị trí mã — `the::xoay_the`).
pub fn xoay_the(bgr: &M8) -> Option<u32> {
    the::xoay_the(bgr)
}

/// `cccd.lam_ro_the`: ảnh thẻ BGR → ảnh BGR làm rõ cùng cỡ.
pub fn lam_ro_the(bgr: &M8) -> M8 {
    lam_ro::lam_ro(bgr)
}

/// `cccd.doc_qr` trên một ảnh BGR: chuỗi QR CCCD đầu tiên đọc được qua các biến thể.
pub fn doc_qr(bgr: &M8) -> Option<String> {
    qr::doc_qr(bgr)
}

/// `nan.nan`: nắn ảnh (RGB hay BGR, 3 kênh) theo 4 góc 0–1; None khi ảnh ra có cạnh dưới 32 điểm ảnh / góc suy biến.
pub fn nan(anh: &M8, goc: &Tu) -> Option<M8> {
    pil::nan(anh, goc)
}

/// `Image.thumbnail((canh, canh))` của Pillow (BICUBIC, `reducing_gap=2`).
pub fn thumbnail(anh: &M8, canh: usize) -> M8 {
    pil::thumbnail(anh, canh)
}
