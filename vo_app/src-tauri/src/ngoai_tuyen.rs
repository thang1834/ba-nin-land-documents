//! Bản đồ không cần mạng (app 0.8.0, 19/11/2026 — người dùng: "các tờ bản đồ được tải sẵn về … Mặc định luôn nhé để có thể tra offline",
//! "Làm cả app Windows"). Bản web trong cửa sổ app tự tải sẵn bản đồ của địa bàn vào bộ nhớ của cửa sổ (ui/web/src/api/ngoai-tuyen.ts,
//! tai-san-ban-do.ts) rồi gọi `bao_ban_do_ngoai_tuyen` → app ghi lúc tải xong vào cài đặt (`banDoNgoaiTuyen`). Mở app lúc mất mạng mà có
//! mốc đó thì trang của app chuyển thẳng sang trang Bản đồ của bản web (vao.rs `vao_giao_dien` với trang `ban_do`): service worker của
//! bản web trả khung trang, trang đọc bản đồ đã lưu. Chưa có mốc (chưa tải sẵn lần nào) thì không chuyển — WebView2 không có trang lưu
//! sẽ hiện trang lỗi, không quay về được. Đăng xuất: trang của app xóa mốc (dung-vo.ts), bản web xóa dữ liệu đã lưu trước khi xin.
use tauri::AppHandle;
use tauri_plugin_store::StoreExt;

pub const SETTING_KEY: &str = "banDoNgoaiTuyen";
const SETTINGS_FILE: &str = "cai_dat.json";

/// Mốc lúc tải hợp lệ: chuỗi ISO 8601 (chữ số, `-`, `:`, `.`, `T`, `Z`, `+`), không dài quá 40 ký tự.
pub fn is_valid_timestamp(luc: &str) -> bool {
    !luc.is_empty() && luc.len() <= 40 && luc.chars().all(|c| c.is_ascii_digit() || "-:.TZ+".contains(c))
}

/// Cho bản web: đã tải sẵn xong bản đồ lúc `luc` (ISO) — ghi vào cài đặt của app.
#[tauri::command(async)]
pub fn bao_ban_do_ngoai_tuyen(app: AppHandle, luc: String) -> Result<(), String> {
    if !is_valid_timestamp(&luc) {
        return Err("Mốc tải bản đồ không hợp lệ.".into());
    }
    let store = app.store(SETTINGS_FILE).map_err(|e| {
        eprintln!("[ngoai_tuyen] không mở được cài đặt: {e}");
        "Không ghi được cài đặt của app.".to_string()
    })?;
    store.set(SETTING_KEY, luc);
    store.save().map_err(|e| {
        eprintln!("[ngoai_tuyen] không lưu được cài đặt: {e}");
        "Không ghi được cài đặt của app.".to_string()
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn only_accepts_iso_timestamp() {
        assert!(is_valid_timestamp("2026-11-19T08:15:30.123Z"));
        assert!(is_valid_timestamp("2026-11-19T15:15:30+07:00"));
        for bad in ["", "x", "2026-11-19T08:15:30Z<script>", "a".repeat(41).as_str(), "2026-11-19 08:15"] {
            assert!(!is_valid_timestamp(bad), "{xau}");
        }
    }
}
