-- 0009 = thêm trạng thái đơn 'đất đấu thầu' (14/12/2026, khớp sheet TDP): nới CHECK của 0008, không sửa 0008 đã chạy.
-- Bản cũ không ghi giá trị mới nên vẫn chạy trên cấu trúc mới; deploy cần build lại banin-csdl trên máy chủ như mọi migration mới.
SET LOCAL lock_timeout = '5s';

ALTER TABLE quy_chu_sua DROP CONSTRAINT quy_chu_sua_trang_thai_don_ck;
ALTER TABLE quy_chu_sua ADD CONSTRAINT quy_chu_sua_trang_thai_don_ck CHECK ( -- # cho-phep-bo: CHECK chỉ nới thêm một giá trị, bản cũ không ghi 'đất đấu thầu' nên không vỡ
    (gia_tri ->> 'Trạng thái đơn') IS NULL
    OR (gia_tri ->> 'Trạng thái đơn') IN ('', 'đã thu đơn', 'đã thu hồi', 'đã scan gcn', 'đã kiểm, chưa ký', 'bán', 'đất đấu thầu')
);
