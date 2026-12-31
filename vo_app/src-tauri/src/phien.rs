//! Phiên đăng nhập máy chủ trung tâm: lưu trong kho bí mật của hệ điều hành (Windows Credential Manager; macOS Keychain) — không ghi
//! file, không đưa sang phần giao diện. Mỗi địa chỉ máy chủ một mục (đổi máy chủ không dùng nhầm phiên của máy chủ khác).
//!
//! Tên miền mới của CÙNG máy chủ (16/11/2026: app.banin.id.vn thay 129-221-140-229.sslip.io — cùng máy, cùng CSDL nên phiên vẫn hợp lệ):
//! đọc phiên của địa chỉ mới mà chưa có thì lấy phiên đã lưu dưới địa chỉ cũ (ALIASES) và chép sang — máy tự chuyển tên miền không phải
//! đăng nhập lại. Xóa phiên (đăng xuất, phiên hết) thì xóa cả mục của địa chỉ cũ.

const SERVICE: &str = "BaNin";
const ERROR_MESSAGE: &str = "Không đọc / ghi được kho mật khẩu của Windows — thử đăng nhập lại.";
/// (địa chỉ mới, địa chỉ cũ) của cùng một máy chủ trung tâm.
const ALIASES: [(&str, &str); 1] = [("https://app.banin.id.vn", "https://129-221-140-229.sslip.io")];

/// Địa chỉ cũ của cùng máy chủ với `may_chu` (nếu có).
pub fn old_address(server: &str) -> Option<&'static str> {
    ALIASES.iter().find(|(new_value, _)| *new_value == server).map(|(_, old)| *old)
}

fn entry(server: &str) -> Result<keyring::Entry, String> {
    keyring::Entry::new(SERVICE, &format!("phien {server}")).map_err(|e| {
        eprintln!("[vo] kho bí mật: {e}");
        ERROR_MESSAGE.to_string()
    })
}

pub fn save(server: &str, session: &str) -> Result<(), String> {
    entry(server)?.set_password(session).map_err(|e| {
        eprintln!("[vo] không lưu được phiên: {e}");
        ERROR_MESSAGE.to_string()
    })
}

fn read_one(server: &str) -> Result<Option<String>, String> {
    match entry(server)?.get_password() {
        Ok(p) => Ok(Some(p)),
        Err(keyring::Error::NoEntry) => Ok(None),
        Err(e) => {
            eprintln!("[vo] không đọc được phiên: {e}");
            Err(ERROR_MESSAGE.to_string())
        }
    }
}

/// Phiên đã lưu cho máy chủ này; chưa có → phiên của địa chỉ cũ cùng máy chủ (chép sang địa chỉ mới); không có → None.
pub fn read(server: &str) -> Result<Option<String>, String> {
    if let Some(p) = read_one(server)? {
        return Ok(Some(p));
    }
    let Some(old) = old_address(server) else { return Ok(None) };
    let p = read_one(old)?;
    if let Some(p) = &p {
        let _ = save(server, p);
    }
    Ok(p)
}

pub fn delete(server: &str) {
    for address in std::iter::once(server).chain(old_address(server)) {
        if let Ok(m) = entry(address) {
            let _ = m.delete_credential();
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn old_address_for_new_domain() {
        assert_eq!(old_address("https://app.banin.id.vn"), Some("https://129-221-140-229.sslip.io"));
        assert_eq!(old_address("https://129-221-140-229.sslip.io"), None);
        assert_eq!(old_address("https://khac.example.vn"), None);
    }
}
