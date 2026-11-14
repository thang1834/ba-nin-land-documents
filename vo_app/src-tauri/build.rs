// Khai tường minh các lệnh của app: lệnh nào cũng phải được cấp trong capabilities/ (allow-<tên-lệnh>) mới gọi được — cửa sổ giao diện
// (nội dung từ http://127.0.0.1:8501) không nằm trong capability nào nên không gọi được lệnh nào.
fn main() {
    tauri_build::try_build(tauri_build::Attributes::new().app_manifest(
        tauri_build::AppManifest::new().commands(&["trang_thai_may", "khoi_dong_giao_dien", "mo_giao_dien", "kiem_dia_chi_may_chu"]),
    ))
    .expect("không dựng được phần Tauri");
}
