//! Ghép ảnh JPEG thành PDF (ingest._merge_pdf): mỗi ảnh một trang, MỘT dpi cho cả PDF =
//! max(72, cạnh dài nhất của MỌI trang / 11.69) (cạnh dài ≈ khổ A4), title = stem, không ghi ngày tạo.
//!
//! Khác bản Python ở một điểm có lợi cho Rust: Pillow giải mã rồi tái mã hóa mọi trang (JPEG quality 90);
//! bản Rust nhúng nguyên byte JPEG gốc làm XObject ảnh `DCTDecode` — trang không cần biến đổi thì giữ nguyên
//! từng byte ảnh gốc. Trang đã biến đổi (nắn / xoay / làm rõ) thì bên gọi mã hóa lại JPEG quality 92 trước
//! khi đưa vào đây. Parity theo cấu trúc (số trang, khổ trang, nội dung ảnh), không so sha256 byte — encoder
//! JPEG của Rust khác Pillow từng byte (rust/README.md mục Ảnh).

use lopdf::{Dictionary, Document, Object, Stream};

use crate::loi_api::{Kq, Loi};

const HONG: Loi = Loi::Nhuong("lopdf không ghi được PDF ghép");

/// `ingest._merge_pdf`: `(jpeg, rộng, cao)` theo thứ tự → PDF. `tieu_de` là `_GCN` / `_GT` như bản Python
/// (stem của tên file đích `_<loại>.pdf`).
pub(crate) fn ghep(tieu_de: &str, trang: &[(Vec<u8>, u32, u32)]) -> Kq<Vec<u8>> {
    if trang.is_empty() {
        return Err(Loi::Nhuong("không có trang nào"));
    }
    let mut doc = Document::new();
    let pages_id = doc.new_object_id();
    let mut kids: Vec<Object> = Vec::with_capacity(trang.len());
    // dpi CHUNG cho cả PDF như bản Python (`_ghep_pdf`: dpi = max(72, cạnh dài nhất của MỌI trang / 11.69),
    // rồi Pillow áp dpi đó cho mọi trang) — không tính dpi riêng từng trang: trang nhỏ hơn trong PDF có
    // trang lớn sẽ ra khổ nhỏ hơn nếu tính riêng (vd trang 1500×1000 trong PDF có trang 1200×1600:
    // dpi chung 136,87 → 789,1×526,0; dpi riêng 128,32 → 841,7×561,1 — sai).
    let dpi = trang.iter().map(|(_, r, c)| f64::from((*r).max(*c)) / 11.69).fold(72.0, f64::max);
    for (jpeg, rong, cao) in trang {
        let (rong_pt, cao_pt) = kho_trang(*rong, *cao, dpi);
        let mut anh = Dictionary::new();
        anh.set("Type", Object::Name(b"XObject".to_vec()));
        anh.set("Subtype", Object::Name(b"Image".to_vec()));
        anh.set("Width", Object::Integer(i64::from(*rong)));
        anh.set("Height", Object::Integer(i64::from(*cao)));
        anh.set("ColorSpace", Object::Name(b"DeviceRGB".to_vec()));
        anh.set("BitsPerComponent", Object::Integer(8));
        anh.set("Filter", Object::Name(b"DCTDecode".to_vec()));
        let anh_id = doc.add_object(Stream::new(anh, jpeg.clone()));
        let noi_dung = format!("q {rong_pt} 0 0 {cao_pt} 0 0 cm /Im1 Do Q");
        let noi_dung_id = doc.add_object(Stream::new(Dictionary::new(), noi_dung.into_bytes()));
        let mut xobject = Dictionary::new();
        xobject.set("Im1", Object::Reference(anh_id));
        let mut tai_nguyen = Dictionary::new();
        tai_nguyen.set("XObject", Object::Dictionary(xobject));
        let mut trang_pdf = Dictionary::new();
        trang_pdf.set("Type", Object::Name(b"Page".to_vec()));
        trang_pdf.set("Parent", Object::Reference(pages_id));
        // lopdf 0.48: Object::Real giữ f64; khổ trang vẫn tính f32 như cũ rồi mở rộng nguyên giá trị
        trang_pdf.set("MediaBox", vec![0.into(), 0.into(), Object::Real(f64::from(rong_pt)), Object::Real(f64::from(cao_pt))]);
        trang_pdf.set("Resources", Object::Dictionary(tai_nguyen));
        trang_pdf.set("Contents", Object::Reference(noi_dung_id));
        kids.push(Object::Reference(doc.add_object(trang_pdf)));
    }
    let mut pages = Dictionary::new();
    pages.set("Type", Object::Name(b"Pages".to_vec()));
    pages.set("Kids", kids);
    pages.set("Count", trang.len() as i64);
    doc.objects.insert(pages_id, Object::Dictionary(pages));
    let mut catalog = Dictionary::new();
    catalog.set("Type", Object::Name(b"Catalog".to_vec()));
    catalog.set("Pages", Object::Reference(pages_id));
    let catalog_id = doc.add_object(catalog);
    doc.trailer.set("Root", Object::Reference(catalog_id));
    let mut info = Dictionary::new();
    info.set("Title", Object::string_literal(tieu_de));
    let info_id = doc.add_object(info);
    doc.trailer.set("Info", Object::Reference(info_id));
    doc.compress();
    let mut ra = Vec::new();
    doc.save_to(&mut ra).map_err(|_| HONG)?;
    Ok(ra)
}

/// Khổ trang (điểm) với dpi CHUNG của cả PDF: điểm = px / dpi × 72.
fn kho_trang(rong: u32, cao: u32, dpi: f64) -> (f32, f32) {
    ((f64::from(rong) / dpi * 72.0) as f32, (f64::from(cao) / dpi * 72.0) as f32)
}

#[cfg(test)]
mod test {
    use super::*;

    /// JPEG nhỏ (một màu) bằng crate image — chỉ để kiểm tra bộ ghép, không so với Pillow từng byte.
    fn jpeg(rong: u32, cao: u32, mau: [u8; 3]) -> Vec<u8> {
        use image::codecs::jpeg::JpegEncoder;
        use image::{ExtendedColorType, ImageEncoder};
        let mut buf = Vec::new();
        let px = [mau[0], mau[1], mau[2]].repeat((rong * cao) as usize);
        JpegEncoder::new_with_quality(&mut buf, 90)
            .write_image(&px, rong, cao, ExtendedColorType::Rgb8)
            .unwrap();
        buf
    }

    #[test]
    fn ghep_hai_trang_doc_lai_duoc() {
        let pdf = ghep(
            "_GCN",
            &[(jpeg(100, 50, [200, 0, 0]), 100, 50), (jpeg(60, 80, [0, 0, 200]), 60, 80)],
        )
        .unwrap();
        let doc = Document::load_mem(&pdf).unwrap();
        let trang = doc.get_pages();
        assert_eq!(trang.len(), 2);
        let (w1, h1) = kho_trang(100, 50, 72.0);
        let (w2, h2) = kho_trang(60, 80, 72.0);
        let kich = [(100, 50), (60, 80)];
        for (id, ((rong, cao), (w, h))) in trang.values().zip(kich.iter().zip([(w1, h1), (w2, h2)])) {
            let d = doc.get_dictionary(*id).unwrap();
            let Object::Array(mb) = d.get(b"MediaBox").unwrap() else {
                panic!("MediaBox không phải mảng")
            };
            assert_eq!((mb[2].as_float().unwrap(), mb[3].as_float().unwrap()), (f64::from(w), f64::from(h)));
            let anh = doc.get_page_images(*id).unwrap();
            assert_eq!(anh.len(), 1);
            assert_eq!((anh[0].width, anh[0].height), (i64::from(*rong), i64::from(*cao)));
        }
        let Object::Reference(info) = doc.trailer.get(b"Info").unwrap() else {
            panic!("Info không phải tham chiếu")
        };
        let info = doc.get_dictionary(*info).unwrap();
        assert_eq!(info.get(b"Title").unwrap().as_str().unwrap(), b"_GCN");
    }

    #[test]
    fn ghep_rong_loi() {
        assert!(ghep("_GCN", &[]).is_err());
    }

    #[test]
    fn kho_trang_theo_dpi_python() {
        // dpi chung = cạnh dài nhất của MỌI trang / 11.69: trang (1170, 800) + (100, 50) → dpi = 100,09…
        let dpi = 1170.0 / 11.69;
        let (w, h) = kho_trang(1170, 800, dpi);
        assert!((w - 841.89).abs() < 0.5 && (h - 575.6).abs() < 0.5);
        // trang nhỏ dùng cùng dpi chung, không phải dpi 72 riêng của nó.
        let (w, h) = kho_trang(100, 50, dpi);
        assert!((w - 71.9).abs() < 0.5 && (h - 36.0).abs() < 0.5);
        assert_eq!(kho_trang(100, 50, 72.0), (100.0, 50.0));
    }

    #[test]
    fn ghep_dpi_chung_ca_pdf() {
        // Hồi quy ca test_chuyen_thuong: PDF GCN có trang 1200×1600 và trang 1500×1000 (xoay 90°);
        // dpi chung = 1600/11,69 = 136,87 → trang 2 là 789,1×526,0 như bản Python (dpi riêng từng
        // trang sẽ cho 841,7×561,1 — sai).
        let pdf = ghep(
            "_GCN",
            &[
                (jpeg(1200, 1600, [200, 0, 0]), 1200, 1600),
                (jpeg(1500, 1000, [0, 0, 200]), 1500, 1000),
            ],
        )
        .unwrap();
        let doc = Document::load_mem(&pdf).unwrap();
        let mut mb = Vec::new();
        for id in doc.get_pages().values() {
            let d = doc.get_dictionary(*id).unwrap();
            let Object::Array(m) = d.get(b"MediaBox").unwrap() else {
                panic!("MediaBox không phải mảng")
            };
            mb.push((m[2].as_float().unwrap(), m[3].as_float().unwrap()));
        }
        assert!((mb[0].0 - 631.3).abs() < 0.5 && (mb[0].1 - 841.7).abs() < 0.5, "{mb:?}");
        assert!((mb[1].0 - 789.1).abs() < 0.5 && (mb[1].1 - 526.0).abs() < 0.5, "{mb:?}");
    }
}
