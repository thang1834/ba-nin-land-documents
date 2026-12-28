//! In PDF của trang Nhập đơn bằng Chromium không giao diện — như `core/don_dang_ky.pdf_from_html` (bản Python chỉ là lớp gọi tiến trình): cùng
//! trình duyệt tìm theo cùng thứ tự, cùng cờ dòng lệnh, HTML ghi vào thư mục tạm rồi `--print-to-pdf`, chờ tệp PDF ghi xong (Edge trên Windows
//! thoát trước khi tiến trình con ghi xong). Tối đa `PDF_CUNG_LUC` lượt in cùng lúc trong tiến trình này (`routers/nhap_don._PDF`).
//!
//! Byte PDF mỗi lần in một khác (giờ tạo, mã tài liệu) nên hai bản chỉ so được theo cấu trúc: số trang, cỡ trang, chữ.
//!
//! Lượt in chạy SAU commit (`TraLoi::sau` — ngoài hạn 15 giây của phần trước commit, khóa dòng đã nhả), nên hạn chờ chỗ (`PDF_CHO_GIAY`)
//! và hạn của trình duyệt (90 giây) có tác dụng như bản Python. Mọi lỗi (không thấy trình duyệt, quá giờ, không ra tệp, chờ chỗ quá lâu,
//! lopdf không tách được) → [`NHUONG_SAU`]: tuyến chưa ghi gì nên bản Python làm lại từ đầu và báo đúng câu 503 / 422 của nó.
//!
//! Thư mục tạm (HTML có họ tên, số CCCD, ảnh chữ ký + hai mặt thẻ; hồ sơ trình duyệt) tạo riêng quyền 0700 và xóa khi [`ThuMucTam`] bị bỏ
//! — cả khi khách ngắt giữa lượt in (tương lai bị bỏ ở điểm chờ). Máy chủ ARM ít RAM: tối đa `PDF_CUNG_LUC` (2) Chromium cùng lúc trong
//! cửa, cộng tối đa 2 của bản Python (hai hàng riêng) — trần bộ nhớ của đơn vị `banin-cua` tính theo đó.
//!
//! `tach`: PDF đơn + trang CCCD → (các trang đơn, trang cuối) như `don_dang_ky.split_pdf` (bản Python dùng pypdf) — bằng lopdf.

use std::path::{Path, PathBuf};
use std::process::Stdio;
use std::time::Duration;

use tokio::sync::Semaphore;

use super::NHUONG_SAU;
use crate::bang_py::{PDF_CHO_GHI_GIAY, PDF_CHO_GIAY, PDF_CUNG_LUC, PDF_TRINH_DUYET};
use crate::loi_api::{Kq, Loi};

/// `pdf_tu_html(h, cho_giay=90)`
const CHO_GIAY: u64 = 90;
/// Tên tìm trong PATH khi không có ở các đường dẫn quen (`shutil.which` của `find_browser`).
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
async fn cho_file_xong(f: &Path, cho: Duration) -> bool {
    let het = tokio::time::Instant::now() + cho;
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

/// Lỗi của lượt in (chạy sau commit) → [`NHUONG_SAU`], ghi lý do vào nhật ký của cửa.
pub(super) fn nhuong_sau(e: Loi) -> Loi {
    match e {
        Loi::Nhuong(vi) => {
            crate::ghi!("in PDF Nhập đơn nhường Python: {vi}");
            Loi::Nhuong(NHUONG_SAU)
        }
        e => e,
    }
}

/// Thư mục tạm của một lượt in: tạo mới (không có sẵn), quyền 0700 trên Linux; bỏ (xong, lỗi, hay tương lai bị bỏ giữa chừng) thì xóa
/// đồng bộ. Tiến trình con của trình duyệt còn giữ tệp (Windows) thì dọn được bao nhiêu thì dọn, như `ignore_cleanup_errors`.
struct ThuMucTam(PathBuf);

impl ThuMucTam {
    fn tao(p: PathBuf) -> Kq<ThuMucTam> {
        #[cfg_attr(not(unix), allow(unused_mut))] // chỉ Linux đặt quyền 0700
        let mut b = std::fs::DirBuilder::new();
        #[cfg(unix)]
        std::os::unix::fs::DirBuilderExt::mode(&mut b, 0o700);
        b.create(&p).map_err(|_| Loi::Nhuong("không tạo được thư mục tạm để in PDF"))?;
        Ok(ThuMucTam(p))
    }
}

impl Drop for ThuMucTam {
    fn drop(&mut self) {
        let _ = std::fs::remove_dir_all(&self.0);
    }
}

/// HTML của `html_don` → byte PDF khổ A4 như bản in từ trình duyệt. Không làm được → nhường (lỗi thường; bên gọi sau commit đổi bằng
/// [`nhuong_sau`]).
pub(super) async fn pdf_tu_html(html: &str) -> Kq<Vec<u8>> {
    let exe = tim_trinh_duyet().ok_or(Loi::Nhuong("không thấy trình duyệt để in PDF: bản Python trả 503"))?;
    let _cho = tokio::time::timeout(Duration::from_secs(PDF_CHO_GIAY), CHO.acquire())
        .await
        .map_err(|_| Loi::Nhuong("chờ chỗ in PDF quá lâu: bản Python trả 503"))?
        .map_err(|_| Loi::Nhuong("hàng in PDF đã đóng"))?;
    let mut so = [0u8; 8];
    getrandom::fill(&mut so).map_err(|_| Loi::Nhuong("không lấy được số ngẫu nhiên"))?;
    let tm = std::env::temp_dir().join(format!("banin_don_{}_{:016x}", std::process::id(), u64::from_le_bytes(so)));
    in_pdf(&exe, tm, html, Duration::from_secs(PDF_CHO_GHI_GIAY)).await
}

/// `CSP_IN` của `core/don_dang_ky.py` (#1033): sandbox tắt trên Linux, JS phải bật (co trang) nên chặn ở tầng trang — chỉ
/// script/style nội tuyến và ảnh data: của chính html_don, không tải gì từ mạng / tệp khác.
const CSP_IN: &str = "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data:; \
                      font-src data:; base-uri 'none'; form-action 'none'";

/// `_html_in` của bản Python: chèn thẻ meta CSP ngay sau `<head>` (không có thì đặt lên đầu; đã có CSP thì giữ nguyên).
fn html_in(h: &str) -> String {
    if h.contains("Content-Security-Policy") {
        return h.to_string();
    }
    let the = format!("<meta http-equiv=\"Content-Security-Policy\" content=\"{CSP_IN}\">");
    match h.find("<head>") {
        Some(i) => format!("{}<head>{the}{}", &h[..i], &h[i + "<head>".len()..]),
        None => format!("{the}{h}"),
    }
}

async fn in_pdf(exe: &Path, tm: PathBuf, html: &str, cho_ghi: Duration) -> Kq<Vec<u8>> {
    let tm = ThuMucTam::tao(tm)?;
    let hong = |_| Loi::Nhuong("không ghi được thư mục tạm để in PDF");
    let (vao, ra) = (tm.0.join("don.html"), tm.0.join("don.pdf"));
    tokio::fs::write(&vao, html_in(html)).await.map_err(hong)?;
    let mut lenh = tokio::process::Command::new(exe);
    // cờ tắt mạng nền / đồng bộ / cập nhật thành phần / ping liên kết (#1033), cùng danh sách với bản Python
    lenh.args([
        "--headless=new",
        "--disable-gpu",
        "--no-first-run",
        "--no-default-browser-check",
        "--disable-extensions",
        "--disable-background-networking",
        "--disable-sync",
        "--disable-component-update",
        "--no-pings",
    ]);
    if cfg!(target_os = "linux") {
        // Ubuntu 24.04 chặn không gian tên người dùng mà sandbox của Chromium cần (đơn vị banin-cua còn RestrictNamespaces=true — hai chỗ đi
        // cùng nhau, tests/may_chu_trung_tam/test_don_vi_systemd.py); /dev/shm của dịch vụ có thể nhỏ
        lenh.args(LINUX_THEM);
    }
    lenh.arg(format!("--user-data-dir={}", tm.0.join("ho_so_trinh_duyet").display()))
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
    if !cho_file_xong(&ra, cho_ghi).await {
        return Err(Loi::Nhuong("trình duyệt không ra tệp PDF: bản Python báo 422"));
    }
    tokio::fs::read(&ra).await.map_err(|_| Loi::Nhuong("tệp PDF đọc không được"))
}

/// `LINUX_THEM` của `core/don_dang_ky.py`: sandbox của Chromium BẬT (#1033 — bỏ `--no-sandbox`; đơn vị systemd mở
/// không gian tên sandbox cần + profile AppArmor `banin-chromium` cấp userns), ghi bộ nhớ chung ra /tmp.
pub(crate) const LINUX_THEM: [&str; 1] = ["--disable-dev-shm-usage"];

/// `tach_pdf(pdf)`: (các trang đơn, trang cuối — CCCD); một trang → (pdf, None). PDF lopdf không đọc / ghi được → nhường (gọi sau commit:
/// bên gọi đổi sang [`nhuong_sau`]).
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

#[cfg(test)]
mod thu {
    use super::*;

    /// CSP in (#1033) chèn ngay sau `<head>`, trước style/script; đã có CSP thì không chèn hai lần.
    #[test]
    fn html_in_chen_csp() {
        let h = html_in("<!doctype html><html><head><meta charset=\"utf-8\"><style>x</style></head><body>y</body></html>");
        assert!(
            h.contains("<head><meta http-equiv=\"Content-Security-Policy\" content=\"default-src 'none';"),
            "{h}"
        );
        assert!(h.find("Content-Security-Policy") < h.find("<style>"));
        assert_eq!(html_in(&h), h);
        assert!(html_in("<p>x</p>").starts_with("<meta http-equiv=\"Content-Security-Policy\""));
    }

    fn tm_thu(ten: &str) -> PathBuf {
        std::env::temp_dir().join(format!("banin_don_thu_{}_{ten}", std::process::id()))
    }

    /// "Trình duyệt" là chính nhị phân test (thoát ngay vì cờ lạ, không ra PDF): lượt in lỗi, thư mục tạm đã dọn.
    #[tokio::test]
    async fn loi_thi_don_thu_muc() {
        let tm = tm_thu("loi");
        let exe = std::env::current_exe().expect("nhị phân test");
        let kq = in_pdf(&exe, tm.clone(), "<p>Nguyễn Văn A 001090000001</p>", Duration::from_millis(500)).await;
        assert!(matches!(kq, Err(Loi::Nhuong(_))));
        assert!(!tm.exists());
    }

    /// Tương lai bị bỏ giữa lượt chờ tệp (khách ngắt / quá hạn): thư mục tạm vẫn được dọn.
    #[tokio::test]
    async fn bo_giua_chung_van_don_thu_muc() {
        let tm = tm_thu("bo");
        let exe = std::env::current_exe().expect("nhị phân test");
        let kq = tokio::time::timeout(
            Duration::from_millis(300),
            in_pdf(&exe, tm.clone(), "<p>x</p>", Duration::from_secs(30)),
        )
        .await;
        assert!(kq.is_err());
        assert!(!tm.exists());
    }

    /// Thư mục có sẵn (trùng tên) thì không dùng lại; trên Linux chỉ chủ đọc được.
    #[test]
    fn tao_moi_quyen_rieng() {
        let tm = tm_thu("quyen");
        let t = ThuMucTam::tao(tm.clone()).expect("tạo");
        assert!(ThuMucTam::tao(tm.clone()).is_err());
        #[cfg(unix)]
        {
            use std::os::unix::fs::PermissionsExt;
            assert_eq!(std::fs::metadata(&tm).expect("có").permissions().mode() & 0o777, 0o700);
        }
        drop(t);
        assert!(!tm.exists());
    }
}
