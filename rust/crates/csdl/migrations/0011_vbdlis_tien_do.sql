-- Tiến độ VBDLIS theo TB (Giai đoạn 4 phần server, 20/12/2026 — docs/ke-hoach-tich-hop-vbdlis.md mục Giai đoạn 4):
-- mỗi (địa bàn, đợt, số TB) một hàng, chỉ số TB / số biên nhận / trạng thái / giờ từng bước.
-- KHÔNG cột tên, CCCD, địa chỉ hay chữ tự do: dữ liệu cá nhân ở lại máy thợ / chrome.storage.local.
-- Tuyến Python POST/GET /api/v1/dia-ban/{id}/vbdlis/tien-do ghi/đọc bảng này; chưa có tuyến Rust.
CREATE TABLE vbdlis_tien_do (
    dia_ban_id bigint NOT NULL,
    dot varchar(64) NOT NULL,
    tb varchar(12) NOT NULL,
    so_bien_nhan varchar(64),
    trang_thai varchar(10) NOT NULL DEFAULT 'chua',
    gio_tiep_nhan timestamptz,
    gio_nhap_don timestamptz,
    gio_chuyen_ld timestamptz,
    gio_tra timestamptz,
    cap_nhat_luc timestamptz NOT NULL,
    nguon varchar(20) NOT NULL DEFAULT 'extension',
    CONSTRAINT pk_vbdlis_tien_do PRIMARY KEY (dia_ban_id, dot, tb),
    CONSTRAINT fk_vbdlis_tien_do_dia_ban_id_dia_ban FOREIGN KEY (dia_ban_id) REFERENCES dia_ban(id) ON DELETE CASCADE,
    CONSTRAINT ck_vbdlis_tien_do_trang_thai_hop_le CHECK (trang_thai IN ('chua', 'tn', 'xong', 'hoan')),
    CONSTRAINT ck_vbdlis_tien_do_nguon_hop_le CHECK (nguon IN ('extension'))
);
CREATE INDEX ix_vbdlis_tien_do_dia_ban_id_dot_trang_thai ON vbdlis_tien_do (dia_ban_id, dot, trang_thai);
