//! `banin-ocr`: đọc chữ từng ảnh bằng RapidOCR như `toa_do.khung_dong`, mỗi ảnh một dòng JSON ra stdout
//! {"tep", "dong": [[chữ, x0, y0, x1, y1, điểm], …], "ms"} (ảnh lỗi: {"tep", "loi"}). Mã thoát 2 khi sai tham số / nạp mô hình lỗi.
//!
//! banin-ocr --ort <onnxruntime.dll | libonnxruntime.so> --mo-hinh <thư mục mô hình rapidocr> [--may cpu|cuda|dml] [--luong N]
//!           [--cuda <thư mục DLL CUDA>] [--cudnn <thư mục DLL cuDNN>] <ảnh…>
//!
//! Ảnh giải nén bằng crate `image` (JPEG khác libjpeg-turbo ở vài phần trăm điểm ảnh, rust/README.md mục *Ảnh và OCR*): chữ có thể
//! lệch vài dòng so với bản Python trên ảnh JPEG; module Python `banin_loi` nhận điểm ảnh do Pillow giải nén nên không bị.

use std::io::Write;
use std::path::PathBuf;
use std::process::ExitCode;
use std::time::Instant;

use ocr::{Anh, CauHinh, May, MayDoc};
use serde_json::json;

const CACH_DUNG: &str = "banin-ocr --ort <thư viện onnxruntime> --mo-hinh <thư mục mô hình> [--may cpu|cuda|dml] [--luong N] [--cuda <thư mục>] [--cudnn <thư mục>] <ảnh…>";

fn tham_so() -> Result<(CauHinh, Vec<PathBuf>), String> {
    let mut ch = CauHinh {
        ort: PathBuf::new(),
        mo_hinh: PathBuf::new(),
        may: May::Cpu,
        luong: std::thread::available_parallelism().map_or(2, |n| (n.get() / 2).max(1)),
        cuda: None,
        cudnn: None,
    };
    let mut anh = vec![];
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
            Some("-h" | "--help") => return Err(String::new()),
            Some(s) if s.starts_with("--") => return Err(format!("tham số lạ {s}")),
            _ => anh.push(PathBuf::from(a)),
        }
    }
    if ch.ort.as_os_str().is_empty() || ch.mo_hinh.as_os_str().is_empty() {
        return Err("cần --ort và --mo-hinh".into());
    }
    Ok((ch, anh))
}

fn mo_anh(tep: &PathBuf) -> Result<Anh, String> {
    let du = std::fs::read(tep).map_err(|e| e.to_string())?;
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

fn main() -> ExitCode {
    let (ch, cac_anh) = match tham_so() {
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
