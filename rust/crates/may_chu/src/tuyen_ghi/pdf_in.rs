//! In PDF của trang Nhập đơn bằng Chromium không giao diện — như `core/don_dang_ky.pdf_tu_html` (bản Python chỉ là lớp gọi tiến trình): cùng
//! trình duyệt tìm theo cùng thứ tự, cùng cờ dòng lệnh, HTML ghi vào thư mục tạm rồi `--print-to-pdf`, chờ tệp PDF ghi xong (Edge trên Windows
//! thoát trước khi tiến trình con ghi xong). Tối đa `PDF_CUNG_LUC` lượt in cùng lúc trong tiến trình này (`routers/nhap_don._PDF`).
//!
//! Byte PDF mỗi lần in một khác (giờ tạo, mã tài liệu) nên hai bản chỉ so được theo cấu trúc: số trang, cỡ trang, chữ. Mọi lỗi (không thấy
//! trình duyệt, quá giờ, không ra tệp, chờ chỗ trống quá lâu) → nhường bản Python: nó báo đúng câu 503 / 422 của mình.
//!
//! `tach`: PDF đơn + trang CCCD → (các trang đơn, trang cuối) như `don_dang_ky.tach_pdf` (bản Python dùng pypdf) — bằng lopdf.

use std::path::{Path, PathBuf};
use std::process::Stdio;
use std::time::Duration;

use tokio::sync::Semaphore;

use crate::bang_py::{PDF_CHO_GHI_GIAY, PDF_CHO_GIAY, PDF_CUNG_LUC, PDF_TRINH_DUYET};
use crate::loi_api::{Kq, Loi};

/// `pdf_tu_html(h, cho_giay=90)`
const CHO_GIAY: u64 = 90;
/// Tên tìm trong PATH khi không có ở các đường dẫn quen (`shutil.which` của `tim_trinh_duyet`).
const TEN_TRONG_PATH: [&str; 6] = [
    "msedge",
    "google-chrome",
    "google-chrome-stable",
    "chromium",
    "chromium-browser",
    "chrome",
];

static CHO: Semaphore = Semaphore::const_new(PDF_CUNG_LUC);

/// `tim_trinh_duyet()`
fn tim_trinh_duyet() -> Option<PathBuf> {
    if let Some(f) = PDF_TRINH_DUYET.iter().find(|f| Path::new(f).is_file()) {
        return Some(PathBuf::from(f));
    }
    let path = std::env::var_os("PATH")?;
    for ten in TEN_TRONG_PATH {
        for d in std::env::split_paths(&path) {
            let f = d.join(if cfg!(windows) { format!("{ten}.exe") } else { ten.to_string() });
            if f.is_file() {
                return Some(f);
            }
        }
    }
    None
}

/// `Path.as_uri()`: file:///C:/… (Windows) hay file:///… (Linux), ký tự ngoài tập an toàn mã hóa %XX.
fn uri(p: &Path) -> String {
    let s = p.to_string_lossy().replace('\\', "/");
    let s = s.strip_prefix('/').unwrap_or(&s);
    format!("file:///{}", crate::tep::quote(s, b"/:"))
}

/// `_cho_file_xong`: tệp có và cỡ đứng yên hai nhịp 0,25 giây liền trước hạn.
async fn cho_file_xong(f: &Path) -> bool {
    let het = tokio::time::Instant::now() + Duration::from_secs(PDF_CHO_GHI_GIAY);
    let (mut cu, mut lan) = (-1i64, 0);
    while tokio::time::Instant::now() < het {
        let co = tokio::fs::metadata(f).await.map_or(-1, |m| m.len() as i64);
        if co > 0 && co == cu {
            lan += 1;
            if lan >= 2 {
                return true;
            }
        } else {
            lan = 0;
        }
        cu = co;
        tokio::time::sleep(Duration::from_millis(250)).await;
    }
    false
}

/// HTML của `html_don` → byte PDF khổ A4 như bản in từ trình duyệt. Không làm được → nhường bản Python.
pub(super) async fn pdf_tu_html(html: &str) -> Kq<Vec<u8>> {
    let exe = tim_trinh_duyet().ok_or(Loi::Nhuong("không thấy trình duyệt để in PDF: bản Python trả 503"))?;
    let _cho = tokio::time::timeout(Duration::from_secs(PDF_CHO_GIAY), CHO.acquire())
        .await
        .map_err(|_| Loi::Nhuong("chờ chỗ in PDF quá lâu: bản Python trả 503"))?
        .map_err(|_| Loi::Nhuong("hàng in PDF đã đóng"))?;
    let mut so = [0u8; 8];
    getrandom::fill(&mut so).map_err(|_| Loi::Nhuong("không lấy được số ngẫu nhiên"))?;
    let tm = std::env::temp_dir().join(format!("banin_don_{}_{:016x}", std::process::id(), u64::from_le_bytes(so)));
    let kq = in_pdf(&exe, &tm, html).await;
    // tiến trình con của trình duyệt có thể còn giữ tệp: dọn được bao nhiêu thì dọn (như ignore_cleanup_errors)
    let _ = tokio::fs::remove_dir_all(&tm).await;
    kq
}

async fn in_pdf(exe: &Path, tm: &Path, html: &str) -> Kq<Vec<u8>> {
    let hong = |_| Loi::Nhuong("không ghi được thư mục tạm để in PDF");
    tokio::fs::create_dir_all(tm).await.map_err(hong)?;
    let (vao, ra) = (tm.join("don.html"), tm.join("don.pdf"));
    tokio::fs::write(&vao, html).await.map_err(hong)?;
    let mut lenh = tokio::process::Command::new(exe);
    lenh.args([
        "--headless=new",
        "--disable-gpu",
        "--no-first-run",
        "--no-default-browser-check",
        "--disable-extensions",
    ]);
    if cfg!(target_os = "linux") {
        // Ubuntu 24.04 chặn không gian tên người dùng mà sandbox của Chromium cần; /dev/shm của dịch vụ có thể nhỏ
        lenh.args(["--no-sandbox", "--disable-dev-shm-usage"]);
    }
    lenh.arg(format!("--user-data-dir={}", tm.join("ho_so_trinh_duyet").display()))
        .arg("--no-pdf-header-footer")
        .arg(format!("--print-to-pdf={}", ra.display()))
        .arg(uri(&vao))
        .stdin(Stdio::null())
        .stdout(Stdio::null())
        .stderr(Stdio::null())
        .kill_on_drop(true);
    #[cfg(windows)]
    lenh.creation_flags(0x0800_0000); // CREATE_NO_WINDOW
    let mut con = lenh.spawn().map_err(|_| Loi::Nhuong("không chạy được trình duyệt để in PDF"))?;
    if tokio::time::timeout(Duration::from_secs(CHO_GIAY), con.wait()).await.is_err() {
        let _ = con.kill().await;
        return Err(Loi::Nhuong("trình duyệt in PDF quá giờ: bản Python báo 422"));
    }
    if !cho_file_xong(&ra).await {
        return Err(Loi::Nhuong("trình duyệt không ra tệp PDF: bản Python báo 422"));
    }
    tokio::fs::read(&ra).await.map_err(|_| Loi::Nhuong("tệp PDF đọc không được"))
}

/// `tach_pdf(pdf)`: (các trang đơn, trang cuối — CCCD); một trang → (pdf, None). PDF lopdf không đọc / ghi được → nhường (bản Python
/// báo 422 loi_pdf khi pypdf hỏng).
pub(super) fn tach(pdf: &[u8]) -> Kq<(Vec<u8>, Option<Vec<u8>>)> {
    let hong = |_| Loi::Nhuong("lopdf không tách được PDF trình duyệt in");
    let goc = lopdf::Document::load_mem(pdf).map_err(hong)?;
    let n = goc.get_pages().len() as u32;
    if n <= 1 {
        return Ok((pdf.to_vec(), None));
    }
    let phan = |bo: Vec<u32>| -> Kq<Vec<u8>> {
        let mut d = goc.clone();
        d.delete_pages(&bo);
        d.prune_objects();
        d.compress();
        let mut b = Vec::new();
        d.save_to(&mut b).map_err(|_| Loi::Nhuong("lopdf không ghi được PDF đã tách"))?;
        Ok(b)
    };
    Ok((phan(vec![n])?, Some(phan((1..n).collect())?)))
}
