-- 0008 = trạng thái đơn trên bản đồ (D1–D6, 13/12/2026): ba cột mới trong quy_chu_sua.gia_tri, không thêm bảng/cột.
-- Chỉ ràng buộc giá trị cho phép (chuỗi rỗng = chưa đánh dấu); 'Ghi chú đơn' là chữ tự do, không ràng buộc.
-- Không có revision Alembic kèm theo (Alembic đã bỏ ở #1004): revision của migration này là '' trong CAC_MIGRATION.
SET LOCAL lock_timeout = '5s';

ALTER TABLE quy_chu_sua ADD CONSTRAINT quy_chu_sua_trang_thai_don_ck CHECK ( -- # cho-phep-bo: CHECK chỉ chặn giá trị mới của hai khóa 'Trạng thái đơn'/'In lại' mà bản cũ không bao giờ ghi (bản cũ không viết hai khóa này, giá trị NULL/vắng đều qua) nên bản cũ vẫn chạy trên cấu trúc mới
    (gia_tri ->> 'Trạng thái đơn') IS NULL
    OR (gia_tri ->> 'Trạng thái đơn') IN ('', 'đã thu đơn', 'đã thu hồi', 'đã scan gcn', 'đã kiểm, chưa ký', 'bán')
);
ALTER TABLE quy_chu_sua ADD CONSTRAINT quy_chu_sua_in_lai_ck CHECK ( -- # cho-phep-bo: như trên, 'In lại' cũng là khóa mới chỉ bản mới ghi
    (gia_tri ->> 'In lại') IS NULL OR (gia_tri ->> 'In lại') IN ('', 'đã in', 'chưa in')
);
