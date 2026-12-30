//! `banin-ocr`: đọc chữ từng ảnh bằng RapidOCR như `toa_do.row_frames`, mỗi ảnh một dòng JSON ra stdout
//! {"tep", "dong": [[chữ, x0, y0, x1, y1, điểm], …], "ms"} (ảnh lỗi: {"tep", "loi"}). Mã thoát 2 khi sai tham số / nạp mô hình lỗi.
//!
//! banin-ocr --ort <onnxruntime.dll | libonnxruntime.so> --mo-hinh <thư mục mô hình rapidocr> [--may cpu|cuda|dml] [--luong N]
//!           [--cuda <thư mục DLL CUDA>] [--cudnn <thư mục DLL cuDNN>] <ảnh…>
//!
//! Chế độ đọc mã trong vùng (`goi_y_ma.doc_ma_vung`, tuyến `doc-vung` của cửa Rust — GĐ G của docs/ke-hoach-rust.md):
//! `--vung x0,y0,x1,y1` (0–1 trên ảnh như trang hiện ra) → mỗi ảnh {"tep", "ma": mã | null, "ung_vien": [≤ 3], "ms"}; ảnh bản Rust chưa
//! chắc đọc như bản Python (`loi::Loi::KhongChac` của `ocr::ma_bia`) → {"tep", "nhuong": lý do}. Chế độ đọc mã bìa cả trang
//! (`goi_y_ma.doc_ma`, thân việc nền `doc_bia` của `banin-may-chu lam-viec`): `--bia` → mỗi ảnh {"tep", "ma": mã | null,
//! "can_kiem", "ung_vien": [≤ 3], "ly_do", "ms"} hay {"tep", "nhuong": lý do}. `--xoay 0|90|180|270` (cùng `--vung` / `--bia`):
//! xoay ảnh theo chiều kim đồng hồ trước khi đọc như `jpeg_trang` (`Image.rotate(-xoay, expand=True)` — chuyển vị đúng điểm ảnh;
//! bản Python không xoay theo EXIF ở nhánh này nên ở đây cũng không). Ảnh tên `-`: đọc byte từ đầu vào chuẩn (rust/so_gd5.py —
//! ảnh thật không chép ra đĩa).
//!
//! Ảnh giải nén bằng crate `image` (JPEG khác libjpeg-turbo ở vài phần trăm điểm ảnh, rust/README.md mục *Ảnh và OCR*): chữ có thể
//! lệch vài dòng so với bản Python trên ảnh JPEG; module Python `banin_loi` nhận điểm ảnh do Pillow giải nén nên không bị.

use std::io::Write;
use std::path::PathBuf;
use std::process::ExitCode;
use std::time::Instant;

use ocr::{Anh, CauHinh, May, MayDoc};
use serde_json::json;

const CACH_DUNG: &str = "banin-ocr --ort <thư viện onnxruntime> --mo-hinh <thư mục mô hình> [--may cpu|cuda|dml] [--luong N] [--cuda <thư mục>] [--cudnn <thư mục>] [--vung x0,y0,x1,y1 | --bia [--xoay 0|90|180|270]] <ảnh…>";

/// Chế độ đọc mã bìa: vùng khoanh 0–1 (`--vung`, None = cả trang `--bia`), độ xoay theo chiều kim đồng hồ.
struct DocBia {
    vung: Option<[f64; 4]>,
    xoay: u32,
}

fn doc_vung(s: &str) -> Result<[f64; 4], String> {
    let so: Vec<f64> = s
        .split(',')
        .map(|x| x.trim().parse::<f64>())
        .collect::<Result<_, _>>()
        .map_err(|_| "--vung là bốn số x0,y0,x1,y1")?;
    <[f64; 4]>::try_from(so).map_err(|_| "--vung là bốn số x0,y0,x1,y1".to_string())
}

fn tham_so() -> Result<(CauHinh, Vec<PathBuf>, Option<DocBia>), String> {
    let mut ch = CauHinh {
        ort: PathBuf::new(),
        mo_hinh: PathBuf::new(),
        may: May::Cpu,
        luong: std::thread::available_parallelism().map_or(2, |n| (n.get() / 2).max(1)),
        cuda: None,
        cudnn: None,
    };
    let mut anh = vec![];
    let (mut vung, mut bia, mut xoay) = (None, false, 0u32);
    let mut it = std::env::args_os().skip(1);
    while let Some(a) = it.next() {
        let mut gia_tri = || it.next().ok_or_else(|| format!("thiếu giá trị sau {}", a.to_string_lossy()));
        match a.to_str() {
            Some("--ort") => ch.ort = gia_tri()?.into(),
            Some("--mo-hinh") => ch.mo_hinh = gia_tri()?.into(),
            Some("--cuda") => ch.cuda = Some(gia_tri()?.into()),
            Some("--cudnn") => ch.cudnn = Some(gia_tri()?.into()),
            Some("--luong") => {
                ch.luong = gia_tri()?
                    .to_str()
                    .and_then(|v| v.parse().ok())
                    .filter(|n| *n > 0)
                    .ok_or("--luong cần số nguyên dương")?;
            }
            Some("--may") => {
                ch.may = match gia_tri()?.to_str() {
                    Some("cpu") => May::Cpu,
                    Some("cuda") => May::Cuda,
                    Some("dml") => May::Dml,
                    _ => return Err("--may là cpu, cuda hoặc dml".into()),
                };
            }
            Some("--vung") => vung = Some(doc_vung(&gia_tri()?.to_string_lossy())?),
            Some("--bia") => bia = true,
            Some("--xoay") => {
                xoay = gia_tri()?
                    .to_str()
                    .and_then(|v| v.parse().ok())
                    .filter(|n| [0, 90, 180, 270].contains(n))
                    .ok_or("--xoay là 0, 90, 180 hoặc 270")?;
            }
            Some("-h" | "--help") => return Err(String::new()),
            Some(s) if s.starts_with("--") => return Err(format!("tham số lạ {s}")),
            _ => anh.push(PathBuf::from(a)),
        }
    }
    if ch.ort.as_os_str().is_empty() || ch.mo_hinh.as_os_str().is_empty() {
        return Err("cần --ort và --mo-hinh".into());
    }
    if bia && vung.is_some() {
        return Err("--bia và --vung không đi cùng nhau".into());
    }
    if xoay != 0 && vung.is_none() && !bia {
        return Err("--xoay chỉ dùng với --vung / --bia".into());
    }
    Ok((ch, anh, (bia || vung.is_some()).then_some(DocBia { vung, xoay })))
}

/// Byte của ảnh: tệp, hay đầu vào chuẩn khi tên là `-`.
fn doc_byte(tep: &PathBuf) -> Result<Vec<u8>, String> {
    if tep.as_os_str() == "-" {
        let mut b = Vec::new();
        std::io::Read::read_to_end(&mut std::io::stdin(), &mut b).map_err(|e| e.to_string())?;
        return Ok(b);
    }
    std::fs::read(tep).map_err(|e| e.to_string())
}

/// Ảnh RGB xoay theo EXIF như `toa_do._image`.
fn mo_anh(tep: &PathBuf) -> Result<Anh, String> {
    let du = doc_byte(tep)?;
    let mut d = image::ImageReader::new(std::io::Cursor::new(du))
        .with_guessed_format()
        .map_err(|e| e.to_string())?
        .into_decoder()
        .map_err(|e| e.to_string())?;
    let huong = image::ImageDecoder::orientation(&mut d).map_err(|e| e.to_string())?;
    let mut im = image::DynamicImage::from_decoder(d).map_err(|e| e.to_string())?;
    im.apply_orientation(huong);
    let im = im.into_rgb8();
    Anh::moi(im.width() as usize, im.height() as usize, im.into_raw()).map_err(|e| e.to_string())
}

/// Ảnh như `jpeg_trang` xoay `xoay` độ theo chiều kim đồng hồ: `Image.open` (không theo EXIF) → `rotate(-xoay, expand=True)`; 0 độ thì
/// như `mo_anh` (bản Python trả nguyên byte, `_anh` xoay theo EXIF).
fn mo_anh_xoay(tep: &PathBuf, xoay: u32) -> Result<Anh, String> {
    if xoay == 0 {
        return mo_anh(tep);
    }
    let du = doc_byte(tep)?;
    let im = image::ImageReader::new(std::io::Cursor::new(du))
        .with_guessed_format()
        .map_err(|e| e.to_string())?
        .decode()
        .map_err(|e| e.to_string())?;
    let im = match xoay {
        90 => im.rotate90(),
        180 => im.rotate180(),
        _ => im.rotate270(),
    }
    .into_rgb8();
    Anh::moi(im.width() as usize, im.height() as usize, im.into_raw()).map_err(|e| e.to_string())
}

/// Một ảnh ở chế độ `--vung` / `--bia` → dòng JSON.
fn dong_bia(may: &mut MayDoc, tep: &PathBuf, dv: &DocBia) -> serde_json::Value {
    let t = Instant::now();
    let a = match mo_anh_xoay(tep, dv.xoay) {
        Ok(a) => a,
        Err(e) => return json!({"tep": tep, "loi": e}),
    };
    let ms = |t: Instant| t.elapsed().as_secs_f64() * 1000.0;
    match dv.vung {
        Some(vung) => match ocr::ma_bia::doc_ma_vung(&a, vung, |b| may.khung_dong(b)) {
            Ok((ma, ung)) => json!({"tep": tep, "ma": ma, "ung_vien": ung, "ms": ms(t)}),
            Err(loi::Loi::KhongChac(l)) => json!({"tep": tep, "nhuong": l}),
            Err(e) => json!({"tep": tep, "loi": e.to_string()}),
        },
        None => match ocr::ma_bia::doc_ma(&a, |b| may.khung_dong(b)) {
            Ok(k) => json!({"tep": tep, "ma": k.ma, "can_kiem": k.can_kiem, "ung_vien": k.ung_vien,
                            "ly_do": k.ly_do, "ms": ms(t)}),
            Err(loi::Loi::KhongChac(l)) => json!({"tep": tep, "nhuong": l}),
            Err(e) => json!({"tep": tep, "loi": e.to_string()}),
        },
    }
}

fn main() -> ExitCode {
    let (ch, cac_anh, vung) = match tham_so() {
        Ok(v) => v,
        Err(e) => {
            if !e.is_empty() {
                eprintln!("{e}");
            }
            eprintln!("{CACH_DUNG}");
            return ExitCode::from(2);
        }
    };
    let mut may = match MayDoc::nap(&ch) {
        Ok(m) => m,
        Err(e) => {
            eprintln!("{e}");
            return ExitCode::from(2);
        }
    };
    eprintln!("{}", may.may_doc());
    let mut ra = std::io::stdout().lock();
    for tep in &cac_anh {
        if let Some(dv) = &vung {
            if writeln!(ra, "{}", dong_bia(&mut may, tep, dv)).is_err() {
                return ExitCode::from(1);
            }
            continue;
        }
        let t = Instant::now();
        let dong = match mo_anh(tep).and_then(|a| may.khung_dong(&a).map_err(|e| e.to_string())) {
            Ok(d) => json!({"tep": tep, "dong": d, "ms": t.elapsed().as_secs_f64() * 1000.0}),
            Err(e) => json!({"tep": tep, "loi": e}),
        };
        if writeln!(ra, "{dong}").is_err() {
            return ExitCode::from(1);
        }
    }
    ExitCode::SUCCESS
}
