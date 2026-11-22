//! `banin-phu-phan-loai <vào.xlsx> <quy_chu.json> <ra.xlsx>` — như `python -m trung_tam.phan_loai_phu`: in một dòng JSON số liệu, thoát
//! 0; hỏng thì in lỗi ra stderr, thoát 1 và không tạo file ra.

use std::process::ExitCode;

use phu_phan_loai::{Loi, QuyChu, phu};

fn chay() -> Result<(), Loi> {
    let ts: Vec<_> = std::env::args_os().skip(1).collect();
    let [vao, f_qc, ra, ..] = ts.as_slice() else {
        return Err(Loi("cách dùng: banin-phu-phan-loai <vào.xlsx> <quy_chu.json> <ra.xlsx>".to_string()));
    };
    let qc = QuyChu::doc(&std::fs::read(f_qc)?)?;
    let (b, kq) = phu(&std::fs::read(vao)?, &qc)?;
    std::fs::write(ra, b)?;
    println!("{}", kq.json());
    Ok(())
}

fn main() -> ExitCode {
    match chay() {
        Ok(()) => ExitCode::SUCCESS,
        Err(e) => {
            eprintln!("banin-phu-phan-loai: {e}");
            ExitCode::FAILURE
        }
    }
}
