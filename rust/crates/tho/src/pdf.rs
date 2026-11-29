//! Số trang PDF hồ sơ như `images.so_trang` của bản Python (`len(pypdfium2.PdfDocument(f))`; không mở được → 0): lopdf đếm cây trang
//! khớp /Count và không mã hóa thì lấy luôn (như `banin day-len`); còn lại hỏi pdfium — thư viện `pdfium.dll` của gói `pypdfium2_raw`
//! (hay `BANIN_PDFIUM_TEP`) nạp động qua crate `pdfium-render`, trong một **tiến trình con** (chính nhị phân này, lệnh ẩn
//! [`LENH_AN`]): PDF làm pdfium sập / treo chỉ mất tiến trình con (quá [`GIAY_TOI_DA`] giây thì giết), máy thợ ghi 0 và làm tiếp. Không
//! thấy / không nạp được pdfium → 0, như bản Python khi thiếu pypdfium2.

use std::fs;
use std::path::Path;
use std::process::{Command, Stdio};
use std::time::{Duration, Instant};

/// Lệnh ẩn của `banin-tho` / `banin-tho-nen`: `__so-trang-pdf <gốc dự án> <PDF>` → in số trang.
pub const LENH_AN: &str = "__so-trang-pdf";
/// Giây chờ tiến trình con đếm một PDF
const GIAY_TOI_DA: u64 = 120;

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
    std::env::current_exe().map_or(0, |exe| so_trang_tien_trinh_con(&exe, goc_du_an, f))
}

/// Đếm bằng pdfium trong tiến trình `exe LENH_AN <gốc> <PDF>`; sập, treo, in lạ → 0.
pub fn so_trang_tien_trinh_con(exe: &Path, goc_du_an: &Path, f: &Path) -> i64 {
    let mut c = Command::new(exe);
    c.arg(LENH_AN)
        .arg(goc_du_an)
        .arg(f)
        .stdin(Stdio::null())
        .stdout(Stdio::piped())
        .stderr(Stdio::null());
    crate::chay::khong_cua_so(&mut c);
    let Ok(mut con) = c.spawn() else { return 0 };
    let het = Instant::now() + Duration::from_secs(GIAY_TOI_DA);
    loop {
        match con.try_wait() {
            Ok(Some(_)) => break,
            Ok(None) if Instant::now() < het => std::thread::sleep(Duration::from_millis(50)),
            _ => {
                let _ = con.kill();
                let _ = con.wait();
                return 0;
            }
        }
    }
    match con.wait_with_output() {
        Ok(o) if o.status.success() => String::from_utf8_lossy(&o.stdout).trim().parse().unwrap_or(0),
        _ => 0,
    }
}

/// Lệnh ẩn [`LENH_AN`] (tiến trình con) → mã thoát.
pub fn lenh_an(argv: &[String]) -> i32 {
    match argv {
        [goc, f] => {
            println!("{}", pdfium::so_trang(Path::new(goc), Path::new(f)));
            0
        }
        _ => 2,
    }
}

#[cfg(windows)]
mod pdfium {
    use std::path::Path;

    use pdfium_render::prelude::Pdfium;

    /// `len(PdfDocument(f))`; không thấy / không nạp được thư viện, không mở được file → 0.
    pub fn so_trang(goc_du_an: &Path, f: &Path) -> i64 {
        let Some(tep) = cau_hinh::python::pdfium_tep(goc_du_an) else {
            return 0;
        };
        let Ok(b) = Pdfium::bind_to_library(&tep) else {
            return 0;
        };
        Pdfium::new(b).load_pdf_from_file(f, None).map_or(0, |d| i64::from(d.pages().len()))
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
    fn rong_va_con_khong_chay_la_0() {
        let d = std::env::temp_dir().join(format!("tho_pdf_{}", std::process::id()));
        let _ = fs::create_dir_all(&d);
        let rong = d.join("rong.pdf");
        let _ = fs::write(&rong, b"");
        assert_eq!(so_trang(&d, &rong), 0);
        // tiến trình con không chạy được (ở đây không có nhị phân banin-tho) → 0
        assert_eq!(so_trang_tien_trinh_con(&d.join("khong_co.exe"), &d, &d.join("a.pdf")), 0);
        let _ = fs::remove_dir_all(&d);
    }
}
