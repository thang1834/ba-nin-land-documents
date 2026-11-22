//! Kích thước gốc của ảnh theo python-docx: điểm ảnh / dpi ghi trong file (thiếu → 72), chặt về EMU nguyên.

use crate::xml::Kq;

fn u16b(b: &[u8], i: usize) -> Option<u32> {
    Some(u32::from(u16::from_be_bytes(
        b.get(i..i + 2)?.try_into().ok()?,
    )))
}

fn u32b(b: &[u8], i: usize) -> Option<u32> {
    Some(u32::from_be_bytes(b.get(i..i + 4)?.try_into().ok()?))
}

fn emu(px: u32, dpi: u32) -> f64 {
    (f64::from(px) / f64::from(dpi) * 914_400.0).trunc()
}

/// (phần mở rộng, loại nội dung, rộng EMU, cao EMU)
pub fn kich_thuoc(b: &[u8]) -> Kq<(&'static str, &'static str, f64, f64)> {
    if b.starts_with(b"\x89PNG") {
        png(b).ok_or_else(|| "PNG hỏng".into())
    } else if b.starts_with(&[0xff, 0xd8]) {
        jpeg(b).ok_or_else(|| "JPEG hỏng".into())
    } else {
        Err("ảnh không phải PNG / JPEG".into())
    }
}

fn png(b: &[u8]) -> Option<(&'static str, &'static str, f64, f64)> {
    let (w, h) = (u32b(b, 16)?, u32b(b, 20)?);
    let mut dpi = (72, 72);
    let mut i = 8;
    while i + 8 <= b.len() {
        let dai = u32b(b, i)? as usize;
        let loai = b.get(i + 4..i + 8)?;
        if loai == b"pHYs" && b.get(i + 16) == Some(&1) {
            let d = |k| u32b(b, k).map(|v| (f64::from(v) * 0.0254).round_ties_even() as u32);
            dpi = (d(i + 8)?, d(i + 12)?);
        }
        if loai == b"IDAT" {
            break;
        }
        i += dai + 12;
    }
    let d = |v: u32| if v == 0 { 72 } else { v };
    Some(("png", "image/png", emu(w, d(dpi.0)), emu(h, d(dpi.1))))
}

fn jpeg(b: &[u8]) -> Option<(&'static str, &'static str, f64, f64)> {
    let mut dpi = (72, 72);
    let mut i = 2;
    loop {
        while *b.get(i)? != 0xff {
            i += 1;
        }
        let m = *b.get(i + 1)?;
        if m == 0xff {
            i += 1;
            continue;
        }
        let dai = u16b(b, i + 2)? as usize;
        match m {
            // JFIF
            0xe0 if b.get(i + 4..i + 8) == Some(b"JFIF") => {
                let don_vi = *b.get(i + 11)?;
                let d = |v: u32| match don_vi {
                    1 => v,
                    2 => (f64::from(v) * 2.54).round_ties_even() as u32,
                    _ => 72,
                };
                dpi = (d(u16b(b, i + 12)?), d(u16b(b, i + 14)?));
            }
            0xc0..=0xcf if !matches!(m, 0xc4 | 0xc8 | 0xcc) => {
                let (h, w) = (u16b(b, i + 5)?, u16b(b, i + 7)?);
                let d = |v: u32| if v == 0 { 72 } else { v };
                return Some(("jpg", "image/jpeg", emu(w, d(dpi.0)), emu(h, d(dpi.1))));
            }
            _ => {}
        }
        i += 2 + dai;
    }
}
