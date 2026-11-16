//! Vào thẳng giao diện (docs/app-windows.md mục 1; 16/11/2026, người dùng: "mở giao diện là sao, sau này đăng nhập vào thẳng giao diện
//! luôn, ở ngoài chỉ đăng nhập thôi vào giao diện chính có page của quản trị chứ không để ở màn chờ này nha").
//!
//! Cửa sổ vỏ chỉ còn màn đăng nhập (và màn chọn thư mục / báo lỗi khi không vào được). Đăng nhập xong vỏ bật giao diện trên máy, mở cửa
//! sổ `giao-dien` rồi ẩn mình (`vao_giao_dien`); đóng cửa sổ giao diện là thoát app. Việc phải làm ở vỏ (đăng nhập lại, đăng xuất, cập
//! nhật, đổi thư mục / máy chủ) trang giao diện xin bằng `ve_vo`: vỏ hiện lại, nhận sự kiện `yeu_cau_vo`, cửa sổ giao diện đóng.
//! Trang giao diện đọc thông tin app bằng `thong_tin_app`, hỏi bản mới bằng `kiem_ban_moi` — địa chỉ máy chủ và thư mục đọc từ cài đặt
//! của app, trang không truyền vào (capabilities/giao-dien.json).

use std::path::Path;

use serde_json::{json, Value};
use tauri::{AppHandle, Emitter, Manager};
use tauri_plugin_store::StoreExt;

use crate::{cap_nhat, giao_dien, goi_ma};

pub const NHAN_VO: &str = "vo";
const TEP_CAI_DAT: &str = "cai_dat.json";
/// Việc trang giao diện được xin vỏ làm (dung-vo.ts `lamYeuCau`).
pub const VIEC_VO: [&str; 5] = ["dang_nhap", "dang_xuat", "cap_nhat", "chon_thu_muc", "doi_may_chu"];

fn doc_cai_dat(app: &AppHandle, khoa: &str) -> String {
    app.store(TEP_CAI_DAT).ok().and_then(|kho| kho.get(khoa)).and_then(|v| v.as_str().map(str::to_string)).unwrap_or_default()
}

/// Thư mục Bá Nin đã chọn có dùng được không (có chay_giao_dien.bat, scripts/may_chu_giao_dien.py).
#[tauri::command(async)]
pub fn kiem_thu_muc(thu_muc: String) -> Result<(), String> {
    if thu_muc.trim().is_empty() {
        return Err("Chưa chọn thư mục Bá Nin.".into());
    }
    giao_dien::tim_bat(Path::new(&thu_muc)).map(|_| ())
}

/// Giao diện đang chạy từ thư mục nào: null = không chạy; "" = đang chạy mà không biết thư mục (máy chủ giao diện bản cũ).
#[tauri::command(async)]
pub fn thu_muc_dang_chay() -> Option<String> {
    giao_dien::thu_muc_dang_chay()
}

/// Mở cửa sổ giao diện (đã chạy) rồi ẩn cửa sổ vỏ.
#[tauri::command(async)]
pub fn vao_giao_dien(app: AppHandle) -> Result<(), String> {
    giao_dien::mo(&app)?;
    if let Some(vo) = app.get_webview_window(NHAN_VO) {
        let _ = vo.hide();
    }
    Ok(())
}

/// Tắt giao diện đang chạy từ thư mục cũ (đổi thư mục Bá Nin). Giao diện chạy bằng Python của máy (thư mục mã nguồn) thì không tắt được
/// — vỏ báo người dùng Thoát ở khay.
#[tauri::command(async)]
pub fn tat_giao_dien(thu_muc: String) -> Result<(), String> {
    goi_ma::tat_giao_dien(Path::new(&thu_muc)).map_err(|_| {
        "Không tắt được giao diện của thư mục cũ — bấm Thoát ở biểu tượng Bá Nin trong khay hệ thống rồi bấm Thử lại.".to_string()
    })
}

/// Mở app lần nữa khi đang chạy (lib.rs, plugin single-instance): đưa cửa sổ giao diện lên trước; chưa vào giao diện thì cửa sổ vỏ.
pub fn dua_len(app: &AppHandle) {
    let cua_so = app.get_webview_window(giao_dien::NHAN_CUA_SO).or_else(|| app.get_webview_window(NHAN_VO));
    if let Some(c) = cua_so {
        let _ = c.show();
        let _ = c.unminimize();
        let _ = c.set_focus();
    }
}

/// Cho cửa sổ giao diện: hiện lại vỏ để làm `viec` (VIEC_VO), đóng cửa sổ giao diện. `du_lieu`: địa chỉ máy chủ mới (doi_may_chu).
#[tauri::command(async)]
pub fn ve_vo(app: AppHandle, viec: String, du_lieu: Option<String>) -> Result<(), String> {
    if !VIEC_VO.contains(&viec.as_str()) {
        return Err("Việc này không làm ở cửa sổ Bá Nin được.".into());
    }
    let vo = app.get_webview_window(NHAN_VO).ok_or("Không thấy cửa sổ Bá Nin — mở lại app.")?;
    let _ = vo.show();
    let _ = vo.unminimize();
    let _ = vo.set_focus();
    app.emit_to(NHAN_VO, "yeu_cau_vo", json!({ "viec": viec, "du_lieu": du_lieu.unwrap_or_default() })).map_err(|e| {
        eprintln!("[vo] không gửi được yêu cầu sang cửa sổ vỏ: {e}");
        "Không chuyển được sang cửa sổ Bá Nin — thử lại.".to_string()
    })?;
    // vỏ đã hiện nên đóng cửa sổ giao diện không làm app thoát (lib.rs)
    if let Some(gd) = app.get_webview_window(giao_dien::NHAN_CUA_SO) {
        let _ = gd.close();
    }
    Ok(())
}

/// Cho cửa sổ giao diện: {ban, thu_muc, may_chu} — trang Cài đặt / Quản trị hiện.
#[tauri::command(async)]
pub fn thong_tin_app(app: AppHandle) -> Value {
    json!({
        "ban": app.package_info().version.to_string(),
        "thu_muc": doc_cai_dat(&app, "thuMuc"),
        "may_chu": doc_cai_dat(&app, "mayChu"),
    })
}

/// Cho cửa sổ giao diện: {app: {ban_moi, ghi_chu}, goi_ma: {trang_thai, …}} — bản app và gói mã của thư mục Bá Nin trên máy chủ trung
/// tâm đang cài đặt (cap_nhat.rs, goi_ma.rs).
#[tauri::command]
pub async fn kiem_ban_moi(app: AppHandle) -> Result<Value, String> {
    let (may_chu, thu_muc) = (doc_cai_dat(&app, "mayChu"), doc_cai_dat(&app, "thuMuc"));
    let ban = cap_nhat::kiem_cap_nhat(app.clone(), may_chu.clone()).await?;
    let goi = tauri::async_runtime::spawn_blocking(move || goi_ma::kiem_goi_ma(may_chu, thu_muc))
        .await
        .map_err(|_| "Không kiểm được bản mới — thử lại.".to_string())??;
    Ok(json!({ "app": ban, "goi_ma": goi }))
}

#[cfg(test)]
mod kiem {
    use super::*;

    #[test]
    fn thu_muc_trong_hay_la_bi_tu_choi() {
        assert!(kiem_thu_muc("  ".into()).unwrap_err().contains("Chưa chọn"));
        assert!(kiem_thu_muc(std::env::temp_dir().join("banin_khong_co_dau").to_string_lossy().into()).is_err());
    }
}
