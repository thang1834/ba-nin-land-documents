//! Địa chỉ máy chủ trung tâm và bản web của nó. Từ app 0.7.0 (16/11/2026, người dùng chọn "Chỉ mở bản web") app không còn máy chủ giao
//! diện trên máy (8501, Thư mục Bá Nin, gói BaNin): cửa sổ mở thẳng bản web `<máy chủ>/lam-viec/` (docs/ban-web.md) — vao.rs.
//! Lỗi trả về giao diện là MỘT câu tiếng Việt cho người dùng; chi tiết kỹ thuật chỉ in ra stderr.

use tauri::Url;

/// Đường dẫn của bản web trên máy chủ trung tâm (trung_tam/routers/web.py). Mở ở tên của app (app.banin.id.vn) thì máy chủ chuyển 307
/// sang tên của bản web (banin.id.vn — biến TRUNG_TAM_WEB_GOC).
pub const DUONG_WEB: &str = "/lam-viec/";

/// Địa chỉ máy chủ trung tâm → phần gốc đã chuẩn hóa (`https://ten.mien[:cổng]`), rỗng thì rỗng. Chỉ nhận https; http chỉ cho
/// 127.0.0.1 / localhost (thử trên máy) — phiên đăng nhập không bao giờ đi qua đường không mã hóa ra ngoài máy.
pub fn chuan_dia_chi(dia_chi: &str) -> Result<String, String> {
    let s = dia_chi.trim();
    if s.is_empty() {
        return Ok(String::new());
    }
    let sai = || "Địa chỉ máy chủ phải có dạng https://tên-miền (ví dụ https://banin.example.vn).".to_string();
    let url = Url::parse(s).map_err(|_| sai())?;
    let ten = url.host_str().ok_or_else(sai)?;
    let tren_may = ten == "127.0.0.1" || ten == "localhost";
    match url.scheme() {
        "https" => {}
        "http" if tren_may => {}
        "http" => return Err("Địa chỉ máy chủ phải bắt đầu bằng https:// (http chỉ dùng được với 127.0.0.1 khi thử trên máy).".into()),
        _ => return Err(sai()),
    }
    if !url.username().is_empty() || url.password().is_some() {
        return Err(sai());
    }
    Ok(match url.port() {
        Some(cong) => format!("{}://{}:{}", url.scheme(), ten, cong),
        None => format!("{}://{}", url.scheme(), ten),
    })
}

/// Địa chỉ bản web của máy chủ trung tâm `may_chu` (đã kiểm như chuan_dia_chi; rỗng → lỗi).
pub fn dia_chi_web(may_chu: &str) -> Result<Url, String> {
    let goc = chuan_dia_chi(may_chu)?;
    if goc.is_empty() {
        return Err("Chưa đặt địa chỉ máy chủ trung tâm.".into());
    }
    Url::parse(&format!("{goc}{DUONG_WEB}")).map_err(|_| "Địa chỉ máy chủ không dùng được — kiểm lại ở trang Quản trị.".to_string())
}

#[tauri::command(async)]
pub fn kiem_dia_chi_may_chu(dia_chi: String) -> Result<String, String> {
    chuan_dia_chi(&dia_chi)
}

#[cfg(test)]
mod kiem {
    use super::*;

    #[test]
    fn dia_chi_https_chuan_hoa_ve_goc() {
        assert_eq!(chuan_dia_chi("  https://BaNin.Example.vn/abc?x=1 ").unwrap(), "https://banin.example.vn");
        assert_eq!(chuan_dia_chi("https://banin.example.vn:8443/").unwrap(), "https://banin.example.vn:8443");
        assert_eq!(chuan_dia_chi("").unwrap(), "");
    }

    #[test]
    fn http_chi_cho_may_nay() {
        assert_eq!(chuan_dia_chi("http://127.0.0.1:8600").unwrap(), "http://127.0.0.1:8600");
        assert_eq!(chuan_dia_chi("http://localhost:8600/").unwrap(), "http://localhost:8600");
        assert!(chuan_dia_chi("http://banin.example.vn").unwrap_err().contains("https://"));
        assert!(chuan_dia_chi("http://127.0.0.1.evil.example").is_err());
    }

    #[test]
    fn dia_chi_la_bi_tu_choi() {
        for sai in ["banin.example.vn", "ftp://banin.example.vn", "https://", "file:///C:/x", "https://a:b@banin.example.vn", "javascript:alert(1)"] {
            assert!(chuan_dia_chi(sai).is_err(), "{sai}");
        }
    }

    #[test]
    fn dia_chi_web_la_lam_viec_cua_may_chu() {
        assert_eq!(dia_chi_web("https://app.banin.id.vn").unwrap().as_str(), "https://app.banin.id.vn/lam-viec/");
        assert_eq!(dia_chi_web("https://banin.example.vn:8443/abc").unwrap().as_str(), "https://banin.example.vn:8443/lam-viec/");
        assert_eq!(dia_chi_web("http://127.0.0.1:8600").unwrap().as_str(), "http://127.0.0.1:8600/lam-viec/");
        assert!(dia_chi_web("").is_err());
        assert!(dia_chi_web("http://banin.example.vn").is_err());
    }
}
