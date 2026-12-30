//! Đọc mã bìa GCN cả đường bằng Rust: `goi_y_ma.doc_ma` (biến thể ảnh → RapidOCR từng biến thể → bỏ phiếu), `goi_y_ma.doc_ma_vung`
//! (khoanh vùng) và nhận loại trang của Đổi tên theo mã GCN (`doi_ten_gcn._loai_trang(toa_do.row_frames(ảnh))`). Phần quyết định ở
//! `loi::ma_bia`; ở đây cắt biến thể đúng điểm ảnh như Pillow (`crop`, `getchannel('R')`, `transpose`) rồi đọc bằng `doc` (thường là
//! [`MayDoc::khung_dong`](crate::MayDoc::khung_dong) — tham số để kiểm không cần mô hình).
//!
//! Ảnh mà bản Rust không chắc đọc như bản Python thì trả `loi::Loi::KhongChac` để bên gọi dùng bản Python: biến thể nào phải thu nhỏ
//! từ 4 lần trở lên (`Image.thumbnail` lúc đó gộp điểm ảnh bằng `reduce` trước — chưa viết lại), ảnh quá nhỏ, và RapidOCR bản Rust lỗi
//! ở bất kỳ biến thể nào (bản Python coi biến thể lỗi là "bien_the_loi"; lỗi của riêng bản Rust không được đổi kết quả đó).

use loi::ma_bia::{self as mb, Dong, KqMa, VUNG};

use crate::anh::{Anh, co_thumbnail};
use crate::ocr::{CANH_ANH, DongKhung};

/// Ảnh có cạnh ngắn dưới chừng này thì nhường bản Python.
const CANH_NHO_NHAT: usize = 32;

type Kq<T> = Result<T, loi::Loi>;

/// Biến thể có được bản Rust đọc như bản Python không (xem đầu file).
fn kiem_co(a: &Anh) -> Kq<()> {
    if a.w.min(a.h) < CANH_NHO_NHAT {
        return Err(loi::Loi::KhongChac("ảnh quá nhỏ"));
    }
    let (tw, th) = co_thumbnail(a.w, a.h, CANH_ANH);
    // Image.resize(reducing_gap=2.0): factor = int(cạnh vào / cạnh ra / 2) — ≥ 2 thì reduce trước
    if a.w >= 4 * tw || a.h >= 4 * th {
        return Err(loi::Loi::KhongChac("ảnh lớn quá 4 lần cạnh đọc"));
    }
    Ok(())
}

/// `img.crop((x0, y0, x1, y1))` với hộp nằm trong ảnh.
fn cat(a: &Anh, x0: usize, y0: usize, x1: usize, y1: usize) -> Anh {
    let (x1, y1) = (x1.min(a.w), y1.min(a.h));
    let (x0, y0) = (x0.min(x1), y0.min(y1));
    let (w, h) = (x1 - x0, y1 - y0);
    let mut d = Vec::with_capacity(w * h * 3);
    for y in y0..y1 {
        let dau = (y * a.w + x0) * 3;
        d.extend_from_slice(a.d.get(dau..dau + w * 3).unwrap_or(&[]));
    }
    Anh { w, h, d }
}

/// Hộp `tuple(int(c * v) for c, v in zip((w, h, w, h), vung))` (cắt phần lẻ).
fn cat_vung(a: &Anh, v: [f64; 4]) -> Anh {
    let (w, h) = (a.w as f64, a.h as f64);
    cat(
        a,
        (w * v[0]) as usize,
        (h * v[1]) as usize,
        (w * v[2]) as usize,
        (h * v[3]) as usize,
    )
}

/// Hộp `int(round(c * v))` (làm tròn nửa về chẵn như `round`).
fn cat_tron(a: &Anh, v: [f64; 4]) -> Anh {
    let (w, h) = (a.w as f64, a.h as f64);
    let t = |x: f64| x.round_ties_even().max(0.0) as usize;
    cat(a, t(w * v[0]), t(h * v[1]), t(w * v[2]), t(h * v[3]))
}

/// `img.getchannel('R').convert('RGB')`
fn kenh_do(a: &Anh) -> Anh {
    let mut d = Vec::with_capacity(a.d.len());
    for p in a.d.as_chunks::<3>().0 {
        d.extend_from_slice(&[p[0]; 3]);
    }
    Anh { w: a.w, h: a.h, d }
}

/// `img.transpose(ROTATE_90)` (ngược chiều kim đồng hồ) khi `nguoc`, `ROTATE_270` (cùng chiều) khi không.
fn xoay(a: &Anh, nguoc: bool) -> Anh {
    let (w, h) = (a.h, a.w);
    let mut d = Vec::with_capacity(a.d.len());
    for y in 0..h {
        for x in 0..w {
            // điểm (x, y) của ảnh mới lấy từ (sx, sy) của ảnh cũ
            let (sx, sy) = if nguoc { (a.w - 1 - y, x) } else { (y, a.h - 1 - x) };
            let i = (sy * a.w + sx) * 3;
            d.extend_from_slice(a.d.get(i..i + 3).unwrap_or(&[0, 0, 0]));
        }
    }
    Anh { w, h, d }
}

/// Lỗi của RapidOCR bản Rust → nhường bản Python.
fn nhuong(_: crate::Loi) -> loi::Loi {
    loi::Loi::KhongChac("RapidOCR bản Rust lỗi")
}

/// Các biến thể đứng của `goi_y_ma._bien_the`, theo thứ tự đọc.
fn bien_the_dung(a: &Anh) -> Vec<(&'static str, Anh)> {
    VUNG.iter()
        .map(|(ten, v)| {
            let anh = match *ten {
                "toan" => a.clone(),
                "do" => kenh_do(a),
                _ => cat_vung(a, *v),
            };
            (*ten, anh)
        })
        .collect()
}

/// `goi_y_ma.doc_ma` trên ảnh RGB (đã mở, xoay EXIF như `toa_do._image`).
pub fn doc_ma(a: &Anh, mut doc: impl FnMut(&Anh) -> Result<Vec<DongKhung>, crate::Loi>) -> Kq<KqMa> {
    let dung = bien_the_dung(a);
    for (_, b) in &dung {
        kiem_co(b)?;
    }
    let mut dong_cua: Vec<(String, Vec<Dong>)> = Vec::new();
    let mut co_phieu = false;
    for (ten, b) in &dung {
        let d = doc(b).map_err(nhuong)?;
        co_phieu |= !mb::phieu_cua_bien_the(&d)?.is_empty();
        dong_cua.push(((*ten).to_string(), d));
    }
    if !co_phieu {
        // biến thể đứng không ra mã: đọc thêm hai chiều xoay
        for (ten, nguoc) in [("xoay_trai", true), ("xoay_phai", false)] {
            let b = xoay(a, nguoc);
            // cạnh ngắn thu theo cách làm tròn khác chiều đứng: vài cỡ (5594 × 1864…) đứng không cần reduce mà xoay lại cần
            kiem_co(&b)?;
            dong_cua.push((ten.to_string(), doc(&b).map_err(nhuong)?));
        }
    }
    mb::doc_ma_tu_dong(&dong_cua, false)
}

/// `goi_y_ma.doc_ma_vung` trên ảnh RGB như trang hiện ra: (mã, ≤ 3 ứng viên).
pub fn doc_ma_vung(
    a: &Anh,
    vung: [f64; 4],
    mut doc: impl FnMut(&Anh) -> Result<Vec<DongKhung>, crate::Loi>,
) -> Kq<(Option<String>, Vec<String>)> {
    if vung.iter().any(|v| !v.is_finite()) {
        return Err(loi::Loi::KhongChac("vùng không phải số"));
    }
    let (cua_so, khoanh) = mb::cua_so_vung(vung);
    let c = cat_tron(a, cua_so);
    kiem_co(&c)?;
    let cac = [doc(&c).map_err(nhuong)?, doc(&kenh_do(&c)).map_err(nhuong)?];
    mb::chon_ma_vung(&cac, khoanh)
}

/// `doi_ten_gcn._loai_trang(toa_do.row_frames(ảnh))` → ("bia" | "trong" | "khac", số từ khóa mặt trong).
pub fn nhan_trang(a: &Anh, doc: impl FnOnce(&Anh) -> Result<Vec<DongKhung>, crate::Loi>) -> Kq<(&'static str, usize)> {
    kiem_co(a)?;
    mb::loai_trang(&doc(a).map_err(nhuong)?)
}

#[cfg(test)]
mod tests {
    use super::*;

    fn anh(w: usize, h: usize) -> Anh {
        let d = (0..w * h * 3).map(|i| (i % 251) as u8).collect();
        Anh { w, h, d }
    }

    #[test]
    fn xoay_va_cat_nhu_pillow() {
        let a = anh(3, 2);
        // ROTATE_90 (ngược chiều kim đồng hồ): hàng đầu ảnh mới = cột cuối ảnh cũ, từ trên xuống
        let t = xoay(&a, true);
        assert_eq!((t.w, t.h), (2, 3));
        assert_eq!(&t.d[..3], &a.d[6..9]);
        assert_eq!(xoay(&xoay(&a, true), false).d, a.d);
        let c = cat(&a, 1, 1, 3, 2);
        assert_eq!((c.w, c.h, c.d.as_slice()), (2, 1, &a.d[12..18]));
        assert_eq!(kenh_do(&a).d[..6], [a.d[0], a.d[0], a.d[0], a.d[3], a.d[3], a.d[3]]);
    }

    #[test]
    fn bien_the_va_xoay_khi_khong_ra_ma() {
        let a = anh(400, 600);
        let mut goi = Vec::new();
        let kq = doc_ma(&a, |b: &Anh| {
            goi.push((b.w, b.h));
            Ok(if (b.w, b.h) == (600, 400) {
                vec![("AA 00305474".into(), 0.1, 0.5, 0.9, 0.55, 0.95)]
            } else {
                vec![]
            })
        })
        .unwrap_or_else(|_| unreachable!());
        assert_eq!(
            goi,
            vec![(400, 600), (400, 270), (200, 270), (400, 600), (220, 240), (600, 400), (600, 400)]
        );
        assert_eq!((kq.ma.as_deref(), kq.ly_do, kq.khung), (Some("AA 00305474"), "", None));
        let lon = anh(6000, 100);
        assert!(doc_ma(&lon, |_: &Anh| Ok(vec![])).is_err());
        assert!(doc_ma(&a, |_: &Anh| Err(crate::Loi("x".into()))).is_err());
    }

    #[test]
    fn bien_the_xoay_cung_kiem_reduce_cua_pillow() {
        // Pillow: 5594 × 1864 thu về 1400 × 467 (không reduce), xoay 1864 × 5594 thu về 466 × 1400 → int(1864 / 466 / 2) = 2 → reduce
        let a = anh(5594, 1864);
        assert!(kiem_co(&a).is_ok() && bien_the_dung(&a).iter().all(|(_, b)| kiem_co(b).is_ok()));
        assert!(kiem_co(&xoay(&a, true)).is_err());
        let mut goi = 0;
        assert!(
            doc_ma(&a, |_: &Anh| {
                goi += 1;
                Ok(vec![])
            })
            .is_err()
        );
        assert_eq!(goi, 5);
    }

    #[test]
    fn hop_cat_bo_phan_le_nhu_int_cua_python() {
        // Pillow: (401, 601) → duoi (0, 330, 401, 601), goc_phai (200, 330, 401, 601), chan_trai (0, 360, 220, 601) — int() cắt phần lẻ
        // (làm tròn thì 331 / 361 / 221)
        let a = anh(401, 601);
        let co: Vec<_> = bien_the_dung(&a).iter().map(|(t, b)| (*t, b.w, b.h)).collect();
        assert_eq!(
            co,
            vec![
                ("toan", 401, 601),
                ("duoi", 401, 271),
                ("goc_phai", 201, 271),
                ("do", 401, 601),
                ("chan_trai", 220, 241)
            ]
        );
        let d = &bien_the_dung(&a)[2].1;
        assert_eq!(&d.d[..3], &a.d[(330 * 401 + 200) * 3..(330 * 401 + 200) * 3 + 3]);
    }
}
