"""Trang Quản trị trên bản web: bảng `tinh` — bản ghi riêng của tỉnh / thành phố (tên có dấu + chữ cấp), như data/<mã>/tinh.json trên
máy. Cần cho tỉnh thêm trước khi có xã và cho cấp của tỉnh khi chưa xã nào khai Địa chỉ 2 cấp (trung_tam/routers/quan_tri_dia_ban.py).

Revision ID: 9a4c2e7b1d53
Revises: 5c1e9b7a3d20
Create Date: 2026-11-16 23:30:00

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision: str = '9a4c2e7b1d53'
down_revision: Union[str, Sequence[str], None] = '5c1e9b7a3d20'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table('tinh',
                    sa.Column('ma', sa.String(length=60), nullable=False),
                    sa.Column('ten', sa.String(length=200), nullable=False),
                    sa.Column('cap', sa.String(length=20), server_default='', nullable=False),
                    sa.Column('sua_luc', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
                    sa.PrimaryKeyConstraint('ma', name=op.f('pk_tinh')))


def downgrade() -> None:
    op.drop_table('tinh')
