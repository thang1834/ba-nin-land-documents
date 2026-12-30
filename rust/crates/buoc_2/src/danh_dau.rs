//! Quy tắc đánh dấu sổ của Bước 5 (`danh_dau`) trên sổ dạng bất kỳ ([`SoDanhDau`]): [`SoDong`] (dòng trong bộ nhớ — máy chủ đọc từ
//! CSDL) hay [`crate::so_bang::SoBang`] (bảng ô của file, như `SoXlsx`).

use std::collections::HashMap;

use loi::chu::khong_dau;
use loi::py;

use crate::cot::{
    ALL_COLUMNS, CAC_SHEET_THUA, DA_THU, DA_THU_CCCD, DEFAULTS, DON_DKDD, HO_SO_GCN, KHOA, OCR_SHEET, PHIEN_DKDD, PHIEN_GCN, SHEET_OCR,
    TEN_FILE_CCCD, TEN_FILE_GCN, TRACKER_SHEET,
};
use crate::loi::{Kq, Loi, khong_chac};
use crate::o::{O, chuan_so, s};
use crate::tu::Tu;

pub(crate) static TRONG: O = O::Trong;

/// `config.unaccented`, nhanh hơn cho chữ ASCII.
fn kd(s: &str) -> String {
    if s.is_ascii() { s.to_ascii_lowercase() } else { khong_dau(s) }
}

/// Giao tiếp sổ mà `danh_dau` dùng (`SoXlsx` / `SoDong` của bản Python).
pub trait SoDanhDau {
    /// Sheet đang có thửa k (THEO DÕI trước HỒ SƠ OCR) hoặc None.
    fn tab_cua(&self, k: &str) -> Option<&'static str>;
    /// Mã tờ-thửa của sheet THEO DÕI theo thứ tự.
    fn cac_khoa(&self) -> Vec<String>;
    /// Mọi ô của một cột của sheet THEO DÕI.
    fn cac_gia_tri(&self, cot: &str) -> Vec<O>;
    fn co_cot(&self, tab: &str, cot: &str) -> bool;
    fn doc(&self, tab: &str, k: &str, cot: &str) -> Kq<&O>;
    fn ghi(&mut self, tab: &str, k: &str, cot: &str, v: &O) -> Kq<()>;
    /// Thêm thửa k vào HỒ SƠ OCR; `gia_tri` theo thứ tự dict của Python.
    fn them(&mut self, k: &str, gia_tri: &Tu<O>) -> Kq<()>;
}

/// Giá trị trong dict thông tin thửa của hồ sơ GCN/GT (`thua[k]`): ô, hoặc danh sách (`chu`).
#[derive(Debug, Clone, PartialEq)]
pub enum GtThua {
    O(O),
    Ds(Vec<O>),
}

/// `thua[k]`: {'V','W','T','U','xa_cu','chu','dien_tich','ma_loai','dia_chi'}
pub type Thua = Tu<GtThua>;

/// Tham số của `danh_dau` / `danh_dau_da_thu`.
#[derive(Debug, Clone, PartialEq, Default)]
pub struct ThamSo {
    /// `cap_nhat`: (Mã tờ-thửa, (mã hồ sơ, mã phiên)) theo thứ tự dict
    pub cap_nhat: Vec<(O, O, O)>,
    /// 'gcn' / 'ddk'
    pub loai_ddk: bool,
    /// `thua` (None = không truyền)
    pub thua: Vec<(O, Thua)>,
    /// `tep`: Mã tờ-thửa → (tên file GCN, tên file GT)
    pub tep: Vec<(O, (O, O))>,
}

#[derive(Debug, Clone, PartialEq, Default)]
pub struct KqDanhDau {
    pub danh_dau: Vec<String>,
    pub da_co: Vec<String>,
    pub khong_co: Vec<String>,
    /// (khóa, mã trong sổ, mã OCR)
    pub xung_dot: Vec<(String, String, String)>,
    pub khong_ap_dung: Vec<String>,
    pub them: Vec<String>,
    pub ghi_chu: Vec<String>,
}

/// (cột đã thu, cột mã, cột phiên) của loại hồ sơ (`COT_HO_SO`).
pub fn cot_ho_so(ddk: bool) -> [&'static str; 3] {
    if ddk {
        [DA_THU_CCCD, DON_DKDD, PHIEN_DKDD]
    } else {
        [DA_THU, HO_SO_GCN, PHIEN_GCN]
    }
}

/// Truthiness của Python.
fn that(v: &O) -> bool {
    match v {
        O::Trong => false,
        O::Chu(s) => !s.is_empty(),
        O::Nguyen(n) => *n != 0,
        O::Thuc(x) => *x != 0.0,
        O::Bool(b) => *b,
        _ => true,
    }
}

/// `t.get(khoa)` (ô).
fn lay(t: &Thua, khoa: &str) -> Kq<O> {
    match t.lay(khoa) {
        None => Ok(O::Trong),
        Some(GtThua::O(v)) => Ok(v.clone()),
        Some(GtThua::Ds(_)) => khong_chac("danh sách ở ô thông tin thửa"),
    }
}

/// `t.get('chu') or []`
fn cac_chu(t: &Thua) -> Kq<Vec<String>> {
    match t.lay("chu") {
        None => Ok(Vec::new()),
        Some(GtThua::O(v)) if !that(v) => Ok(Vec::new()),
        Some(GtThua::O(_)) => khong_chac("chu không phải danh sách"),
        Some(GtThua::Ds(ds)) => ds
            .iter()
            .map(|x| {
                if let O::Chu(c) = x {
                    Ok(c.clone())
                } else {
                    khong_chac("tên chủ không phải chữ")
                }
            })
            .collect(),
    }
}

/// `_so_m2(v)`: diện tích → số làm tròn 0,1 (None khi không đọc được).
pub fn so_m2(v: &O) -> Option<f64> {
    let mut x = s(v).replace(' ', "");
    if x.contains(',') && x.contains('.') {
        x = x.replace('.', "").replace(',', ".");
    }
    if x.is_empty() {
        return None;
    }
    py::float(&x.replace(',', ".")).map(|f| py::lam_tron(f, 1))
}

/// `_m2(v)`
pub fn m2(v: &O) -> String {
    match so_m2(v) {
        Some(x) => format!("{} m²", py::dang_g(x).replace('.', ",")),
        None => "? m²".to_string(),
    }
}

/// `_so(v)`: chuỗi số → số nguyên, còn lại giữ chữ.
pub fn so(v: &O) -> Kq<O> {
    let x = s(v);
    if py::isdigit(&x) {
        return py::so_nguyen(&x)
            .map(O::Nguyen)
            .ok_or(Loi::KhongChac("int() của chữ số đặc biệt / quá dài"));
    }
    Ok(O::Chu(x))
}

fn o_m2(v: Option<f64>) -> O {
    v.map_or(O::Trong, O::Thuc)
}

/// `_mot_gia_tri(so, cot)`
fn mot_gia_tri(so: &dyn SoDanhDau, cot: &str) -> String {
    let mut gt: Vec<String> = Vec::new();
    for v in so.cac_gia_tri(cot) {
        let x = s(&v);
        if !x.is_empty() && !gt.contains(&x) {
            gt.push(x);
            if gt.len() > 1 {
                return String::new();
            }
        }
    }
    gt.pop().unwrap_or_default()
}

/// `_o_tep(loai, tep_k)` → {cột: giá trị} theo thứ tự.
fn o_tep(ddk: bool, tep: Option<&(O, O)>) -> Vec<(&'static str, String)> {
    let (f_gcn, f_gt) = tep.map_or((String::new(), String::new()), |(a, b)| (s(a), s(b)));
    let mut o = Vec::new();
    if !ddk && !f_gcn.is_empty() {
        o.push((TEN_FILE_GCN, f_gcn));
    }
    if !f_gt.is_empty() {
        o.push((TEN_FILE_CCCD, f_gt));
        if !ddk {
            o.push((DA_THU_CCCD, DA_THU_CCCD.to_string()));
        }
    }
    o
}

/// Một thửa cùng tên chủ: (Mã tờ-thửa, diện tích trong sổ, " <xã 3 cấp không dấu> ").
type CungTen = Tu<Vec<(String, O, String)>>;

/// `_cung_ten(so)`
fn cung_ten(so: &dyn SoDanhDau) -> Kq<CungTen> {
    let mut ra: CungTen = Tu::new();
    let cot_ten: Vec<&str> = ["Thông tin chủ", "Chủ sử dụng xác minh"]
        .into_iter()
        .filter(|c| so.co_cot(TRACKER_SHEET, c))
        .collect();
    let co_xa = so.co_cot(TRACKER_SHEET, "Xã 3 cấp");
    // cùng chữ thì cùng khóa không dấu: nhớ lại (xã, tên lặp nhiều trong sổ)
    let mut nho: HashMap<String, String> = HashMap::new();
    let mut kd_nho = |x: String| -> String {
        if let Some(v) = nho.get(&x) {
            return v.clone();
        }
        let v = kd(&x);
        nho.insert(x, v.clone());
        v
    };
    for k in so.cac_khoa() {
        let xa3 = if co_xa {
            format!(" {} ", kd_nho(s(so.doc(TRACKER_SHEET, &k, "Xã 3 cấp")?)))
        } else {
            "  ".to_string()
        };
        for c in &cot_ten {
            let ten = s(so.doc(TRACKER_SHEET, &k, c)?);
            if !ten.is_empty() {
                let dt = so.doc(TRACKER_SHEET, &k, "Diện tích")?.clone();
                let xa = xa3.clone();
                let k2 = k.clone();
                ra.sua(&kd_nho(ten), Vec::new, move |v| v.push((k2, dt, xa)));
            }
        }
    }
    Ok(ra)
}

/// `_ghi_chu_them(ma, phien, t, cung_ten)`
fn ghi_chu_them(ma: &str, phien: &str, t: &Thua, cung: &[(&String, &Vec<(&str, &O)>)]) -> Kq<String> {
    let xa_cu = lay(t, "xa_cu")?;
    let xa = if that(&xa_cu) {
        format!(" ({} cũ)", xa_cu.str_py())
    } else {
        String::new()
    };
    let chu = cac_chu(t)?.join(", ");
    let chu = if chu.is_empty() { "?".to_string() } else { chu };
    let hoi = |v: String| if v.is_empty() { "?".to_string() } else { v };
    let mut x = format!("Thêm từ hồ sơ GCN/GT {ma}");
    if !phien.is_empty() {
        x += &format!(" (phiên {phien})");
    }
    x += " — thửa không có trong bảng phân loại Bước 1. ";
    x += &format!(
        "GCN ghi tờ {} thửa {}{xa}, chủ {chu}, {}",
        hoi(s(&lay(t, "T")?)),
        hoi(s(&lay(t, "U")?)),
        m2(&lay(t, "dien_tich")?)
    );
    let ma_loai = s(&lay(t, "ma_loai")?);
    if !ma_loai.is_empty() {
        x += &format!(", {ma_loai}");
    }
    x += ".";
    if !cung.is_empty() {
        let phan: Vec<String> = cung
            .iter()
            .map(|(ten, ds)| {
                let mot: Vec<String> = ds.iter().take(5).map(|(k, d)| format!("{k} ({})", m2(d))).collect();
                let them = if ds.len() > 5 {
                    format!(" … ({} thửa)", ds.len())
                } else {
                    String::new()
                };
                format!("{ten} đứng tên: {}{them}", mot.join(", "))
            })
            .collect();
        x += &format!(" Trong sổ, {}.", phan.join("; "));
    }
    Ok(x)
}

/// `_ghi_chu_lech(so, tab, k, ma, t)`
fn ghi_chu_lech(so: &dyn SoDanhDau, tab: &str, k: &str, ma: &str, t: &Thua) -> Kq<String> {
    if s(so.doc(tab, k, "Sheet nguồn")?) == SHEET_OCR {
        return Ok(String::new());
    }
    let chu_so = s(so.doc(tab, k, "Thông tin chủ")?);
    let dt_so = so.doc(tab, k, "Diện tích")?;
    let chu = cac_chu(t)?;
    let mut lech = Vec::new();
    if !chu_so.is_empty() && !chu.is_empty() {
        let k_so = kd(&chu_so);
        if !chu.iter().any(|x| kd(x) == k_so) {
            lech.push(format!("sổ ghi chủ {chu_so}"));
        }
    }
    let dt = lay(t, "dien_tich")?;
    if let (Some(a), Some(b)) = (so_m2(dt_so), so_m2(&dt))
        && a != b
    {
        lech.push(format!("sổ ghi {}", m2(dt_so)));
    }
    if lech.is_empty() {
        return Ok(String::new());
    }
    let chu = if chu.is_empty() { "?".to_string() } else { chu.join(", ") };
    Ok(format!("GCN {ma}: chủ {chu}, {} — khác sổ ({}).", m2(&dt), lech.join("; ")))
}

/// `danh_dau(so, cap_nhat, loai, thua, tep)` → (kết quả, có ô nào được ghi không).
pub fn danh_dau(so: &mut dyn SoDanhDau, ts: &ThamSo) -> Kq<(KqDanhDau, bool)> {
    let [cot_da_thu, cot_ma, cot_phien] = cot_ho_so(ts.loai_ddk);
    let mut kq = KqDanhDau::default();
    let mut sua = false;
    let thua_k: Tu<&Thua> = if ts.loai_ddk {
        Tu::new()
    } else {
        ts.thua.iter().map(|(k, v)| (chuan_so(k), v)).collect()
    };
    let tep_k: Tu<&(O, O)> = ts.tep.iter().map(|(k, v)| (chuan_so(k), v)).collect();
    let mut cung: Option<(CungTen, String)> = None;
    for (k, ma, phien) in &ts.cap_nhat {
        let (k, ma, phien) = (chuan_so(k), s(ma), s(phien));
        let t = thua_k.lay(&k).copied().filter(|t| !t.is_empty());
        let tab = so.tab_cua(&k);
        if let (None, Some(t)) = (tab, t) {
            if cung.is_none() {
                cung = Some((cung_ten(so)?, mot_gia_tri(so, "Xã 2 cấp")));
            }
            let (ct, xa2) = match &cung {
                Some((a, b)) => (a, b.clone()),
                None => return khong_chac("cung_ten"),
            };
            let xa_cu = lay(t, "xa_cu")?;
            let xa = kd(&if that(&xa_cu) { xa_cu.str_py() } else { String::new() });
            // {tên trên GCN: [(Mã tờ-thửa, diện tích)] cùng tên trong sổ, trừ chính thửa này, cùng xã cũ nếu GCN ghi xã cũ}
            let mau_xa = format!(" {xa} ");
            let mut ten: Tu<Vec<(&str, &O)>> = Tu::new();
            for x in cac_chu(t)? {
                let ds = ct
                    .lay(&kd(&x))
                    .map(|ds| {
                        ds.iter()
                            .filter(|d| d.0 != k && (xa.is_empty() || d.2.contains(&mau_xa)))
                            .map(|d| (d.0.as_str(), &d.1))
                            .collect()
                    })
                    .unwrap_or_default();
                ten.dat(x, ds);
            }
            let cung_loc: Vec<(&String, &Vec<(&str, &O)>)> = ten.iter().filter(|x| !x.1.is_empty()).collect();
            let ghi_chu = ghi_chu_them(&ma, &phien, t, &cung_loc)?;
            let mut gt: Tu<O> = Tu::new();
            gt.dat(KHOA.to_string(), O::chu(&k));
            gt.dat("Xã 2 cấp".to_string(), O::Chu(xa2));
            gt.dat(
                "Xã 3 cấp".to_string(),
                if that(&xa_cu) {
                    O::Chu(format!("Xã {}", xa_cu.str_py()))
                } else {
                    O::chu("")
                },
            );
            gt.dat("Số tờ bản đồ".to_string(), self::so(&lay(t, "V")?)?);
            gt.dat("Số thứ tự thửa đất".to_string(), self::so(&lay(t, "W")?)?);
            gt.dat("Số tờ bản đồ (3 cấp)".to_string(), self::so(&lay(t, "T")?)?);
            gt.dat("Số thứ tự thửa đất (3 cấp)".to_string(), self::so(&lay(t, "U")?)?);
            gt.dat("Mã loại đất".to_string(), O::Chu(s(&lay(t, "ma_loai")?)));
            gt.dat("Diện tích".to_string(), o_m2(so_m2(&lay(t, "dien_tich")?)));
            gt.dat("Địa chỉ thửa đất chi tiết".to_string(), O::Chu(s(&lay(t, "dia_chi")?)));
            gt.dat("Sheet nguồn".to_string(), O::chu(SHEET_OCR));
            for (c, v) in DEFAULTS {
                gt.dat(c.to_string(), O::chu(v));
            }
            gt.dat("Tình trạng cấp GCN".to_string(), O::chu("Đã cấp"));
            gt.dat(cot_da_thu.to_string(), O::chu(cot_da_thu));
            gt.dat(cot_ma.to_string(), O::chu(&ma));
            gt.dat(cot_phien.to_string(), O::chu(&phien));
            for (c, v) in o_tep(ts.loai_ddk, tep_k.lay(&k).copied()) {
                gt.dat(c.to_string(), O::Chu(v));
            }
            gt.dat("Ghi chú".to_string(), O::Chu(ghi_chu));
            so.them(&k, &gt)?;
            kq.them.push(k);
            sua = true;
            continue;
        }
        let Some(tab) = tab else {
            kq.khong_co.push(k);
            continue;
        };
        if let Some(t) = t {
            let lech = ghi_chu_lech(so, tab, &k, &ma, t)?;
            if !lech.is_empty() && !s(so.doc(tab, &k, "Ghi chú")?).contains(&format!("GCN {ma}:")) {
                let cu = s(so.doc(tab, &k, "Ghi chú")?);
                let moi = if cu.is_empty() { lech } else { format!("{cu}; {lech}") };
                so.ghi(tab, &k, "Ghi chú", &O::Chu(moi))?;
                kq.ghi_chu.push(k.clone());
                sua = true;
            }
        }
        let da_thu = s(so.doc(tab, &k, cot_da_thu)?);
        let mut ma_so = s(so.doc(tab, &k, cot_ma)?);
        if da_thu == "Không áp dụng" {
            kq.khong_ap_dung.push(k.clone());
        } else if da_thu.is_empty() || da_thu == "Chưa" {
            so.ghi(tab, &k, cot_da_thu, &O::chu(cot_da_thu))?;
            kq.danh_dau.push(k.clone());
            sua = true;
        } else {
            kq.da_co.push(k.clone());
        }
        if !ma.is_empty() && ma_so.is_empty() {
            so.ghi(tab, &k, cot_ma, &O::chu(&ma))?;
            ma_so.clone_from(&ma);
            sua = true;
        } else if !ma.is_empty() && ma_so != ma {
            kq.xung_dot.push((k.clone(), ma_so.clone(), ma.clone()));
        }
        if !ma.is_empty() && ma_so == ma && !phien.is_empty() && s(so.doc(tab, &k, cot_phien)?) != phien {
            so.ghi(tab, &k, cot_phien, &O::chu(&phien))?;
            sua = true;
        }
        if !ma.is_empty() && ma_so == ma {
            for (c, v) in o_tep(ts.loai_ddk, tep_k.lay(&k).copied()) {
                if so.co_cot(tab, c) {
                    let cu = s(so.doc(tab, &k, c)?);
                    let trong = cu.is_empty() || (c == DA_THU_CCCD && cu == "Chưa");
                    if trong {
                        so.ghi(tab, &k, c, &O::Chu(v))?;
                        sua = true;
                    }
                }
            }
        }
    }
    Ok((kq, sua))
}

/// Các dòng của một sheet sổ máy chủ: [(Mã tờ-thửa, [(cột, giá trị)])].
pub type DongSheet = Vec<(String, Vec<(String, O)>)>;
/// Sổ của máy chủ: [(sheet, các dòng)] (`theo_doi.doc_so`).
pub type TheoTab = [(String, DongSheet)];
/// Ô đổi của một sheet: [(Mã tờ-thửa, [(cột, chữ mới)])].
pub type ODoi = Vec<(String, Vec<(String, String)>)>;

/// Sổ ở dạng dòng trong bộ nhớ (`SoDong`): `goc` {sheet: {Mã tờ-thửa: {cột: giá trị}}} không bị sửa; kết quả ở `doi` (ô đổi của dòng
/// đã có) và `moi` (thửa thêm vào HỒ SƠ OCR), giá trị dạng chữ như đọc lại từ file (`chuan_so`).
#[derive(Debug, Clone, PartialEq, Default)]
pub struct SoDong {
    pub goc: [Tu<Tu<O>>; 2],
    pub doi: [Tu<Tu<O>>; 2],
    pub moi: Tu<Tu<O>>,
}

fn so_tab(tab: &str) -> Kq<usize> {
    CAC_SHEET_THUA
        .iter()
        .position(|t| *t == tab)
        .ok_or_else(|| Loi::KeyError(tab.to_string()))
}

impl SoDong {
    /// `SoDong(theo_tab)`: theo_tab = [(sheet, [(Mã tờ-thửa, [(cột, giá trị)])])]; sheet ngoài THEO DÕI / HỒ SƠ OCR bị bỏ.
    pub fn new(theo_tab: &TheoTab) -> SoDong {
        SoDong::tu(theo_tab.to_vec())
    }

    /// Như [`SoDong::new`] nhưng nhận luôn dữ liệu (không chép) — máy chủ dựng từ dòng CSDL.
    pub fn tu(theo_tab: Vec<(String, DongSheet)>) -> SoDong {
        let mut so = SoDong::default();
        // theo_tab.get(t): dict nên sheet trùng tên thì lần cuối thắng
        let mut cuoi: [Option<DongSheet>; 2] = [None, None];
        for (ten, dong) in theo_tab {
            if let Some(i) = CAC_SHEET_THUA.iter().position(|t| *t == ten)
                && let Some(c) = cuoi.get_mut(i)
            {
                *c = Some(dong);
            }
        }
        for (g, dong) in so.goc.iter_mut().zip(cuoi) {
            let dong = dong.unwrap_or_default();
            let mut t = Tu::with_capacity(dong.len());
            for (k, d) in dong {
                t.dat(chuan_so(&O::Chu(k)), d.into_iter().collect());
            }
            *g = t;
        }
        so
    }

    /// Ô đã đổi để đưa vào CSDL như `theo_doi.ap_so`: [(sheet, [(Mã tờ-thửa, [(cột, chữ mới)])])] chỉ ô khác giá trị lúc đọc, và các
    /// dòng thêm vào HỒ SƠ OCR theo thứ tự thêm.
    pub fn o_doi(&self) -> (Vec<(&'static str, ODoi)>, Vec<&Tu<O>>) {
        let mut ra = Vec::new();
        for (i, tab) in CAC_SHEET_THUA.iter().enumerate() {
            let (Some(doi), Some(goc)) = (self.doi.get(i), self.goc.get(i)) else {
                continue;
            };
            let mut ds = Vec::new();
            for (khoa, o) in doi.iter() {
                let cu = goc.lay(khoa);
                let khac: Vec<(String, String)> = o
                    .iter()
                    .map(|(c, v)| (c, v.str_py()))
                    .filter(|(c, v)| {
                        !matches!(cu.and_then(|d| d.lay(c)), Some(O::Chu(x)) if x == v) && !(v.is_empty() && cu.is_some_and(|d| !d.co(c)))
                    })
                    .map(|(c, v)| (c.clone(), v))
                    .collect();
                if !khac.is_empty() {
                    ds.push((khoa.clone(), khac));
                }
            }
            ra.push((*tab, ds));
        }
        (ra, self.moi.iter().map(|x| x.1).collect())
    }
}

impl SoDanhDau for SoDong {
    fn tab_cua(&self, k: &str) -> Option<&'static str> {
        for (i, t) in CAC_SHEET_THUA.iter().enumerate() {
            if self.goc.get(i).is_some_and(|g| g.co(k)) {
                return Some(t);
            }
        }
        self.moi.co(k).then_some(OCR_SHEET)
    }

    fn cac_khoa(&self) -> Vec<String> {
        self.goc[0].keys().cloned().collect()
    }

    fn cac_gia_tri(&self, cot: &str) -> Vec<O> {
        self.goc[0].iter().map(|(_, d)| d.lay(cot).cloned().unwrap_or(O::Trong)).collect()
    }

    fn co_cot(&self, _tab: &str, cot: &str) -> bool {
        ALL_COLUMNS.contains(&cot)
    }

    fn doc(&self, tab: &str, k: &str, cot: &str) -> Kq<&O> {
        let i = so_tab(tab)?;
        if let Some(d) = self.goc.get(i).and_then(|g| g.lay(k)) {
            if let Some(v) = self.doi.get(i).and_then(|x| x.lay(k)).and_then(|o| o.lay(cot)) {
                return Ok(v);
            }
            return Ok(d.lay(cot).unwrap_or(&TRONG));
        }
        match self.moi.lay(k) {
            Some(d) => Ok(d.lay(cot).unwrap_or(&TRONG)),
            None => Err(Loi::KeyError(k.to_string())),
        }
    }

    fn ghi(&mut self, tab: &str, k: &str, cot: &str, v: &O) -> Kq<()> {
        let i = so_tab(tab)?;
        let v = O::Chu(chuan_so(v));
        if self.goc.get(i).is_some_and(|g| g.co(k)) {
            if let Some(d) = self.doi.get_mut(i) {
                d.sua(k, Tu::new, |o| o.dat(cot.to_string(), v));
            }
            return Ok(());
        }
        match self.moi.lay_mut(k) {
            Some(d) => {
                d.dat(cot.to_string(), v);
                Ok(())
            }
            None => Err(Loi::KeyError(k.to_string())),
        }
    }

    fn them(&mut self, k: &str, gia_tri: &Tu<O>) -> Kq<()> {
        let d: Tu<O> = gia_tri
            .iter()
            .filter(|(_, v)| !v.trong_hoac_rong())
            .map(|(c, v)| (c.clone(), O::Chu(chuan_so(v))))
            .collect();
        self.moi.dat(k.to_string(), d);
        Ok(())
    }
}
