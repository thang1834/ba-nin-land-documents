"""Trang Tiến độ của bản web, tab Theo thời gian: bảng `tien_do_moc` — mốc chụp hàng ngày của một địa bàn (số rà soát, sổ theo dõi, hồ sơ
đã OCR, thửa đã quy chủ), như data/<địa bàn>/tien_do/moc_<ngày>.json của giao diện trên máy (trung_tam/routers/tien_do.py).

Revision ID: c7a2e4f9d1b3
Revises: b6f1d3a8c920
Create Date: 2026-11-17 14:00:00

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = 'c7a2e4f9d1b3'
down_revision: Union[str, Sequence[str], None] = 'b6f1d3a8c920'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table('tien_do_moc',
                    sa.Column('id', sa.BigInteger(), nullable=False),
                    sa.Column('dia_ban_id', sa.BigInteger(), nullable=False),
                    sa.Column('ngay', sa.Date(), nullable=False),
                    sa.Column('du_lieu', postgresql.JSONB(astext_type=sa.Text()), server_default='{}', nullable=False),
                    sa.Column('sua_luc', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
                    sa.ForeignKeyConstraint(['dia_ban_id'], ['dia_ban.id'], name=op.f('fk_tien_do_moc_dia_ban_id_dia_ban'), ondelete='CASCADE'),
                    sa.PrimaryKeyConstraint('id', name=op.f('pk_tien_do_moc')),
                    sa.UniqueConstraint('dia_ban_id', 'ngay', name=op.f('uq_tien_do_moc_dia_ban_id_ngay')))


def downgrade() -> None:
    op.drop_table('tien_do_moc')
