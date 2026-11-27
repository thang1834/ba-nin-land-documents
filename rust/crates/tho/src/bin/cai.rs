//! `banin-cai cai|go …` — gói cài một tệp cho máy thợ Windows (xem src/cai.rs, `banin-cai -h`).

fn main() {
    let argv: Vec<String> = std::env::args().skip(1).collect();
    std::process::exit(tho::cai::chinh(&argv));
}
