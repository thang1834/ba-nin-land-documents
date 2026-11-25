//! POST /api/v1/tien-do/moc (routers/tien_do.chup_moc): chụp mốc hôm nay cho mọi địa bàn người gọi được xem và đã có dữ liệu.
//! Số liệu tính bằng chính phần đọc + tính của trang Tiến độ (`tuyen::tien_do::{doc, tinh}`), nội dung mốc bằng
//! `loi::ui_core::tien_do::noi_dung_moc`. Không nhật ký, không sự kiện, không Idempotency-Key — như bản Python.

use hyper::StatusCode;
use loi::gia::V;
use loi::ui_core::gio::Gio;
use loi::ui_core::tien_do::noi_dung_moc;
use serde::Serialize;

use super::{Ghi, TraLoi, tra, tra_v};
use crate::loi_api::{Kq, Loi};
use crate::sql_gio_vn;
use crate::tuyen::tien_do::{doc, tinh};

/// Danh sách địa bàn được xem (quản trị viên: tất cả), trừ địa bàn đã cất, theo mã — `_duoc_xem` của bản Python.
async fn duoc_xem(g: &mut Ghi<'_>) -> Kq<Vec<(i64, String)>> {
    let ds: Vec<(i64, String)> = if g.ai.la_admin() {
        sqlx::query_as("SELECT id, ma FROM dia_ban WHERE cat_luc IS NULL ORDER BY ma")
            .fetch_all(&mut *g.kn)
            .await?
    } else {
        sqlx::query_as(
            "SELECT id, ma FROM dia_ban WHERE cat_luc IS NULL AND id IN (SELECT dia_ban_id FROM quyen_dia_ban WHERE nguoi_dung_id = $1)
             ORDER BY ma",
        )
        .bind(g.ai.nguoi_id)
        .fetch_all(&mut *g.kn)
        .await?
    };
    Ok(ds)
}

pub async fn chup(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    #[derive(Serialize)]
    struct Ra {
        da_chup: Vec<String>,
    }
    // _hom_nay(): giờ Việt Nam lúc này, không múi (đồng hồ của máy chủ CSDL — cùng máy với bản Python)
    let luc: String = sqlx::query_scalar(concat!("SELECT ", sql_gio_vn!("clock_timestamp()")))
        .fetch_one(&mut *g.kn)
        .await?;
    let ngay = luc.get(..10).ok_or(Loi::Nhuong("giờ CSDL lạ"))?.to_string();
    let mut da_chup = Vec::new();
    for (id, ma) in duoc_xem(g).await? {
        let t = doc(&mut *g.kn, id).await?;
        // V có Rc: tính xong, in chữ JSON rồi mới qua điểm chờ
        let nd = tokio::task::block_in_place(|| -> Kq<Option<String>> {
            let kq = tinh(&t)?;
            if !kq.lay("co_du_lieu").is_some_and(V::co) {
                return Ok(None);
            }
            let (gio, _) = Gio::doc(&luc).ok().flatten().ok_or(Loi::Nhuong("giờ CSDL lạ"))?;
            let nd = noi_dung_moc(&kq, gio).map_err(|_| Loi::Nhuong("lõi tiến độ nhường"))?;
            tra_v::in_ra(&V::Tu(nd)).map(Some)
        })?;
        let Some(nd) = nd else { continue };
        sqlx::query(
            "INSERT INTO tien_do_moc (dia_ban_id, ngay, du_lieu) VALUES ($1, $2::date, $3::jsonb)
             ON CONFLICT (dia_ban_id, ngay) DO UPDATE SET du_lieu = excluded.du_lieu, sua_luc = now()",
        )
        .bind(id)
        .bind(&ngay)
        .bind(nd)
        .execute(&mut *g.kn)
        .await?;
        da_chup.push(ma);
    }
    tra(StatusCode::OK, &Ra { da_chup })
}
