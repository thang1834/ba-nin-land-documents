"""So phần thuần của thu-dgn với bản Python (scripts/ban_do) trên dữ liệu giả. Chạy từ gốc dự án:
  python -X utf8 rust/thu-nghiem/dgn/so_voi_python.py <thu-dgn.exe> <thư mục tạm> [<raw.json>…]
Đưa thêm raw.json (dữ liệu thật, để ngoài git) thì so cả dựng đa giác và giải mã nhãn trên đó. Chỉ in số, không in nội dung nhãn."""

import json
import math
import random
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, 'scripts')
from ban_do import doc_dgn, hinh_hoc, nhan, toa_do  # noqa: E402

EXE, TAM = sys.argv[1], Path(sys.argv[2])
TAM.mkdir(parents=True, exist_ok=True)
hong = 0


def chay(lenh, *tham_so):
    r = subprocess.run([EXE, lenh, *map(str, tham_so)], capture_output=True, text=True, encoding='utf-8')
    if r.returncode:
        raise SystemExit(f'{lenh} lỗi: {r.stderr}')
    return float(r.stdout.split(': ')[1].split(' ')[0])


def qua_rust(lenh, vao):
    a, b = TAM / f'{lenh}_vao.json', TAM / f'{lenh}_ra.json'
    a.write_text(json.dumps(vao, ensure_ascii=False), encoding='utf-8')
    giay = chay(lenh, a, b)
    return json.loads(b.read_text(encoding='utf-8')), giay


def ket(ten, lech, them):
    global hong
    hong += bool(lech)
    print(f'{"LỆCH" if lech else "trùng"}  {ten}: {them}')


def bo(dg):
    """Đa giác không phụ thuộc đỉnh bắt đầu."""
    ra = []
    for p in dg:
        p = [tuple(q) for q in p]
        i = p.index(min(p))
        ra.append(tuple(p[i:] + p[:i]))
    return sorted(ra)


def so_hinh_hoc(ten, doan):
    t = time.perf_counter()
    dg, tk = hinh_hoc.dung_da_giac(doan, tach_cat=True)
    gp = time.perf_counter() - t
    kq, gr = qua_rust('hinh-hoc', doan)
    a, b = bo(dg), bo(kq['da_giac'])
    chung = len(set(a) & set(b))
    tk_lech = [tk['dinh'], tk['canh'], tk['canh_cut']] != kq['thong_ke']
    dt = lambda ds: sum(abs(hinh_hoc.dien_tich(p)) for p in ds)  # noqa: E731
    ket(ten, a != b or tk_lech, f'{len(a)} / {len(b)} đa giác, giống hệt {chung}, tổng diện tích lệch {abs(dt(a) - dt(b)):.2e} m², '
                                f'Python {gp:.2f} s, Rust {gr:.4f} s')
    return gp, gr


def so_nhan(ten, texts):
    t = time.perf_counter()
    a = nhan.giai_ma_texts(texts)
    gp = time.perf_counter() - t
    b, gr = qua_rust('nhan', texts)
    lech = sum(x['lines'] != y['lines'] for x, y in zip(a, b)) + abs(len(a) - len(b))
    ket(ten, lech, f'{len(a)} nhãn, lệch {lech}, Python {gp:.3f} s, Rust {gr:.4f} s')


def mang_gia(r, n):
    """Lưới n × n thửa lệch ngẫu nhiên + đầu mút chưa nối (chữ T), đường cắt chéo không đỉnh chung, cạnh cụt, cạnh trùng."""
    x0, y0 = 432000.0, 2344000.0
    nut = [[(x0 + 20 * i + r.uniform(-4, 4), y0 + 15 * j + r.uniform(-3, 3)) for j in range(n + 1)] for i in range(n + 1)]
    doan = []
    for i in range(n + 1):
        for j in range(n + 1):
            if i < n:
                doan.append([nut[i][j], nut[i + 1][j]])
            if j < n:
                a, b = nut[i][j], nut[i][j + 1]
                doan.append([a, ((a[0] + b[0]) / 2 + r.uniform(-1, 1), (a[1] + b[1]) / 2), b])
    for _ in range(n * 3):                                # chữ T lệch tới 4 cm
        i, j, t = r.randrange(n), r.randrange(n), r.uniform(0.2, 0.8)
        a, b, c, d = nut[i][j], nut[i + 1][j], nut[i][j + 1], nut[i + 1][j + 1]
        doan.append([(a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1]) + r.uniform(0, 0.04)),
                     (c[0] + t * (d[0] - c[0]), c[1] + t * (d[1] - c[1]))])
    for _ in range(n):                                    # cắt chéo
        a = (x0 + r.uniform(0, 20 * n), y0 + r.uniform(0, 15 * n))
        g = r.uniform(0, math.tau)
        doan.append([a, (a[0] + 60 * math.cos(g), a[1] + 60 * math.sin(g))])
    return [[list(p) for p in d] for d in doan + doan[:5]]


def nhan_gia(r):
    nguoc = {v: k for k, v in nhan._TCVN3.items()}
    ten = ['Nguyễn Văn Thử', 'Trần Thị Mẫu', 'Thôn Vũ Trù Trại', 'tỉnh Bắc Ninh', 'Đơn vị: m²', 'Tổng số thửa : 37', 'Đường', 'xã', 'ODT+CLN', '12/263.9',
           'Phè', 'Ông Đỉnh', '', '125', '~', '∅ 5', 'Ðào Ðình', 'Cẩm Lý', 'của hộ ông Sủng', 'ẩm ưỡng ỷ ỵ']
    texts = []
    for k in range(4000):
        s = r.choice(ten)
        tc = ''.join(nguoc.get(c, c) for c in s)
        kieu = r.randrange(7)
        if kieu == 1:
            s = tc
        elif kieu == 2:                                   # TCVN3 → đọc nhầm 1258 → UTF-8 → cp1252
            b = nhan._byte_cp1252(tc)
            if b is not None:
                u = '﻿' + b.decode('cp1258', errors='replace')
                s = nhan._chu_cp1252(u.encode('utf-8'))
        elif kieu == 3:
            s = tc.replace('Ø', '∅').replace('Þ', '~')
        elif kieu == 4:
            s = ''.join(chr(r.choice([r.randrange(32, 256), r.randrange(0xa0, 0x100), 0x2205, 0xE001, 0x1EC5])) for _ in range(r.randrange(12)))
        elif kieu == 5:
            s = 'Âm C' + tc
        texts.append({'level': f'Level {r.randrange(6)}', 'lines': [s] * r.choice([1, 1, 2]), 'x': 0.0, 'y': float(k)})
    return texts


def dxf_gia(p):
    """DXF có block xoay / co giãn / lật / lồng nhau, chữ căn giữa, MTEXT nhiều mã, phần tử lật (extrusion 0,0,-1)."""
    import ezdxf
    doc = ezdxf.new('R2010')
    k = doc.blocks.new('KH', base_point=(1, 2))
    k.add_line((0, 0), (5, 1), dxfattribs={'layer': 'Level 4'})
    k.add_lwpolyline([(0, 0), (3, 0), (3, 2)], close=True, dxfattribs={'layer': 'Level 11'})
    k.add_text('NguyÔn', dxfattribs={'layer': 'Level 13', 'insert': (1, 1)})
    k.add_mtext('mét\\Phai', dxfattribs={'layer': 'Level 13', 'insert': (2, 2)})
    k2 = doc.blocks.new('LONG')
    k2.add_blockref('KH', (10, 10), dxfattribs={'rotation': 30, 'xscale': 2, 'yscale': 2})
    k3 = doc.blocks.new('LONG3')
    k3.add_blockref('LONG', (1, 1), dxfattribs={'rotation': 15})
    m = doc.modelspace()
    for i, (xs, ys, g) in enumerate([(1, 1, 0), (2, 2, 33), (-1, 1, 10), (1, -1, 200), (0.5, 0.5, -77), (-2, -2, 5)]):
        m.add_blockref('KH', (432000 + 50 * i, 2344000), dxfattribs={'xscale': xs, 'yscale': ys, 'rotation': g})
        m.add_blockref('LONG3', (432000 + 50 * i, 2344100), dxfattribs={'xscale': xs, 'yscale': ys, 'rotation': g})
    m.add_blockref('KH', (-432000, 2344200), dxfattribs={'extrusion': (0, 0, -1), 'rotation': 40})
    m.add_text('99.5 %%c %%d%%p%%u^I^ x', dxfattribs={'insert': (1, 2), 'align_point': (5, 6), 'halign': 1})
    m.add_text('LUC', dxfattribs={'insert': (-7, 8), 'extrusion': (0, 0, -1)})
    m.add_lwpolyline([(-1, 1), (-2, 2), (-3, 1)], dxfattribs={'extrusion': (0, 0, -1)})
    m.add_polyline2d([(1, 1), (2, 2), (3, 1)], close=True)
    m.add_mtext('{\\fArial|b0;Th\\H2.5x;öa} \\C1;1\\P\\S1/2;ab\\~c \\\\ %%d\\P' + 'dài ' * 100)
    doc.saveas(p)


r = random.Random(22112026)
for n in (8, 25, 60):
    so_hinh_hoc(f'dựng đa giác, lưới giả {n}×{n}', mang_gia(r, n))
so_nhan('giải mã nhãn giả', nhan_gia(r))
ds = [[r.uniform(380000, 560000), r.uniform(2300000, 2420000)] for _ in range(20000)]
t = time.perf_counter()
lon, lat = toa_do.vn2000_sang_wgs84(*zip(*ds), 107.0)
gp = time.perf_counter() - t
kq, gr = qua_rust('toa-do', ds)
xa = max(max(abs(a - p[0]) * 103600, abs(b - p[1]) * 110600) for a, b, p in zip(lon, lat, kq))
lam_tron = sum((round(a, 7), round(b, 7)) != (round(p[0], 7), round(p[1], 7)) for a, b, p in zip(lon, lat, kq))
ket('VN-2000 → WGS84', lam_tron > 0, f'{len(ds)} điểm, lệch xa nhất {xa * 1000:.6f} mm, khác sau làm tròn 7 số lẻ: {lam_tron}, '
                                     f'Python {gp:.3f} s, Rust {gr:.3f} s')
p = TAM / 'gia.dxf'
dxf_gia(p)
a = doc_dgn.doc_dxf(p, log=lambda s: None)
chay('dxf', 'python', p, TAM / 'gia.json')
b = json.loads((TAM / 'gia.json').read_text(encoding='utf-8'))
lech = abs(len(a['doan']) - len(b['doan'])) + abs(len(a['texts']) - len(b['texts']))
xa = 0.0
for x, y in zip(a['doan'], b['doan']):
    lech += (x['level'], x['kind'], len(x['pts'])) != (y['level'], y['kind'], len(y['pts']))
    xa = max([xa] + [math.dist(p, q) for p, q in zip(x['pts'], y['pts'])])
for x, y in zip(a['texts'], b['texts']):
    lech += (x['level'], x['lines']) != (y['level'], y['lines'])
    xa = max(xa, math.dist((x['x'], x['y']), (y['x'], y['y'])))
ket('đọc DXF giả', lech or xa > 1e-6, f'{len(a["doan"])} đoạn, {len(a["texts"])} nhãn, lệch {lech}, tọa độ lệch xa nhất {xa:.2e}')
am = sum(x['x'] < 0 for x in a['texts']) + sum(any(q[0] < 0 for q in x['pts']) for x in a['doan'])
print(f'       (phần tử bản Python trả tọa độ đổi dấu vì lật: {am})')

tong = [0.0, 0.0]
for f in sys.argv[3:]:
    raw = json.loads(Path(f).read_text(encoding='utf-8'))
    ten = f'{Path(f).parts[-3]}/{Path(f).stem}'
    for i, g in enumerate(so_hinh_hoc(f'đa giác {ten}', [s['pts'] for s in raw['doan']])):
        tong[i] += g
    so_nhan(f'nhãn {ten}', raw['texts'])
if sys.argv[3:]:
    print(f'tổng dựng đa giác: Python {tong[0]:.1f} s, Rust {tong[1]:.2f} s')
print('SỐ MỤC LỆCH:', hong)
sys.exit(hong > 0)
