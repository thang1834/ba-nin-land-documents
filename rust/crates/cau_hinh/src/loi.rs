use std::path::{Path, PathBuf};
use std::{fmt, io};

use crate::json::repr_chu;

/// Lỗi của bản Python: loại ngoại lệ + đúng câu.
#[derive(Debug)]
pub enum Loi {
    /// ValueError
    GiaTri(String),
    /// config.JsonHong: file khai báo của địa bàn hỏng, không ghi đè
    JsonHong(String),
    /// SystemExit("✗ …")
    Dung(String),
    /// RuntimeError (LibreOffice…), hay đầu vào ngoài phạm vi bản Rust làm trùng
    Chay(String),
    /// da_lam.KhongCoSheet
    KhongCoSheet(String),
    /// da_lam.ThieuCot
    ThieuCot(String),
    /// da_lam.DaLamLoi
    DaLam(String),
    /// OSError khi đọc / ghi một file
    Tep(PathBuf, io::Error),
    /// Loại ngoại lệ khác của Python (BadZipFile, KeyError…) + câu
    Khac(&'static str, String),
}

pub type Kq<T> = Result<T, Loi>;

/// `.map_err(tep(path))`
pub fn tep(p: &Path) -> impl FnOnce(io::Error) -> Loi + use<> {
    let p = p.to_path_buf();
    |e| Loi::Tep(p, e)
}

impl From<loi::Loi> for Loi {
    fn from(e: loi::Loi) -> Loi {
        match e {
            loi::Loi::GiaTri(cau) => Loi::GiaTri(cau),
            loi::Loi::KhongChac(vi_sao) => Loi::Chay(vi_sao.to_string()),
        }
    }
}

impl Loi {
    /// `type(e).__name__`
    pub fn ten(&self) -> &'static str {
        match self {
            Loi::GiaTri(_) => "ValueError",
            Loi::JsonHong(_) => "BrokenJson",
            Loi::Dung(_) => "SystemExit",
            Loi::Chay(_) => "RuntimeError",
            Loi::KhongCoSheet(_) => "MissingSheet",
            Loi::ThieuCot(_) => "MissingColumn",
            Loi::DaLam(_) => "DoneListError",
            Loi::Tep(_, e) => os_error(e).0,
            Loi::Khac(ten, _) => ten,
        }
    }
}

/// (lớp OSError, errno, câu) Python ném cho lỗi đọc ghi hay gặp.
fn os_error(e: &io::Error) -> (&'static str, u8, &'static str) {
    // 32 / 33: file đang bị chương trình khác giữ (Windows) — errno 13 của Python
    let bi_giu = cfg!(windows) && matches!(e.raw_os_error(), Some(32 | 33));
    match e.kind() {
        io::ErrorKind::NotFound => ("FileNotFoundError", 2, "No such file or directory"),
        io::ErrorKind::PermissionDenied => ("PermissionError", 13, "Permission denied"),
        io::ErrorKind::IsADirectory => ("IsADirectoryError", 21, "Is a directory"),
        io::ErrorKind::AlreadyExists => ("FileExistsError", 17, "File exists"),
        _ if bi_giu => ("PermissionError", 13, "Permission denied"),
        _ => ("OSError", 0, ""),
    }
}

impl fmt::Display for Loi {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Loi::GiaTri(c)
            | Loi::JsonHong(c)
            | Loi::Dung(c)
            | Loi::Chay(c)
            | Loi::KhongCoSheet(c)
            | Loi::ThieuCot(c)
            | Loi::DaLam(c)
            | Loi::Khac(_, c) => f.write_str(c),
            Loi::Tep(p, e) => match os_error(e) {
                (_, 0, _) => write!(f, "{e}: {}", repr_chu(&p.to_string_lossy())),
                (_, so, cau) => write!(f, "[Errno {so}] {cau}: {}", repr_chu(&p.to_string_lossy())),
            },
        }
    }
}

impl std::error::Error for Loi {}
