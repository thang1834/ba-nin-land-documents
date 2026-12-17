//! Hồ sơ quét: tên file <Mã> - GCN / GT.pdf, ảnh chụp, sắp xếp vào <Mã>/, hồ sơ đã OCR của địa bàn (scripts/ocr/ingest.py, config.py).

use std::collections::{HashMap, HashSet};
use std::fs;
use std::io::Read;
use std::path::{Path, PathBuf};
use std::sync::LazyLock;

use loi::chu::nfc;
use loi::ma::{MA_TAM_TIEN_TO, khoa_ma_ho_so, la_ma_ddk, ma_tu_thu_muc, ten_thu_muc_ho_so};
use loi::py;
use regex::Regex;
use sha2::{Digest, Sha256};

use crate::duong_dan::CuaDiaBan;
use crate::json::J;
use crate::loi::{Kq, tep as loi_tep};
use crate::phien;
use crate::tep::{self, TuDien, khoa_duong};

pub const THU_MUC_BO_QUA: &str = "_bo_qua";
pub const THU_MUC_ANH_DA_GHEP: &str = "_anh_da_ghep";
const DUOI_ANH: [&str; 5] = [".jpg", ".jpeg", ".png", ".tif", ".tiff"];
const LY_DO_ANH_KHONG_MA: &str =
    "Ảnh không rõ mã hồ sơ — đặt ảnh trong thư mục <Mã>/ hoặc đặt tên \"<Mã> - GCN 1.jpg\" / \"<Mã> - GT 1.jpg\"";

#[allow(clippy::expect_used)] // mẫu viết sẵn, test chạy qua
static NAME_RE: LazyLock<Regex> = LazyLock::new(|| {
    let mau = r"(?i)^(?P<ma>.*?)~*[-_ ]~*(?P<loai>GCN|GT|DDK|TBXN)(?:~*[-_ ]~*(?P<ghichu>.*?))?~*\.pdf\n?$";
    Regex::new(&mau.replace('~', r"[\s\x1c-\x1f]")).expect("mẫu viết sẵn")
});

/// Tên file đã tách (ingest.parse_name); `ly_do` khác '' khi tên không hợp lệ cho OCR.
#[derive(Debug, Clone, Default, PartialEq, Eq)]
pub struct TenFile {
    pub ma: String,
    pub loai: String,
    pub ghi_chu: String,
    pub ly_do: String,
}

/// `parse_name`
pub fn parse_name(name: &str) -> TenFile {
    let Some(m) = NAME_RE.captures(name) else {
        return TenFile {
            ly_do: "Sai cú pháp tên file (cần <Mã hồ sơ>-GCN.pdf hoặc <Mã hồ sơ>-GT.pdf)".to_string(),
            ..TenFile::default()
        };
    };
    let nhom = |k: &str| m.name(k).map_or("", |x| py::cat(x.as_str())).to_string();
    let mut t = TenFile {
        ma: nhom("ma"),
        loai: nhom("loai").to_uppercase(),
        ghi_chu: nhom("ghichu"),
        ly_do: String::new(),
    };
    if t.ma.is_empty() {
        t.ly_do = "Thiếu mã hồ sơ trước dấu \"-\"".to_string();
    } else if t.loai != "GCN" && t.loai != "GT" {
        t.ly_do = format!("Loại tài liệu {} không thuộc phạm vi OCR (chỉ GCN/GT)", t.loai);
    }
    t
}

/// TEN_NGAN_RE: 'GCN.pdf', 'GT 2.pdf', 'GCN1.pdf' → (loại như trong tên, phần còn lại trước .pdf)
fn ten_ngan(ten: &str) -> Option<(&str, &str)> {
    let loai = ["GCN", "GT"]
        .into_iter()
        .find_map(|l| ten.get(..l.len()).filter(|d| d.eq_ignore_ascii_case(l)))?;
    let con = ten.get(loai.len()..)?;
    // chữ ngay sau loại ("GTN.pdf") là loại khác
    if con.chars().next().is_some_and(|c| py::la_tu(c) && !py::la_d(c) && c != '_') {
        return None;
    }
    let than = con.get(..con.len().checked_sub(4)?)?;
    let duoi = con.get(than.len()..)?;
    (duoi.eq_ignore_ascii_case(".pdf") && !than.contains('\n')).then(|| (loai, than.trim_end_matches(py::la_trang)))
}

/// `is_ho_so_folder_name`: "CV 300012" — `[A-Za-z]{1,3}\s?\d{3,9}`
pub fn la_ten_thu_muc_ho_so(ten: &str) -> bool {
    let t = py::cat(ten);
    let so = t.trim_start_matches(|c: char| c.is_ascii_alphabetic());
    let chu = t.len() - so.len();
    let so = so.strip_prefix(py::la_trang).unwrap_or(so);
    (1..=3).contains(&chu) && (3..=9).contains(&py::dai(so)) && so.chars().all(py::la_d)
}

/// `ten_day_du`: ('GCN.pdf', 'CV 300012') → 'CV 300012 - GCN.pdf'
pub fn ten_day_du(ten: &str, thu_muc: &str) -> Option<String> {
    let ten = nfc(ten);
    let (loai, con) = ten_ngan(&ten)?;
    let ma = ma_tu_thu_muc(thu_muc);
    if ma.is_empty() {
        return None;
    }
    let cach = if con.is_empty() || con.starts_with([' ', '-', '_']) {
        ""
    } else {
        " "
    };
    let moi = format!("{ma} - {loai}{cach}{con}{}", ten.get(ten.len() - 4..)?);
    let t = parse_name(&moi);
    (t.ma == ma && t.ly_do.is_empty()).then_some(moi)
}

/// (thư mục cha, tên) của đường dẫn tương đối dạng 'a/b/c'
fn tach(rel: &str) -> (Vec<String>, String) {
    let mut phan: Vec<String> = rel.replace('\\', "/").split('/').map(str::to_string).collect();
    let ten = phan.pop().unwrap_or_default();
    (phan, ten)
}

/// `ten_dich`: tên file sau khi sắp xếp / tiếp nhận
pub fn ten_dich(rel: &str) -> String {
    let (cha, ten) = tach(rel);
    ten_day_du(&ten, cha.last().map_or("", String::as_str)).unwrap_or(ten)
}

/// `nham_thu_muc`: PDF nằm trong thư mục con mang tên mã khác?
pub fn nham_thu_muc(path: &Path, root: &Path, ma: &str) -> bool {
    let cha = path.parent().unwrap_or(path);
    let ten = tep::ten(cha);
    !ma.is_empty() && tep::that(cha) != tep::that(root) && ten_thu_muc_ho_so(ma) != ten && la_ten_thu_muc_ho_so(&ten)
}

pub fn la_anh(ten: &str) -> bool {
    let t = ten.to_lowercase();
    DUOI_ANH.iter().any(|d| t.ends_with(d))
}

/// Bỏ thư mục mang tên mã ở cuối rồi thêm thư mục <Mã>/: chỗ của hồ sơ trong "bộ" gần nhất.
fn thu_muc_trong_bo(cha: &[String], ma: &str) -> String {
    let mut base = cha.to_vec();
    while base.last().is_some_and(|x| la_ten_thu_muc_ho_so(x)) {
        base.pop();
    }
    base.push(ten_thu_muc_ho_so(ma));
    base.join("/")
}

/// Ảnh: (thư mục <Mã>/ tương đối, mã, loại) hoặc lý do không xác định được (`ma_loai_anh`).
pub fn ma_loai_anh(rel: &str) -> Result<(String, String, String), String> {
    let (cha, ten) = tach(rel);
    let goc = nfc(ten.rsplit_once('.').map_or(ten.as_str(), |x| x.0));
    let ma_tm = cha.last().map_or_else(String::new, |x| ma_tu_thu_muc(x));
    let ten_pdf = format!("{goc}.pdf");
    if let Some((loai, _)) = ten_ngan(&ten_pdf).filter(|_| !ma_tm.is_empty()) {
        return Ok((cha.join("/"), ma_tm, loai.to_uppercase()));
    }
    let t = parse_name(&ten_pdf);
    if !t.ma.is_empty() && t.ly_do.is_empty() {
        let ma = py::noi_tu(&t.ma);
        let cho = if cha.last() == Some(&ten_thu_muc_ho_so(&ma)) {
            cha.join("/")
        } else {
            thu_muc_trong_bo(&cha, &ma)
        };
        return Ok((cho, ma, t.loai));
    }
    if !ma_tm.is_empty() && t.loai.is_empty() {
        return Ok((cha.join("/"), ma_tm, "GCN".to_string()));
    }
    Err(if !t.ma.is_empty() && !t.loai.is_empty() {
        t.ly_do
    } else {
        LY_DO_ANH_KHONG_MA.to_string()
    })
}

/// Sắp theo từng phần đường dẫn, không phân biệt hoa thường; "\" → "/".
fn xep(files: &[String]) -> Vec<String> {
    let mut ds: Vec<String> = files.iter().map(|r| r.replace('\\', "/")).collect();
    ds.sort_by_cached_key(|r| khoa_duong(r));
    ds
}

/// Nhóm ảnh ghép thành một PDF.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct NhomAnh {
    pub thu_muc: String,
    pub ma: String,
    pub loai: String,
    pub anh: Vec<String>,
}

/// `ke_hoach_ghep_anh` → (nhóm ảnh, [(ảnh, lý do)] không ghép được)
pub fn ke_hoach_ghep_anh(files: &[String]) -> (Vec<NhomAnh>, Vec<(String, String)>) {
    let (mut nhom, mut sai): (Vec<NhomAnh>, _) = (Vec::new(), Vec::new());
    for rel in xep(files) {
        let (cha, ten) = tach(&rel);
        if !la_anh(&ten)
            || cha.iter().any(|c| c == THU_MUC_BO_QUA || c == THU_MUC_ANH_DA_GHEP)
            || ten.starts_with(['.'])
            || ten.starts_with("~$")
        {
            continue;
        }
        match ma_loai_anh(&rel) {
            Err(why) => sai.push((rel, why)),
            Ok((thu_muc, ma, loai)) => match nhom.iter_mut().find(|n| n.thu_muc == thu_muc && n.ma == ma && n.loai == loai) {
                Some(n) => n.anh.push(rel),
                None => nhom.push(NhomAnh {
                    thu_muc,
                    ma,
                    loai,
                    anh: vec![rel],
                }),
            },
        }
    }
    (nhom, sai)
}

/// Nguồn OCR của một đơn vị (`phan_tich_nguon`).
#[derive(Debug, Clone, Default)]
pub struct Nguon {
    /// mã → đường dẫn
    pub ho_so: TuDien<Vec<String>>,
    /// (đường dẫn, lý do)
    pub sai: Vec<(String, String)>,
    pub zip: Vec<String>,
}

pub fn phan_tich_nguon(files: &[String]) -> Nguon {
    let mut n = Nguon::default();
    for rel in xep(files) {
        let (cha, ten) = tach(&rel);
        let thap = ten.to_lowercase();
        if cha.iter().any(|c| c == THU_MUC_BO_QUA || c == THU_MUC_ANH_DA_GHEP)
            || ten.starts_with("~$")
            || ten.starts_with('.')
            || tep::than(&ten).to_lowercase() == "readme"
            || thap.ends_with(".tmp")
            || thap.ends_with(".part")
        {
            continue;
        }
        if thap.ends_with(".zip") {
            n.zip.push(rel);
        } else if la_anh(&ten) {
            if let Err(why) = ma_loai_anh(&rel) {
                n.sai.push((rel, why));
            }
        } else if !thap.ends_with(".pdf") {
            n.sai.push((rel, "Không phải PDF".to_string()));
        } else {
            let t = parse_name(&ten_dich(&rel));
            if t.ma.is_empty() || !t.ly_do.is_empty() {
                n.sai.push((rel, t.ly_do));
            } else {
                n.ho_so.them(&py::noi_tu(&t.ma), rel);
            }
        }
    }
    n
}

/// `sha256_of`
pub fn sha256_of(p: &Path) -> Kq<String> {
    let mut f = fs::File::open(p).map_err(loi_tep(p))?;
    let mut h = Sha256::new();
    let mut dem = vec![0; 1 << 20];
    loop {
        let n = f.read(&mut dem).map_err(loi_tep(p))?;
        if n == 0 {
            break;
        }
        h.update(dem.get(..n).unwrap_or_default());
    }
    Ok(h.finalize().iter().map(|b| format!("{b:02x}")).collect())
}

/// Một dòng kế hoạch sắp xếp: (đường dẫn, thư mục đích, ghi chú); ghi chú '' là một lần dời.
pub type DongXep = (String, Option<String>, String);

/// `ke_hoach_sap_xep`; `bam(rel)` chỉ gọi khi đích trùng tên
pub fn ke_hoach_sap_xep(files: &[String], bam: impl Fn(&str) -> Kq<String>) -> Kq<Vec<DongXep>> {
    let mut hien: HashMap<String, String> = files.iter().map(|r| (py::casefold(r), r.clone())).collect();
    let mut pdf: Vec<&String> = files.iter().filter(|r| r.to_lowercase().ends_with(".pdf")).collect();
    pdf.sort_by_cached_key(|r| r.split('/').map(py::casefold).collect::<Vec<_>>());
    let mut ra = Vec::new();
    for rel in pdf {
        let (cha, ten) = tach(rel);
        if cha.iter().any(|c| c == THU_MUC_BO_QUA) {
            continue;
        }
        let moi = ten_dich(rel);
        let t = parse_name(&moi);
        if t.ma.is_empty() || !t.ly_do.is_empty() {
            ra.push((rel.clone(), None, t.ly_do));
            continue;
        }
        let sub = if cha.last() == Some(&ten_thu_muc_ho_so(&t.ma)) {
            if moi == ten {
                continue;
            }
            cha.join("/")
        } else {
            thu_muc_trong_bo(&cha, &t.ma)
        };
        let dich = py::casefold(&format!("{sub}/{moi}"));
        if let Some(co) = hien.get(&dich) {
            let cau = if bam(co)? == bam(rel)? {
                "đã có file cùng nội dung trong thư mục hồ sơ, để nguyên bản ở ngoài"
            } else {
                "thư mục hồ sơ đã có file cùng tên KHÁC nội dung, không ghi đè — kiểm tra tay"
            };
            ra.push((rel.clone(), Some(sub), cau.to_string()));
            continue;
        }
        let goc = hien.remove(&py::casefold(rel)).unwrap_or_else(|| rel.clone());
        hien.insert(dich, goc);
        ra.push((rel.clone(), Some(sub), String::new()));
    }
    Ok(ra)
}

/// Đường dẫn tương đối mọi file dưới `goc`; `bo_lien_ket`: không tính file là liên kết.
pub fn cac_file(goc: &Path, bo_lien_ket: bool) -> Vec<String> {
    let mut ds = tep::cay(goc);
    ds.retain(|p| p.is_file() && !(bo_lien_ket && p.is_symlink()));
    ds.iter().map(|p| tep::tuong_doi(p, goc)).collect()
}

/// `sap_xep_cay`: chuyển PDF vào <Mã>/ theo kế hoạch
pub fn sap_xep_cay(root: &Path) -> Kq<Vec<DongXep>> {
    let ra = ke_hoach_sap_xep(&cac_file(root, true), |r| sha256_of(&root.join(r)))?;
    for (rel, sub, note) in &ra {
        let Some(sub) = sub.as_ref().filter(|_| note.is_empty()) else {
            continue;
        };
        let dich = root.join(sub);
        fs::create_dir_all(&dich).map_err(loi_tep(&dich))?;
        let nguon = root.join(rel);
        fs::rename(&nguon, dich.join(ten_dich(rel))).map_err(loi_tep(&nguon))?;
    }
    Ok(ra)
}

// ---------------------------------------------------------------- hồ sơ đã OCR
/// Kết quả OCR của một hồ sơ ở một phiên.
#[derive(Debug, Clone)]
pub struct BanOcr {
    pub phien: String,
    pub thu_muc: String,
    pub json: Vec<String>,
    /// tên PDF → cỡ
    pub pdf: Vec<(String, u64)>,
}

/// `ho_so_da_ocr`: khóa mã → các bản theo tên phiên. chi_ma None = mọi mã.
pub fn ho_so_da_ocr(chi_ma: Option<&[String]>, dot_dir: &Path) -> Kq<TuDien<Vec<BanOcr>>> {
    let chi: Option<HashSet<String>> = chi_ma.map(|c| c.iter().map(|m| khoa_ma_ho_so(m)).collect());
    let mut ra = TuDien::default();
    if !dot_dir.is_dir() {
        return Ok(ra);
    }
    let thu_muc = |p: &Path| {
        tep::con_xep(p).map_err(loi_tep(p)).map(|mut ds| {
            ds.retain(|x| x.is_dir() && !tep::ten(x).starts_with('_'));
            ds
        })
    };
    for ph in thu_muc(dot_dir)? {
        let goc = ph.join("ho_so");
        if !goc.is_dir() {
            continue;
        }
        for d in thu_muc(&goc)? {
            let khoa = khoa_ma_ho_so(&tep::ten(&d));
            if chi.as_ref().is_some_and(|c| !c.contains(&khoa)) {
                continue;
            }
            let (mut json, mut pdf) = (Vec::new(), Vec::new());
            for f in tep::con(&d).map_err(loi_tep(&d))? {
                let Some(m) = fs::metadata(&f).ok().filter(fs::Metadata::is_file) else {
                    continue;
                };
                let (ten, co) = (tep::ten(&f), m.len());
                let thap = ten.to_lowercase();
                if thap.ends_with(".json") && !ten.starts_with('_') {
                    json.push(ten);
                } else if thap.ends_with(".pdf") {
                    pdf.push((ten, co));
                }
            }
            json.sort();
            if !json.is_empty() {
                ra.them(
                    &khoa,
                    BanOcr {
                        phien: tep::ten(&ph),
                        thu_muc: tep::ten(&d),
                        json,
                        pdf,
                    },
                );
            }
        }
    }
    Ok(ra)
}

/// {mã: [phiên]} của các mã có kết quả
fn phien_cua(ma: impl Iterator<Item = String>, da: &TuDien<Vec<BanOcr>>) -> TuDien<Vec<String>> {
    let mut ra = TuDien::default();
    for m in ma {
        if let Some(ban) = da.lay(&khoa_ma_ho_so(&m)) {
            ra.dat(&m, ban.iter().map(|x| x.phien.clone()).collect());
        }
    }
    ra
}

/// Hồ sơ của một đơn vị và phần chưa OCR (`tinh_trang_don_vi`).
#[derive(Debug, Clone, Default)]
pub struct DonVi {
    pub don_vi: String,
    pub phien: String,
    pub thu_muc: PathBuf,
    pub nguon: Nguon,
    /// mã → phiên
    pub da_ocr: TuDien<Vec<String>>,
    pub chua_ocr: Vec<String>,
    /// mã → số trang chưa OCR được
    pub chua_xong: Vec<(String, J)>,
    /// mã → PDF bản đã OCR không có
    pub thay: TuDien<Vec<String>>,
    /// mã → số ảnh chờ ghép
    pub anh: TuDien<usize>,
}

/// {khóa mã: số trang} của tong_ket.json "ho_so_chua_xong"
fn chua_xong_cua(tong_ket: &Path) -> HashMap<String, J> {
    let j = tep::json(tong_ket);
    let cx = j.as_ref().and_then(|j| j.lay("ho_so_chua_xong")).and_then(J::tu);
    cx.map(|t| t.0.iter().map(|(m, n)| (khoa_ma_ho_so(m), n.clone())).collect())
        .unwrap_or_default()
}

/// [(mã, số trang)] hồ sơ đã OCR ở chính phiên mà còn trang lỗi
pub fn ho_so_chua_xong(da_ocr: &TuDien<Vec<String>>, phien: &str, tong_ket: &Path) -> Vec<(String, J)> {
    let o_day = |ps: &Vec<String>| ps.iter().any(|p| p == phien);
    if !da_ocr.cac().iter().any(|(_, ps)| o_day(ps)) {
        return Vec::new();
    }
    let cx = chua_xong_cua(tong_ket);
    let mot = |(ma, ps): &(String, Vec<String>)| cx.get(&khoa_ma_ho_so(ma)).filter(|_| o_day(ps)).map(|n| (ma.clone(), n.clone()));
    da_ocr.cac().iter().filter_map(mot).collect()
}

/// `tinh_trang_don_vi`
pub fn tinh_trang_don_vi(don_vi: &str, dd: &CuaDiaBan) -> Kq<DonVi> {
    let don_vi = phien::can_don_vi(don_vi)?;
    let ma_phien = phien::phien_ocr_cua(&don_vi)?;
    let thu_muc = dd.input_ho_so.join(&don_vi);
    let files = cac_file(&thu_muc, false);
    let (n, anh) = nguon_don_vi(&files);
    let da = if n.ho_so.rong() {
        TuDien::default()
    } else {
        ho_so_da_ocr(Some(&n.ho_so.khoa()), &dd.dot)?
    };
    let tong_ket = crate::duong_dan::thu_muc_dot(&ma_phien, &dd.dot)?.tong_ket;
    don_vi_tu_nguon(don_vi, ma_phien, thu_muc, n, anh, &da, || Ok(chua_xong_cua(&tong_ket)))
}

/// Phần đầu của `tinh_trang_don_vi_tu_tep` (không đọc đĩa): nguồn đã tách của các file (đường dẫn tương đối) + ảnh Bước 4 sẽ ghép thành
/// PDF tính vào hồ sơ ngay → (nguồn, mã → số ảnh chờ ghép). Dùng chung cho thư mục trên máy và bảng hồ sơ quét của máy chủ (may_chu).
pub fn nguon_don_vi(files: &[String]) -> (Nguon, TuDien<usize>) {
    let mut n = phan_tich_nguon(files);
    let mut anh = TuDien::default();
    for g in ke_hoach_ghep_anh(files).0 {
        let ten = format!("{}/{} - {}.pdf", g.thu_muc, ten_thu_muc_ho_so(&g.ma), g.loai);
        let pdf = ten.trim_start_matches('/').to_string();
        if n.ho_so.lay(&g.ma).is_none_or(|ds| !ds.contains(&pdf)) {
            n.ho_so.them(&g.ma, pdf);
        }
        match anh.sua(&g.ma) {
            Some(x) => *x += g.anh.len(),
            None => anh.dat(&g.ma, g.anh.len()),
        }
    }
    (n, anh)
}

/// Phần sau của `tinh_trang_don_vi_tu_tep` khi đã có hồ sơ đã OCR `da` (khóa mã → các bản, như `ho_so_da_ocr`): `chua_xong_cua()` (khóa
/// mã → số trang chưa OCR được, từ tong_ket của phiên) chỉ gọi khi phiên có hồ sơ đã OCR của nguồn.
pub fn don_vi_tu_nguon<E>(
    don_vi: String,
    phien: String,
    thu_muc: PathBuf,
    n: Nguon,
    anh: TuDien<usize>,
    da: &TuDien<Vec<BanOcr>>,
    chua_xong_cua: impl FnOnce() -> Result<HashMap<String, J>, E>,
) -> Result<DonVi, E> {
    let da_ocr = phien_cua(n.ho_so.khoa().into_iter(), da);
    let o_day = |ps: &Vec<String>| ps.contains(&phien);
    let chua_xong: Vec<(String, J)> = if da_ocr.cac().iter().any(|(_, ps)| o_day(ps)) {
        let cx = chua_xong_cua()?;
        da_ocr
            .cac()
            .iter()
            .filter(|(_, ps)| o_day(ps))
            .filter_map(|(ma, _)| cx.get(&khoa_ma_ho_so(ma)).map(|x| (ma.clone(), x.clone())))
            .collect()
    } else {
        Vec::new()
    };
    let la_chua_xong: HashSet<&str> = chua_xong.iter().map(|(m, _)| m.as_str()).collect();
    let mut thay = TuDien::default();
    for (ma, _) in da_ocr.cac() {
        let ban: HashSet<String> = da
            .lay(&khoa_ma_ho_so(ma))
            .into_iter()
            .flatten()
            .flat_map(|x| &x.pdf)
            .map(|(t, _)| py::casefold(t))
            .collect();
        if ban.is_empty() || la_chua_xong.contains(ma.as_str()) {
            continue;
        }
        let moi: Vec<String> = n
            .ho_so
            .lay(ma)
            .into_iter()
            .flatten()
            .filter(|r| !ban.contains(&py::casefold(&ten_dich(r))))
            .cloned()
            .collect();
        if !moi.is_empty() {
            thay.dat(ma, moi);
        }
    }
    Ok(DonVi {
        chua_ocr: n.ho_so.khoa().into_iter().filter(|m| da_ocr.lay(m).is_none()).collect(),
        don_vi,
        phien,
        thu_muc,
        nguon: n,
        da_ocr,
        chua_xong,
        thay,
        anh,
    })
}

/// Hồ sơ đơn ĐKĐĐ của một đơn vị (`tinh_trang_ddk`).
#[derive(Debug, Clone, Default)]
pub struct Ddk {
    pub don_vi: String,
    pub phien: String,
    pub thu_muc: PathBuf,
    pub ma_xa: String,
    /// tên thư mục con → số file PDF / ảnh
    pub ho_so: TuDien<usize>,
    pub da_ocr: TuDien<Vec<String>>,
    pub chua_ocr: Vec<String>,
    pub roi: Vec<String>,
    pub trong: Vec<String>,
}

/// `tinh_trang_ddk`
pub fn tinh_trang_ddk(don_vi: &str, dd: &CuaDiaBan, ma_xa: &str) -> Kq<Ddk> {
    let don_vi = phien::can_don_vi(don_vi)?;
    let thu_muc = dd.input_bieu_mau_da_ky.join(&don_vi);
    let muc = tep::con_xep(&thu_muc).unwrap_or_default();
    let con: Vec<String> = muc.iter().filter(|p| p.is_dir()).map(|p| tep::ten(p)).collect();
    let cac = muc.iter().flat_map(|p| if p.is_file() { vec![p.clone()] } else { tep::cay(p) });
    let files: Vec<String> = cac.filter(|f| f.is_file()).map(|f| tep::tuong_doi(&f, &thu_muc)).collect();
    let phien = phien::phien_ddk_cua(&don_vi)?;
    let (mut ra, co_ma) = ddk_tu_tep(don_vi, phien, thu_muc, ma_xa, &files, &con);
    if !co_ma.is_empty() {
        let da = ho_so_da_ocr(Some(&co_ma), &dd.dot)?;
        ddk_da_ocr(&mut ra, co_ma, &da);
    }
    Ok(ra)
}

/// Phần đầu của `tinh_trang_ddk_tu_tep` (không đọc đĩa): files = đường dẫn tương đối của mọi file trong thư mục đơn của đơn vị (thứ tự
/// hiện), thu_muc_con = tên mọi thư mục con (cả thư mục trống) → (tình trạng chưa có phần đã OCR, [thư mục mang mã đơn / mã tạm]).
/// Phần đã OCR: [`ddk_da_ocr`].
pub fn ddk_tu_tep(
    don_vi: String,
    phien: String,
    thu_muc: PathBuf,
    ma_xa: &str,
    files: &[String],
    thu_muc_con: &[String],
) -> (Ddk, Vec<String>) {
    let mut ra = Ddk {
        phien,
        ma_xa: ma_xa.to_string(),
        ..Ddk::default()
    };
    let mut dem: TuDien<usize> = TuDien::default();
    for t in thu_muc_con.iter().filter(|t| !t.starts_with(['_', '.'])) {
        dem.dat(t, 0);
    }
    for rel in files {
        let rel = rel.replace('\\', "/");
        let phan: Vec<&str> = rel.split('/').collect();
        let (dau, ten) = (phan[0], phan[phan.len() - 1]);
        if phan.len() == 1 {
            if !dau.starts_with('.') && !dau.starts_with("~$") {
                ra.roi.push(dau.to_string());
            }
            continue;
        }
        if dau.starts_with(['_', '.']) {
            continue;
        }
        let bo = phan[1..]
            .iter()
            .any(|c| matches!(*c, "_goc" | THU_MUC_ANH_DA_GHEP | THU_MUC_BO_QUA));
        let tinh = !ten.starts_with('.') && !ten.starts_with("~$") && !bo && (ten.to_lowercase().ends_with(".pdf") || la_anh(ten));
        match dem.sua(dau) {
            Some(x) => *x += usize::from(tinh),
            None => dem.dat(dau, usize::from(tinh)),
        }
    }
    for (ten, n) in dem.cac() {
        if *n > 0 {
            ra.ho_so.dat(ten, *n);
        } else {
            ra.trong.push(ten.clone());
        }
    }
    let co_ma: Vec<String> = ra
        .ho_so
        .khoa()
        .into_iter()
        .filter(|t| la_ma_ddk(t) || t.starts_with(MA_TAM_TIEN_TO))
        .collect();
    ra.chua_ocr = ra.ho_so.khoa();
    ra.don_vi = don_vi;
    ra.thu_muc = thu_muc;
    (ra, co_ma)
}

/// Phần sau của `tinh_trang_ddk_tu_tep`: hồ sơ đã OCR `da` (như `ho_so_da_ocr(chi_ma=co_ma)`) → da_ocr, chua_ocr.
pub fn ddk_da_ocr(ra: &mut Ddk, co_ma: Vec<String>, da: &TuDien<Vec<BanOcr>>) {
    ra.da_ocr = phien_cua(co_ma.into_iter(), da);
    ra.chua_ocr = ra.ho_so.khoa().into_iter().filter(|t| ra.da_ocr.lay(t).is_none()).collect();
}

/// Hồ sơ của nguồn đã OCR ở phiên nào (Bước 0 `check_don_vi`).
pub fn da_ocr_cua_nguon(n: &Nguon, dot_dir: &Path) -> Kq<TuDien<Vec<String>>> {
    if n.ho_so.rong() {
        return Ok(TuDien::default());
    }
    let da = ho_so_da_ocr(Some(&n.ho_so.khoa()), dot_dir)?;
    Ok(phien_cua(n.ho_so.khoa().into_iter(), &da))
}

// ---------------------------------------------------------------- JSON hồ sơ của phiên
/// `tim_json_ho_so`
pub fn tim_json_ho_so(dot_dir: &Path) -> Vec<PathBuf> {
    let d = dot_dir.join("ho_so");
    let json = |p: &PathBuf| tep::co_duoi(&tep::ten(p), ".json");
    let con = tep::con(&d).unwrap_or_default();
    let mut moi: Vec<PathBuf> = Vec::new();
    for x in con.iter().filter(|x| x.is_dir() && tep::ten(x) != THU_MUC_BO_QUA) {
        moi.extend(
            tep::con(x)
                .unwrap_or_default()
                .into_iter()
                .filter(|p| json(p) && !tep::ten(p).starts_with('_')),
        );
    }
    if moi.is_empty() {
        moi = con.into_iter().filter(json).collect();
    }
    moi.sort_by_cached_key(|p| tep::khoa_sap(p));
    moi
}

/// `safe_stem`: "AA 00100007" → "AA_00100007"
pub fn safe_stem(ma: &str) -> String {
    let cam = |c: char| py::la_trang(c) || matches!(c, '\\' | '/' | ':' | '*' | '?' | '"' | '<' | '>' | '|');
    let mut ra = String::new();
    let mut trong_dai = false; // mỗi dãy ký tự cấm thành một "_"
    for c in ma.chars() {
        if !cam(c) {
            ra.push(c);
        } else if !trong_dai {
            ra.push('_');
        }
        trong_dai = cam(c);
    }
    let t = ra.trim_matches('_');
    if t.is_empty() { "khong_ma".to_string() } else { t.to_string() }
}
