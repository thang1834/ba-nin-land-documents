//! Trang PDF hồ sơ quét đọc bằng lopdf — máy chủ không có pdfium (trang Rà soát, `tuyen/ra_soat_anh.rs`, `tep/ra_soat_anh.rs`):
//! - [`co_trang`]: cỡ trang đúng như pdfium tính (`FPDF_GetPageWidthF` / `HeightF` mà pypdfium2 `get_size` gọi — `CPDF_Page`: CropBox
//!   giao MediaBox, hai hộp kế thừa theo cây trang, MediaBox rỗng → 612 × 792, `/Rotate` lẻ lần 90° đổi chiều), số float32;
//! - [`jpeg_nhung`]: luồng JPEG nhúng (DCTDecode) khi cả trang chỉ là MỘT ảnh phủ kín hộp trang — trình duyệt tự giải mã, thu nhỏ, xoay.
//!
//! Gặp gì không chắc pdfium cũng đọc như vậy (PDF mã hóa, cây trang lệch `/Count`, số trong hộp không phải số, `/Rotate` không phải số
//! nguyên, tham chiếu hỏng…) → `None`: người gọi nhường Python. PDF do người dùng đưa lên: lopdf panic khi đọc → cũng `None` (bắt
//! panic ở ba lối vào [`Pdf::mo`], [`Pdf::co_trang`], [`Pdf::jpeg_nhung`], như crate `anh` làm với rxing).

use std::collections::HashSet;
use std::panic::{AssertUnwindSafe, catch_unwind};

use lopdf::content::Content;
use lopdf::{Dictionary, Document, Object, ObjectId};

/// Hộp trái, dưới, phải, trên (CFX_FloatRect).
#[derive(Clone, Copy, Debug, PartialEq)]
struct Hop {
    trai: f32,
    duoi: f32,
    phai: f32,
    tren: f32,
}

const HOP_RONG: Hop = Hop {
    trai: 0.0,
    duoi: 0.0,
    phai: 0.0,
    tren: 0.0,
};

impl Hop {
    /// CFX_FloatRect::IsEmpty
    fn rong(&self) -> bool {
        self.trai >= self.phai || self.duoi >= self.tren
    }

    /// CFX_FloatRect::Intersect (hộp kia đã Normalize)
    fn giao(self, k: Hop) -> Hop {
        let h = Hop {
            trai: self.trai.max(k.trai),
            duoi: self.duoi.max(k.duoi),
            phai: self.phai.min(k.phai),
            tren: self.tren.min(k.tren),
        };
        if h.trai > h.phai || h.duoi > h.tren { HOP_RONG } else { h }
    }
}

/// PDF đã mở, kiểm sẵn: không mã hóa, số trang của cây trang khớp `/Count` của gốc.
pub struct Pdf {
    doc: Document,
    trang: Vec<ObjectId>,
}

impl Pdf {
    pub fn mo(b: &[u8]) -> Option<Pdf> {
        catch_unwind(AssertUnwindSafe(|| Self::mo_(b))).ok().flatten()
    }

    fn mo_(b: &[u8]) -> Option<Pdf> {
        let doc = Document::load_mem(b).ok()?;
        if doc.is_encrypted() || doc.was_encrypted() {
            return None;
        }
        let trang: Vec<ObjectId> = doc.page_iter().collect();
        let goc = doc.catalog().ok()?.get(b"Pages").ok()?;
        let dem = doc.dereference(goc).ok()?.1.as_dict().ok()?.get(b"Count").ok()?.as_i64().ok()?;
        (usize::try_from(dem).ok()? == trang.len() && !trang.is_empty()).then_some(Pdf { doc, trang })
    }

    fn trang(&self, so: i64) -> Option<&Dictionary> {
        let id = *self.trang.get(usize::try_from(so.checked_sub(1)?).ok()?)?;
        self.doc.get_dictionary(id).ok()
    }

    /// Đối tượng (đã giải tham chiếu) của thuộc tính trang `khoa`, kế thừa theo /Parent như CPDF_Page::GetPageAttr. Không có → Some(None).
    fn thuoc_tinh<'a>(&'a self, trang: &'a Dictionary, khoa: &[u8]) -> Option<Option<&'a Object>> {
        let mut d = trang;
        let mut da: HashSet<*const Dictionary> = HashSet::new();
        while da.insert(std::ptr::from_ref(d)) {
            if let Ok(o) = d.get(khoa) {
                return Some(Some(self.doc.dereference(o).ok()?.1));
            }
            let Ok(cha) = d.get(b"Parent") else { return Some(None) };
            match self.doc.dereference(cha).ok()?.1 {
                Object::Dictionary(c) => d = c,
                _ => return None,
            }
        }
        Some(None)
    }

    /// CPDF_Page::GetBox: mảng 4 số (đã chuẩn hóa trái < phải, dưới < trên); không phải mảng 4 phần tử → hộp rỗng.
    fn hop(&self, trang: &Dictionary, khoa: &[u8]) -> Option<Hop> {
        let a = match self.thuoc_tinh(trang, khoa)? {
            None => return Some(HOP_RONG),
            Some(Object::Array(a)) if a.len() == 4 => a,
            Some(_) => return None, // không phải mảng 4 phần tử: pdfium coi rỗng — dạng lạ, nhường
        };
        let mut s = [0f32; 4];
        for (x, o) in s.iter_mut().zip(a) {
            *x = match self.doc.dereference(o).ok()?.1 {
                Object::Integer(i) => *i as f32,
                // lopdf 0.48: Object::Real giữ f64; hộp trang vẫn f32 như pdfium (CPDF_Page::GetBox)
                Object::Real(r) => *r as f32,
                _ => return None,
            };
        }
        Some(Hop {
            trai: s[0].min(s[2]),
            duoi: s[1].min(s[3]),
            phai: s[0].max(s[2]),
            tren: s[1].max(s[3]),
        })
    }

    /// CPDF_Page::GetPageRotation: (`/Rotate` / 90) % 4, âm thì + 4 (chia, chia dư kiểu C).
    fn xoay(&self, trang: &Dictionary) -> Option<i64> {
        let r = match self.thuoc_tinh(trang, b"Rotate")? {
            None => 0,
            Some(Object::Integer(i)) => (*i / 90) % 4,
            Some(_) => return None,
        };
        Some(if r < 0 { r + 4 } else { r })
    }

    /// Hộp trang (m_BBox) của CPDF_Page.
    fn hop_trang(&self, trang: &Dictionary) -> Option<Hop> {
        let mut media = self.hop(trang, b"MediaBox")?;
        if media.rong() {
            media = Hop {
                trai: 0.0,
                duoi: 0.0,
                phai: 612.0,
                tren: 792.0,
            };
        }
        let crop = self.hop(trang, b"CropBox")?;
        Some(if crop.rong() { media } else { crop.giao(media) })
    }

    /// (rộng, cao) của trang `so` (từ 1) như `PdfPage.get_size()`.
    pub fn co_trang(&self, so: i64) -> Option<(f32, f32)> {
        catch_unwind(AssertUnwindSafe(|| self.co_trang_(so))).ok().flatten()
    }

    fn co_trang_(&self, so: i64) -> Option<(f32, f32)> {
        let t = self.trang(so)?;
        let h = self.hop_trang(t)?;
        let (r, c) = (h.phai - h.trai, h.tren - h.duoi);
        Some(if self.xoay(t)? % 2 == 1 { (c, r) } else { (r, c) })
    }

    /// Luồng JPEG nhúng của trang `so` khi trang không xoay và nội dung chỉ là `[q] a 0 0 d e f cm /Ảnh Do [Q]` vẽ một ảnh DCTDecode
    /// (DeviceRGB / DeviceGray, 8 bit, không mặt nạ / Decode) phủ đúng hộp trang (lệch dưới nửa điểm); JPEG có hướng EXIF khác 1, trang
    /// có chú thích (`/Annots` — dấu, chữ ký, ghi chú: pypdfium2 `render` vẽ chúng lên ảnh) → None.
    pub fn jpeg_nhung(&self, so: i64) -> Option<&[u8]> {
        catch_unwind(AssertUnwindSafe(|| self.jpeg_nhung_(so))).ok().flatten()
    }

    fn jpeg_nhung_(&self, so: i64) -> Option<&[u8]> {
        let t = self.trang(so)?;
        if self.xoay(t)? != 0 {
            return None;
        }
        match t.get(b"Annots").ok().map(|o| self.doc.dereference(o).map(|x| x.1)) {
            None | Some(Ok(Object::Null)) => {}
            Some(Ok(Object::Array(a))) if a.is_empty() => {}
            _ => return None,
        }
        let hop = self.hop_trang(t)?;
        let id = *self.trang.get(usize::try_from(so - 1).ok()?)?;
        let noi_dung = self.doc.get_page_content_with_limit(id, 1 << 20).ok()?;
        let lenh = Content::decode(&noi_dung).ok()?.operations;
        let mut cm = None;
        let mut ten = None;
        for l in &lenh {
            match (l.operator.as_str(), l.operands.as_slice()) {
                ("q" | "Q", []) => {}
                ("cm", [a, b, c, d, e, f]) if cm.is_none() && ten.is_none() => {
                    let s = [a, b, c, d, e, f].map(|o| o.as_float().ok().map(|x| x as f32));
                    cm = Some(s.map(|x| x.unwrap_or(f32::NAN)));
                }
                ("Do", [Object::Name(n)]) if cm.is_some() && ten.is_none() => ten = Some(n.as_slice()),
                _ => return None,
            }
        }
        let [a, b, c, d, e, f] = cm?;
        let lech = |x: f32, y: f32| (x - y).abs() < 0.5;
        if !(b == 0.0 && c == 0.0 && a > 0.0 && d > 0.0)
            || !(lech(e, hop.trai) && lech(f, hop.duoi) && lech(e + a, hop.phai) && lech(f + d, hop.tren))
        {
            return None;
        }
        let Some(Object::Dictionary(tai_nguyen)) = self.thuoc_tinh(t, b"Resources")? else {
            return None;
        };
        let xo = self.doc.dereference(tai_nguyen.get(b"XObject").ok()?).ok()?.1.as_dict().ok()?;
        let Object::Stream(s) = self.doc.dereference(xo.get(ten?).ok()?).ok()?.1 else {
            return None;
        };
        let ten_cua = |k: &[u8]| s.dict.get(k).ok().and_then(|o| self.doc.dereference(o).ok()).map(|x| x.1);
        let la_ten = |o: Option<&Object>, gt: &[u8]| matches!(o, Some(Object::Name(n)) if n == gt);
        let loc = ten_cua(b"Filter");
        let chi_dct = la_ten(loc, b"DCTDecode") || matches!(loc, Some(Object::Array(a)) if a.len() == 1 && la_ten(a.first(), b"DCTDecode"));
        let thanh_phan = match ten_cua(b"ColorSpace") {
            Some(Object::Name(n)) if n == b"DeviceRGB" => 3,
            Some(Object::Name(n)) if n == b"DeviceGray" => 1,
            _ => return None,
        };
        let so_nguyen = |k: &[u8]| ten_cua(k).and_then(|o| o.as_i64().ok());
        if !la_ten(ten_cua(b"Subtype"), b"Image")
            || !chi_dct
            || so_nguyen(b"BitsPerComponent") != Some(8)
            || [
                &b"DecodeParms"[..],
                b"SMask",
                b"Mask",
                b"Decode",
                b"ImageMask",
                b"Alternates",
                b"OC",
            ]
            .iter()
            .any(|k| ten_cua(k).is_some_and(|o| !matches!(o, Object::Null | Object::Boolean(false))))
        {
            return None;
        }
        let jpeg = s.content.as_slice();
        let (rong, cao, n) = dau_jpeg(jpeg)?;
        (Some(i64::from(rong)) == so_nguyen(b"Width") && Some(i64::from(cao)) == so_nguyen(b"Height") && n == thanh_phan).then_some(jpeg)
    }
}

/// Đầu JPEG → (rộng, cao, số thành phần màu) của khung SOF đầu tiên. EXIF có hướng khác 1 (trình duyệt sẽ tự xoay, pdfium thì không),
/// SOF lạ (số học, không mất mát, 12 bit) hay đầu hỏng → None.
fn dau_jpeg(b: &[u8]) -> Option<(u16, u16, u8)> {
    if b.get(..2)? != [0xFF, 0xD8] {
        return None;
    }
    let mut i = 2;
    loop {
        while *b.get(i)? != 0xFF {
            i += 1;
        }
        while *b.get(i)? == 0xFF {
            i += 1;
        }
        let ma = *b.get(i)?;
        i += 1;
        if matches!(ma, 0x01 | 0xD0..=0xD7) {
            continue;
        }
        let dai = usize::from(u16::from_be_bytes([*b.get(i)?, *b.get(i + 1)?]));
        let doan = b.get(i + 2..i + dai)?;
        match ma {
            0xE1 if doan.starts_with(b"Exif\0\0") && huong_exif(&doan[6..])? != 1 => return None,
            0xC0..=0xC2 => {
                if *doan.first()? != 8 {
                    return None;
                }
                let cao = u16::from_be_bytes([*doan.get(1)?, *doan.get(2)?]);
                let rong = u16::from_be_bytes([*doan.get(3)?, *doan.get(4)?]);
                return Some((rong, cao, *doan.get(5)?));
            }
            0xC3 | 0xC5..=0xC7 | 0xC9..=0xCB | 0xCD..=0xCF | 0xD9 | 0xDA => return None,
            _ => {}
        }
        i += dai;
    }
}

/// Thẻ Orientation (0x0112) trong IFD0 của khối TIFF EXIF; không có → 1, khối hỏng → None.
fn huong_exif(t: &[u8]) -> Option<u16> {
    let le = match t.get(..2)? {
        b"II" => true,
        b"MM" => false,
        _ => return None,
    };
    let u16_ = |o: usize| {
        t.get(o..o + 2).map(|x| {
            if le {
                u16::from_le_bytes([x[0], x[1]])
            } else {
                u16::from_be_bytes([x[0], x[1]])
            }
        })
    };
    let u32_ = |o: usize| {
        t.get(o..o + 4).map(|x| {
            let a = [x[0], x[1], x[2], x[3]];
            if le { u32::from_le_bytes(a) } else { u32::from_be_bytes(a) }
        })
    };
    let ifd = usize::try_from(u32_(4)?).ok()?;
    let n = usize::from(u16_(ifd)?);
    for k in 0..n {
        let o = ifd + 2 + 12 * k;
        if u16_(o)? == 0x0112 {
            return u16_(o + 8);
        }
    }
    Some(1)
}

#[cfg(test)]
mod test {
    use super::*;

    #[test]
    fn hop_giao_va_rong() {
        let a = Hop {
            trai: 0.0,
            duoi: 0.0,
            phai: 10.0,
            tren: 10.0,
        };
        let b = Hop {
            trai: 5.0,
            duoi: -5.0,
            phai: 20.0,
            tren: 8.0,
        };
        assert_eq!(
            a.giao(b),
            Hop {
                trai: 5.0,
                duoi: 0.0,
                phai: 10.0,
                tren: 8.0
            }
        );
        let c = Hop {
            trai: 11.0,
            duoi: 0.0,
            phai: 12.0,
            tren: 1.0,
        };
        assert_eq!(a.giao(c), HOP_RONG);
        assert!(HOP_RONG.rong() && !a.rong());
    }

    #[test]
    fn dau_jpeg_doc_sof_va_exif() {
        // SOI, APP0 rỗng, SOF0 8 bit 3 thành phần 20 × 10
        let mut b = vec![0xFF, 0xD8, 0xFF, 0xE0, 0x00, 0x02];
        b.extend([0xFF, 0xC0, 0x00, 0x11, 8, 0, 10, 0, 20, 3]);
        b.extend([0; 9]);
        assert_eq!(dau_jpeg(&b), Some((20, 10, 3)));
        // EXIF hướng 6 → None; hướng 1 → đọc tiếp
        let exif = |h: u8| {
            let mut t = b"Exif\0\0II*\0\x08\0\0\0\x01\0\x12\x01\x03\0\x01\0\0\0".to_vec();
            t.extend([h, 0, 0, 0, 0, 0, 0, 0]);
            let mut j = vec![0xFF, 0xD8, 0xFF, 0xE1];
            j.extend(u16::try_from(t.len() + 2).unwrap().to_be_bytes());
            j.extend(t);
            j.extend(&b[2..]);
            j
        };
        assert_eq!(dau_jpeg(&exif(6)), None);
        assert_eq!(dau_jpeg(&exif(1)), Some((20, 10, 3)));
        assert_eq!(dau_jpeg(b"\x89PNG"), None);
    }
}
