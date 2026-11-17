"""Nhật ký chạy trực tiếp từ máy thợ: cột `viec.nhat_ky_truc_tiep` (JSONB {tong, dong}) — máy thợ gửi dần các dòng nhật ký của script
trong lúc chạy (POST /api/v1/tho/viec/{id}/nhat-ky, kiêm gia hạn), máy chủ giữ phần đuôi có trần; trang web xem bằng
GET /api/v1/viec/{id}/nhat-ky-truc-tiep.

Revision ID: d2b7f4a9c6e1
Revises: c4e8a1f5d073
Create Date: 2026-11-17 18:00:00

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = 'd2b7f4a9c6e1'
down_revision: Union[str, Sequence[str], None] = 'c4e8a1f5d073'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('viec', sa.Column('nhat_ky_truc_tiep', postgresql.JSONB(astext_type=sa.Text()), nullable=True))


def downgrade() -> None:
    op.drop_column('viec', 'nhat_ky_truc_tiep')
