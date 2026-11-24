//! Nhật ký như `logging.basicConfig(format='%(asctime)s %(levelname)s %(name)s: %(message)s')` của bản Python: ra stderr, một dòng
//! một lần ghi (vỏ giu-chay dồn stdout + stderr vào nhat_ky.txt).

use std::io::Write;

pub const TEN: &str = "trung_tam.tho";

pub fn ghi_ten(ten: &str, muc: &str, cau: &str) {
    let gio = chrono::Local::now().format("%Y-%m-%d %H:%M:%S,%3f");
    let mut e = std::io::stderr().lock();
    let _ = writeln!(e, "{gio} {muc} {ten}: {cau}");
    let _ = e.flush();
}

pub fn info(cau: &str) {
    ghi_ten(TEN, "INFO", cau);
}

pub fn canh_bao(cau: &str) {
    ghi_ten(TEN, "WARNING", cau);
}

pub fn loi(cau: &str) {
    ghi_ten(TEN, "ERROR", cau);
}
