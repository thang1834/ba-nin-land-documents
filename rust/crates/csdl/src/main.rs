//! `banin-csdl` — chạy migration sqlx của lược đồ máy chủ trung tâm (crate `csdl`). Chưa dùng trên máy chủ thật: máy chủ vẫn cập nhật
//! lược đồ bằng `alembic upgrade head` (rust/README.md mục *CSDL: migration sqlx*).
//!
//!     banin-csdl len --db <url>     chạy các migration chưa chạy (url kiểu sqlx hay SQLAlchemy `postgresql+psycopg://…`)
//!     banin-csdl xem --db <url>     in từng migration: số, mô tả, đã chạy / chưa
//!
//! Mã thoát: 0 xong, 1 lỗi (câu ra stderr), 2 tham số sai.

use std::process::ExitCode;

use sqlx::Connection;
use sqlx::migrate::Migrate;
use sqlx::postgres::PgConnection;

const DUNG: &str = "dùng: banin-csdl len|xem --db <chuỗi kết nối>";

fn main() -> ExitCode {
    let argv: Vec<String> = std::env::args().skip(1).collect();
    let (lenh, url) = match argv.as_slice() {
        [l, d, u] if d == "--db" && (l == "len" || l == "xem") => (l.as_str(), csdl::url_sqlx(u)),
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
    if lenh == "len" {
        m.run(&mut kn).await.map_err(|e| format!("migration lỗi: {e}"))?;
    }
    // xem: không tạo bảng ghi lượt khi CSDL chưa chạy migration nào
    let co_bang: bool = sqlx::query_scalar("SELECT to_regclass($1) IS NOT NULL")
        .bind(m.table_name.as_ref())
        .fetch_one(&mut kn)
        .await
        .map_err(|e| format!("không đọc được CSDL: {e}"))?;
    let da = if co_bang {
        kn.list_applied_migrations(&m.table_name)
            .await
            .map_err(|e| format!("không đọc được bảng migration: {e}"))?
    } else {
        Vec::new()
    };
    for x in m.iter() {
        let chay = da.iter().any(|d| d.version == x.version);
        println!("{:04} {}: {}", x.version, x.description, if chay { "đã chạy" } else { "chưa chạy" });
    }
    Ok(())
}
