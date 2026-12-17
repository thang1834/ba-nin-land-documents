//! Danh sách hồ sơ đã làm của địa bàn — Biểu 1 (scripts/da_lam.py).

use std::fs;
use std::path::{Path, PathBuf};

use loi::ma::khoa_ma_ho_so;
use loi::py;
use loi::to::khoa_to_thua as khoa_chu;
use sha1::{Digest, Sha1};

use crate::bang_tinh::{self, CachDoc, O, Sheet, So, chu_hoac, ten_cot};
use crate::cau_hinh::CauHinh;
use crate::json::{J, Tu};
use crate::khai_bao::doc_dia_ban;
use crate::loi::{Kq, Loi};
use crate::tep::{self, TuDien};

pub const KHOA_DIA_BAN: &str = "da_lam";
pub const SHEET_MAC_DINH: &str = "BIEU 01";
const SO_DONG_TIM_TIEU_DE: u32 = 30;
const COT_MA: &str = "Số phát hành GCN";
const COT_TO_BDDC: &str = "Số hiệu tờ trên bản đồ địa chính";
const COT_THUA_BDDC: &str = "Số thứ tự thửa trên bản đồ địa chính";
const COT_DIA_CHI: &str = "Địa chỉ thửa đất";
const COT_CHU: &str = "Họ và tên chủ sử dụng";

/// `khoa_ma`: ô không có chữ số → '' (không phải mã)
pub fn khoa_ma(ma: &str) -> String {
    let s = py::noi_tu(&py::nfc(ma));
    if s.chars().any(|c| py::isdigit(&c.to_string())) {
        khoa_ma_ho_so(&s)
    } else {
        String::new()
    }
}

/// `khoa_to_thua`: '<tờ>_<thửa>' đã chuẩn hóa; thiếu một trong hai → ''
pub fn khoa_to_thua(to: Option<&O>, thua: Option<&O>) -> String {
    let chu = |o: Option<&O>| o.map_or_else(String::new, O::str);
    khoa_chu(&chu(to), &chu(thua))
}

/// `_so`
fn so(o: Option<&O>) -> String {
    let t = o.map_or_else(String::new, |o| py::nfc(&o.str()).into_owned());
    loi::to::norm_number_text(&t).to_string()
}

/// Một dòng của danh sách (số dòng trong sheet để người dùng mở file dò lại).
#[derive(Debug, Clone, PartialEq)]
pub struct Dong {
    pub dong: u32,
    pub ma: String,
    pub to_thua: String,
    pub chu: J,
    pub dia_chi: J,
}

/// Kết quả đọc một file đã làm.
#[derive(Debug, Clone)]
pub struct DaLam {
    pub path: PathBuf,
    pub sheet: String,
    pub ma: TuDien<Vec<Dong>>,
    pub to_thua: TuDien<Vec<Dong>>,
    pub so_dong: usize,
    pub so_dong_co_khoa: usize,
}

impl DaLam {
    fn moi(path: &Path, sheet: &str) -> DaLam {
        DaLam {
            path: path.to_path_buf(),
            sheet: sheet.to_string(),
            ma: TuDien::default(),
            to_thua: TuDien::default(),
            so_dong: 0,
            so_dong_co_khoa: 0,
        }
    }

    pub fn ten(&self) -> String {
        tep::ten(&self.path)
    }

    pub fn dong_cua_ma(&self, ma: &str) -> &[Dong] {
        self.ma.lay(&khoa_ma(ma)).map_or(&[], Vec::as_slice)
    }

    pub fn co_ma(&self, ma: &str) -> bool {
        self.ma.lay(&khoa_ma(ma)).is_some()
    }

    pub fn theo_to_thua(&self, to: &str, thua: &str) -> &[Dong] {
        self.to_thua.lay(&khoa_chu(to, thua)).map_or(&[], Vec::as_slice)
    }

    pub fn tom_tat(&self) -> String {
        format!("{} ({} hồ sơ GCN, {} thửa)", self.ten(), self.ma.dai(), self.to_thua.dai())
    }

    /// File đệm data/_he_thong/da_lam/*.json của bản Python
    fn json(&self, khoa: J) -> J {
        let nhom = |t: &TuDien<Vec<Dong>>| {
            let mot = |(k, ds): &(String, Vec<Dong>)| (k.clone(), J::from(ds.iter().map(Dong::json).collect::<Vec<_>>()));
            J::Tu(Tu(t.cac().iter().map(mot).collect()))
        };
        let mut d = Tu::default();
        d.dat("khoa", khoa);
        d.dat("file", tep::chu(&self.path));
        d.dat("sheet", self.sheet.as_str());
        d.dat("ma", nhom(&self.ma));
        d.dat("to_thua", nhom(&self.to_thua));
        d.dat("so_dong", self.so_dong);
        d.dat("so_dong_co_khoa", self.so_dong_co_khoa);
        J::Tu(d)
    }

    fn tu_json(path: &Path, d: &J) -> Option<DaLam> {
        let nhom = |k: &str| {
            let mut ra = TuDien::default();
            for (k, ds) in &d.lay(k)?.tu()?.0 {
                ra.dat(k, ds.ds()?.iter().map(Dong::tu_json).collect::<Option<Vec<_>>>()?);
            }
            Some(ra)
        };
        let so = |k: &str| match d.lay(k) {
            Some(J::Nguyen(n)) => usize::try_from(*n).ok(),
            _ => None,
        };
        Some(DaLam {
            path: path.to_path_buf(),
            sheet: d.lay("sheet")?.chu()?.to_string(),
            ma: nhom("ma")?,
            to_thua: nhom("to_thua")?,
            so_dong: so("so_dong")?,
            so_dong_co_khoa: so("so_dong_co_khoa")?,
        })
    }
}

impl Dong {
    pub fn json(&self) -> J {
        let mut d = Tu::default();
        d.dat("dong", i64::from(self.dong));
        d.dat("ma", self.ma.as_str());
        d.dat("to_thua", self.to_thua.as_str());
        d.dat("chu", self.chu.clone());
        d.dat("dia_chi", self.dia_chi.clone());
        J::Tu(d)
    }

    fn tu_json(d: &J) -> Option<Dong> {
        let J::Nguyen(dong) = d.lay("dong")? else {
            return None;
        };
        Some(Dong {
            dong: u32::try_from(*dong).ok()?,
            ma: d.lay("ma")?.chu()?.to_string(),
            to_thua: d.lay("to_thua")?.chu()?.to_string(),
            chu: d.lay("chu")?.clone(),
            dia_chi: d.lay("dia_chi")?.clone(),
        })
    }
}

/// {tên cột: số cột} của dòng r: tên lặp thì lấy cột sau (chỗ của lần đầu)
fn tieu_de(ws: &Sheet, r: u32, max_c: u32) -> TuDien<u32> {
    let mut hd = TuDien::default();
    for c in 1..=max_c {
        if let Some(o) = ws.o(r, c).filter(|o| !o.trong()) {
            hd.dat(&ten_cot(Some(o)), c);
        }
    }
    hd
}

/// `doc_tu_wb`
pub fn doc_tu_so(wb: &mut dyn So, sheet: &str, ten: &str, path: &Path) -> Kq<DaLam> {
    let chuan = |s: &str| loi::chu::chuan_hoa_ten_cot(s);
    let can = Some(chuan(sheet))
        .filter(|s| !s.is_empty())
        .unwrap_or_else(|| SHEET_MAC_DINH.to_string());
    let cac = wb.ten_sheet();
    let Some(dung) = cac.iter().rev().find(|s| chuan(s) == can) else {
        return Err(Loi::KhongCoSheet(format!(
            "{ten} không có sheet \"{can}\" (có: {})",
            py::repr_ds(&cac)
        )));
    };
    let ws = wb.sheet(dung)?;
    let (max_r, max_c) = ws.pham_vi();
    let td = (1..=max_r.min(SO_DONG_TIM_TIEU_DE))
        .map(|r| (r, tieu_de(&ws, r, max_c)))
        .find(|(_, hd)| hd.lay(COT_TO_BDDC).is_some() && hd.lay(COT_THUA_BDDC).is_some());
    let Some((r_td, hd)) = td else {
        let hd0 = tieu_de(&ws, 1, max_c);
        let thieu = if hd0.lay(COT_TO_BDDC).is_none() {
            COT_TO_BDDC
        } else {
            COT_THUA_BDDC
        };
        return Err(Loi::ThieuCot(format!("{ten} thiếu cột \"{thieu}\" để đối chiếu")));
    };
    let cot = |t: &str| hd.lay(t).copied();
    let (c_ma, c_dc) = (cot(COT_MA), cot(COT_DIA_CHI));
    let (c_to, c_thua) = (cot(COT_TO_BDDC).unwrap_or(0), cot(COT_THUA_BDDC).unwrap_or(0));
    let c_chu = hd.cac().iter().find(|(t, _)| t.starts_with(COT_CHU)).map(|(_, c)| *c);
    let la_tieu_de = |o: Option<&O>| [COT_TO_BDDC, COT_THUA_BDDC, COT_MA].contains(&ten_cot(o).as_str());
    let mut dl = DaLam::moi(path, dung);
    for r in r_td + 1..=max_r {
        let (v_to, v_thua) = (ws.o(r, c_to), ws.o(r, c_thua));
        let v_ma = c_ma.and_then(|c| ws.o(r, c));
        // dòng số thứ tự cột: V, W là hai số liền nhau đúng vị trí cột và ô C là số
        let (s_to, s_thua) = (so(v_to), so(v_thua));
        let la_so = |s: &str| py::isdigit(s).then(|| py::so_nguyen(s)).flatten();
        if let (Some(_), Some(a), Some(b)) = (c_ma, la_so(&s_to), la_so(&s_thua))
            && b == a + 1
            && (a == i64::from(c_to) || a == i64::from(c_to) - 1)
            && py::isdigit(&so(v_ma))
        {
            continue;
        }
        if la_tieu_de(v_to) || la_tieu_de(v_ma) {
            continue;
        }
        let (k_ma, k_tt) = (khoa_ma(&chu_hoac(v_ma)), khoa_to_thua(v_to, v_thua));
        if k_ma.is_empty() && k_tt.is_empty() {
            continue;
        }
        let o = |c: Option<u32>| c.and_then(|c| ws.o(r, c)).map_or(J::Rong, O::json);
        let d = Dong {
            dong: r,
            ma: if k_ma.is_empty() {
                String::new()
            } else {
                py::noi_tu(&chu_hoac(v_ma))
            },
            to_thua: k_tt.clone(),
            chu: o(c_chu),
            dia_chi: o(c_dc),
        };
        dl.so_dong += 1;
        if !k_ma.is_empty() {
            dl.ma.them(&k_ma, d.clone());
        }
        if !k_tt.is_empty() {
            dl.so_dong_co_khoa += 1;
            dl.to_thua.them(&k_tt, d);
        }
    }
    Ok(dl)
}

/// File đệm của một file trong data/ (`_tep_dem`); ngoài data/ → None
fn tep_dem(c: &CauHinh, path: &Path) -> Option<PathBuf> {
    let du_lieu = tep::that(&c.goc_du_lieu.join("data"));
    path.starts_with(&du_lieu).then(|| {
        let bam: String = Sha1::digest(tep::chu(path).as_bytes())
            .iter()
            .take(8)
            .map(|b| format!("{b:02x}"))
            .collect();
        du_lieu.join("_he_thong").join("da_lam").join(format!("{bam}.json"))
    })
}

/// `doc_file`: đọc file đã làm, dùng chung file đệm với bản Python. Kèm cách đã đọc (None khi lấy từ đệm).
pub fn doc_file(c: &CauHinh, path: &Path, sheet: &str, bao: &mut dyn FnMut(&str)) -> Kq<(DaLam, Option<CachDoc>)> {
    let (dl, cach, dem) = doc_file_hoan(c, path, sheet, bao)?;
    if let Some(dem) = dem {
        dem.ghi();
    }
    Ok((dl, cach))
}

/// File đệm chưa ghi của [`doc_file_hoan`].
#[derive(Debug)]
pub struct DemCho(PathBuf, String);

impl DemCho {
    /// Ghi file đệm; không ghi được thì lần sau đọc lại.
    pub fn ghi(self) {
        let _ = tep::ghi_chu(&self.0, &self.1);
    }
}

/// Như [`doc_file`] nhưng chưa ghi file đệm: lệnh còn có thể nhường bản Python thì chỉ ghi khi chạy xong (đệm có sẵn làm bản Python
/// không in các dòng đọc file).
pub fn doc_file_hoan(c: &CauHinh, path: &Path, sheet: &str, bao: &mut dyn FnMut(&str)) -> Kq<(DaLam, Option<CachDoc>, Option<DemCho>)> {
    let Ok(m) = fs::metadata(path) else {
        return Err(Loi::DaLam(format!("Không thấy file đã làm {}", tep::chu(path))));
    };
    let path = tep::that(path);
    let so_lon = |n: i128| i64::try_from(n).map_or_else(|_| J::Lon(n.to_string()), J::Nguyen);
    let khoa = J::Ds(vec![
        J::Chu(tep::chu(&path)),
        so_lon(tep::gio_sua_ns(&m)),
        so_lon(i128::from(m.len())),
        J::Chu(loi::chu::chuan_hoa_ten_cot(sheet)),
    ]);
    let dem = tep_dem(c, &path);
    if let Some(j) = dem.as_deref().and_then(tep::json)
        && j.lay("khoa") == Some(&khoa)
        && let Some(dl) = DaLam::tu_json(&path, &j)
    {
        return Ok((dl, None, None));
    }
    let (mut wb, cach) = bang_tinh::load_values(c, &path, bao).map_err(|e| match e {
        Loi::Dung(_) | Loi::Chay(_) => Loi::DaLam(format!("Không đọc được file đã làm {}: {e}", tep::ten(&path))),
        e => e,
    })?;
    let dl = doc_tu_so(wb.as_mut(), sheet, &tep::ten(&path), &path)?;
    let dem = dem.map(|d| DemCho(d, crate::json::ghi(&dl.json(khoa), None, false)));
    Ok((dl, Some(cach), dem))
}

/// Khai báo {"file", "sheet"} trong dia_ban.json (`doc_khai_bao`).
pub fn doc_khai_bao(dia_ban_path: &Path) -> Option<(String, String)> {
    let d = doc_dia_ban(dia_ban_path);
    let kb = d.lay(KHOA_DIA_BAN)?;
    let chu = |k: &str| py::cat(&J::str_hoac(kb.lay(k))).to_string();
    let file = Some(chu("file")).filter(|f| !f.is_empty())?;
    Some((
        file,
        Some(chu("sheet"))
            .filter(|s| !s.is_empty())
            .unwrap_or_else(|| SHEET_MAC_DINH.to_string()),
    ))
}

/// `duong_dan`: tên file → trong dau_vao/excel/; đường dẫn tuyệt đối giữ nguyên
pub fn duong_dan(file: &str, input_excel: &Path) -> PathBuf {
    let p = tep::path(file);
    if p.is_absolute() { p } else { input_excel.join(p) }
}

/// `luu_khai_bao`: file rỗng → bỏ khai báo
pub fn luu_khai_bao(file: &str, sheet: &str, dia_ban_path: &Path) -> Kq<Option<J>> {
    let mut d = tep::json_de_sua(dia_ban_path)?;
    let ten = py::cat(file);
    if ten.is_empty() {
        d.bo(KHOA_DIA_BAN);
    } else {
        let sheet = loi::chu::chuan_hoa_ten_cot(sheet);
        let mut kb = Tu::default();
        kb.dat("file", ten);
        kb.dat("sheet", if sheet.is_empty() { SHEET_MAC_DINH } else { &sheet });
        d.dat(KHOA_DIA_BAN, kb);
    }
    let kq = d.lay(KHOA_DIA_BAN).cloned();
    tep::ghi_json(dia_ban_path, &J::Tu(d), 1)?;
    Ok(kq)
}

/// `doc`: chưa khai → None; khai mà không đọc được → lỗi
pub fn doc(c: &CauHinh, dia_ban_path: &Path, input_excel: &Path, bao: &mut dyn FnMut(&str)) -> Kq<Option<DaLam>> {
    match doc_khai_bao(dia_ban_path) {
        None => Ok(None),
        Some((file, sheet)) => Ok(Some(doc_file(c, &duong_dan(&file, input_excel), &sheet, bao)?.0)),
    }
}

/// `hay_none`: (đã làm, câu cảnh báo)
pub fn hay_none(c: &CauHinh, dia_ban_path: &Path, input_excel: &Path, bao: &mut dyn FnMut(&str)) -> Kq<(Option<DaLam>, String)> {
    match doc(c, dia_ban_path, input_excel, bao) {
        Ok(dl) => Ok((dl, String::new())),
        Err(e @ (Loi::DaLam(_) | Loi::KhongCoSheet(_) | Loi::ThieuCot(_))) => Ok((
            None,
            format!("Danh sách đã làm (dia_ban.json \"{KHOA_DIA_BAN}\") không đọc được: {e} — chạy tiếp, KHÔNG bỏ qua hồ sơ đã làm"),
        )),
        Err(e) => Err(e),
    }
}

/// `cau_dong`: 'dòng 5, 6, 7 …'
pub fn cau_dong(ds: &[Dong], toi_da: usize) -> String {
    let so: Vec<String> = ds.iter().take(toi_da).map(|d| d.dong.to_string()).collect();
    format!("dòng {}{}", so.join(", "), if ds.len() > toi_da { " …" } else { "" })
}
