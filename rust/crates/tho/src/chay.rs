//! Chạy script của một việc (`tho.chay_script`): Python của dự án `-X utf8 <script> …` trên vùng tạm (GTDD_DATA_ROOT), đọc từng dòng
//! stdout + stderr (xuống dòng kiểu text mode: "\r\n", "\r", "\n"), đưa vào nhật ký trực tiếp của [`GiuViec`]; mất việc → dừng cả cây
//! tiến trình (`taskkill /T /F`). Script đã có lệnh `banin` (scripts/lenh_rust.py: BANIN_LENH_RUST + BANIN_LENH_RUST_TEP) thì chạy lệnh
//! Rust qua lớp bọc nhường mã 75 như máy làm việc của máy chủ.

use std::ffi::OsString;
use std::io::Read;
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};
use std::sync::Arc;
use std::sync::atomic::{AtomicBool, Ordering};

use cau_hinh::tep;

use crate::giu_viec::GiuViec;
use crate::may_chu::{Kq, Loi};
use crate::nhat_ky;

/// Biến (chỉ để thử): file .py chạy THAY script của việc — `python -X utf8 <file> <đối số gốc…>`, như test Python thay `chay`.
pub const BIEN_THAY_LENH: &str = "BANIN_THO_THAY_LENH";
/// Python chạy script (mặc định: .venv\Scripts\python.exe của dự án, không có thì `python` trong PATH)
pub const BIEN_PYTHON: &str = "BANIN_PYTHON";

const CREATE_NEW_PROCESS_GROUP: u32 = 0x0000_0200;
pub const CREATE_NO_WINDOW: u32 = 0x0800_0000;

/// Gốc dự án (thư mục có data/templates — chỗ scripts/, trung_tam/): biến BANIN_GOC, không có thì tìm từ thư mục đang chạy rồi từ
/// file chạy (như crate `cau_hinh`).
pub fn goc_du_an() -> PathBuf {
    if let Some(g) = std::env::var_os("BANIN_GOC").filter(|g| !g.is_empty()) {
        return tep::that(Path::new(&g));
    }
    for bat_dau in [std::env::current_dir(), std::env::current_exe()].into_iter().flatten() {
        if let Some(g) = bat_dau.ancestors().find(|g| g.join("data").join("templates").is_dir()) {
            return tep::that(g);
        }
    }
    std::env::current_dir()
        .map(|d| tep::that(&d))
        .unwrap_or_else(|_| PathBuf::from("."))
}

pub fn python(goc: &Path) -> OsString {
    if let Some(p) = std::env::var_os(BIEN_PYTHON).filter(|p| !p.is_empty()) {
        return p;
    }
    let venv = goc.join(".venv").join("Scripts").join("python.exe");
    if venv.is_file() {
        venv.into_os_string()
    } else {
        OsString::from("python")
    }
}

/// Dòng lệnh của một việc: phần sau `python -X utf8`, hay nhị phân chạy thẳng.
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum Lenh {
    Python(Vec<String>),
    Exe(Vec<String>),
}

/// script → lệnh Rust (rust/crates/banin/src/main.rs), = `lenh_rust.LENH`
const LENH_RUST: &[(&str, &str)] = &[
    ("0_kiem_tra.py", "buoc-0"),
    ("1_process_land_data.py", "buoc-1"),
    ("2_gcn_tracker.py", "buoc-2"),
    ("tinh_trang.py", "tinh-trang"),
    ("5_export_ocr_report.py", "buoc-5"),
    ("bao_cao_ngay.py", "bao-cao-ngay"),
    ("thong_bao_kq.py", "thong-bao"),
    ("xuat_ban_do.py", "xuat-ban-do"),
    ("4_ocr_processor.py", "buoc-4"),
];
/// lệnh có thể nhường bản Python (chạy qua lớp bọc), = `lenh_rust.NHUONG`
const NHUONG: &[&str] = &["buoc-1", "buoc-2", "buoc-4", "buoc-5", "bao-cao-ngay", "xuat-ban-do"];

/// `lenh_rust.nhi_phan(ten)`: nhị phân `banin` khi lệnh đang bật và có file; bật mà thiếu file → một dòng cảnh báo.
fn nhi_phan(ten: &str) -> Option<String> {
    let bat = std::env::var("BANIN_LENH_RUST").unwrap_or_default();
    if !bat.replace(',', " ").split_whitespace().any(|x| x == ten) {
        return None;
    }
    let f = std::env::var("BANIN_LENH_RUST_TEP").unwrap_or_default();
    if !f.is_empty() && Path::new(&f).is_file() {
        return Some(f);
    }
    nhat_ky::ghi_ten(
        "lenh_rust",
        "WARNING",
        &format!("BANIN_LENH_RUST bật {ten} nhưng BANIN_LENH_RUST_TEP không trỏ tới file nào — chạy bản Python"),
    );
    None
}

/// `lenh_rust.lenh(script, doi_so)`: bản Rust khi lệnh của script đang bật và có nhị phân, không thì script Python.
pub fn lenh_script(goc: &Path, script: &str, doi_so: Vec<String>) -> Lenh {
    let ten_script = Path::new(script)
        .file_name()
        .map(|x| x.to_string_lossy().into_owned())
        .unwrap_or_default();
    let ten = LENH_RUST.iter().find(|(s, _)| *s == ten_script).map(|(_, l)| *l);
    match ten.and_then(|t| nhi_phan(t).map(|f| (t, f))) {
        Some((t, f)) if NHUONG.contains(&t) => {
            let boc = tep::chu(&goc.join("scripts").join("lenh_rust.py"));
            Lenh::Python([vec![boc, f, t.to_string(), script.to_string()], doi_so].concat())
        }
        Some((t, f)) => Lenh::Exe([vec![f, t.to_string()], doi_so].concat()),
        None => Lenh::Python([vec![script.to_string()], doi_so].concat()),
    }
}

/// Dòng lệnh đầy đủ (chương trình + đối số); [`BIEN_THAY_LENH`] đặt thì chạy file đó thay script.
pub fn dong_lenh(goc: &Path, lenh: &Lenh) -> Vec<OsString> {
    let mut ra = vec![python(goc), "-X".into(), "utf8".into()];
    if let Some(thay) = std::env::var_os(BIEN_THAY_LENH).filter(|x| !x.is_empty()) {
        ra.push(thay);
        let (Lenh::Python(a) | Lenh::Exe(a)) = lenh;
        ra.extend(a.iter().map(OsString::from));
        return ra;
    }
    match lenh {
        Lenh::Python(a) => ra.extend(a.iter().map(OsString::from)),
        Lenh::Exe(a) => ra = a.iter().map(OsString::from).collect(),
    }
    ra
}

/// `tho.dung_cay`: dừng tiến trình `pid` và mọi tiến trình con của nó.
pub fn dung_cay(pid: u32) {
    let mut c = Command::new("taskkill");
    c.args(["/T", "/F", "/PID", &pid.to_string()])
        .stdin(Stdio::null())
        .stdout(Stdio::null())
        .stderr(Stdio::null());
    khong_cua_so(&mut c);
    let _ = c.status();
}

#[cfg(windows)]
pub fn khong_cua_so(c: &mut Command) {
    use std::os::windows::process::CommandExt;
    c.creation_flags(CREATE_NO_WINDOW);
}

#[cfg(not(windows))]
pub fn khong_cua_so(_: &mut Command) {}

#[cfg(windows)]
fn nhom_moi(c: &mut Command) {
    use std::os::windows::process::CommandExt;
    c.creation_flags(CREATE_NEW_PROCESS_GROUP);
}

#[cfg(not(windows))]
fn nhom_moi(_: &mut Command) {}

/// Mã thoát như `Popen.returncode` (Windows: DWORD không dấu).
pub fn ma_thoat(s: std::process::ExitStatus) -> i64 {
    match s.code() {
        Some(c) if cfg!(windows) => i64::from(c as u32),
        Some(c) => i64::from(c),
        None => -9,
    }
}

/// Tách dòng như đọc ở text mode (newline=None): "\r\n", "\r", "\n" đều là xuống dòng, mỗi dòng trả về kết thúc bằng "\n". `het`:
/// không còn dữ liệu sau — phần dở thành dòng cuối (không có "\n"), "\r" cuối là xuống dòng.
pub fn tach_dong(buf: &mut Vec<u8>, het: bool) -> Vec<String> {
    let mut ra = Vec::new();
    let mut dau = 0;
    let mut i = 0;
    while i < buf.len() {
        match buf.get(i) {
            Some(b'\n') => {
                ra.push(format!("{}\n", String::from_utf8_lossy(buf.get(dau..i).unwrap_or_default())));
                i += 1;
                dau = i;
            }
            Some(b'\r') => {
                if i + 1 >= buf.len() && !het {
                    break; // chờ xem byte sau có phải "\n"
                }
                ra.push(format!("{}\n", String::from_utf8_lossy(buf.get(dau..i).unwrap_or_default())));
                i += if buf.get(i + 1) == Some(&b'\n') { 2 } else { 1 };
                dau = i;
            }
            _ => i += 1,
        }
    }
    if het && dau < buf.len() {
        ra.push(String::from_utf8_lossy(buf.get(dau..).unwrap_or_default()).into_owned());
        dau = buf.len();
    }
    buf.drain(..dau.min(buf.len()));
    ra
}

/// Chạy `lenh` trên vùng tạm `goc` (None: dữ liệu của chính máy thợ) → (mã thoát, nhật ký). Mỗi dòng (bỏ đường dẫn vùng tạm) vào
/// nhật ký trực tiếp rồi `moi_dong`. Mất việc giữa chừng → dừng cả cây.
pub fn chay_script(
    goc_du_an: &Path,
    lenh: &Lenh,
    goc: Option<&Path>,
    ma_dia_ban: &str,
    giu: &GiuViec,
    moi_dong: &mut dyn FnMut(&str),
) -> Kq<(i64, String)> {
    let dong_lenh = dong_lenh(goc_du_an, lenh);
    let Some((ct, doi_so)) = dong_lenh.split_first() else {
        return Err(Loi::Khac("lệnh rỗng".into()));
    };
    let (doc, ghi) = std::io::pipe()?;
    let ghi2 = ghi.try_clone()?;
    let mut c = Command::new(ct);
    c.args(doi_so)
        .current_dir(goc_du_an)
        .env("PYTHONIOENCODING", "utf-8")
        .env("KHO_BACKEND", "local")
        .env("PYTHONUNBUFFERED", "1")
        .stdin(Stdio::null())
        .stdout(ghi)
        .stderr(ghi2);
    if let Some(g) = goc {
        c.env("GTDD_DATA_ROOT", g).env("GTDD_DIA_BAN", ma_dia_ban);
    }
    nhom_moi(&mut c);
    let mut con = c.spawn()?;
    drop(c); // đóng đầu ghi của ống trong tiến trình này: hết dòng khi script (và con cháu) đóng
    let pid = con.id();
    let da_xong = Arc::new(AtomicBool::new(false));
    let dx = Arc::clone(&da_xong);
    giu.khi_mat(move || {
        if !dx.load(Ordering::SeqCst) {
            dung_cay(pid);
        }
    });
    let bo: Vec<String> = match goc {
        Some(g) => {
            let s = tep::chu(g);
            let mut v = vec![s.clone()];
            let s2 = s.replace('\\', "/");
            if s2 != s {
                v.push(s2);
            }
            v
        }
        None => Vec::new(),
    };
    let mut nhat = String::new();
    let mut buf = Vec::new();
    let mut khuc = vec![0u8; 64 * 1024];
    let mut doc = doc;
    loop {
        let n = match doc.read(&mut khuc) {
            Ok(n) => n,
            Err(e) if e.kind() == std::io::ErrorKind::Interrupted => continue,
            Err(_) => 0,
        };
        buf.extend_from_slice(khuc.get(..n).unwrap_or_default());
        for d in tach_dong(&mut buf, n == 0) {
            nhat.push_str(&d);
            let mut d = d;
            for x in &bo {
                d = d.replace(x.as_str(), "");
            }
            giu.ghi(&d);
            moi_dong(&d);
        }
        if n == 0 {
            break;
        }
    }
    let st = con.wait()?;
    da_xong.store(true, Ordering::SeqCst);
    Ok((ma_thoat(st), nhat))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn tach_dong_kieu_text_mode() {
        let mut b = b"X (G)\r\r\n\xe2\x9c\x85 H\r\n".to_vec();
        assert_eq!(tach_dong(&mut b, false), ["X (G)\n", "\n", "\u{2705} H\n"]);
        let mut b = b"a\r\nb\rc\nd\r".to_vec();
        assert_eq!(tach_dong(&mut b, false), ["a\n", "b\n", "c\n"]);
        assert_eq!(b, b"d\r");
        b.extend_from_slice(b"\ne");
        assert_eq!(tach_dong(&mut b, false), ["d\n"]);
        assert_eq!(tach_dong(&mut b, true), ["e"]);
        assert!(b.is_empty());
        let mut b = b"x\r".to_vec();
        assert_eq!(tach_dong(&mut b, true), ["x\n"]);
        let mut b = vec![0xffu8, b'\n'];
        assert_eq!(tach_dong(&mut b, true), ["\u{fffd}\n"]);
    }

    #[test]
    fn lenh_rust_mac_dinh_la_python() {
        let g = Path::new("C:/goc");
        // BANIN_LENH_RUST không có xuat-ban-do (mặc định) → script Python
        if std::env::var("BANIN_LENH_RUST").unwrap_or_default().contains("xuat-ban-do") {
            return;
        }
        assert_eq!(
            lenh_script(g, "C:/goc/scripts/xuat_ban_do.py", vec!["--bo".into(), "a".into()]),
            Lenh::Python(vec!["C:/goc/scripts/xuat_ban_do.py".into(), "--bo".into(), "a".into()])
        );
    }
}
