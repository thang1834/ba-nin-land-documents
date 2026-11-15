"""Bốn việc của máy chủ 8510 lên máy chủ trung tâm: Dùng GT của hồ sơ khác (tn_ho_so.gt_chep_tu), đơn đang mở trên app máy tính nhận
CCCD + chữ ký từ điện thoại (bảng don_mo), chữ ký điện thoại gửi chờ ghép vào đơn đã lưu chưa ký (don_dkdd.chu_ky_cho_*).

Revision ID: 423f68349ca1
Revises: 9451d3cf27bf
Create Date: 2026-11-16 01:02:37.985003

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '423f68349ca1'
down_revision: Union[str, Sequence[str], None] = '9451d3cf27bf'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table('don_mo',
    sa.Column('id', sa.BigInteger(), nullable=False),
    sa.Column('dia_ban_id', sa.BigInteger(), nullable=False),
    sa.Column('nguoi_dung_id', sa.BigInteger(), nullable=False),
    sa.Column('thiet_bi_id', sa.BigInteger(), nullable=True),
    sa.Column('mo_luc', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('dong_luc', sa.DateTime(timezone=True), nullable=True),
    sa.Column('anh', postgresql.JSONB(astext_type=sa.Text()), server_default='{}', nullable=False),
    sa.Column('ket_qua', postgresql.JSONB(astext_type=sa.Text()), server_default='{}', nullable=False),
    sa.Column('phien_ban', sa.Integer(), server_default='1', nullable=False),
    sa.Column('tao_luc', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('sua_luc', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['dia_ban_id'], ['dia_ban.id'], name=op.f('fk_don_mo_dia_ban_id_dia_ban'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['nguoi_dung_id'], ['nguoi_dung.id'], name=op.f('fk_don_mo_nguoi_dung_id_nguoi_dung'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['thiet_bi_id'], ['thiet_bi.id'], name=op.f('fk_don_mo_thiet_bi_id_thiet_bi'), ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_don_mo'))
    )
    op.create_index(op.f('ix_don_mo_dia_ban_id_nguoi_dung_id_mo_luc'), 'don_mo', ['dia_ban_id', 'nguoi_dung_id', 'mo_luc'], unique=False)
    op.add_column('don_dkdd', sa.Column('chu_ky_cho_tep_id', sa.BigInteger(), nullable=True))
    op.add_column('don_dkdd', sa.Column('chu_ky_cho_luc', sa.DateTime(timezone=True), nullable=True))
    op.add_column('don_dkdd', sa.Column('chu_ky_cho_boi', sa.String(length=200), server_default='', nullable=False))
    op.create_foreign_key(op.f('fk_don_dkdd_chu_ky_cho_tep_id_tep'), 'don_dkdd', 'tep', ['chu_ky_cho_tep_id'], ['id'], ondelete='RESTRICT')
    op.add_column('tn_ho_so', sa.Column('gt_chep_tu', sa.BigInteger(), nullable=True))
    op.create_foreign_key(op.f('fk_tn_ho_so_gt_chep_tu_tn_ho_so'), 'tn_ho_so', 'tn_ho_so', ['gt_chep_tu'], ['id'], ondelete='SET NULL')


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint(op.f('fk_tn_ho_so_gt_chep_tu_tn_ho_so'), 'tn_ho_so', type_='foreignkey')
    op.drop_column('tn_ho_so', 'gt_chep_tu')
    op.drop_constraint(op.f('fk_don_dkdd_chu_ky_cho_tep_id_tep'), 'don_dkdd', type_='foreignkey')
    op.drop_column('don_dkdd', 'chu_ky_cho_boi')
    op.drop_column('don_dkdd', 'chu_ky_cho_luc')
    op.drop_column('don_dkdd', 'chu_ky_cho_tep_id')
    op.drop_index(op.f('ix_don_mo_dia_ban_id_nguoi_dung_id_mo_luc'), table_name='don_mo')
    op.drop_table('don_mo')
