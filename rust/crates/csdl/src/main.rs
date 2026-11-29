//! `banin-csdl` — chạy migration sqlx của lược đồ máy chủ trung tâm (crate `csdl`). Chưa dùng trên máy chủ thật: máy chủ vẫn cập nhật
//! lược đồ bằng `alembic upgrade head` (rust/README.md mục *CSDL: migration sqlx*).
//!
//!     banin-csdl len --db <url>       chạy các migration chưa chạy (url kiểu sqlx hay SQLAlchemy `postgresql+psycopg://…`)
//!     banin-csdl xem --db <url>       in từng migration: số, mô tả, đã chạy / chưa
//!     banin-csdl danh-dau --db <url>  CSDL đang ở Alembic head `csdl::ALEMBIC_HEAD` (bảng đã có): ghi mọi migration vào
//!                                     `_sqlx_migrations` là đã chạy, không chạy SQL nào của chúng — bước 2 của cách chuyển
//!
//! Mã thoát: 0 xong, 1 lỗi / từ chối (câu ra stderr), 2 tham số sai.

use std::process::ExitCode;

use sqlx::migrate::{Migrate, Migrator};
use sqlx::postgres::PgConnection;
use sqlx::{Connection, Row};

const DUNG: &str = "dùng: banin-csdl len|xem|danh-dau --db <chuỗi kết nối>";

fn main() -> ExitCode {
    let argv: Vec<String> = std::env::args().skip(1).collect();
    let (lenh, url) = match argv.as_slice() {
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
        "len" => m.run(&mut kn).await.map_err(|e| format!("migration lỗi: {e}"))?,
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

/// Bước 2 của cách chuyển: CSDL thật (lược đồ do Alembic dựng) → `_sqlx_migrations` ghi đủ mọi migration là đã chạy, để từ đó
/// `banin-csdl len` chỉ chạy migration mới. Từ chối (không ghi gì) khi: không có `alembic_version`, revision khác `ALEMBIC_HEAD`
/// (Alembic chưa lên head, hay đã có revision mới mà crate chưa có migration tương ứng), `_sqlx_migrations` đã có dòng khác bộ của
/// nhị phân này. Đã ghi đủ và đúng checksum → báo đã đánh dấu, mã 0 (chạy lại được). Giữ khóa advisory của sqlx và một giao dịch.
async fn danh_dau(kn: &mut PgConnection, m: &Migrator) -> Result<(), String> {
    kn.lock().await.map_err(|e| format!("không giữ được khóa migration: {e}"))?;
    let kq = danh_dau_trong_khoa(kn, m).await;
    let _ = kn.unlock().await;
    kq
}

async fn danh_dau_trong_khoa(kn: &mut PgConnection, m: &Migrator) -> Result<(), String> {
    let doc = |e: sqlx::Error| format!("không đọc / ghi được CSDL: {e}");
    if co_bang(kn, &m.table_name).await? {
        let da = kn
            .list_applied_migrations(&m.table_name)
            .await
            .map_err(|e| format!("không đọc được bảng migration: {e}"))?;
        let khop = da.len() == m.migrations.len()
            && m.iter()
                .all(|x| da.iter().any(|d| d.version == x.version && d.checksum == x.checksum));
        if khop {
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
    if !co_bang(kn, "alembic_version").await? {
        return Err("CSDL không có bảng alembic_version (không phải lược đồ do Alembic dựng) — CSDL mới thì dùng `banin-csdl len`".into());
    }
    let rev: Vec<String> = sqlx::query("SELECT version_num FROM alembic_version")
        .fetch_all(&mut *kn)
        .await
        .map_err(doc)?
        .iter()
        .map(|r| r.get::<String, _>(0))
        .collect();
    if rev != [csdl::ALEMBIC_HEAD] {
        return Err(format!(
            "CSDL ở Alembic {} nhưng bộ migration này tương đương Alembic {} — chạy `alembic upgrade head` (hay dùng bản banin-csdl khớp) \
             rồi đánh dấu lại",
            if rev.is_empty() { "(trống)".to_string() } else { rev.join(", ") },
            csdl::ALEMBIC_HEAD
        ));
    }
    kn.ensure_migrations_table(&m.table_name)
        .await
        .map_err(|e| format!("không tạo được bảng migration: {e}"))?;
    let mut gd = kn.begin().await.map_err(doc)?;
    for x in m.iter() {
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
    println!("Đã đánh dấu {} migration (Alembic {})", m.migrations.len(), csdl::ALEMBIC_HEAD);
    Ok(())
}
