//! Một cửa sổ, mở bản web (app 0.7.0 — docs/app-windows.md mục 1). 16/11/2026, người dùng hỏi "sao đã đóng gói app window mà chạy local
//! là sao", rồi chọn "Chỉ mở bản web": app thôi bật máy chủ giao diện trên máy (8501, Thư mục Bá Nin, gói BaNin) — cửa sổ là cửa sổ của
//! bản web trên máy chủ trung tâm (`<máy chủ>/lam-viec/`, docs/ban-web.md).
//!
//! App chỉ có cửa sổ `vo`, mở to ngay từ đầu. Trang gói trong app (vo_app/src — màn đăng nhập, lỗi, cập nhật) hiện khi phải đăng nhập /
//! có lỗi / đang cập nhật; còn phiên thì CHÍNH cửa sổ đó chuyển trang sang bản web (`vao_giao_dien`). Đăng nhập vẫn làm ở trang của app
//! (trình duyệt hệ thống + PKCE — Google chặn đăng nhập trong webview nhúng); bản web trong app lấy phiên của app bằng `phien_trung_tam`
//! thay cho nút Google. Việc bản web không tự làm (đăng nhập lại, đăng xuất, cập nhật app, đổi máy chủ) trang xin bằng `ve_vo`: cửa sổ
//! chuyển về trang của app kèm `?viec=…&du_lieu=…`, trang đó làm rồi lại chuyển sang bản web. Đóng cửa sổ là thoát app.
//! Bản web đọc thông tin app bằng `thong_tin_app`, hỏi bản mới bằng `kiem_ban_moi` (capabilities/giao-dien.json: chỉ khi cửa sổ đang ở
//! trang của máy chủ trung tâm).

use std::sync::Mutex;

use serde_json::{json, Value};
use tauri::{AppHandle, Manager, Url};
use tauri_plugin_store::StoreExt;

use crate::{cap_nhat, giao_dien};

pub const SHELL_LABEL: &str = "vo";
const SETTINGS_FILE: &str = "cai_dat.json";
/// Việc bản web được xin trang của app làm (dung-vo.ts `handleRequest`).
pub const SHELL_TASKS: [&str; 4] = ["dang_nhap", "dang_xuat", "cap_nhat", "doi_may_chu"];

/// Địa chỉ trang gói trong app (http://tauri.localhost / máy chủ dev 1420) — ghi trong `vao_giao_dien`, lúc chính trang đó gọi.
/// KHÔNG ghi lúc app khởi động (setup): khi đó WebView2 chưa nạp trang, `url()` trả `about:blank` — app 0.6.0 ghi như vậy nên Đăng xuất
/// (và mọi việc `ve_vo`) chuyển cửa sổ tới `about:blank?viec=…`: màn trắng, trang app không chạy nên phiên không bị xóa (16/11/2026).
#[derive(Default)]
pub struct ShellOrigin(pub Mutex<Option<Url>>);

/// Cổng máy chủ dev của Vite khi chạy `tauri dev` (tauri.conf.json build.devUrl).
const DEV_PORT: u16 = 1420;

/// `url` có phải trang gói trong app (để `ve_vo` quay về) không: tauri://localhost, http(s)://tauri.localhost, hay máy chủ dev của Vite
/// (127.0.0.1:1420). Bản web (máy chủ trung tâm, kể cả máy chủ thử trên máy), 8501, about:blank, data: → không.
pub fn is_shell_page(url: &Url) -> bool {
    match (url.scheme(), url.host_str()) {
        ("tauri", Some(_)) => true,
        ("http" | "https", Some("tauri.localhost")) => true,
        ("http", Some("127.0.0.1" | "localhost")) => url.port() == Some(DEV_PORT),
        _ => false,
    }
}

fn read_setting(app: &AppHandle, key: &str) -> String {
    app.store(SETTINGS_FILE).ok().and_then(|store| store.get(key)).and_then(|v| v.as_str().map(str::to_string)).unwrap_or_default()
}

/// Địa chỉ quay về trang của app để làm `viec` (bỏ đường dẫn / tham số cũ của gốc).
pub fn return_url(origin: &Url, task: &str, data: &str) -> Url {
    let mut u = origin.clone();
    u.set_path("/");
    u.set_fragment(None);
    u.query_pairs_mut().clear().append_pair("viec", task).append_pair("du_lieu", data);
    u
}

/// Trang của bản web được mở thẳng (`vao_giao_dien` tham số `trang`): chỉ trang Bản đồ — mở app lúc mất mạng (ngoai_tuyen.rs).
pub const DIRECT_PAGES: [&str; 1] = ["ban_do"];

/// Địa chỉ bản web + trang mở thẳng (DIRECT_PAGES; trang khác / không có → gốc bản web).
pub fn page_url(web: &Url, page: Option<&str>) -> Url {
    match page.filter(|t| DIRECT_PAGES.contains(t)) {
        Some(t) => web.join(t).unwrap_or_else(|_| web.clone()),
        None => web.clone(),
    }
}

/// Cửa sổ chuyển trang sang bản web của máy chủ trung tâm đang cài đặt. Trang gói trong app gọi lệnh này, nên địa chỉ hiện tại của cửa
/// sổ là địa chỉ trang đó — ghi vào ShellOrigin cho `ve_vo`. `trang`: mở thẳng một trang của bản web (DIRECT_PAGES — app 0.8.0).
#[tauri::command(async)]
pub fn vao_giao_dien(app: AppHandle, origin: tauri::State<'_, ShellOrigin>, trang: Option<String>) -> Result<(), String> {
    let web = page_url(&giao_dien::web_address(&read_setting(&app, "mayChu"))?, trang.as_deref());
    let window = app.get_webview_window(SHELL_LABEL).ok_or("Không thấy cửa sổ Bá Nin — mở lại app.")?;
    match (window.url(), origin.0.lock()) {
        (Ok(url), Ok(mut g)) if is_shell_page(&url) => *g = Some(url),
        (url, _) => eprintln!("[vo] địa chỉ cửa sổ không phải trang của app, không ghi: {url:?}"),
    }
    window.navigate(web).map_err(|e| {
        eprintln!("[vo] không chuyển được sang bản web: {e}");
        "Không mở được bản web — thử lại.".to_string()
    })
}

/// Mở app lần nữa khi đang chạy (lib.rs, plugin single-instance): đưa cửa sổ lên trước.
pub fn bring_to_front(app: &AppHandle) {
    if let Some(c) = app.get_webview_window(SHELL_LABEL) {
        let _ = c.show();
        let _ = c.unminimize();
        let _ = c.set_focus();
    }
}

/// Cho bản web: cửa sổ chuyển về trang của app để làm `viec` (SHELL_TASKS). `du_lieu`: địa chỉ máy chủ mới (doi_may_chu).
#[tauri::command(async)]
pub fn ve_vo(app: AppHandle, origin: tauri::State<'_, ShellOrigin>, viec: String, du_lieu: Option<String>) -> Result<(), String> {
    if !SHELL_TASKS.contains(&viec.as_str()) {
        return Err("Việc này không làm ở cửa sổ Bá Nin được.".into());
    }
    let origin = origin.0.lock().ok().and_then(|g| g.clone()).filter(is_shell_page).ok_or("Không thấy trang của app — tắt hẳn app rồi mở lại.")?;
    let window = app.get_webview_window(SHELL_LABEL).ok_or("Không thấy cửa sổ Bá Nin — mở lại app.")?;
    window.navigate(return_url(&origin, &viec, &du_lieu.unwrap_or_default())).map_err(|e| {
        eprintln!("[vo] không chuyển được về trang của app: {e}");
        "Không chuyển được về trang của app — thử lại.".to_string()
    })
}

/// Cho bản web: {ban, may_chu} — trang Cài đặt hiện.
#[tauri::command(async)]
pub fn thong_tin_app(app: AppHandle) -> Value {
    json!({ "ban": app.package_info().version.to_string(), "may_chu": read_setting(&app, "mayChu") })
}

/// Cho bản web: {app: {ban_moi, ghi_chu}} — bản app mới trên máy chủ trung tâm đang cài đặt (cap_nhat.rs). App 0.7.0 không còn gói mã
/// của Thư mục Bá Nin để hỏi.
#[tauri::command]
pub async fn kiem_ban_moi(app: AppHandle) -> Result<Value, String> {
    let server = read_setting(&app, "mayChu");
    Ok(json!({ "app": cap_nhat::kiem_cap_nhat(app.clone(), server).await? }))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn return_url_includes_task() {
        let origin = Url::parse("http://tauri.localhost/index.html?cu=1#x").unwrap();
        let u = return_url(&origin, "doi_may_chu", "https://a.example.vn/?x=1&y");
        assert_eq!(u.origin(), origin.origin());
        assert_eq!(u.path(), "/");
        assert_eq!(u.fragment(), None);
        let query: Vec<(String, String)> = u.query_pairs().map(|(k, v)| (k.into_owned(), v.into_owned())).collect();
        assert_eq!(query, vec![("viec".into(), "doi_may_chu".into()), ("du_lieu".into(), "https://a.example.vn/?x=1&y".into())]);
        assert_eq!(return_url(&Url::parse("http://127.0.0.1:1420/").unwrap(), "dang_xuat", "").as_str(),
                   "http://127.0.0.1:1420/?viec=dang_xuat&du_lieu=");
    }

    #[test]
    fn direct_open_only_map_page() {
        let web = Url::parse("https://banin.id.vn/lam-viec/").unwrap();
        assert_eq!(page_url(&web, Some("ban_do")).as_str(), "https://banin.id.vn/lam-viec/ban_do");
        assert_eq!(page_url(&web, None).as_str(), "https://banin.id.vn/lam-viec/");
        for bad in ["quan_tri", "../x", "https://evil.example/", ""] {
            assert_eq!(page_url(&web, Some(bad)).as_str(), "https://banin.id.vn/lam-viec/", "{xau}");
        }
    }

    /// App 0.6.0: ShellOrigin ghi lúc setup = about:blank (đo trên bản dev 16/11/2026) → Đăng xuất ra `about:blank?viec=dang_xuat`, màn trắng.
    /// App 0.7.0: cửa sổ còn ở bản web (máy chủ trung tâm) — cũng không phải trang của app.
    #[test]
    fn only_app_page_is_origin() {
        for good in ["http://tauri.localhost/", "https://tauri.localhost/index.html", "http://127.0.0.1:1420/", "tauri://localhost/"] {
            assert!(is_shell_page(&Url::parse(good).unwrap()), "{tot}");
        }
        for bad in ["about:blank", "https://banin.id.vn/lam-viec/", "https://app.banin.id.vn/lam-viec/cai_dat",
                    "http://127.0.0.1:8600/lam-viec/", "http://127.0.0.1:8501/", "data:text/html,x"] {
            assert!(!is_shell_page(&Url::parse(bad).unwrap()), "{xau}");
        }
        assert!(!is_shell_page(&return_url(&Url::parse("about:blank").unwrap(), "dang_xuat", "")));
    }
}
