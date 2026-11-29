//! Thư mục site-packages của Python dự án — nơi có thư viện bản địa mà bản Rust nạp động (pdfium của `pypdfium2_raw`, onnxruntime và
//! mô hình của `rapidocr`): `banin buoc-4`, `banin doi-ten-gcn`, máy thợ `banin-tho` (số trang PDF hồ sơ). Không chạy Python: đoán
//! theo cùng thứ tự máy thợ chọn Python (`BANIN_PYTHON`, `.venv` của dự án, `python` trên PATH), thêm site-packages riêng của người
//! dùng (`%APPDATA%\Python\PythonXY\site-packages`).

use std::path::{Path, PathBuf};

/// Các thư mục site-packages có thật, theo thứ tự ưu tiên.
pub fn site_packages(goc_du_an: &Path) -> Vec<PathBuf> {
    let mut python: Vec<PathBuf> = Vec::new();
    // đường dẫn tương đối (biến môi trường, mục PATH) bỏ qua: không để thư mục đang đứng quyết định thư viện nạp vào
    if let Some(p) = std::env::var_os("BANIN_PYTHON").map(PathBuf::from).filter(|p| p.is_absolute()) {
        python.push(p);
    }
    python.push(goc_du_an.join(".venv").join("Scripts").join("python.exe"));
    python.push(goc_du_an.join(".venv").join("bin").join("python"));
    if let Some(path) = std::env::var_os("PATH") {
        for d in std::env::split_paths(&path).filter(|d| d.is_absolute()) {
            for ten in ["python.exe", "python3", "python"] {
                python.push(d.join(ten));
            }
        }
    }
    let mut ra: Vec<PathBuf> = Vec::new();
    let mut them = |p: PathBuf| {
        if p.is_dir() && !ra.contains(&p) {
            ra.push(p);
        }
    };
    for py in python.into_iter().filter(|p| p.is_file()) {
        let Some(d) = py.parent() else { continue };
        // .venv\Scripts\python.exe → .venv\Lib\site-packages; C:\Python313\python.exe → C:\Python313\Lib\site-packages
        for goc in [d.parent().unwrap_or(d), d] {
            them(goc.join("Lib").join("site-packages"));
            if let Ok(ds) = std::fs::read_dir(goc.join("lib")) {
                for x in ds.flatten() {
                    them(x.path().join("site-packages"));
                }
            }
        }
    }
    if let Some(app) = std::env::var_os("APPDATA").filter(|x| std::path::Path::new(x).is_absolute())
        && let Ok(ds) = std::fs::read_dir(PathBuf::from(app).join("Python"))
    {
        for x in ds.flatten() {
            them(x.path().join("site-packages"));
        }
    }
    ra
}

/// Biến môi trường: đường dẫn tuyệt đối tới thư viện pdfium (thay chỗ tìm trong site-packages).
pub const BIEN_PDFIUM: &str = "BANIN_PDFIUM_TEP";

/// Thư viện pdfium: biến môi trường [`BIEN_PDFIUM`] (đường dẫn tuyệt đối; tương đối thì bỏ qua), rồi `pypdfium2_raw/pdfium.dll`
/// trong site-packages của Python dự án.
pub fn pdfium_tep(goc_du_an: &Path) -> Option<PathBuf> {
    if let Some(p) = std::env::var_os(BIEN_PDFIUM).map(PathBuf::from).filter(|p| p.is_absolute()) {
        return p.is_file().then_some(p);
    }
    let ten = if cfg!(windows) { "pdfium.dll" } else { "libpdfium.so" };
    site_packages(goc_du_an)
        .into_iter()
        .map(|d| d.join("pypdfium2_raw").join(ten))
        .find(|p| p.is_file())
}
