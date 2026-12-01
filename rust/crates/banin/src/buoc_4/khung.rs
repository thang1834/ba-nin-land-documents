//! Tọa độ ô của Bước 4 (`_tinh_khung` → `toa_do.tinh_json`): khung dòng RapidOCR từng trang (ảnh `anh_trang_pdf`: cạnh 1.400 px, xoay
//! theo 'rotation') + hộp từng ô (`loi::toa_do::gan_o`), ghi lại JSON hồ sơ. Máy đọc là `crates/ocr` (RapidOCR Rust, đã qua cổng GĐ5) với
//! thư viện onnxruntime và mô hình của gói Python đang cài; chọn máy như `toa_do.loai_gpu` (`config.RAPIDOCR_GPU`) theo
//! `onnxruntime.get_available_providers()` ([`ocr::ocr::co_may`]): có CUDA → CUDA (DLL CUDA / cuDNN của các gói pip `nvidia-*`), có
//! DirectML → DirectML, không thì CPU `luong_toi_da()` luồng. Có rapidocr mà không dựng được máy đọc → nơi gọi nhường trước khi ghi gì.

use std::borrow::Cow;
use std::path::{Path, PathBuf};
use std::sync::Mutex;

use cau_hinh::json::{J, Tu as JTu};
use loi::gia::{Tu, V};
use loi::toa_do::{TrangKhung, gan_o};
use ocr::{Anh, CauHinh as CauHinhOcr, May, MayDoc};

use super::pdf;
use super::python::site_packages;

/// `toa_do.CANH_ANH`
const CANH_ANH: f64 = 1400.0;
/// `toa_do.COT_KHONG_TIM`
const COT_KHONG_TIM: [&str; 5] = ["B", "M", "N", "R", "AY"];

/// Một máy đọc cho cả lượt (một trang một lúc, như `toa_do._khoa`).
pub struct MayKhung {
    may: Mutex<MayDoc>,
    pub ten: String,
}

/// `toa_do.luong_toi_da()` (`config.RAPIDOCR_LUONG_CPU` = 0): nửa số luồng CPU, ít nhất 1
fn luong_toi_da() -> usize {
    (std::thread::available_parallelism().map_or(2, usize::from) / 2).max(1)
}

/// Thư viện onnxruntime và thư mục mô hình rapidocr của gói Python đang cài.
pub struct NguonOcr {
    sp: PathBuf,
    pub ort: PathBuf,
    mo_hinh: PathBuf,
}

/// Dò rapidocr + onnxruntime trong site-packages (như `toa_do.co_rapidocr`). → Ok(None): không có rapidocr (Bước 4 bản Python không
/// tính tọa độ, không báo); Err: có mà thiếu DLL / mô hình — kể cả có rapidocr mà thiếu onnxruntime: bản Python in `⚠ Tọa độ ô: không
/// tính được — thiếu onnxruntime …` (28/11/2026). Bản Rust không cần cv2 (opencv): thiếu cv2 thì bản Python báo ⚠ không tính, bản
/// Rust vẫn tính tọa độ.
pub fn tim_nguon(goc_du_an: &Path) -> Result<Option<NguonOcr>, String> {
    let sps = site_packages(goc_du_an);
    let Some(sp) = sps
        .iter()
        .find(|d| d.join("rapidocr").is_dir() && d.join("onnxruntime").is_dir())
        .cloned()
    else {
        if sps.iter().any(|d| d.join("rapidocr").is_dir()) {
            return Err("có rapidocr mà thiếu onnxruntime".into());
        }
        return Ok(None);
    };
    let ort = sp.join("onnxruntime").join("capi").join("onnxruntime.dll");
    if !ort.is_file() {
        return Err("không thấy onnxruntime.dll".into());
    }
    let mo_hinh = sp.join("rapidocr").join("models");
    if ocr::ocr::MO_HINH.iter().any(|t| !mo_hinh.join(t).is_file()) {
        return Err("thiếu mô hình rapidocr".into());
    }
    Ok(Some(NguonOcr { sp, ort, mo_hinh }))
}

/// Máy như `toa_do.loai_gpu`: CUDA / DirectML theo `get_available_providers`, không thì CPU.
pub fn chon_may(n: &NguonOcr) -> Result<May, String> {
    let co = |m| ocr::ocr::co_may(&n.ort, m).map_err(|e| format!("không nạp được RapidOCR bản Rust ({})", e.0));
    Ok(if co(May::Cuda)? {
        May::Cuda
    } else if co(May::Dml)? {
        May::Dml
    } else {
        May::Cpu
    })
}

/// Cấu hình máy đọc `may` với `luong` luồng CPU; CUDA mà thiếu DLL CUDA / cuDNN của các gói pip `nvidia-*` → Err (bản Python lùi CPU).
pub fn cau_hinh(n: &NguonOcr, may: May, luong: usize) -> Result<CauHinhOcr, String> {
    let (cuda, cudnn) = if may == May::Cuda {
        let nv = n.sp.join("nvidia");
        let cuda = [
            nv.join("cu13").join("bin").join("x86_64"),
            nv.join("cu12").join("bin"),
            nv.join("cuda_runtime").join("bin"),
        ]
        .into_iter()
        .find(|d| d.is_dir());
        let cudnn = Some(nv.join("cudnn").join("bin")).filter(|d| d.is_dir());
        if cuda.is_none() || cudnn.is_none() {
            return Err("gói onnxruntime-gpu mà thiếu DLL CUDA / cuDNN (bản Python lùi CPU)".into());
        }
        (cuda, cudnn)
    } else {
        (None, None)
    };
    Ok(CauHinhOcr {
        ort: n.ort.clone(),
        mo_hinh: n.mo_hinh.clone(),
        may,
        luong,
        cuda,
        cudnn,
    })
}

/// Dò rapidocr + onnxruntime ([`tim_nguon`]) và dựng máy đọc. → Ok(None): không có rapidocr (Bước 4 bản Python không tính tọa độ);
/// Err: có mà bản Rust không dựng được máy đọc (nhường).
pub fn chuan_bi(goc_du_an: &Path) -> Result<Option<MayKhung>, String> {
    let Some(n) = tim_nguon(goc_du_an)? else {
        return Ok(None);
    };
    let ch = cau_hinh(&n, chon_may(&n)?, luong_toi_da())?;
    let m = MayDoc::nap(&ch).map_err(|e| format!("không nạp được RapidOCR bản Rust ({})", e.0))?;
    let ten = m.may_doc();
    Ok(Some(MayKhung { may: Mutex::new(m), ten }))
}

fn v_tu_j(j: &J) -> Option<V> {
    Some(match j {
        J::Rong => V::Rong,
        J::Dung(b) => V::Dung(*b),
        J::Nguyen(n) => V::So(*n),
        J::Lon(_) => return None,
        J::Thuc(x) => V::Thuc(*x),
        J::Chu(s) => V::Chu(s.clone()),
        J::Ds(d) => V::Ds(d.iter().map(v_tu_j).collect::<Option<_>>()?),
        J::Tu(t) => V::Tu(Tu(t
            .0
            .iter()
            .map(|(k, v)| Some((Cow::Owned(k.clone()), v_tu_j(v)?)))
            .collect::<Option<_>>()?)),
    })
}

/// `toa_do.khung_dong(img)` trên ảnh RGB đã dựng thẳng (dải cắt của lượt đọc lại viết tay — `trang::LLM_CAT_VUNG_VIET_TAY`); lỗi → None.
pub fn khung_anh(may: &MayKhung, img: &image::RgbImage) -> Option<Vec<ocr::DongKhung>> {
    let anh = Anh::moi(img.width() as usize, img.height() as usize, img.as_raw().clone()).ok()?;
    may.may.lock().ok()?.khung_dong(&anh).ok()
}

/// `khung_dong(anh_trang_pdf(pdf, trang, goc))`
fn khung_trang(may: &MayKhung, pdf_path: &Path, trang: usize, goc: i64) -> Option<J> {
    let a = pdf::dung_mot_trang(pdf_path, trang, CANH_ANH).ok()?;
    let mut anh = Anh::moi(a.w as usize, a.h as usize, a.rgb).ok()?;
    anh = match goc.rem_euclid(360) {
        0 => anh,
        90 => anh.xoay_90(),
        180 => anh.xoay_180(),
        270 => anh.xoay_180().xoay_90(),
        _ => return None, // PIL rotate góc lẻ: bản Rust chưa làm — trang không có khung (như ảnh lỗi)
    };
    let dong = may.may.lock().ok()?.khung_dong(&anh).ok()?;
    Some(J::Ds(
        dong.into_iter()
            .map(|(t, x0, y0, x1, y1, d)| J::Ds(vec![J::Chu(t), J::Thuc(x0), J::Thuc(y0), J::Thuc(x1), J::Thuc(y1), J::Thuc(d)]))
            .collect(),
    ))
}

/// `toa_do.tinh_json(json_path, pdf_cua=…, dem=…)` → (số trang vừa tính, số trang thử tính — `dem['thu']`); lỗi → tên loại lỗi (nơi
/// gọi in "không tính được tọa độ ô").
pub fn tinh_json(may: &MayKhung, json_path: &Path, pdf_cua: &[(String, PathBuf)]) -> Result<(usize, usize), &'static str> {
    let b = std::fs::read(json_path).map_err(|_| "OSError")?;
    let mut hs = cau_hinh::json::doc_byte(&b).map_err(|_| "JSONDecodeError")?;
    let J::Tu(t) = &mut hs else { return Err("AttributeError") };
    let la_khung = |pg: &JTu| matches!(pg.lay("khung"), Some(J::Ds(_)));
    // thieu_khung
    let thieu = t.lay("documents").and_then(J::ds).unwrap_or_default().iter().any(|d| {
        d.lay("pages")
            .and_then(J::ds)
            .unwrap_or_default()
            .iter()
            .any(|p| !p.tu().is_some_and(la_khung))
    });
    if !thieu {
        return Ok((0, 0));
    }
    let (mut tinh, mut thu) = (0, 0);
    let mut trang: Vec<(V, V, V, V)> = Vec::new();
    if let Some((_, J::Ds(docs))) = t.0.iter_mut().find(|(k, _)| k == "documents") {
        for d in docs.iter_mut() {
            let J::Tu(d) = d else { return Err("AttributeError") };
            let file = d.lay("file").cloned().ok_or("KeyError")?;
            let loai = d.lay("loai").cloned().unwrap_or(J::Rong);
            let duong = match &file {
                J::Chu(f) => pdf_cua.iter().find(|x| &x.0 == f).map(|x| x.1.clone()),
                _ => None,
            };
            let Some((_, J::Ds(pages))) = d.0.iter_mut().find(|(k, _)| k == "pages") else {
                continue;
            };
            for pg in pages.iter_mut() {
                let J::Tu(pg) = pg else { return Err("AttributeError") };
                if !la_khung(pg) {
                    thu += 1;
                    let so = pg
                        .lay("page")
                        .and_then(|p| if let J::Nguyen(n) = p { usize::try_from(*n).ok() } else { None });
                    let goc = match pg.lay("rotation") {
                        Some(J::Nguyen(n)) => *n,
                        None | Some(J::Rong) => 0,
                        _ => return Err("ValueError"),
                    };
                    let k = match (&duong, so) {
                        (Some(p), Some(s)) => khung_trang(may, p, s, goc),
                        _ => None,
                    };
                    if let Some(k) = k {
                        pg.dat("khung", k);
                        tinh += 1;
                    } else {
                        continue;
                    }
                }
                if let (Some(k), Some(page)) = (pg.lay("khung"), pg.lay("page")) {
                    let (Some(f), Some(p), Some(l), Some(k)) = (v_tu_j(&file), v_tu_j(page), v_tu_j(&loai), v_tu_j(k)) else {
                        return Err("ValueError");
                    };
                    match trang
                        .iter_mut()
                        .find(|x| x.0.bang(&f).unwrap_or(false) && x.1.bang(&p).unwrap_or(false))
                    {
                        Some(x) => (x.2, x.3) = (l, k),
                        None => trang.push((f, p, l, k)),
                    }
                }
            }
        }
    }
    let rows: Vec<V> = t
        .lay("rows")
        .and_then(J::ds)
        .unwrap_or_default()
        .iter()
        .map(v_tu_j)
        .collect::<Option<_>>()
        .ok_or("ValueError")?;
    let tk: Vec<TrangKhung<'_>> = trang
        .iter()
        .map(|(f, p, l, k)| TrangKhung {
            file: f,
            page: p,
            loai: l,
            khung: k,
        })
        .collect();
    let cot_bo: Vec<String> = COT_KHONG_TIM.iter().map(|x| (*x).to_string()).collect();
    let moi = gan_o(&rows, &tk, &cot_bo).map_err(|_| "KhongChac")?;
    if let Some((_, J::Ds(jr))) = t.0.iter_mut().find(|(k, _)| k == "rows") {
        for (r, m) in jr.iter_mut().zip(moi) {
            let J::Tu(r) = r else { continue };
            let m = super::ho_so::json_tu_v(&m);
            match r.0.iter_mut().find(|(k, _)| k == "_fields_src") {
                Some((_, v)) => *v = m,
                None => r.0.push(("_fields_src".into(), m)),
            }
        }
    }
    cau_hinh::tep::ghi_json(json_path, &hs, 1).map_err(|_| "OSError")?;
    Ok((tinh, thu))
}
