//! POST /api/v1/tripod/lenh/{lenh_id}/anh (routers/tripod.anh) — ảnh của lệnh chụp, phần của lệnh **đơn đang mở** (mặt trước / sau CCCD):
//! ảnh gốc ghi nguyên byte vào đơn (don_mo::nhan_anh, như POST /don-mo/{id}/anh), lệnh báo xong kèm kết quả cho máy tính đang chờ. Lệnh của
//! **hồ sơ** Tiếp nhận (chuẩn hóa ảnh Pillow, dò góc OpenCV) → Python. Cách so của tuyến ảnh: docs/ke-hoach-rust.md GĐ5 mục *Tuyến ảnh*.
//!
//! Rộng / cao ảnh gốc (`anh.kich_thuoc` = `Image.open().size` của Pillow) đọc từ header trong một tập con chắc chắn Pillow đọc ra cùng số
//! ([`kich_thuoc`]); ngoài tập con đó (ảnh hỏng — Pillow trả 0 × 0 —, MPF nhiều ảnh, đoạn / khúc lạ, quá trần điểm ảnh) thì nhường Python.
//!
//! Bản Python báo xong lệnh ở giao dịch riêng sau khi trả lời (BackgroundTasks); lỗi chủ động trong khối nhận ảnh (đơn không có / không
//! quyền / đã đóng, không phải JPEG / PNG) thì rollback, báo xong kèm câu lỗi, rồi trả lỗi. Ở đây cả hai trong giao dịch của yêu cầu (lỗi:
//! quay về điểm lưu trước khối nhận ảnh rồi báo xong) — cùng các dòng sau khi xong, như tripod_loi.rs.

use axum::body::Bytes;
use hyper::StatusCode;
use serde::Serialize;
use serde_json::{Value, json};
use sqlx::types::Json;

use super::don_mo::{self, ANH_TOI_DA, LOAI};
use super::{Ghi, TraLoi, nhieu_phan};
use crate::bang_py::TRIPOD_CAU;
use crate::loi_api::{Kq, Loi, api};

/// PIL.Image.MAX_IMAGE_PIXELS: quá mức này Pillow cảnh báo, quá gấp đôi thì không mở (kich_thuoc → 0 × 0) — bản Rust không đoán, nhường.
const TRAN_DIEM_ANH: u64 = 1024 * 1024 * 1024 / 4 / 3;

/// kq['anh_goc'] của bản Python: {**kich_thuoc, kieu, kb} — thứ tự khóa của trả lời.
#[derive(Serialize)]
struct AnhGoc {
    rong: u32,
    cao: u32,
    kieu: &'static str,
    kb: usize,
}

#[derive(Serialize)]
struct Ra<'a> {
    ok: bool,
    nhan: &'a str,
    anh_goc: &'a AnhGoc,
}

pub async fn anh(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    let lenh_id = g.ma()?.to_string();
    // tripod.lenh_cua: lệnh đang chụp (còn hạn, chưa xong) của chính điện thoại này
    let lenh: Option<Json<Value>> = sqlx::query_scalar(
        "SELECT lenh FROM tripod WHERE lenh_id = $1 AND lenh_thiet_bi_id = $2
            AND (lenh_id IS NOT NULL AND lenh_luc > clock_timestamp() - interval '35 seconds' AND lenh_xong IS false)
            AND lenh IS NOT NULL AND lenh <> 'null'::jsonb",
    )
    .bind(&lenh_id)
    .bind(g.ai.thiet_bi_id)
    .fetch_optional(&mut *g.kn)
    .await?;
    let Some(Json(lenh)) = lenh else {
        let cau = TRIPOD_CAU.iter().find(|(k, _)| *k == "SENTENCE_EXPIRED").map_or("", |(_, v)| v);
        return Err(api(StatusCode::CONFLICT, "het_han", cau, None));
    };
    if lenh.get("kieu").and_then(Value::as_str) != Some("don") {
        return Err(Loi::Nhuong("lệnh của hồ sơ: chuẩn hóa ảnh ở Python"));
    }
    let dich = lenh.get("dich");
    let don_mo_id = dich.and_then(|d| d.get("don_mo_id")).and_then(Value::as_i64);
    let loai = dich
        .and_then(|d| d.get("loai"))
        .and_then(Value::as_str)
        .and_then(|l| LOAI.iter().copied().find(|x| *x == l));
    let (Some(don_mo_id), Some(loai)) = (don_mo_id, loai) else {
        return Err(Loi::Nhuong("đích của lệnh dạng lạ"));
    };
    // nhãn của lệnh (chữ do máy chủ đặt lúc ra lệnh); dạng khác — JSONB đổi thứ tự khóa so với lúc Python đọc — để Python trả
    let nhan_lenh = lenh
        .get("nhan")
        .and_then(Value::as_str)
        .ok_or(Loi::Nhuong("nhãn lệnh không phải chữ"))?;
    let goc = g
        .app
        .cau_hinh
        .kho_tep
        .clone()
        .ok_or(Loi::Nhuong("chưa đặt kho tệp: bản Python trả 503"))?;
    let cac = nhieu_phan::doc(&g.dau.headers, g.than)?;
    let anh = nhieu_phan::mot(&cac, "anh")?
        .filter(|p| p.la_tep)
        .ok_or(Loi::Nhuong("thiếu tệp anh: FastAPI báo 422"))?;
    // _ImageForm.kieu: str = 'khung'; 'anh' giữ, mọi chữ khác thành 'khung'
    let kieu = match nhieu_phan::mot(&cac, "kieu")? {
        None => "khung",
        Some(p) if p.la_tep => return Err(Loi::Nhuong("kieu là tệp: FastAPI báo 422")),
        Some(p) if p.du_lieu == b"anh" => "anh",
        Some(p) if std::str::from_utf8(p.du_lieu).is_ok() => "khung",
        Some(_) => return Err(Loi::Nhuong("kieu không phải UTF-8")),
    };
    let du_lieu = Bytes::copy_from_slice(anh.du_lieu);
    if du_lieu.len() > ANH_TOI_DA {
        return Err(Loi::Nhuong("ảnh quá 25 MB: bản Python trả 413"));
    }
    let la_anh = du_lieu.starts_with(b"\xff\xd8\xff") || du_lieu.starts_with(b"\x89PNG\r\n\x1a\n");
    // kích thước chỉ cần khi ảnh được nhận (JPEG / PNG); dạng khác ra 415 — kết quả đó không mang kích thước
    let (rong, cao) = if la_anh {
        kich_thuoc(&du_lieu).ok_or(Loi::Nhuong("header ảnh ngoài tập con chắc trùng Pillow"))?
    } else {
        (0, 0)
    };
    let anh_goc = AnhGoc {
        rong,
        cao,
        kieu,
        kb: du_lieu.len() / 1024,
    };

    sqlx::query("SAVEPOINT tripod_anh").execute(&mut *g.kn).await?;
    let kq = nhan(g, &goc, don_mo_id, loai, la_anh, du_lieu).await;
    match kq {
        Ok(don) => {
            let ket_qua = json!({"anh_goc": &anh_goc, "don": don}); // JSONB: thứ tự khóa không giữ
            xong(g, &lenh_id, Some(ket_qua), "").await?;
            let ra = Ra {
                ok: true,
                nhan: nhan_lenh,
                anh_goc: &anh_goc,
            };
            let than = serde_json::to_vec(&ra).map_err(|_| Loi::Nhuong("không viết được JSON"))?;
            Ok(don_mo::tra_tho(StatusCode::OK, than))
        }
        Err(Loi::Api { status, than }) => {
            sqlx::query("ROLLBACK TO SAVEPOINT tripod_anh").execute(&mut *g.kn).await?;
            let cau = than.get("loi").and_then(Value::as_str).unwrap_or_default().to_string();
            xong(g, &lenh_id, None, &cau).await?;
            Ok(don_mo::tra_tho(status, than.to_string().into_bytes()))
        }
        Err(e) => Err(e),
    }
}

/// Khối nhận ảnh của routers/tripod._anh với lệnh đơn đang mở: đơn (khóa hàng) + quyền sửa → JPEG / PNG → ghi ảnh → day_du của đơn.
async fn nhan(g: &mut Ghi<'_>, goc: &std::path::Path, id: i64, loai: &str, la_anh: bool, du_lieu: Bytes) -> Kq<Value> {
    let d = don_mo::cua(g, id).await?;
    if !la_anh {
        return Err(api(
            StatusCode::UNSUPPORTED_MEDIA_TYPE,
            "anh_sai",
            "Chỉ nhận ảnh JPEG hoặc PNG.",
            Some(("truong", json!("anh"))),
        ));
    }
    let d = don_mo::nhan_anh(g, goc, d, loai, du_lieu).await?;
    serde_json::from_slice(&d.json(true)?).map_err(|_| Loi::Nhuong("đơn dạng lạ"))
}

/// tripod.xong: lệnh xong (lần đầu) kèm kết quả hay câu lỗi.
async fn xong(g: &mut Ghi<'_>, lenh_id: &str, ket_qua: Option<Value>, loi: &str) -> Kq<()> {
    sqlx::query("UPDATE tripod SET lenh_xong = true, lenh_ket_qua = $2, lenh_loi = $3 WHERE lenh_id = $1 AND lenh_xong IS false")
        .bind(lenh_id)
        .bind(ket_qua.map(Json))
        .bind(loi)
        .execute(&mut *g.kn)
        .await?;
    Ok(())
}

fn be16(b: &[u8], i: usize) -> Option<u32> {
    Some(u32::from(u16::from_be_bytes([*b.get(i)?, *b.get(i + 1)?])))
}

fn be32(b: &[u8], i: usize) -> Option<u32> {
    Some(u32::from_be_bytes(b.get(i..i + 4)?.try_into().ok()?))
}

/// (rộng, cao) như `Image.open(...).size` của Pillow — chỉ khi chắc chắn trùng; None = để Python đọc.
pub(crate) fn kich_thuoc(b: &[u8]) -> Option<(u32, u32)> {
    let (rong, cao) = if b.starts_with(b"\xff\xd8\xff") {
        jpeg(b)?
    } else if b.starts_with(b"\x89PNG\r\n\x1a\n") {
        png(b)?
    } else {
        return None;
    };
    (rong > 0 && cao > 0 && u64::from(rong) * u64::from(cao) <= TRAN_DIEM_ANH).then_some((rong, cao))
}

/// JpegImagePlugin (Pillow 13.0.0 — nâng Pillow thì đối chiếu lại `JpegImageFile._open` và các hàm đọc đoạn): các đoạn từ SOI tới hết
/// đoạn SOS, mỗi đoạn `FF xx` + độ dài, đọc trọn (Pillow đọc trọn cả đoạn SOS — cụt là hỏng). Chỉ nhận đoạn Pillow đọc không thể hỏng:
/// DHT, DRI, COM, APPn (trừ ba dạng Pillow đọc theo vị trí cố định khi quá ngắn — APP0 `JFIF`, APP14 `Adobe` dưới 7 byte, APP2
/// `ICC_PROFILE` dưới 14 byte —, APP13 `Photoshop 3.0` và MPF — Pillow đổi sang MPO và đọc thêm), DQT chia đúng thành các bảng 65 / 129
/// byte, và đúng một SOFn 8 bit, 1 / 3 / 4 thành phần; byte đệm, đoạn lạ → None.
fn jpeg(b: &[u8]) -> Option<(u32, u32)> {
    let mut i = 2;
    let mut co: Option<(u32, u32)> = None;
    loop {
        if *b.get(i)? != 0xff {
            return None;
        }
        let ma = *b.get(i + 1)?;
        let dai = be16(b, i + 2)? as usize;
        if dai < 2 {
            return None;
        }
        let doan = b.get(i + 4..i + 2 + dai)?;
        match ma {
            0xda => return co,
            0xc0..=0xc3 | 0xc5..=0xc7 | 0xc9..=0xcb | 0xcd..=0xcf => {
                // độ chính xác, cao, rộng, số thành phần, rồi 3 byte mỗi thành phần
                let n = usize::from(*doan.get(5)?);
                if co.is_some() || doan[0] != 8 || !matches!(n, 1 | 3 | 4) || doan.len() < 6 + 3 * n {
                    return None;
                }
                co = Some((be16(doan, 3)?, be16(doan, 1)?));
            }
            0xe2 if doan.starts_with(b"MPF\0") => return None,
            0xe0 if doan.starts_with(b"JFIF") && doan.len() < 7 => return None,
            0xee if doan.starts_with(b"Adobe") && doan.len() < 7 => return None,
            0xe2 if doan.starts_with(b"ICC_PROFILE\0") && doan.len() < 14 => return None,
            0xed if doan.starts_with(b"Photoshop 3.0\0") => return None,
            0xdb if !dqt_dung(doan) => return None,
            0xe0..=0xef | 0xc4 | 0xdb | 0xdd | 0xfe => {}
            _ => return None,
        }
        i += 2 + dai;
    }
}

/// JpegImagePlugin.DQT: các bảng nối nhau, mỗi bảng 1 byte đầu (4 bit cao = độ chính xác) + 64 giá trị 1 hay 2 byte; thiếu → SyntaxError.
fn dqt_dung(mut con: &[u8]) -> bool {
    while let Some(&dau) = con.first() {
        let dai = if dau >> 4 == 0 { 65 } else { 129 };
        let Some(sau) = con.get(dai..) else { return false };
        con = sau;
    }
    true
}

/// PngImagePlugin: IHDR (13 byte, cặp độ sâu / kiểu màu Pillow biết, lọc 0) rồi các khúc tới IDAT, CRC từng khúc đúng; chỉ nhận khúc mà
/// Pillow đọc không thể hỏng với độ dài đó (PLTE, sRGB, gAMA, pHYs, cHRM).
fn png(b: &[u8]) -> Option<(u32, u32)> {
    let mut i = 8;
    let mut co: Option<(u32, u32)> = None;
    loop {
        let dai = be32(b, i)? as usize;
        let loai = b.get(i + 4..i + 8)?;
        let du = b.get(i + 8..i + 8usize.checked_add(dai)?)?;
        let crc = be32(b, i + 8 + dai)?;
        let mut tinh = flate2::Crc::new();
        tinh.update(loai);
        tinh.update(du);
        if tinh.sum() != crc {
            return None;
        }
        match (loai, co) {
            (b"IHDR", None) if dai == 13 => {
                let hop = matches!(
                    (du[8], du[9]),
                    (1 | 2 | 4 | 8 | 16, 0) | (8 | 16, 2) | (1 | 2 | 4 | 8, 3) | (8 | 16, 4) | (8 | 16, 6)
                );
                if !hop || du[11] != 0 {
                    return None;
                }
                co = Some((be32(du, 0)?, be32(du, 4)?));
            }
            (b"IDAT", Some(_)) => return co,
            (b"PLTE", Some(_)) => {}
            (b"sRGB", Some(_)) if dai >= 1 => {}
            (b"gAMA", Some(_)) if dai == 4 => {}
            (b"pHYs", Some(_)) if dai == 9 => {}
            (b"cHRM", Some(_)) if dai == 32 => {}
            _ => return None,
        }
        i += 12 + dai;
    }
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

    fn jpeg_thu(sof: u8, bit: u8, n: u8, rong: u16, cao: u16, them: &[Vec<u8>]) -> Vec<u8> {
        let mut v = vec![0xff, 0xd8];
        v.extend(doan(0xe0, b"JFIF\0\x01\x01\0\0\x01\0\x01\0\0"));
        for x in them {
            v.extend_from_slice(x);
        }
        let mut s = vec![bit];
        s.extend_from_slice(&cao.to_be_bytes());
        s.extend_from_slice(&rong.to_be_bytes());
        s.push(n);
        for k in 0..n {
            s.extend_from_slice(&[k + 1, 0x11, 0]);
        }
        v.extend(doan(sof, &s));
        v.extend(doan(0xc4, &[0; 20]));
        v.extend(doan(0xda, &[1, 1, 0, 0, 0x3f, 0]));
        v.extend_from_slice(&[1, 2, 3, 0xff, 0xd9]);
        v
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

    fn png_thu(rong: u32, cao: u32, sau: u8, mau: u8, them: &[Vec<u8>]) -> Vec<u8> {
        let mut v = b"\x89PNG\r\n\x1a\n".to_vec();
        let mut ihdr = rong.to_be_bytes().to_vec();
        ihdr.extend_from_slice(&cao.to_be_bytes());
        ihdr.extend_from_slice(&[sau, mau, 0, 0, 0]);
        v.extend(khuc(b"IHDR", &ihdr));
        for x in them {
            v.extend_from_slice(x);
        }
        v.extend(khuc(b"IDAT", b"x"));
        v.extend(khuc(b"IEND", b""));
        v
    }

    #[test]
    fn jpeg_doc_sof() {
        assert_eq!(kich_thuoc(&jpeg_thu(0xc0, 8, 3, 4000, 3000, &[])), Some((4000, 3000)));
        assert_eq!(kich_thuoc(&jpeg_thu(0xc2, 8, 1, 7, 9, &[doan(0xe1, b"Exif\0\0rac")])), Some((7, 9)));
        assert_eq!(
            kich_thuoc(&jpeg_thu(0xc1, 8, 4, 100, 50, &[doan(0xfe, b"ghi chu"), doan(0xdb, &[0; 65])])),
            Some((100, 50))
        );
    }

    #[test]
    fn jpeg_ngoai_tap_con_thi_nhuong() {
        assert_eq!(kich_thuoc(&jpeg_thu(0xc0, 12, 3, 10, 10, &[])), None); // 12 bit: Pillow không mở
        assert_eq!(kich_thuoc(&jpeg_thu(0xc0, 8, 2, 10, 10, &[])), None); // 2 thành phần
        assert_eq!(kich_thuoc(&jpeg_thu(0xc0, 8, 3, 0, 10, &[])), None);
        assert_eq!(kich_thuoc(&jpeg_thu(0xc0, 8, 3, 10, 10, &[doan(0xe2, b"MPF\0II*\0")])), None);
        assert_eq!(kich_thuoc(&jpeg_thu(0xc0, 8, 3, 10, 10, &[doan(0xc8, b"jpg")])), None);
        assert_eq!(
            kich_thuoc(&jpeg_thu(0xc0, 8, 3, 10, 10, &[doan(0xc0, &[8, 0, 1, 0, 1, 1, 1, 0x11, 0])])),
            None
        ); // hai SOF
        // DQT không chia đúng bảng (Pillow: "bad quantization table marker"); bảng 16 bit 129 byte, hai bảng một đoạn thì được
        assert_eq!(kich_thuoc(&jpeg_thu(0xc0, 8, 3, 10, 10, &[doan(0xdb, &[0; 64])])), None);
        assert_eq!(kich_thuoc(&jpeg_thu(0xc0, 8, 3, 10, 10, &[doan(0xdb, &[0; 66])])), None);
        assert_eq!(
            kich_thuoc(&jpeg_thu(
                0xc0,
                8,
                3,
                10,
                10,
                &[doan(0xdb, &[[0x10].as_slice(), &[0; 64]].concat())]
            )),
            None
        );
        assert_eq!(
            kich_thuoc(&jpeg_thu(
                0xc0,
                8,
                3,
                10,
                10,
                &[doan(0xdb, &[[0x10].as_slice(), &[0; 128]].concat())]
            )),
            Some((10, 10))
        );
        assert_eq!(kich_thuoc(&jpeg_thu(0xc0, 8, 3, 10, 10, &[doan(0xdb, &[0; 130])])), Some((10, 10)));
        // APPn Pillow đọc theo vị trí cố định: quá ngắn thì Pillow hỏng (IndexError / struct.error)
        assert_eq!(kich_thuoc(&jpeg_thu(0xc0, 8, 3, 10, 10, &[doan(0xe0, b"JFIF\0\x01")])), None);
        assert_eq!(
            kich_thuoc(&jpeg_thu(0xc0, 8, 3, 10, 10, &[doan(0xe0, b"JFIF\0\x01\x01")])),
            Some((10, 10))
        );
        assert_eq!(kich_thuoc(&jpeg_thu(0xc0, 8, 3, 10, 10, &[doan(0xee, b"Adobe\0")])), None);
        assert_eq!(
            kich_thuoc(&jpeg_thu(0xc0, 8, 3, 10, 10, &[doan(0xee, b"Adobe\0d")])),
            Some((10, 10))
        );
        assert_eq!(kich_thuoc(&jpeg_thu(0xc0, 8, 3, 10, 10, &[doan(0xe2, b"ICC_PROFILE\0\x01")])), None);
        assert_eq!(
            kich_thuoc(&jpeg_thu(0xc0, 8, 3, 10, 10, &[doan(0xe2, b"ICC_PROFILE\0\x01\x01")])),
            Some((10, 10))
        );
        assert_eq!(
            kich_thuoc(&jpeg_thu(0xc0, 8, 3, 10, 10, &[doan(0xed, b"Photoshop 3.0\x008BIM")])),
            None
        );
        // đoạn SOS cụt (Pillow đọc trọn đoạn SOS)
        let mut v = jpeg_thu(0xc0, 8, 3, 10, 10, &[]);
        let sos = v.windows(2).rposition(|w| w == [0xff, 0xda]).unwrap();
        v.truncate(sos + 6);
        assert_eq!(kich_thuoc(&v), None);
        v.truncate(sos + 3);
        assert_eq!(kich_thuoc(&v), None);
        // quá trần điểm ảnh của Pillow
        assert_eq!(kich_thuoc(&jpeg_thu(0xc0, 8, 3, 65535, 65535, &[])), None);
        // ảnh giả của test (đoạn APP0 dài hơn tệp), cụt, thiếu SOF
        assert_eq!(
            kich_thuoc(&[b"\xff\xd8\xff\xe0".as_slice(), &b"anh mat sau".repeat(50)].concat()),
            None
        );
        let mut cut = jpeg_thu(0xc0, 8, 3, 10, 10, &[]);
        cut.truncate(30);
        assert_eq!(kich_thuoc(&cut), None);
        let mut v = vec![0xff, 0xd8];
        v.extend(doan(0xda, &[0; 6]));
        assert_eq!(kich_thuoc(&v), None);
    }

    #[test]
    fn png_doc_ihdr() {
        assert_eq!(kich_thuoc(&png_thu(1200, 800, 8, 2, &[])), Some((1200, 800)));
        assert_eq!(
            kich_thuoc(&png_thu(3, 4, 16, 6, &[khuc(b"pHYs", &[0; 9]), khuc(b"sRGB", &[0])])),
            Some((3, 4))
        );
        assert_eq!(kich_thuoc(&png_thu(3, 4, 8, 3, &[khuc(b"PLTE", &[0; 6])])), Some((3, 4)));
    }

    #[test]
    fn png_ngoai_tap_con_thi_nhuong() {
        assert_eq!(kich_thuoc(&png_thu(3, 4, 16, 3, &[])), None); // cặp độ sâu / màu lạ
        assert_eq!(kich_thuoc(&png_thu(3, 4, 8, 2, &[khuc(b"tEXt", b"a\0b")])), None);
        assert_eq!(kich_thuoc(&png_thu(3, 4, 8, 2, &[khuc(b"gAMA", &[0; 3])])), None);
        let mut v = png_thu(3, 4, 8, 2, &[]);
        v[29] ^= 1; // CRC của IHDR sai
        assert_eq!(kich_thuoc(&v), None);
        assert_eq!(kich_thuoc(&[b"\x89PNG\r\n\x1a\n".as_slice(), &b"chu ky".repeat(30)].concat()), None);
        assert_eq!(kich_thuoc(b"GIF89a"), None);
    }
}
