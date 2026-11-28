"""Phiên web đổi chuỗi định kỳ (BM-8 bước một, trung_tam/xac_thuc.py): băm chuỗi trước lần đổi cuối (`bam_cu`, còn dùng được một
lúc ngắn — yêu cầu đang bay, thẻ khác chưa đọc chuỗi mới) và lúc đổi (`xoay_luc`). Hai cột thêm, có thể trống: bản cũ chạy lại trên cấu
trúc này vẫn được (không đọc hai cột).

Revision ID: f3a9c2e7b5d1
Revises: e9c4a7d1f5b3
Create Date: 2026-11-28 12:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = 'f3a9c2e7b5d1'
down_revision: Union[str, Sequence[str], None] = 'e9c4a7d1f5b3'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('phien_dang_nhap', sa.Column('bam_cu', sa.String(length=64), nullable=True))
    op.add_column('phien_dang_nhap', sa.Column('xoay_luc', sa.DateTime(timezone=True), nullable=True))
    op.create_index(op.f('ix_phien_dang_nhap_bam_cu'), 'phien_dang_nhap', ['bam_cu'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_phien_dang_nhap_bam_cu'), table_name='phien_dang_nhap')
    op.drop_column('phien_dang_nhap', 'xoay_luc')
    op.drop_column('phien_dang_nhap', 'bam_cu')
