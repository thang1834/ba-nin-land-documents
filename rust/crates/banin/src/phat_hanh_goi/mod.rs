//! `banin phat-hanh-goi <người>@<máy> <gói.zip> --khoa <khóa SSH> [--ghi-chu …] [--khoa-ky …] [--loai …]` =
//! `python trung_tam/trien_khai/phat_hanh_goi.py` (máy quản trị phát gói mã cho app tự cập nhật — docs/app-windows.md mục 5e): tách gói
//! (`tach`), ký từng tệp bằng `npx tauri signer sign` của vo_app, chép lên máy chủ bằng scp, cài bằng ssh — cùng tham số, dòng in, câu
//! dừng, mã thoát và chuỗi lệnh ssh / scp / tauri với bản Python. Tệp ZIP nén bằng zlib-rs nên sha256 / cỡ / chữ ký khác bản Python (nội
//! dung từng mục, tên tệp, dấu như nhau).
//!
//! Nhường bản Python (mã 75, chưa in / chép gì): tham số khác dạng đủ (`tham_so`), `--khoa-ky` mà pathlib sẽ viết lại, không tìm được
//! gốc dự án, gói ZIP mà bản Python sẽ ném ngoại lệ (không phải `LoiGoi`) hay tên mục pathlib chuẩn hóa, tệp `.sig` không đọc được.

mod tach;
mod tham_so;

use std::ffi::OsString;
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};

use crate::nhuong::{MA_NHUONG, ghi_ly_do};
use tach::{MoTa, Phan};

const THU_MUC: &str = "/var/lib/banin/goi_ma";
const TAM: &str = "/tmp/banin-goi-ma";
const CONG: u16 = 8600;
const TEN_GOI_JSON: &str = "goi.json";

/// Dừng lượt.
#[derive(Debug)]
pub enum Dung {
    /// nhường bản Python
    Nhuong(String),
    /// `sys.exit(câu)`: câu ra stderr, mã 1
    Thoat(String),
    /// ngoại lệ Python không bắt: dòng cuối traceback, mã 1
    Vo(String),
}

pub type Kq<T> = Result<T, Dung>;

fn nhuong<T>(ly_do: impl Into<String>) -> Kq<T> {
    Err(Dung::Nhuong(ly_do.into()))
}

fn thoat<T>(cau: impl Into<String>) -> Kq<T> {
    Err(Dung::Thoat(cau.into()))
}

/// `goi_ma.LOAI` = `BaNin(_RaSoat|_DoiTen|_KhongOCR)?(_Drive)?`
fn loai_hop_le(loai: &str) -> bool {
    let con = loai.strip_prefix("BaNin").unwrap_or("-");
    let con = con.strip_suffix("_Drive").unwrap_or(con);
    ["", "_RaSoat", "_DoiTen", "_KhongOCR"].contains(&con)
}

/// Chuỗi đường dẫn mà `str(Path(s))` của Python giữ nguyên (không đổi `/`, `//`, `.`, dấu cách cuối…).
fn path_giu_nguyen(s: &str) -> bool {
    let sep = std::path::MAIN_SEPARATOR;
    if s.is_empty() || (cfg!(windows) && s.contains('/')) || s.ends_with(sep) {
        return false;
    }
    let p: Vec<&str> = s.split(sep).collect();
    p.iter().enumerate().all(|(i, x)| *x != "." && (i == 0 || !x.is_empty()))
}

/// Gốc dự án (thư mục có trung_tam/trien_khai): BANIN_GOC (lớp bọc Python đặt), không có thì tìm từ thư mục đang chạy rồi từ file chạy.
fn goc_du_an() -> Option<PathBuf> {
    if let Some(g) = std::env::var_os("BANIN_GOC").filter(|g| !g.is_empty()) {
        return Some(PathBuf::from(g));
    }
    [std::env::current_dir(), std::env::current_exe()]
        .into_iter()
        .flatten()
        .find_map(|b| {
            b.ancestors()
                .find(|g| g.join("trung_tam").join("trien_khai").is_dir())
                .map(Path::to_path_buf)
        })
}

/// `khoa_ky_mac_dinh()`: .secrets/cap_nhat_app.key; chạy từ worktree (.claude/worktrees/<tên>) thì lấy của thư mục dự án chính.
fn khoa_ky_mac_dinh(goc: &Path) -> PathBuf {
    let tep = goc.join(".secrets").join("cap_nhat_app.key");
    let ten = |p: Option<&Path>| p.and_then(Path::file_name).map(|x| x.to_string_lossy().into_owned());
    if !tep.is_file()
        && ten(goc.parent()).as_deref() == Some("worktrees")
        && ten(goc.parent().and_then(Path::parent)).as_deref() == Some(".claude")
        && let Some(chinh) = goc.ancestors().nth(3)
    {
        return chinh.join(".secrets").join("cap_nhat_app.key");
    }
    tep
}

/// `shutil.which(ten)` của Python 3.13 (mode mặc định).
fn which(ten: &str) -> Option<PathBuf> {
    let path = std::env::var_os("PATH").filter(|p| !p.is_empty())?;
    let mut thu_muc: Vec<PathBuf> = std::env::split_paths(&path).collect();
    let mut tep = vec![ten.to_string()];
    if cfg!(windows) {
        if std::env::var_os("NoDefaultCurrentDirectoryInExePath").is_none() {
            thu_muc.insert(0, PathBuf::from("."));
        }
        let pathext = std::env::var("PATHEXT")
            .ok()
            .filter(|p| !p.is_empty())
            .unwrap_or_else(|| ".COM;.EXE;.BAT;.CMD;.VBS;.JS;.WS;.MSC".to_string());
        let duoi: Vec<&str> = pathext
            .split(';')
            .filter(|e| !e.is_empty())
            .map(|e| e.trim_end_matches('.'))
            .collect();
        let hoa = ten.to_uppercase();
        tep = duoi.iter().map(|e| format!("{ten}{e}")).collect();
        if duoi.iter().any(|e| hoa.ends_with(&e.to_uppercase())) {
            tep.insert(0, ten.to_string());
        }
    }
    let mut da = std::collections::HashSet::new();
    for d in thu_muc {
        if !da.insert(d.to_string_lossy().to_lowercase().replace('/', "\\")) {
            continue;
        }
        for t in &tep {
            let p = if d.as_os_str().is_empty() { PathBuf::from(t) } else { d.join(t) };
            if p.exists() && !p.is_dir() {
                return Some(p);
            }
        }
    }
    None
}

fn ten_tep(p: &Path) -> String {
    p.file_name().map(|x| x.to_string_lossy().into_owned()).unwrap_or_default()
}

/// Mã thoát như `returncode` của Python (Windows: số không dấu 32 bit).
fn ma_thoat(s: std::process::ExitStatus) -> String {
    match s.code() {
        Some(c) if cfg!(windows) => (c as u32).to_string(),
        Some(c) => c.to_string(),
        None => "-1".to_string(),
    }
}

/// `chay(lenh, check=True)`: lỗi thoát → "Dừng: lệnh <tên> thoát mã <mã>"; không chạy được → FileNotFoundError như traceback Python.
fn chay(c: &mut Command, ten: &str, bat: bool) -> Kq<String> {
    c.stdin(Stdio::inherit());
    let (status, ra) = if bat {
        let o = c.output().map_err(loi_chay(ten))?;
        (o.status, o.stdout)
    } else {
        (c.status().map_err(loi_chay(ten))?, Vec::new())
    };
    if !status.success() {
        return thoat(format!("Dừng: lệnh {ten} thoát mã {}", ma_thoat(status)));
    }
    Ok(String::from_utf8_lossy(&ra).replace("\r\n", "\n").replace('\r', "\n"))
}

/// Chương trình không chạy được: dòng cuối traceback của `subprocess.run` (câu của Windows bản tiếng Anh).
fn loi_chay(ten: &str) -> impl Fn(std::io::Error) -> Dung + '_ {
    move |_| {
        Dung::Vo(if cfg!(windows) {
            "FileNotFoundError: [WinError 2] The system cannot find the file specified".to_string()
        } else {
            format!("FileNotFoundError: [Errno 2] No such file or directory: '{ten}'")
        })
    }
}

/// `ky(tep, khoa_ky)` → nội dung file .sig.
fn ky(tep: &Path, khoa_ky: &Path, vo_app: &Path) -> Kq<String> {
    let npx = which("npx");
    let Some(npx) = npx.filter(|_| vo_app.join("node_modules").join("@tauri-apps").join("cli").is_dir()) else {
        return thoat("Dừng: chưa có CLI Tauri của vo_app — chạy: cd vo_app ; npm ci");
    };
    let mut c = Command::new(&npx);
    c.args([
        OsString::from("tauri"),
        "signer".into(),
        "sign".into(),
        "-f".into(),
        khoa_ky.into(),
        "-p".into(),
        "".into(),
        tep.into(),
    ])
    .current_dir(vo_app);
    chay(&mut c, &ten_tep(&npx), true)?;
    let mut sig = tep.as_os_str().to_owned();
    sig.push(".sig");
    let Ok(chu) = std::fs::read_to_string(&sig) else {
        return nhuong("không đọc được tệp .sig");
    };
    Ok(loi::py::cat(&chu).to_string())
}

/// Giá trị JSON theo thứ tự khóa như dict của Python.
enum G {
    C(String),
    N(u64),
    O(Vec<(&'static str, G)>),
}

/// `json.dumps(g, ensure_ascii=False, indent=1)`
fn json(g: &G, muc: usize, ra: &mut String) {
    match g {
        G::C(s) => ra.push_str(&serde_json::to_string(s).unwrap_or_default()),
        G::N(n) => ra.push_str(&n.to_string()),
        G::O(ds) if ds.is_empty() => ra.push_str("{}"),
        G::O(ds) => {
            ra.push('{');
            for (i, (k, v)) in ds.iter().enumerate() {
                ra.push_str(if i == 0 { "\n" } else { ",\n" });
                ra.push_str(&" ".repeat(muc + 1));
                ra.push_str(&serde_json::to_string(k).unwrap_or_default());
                ra.push_str(": ");
                json(v, muc + 1, ra);
            }
            ra.push('\n');
            ra.push_str(&" ".repeat(muc));
            ra.push('}');
        }
    }
}

fn g_phan(p: &Phan, chu_ky: String) -> G {
    let mut o = vec![("tep", G::C(p.tep.clone())), ("sha256", G::C(p.sha256.clone())), ("co", G::N(p.co))];
    if let Some(d) = &p.dau {
        o.push(("dau", G::C(d.clone())));
    }
    o.push(("chu_ky", G::C(chu_ky)));
    G::O(o)
}

/// Các phần theo thứ tự ký / chép (`phan_cua`).
fn cac_phan(mo_ta: &MoTa) -> Vec<(&'static str, &Phan)> {
    let mut ds = vec![("ma", &mo_ta.ma), ("python", &mo_ta.python)];
    if let Some(r) = &mo_ta.rust {
        ds.push(("rust", r));
    }
    ds
}

/// `{x / 1e6:.1f}`
fn mb(co: u64) -> String {
    format!("{:.1}", co as f64 / 1e6)
}

/// Thư mục tạm như `tempfile.TemporaryDirectory()` (xóa khi bỏ).
struct ThuMucTam(PathBuf);

impl ThuMucTam {
    fn tao() -> Kq<ThuMucTam> {
        let goc = ["TMPDIR", "TEMP", "TMP"]
            .iter()
            .filter_map(std::env::var_os)
            .map(PathBuf::from)
            .find(|p| p.is_dir())
            .unwrap_or_else(std::env::temp_dir);
        let tg = std::time::SystemTime::now()
            .duration_since(std::time::UNIX_EPOCH)
            .map_or(0, |d| d.as_nanos());
        for i in 0..100u128 {
            let mut so = tg.wrapping_add(i).wrapping_mul(6_364_136_223_846_793_005) ^ u128::from(std::process::id());
            let ten: String = (0..8)
                .map(|_| {
                    let c = b"abcdefghijklmnopqrstuvwxyz0123456789_"[(so % 37) as usize];
                    so /= 37;
                    char::from(c)
                })
                .collect();
            let p = goc.join(format!("tmp{ten}"));
            if std::fs::create_dir(&p).is_ok() {
                return Ok(ThuMucTam(p));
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

fn ssh_cmd(khoa: &str) -> Command {
    let mut c = Command::new("ssh");
    c.args(["-i", khoa, "-o", "BatchMode=yes"]);
    c
}

fn chay_luot(ts: &tham_so::ThamSo) -> Kq<()> {
    if !ts.loai.is_empty() && !loai_hop_le(&ts.loai) {
        return thoat(format!(
            "Dừng: loại gói lạ {} — dạng BaNin, BaNin_RaSoat, BaNin_DoiTen, BaNin_KhongOCR (+ _Drive)",
            cau_hinh::json::repr_chu(&ts.loai)
        ));
    }
    let Some(goc) = goc_du_an() else {
        return nhuong("không tìm được gốc dự án");
    };
    let khoa_ky = if ts.khoa_ky.is_empty() {
        khoa_ky_mac_dinh(&goc)
    } else if path_giu_nguyen(&ts.khoa_ky) {
        PathBuf::from(&ts.khoa_ky)
    } else {
        return nhuong("--khoa-ky pathlib viết lại");
    };
    if !khoa_ky.is_file() {
        return thoat(format!(
            "Dừng: không có khóa ký bản cập nhật ({}) — docs/app-windows.md mục 5d",
            khoa_ky.display()
        ));
    }
    let vo_app = goc.join("vo_app");
    let tam = ThuMucTam::tao()?;
    let mo_ta = tach::tach_goi(&ts.goi, &tam.0)?;
    let mut chu_ky = Vec::new();
    for (ten, p) in cac_phan(&mo_ta) {
        chu_ky.push((ten, ky(&tam.0.join(&p.tep), &khoa_ky, &vo_app)?));
    }
    let loai = if ts.loai.is_empty() { mo_ta.loai.clone() } else { ts.loai.clone() };
    let luc = chrono::Local::now().format("%Y-%m-%dT%H:%M:%S%:z").to_string();
    let mut o = vec![
        ("loai", G::C(loai.clone())),
        ("ma_nguon", G::C(mo_ta.ma_nguon.clone())),
        ("phien_ban_sha", G::C(mo_ta.phien_ban_sha.clone())),
    ];
    for ((ten, p), (_, k)) in cac_phan(&mo_ta).into_iter().zip(chu_ky) {
        o.push((ten, g_phan(p, k)));
    }
    o.push(("ghi_chu", G::C(loi::py::cat(&ts.ghi_chu).to_string())));
    o.push(("luc", G::C(luc)));
    let mut noi_dung = String::new();
    json(&G::O(o), 0, &mut noi_dung);
    if cfg!(windows) {
        noi_dung = noi_dung.replace('\n', "\r\n"); // write_text ở chế độ chữ của Windows
    }
    std::fs::write(tam.0.join(TEN_GOI_JSON), noi_dung).or_else(|_| nhuong("không ghi được goi.json tạm"))?;
    let dich = format!("{THU_MUC}/{loai}");
    let tep: Vec<String> = cac_phan(&mo_ta).iter().map(|(_, p)| p.tep.clone()).collect();
    let rust = mo_ta.rust.as_ref().map(|r| format!(", rust {} MB", mb(r.co))).unwrap_or_default();
    println!(
        "Gói {loai} ({}): mã {} MB, python {} MB{rust} → {}",
        mo_ta.ma_nguon,
        mb(mo_ta.ma.co),
        mb(mo_ta.python.co),
        ts.may
    );
    chay(
        ssh_cmd(&ts.khoa).args([ts.may.as_str(), &format!("rm -rf {TAM} && mkdir -p {TAM}")]),
        "ssh",
        false,
    )?;
    let mut scp = Command::new("scp");
    scp.args(["-i", ts.khoa.as_str(), "-o", "BatchMode=yes", "-q"]);
    for t in tep.iter().map(String::as_str).chain([TEN_GOI_JSON]) {
        scp.arg(tam.0.join(t));
    }
    scp.arg(format!("{}:{TAM}/", ts.may));
    chay(&mut scp, "scp", false)?;
    drop(tam);
    // các tệp ZIP vào trước, goi.json sau cùng (máy chủ chỉ phát khi đủ tệp goi.json ghi); rồi mới bỏ tệp cũ
    let cai = format!("sudo install -o banin -g banin -m 644 {TAM}");
    let giu: Vec<String> = tep
        .iter()
        .map(String::as_str)
        .chain([TEN_GOI_JSON])
        .map(|t| format!("! -name '{t}'"))
        .collect();
    let mut lenh = vec![format!("sudo install -d -o banin -g banin -m 755 {THU_MUC} {dich}")];
    lenh.extend(tep.iter().map(|t| format!("{cai}/'{t}' {dich}/")));
    lenh.push(format!("{cai}/{TEN_GOI_JSON} {dich}/"));
    lenh.push(format!("sudo find {dich} -type f {} -delete", giu.join(" ")));
    lenh.push(format!("rm -rf {TAM}"));
    lenh.push("sudo grep -q '^TRUNG_TAM_GOI_MA=' /etc/banin/trung_tam.env && echo co_cau_hinh || echo chua_cau_hinh".to_string());
    lenh.push(format!(
        "curl -s -o /dev/null -w '%{{http_code}}' http://127.0.0.1:{CONG}/api/v1/goi-ma/{loai}"
    ));
    let tra = chay(ssh_cmd(&ts.khoa).args([ts.may.as_str(), &lenh.join(" ; ")]), "ssh", true)?;
    // tuyến gói mã cần đăng nhập: 401 = máy chủ có tuyến; 404 = bản mã trên máy chủ chưa có tuyến này
    if !tra.contains("co_cau_hinh") || !tra.trim_end_matches(loi::py::la_trang).ends_with("401") {
        let gon = loi::py::cat(&tra);
        let n = gon.chars().count();
        let cuoi: String = gon.chars().skip(n.saturating_sub(200)).collect();
        return thoat(format!(
            "Dừng: đã chép gói {loai} lên nhưng máy chủ chưa phát nó — chạy dua_len.py kèm --cai-dat <tên miền> một lần \
             (đặt TRUNG_TAM_GOI_MA) và đưa bản mã có tuyến /api/v1/goi-ma lên. Máy chủ trả: {cuoi}"
        ));
    }
    println!("Máy chủ đang phát gói {loai} — app sẽ thấy khi mở lại hoặc bấm Kiểm tra bản mới");
    Ok(())
}

/// `banin phat-hanh-goi <tham số>` → mã thoát.
pub fn main(argv: &[String]) -> u8 {
    let kq = match tham_so::doc(argv) {
        Some(ts) => chay_luot(&ts),
        None => nhuong("tham số khác dạng đủ"),
    };
    match kq {
        Ok(()) => 0,
        Err(Dung::Nhuong(ly_do)) => {
            ghi_ly_do("phat-hanh-goi", &ly_do);
            MA_NHUONG
        }
        Err(Dung::Thoat(cau)) | Err(Dung::Vo(cau)) => {
            eprintln!("{cau}");
            1
        }
    }
}

#[cfg(test)]
mod kiem {
    use super::*;

    #[test]
    fn mb_lam_tron_nhu_python() {
        // f'{x:.1f}' của Python: làm tròn đúng giá trị nhị phân, nửa chẵn khi đúng giữa (0.25 → 0.2, 1.25 → 1.2)
        for (co, py) in [
            (250_000, "0.2"),
            (350_000, "0.3"),
            (1_250_000, "1.2"),
            (50_000, "0.1"),
            (150_000, "0.1"),
            (12_345_678, "12.3"),
        ] {
            assert_eq!(mb(co), py, "{co}");
        }
    }

    #[test]
    fn loai_nhu_regex_python() {
        for ok in ["BaNin", "BaNin_Drive", "BaNin_KhongOCR_Drive", "BaNin_RaSoat"] {
            assert!(loai_hop_le(ok), "{ok}");
        }
        for sai in ["", "Banin", "BaNin_Drive_Drive", "BaNin_KhongOCR_X", "../BaNin", "BaNin_DriveX"] {
            assert!(!loai_hop_le(sai), "{sai}");
        }
    }

    #[test]
    fn json_nhu_python_indent_1() {
        let g = G::O(vec![
            ("a", G::C("Sửa \"x\"\n\u{1}".into())),
            ("b", G::O(vec![("c", G::N(3))])),
            ("d", G::O(vec![])),
        ]);
        let mut ra = String::new();
        json(&g, 0, &mut ra);
        assert_eq!(
            ra,
            "{\n \"a\": \"Sửa \\\"x\\\"\\n\\u0001\",\n \"b\": {\n  \"c\": 3\n },\n \"d\": {}\n}"
        );
    }

    #[test]
    fn duong_dan_pathlib_giu_nguyen() {
        let s = std::path::MAIN_SEPARATOR;
        assert!(path_giu_nguyen("khoa.key") && path_giu_nguyen(&format!("a{s}b.key")) && path_giu_nguyen(&format!("{s}a")));
        for sai in [
            String::new(),
            format!("a{s}{s}b"),
            format!(".{s}a"),
            format!("a{s}"),
            format!("a{s}.{s}b"),
        ] {
            assert!(!path_giu_nguyen(&sai), "{sai}");
        }
        if cfg!(windows) {
            assert!(!path_giu_nguyen("a/b"));
        }
    }
}
