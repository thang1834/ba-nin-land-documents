//! Hai lệnh cho BẢN WEB trong cửa sổ app (18/11/2026 — OCR qua 9router chỉ quản trị viên, chạy trên máy thợ của chính họ):
//! - `ten_may`: tên máy này (COMPUTERNAME trên Windows) — trang gửi kèm khi xếp OCR / đổi tên để máy chủ nhắm việc vào máy thợ cùng tên
//!   máy (máy thợ báo cả tên DNS lẫn COMPUTERNAME — trung_tam/tho.py `ten_may`).
//! - `chon_thu_muc`: hộp chọn thư mục của Windows → đường dẫn đầy đủ (Đổi tên theo mã GCN trên thư mục bất kỳ của máy này). Lệnh của app
//!   gọi API Rust của plugin dialog; trang KHÔNG được cấp lệnh JS nào của plugin (capabilities/giao-dien.json chỉ có allow-chon-thu-muc).
//! App 0.7.0 chưa có hai lệnh này: trang web phải chạy được khi gọi bị từ chối (ui/web/src/api/app-ba-nin.ts tenMay / chonThuMuc → '').
use tauri::{AppHandle, Manager};
use tauri_plugin_dialog::DialogExt;

use crate::vao::NHAN_VO;

/// Tên máy: COMPUTERNAME (Windows), không có thì HOSTNAME; '' khi không đọc được.
#[tauri::command]
pub fn ten_may() -> String {
    ten_tu(std::env::var("COMPUTERNAME").ok(), std::env::var("HOSTNAME").ok())
}

fn ten_tu(computername: Option<String>, hostname: Option<String>) -> String {
    [computername, hostname].into_iter().flatten().map(|x| x.trim().to_string()).find(|x| !x.is_empty()).unwrap_or_default()
}

/// Hộp chọn thư mục (gắn vào cửa sổ app) → đường dẫn đầy đủ, hoặc None khi bấm Hủy.
#[tauri::command(async)]
pub fn chon_thu_muc(app: AppHandle) -> Option<String> {
    let mut hop = app.dialog().file().set_title("Chọn thư mục PDF cần đổi tên");
    if let Some(cua_so) = app.get_webview_window(NHAN_VO) {
        hop = hop.set_parent(&cua_so);
    }
    hop.blocking_pick_folder().and_then(|p| p.into_path().ok()).map(|p| p.to_string_lossy().into_owned())
}

#[cfg(test)]
mod kiem {
    use super::*;

    #[test]
    fn ten_may_lay_computername_truoc_bo_trong() {
        assert_eq!(ten_tu(Some(" MAY-A ".into()), Some("may-a.lan".into())), "MAY-A");
        assert_eq!(ten_tu(Some("".into()), Some("may-a.lan".into())), "may-a.lan");
        assert_eq!(ten_tu(None, None), "");
    }
}
