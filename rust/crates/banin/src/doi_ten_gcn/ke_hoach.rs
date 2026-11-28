//! Kế hoạch đổi tên và nhật ký đọc mã từ bộ nhớ (`doi_ten_gcn._de_xuat`, `tien_to_le`, `ke_hoach` = `_dong_nen` + `tinh_lai` +
//! `_xu_ly_trung`, `thu_tu_bang`, `nhat_ky_doc`, `dong_doc`, `tom_tat_nhat_ky_doc`, `ten_trong_trung`) — cùng quy tắc, cùng chữ, cùng
//! thứ tự khóa với bản Python.

use std::collections::{HashMap, HashSet};
use std::fs;
use std::path::Path;
use std::sync::LazyLock;

use cau_hinh::json::{J, Tu};
use loi::py;
use regex::Regex;

use super::kho::{self, lay};
use crate::nhuong::{Kq, nhuong};

pub const TIEN_TO_PHO_BIEN: usize = 3;
pub const THU_MUC_TRUNG: &str = "_trung";
pub const THU_MUC_GOC: &str = "_goc";
/// Tình trạng được phép đổi tên
pub const DOI_DUOC: [&str; 4] = ["chac", "can_kiem", "sua_tay", "trung_chuyen"];

static MA_RE: LazyLock<Option<Regex>> = LazyLock::new(|| Regex::new(r"^([A-ZĐ]{1,2})\s*(\d{6}|\d{8})$").ok());

/// `TEN_LY_DO` (gồm `goi_y_ma.TEN_LY_DO`)
pub fn ten_ly_do(ly_do: &str) -> &'static str {
    match ly_do {
        "trang_noi_dung" | "khong_doc_duoc" => "Thấy bìa GCN nhưng không đọc được mã",
        "nhieu_ung_vien" => "Đọc ra nhiều mã khác nhau",
        "mot_phieu" => "Chỉ một lần đọc ra mã",
        "diem_thap" => "Chữ mờ, máy đọc không chắc",
        "sua_chu_so" => "Mã có chữ bị đoán thành số (O→0…)",
        "tien_to_1_chu" => "Mã chỉ có một chữ cái đầu — kiểm lại",
        "bien_the_loi" => "Một phần ảnh không đọc được",
        "trung_ngay" => "Trùng mã với hồ sơ khác trong ngày",
        "khong_rapidocr" => "Máy chủ không có RapidOCR",
        "bia_doi" => "Trang bìa GCN vừa được thay — mã đọc từ bìa cũ",
        "khong_thay_bia" => "Không thấy bìa GCN ở trang nào của file",
        "pdf_loi" => "Không mở được file PDF",
        "mot_trang" => "GCN này chỉ thấy trang bìa, không thấy trang mặt trong liền sau — kiểm lại",
        "nhieu_trang" => "GCN này có hơn 2 trang — kiểm lại các trang",
        "llm_khac" => "Model OCR đọc khác",
        "tien_to_le" => "Chữ đầu mã chỉ gặp một lần trong thư mục — kiểm lại",
        _ => "",
    }
}

/// `TEN_TINH_TRANG` không cần ở đây; `THU_TU_BANG`
fn thu_tu_bang_cua(tt: &str) -> u8 {
    match tt {
        "ma_sai" | "trung" => 0,
        "khong_ma" | "can_kiem" => 1,
        "sua_tay" | "trung_chuyen" => 2,
        "chac" => 3,
        "chua_doc" => 4,
        "da_tach" | "da_dung" => 5,
        _ => 9,
    }
}

/// `chuan_ma`: 'ci540241' → 'CI 540241'; sai dạng → ''.
pub fn chuan_ma(s: &str) -> String {
    let t = loi::chu::nfc(s).to_uppercase();
    let Some(re) = MA_RE.as_ref() else {
        return String::new();
    };
    re.captures(&t)
        .and_then(|m| Some(format!("{} {}", m.get(1)?.as_str(), m.get(2)?.as_str())))
        .unwrap_or_default()
}

/// `ten_theo_ma`
pub fn ten_theo_ma(ma: &str, gcn: bool) -> String {
    ma.replace(' ', "") + if gcn { "-GCN.pdf" } else { ".pdf" }
}

/// `str(muc.get(k) or '')` cho khóa chuỗi (đã kiểm kiểu lúc đọc bộ nhớ).
pub fn chu_hoac(m: &J, k: &str) -> String {
    match lay(m, k) {
        J::Chu(s) => s.clone(),
        v if v.co() => v.str(),
        _ => String::new(),
    }
}

/// `m.split()[0]`
fn tien_to(ma: &str) -> &str {
    py::cac_tu(ma).next().unwrap_or("")
}

/// `tien_to_le`: tên có chữ đầu mã chỉ gặp một lần khi có chữ đầu khác gặp ≥ TIEN_TO_PHO_BIEN lần.
fn tien_to_le(cac_ma: &[(String, String)]) -> HashSet<String> {
    let mut dem: HashMap<&str, usize> = HashMap::new();
    for (_, m) in cac_ma.iter().filter(|(_, m)| !m.is_empty()) {
        *dem.entry(tien_to(m)).or_default() += 1;
    }
    if dem.values().max().is_none_or(|n| *n < TIEN_TO_PHO_BIEN) {
        return HashSet::new();
    }
    cac_ma
        .iter()
        .filter(|(_, m)| !m.is_empty() && dem.get(tien_to(m)) == Some(&1))
        .map(|(t, _)| t.clone())
        .collect()
}

/// Đề xuất của một khóa dòng: (mã, cần kiểm, lý do, mô tả máy đọc).
#[derive(Clone)]
pub struct DeXuat {
    pub ma: String,
    pub kiem: bool,
    pub ly_do: String,
    pub mo_ta: String,
}

/// `_de_xuat(kho)` — mọi mục của bộ nhớ (cả file không còn trong thư mục), theo thứ tự `_don_vi`.
pub fn de_xuat(kho: &Tu) -> HashMap<String, DeXuat> {
    let mut ra: Vec<(String, DeXuat, bool)> = Vec::new();
    for (ten, m) in kho::don_vi(kho) {
        let ma = chu_hoac(m, "ma");
        let mut kiem = lay(m, "can_kiem").co();
        let mut ly_do = chu_hoac(m, "ly_do");
        let llm = lay(m, "llm");
        let p = match lay(m, "phieu") {
            J::Tu(t) => t.lay(&ma).filter(|x| x.co()).cloned().unwrap_or(J::Rong),
            _ => J::Rong,
        };
        let so = |k: &str| p.lay(k).map_or_else(|| "0".to_string(), J::str);
        let mut mo_ta = if ma.is_empty() {
            "RapidOCR: không ra mã".to_string()
        } else {
            format!("RapidOCR: {ma} ({} phiếu, điểm {})", so("phieu"), so("diem"))
        };
        if !ma.is_empty() && llm.co() {
            mo_ta += &format!(" · LLM: {}", llm.str());
            (kiem, ly_do) = if llm.chu() == Some(ma.as_str()) {
                (false, String::new())
            } else {
                (true, "llm_khac".into())
            };
        }
        let chot = lay(m, "chot");
        let dx = if chot.co() {
            (
                DeXuat {
                    ma: chot.str(),
                    kiem: false,
                    ly_do: String::new(),
                    mo_ta,
                },
                true,
            )
        } else {
            let co_llm = !ma.is_empty() && llm.co();
            (DeXuat { ma, kiem, ly_do, mo_ta }, co_llm)
        };
        match ra.iter_mut().find(|x| x.0 == ten) {
            Some(x) => (x.1, x.2) = dx,
            None => ra.push((ten, dx.0, dx.1)),
        }
    }
    let cac: Vec<(String, String)> = ra.iter().map(|(t, d, _)| (t.clone(), d.ma.clone())).collect();
    let le = tien_to_le(&cac);
    for (t, d, khoa) in &mut ra {
        if le.contains(t.as_str()) && !d.kiem && !*khoa {
            d.kiem = true;
            d.ly_do = "tien_to_le".into();
        }
    }
    ra.into_iter().map(|(t, d, _)| (t, d)).collect()
}

/// `_ghi_chu(ly_do, muc)`
fn ghi_chu(ly_do: &str, m: &J) -> String {
    let mut s = ten_ly_do(ly_do).to_string();
    if ly_do == "llm_khac" {
        s += &format!(": {}", lay(m, "llm").str());
    }
    s
}

/// `_khoang_trang`
pub fn khoang_trang(cac: &[J]) -> String {
    match cac {
        [] => String::new(),
        [x] => x.str(),
        [x, .., y] => format!("{}–{}", x.str(), y.str()),
    }
}

/// Một dòng kế hoạch (khóa NEN + phần tinh_lai thêm).
#[derive(Clone, Debug)]
pub struct Dong {
    pub ten: String,
    pub khoa: String,
    pub tach: bool,
    pub cac_trang: Vec<J>,
    pub anh: String,
    pub may_doc: String,
    pub ma_may: String,
    pub da_doc: bool,
    pub da_tach: String,
    pub kiem: bool,
    pub ghi_chu_may: String,
    pub trang: String,
    pub ma: String,
    pub ten_moi: String,
    pub tinh_trang: &'static str,
    pub ghi_chu: String,
    pub doi: bool,
    pub nguon: &'static str,
    chac: bool,
    pub giu: Option<String>,
}

impl Dong {
    /// Dòng kế hoạch như dict của bản Python (thứ tự khóa của `tinh_lai`).
    pub fn json(&self) -> J {
        let mut t = Tu::default();
        t.dat("ten", self.ten.as_str());
        t.dat("khoa", self.khoa.as_str());
        t.dat("tach", self.tach);
        t.dat("cac_trang", J::Ds(self.cac_trang.clone()));
        t.dat("anh", self.anh.as_str());
        t.dat("may_doc", self.may_doc.as_str());
        t.dat("ma_may", self.ma_may.as_str());
        t.dat("da_doc", self.da_doc);
        t.dat("da_tach", self.da_tach.as_str());
        t.dat("kiem", self.kiem);
        t.dat("ghi_chu_may", self.ghi_chu_may.as_str());
        t.dat("trang", self.trang.as_str());
        t.dat("ma", self.ma.as_str());
        t.dat("ten_moi", self.ten_moi.as_str());
        t.dat("tinh_trang", self.tinh_trang);
        t.dat("ghi_chu", self.ghi_chu.as_str());
        t.dat("doi", self.doi);
        t.dat("nguon", self.nguon);
        if let Some(g) = &self.giu {
            t.dat("giu", g.as_str());
        }
        J::Tu(t)
    }

    /// `nhan_dong`
    pub fn nhan(&self) -> String {
        if self.tach {
            format!("{} (trang {})", self.ten, self.trang)
        } else {
            self.ten.clone()
        }
    }
}

/// `_dong_nen(thu_muc, kho)`
fn dong_nen(cac_pdf: &[std::path::PathBuf], kho: &Tu) -> Kq<Vec<Dong>> {
    let dx = de_xuat(kho);
    let mut nen = Vec::new();
    let mut mot = |ten: &str, khoa: String, muc: Option<&J>, tach: bool| -> Kq<()> {
        let mut d = Dong {
            ten: ten.to_string(),
            khoa: khoa.clone(),
            tach,
            cac_trang: Vec::new(),
            anh: String::new(),
            may_doc: String::new(),
            ma_may: String::new(),
            da_doc: muc.is_some(),
            da_tach: String::new(),
            kiem: false,
            ghi_chu_may: String::new(),
            trang: String::new(),
            ma: String::new(),
            ten_moi: String::new(),
            tinh_trang: "chua_doc",
            ghi_chu: String::new(),
            doi: false,
            nguon: "Máy đọc",
            chac: false,
            giu: None,
        };
        if let Some(m) = muc {
            d.cac_trang = match lay(m, "cac_trang") {
                J::Ds(x) if !x.is_empty() => x.clone(),
                _ => match lay(m, "trang") {
                    t if tach && t.co() => vec![t.clone()],
                    _ => Vec::new(),
                },
            };
            d.anh = chu_hoac(m, "anh");
            if lay(m, "da_tach").co() {
                d.da_tach = chu_hoac(m, "da_tach");
                d.ma_may = if lay(m, "chot").co() {
                    chu_hoac(m, "chot")
                } else {
                    chu_hoac(m, "ma")
                };
            } else {
                let Some(x) = dx.get(&khoa) else {
                    return nhuong("khóa dòng không có trong bộ nhớ");
                };
                d.ma_may.clone_from(&x.ma);
                d.kiem = x.kiem;
                d.may_doc.clone_from(&x.mo_ta);
                d.ghi_chu_may = if d.kiem { ghi_chu(&x.ly_do, m) } else { String::new() };
            }
        }
        nen.push(d);
        Ok(())
    };
    for p in cac_pdf {
        let ten = kho::ten_cua(p)?;
        let muc = kho.lay(&ten).filter(|m| kho::con_dung(p, Some(m)));
        match muc.map(|m| lay(m, "gcn")) {
            Some(J::Ds(ds)) if !ds.is_empty() => {
                for (k, g) in ds.iter().enumerate() {
                    mot(&ten, format!("{ten}|{k}"), Some(g), true)?;
                }
            }
            _ => mot(&ten, ten.clone(), muc, false)?,
        }
    }
    Ok(nen)
}

/// `ten_trong_trung`: tên (chữ thường) các mục trong thư mục con `_trung`.
pub fn ten_trong_trung(thu_muc: &Path) -> Kq<Vec<String>> {
    let d = thu_muc.join(THU_MUC_TRUNG);
    if !d.is_dir() {
        return Ok(Vec::new());
    }
    let Ok(rd) = fs::read_dir(&d) else {
        return nhuong("không đọc được thư mục _trung");
    };
    let mut ra = Vec::new();
    for e in rd {
        let Ok(e) = e else {
            return nhuong("không đọc được thư mục _trung");
        };
        let t = kho::ten_cua(&e.path())?.to_lowercase();
        if !ra.contains(&t) {
            ra.push(t);
        }
    }
    ra.sort();
    Ok(ra)
}

/// Ô sửa của người dùng cho một khóa dòng (sau `sua_sach`).
#[derive(Default, Clone)]
pub struct Sua {
    pub ma: Option<String>,
    pub doi: Option<bool>,
}

/// `ke_hoach(thu_muc, kho, sua, gcn)`
pub fn ke_hoach(thu_muc: &Path, cac_pdf: &[std::path::PathBuf], kho: &Tu, sua: &HashMap<String, Sua>, gcn: bool) -> Kq<Vec<Dong>> {
    let nen = dong_nen(cac_pdf, kho)?;
    let trung = ten_trong_trung(thu_muc)?;
    Ok(tinh_lai(nen, sua, gcn, trung))
}

/// `tinh_lai(nen, sua, gcn, trung_da_co)`
fn tinh_lai(nen: Vec<Dong>, sua: &HashMap<String, Sua>, gcn: bool, trung_da_co: Vec<String>) -> Vec<Dong> {
    let mut dong = Vec::new();
    for mut d in nen {
        d.trang = khoang_trang(&d.cac_trang);
        if !d.da_doc {
            dong.push(d);
            continue;
        }
        let ma = d.ma_may.clone();
        if !d.da_tach.is_empty() {
            d.ma = ma;
            d.tinh_trang = "da_tach";
            d.ghi_chu = format!("Đã tách thành {}", d.da_tach);
            dong.push(d);
            continue;
        }
        d.ma.clone_from(&ma);
        d.tinh_trang = if ma.is_empty() {
            "khong_ma"
        } else if d.kiem {
            "can_kiem"
        } else {
            "chac"
        };
        d.ghi_chu.clone_from(&d.ghi_chu_may);
        let tick_san = !ma.is_empty() && !d.kiem && (d.tach || ten_theo_ma(&ma, gcn) != d.ten);
        let s = sua.get(&d.khoa).cloned().unwrap_or_default();
        let go = s.ma.as_deref().map_or_else(|| ma.clone(), loi::chu::nfc);
        let da_sua = go.replace(' ', "").to_uppercase() != ma.replace(' ', "");
        if da_sua {
            let c = chuan_ma(&go);
            d.nguon = "Sửa tay";
            d.tinh_trang = if !c.is_empty() {
                "sua_tay"
            } else if !go.is_empty() {
                "ma_sai"
            } else {
                "khong_ma"
            };
            d.ghi_chu = if !c.is_empty() || go.is_empty() {
                String::new()
            } else {
                "Mã gồm 1–2 chữ cái rồi 6 hoặc 8 chữ số, ví dụ CI 540241".into()
            };
            d.ma = c;
        }
        d.doi = if da_sua && !tick_san { true } else { s.doi.unwrap_or(tick_san) };
        d.chac = matches!(d.tinh_trang, "chac" | "sua_tay") || (d.tinh_trang == "can_kiem" && d.doi);
        if !d.ma.is_empty() {
            d.ten_moi = ten_theo_ma(&d.ma, gcn);
            if !d.tach && d.ten_moi == d.ten {
                d.tinh_trang = "da_dung";
                d.ghi_chu = String::new();
            }
        }
        dong.push(d);
    }
    let mut da_co: HashSet<String> = trung_da_co.into_iter().collect();
    xu_ly_trung(&mut da_co, &mut dong);
    for d in &mut dong {
        if !DOI_DUOC.contains(&d.tinh_trang) {
            d.doi = false;
        }
    }
    dong
}

/// `Path(ten).stem`
fn stem(ten: &str) -> String {
    match ten.rfind('.') {
        Some(i) if i > 0 => ten[..i].to_string(),
        _ => ten.to_string(),
    }
}

/// `_xu_ly_trung(da_co, dong)` — chỉ số thay cho tham chiếu dict.
fn xu_ly_trung(da_co: &mut HashSet<String>, dong: &mut [Dong]) {
    let mut nhom: Vec<(String, Vec<usize>)> = Vec::new();
    for (i, d) in dong.iter().enumerate() {
        if !d.ten_moi.is_empty() && d.tinh_trang != "da_tach" {
            let k = d.ten_moi.to_lowercase();
            match nhom.iter_mut().find(|x| x.0 == k) {
                Some(x) => x.1.push(i),
                None => nhom.push((k, vec![i])),
            }
        }
    }
    // tên (thường) → dòng mang tên đó; file gộp: một dict rỗng không nằm trong nhóm nào (None ở đây)
    let mut theo_ten: HashMap<String, Option<usize>> = HashMap::new();
    for (i, d) in dong.iter().enumerate() {
        theo_ten.insert(d.ten.to_lowercase(), (!d.tach).then_some(i));
    }
    for (moi, ds) in nhom {
        let chu = theo_ten.get(&moi).copied();
        if let Some(c) = chu
            && c.is_none_or(|c| !ds.contains(&c))
        {
            for &i in &ds {
                dong[i].tinh_trang = "trung";
                dong[i].ghi_chu = format!("Thư mục đã có file {}", dong[i].ten_moi);
            }
            continue;
        }
        if ds.len() == 1 {
            continue;
        }
        let chu = chu.flatten();
        let giu = chu.unwrap_or(ds[0]);
        if ds.iter().any(|&i| dong[i].tach) || !ds.iter().all(|&i| dong[i].chac) || (Some(giu) != chu && !dong[giu].doi) {
            let nhan: Vec<String> = ds.iter().map(|&i| dong[i].nhan()).collect();
            for (j, &i) in ds.iter().enumerate() {
                if dong[i].tinh_trang != "da_dung" {
                    let khac: Vec<&str> = nhan.iter().enumerate().filter(|(k, _)| *k != j).map(|(_, s)| s.as_str()).collect();
                    dong[i].tinh_trang = "trung";
                    dong[i].ghi_chu = format!("Cùng mã với {}", khac.join(", "));
                }
            }
            continue;
        }
        let (goc_ten, giu_ten, giu_moi) = (stem(&dong[giu].ten_moi), dong[giu].ten.clone(), dong[giu].ten_moi.clone());
        let mut so = 2;
        for &i in &ds {
            if i == giu {
                continue;
            }
            let mut ten = format!("{goc_ten} ({so}).pdf");
            while da_co.contains(&ten.to_lowercase()) {
                so += 1;
                ten = format!("{goc_ten} ({so}).pdf");
            }
            da_co.insert(ten.to_lowercase());
            let d = &mut dong[i];
            d.tinh_trang = "trung_chuyen";
            d.ten_moi = format!("{THU_MUC_TRUNG}/{ten}");
            d.giu = Some(giu_moi.clone());
            d.ghi_chu = format!("Cùng mã với {giu_ten} — chuyển vào {THU_MUC_TRUNG}");
        }
    }
}

/// `thu_tu_bang(kh)`
pub fn thu_tu_bang(kh: &[Dong]) -> J {
    let mut ds: Vec<&Dong> = kh.iter().collect();
    ds.sort_by_key(|d| thu_tu_bang_cua(d.tinh_trang));
    J::Ds(ds.into_iter().map(|d| J::from(d.khoa.as_str())).collect())
}

// ---------------------------------------------------------------- nhật ký đọc mã

/// `round(x, 1)` của Python: số nguyên giữ nguyên kiểu.
fn tron_1(x: &J) -> J {
    match x {
        J::Thuc(f) => J::Thuc(py::lam_tron(*f, 1)),
        v => v.clone(),
    }
}

/// `a + b` cho số của bộ nhớ.
fn cong(a: &J, b: &J) -> J {
    match (a, b) {
        (J::Nguyen(x), J::Nguyen(y)) => x.checked_add(*y).map_or(J::Thuc(*x as f64 + *y as f64), J::Nguyen),
        (x, y) => J::Thuc(so(x) + so(y)),
    }
}

/// Số thực của một ô số (None / khác → 0).
pub fn so(x: &J) -> f64 {
    match x {
        J::Nguyen(n) => *n as f64,
        J::Thuc(f) => *f,
        J::Dung(b) => f64::from(u8::from(*b)),
        _ => 0.0,
    }
}

/// `dong_doc(ten, muc, ket_qua)` (nhánh mục một GCN — nhật ký từ bộ nhớ luôn đưa từng GCN).
fn dong_doc(ten: &str, m: &J, ket_qua: String) -> J {
    let ma = chu_hoac(m, "ma");
    let p = match lay(m, "phieu") {
        J::Tu(t) => t.lay(&ma).filter(|x| x.co()).cloned().unwrap_or(J::Rong),
        _ => J::Rong,
    };
    let gp = |k: &str| {
        if ma.is_empty() {
            J::Rong
        } else {
            p.lay(k).cloned().unwrap_or(J::Rong)
        }
    };
    let trang = match lay(m, "cac_trang") {
        J::Ds(d) if d.len() > 1 => J::Chu(khoang_trang(d)),
        _ => lay(m, "trang").clone(),
    };
    let giay = lay(m, "giay");
    let giay = if matches!(giay, J::Rong) {
        J::Rong
    } else {
        let llm = lay(m, "giay_llm");
        tron_1(&cong(giay, if llm.co() { llm } else { &J::Nguyen(0) }))
    };
    let mut t = Tu::default();
    t.dat("Tên file", ten);
    t.dat("Mã máy đọc", ma.as_str());
    t.dat("Kết quả", ket_qua);
    t.dat("Phiếu", gp("phieu"));
    t.dat("Điểm", gp("diem"));
    t.dat("Trang", trang);
    t.dat("Model OCR đọc", chu_hoac(m, "llm"));
    t.dat("Giây", giay);
    t.dat("Đọc lúc", chu_hoac(m, "luc"));
    J::Tu(t)
}

/// Tóm tắt của `nhat_ky_doc`.
#[derive(Default, Debug)]
pub struct TomTat {
    pub tep: usize,
    pub da_doc: usize,
    pub ra_ma: usize,
    pub khong_ma: usize,
    pub chac: usize,
    pub can_kiem: usize,
    pub giay: f64,
    pub co_giay: usize,
    pub trang: i64,
    pub giay_trang: f64,
}

/// `nhat_ky_doc(thu_muc, kho)` → (tóm tắt, dòng từng file).
pub fn nhat_ky_doc(cac_pdf: &[std::path::PathBuf], kho: &Tu) -> Kq<(TomTat, Vec<J>)> {
    let de = de_xuat(kho);
    let mut tt = TomTat::default();
    let mut dong = Vec::new();
    for p in cac_pdf {
        tt.tep += 1;
        let ten = kho::ten_cua(p)?;
        let Some(m) = kho.lay(&ten).filter(|m| kho::con_dung(p, Some(m))) else {
            continue;
        };
        tt.da_doc += 1;
        let giay = lay(m, "giay");
        if !matches!(giay, J::Rong) {
            let g = match m.lay("giay_thuc") {
                Some(x) => so(x),
                None => so(giay) + so(lay(m, "giay_llm")),
            };
            tt.co_giay += 1;
            tt.giay += g;
            if let J::Nguyen(n) = lay(m, "so_trang")
                && *n != 0
            {
                tt.trang += n;
                tt.giay_trang += g;
            }
        }
        let (cac, nhieu): (Vec<&J>, bool) = match lay(m, "gcn") {
            J::Ds(d) if !d.is_empty() => (d.iter().collect(), true),
            _ => (vec![m], false),
        };
        for (k, g) in cac.into_iter().enumerate() {
            let khoa = if nhieu { format!("{ten}|{k}") } else { ten.clone() };
            let Some(x) = de.get(&khoa) else {
                return nhuong("khóa dòng không có trong bộ nhớ");
            };
            if lay(g, "ma").co() {
                tt.ra_ma += 1;
            } else {
                tt.khong_ma += 1;
            }
            if !x.ma.is_empty() {
                if x.kiem && !lay(g, "da_tach").co() {
                    tt.can_kiem += 1;
                } else {
                    tt.chac += 1;
                }
            }
            let ket_qua = if lay(g, "da_tach").co() {
                format!("Đã tách thành {}", lay(g, "da_tach").str())
            } else if lay(g, "chot").co() {
                format!("Đã đổi tên theo mã {}", lay(g, "chot").str())
            } else if !x.ma.is_empty() {
                if x.kiem {
                    format!("Cần kiểm: {}", ghi_chu(&x.ly_do, g))
                } else {
                    "Chắc".to_string()
                }
            } else {
                let ly = chu_hoac(g, "ly_do");
                if lay(g, "ly_do").co() {
                    format!("Chưa có mã: {}", ghi_chu(&ly, g))
                } else {
                    "Chưa có mã".to_string()
                }
            };
            let muc = if nhieu {
                let mut c = g.tu().cloned().unwrap_or_default();
                c.dat("giay", if k > 0 { J::Rong } else { lay(m, "giay").clone() });
                c.dat("luc", lay(m, "luc").clone());
                J::Tu(c)
            } else {
                g.clone()
            };
            dong.push(dong_doc(&ten, &muc, ket_qua));
        }
    }
    Ok((tt, dong))
}

/// `_so`: 1.5 → '1,5'; 2.0 → '2'
pub fn so_vn(x: f64) -> String {
    let s = format!("{x:.1}").replace('.', ",");
    s.strip_suffix(",0").map_or_else(|| s.clone(), str::to_string)
}

/// `_nghin`: 1078 → '1.078'
pub fn nghin(n: i64) -> String {
    let s = n.unsigned_abs().to_string();
    let mut ra = String::new();
    for (i, c) in s.chars().enumerate() {
        if i > 0 && (s.len() - i).is_multiple_of(3) {
            ra.push('.');
        }
        ra.push(c);
    }
    if n < 0 { format!("-{ra}") } else { ra }
}

/// `thoi_gian`
fn thoi_gian(giay: f64) -> String {
    let g = giay.round_ties_even() as i64;
    if g < 60 {
        format!("{g} giây")
    } else if g < 3600 {
        format!("{} phút {} giây", g / 60, g % 60)
    } else {
        format!("{} giờ {} phút", g / 3600, g % 3600 / 60)
    }
}

/// `tom_tat_nhat_ky_doc(tt)`
pub fn tom_tat_nhat_ky_doc(tt: &TomTat) -> String {
    let mut phan = vec![
        format!("đã đọc **{}/{}** file", tt.da_doc, tt.tep),
        format!("ra mã **{}** (Chắc {}, Cần kiểm {})", tt.ra_ma, tt.chac, tt.can_kiem),
        format!("không ra mã **{}**", tt.khong_ma),
    ];
    if tt.co_giay > 0 {
        let tb = if tt.trang != 0 {
            format!("{} giây/trang ({} trang)", so_vn(tt.giay_trang / tt.trang as f64), nghin(tt.trang))
        } else {
            format!("{:.1}", tt.giay / tt.co_giay as f64).replace('.', ",") + " giây/file"
        };
        let mut c = format!("tổng **{}**, trung bình {tb}", thoi_gian(tt.giay));
        if tt.co_giay != tt.da_doc {
            c += &format!(" ({} file đọc trước đó chưa đo thời gian)", tt.da_doc - tt.co_giay);
        }
        phan.push(c);
    } else {
        phan.push("thời gian: các file này đọc trước khi có số đo".into());
    }
    format!("**Nhật ký đọc mã** — {}", phan.join(" · "))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn chuan_ma_nhu_python() {
        assert_eq!(chuan_ma("ci540241"), "CI 540241");
        assert_eq!(chuan_ma(" CI 540241 "), "CI 540241");
        assert_eq!(chuan_ma("aa00305474"), "AA 00305474");
        assert_eq!(chuan_ma("BĐ 123456"), "BĐ 123456");
        for sai in ["ABC 123456", "CI 54024", "CI 5402411", ""] {
            assert_eq!(chuan_ma(sai), "");
        }
        assert_eq!(ten_theo_ma("CI 540241", true), "CI540241-GCN.pdf");
    }

    #[test]
    fn so_va_thoi_gian() {
        assert_eq!(so_vn(1.5), "1,5");
        assert_eq!(so_vn(2.0), "2");
        assert_eq!(nghin(1078), "1.078");
        assert_eq!(nghin(999), "999");
        assert_eq!(thoi_gian(42.4), "42 giây");
        assert_eq!(thoi_gian(310.0), "5 phút 10 giây");
        assert_eq!(thoi_gian(3780.0), "1 giờ 3 phút");
    }
}
