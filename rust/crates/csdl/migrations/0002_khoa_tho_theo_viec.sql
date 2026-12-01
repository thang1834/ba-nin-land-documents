-- 0002 = Alembic 784e302166f0 (20261129_784e302166f0_khoa_tho_theo_viec.py): bảng viec_tep (sha256 tệp của gói vùng tạm theo việc), rút hạn khóa máy thợ về 90 ngày.
-- Viết tay theo upgrade() của revision; tests/may_chu_trung_tam/test_sqlx_migrate.py so lược đồ với Alembic head.
SET LOCAL lock_timeout = '5s';

CREATE TABLE viec_tep (
    viec_id BIGINT NOT NULL,
    sha256 VARCHAR(64) NOT NULL,
    CONSTRAINT pk_viec_tep PRIMARY KEY (viec_id, sha256),
    CONSTRAINT fk_viec_tep_viec_id_viec FOREIGN KEY (viec_id) REFERENCES viec (id) ON DELETE CASCADE
);

UPDATE phien_dang_nhap p SET het_han_luc = least(p.het_han_luc, now() + interval '90 days') FROM thiet_bi t
                WHERE t.id = p.thiet_bi_id AND t.loai = 'tho' AND NOT p.chi_cai_may_tho
                  AND p.ket_thuc_luc IS NULL AND p.het_han_luc > now();
