//! Kết nối PostgreSQL. Truy vấn viết bằng `sqlx::query` (không macro): CI không có CSDL và mô hình bảng do Alembic giữ, nên kiểm bằng bộ so
//! với bản Python chạy thật (tests/may_chu_trung_tam/test_cua_rust.py) thay cho kiểm lúc biên dịch.

use std::ops::{Deref, DerefMut};
use std::time::Duration;

use serde::Serialize;
use serde_json::value::RawValue;
use sqlx::pool::PoolConnection;
use sqlx::postgres::{PgPool, PgPoolOptions, PgRow};
use sqlx::types::Json;
use sqlx::{PgConnection, Postgres, Row, Transaction};

use crate::HAN_TUYEN;
use crate::cau_hinh::{CauHinh, ket_noi_csdl};
use crate::loi_api::{Kq, Loi};

/// Chờ một kết nối rảnh tối đa; quá thì nhường Python.
const HAN_KET_NOI: Duration = Duration::from_secs(2);
const TUOI_KET_NOI: Duration = Duration::from_secs(600);

/// Lấy một kết nối khỏi bể; quá hạn vì hết chỗ thì đếm vào số đo (PC-1: `tu_choi`) rồi trả lỗi như cũ.
pub async fn lay(be: &PgPool, so_do: &crate::so_do::SoDo) -> Kq<PoolConnection<Postgres>> {
    match be.acquire().await {
        Ok(kn) => Ok(kn),
        Err(e) => {
            if matches!(e, sqlx::Error::PoolTimedOut) {
                so_do.tang_tu_choi();
            }
            Err(Loi::Csdl(e))
        }
    }
}

/// Mở một giao dịch; quá hạn vì hết chỗ thì đếm vào số đo (PC-1: `tu_choi`) rồi trả lỗi như cũ.
pub async fn bat_dau(be: &PgPool, so_do: &crate::so_do::SoDo) -> Kq<Transaction<'static, Postgres>> {
    match be.begin().await {
        Ok(gd) => Ok(gd),
        Err(e) => {
            if matches!(e, sqlx::Error::PoolTimedOut) {
                so_do.tang_tu_choi();
            }
            Err(Loi::Csdl(e))
        }
    }
}

/// Bể kết nối: nối khi có yêu cầu đầu tiên, CSDL chưa lên thì cửa vẫn chạy (yêu cầu về Python).
pub fn be(ch: &CauHinh) -> Result<PgPool, String> {
    let mui_gio = ch.mui_gio.clone();
    Ok(PgPoolOptions::new()
        .max_connections(ch.so_ket_noi)
        .acquire_timeout(HAN_KET_NOI)
        .max_lifetime(TUOI_KET_NOI)
        .test_before_acquire(true) // như pool_pre_ping của bản Python
        .after_connect(move |kn, _| {
            let mui_gio = mui_gio.clone();
            Box::pin(async move {
                // sqlx ép phiên về UTC; bản Python (psycopg) giữ múi giờ phiên mặc định của CSDL: ALTER DATABASE … SET timezone
                // nếu có (pg_db_role_setting), không thì log_timezone của cụm (initdb đặt cùng TimeZone). Chỉ đọc log_timezone
                // thì lệch khi CSDL ghim múi riêng khác cụm (Kiểm tổng #737: cụm CI UTC, CSDL thử Asia/Ho_Chi_Minh).
                // statement_timeout = hạn tuyến: câu cửa đã bỏ (nhường Python) không chạy tiếp trong PostgreSQL — tránh tải gấp đôi và giữ khóa
                // dòng trong lúc Python làm lại. Lệnh ghi của cửa không câu nào cần lâu hơn.
                sqlx::query(
                    "SELECT set_config('TimeZone', coalesce($1, (SELECT split_part(x, '=', 2) FROM pg_db_role_setting s JOIN pg_database d ON d.oid = s.setdatabase, unnest(s.setconfig) x WHERE d.datname = current_database() AND s.setrole = 0 AND x ILIKE 'timezone=%' LIMIT 1), current_setting('log_timezone')), false),
                            set_config('statement_timeout', $2, false)",
                )
                .bind(mui_gio)
                .bind(format!("{}ms", HAN_TUYEN.as_millis()))
                .execute(kn)
                .await?;
                Ok(())
            })
        })
        .connect_lazy_with(ket_noi_csdl(&ch.db_url)?.application_name("banin-may-chu")))
}

/// Biểu thức SQL: thời điểm dạng chữ như `datetime.isoformat()` của Python (psycopg trả giờ theo múi giờ phiên); đọc bằng [`gio`].
#[macro_export]
macro_rules! sql_gio {
    ($cot:literal) => {
        concat!("to_char(", $cot, ", 'YYYY-MM-DD\"T\"HH24:MI:SS.USTZH:TZM')")
    };
}

/// Biểu thức SQL: thời điểm theo giờ Việt Nam không kèm múi; `$mau` là mẫu `to_char`.
#[macro_export]
macro_rules! sql_gio_vn {
    ($cot:literal, $mau:literal) => {
        concat!("to_char(", $cot, " AT TIME ZONE interval '7 hours', '", $mau, "')")
    };
    ($cot:literal) => {
        $crate::sql_gio_vn!($cot, "YYYY-MM-DD\"T\"HH24:MI:SS")
    };
}

/// isoformat bỏ phần giây lẻ khi bằng 0.
fn bo_giay_le(s: String) -> String {
    if s.get(19..26) == Some(".000000") {
        format!("{}{}", &s[..19], &s[26..])
    } else {
        s
    }
}

/// csdl.thoat_like: thoát ký tự đại diện của LIKE / ILIKE trong chữ người dùng gõ, dùng kèm `ESCAPE '\\'` (#1031).
pub fn thoat_like(chu: &str) -> String {
    chu.replace('\\', "\\\\").replace('%', "\\%").replace('_', "\\_")
}

pub fn gio(r: &PgRow, cot: &str) -> Kq<String> {
    Ok(bo_giay_le(r.try_get::<String, _>(cot)?))
}

pub fn gio_hay_trong(r: &PgRow, cot: &str) -> Kq<Option<String>> {
    Ok(r.try_get::<Option<String>, _>(cot)?.map(bo_giay_le))
}

/// Cột JSONB chép nguyên văn vào trả lời (không phải đọc rồi viết lại). NULL của SQL thành null.
pub fn json(r: &PgRow, cot: &str) -> Kq<Option<Box<RawValue>>> {
    let v = r.try_get::<Option<Json<Box<RawValue>>>, _>(cot)?.map(|j| j.0);
    match v {
        Some(v) if co_chu_sa(v.get()) => Err(Loi::Nhuong("JSONB có khóa _sa…")),
        v => Ok(v),
    }
}

/// FastAPI (jsonable_encoder, sqlalchemy_safe) bỏ mọi khóa dict bắt đầu bằng `_sa` ở mọi tầng của trả lời; bản Rust không bỏ, nên JSONB có
/// chữ đó (khóa — hay giá trị, thừa cũng không sao) thì nhường Python.
pub fn co_chu_sa(json: &str) -> bool {
    json.contains("\"_sa")
}

/// Khóa dict bản Rust tự dựng từ dữ liệu (mã dòng, mã bộ…): `_sa…` thì Python bỏ khỏi trả lời → nhường.
pub fn khoa_py(k: &str) -> Kq<&str> {
    if k.starts_with("_sa") {
        Err(Loi::Nhuong("khóa _sa… FastAPI bỏ"))
    } else {
        Ok(k)
    }
}

/// Kết nối của một yêu cầu: thường, hoặc đang trong giao dịch (khi phải ghi lần dùng cuối / gia hạn phiên). Giao dịch chỉ được ghi ở
/// [`KetNoi::tra`] — tuyến trả lỗi thì hủy hết, như csdl.phien_csdl của bản Python.
pub enum KetNoi {
    Thuong(PoolConnection<Postgres>),
    GiaoDich(Transaction<'static, Postgres>),
}

impl KetNoi {
    pub async fn tra<T: Serialize>(self, than: &T) -> Kq<Vec<u8>> {
        let than = serde_json::to_vec(than).map_err(|_| Loi::Nhuong("không viết được JSON"))?;
        if let KetNoi::GiaoDich(gd) = self {
            gd.commit().await?;
        }
        Ok(than)
    }
}

impl Deref for KetNoi {
    type Target = PgConnection;
    fn deref(&self) -> &PgConnection {
        match self {
            KetNoi::Thuong(k) => k,
            KetNoi::GiaoDich(g) => g,
        }
    }
}

impl DerefMut for KetNoi {
    fn deref_mut(&mut self) -> &mut PgConnection {
        match self {
            KetNoi::Thuong(k) => k,
            KetNoi::GiaoDich(g) => g,
        }
    }
}

#[cfg(test)]
mod test {
    use super::{bo_giay_le, co_chu_sa, khoa_py, thoat_like};

    #[test]
    fn khoa_fastapi_bo() {
        assert!(co_chu_sa(r#"{"a": {"_sau": 1}}"#) && co_chu_sa(r#"["_sach"]"#));
        assert!(!co_chu_sa(r#"{"_s": 1, "x_sa": "_Sa"}"#));
        assert!(khoa_py("_sa#1").is_err() && khoa_py("m#_sa").is_ok());
    }

    #[test]
    fn thoat_ky_tu_dai_dien_like() {
        assert_eq!(thoat_like(r"a%b_c\d"), r"a\%b\_c\\d");
        assert_eq!(thoat_like("bac_ninh"), r"bac\_ninh");
        assert_eq!(thoat_like("Nguyễn"), "Nguyễn");
    }

    #[test]
    fn gio_nhu_isoformat() {
        assert_eq!(bo_giay_le("2026-11-23T08:09:10.000000+07:00".into()), "2026-11-23T08:09:10+07:00");
        assert_eq!(
            bo_giay_le("2026-11-23T08:09:10.120000-03:30".into()),
            "2026-11-23T08:09:10.120000-03:30"
        );
    }
}
