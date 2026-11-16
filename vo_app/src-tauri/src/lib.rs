//! Vỏ app Windows của Bá Nin Land Documents (docs/app-windows.md).
//! Một cửa sổ `vo` (app 0.6.0, vao.rs): trang gói trong app (vo_app/src — đăng nhập máy chủ trung tâm, chọn thư mục, đang bật, lỗi, cập
//! nhật) hiện trong lúc giao diện trên máy chưa sẵn sàng; sẵn sàng thì cửa sổ chuyển trang sang http://127.0.0.1:8501. Ở trang đó cửa sổ
//! chỉ gọi được phien_trung_tam, thong_tin_app, kiem_ban_moi, ve_vo (capabilities/giao-dien.json). Đóng cửa sổ là thoát app.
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
        // Mở app lần nữa khi app đang chạy (cửa sổ bị thu nhỏ / khuất, hay bấm lối tắt hai lần): không chạy bản thứ hai mà đưa cửa sổ
        // đang có lên trước (vao.rs `dua_len`)
        .plugin(tauri_plugin_single_instance::init(|app, _, _| vao::dua_len(app)))
        .plugin(tauri_plugin_store::Builder::default().build())
        .plugin(tauri_plugin_dialog::init())
        .plugin(tauri_plugin_opener::init())
        .plugin(tauri_plugin_updater::Builder::new().build())
        .manage(dang_nhap::TrangThai::default())
        .manage(vao::GocVo::default())
        // nhớ địa chỉ trang gói trong app trước khi cửa sổ chuyển sang giao diện — ve_vo chuyển về đó
        .setup(|app| {
            if let Some(vo) = app.get_webview_window(vao::NHAN_VO) {
                if let (Ok(url), Ok(mut goc)) = (vo.url(), app.state::<vao::GocVo>().0.lock()) {
                    *goc = Some(url);
                }
            }
            Ok(())
        })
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
        .run(tauri::generate_context!())
        .expect("không khởi động được app");
}
