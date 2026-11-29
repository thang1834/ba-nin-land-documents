"""Lịch sử hoàn tác Tiếp nhận (bảng tn_lich_su, migration c5e1a9d3f7b2): hàng trước / sau KHÔNG chép các cột chỉ đổi theo lần ghi —
phien_ban, sua_luc, bia_rev, ma_goi_y (cùng các cột trigger đã bỏ qua khi so) — nên một thao tác để lại đúng một dòng như nhau dù bản
Python tăng phien_ban cùng lệnh UPDATE với ô đổi còn cửa Rust tăng ở lệnh riêng (test_cua_rust_tiep_nhan so từng dòng mọi bảng; main
đỏ sau #903: "tn_lich_su: 90 / 70 dòng"). Hoàn tác không đặt lại các cột đó (COT_HO_SO của tiep_nhan_hoan_tac). Chỉ thay thân hàm
trigger — bảng, trigger, dòng đã ghi giữ nguyên.

Revision ID: d2f6b8a4c1e9
Revises: c5e1a9d3f7b2
Create Date: 2026-11-29 16:00:00

"""
from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = 'd2f6b8a4c1e9'
down_revision: Union[str, Sequence[str], None] = 'c5e1a9d3f7b2'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

HAM = """CREATE OR REPLACE FUNCTION tn_lich_su_ghi() RETURNS trigger LANGUAGE plpgsql AS $$
       DECLARE
         cu jsonb; moi jsonb; r jsonb;
       BEGIN
         IF TG_OP <> 'INSERT' THEN
           cu := to_jsonb(OLD) - 'chuyen' - 'ma_ung_vien' - 'phien_ban' - 'sua_luc' - 'bia_rev' - 'ma_goi_y';
         END IF;
         IF TG_OP <> 'DELETE' THEN
           moi := to_jsonb(NEW) - 'chuyen' - 'ma_ung_vien' - 'phien_ban' - 'sua_luc' - 'bia_rev' - 'ma_goi_y';
         END IF;
         IF TG_OP = 'UPDATE' AND cu = moi THEN
           RETURN NULL;
         END IF;
         r := coalesce(moi, cu);
         INSERT INTO tn_lich_su (luot, ho_so_id, bang, viec, ban_ghi_id, truoc, sau)
         VALUES (coalesce(lich_su_bien('luot'), 'x' || txid_current()),
                 (CASE WHEN TG_TABLE_NAME = 'tn_ho_so' THEN r ->> 'id' ELSE r ->> 'ho_so_id' END)::bigint, TG_TABLE_NAME,
                 CASE TG_OP WHEN 'INSERT' THEN 'them' WHEN 'UPDATE' THEN 'sua' ELSE 'xoa' END, (r ->> 'id')::bigint, cu, moi);
         RETURN NULL;
       END $$"""


def upgrade() -> None:
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.execute(HAM)


# thân hàm của c5e1a9d3f7b2 (chép các cột đó, bỏ qua lần sửa chỉ đổi chúng)
HAM_CU = (HAM.replace(" - 'phien_ban' - 'sua_luc' - 'bia_rev' - 'ma_goi_y';", ';')
          .replace("IF TG_OP = 'UPDATE' AND cu = moi THEN",
                   "IF TG_OP = 'UPDATE' AND cu - 'phien_ban' - 'sua_luc' - 'bia_rev' - 'ma_goi_y' = moi - 'phien_ban' - 'sua_luc' - 'bia_rev' - 'ma_goi_y' THEN"))


def downgrade() -> None:
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.execute(HAM_CU)
