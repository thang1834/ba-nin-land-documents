//! Trang Quản trị → địa bàn, phần đọc còn lại của routers/quan_tri_dia_ban.py: bảng thôn của mọi xã (`/thon-moi-xa`) và bảng tờ bản đồ nhìn
//! từ phía tờ (`/to`). Quy tắc của ui/core/quan_tri_dia_ban.py (bang_to, nguon_to, ghi_chu_to, cap_doi) và của config (chuan_to, chuan_tdp,
//! ten_don_vi…) viết lại ở đây / lấy ở `loi`. Dữ liệu dạng lạ (tờ không phải chữ, bảng quy đổi / Địa chỉ 2 cấp sai kiểu) → nhường Python.

use std::collections::{HashMap, HashSet};

use loi::chu::{chuan_hoa_ten, chuan_tdp, loi_don_vi, ten_don_vi};
use loi::py::{self, cat};
use loi::to::{chuan_to, chuoi_day_to};
use serde::Serialize;
use sqlx::{PgConnection, Row};

use super::YeuCau;
use super::ban_do::json::{self, J};
use super::ban_do::{cac_bo, quy_doi, sap_xep_to};
use super::chung::tra;
use super::dia_ban::cac_cap;
use crate::bang_py::DIA_CHI_2_CAP;
use crate::loi_api::{Kq, Loi, khong_co};

const KHONG_CO_DIA_BAN: &str = "Không có địa bàn này trên máy chủ — tải lại trang rồi chọn lại.";

/// Một dòng bảng thon: tên, tờ (to_ban_do), thôn cũ {thôn cũ: [tờ]} theo thứ tự khai (mo_hinh.ThonCuGiuThuTu).
struct Thon {
    ten: String,
    to: Vec<String>,
    thon_cu: Vec<(String, Vec<String>)>,
}

fn ds_chu(v: &J, vi: &'static str) -> Kq<Vec<String>> {
    match v {
        J::Ds(d) => d.iter().map(|x| x.chu().map(str::to_string).ok_or(Loi::Nhuong(vi))).collect(),
        _ => Err(Loi::Nhuong(vi)),
    }
}

/// ThonCuGiuThuTu.process_result_value: danh sách [{ten, to}] → dict (tên lặp: giá trị sau, chỗ cũ); dạng object cũ đọc nguyên thứ tự.
fn thon_cu(v: &J) -> Kq<Vec<(String, Vec<String>)>> {
    let mut ra: Vec<(String, Vec<String>)> = Vec::new();
    match v {
        J::Rong => {}
        J::Tu(t) => {
            for (k, x) in t {
                gan(&mut ra, k, ds_chu(x, "tờ thôn cũ dạng lạ")?);
            }
        }
        J::Ds(d) => {
            for x in d {
                let ten = x.lay("ten").and_then(J::chu).ok_or(Loi::Nhuong("thôn cũ dạng lạ"))?;
                let to = ds_chu(x.lay("to").ok_or(Loi::Nhuong("thôn cũ dạng lạ"))?, "tờ thôn cũ dạng lạ")?;
                gan(&mut ra, ten, to);
            }
        }
        _ => return Err(Loi::Nhuong("thôn cũ dạng lạ")),
    }
    Ok(ra)
}

/// quan_tri_dia_ban._thon: thôn theo thu_tu, id.
async fn doc_thon(kn: &mut PgConnection, db: i64) -> Kq<Vec<Thon>> {
    let mut ra = Vec::new();
    for r in sqlx::query("SELECT ten, to_ban_do::text AS to_, thon_cu::text AS cu FROM thon WHERE dia_ban_id = $1 ORDER BY thu_tu, id")
        .bind(db)
        .fetch_all(kn)
        .await?
    {
        let to: String = r.try_get("to_")?;
        let cu: String = r.try_get("cu")?;
        ra.push(Thon {
            ten: r.try_get("ten")?,
            to: ds_chu(&json::doc(to.as_bytes())?, "tờ của thôn dạng lạ")?,
            thon_cu: thon_cu(&json::doc(cu.as_bytes())?)?,
        });
    }
    Ok(ra)
}

/// Gán vào dict {khóa: giá trị} của Python: khóa đã có thì thay giá trị tại chỗ.
fn gan<T>(d: &mut Vec<(String, T)>, k: &str, v: T) {
    match d.iter_mut().find(|x| x.0 == k) {
        Some(x) => x.1 = v,
        None => d.push((k.to_string(), v)),
    }
}

/// {chuan_to(tờ): [tên…]} theo thứ tự gặp.
fn theo_to(nhom: &[(String, Vec<String>)]) -> Vec<(String, Vec<String>)> {
    let mut cua: Vec<(String, Vec<String>)> = Vec::new();
    for (ten, ds) in nhom {
        for t in ds {
            let k = chuan_to(t);
            match cua.iter_mut().find(|x| x.0 == k) {
                Some(x) => x.1.push(ten.clone()),
                None => cua.push((k, vec![ten.clone()])),
            }
        }
    }
    cua
}

/// `(not t.isdigit(), int(t) if t.isdigit() else 0, t)` — ui/core/quan_tri_dia_ban._khoa_to, ghi_chu_to.
fn khoa_to(t: &str) -> Kq<(bool, i64, String)> {
    if py::isdigit(t) {
        Ok((false, py::so_nguyen(t).ok_or(Loi::Nhuong("số tờ lạ"))?, t.to_string()))
    } else {
        Ok((true, 0, t.to_string()))
    }
}

fn xep_theo_khoa(ds: Vec<String>) -> Kq<Vec<String>> {
    let mut k = ds.into_iter().map(|t| khoa_to(&t)).collect::<Kq<Vec<_>>>()?;
    k.sort();
    Ok(k.into_iter().map(|x| x.2).collect())
}

/// Giá trị có của dict khi `bool(x)` đúng (`a or b` của Python).
fn dung(v: Option<&J>) -> Option<&J> {
    v.filter(|x| match x {
        J::Rong => false,
        J::Dung(b) => *b,
        J::So(n) => *n != 0,
        J::Thuc(f) => *f != 0.0,
        J::Chu(s) => !s.is_empty(),
        J::Ds(d) => !d.is_empty(),
        J::Tu(t) => !t.is_empty(),
    })
}

/// `int(x)` của số nguyên JSON; dạng khác (chữ số, số thực, True) Python vẫn đổi được nhưng không chắc → nhường.
fn so_nguyen(v: Option<&J>) -> Kq<i64> {
    match v {
        Some(J::So(n)) => Ok(*n),
        _ => Err(Loi::Nhuong("bảng quy đổi tờ dạng lạ")),
    }
}

/// quan_tri_dia_ban.nguon_to
fn nguon_to(bang: &J, to: &str) -> Kq<Vec<String>> {
    let rong = match bang {
        J::Rong => true,
        J::Tu(t) => t.is_empty(),
        _ => return Err(Loi::Nhuong("bảng quy đổi tờ dạng lạ")),
    };
    if rong || !py::isdigit(to) {
        return Ok(Vec::new());
    }
    let so = py::so_nguyen(to).ok_or(Loi::Nhuong("số tờ lạ"))?;
    // bang.get('xa_cu') or bang.get('mac_dinh') or []
    let cac = match dung(bang.lay("xa_cu")).or_else(|| dung(bang.lay("mac_dinh"))) {
        None => return Ok(Vec::new()),
        Some(J::Ds(d)) => d,
        Some(_) => return Err(Loi::Nhuong("bảng quy đổi tờ dạng lạ")),
    };
    let mut ra = Vec::new();
    for m in cac {
        if !matches!(m, J::Tu(_)) {
            return Err(Loi::Nhuong("bảng quy đổi tờ dạng lạ"));
        }
        let cong = match dung(m.lay("cong")) {
            None => 0,
            v => so_nguyen(v)?,
        };
        if cong == 0 {
            continue;
        }
        let x = so.checked_sub(cong).ok_or(Loi::Nhuong("số tờ lạ"))?;
        if so_nguyen(m.lay("to_tu"))? <= x && x <= so_nguyen(m.lay("to_den"))? {
            ra.push(match dung(m.lay("ten")) {
                None => x.to_string(),
                Some(J::Chu(t)) => format!("{t} {x}"),
                Some(_) => return Err(Loi::Nhuong("bảng quy đổi tờ dạng lạ")),
            });
        }
    }
    Ok(ra)
}

/// Địa bàn theo mã (quan_tri_dia_ban._dia_ban): (id, mã, cau_hinh dạng chữ).
async fn dia_ban_theo_ma(kn: &mut PgConnection, ma: &str) -> Kq<(i64, String, Option<String>)> {
    let r = sqlx::query("SELECT id, ma, cau_hinh::text AS ch FROM dia_ban WHERE ma = $1")
        .bind(ma)
        .fetch_optional(kn)
        .await?
        .ok_or_else(|| khong_co(KHONG_CO_DIA_BAN))?;
    Ok((r.try_get("id")?, r.try_get("ma")?, r.try_get("ch")?))
}

/// _to_theo_bo(…)[0]: {tên bộ: [tờ]} — hai bộ cùng tên thì bộ sau thay tại chỗ (dict của Python).
fn to_theo_bo(cb: &super::ban_do::CacBo) -> Vec<(String, Vec<String>)> {
    let mut ra = Vec::new();
    for (b, ds) in cb.bo.iter().zip(&cb.theo_bo) {
        gan(&mut ra, &b.1, ds.clone());
    }
    ra
}

#[derive(Serialize)]
struct DongTo {
    to: String,
    thon: Vec<String>,
    bo: Vec<String>,
    tu: Vec<String>,
}

/// GET /api/v1/quan-tri-dia-ban/to?dia_ban= — quan_tri_dia_ban._bang_to: QT.bang_to(tờ của thôn, tờ theo bộ, bảng quy đổi) + tên thôn.
pub async fn bang_to(yc: &YeuCau<'_>) -> Kq<Vec<u8>> {
    #[derive(Serialize)]
    struct Ra {
        dong: Vec<DongTo>,
        thon: Vec<String>,
    }
    let tv = yc.truy_van();
    let ma = cat(tv.chu("dia_ban")?.unwrap_or_default()).to_string();
    let (mut kn, ai) = yc.vao().await?;
    ai.chi_admin()?;
    let (id, ma, ch) = dia_ban_theo_ma(&mut kn, &ma).await?;
    let thon = doc_thon(&mut kn, id).await?;
    let cb = cac_bo(&mut kn, id).await?;
    let bang = quy_doi(&ma, ch)?;
    let mut to_thon = Vec::new();
    for t in thon.iter().filter(|t| !t.to.is_empty()) {
        gan(&mut to_thon, &t.ten, t.to.clone());
    }
    let (cua, bo) = (theo_to(&to_thon), theo_to(&to_theo_bo(&cb)));
    let mut khoa: Vec<String> = cua.iter().chain(&bo).map(|x| x.0.clone()).filter(|t| !t.is_empty()).collect();
    khoa = khoa.into_iter().collect::<HashSet<_>>().into_iter().collect();
    let lay = |d: &[(String, Vec<String>)], t: &str| d.iter().find(|x| x.0 == t).map(|x| x.1.clone()).unwrap_or_default();
    let mut dong = Vec::new();
    for t in xep_theo_khoa(khoa)? {
        dong.push(DongTo {
            thon: lay(&cua, &t),
            bo: lay(&bo, &t),
            tu: nguon_to(&bang, &t)?,
            to: t,
        });
    }
    kn.tra(&Ra {
        dong,
        thon: thon.into_iter().map(|t| t.ten).collect(),
    })
    .await
}

// ------------------------------------------------------------------------------------------------------------ thôn mọi xã
#[derive(Serialize)]
struct ThonCuRa {
    ten: String,
    to: Vec<String>,
}

#[derive(Serialize)]
struct DongThon {
    ten: String,
    to_ban_do: Vec<String>,
    so_ho_so: i64,
    thon_cu: Vec<ThonCuRa>,
    ten_cu: Vec<String>,
}

#[derive(Serialize)]
struct Xa {
    ma: String,
    ten_xa: String,
    cap_xa: &'static str,
    ten_tinh: String,
    loi: &'static str,
    dong: Vec<DongThon>,
    co_dia_chi: bool,
    to_chon: Vec<String>,
    goi_y: Vec<String>,
    ghi_chu: Vec<String>,
}

/// quan_tri_dia_ban._dc: "dia_chi_2_cap" của cau_hinh nếu là dict, không thì bảng của chương trình, không thì {}.
fn dia_chi(ma: &str, ch: &J) -> Kq<J> {
    match ch.lay("dia_chi_2_cap") {
        Some(v @ J::Tu(_)) => Ok(v.clone()),
        _ => match tra(DIA_CHI_2_CAP, ma) {
            Some(s) => json::doc(s.as_bytes()),
            None => Ok(J::Tu(Vec::new())),
        },
    }
}

/// QT.cap_doi: [(thôn cũ, thôn mới)] của "thon_doi" (giá trị chữ hoặc danh sách chữ).
fn cap_doi(dc: &J) -> Kq<Vec<(String, String)>> {
    let la = || Loi::Nhuong("thon_doi dạng lạ");
    let cac = match dc.lay("thon_doi") {
        None | Some(J::Rong) => return Ok(Vec::new()),
        Some(J::Tu(t)) => t,
        Some(J::Ds(d)) if d.is_empty() => return Ok(Vec::new()),
        Some(_) => return Err(la()),
    };
    let mut ra = Vec::new();
    for (k, v) in cac {
        match v {
            J::Chu(m) => ra.push((k.to_string(), m.to_string())),
            J::Ds(d) => {
                for m in d {
                    ra.push((k.to_string(), m.chu().ok_or_else(la)?.to_string()));
                }
            }
            _ => return Err(la()),
        }
    }
    Ok(ra)
}

/// QT.ghi_chu_to
fn ghi_chu_to(to_thon: &[(String, Vec<String>)], to_doc: &[String]) -> Kq<Vec<String>> {
    let cua = theo_to(to_thon);
    let chung: Vec<&(String, Vec<String>)> = cua.iter().filter(|x| x.1.len() > 1).collect();
    let mut chua: Vec<String> = Vec::new();
    for t in to_doc.iter().map(|x| chuan_to(x)) {
        if !t.is_empty() && !chua.contains(&t) && !cua.iter().any(|x| x.0 == t) {
            chua.push(t);
        }
    }
    let mut ra = Vec::new();
    if !chung.is_empty() {
        let khoa = xep_theo_khoa(chung.iter().map(|x| x.0.clone()).collect())?;
        let phan: Vec<String> = khoa
            .iter()
            .map(|t| {
                let ds = chung.iter().find(|x| &x.0 == t).map(|x| x.1.join(", ")).unwrap_or_default();
                format!("{t} ({ds})")
            })
            .collect();
        ra.push(format!(
            "{} tờ gán cho nhiều thôn (thửa của tờ tính cho mọi thôn có tờ đó): {}",
            chung.len(),
            phan.join("; ")
        ));
    }
    if !chua.is_empty() {
        ra.push(format!(
            "{} tờ đã đọc bản đồ chưa gán thôn nào (thửa của tờ không về thôn nào): {}",
            chua.len(),
            chuoi_day_to(&chua)?
        ));
    }
    Ok(ra)
}

/// quan_tri_dia_ban._goi_y: đơn vị đã có hồ sơ quét (xếp theo tên) mà chưa có trong danh sách thôn.
fn goi_y(ma: &str, ho_so: &[(String, i64)], ds_thon: &[String]) -> Vec<String> {
    let mut da: HashSet<String> = ds_thon.iter().map(|t| chuan_tdp(t)).collect();
    let xa = ma.rsplit('/').next().unwrap_or_default();
    let mut ten: Vec<&String> = ho_so.iter().map(|x| &x.0).collect();
    ten.sort();
    let mut ra = Vec::new();
    for t in ten {
        let t = ten_don_vi(t);
        if !t.is_empty() && loi_don_vi(&t).is_empty() && chuan_hoa_ten(&t) != xa && da.insert(chuan_tdp(&t)) {
            ra.push(t);
        }
    }
    ra
}

/// GET /api/v1/quan-tri-dia-ban/thon-moi-xa — mỗi xã chưa cất (theo mã) một bảng thôn như quan_tri_dia_ban._bang_thon.
pub async fn thon_moi_xa(yc: &YeuCau<'_>) -> Kq<Vec<u8>> {
    #[derive(Serialize)]
    struct Ra {
        xa: Vec<Xa>,
    }
    let (mut kn, ai) = yc.vao().await?;
    ai.chi_admin()?;
    // _ho_so: {địa bàn: {đơn vị: số thư mục <Mã>/}} của hồ sơ GCN
    let mut ho_so: HashMap<i64, Vec<(String, i64)>> = HashMap::new();
    for r in sqlx::query(
        "SELECT dia_ban_id, don_vi, count(DISTINCT split_part(duong, '/', 1)) AS so FROM ho_so_quet
          WHERE loai = 'gcn' AND strpos(duong, '/') > 0 GROUP BY dia_ban_id, don_vi",
    )
    .fetch_all(&mut *kn)
    .await?
    {
        ho_so
            .entry(r.try_get("dia_ban_id")?)
            .or_default()
            .push((r.try_get("don_vi")?, r.try_get("so")?));
    }
    let hang = sqlx::query(
        "SELECT id, ma, ten_xa, ten_tinh, cau_hinh::text AS ch, cau_hinh -> 'dia_chi_2_cap' AS dc FROM dia_ban WHERE cat_luc IS NULL ORDER BY ma",
    )
    .fetch_all(&mut *kn)
    .await?;
    let mut xa = Vec::with_capacity(hang.len());
    for r in &hang {
        let (id, ma): (i64, String) = (r.try_get("id")?, r.try_get("ma")?);
        let ch = match r.try_get::<Option<String>, _>("ch")? {
            Some(s) => json::doc(s.as_bytes())?,
            None => J::Rong,
        };
        if !matches!(ch, J::Tu(_) | J::Rong) {
            return Err(Loi::Nhuong("cau_hinh không phải dict"));
        }
        let dc_goc = r.try_get::<Option<sqlx::types::Json<serde_json::Value>>, _>("dc")?.map(|j| j.0);
        let (_, cap_xa) = cac_cap(&ma, dc_goc.as_ref().filter(|v| v.is_object()))?;
        let dc = dia_chi(&ma, &ch)?;
        let doi = cap_doi(&dc)?;
        let thon = doc_thon(&mut kn, id).await?;
        let cb = cac_bo(&mut kn, id).await?;
        let to_doc = cb.ds_to()?;
        let theo_dv = ho_so.get(&id).map_or(&[][..], Vec::as_slice);
        let mut dem: HashMap<String, i64> = HashMap::new();
        for (dv, n) in theo_dv {
            *dem.entry(chuan_tdp(dv)).or_default() += n;
        }
        let mut to_thon: Vec<(String, Vec<String>)> = Vec::new();
        for t in &thon {
            gan(&mut to_thon, &t.ten, t.to.clone());
        }
        let mut chon: HashSet<String> = to_doc.iter().cloned().collect();
        chon.extend(to_thon.iter().flat_map(|x| x.1.iter().cloned()));
        let ten_thon: Vec<String> = thon.iter().map(|t| t.ten.clone()).collect();
        let dong = thon
            .iter()
            .map(|t| {
                let k = chuan_tdp(&t.ten);
                DongThon {
                    ten: t.ten.clone(),
                    to_ban_do: to_thon.iter().find(|x| x.0 == t.ten).map(|x| x.1.clone()).unwrap_or_default(),
                    so_ho_so: dem.get(&k).copied().unwrap_or_default(),
                    thon_cu: t
                        .thon_cu
                        .iter()
                        .map(|(ten, to)| ThonCuRa {
                            ten: ten.clone(),
                            to: to.clone(),
                        })
                        .collect(),
                    ten_cu: doi.iter().filter(|(_, m)| chuan_tdp(m) == k).map(|(c, _)| c.clone()).collect(),
                }
            })
            .collect();
        xa.push(Xa {
            ten_xa: r.try_get("ten_xa")?,
            cap_xa,
            ten_tinh: r.try_get("ten_tinh")?,
            loi: "",
            dong,
            co_dia_chi: matches!(&dc, J::Tu(t) if !t.is_empty()),
            to_chon: sap_xep_to(chon.into_iter().collect())?,
            goi_y: goi_y(&ma, theo_dv, &ten_thon),
            ghi_chu: ghi_chu_to(&to_thon, &to_doc)?,
            ma,
        });
    }
    kn.tra(&Ra { xa }).await
}
