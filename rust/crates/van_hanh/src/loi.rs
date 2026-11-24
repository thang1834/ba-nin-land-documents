//! Lỗi theo kiểu ngoại lệ của bản Python: `SystemExit(câu)` in câu ra stderr, thoát mã 1; ngoại lệ khác in `Kiểu: câu`, thoát mã 1.
//! `sao-luu` ghi `f'{type(e).__name__}: {e}'` vào trạng thái và tin ntfy nên giữ đúng tên kiểu.

use crate::py;

#[derive(Debug)]
pub enum Loi {
    /// `raise SystemExit('câu')`
    Thoat(String),
    /// `raise SystemExit(n)` / `sys.exit(n)`
    ThoatMa(u8),
    /// ngoại lệ khác: tên lớp + `str(e)`
    Nem { kieu: String, cau: String },
}

pub type Kq<T> = Result<T, Loi>;

impl Loi {
    pub fn nem(kieu: &str, cau: impl Into<String>) -> Loi {
        Loi::Nem {
            kieu: kieu.to_string(),
            cau: cau.into(),
        }
    }

    pub fn kieu(&self) -> &str {
        match self {
            Loi::Thoat(_) | Loi::ThoatMa(_) => "SystemExit",
            Loi::Nem { kieu, .. } => kieu,
        }
    }

    /// `str(e)`
    pub fn cau(&self) -> String {
        match self {
            Loi::Thoat(c) => c.clone(),
            Loi::ThoatMa(m) => m.to_string(),
            Loi::Nem { cau, .. } => cau.clone(),
        }
    }

    /// `f'{type(e).__name__}: {e}'`
    pub fn ten_cau(&self) -> String {
        format!("{}: {}", self.kieu(), self.cau())
    }

    /// Lỗi vào / ra của hệ điều hành như `OSError` của Python: `[Errno 2] No such file or directory: '<tệp>'`.
    pub fn os(e: &std::io::Error, tep: Option<&str>) -> Loi {
        let ma = e.raw_os_error();
        let kieu = match (ma, e.kind()) {
            (Some(2), _) | (_, std::io::ErrorKind::NotFound) => "FileNotFoundError",
            (Some(13), _) | (_, std::io::ErrorKind::PermissionDenied) => "PermissionError",
            (Some(17), _) | (_, std::io::ErrorKind::AlreadyExists) => "FileExistsError",
            (Some(20), _) => "NotADirectoryError",
            (Some(21), _) => "IsADirectoryError",
            _ => "OSError",
        };
        Loi::nem(kieu, cau_os(e, tep))
    }
}

/// `str(OSError)`: `[Errno n] <strerror>: '<tệp>'`.
pub fn cau_os(e: &std::io::Error, tep: Option<&str>) -> String {
    let goc = e.to_string();
    let chu = match e.raw_os_error() {
        Some(n) => {
            let bo = format!(" (os error {n})");
            format!("[Errno {n}] {}", goc.strip_suffix(&bo).unwrap_or(&goc))
        }
        None => goc,
    };
    match tep {
        Some(t) => format!("{chu}: {}", py::repr_str(t)),
        None => chu,
    }
}

pub trait VaoRa<T> {
    /// lỗi vào / ra → `Loi` kiểu OSError, kèm tên tệp
    fn os(self, tep: &std::path::Path) -> Kq<T>;
}

impl<T> VaoRa<T> for std::io::Result<T> {
    fn os(self, tep: &std::path::Path) -> Kq<T> {
        self.map_err(|e| Loi::os(&e, Some(&tep.to_string_lossy())))
    }
}
