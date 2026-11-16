//! Một cửa sổ (app 0.6.0 — docs/app-windows.md mục 1). 16/11/2026, người dùng: "hiện tại app phải vào màn hình đăng nhập rồi mới chuyển
//! qua màn chính. Tôi muốn vào luôn màn chính để đăng nhập, ok thì chuyển trang để nâng cao ux" (trước đó, app 0.5.0: cửa sổ vỏ đăng nhập
//! rồi mở cửa sổ giao diện thứ hai).
//!
//! App chỉ có cửa sổ `vo`, mở to ngay từ đầu. Trang gói trong app (vo_app/src — màn đăng nhập, chọn thư mục, đang bật giao diện, lỗi,
//! cập nhật) hiện trong lúc giao diện trên máy chưa sẵn sàng; sẵn sàng thì CHÍNH cửa sổ đó chuyển trang sang http://127.0.0.1:8501
//! (`vao_giao_dien`). Việc trang giao diện không tự làm (đăng nhập lại, đăng xuất, cập nhật, đổi thư mục / máy chủ) trang xin bằng
//! `ve_vo`: cửa sổ chuyển về trang của app kèm `?viec=…&du_lieu=…`, trang đó làm rồi lại chuyển sang giao diện. Đóng cửa sổ là thoát app.
//! Trang giao diện đọc thông tin app bằng `thong_tin_app`, hỏi bản mới bằng `kiem_ban_moi` — địa chỉ máy chủ và thư mục đọc từ cài đặt
//! của app, trang không truyền vào (capabilities/giao-dien.json: chỉ khi cửa sổ đang ở 127.0.0.1:8501).

use std::path::Path;
use std::sync::Mutex;

use serde_json::{json, Value};
use tauri::{AppHandle, Manager, Url};
use tauri_plugin_store::StoreExt;

use crate::{cap_nhat, giao_dien, goi_ma};

pub const NHAN_VO: &str = "vo";
const TEP_CAI_DAT: &str = "cai_dat.json";
/// Việc trang giao diện được xin trang của app làm (dung-vo.ts `lamYeuCau`).
pub const VIEC_VO: [&str; 5] = ["dang_nhap", "dang_xuat", "cap_nhat", "chon_thu_muc", "doi_may_chu"];

/// Địa chỉ trang gói trong app (http://tauri.localhost / máy chủ dev 1420) — ghi trong `vao_giao_dien`, lúc chính trang đó gọi.
/// KHÔNG ghi lúc app khởi động (setup): khi đó WebView2 chưa nạp trang, `url()` trả `about:blank` — app 0.6.0 ghi như vậy nên Đăng xuất
/// (và mọi việc `ve_vo`) chuyển cửa sổ tới `about:blank?viec=…`: màn trắng, trang app không chạy nên phiên không bị xóa (16/11/2026).
#[derive(Default)]
pub struct GocVo(pub Mutex<Option<Url>>);

/// `url` có phải trang gói trong app (để `ve_vo` quay về) không: http / https / tauri có máy, không phải trang giao diện 127.0.0.1:8501.
pub fn la_trang_vo(url: &Url) -> bool {
    matches!(url.scheme(), "http" | "https" | "tauri")
        && url.host_str().is_some()
        && !url.as_str().starts_with(giao_dien::DIA_CHI.trim_end_matches('/'))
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

/// Cửa sổ chuyển trang sang giao diện trên máy (đã chạy). Trang gói trong app gọi lệnh này, nên địa chỉ hiện tại của cửa sổ là địa chỉ
/// trang đó — ghi vào GocVo cho `ve_vo`.
#[tauri::command(async)]
pub fn vao_giao_dien(app: AppHandle, goc: tauri::State<'_, GocVo>) -> Result<(), String> {
    if !giao_dien::dang_chay() {
        return Err("Giao diện trên máy chưa chạy — thử lại.".into());
    }
    let vo = app.get_webview_window(NHAN_VO).ok_or("Không thấy cửa sổ Bá Nin — mở lại app.")?;
    match (vo.url(), goc.0.lock()) {
        (Ok(url), Ok(mut g)) if la_trang_vo(&url) => *g = Some(url),
        (url, _) => eprintln!("[vo] địa chỉ cửa sổ không phải trang của app, không ghi: {url:?}"),
    }
    vo.navigate(Url::parse(giao_dien::DIA_CHI).expect("DIA_CHI là URL hợp lệ")).map_err(|e| {
        eprintln!("[vo] không chuyển được sang giao diện: {e}");
        "Không mở được giao diện — thử lại.".to_string()
    })
}

/// Tắt giao diện đang chạy từ thư mục cũ (đổi thư mục Bá Nin). Giao diện chạy bằng Python của máy (thư mục mã nguồn) thì không tắt được
/// — trang báo người dùng Thoát ở khay.
#[tauri::command(async)]
pub fn tat_giao_dien(thu_muc: String) -> Result<(), String> {
    goi_ma::tat_giao_dien(Path::new(&thu_muc)).map_err(|_| {
        "Không tắt được giao diện của thư mục cũ — bấm Thoát ở biểu tượng Bá Nin trong khay hệ thống rồi bấm Thử lại.".to_string()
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

/// Cho trang giao diện: cửa sổ chuyển về trang của app để làm `viec` (VIEC_VO). `du_lieu`: địa chỉ máy chủ mới (doi_may_chu).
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

/// Cho trang giao diện: {ban, thu_muc, may_chu} — trang Cài đặt / Quản trị hiện.
#[tauri::command(async)]
pub fn thong_tin_app(app: AppHandle) -> Value {
    json!({
        "ban": app.package_info().version.to_string(),
        "thu_muc": doc_cai_dat(&app, "thuMuc"),
        "may_chu": doc_cai_dat(&app, "mayChu"),
    })
}

/// Cho trang giao diện: {app: {ban_moi, ghi_chu}, goi_ma: {trang_thai, …}} — bản app và gói mã của thư mục Bá Nin trên máy chủ trung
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

    /// App 0.6.0: GocVo ghi lúc setup = about:blank (đo trên bản dev 16/11/2026) → Đăng xuất ra `about:blank?viec=dang_xuat`, màn trắng.
    #[test]
    fn chi_nhan_trang_cua_app_lam_goc() {
        for tot in ["http://tauri.localhost/", "https://tauri.localhost/index.html", "http://127.0.0.1:1420/", "tauri://localhost/"] {
            assert!(la_trang_vo(&Url::parse(tot).unwrap()), "{tot}");
        }
        for xau in ["about:blank", "http://127.0.0.1:8501/", "http://127.0.0.1:8501/cai_dat?x=1", "data:text/html,x"] {
            assert!(!la_trang_vo(&Url::parse(xau).unwrap()), "{xau}");
        }
        assert!(!la_trang_vo(&url_ve(&Url::parse("about:blank").unwrap(), "dang_xuat", "")));
    }
}
