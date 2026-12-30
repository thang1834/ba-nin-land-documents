"""Lượt nhanh `pytest tests -m nhanh` và chạy song song (PC-5, 29/11/2026): danh sách file ở tests/conftest.py (LUOT_NHANH) phải còn đúng
file thật; `-n … --dist loadgroup` thì mỗi file một nhóm ở tiến trình con."""

import importlib.util
import os
import subprocess
import sys
from pathlib import Path

import pytest

import conftest

TESTS = Path(__file__).resolve().parent
BIEN_NHOM = 'BANIN_THU_NHOM_XDIST'


def test_file_luot_nhanh_con_ton_tai():
    thieu = sorted(f for f in conftest.LUOT_NHANH if not (TESTS / f).is_file())
    assert not thieu, 'LUOT_NHANH (tests/conftest.py) nêu file không còn — đổi tên / xóa thì sửa danh sách: ' + ', '.join(thieu)
    for ca in conftest.NGOAI_LUOT_NHANH:
        f, ten = ca.split('::')
        assert f in conftest.LUOT_NHANH and f'def {ten}(' in (TESTS / f).read_text(encoding='utf-8'), ca
    # #1671: 3 shard Kiểm tổng phủ đúng mọi file test trừ 9 file khoá docs/workflow,
    # không trùng/không sót, cân bằng ước lượng không lệch quá 1,5 lần
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        'chon_shard_pytest', TESTS.parent / 'scripts' / 'ci' / 'chon_shard_pytest.py')
    shard_mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(shard_mod)
    shards = shard_mod.chia_shard()
    assert len(shards) == 3 and all(shards)
    flat = [f for s_ in shards for f in s_]
    assert len(flat) == len(set(flat)), 'file test nằm ở hai shard'
    assert set(flat) == set(shard_mod.cac_file_test())
    assert not (set(flat) & shard_mod.KHOA_DOCS_WORKFLOW)
    loads = [sum(shard_mod._trong_so(TESTS.parent / f, f) for f in s_) for s_ in shards]
    assert max(loads) <= min(loads) * 1.5, loads
    # #1671 durations Kiểm đầy đủ #807/#808 (30/12/2026): trọng số cũ cân
    # 1762/1762/1761 nhưng pytest 13m08s/21m52s/14m01s và
    # 14m29s/24m00s/14m03s — shard 2 đường găng gấp 1,66–1,71 lần. Hiệu
    # chuẩn mới: file nặng shard 2 cũ phải tản đều, không dồn một shard,
    # và số ca thường 3 shard lệch không quá 10%
    for nang in ('tests/may_chu_trung_tam/test_van_hanh_rust.py',
                 'tests/may_chu_trung_tam/test_trien_khai_rust.py',
                 'tests/may_chu_trung_tam/test_cua_rust_chia_gop_a5a6a7.py',
                 'tests/may_chu_trung_tam/test_day_len_rust_kiem_cheo.py'):
        assert shard_mod.HE_SO_NANG[nang] > 1
    shard_nang = {next(i for i, s_ in enumerate(shards) if f in s_) for f in (
        'tests/may_chu_trung_tam/test_van_hanh_rust.py',
        'tests/may_chu_trung_tam/test_trien_khai_rust.py',
        'tests/may_chu_trung_tam/test_cua_rust_chia_gop_a5a6a7.py')}
    assert len(shard_nang) == 3, shard_nang
    ca_thuong = [sum(shard_mod._trong_so(TESTS.parent / f) for f in s_) for s_ in shards]
    assert max(ca_thuong) <= min(ca_thuong) * 1.1, ca_thuong
    # Kiểm #782 startup failure: job.if không đọc được matrix — subset chỉ shard 1
    # phải bằng matrix động theo inputs, không điều kiện matrix ở job.if
    kiem = (TESTS.parent / '.github' / 'workflows' / 'kiem.yml').read_text(encoding='utf-8')
    assert "shard: ${{ fromJSON(inputs.duong_dan_test == '' && '[1,2,3]' || '[1]') }}" in kiem
    for dong in kiem.splitlines():
        if dong.strip().startswith('if:') and 'matrix.' in dong:
            # chỉ step.if (thụt sâu hơn job.if 4 khoảng trắng) mới được đọc matrix
            assert len(dong) - len(dong.lstrip()) > 4, dong
    # Kiểm #784: shard 1 đỏ nhưng job tổng hợp xanh vì !cancelled() bỏ điều kiện
    # needs thành công mặc định rồi echo vô điều kiện — tổng hợp phải kiểm
    # needs.pytest.result và exit 1 khi shard đỏ (kể cả subset chỉ shard 1)
    tong = kiem.split('  pytest-tong:', 1)[1].split('\n  phu-thuoc:', 1)[0]
    assert 'needs: pytest' in tong
    assert 'KET_QUA_PYTEST: ${{ needs.pytest.result }}' in tong
    assert 'if [ "$KET_QUA_PYTEST" != "success" ]' in tong and 'exit 1' in tong
    assert 'echo "Ca 3 shard pytest xanh"' not in kiem


@pytest.mark.skipif(not os.environ.get(BIEN_NHOM), reason=f'chỉ chạy trong tiến trình con của test_loadgroup_moi_file_mot_nhom ({BIEN_NHOM})')
def test_nhom_cua_ca_o_tien_trinh_con(request):
    """Chạy ở tiến trình con của xdist (`--dist loadgroup`): nhãn xdist_group của ca là chính file này (pytest 9.2 không còn
    hậu tố @<nhóm> trong nodeid ở tiến trình con — Kiểm #709)."""
    nhom = request.node.get_closest_marker('xdist_group')
    assert os.environ.get('PYTEST_XDIST_WORKER') and nhom is not None and nhom.args == ('test_luot_nhanh.py',), request.node.nodeid


@pytest.mark.skipif(importlib.util.find_spec('xdist') is None, reason='chưa cài pytest-xdist (requirements.txt)')
def test_loadgroup_moi_file_mot_nhom():
    """Tiến trình con xdist đổi option.dist thành "no": nhóm theo file phải đọc option.loadgroup (đã có lần không gắn được nhóm nào)."""
    kq = subprocess.run([sys.executable, '-X', 'utf8', '-m', 'pytest', f'{Path(__file__).name}::test_nhom_cua_ca_o_tien_trinh_con', '-q',
                         '-p', 'no:cacheprovider', '-n', '2', '--dist', 'loadgroup'], cwd=TESTS, env={**os.environ, BIEN_NHOM: '1'},
                        capture_output=True, text=True, encoding='utf-8', timeout=300, check=False)
    assert kq.returncode == 0 and '1 passed' in kq.stdout, kq.stdout[-2000:] + kq.stderr[-2000:]
