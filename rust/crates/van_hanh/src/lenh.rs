//! Gọi lệnh hệ thống như `subprocess.run` của bản Python: cùng dòng lệnh, `check=True` → `CalledProcessError` cùng câu, hết giờ →
//! `TimeoutExpired`, không chạy được → `FileNotFoundError` / `PermissionError` / `OSError`.

use std::io::{Read, Write};
use std::path::Path;
use std::process::{Child, Command, Stdio};
use std::time::{Duration, Instant};

use crate::loi::{Kq, Loi};
use crate::py;

/// Kết quả một lần chạy (`CompletedProcess`): mã thoát kiểu Python (âm khi chết vì tín hiệu).
pub struct Xong {
    pub ma: i32,
    pub ra: Vec<u8>,
    pub loi: Vec<u8>,
}

impl Xong {
    /// `r.stdout` với `text=True` (UTF-8 chặt; sai mã thì lỗi như Python)
    pub fn ra_chu(&self) -> Kq<String> {
        String::from_utf8(self.ra.clone())
            .map_err(|_| Loi::nem("UnicodeDecodeError", "'utf-8' codec can't decode bytes"))
            .map(|s| s.replace("\r\n", "\n").replace('\r', "\n"))
    }
}

pub fn ds(lenh: &[&str]) -> Vec<String> {
    lenh.iter().map(|s| s.to_string()).collect()
}

fn lenh_os(lenh: &[String]) -> Kq<Command> {
    let Some((dau, sau)) = lenh.split_first() else {
        return Err(Loi::nem("IndexError", "list index out of range"));
    };
    let mut c = Command::new(dau);
    c.args(sau);
    Ok(c)
}

fn loi_chay(e: &std::io::Error, lenh: &[String]) -> Loi {
    Loi::os(e, lenh.first().map(String::as_str))
}

/// Mã thoát kiểu Python: âm số hiệu tín hiệu khi chết vì tín hiệu.
pub fn ma_py(s: std::process::ExitStatus) -> i32 {
    if let Some(m) = s.code() {
        return m;
    }
    #[cfg(unix)]
    {
        use std::os::unix::process::ExitStatusExt;
        if let Some(t) = s.signal() {
            return -t;
        }
    }
    -1
}

/// Câu của `CalledProcessError`.
pub fn cau_loi_lenh(lenh: &[String], ma: i32) -> String {
    if ma < 0 {
        const TEN: [(i32, &str); 6] = [
            (1, "SIGHUP"),
            (2, "SIGINT"),
            (6, "SIGABRT"),
            (9, "SIGKILL"),
            (11, "SIGSEGV"),
            (15, "SIGTERM"),
        ];
        let ten = TEN.iter().find(|(n, _)| *n == -ma).map_or("unknown signal", |(_, t)| t);
        format!("Command '{}' died with <Signals.{ten}: {}>.", py::repr_ds(lenh), -ma)
    } else {
        format!("Command '{}' returned non-zero exit status {ma}.", py::repr_ds(lenh))
    }
}

/// `subprocess.run(lenh, check=True)` (stdout, stderr đi thẳng ra như Python không bắt)
pub fn chay(lenh: &[String]) -> Kq<()> {
    let s = lenh_os(lenh)?.status().map_err(|e| loi_chay(&e, lenh))?;
    let ma = ma_py(s);
    if ma != 0 {
        return Err(Loi::nem("CalledProcessError", cau_loi_lenh(lenh, ma)));
    }
    Ok(())
}

/// `subprocess.run(lenh).returncode` (không kiểm)
pub fn ma(lenh: &[String]) -> Kq<i32> {
    lenh_os(lenh)?.status().map(ma_py).map_err(|e| loi_chay(&e, lenh))
}

/// `subprocess.run(lenh, check=True, stdout=<file>)`: ra ghi thẳng vào file.
pub fn chay_ra_tep(lenh: &[String], ra: &Path) -> Kq<()> {
    let f = std::fs::File::create(ra).map_err(|e| Loi::os(&e, Some(&ra.to_string_lossy())))?;
    let mut c = lenh_os(lenh)?;
    c.stdout(f);
    let ma = c.status().map(ma_py).map_err(|e| loi_chay(&e, lenh))?;
    if ma != 0 {
        return Err(Loi::nem("CalledProcessError", cau_loi_lenh(lenh, ma)));
    }
    Ok(())
}

/// `subprocess.run(lenh, check=True, stdin=<file>)`
pub fn chay_vao_tep(lenh: &[String], vao: &Path) -> Kq<()> {
    let mut c = lenh_os(lenh)?;
    c.stdin(std::fs::File::open(vao).map_err(|e| Loi::os(&e, Some(&vao.to_string_lossy())))?);
    let ma = c.status().map(ma_py).map_err(|e| loi_chay(&e, lenh))?;
    if ma != 0 {
        return Err(Loi::nem("CalledProcessError", cau_loi_lenh(lenh, ma)));
    }
    Ok(())
}

/// `subprocess.run(lenh, check=True, stdin=<file>, capture_output=True, text=True)`: stdin là file, bắt stdout/stderr.
pub fn bat_vao_tep(lenh: &[String], vao: &Path) -> Kq<Xong> {
    let mut c = lenh_os(lenh)?;
    c.stdin(std::fs::File::open(vao).map_err(|e| Loi::os(&e, Some(&vao.to_string_lossy())))?)
        .stdout(Stdio::piped())
        .stderr(Stdio::piped());
    let mut con = c.spawn().map_err(|e| loi_chay(&e, lenh))?;
    let doc_ra = doc_nen(con.stdout.take());
    let doc_loi = doc_nen(con.stderr.take());
    let s = con.wait().map_err(|e| loi_chay(&e, lenh))?;
    let x = Xong {
        ma: ma_py(s),
        ra: doc_ra.join().unwrap_or_default(),
        loi: doc_loi.join().unwrap_or_default(),
    };
    if x.ma != 0 {
        return Err(Loi::nem("CalledProcessError", cau_loi_lenh(lenh, x.ma)));
    }
    Ok(x)
}

/// Tùy chọn của `bat`.
#[derive(Default)]
pub struct TuyChon<'a> {
    pub kiem: bool,
    pub han: Option<f64>,
    pub cwd: Option<&'a Path>,
    pub env_them: Vec<(String, String)>,
}

/// `subprocess.run(lenh, capture_output=True, …)`
pub fn bat(lenh: &[String], tc: TuyChon) -> Kq<Xong> {
    let mut c = lenh_os(lenh)?;
    c.stdin(Stdio::null()).stdout(Stdio::piped()).stderr(Stdio::piped());
    if let Some(d) = tc.cwd {
        c.current_dir(d);
    }
    for (k, v) in &tc.env_them {
        c.env(k, v);
    }
    let mut con = c.spawn().map_err(|e| match tc.cwd {
        // Python: cwd không có → lỗi mang tên thư mục
        Some(d) if !d.is_dir() => Loi::os(&e, Some(&d.to_string_lossy())),
        _ => loi_chay(&e, lenh),
    })?;
    let doc_ra = doc_nen(con.stdout.take());
    let doc_loi = doc_nen(con.stderr.take());
    let trang_thai = match tc.han {
        None => con.wait().map_err(|e| loi_chay(&e, lenh))?,
        Some(h) => match cho_han(&mut con, h) {
            Some(s) => s,
            None => {
                let _ = con.kill();
                let _ = con.wait();
                return Err(Loi::nem(
                    "TimeoutExpired",
                    format!("Command '{}' timed out after {} seconds", py::repr_ds(lenh), so_gon(h)),
                ));
            }
        },
    };
    let x = Xong {
        ma: ma_py(trang_thai),
        ra: doc_ra.join().unwrap_or_default(),
        loi: doc_loi.join().unwrap_or_default(),
    };
    if tc.kiem && x.ma != 0 {
        return Err(Loi::nem("CalledProcessError", cau_loi_lenh(lenh, x.ma)));
    }
    Ok(x)
}

/// Số giây in như Python in giá trị truyền vào (`120`, `0.5`).
fn so_gon(h: f64) -> String {
    if h.fract() == 0.0 {
        format!("{}", h as i64)
    } else {
        py::repr_f64(h)
    }
}

fn doc_nen<R: Read + Send + 'static>(r: Option<R>) -> std::thread::JoinHandle<Vec<u8>> {
    std::thread::spawn(move || {
        let mut b = Vec::new();
        if let Some(mut r) = r {
            let _ = r.read_to_end(&mut b);
        }
        b
    })
}

/// Chờ tiến trình con tối đa `han` giây.
pub fn cho_han(con: &mut Child, han: f64) -> Option<std::process::ExitStatus> {
    let het = Instant::now() + Duration::from_secs_f64(han.max(0.0));
    loop {
        match con.try_wait() {
            Ok(Some(s)) => return Some(s),
            Ok(None) if Instant::now() < het => std::thread::sleep(Duration::from_millis(20)),
            _ => return None,
        }
    }
}

/// Ghi dữ liệu vào stdin một tiến trình rồi lấy stdout (cho `openssl x509`).
pub fn qua_ong(lenh: &[String], vao: &[u8], han: f64) -> Kq<Xong> {
    let mut c = lenh_os(lenh)?;
    c.stdin(Stdio::piped()).stdout(Stdio::piped()).stderr(Stdio::piped());
    let mut con = c.spawn().map_err(|e| loi_chay(&e, lenh))?;
    if let Some(mut v) = con.stdin.take() {
        let _ = v.write_all(vao);
    }
    let doc_ra = doc_nen(con.stdout.take());
    let doc_loi = doc_nen(con.stderr.take());
    let Some(s) = cho_han(&mut con, han) else {
        let _ = con.kill();
        let _ = con.wait();
        return Err(Loi::nem("TimeoutExpired", format!("Command '{}' timed out", py::repr_ds(lenh))));
    };
    Ok(Xong {
        ma: ma_py(s),
        ra: doc_ra.join().unwrap_or_default(),
        loi: doc_loi.join().unwrap_or_default(),
    })
}
