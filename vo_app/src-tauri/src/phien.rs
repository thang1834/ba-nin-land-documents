//! Phiên đăng nhập máy chủ trung tâm: lưu trong kho bí mật của hệ điều hành (Windows Credential Manager; macOS Keychain) — không ghi
//! file, không đưa sang phần giao diện. Mỗi địa chỉ máy chủ một mục (đổi máy chủ không dùng nhầm phiên của máy chủ khác).

const DICH_VU: &str = "BaNin";
const LOI: &str = "Không đọc / ghi được kho mật khẩu của Windows — thử đăng nhập lại.";

fn muc(may_chu: &str) -> Result<keyring::Entry, String> {
    keyring::Entry::new(DICH_VU, &format!("phien {may_chu}")).map_err(|e| {
        eprintln!("[vo] kho bí mật: {e}");
        LOI.to_string()
    })
}

pub fn luu(may_chu: &str, phien: &str) -> Result<(), String> {
    muc(may_chu)?.set_password(phien).map_err(|e| {
        eprintln!("[vo] không lưu được phiên: {e}");
        LOI.to_string()
    })
}

/// Phiên đã lưu cho máy chủ này; chưa có → None.
pub fn doc(may_chu: &str) -> Result<Option<String>, String> {
    match muc(may_chu)?.get_password() {
        Ok(p) => Ok(Some(p)),
        Err(keyring::Error::NoEntry) => Ok(None),
        Err(e) => {
            eprintln!("[vo] không đọc được phiên: {e}");
            Err(LOI.to_string())
        }
    }
}

pub fn xoa(may_chu: &str) {
    if let Ok(m) = muc(may_chu) {
        let _ = m.delete_credential();
    }
}
