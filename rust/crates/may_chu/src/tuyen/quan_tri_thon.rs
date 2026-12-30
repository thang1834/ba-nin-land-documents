//! Trang Quản trị → địa bàn, phần đọc còn lại của routers/quan_tri_dia_ban.py: bảng thôn của mọi xã (`/thon-moi-xa`) và bảng tờ bản đồ nhìn
//! từ phía tờ (`/to`). Quy tắc của ui/core/quan_tri_dia_ban.py (bang_to, nguon_to, ghi_chu_to, cap_doi, _goi_y) lấy ở
//! `loi::ui_core::quan_tri_dia_ban`, đọc cau_hinh (_dc, BD.quy_doi, thon_doi) dùng chung với tuyến ghi `tuyen_ghi::quan_tri_dia_ban`.
//! Dữ liệu dạng lạ (tờ không phải chữ, bảng quy đổi / Địa chỉ 2 cấp sai kiểu) → nhường Python.

use std::collections::{HashMap, HashSet};

use loi::chu::chuan_tdp;
use loi::py::cat;
use loi::ui_core::quan_tri_dia_ban as qt;
use serde::Serialize;
use sqlx::{PgConnection, Row};

use super::YeuCau;
use super::ban_do::json::{self, J};
use super::ban_do::{cac_bo, sap_xep_to};
use super::dia_ban::cac_cap;
use crate::loi_api::{Kq, Loi, khong_co};
use crate::tuyen_ghi::quan_tri_dia_ban::{bang_nguon_to, cau_hinh_dict, dia_chi_2_cap, quy_doi, thon_doi};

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

/// quan_tri_dia_ban._villages: thôn theo thu_tu, id.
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

/// Địa bàn theo mã (quan_tri_dia_ban._locality_by_code): (id, mã, cau_hinh dạng chữ).
async fn dia_ban_theo_ma(kn: &mut PgConnection, ma: &str) -> Kq<(i64, String, Option<String>)> {
    let r = sqlx::query("SELECT id, ma, cau_hinh::text AS ch FROM dia_ban WHERE ma = $1")
        .bind(ma)
        .fetch_optional(kn)
        .await?
        .ok_or_else(|| khong_co(KHONG_CO_DIA_BAN))?;
    Ok((r.try_get("id")?, r.try_get("ma")?, r.try_get("ch")?))
}

/// _sheets_by_set(…)[0]: {tên bộ: [tờ]} — hai bộ cùng tên thì bộ sau thay tại chỗ (dict của Python).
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

/// GET /api/v1/quan-tri-dia-ban/to?dia_ban= — quan_tri_dia_ban._sheet_table: QT.bang_to(tờ của thôn, tờ theo bộ, bảng quy đổi) + tên thôn.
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
    let bang = bang_nguon_to(quy_doi(&ma, &cau_hinh_dict(ch.as_deref())?)?.as_ref())?;
    let mut to_thon = Vec::new();
    for t in thon.iter().filter(|t| !t.to.is_empty()) {
        gan(&mut to_thon, &t.ten, t.to.clone());
    }
    let dong = qt::bang_to(&to_thon, &to_theo_bo(&cb), bang.as_ref())?
        .into_iter()
        .map(|d| DongTo {
            to: d.to,
            thon: d.thon,
            bo: d.bo,
            tu: d.tu,
        })
        .collect();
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

/// GET /api/v1/quan-tri-dia-ban/thon-moi-xa — mỗi xã chưa cất (theo mã) một bảng thôn như quan_tri_dia_ban._village_table.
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
        let ch = cau_hinh_dict(r.try_get::<Option<String>, _>("ch")?.as_deref())?;
        let dc_goc = r.try_get::<Option<sqlx::types::Json<serde_json::Value>>, _>("dc")?.map(|j| j.0);
        let (_, cap_xa) = cac_cap(&ma, dc_goc.as_ref().filter(|v| v.is_object()))?;
        let dc = dia_chi_2_cap(&ma, &ch)?;
        let doi = qt::cap_doi(&thon_doi(&dc)?);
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
            co_dia_chi: !dc.0.is_empty(),
            to_chon: sap_xep_to(chon.into_iter().collect())?,
            goi_y: qt::goi_y(&ma, theo_dv.iter().map(|x| x.0.as_str()), &ten_thon),
            ghi_chu: qt::ghi_chu_to(&to_thon, &to_doc, loi::thon::chu_thon(cap_xa))?,
            ma,
        });
    }
    kn.tra(&Ra { xa }).await
}
