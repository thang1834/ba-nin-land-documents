//! Vỏ app Windows của Bá Nin Land Documents (docs/app-windows.md).
//! Cửa sổ `vo`: nội dung gói trong app (vo_app/src) — đăng nhập máy chủ trung tâm, trạng thái, khởi động, cài đặt.
//! Cửa sổ `giao-dien`: mở thẳng máy chủ giao diện trên máy (http://127.0.0.1:8501); chỉ gọi được một lệnh `phien_trung_tam`
//! (capabilities/giao-dien.json) để trang ở đó gọi thẳng máy chủ trung tâm.
//! App tự cập nhật từ máy chủ trung tâm (cap_nhat.rs) — bộ cài phải đúng chữ ký của quản trị.
//! Thẻ Quản trị (quan_tri.rs): quản trị viên quản người dùng / quyền / thiết bị / xem nhật ký của máy chủ trung tâm.

mod cap_nhat;
mod dang_nhap;
mod giao_dien;
mod goi_ma;
mod phien;
mod quan_tri;

pub fn chay() {
    tauri::Builder::default()
        .plugin(tauri_plugin_store::Builder::default().build())
        .plugin(tauri_plugin_dialog::init())
        .plugin(tauri_plugin_opener::init())
        .plugin(tauri_plugin_updater::Builder::new().build())
        .manage(dang_nhap::TrangThai::default())
        .invoke_handler(tauri::generate_handler![
            giao_dien::trang_thai_may,
            giao_dien::khoi_dong_giao_dien,
            giao_dien::mo_giao_dien,
            giao_dien::kiem_dia_chi_may_chu,
            dang_nhap::dang_nhap,
            dang_nhap::huy_dang_nhap,
            dang_nhap::toi,
            dang_nhap::phien_trung_tam,
            dang_nhap::dang_xuat,
            cap_nhat::kiem_cap_nhat,
            cap_nhat::cai_cap_nhat,
            goi_ma::kiem_goi_ma,
            goi_ma::cai_goi_ma,
            quan_tri::quan_tri
        ])
        .run(tauri::generate_context!())
        .expect("không khởi động được app");
}
