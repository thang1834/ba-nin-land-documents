"""Trang Quản trị của bản web làm được như bản trên máy ở Bộ bản đồ và nút Cất của mục Xã / phường (18/11/2026):
- `bo_ban_do.bo_luc` — Bỏ bộ là cất mềm (bộ không còn hiện, tờ giữ nguyên); ràng buộc mã duy nhất thành chỉ mục duy nhất trong các bộ
  đang dùng (bo_luc IS NULL) để tạo lại bộ cùng tên được; `bo_ban_do.sua_web_luc` — bộ thêm / sửa / đặt chính / bỏ trên bản web: lượt
  day_len không xóa / không đè (trừ khi --ghi-de-bo-ban-do);
- `to_ban_do.goc` — {nguon, xuat_luc, sha_nguon} của JSON tờ đủ: trạng thái từng file .dgn (Đã đọc / Cần đọc lại…) và tờ không rõ nguồn;
- `dia_ban.cat_luc` — Cất địa bàn: không còn trong danh sách, dữ liệu giữ nguyên.

Revision ID: b6e2d9a4c7f1
Revises: a3d8f6c2b9e4
Create Date: 2026-11-18 20:00:00

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = 'b6e2d9a4c7f1'
down_revision: Union[str, Sequence[str], None] = 'a3d8f6c2b9e4'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('dia_ban', sa.Column('cat_luc', sa.DateTime(timezone=True), nullable=True))
    op.add_column('bo_ban_do', sa.Column('bo_luc', sa.DateTime(timezone=True), nullable=True))
    op.add_column('bo_ban_do', sa.Column('sua_web_luc', sa.DateTime(timezone=True), nullable=True))
    op.drop_constraint(op.f('uq_bo_ban_do_dia_ban_id_ma'), 'bo_ban_do', type_='unique')
    op.create_index('uq_bo_ban_do_dang_dung_ma', 'bo_ban_do', ['dia_ban_id', 'ma'], unique=True, postgresql_where=sa.text('bo_luc IS NULL'))
    op.add_column('to_ban_do', sa.Column('goc', postgresql.JSONB(astext_type=sa.Text()), nullable=True))


def downgrade() -> None:
    op.drop_column('to_ban_do', 'goc')
    op.execute('DELETE FROM bo_ban_do WHERE bo_luc IS NOT NULL')        # bộ đã bỏ trùng mã với bộ đang dùng thì ràng buộc cũ không dựng được
    op.drop_index('uq_bo_ban_do_dang_dung_ma', table_name='bo_ban_do', postgresql_where=sa.text('bo_luc IS NULL'))
    op.create_unique_constraint(op.f('uq_bo_ban_do_dia_ban_id_ma'), 'bo_ban_do', ['dia_ban_id', 'ma'])
    op.drop_column('bo_ban_do', 'sua_web_luc')
    op.drop_column('bo_ban_do', 'bo_luc')
    op.drop_column('dia_ban', 'cat_luc')
