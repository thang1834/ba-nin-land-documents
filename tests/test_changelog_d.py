"""Khoá quy ước changelog.d: mảnh theo PR + script gom lúc chốt đợt/deploy."""
import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location('gom_changelog', ROOT / 'scripts' / 'ci' / 'gom_changelog.py')
gom_changelog = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(gom_changelog)


def test_manh_trong_kho_dung_dinh_dang():
    for p in gom_changelog.cac_manh(ROOT / 'changelog.d'):
        gom_changelog.kiem_manh(p)


def _kho_gia(tmp_path, manh):
    (tmp_path / 'changelog.d').mkdir()
    (tmp_path / 'changelog.d' / 'README.md').write_text('quy ước\n', encoding='utf-8')
    for ten, noi_dung in manh.items():
        (tmp_path / 'changelog.d' / ten).write_text(noi_dung, encoding='utf-8')
    (tmp_path / 'CHANGELOG.md').write_text('# Changelog\n\n## [Unreleased]\n\n- Mục cũ.\n', encoding='utf-8')
    (tmp_path / 'README.md').write_text('5367 test, chỉ dữ liệu giả\n', encoding='utf-8')
    return tmp_path


def test_gom_manh_vao_unreleased_va_xoa_manh(tmp_path):
    root = _kho_gia(tmp_path, {'1046-i18n.md': '- I18n mới (#1046).\n', '1045-ten.md': '- Tên mới (#1045).\n'})
    assert gom_changelog.gom(root) == ['1045-ten.md', '1046-i18n.md']
    text = (root / 'CHANGELOG.md').read_text(encoding='utf-8')
    assert text.index('- Tên mới') < text.index('- I18n mới') < text.index('- Mục cũ.')
    assert gom_changelog.cac_manh(root / 'changelog.d') == []


def test_gom_khong_manh_thi_khong_doi_changelog(tmp_path):
    root = _kho_gia(tmp_path, {})
    truoc = (root / 'CHANGELOG.md').read_text(encoding='utf-8')
    assert gom_changelog.gom(root) == []
    assert (root / 'CHANGELOG.md').read_text(encoding='utf-8') == truoc


def test_gom_cap_nhat_so_test_readme_va_manh_sai_bi_chan(tmp_path):
    root = _kho_gia(tmp_path, {})
    gom_changelog.gom(root, so_test=5400)
    assert (root / 'README.md').read_text(encoding='utf-8').startswith('5400 test, chỉ dữ liệu giả')
    (root / 'changelog.d' / 'sai-ten.md').write_text('- Thiếu số issue.\n', encoding='utf-8')
    with pytest.raises(ValueError):
        gom_changelog.gom(root)
