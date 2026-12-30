"""Kiểm chéo `banin xuat-ban-do` (24/11/2026), khác cấu trúc tests/test_ban_do_rust.py: dữ liệu thô sinh ngẫu nhiên có hạt cố định
(mạng ranh xiên nhiều cạnh cùng góc / chồng / chữ T / lệch dưới dung sai, nhiều level, nhãn text node / phân số / TCVN3 / chuyển mã
hai lần, file tổng) và đầu vào lạ (chữ NFD, tọa độ âm / ngoài khung WGS84, điểm trùng, đoạn một điểm, --out .). Bản Rust phải ra
cùng nhật ký, mã thoát, JSON tờ với scripts/xuat_ban_do.py, hoặc nhường (mã 75, không in / ghi gì). Cần nhị phân banin."""

import json
import os
import random
import subprocess
import sys
import unicodedata
from pathlib import Path

import pytest

import lenh_rust
from test_banin_lenh import nhi_phan

GOC = Path(__file__).resolve().parents[1]
SCRIPT = GOC / 'scripts' / 'xuat_ban_do.py'
X0, Y0 = 406503.0, 2351807.0
LEVEL = ['Level 10', 'Level 23', 'Level 31', 'Level 2', 'Level 45', 'Level 58', 'Level 25', '_0', 'Level 11', '10']
TEN = ['NguyÔn V¨n A', 'Th«n §«ng', 'TrÇn ThÞ B', 'Lª V¨n C', 'ï»¿ThÂ«n VÌ£ TrÃ¯', 'Ðào Văn D', 'x·', 'TDP 3']
MA = ['ONT', 'LUC', 'CLN', 'DGT', 'ODT+CLN', 'XYZ']

can_nhi_phan = pytest.mark.skipif(nhi_phan() is None, reason='chưa dựng nhị phân banin (cargo build --release -p banin trong rust/)')


def _luoi(r, so_to, goc=(X0, Y0)):
    """Một tờ: lưới n × n ô trên hai trục xiên (cạnh thẳng hàng nối nhiều ô, cạnh trùng level khác, chéo cắt ngang), nhãn đủ kiểu."""
    n, s = r.randint(3, 5), r.choice([8.0, 12.0])
    ux, uy = r.choice([((0.6 * s, 0.8 * s), (-0.8 * s, 0.6 * s)), ((s, 0.0), (s / 2, s))])
    p = {}
    for i in range(n + 1):
        for j in range(n + 1):
            x, y = goc[0] + i * ux[0] + j * uy[0], goc[1] + i * ux[1] + j * uy[1]
            k = r.random()
            p[i, j] = [x + (r.choice([0.0015, 0.03]) if k < 0.08 else 0.0), y]
    lv = r.choice(['Level 10', 'Level 24'])
    doan = []
    for a in range(n + 1):
        b = 0
        while b < n:
            d = r.choice([1, 1, 2, 3])
            for ke in ((lambda t: p[a, t]), (lambda t: p[t, a])):
                if r.random() < 0.9:
                    pts = [ke(t) for t in range(b, min(n, b + d) + 1)]
                    doan.append({'level': lv if r.random() < 0.8 else r.choice(LEVEL), 'kind': 'line',
                                 'pts': [pts[0], pts[-1]] if r.random() < 0.3 else pts})
            b += d
    for _ in range(r.randint(0, 4)):
        u, v = r.choice(list(p)), r.choice(list(p))
        doan.append({'level': r.choice(LEVEL), 'kind': 'line', 'pts': [p[u], p[v]]})
    if r.random() < 0.3:
        doan += [{'level': 'Level 11', 'kind': 'line', 'pts': [[goc[0] + 2 + k, goc[1] + 2], [goc[0] + 2.4 + k, goc[1] + 2.3]]}
                 for k in range(6)]
    if r.random() < 0.3:
        doan += [{'level': 'Level 25', 'kind': 'line', 'pts': [[goc[0] + 4.1 * t, goc[1] + 7 * k + (t % 3) * 0.6] for t in range(12)]}
                 for k in range(3)]
    texts, so = [], r.sample(range(1, n * n + 4), n * n)
    dt = abs(ux[0] * uy[1] - ux[1] * uy[0])
    for i in range(n):
        for j in range(n):
            if r.random() < 0.2:
                continue
            x = (p[i, j][0] + p[i + 1, j + 1][0]) / 2 + r.uniform(-1, 1)
            y = (p[i, j][1] + p[i + 1, j + 1][1]) / 2 + r.uniform(-1, 1)
            st, nh = str(so.pop()), str(round(dt * r.choice([1, 1, 1.015, 1.4]), 1))
            lv_n = r.choice(['Level 13', 'Level 13', 'L5'])
            k = r.random()
            if k < 0.4:
                lines = [st, nh.replace('.', r.choice('.,')), r.choice(MA), r.choice(TEN), r.choice(TEN)][:r.randint(1, 5)]
            elif k < 0.55:
                lines = [f'{st}/{nh}']
            elif k < 0.65:
                lines = [str(so_to), st, r.choice(MA)]
            else:
                texts.append({'level': lv_n, 'lines': [st], 'x': x, 'y': y + 1.5})
                lines, y = [nh if r.random() < 0.7 else r.choice(TEN + MA)], y - 1.7
            texts.append({'level': lv_n, 'lines': lines, 'x': x, 'y': y})
    if r.random() < 0.4:
        texts.append({'level': '_0', 'lines': [f'Tæng sè thöa : {r.randint(0, n * n + 2)}'], 'x': goc[0], 'y': goc[1] - 30})
    if r.random() < 0.2:
        texts.append({'level': 'Level 13', 'lines': [str(r.randint(1, 30))], 'x': goc[0] - 15, 'y': goc[1] - 2})
    return {'doan': doan, 'texts': texts}


def _file_tong(r, so):
    doan, texts = [], []
    for k, s in enumerate(so):
        a = 500.0 * k
        doan.append({'level': 'Level 63', 'kind': 'shape', 'pts': [[X0 + a, Y0], [X0 + a + 700, Y0], [X0 + a + 700, Y0 + 700],
                                                                    [X0 + a, Y0 + 700], [X0 + a, Y0]]})
        texts.append({'level': 'Level 63', 'lines': [f'TỜ SỐ {s}'], 'x': X0 + a + 350, 'y': Y0 - 20})
    for k in range(len(so)):
        t = _luoi(r, 0, (X0 + 420.0 * k + 150, Y0 + 200))
        doan += t['doan']
        texts += t['texts']
    return {'doan': doan, 'texts': texts}


def _ghi(goc, raws):
    """raws {tên .dgn: (tên raw, dữ liệu thô)} → [đường dẫn .dgn]; raw chép vào goc/a/raw và goc/b/raw."""
    files = []
    for f, (ten, raw) in raws.items():
        p = goc / 'dgn' / f
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(f.encode())
        files.append(str(p))
        for ra in 'ab':
            (goc / ra / 'raw').mkdir(parents=True, exist_ok=True)
            (goc / ra / 'raw' / f'{ten}.raw.json').write_text(json.dumps(raw, ensure_ascii=False), encoding='utf-8')
    return files


def _chay(lenh, cwd=GOC, **bien):
    r = subprocess.run(lenh, cwd=cwd, capture_output=True, text=True, encoding='utf-8', env={**os.environ, 'PYTHONUTF8': '1', **bien})
    return r.returncode, r.stdout


def _hai_ban(files, a, b, *them, cwd=GOC):
    kp = _chay([sys.executable, '-X', 'utf8', str(SCRIPT), '--dgn', *files, '--out', str(a), '--tu-raw', *them], cwd)
    kr = _chay([nhi_phan(), 'xuat-ban-do', '--dgn', *files, '--out', str(b), '--tu-raw', *them], cwd, BANIN_GOC=str(GOC))
    return kp, kr


def _log(s, out):
    """Giai đoạn 2 bản Python in theo tờ xong trước: bỏ "[k/n]" và xếp lại."""
    dong = s.replace(str(out), '<out>').splitlines()
    i = next((k for k, x in enumerate(dong) if x.startswith('GIAI ĐOẠN 2/2')), len(dong))
    return dong[:i + 1], sorted(x.split('] ', 1)[1] if x.startswith('  [') else x for x in dong[i + 1:-1]), dong[-1:]


def _to(p):
    t = json.loads(p.read_text(encoding='utf-8'))
    t.pop('xuat_luc')
    t['thong_ke']['bo_level'] = dict(sorted(t['thong_ke']['bo_level'].items()))
    return json.dumps(t, ensure_ascii=False)


def _so(goc, kp, kr):
    assert kr[0] != lenh_rust.CODE_YIELD, kr
    assert kp[0] == kr[0] and _log(kp[1], goc / 'a') == _log(kr[1], goc / 'b'), (kp, kr)
    ten = sorted(p.name for p in (goc / 'a').glob('*.json'))
    assert ten == sorted(p.name for p in (goc / 'b').glob('*.json'))
    for t in ten:
        assert _to(goc / 'b' / t) == _to(goc / 'a' / t), t
    return ten


@can_nhi_phan
@pytest.mark.parametrize('hat', [3, 11])
def test_ngau_nhien_trung_ban_python(tmp_path, hat):
    r = random.Random(hat)
    raws = {f'DC{s}.dgn': (str(s), _luoi(r, s)) for s in range(40, 48)}
    raws['tong ban do.dgn'] = ('_tong_tong_ban_do', _file_tong(r, [70 + hat, 80 + hat]))
    files = _ghi(tmp_path, raws)
    ten = _so(tmp_path, *_hai_ban(files, tmp_path / 'a', tmp_path / 'b', '--song-song', '2'))
    assert len(ten) == 10
    tk = [json.loads((tmp_path / 'a' / t).read_text(encoding='utf-8'))['thong_ke'] for t in ten]
    assert sum(t['co_so_thua'] for t in tk) > 50 and any(t.get('bo_ngoai_khung') is not None for t in tk)


@can_nhi_phan
def test_dau_vao_la(tmp_path):
    """Chữ NFD, tờ ngoài khung WGS84 (tọa độ âm), điểm trùng liên tiếp, đoạn một điểm, nhãn 6 chữ số, "Tổng số thửa : 0"."""
    nfd = {'doan': [{'level': 'Level 10', 'kind': 'shape', 'pts': [[X0, Y0], [X0 + 30, Y0], [X0 + 30, Y0], [X0 + 30, Y0 + 20],
                                                                    [X0, Y0 + 20], [X0, Y0]]},
                    {'level': 'Level 10', 'kind': 'line', 'pts': [[X0 + 15, Y0]]}, {'level': 'Level 10', 'kind': 'line',
                                                                                    'pts': [[X0 + 15, Y0], [X0 + 15, Y0 + 20]]}],
           'texts': [{'level': 'L1', 'lines': ['5', '300.0', 'ONT', unicodedata.normalize('NFD', 'Nguyễn Văn Ểnh'),
                                               unicodedata.normalize('NFD', 'Thôn Đông')], 'x': X0 + 5, 'y': Y0 + 10},
                     {'level': 'L1', 'lines': ['123456', unicodedata.normalize('NFD', 'TỔNG SỐ THỬA : 0')], 'x': X0 + 20, 'y': Y0 + 10}]}
    xa = {'doan': [{'level': 'Level 10', 'kind': 'line', 'pts': [[-5000.0 + x, -300.0 + y] for x, y in ((0, 0), (40, 0), (40, 40),
                                                                                                         (0, 40), (0, 0))]}],
          'texts': [{'level': 'L1', 'lines': ['2/1600'], 'x': -4980.0, 'y': -280.0}]}
    files = _ghi(tmp_path, {'DC5.dgn': ('5', nfd), 'DC6.dgn': ('6', xa)})
    kp, kr = _hai_ban(files, tmp_path / 'a', tmp_path / 'b')
    _so(tmp_path, kp, kr)
    assert kp[0] == 1 and 'nằm ngoài khung' in kp[1]


@can_nhi_phan
def test_out_cham_va_thieu_raw(tmp_path):
    """--out . (chạy trong thư mục ra): raw thiếu in 'raw\\<tờ>.raw.json' như Path('.') / 'raw' của Python, không '.\\raw'."""
    (tmp_path / 'DC7.dgn').write_bytes(b'x')
    kp = _chay([sys.executable, '-X', 'utf8', str(SCRIPT), '--dgn', 'DC7.dgn', '--out', '.', '--tu-raw', '--song-song', '2'], tmp_path)
    kr = _chay([nhi_phan(), 'xuat-ban-do', '--dgn', 'DC7.dgn', '--out', '.', '--tu-raw', '--song-song', '2'], tmp_path,
               BANIN_GOC=str(GOC))
    assert kr == kp and kp[0] == 1 and str(Path('raw') / '7.raw.json') in kp[1]


@can_nhi_phan
@pytest.mark.parametrize('sua', ['nan', 'dong_null', 'thieu_kind', 'diem_3', 'raw_hong', 'to_cu_hong'])
def test_nhuong_khi_du_lieu_la(tmp_path, sua):
    """Dữ liệu thô / tờ cũ dạng lạ: bản Rust nhường trước khi in / ghi gì."""
    r = random.Random(5)
    raw = _luoi(r, 9)
    if sua == 'nan':
        raw['doan'][0]['pts'][0][0] = float('nan')
    elif sua == 'dong_null':
        raw['texts'][0]['lines'] = [None]
    elif sua == 'thieu_kind':
        del raw['doan'][0]['kind']
    elif sua == 'diem_3':
        raw['doan'][0]['pts'][0].append(0.0)
    tong = {'tong.dgn': ('_tong_tong', _file_tong(r, [61, 62]))} if sua == 'to_cu_hong' else {}
    files = _ghi(tmp_path, {'DC9.dgn': ('9', raw), **tong})
    if sua == 'to_cu_hong':
        (tmp_path / 'b' / '61.json').write_text('{hỏng', encoding='utf-8')
    if sua == 'raw_hong':
        (tmp_path / 'b' / 'raw' / '9.raw.json').write_bytes(b'{"doan": [')
    kr = _chay([nhi_phan(), 'xuat-ban-do', '--dgn', *files, '--out', str(tmp_path / 'b'), '--tu-raw'], BANIN_GOC=str(GOC))
    assert kr == (lenh_rust.CODE_YIELD, '')
    assert sorted(p.name for p in (tmp_path / 'b').iterdir()) == (['61.json', 'raw'] if sua == 'to_cu_hong' else ['raw'])


def test_ngam_tat_cong_tac_giu_lenh_python(monkeypatch, tmp_path):
    """xuat_ban_do_ngam.py, BANIN_LENH_RUST không bật: dòng lệnh y như trước khi có bản Rust ([python, -X, utf8, -u, script, …])."""
    import xuat_ban_do_ngam as XBN
    goi = {}

    class Tien:
        pid = 4321

    monkeypatch.setattr(XBN, 'LOG_DIR', tmp_path)
    monkeypatch.setattr(XBN, 'PID_FILE', tmp_path / 'dang_chay.pid')
    monkeypatch.setattr(XBN, 'background_read', lambda: None)
    monkeypatch.setattr(XBN.subprocess, 'Popen', lambda cmd, **kw: goi.setdefault('cmd', cmd) and Tien())
    monkeypatch.delenv(lenh_rust.ENV_NAME, raising=False)
    assert XBN.start(['--bo', 'x']) == 0
    assert goi['cmd'] == [sys.executable, '-X', 'utf8', '-u', str(Path(XBN.__file__).resolve().parent / 'xuat_ban_do.py'), '--bo', 'x']


@can_nhi_phan
def test_bien_bang_nhau(tmp_path):
    """Chỗ hòa / đúng ngưỡng: hai nhãn diện tích cách đều diện tích tính (min lấy cái đầu), tiêu đề "TỜ SỐ N" cách mép khung đúng 60 m
    và 2 m, raw cùng giờ sửa với .dgn (>=: dùng lại raw, không nhường)."""
    o = {'doan': [{'level': 'Level 10', 'kind': 'line', 'pts': [[X0, Y0], [X0 + 10, Y0], [X0 + 10, Y0 + 10], [X0, Y0 + 10], [X0, Y0]]}],
         'texts': [{'level': 'L1', 'lines': ['5', '99.0', '101.0'], 'x': X0 + 5, 'y': Y0 + 5}]}
    tong = {'doan': [], 'texts': []}
    for k, (s, d) in enumerate(((71, 60.0), (72, 2.0))):
        a = 500.0 * k
        tong['doan'].append({'level': 'Level 63', 'kind': 'shape', 'pts': [[X0 + a, Y0], [X0 + a + 700, Y0], [X0 + a + 700, Y0 + 700],
                                                                            [X0 + a, Y0 + 700], [X0 + a, Y0]]})
        tong['texts'].append({'level': 'Level 63', 'lines': [f'TỜ SỐ {s}'], 'x': X0 + a + 350, 'y': Y0 - d})
    files = _ghi(tmp_path, {'DC5.dgn': ('5', o), 'tong.dgn': ('_tong_tong', tong)})
    for p in [*map(Path, files), *(tmp_path / 'a' / 'raw').iterdir(), *(tmp_path / 'b' / 'raw').iterdir()]:
        os.utime(p, (2e9, 2e9))
    kp = _chay([sys.executable, '-X', 'utf8', str(SCRIPT), '--dgn', *files, '--out', str(tmp_path / 'a'), '--song-song', '2'])
    kr = _chay([nhi_phan(), 'xuat-ban-do', '--dgn', *files, '--out', str(tmp_path / 'b'), '--song-song', '2'], BANIN_GOC=str(GOC))
    assert _so(tmp_path, kp, kr) == ['5.json', '71.json', '72.json']
    assert json.loads((tmp_path / 'a' / '5.json').read_text(encoding='utf-8'))['thua'][0]['dien_tich'] == 99.0
