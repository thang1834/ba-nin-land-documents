//! Vỏ app Windows của Bá Nin Land Documents (docs/app-windows.md).
//! Một cửa sổ `vo` (app 0.7.0, vao.rs): trang gói trong app (vo_app/src — đăng nhập máy chủ trung tâm, lỗi, cập nhật) hiện khi cần; còn
//! phiên thì cửa sổ chuyển trang sang BẢN WEB của máy chủ trung tâm (`<máy chủ>/lam-viec/`). Ở trang đó cửa sổ chỉ gọi được
//! phien_trung_tam, thong_tin_app, kiem_ban_moi, ve_vo, ten_may, chon_thu_muc (capabilities/giao-dien.json — hai lệnh sau từ 18/11/2026,
//! may.rs), bao_ban_do_ngoai_tuyen (app 0.8.0 — bản đồ không cần mạng, ngoai_tuyen.rs). Đóng cửa sổ là thoát app.
//! App tự cập nhật từ máy chủ trung tâm (cap_nhat.rs) — bộ cài phải đúng chữ ký của quản trị.

mod cap_nhat;
mod dang_nhap;
mod giao_dien;
mod may;
mod ngoai_tuyen;
mod phien;
mod vao;

pub fn run() {
    tauri::Builder::default()
        // Mở app lần nữa khi app đang chạy (cửa sổ bị thu nhỏ / khuất, hay bấm lối tắt hai lần): không chạy bản thứ hai mà đưa cửa sổ
        // đang có lên trước (vao.rs `bring_to_front`)
        .plugin(tauri_plugin_single_instance::init(|app, _, _| vao::bring_to_front(app)))
        .plugin(tauri_plugin_store::Builder::default().build())
        // hộp chọn thư mục cho lệnh chon_thu_muc (may.rs) — trang không được cấp lệnh JS nào của plugin
        .plugin(tauri_plugin_dialog::init())
        .plugin(tauri_plugin_opener::init())
        .plugin(tauri_plugin_updater::Builder::new().build())
        .manage(dang_nhap::LoginState::default())
        // địa chỉ trang gói trong app — ghi lúc chính trang đó gọi vao_giao_dien (vao.rs), ve_vo chuyển về đó
        .manage(vao::ShellOrigin::default())
        .invoke_handler(tauri::generate_handler![
            giao_dien::kiem_dia_chi_may_chu,
            vao::vao_giao_dien,
            vao::ve_vo,
            vao::thong_tin_app,
            vao::kiem_ban_moi,
            may::ten_may,
            may::chon_thu_muc,
            ngoai_tuyen::bao_ban_do_ngoai_tuyen,
            dang_nhap::dang_nhap,
            dang_nhap::huy_dang_nhap,
            dang_nhap::toi,
            dang_nhap::phien_trung_tam,
            dang_nhap::dang_xuat,
            cap_nhat::kiem_cap_nhat,
            cap_nhat::cai_cap_nhat
        ])
        .run(tauri::generate_context!())
        .expect("không khởi động được app");
}
