//! Địa chỉ máy chủ trung tâm và bản web của nó. Từ app 0.7.0 (16/11/2026, người dùng chọn "Chỉ mở bản web") app không còn máy chủ giao
//! diện trên máy (8501, Thư mục Bá Nin, gói BaNin): cửa sổ mở thẳng bản web `<máy chủ>/lam-viec/` (docs/ban-web.md) — vao.rs.
//! Lỗi trả về giao diện là MỘT câu tiếng Việt cho người dùng; chi tiết kỹ thuật chỉ in ra stderr.

use tauri::Url;

/// Đường dẫn của bản web trên máy chủ trung tâm (trung_tam/routers/web.py). Mở ở tên của app (app.banin.id.vn) thì máy chủ chuyển 307
/// sang tên của bản web (banin.id.vn — biến TRUNG_TAM_WEB_GOC).
pub const WEB_PATH: &str = "/lam-viec/";

/// Địa chỉ máy chủ trung tâm → phần gốc đã chuẩn hóa (`https://ten.mien[:cổng]`), rỗng thì rỗng. Chỉ nhận https; http chỉ cho
/// 127.0.0.1 / localhost (thử trên máy) — phiên đăng nhập không bao giờ đi qua đường không mã hóa ra ngoài máy.
pub fn normalize_server_address(address: &str) -> Result<String, String> {
    let s = address.trim();
    if s.is_empty() {
        return Ok(String::new());
    }
    let invalid = || "Địa chỉ máy chủ phải có dạng https://tên-miền (ví dụ https://banin.example.vn).".to_string();
    let url = Url::parse(s).map_err(|_| invalid())?;
    let host = url.host_str().ok_or_else(invalid)?;
    let is_local = host == "127.0.0.1" || host == "localhost";
    match url.scheme() {
        "https" => {}
        "http" if is_local => {}
        "http" => return Err("Địa chỉ máy chủ phải bắt đầu bằng https:// (http chỉ dùng được với 127.0.0.1 khi thử trên máy).".into()),
        _ => return Err(invalid()),
    }
    if !url.username().is_empty() || url.password().is_some() {
        return Err(invalid());
    }
    Ok(match url.port() {
        Some(port) => format!("{}://{}:{}", url.scheme(), host, port),
        None => format!("{}://{}", url.scheme(), host),
    })
}

/// Địa chỉ bản web của máy chủ trung tâm `may_chu` (đã kiểm như normalize_server_address; rỗng → lỗi).
pub fn web_address(server: &str) -> Result<Url, String> {
    let origin = normalize_server_address(server)?;
    if origin.is_empty() {
        return Err("Chưa đặt địa chỉ máy chủ trung tâm.".into());
    }
    Url::parse(&format!("{origin}{WEB_PATH}")).map_err(|_| "Địa chỉ máy chủ không dùng được — kiểm lại ở trang Quản trị.".to_string())
}

#[tauri::command(async)]
pub fn kiem_dia_chi_may_chu(dia_chi: String) -> Result<String, String> {
    normalize_server_address(&dia_chi)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn https_address_normalizes_to_origin() {
        assert_eq!(normalize_server_address("  https://BaNin.Example.vn/abc?x=1 ").unwrap(), "https://banin.example.vn");
        assert_eq!(normalize_server_address("https://banin.example.vn:8443/").unwrap(), "https://banin.example.vn:8443");
        assert_eq!(normalize_server_address("").unwrap(), "");
    }

    #[test]
    fn http_only_for_this_machine() {
        assert_eq!(normalize_server_address("http://127.0.0.1:8600").unwrap(), "http://127.0.0.1:8600");
        assert_eq!(normalize_server_address("http://localhost:8600/").unwrap(), "http://localhost:8600");
        assert!(normalize_server_address("http://banin.example.vn").unwrap_err().contains("https://"));
        assert!(normalize_server_address("http://127.0.0.1.evil.example").is_err());
    }

    #[test]
    fn invalid_addresses_are_rejected() {
        for invalid in ["banin.example.vn", "ftp://banin.example.vn", "https://", "file:///C:/x", "https://a:b@banin.example.vn", "javascript:alert(1)"] {
            assert!(normalize_server_address(invalid).is_err(), "{sai}");
        }
    }

    #[test]
    fn web_address_is_server_work_page() {
        assert_eq!(web_address("https://app.banin.id.vn").unwrap().as_str(), "https://app.banin.id.vn/lam-viec/");
        assert_eq!(web_address("https://banin.example.vn:8443/abc").unwrap().as_str(), "https://banin.example.vn:8443/lam-viec/");
        assert_eq!(web_address("http://127.0.0.1:8600").unwrap().as_str(), "http://127.0.0.1:8600/lam-viec/");
        assert!(web_address("").is_err());
        assert!(web_address("http://banin.example.vn").is_err());
    }
}
