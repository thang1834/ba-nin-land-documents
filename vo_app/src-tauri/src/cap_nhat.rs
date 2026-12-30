//! App tự cập nhật (docs/app-windows.md mục 5d): hỏi máy chủ trung tâm đang cài đặt xem có bản mới, tải bộ cài, kiểm chữ ký bằng khóa
//! công khai nằm trong app (tauri.conf.json → plugins.updater.pubkey) rồi chạy bộ cài; cài xong app tự mở lại. Bản không đúng chữ ký
//! của quản trị thì không cài — kể cả khi máy chủ bị người khác chiếm.
//! Lỗi trả về giao diện là MỘT câu tiếng Việt cho người dùng; chi tiết kỹ thuật chỉ in ra stderr.

use std::time::Duration;

use serde_json::{json, Value};
use tauri::{AppHandle, Manager, Url};
use tauri_plugin_updater::{Update, UpdaterExt};

use crate::giao_dien::normalize_server_address;

const CHECK_TIMEOUT: Duration = Duration::from_secs(20);
/// Hạn cho cả lượt tải bộ cài (vài MB) — mạng chậm vẫn kịp.
const DOWNLOAD_TIMEOUT: Duration = Duration::from_secs(600);
const CHECK_ERROR: &str = "Không hỏi được máy chủ về bản mới — kiểm tra mạng rồi thử lại.";
const INSTALL_ERROR: &str = "Không tải hoặc không cài được bản mới — thử lại; vẫn lỗi thì báo quản trị.";

/// Tệp trong thư mục cấu hình của app chọn kênh thử (VH-7): ghi `thu` vào đó, hoặc đặt biến môi trường BANIN_KENH=thu. Không có / ghi
/// gì khác → kênh ổn định (mặc định). Máy kênh thử nhận bản lớn hơn trong hai kênh, nên đưa bản thử lên ổn định không làm kẹt máy.
const CHANNEL_FILE: &str = "kenh_cap_nhat.txt";

/// Máy này ở kênh thử không: biến môi trường (nếu có và không rỗng) thắng tệp.
fn is_beta_channel(env_value: Option<String>, file_value: Option<String>) -> bool {
    env_value.filter(|b| !b.trim().is_empty()).or(file_value).is_some_and(|k| k.trim().eq_ignore_ascii_case("thu"))
}

fn current_machine_is_beta(app: &AppHandle) -> bool {
    let file_value = app.path().app_config_dir().ok().and_then(|d| std::fs::read_to_string(d.join(CHANNEL_FILE)).ok());
    is_beta_channel(std::env::var("BANIN_KENH").ok(), file_value)
}

/// Địa chỉ hỏi bản mới ở một máy chủ trung tâm (đã chuẩn hóa). Trình cập nhật tự thay {{target}} (windows), {{arch}} (x86_64) và
/// {{current_version}}. Máy chủ không phải https (http://127.0.0.1 khi thử trên máy) → None: bản cập nhật chỉ đi đường mã hóa.
/// `thu` = máy ở kênh thử: thêm `&kenh=thu` (máy ổn định không gửi gì, như trước khi có kênh).
pub fn update_url(server: &str, beta: bool) -> Option<Url> {
    if !server.starts_with("https://") {
        return None;
    }
    let channel = if beta { "&kenh=thu" } else { "" };
    Url::parse(&format!("{server}/api/v1/ban-app/{{{{target}}}}-{{{{arch}}}}?ban={{{{current_version}}}}{channel}")).ok()
}

async fn check_update(app: &AppHandle, server: &str, timeout: Duration) -> Result<Option<Update>, String> {
    let Some(url) = update_url(&normalize_server_address(server)?, current_machine_is_beta(app)) else {
        return Ok(None);
    };
    let error = |e: tauri_plugin_updater::Error| {
        eprintln!("[vo] hỏi bản mới: {e}");
        CHECK_ERROR.to_string()
    };
    let updater = app.updater_builder().endpoints(vec![url]).map_err(error)?.timeout(timeout).build().map_err(error)?;
    updater.check().await.map_err(error)
}

/// {ban_moi, ghi_chu}: ban_moi = null khi đang dùng bản mới nhất, chưa nhập máy chủ, hoặc máy chủ chưa phát hành bản nào.
#[tauri::command]
pub async fn kiem_cap_nhat(app: AppHandle, may_chu: String) -> Result<Value, String> {
    let new_value = check_update(&app, &may_chu, CHECK_TIMEOUT).await?;
    Ok(json!({
        "ban_moi": new_value.as_ref().map(|b| b.version.clone()),
        "ghi_chu": new_value.and_then(|b| b.body).unwrap_or_default(),
    }))
}

/// Tải, kiểm chữ ký và cài bản mới. Trên Windows app thoát ngay khi bộ cài bắt đầu chạy (bộ cài mở lại app) nên lệnh không trả về.
#[tauri::command]
pub async fn cai_cap_nhat(app: AppHandle, may_chu: String) -> Result<(), String> {
    let Some(update) = check_update(&app, &may_chu, DOWNLOAD_TIMEOUT).await? else {
        return Err("Không còn bản mới nào để cài.".into());
    };
    update.download_and_install(|_, _| {}, || {}).await.map_err(|e| {
        eprintln!("[vo] cài bản mới: {e}");
        INSTALL_ERROR.to_string()
    })?;
    app.restart()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn update_check_uses_server_route_and_https_only() {
        let url = update_url("https://banin.example.vn", false).unwrap();
        assert_eq!(url.host_str(), Some("banin.example.vn"));
        // url tự mã hóa {{…}} trong đường dẫn (trình cập nhật thay được cả hai dạng), còn phần hỏi giữ nguyên
        assert_eq!(url.path(), "/api/v1/ban-app/%7B%7Btarget%7D%7D-%7B%7Barch%7D%7D");
        assert_eq!(url.query(), Some("ban={{current_version}}"));
        assert!(update_url("http://127.0.0.1:8600", false).is_none());
        assert!(update_url("", false).is_none());
    }

    #[test]
    fn beta_channel_only_adds_param_when_selected() {
        let beta = update_url("https://banin.example.vn", true).unwrap();
        assert_eq!(beta.query(), Some("ban={{current_version}}&kenh=thu"));
        assert!(update_url("http://127.0.0.1:8600", true).is_none());
        let s = |x: &str| Some(x.to_string());
        assert!(!is_beta_channel(None, None) && !is_beta_channel(s("on_dinh"), s("thu")) && !is_beta_channel(None, s("khac")));
        assert!(is_beta_channel(s(""), s("thu")) && is_beta_channel(s("  "), s("thu")) && !is_beta_channel(s(""), None));
        assert!(is_beta_channel(s("thu"), None) && is_beta_channel(None, s(" Thu
")));
    }
}
