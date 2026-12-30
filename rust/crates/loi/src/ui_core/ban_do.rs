//! Trang Bản đồ (ui/core/ban_do.py): bộ xã cũ ↔ tờ 2 cấp, ghép thửa với kết quả Bước 1 và quy chủ, so hai bộ, GeoJSON, nhãn tờ.
//! Đọc tờ JSON, DGN, file phân loại và cấu hình bộ ở lại Python.

use std::borrow::Cow;
use std::collections::{HashMap, HashSet};

use crate::chu::{chuan_hoa_ten, chuan_tdp, khong_dau_gon};
use crate::gia::{Tu, V};
use crate::hinh_hoc::{Diem, diem_trong_da_giac, tam};
use crate::loi::{Kq, Loi, khong_chac};
use crate::py::{self, cat};
use crate::to::{khoa_sap_to_thua, make_key};
use crate::ui_core::gio::thanh_tap;
use crate::ui_core::o::{self, Dict, chi_chu, dat, get, get_chu, muc_luc, nguyen, o as lay_o, o_chu, tu};

const LECH_DIEN_TICH_M2: f64 = 1.0;
const LECH_DIEN_TICH_TY_LE: f64 = 0.01;
/// m: tâm thửa dịch quá mức này coi là ranh khác
const DICH_TAM_M: f64 = 0.5;
const MA_HE_THONG: [&str; 2] = ["raw", "sao_luu"];
const QUY_CHU_SHEETS: [&str; 3] = ["Đất ở - Chưa có chủ", "NN - Chưa có chủ", "Đất khác"];

fn mau_trang_thai(tt: &str) -> &'static str {
    match tt {
        "Đã xác minh" => "#2962ff",
        "Có chủ" => "#00c853",
        "Chưa có chủ" => "#ff9100",
        "Đất UBND" => "#aa00ff",
        "Cần rà soát" => "#e91e63",
        "Khác" => "#8d6e63",
        "Không có trong danh sách phân loại" => "#9e9e9e",
        _ => "#cfd8dc", // TDP khác
    }
}

/// `config.normalize_tdp(v)`
fn tdp(v: &V) -> Kq<String> {
    Ok(chuan_tdp(&o::chu_none(v)?))
}

// ---------------------------------------------------------------- bộ bản đồ
/// `ban_do.ma_bo_tu_ten`; Loi::GiaTri: tên không có chữ / số
pub fn ma_bo_tu_ten(ten: &str, da_co: &[&str]) -> Kq<String> {
    let ma = chuan_hoa_ten(ten);
    let goc = py::cat_chu(ma.get(..40).unwrap_or(&ma), "_").to_string();
    if goc.is_empty() {
        return Err(Loi::GiaTri("Tên bộ phải có ít nhất một chữ hoặc số".to_string()));
    }
    let (mut ma, mut i) = (goc.clone(), 2);
    while da_co.contains(&ma.as_str()) || MA_HE_THONG.contains(&ma.as_str()) {
        ma = format!("{goc}_{i}");
        i += 1;
    }
    Ok(ma)
}

/// Các mục 'xa_cu' của bảng quy đổi tờ.
fn muc_xa_cu(quy_doi: &V) -> Kq<&[V]> {
    if !quy_doi.co() {
        return Ok(&[]);
    }
    tu(quy_doi)?.lay("xa_cu").map_or(Ok(&[]), V::ds)
}

/// `ban_do.xa_cu_cua_bo` → [(mã bộ, mục xã cũ)]; một xã cũ nhiều mục (nhiều khoảng tờ) thì mục ĐẦU TIÊN
pub fn xa_cu_cua_bo<'a>(bo: &'a Tu, quy_doi: &'a V) -> Kq<Vec<(&'a str, Option<&'a V>)>> {
    let mut muc: Dict<&V> = Dict::default();
    for m in muc_xa_cu(quy_doi)? {
        let ten = o_chu(tu(m)?, "ten")?;
        if !muc.co(ten) {
            muc.dat(ten, m);
        }
    }
    let mut khoa: Vec<(String, &V)> = muc.ds.iter().map(|(t, m)| (chuan_hoa_ten(t), *m)).collect();
    khoa.sort_by_key(|x| std::cmp::Reverse(x.0.len())); // tên dài xét trước
    let mut ra = Vec::new();
    for (ma, b) in &tu(lay_o(bo, "bo")?)?.0 {
        let b = tu(b)?;
        let m = match b.lay("xa_cu") {
            Some(x) => x.chu().and_then(|t| muc.lay(t)).copied(),
            None => {
                let ten = get(b, "ten");
                let ten = chuan_hoa_ten(&if ten.co() { ten.str()? } else { ma.to_string() });
                let khop = |k: &str| ten.strip_prefix(k).is_some_and(|s| s.is_empty() || s.starts_with('_'));
                khoa.iter().find(|x| khop(&x.0)).map(|x| x.1)
            }
        };
        ra.push((ma.as_ref(), m));
    }
    Ok(ra)
}

/// `ban_do.to_hai_cap` → {tờ 2 cấp: [{'bo', 'to_cu', 'xa_cu'}]}; một xã cũ nhiều khoảng tờ thì xét từng khoảng
pub fn to_hai_cap(bo: &Tu, theo_bo: &Tu, quy_doi: &V) -> Kq<V> {
    let mut cac_muc: Dict<Vec<&V>> = Dict::default();
    for m in muc_xa_cu(quy_doi)? {
        cac_muc.mac_dinh(o_chu(tu(m)?, "ten")?, Vec::new).push(m);
    }
    let mut ra: Dict<Vec<V>> = Dict::default();
    for (ma, m0) in xa_cu_cua_bo(bo, quy_doi)? {
        let Some(m0) = m0.filter(|m| m.co()) else { continue };
        let ten = lay_o(tu(m0)?, "ten")?.clone();
        let ds_mac_dinh = [m0];
        let ds: &[&V] = match cac_muc.lay(ten.chu().unwrap_or("")) {
            Some(ds) if !ds.is_empty() => ds,
            _ => &ds_mac_dinh,
        };
        for t in theo_bo.lay(ma).map_or(Ok(&[][..]), V::ds)? {
            let t = t.str()?;
            let mut moi = t.clone();
            if py::isdigit(&t) {
                let n = o::int_chu(&t)?;
                for m in ds {
                    let m = tu(m)?;
                    if (nguyen(lay_o(m, "to_tu")?)?..=nguyen(lay_o(m, "to_den")?)?).contains(&n) {
                        moi = o::cong_so(n, o::nguyen_hoac(get(m, "cong"))?)?.to_string();
                        break;
                    }
                }
            }
            let mut d = Tu::default();
            d.dat("bo", ma);
            d.dat("to_cu", t);
            d.dat("xa_cu", ten.clone());
            ra.mac_dinh(&moi, Vec::new).push(V::Tu(d));
        }
    }
    let mut kq = Dict::default();
    for (k, v) in ra.ds {
        kq.dat(&k, V::Ds(v));
    }
    Ok(kq.v())
}

/// `ban_do.to_doi_thua` (set)
pub fn to_doi_thua(quy_doi: &V) -> Kq<V> {
    let mut ds = Vec::new();
    for m in muc_xa_cu(quy_doi)? {
        for t in tu(m)?.lay("to_doi_thua").map_or(Ok(&[][..]), V::ds)? {
            ds.push(t.str()?);
        }
    }
    Ok(thanh_tap(
        o::bo_trung(ds.iter().map(String::as_str)).into_iter().map(V::from).collect(),
    ))
}

/// Ô của Bước 1: None / NaN → ''.
fn o_bang(v: &V) -> Kq<String> {
    match v.that() {
        V::Thuc(x) if x.is_nan() => Ok(String::new()),
        v => o::chu_none(v),
    }
}

/// `ban_do.ma_to_thua`
pub fn ma_to_thua(so_to: &V, so_thua: &V) -> Kq<String> {
    if so_thua.rong() {
        return Ok(String::new());
    }
    Ok(make_key(&o_bang(so_to)?, &o_bang(so_thua)?))
}

// ---------------------------------------------------------------- Bước 1 theo TDP, quy chủ
/// `ban_do.gop_gd1_theo_tdp`; cac = [(tdp, {Mã tờ-thửa: dòng})]
pub fn gop_gd1_theo_tdp(cac: &[(&V, &Tu)], tdp_chon: &V) -> Kq<V> {
    let chon = if tdp_chon.co() { Some(tdp(tdp_chon)?) } else { None };
    let mut ra: Dict<V> = Dict::default();
    let mut trung: Dict<Vec<V>> = Dict::default();
    for (t, ds) in cac {
        for (khoa, rec) in &ds.0 {
            let mut rec = tu(rec)?.clone();
            dat(&mut rec, "TDP", (*t).clone());
            if let Some(cu) = ra.lay(khoa) {
                let tdp_cu = get(tu(cu)?, "TDP").clone();
                let thay = match &chon {
                    Some(c) => tdp(t)? == *c && tdp(&tdp_cu)? != *c,
                    None => false,
                };
                trung.mac_dinh(khoa, || vec![tdp_cu]).push((*t).clone());
                if !thay {
                    continue;
                }
            }
            ra.dat(khoa, V::Tu(rec));
        }
    }
    for (khoa, ds) in trung.ds {
        let Some(V::Tu(rec)) = ra.lay(&khoa) else { continue };
        let mut rec = rec.clone();
        let mut con = Vec::new();
        for d in &ds {
            if !d.bang(get(&rec, "TDP"))? {
                con.push(if d.co() { d.str()? } else { "(chưa gắn TDP)".to_string() });
            }
        }
        let con = o::bo_trung(con.iter().map(String::as_str)).join(", ");
        dat(&mut rec, "Trùng TDP", con);
        ra.dat(&khoa, V::Tu(rec));
    }
    Ok(ra.v())
}

/// `ban_do.ngoai_pham_vi`
pub fn ngoai_pham_vi(rec: &V, tdp_chon: &V) -> Kq<bool> {
    if !tdp_chon.co() || !rec.co() {
        return Ok(false);
    }
    let t = get(tu(rec)?, "TDP");
    Ok(t.co() && tdp(t)? != tdp(tdp_chon)?)
}

/// `ban_do.phu_nhat_ky`
pub fn phu_nhat_ky(gd1: &Tu, moi: &Tu) -> Kq<V> {
    let moi = muc_luc(moi);
    let mut ra = Vec::with_capacity(gd1.0.len());
    for (khoa, r) in &gd1.0 {
        let phu = match moi.get(khoa.as_ref()) {
            Some(d) if !r.rong() => Some((tu(d)?, tu(r)?)),
            _ => None,
        };
        let Some((d, cu)) = phu else {
            ra.push((khoa.clone(), r.clone()));
            continue;
        };
        let (t, t_cu) = (get(d, "TDP"), get(cu, "TDP"));
        let mut r = cu.clone();
        if !(t.co() && t_cu.co() && tdp(t)? != tdp(t_cu)?) {
            for c in ["Tên chủ", "Ghi chú", "Thông tin chủ", "Trạng thái đơn", "In lại", "Ghi chú đơn"] {
                if let Some(v) = d.lay(c) {
                    dat(&mut r, c, v.clone());
                }
            }
        }
        ra.push((khoa.clone(), V::Tu(r)));
    }
    Ok(V::Tu(Tu(ra)))
}

fn mot_cap_nhat(d: &Tu) -> Option<V> {
    (d.lay("Tên chủ").is_some() || d.lay("Ghi chú").is_some()).then(|| {
        let mut x = Tu::default();
        x.dat("Chủ sử dụng xác minh", get_chu(d, "Tên chủ"));
        x.dat("Ghi chú", get_chu(d, "Ghi chú"));
        x.dat("Cập nhật lúc", get_chu(d, "Thời điểm"));
        V::Tu(x)
    })
}

/// `ban_do.cap_nhat_tu_nhat_ky`
pub fn cap_nhat_tu_nhat_ky(moi: &Tu) -> Kq<Dict<V>> {
    let mut ra = Dict::default();
    for (khoa, d) in &moi.0 {
        if let Some(x) = mot_cap_nhat(tu(d)?) {
            ra.dat(khoa, x);
        }
    }
    Ok(ra)
}

/// `ban_do.cap_nhat_may`
pub fn cap_nhat_may(moi: &Tu, ngoai: &Tu, gd1: &Tu) -> Kq<V> {
    let mut ra = cap_nhat_tu_nhat_ky(moi)?;
    let co: HashSet<&str> = gd1.0.iter().map(|x| x.0.as_ref()).collect();
    for (k, v) in cap_nhat_tu_nhat_ky(ngoai)?.ds {
        if !co.contains(k.as_str()) {
            ra.dat(&k, v);
        }
    }
    Ok(ra.v())
}

// ---------------------------------------------------------------- ghép
/// `2_gcn_tracker.chuan_so`
fn chuan_so(v: &V) -> Kq<String> {
    let s = o_bang(v)?;
    let s = cat(&s);
    let s = s.strip_suffix(".0").filter(|t| py::isdigit(t)).unwrap_or(s);
    Ok(py::nfc(s).into_owned())
}

/// `ban_do.trang_thai`
pub fn trang_thai(rec: &V, cn: &V, tdp_chon: &V) -> Kq<&'static str> {
    if ngoai_pham_vi(rec, tdp_chon)? {
        return Ok("TDP khác");
    }
    if cn.co() && chuan_so(get(tu(cn)?, "Xác minh chủ"))? == "Đã xác minh" {
        return Ok("Đã xác minh");
    }
    if rec.rong() {
        return Ok("Không có trong danh sách phân loại");
    }
    let rec = tu(rec)?;
    if get(rec, "Lý do rà soát").co() {
        return Ok("Cần rà soát");
    }
    let nguon = get(rec, "Sheet nguồn");
    let nguon = if nguon.co() { chi_chu(nguon)? } else { "" };
    Ok(if nguon.contains("Chưa có chủ") {
        "Chưa có chủ"
    } else if nguon.contains("Có chủ") {
        "Có chủ"
    } else if nguon.contains("UBND") {
        "Đất UBND"
    } else {
        "Khác"
    })
}

/// `ban_do.ghep`
pub fn ghep<'a>(to_json: &Tu, gd1: &'a Tu, cap_nhat: &'a Tu, tdp_chon: &V) -> Kq<Vec<V>> {
    let so_to = lay_o(to_json, "to")?;
    let (gd1, cap_nhat) = (muc_luc(gd1), muc_luc(cap_nhat));
    let tra = |d: &HashMap<&str, &'a V>, k: &str| d.get(k).copied().filter(|_| !k.is_empty()).unwrap_or(&V::Rong);
    let mut ra = Vec::new();
    for t in lay_o(to_json, "thua")?.ds()? {
        let t = tu(t)?;
        let khoa = ma_to_thua(so_to, lay_o(t, "so_thua")?)?;
        let (rec, cn) = (tra(&gd1, &khoa), tra(&cap_nhat, &khoa));
        let tt = trang_thai(rec, cn, tdp_chon)?;
        let (r, c) = (o::tu_hoac(rec)?, o::tu_hoac(cn)?);
        let chu = get_chu(r, "Tên chủ");
        let chu = if chu.co() { chu } else { get_chu(r, "Thông tin chủ") };
        let mut x = t.clone();
        for (k, v) in [
            ("to", so_to.clone()),
            ("ma_to_thua", V::Chu(khoa.clone())),
            ("trang_thai", V::from(tt)),
            ("mau", V::from(mau_trang_thai(tt))),
            ("tdp", get_chu(r, "TDP")),
            ("trung_tdp", get_chu(r, "Trùng TDP")),
            ("sheet_nguon", get_chu(r, "Sheet nguồn")),
            ("ly_do_ra_soat", get_chu(r, "Lý do rà soát")),
            ("chu_gd1", chu),
            ("loai_dat_gd1", get_chu(r, "Mã loại đất")),
            ("ten_loai_dat_gd1", get_chu(r, "Tên loại đất")),
            ("dien_tich_gd1", get_chu(r, "Diện tích")),
            ("dia_chi_gd1", get_chu(r, "Địa chỉ thửa đất chi tiết")),
            ("da_cap_nhat", V::Dung(cn.co())),
            ("chu_xac_minh", get_chu(c, "Chủ sử dụng xác minh")),
            ("xac_minh", get_chu(c, "Xác minh chủ")),
            ("tinh_trang_gcn", get_chu(c, "Tình trạng cấp GCN")),
            ("dien_thoai", get_chu(c, "Số điện thoại")),
            ("ghi_chu_cap_nhat", get_chu(c, "Ghi chú")),
            ("cap_nhat_luc", get_chu(c, "Cập nhật lúc")),
            ("trang_thai_don", get_chu(r, "Trạng thái đơn")),
            ("in_lai", get_chu(r, "In lại")),
            ("ghi_chu_don", get_chu(r, "Ghi chú đơn")),
        ] {
            dat(&mut x, k, v);
        }
        ra.push(V::Tu(x));
    }
    Ok(ra)
}

/// Sắp theo tờ, thửa; mã lặp giữ thứ tự.
fn sap_theo_ma(mut ds: Vec<(String, V)>) -> Kq<Vec<V>> {
    let mut co = Vec::with_capacity(ds.len());
    for (ma, v) in ds.drain(..) {
        co.push((khoa_sap_to_thua(&ma)?, v));
    }
    co.sort_by(|a, b| a.0.cmp(&b.0));
    Ok(co.into_iter().map(|x| x.1).collect())
}

/// `ban_do.danh_sach_quy_chu`
pub fn danh_sach_quy_chu(gd1: &Tu, cap_nhat: &Tu, tdp_chon: &V, tu_ban_do: &HashSet<&str>) -> Kq<Vec<V>> {
    let cap_nhat = muc_luc(cap_nhat);
    let mut ra = Vec::new();
    for (khoa, rec) in &gd1.0 {
        let r = tu(rec)?;
        let sheet = o::hoac_chu(get(r, "Sheet nguồn"));
        let Some(ten) = sheet.chu().filter(|s| QUY_CHU_SHEETS.contains(s)) else {
            continue;
        };
        let co_chu = get(r, "Tên chủ").co() || get(r, "Thông tin chủ").co();
        if ngoai_pham_vi(rec, tdp_chon)? || (ten == "Đất khác" && co_chu && !tu_ban_do.contains(khoa.as_ref())) {
            continue;
        }
        let cn = cap_nhat.get(khoa.as_ref()).map_or(Ok(o::TRONG), |v| o::tu_hoac(v))?;
        let chu = o::hoac_chu(get(r, "Tên chủ"));
        let da = chu.co();
        let mut d = Tu::default();
        d.dat("Mã tờ-thửa", khoa.as_ref());
        d.dat("Tờ", get_chu(r, "Số tờ bản đồ"));
        d.dat("Thửa", get_chu(r, "Số thứ tự thửa đất"));
        d.dat("TDP", get_chu(r, "TDP"));
        d.dat("Loại đất", get_chu(r, "Mã loại đất"));
        d.dat("Diện tích", get_chu(r, "Diện tích"));
        d.dat("Sheet", sheet);
        d.dat("Chủ xác minh", chu);
        d.dat("Xác minh", o::hoac_chu(get(cn, "Xác minh chủ")));
        d.dat("Cập nhật lúc", o::hoac_chu(get(cn, "Cập nhật lúc")));
        d.dat("Đã quy chủ", da);
        ra.push((khoa.to_string(), V::Tu(d)));
    }
    sap_theo_ma(ra)
}

/// Một thửa đem tìm: mã tờ-thửa, tên (chủ xác minh, Tên chủ, Thông tin chủ) và chỗ lấy loại đất, diện tích, TDP khi khớp.
pub type ThuaTim<'a, R> = (Cow<'a, str>, [Cow<'a, str>; 3], R);

/// `ban_do.tim_theo_chu`; `thua` = thửa Bước 1 rồi thửa ngoài danh sách có tên quy chủ → (dòng, tổng số khớp)
pub fn tim_theo_chu<'a, R, E: From<Loi>>(
    thua: impl Iterator<Item = Result<ThuaTim<'a, R>, E>>,
    chuoi: &str,
    toi_da: usize,
    chi_tiet: impl Fn(&R) -> Result<[V; 6], E>,
) -> Result<(Vec<V>, i64), E> {
    let khoa = khong_dau_gon(chuoi);
    let tu: Vec<&str> = py::cac_tu(&khoa).collect();
    if tu.is_empty() {
        return Ok((Vec::new(), 0));
    }
    let mut khop = Vec::new();
    for t in thua {
        let (ma, ten, r) = t?;
        let goc = khong_dau_gon(&ten.join(" "));
        if tu.iter().all(|x| goc.contains(x)) {
            khop.push((khoa_sap_to_thua(&ma)?, ma, ten, r));
        }
    }
    khop.sort_by(|a, b| a.0.cmp(&b.0));
    let n = i64::try_from(khop.len()).unwrap_or(i64::MAX);
    let mut ra = Vec::new();
    for (_, ma, ten, r) in khop.into_iter().take(toi_da) {
        let (so_to, so_thua) = ma.split_once('_').unwrap_or((&ma, ""));
        let mut d = Tu::default();
        d.dat("ma", ma.as_ref());
        d.dat("to", so_to);
        d.dat("thua", so_thua);
        d.dat("chu", ten.iter().find(|x| !x.is_empty()).map_or("", |x| x.as_ref()));
        for (k, v) in ["loai_dat", "dien_tich", "tdp", "trang_thai_don", "in_lai", "ghi_chu_don"]
            .into_iter()
            .zip(chi_tiet(&r)?)
        {
            d.dat(k, v);
        }
        ra.push(V::Tu(d));
    }
    Ok((ra, n))
}

/// `ban_do.tim_xu_dong`: xứ đồng khớp mọi từ (không dấu) trong [(tờ hiện, [{'ten','tam'}])], trùng (tờ, khóa tên) lấy mục đầu.
pub fn tim_xu_dong(cac_to: &[(String, V)], chuoi: &str, toi_da: usize) -> Kq<V> {
    let khoa = khong_dau_gon(chuoi);
    let tu: Vec<&str> = py::cac_tu(&khoa).collect();
    if tu.is_empty() {
        return Ok(V::Ds(Vec::new()));
    }
    let mut thay = std::collections::HashSet::new();
    let mut ra = Vec::new();
    for (to, ds) in cac_to {
        for e in ds.ds()? {
            let ten = match e.lay("ten") {
                Some(v) if v.co() => v.str()?,
                _ => String::new(),
            };
            if !tu.iter().all(|t| khong_dau_gon(&ten).contains(t)) {
                continue;
            }
            if !thay.insert((to.clone(), khoa_xu_dong(&ten))) {
                continue;
            }
            let tam = match e.lay("tam") {
                Some(v) if v.co() => v.clone(),
                _ => V::Ds(Vec::new()),
            };
            let mut d = Tu::default();
            d.dat("ten", ten.as_str());
            d.dat("to", to.as_str());
            d.dat("tam", tam);
            ra.push(((khoa_sap_to_thua(&format!("{to}_0"))?, khong_dau_gon(&ten)), V::Tu(d)));
        }
    }
    ra.sort_by(|a, b| a.0.cmp(&b.0));
    Ok(V::Ds(ra.into_iter().take(toi_da).map(|(_, v)| v).collect()))
}

/// Trần từ riêng của chỉ mục từ tim-chu (trung_tam/ban_do.TIM_TU_RIENG_TOI_DA): quá trần theo tỉ lệ mục thì quét thẳng.
const TIM_TU_RIENG_TOI_DA: usize = 1024;

/// Chỉ mục từ của các chuỗi đã bỏ dấu (trung_tam/ban_do._chi_muc_tu): [(từ riêng, [vị trí mục])], mỗi mục một lần cho
/// mỗi từ riêng của nó, vị trí tăng dần. Từ của truy vấn không chứa khoảng trắng nên nó là chuỗi con của một chuỗi bỏ
/// dấu khi và chỉ khi nó là chuỗi con của một từ riêng trong chuỗi đó — mỗi lượt gõ chỉ quét từ riêng (tên người/xứ
/// đồng: vài trăm–vài nghìn) thay vì cả ~15.600 tên, rồi giao các danh sách vị trí. Từ riêng quá nhiều so với số mục
/// (tên tự do gần như không lặp) thì `None`: quét thẳng như trước, không chậm hơn đường cũ (#1221/#1235).
fn chi_muc_tu(goc_ds: &[&str]) -> Option<Vec<(String, Vec<u32>)>> {
    if goc_ds.len() > u32::MAX as usize {
        return None;
    }
    let mut chi: HashMap<String, Vec<u32>> = HashMap::new();
    for (i, goc) in goc_ds.iter().enumerate() {
        let mut ws: Vec<&str> = py::cac_tu(goc).collect();
        ws.sort_unstable();
        ws.dedup();
        for w in ws {
            chi.entry(w.to_string()).or_default().push(i as u32);
        }
    }
    (chi.len() <= TIM_TU_RIENG_TOI_DA.max(goc_ds.len() / 2)).then(|| chi.into_iter().collect())
}

/// Tập vị trí mục mà chuỗi bỏ dấu chứa mọi từ của truy vấn, qua [`chi_muc_tu`] (trung_tam/ban_do._vi_tri_khop); rỗng
/// khi một từ không khớp từ riêng nào. Giao bắt đầu từ tập ứng viên nhỏ nhất.
fn vi_tri_khop(chi_tu: &[(String, Vec<u32>)], tu: &[&str]) -> HashSet<u32> {
    let mut cac: Vec<HashSet<u32>> = Vec::with_capacity(tu.len());
    for t in tu {
        let mut s = HashSet::new();
        for (w, vi_tri) in chi_tu {
            if w.contains(t) {
                s.extend(vi_tri.iter().copied());
            }
        }
        if s.is_empty() {
            return HashSet::new();
        }
        cac.push(s);
    }
    let Some(nho) = cac.iter().min_by_key(|s| s.len()) else {
        return HashSet::new();
    };
    nho.iter().copied().filter(|i| cac.iter().all(|s| s.contains(i))).collect()
}

/// Từ của truy vấn đã bỏ dấu, khử trùng lặp (lặp từ không đổi kết quả chứa-mọi-từ).
fn tu_truy_van(khoa: &str) -> Vec<&str> {
    let mut thay = HashSet::new();
    py::cac_tu(khoa).filter(|t| thay.insert(*t)).collect()
}

/// Một mục chỉ mục tìm theo tên chủ: tên đã bỏ dấu + dòng kết quả như [`tim_theo_chu`] dựng.
pub type MucTim = (String, V);

/// Chỉ mục tìm theo tên chủ: mục đã xếp theo tờ, thửa + chỉ mục từ của tên bỏ dấu (`None` = quét thẳng).
pub struct ChiMucTim {
    ds: Vec<MucTim>,
    tu: Option<Vec<(String, Vec<u32>)>>,
}

/// Chỉ mục tìm theo tên chủ (trung_tam/ban_do._chi_muc_tim): bỏ dấu + xếp theo tờ, thửa một lần theo mốc dữ liệu ghép,
/// mỗi lượt gõ chỉ quét từ riêng thay vì bỏ dấu tên cả ~15.600 thửa rồi xếp lại.
pub fn chi_muc_tim<'a, R, E: From<Loi>>(
    thua: impl Iterator<Item = Result<ThuaTim<'a, R>, E>>,
    chi_tiet: impl Fn(&R) -> Result<[V; 6], E>,
) -> Result<ChiMucTim, E> {
    let mut muc = Vec::new();
    for t in thua {
        let (ma, ten, r) = t?;
        let (so_to, so_thua) = ma.split_once('_').unwrap_or((&ma, ""));
        let mut d = Tu::default();
        d.dat("ma", ma.as_ref());
        d.dat("to", so_to);
        d.dat("thua", so_thua);
        d.dat("chu", ten.iter().find(|x| !x.is_empty()).map_or("", |x| x.as_ref()));
        for (k, v) in ["loai_dat", "dien_tich", "tdp", "trang_thai_don", "in_lai", "ghi_chu_don"]
            .into_iter()
            .zip(chi_tiet(&r)?)
        {
            d.dat(k, v);
        }
        muc.push((khoa_sap_to_thua(&ma)?, khong_dau_gon(&ten.join(" ")), V::Tu(d)));
    }
    muc.sort_by(|a, b| a.0.cmp(&b.0));
    let ds: Vec<MucTim> = muc.into_iter().map(|(_, goc, d)| (goc, d)).collect();
    let tu = chi_muc_tu(&ds.iter().map(|(goc, _)| goc.as_str()).collect::<Vec<_>>());
    Ok(ChiMucTim { ds, tu })
}

/// Tìm trong [`chi_muc_tim`]: như [`tim_theo_chu`] (chỉ mục đã xếp sẵn nên thứ tự giữ nguyên).
pub fn tim_trong_chi_muc(muc: &ChiMucTim, chuoi: &str, toi_da: usize) -> (Vec<V>, i64) {
    let khoa = khong_dau_gon(chuoi);
    let tu = tu_truy_van(&khoa);
    if tu.is_empty() {
        return (Vec::new(), 0);
    }
    let khop: Vec<&V> = match &muc.tu {
        Some(chi_tu) => {
            let mut vi_tri: Vec<u32> = vi_tri_khop(chi_tu, &tu).into_iter().collect();
            vi_tri.sort_unstable();
            vi_tri.iter().map(|&i| &muc.ds[i as usize].1).collect()
        }
        None => muc
            .ds
            .iter()
            .filter(|(goc, _)| tu.iter().all(|t| goc.contains(t)))
            .map(|(_, d)| d)
            .collect(),
    };
    let n = i64::try_from(khop.len()).unwrap_or(i64::MAX);
    (khop.into_iter().take(toi_da).cloned().collect(), n)
}

/// Một mục chỉ mục xứ đồng: tên đã bỏ dấu, khóa khử trùng (tờ, khóa tên), khóa xếp tờ tính sẵn (`None` khi số tờ quá
/// dài — chỉ báo lỗi nhuong lúc mục thật sự khớp, như trước), dòng kết quả như [`tim_xu_dong`] dựng.
pub type MucXuDong = (String, (String, String), Option<(i64, String, i64, String)>, V);

/// Chỉ mục xứ đồng: mục theo thứ tự gốc + chỉ mục từ của tên bỏ dấu (`None` = quét thẳng).
pub struct ChiMucXuDong {
    ds: Vec<MucXuDong>,
    tu: Option<Vec<(String, Vec<u32>)>>,
}

/// Chỉ mục xứ đồng (trung_tam/ban_do._chi_muc_xu_dong): bỏ dấu + khóa xếp tính một lần lúc dựng nhớ đệm; khử trùng/xếp
/// vẫn lúc tìm như [`tim_xu_dong`] (trùng lấy mục đầu trong số mục khớp).
pub fn chi_muc_xu_dong(cac_to: &[(String, V)]) -> Kq<ChiMucXuDong> {
    let mut muc = Vec::new();
    for (to, ds) in cac_to {
        for e in ds.ds()? {
            let ten = match e.lay("ten") {
                Some(v) if v.co() => v.str()?,
                _ => String::new(),
            };
            let tam = match e.lay("tam") {
                Some(v) if v.co() => v.clone(),
                _ => V::Ds(Vec::new()),
            };
            let mut d = Tu::default();
            d.dat("ten", ten.as_str());
            d.dat("to", to.as_str());
            d.dat("tam", tam);
            let khoa_sap = khoa_sap_to_thua(&format!("{to}_0")).ok();
            muc.push((khong_dau_gon(&ten), (to.clone(), khoa_xu_dong(&ten)), khoa_sap, V::Tu(d)));
        }
    }
    let tu = chi_muc_tu(&muc.iter().map(|(goc, _, _, _)| goc.as_str()).collect::<Vec<_>>());
    Ok(ChiMucXuDong { ds: muc, tu })
}

/// [`tim_xu_dong`] trên [`chi_muc_xu_dong`].
pub fn tim_xu_dong_chi_muc(muc: &ChiMucXuDong, chuoi: &str, toi_da: usize) -> Kq<V> {
    let khoa = khong_dau_gon(chuoi);
    let tu = tu_truy_van(&khoa);
    if tu.is_empty() {
        return Ok(V::Ds(Vec::new()));
    }
    let vi_tri: Vec<usize> = match &muc.tu {
        Some(chi_tu) => {
            let mut v: Vec<usize> = vi_tri_khop(chi_tu, &tu).into_iter().map(|i| i as usize).collect();
            v.sort_unstable();
            v
        }
        None => (0..muc.ds.len()).collect(),
    };
    let mut thay = HashSet::new();
    let mut ra: Vec<usize> = Vec::new();
    for i in vi_tri {
        let (goc, khoa_trung, khoa_sap, _) = &muc.ds[i];
        if thay.contains(khoa_trung) || (muc.tu.is_none() && !tu.iter().all(|t| goc.contains(t))) {
            continue;
        }
        if khoa_sap.is_none() {
            return khong_chac("số quá dài");
        }
        thay.insert(khoa_trung);
        ra.push(i);
    }
    ra.sort_by(|&a, &b| {
        let (ga, _, ka, _) = &muc.ds[a];
        let (gb, _, kb, _) = &muc.ds[b];
        (ka, ga).cmp(&(kb, gb))
    });
    Ok(V::Ds(ra.into_iter().take(toi_da).map(|i| muc.ds[i].3.clone()).collect()))
}

/// Cột của ba tên và của chi tiết trong [`tim_theo_chu`].
pub const COT_TEN: [&str; 3] = ["Chủ sử dụng xác minh", "Tên chủ", "Thông tin chủ"];
pub const COT_CHI_TIET: [&str; 6] = ["Mã loại đất", "Diện tích", "TDP", "Trạng thái đơn", "In lại", "Ghi chú đơn"];

/// Thửa cho [`tim_theo_chu`] từ dict của bản Python.
pub fn thua_tim<'a>(gd1: &'a Tu, cap_nhat: &'a Tu) -> impl Iterator<Item = Kq<ThuaTim<'a, &'a Tu>>> {
    let (co, cn) = (muc_luc(gd1), muc_luc(cap_nhat));
    let ngoai: Vec<&str> = cap_nhat.0.iter().map(|x| x.0.as_ref()).filter(|k| !co.contains_key(k)).collect();
    let cac = gd1.0.iter().map(|(k, r)| (k.as_ref(), Some(r)));
    cac.chain(ngoai.into_iter().map(|k| (k, None))).map(move |(ma, r)| {
        let r = r.map_or(Ok(o::TRONG), tu)?;
        let c = match cn.get(ma) {
            Some(v) => o::tu_hoac(v)?,
            None => o::TRONG,
        };
        let chu = |d: &'a Tu, k: &str| {
            let v = get(d, k);
            if v.co() {
                chi_chu(v).map(Cow::Borrowed)
            } else {
                Ok(Cow::Borrowed(""))
            }
        };
        let [k0, k1, k2] = COT_TEN;
        Ok((Cow::Borrowed(ma), [chu(c, k0)?, chu(r, k1)?, chu(r, k2)?], r))
    })
}

/// Loại đất, diện tích, TDP, trạng thái đơn của thửa (mỗi ô `or ''`).
pub fn chi_tiet(r: &&Tu) -> Kq<[V; 6]> {
    Ok(COT_CHI_TIET.map(|k| o::hoac_chu(get(r, k))))
}

// ---------------------------------------------------------------- hai bộ bản đồ
fn vong(v: &V) -> Kq<Vec<Diem>> {
    let mot = |p: &V| match p.ds()? {
        [x, y] => match (o::so(x), o::so(y)) {
            (Some(x), Some(y)) => Ok([x, y]),
            _ => khong_chac("tọa độ không phải số"),
        },
        _ => khong_chac("điểm phải có hai tọa độ"),
    };
    v.ds()?.iter().map(mot).collect()
}

/// `or '—'` khi ghép vào câu.
fn hoac_gach(v: &V) -> Kq<String> {
    if v.co() { v.str() } else { Ok("—".to_string()) }
}

/// `ban_do._khac_nhau`: lý do thửa a (bộ chính) khác thửa b (bộ phụ)
pub fn khac_nhau(a: &Tu, b: &Tu) -> Kq<Vec<String>> {
    let mut ly_do = Vec::new();
    let (la, lb) = (get(a, "ma_loai_dat"), get(b, "ma_loai_dat"));
    if !o::hoac_chu(la).bang(&o::hoac_chu(lb))? {
        ly_do.push(format!("loại đất {} → {}", hoac_gach(lb)?, hoac_gach(la)?));
    }
    let (ca, cb) = (get(a, "chu"), get(b, "chu"));
    if tdp(ca)? != tdp(cb)? {
        ly_do.push(format!("chủ \"{}\" → \"{}\"", hoac_gach(cb)?, hoac_gach(ca)?));
    }
    let (da, db) = (get(a, "dien_tich_tinh"), get(b, "dien_tich_tinh"));
    let mut lech = false;
    if !da.rong() && !db.rong() {
        let (Some(x), Some(y)) = (o::so(da), o::so(db)) else {
            return khong_chac("diện tích không phải số");
        };
        let d = (x - y).abs();
        lech = d > LECH_DIEN_TICH_M2 && d > LECH_DIEN_TICH_TY_LE * x.max(y);
        if lech {
            ly_do.push(format!("diện tích {} → {} m²", py::dang_g(y), py::dang_g(x)));
        }
    }
    let (va, vb) = (get(a, "vn2000"), get(b, "vn2000"));
    if va.co() && vb.co() {
        let ([x1, y1], [x2, y2]) = (tam(&vong(va)?)?, tam(&vong(vb)?)?);
        let (dx, dy) = (x1 - x2, y1 - y2);
        if (dx * dx + dy * dy).sqrt() > DICH_TAM_M && !lech {
            ly_do.push("ranh khác (tâm dịch)".to_string());
        }
    }
    Ok(ly_do)
}

/// Khóa dict của số thửa.
fn khoa_so(v: &V) -> Kq<Option<String>> {
    match v.that() {
        V::Rong => Ok(None),
        V::So(n) => Ok(Some(n.to_string())),
        V::Chu(s) => Ok(Some(format!("\0{s}"))),
        _ => khong_chac("số thửa không phải số nguyên hay chuỗi"),
    }
}

fn so_khac(t: &Tu) -> Kq<String> {
    let ds = t.lay("so_khac").map_or(Ok(&[][..]), V::ds)?;
    Ok(ds.iter().map(V::str).collect::<Kq<Vec<_>>>()?.join(", "))
}

/// Kết quả `ghep_hai_bo`: 'doi_ung' của từng thửa (None của Python: `V::Rong`), vị trí thửa phụ không ghép được.
pub struct GhepHaiBo {
    pub chinh: Vec<V>,
    pub phu: Vec<V>,
    pub con: Vec<usize>,
}

/// `ban_do.ghep_hai_bo` (bản Python gắn 'doi_ung' vào từng thửa)
pub fn ghep_hai_bo(chinh: &[V], phu: &[V]) -> Kq<GhepHaiBo> {
    let mut theo_so: HashMap<String, usize> = HashMap::new();
    let mut vong_phu = Vec::new();
    for (i, u) in phu.iter().enumerate() {
        let u = tu(u)?;
        if let Some(k) = khoa_so(get(u, "so_thua"))? {
            theo_so.entry(k).or_insert(i);
        }
        let v = get(u, "vn2000");
        vong_phu.push(if v.co() { Some(vong(v)?) } else { None });
    }
    let mut ra = GhepHaiBo {
        chinh: Vec::new(),
        phu: vec![V::Rong; phu.len()],
        con: Vec::new(),
    };
    let mut con: Vec<bool> = vec![true; phu.len()];
    let mut tam_phu: Vec<Option<Diem>> = vec![None; phu.len()];
    for t in chinh {
        let t = tu(t)?;
        let so = khoa_so(get(t, "so_thua"))?.and_then(|k| theo_so.get(&k).copied());
        let mut m = so.map(|i| (i, "so"));
        let v = get(t, "vn2000");
        if m.is_none() && v.co() {
            let v = vong(v)?;
            let c = tam(&v)?;
            for (i, u) in vong_phu.iter().enumerate() {
                let Some(u) = u.as_ref().filter(|_| con.get(i) == Some(&true)) else {
                    continue;
                };
                let mut khop = diem_trong_da_giac(c, u);
                if !khop && let Some(o) = tam_phu.get_mut(i) {
                    let c_u = match o {
                        Some(x) => *x,
                        None => *o.insert(tam(u)?),
                    };
                    khop = diem_trong_da_giac(c_u, &v);
                }
                if khop {
                    m = Some((i, "vi_tri"));
                    break;
                }
            }
        }
        let Some((i, cach)) = m else {
            ra.chinh.push(V::Rong);
            continue;
        };
        if let Some(o) = con.get_mut(i) {
            *o = false;
        }
        let Some(u) = phu.get(i) else { continue };
        let u = tu(u)?;
        let khac = khac_nhau(t, u)?;
        let mut d = Tu::default();
        d.dat("so_thua", get(u, "so_thua").clone());
        d.dat("cach", cach);
        d.dat("khac", khac.clone());
        d.dat("chu", o::hoac_chu(get(u, "chu")));
        d.dat("ma_loai_dat", o::hoac_chu(get(u, "ma_loai_dat")));
        d.dat("dien_tich", get(u, "dien_tich").clone());
        d.dat("dien_tich_tinh", get(u, "dien_tich_tinh").clone());
        d.dat("so_khac", so_khac(u)?);
        d.dat("canh_bao", o::hoac_chu(get(u, "canh_bao")));
        ra.chinh.push(V::Tu(d));
        let mut d = Tu::default();
        d.dat("so_thua", get(t, "so_thua").clone());
        d.dat("cach", cach);
        d.dat("khac", khac);
        if let Some(o) = ra.phu.get_mut(i) {
            *o = V::Tu(d);
        }
    }
    ra.con = con.iter().enumerate().filter(|x| *x.1).map(|x| x.0).collect();
    Ok(ra)
}

// ---------------------------------------------------------------- GeoJSON
/// `v if v is not None else ''`
fn khong_none(v: &V) -> V {
    if v.rong() { V::from("") } else { v.clone() }
}

fn dac_trung(vong: Vec<V>, thuoc_tinh: Tu) -> V {
    let mut hinh = Tu::default();
    hinh.dat("type", "Polygon");
    hinh.dat("coordinates", vec![V::Ds(vong)]);
    let mut f = Tu::default();
    f.dat("type", "Feature");
    f.dat("geometry", V::Tu(hinh));
    f.dat("properties", V::Tu(thuoc_tinh));
    V::Tu(f)
}

fn bo_dac_trung(ds: Vec<V>) -> V {
    let mut g = Tu::default();
    g.dat("type", "FeatureCollection");
    g.dat("features", ds);
    V::Tu(g)
}

fn chu_thua(t: &Tu) -> Kq<V> {
    for k in ["chu_xac_minh", "chu_gd1", "chu"] {
        let v = lay_o(t, k)?;
        if v.co() {
            return Ok(v.clone());
        }
    }
    Ok(V::from(""))
}

/// tam_lon, tam_lat
fn tam_wgs84(t: &Tu) -> Kq<(V, V)> {
    match lay_o(t, "tam")?.ds()? {
        [lon, lat, ..] => Ok((lon.clone(), lat.clone())),
        _ => khong_chac("tâm thiếu tọa độ"),
    }
}

/// `ban_do.geojson`
pub fn geojson(thua: &[V], bo: &V) -> Kq<V> {
    let mut ra = Vec::new();
    for t in thua {
        let t = tu(t)?;
        let w = get(t, "wgs84");
        if !w.co() {
            continue;
        }
        let w = w.ds()?;
        let ds_diem = |p: &V| Ok(V::Ds(p.ds()?.to_vec()));
        let mut ring = w.iter().map(ds_diem).collect::<Kq<Vec<V>>>()?;
        if let Some(p) = w.first() {
            ring.push(ds_diem(p)?);
        }
        let doi_ung = get(t, "doi_ung");
        let khac = if doi_ung.co() { get(tu(doi_ung)?, "khac") } else { &V::Rong };
        let khac = if khac.co() { o::cac_chu(khac)?.join("; ") } else { String::new() };
        let (lon, lat) = tam_wgs84(t)?;
        let nguyen_ven = |k: &str| Ok::<V, Loi>(lay_o(t, k)?.clone());
        let hoac_trong = |k: &str| Ok::<V, Loi>(o::hoac_chu(lay_o(t, k)?));
        let dia_chi = lay_o(t, "dia_chi_gd1")?;
        let dia_chi = if dia_chi.co() { dia_chi.clone() } else { hoac_trong("dia_chi")? };
        let mut p = Tu::default();
        p.dat("bo", bo.clone());
        p.dat("doi_ung", doi_ung.clone());
        p.dat("khac", khac);
        p.dat("to", nguyen_ven("to")?);
        p.dat("so_thua", khong_none(lay_o(t, "so_thua")?));
        for k in ["ma_to_thua", "trang_thai", "mau"] {
            p.dat(k, nguyen_ven(k)?);
        }
        p.dat("tdp", get_chu(t, "tdp"));
        p.dat("trung_tdp", get_chu(t, "trung_tdp"));
        p.dat("chu", chu_thua(t)?);
        p.dat("chu_ban_do", hoac_trong("chu")?);
        p.dat("chu_gd1", hoac_trong("chu_gd1")?);
        p.dat("sheet_nguon", nguyen_ven("sheet_nguon")?);
        p.dat("ly_do_ra_soat", nguyen_ven("ly_do_ra_soat")?);
        p.dat("loai_dat", hoac_trong("ma_loai_dat")?);
        p.dat("loai_dat_gd1", hoac_trong("loai_dat_gd1")?);
        p.dat("ten_loai_dat_gd1", hoac_trong("ten_loai_dat_gd1")?);
        p.dat("dien_tich", khong_none(lay_o(t, "dien_tich")?));
        p.dat("dien_tich_tinh", nguyen_ven("dien_tich_tinh")?);
        p.dat("dien_tich_gd1", hoac_trong("dien_tich_gd1")?);
        p.dat("dia_chi", dia_chi);
        p.dat("so_khac", so_khac(t)?);
        p.dat("ghi_chu", get_chu(t, "ghi_chu"));
        p.dat("canh_bao", hoac_trong("canh_bao")?);
        p.dat("tam_lon", lon);
        p.dat("tam_lat", lat);
        for k in [
            "da_cap_nhat",
            "chu_xac_minh",
            "xac_minh",
            "tinh_trang_gcn",
            "dien_thoai",
            "ghi_chu_cap_nhat",
            "cap_nhat_luc",
            "trang_thai_don",
            "in_lai",
            "ghi_chu_don",
        ] {
            p.dat(k, nguyen_ven(k)?);
        }
        ra.push(dac_trung(ring, p));
    }
    Ok(bo_dac_trung(ra))
}

/// `ban_do.geojson_gon`
pub fn geojson_gon(thua: &[V]) -> Kq<V> {
    let mut ra = Vec::new();
    for t in thua {
        let t = tu(t)?;
        let w = get(t, "wgs84");
        if !w.co() {
            continue;
        }
        let mut ring = w.ds()?.to_vec();
        ring.extend(ring.first().cloned());
        let (lon, lat) = tam_wgs84(t)?;
        let nguyen_ven = |k: &str| Ok::<V, Loi>(lay_o(t, k)?.clone());
        let mut p = Tu::default();
        p.dat("to", nguyen_ven("to")?);
        p.dat("so_thua", khong_none(lay_o(t, "so_thua")?));
        for k in ["ma_to_thua", "trang_thai", "mau"] {
            p.dat(k, nguyen_ven(k)?);
        }
        p.dat("tdp", get_chu(t, "tdp"));
        p.dat("chu", chu_thua(t)?);
        p.dat("loai_dat", o::hoac_chu(lay_o(t, "ma_loai_dat")?));
        p.dat("dien_tich", khong_none(lay_o(t, "dien_tich")?));
        p.dat("dien_tich_tinh", nguyen_ven("dien_tich_tinh")?);
        p.dat("tam_lon", lon);
        p.dat("tam_lat", lat);
        p.dat("da_cap_nhat", nguyen_ven("da_cap_nhat")?);
        p.dat("cap_nhat_luc", nguyen_ven("cap_nhat_luc")?);
        ra.push(dac_trung(ring, p));
    }
    Ok(bo_dac_trung(ra))
}

// ---------------------------------------------------------------- nhãn tờ / bộ
/// `ban_do.ten_bo`
pub fn ten_bo(bo: &Tu, ma: &V) -> Kq<V> {
    let b = match ma.chu() {
        Some(m) => tu(lay_o(bo, "bo")?)?.lay(m),
        None => None,
    };
    if let Some(ten) = b.map(tu).transpose()?.and_then(|b| b.lay("ten")) {
        return Ok(ten.clone());
    }
    Ok(o::hoac_chu(ma))
}

/// `ban_do.so_to_json`
pub fn so_to_json(so_to: &V) -> Kq<V> {
    let s = so_to.str()?;
    Ok(if py::isdigit(&s) { V::So(o::int_chu(&s)?) } else { so_to.clone() })
}

/// `ban_do.to_2_cap`
pub fn to_2_cap(tj: &Tu, so_to: &V) -> Kq<Tu> {
    let mut ra = tj.clone();
    dat(&mut ra, "to", so_to_json(so_to)?);
    Ok(ra)
}

/// " · N thửa <TDP>"
fn duoi_tdp(t: &V, tdp: &V, so_thua_to: &Tu) -> Kq<String> {
    if !tdp.co() {
        return Ok(String::new());
    }
    let n = so_thua_to.lay(&t.str()?).unwrap_or(&V::So(0)).str()?;
    Ok(format!(" · {n} thửa {}", tdp.str()?))
}

/// `ban_do.nhan_to`
pub fn nhan_to(t: &V, bo: &Tu, theo_bo: &Tu, tdp: &V, so_thua_to: &Tu) -> Kq<String> {
    let cac = tu(lay_o(bo, "bo")?)?;
    let mut co = Vec::new();
    for (m, _) in &cac.0 {
        if o::trong_ds(t, crate::ui_core::gio::tap(lay_o(theo_bo, m)?)?)? {
            co.push(ten_bo(bo, &V::from(m.as_ref()))?.str()?);
        }
    }
    let phan = if cac.0.len() < 2 {
        String::new()
    } else if co.len() == cac.0.len() {
        format!(" (cả {} bộ)", co.len())
    } else {
        format!(" (chỉ {})", co.join(", "))
    };
    Ok(format!("{}{phan}{}", t.str()?, duoi_tdp(t, tdp, so_thua_to)?))
}

/// `ban_do.nhan_to_hai_cap`
pub fn nhan_to_hai_cap(t: &V, nguon: &[V], tdp: &V, so_thua_to: &Tu) -> Kq<String> {
    let Some(n) = nguon.first() else {
        return khong_chac("tờ không có nguồn");
    };
    let n = tu(n)?;
    let to_cu = lay_o(n, "to_cu")?;
    let cu = if to_cu.bang(t)? {
        String::new()
    } else {
        format!(" {}", to_cu.str()?)
    };
    Ok(format!(
        "{} · {}{cu}{}",
        t.str()?,
        lay_o(n, "xa_cu")?.str()?,
        duoi_tdp(t, tdp, so_thua_to)?
    ))
}

/// `ban_do.khung_bao_wgs84` → [[lat_min, lon_min], [lat_max, lon_max]]
pub fn khung_bao_wgs84(thua: &[V]) -> Kq<V> {
    // (số, giá trị gốc) nhỏ nhất / lớn nhất của lon, lat; bằng nhau giữ phần tử gặp trước
    let mut k: [[Option<(f64, &V)>; 2]; 2] = [[None; 2]; 2];
    for t in thua {
        for p in tu(t)?.lay("wgs84").map_or(Ok(&[][..]), V::ds)? {
            let [x, y, ..] = p.ds()? else {
                return khong_chac("điểm thiếu tọa độ");
            };
            for (o_truc, v) in k.iter_mut().zip([x, y]) {
                let Some(n) = o::so(v) else {
                    return khong_chac("tọa độ không phải số");
                };
                let [nho, lon] = o_truc;
                if nho.is_none_or(|c| n < c.0) {
                    *nho = Some((n, v));
                }
                if lon.is_none_or(|c| n > c.0) {
                    *lon = Some((n, v));
                }
            }
        }
    }
    let [[lon0, lon1], [lat0, lat1]] = k;
    let (Some(a), Some(b), Some(c), Some(d)) = (lat0, lon0, lat1, lon1) else {
        return Ok(V::Rong);
    };
    let cap = |x: (f64, &V), y: (f64, &V)| V::Ds(vec![x.1.clone(), y.1.clone()]);
    Ok(V::Ds(vec![cap(a, b), cap(c, d)]))
}

// ---------------------------------------------------------------- xứ đồng từ tên thửa (tờ cũ, chưa xuất lại)
/// Họ mở đầu tên người (`_HO_XD` của `ban_do.py`): tên bắt đầu bằng một họ này không phải xứ đồng.
const HO_XD: [&str; 13] = [
    "nguyễn", "trần", "lê", "phạm", "vũ", "đỗ", "đặng", "bùi", "hoàng", "ngô", "dương", "đinh", "lý",
];
/// Tiền tố xứ đồng, dài trước (`_XD` / `_TIEN_TO_XD`: `^(xứ đồng|đồng|xứ)\\b`).
const TIEN_TO_XD: [&str; 3] = ["xứ đồng", "đồng", "xứ"];

/// `ban_do._la_xu_dong`: giá trị thửa có phải tên xứ đồng không (quy tắc khảo sát 12/12/2026 trên 313 tờ Việt Yên):
/// bắt đầu bằng 'xứ đồng' / 'đồng' / 'xứ' hoặc đúng 'giữa đồng'; loại tên người mở đầu bằng họ thường.
fn la_xu_dong(v: &str) -> bool {
    let s = py::cat(v);
    if s.is_empty() {
        return false;
    }
    let low = s.to_lowercase();
    if HO_XD.iter().any(|h| low.starts_with(h)) {
        return false;
    }
    TIEN_TO_XD.iter().any(|t| py::dau_la_tu(&low, t)) || low == "giữa đồng"
}

/// `ban_do._khoa_xu_dong`: khóa gom tên xứ đồng — NFC, chữ thường, bỏ tiền tố 'xứ đồng' / 'đồng' / 'xứ', gộp khoảng trắng.
fn khoa_xu_dong(ten: &str) -> String {
    let gap = py::casefold(py::cat(ten));
    let s = py::nfc(&gap);
    let s: &str = match TIEN_TO_XD.iter().find(|t| py::dau_la_tu(&s, t)) {
        Some(t) => py::cat(&s[t.len()..]),
        None => s.as_ref(),
    };
    py::noi_tu(s)
}

/// `str(t.get(k) or '')`: thiếu / rỗng / None → ''; chuỗi → nguyên văn; kiểu khác mà có giá trị thật → KhongChac.
fn lay_chu(t: &Tu, k: &str) -> Kq<String> {
    let v = get(t, k);
    if !v.co() {
        return Ok(String::new());
    }
    match v.that() {
        V::Chu(s) => Ok(s.clone()),
        _ => khong_chac("ô không phải chuỗi"),
    }
}

/// Một nhóm tên xứ đồng đã gom: các dạng viết của tên, tổng có trọng số diện tích.
struct GomXd {
    ten: Vec<(String, usize)>,
    x: f64,
    y: f64,
    w: f64,
}

/// `ban_do.xu_dong_tu_thua` — tên xứ đồng từ thửa của tờ đã xuất → `[{'ten', 'tam', 'ranh': None}]`
/// (ranh None: chưa có ranh đa giác). Tên lấy từ ghi_chu (tách ';'), chu, dia_chi của thửa — cùng quy tắc
/// khảo sát 12/12/2026; gom theo khóa chuẩn hóa (hoa/thường + tiền tố); tên hiện là dạng viết thường gặp
/// nhất trong nhóm; tam = tâm có trọng số diện tích của các thửa mang tên (WGS84 [kinh độ, vĩ độ]); sắp xếp
/// theo khóa chuẩn hóa để thứ tự ổn định. Dùng khi tờ chưa có lớp xứ đồng từ bộ xuất (tờ xuất trước bản mới).
///
/// Khác bản Python, dữ liệu lạ thì [`Loi::KhongChac`] để người gọi dùng bản Python thay vì đoán: tâm không
/// phải hai số, ghi_chu / chu / dia_chi có giá trị thật mà không phải chuỗi.
pub fn xu_dong_tu_thua(thua: &[V]) -> Kq<V> {
    let mut gom: Vec<(String, GomXd)> = Vec::new();
    for t in thua {
        let t = tu(t)?;
        let tam = get(t, "tam");
        if !tam.co() {
            continue;
        }
        let tam = tam.ds()?;
        let [lon, lat, ..] = tam else {
            return khong_chac("tâm thiếu tọa độ");
        };
        let (Some(lon), Some(lat)) = (o::so(lon), o::so(lat)) else {
            return khong_chac("tâm không phải số");
        };
        let mut vals: Vec<String> = Vec::new();
        for p in lay_chu(t, "ghi_chu")?.split(';') {
            let p = py::cat(p);
            if !p.is_empty() {
                vals.push(p.to_string());
            }
        }
        for k in ["chu", "dia_chi"] {
            let v = lay_chu(t, k)?;
            if !py::cat(&v).is_empty() {
                vals.push(py::cat(&v).to_string());
            }
        }
        // `dt = t.get('dien_tich_tinh') or 0; w = dt nếu là số > 0, không thì 1.0`
        let w = o::so(get(t, "dien_tich_tinh")).filter(|w| *w > 0.0).unwrap_or(1.0);
        for v in &vals {
            if !la_xu_dong(v) {
                continue;
            }
            let k = khoa_xu_dong(v);
            if k.is_empty() {
                continue;
            }
            let i = match gom.iter().position(|(kk, _)| *kk == k) {
                Some(i) => i,
                None => {
                    gom.push((
                        k,
                        GomXd {
                            ten: Vec::new(),
                            x: 0.0,
                            y: 0.0,
                            w: 0.0,
                        },
                    ));
                    gom.len() - 1
                }
            };
            let g = &mut gom[i].1;
            match g.ten.iter_mut().find(|(ten, _)| ten == v) {
                Some((_, n)) => *n += 1,
                None => g.ten.push((v.clone(), 1)),
            }
            g.x += lon * w;
            g.y += lat * w;
            g.w += w;
        }
    }
    let mut ra: Vec<(String, V)> = Vec::new();
    for (k, g) in gom {
        let mut ten = g.ten;
        ten.sort_by(|a, b| b.1.cmp(&a.1).then_with(|| a.0.cmp(&b.0)));
        let ten = ten.into_iter().next().map_or_else(String::new, |(t, _)| t);
        let mut e = Tu::default();
        e.dat("ten", ten);
        e.dat(
            "tam",
            V::Ds(vec![V::Thuc(py::lam_tron(g.x / g.w, 7)), V::Thuc(py::lam_tron(g.y / g.w, 7))]),
        );
        e.dat("ranh", V::Rong);
        ra.push((k, V::Tu(e)));
    }
    // Khóa gom bằng `_khoa_xu_dong(tên hiện)` của Python (tên hiện là một dạng viết trong nhóm nên khóa bằng nhau).
    ra.sort_by(|a, b| a.0.cmp(&b.0));
    Ok(V::Ds(ra.into_iter().map(|(_, v)| v).collect()))
}

#[cfg(test)]
mod tests {
    use super::*;

    /// Thửa giả như `_thua_xd` của `tests/test_ban_do_xu_dong.py`.
    fn thua(so: i64, tam: Option<(f64, f64)>, dt: V, ghi_chu: &str, chu: &str, dia_chi: &str) -> V {
        let mut t = Tu::default();
        t.dat("so_thua", so);
        if let Some((lon, lat)) = tam {
            t.dat("tam", V::Ds(vec![V::Thuc(lon), V::Thuc(lat)]));
        }
        t.dat("dien_tich_tinh", dt);
        t.dat("ghi_chu", ghi_chu);
        t.dat("chu", chu);
        t.dat("dia_chi", dia_chi);
        V::Tu(t)
    }

    /// Chạy rồi lấy kết quả; lỗi thì rớt test (không `unwrap` để clippy `--all-targets` khỏi báo thêm).
    fn chay(thua: &[V]) -> V {
        let kq = xu_dong_tu_thua(thua);
        assert!(kq.is_ok(), "xu_dong_tu_thua báo lỗi: {kq:?}");
        let Ok(v) = kq else { return V::Ds(Vec::new()) };
        v
    }

    /// Một mục kết quả: `(tên, tâm, ranh có hay không)`.
    type Muc = (String, Option<(f64, f64)>, bool);

    /// Các mục kết quả, để so gọn.
    fn tom_tat(kq: &V) -> Vec<Muc> {
        let mut ra = Vec::new();
        if let Ok(ds) = kq.ds() {
            for e in ds {
                if let Ok(e) = tu(e) {
                    let ten = get(e, "ten").chu().unwrap_or("").to_string();
                    let tam = match get(e, "tam").ds() {
                        Ok([lon, lat, ..]) => match (o::so(lon), o::so(lat)) {
                            (Some(x), Some(y)) => Some((x, y)),
                            _ => None,
                        },
                        _ => None,
                    };
                    ra.push((ten, tam, get(e, "ranh").co()));
                }
            }
        }
        ra
    }

    #[test]
    fn to_hai_cap_xa_cu_nhieu_khoang() {
        // Minh Đức (Việt Yên): một xã cũ ba khoảng tờ — 6 → 236, 97 → 97, 103 → 328, 50 → 280 (14/12/2026)
        let mut bo_md = Tu::default();
        bo_md.dat("ten", "Minh Đức");
        let mut cac_bo = Tu::default();
        cac_bo.dat("minh_duc", V::Tu(bo_md));
        let mut bo = Tu::default();
        bo.dat("bo", V::Tu(cac_bo));
        let mut theo_bo = Tu::default();
        theo_bo.dat("minh_duc", V::Ds(vec![V::from("6"), V::from("97"), V::from("103"), V::from("50")]));
        let muc = |tu_so: i64, den: i64, cong: i64| {
            let mut m = Tu::default();
            m.dat("ten", "Minh Đức");
            m.dat("to_tu", tu_so);
            m.dat("to_den", den);
            m.dat("cong", cong);
            V::Tu(m)
        };
        let mut qd = Tu::default();
        qd.dat("xa_cu", V::Ds(vec![muc(1, 95, 230), muc(101, 106, 225), muc(97, 97, 0)]));
        let hc = to_hai_cap(&bo, &theo_bo, &V::Tu(qd));
        assert!(hc.is_ok(), "to_hai_cap báo lỗi: {hc:?}");
        let Ok(hc) = hc else { return };
        let Ok(hc) = tu(&hc) else { return };
        for (moi, cu) in [("236", "6"), ("97", "97"), ("328", "103"), ("280", "50")] {
            let nguon = hc.lay(moi).and_then(|v| v.ds().ok());
            assert_eq!(nguon.map(<[V]>::len), Some(1), "tờ {moi}");
            let n = nguon.and_then(|ds| ds.first()).and_then(|v| tu(v).ok());
            assert_eq!(n.and_then(|n| get(n, "to_cu").chu()), Some(cu), "tờ {moi}");
            assert_eq!(n.and_then(|n| get(n, "xa_cu").chu()), Some("Minh Đức"), "tờ {moi}");
        }
    }

    #[test]
    fn chi_muc_tu_tim_chu_khop_duong_quet_goc_va_fallback() {
        // Chỉ mục từ (#1221/#1235): từ truy vấn là chuỗi con của một từ riêng trong tên bỏ dấu — kết quả đúng
        // tim_theo_chu / tim_xu_dong quét trực tiếp cả khi tên lặp từ, truy vấn lặp từ, khớp một phần từ, tên rỗng;
        // từ riêng quá nhiều thì chỉ mục từ là None (quét thẳng), kết quả vẫn khớp.
        let dong = |ten: &str, tt: &str| {
            let mut r = Tu::default();
            r.dat("Tên chủ", ten);
            r.dat("Thông tin chủ", tt);
            V::Tu(r)
        };
        let mut gd1 = Tu::default();
        gd1.dat("1_1", dong("Nguyễn Nguyễn Văn", "Văn Văn"));
        gd1.dat("1_2", dong("", ""));
        gd1.dat("1_3", dong("Trần Thị (Năm) 2", ""));
        gd1.dat("2_1", dong("Nguyễn Văn An", ""));
        let cap_nhat = Tu::default();
        let muc = chi_muc_tim(thua_tim(&gd1, &cap_nhat), chi_tiet);
        assert!(muc.is_ok(), "chi_muc_tim báo lỗi: {:?}", muc.err());
        let Ok(muc) = muc else { return };
        assert!(muc.tu.is_some());
        let tom = |(ds, tong): (Vec<V>, i64)| {
            (
                ds.iter()
                    .map(|d| match tu(d) {
                        Ok(d) => (
                            get(d, "ma").chu().unwrap_or("").to_string(),
                            get(d, "chu").chu().unwrap_or("").to_string(),
                        ),
                        Err(_) => (String::new(), String::new()),
                    })
                    .collect::<Vec<_>>(),
                tong,
            )
        };
        for q in ["nguyen", "nguyen nguyen", "guy", "van an", "(nam)", "2", "khong co", ""] {
            let goc = tim_theo_chu(thua_tim(&gd1, &cap_nhat), q, 200, chi_tiet);
            assert!(goc.is_ok(), "tim_theo_chu báo lỗi: {:?}", goc.err());
            let Ok(goc) = goc else { return };
            assert_eq!(tom(tim_trong_chi_muc(&muc, q, 200)), tom(goc), "truy vấn {q:?}");
        }
        let xd = |ten: &str| {
            let mut e = Tu::default();
            e.dat("ten", ten);
            e.dat("tam", V::Ds(vec![V::Thuc(1.0), V::Thuc(2.0)]));
            V::Tu(e)
        };
        let cac_to = vec![
            ("1".to_string(), V::Ds(vec![xd("Đồng Đồng Cửa"), xd("Đồng Cửa")])),
            ("2".to_string(), V::Ds(vec![xd("Bãi Cửa Cửa")])),
        ];
        let muc_xd = chi_muc_xu_dong(&cac_to);
        assert!(muc_xd.is_ok(), "chi_muc_xu_dong báo lỗi: {:?}", muc_xd.err());
        let Ok(muc_xd) = muc_xd else { return };
        assert!(muc_xd.tu.is_some());
        let tom_xd = |v: &V| {
            v.ds()
                .unwrap_or(&[])
                .iter()
                .map(|d| match tu(d) {
                    Ok(d) => (
                        get(d, "ten").chu().unwrap_or("").to_string(),
                        get(d, "to").chu().unwrap_or("").to_string(),
                    ),
                    Err(_) => (String::new(), String::new()),
                })
                .collect::<Vec<_>>()
        };
        for q in ["dong cua", "cua cua", "ua", "bai", "khong co", ""] {
            let goc = tim_xu_dong(&cac_to, q, 50);
            let moi = tim_xu_dong_chi_muc(&muc_xd, q, 50);
            assert!(goc.is_ok() && moi.is_ok(), "tìm xứ đồng báo lỗi: {goc:?} / {moi:?}");
            let (Ok(goc), Ok(moi)) = (goc, moi) else { return };
            assert_eq!(tom_xd(&moi), tom_xd(&goc), "truy vấn xứ đồng {q:?}");
        }
        // fallback: 400 thửa × 3 từ riêng không lặp = 1.200 từ riêng > trần max(1024, 400/2) → quét thẳng
        let mut gd1_la = Tu::default();
        for i in 0..400 {
            gd1_la.0.push((
                Cow::Owned(format!("{}_{}", i / 50 + 1, i % 50 + 1)),
                dong(&format!("Ten{i} Dem{i} Ho{i}"), ""),
            ));
        }
        let muc_la = chi_muc_tim(thua_tim(&gd1_la, &cap_nhat), chi_tiet);
        assert!(muc_la.is_ok(), "chi_muc_tim (fallback) báo lỗi: {:?}", muc_la.err());
        let Ok(muc_la) = muc_la else { return };
        assert!(muc_la.tu.is_none());
        for q in ["ten12", "dem7 ho7", "khong co", ""] {
            let goc = tim_theo_chu(thua_tim(&gd1_la, &cap_nhat), q, 200, chi_tiet);
            assert!(goc.is_ok(), "tim_theo_chu (fallback) báo lỗi: {:?}", goc.err());
            let Ok(goc) = goc else { return };
            assert_eq!(tom(tim_trong_chi_muc(&muc_la, q, 200)), tom(goc), "truy vấn fallback {q:?}");
        }
    }

    #[test]
    fn xu_dong_tu_thua_gom_theo_ten() {
        let thua = vec![
            thua(1, Some((106.05, 21.25)), V::So(100), "xứ đồng Năm Sống", "", ""),
            thua(2, Some((106.06, 21.26)), V::So(200), "xứ đồng Năm Sống; BHK", "", ""),
            thua(3, Some((106.07, 21.27)), V::So(300), "", "Đồng Cửa", ""),
            thua(4, Some((106.08, 21.28)), V::So(400), "", "Nguyễn Văn A", "Thôn Trại Đồi"),
            thua(5, Some((106.09, 21.29)), V::So(500), "BHK", "", ""),
        ];
        assert_eq!(
            tom_tat(&chay(&thua)),
            vec![
                ("Đồng Cửa".to_string(), Some((106.07, 21.27)), false),
                ("xứ đồng Năm Sống".to_string(), Some((106.0566667, 21.2566667)), false),
            ]
        );
    }

    #[test]
    fn xu_dong_tu_thua_chuan_hoa_hoa_thuong_va_tien_to() {
        let thua = vec![
            thua(1, Some((106.05, 21.25)), V::So(100), "Đồng Thóc", "", ""),
            thua(2, Some((106.06, 21.26)), V::So(100), "Đồng Thóc", "", ""),
            thua(3, Some((106.07, 21.27)), V::So(100), "ĐỒNG THÓC", "", ""),
            thua(4, Some((106.08, 21.28)), V::So(100), "ĐỒNG THÓC", "", ""),
            thua(5, Some((106.09, 21.29)), V::So(100), "ĐỒNG THÓC", "", ""),
            thua(6, Some((106.10, 21.30)), V::So(100), "Xứ đồng Bãi Cháy", "", ""),
            thua(7, Some((106.11, 21.31)), V::So(100), "Đồng Bãi Cháy", "", ""),
        ];
        let ten: Vec<String> = tom_tat(&chay(&thua)).into_iter().map(|(t, _, _)| t).collect();
        assert_eq!(ten, vec!["Xứ đồng Bãi Cháy".to_string(), "ĐỒNG THÓC".to_string()]);
    }

    #[test]
    fn xu_dong_tu_thua_bo_thua_khong_tam_va_rong() {
        assert!(tom_tat(&chay(&[])).is_empty());
        let t = thua(1, None, V::So(100), "Đồng Cửa", "", "");
        assert!(tom_tat(&chay(&[t])).is_empty());
    }

    #[test]
    fn xu_dong_tu_thua_trong_so_dien_tich() {
        // diện tích 0 / chuỗi / âm → trọng số 1.0 như Python (`dt > 0` mới lấy)
        let thua = vec![
            thua(1, Some((1.0, 2.0)), V::So(0), "Đồng A", "", ""),
            thua(2, Some((3.0, 4.0)), V::Chu("100".to_string()), "Đồng A", "", ""),
        ];
        assert_eq!(tom_tat(&chay(&thua)), vec![("Đồng A".to_string(), Some((2.0, 3.0)), false)]);
    }

    #[test]
    fn xu_dong_tu_thua_bo_ten_tro_va_dem_trung() {
        // 'Đồng' trơ một mình: là xứ đồng nhưng khóa rỗng nên bị bỏ khi gom
        let ds = vec![thua(1, Some((1.0, 2.0)), V::So(10), "Đồng", "", "")];
        assert!(tom_tat(&chay(&ds)).is_empty());
        // cùng tên ở cả ghi_chu và chu của một thửa được đếm hai lần như Python
        let ds = vec![
            thua(1, Some((1.0, 2.0)), V::So(10), "Đồng A", "Đồng A", ""),
            thua(2, Some((3.0, 4.0)), V::So(10), "đồng a", "", ""),
        ];
        assert_eq!(
            tom_tat(&chay(&ds)),
            vec![("Đồng A".to_string(), Some((1.6666667, 2.6666667)), false)]
        );
    }

    #[test]
    fn la_va_khoa_xu_dong() {
        assert!(la_xu_dong("Đồng Cửa"));
        assert!(la_xu_dong("giữa đồng"));
        assert!(la_xu_dong("Giữa Đồng"));
        assert!(la_xu_dong("Đồng"));
        assert!(!la_xu_dong("Nguyễn Văn A"));
        assert!(!la_xu_dong("nguyễn đồng"));
        assert!(!la_xu_dong("xứđồng"));
        assert!(!la_xu_dong("ĐồngX"));
        assert!(!la_xu_dong(""));
        assert_eq!(khoa_xu_dong("Đồng Thóc"), "thóc");
        assert_eq!(khoa_xu_dong("ĐỒNG THÓC"), "thóc");
        assert_eq!(khoa_xu_dong("Xứ đồng Bãi Cháy"), "bãi cháy");
        assert_eq!(khoa_xu_dong("Đồng  Bãi   Cháy"), "bãi cháy");
        assert_eq!(khoa_xu_dong("xứ  đồng   A"), "đồng a");
        assert_eq!(khoa_xu_dong("giữa đồng"), "giữa đồng");
        assert_eq!(khoa_xu_dong("Đồng"), "");
    }

    #[test]
    fn xu_dong_tu_thua_du_lieu_la_thi_nhuong() {
        let mut t = Tu::default();
        t.dat("tam", V::Ds(vec![V::Thuc(1.0)]));
        t.dat("ghi_chu", "Đồng A");
        assert!(xu_dong_tu_thua(&[V::Tu(t)]).is_err());
        let mut t = Tu::default();
        t.dat("tam", V::Ds(vec![V::Thuc(1.0), V::Thuc(2.0)]));
        t.dat("ghi_chu", V::So(5));
        assert!(xu_dong_tu_thua(&[V::Tu(t)]).is_err());
    }
}
