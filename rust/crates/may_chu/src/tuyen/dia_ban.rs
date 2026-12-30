//! routers/dia_ban.py: danh sách địa bàn (kèm chữ cấp — quan_tri_dia_ban.cap_dia_ban) và thôn.

use std::collections::HashMap;

use loi::chu::nfc;
use loi::py::noi_tu;
use serde::ser::SerializeMap;
use serde::{Deserialize, Serialize, Serializer};
use serde_json::Value;
use serde_json::value::RawValue;
use sqlx::types::Json;
use sqlx::{PgConnection, Row};

use super::YeuCau;
use crate::csdl::{json, thoat_like};
use crate::loi_api::{Kq, Loi};
use crate::xac_thuc::dia_ban_duoc_xem;

/// config.CAP_TINH, CAP_XA
const CAP_TINH: [&str; 2] = ["Thành phố", "Tỉnh"];
const CAP_XA: [&str; 3] = ["Xã", "Phường", "Đặc khu"];
/// config.ADDRESS_2_LEVEL: (mã địa bàn, xa_moi, tinh_moi) — dự phòng khi địa bàn chưa khai Địa chỉ 2 cấp. test_cua_rust.py giữ khớp config.py.
pub(super) const DIA_CHI_2_CAP: [(&str, &str, &str); 1] = [("bac_ninh/cam_ly", "Xã Cẩm Lý", "Thành phố Bắc Ninh")];

#[derive(Serialize)]
struct DiaBan {
    id: i64,
    ma: String,
    ten_tinh: String,
    ten_xa: String,
    ma_xa: Option<String>,
    phien_ban: i32,
    so_thon: i64,
    cap_tinh: &'static str,
    cap_xa: &'static str,
}

pub async fn danh_sach(yc: &YeuCau<'_>) -> Kq<Vec<u8>> {
    let (mut kn, ai) = yc.vao().await?;
    let hang = sqlx::query(
        "SELECT d.id, d.ma, d.ten_tinh, d.ten_xa, d.ma_xa, d.phien_ban, d.cau_hinh -> 'dia_chi_2_cap' AS dc,
                (SELECT count(*) FROM thon t WHERE t.dia_ban_id = d.id) AS so_thon
           FROM dia_ban d
          WHERE d.cat_luc IS NULL AND ($1 OR d.id IN (SELECT dia_ban_id FROM quyen_dia_ban WHERE nguoi_dung_id = $2))
          ORDER BY d.ma",
    )
    .bind(ai.la_admin())
    .bind(ai.nguoi_id)
    .fetch_all(&mut *kn)
    .await?;
    let mut ds = Vec::with_capacity(hang.len());
    for r in &hang {
        let ma: String = r.try_get("ma")?;
        let dc = r.try_get::<Option<Json<Value>>, _>("dc")?.map(|j| j.0);
        let (cap_tinh, cap_xa) = cac_cap(&ma, dc.as_ref())?;
        ds.push(DiaBan {
            id: r.try_get("id")?,
            ma,
            ten_tinh: r.try_get("ten_tinh")?,
            ten_xa: r.try_get("ten_xa")?,
            ma_xa: r.try_get("ma_xa")?,
            phien_ban: r.try_get("phien_ban")?,
            so_thon: r.try_get("so_thon")?,
            cap_tinh,
            cap_xa,
        });
    }
    bu_cap_tinh(&mut kn, &mut ds).await?;
    kn.tra(&ds).await
}

/// Cấp tỉnh chưa khai: theo bản ghi riêng của tỉnh, rồi xã cùng tỉnh trong danh sách, rồi mọi xã cùng tỉnh.
async fn bu_cap_tinh(kn: &mut PgConnection, ds: &mut [DiaBan]) -> Kq<()> {
    let tinh = |ma: &str| ma.split('/').next().unwrap_or_default().to_string();
    if ds.iter().all(|d| !d.cap_tinh.is_empty()) {
        return Ok(());
    }
    let mut chung: HashMap<String, &'static str> = HashMap::new();
    for r in sqlx::query("SELECT ma, cap FROM tinh WHERE cap <> ''").fetch_all(&mut *kn).await? {
        let cap: String = r.try_get("cap")?;
        let cap = CAP_TINH.iter().find(|c| **c == cap).ok_or(Loi::Nhuong("cấp tỉnh lạ"))?;
        chung.insert(r.try_get("ma")?, cap);
    }
    for d in ds.iter().filter(|d| !d.cap_tinh.is_empty()) {
        chung.entry(tinh(&d.ma)).or_insert(d.cap_tinh);
    }
    for d in ds.iter_mut().filter(|d| d.cap_tinh.is_empty()) {
        let ma_tinh = tinh(&d.ma);
        if !chung.contains_key(&ma_tinh) {
            let cap = cap_tinh_khac(kn, &ma_tinh).await?;
            chung.insert(ma_tinh.clone(), cap);
        }
        d.cap_tinh = chung.get(&ma_tinh).copied().unwrap_or_default();
    }
    Ok(())
}

/// quan_tri_dia_ban._province_level
async fn cap_tinh_khac(kn: &mut PgConnection, ma_tinh: &str) -> Kq<&'static str> {
    for r in sqlx::query("SELECT ma, cau_hinh -> 'dia_chi_2_cap' AS dc FROM dia_ban WHERE ma LIKE $1 ESCAPE '\\' ORDER BY ma")
        .bind(format!("{}/%", thoat_like(ma_tinh)))
        .fetch_all(kn)
        .await?
    {
        let dc = r.try_get::<Option<Json<Value>>, _>("dc")?.map(|j| j.0);
        let (cap, _) = cac_cap(r.try_get("ma")?, dc.as_ref())?;
        if !cap.is_empty() {
            return Ok(cap);
        }
    }
    Ok("")
}

/// (cấp tỉnh, cấp xã) theo Địa chỉ 2 cấp của địa bàn.
pub fn cac_cap(ma: &str, dc: Option<&Value>) -> Kq<(&'static str, &'static str)> {
    let (tinh, xa) = match dc {
        Some(Value::Object(o)) => {
            let chu = |k: &str| match o.get(k) {
                None | Some(Value::Null) => Ok(""),
                Some(Value::String(s)) => Ok(s.as_str()),
                Some(_) => Err(Loi::Nhuong("địa chỉ 2 cấp không phải chữ")),
            };
            (chu("tinh_moi")?, chu("xa_moi")?)
        }
        _ => DIA_CHI_2_CAP.iter().find(|x| x.0 == ma).map_or(("", ""), |x| (x.2, x.1)),
    };
    Ok((cap_dau(tinh, &CAP_TINH), cap_dau(xa, &CAP_XA)))
}

/// config._cap_dau
fn cap_dau(chu: &str, cac_cap: &[&'static str]) -> &'static str {
    let t = noi_tu(&nfc(chu)).to_lowercase();
    cac_cap
        .iter()
        .find(|c| t.strip_prefix(&c.to_lowercase()).is_some_and(|con| con.starts_with(' ')))
        .copied()
        .unwrap_or_default()
}

// ------------------------------------------------------------------------------------------------------------ thôn
#[derive(Serialize)]
struct Thon {
    id: i64,
    dia_ban_id: i64,
    ten: String,
    thu_tu: i32,
    to_ban_do: Option<Box<RawValue>>,
    thon_cu: ThonCu,
    phien_ban: i32,
}

/// mo_hinh.ThonCuGiuThuTu: dưới CSDL là danh sách [{"ten", "to"}], ra ngoài là {thôn cũ: [tờ]} đúng thứ tự khai.
enum ThonCu {
    NguyenVan(Box<RawValue>),
    Muc(Vec<MucThonCu>),
}

#[derive(Deserialize)]
struct MucThonCu {
    ten: String,
    to: Box<RawValue>,
}

impl Serialize for ThonCu {
    fn serialize<S: Serializer>(&self, s: S) -> Result<S::Ok, S::Error> {
        match self {
            ThonCu::NguyenVan(v) => v.serialize(s),
            ThonCu::Muc(ds) => {
                let mut m = s.serialize_map(Some(ds.len()))?;
                for x in ds {
                    m.serialize_entry(&x.ten, &x.to)?;
                }
                m.end()
            }
        }
    }
}

fn thon_cu(v: Option<Box<RawValue>>) -> Kq<ThonCu> {
    let Some(v) = v.filter(|v| v.get() != "null") else {
        return Ok(ThonCu::Muc(Vec::new()));
    };
    if v.get().starts_with('{') {
        return Ok(ThonCu::NguyenVan(v));
    }
    let ds: Vec<MucThonCu> = serde_json::from_str(v.get()).map_err(|_| Loi::Nhuong("thôn cũ dạng lạ"))?;
    let mut ra: Vec<MucThonCu> = Vec::with_capacity(ds.len());
    for x in ds {
        match ra.iter_mut().find(|y| y.ten == x.ten) {
            Some(y) => y.to = x.to, // tên lặp: giá trị sau, chỗ cũ (dict của Python)
            None => ra.push(x),
        }
    }
    Ok(ThonCu::Muc(ra))
}

pub async fn thon(yc: &YeuCau<'_>) -> Kq<Vec<u8>> {
    let id = yc.id()?;
    let (mut kn, ai) = yc.vao().await?;
    dia_ban_duoc_xem(&mut kn, &ai, id).await?;
    let ra = sqlx::query(
        "SELECT id, dia_ban_id, ten, thu_tu, to_ban_do, thon_cu, phien_ban FROM thon WHERE dia_ban_id = $1 ORDER BY thu_tu, id",
    )
    .bind(id)
    .fetch_all(&mut *kn)
    .await?
    .iter()
    .map(|r| {
        Ok(Thon {
            id: r.try_get("id")?,
            dia_ban_id: r.try_get("dia_ban_id")?,
            ten: r.try_get("ten")?,
            thu_tu: r.try_get("thu_tu")?,
            to_ban_do: json(r, "to_ban_do")?,
            thon_cu: thon_cu(json(r, "thon_cu")?)?,
            phien_ban: r.try_get("phien_ban")?,
        })
    })
    .collect::<Kq<Vec<_>>>()?;
    kn.tra(&ra).await
}

// ------------------------------------------------------------------------------------------------------------ VBDLIS
/// routers/dia_ban.py `cau_hinh_vbdlis`: cấu hình VBDLIS của địa bàn, đọc từ cột `dia_ban.cau_hinh_vbdlis` — quản trị viên +
/// người có quyền xem ở địa bàn. Thứ tự khóa của trả lời như `vbdlis_cau_hinh.ra_cau_hinh`; `cau_hinh` giữ nguyên chữ JSONB
/// (PostgreSQL đã xếp khóa khi lưu, như `json.loads` rồi `json.dumps` của bản Python).
#[derive(Serialize)]
struct CauHinhVbdlisTra {
    dia_ban_id: i64,
    ma: String,
    ma_xa: Option<String>,
    cau_hinh: Box<RawValue>,
}

pub async fn cau_hinh_vbdlis(yc: &YeuCau<'_>) -> Kq<Vec<u8>> {
    let id = yc.id()?;
    let (mut kn, ai) = yc.vao().await?;
    dia_ban_duoc_xem(&mut kn, &ai, id).await?;
    let r = sqlx::query("SELECT id, ma, ma_xa, cau_hinh_vbdlis::text AS cau_hinh FROM dia_ban WHERE id = $1")
        .bind(id)
        .fetch_one(&mut *kn)
        .await?;
    let ch: Option<String> = r.try_get("cau_hinh")?;
    kn.tra(&CauHinhVbdlisTra {
        dia_ban_id: r.try_get("id")?,
        ma: r.try_get("ma")?,
        ma_xa: r.try_get("ma_xa")?,
        cau_hinh: RawValue::from_string(ch.unwrap_or_else(|| "{}".into()))
            .map_err(|_| Loi::Nhuong("cau_hinh_vbdlis trong CSDL không phải JSON"))?,
    })
    .await
}

#[cfg(test)]
mod test {
    use super::*;

    #[test]
    fn chu_cap() {
        assert_eq!(cap_dau("  thành  phố Bắc Ninh", &CAP_TINH), "Thành phố");
        assert_eq!(cap_dau("Tỉnh Bắc Giang", &CAP_TINH), "Tỉnh");
        assert_eq!(cap_dau("Tỉnh", &CAP_TINH), "");
        assert_eq!(cap_dau("Xã Cẩm Lý", &CAP_XA), "Xã"); // dấu rời
        assert_eq!(cac_cap("bac_ninh/cam_ly", None).unwrap(), ("Thành phố", "Xã"));
        assert_eq!(
            cac_cap(
                "bac_ninh/cam_ly",
                Some(&serde_json::json!({"xa_moi": "Phường X", "tinh_moi": null}))
            )
            .unwrap(),
            ("", "Phường")
        );
        assert!(cac_cap("x/y", Some(&serde_json::json!({"xa_moi": 5}))).is_err());
    }

    #[test]
    fn thon_cu_giu_thu_tu() {
        let ra = |s: &str| serde_json::to_string(&thon_cu(Some(RawValue::from_string(s.into()).unwrap())).unwrap()).unwrap();
        assert_eq!(
            ra(r#"[{"to": ["2"], "ten": "B"}, {"to": [], "ten": "A"}, {"ten": "B", "to": ["3"]}]"#),
            r#"{"B":["3"],"A":[]}"#
        );
        assert_eq!(ra(r#"{"B": ["2"]}"#), r#"{"B": ["2"]}"#);
        assert_eq!(ra("null"), "{}");
    }

    #[test]
    fn cau_hinh_vbdlis_giu_thu_tu_khoa() {
        let tra = CauHinhVbdlisTra {
            dia_ban_id: 1,
            ma: "bac_ninh/cam_ly".into(),
            ma_xa: Some("07519".into()),
            cau_hinh: RawValue::from_string("{}".into()).unwrap(),
        };
        assert_eq!(
            serde_json::to_string(&tra).unwrap(),
            r#"{"dia_ban_id":1,"ma":"bac_ninh/cam_ly","ma_xa":"07519","cau_hinh":{}}"#
        );
    }
}
