//! Trang Quản trị → địa bàn: routers/quan_tri_dia_ban.py (tổng quan, quy đổi tờ) và routers/quan_tri_ban_do.py (số file .dgn của từng bộ).

use std::collections::{HashMap, HashSet};

use loi::py::cat;
use serde::Serialize;
use serde_json::value::RawValue;
use sqlx::Row;

use super::YeuCau;
use super::chung::{Cap, tra};
use super::dia_ban::cac_cap;
use crate::bang_py::{DIA_CHI_XA_CU, SHEET_CONVERSION, STANDARD_PROVINCE_NAME};
use crate::csdl::{json, khoa_py};
use crate::json_py::{J, chu_so};
use crate::loi_api::{Kq, Loi, khong_co};
use crate::tuyen_ghi::quan_tri_ban_do::{cac_bo, ds_dgn, tim_bo};
use loi::ui_core::to_ban_do::CAN_DOC;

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
                _ => tra(SHEET_CONVERSION, &ma).is_some(),
            },
            dia_chi_2_cap,
            xa_cu,
            tren_may: true,
            ma,
        });
    }
    // quan_tri_dia_ban._province_records: tỉnh của mọi địa bàn (cả địa bàn đã cất) rồi tỉnh có bản ghi riêng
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
                .map_or_else(|| tra(STANDARD_PROVINCE_NAME, &ma).unwrap_or(&ma).to_string(), |d| d.ten_tinh.clone())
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
    let khai = json(&r, "bang")?.filter(|v| v.get().starts_with('{'));
    let san = tra(SHEET_CONVERSION, ma);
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
    let so = bo.iter().map(|ma| Ok((khoa_py(ma)?, cua(ma)))).collect::<Kq<Vec<_>>>()?;
    kn.tra(&Ra { so_dgn: Cap(&so) }).await
}

/// quan_tri_ban_do.QB.bang_file: bảng file .dgn của một bộ (xem trước khi đọc bản đồ).
/// `ma` lạ / thiếu → nhường (bản Python viết 422); `ma` đúng mà không có bộ → 422 như `_bo` của bản ghi.
pub async fn bang_file(yc: &YeuCau<'_>) -> Kq<Vec<u8>> {
    let id = yc.id()?;
    let tv = yc.truy_van();
    let ma = match tv.chu("ma")? {
        Some(m) if (1..=60).contains(&m.chars().count()) && !m.contains('\0') => m,
        _ => return Err(Loi::Nhuong("ma lạ")),
    };
    let (mut kn, ai) = yc.vao().await?;
    ai.chi_admin()?;
    let co: bool = sqlx::query_scalar("SELECT EXISTS (SELECT 1 FROM dia_ban WHERE id = $1)")
        .bind(id)
        .fetch_one(&mut *kn)
        .await?;
    if !co {
        return Err(khong_co("Không có địa bàn này."));
    }
    let ds_bo = cac_bo(&mut kn, id, false).await?;
    let i = tim_bo(&ds_bo, ma)?;
    let b = &ds_bo[i];
    let (ds, khong_ro) = ds_dgn(&mut kn, id, b).await?;
    let dang = dang_doc(&mut kn, id, &b.ma).await?;
    let can_doc: Vec<String> = ds
        .iter()
        .filter(|f| CAN_DOC.contains(&f.trang_thai))
        .map(|f| f.ten.clone())
        .collect();
    #[derive(Serialize)]
    struct Tep {
        ten: String,
        trang_thai: String,
        to: String,
        so_to: usize,
        thua: Option<i64>,
        doc_luc: String,
        dung_luong: String,
        sua_luc: String,
        loi: String,
    }
    #[derive(Serialize)]
    struct KhongRo {
        to: String,
        nguon: String,
    }
    #[derive(Serialize)]
    struct Ra {
        ma: String,
        ten: String,
        file: Vec<Tep>,
        can_doc: Vec<String>,
        khong_ro: Vec<KhongRo>,
        thu_muc: String,
    }
    let file = ds
        .iter()
        .map(|f| {
            let to = if f.to.len() <= 8 {
                f.to.join(", ")
            } else {
                format!(
                    "{} tờ: {} …",
                    f.to.len(),
                    f.to.iter().take(6).cloned().collect::<Vec<_>>().join(", ")
                )
            };
            let doc_luc: String = f.doc_luc.replacen('T', " ", 1).chars().take(16).collect();
            let dung_luong = if f.kich_thuoc >= 1024 * 1024 {
                format!("{:.1} MB", f.kich_thuoc as f64 / (1024.0 * 1024.0))
            } else {
                format!("{:.0} KB", f.kich_thuoc as f64 / 1024.0)
            };
            let sua_luc: String = f.sua_luc.replacen('T', " ", 1).chars().take(16).collect();
            let loi: String = f.loi.join("; ");
            Tep {
                ten: f.ten.clone(),
                trang_thai: if dang.tat_ca || dang.ten.contains(&f.ten) {
                    "Đang đọc…".to_string()
                } else {
                    f.trang_thai.to_string()
                },
                to,
                so_to: f.to.len(),
                thua: if f.so_thua == 0 { None } else { Some(f.so_thua) },
                doc_luc,
                dung_luong,
                sua_luc,
                loi,
            }
        })
        .collect();
    let khong_ro = khong_ro
        .iter()
        .map(|(t, nguon)| KhongRo {
            to: t.to.clone(),
            nguon: if nguon.is_empty() { "?".to_string() } else { nguon.clone() },
        })
        .collect();
    kn.tra(&Ra {
        ma: b.ma.clone(),
        ten: b.ten.clone(),
        file,
        can_doc,
        khong_ro,
        thu_muc: String::new(),
    })
    .await
}

/// quan_tri_ban_do.viec_doc_dang_mo của bộ: việc đọc bản đồ đang chờ / đang chạy — file của nó hiện "Đang đọc…"
/// (dgn rỗng = mọi file). Mới nhất trước; việc đầu tiên của bộ mà không ghi dgn thì mọi file đều đang đọc.
struct DangDoc {
    tat_ca: bool,
    ten: HashSet<String>,
}

async fn dang_doc(kn: &mut sqlx::PgConnection, dia_ban_id: i64, ma_bo: &str) -> Kq<DangDoc> {
    let hang = sqlx::query(
        "SELECT tham_so FROM viec WHERE dia_ban_id = $1 AND loai = 'doc_ban_do' AND trang_thai IN ('cho', 'dang_lam') ORDER BY id DESC",
    )
    .bind(dia_ban_id)
    .fetch_all(&mut *kn)
    .await?;
    let mut ra = DangDoc {
        tat_ca: false,
        ten: HashSet::new(),
    };
    for r in &hang {
        let ts: Option<sqlx::types::Json<serde_json::Value>> = r.try_get("tham_so")?;
        let ts = ts.map(|j| j.0).unwrap_or(serde_json::Value::Null);
        if ts.is_null() {
            continue;
        }
        let Some(ts) = ts.as_object() else {
            return Err(Loi::Nhuong("tham_so việc đọc dạng lạ"));
        };
        if ts.get("bo").and_then(serde_json::Value::as_str) != Some(ma_bo) {
            continue;
        }
        match ts.get("dgn") {
            None | Some(serde_json::Value::Null) => {
                ra.tat_ca = true;
                break;
            }
            Some(serde_json::Value::Array(ds)) if ds.is_empty() => {
                ra.tat_ca = true;
                break;
            }
            Some(serde_json::Value::Array(ds)) => {
                for d in ds {
                    if let Some(s) = d.as_str() {
                        ra.ten.insert(s.rsplit('/').next().unwrap_or(s).to_string());
                    }
                }
            }
            Some(_) => return Err(Loi::Nhuong("dgn của việc đọc dạng lạ")),
        }
    }
    Ok(ra)
}
