// Bản phát hành không mở cửa sổ đen kèm theo (bản debug giữ để xem log).
#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

fn main() {
    ba_nin_vo_app::chay()
}
