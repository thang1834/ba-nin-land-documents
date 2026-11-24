//! `banin-tho-nen` — cùng lệnh với `banin-tho` nhưng là ứng dụng cửa sổ (không mở cửa sổ dòng lệnh khi Task Scheduler gọi
//! `giu-chay`), như pythonw của bản Python. Chữ in ra bị bỏ: vỏ giu-chay ghi nhật ký của máy thợ con vào nhat_ky.txt.
#![windows_subsystem = "windows"]

fn main() {
    let argv: Vec<String> = std::env::args().skip(1).collect();
    std::process::exit(tho::chinh(&argv));
}
