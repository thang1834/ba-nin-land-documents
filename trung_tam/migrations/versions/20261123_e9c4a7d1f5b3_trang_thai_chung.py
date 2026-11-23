"""Trạng thái trước đây giữ trong bộ nhớ tiến trình API xuống CSDL, để hai tiến trình (Python + cửa Rust) chạy cùng lúc dùng chung:
dang_lam, tripod, ve_tai, gop_ket_qua_so, sheet_nho, phan_loai_da_mo. Bảng UNLOGGED: mất được khi PostgreSQL chết đột ngột.

Revision ID: e9c4a7d1f5b3
Revises: d7b3e9f2a5c8
Create Date: 2026-11-23 15:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = 'e9c4a7d1f5b3'
down_revision: Union[str, Sequence[str], None] = 'd7b3e9f2a5c8'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

JSONB = postgresql.JSONB(astext_type=sa.Text())
BANG = ('dang_lam', 'tripod', 've_tai', 'gop_ket_qua_so', 'sheet_nho', 'phan_loai_da_mo')


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table('dang_lam',
    sa.Column('dia_ban_id', sa.BigInteger(), autoincrement=False, nullable=False),
    sa.Column('nguoi_dung_id', sa.BigInteger(), autoincrement=False, nullable=False),
    sa.Column('tab', sa.String(length=64), nullable=False),
    sa.Column('ten', sa.Text(), nullable=False),
    sa.Column('phien_ocr_id', sa.BigInteger(), nullable=False),
    sa.Column('phien', sa.Text(), nullable=False),
    sa.Column('bang', sa.Text(), nullable=False),
    sa.Column('ma_ho_so', sa.Text(), nullable=False),
    sa.Column('ma_dong', sa.Text(), nullable=False),
    sa.Column('luc', sa.DateTime(timezone=True), nullable=False),
    sa.PrimaryKeyConstraint('dia_ban_id', 'nguoi_dung_id', 'tab', name=op.f('pk_dang_lam')),
    prefixes=['UNLOGGED'])
    op.create_table('tripod',
    sa.Column('dia_ban_id', sa.BigInteger(), autoincrement=False, nullable=False),
    sa.Column('nguoi_dung_id', sa.BigInteger(), autoincrement=False, nullable=False),
    sa.Column('thiet_bi_id', sa.BigInteger(), nullable=True),
    sa.Column('ten', sa.Text(), nullable=False),
    sa.Column('thong_so', JSONB, nullable=False),
    sa.Column('lan_cuoi', sa.DateTime(timezone=True), nullable=False),
    sa.Column('lenh_id', sa.String(length=32), nullable=True),
    sa.Column('lenh_thiet_bi_id', sa.BigInteger(), nullable=True),
    sa.Column('lenh', JSONB, nullable=True),
    sa.Column('lenh_luc', sa.DateTime(timezone=True), nullable=True),
    sa.Column('lenh_giao', sa.Boolean(), server_default='false', nullable=False),
    sa.Column('lenh_xong', sa.Boolean(), server_default='false', nullable=False),
    sa.Column('lenh_ket_qua', JSONB, nullable=True),
    sa.Column('lenh_loi', sa.Text(), server_default='', nullable=False),
    sa.PrimaryKeyConstraint('dia_ban_id', 'nguoi_dung_id', name=op.f('pk_tripod')),
    prefixes=['UNLOGGED'])
    op.create_table('ve_tai',
    sa.Column('bam', sa.String(length=64), nullable=False),
    sa.Column('loai', sa.String(length=20), nullable=False),
    sa.Column('du_lieu', JSONB, nullable=False),
    sa.Column('het_han_luc', sa.DateTime(timezone=True), nullable=False),
    sa.PrimaryKeyConstraint('bam', name=op.f('pk_ve_tai')),
    prefixes=['UNLOGGED'])
    op.create_table('gop_ket_qua_so',
    sa.Column('token', sa.String(length=40), nullable=False),
    sa.Column('kq', JSONB, nullable=False),
    sa.Column('tao_luc', sa.DateTime(timezone=True), nullable=False),
    sa.PrimaryKeyConstraint('token', name=op.f('pk_gop_ket_qua_so')),
    prefixes=['UNLOGGED'])
    op.create_table('sheet_nho',
    sa.Column('khoa', sa.String(length=40), nullable=False),
    sa.Column('dia_ban_id', sa.BigInteger(), autoincrement=False, nullable=False),
    sa.Column('id_sheet', sa.Text(), nullable=False),
    sa.Column('dau', sa.Text(), nullable=True),
    sa.Column('luc', sa.DateTime(timezone=True), nullable=False),
    sa.PrimaryKeyConstraint('khoa', 'dia_ban_id', name=op.f('pk_sheet_nho')),
    prefixes=['UNLOGGED'])
    op.create_table('phan_loai_da_mo',
    sa.Column('dia_ban_id', sa.BigInteger(), autoincrement=False, nullable=False),
    sa.Column('phien', sa.Text(), nullable=False),
    sa.Column('luc', sa.DateTime(timezone=True), nullable=False),
    sa.PrimaryKeyConstraint('dia_ban_id', 'phien', name=op.f('pk_phan_loai_da_mo')),
    prefixes=['UNLOGGED'])


def downgrade() -> None:
    """Downgrade schema."""
    for bang in reversed(BANG):
        op.drop_table(bang)
