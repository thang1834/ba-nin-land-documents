//! Đọc dữ liệu của địa bàn trên máy này như `day_len` (đọc hết trước khi gửi gì — gặp dạng bản Rust chưa chắc làm trùng thì nhường):
//! địa bàn + thôn (`quan_tri.doc_dia_ban_may`), danh sách đã làm, sổ bàn giao, sổ theo dõi (`tracker_io.load`), sổ đơn (`don_may`),
//! hồ sơ của phiên (`ho_so.doc_thu_muc_ho_so`), bảng rà soát (`read_review(full=True)` → `ra_soat.dong_ra_json`), báo cáo đã xuất
//! (`bao_cao_may`), mốc chụp trang Tiến độ (`tien_do.doc_moc`); băm tệp, liệt kê thư mục nguồn.

use std::collections::HashMap;
use std::fs;
use std::io::Read;
use std::path::{Path, PathBuf};

use buoc_2::cot::{ALL_COLUMNS, CAC_SHEET_THUA, CHECK_COLUMN};
use cau_hinh::bang_tinh::{self, O};
use cau_hinh::da_lam::{self, DemCho};
use cau_hinh::duong_dan::{CuaDiaBan, thu_muc_dot};
use cau_hinh::json::{J, Tu};
use cau_hinh::{CauHinh, Loi, khai_bao, phien, tep};
use chrono::{DateTime, Local, NaiveDate, NaiveDateTime};
use loi::gia::V;
use loi::py;
use sha2::{Digest, Sha256};

use super::gui::co_so_la;
use super::{Dung, Kq, nhuong};

// ---------------------------------------------------------------- chung
/// dict {khóa: giá trị} giữ thứ tự chèn; gán khóa đã có thì giữ chỗ cũ, thay giá trị (như dict của Python).
#[derive(Debug, Clone, Default)]
pub struct ThuTu<T> {
    cac: Vec<(String, T)>,
    cho: HashMap<String, usize>,
}

impl<T> ThuTu<T> {
    pub fn dat(&mut self, k: &str, v: T) {
        match self.cho.get(k) {
            Some(&i) => {
                if let Some(x) = self.cac.get_mut(i) {
                    x.1 = v;
                }
            }
            None => {
                self.cho.insert(k.to_string(), self.cac.len());
                self.cac.push((k.to_string(), v));
            }
        }
    }

    pub fn lay(&self, k: &str) -> Option<&T> {
        self.cho.get(k).and_then(|&i| self.cac.get(i)).map(|x| &x.1)
    }

    /// Giá trị sửa tại chỗ theo khóa (giữ thứ tự chèn như `dat`).
    pub fn lay_mut(&mut self, k: &str) -> Option<&mut T> {
        let i = *self.cho.get(k)?;
        self.cac.get_mut(i).map(|x| &mut x.1)
    }

    /// Duyệt các cặp (khóa, giá trị) theo thứ tự chèn, chỉ đọc.
    pub fn iter(&self) -> impl Iterator<Item = &(String, T)> {
        self.cac.iter()
    }

    /// Lấy hết các cặp theo thứ tự chèn (tiêu thụ dict).
    pub fn vao_cac(self) -> Vec<(String, T)> {
        self.cac
    }

    pub fn dai(&self) -> usize {
        self.cac.len()
    }
}

/// Ngoại lệ Python không bắt (traceback, mã 1): dòng cuối "Tên: câu".
pub fn vo(e: &Loi) -> Dung {
    Dung::Vo(format!("{}: {e}", e.ten()))
}

/// `bam_file(f)`: (sha256 hex, số byte).
pub fn bam(p: &Path) -> Kq<(String, u64)> {
    let mut f = fs::File::open(p).map_err(|e| vo(&Loi::Tep(p.to_path_buf(), e)))?;
    let mut h = Sha256::new();
    let mut buf = vec![0u8; 1 << 20];
    let mut co = 0u64;
    loop {
        let n = f.read(&mut buf).map_err(|e| vo(&Loi::Tep(p.to_path_buf(), e)))?;
        if n == 0 {
            break;
        }
        h.update(buf.get(..n).unwrap_or_default());
        co += n as u64;
    }
    Ok((hex(&h.finalize()), co))
}

fn hex(b: &[u8]) -> String {
    b.iter().map(|x| format!("{x:02x}")).collect()
}

pub fn sha256(b: &[u8]) -> String {
    hex(&Sha256::digest(b))
}

/// `liet_ke_nguon(thu_muc)`: mọi file (bỏ phần tên bắt đầu bằng ".") → [(đường dẫn tương đối 'a/b.pdf', đường dẫn)] theo `sorted`.
pub fn liet_ke_nguon(thu_muc: &Path) -> Vec<(String, PathBuf)> {
    if !thu_muc.is_dir() {
        return Vec::new();
    }
    let mut cay = tep::cay(thu_muc);
    cay.sort_by_cached_key(|p| tep::khoa_sap(p));
    cay.into_iter()
        .filter(|f| f.is_file())
        .map(|f| (tep::tuong_doi(&f, thu_muc), f))
        .filter(|(r, _)| !r.split('/').any(|x| x.starts_with('.')))
        .collect()
}

/// `str(v or '')`
fn chu_hoac(v: Option<&J>) -> String {
    J::str_hoac(v)
}

/// `review.deep_clean`: bỏ ký tự điều khiển ở mọi chuỗi giá trị.
pub fn sach_sau(v: &J) -> J {
    match v {
        J::Chu(s) => J::Chu(xlsx::o::sach(s)),
        J::Ds(d) => J::Ds(d.iter().map(sach_sau).collect()),
        J::Tu(t) => J::Tu(Tu(t.0.iter().map(|(k, x)| (k.clone(), sach_sau(x))).collect())),
        v => v.clone(),
    }
}

/// Dữ liệu sắp gửi có số NaN / vô cực → nhường (httpx từ chối, bản Python dừng ngang).
fn kiem_so(v: &J) -> Kq<()> {
    if co_so_la(v) {
        nhuong("số NaN / vô cực trong dữ liệu gửi")
    } else {
        Ok(())
    }
}

/// `date.fromisoformat(s)` (3.11+): YYYY-MM-DD, YYYYMMDD; tuần ISO → nhường; dạng khác → None.
pub fn ngay_iso(s: &str) -> Kq<Option<NaiveDate>> {
    let b = s.as_bytes();
    let so = |x: &[u8]| x.iter().all(u8::is_ascii_digit);
    let (y, m, d) = match b.len() {
        10 if b.get(4) == Some(&b'-') && b.get(7) == Some(&b'-') => (s.get(0..4), s.get(5..7), s.get(8..10)),
        8 if so(b) => (s.get(0..4), s.get(4..6), s.get(6..8)),
        _ if s.contains('W') => return nhuong("ngày dạng tuần ISO"),
        _ => return Ok(None),
    };
    let doc = |x: Option<&str>| x.filter(|x| so(x.as_bytes())).and_then(|x| x.parse::<u32>().ok());
    Ok(match (doc(y), doc(m), doc(d)) {
        (Some(y), Some(m), Some(d)) => i32::try_from(y)
            .ok()
            .filter(|y| *y >= 1)
            .and_then(|y| NaiveDate::from_ymd_opt(y, m, d)),
        _ => None,
    })
}

/// `datetime.fromisoformat(s).replace(tzinfo=None)` (so_sach::quy_chu::doc_luc); dạng chưa làm → nhường.
pub fn luc_iso(s: &str) -> Kq<Option<NaiveDateTime>> {
    so_sach::quy_chu::doc_luc(s).or_else(|e| nhuong(format!("giờ dạng lạ ({e})")))
}

/// `s[:n]` theo ký tự
fn dau(s: &str, n: usize) -> &str {
    s.char_indices().nth(n).map_or(s, |(i, _)| s.get(..i).unwrap_or(s))
}

// ---------------------------------------------------------------- địa bàn
/// `{**doc_dia_ban_may(ma, goc)[0], 'thon': …}` (chưa có `ghi_de_khai_bao`).
pub fn dia_ban(c: &CauHinh, goc: &Path, ma: &str, dd: &CuaDiaBan) -> Kq<Tu> {
    if !dd.thon.parent().is_some_and(Path::is_dir) {
        return nhuong("không có thư mục địa bàn");
    }
    let (tinh, xa) = c.ten_co_dau(ma, Some(goc));
    let ma_xa = c.doc_ma_xa(Some(&dd.dia_ban), Some(ma));
    let ma_xa = if ma_xa.chars().count() == 5 && ma_xa.chars().all(py::la_d) {
        J::Chu(ma_xa)
    } else {
        J::Rong
    };
    let to = khai_bao::doc_to_thon(&dd.thon);
    let cu = khai_bao::doc_thon_cu(&dd.thon);
    let thon: Vec<J> = khai_bao::doc_thon(&dd.thon)
        .into_iter()
        .enumerate()
        .map(|(i, t)| {
            let mut d = Tu::default();
            d.dat("thu_tu", i);
            d.dat(
                "to_ban_do",
                to.iter().find(|x| x.0 == t).map_or(J::Ds(vec![]), |x| J::from(x.1.clone())),
            );
            d.dat(
                "thon_cu",
                cu.iter()
                    .find(|x| x.0 == t)
                    .map_or(J::Tu(Tu::default()), |x| khai_bao::nhom_json(&x.1)),
            );
            d.0.insert(0, ("ten".to_string(), J::Chu(t)));
            J::Tu(d)
        })
        .collect();
    let cau_hinh = match tep::json(&dd.dia_ban) {
        Some(J::Tu(t)) => J::Tu(t),
        _ => J::Tu(Tu::default()),
    };
    let mut d = Tu::default();
    d.dat("ma", ma);
    d.dat("ten_tinh", tinh);
    d.dat("ten_xa", xa);
    d.dat("ma_xa", ma_xa);
    d.dat("cau_hinh", cau_hinh);
    d.dat("thon", J::Ds(thon));
    kiem_so(&J::Tu(d.clone()))?;
    Ok(d)
}

// ---------------------------------------------------------------- danh sách đã làm
pub enum DaLam {
    /// chưa khai
    Khong,
    /// DaLamLoi: câu `str(e)`
    Loi(String),
    /// (tên file, `da_lam_ra_json(dl)`)
    Co(String, Tu),
}

/// Danh sách đã làm đã đọc: kết quả, các dòng `excel_io.load_values` in lúc đọc (in ở đúng chỗ của lượt), file đệm chưa ghi (ghi khi
/// chắc chắn không nhường).
pub type DocDaLam = (DaLam, Vec<String>, Option<DemCho>);

/// `da_lam.doc(…)`
pub fn da_lam(c: &CauHinh, dd: &CuaDiaBan) -> Kq<DocDaLam> {
    let Some((file, sheet)) = da_lam::doc_khai_bao(&dd.dia_ban) else {
        return Ok((DaLam::Khong, Vec::new(), None));
    };
    let path = da_lam::duong_dan(&file, &dd.input_excel);
    let mut in_ra = Vec::new();
    let (dl, dem) = match da_lam::doc_file_hoan(c, &path, &sheet, &mut |s| in_ra.push(s.to_string())) {
        Ok((dl, _, dem)) => (dl, dem),
        Err(e @ (Loi::DaLam(_) | Loi::KhongCoSheet(_) | Loi::ThieuCot(_))) => return Ok((DaLam::Loi(e.to_string()), in_ra, None)),
        Err(e) => return nhuong(format!("danh sách đã làm: {}", e.ten())),
    };
    let mut theo: std::collections::BTreeMap<u32, &da_lam::Dong> = std::collections::BTreeMap::new();
    for nhom in [&dl.ma, &dl.to_thua] {
        for (_, ds) in nhom.cac() {
            for d in ds {
                theo.insert(d.dong, d);
            }
        }
    }
    let mut t = Tu::default();
    t.dat("ten", dl.ten());
    t.dat("sheet", dl.sheet.as_str());
    t.dat("dong", J::Ds(theo.values().map(|d| d.json()).collect()));
    kiem_so(&J::Tu(t.clone()))?;
    Ok((DaLam::Co(dl.ten(), t), in_ra, dem))
}

// ---------------------------------------------------------------- sổ bàn giao, sổ theo dõi
/// `ban_giao.doc(so_bg)` khi có file.
pub fn ban_giao(dd: &CuaDiaBan) -> Kq<Option<J>> {
    let p = cau_hinh::ban_giao::duong_dan(&dd.dir);
    if !p.is_file() {
        return Ok(None);
    }
    match cau_hinh::ban_giao::doc(&p) {
        Ok(ds) => Ok(Some(J::Ds(ds.into_iter().map(J::Tu).collect()))),
        Err(e) => nhuong(format!("sổ bàn giao: {}", e.ten())),
    }
}

pub struct TheoDoi {
    /// sổ còn cấu trúc cũ
    pub thieu: bool,
    pub theo_tab: Vec<(String, J)>,
}

/// `T.chuan_so(v)` của ô đọc bằng openpyxl
fn chuan_so(o: Option<&O>) -> String {
    let Some(o) = o else { return String::new() };
    let s = o.str();
    let t = py::cat(&s);
    let t = t.strip_suffix(".0").filter(|x| py::isdigit(x)).unwrap_or(t);
    py::nfc(t).into_owned()
}

/// `tracker_io._s(v)`
fn s_o(o: Option<&O>) -> String {
    o.map_or_else(String::new, |o| py::cat(&py::nfc(&o.str())).to_string())
}

fn lay<'a>(r: &'a Tu, k: &str) -> &'a str {
    r.lay(k).and_then(J::chu).unwrap_or_default()
}

/// `tracker_io.check_rules(row)`
fn check_rules(r: &Tu) -> &'static str {
    if lay(r, "Tình trạng cấp GCN") == "Chưa cấp" && lay(r, "Đã thu GCN") != "Không áp dụng" {
        return "Chưa cấp GCN → Đã thu GCN phải là Không áp dụng";
    }
    if lay(r, "Tình trạng giấy") == "Báo mất" && lay(r, "Lý do chưa thu").is_empty() {
        return "Báo mất: ghi lý do chưa thu, không đánh Không áp dụng";
    }
    if lay(r, "Xác minh chủ") == "Đã xác minh" && lay(r, "Chủ sử dụng xác minh").is_empty() {
        return "Đã xác minh nhưng trống chủ sử dụng";
    }
    ""
}

/// `{tab: tio.load(so_td, thieu, tab)[0] for tab in tio.cac_sheet(so_td)}` khi có sổ.
pub fn theo_doi(dd: &CuaDiaBan) -> Kq<Option<TheoDoi>> {
    if !dd.theo_doi.is_file() {
        return Ok(None);
    }
    let mut so = bang_tinh::mo(&dd.theo_doi).or_else(|e| nhuong(format!("sổ theo dõi: {}", e.ten())))?;
    let co = so.ten_sheet();
    let mut kq = TheoDoi {
        thieu: false,
        theo_tab: Vec::new(),
    };
    for tab in CAC_SHEET_THUA.iter().filter(|t| co.iter().any(|x| x == *t)) {
        let sh = so.sheet(tab).or_else(|e| nhuong(format!("sổ theo dõi: {}", e.ten())))?;
        let hang = sh.cac_hang();
        if hang.is_empty() {
            return nhuong("sheet sổ theo dõi trống");
        }
        let max_c = sh
            .pham_vi()
            .1
            .max(hang.iter().flat_map(|h| h.1.iter().map(|x| x.0)).max().unwrap_or(0));
        let hdr: Vec<String> = (1..=max_c).map(|c| s_o(sh.o(1, c))).collect();
        if ALL_COLUMNS.iter().any(|c| *c != CHECK_COLUMN && !hdr.iter().any(|h| h == c)) {
            kq.thieu = true;
        }
        // dict(zip(hdr, r)): tên cột lặp thì cột sau thắng
        let mut cot: HashMap<&str, u32> = HashMap::new();
        for (i, h) in (1..).zip(&hdr) {
            cot.insert(h.as_str(), i);
        }
        let mut dong = Vec::new();
        for (r, o) in hang.iter().filter(|h| h.0 > 1) {
            if o.iter().all(|x| x.1.trong()) {
                continue;
            }
            let mut rec = Tu::default();
            for c in ALL_COLUMNS.iter().filter(|c| **c != CHECK_COLUMN) {
                rec.dat(c, chuan_so(cot.get(c).and_then(|&j| sh.o(*r, j))));
            }
            let k = check_rules(&rec);
            rec.dat(CHECK_COLUMN, k);
            dong.push(J::Tu(rec));
        }
        kq.theo_tab.push(((*tab).to_string(), J::Ds(dong)));
    }
    Ok(Some(kq))
}

// ---------------------------------------------------------------- sổ đơn (trang Nhập đơn)
/// `ingest.dossier_folder_name(ma)`
pub fn ten_thu_muc_ho_so(ma: &str) -> String {
    let s: String = py::gop_trang(ma)
        .chars()
        .filter(|c| !matches!(c, '\\' | '/' | ':' | '*' | '?' | '"' | '<' | '>' | '|' | '\u{0}'..='\u{1f}'))
        .collect();
    py::cat(py::cat(&s).trim_end_matches('.')).to_string()
}

/// `ky_bu.form_date(r)`: ngày lần Lưu / Lưu thay đổi gần nhất; không đọc được → hôm nay.
fn ngay_don(r: &Tu) -> Kq<NaiveDate> {
    let mut luc = Vec::new();
    for s in r.lay("su_kien").filter(|v| v.co()).and_then(J::ds).unwrap_or_default() {
        let J::Tu(s) = s else {
            return nhuong("sự kiện của đơn không phải dict");
        };
        if matches!(s.lay("loai"), Some(J::Chu(l)) if l == "luu" || l == "sua") {
            luc.push(s.lay("luc").cloned().unwrap_or_default());
        }
    }
    for s in luc
        .iter()
        .rev()
        .chain(std::iter::once(&r.lay("tao_luc").cloned().unwrap_or_default()))
    {
        if let Some(n) = ngay_iso(dau(&s.str(), 10))? {
            return Ok(n);
        }
    }
    Ok(Local::now().date_naive())
}

/// `x in (r.get('anh') or [])`
fn co_anh(anh: Option<&J>, loai: &str) -> Kq<bool> {
    match anh.filter(|v| v.co()) {
        None => Ok(false),
        Some(J::Ds(d)) => Ok(d.iter().any(|x| matches!(x, J::Chu(s) if s == loai))),
        Some(J::Chu(s)) => Ok(s.contains(loai)),
        Some(J::Tu(t)) => Ok(t.lay(loai).is_some()),
        Some(_) => nhuong("ô ảnh của đơn lạ"),
    }
}

/// `int(r.get('rev') or 0)`
fn so_nguyen(v: Option<&J>) -> Kq<i64> {
    match v.filter(|v| v.co()) {
        None => Ok(0),
        Some(J::Nguyen(n)) => Ok(*n),
        Some(J::Dung(b)) => Ok(i64::from(*b)),
        Some(J::Chu(s)) if !s.contains('_') => match py::so_nguyen(s) {
            Some(n) => Ok(n),
            None => nhuong("rev của đơn lạ"),
        },
        Some(_) => nhuong("rev của đơn lạ"),
    }
}

/// `len(r.get('thua') or [])`
fn do_dai(v: Option<&J>) -> Kq<usize> {
    match v.filter(|v| v.co()) {
        None => Ok(0),
        Some(J::Ds(d)) => Ok(d.len()),
        Some(J::Tu(t)) => Ok(t.0.len()),
        Some(J::Chu(s)) => Ok(s.chars().count()),
        Some(_) => nhuong("thửa của đơn lạ"),
    }
}

/// Một đơn của sổ đơn: (mục gửi, [(sha256, file)])
pub type Don = (Tu, Vec<(String, PathBuf)>);

/// `don_may(dd)`
pub fn so_don(dd: &CuaDiaBan) -> Kq<Vec<Don>> {
    const TEP_ANH: [(&str, &str); 3] = [("truoc", "truoc.jpg"), ("sau", "sau.jpg"), ("chu_ky", "chu_ky.png")];
    let goc = &dd.nhap_don;
    let mut ngay: Vec<String> = match tep::con(goc) {
        Ok(ds) => ds
            .iter()
            .filter(|p| p.is_dir())
            .map(|p| tep::ten(p))
            .filter(|t| t.chars().count() == 10 && t.chars().nth(4) == Some('-'))
            .collect(),
        Err(_) => Vec::new(),
    };
    ngay.sort();
    let la_id = |t: &str| {
        let b = t.as_bytes();
        b.len() == 20
            && b.iter().enumerate().all(|(i, c)| match i {
                8 | 15 => *c == b'_',
                0..=14 => c.is_ascii_digit(),
                _ => c.is_ascii_digit() || (b'a'..=b'f').contains(c),
            })
    };
    let mut ra = Vec::new();
    for n in &ngay {
        let mut cac: Vec<PathBuf> = tep::con(&goc.join(n))
            .or_else(|_| nhuong("không đọc được thư mục ngày của sổ đơn"))?
            .into_iter()
            .filter(|p| p.is_dir() && la_id(&tep::ten(p)))
            .collect();
        cac.sort_by_cached_key(|p| tep::khoa_sap(p));
        for t in cac {
            let Ok(b) = fs::read(t.join("don.json")) else { continue };
            let Ok(s) = std::str::from_utf8(&b) else { continue };
            let Ok(J::Tu(r)) = cau_hinh::json::doc(s) else { continue };
            let tt = r.lay("trang_thai").and_then(J::chu).unwrap_or_default();
            if tt != "da_luu" && tt != "da_xoa" {
                continue;
            }
            let ma = chu_hoac(r.lay("ma"));
            let thon = chu_hoac(r.lay("thon"));
            let xoa = tt == "da_xoa";
            let mut tep_don = Tu::default();
            let mut bam_don: Vec<(String, PathBuf)> = Vec::new();
            if !xoa {
                let mut cac_tep: Vec<(&str, PathBuf)> = Vec::new();
                if let Ok(tm) = phien::thu_muc_nguon(&thon, &dd.input_bieu_mau_da_ky) {
                    let ten = ten_thu_muc_ho_so(&loi::chu::nfc(&ma));
                    let tm = tm.join(&ten);
                    cac_tep.push(("don", tm.join(format!("{ten} - GCN.pdf"))));
                    cac_tep.push(("cccd", tm.join(format!("{ten} - GT.pdf"))));
                }
                for (loai, f) in TEP_ANH {
                    if co_anh(r.lay("anh"), loai)? {
                        cac_tep.push((loai, t.join(f)));
                    }
                }
                for (loai, f) in cac_tep {
                    if f.is_file() {
                        let (sha, _) = bam(&f).or_else(|_| nhuong("không băm được tệp của đơn"))?;
                        tep_don.dat(loai, sha.as_str());
                        match bam_don.iter_mut().find(|x| x.0 == sha) {
                            Some(x) => x.1 = f,
                            None => bam_don.push((sha, f)),
                        }
                    }
                }
            }
            let mut ky_bu = Vec::new();
            for s in r.lay("su_kien").filter(|v| v.co()).and_then(J::ds).unwrap_or_default() {
                let J::Tu(s) = s else {
                    return nhuong("sự kiện của đơn không phải dict");
                };
                if matches!(s.lay("loai"), Some(J::Chu(l)) if l == "ky_bu") && s.lay("luc").is_some_and(J::co) {
                    ky_bu.push(s.lay("luc").cloned().unwrap_or_default());
                }
            }
            let mut than = Tu::default();
            than.dat("mau", r.lay("mau").filter(|v| v.co()).cloned().unwrap_or_else(|| J::from("")));
            than.dat(
                "du_lieu",
                r.lay("du_lieu").filter(|v| v.co()).cloned().unwrap_or(J::Tu(Tu::default())),
            );
            let mut form = Tu::default();
            form.dat("than", than);
            form.dat("ngay_don", ngay_don(&r)?.format("%Y-%m-%d").to_string());
            if let Some(J::Tu(f)) = r.lay("form") {
                form.dat("o_nhap", J::Tu(f.clone()));
            }
            let Some(id) = r.lay("id") else { return nhuong("đơn thiếu id") };
            let tao_luc = r.lay("tao_luc").filter(|v| v.co());
            let mut d = Tu::default();
            d.dat("id", id.clone());
            d.dat("rev", so_nguyen(r.lay("rev"))?);
            d.dat("ngay_luu", n.as_str());
            d.dat("tao_luc", tao_luc.map_or_else(|| format!("{n}T00:00:00"), J::str));
            d.dat("gio_ro", tao_luc.is_some() && !r.lay("nguon_nhap").is_some_and(J::co));
            d.dat("ma", ma);
            d.dat("thon", thon);
            d.dat("ho_ten", chu_hoac(r.lay("ho_ten")));
            d.dat("mau", chu_hoac(r.lay("mau")));
            d.dat("so_thua", do_dai(r.lay("thua"))?);
            let tt = if xoa {
                "huy"
            } else if r.lay("phien").is_some_and(J::co) {
                "da_chuyen"
            } else {
                "da_luu"
            };
            d.dat("trang_thai", tt);
            d.dat("form", form);
            d.dat("ky_bu_luc", ky_bu.pop().unwrap_or(J::Rong));
            d.dat("phien", chu_hoac(r.lay("phien")));
            d.dat("tep", tep_don);
            kiem_so(&J::Tu(d.clone()))?;
            ra.push((d, bam_don));
        }
    }
    Ok(ra)
}

// ---------------------------------------------------------------- phiên: hồ sơ, bảng, báo cáo
/// `len(pdfium(f))`: số trang khi lopdf đếm cây trang khớp /Count (pdfium lấy /Count); file rỗng → 0; còn lại → nhường.
fn so_trang(f: &Path) -> Kq<i64> {
    let (n, loi) = cau_hinh::pdf::inspect_pdf(f);
    if loi.contains("EmptyFileError") {
        return Ok(0);
    }
    if !loi.is_empty() {
        return nhuong("PDF hồ sơ đọc không chắc");
    }
    let b = fs::read(f).or_else(|_| nhuong("không đọc được PDF hồ sơ"))?;
    match lopdf::Document::load_metadata_mem(&b) {
        Ok(m) if m.page_count == n && !m.encrypted => Ok(i64::from(n)),
        _ => nhuong("số trang PDF không chắc"),
    }
}

pub struct HoSo {
    /// `  bỏ qua — …`
    pub bo_qua: Vec<String>,
    /// mục `{'ma', 'ket_qua', 'tep'}`
    pub lo: Vec<J>,
    /// {sha256: file}
    pub bam_cua: ThuTu<PathBuf>,
}

/// `day_ho_so` phần đọc trên máy (`ho_so.doc_thu_muc_ho_so` + băm PDF + số trang).
pub fn ho_so(dot: &Path, bo_qua_tep: bool) -> Kq<HoSo> {
    let mut kq = HoSo {
        bo_qua: Vec::new(),
        lo: Vec::new(),
        bam_cua: ThuTu::default(),
    };
    let mut da_gap = std::collections::HashSet::new();
    for jp in cau_hinh::nguon::tim_json_ho_so(dot) {
        let thu_muc = jp.parent().map(tep::ten).unwrap_or_default();
        let ten = tep::ten(&jp);
        let Some(nd) = tep::json(&jp) else {
            kq.bo_qua.push(format!("{thu_muc}: không đọc được {ten}"));
            continue;
        };
        let ma = match &nd {
            J::Tu(t) => py::cat(&chu_hoac(t.lay("ma_ho_so"))).to_string(),
            _ => String::new(),
        };
        if ma.is_empty() || da_gap.contains(&ma) {
            let vi_sao = if ma.is_empty() {
                "không có mã hồ sơ"
            } else {
                "trùng mã hồ sơ với thư mục khác"
            };
            kq.bo_qua.push(format!("{thu_muc}: {ten} {vi_sao}"));
            continue;
        }
        da_gap.insert(ma.clone());
        let mut tep_hs = Vec::new();
        if !bo_qua_tep {
            let mut pdf: Vec<PathBuf> = jp
                .parent()
                .map(|p| tep::con(p).unwrap_or_default())
                .unwrap_or_default()
                .into_iter()
                .filter(|p| p.is_file() && tep::duoi(&tep::ten(p)) == ".pdf")
                .collect();
            pdf.sort_by_cached_key(|p| tep::khoa_sap(p));
            for f in pdf {
                let (sha, _) = bam(&f).or_else(|_| nhuong("không băm được PDF hồ sơ"))?;
                let mut t = Tu::default();
                t.dat("ten", tep::ten(&f));
                t.dat("sha256", sha.as_str());
                t.dat("so_trang", so_trang(&f)?);
                tep_hs.push(J::Tu(t));
                kq.bam_cua.dat(&sha, f);
            }
        }
        let mut m = Tu::default();
        m.dat("ma", ma);
        m.dat("ket_qua", sach_sau(&nd));
        m.dat("tep", J::Ds(tep_hs));
        let m = J::Tu(m);
        kiem_so(&m)?;
        kq.lo.push(m);
    }
    Ok(kq)
}

/// `HS.doc_json_phien(dot, ten)`: dict hoặc None.
pub fn json_phien(dot: &Path, ten: &str) -> Kq<J> {
    let v = match tep::json(&dot.join(ten)) {
        Some(J::Tu(t)) => J::Tu(t),
        _ => J::Rong,
    };
    kiem_so(&v)?;
    Ok(v)
}

/// Giá trị một ô dòng bảng → JSON (lồng nhau: ngày / tập / bộ thì httpx không gửi được → nhường).
fn v_json(v: &V) -> Kq<J> {
    Ok(match v {
        V::Rong => J::Rong,
        V::Dung(b) => J::Dung(*b),
        V::So(n) => J::Nguyen(*n),
        V::Thuc(x) if x.is_finite() => J::Thuc(*x),
        V::Chu(s) => J::Chu(s.clone()),
        V::Ds(d) => J::Ds(d.iter().map(v_json).collect::<Kq<_>>()?),
        V::Tu(t) => J::Tu(Tu(t.0.iter().map(|(k, x)| Ok((k.to_string(), v_json(x)?))).collect::<Kq<_>>()?)),
        V::Chung(x) => v_json(x)?,
        V::Thuc(_) | V::Ngay(_) | V::Bo(_) => return nhuong("giá trị dòng bảng lạ"),
    })
}

/// `RS.dong_ra_json(dong)`
fn dong_ra_json(r: &loi::gia::Tu) -> Kq<J> {
    let mut t = Tu::default();
    for (k, v) in &r.0 {
        if k == "_row" {
            continue;
        }
        let v = match (k.as_ref(), v) {
            ("_yellow", V::Ds(d)) => {
                let mut s: Vec<String> = d
                    .iter()
                    .map(|x| x.chu().map(str::to_string))
                    .collect::<Option<_>>()
                    .unwrap_or_default();
                s.sort();
                s.dedup();
                J::from(s)
            }
            (_, V::Ngay(n)) => {
                let mut d = Tu::default();
                d.dat("ngay", format!("{:04}-{:02}-{:02}", n.nam, n.thang, n.ngay));
                J::Tu(d)
            }
            (_, v) => v_json(v)?,
        };
        t.0.push((k.to_string(), v));
    }
    Ok(J::Tu(t))
}

pub struct Bang {
    pub ten: String,
    /// khóa bảng trong đường dẫn
    pub khoa: String,
    /// dòng, hay câu SystemExit của read_review
    pub dong: Result<J, String>,
}

/// Các bảng rà soát của phiên (`cfg.cac_bang_ra_soat(dot)`).
pub fn bang(dot: &Path) -> Kq<Vec<Bang>> {
    let mut ra = Vec::new();
    for f in phien::cac_bang_ra_soat(dot) {
        let ten = tep::ten(&f);
        let khoa = phien::khoa_bang(&ten);
        if !super::gui::doan_chac(&khoa) {
            return nhuong("tên bảng rà soát có ký tự lạ");
        }
        let dong = match so_sach::ra_soat::doc(&f, true) {
            Ok(ds) => Ok(J::Ds(ds.iter().map(dong_ra_json).collect::<Kq<_>>()?)),
            Err(so_sach::Loi::Py(Loi::Dung(cau))) => Err(cau),
            Err(e) => return nhuong(format!("bảng rà soát: {e}")),
        };
        ra.push(Bang { ten, khoa, dong });
    }
    Ok(ra)
}

/// `PureWindowsPath(s).parts` bỏ ổ đĩa / gốc.
fn phan_win(s: &str) -> Vec<String> {
    let s = s.replace('/', "\\");
    let mut sau = s.as_str();
    if let Some(x) = sau.strip_prefix("\\\\") {
        // \\máy\chia\...
        let mut it = x.splitn(3, '\\');
        let _ = (it.next(), it.next());
        sau = it.next().unwrap_or_default();
    } else if sau.len() >= 2 && sau.as_bytes().get(1) == Some(&b':') && sau.is_char_boundary(2) {
        sau = sau.get(2..).unwrap_or_default();
    }
    sau.split('\\').filter(|x| !x.is_empty() && *x != ".").map(str::to_string).collect()
}

/// `kiem_de_gui(kiem)`
fn kiem_de_gui(k: &Tu) -> Tu {
    let ten = |v: &J| phan_win(&v.str()).last().cloned().unwrap_or_default();
    let mut k = k.clone();
    for khoa in ["bao_cao", "mau", "ra_soat"] {
        match k.lay(khoa).cloned() {
            Some(v @ J::Chu(_)) => k.dat(khoa, ten(&v)),
            Some(J::Ds(d)) => {
                let moi: Vec<J> = d
                    .iter()
                    .map(|x| {
                        let p = phan_win(&x.str());
                        let cha = if p.len() >= 2 {
                            p.get(p.len() - 2).cloned().unwrap_or_default()
                        } else {
                            String::new()
                        };
                        J::Chu(format!("{cha}/{}", p.last().cloned().unwrap_or_default()))
                    })
                    .collect();
                k.dat(khoa, J::Ds(moi));
            }
            _ => {}
        }
    }
    if let Some(J::Tu(kc)) = k.lay("kiem_cong_thuc").cloned() {
        let moi =
            kc.0.iter()
                .map(|(a, b)| match b {
                    J::Chu(_) if a == "engine" || a == "ban_tinh_lai" => (a.clone(), J::Chu(ten(b))),
                    _ => (a.clone(), b.clone()),
                })
                .collect();
        k.dat("kiem_cong_thuc", J::Tu(Tu(moi)));
    }
    if let Some(J::Tu(x)) = k.lay("xuat_ho_so").cloned() {
        k.dat("xuat_ho_so", J::Tu(Tu(x.0.into_iter().filter(|(a, _)| a != "thu_muc").collect())));
    }
    k
}

/// `datetime.fromtimestamp(st_mtime)`
fn gio_sua(f: &Path) -> Option<NaiveDateTime> {
    let t = fs::metadata(f).and_then(|m| m.modified()).ok()?;
    let d: DateTime<Local> = t.into();
    let n = d.naive_local();
    // fromtimestamp làm tròn tới micro giây (nửa chẵn): mốc dưới micro giây chỉ ảnh hưởng thứ tự hai file cùng micro giây
    Some(n)
}

/// `RE_GIO_TEN_BAO_CAO.search(stem)` → datetime
fn gio_trong_ten(than: &str) -> Option<Option<NaiveDateTime>> {
    let b = than.as_bytes();
    let so = |a: usize, n: usize| -> Option<u32> {
        let x = b.get(a..a + n)?;
        x.iter()
            .all(u8::is_ascii_digit)
            .then(|| std::str::from_utf8(x).ok()?.parse().ok())?
    };
    for i in 0..b.len() {
        // mẫu ISO mới _(\d{4})-(\d{2})-(\d{2})_(\d{2})(\d{2}) (#1041) và mẫu cũ _(\d{2})-(\d{2})-(\d{4})_(\d{2})h(\d{2}),
        // lấy mốc xuất hiện đầu tiên như bản Python (core/tien_do.gio_tu_ten_bao_cao)
        let moc = if b.get(i) == Some(&b'_')
            && b.get(i + 5) == Some(&b'-')
            && b.get(i + 8) == Some(&b'-')
            && b.get(i + 11) == Some(&b'_')
        {
            match (so(i + 1, 4), so(i + 6, 2), so(i + 9, 2), so(i + 12, 2), so(i + 14, 2)) {
                (Some(y), Some(mo), Some(d), Some(h), Some(mi)) => Some((d, mo, y, h, mi)),
                _ => None,
            }
        } else if b.get(i) == Some(&b'_')
            && b.get(i + 3) == Some(&b'-')
            && b.get(i + 6) == Some(&b'-')
            && b.get(i + 11) == Some(&b'_')
            && b.get(i + 14) == Some(&b'h')
        {
            match (so(i + 1, 2), so(i + 4, 2), so(i + 7, 4), so(i + 12, 2), so(i + 15, 2)) {
                (Some(d), Some(mo), Some(y), Some(h), Some(mi)) => Some((d, mo, y, h, mi)),
                _ => None,
            }
        } else {
            None
        };
        if let Some((d, mo, y, h, mi)) = moc {
            let luc = i32::try_from(y)
                .ok()
                .filter(|y| *y >= 1)
                .and_then(|y| NaiveDate::from_ymd_opt(y, mo, d))
                .and_then(|n| n.and_hms_opt(h, mi, 0));
            return Some(luc);
        }
    }
    None
}

/// `bao_cao_may(thu_muc, log, ma_phien)` → [(file, mục gửi)]
pub fn bao_cao(thu_muc: &Path, log: &Path, ma_phien: &str) -> Kq<Vec<(PathBuf, Tu)>> {
    let mut cac = phien::file_bao_cao(thu_muc);
    cac.sort_by_cached_key(|p| tep::khoa_sap(p));
    let mut ds: Vec<(NaiveDateTime, PathBuf, Tu)> = Vec::new();
    for f in cac {
        let ten = tep::ten(&f);
        let than = tep::than(&ten).to_string();
        if ten.starts_with("~$") || ten.starts_with('_') || than.ends_with("_recalc_check") {
            continue;
        }
        let k = match tep::json(&log.join(format!("{than}_kiem.json"))) {
            Some(J::Tu(t)) => t,
            _ => Tu::default(),
        };
        let mut luc = match k.lay("thoi_gian").filter(|v| v.co()) {
            Some(v) => luc_iso(dau(&v.str(), 19))?,
            None => None,
        };
        if luc.is_none() {
            luc = gio_trong_ten(&than).flatten();
        }
        let Some(luc) = luc.or_else(|| gio_sua(&f)) else { continue };
        ds.push((luc, f, k));
    }
    ds.sort_by_key(|x| x.0);
    let mut ra = Vec::new();
    for (luc, f, k) in ds {
        let kiem = match sach_sau(&J::Tu(kiem_de_gui(&k))) {
            J::Tu(t) => t,
            _ => Tu::default(),
        };
        let cac_phien: Vec<J> = match kiem.lay("phien") {
            Some(J::Ds(d)) if ma_phien.is_empty() => d.iter().map(|p| J::Chu(p.str())).collect(),
            _ => Vec::new(),
        };
        let (sha, _) = bam(&f).or_else(|_| nhuong("không băm được báo cáo"))?;
        let mut m = Tu::default();
        m.dat("phien", ma_phien);
        m.dat("ten", tep::ten(&f));
        m.dat("sha256", sha);
        m.dat("luc", luc.format("%Y-%m-%dT%H:%M:%S").to_string());
        m.dat("kiem", kiem);
        m.dat("cac_phien", J::Ds(cac_phien));
        kiem_so(&J::Tu(m.clone()))?;
        ra.push((f, m));
    }
    Ok(ra)
}

/// `tien_do.doc_moc(dd)` → [(ngày ISO, nội dung)]
pub fn moc(dd: &CuaDiaBan) -> Kq<Vec<(String, J)>> {
    let tm = dd.dir.join("tien_do");
    let mut cac: Vec<PathBuf> = tep::con(&tm)
        .unwrap_or_default()
        .into_iter()
        .filter(|p| {
            let t = tep::ten(p);
            let (dau_ten, duoi) = if cfg!(windows) {
                (t.to_lowercase(), t.to_lowercase())
            } else {
                (t.clone(), t.clone())
            };
            dau_ten.starts_with("moc_") && duoi.ends_with(".json")
        })
        .collect();
    cac.sort_by_cached_key(|p| tep::khoa_sap(p));
    let mut ra = Vec::new();
    for f in cac {
        let ten = tep::ten(&f);
        let than = tep::than(&ten);
        let Some(ngay) = ngay_iso(than.get(4..).unwrap_or_default())? else {
            continue;
        };
        let d = match tep::json(&f) {
            Some(J::Tu(t)) => t,
            _ => continue,
        };
        if d.lay("tong").is_some_and(J::co) {
            let d = J::Tu(d);
            kiem_so(&d)?;
            ra.push((ngay.format("%Y-%m-%d").to_string(), d));
        }
    }
    Ok(ra)
}

/// `cac_phien_co_bang(goc, ma)`
pub fn cac_phien_co_bang(dd: &CuaDiaBan) -> Vec<String> {
    let mut ra: Vec<String> = tep::con(&dd.dot)
        .unwrap_or_default()
        .into_iter()
        .filter(|d| d.is_dir() && !phien::cac_bang_ra_soat(d).is_empty())
        .map(|d| tep::ten(&d))
        .collect();
    ra.sort();
    ra
}

/// `cac_don_vi_co_nguon(goc, ma, loai)`
pub fn cac_don_vi_co_nguon(thu_muc: &Path) -> Vec<String> {
    let mut ra: Vec<String> = tep::con(thu_muc)
        .unwrap_or_default()
        .into_iter()
        .filter(|d| d.is_dir())
        .map(|d| tep::ten(&d))
        .filter(|t| !t.starts_with('.') && !t.starts_with('_'))
        .collect();
    ra.sort();
    ra
}

/// Thư mục phiên (`cfg.thu_muc_dot`) — tên lạ thì bản Python dừng ngang: nhường.
pub fn thu_muc_phien(ma_phien: &str, dd: &CuaDiaBan) -> Kq<cau_hinh::duong_dan::Phien> {
    if !super::gui::doan_chac(ma_phien) {
        return nhuong("mã phiên có ký tự lạ");
    }
    thu_muc_dot(ma_phien, &dd.dot).or_else(|_| nhuong("mã phiên lạ"))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn ten_thu_muc_nhu_ingest() {
        assert_eq!(ten_thu_muc_ho_so("  CV  300012. "), "CV 300012");
        assert_eq!(ten_thu_muc_ho_so("a/b:c\u{1}d..."), "abcd");
    }

    #[test]
    fn ngay_nhu_fromisoformat() {
        let n = |s: &str| ngay_iso(s).ok().flatten().map(|d| d.to_string());
        assert_eq!(n("2026-11-18").as_deref(), Some("2026-11-18"));
        assert_eq!(n("20261118").as_deref(), Some("2026-11-18"));
        assert_eq!(n("2026-13-01"), None);
        assert_eq!(n("None"), None);
        assert!(ngay_iso("2026-W47-1").is_err());
    }

    #[test]
    fn ten_windows() {
        assert_eq!(phan_win("C:\\a\\b\\x.xlsx"), ["a", "b", "x.xlsx"]);
        assert_eq!(phan_win("dot/p/ra_soat.xlsx"), ["dot", "p", "ra_soat.xlsx"]);
        assert_eq!(phan_win("x.xlsx"), ["x.xlsx"]);
    }

    #[test]
    fn gio_trong_ten_bao_cao() {
        let g = gio_trong_ten("BaoCao_ThuThap_OCR_Thon A_18-11-2026_09h05").flatten();
        assert_eq!(g.map(|x| x.to_string()).as_deref(), Some("2026-11-18 09:05:00"));
        let g = gio_trong_ten("BaoCao_ThuThap_OCR_Thon A_2026-11-18_0905").flatten();
        assert_eq!(g.map(|x| x.to_string()).as_deref(), Some("2026-11-18 09:05:00"));
        assert_eq!(gio_trong_ten("BaoCao_31-02-2026_09h05"), Some(None));
        assert_eq!(gio_trong_ten("BaoCao_2026-02-31_0905"), Some(None));
        assert_eq!(gio_trong_ten("BaoCao"), None);
    }
}
