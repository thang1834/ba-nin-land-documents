//! routers/dang_nhap.py GET /toi, routers/quan_tri_nguoi.py.

use std::collections::HashMap;

use serde::Serialize;
use sqlx::Row;
use sqlx::postgres::PgRow;

use super::YeuCau;
use crate::csdl::{gio, gio_hay_trong};
use crate::loi_api::{Kq, Loi};
use crate::sql_gio;

#[derive(Serialize)]
struct Nguoi {
    id: i64,
    email: String,
    ho_ten: String,
    vai: String,
    khoa: bool,
    phien_ban: i32,
}

#[derive(Serialize, Clone)]
struct ThietBi {
    id: i64,
    ten: String,
    loai: String,
    ban_app: Option<i32>,
    tao_luc: String,
    dung_cuoi_luc: String,
    thu_hoi_luc: Option<String>,
}

const COT_THIET_BI: &str = concat!(
    "SELECT id, nguoi_dung_id, ten, loai, ban_app, ",
    sql_gio!("tao_luc"),
    " AS tao_luc, ",
    sql_gio!("dung_cuoi_luc"),
    " AS dung_cuoi_luc, ",
    sql_gio!("thu_hoi_luc"),
    " AS thu_hoi_luc FROM thiet_bi WHERE ($1::bigint IS NULL OR nguoi_dung_id = $1) AND ($2 OR thu_hoi_luc IS NULL) ORDER BY id"
);

fn ra_thiet_bi(r: &PgRow) -> Kq<ThietBi> {
    Ok(ThietBi {
        id: r.try_get("id")?,
        ten: r.try_get("ten")?,
        loai: r.try_get("loai")?,
        ban_app: r.try_get("ban_app")?,
        tao_luc: gio(r, "tao_luc")?,
        dung_cuoi_luc: gio(r, "dung_cuoi_luc")?,
        thu_hoi_luc: gio_hay_trong(r, "thu_hoi_luc")?,
    })
}

pub async fn toi(yc: &YeuCau<'_>) -> Kq<Vec<u8>> {
    #[derive(Serialize)]
    struct Quyen {
        dia_ban: String,
        ten_xa: String,
        vai: String,
    }
    #[derive(Serialize)]
    struct Ra {
        nguoi: Nguoi,
        thiet_bi: ThietBi,
        quyen: Vec<Quyen>,
        cac_thiet_bi: Vec<ThietBi>,
    }
    let (mut kn, ai) = yc.vao().await?;
    let quyen = sqlx::query(
        "SELECT d.ma, d.ten_xa, q.vai FROM dia_ban d JOIN quyen_dia_ban q ON q.dia_ban_id = d.id
          WHERE q.nguoi_dung_id = $1 AND d.cat_luc IS NULL ORDER BY d.ma",
    )
    .bind(ai.nguoi_id)
    .fetch_all(&mut *kn)
    .await?
    .iter()
    .map(|r| {
        Ok(Quyen {
            dia_ban: r.try_get("ma")?,
            ten_xa: r.try_get("ten_xa")?,
            vai: r.try_get("vai")?,
        })
    })
    .collect::<Kq<Vec<_>>>()?;
    let cac = sqlx::query(COT_THIET_BI).bind(ai.nguoi_id).bind(false).fetch_all(&mut *kn).await?;
    let cac_thiet_bi = cac.iter().map(ra_thiet_bi).collect::<Kq<Vec<_>>>()?;
    let thiet_bi = cac_thiet_bi
        .iter()
        .find(|t| t.id == ai.thiet_bi_id)
        .cloned()
        .ok_or(Loi::Nhuong("thiết bị vừa bị thu hồi giữa chừng"))?;
    let nguoi = Nguoi {
        id: ai.nguoi_id,
        email: ai.email,
        ho_ten: ai.ho_ten,
        vai: ai.vai,
        khoa: false,
        phien_ban: ai.nguoi_phien_ban,
    };
    kn.tra(&Ra {
        nguoi,
        thiet_bi,
        quyen,
        cac_thiet_bi,
    })
    .await
}

pub async fn danh_sach(yc: &YeuCau<'_>) -> Kq<Vec<u8>> {
    #[derive(Serialize)]
    struct Quyen {
        dia_ban: String,
        vai: String,
    }
    #[derive(Serialize)]
    struct Ra {
        #[serde(flatten)]
        nguoi: Nguoi,
        quyen: Vec<Quyen>,
    }
    let (mut kn, ai) = yc.vao().await?;
    ai.chi_admin()?;
    let mut quyen: HashMap<i64, Vec<Quyen>> = HashMap::new();
    for r in sqlx::query("SELECT q.nguoi_dung_id, d.ma, q.vai FROM quyen_dia_ban q JOIN dia_ban d ON d.id = q.dia_ban_id ORDER BY d.ma")
        .fetch_all(&mut *kn)
        .await?
    {
        quyen.entry(r.try_get("nguoi_dung_id")?).or_default().push(Quyen {
            dia_ban: r.try_get("ma")?,
            vai: r.try_get("vai")?,
        });
    }
    let ra = sqlx::query("SELECT id, email, ho_ten, vai, khoa, phien_ban FROM nguoi_dung ORDER BY email")
        .fetch_all(&mut *kn)
        .await?
        .iter()
        .map(|r| {
            let nguoi = Nguoi {
                id: r.try_get("id")?,
                email: r.try_get("email")?,
                ho_ten: r.try_get("ho_ten")?,
                vai: r.try_get("vai")?,
                khoa: r.try_get("khoa")?,
                phien_ban: r.try_get("phien_ban")?,
            };
            let quyen = quyen.remove(&nguoi.id).unwrap_or_default();
            Ok(Ra { nguoi, quyen })
        })
        .collect::<Kq<Vec<_>>>()?;
    kn.tra(&ra).await
}

pub async fn thiet_bi(yc: &YeuCau<'_>) -> Kq<Vec<u8>> {
    #[derive(Serialize)]
    struct Ra {
        #[serde(flatten)]
        thiet_bi: ThietBi,
        nguoi_dung_id: i64,
    }
    let cua = yc.truy_van().so("nguoi_dung_id")?;
    let (mut kn, ai) = yc.vao().await?;
    ai.chi_admin()?;
    let ra = sqlx::query(COT_THIET_BI)
        .bind(cua)
        .bind(true)
        .fetch_all(&mut *kn)
        .await?
        .iter()
        .map(|r| {
            Ok(Ra {
                thiet_bi: ra_thiet_bi(r)?,
                nguoi_dung_id: r.try_get("nguoi_dung_id")?,
            })
        })
        .collect::<Kq<Vec<_>>>()?;
    kn.tra(&ra).await
}
