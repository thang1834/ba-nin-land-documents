//! Số liệu lũy kế của từng thôn (gop_ho_so, _to_cua, loai_cua, khoang_quy_doi, to_don_quy_doi, so_lieu_thon, so_lieu_hien_tai).
//!
//! Nguồn dữ liệu (`NguonMay` đọc file dưới data/, `NguonCsdl` của máy chủ trung tâm) là trait [`Nguon`]: bản Rust chỉ tính.

use std::borrow::Cow;
use std::collections::{HashMap, HashSet};

use loi::chu::{chuan_tdp, nfc};
use loi::gia::{Tu, V};
use loi::ma::khoa_ma_ho_so;
use loi::quy_tac::la_dong_ddk;
use loi::thon::{Nhom, ThonCu, thon_cu_theo_thon_moi, thon_cua_thua, thon_theo_to};
use loi::to::{chuan_to, chuoi_day_to};
use loi::{Kq, Loi, py};

use crate::bang::GiaTri;
use crate::dien::lay;
use crate::{CauKhai, DA_KIEM, LOAI_BO, LOAI_DAT, LY_DO_CHUA_KHOP, khoa_tdp, khop_sheet_tdp};

/// Một thửa Bước 1 (`tien_do.dem_phan_loai` thua=): nhóm, thuộc sheet cần quy chủ, đã có chủ / đã quy chủ, tờ 3 cấp
#[derive(Debug, Clone, PartialEq)]
pub struct ThuaB1 {
    pub nhom: Option<String>,
    pub can: bool,
    pub quy: bool,
    pub to3: String,
}

/// Một thửa trên hồ sơ đã thu (kết quả gop_ho_so)
#[derive(Debug, Clone, PartialEq)]
pub struct HoSo {
    pub don: bool,
    /// Mã tờ-thửa BĐĐC; thiếu → ""
    pub ma: String,
    pub to: String,
    /// đơn vị của phiên OCR
    pub thon: String,
    pub loai: String,
    pub kiem: bool,
    pub ho_so: String,
}

/// (TDP của phiên Bước 1, [(Mã tờ-thửa, thửa)] theo thứ tự file)
pub type PhienB1 = (String, Vec<(String, ThuaB1)>);

/// Nguồn số liệu của `so_lieu_thon` (NguonMay / NguonCsdl). Lỗi `Loi::GiaTri` là ValueError của bản Python (cùng câu).
pub trait Nguon {
    /// Kết quả `doc_nhat_ky()` (quy chủ trên bản đồ), chỉ chuyển lại cho `thua_buoc1`
    type NhatKy;
    fn to_thon(&self) -> Kq<Nhom>;
    fn thon_cu(&self) -> Kq<ThonCu>;
    /// Bảng quy đổi tờ của địa bàn (dict "quy_doi_to"); nguồn không có hàm này → None
    fn quy_doi_to(&self) -> Kq<Option<V>> {
        Ok(None)
    }
    /// Khóa mã hồ sơ có trong sổ bàn giao; chưa có sổ / nguồn không có hàm này → None; sổ hỏng → `Loi::GiaTri`
    fn so_ban_giao(&self) -> Kq<Option<HashSet<String>>> {
        Ok(None)
    }
    fn doc_nhat_ky(&self) -> Kq<Self::NhatKy>;
    /// Mỗi TDP phiên Bước 1 mới nhất
    fn thua_buoc1(&self, nhat_ky: &Self::NhatKy) -> Kq<Vec<PhienB1>>;
    fn ho_so_ra_soat(&self) -> Kq<Vec<HoSo>>;
    fn danh_sach_thon(&self) -> Kq<Vec<String>>;
}

/// Số của một dòng loại đất: C–G, và H, I tự đếm (None khi chưa có sổ bàn giao)
#[derive(Debug, Clone, Copy, PartialEq, Default)]
pub struct SoLieuO {
    pub tong: i64,
    pub thu_gcn: i64,
    pub hoan_gcn: i64,
    pub thu_don: i64,
    pub hoan_don: i64,
    pub giao_gcn: Option<i64>,
    pub giao_don: Option<i64>,
}

impl SoLieuO {
    /// Số theo tên cột của COT_MAY
    pub fn may(&self, k: &str) -> i64 {
        match k {
            "tong" => self.tong,
            "thu_gcn" => self.thu_gcn,
            "hoan_gcn" => self.hoan_gcn,
            "thu_don" => self.thu_don,
            _ => self.hoan_don,
        }
    }

    pub fn giao(&self, j: usize) -> Option<i64> {
        if j == 0 { self.giao_gcn } else { self.giao_don }
    }
}

/// Số liệu của một thôn: {'tdp', 'thua', 'ho_so', 'loai': {mã loại: …}} — loai theo thứ tự LOAI_DAT
#[derive(Debug, Clone, PartialEq)]
pub struct SoLieuThon {
    pub tdp: String,
    pub thua: i64,
    pub ho_so: i64,
    pub loai: [SoLieuO; 7],
}

/// Thống kê cách tính Tổng phân khai (`thong_ke` của so_lieu_thon)
#[derive(Debug, Clone, PartialEq, Default)]
pub struct ThongKe {
    pub thua: i64,
    pub tinh: i64,
    pub chung: i64,
    pub chua_gan: i64,
    pub ngoai: i64,
    pub to_chua_gan: Vec<(String, i64)>,
    pub khong_thon: i64,
    /// theo thứ tự LY_DO_CHUA_KHOP
    pub ly_do_chua_khop: [i64; 4],
    pub don_quy_doi: i64,
}

/// Một dòng rà soát đã đọc: (mã phiên, thôn của phiên, {cột của COT_HO_SO: giá trị ô})
pub type DongRaSoat = (String, String, Vec<(String, GiaTri)>);

/// `gop_ho_so(cac_dong)`: thửa trên hồ sơ đã thu — mỗi (mã hồ sơ, tờ, thửa ghi trên giấy) một mục, cùng hồ sơ ở hai phiên tính một lần
pub fn gop_ho_so(cac_dong: &[DongRaSoat]) -> Kq<Vec<HoSo>> {
    type Khoa = (bool, String, String, String);
    let mut theo_phien: Vec<HoSo> = Vec::new();
    let mut vi_tri: HashMap<(String, Khoa), usize> = HashMap::new();
    let mut khoa_cua: Vec<Khoa> = Vec::new();
    for (phien, thon, r) in cac_dong {
        let o = |k: &str| lay(r, k).filter(|v| !v.la_rong()).map_or(String::new(), |v| nfc(&v.chu()));
        let tt = o("tt");
        if tt == LOAI_BO {
            continue;
        }
        let dong = Tu(vec![
            (Cow::Borrowed("C"), V::Chu(o("C"))),
            (Cow::Borrowed("_ma_ho_so"), V::Chu(o("ma"))),
        ]);
        let don = la_dong_ddk(&dong)?;
        let (t, u) = (chuan_to(&o("T")), chuan_to(&o("U")));
        let (to, thua) = if don {
            (t.clone(), u.clone())
        } else {
            (chuan_to(&o("V")), chuan_to(&o("W")))
        };
        let khoa: Khoa = (
            don,
            o("ma"),
            if t.is_empty() { to.clone() } else { t },
            if u.is_empty() { thua.clone() } else { u },
        );
        let i = *vi_tri.entry((phien.clone(), khoa.clone())).or_insert_with(|| {
            theo_phien.push(HoSo {
                don,
                ma: String::new(),
                to: String::new(),
                thon: thon.clone(),
                loai: String::new(),
                kiem: true,
                ho_so: o("ma"),
            });
            khoa_cua.push(khoa.clone());
            theo_phien.len() - 1
        });
        let Some(m) = theo_phien.get_mut(i) else { continue };
        if m.ma.is_empty() && !to.is_empty() && !thua.is_empty() {
            m.ma = format!("{to}_{thua}");
        }
        if m.to.is_empty() {
            m.to = to;
        }
        if m.loai.is_empty() {
            m.loai = o("Z");
        }
        m.kiem = m.kiem && tt == DA_KIEM;
    }
    let mut gop: Vec<HoSo> = Vec::new();
    let mut vt: HashMap<Khoa, usize> = HashMap::new();
    for (m, khoa) in theo_phien.into_iter().zip(khoa_cua) {
        match vt.get(&khoa).and_then(|&i| gop.get_mut(i)) {
            None => {
                vt.insert(khoa, gop.len());
                gop.push(m);
            }
            Some(g) => {
                g.kiem = g.kiem || m.kiem;
                for (a, b) in [(&mut g.ma, m.ma), (&mut g.to, m.to), (&mut g.loai, m.loai)] {
                    if a.is_empty() {
                        *a = b;
                    }
                }
            }
        }
    }
    Ok(gop)
}

/// `_to_cua(ma)`: tờ của một Mã tờ-thửa
pub fn to_cua(ma: &str) -> String {
    chuan_to(ma.split_once('_').map_or(ma, |x| x.0))
}

/// `loai_cua(b)`: mã loại đất (LOAI_DAT) của một thửa Bước 1
pub fn loai_cua(b: &ThuaB1) -> &'static str {
    match b.nhom.as_deref() {
        Some("Đất ở") => {
            if b.can {
                "o_khong"
            } else {
                "o_co"
            }
        }
        Some("Đất nông nghiệp") => {
            if b.can {
                "nn_khong"
            } else {
                "nn_co"
            }
        }
        _ => {
            if b.quy {
                "khac_co"
            } else {
                "khac_khong"
            }
        }
    }
}

/// `int(t)` với `t.isdigit()`: chữ số mũ / khoanh ("²") → ValueError cùng câu Python; quá 18 chữ số → nhường
pub(crate) fn int_chu_so(t: &str) -> Kq<i64> {
    if let Some(n) = py::so_nguyen(t) {
        return Ok(n);
    }
    if t.chars().all(py::la_d) {
        return Err(Loi::KhongChac("số quá lớn"));
    }
    let r = py::repr_ds(&[t]);
    let r = r.get(1..r.len().saturating_sub(1)).unwrap_or("");
    Err(Loi::GiaTri(format!("invalid literal for int() with base 10: {r}")))
}

/// `int(v)` của Python với giá trị dict JSON; None = TypeError / ValueError
pub(crate) fn int_py(v: &V) -> Kq<Option<i64>> {
    Ok(match v {
        V::So(n) => Some(*n),
        V::Dung(b) => Some(i64::from(*b)),
        V::Thuc(f) if f.is_infinite() => return Err(Loi::KhongChac("int(inf) (OverflowError)")),
        V::Thuc(f) if f.is_nan() => None,
        V::Thuc(f) => {
            let t = f.trunc();
            if t.abs() >= 9.2e18 {
                return Err(Loi::KhongChac("số quá lớn"));
            }
            Some(t as i64)
        }
        V::Chu(s) => {
            let s = py::cat_so(s);
            let (am, than) = match s.strip_prefix('-') {
                Some(x) => (true, x),
                None => (false, s.strip_prefix('+').unwrap_or(s)),
            };
            let b = than.as_bytes();
            let gach_sai = |i: usize| i == 0 || i + 1 >= b.len() || b.get(i + 1) == Some(&b'_');
            if than.contains('_') && b.iter().enumerate().any(|(i, &x)| x == b'_' && gach_sai(i)) {
                return Ok(None);
            }
            let so: String = than.chars().filter(|&c| c != '_').collect();
            if so.is_empty() || !so.chars().all(py::la_d) {
                None
            } else {
                let n = py::so_nguyen(&so).ok_or(Loi::KhongChac("số quá lớn"))?;
                Some(if am { -n } else { n })
            }
        }
        _ => None,
    })
}

pub(crate) fn lay_v<'a>(v: &'a V, k: &str) -> Option<&'a V> {
    match v {
        V::Tu(t) => t.0.iter().find(|(x, _)| x == k).map(|(_, y)| y),
        _ => None,
    }
}

/// `bool(v)`
pub(crate) fn v_dung(v: &V) -> bool {
    match v {
        V::Rong => false,
        V::Dung(b) => *b,
        V::So(n) => *n != 0,
        V::Thuc(f) => *f != 0.0,
        V::Chu(s) => !s.is_empty(),
        V::Ds(x) | V::Bo(x) => !x.is_empty(),
        V::Tu(t) => !t.0.is_empty(),
        V::Ngay(_) => true,
        V::Chung(x) => v_dung(x),
    }
}

/// `(bang or {}).get(k) or []` khi là danh sách; bảng không phải dict / mục không phải danh sách → nhường
pub(crate) fn ds_cua<'a>(bang: Option<&'a V>, k: &str) -> Kq<&'a [V]> {
    let bang = bang.filter(|b| v_dung(b));
    if bang.is_some_and(|b| !matches!(b, V::Tu(_))) {
        return Err(Loi::KhongChac("bảng quy đổi không phải dict"));
    }
    match bang.and_then(|b| lay_v(b, k)).filter(|x| v_dung(x)) {
        None => Ok(&[]),
        Some(V::Ds(x)) => Ok(x),
        Some(_) => Err(Loi::KhongChac("mục của bảng quy đổi không phải danh sách")),
    }
}

/// `khoang_quy_doi(bang)` → [(tờ từ, tờ đến, số cộng)] các khoảng có cộng thêm
pub fn khoang_quy_doi(bang: Option<&V>) -> Kq<Vec<(i64, i64, i64)>> {
    let mut ra = Vec::new();
    for m in ds_cua(bang, "mac_dinh")?.iter().chain(ds_cua(bang, "xa_cu")?) {
        let lay_int = |k: &str| -> Kq<Option<i64>> { lay_v(m, k).map_or(Ok(None), int_py) };
        let (Some(tu), Some(den)) = (lay_int("to_tu")?, lay_int("to_den")?) else {
            continue;
        };
        let cong = match lay_v(m, "cong").filter(|c| v_dung(c)) {
            None => Some(0),
            Some(c) => int_py(c)?,
        };
        let Some(cong) = cong else { continue };
        if cong != 0 {
            ra.push((tu, den, cong));
        }
    }
    Ok(ra)
}

/// b1 của so_lieu_thon: Mã tờ-thửa → ([khóa các thôn có thửa], vị trí loại đất)
pub type B1 = Vec<(String, (Vec<String>, usize))>;

/// `to_don_quy_doi(ma, khoang, b1, k)`: Mã tờ-thửa của danh sách mà thửa trên ĐƠN ứng với khi số tờ trên đơn là số tờ xã cũ
/// `b1(m)` = các thôn có thửa `m` của danh sách (None: không có trong danh sách).
pub fn to_don_quy_doi<'a, F>(ma: &str, khoang: &[(i64, i64, i64)], b1: F, k: &str) -> Kq<Option<String>>
where
    F: Fn(&str) -> Option<&'a [String]>,
{
    let (to, thua) = ma.split_once('_').unwrap_or((ma, ""));
    if !py::isdigit(to) || thua.is_empty() {
        return Ok(None);
    }
    let mut ung: Vec<String> = Vec::new();
    for &(tu, den, cong) in khoang {
        let so = int_chu_so(to)?;
        if tu <= so && so <= den {
            let m2 = format!(
                "{}_{thua}",
                chuan_to(&so.checked_add(cong).ok_or(Loi::KhongChac("số tờ quá lớn"))?.to_string())
            );
            if b1(&m2).is_some_and(|x| x.iter().any(|t| t == k)) && !ung.contains(&m2) {
                ung.push(m2);
            }
        }
    }
    Ok(if ung.len() == 1 { ung.pop() } else { None })
}

/// Kết quả của `so_lieu_thon`
pub type SoLieu = (Vec<(String, SoLieuThon)>, Vec<String>, ThongKe);

/// `so_lieu_thon(ng, thon, thong_ke)` → ({khóa chuan_tdp: số liệu}, cảnh báo, thống kê)
pub fn so_lieu_thon<N: Nguon + ?Sized, S: AsRef<str>>(ng: &N, thon: &[S], cau: &dyn CauKhai) -> Kq<SoLieu> {
    let (to_thon, thon_cu) = (ng.to_thon()?, ng.thon_cu()?);
    let theo_to = thon_theo_to(&to_thon);
    let cac_thon: Vec<String> = to_thon.iter().map(|(t, _)| t.clone()).collect();
    let noi_khai = thon_cu_theo_thon_moi(&cac_thon, &thon_cu);
    let thon_cua: HashMap<&str, String> = theo_to
        .iter()
        .filter_map(|(to, ds)| Some((to.as_str(), chuan_tdp(ds.first()?))))
        .collect();
    let mut canh_bao = Vec::new();
    let da_giao = match ng.so_ban_giao() {
        Ok(x) => x,
        Err(Loi::GiaTri(e)) => {
            canh_bao.push(format!("{e} — cột Đã bàn giao VPĐK lượt này không tự đếm"));
            None
        }
        Err(e) => return Err(e),
    };
    let o_trong = SoLieuO {
        giao_gcn: da_giao.as_ref().map(|_| 0),
        giao_don: da_giao.as_ref().map(|_| 0),
        ..SoLieuO::default()
    };
    let mut out: Vec<(String, SoLieuThon)> = Vec::new();
    for t in thon.iter().map(AsRef::as_ref) {
        let moi = SoLieuThon {
            tdp: t.to_string(),
            thua: 0,
            ho_so: 0,
            loai: [o_trong; 7],
        };
        let k = chuan_tdp(t);
        match out.iter_mut().find(|(x, _)| *x == k) {
            Some(x) => x.1 = moi,
            None => out.push((k, moi)),
        }
    }
    let vi_tri: HashMap<String, usize> = out.iter().enumerate().map(|(i, (k, _))| (k.clone(), i)).collect();
    let nhat_ky = ng.doc_nhat_ky()?;
    let mut chua_gan: Vec<(String, i64)> = Vec::new();
    let mut b1: B1 = Vec::new();
    let mut b1_vt: HashMap<String, usize> = HashMap::new();
    let mut chung = 0;
    for (tdp, thua) in ng.thua_buoc1(&nhat_ky)? {
        let k_phien = khoa_tdp(&tdp)?;
        for (m, b) in thua {
            if b1_vt.contains_key(&m) {
                continue;
            }
            let to_m = to_cua(&m);
            let cac_to = lay(&theo_to, &to_m).cloned().unwrap_or_default();
            let theo = thon_cua_thua(&cac_to, &b.to3, &thon_cu, &noi_khai, false)?;
            let ds: Vec<String> = if theo.is_empty() {
                vec![k_phien.clone()]
            } else {
                theo.iter().map(|(t, _)| chuan_tdp(t)).collect()
            };
            let mut cac: Vec<String> = Vec::new();
            for k in ds {
                if !cac.contains(&k) && vi_tri.contains_key(&k) {
                    cac.push(k);
                }
            }
            let loai = crate::vi_tri_loai(loai_cua(&b)).unwrap_or(0);
            b1_vt.insert(m.clone(), b1.len());
            b1.push((m.clone(), (cac.clone(), loai)));
            if cac.is_empty() {
                match chua_gan.iter_mut().find(|(t, _)| *t == to_m) {
                    Some(x) => x.1 += 1,
                    None => chua_gan.push((to_m, 1)),
                }
                continue;
            }
            chung += i64::from(cac.len() > 1);
            for k in &cac {
                if let Some(o) = vi_tri.get(k).and_then(|&i| out.get_mut(i)) {
                    o.1.thua += 1;
                    if let Some(x) = o.1.loai.get_mut(loai) {
                        x.tong += 1;
                    }
                }
            }
        }
    }
    let tim_b1 = |m: &str| b1_vt.get(m).and_then(|&i| b1.get(i)).map(|x| &x.1);
    let cac_b1 = |m: &str| tim_b1(m).map(|x| x.0.as_slice());
    let (mut khong_thon, mut ngoai, mut quy_doi) = (0, 0, 0);
    let to_ds: HashSet<String> = b1.iter().map(|(m, _)| to_cua(m)).collect();
    let mut ly_do = [0i64; 4];
    let ngoai_i = LOAI_DAT.len() - 1;
    let khoang = khoang_quy_doi(ng.quy_doi_to()?.as_ref())?;
    for h in ng.ho_so_ra_soat()? {
        let (mut cac, mut loai) = tim_b1(&h.ma).cloned().unwrap_or((Vec::new(), ngoai_i));
        let mut k = Some(chuan_tdp(&h.thon));
        let co_k = |k: &Option<String>| k.as_ref().is_some_and(|k| vi_tri.contains_key(k));
        if h.don && co_k(&k) && (loai == ngoai_i || (!cac.is_empty() && !k.as_ref().is_some_and(|k| cac.contains(k)))) {
            let kk = k.clone().unwrap_or_default();
            if let Some(m2) = to_don_quy_doi(&h.ma, &khoang, cac_b1, &kk)?
                && let Some(x) = tim_b1(&m2)
            {
                (cac, loai) = x.clone();
                quy_doi += 1;
            }
        }
        let mut ly = if loai != ngoai_i {
            None
        } else if h.ma.is_empty() {
            Some(0)
        } else if !to_ds.contains(&h.to) {
            Some(2)
        } else {
            Some(1)
        };
        if co_k(&k) {
            if ly.is_none() && !cac.is_empty() && !k.as_ref().is_some_and(|k| cac.contains(k)) {
                (loai, ly) = (ngoai_i, Some(3));
            }
        } else {
            k = cac.first().cloned().or_else(|| thon_cua.get(h.to.as_str()).cloned());
        }
        let Some(o) = k.as_ref().and_then(|k| vi_tri.get(k)).and_then(|&i| out.get_mut(i)) else {
            khong_thon += 1;
            continue;
        };
        if let Some(l) = ly {
            ngoai += 1;
            if let Some(x) = ly_do.get_mut(l) {
                *x += 1;
            }
        }
        o.1.ho_so += 1;
        let Some(x) = o.1.loai.get_mut(loai) else { continue };
        let kiem = i64::from(h.kiem);
        if h.don {
            x.thu_don += 1;
            x.hoan_don += kiem;
        } else {
            x.thu_gcn += 1;
            x.hoan_gcn += kiem;
        }
        if let Some(dg) = &da_giao
            && !h.ho_so.is_empty()
            && dg.contains(&khoa_ma_ho_so(&h.ho_so))
        {
            let o = if h.don { &mut x.giao_don } else { &mut x.giao_gcn };
            *o = Some(o.unwrap_or(0) + 1);
        }
    }
    let mut to: Vec<(bool, i64, String)> = Vec::new();
    for (t, _) in &chua_gan {
        let so = if py::isdigit(t) { int_chu_so(t)? } else { 0 };
        to.push((!py::isdigit(t), so, t.clone()));
    }
    to.sort();
    let to: Vec<String> = to.into_iter().map(|x| x.2).collect();
    let tong_chua_gan: i64 = chua_gan.iter().map(|x| x.1).sum();
    let tk = ThongKe {
        thua: i64::try_from(b1.len()).unwrap_or(i64::MAX),
        tinh: out.iter().map(|x| x.1.thua).sum(),
        chung,
        chua_gan: tong_chua_gan,
        ngoai,
        to_chua_gan: to.iter().map(|t| (t.clone(), lay(&chua_gan, t).copied().unwrap_or(0))).collect(),
        khong_thon,
        ly_do_chua_khop: ly_do,
        don_quy_doi: quy_doi,
    };
    if tong_chua_gan > 0 {
        canh_bao.push(format!(
            "{tong_chua_gan} thửa ở tờ chưa gán thôn ({}) không tính cho thôn nào — {}",
            chuoi_day_to(&to)?,
            cau.cau_khai_dia_ban("to")
        ));
    }
    if khong_thon > 0 {
        canh_bao.push(format!(
            "{khong_thon} thửa trên hồ sơ đã thu không xác định được thôn (tờ chưa gán thôn, phiên OCR không mang tên thôn) — không tính \
             vào báo cáo"
        ));
    }
    Ok((out, canh_bao, tk))
}

/// Kết quả của `so_lieu_hien_tai`
#[derive(Debug, Clone, PartialEq)]
pub struct SoLieuHienTai {
    /// {tên sheet: số liệu}
    pub tdp: Vec<(String, SoLieuThon)>,
    pub bo_qua: Vec<String>,
    pub canh_bao: Vec<String>,
    pub phan_khai: ThongKe,
}

/// `so_lieu_hien_tai(ng, cac_sheet)`: số liệu của từng thôn có sheet trong file báo cáo
pub fn so_lieu_hien_tai<N: Nguon + ?Sized, S: AsRef<str>>(ng: &N, cac_sheet: &[S], cau: &dyn CauKhai) -> Kq<SoLieuHienTai> {
    let (khop, mut canh_bao) = khop_sheet_tdp(cac_sheet)?;
    let ten: Vec<&str> = khop.iter().map(|(_, t)| t.as_str()).collect();
    let (sl, cb, tk) = so_lieu_thon(ng, &ten, cau)?;
    canh_bao.extend(cb);
    let mut ra = SoLieuHienTai {
        tdp: Vec::new(),
        bo_qua: Vec::new(),
        canh_bao,
        phan_khai: tk,
    };
    for (k, ten) in &khop {
        match lay(&sl, k) {
            Some(s) if s.thua != 0 || s.ho_so != 0 => ra.tdp.push((ten.clone(), s.clone())),
            _ => ra.bo_qua.push(ten.clone()),
        }
    }
    for t in ng.danh_sach_thon()? {
        if lay(&khop, &chuan_tdp(&t)).is_none() {
            ra.canh_bao.push(format!(
                "thôn \"{t}\" chưa có sheet trong file báo cáo — đổi tên file để chương trình tạo lại theo mẫu (số nhập tay phải nhập lại)"
            ));
        }
    }
    Ok(ra)
}

/// Thứ tự lý do chưa khớp (để đọc / ghi `ly_do_chua_khop` theo mã)
pub fn vi_tri_ly_do(ma: &str) -> Option<usize> {
    LY_DO_CHUA_KHOP.iter().position(|x| x.0 == ma)
}
