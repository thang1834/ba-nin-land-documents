"""Giới hạn tần suất hai tuyến đăng nhập (trung_tam/bao_mat.py) xuống CSDL — trước đếm trong bộ nhớ tiến trình API: hai tiến trình
(Python + cửa Rust, hay hai bản Python) thì giới hạn rộng gấp đôi. Bảng UNLOGGED như các trạng thái chung của e9c4a7d1f5b3: PostgreSQL
chết đột ngột thì trống (đếm lại), như máy chủ khởi động lại trước kia. Bảng mới: bản cũ chạy lại trên cấu trúc này vẫn được.

Revision ID: a7d3f1c9e5b2
Revises: f3a9c2e7b5d1
Create Date: 2026-11-28 20:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = 'a7d3f1c9e5b2'
down_revision: Union[str, Sequence[str], None] = 'f3a9c2e7b5d1'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table('gioi_han_dang_nhap',
    sa.Column('tuyen', sa.Text(), nullable=False),
    sa.Column('ip', sa.Text(), nullable=False),
    sa.Column('lan', postgresql.ARRAY(sa.DateTime(timezone=True)), server_default='{}', nullable=False),
    sa.Column('luc', sa.DateTime(timezone=True), nullable=False),
    sa.PrimaryKeyConstraint('tuyen', 'ip', name=op.f('pk_gioi_han_dang_nhap')),
    prefixes=['UNLOGGED'])
    op.create_index(op.f('ix_gioi_han_dang_nhap_luc'), 'gioi_han_dang_nhap', ['luc'], unique=False)    # lượt dọn (bao_mat.don)


def downgrade() -> None:
    op.drop_index(op.f('ix_gioi_han_dang_nhap_luc'), table_name='gioi_han_dang_nhap')
    op.drop_table('gioi_han_dang_nhap')
