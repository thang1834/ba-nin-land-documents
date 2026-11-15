"""Việc hẹn giờ: viec.khong_truoc — việc đang chờ chưa tới giờ này thì chưa giao cho máy làm việc (ghi sổ theo dõi nền của trang Rà
soát: gom các lần lưu trong một phút thành một lượt ghi — trung_tam/so_nen.py).

Revision ID: 5c0d7e2a91b4
Revises: 423f68349ca1
Create Date: 2026-11-16 06:40:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = '5c0d7e2a91b4'
down_revision: Union[str, Sequence[str], None] = '423f68349ca1'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('viec', sa.Column('khong_truoc', sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('viec', 'khong_truoc')
