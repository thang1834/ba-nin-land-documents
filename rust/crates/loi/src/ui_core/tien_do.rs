//! Trang Tiến độ (ui/core/tien_do.py): đếm sổ / phân loại từ dòng đã đọc, theo tờ và thôn, tổng hợp địa bàn, chuỗi theo kỳ, mốc chụp.
//! Đọc thư mục, xlsx và JSON ở lại Python.

use std::collections::{BTreeMap, HashMap, HashSet};

use crate::chu::{chuan_tdp, nfc};
use crate::gia::{Tu, V};
use crate::loi::{Kq, Loi, khong_chac};
use crate::ma::khoa_ma_ho_so;
use crate::ngay::Ngay;
use crate::py::{self, noi_tu};
use crate::quy_doi::Muc;
use crate::thon::xa_cu_cua_thon_cu;
use crate::to::{chuan_to, chuoi_day_to};
use crate::ui_core::chu_don::co_ten;
use crate::ui_core::gio::{Gio, cong_ngay, thanh_tap, thu, tuan_iso};
use crate::ui_core::o::{self, Dict, chi_chu, chu, cong_so, get, muc_luc, nfc_none, nguyen, nguyen_hoac, o as lay_o, o_chu, tu};

/// Trạng thái rà soát (`tien_do.DA_KIEM`)
pub const DA_KIEM: &str = "Đã kiểm";
const CHUA_KIEM: &str = "Chưa kiểm";
/// Trạng thái rà soát (`tien_do.LOAI_BO`)
pub const LOAI_BO: &str = "Loại bỏ";
const SHEET_THEO_DOI: &str = "THEO DÕI";
const PHIEN_OCR: &str = "ocr_";
const PHIEN_DDK: &str = "ddk_";
/// (nhóm, sheet có chủ, sheet cần quy chủ)
const NHOM_B1: [(&str, Option<&str>, &str); 4] = [
    ("Đất ở", Some("Đất ở - Có chủ"), "Đất ở - Chưa có chủ"),
    ("Đất nông nghiệp", Some("NN - Có chủ"), "NN - Chưa có chủ"),
    ("Đất UBND", None, "Đất UBND"),
    ("Đất khác", None, "Đất khác"),
];

fn chep(d: &Tu, k: &str) -> Kq<V> {
    Ok(lay_o(d, k)?.clone())
}

/// `d[k] += n`
fn cong(d: &mut Tu, k: &'static str, n: i64) -> Kq<()> {
    let cu = nguyen(lay_o(d, k)?)?;
    d.dat(k, cong_so(cu, n)?);
    Ok(())
}

/// `d.get(k, 0)`
fn so_0(d: &Tu, k: &str) -> Kq<i64> {
    d.lay(k).map_or(Ok(0), nguyen)
}

// ---------------------------------------------------------------- đọc giá trị
/// `tien_do._gio`: chuỗi ISO (hoặc datetime) → datetime
pub fn gio(s: &V) -> Kq<Option<Gio>> {
    if let Some(g) = Gio::tu_v(s)? {
        return Ok(Some(g));
    }
    if !s.co() {
        return Ok(None);
    }
    let t = s.str()?;
    match Gio::doc(o::dau(&t, 19))? {
        Some((_, true)) => khong_chac("giờ có múi"),
        Some((g, false)) => Ok(Some(g)),
        None => Ok(None),
    }
}

/// datetime hoặc None; kiểu khác → KhongChac.
fn luc(v: &V) -> Kq<Option<Gio>> {
    match Gio::tu_v(v)? {
        Some(g) => Ok(Some(g)),
        None if v.co() => khong_chac("không phải datetime"),
        None => Ok(None),
    }
}

/// `tien_do.xa_cu`: tên xã cũ gọn để hiện
pub fn ten_xa_cu(v: &V) -> Kq<String> {
    let s = noi_tu(&nfc_none(v)?);
    let gap = py::casefold(&s);
    for tt in ["xã ", "phường ", "thị trấn "] {
        if gap.starts_with(tt) {
            return Ok(s.chars().skip(py::dai(tt)).collect());
        }
    }
    Ok(s)
}

/// `config.chuan_to(v)`
fn to_cua_o(v: &V) -> Kq<String> {
    Ok(chuan_to(&o::chu_none(v)?))
}

/// Số thứ tự để sắp tờ: (không phải số, giá trị).
fn so_to(t: &str) -> Kq<(bool, i64)> {
    Ok(if py::isdigit(t) { (false, o::int_chu(t)?) } else { (true, 0) })
}

/// `sorted(ds, key=lambda t: _so_to(t) + (t,))`
fn sap_to(ds: &mut Vec<String>) -> Kq<()> {
    let mut co = Vec::with_capacity(ds.len());
    for t in ds.drain(..) {
        co.push((so_to(&t)?, t));
    }
    co.sort();
    ds.extend(co.into_iter().map(|x| x.1));
    Ok(())
}

// ---------------------------------------------------------------- sổ theo dõi, phân loại
/// `tien_do.dem_dong_so` → (số liệu, {Mã tờ-thửa: {'gcn', 'don', 'xa3', 'to3'}}); cac_dong = [(tên sheet, {cột: chữ})]
pub fn dem_dong_so(cac_dong: &[V], luc: &V) -> Kq<(Tu, V)> {
    let (mut dem, mut ngoai) = ([0_i64; 4], [0_i64; 2]);
    let mut thua: Dict<V> = Dict::default();
    for d in cac_dong {
        let [ten, dong] = d.ds()? else {
            return khong_chac("dòng sổ không phải cặp");
        };
        let dong = tu(dong)?;
        let o = |c: &str| chu(dong, c);
        let (gcn, don, ho_so) = (o("Đã thu GCN")? == "Đã thu GCN", o("Đơn ĐKĐĐ")?, o("Hồ sơ GCN/GT")?);
        if ten.chu() == Some(SHEET_THEO_DOI) {
            dem[0] += 1;
            dem[1] += i64::from(gcn);
            dem[2] += i64::from(!don.is_empty());
            dem[3] += i64::from(!ho_so.is_empty());
        } else {
            ngoai[0] += 1;
            ngoai[1] += i64::from(gcn);
        }
        let ma = nfc(&o("Mã tờ-thửa")?);
        if !ma.is_empty() {
            let mut x = Tu::default();
            x.dat("gcn", !ho_so.is_empty() || gcn);
            x.dat("don", !don.is_empty() || o("Đã thu CCCD")? == "Đã thu CCCD");
            x.dat("xa3", ten_xa_cu(&V::Chu(o("Xã 3 cấp")?))?);
            x.dat("to3", chuan_to(&o("Số tờ bản đồ (3 cấp)")?));
            thua.dat(&ma, V::Tu(x));
        }
    }
    let mut n = Tu::default();
    n.dat("so_thua", ngoai[0]);
    n.dat("da_thu_gcn", ngoai[1]);
    let mut ra = Tu::default();
    for (k, v) in ["so_thua", "da_thu_gcn", "don_da_nop", "ho_so_gcn"].into_iter().zip(dem) {
        ra.dat(k, v);
    }
    ra.dat("ngoai", V::Tu(n));
    ra.dat("luc", luc.clone());
    Ok((ra, thua.v()))
}

/// `tien_do.dong_phan_loai` → (mã, đã có tên chủ, xã cũ, tờ 3 cấp)
pub fn dong_phan_loai(ma: &V, ten_chu: &V, tt_chu: &V, xa3: &V, to3: &V, nhat_ky: &Tu) -> Kq<V> {
    let ma = nfc(&ma.str()?);
    let nk = o::tu_hoac(get(nhat_ky, &ma))?;
    let ten_chu = nk.lay("Tên chủ").unwrap_or(ten_chu);
    let tt_chu = nk.lay("Thông tin chủ").unwrap_or(tt_chu);
    let co = co_ten(ten_chu)? || co_ten(tt_chu)?;
    Ok(V::Bo(vec![
        V::Chu(ma),
        V::Dung(co),
        V::Chu(ten_xa_cu(xa3)?),
        V::Chu(to_cua_o(to3)?),
    ]))
}

/// `tien_do.dem_phan_loai_dong` → (số theo nhóm, {Mã tờ-thửa: {'can', 'quy', 'xa3', 'to3', 'nhom'}})
pub fn dem_phan_loai_dong(theo_sheet: &Tu) -> Kq<(Vec<V>, V)> {
    let mut thua: Dict<V> = Dict::default();
    let mut ra = Vec::new();
    for (nhom, sh_co, sh_chua) in NHOM_B1 {
        let co = sh_co.map_or(Ok(&[][..]), |s| o::ds_hoac(get(theo_sheet, s)))?;
        let chua = o::ds_hoac(get(theo_sheet, sh_chua))?;
        let mut da_quy = 0;
        for (ds, can) in [(co, false), (chua, true)] {
            for d in ds {
                let [ma, quy, xa3, to3] = d.ds()? else {
                    return khong_chac("dòng phân loại không đủ bốn phần");
                };
                da_quy += i64::from(can && quy.co());
                thua.mac_dinh(chi_chu(ma)?, || {
                    let mut x = Tu::default();
                    x.dat("can", can);
                    x.dat("quy", if can { quy.clone() } else { V::Dung(true) });
                    x.dat("xa3", xa3.clone());
                    x.dat("to3", to3.clone());
                    x.dat("nhom", nhom);
                    V::Tu(x)
                });
            }
        }
        let mut d = Tu::default();
        d.dat("nhom", nhom);
        d.dat("so_thua", o::so_dem(co.len() + chua.len()));
        d.dat("co_chu", o::so_dem(co.len()));
        d.dat("can_quy_chu", o::so_dem(chua.len()));
        d.dat("da_quy_chu", da_quy);
        ra.push(V::Tu(d));
    }
    Ok((ra, thua.v()))
}

const COT_GOP: [&str; 4] = ["so_thua", "co_chu", "can_quy_chu", "da_quy_chu"];

/// `tien_do.gop_phan_loai`
pub fn gop_phan_loai(cac_ds: &[V]) -> Kq<V> {
    let Some((dau, con)) = cac_ds.split_first() else {
        return Ok(V::Rong);
    };
    let mut gop = dau.ds()?.iter().map(|x| Ok(tu(x)?.clone())).collect::<Kq<Vec<Tu>>>()?;
    for ds in con {
        for (a, b) in gop.iter_mut().zip(ds.ds()?) {
            for k in COT_GOP {
                cong(a, k, nguyen(lay_o(tu(b)?, k)?)?)?;
            }
        }
    }
    let mut tong = Tu::default();
    for k in COT_GOP {
        let mut n = 0;
        for r in &gop {
            n = cong_so(n, nguyen(lay_o(r, k)?)?)?;
        }
        tong.dat(k, n);
    }
    let mut ra = Tu::default();
    ra.dat("nhom", gop.into_iter().map(V::Tu).collect::<Vec<V>>());
    ra.dat("tong", V::Tu(tong));
    Ok(V::Tu(ra))
}

// ---------------------------------------------------------------- theo tờ, theo thôn
/// {xã cũ: [tờ 3 cấp]}
type To3 = Dict<Vec<String>>;

/// Một dòng của bảng theo tờ.
struct DongTo {
    to: String,
    thon: String,
    so: [i64; 5],
    to3: To3,
}

const SO_B1: [&str; 5] = ["so_thua", "con_quy_chu", "da_thu_gcn", "da_nop_don", "con_ho_so"];
const SO_NGOAI: [&str; 3] = ["so_thua", "da_thu_gcn", "da_nop_don"];
/// Vị trí trong `DongTo::so` của các cột bảng 'ngoai'.
const VI_TRI_NGOAI: [usize; 3] = [0, 2, 3];

fn them_to3(r: &mut To3, d: &Tu) -> Kq<()> {
    let to3 = get(d, "to3");
    if to3.co() {
        let (xa, to3) = (chu(d, "xa3")?, chi_chu(to3)?);
        let ds = r.mac_dinh(&xa, Vec::new);
        if !ds.iter().any(|t| t == to3) {
            ds.push(to3.to_string());
        }
    }
    Ok(())
}

fn to_cua(ma: &str) -> String {
    chuan_to(ma.split('_').next().unwrap_or(ma))
}

/// Sắp theo xã rồi tờ.
fn sap_to3(t: To3) -> Kq<Vec<(String, Vec<String>)>> {
    let mut ds = t.ds;
    ds.sort_by(|a, b| a.0.cmp(&b.0));
    for (_, v) in &mut ds {
        sap_to(v)?;
    }
    Ok(ds)
}

fn v_to3(ds: &[(String, Vec<String>)]) -> V {
    V::Tu(Tu(ds.iter().map(|(k, v)| (k.clone().into(), V::from(v.clone()))).collect()))
}

type DongDaSap = (DongTo, Vec<(String, Vec<String>)>);

fn sap_dong(d: Dict<DongTo>) -> Kq<Vec<DongDaSap>> {
    let mut co = Vec::new();
    for (_, mut r) in d.ds {
        let to3 = sap_to3(std::mem::take(&mut r.to3))?;
        co.push((so_to(&r.to)?, r, to3));
    }
    co.sort_by(|a, b| (a.0, &a.1.to).cmp(&(b.0, &b.1.to)));
    Ok(co.into_iter().map(|x| (x.1, x.2)).collect())
}

/// Các tờ theo thôn: [(thôn, [tờ])]; `thon` = mọi thôn của địa bàn
pub type ToThon = Vec<(String, Vec<String>)>;

fn gop_thon(ds_dong: &[DongDaSap], to_thon: &ToThon, thon: &[&str], cot: &[(usize, &'static str)], moi_thon: bool) -> Kq<Vec<V>> {
    let mut ra = Vec::new();
    let cac = o::bo_trung(thon.iter().copied().chain(to_thon.iter().map(|x| x.0.as_str())));
    for th in cac.into_iter().chain([""]) {
        let ds: Vec<&DongDaSap> = ds_dong.iter().filter(|r| r.0.thon == th).collect();
        if ds.is_empty() && (th.is_empty() || !moi_thon) {
            continue;
        }
        let mut to3 = To3::default();
        for (_, t3) in &ds {
            for (xa, v) in t3 {
                let o_xa = to3.mac_dinh(xa, Vec::new);
                let moi: Vec<String> = v.iter().filter(|t| !o_xa.contains(t)).cloned().collect();
                o_xa.extend(moi);
            }
        }
        let to = if th.is_empty() {
            ds.iter().map(|r| r.0.to.clone()).collect()
        } else {
            to_thon.iter().find(|x| x.0 == th).map_or(Vec::new(), |x| x.1.clone())
        };
        let mut d = Tu::default();
        d.dat("thon", th);
        d.dat("to", to);
        d.dat("to3", v_to3(&sap_to3(to3)?));
        for (i, k) in cot {
            d.dat(k, ds.iter().filter_map(|r| r.0.so.get(*i)).sum::<i64>());
        }
        ra.push(V::Tu(d));
    }
    Ok(ra)
}

/// `tien_do.theo_to_thon`
pub fn theo_to_thon(thua_b1: &Tu, thua_so: &Tu, to_thon: &ToThon, thon: &[&str]) -> Kq<Tu> {
    let mut thon_cua: HashMap<String, &str> = HashMap::new();
    for (th, ds) in to_thon {
        for t in ds {
            thon_cua.entry(chuan_to(t)).or_insert(th);
        }
    }
    let dong_moi = |to: &str| DongTo {
        to: to.to_string(),
        thon: thon_cua.get(to).copied().unwrap_or("").to_string(),
        so: [0; 5],
        to3: To3::default(),
    };
    let (mut acc, mut ngoai): (Dict<DongTo>, Dict<DongTo>) = (Dict::default(), Dict::default());
    let (b1, so) = (muc_luc(thua_b1), muc_luc(thua_so));
    for (ma, b) in &thua_b1.0 {
        let b = tu(b)?;
        let to = to_cua(ma);
        let r = acc.mac_dinh(&to, || dong_moi(&to));
        let s = so.get(ma.as_ref()).map_or(Ok(o::TRONG), |v| o::tu_hoac(v))?;
        them_to3(&mut r.to3, b)?;
        let (gcn, don) = (get(s, "gcn").co(), get(s, "don").co());
        let (can, quy) = (lay_o(b, "can")?.co(), lay_o(b, "quy")?.co());
        for (o_so, co) in r.so.iter_mut().zip([true, can && !quy, gcn, don, quy && !gcn && !don]) {
            *o_so += i64::from(co);
        }
    }
    for (ma, s) in &thua_so.0 {
        if b1.contains_key(ma.as_ref()) {
            continue;
        }
        let s = tu(s)?;
        let to = to_cua(ma);
        let r = ngoai.mac_dinh(&to, || dong_moi(&to));
        them_to3(&mut r.to3, s)?;
        let co = [true, false, get(s, "gcn").co(), get(s, "don").co(), false];
        for (o_so, co) in r.so.iter_mut().zip(co) {
            *o_so += i64::from(co);
        }
    }
    let (to_rows, ngoai_rows) = (sap_dong(acc)?, sap_dong(ngoai)?);
    let cot_b1: Vec<(usize, &str)> = SO_B1.into_iter().enumerate().collect();
    let cot_ngoai: Vec<(usize, &str)> = VI_TRI_NGOAI.into_iter().zip(SO_NGOAI).collect();
    let v_dong = |ds: &[DongDaSap], cot: &[(usize, &'static str)]| {
        let mot = |(r, to3): &DongDaSap| {
            let mut d = Tu::default();
            d.dat("to", r.to.as_str());
            d.dat("thon", r.thon.as_str());
            for (i, k) in cot {
                d.dat(k, r.so.get(*i).copied().unwrap_or(0));
            }
            d.dat("to3", v_to3(to3));
            V::Tu(d)
        };
        ds.iter().map(mot).collect::<Vec<V>>()
    };
    let mut ngoai = Tu::default();
    ngoai.dat("to", v_dong(&ngoai_rows, &cot_ngoai));
    ngoai.dat("thon", gop_thon(&ngoai_rows, to_thon, thon, &cot_ngoai, false)?);
    let mut ra = Tu::default();
    ra.dat("to", v_dong(&to_rows, &cot_b1));
    ra.dat("thon", gop_thon(&to_rows, to_thon, thon, &cot_b1, true)?);
    ra.dat("ngoai", V::Tu(ngoai));
    Ok(ra)
}

/// dict {khóa: [chuỗi]}
pub fn nhom(d: &Tu) -> Kq<ToThon> {
    let mot = |(k, v): &(std::borrow::Cow<'static, str>, V)| {
        let ds = o::cac_chu(v)?.into_iter().map(str::to_string).collect();
        Ok((k.to_string(), ds))
    };
    d.0.iter().map(mot).collect()
}

/// `tien_do.chuoi_to3`
pub fn chuoi_to3(to3: &ToThon) -> Kq<String> {
    let mut ra = Vec::new();
    for (xa, ds) in to3 {
        let dau = if xa.is_empty() { String::new() } else { format!("{xa}: ") };
        ra.push(format!("{dau}{}", chuoi_day_to(ds)?));
    }
    Ok(ra.join("; "))
}

/// `tien_do.chuoi_thon_cu`
pub fn chuoi_thon_cu(cu: &ToThon) -> Kq<String> {
    let mut ra = Vec::new();
    for (ten, ds) in cu {
        ra.push(if ds.is_empty() {
            ten.clone()
        } else {
            format!("{ten}: {}", chuoi_day_to(ds)?)
        });
    }
    Ok(ra.join("\n"))
}

/// Các mục 'xa_cu' của bảng quy đổi tờ.
pub fn muc_xa_cu(quy_doi: &V) -> Kq<Vec<Muc>> {
    let q = o::tu_hoac(quy_doi)?;
    let mut ra = Vec::new();
    for m in q.lay("xa_cu").map_or(Ok(&[][..]), V::ds)? {
        let m = tu(m)?;
        ra.push(Muc {
            ten: o_chu(m, "ten")?.to_string(),
            to_tu: nguyen(lay_o(m, "to_tu")?)?,
            to_den: nguyen(lay_o(m, "to_den")?)?,
            cong: nguyen(lay_o(m, "cong")?)?,
        });
    }
    Ok(ra)
}

/// `tien_do.them_to3_thon_cu`
pub fn them_to3_thon_cu(to3: &ToThon, cu: &ToThon, to_2_cap: &[String], xa_cu: &[Muc]) -> Kq<ToThon> {
    let mut ra = To3::default();
    for (xa, ds) in to3 {
        ra.dat(xa, ds.clone());
    }
    for (_, ds) in cu {
        let i = xa_cu_cua_thon_cu(ds, to_2_cap, xa_cu)?;
        let ten = i.and_then(|i| xa_cu.get(i)).map_or("", |m| m.ten.as_str());
        let o_xa = ra.mac_dinh(ten, Vec::new);
        let moi: Vec<String> = ds.iter().filter(|t| !o_xa.contains(t)).cloned().collect();
        o_xa.extend(moi);
    }
    let mut ds = sap_to3(ra)?;
    ds.retain(|x| !x.1.is_empty());
    Ok(ds)
}

/// `tien_do.theo_to_dia_ban`; thon_cu = {thôn mới: {thôn cũ: [tờ]}}
pub fn theo_to_dia_ban(thua_b1: &Tu, thua_so: &Tu, to_thon: &ToThon, ds_thon: &[&str], thon_cu: &Tu, quy_doi: &V) -> Kq<V> {
    if thua_b1.0.is_empty() && thua_so.0.is_empty() {
        return Ok(V::Rong);
    }
    let mut theo_to = theo_to_thon(thua_b1, thua_so, to_thon, ds_thon)?;
    theo_to.dat("thon_cu", V::Tu(thon_cu.clone()));
    let mut thon = lay_o(&theo_to, "thon")?.ds()?.to_vec();
    for r in &mut thon {
        let V::Tu(r) = r else { continue };
        let cu = get(thon_cu, o_chu(r, "thon")?);
        if cu.co() {
            let to: Vec<String> = o::cac_chu(lay_o(r, "to")?)?.into_iter().map(str::to_string).collect();
            let to3 = them_to3_thon_cu(&nhom(tu(lay_o(r, "to3")?)?)?, &nhom(tu(cu)?)?, &to, &muc_xa_cu(quy_doi)?)?;
            r.dat("to3", v_to3(&to3));
        }
    }
    theo_to.dat("thon", thon);
    Ok(V::Tu(theo_to))
}

// ---------------------------------------------------------------- phiên
/// `int(x)` của ô đếm trong JSON Bước 1 / Bước 4.
fn int_json(v: &V) -> Kq<i64> {
    match v.that() {
        V::So(n) => Ok(*n),
        _ if !v.co() => Ok(0),
        _ => khong_chac("ô đếm không phải số nguyên"),
    }
}

/// `tien_do._thua_buoc1`
pub fn thua_buoc1(log: &Tu) -> Kq<Tu> {
    let dict = |v: &V| matches!(v.that(), V::Tu(_));
    let kq = get(log, "ket_qua");
    let kq = if dict(kq) { tu(kq)? } else { o::TRONG };
    let so = |k: &str| match get(kq, k) {
        V::So(n) => Ok(Some(*n)),
        V::Dung(_) => khong_chac("bool thay số"),
        _ => Ok(None),
    };
    let ra = |a: Option<i64>, b: Option<i64>, c: Option<i64>| {
        let mut d = Tu::default();
        d.dat("so_thua", a);
        d.dat("co_chu", b);
        d.dat("can_quy_chu", c);
        Ok(d)
    };
    let Some(tong) = so("tong_hop")? else {
        return ra(None, None, None);
    };
    let so_thua = cong_so(tong, so("ubnd")?.unwrap_or(0))?;
    let buoc = get(log, "buoc");
    let pl = if dict(buoc) { get(tu(buoc)?, "phan_loai") } else { &V::Rong };
    if !dict(pl) {
        return ra(Some(so_thua), None, None);
    }
    let mut co_chu = 0;
    for l in ["Đất ở", "Đất nông nghiệp"] {
        co_chu += int_json(get(o::tu_hoac(get(tu(pl)?, l))?, "co_chu"))?;
    }
    ra(Some(so_thua), Some(co_chu), Some(so_thua - co_chu))
}

/// `tien_do.phien_trong`
pub fn phien_trong(ma: &str) -> Tu {
    let mut p = Tu::default();
    p.dat("ma", ma);
    p.dat("loai", V::Rong);
    p.dat("don_vi", "");
    p.dat("ho_so", 0);
    p.dat("dang_chay", false);
    p.dat("lan_chay", Vec::<V>::new());
    p.dat("ocr_luc", V::Rong);
    p.dat("ra_soat", V::Rong);
    p.dat("ra_soat_luc", V::Rong);
    p.dat("bao_cao", Vec::<V>::new());
    p.dat("phan_loai", V::Rong);
    p.dat("ma_da_kiem", thanh_tap(Vec::new()));
    p
}

/// `tien_do._don_vi_cua_phien`
pub fn don_vi_cua_phien(ma: &str, tk: &Tu, m: &Tu) -> Kq<String> {
    let dv = o::hoac(get(tk, "don_vi"), get(m, "don_vi"));
    if dv.co() {
        return Ok(nfc(&dv.str()?));
    }
    let bo = ma.strip_prefix(PHIEN_OCR).or_else(|| ma.strip_prefix(PHIEN_DDK));
    Ok(bo.unwrap_or(ma).to_string())
}

/// `tien_do.dien_ocr` → phiên đã điền; dem_ho_so = kết quả hàm đếm
pub fn dien_ocr(p: &Tu, tk: &Tu, m: &Tu, co_tong_ket: bool, dem_ho_so: &V, luc_du_phong: &V) -> Kq<Tu> {
    let ma = o_chu(p, "ma")?.to_string();
    let mut p = p.clone();
    p.dat("loai", if ma.starts_with(PHIEN_DDK) { "ddk" } else { "ocr" });
    p.dat("don_vi", don_vi_cua_phien(&ma, tk, m)?);
    p.dat("dang_chay", !co_tong_ket);
    let ho_so = get(tk, "ho_so");
    let co = matches!(ho_so.that(), V::So(_) | V::Dung(_));
    p.dat("ho_so", if co { ho_so.clone() } else { dem_ho_so.clone() });
    let mut lan = Vec::new();
    for lc in o::ds_hoac(o::hoac(get(tk, "lan_chay"), get(m, "lan_chay")))? {
        let V::Tu(lc) = lc.that() else { continue };
        if let Some(g) = gio(get(lc, "thoi_gian"))? {
            lan.push(V::Bo(vec![g.thanh_v(), V::So(int_json(get(lc, "ho_so_moi"))?)]));
        }
    }
    p.dat("lan_chay", lan);
    let xong = gio(o::hoac(get(tk, "ocr_ket_thuc"), get(tk, "thoi_gian")))?;
    p.dat("ocr_luc", xong.map_or_else(|| luc_du_phong.clone(), Gio::thanh_v));
    Ok(p)
}

/// `tien_do.viec_tiep_theo`
pub fn viec_tiep_theo(thon: &Tu) -> Kq<String> {
    let so = |k: &str| nguyen(lay_o(thon, k)?);
    if lay_o(thon, "dang_chay")?.co() {
        return Ok("Bước 4 chưa xong — chờ chạy xong hoặc chạy lại ở trang Chạy bước OCR.".to_string());
    }
    let (ho_so, da_ocr) = (so("ho_so")?, so("da_ocr")?);
    if da_ocr == 0 {
        return Ok(if ho_so != 0 {
            format!("{ho_so} hồ sơ chưa OCR — chạy Bước 4 ở trang Chạy bước OCR.")
        } else {
            "Chưa có hồ sơ quét.".to_string()
        });
    }
    let mut cau: Vec<String> = Vec::new();
    if ho_so > da_ocr {
        let Some(moi) = ho_so.checked_sub(da_ocr) else {
            return khong_chac("tràn số nguyên");
        };
        cau.push(format!("{moi} hồ sơ mới chưa OCR — chạy Bước 4."));
    }
    let chua_kiem = so("chua_kiem")?;
    if chua_kiem != 0 {
        cau.push(format!("Rà soát {chua_kiem} dòng Chưa kiểm ở trang Rà soát OCR."));
    }
    let bc = lay_o(thon, "bao_cao")?;
    if !bc.co() {
        cau.push(
            if chua_kiem != 0 {
                "Chưa xuất báo cáo — Bước 5 ở trang Chạy bước OCR."
            } else {
                "Đã rà soát xong — xuất báo cáo Bước 5 ở trang Chạy bước OCR."
            }
            .to_string(),
        );
        return Ok(cau.join(" "));
    }
    let bc = tu(bc)?;
    let cho = get(thon, "cho_ban_giao");
    let (rs_luc, bc_luc) = (luc(lay_o(thon, "ra_soat_luc")?)?, luc(lay_o(bc, "luc")?)?);
    let sua_sau = matches!((rs_luc, bc_luc), (Some(a), Some(b)) if a.tong_micro() > b.tong_micro() + 60_000_000);
    if matches!(lay_o(bc, "dat")?.that(), V::Dung(false)) {
        cau.push("Báo cáo gần nhất chưa đạt — sửa rồi xuất lại Bước 5.".to_string());
    } else if cho.co() {
        cau.push(format!(
            "Còn {} hồ sơ đã kiểm chờ bàn giao — xuất Bước 5 (Phạm vi: chỉ hồ sơ chưa bàn giao), mang đi rồi bấm Đánh dấu đã bàn giao ở bảng \
             Báo cáo đã xuất.",
            cho.str()?
        ));
    } else if sua_sau {
        cau.push("Bảng rà soát sửa sau lần xuất báo cáo — xuất lại Bước 5 để báo cáo và sổ theo kịp.".to_string());
    } else if o::so(cho) == Some(0.0) && get(thon, "da_ban_giao").co() && cau.is_empty() {
        cau.push(format!("Đã bàn giao hết {} hồ sơ đã kiểm.", get(thon, "da_ban_giao").str()?));
    } else if cau.is_empty() {
        cau.push("Báo cáo đạt — bàn giao file và thư mục hồ sơ.".to_string());
    }
    Ok(cau.join(" "))
}

/// Phiên OCR hồ sơ GCN hay đơn ĐKĐĐ.
fn la_ocr(p: &Tu) -> Kq<bool> {
    Ok(matches!(lay_o(p, "loai")?.chu(), Some("ocr" | "ddk")))
}

/// `tien_do.theo_thon_tu`
#[allow(clippy::too_many_lines)]
pub fn theo_thon_tu(ds_thon: &[&str], nguon: &Tu, phien: &[V], so_bg: &V) -> Kq<Vec<V>> {
    let phien = phien.iter().map(tu).collect::<Kq<Vec<_>>>()?;
    let mut cua: Vec<(&Tu, String)> = Vec::new(); // phiên OCR kèm khóa thôn
    let mut ten: Dict<String> = Dict::default();
    let mut them = |t: &str| {
        if !t.is_empty() {
            ten.mac_dinh(&chuan_tdp(t), || t.to_string());
        }
    };
    ds_thon.iter().for_each(|t| them(t));
    nguon.0.iter().for_each(|x| them(&x.0));
    for p in phien {
        if la_ocr(p)? {
            let dv = o_chu(p, "don_vi")?;
            them(dv);
            cua.push((p, chuan_tdp(dv)));
        }
    }
    let so_bg = if so_bg.rong() { None } else { Some(tu(so_bg)?) };
    let da_giao = so_bg.map(muc_luc).unwrap_or_default();
    let mut ra = Vec::new();
    for (k, t) in &ten.ds {
        let mut ho_so = 0;
        for (tn, n) in &nguon.0 {
            if chuan_tdp(tn) == *k {
                ho_so = cong_so(ho_so, nguyen(n)?)?;
            }
        }
        let (mut dem, mut dang_chay) = ([0_i64; 6], false); // da_ocr, dong, da_kiem, chua_kiem, loai_bo, so_bao_cao
        let (mut bao_cao, mut rs_luc, mut ocr_luc) = (None::<(Option<Gio>, &V)>, None::<Gio>, None::<Gio>);
        let (mut cac_ma, mut don, mut kiem) = (Vec::new(), V::Rong, HashSet::new());
        for (p, _) in cua.iter().filter(|x| x.1 == *k) {
            let ma = o_chu(p, "ma")?;
            cac_ma.push(ma);
            for m in o::cac_chu(o::hoac(get(p, "ma_da_kiem"), &V::Ds(Vec::new())))? {
                kiem.insert(khoa_ma_ho_so(m));
            }
            let rs = o::tu_hoac(lay_o(p, "ra_soat")?)?;
            let cac_bc = lay_o(p, "bao_cao")?.ds()?;
            let so_ho_so = nguyen(lay_o(p, "ho_so")?)?;
            if lay_o(p, "loai")?.chu() == Some("ddk") {
                let mut d = Tu::default();
                d.dat("ho_so", so_ho_so);
                d.dat("dong", so_0(rs, "dong")?);
                d.dat("da_kiem", so_0(rs, DA_KIEM)? + so_0(rs, LOAI_BO)?);
                d.dat("chua_kiem", so_0(rs, CHUA_KIEM)?);
                d.dat("bao_cao", cac_bc.last().cloned());
                don = V::Tu(d);
                continue;
            }
            dang_chay = dang_chay || lay_o(p, "dang_chay")?.co();
            let so = [
                so_ho_so,
                so_0(rs, "dong")?,
                so_0(rs, DA_KIEM)?,
                so_0(rs, CHUA_KIEM)?,
                so_0(rs, LOAI_BO)?,
                i64::try_from(cac_bc.len()).unwrap_or(0),
            ];
            for (a, b) in dem.iter_mut().zip(so) {
                *a = cong_so(*a, b)?;
            }
            if let Some(b) = cac_bc.last() {
                let l = luc(lay_o(tu(b)?, "luc")?)?; // None như datetime.min
                if bao_cao.is_none_or(|x| l > x.0) {
                    bao_cao = Some((l, b));
                }
            }
            rs_luc = rs_luc.max(luc(lay_o(p, "ra_soat_luc")?)?);
            ocr_luc = ocr_luc.max(luc(lay_o(p, "ocr_luc")?)?);
        }
        let v_gio = |g: Option<Gio>| g.map_or(V::Rong, Gio::thanh_v);
        let mut r = Tu::default();
        r.dat("thon", t.as_str());
        r.dat("ho_so", ho_so);
        r.dat("da_ocr", dem[0]);
        r.dat("dang_chay", dang_chay);
        r.dat("dong", dem[1]);
        r.dat("da_kiem", dem[2]);
        r.dat("chua_kiem", dem[3]);
        r.dat("loai_bo", dem[4]);
        r.dat("bao_cao", bao_cao.map(|x| x.1.clone()));
        r.dat("so_bao_cao", dem[5]);
        r.dat("ra_soat_luc", v_gio(rs_luc));
        r.dat("ocr_luc", v_gio(ocr_luc));
        r.dat("phien", o::ds_chu(cac_ma.iter().copied()));
        r.dat("don", don);
        let (mut da, mut cho) = (V::Rong, V::Rong);
        if let Some(so_bg) = so_bg {
            let mut n = 0;
            for (_, d) in &so_bg.0 {
                let d = tu(d)?;
                let cua_thon = chuan_tdp(&chu(d, "thon")?) == *k;
                n += i64::from(cua_thon || get(d, "phien").chu().is_some_and(|p| cac_ma.contains(&p)));
            }
            da = V::So(n);
            cho = o::so_dem(kiem.iter().filter(|x| !da_giao.contains_key(x.as_str())).count());
        }
        r.dat("da_ban_giao", da);
        r.dat("cho_ban_giao", cho);
        let viec = viec_tiep_theo(&r)?;
        r.dat("viec", viec);
        ra.push(V::Tu(r));
    }
    Ok(ra)
}

/// Các phần đã tính của một địa bàn, cho [`tong_hop`].
pub struct PhanDaTinh<'a> {
    pub dia_ban: &'a V,
    pub ten: &'a V,
    pub phien: &'a [V],
    pub thon: &'a [V],
    pub so: &'a V,
    pub gom: &'a [V],
    pub chi_tiet: &'a V,
    pub theo_to: &'a V,
    pub so_bg: &'a V,
    pub loi_bg: &'a V,
}

/// `tien_do.tong_hop`
pub fn tong_hop(x: &PhanDaTinh) -> Kq<Tu> {
    let thon = x.thon.iter().map(tu).collect::<Kq<Vec<_>>>()?;
    let mut pl = Vec::new();
    for p in x.phien {
        let p = lay_o(tu(p)?, "phan_loai")?;
        if p.co() {
            pl.push(tu(p)?);
        }
    }
    // sum(x[k] or 0); None khi mọi phiên đều None
    let cong_pl = |k: &str| {
        let (mut n, mut co) = (0, false);
        for p in &pl {
            let v = lay_o(p, k)?;
            co = co || !v.rong();
            n = cong_so(n, nguyen_hoac(v)?)?;
        }
        Ok::<(i64, bool), Loi>((n, co))
    };
    let cong_thon = |k: &str| {
        let mut n = 0;
        for t in &thon {
            n = cong_so(n, nguyen(lay_o(t, k)?)?)?;
        }
        Ok::<i64, Loi>(n)
    };
    let cong_don = |k: &str| {
        let mut n = 0;
        for t in &thon {
            let d = lay_o(t, "don")?;
            if d.co() {
                n = cong_so(n, nguyen(lay_o(tu(d)?, k)?)?)?;
            }
        }
        Ok::<i64, Loi>(n)
    };
    let so = if x.so.co() { Some(tu(x.so)?) } else { None };
    let o_so = |k: &str| so.map_or(Ok(V::Rong), |s| chep(s, k));
    let o_ngoai = |k: &str| so.map_or(Ok(V::Rong), |s| chep(tu(lay_o(s, "ngoai")?)?, k));
    let mut tong = Tu::default();
    let (thua_b1, _) = cong_pl("so_thua")?;
    tong.dat("thua_buoc1", (thua_b1 != 0).then_some(thua_b1));
    let ct = x.chi_tiet;
    tong.dat(
        "b1_da_quy_chu",
        if ct.co() {
            chep(tu(lay_o(tu(ct)?, "tong")?)?, "da_quy_chu")?
        } else {
            V::Rong
        },
    );
    for (k, cot) in [("b1_co_chu", "co_chu"), ("b1_can_quy_chu", "can_quy_chu")] {
        let (n, co) = cong_pl(cot)?;
        tong.dat(k, co.then_some(n));
    }
    for k in ["ho_so", "da_ocr", "dong", "da_kiem", "chua_kiem", "loai_bo"] {
        tong.dat(k, cong_thon(k)?);
    }
    tong.dat("so_bao_cao", cong_thon("so_bao_cao")? + i64::try_from(x.gom.len()).unwrap_or(0));
    let mut co_bc = 0;
    for t in &thon {
        co_bc += i64::from(lay_o(t, "bao_cao")?.co());
    }
    tong.dat("thon_co_bao_cao", co_bc);
    tong.dat("so_thon", o::so_dem(thon.len()));
    tong.dat("don_ho_so", cong_don("ho_so")?);
    tong.dat("don_chua_kiem", cong_don("chua_kiem")?);
    for k in ["so_thua", "da_thu_gcn", "don_da_nop"] {
        tong.dat(k, o_so(k)?);
    }
    tong.dat("ngoai_so_thua", o_ngoai("so_thua")?);
    tong.dat("ngoai_da_thu_gcn", o_ngoai("da_thu_gcn")?);
    let (mut da, mut cho) = (V::Rong, V::Rong);
    if !x.so_bg.rong() {
        da = o::so_dem(tu(x.so_bg)?.0.len());
        cho = V::So(cong_thon("cho_ban_giao")?);
    }
    tong.dat("da_ban_giao", da);
    tong.dat("cho_ban_giao", cho);
    let mut moc: Option<Gio> = None;
    let mut them = |v: &V| -> Kq<()> {
        moc = moc.max(luc(v)?);
        Ok(())
    };
    for p in &pl {
        them(lay_o(p, "luc")?)?;
    }
    for t in &thon {
        them(lay_o(t, "ocr_luc")?)?;
        them(lay_o(t, "ra_soat_luc")?)?;
        let bc = lay_o(t, "bao_cao")?;
        if bc.co() {
            them(lay_o(tu(bc)?, "luc")?)?;
        }
    }
    for b in x.gom {
        them(lay_o(tu(b)?, "luc")?)?;
    }
    if let Some(s) = so {
        them(lay_o(s, "luc")?)?;
    }
    let mut ra = Tu::default();
    ra.dat("dia_ban", x.dia_ban.clone());
    ra.dat("ten", x.ten.clone());
    ra.dat("phien", x.phien.to_vec());
    ra.dat("thon", x.thon.to_vec());
    ra.dat("so", x.so.clone());
    ra.dat("bao_cao_gom", x.gom.to_vec());
    ra.dat("tong", V::Tu(tong));
    ra.dat("phan_loai", ct.clone());
    ra.dat("theo_to", x.theo_to.clone());
    ra.dat("su_kien", su_kien(x.phien, x.gom)?);
    ra.dat("cap_nhat", moc.map_or(V::Rong, Gio::thanh_v));
    ra.dat("co_du_lieu", !x.phien.is_empty() || x.so.co() || !x.thon.is_empty());
    ra.dat("loi_ban_giao", x.loi_bg.clone());
    Ok(ra)
}

// ---------------------------------------------------------------- chuỗi thời gian
/// `tien_do.su_kien`
pub fn su_kien(phien: &[V], bao_cao_gom: &[V]) -> Kq<Vec<V>> {
    const CA_XA: &str = "(cả xã)";
    let mut ra: Vec<(Gio, V)> = Vec::new();
    let mut them = |g: Gio, loai: &str, thon: &str, so: V| {
        let mut d = Tu::default();
        d.dat("luc", g.thanh_v());
        d.dat("loai", loai);
        d.dat("thon", thon);
        d.dat("so", so);
        ra.push((g, V::Tu(d)));
    };
    for p in phien {
        let p = tu(p)?;
        let dv = o_chu(p, "don_vi")?;
        let thon = if lay_o(p, "loai")?.chu() == Some("ddk") {
            format!("{dv} (đơn)")
        } else {
            dv.to_string()
        };
        for l in lay_o(p, "lan_chay")?.ds()? {
            let [g, n] = l.ds()? else {
                return khong_chac("lần chạy không phải cặp");
            };
            if n.co() {
                let Some(g) = luc(g)? else {
                    return khong_chac("lần chạy không có giờ");
                };
                them(g, "ocr", &thon, n.clone());
            }
        }
        for b in lay_o(p, "bao_cao")?.ds()? {
            if let Some(g) = luc(lay_o(tu(b)?, "luc")?)? {
                them(g, "bao_cao", &thon, V::So(1));
            }
        }
        let pl = lay_o(p, "phan_loai")?;
        if pl.co() {
            let pl = tu(pl)?;
            if let Some(g) = luc(lay_o(pl, "luc")?)? {
                let n = lay_o(pl, "so_thua")?;
                let n = if n.co() { n.clone() } else { V::So(0) };
                them(g, "phan_loai", if dv.is_empty() { CA_XA } else { dv }, n);
            }
        }
    }
    for b in bao_cao_gom {
        if let Some(g) = luc(lay_o(tu(b)?, "luc")?)? {
            them(g, "bao_cao", CA_XA, V::So(1));
        }
    }
    ra.sort_by_key(|x| x.0);
    Ok(ra.into_iter().map(|x| x.1).collect())
}

/// `tien_do.dau_ky`: thứ Hai của tuần, hoặc mùng 1
pub fn dau_ky(ngay: Ngay, tuan: bool) -> Kq<Ngay> {
    if tuan {
        cong_ngay(ngay, -thu(ngay))
    } else {
        Ok(Ngay { ngay: 1, ..ngay })
    }
}

/// `tien_do.nhan_ky`
pub fn nhan_ky(dau: Ngay, tuan: bool) -> Kq<String> {
    if tuan {
        Ok(format!("T{:02} · {:02}/{:02}", tuan_iso(dau), dau.ngay, dau.thang))
    } else if dau.nam < 1000 {
        khong_chac("năm dưới 1000")
    } else {
        Ok(format!("{:02}/{}", dau.thang, dau.nam))
    }
}

/// `tien_do.cac_ky`
pub fn cac_ky(tu_ngay: Ngay, den: Ngay, tuan: bool) -> Kq<Vec<Ngay>> {
    let (mut d, cuoi) = (dau_ky(tu_ngay, tuan)?, dau_ky(den, tuan)?);
    let mut ra = Vec::new();
    while d <= cuoi {
        ra.push(d);
        d = if tuan {
            cong_ngay(d, 7)?
        } else if d.thang < 12 {
            Ngay { thang: d.thang + 1, ..d }
        } else if d.nam >= 9999 {
            return khong_chac("năm 10000"); // Python: ValueError "year 10000 is out of range"
        } else {
            Ngay {
                nam: d.nam + 1,
                thang: 1,
                ..d
            }
        };
    }
    Ok(ra)
}

/// `tien_do.gom`; `den`: ngày cuối trục
pub fn gom(su_kien: &[V], loai: &V, tuan: bool, den: Ngay) -> Kq<V> {
    let mut sk = Vec::new();
    for e in su_kien {
        let e = tu(e)?;
        if lay_o(e, "loai")?.bang(loai)? {
            let Some(g) = luc(lay_o(e, "luc")?)? else {
                return khong_chac("sự kiện không có giờ");
            };
            sk.push((g, o_chu(e, "thon")?, nguyen(lay_o(e, "so")?)?));
        }
    }
    let (Some(dau), Some(cuoi)) = (sk.iter().map(|x| x.0).min(), sk.iter().map(|x| x.0).max()) else {
        return Ok(V::Rong);
    };
    let ks = cac_ky(dau.ngay, den.max(cuoi.ngay), tuan)?;
    // sorted(set, key=casefold): hai tên chỉ khác hoa thường thì Python xếp theo thứ tự băm (mỗi lần chạy một khác)
    let mut thon: Vec<(String, &str)> = o::bo_trung(sk.iter().map(|x| x.1))
        .into_iter()
        .map(|t| (py::casefold(t), t))
        .collect();
    thon.sort_unstable();
    let mut dem: BTreeMap<(Ngay, &str), i64> = BTreeMap::new();
    for (g, t, n) in &sk {
        let o_dem = dem.entry((dau_ky(g.ngay, tuan)?, t)).or_default();
        *o_dem = cong_so(*o_dem, *n)?;
    }
    let (mut nhan, mut bang, mut cong_don, mut tong) = (Vec::new(), Vec::new(), Vec::new(), 0);
    for k in ks {
        let nh = nhan_ky(k, tuan)?;
        for (_, t) in &thon {
            let n = dem.get(&(k, *t)).copied().unwrap_or(0);
            tong = cong_so(tong, n)?;
            let mut d = Tu::default();
            d.dat("Kỳ", nh.as_str());
            d.dat("Thôn", *t);
            d.dat("Số", n);
            bang.push(V::Tu(d));
        }
        cong_don.push(V::Bo(vec![V::from(nh.as_str()), V::So(tong)]));
        nhan.push(nh);
    }
    let mut ra = Tu::default();
    ra.dat("ky", nhan);
    ra.dat("thon", o::ds_chu(thon.iter().map(|x| x.1)));
    ra.dat("bang", bang);
    ra.dat("cong_don", cong_don);
    Ok(V::Tu(ra))
}

// ---------------------------------------------------------------- mốc chụp hàng ngày
/// `tien_do.noi_dung_moc`
pub fn noi_dung_moc(kq: &Tu, luc: Gio) -> Kq<Tu> {
    let t = tu(lay_o(kq, "tong")?)?;
    let mut tong = Tu::default();
    for k in [
        "da_kiem",
        "chua_kiem",
        "loai_bo",
        "dong",
        "da_ocr",
        "da_thu_gcn",
        "don_da_nop",
        "so_thua",
        "ngoai_so_thua",
        "ngoai_da_thu_gcn",
        "b1_da_quy_chu",
    ] {
        tong.dat(k, chep(t, k)?);
    }
    let mut thon = Dict::default();
    for r in lay_o(kq, "thon")?.ds()? {
        let r = tu(r)?;
        let mut d = Tu::default();
        for k in ["da_kiem", "chua_kiem", "da_ocr"] {
            d.dat(k, chep(r, k)?);
        }
        thon.dat(o_chu(r, "thon")?, V::Tu(d));
    }
    let mut ra = Tu::default();
    ra.dat("luc", luc.iso_giay());
    ra.dat("tong", V::Tu(tong));
    ra.dat("thon", thon.v());
    Ok(ra)
}

const CHI_SO_MOC: [(&str, &str); 5] = [
    ("da_kiem", "Dòng đã kiểm"),
    ("da_thu_gcn", "Thửa đã thu GCN (sổ)"),
    ("don_da_nop", "Thửa đã nộp đơn ĐKĐĐ (sổ)"),
    ("da_ocr", "Hồ sơ đã OCR"),
    ("b1_da_quy_chu", "Thửa đã quy chủ (Bước 1)"),
];

/// `tien_do.chuoi_moc`; moc = [(date, {'tong'})]
pub fn chuoi_moc(moc: &[V], tuan: bool) -> Kq<V> {
    let mut ds = Vec::new();
    for m in moc {
        let [n, d] = m.ds()? else {
            return khong_chac("mốc không phải cặp");
        };
        let Some(n) = n.ngay() else {
            return khong_chac("mốc không có ngày");
        };
        ds.push((n, tu(lay_o(tu(d)?, "tong")?)?));
    }
    let (Some(dau), Some(cuoi_ds)) = (ds.first(), ds.last()) else {
        return Ok(V::Rong);
    };
    let mut ngay = Vec::new();
    let mut cuoi: BTreeMap<Ngay, &Tu> = BTreeMap::new();
    for (n, t) in &ds {
        let mut d = Tu::default();
        d.dat("Ngày", *n);
        for (k, nh) in CHI_SO_MOC {
            let v = get(t, k);
            d.dat(nh, if v.co() { v.clone() } else { V::So(0) });
        }
        ngay.push(V::Tu(d));
        cuoi.insert(dau_ky(*n, tuan)?, t);
    }
    let (mut truoc, mut bang): (Option<&Tu>, _) = (None, Vec::new());
    for k in cac_ky(dau.0, cuoi_ds.0, tuan)? {
        let Some(t) = cuoi.get(&k) else { continue };
        // `truoc or t`: dict rỗng cũng coi như chưa có mốc trước
        let cu = truoc.filter(|x| !x.0.is_empty()).unwrap_or(t);
        let mut d = Tu::default();
        d.dat("Kỳ", nhan_ky(k, tuan)?);
        for (c, nh) in CHI_SO_MOC {
            d.dat(nh, nguyen_hoac(get(t, c))? - nguyen_hoac(get(cu, c))?);
        }
        bang.push(V::Tu(d));
        truoc = Some(t);
    }
    let mut ra = Tu::default();
    ra.dat("ngay", ngay);
    ra.dat("ky", bang);
    Ok(V::Tu(ra))
}
