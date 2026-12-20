//! Lược đồ CSDL của máy chủ trung tâm bằng migration sqlx — từ đợt cắt 12/12/2026 là nơi duy nhất đổi cấu trúc CSDL trên máy
//! chủ thật (`banin-csdl len`, `cap_nhat.sh` đếm file migration trong gói deploy rồi so `ban_csdl` dạng `sqlx-NNNN`).
//!
//! - `migrations/0001_goc.sql`: lược đồ của Alembic `c5e1a9d3f7b2` (`pg_dump --schema-only`, sinh một lần bằng `sinh_goc.py`);
//!   `0002`–`0007` viết tay theo các revision sau đó (`784e302166f0`, `d2f6b8a4c1e9`, `2c4f374671d6`, `dcb436a69fc2`,
//!   `8a88e8244fb0`, `25a9fd3e1aa9`) — mỗi migration ghi revision tương ứng ở [`CAC_MIGRATION`], để `danh-dau` nhận cả CSDL
//!   đang ở revision giữa chừng (chỉ đánh dấu tới đó). `0008` (trạng thái đơn, 13/12/2026) không có revision Alembic
//!   (Alembic đã bỏ): revision của nó là `""`, [`revision_to_so`] bỏ qua.
//! - Thêm migration: file `migrations/<NNNN>_<mo_ta>.sql` (số liền sau, chữ thường không dấu) + một dòng ở [`CAC_MIGRATION`];
//!   đã chạy trên máy chủ thì không sửa file (sqlx kiểm checksum). Không còn viết revision Alembic kèm theo; [`ALEMBIC_HEAD`]
//!   chỉ còn là mốc lịch sử = revision của migration cuối có revision Alembic (`25a9fd3e1aa9`, tức `0007`).
//! - Bảng ghi lượt: `_sqlx_migrations` (mặc định của sqlx); khóa advisory của sqlx giữ khi chạy (hai máy chủ cùng chạy thì lần lượt).

use std::borrow::Cow;

use sqlx::SqlSafeStr;
use sqlx::migrate::{Migration, MigrationType, Migrator};

/// Revision Alembic có cùng lược đồ với toàn bộ [`CAC_MIGRATION`] — mốc lịch sử, không còn là đích của `danh-dau`
/// (CSDL ở revision giữa chừng vẫn đánh dấu được, xem [`revision_to_so`]).
pub const ALEMBIC_HEAD: &str = "25a9fd3e1aa9";

/// (số, mô tả, revision Alembic có cùng lược đồ, SQL) theo thứ tự chạy; số = tiền tố tên file.
pub const CAC_MIGRATION: &[(i64, &str, &str, &str)] = &[
    (1, "goc", "c5e1a9d3f7b2", include_str!("../migrations/0001_goc.sql")),
    (
        2,
        "khoa_tho_theo_viec",
        "784e302166f0",
        include_str!("../migrations/0002_khoa_tho_theo_viec.sql"),
    ),
    (
        3,
        "tn_lich_su_bo_cot_nhieu",
        "d2f6b8a4c1e9",
        include_str!("../migrations/0003_tn_lich_su_bo_cot_nhieu.sql"),
    ),
    (
        4,
        "han_luu_nhat_ky",
        "2c4f374671d6",
        include_str!("../migrations/0004_han_luu_nhat_ky.sql"),
    ),
    (
        5,
        "an_danh_ho_so",
        "dcb436a69fc2",
        include_str!("../migrations/0005_an_danh_ho_so.sql"),
    ),
    (
        6,
        "vbdlis_cau_hinh_dia_ban",
        "8a88e8244fb0",
        include_str!("../migrations/0006_vbdlis_cau_hinh_dia_ban.sql"),
    ),
    (
        7,
        "so_do_postgresql",
        "25a9fd3e1aa9",
        include_str!("../migrations/0007_so_do_postgresql.sql"),
    ),
    (8, "trang_thai_don", "", include_str!("../migrations/0008_trang_thai_don.sql")),
    (
        9,
        "trang_thai_don_dat_dau_thau",
        "",
        include_str!("../migrations/0009_trang_thai_don_dat_dau_thau.sql"),
    ),
    (10, "kt1_so_ngay", "", include_str!("../migrations/0010_kt1_so_ngay.sql")),
    (
        11,
        "vbdlis_tien_do",
        "",
        include_str!("../migrations/0011_vbdlis_tien_do.sql"),
    ),
];

/// Revision Alembic → số migration có cùng lược đồ; `None` khi revision không có trong ánh xạ (vd. revision mới hơn
/// bộ migration của nhị phân này, hay revision trước `0001_goc.sql`). Revision rỗng (migration không có revision Alembic,
/// từ `0008`) không ánh xạ.
pub fn revision_to_so(rev: &str) -> Option<i64> {
    if rev.is_empty() {
        return None;
    }
    CAC_MIGRATION.iter().find(|(_, _, r, _)| *r == rev).map(|(so, _, _, _)| *so)
}

/// Bộ migration (nhúng trong nhị phân, không đọc thư mục lúc chạy).
pub fn migrator() -> Migrator {
    let cac: Vec<Migration> = CAC_MIGRATION
        .iter()
        .map(|(so, mo_ta, _, sql)| Migration::new(*so, Cow::Borrowed(*mo_ta), MigrationType::Simple, sql.into_sql_str(), false))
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
        let mong: Vec<String> = CAC_MIGRATION
            .iter()
            .map(|(so, mo_ta, _, _)| format!("{so:04}_{mo_ta}.sql"))
            .collect();
        assert_eq!(ten, mong);
        for (i, (so, _, _, sql)) in CAC_MIGRATION.iter().enumerate() {
            assert_eq!(*so, i as i64 + 1);
            let f = d.join(format!("{so:04}_{}.sql", CAC_MIGRATION[i].1));
            assert_eq!(std::fs::read_to_string(f).ok().as_deref(), Some(*sql));
            // CRLF (checkout Windows không theo .gitattributes) → checksum khác bản dựng Linux: CSDL đã chạy báo lệch
            assert!(!sql.contains('\r'), "migration {so} có CRLF");
        }
        assert_eq!(migrator().migrations.len(), CAC_MIGRATION.len());
    }

    #[test]
    fn anh_xa_revision() {
        assert_eq!(
            CAC_MIGRATION.iter().map(|(_, _, r, _)| *r).collect::<Vec<_>>(),
            [
                "c5e1a9d3f7b2",
                "784e302166f0",
                "d2f6b8a4c1e9",
                "2c4f374671d6",
                "dcb436a69fc2",
                "8a88e8244fb0",
                "25a9fd3e1aa9",
                "", // 0008 không có revision Alembic
                "", // 0009 không có revision Alembic
                "", // 0010 không có revision Alembic
                ""  // 0011 không có revision Alembic
            ]
        );
        for (so, _, rev, _) in CAC_MIGRATION {
            if rev.is_empty() {
                continue;
            }
            assert_eq!(revision_to_so(rev), Some(*so));
        }
        assert_eq!(revision_to_so(ALEMBIC_HEAD), Some(7)); // revision của 0007; 0008 không có revision Alembic
        assert_eq!(revision_to_so("45cae9d17be0"), None); // revision gốc Alembic, trước 0001_goc.sql
        assert_eq!(revision_to_so("000000000000"), None);
        assert_eq!(revision_to_so(""), None);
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
