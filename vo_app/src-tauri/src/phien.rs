//! Phiên đăng nhập máy chủ trung tâm: lưu trong kho bí mật của hệ điều hành (Windows Credential Manager; macOS Keychain) — không ghi
//! file, không đưa sang phần giao diện. Mỗi địa chỉ máy chủ một mục (đổi máy chủ không dùng nhầm phiên của máy chủ khác).
//!
//! Tên miền mới của CÙNG máy chủ (16/11/2026: app.banin.id.vn thay 129-221-140-229.sslip.io — cùng máy, cùng CSDL nên phiên vẫn hợp lệ):
//! đọc phiên của địa chỉ mới mà chưa có thì lấy phiên đã lưu dưới địa chỉ cũ (BI_DANH) và chép sang — máy tự chuyển tên miền không phải
//! đăng nhập lại. Xóa phiên (đăng xuất, phiên hết) thì xóa cả mục của địa chỉ cũ.

const DICH_VU: &str = "BaNin";
const LOI: &str = "Không đọc / ghi được kho mật khẩu của Windows — thử đăng nhập lại.";
/// (địa chỉ mới, địa chỉ cũ) của cùng một máy chủ trung tâm.
const BI_DANH: [(&str, &str); 1] = [("https://app.banin.id.vn", "https://129-221-140-229.sslip.io")];

/// Địa chỉ cũ của cùng máy chủ với `may_chu` (nếu có).
pub fn dia_chi_cu(may_chu: &str) -> Option<&'static str> {
    BI_DANH.iter().find(|(moi, _)| *moi == may_chu).map(|(_, cu)| *cu)
}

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

fn doc_mot(may_chu: &str) -> Result<Option<String>, String> {
    match muc(may_chu)?.get_password() {
        Ok(p) => Ok(Some(p)),
        Err(keyring::Error::NoEntry) => Ok(None),
        Err(e) => {
            eprintln!("[vo] không đọc được phiên: {e}");
            Err(LOI.to_string())
        }
    }
}

/// Phiên đã lưu cho máy chủ này; chưa có → phiên của địa chỉ cũ cùng máy chủ (chép sang địa chỉ mới); không có → None.
pub fn doc(may_chu: &str) -> Result<Option<String>, String> {
    if let Some(p) = doc_mot(may_chu)? {
        return Ok(Some(p));
    }
    let Some(cu) = dia_chi_cu(may_chu) else { return Ok(None) };
    let p = doc_mot(cu)?;
    if let Some(p) = &p {
        let _ = luu(may_chu, p);
    }
    Ok(p)
}

pub fn xoa(may_chu: &str) {
    for dia_chi in std::iter::once(may_chu).chain(dia_chi_cu(may_chu)) {
        if let Ok(m) = muc(dia_chi) {
            let _ = m.delete_credential();
        }
    }
}

#[cfg(test)]
mod kiem {
    use super::*;

    #[test]
    fn dia_chi_cu_cua_ten_mien_moi() {
        assert_eq!(dia_chi_cu("https://app.banin.id.vn"), Some("https://129-221-140-229.sslip.io"));
        assert_eq!(dia_chi_cu("https://129-221-140-229.sslip.io"), None);
        assert_eq!(dia_chi_cu("https://khac.example.vn"), None);
    }
}
