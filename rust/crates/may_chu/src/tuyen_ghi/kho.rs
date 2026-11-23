//! Kho tệp của máy chủ (trung_tam/kho_tep.py KhoTep.nhan) cho tuyến nhận ảnh: `<gốc>/<2 ký tự>/<2 ký tự>/<sha256>`, thư mục tạo như
//! `mkdir(parents=True)`, ghi vào tên tạm `tmp….tam` cùng thư mục (quyền 0600 như tempfile.mkstemp) rồi đổi tên — không bao giờ để tệp ghi
//! dở dưới tên sha256. Đã có thì thôi.

use std::fs::{self, OpenOptions};
use std::io::Write;
use std::path::{Path, PathBuf};

use axum::body::Bytes;

use super::ngau_nhien;
use crate::loi_api::{Kq, Loi};

const LOI_GHI: Loi = Loi::Nhuong("không ghi được vào kho tệp");

pub fn duong(goc: &Path, sha: &str) -> Kq<PathBuf> {
    if sha.len() != 64 || !sha.bytes().all(|b| b.is_ascii_digit() || (b'a'..=b'f').contains(&b)) {
        return Err(Loi::Nhuong("sha256 không hợp lệ"));
    }
    Ok(goc.join(&sha[..2]).join(&sha[2..4]).join(sha))
}

/// Nhận nội dung (đã băm đúng `sha`) vào kho — chạy ở luồng chặn của tokio.
pub async fn nhan(goc: &Path, sha: &str, du_lieu: Bytes) -> Kq<()> {
    let dich = duong(goc, sha)?;
    let ten_tam = format!(
        "tmp{}.tam",
        ngau_nhien::<6>()?.iter().map(|b| format!("{b:02x}")).collect::<String>()
    );
    tokio::task::spawn_blocking(move || ghi(&dich, &ten_tam, &du_lieu))
        .await
        .map_err(|_| LOI_GHI)?
}

fn ghi(dich: &Path, ten_tam: &str, du_lieu: &[u8]) -> Kq<()> {
    if dich.is_file() {
        return Ok(());
    }
    let thu_muc = dich.parent().ok_or(LOI_GHI)?;
    fs::create_dir_all(thu_muc).map_err(|_| LOI_GHI)?;
    let tam = thu_muc.join(ten_tam);
    let mut mo = OpenOptions::new();
    mo.write(true).create_new(true);
    #[cfg(unix)]
    {
        use std::os::unix::fs::OpenOptionsExt;
        mo.mode(0o600);
    }
    let kq = mo
        .open(&tam)
        .and_then(|mut f| f.write_all(du_lieu))
        .and_then(|()| fs::rename(&tam, dich));
    if kq.is_err() {
        let _ = fs::remove_file(&tam);
        return Err(LOI_GHI);
    }
    Ok(())
}

#[cfg(test)]
mod test {
    use super::*;

    #[tokio::test]
    async fn nhan_vao_dung_cho() {
        let goc = std::env::temp_dir().join(format!("banin_kho_{}", std::process::id()));
        let sha = "ab".repeat(32);
        nhan(&goc, &sha, Bytes::from_static(b"x")).await.unwrap();
        let p = goc.join("ab").join("ab").join(&sha);
        assert_eq!(fs::read(&p).unwrap(), b"x");
        nhan(&goc, &sha, Bytes::from_static(b"khac")).await.unwrap(); // đã có: giữ nguyên
        assert_eq!(fs::read(&p).unwrap(), b"x");
        assert_eq!(fs::read_dir(p.parent().unwrap()).unwrap().count(), 1);
        assert!(duong(&goc, "AB").is_err() && duong(&goc, &"g".repeat(64)).is_err());
        let _ = fs::remove_dir_all(&goc);
    }
}
