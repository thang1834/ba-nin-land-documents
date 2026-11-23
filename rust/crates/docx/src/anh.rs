//! Kích thước gốc của ảnh theo python-docx: điểm ảnh / dpi ghi trong file (không ghi → 72), chặt về EMU nguyên. PNG, JPEG (JFIF, Exif);
//! dạng khác hay file mà python-docx báo lỗi → KhongChac.

use loi::{Kq, Loi};

#[derive(Debug, Clone, Copy, PartialEq)]
pub struct Anh {
    /// phần mở rộng của phần ảnh
    pub duoi: &'static str,
    pub loai: &'static str,
    /// EMU
    pub rong: i64,
    pub cao: i64,
}

impl Anh {
    /// `scaled_dimensions`: một chiều cho trước (EMU), chiều kia theo tỷ lệ.
    #[allow(clippy::cast_possible_truncation, clippy::cast_precision_loss)]
    pub fn co_gian(&self, rong: Option<i64>, cao: Option<i64>) -> (i64, i64) {
        let (w, h) = (self.rong as f64, self.cao as f64);
        match (rong, cao) {
            (None, None) => (self.rong, self.cao),
            (Some(r), Some(c)) => (r, c),
            (Some(r), None) => (r, (h * (r as f64 / w)).round_ties_even() as i64),
            (None, Some(c)) => ((w * (c as f64 / h)).round_ties_even() as i64, c),
        }
    }
}

/// byte của file → [rộng, cao, dpi ngang, dpi dọc]
type Doc = fn(&[u8]) -> Option<[u32; 4]>;

pub fn doc(b: &[u8]) -> Kq<Anh> {
    let (duoi, loai, doc): (_, _, Doc) = if b.starts_with(b"\x89PNG\r\n\x1a\n") {
        ("png", "image/png", png)
    } else if matches!(b.get(6..10), Some(b"JFIF" | b"Exif")) {
        ("jpg", "image/jpeg", jpeg)
    } else {
        return Err(Loi::KhongChac("ảnh không phải PNG / JPEG"));
    };
    doc(b)
        .and_then(|[w, h, dx, dy]| {
            Some(Anh {
                duoi,
                loai,
                rong: emu(w, dx)?,
                cao: emu(h, dy)?,
            })
        })
        .filter(|a| a.rong > 0 && a.cao > 0)
        .ok_or(Loi::KhongChac("ảnh hỏng"))
}

/// `Inches(px / dpi)`; dpi 0 → None (python-docx chia cho 0).
#[allow(clippy::cast_possible_truncation)]
fn emu(px: u32, dpi: u32) -> Option<i64> {
    (dpi > 0).then(|| (f64::from(px) / f64::from(dpi) * 914_400.0) as i64)
}

/// `int(round(x))`
#[allow(clippy::cast_possible_truncation, clippy::cast_sign_loss)]
fn tron(x: f64) -> u32 {
    x.round_ties_even() as u32
}

fn byte(b: &[u8], i: usize) -> Option<u32> {
    b.get(i).map(|x| u32::from(*x))
}

fn u16b(b: &[u8], i: usize) -> Option<u32> {
    Some(byte(b, i)? << 8 | byte(b, i + 1)?)
}

fn u32b(b: &[u8], i: usize) -> Option<u32> {
    Some(u16b(b, i)? << 16 | u16b(b, i + 2)?)
}

fn png(b: &[u8]) -> Option<[u32; 4]> {
    let (mut co, mut mat_do) = (None, None);
    let mut i = 8;
    loop {
        let (dai, loai, du_lieu) = (u32b(b, i)? as usize, b.get(i + 4..i + 8)?, i + 8);
        std::str::from_utf8(loai).ok()?;
        match loai {
            b"IHDR" if co.is_none() => co = Some((u32b(b, du_lieu)?, u32b(b, du_lieu + 4)?)),
            b"pHYs" if mat_do.is_none() => mat_do = Some((u32b(b, du_lieu)?, u32b(b, du_lieu + 4)?, byte(b, du_lieu + 8)?)),
            b"IEND" => break,
            _ => {}
        }
        i = du_lieu.checked_add(dai)?.checked_add(4)?;
    }
    let dpi = |v: u32, don_vi: u32| if don_vi == 1 && v > 0 { tron(f64::from(v) * 0.0254) } else { 72 };
    let (w, h) = co?;
    let (dx, dy) = mat_do.map_or((72, 72), |(x, y, d)| (dpi(x, d), dpi(y, d)));
    Some([w, h, dx, dy])
}

fn jpeg(b: &[u8]) -> Option<[u32; 4]> {
    let jfif = b.get(6..10) == Some(b"JFIF");
    let (mut co, mut app0, mut app1) = (None, None, None);
    let mut i = 0;
    loop {
        // tới byte 0xFF, bỏ các 0xFF lặp; "FF 00" không phải dấu đoạn
        while byte(b, i)? != 0xff {
            i += 1;
        }
        while byte(b, i)? == 0xff {
            i += 1;
        }
        let ma = byte(b, i)?;
        i += 1;
        if ma == 0 {
            continue;
        }
        match ma {
            0x01 | 0xd0..=0xd8 => continue,
            0xd9 => break,
            _ => {}
        }
        let dai = u16b(b, i)? as usize;
        match ma {
            0xe0 => {
                let don_vi = byte(b, i + 9)?;
                let dpi = |v: u32| match don_vi {
                    1 => v,
                    2 => tron(f64::from(v) * 2.54),
                    _ => 72,
                };
                let d = (dpi(u16b(b, i + 10)?), dpi(u16b(b, i + 12)?));
                app0.get_or_insert(d);
            }
            0xe1 => {
                let d = if b.get(i + 2..i + 8)? == b"Exif\0\0" {
                    tiff(b.get(i + 8..i + dai.max(8))?)?
                } else {
                    (72, 72)
                };
                app1.get_or_insert(d);
            }
            0xc0..=0xcf if !matches!(ma, 0xc4 | 0xc8 | 0xcc) => {
                let d = (u16b(b, i + 5)?, u16b(b, i + 3)?);
                co.get_or_insert(d);
            }
            0xda => break,
            _ => {}
        }
        i += dai;
    }
    let ((w, h), (dx, dy)) = (co?, if jfif { app0? } else { app1? });
    Some([w, h, dx, dy])
}

enum GiaTri {
    So(f64),
    Khac,
}

/// dpi ghi trong khối Exif.
fn tiff(b: &[u8]) -> Option<(u32, u32)> {
    let lon = b.get(..2)? == b"MM";
    let lay = |i: usize, n: usize| -> Option<u32> {
        let x = b.get(i..i.checked_add(n)?)?;
        let gop = |a: u32, v: &u8| a << 8 | u32::from(*v);
        Some(if lon { x.iter().fold(0, gop) } else { x.iter().rev().fold(0, gop) })
    };
    let goc = lay(4, 4)? as usize;
    let (mut x, mut y, mut don_vi) = (None, None, None);
    for k in 0..lay(goc, 2)? as usize {
        let o = goc + 2 + k * 12;
        let (the, kieu, so, cho) = (lay(o, 2)?, lay(o + 2, 2)?, lay(o + 4, 4)?, lay(o + 8, 4)? as usize);
        let v = match (kieu, so) {
            (2, n) => {
                // chữ: python-docx đọc và giải mã UTF-8, hỏng thì báo lỗi
                std::str::from_utf8(b.get(cho..cho.checked_add((n as usize).checked_sub(1)?)?)?).ok()?;
                GiaTri::Khac
            }
            (3, 1) => GiaTri::So(f64::from(lay(o + 8, 2)?)),
            (4, 1) => GiaTri::So(f64::from(lay(o + 8, 4)?)),
            (5, 1) => {
                let mau = lay(cho + 4, 4).filter(|m| *m > 0)?;
                GiaTri::So(f64::from(lay(cho, 4)?) / f64::from(mau))
            }
            _ => GiaTri::Khac,
        };
        match the {
            0x11a => x = Some(v),
            0x11b => y = Some(v),
            0x128 => don_vi = Some(v),
            _ => {}
        }
    }
    let (mot, nhan) = match don_vi {
        None => (false, 1.0),
        Some(GiaTri::So(d)) => (d == 1.0, if d == 2.0 { 1.0 } else { 2.54 }),
        Some(GiaTri::Khac) => return None,
    };
    let dpi = |v: Option<GiaTri>| match v {
        None => Some(72),
        Some(_) if mot => Some(72),
        Some(GiaTri::So(v)) => Some(tron(v * nhan)),
        Some(GiaTri::Khac) => None,
    };
    Some((dpi(x)?, dpi(y)?))
}

#[cfg(test)]
mod tests {
    use super::*;

    fn khoi(loai: &[u8], d: &[u8]) -> Vec<u8> {
        let mut v = u32::try_from(d.len()).unwrap().to_be_bytes().to_vec();
        v.extend_from_slice(loai);
        v.extend_from_slice(d);
        v.extend_from_slice(&[0; 4]);
        v
    }

    fn anh_png(phys: Option<(u32, u8)>) -> Vec<u8> {
        let mut v = b"\x89PNG\r\n\x1a\n".to_vec();
        let mut dau = 200u32.to_be_bytes().to_vec();
        dau.extend_from_slice(&100u32.to_be_bytes());
        dau.extend_from_slice(&[8, 6, 0, 0, 0]);
        v.extend(khoi(b"IHDR", &dau));
        if let Some((n, d)) = phys {
            let mut p = n.to_be_bytes().repeat(2);
            p.push(d);
            v.extend(khoi(b"pHYs", &p));
        }
        v.extend(khoi(b"IEND", &[]));
        v
    }

    #[test]
    fn png_theo_dpi() {
        let a = doc(&anh_png(None)).unwrap();
        assert_eq!((a.duoi, a.rong, a.cao), ("png", 200 * 12700, 100 * 12700));
        assert_eq!(doc(&anh_png(Some((5669, 1)))).unwrap().rong, 200 * 914_400 / 144);
        assert_eq!(doc(&anh_png(Some((5669, 0)))).unwrap().rong, 200 * 12700);
        assert!(doc(&anh_png(Some((10, 1)))).is_err()); // dpi tròn về 0
        assert!(doc(b"\x89PNG\r\n\x1a\n").is_err());
        assert!(doc(b"GIF89a....").is_err());
    }

    #[test]
    fn jpeg_jfif_va_exif() {
        let sof = [0xff, 0xc0, 0, 11, 8, 0, 100, 0, 200, 1, 0, 0, 0];
        let mut j = vec![0xff, 0xd8, 0xff, 0xe0, 0, 16];
        j.extend_from_slice(b"JFIF\0\x01\x01\x01");
        j.extend_from_slice(&[0, 200, 0, 100, 0, 0]);
        j.extend_from_slice(&sof);
        j.extend_from_slice(&[0xff, 0xd9]);
        let a = doc(&j).unwrap();
        assert_eq!((a.duoi, a.rong, a.cao), ("jpg", 914_400, 914_400));
        let mut e = vec![0xff, 0xd8, 0xff, 0xe1];
        let mut than = b"Exif\0\0MM\0*\0\0\0\x08".to_vec();
        than.extend_from_slice(&[0, 1, 1, 0x1a, 0, 5, 0, 0, 0, 1, 0, 0, 0, 26, 0, 0, 0, 0]);
        than.extend_from_slice(&[0, 0, 1, 44, 0, 0, 0, 1]);
        e.extend_from_slice(&u16::try_from(than.len() + 2).unwrap().to_be_bytes());
        e.extend_from_slice(&than);
        e.extend_from_slice(&sof);
        e.extend_from_slice(&[0xff, 0xda, 0, 2]);
        let a = doc(&e).unwrap();
        assert_eq!((a.rong, a.cao), (200 * 914_400 / 300, 100 * 12700));
    }

    #[test]
    fn co_gian_theo_mot_chieu() {
        let a = Anh {
            duoi: "png",
            loai: "image/png",
            rong: 1000,
            cao: 300,
        };
        assert_eq!(a.co_gian(Some(500), None), (500, 150));
        assert_eq!(a.co_gian(None, Some(150)), (500, 150));
        assert_eq!(a.co_gian(None, None), (1000, 300));
    }
}
