//! Chia phiên Rà soát OCR và gộp bảng trả về bằng so ba chiều (ui/core/chia_gop_ra_soat.py). Đọc ghi xlsx / ZIP / JSON ở lại Python.

use std::collections::{HashMap, HashSet};

use crate::gia::{Tu, V};
use crate::loi::{Kq, Loi, khong_chac};
use crate::ma::ten_thu_muc_ho_so;
use crate::py::{self, noi_tu};
use crate::ui_core::gio::{Gio, hien_ngay};
use crate::ui_core::o::{self, Dict, chi_chu, dat, get, la_ngay, o as lay_o, o_chu, tu};
use crate::ui_core::ra_soat::{DATA_COLUMNS, STATUS_CHUA, duoi_id, ly_do_khong_xoa, tieu_de_cot};

const NGUON_GOC: &str = "goc";
const NGUON_CHINH: &str = "chinh";
const XOA: &str = "xoa";
const GIU: &str = "giu";
const TU_GOP: &str = "tu_gop";
const XUNG_DOT: &str = "xung_dot";

/// COT_SO: cột đem so
fn cot_so() -> impl Iterator<Item = &'static str> {
    ["_trang_thai", "_ghi_chu"].into_iter().chain(DATA_COLUMNS.iter().map(|x| x.0))
}

fn vi_tri_cot(c: &str) -> usize {
    cot_so().position(|x| x == c).unwrap_or(usize::MAX)
}

/// NHAN_COT
fn nhan_cot(c: &str) -> Kq<String> {
    match c {
        "_trang_thai" => Ok("Trạng thái rà soát".to_string()),
        "_ghi_chu" => Ok("Ghi chú người kiểm".to_string()),
        _ => DATA_COLUMNS
            .iter()
            .find(|x| x.0 == c)
            .map_or_else(|| khong_chac("cột lạ"), |x| Ok(tieu_de_cot(x.0, x.1))),
    }
}

// ---------------------------------------------------------------- giá trị ô
fn khong_none(v: &V) -> &V {
    if v.rong() { o::CHU_TRONG } else { v }
}

/// `chia_gop_ra_soat.cell_value`
pub fn gia_tri<'a>(r: &'a Tu, cot: &str) -> &'a V {
    khong_none(get(r, if cot == "_ghi_chu" { "_ghi_chu_kiem" } else { cot }))
}

/// `chia_gop_ra_soat.cells_equal`: None = '', số lệch < 1e-9
pub fn bang_nhau(a: &V, b: &V) -> Kq<bool> {
    let (a, b) = (khong_none(a), khong_none(b));
    match (a.that(), b.that(), o::so(a), o::so(b)) {
        (V::So(x), V::So(y), ..) => Ok(x == y),
        (_, _, Some(x), Some(y)) => Ok((x - y).abs() < 1e-9),
        _ => a.bang(b),
    }
}

/// `chia_gop_ra_soat.display_text`
pub fn chu_hien(v: &V) -> Kq<String> {
    if v.trong() {
        return Ok(String::new());
    }
    if let Some(n) = la_ngay(v)? {
        return hien_ngay(n);
    }
    match v.that() {
        V::Thuc(x) if x.is_finite() && x.fract() == 0.0 => Ok(if *x == 0.0 { "0".to_string() } else { format!("{x:.0}") }),
        V::Thuc(x) => Ok(o::g10(*x)),
        v => v.str(),
    }
}

/// `chia_gop_ra_soat._khoa_dong`: dấu vân một dòng
fn khoa_dong(r: &Tu) -> Kq<Vec<String>> {
    let mut ra = vec![o_chu(r, "_ma_ho_so")?.to_string()];
    for c in cot_so() {
        ra.push(chu_hien(gia_tri(r, c))?);
    }
    Ok(ra)
}

/// `.+#tay\d+`
fn dong_tay(id: &str) -> bool {
    duoi_id(id)
        .and_then(|d| d.strip_prefix("tay"))
        .is_some_and(|d| !d.is_empty() && d.chars().all(py::la_d))
}

// ---------------------------------------------------------------- chia
/// `chia_gop_ra_soat.table_records`
pub fn ho_so_cua_bang(rows: &[V]) -> Kq<V> {
    let mut kq: Dict<(i64, i64)> = Dict::default();
    for r in rows {
        let r = tu(r)?;
        let ma = lay_o(r, "_ma_ho_so")?;
        if !ma.co() {
            continue;
        }
        let d = kq.mac_dinh(chi_chu(ma)?, || (0, 0));
        d.0 += 1;
        d.1 += i64::from(lay_o(r, "_trang_thai")?.chu() == Some(STATUS_CHUA));
    }
    let mot = |(ma, (n, chua)): (String, (i64, i64))| {
        let mut d = Tu::default();
        d.dat("ma", ma);
        d.dat("so_dong", n);
        d.dat("chua", chua);
        V::Tu(d)
    };
    Ok(V::Ds(kq.ds.into_iter().map(mot).collect()))
}

/// Phần của một người: (tên, tên file, mã hồ sơ)
pub type Phan = (String, String, Vec<String>);

/// `chia_gop_ra_soat._validate_assignments`; Loi::GiaTri = câu cho người dùng
pub fn kiem_giao(giao: &[(String, Vec<&str>)], ma_bang: &HashSet<&str>) -> Kq<Vec<Phan>> {
    let sai = |cau: String| Err(Loi::GiaTri(cau));
    let (mut kq, mut da_ten, mut da_ma) = (Vec::new(), HashSet::new(), HashMap::new());
    for (ten, ma) in giao {
        let ten = noi_tu(ten);
        let tep = ten_thu_muc_ho_so(&ten);
        if ten.is_empty() || tep.is_empty() {
            return sai("Tên người nhận còn trống — gõ tên từng người.".to_string());
        }
        if !da_ten.insert(py::casefold(&tep)) {
            return sai(format!("Tên người nhận \"{ten}\" bị trùng — mỗi người một tên khác nhau."));
        }
        let ma = o::bo_trung(ma.iter().copied());
        if ma.is_empty() {
            return sai(format!(
                "{ten} chưa được giao hồ sơ nào — giao ít nhất một hồ sơ hoặc bỏ người này."
            ));
        }
        for m in &ma {
            if !ma_bang.contains(m) {
                return sai(format!("Hồ sơ {m} không có trong bảng rà soát — bấm ↻ Đọc lại rồi chia lại."));
            }
            if let Some(cu) = da_ma.insert((*m).to_string(), ten.clone()) {
                return sai(format!("Hồ sơ {m} đang giao cho cả {cu} và {ten} — mỗi hồ sơ chỉ giao một người."));
            }
        }
        kq.push((ten, tep, ma.into_iter().map(str::to_string).collect()));
    }
    if kq.is_empty() {
        return sai("Chưa giao hồ sơ cho ai.".to_string());
    }
    Ok(kq)
}

/// `chia_gop_ra_soat.display_time`
pub fn gio_hien(iso: &V) -> Kq<String> {
    let Some(s) = iso.chu() else { return iso.str_hoac() };
    match Gio::doc(s)? {
        Some((g, _)) => g.hien(),
        None => Ok(s.to_string()),
    }
}

/// `chia_gop_ra_soat.split_json`
pub fn lan_chia_json(c: &Tu) -> Kq<Tu> {
    let mut nguoi = Vec::new();
    for n in o::ds_hoac(get(c, "nguoi"))? {
        let n = tu(n)?;
        let md = |k, v: V| n.lay(k).cloned().unwrap_or(v);
        let gop = get(n, "gop");
        let mut d = Tu::default();
        d.dat("ten", lay_o(n, "ten")?.clone());
        d.dat("so_ho_so", o::so_dem(n.lay("ma").map_or(Ok(0), |m| Ok(m.ds()?.len()))?));
        d.dat("so_dong", md("so_dong", V::So(0)));
        d.dat("zip", md("zip", V::from("")));
        d.dat("thieu_ho_so", md("thieu_ho_so", V::Ds(Vec::new())));
        d.dat("gop", if gop.co() { gio_hien(gop)? } else { String::new() });
        nguoi.push(V::Tu(d));
    }
    let mut ra = Tu::default();
    ra.dat("id", lay_o(c, "id")?.clone());
    ra.dat("luc", gio_hien(get(c, "luc"))?);
    ra.dat("bang", o::get_chu(c, "bang"));
    ra.dat("nguoi", nguoi);
    Ok(ra)
}

/// `chia_gop_ra_soat.summarize_list` với n = 8
pub fn rut_gon(ds: &[&str], n: usize) -> String {
    let ds = o::bo_trung(ds.iter().copied());
    let dau: Vec<&str> = ds.iter().take(n).copied().collect();
    let con = if ds.len() > n {
        format!(" … (+{})", ds.len() - n)
    } else {
        String::new()
    };
    format!("{}{con}", dau.join(", "))
}

// ---------------------------------------------------------------- so ba chiều
/// Một bảng trả về đem so.
pub struct Ban<'a> {
    pub nhan: &'a str,
    pub rows: &'a [V],
    pub goc: &'a [V],
    /// mã hồ sơ được giao; None = cả bảng
    pub ma: Option<HashSet<&'a str>>,
    /// không có bản gốc: so thẳng với bảng chính
    pub hai_chieu: bool,
}

impl Ban<'_> {
    pub fn tu_v(v: &V) -> Kq<Ban<'_>> {
        let b = tu(v)?;
        let ma = lay_o(b, "ma")?;
        Ok(Ban {
            nhan: o_chu(b, "nhan")?,
            rows: lay_o(b, "rows")?.ds()?,
            goc: lay_o(b, "goc")?.ds()?,
            ma: if ma.rong() {
                None
            } else {
                Some(o::cac_chu(ma)?.into_iter().collect())
            },
            hai_chieu: get(b, "hai_chieu").co(),
        })
    }
}

struct OKhac<'a> {
    id: &'a str,
    ma: &'a V,
    cot: &'static str,
    goc: &'a V,
    chinh: &'a V,
    ban: Vec<(String, &'a V)>,
}

struct Xoa<'a> {
    ma: &'a V,
    nguon: Vec<String>,
    hai_chieu: bool,
    chinh_da_sua: bool,
}

/// Dòng của bảng kèm ID.
fn co_id<'a>(rows: &'a [V]) -> Kq<Vec<(&'a str, &'a Tu)>> {
    let mot = |r: &'a V| {
        let r = tu(r)?;
        Ok((o_chu(r, "_id")?, r))
    };
    rows.iter().map(mot).collect()
}

/// `Counter(_khoa_dong(r) for r in …)`
fn dem_khoa<'a>(ds: impl Iterator<Item = &'a Tu>) -> Kq<HashMap<Vec<String>, i64>> {
    let mut dem = HashMap::new();
    for r in ds {
        *dem.entry(khoa_dong(r)?).or_default() += 1;
    }
    Ok(dem)
}

/// Còn thì bớt một.
fn bot(dem: &mut HashMap<Vec<String>, i64>, k: &Vec<String>) -> bool {
    match dem.get_mut(k) {
        Some(n) if *n > 0 => {
            *n -= 1;
            true
        }
        _ => false,
    }
}

fn khac(a: &Tu, b: &Tu) -> Kq<Vec<&'static str>> {
    let mut ra = Vec::new();
    for c in cot_so() {
        if !bang_nhau(gia_tri(a, c), gia_tri(b, c))? {
            ra.push(c);
        }
    }
    Ok(ra)
}

fn sap<'a>(ds: &HashSet<&'a str>) -> Vec<&'a str> {
    let mut v: Vec<&str> = ds.iter().copied().collect();
    v.sort_unstable();
    v
}

/// `chia_gop_ra_soat.compare_tables` → {'o', 'them', 'xoa', 'canh_bao'}
#[allow(clippy::too_many_lines)]
pub fn so_sanh(chinh: &[V], ban: &[Ban]) -> Kq<Tu> {
    let ds_chinh = co_id(chinh)?;
    let cm: HashMap<&str, &Tu> = ds_chinh.iter().copied().filter(|x| !x.0.is_empty()).collect();
    let thu_tu: HashMap<&str, usize> = ds_chinh.iter().enumerate().map(|(i, x)| (x.0, i)).collect();
    let tay = ds_chinh.iter().filter(|x| x.0.is_empty() || dong_tay(x.0)).map(|x| x.1);
    let mut tay_chinh = dem_khoa(tay)?;
    let mut o_khac: Dict<OKhac> = Dict::default();
    let mut them: Vec<V> = Vec::new();
    let mut xoa: Dict<Xoa> = Dict::default();
    let mut canh_bao: Vec<String> = Vec::new();
    for (i, b) in ban.iter().enumerate() {
        let (nguon, nhan) = (format!("b{i}"), b.nhan);
        let ds_goc = co_id(b.goc)?;
        let mut goc: Dict<&Tu> = Dict::default();
        for (id, r) in ds_goc.iter().filter(|x| !x.0.is_empty()) {
            goc.dat(id, r);
        }
        let mut goc_khong_id = dem_khoa(ds_goc.iter().filter(|x| x.0.is_empty()).map(|x| x.1))?;
        let (mut thay, mut ngoai) = (HashSet::new(), HashSet::new());
        let (mut mat, mut la, mut trung_id, mut da_co) = (Vec::new(), Vec::new(), Vec::new(), 0);
        let ds_rows = co_id(b.rows)?;
        for &(id, r) in &ds_rows {
            let ma_v = lay_o(r, "_ma_ho_so")?;
            let ma = chi_chu(ma_v)?;
            if b.ma.as_ref().is_some_and(|p| !ma.is_empty() && !p.contains(ma)) {
                ngoai.insert(ma);
                continue;
            }
            if !id.is_empty() && thay.contains(id) {
                trung_id.push(id);
                continue;
            }
            if let Some(g) = goc.lay(id) {
                thay.insert(id);
                let doi = khac(r, g)?;
                if doi.is_empty() {
                    continue;
                }
                let Some(m) = cm.get(id) else {
                    mat.push(id);
                    continue;
                };
                for c in doi {
                    let it = o_khac.mac_dinh(&format!("{id}\0{c}"), || OKhac {
                        id,
                        ma: ma_v,
                        cot: c,
                        goc: gia_tri(g, c),
                        chinh: gia_tri(m, c),
                        ban: Vec::new(),
                    });
                    it.ban.push((nguon.clone(), gia_tri(r, c)));
                }
            } else if id.is_empty() || dong_tay(id) {
                let k = khoa_dong(r)?;
                if id.is_empty() && bot(&mut goc_khong_id, &k) {
                    continue; // dòng không ID đã có sẵn lúc chia
                }
                if ma.is_empty() {
                    canh_bao.push(format!("{nhan}: có dòng thêm tay không có Mã hồ sơ — bỏ qua."));
                    continue;
                }
                if bot(&mut tay_chinh, &k) {
                    da_co += 1; // gộp lại lần hai: dòng này đã vào bảng chính
                    continue;
                }
                let mut t = Tu::default();
                t.dat("khoa", format!("them|{}", them.len()));
                t.dat("nguon", nguon.as_str());
                t.dat("id", id);
                t.dat("ma", ma);
                t.dat("dong", V::Tu(r.clone()));
                them.push(V::Tu(t));
            } else {
                la.push(id);
            }
        }
        // so thẳng không có phần giao: hồ sơ vắng hẳn trong bảng đó là chưa ai làm
        let co_mat: Option<HashSet<&str>> = if b.hai_chieu && b.ma.is_none() {
            let cac = ds_rows.iter().map(|x| o_chu(x.1, "_ma_ho_so")).collect::<Kq<Vec<_>>>()?;
            Some(cac.into_iter().filter(|m| !m.is_empty()).collect())
        } else {
            None
        };
        let mut vang = HashSet::new();
        for (id, g) in &goc.ds {
            let Some(m) = cm.get(id.as_str()) else { continue };
            if thay.contains(id.as_str()) {
                continue;
            }
            let ma_v = lay_o(g, "_ma_ho_so")?;
            let ma = chi_chu(ma_v)?;
            if b.ma.as_ref().is_some_and(|p| !p.contains(ma)) {
                continue;
            }
            if co_mat.as_ref().is_some_and(|p| !p.contains(ma)) {
                vang.insert(ma);
                continue;
            }
            let da_sua = !khac(m, g)?.is_empty();
            let x = xoa.mac_dinh(id, || Xoa {
                ma: ma_v,
                nguon: Vec::new(),
                hai_chieu: true,
                chinh_da_sua: da_sua,
            });
            x.nguon.push(nguon.clone());
            x.hai_chieu &= b.hai_chieu;
        }
        if !ngoai.is_empty() {
            let ds = rut_gon(&sap(&ngoai), 8);
            canh_bao.push(format!("{nhan}: bỏ qua dòng của hồ sơ không giao cho người này ({ds})."));
        }
        if !vang.is_empty() {
            let ds = rut_gon(&sap(&vang), 8);
            canh_bao.push(format!(
                "{nhan}: không có {} hồ sơ của bảng chính — coi là chưa làm, giữ nguyên ({ds}).",
                vang.len()
            ));
        }
        if !mat.is_empty() {
            let ds = rut_gon(&mat, 8);
            canh_bao.push(format!("{nhan}: bỏ qua phần sửa của dòng không còn trong bảng chính ({ds})."));
        }
        if !la.is_empty() {
            let ds = rut_gon(&la, 8);
            canh_bao.push(format!("{nhan}: bỏ qua dòng có ID không có ở bản gốc ({ds})."));
        }
        if !trung_id.is_empty() {
            let ds = rut_gon(&trung_id, 8);
            canh_bao.push(format!("{nhan}: ID dòng bị lặp ({ds}) — chỉ lấy dòng đầu."));
        }
        if da_co > 0 {
            canh_bao.push(format!(
                "{nhan}: {da_co} dòng thêm tay đã có trong bảng chính (bảng này gộp rồi?) — không thêm lần nữa."
            ));
        }
    }
    let vi_tri = |id: &str| thu_tu.get(id).copied().unwrap_or(0);
    let mut ds_o = Vec::new();
    for (_, it) in &o_khac.ds {
        let mut khac_nhau: Vec<&V> = Vec::new();
        for (_, v) in &it.ban {
            let mut co = false;
            for k in &khac_nhau {
                co = co || bang_nhau(v, k)?;
            }
            if !co {
                khac_nhau.push(v);
            }
        }
        let chinh_doi = !bang_nhau(it.chinh, it.goc)?;
        let mot = match khac_nhau[..] {
            [v] => Some(v),
            _ => None,
        };
        if let Some(v) = mot
            && bang_nhau(it.chinh, v)?
        {
            continue; // bảng chính đã mang đúng giá trị này
        }
        let dau = it.ban.first().filter(|_| mot.is_some() && !chinh_doi).map(|x| x.0.as_str());
        ds_o.push(((vi_tri(it.id), vi_tri_cot(it.cot)), it, dau));
    }
    ds_o.sort_by_key(|x| x.0);
    let mot_o = |(_, it, dau): (_, &OKhac, Option<&str>)| {
        let mut d = Tu::default();
        d.dat("khoa", format!("o|{}|{}", it.id, it.cot));
        d.dat("id", it.id);
        d.dat("ma", it.ma.clone());
        d.dat("cot", it.cot);
        d.dat("goc", it.goc.clone());
        d.dat("chinh", it.chinh.clone());
        let mut ban = Tu::default();
        for (k, v) in &it.ban {
            dat(&mut ban, k, (*v).clone());
        }
        d.dat("ban", V::Tu(ban));
        d.dat("loai", if dau.is_some() { TU_GOP } else { XUNG_DOT });
        d.dat("chon", dau);
        V::Tu(d)
    };
    let ds_o: Vec<V> = ds_o.into_iter().map(mot_o).collect();
    let mut sap_xoa: Vec<(String, Xoa)> = xoa.ds;
    sap_xoa.sort_by_key(|x| vi_tri(&x.0));
    let mut ds_xoa = Vec::new();
    for (id, x) in sap_xoa {
        let Some(m) = cm.get(id.as_str()) else { continue };
        let ly_do = ly_do_khong_xoa(chinh, m)?.unwrap_or_default();
        let chon = if !ly_do.is_empty() || x.hai_chieu {
            Some(GIU)
        } else if x.chinh_da_sua {
            None
        } else {
            Some(XOA)
        };
        let mut d = Tu::default();
        d.dat("khoa", format!("xoa|{id}"));
        d.dat("id", id);
        d.dat("ma", x.ma.clone());
        d.dat("nguon", x.nguon);
        d.dat("hai_chieu", x.hai_chieu);
        d.dat("chinh_da_sua", x.chinh_da_sua);
        d.dat("ly_do", ly_do);
        d.dat("chon", chon);
        ds_xoa.push(V::Tu(d));
    }
    let mut ra = Tu::default();
    ra.dat("o", ds_o);
    ra.dat("them", them);
    ra.dat("xoa", ds_xoa);
    ra.dat("canh_bao", canh_bao);
    Ok(ra)
}

/// `chia_gop_ra_soat.result_json`; `ban` = [(nhãn, so thẳng)]
pub fn ket_qua_json(ss: &Tu, ban: &[(&str, bool)], chinh: &[V]) -> Kq<Tu> {
    let nhan = |k: &V| {
        let i = k.chu().and_then(|k| k.strip_prefix('b')).and_then(|i| i.parse::<usize>().ok());
        i.and_then(|i| ban.get(i)).map_or_else(|| khong_chac("nguồn lạ"), |b| Ok(b.0))
    };
    let mut ten_chu: HashMap<&str, String> = HashMap::new();
    for r in chinh {
        let r = tu(r)?;
        ten_chu.insert(o_chu(r, "_id")?, chu_hien(get(r, "H"))?);
    }
    let chep = |d: &Tu, k: &str| Ok::<V, Loi>(lay_o(d, k)?.clone());
    let mut nguon = Vec::new();
    for (i, b) in ban.iter().enumerate() {
        let mut d = Tu::default();
        d.dat("ma", format!("b{i}"));
        d.dat("nhan", b.0);
        nguon.push(V::Tu(d));
    }
    let (mut ds_o, mut them, mut xoa) = (Vec::new(), Vec::new(), Vec::new());
    let (mut tu_gop, mut xung_dot) = (0_i64, 0_i64);
    for it in lay_o(ss, "o")?.ds()? {
        let it = tu(it)?;
        let loai = lay_o(it, "loai")?;
        tu_gop += i64::from(loai.chu() == Some(TU_GOP));
        xung_dot += i64::from(loai.chu() == Some(XUNG_DOT));
        let mut ban = Tu::default();
        for (k, v) in &tu(lay_o(it, "ban")?)?.0 {
            ban.0.push((k.clone(), V::Chu(chu_hien(v)?)));
        }
        let mut d = Tu::default();
        for k in ["khoa", "id", "ma"] {
            d.dat(k, chep(it, k)?);
        }
        d.dat("cot", nhan_cot(o_chu(it, "cot")?)?);
        d.dat("goc", chu_hien(lay_o(it, "goc")?)?);
        d.dat("chinh", chu_hien(lay_o(it, "chinh")?)?);
        d.dat("ban", V::Tu(ban));
        d.dat("loai", loai.clone());
        d.dat("chon", chep(it, "chon")?);
        ds_o.push(V::Tu(d));
    }
    for t in lay_o(ss, "them")?.ds()? {
        let t = tu(t)?;
        let r = tu(lay_o(t, "dong")?)?;
        let mut o_dong = Vec::new();
        for c in cot_so().skip(1) {
            let v = gia_tri(r, c);
            if !v.trong() {
                o_dong.push(o::ds_chu([nhan_cot(c)?, chu_hien(v)?]));
            }
        }
        let mut d = Tu::default();
        d.dat("khoa", chep(t, "khoa")?);
        d.dat("nguon", chep(t, "nguon")?);
        d.dat("nguoi", nhan(lay_o(t, "nguon")?)?);
        d.dat("id", chep(t, "id")?);
        d.dat("ma", chep(t, "ma")?);
        d.dat("trang_thai", chep(r, "_trang_thai")?);
        d.dat("o", o_dong);
        them.push(V::Tu(d));
    }
    for x in lay_o(ss, "xoa")?.ds()? {
        let x = tu(x)?;
        let id = o_chu(x, "id")?;
        let nguoi = lay_o(x, "nguon")?.ds()?.iter().map(nhan).collect::<Kq<Vec<_>>>()?;
        let mut d = Tu::default();
        d.dat("khoa", chep(x, "khoa")?);
        d.dat("id", id);
        d.dat("ma", chep(x, "ma")?);
        d.dat("ten", ten_chu.get(id).map_or("", String::as_str));
        d.dat("nguoi", o::ds_chu(nguoi));
        for k in ["chinh_da_sua", "ly_do", "chon"] {
            d.dat(k, chep(x, k)?);
        }
        xoa.push(V::Tu(d));
    }
    let mut tk = Tu::default();
    tk.dat("tu_gop", tu_gop);
    tk.dat("xung_dot", xung_dot);
    tk.dat("them", o::so_dem(them.len()));
    tk.dat("xoa", o::so_dem(xoa.len()));
    let mut ra = Tu::default();
    ra.dat("nguon", nguon);
    ra.dat("so_thang", ban.iter().all(|b| b.1));
    ra.dat("o", ds_o);
    ra.dat("them", them);
    ra.dat("xoa", xoa);
    ra.dat("canh_bao", chep(ss, "canh_bao")?);
    ra.dat("thong_ke", V::Tu(tk));
    Ok(ra)
}

/// `chon.get(khóa) or mặc định`
fn lua_chon<'a>(it: &'a Tu, chon: &'a Tu) -> Kq<&'a V> {
    Ok(o::hoac(get(chon, o_chu(it, "khoa")?), lay_o(it, "chon")?))
}

/// `chia_gop_ra_soat.unresolved_choices` → khóa các mục chưa có lựa chọn
pub fn chua_chon(kq: &Tu, chon: &Tu) -> Kq<Vec<String>> {
    let mut ra = Vec::new();
    for nhom in ["o", "xoa"] {
        for it in lay_o(kq, nhom)?.ds()? {
            let it = tu(it)?;
            if lua_chon(it, chon)?.rong() {
                ra.push(o_chu(it, "khoa")?.to_string());
            }
        }
    }
    Ok(ra)
}

/// `chia_gop_ra_soat.write_plan`: việc phải ghi của `apply_merge`. Loi::GiaTri: còn chỗ chưa chọn, lựa chọn không hợp lệ.
pub fn ke_hoach_ghi(kq: &Tu, chon: &Tu, chinh: &[V]) -> Kq<Tu> {
    let thieu = chua_chon(kq, chon)?.len();
    if thieu > 0 {
        return Err(Loi::GiaTri(format!("Còn {thieu} chỗ xung đột chưa chọn — chọn hết rồi ghi.")));
    }
    let mut ds_xoa = Vec::new();
    for x in lay_o(kq, "xoa")?.ds()? {
        let x = tu(x)?;
        if lua_chon(x, chon)?.chu() == Some(XOA) {
            ds_xoa.push(o_chu(x, "id")?);
        }
    }
    let bo: HashSet<&str> = ds_xoa.iter().copied().collect();
    let mut changes: Dict<Tu> = Dict::default();
    let (mut so_o, mut co_tt) = (0_i64, false);
    for it in lay_o(kq, "o")?.ds()? {
        let it = tu(it)?;
        let (id, cot) = (o_chu(it, "id")?, o_chu(it, "cot")?);
        let c = lua_chon(it, chon)?;
        if c.chu() == Some(NGUON_CHINH) || bo.contains(id) {
            continue;
        }
        let ban = tu(lay_o(it, "ban")?)?;
        let v = match c.chu() {
            Some(NGUON_GOC) => lay_o(it, "goc")?,
            Some(k) if ban.lay(k).is_some() => lay_o(ban, k)?,
            Some(_) => return Err(Loi::GiaTri(format!("Lựa chọn không hợp lệ cho {id} · {}.", nhan_cot(cot)?))),
            None => return khong_chac("lựa chọn không phải chuỗi"),
        };
        if bang_nhau(v, lay_o(it, "chinh")?)? {
            continue;
        }
        dat(changes.mac_dinh(id, Tu::default), cot, v.clone());
        so_o += 1;
        co_tt = co_tt || (cot == "_trang_thai" && v.chu() != Some(STATUS_CHUA));
    }
    let mut moi = Vec::new();
    for t in lay_o(kq, "them")?.ds()? {
        let t = tu(t)?;
        if matches!(chon.lay(o_chu(t, "khoa")?), Some(V::Dung(false))) {
            continue;
        }
        let r = tu(lay_o(t, "dong")?)?;
        let tt = lay_o(r, "_trang_thai")?;
        let mut nr = Tu::default();
        nr.dat("_ma_ho_so", lay_o(r, "_ma_ho_so")?.clone());
        nr.dat("_trang_thai", tt.clone());
        nr.dat("_ghi_chu", gia_tri(r, "_ghi_chu").clone());
        nr.dat("_file_gcn", o::hoac_chu(get(r, "_file_gcn")));
        nr.dat("_file_gt", o::hoac_chu(get(r, "_file_gt")));
        for (c, _) in DATA_COLUMNS {
            nr.dat(c, gia_tri(r, c).clone());
        }
        co_tt = co_tt || tt.chu() != Some(STATUS_CHUA);
        moi.push(V::Tu(nr));
    }
    let mut con: Vec<V> = chinh.to_vec();
    let (mut xoa, mut canh_bao) = (Vec::new(), Vec::new());
    for id in ds_xoa {
        let mut vi_tri = None;
        for (i, r) in con.iter().enumerate() {
            if o_chu(tu(r)?, "_id")? == id {
                vi_tri = Some(i);
                break;
            }
        }
        let ly_do = match vi_tri {
            Some(i) => ly_do_khong_xoa(&con, tu(&con[i])?)?,
            None => Some("dòng không còn trong bảng".to_string()),
        };
        match (ly_do, vi_tri) {
            (None, Some(i)) => {
                con.remove(i);
                xoa.push(id);
            }
            (l, _) => canh_bao.push(format!("Không xóa dòng {id}: {}", l.unwrap_or_default())),
        }
    }
    let mut ra = Tu::default();
    let doi = changes.ds.into_iter().map(|(k, v)| (k.into(), V::Tu(v))).collect();
    ra.dat("changes", V::Tu(Tu(doi)));
    ra.dat("moi", moi);
    ra.dat("xoa", o::ds_chu(xoa));
    ra.dat("o", so_o);
    ra.dat("co_trang_thai", co_tt);
    ra.dat("canh_bao", canh_bao);
    Ok(ra)
}
