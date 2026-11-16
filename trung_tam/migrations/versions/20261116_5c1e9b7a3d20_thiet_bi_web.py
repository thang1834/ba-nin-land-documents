"""Bản web (GĐ9-1): loại thiết bị `web` — trình duyệt đăng nhập ở /lam-viec/ (trung_tam/mo_hinh.py LOAI_THIET_BI, docs/ban-web.md).

Revision ID: 5c1e9b7a3d20
Revises: 8e3f1c6d2b47
Create Date: 2026-11-16 18:00:00

"""
from typing import Sequence, Union

from alembic import op


# revision identifiers, used by Alembic.
revision: str = '5c1e9b7a3d20'
down_revision: Union[str, Sequence[str], None] = '8e3f1c6d2b47'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.drop_constraint(op.f('ck_thiet_bi_loai_hop_le'), 'thiet_bi', type_='check')
    op.create_check_constraint(op.f('ck_thiet_bi_loai_hop_le'), 'thiet_bi',
                               "loai IN ('windows', 'mac', 'android', 'ios', 'khac', 'tho', 'web')")


def downgrade() -> None:
    op.execute("UPDATE thiet_bi SET loai = 'khac', thu_hoi_luc = coalesce(thu_hoi_luc, now()) WHERE loai = 'web'")
    op.drop_constraint(op.f('ck_thiet_bi_loai_hop_le'), 'thiet_bi', type_='check')
    op.create_check_constraint(op.f('ck_thiet_bi_loai_hop_le'), 'thiet_bi', "loai IN ('windows', 'mac', 'android', 'ios', 'khac', 'tho')")
