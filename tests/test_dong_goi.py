"""dong_goi/dong_goi.py: chọn file vào gói, phần biến đổi mã (vỏ script, kiểm vỏ) và bản phát hành không có phần quản trị
(config.BAN_PHAT_HANH: ẩn trang Quản trị kho và câu Hỏi đáp của quản trị, mặc định chế độ kho Drive — trừ gói chế độ máy, config.GOI_CHE_DO_MAY). Không chạy Nuitka."""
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
    ds = ['scripts/config.py', 'scripts/kho/kho.py', 'scripts/kho_thu_song.py', 'ui/api/ung_dung.py', 'tests/test_x.py', 'docs/a.md',
          'README.md', 'data/README.md', 'data/templates/word/Mẫu đất ở.docx', 'chay_giao_dien.bat', 'docs/HUONG_DAN_SU_DUNG.md',
          'dong_goi/dong_goi.py', 'requirements.txt', 'ui/api/routers/quan_tri_kho.py', 'ui/core/quan_tri_kho.py',
          'scripts/kho_chia_se.py', 'scripts/kho_nhan_so_huu.py', 'scripts/kho_chuyen_len.py', 'scripts/kho_keo_ve.py',
          'scripts/kho_dang_nhap.py', 'ui/api/routers/huong_dan.py']
    assert dg.chon_file(ds) == ['chay_giao_dien.bat', 'data/templates/word/Mẫu đất ở.docx', 'scripts/config.py', 'scripts/kho/kho.py',
                                'scripts/kho_dang_nhap.py', 'ui/api/routers/huong_dan.py',
                                'ui/api/ung_dung.py']      # phần quản trị và HUONG_DAN_SU_DUNG.md không vào gói
    assert all((ROOT / f).is_file() for f in dg.QUAN_TRI)      # đổi tên file quản trị thì phải sửa QUAN_TRI


def test_chon_file_giao_dien_vue_chi_ban_dung():
    """ui/web/: không file nào theo danh sách git — nguồn .vue / .ts, package.json, test Vitest không vào gói; bản dựng ui/web/dist/ chép
    riêng từ đĩa sau khi kiểm dấu nguồn (kiem_dist)."""
    ds = ['ui/web/dist/index.html', 'ui/web/dist/assets/index-abc.js', 'ui/web/src/App.vue', 'ui/web/src/main.ts',
          'ui/web/package.json', 'ui/web/tests/ra-soat.test.ts', 'ui/api/ung_dung.py']
    assert dg.chon_file(ds) == ['ui/api/ung_dung.py']


def _web_gia(goc):
    web = goc / 'web'
    (web / 'src' / 'pages').mkdir(parents=True)
    (web / 'src' / 'main.ts').write_bytes(b'console.log(1)\r\n')
    (web / 'src' / 'pages' / 'a.vue').write_text('<template>A</template>', encoding='utf-8')
    (web / 'src' / 'route-map.d.ts').write_text('// tự sinh', encoding='utf-8')
    for f in dg.DAU_FILE_GOC:
        (web / f).write_text(f, encoding='utf-8')
    (web / 'dist').mkdir()
    (web / 'dist' / 'index.html').write_text('<div id="app">', encoding='utf-8')
    return web


def test_kiem_dist_dau_nguon(tmp_path):
    """Gói chỉ nhận bản dựng ui/web/dist ứng đúng nguồn hiện tại (dist/dau_nguon.txt do npm run build ghi = dấu nguồn tính lại):
    thiếu dấu (dist dựng bằng cấu hình cũ), nguồn sửa sau lần dựng → câu lỗi; route-map.d.ts tự sinh và kiểu xuống dòng không tính."""
    web = _web_gia(tmp_path)
    assert 'không có dau_nguon.txt' in dg.kiem_dist(web)
    (web / 'dist' / dg.DAU_NGUON).write_text(dg.dau_nguon_web(web) + '\n', encoding='utf-8')
    assert dg.kiem_dist(web) == ''
    (web / 'src' / 'route-map.d.ts').write_text('// sinh lại khác', encoding='utf-8')
    (web / 'src' / 'main.ts').write_bytes(b'console.log(1)\n')                       # chỉ đổi CRLF → LF
    assert dg.kiem_dist(web) == ''
    (web / 'src' / 'pages' / 'a.vue').write_text('<template>B</template>', encoding='utf-8')
    assert 'không khớp nguồn' in dg.kiem_dist(web)
    (web / 'dist' / 'index.html').unlink()
    assert 'chưa có bản dựng' in dg.kiem_dist(web)


@pytest.mark.ma_nguon
def test_dau_nguon_python_khop_node():
    """dau_nguon_web (Python, dong_goi) và dauNguon (ui/web/dau-nguon.mjs, vite.config.ts ghi vào dist) tính cùng một dấu trên ui/web."""
    import shutil
    import subprocess
    node = shutil.which('node')
    if not node:
        pytest.skip('máy không có Node')
    r = subprocess.run([node, str(ROOT / 'ui' / 'web' / 'dau-nguon.mjs')], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    assert r.stdout.strip() == dg.dau_nguon_web(ROOT / 'ui' / 'web')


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


def test_goi_che_do_may(monkeypatch, tmp_path):
    """Gói chế độ máy (dong_goi --che-do may, mặc định từ 14/11/2026 — gói kho Drive chặn Tiếp nhận, mã QR điện thoại, Tiến độ, Báo cáo
    ngày): dòng dấu dong_goi ghi là chữ config tìm, không lẫn dấu ba bản kia; bật thì máy không đặt gì chạy local, biến KHO_BACKEND hay
    data/cau_hinh.json["kho"] vẫn đè (quản trị chuyển máy đó sang kho Drive được). Mặc định --che-do là may."""
    import config
    import kho
    dau = (config.DAU_CHE_DO_MAY, config.DAU_KHONG_OCR, config.DAU_CHI_RA_SOAT, config.DAU_CHI_DOI_TEN)
    assert dg.DAU_CHE_DO_MAY == config.DAU_CHE_DO_MAY and not any(a in b for a in dau for b in dau if a is not b)
    assert dg.CHE_DO_GOI[0] == 'may' and not config.GOI_CHE_DO_MAY      # cây mã nguồn không có PHIEN_BAN.txt
    monkeypatch.delenv(config.KHO_BACKEND_ENV, raising=False)
    monkeypatch.setattr(config, 'CAU_HINH_FILE', tmp_path / 'khong_co.json')
    monkeypatch.setattr(config, 'BAN_PHAT_HANH', True)
    monkeypatch.setattr(config, 'GOI_CHE_DO_MAY', True)
    assert (kho.che_do(), kho.nguon_che_do()) == ('local', 'mac_dinh')
    monkeypatch.setattr(config, 'KHONG_OCR', True)                    # bản không chạy OCR cũng theo dấu chế độ
    assert kho.che_do() == 'local'
    monkeypatch.setenv(config.KHO_BACKEND_ENV, 'drive')
    assert (kho.che_do(), kho.nguon_che_do()) == ('drive', 'bien')    # biến môi trường vẫn đè
    monkeypatch.delenv(config.KHO_BACKEND_ENV)
    (tmp_path / 'cau_hinh.json').write_text('{"kho": "drive"}', encoding='utf-8')
    monkeypatch.setattr(config, 'CAU_HINH_FILE', tmp_path / 'cau_hinh.json')
    assert (kho.che_do(), kho.nguon_che_do()) == ('drive', 'cau_hinh')
    for ten in (dg.TEN_GOC, dg.TEN_GOC_KHONG_OCR):                     # hướng dẫn gửi kèm viết theo chế độ máy, nhắc bản kho Drive
        hd = dg.huong_dan_goi(ten).read_text(encoding='utf-8')
        assert config.DAU_CHE_DO_MAY in hd and 'Tiếp nhận' in hd and 'tường lửa' in hd, ten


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
    assert 'Máy quản trị — nhóm Kho Drive của trang Quản trị' not in md and 'Nhóm Kho Drive của trang Quản trị là gì' not in md and '## 3b.' in md
    day_du = hd.noi_dung()
    assert 'Máy quản trị — nhóm Kho Drive của trang Quản trị' in day_du and 'Nhóm Kho Drive của trang Quản trị là gì' in day_du
    # 13/11/2026: tải / đọc .dgn là mục Bộ bản đồ của trang Quản trị — đoạn "bộ bản đồ trên kho" của mục 3b và ba câu Hỏi đáp về đọc .dgn
    # chỉ có ở bản của quản trị viên; nhóm Bản đồ của Hỏi đáp vẫn còn câu cho người dùng gói
    for chi_quan_tri in ('Quản trị viên — bộ bản đồ trên kho', 'Đọc file .dgn bản đồ thế nào?', 'Chép file .dgn thẳng lên Drive'):
        assert chi_quan_tri in day_du and chi_quan_tri not in md, chi_quan_tri
    assert 'Tờ bản đồ tải lên theo phường hay theo tổ dân phố?' in md


def test_script_that_bien_doi_duoc():
    """Quy ước để đóng gói được (docs/bao-tri.md): mọi script có khối __main__ chỉ gọi main()."""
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


@pytest.mark.ma_nguon
def test_khong_dict_fromkeys_bieu_thuc_sinh():
    """Nuitka 4.3.1 (bản dựng gói) làm sập cả tiến trình (access violation) khi dict.fromkeys(<biểu thức sinh>) mà biểu thức sinh ném lỗi —
    11/11/2026: POST /api/quan-tri-ban-do/doc với tên file sai làm chết máy chủ của gói thay vì trả 422. Mã phát hành viết dict.fromkeys([...])
    (docs/bao-tri.md mục 8)."""
    import ast
    sai = []
    for p in sorted(list((ROOT / 'scripts').rglob('*.py')) + list((ROOT / 'ui').rglob('*.py'))):
        for n in ast.walk(ast.parse(p.read_text(encoding='utf-8'))):
            if (isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == 'fromkeys' and n.args
                    and (isinstance(n.args[0], ast.GeneratorExp)          # biểu thức sinh, hay iterator lười map / filter / iter / zip…
                         or (isinstance(n.args[0], ast.Call) and isinstance(n.args[0].func, ast.Name)
                             and n.args[0].func.id in ('map', 'filter', 'iter', 'zip', 'reversed', 'enumerate')))):
                sai.append(f'{p.relative_to(ROOT).as_posix()}:{n.lineno}')
    assert not sai, sai


def test_kiem_vo(tmp_path):
    (tmp_path / 'scripts').mkdir()
    (tmp_path / 'scripts' / 'a.py').write_text(dg.vo_script('a', 'main()'), encoding='utf-8')
    (tmp_path / 'ui').mkdir()
    (tmp_path / 'ui' / 'x.py').write_text(dg.vo_script('x', 'sys.exit(main())'), encoding='utf-8')
    (tmp_path / 'python' / 'Lib').mkdir(parents=True)
    (tmp_path / 'python' / 'Lib' / 'os.py').write_text('def f():\n    pass\n', encoding='utf-8')     # thư viện của Python: bỏ qua
    assert dg.kiem_vo(tmp_path) == []
    (tmp_path / 'scripts' / 'b.py').write_text('def lo():\n    return 1\n', encoding='utf-8')
    (tmp_path / 'c.py').write_text('x = 1\n' * 20, encoding='utf-8')
    assert dg.kiem_vo(tmp_path) == ['c.py', 'scripts/b.py']


# ---------------------------------------------------------------- bản chỉ Rà soát OCR (--chi-ra-soat, 01/11/2026)
def test_chon_file_khong_kem_quan_ly_ban_do():
    """13/11/2026 (người dùng: quản lý bản đồ "chỉ quản trị viên"): xuat_ban_do_ngam.bat và router quản lý bản đồ không vào gói nào (trước
    đó chỉ bản --chi-ra-soat / --chi-doi-ten bỏ file .bat); router xem bản đồ + quy chủ vẫn vào."""
    ds = ['chay_giao_dien.bat', 'xuat_ban_do_ngam.bat', 'ui/api/routers/ra_soat_ocr.py', 'ui/api/routers/ban_do.py',
          'ui/api/routers/quan_tri_ban_do.py']
    assert dg.chon_file(ds) == ['chay_giao_dien.bat', 'ui/api/routers/ban_do.py', 'ui/api/routers/ra_soat_ocr.py']
    assert (ROOT / 'xuat_ban_do_ngam.bat').is_file() and all((ROOT / f).is_file() for f in dg.QUAN_TRI)
    assert '/api/quan-tri-ban-do' in dg.DAU_QUAN_TRI_WEB


def test_chon_file_khong_kem_dong_goi():
    """14/11/2026: mục Đóng gói của trang Quản trị (router chạy chính script này) không vào gói nào."""
    ds = ['ui/api/routers/quan_tri_dong_goi.py', 'ui/api/routers/ra_soat_ocr.py']
    assert dg.chon_file(ds) == ['ui/api/routers/ra_soat_ocr.py']
    assert '/api/quan-tri-dong-goi' in dg.DAU_QUAN_TRI_WEB


def test_chon_file_mac():
    """Gói Windows chạy .bat, gói macOS chạy chay_giao_dien.command (02/11/2026)."""
    ds = ['chay_giao_dien.bat', 'xuat_ban_do_ngam.bat', 'chay_giao_dien.command', 'ui/api/routers/ra_soat_ocr.py']
    assert dg.chon_file(ds) == ['chay_giao_dien.bat', 'ui/api/routers/ra_soat_ocr.py']
    assert dg.chon_file(ds, mac=True) == ['chay_giao_dien.command', 'ui/api/routers/ra_soat_ocr.py']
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
    # biểu tượng khay = logo chữ T của app (13/11/2026); bản dựng chưa có favicon.ico thì vẫn lấy biểu tượng Python như trước
    assert r"Join-Path $goc 'ui\web\dist\favicon.ico'" in ps and 'ExtractAssociatedIcon($exe)' in ps
    assert 'Streamlit' not in ps and '_stcore' not in t                                                   # không còn chốt Streamlit cũ
    assert 'may_chu_tiep_nhan.py' in cmd and 'may_chu_tiep_nhan.py' in ps and 'tiep_nhan.log' in cmd and 'tiep_nhan.log' in ps
    # máy chủ tiếp nhận nay nghe HTTPS chứng chỉ tự ký (12/11/2026): khay chỉ thử nối TCP tới cổng, không Invoke-WebRequest (không tin chứng chỉ)
    assert str(config.MAY_CHU_CONG) in t and f'$cong_tn = {config.MAY_CHU_CONG}' in ps and "Net.Sockets.TcpClient" in ps
    assert "$c.Connect('127.0.0.1', $cong_tn)" in ps and f'http://127.0.0.1:{config.MAY_CHU_CONG}' not in t
    assert '$proc_tn' in ps and re.search(r"taskkill\.exe' \"/PID \$\(\$proc_tn\.Id\) /T /F\"", ps)
    assert "Items.Add('Mở nhật ký tiếp nhận')" in ps and '$proc_tn.HasExited' in ps
    # khay.log: mỗi lần chạy một file mới nhưng giữ hai lần chạy trước (12/11/2026) — mở lại sau khi hỏng không mất nhật ký của lần hỏng
    assert r"$log1 = $log -replace '\.log$', '.1.log'" in ps and r"($log -replace '\.log$', '.2.log') -Force" in ps
    assert ps.index('Move-Item -LiteralPath $log -Destination $log1 -Force') < ps.index('$lenh = ')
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


def test_chon_file_chi_doi_ten():
    """Bản chỉ Đổi tên theo mã GCN (--chi-doi-ten, 10/11/2026): không máy chủ tiếp nhận nên không kèm file mở cổng của nó; mã vẫn đủ
    như bản đầy đủ (dấu trong PHIEN_BAN.txt quyết định app chỉ có một trang)."""
    ds = ['chay_giao_dien.bat', 'mo_cong_tiep_nhan.ps1', 'ui/api/routers/doi_ten_gcn.py', 'scripts/doi_ten_gcn.py']
    assert dg.chon_file(ds) == sorted(ds)
    assert dg.chon_file(ds, chi_doi_ten=True) == ['chay_giao_dien.bat', 'scripts/doi_ten_gcn.py', 'ui/api/routers/doi_ten_gcn.py']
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
    """Mỗi bản (BaNin / BaNin_RaSoat / BaNin_DoiTen / BaNin_KhongOCR) gửi kèm HUONG_DAN_SU_DUNG.md riêng (11/11/2026, người dùng: "thêm 1 bản hướng dẫn sử
    dụng khi đóng gói, viết bằng file md"): file nguồn có trong git, chỉ đúng file .bat của bản đó, không lệnh dòng lệnh hay đường dẫn mã
    nguồn (người nhận không có mã nguồn), và dặn giữ thư mục data khi cài bản mới."""
    da_git = subprocess.run(['git', 'ls-files', 'dong_goi/huong_dan'], cwd=ROOT, capture_output=True, text=True).stdout.split()
    for ten in (dg.TEN_GOC, dg.TEN_GOC_RA_SOAT, dg.TEN_GOC_DOI_TEN, dg.TEN_GOC_KHONG_OCR):
        p = dg.huong_dan_goi(ten)
        assert p.parent == dg.HUONG_DAN and p.relative_to(ROOT).as_posix() in da_git
        s = p.read_text(encoding='utf-8')
        assert f'C:\\{ten}\\chay_giao_dien.bat' in s and f'{ten}_<ngày>_<mã>.zip' in s and 'PHIEN_BAN.txt' in s
        assert 'thư mục `data`' in s
        assert not any(k in s for k in ('python ', 'python\\', '-X utf8', 'scripts/', 'scripts\\', 'ui/', '.py')), ten
    assert sorted(p.name for p in dg.HUONG_DAN.iterdir()) == ['BaNin.md', 'BaNin_DoiTen.md', 'BaNin_KhongOCR.md', 'BaNin_RaSoat.md']


def test_huong_dan_goi_khop_giao_dien():
    """Nhãn nút / ô mà hướng dẫn trong gói nhắc phải có thật trên trang (đổi nhãn trang thì sửa luôn dong_goi/huong_dan/*.md);
    hướng dẫn nói GPU không cần cài gì vì gói Windows cài onnxruntime-directml (thu_vien_goi)."""
    doi_ten = dg.huong_dan_goi(dg.TEN_GOC_DOI_TEN).read_text(encoding='utf-8')
    trang = ((ROOT / 'ui' / 'web' / 'src' / 'pages' / 'doi_ten_gcn.vue').read_text(encoding='utf-8')     # giao diện Vue + máy chủ
             + (ROOT / 'ui' / 'api' / 'routers' / 'doi_ten_gcn.py').read_text(encoding='utf-8'))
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
    assert dg.TEST_CHI_DOI_TEN and all((ROOT / f.split('::')[0]).is_file() for f in dg.TEST_CHI_DOI_TEN)
    assert {'tests/test_doi_ten_gcn.py', 'tests/api/test_api_doi_ten_gcn.py', 'tests/test_toa_do.py'} <= set(dg.TEST_CHI_DOI_TEN)


def test_ban_khong_ocr(monkeypatch):
    """Bản không chạy OCR (--khong-ocr, 11/11/2026 — người dùng: "đóng gói 1 version có đủ, trừ doi_ten_gcn và Bước 4 — OCR hồ sơ quét. Nhất
    định có bước 5"): dòng dấu dong_goi ghi là chữ config tìm, không lẫn dấu hai bản một trang; file vào gói như bản đầy đủ, thư mục gốc
    riêng; bật cờ thì không có trang Đổi tên theo mã GCN, luồng OCR chỉ còn Bước 5, chế độ kho như bản đầy đủ (không dấu chế độ máy → Drive)."""
    import config
    import kho
    from api import trang
    from core import commands
    dau = (config.DAU_KHONG_OCR, config.DAU_CHI_RA_SOAT, config.DAU_CHI_DOI_TEN)
    assert dg.DAU_KHONG_OCR == config.DAU_KHONG_OCR and not any(a in b for a in dau for b in dau if a is not b)
    assert dg.TEN_GOC_KHONG_OCR not in (dg.TEN_GOC, dg.TEN_GOC_RA_SOAT, dg.TEN_GOC_DOI_TEN)
    du = ['luong_excel', 'ra_soat_ocr', 'ban_do', 'huong_dan', 'luong_ocr']
    assert dg.kiem_trang(du, khong_ocr=True) == '' and dg.kiem_trang(du + ['doi_ten_gcn']) == ''
    assert 'Đổi tên theo mã GCN' in dg.kiem_trang(du + ['doi_ten_gcn'], khong_ocr=True)
    assert 'Bước 5' in dg.kiem_trang(du[:-1], khong_ocr=True)
    assert commands.buoc_cua('ocr') == (4, 5) and commands.buoc_ke(4, 'ocr') == 5 and 'doi_ten_gcn' in trang.ma_trong_ban()
    monkeypatch.setattr(config, 'BAN_PHAT_HANH', True)
    monkeypatch.setattr(config, 'KHONG_OCR', True)
    monkeypatch.delenv(config.KHO_BACKEND_ENV, raising=False)
    monkeypatch.setattr(config, 'CAU_HINH_FILE', ROOT / 'khong_co' / 'cau_hinh.json')
    assert kho.che_do() == 'drive'
    co = trang.ma_trong_ban()
    assert 'doi_ten_gcn' not in co and 'quan_tri' not in co and {'luong_ocr', 'ra_soat_ocr', 'tiep_nhan', 'nhap_don'} <= set(co)
    assert not trang.module_duoc_gan('doi_ten_gcn') and trang.module_duoc_gan('luong_ocr')
    assert commands.buoc_cua('ocr') == (5,) and commands.buoc_ke(4, 'ocr') is None and commands.buoc_cua('excel') == (0, 1, 2, 3)
    hd = dg.huong_dan_goi(dg.TEN_GOC_KHONG_OCR).read_text(encoding='utf-8')
    assert commands.STAGES[5][1] in hd and '**Đổi tên theo mã GCN** —' not in hd and 'Bước 4 OCR hồ sơ →' not in hd
    assert "'Chuyển vào thư mục quét'" in (ROOT / 'ui' / 'web' / 'src' / 'pages' / 'tiep_nhan.vue').read_text(encoding='utf-8')
    assert '**Chuyển vào thư mục quét**' in hd and 'không cần cài hay cấu hình gì' in hd


def test_constraints_ghim_moi_goi_cua_requirements():
    """constraints.txt (12/11/2026): mỗi dòng ghim đúng một bản `==`, không gói nào hai dòng, và mọi gói của requirements.txt đều có
    bản ghim thỏa sàn của nó — thêm thư viện vào requirements.txt mà quên ghim, hay nâng sàn quá bản ghim, thì đỏ."""
    from packaging.requirements import Requirement
    from packaging.utils import canonicalize_name

    def doc(ten):
        dong = (d.split('#')[0].strip() for d in (ROOT / ten).read_text(encoding='utf-8').splitlines())
        return [Requirement(d) for d in dong if d]

    ghim = {}
    for r in doc('constraints.txt'):
        ten = canonicalize_name(r.name)
        assert len(r.specifier) == 1 and next(iter(r.specifier)).operator == '==' and ten not in ghim, f'constraints.txt: {r}'
        ghim[ten] = next(iter(r.specifier)).version
    sai = [str(r) for r in doc('requirements.txt') if not r.specifier.contains(ghim.get(canonicalize_name(r.name), '0'))]
    assert not sai, f'requirements.txt có gói chưa ghim (hoặc sàn cao hơn bản ghim) trong constraints.txt: {sai}'


# ---------------------------------------------------------------- trang Quản trị địa bàn không vào gói, cấu hình địa bàn kèm gói (12/11/2026)
def test_quan_tri_dia_ban_khong_vao_goi():
    """Người dùng 12/11/2026: "trang này quản trị viên dùng, đóng gói cho user không bao giờ gửi kèm" — router và phần thuần Python của
    trang nằm trong QUAN_TRI; danh sách trang của gói có trang đó thì bước kiểm báo lỗi."""
    assert {'ui/api/routers/quan_tri_dia_ban.py', 'ui/core/quan_tri_dia_ban.py'} <= dg.QUAN_TRI
    ds = ['ui/api/routers/quan_tri_dia_ban.py', 'ui/core/quan_tri_dia_ban.py', 'ui/api/routers/ngu_canh.py', 'ui/api/routers/vo.py']
    assert dg.chon_file(ds) == ['ui/api/routers/ngu_canh.py', 'ui/api/routers/vo.py']      # chọn địa bàn / thôn vẫn vào gói
    du = ['tien_do', 'luong_excel', 'so_theo_doi', 'ban_do', 'luong_ocr', 'ra_soat_ocr', 'huong_dan']
    assert dg.kiem_trang(du) == '' and 'không có trang Quản trị' in dg.kiem_trang(du + ['quan_tri'])


def _dist_gia(tmp_path, than_trang, them=()):
    dist = tmp_path / 'dist'
    (dist / 'assets').mkdir(parents=True)
    (dist / 'index.html').write_text('<div id="app"></div>', encoding='utf-8')
    (dist / 'assets' / 'index-abc.js').write_text('const m=["assets/quan_tri-x1.js","assets/quan_tri-x2.css"];', encoding='utf-8')
    (dist / 'assets' / 'quan_tri-x1.js').write_text(than_trang, encoding='utf-8')
    (dist / 'assets' / 'quan_tri-x2.css').write_text('.gtdd-qt{display:flex}', encoding='utf-8')
    for ten, than in them:
        (dist / 'assets' / ten).write_text(than, encoding='utf-8')
    return dist


def test_bo_trang_quan_tri_web_thay_chunk_bang_vo(tmp_path):
    """Chunk của trang trong bản dựng Vue của gói thành vỏ rỗng (tên file giữ nguyên để bảng nạp chunk của index không trỏ vào file
    thiếu); chunk xuất thêm thứ khác, hay file khác còn mã của trang → dừng đóng gói."""
    trang = 'import{a}from"./index-abc.js";const E={setup(){fetch(`/api/quan-tri-dia-ban/tong-quan`)}};export{E as default};'
    dist = _dist_gia(tmp_path, trang)
    assert dg.bo_trang_quan_tri_web(dist) == ['quan_tri-x1.js', 'quan_tri-x2.css']
    assert (dist / 'assets' / 'quan_tri-x1.js').read_text(encoding='utf-8') == dg.VO_TRANG_JS
    assert (dist / 'assets' / 'quan_tri-x2.css').read_text(encoding='utf-8') == ''
    assert 'quan_tri-x1.js' in (dist / 'assets' / 'index-abc.js').read_text(encoding='utf-8')      # file khác không đổi
    with pytest.raises(dg.LoiDongGoi, match='không chỉ xuất thành phần trang'):
        dg.bo_trang_quan_tri_web(_dist_gia(tmp_path / 'a', trang.replace('export{E as default}', 'export{E as default,a as t}')))
    with pytest.raises(dg.LoiDongGoi, match='còn mã trang quản trị .* assets/khac-1.js'):
        dg.bo_trang_quan_tri_web(_dist_gia(tmp_path / 'b', trang, [('khac-1.js', 'fetch("/api/quan-tri-dia-ban/thon")')]))
    with pytest.raises(dg.LoiDongGoi, match='còn mã trang quản trị .* assets/khac-2.js'):                 # 13/11/2026: cả phần Kho Drive
        dg.bo_trang_quan_tri_web(_dist_gia(tmp_path / 'b2', trang, [('khac-2.js', 'fetch("/api/quan-tri-kho/tom-tat")')]))
    (tmp_path / 'c' / 'assets').mkdir(parents=True)
    with pytest.raises(dg.LoiDongGoi, match='không có chunk quan_tri-'):
        dg.bo_trang_quan_tri_web(tmp_path / 'c')


@pytest.mark.ma_nguon
def test_ma_trang_quan_tri_chi_trang_do_dung():
    """Để chunk của trang chỉ xuất thành phần trang (thay được bằng vỏ khi đóng gói): thành phần và logic trong
    ui/web/src/components/quan_tri_dia_ban/ và components/quan_tri_kho/ chỉ trang quan_tri.vue (và chính chúng) import; đường dẫn
    /api/quan-tri-dia-ban, /api/quan-tri-kho chỉ có ở trang đó và hai thư mục đó. Hai trang cũ không còn file trang riêng."""
    src = ROOT / 'ui' / 'web' / 'src'
    rieng = [src / 'components' / 'quan_tri_dia_ban', src / 'components' / 'quan_tri_kho']
    trang = src / 'pages' / 'quan_tri.vue'
    assert all(d.is_dir() for d in rieng) and trang.is_file()
    assert not (src / 'pages' / 'quan_tri_dia_ban.vue').exists() and not (src / 'pages' / 'quan_tri_kho.vue').exists()
    sai = []
    for f in sorted(src.rglob('*')):
        if not f.is_file() or f.suffix not in ('.vue', '.ts') or any(d in f.parents for d in rieng) or f == trang:
            continue
        s = f.read_text(encoding='utf-8')
        if any(x in s for x in ('components/quan_tri_dia_ban/', 'components/quan_tri_kho/', '/api/quan-tri-dia-ban', '/api/quan-tri-kho')):
            sai.append(f.relative_to(ROOT).as_posix())
    assert not sai, f'file ngoài trang Quản trị dùng mã / API của trang: {sai}'


def test_chep_cau_hinh_dia_ban_kem_goi(tmp_path):
    """--dia-ban: dia_ban.json + thon.json của từng địa bàn vào <gói>/cau_hinh_dia_ban/<tỉnh>/<xã>/ (người dùng chốt 12/11/2026 "kèm sẵn
    trong gói"); mặc định mọi địa bàn trong data/; địa bàn chưa khai gì vẫn có dia_ban.json rỗng; file hỏng / địa bàn lạ → dừng."""
    import json
    data, goi = tmp_path / 'data', tmp_path / 'goi'
    for db in ('bac_ninh/cam_ly', 'bac_ninh/trong', '_cu_/bac_ninh/cu_1', 'templates/word'):
        (data / db / 'dau_vao').mkdir(parents=True)
    (data / 'bac_ninh' / 'khong_phai').mkdir()                                  # không có dau_vao: không phải địa bàn
    (data / 'bac_ninh' / 'cam_ly' / 'dia_ban.json').write_text('{"ma_xa": "07519"}', encoding='utf-8')
    (data / 'bac_ninh' / 'cam_ly' / 'thon.json').write_text('{"thon": ["An Đức"]}', encoding='utf-8')
    (data / 'bac_ninh' / 'cam_ly' / 'README.md').write_text('x', encoding='utf-8')
    assert dg.dia_ban_co(data) == ['bac_ninh/cam_ly', 'bac_ninh/trong']
    assert dg.chep_cau_hinh_dia_ban(data, goi) == [('bac_ninh/cam_ly', ['dia_ban.json', 'thon.json']), ('bac_ninh/trong', [])]
    kem = goi / dg.CAU_HINH_GOI
    assert sorted(f.relative_to(kem).as_posix() for f in kem.rglob('*') if f.is_file()) == [
        'bac_ninh/cam_ly/dia_ban.json', 'bac_ninh/cam_ly/thon.json', 'bac_ninh/trong/dia_ban.json']
    assert json.loads((kem / 'bac_ninh' / 'cam_ly' / 'thon.json').read_text(encoding='utf-8')) == {'thon': ['An Đức']}
    assert (kem / 'bac_ninh' / 'trong' / 'dia_ban.json').read_text(encoding='utf-8') == '{}'
    assert dg.chep_cau_hinh_dia_ban(data, tmp_path / 'g2', ' bac_ninh\\cam_ly ') == [('bac_ninh/cam_ly', ['dia_ban.json', 'thon.json'])]
    assert dg.chep_cau_hinh_dia_ban(data, tmp_path / 'g3', 'Khong') == [] and not (tmp_path / 'g3').exists()
    with pytest.raises(dg.LoiDongGoi, match='không có trong data/: x/y'):
        dg.chep_cau_hinh_dia_ban(data, tmp_path / 'g4', 'bac_ninh/cam_ly,x/y')
    (data / 'bac_ninh' / 'cam_ly' / 'thon.json').write_text('{"thon": [', encoding='utf-8')
    with pytest.raises(dg.LoiDongGoi, match='bac_ninh/cam_ly/thon.json hỏng'):
        dg.chep_cau_hinh_dia_ban(data, tmp_path / 'g5')
    import config
    assert dg.CAU_HINH_GOI == config.CAU_HINH_GOI_DIR and dg.TEP_CAU_HINH == (config.DIA_BAN_FILE, config.THON_FILE)


def test_thu_muc_dung_trong_du_an(tmp_path):
    """Thư mục dựng mặc định .dong_goi/ trong thư mục dự án, git bỏ qua (13/11/2026, người dùng: "sao đóng gói vẫn để trong ổ c, hãy để
    vào thư mục dự án"); duong_ngan tạo thư mục rồi trả đường dẫn tuyệt đối trỏ đúng nó — trên Windows là tên ngắn 8.3, phần có dấu thành
    không dấu (ổ không tạo tên ngắn thì trả nguyên)."""
    assert subprocess.run(['git', 'check-ignore', '-q', f'{dg.THU_MUC_DUNG}/BaNin/scripts/x.pyd'], cwd=ROOT).returncode == 0
    d = tmp_path / 'Bá Nin Land' / 'dựng'
    n = dg.duong_ngan(d)
    assert d.is_dir() and n.is_absolute() and n.samefile(d)
    assert n == d or str(n).isascii()
