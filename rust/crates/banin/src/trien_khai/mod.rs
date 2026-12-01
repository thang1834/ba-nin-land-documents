//! Ba script chạy ở MÁY QUẢN TRỊ để đưa bản lên máy chủ trung tâm và phát hành app (GĐ6, docs/quan-tri-may-chu.md, docs/app-windows.md
//! mục 5d): `banin dua-len` = `trung_tam/trien_khai/dua_len.py`, `banin phat-hanh-app` = `phat_hanh_app.py`, `banin phat-hanh-android` =
//! `phat_hanh_android.py`. Cùng tham số, cùng dòng in, cùng mã thoát, cùng chuỗi lệnh ssh / scp / gh / git / npm / gradlew gửi đi (từng
//! đối số), cùng nội dung tệp chép lên máy chủ (gói mã do `git archive` làm; bộ Rust: tar trùng từng byte trước khi nén; ban.json trùng
//! trừ giờ `luc`).
//!
//! Nhường bản Python (mã 75): tham số khác dạng đủ, đầu vào mà bản Python sẽ báo bằng traceback (file khóa / Cargo.toml không đọc được,
//! không có chương trình ssh / scp / gh, google_client.json dạng lạ, bộ Rust có liên kết / tên lạ…) — xét trước khi gọi lệnh ngoài nào.
//! Gặp dạng chưa chắc sau khi đã gọi lệnh ngoài (phản hồi gh dạng lạ…) thì in một dòng ra stderr rồi thoát 75: lớp bọc chạy lại cả lượt
//! bằng Python (các lệnh đã gửi tới lúc đó chỉ đọc hay chép lại cùng tệp).

pub(crate) mod dang_nhap_drive;
mod dua_len;
mod goi_tar;
mod phat_hanh;
mod tham_so;

use std::io::Read;
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};

use cau_hinh::json::J;
use loi::py;

use crate::nhuong::{MA_NHUONG, ghi_ly_do};

/// Lệnh con và script Python cùng việc (main.rs in trong trợ giúp; scripts/lenh_rust.py LENH).
pub const LENH: [(&str, &str); 4] = [
    ("dua-len", "trung_tam/trien_khai/dua_len.py"),
    ("phat-hanh-app", "trung_tam/trien_khai/phat_hanh_app.py"),
    ("phat-hanh-android", "trung_tam/trien_khai/phat_hanh_android.py"),
    ("dang-nhap-drive", "trung_tam/trien_khai/dang_nhap_drive.py"),
];

/// Dừng lượt.
#[derive(Debug)]
pub enum Dung {
    /// nhường bản Python
    Nhuong(String),
    /// sys.exit(câu): câu ra stderr, mã 1
    Thoat(String),
    /// ngoại lệ Python không bắt: dòng cuối traceback ra stderr, mã 1
    Vo(String),
}

pub type Kq<T> = Result<T, Dung>;

fn nhuong<T>(ly_do: impl Into<String>) -> Kq<T> {
    Err(Dung::Nhuong(ly_do.into()))
}

/// `banin <lệnh> <tham số>` của ba lệnh này → mã thoát.
pub fn main(ten: &str, argv: &[String]) -> u8 {
    let mut nx = Ngoai::default();
    let kq = match ten {
        "dua-len" => dua_len::chay(argv, &mut nx),
        "phat-hanh-app" => phat_hanh::chay_app(argv, &mut nx),
        "dang-nhap-drive" => dang_nhap_drive::chay(argv, &mut nx),
        _ => phat_hanh::chay_android(argv, &mut nx),
    };
    match kq {
        Ok(()) => 0,
        Err(Dung::Thoat(cau) | Dung::Vo(cau)) => {
            eprintln!("{cau}");
            1
        }
        Err(Dung::Nhuong(ly_do)) => {
            if nx.da_goi {
                eprintln!("banin {ten}: dạng chưa chắc giữa lượt ({ly_do}) — nhường bản Python chạy lại cả lượt");
            }
            ghi_ly_do(ten, &ly_do);
            MA_NHUONG
        }
    }
}

/// Lệnh ngoài đã gọi tới đâu (nhường sau đó thì báo ra stderr).
#[derive(Default)]
pub struct Ngoai {
    pub da_goi: bool,
}

/// Mã thoát của tiến trình con như `returncode` của Python (Windows: số không dấu; Unix: chết vì tín hiệu N → -N).
fn ma_thoat(s: std::process::ExitStatus) -> Option<i64> {
    #[cfg(windows)]
    {
        s.code().map(|c| i64::from(u32::from_ne_bytes(c.to_ne_bytes())))
    }
    #[cfg(unix)]
    {
        use std::os::unix::process::ExitStatusExt;
        s.code().map(i64::from).or_else(|| s.signal().map(|n| -i64::from(n)))
    }
    #[cfg(not(any(windows, unix)))]
    {
        s.code().map(i64::from)
    }
}

/// Chữ chế độ văn bản của Python (universal newlines): "\r\n" / "\r" → "\n".
fn van_ban(s: &str) -> String {
    s.replace("\r\n", "\n").replace('\r', "\n")
}

impl Ngoai {
    /// `subprocess.run(lenh, input=vao)` (stdout / stderr chung với tiến trình này) → mã thoát như `returncode`; không chạy được → nhường.
    pub fn goi_vao(&mut self, lenh: &[String], vao: &[u8]) -> Kq<i64> {
        let (dau, sau) = lenh.split_first().map_or(("", &[][..]), |(d, s)| (d.as_str(), s));
        let mut c = Command::new(dau);
        c.args(sau).stdin(Stdio::piped());
        let Ok(mut con) = c.spawn() else {
            return nhuong(format!("không chạy được {dau}"));
        };
        self.da_goi = true;
        if let Some(mut vao_con) = con.stdin.take() {
            use std::io::Write;
            let _ = vao_con.write_all(vao);
        }
        let s = con.wait().map_err(|e| Dung::Vo(format!("OSError: {e}")))?;
        Ok(ma_thoat(s).unwrap_or(-1))
    }

    /// `subprocess.run(lenh, cwd=…, env=…[, capture_output=True, text=True])` → (mã thoát, chữ stdout; chết vì tín hiệu N: -N như
    /// Python — không nhường, vì sau lệnh ssh cuối nhường là chạy lại cả lượt đưa bản lên). Không chạy được (không có chương trình…:
    /// Python ném FileNotFoundError) → nhường.
    pub fn goi(&mut self, lenh: &[String], cwd: Option<&Path>, env: &[(&str, String)], bat: bool) -> Kq<(i64, String)> {
        let (dau, sau) = lenh.split_first().map_or(("", &[][..]), |(d, s)| (d.as_str(), s));
        let mut c = Command::new(dau);
        c.args(sau);
        if let Some(d) = cwd {
            c.current_dir(d);
        }
        for (k, v) in env {
            c.env(k, v);
        }
        let ra = if bat {
            c.stdin(Stdio::inherit()).stdout(Stdio::piped()).stderr(Stdio::piped());
            match c.spawn() {
                Ok(mut con) => {
                    self.da_goi = true;
                    let mut b = Vec::new();
                    // stderr đọc ở luồng riêng (ống đầy thì con treo)
                    let loi = con.stderr.take().map(|mut e| {
                        std::thread::spawn(move || {
                            let mut x = Vec::new();
                            let _ = e.read_to_end(&mut x);
                        })
                    });
                    if let Some(mut o) = con.stdout.take() {
                        let _ = o.read_to_end(&mut b);
                    }
                    if let Some(l) = loi {
                        let _ = l.join();
                    }
                    con.wait().map(|s| (s, b))
                }
                Err(e) => Err(e),
            }
        } else {
            c.status().map(|s| (s, Vec::new()))
        };
        let (s, b) = match ra {
            Ok(x) => {
                self.da_goi = true;
                x
            }
            Err(e) => return nhuong(format!("không chạy được {dau} ({:?})", e.kind())),
        };
        let Some(ma) = ma_thoat(s) else {
            return nhuong(format!("{dau} chết vì tín hiệu"));
        };
        let chu = match String::from_utf8(b) {
            Ok(s) => van_ban(&s),
            Err(_) => return nhuong(format!("{dau} in ra chữ không phải UTF-8")),
        };
        Ok((ma, chu))
    }

    /// `subprocess.run(lenh, check=True, …)`: mã khác 0 → Err(mã).
    pub fn chay(&mut self, lenh: &[String], cwd: Option<&Path>, env: &[(&str, String)], bat: bool) -> Kq<Result<String, i64>> {
        let (ma, chu) = self.goi(lenh, cwd, env, bat)?;
        Ok(if ma == 0 { Ok(chu) } else { Err(ma) })
    }
}

/// `str(CalledProcessError)`
fn cau_called(lenh: &[String], ma: i64) -> String {
    format!("Command '{}' returned non-zero exit status {ma}.", py::repr_ds(lenh))
}

/// `shlex.quote(s)`
fn quote(s: &str) -> String {
    if s.is_empty() {
        return "''".to_string();
    }
    if s.chars().all(|c| c.is_ascii_alphanumeric() || "_@%+=:,./-".contains(c)) {
        return s.to_string();
    }
    format!("'{}'", s.replace('\'', "'\"'\"'"))
}

/// `shlex.join(lenh)`
fn shlex_join(lenh: &[String]) -> String {
    lenh.iter().map(|s| quote(s)).collect::<Vec<_>>().join(" ")
}

/// `s[:n]` (đếm ký tự)
fn dau(s: &str, n: usize) -> String {
    s.chars().take(n).collect()
}

/// `p.read_text(encoding='utf-8')`; None: không phải UTF-8 (UnicodeDecodeError).
fn doc_chu(p: &Path) -> std::io::Result<Option<String>> {
    let b = std::fs::read(p)?;
    Ok(String::from_utf8(b).ok().map(|s| van_ban(&s)))
}

/// `a == b` của Python với giá trị JSON (số so theo giá trị: 1 == 1.0 == True; thiếu khóa = None).
fn bang(a: Option<&J>, b: Option<&J>) -> bool {
    let so = |v: &J| match v {
        J::Dung(x) => Some(f64::from(u8::from(*x))),
        #[allow(clippy::cast_precision_loss)]
        J::Nguyen(n) => (n.unsigned_abs() < (1 << 53)).then_some(*n as f64),
        J::Thuc(x) => Some(*x),
        _ => None,
    };
    match (a.unwrap_or(&J::Rong), b.unwrap_or(&J::Rong)) {
        (J::Nguyen(x), J::Nguyen(y)) => x == y,
        (x, y) => match (so(x), so(y)) {
            (Some(p), Some(q)) => p == q,
            _ => x == y,
        },
    }
}

/// Tên kiểu Python của một giá trị JSON (`type(v).__name__`).
fn ten_kieu(v: &J) -> &'static str {
    match v {
        J::Rong => "NoneType",
        J::Dung(_) => "bool",
        J::Nguyen(_) | J::Lon(_) => "int",
        J::Thuc(_) => "float",
        J::Chu(_) => "str",
        J::Ds(_) => "list",
        J::Tu(_) => "dict",
    }
}

/// Thư mục tạm (`tempfile.TemporaryDirectory()`), xóa khi ra khỏi phạm vi.
struct ThuMucTam(PathBuf);

impl ThuMucTam {
    fn moi() -> Kq<ThuMucTam> {
        let goc = std::env::temp_dir();
        let hat = std::time::SystemTime::now()
            .duration_since(std::time::UNIX_EPOCH)
            .map_or(0, |d| d.as_nanos());
        let chu: Vec<char> = "abcdefghijklmnopqrstuvwxyz0123456789_".chars().collect();
        for lan in 0..100u128 {
            let mut x = hat
                .wrapping_mul(6_364_136_223_846_793_005)
                .wrapping_add(u128::from(std::process::id()) + lan * 7919);
            let mut ten = String::from("tmp");
            for _ in 0..8 {
                let i = usize::try_from(x % 37).unwrap_or(0);
                ten.push(chu.get(i).copied().unwrap_or('x'));
                x /= 37;
            }
            let d = goc.join(ten);
            match std::fs::create_dir(&d) {
                Ok(()) => return Ok(ThuMucTam(d)),
                Err(e) if e.kind() == std::io::ErrorKind::AlreadyExists => {}
                Err(e) => return nhuong(format!("không tạo được thư mục tạm ({:?})", e.kind())),
            }
        }
        nhuong("không tạo được thư mục tạm")
    }
}

impl Drop for ThuMucTam {
    fn drop(&mut self) {
        let _ = std::fs::remove_dir_all(&self.0);
    }
}

/// Có chương trình `ten` trên PATH (Windows: `ten.exe`) — xét trước để nhường khi bản Python sẽ báo FileNotFoundError.
fn co_tren_path(ten: &str) -> bool {
    let tep = if cfg!(windows) { format!("{ten}.exe") } else { ten.to_string() };
    std::env::var_os("PATH")
        .map(|p| std::env::split_paths(&p).any(|d| d.join(&tep).is_file()))
        .unwrap_or(false)
        || cfg!(windows) && std::env::var_os("SystemRoot").is_some_and(|r| Path::new(&r).join("System32").join(&tep).is_file())
}

/// Giờ máy dạng `datetime.now().astimezone().isoformat(timespec='seconds')`.
fn luc_bay_gio() -> String {
    chrono::Local::now().format("%Y-%m-%dT%H:%M:%S%:z").to_string()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn shlex_nhu_python() {
        let l: Vec<String> = [
            "ssh",
            "-i",
            "a b",
            "u@m",
            "x'y",
            "",
            "repos/{owner}",
            "if command -v x; then y; fi",
            "Bộ",
        ]
        .iter()
        .map(|s| s.to_string())
        .collect();
        assert_eq!(
            shlex_join(&l),
            "ssh -i 'a b' u@m 'x'\"'\"'y' '' 'repos/{owner}' 'if command -v x; then y; fi' 'Bộ'"
        );
    }

    #[test]
    fn so_sanh_nhu_python() {
        assert!(bang(Some(&J::Nguyen(3)), Some(&J::Thuc(3.0))));
        assert!(bang(None, Some(&J::Rong)) && bang(None, None));
        assert!(bang(Some(&J::Dung(true)), Some(&J::Nguyen(1))));
        assert!(!bang(Some(&J::Chu("1".into())), Some(&J::Nguyen(1))));
    }

    #[cfg(unix)]
    #[test]
    fn chet_vi_tin_hieu_la_ma_am_nhu_python() {
        let l: Vec<String> = ["sh", "-c", "kill -TERM $$"].iter().map(|s| s.to_string()).collect();
        assert!(matches!(Ngoai::default().goi(&l, None, &[], false), Ok((-15, _))));
    }

    #[test]
    fn cau_loi_lenh() {
        let l = vec!["gh".to_string(), "run".to_string(), r"C:\t\a".to_string()];
        assert_eq!(
            cau_called(&l, 1),
            r"Command '['gh', 'run', 'C:\\t\\a']' returned non-zero exit status 1."
        );
        assert_eq!(dau("ăâđ12345678901", 4), "ăâđ1");
    }
}
