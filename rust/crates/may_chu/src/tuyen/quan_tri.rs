//! Trang Quản trị → địa bàn: routers/quan_tri_dia_ban.py (tổng quan, quy đổi tờ) và routers/quan_tri_ban_do.py (số file .dgn của từng bộ).

use std::collections::{HashMap, HashSet};

use loi::py::cat;
use serde::Serialize;
use serde_json::value::RawValue;
use sqlx::Row;
use sqlx::types::Json;

use super::YeuCau;
use super::chung::{Cap, tra};
use super::dia_ban::cac_cap;
use crate::bang_py::{DIA_CHI_XA_CU, QUY_DOI_TO, TEN_TINH_CHUAN};
use crate::csdl::json;
use crate::json_py::{J, chu_so};
use crate::loi_api::{Kq, Loi, khong_co};

#[derive(Serialize)]
struct Xa {
    ma: String,
    tinh: String,
    ten_tinh: String,
    ten_xa: String,
    cap_tinh: String,
    cap_xa: String,
    so_thon: usize,
    so_to: usize,
    so_ho_so: i64,
    so_phien: i64,
    ma_xa: String,
    da_lam: String,
    quy_doi_to: bool,
    dia_chi_2_cap: bool,
    xa_cu: J,
    tren_may: bool,
}

#[derive(Serialize)]
struct Tinh {
    ma: String,
    ten: String,
    cap: String,
    rieng: bool,
}

fn tinh_cua(ma: &str) -> String {
    ma.split('/').next().unwrap_or_default().to_string()
}

/// `str(tờ)`
fn chu_to(v: &J) -> Kq<String> {
    match v {
        J::Chu(s) => Ok(s.clone()),
        J::So(s) => chu_so(s),
        _ => Err(Loi::Nhuong("tờ của thôn dạng lạ")),
    }
}

pub async fn tong_quan(yc: &YeuCau<'_>) -> Kq<Vec<u8>> {
    #[derive(Serialize)]
    struct Ra {
        ds: Vec<Xa>,
        tinh: Vec<Tinh>,
    }
    let (mut kn, ai) = yc.vao().await?;
    ai.chi_admin()?;
    let mut thon: HashMap<i64, (usize, HashSet<String>)> = HashMap::new();
    for r in sqlx::query("SELECT dia_ban_id, to_ban_do FROM thon").fetch_all(&mut *kn).await? {
        let x = thon.entry(r.try_get("dia_ban_id")?).or_default();
        x.0 += 1;
        match J::cot(json(&r, "to_ban_do")?)? {
            J::Ds(ds) => x.1.extend(ds.iter().map(chu_to).collect::<Kq<Vec<_>>>()?),
            J::Trong => {}
            _ => return Err(Loi::Nhuong("tờ của thôn dạng lạ")),
        }
    }
    // hồ sơ quét = thư mục <Mã>/ của từng đơn vị, chỉ hồ sơ GCN
    let hang = sqlx::query(
        "SELECT d.id, d.ma, d.ten_tinh, d.ten_xa, d.ma_xa, d.cau_hinh, n.ten AS da_lam,
                (SELECT count(DISTINCT (h.don_vi, split_part(h.duong, '/', 1))) FROM ho_so_quet h
                  WHERE h.dia_ban_id = d.id AND h.loai = 'gcn' AND strpos(h.duong, '/') > 0) AS so_ho_so,
                (SELECT count(*) FROM phien_ocr p WHERE p.dia_ban_id = d.id) AS so_phien
           FROM dia_ban d LEFT JOIN da_lam_nguon n ON n.dia_ban_id = d.id WHERE d.cat_luc IS NULL ORDER BY d.ma",
    )
    .fetch_all(&mut *kn)
    .await?;
    let mut ds = Vec::with_capacity(hang.len());
    for r in &hang {
        let (id, ma): (i64, String) = (r.try_get("id")?, r.try_get("ma")?);
        let tho: Option<Box<RawValue>> = json(r, "cau_hinh")?;
        let ch = J::cot(tho)?;
        ch.dict_hay_trong()?;
        // Địa chỉ 2 cấp: cột cau_hinh → bảng có sẵn của chương trình
        let dc = ch.lay("dia_chi_2_cap");
        let (cap_tinh, cap_xa) = cac_cap(
            &ma,
            (*dc != J::Trong)
                .then(|| dc.dumps())
                .transpose()?
                .map(doc_value)
                .transpose()?
                .as_ref(),
        )?;
        let san = DIA_CHI_XA_CU.iter().find(|x| x.0 == ma).map(|x| x.1);
        let (dia_chi_2_cap, xa_cu) = match (dc, san) {
            (J::Dict(ds), _) => (!ds.is_empty(), dc.lay("xa_cu").clone()),
            (_, Some(cu)) => (true, J::Ds(cu.iter().map(|c| J::Chu((*c).into())).collect())),
            _ => (false, J::Trong),
        };
        let xa_cu = match xa_cu {
            J::Ds(ds) => J::Ds(ds),
            v if !v.dung() => J::Ds(Vec::new()),
            _ => return Err(Loi::Nhuong("xã cũ dạng lạ")),
        };
        let khai = match ch.lay("da_lam") {
            J::Dict(_) => ch.lay("da_lam").lay("file").chu_hay_rong()?,
            _ => "",
        };
        let da_lam = r.try_get::<Option<String>, _>("da_lam")?.filter(|s| !s.is_empty());
        let t = thon.get(&id);
        ds.push(Xa {
            tinh: tinh_cua(&ma),
            ten_tinh: r.try_get("ten_tinh")?,
            ten_xa: r.try_get("ten_xa")?,
            cap_tinh: cap_tinh.into(),
            cap_xa: cap_xa.into(),
            so_thon: t.map_or(0, |t| t.0),
            so_to: t.map_or(0, |t| t.1.len()),
            so_ho_so: r.try_get("so_ho_so")?,
            so_phien: r.try_get("so_phien")?,
            ma_xa: r.try_get::<Option<String>, _>("ma_xa")?.unwrap_or_default(),
            da_lam: da_lam.unwrap_or_else(|| khai.into()),
            quy_doi_to: match ch.lay("quy_doi_to") {
                J::Dict(ds) => !ds.is_empty(),
                _ => tra(QUY_DOI_TO, &ma).is_some(),
            },
            dia_chi_2_cap,
            xa_cu,
            tren_may: true,
            ma,
        });
    }
    // quan_tri_dia_ban._ds_tinh: tỉnh của mọi địa bàn (cả địa bàn đã cất) rồi tỉnh có bản ghi riêng
    let mut ma_tinh: Vec<String> = Vec::new();
    for ma in sqlx::query_scalar::<_, String>("SELECT ma FROM dia_ban ORDER BY ma")
        .fetch_all(&mut *kn)
        .await?
    {
        let t = tinh_cua(&ma);
        if !ma_tinh.contains(&t) {
            ma_tinh.push(t);
        }
    }
    let mut rieng: HashMap<String, (String, String)> = HashMap::new();
    for r in sqlx::query("SELECT ma, ten, cap FROM tinh ORDER BY ma").fetch_all(&mut *kn).await? {
        let ma: String = r.try_get("ma")?;
        if !ma_tinh.contains(&ma) {
            ma_tinh.push(ma.clone());
        }
        rieng.insert(ma, (r.try_get("ten")?, r.try_get("cap")?));
    }
    let mut tinh = Vec::new();
    for ma in ma_tinh {
        let (ten, cap) = rieng.get(&ma).cloned().unwrap_or_default();
        let cua = |d: &&Xa| d.tinh == ma;
        let cap = if cap.is_empty() {
            ds.iter()
                .filter(cua)
                .map(|d| d.cap_tinh.clone())
                .find(|c| !c.is_empty())
                .unwrap_or_default()
        } else {
            cap
        };
        let ten = if ten.is_empty() {
            ds.iter()
                .find(cua)
                .map_or_else(|| tra(TEN_TINH_CHUAN, &ma).unwrap_or(&ma).to_string(), |d| d.ten_tinh.clone())
        } else {
            ten
        };
        for d in ds.iter_mut().filter(|d| d.tinh == ma && d.cap_tinh.is_empty()) {
            d.cap_tinh.clone_from(&cap);
        }
        tinh.push(Tinh {
            rieng: rieng.contains_key(&ma),
            ma,
            ten,
            cap,
        });
    }
    kn.tra(&Ra { ds, tinh }).await
}

fn doc_value(s: String) -> Kq<serde_json::Value> {
    serde_json::from_str(&s).map_err(|_| Loi::Nhuong("địa chỉ 2 cấp dạng lạ"))
}

pub async fn quy_doi_to(yc: &YeuCau<'_>) -> Kq<Vec<u8>> {
    #[derive(Serialize)]
    struct Ra {
        bang: Box<RawValue>,
        nguon: &'static str,
        thon: Vec<String>,
    }
    let tv = yc.truy_van();
    let ma = cat(tv.chu("dia_ban")?.unwrap_or_default());
    let (mut kn, ai) = yc.vao().await?;
    ai.chi_admin()?;
    let Some(r) = sqlx::query("SELECT id, ma, cau_hinh -> 'quy_doi_to' AS bang FROM dia_ban WHERE ma = $1")
        .bind(ma)
        .fetch_optional(&mut *kn)
        .await?
    else {
        return Err(khong_co("Không có địa bàn này trên máy chủ — tải lại trang rồi chọn lại."));
    };
    let id: i64 = r.try_get("id")?;
    let khai = r
        .try_get::<Option<Json<Box<RawValue>>>, _>("bang")?
        .map(|j| j.0)
        .filter(|v| v.get().starts_with('{'));
    let san = tra(QUY_DOI_TO, ma);
    let nguon = match (&khai, san) {
        (Some(_), _) => "file",
        (None, Some(_)) => "code",
        (None, None) => "",
    };
    let bang = match khai {
        Some(v) => v,
        None => RawValue::from_string(san.unwrap_or("{}").into()).map_err(|_| Loi::Nhuong("bảng quy đổi dạng lạ"))?,
    };
    let thon = sqlx::query_scalar("SELECT ten FROM thon WHERE dia_ban_id = $1 ORDER BY thu_tu, id")
        .bind(id)
        .fetch_all(&mut *kn)
        .await?;
    kn.tra(&Ra { bang, nguon, thon }).await
}

pub async fn so_dgn(yc: &YeuCau<'_>) -> Kq<Vec<u8>> {
    #[derive(Serialize)]
    struct Ra<'a> {
        so_dgn: Cap<'a, usize>,
    }
    const GOC: &str = "dau_vao/ban_do/";
    let id = yc.id()?;
    let (mut kn, ai) = yc.vao().await?;
    ai.chi_admin()?;
    let co: bool = sqlx::query_scalar("SELECT EXISTS (SELECT 1 FROM dia_ban WHERE id = $1)")
        .bind(id)
        .fetch_one(&mut *kn)
        .await?;
    if !co {
        return Err(khong_co("Không có địa bàn này."));
    }
    let tep: Vec<String> = sqlx::query_scalar(
        "SELECT d.duong FROM tep_dia_ban d JOIN tep t ON t.id = d.tep_id WHERE d.dia_ban_id = $1 AND starts_with(d.duong, $2)",
    )
    .bind(id)
    .bind(GOC)
    .fetch_all(&mut *kn)
    .await?;
    let bo: Vec<String> = sqlx::query_scalar("SELECT ma FROM bo_ban_do WHERE dia_ban_id = $1 AND bo_luc IS NULL ORDER BY thu_tu, id")
        .bind(id)
        .fetch_all(&mut *kn)
        .await?;
    // .dgn nằm thẳng trong dau_vao/ban_do/<bộ>/ (không tính thư mục con)
    let cua = |ma: &str| {
        let con = |d: &String| {
            d.strip_prefix(GOC)?
                .strip_prefix(ma)?
                .strip_prefix('/')
                .filter(|t| !t.contains('/') && t.to_lowercase().ends_with(".dgn"))
                .map(drop)
        };
        tep.iter().filter_map(con).count()
    };
    let so: Vec<(&str, usize)> = bo.iter().map(|ma| (ma.as_str(), cua(ma))).collect();
    kn.tra(&Ra { so_dgn: Cap(&so) }).await
}
