//! `tho.KhoDem`: tệp đã kéo từ kho tệp của máy chủ, giữ trên đĩa máy thợ theo sha256 — lần OCR sau của cùng đơn vị không tải lại. Tệp
//! không dùng quá `ngay_giu` ngày bị xóa khi máy thợ khởi động. Cùng thư mục (%LOCALAPPDATA%\BaNin\tho\tep) và cùng cách đặt tên với bản
//! Python nên hai bản dùng chung bộ đệm.
//!
//! Thêm: `TamThoi` — thư mục tạm `banin_tho_*` tự xóa (tempfile.TemporaryDirectory).

use std::fs;
use std::path::{Path, PathBuf};
use std::time::{Duration, SystemTime};

use crate::may_chu::{Kq, Loi, MayChu};
use crate::py;

pub struct KhoDem {
    goc: PathBuf,
}

impl KhoDem {
    pub fn moi(goc: &Path, ngay_giu: u64) -> Kq<KhoDem> {
        fs::create_dir_all(goc)?;
        let han = SystemTime::now().checked_sub(Duration::from_secs(ngay_giu * 86400));
        for con in fs::read_dir(goc)?.flatten() {
            let Ok(ds) = fs::read_dir(con.path()) else { continue };
            for f in ds.flatten() {
                let cu = f.metadata().and_then(|m| m.modified()).is_ok_and(|t| han.is_some_and(|h| t < h));
                if cu {
                    let _ = fs::remove_file(f.path());
                }
            }
        }
        Ok(KhoDem { goc: goc.to_path_buf() })
    }

    /// Đường dẫn tệp `sha256` (cỡ `co`) trong bộ đệm, chưa có thì tải về (GET /api/v1/tho/tep/{sha256}) và kiểm sha256.
    pub fn lay(&self, mc: &MayChu, sha256: &str, co: Option<u64>) -> Kq<PathBuf> {
        // tên tệp trong bộ đệm: chỉ nhận đúng dạng sha256 hex (máy chủ không gửi gì khác)
        if sha256.len() != 64 || !sha256.bytes().all(|b| b.is_ascii_digit() || (b'a'..=b'f').contains(&b)) {
            return Err(Loi::GoiLa("gói vùng tạm có sha256 lạ".into()));
        }
        let dich = self.goc.join(py::dau(sha256, 2)).join(sha256);
        if let Ok(m) = fs::metadata(&dich)
            && m.is_file()
            && Some(m.len()) == co
        {
            // os.utime: tệp vừa dùng không bị dọn
            if let Ok(f) = fs::OpenOptions::new().write(true).open(&dich) {
                let _ = f.set_modified(SystemTime::now());
            }
            return Ok(dich);
        }
        if let Some(cha) = dich.parent() {
            fs::create_dir_all(cha)?;
        }
        let tam = dich.with_file_name(format!("{sha256}.{}.tam", std::process::id()));
        let kq = (|| {
            mc.tai_ve(&format!("/api/v1/tho/tep/{sha256}"), &tam)?;
            if py::bam(&tam)? != sha256 {
                return Err(Loi::may_chu("tệp tải về không khớp sha256"));
            }
            fs::rename(&tam, &dich)?;
            Ok(())
        })();
        let _ = fs::remove_file(&tam);
        kq.map(|()| dich)
    }
}

/// Thư mục tạm `<gốc>/banin_tho_<ngẫu nhiên>` (việc ảnh: `gtdd_anh_tho_<ngẫu nhiên>` — [`TamThoi::moi_tien_to`]), xóa khi drop (lỗi xóa thì
/// bỏ qua).
pub struct TamThoi(PathBuf);

impl TamThoi {
    pub fn moi(goc: Option<&Path>) -> Kq<TamThoi> {
        TamThoi::moi_tien_to(goc, "banin_tho_")
    }

    /// Như [`TamThoi::moi`] với tiền tố tên riêng.
    pub fn moi_tien_to(goc: Option<&Path>, tien_to: &str) -> Kq<TamThoi> {
        let goc = goc.map_or_else(std::env::temp_dir, Path::to_path_buf);
        for _ in 0..100 {
            let p = goc.join(format!("{tien_to}{}", py::ngau_nhien(4)?));
            match fs::create_dir(&p) {
                Ok(()) => return Ok(TamThoi(p)),
                Err(e) if e.kind() == std::io::ErrorKind::AlreadyExists => continue,
                Err(e) => return Err(e.into()),
            }
        }
        Err(Loi::Khac("FileExistsError (không tạo được thư mục tạm)".into()))
    }

    pub fn duong(&self) -> &Path {
        &self.0
    }
}

impl Drop for TamThoi {
    fn drop(&mut self) {
        let _ = fs::remove_dir_all(&self.0);
    }
}
