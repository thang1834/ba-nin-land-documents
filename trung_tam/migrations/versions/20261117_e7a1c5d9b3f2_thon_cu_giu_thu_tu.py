"""Thôn cũ giữ thứ tự khai: cột `thon.thon_cu` đổi từ JSONB dạng object {thôn cũ: [tờ]} sang JSONB dạng danh sách
[{"ten": thôn cũ, "to": [tờ]}] — JSONB dạng object tự xếp lại khóa (độ dài rồi byte) nên cột "Thôn cũ gộp vào" của trang Tiến độ,
`day_len --keo-khai-bao` và mục Thôn / TDP của trang Quản trị ra sai thứ tự so với thon.json. Mã vẫn đọc / ghi dict
(trung_tam/mo_hinh.ThonCuGiuThuTu).

Dữ liệu đang có được chuyển theo thứ tự JSONB đang giữ (thứ tự gốc đã mất từ lúc ghi) — máy quản trị chạy lại `day_len` sau khi nâng
để ghi lại đúng thứ tự của thon.json.

Revision ID: e7a1c5d9b3f2
Revises: d2b7f4a9c6e1
Create Date: 2026-11-17 21:00:00

"""
from typing import Sequence, Union

from alembic import op


# revision identifiers, used by Alembic.
revision: str = 'e7a1c5d9b3f2'
down_revision: Union[str, Sequence[str], None] = 'd2b7f4a9c6e1'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("""
        UPDATE thon SET thon_cu = COALESCE(
            (SELECT jsonb_agg(jsonb_build_object('ten', e.khoa, 'to', e.gia_tri) ORDER BY e.stt)
             FROM jsonb_each(thon.thon_cu) WITH ORDINALITY AS e(khoa, gia_tri, stt)), '[]'::jsonb)
        WHERE jsonb_typeof(thon_cu) = 'object'""")
    op.alter_column('thon', 'thon_cu', server_default='[]')


def downgrade() -> None:
    op.execute("""
        UPDATE thon SET thon_cu = COALESCE(
            (SELECT jsonb_object_agg(e.gia_tri->>'ten', e.gia_tri->'to') FROM jsonb_array_elements(thon.thon_cu) AS e(gia_tri)), '{}'::jsonb)
        WHERE jsonb_typeof(thon_cu) = 'array'""")
    op.alter_column('thon', 'thon_cu', server_default='{}')
