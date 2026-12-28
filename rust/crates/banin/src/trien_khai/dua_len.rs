//! `banin dua-len <người>@<máy> --khoa <khóa SSH> [--ban HEAD] [--cai-dat <tên miền>] [--chi-van-hanh] [--bat-chap-viec]
//! [--rust-ci [THƯ_MỤC] | --rust <banin-phu-phan-loai>] [--rust-ci-repo OWNER/REPO] [--dist THƯ_MỤC] [--chi-in]` = `python trung_tam/trien_khai/dua_len.py`
//! (docs/may-chu-trung-tam.md mục 9, docs/quan-tri-may-chu.md mục 7): hỏi máy chủ còn việc không, `git archive` phần mã máy chủ cần,
//! (tải bằng gh và) kiểm bộ Rust của CI + bản dựng giao diện artifact dung-dist.yml (#1676; bản cũ còn dist đã commit thì archive
//! gói kèm), chép bằng scp, giải nén vào /opt/banin/moi rồi gọi cap_nhat.sh (hay cai_dat.sh / cai_van_hanh.sh) qua ssh.

use std::collections::HashMap;
use std::path::{Path, PathBuf};

use cau_hinh::json::{self, J};
use cau_hinh::tep;
use regex::Regex;
use sha2::{Digest, Sha256};

use super::goi_tar::{self, LoiGoi};
use super::tham_so::{self, Kieu};
use super::{Dung, Kq, Ngoai, ThuMucTam, bang, cau_called, co_tren_path, dau, doc_chu, nhuong, shlex_join, ten_kieu};

const PHAN_MA: [&str; 12] = [
    "trung_tam",
    "scripts",
    "ui",
    ":(exclude,glob)ui/web/*",
    ":(exclude)ui/web/src",
    ":(exclude)ui/web/tests",
    ":(exclude)ui/web/public",
    "data/templates",
    "requirements.txt",
    "requirements-cpu.txt",
    "constraints.txt",
    "rust/crates/csdl/migrations",
];
const GOI: &str = "/tmp/banin-ma.tar.gz";
const GOI_RUST: &str = "/tmp/banin-rust.tar.gz";
const GOI_DIST: &str = "/tmp/banin-dist.tar.gz";
const MOI: &str = "/opt/banin/moi";
const RUST: &str = "banin-phu-phan-loai";
/// = van_hanh.NHI_PHAN = dua_len.BO_RUST
const BO_RUST: [&str; 4] = ["banin", "banin-may-chu", "banin-phu-phan-loai", "libbanin_loi.so"];
/// Bộ Oracle: dua_len.WORKFLOW_ARM64 (kho chính hay `--rust-ci-repo`)
const WORKFLOW_ARM64: &str = ".github/workflows/arm64.yml";
/// Bản dựng giao diện: dua_len.WORKFLOW_DIST / TEN_DIST (#1676)
const WORKFLOW_DIST: &str = ".github/workflows/dung-dist.yml";
const HOI: &str = "if command -v banin-van-hanh >/dev/null; then sudo banin-van-hanh dang-chay; fi";

const KHAI: [(&str, Kieu); 10] = [
    ("--khoa", Kieu::Mot),
    ("--ban", Kieu::Mot),
    ("--cai-dat", Kieu::Mot),
    ("--chi-van-hanh", Kieu::Co),
    ("--bat-chap-viec", Kieu::Co),
    ("--rust-ci", Kieu::TuyChon),
    ("--rust", Kieu::Mot),
    ("--rust-ci-repo", Kieu::Mot),
    ("--dist", Kieu::Mot),
    ("--chi-in", Kieu::Co),
];

/// Kiểm bộ Rust hỏng (BoHong: dừng, chưa đưa gì) hay gặp dạng nhường.
#[derive(Debug, PartialEq, Eq)]
enum KiemLoi {
    Hong(String),
    Nhuong(String),
}

fn s(v: &[&str]) -> Vec<String> {
    v.iter().map(|x| (*x).to_string()).collect()
}

/// Lệnh ssh / scp / gh: --chi-in thì chỉ in.
struct Ra<'a> {
    nx: &'a mut Ngoai,
    chi_in: bool,
}

impl Ra<'_> {
    fn in_lenh(lenh: &[String]) {
        println!("  $ {}", shlex_join(lenh));
    }

    /// `ngoai(lenh)` = `chay(lenh, check=True)`: lỗi → "Dừng: lệnh <cmd[0]> thoát mã N" (except ở cuối dua_len.py).
    fn ngoai(&mut self, lenh: &[String]) -> Kq<()> {
        if self.chi_in {
            Ra::in_lenh(lenh);
            return Ok(());
        }
        self.nx.chay(lenh, None, &[], false)?.map(|_| ()).map_err(|ma| thoat_lenh(lenh, ma))
    }
}

fn thoat_lenh(lenh: &[String], ma: i64) -> Dung {
    Dung::Thoat(format!("Dừng: lệnh {} thoát mã {ma}", lenh.first().map_or("", String::as_str)))
}

/// `doc_nguon(tep)` → {khóa: giá trị} (khóa lặp: lần sau thắng).
fn doc_nguon(chu: &str) -> HashMap<String, String> {
    let mut ra = HashMap::new();
    for dong in loi::py::cac_dong(chu) {
        if let Some((k, v)) = dong.split_once('=') {
            ra.insert(loi::py::cat(k).to_string(), loi::py::cat(v).to_string());
        }
    }
    ra
}

fn doc_utf8(p: &Path, ten: &str) -> Result<String, KiemLoi> {
    match doc_chu(p) {
        Ok(Some(s)) => Ok(s),
        Ok(None) => Err(KiemLoi::Nhuong(format!("{ten} không phải UTF-8"))),
        Err(e) => Err(KiemLoi::Nhuong(format!("không đọc được {ten} ({:?})", e.kind()))),
    }
}

fn sha256_tep(p: &Path) -> std::io::Result<String> {
    Ok(Sha256::digest(std::fs::read(p)?).iter().map(|b| format!("{b:02x}")).collect())
}

/// `kiem_bo(thu_muc, cay, can, khoa_cay, nhan, cay_ten)` → NGUON (cay None: bỏ qua phần so cây — chỉ để xét trước dạng nhường).
/// Bộ Rust: can BO_RUST, khoa_cay "cay_rust"; bản web (#1676): can ["dist/index.html"], khoa_cay "cay_web".
fn kiem_bo(
    d: &Path,
    cay: Option<&str>,
    can: &[&str],
    khoa_cay: &str,
    nhan: &str,
    cay_ten: &str,
) -> Result<HashMap<String, String>, KiemLoi> {
    let hong = |m: String| Err(KiemLoi::Hong(m));
    if !d.join("NGUON").is_file() || !d.join("SHA256SUMS").is_file() {
        return hong(format!("{} không phải {nhan} của CI (thiếu NGUON / SHA256SUMS)", tep::chu(d)));
    }
    let nguon = doc_nguon(&doc_utf8(&d.join("NGUON"), "NGUON")?);
    let lay = |k: &str| nguon.get(k).map_or("?", String::as_str);
    if let Some(cay) = cay
        && nguon.get(khoa_cay).map(String::as_str) != Some(cay)
    {
        return hong(format!(
            "{nhan} dựng từ cây {cay_ten} {} (commit {}), bản đưa lên có cây {} — không khớp",
            dau(lay(khoa_cay), 12),
            dau(lay("commit"), 12),
            dau(cay, 12)
        ));
    }
    let mau = Regex::new(r"^([0-9a-f]{64}) [ *](.+)$").map_err(|_| KiemLoi::Nhuong("regex".into()))?;
    let mut co = Vec::new();
    for dong in loi::py::cac_dong(&doc_utf8(&d.join("SHA256SUMS"), "SHA256SUMS")?) {
        let gon = loi::py::cat(dong);
        if gon.is_empty() {
            continue;
        }
        let Some(m) = mau.captures(gon) else {
            return hong(format!("dòng SHA256SUMS lạ: {}", dau(dong, 80)));
        };
        let (bam, ten) = (m.get(1).map_or("", |x| x.as_str()), m.get(2).map_or("", |x| x.as_str()));
        if ten.starts_with('/') || ten.split('/').any(|x| x == "..") {
            return hong(format!("dòng SHA256SUMS lạ: {}", dau(dong, 80)));
        }
        // Path(d) / tên có ổ đĩa / gốc Windows: pathlib ghép khác — bản Python làm
        if ten.contains([':', '\\']) {
            return Err(KiemLoi::Nhuong("tên trong SHA256SUMS có : hay \\".into()));
        }
        let p = d.join(tep::path(ten));
        if !p.is_file() {
            return hong(format!("{ten}: thiếu"));
        }
        let that = sha256_tep(&p).map_err(|e| KiemLoi::Nhuong(format!("không đọc được tệp của bộ ({:?})", e.kind())))?;
        if that != bam {
            return hong(format!("{ten}: lệch sha256"));
        }
        co.push(ten.to_string());
    }
    let thieu: Vec<&str> = can.iter().copied().filter(|t| !co.iter().any(|c| c == t)).collect();
    if !thieu.is_empty() {
        return hong(format!("{nhan} thiếu {}", thieu.join(", ")));
    }
    Ok(nguon)
}

/// `kiem_bo` cho bộ Rust.
fn kiem_bo_rust(d: &Path, cay: Option<&str>) -> Result<HashMap<String, String>, KiemLoi> {
    kiem_bo(d, cay, &BO_RUST, "cay_rust", "bộ Rust", "rust/")
}

/// `kiem_dist(thu_muc, cay)` của dua_len.py.
fn kiem_dist(d: &Path, cay: &str) -> Result<HashMap<String, String>, KiemLoi> {
    kiem_bo(d, Some(cay), &["dist/index.html"], "cay_web", "bản web", "ui/web/")
}

fn bo_hong(m: &str) -> Dung {
    Dung::Thoat(format!("Dừng: {m}. Chưa đưa gì lên."))
}

fn kq_kiem<T>(r: Result<T, KiemLoi>) -> Kq<T> {
    r.map_err(|e| match e {
        KiemLoi::Hong(m) => bo_hong(&m),
        KiemLoi::Nhuong(l) => Dung::Nhuong(l),
    })
}

/// `x.get(k)` của dict (x không phải dict → nhường: AttributeError của Python)
fn get<'a>(x: &'a J, k: &str) -> Kq<Option<&'a J>> {
    match x {
        J::Tu(t) => Ok(t.lay(k)),
        v => nhuong(format!("phản hồi gh: {} thay vì dict", ten_kieu(v))),
    }
}

/// `(x.get(k) or {})`
fn get_tu<'a>(x: &'a J, k: &str) -> Kq<Option<&'a J>> {
    match get(x, k)? {
        Some(v) if v.co() => match v {
            J::Tu(_) => Ok(Some(v)),
            v => nhuong(format!("phản hồi gh: {k} là {}", ten_kieu(v))),
        },
        _ => Ok(None),
    }
}

/// `str(v)`; thiếu → None
fn chu_j(v: Option<&J>) -> String {
    v.map_or_else(|| "None".to_string(), J::str)
}

fn la(v: Option<&J>, chu: &str) -> bool {
    matches!(v, Some(J::Chu(x)) if x == chu)
}

/// `kiem_lan_chay(run, workflow)`
fn kiem_lan_chay(run: &J, workflow: &str) -> Kq<Result<(), String>> {
    let kho = match get_tu(run, "repository")? {
        Some(r) => get(r, "id")?,
        None => None,
    };
    let cung_kho = match kho {
        Some(k) if *k != J::Rong => {
            let h = match get_tu(run, "head_repository")? {
                Some(r) => get(r, "id")?,
                None => None,
            };
            bang(h, Some(k))
        }
        _ => false,
    };
    let duong = match get(run, "path")? {
        None => String::new(),
        Some(v @ (J::Chu(_) | J::Rong | J::Dung(_) | J::Nguyen(_) | J::Lon(_) | J::Thuc(_))) => v.str(),
        Some(_) => return nhuong("phản hồi gh: path dạng lạ"),
    };
    let su_kien = get(run, "event")?;
    let nhanh = get(run, "head_branch")?;
    if cung_kho
        && (la(su_kien, "push") || la(su_kien, "workflow_dispatch"))
        && la(nhanh, "main")
        && duong.split('@').next() == Some(workflow)
    {
        return Ok(Ok(()));
    }
    Ok(Err(format!(
        "lần chạy CI {} không phải push / chạy tay trên main của {workflow} trong kho này (event {}, nhánh {}, {}) — không dùng bộ của nó",
        chu_j(get(run, "id")?),
        chu_j(su_kien),
        chu_j(nhanh),
        chu_j(get(run, "path")?)
    )))
}

/// `int(v)` cho id lần chạy; dạng khác số nguyên / chuỗi chữ số → nhường.
fn so_nguyen(v: &J) -> Kq<i64> {
    match v {
        J::Nguyen(n) => Ok(*n),
        J::Dung(b) => Ok(i64::from(*b)),
        J::Chu(x) if !x.is_empty() && x.bytes().all(|c| c.is_ascii_digit()) => x.parse().or_else(|_| nhuong("id lần chạy quá lớn")),
        _ => nhuong("id lần chạy dạng lạ"),
    }
}

/// `--rust-ci-repo` đúng dạng `dua_len.KHO` (OWNER/REPO, chữ ASCII, số, `_.-`)
fn la_kho(k: &str) -> bool {
    let phan = |p: &str| !p.is_empty() && p.bytes().all(|c| c.is_ascii_alphanumeric() || b"_.-".contains(&c));
    k.split_once('/').is_some_and(|(a, b)| phan(a) && phan(b))
}

/// `tai_bo(cay, dich, ngoai, mau, workflow, nhan, vat, cay_ten, goi_y, kho=kho)` → (thư mục, head_sha) hay None (đã in lý do).
/// Lần chạy sai nguồn gốc → Dừng. Bộ Rust: mau banin-rust-oracle-; bản web (#1676): mau banin-dist-.
#[allow(clippy::too_many_arguments)]
fn tai_bo(
    cay: &str,
    dich: &Path,
    ra: &mut Ra,
    goc: &Path,
    kho: Option<&str>,
    mau: &str,
    workflow: &str,
    nhan: &str,
    vat: &str,
    cay_ten: &str,
    goi_y: &str,
) -> Kq<Option<(PathBuf, Option<String>)>> {
    let ten = format!("{mau}{}", dau(cay, 12));
    let api = kho.map_or_else(|| "repos/{owner}/{repo}".to_string(), |k| format!("repos/{k}"));
    let khong_tai = |loai: &str, e: &str| {
        let them = kho.map(|k| format!("; kho {k}: gh auth switch sang tài khoản đọc được kho đó, hoặc đặt GH_TOKEN"));
        println!(
            "{nhan}: không tải được {vat} {ten} bằng gh ({loai}: {e}) — cần gh đã đăng nhập (gh auth status){}",
            them.unwrap_or_default()
        );
        Ok(None)
    };
    let gh = |ra: &mut Ra, lenh: &[String]| -> Kq<Result<String, String>> {
        if ra.chi_in {
            Ra::in_lenh(lenh);
            return Ok(Ok(String::new()));
        }
        match ra.nx.chay(lenh, Some(goc), &[], true)? {
            // str(CalledProcessError) của mã âm là "… died with <Signals…>" — chưa làm: nhường (mới đọc GitHub)
            Err(ma) if ma < 0 => nhuong("gh chết vì tín hiệu"),
            r => Ok(r.map_err(|ma| cau_called(lenh, ma))),
        }
    };
    let ds_lenh = s(&[
        "gh",
        "api",
        "-X",
        "GET",
        &format!("{api}/actions/artifacts"),
        "-f",
        &format!("name={ten}"),
        "-f",
        "per_page=30",
    ]);
    let r = match gh(ra, &ds_lenh)? {
        Ok(r) => r,
        Err(e) => return khong_tai("CalledProcessError", &e),
    };
    if r.is_empty() {
        println!(
            "{nhan}: (--chi-in) lần chạy thật tải {vat} {ten} của lần chạy CI mới nhất trên main, kiểm nguồn gốc lần chạy, sha256, cây {cay_ten} rồi gửi kèm"
        );
        return Ok(None);
    }
    let Ok(top) = json::doc(&r) else {
        return nhuong("phản hồi gh không phải JSON");
    };
    let cac = match get(&top, "artifacts")? {
        None => Vec::new(),
        Some(J::Ds(d)) => d.iter().collect(),
        Some(_) => return nhuong("phản hồi gh: artifacts không phải danh sách"),
    };
    let mut ds = Vec::new();
    for a in cac {
        let wr = get_tu(a, "workflow_run")?;
        let lay = |k: &str| -> Kq<Option<&J>> { wr.map_or(Ok(None), |w| get(w, k)) };
        if !get(a, "expired")?.is_some_and(J::co)
            && la(lay("head_branch")?, "main")
            && bang(lay("head_repository_id")?, lay("repository_id")?)
        {
            ds.push((a, wr));
        }
    }
    if ds.is_empty() {
        let wf = workflow.rsplit('/').next().unwrap_or(workflow);
        println!(
            "{nhan}: chưa có {vat} {ten} trên GitHub (CI chưa dựng từ cây {cay_ten} này, hoặc đã hết hạn 90 ngày) — chạy lại: gh workflow run {wf} --ref main{}, {goi_y}",
            kho.map(|k| format!(" -R {k}")).unwrap_or_default()
        );
        return Ok(None);
    }
    let mut chon: Option<(&str, Option<&J>)> = None;
    for (a, wr) in ds {
        let tao = match get(a, "created_at")? {
            None => "",
            Some(J::Chu(x)) => x.as_str(),
            Some(_) => return nhuong("created_at dạng lạ"),
        };
        if chon.is_none_or(|(c, _)| tao > c) {
            chon = Some((tao, wr));
        }
    }
    let Some((_, Some(wr))) = chon else {
        return nhuong("workflow_run dạng lạ");
    };
    let Some(id) = get(wr, "id")? else {
        return khong_tai("KeyError", "'id'");
    };
    let id_chay = so_nguyen(id)?;
    let chay_lenh = s(&["gh", "api", &format!("{api}/actions/runs/{id_chay}")]);
    let r = match gh(ra, &chay_lenh)? {
        Ok(r) => r,
        Err(e) => return khong_tai("CalledProcessError", &e),
    };
    let Ok(run) = json::doc(&r) else {
        return nhuong("phản hồi gh (lần chạy) không phải JSON");
    };
    if let Err(m) = kiem_lan_chay(&run, workflow)? {
        return Err(bo_hong(&m));
    }
    let mut tai = s(&["gh", "run", "download", &id_chay.to_string()]);
    if let Some(k) = kho {
        tai.extend(s(&["-R", k]));
    }
    tai.extend(s(&["-n", &ten, "-D", &tep::chu(dich)]));
    if ra.chi_in {
        Ra::in_lenh(&tai);
    } else if let Err(ma) = ra.nx.chay(&tai, Some(goc), &[], false)? {
        if ma < 0 {
            return nhuong("gh chết vì tín hiệu");
        }
        return khong_tai("CalledProcessError", &cau_called(&tai, ma));
    }
    let sha = match get(&run, "head_sha")? {
        None | Some(J::Rong) => None,
        Some(J::Chu(x)) => Some(x.clone()),
        Some(_) => return nhuong("head_sha dạng lạ"),
    };
    Ok(Some((dich.to_path_buf(), sha)))
}

/// `cau_hinh.client_id_mac_dinh()` của gốc `goc` → chữ nối dấu phẩy; dạng lạ (Python ném lỗi) → nhường.
fn client_id(goc: &Path) -> Kq<String> {
    let mut env = goc.join(".secrets").join("trung_tam.env");
    let ten_cha = |p: Option<&Path>| p.and_then(Path::file_name).map(|x| x.to_string_lossy().into_owned());
    if !env.is_file()
        && ten_cha(goc.parent()).as_deref() == Some("worktrees")
        && ten_cha(goc.parent().and_then(Path::parent)).as_deref() == Some(".claude")
        && let Some(chinh) = goc.ancestors().nth(3)
    {
        env = chinh.join(".secrets").join("trung_tam.env");
    }
    let tep_gc = env.parent().map(|d| d.join("google_client.json")).unwrap_or_default();
    let Ok(Some(chu)) = doc_chu(&tep_gc) else {
        return Ok(String::new());
    };
    let Ok(v) = json::doc(&chu) else {
        return Ok(String::new());
    };
    let J::Tu(t) = &v else {
        return nhuong("google_client.json không phải dict");
    };
    let con = [t.lay("installed"), t.lay("web")].into_iter().flatten().find(|x| x.co());
    let ma = match con {
        None => None,
        Some(J::Tu(c)) => c.lay("client_id"),
        Some(_) => return nhuong("google_client.json dạng lạ"),
    };
    match ma {
        Some(J::Chu(x)) => Ok(x.clone()),
        Some(x) if x.co() => nhuong("client_id không phải chuỗi"),
        _ => Ok(String::new()),
    }
}

/// Xét trước bộ `--rust-ci THƯ_MỤC` có sẵn: dạng bản Python sẽ ném lỗi hay gói khác (liên kết, tên lạ) → nhường.
fn xet_bo(d: &Path) -> Kq<()> {
    if let Err(LoiGoi::La(l)) = goi_tar::cac_tep(d) {
        return nhuong(l);
    }
    match kiem_bo_rust(d, None) {
        Err(KiemLoi::Nhuong(l)) => nhuong(l),
        _ => Ok(()),
    }
}

fn git(nx: &mut Ngoai, goc: &Path, cac: &[&str]) -> Kq<String> {
    let lenh = s(&[&["git"], cac].concat());
    nx.chay(&lenh, Some(goc), &[], true)?
        .map(|r| loi::py::cat(&r).to_string())
        .map_err(|ma| thoat_lenh(&lenh, ma))
}

pub fn chay(argv: &[String], nx: &mut Ngoai) -> Kq<()> {
    let Some(ts) = tham_so::doc(argv, &KHAI, &["--khoa"], &[["--rust-ci", "--rust"]]) else {
        return nhuong("tham số khác dạng đủ");
    };
    let may = ts.vi_tri.clone();
    let khoa = ts.mot("--khoa").unwrap_or_default().to_string();
    let ban_arg = ts.mot("--ban").unwrap_or("HEAD").to_string();
    let cai_dat = ts.mot("--cai-dat").filter(|x| !x.is_empty()).map(str::to_string);
    let (chi_van_hanh, bat_chap_viec, chi_in) = (ts.co("--chi-van-hanh"), ts.co("--bat-chap-viec"), ts.co("--chi-in"));
    let rust_ci = ts.mot("--rust-ci").map(str::to_string);
    let rust = ts.mot("--rust").map(tep::path);
    let kho = ts.mot("--rust-ci-repo").map(str::to_string);
    let dist_arg = ts.mot("--dist").map(tep::path);
    // p.error của bản Python (in kèm cách dùng của argparse)
    if rust.as_ref().is_some_and(|r| chi_van_hanh || !r.is_file())
        || rust_ci.is_some() && chi_van_hanh
        || rust_ci.as_deref().is_some_and(|d| !d.is_empty() && !Path::new(d).is_dir())
        || kho.as_deref().is_some_and(|k| rust_ci.as_deref() != Some("") || !la_kho(k))
        || dist_arg.as_ref().is_some_and(|d| chi_van_hanh || !d.join("index.html").is_file())
    {
        return nhuong("tham số bản Python báo lỗi");
    }
    // Xét trước mọi chỗ bản Python sẽ ném lỗi, khi chưa gọi lệnh ngoài nào
    let Ok(goc) = cau_hinh::tim_goc() else {
        return nhuong("không thấy thư mục dự án");
    };
    if !chi_in {
        let mut can = vec!["ssh", "scp"];
        // gh cần cho bộ Rust (--rust-ci) và bản dựng giao diện artifact (#1676; bản cũ còn dist đã commit thì bản Python
        // không cần gh — thiếu gh ở đây thì nhường, bản Python chạy)
        if rust_ci.as_deref() == Some("") || !chi_van_hanh && dist_arg.is_none() {
            can.push("gh");
        }
        if let Some(t) = can.iter().find(|t| !co_tren_path(t)) {
            return nhuong(format!("không thấy {t} trên PATH"));
        }
    }
    let ids = if cai_dat.is_some() { client_id(&goc)? } else { String::new() };
    if let Some(d) = rust_ci.as_deref().filter(|d| !d.is_empty()) {
        xet_bo(&tep::path(d))?;
    }
    if let Some(d) = &dist_arg
        && let Err(LoiGoi::La(l)) = goi_tar::cac_tep(d)
    {
        return nhuong(l);
    }
    let bam_rust = match &rust {
        Some(r) => Some(sha256_tep(r).or_else(|_| nhuong("không đọc được --rust"))?),
        None => None,
    };

    let ssh = s(&["-i", &khoa, "-o", "BatchMode=yes"]);
    let mut ra = Ra { nx, chi_in };
    if !chi_van_hanh && cai_dat.is_none() {
        // Việc đang làm sẽ bị cắt ngang và chỉ được nhận lại khi hết hạn thuê (mục 5e)
        let hoi = [s(&["ssh"]), ssh.clone(), s(&[&may, HOI])].concat();
        let ma = if chi_in {
            Ra::in_lenh(&hoi);
            0
        } else {
            ra.nx.goi(&hoi, None, &[], false)?.0
        };
        if ma == 2 && !bat_chap_viec {
            return Err(Dung::Thoat(
                "Dừng: máy chủ còn việc đang làm — chờ xong, hoặc thêm --bat-chap-viec".into(),
            ));
        }
    }
    let ban = git(ra.nx, &goc, &["rev-parse", "--short", &ban_arg])?;
    let (co_bo, co_dist) = {
        let tam = ThuMucTam::moi()?;
        let mut bo: Option<PathBuf> = None;
        let mut co_bo = false;
        let mut co_dist = false;
        if let Some(rc) = &rust_ci {
            let cay = git(ra.nx, &goc, &["rev-parse", &format!("{ban_arg}:rust")])?;
            let (b, sha_chay) = if rc.is_empty() {
                match tai_bo(
                    &cay,
                    &tam.0.join("rust"),
                    &mut ra,
                    &goc,
                    kho.as_deref(),
                    "banin-rust-oracle-",
                    WORKFLOW_ARM64,
                    "Rust",
                    "bộ",
                    "rust/",
                    "hoặc đưa --rust-ci <thư mục đã tải>",
                )? {
                    Some((d, sha)) => (Some(d), sha),
                    None => (None, None),
                }
            } else {
                (Some(tep::path(rc)), None)
            };
            if let Some(b) = &b {
                let nguon = kq_kiem(kiem_bo_rust(b, Some(&cay)))?;
                let lay = |k: &str| nguon.get(k).map_or("?", String::as_str);
                if let Some(sc) = &sha_chay
                    && nguon.get("commit") != Some(sc)
                {
                    return Err(bo_hong(&format!(
                        "NGUON ghi commit {}, lần chạy CI dựng từ {}",
                        dau(lay("commit"), 12),
                        dau(sc, 12)
                    )));
                }
                println!(
                    "Rust: bộ dựng từ commit {} (lần chạy CI {}), cây rust/ {} trùng bản {ban}; sha256 khớp",
                    dau(lay("commit"), 12),
                    lay("chay"),
                    dau(&cay, 12)
                );
            } else if !chi_in {
                println!("Rust: KHÔNG gửi kèm bộ Rust — đưa phần Python như cũ, máy chủ giữ bộ Rust đang có");
            }
            bo = b;
        }
        // Bản web (#1676) — như dua_len.py: dist đã commit trong bản cũ thì archive gói kèm; --dist dựng tay;
        // còn lại tải artifact dung-dist.yml đúng mã cây ui/web/, chưa có thì Dừng trước khi gửi bất cứ thứ gì.
        let mut dist: Option<PathBuf> = None;
        let mut da_commit = false;
        if !chi_van_hanh {
            da_commit = !git(ra.nx, &goc, &["ls-tree", "--name-only", &ban_arg, "--", "ui/web/dist/index.html"])?.is_empty();
            if let Some(d) = &dist_arg {
                println!(
                    "Bản web: dùng thư mục dist dựng tay {} (--dist) — không kiểm NGUON/sha256 của CI",
                    tep::chu(d)
                );
                dist = Some(d.clone());
            } else if da_commit {
                println!("Bản web: dist đã commit trong bản {ban} (bản cũ trước #1676) — git archive gói kèm như cũ");
            } else {
                let cay_web = git(ra.nx, &goc, &["rev-parse", &format!("{ban_arg}:ui/web")])?;
                let (bo_web, sha_web) = match tai_bo(
                    &cay_web,
                    &tam.0.join("dist"),
                    &mut ra,
                    &goc,
                    None,
                    "banin-dist-",
                    WORKFLOW_DIST,
                    "Bản web",
                    "bản dựng",
                    "ui/web/",
                    "hoặc dựng tay (cd ui/web && npm ci && npm run build) rồi thêm --dist ui/web/dist",
                )? {
                    Some((d, sha)) => (Some(d), sha),
                    None => (None, None),
                };
                if let Some(b) = &bo_web {
                    let nguon = kq_kiem(kiem_dist(b, &cay_web))?;
                    let lay = |k: &str| nguon.get(k).map_or("?", String::as_str);
                    if let Some(sc) = &sha_web
                        && nguon.get("commit") != Some(sc)
                    {
                        return Err(bo_hong(&format!(
                            "NGUON ghi commit {}, lần chạy CI dựng từ {}",
                            dau(lay("commit"), 12),
                            dau(sc, 12)
                        )));
                    }
                    println!(
                        "Bản web: bản dựng từ commit {} (lần chạy CI {}), cây ui/web/ {} trùng bản {ban}; sha256 khớp",
                        dau(lay("commit"), 12),
                        lay("chay"),
                        dau(&cay_web, 12)
                    );
                    dist = Some(b.join("dist"));
                } else if !chi_in {
                    return Err(Dung::Thoat(format!(
                        "Dừng: chưa có bản dựng giao diện cho bản {ban} — chưa đưa gì lên. Chạy workflow Dựng dist trên main \
                         rồi thử lại, hoặc dựng tay (cd ui/web && npm ci && npm run build) rồi thêm --dist ui/web/dist."
                    )));
                }
            }
        }
        let goi = tam.0.join("banin-ma.tar.gz");
        let lenh = [
            s(&["git", "archive", "--format=tar.gz", "-o", &tep::chu(&goi), &ban_arg, "--"]),
            s(&PHAN_MA),
        ]
        .concat();
        ra.nx.chay(&lenh, Some(&goc), &[], false)?.map_err(|ma| thoat_lenh(&lenh, ma))?;
        let co = std::fs::metadata(&goi)
            .map(|m| m.len())
            .or_else(|_| nhuong("không thấy gói git archive"))?;
        println!("Bản {ban}: {} → {may}", tep::mb(co));
        ra.ngoai(&[s(&["scp"]), ssh.clone(), s(&["-q", &tep::chu(&goi), &format!("{may}:{GOI}")])].concat())?;
        if let Some(d) = &dist {
            let goi_dist = tam.0.join("banin-dist.tar.gz");
            match goi_tar::goi_bo_tien_to(d, &goi_dist, "ui/web/dist/") {
                Ok(()) => {}
                Err(LoiGoi::La(l)) => return nhuong(l),
                Err(LoiGoi::Io(e)) => return nhuong(format!("không gói được bản web ({:?})", e.kind())),
            }
            let co = std::fs::metadata(&goi_dist).map(|m| m.len()).unwrap_or(0);
            println!("Bản web: {}", tep::mb(co));
            ra.ngoai(
                &[
                    s(&["scp"]),
                    ssh.clone(),
                    s(&["-q", &tep::chu(&goi_dist), &format!("{may}:{GOI_DIST}")]),
                ]
                .concat(),
            )?;
            co_dist = true;
        } else if chi_in && !chi_van_hanh && !da_commit && dist_arg.is_none() {
            ra.ngoai(
                &[
                    s(&["scp"]),
                    ssh.clone(),
                    s(&["-q", "<bản web tải về>", &format!("{may}:{GOI_DIST}")]),
                ]
                .concat(),
            )?;
            co_dist = true;
        }
        if let Some(b) = &bo {
            let goi_rust = tam.0.join("banin-rust.tar.gz");
            match goi_tar::goi_bo(b, &goi_rust) {
                Ok(()) => {}
                Err(LoiGoi::La(l)) => return nhuong(l),
                Err(LoiGoi::Io(e)) => return nhuong(format!("không gói được bộ Rust ({:?})", e.kind())),
            }
            let co = std::fs::metadata(&goi_rust).map(|m| m.len()).unwrap_or(0);
            println!("Bộ Rust: {}", tep::mb(co));
            ra.ngoai(
                &[
                    s(&["scp"]),
                    ssh.clone(),
                    s(&["-q", &tep::chu(&goi_rust), &format!("{may}:{GOI_RUST}")]),
                ]
                .concat(),
            )?;
            co_bo = true;
        } else if chi_in && rust_ci.as_deref() == Some("") {
            ra.ngoai(
                &[
                    s(&["scp"]),
                    ssh.clone(),
                    s(&["-q", "<bộ Rust tải về>", &format!("{may}:{GOI_RUST}")]),
                ]
                .concat(),
            )?;
            co_bo = true;
        }
        (co_bo, co_dist)
    };
    if let Some(r) = &rust {
        ra.ngoai(&[s(&["scp"]), ssh.clone(), s(&["-q", &tep::chu(r), &format!("{may}:/tmp/{RUST}")])].concat())?;
    }
    let mut lenh = vec![
        format!("sudo rm -rf {MOI}"),
        format!("sudo mkdir -p {MOI}"),
        format!("sudo tar -xzf {GOI} -C {MOI}"),
        format!("rm -f {GOI}"),
    ];
    if co_dist {
        lenh.push(format!("sudo tar -xzf {GOI_DIST} -C {MOI}"));
        lenh.push(format!("rm -f {GOI_DIST}"));
    }
    if rust.is_some() {
        lenh.push(format!("sudo install -D -m 755 /tmp/{RUST} {MOI}/rust/{RUST}"));
        lenh.push(format!("rm -f /tmp/{RUST}"));
    }
    if co_bo {
        lenh.push(format!("sudo mkdir -p {MOI}/rust"));
        lenh.push(format!("sudo tar -xzf {GOI_RUST} -C {MOI}/rust"));
        lenh.push(format!("rm -f {GOI_RUST}"));
    }
    if let Some(cd) = &cai_dat {
        lenh.push(format!("sudo bash {MOI}/trung_tam/trien_khai/cai_dat.sh '{cd}' '{ids}'"));
    }
    if chi_van_hanh {
        lenh.push(format!("sudo bash {MOI}/trung_tam/trien_khai/cai_van_hanh.sh"));
        lenh.push(format!("sudo rm -rf {MOI}"));
    } else {
        lenh.push(format!(
            "sudo bash {MOI}/trung_tam/trien_khai/cap_nhat.sh {ban}{}",
            bam_rust.map(|b| format!(" {b}")).unwrap_or_default()
        ));
    }
    ra.ngoai(&[s(&["ssh"]), ssh, s(&[&may, &lenh.join(" && ")])].concat())
}

#[cfg(test)]
mod tests {
    use super::*;

    fn bo_gia(d: &Path, cay: &str) {
        let _ = std::fs::remove_dir_all(d);
        let _ = std::fs::create_dir_all(d.join("ca"));
        let mut dong = Vec::new();
        for t in BO_RUST.iter().chain(&["ca/ca.py"]) {
            let p = d.join(t);
            let _ = std::fs::write(&p, format!("nhi phan {t}"));
            dong.push(format!("{}  {t}", sha256_tep(&p).unwrap_or_default()));
        }
        let _ = std::fs::write(d.join("NGUON"), format!("commit=0123456789abcdef\ncay_rust={cay}\nchay=42\n"));
        let _ = std::fs::write(d.join("SHA256SUMS"), dong.join("\n") + "\n");
    }

    #[test]
    fn kiem_bo_nhu_python() {
        let d = std::env::temp_dir().join(format!("banin_dua_len_bo_{}", std::process::id()));
        bo_gia(&d, "abc1234");
        assert_eq!(
            kiem_bo_rust(&d, Some("abc1234")).map(|n| n.get("chay").cloned()),
            Ok(Some("42".to_string()))
        );
        assert_eq!(
            kiem_bo_rust(&d, Some("fff")).err(),
            Some(KiemLoi::Hong(
                "bộ Rust dựng từ cây rust/ abc1234 (commit 0123456789ab), bản đưa lên có cây fff — không khớp".into()
            ))
        );
        let _ = std::fs::write(d.join("banin"), "khac");
        assert_eq!(kiem_bo_rust(&d, Some("abc1234")).err(), Some(KiemLoi::Hong("banin: lệch sha256".into())));
        let _ = std::fs::write(d.join("SHA256SUMS"), format!("{}  ../x\n", "0".repeat(64)));
        assert_eq!(
            kiem_bo_rust(&d, Some("abc1234")).err(),
            Some(KiemLoi::Hong(format!("dòng SHA256SUMS lạ: {}  ../x", "0".repeat(64))))
        );
        let _ = std::fs::write(d.join("SHA256SUMS"), "\n");
        assert_eq!(
            kiem_bo_rust(&d, Some("abc1234")).err(),
            Some(KiemLoi::Hong(
                "bộ Rust thiếu banin, banin-may-chu, banin-phu-phan-loai, libbanin_loi.so".into()
            ))
        );
        let _ = std::fs::write(d.join("NGUON"), b"\xff");
        assert!(matches!(kiem_bo_rust(&d, Some("abc1234")), Err(KiemLoi::Nhuong(_))));
        let _ = std::fs::remove_dir_all(&d);
    }

    #[test]
    fn lan_chay_dung_nguon_goc() {
        let ok = json::doc(
            r#"{"id": 7, "event": "push", "head_branch": "main", "path": ".github/workflows/arm64.yml@refs/heads/main",
                "repository": {"id": 1}, "head_repository": {"id": 1.0}}"#,
        )
        .unwrap_or_default();
        assert!(matches!(kiem_lan_chay(&ok, WORKFLOW_ARM64), Ok(Ok(()))));
        let pr = json::doc(
            r#"{"id": 8, "event": "pull_request", "head_branch": "main", "repository": {"id": 1}, "head_repository": {"id": 2}}"#,
        )
        .unwrap_or_default();
        assert_eq!(
            kiem_lan_chay(&pr, WORKFLOW_ARM64).ok(),
            Some(Err(
                "lần chạy CI 8 không phải push / chạy tay trên main của .github/workflows/arm64.yml trong kho này (event pull_request, \
                 nhánh main, None) — không dùng bộ của nó"
                    .to_string()
            ))
        );
        // bộ máy thợ Windows (rust.yml) không phải bộ Oracle
        let wf_khac = json::doc(
            r#"{"id": 9, "event": "push", "head_branch": "main", "path": ".github/workflows/rust.yml@refs/heads/main",
                "repository": {"id": 1}, "head_repository": {"id": 1}}"#,
        )
        .unwrap_or_default();
        assert!(matches!(kiem_lan_chay(&wf_khac, WORKFLOW_ARM64), Ok(Err(_))));
    }

    #[test]
    fn kho_dung_dang() {
        for k in ["a/b", "Chu-1/kho.phu_2"] {
            assert!(la_kho(k), "{k}");
        }
        for k in ["", "a", "a/", "/b", "a/b/c", "a b/c", "á/b", "a/b\n"] {
            assert!(!la_kho(k), "{k}");
        }
    }
}
