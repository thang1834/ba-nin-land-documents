//! Byte ảnh gốc của tuyến gửi trang bản Rust (`tiep_nhan_trang.rs`, GĐ C1b của *Đẩy xử lý ảnh sang máy thợ* — docs/ke-hoach-rust.md GĐ5):
//! máy chủ giữ nguyên dữ liệu nén của ảnh điện thoại gửi, chỉ bóc siêu dữ liệu — KHÔNG giải nén rồi mã hóa lại như
//! `may_chu.anh.chuan_hoa_anh` của bản Python. Vị trí GPS của điện thoại không được vào kho tệp.
//!
//! JPEG: giữ SOI, bảng lượng tử / Huffman, SOFn, DRI, SOS + dữ liệu nén tới EOI, APP0 `JFIF`, APP2 `ICC_PROFILE`, APP14 `Adobe` (cách đổi
//! màu); bỏ APP1 (EXIF, XMP), APP2 khác (MPF…), APP3–APP13, APP15, COM và MỌI byte sau EOI (ảnh phụ MPF, đuôi của hãng — cũng mang
//! EXIF). PNG: giữ khúc bắt buộc và khúc màu (PLTE, tRNS, gAMA, cHRM, sRGB, iCCP, sBIT, bKGD, pHYs, hIST, cICP); bỏ eXIf, chữ (tEXt /
//! zTXt / iTXt), tIME và mọi khúc phụ khác, byte sau IEND.
//!
//! Hướng EXIF (thẻ Orientation của IFD0 — JPEG APP1 `Exif` đầu tiên như Pillow, PNG eXIf) trả riêng để tuyến ghi vào cột `xoay`: điểm ảnh
//! không xoay. Dạng bản Rust không chắc đọc như Pillow (đoạn / khúc hỏng, khúc bắt buộc lạ, EXIF hỏng, hướng chỉ nằm trong XMP hay
//! "Raw profile type exif" — Pillow vẫn xoay theo) → None, tuyến nhường Python.

/// Ảnh gốc đã bóc siêu dữ liệu.
pub(super) struct Boc {
    pub du_lieu: Vec<u8>,
    /// Thẻ EXIF Orientation (1 = không có).
    pub huong: u16,
    /// Rộng / cao trong phần đầu tệp (SOFn / IHDR) — chưa xoay theo EXIF.
    pub rong: u32,
    pub cao: u32,
}

pub(super) const DAU_JPEG: &[u8] = b"\xff\xd8\xff";
pub(super) const DAU_PNG: &[u8] = b"\x89PNG\r\n\x1a\n";

/// may_chu.anh.la_heic: hộp ftyp ở byte 4–8 với nhãn heic / heix / hevc / hevx / mif1 / msf1.
pub(super) fn la_heic(b: &[u8]) -> bool {
    b.len() >= 12
        && &b[4..8] == b"ftyp"
        && [b"heic", b"heix", b"hevc", b"hevx", b"mif1", b"msf1"]
            .iter()
            .any(|x| &b[8..12] == *x)
}

/// JPEG / PNG → ảnh đã bóc; dạng khác hay dạng không chắc → None.
pub(super) fn boc(b: &[u8]) -> Option<Boc> {
    if b.starts_with(DAU_JPEG) {
        boc_jpeg(b)
    } else if b.starts_with(DAU_PNG) {
        boc_png(b)
    } else {
        None
    }
}

fn be16(b: &[u8], i: usize) -> Option<u32> {
    Some(u32::from(u16::from_be_bytes([*b.get(i)?, *b.get(i + 1)?])))
}

fn be32(b: &[u8], i: usize) -> Option<u32> {
    Some(u32::from_be_bytes(b.get(i..i + 4)?.try_into().ok()?))
}

fn co_chu(b: &[u8], chu: &[u8]) -> bool {
    b.windows(chu.len()).any(|w| w == chu)
}

const XMP: &[u8] = b"http://ns.adobe.com/xap/1.0/\0";

fn boc_jpeg(b: &[u8]) -> Option<Boc> {
    let mut ra = Vec::with_capacity(b.len());
    ra.extend_from_slice(&b[..2]);
    let mut i = 2;
    let mut huong: Option<Option<u16>> = None; // None: chưa gặp APP1 Exif; Some(None): có Exif, không thẻ hướng
    let mut xmp_huong = false;
    let mut co: Option<(u32, u32)> = None;
    loop {
        if *b.get(i)? != 0xff {
            return None;
        }
        while *b.get(i + 1)? == 0xff {
            i += 1; // byte đệm trước marker
        }
        let ma = *b.get(i + 1)?;
        match ma {
            0xd9 => {
                ra.extend_from_slice(&[0xff, 0xd9]);
                break;
            }
            0x01 | 0xd0..=0xd7 => {
                ra.extend_from_slice(&[0xff, ma]);
                i += 2;
                continue;
            }
            0x00 | 0xd8 => return None,
            _ => {}
        }
        let dai = be16(b, i + 2)? as usize;
        if dai < 2 {
            return None;
        }
        let doan = b.get(i..i + 2 + dai)?;
        let du = &doan[4..];
        let giu = match ma {
            0xe0 => du.starts_with(b"JFIF\0"),
            0xe1 => {
                if du.starts_with(b"Exif\0\0") {
                    if huong.is_none() {
                        huong = Some(huong_tiff(&du[6..])?); // Exif đầu tiên (JpegImagePlugin.APP: info["exif"] lấy lần đầu)
                    }
                } else if du.starts_with(XMP) && co_chu(du, b"Orientation") {
                    xmp_huong = true;
                }
                false
            }
            0xe2 => du.starts_with(b"ICC_PROFILE\0"),
            0xee => du.starts_with(b"Adobe"),
            0xe3..=0xed | 0xef | 0xfe => false,
            0xc0..=0xc3 | 0xc5..=0xc7 | 0xc9..=0xcb | 0xcd..=0xcf => {
                if co.is_some() {
                    return None; // hai SOF
                }
                co = Some((be16(du, 3)?, be16(du, 1)?));
                true
            }
            _ => true,
        };
        if giu {
            ra.extend_from_slice(doan);
        }
        i += 2 + dai;
        if ma == 0xda {
            // dữ liệu nén của lượt quét: tới marker kế (FF00 là byte FF nhồi, RSTn nằm trong dữ liệu)
            let dau = i;
            loop {
                let j = i + b.get(i..)?.iter().position(|x| *x == 0xff)?;
                let sau = *b.get(j + 1)?;
                if sau == 0x00 || (0xd0..=0xd7).contains(&sau) {
                    i = j + 2;
                } else if sau == 0xff {
                    i = j + 1;
                } else {
                    i = j;
                    break;
                }
            }
            ra.extend_from_slice(&b[dau..i]);
        }
    }
    let (rong, cao) = co.filter(|(r, c)| *r > 0 && *c > 0)?;
    let huong = huong.flatten();
    if huong.is_none() && xmp_huong {
        return None; // Pillow lấy hướng từ XMP khi EXIF không có
    }
    Some(Boc {
        du_lieu: ra,
        huong: huong.unwrap_or(1),
        rong,
        cao,
    })
}

/// Khúc phụ của PNG giữ lại: thông tin màu / điểm ảnh, không mang dữ liệu người chụp.
const KHUC_GIU: [&[u8; 4]; 11] = [
    b"PLTE", b"tRNS", b"gAMA", b"cHRM", b"sRGB", b"iCCP", b"sBIT", b"bKGD", b"pHYs", b"hIST", b"cICP",
];

fn boc_png(b: &[u8]) -> Option<Boc> {
    let mut ra = Vec::with_capacity(b.len());
    ra.extend_from_slice(&b[..8]);
    let mut i = 8;
    let mut huong: Option<Option<u16>> = None;
    let mut xmp_huong = false;
    let mut co: Option<(u32, u32)> = None;
    loop {
        let dai = be32(b, i)? as usize;
        let loai: [u8; 4] = b.get(i + 4..i + 8)?.try_into().ok()?;
        let het = i.checked_add(12)?.checked_add(dai)?;
        let khuc = b.get(i..het)?;
        let du = &khuc[8..8 + dai];
        if co.is_none() && &loai != b"IHDR" {
            return None;
        }
        let giu = match &loai {
            b"IHDR" => {
                if co.is_some() || dai != 13 {
                    return None;
                }
                co = Some((be32(du, 0)?, be32(du, 4)?));
                true
            }
            b"IDAT" => true,
            b"IEND" => {
                ra.extend_from_slice(khuc);
                break;
            }
            b"eXIf" => {
                if huong.is_none() {
                    huong = Some(huong_tiff(du.strip_prefix(b"Exif\0\0").unwrap_or(du))?);
                }
                false
            }
            b"tEXt" | b"zTXt" | b"iTXt" => {
                let ten = du.split(|x| *x == 0).next().unwrap_or_default();
                if ten == b"Raw profile type exif" {
                    return None; // Pillow đọc EXIF (cả hướng) từ khúc chữ của ImageMagick
                }
                // XMP: zTXt / iTXt nén thì không biết có hướng không — coi như có
                let nen = &loai == b"zTXt" || (&loai == b"iTXt" && du.get(ten.len() + 1).is_some_and(|x| *x != 0));
                if ten == b"XML:com.adobe.xmp" && (nen || co_chu(du, b"Orientation")) {
                    xmp_huong = true;
                }
                false
            }
            k if KHUC_GIU.contains(&k) => true,
            _ if loai[0].is_ascii_lowercase() => false, // khúc phụ khác (tIME, APNG…): bỏ
            _ => return None,                           // khúc bắt buộc lạ
        };
        if giu {
            ra.extend_from_slice(khuc);
        }
        i = het;
    }
    let (rong, cao) = co.filter(|(r, c)| *r > 0 && *c > 0)?;
    let huong = huong.flatten();
    if huong.is_none() && xmp_huong {
        return None;
    }
    Some(Boc {
        du_lieu: ra,
        huong: huong.unwrap_or(1),
        rong,
        cao,
    })
}

/// Thẻ Orientation (0x0112) trong IFD0 của khối TIFF → Some(Some(hướng)) | Some(None) khi không có thẻ; khối hỏng / thẻ khác kiểu SHORT
/// → None.
fn huong_tiff(t: &[u8]) -> Option<Option<u16>> {
    let le = match t.get(0..2)? {
        b"II" => true,
        b"MM" => false,
        _ => return None,
    };
    let u16_ = |i: usize| -> Option<u16> {
        let x = [*t.get(i)?, *t.get(i + 1)?];
        Some(if le { u16::from_le_bytes(x) } else { u16::from_be_bytes(x) })
    };
    let u32_ = |i: usize| -> Option<u32> {
        let x: [u8; 4] = t.get(i..i + 4)?.try_into().ok()?;
        Some(if le { u32::from_le_bytes(x) } else { u32::from_be_bytes(x) })
    };
    if u16_(2)? != 42 {
        return None;
    }
    let ifd = u32_(4)? as usize;
    let n = usize::from(u16_(ifd)?);
    for k in 0..n {
        let e = ifd + 2 + 12 * k;
        if u16_(e)? == 0x0112 {
            if u16_(e + 2)? != 3 || u32_(e + 4)? != 1 {
                return None;
            }
            return Some(Some(u16_(e + 8)?));
        }
    }
    Some(None)
}

#[cfg(test)]
mod test {
    use super::*;

    fn doan(ma: u8, du: &[u8]) -> Vec<u8> {
        let mut v = vec![0xff, ma];
        v.extend_from_slice(&u16::try_from(du.len() + 2).unwrap().to_be_bytes());
        v.extend_from_slice(du);
        v
    }

    fn tiff(le: bool, huong: Option<u16>) -> Vec<u8> {
        let u16_ = |x: u16| if le { x.to_le_bytes() } else { x.to_be_bytes() };
        let u32_ = |x: u32| if le { x.to_le_bytes() } else { x.to_be_bytes() };
        let mut v = if le { b"II".to_vec() } else { b"MM".to_vec() };
        v.extend(u16_(42));
        v.extend(u32_(8));
        let the: Vec<(u16, u16, u32, [u8; 4])> = [(0x010f, 2, 4, *b"Gia\0")]
            .into_iter()
            .chain(huong.map(|h| {
                let mut gt = [0; 4];
                gt[..2].copy_from_slice(&u16_(h));
                (0x0112, 3, 1, gt)
            }))
            .chain([(0x8825, 4, 1, u32_(99))]) // GPS IFD
            .collect();
        v.extend(u16_(u16::try_from(the.len()).unwrap()));
        for (ma, kieu, so, gt) in the {
            v.extend(u16_(ma));
            v.extend(u16_(kieu));
            v.extend(u32_(so));
            v.extend(gt);
        }
        v.extend(u32_(0));
        v.extend_from_slice(b"GPS 21.0285N 105.8542E");
        v
    }

    fn exif(le: bool, huong: Option<u16>) -> Vec<u8> {
        [b"Exif\0\0".as_slice(), &tiff(le, huong)].concat()
    }

    /// JPEG giả (không giải nén được) — đủ các đoạn để thử phần bóc.
    fn jpeg(them: &[Vec<u8>], sau_eoi: &[u8]) -> Vec<u8> {
        let mut v = vec![0xff, 0xd8];
        v.extend(doan(0xe0, b"JFIF\0\x01\x01\0\0\x01\0\x01\0\0"));
        for x in them {
            v.extend_from_slice(x);
        }
        v.extend(doan(0xdb, &[0; 65]));
        v.extend(doan(0xc0, &[8, 0, 30, 0, 40, 3, 1, 0x11, 0, 2, 0x11, 0, 3, 0x11, 0]));
        v.extend(doan(0xc4, &[0; 20]));
        v.extend(doan(0xda, &[1, 1, 0, 0, 0x3f, 0]));
        v.extend_from_slice(&[1, 2, 0xff, 0, 3, 0xff, 0xd0, 4, 0xff, 0xd9]);
        v.extend_from_slice(sau_eoi);
        v
    }

    #[test]
    fn heic() {
        assert!(la_heic(b"\0\0\0\x18ftypheic\0\0\0\0"));
        assert!(la_heic(b"\0\0\0\x18ftypmif1"));
        assert!(!la_heic(b"\0\0\0\x18ftypisom"));
        assert!(!la_heic(DAU_JPEG));
    }

    #[test]
    fn jpeg_bo_exif_gps_giu_huong() {
        let xmp = doan(0xe1, &[XMP, b"<x:xmpmeta>GPSLatitude</x:xmpmeta>".as_slice()].concat());
        let them = [
            doan(0xe1, &exif(false, Some(6))),
            doan(0xe1, &exif(true, Some(3))), // Exif thứ hai: Pillow bỏ qua
            xmp,
            doan(0xe2, b"ICC_PROFILE\0\x01\x01mau"),
            doan(0xe2, b"MPF\0II*\0"),
            doan(0xed, b"Photoshop 3.0\08BIM"),
            doan(0xfe, b"ghi chu"),
            doan(0xee, b"Adobe\0d\0\0\0\0\x01"),
        ];
        let goc = jpeg(&them, b"\xff\xd8\xff\xe1anh phu MPF co GPS");
        let b = boc(&goc).unwrap();
        assert_eq!((b.huong, b.rong, b.cao), (6, 40, 30));
        assert!(!co_chu(&b.du_lieu, b"GPS") && !co_chu(&b.du_lieu, b"Exif") && !co_chu(&b.du_lieu, b"MPF"));
        assert!(co_chu(&b.du_lieu, b"ICC_PROFILE") && co_chu(&b.du_lieu, b"Adobe") && co_chu(&b.du_lieu, b"JFIF"));
        assert!(b.du_lieu.ends_with(&[1, 2, 0xff, 0, 3, 0xff, 0xd0, 4, 0xff, 0xd9]));
        // ảnh không siêu dữ liệu: giữ nguyên từng byte
        let tron = jpeg(&[], b"");
        let b = boc(&tron).unwrap();
        assert_eq!((b.du_lieu, b.huong), (tron, 1));
    }

    #[test]
    fn jpeg_huong_va_ca_nhuong() {
        assert_eq!(boc(&jpeg(&[doan(0xe1, &exif(true, Some(8)))], b"")).unwrap().huong, 8);
        assert_eq!(boc(&jpeg(&[doan(0xe1, &exif(true, None))], b"")).unwrap().huong, 1);
        // hướng chỉ trong XMP: Pillow xoay theo XMP — nhường
        let xmp = doan(0xe1, &[XMP, b"<tiff:Orientation>6</tiff:Orientation>".as_slice()].concat());
        assert!(boc(&jpeg(std::slice::from_ref(&xmp), b"")).is_none());
        assert_eq!(boc(&jpeg(&[doan(0xe1, &exif(true, Some(3))), xmp], b"")).unwrap().huong, 3);
        // EXIF hỏng, hai SOF, cụt, không EOI
        assert!(boc(&jpeg(&[doan(0xe1, b"Exif\0\0XX*\0")], b"")).is_none());
        assert!(boc(&jpeg(&[doan(0xc2, &[8, 0, 1, 0, 1, 1, 1, 0x11, 0])], b"")).is_none());
        let mut cut = jpeg(&[], b"");
        cut.truncate(cut.len() - 2);
        assert!(boc(&cut).is_none());
        assert!(boc(&cut[..20]).is_none());
    }

    fn khuc(loai: &[u8], du: &[u8]) -> Vec<u8> {
        let mut v = u32::try_from(du.len()).unwrap().to_be_bytes().to_vec();
        v.extend_from_slice(loai);
        v.extend_from_slice(du);
        let mut c = flate2::Crc::new();
        c.update(loai);
        c.update(du);
        v.extend_from_slice(&c.sum().to_be_bytes());
        v
    }

    fn png(them: &[Vec<u8>]) -> Vec<u8> {
        let mut v = DAU_PNG.to_vec();
        v.extend(khuc(b"IHDR", &[0, 0, 0, 7, 0, 0, 0, 5, 8, 2, 0, 0, 0]));
        for x in them {
            v.extend_from_slice(x);
        }
        v.extend(khuc(b"IDAT", b"x"));
        v.extend(khuc(b"IEND", b""));
        v
    }

    #[test]
    fn png_bo_exif_chu() {
        let goc = png(&[
            khuc(b"iCCP", b"mau\0\0z"),
            khuc(b"eXIf", &tiff(false, Some(6))),
            khuc(b"tEXt", b"Comment\0GPS o day"),
            khuc(b"tIME", &[7; 7]),
        ]);
        let b = boc(&[goc.as_slice(), b"rac sau IEND"].concat()).unwrap();
        assert_eq!((b.huong, b.rong, b.cao), (6, 7, 5));
        assert_eq!(b.du_lieu, png(&[khuc(b"iCCP", b"mau\0\0z")]));
        assert_eq!(boc(&png(&[khuc(b"eXIf", &exif(true, Some(8)))])).unwrap().huong, 8);
    }

    #[test]
    fn png_ca_nhuong() {
        assert!(boc(&png(&[khuc(b"zTXt", b"Raw profile type exif\0\0x")])).is_none());
        assert!(boc(&png(&[khuc(b"iTXt", b"XML:com.adobe.xmp\0\0\0\0\0<tiff:Orientation>6")])).is_none());
        assert!(boc(&png(&[khuc(b"iTXt", b"XML:com.adobe.xmp\0\x01\0\0\0nen")])).is_none());
        assert!(boc(&png(&[khuc(b"iTXt", b"XML:com.adobe.xmp\0\0\0\0\0<x:xmpmeta/>")])).is_some());
        assert!(boc(&png(&[khuc(b"ABCD", b"")])).is_none()); // khúc bắt buộc lạ
        assert!(boc(&png(&[khuc(b"eXIf", b"rac")])).is_none());
        let mut v = png(&[]);
        v.truncate(v.len() - 3);
        assert!(boc(&v).is_none());
    }
}
