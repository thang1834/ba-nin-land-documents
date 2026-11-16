//! Máy chủ giao diện trên máy (scripts/may_chu_giao_dien.py, chay_giao_dien.bat): kiểm còn sống, khởi động, mở cửa sổ (vao.rs gọi).
//! Lỗi trả về giao diện là MỘT câu tiếng Việt cho người dùng; chi tiết kỹ thuật chỉ in ra stderr.

use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};
use std::time::Duration;

use tauri::{AppHandle, Manager, Url, WebviewUrl, WebviewWindowBuilder};

/// Địa chỉ cố định của máy chủ giao diện (chay_giao_dien.bat chạy --cong 8501; ui/api/ranh_gioi.py chỉ nhận đúng Host này).
pub const DIA_CHI: &str = "http://127.0.0.1:8501";
/// /api/he-thong/suc-khoe của đúng máy chủ giao diện trả thân có chữ này (chay_giao_dien.bat cũng nhận diện bằng nó).
const DAU_HIEU: &str = "gtdd-giao-dien";
const TEN_BAT: &str = "chay_giao_dien.bat";
pub const NHAN_CUA_SO: &str = "giao-dien";

pub fn dang_chay() -> bool {
    suc_khoe().is_some()
}

/// Thân /api/he-thong/suc-khoe của đúng máy chủ giao diện; không chạy (hay cổng 8501 là chương trình khác) → None.
fn suc_khoe() -> Option<serde_json::Value> {
    let khach = ureq::AgentBuilder::new().timeout(Duration::from_secs(2)).build();
    let than = khach.get(&format!("{DIA_CHI}/api/he-thong/suc-khoe")).call().ok()?.into_string().ok()?;
    if !than.contains(DAU_HIEU) {
        return None;
    }
    Some(serde_json::from_str(&than).unwrap_or(serde_json::Value::Null))
}

/// Thư mục Bá Nin của giao diện đang chạy: None = không chạy; Some("") = đang chạy mà không biết thư mục (bản trước 16/11/2026).
pub fn thu_muc_dang_chay() -> Option<String> {
    suc_khoe().map(|v| v["thu_muc"].as_str().unwrap_or_default().to_string())
}

/// Thư mục Bá Nin hợp lệ (có chay_giao_dien.bat và scripts/may_chu_giao_dien.py) → đường dẫn file .bat.
pub fn tim_bat(thu_muc: &Path) -> Result<PathBuf, String> {
    let bat = thu_muc.join(TEN_BAT);
    if !thu_muc.is_dir() || !bat.is_file() || !thu_muc.join("scripts").join("may_chu_giao_dien.py").is_file() {
        return Err(format!("Thư mục đã chọn không phải thư mục Bá Nin (không có {TEN_BAT}) — chọn lại."));
    }
    Ok(bat)
}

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

#[tauri::command(async)]
pub fn trang_thai_may() -> bool {
    dang_chay()
}

#[tauri::command(async)]
pub fn kiem_dia_chi_may_chu(dia_chi: String) -> Result<String, String> {
    chuan_dia_chi(&dia_chi)
}

/// Chạy `chay_giao_dien.bat khay` (vào thẳng khay hệ thống, không cửa sổ, không tự mở trình duyệt) — đang chạy rồi thì thôi.
#[tauri::command(async)]
pub fn khoi_dong_giao_dien(thu_muc: String) -> Result<(), String> {
    let thu_muc = PathBuf::from(thu_muc);
    tim_bat(&thu_muc)?;
    if dang_chay() {
        return Ok(());
    }
    let mut lenh = Command::new("cmd.exe");
    // ".\" chứ không tên trần: máy đặt NoDefaultCurrentDirectoryInExePath thì cmd không tìm lệnh trong thư mục hiện tại
    lenh.args(["/c", &format!(".\\{TEN_BAT}"), "khay"]).current_dir(&thu_muc).stdin(Stdio::null()).stdout(Stdio::null()).stderr(Stdio::null());
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        lenh.creation_flags(0x0800_0000); // CREATE_NO_WINDOW
    }
    lenh.spawn().map(|_| ()).map_err(|e| {
        eprintln!("[vo] không chạy được {TEN_BAT}: {e}");
        "Không khởi động được giao diện — thử chạy chay_giao_dien.bat trong thư mục Bá Nin.".to_string()
    })
}

/// Mở (hoặc đưa lên trước) cửa sổ giao diện trỏ thẳng vào máy chủ trên máy.
pub fn mo(app: &AppHandle) -> Result<(), String> {
    if !dang_chay() {
        return Err("Giao diện trên máy chưa chạy — thử lại.".into());
    }
    if let Some(cua_so) = app.get_webview_window(NHAN_CUA_SO) {
        let _ = cua_so.unminimize();
        let _ = cua_so.set_focus();
        return Ok(());
    }
    let url = Url::parse(DIA_CHI).expect("DIA_CHI là URL hợp lệ");
    WebviewWindowBuilder::new(app, NHAN_CUA_SO, WebviewUrl::External(url))
        .title("Bá Nin Land Documents")
        .inner_size(1440.0, 900.0)
        .min_inner_size(1024.0, 640.0)
        .maximized(true)
        .build()
        .map(|_| ())
        .map_err(|e| {
            eprintln!("[vo] không mở được cửa sổ giao diện: {e}");
            "Không mở được cửa sổ giao diện — thử lại.".to_string()
        })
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
    fn thu_muc_phai_co_bat_va_may_chu_giao_dien() {
        let goc = std::env::temp_dir().join(format!("banin_vo_thu_{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&goc);
        std::fs::create_dir_all(goc.join("scripts")).unwrap();
        assert!(tim_bat(&goc).is_err());
        std::fs::write(goc.join(TEN_BAT), "rem").unwrap();
        assert!(tim_bat(&goc).is_err()); // có .bat nhưng không có scripts/may_chu_giao_dien.py
        std::fs::write(goc.join("scripts").join("may_chu_giao_dien.py"), "").unwrap();
        assert_eq!(tim_bat(&goc).unwrap(), goc.join(TEN_BAT));
        assert!(tim_bat(&goc.join("khong_co")).is_err());
        std::fs::remove_dir_all(&goc).unwrap();
    }
}
