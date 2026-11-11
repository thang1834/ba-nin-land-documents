"""dong_goi/dong_goi.py: phần biến đổi mã (trang → hàm ve(), vỏ script, kiểm vỏ) và bản phát hành không có phần quản trị
(config.BAN_PHAT_HANH: ẩn trang Quản trị kho và câu Hỏi đáp của quản trị, mặc định chế độ kho Drive). Không chạy Nuitka."""
import ast
import importlib
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'dong_goi'))
sys.path.insert(0, str(ROOT / 'ui'))
import dong_goi as dg  # noqa: E402


def test_chon_file():
    ds = ['scripts/config.py', 'scripts/kho/kho.py', 'scripts/kho_thu_song.py', 'ui/app.py', 'tests/test_x.py', 'docs/a.md',
          'README.md', 'data/README.md', 'data/templates/word/Mẫu đất ở.docx', '.streamlit/config.toml', 'chay_giao_dien.bat',
          'docs/HUONG_DAN_SU_DUNG.md', 'dong_goi/dong_goi.py', 'requirements.txt', 'ui/views/8_quan_tri_kho.py', 'ui/core/quan_tri_kho.py',
          'scripts/kho_chia_se.py', 'scripts/kho_nhan_so_huu.py', 'scripts/kho_chuyen_len.py', 'scripts/kho_keo_ve.py',
          'scripts/kho_dang_nhap.py', 'ui/views/6_huong_dan.py']
    assert dg.chon_file(ds) == ['.streamlit/config.toml', 'chay_giao_dien.bat', 'data/templates/word/Mẫu đất ở.docx',
                                'scripts/config.py', 'scripts/kho/kho.py', 'scripts/kho_dang_nhap.py', 'ui/app.py',
                                'ui/views/6_huong_dan.py']      # phần quản trị và HUONG_DAN_SU_DUNG.md không vào gói
    assert all((ROOT / f).is_file() for f in dg.QUAN_TRI)      # đổi tên file quản trị thì phải sửa QUAN_TRI


def _cap_module(tree):
    """Mọi nút ngoài thân def / class (chạy ngay lúc import module)."""
    hang = list(tree.body)
    while hang:
        n = hang.pop()
        if not isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            yield n
            hang.extend(ast.iter_child_nodes(n))


def test_ma_phat_hanh_khong_import_quan_tri_o_cap_module():
    """Gói không có file QUAN_TRI: module phát cho người dùng import / nạp chúng ở cấp module thì hỏng ngay lúc mở. Import trong hàm
    chỉ phần quản trị gọi thì được (vd kho_ui.quan_tri_tom_tat)."""
    cam = {Path(f).stem for f in dg.QUAN_TRI}
    sai = []
    for p in sorted((ROOT / 'scripts').rglob('*.py')) + sorted((ROOT / 'ui').rglob('*.py')):
        f = p.relative_to(ROOT).as_posix()
        if f in dg.BO_QUA:
            continue
        for n in _cap_module(ast.parse(p.read_text(encoding='utf-8'))):
            ten = ([a.name for a in n.names] if isinstance(n, ast.Import) else
                   [n.module or '', *(a.name for a in n.names)] if isinstance(n, ast.ImportFrom) else
                   [n.value[:-3]] if isinstance(n, ast.Constant) and isinstance(n.value, str) and n.value.endswith('.py') else [])
            if any(part in cam for t in ten for part in t.split('.')):
                sai.append(f'{f}:{n.lineno}')
    assert not sai, sai


def test_ban_phat_hanh_mac_dinh_che_do_kho_drive(monkeypatch, tmp_path):
    import config
    import kho
    monkeypatch.delenv(config.KHO_BACKEND_ENV, raising=False)
    monkeypatch.setattr(config, 'CAU_HINH_FILE', tmp_path / 'khong_co.json')
    assert (kho.che_do(), kho.nguon_che_do()) == ('local', 'mac_dinh')
    monkeypatch.setattr(config, 'BAN_PHAT_HANH', True)
    assert (kho.che_do(), kho.nguon_che_do()) == ('drive', 'mac_dinh')
    monkeypatch.setenv(config.KHO_BACKEND_ENV, 'local')
    assert kho.che_do() == 'local'                              # biến môi trường vẫn đè


def test_ban_phat_hanh_khong_la_quan_tri(monkeypatch):
    import config
    from core import kho_ui
    from kho import xac_thuc
    monkeypatch.setattr(xac_thuc, 'co_token', lambda vai='nguoi': True)      # kể cả máy có token kho
    monkeypatch.setattr(config, 'BAN_PHAT_HANH', True)
    assert kho_ui.la_quan_tri() is False


def test_hoi_dap_ban_phat_hanh_an_phan_quan_tri():
    from core import huong_dan as hd
    assert hd.CAU_QUAN_TRI <= {q for _, q, _ in hd.HOI_DAP}      # đổi chữ câu hỏi thì phải sửa CAU_QUAN_TRI
    con = hd.tim_hoi_dap('', quan_tri=False)
    assert not {q for _, q, _ in con} & hd.CAU_QUAN_TRI and len(con) == len(hd.HOI_DAP) - len(hd.CAU_QUAN_TRI)
    md = hd.noi_dung(quan_tri=False)
    assert 'Máy quản trị — trang Quản trị kho' not in md and 'Trang Quản trị kho là gì' not in md and '## 3b.' in md
    day_du = hd.noi_dung()
    assert 'Máy quản trị — trang Quản trị kho' in day_du and 'Trang Quản trị kho là gì' in day_du


def _chay_ve(ma):
    ns = {}
    exec(compile(ma, 'sinh', 'exec'), ns)
    ns['ve']()
    return ns


def test_trang_thanh_ham_tuong_duong_chay_ca_file():
    src = ('"""Trang thử."""\nimport math\nx = 1\n\n\ndef f():\n    return x + math.floor(1.5)\n\n\nfor i in range(3):\n'
           '    x += i\ny = f()\nwith open(__import__("os").devnull) as fh:\n    z = [k * 2 for k in range(2)]\n')
    goc = {}
    exec(src, goc)
    ns = _chay_ve(dg.trang_thanh_ham(src, 'ui/views/9_thu.py'))
    assert {k: ns[k] for k in ('x', 'y', 'z', 'i')} == {k: goc[k] for k in ('x', 'y', 'z', 'i')} == {'x': 4, 'y': 5, 'z': [0, 2], 'i': 2}
    assert ns['f']() == 5 and 'fh' in ns                               # hàm và tên gán trong with là biến toàn cục module
    ns['ve']()
    assert ns['x'] == 4                                               # chạy lại (lượt Streamlit sau) ra đúng như lần đầu


def test_trang_thanh_ham_giu_chuoi_nhieu_dong():
    src = "import streamlit as st\nst.markdown('''Dòng 1\n    - mục thụt lề\n''')\n"
    ma = dg.trang_thanh_ham(src, 'ui/views/9_thu.py')
    chuoi = [n.value for n in ast.walk(ast.parse(ma)) if isinstance(n, ast.Constant) and isinstance(n.value, str)]
    assert 'Dòng 1\n    - mục thụt lề\n' in chuoi                         # không thụt lề lại nội dung chuỗi (markdown)


@pytest.mark.parametrize('src', [
    'x = 1\ndef f():\n    global x\n    x = 2\n',
    'from pathlib import Path\nP = Path(__file__)\n',
    'from __future__ import annotations\n',
    'from os import *\n',
    'x = 1\nx\n',                                                        # Streamlit magic in x ở trang nguồn
    'def f():\n    a = 1\n    a\n',
    "if True:\n    'chú thích bằng chuỗi'\n",
])
def test_trang_thanh_ham_tu_choi(src):
    with pytest.raises(dg.LoiDongGoi):
        dg.trang_thanh_ham(src, 'ui/views/9_thu.py')


def test_trang_thanh_ham_cho_phep_docstring_va_loi_goi():
    src = '"""Doc."""\nimport os\n\n\ndef f():\n    """Doc hàm."""\n    ...\n\n\nos.getcwd()\nclass A:\n    """Doc lớp."""\n'
    assert 'def ve():' in dg.trang_thanh_ham(src, 'ui/views/9_thu.py')


def test_trang_va_script_that_bien_doi_duoc():
    """Quy ước để đóng gói được (docs/bao-tri.md): mọi trang thật biến thành ve() và biên dịch được; mọi script có khối
    __main__ chỉ gọi main()."""
    for trang in [ROOT / 'ui' / 'app.py'] + sorted((ROOT / 'ui' / 'views').glob('*.py')):
        compile(dg.trang_thanh_ham(trang.read_text(encoding='utf-8'), trang.name), trang.name, 'exec')
    co_main = [f.name for f in sorted((ROOT / 'scripts').glob('*.py'))
               if dg.khoi_main(f.read_text(encoding='utf-8'), f.name)]
    assert '4_ocr_processor.py' in co_main and 'config.py' not in co_main


def test_khoi_main():
    assert dg.khoi_main("def main():\n    pass\n\n\nif __name__ == '__main__':\n    main()\n", 'a.py') == 'main()'
    assert dg.khoi_main("import sys\nif __name__ == '__main__':\n    sys.exit(main())\n", 'a.py') == 'sys.exit(main())'
    assert dg.khoi_main('X = 1\n', 'a.py') is None
    with pytest.raises(dg.LoiDongGoi):
        dg.khoi_main("if __name__ == '__main__':\n    main(1)\n", 'a.py')


def test_vo_script_chay_va_import(tmp_path):
    """Vỏ của script tên bắt đầu bằng số: chạy bằng đường dẫn thì gọi main() của _m_<tên>; import theo tên thì trả về
    chính module _m_<tên> (ở đây là .py thay cho .pyd đã biên dịch)."""
    (tmp_path / '_m_9_thu.py').write_text('X = 7\n\n\ndef main():\n    print("chay main")\n    return 3\n', encoding='utf-8')
    (tmp_path / '9_thu.py').write_text(dg.vo_script('9_thu', 'sys.exit(main())'), encoding='utf-8')
    r = subprocess.run([sys.executable, str(tmp_path / '9_thu.py')], capture_output=True, text=True)
    assert r.returncode == 3 and 'chay main' in r.stdout
    sys.path.insert(0, str(tmp_path))
    try:
        m = importlib.import_module('9_thu')
        assert m.__name__ == '_m_9_thu' and m.X == 7
    finally:
        sys.path.remove(str(tmp_path))
        sys.modules.pop('9_thu', None)
        sys.modules.pop('_m_9_thu', None)
    assert dg.ten_bien_dich('bao_cao_ngay') == 'bao_cao_ngay' and dg.ten_bien_dich('4_ocr_processor') == '_m_4_ocr_processor'
    assert "_m.main()\n" in dg.vo_script('xuat_ban_do', 'main()')


def test_kiem_vo(tmp_path):
    (tmp_path / 'scripts').mkdir()
    (tmp_path / 'scripts' / 'a.py').write_text(dg.vo_script('a', 'main()'), encoding='utf-8')
    (tmp_path / 'trang.py').write_text(dg.vo_trang('1_x'), encoding='utf-8')
    (tmp_path / 'python' / 'Lib').mkdir(parents=True)
    (tmp_path / 'python' / 'Lib' / 'os.py').write_text('def f():\n    pass\n', encoding='utf-8')     # thư viện của Python: bỏ qua
    assert dg.kiem_vo(tmp_path) == []
    (tmp_path / 'scripts' / 'b.py').write_text('def lo():\n    return 1\n', encoding='utf-8')
    (tmp_path / 'c.py').write_text('x = 1\n' * 20, encoding='utf-8')
    assert dg.kiem_vo(tmp_path) == ['c.py', 'scripts/b.py']


# ---------------------------------------------------------------- bản chỉ Rà soát OCR (--chi-ra-soat, 01/11/2026)
def test_chon_file_chi_ra_soat():
    ds = ['chay_giao_dien.bat', 'xuat_ban_do_ngam.bat', 'ui/views/3_ra_soat_ocr.py', 'ui/views/5_ban_do.py']
    assert dg.chon_file(ds) == sorted(ds)
    assert dg.chon_file(ds, chi_ra_soat=True) == ['chay_giao_dien.bat', 'ui/views/3_ra_soat_ocr.py', 'ui/views/5_ban_do.py']
    assert all((ROOT / f).is_file() for f in dg.BO_QUA_RA_SOAT)


def test_chon_file_mac():
    """Gói Windows chạy .bat, gói macOS chạy chay_giao_dien.command (02/11/2026)."""
    ds = ['chay_giao_dien.bat', 'xuat_ban_do_ngam.bat', 'chay_giao_dien.command', 'ui/views/3_ra_soat_ocr.py']
    assert dg.chon_file(ds, chi_ra_soat=True) == ['chay_giao_dien.bat', 'ui/views/3_ra_soat_ocr.py']
    assert dg.chon_file(ds, chi_ra_soat=True, mac=True) == ['chay_giao_dien.command', 'ui/views/3_ra_soat_ocr.py']
    assert all((ROOT / f).is_file() for f in dg.CHI_WINDOWS | dg.CHI_MAC)
    assert (ROOT / 'chay_giao_dien.command').read_bytes().count(b'\r') == 0      # bash trên macOS không chạy file CRLF


def test_chay_giao_dien_bat_polyglot_cmd_powershell():
    """chay_giao_dien.bat (08/11/2026) vừa là cmd vừa chứa phần PowerShell ở cuối (menu mũi tên 1 cửa sổ / 2 khay / 3 thoát, và ẩn vào khay),
    cmd gọi powershell đọc lại chính file: dòng đầu '<# :' mở chú thích khối PowerShell, phần cmd kết thúc 'exit /b' rồi '#>' đóng —
    phần cmd không được có '#>' nào khác; không BOM (hỏng dòng đầu), CRLF (cmd), hai chế độ cùng chạy máy chủ giao diện FastAPI
    (scripts/may_chu_giao_dien.py, đợt 3 chuyển giao diện) ở cổng config.GIAO_DIEN_CONG, kiểm thư viện + bản dựng web trước, nhận ra
    máy chủ của chính ứng dụng qua /api/he-thong/suc-khoe (dấu gtdd-giao-dien). Tham số
    `khay` (09/11/2026): vào thẳng chế độ khay không menu — shortcut Khởi động cùng Windows trong shell:startup gọi qua
    conhost --headless, đường dẫn .bat bao ngoặc kép; mục menu khay bật / tắt, file đánh dấu đã tắt trong data/_he_thong/.
    Máy chủ tiếp nhận (09/11/2026): cả hai chế độ chạy kèm scripts/may_chu_tiep_nhan.py cổng config.MAY_CHU_CONG, nhật ký
    tiep_nhan.log; khay tắt nó cùng máy chủ giao diện ($proc_tn trong taskkill); mo_cong_tiep_nhan.ps1 (tường lửa) vào gói Windows."""
    import re
    import config
    b = (ROOT / 'chay_giao_dien.bat').read_bytes()
    assert not b.startswith(b'\xef\xbb\xbf') and b.startswith(b'<# :') and b'\r\n' in b
    t = b.decode('utf-8')
    assert t.count('#>') == 1 and '\r\nexit /b\r\n#>\r\n' in t
    cmd, ps = t.split('\r\n#>\r\n')
    assert 'GTDD_CHE_DO=menu' in cmd and 'GTDD_CHE_DO=khay' in cmd      # menu mũi tên và khay đều là phần PowerShell cuối file
    assert cmd.count('iex (Get-Content -Raw -Encoding UTF8 -LiteralPath $env:GTDD_BAT)') == 3 and '[Console]::ReadKey' in ps
    assert 'if /i "%~1"=="khay" set "GTDD_KHAY_THANG=1"' in cmd and 'if defined GTDD_KHAY_THANG (' in cmd
    assert "GetFolderPath('Startup')" in ps and '$l.Arguments = "--headless `"$bat`" khay"' in ps and 'Shell.Application' in ps and "Items.Add('Khởi động cùng Windows')" in ps
    assert "khay_khong_khoi_dong_cung_windows.txt" in ps and '$env:GTDD_KHAY_THANG' in ps
    assert cmd.startswith('<# :') and '\r\n@echo off\r\nsetlocal\r\n' in cmd      # biến GTDD_* không ở lại cửa sổ cmd gọi file
    assert "Show($env:GTDD_BAO," in cmd and "'%~1'" not in cmd                     # câu báo không ghép vào chuỗi PowerShell
    assert '.ShortPath' in ps and 'function Doi-So-Shortcut' in ps and 'if (-not $tu_khoi_dong) { Start-Process $url }' in ps
    lenh = [ln for ln in t.splitlines() if not ln.startswith(('rem ', '#', '    #'))]
    chay = f'scripts\\may_chu_giao_dien.py --cong {config.GIAO_DIEN_CONG}'
    assert cmd.count(chay) == 1 and ps.count(chay) == 1 and not any('streamlit' in ln for ln in lenh)
    assert 'import fastapi, uvicorn, python_multipart' in cmd and r'ui\web\dist\index.html' in cmd     # thiếu thì :bao rồi dừng (02 D.59)
    assert cmd.count('/api/he-thong/suc-khoe') == 1 and "-match 'gtdd-giao-dien'" in cmd                  # mở trình duyệt đúng ứng dụng
    assert '"$url/api/he-thong/suc-khoe"' in ps and ".Content -match 'gtdd-giao-dien'" in ps                # Dang-Song (02 D.60)
    assert f"$url = 'http://127.0.0.1:{config.GIAO_DIEN_CONG}'" in ps and t.count(str(config.GIAO_DIEN_CONG)) == 8
    assert 'NotifyIcon' in ps and '$env:GTDD_PY' in ps
    assert 'function Streamlit-Cu' in ps and '"$url/_stcore/health"' in ps and 'if (Streamlit-Cu)' in ps     # bản Streamlit cũ chiếm cổng
    assert 'may_chu_tiep_nhan.py' in cmd and 'may_chu_tiep_nhan.py' in ps and 'tiep_nhan.log' in cmd and 'tiep_nhan.log' in ps
    assert str(config.MAY_CHU_CONG) in t and f'http://127.0.0.1:{config.MAY_CHU_CONG}' in ps and '/api/suc-khoe' in ps
    assert '$proc_tn' in ps and re.search(r"taskkill\.exe' \"/PID \$\(\$proc_tn\.Id\) /T /F\"", ps)
    assert "Items.Add('Mở nhật ký tiếp nhận')" in ps and '$proc_tn.HasExited' in ps
    assert 'mo_cong_tiep_nhan.ps1' in dg.CHEP and 'mo_cong_tiep_nhan.ps1' in dg.CHI_WINDOWS
    ps1 = (ROOT / 'mo_cong_tiep_nhan.ps1').read_bytes()
    assert not ps1.startswith(b'\xef\xbb\xbf') and str(config.MAY_CHU_CONG).encode() in ps1 and b'New-NetFirewallRule' in ps1


@pytest.mark.ma_nguon
def test_khoi_dong_mac_va_launch_json_chay_may_chu_giao_dien():
    """chay_giao_dien.command (gói macOS chỉ Rà soát) và cấu hình preview `giao-dien` của .claude/launch.json chạy cùng máy chủ giao
    diện FastAPI ở config.GIAO_DIEN_CONG như chay_giao_dien.bat (đợt 3 chuyển giao diện)."""
    import json
    import config
    c = (ROOT / 'chay_giao_dien.command').read_text(encoding='utf-8')
    assert f'scripts/may_chu_giao_dien.py --cong {config.GIAO_DIEN_CONG}' in c and 'streamlit' not in c
    assert 'import fastapi, uvicorn, python_multipart' in c and 'ui/web/dist/index.html' in c and 'gtdd-giao-dien' in c
    lj = json.loads((ROOT / '.claude' / 'launch.json').read_text(encoding='utf-8'))
    gd = next(x for x in lj['configurations'] if x['name'] == 'giao-dien')
    assert gd['port'] == config.GIAO_DIEN_CONG and gd['runtimeArgs'][-3:] == ['scripts/may_chu_giao_dien.py', '--cong', str(config.GIAO_DIEN_CONG)]


@pytest.mark.skipif(sys.platform != 'win32', reason='WScript.Shell / Shell.Application chỉ có trên Windows')
def test_chay_giao_dien_bat_dang_ky_khoi_dong_cung_windows(tmp_path):
    """Chạy thật hai hàm PowerShell Dang-Ky-Khoi-Dong / Doi-So-Shortcut và đoạn mã mục menu *Khởi động cùng Windows* trích từ
    chay_giao_dien.bat (09/11/2026) với thư mục Startup và đường dẫn .bat đều có dấu ngoài bảng mã ANSI (tài khoản Windows "Thắng",
    dự án "thử khay có dấu"): shortcut tạo đúng Unicode (WScript.Shell ghi ANSI → file tạm ở đường dẫn ngắn 8.3, đối số qua
    Shell.Application), bỏ tích xóa shortcut + ghi file đánh dấu, tích lại tạo shortcut + xóa file. Bỏ qua nếu ổ không bật tên 8.3."""
    import re
    t = (ROOT / 'chay_giao_dien.bat').read_bytes().decode('utf-8')
    ham = re.findall(r'(?s)(function (?:Dang-Ky-Khoi-Dong|Doi-So-Shortcut) \{.*?\r\n\}\r\n)', t)
    than = re.search(r'(?s)\$kd\.add_Click\(\{\r\n(.*?)\r\n    \}\)', t).group(1)
    assert len(ham) == 2 and than
    startup = tmp_path / 'Thắng' / 'Startup'
    startup.mkdir(parents=True)
    goc = tmp_path / 'thử khay có dấu'
    goc.mkdir()
    bat = goc / 'chay_giao_dien.bat'
    lnk = startup / 'Bá Nin Land Documents.lnk'
    da_tat = goc / 'khay_khong_khoi_dong_cung_windows.txt'
    ps = f'''
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$ErrorActionPreference = 'Stop'
$short = (New-Object -ComObject Scripting.FileSystemObject).GetFolder('{startup}').ShortPath
if ($short -eq '{startup}') {{ Write-Output 'KHONG_8_3'; exit 0 }}
$goc = '{goc}\\'; $bat = '{bat}'; $ten = 'Bá Nin Land Documents'; $lnk = '{lnk}'; $da_tat = '{da_tat}'
$exe = (Get-Command powershell).Source
function Bao([string]$loi) {{ Write-Output "BAO: $loi" }}
$kd = [pscustomobject]@{{ Checked = $false }}
{''.join(ham)}
Dang-Ky-Khoi-Dong
Write-Output ("1 " + (Doi-So-Shortcut))
$kd.Checked = Test-Path -LiteralPath $lnk
{than}
Write-Output ("2 " + $kd.Checked + ' ' + (Test-Path -LiteralPath $lnk) + ' ' + (Test-Path -LiteralPath $da_tat))
{than}
Write-Output ("3 " + $kd.Checked + ' ' + (Test-Path -LiteralPath $lnk) + ' ' + (Test-Path -LiteralPath $da_tat))
Write-Output ("4 " + (Doi-So-Shortcut))
'''
    f = tmp_path / 'thu.ps1'
    f.write_bytes(b'\xef\xbb\xbf' + ps.encode('utf-8'))          # PowerShell 5.1 đọc .ps1 không BOM theo ANSI
    r = subprocess.run(['powershell', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', str(f)], capture_output=True, timeout=120)
    out = r.stdout.decode('utf-8', 'replace')
    if 'KHONG_8_3' in out:
        pytest.skip('ổ đĩa không bật tên ngắn 8.3')
    assert r.returncode == 0, r.stderr.decode('utf-8', 'replace')
    dong = [ln.strip() for ln in out.splitlines() if ln.strip()]
    assert dong == [f'1 --headless "{bat}" khay', '2 False False True', '3 True True False', f'4 --headless "{bat}" khay'], out
    assert lnk.is_file() and not (startup / 'BaNinLandDocuments.lnk').exists()


def test_ban_chi_ra_soat_luon_che_do_may(monkeypatch, tmp_path):
    """Dòng dấu dong_goi ghi vào PHIEN_BAN.txt là chữ config tìm; bật thì chế độ kho luôn local — kể cả máy còn KHO_BACKEND=drive
    hay data/cau_hinh.json["kho"] = drive (máy từng cài bản kho Drive)."""
    import config
    import kho
    assert dg.DAU_CHI_RA_SOAT == config.DAU_CHI_RA_SOAT
    monkeypatch.setattr(config, 'BAN_PHAT_HANH', True)
    monkeypatch.setenv(config.KHO_BACKEND_ENV, 'drive')
    assert kho.che_do() == 'drive'
    monkeypatch.setattr(config, 'CHI_RA_SOAT', True)
    assert kho.che_do() == 'local'
    monkeypatch.delenv(config.KHO_BACKEND_ENV)
    (tmp_path / 'cau_hinh.json').write_text('{"kho": "drive"}', encoding='utf-8')
    monkeypatch.setattr(config, 'CAU_HINH_FILE', tmp_path / 'cau_hinh.json')
    assert kho.che_do() == 'local'


@pytest.fixture
def ban_ra_soat(monkeypatch, tmp_path):
    """Máy cài bản chỉ Rà soát OCR (cờ như PHIEN_BAN.txt có dòng dấu) mà còn KHO_BACKEND=drive; cây data/ tạm chưa có địa bàn."""
    import config
    cu = config.DATA_ROOT, config.MAU_ROOT, config.DIA_BAN
    monkeypatch.setattr(config, 'BAN_PHAT_HANH', True)
    monkeypatch.setattr(config, 'CHI_RA_SOAT', True)
    monkeypatch.setenv(config.KHO_BACKEND_ENV, 'drive')
    config.dat_dia_ban(None, root=tmp_path, root_mau=config.PROJECT_ROOT)
    yield config
    config.dat_dia_ban(cu[2], root=cu[0], root_mau=cu[1])


def test_app_ban_chi_ra_soat(ban_ra_soat, monkeypatch, tmp_path):
    """Bản chỉ Rà soát OCR: app chỉ có trang Rà soát OCR (Streamlit không vẽ danh sách trang), không ô Tổ dân phố, không khối Kho Drive.
    Chưa có dữ liệu thì chỉ chỗ chép thư mục phiên; chép dot/<phiên>/ của máy chạy Bước 4 sang (không có dau_vao/) là địa bàn hiện ở
    ô Địa bàn và trang mở được bảng rà soát."""
    import streamlit as st
    from ocr import review
    from streamlit.testing.v1 import AppTest
    from test_review_roundtrip import _row
    muc, goc = [], st.navigation
    monkeypatch.setattr(st, 'navigation', lambda pages, **kw: muc.append(pages) or goc(pages, **kw))
    at = AppTest.from_file(str(ROOT / 'ui' / 'app.py'), default_timeout=60)
    at.run()
    assert not at.exception, at.exception
    assert [p.title for p in muc[-1]] == ['Rà soát OCR']
    # thanh bên thu gọn: dải 60 px chỉ có nút » (03/11/2026 — người dùng yêu cầu » nằm trong thanh bên; trước bản này không có dải vì
    # dải chỉ có biểu tượng trang sẽ trống); không có danh sách trang
    assert any('data-collapsed' in h.proto.body and 'stExpandSidebarButton' in h.proto.body for h in at.get('html'))
    assert not any(getattr(e, 'type', '') == 'page_link' for e in at.main)
    assert any(str(tmp_path / 'data') in i.value and 'dot' in i.value for i in at.info), [i.value for i in at.info]
    assert not any('Gmail' in b.label or 'Đăng nhập' in b.label for b in at.button)

    dot = tmp_path / 'data' / 'bac_ninh' / 'cam_ly' / 'dot'                   # máy rà soát chép thư mục phiên sang
    (dot / 'ocr_to_1' / 'ho_so' / 'HS1').mkdir(parents=True)
    (dot / 'ocr_to_1' / 'tong_ket.json').write_text('{}', encoding='utf-8')
    review.write_review(dot / 'ocr_to_1' / 'ra_soat.xlsx', [_row('HS1#1', 'HS1', H='NGUYEN VAN A')], [], {'HS1': (1, 1)})
    at = AppTest.from_file(str(ROOT / 'ui' / 'app.py'), default_timeout=60)
    at.run()
    assert not at.exception, at.exception
    assert at.selectbox(key='dia_ban_chon').value == 'bac_ninh/cam_ly'
    assert at.selectbox(key='dia_ban_chon').options == ['Cẩm Lý']                # chưa nhớ tên có dấu: bảng tên chuẩn (03/11/2026)
    assert not any(s.key == 'tdp_chon' for s in at.selectbox)
    assert [s.options for s in at.selectbox if s.label == 'Phiên'] == [['ocr_to_1']]
    assert any(t.value == 'NGUYEN VAN A' for t in at.text_input)


def test_chon_file_chi_doi_ten():
    """Bản chỉ Đổi tên theo mã GCN (--chi-doi-ten, 10/11/2026): không bản đồ, không máy chủ tiếp nhận nên không kèm hai file khởi động
    của chúng; mã vẫn đủ như bản đầy đủ (dấu trong PHIEN_BAN.txt quyết định app chỉ có một trang)."""
    ds = ['chay_giao_dien.bat', 'xuat_ban_do_ngam.bat', 'mo_cong_tiep_nhan.ps1', 'ui/views/11_doi_ten_gcn.py', 'scripts/doi_ten_gcn.py']
    assert dg.chon_file(ds) == sorted(ds)
    assert dg.chon_file(ds, chi_doi_ten=True) == ['chay_giao_dien.bat', 'scripts/doi_ten_gcn.py', 'ui/views/11_doi_ten_gcn.py']
    assert all((ROOT / f).is_file() for f in dg.BO_QUA_DOI_TEN) and dg.TEN_GOC_DOI_TEN not in (dg.TEN_GOC, dg.TEN_GOC_RA_SOAT)


def test_ban_chi_doi_ten_che_do_may_va_khong_may_chu_tiep_nhan(monkeypatch):
    """Dòng dấu dong_goi ghi là chữ config tìm; bật thì chế độ kho luôn local và máy chủ tiếp nhận từ chối chạy."""
    import config
    import kho
    import may_chu_tiep_nhan
    assert dg.DAU_CHI_DOI_TEN == config.DAU_CHI_DOI_TEN and config.DAU_CHI_DOI_TEN != config.DAU_CHI_RA_SOAT
    assert config.DAU_CHI_DOI_TEN not in config.DAU_CHI_RA_SOAT and config.DAU_CHI_RA_SOAT not in config.DAU_CHI_DOI_TEN
    monkeypatch.setattr(config, 'BAN_PHAT_HANH', True)
    monkeypatch.setenv(config.KHO_BACKEND_ENV, 'drive')
    assert kho.che_do() == 'drive'
    monkeypatch.setattr(config, 'CHI_DOI_TEN', True)
    assert kho.che_do() == 'local'
    with pytest.raises(SystemExit, match='Bản chỉ Đổi tên theo mã GCN không có máy chủ tiếp nhận'):
        may_chu_tiep_nhan.kiem_moi_truong()


def test_app_ban_chi_doi_ten(monkeypatch, tmp_path):
    """Bản chỉ Đổi tên theo mã GCN: app chỉ có trang đó, thanh bên không có khối địa bàn, trang mở được ngay khi máy chưa có địa bàn
    nào (làm trên thư mục bất kỳ) và không đòi đăng nhập Google dù máy còn KHO_BACKEND=drive."""
    import config
    import streamlit as st
    from streamlit.testing.v1 import AppTest
    cu = config.DATA_ROOT, config.MAU_ROOT, config.DIA_BAN
    monkeypatch.setattr(config, 'BAN_PHAT_HANH', True)
    monkeypatch.setattr(config, 'CHI_DOI_TEN', True)
    monkeypatch.setenv(config.KHO_BACKEND_ENV, 'drive')
    config.dat_dia_ban(None, root=tmp_path, root_mau=config.PROJECT_ROOT)
    try:
        muc, goc = [], st.navigation
        monkeypatch.setattr(st, 'navigation', lambda pages, **kw: muc.append(pages) or goc(pages, **kw))
        at = AppTest.from_file(str(ROOT / 'ui' / 'app.py'), default_timeout=60)
        at.run()
        assert not at.exception, at.exception
        assert [p.title for p in muc[-1]] == ['Đổi tên theo mã GCN']
        assert not any(s.key == 'dia_ban_chon' for s in at.selectbox) and not any('Chọn địa bàn' in i.value for i in at.info)
        assert not any('Gmail' in b.label or 'Đăng nhập' in b.label for b in at.button)
        assert at.text_input(key='dt_thu_muc').label == 'Thư mục chứa PDF' and at.button(key='dt_chon').label == 'Chọn thư mục'
    finally:
        config.dat_dia_ban(cu[2], root=cu[0], root_mau=cu[1])


def test_chay_test_qua_gio_khong_treo_lan_dung(monkeypatch):
    """Bộ test trên cây biên dịch chờ có giới hạn: pytest đã in dòng tổng kết toàn passed mà không thoát (gặp 10/11/2026) → coi là
    đạt, ghi rõ; chưa in tổng kết / có failed → hỏng. Bình thường trả đúng kết quả của pytest."""
    import subprocess
    def qua_gio(ra):
        def chay(lenh, **kw):
            assert kw['timeout'] == dg.GIO_TEST_TOI_DA
            raise subprocess.TimeoutExpired(lenh, kw['timeout'], output=ra)
        return chay
    monkeypatch.setattr(dg.subprocess, 'run', qua_gio('....\n1220 passed, 60 skipped in 1500.00s (0:25:00)\n'))
    r = dg.chay_test(['pytest'], '.')
    assert r.returncode == 0 and 'không thoát sau' in r.stdout.strip().splitlines()[-1] and '1220 passed' in r.stdout
    monkeypatch.setattr(dg.subprocess, 'run', qua_gio('....F..\n'))
    assert dg.chay_test(['pytest'], '.').returncode == 1
    monkeypatch.setattr(dg.subprocess, 'run', qua_gio('1 failed, 1219 passed in 1500.00s\n'))
    assert dg.chay_test(['pytest'], '.').returncode == 1
    monkeypatch.setattr(dg.subprocess, 'run', lambda lenh, **kw: subprocess.CompletedProcess(lenh, 0, '5 passed in 1s\n', ''))
    assert dg.chay_test(['pytest'], '.').stdout == '5 passed in 1s\n'


def test_goi_windows_cai_onnxruntime_directml():
    """Gói Windows (11/11/2026, người dùng: "tôi muốn chạy cả gpu nữa"): onnxruntime của requirements.txt thành onnxruntime-directml để
    RapidOCR máy nhận đọc bằng card màn hình bất kỳ; ghim onnxruntime* của máy dựng bị bỏ (máy dựng có thể là bản CPU / CUDA), gói khác
    giữ ghim; bỏ chú thích, dòng trống, pytest. requirements.txt thật vẫn có đúng một dòng onnxruntime để đổi."""
    can, ghim = dg.thu_vien_goi('# chú thích onnxruntime\nrapidocr>=3.10\nonnxruntime>=1.20\n\npytest>=8\nonnxruntime-gpu>=1\n',
                                'numpy==2.3.1\nonnxruntime==1.31.1\nonnxruntime-gpu==1.31.1\n-e git+x\nrapidocr==3.10.0\n')
    assert can == ['rapidocr>=3.10', 'onnxruntime-directml>=1.20', 'onnxruntime-gpu>=1']
    assert ghim == ['numpy==2.3.1', 'rapidocr==3.10.0']
    that, _ = dg.thu_vien_goi((ROOT / 'requirements.txt').read_text(encoding='utf-8'), '')
    assert [d for d in that if d.startswith('onnxruntime')] == ['onnxruntime-directml>=1.20']


def test_huong_dan_goi_moi_ban_mot_file():
    """Mỗi bản (BaNin / BaNin_RaSoat / BaNin_DoiTen) gửi kèm HUONG_DAN_SU_DUNG.md riêng (11/11/2026, người dùng: "thêm 1 bản hướng dẫn sử
    dụng khi đóng gói, viết bằng file md"): file nguồn có trong git, chỉ đúng file .bat của bản đó, không lệnh dòng lệnh hay đường dẫn mã
    nguồn (người nhận không có mã nguồn), và dặn giữ thư mục data khi cài bản mới."""
    da_git = subprocess.run(['git', 'ls-files', 'dong_goi/huong_dan'], cwd=ROOT, capture_output=True, text=True).stdout.split()
    for ten in (dg.TEN_GOC, dg.TEN_GOC_RA_SOAT, dg.TEN_GOC_DOI_TEN):
        p = dg.huong_dan_goi(ten)
        assert p.parent == dg.HUONG_DAN and p.relative_to(ROOT).as_posix() in da_git
        s = p.read_text(encoding='utf-8')
        assert f'C:\\{ten}\\chay_giao_dien.bat' in s and f'{ten}_<ngày>_<mã>.zip' in s and 'PHIEN_BAN.txt' in s
        assert 'thư mục `data`' in s
        assert not any(k in s for k in ('python ', 'python\\', '-X utf8', 'scripts/', 'scripts\\', 'ui/', '.py')), ten
    assert sorted(p.name for p in dg.HUONG_DAN.iterdir()) == ['BaNin.md', 'BaNin_DoiTen.md', 'BaNin_RaSoat.md']


def test_huong_dan_goi_khop_giao_dien():
    """Nhãn nút / ô mà hướng dẫn trong gói nhắc phải có thật trên trang (đổi nhãn trang thì sửa luôn dong_goi/huong_dan/*.md);
    hướng dẫn nói GPU không cần cài gì vì gói Windows cài onnxruntime-directml (thu_vien_goi)."""
    doi_ten = dg.huong_dan_goi(dg.TEN_GOC_DOI_TEN).read_text(encoding='utf-8')
    trang = (ROOT / 'ui' / 'views' / '11_doi_ten_gcn.py').read_text(encoding='utf-8')
    for nhan in ('Chọn thư mục', 'Thư mục chứa PDF', 'Số luồng đọc song song', 'Nối -GCN vào tên', 'Đọc lại từ đầu', 'Máy này:',
                 'card màn hình (GPU, ', 'Xem trước', 'Nhật ký đọc mã', 'Kết quả đọc từng file', 'Nhật ký đổi tên'):
        assert nhan in doi_ten and nhan in trang, nhan
    lo_doi = (ROOT / 'scripts' / 'doi_ten_gcn.py').read_text(encoding='utf-8')
    for chu in ('file đang mở ở chương trình khác', '_trung', 'nhat_ky_doi_ten_'):
        assert chu in doi_ten and chu in lo_doi, chu
    ra_soat = dg.huong_dan_goi(dg.TEN_GOC_RA_SOAT).read_text(encoding='utf-8')
    for phim in ('Ctrl+Enter', 'Ctrl+Shift+Enter'):
        assert phim in ra_soat and phim in (ROOT / 'ui' / 'core' / 'ra_soat.py').read_text(encoding='utf-8')
    bat = (ROOT / 'chay_giao_dien.bat').read_text(encoding='utf-8')
    for s in (doi_ten, ra_soat, dg.huong_dan_goi(dg.TEN_GOC).read_text(encoding='utf-8')):
        assert 'Máy chủ tiếp nhận đã tắt' not in s or 'Máy chủ tiếp nhận đã tắt' in bat
        assert '*Khởi động cùng Windows*' not in s or 'Khởi động cùng Windows' in bat
    for s in (doi_ten, dg.huong_dan_goi(dg.TEN_GOC).read_text(encoding='utf-8')):
        assert 'không cần cài hay cấu hình gì' in s
    assert dg.thu_vien_goi('onnxruntime>=1.20\n', '')[0] == ['onnxruntime-directml>=1.20']


def test_ban_chi_doi_ten_chi_chay_test_trang_do():
    """Bản --chi-doi-ten (11/11/2026, người dùng: "tôi chỉ cần đóng gói phần doi_ten_gcn thôi"): bước kiểm [7] chỉ chạy test của trang
    Đổi tên + RapidOCR thay cho cả bộ 35–40 phút; các file đó phải có thật (đổi tên file test thì sửa TEST_CHI_DOI_TEN)."""
    assert dg.TEST_CHI_DOI_TEN and all((ROOT / f).is_file() for f in dg.TEST_CHI_DOI_TEN)
    assert {'tests/test_doi_ten_gcn.py', 'tests/test_doi_ten_gcn_ui.py', 'tests/test_toa_do.py'} <= set(dg.TEST_CHI_DOI_TEN)
