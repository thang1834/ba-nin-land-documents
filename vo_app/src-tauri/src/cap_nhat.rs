//! App tự cập nhật (docs/app-windows.md mục 5d): hỏi máy chủ trung tâm đang cài đặt xem có bản mới, tải bộ cài, kiểm chữ ký bằng khóa
//! công khai nằm trong app (tauri.conf.json → plugins.updater.pubkey) rồi chạy bộ cài; cài xong app tự mở lại. Bản không đúng chữ ký
//! của quản trị thì không cài — kể cả khi máy chủ bị người khác chiếm.
//! Lỗi trả về giao diện là MỘT câu tiếng Việt cho người dùng; chi tiết kỹ thuật chỉ in ra stderr.

use std::time::Duration;

use serde_json::{json, Value};
use tauri::{AppHandle, Manager, Url};
use tauri_plugin_updater::{Update, UpdaterExt};

use crate::giao_dien::chuan_dia_chi;

const HAN_HOI: Duration = Duration::from_secs(20);
/// Hạn cho cả lượt tải bộ cài (vài MB) — mạng chậm vẫn kịp.
const HAN_TAI: Duration = Duration::from_secs(600);
const LOI_HOI: &str = "Không hỏi được máy chủ về bản mới — kiểm tra mạng rồi thử lại.";
const LOI_CAI: &str = "Không tải hoặc không cài được bản mới — thử lại; vẫn lỗi thì báo quản trị.";

/// Tệp trong thư mục cấu hình của app chọn kênh thử (VH-7): ghi `thu` vào đó, hoặc đặt biến môi trường BANIN_KENH=thu. Không có / ghi
/// gì khác → kênh ổn định (mặc định). Máy kênh thử nhận bản lớn hơn trong hai kênh, nên đưa bản thử lên ổn định không làm kẹt máy.
const TEP_KENH: &str = "kenh_cap_nhat.txt";

/// Máy này ở kênh thử không: biến môi trường (nếu có và không rỗng) thắng tệp.
fn la_kenh_thu(bien: Option<String>, tep: Option<String>) -> bool {
    bien.filter(|b| !b.trim().is_empty()).or(tep).is_some_and(|k| k.trim().eq_ignore_ascii_case("thu"))
}

fn may_nay_o_kenh_thu(app: &AppHandle) -> bool {
    let tep = app.path().app_config_dir().ok().and_then(|d| std::fs::read_to_string(d.join(TEP_KENH)).ok());
    la_kenh_thu(std::env::var("BANIN_KENH").ok(), tep)
}

/// Địa chỉ hỏi bản mới ở một máy chủ trung tâm (đã chuẩn hóa). Trình cập nhật tự thay {{target}} (windows), {{arch}} (x86_64) và
/// {{current_version}}. Máy chủ không phải https (http://127.0.0.1 khi thử trên máy) → None: bản cập nhật chỉ đi đường mã hóa.
/// `thu` = máy ở kênh thử: thêm `&kenh=thu` (máy ổn định không gửi gì, như trước khi có kênh).
pub fn dia_chi_hoi(may_chu: &str, thu: bool) -> Option<Url> {
    if !may_chu.starts_with("https://") {
        return None;
    }
    let kenh = if thu { "&kenh=thu" } else { "" };
    Url::parse(&format!("{may_chu}/api/v1/ban-app/{{{{target}}}}-{{{{arch}}}}?ban={{{{current_version}}}}{kenh}")).ok()
}

async fn hoi(app: &AppHandle, may_chu: &str, han: Duration) -> Result<Option<Update>, String> {
    let Some(dia_chi) = dia_chi_hoi(&chuan_dia_chi(may_chu)?, may_nay_o_kenh_thu(app)) else {
        return Ok(None);
    };
    let loi = |e: tauri_plugin_updater::Error| {
        eprintln!("[vo] hỏi bản mới: {e}");
        LOI_HOI.to_string()
    };
    let bo = app.updater_builder().endpoints(vec![dia_chi]).map_err(loi)?.timeout(han).build().map_err(loi)?;
    bo.check().await.map_err(loi)
}

/// {ban_moi, ghi_chu}: ban_moi = null khi đang dùng bản mới nhất, chưa nhập máy chủ, hoặc máy chủ chưa phát hành bản nào.
#[tauri::command]
pub async fn kiem_cap_nhat(app: AppHandle, may_chu: String) -> Result<Value, String> {
    let moi = hoi(&app, &may_chu, HAN_HOI).await?;
    Ok(json!({
        "ban_moi": moi.as_ref().map(|b| b.version.clone()),
        "ghi_chu": moi.and_then(|b| b.body).unwrap_or_default(),
    }))
}

/// Tải, kiểm chữ ký và cài bản mới. Trên Windows app thoát ngay khi bộ cài bắt đầu chạy (bộ cài mở lại app) nên lệnh không trả về.
#[tauri::command]
pub async fn cai_cap_nhat(app: AppHandle, may_chu: String) -> Result<(), String> {
    let Some(ban) = hoi(&app, &may_chu, HAN_TAI).await? else {
        return Err("Không còn bản mới nào để cài.".into());
    };
    ban.download_and_install(|_, _| {}, || {}).await.map_err(|e| {
        eprintln!("[vo] cài bản mới: {e}");
        LOI_CAI.to_string()
    })?;
    app.restart()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn hoi_ban_moi_o_dung_tuyen_cua_may_chu_va_chi_qua_https() {
        let dia_chi = dia_chi_hoi("https://banin.example.vn", false).unwrap();
        assert_eq!(dia_chi.host_str(), Some("banin.example.vn"));
        // url tự mã hóa {{…}} trong đường dẫn (trình cập nhật thay được cả hai dạng), còn phần hỏi giữ nguyên
        assert_eq!(dia_chi.path(), "/api/v1/ban-app/%7B%7Btarget%7D%7D-%7B%7Barch%7D%7D");
        assert_eq!(dia_chi.query(), Some("ban={{current_version}}"));
        assert!(dia_chi_hoi("http://127.0.0.1:8600", false).is_none());
        assert!(dia_chi_hoi("", false).is_none());
    }

    #[test]
    fn kenh_thu_chi_them_tham_so_khi_may_chon_kenh_thu() {
        let thu = dia_chi_hoi("https://banin.example.vn", true).unwrap();
        assert_eq!(thu.query(), Some("ban={{current_version}}&kenh=thu"));
        assert!(dia_chi_hoi("http://127.0.0.1:8600", true).is_none());
        let s = |x: &str| Some(x.to_string());
        assert!(!la_kenh_thu(None, None) && !la_kenh_thu(s("on_dinh"), s("thu")) && !la_kenh_thu(None, s("khac")));
        assert!(la_kenh_thu(s(""), s("thu")) && la_kenh_thu(s("  "), s("thu")) && !la_kenh_thu(s(""), None));
        assert!(la_kenh_thu(s("thu"), None) && la_kenh_thu(None, s(" Thu
")));
    }
}
