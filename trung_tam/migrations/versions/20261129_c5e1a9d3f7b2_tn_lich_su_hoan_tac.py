"""Hoàn tác và lịch sử thao tác ở trang Tiếp nhận (CN-11, 29/11/2026 — trung_tam/tiep_nhan_hoan_tac.py):
- bảng `tn_lich_su`: mỗi lần một trang (`tn_trang`) được thêm / sửa / xóa, mỗi lần hồ sơ (`tn_ho_so`) được sửa là một dòng giữ NGUYÊN hàng
  trước / sau (to_jsonb, bỏ `chuyen`, `ma_ung_vien`), cùng mã lượt (`banin.luot` — trung_tam/lich_su.py) với dòng nhat_ky của thao tác.
  TRIGGER của CSDL ghi, nên mọi đường sửa (bản Python, cửa Rust, việc nền) đều có; hoàn tác đọc bảng này để trả hồ sơ về trước lượt;
- lần sửa hồ sơ chỉ đổi phien_ban / sua_luc / bia_rev / mã gợi ý (máy chủ đọc bìa) thì không ghi;
- chỉ mục nhat_ky (doi_tuong, doi_tuong_id): khung Lịch sử đọc các thao tác của một hồ sơ.
Chỉ thêm bảng, hàm, trigger, chỉ mục — bản cũ chạy trên cấu trúc này vẫn được (không đọc bảng mới).
Lúc nâng cửa Rust vẫn ghi CSDL (cap_nhat.sh chỉ dừng banin-api / banin-tho) và cả lượt nâng là một giao dịch: chờ khóa tối đa 5 giây
(lock_timeout — quá thì lượt nâng lỗi, lui_ban tự lùi, đưa lại lúc vắng); tạo trigger (khóa SHARE ROW EXCLUSIVE trên tn_ho_so /
tn_trang) TRƯỚC, dựng chỉ mục nhat_ky (khóa SHARE tới hết giao dịch) SAU CÙNG — giao dịch đang sửa hồ sơ rồi ghi nhat_ky không kẹt chéo.

Revision ID: c5e1a9d3f7b2
Revises: b8e4d2a6f9c3
Create Date: 2026-11-29 12:00:00

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = 'c5e1a9d3f7b2'
down_revision: Union[str, Sequence[str], None] = 'b8e4d2a6f9c3'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

HAM = """CREATE FUNCTION tn_lich_su_ghi() RETURNS trigger LANGUAGE plpgsql AS $$
       DECLARE
         cu jsonb; moi jsonb; r jsonb;
       BEGIN
         IF TG_OP <> 'INSERT' THEN
           cu := to_jsonb(OLD) - 'chuyen' - 'ma_ung_vien';
         END IF;
         IF TG_OP <> 'DELETE' THEN
           moi := to_jsonb(NEW) - 'chuyen' - 'ma_ung_vien';
         END IF;
         IF TG_OP = 'UPDATE' AND cu - 'phien_ban' - 'sua_luc' - 'bia_rev' - 'ma_goi_y' = moi - 'phien_ban' - 'sua_luc' - 'bia_rev' - 'ma_goi_y' THEN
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
    op.create_table(
        'tn_lich_su',
        sa.Column('id', sa.BigInteger(), nullable=False),
        sa.Column('luc', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('luot', sa.String(60), nullable=False),
        sa.Column('ho_so_id', sa.BigInteger(), nullable=False),
        sa.Column('bang', sa.String(20), nullable=False),
        sa.Column('viec', sa.String(10), nullable=False),
        sa.Column('ban_ghi_id', sa.BigInteger(), nullable=False),
        sa.Column('truoc', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column('sau', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_tn_lich_su')))
    op.create_index(op.f('ix_tn_lich_su_ho_so_id_luot'), 'tn_lich_su', ['ho_so_id', 'luot'])
    op.execute(HAM)
    op.execute('CREATE TRIGGER tn_ho_so_lich_su AFTER UPDATE ON tn_ho_so FOR EACH ROW EXECUTE FUNCTION tn_lich_su_ghi()')
    op.execute('CREATE TRIGGER tn_trang_lich_su AFTER INSERT OR UPDATE OR DELETE ON tn_trang FOR EACH ROW EXECUTE FUNCTION tn_lich_su_ghi()')
    op.create_index(op.f('ix_nhat_ky_doi_tuong_doi_tuong_id'), 'nhat_ky', ['doi_tuong', 'doi_tuong_id'])


def downgrade() -> None:
    op.execute('DROP TRIGGER tn_trang_lich_su ON tn_trang')
    op.execute('DROP TRIGGER tn_ho_so_lich_su ON tn_ho_so')
    op.execute('DROP FUNCTION tn_lich_su_ghi()')
    op.drop_index(op.f('ix_nhat_ky_doi_tuong_doi_tuong_id'), table_name='nhat_ky')
    op.drop_index(op.f('ix_tn_lich_su_ho_so_id_luot'), table_name='tn_lich_su')
    op.drop_table('tn_lich_su')
