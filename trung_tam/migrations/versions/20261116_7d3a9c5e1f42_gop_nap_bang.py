"""Bảng rà soát trả về đã nạp để gộp (gop_nap_bang): lần nạp của màn hình Gộp giữ trong CSDL thay cho bộ nhớ tiến trình API — máy chủ
khởi động lại giữa chừng không bắt người dùng chọn lại các file (trung_tam/routers/ra_soat_chia_gop.py).

Revision ID: 7d3a9c5e1f42
Revises: 5c0d7e2a91b4
Create Date: 2026-11-16 09:40:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '7d3a9c5e1f42'
down_revision: Union[str, Sequence[str], None] = '5c0d7e2a91b4'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table('gop_nap_bang',
    sa.Column('id', sa.BigInteger(), nullable=False),
    sa.Column('token', sa.String(length=40), nullable=False),
    sa.Column('nguoi_dung_id', sa.BigInteger(), nullable=False),
    sa.Column('phien_ocr_id', sa.BigInteger(), nullable=False),
    sa.Column('bang', sa.String(length=200), nullable=False),
    sa.Column('thu_tu', sa.Integer(), nullable=False),
    sa.Column('ten_tep', sa.String(length=300), nullable=False),
    sa.Column('thong_tin', postgresql.JSONB(astext_type=sa.Text()), server_default='{}', nullable=False),
    sa.Column('dong', postgresql.JSONB(astext_type=sa.Text()), server_default='[]', nullable=False),
    sa.Column('tao_luc', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['nguoi_dung_id'], ['nguoi_dung.id'], name=op.f('fk_gop_nap_bang_nguoi_dung_id_nguoi_dung'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['phien_ocr_id'], ['phien_ocr.id'], name=op.f('fk_gop_nap_bang_phien_ocr_id_phien_ocr'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_gop_nap_bang'))
    )
    op.create_index(op.f('ix_gop_nap_bang_token_thu_tu'), 'gop_nap_bang', ['token', 'thu_tu'], unique=False)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f('ix_gop_nap_bang_token_thu_tu'), table_name='gop_nap_bang')
    op.drop_table('gop_nap_bang')
