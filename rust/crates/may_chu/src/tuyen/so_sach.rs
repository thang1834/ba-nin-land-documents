//! routers/so_sach.py GET /dia-ban/{id}/ban-giao/ho-so.

use serde::Serialize;
use sqlx::Row;

use super::YeuCau;
use crate::loi_api::Kq;
use crate::xac_thuc::dia_ban_duoc_xem;

#[derive(Serialize)]
struct Dong {
    ma: String,
    phien: String,
    thon: String,
    bao_cao: String,
    ngay: String,
    ghi_chu: String,
    dong: String,
    dau: String,
    /// Giờ Việt Nam không kèm múi (so_sach.GIO_VN).
    luc: String,
    may: String,
    nguoi_dung_id: Option<i64>,
}

pub async fn ho_so_ban_giao(yc: &YeuCau<'_>) -> Kq<Vec<u8>> {
    let id = yc.id()?;
    let tv = yc.truy_van();
    let bao_cao = tv.chu("bao_cao")?;
    let (mut kn, ai) = yc.vao().await?;
    dia_ban_duoc_xem(&mut kn, &ai, id).await?;
    let ra = sqlx::query(
        "SELECT ma_ho_so, phien, thon, bao_cao, to_char(ngay, 'YYYY-MM-DD') AS ngay, ghi_chu, coalesce(so_dong::text, '') AS dong, dau,
                to_char(tao_luc AT TIME ZONE interval '7 hours', 'YYYY-MM-DD\"T\"HH24:MI:SS') AS luc, may, nguoi_dung_id
           FROM ban_giao WHERE dia_ban_id = $1 AND ($2::text IS NULL OR bao_cao = $2) ORDER BY tao_luc, id",
    )
    .bind(id)
    .bind(bao_cao)
    .fetch_all(&mut *kn)
    .await?
    .iter()
    .map(|r| {
        Ok(Dong {
            ma: r.try_get("ma_ho_so")?,
            phien: r.try_get("phien")?,
            thon: r.try_get("thon")?,
            bao_cao: r.try_get("bao_cao")?,
            ngay: r.try_get("ngay")?,
            ghi_chu: r.try_get("ghi_chu")?,
            dong: r.try_get("dong")?,
            dau: r.try_get("dau")?,
            luc: r.try_get("luc")?,
            may: r.try_get("may")?,
            nguoi_dung_id: r.try_get("nguoi_dung_id")?,
        })
    })
    .collect::<Kq<Vec<_>>>()?;
    kn.tra(&ra).await
}
