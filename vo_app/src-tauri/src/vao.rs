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

pub const NHAN_VO: &str = "vo";
const TEP_CAI_DAT: &str = "cai_dat.json";
/// Việc bản web được xin trang của app làm (dung-vo.ts `lamYeuCau`).
pub const VIEC_VO: [&str; 4] = ["dang_nhap", "dang_xuat", "cap_nhat", "doi_may_chu"];

/// Địa chỉ trang gói trong app (http://tauri.localhost / máy chủ dev 1420) — ghi trong `vao_giao_dien`, lúc chính trang đó gọi.
/// KHÔNG ghi lúc app khởi động (setup): khi đó WebView2 chưa nạp trang, `url()` trả `about:blank` — app 0.6.0 ghi như vậy nên Đăng xuất
/// (và mọi việc `ve_vo`) chuyển cửa sổ tới `about:blank?viec=…`: màn trắng, trang app không chạy nên phiên không bị xóa (16/11/2026).
#[derive(Default)]
pub struct GocVo(pub Mutex<Option<Url>>);

/// Cổng máy chủ dev của Vite khi chạy `tauri dev` (tauri.conf.json build.devUrl).
const CONG_DEV: u16 = 1420;

/// `url` có phải trang gói trong app (để `ve_vo` quay về) không: tauri://localhost, http(s)://tauri.localhost, hay máy chủ dev của Vite
/// (127.0.0.1:1420). Bản web (máy chủ trung tâm, kể cả máy chủ thử trên máy), 8501, about:blank, data: → không.
pub fn la_trang_vo(url: &Url) -> bool {
    match (url.scheme(), url.host_str()) {
        ("tauri", Some(_)) => true,
        ("http" | "https", Some("tauri.localhost")) => true,
        ("http", Some("127.0.0.1" | "localhost")) => url.port() == Some(CONG_DEV),
        _ => false,
    }
}

fn doc_cai_dat(app: &AppHandle, khoa: &str) -> String {
    app.store(TEP_CAI_DAT).ok().and_then(|kho| kho.get(khoa)).and_then(|v| v.as_str().map(str::to_string)).unwrap_or_default()
}

/// Địa chỉ quay về trang của app để làm `viec` (bỏ đường dẫn / tham số cũ của gốc).
pub fn url_ve(goc: &Url, viec: &str, du_lieu: &str) -> Url {
    let mut u = goc.clone();
    u.set_path("/");
    u.set_fragment(None);
    u.query_pairs_mut().clear().append_pair("viec", viec).append_pair("du_lieu", du_lieu);
    u
}

/// Trang của bản web được mở thẳng (`vao_giao_dien` tham số `trang`): chỉ trang Bản đồ — mở app lúc mất mạng (ngoai_tuyen.rs).
pub const TRANG_MO_THANG: [&str; 1] = ["ban_do"];

/// Địa chỉ bản web + trang mở thẳng (TRANG_MO_THANG; trang khác / không có → gốc bản web).
pub fn url_trang(web: &Url, trang: Option<&str>) -> Url {
    match trang.filter(|t| TRANG_MO_THANG.contains(t)) {
        Some(t) => web.join(t).unwrap_or_else(|_| web.clone()),
        None => web.clone(),
    }
}

/// Cửa sổ chuyển trang sang bản web của máy chủ trung tâm đang cài đặt. Trang gói trong app gọi lệnh này, nên địa chỉ hiện tại của cửa
/// sổ là địa chỉ trang đó — ghi vào GocVo cho `ve_vo`. `trang`: mở thẳng một trang của bản web (TRANG_MO_THANG — app 0.8.0).
#[tauri::command(async)]
pub fn vao_giao_dien(app: AppHandle, goc: tauri::State<'_, GocVo>, trang: Option<String>) -> Result<(), String> {
    let web = url_trang(&giao_dien::dia_chi_web(&doc_cai_dat(&app, "mayChu"))?, trang.as_deref());
    let vo = app.get_webview_window(NHAN_VO).ok_or("Không thấy cửa sổ Bá Nin — mở lại app.")?;
    match (vo.url(), goc.0.lock()) {
        (Ok(url), Ok(mut g)) if la_trang_vo(&url) => *g = Some(url),
        (url, _) => eprintln!("[vo] địa chỉ cửa sổ không phải trang của app, không ghi: {url:?}"),
    }
    vo.navigate(web).map_err(|e| {
        eprintln!("[vo] không chuyển được sang bản web: {e}");
        "Không mở được bản web — thử lại.".to_string()
    })
}

/// Mở app lần nữa khi đang chạy (lib.rs, plugin single-instance): đưa cửa sổ lên trước.
pub fn dua_len(app: &AppHandle) {
    if let Some(c) = app.get_webview_window(NHAN_VO) {
        let _ = c.show();
        let _ = c.unminimize();
        let _ = c.set_focus();
    }
}

/// Cho bản web: cửa sổ chuyển về trang của app để làm `viec` (VIEC_VO). `du_lieu`: địa chỉ máy chủ mới (doi_may_chu).
#[tauri::command(async)]
pub fn ve_vo(app: AppHandle, goc: tauri::State<'_, GocVo>, viec: String, du_lieu: Option<String>) -> Result<(), String> {
    if !VIEC_VO.contains(&viec.as_str()) {
        return Err("Việc này không làm ở cửa sổ Bá Nin được.".into());
    }
    let goc = goc.0.lock().ok().and_then(|g| g.clone()).filter(la_trang_vo).ok_or("Không thấy trang của app — tắt hẳn app rồi mở lại.")?;
    let vo = app.get_webview_window(NHAN_VO).ok_or("Không thấy cửa sổ Bá Nin — mở lại app.")?;
    vo.navigate(url_ve(&goc, &viec, &du_lieu.unwrap_or_default())).map_err(|e| {
        eprintln!("[vo] không chuyển được về trang của app: {e}");
        "Không chuyển được về trang của app — thử lại.".to_string()
    })
}

/// Cho bản web: {ban, may_chu} — trang Cài đặt hiện.
#[tauri::command(async)]
pub fn thong_tin_app(app: AppHandle) -> Value {
    json!({ "ban": app.package_info().version.to_string(), "may_chu": doc_cai_dat(&app, "mayChu") })
}

/// Cho bản web: {app: {ban_moi, ghi_chu}} — bản app mới trên máy chủ trung tâm đang cài đặt (cap_nhat.rs). App 0.7.0 không còn gói mã
/// của Thư mục Bá Nin để hỏi.
#[tauri::command]
pub async fn kiem_ban_moi(app: AppHandle) -> Result<Value, String> {
    let may_chu = doc_cai_dat(&app, "mayChu");
    Ok(json!({ "app": cap_nhat::kiem_cap_nhat(app.clone(), may_chu).await? }))
}

#[cfg(test)]
mod kiem {
    use super::*;

    #[test]
    fn url_ve_trang_cua_app_kem_viec() {
        let goc = Url::parse("http://tauri.localhost/index.html?cu=1#x").unwrap();
        let u = url_ve(&goc, "doi_may_chu", "https://a.example.vn/?x=1&y");
        assert_eq!(u.origin(), goc.origin());
        assert_eq!(u.path(), "/");
        assert_eq!(u.fragment(), None);
        let q: Vec<(String, String)> = u.query_pairs().map(|(k, v)| (k.into_owned(), v.into_owned())).collect();
        assert_eq!(q, vec![("viec".into(), "doi_may_chu".into()), ("du_lieu".into(), "https://a.example.vn/?x=1&y".into())]);
        assert_eq!(url_ve(&Url::parse("http://127.0.0.1:1420/").unwrap(), "dang_xuat", "").as_str(),
                   "http://127.0.0.1:1420/?viec=dang_xuat&du_lieu=");
    }

    #[test]
    fn mo_thang_chi_trang_ban_do() {
        let web = Url::parse("https://banin.id.vn/lam-viec/").unwrap();
        assert_eq!(url_trang(&web, Some("ban_do")).as_str(), "https://banin.id.vn/lam-viec/ban_do");
        assert_eq!(url_trang(&web, None).as_str(), "https://banin.id.vn/lam-viec/");
        for xau in ["quan_tri", "../x", "https://evil.example/", ""] {
            assert_eq!(url_trang(&web, Some(xau)).as_str(), "https://banin.id.vn/lam-viec/", "{xau}");
        }
    }

    /// App 0.6.0: GocVo ghi lúc setup = about:blank (đo trên bản dev 16/11/2026) → Đăng xuất ra `about:blank?viec=dang_xuat`, màn trắng.
    /// App 0.7.0: cửa sổ còn ở bản web (máy chủ trung tâm) — cũng không phải trang của app.
    #[test]
    fn chi_nhan_trang_cua_app_lam_goc() {
        for tot in ["http://tauri.localhost/", "https://tauri.localhost/index.html", "http://127.0.0.1:1420/", "tauri://localhost/"] {
            assert!(la_trang_vo(&Url::parse(tot).unwrap()), "{tot}");
        }
        for xau in ["about:blank", "https://banin.id.vn/lam-viec/", "https://app.banin.id.vn/lam-viec/cai_dat",
                    "http://127.0.0.1:8600/lam-viec/", "http://127.0.0.1:8501/", "data:text/html,x"] {
            assert!(!la_trang_vo(&Url::parse(xau).unwrap()), "{xau}");
        }
        assert!(!la_trang_vo(&url_ve(&Url::parse("about:blank").unwrap(), "dang_xuat", "")));
    }
}
