-- Bộ đếm lượt so của cửa Rust theo ngày (KT-1, #1073): chế độ `so` trước đây chỉ ghi nhật ký khi LỆCH,
-- lượt so khớp không được đếm ở đâu bền vững (`so_do_tuyen` đếm yêu cầu nhưng cửa xóa hết khi khởi động)
-- nên điều kiện KT-1 (≥ 20 lượt so trải ≥ 3 ngày, 0 lệch, 0 lỗi 5xx) không chứng minh được.
-- Mỗi (tuyến, ngày giờ Việt Nam, nguồn) một hàng, cửa cộng dồn sau mỗi lần so có kết luận:
-- nguon = 'kiem_soat' khi yêu cầu mang header X-Banin-KT1: so-co-kiem-soat (scripts/kt1_so.py --tao-luot,
-- chỉ chạy khi Walter chốt), còn lại 'that' (lượt thật — riêng suc-khoe gồm cả health-check của Caddy,
-- scripts/kt1_so.py chỉ tính hàng 'kiem_soat' cho tuyến đó). Không xóa khi cửa khởi động lại.
CREATE TABLE kt1_so_ngay (
    tuyen text NOT NULL,
    ngay date NOT NULL,
    nguon text NOT NULL,
    so_khop bigint NOT NULL DEFAULT 0,
    so_lech bigint NOT NULL DEFAULT 0,
    so_5xx bigint NOT NULL DEFAULT 0,
    cap_nhat timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT pk_kt1_so_ngay PRIMARY KEY (tuyen, ngay, nguon),
    CONSTRAINT ck_kt1_so_ngay_nguon_hop_le CHECK (nguon IN ('that', 'kiem_soat'))
);
