//! Tọa độ ô của Bước 4 (`_tinh_khung` → `toa_do.compute_json`): khung dòng RapidOCR từng trang (ảnh `anh_trang_pdf`: cạnh 1.400 px, xoay
//! theo 'rotation') + hộp từng ô (`loi::toa_do::gan_o`), ghi lại JSON hồ sơ. Máy đọc là `crates/ocr` (RapidOCR Rust, đã qua cổng GĐ5) với
//! thư viện onnxruntime và mô hình của gói Python đang cài; chọn máy như `toa_do.gpu_type` (`config.RAPIDOCR_GPU`) theo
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

/// `toa_do.IMAGE_SIDE`
const CANH_ANH: f64 = 1400.0;
/// `toa_do.NOT_FOUND_COLUMNS`
const COT_KHONG_TIM: [&str; 5] = ["B", "M", "N", "R", "AY"];
/// CN-8 (kế hoạch cải thiện, 01/12/2026 — TẮT sẵn tới khi có số đo tỷ lệ người sửa theo trường, `scripts/ty_le_sua.py`): tính tọa độ ô
/// xong thì đối chiếu giá trị LLM đọc của từng ô với khung RapidOCR các trang của hồ sơ (`loi::toa_do::cot_can_xem` — mã định danh khớp
/// tuyệt đối, cột chữ cho lệch); dòng có ô không thấy được thêm vấn đề [`CAN_XEM`] + các cột, vào JSON hồ sơ và bảng rà soát. Chỉ bản
/// Rust (`banin buoc-4` OCR theo đơn vị); bản Python không làm.
pub const DOI_CHIEU_TRUONG: bool = false;
/// Đầu câu vấn đề "cần xem" của một dòng, sau là các cột nối bằng ", " (vd `Cần xem theo RapidOCR: C, I`). Trang Rà soát OCR đọc đầu
/// câu này để tô ô — đổi thì đổi cả `ui/web`. Không chứa chữ khóa tô vàng hàng (`review.YELLOW_ISSUE`).
pub const CAN_XEM: &str = "Cần xem theo RapidOCR: ";

/// (ID dòng, câu vấn đề cần xem) của các dòng có ô cần xem.
pub type CanXem = Vec<(String, String)>;

/// Đối chiếu các dòng của một hồ sơ với khung mọi trang đã có khung. Dòng mà phần Rust không chắc (`KhongChac`) hay không có ID thì bỏ
/// qua.
fn doi_chieu(rows: &[V], tk: &[TrangKhung<'_>]) -> CanXem {
    let khung: Vec<&V> = tk.iter().map(|t| t.khung).collect();
    rows.iter()
        .filter_map(|r| {
            let V::Tu(t) = r.that() else { return None };
            let id = t.lay("_id").and_then(V::chu)?.to_string();
            let cot = loi::toa_do::cot_can_xem(t, &khung).ok()?;
            (!cot.is_empty()).then(|| (id, format!("{CAN_XEM}{}", cot.join(", "))))
        })
        .collect()
}

/// `_issues` của một dòng JSON hồ sơ: bỏ câu cần xem cũ (tính lại), thêm `cau` nếu có. `_issues` không phải danh sách → để nguyên.
fn dat_can_xem_j(r: &mut JTu, cau: Option<&str>) {
    let mut ds = match r.lay("_issues") {
        Some(J::Ds(d)) => d.clone(),
        None => Vec::new(),
        Some(_) => return,
    };
    let co = r.lay("_issues").is_some();
    ds.retain(|x| !matches!(x, J::Chu(s) if s.starts_with(CAN_XEM)));
    if let Some(c) = cau {
        ds.push(J::Chu(c.to_string()));
    }
    if co || !ds.is_empty() {
        r.dat("_issues", J::Ds(ds));
    }
}

/// Thêm câu cần xem vào `_issues` của dòng bảng rà soát có ID trong `can` (dòng của lượt OCR, chưa có câu cũ).
pub fn them_can_xem(rows: &mut [Tu], can: &[(String, String)]) {
    if can.is_empty() {
        return;
    }
    for r in rows.iter_mut() {
        let Some(cau) = r
            .lay("_id")
            .and_then(V::chu)
            .and_then(|id| can.iter().find(|x| x.0 == id))
            .map(|x| x.1.clone())
        else {
            continue;
        };
        match r.0.iter_mut().find(|(k, _)| k == "_issues") {
            Some((_, v)) => {
                let mut d = match v.that() {
                    V::Ds(d) => d.clone(),
                    _ => continue,
                };
                d.push(V::Chu(cau));
                *v = V::Ds(d);
            }
            None => r.0.push((Cow::Borrowed("_issues"), V::Ds(vec![V::Chu(cau)]))),
        }
    }
}

/// Một máy đọc cho cả lượt (một trang một lúc, như `toa_do._lock`).
pub struct MayKhung {
    may: Mutex<MayDoc>,
    pub ten: String,
}

/// `toa_do.max_threads()` (`config.RAPIDOCR_LUONG_CPU` = 0): nửa số luồng CPU, ít nhất 1
fn luong_toi_da() -> usize {
    (std::thread::available_parallelism().map_or(2, usize::from) / 2).max(1)
}

/// Thư viện onnxruntime và thư mục mô hình rapidocr của gói Python đang cài.
pub struct NguonOcr {
    sp: PathBuf,
    pub ort: PathBuf,
    mo_hinh: PathBuf,
}

/// Dò rapidocr + onnxruntime trong site-packages (như `toa_do.has_rapidocr`). → Ok(None): không có rapidocr (Bước 4 bản Python không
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

/// Máy như `toa_do.gpu_type`: CUDA / DirectML theo `get_available_providers`, không thì CPU.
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

/// `toa_do.row_frames(img)` trên ảnh RGB đã dựng thẳng (dải cắt của lượt đọc lại viết tay — `trang::LLM_CROP_HANDWRITING_REGION`); lỗi → None.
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

/// `toa_do.compute_json(json_path, pdf_cua=…, dem=…)` → (số trang vừa tính, số trang thử tính — `dem['thu']`, dòng cần xem khi
/// `doi_chieu_truong` — [`DOI_CHIEU_TRUONG`]); lỗi → tên loại lỗi (nơi gọi in "không tính được tọa độ ô").
pub fn tinh_json(
    may: &MayKhung,
    json_path: &Path,
    pdf_cua: &[(String, PathBuf)],
    doi_chieu_truong: bool,
) -> Result<(usize, usize, CanXem), &'static str> {
    let b = std::fs::read(json_path).map_err(|_| "OSError")?;
    let mut hs = cau_hinh::json::doc_byte(&b).map_err(|_| "JSONDecodeError")?;
    let J::Tu(t) = &mut hs else { return Err("AttributeError") };
    if !thieu_khung(t) {
        return Ok((0, 0, Vec::new()));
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
    let can = gan_hop(t, &trang, doi_chieu_truong)?;
    cau_hinh::tep::ghi_json(json_path, &hs, 1).map_err(|_| "OSError")?;
    Ok((tinh, thu, can))
}

fn la_khung(pg: &JTu) -> bool {
    matches!(pg.lay("khung"), Some(J::Ds(_)))
}

/// `toa_do.missing_frames`: có trang (của `documents[].pages`) chưa có khung.
fn thieu_khung(t: &JTu) -> bool {
    t.lay("documents").and_then(J::ds).unwrap_or_default().iter().any(|d| {
        d.lay("pages")
            .and_then(J::ds)
            .unwrap_or_default()
            .iter()
            .any(|p| !p.tu().is_some_and(la_khung))
    })
}

/// Phần sau khi tính khung của [`tinh_json`]: hộp từng ô vào `_fields_src` của các dòng (`trang`: (file, page, loai, khung) các trang
/// có khung). `doi_chieu_truong` thì đối chiếu từng trường và đặt lại câu cần xem trong `_issues` — chỉ khi MỌI trang của hồ sơ có khung
/// (mức hồ sơ: trang tính khung lỗi hay thiếu thì không biết giá trị nằm ở trang nào, đối chiếu sẽ báo nhầm → không kết luận cả hồ sơ).
fn gan_hop(t: &mut JTu, trang: &[(V, V, V, V)], doi_chieu_truong: bool) -> Result<CanXem, &'static str> {
    let du_khung = !thieu_khung(t);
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
    let can = if doi_chieu_truong && du_khung {
        doi_chieu(&rows, &tk)
    } else {
        Vec::new()
    };
    if let Some((_, J::Ds(jr))) = t.0.iter_mut().find(|(k, _)| k == "rows") {
        for (r, m) in jr.iter_mut().zip(moi) {
            let J::Tu(r) = r else { continue };
            let m = super::ho_so::json_tu_v(&m);
            match r.0.iter_mut().find(|(k, _)| k == "_fields_src") {
                Some((_, v)) => *v = m,
                None => r.0.push(("_fields_src".into(), m)),
            }
            if doi_chieu_truong {
                let cau = r
                    .lay("_id")
                    .and_then(J::chu)
                    .and_then(|id| can.iter().find(|x| x.0 == id))
                    .map(|x| x.1.clone());
                dat_can_xem_j(r, cau.as_deref());
            }
        }
    }
    Ok(can)
}

#[cfg(test)]
mod tests {
    use super::*;

    fn dong_khung(t: &str, y: f64) -> V {
        V::Ds(vec![
            V::from(t),
            V::Thuc(0.1),
            V::Thuc(y),
            V::Thuc(0.6),
            V::Thuc(y + 0.04),
            V::Thuc(0.9),
        ])
    }

    fn dong(id: &str, i: &str, h: &str) -> V {
        V::Tu(Tu(vec![
            (Cow::Borrowed("_id"), V::from(id)),
            (Cow::Borrowed("H"), V::from(h)),
            (Cow::Borrowed("I"), V::from(i)),
            (Cow::Borrowed("V"), V::from("99")),
        ]))
    }

    fn van_de(r: &Tu) -> Vec<String> {
        match r.lay("_issues").map(V::that) {
            Some(V::Ds(d)) => d.iter().map(|x| x.chu().unwrap_or_default().to_string()).collect(),
            _ => Vec::new(),
        }
    }

    #[test]
    fn doi_chieu_dinh_danh_chat() {
        let khung = V::Ds(vec![
            dong_khung("Số định danh: 001060012345", 0.1),
            dong_khung("Họ và tên: TRẦN THỊ BÊ", 0.2),
        ]);
        let (f, p, l) = (V::from("gt.pdf"), V::So(1), V::from("GT"));
        let tk = [TrangKhung {
            file: &f,
            page: &p,
            loai: &l,
            khung: &khung,
        }];
        let rows = [
            dong("HS1#1", "001060012345", "Trần Thị Bê"),
            dong("HS1#2", "001060012346", "Trần Thị Bé"), // sai một chữ số → I cần xem; tên lệch dấu vẫn qua; V (quy đổi) không xét
            V::Tu(Tu(vec![(Cow::Borrowed("I"), V::from("1"))])), // không có ID: bỏ qua
        ];
        assert_eq!(doi_chieu(&rows, &tk), vec![("HS1#2".to_string(), format!("{CAN_XEM}I"))]);
        assert!(doi_chieu(&rows, &[]).is_empty());
    }

    #[test]
    fn van_de_can_xem_tinh_lai_trong_json() {
        let mut r = JTu::default();
        dat_can_xem_j(&mut r, None);
        assert!(r.lay("_issues").is_none());
        r.dat("_issues", J::Ds(vec![J::Chu("khác".into()), J::Chu(format!("{CAN_XEM}C"))]));
        dat_can_xem_j(&mut r, Some(&format!("{CAN_XEM}I, J")));
        assert_eq!(
            r.lay("_issues"),
            Some(&J::Ds(vec![J::Chu("khác".into()), J::Chu(format!("{CAN_XEM}I, J"))]))
        );
        dat_can_xem_j(&mut r, None);
        assert_eq!(r.lay("_issues"), Some(&J::Ds(vec![J::Chu("khác".into())])));
    }

    /// Hồ sơ giả: GT trang 1 có khung (số định danh 001060012345), trang 2 khung `k2` (None = chưa có); dòng HS1#1 đọc I sai một chữ số,
    /// đã có câu cần xem cũ + một vấn đề khác.
    fn ho_so_gia(k2: Option<&str>) -> JTu {
        let p2 = k2.map_or_else(|| r#"{"page": 2}"#.to_string(), |k| format!(r#"{{"page": 2, "khung": {k}}}"#));
        let s = format!(
            r#"{{"documents": [{{"file": "gt.pdf", "loai": "GT", "pages": [
                {{"page": 1, "khung": [["Số định danh: 001060012345", 0.1, 0.1, 0.6, 0.14, 0.9]]}}, {p2}]}}],
              "rows": [{{"_id": "HS1#1", "I": "001060012346", "_issues": ["khác", "{CAN_XEM}C"]}}]}}"#
        );
        match cau_hinh::json::doc(&s).unwrap() {
            J::Tu(t) => t,
            _ => panic!("hồ sơ giả không phải dict"),
        }
    }

    /// `trang` như vòng tính khung của `tinh_json`: (file, page, loai, khung) các trang có khung.
    fn trang_co_khung(t: &JTu) -> Vec<(V, V, V, V)> {
        let mut ra = Vec::new();
        for d in t.lay("documents").and_then(J::ds).unwrap_or_default() {
            for p in d.lay("pages").and_then(J::ds).unwrap_or_default() {
                if let (Some(k), Some(page)) = (p.lay("khung"), p.lay("page")) {
                    let v = |j: Option<&J>| v_tu_j(j.unwrap()).unwrap();
                    ra.push((v(d.lay("file")), v(Some(page)), v(d.lay("loai")), v(Some(k))));
                }
            }
        }
        ra
    }

    fn ghi(t: &JTu) -> String {
        cau_hinh::json::ghi(&J::Tu(t.clone()), Some(1), false)
    }

    #[test]
    fn doi_chieu_chi_khi_moi_trang_co_khung() {
        // trang 2 thiếu khung (tính lỗi): không kết luận cả hồ sơ, câu cần xem cũ bỏ
        let mut t = ho_so_gia(None);
        let tr = trang_co_khung(&t);
        assert!(gan_hop(&mut t, &tr, true).unwrap().is_empty());
        let r = &t.lay("rows").and_then(J::ds).unwrap()[0];
        assert_eq!(r.lay("_issues"), Some(&J::Ds(vec![J::Chu("khác".into())])));
        // đủ khung (trang 2 trắng: khung rỗng vẫn là đã tính): I sai một chữ số → cần xem
        let mut t = ho_so_gia(Some("[]"));
        let tr = trang_co_khung(&t);
        let cau = format!("{CAN_XEM}I");
        assert_eq!(gan_hop(&mut t, &tr, true).unwrap(), vec![("HS1#1".to_string(), cau.clone())]);
        let r = &t.lay("rows").and_then(J::ds).unwrap()[0];
        assert_eq!(r.lay("_issues"), Some(&J::Ds(vec![J::Chu("khác".into()), J::Chu(cau)])));
    }

    #[test]
    fn co_tat_giu_nguyen_dau_ra() {
        // bản không có tính năng (trước CN-8): chỉ ghi hộp từng ô vào `_fields_src`
        fn gan_hop_cu(t: &mut JTu, trang: &[(V, V, V, V)]) {
            let rows: Vec<V> = t.lay("rows").and_then(J::ds).unwrap().iter().map(|r| v_tu_j(r).unwrap()).collect();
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
            let moi = gan_o(&rows, &tk, &cot_bo).unwrap();
            let Some((_, J::Ds(jr))) = t.0.iter_mut().find(|(k, _)| k == "rows") else {
                panic!("thiếu rows")
            };
            for (r, m) in jr.iter_mut().zip(moi) {
                let J::Tu(r) = r else { continue };
                let m = super::super::ho_so::json_tu_v(&m);
                match r.0.iter_mut().find(|(k, _)| k == "_fields_src") {
                    Some((_, v)) => *v = m,
                    None => r.0.push(("_fields_src".into(), m)),
                }
            }
        }
        for k2 in [None, Some("[]")] {
            let (mut moi, mut cu) = (ho_so_gia(k2), ho_so_gia(k2));
            let tr = trang_co_khung(&moi);
            let can = gan_hop(&mut moi, &tr, false).unwrap();
            gan_hop_cu(&mut cu, &tr);
            assert!(can.is_empty());
            assert_eq!(ghi(&moi), ghi(&cu)); // JSON hồ sơ: từng byte như cũ (câu cần xem cũ cũng để nguyên)
            // bật cờ thì khác (để chắc phép so trên không trống nghĩa)
            if k2.is_some() {
                let mut bat = ho_so_gia(k2);
                let _ = gan_hop(&mut bat, &tr, true);
                assert_ne!(ghi(&bat), ghi(&cu));
            }
            // bảng rà soát: danh sách cần xem rỗng → dòng giữ nguyên
            let mut rows = vec![Tu(vec![
                (Cow::Borrowed("_id"), V::from("HS1#1")),
                (Cow::Borrowed("_issues"), V::Ds(vec![V::from("khác")])),
            ])];
            let truoc = format!("{rows:?}");
            them_can_xem(&mut rows, &can);
            assert_eq!(format!("{rows:?}"), truoc);
        }
    }

    #[test]
    fn them_vao_dong_bang() {
        let mut rows = vec![
            Tu(vec![(Cow::Borrowed("_id"), V::from("A#1"))]),
            Tu(vec![
                (Cow::Borrowed("_id"), V::from("A#2")),
                (Cow::Borrowed("_issues"), V::Ds(vec![V::from("x")])),
            ]),
        ];
        them_can_xem(&mut rows, &[("A#2".into(), format!("{CAN_XEM}C")), ("B#1".into(), "y".into())]);
        assert!(van_de(&rows[0]).is_empty());
        assert_eq!(van_de(&rows[1]), vec!["x".to_string(), format!("{CAN_XEM}C")]);
    }
}
