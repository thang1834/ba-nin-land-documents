"""Hạn lưu nhật ký 24 tháng (BM-13, người dùng chốt 29/11/2026 — trung_tam/han_luu.py): đường xóa có kiểm soát duy nhất của bảng chỉ thêm
`nhat_ky` (kể cả dòng xem_giay_to).
- hàm `nhat_ky_xoa_qua_han(thu)`: thu = true chỉ đếm; thu = false đặt cờ phiên `banin.han_luu_nhat_ky` trong giao dịch của nó, xóa dòng
  nhat_ky có `luc` cũ hơn 24 tháng, bỏ cờ, trả số dòng đã xóa;
- trigger `nhat_ky_chi_them` chỉ cho DELETE khi cờ đó bật VÀ dòng cũ hơn 24 tháng (hạn viết cứng trong trigger: muốn đổi phải có migration).
  Dòng mới hơn — kể cả khi cờ bật —, UPDATE, TRUNCATE và bảng `lich_su` vẫn bị chặn như trước; CSDL thử (lich_su_dang_don) như cũ.
Chỉ thay hàm của trigger + thêm một hàm — bản cũ chạy trên cấu trúc này vẫn được.

Revision ID: 2c4f374671d6
Revises: c5e1a9d3f7b2
Create Date: 2026-11-29 20:00:00

"""
from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = '2c4f374671d6'
down_revision: Union[str, Sequence[str], None] = 'c5e1a9d3f7b2'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

CU = """CREATE OR REPLACE FUNCTION nhat_ky_chi_them() RETURNS trigger LANGUAGE plpgsql AS $$
       BEGIN
         IF lich_su_dang_don() THEN
           RETURN OLD;
         END IF;
         RAISE EXCEPTION 'Bảng % chỉ thêm — không sửa, không xóa.', TG_TABLE_NAME USING ERRCODE = 'insufficient_privilege';
       END $$"""

# IF lồng nhau: biểu thức của PL/pgSQL không chắc dừng sớm ở AND, mà OLD chưa có giá trị ở trigger TRUNCATE (theo câu lệnh)
MOI = """CREATE OR REPLACE FUNCTION nhat_ky_chi_them() RETURNS trigger LANGUAGE plpgsql AS $$
       BEGIN
         IF lich_su_dang_don() THEN
           RETURN OLD;
         END IF;
         IF TG_OP = 'DELETE' AND TG_TABLE_NAME = 'nhat_ky' THEN
           IF coalesce(lich_su_bien('han_luu_nhat_ky') = 'on', false) THEN
             IF OLD.luc < now() - interval '24 months' THEN
               RETURN OLD;
             END IF;
           END IF;
         END IF;
         RAISE EXCEPTION 'Bảng % chỉ thêm — không sửa, không xóa.', TG_TABLE_NAME USING ERRCODE = 'insufficient_privilege';
       END $$"""

XOA = """CREATE FUNCTION nhat_ky_xoa_qua_han(thu boolean DEFAULT false) RETURNS bigint LANGUAGE plpgsql AS $$
       DECLARE
         n bigint;
       BEGIN
         IF thu THEN
           SELECT count(*) INTO n FROM nhat_ky WHERE luc < now() - interval '24 months';
           RETURN n;
         END IF;
         PERFORM set_config('banin.han_luu_nhat_ky', 'on', true);
         DELETE FROM nhat_ky WHERE luc < now() - interval '24 months';
         GET DIAGNOSTICS n = ROW_COUNT;
         PERFORM set_config('banin.han_luu_nhat_ky', '', true);
         RETURN n;
       END $$"""


def upgrade() -> None:
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.execute(MOI)
    op.execute(XOA)


def downgrade() -> None:
    op.execute('DROP FUNCTION nhat_ky_xoa_qua_han(boolean)')
    op.execute(CU)
