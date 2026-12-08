"""Cấu hình VBDLIS theo địa bàn (kế hoạch tích hợp VBDLIS, Giai đoạn 1, 07/12/2026): thêm cột `dia_ban.cau_hinh_vbdlis`
(JSONB, mặc định '{}') + gieo cấu hình Cẩm Lý (ma_xa 07519) và Việt Yên (ma_xa 07777) đúng giá trị hard-code của
`tools/vbdlis-dien-nhanh/extension/panel.js` (XA_DEF) — xem `trung_tam/vbdlis_cau_hinh.py` (MAU_CAM_LY, MAU_VIET_YEN).
Nghĩa Phương chưa có mã ĐVHC xác minh được nên không gieo ở đây (mẫu chờ kiểm trong MAU_NGHIA_PHUONG). Địa bàn chưa có trong
CSDL lúc chạy migration thì UPDATE không chạm dòng nào — gieo lại bằng PUT sau khi tạo địa bàn.

Revision ID: 8a88e8244fb0
Revises: dcb436a69fc2
Create Date: 2026-12-07 19:15:00

"""
from typing import Sequence, Union

import json

import sqlalchemy as sa
from alembic import op
from sqlalchemy import text
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '8a88e8244fb0'
down_revision: Union[str, Sequence[str], None] = 'dcb436a69fc2'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

CAM_LY = {'ma_dvhc': '07519', 'ma_vbdlis': '7519', 'ten': 'Xã Cẩm Lý', 'quy_trinh': 'BNI_XA_KH2959_DK_KCG', 'dieu_kien': '3', 'nguon_goc': {'dat_nn': '3', 'dat_o': '2'}, 'thoi_han': {'dat_nn': 'năm 2076', 'dat_o': 'Lâu dài'}, 'so_bien_nhan': {'mau': 'KH2959.{ma_dvhc}.{to}.{thua}', 'che_do': 'thua_dau'}, 'kieu_chu': 'ho_gia_dinh_chu_ho', 'mdsd_dat_o': 'giu_ont', 'ghi_chu_kiem_lai': ['Các giá trị lấy theo flow Nghĩa Phương (panel.js XA_DEF.np) — chưa kiểm lại trên trang VBDLIS thật của Cẩm Lý (DOC-TRUOC §4).'], 'phien_ban_cau_hinh': 1, 'ngay_kiem_lai': None}
VIET_YEN = {'ma_dvhc': '07777', 'ma_vbdlis': 'Phường Việt Yên (Phường Bích Động - Thị xã Việt Yên cũ)', 'ten': 'Phường Việt Yên', 'quy_trinh': 'XA_KH2959', 'dieu_kien': 'Chưa đủ điều kiện cấp giấy', 'nguon_goc': {'dat_nn': 'Công nhận QSDĐ như giao đất không thu tiền sử dụng đất', 'dat_o': 'Công nhận QSDĐ như giao đất có thu tiền sử dụng đất'}, 'thoi_han': {'dat_nn': '50 năm', 'dat_o': 'Lâu dài'}, 'so_bien_nhan': {'mau': 'KH2959.{ma_dvhc}.{to}.{thua}', 'che_do': 'noi_moi_thua'}, 'kieu_chu': 'ca_nhan', 'mdsd_dat_o': 'doi_odt', 'ghi_chu_kiem_lai': ['Số biên nhận nối mọi thửa — chỉ có trong ghi chú panel.js (npData) và ví dụ tên file, chưa có code mẫu nối nhiều thửa; kiểm lại dạng nối chính xác trên VBDLIS thật.', 'Mã ĐVHC 07777 theo QĐ 19/2025/QĐ-TTg (phường Việt Yên).'], 'phien_ban_cau_hinh': 1, 'ngay_kiem_lai': None}


def upgrade() -> None:
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.add_column('dia_ban', sa.Column('cau_hinh_vbdlis', postgresql.JSONB(astext_type=sa.Text()), server_default='{}',
                                       nullable=False))
    kn = op.get_bind()
    for ma_xa, ch in (('07519', CAM_LY), ('07777', VIET_YEN)):
        kn.execute(text('UPDATE dia_ban SET cau_hinh_vbdlis = CAST(:ch AS jsonb) WHERE ma_xa = :ma'),
                   {'ch': json.dumps(ch, ensure_ascii=False), 'ma': ma_xa})


def downgrade() -> None:
    op.drop_column('dia_ban', 'cau_hinh_vbdlis')
