//! Ảnh gửi đi — `_image_payload` của `llm_ocr.py` bằng crate `image` (chỉ JPEG / PNG): xoay theo EXIF, về RGB, xoay góc trang, thu
//! cạnh dài ≤ max_side (Lanczos3), JPEG chất lượng 88, base64. Byte JPEG khác Pillow (bộ mã khác) — model đọc như nhau; cầu Python
//! dùng Pillow (scripts/llm_rust.py), hàm này cho lệnh Rust (Bước 4) tự đọc ảnh.

use std::fmt;
use std::io::Cursor;
use std::path::Path;

use base64::Engine;
use base64::engine::general_purpose::STANDARD;
use image::codecs::jpeg::JpegEncoder;
use image::imageops::FilterType;
use image::{DynamicImage, ImageDecoder, ImageReader};

use crate::NguonAnh;

/// config.LLM_MAX_SIDE
pub const LLM_MAX_SIDE: u32 = 2000;

/// Không đọc / ghi được ảnh (câu lỗi không mang đường dẫn).
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct LoiAnh(pub &'static str);

impl fmt::Display for LoiAnh {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.write_str(self.0)
    }
}

impl std::error::Error for LoiAnh {}

/// `_image_payload(image_path, rotation, max_side)`: rotation là góc PIL (ngược chiều kim đồng hồ), chỉ bội của 90.
pub fn anh_gui(duong_dan: &Path, xoay: i32, max_side: Option<u32>) -> Result<String, LoiAnh> {
    let mut dec = ImageReader::open(duong_dan)
        .map_err(|_| LoiAnh("không mở được ảnh"))?
        .with_guessed_format()
        .map_err(|_| LoiAnh("không mở được ảnh"))?
        .into_decoder()
        .map_err(|_| LoiAnh("định dạng ảnh không hỗ trợ"))?;
    let huong = dec.orientation().ok();
    let mut img = DynamicImage::from_decoder(dec).map_err(|_| LoiAnh("ảnh hỏng"))?;
    if let Some(h) = huong {
        img.apply_orientation(h);
    }
    anh_gui_rgb(img.to_rgb8(), xoay, max_side)
}

/// Phần sau khi mở ảnh của [`anh_gui`] trên điểm ảnh RGB đã có (ảnh trang Bước 4 dựng sẵn — không qua PNG; cùng kết quả như mở PNG
/// không EXIF của chính các điểm ảnh đó).
pub fn anh_gui_rgb(img: image::RgbImage, xoay: i32, max_side: Option<u32>) -> Result<String, LoiAnh> {
    let mut img = DynamicImage::ImageRgb8(img);
    img = match xoay.rem_euclid(360) {
        0 => img,
        90 => img.rotate270(),
        180 => img.rotate180(),
        270 => img.rotate90(),
        _ => return Err(LoiAnh("góc xoay không phải bội của 90")),
    };
    let gioi_han = max_side.filter(|v| *v != 0).unwrap_or(LLM_MAX_SIDE);
    let canh = img.width().max(img.height());
    if canh > gioi_han {
        let r = f64::from(gioi_han) / f64::from(canh);
        let (w, h) = ((f64::from(img.width()) * r) as u32, (f64::from(img.height()) * r) as u32);
        img = img.resize_exact(w, h, FilterType::Lanczos3);
    }
    let mut buf = Cursor::new(Vec::new());
    JpegEncoder::new_with_quality(&mut buf, 88)
        .encode_image(&img)
        .map_err(|_| LoiAnh("không ghi được JPEG"))?;
    Ok(STANDARD.encode(buf.into_inner()))
}

/// Nguồn ảnh từ file cho `doc_trang` (ảnh lớn tính một lần, ảnh nhỏ thử lại tính khi cần).
pub struct NguonTep<'a> {
    pub duong_dan: &'a Path,
    pub xoay: i32,
}

impl NguonAnh for NguonTep<'_> {
    type Loi = LoiAnh;

    fn anh(&mut self, max_side: Option<u32>) -> Result<String, LoiAnh> {
        anh_gui(self.duong_dan, self.xoay, max_side)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn thu_nho_va_xoay() {
        let thu = std::env::temp_dir().join(format!("llm_ocr_anh_{}.png", std::process::id()));
        DynamicImage::ImageRgb8(image::RgbImage::from_pixel(300, 100, image::Rgb([200, 10, 10])))
            .save(&thu)
            .unwrap();
        let b64 = anh_gui(&thu, 90, Some(150)).unwrap();
        let jpg = STANDARD.decode(b64).unwrap();
        let ra = image::load_from_memory(&jpg).unwrap();
        assert_eq!((ra.width(), ra.height()), (50, 150));
        assert!(anh_gui(&thu, 45, None).is_err());
        let _ = std::fs::remove_file(&thu);
        assert!(anh_gui(&thu, 0, None).is_err());
    }

    fn crc32(b: &[u8]) -> u32 {
        let mut c = !0u32;
        for x in b {
            c ^= u32::from(*x);
            for _ in 0..8 {
                c = if c & 1 == 1 { (c >> 1) ^ 0xedb8_8320 } else { c >> 1 };
            }
        }
        !c
    }

    /// Kiểm chéo: ảnh hỏng / cụt / khai cỡ khổng lồ (100.000 × 100.000) → lỗi, không panic, không cấp phát cả ảnh.
    #[test]
    fn anh_hong_va_qua_to() {
        let goc = std::env::temp_dir().join(format!("llm_ocr_anh_hong_{}", std::process::id()));
        std::fs::create_dir_all(&goc).unwrap();
        let mut png = Vec::new();
        DynamicImage::ImageRgb8(image::RgbImage::new(4, 4))
            .write_to(&mut Cursor::new(&mut png), image::ImageFormat::Png)
            .unwrap();
        // IHDR: 8 byte chữ ký, 4 độ dài, 4 "IHDR", 4 rộng, 4 cao … CRC trên "IHDR" + 13 byte dữ liệu
        let mut to = png.clone();
        to[16..20].copy_from_slice(&100_000u32.to_be_bytes());
        to[20..24].copy_from_slice(&100_000u32.to_be_bytes());
        let crc = crc32(&to[12..29]);
        to[29..33].copy_from_slice(&crc.to_be_bytes());
        for (ten, than) in [
            ("rac.jpg", b"\xff\xd8\xff\xe0 khong phai anh".to_vec()),
            ("cut.png", png[..png.len() / 2].to_vec()),
            ("rong.png", Vec::new()),
            ("to.png", to),
        ] {
            let p = goc.join(ten);
            std::fs::write(&p, than).unwrap();
            assert!(anh_gui(&p, 0, None).is_err(), "{ten}");
        }
        let _ = std::fs::remove_dir_all(&goc);
    }
}
