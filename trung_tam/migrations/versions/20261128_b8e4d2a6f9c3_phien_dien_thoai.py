"""Phiên điện thoại (BM-5, trung_tam/xac_thuc.py): phiên tạo từ mã ghép cho điện thoại chỉ gọi được nhóm tuyến chụp / gửi / ký
(`chi_dien_thoai`). Cột thêm có mặc định false: phiên cũ giữ nguyên quyền; bản cũ chạy lại trên cấu trúc này vẫn được (không đọc cột).

Revision ID: b8e4d2a6f9c3
Revises: f3a9c2e7b5d1
Create Date: 2026-11-28 20:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = 'b8e4d2a6f9c3'
down_revision: Union[str, Sequence[str], None] = 'f3a9c2e7b5d1'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('phien_dang_nhap', sa.Column('chi_dien_thoai', sa.Boolean(), server_default='false', nullable=False))


def downgrade() -> None:
    op.drop_column('phien_dang_nhap', 'chi_dien_thoai')
