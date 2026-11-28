"""Lượt nhanh `pytest tests -m nhanh` (PC-5, 29/11/2026): danh sách file ở tests/conftest.py (LUOT_NHANH) phải còn đúng file thật."""

from pathlib import Path

import conftest

TESTS = Path(__file__).resolve().parent


def test_file_luot_nhanh_con_ton_tai():
    thieu = sorted(f for f in conftest.LUOT_NHANH if not (TESTS / f).is_file())
    assert not thieu, 'LUOT_NHANH (tests/conftest.py) nêu file không còn — đổi tên / xóa thì sửa danh sách: ' + ', '.join(thieu)
    for ca in conftest.NGOAI_LUOT_NHANH:
        f, ten = ca.split('::')
        assert f in conftest.LUOT_NHANH and f'def {ten}(' in (TESTS / f).read_text(encoding='utf-8'), ca
