//! Xuất kèm thư mục hồ sơ (`--xuat-ho-so`): file GCN/GT theo manifest, tên an toàn, kế hoạch chép (không tự chép) và bước [6].

use std::collections::HashSet;
use std::path::{Path, PathBuf};

use cau_hinh::tep::TuDien;
use loi::gia::{Tu, V};
use loi::py;

use crate::gia_tri::{duong, lay, str_hoac, than, tu};
use crate::nhat_ky::NhatKy;
use crate::sai::{Kq, khong_chac};

/// `XUAT_HO_SO`
pub const XUAT_HO_SO: [&str; 2] = ["theo-ho-so", "chung"];

/// {mã hồ sơ: [file]}, thứ tự gặp
pub type TepHoSo = TuDien<Vec<PathBuf>>;

/// `_KY_TU_CAM`: <>:"/\|?* và \x00-\x1f
fn cam(c: char) -> bool {
    matches!(c, '<' | '>' | ':' | '"' | '/' | '\\' | '|' | '?' | '*') || c < ' '
}

/// `_ten_an_toan`: tên dùng được trên Windows — ký tự cấm → '_', bỏ dấu chấm / khoảng trắng cuối
pub fn ten_an_toan(s: &str) -> String {
    let s: String = py::nfc(s).chars().map(|c| if cam(c) { '_' } else { c }).collect();
    let s = py::cat(&s).trim_end_matches(['.', ' ']);
    if s.is_empty() { "_".to_string() } else { s.to_string() }
}

/// Khóa so đường dẫn như `Path.__eq__` (Windows không phân biệt hoa thường)
fn khoa_duong(p: &Path) -> String {
    let s = duong(p);
    if cfg!(windows) { s.to_lowercase() } else { s }
}

/// `Path(ho_so_dir).joinpath(*PureWindowsPath(duong_dan).parts)`; đường dẫn tuyệt đối / có ổ đĩa → KhongChac
fn noi_duong_windows(goc: &Path, rel: &str) -> Kq<PathBuf> {
    let c: Vec<char> = rel.chars().collect();
    if c.first().is_some_and(|x| *x == '/' || *x == '\\') || c.get(1) == Some(&':') {
        return khong_chac("đường dẫn trong manifest không tương đối");
    }
    let mut p = goc.to_path_buf();
    for phan in rel.split(['/', '\\']).filter(|x| !x.is_empty() && *x != ".") {
        p.push(phan);
    }
    Ok(p)
}

/// `tep_ho_so`: file GCN/GT của các hồ sơ cac_ma theo manifest (mục 'ok', loại GCN/GT) → cộng dồn vào out. Mã so sau NFC.
pub fn tep_ho_so(manifest: &V, ho_so_dir: &Path, cac_ma: &[String], out: &mut TepHoSo) -> Kq<()> {
    let mut can: TuDien<String> = TuDien::default();
    for m in cac_ma.iter().filter(|m| !m.is_empty()) {
        can.dat(&py::nfc(m), m.clone());
    }
    let files = match manifest.lay("files").map(V::that) {
        Some(V::Ds(d) | V::Bo(d)) => d.as_slice(),
        Some(v) if !v.co() => &[],
        None => &[],
        Some(_) => return khong_chac("manifest files không phải danh sách"),
    };
    for e in files {
        let V::Tu(e) = e.that() else {
            return khong_chac("mục manifest không phải dict");
        };
        let Some(ma) = can.lay(&py::nfc(&str_hoac(lay(e, "ma_ho_so"))?)).cloned() else {
            continue;
        };
        let chu = |k: &str| lay(e, k).and_then(V::chu);
        if chu("trang_thai") != Some("ok") || !matches!(chu("loai"), Some("GCN" | "GT")) {
            continue;
        }
        let Some(dd) = lay(e, "duong_dan").filter(|v| v.co()) else {
            continue;
        };
        let Some(dd) = dd.chu() else {
            return khong_chac("duong_dan không phải chuỗi");
        };
        let p = noi_duong_windows(ho_so_dir, dd)?;
        if out.lay(&ma).is_none() {
            out.dat(&ma, Vec::new());
        }
        if let Some(ds) = out.sua(&ma)
            && !ds.iter().any(|x| khoa_duong(x) == khoa_duong(&p))
        {
            ds.push(p);
        }
    }
    Ok(())
}

/// `re.search(r'[-_ ]\s*GT\b', stem, re.IGNORECASE)`
fn la_gt(stem: &str) -> bool {
    let c: Vec<char> = stem.chars().collect();
    (0..c.len()).any(|i| {
        if !matches!(c.get(i), Some('-' | '_' | ' ')) {
            return false;
        }
        let mut j = i + 1;
        while c.get(j).is_some_and(|x| py::la_trang(*x)) {
            j += 1;
        }
        matches!(c.get(j), Some('g' | 'G')) && matches!(c.get(j + 1), Some('t' | 'T')) && !c.get(j + 2).is_some_and(|x| py::la_tu(*x))
    })
}

/// {C: [(loại 'GCN' / 'GT', file)]} của hồ sơ đơn ĐKĐĐ
pub type TepTheoC = TuDien<Vec<(String, PathBuf)>>;

/// `tep_theo_c`: tách hồ sơ đơn ĐKĐĐ (c_don {mã: [C từng dòng]}) khỏi tep → ({C: {loại: file}}, [mã có dòng C trống])
pub fn tep_theo_c(tep: &mut TepHoSo, c_don: &TuDien<Vec<String>>) -> (TepTheoC, Vec<String>) {
    let (mut tep_c, mut khong_c): (TepTheoC, Vec<String>) = (TuDien::default(), Vec::new());
    let mut con = TuDien::default();
    for (k, v) in tep.cac() {
        if c_don.lay(k).is_none() {
            con.dat(k, v.clone());
        }
    }
    for (ma, cs) in c_don.cac() {
        let paths = tep.lay(ma).cloned().unwrap_or_default();
        let mut theo_loai: Vec<(String, PathBuf)> = Vec::new();
        for p in paths {
            let ten = p.file_name().map(|x| x.to_string_lossy().into_owned()).unwrap_or_default();
            let loai = if la_gt(than(&ten)) { "GT" } else { "GCN" };
            if !theo_loai.iter().any(|(l, _)| l == loai) {
                theo_loai.push((loai.to_string(), p));
            }
        }
        let mut da: Vec<&String> = Vec::new();
        for c in cs {
            if da.contains(&c) {
                continue;
            }
            da.push(c);
            if c.is_empty() {
                khong_c.push(ma.clone());
            } else if !theo_loai.is_empty() && tep_c.lay(c).is_none() {
                tep_c.dat(c, theo_loai.clone());
            }
        }
    }
    *tep = con;
    khong_c.sort();
    khong_c.dedup();
    (tep_c, khong_c)
}

/// Kế hoạch chép (không tự chép): (nguồn, đích) theo thứ tự, số hồ sơ / file, file không còn trên đĩa
#[derive(Debug, Clone, Default)]
pub struct KeHoachChep {
    pub chep: Vec<(PathBuf, PathBuf)>,
    pub ho_so: usize,
    pub file: usize,
    pub thieu: Vec<PathBuf>,
}

/// Đĩa nhìn từ kế hoạch: file có sẵn (`la_tep`, `da_co`) cộng file đã định chép
pub struct Dia<'a> {
    /// `p.is_file()`
    la_tep: &'a dyn Fn(&Path) -> bool,
    /// `p.exists()`
    da_co: &'a dyn Fn(&Path) -> bool,
    se_co: HashSet<String>,
}

impl<'a> Dia<'a> {
    pub fn moi(la_tep: &'a dyn Fn(&Path) -> bool, da_co: &'a dyn Fn(&Path) -> bool) -> Dia<'a> {
        Dia {
            la_tep,
            da_co,
            se_co: HashSet::new(),
        }
    }

    /// File nguồn có thật trên đĩa không (`p.is_file()` của bản Python).
    pub fn la_tep(&self, p: &Path) -> bool {
        (self.la_tep)(p)
    }

    fn co(&self, p: &Path) -> bool {
        (self.da_co)(p) || self.se_co.contains(&khoa_duong(p))
    }

    fn chep(&mut self, kh: &mut KeHoachChep, nguon: &Path, dich: PathBuf) {
        self.se_co.insert(khoa_duong(&dich));
        kh.chep.push((nguon.to_path_buf(), dich));
        kh.file += 1;
    }
}

/// `xuat_thu_muc_ho_so` (phần quyết định): 'theo-ho-so' → dich/<Mã>/<tên gốc>; 'chung' → dich/<tên>, tên chưa mở đầu bằng mã thì
/// thêm '<Mã> - '. Trùng tên (không phân biệt hoa thường) → ' (2)', ' (3)'…
pub fn ke_hoach_thu_muc_ho_so(tep: &TepHoSo, dich: &Path, cach: &str, dia: &mut Dia) -> KeHoachChep {
    let mut kh = KeHoachChep::default();
    let mut da_dung: HashSet<String> = HashSet::new();
    let mut cac: Vec<&(String, Vec<PathBuf>)> = tep.cac().iter().collect();
    cac.sort_by(|a, b| py::nfc(&a.0).cmp(&py::nfc(&b.0)));
    for (ma, ds) in cac {
        let ten_ma = ten_an_toan(ma);
        let mut co = false;
        for p in ds {
            if !dia.la_tep(p) {
                kh.thieu.push(p.clone());
                continue;
            }
            let mut ten = ten_an_toan(&p.file_name().map(|x| x.to_string_lossy().into_owned()).unwrap_or_default());
            if cach == "chung" && !py::casefold(&ten).starts_with(&py::casefold(&ten_ma)) {
                ten = format!("{ten_ma} - {ten}");
            }
            let thu_muc = if cach == "theo-ho-so" {
                dich.join(&ten_ma)
            } else {
                dich.to_path_buf()
            };
            let (goc, duoi) = (than(&ten).to_string(), crate::gia_tri::duoi(&ten).to_string());
            let mut n = 1;
            let khoa = |ten: &str| {
                let d = duong(&thu_muc.join(ten));
                py::casefold(&if cfg!(windows) { d.replace('\\', "/") } else { d })
            };
            while da_dung.contains(&khoa(&ten)) || dia.co(&thu_muc.join(&ten)) {
                n += 1;
                ten = format!("{goc} ({n}){duoi}");
            }
            da_dung.insert(khoa(&ten));
            dia.chep(&mut kh, p, thu_muc.join(&ten));
            co = true;
        }
        kh.ho_so += usize::from(co);
    }
    kh
}

/// `xuat_ho_so_theo_c` (phần quyết định): hồ sơ đơn ĐKĐĐ theo cột C — 'theo-ho-so' → dich/<C>/<C>-GCN.pdf; 'chung' → dich/<C>-GCN.pdf
pub fn ke_hoach_theo_c(tep_c: &TepTheoC, dich: &Path, cach: &str, dia: &mut Dia) -> KeHoachChep {
    let mut kh = KeHoachChep::default();
    let mut cac: Vec<&(String, Vec<(String, PathBuf)>)> = tep_c.cac().iter().collect();
    cac.sort_by(|a, b| a.0.cmp(&b.0));
    for (c, theo_loai) in cac {
        let ten_c = ten_an_toan(c);
        let mut co = false;
        let mut ds: Vec<&(String, PathBuf)> = theo_loai.iter().collect();
        ds.sort_by(|a, b| a.0.cmp(&b.0));
        for (loai, p) in ds {
            if !dia.la_tep(p) {
                kh.thieu.push(p.clone());
                continue;
            }
            let thu_muc = if cach == "theo-ho-so" {
                dich.join(&ten_c)
            } else {
                dich.to_path_buf()
            };
            let (mut ten, mut n) = (format!("{ten_c}-{loai}.pdf"), 1);
            while dia.co(&thu_muc.join(&ten)) {
                n += 1;
                ten = format!("{ten_c}-{loai} ({n}).pdf");
            }
            dia.chep(&mut kh, p, thu_muc.join(&ten));
            co = true;
        }
        kh.ho_so += usize::from(co);
    }
    kh
}

/// Một phiên của --xuat-ho-so: (ho_so/ của phiên, manifest, [mã hồ sơ có dòng đạt chuẩn], {mã đơn ĐKĐĐ: [C từng dòng]})
pub struct NguonHoSo {
    pub ho_so_dir: PathBuf,
    pub manifest: V,
    pub ma: Vec<String>,
    pub c_don: TuDien<Vec<String>>,
}

/// Kế hoạch bước [6]: thư mục đích, file chép, và phần cần in.
#[derive(Debug, Clone)]
pub struct KeHoachHoSo {
    pub cach: String,
    pub dich: PathBuf,
    pub kh: KeHoachChep,
    pub so_theo_c: usize,
    pub khong_c: Vec<String>,
    pub khong_file: Vec<String>,
}

/// `_xuat_ho_so`, phần trước khi chép: gom file theo manifest các phiên, tách đơn ĐKĐĐ theo C, tính tên đích.
pub fn ke_hoach_ho_so(cach: &str, nguon: &[NguonHoSo], out_path: &Path, dia: &mut Dia) -> Kq<KeHoachHoSo> {
    let (mut tep, mut cac_ma, mut c_don): (TepHoSo, Vec<String>, TuDien<Vec<String>>) = (TuDien::default(), Vec::new(), TuDien::default());
    for n in nguon {
        tep_ho_so(&n.manifest, &n.ho_so_dir, &n.ma, &mut tep)?;
        cac_ma.extend(n.ma.iter().cloned());
        for (k, v) in n.c_don.cac() {
            c_don.dat(k, v.clone());
        }
    }
    let mut khong_file: Vec<String> = cac_ma
        .iter()
        .filter(|m| !m.is_empty() && tep.lay(m).is_none_or(Vec::is_empty))
        .cloned()
        .collect();
    khong_file.sort();
    khong_file.dedup();
    let (tep_c, khong_c) = tep_theo_c(&mut tep, &c_don);
    let ten = out_path.file_name().map(|x| x.to_string_lossy().into_owned()).unwrap_or_default();
    let dich = out_path.parent().unwrap_or(Path::new("")).join(format!("{}_ho_so", than(&ten)));
    let mut kh = ke_hoach_thu_muc_ho_so(&tep, &dich, cach, dia);
    if !tep_c.rong() {
        let kc = ke_hoach_theo_c(&tep_c, &dich, cach, dia);
        kh.chep.extend(kc.chep);
        kh.ho_so += kc.ho_so;
        kh.file += kc.file;
        kh.thieu.extend(kc.thieu);
    }
    Ok(KeHoachHoSo {
        cach: cach.to_string(),
        dich,
        kh,
        so_theo_c: tep_c.dai(),
        khong_c,
        khong_file,
    })
}

/// `_xuat_ho_so` (bước [6]), phần sau khi chép: `chep` = kết quả chép theo kế hoạch (Err: (loại OSError, câu)). Dòng tiêu đề
/// "[6] …" do người gọi in trước khi lập kế hoạch (`TIEU_DE_6`). → (thư mục khi đã chép file, tóm tắt cho _kiem.json)
pub fn bao_xuat_ho_so(k: KeHoachHoSo, chep: Result<(), (String, String)>, nk: &mut NhatKy) -> (Option<PathBuf>, Tu) {
    let cach = k.cach.as_str();
    if let Err((loai, cau)) = chep {
        nk.in_ra(format!(
            "   ⚠ Không chép được hồ sơ vào {} ({loai}: {cau}) — ổ đĩa đầy / thư mục bị khóa? Báo cáo vẫn đã ghi",
            duong(&k.dich)
        ));
        return (None, tu(vec![("cach", V::from(cach)), ("loi", V::from(format!("{loai}: {cau}")))]));
    }
    let kieu = if cach == "theo-ho-so" {
        "mỗi hồ sơ một thư mục"
    } else {
        "chung một thư mục"
    };
    nk.in_ra(format!(
        "   ✓ Chép {} file GCN/GT của {} hồ sơ ({kieu}) → {}{}",
        k.kh.file,
        k.kh.ho_so,
        duong(&k.dich),
        if k.so_theo_c > 0 {
            format!("; {} bộ đơn ĐKĐĐ + CCCD đặt tên theo cột C (<C>-GCN.pdf, <C>-GT.pdf)", k.so_theo_c)
        } else {
            String::new()
        }
    ));
    if !k.khong_c.is_empty() {
        nk.in_ra(format!(
            "   ⚠ {} hồ sơ đơn ĐKĐĐ có dòng chưa có C (chưa rõ tờ/thửa) — không chép file cho dòng đó:",
            k.khong_c.len()
        ));
        nk.chi_tiet(&k.khong_c);
    }
    if !k.kh.thieu.is_empty() {
        nk.in_ra(format!(
            "   ⚠ {} file trong manifest không còn trên đĩa (ho_so/ bị xóa / dời?) — không chép:",
            k.kh.thieu.len()
        ));
        nk.chi_tiet(k.kh.thieu.iter().map(|p| duong(p)));
    }
    if !k.khong_file.is_empty() {
        nk.in_ra(format!(
            "   ⚠ {} hồ sơ trong báo cáo không có file GCN/GT trong manifest của phiên (dòng thêm tay gõ mã khác?):",
            k.khong_file.len()
        ));
        nk.chi_tiet(&k.khong_file);
    }
    let so = |n: usize| V::So(i64::try_from(n).unwrap_or(i64::MAX));
    let tom_tat = tu(vec![
        ("cach", V::from(cach)),
        ("thu_muc", V::from(duong(&k.dich))),
        ("ho_so", so(k.kh.ho_so)),
        ("file", so(k.kh.file)),
        ("thieu", so(k.kh.thieu.len())),
        ("ho_so_khong_file", so(k.khong_file.len())),
        ("theo_c", so(k.so_theo_c)),
        ("khong_c", so(k.khong_c.len())),
    ]);
    (if k.kh.file > 0 { Some(k.dich) } else { None }, tom_tat)
}

/// Dòng đầu của bước [6]
pub const TIEU_DE_6: &str = "\n[6] Xuất kèm thư mục hồ sơ (chép file GCN/GT, không đổi file gốc)...";

/// Mã hồ sơ của dòng đạt chuẩn và C của dòng đơn ĐKĐĐ (main: nguon_ho_so)
pub fn ma_va_c_don(dat: &[Tu]) -> Kq<(Vec<String>, TuDien<Vec<String>>)> {
    let (mut ma, mut c_don): (Vec<String>, TuDien<Vec<String>>) = (Vec::new(), TuDien::default());
    let mut da = HashSet::new();
    for r in dat {
        let m = crate::ghep::ma_ho_so(r)?;
        if loi::quy_tac::la_dong_ddk(r)? {
            c_don.them(&m, str_hoac(lay(r, "C"))?);
        }
        if da.insert(m.clone()) {
            ma.push(m);
        }
    }
    Ok((ma, c_don))
}
