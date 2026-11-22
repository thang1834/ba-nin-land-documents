"""Sửa thẳng CSDL (psql, script trên máy chủ — không có ngữ cảnh banin.luot) cũng lên nhật ký: mỗi giao dịch, mỗi bảng một dòng nhat_ky
`sua_thang` cùng lượt với các dòng lich_su, để trang Quản trị → Nhật ký và file Excel liệt kê được (trước chỉ có ở lich_su).

Revision ID: d7b3e9f2a5c8
Revises: c4f8a1e6d2b7
Create Date: 2026-11-23 11:00:00

"""
from typing import Sequence, Union

from alembic import op


# revision identifiers, used by Alembic.
revision: str = 'd7b3e9f2a5c8'
down_revision: Union[str, Sequence[str], None] = 'c4f8a1e6d2b7'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# hàm của bản c4f8a1e6d2b7
HAM = """CREATE OR REPLACE FUNCTION lich_su_ghi() RETURNS trigger LANGUAGE plpgsql AS $$
       DECLARE
         cot text[] := string_to_array(TG_ARGV[0], ',');
         jcot text[] := string_to_array(TG_ARGV[1], ',');
         cu jsonb := '{}'; moi jsonb := '{}'; r jsonb; v_truoc jsonb; v_sau jsonb; db bigint; po bigint; nd bigint;
       BEGIN
         IF lich_su_dang_don() OR (TG_OP = 'INSERT' AND lich_su_bien('bo_them') = '1') THEN
           RETURN NULL;
         END IF;
         IF TG_OP <> 'INSERT' THEN
           r := to_jsonb(OLD);
           cu := lich_su_phang(r, cot, jcot, TG_ARGV[2]);
         END IF;
         IF TG_OP <> 'DELETE' THEN
           r := to_jsonb(NEW);
           moi := lich_su_phang(r, cot, jcot, TG_ARGV[2]);
         END IF;
         IF TG_OP = 'UPDATE' THEN
           v_truoc := lich_su_khac(cu, moi);
           v_sau := lich_su_khac(moi, cu);
           IF v_truoc = '{}' AND v_sau = '{}' THEN
             RETURN NULL;
           END IF;
         ELSIF TG_OP = 'INSERT' THEN
           v_sau := moi;
         ELSE
           v_truoc := cu;
         END IF;
         db := (r ->> 'dia_ban_id')::bigint;
         po := (r ->> 'phien_ocr_id')::bigint;
         IF db IS NULL AND po IS NOT NULL THEN
           SELECT dia_ban_id INTO db FROM phien_ocr WHERE id = po;
         END IF;
         nd := lich_su_bien('nguoi_dung_id')::bigint;
         INSERT INTO lich_su (bang, viec, ban_ghi_id, dia_ban_id, phien_ocr_id, nhom, ma, ma_ho_so, truoc, sau,
                              nguoi_dung_id, email, thiet_bi_id, nguon, luot)
         VALUES (TG_TABLE_NAME, CASE TG_OP WHEN 'INSERT' THEN 'them' WHEN 'UPDATE' THEN 'sua' ELSE 'xoa' END, (r ->> 'id')::bigint, db, po,
                 coalesce(r ->> 'bang', r ->> 'tab'), coalesce(r ->> 'ma_dong', r ->> 'ma_to_thua', r ->> 'ma'),
                 CASE WHEN TG_TABLE_NAME = 'don_dkdd' THEN r ->> 'ma' ELSE r ->> 'ma_ho_so' END, v_truoc, v_sau,
                 nd, lich_su_bien('email'), lich_su_bien('thiet_bi_id')::bigint,
                 coalesce(lich_su_bien('nguon'), CASE WHEN nd IS NULL THEN 'khac' ELSE 'tay' END),
                 coalesce(lich_su_bien('luot'), 'x' || txid_current()));
         RETURN NULL;
       END $$"""

CUOI = """                 coalesce(lich_su_bien('luot'), 'x' || txid_current()));
"""
THEM = """         IF lich_su_bien('luot') IS NULL AND NOT EXISTS (
              SELECT 1 FROM nhat_ky WHERE luot = 'x' || txid_current() AND hanh_dong = 'sua_thang' AND sau ->> 'bang_csdl' = TG_TABLE_NAME) THEN
           INSERT INTO nhat_ky (dia_ban_id, hanh_dong, doi_tuong, sau)
           VALUES (db, 'sua_thang', 'csdl', jsonb_build_object('bang_csdl', TG_TABLE_NAME, 'role', session_user));
         END IF;
"""


def upgrade() -> None:
    op.execute(HAM.replace(CUOI, CUOI + THEM))


def downgrade() -> None:
    op.execute(HAM)
