"""Ẩn danh theo hồ sơ (BM-13 — lệnh Xóa theo hồ sơ của quản trị viên, trung_tam/xoa_ho_so.py): đường sửa có kiểm soát của hai bảng chỉ
thêm, và lịch sử của chính lần ẩn danh không chép lại dữ liệu vừa bỏ.
- trigger `nhat_ky_chi_them` (nhat_ky, lich_su) cho UPDATE khi id dòng có trong danh sách của cờ phiên `banin.an_danh`
  (",<bảng>:<id>,…" — lệnh chọn id trước rồi mới sửa: dò sai cũng không xóa trắng cả bảng được) VÀ lần sửa chỉ đặt `truoc` / `sau` thành
  rỗng, mọi cột khác giữ nguyên (dòng còn: ai, lúc, việc, mã). Sửa khác, DELETE (ngoài đường quá 24 tháng của 2c4f374671d6), TRUNCATE vẫn
  bị chặn — cờ chỉ mở được đường XÓA nội dung, không giấu được việc đã xảy ra;
- `lich_su_ghi` VẪN ghi mọi thay đổi (cả cảnh báo `sua_thang` khi sửa thẳng CSDL); chỉ dòng có trong danh sách của cờ
  (",<bảng>:<id>,…" — các dòng đang ẩn danh) thì dòng lich_su bỏ trước / sau (còn ai, lúc, việc).
Chỉ thay hàm — bản cũ chạy trên cấu trúc này vẫn được. Hàm lịch sử sửa tại chỗ (đọc định nghĩa đang có, chèn đúng một đoạn).

Revision ID: dcb436a69fc2
Revises: 2c4f374671d6
Create Date: 2026-11-29 22:00:00

"""
from typing import Sequence, Union

from alembic import op
from sqlalchemy import text

# revision identifiers, used by Alembic.
revision: str = 'dcb436a69fc2'
down_revision: Union[str, Sequence[str], None] = '2c4f374671d6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# dòng nhat_ky / lich_su đang được ẩn danh: id có trong danh sách của cờ (",nhat_ky:12,lich_su:34,…")
CO = "strpos(coalesce(lich_su_bien('an_danh'), ''), ',' || TG_TABLE_NAME || ':' || OLD.id || ',') > 0"

XOA_QUA_HAN = """         IF TG_OP = 'DELETE' AND TG_TABLE_NAME = 'nhat_ky' THEN
           IF coalesce(lich_su_bien('han_luu_nhat_ky') = 'on', false) THEN
             IF OLD.luc < now() - interval '24 months' THEN
               RETURN OLD;
             END IF;
           END IF;
         END IF;
"""
AN_DANH = f"""         IF TG_OP = 'UPDATE' THEN
           IF {CO} THEN
             IF NEW.truoc IS NULL AND NEW.sau IS NULL AND (to_jsonb(NEW) - 'truoc' - 'sau') = (to_jsonb(OLD) - 'truoc' - 'sau') THEN
               RETURN NEW;
             END IF;
           END IF;
         END IF;
"""
NK = """CREATE OR REPLACE FUNCTION nhat_ky_chi_them() RETURNS trigger LANGUAGE plpgsql AS $$
       BEGIN
         IF lich_su_dang_don() THEN
           RETURN OLD;
         END IF;
{than}         RAISE EXCEPTION 'Bảng % chỉ thêm — không sửa, không xóa.', TG_TABLE_NAME USING ERRCODE = 'insufficient_privilege';
       END $$"""

LS_CU = """         nd := lich_su_bien('nguoi_dung_id')::bigint;
"""
LS_MOI = """         IF strpos(coalesce(lich_su_bien('an_danh'), ''), ',' || TG_TABLE_NAME || ':' || (r ->> 'id') || ',') > 0 THEN
           v_truoc := NULL;
           v_sau := NULL;
         END IF;
""" + LS_CU


def _thay(ham, cu, moi):
    kn = op.get_bind()
    dinh_nghia = kn.execute(text(f"SELECT pg_get_functiondef('{ham}'::regprocedure)")).scalar()
    assert cu in dinh_nghia, f'{ham}: không thấy đoạn cần thay — định nghĩa trong CSDL khác bản migration trước'
    op.execute(dinh_nghia.replace(cu, moi, 1))


def upgrade() -> None:
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.execute(NK.format(than=XOA_QUA_HAN + AN_DANH))
    _thay('lich_su_ghi()', LS_CU, LS_MOI)


def downgrade() -> None:
    _thay('lich_su_ghi()', LS_MOI, LS_CU)
    op.execute(NK.format(than=XOA_QUA_HAN))
