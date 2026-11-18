"""Trang Nhập đơn, cột Theo ngày có cả hồ sơ phiên đơn ĐKĐĐ: cột `phien_ocr.vao_phien` — {mã hồ sơ: {luc, ro}} lúc hồ sơ vào phiên trên
máy quản trị (day_len tính từ giờ tạo thư mục hồ sơ, ui/core/don_phien_ddk.py), vì kho trên máy chủ không còn giờ đó.

Revision ID: a3d8f6c2b9e4
Revises: e7a1c5d9b3f2
Create Date: 2026-11-18 12:00:00

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = 'a3d8f6c2b9e4'
down_revision: Union[str, Sequence[str], None] = 'e7a1c5d9b3f2'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('phien_ocr', sa.Column('vao_phien', postgresql.JSONB(astext_type=sa.Text()), nullable=True))


def downgrade() -> None:
    op.drop_column('phien_ocr', 'vao_phien')
