"""scripts/ci/chay_subset.py: tách input duong_dan_test, từ chối ký tự shell."""

import importlib.util
from pathlib import Path

import pytest

_goc = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location('chay_subset', _goc / 'scripts/ci/chay_subset.py')
chay_subset = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(chay_subset)


def test_tach_nodeid_hop_le():
    assert chay_subset.tach('tests/so_buoc/test_so_buoc.py::test_rust_trung_python[0] '
                            'tests/may_chu_trung_tam/test_cua_rust_tep.py::test_x') == [
        'tests/so_buoc/test_so_buoc.py::test_rust_trung_python[0]',
        'tests/may_chu_trung_tam/test_cua_rust_tep.py::test_x']


def test_tu_choi_ky_tu_shell_va_rong():
    for xau in ('', '  ', 'tests/a.py; rm -rf .', 'tests/a.py && calc', '$(calc)',
                'tests/../bi_mat.py', '-k x', 'tests/a.py|more'):
        with pytest.raises(ValueError):
            chay_subset.tach(xau)
