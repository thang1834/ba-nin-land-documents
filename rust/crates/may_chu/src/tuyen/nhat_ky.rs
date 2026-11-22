//! routers/nhat_ky.py GET /nhat-ky.

use serde::Serialize;
use serde_json::value::RawValue;
use sqlx::{Postgres, QueryBuilder, Row};

use super::YeuCau;
use crate::csdl::{gio, json};
use crate::loi_api::{Kq, Loi};
use crate::sql_gio;

#[derive(Serialize)]
struct Dong {
    id: i64,
    luc: String,
    nguoi_dung_id: Option<i64>,
    thiet_bi_id: Option<i64>,
    dia_ban_id: Option<i64>,
    hanh_dong: String,
    doi_tuong: String,
    doi_tuong_id: Option<String>,
    truoc: Option<Box<RawValue>>,
    sau: Option<Box<RawValue>>,
    email: Option<String>,
    nguon: Option<String>,
    luot: Option<String>,
    ma: Option<String>,
}

pub async fn nhat_ky(yc: &YeuCau<'_>) -> Kq<Vec<u8>> {
    let tv = yc.truy_van();
    if tv.chu("tu_luc")?.is_some() || tv.chu("den_luc")?.is_some() {
        return Err(Loi::Nhuong("lọc theo giờ: pydantic nhận nhiều dạng ngày giờ"));
    }
    let gioi_han = tv.so("gioi_han")?.unwrap_or(100);
    if !(1..=500).contains(&gioi_han) {
        return Err(Loi::Nhuong("gioi_han ngoài 1–500"));
    }
    let mut cau: QueryBuilder<Postgres> = QueryBuilder::new(concat!(
        "SELECT id, ",
        sql_gio!("luc"),
        " AS luc, nguoi_dung_id, thiet_bi_id, dia_ban_id, hanh_dong, doi_tuong, doi_tuong_id, truoc, sau, email, nguon, luot, ma FROM nhat_ky WHERE true"
    ));
    for (ten, dieu_kien) in [
        ("nguoi_dung_id", " AND nguoi_dung_id = "),
        ("dia_ban_id", " AND dia_ban_id = "),
        ("truoc_id", " AND id < "),
    ] {
        if let Some(v) = tv.so(ten)? {
            cau.push(dieu_kien).push_bind(v);
        }
    }
    for (ten, dieu_kien) in [
        ("doi_tuong", " AND doi_tuong = "),
        ("hanh_dong", " AND hanh_dong = "),
        ("nguon", " AND nguon = "),
        ("luot", " AND luot = "),
    ] {
        if let Some(v) = tv.chu(ten)? {
            cau.push(dieu_kien).push_bind(v.to_string());
        }
    }
    if let Some(v) = tv.chu("tim")?.filter(|v| !v.is_empty()) {
        cau.push(" AND (strpos(lower(ma), lower(")
            .push_bind(v.to_string())
            .push(")) > 0 OR strpos(lower(doi_tuong_id), lower(")
            .push_bind(v.to_string())
            .push(")) > 0 OR luot IN (SELECT luot FROM lich_su WHERE strpos(lower(ma), lower(")
            .push_bind(v.to_string())
            .push(")) > 0 OR strpos(lower(ma_ho_so), lower(")
            .push_bind(v.to_string())
            .push(")) > 0))");
    }
    cau.push(" ORDER BY nhat_ky.id DESC LIMIT ").push_bind(gioi_han);

    let (mut kn, ai) = yc.vao().await?;
    ai.chi_admin()?;
    let ra = cau
        .build()
        .fetch_all(&mut *kn)
        .await?
        .iter()
        .map(|r| {
            Ok(Dong {
                id: r.try_get("id")?,
                luc: gio(r, "luc")?,
                nguoi_dung_id: r.try_get("nguoi_dung_id")?,
                thiet_bi_id: r.try_get("thiet_bi_id")?,
                dia_ban_id: r.try_get("dia_ban_id")?,
                hanh_dong: r.try_get("hanh_dong")?,
                doi_tuong: r.try_get("doi_tuong")?,
                doi_tuong_id: r.try_get("doi_tuong_id")?,
                truoc: json(r, "truoc")?,
                sau: json(r, "sau")?,
                email: r.try_get("email")?,
                nguon: r.try_get("nguon")?,
                luot: r.try_get("luot")?,
                ma: r.try_get("ma")?,
            })
        })
        .collect::<Kq<Vec<_>>>()?;
    kn.tra(&ra).await
}
