//! Nhường bản Python: đầu vào mà bản Rust chưa chắc làm trùng (`Loi::KhongChac` của các crate tính, ô / file dạng lạ) thì lệnh thoát mã
//! [`MA_NHUONG`] trước khi in gì ra stdout hay ghi gì khác bản Python sẽ ghi lại y hệt; `scripts/lenh_rust.py` khi đó chạy script Python.

use std::io::Write;

/// Mã thoát "nhường bản Python" (EX_TEMPFAIL; script Python không bao giờ thoát mã này).
pub const MA_NHUONG: u8 = 75;

/// File (tùy chọn) nhận thêm một dòng `<lệnh>\t<lý do>` mỗi lần nhường — bộ so / người đo đếm được. Lý do không mang giá trị ô.
pub const BIEN_GHI: &str = "BANIN_LENH_NHUONG";

/// Lệnh dừng: lỗi như bản Python, hay nhường bản Python.
#[derive(Debug)]
pub enum Ngung {
    Loi(cau_hinh::Loi),
    Nhuong(String),
}

pub type Kq<T> = Result<T, Ngung>;

impl From<cau_hinh::Loi> for Ngung {
    fn from(e: cau_hinh::Loi) -> Ngung {
        Ngung::Loi(e)
    }
}

pub fn nhuong<T>(ly_do: impl Into<String>) -> Kq<T> {
    Err(Ngung::Nhuong(ly_do.into()))
}

/// Ghi lý do nhường vào file của [`BIEN_GHI`] (nếu đặt); lỗi ghi thì bỏ qua.
pub fn ghi_ly_do(lenh: &str, ly_do: &str) {
    let Some(tep) = std::env::var_os(BIEN_GHI).filter(|t| !t.is_empty()) else {
        return;
    };
    if let Ok(mut f) = std::fs::OpenOptions::new().create(true).append(true).open(tep) {
        let _ = writeln!(f, "{lenh}\t{}", ly_do.replace(['\n', '\t'], " "));
    }
}

/// Kết thúc lệnh: nhường → ghi lý do, trả [`MA_NHUONG`].
pub fn ket(lenh: &str, kq: Kq<u8>) -> cau_hinh::Kq<u8> {
    match kq {
        Ok(m) => Ok(m),
        Err(Ngung::Loi(e)) => Err(e),
        Err(Ngung::Nhuong(l)) => {
            ghi_ly_do(lenh, &l);
            Ok(MA_NHUONG)
        }
    }
}
