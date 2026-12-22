//! GET /api/v1/ra-soat-dong/{id}/anh?trang=<n> — routers/ra_soat_anh.anh (GĐ5 "đẩy xử lý ảnh sang máy thợ", GĐ E). Bản Python dựng
//! JPEG cạnh dài SIDE bằng pdfium rồi xoay theo góc của JSON hồ sơ; bản Rust trả NGUYÊN luồng JPEG nhúng của trang PDF hồ sơ quét (trang
//! chỉ là một ảnh DCTDecode phủ kín — [`crate::pdf_trang`]) kèm header [`DAU_XOAY`] = góc đó: giao diện Rà soát tự thu nhỏ và xoay (ngược
//! chiều kim đồng hồ như Pillow `rotate`). Trang không phải một ảnh như vậy, tham số `trang` dạng lạ / ngoài danh sách (422 của bản Python),
//! tệp không có trên đĩa → nhường Python (dựng sẵn / dựng bù trên máy thợ — việc `anh_ra_soat` — làm sau khi khung việc ảnh GĐ A gộp).
//! Lượt xem ghi nhật ký `xem_giay_to` như bản Python (BM-7, kho::ghi_xem): GET có ghi, công tắc mặc định về Python.

use hyper::StatusCode;
use hyper::header::{self, HeaderName, HeaderValue};

use super::bao_cao::{commit, giao_dich};
use super::kho::ghi_xem;
use super::{TraTep, YeuCau};
use crate::loi_api::{Kq, Loi};
use crate::pdf_trang::Pdf;
use crate::tuyen::ra_soat_anh::{doc, doc_tep, goc_kho, trang_dong};

/// Góc (độ, ngược chiều kim đồng hồ) trình duyệt phải xoay ảnh; chỉ trả lời của bản Rust có — ảnh bản Python đã xoay sẵn.
pub const DAU_XOAY: &str = "x-banin-xoay";
/// routers/ra_soat_anh.IMAGE_CACHE_SECONDS
const NHO: &str = "private, max-age=86400";

/// `trang: int = Query(..., ge=0)`: chỉ dạng chắc (chữ số, không số 0 đầu); dạng khác pydantic tự đọc hay báo 422 → nhường.
fn doc_trang(v: Option<String>) -> Kq<usize> {
    match v {
        Some(s) if !s.is_empty() && s.len() <= 9 && s.bytes().all(|b| b.is_ascii_digit()) && (s == "0" || !s.starts_with('0')) => {
            s.parse().map_err(|_| Loi::Nhuong("trang dạng lạ"))
        }
        _ => Err(Loi::Nhuong("trang thiếu / dạng lạ")),
    }
}

pub async fn anh(yc: &YeuCau<'_>) -> Kq<TraTep> {
    let id = yc.so(0)?;
    let trang = doc_trang(yc.tham_so("trang")?)?;
    let kho = goc_kho(yc.app.cau_hinh.kho_tep.as_ref())?.to_path_buf();
    let (mut gd, ai) = giao_dich(yc).await?;
    let d = doc(&mut gd, &ai, id).await?;
    let (jpeg, kind, xoay) = tokio::task::block_in_place(|| -> Kq<_> {
        let (ds, ..) = trang_dong(&d)?;
        let t = ds.get(trang).ok_or(Loi::Nhuong("trang ngoài danh sách: 422 của bản Python"))?;
        if t.rotation % 90 != 0 {
            return Err(Loi::Nhuong(
                "góc không phải bội 90: Pillow mở rộng khung, trình duyệt không xoay được như vậy",
            ));
        }
        let b = doc_tep(&kho, &t.sha256)?;
        let pdf = Pdf::mo(&b).ok_or(Loi::Nhuong("lopdf không mở chắc PDF"))?;
        let j = pdf
            .jpeg_nhung(t.page)
            .ok_or(Loi::Nhuong("trang không phải một ảnh JPEG phủ kín: pdfium dựng"))?;
        Ok((j.to_vec(), t.kind, t.rotation))
    })?;
    let giay = format!("Ảnh trang {}", kind.to_uppercase());
    ghi_xem(&mut gd, &ai, d.dia_ban_id, "ra_soat_dong", d.bg.id, &giay, Some(&d.bg.ma_ho_so)).await?;
    let co = jpeg.len();
    let tl = TraTep::byte(StatusCode::OK, jpeg)
        .dau(header::CONTENT_TYPE, HeaderValue::from_static("image/jpeg"))
        .dau(header::CONTENT_LENGTH, HeaderValue::from(co))
        .dau(header::CACHE_CONTROL, HeaderValue::from_static(NHO))
        .dau(HeaderName::from_static(DAU_XOAY), HeaderValue::from(xoay));
    commit(gd, tl)
}

#[cfg(test)]
mod test {
    use super::*;

    #[test]
    fn trang_chi_dang_chac() {
        assert_eq!(doc_trang(Some("0".into())).unwrap(), 0);
        assert_eq!(doc_trang(Some("12".into())).unwrap(), 12);
        for la in ["", "01", "-1", "+1", " 1", "1e2", "9999999999"] {
            assert!(doc_trang(Some(la.into())).is_err(), "{la}");
        }
        assert!(doc_trang(None).is_err());
    }
}
