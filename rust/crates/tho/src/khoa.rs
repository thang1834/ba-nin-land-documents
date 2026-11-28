//! Khóa thợ ở Windows Credential Manager (mục Generic, thân UTF-16LE như `day_len.doc_cred` / `ghi_cred` và keyring của app Bá Nin —
//! hai bản đọc được khóa của nhau) và khóa file "một máy một bản máy thợ cho một máy chủ".

use std::fs;
use std::path::PathBuf;

use sha2::{Digest, Sha256};

use crate::py;

/// biến đặt khóa thợ thay Credential Manager
pub const BIEN_KHOA: &str = "TRUNG_TAM_KHOA_THO";
/// biến đặt phiên app (quản trị) cho `dang-ky` thay Credential Manager (day_len.BIEN_PHIEN)
pub const BIEN_PHIEN: &str = "TRUNG_TAM_PHIEN";

/// Mục Credential Manager giữ khóa thợ của máy chủ này.
pub fn dich_khoa(may_chu: &str) -> String {
    format!("khoa tho {may_chu}.BaNin")
}

/// Mục phiên app Bá Nin đã lưu cho máy chủ này (vo_app: keyring, đích "phien <máy chủ>.BaNin").
pub fn dich_phien(may_chu: &str) -> String {
    format!("phien {may_chu}.BaNin")
}

/// Chuỗi bí mật mục `dich` → None khi không có / không phải Windows.
#[cfg(windows)]
pub fn doc_cred(dich: &str) -> Option<String> {
    keyring::Entry::new_with_target(dich, "BaNin", "").ok()?.get_password().ok()
}

#[cfg(not(windows))]
pub fn doc_cred(_: &str) -> Option<String> {
    None
}

/// Lưu chuỗi bí mật vào Credential Manager (mục Generic `dich`, người `nguoi`) → true khi được.
#[cfg(windows)]
pub fn ghi_cred(dich: &str, gia_tri: &str, nguoi: &str) -> bool {
    keyring::Entry::new_with_target(dich, "BaNin", nguoi)
        .and_then(|e| e.set_password(gia_tri))
        .is_ok()
}

#[cfg(not(windows))]
pub fn ghi_cred(_: &str, _: &str, _: &str) -> bool {
    false
}

/// `tho.thu_ghi_cred`: Credential Manager của tài khoản này ghi được không — ghi rồi xóa một mục thử (không đụng mục khóa thợ đang có).
pub fn thu_ghi_cred(may_chu: &str) -> bool {
    let dich = format!("thu ghi {may_chu}.BaNin");
    if !ghi_cred(&dich, "thu", "tho") {
        return false;
    }
    #[cfg(windows)]
    let _ = keyring::Entry::new_with_target(&dich, "BaNin", "tho").and_then(|e| e.delete_credential());
    true
}

/// Xóa mục Credential Manager `dich` (gỡ máy thợ — `banin-cai go`) → true khi đã có và xóa được.
#[cfg(windows)]
pub fn xoa_cred(dich: &str) -> bool {
    keyring::Entry::new_with_target(dich, "BaNin", "")
        .and_then(|e| e.delete_credential())
        .is_ok()
}

#[cfg(not(windows))]
pub fn xoa_cred(_: &str) -> bool {
    false
}

/// %LOCALAPPDATA%\BaNin\tho (nhật ký, bộ đệm tệp, khóa một bản) — chung với bản Python.
pub fn thu_muc_may() -> PathBuf {
    let goc = std::env::var_os("LOCALAPPDATA")
        .filter(|x| !x.is_empty())
        .map(PathBuf::from)
        .or_else(std::env::home_dir)
        .unwrap_or_else(|| PathBuf::from("."));
    goc.join("BaNin").join("tho")
}

/// Khóa file để một máy chỉ chạy một bản máy thợ cho một máy chủ (cùng file với bản Python: hai bản loại trừ nhau) → file (giữ tới hết
/// tiến trình) hoặc None khi đã có bản khác.
pub fn giu_mot_ban(may_chu: &str) -> Option<fs::File> {
    let ten = py::hex(&Sha256::digest(may_chu.as_bytes()));
    let p = thu_muc_may().join(format!("{}.khoa", py::dau(&ten, 12)));
    fs::create_dir_all(p.parent()?).ok()?;
    let f = fs::OpenOptions::new().create(true).append(true).read(true).open(&p).ok()?;
    f.try_lock().ok()?;
    Some(f)
}
