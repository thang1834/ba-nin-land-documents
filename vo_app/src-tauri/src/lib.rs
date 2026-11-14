//! Vỏ app Windows của Bá Nin Land Documents (docs/app-windows.md).
//! Cửa sổ `vo`: nội dung gói trong app (vo_app/src) — trạng thái, khởi động, cài đặt.
//! Cửa sổ `giao-dien`: mở thẳng máy chủ giao diện trên máy (http://127.0.0.1:8501), không được gọi lệnh nào của app.

mod giao_dien;

pub fn chay() {
    tauri::Builder::default()
        .plugin(tauri_plugin_store::Builder::default().build())
        .plugin(tauri_plugin_dialog::init())
        .invoke_handler(tauri::generate_handler![
            giao_dien::trang_thai_may,
            giao_dien::khoi_dong_giao_dien,
            giao_dien::mo_giao_dien,
            giao_dien::kiem_dia_chi_may_chu
        ])
        .run(tauri::generate_context!())
        .expect("không khởi động được app");
}
