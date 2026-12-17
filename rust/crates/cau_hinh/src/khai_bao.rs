//! File khai báo của một địa bàn: thon.json, dia_ban.json, ban_do/bo_ban_do.json (scripts/config.py) — đọc, kiểm, ghi.
//!
//! Ghi không giữ khóa liên tiến trình (bản Python có RLock trong tiến trình máy chủ): người gọi lo phần khóa quanh lượt đọc-sửa-ghi.

use std::collections::HashSet;
use std::path::Path;

use loi::chu::{chuan_tdp, loi_don_vi, nfc, ten_don_vi};
use loi::dia_chi::CauHinh as DiaChi2Cap;
use loi::ma::loi_ma_xa;
use loi::py;
use loi::quy_doi::{Bang, Muc};
use loi::thon::{Nhom, ThonCu};
use loi::to::{chuan_to, doc_day_to};

use crate::json::{J, Tu};
use crate::loi::{Kq, Loi, tep as loi_tep};
use crate::tep;

pub const CAP_TINH: [&str; 2] = ["Thành phố", "Tỉnh"];
pub const CAP_XA: [&str; 3] = ["Xã", "Phường", "Đặc khu"];
const BAN_DO_BO_MAU: [&str; 5] = ["#e53935", "#1e88e5", "#43a047", "#fb8c00", "#8e24aa"];

fn gia_tri<T>(cau: impl Into<String>) -> Kq<T> {
    Err(Loi::GiaTri(cau.into()))
}

/// `ten_don_vi(v)` / `nfc(v)` với v bất kỳ: None → ''
fn chu_j(v: Option<&J>) -> String {
    v.filter(|v| **v != J::Rong).map_or_else(String::new, J::str)
}

/// `[chuan_to(x) for x in v if chuan_to(x)]`
fn cac_to(v: &[J]) -> Vec<String> {
    v.iter().map(|x| chuan_to(&chu_j(Some(x)))).filter(|t| !t.is_empty()).collect()
}

/// `list(dict.fromkeys(ds))`
pub fn bo_lap(ds: Vec<String>) -> Vec<String> {
    let mut da = HashSet::new();
    ds.into_iter().filter(|x| da.insert(x.clone())).collect()
}

// ---------------------------------------------------------------- thon.json
/// `doc_thon`
pub fn doc_thon(thon_path: &Path) -> Vec<String> {
    let j = tep::json(thon_path);
    let ds = j.as_ref().and_then(|j| j.lay("thon")).and_then(J::ds).unwrap_or_default();
    bo_ten_sai(ds.iter().filter_map(J::chu))
}

/// Tên dạng ten_don_vi, bỏ tên sai và tên trùng (chuan_tdp), giữ thứ tự.
fn bo_ten_sai<'a>(ds: impl Iterator<Item = &'a str>) -> Vec<String> {
    let mut da = HashSet::new();
    ds.map(ten_don_vi)
        .filter(|t| !t.is_empty() && loi_don_vi(t).is_empty() && da.insert(chuan_tdp(t)))
        .collect()
}

/// {chuan_tdp(thôn): giá trị} của khóa `khoa` trong thon.json: tên lặp thì lấy cái sau.
fn theo_thon<'a>(j: Option<&'a J>, khoa: &str, thon: &str) -> Option<&'a J> {
    let goc = j?.lay(khoa)?.tu()?;
    let k = chuan_tdp(thon);
    goc.0.iter().rev().find(|(t, _)| chuan_tdp(t) == k).map(|(_, v)| v)
}

/// `doc_to_thon`: {thôn: [tờ]}
pub fn doc_to_thon(thon_path: &Path) -> Nhom {
    let j = tep::json(thon_path);
    let mut ra = Nhom::new();
    for t in doc_thon(thon_path) {
        let ds = theo_thon(j.as_ref(), "to_ban_do", &t)
            .and_then(J::ds)
            .map(cac_to)
            .unwrap_or_default();
        if !ds.is_empty() {
            ra.push((t, bo_lap(ds)));
        }
    }
    ra
}

/// `doc_thon_cu`: {thôn: {thôn cũ: [tờ]}}
pub fn doc_thon_cu(thon_path: &Path) -> ThonCu {
    let j = tep::json(thon_path);
    let mut ra = ThonCu::new();
    for t in doc_thon(thon_path) {
        let mut cu = Nhom::new();
        for (k, ds) in theo_thon(j.as_ref(), "thon_cu", &t)
            .and_then(J::tu)
            .map(|t| &t.0[..])
            .unwrap_or_default()
        {
            if !py::cat(k).is_empty() {
                dat(&mut cu, &nfc(k), bo_lap(ds.ds().map(cac_to).unwrap_or_default()));
            }
        }
        if !cu.is_empty() {
            ra.push((t, cu));
        }
    }
    ra
}

/// `d[k] = v` trên danh sách cặp
fn dat<V>(ds: &mut Vec<(String, V)>, k: &str, v: V) {
    match ds.iter_mut().find(|(x, _)| x == k) {
        Some(x) => x.1 = v,
        None => ds.push((k.to_string(), v)),
    }
}

pub fn nhom_json(n: &Nhom) -> J {
    J::Tu(Tu(n.iter().map(|(k, v)| (k.clone(), J::from(v.clone()))).collect()))
}

pub fn thon_cu_json(n: &ThonCu) -> J {
    J::Tu(Tu(n.iter().map(|(k, v)| (k.clone(), nhom_json(v))).collect()))
}

/// Tờ người khai: chuỗi "232, 234-236" hoặc danh sách.
fn to_khai(v: &J) -> Kq<Vec<String>> {
    match v {
        J::Chu(s) => Ok(doc_day_to(s)?),
        v => Ok(v.ds().map(cac_to).unwrap_or_default()),
    }
}

/// `luu_thon`: ghi danh sách thôn, tạo sẵn thư mục hồ sơ. None → giữ phần đang có.
pub fn luu_thon(ds: &[String], thon_path: &Path, input_ho_so: &Path, to_ban_do: Option<&Tu>, thon_cu: Option<&Tu>) -> Kq<Vec<String>> {
    for t in ds.iter().map(|t| ten_don_vi(t)).filter(|t| !t.is_empty()) {
        let loi = loi_don_vi(&t);
        if !loi.is_empty() {
            return gia_tri(loi);
        }
    }
    let ra = bo_ten_sai(ds.iter().map(String::as_str));
    let cu_tep;
    let to_ban_do = match to_ban_do {
        Some(t) => t,
        None => {
            tep::json_de_sua(thon_path)?; // thon.json hỏng: không ghi đè mất tờ của mọi thôn
            cu_tep = nhom_json(&doc_to_thon(thon_path));
            cu_tep.tu().ok_or_else(|| Loi::Chay("thon.json".to_string()))?
        }
    };
    let mut to_ghi = Nhom::new();
    for (k, v) in &to_ban_do.0 {
        let khoa = chuan_tdp(&ten_don_vi(k));
        let ds_to = to_khai(v)?;
        if let Some(ten) = ra.iter().find(|t| chuan_tdp(t) == khoa && !ds_to.is_empty()) {
            dat(&mut to_ghi, ten, bo_lap(ds_to));
        }
    }
    let mut cu: Vec<(String, Nhom)> = Vec::new();
    match thon_cu {
        None => {
            for (k, v) in doc_thon_cu(thon_path) {
                dat(&mut cu, &chuan_tdp(&k), v);
            }
        }
        Some(t) => {
            for (k, v) in &t.0 {
                let mut ten_cu = Nhom::new();
                for (c, to) in v.tu().map(|t| &t.0[..]).unwrap_or_default() {
                    if !ten_don_vi(c).is_empty() {
                        dat(&mut ten_cu, &ten_don_vi(c), bo_lap(to_khai(to)?));
                    }
                }
                if !ten_cu.is_empty() {
                    dat(&mut cu, &chuan_tdp(&ten_don_vi(k)), ten_cu);
                }
            }
        }
    }
    let mut cu_ghi = ThonCu::new();
    for t in &ra {
        if let Some((_, v)) = cu.iter().find(|(k, _)| *k == chuan_tdp(t)) {
            cu_ghi.push((t.clone(), v.clone()));
        }
    }
    let mut d = Tu::default();
    d.dat("thon", ra.clone());
    if !to_ghi.is_empty() {
        d.dat("to_ban_do", nhom_json(&to_ghi));
    }
    if !cu_ghi.is_empty() {
        d.dat("thon_cu", thon_cu_json(&cu_ghi));
    }
    tep::ghi_json(thon_path, &J::Tu(d), 1)?;
    for t in &ra {
        let p = input_ho_so.join(t);
        std::fs::create_dir_all(&p).map_err(loi_tep(&p))?;
    }
    Ok(ra)
}

// ---------------------------------------------------------------- dia_ban.json
/// `_doc_dia_ban_json`: không có / hỏng / không phải dict → {}
pub fn doc_dia_ban(p: &Path) -> Tu {
    match tep::json(p) {
        Some(J::Tu(t)) => t,
        _ => Tu::default(),
    }
}

fn sua_dia_ban(p: &Path, ham: impl FnOnce(&mut Tu)) -> Kq<()> {
    let mut d = tep::json_de_sua(p)?;
    ham(&mut d);
    tep::ghi_json(p, &J::Tu(d), 1)
}

/// `luu_ma_xa`
pub fn luu_ma_xa(ma: &str, dia_ban_path: &Path) -> Kq<String> {
    let s = py::cat(ma).to_string();
    let loi = loi_ma_xa(&s);
    if !loi.is_empty() {
        return gia_tri(loi);
    }
    sua_dia_ban(dia_ban_path, |d| d.dat("ma_xa", s.as_str()))?;
    Ok(s)
}

/// `int(str(v).strip())`
fn int_py(s: &str) -> Option<i64> {
    let s = py::cat(s);
    let (am, than) = match s.strip_prefix('-') {
        Some(t) => (true, t),
        None => (false, s.strip_prefix('+').unwrap_or(s)),
    };
    // "1_000": gạch dưới chỉ giữa hai chữ số
    let cac: Vec<&str> = than.split('_').collect();
    if cac.iter().any(|p| !p.chars().all(py::la_d) || p.is_empty()) {
        return None;
    }
    let n = py::so_nguyen(&cac.concat())?;
    Some(if am { -n } else { n })
}

fn so_to(v: Option<&J>, ten: &str, nho_nhat: Option<i64>) -> Kq<i64> {
    let chu = v.unwrap_or(&J::Rong).str();
    let Some(so) = int_py(&chu) else {
        return gia_tri(format!("{ten} \"{chu}\" không phải số nguyên"));
    };
    match nho_nhat {
        Some(n) if so < n => gia_tri(format!("{ten} phải từ {n} trở lên, nhận {so}")),
        _ => Ok(so),
    }
}

fn khoang_to(m: &J, dong: &str) -> Kq<Vec<(String, J)>> {
    if m.tu().is_none() {
        return gia_tri(format!("{dong}: không đúng dạng"));
    }
    let tu = so_to(m.lay("to_tu"), &format!("{dong}: tờ từ"), Some(1))?;
    let den = so_to(m.lay("to_den"), &format!("{dong}: tờ đến"), Some(1))?;
    if den < tu {
        return gia_tri(format!("{dong}: tờ đến ({den}) nhỏ hơn tờ từ ({tu})"));
    }
    let khong = J::Nguyen(0);
    let cong = m.lay("cong").filter(|v| v.co()).unwrap_or(&khong);
    let cong = so_to(Some(cong), &format!("{dong}: số cộng"), None)?;
    Ok([("to_tu", tu), ("to_den", den), ("cong", cong)]
        .map(|(k, v)| (k.to_string(), J::Nguyen(v)))
        .into())
}

/// `bang.get(k) or []` phải là danh sách
fn ds_khai<'a>(bang: &'a J, k: &str, cau: &str) -> Kq<&'a [J]> {
    match bang.lay(k).filter(|v| v.co()) {
        None => Ok(&[]),
        Some(v) => v.ds().map_or_else(|| gia_tri(cau), Ok),
    }
}

fn tu_khai<'a>(bang: &'a J, k: &str, cau: &str) -> Kq<&'a [(String, J)]> {
    match bang.lay(k).filter(|v| v.co()) {
        None => Ok(&[]),
        Some(v) => v.tu().map_or_else(|| gia_tri(cau), |t| Ok(&t.0[..])),
    }
}

/// `ten_don_vi(d.get(k) or '')`
fn ten_khai(d: &J, k: &str) -> String {
    ten_don_vi(&J::str_hoac(d.lay(k)))
}

/// `chuan_quy_doi_to`: bảng quy đổi tờ người khai → dạng ghi vào dia_ban.json. Một xã cũ được nhiều khoảng không giao nhau
/// (ví dụ Minh Đức); hai khoảng cùng tên giao nhau vẫn lỗi như khai hai lần.
pub fn chuan_quy_doi_to(bang: &J) -> Kq<J> {
    const CAU: &str = "Bảng quy đổi tờ không đúng dạng";
    if bang.tu().is_none() {
        return gia_tri(CAU);
    }
    let mac_dinh = ds_khai(bang, "mac_dinh", CAU)?;
    let xa_cu = ds_khai(bang, "xa_cu", CAU)?;
    if !mac_dinh.is_empty() && !xa_cu.is_empty() {
        return gia_tri("Chọn một kiểu: một bảng chung cho cả địa bàn, hoặc theo từng xã cũ");
    }
    let mut ra = Tu::default();
    if !mac_dinh.is_empty() {
        let mut ds = Vec::new();
        for (i, m) in mac_dinh.iter().enumerate() {
            ds.push(J::Tu(Tu(khoang_to(m, &format!("Dòng {}", i + 1))?)));
        }
        ra.dat("mac_dinh", J::Ds(ds));
        return Ok(J::Tu(ra));
    }
    if xa_cu.is_empty() {
        return Ok(J::Tu(ra));
    }
    let (mut muc, mut cac_ten, mut khoang) = (Vec::new(), Vec::<String>::new(), Vec::<(String, i64, i64)>::new());
    for (i, m) in xa_cu.iter().enumerate() {
        let i = i + 1;
        let ten = ten_don_vi(&chu_j(m.lay("ten")));
        if ten.is_empty() {
            return gia_tri(format!("Dòng {i}: chưa có tên xã cũ"));
        }
        let kh = khoang_to(m, &format!("Dòng {i} ({ten})"))?;
        let lay = |k: &str| {
            kh.iter().find(|(n, _)| n.as_str() == k).and_then(|(_, v)| match v {
                J::Nguyen(n) => Some(*n),
                _ => None,
            })
        };
        let (tu, den) = (lay("to_tu").unwrap_or(0), lay("to_den").unwrap_or(0));
        if khoang
            .iter()
            .any(|(t, a, b)| chuan_tdp(t) == chuan_tdp(&ten) && tu <= *b && *a <= den)
        {
            return gia_tri(format!("Dòng {i}: xã cũ \"{ten}\" khai hai lần với khoảng tờ giao nhau"));
        }
        khoang.push((ten.clone(), tu, den));
        cac_ten.push(ten.clone());
        let doi = match m.lay("to_doi_thua").filter(|v| v.co()) {
            Some(J::Chu(s)) => doc_day_to(s)?,
            Some(J::Ds(ds)) => doc_day_to(&ds.iter().map(J::str).collect::<Vec<_>>().join(", "))?,
            _ => Vec::new(),
        };
        let mut dong = vec![("ten".to_string(), J::from(ten.as_str()))];
        dong.extend(kh);
        if !doi.is_empty() {
            let so = |t: String| py::so_nguyen(&t).filter(|_| py::isdigit(&t)).map_or(J::Chu(t), J::Nguyen);
            dong.push(("to_doi_thua".to_string(), J::Ds(doi.into_iter().map(so).collect())));
        }
        muc.push(J::Tu(Tu(dong)));
    }
    let xa_moi = ten_khai(bang, "xa_moi");
    if !xa_moi.is_empty() {
        ra.dat("xa_moi", xa_moi);
    }
    ra.dat("xa_cu", J::Ds(muc));
    let mut thon_ghi = Tu::default();
    for (t, x) in tu_khai(bang, "thon_xa_cu", "Bảng thôn → xã cũ không đúng dạng")? {
        let (t, x) = (ten_don_vi(t), ten_don_vi(&chu_j(Some(x))));
        if t.is_empty() || x.is_empty() {
            continue;
        }
        match cac_ten.iter().find(|m| chuan_tdp(m) == chuan_tdp(&x)) {
            Some(dung) => thon_ghi.dat(&t, dung.as_str()),
            None => return gia_tri(format!("Thôn \"{t}\": xã cũ \"{x}\" không có trong bảng xã cũ")),
        }
    }
    if !thon_ghi.0.is_empty() {
        ra.dat("thon_xa_cu", thon_ghi);
    }
    Ok(J::Tu(ra))
}

/// `_cap_dau`: chữ cấp đơn vị đứng đầu chuỗi; không có → ''
pub fn cap_dau(chu: &str, cac_cap: &[&'static str]) -> &'static str {
    let t = py::noi_tu(&nfc(chu)).to_lowercase();
    let co = |c: &&&str| t.starts_with(&format!("{} ", c.to_lowercase()));
    cac_cap.iter().find(co).copied().unwrap_or_default()
}

/// `{chuan_tdp(x): ten_don_vi(x)}.values()` của các chuỗi có chữ
fn ten_khong_lap(ds: &[J]) -> Vec<String> {
    let mut ra: Vec<(String, String)> = Vec::new();
    for x in ds.iter().filter_map(J::chu).filter(|x| !ten_don_vi(x).is_empty()) {
        dat(&mut ra, &chuan_tdp(x), ten_don_vi(x));
    }
    ra.into_iter().map(|(_, v)| v).collect()
}

/// `chuan_dia_chi_2_cap`
pub fn chuan_dia_chi_2_cap(cfg: &J) -> Kq<J> {
    const CAU: &str = "Cấu hình địa chỉ 2 cấp không đúng dạng";
    if cfg.tu().is_none() {
        return gia_tri(CAU);
    }
    let (xa, tinh) = (ten_khai(cfg, "xa_moi"), ten_khai(cfg, "tinh_moi"));
    if cap_dau(&xa, &CAP_XA).is_empty() {
        return gia_tri(format!(
            "Tên xã / phường mới phải bắt đầu bằng {} (ví dụ \"Xã Cẩm Lý\")",
            CAP_XA.join(", ")
        ));
    }
    if cap_dau(&tinh, &CAP_TINH).is_empty() {
        return gia_tri(format!(
            "Tên tỉnh / thành phố mới phải bắt đầu bằng {} (ví dụ \"Thành phố Bắc Ninh\")",
            CAP_TINH.join(", ")
        ));
    }
    let xa_cu = ds_khai(cfg, "xa_cu", CAU)?;
    let thon_doi = tu_khai(cfg, "thon_doi", CAU)?;
    let mut doi = Tu::default();
    for (k, v) in thon_doi {
        let cac = match v {
            J::Chu(_) => ten_khong_lap(std::slice::from_ref(v)),
            J::Ds(ds) => ten_khong_lap(ds),
            _ => Vec::new(),
        };
        let k = ten_don_vi(k);
        match &cac[..] {
            [] => {}
            _ if k.is_empty() => {}
            [mot] => doi.dat(&k, mot.as_str()),
            _ => doi.dat(&k, cac),
        }
    }
    let mut ra = Tu::default();
    ra.dat("xa_moi", xa);
    ra.dat("tinh_moi", tinh);
    ra.dat("xa_cu", ten_khong_lap(xa_cu));
    ra.dat("thon_doi", doi);
    Ok(J::Tu(ra))
}

/// `luu_quy_doi_to` / `luu_dia_chi_2_cap`: None → bỏ khóa. Trả giá trị đã ghi.
fn luu_khoa(khoa: &str, moi: Option<J>, dia_ban_path: &Path) -> Kq<Option<J>> {
    sua_dia_ban(dia_ban_path, |d| match &moi {
        None => d.bo(khoa),
        Some(v) => d.dat(khoa, v.clone()),
    })?;
    Ok(moi)
}

pub fn luu_quy_doi_to(bang: Option<&J>, dia_ban_path: &Path) -> Kq<Option<J>> {
    luu_khoa("quy_doi_to", bang.map(chuan_quy_doi_to).transpose()?, dia_ban_path)
}

pub fn luu_dia_chi_2_cap(cfg: Option<&J>, dia_ban_path: &Path) -> Kq<Option<J>> {
    luu_khoa("dia_chi_2_cap", cfg.map(chuan_dia_chi_2_cap).transpose()?, dia_ban_path)
}

/// `luu_ten`
pub fn luu_ten(tinh: &str, xa: &str, dia_ban_path: &Path) -> Kq<(String, String)> {
    let ten = (ten_don_vi(tinh), ten_don_vi(xa));
    if ten.0.is_empty() || ten.1.is_empty() {
        return gia_tri("Tên tỉnh / thành phố và tên xã / phường không được để trống");
    }
    sua_dia_ban(dia_ban_path, |d| d.dat("ten", vec![ten.0.as_str(), ten.1.as_str()]))?;
    Ok(ten)
}

// ---------------------------------------------------------------- dạng của crates/loi
fn muc(m: &J) -> Kq<Muc> {
    let so = |k: &str| match m.lay(k) {
        Some(J::Nguyen(n)) => Ok(*n),
        _ => Err(Loi::Chay("bảng quy đổi tờ có ô không phải số nguyên".to_string())),
    };
    Ok(Muc {
        ten: chu_j(m.lay("ten")),
        to_tu: so("to_tu")?,
        to_den: so("to_den")?,
        cong: so("cong")?,
    })
}

/// Bảng quy đổi tờ (`quy_doi_to`) → dạng crates/loi tính; không có bảng / {} → None.
pub fn bang_quy_doi(v: Option<&J>) -> Kq<Option<Bang>> {
    let Some(v) = v.filter(|v| v.co()) else {
        return Ok(None);
    };
    let cac = |k: &str| v.lay(k).and_then(J::ds).unwrap_or_default().iter().map(muc).collect::<Kq<Vec<_>>>();
    let thon = v.lay("thon_xa_cu").and_then(J::tu).map(|t| &t.0[..]).unwrap_or_default();
    Ok(Some(Bang {
        mac_dinh: cac("mac_dinh")?,
        xa_cu: cac("xa_cu")?,
        xa_moi: J::str_hoac(v.lay("xa_moi")),
        thon_xa_cu: thon.iter().map(|(k, v)| (k.clone(), v.str())).collect(),
    }))
}

/// Cấu hình địa chỉ 2 cấp (`dia_chi_2_cap`) → dạng crates/loi tính.
pub fn dia_chi_2_cap_loi(v: &J) -> DiaChi2Cap {
    let cac = |v: &J| match v {
        J::Ds(ds) => ds.iter().map(J::str).filter(|s| !s.is_empty()).collect(),
        v => Vec::from_iter(Some(v.str()).filter(|s| !s.is_empty())),
    };
    let doi = v.lay("thon_doi").and_then(J::tu).map(|t| &t.0[..]).unwrap_or_default();
    DiaChi2Cap {
        xa_moi: J::str_hoac(v.lay("xa_moi")),
        tinh_moi: J::str_hoac(v.lay("tinh_moi")),
        xa_cu: v.lay("xa_cu").and_then(J::ds).unwrap_or_default().iter().map(J::str).collect(),
        thon_doi: doi.iter().map(|(k, v)| (k.clone(), cac(v))).collect(),
    }
}

// ---------------------------------------------------------------- bo_ban_do.json
/// Thư mục con của ban_do/ có tờ JSON, theo thứ tự tên.
fn thu_muc_co_to(ban_do: &Path) -> Vec<String> {
    let mut ds = tep::con_xep(ban_do).unwrap_or_default();
    ds.retain(|p| p.is_dir() && tep::con(p).unwrap_or_default().iter().any(|f| tep::co_duoi(&tep::ten(f), ".json")));
    ds.iter().map(|p| tep::ten(p)).collect()
}

/// `bo_ban_do_tu`: {'chinh', 'bo': {mã: {'ten', 'mau'[, 'xa_cu']}}} từ nội dung file và tên thư mục có tờ
pub fn bo_ban_do_tu(d: &J, co_to: &[String]) -> J {
    let mau = |i: usize| BAN_DO_BO_MAU.get(i % BAN_DO_BO_MAU.len()).copied().unwrap_or_default();
    let (mut chinh, mut bo) = (J::Rong, Tu::default());
    let cac = d.lay("bo").filter(|v| v.co());
    // sai dạng ở bất cứ đâu (AttributeError): bỏ cả nội dung file
    let hop = d.tu().is_some() && cac.is_none_or(|v| v.tu().is_some_and(|t| t.0.iter().all(|(_, v)| v.tu().is_some())));
    if hop {
        chinh = d.lay("chinh").cloned().unwrap_or_default();
        for (k, v) in cac.and_then(J::tu).map(|t| &t.0[..]).unwrap_or_default() {
            let hoac = |khoa: &str, neu: &str| v.lay(khoa).filter(|x| x.co()).cloned().unwrap_or_else(|| J::from(neu));
            let mut muc = Tu::default();
            muc.dat("ten", hoac("ten", k));
            muc.dat("mau", hoac("mau", mau(0)));
            if let Some(x) = v.lay("xa_cu").and_then(J::chu) {
                muc.dat("xa_cu", nfc(x));
            }
            bo.dat(k, muc);
        }
    }
    for ten in co_to {
        if ten != "raw" && ten != "sao_luu" && !ten.starts_with('_') && bo.lay(ten).is_none() {
            let mut muc = Tu::default();
            muc.dat("ten", ten.as_str());
            muc.dat("mau", mau(bo.0.len()));
            bo.dat(ten, muc);
        }
    }
    if chinh.chu().is_none_or(|c| bo.lay(c).is_none()) {
        chinh = bo.0.first().map_or(J::Rong, |(k, _)| J::from(k.as_str()));
    }
    let mut ra = Tu::default();
    ra.dat("chinh", chinh);
    ra.dat("bo", bo);
    J::Tu(ra)
}

/// `doc_bo_ban_do`
pub fn doc_bo_ban_do(ban_do: &Path) -> J {
    let d = tep::json(&ban_do.join(crate::duong_dan::BAN_DO_BO_FILE)).unwrap_or(J::Tu(Tu::default()));
    bo_ban_do_tu(&d, &thu_muc_co_to(ban_do))
}

/// `ghi_bo_ban_do`
pub fn ghi_bo_ban_do(cfg: &J, ban_do: &Path) -> Kq<()> {
    tep::ghi_json(&ban_do.join(crate::duong_dan::BAN_DO_BO_FILE), cfg, 2)
}

/// `sua_bo_ban_do`: cấu hình → ham sửa tại chỗ → ghi lại
pub fn sua_bo_ban_do<T>(ban_do: &Path, ham: impl FnOnce(&mut J) -> T) -> Kq<(J, T)> {
    let d = tep::json_de_sua(&ban_do.join(crate::duong_dan::BAN_DO_BO_FILE))?;
    let mut cfg = bo_ban_do_tu(&J::Tu(d), &thu_muc_co_to(ban_do));
    let kq = ham(&mut cfg);
    ghi_bo_ban_do(&cfg, ban_do)?;
    Ok((cfg, kq))
}
