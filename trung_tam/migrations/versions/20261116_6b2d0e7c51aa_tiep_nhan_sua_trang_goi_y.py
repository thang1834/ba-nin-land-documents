"""Phần còn lại của máy chủ 8510 lên máy chủ trung tâm: Chỉnh 4 góc trang (tn_trang.goc), máy chủ đọc mã bìa bằng RapidOCR
(tn_ho_so.ma_goi_y, ma_ung_vien, bia_rev).

Revision ID: 6b2d0e7c51aa
Revises: 423f68349ca1
Create Date: 2026-11-16 20:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '6b2d0e7c51aa'
down_revision: Union[str, Sequence[str], None] = '423f68349ca1'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('tn_ho_so', sa.Column('ma_goi_y', sa.String(length=60), nullable=True))
    op.add_column('tn_ho_so', sa.Column('ma_ung_vien', postgresql.JSONB(astext_type=sa.Text()), server_default='[]', nullable=False))
    op.add_column('tn_ho_so', sa.Column('bia_rev', sa.Integer(), server_default='0', nullable=False))
    op.add_column('tn_trang', sa.Column('goc', postgresql.JSONB(astext_type=sa.Text()), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('tn_trang', 'goc')
    op.drop_column('tn_ho_so', 'bia_rev')
    op.drop_column('tn_ho_so', 'ma_ung_vien')
    op.drop_column('tn_ho_so', 'ma_goi_y')
