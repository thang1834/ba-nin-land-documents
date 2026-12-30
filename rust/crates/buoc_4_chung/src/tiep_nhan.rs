//! Tiếp nhận bổ sung của OCR theo đơn vị (`ingest.ingest_supplement` + `build_manifest(chi=…)`): chép từng PDF của nguồn vào
//! `ho_so/<Mã>/<tên đầy đủ>` (giữ giờ sửa như `shutil.copy2`; đích đã có cùng nội dung thì dùng luôn, khác nội dung thì `… (2).pdf`),
//! rồi lập mục manifest cho đúng các file đó: băm, tên → mã / loại, hậu tố ghi chú, nhầm thư mục, số trang / lỗi PDF, cảnh báo trùng mã
//! và trùng nội dung.
//!
//! Kiểm PDF dựng được ảnh trang (pdfium của máy thợ) là tham số `kiem_pdf` để crate không phụ thuộc pdfium: `banin buoc-4` truyền kiểm
//! pdfium của nó (`buoc_4::pdf::mo_duoc`).

use std::fs;
use std::path::{Path, PathBuf};

use cau_hinh::json::{J, Tu as JTu};
use cau_hinh::nguon::{THU_MUC_ANH_DA_GHEP, THU_MUC_BO_QUA, la_ten_thu_muc_ho_so, parse_name, sha256_of, ten_dich};
use cau_hinh::tep;
use loi::ma::ten_thu_muc_ho_so;

use crate::repr_ds;

/// `ingest.ManifestEntry`
#[derive(Clone, Debug, Default)]
pub struct Muc {
    pub ten_file: String,
    pub duong_dan: String,
    pub sha256: String,
    pub kich_thuoc: i64,
    pub ma_ho_so: String,
    pub loai: String,
    pub ghi_chu_ten: String,
    pub so_trang: i64,
    pub trang_thai: String,
    pub ly_do: String,
    pub canh_bao: Vec<String>,
}

impl Muc {
    /// `asdict(e)`
    pub fn json(&self) -> J {
        let mut t = JTu::default();
        t.dat("ten_file", self.ten_file.as_str());
        t.dat("duong_dan", self.duong_dan.as_str());
        t.dat("sha256", self.sha256.as_str());
        t.dat("kich_thuoc", J::Nguyen(self.kich_thuoc));
        t.dat("ma_ho_so", self.ma_ho_so.as_str());
        t.dat("loai", self.loai.as_str());
        t.dat("ghi_chu_ten", self.ghi_chu_ten.as_str());
        t.dat("so_trang", J::Nguyen(self.so_trang));
        t.dat("trang_thai", self.trang_thai.as_str());
        t.dat("ly_do", self.ly_do.as_str());
        t.dat("canh_bao", J::Ds(self.canh_bao.iter().map(|s| J::Chu(s.clone())).collect()));
        J::Tu(t)
    }
}

/// Lỗi đọc ghi (bản Python ném OSError): câu cho stderr
pub type Kq<T> = Result<T, String>;

fn io<T>(r: std::io::Result<T>, p: &Path) -> Kq<T> {
    r.map_err(|e| format!("OSError: {e}: '{}'", tep::chu(p)))
}

/// `_dich_theo_ho_so(dest, rel)`
pub fn dich_theo_ho_so(dest: &Path, rel: &str) -> PathBuf {
    if tep::duoi(rel.rsplit(['/', '\\']).next().unwrap_or(rel)) == ".pdf" {
        let ten = ten_dich(&rel.replace('\\', "/"));
        let t = parse_name(&ten);
        if t.ly_do.is_empty() {
            return dest.join(ten_thu_muc_ho_so(&t.ma)).join(ten);
        }
    }
    let mut p = dest.join(THU_MUC_BO_QUA);
    for x in rel.replace('\\', "/").split('/') {
        p.push(x);
    }
    p
}

/// `shutil.copy2`: nội dung + giờ sửa
fn copy2(src: &Path, dst: &Path) -> Kq<()> {
    io(fs::copy(src, dst), dst)?;
    let m = io(fs::metadata(src), src)?;
    if let Ok(t) = m.modified() {
        let f = io(fs::OpenOptions::new().write(true).open(dst), dst)?;
        io(f.set_modified(t), dst)?;
    }
    Ok(())
}

/// `_dat_file(src, target, move=False, ghi_chu)` → đích đã đặt (None: trùng nội dung, không chép)
fn dat_file(src: &Path, target: &Path, ghi_chu: &mut Vec<String>) -> Kq<Option<PathBuf>> {
    if let Some(cha) = target.parent() {
        io(fs::create_dir_all(cha), cha)?;
    }
    let ten_src = tep::ten(src);
    let cha_ten = target.parent().map(tep::ten).unwrap_or_default();
    let mut target = target.to_path_buf();
    if target.exists() {
        if sha256_of(&target).map_err(|e| e.to_string())? == sha256_of(src).map_err(|e| e.to_string())? {
            ghi_chu.push(format!(
                "{ten_src}: trùng nội dung với file đã có trong {cha_ten}/, chỉ giữ một bản"
            ));
            return Ok(None);
        }
        let ten = tep::ten(&target);
        let (than, duoi) = (
            tep::than(&ten).to_string(),
            ten.get(tep::than(&ten).len()..).unwrap_or_default().to_string(),
        );
        let mut n = 2;
        let cand = loop {
            let c = target.with_file_name(format!("{than} ({n}){duoi}"));
            if !c.exists() {
                break c;
            }
            n += 1;
        };
        ghi_chu.push(format!(
            "{ten_src}: trùng tên nhưng KHÁC nội dung với file đã có trong {cha_ten}/, lưu thành {} — kiểm tra tay",
            tep::ten(&cand)
        ));
        target = cand;
    }
    copy2(src, &target)?;
    Ok(Some(target))
}

/// Kiểm thêm một PDF đã qua `inspect_pdf` (dựng được ảnh trang không): lỗi → câu lý do đầy đủ ghi vào mục manifest.
pub type KiemPdf<'a> = &'a dyn Fn(&Path) -> Result<(), String>;

/// Lỗi của một PDF như `inspect_pdf` (pypdf rồi pdfium — phần pdfium là `kiem_pdf`) → (số trang, lỗi)
fn inspect(p: &Path, kiem_pdf: KiemPdf) -> (i64, String) {
    let (n, loi) = cau_hinh::pdf::inspect_pdf(p);
    if !loi.is_empty() {
        return (0, loi);
    }
    if let Err(c) = kiem_pdf(p) {
        return (0, c);
    }
    (i64::from(n), String::new())
}

/// `ingest.wrong_folder` → câu cảnh báo hay ''
fn nham_thu_muc(p: &Path, root: &Path, ma: &str) -> String {
    let cha = p.parent().unwrap_or(p);
    let ten = tep::ten(cha);
    if ma.is_empty() || tep::that(cha) == tep::that(root) || ten_thu_muc_ho_so(ma) == ten || !la_ten_thu_muc_ho_so(&ten) {
        return String::new();
    }
    format!("File mang mã \"{ma}\" nhưng nằm trong thư mục hồ sơ \"{ten}\": kiểm tra file có để nhầm hồ sơ không")
}

/// `build_manifest(dest, chi=[…])`
fn build_manifest(dest: &Path, chi: &[PathBuf], kiem_pdf: KiemPdf) -> Kq<Vec<Muc>> {
    let mut ds: Vec<PathBuf> = Vec::new();
    for p in chi {
        if !ds.contains(p) {
            ds.push(p.clone());
        }
    }
    ds.sort_by_cached_key(|p| tep::khoa_sap(p));
    let mut entries: Vec<Muc> = Vec::new();
    for p in ds {
        let ten = tep::ten(&p);
        if !p.is_file() || tep::than(&ten).to_lowercase() == "readme" {
            continue;
        }
        let rel_p = p.strip_prefix(dest).unwrap_or(&p);
        if rel_p.components().any(|c| c.as_os_str() == THU_MUC_ANH_DA_GHEP) {
            continue;
        }
        let mut e = Muc {
            ten_file: ten.clone(),
            duong_dan: tep::chu(rel_p),
            sha256: sha256_of(&p).map_err(|e| e.to_string())?,
            kich_thuoc: i64::try_from(io(fs::metadata(&p), &p)?.len()).unwrap_or(0),
            ..Muc::default()
        };
        if tep::duoi(&ten) != ".pdf" {
            (e.trang_thai, e.ly_do) = ("bo_qua".into(), "Không phải PDF".into());
            entries.push(e);
            continue;
        }
        let t = parse_name(&ten);
        (e.ma_ho_so, e.loai, e.ghi_chu_ten) = (t.ma.clone(), t.loai.clone(), t.ghi_chu.clone());
        if !t.ly_do.is_empty() {
            (e.trang_thai, e.ly_do) = ("bo_qua".into(), t.ly_do);
            entries.push(e);
            continue;
        }
        if !t.ghi_chu.is_empty() {
            e.canh_bao.push(format!(
                "Tên file có hậu tố ghi chú \"{}\"; mã hồ sơ lấy là \"{}\"",
                t.ghi_chu, t.ma
            ));
        }
        let nham = nham_thu_muc(&p, dest, &t.ma);
        if !nham.is_empty() {
            e.canh_bao.push(nham);
        }
        let (n, loi) = inspect(&p, kiem_pdf);
        e.so_trang = n;
        if loi.is_empty() {
            e.trang_thai = "ok".into();
        } else {
            (e.trang_thai, e.ly_do) = ("loi".into(), loi);
        }
        entries.push(e);
    }
    // nhiều file cùng mã / loại: giữ đủ, cảnh báo; trùng nội dung: cảnh báo, không loại
    let mut by_key: Vec<((String, String), Vec<usize>)> = Vec::new();
    let mut by_hash: Vec<(String, Vec<usize>)> = Vec::new();
    for (i, e) in entries.iter().enumerate() {
        if (e.trang_thai == "ok" || e.trang_thai == "loi") && !e.ma_ho_so.is_empty() {
            let k = (e.ma_ho_so.clone(), e.loai.clone());
            match by_key.iter_mut().find(|x| x.0 == k) {
                Some(x) => x.1.push(i),
                None => by_key.push((k, vec![i])),
            }
        }
        match by_hash.iter_mut().find(|x| x.0 == e.sha256) {
            Some(x) => x.1.push(i),
            None => by_hash.push((e.sha256.clone(), vec![i])),
        }
    }
    for ((ma, loai), g) in &by_key {
        if g.len() > 1 {
            let names: Vec<String> = g.iter().filter_map(|&i| entries.get(i).map(|e| e.ten_file.clone())).collect();
            let cau = format!(
                "Có {} file cùng mã {ma} loại {loai}: {}; giữ đủ, không ghi đè",
                g.len(),
                repr_ds(&names)
            );
            for &i in g {
                if let Some(e) = entries.get_mut(i) {
                    e.canh_bao.push(cau.clone());
                }
            }
        }
    }
    for (_, g) in &by_hash {
        if g.len() > 1 {
            let mas: std::collections::HashSet<String> = g
                .iter()
                .filter_map(|&i| entries.get(i))
                .filter(|e| !e.ma_ho_so.is_empty())
                .map(|e| e.ma_ho_so.clone())
                .collect();
            for &i in g {
                let khac: Vec<String> = g
                    .iter()
                    .filter(|&&j| j != i)
                    .filter_map(|&j| entries.get(j).map(|e| e.ten_file.clone()))
                    .collect();
                if let Some(e) = entries.get_mut(i) {
                    e.canh_bao.push(format!(
                        "Nội dung trùng (sha256) với {}{}",
                        repr_ds(&khac),
                        if mas.len() > 1 { "; khác mã hồ sơ, không loại" } else { "" }
                    ));
                }
            }
        }
    }
    Ok(entries)
}

/// `ingest_bo_sung(source, ho_so_dir, chi_tep)` → các mục
pub fn ingest_bo_sung(source: &Path, dest: &Path, chi_tep: &[String], kiem_pdf: KiemPdf) -> Kq<Vec<Muc>> {
    io(fs::create_dir_all(dest), dest)?;
    let mut ds: Vec<String> = Vec::new();
    for r in chi_tep {
        if !ds.contains(r) {
            ds.push(r.clone());
        }
    }
    ds.sort_by_cached_key(|r| r.replace('\\', "/").split('/').map(loi::py::casefold).collect::<Vec<_>>());
    let mut ghi_chu: Vec<String> = Vec::new();
    let mut dat: Vec<PathBuf> = Vec::new();
    for rel in &ds {
        let mut src = source.to_path_buf();
        for x in rel.replace('\\', "/").split('/') {
            src.push(x);
        }
        let target = dich_theo_ho_so(dest, rel);
        if target.exists() && sha256_of(&target).map_err(|e| e.to_string())? == sha256_of(&src).map_err(|e| e.to_string())? {
            dat.push(target);
            continue;
        }
        if let Some(t) = dat_file(&src, &target, &mut ghi_chu)? {
            dat.push(t);
        }
    }
    let mut entries = build_manifest(dest, &dat, kiem_pdf)?;
    for note in ghi_chu {
        let ten = note.split(':').next().unwrap_or_default().to_string();
        match entries.iter_mut().find(|x| x.ten_file == ten) {
            Some(e) => e.canh_bao.push(note),
            None => entries.push(Muc {
                ten_file: ten,
                trang_thai: "bo_qua".into(),
                ly_do: note,
                ..Muc::default()
            }),
        }
    }
    Ok(entries)
}
