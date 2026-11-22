//! Thử nghiệm (c): RapidOCR bằng Rust. Chương trình đọc lệnh từ stdin, trả lời ra stdout — dữ liệu đi qua ống, không ghi ra đĩa.
//!
//! Mỗi lệnh: một dòng JSON {"lenh": …, "w", "h", "n": số byte theo sau, …} rồi n byte. Mỗi trả lời: một dòng JSON {"n": số byte theo
//! sau, …} rồi n byte. `so_sanh.py` là bên gọi.

mod anh;
mod hinh;
#[cfg(test)]
mod kiem;
mod ocr;

use std::io::{BufRead, Read, Write};
use std::path::PathBuf;
use std::time::Instant;

use anyhow::{Context, Result, bail};
use serde::Deserialize;
use serde_json::{Value, json};

use anh::Anh;
use ocr::{Kieu, May, MayDoc};

#[derive(Deserialize)]
struct Lenh {
    lenh: String,
    #[serde(default)]
    n: usize,
    #[serde(default)]
    w: usize,
    #[serde(default)]
    h: usize,
    #[serde(default)]
    rw: usize,
    #[serde(default)]
    rh: usize,
    #[serde(default)]
    may: String,
    #[serde(default)]
    luong: usize,
    #[serde(default)]
    mo_hinh: PathBuf,
    /// Các phép dùng hàm sẵn của image / imageproc thay cho bản viết lại: resize, cat, hop; "cls" = bỏ bước xoay dòng.
    #[serde(default)]
    doi: Vec<String>,
    #[serde(default)]
    so: Vec<f64>,
    #[serde(default)]
    cuda: Option<PathBuf>,
    #[serde(default)]
    cudnn: Option<PathBuf>,
}

fn f32_tu(b: &[u8]) -> Vec<f32> {
    b.as_chunks::<4>()
        .0
        .iter()
        .map(|v| f32::from_le_bytes(*v))
        .collect()
}

fn hop_tu(so: &[f64]) -> Result<[hinh::Diem; 4]> {
    if so.len() != 8 {
        bail!("cần 8 số");
    }
    Ok([0, 1, 2, 3].map(|i| (so[i * 2] as f32, so[i * 2 + 1] as f32)))
}

fn chay(l: &Lenh, du: Vec<u8>, may: &mut Option<MayDoc>) -> Result<(Value, Vec<u8>)> {
    let anh_tra = |a: Anh| (json!({"w": a.w, "h": a.h}), a.d);
    Ok(match l.lenh.as_str() {
        "nap" => {
            let m = match l.may.as_str() {
                "cuda" => May::Cuda,
                "dml" => May::Dml,
                _ => May::Cpu,
            };
            let t = Instant::now();
            if m == May::Cuda {
                ort::ep::cuda::preload_dylibs(l.cuda.as_deref(), l.cudnn.as_deref())?;
                // ort rc.15 chưa có DLL này trong danh sách nạp trước (onnxruntime.preload_dlls của Python có): thiếu thì Conv đầu tiên
                // báo CUDNN_STATUS_SUBLIBRARY_LOADING_FAILED
                if let Some(d) = &l.cudnn {
                    ort::util::preload_dylib(d.join("cudnn_engines_tensor_ir64_9.dll"))?;
                }
            }
            let nap_dll = t.elapsed().as_secs_f64();
            *may = Some(MayDoc::nap(&l.mo_hinh, m, l.luong.max(1))?);
            (
                json!({"giay": t.elapsed().as_secs_f64(), "giay_dll": nap_dll}),
                vec![],
            )
        }
        "ocr" | "ocr_tep" => {
            let t = Instant::now();
            let a = if l.lenh == "ocr" {
                Anh::moi(l.w, l.h, du)?
            } else {
                let im = image::load_from_memory(&du)?.into_rgb8();
                Anh::moi(im.width() as usize, im.height() as usize, im.into_raw())?
            };
            let giai_nen = t.elapsed().as_secs_f64() * 1000.0;
            let co = |t: &str| !l.doi.iter().any(|d| d == t);
            let k = Kieu {
                resize_cv: co("resize"),
                cat_cv: co("cat"),
                hop_cv: co("hop"),
                cls: co("cls"),
            };
            let kq = may.as_mut().context("chưa nạp mô hình")?.doc(&a, k)?;
            (
                json!({"dong": kq.dong, "thoi_gian": kq.thoi_gian, "giai_nen": giai_nen}),
                vec![],
            )
        }
        "giai_nen" => {
            let im = image::load_from_memory(&du)?.into_rgb8();
            anh_tra(Anh::moi(
                im.width() as usize,
                im.height() as usize,
                im.into_raw(),
            )?)
        }
        "co_thumbnail" => {
            let (w, h) = anh::co_thumbnail(l.w, l.h, 1400);
            (json!({"w": w, "h": h}), vec![])
        }
        "resize_pil" => anh_tra(anh::resize_pil(&Anh::moi(l.w, l.h, du)?, l.rw, l.rh)),
        "resize_cv" => anh_tra(anh::resize_cv(&Anh::moi(l.w, l.h, du)?, l.rw, l.rh)),
        "warp" => {
            let (w, h) = (l.rw as f32, l.rh as f32);
            let m =
                hinh::ma_tran_phoi_canh(&hop_tu(&l.so)?, &[(0.0, 0.0), (w, 0.0), (w, h), (0.0, h)])
                    .context("suy biến")?;
            let a = Anh::moi(l.w, l.h, du)?;
            anh_tra(anh::warp_cubic(&a, &m, l.rw, l.rh).context("suy biến")?)
        }
        "hop_nho" => {
            let p: Vec<(i32, i32)> =
                l.so.as_chunks::<2>()
                    .0
                    .iter()
                    .map(|v| (v[0] as i32, v[1] as i32))
                    .collect();
            (json!({"hop": hinh::hop_nho(&p)}), vec![])
        }
        "vien" => {
            let m = image::GrayImage::from_raw(l.w as u32, l.h as u32, du).context("cỡ")?;
            let v: Vec<Vec<(i32, i32)>> = ocr::vien(&m);
            (json!({"vien": v}), vec![])
        }
        "min_rect" => {
            let p: Vec<(i32, i32)> =
                l.so.as_chunks::<2>()
                    .0
                    .iter()
                    .map(|v| (v[0] as i32, v[1] as i32))
                    .collect();
            let r = hinh::min_area_rect(&p).map(|r| [r.cx, r.cy, r.w, r.h, r.goc]);
            (json!({"r": r}), vec![])
        }
        "noi_hop" => (json!({"diem": hinh::noi_hop(&hop_tu(&l.so)?, 1.6)}), vec![]),
        "diem_hop" => {
            let d = hinh::diem_hop(&f32_tu(&du), l.w, l.h, &hop_tu(&l.so)?);
            (json!({"diem": d}), vec![])
        }
        "hop_tu_ban_do" => {
            let h = ocr::hop_tu_ban_do(&f32_tu(&du), l.w, l.h, l.rw, l.rh, Kieu::default());
            (json!({"hop": h}), vec![])
        }
        x => bail!("lệnh lạ: {x}"),
    })
}

fn main() -> Result<()> {
    let mut vao = std::io::stdin().lock();
    let mut ra = std::io::stdout().lock();
    let mut may = None;
    loop {
        let mut dong = String::new();
        if vao.read_line(&mut dong)? == 0 {
            return Ok(());
        }
        let l: Lenh = serde_json::from_str(&dong)?;
        let mut du = vec![0u8; l.n];
        vao.read_exact(&mut du)?;
        let (mut j, b) =
            chay(&l, du, &mut may).unwrap_or_else(|e| (json!({"loi": format!("{e:#}")}), vec![]));
        j["n"] = json!(b.len());
        writeln!(ra, "{j}")?;
        ra.write_all(&b)?;
        ra.flush()?;
    }
}
