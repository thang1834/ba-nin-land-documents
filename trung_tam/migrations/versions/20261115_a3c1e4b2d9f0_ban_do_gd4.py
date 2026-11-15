"""Bản đồ trên máy chủ trung tâm (GĐ4): bảng bo_ban_do, to_ban_do, phan_loai_thua, quy_chu_thua (trung_tam/mo_hinh.py, trung_tam/ban_do.py).

Revision ID: a3c1e4b2d9f0
Revises: 15b7b6145be3
Create Date: 2026-11-15 18:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = 'a3c1e4b2d9f0'
down_revision: Union[str, Sequence[str], None] = '15b7b6145be3'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table('bo_ban_do',
    sa.Column('id', sa.BigInteger(), nullable=False),
    sa.Column('dia_ban_id', sa.BigInteger(), nullable=False),
    sa.Column('ma', sa.String(length=60), nullable=False),
    sa.Column('ten', sa.String(length=200), nullable=False),
    sa.Column('mau', sa.String(length=20), nullable=False),
    sa.Column('xa_cu', sa.String(length=200), nullable=True),
    sa.Column('thu_tu', sa.Integer(), server_default='0', nullable=False),
    sa.Column('chinh', sa.Boolean(), server_default='false', nullable=False),
    sa.Column('sua_luc', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['dia_ban_id'], ['dia_ban.id'], name=op.f('fk_bo_ban_do_dia_ban_id_dia_ban'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_bo_ban_do')),
    sa.UniqueConstraint('dia_ban_id', 'ma', name=op.f('uq_bo_ban_do_dia_ban_id_ma'))
    )
    op.create_table('phan_loai_thua',
    sa.Column('id', sa.BigInteger(), nullable=False),
    sa.Column('dia_ban_id', sa.BigInteger(), nullable=False),
    sa.Column('tdp', sa.String(length=200), server_default='', nullable=False),
    sa.Column('thu_tu_tdp', sa.Integer(), server_default='0', nullable=False),
    sa.Column('phien', sa.String(length=120), server_default='', nullable=False),
    sa.Column('ma_to_thua', sa.String(length=80), nullable=False),
    sa.Column('gia_tri', postgresql.JSONB(astext_type=sa.Text()), server_default='{}', nullable=False),
    sa.ForeignKeyConstraint(['dia_ban_id'], ['dia_ban.id'], name=op.f('fk_phan_loai_thua_dia_ban_id_dia_ban'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_phan_loai_thua')),
    sa.UniqueConstraint('dia_ban_id', 'tdp', 'ma_to_thua', name=op.f('uq_phan_loai_thua_dia_ban_id_tdp_ma_to_thua'))
    )
    op.create_table('quy_chu_thua',
    sa.Column('id', sa.BigInteger(), nullable=False),
    sa.Column('dia_ban_id', sa.BigInteger(), nullable=False),
    sa.Column('ma_to_thua', sa.String(length=80), nullable=False),
    sa.Column('gia_tri', postgresql.JSONB(astext_type=sa.Text()), server_default='{}', nullable=False),
    sa.ForeignKeyConstraint(['dia_ban_id'], ['dia_ban.id'], name=op.f('fk_quy_chu_thua_dia_ban_id_dia_ban'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_quy_chu_thua')),
    sa.UniqueConstraint('dia_ban_id', 'ma_to_thua', name=op.f('uq_quy_chu_thua_dia_ban_id_ma_to_thua'))
    )
    op.create_table('to_ban_do',
    sa.Column('id', sa.BigInteger(), nullable=False),
    sa.Column('bo_id', sa.BigInteger(), nullable=False),
    sa.Column('so_to', sa.String(length=30), nullable=False),
    sa.Column('sha256', sa.String(length=64), nullable=False),
    sa.Column('noi_dung', sa.LargeBinary(), nullable=False),
    sa.Column('so_thua', sa.Integer(), server_default='0', nullable=False),
    sa.Column('sua_luc', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['bo_id'], ['bo_ban_do.id'], name=op.f('fk_to_ban_do_bo_id_bo_ban_do'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_to_ban_do')),
    sa.UniqueConstraint('bo_id', 'so_to', name=op.f('uq_to_ban_do_bo_id_so_to'))
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table('to_ban_do')
    op.drop_table('quy_chu_thua')
    op.drop_table('phan_loai_thua')
    op.drop_table('bo_ban_do')
