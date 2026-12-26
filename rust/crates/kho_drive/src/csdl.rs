//! Đọc CSDL của `kho_drive` (một kết nối, chỉ đọc). Lỗi nào cũng thành lý do nhường — câu lỗi của sqlx không đưa ra (có thể chép lại
//! chuỗi kết nối).

use std::collections::HashSet;

use sqlx::postgres::PgConnectOptions;
use sqlx::{Connection, PgConnection, Row};

/// Chuỗi kết nối kiểu SQLAlchemy (`postgresql+psycopg://…`) → tùy chọn của sqlx (như `may_chu::cau_hinh::ket_noi_csdl`).
fn tuy_chon(db_url: &str) -> Result<PgConnectOptions, String> {
    let url = match db_url.split_once("://") {
        Some((dau, con)) => format!("{}://{con}", dau.split('+').next().unwrap_or(dau)),
        None => return Err("TRUNG_TAM_DB_URL không phải chuỗi kết nối".into()),
    };
    url.parse().map_err(|_| "TRUNG_TAM_DB_URL không đọc được".into())
}

pub async fn ket_noi(db_url: &str) -> Result<PgConnection, String> {
    let o = tuy_chon(db_url)?;
    let mut kn = PgConnection::connect_with(&o)
        .await
        .map_err(|_| "không kết nối được CSDL".to_string())?;
    // sqlx ép phiên về UTC; psycopg của bản Python giữ múi giờ của máy chủ CSDL (str(datetime) trong dấu Sheet) — như cửa máy chủ:
    // BANIN_CUA_MUI_GIO, không thì múi ghim ở mức CSDL (ALTER DATABASE), cuối cùng log_timezone của cụm.
    sqlx::query("SELECT set_config('TimeZone', coalesce($1, (SELECT split_part(x, '=', 2) FROM pg_db_role_setting s JOIN pg_database d ON d.oid = s.setdatabase, unnest(s.setconfig) x WHERE d.datname = current_database() AND s.setrole = 0 AND x ILIKE 'timezone=%' LIMIT 1), current_setting('log_timezone')), false)")
        .bind(std::env::var("BANIN_CUA_MUI_GIO").ok().filter(|v| !v.trim().is_empty()))
        .execute(&mut kn)
        .await
        .map_err(|_| "không đặt được múi giờ phiên CSDL".to_string())?;
    Ok(kn)
}

/// `kho_drive._SQL_GIU` (cùng câu SQL).
const SQL_GIU: &str = "
select t.sha256 from tep t where t.id in (
  select q.tep_id from ho_so_quet q
   where q.loai <> 'gcn' or not exists (
     select 1 from ho_so h join phien_ocr p on p.id = h.phien_ocr_id
      where p.dia_ban_id = q.dia_ban_id and h.ma = split_part(q.duong, '/', 1))
  union
  select x.tep_id from ho_so_tep x join ho_so h on h.id = x.ho_so_id
   where exists (select 1 from ra_soat_dong r where r.phien_ocr_id = h.phien_ocr_id and r.ma_ho_so = h.ma and r.trang_thai = 'Chưa kiểm')
      or not exists (select 1 from ra_soat_dong r where r.phien_ocr_id = h.phien_ocr_id and r.ma_ho_so = h.ma)
  union
  select g.tep_id from tn_trang g join tn_ho_so s on s.id = g.ho_so_id where s.trang_thai not in ('da_chuyen', 'huy')
  union
  select unnest(array[d.tep_don_id, d.tep_cccd_id, d.tep_chu_ky_id, d.tep_truoc_id, d.tep_sau_id, d.chu_ky_cho_tep_id])
    from don_dkdd d where d.trang_thai = 'da_luu'
  union
  select (a.value ->> 'tep_id')::bigint from don_mo m, jsonb_each(m.anh) a
   where m.dong_luc is null and jsonb_typeof(a.value) = 'object' and a.value ? 'tep_id'
)
";

/// `kho_drive.tep_can_giu`: {sha256} tệp của việc còn dở.
pub async fn tep_can_giu(kn: &mut PgConnection) -> Result<HashSet<String>, String> {
    let dong = sqlx::query(SQL_GIU)
        .fetch_all(&mut *kn)
        .await
        .map_err(|_| "đọc tệp cần giữ (CSDL) hỏng".to_string())?;
    dong.iter()
        .map(|r| r.try_get::<String, _>(0).map_err(|_| "sha256 dạng lạ".to_string()))
        .collect()
}
