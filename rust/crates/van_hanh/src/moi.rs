//! Môi trường chạy: đường dẫn cố định của máy chủ, cấu hình `van_hanh.env`, file trạng thái JSON, quyền root.
//!
//! Chế độ thử (`BANIN_VAN_HANH_THU=<file JSON>`, chỉ test dùng): mọi đường dẫn tuyệt đối đặt dưới `goc`, gọi Google qua `google`,
//! API / cửa ở cổng `cong_api` / `cong_cua`, liên kết mềm ghi vào `<goc>/.lien_ket.json` (Windows không tạo được liên kết mềm),
//! `root` quyết định có `runuser` / `chown` hay không. Bản Python được test vá đúng các chỗ đó (tests/may_chu_trung_tam/van_hanh_thu.py).

use std::fs;
use std::path::{Path, PathBuf};

use crate::json::{self, Gt};
use crate::loi::{Kq, VaoRa};

pub const TEP_ENV: &str = "/etc/banin/van_hanh.env";
pub const TEP_TOKEN: &str = "/etc/banin/sao_luu_drive.json";
pub const THU_MUC_TT: &str = "/var/lib/banin-van-hanh";
pub const KHO_TEP: &str = "/var/lib/banin/kho_tep";
pub const TEP_ENV_TT: &str = "/etc/banin/trung_tam.env";
pub const RUST_GOC: &str = "/opt/banin/rust";
pub const TEP_RUST_ENV: &str = "/etc/banin/rust.env";
pub const TEP_CUA_TUYEN: &str = "/etc/banin/cua_tuyen.txt";
pub const CADDYFILE: &str = "/etc/caddy/Caddyfile";
pub const APP: &str = "/opt/banin/app";
pub const PY_MAY: &str = "/opt/banin/venv/bin/python";
pub const GOOGLE: &str = "https://www.googleapis.com";
pub const BIEN_THU: &str = "BANIN_VAN_HANH_THU";

pub struct Moi {
    goc: Option<PathBuf>,
    pub google: String,
    pub cong_api: u16,
    pub cong_cua: u16,
    lien_ket_gia: bool,
    root: bool,
}

impl Moi {
    pub fn doc() -> Moi {
        let thu = std::env::var_os(BIEN_THU)
            .filter(|t| !t.is_empty())
            .and_then(|t| fs::read_to_string(t).ok())
            .and_then(|s| json::loads(&s));
        let euid_root = euid() == Some(0);
        match thu {
            Some(c) => Moi {
                goc: c.lay("goc").and_then(Gt::chu).map(PathBuf::from),
                google: c
                    .lay("google")
                    .and_then(Gt::chu)
                    .unwrap_or(GOOGLE)
                    .trim_end_matches('/')
                    .to_string(),
                cong_api: c.lay("cong_api").and_then(Gt::so).map_or(8600, |x| x as u16),
                cong_cua: c.lay("cong_cua").and_then(Gt::so).map_or(8602, |x| x as u16),
                lien_ket_gia: c.lay("lien_ket_gia").is_some_and(Gt::dung),
                root: c.lay("root").map_or(euid_root, Gt::dung),
            },
            None => Moi {
                goc: None,
                google: GOOGLE.into(),
                cong_api: 8600,
                cong_cua: 8602,
                lien_ket_gia: false,
                root: euid_root,
            },
        }
    }

    pub fn che_do_thu(&self) -> bool {
        self.goc.is_some()
    }

    /// Đường dẫn tuyệt đối của máy chủ (chế độ thử: đặt dưới `goc`).
    pub fn p(&self, tuyet_doi: &str) -> PathBuf {
        match &self.goc {
            // từng thành phần: trên Windows ra dấu `\` như `Path` của Python
            Some(g) => tuyet_doi.split('/').filter(|x| !x.is_empty()).fold(g.clone(), |p, x| p.join(x)),
            None => PathBuf::from(tuyet_doi),
        }
    }

    /// `_la_root()`
    pub fn la_root(&self) -> bool {
        self.root
    }

    /// `os.geteuid() == 0` ở đầu `main` (chế độ thử coi như root)
    pub fn duoc_chay(&self) -> bool {
        self.che_do_thu() || euid() == Some(0)
    }

    // ---------- liên kết mềm ----------

    fn tep_lien_ket(&self) -> PathBuf {
        self.p("/.lien_ket.json")
    }

    fn bang_lien_ket(&self) -> Gt {
        fs::read_to_string(self.tep_lien_ket())
            .ok()
            .and_then(|s| json::loads(&s))
            .unwrap_or_else(Gt::doi)
    }

    fn khoa_lk(p: &Path) -> String {
        p.to_string_lossy().replace('\\', "/")
    }

    /// `os.readlink(p) if os.path.islink(p) else None`
    pub fn doc_lien_ket(&self, p: &Path) -> Option<String> {
        if self.lien_ket_gia {
            return self.bang_lien_ket().lay(&Self::khoa_lk(p)).and_then(Gt::chu).map(String::from);
        }
        let m = fs::symlink_metadata(p).ok()?;
        if !m.file_type().is_symlink() {
            return None;
        }
        fs::read_link(p).ok().map(|d| d.to_string_lossy().into_owned())
    }

    pub fn la_lien_ket(&self, p: &Path) -> bool {
        if self.lien_ket_gia {
            return self.doc_lien_ket(p).is_some();
        }
        fs::symlink_metadata(p).is_ok_and(|m| m.file_type().is_symlink())
    }

    /// `os.path.lexists`
    pub fn co_ten(&self, p: &Path) -> bool {
        fs::symlink_metadata(p).is_ok() || (self.lien_ket_gia && self.la_lien_ket(p))
    }

    /// `_dat_lien_ket`: p → dich, đổi một lần (liên kết tạm rồi rename).
    pub fn dat_lien_ket(&self, p: &Path, dich: &str) -> Kq<()> {
        if self.lien_ket_gia {
            let mut bang = self.bang_lien_ket();
            bang.dat(&Self::khoa_lk(p), Gt::chuoi(dich));
            return ghi_tho(&self.tep_lien_ket(), json::dumps(&bang, false, Some(1)).as_bytes());
        }
        let ten = p.file_name().map(|t| t.to_string_lossy().into_owned()).unwrap_or_default();
        let tam = p.with_file_name(format!(".{ten}.tmp"));
        if fs::symlink_metadata(&tam).is_ok() {
            fs::remove_file(&tam).os(&tam)?;
        }
        tao_lien_ket(dich, &tam)?;
        fs::rename(&tam, p).os(p)
    }
}

#[cfg(unix)]
fn tao_lien_ket(dich: &str, tam: &Path) -> Kq<()> {
    std::os::unix::fs::symlink(dich, tam).os(tam)
}

#[cfg(not(unix))]
fn tao_lien_ket(dich: &str, tam: &Path) -> Kq<()> {
    std::os::windows::fs::symlink_file(dich, tam).os(tam)
}

/// euid của tiến trình (Linux: dòng `Uid:` của /proc/self/status, cột thứ hai).
pub fn euid() -> Option<u32> {
    let s = fs::read_to_string("/proc/self/status").ok()?;
    let dong = s.lines().find(|d| d.starts_with("Uid:"))?;
    dong.split_whitespace().nth(2)?.parse().ok()
}

/// `socket.gethostname()`
pub fn ten_may() -> String {
    fs::read_to_string("/proc/sys/kernel/hostname")
        .map(|s| s.trim_end_matches('\n').to_string())
        .ok()
        .or_else(|| std::env::var("COMPUTERNAME").ok())
        .or_else(|| std::env::var("HOSTNAME").ok())
        .unwrap_or_default()
}

/// `doc_env`: `KHÓA=giá trị` mỗi dòng, bỏ dòng chú thích; không đọc được thì trống. Thứ tự giữ như file.
pub fn doc_env(tep: &Path) -> Vec<(String, String)> {
    let mut ra: Vec<(String, String)> = Vec::new();
    let Ok(s) = fs::read(tep) else { return ra };
    let Ok(s) = String::from_utf8(s) else { return ra };
    for dong in crate::py::splitlines(&s) {
        if dong.contains('=') && !dong.trim_start_matches(crate::py::la_khoang_trang).starts_with('#') {
            let (k, v) = dong.split_once('=').unwrap_or((dong, ""));
            let (k, v) = (crate::py::strip(k).to_string(), crate::py::strip(v).to_string());
            match ra.iter_mut().find(|(x, _)| *x == k) {
                Some((_, cu)) => *cu = v,
                None => ra.push((k, v)),
            }
        }
    }
    ra
}

pub fn lay<'a>(env: &'a [(String, String)], k: &str) -> Option<&'a str> {
    env.iter().find(|(x, _)| x == k).map(|(_, v)| v.as_str())
}

/// `doc_json(tep, mac_dinh)`
pub fn doc_json(tep: &Path) -> Option<Gt> {
    let b = fs::read(tep).ok()?;
    json::loads(std::str::from_utf8(&b).ok()?)
}

/// `ghi_json`: thư mục cha (700) nếu thiếu, `<tên>.tmp` (đổi đuôi như `with_suffix`) rồi `os.replace`; indent=1, giữ chữ có dấu.
pub fn ghi_json(tep: &Path, v: &Gt) -> Kq<()> {
    if let Some(cha) = tep.parent() {
        tao_thu_muc(cha, 0o700)?;
    }
    let tam = tep.with_extension("tmp");
    fs::write(&tam, json::dumps(v, false, Some(1))).os(&tam)?;
    fs::rename(&tam, tep).os(tep)
}

fn ghi_tho(tep: &Path, b: &[u8]) -> Kq<()> {
    if let Some(cha) = tep.parent() {
        fs::create_dir_all(cha).os(cha)?;
    }
    fs::write(tep, b).os(tep)
}

/// `Path.mkdir(parents=True, exist_ok=True, mode=…)` (mode chỉ cho thư mục cuối, như Python)
pub fn tao_thu_muc(d: &Path, mode: u32) -> Kq<()> {
    if d.is_dir() {
        return Ok(());
    }
    if let Some(cha) = d.parent().filter(|c| !c.as_os_str().is_empty()) {
        fs::create_dir_all(cha).os(cha)?;
    }
    let mut b = fs::DirBuilder::new();
    dat_mode_thu_muc(&mut b, mode);
    match b.create(d) {
        Ok(()) => Ok(()),
        Err(_) if d.is_dir() => Ok(()),
        Err(e) => Err(crate::loi::Loi::os(&e, Some(&d.to_string_lossy()))),
    }
}

#[cfg(unix)]
pub fn dat_mode_thu_muc(b: &mut fs::DirBuilder, mode: u32) {
    use std::os::unix::fs::DirBuilderExt;
    b.mode(mode);
}

#[cfg(not(unix))]
pub fn dat_mode_thu_muc(_: &mut fs::DirBuilder, _: u32) {}

/// `os.chmod` (Windows: bỏ qua — chỉ có cờ chỉ đọc)
pub fn chmod(p: &Path, mode: u32) -> Kq<()> {
    #[cfg(unix)]
    {
        use std::os::unix::fs::PermissionsExt;
        fs::set_permissions(p, fs::Permissions::from_mode(mode)).os(p)?;
    }
    #[cfg(not(unix))]
    let _ = (p, mode);
    Ok(())
}

/// `shutil.chown(p, 'root', 'banin')`
pub fn chown_root_banin(p: &Path) -> Kq<()> {
    let nhom = fs::read_to_string("/etc/group").ok().and_then(|s| {
        s.lines().find_map(|d| {
            let mut x = d.split(':');
            (x.next() == Some("banin")).then(|| x.nth(1).and_then(|g| g.parse::<u32>().ok()))?
        })
    });
    let Some(gid) = nhom else {
        return Err(crate::loi::Loi::nem("LookupError", "no such group: 'banin'"));
    };
    #[cfg(unix)]
    std::os::unix::fs::chown(p, Some(0), Some(gid)).os(p)?;
    #[cfg(not(unix))]
    let _ = (p, gid);
    Ok(())
}

/// `tempfile.TemporaryDirectory(dir=…)`: thư mục `tmpXXXXXXXX` (700), xóa khi bỏ.
pub struct ThuMucTam(pub PathBuf);

impl ThuMucTam {
    pub fn tao(trong: &Path, tien_to: &str) -> Kq<ThuMucTam> {
        for _ in 0..100 {
            let d = trong.join(format!("{tien_to}{}", chuoi_ngau_nhien(8)));
            let mut b = fs::DirBuilder::new();
            dat_mode_thu_muc(&mut b, 0o700);
            match b.create(&d) {
                Ok(()) => return Ok(ThuMucTam(d)),
                Err(e) if e.kind() == std::io::ErrorKind::AlreadyExists => continue,
                Err(e) => return Err(crate::loi::Loi::os(&e, Some(&d.to_string_lossy()))),
            }
        }
        Err(crate::loi::Loi::nem("FileExistsError", "No usable temporary directory name found"))
    }
}

impl Drop for ThuMucTam {
    fn drop(&mut self) {
        let _ = fs::remove_dir_all(&self.0);
    }
}

/// Chuỗi chữ thường + số ngẫu nhiên (tên tạm, ranh giới multipart)
pub fn chuoi_ngau_nhien(n: usize) -> String {
    const CHU: &[u8] = b"abcdefghijklmnopqrstuvwxyz0123456789_";
    (0..n).map(|_| CHU[ngau_nhien(CHU.len() as u64) as usize] as char).collect()
}

/// Số ngẫu nhiên trong [0, n)
pub fn ngau_nhien(n: u64) -> u64 {
    let mut b = [0u8; 8];
    if getrandom::fill(&mut b).is_err() {
        let t = std::time::SystemTime::now()
            .duration_since(std::time::UNIX_EPOCH)
            .unwrap_or_default();
        b = (t.as_nanos() as u64).to_le_bytes();
    }
    if n == 0 { 0 } else { u64::from_le_bytes(b) % n }
}

/// `random.random()`
pub fn ngau_nhien_01() -> f64 {
    ngau_nhien(1 << 53) as f64 / (1u64 << 53) as f64
}

/// `Path.as_posix()` (đường dẫn in ra / ghi vào rust.env)
pub fn posix(p: &Path) -> String {
    p.to_string_lossy().replace('\\', "/")
}

/// `str(Path)` như Python in ra (Linux: nguyên; Windows chế độ thử: dấu `\`)
pub fn hien(p: &Path) -> String {
    if cfg!(windows) {
        p.to_string_lossy().replace('/', "\\")
    } else {
        p.to_string_lossy().into_owned()
    }
}
