//! Vỏ app Windows của Bá Nin Land Documents (docs/app-windows.md).
//! Cửa sổ `vo`: nội dung gói trong app (vo_app/src) — chỉ màn đăng nhập máy chủ trung tâm (và chọn thư mục / báo lỗi / tiến độ cập nhật);
//! đăng nhập xong tự bật giao diện trên máy, mở cửa sổ `giao-dien` rồi ẩn (vao.rs).
//! Cửa sổ `giao-dien`: mở thẳng máy chủ giao diện trên máy (http://127.0.0.1:8501); chỉ gọi được phien_trung_tam, thong_tin_app,
//! kiem_ban_moi, ve_vo (capabilities/giao-dien.json). Đóng cửa sổ này (khi vỏ đang ẩn) là thoát app.
//! App tự cập nhật từ máy chủ trung tâm (cap_nhat.rs) — bộ cài phải đúng chữ ký của quản trị.

mod cap_nhat;
mod dang_nhap;
mod giao_dien;
mod goi_ma;
mod phien;
mod vao;

use tauri::Manager;

pub fn chay() {
    tauri::Builder::default()
        // Mở app lần nữa khi app đang chạy (cửa sổ giao diện bị thu nhỏ / khuất, hay bấm lối tắt hai lần): không chạy bản thứ hai mà đưa
        // cửa sổ đang có lên trước — đã vào giao diện thì cửa sổ giao diện, không thì cửa sổ vỏ (vao.rs `dua_len`)
        .plugin(tauri_plugin_single_instance::init(|app, _, _| vao::dua_len(app)))
        .plugin(tauri_plugin_store::Builder::default().build())
        .plugin(tauri_plugin_dialog::init())
        .plugin(tauri_plugin_opener::init())
        .plugin(tauri_plugin_updater::Builder::new().build())
        .manage(dang_nhap::TrangThai::default())
        .invoke_handler(tauri::generate_handler![
            giao_dien::trang_thai_may,
            giao_dien::khoi_dong_giao_dien,
            giao_dien::kiem_dia_chi_may_chu,
            vao::kiem_thu_muc,
            vao::thu_muc_dang_chay,
            vao::vao_giao_dien,
            vao::tat_giao_dien,
            vao::ve_vo,
            vao::thong_tin_app,
            vao::kiem_ban_moi,
            dang_nhap::dang_nhap,
            dang_nhap::huy_dang_nhap,
            dang_nhap::toi,
            dang_nhap::phien_trung_tam,
            dang_nhap::dang_xuat,
            cap_nhat::kiem_cap_nhat,
            cap_nhat::cai_cap_nhat,
            goi_ma::kiem_goi_ma,
            goi_ma::cai_goi_ma
        ])
        // vỏ đang ẩn (đã vào giao diện) mà cửa sổ giao diện đóng → thoát app; vỏ đang hiện (ve_vo) thì không
        .on_window_event(|cua_so, su_kien| {
            if cua_so.label() == giao_dien::NHAN_CUA_SO && matches!(su_kien, tauri::WindowEvent::Destroyed) {
                let app = cua_so.app_handle();
                let vo_hien = app.get_webview_window(vao::NHAN_VO).and_then(|v| v.is_visible().ok()).unwrap_or(false);
                if !vo_hien {
                    app.exit(0);
                }
            }
        })
        .run(tauri::generate_context!())
        .expect("không khởi động được app");
}
