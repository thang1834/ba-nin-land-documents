"""Lệnh Rust `banin xuat-ban-do` (rust/crates/ban_do + rust/crates/banin/src/xuat_ban_do.rs) so với scripts/xuat_ban_do.py trên cùng dữ
liệu thô giả (--tu-raw): nhật ký, mã thoát, JSON từng tờ trùng (trừ giờ xuất `xuat_luc`; khóa `bo_level` bản Python thêm theo thứ tự
duyệt set chuỗi — đổi theo PYTHONHASHSEED — nên so không theo thứ tự). Phải đọc .dgn: bản Rust tự mở MicroStation (crate microstation; test
dùng ProgID giả, không mở MicroStation thật — đọc thật so ở rust/so_ban_do.py --microstation), cả --phien-ms > 1 (chia file cho các
phiên như _read_parallel) và --cach com (quét từng phần tử — phần duyệt phần tử so trên cây giả ở test_ban_do_com.py); nhường bản
Python khi dữ liệu thô có kiểu lạ. Phần cần nhị phân bỏ qua khi chưa dựng (`cargo build --release -p banin` trong rust/)."""

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

import lenh_rust
from test_banin_lenh import nhi_phan

GOC = Path(__file__).resolve().parents[1]
SCRIPT = GOC / 'scripts' / 'xuat_ban_do.py'
X0, Y0 = 406503.0, 2351807.0                                         # VN-2000 Bắc Giang: qua kiểm tra khung WGS84

can_nhi_phan = pytest.mark.skipif(nhi_phan() is None, reason='chưa dựng nhị phân banin (cargo build --release -p banin trong rust/)')


def d(level, *pts, kind='line'):
    return {'level': level, 'kind': kind, 'pts': [[X0 + x, Y0 + y] for x, y in pts]}


def c(level, lines, x, y):
    return {'level': level, 'lines': list(lines), 'x': X0 + x, 'y': Y0 + y}


def to_chuan_va_chinh_ly():
    """Level ranh chuẩn 10 / 31, chỉnh lý Level 2 (thêm), khung 4 nét rời, xứ đồng, nét chia không nhãn, ký hiệu."""
    doan = [d('Level 10', (0, 0), (100, 0)), d('Level 10', (100, 0), (100, 100)), d('Level 10', (100, 100), (0, 100)),
            d('Level 10', (0, 100), (0, 0)), d('Level 10', (40, 0), (40, 100)),
            d('Level 31', (35, 50), (60, 50)), d('Level 31', (60, 50), (80, 50)), d('Level 31', (80, 50), (105, 50)),
            d('Level 31', (100, 20), (130, 20), (130, 80), (100, 80)),
            d('Level 10', (130, 80), (160, 80), (160, 50), (130, 50)),
            d('Level 58', (130, 50), (160, 50)), d('Level 58', (160, 50), (160, 20), (130, 20)),
            d('Level 2', (70, 50), (70, 100)),
            d('Level 62', (-50, -50), (250, -50)), d('Level 62', (250, -50), (250, 250)),
            d('Level 62', (250, 250), (-50, 250)), d('Level 62', (-50, 250), (-50, -50)),
            d('Level 45', (-5, 30), (20, 30)), d('Level 45', (20, 30), (55, 30)), d('Level 45', (55, 30), (135, 35))]
    doan += [d('Level 11', (5 + i, 5), (5.5 + i, 5.5)) for i in range(6)]
    texts = [c('Level 13', [s], x, y) for s, x, y in
             (('1', 20, 60), ('4000.0', 20, 56.7), ('7', 55, 75), ('1500.0', 55, 71.7), ('8', 85, 75), ('1500.0', 85, 71.7),
              ('3', 70, 15), ('3000.0', 70, 11.7), ('4', 115, 50), ('1800.0', 115, 46.7))]
    texts.append(c('_0', ['Tæng sè thöa : 9'], 50, -30))                     # "Tổng số thửa" TCVN3 dưới khung
    return {'doan': doan, 'texts': texts}


def to_khong_chuan():
    """Ranh ở Level 24 / 25 (không theo phân lớp chuẩn), xứ đồng Level 45 cắt ngang hàng dưới."""
    doan = [d('Level 24', (0, 0), (150, 0), (150, 200), (0, 200), (0, 0)), d('Level 24', (0, 100), (150, 100)),
            d('Level 25', (50, 0), (50, 200)), d('Level 25', (100, 0), (100, 200)),
            d('Level 10', (300, 0), (310, 0), (310, 10), (300, 10), (300, 0)),
            d('Level 45', (-5, 30), (20, 30)), d('Level 45', (20, 30), (75, 31)), d('Level 45', (75, 31), (155, 35))]
    nhan_thua = [('1', 25, 60), ('2', 75, 60), ('3', 125, 60), ('4', 25, 160), ('5', 75, 160), ('6', 125, 160)]
    texts = [c('Level 13', [s], x, y) for s, x, y in [*nhan_thua, *[('5000.0', x, y - 3.3) for _, x, y in nhan_thua],
                                                      ('7', 305, 6), ('100.0', 305, 3)]]
    return {'doan': doan, 'texts': texts}


def to_dong_muc():
    """Đường đồng mức Level 25, nhãn độ cao Level 27 / 28, thửa 1 trùng số tờ."""
    doan = [d('10', (0, 0), (100, 0), (100, 100), (0, 100), (0, 0)), d('Level 40', (50, 0), (50, 100))]
    doan += [d('Level 25', (-1, 5 + 9 * k), *[(x, 5 + 9 * k + (x % 7) / 10) for x in range(5, 100, 9)], (101, 5 + 9 * k))
             for k in range(11)]
    t = [('1', 25, 50), ('5000.0', 25, 46.7), ('2', 75, 50), ('5000.0', 75, 46.7),
         ('250', 20, 14), ('300', 70, 23), ('256,9', 30, 80), ('.', 30, 79.5), ('429,2', 80, 80), ('.', 80, 79.5)]
    lv = {'250': 'Level 27', '300': 'Level 27', '256,9': 'Level 28', '429,2': 'Level 28', '.': 'Level 28'}
    return {'doan': doan, 'texts': [c(lv.get(s, 'Level 13'), [s], x, y) for s, x, y in t]}


def to_dat_nho():
    """Nhãn đặt nhờ, nhiều số trong một thửa, text node gCadas / kiểu cũ, chữ TCVN3 và chuyển mã hai lần, trùng số, nhãn ngoài thửa."""
    o = [((0, 0), (40, 0), (40, 17.135), (0, 17.135), (0, 0)), ((40, 0), (42, 0), (42, 4.3), (40, 4.3)),
         ((0, 17.135), (40, 17.135), (40, 17.435), (0, 17.435)), ((200, 0), (202, 0), (202, 4.3), (200, 4.3), (200, 0)),
         ((60, 0), (80, 0), (80, 20), (60, 20), (60, 0)), ((80, 0), (100, 0), (100, 20), (80, 20))]
    doan = [d('Level 10', *p) for p in o]
    texts = [c('L13', ['51', '685.4', 'LUC'], 10, 8), c('L13', ['65', '8.6', 'DGT'], 37, 3), c('L13', ['70'], 20, 25),
             c('L13', ['12.0'], 20, 21.7), c('L13', ['44', '90', 'ONT', 'NguyÔn V¨n A', 'Th«n §«ng'], 65, 15),
             c('L13', ['91/400.0'], 90, 15), c('L13', ['ODT+CLN'], 90, 10), c('L13', ['CLN'], 90, 8), c('L13', ['91'], 95, 3),
             c('L13', ['ï»¿ThÂ«n VÌ£ TrÃ¯ TrÂ¹i'], 70, 5), c('L13', ['999'], 500, 500), c('L5', ['6123'], 66, 12)]
    return {'doan': doan, 'texts': texts}


def to_bang():
    """Bảng 11 × 11 ô Level 55 (bỏ cả level), khung + mép xiên Level 63 (giữ phần xiên), lưới km, khung tờ hình chữ nhật."""
    doan = [d('Level 55', (0, 10 * i), (100, 10 * i)) for i in range(11)] + [d('Level 55', (10 * i, 0), (10 * i, 100)) for i in range(11)]
    doan += [d('Level 63', (0, 200), (0, 300), (50, 330), (90, 360), (90, 400))]
    doan += [d('Level 63', (200 + i, 0), (200 + i, 50)) for i in range(20)]
    doan += [d('Level 10', (300, 300), (340, 300), (340, 340), (300, 340), (300, 300)), d('Level 10', (320, 300), (320, 340))]
    doan += [{'level': 'Level 1', 'kind': 'line', 'pts': [[406500.0, 2351000.0], [406500.0, 2353000.0]]}]
    doan += [d('Level 62', (-100, -100), (600, -100), (600, 600), (-100, 600), (-100, -100), kind='shape')]
    texts = [c('Level 13', [s], x, y) for s, x, y in (('1', 310, 320), ('800.0', 310, 316.7), ('2', 330, 320), ('77.0', 330, 316.7))]
    texts.append(c('_0', ['Tổng số thửa : 2'], 300, -120))
    return {'doan': doan, 'texts': texts}


def file_tong():
    """Hai khung "TỜ SỐ N" (81, 82) Level 63, mỗi khung một thửa; tờ 82 còn có file riêng."""
    doan, texts = [], []
    for k, so in enumerate((81, 82)):
        a = 700.0 * k
        doan.append(d('Level 63', (a, 0), (a + 700, 0), (a + 700, 700), (a, 700), (a, 0), kind='shape'))
        texts.append(c('Level 63', [f'TỜ SỐ {so}'], a + 350, -20))
        b = a + 300
        doan += [d('Level 10', p, q) for p, q in (((b, 300), (b + 10, 300)), ((b + 10, 300), (b + 10, 310)),
                                                  ((b + 10, 310), (b, 310)), ((b, 310), (b, 300)))]
        texts.append(c('L1', ['5', '100', 'ODT', 'Lê Văn C', 'TDP 1'], b + 5, 305))
    return {'doan': doan, 'texts': texts}


def to_167_quy_hoach():
    """#1079: level quy hoạch HTKT_GT_DUONG khung bao 15×12,5 km dán kèm tờ thật 2 thửa — tự chọn level phải bỏ
    level khổng lồ (guard level_bboxes) ở cả hai bản, không dựng tờ phủ cả xã như sự cố tờ 167."""
    def o(x, y, canh=100):
        return [[(x, y), (x + canh, y)], [(x + canh, y), (x + canh, y + canh)],
                [(x + canh, y + canh), (x, y + canh)], [(x, y + canh), (x, y)]]
    doan = [d('TRANHCHAP', *p) for p in o(0, 0) + o(100, 0)]
    doan += [d('HTKT_GT_DUONG', (-7000, -6000), (8000, -6000), (8000, 6000), (-6500, 6500), (-7000, -6000)),
             d('HTKT_GT_DUONG', (-7000, -6000), (8000, 6000))]
    texts = [c('L1', ['5', '10000', 'LUC'], 50, 50), c('L1', ['6', '10000', 'LUC'], 150, 50)]
    return {'doan': doan, 'texts': texts}


BO = {'DC9.dgn': ('9', to_chuan_va_chinh_ly()), 'dc50-2.dgn': ('50', to_khong_chuan()), 'DC1.dgn': ('1', to_dong_muc()),
      'DC44 (1).dgn': ('44', to_dat_nho()), 'DC30.dgn': ('30', to_bang()), 'tong.dgn': ('_tong_tong', file_tong()),
      'DC82.dgn': ('82', to_khong_chuan()), 'DC167.dgn': ('167', to_167_quy_hoach()),
      'DC302.dgn': ('302', {'doan': [], 'texts': []})}


def bo_du_lieu(goc, ten=None, sua=None):
    """goc/dgn/*.dgn (nội dung giả) + goc/a/raw và goc/b/raw: dữ liệu thô của từng file → [đường dẫn .dgn]."""
    (goc / 'dgn').mkdir(parents=True)
    files = []
    for f, (so, raw) in BO.items():
        if ten and f not in ten:
            continue
        p = goc / 'dgn' / f
        p.write_bytes(f.encode())
        files.append(str(p))
        raw = (sua or {}).get(f, raw)
        for ra in ('a', 'b'):
            (goc / ra / 'raw').mkdir(parents=True, exist_ok=True)
            (goc / ra / 'raw' / f'{so}.raw.json').write_text(json.dumps(raw, ensure_ascii=False), encoding='utf-8')
    return files


def chay(lenh, *argv, **bien):
    env = {**os.environ, 'PYTHONUTF8': '1', **bien}
    r = subprocess.run([*lenh, *argv], cwd=GOC, capture_output=True, text=True, encoding='utf-8', env=env)
    return r.returncode, r.stdout, r.stderr


def py(*argv):
    return chay([sys.executable, '-X', 'utf8', str(SCRIPT)], *argv)


def rs(*argv, **bien):
    return chay([nhi_phan(), 'xuat-ban-do'], *argv, **bien)


def chuan_to(p):
    """JSON tờ để so: bỏ xuat_luc, bo_level theo thứ tự tên; còn lại giữ thứ tự khóa."""
    t = json.loads(p.read_text(encoding='utf-8'))
    t.pop('xuat_luc', None)
    if 'thong_ke' in t:
        t['thong_ke']['bo_level'] = dict(sorted(t['thong_ke']['bo_level'].items()))
    return json.dumps(t, ensure_ascii=False)


def chuan_log(s, out):
    """Nhật ký để so: dòng giai đoạn 2 bỏ số thứ tự "[k/n]" (bản Python in theo tờ xong trước) và xếp lại; thư mục ghi thay bằng <out>."""
    dong = s.replace(str(out), '<out>').splitlines()
    i = next((k for k, x in enumerate(dong) if x.startswith('GIAI ĐOẠN 2/2')), len(dong))
    gd2 = sorted(x.split('] ', 1)[1] if x.startswith('  [') else x for x in dong[i + 1:-1])
    return dong[:i + 1], gd2, dong[-1:]


@can_nhi_phan
@pytest.mark.parametrize('them', [[], ['--ghi-de'], ['--level', 'Level 10+Level 31'], ['--song-song', '1']])
def test_trung_ban_python(tmp_path, them):
    files = bo_du_lieu(tmp_path)
    a, b = tmp_path / 'a', tmp_path / 'b'
    (a / '81.json').write_text(json.dumps({'to': 81, 'nguon': 'DC81.dgn'}), encoding='utf-8')     # tờ 81 đã có từ file riêng
    shutil.copy(a / '81.json', b / '81.json')
    kp = py('--dgn', *files, '--out', str(a), '--tu-raw', *them)
    kr = rs('--dgn', *files, '--out', str(b), '--tu-raw', *them)
    assert kr[0] == kp[0] == 1, (kp, kr)                             # tờ 302 trống: lỗi
    assert chuan_log(kr[1], b) == chuan_log(kp[1], a), (kp[1], kr[1])
    ten = sorted(p.name for p in a.glob('*.json'))
    assert ten == sorted(p.name for p in b.glob('*.json')) and len(ten) >= 8, ten
    for t in ten:
        assert chuan_to(b / t) == chuan_to(a / t), t
    assert not list(b.glob('*.tmp'))


@can_nhi_phan
def test_dung_lai_raw_moi_hon_dgn(tmp_path):
    """Không --tu-raw: raw mới hơn .dgn thì dùng lại (dòng "dùng lại dữ liệu thô"), bản Rust làm; --to áp số tờ."""
    files = bo_du_lieu(tmp_path, ten={'DC9.dgn'})
    for ra in ('a', 'b'):
        os.utime(tmp_path / ra / 'raw' / '9.raw.json', (2e9, 2e9))
        shutil.copy(tmp_path / ra / 'raw' / '9.raw.json', tmp_path / ra / 'raw' / '19.raw.json')
    kp, kr = py('--dgn', *files, '--out', str(tmp_path / 'a')), rs('--dgn', *files, '--out', str(tmp_path / 'b'))
    assert kr[0] == kp[0] == 0 and 'dùng lại dữ liệu thô đã đọc' in kr[1]
    assert chuan_log(kr[1], tmp_path / 'b') == chuan_log(kp[1], tmp_path / 'a')
    assert chuan_to(tmp_path / 'b' / '9.json') == chuan_to(tmp_path / 'a' / '9.json')
    kr = rs('--dgn', *files, '--out', str(tmp_path / 'b'), '--to', '19', '--tu-raw')
    assert kr[0] == 0 and json.loads((tmp_path / 'b' / '19.json').read_text(encoding='utf-8'))['to'] == 19


def ustation_dang_chay():
    out = subprocess.run(['tasklist', '/FI', 'IMAGENAME eq ustation.exe', '/NH'], capture_output=True, text=True, errors='replace').stdout
    return 'ustation.exe' in out.lower()


# bản Python với MicroStation "không khởi động được" (DispatchEx giả ném lỗi): cùng đường lỗi với bản Rust khi ProgID không có
PY_KHONG_MS = ("import sys; sys.path.insert(0, 'scripts'); import win32com.client\n"
               "def _loi(*a, **k): raise OSError('COM giả')\n"
               "win32com.client.DispatchEx = _loi\n"
               "import xuat_ban_do; sys.exit(xuat_ban_do.main(sys.argv[1:]))\n")
KHONG_PROG_ID = {'BANIN_MICROSTATION_PROGID': 'Khong.Co.MicroStation.Thu'}


def bo_loi_com(s):
    return re.sub(r'(chưa đăng ký COM\): ).*', r'\1<lỗi>', s)


@can_nhi_phan
@pytest.mark.skipif(sys.platform != 'win32', reason='đọc .dgn cần Windows')
def test_doc_dgn_microstation_khong_khoi_dong_duoc(tmp_path):
    """Phải đọc .dgn (raw cũ hơn .dgn, --doc-lai): bản Rust tự mở MicroStation (không nhường). MicroStation không khởi động được (ProgID
    giả — không mở MicroStation thật): mỗi file một "✗" như bản Python, file khác vẫn dựng, mã 1, raw không đổi."""
    if ustation_dang_chay():
        pytest.skip('máy đang có ustation.exe (bản Rust báo "MicroStation đang mở" trước khi gọi COM)')
    pytest.importorskip('win32com.client')
    files = bo_du_lieu(tmp_path, ten={'DC9.dgn', 'DC1.dgn', 'tong.dgn'})
    for ra in ('a', 'b'):
        os.utime(tmp_path / ra / 'raw' / '9.raw.json', (1e9, 1e9))
    cu = (tmp_path / 'b' / 'raw' / '9.raw.json').read_bytes()
    kr = rs('--dgn', *files, '--out', str(tmp_path / 'b'), '--song-song', '2', **KHONG_PROG_ID)
    kp = chay([sys.executable, '-X', 'utf8', '-c', PY_KHONG_MS], '--dgn', *files, '--out', str(tmp_path / 'a'), '--song-song', '2')
    assert kr[0] == kp[0] == 1, (kr, kp)
    assert 'Không khởi động được MicroStation (chưa cài hoặc chưa đăng ký COM): ' in kr[1]
    assert chuan_log(bo_loi_com(kr[1]), tmp_path / 'b') == chuan_log(bo_loi_com(kp[1]), tmp_path / 'a')
    assert (tmp_path / 'b' / 'raw' / '9.raw.json').read_bytes() == cu
    assert chuan_to(tmp_path / 'b' / '1.json') == chuan_to(tmp_path / 'a' / '1.json')
    for f, argv in ((files, ['--doc-lai']), ([files[0]], ['--doc-lai', '--to', '9'])):
        kr = rs('--dgn', *f, '--out', str(tmp_path / 'b'), '--song-song', '2', *argv, **KHONG_PROG_ID)
        kp = chay([sys.executable, '-X', 'utf8', '-c', PY_KHONG_MS], '--dgn', *f, '--out', str(tmp_path / 'a'), '--song-song', '2', *argv)
        assert kr[0] == kp[0] == 1 and chuan_log(bo_loi_com(kr[1]), tmp_path / 'b') == chuan_log(bo_loi_com(kp[1]), tmp_path / 'a')
        assert kr[1].count('khởi động MicroStation (ngầm)…') == len(f)


# win32com giả cho bản Python, kể cả tiến trình con của --phien-ms > 1 (spawn chép sys.path của cha): DispatchEx ném lỗi như MicroStation
# chưa cài — cùng đường lỗi với bản Rust khi ProgID không có
WIN32COM_GIA = "def DispatchEx(*a, **k):\n    raise OSError('COM giả')\n"


def com_gia(goc):
    d = goc / 'com_gia' / 'win32com'
    d.mkdir(parents=True)
    (d / '__init__.py').write_text('', encoding='utf-8')
    (d / 'client.py').write_text(WIN32COM_GIA, encoding='utf-8')
    return {'PYTHONPATH': str(d.parent)}


@can_nhi_phan
@pytest.mark.skipif(sys.platform != 'win32', reason='đọc .dgn cần Windows')
@pytest.mark.parametrize('phien, them', [('2', []), ('3', []), ('2', ['--doc-lai']), ('9', ['--doc-lai']), ('1', ['--cach', 'com']),
                                         ('3', ['--doc-lai', '--cach', 'com'])])
def test_nhieu_phien_ms_khong_khoi_dong_duoc(tmp_path, phien, them):
    """`--phien-ms` > 1 và hơn một file cần MicroStation: bản Rust làm như `_read_parallel` (không nhường) — chia file vòng tròn cho
    min(K, số file) phiên ("K phiên MicroStation ngầm, mỗi phiên … file"), phiên không khởi động được rút lui, file của nó đọc tuần tự sau
    bằng một phiên theo thứ tự phiên rút lui (mỗi file lại "khởi động…" và "✗"); file có raw còn mới dùng lại ngay. MicroStation giả không
    khởi động được ở cả hai bản: nhật ký, mã thoát, raw, tờ trùng. `--cach com` (một / nhiều phiên) đi cùng đường phiên."""
    if ustation_dang_chay():
        pytest.skip('máy đang có ustation.exe (bản Rust báo "MicroStation đang mở" trước khi gọi COM)')
    files = bo_du_lieu(tmp_path, ten={'DC9.dgn', 'DC1.dgn', 'DC30.dgn', 'tong.dgn', 'DC82.dgn'})
    for ra in ('a', 'b'):
        for t in ('9', '1', '_tong_tong', '82'):
            os.utime(tmp_path / ra / 'raw' / f'{t}.raw.json', (1e9, 1e9))
    cu = {p.name: p.read_bytes() for p in (tmp_path / 'b' / 'raw').iterdir()}
    argv = ['--dgn', *files, '--phien-ms', phien, '--song-song', '2', *them]
    kr = rs(*argv, '--out', str(tmp_path / 'b'), **KHONG_PROG_ID)
    kp = chay([sys.executable, '-X', 'utf8', str(SCRIPT)], *argv, '--out', str(tmp_path / 'a'), **com_gia(tmp_path))
    assert kr[0] == kp[0] == 1, (kr, kp)
    k = min(int(phien), 5 if '--doc-lai' in them else 4)
    assert kr[1].count('rút lui: Không khởi động được MicroStation') == (k if k > 1 else 0)
    assert (f'  {k} phiên MicroStation ngầm, mỗi phiên ' in kr[1]) is (k > 1)
    assert chuan_log(bo_loi_com(kr[1]), tmp_path / 'b') == chuan_log(bo_loi_com(kp[1]), tmp_path / 'a'), (kp[1], kr[1])
    assert {p.name: p.read_bytes() for p in (tmp_path / 'b' / 'raw').iterdir()} == cu
    ten = sorted(p.name for p in (tmp_path / 'a').glob('*.json'))
    assert ten == sorted(p.name for p in (tmp_path / 'b').glob('*.json'))
    for t in ten:
        assert chuan_to(tmp_path / 'b' / t) == chuan_to(tmp_path / 'a' / t), t


@can_nhi_phan
def test_nhuong_khi_raw_la(tmp_path):
    """Dữ liệu thô có số nguyên: mã 75, không in, không ghi gì; lý do vào BANIN_LENH_NHUONG. Lớp bọc lenh_rust khi đó chạy bản Python.
    `--phien-ms` > 1 và `--cach com` không nhường nữa (28/11/2026)."""
    files = bo_du_lieu(tmp_path, ten={'DC9.dgn', 'DC1.dgn'})
    b = tmp_path / 'b'
    # --phien-ms 2 mà chỉ một file cần MicroStation: bản Python đọc tuần tự → bản Rust làm (ProgID giả: báo ✗)
    if sys.platform == 'win32' and not ustation_dang_chay():
        ma, o, _ = rs('--dgn', files[0], '--out', str(b), '--doc-lai', '--phien-ms', '2', **KHONG_PROG_ID)
        assert ma == 1 and 'GIAI ĐOẠN 1/2: đọc 1 file DGN qua MicroStation (2 phiên ngầm)' in o
    # số nguyên trong dữ liệu thô (bản Python giữ int khi làm tròn) → nhường; lớp bọc chạy bản Python ra cùng kết quả
    nguyen = {'doan': [{'level': 'Level 10', 'kind': 'line', 'pts': [[406503, 2351807], [406513, 2351807], [406513, 2351817],
                                                                     [406503, 2351817], [406503, 2351807]]}], 'texts': []}
    (b / 'raw' / '9.raw.json').write_text(json.dumps(nguyen), encoding='utf-8')
    (tmp_path / 'a' / 'raw' / '9.raw.json').write_text(json.dumps(nguyen), encoding='utf-8')
    assert rs('--dgn', *files, '--out', str(b), '--tu-raw')[:2] == (lenh_rust.CODE_YIELD, '')
    boc = [sys.executable, '-X', 'utf8', str(Path(lenh_rust.__file__).resolve()), nhi_phan(), 'xuat-ban-do', str(SCRIPT)]
    kb = chay(boc, '--dgn', *files, '--out', str(b), '--tu-raw')
    kp = py('--dgn', *files, '--out', str(tmp_path / 'a'), '--tu-raw')
    assert kb[0] == kp[0] == 0 and chuan_log(kb[1], b) == chuan_log(kp[1], tmp_path / 'a')
    assert chuan_to(b / '9.json') == chuan_to(tmp_path / 'a' / '9.json')


@can_nhi_phan
def test_khong_co_file_va_to_nhieu_file(tmp_path):
    files = bo_du_lieu(tmp_path, ten={'DC9.dgn', 'DC1.dgn'})
    for argv in (['--to', '5', '--dgn', *files, '--out', str(tmp_path / 'b')],):
        assert rs(*argv)[:2] == py(*argv)[:2] == (1, '--to chỉ dùng khi xuất một file\n')
    assert rs('--dgn', '--out', 'x', '--to', 'a')[0] == py('--dgn', '--out', 'x', '--to', 'a')[0] == 2


def test_chon_ban_xuat_ban_do(monkeypatch, tmp_path):
    """BANIN_LENH_RUST có xuat-ban-do: runner / xuat_ban_do_ngam chạy qua lớp bọc (nhường bản Python khi DXF / tờ dạng lạ…)."""
    tep = tmp_path / 'banin.exe'
    tep.write_bytes(b'')
    monkeypatch.setenv(lenh_rust.ENV_FILE, str(tep))
    monkeypatch.setenv(lenh_rust.ENV_NAME, 'xuat-ban-do')
    assert lenh_rust.command(SCRIPT, ['--bo', 'a'], 'py') == ['py', '-X', 'utf8', str(Path(lenh_rust.__file__).resolve()), str(tep),
                                                            'xuat-ban-do', str(SCRIPT), '--bo', 'a']
    monkeypatch.delenv(lenh_rust.ENV_NAME)
    assert lenh_rust.command(SCRIPT, ['--bo', 'a'], 'py') == ['py', '-X', 'utf8', str(SCRIPT), '--bo', 'a']
