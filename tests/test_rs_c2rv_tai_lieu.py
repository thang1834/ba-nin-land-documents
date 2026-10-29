"""Rà soát C2 (sửa sau review, RV-3): bảng lỗi của trang Hướng dẫn trong app (ui/core/huong_dan.py) và HUONG_DAN_SU_DUNG.md cùng nêu
các thông báo mới của C2a / C2c mà người vận hành gặp (CLAUDE.md của dự án: hai bản phải khớp)."""

import sys

from test_giao_dien_kho import ROOT

sys.path.insert(0, str(ROOT / 'ui'))
from core import huong_dan  # noqa: E402

CAU = (
    'Không đọc được tong_ket.json',                        # Bước 5, T8-204
    'Không đọc được manifest.json',                        # Bước 5, T8-204
    'Không thêm được dòng: bảng đang mở trong Excel',      # Rà soát OCR, form Thêm dòng tay (C2a)
)


def test_rv3_hai_ban_huong_dan_cung_neu_thong_bao_moi():
    app = huong_dan.noi_dung('t/p')
    md = (ROOT / 'HUONG_DAN_SU_DUNG.md').read_text(encoding='utf-8')
    thieu = [(ten, c) for ten, nd in (('ui/core/huong_dan.py', app), ('HUONG_DAN_SU_DUNG.md', md)) for c in CAU if c not in nd]
    assert not thieu, thieu
