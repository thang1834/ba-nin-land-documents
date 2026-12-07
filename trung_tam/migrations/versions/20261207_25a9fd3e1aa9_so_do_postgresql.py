"""Số đo của cửa cho quản trị viên (docs/ke-hoach-cai-thien.md PC-1).

Bảng `so_do_tuyen` giữ số đo tuyệt đối của tiến trình cửa đang chạy (mỗi
`<phương thức> <mẫu tuyến>` một dòng); `so_do_meta` giữ hàng duy nhất
(khoa `chinh`) nhận ra tiến trình đó (pid + giờ khởi động + số lần hết chỗ).
Cửa xóa hết hàng cũ khi khởi động rồi ghi lại mỗi 60 giây (như bản Python
ghi tệp `TRUNG_TAM_SO_DO_TEP` — bỏ tệp từ đợt này, người dùng chốt
07/12/2026: số đo đưa xuống PostgreSQL).

Revision ID: 25a9fd3e1aa9
Revises: dcb436a69fc2
Create Date: 2026-12-07
"""

from alembic import op
import sqlalchemy as sa


revision = '25a9fd3e1aa9'
down_revision = 'dcb436a69fc2'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'so_do_tuyen',
        sa.Column('tuyen', sa.Text(), primary_key=True),
        sa.Column('tu_luc', sa.Float(), nullable=False),
        sa.Column('so_yeu_cau', sa.BigInteger(), nullable=False, server_default='0'),
        sa.Column('loi_5xx', sa.BigInteger(), nullable=False, server_default='0'),
        sa.Column('cham', sa.BigInteger(), nullable=False, server_default='0'),
        sa.Column('tong_ms', sa.Float(), nullable=False, server_default='0'),
        sa.Column('lon_nhat_ms', sa.Float(), nullable=False, server_default='0'),
        sa.Column('cap_nhat', sa.DateTime(timezone=True), nullable=False, server_default=sa.text('now()')),
    )
    op.create_table(
        'so_do_meta',
        sa.Column('khoa', sa.Text(), primary_key=True),
        sa.Column('pid', sa.Integer(), nullable=True),
        sa.Column('tu_luc', sa.Float(), nullable=True),
        sa.Column('tu_choi', sa.BigInteger(), nullable=True),
        sa.Column('cap_nhat', sa.DateTime(timezone=True), nullable=False, server_default=sa.text('now()')),
    )


def downgrade():
    op.drop_table('so_do_meta')
    op.drop_table('so_do_tuyen')
