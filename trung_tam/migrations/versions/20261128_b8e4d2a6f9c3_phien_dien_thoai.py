"""Phiên điện thoại (BM-5, trung_tam/xac_thuc.py): phiên tạo từ mã ghép cho điện thoại chỉ gọi được nhóm tuyến chụp / gửi / ký
(`chi_dien_thoai`); mã ghép mang mục đích người tạo chọn (`ma_ghep.muc_dich`: điện thoại / cài máy thợ), phiên của mã cài máy thợ chỉ
gọi được nhóm tuyến của bộ cài (`chi_cai_may_tho`). Cột thêm có mặc định: phiên / mã cũ giữ nguyên quyền; bản cũ chạy lại trên cấu trúc
này vẫn được (không đọc cột).

Revision ID: b8e4d2a6f9c3
Revises: a7d3f1c9e5b2
Create Date: 2026-11-28 20:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = 'b8e4d2a6f9c3'
down_revision: Union[str, Sequence[str], None] = 'a7d3f1c9e5b2'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('phien_dang_nhap', sa.Column('chi_dien_thoai', sa.Boolean(), server_default='false', nullable=False))
    op.add_column('phien_dang_nhap', sa.Column('chi_cai_may_tho', sa.Boolean(), server_default='false', nullable=False))
    op.add_column('ma_ghep', sa.Column('muc_dich', sa.String(length=20), server_default='dien_thoai', nullable=False))


def downgrade() -> None:
    op.drop_column('ma_ghep', 'muc_dich')
    op.drop_column('phien_dang_nhap', 'chi_cai_may_tho')
    op.drop_column('phien_dang_nhap', 'chi_dien_thoai')
