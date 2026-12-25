//! Mã bản dựng của bản web (`trung_tam/routers/web.py` ma_ban_web): header X-BaNin-Ban-Web và GET /api/v1/web/ban.

use std::path::{Path, PathBuf};
use std::sync::{Mutex, PoisonError};
use std::time::SystemTime;

use sha2::{Digest, Sha256};

pub struct BanWeb {
    goc: PathBuf,
    nho: Mutex<Option<(Moc, String)>>,
}

/// Thời điểm sửa của index.html và của dau_nguon.txt (None = không có).
type Moc = (SystemTime, Option<SystemTime>);

impl BanWeb {
    pub fn moi(goc: PathBuf) -> Self {
        Self {
            goc,
            nho: Mutex::new(None),
        }
    }

    /// 12 ký tự đầu dau_nguon.txt, không có thì 12 ký tự đầu SHA-256 của index.html; chưa có bản dựng → "".
    pub fn ma(&self) -> String {
        let sua = |f: &Path| std::fs::metadata(f).and_then(|m| m.modified()).ok();
        let (index, dau) = (self.goc.join("index.html"), self.goc.join("dau_nguon.txt"));
        let Some(moc_index) = sua(&index) else { return String::new() };
        let moc = (moc_index, sua(&dau));
        let mut nho = self.nho.lock().unwrap_or_else(PoisonError::into_inner);
        if let Some((m, ma)) = nho.as_ref()
            && *m == moc
        {
            return ma.clone();
        }
        let tu_dau = moc.1.and_then(|_| std::fs::read_to_string(&dau).ok()).unwrap_or_default();
        let tu_dau: String = loi::py::cat(&tu_dau).chars().take(12).collect();
        let ma = if !tu_dau.is_empty() && tu_dau.bytes().all(|b| b.is_ascii_alphanumeric()) {
            tu_dau
        } else {
            let Ok(noi_dung) = std::fs::read(&index) else {
                return String::new();
            };
            bam_hex(&noi_dung).chars().take(12).collect()
        };
        *nho = Some((moc, ma.clone()));
        ma
    }
}

/// SHA-256 dạng hex chữ thường.
pub fn bam_hex(b: &[u8]) -> String {
    Sha256::digest(b).iter().map(|x| format!("{x:02x}")).collect()
}

/// SHA-256 của các phần nối nhau, cập nhật từng phần — không dựng bản nối (băm thân lớn #1029: đầu băm + thân tới 64 MB).
pub fn bam_hex_phan(cac_phan: &[&[u8]]) -> String {
    let mut bam = Sha256::new();
    for phan in cac_phan {
        bam.update(phan);
    }
    bam.finalize().iter().map(|x| format!("{x:02x}")).collect()
}

#[cfg(test)]
mod test {
    use super::*;

    #[test]
    fn bam_hex_phan_bang_ban_noi() {
        // #1029: băm từng phần cho cùng giá trị như băm bản nối, kể cả phần rỗng / không phần nào.
        assert_eq!(bam_hex_phan(&[b"POST /x\n", b"abc"]), bam_hex(b"POST /x\nabc"));
        assert_eq!(bam_hex_phan(&[b"", b"abc", b""]), bam_hex(b"abc"));
        assert_eq!(bam_hex_phan(&[]), bam_hex(b""));
    }

    #[test]
    fn ma_theo_dau_nguon_roi_theo_index() {
        let goc = std::env::temp_dir().join(format!("banin_ban_web_{}", std::process::id()));
        std::fs::create_dir_all(&goc).unwrap();
        let b = BanWeb::moi(goc.clone());
        assert_eq!(b.ma(), "");
        std::fs::write(goc.join("index.html"), "abc").unwrap();
        assert_eq!(b.ma(), "ba7816bf8f01");
        std::fs::write(goc.join("dau_nguon.txt"), " 0123456789abcdef\r\n").unwrap();
        assert_eq!(b.ma(), "0123456789ab");
        std::fs::remove_file(goc.join("dau_nguon.txt")).unwrap();
        assert_eq!(b.ma(), "ba7816bf8f01");
        std::fs::remove_dir_all(goc).unwrap();
    }
}
