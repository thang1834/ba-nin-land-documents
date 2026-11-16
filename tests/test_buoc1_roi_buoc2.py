"""16/11/2026 (người dùng: "bước 1 có kết quả thì cứ chạy luôn bước 2"): trang Chạy bước Excel không còn Bước 2 / Bước 3 — Bước 1
phân loại kèm --roi-buoc-2 tự chạy 2_gcn_tracker.py với PHAN_LOAI_DAT vừa ghi (máy và kho Drive: tiến trình con cùng môi trường; kho
giữ thêm khóa sổ theo dõi). Chỉ dữ liệu giả."""

import subprocess
import sys

import pytest

import config
from conftest import load_script


def test_build_argv_buoc1_luon_kem_buoc2_va_thanh_buoc_con_0_1(monkeypatch, dia_ban_tam):
    from core import commands
    moi = dia_ban_tam.INPUT_EXCEL / 'TDP Bích Động.xlsx'
    p = {'moi': str(moi), 'run_id': 'p1', 'tdp': 'Bích Động'}
    script, args, warn = commands.build_argv(1, p)
    assert script == '1_process_land_data.py' and args[-1] == '--roi-buoc-2' and any('tự chạy Bước 2' in w for w in warn)
    monkeypatch.setenv(config.KHO_BACKEND_ENV, 'drive')
    script, args, _ = commands.build_argv(1, p)                      # kho: cờ đi vào script (bộ chạy kho giữ thêm khóa sổ)
    assert script == 'chay_tren_kho.py' and args[-1] == '--roi-buoc-2'
    assert commands.buoc_cua('excel') == (0, 1) and commands.buoc_ke(1, 'excel') is None and 3 not in commands.STAGES


def test_ke_hoach_kho_buoc1_giu_khoa_so_theo_doi():
    from kho import ke_hoach
    assert ke_hoach.lap(1, 't/p', 'p1', ['--dot', 'p1', '--roi-buoc-2']).khoa == ('t/p:phien_p1_excel', 't/p:theo_doi')
    assert ke_hoach.lap(1, 't/p', 'p1', ['--dot', 'p1']).khoa == ('t/p:phien_p1_excel',)
    assert 3 not in ke_hoach.HO_TRO


def _buoc1(dia_ban_tam, tmp_path, monkeypatch, *them):
    from test_stage1 import make_tdp
    moi = tmp_path / 'TDP Bích Động_1.xlsx'
    make_tdp(moi, [('1_1', 1, 1, 1, 'Nguyễn Văn A', 'Bích Động', 100, 'ODT', None)])
    out = tmp_path / 'out'
    monkeypatch.setattr(sys, 'argv', ['1_process_land_data.py', '--moi', str(moi), '--run-id', 'p1', '--tdp', 'Bích Động',
                                      '--out-dir', str(out), '--log-dir', str(out), *them])
    return load_script('1_process_land_data.py'), out


@pytest.mark.parametrize('ma', [0, 3])
def test_buoc1_roi_buoc2_goi_2_gcn_tracker(dia_ban_tam, tmp_path, monkeypatch, capsys, ma):
    goi = []

    class Ket:
        returncode = ma
    monkeypatch.setattr(subprocess, 'run', lambda lenh, **kw: goi.append(lenh) or Ket())
    s1, out = _buoc1(dia_ban_tam, tmp_path, monkeypatch, '--roi-buoc-2')
    if ma:
        with pytest.raises(SystemExit, match='Bước 1 đã xong nhưng Bước 2'):
            s1.main()
    else:
        s1.main()
    assert len(goi) == 1 and goi[0][3].endswith('2_gcn_tracker.py') and goi[0][4:6] == ['--input', str(out / 'PHAN_LOAI_DAT.xlsx')]
    assert (out / 'PHAN_LOAI_DAT.xlsx').exists() and 'Chạy tiếp Bước 2' in capsys.readouterr().out


def test_buoc1_khong_co_co_thi_khong_chay_buoc2(dia_ban_tam, tmp_path, monkeypatch):
    monkeypatch.setattr(subprocess, 'run', lambda *a, **k: pytest.fail('không được chạy Bước 2'))
    s1, out = _buoc1(dia_ban_tam, tmp_path, monkeypatch)
    s1.main()
    assert (out / 'PHAN_LOAI_DAT.xlsx').exists()


def test_roi_buoc2_khong_dung_cung_che_do_tach(monkeypatch):
    monkeypatch.setattr(sys, 'argv', ['1_process_land_data.py', '--tach-theo-thon', '--dot', 'p1', '--roi-buoc-2'])
    with pytest.raises(SystemExit) as e:
        load_script('1_process_land_data.py').main()
    assert e.value.code == 2
