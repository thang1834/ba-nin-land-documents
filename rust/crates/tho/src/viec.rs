//! Làm một việc đã nhận (`tho.lam_mot_viec`, `lam_ocr`, `lam_buoc`, `lam_doi_ten`) → "xong" | "loi" | "mat_viec". Script của việc chạy
//! như bản Python (Bước 4, xuat_ban_do.py, trung_tam.tho_doi_ten); phần đọc bảng rà soát / JSON hồ sơ của việc OCR và tóm tắt
//! nhật ký của việc lỗi bằng Rust ([`crate::phu`]).

use std::fs;
use std::path::{Path, PathBuf};
use std::sync::Arc;
use std::time::{SystemTime, UNIX_EPOCH};

use base64::Engine;
use cau_hinh::json::{self, J, Tu};
use cau_hinh::tep;
use reqwest::Method;
use sha2::{Digest, Sha256};

use crate::chay::{self, Lenh};
use crate::giu_viec::GiuViec;
use crate::kho_dem::{KhoDem, TamThoi};
use crate::may_chu::{Kq, Loi, MayChu, Viec, tu};
use crate::nhat_ky;
use crate::{phu, py};

/// ký tự cuối của nhật ký giữ trong kết quả việc
pub const GIU_NHAT_KY: usize = 6000;
/// = may_tho.TRAN_WORKERS: "Hồ sơ xử lý song song" trang gửi kèm việc không vượt
pub const TRAN_WORKERS: i64 = 16;
/// số sha256 mỗi lần hỏi "tệp nào còn thiếu" (day_len.LO_BAM)
const LO_BAM: usize = 1000;
/// số hồ sơ mỗi lần gửi (day_len.LO_HO_SO)
const LO_HO_SO: usize = 50;
/// trong đối số của kế hoạch: thư mục địa bàn trong vùng tạm (may_tho.DAT)
const DAT: &str = "{dia_ban}";

/// Những thứ một việc cần ngoài máy chủ.
pub struct MoiTruong {
    pub goc_du_an: PathBuf,
    /// --workers: số hồ sơ Bước 4 song song
    pub workers: i64,
    pub thu_muc_tam: Option<PathBuf>,
    /// socket.gethostname()
    pub ten_may: String,
    /// --thu-muc-doi-ten: (tên hiện trên app, đường dẫn)
    pub thu_muc_doi_ten: Vec<(String, PathBuf)>,
    /// chủ máy thợ (GET /toi): (thiet_bi_id, nguoi_id)
    pub chu: Option<(J, J)>,
}

fn khac(cau: impl Into<String>) -> Loi {
    Loi::Khac(cau.into())
}

fn bay_gio() -> f64 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map(|d| d.as_secs_f64())
        .unwrap_or_default()
}

/// `tho.thanh_phan_la`: một thành phần đường dẫn (tên thư mục / tệp) máy thợ Windows không nhận — có ":" (ổ đĩa, luồng NTFS) hay ký
/// tự điều khiển; chỉ gồm dấu chấm / khoảng trắng ("..", ".. ", "...", " "); kết thúc bằng khoảng trắng (Win32 tự bỏ); tên thiết bị
/// Windows kể cả có đuôi (CON, NUL.txt, COM1…). Tên có chữ mà kết thúc bằng dấu chấm hay bắt đầu bằng dấu cách vẫn nhận (như bản
/// Python: thư mục hồ sơ quét đưa lên từ máy Mac / ZIP có thể mang tên như vậy).
fn thanh_phan_la(x: &str) -> bool {
    let ten = x.split('.').next().unwrap_or_default().trim_end().to_uppercase();
    let thiet_bi = matches!(ten.as_str(), "CON" | "PRN" | "AUX" | "NUL")
        || (ten.len() == 4 && (ten.starts_with("COM") || ten.starts_with("LPT")) && ten.ends_with(|c: char| ('1'..='9').contains(&c)));
    x.chars().any(|c| c == ':' || u32::from(c) < 32)
        || x.chars().all(|c| c == '.' || c.is_whitespace())
        || x.ends_with(char::is_whitespace)
        || thiet_bi
}

/// `goc / duong` của đường dẫn tương đối máy chủ gửi (`tho.trong_vung`): tuyệt đối, rỗng, có thành phần lạ ([`thanh_phan_la`]) →
/// [`Loi::GoiLa`], không ra ngoài `goc`.
fn noi_may_chu(goc: &Path, duong: &str) -> Kq<PathBuf> {
    let mut phan = duong.split(['/', '\\']).filter(|x| !x.is_empty() && *x != ".").peekable();
    if duong.starts_with(['/', '\\']) || phan.peek().is_none() || phan.any(thanh_phan_la) {
        return Err(Loi::GoiLa(format!("gói vùng tạm có đường dẫn lạ: {duong}")));
    }
    Ok(noi(goc, duong))
}

/// Script của kế hoạch máy thợ chạy → cờ nhận (`tho.SCRIPT_CHO_PHEP`).
const SCRIPT_CHO_PHEP: &[(&str, &[&str])] = &[("xuat_ban_do.py", &["--bo", "--dgn", "--ghi-de", "--to"])];

/// `tho.kiem_goi`: kiểm _tho.json của gói vùng tạm TRƯỚC khi kéo tệp / chạy gì → [`Loi::GoiLa`] ở thứ đầu tiên không nhận (cùng thứ
/// tự kiểm, cùng câu với bản Python). `ts`: tham số của việc OCR (None: việc chạy script của kế hoạch).
fn kiem_goi(goc: &Path, tho: &J, ts: Option<&J>) -> Kq<()> {
    let la = |x: String| Err(Loi::GoiLa(format!("gói vùng tạm có tham số lạ: {x}")));
    let mang = |x: &'_ J, ten: &str| match x {
        J::Ds(d) => Ok(d.clone()),
        _ => Err(Loi::GoiLa(format!("gói vùng tạm có tham số lạ: {ten}"))),
    };
    noi_may_chu(goc, &lay(tho, "ma_dia_ban")?.str())?;
    for t in &mang(lay(tho, "tep")?, "tep")? {
        noi_may_chu(goc, &lay(t, "duong")?.str())?;
        let sha = lay(t, "sha256")?.str();
        if sha.len() != 64 || !sha.bytes().all(|b| b.is_ascii_digit() || (b'a'..=b'f').contains(&b)) {
            return Err(Loi::GoiLa("gói vùng tạm có sha256 lạ".into()));
        }
    }
    if let Some(ts) = ts {
        if !matches!(ts, J::Tu(_)) {
            return la("tham_so".into());
        }
        let gia_tri: Vec<String> = ["don_vi", "ma_phien"]
            .iter()
            .filter_map(|k| ts.lay(k).filter(|x| x.co()).map(J::str))
            .collect();
        noi_may_chu(goc, &lay(tho, "thu_muc_nguon")?.str())?;
        noi_may_chu(goc, &lay(tho, "ma_phien")?.str())?;
        for x in &gia_tri {
            noi_may_chu(goc, x)?;
        }
        // giá trị đứng sau cờ của Bước 4 không được thành cờ khác
        let ocr_lai = match ts.lay("ocr_lai").filter(|x| x.co()) {
            Some(x) => mang(x, "ocr_lai")?,
            None => Vec::new(),
        };
        if let Some(x) = gia_tri
            .iter()
            .cloned()
            .chain(ocr_lai.iter().map(J::str))
            .find(|x| x.starts_with('-'))
        {
            return la(x);
        }
        return Ok(());
    }
    noi_may_chu(goc, &lay(tho, "thu_muc_dia_ban")?.str())?;
    for x in &mang(lay(tho, "day")?, "day")? {
        noi_may_chu(goc, &x.str())?;
    }
    let script = lay(tho, "script")?.str();
    let Some((_, co)) = SCRIPT_CHO_PHEP.iter().find(|(s, _)| *s == script) else {
        return Err(Loi::GoiLa(format!("gói vùng tạm gọi chương trình lạ: {script}")));
    };
    for a in mang(lay(tho, "doi_so")?, "doi_so")?.iter().map(J::str) {
        if a.starts_with('-') {
            if !co.contains(&a.as_str()) {
                return la(a);
            }
        } else if let Some((dau, duoi)) = a.split_once(DAT) {
            match duoi.strip_prefix('/') {
                Some(d) if dau.is_empty() && !duoi.contains(DAT) => noi_may_chu(goc, d)?,
                _ => return la(a),
            };
        } else if a.contains(['/', '\\']) || thanh_phan_la(&a) {
            return la(a);
        }
    }
    Ok(())
}

/// `goc / duong` (đường dẫn dạng posix).
pub fn noi(goc: &Path, duong: &str) -> PathBuf {
    let mut p = goc.to_path_buf();
    for x in duong.split(['/', '\\']).filter(|x| !x.is_empty() && *x != ".") {
        p.push(x);
    }
    p
}

/// `log.replace(str(goc), '').replace(str(goc) với "/", '')[-GIU_NHAT_KY:]`
fn log_gon(log: &str, goc: &Path) -> String {
    let s = tep::chu(goc);
    let gon = log.replace(&s, "").replace(&s.replace('\\', "/"), "");
    py::duoi(&gon, GIU_NHAT_KY).to_string()
}

fn doc_json(p: &Path) -> Kq<J> {
    let b = fs::read(p)?;
    json::doc_byte(&b).map_err(|h| khac(format!("JSONDecodeError ({}: {})", tep::ten(p), h.0)))
}

fn lay<'a>(j: &'a J, k: &str) -> Kq<&'a J> {
    j.lay(k).ok_or_else(|| khac(format!("KeyError: '{k}'")))
}

/// `thu(muc, ham)`: lỗi gửi (LoiMayChu) → LoiMayChu "<mục>: <câu>"; mất việc đi thẳng.
fn thu<T>(muc: &str, kq: Kq<T>) -> Kq<T> {
    kq.map_err(|e| match e {
        Loi::MayChu { cau, .. } => Loi::may_chu(format!("{muc}: {cau}")),
        e => e,
    })
}

/// `day_len.tai_tep_thieu`: hỏi máy chủ tệp nào trong `bam_cua` còn thiếu rồi tải lên phần thiếu → (số tệp, số byte).
pub fn tai_tep_thieu(mc: &MayChu, bam_cua: &[(String, PathBuf)], nhan: &str) -> Kq<(u64, u64)> {
    let (mut da_tai, mut byte_tai) = (0u64, 0u64);
    for lo in bam_cua.chunks(LO_BAM) {
        let than = tu([("sha256", J::Ds(lo.iter().map(|x| J::Chu(x.0.clone())).collect()))]);
        let thieu = thu(
            &format!("{nhan} — tệp"),
            mc.goi(Method::POST, "/api/v1/nhap/tep/thieu", Some(&than), None, false),
        )?;
        for sha in lay(&thieu, "thieu")?.ds().unwrap_or_default() {
            let sha = sha.str();
            let f = bam_cua
                .iter()
                .find(|x| x.0 == sha)
                .map(|x| x.1.clone())
                .ok_or_else(|| khac(format!("KeyError: '{sha}'")))?;
            let noi_dung = fs::read(&f)?;
            let co = noi_dung.len() as u64;
            thu(
                &format!("{nhan} — tệp {}", tep::ten(&f)),
                mc.goi(Method::PUT, &format!("/api/v1/nhap/tep/{sha}"), None, Some(noi_dung), false),
            )?;
            da_tai += 1;
            byte_tai += co;
        }
    }
    Ok((da_tai, byte_tai))
}

/// `{sha: file}` của Python (gán lại khóa đã có giữ chỗ cũ, đổi file).
fn them_bam(ds: &mut Vec<(String, PathBuf)>, sha: String, f: PathBuf) {
    match ds.iter_mut().find(|x| x.0 == sha) {
        Some(x) => x.1 = f,
        None => ds.push((sha, f)),
    }
}

/// `int(x)` của Python cho ô tham số (lỗi → None).
fn so_python(x: &J) -> Option<i64> {
    match x {
        J::Nguyen(n) => Some(*n),
        J::Dung(b) => Some(i64::from(*b)),
        J::Thuc(f) if f.is_finite() => Some(f.trunc() as i64),
        J::Chu(s) => {
            let s = loi::py::cat(s);
            let (am, so) = match s.strip_prefix('-') {
                Some(r) => (true, r),
                None => (false, s.strip_prefix('+').unwrap_or(s)),
            };
            loi::py::so_nguyen(&so.replace('_', ""))
                .filter(|_| !so.starts_with('_') && !so.ends_with('_') && !so.contains("__"))
                .map(|n| if am { -n } else { n })
        }
        _ => None,
    }
}

/// `tho.so_workers`: "Hồ sơ xử lý song song" trang gửi kèm (kẹp 1…TRAN_WORKERS), không có thì --workers của máy thợ.
pub fn so_workers(ts: &J, workers: i64) -> i64 {
    let w = ts.lay("workers").filter(|x| x.co()).and_then(so_python).unwrap_or(0);
    if w > 0 { w.clamp(1, TRAN_WORKERS) } else { workers }
}

/// `tho.lenh_buoc_4`
pub fn lenh_buoc_4(goc_du_an: &Path, ts: &J, workers: i64) -> Kq<Vec<String>> {
    let script = tep::chu(&goc_du_an.join("scripts").join("4_ocr_processor.py"));
    let co = |k: &str| ts.lay(k).is_some_and(J::co);
    if co("chi_tao_ra_soat") {
        return Ok(vec![script, "--dot".into(), lay(ts, "ma_phien")?.str(), "--chi-tao-ra-soat".into()]);
    }
    let mut l = vec![
        script,
        "--don-vi".into(),
        lay(ts, "don_vi")?.str(),
        "--workers".into(),
        so_workers(ts, workers).to_string(),
    ];
    if ts.lay("loai").and_then(J::chu) == Some("ddk") {
        l.extend(["--loai".into(), "ddk".into()]);
    }
    if co("ghi_de") {
        l.push("--ghi-de".into());
    }
    if co("ocr_lai") {
        l.push("--ocr-lai".into());
        l.extend(lay(ts, "ocr_lai")?.ds().unwrap_or_default().iter().map(J::str));
    }
    if co("ke_ca_da_lam") {
        l.push("--ke-ca-da-lam".into());
    }
    if ts.lay("sap_xep") == Some(&J::Dung(false)) {
        l.push("--khong-sap-xep".into());
    }
    Ok(l)
}

/// `[i/N]` trong một dòng nhật ký → (i, N, chữ i, chữ N) khi N ≠ 0.
fn tien_do(d: &str) -> Option<(f64, f64, String, String)> {
    static RE: std::sync::LazyLock<Option<regex::Regex>> = std::sync::LazyLock::new(|| regex::Regex::new(r"\[(\d+)/(\d+)\]").ok());
    let m = RE.as_ref()?.captures(d)?;
    let (a, b) = (m.get(1)?.as_str(), m.get(2)?.as_str());
    let (i, n) = (loi::py::so_nguyen(a)?, loi::py::so_nguyen(b)?);
    (n != 0).then(|| (i as f64, n as f64, a.to_string(), b.to_string()))
}

/// `giai_nen`: gói vùng tạm → `dich`; tên ra ngoài `dich` → lỗi.
fn giai_nen(zip_path: &Path, dich: &Path) -> Kq<()> {
    let f = fs::File::open(zip_path)?;
    let mut z = zip::ZipArchive::new(f).map_err(|e| Loi::GoiLa(format!("gói vùng tạm hỏng hoặc khai cỡ sai: {e}")))?;
    // Trần chống zip bomb (#1029), cùng số với trung_tam/tho.py giai_nen.
    let (mut tong, mut nen) = (0u64, 0u64);
    for i in 0..z.len() {
        let muc = z.by_index(i).map_err(|e| Loi::GoiLa(format!("gói vùng tạm hỏng hoặc khai cỡ sai: {e}")))?;
        tong = tong.saturating_add(muc.size()); // header zip64 cỡ gần u64::MAX không tràn vòng qua trần
        nen = nen.saturating_add(muc.compressed_size());
    }
    if z.len() > 50000 || tong > 2 * 1024 * 1024 * 1024
        || (tong as f64 / nen.max(1) as f64 > 200.0 && tong > 50 * 1024 * 1024)
    {
        return Err(Loi::GoiLa("gói vùng tạm quá lớn hoặc nghi zip bomb".into()));
    }
    fs::create_dir_all(dich)?;
    let mut da_thay = std::collections::HashSet::new();
    for i in 0..z.len() {
        let muc = z.by_index(i).map_err(|e| Loi::GoiLa(format!("gói vùng tạm hỏng hoặc khai cỡ sai: {e}")))?;
        let ten = muc.name().map_err(|_| Loi::GoiLa("gói vùng tạm hỏng hoặc khai cỡ sai: tên tệp trong gói".into()))?.into_owned();
        noi_may_chu(dich, &ten)?;
        // #1029: như bản Python — symlink (mode ở 16 bit cao external_attr, kể cả
        // ZIP nén trên Windows) và tên trùng không phân biệt hoa/thường bị từ chối
        // trước khi ghi bất kỳ tệp nào.
        if (muc.external_attributes() >> 16) & 0o170000 == 0o120000 {
            return Err(Loi::GoiLa(format!("gói vùng tạm có symlink: {ten}")));
        }
        if !muc.is_dir() {
            let khoa = ten.replace('\\', "/").trim_matches('/').to_lowercase();
            if !da_thay.insert(khoa) {
                return Err(Loi::GoiLa(format!(
                    "gói vùng tạm có tên trùng (không phân biệt hoa thường): {ten}"
                )));
            }
        }
    }
    let mut da_ghi = 0u64;
    for i in 0..z.len() {
        let mut muc = z.by_index(i).map_err(|e| Loi::GoiLa(format!("gói vùng tạm hỏng hoặc khai cỡ sai: {e}")))?;
        let ten = muc.name().map_err(|e| Loi::GoiLa(format!("gói vùng tạm hỏng hoặc khai cỡ sai: {e}")))?.into_owned();
        let p = noi(dich, &ten);
        if muc.is_dir() {
            fs::create_dir_all(&p)?;
            continue;
        }
        if let Some(cha) = p.parent() {
            fs::create_dir_all(cha)?;
        }
        let mut ra = fs::File::create(&p)?;
        da_ghi += std::io::copy(
            &mut std::io::Read::take(&mut muc, 2 * 1024 * 1024 * 1024 + 1 - da_ghi),
            &mut ra,
        )?;
        if da_ghi > 2 * 1024 * 1024 * 1024 {
            return Err(Loi::GoiLa("gói vùng tạm giải nén vượt trần".into()));
        }
    }
    Ok(())
}

/// Tệp của gói (`tho['tep']`) → kéo từ bộ đệm vào vùng tạm. `bao_moi_20`: việc OCR báo tiến độ, dừng khi mất việc.
fn keo_tep(mc: &MayChu, kho: &KhoDem, giu: &GiuViec, goc: &Path, cac_tep: &[J], bao_moi_20: bool) -> Kq<()> {
    let n = cac_tep.len();
    for (i, t) in cac_tep.iter().enumerate() {
        let i = i + 1;
        if bao_moi_20 && giu.da_mat() {
            return Err(Loi::Mat("mất việc lúc kéo tệp".into()));
        }
        let dich = noi_may_chu(goc, &lay(t, "duong")?.str())?;
        if let Some(cha) = dich.parent() {
            fs::create_dir_all(cha)?;
        }
        let co = match lay(t, "co")? {
            J::Nguyen(c) => u64::try_from(*c).ok(),
            _ => None,
        };
        fs::copy(kho.lay(mc, &lay(t, "sha256")?.str(), co)?, &dich)?;
        if bao_moi_20 && i % 20 == 0 {
            giu.bao(1.0 + 8.0 * i as f64 / n as f64, &format!("Đang kéo hồ sơ quét {i}/{n}"));
        }
    }
    Ok(())
}

/// `day_len.liet_ke_nguon` + cỡ, giờ sửa: {đường dẫn tương đối: (cỡ, giờ sửa ns)} mọi file (bỏ phần ẩn), theo thứ tự sorted().
fn anh_thu_muc(thu_muc: &Path) -> Vec<(String, (u64, u128))> {
    if !thu_muc.is_dir() {
        return Vec::new();
    }
    let mut ds = tep::cay(thu_muc);
    ds.sort_by_cached_key(|p| tep::khoa_sap(p));
    ds.into_iter()
        .filter_map(|f| {
            let m = fs::metadata(&f).ok().filter(fs::Metadata::is_file)?;
            let d = tep::tuong_doi(&f, thu_muc);
            if d.split('/').any(|x| x.starts_with('.')) {
                return None;
            }
            let gio = m.modified().ok()?.duration_since(UNIX_EPOCH).ok()?.as_nanos();
            Some((d, (m.len(), gio)))
        })
        .collect()
}

/// sha256 các JSON hồ sơ của phiên (`dot.glob('ho_so/*/*.json')`).
fn bam_json_ho_so(dot: &Path) -> Kq<Vec<(String, String)>> {
    let mut ra = Vec::new();
    if !dot.is_dir() {
        return Ok(ra);
    }
    for d in tep::con(&dot.join("ho_so")).unwrap_or_default() {
        if !d.is_dir() {
            continue;
        }
        for f in tep::con(&d).unwrap_or_default() {
            if f.is_file() && tep::co_duoi(&tep::ten(&f), ".json") {
                ra.push((tep::tuong_doi(&f, dot), py::bam(&f)?));
            }
        }
    }
    Ok(ra)
}

/// Việc `ocr` (Bước 4 trên vùng tạm) → "xong" | "loi".
pub fn lam_ocr(mt: &MoiTruong, giu: &GiuViec, kho: &KhoDem) -> Kq<&'static str> {
    let mc = Arc::clone(giu.mc());
    let v = giu.viec().clone();
    let bat_dau = bay_gio();
    let tam = TamThoi::moi(mt.thu_muc_tam.as_deref())?;
    let goc = tam.duong().join("goc");
    giu.bao(1.0, "Đang tải vùng tạm từ máy chủ");
    giu.gia_han_ngay()?;
    let goi = tam.duong().join("goi.zip");
    mc.tai_ve(&format!("/api/v1/tho/viec/{}/goi?lan_nhan={}", v.id, v.lan_nhan.str()), &goi)?;
    giai_nen(&goi, &goc)?;
    fs::remove_file(&goi)?;
    let tho = doc_json(&goc.join("_tho.json"))?;
    // tham số máy chủ đã chuẩn hóa (việc do Tiếp nhận / Nhập đơn xếp)
    let ts = tho.lay("tham_so").filter(|x| x.co()).cloned().unwrap_or_else(|| v.tham_so());
    kiem_goi(&goc, &tho, Some(&ts))?;
    keo_tep(&mc, kho, giu, &goc, lay(&tho, "tep")?.ds().unwrap_or_default(), true)?;
    let nguon = noi_may_chu(&goc, &lay(&tho, "thu_muc_nguon")?.str())?;
    let anh_nguon = anh_thu_muc(&nguon);
    let ma_dia_ban = lay(&tho, "ma_dia_ban")?.str();
    let ma_phien = lay(&tho, "ma_phien")?.str();
    let dot = phu::thu_muc_phien(&goc, &ma_dia_ban, &ma_phien)?;
    // bảng lúc trước Bước 4: giữ đúng kiểu ô (ngày, tập ô vàng) để so như bản Python
    let bang_truoc = phu::doc_cac_bang(&dot)?;
    let json_truoc = bam_json_ho_so(&dot)?;
    let tk = dot.join("tong_ket.json");
    let tk_truoc = fs::read(&tk).ok().filter(|_| tk.is_file());
    giu.bao(10.0, "Đang chạy Bước 4");
    giu.gia_han_ngay()?;
    // BANIN_LENH_RUST có buoc-4: `banin buoc-4` qua lớp bọc scripts/lenh_rust.py (nhường mã 75 → script Python), như máy làm việc
    let mut doi_so = lenh_buoc_4(&mt.goc_du_an, &ts, mt.workers)?;
    let script = if doi_so.is_empty() { String::new() } else { doi_so.remove(0) };
    let lenh = chay::lenh_script(&mt.goc_du_an, &script, doi_so);
    let mut moi_dong = |d: &str| {
        if let Some((i, n, a, b)) = tien_do(d) {
            giu.bao(10.0 + 78.0 * i / n, &format!("OCR hồ sơ {a}/{b}"));
        }
    };
    let (ma_thoat, log) = chay::chay_script(&mt.goc_du_an, &lenh, Some(&goc), &ma_dia_ban, giu, &mut moi_dong)?;
    if giu.da_mat() {
        return Err(Loi::Mat("mất việc lúc chạy Bước 4".into()));
    }
    let log_gon = log_gon(&log, &goc);
    let json_sau = bam_json_ho_so(&dot)?;
    let doi_json: Vec<String> = json_sau
        .iter()
        .filter(|(k, h)| json_truoc.iter().find(|x| &x.0 == k).map(|x| &x.1) != Some(h))
        .map(|x| x.0.clone())
        .collect();
    let tk_sau = fs::read(&tk).ok().filter(|_| tk.is_file());
    let goc_chu = tep::chu(&goc);
    if ma_thoat != 0 && tk_sau == tk_truoc && doi_json.is_empty() {
        mc.bao_loi(
            &v,
            &py::cau_loi(&log, &goc_chu),
            tu([("nhat_ky", J::Chu(log_gon)), ("ma_thoat", J::Nguyen(ma_thoat))]),
            false,
        )?;
        return Ok("loi");
    }
    if !dot.is_dir() {
        // không có hồ sơ mới và phiên chưa có gì: Bước 4 không tạo phiên
        mc.xong(
            &v,
            tu([
                ("ma_thoat", J::Nguyen(ma_thoat)),
                ("nhat_ky", J::Chu(log_gon)),
                ("khong_co_ho_so_moi", J::Dung(true)),
                ("may", J::Chu(mt.ten_may.clone())),
                ("giay", J::Nguyen(py::tron(bay_gio() - bat_dau))),
            ]),
        )?;
        return Ok("xong");
    }
    // --- đẩy kết quả: tổng kết + hồ sơ đổi, rồi bảng + nguồn + báo xong trong một lệnh
    giu.bao(90.0, "Đang đẩy kết quả lên máy chủ");
    giu.gia_han_ngay()?;
    let po = thu(
        "phiên",
        mc.goi(
            Method::PUT,
            &format!("/api/v1/nhap/dia-ban/{}/phien-ocr/{ma_phien}", lay(&tho, "dia_ban_id")?.str()),
            Some(&J::Tu(Tu::default())),
            None,
            false,
        ),
    )?;
    let ghi_de = ts.lay("ghi_de").is_some_and(J::co);
    let gui_ho_so = if doi_json.is_empty() {
        None
    } else {
        Some(phu::ho_so_de_gui(&mt.goc_du_an, &dot, &phu::ma_cua_json(&dot, &doi_json)?)?)
    };
    let thay_bang = ghi_de && !bang_truoc.is_empty();
    // bảng sau Bước 4 đọc không được (bản Rust không chắc, ô kiểu lạ): báo lỗi KHÔNG thử lại — thử lại là OCR lại cả phiên (gọi model
    // lần nữa) rồi gặp đúng bảng đó; lần đọc trước Bước 4 vẫn thử lại được (chưa tốn gì)
    let bang = match phu::doc_cac_bang(&dot).and_then(|sau| phu::doi_bang(&bang_truoc, &sau, thay_bang)) {
        Ok(b) => b,
        Err(e) => {
            nhat_ky::loi(&format!("việc {}: không đọc được bảng rà soát sau Bước 4: {e}", v.id));
            mc.bao_loi(
                &v,
                "Máy thợ không đọc được bảng rà soát sau Bước 4 — việc không tự làm lại (tránh OCR lại); báo quản trị viên.",
                tu([("nhat_ky", J::Chu(log_gon)), ("ma_thoat", J::Nguyen(ma_thoat))]),
                false,
            )?;
            return Ok("loi");
        }
    };
    let ho_so = match &gui_ho_so {
        Some(h) => day_ho_so(&mc, &lay(&po, "id")?.str(), h, &format!("phiên {ma_phien}"))?,
        None => J::Rong,
    };
    // --- thư mục nguồn: Bước 4 sắp xếp / ghép ảnh / đặt mã đơn → máy chủ áp phần khác
    let nguon_cu = lay(&tho, "nguon")?.tu().cloned().unwrap_or_default();
    let anh_sau = anh_thu_muc(&nguon);
    let mut sha_nguon: Vec<(String, J)> = Vec::new();
    for (d, m) in &anh_sau {
        let giu_cu = anh_nguon.iter().find(|x| &x.0 == d).map(|x| &x.1) == Some(m);
        let s = match nguon_cu.lay(d) {
            Some(s) if giu_cu => s.clone(),
            _ => J::Chu(py::bam(&noi(&nguon, d))?),
        };
        sha_nguon.push((d.clone(), s));
    }
    let bo: Vec<J> = nguon_cu
        .0
        .iter()
        .filter(|(d, s)| sha_nguon.iter().find(|x| &x.0 == d).map(|x| &x.1) != Some(s))
        .map(|(d, s)| tu([("duong", J::Chu(d.clone())), ("sha256", s.clone())]))
        .collect();
    let mut them = Vec::new();
    let mut bam_them = Vec::new();
    for (d, s) in &sha_nguon {
        if nguon_cu.lay(d) != Some(s) {
            let co = anh_sau.iter().find(|x| &x.0 == d).map_or(0, |x| x.1.0);
            them.push(tu([
                ("duong", J::Chu(d.clone())),
                ("sha256", s.clone()),
                ("co", J::from(co as usize)),
            ]));
            them_bam(&mut bam_them, s.str(), noi(&nguon, d));
        }
    }
    if !them.is_empty() {
        tai_tep_thieu(&mc, &bam_them, "hồ sơ quét")?;
    }
    let ket_qua = tu([
        ("ma_thoat", J::Nguyen(ma_thoat)),
        (
            "canh_bao",
            J::Chu(if ma_thoat != 0 {
                py::cau_loi(&log, &goc_chu)
            } else {
                String::new()
            }),
        ),
        ("nhat_ky", J::Chu(log_gon)),
        ("ho_so", ho_so),
        ("may", J::Chu(mt.ten_may.clone())),
        ("giay", J::Nguyen(py::tron(bay_gio() - bat_dau))),
    ]);
    let doc = |ten: &str| -> Kq<J> {
        let f = dot.join(ten);
        if f.is_file() { doc_json(&f) } else { Ok(J::Rong) }
    };
    let than = tu([
        ("lan_nhan", v.lan_nhan.clone()),
        ("manifest", doc("manifest.json")?),
        ("tong_ket", doc("tong_ket.json")?),
        ("thay_bang", J::Dung(thay_bang)),
        ("bang", bang),
        ("nguon", tu([("bo", J::Ds(bo)), ("them", J::Ds(them))])),
        ("ket_qua", ket_qua),
    ]);
    mc.goi(
        Method::POST,
        &format!("/api/v1/tho/viec/{}/ocr-xong", v.id),
        Some(&than),
        None,
        true,
    )?;
    Ok("xong")
}

/// Phần gửi của `day_len.day_ho_so` (phần đọc: [`phu::ho_so_de_gui`]): tải PDF máy chủ thiếu, gửi JSON theo lô → {them, sua, khong_doi, tai,
/// byte}.
fn day_ho_so(mc: &MayChu, phien_ocr_id: &str, h: &J, nhan: &str) -> Kq<J> {
    for d in h.lay("bo_qua").and_then(J::ds).unwrap_or_default() {
        nhat_ky::info(&d.str());
    }
    let mut bam_cua = Vec::new();
    for (sha, f) in lay(h, "bam_cua")?.tu().map(|t| t.0.as_slice()).unwrap_or_default() {
        them_bam(&mut bam_cua, sha.clone(), PathBuf::from(f.str()));
    }
    let (da_tai, byte_tai) = tai_tep_thieu(mc, &bam_cua, nhan)?;
    let lo = lay(h, "lo")?.ds().unwrap_or_default();
    let mut tong = [("them", 0i64), ("sua", 0), ("khong_doi", 0)];
    for phan in lo.chunks(LO_HO_SO) {
        let than = tu([("ho_so", J::Ds(phan.to_vec()))]);
        let kq = thu(
            &format!("{nhan} — hồ sơ"),
            mc.goi(
                Method::PUT,
                &format!("/api/v1/nhap/phien-ocr/{phien_ocr_id}/ho-so"),
                Some(&than),
                None,
                false,
            ),
        )?;
        for (k, n) in tong.iter_mut() {
            match lay(&kq, k)? {
                J::Nguyen(x) => *n += x,
                _ => return Err(khac(format!("TypeError: '{k}'"))),
            }
        }
    }
    nhat_ky::info(&format!(
        "✓ {nhan}: hồ sơ thêm {}, cập nhật {}, không đổi {}; tải {da_tai} tệp ({:.1} MB)",
        tong[0].1,
        tong[1].1,
        tong[2].1,
        byte_tai as f64 / 1e6
    ));
    Ok(tu([
        ("them", J::Nguyen(tong[0].1)),
        ("sua", J::Nguyen(tong[1].1)),
        ("khong_doi", J::Nguyen(tong[2].1)),
        ("tai", J::from(da_tai as usize)),
        ("byte", J::from(byte_tai as usize)),
    ]))
}

/// Việc chạy script trên cây tệp của địa bàn (`doc_ban_do`) → "xong" | "loi": kéo gói + file theo kế hoạch, chạy script không đổi,
/// đẩy file mới / đổi trong phạm vi kết quả.
pub fn lam_buoc(mt: &MoiTruong, giu: &GiuViec, kho: &KhoDem) -> Kq<&'static str> {
    let mc = Arc::clone(giu.mc());
    let v = giu.viec().clone();
    let bat_dau = bay_gio();
    let tam = TamThoi::moi(mt.thu_muc_tam.as_deref())?;
    let goc = tam.duong().join("goc");
    giu.bao(1.0, "Đang tải vùng tạm từ máy chủ");
    giu.gia_han_ngay()?;
    let goi = tam.duong().join("goi.zip");
    mc.tai_ve(&format!("/api/v1/tho/viec/{}/goi?lan_nhan={}", v.id, v.lan_nhan.str()), &goi)?;
    giai_nen(&goi, &goc)?;
    fs::remove_file(&goi)?;
    let tho = doc_json(&goc.join("_tho.json"))?;
    kiem_goi(&goc, &tho, None)?;
    keo_tep(&mc, kho, giu, &goc, lay(&tho, "tep")?.ds().unwrap_or_default(), false)?;
    let thu_muc = noi_may_chu(&goc, &lay(&tho, "thu_muc_dia_ban")?.str())?;
    // chay_doi_so: scripts/<script> + đối số, DAT thay bằng thư mục địa bàn trong vùng tạm
    let tm = tep::chu(&thu_muc);
    let doi_so: Vec<String> = lay(&tho, "doi_so")?
        .ds()
        .unwrap_or_default()
        .iter()
        .map(|a| a.str().replace(DAT, &tm))
        .collect();
    let script = lay(&tho, "script")?.str();
    giu.bao(15.0, &format!("Đang chạy {script}"));
    let lenh = chay::lenh_script(&mt.goc_du_an, &tep::chu(&mt.goc_du_an.join("scripts").join(&script)), doi_so);
    let ma_dia_ban = lay(&tho, "ma_dia_ban")?.str();
    let (ma_thoat, log) = chay::chay_script(&mt.goc_du_an, &lenh, Some(&goc), &ma_dia_ban, giu, &mut |_| {})?;
    if giu.da_mat() {
        return Err(Loi::Mat("mất việc lúc chạy script".into()));
    }
    let log_gon = log_gon(&log, &goc);
    let truoc = lay(&tho, "truoc")?.tu().cloned().unwrap_or_default();
    let bo_qua: Vec<String> = tho.lay("bo_qua").and_then(J::ds).unwrap_or_default().iter().map(J::str).collect();
    let mut ket_qua: Vec<(String, String, PathBuf)> = Vec::new();
    for tien_to in lay(&tho, "day")?.ds().unwrap_or_default() {
        let goc_day = noi_may_chu(&thu_muc, &tien_to.str())?;
        if !goc_day.is_dir() {
            continue;
        }
        let mut ds = tep::cay(&goc_day);
        ds.sort_by_cached_key(|p| tep::khoa_sap(p));
        for f in ds {
            let ten = tep::ten(&f);
            if !f.is_file() || matches!(py::duoi_tep(&ten).as_str(), ".tmp" | ".tam") || ten.starts_with("~$") || ten.starts_with('.') {
                continue;
            }
            let duong = tep::tuong_doi(&f, &thu_muc);
            if bo_qua.iter().any(|m| py::fnmatch(&duong, m)) {
                continue;
            }
            let sha = py::bam(&f)?;
            if truoc.lay(&duong).and_then(J::chu) != Some(sha.as_str()) {
                ket_qua.push((duong, sha, f));
            }
        }
    }
    let goc_chu = tep::chu(&goc);
    if ma_thoat != 0 && ket_qua.is_empty() {
        // dong_loi: ≤ 3 dòng ✗ cuối cho khung kết quả của trang
        let dong_loi = J::from(phu::dong_loi(&log_gon));
        mc.bao_loi(
            &v,
            &py::cau_loi(&log, &goc_chu).replace("Bước 4", "Bước"),
            tu([
                ("nhat_ky", J::Chu(log_gon)),
                ("ma_thoat", J::Nguyen(ma_thoat)),
                ("dong_loi", dong_loi),
            ]),
            false,
        )?;
        return Ok("loi");
    }
    giu.bao(90.0, "Đang đẩy kết quả lên máy chủ");
    giu.gia_han_ngay()?;
    let mut bam_cua = Vec::new();
    for (_, sha, f) in &ket_qua {
        them_bam(&mut bam_cua, sha.clone(), f.clone());
    }
    tai_tep_thieu(&mc, &bam_cua, "kết quả")?;
    let tep_ds: Vec<J> = ket_qua
        .iter()
        .map(|(d, sha, _)| {
            tu([
                ("duong", J::Chu(d.clone())),
                ("sha256", J::Chu(sha.clone())),
                ("truoc", truoc.lay(d).cloned().unwrap_or_default()),
            ])
        })
        .collect();
    let than = tu([
        ("lan_nhan", v.lan_nhan.clone()),
        ("tep", J::Ds(tep_ds)),
        (
            "ket_qua",
            tu([
                ("ma_thoat", J::Nguyen(ma_thoat)),
                (
                    "canh_bao",
                    J::Chu(if ma_thoat != 0 {
                        py::cau_loi(&log, &goc_chu).replace("Bước 4", "Bước")
                    } else {
                        String::new()
                    }),
                ),
                ("nhat_ky", J::Chu(log_gon)),
                ("may", J::Chu(mt.ten_may.clone())),
                ("giay", J::Nguyen(py::tron(bay_gio() - bat_dau))),
            ]),
        ),
    ]);
    mc.goi(
        Method::POST,
        &format!("/api/v1/tho/viec/{}/tep-xong", v.id),
        Some(&than),
        None,
        true,
    )?;
    Ok("xong")
}

/// `tho.cac_goc_doi_ten`: [đường dẫn] → [(tên hiện trên app, đường dẫn)]: tên là tên thư mục, trùng thì thêm " (2)"…
pub fn cac_goc_doi_ten(duong_dan: &[String]) -> Vec<(String, PathBuf)> {
    let mut ra: Vec<(String, PathBuf)> = Vec::new();
    for d in duong_dan {
        let p = tep::that(Path::new(d));
        let ten_goc = p
            .file_name()
            .map(|x| x.to_string_lossy().into_owned())
            .filter(|x| !x.is_empty())
            .unwrap_or_else(|| tep::chu(&p));
        let (mut ten, mut n) = (ten_goc, 1);
        while ra.iter().any(|x| x.0 == ten) {
            n += 1;
            ten = format!("{} ({n})", tep::ten(&p));
        }
        ra.push((ten, p));
    }
    ra
}

/// `p == goc or goc in p.parents` (Windows không phân biệt hoa thường). So theo từng phần của đường dẫn (Path::components) chứ không
/// theo chuỗi tách "\": gốc là gốc ổ đĩa / thư mục chia sẻ ("D:\", có dấu "\" cuối) vẫn chứa thư mục con như bản Python.
fn nam_trong(p: &Path, goc: &Path) -> bool {
    let phan = |x: &Path| -> Vec<String> {
        x.components()
            .map(|c| {
                let s = c.as_os_str().to_string_lossy();
                if cfg!(windows) { s.to_lowercase() } else { s.into_owned() }
            })
            .collect()
    };
    let (a, b) = (phan(p), phan(goc));
    a.len() >= b.len() && a.get(..b.len()) == Some(b.as_slice())
}

/// `tho.thu_muc_viec`: thư mục của việc đổi tên trên máy này; ngoài thư mục gốc đã khai / không có → Err(câu cho người dùng).
pub fn thu_muc_viec(mt: &MoiTruong, ts: &J, v: &Viec) -> Result<PathBuf, String> {
    let s = |k: &str| ts.lay(k).cloned().unwrap_or_default();
    if ts.lay("duong_dan").is_some_and(J::co) {
        let dung_chu = mt
            .chu
            .as_ref()
            .is_some_and(|(tb, nguoi)| v.j.lay("nguoi_tao_id").cloned().unwrap_or_default() == *nguoi && s("may_tho") == *tb);
        if !dung_chu {
            return Err("Máy thợ này chỉ nhận thư mục ngoài thư mục đã khai khi chính chủ máy thợ xếp việc".into());
        }
        let p = PathBuf::from(s("duong_dan").str());
        if !p.is_absolute() {
            return Err("Đường dẫn thư mục phải đầy đủ".into());
        }
        let p = tep::that(&p);
        if !p.is_dir() {
            return Err(format!("Không thấy thư mục \"{}\" trên máy này", s("duong_dan").str()));
        }
        return Ok(p);
    }
    let goc = match ts.lay("goc").and_then(J::chu) {
        Some(g) => mt.thu_muc_doi_ten.iter().find(|x| x.0 == g).map(|x| x.1.clone()),
        None => None,
    };
    let Some(goc) = goc else {
        return Err(format!("Máy thợ này không còn khai thư mục \"{}\"", s("goc").str()));
    };
    let p = if ts.lay("thu_muc").is_some_and(J::co) {
        tep::that(&goc.join(s("thu_muc").str()))
    } else {
        goc.clone()
    };
    if !nam_trong(&p, &goc) {
        return Err("Thư mục nằm ngoài thư mục gốc đã khai".into());
    }
    if !p.is_dir() {
        let ten = if ts.lay("thu_muc").is_some_and(J::co) {
            s("thu_muc")
        } else {
            s("goc")
        };
        return Err(format!("Không thấy thư mục \"{}\" trên máy thợ", ten.str()));
    }
    Ok(p)
}

/// `base64.b64decode` (không kiểm chặt: bỏ ký tự ngoài bảng mã).
fn giai_base64(s: &str) -> Kq<Vec<u8>> {
    let sach: String = s
        .chars()
        .filter(|c| c.is_ascii_alphanumeric() || matches!(c, '+' | '/' | '='))
        .collect();
    base64::engine::general_purpose::STANDARD
        .decode(sach)
        .map_err(|_| khac("binascii.Error (Incorrect padding)"))
}

/// Việc `doi_ten_doc` (đọc mã → kế hoạch + ảnh cắt dòng mã lên kho tệp) / `doi_ten_doi` (đổi tên theo kế hoạch người dùng đã duyệt)
/// trên thư mục nằm ở máy thợ → "xong" | "loi".
pub fn lam_doi_ten(mt: &MoiTruong, giu: &GiuViec) -> Kq<&'static str> {
    let mc = Arc::clone(giu.mc());
    let v = giu.viec().clone();
    let ts = v.tham_so();
    let bat_dau = bay_gio();
    let p = match thu_muc_viec(mt, &ts, &v) {
        Ok(p) => p,
        Err(cau) => {
            mc.bao_loi(&v, &format!("{cau}."), J::Rong, false)?;
            return Ok("loi");
        }
    };
    let tam = TamThoi::moi(mt.thu_muc_tam.as_deref())?;
    let ra = tam.duong().join("ra.json");
    let co = |k: &str| ts.lay(k).is_some_and(J::co);
    let doc = v.loai == "doi_ten_doc";
    let mut lenh: Vec<String> = vec![
        "-m".into(),
        "trung_tam.tho_doi_ten".into(),
        if doc { "doc" } else { "doi" }.into(),
        "--thu-muc".into(),
        tep::chu(&p),
        "--ra".into(),
        tep::chu(&ra),
    ];
    if co("gcn") {
        lenh.push("--gcn".into());
    }
    if doc {
        let ss = ts.lay("song_song").filter(|x| x.co()).map_or_else(|| "1".to_string(), J::str);
        lenh.extend(["--song-song".into(), ss]);
        if co("llm") {
            lenh.push("--llm".into());
        }
        if co("doc_lai") {
            lenh.push("--doc-lai".into());
        }
        giu.bao(2.0, "Đang đọc mã");
    } else {
        let sua = ts.lay("sua").filter(|x| x.co()).cloned().unwrap_or(J::Tu(Tu::default()));
        let f = tam.duong().join("sua.json");
        fs::write(&f, json::ghi(&sua, None, false))?;
        lenh.extend(["--sua".into(), tep::chu(&f)]);
        giu.bao(5.0, "Đang đổi tên");
    }
    giu.gia_han_ngay()?;
    let mut moi_dong = |d: &str| {
        if let Some((i, n, a, b)) = tien_do(d) {
            giu.bao(2.0 + 88.0 * i / n, &format!("Đọc mã {a}/{b} file"));
        }
    };
    let (ma_thoat, log) = chay::chay_script(&mt.goc_du_an, &Lenh::Python(lenh), None, "", giu, &mut moi_dong)?;
    if giu.da_mat() {
        return Err(Loi::Mat("mất việc lúc chạy đổi tên".into()));
    }
    let log_gon = py::duoi(&log.replace(&tep::chu(&p), "<thư mục>"), GIU_NHAT_KY).to_string();
    if ma_thoat != 0 || !ra.is_file() {
        let cau = py::cau_loi(&log, &tep::chu(tam.duong())).replace("Bước 4", "Đổi tên");
        mc.bao_loi(
            &v,
            &cau,
            tu([("nhat_ky", J::Chu(log_gon)), ("ma_thoat", J::Nguyen(ma_thoat))]),
            false,
        )?;
        return Ok("loi");
    }
    let mut kq = doc_json(&ra)?;
    let J::Tu(t) = &mut kq else {
        return Err(khac("TypeError: kết quả đổi tên không phải dict"));
    };
    let mut anh: Vec<(String, PathBuf)> = Vec::new();
    let co_ke_hoach = t.lay("ke_hoach").is_some_and(J::co);
    if co_ke_hoach {
        // ảnh cắt dòng mã → kho tệp; dòng kế hoạch giữ sha256 thay base64
        if let Some((_, J::Ds(ds))) = t.0.iter_mut().find(|x| x.0 == "ke_hoach") {
            for d in ds.iter_mut() {
                let J::Tu(dt) = d else {
                    if d.lay("anh").is_some_and(J::co) {
                        return Err(khac("TypeError: dòng kế hoạch"));
                    }
                    continue;
                };
                let Some(a) = dt.lay("anh").filter(|x| x.co()) else { continue };
                let b = giai_base64(&a.str())?;
                let sha = py::hex(&Sha256::digest(&b));
                let f = tam.duong().join(format!("{sha}.jpg"));
                fs::write(&f, &b)?;
                them_bam(&mut anh, sha.clone(), f);
                dt.dat("anh", sha);
            }
        } else if !matches!(t.lay("ke_hoach"), Some(J::Ds(_))) {
            return Err(khac("TypeError: ke_hoach"));
        }
        giu.bao(92.0, "Đang gửi kế hoạch lên máy chủ");
        tai_tep_thieu(&mc, &anh, "ảnh mã")?;
    }
    let thu_muc = match ts.lay("duong_dan").filter(|x| x.co()) {
        Some(d) => d.clone(),
        None => J::Chu(
            ["goc", "thu_muc"]
                .iter()
                .filter_map(|k| ts.lay(k).filter(|x| x.co()).map(J::str))
                .collect::<Vec<_>>()
                .join("/"),
        ),
    };
    t.dat("thu_muc", thu_muc);
    t.dat("nhat_ky_chay", log_gon);
    t.dat("may", mt.ten_may.clone());
    t.dat("giay", J::Nguyen(py::tron(bay_gio() - bat_dau)));
    mc.xong(&v, kq)?;
    Ok("xong")
}

/// Loại việc máy thợ làm được (`tho.LAM`) và loại cũ bỏ qua (`BO_LOAI_CU`).
pub const LAM: &[&str] = &["ocr", "doc_ban_do", "doi_ten_doc", "doi_ten_doi"];
pub const BO_LOAI_CU: &[&str] = &["buoc_1"];

/// `tho.lam_mot_viec`: việc `v` vừa nhận → "xong" | "loi" | "mat_viec". Lỗi không lường trước → báo lỗi (thử lại được) để việc không
/// treo. Loại việc lạ → Err (bản Python: KeyError làm dừng máy thợ).
pub fn lam_mot_viec(mt: &MoiTruong, mc: &Arc<MayChu>, v: Viec, kho: &KhoDem, nghi_gia_han: f64) -> Kq<&'static str> {
    if !LAM.contains(&v.loai.as_str())
        && !crate::anh::LAM_ANH.contains(&v.loai.as_str())
        && !crate::phieu::LAM_PHIEU.contains(&v.loai.as_str())
        && !crate::anh_don::LAM_ANH_DON.contains(&v.loai.as_str())
    {
        return Err(khac(format!("KeyError: '{}'", v.loai)));
    }
    nhat_ky::info(&format!(
        "nhận việc {} ({}, lần {}): {}",
        v.id,
        v.loai,
        v.lan_nhan.str(),
        v.j.lay("tham_so").map_or_else(|| "None".to_string(), J::str)
    ));
    let mut giu = GiuViec::bat(Arc::clone(mc), v.clone(), nghi_gia_han);
    let kq = match v.loai.as_str() {
        "ocr" => lam_ocr(mt, &giu, kho),
        "doc_ban_do" => lam_buoc(mt, &giu, kho),
        "anh_trang" => crate::anh::lam_anh_trang(mt, &giu),
        "doc_phieu" => crate::phieu::lam_doc_phieu(mt, &giu),
        "anh_don" => crate::anh_don::lam_anh_don(mt, &giu),
        _ => lam_doi_ten(mt, &giu),
    };
    let kq = match kq {
        Ok(k) => k,
        Err(Loi::Mat(c)) => {
            nhat_ky::canh_bao(&format!("việc {}: mất việc ({c}) — bỏ kết quả", v.id));
            giu.dung();
            return Ok("mat_viec");
        }
        Err(Loi::GoiLa(c)) => {
            nhat_ky::canh_bao(&format!("việc {}: từ chối ({c})", v.id));
            let cau = format!("Máy thợ từ chối việc này ({c}) — cập nhật máy thợ cho khớp máy chủ; vẫn lỗi thì báo quản trị viên.");
            let _ = mc.bao_loi(&v, &cau, J::Rong, false);
            giu.dung();
            return Ok("loi");
        }
        Err(e) => {
            nhat_ky::loi(&format!("việc {} lỗi: {e}", v.id));
            let cau = match &e {
                Loi::MayChu { cau, .. } => format!("Máy thợ không đẩy được kết quả lên máy chủ ({cau}) — việc sẽ được làm lại."),
                _ => "Máy thợ gặp lỗi khi làm việc này — báo quản trị viên xem nhật ký máy thợ.".to_string(),
            };
            let _ = mc.bao_loi(&v, &cau, J::Rong, true);
            giu.dung();
            return Ok("loi");
        }
    };
    giu.dung();
    nhat_ky::info(&format!("việc {}: {kq}", v.id));
    Ok(kq)
}

#[cfg(test)]
mod tests {
    use super::*;

    fn j(s: &str) -> J {
        json::doc(s).unwrap_or_default()
    }

    #[test]
    fn lenh_buoc_4_theo_tham_so() {
        let g = Path::new("G");
        let l = lenh_buoc_4(g, &j(r#"{"don_vi": "An Đức", "loai": "ddk", "ghi_de": true}"#), 3).unwrap_or_default();
        assert_eq!(
            l.get(1..),
            Some(&["--don-vi", "An Đức", "--workers", "3", "--loai", "ddk", "--ghi-de"].map(String::from)[..])
        );
        let l = lenh_buoc_4(
            g,
            &j(r#"{"don_vi": "X", "ocr_lai": ["A 1", "B 2"], "ke_ca_da_lam": true, "sap_xep": false}"#),
            4,
        )
        .unwrap_or_default();
        assert_eq!(
            l.get(4..),
            Some(&["4", "--ocr-lai", "A 1", "B 2", "--ke-ca-da-lam", "--khong-sap-xep"].map(String::from)[..])
        );
        let l = lenh_buoc_4(g, &j(r#"{"chi_tao_ra_soat": 1, "ma_phien": "p1"}"#), 4).unwrap_or_default();
        assert_eq!(l.get(1..), Some(&["--dot", "p1", "--chi-tao-ra-soat"].map(String::from)[..]));
        assert!(lenh_buoc_4(g, &j("{}"), 4).is_err());
    }

    #[test]
    fn so_workers_nhu_python() {
        for (ts, w) in [
            (r#"{"workers": 8}"#, 8),
            (r#"{"workers": 99}"#, 16),
            (r#"{"workers": "3"}"#, 3),
            (r#"{"workers": " 5 "}"#, 5),
            (r#"{"workers": "3.5"}"#, 4),
            (r#"{"workers": 2.9}"#, 2),
            (r#"{"workers": -2}"#, 4),
            (r#"{"workers": null}"#, 4),
            (r#"{"workers": true}"#, 1),
            ("{}", 4),
        ] {
            assert_eq!(so_workers(&j(ts), 4), w, "{ts}");
        }
    }

    #[test]
    fn tien_do_trong_dong() {
        assert_eq!(tien_do("   • [3/10] HS2").map(|x| (x.0, x.1)), Some((3.0, 10.0)));
        assert!(tien_do("[1/0]").is_none() && tien_do("1/2").is_none());
    }

    #[test]
    fn goc_doi_ten_trung_ten() {
        let t = std::env::temp_dir();
        let a = t.join("banin_tho_thu_a").join("Ho so");
        let b = t.join("banin_tho_thu_b").join("Ho so");
        let ds = cac_goc_doi_ten(&[tep::chu(&a), tep::chu(&b), tep::chu(&a)]);
        assert_eq!(
            ds.iter().map(|x| x.0.as_str()).collect::<Vec<_>>(),
            ["Ho so", "Ho so (2)", "Ho so (3)"]
        );
        assert!(nam_trong(&a.join("x"), &a) && nam_trong(&a, &a) && !nam_trong(&b, &a));
        // gốc ổ đĩa / thư mục chia sẻ có "\" cuối (fs::canonicalize trả vậy): thư mục con vẫn nằm trong
        if cfg!(windows) {
            assert!(nam_trong(Path::new(r"D:\Lo 1"), Path::new(r"D:\")) && nam_trong(Path::new(r"d:\"), Path::new(r"D:\")));
            assert!(nam_trong(Path::new(r"\\NAS\scan\Lo 1"), Path::new(r"\\NAS\scan\")));
            assert!(!nam_trong(Path::new(r"D:\Ho so 2\x"), Path::new(r"D:\Ho so")) && !nam_trong(Path::new(r"E:\x"), Path::new(r"D:\")));
        }
    }

    #[test]
    fn noi_duong_posix() {
        assert!(noi_may_chu(Path::new("G"), "a/../../x").is_err() && noi_may_chu(Path::new("G"), "C:/x").is_err());
        for d in ["/etc/x", r"\\may\chia\x", r"a\..\x", "", "./", "a/b:luong"] {
            assert!(matches!(noi_may_chu(Path::new("G"), d), Err(Loi::GoiLa(_))), "{d}");
        }
        assert!(noi_may_chu(Path::new("G"), "data/x.pdf").is_ok());
        let p = noi(Path::new("G"), "data/./x//y.pdf");
        assert_eq!(p, Path::new("G").join("data").join("x").join("y.pdf"));
    }

    /// Gói `_tho.json` độc: mỗi ca đổi một khóa của gói lành → câu từ chối (None: nhận). Cùng bảng ca với bản Python
    /// (tests/test_tho_goi_la.py).
    #[test]
    fn kiem_goi_tu_choi_goi_doc() {
        let sha = "ab".repeat(32);
        let buoc = format!(
            r#"{{"ma_dia_ban": "t/x", "tep": [{{"duong": "data/t/x/a.dgn", "sha256": "{sha}", "co": 1}}], "thu_muc_dia_ban": "data/t/x",
            "day": ["ban_do/bo_a/"], "script": "xuat_ban_do.py", "doi_so": ["--bo", "bo_a", "--dgn", "{{dia_ban}}/dau_vao/a.dgn", "--to", "81"]}}"#
        );
        let ocr = format!(
            r#"{{"ma_dia_ban": "t/x", "tep": [{{"duong": "data/t/x/a.pdf", "sha256": "{sha}", "co": 1}}], "thu_muc_nguon": "data/t/x/quet/Thôn A",
            "ma_phien": "p1"}}"#
        );
        let ts = j(r#"{"don_vi": "Thôn A", "ma_phien": "p1", "ocr_lai": ["AB 1"]}"#);
        let doi = |goc: &str, khoa: &str, gia_tri: &str| {
            let mut t = j(goc);
            if let J::Tu(tu) = &mut t {
                tu.dat(khoa, j(gia_tri));
            }
            t
        };
        let cau = |kq: Kq<()>| match kq {
            Ok(()) => None,
            Err(Loi::GoiLa(c)) => Some(c),
            Err(e) => Some(format!("lỗi khác: {e}")),
        };
        let g = Path::new("G");
        assert_eq!(cau(kiem_goi(g, &j(&buoc), None)), None);
        assert_eq!(cau(kiem_goi(g, &j(&ocr), Some(&ts))), None);
        for (khoa, gia_tri, mong) in [
            (
                "script",
                r#""1_process_land_data.py""#,
                "gói vùng tạm gọi chương trình lạ: 1_process_land_data.py",
            ),
            (
                "script",
                r#""../xuat_ban_do.py""#,
                "gói vùng tạm gọi chương trình lạ: ../xuat_ban_do.py",
            ),
            (
                "script",
                r#""C:\\Windows\\x.py""#,
                "gói vùng tạm gọi chương trình lạ: C:\\Windows\\x.py",
            ),
            ("doi_so", r#"["--out", "x"]"#, "gói vùng tạm có tham số lạ: --out"),
            ("doi_so", r#"["--dgn", "C:\\x.dgn"]"#, "gói vùng tạm có tham số lạ: C:\\x.dgn"),
            (
                "doi_so",
                r#"["--dgn", "{dia_ban}/../../x.dgn"]"#,
                "gói vùng tạm có đường dẫn lạ: ../../x.dgn",
            ),
            (
                "doi_so",
                r#"["--dgn", "x{dia_ban}/a.dgn"]"#,
                "gói vùng tạm có tham số lạ: x{dia_ban}/a.dgn",
            ),
            ("doi_so", r#"["--bo", ".."]"#, "gói vùng tạm có tham số lạ: .."),
            ("thu_muc_dia_ban", r#""../ngoai""#, "gói vùng tạm có đường dẫn lạ: ../ngoai"),
            ("thu_muc_dia_ban", r#""C:/ngoai""#, "gói vùng tạm có đường dẫn lạ: C:/ngoai"),
            ("day", r#"["ban_do/bo_a/", "../.."]"#, "gói vùng tạm có đường dẫn lạ: ../.."),
            ("day", r#"["/ngoai"]"#, "gói vùng tạm có đường dẫn lạ: /ngoai"),
            ("ma_dia_ban", r#""../../x""#, "gói vùng tạm có đường dẫn lạ: ../../x"),
            (
                "tep",
                r#"[{"duong": "/ngoai/a.dgn", "sha256": "ab", "co": 1}]"#,
                "gói vùng tạm có đường dẫn lạ: /ngoai/a.dgn",
            ),
            (
                "tep",
                r#"[{"duong": "a/../../b.dgn", "sha256": "ab", "co": 1}]"#,
                "gói vùng tạm có đường dẫn lạ: a/../../b.dgn",
            ),
            (
                "tep",
                r#"[{"duong": "a.dgn", "sha256": "..\\..\\x", "co": 1}]"#,
                "gói vùng tạm có sha256 lạ",
            ),
            // thành phần Win32 đổi nghĩa / không ghi đúng tên: chỉ chấm và khoảng trắng, kết thúc bằng khoảng trắng, tên thiết bị
            (
                "thu_muc_dia_ban",
                r#"".. /.. /ngoai""#,
                "gói vùng tạm có đường dẫn lạ: .. /.. /ngoai",
            ),
            ("thu_muc_dia_ban", r#"" ../x""#, "gói vùng tạm có đường dẫn lạ:  ../x"),
            ("thu_muc_dia_ban", r#""   ""#, "gói vùng tạm có đường dẫn lạ:    "),
            ("thu_muc_dia_ban", r#""data/.../x""#, "gói vùng tạm có đường dẫn lạ: data/.../x"),
            ("thu_muc_dia_ban", r#""data/x /y""#, "gói vùng tạm có đường dẫn lạ: data/x /y"),
            ("thu_muc_dia_ban", r#""data/a\tb""#, "gói vùng tạm có đường dẫn lạ: data/a\tb"),
            ("thu_muc_dia_ban", r#""data/a.txt:x""#, "gói vùng tạm có đường dẫn lạ: data/a.txt:x"),
            ("day", r#"["data/NUL"]"#, "gói vùng tạm có đường dẫn lạ: data/NUL"),
            ("day", r#"["data/nul.txt"]"#, "gói vùng tạm có đường dẫn lạ: data/nul.txt"),
            ("day", r#"["Com1 .x/a"]"#, "gói vùng tạm có đường dẫn lạ: Com1 .x/a"),
            ("day", r#"["lpt9"]"#, "gói vùng tạm có đường dẫn lạ: lpt9"),
            ("doi_so", r#"["--bo", "NUL"]"#, "gói vùng tạm có tham số lạ: NUL"),
            ("doi_so", r#"["--bo", "bo_a "]"#, "gói vùng tạm có tham số lạ: bo_a "),
            // sai kiểu
            ("tep", "{}", "gói vùng tạm có tham số lạ: tep"),
            ("day", r#""ket_qua""#, "gói vùng tạm có tham số lạ: day"),
            ("doi_so", r#""--bo""#, "gói vùng tạm có tham số lạ: doi_so"),
            ("script", "5", "gói vùng tạm gọi chương trình lạ: 5"),
        ] {
            assert_eq!(
                cau(kiem_goi(g, &doi(&buoc, khoa, gia_tri), None)).as_deref(),
                Some(mong),
                "{khoa} {gia_tri}"
            );
        }
        for (khoa, gia_tri, mong) in [
            (
                "thu_muc_nguon",
                r#""../../Documents""#,
                "gói vùng tạm có đường dẫn lạ: ../../Documents",
            ),
            ("ma_phien", r#""../p""#, "gói vùng tạm có đường dẫn lạ: ../p"),
            (
                "tep",
                r#"[{"duong": "D:\\a.pdf", "sha256": "ab", "co": 1}]"#,
                "gói vùng tạm có đường dẫn lạ: D:\\a.pdf",
            ),
        ] {
            assert_eq!(
                cau(kiem_goi(g, &doi(&ocr, khoa, gia_tri), Some(&ts))).as_deref(),
                Some(mong),
                "{khoa} {gia_tri}"
            );
        }
        for (ts_doc, mong) in [
            (
                r#"{"don_vi": "../../Documents", "ma_phien": "p1"}"#,
                "gói vùng tạm có đường dẫn lạ: ../../Documents",
            ),
            (
                r#"{"don_vi": "Thôn A", "ma_phien": "C:\\p"}"#,
                "gói vùng tạm có đường dẫn lạ: C:\\p",
            ),
            (
                r#"{"don_vi": "Thôn A", "ma_phien": "p1", "ocr_lai": ["AB 1", "--source"]}"#,
                "gói vùng tạm có tham số lạ: --source",
            ),
            (
                r#"{"don_vi": "--source", "ma_phien": "p1"}"#,
                "gói vùng tạm có tham số lạ: --source",
            ),
            (
                r#"{"don_vi": "Thôn A ", "ma_phien": "p1"}"#,
                "gói vùng tạm có đường dẫn lạ: Thôn A ",
            ),
            (
                r#"{"don_vi": "Thôn A", "ma_phien": "p1", "ocr_lai": "AB 1"}"#,
                "gói vùng tạm có tham số lạ: ocr_lai",
            ),
            (r#"["don_vi"]"#, "gói vùng tạm có tham số lạ: tham_so"),
        ] {
            assert_eq!(cau(kiem_goi(g, &j(&ocr), Some(&j(ts_doc)))).as_deref(), Some(mong), "{ts_doc}");
        }
        // tên hợp lệ thật không bị từ chối nhầm: dấu tiếng Việt, dấu cách / dấu chấm / ngoặc ở giữa, tên bắt đầu bằng chữ của tên
        // thiết bị, tên kết thúc bằng dấu chấm hay bắt đầu bằng dấu cách (thư mục hồ sơ quét từ máy Mac / ZIP)
        for d in [
            "data/Bá Nin/xã A (1)/Rà soát Thôn A.xlsx",
            "data/t/x/dau_vao/ban_do/bo_a/DC81.dgn",
            "data/t/x/quet/Thôn Đông/AB 123456/AB 123456 - GCN.pdf",
            "data/t/x/quet/HS ông A./ a.pdf",
            "data/console/COM10/LPT/Con dấu.pdf",
            "data/v1.2/a..b/x.tar.gz",
        ] {
            assert!(noi_may_chu(g, d).is_ok(), "{d}");
        }
    }
}
