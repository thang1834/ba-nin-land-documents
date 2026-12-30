"""Lệnh Rust `banin` (rust/crates/banin) thay script Python: cách chọn bản (scripts/lenh_rust.py, lớp bọc nhường bản Python), và `banin buoc-0`,
`banin tinh-trang` in từng dòng, trả mã thoát như scripts/0_kiem_tra.py, scripts/tinh_trang.py trên cùng cây dữ liệu giả. `banin buoc-1` /
`buoc-2` so cả lệnh ở tests/so_buoc/ (BANIN_LENH_RUST_TEP, BANIN_SO_BUOC=1,2); ở đây chỉ ca nhường.

Phần cần nhị phân bỏ qua khi chưa dựng (`cargo build --release -p banin` trong rust/)."""

import ctypes
import os
import re
import shutil
import subprocess
import sys
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import openpyxl
import pytest

import config
import lenh_rust
from test_cau_hinh_rust import DB, _cay, _pdf, _so_theo_doi, bieu_1, ghi
from test_stage1 import make_tdp

GOC = Path(__file__).resolve().parents[1]
TEN = 'banin.exe' if os.name == 'nt' else 'banin'
SCRIPT = {'buoc-0': '0_kiem_tra.py', 'buoc-1': '1_process_land_data.py', 'tinh-trang': 'tinh_trang.py'}


def nhi_phan():
    ung = [os.environ.get(lenh_rust.ENV_FILE)]
    ung += [Path(g) / k / TEN for g in (os.environ.get('CARGO_TARGET_DIR'), GOC / 'rust' / 'target') if g for k in ('release', 'debug')]
    return next((str(u) for u in ung if u and os.path.isfile(u)), None)


can_nhi_phan = pytest.mark.skipif(nhi_phan() is None, reason='chưa dựng nhị phân banin (cargo build --release -p banin trong rust/)')


# ---------------------------------------------------------------- chọn bản
def test_chon_ban(monkeypatch, tmp_path, caplog):
    tep = tmp_path / TEN
    tep.write_bytes(b'')
    py = ['py', '-X', 'utf8', str(Path('scripts/0_kiem_tra.py')), '--dot', 'a b']

    def lenh(script='scripts/0_kiem_tra.py'):
        return lenh_rust.command(Path(script), ['--dot', 'a b'], 'py')
    monkeypatch.delenv(lenh_rust.ENV_NAME, raising=False)
    monkeypatch.setenv(lenh_rust.ENV_FILE, str(tep))
    assert lenh() == py and lenh_rust.command('x.py', [])[0] == sys.executable       # mặc định: Python
    for bat in ('buoc-0', ' buoc-1, buoc-0', 'tinh-trang buoc-0'):
        monkeypatch.setenv(lenh_rust.ENV_NAME, bat)
        assert lenh() == [str(tep), 'buoc-0', '--dot', 'a b']
        assert lenh('scripts/5_export_ocr_report.py')[0] == 'py'                  # buoc-5 chưa bật
    monkeypatch.setenv(lenh_rust.ENV_NAME, 'buoc-1, buoc-0')                           # lệnh có thể nhường: qua lớp bọc
    b1 = Path('scripts/1_process_land_data.py')
    assert lenh_rust.command(b1, ['--moi', 'a b'], 'py') == ['py', '-X', 'utf8', str(Path(lenh_rust.__file__).resolve()), str(tep), 'buoc-1',
                                                          str(b1), '--moi', 'a b']
    monkeypatch.setenv(lenh_rust.ENV_NAME, 'buoc-5 buoc')
    assert lenh() == py
    # buoc-5 cũng qua lớp bọc
    assert lenh('scripts/5_export_ocr_report.py') == ['py', '-X', 'utf8', str(Path(lenh_rust.__file__).resolve()), str(tep), 'buoc-5',
                                                      str(Path('scripts/5_export_ocr_report.py')), '--dot', 'a b']
    monkeypatch.setenv(lenh_rust.ENV_NAME, 'buoc-0')
    monkeypatch.setenv(lenh_rust.ENV_FILE, str(tmp_path / 'khong_co'))
    assert lenh() == py and 'chạy bản Python' in caplog.text


def test_boc_nhuong(tmp_path):
    """Lớp bọc: nhị phân trả MA_NHUONG thì chạy script Python cùng tham số (mã thoát của script); mã khác giữ nguyên, không chạy script."""
    ra, script = tmp_path / 'ra.txt', tmp_path / 's.py'
    script.write_text(f'import os, sys\nopen({str(ra)!r}, "w", encoding="utf-8").write(" ".join(sys.argv[1:]) + "|" + os.environ.get("BANIN_PYTHON", ""))'
                      '\nsys.exit(3)\n', encoding='utf-8')
    nhuong = f'import sys; sys.exit({lenh_rust.CODE_YIELD})'
    assert lenh_rust.run_unwrap([sys.executable, '-c', str(script), nhuong]) == 3
    assert ra.read_text(encoding='utf-8') == nhuong + '|'                      # BANIN_PYTHON chỉ đặt cho nhị phân
    ra.unlink()
    assert lenh_rust.run_unwrap([sys.executable, '-c', str(script), 'import sys; sys.exit(4)']) == 4 and not ra.exists()


@can_nhi_phan
def test_bang_lenh_khop_nhi_phan():
    r = subprocess.run([nhi_phan(), '--help'], capture_output=True, text=True, encoding='utf-8', timeout=60)
    assert r.returncode == 0
    assert dict(re.findall(r'^  (\S+)\s+(?:scripts|trung_tam)/(?:\S+/)?(\S+)$', r.stdout, re.M)) == {v: k for k, v in lenh_rust.COMMAND.items()}
    assert subprocess.run([nhi_phan(), 'la'], capture_output=True, timeout=60).returncode == 2


# ---------------------------------------------------------------- cây giả
def cay(root):
    data = root / 'data'
    for db in (DB, 'bac_ninh/viet_yen'):
        (data / db / 'dau_vao').mkdir(parents=True)
    xa = data / DB
    ghi(xa / 'dia_ban.json', {'da_lam': {'file': 'x.xlsx', 'sheet': 'BIEU 01'}})
    ex = xa / 'dau_vao' / 'excel'
    ex.mkdir()
    make_tdp(ex / 'tdp.xlsx', [('1_1', 1, 1, 1, 'A', 'x', 100, 'ODT', None), ('1_2', 2, 1, 2, 'B', 'y', 200, 'LUC', 1), (None,) * 9])
    wb = openpyxl.load_workbook(ex / 'tdp.xlsx')
    wb.worksheets[0].insert_rows(1, 3)
    wb.save(ex / 'tdp_lech.xlsx')
    wb = openpyxl.Workbook()
    wb.active.title = 'Sheet lạ'
    wb.active.append(['a', None, 'Số tờ bản đồ', 'a'])
    wb.active.append(['Xã 2  cấp', 'Số tờ bản đồ', 'Số tờ bản đồ', None, 'b\nc'])
    wb.active.append([' ', 1, '', None])
    wb.save(ex / 'thieu_cot.xlsx')
    openpyxl.Workbook().save(ex / 'trong.xlsx')
    with zipfile.ZipFile(ex / 'trong.xlsx') as z, zipfile.ZipFile(ex / 'khong_wb.xlsx', 'w') as ra:      # gói thiếu xl/workbook.xml
        for m in z.namelist():
            if m != 'xl/workbook.xml':
                ra.writestr(m, z.read(m))
    (ex / 'hong.xlsx').write_bytes(b'khong phai xlsx')
    (ex / 'rong.xlsx').write_bytes(b'')
    bieu_1(ex / 'Bieu 1.xlsx')
    bieu_1(ex / 'Bieu cu.xlsx', 1, False, 'Sheet  khác')
    wb = openpyxl.Workbook()
    wb.active.title = 'BIEU 01'
    wb.active.append(['Số hiệu tờ trên bản đồ địa chính'])
    wb.save(ex / 'bieu_thieu.xlsx')
    # phiên đã có kết quả
    d = xa / 'dot'
    ghi(d / 'excel_co/phan_loai/PHAN_LOAI_DAT.xlsx', b'')
    ghi(d / 'excel_tam/phan_loai/x.tmp', b'')
    ghi(d / 'excel_tam/bieu_mau/_cu_1/a', b'')
    ghi(d / 'ocr_an_duc/manifest.json', {'don_vi': 'An Đức'})
    ghi(d / 'ocr_an_duc/tong_ket.json', {'ho_so_chua_xong': {'AA 00123456': 3, 'x': 1}})
    ghi(d / 'ocr_an_duc/Rà soát An Đức.xlsx', b'')
    ghi(d / 'ocr_an_duc/ho_so/AA 00123456/a.json', '{}')
    ghi(d / 'cu/ho_so/BB 00123456/a.json', '{}')
    ghi(d / 'ocr_xuan_dong/manifest.json', {'don_vi': 'Xuân Đông'})
    (d / 'bao_cao_co' / 'bao_cao').mkdir(parents=True)
    ghi(d / 'bao_cao_co/bao_cao/b.xlsx', b'')
    # hồ sơ quét
    q = xa / 'dau_vao/ho_so_quet'
    for dv in ('An Đức', 'Xuân Động'):
        for f in ('AA 00123456/AA 00123456 - GCN.pdf', 'AA 00123456/GT.pdf', 'BB 00123456/GCN 1.pdf', 'CC 111 - GCN.pdf', 'CC 111/CC 999 - GT.pdf'):
            _pdf(q / dv / f, 2)
        for f in ('sai.pdf', 'x-DDK.pdf', 'ghi chú.txt', 'goi.zip'):
            ghi(q / dv / f, b'x')
        _pdf(q / dv / 'DD 222 - GCN.pdf', 1, 'khoa')
        ghi(q / dv / 'EE 333 - GCN.pdf', b'')
        ghi(q / dv / 'FF 444 - GT.PDF', b'khong phai pdf')
        for i in range(10):
            ghi(q / dv / f'sai {i}.pdf', b'')
    (q / 'trong').mkdir()


XA = '{xa}'
EX = XA + '/dau_vao/excel/'
CA = [
    ['--luong', 'excel'],
    ['--luong', 'excel', '--moi', EX + 'tdp.xlsx', '--cu', EX + 'tdp_lech.xlsx', '--da-xu-ly', EX + 'Bieu 1.xlsx', '--dot', 'moi'],
    ['--luong=excel', '--moi', EX + 'thieu_cot.xlsx', '--cu', EX + 'trong.xlsx', '--da-xu-ly', EX + 'bieu_thieu.xlsx', '--phien', 'excel_co'],
    ['--luong', 'excel', '--moi', EX + 'hong.xlsx', '--cu', EX + 'rong.xlsx', '--da-xu-ly', EX + 'Bieu cu.xlsx', '--run-id', 'excel_tam', '--incoming', 'x'],
    ['--luong', 'excel', '--moi', EX + 'khong_wb.xlsx', '--da-xu-ly', EX + 'khong_wb.xlsx'],
    ['--luong', 'excel', '--moi', EX + './khong_co.xlsx', '--da-xu-ly', EX + 'Bieu cu.xlsx', '--da-xu-ly-sheet', ' sheet  khác', '--sap-xep'],
    ['--luong', 'excel', '--moi', EX + 'tdp.xlsx', '--da-xu-ly', EX + 'Bieu cu.xlsx', '--da-xu-ly-sheet', 'Sheet khác', '--dot', 'ocr_an_duc'],
    ['--luong', 'excel', '--moi', EX + 'tdp.xlsx', '--da-xu-ly', EX + 'Bieu 1.xlsx', '--da-xu-ly-sheet', '', '--batch-id', 'bao_cao_co'],
    ['--luong', 'ocr'],
    ['--luong', 'ocr', '--incoming', XA + '/khong_co', '--dot', 'ocr_an_duc', '--moi', 'x'],
    ['--luong', 'ocr', '--incoming', XA + '/dau_vao/ho_so_quet/An Đức/', '--dot', 'moi'],
    ['--luong', 'ocr', '--incoming', XA + '/dau_vao/ho_so_quet/trong', '--dot', 'cu'],
    ['--luong', 'ocr', '--incoming', XA + '/dau_vao/ho_so_quet/An Đức/goi.zip', '--sap-xep'],
    ['--luong', 'ocr', '--sap-xep', '--incoming', XA + '/dau_vao/ho_so_quet'],
    ['--don-vi', ' An  Đức '],
    ['--don-vi', 'An Đức', '--sap-xep'],
    ['--don-vi', 'Xuân Động'],
    ['--don-vi', 'Chưa có'],
    ['--don-vi', 'An Đức', '--dot', 'cu', '--incoming', XA + '/dau_vao/ho_so_quet/Xuân Động'],
    ['--don-vi', 'An Đức', '--luong', 'excel'],
    ['--moi', EX + 'tdp.xlsx', '--incoming', XA + '/dau_vao/ho_so_quet/An Đức', '--dot', 'bao_cao_co'],
    ['--dot', 'ocr_an_duc'],
    ['--dia-ban', 'bac_ninh/viet_yen'],
    ['--dia-ban', 'x/y', '--dot', 'a'],
    [],
]
CA_SAI = [['--dot', '../x'], ['--dot', ''], ['--don-vi', 'CON'], ['--don-vi', ''], ['--luong', 'x'], ['--moi'], ['--la', 'x'], ['thừa'], ['--da', 'x'],
          ['--dia-ban', 'Bắc/x'], ['--sap-xep=1'], ['--moi', '--cu']]


def chay(lenh, root, argv, **bien):
    xa = root / 'data' / DB
    argv = [a.replace(XA, xa.as_posix()) for a in argv]
    bo = {'GTDD_DIA_BAN', 'NINE_ROUTER_API_KEY', 'BANIN_GOC', 'GTDD_TDP'}
    env = {**{k: v for k, v in os.environ.items() if k not in bo}, config.DATA_ROOT_ENV: str(root), 'PYTHONIOENCODING': 'utf-8', 'GTDD_DIA_BAN': DB, **bien}
    r = subprocess.run([*lenh, *argv], capture_output=True, env=env, cwd=GOC, timeout=300)
    ra = r.stdout.decode('utf-8').replace('\r\n', '\n')
    ra = ra.replace(str(root), '<GỐC>').replace(root.as_posix(), '<GỐC>')
    ra = re.sub(r'\[1\] Công cụ \((?:Python|banin) [\d.]+, ', '[1] Công cụ (', ra)
    return r.returncode, ra.splitlines(), r.stderr.decode('utf-8', 'replace').replace('\r\n', '\n')


def lenh_py(ten):
    return [sys.executable, '-X', 'utf8', str(GOC / 'scripts' / SCRIPT[ten])]


@can_nhi_phan
def test_buoc_0_tung_dong(tmp_path):
    """Mọi ca: cùng dòng, cùng mã thoát; ca có --sap-xep: cùng cây file sau khi chạy."""
    def mot(i, argv):
        goc = [tmp_path / f'{i}_{b}' for b in ('py', 'rs')]
        for g in goc:
            cay(g)
        if i == 0:
            for g in goc:
                _so_theo_doi(g / 'data' / DB / 'theo_doi/THEO_DOI_GCN.xlsx')
        # hai cây dựng riêng: PDF có mật khẩu mã hóa ngẫu nhiên nên lấy một cây làm gốc
        shutil.rmtree(goc[1])
        shutil.copytree(goc[0], goc[1])
        kq = [chay(lenh, g, argv) for lenh, g in zip((lenh_py('buoc-0'), [nhi_phan(), 'buoc-0']), goc)]
        return kq, [_cay(g) for g in goc]
    with ThreadPoolExecutor(6) as ex:
        ket = list(ex.map(lambda x: mot(*x), enumerate(CA)))
    for argv, ((py, rs), (cay_py, cay_rs)) in zip(CA, ket):
        assert py[1] == rs[1], (argv, py[2][-500:], rs[2][-500:])
        assert py[0] == rs[0] and len(py[1]) > 8, argv
        assert {k: v for k, v in cay_py.items() if '_he_thong' not in k} == {k: v for k, v in cay_rs.items() if '_he_thong' not in k}, argv
    ma = [k[0][0][0] for k in ket]
    assert ma.count(0) >= 8 and ma.count(1) >= 8


@can_nhi_phan
def test_buoc_0_tham_so_sai(tmp_path):
    cay(tmp_path)
    with ThreadPoolExecutor(6) as ex:
        ket = list(ex.map(lambda a: (chay(lenh_py('buoc-0'), tmp_path, a), chay([nhi_phan(), 'buoc-0'], tmp_path, a)), CA_SAI))
    for argv, (py, rs) in zip(CA_SAI, ket):
        assert (py[0], py[1]) == (rs[0], rs[1]) and py[0] in (1, 2), argv
        a, b = py[2].splitlines()[-1], rs[2].splitlines()[-1]
        a, b = (re.sub(r"^\S*(?: buoc-0)?: error: |'", '', x) for x in (a, b))        # tên chương trình; Python 3.12 viết nháy quanh lựa chọn
        assert a == b, argv
    # chưa chọn địa bàn, còn đặt chế độ kho Drive
    for bien in ({'GTDD_DIA_BAN': ''}, {'KHO_BACKEND': 'drive', config.DATA_ROOT_ENV: ''}):
        (py, rs) = (chay(x, tmp_path, [], **bien) for x in (lenh_py('buoc-0'), [nhi_phan(), 'buoc-0']))
        assert py[0] == rs[0] == 1 and py[1] == rs[1] == [] and py[2].splitlines()[-1] == rs[2].splitlines()[-1]


@can_nhi_phan
def test_buoc_0_help():
    r = subprocess.run([nhi_phan(), 'buoc-0', '-h'], capture_output=True, text=True, encoding='utf-8', cwd=GOC, timeout=60)
    p = subprocess.run([*lenh_py('buoc-0'), '-h'], capture_output=True, text=True, encoding='utf-8', cwd=GOC)
    ten = [set(re.findall(r'--[a-z-]+', x.stdout.split('options:')[0])) for x in (p, r)]
    assert r.returncode == 0 and ten[0] == ten[1] and set(re.findall(r'--[a-z-]+', p.stdout)) <= set(re.findall(r'--[a-z-]+', r.stdout))


@can_nhi_phan
@pytest.mark.skipif(sys.platform != 'win32', reason='khóa file của Windows')
def test_buoc_0_file_bi_khoa(tmp_path):
    """Excel và PDF đang bị chương trình khác giữ."""
    cay(tmp_path)
    xa = tmp_path / 'data' / DB
    k32 = ctypes.WinDLL('kernel32', use_last_error=True)
    k32.CreateFileW.restype = ctypes.c_void_p
    tep = [xa / 'dau_vao/excel/tdp.xlsx', xa / 'dau_vao/ho_so_quet/An Đức/CC 111 - GCN.pdf']
    h = [k32.CreateFileW(str(f), 0x80000000, 0, None, 3, 0, None) for f in tep]
    try:
        for argv in (['--luong', 'excel', '--moi', EX + 'tdp.xlsx'], ['--don-vi', 'An Đức']):
            py, rs = chay(lenh_py('buoc-0'), tmp_path, argv), chay([nhi_phan(), 'buoc-0'], tmp_path, argv)
            assert py[:2] == rs[:2] and 'Permission denied' in '\n'.join(rs[1])
    finally:
        for x in h:
            k32.CloseHandle(ctypes.c_void_p(x))


@can_nhi_phan
@pytest.mark.skipif(config.find_libreoffice() is None, reason='máy không có LibreOffice')
def test_buoc_0_qua_libreoffice(tmp_path):
    """File .ods và .xlsx có công thức chưa lưu giá trị: LibreOffice chuyển rồi đọc; hồ sơ LibreOffice của tiến trình được dọn."""
    cay(tmp_path)
    ex = tmp_path / 'data' / DB / 'dau_vao/excel'
    wb = openpyxl.load_workbook(ex / 'tdp.xlsx')
    wb.worksheets[0]['G4'] = '=100+50'
    wb.save(ex / 'cong_thuc.xlsx')
    d = tmp_path / 'o'
    d.mkdir()
    subprocess.run([str(config.find_libreoffice()), '--headless', f'-env:UserInstallation={(tmp_path / "lo").as_uri()}', '--convert-to', 'ods', '--outdir',
                    str(d), str(ex / 'tdp.xlsx')], capture_output=True, timeout=200)
    shutil.copy(d / 'tdp.ods', ex / 'tdp.ods')
    ds = ['--luong', 'excel', '--moi', EX + 'cong_thuc.xlsx', '--cu', EX + 'tdp.ods']
    py, rs = (chay(x, tmp_path, ds) for x in (lenh_py('buoc-0'), [nhi_phan(), 'buoc-0']))
    giay = [[re.sub(r'sau \d+ s', 'sau N s', x) for x in k[1] if 'Dung lượng' not in x] for k in (py, rs)]
    assert py[0] == rs[0] == 0 and giay[0] == giay[1] and any('LibreOffice chuyển xong' in x for x in giay[1])
    assert not list((tmp_path / 'data/_he_thong/libreoffice').glob('r*'))


@can_nhi_phan
def test_tinh_trang(tmp_path):
    cay(tmp_path)
    _so_theo_doi(tmp_path / 'data' / DB / 'theo_doi/THEO_DOI_GCN.xlsx')
    for f in (tmp_path / 'data' / DB / 'dot').rglob('*.xlsx'):
        if f.stat().st_size == 0 and 'phan_loai' not in f.parts:
            f.unlink()
    (tmp_path / 'data' / 'templates').mkdir()
    for argv in (['--khong-ghi', '--root', str(tmp_path)], ['--root', str(tmp_path), '--dia-ban', DB]):
        py, rs = (chay(x, tmp_path, argv) for x in (lenh_py('tinh-trang'), [nhi_phan(), 'tinh-trang']))
        bo = [[re.sub(r'\d\d/\d\d/\d{4} \d\d:\d\d|TINH_TRANG_\S+', 'GIỜ', x) for x in k[1]] for k in (py, rs)]
        assert py[0] == rs[0] == 0 and bo[0] == bo[1] and len(bo[0]) > 15
    md = list((tmp_path / 'data/_he_thong/tinh_trang').glob('*.md'))
    assert len(md) in (1, 2) and md[0].read_text(encoding='utf-8').startswith('# Tình trạng xử lý')


@can_nhi_phan
def test_buoc_1_nhuong_chay_python(tmp_path, monkeypatch):
    """Ô khoảng thời gian (timedelta) trong file TDP: `banin buoc-1` nhường (mã 75, chưa in gì, chưa ghi kết quả); qua lớp bọc thì script
    Python chạy và kết quả như chạy thẳng script."""
    from datetime import timedelta
    tdp = tmp_path / 'TDP Thử.xlsx'
    make_tdp(tdp, [('1_1', 1, 1, 1, 'A', 'x', 100, 'ODT', None), ('1_2', 2, 1, 2, 'B', 'y', 200, 'LUC', 1)])
    wb = openpyxl.load_workbook(tdp)
    wb.worksheets[0]['J3'] = timedelta(hours=30)
    wb.save(tdp)
    nk = tmp_path / 'nhuong.txt'

    def tham(ra):
        return ['--moi', str(tdp), '--out-dir', str(tmp_path / ra), '--log-dir', str(tmp_path / ra)]
    ma, dong, _ = chay([nhi_phan(), 'buoc-1'], tmp_path, tham('rs'), BANIN_LENH_NHUONG=str(nk))
    assert (ma, dong) == (lenh_rust.CODE_YIELD, []) and not (tmp_path / 'rs/PHAN_LOAI_DAT.xlsx').exists()
    assert nk.read_text(encoding='utf-8').startswith('buoc-1' + chr(9))
    monkeypatch.setenv(lenh_rust.ENV_NAME, 'buoc-1')
    monkeypatch.setenv(lenh_rust.ENV_FILE, nhi_phan())
    boc = chay(lenh_rust.command(GOC / 'scripts' / SCRIPT['buoc-1'], []), tmp_path, tham('boc'))
    py = chay(lenh_py('buoc-1'), tmp_path, tham('py'))
    assert boc[0] == py[0] == 0 and [x.replace('boc', 'py') for x in boc[1]] == py[1]
    assert (tmp_path / 'boc/PHAN_LOAI_DAT.xlsx').exists()


@can_nhi_phan
def test_buoc_1_nhuong_quy_chu_truoc_khi_ghi(tmp_path):
    """Nhật ký quy chủ có thời điểm bản Rust chưa chắc đọc như Python (ngày tuần ISO): nhường TRƯỚC khi ghi PHAN_LOAI_DAT.xlsx — bản Python
    chạy lại thì không thấy kết quả dở của bản Rust (kiểm chéo 23/11/2026: trước đó nhường sau khi đã ghi sổ và file đệm đã làm)."""
    cay(tmp_path)
    tdp = tmp_path / 'TDP Thử.xlsx'
    make_tdp(tdp, [('1_1', 1, 1, 1, 'A', 'x', 100, 'ODT', None), ('1_2', 2, 1, 2, 'B', 'y', 200, 'LUC', 1)])
    wb = openpyxl.Workbook()
    wb.active.title = 'NHAT KY'
    wb.active.append(['Thời điểm', 'Máy', 'TDP', 'Phiên', 'Sheet', 'Mã tờ-thửa', 'Cột', 'Cũ', 'Mới'])
    wb.active.append(['2026-W47-1', 'M', '', 'p', 'x', '1_1', 'Tên chủ', '', 'TÊN MỚI'])
    (tmp_path / 'data' / DB / 'ban_do').mkdir(parents=True)
    wb.save(tmp_path / 'data' / DB / 'ban_do' / 'nhat_ky_quy_chu.xlsx')
    ma, dong, _ = chay([nhi_phan(), 'buoc-1'], tmp_path, ['--moi', str(tdp), '--dot', 'thu', '--dia-ban', DB])
    assert (ma, dong) == (lenh_rust.CODE_YIELD, [])
    assert not (tmp_path / 'data' / DB / 'dot' / 'thu' / 'phan_loai').exists() or not list((tmp_path / 'data' / DB / 'dot' / 'thu' / 'phan_loai').iterdir())


@can_nhi_phan
@pytest.mark.parametrize('argv', [
    ['--dot', 'p1', '--source', 'x'], ['--don-vi', 'An Phú', '--loai', 'ddk'], ['--don-vi', 'An Phú', '--ocr-lai', 'A 1'],
    ['--don-vi', 'An Phú', '--ghi-de'], ['--dot', 'p1', '--phan-tich-lai'], ['--dot', 'p1', '--toa-do'], ['--dot', 'p1', '--skip-ocr'],
    ['--dot', 'p1', '--chi-tao-ra-soat', '--toa-do'], ['--dot', 'p1', '--chi-tao-ra-soat', '--toa-do-llm'], ['--dot', 'p1', '--toa-do-llm']])
def test_buoc_4_che_do_ocr_nhuong_truoc_khi_ghi(tmp_path, argv):
    """`banin buoc-4`: mọi chế độ khác --chi-tao-ra-soat (OCR, phân tích lại, tọa độ — kể cả --toa-do / --toa-do-llm đi cùng
    --chi-tao-ra-soat, bản Python làm tọa độ) nhường mã 75: không in, không tạo thư mục / file nào (kiểm chéo 25/11/2026)."""
    cay(tmp_path)
    ghi(tmp_path / 'data' / DB / 'dot' / 'p1' / 'manifest.json', {'files': []})     # phiên dựng lại được: --chi-tao-ra-soat thì ghi bảng
    truoc = sorted(tmp_path.rglob('*'))
    nk = tmp_path.parent / f'{tmp_path.name}_nhuong.txt'
    ma, dong, loi = chay([nhi_phan(), 'buoc-4'], tmp_path, argv, BANIN_LENH_NHUONG=str(nk))
    assert (ma, dong, loi) == (lenh_rust.CODE_YIELD, [], '')
    assert sorted(tmp_path.rglob('*')) == truoc
    assert nk.read_text(encoding='utf-8').startswith('buoc-4' + chr(9))


@can_nhi_phan
@pytest.mark.skipif(os.name != 'nt', reason='OCR theo đơn vị bản Rust chỉ có trên Windows')
def test_buoc_4_don_vi_khong_co_ho_so_nhu_python(tmp_path):
    """`banin buoc-4 --don-vi` mà đơn vị chưa có thư mục nguồn, phiên chưa có: từ #756 bản Rust tự làm (không nhường) — cùng chữ in "KHÔNG
    CÓ HỒ SƠ MỚI", mã thoát 0 với bản Python, không tạo thư mục / file nào (kiểm chéo 27/11/2026; ca OCR thật: test_banin_buoc4_ocr.py)."""
    kq = {}
    for ben in ('py', 'rs'):
        cay(tmp_path / ben)
        truoc = sorted((tmp_path / ben).rglob('*'))
        lenh = [nhi_phan(), 'buoc-4'] if ben == 'rs' else [sys.executable, '-X', 'utf8', str(GOC / 'scripts' / '4_ocr_processor.py')]
        kq[ben] = chay(lenh, tmp_path / ben, ['--don-vi', 'An Phú', '--dia-ban', DB])
        assert sorted((tmp_path / ben).rglob('*')) == truoc
    assert kq['rs'][0] == kq['py'][0] == 0 and any('KHÔNG CÓ HỒ SƠ MỚI' in x for x in kq['py'][1])
    assert kq['rs'][1] == kq['py'][1] and kq['rs'][2] == kq['py'][2] == ''


@can_nhi_phan
def test_buoc_1_roi_buoc_2_theo_cong_tac(tmp_path):
    """`banin buoc-1 --roi-buoc-2`: BANIN_LENH_RUST bật buoc-1 mà không bật buoc-2 thì Bước 2 là script Python (qua BANIN_PYTHON — ở đây
    trỏ chỗ không có để thấy đường đã chọn); bật cả hai, hay gọi thẳng không đặt biến, thì Bước 2 là chính nhị phân (kiểm chéo 23/11/2026)."""
    cay(tmp_path)
    tdp = tmp_path / 'TDP Thử.xlsx'
    make_tdp(tdp, [('1_1', 1, 1, 1, 'A', 'x', 100, 'ODT', None), ('1_2', 2, 1, 2, 'B', 'y', 200, 'LUC', 1)])

    def chay_b1(ra, **bien):
        return chay([nhi_phan(), 'buoc-1'], tmp_path, ['--moi', str(tdp), '--out-dir', str(tmp_path / ra), '--log-dir', str(tmp_path / ra),
                                                       '--roi-buoc-2', '--dia-ban', DB], BANIN_PYTHON=str(tmp_path / 'khong_co_python'), **bien)
    assert chay_b1('chi_b1', BANIN_LENH_RUST='buoc-1')[0] == 1                # thử chạy Python, không có → lỗi
    assert chay_b1('ca_hai', BANIN_LENH_RUST='buoc-1, buoc-2')[0] == 0
    assert chay_b1('thang', BANIN_LENH_RUST='')[0] == 0


def test_chay_lenh_tu_pythonw_khong_bat_cua_so(monkeypatch, tmp_path):
    """Lịch Task Scheduler chạy script bằng pythonw.exe (don_cu.py --tu-dong): nhị phân console chạy với CREATE_NO_WINDOW."""
    tep = tmp_path / TEN
    tep.write_bytes(b'')
    goi = []
    monkeypatch.setenv(lenh_rust.ENV_NAME, 'don-cu')
    monkeypatch.setenv(lenh_rust.ENV_FILE, str(tep))
    monkeypatch.setattr(lenh_rust.subprocess, 'run', lambda *a, **k: goi.append(k) or subprocess.CompletedProcess(a, 0))
    for exe, co in (('pythonw.exe', os.name == 'nt'), ('python.exe', False)):
        monkeypatch.setattr(lenh_rust.sys, 'executable', str(tmp_path / exe))
        assert lenh_rust.run_command('don-cu', ['--tu-dong']) == 0
        assert ('creationflags' in goi[-1]) == co, exe


def test_kho_email_mac_dinh_khop_ban_rust():
    """`banin kho-dang-nhap` chép Gmail kho mặc định từ config.STORE_EMAIL_DEFAULT: sửa một bên thì sửa cả bên kia."""
    rs = (GOC / 'rust' / 'crates' / 'banin' / 'src' / 'kho_dang_nhap.rs').read_text(encoding='utf-8')
    # đọc từ mã nguồn: conftest đặt rỗng config.STORE_EMAIL_DEFAULT trong lượt test
    py = re.search(r"^STORE_EMAIL_DEFAULT = '([^']*)'", (GOC / 'scripts' / 'config.py').read_text(encoding='utf-8'), re.M)
    assert py and py.group(1) and f'const DEFAULT_EMAIL: &str = "{py.group(1)}";' in rs


def test_bang_loi_oauth_khop_oauthlib():
    """`banin kho-dang-nhap` chép bảng mã lỗi → lớp lỗi của oauthlib.raise_from_error: so với bản oauthlib đang cài."""
    import inspect

    from oauthlib.oauth2.rfc6749 import errors as E
    rs = (GOC / 'rust' / 'crates' / 'banin' / 'src' / 'kho_dang_nhap.rs').read_text(encoding='utf-8')
    bang = rs[rs.index('const LOI_OAUTH'):]
    bang = bang[:bang.index('];')]
    cua_rust = re.findall(r'\(\s*"([^"]+)",\s*"([^"]+)",\s*"([^"]*)",?\s*\)', bang)
    ma = sorted({c.error for _, c in inspect.getmembers(E, inspect.isclass) if getattr(c, 'error', None)})
    cua_py = []
    for m in ma:
        try:
            E.raise_from_error(m, {'error': m})
        except E.OAuth2Error as e:
            cua_py.append((m, type(e).__name__, e.description or ''))
    assert cua_rust == cua_py
