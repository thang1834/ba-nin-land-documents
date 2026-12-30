//! Dựng ảnh trang PDF bằng pdfium như `extract.render_pdf` / `toa_do.pdf_page_image` (pypdfium2): thư viện `pdfium.dll` của gói
//! `pypdfium2_raw` đang cài (hay `BANIN_PDFIUM_TEP`) nạp động qua crate `pdfium-render` — không dựng mã C. Không thấy / không nạp được →
//! nơi gọi nhường bản Python.
//!
//! Cùng cách pypdfium2 `PdfPage.render(scale)`: cỡ `ceil(rộng × scale)` × `ceil(cao × scale)` (rộng / cao = `FPDF_GetPageWidthF` đổi
//! sang số thực 64 bit như ctypes), nền trắng, cờ `FPDF_ANNOT` + đảo thứ tự byte (RGB), `FPDF_RenderPageBitmap` từ góc (0, 0), không
//! vẽ form (Bước 4 không `init_forms`; tài liệu có form → nhường). pdfium không an toàn đa luồng (`Pdfium` của crate không `Send`): một
//! luồng riêng giữ thư viện và làm lần lượt mọi yêu cầu — như `config.KHOA_PDFIUM`.

use std::path::{Path, PathBuf};
use std::sync::mpsc::{self, Sender};
use std::sync::{Mutex, OnceLock};

use pdfium_render::prelude::{PdfBitmapFormat, PdfRenderConfig, Pdfium};

/// Biến môi trường: đường dẫn tuyệt đối tới thư viện pdfium.
pub const BIEN_TEP: &str = cau_hinh::python::BIEN_PDFIUM;
/// `extract.RENDER_SCALE`
pub const RENDER_SCALE: f64 = 300.0 / 72.0;
/// `extract.MAX_RENDER_SIDE`
pub const MAX_RENDER_SIDE: f64 = 3600.0;

/// Ảnh một trang: điểm ảnh RGB liền nhau.
pub struct Anh {
    pub w: u32,
    pub h: u32,
    pub rgb: Vec<u8>,
}

/// Lỗi của một PDF (đọc / dựng); `Nhuong`: dạng bản Rust chưa chắc làm như pypdfium2.
#[derive(Debug)]
pub enum Loi {
    Pdf(String),
    Nhuong(&'static str),
}

/// Thư viện pdfium: biến môi trường, rồi `pypdfium2_raw/pdfium.dll` trong site-packages của Python dự án.
pub fn tim(goc_du_an: &Path) -> Option<PathBuf> {
    cau_hinh::python::pdfium_tep(goc_du_an)
}

/// Cách tính scale của một lần dựng.
#[derive(Clone, Copy)]
enum Co {
    /// `render_pdf`
    Ocr,
    /// `anh_trang_pdf`: cạnh dài
    Canh(f64),
}

enum YeuCau {
    Dung(PathBuf, Option<usize>, Co, Sender<Result<Vec<Anh>, Loi>>),
    MoDuoc(PathBuf, Sender<Result<(), Loi>>),
    CoChu(PathBuf, Sender<Result<bool, Loi>>),
    /// Đổi tên theo mã GCN: cỡ từng trang
    CoTrang(PathBuf, Sender<Result<Vec<(f64, f64)>, Loi>>),
    /// Đổi tên theo mã GCN: dựng các trang (chỉ số từ 0) với cạnh dài ≈ canh
    CacTrang(PathBuf, Vec<usize>, f64, Sender<Result<Vec<Anh>, Loi>>),
    /// Dọn ảnh trang: số trang như `len(pdfium.PdfDocument(f))` (không xét form)
    SoTrang(PathBuf, Sender<Result<usize, Loi>>),
    /// Đổi tên theo mã GCN: chép các trang liền nhau [đầu, cuối] (từ 0) sang file PDF mới
    Tach(PathBuf, usize, usize, PathBuf, Sender<Result<(), Loi>>),
}

static KENH: OnceLock<Result<Mutex<Sender<YeuCau>>, String>> = OnceLock::new();

/// Nạp thư viện một lần mỗi tiến trình (luồng pdfium) → được / lý do.
pub fn nap(tep: &Path) -> Result<(), String> {
    KENH.get_or_init(|| {
        let (gui, nhan) = mpsc::channel::<YeuCau>();
        let (bao, cho) = mpsc::channel::<Result<(), String>>();
        let tep = tep.to_path_buf();
        std::thread::Builder::new()
            .name("pdfium".into())
            .spawn(move || {
                let p = match Pdfium::bind_to_library(&tep) {
                    Ok(b) => Pdfium::new(b),
                    Err(e) => {
                        let _ = bao.send(Err(format!("không nạp được pdfium ({e:?})")));
                        return;
                    }
                };
                let _ = bao.send(Ok(()));
                for yc in nhan {
                    match yc {
                        YeuCau::Dung(f, chi, co, tra) => drop(tra.send(dung(&p, &f, chi, co))),
                        YeuCau::MoDuoc(f, tra) => drop(tra.send(mo_duoc_trong(&p, &f))),
                        YeuCau::CoChu(f, tra) => drop(tra.send(co_chu_trong(&p, &f))),
                        YeuCau::CoTrang(f, tra) => drop(tra.send(co_trang_trong(&p, &f))),
                        YeuCau::CacTrang(f, cac, canh, tra) => drop(tra.send(cac_trang_trong(&p, &f, &cac, canh))),
                        YeuCau::SoTrang(f, tra) => drop(tra.send(so_trang_trong(&p, &f))),
                        YeuCau::Tach(f, dau, cuoi, ra, tra) => drop(tra.send(tach_trong(&p, &f, dau, cuoi, &ra))),
                    }
                }
            })
            .map_err(|e| format!("không mở được luồng pdfium ({e})"))?;
        cho.recv().map_err(|_| "luồng pdfium dừng".to_string())??;
        Ok(Mutex::new(gui))
    })
    .as_ref()
    .map(drop)
    .map_err(Clone::clone)
}

fn hoi<T>(lam: impl FnOnce(Sender<Result<T, Loi>>) -> YeuCau) -> Result<T, Loi> {
    let Some(Ok(k)) = KENH.get() else {
        return Err(Loi::Nhuong("chưa nạp pdfium"));
    };
    let (tra, nhan) = mpsc::channel();
    k.lock()
        .map_err(|_| Loi::Nhuong("luồng pdfium hỏng"))?
        .send(lam(tra))
        .map_err(|_| Loi::Nhuong("luồng pdfium dừng"))?;
    nhan.recv().map_err(|_| Loi::Nhuong("luồng pdfium dừng"))?
}

fn loi_pdf(e: impl std::fmt::Debug) -> Loi {
    Loi::Pdf(format!("{e:?}"))
}

/// Cỡ bitmap của pypdfium2: `math.ceil(kích thước × scale)`
fn ceil(x: f64) -> Result<u16, Loi> {
    let c = x.ceil();
    if !(1.0..=f64::from(u16::MAX)).contains(&c) {
        return Err(Loi::Nhuong("cỡ trang lạ"));
    }
    Ok(c as u16)
}

/// Dựng mọi trang (`render_pdf`): scale = min(`RENDER_SCALE`, `MAX_RENDER_SIDE` / max(rộng, cao, 1)).
pub fn dung_trang(pdf: &Path) -> Result<Vec<Anh>, Loi> {
    hoi(|t| YeuCau::Dung(pdf.to_path_buf(), None, Co::Ocr, t))
}

/// Dựng một trang (1-based) với cạnh dài ≈ `canh` (`toa_do.pdf_page_image`: scale = canh / max(rộng, cao, 1)).
pub fn dung_mot_trang(pdf: &Path, trang: usize, canh: f64) -> Result<Anh, Loi> {
    hoi(|t| YeuCau::Dung(pdf.to_path_buf(), Some(trang), Co::Canh(canh), t))?
        .pop()
        .ok_or(Loi::Pdf("không có trang".into()))
}

/// Mở được bằng pdfium (`inspect_pdf` phần pdfium). PDF có form (AcroForm / XFA — cả PDF ký số): `Loi::Nhuong` — bản Rust không dựng
/// được trang như pypdfium2 (crate luôn khởi tạo form; pypdfium2 không `init_forms` vẫn vẽ annotation), nơi gọi nhường trước khi ghi
/// gì thay vì để hồ sơ thành lỗi giữa lượt (kiểm chéo 27/11/2026: 4 / 5.841 PDF thật có AcroForm).
pub fn mo_duoc(pdf: &Path) -> Result<(), Loi> {
    hoi(|t| YeuCau::MoDuoc(pdf.to_path_buf(), t))
}

fn mo_duoc_trong(p: &Pdfium, pdf: &Path) -> Result<(), Loi> {
    let doc = p.load_pdf_from_file(pdf, None).map_err(loi_pdf)?;
    if doc.form().is_some() {
        return Err(Loi::Nhuong("PDF có form"));
    }
    Ok(())
}

/// Có trang nào có chữ (`text_layer` bằng pypdf chưa có bản Rust: có chữ → nơi gọi nhường).
pub fn co_chu(pdf: &Path) -> Result<bool, Loi> {
    hoi(|t| YeuCau::CoChu(pdf.to_path_buf(), t))
}

fn co_chu_trong(p: &Pdfium, pdf: &Path) -> Result<bool, Loi> {
    let doc = p.load_pdf_from_file(pdf, None).map_err(loi_pdf)?;
    for page in doc.pages().iter() {
        if !page.text().map_err(loi_pdf)?.is_empty() {
            return Ok(true);
        }
    }
    Ok(false)
}

fn dung(p: &Pdfium, pdf: &Path, chi: Option<usize>, co: Co) -> Result<Vec<Anh>, Loi> {
    let doc = p.load_pdf_from_file(pdf, None).map_err(loi_pdf)?;
    if doc.form().is_some() {
        return Err(Loi::Nhuong("PDF có form"));
    }
    let pages = doc.pages();
    let n = usize::try_from(pages.len()).unwrap_or(0);
    if let Some(t) = chi
        && (t == 0 || t > n)
    {
        return Err(Loi::Pdf("list index out of range".into()));
    }
    let mut ra = Vec::new();
    for i in 0..n {
        if chi.is_some_and(|t| t != i + 1) {
            continue;
        }
        ra.push(dung_mot(pages, i, co)?);
    }
    Ok(ra)
}

/// Dựng trang `i` (từ 0) của tài liệu đã mở.
fn dung_mot(pages: &pdfium_render::prelude::PdfPages, i: usize, co: Co) -> Result<Anh, Loi> {
    let page = pages
        .get(i32::try_from(i).map_err(|_| Loi::Nhuong("quá nhiều trang"))?)
        .map_err(loi_pdf)?;
    let (w, h) = (f64::from(page.width().value), f64::from(page.height().value));
    let sc = match co {
        Co::Ocr => RENDER_SCALE.min(MAX_RENDER_SIDE / w.max(h).max(1.0)),
        Co::Canh(c) => c / w.max(h).max(1.0),
    };
    let (bw, bh) = (ceil(w * sc)?, ceil(h * sc)?);
    let cfg = PdfRenderConfig::new()
        .set_fixed_size(i32::from(bw), i32::from(bh))
        .set_format(PdfBitmapFormat::BGRA)
        .render_form_data(true)
        .render_annotations(true)
        .set_reverse_byte_order(true);
    let bm = page.render_with_config(&cfg).map_err(loi_pdf)?;
    let raw = bm.as_raw_bytes();
    let (w, h) = (usize::from(bw), usize::from(bh));
    let buoc = raw.len().checked_div(h).unwrap_or(0);
    if buoc < w * 4 {
        return Err(Loi::Nhuong("bitmap lạ"));
    }
    let mut rgb = Vec::with_capacity(w * h * 3);
    for y in 0..h {
        let dong = raw.get(y * buoc..y * buoc + w * 4).ok_or(Loi::Nhuong("bitmap lạ"))?;
        for px in dong.as_chunks::<4>().0 {
            rgb.extend_from_slice(&px[..3]);
        }
    }
    Ok(Anh {
        w: u32::from(bw),
        h: u32::from(bh),
        rgb,
    })
}

/// Cỡ (rộng, cao) từng trang như `doc[i].get_size()` của pypdfium2 — Đổi tên theo mã GCN kiểm trước khi đọc. Không mở được →
/// `Loi::Pdf` (bản Python: 'pdf_loi'); PDF có form → `Loi::Nhuong`.
pub fn co_trang(pdf: &Path) -> Result<Vec<(f64, f64)>, Loi> {
    hoi(|t| YeuCau::CoTrang(pdf.to_path_buf(), t))
}

fn co_trang_trong(p: &Pdfium, pdf: &Path) -> Result<Vec<(f64, f64)>, Loi> {
    let doc = p.load_pdf_from_file(pdf, None).map_err(loi_pdf)?;
    if doc.form().is_some() {
        return Err(Loi::Nhuong("PDF có form"));
    }
    Ok(doc
        .pages()
        .iter()
        .map(|t| (f64::from(t.width().value), f64::from(t.height().value)))
        .collect())
}

/// Số trang như `len(pdfium.PdfDocument(str(pdf)))` của pypdfium2 (`don_anh_trang._page_count`): không mở được → `Loi::Pdf`. Chỉ đếm, không
/// dựng trang nên PDF có form cũng đếm như pypdfium2.
pub fn so_trang(pdf: &Path) -> Result<usize, Loi> {
    hoi(|t| YeuCau::SoTrang(pdf.to_path_buf(), t))
}

fn so_trang_trong(p: &Pdfium, pdf: &Path) -> Result<usize, Loi> {
    let doc = p.load_pdf_from_file(pdf, None).map_err(loi_pdf)?;
    Ok(usize::try_from(doc.pages().len()).unwrap_or(0))
}

/// Dựng các trang `cac` (chỉ số từ 0) với cạnh dài ≈ `canh` (`doi_ten_gcn._dung_trang`: scale = canh / max(rộng, cao, 1)), một lần mở file.
pub fn dung_cac_trang(pdf: &Path, cac: &[usize], canh: f64) -> Result<Vec<Anh>, Loi> {
    hoi(|t| YeuCau::CacTrang(pdf.to_path_buf(), cac.to_vec(), canh, t))
}

fn cac_trang_trong(p: &Pdfium, pdf: &Path, cac: &[usize], canh: f64) -> Result<Vec<Anh>, Loi> {
    let doc = p.load_pdf_from_file(pdf, None).map_err(loi_pdf)?;
    if doc.form().is_some() {
        return Err(Loi::Nhuong("PDF có form"));
    }
    let pages = doc.pages();
    let n = usize::try_from(pages.len()).unwrap_or(0);
    cac.iter()
        .map(|&i| {
            if i >= n {
                return Err(Loi::Pdf("list index out of range".into()));
            }
            dung_mot(pages, i, Co::Canh(canh))
        })
        .collect()
}

/// `doi_ten_gcn._tach_trang`: chép nguyên các trang [dau, cuoi] (từ 0, liền nhau) của `nguon` sang PDF mới ghi vào `ra` — như pypdfium2
/// `PdfDocument.new()` + `import_pages` (FPDF_ImportPagesByIndex) + `save` (FPDF_SaveAsCopy, cờ 0). Chép thiếu trang → `Loi::Pdf`.
pub fn tach(nguon: &Path, dau: usize, cuoi: usize, ra: &Path) -> Result<(), Loi> {
    hoi(|t| YeuCau::Tach(nguon.to_path_buf(), dau, cuoi, ra.to_path_buf(), t))
}

fn tach_trong(p: &Pdfium, nguon: &Path, dau: usize, cuoi: usize, ra: &Path) -> Result<(), Loi> {
    let goc = p.load_pdf_from_file(nguon, None).map_err(loi_pdf)?;
    let mut moi = p.create_new_pdf().map_err(loi_pdf)?;
    let chi_so = |i: usize| i32::try_from(i).map_err(|_| Loi::Pdf("quá nhiều trang".into()));
    let (d, c) = (chi_so(dau)?, chi_so(cuoi)?);
    moi.pages_mut().copy_page_range_from_document(&goc, d..=c, 0).map_err(loi_pdf)?;
    if usize::try_from(moi.pages().len()).ok() != Some(cuoi + 1 - dau) {
        return Err(Loi::Pdf("không chép đủ trang".into()));
    }
    moi.save_to_file(ra).map_err(loi_pdf)
}
