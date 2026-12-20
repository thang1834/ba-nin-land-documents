"""`banin phat-hanh-goi` (rust/crates/banin/src/phat_hanh_goi) so với `python trung_tam/trien_khai/phat_hanh_goi.py`: cùng gói giả, cùng
ssh / scp / npx giả trên PATH (không chạm máy thật, không khóa thật — khóa ký giả trong thư mục tạm) → cùng dòng in, câu dừng, mã thoát,
chuỗi lệnh ssh / scp / tauri signer, goi.json (trừ sha256 / cỡ / chữ ký / giờ — ZIP nén bằng zlib-rs khác byte) và nội dung từng mục
trong các tệp ZIP chép lên. Cây dự án giả (bản chép phat_hanh_goi.py, goi_ma.py, lenh_rust.py) để GOC / vo_app / .secrets trỏ vào tmp.

Cần nhị phân banin (`cargo build --release -p banin` trong rust/; bỏ qua khi chưa dựng); ssh.exe / scp.exe giả dựng bằng trình khởi chạy
của distlib (pip) — Windows."""

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

from test_banin_lenh import can_nhi_phan, nhi_phan

from .test_goi_ma import PHIEN_BAN, nhi_phan_gia, zip_goi

ROOT = Path(__file__).resolve().parents[2]
pytestmark = [can_nhi_phan, pytest.mark.skipif(sys.platform != 'win32', reason='ssh.exe / scp.exe giả chỉ dựng trên Windows')]

GIA = r'''#!python
import hashlib, json, os, shutil, sys
from pathlib import Path
ten = Path(sys.argv[0]).stem.lower()
with open(os.environ['GIA_NHAT_KY'], 'a', encoding='utf-8') as f:
    f.write(json.dumps([ten, sys.argv[1:], os.getcwd() if ten == 'npx' else '']) + '\n')
ma = int(os.environ.get(f'GIA_MA_{ten.upper()}', '0') or 0)
if ten == 'npx' and not ma:
    tep = sys.argv[-1]
    Path(tep + '.sig').write_text('  KY ' + hashlib.sha256(Path(tep).read_bytes()).hexdigest() + '\n', encoding='utf-8')
elif ten == 'scp' and not ma:
    for t in sys.argv[1:-1]:
        if os.path.isfile(t):
            shutil.copy2(t, os.environ['GIA_MAY'])
elif ten == 'ssh' and 'curl' in sys.argv[-1]:
    sys.stdout.buffer.write(os.environ.get('GIA_TRA', 'co_cau_hinh\r\n401').encode())
if ten == 'ssh' and 'curl' not in sys.argv[-1]:
    ma = int(os.environ.get('GIA_MA_SSH_DAU', '0') or 0)
sys.exit(ma)
'''


@pytest.fixture(scope='module')
def lenh_gia(tmp_path_factory):
    """Thư mục PATH có ssh.exe, scp.exe (trình khởi chạy distlib) và npx.cmd giả."""
    scripts = pytest.importorskip('pip._vendor.distlib.scripts')
    d = tmp_path_factory.mktemp('lenh_gia')
    nguon = d / 'nguon'
    nguon.mkdir()
    for ten in ('ssh', 'scp', 'npx_gia'):
        (nguon / f'{ten}.py').write_text(GIA, encoding='utf-8')
    m = scripts.ScriptMaker(str(nguon), str(d / 'bin'), add_launchers=True)
    m.executable, m.variants = sys.executable, {''}
    for ten in ('ssh', 'scp'):
        m.make(f'{ten}.py')
    shutil.copy2(nguon / 'npx_gia.py', d / 'bin' / 'npx.py')
    (d / 'bin' / 'npx.cmd').write_text(f'@"{sys.executable}" "%~dp0npx.py" %*\r\n', encoding='utf-8')
    return d / 'bin'


@pytest.fixture
def goc(tmp_path):
    """Cây dự án giả: trung_tam/{goi_ma, trien_khai/phat_hanh_goi}.py, scripts/lenh_rust.py, vo_app/node_modules/@tauri-apps/cli,
    .secrets/cap_nhat_app.key giả."""
    g = tmp_path / 'du_an'
    for f in ('trung_tam/goi_ma.py', 'trung_tam/trien_khai/phat_hanh_goi.py', 'scripts/lenh_rust.py'):
        (g / f).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / f, g / f)
    (g / 'trung_tam' / '__init__.py').write_text('', encoding='utf-8')
    (g / 'vo_app' / 'node_modules' / '@tauri-apps' / 'cli').mkdir(parents=True)
    (g / '.secrets').mkdir()
    (g / '.secrets' / 'cap_nhat_app.key').write_text('khóa ký giả (thử)', encoding='utf-8')
    return g


def chay(goc, lenh_gia, tmp_path, argv, rust, **bien):
    """Chạy phat_hanh_goi.py của cây giả (rust: bật banin phat-hanh-goi) → (mã, stdout, stderr, nhật ký lệnh, {tệp chép lên: byte})."""
    ten = 'rust' if rust else 'python'
    may = tmp_path / f'may_{ten}'
    shutil.rmtree(may, ignore_errors=True)
    may.mkdir()
    nk = tmp_path / f'nhat_ky_{ten}.jsonl'
    nk.write_text('', encoding='utf-8')
    env = {k: v for k, v in os.environ.items() if not k.startswith(('BANIN_LENH_RUST', 'GIA_'))}
    env.update(PATH=f'{lenh_gia}{os.pathsep}{env.get("PATH", "")}', PYTHONUTF8='1', GIA_NHAT_KY=str(nk), GIA_MAY=str(may),
               BANIN_LENH_NHUONG=str(tmp_path / f'nhuong_{ten}.txt'), **bien)
    if rust:
        env.update(BANIN_LENH_RUST='phat-hanh-goi', BANIN_LENH_RUST_TEP=nhi_phan())
    r = subprocess.run([sys.executable, str(goc / 'trung_tam' / 'trien_khai' / 'phat_hanh_goi.py'), *argv], cwd=tmp_path, env=env,
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    tam = re.compile(r'[^\s\'"]*?tmp[a-z0-9_]{8}')
    lenh = [[t, [tam.sub('<TAM>', a) for a in ds], cwd] for t, ds, cwd in map(json.loads, nk.read_text(encoding='utf-8').splitlines())]
    return r.returncode, r.stdout, r.stderr, lenh, {p.name: p.read_bytes() for p in may.iterdir()}


def noi_dung_zip(b):
    """Tệp ZIP → [(tên, giờ, byte)] theo thứ tự; python/DAU_GOI.txt (giờ lúc tách) bỏ giờ."""
    import io
    with zipfile.ZipFile(io.BytesIO(b)) as z:
        return [(m.filename, None if m.filename == 'python/DAU_GOI.txt' else m.date_time, z.read(m)) for m in z.infolist()]


def so(goc, lenh_gia, tmp_path, argv, **bien):
    """Chạy hai bản, so mọi thứ phải trùng → kết quả bản Python."""
    py = chay(goc, lenh_gia, tmp_path, argv, False, **bien)
    rs = chay(goc, lenh_gia, tmp_path, argv, True, **bien)
    assert rs[:4] == py[:4]
    assert sorted(rs[4]) == sorted(py[4])
    for ten, b in py[4].items():
        if ten == 'goi.json':
            a, c = json.loads(b), json.loads(rs[4][ten])
            assert b.count(b'\r\n') == b.count(b'\n') and rs[4][ten].count(b'\r\n') == rs[4][ten].count(b'\n')    # CRLF như write_text
            assert list(a) == list(c)
            for tt, tep in ((a, py[4]), (c, rs[4])):
                for phan in ('ma', 'python', 'rust'):
                    if phan in tt:
                        x = tt[phan]
                        assert x['sha256'] == hashlib.sha256(tep[x['tep']]).hexdigest() and x['co'] == len(tep[x['tep']])
                        assert x['chu_ky'] == f"KY {x['sha256']}"      # ký đúng tệp chép lên, .sig đã strip
                        for k in ('sha256', 'co', 'chu_ky'):
                            x.pop(k)
                assert re.fullmatch(r'\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d[+-]\d\d:\d\d', tt.pop('luc'))
            assert a == c
        else:
            assert noi_dung_zip(rs[4][ten]) == noi_dung_zip(b), ten
    return py


ARGV = ['ubuntu@may-thu', 'goi.zip', '--khoa', 'khoa_ssh', '--ghi-chu', '  Sửa "trang" Rà soát\t']


def test_phat_goi_khong_va_co_nhi_phan_rust(goc, lenh_gia, tmp_path):
    zip_goi(tmp_path / 'goi.zip', PHIEN_BAN + 'Chế độ: máy\n')
    ma, ra, loi, lenh, tep = so(goc, lenh_gia, tmp_path, ARGV)
    assert (ma, loi) == (0, '') and ra.splitlines()[-1].startswith('Máy chủ đang phát gói BaNin')
    assert [t for t, *_ in lenh] == ['npx', 'npx', 'ssh', 'scp', 'ssh'] and len(tep) == 3
    assert lenh[0][1][:6] == ['tauri', 'signer', 'sign', '-f', str(goc / '.secrets' / 'cap_nhat_app.key'), '-p']
    assert lenh[0][2] == str(goc / 'vo_app')

    sach = tmp_path / 'lan2'
    sach.mkdir()
    zip_goi(sach / 'goi.zip', PHIEN_BAN + 'Chế độ: máy\n', them=nhi_phan_gia())
    ma, ra, loi, lenh, tep = so(goc, lenh_gia, sach, [*ARGV, '--loai', 'BaNin_KhongOCR'])
    assert ma == 0 and ', rust 0.0 MB → ubuntu@may-thu' in ra and len(tep) == 4
    assert [t for t, *_ in lenh] == ['npx', 'npx', 'npx', 'ssh', 'scp', 'ssh']
    cai = lenh[-1][1][-1]
    rust = next(t for t in tep if t.startswith('rust_'))
    assert f"/'{rust}' /var/lib/banin/goi_ma/BaNin_KhongOCR/" in cai and f"! -name '{rust}'" in cai
    assert json.loads(tep['goi.json'])['loai'] == 'BaNin_KhongOCR'


@pytest.mark.parametrize('ten, sua, bien, cau', [
    ('sha_sai', lambda t: t.update({'bin/banin.exe': 'MZ bị sửa'}), {}, 'Dừng: bin/banin.exe sai mã kiểm'),
    ('thieu_ke', lambda t: t.pop('bin/SHA256.txt'), {}, 'Dừng: Gói có bin/ mà không có bin/SHA256.txt'),
    ('ke_la', lambda t: t.update({'bin/SHA256.txt': 'abc  x.exe\n'}), {}, "Dừng: bin/SHA256.txt có dòng lạ: 'abc  x.exe'"),
    ('ky_loi', None, {'GIA_MA_NPX': '3'}, 'Dừng: lệnh npx.CMD thoát mã 3'),
    ('ssh_loi', None, {'GIA_MA_SSH_DAU': '255'}, 'Dừng: lệnh ssh thoát mã 255'),
    ('scp_loi', None, {'GIA_MA_SCP': '1'}, 'Dừng: lệnh scp thoát mã 1'),
    ('chua_phat', None, {'GIA_TRA': 'chua_cau_hinh\r\n404\r\n'}, 'Máy chủ trả: chua_cau_hinh\n404'),
])
def test_dung_giong_nhau(goc, lenh_gia, tmp_path, ten, sua, bien, cau):
    them = nhi_phan_gia()
    if sua:
        sua(them)
    zip_goi(tmp_path / 'goi.zip', PHIEN_BAN + 'Chế độ: máy\n', them=them)
    ma, ra, loi, lenh, _ = so(goc, lenh_gia, tmp_path, ARGV, **bien)
    assert ma == 1 and cau in loi, loi
    if sua:
        assert lenh == []                       # gói hỏng: không ký, không chép gì


def test_tham_so_va_khoa_ky(goc, lenh_gia, tmp_path):
    zip_goi(tmp_path / 'goi.zip', PHIEN_BAN + 'Chế độ: máy\n')
    ma, _, loi, *_ = so(goc, lenh_gia, tmp_path, [*ARGV, '--loai', '../BaNin'])
    assert ma == 1 and "Dừng: loại gói lạ '../BaNin'" in loi
    ma, _, loi, *_ = so(goc, lenh_gia, tmp_path, [*ARGV, '--khoa-ky', 'khong_co.key'])
    assert ma == 1 and loi.strip() == 'Dừng: không có khóa ký bản cập nhật (khong_co.key) — docs/app-windows.md mục 5d'
    (goc / 'vo_app' / 'node_modules' / '@tauri-apps' / 'cli').rmdir()
    ma, _, loi, *_ = so(goc, lenh_gia, tmp_path, ARGV)
    assert ma == 1 and loi.strip() == 'Dừng: chưa có CLI Tauri của vo_app — chạy: cd vo_app ; npm ci'


@pytest.mark.parametrize('argv, ly_do', [
    (['ubuntu@may-thu', 'goi.zip', '--kho', 'k'], 'tham số khác dạng đủ'),         # viết tắt: argparse nhận, bản Rust nhường
    (['ubuntu@may-thu', 'goi.zip'], 'tham số khác dạng đủ'),                        # thiếu --khoa: câu lỗi argparse
    (['ubuntu@may-thu', 'khong_phai_zip.zip', '--khoa', 'k'], 'không mở được gói ZIP'),
    ([*ARGV, '--khoa-ky', './khoa.key'], '--khoa-ky pathlib viết lại'),
])
def test_nhuong_ban_python(goc, lenh_gia, tmp_path, argv, ly_do):
    zip_goi(tmp_path / 'goi.zip', PHIEN_BAN + 'Chế độ: máy\n')
    (tmp_path / 'khong_phai_zip.zip').write_text('không phải ZIP', encoding='utf-8')
    (tmp_path / 'khoa.key').write_text('khóa giả', encoding='utf-8')
    py = chay(goc, lenh_gia, tmp_path, argv, False)
    rs = chay(goc, lenh_gia, tmp_path, argv, True)
    assert rs[0] == py[0] and rs[1] == py[1] and rs[3] == py[3]
    assert (tmp_path / 'nhuong_rust.txt').read_text(encoding='utf-8') == f'phat-hanh-goi\t{ly_do}\n'


# ------------------------------------------------------------------ kiểm chéo 24/11/2026: thêm dạng gói, so hai bản
def _ke(them, chu):
    them['bin/SHA256.txt'] = chu(them['bin/SHA256.txt'])


def _zip_tay(duong, tep):
    with zipfile.ZipFile(duong, 'w') as z:
        for ten, noi_dung in tep.items():
            z.writestr(ten, noi_dung)


@pytest.mark.parametrize('ten, sua, cau', [
    ('ke_crlf', lambda t: _ke(t, lambda k: k.replace('\n', '\r\n')), None),
    ('ke_bom', lambda t: _ke(t, lambda k: '\ufeff' + k), "Dừng: bin/SHA256.txt có dòng lạ: '" + repr('\ufeff')[1:-1]),
    ('ke_khong_utf8', lambda t: t.update({'bin/SHA256.txt': b'\xff\xfe'}), 'Dừng: bin/SHA256.txt không phải UTF-8'),
    ('ke_trong', lambda t: t.update({'bin/SHA256.txt': ''}), 'Dừng: bin/SHA256.txt trống'),
    ('ke_dong_trong', lambda t: _ke(t, lambda k: k + '\n'), "Dừng: bin/SHA256.txt có dòng lạ: ''"),
    ('ke_lap', lambda t: _ke(t, lambda k: k * 2), 'Dừng: bin/SHA256.txt có dòng lạ'),
    ('ke_trung_hoa_thuong', lambda t: _ke(t, lambda k: k + '0' * 64 + '  Banin.exe\n'), 'Dừng: bin/SHA256.txt có dòng lạ'),
    ('ke_ten_thoat', lambda t: _ke(t, lambda k: k + '0' * 64 + "  ../it's.exe\n"), 'có dòng lạ: "' + '0' * 64 + "  ../it's.exe\""),
    ('ke_dai', lambda t: _ke(t, lambda k: k + 'Ã' * 100 + '\n'), "có dòng lạ: '" + 'Ã' * 80 + "'"),
    ('thua', lambda t: t.update({'bin/thua.exe': 'x'}), 'Dừng: bin/ không khớp bin/SHA256.txt: bin/thua.exe'),
    ('thieu', lambda t: t.pop('bin/banin-tho.exe'), 'Dừng: bin/ không khớp bin/SHA256.txt: bin/banin-tho.exe'),
    ('cha', lambda t: t.update({'bin/../x.exe': 'x', 'bin/con/y.exe': 'y'}), 'không khớp bin/SHA256.txt: bin/../x.exe, bin/con/y.exe'),
])
def test_ban_ke_la_giong_nhau(goc, lenh_gia, tmp_path, ten, sua, cau):
    them = nhi_phan_gia()
    sua(them)
    zip_goi(tmp_path / 'goi.zip', PHIEN_BAN + 'Chế độ: máy\n', them=them)
    ma, ra, loi, lenh, tep = so(goc, lenh_gia, tmp_path, ARGV)
    if cau is None:
        assert (ma, loi) == (0, '') and len(tep) == 4, loi
    else:
        assert ma == 1 and lenh == [] and loi.strip().startswith('Dừng:') and cau in loi, loi


@pytest.mark.parametrize('ten, tep, cau', [
    ('hai_goc', {'BaNin/PHIEN_BAN.txt': PHIEN_BAN, 'Khac/python/python.exe': 'exe'}, 'ZIP phải có đúng một thư mục gốc'),
    ('thieu_phien_ban', {'BaNin/python/python.exe': 'exe'}, 'ZIP không có PHIEN_BAN.txt'),
    ('goi_mac', {'BaNin/PHIEN_BAN.txt': PHIEN_BAN}, 'ZIP không có python/python.exe'),
    ('thieu_ma_nguon', {'BaNin/PHIEN_BAN.txt': 'Dựng: hôm nay\n', 'BaNin/python/python.exe': 'exe'}, 'PHIEN_BAN.txt không có dòng "Mã nguồn:"'),
    ('drive', {'BaNin/PHIEN_BAN.txt': PHIEN_BAN, 'BaNin/python/python.exe': 'exe', 'BaNin/ui/a.txt': 'ui'}, None),   # không có dòng Chế độ: máy
])
def test_goi_la_giong_nhau(goc, lenh_gia, tmp_path, ten, tep, cau):
    _zip_tay(tmp_path / 'goi.zip', tep)
    ma, ra, loi, lenh, _ = so(goc, lenh_gia, tmp_path, ARGV)
    if cau is None:
        assert ma == 0 and 'Gói BaNin_Drive (abc1234 2026-11-15)' in ra, loi
    else:
        assert ma == 1 and lenh == [] and f'Dừng: {cau}' in loi, loi


def test_symlink_va_ten_trung_giong_nhau(goc, lenh_gia, tmp_path):
    """#1029: gói có mục symlink / tên trùng khác hoa/thường — hai bản cùng dừng, không ký không chép."""
    for ten, them, cau in [
        ('trung', [('BaNin/SCRIPTS/A.PYD', 'ma khac', None)], 'Dừng: Gói có tên trùng (không phân biệt hoa thường): BaNin/SCRIPTS/A.PYD'),
        ('lien_ket', [('BaNin/scripts/lien_ket.py', '/etc/passwd', 0o120777)], 'Dừng: Gói có symlink: BaNin/scripts/lien_ket.py'),
    ]:
        sach = tmp_path / ten
        sach.mkdir()
        zip_goi(sach / 'goi.zip', PHIEN_BAN + 'Chế độ: máy\n')
        with zipfile.ZipFile(sach / 'goi.zip', 'a') as z:
            for ten_muc, noi_dung, mode in them:
                if mode is None:
                    z.writestr(ten_muc, noi_dung)
                else:
                    muc = zipfile.ZipInfo(ten_muc)
                    muc.create_system = 3
                    muc.external_attr = mode << 16
                    z.writestr(muc, noi_dung)
        ma, ra, loi, lenh, _ = so(goc, lenh_gia, sach, ARGV)
        assert ma == 1 and lenh == [] and cau in loi, loi


def test_ten_khong_co_utf8_nhuong(goc, lenh_gia, tmp_path):
    """Tên mục không phải ASCII mà không bật cờ UTF-8 (ZIP nén lại bằng công cụ khác): zipfile đọc theo cp437, crate zip đọc UTF-8 —
    bản Rust nhường, hai bản ra cùng tệp (kiểm chéo 24/11/2026)."""
    gia = 'BaNin/ui/BiXXXu.txt'
    zip_goi(tmp_path / 'goi.zip', PHIEN_BAN + 'Chế độ: máy\n', them={gia.removeprefix('BaNin/'): 'mẫu'})
    b = (tmp_path / 'goi.zip').read_bytes()
    assert b.count(b'BiXXXu') == 2
    (tmp_path / 'goi.zip').write_bytes(b.replace(b'BiXXXu', 'Biểu'.encode()))     # cùng số byte, cờ UTF-8 vẫn tắt
    ma, ra, loi, lenh, tep = so(goc, lenh_gia, tmp_path, ARGV)
    assert ma == 0, loi
    assert (tmp_path / 'nhuong_rust.txt').read_text(encoding='utf-8').startswith('phat-hanh-goi\t')
