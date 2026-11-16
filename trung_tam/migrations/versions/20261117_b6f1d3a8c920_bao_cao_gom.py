"""Bước 5 trên máy chủ gom nhiều phiên của địa bàn trong một báo cáo ("(cả xã)" như bản trên máy): báo cáo gom không thuộc riêng phiên
nào — `bao_cao.phien_ocr_id` cho phép trống, cột mới `bao_cao.cac_phien` giữ mã các phiên đã gom (trung_tam/bo_chay.py).

Revision ID: b6f1d3a8c920
Revises: 9a4c2e7b1d53
Create Date: 2026-11-17 09:00:00

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = 'b6f1d3a8c920'
down_revision: Union[str, Sequence[str], None] = '9a4c2e7b1d53'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.alter_column('bao_cao', 'phien_ocr_id', existing_type=sa.BigInteger(), nullable=True)
    op.add_column('bao_cao', sa.Column('cac_phien', postgresql.JSONB(astext_type=sa.Text()), server_default='[]', nullable=False))


def downgrade() -> None:
    op.drop_column('bao_cao', 'cac_phien')
    op.execute('DELETE FROM bao_cao WHERE phien_ocr_id IS NULL')          # báo cáo gom không có chỗ trong cấu trúc cũ
    op.alter_column('bao_cao', 'phien_ocr_id', existing_type=sa.BigInteger(), nullable=False)
