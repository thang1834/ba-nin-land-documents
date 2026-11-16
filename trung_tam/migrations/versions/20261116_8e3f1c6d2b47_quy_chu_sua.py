"""Quy chủ sửa trên máy chủ trung tâm: bảng quy_chu_sua — một dòng mỗi thửa, có phien_ban (trang Bản đồ, Nơi làm = Máy chủ trung tâm;
day_len không đụng tới bảng này).

Revision ID: 8e3f1c6d2b47
Revises: 7d3a9c5e1f42
Create Date: 2026-11-16 10:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '8e3f1c6d2b47'
down_revision: Union[str, Sequence[str], None] = '7d3a9c5e1f42'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table('quy_chu_sua',
    sa.Column('id', sa.BigInteger(), nullable=False),
    sa.Column('dia_ban_id', sa.BigInteger(), nullable=False),
    sa.Column('ma_to_thua', sa.String(length=80), nullable=False),
    sa.Column('gia_tri', postgresql.JSONB(astext_type=sa.Text()), server_default='{}', nullable=False),
    sa.Column('nguoi_dung_id', sa.BigInteger(), nullable=True),
    sa.Column('phien_ban', sa.Integer(), server_default='1', nullable=False),
    sa.Column('tao_luc', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('sua_luc', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['dia_ban_id'], ['dia_ban.id'], name=op.f('fk_quy_chu_sua_dia_ban_id_dia_ban'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['nguoi_dung_id'], ['nguoi_dung.id'], name=op.f('fk_quy_chu_sua_nguoi_dung_id_nguoi_dung'), ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_quy_chu_sua')),
    sa.UniqueConstraint('dia_ban_id', 'ma_to_thua', name=op.f('uq_quy_chu_sua_dia_ban_id_ma_to_thua'))
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table('quy_chu_sua')
