//! Thân trả lời / nhật ký / sự kiện dựng bằng [`V`] rồi in thành chữ JSON trước điểm chờ (`V` có `Rc`, không qua điểm chờ được) (dict giữ thứ tự khóa như của Python) cho tuyến ghi trang Nhập đơn, Sổ theo dõi, quy
//! chủ — in như `json.dumps(…, ensure_ascii=False, separators=(',', ':'))` (`tuyen::ban_do::json`). Cột JSONB ghi từ chữ JSON (`$n::jsonb`):
//! PostgreSQL tự xếp khóa nên thứ tự không đổi gì trong CSDL.

use std::borrow::Cow;

use hyper::StatusCode;
use loi::gia::{Tu, V};
use sqlx::Row;

use super::{Ghi, KHOA_SU_KIEN, Lap, TraLoi};
use crate::loi_api::{Kq, Loi};
use crate::tuyen::ban_do::json::{self, J};

pub fn in_ra(v: &V) -> Kq<String> {
    String::from_utf8(json::in_ra(v)?).map_err(|_| Loi::Nhuong("JSON không phải UTF-8"))
}

/// dict từ các cặp (khóa động).
pub fn tu(cap: Vec<(String, V)>) -> V {
    V::Tu(Tu(cap.into_iter().map(|(k, v)| (Cow::Owned(k), v)).collect()))
}

/// Thêm / thay một khóa động (dict[k] = v).
pub fn dat(t: &mut Tu, k: &str, v: V) {
    match t.0.iter_mut().find(|(x, _)| x == k) {
        Some(x) => x.1 = v,
        None => t.0.push((Cow::Owned(k.to_string()), v)),
    }
}

/// `v` đọc từ JSONB dạng [`J`] (gửi được qua điểm chờ).
pub fn cot_j(r: &sqlx::postgres::PgRow, ten: &str) -> Kq<Option<J>> {
    let s: Option<String> = r.try_get(ten)?;
    s.map(|s| json::doc(s.as_bytes())).transpose()
}

/// LoiApi(status, ma, cau, **them): thân {'loi', 'ma', *them} theo thứ tự đó; giao dịch rollback.
pub fn loi(status: StatusCode, ma: &str, cau: &str, them: Vec<(&'static str, V)>) -> Kq<TraLoi> {
    let mut t = Tu::default();
    t.dat("loi", cau);
    t.dat("ma", ma);
    for (k, v) in them {
        t.dat(k, v);
    }
    Ok(TraLoi {
        status,
        than: json::in_ra(&V::Tu(t))?,
        phat_lai: false,
        huy: true,
        sau: None,
    })
}

impl Ghi<'_> {
    /// dong_bo.tra_loi với thân là chữ JSON.
    pub(super) async fn tra_lap_v(&mut self, lap: &Lap, status: StatusCode, than: String) -> Kq<TraLoi> {
        if let (Some(_), Some(id)) = (&lap.khoa, lap.id) {
            sqlx::query("UPDATE khoa_lap SET ma_http = $2, than_phan_hoi = $3::jsonb WHERE id = $1")
                .bind(id)
                .bind(i32::from(status.as_u16()))
                .bind(&than)
                .execute(&mut *self.kn)
                .await?;
        }
        Ok(TraLoi {
            status,
            than: than.into_bytes(),
            phat_lai: false,
            huy: false,
            sau: None,
        })
    }

    /// nhat_ky.ghi với trước / sau là chữ JSON (None → JSON null).
    pub(super) async fn nhat_ky_v(
        &mut self,
        hanh_dong: &str,
        doi_tuong: &str,
        doi_tuong_id: Option<String>,
        truoc: Option<String>,
        sau: Option<String>,
        dia_ban_id: Option<i64>,
    ) -> Kq<()> {
        let j = |v: Option<String>| v.unwrap_or_else(|| "null".to_string());
        sqlx::query(
            "INSERT INTO nhat_ky (nguoi_dung_id, thiet_bi_id, dia_ban_id, hanh_dong, doi_tuong, doi_tuong_id, truoc, sau)
             VALUES ($1, $2, $3, $4, $5, $6, $7::jsonb, $8::jsonb)",
        )
        .bind(self.ai.nguoi_id)
        .bind(self.ai.thiet_bi_id)
        .bind(dia_ban_id)
        .bind(hanh_dong)
        .bind(doi_tuong)
        .bind(doi_tuong_id)
        .bind(j(truoc))
        .bind(j(sau))
        .execute(&mut *self.kn)
        .await?;
        Ok(())
    }

    /// dong_bo.phat với dữ liệu là chữ JSON.
    pub(super) async fn phat_v(&mut self, loai: &str, doi_tuong: &str, id: &str, dia_ban_id: i64, du_lieu: String) -> Kq<()> {
        sqlx::query("SELECT pg_advisory_xact_lock($1)")
            .bind(KHOA_SU_KIEN)
            .execute(&mut *self.kn)
            .await?;
        sqlx::query("INSERT INTO su_kien (dia_ban_id, loai, doi_tuong, doi_tuong_id, du_lieu) VALUES ($1, $2, $3, $4, $5::jsonb)")
            .bind(dia_ban_id)
            .bind(loai)
            .bind(doi_tuong)
            .bind(id)
            .bind(du_lieu)
            .execute(&mut *self.kn)
            .await?;
        Ok(())
    }

    /// `_dia_ban(phien, ai, id_, can)`: không có địa bàn → 404, rồi kiem_quyen.
    pub(super) async fn dia_ban(&mut self, id: i64, can_sua: bool) -> Kq<()> {
        let co: Option<i64> = sqlx::query_scalar("SELECT id FROM dia_ban WHERE id = $1")
            .bind(id)
            .fetch_optional(&mut *self.kn)
            .await?;
        if co.is_none() {
            return Err(crate::loi_api::khong_co("Không có địa bàn này."));
        }
        self.kiem_quyen(id, can_sua).await
    }
}
