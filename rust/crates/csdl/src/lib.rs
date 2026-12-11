//! Lược đồ CSDL của máy chủ trung tâm bằng migration sqlx — phần nền của việc thay Alembic (`trung_tam/migrations`), chưa dùng trên
//! máy chủ thật (cách cài / cập nhật vẫn `alembic upgrade head`; kế hoạch chuyển: rust/README.md mục *CSDL: migration sqlx*).
//!
//! - `migrations/0001_goc.sql`: lược đồ của Alembic `c5e1a9d3f7b2` (`pg_dump --schema-only`, sinh một lần bằng `sinh_goc.py`);
//!   `0002`–`0007` viết tay theo các revision sau đó (`784e302166f0`, `d2f6b8a4c1e9`, `2c4f374671d6`, `dcb436a69fc2`,
//!   `8a88e8244fb0`, `25a9fd3e1aa9`).
//! - Thêm migration: file `migrations/<NNNN>_<mo_ta>.sql` (số liền sau, chữ thường không dấu) + một dòng ở [`CAC_MIGRATION`]; đã chạy
//!   trên máy chủ thì không sửa file (sqlx kiểm checksum). Thời gian chạy song song với Alembic: mỗi revision Alembic mới có đúng một
//!   migration sqlx cho cùng lược đồ, đổi [`ALEMBIC_HEAD`] — `tests/may_chu_trung_tam/test_sqlx_migrate.py` so hai bên.
//! - Bảng ghi lượt: `_sqlx_migrations` (mặc định của sqlx); khóa advisory của sqlx giữ khi chạy (hai máy chủ cùng chạy thì lần lượt).

use std::borrow::Cow;

use sqlx::SqlSafeStr;
use sqlx::migrate::{Migration, MigrationType, Migrator};

/// Revision Alembic có cùng lược đồ với toàn bộ [`CAC_MIGRATION`].
pub const ALEMBIC_HEAD: &str = "25a9fd3e1aa9";

/// (số, mô tả, SQL) theo thứ tự chạy; số = tiền tố tên file.
pub const CAC_MIGRATION: &[(i64, &str, &str)] = &[
    (1, "goc", include_str!("../migrations/0001_goc.sql")),
    (2, "khoa_tho_theo_viec", include_str!("../migrations/0002_khoa_tho_theo_viec.sql")),
    (
        3,
        "tn_lich_su_bo_cot_nhieu",
        include_str!("../migrations/0003_tn_lich_su_bo_cot_nhieu.sql"),
    ),
    (4, "han_luu_nhat_ky", include_str!("../migrations/0004_han_luu_nhat_ky.sql")),
    (5, "an_danh_ho_so", include_str!("../migrations/0005_an_danh_ho_so.sql")),
    (
        6,
        "vbdlis_cau_hinh_dia_ban",
        include_str!("../migrations/0006_vbdlis_cau_hinh_dia_ban.sql"),
    ),
    (7, "so_do_postgresql", include_str!("../migrations/0007_so_do_postgresql.sql")),
];

/// Bộ migration (nhúng trong nhị phân, không đọc thư mục lúc chạy).
pub fn migrator() -> Migrator {
    let cac: Vec<Migration> = CAC_MIGRATION
        .iter()
        .map(|(so, mo_ta, sql)| Migration::new(*so, Cow::Borrowed(*mo_ta), MigrationType::Simple, sql.into_sql_str(), false))
        .collect();
    Migrator {
        migrations: Cow::Owned(cac),
        ..Migrator::DEFAULT
    }
}

/// Chuỗi kết nối kiểu SQLAlchemy của trung_tam (`postgresql+psycopg://…`) → chuỗi sqlx nhận (`postgresql://…`).
pub fn url_sqlx(url: &str) -> String {
    match url.split_once("://") {
        Some((dau, sau)) if dau.starts_with("postgresql+") => format!("postgresql://{sau}"),
        _ => url.to_string(),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn moi_file_mot_dong_dung_thu_tu() {
        let d = std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("migrations");
        let mut ten: Vec<String> = std::fs::read_dir(&d)
            .map(|r| r.flatten().map(|x| x.file_name().to_string_lossy().into_owned()).collect())
            .unwrap_or_default();
        ten.sort();
        let mong: Vec<String> = CAC_MIGRATION.iter().map(|(so, mo_ta, _)| format!("{so:04}_{mo_ta}.sql")).collect();
        assert_eq!(ten, mong);
        for (i, (so, _, sql)) in CAC_MIGRATION.iter().enumerate() {
            assert_eq!(*so, i as i64 + 1);
            let f = d.join(format!("{so:04}_{}.sql", CAC_MIGRATION[i].1));
            assert_eq!(std::fs::read_to_string(f).ok().as_deref(), Some(*sql));
            // CRLF (checkout Windows không theo .gitattributes) → checksum khác bản dựng Linux: CSDL đã chạy báo lệch
            assert!(!sql.contains('\r'), "migration {so} có CRLF");
        }
        assert_eq!(migrator().migrations.len(), CAC_MIGRATION.len());
    }

    #[test]
    fn doi_url_sqlalchemy() {
        assert_eq!(
            url_sqlx("postgresql+psycopg://a:b@127.0.0.1:5432/x"),
            "postgresql://a:b@127.0.0.1:5432/x"
        );
        assert_eq!(url_sqlx("postgres://a@h/x"), "postgres://a@h/x");
    }
}
