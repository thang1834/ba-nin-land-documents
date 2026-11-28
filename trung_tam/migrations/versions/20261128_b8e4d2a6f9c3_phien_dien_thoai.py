"""Phiên điện thoại (BM-5, trung_tam/xac_thuc.py): phiên tạo từ mã ghép cho điện thoại chỉ gọi được nhóm tuyến chụp / gửi / ký
(`chi_dien_thoai`); mã ghép mang mục đích người tạo chọn (`ma_ghep.muc_dich`: điện thoại / cài máy thợ), phiên của mã cài máy thợ chỉ
gọi được nhóm tuyến của bộ cài (`chi_cai_may_tho`). Cột thêm có mặc định; phiên mã ghép cũ còn hiệu lực được
gán cờ điện thoại (hạn ≤ 72 giờ). Bản cũ chạy lại trên cấu trúc này vẫn được (không đọc cột).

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
    # Phiên mã ghép cấp TRƯỚC bản này (còn hiệu lực) cũng thành phiên điện thoại, hạn không quá 72 giờ nữa — không để điện thoại đã ghép giữ
    # quyền đầy đủ tới 30 ngày. Nhận ra bằng mã đã dùng: dang_nhap_ma_ghep ghi ma_ghep.dung_luc = now() và thiet_bi_id trong CÙNG giao
    # dịch tạo phiên (tao_luc mặc định now()), nên hai mốc bằng nhau đúng từng micro giây.
    op.execute("""UPDATE phien_dang_nhap p
                     SET chi_dien_thoai = true, het_han_luc = least(p.het_han_luc, now() + interval '72 hours')
                    FROM ma_ghep m
                   WHERE m.thiet_bi_id = p.thiet_bi_id AND m.dung_luc = p.tao_luc
                     AND p.ket_thuc_luc IS NULL AND p.het_han_luc > now()""")


def downgrade() -> None:
    op.drop_column('ma_ghep', 'muc_dich')
    op.drop_column('phien_dang_nhap', 'chi_cai_may_tho')
    op.drop_column('phien_dang_nhap', 'chi_dien_thoai')
