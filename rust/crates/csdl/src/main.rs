//! `banin-csdl` — chạy migration sqlx của lược đồ máy chủ trung tâm (crate `csdl`). Từ đợt cắt 12/12/2026 là nơi duy nhất
//! đổi cấu trúc CSDL trên máy chủ thật: `cap_nhat.sh` gọi `banin-csdl len` (không `--db` — đọc `TRUNG_TAM_DB_URL` đã nạp
//! từ `/etc/banin/trung_tam.env`).
//!
//!     banin-csdl len [--db <url>]       chạy các migration chưa chạy (url kiểu sqlx hay SQLAlchemy `postgresql+psycopg://…`)
//!     banin-csdl xem [--db <url>]       in từng migration: số, mô tả, đã chạy / chưa
//!     banin-csdl danh-dau [--db <url>]  CSDL đang ở một revision Alembic trong ánh xạ `csdl::CAC_MIGRATION`: ghi các migration
//!                                        tới đó vào `_sqlx_migrations` là đã chạy, không chạy SQL nào của chúng — bước 2 của cách chuyển
//!
//! Không có `--db` thì đọc biến môi trường `TRUNG_TAM_DB_URL` (`--db` lộ mật khẩu trong danh sách tiến trình `ps`, nên trên máy
//! chủ dùng biến môi trường; `--db` vẫn chạy để test / CI dùng).
//!
//! Mã thoát: 0 xong, 1 lỗi / từ chối (câu ra stderr), 2 tham số sai (kể cả không có `--db` lẫn `TRUNG_TAM_DB_URL`).

use std::process::ExitCode;

use sqlx::migrate::{Migrate, Migrator};
use sqlx::postgres::PgConnection;
use sqlx::{Connection, Row};

const DUNG: &str = "dùng: banin-csdl len|xem|danh-dau [--db <chuỗi kết nối>] (không có --db thì đọc TRUNG_TAM_DB_URL)";
const BIEN_MOI_TRUONG: &str = "TRUNG_TAM_DB_URL";

fn main() -> ExitCode {
    let argv: Vec<String> = std::env::args().skip(1).collect();
    let (lenh, url) = match argv.as_slice() {
        [l] if matches!(l.as_str(), "len" | "xem" | "danh-dau") => match std::env::var(BIEN_MOI_TRUONG) {
            Ok(u) if !u.is_empty() => (l.as_str(), csdl::url_sqlx(&u)),
            _ => {
                eprintln!("{DUNG}\nthiếu chuỗi kết nối: cho --db <chuỗi kết nối> hay đặt {BIEN_MOI_TRUONG}");
                return ExitCode::from(2);
            }
        },
        [l, d, u] if d == "--db" && matches!(l.as_str(), "len" | "xem" | "danh-dau") => (l.as_str(), csdl::url_sqlx(u)),
        _ => {
            eprintln!("{DUNG}");
            return ExitCode::from(2);
        }
    };
    let rt = match tokio::runtime::Builder::new_current_thread().enable_all().build() {
        Ok(rt) => rt,
        Err(e) => {
            eprintln!("✗ không dựng được runtime: {e}");
            return ExitCode::from(1);
        }
    };
    match rt.block_on(chay(lenh, &url)) {
        Ok(()) => ExitCode::SUCCESS,
        Err(e) => {
            eprintln!("✗ {e}");
            ExitCode::from(1)
        }
    }
}

async fn chay(lenh: &str, url: &str) -> Result<(), String> {
    let mut kn = PgConnection::connect(url).await.map_err(|e| format!("không nối được CSDL: {e}"))?;
    let m = csdl::migrator();
    match lenh {
        "len" => {
            chua_danh_dau(&mut kn, &m).await?;
            m.run(&mut kn).await.map_err(|e| format!("migration lỗi: {e}"))?;
        }
        "danh-dau" => danh_dau(&mut kn, &m).await?,
        _ => {}
    }
    for (so, mo_ta, chay) in trang_thai(&mut kn, &m).await? {
        println!("{so:04} {mo_ta}: {}", if chay { "đã chạy" } else { "chưa chạy" });
    }
    Ok(())
}

async fn co_bang(kn: &mut PgConnection, ten: &str) -> Result<bool, String> {
    sqlx::query_scalar("SELECT to_regclass($1) IS NOT NULL")
        .bind(ten)
        .fetch_one(kn)
        .await
        .map_err(|e| format!("không đọc được CSDL: {e}"))
}

/// (số, mô tả, đã chạy) từng migration; chưa có bảng ghi lượt thì không tạo (xem không ghi gì).
async fn trang_thai(kn: &mut PgConnection, m: &Migrator) -> Result<Vec<(i64, String, bool)>, String> {
    let da = if co_bang(kn, &m.table_name).await? {
        kn.list_applied_migrations(&m.table_name)
            .await
            .map_err(|e| format!("không đọc được bảng migration: {e}"))?
    } else {
        Vec::new()
    };
    Ok(m.iter()
        .map(|x| (x.version, x.description.to_string(), da.iter().any(|d| d.version == x.version)))
        .collect())
}

/// Dòng của bảng ghi lượt: (số, checksum, success); None: chưa có bảng.
async fn cac_dong(kn: &mut PgConnection, bang: &str) -> Result<Option<Vec<(i64, Vec<u8>, bool)>>, String> {
    if !co_bang(kn, bang).await? {
        return Ok(None);
    }
    let dong = sqlx::query(sqlx::AssertSqlSafe(format!(
        "SELECT version, checksum, success FROM {bang} ORDER BY version"
    )))
    .fetch_all(kn)
    .await
    .map_err(|e| format!("không đọc được bảng migration: {e}"))?;
    Ok(Some(dong.iter().map(|r| (r.get(0), r.get(1), r.get(2))).collect()))
}

/// `len` trên CSDL do Alembic dựng mà chưa đánh dấu (có `alembic_version`, bảng ghi lượt chưa có hay trống) → từ chối: chạy migration gốc
/// lên bảng đã có thì lỗi giữa chừng, để lại bảng ghi lượt trống.
async fn chua_danh_dau(kn: &mut PgConnection, m: &Migrator) -> Result<(), String> {
    if co_bang(kn, "alembic_version").await? && cac_dong(kn, &m.table_name).await?.is_none_or(|d| d.is_empty()) {
        return Err(
            "CSDL do Alembic dựng chưa đánh dấu (_sqlx_migrations chưa có / trống) — chạy `banin-csdl danh-dau` trước rồi mới `len`".into(),
        );
    }
    Ok(())
}

/// Bước 2 của cách chuyển: CSDL thật (lược đồ do Alembic dựng) → `_sqlx_migrations` ghi các migration tới revision CSDL đang ở là
/// đã chạy, để từ đó `banin-csdl len` chỉ chạy migration mới. Từ chối (không ghi gì) khi: không có `alembic_version`, revision không
/// có trong ánh xạ `csdl::CAC_MIGRATION` (chưa lên tới `0001_goc.sql`, hay đã có revision mới mà crate chưa có migration tương ứng),
/// `_sqlx_migrations` đã có dòng khác bộ của nhị phân này (dòng cũ giữ nguyên). Đã ghi đủ, đúng checksum, success → báo đã đánh dấu,
/// mã 0 (chạy lại được). Giữ khóa advisory của sqlx; mọi bước trong MỘT giao dịch khóa `alembic_version` ở SHARE MODE trước khi đọc —
/// `alembic upgrade head` chạy cùng lúc thì một bên chờ bên kia, không đánh dấu theo revision vừa bị đổi.
async fn danh_dau(kn: &mut PgConnection, m: &Migrator) -> Result<(), String> {
    kn.lock().await.map_err(|e| format!("không giữ được khóa migration: {e}"))?;
    let kq = danh_dau_trong_khoa(kn, m).await;
    let _ = kn.unlock().await;
    kq
}

async fn danh_dau_trong_khoa(kn: &mut PgConnection, m: &Migrator) -> Result<(), String> {
    let doc = |e: sqlx::Error| format!("không đọc / ghi được CSDL: {e}");
    let mut gd = kn.begin().await.map_err(doc)?;
    if !co_bang(&mut gd, "alembic_version").await? {
        if cac_dong(&mut gd, &m.table_name).await?.is_some_and(|d| khop(&d, m)) {
            println!("CSDL đã đánh dấu — không ghi thêm");
            return Ok(());
        }
        return Err("CSDL không có bảng alembic_version (không phải lược đồ do Alembic dựng) — CSDL mới thì dùng `banin-csdl len`".into());
    }
    sqlx::query("LOCK TABLE alembic_version IN SHARE MODE")
        .execute(&mut *gd)
        .await
        .map_err(doc)?;
    let rev: Vec<String> = sqlx::query("SELECT version_num FROM alembic_version")
        .fetch_all(&mut *gd)
        .await
        .map_err(doc)?
        .iter()
        .map(|r| r.get::<String, _>(0))
        .collect();
    let den = den_danh_dau(&rev, m)?;
    if let Some(da) = cac_dong(&mut gd, &m.table_name).await? {
        if khop(&da, m) || khop_den(&da, m, den) {
            println!("CSDL đã đánh dấu — không ghi thêm");
            return Ok(());
        }
        if !da.is_empty() {
            return Err(format!(
                "{} đã có {} dòng khác bộ migration của nhị phân này — không đánh dấu (xem bằng `banin-csdl xem`)",
                m.table_name,
                da.len()
            ));
        }
    }
    (*gd)
        .ensure_migrations_table(&m.table_name)
        .await
        .map_err(|e| format!("không tạo được bảng migration: {e}"))?;
    for x in m.iter().filter(|x| x.version <= den) {
        // cùng cột sqlx ghi khi chạy một migration; execution_time 0: không chạy SQL
        sqlx::query(sqlx::AssertSqlSafe(format!(
            "INSERT INTO {} (version, description, success, checksum, execution_time) VALUES ($1, $2, TRUE, $3, 0)",
            m.table_name
        )))
        .bind(x.version)
        .bind(x.description.as_ref())
        .bind(x.checksum.as_ref())
        .execute(&mut *gd)
        .await
        .map_err(doc)?;
    }
    gd.commit().await.map_err(doc)?;
    println!("Đã đánh dấu {den} migration (Alembic {})", rev[0]);
    Ok(())
}

/// Số migration đánh dấu tới revision CSDL đang ở: revision trong ánh xạ thì số đó (`ALEMBIC_HEAD` thì đủ bộ); ngoài ánh xạ
/// (không đúng một revision, hay revision không có trong `CAC_MIGRATION`) thì từ chối cùng kiểu câu cũ.
fn den_danh_dau(rev: &[String], m: &Migrator) -> Result<i64, String> {
    if rev.len() == 1 {
        if rev[0] == csdl::ALEMBIC_HEAD {
            return Ok(m.migrations.len() as i64);
        }
        if let Some(so) = csdl::revision_to_so(&rev[0]) {
            return Ok(so);
        }
    }
    Err(format!(
        "CSDL ở Alembic {} nhưng bộ migration này tương đương Alembic {} — dùng bản banin-csdl khớp với CSDL rồi đánh dấu lại",
        if rev.is_empty() { "(trống)".to_string() } else { rev.join(", ") },
        csdl::ALEMBIC_HEAD
    ))
}

/// Bảng ghi lượt có đúng bộ migration của nhị phân: đủ số, cùng checksum, cùng chạy xong (`success`).
fn khop(da: &[(i64, Vec<u8>, bool)], m: &Migrator) -> bool {
    da.len() == m.migrations.len()
        && m.iter().all(|x| {
            da.iter()
                .any(|(so, ck, xong)| *so == x.version && ck.as_slice() == x.checksum.as_ref() && *xong)
        })
}

/// Bảng ghi lượt có đúng các migration đầu tới `den`: đủ số, cùng checksum, cùng chạy xong (`success`).
fn khop_den(da: &[(i64, Vec<u8>, bool)], m: &Migrator, den: i64) -> bool {
    da.len() == den as usize
        && m.iter().take_while(|x| x.version <= den).all(|x| {
            da.iter()
                .any(|(so, ck, xong)| *so == x.version && ck.as_slice() == x.checksum.as_ref() && *xong)
        })
}
