//! `banin-tho <lệnh> --may-chu <địa chỉ>` — máy thợ bản Rust (xem lib.rs, `banin-tho -h`).

fn main() {
    let argv: Vec<String> = std::env::args().skip(1).collect();
    std::process::exit(tho::chinh(&argv));
}
