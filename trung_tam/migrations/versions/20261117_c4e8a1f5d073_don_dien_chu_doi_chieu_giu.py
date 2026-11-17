"""Trang Nhập đơn trên bản web: lưu đơn tự điền Thông tin chủ + bảng Đối chiếu chủ (trung_tam/chu_don.py). Cột mới `don_dkdd.dien_chu`
(ô Thông tin chủ đơn đã tự điền — sửa / hủy đơn thì đổi tên / trả ô về) và bảng `doi_chieu_giu` (dòng Đối chiếu chủ đã bấm Giữ nguyên).

Revision ID: c4e8a1f5d073
Revises: c7a2e4f9d1b3
Create Date: 2026-11-17 15:00:00

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = 'c4e8a1f5d073'
down_revision: Union[str, Sequence[str], None] = 'c7a2e4f9d1b3'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('don_dkdd', sa.Column('dien_chu', postgresql.JSONB(astext_type=sa.Text()), nullable=True))
    op.create_table('doi_chieu_giu',
    sa.Column('id', sa.BigInteger(), nullable=False),
    sa.Column('dia_ban_id', sa.BigInteger(), nullable=False),
    sa.Column('bam', sa.String(length=64), nullable=False),
    sa.Column('ma_to_thua', sa.String(length=80), nullable=False),
    sa.Column('nguoi_dung_id', sa.BigInteger(), nullable=True),
    sa.Column('luc', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['dia_ban_id'], ['dia_ban.id'], name=op.f('fk_doi_chieu_giu_dia_ban_id_dia_ban'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['nguoi_dung_id'], ['nguoi_dung.id'], name=op.f('fk_doi_chieu_giu_nguoi_dung_id_nguoi_dung'), ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_doi_chieu_giu')),
    sa.UniqueConstraint('dia_ban_id', 'bam', name=op.f('uq_doi_chieu_giu_dia_ban_id_bam'))
    )


def downgrade() -> None:
    op.drop_table('doi_chieu_giu')
    op.drop_column('don_dkdd', 'dien_chu')
