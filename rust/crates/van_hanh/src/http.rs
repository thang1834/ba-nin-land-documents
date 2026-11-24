//! HTTP / HTTPS qua `curl` của máy (không crate TLS: rustls cần ring / aws-lc dựng mã C, hỏng dựng musl tĩnh). Header bí mật
//! (`Authorization`) và thân yêu cầu đi qua file 600 trong thư mục tạm riêng, không lên dòng lệnh (/proc/<pid>/cmdline ai cũng đọc).
//!
//! Hết giờ như `requests(timeout=(kết nối, đọc))`: `--connect-timeout` và `--speed-limit 1 --speed-time <đọc>` (dừng khi quá chừng
//! đó giây không nhận / gửi được byte nào). Lỗi mạng mang tên lớp lỗi của requests (`ConnectionError`, `ConnectTimeout`,
//! `ReadTimeout`, `SSLError`, `ChunkedEncodingError`) vì tên vào câu báo của bản Python.

use std::fs;
use std::io::Write;
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};
use std::sync::OnceLock;
use std::sync::atomic::{AtomicU64, Ordering};

use crate::moi;

/// Thân yêu cầu
pub enum Than<'a> {
    Khong,
    Byte(&'a [u8]),
    Tep(&'a Path),
}

pub struct YeuCau<'a> {
    pub method: &'a str,
    pub url: String,
    pub header: Vec<(String, String)>,
    pub than: Than<'a>,
    pub ket_noi: f64,
    pub doc: f64,
    /// requests theo chuyển hướng (GET)
    pub theo: bool,
}

impl<'a> YeuCau<'a> {
    pub fn new(method: &'a str, url: impl Into<String>, han: (f64, f64)) -> YeuCau<'a> {
        YeuCau {
            method,
            url: url.into(),
            header: Vec::new(),
            than: Than::Khong,
            ket_noi: han.0,
            doc: han.1,
            theo: method == "GET",
        }
    }

    pub fn header(mut self, k: &str, v: impl Into<String>) -> Self {
        self.header.push((k.to_string(), v.into()));
        self
    }

    pub fn than(mut self, t: Than<'a>) -> Self {
        self.than = t;
        self
    }
}

#[derive(Debug, Clone)]
pub struct PhanHoi {
    pub ma: u16,
    pub header: Vec<(String, String)>,
    pub than: Vec<u8>,
}

impl PhanHoi {
    pub fn lay_header(&self, k: &str) -> Option<&str> {
        self.header
            .iter()
            .rev()
            .find(|(x, _)| x.eq_ignore_ascii_case(k))
            .map(|(_, v)| v.as_str())
    }

    pub fn chu(&self) -> String {
        String::from_utf8_lossy(&self.than).into_owned()
    }

    /// `r.ok`
    pub fn ok(&self) -> bool {
        self.ma < 400
    }
}

/// Lỗi mạng: tên lớp lỗi requests + chi tiết (câu của curl). `phan_hoi`: đã nhận header (đứt giữa lúc nhận thân).
#[derive(Debug)]
pub struct LoiMang {
    pub kieu: String,
    pub chi_tiet: String,
    pub phan_hoi: Option<PhanHoi>,
}

impl std::fmt::Display for LoiMang {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        write!(f, "{}", self.chi_tiet)
    }
}

static DEM: AtomicU64 = AtomicU64::new(0);

static THU_MUC: OnceLock<Option<PathBuf>> = OnceLock::new();

/// Thư mục tạm riêng của tiến trình: tên ngẫu nhiên, tạo độc quyền (mkdir không theo thư mục / liên kết đã có — người dùng khác của
/// máy không đặt sẵn được để đọc token), 700; xóa khi thoát qua `don_dep`.
fn thu_muc_tam() -> std::io::Result<PathBuf> {
    THU_MUC
        .get_or_init(|| {
            (0..100).find_map(|_| {
                let d = std::env::temp_dir().join(format!("banin-van-hanh-{}", moi::chuoi_ngau_nhien(16)));
                let mut b = fs::DirBuilder::new();
                moi::dat_mode_thu_muc(&mut b, 0o700);
                b.create(&d).ok().map(|_| d)
            })
        })
        .clone()
        .ok_or_else(|| std::io::Error::other("không tạo được thư mục tạm riêng"))
}

pub fn don_dep() {
    if let Some(Some(d)) = THU_MUC.get() {
        let _ = fs::remove_dir_all(d);
    }
}

fn tep_rieng(ten: &str) -> std::io::Result<PathBuf> {
    let n = DEM.fetch_add(1, Ordering::Relaxed);
    Ok(thu_muc_tam()?.join(format!("{n}-{ten}")))
}

/// Ghi file mới trong thư mục tạm riêng (600, `create_new`: không đi theo file / liên kết có sẵn); ghi lại cùng tên thì xóa trước.
fn ghi_rieng(p: &Path, b: &[u8]) -> std::io::Result<()> {
    let _ = fs::remove_file(p);
    let mut o = fs::OpenOptions::new();
    o.write(true).create_new(true);
    #[cfg(unix)]
    {
        use std::os::unix::fs::OpenOptionsExt;
        o.mode(0o600);
    }
    o.open(p)?.write_all(b)
}

/// Chuỗi trong file cấu hình curl (`-K`): trong nháy kép, thoát `\` và `"`.
fn nhay(s: &str) -> String {
    format!("\"{}\"", s.replace('\\', "\\\\").replace('"', "\\\"").replace(['\n', '\r'], " "))
}

fn loi_mang(kieu: &str, chi_tiet: impl Into<String>) -> LoiMang {
    LoiMang {
        kieu: kieu.into(),
        chi_tiet: chi_tiet.into(),
        phan_hoi: None,
    }
}

/// Tên lớp lỗi requests ứng với mã thoát curl.
fn kieu_loi(ma: i32, da_noi: bool) -> &'static str {
    match ma {
        28 if da_noi => "ReadTimeout",
        28 => "ConnectTimeout",
        35 | 51 | 53 | 54 | 58 | 59 | 60 | 64 | 66 | 77 | 80 | 82 | 83 | 90 | 91 => "SSLError",
        3 => "InvalidURL",
        1 => "InvalidSchema",
        _ => "ConnectionError",
    }
}

/// Header của phản hồi cuối (khi theo chuyển hướng curl ghi nhiều khối).
fn doc_header(s: &str) -> (Option<u16>, Vec<(String, String)>) {
    let mut ma = None;
    let mut hd = Vec::new();
    for dong in s.split("\r\n").flat_map(|d| d.split('\n')) {
        if dong.starts_with("HTTP/") {
            ma = dong.split_whitespace().nth(1).and_then(|x| x.parse().ok());
            hd.clear();
        } else if let Some((k, v)) = dong.split_once(':') {
            hd.push((k.trim().to_string(), v.trim().to_string()));
        }
    }
    (ma, hd)
}

/// Gửi một yêu cầu. Thân phản hồi: `ra_tep` có thì ghi vào đó (tải về lớn), không thì giữ trong bộ nhớ.
pub fn gui(yc: &YeuCau, ra_tep: Option<&Path>) -> Result<PhanHoi, LoiMang> {
    let loi_io = |e: std::io::Error| loi_mang("ConnectionError", format!("không ghi được file tạm: {e}"));
    let cfg = tep_rieng("curl.cfg").map_err(loi_io)?;
    let hd = tep_rieng("header").map_err(loi_io)?;
    let than_ra = match ra_tep {
        Some(p) => p.to_path_buf(),
        None => tep_rieng("than").map_err(loi_io)?,
    };
    let mut cau_hinh = String::new();
    for (k, v) in &yc.header {
        cau_hinh.push_str(&format!("header = {}\n", nhay(&format!("{k}: {v}"))));
    }
    // curl tự thêm `Content-Type: application/x-www-form-urlencoded` cho --data-binary và `Expect: 100-continue` cho thân lớn;
    // requests không gửi hai thứ đó khi không đặt
    if !yc.header.iter().any(|(k, _)| k.eq_ignore_ascii_case("content-type")) && !matches!(yc.than, Than::Khong) {
        cau_hinh.push_str("header = \"Content-Type:\"\n");
    }
    cau_hinh.push_str("header = \"Expect:\"\n");
    cau_hinh.push_str(&format!("url = {}\n", nhay(&yc.url)));
    let tep_than = match &yc.than {
        Than::Khong => None,
        Than::Byte(b) => {
            let p = tep_rieng("vao").map_err(loi_io)?;
            ghi_rieng(&p, b).map_err(loi_io)?;
            Some(p)
        }
        Than::Tep(p) => Some(p.to_path_buf()),
    };
    if let Some(p) = &tep_than {
        cau_hinh.push_str(&format!("data-binary = {}\n", nhay(&format!("@{}", p.to_string_lossy()))));
    }
    ghi_rieng(&cfg, cau_hinh.as_bytes()).map_err(loi_io)?;
    let mut c = Command::new("curl");
    c.args(["-sS", "-g", "-K"])
        .arg(&cfg)
        .args(["-X", yc.method, "-D"])
        .arg(&hd)
        .arg("-o")
        .arg(&than_ra);
    c.args(["-w", "%{http_code} %{time_connect}", "--connect-timeout"])
        .arg(format!("{}", yc.ket_noi));
    c.args(["--speed-limit", "1", "--speed-time"])
        .arg(format!("{}", yc.doc.ceil().max(1.0) as u64));
    if yc.theo {
        c.args(["-L", "--max-redirs", "30"]);
    }
    if matches!(yc.than, Than::Khong) && yc.method != "GET" && yc.method != "HEAD" {
        c.arg("--data-binary").arg("");
    }
    c.stdin(Stdio::null()).stdout(Stdio::piped()).stderr(Stdio::piped());
    let ra = c.output();
    let _ = fs::remove_file(&cfg);
    if let (Than::Byte(_), Some(p)) = (&yc.than, &tep_than) {
        let _ = fs::remove_file(p);
    }
    let ra = match ra {
        Ok(r) => r,
        Err(e) => {
            let _ = fs::remove_file(&hd);
            return Err(loi_mang("ConnectionError", format!("không chạy được curl: {e}")));
        }
    };
    let w = String::from_utf8_lossy(&ra.stdout).into_owned();
    let da_noi = w
        .split_whitespace()
        .nth(1)
        .and_then(|x| x.parse::<f64>().ok())
        .is_some_and(|t| t > 0.0);
    let (ma_hd, header) = doc_header(&fs::read_to_string(&hd).unwrap_or_default());
    let _ = fs::remove_file(&hd);
    let than = if ra_tep.is_some() {
        Vec::new()
    } else {
        let b = fs::read(&than_ra).unwrap_or_default();
        let _ = fs::remove_file(&than_ra);
        b
    };
    let ma_curl = ra.status.code().unwrap_or(-1);
    let phan_hoi = ma_hd.map(|ma| PhanHoi { ma, header, than });
    if ma_curl != 0 {
        let chi_tiet = moi_dong(&String::from_utf8_lossy(&ra.stderr));
        // đứt sau khi đã nhận header: lỗi khi đang đọc thân (requests: ChunkedEncodingError / ConnectionError)
        let kieu = if phan_hoi.is_some() && matches!(ma_curl, 18 | 56) {
            "ChunkedEncodingError"
        } else {
            kieu_loi(ma_curl, da_noi)
        };
        return Err(LoiMang {
            kieu: kieu.into(),
            chi_tiet: if chi_tiet.is_empty() {
                format!("curl thoát mã {ma_curl}")
            } else {
                chi_tiet
            },
            phan_hoi,
        });
    }
    phan_hoi.ok_or_else(|| loi_mang("ConnectionError", "không đọc được phản hồi"))
}

fn moi_dong(s: &str) -> String {
    s.split_whitespace().collect::<Vec<_>>().join(" ")
}

/// `urllib.parse.urlencode(params)`
pub fn ma_hoa(params: &[(&str, &str)]) -> String {
    let mut s = form_urlencoded::Serializer::new(String::new());
    for (k, v) in params {
        s.append_pair(k, v);
    }
    s.finish()
}

pub fn url(goc: &str, params: &[(&str, &str)]) -> String {
    if params.is_empty() {
        goc.to_string()
    } else {
        format!("{goc}?{}", ma_hoa(params))
    }
}

/// Đường dẫn file tạm riêng (cho thân tải lên ghép sẵn)
pub fn tep_tam(ten: &str) -> std::io::Result<PathBuf> {
    tep_rieng(ten)
}

pub fn ghi_tep_rieng(p: &Path, b: &[u8]) -> std::io::Result<()> {
    ghi_rieng(p, b)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn header_khoi_cuoi() {
        let (ma, hd) = doc_header("HTTP/1.1 302 Found\r\nLocation: x\r\n\r\nHTTP/1.1 200 OK\r\nX-Banin-Cua: rust\r\n\r\n");
        assert_eq!(ma, Some(200));
        assert_eq!(hd, vec![("X-Banin-Cua".to_string(), "rust".to_string())]);
        assert_eq!(nhay("a\"b\\c"), "\"a\\\"b\\\\c\"");
        assert_eq!(
            ma_hoa(&[("q", "'x' in parents"), ("f", "a,b(c)")]),
            "q=%27x%27+in+parents&f=a%2Cb%28c%29"
        );
    }
}
