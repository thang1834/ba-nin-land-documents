"""scripts/excel_io.py: kiểm công thức chưa có giá trị kiểu read-only, lệnh LibreOffice với hồ sơ riêng, hết giờ báo rõ,
in tiến trình trước mỗi pha chậm; Bước 1 gặp lỗi LibreOffice thì in ✗ và thoát 1 (26/10/2026: Bước 1 đứng ở "Đọc file nguồn" không in gì)."""

import subprocess
import sys
from pathlib import Path

import openpyxl
import pytest
from openpyxl.styles import Font

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'scripts'))

import config  # noqa: E402
import excel_io  # noqa: E402


def test_uncached_formulas_quet_read_only(tmp_path):
    p = tmp_path / 'ct.xlsx'
    wb = openpyxl.Workbook()
    ws = wb.active
    ws['A1'] = 2
    ws['A2'] = '=A1*21'                                   # openpyxl lưu công thức, không có giá trị tính
    ws['B1'] = 'x'
    ws.cell(50000, 3).font = Font(bold=True)             # ô định dạng rỗng tít dưới → <dimension> tới dòng 50000, vẫn chỉ duyệt dòng thật
    wb.create_sheet('khac')['A1'] = '=1+1'
    wb.save(p)
    assert excel_io._uncached_formulas(p) == 2
    q = tmp_path / 'thuong.xlsx'
    wb2 = openpyxl.Workbook()
    wb2.active['A1'] = 1
    wb2.save(q)
    assert excel_io._uncached_formulas(q) == 0


@pytest.mark.ho_so_lo_that
def test_lenh_soffice_ho_so_rieng(tmp_path, monkeypatch, dia_ban_tam):
    import os
    monkeypatch.setattr(config, 'find_libreoffice', lambda: tmp_path / 'soffice.exe')
    cmd = excel_io.soffice_command('--convert-to', 'xlsx', 'a.xls')
    assert cmd[0] == str(tmp_path / 'soffice.exe') and cmd[1:3] == ['--headless', '--norestore'] and cmd[-3:] == ['--convert-to', 'xlsx', 'a.xls']
    env = next(a for a in cmd if a.startswith('-env:UserInstallation=file:'))
    ho_so = Path(config.SYSTEM_DIR) / 'libreoffice' / f'p{os.getpid()}'                      # data/_he_thong/libreoffice/p<pid>/
    assert env.endswith(f'/libreoffice/p{os.getpid()}') and ho_so.is_dir()
    monkeypatch.setattr(config, 'find_libreoffice', lambda: None)
    with pytest.raises(RuntimeError, match='LibreOffice'):
        excel_io.soffice_command('--convert-to', 'xlsx', 'a.xls')


def test_convert_het_gio_va_in_tien_trinh(tmp_path, monkeypatch, dia_ban_tam, capsys):
    monkeypatch.setattr(config, 'find_libreoffice', lambda: tmp_path / 'soffice.exe')
    src = tmp_path / 'cu.xls'
    src.write_bytes(b'x')

    def treo(cmd, **kw):
        raise subprocess.TimeoutExpired(cmd, kw.get('timeout'))

    monkeypatch.setattr(excel_io, '_run_has_ceiling', lambda cmd, timeout, _f=treo: _f(cmd, timeout=timeout))
    with pytest.raises(RuntimeError, match='không trả lời sau 7 s'):
        excel_io.convert_with_libreoffice(src, tmp_path / 'out', timeout=7)
    assert 'LibreOffice đang chuyển cu.xls' in capsys.readouterr().out       # in TRƯỚC khi chạy → log giao diện thấy đang ở pha nào

    def gia(cmd, **kw):                                    # LibreOffice giả: tạo file ra rồi báo xong
        outdir = Path(cmd[cmd.index('--outdir') + 1])
        outdir.mkdir(parents=True, exist_ok=True)
        wb = openpyxl.Workbook()
        wb.active['A1'] = 42
        wb.save(outdir / 'cu.xlsx')
        print('CHAY_SOFFICE')
        return subprocess.CompletedProcess(cmd, 0, '', '')

    monkeypatch.setattr(excel_io, '_run_has_ceiling', lambda cmd, timeout, _f=gia: _f(cmd, timeout=timeout))
    log = {}
    ws = excel_io.load_values(src, log).active
    out = capsys.readouterr().out
    assert ws['A1'].value == 42 and log['doc_bang'] == 'libreoffice→openpyxl' and 'định dạng .xls' in log['ly_do']
    assert out.index('cu.xls (0.0 MB): đang đọc') < out.index('⚠ cu.xls: định dạng .xls') < out.index('CHAY_SOFFICE') < out.index('chuyển xong')


def test_chay_co_tran_giet_ca_cay_khi_chau_giu_ong():
    """Kiểm #728: tiến trình trực tiếp thoát nhưng cháu còn giữ ống stdout → subprocess.run(timeout)
    treo vô hạn ở communicate. _run_has_ceiling phải ném TimeoutExpired đúng trần và giết cả cây."""
    import time as _time
    chau = "import time; time.sleep(60)"
    cha = f"import subprocess,sys; subprocess.Popen([sys.executable,'-c',{chau!r}]); print('cha xong', flush=True)"
    t0 = _time.monotonic()
    with pytest.raises(subprocess.TimeoutExpired):
        excel_io._run_has_ceiling([sys.executable, '-c', cha], timeout=3)
    assert _time.monotonic() - t0 < 20


def test_stage1_loi_libreoffice_thoat_ro(stage1, tmp_path, monkeypatch):
    """Bước 1 gặp lỗi LibreOffice (treo / thiếu / không chuyển được) → SystemExit('✗ …') (in một dòng ✗, mã 1) thay vì traceback."""
    src = tmp_path / 'TDP A.xls'
    src.write_bytes(b'x')

    def treo(*a, **k):
        raise RuntimeError('LibreOffice không trả lời sau 300 s khi chuyển TDP A.xls')

    monkeypatch.setattr(excel_io, 'convert_with_libreoffice', treo)
    monkeypatch.setattr(sys, 'argv', ['1_process_land_data.py', '--moi', str(src), '--dot', 't', '--tdp', 'A',
                                      '--out-dir', str(tmp_path / 'o'), '--log-dir', str(tmp_path / 'o')])
    with pytest.raises(SystemExit) as e:
        stage1.main()
    assert e.value.code == '✗ LibreOffice không trả lời sau 300 s khi chuyển TDP A.xls'
