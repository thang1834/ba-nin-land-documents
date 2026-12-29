//! Tên trên đơn với cột "Thông tin chủ" của danh sách phân loại: bảng Đối chiếu chủ (ui/core/doi_chieu_chu.py) và tự điền khi lưu đơn
//! (ui/core/don_chu.py). Nhật ký quy chủ và danh sách Giữ nguyên (đọc ghi file) ở lại Python.

use std::collections::HashSet;

use crate::chu::{chu_chuan, kieu_lech};
use crate::gia::{Tu, V};
use crate::loi::Kq;
use crate::py::{self, noi_tu};
use crate::ui_core::o::{self, Dict, chi_chu, chu, dat, get, get_chu, muc_luc, nfc_none, o as lay_o, o_chu, tu};

const COT: &str = "Thông tin chủ";
const COT_MA: &str = "Mã tờ-thửa";
const KHONG_CHU: [&str; 5] = ["", "#n/a", "vắng chủ", "nan", "none"];
/// Sheet cần quy chủ.
const SHEET_QUY_CHU: [&str; 4] = ["Đất khác", "Đất UBND", "NN - Chưa có chủ", "Đất ở - Chưa có chủ"];

fn nhan_kieu(kieu: &str) -> &'static str {
    match kieu {
        "khac_cach_viet" => "Khác cách viết",
        "chua_nhau" => "Tên này chứa tên kia",
        "khac_nguoi" => "Khác người",
        _ => "Nhiều đơn cùng thửa",
    }
}

/// `tien_do._co_ten`: ô chủ có tên thật
pub fn co_ten(v: &V) -> Kq<bool> {
    Ok(!KHONG_CHU.contains(&py::casefold(&nfc_none(v)?).as_str()))
}

/// `doi_chieu_chu.compact_text`
pub fn gon(v: &V) -> Kq<String> {
    Ok(noi_tu(&nfc_none(v)?))
}

/// `doi_chieu_chu.keep_key`
pub fn khoa_giu(ma: &str, ten_don: &str, ten_hien: &str) -> String {
    format!("{ma}|{}|{}", chu_chuan(ten_don), chu_chuan(ten_hien))
}

struct DongDon<'a> {
    ngay: &'a str,
    r: &'a Tu,
    ten: String,
    chuan: String,
    thua: &'a Tu,
}

/// `doi_chieu_chu.build_table`; `don_ds` = [(ngày ISO, bản ghi sổ đơn)] → (dòng lệch, số dòng Giữ nguyên bị ẩn)
pub fn lap_bang(don_ds: &[V], gd1: &Tu, ma_cua: &dyn Fn(&str, &str) -> Kq<String>, giu: &Tu) -> Kq<(Vec<V>, i64)> {
    let mut theo_thua: Dict<Vec<DongDon>> = Dict::default();
    for d in don_ds {
        let [ngay, r] = d.ds()? else {
            return crate::loi::khong_chac("đơn không phải cặp");
        };
        let (ngay, r) = (chi_chu(ngay)?, tu(r)?);
        let ten = gon(get(r, "ho_ten"))?;
        if ten.is_empty() {
            continue;
        }
        for t in o::ds_hoac(get(r, "thua"))? {
            let t = tu(t)?;
            let ma = ma_cua(&chu(t, "to")?, &chu(t, "thua")?)?;
            if !ma.is_empty() {
                let chuan = chu_chuan(&ten);
                let dong = DongDon {
                    ngay,
                    r,
                    ten: ten.clone(),
                    chuan,
                    thua: t,
                };
                theo_thua.mac_dinh(&ma, Vec::new).push(dong);
            }
        }
    }
    let (gd1, giu) = (muc_luc(gd1), muc_luc(giu));
    let (mut ra, mut an) = (Vec::new(), 0);
    for (ma, ds) in &theo_thua.ds {
        let Some(g) = gd1.get(ma.as_str()).filter(|g| !g.rong()) else {
            continue;
        };
        let g = tu(g)?;
        if !co_ten(get(g, COT))? {
            continue;
        }
        let hien = gon(get(g, COT))?;
        let mut ten_cac: Dict<&str> = Dict::default();
        for d in ds {
            ten_cac.dat(&d.chuan, &d.ten);
        }
        let mut da = HashSet::new();
        for d in ds {
            let id = o_chu(d.r, "id")?;
            let Some(k) = kieu_lech(&d.ten, &hien) else { continue };
            if !da.insert((id, d.chuan.as_str())) {
                continue;
            }
            if giu.contains_key(khoa_giu(ma, &d.ten, &hien).as_str()) {
                an += 1;
                continue;
            }
            let kieu = if ten_cac.ds.len() > 1 { "nhieu_don" } else { k };
            let khac = ten_cac.ds.iter().filter(|x| x.0 != d.chuan).map(|x| x.1);
            let mut x = Tu::default();
            x.dat("id", format!("{ma}|{id}"));
            x.dat("ma_thua", ma.as_str());
            x.dat("to", chu(d.thua, "to")?);
            x.dat("thua", chu(d.thua, "thua")?);
            x.dat("sheet", get_chu(g, "Sheet nguồn"));
            x.dat("tdp", get_chu(g, "TDP"));
            x.dat("chu_hien", hien.as_str());
            x.dat("ten_don", d.ten.as_str());
            x.dat("kieu", kieu);
            x.dat("nhan_kieu", nhan_kieu(kieu));
            x.dat("don_id", id);
            x.dat("ma_don", o::hoac_chu(get(d.r, "ma")));
            x.dat("thon", o::hoac_chu(get(d.r, "thon")));
            x.dat("ngay", d.ngay);
            x.dat("ten_khac", o::ds_chu(khac));
            ra.push(((ma.as_str(), d.ngay, id), V::Tu(x)));
        }
    }
    ra.sort_by_key(|x| x.0);
    Ok((ra.into_iter().map(|x| x.1).collect(), an))
}

/// `doi_chieu_chu.count_mismatches`
pub fn dem_lech(thua: &[&str], ten: &V, gd1: &Tu) -> Kq<i64> {
    let (gd1, ten) = (muc_luc(gd1), o::chu_none(ten)?);
    let mut n = 0;
    for ma in o::bo_trung(thua.iter().copied()) {
        let Some(g) = gd1.get(ma).filter(|g| !g.rong()) else { continue };
        let c = get(tu(g)?, COT);
        n += i64::from(co_ten(c)? && kieu_lech(&ten, &o::chu_none(c)?).is_some());
    }
    Ok(n)
}

/// Một dòng nhật ký quy chủ của cột "Thông tin chủ".
fn dong_nhat_ky(tdp: V, dot: &Tu, sheet: V, ma: V, cu: V, moi: V) -> V {
    let phien = tdp.chu().map_or_else(|| V::from(""), |t| get_chu(dot, t));
    let mut d = Tu::default();
    d.dat("TDP", tdp);
    d.dat("Phiên", phien);
    d.dat("Sheet", sheet);
    d.dat(COT_MA, ma);
    d.dat("Cột", COT);
    d.dat("Cũ", cu);
    d.dat("Mới", moi);
    V::Tu(d)
}

/// `doi_chieu_chu.journal_rows`
pub fn dong_ghi(dot: &Tu, dong: &[V]) -> Kq<Vec<V>> {
    let mut theo: Dict<&Tu> = Dict::default();
    for d in dong {
        let d = tu(d)?;
        theo.dat(o_chu(d, "ma_thua")?, d);
    }
    let mot = |(_, d): (String, &Tu)| {
        let lay = |k| Ok::<V, crate::loi::Loi>(lay_o(d, k)?.clone());
        Ok(dong_nhat_ky(
            lay("tdp")?,
            dot,
            lay("sheet")?,
            lay("ma_thua")?,
            lay("chu_hien")?,
            lay("ten_don")?,
        ))
    };
    theo.ds.into_iter().map(mot).collect()
}

/// `don_chu.plan_owner_fill` → ({'dien_chu', 'dien', 'tra'}, dòng nhật ký quy chủ cần ghi)
pub fn tinh_dien_chu(gd1: &Tu, dot: &Tu, cu: &Tu, thua: &[&str], ten: &V) -> Kq<(Tu, Vec<V>)> {
    let ten = noi_tu(&nfc_none(&o::hoac_chu(ten))?);
    let ten_cu = o::hoac_chu(get(cu, "ten"));
    let gd1 = muc_luc(gd1);
    let dong_cua = |ma: &str| gd1.get(ma).filter(|r| !r.rong()).map(|r| tu(r)).transpose();
    let (mut giu, mut dien, mut tra, mut dong) = (Tu::default(), Vec::new(), Vec::new(), Vec::new());
    let mut ghi = |ma: &str, r: &Tu, tu: V, den: V| {
        dong.push(dong_nhat_ky(
            get_chu(r, "TDP"),
            dot,
            get_chu(r, "Sheet nguồn"),
            V::from(ma),
            tu,
            den,
        ));
    };
    for (ma, truoc) in &o::tu_hoac(get(cu, "thua"))?.0 {
        let Some(r) = dong_cua(ma)? else { continue };
        if !get_chu(r, COT).bang(&ten_cu)? {
            continue; // ô đã sửa ở nơi khác
        }
        if !ten.is_empty() && thua.contains(&ma.as_ref()) {
            dat(&mut giu, ma, truoc.clone());
            if ten_cu.chu() != Some(ten.as_str()) {
                ghi(ma, r, ten_cu.clone(), V::from(ten.as_str()));
                dien.push(ma.to_string());
            }
        } else {
            ghi(ma, r, ten_cu.clone(), truoc.clone());
            tra.push(ma.to_string());
        }
    }
    for ma in o::bo_trung(thua.iter().copied()).into_iter().filter(|_| !ten.is_empty()) {
        if giu.lay(ma).is_some() {
            continue;
        }
        let Some(r) = dong_cua(ma)? else { continue };
        let sheet = get(r, "Sheet nguồn").chu().is_some_and(|s| SHEET_QUY_CHU.contains(&s));
        if sheet && !co_ten(get(r, COT))? {
            let truoc = get_chu(r, COT);
            dat(&mut giu, ma, truoc.clone());
            ghi(ma, r, truoc, V::from(ten.as_str()));
            dien.push(ma.to_string());
        }
    }
    let mut kq = Tu::default();
    let dien_chu = (!giu.0.is_empty()).then(|| {
        let mut d = Tu::default();
        d.dat("ten", ten.as_str());
        d.dat("thua", V::Tu(giu));
        V::Tu(d)
    });
    kq.dat("dien_chu", dien_chu);
    kq.dat("dien", dien);
    kq.dat("tra", tra);
    Ok((kq, dong))
}
