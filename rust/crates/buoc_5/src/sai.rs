//! Lỗi của Bước 5.

use std::fmt;

/// Lỗi dừng bước: như ngoại lệ của bản Python.
#[derive(Debug)]
pub enum Loi {
    /// `raise SystemExit(câu)`: câu ra stderr, mã thoát 1
    Dung(String),
    /// Ngoại lệ khác của bản Python (ValueError, OSError…) — từ cấu hình hay phần đọc ghi của người gọi
    CauHinh(cau_hinh::Loi),
    /// Đầu vào bản Rust không chắc làm trùng (kiểu giá trị lạ, số quá lớn…): dùng bản Python. Không mang giá trị.
    KhongChac(&'static str),
}

pub type Kq<T> = Result<T, Loi>;

pub(crate) fn khong_chac<T>(vi_sao: &'static str) -> Kq<T> {
    Err(Loi::KhongChac(vi_sao))
}

impl From<loi::Loi> for Loi {
    fn from(e: loi::Loi) -> Loi {
        match e {
            loi::Loi::GiaTri(cau) => Loi::CauHinh(cau_hinh::Loi::GiaTri(cau)),
            loi::Loi::KhongChac(vi_sao) => Loi::KhongChac(vi_sao),
        }
    }
}

impl From<cau_hinh::Loi> for Loi {
    fn from(e: cau_hinh::Loi) -> Loi {
        match e {
            cau_hinh::Loi::Dung(cau) => Loi::Dung(cau),
            e => Loi::CauHinh(e),
        }
    }
}

/// Cho lệnh `banin`: KhongChac thành RuntimeError như các crate khác.
impl From<Loi> for cau_hinh::Loi {
    fn from(e: Loi) -> cau_hinh::Loi {
        match e {
            Loi::Dung(cau) => cau_hinh::Loi::Dung(cau),
            Loi::CauHinh(e) => e,
            Loi::KhongChac(vi_sao) => cau_hinh::Loi::Chay(vi_sao.to_string()),
        }
    }
}

impl Loi {
    /// `type(e).__name__`
    pub fn ten(&self) -> &'static str {
        match self {
            Loi::Dung(_) => "SystemExit",
            Loi::CauHinh(e) => e.ten(),
            Loi::KhongChac(_) => "KhongChac",
        }
    }
}

impl fmt::Display for Loi {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Loi::Dung(cau) => f.write_str(cau),
            Loi::CauHinh(e) => write!(f, "{e}"),
            Loi::KhongChac(vi_sao) => f.write_str(vi_sao),
        }
    }
}

impl std::error::Error for Loi {}
