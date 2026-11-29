"""Khóa máy thợ theo việc (BM-6, 29/11/2026 — trung_tam/may_tho.py, routers/tho.py, xac_thuc.py):
- bảng `viec_tep`: sha256 các tệp của gói vùng tạm máy chủ phát cho một việc — khóa máy thợ chỉ tải được tệp của việc nó đang giữ;
- khóa máy thợ hạn xac_thuc.HAN_KHOA_THO (90 ngày) tính từ lần dùng cuối thay cho 10 năm: khóa đang còn hạn dài bị rút về 90 ngày kể từ
  lúc nâng — máy thợ đang chạy tự gia hạn ở yêu cầu kế (vài giây), máy thợ đang tắt còn 90 ngày để bật lại trước khi phải cấp khóa mới.
Bản cũ chạy lại trên cấu trúc này vẫn được (không đọc bảng mới); downgrade trả hạn khóa thợ còn hiệu lực về 10 năm từ lúc cấp (bản cũ
không gia hạn khóa thợ — để nguyên 90 ngày thì máy thợ bị khóa ngoài sau 90 ngày).
Khóa ngoại sang `viec` lấy khóa SHARE ROW EXCLUSIVE trên `viec` (chặn nhận / gia hạn / báo xong việc): chờ khóa tối đa 5 giây (lock_timeout
— quá thì lượt nâng lỗi, lui_ban tự lùi, đưa lại lúc vắng), không treo hàng đợi trên máy chủ thật.

Revision ID: 784e302166f0
Revises: c5e1a9d3f7b2
Create Date: 2026-11-29 20:00:00

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = '784e302166f0'
down_revision: Union[str, Sequence[str], None] = 'c5e1a9d3f7b2'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

PHIEN_THO = """FROM thiet_bi t
                WHERE t.id = p.thiet_bi_id AND t.loai = 'tho' AND NOT p.chi_cai_may_tho
                  AND p.ket_thuc_luc IS NULL AND p.het_han_luc > now()"""


def upgrade() -> None:
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.create_table('viec_tep',
    sa.Column('viec_id', sa.BigInteger(), nullable=False),
    sa.Column('sha256', sa.String(length=64), nullable=False),
    sa.ForeignKeyConstraint(['viec_id'], ['viec.id'], name=op.f('fk_viec_tep_viec_id_viec'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('viec_id', 'sha256', name=op.f('pk_viec_tep'))
    )
    op.execute(f"UPDATE phien_dang_nhap p SET het_han_luc = least(p.het_han_luc, now() + interval '90 days') {PHIEN_THO}")


def downgrade() -> None:
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.execute(f"UPDATE phien_dang_nhap p SET het_han_luc = greatest(p.het_han_luc, p.tao_luc + interval '3650 days') {PHIEN_THO}")
    op.drop_table('viec_tep')
