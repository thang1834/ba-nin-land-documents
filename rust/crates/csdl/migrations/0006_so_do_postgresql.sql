-- Số đo của cửa cho quản trị viên (docs/ke-hoach-cai-thien.md PC-1): như migration Alembic
-- 20261207_25a9fd3e1aa9_so_do_postgresql.py. Cửa xóa hết hàng cũ khi khởi động rồi ghi lại mỗi 60 giây.
CREATE TABLE so_do_tuyen (
    tuyen text PRIMARY KEY,
    tu_luc double precision NOT NULL,
    so_yeu_cau bigint NOT NULL DEFAULT 0,
    loi_5xx bigint NOT NULL DEFAULT 0,
    cham bigint NOT NULL DEFAULT 0,
    tong_ms double precision NOT NULL DEFAULT 0,
    lon_nhat_ms double precision NOT NULL DEFAULT 0,
    cap_nhat timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE so_do_meta (
    khoa text PRIMARY KEY,
    pid integer,
    tu_luc double precision,
    tu_choi bigint,
    cap_nhat timestamptz NOT NULL DEFAULT now()
);
