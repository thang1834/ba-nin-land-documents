//! Số trang PDF hồ sơ như `images.so_trang` của bản Python (`len(pypdfium2.PdfDocument(f))`; không mở được → 0): lopdf đếm cây trang
//! khớp /Count và không mã hóa thì lấy luôn (như `banin day-len`); còn lại hỏi pdfium — thư viện `pdfium.dll` của gói `pypdfium2_raw`
//! (hay `BANIN_PDFIUM_TEP`) nạp động qua crate `pdfium-render`, một luồng riêng giữ thư viện (pdfium không an toàn đa luồng). Không
//! thấy / không nạp được pdfium → 0, như bản Python khi thiếu pypdfium2.

use std::fs;
use std::path::Path;

/// Số trang của `f`; `goc_du_an`: nơi tìm Python dự án (site-packages có `pypdfium2_raw`).
pub fn so_trang(goc_du_an: &Path, f: &Path) -> i64 {
    let (n, loi) = cau_hinh::pdf::inspect_pdf(f);
    if loi.contains("EmptyFileError") {
        return 0;
    }
    if loi.is_empty()
        && let Ok(b) = fs::read(f)
        && let Ok(m) = lopdf::Document::load_metadata_mem(&b)
        && m.page_count == n
        && !m.encrypted
    {
        return i64::from(n);
    }
    pdfium::so_trang(goc_du_an, f)
}

#[cfg(windows)]
mod pdfium {
    use std::path::{Path, PathBuf};
    use std::sync::mpsc::{self, Sender};
    use std::sync::{Mutex, OnceLock};

    use pdfium_render::prelude::Pdfium;

    type YeuCau = (PathBuf, Sender<i64>);

    static KENH: OnceLock<Option<Mutex<Sender<YeuCau>>>> = OnceLock::new();

    pub fn so_trang(goc_du_an: &Path, f: &Path) -> i64 {
        let Some(k) = KENH.get_or_init(|| mo(goc_du_an)) else {
            return 0;
        };
        let (tra, nhan) = mpsc::channel();
        if k.lock().ok().and_then(|g| g.send((f.to_path_buf(), tra)).ok()).is_none() {
            return 0;
        }
        nhan.recv().unwrap_or(0)
    }

    fn mo(goc_du_an: &Path) -> Option<Mutex<Sender<YeuCau>>> {
        let tep = cau_hinh::python::pdfium_tep(goc_du_an)?;
        let (gui, nhan) = mpsc::channel::<YeuCau>();
        let (bao, cho) = mpsc::channel::<bool>();
        std::thread::Builder::new()
            .name("pdfium".into())
            .spawn(move || {
                let Ok(b) = Pdfium::bind_to_library(&tep) else {
                    let _ = bao.send(false);
                    return;
                };
                let p = Pdfium::new(b);
                let _ = bao.send(true);
                for (f, tra) in nhan {
                    let n = p.load_pdf_from_file(&f, None).map_or(0, |d| i64::from(d.pages().len()));
                    let _ = tra.send(n);
                }
            })
            .ok()?;
        cho.recv().ok().filter(|x| *x)?;
        Some(Mutex::new(gui))
    }
}

#[cfg(not(windows))]
mod pdfium {
    use std::path::Path;

    /// Máy thợ chỉ chạy trên Windows; nơi khác không nạp pdfium.
    pub fn so_trang(_goc_du_an: &Path, _f: &Path) -> i64 {
        0
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn rong_va_khong_mo_duoc_la_0() {
        let d = std::env::temp_dir().join(format!("tho_pdf_{}", std::process::id()));
        let _ = fs::create_dir_all(&d);
        let rong = d.join("rong.pdf");
        let _ = fs::write(&rong, b"");
        assert_eq!(so_trang(&d, &rong), 0);
        assert_eq!(so_trang(&d, &d.join("khong_co.pdf")), 0);
        let _ = fs::remove_dir_all(&d);
    }
}
