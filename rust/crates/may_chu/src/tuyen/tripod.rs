//! routers/tripod.py GET /api/v1/dia-ban/{id}/tripod (trung_tam/tripod.tom_tat): máy tính xem điện thoại tripod của chính tài khoản đã sẵn
//! sàng chưa. Các tuyến khác của tripod ghi CSDL: tuyen_ghi/tripod.rs.

use serde::Serialize;
use serde_json::value::RawValue;
use sqlx::Row;

use super::YeuCau;
use crate::csdl::json;
use crate::loi_api::Kq;
use crate::xac_thuc::dia_ban_duoc_sua;

#[derive(Serialize)]
struct ThietBi {
    id: i64,
    ten: String,
}

#[derive(Serialize)]
struct TomTat {
    san_sang: bool,
    thiet_bi: Option<ThietBi>,
    anh: Box<RawValue>,
    dang_chup: bool,
}

pub async fn tom_tat(yc: &YeuCau<'_>) -> Kq<Vec<u8>> {
    let id = yc.id()?;
    let (mut kn, ai) = yc.vao().await?;
    dia_ban_duoc_sua(&mut kn, &ai, id).await?;
    let r = sqlx::query(
        "SELECT thiet_bi_id, ten, thong_so,
                thiet_bi_id IS NOT NULL AND lan_cuoi > clock_timestamp() - interval '6 seconds' AS san_sang,
                coalesce(lenh_id IS NOT NULL AND lenh_luc > clock_timestamp() - interval '35 seconds' AND lenh_xong IS false, false) AS dang_chup
           FROM tripod WHERE dia_ban_id = $1 AND nguoi_dung_id = $2",
    )
    .bind(id)
    .bind(ai.nguoi_id)
    .fetch_optional(&mut *kn)
    .await?;
    let ra = match r {
        None => TomTat {
            san_sang: false,
            thiet_bi: None,
            anh: RawValue::from_string("{}".into()).map_err(|_| crate::loi_api::Loi::Nhuong("JSON"))?,
            dang_chup: false,
        },
        Some(r) => {
            let tb: Option<i64> = r.try_get("thiet_bi_id")?;
            TomTat {
                san_sang: r.try_get("san_sang")?,
                thiet_bi: tb
                    .map(|id| {
                        Ok::<_, sqlx::Error>(ThietBi {
                            id,
                            ten: r.try_get("ten")?,
                        })
                    })
                    .transpose()?,
                anh: json(&r, "thong_so")?
                    .map_or_else(|| RawValue::from_string("null".into()), Ok)
                    .map_err(|_| crate::loi_api::Loi::Nhuong("JSON"))?,
                dang_chup: r.try_get("dang_chup")?,
            }
        }
    };
    kn.tra(&ra).await
}
