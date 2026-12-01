//! Việc ảnh cho máy thợ (docs/ke-hoach-rust.md GĐ5 *Đẩy xử lý ảnh / PDF / OCR sang máy thợ*) — KHUNG GĐ A (01/12/2026): việc
//! `anh_trang` (một trang Tiếp nhận): tải ảnh gốc `tham_so.tep[0]` (GET /tho/tep/{sha256} — máy chủ đã ghi viec_tep lúc giao), kiểm
//! sha256, đọc cỡ ảnh từ đầu tệp (JPEG / PNG), rồi báo xong bằng `POST /tho/viec/{id}/anh-xong` (tuyến chỉ có bản Rust, Idempotency-Key).
//! GĐ A CHƯA xử lý ảnh (chuẩn hóa / góc / thẻ GT / ảnh hiện là GĐ B / C — [`xu_ly`] trả "không đổi"), nên `anh_trang` KHÔNG nằm trong
//! các loại máy thợ nhận mặc định: chỉ nhận khi khai `--loai anh_trang`.
//!
//! Ảnh hồ sơ (có thể là CCCD) chỉ nằm trong thư mục tạm `banin_tho_*` của lượt làm, xóa ngay khi xong (docs/bao-mat-luu-tru.md mục 6);
//! không gọi LLM.

use std::fs;
use std::sync::Arc;

use cau_hinh::json::{J, Tu};
use reqwest::Method;
use sha2::{Digest, Sha256};

use crate::giu_viec::GiuViec;
use crate::kho_dem::TamThoi;
use crate::may_chu::{Kq, Loi};
use crate::viec::MoiTruong;

/// Loại việc ảnh máy thợ làm được — chỉ nhận khi khai `--loai` (GĐ A: chưa xử lý ảnh thật).
pub const LAM_ANH: &[&str] = &["anh_trang"];

/// Kết quả xử lý một ảnh trang: ảnh mới (sha256 đã tải lên kho), góc 4 điểm, số độ xoay — None = không đổi.
#[derive(Debug, Default, PartialEq)]
pub struct KetQua {
    pub sha_moi: Option<String>,
    pub goc: Option<[[f64; 2]; 4]>,
    pub xoay: Option<i64>,
}

/// Bước xử lý ảnh của việc `anh_trang` — GĐ A: không đổi gì (GĐ B / C: chuẩn hóa, dò góc GCN, thẻ GT, ảnh hiện).
pub fn xu_ly(_anh: &[u8]) -> KetQua {
    KetQua::default()
}

/// Cỡ ảnh (rộng, cao) đọc từ đầu tệp: PNG (IHDR) hay JPEG (khung SOF đầu tiên); dạng khác → None.
pub fn co_anh(b: &[u8]) -> Option<(u32, u32)> {
    if b.len() >= 24 && b.starts_with(b"\x89PNG\r\n\x1a\n") && &b[12..16] == b"IHDR" {
        let w = u32::from_be_bytes(b[16..20].try_into().ok()?);
        let h = u32::from_be_bytes(b[20..24].try_into().ok()?);
        return (w > 0 && h > 0).then_some((w, h));
    }
    if !b.starts_with(&[0xFF, 0xD8]) {
        return None;
    }
    let mut i = 2;
    while i + 4 <= b.len() {
        if b[i] != 0xFF {
            return None;
        }
        let m = b[i + 1];
        if m == 0xFF {
            i += 1; // byte đệm
            continue;
        }
        if m == 0xD8 || m == 0x01 || (0xD0..=0xD7).contains(&m) {
            i += 2;
            continue;
        }
        let dai = usize::from(u16::from_be_bytes([b[i + 2], b[i + 3]]));
        // SOF0–SOF15 trừ DHT (C4), JPG (C8), DAC (CC)
        if (0xC0..=0xCF).contains(&m) && !matches!(m, 0xC4 | 0xC8 | 0xCC) {
            if i + 9 > b.len() {
                return None;
            }
            let h = u32::from(u16::from_be_bytes([b[i + 5], b[i + 6]]));
            let w = u32::from(u16::from_be_bytes([b[i + 7], b[i + 8]]));
            return (w > 0 && h > 0).then_some((w, h));
        }
        if m == 0xDA || dai < 2 {
            return None; // tới dữ liệu ảnh mà chưa gặp SOF
        }
        i += 2 + dai;
    }
    None
}

fn sha256_hex(b: &[u8]) -> String {
    Sha256::digest(b).iter().map(|x| format!("{x:02x}")).collect()
}

/// Việc `anh_trang` → "xong". Gói lạ (thiếu trang_id / tệp, ảnh không đúng sha256 / không đọc được cỡ) → Loi::GoiLa (máy thợ từ chối,
/// báo lỗi không thử lại); máy chủ lỗi → Loi::MayChu (báo lỗi, thử lại).
pub fn lam_anh_trang(mt: &MoiTruong, giu: &GiuViec) -> Kq<&'static str> {
    let mc = Arc::clone(giu.mc());
    let v = giu.viec().clone();
    let ts = v.tham_so();
    let trang_id = match ts.lay("trang_id") {
        Some(J::Nguyen(n)) if *n > 0 => *n,
        _ => return Err(Loi::GoiLa("việc ảnh thiếu trang_id".into())),
    };
    let sha_goc = match ts.lay("tep").and_then(J::ds).and_then(|d| d.first()) {
        Some(J::Chu(s)) if s.len() == 64 && s.bytes().all(|b| matches!(b, b'0'..=b'9' | b'a'..=b'f')) => s.clone(),
        _ => return Err(Loi::GoiLa("việc ảnh thiếu tệp ảnh gốc".into())),
    };
    let tam = TamThoi::moi(mt.thu_muc_tam.as_deref())?;
    let f = tam.duong().join("goc");
    mc.tai_ve(&format!("/api/v1/tho/tep/{sha_goc}"), &f)?;
    let anh = fs::read(&f)?;
    drop(tam); // ảnh hồ sơ không nằm lại trên đĩa máy thợ
    if sha256_hex(&anh) != sha_goc {
        return Err(Loi::GoiLa("ảnh tải về không khớp sha256".into()));
    }
    let Some((rong, cao)) = co_anh(&anh) else {
        return Err(Loi::GoiLa("không đọc được cỡ ảnh (không phải JPEG / PNG)".into()));
    };
    let kq = xu_ly(&anh);
    let mut t = Tu::default();
    t.dat("lan_nhan", v.lan_nhan.clone());
    t.dat("trang_id", J::Nguyen(trang_id));
    t.dat("sha_goc", J::Chu(sha_goc));
    if let Some(s) = kq.sha_moi {
        t.dat("sha_moi", J::Chu(s));
    }
    t.dat("rong", J::Nguyen(i64::from(rong)));
    t.dat("cao", J::Nguyen(i64::from(cao)));
    if let Some(g) = kq.goc {
        t.dat("goc", J::Ds(g.iter().map(|p| J::Ds(vec![J::Thuc(p[0]), J::Thuc(p[1])])).collect()));
    }
    if let Some(x) = kq.xoay {
        t.dat("xoay", J::Nguyen(x));
    }
    // tuyến chỉ có ở cửa Rust: cửa chết / chưa bật thì Python trả 404 — như mọi lỗi máy chủ (Loi::MayChu), lam_mot_viec báo lỗi kèm thử
    // lại (việc về hàng chờ), không coi là việc không còn; 503 chua_xu_ly_duoc của cửa thì goi tự gửi lại cùng Idempotency-Key
    mc.goi(
        Method::POST,
        &format!("/api/v1/tho/viec/{}/anh-xong", v.id),
        Some(&J::Tu(t)),
        None,
        true,
    )?;
    Ok("xong")
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn co_anh_png_jpeg_va_dang_la() {
        let mut png = b"\x89PNG\r\n\x1a\n\x00\x00\x00\x0dIHDR".to_vec();
        png.extend(640u32.to_be_bytes());
        png.extend(480u32.to_be_bytes());
        assert_eq!(co_anh(&png), Some((640, 480)));
        // JPEG: SOI, APP0 (dài 16), SOF0 cao 600 rộng 800
        let mut jpg = vec![0xFF, 0xD8, 0xFF, 0xE0, 0x00, 0x10];
        jpg.extend([0u8; 14]);
        jpg.extend([0xFF, 0xC0, 0x00, 0x11, 0x08, 0x02, 0x58, 0x03, 0x20, 0x03]);
        assert_eq!(co_anh(&jpg), Some((800, 600)));
        assert_eq!(co_anh(b"GIF89a"), None);
        assert_eq!(co_anh(&[0xFF, 0xD8, 0xFF, 0xDA, 0x00, 0x02]), None);
        assert_eq!(xu_ly(&jpg), KetQua::default());
    }
}
