"""So bản Rust với bản Python trên hàng nghìn ca ngẫu nhiên có cấu trúc (dữ liệu bịa, không ghi ra đĩa ngoài thư mục tạm).

    python -X utf8 rust/crates/buoc_2/ca/so_ngau_nhien.py [--so 3000] [--hat 1] [--ham merge danh_dau_dong …] [--in-lech 3]

Dựng ví dụ `so_json` (cargo build --release -p buoc_2 --example so_json), sinh ca bằng ca_b2.py, đưa từng ca qua stdin của ví dụ, so kết
quả JSON. In số ca, số lệch, số ca bản Rust trả "không chắc" (nơi gọi dùng bản Python) theo từng hàm.
"""

import argparse
import json
import os
import random
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ca_b2 as C  # noqa: E402

RUST = Path(__file__).resolve().parents[3]


def nhi_phan():
    subprocess.run(['cargo', 'build', '--release', '-q', '-p', 'buoc_2', '--example', 'so_json'], cwd=RUST, check=True)
    dich = Path(os.environ.get('CARGO_TARGET_DIR', RUST / 'target'))
    f = dich / 'release' / 'examples' / ('so_json.exe' if os.name == 'nt' else 'so_json')
    return f


def chuan(v):
    return json.loads(json.dumps(v, ensure_ascii=False))


def cho_lech(a, b, duong='$'):
    """Vị trí lệch đầu tiên (không in giá trị dài)."""
    if type(a) is not type(b) and not (isinstance(a, (int, float)) and isinstance(b, (int, float)) and type(a) is type(b)):
        return f'{duong}: kiểu {type(a).__name__} ≠ {type(b).__name__}'
    if isinstance(a, dict):
        for k in list(a) + [k for k in b if k not in a]:
            if k not in a or k not in b:
                return f'{duong}.{k}: chỉ một bên có'
            x = cho_lech(a[k], b[k], f'{duong}.{k}')
            if x:
                return x
        return None
    if isinstance(a, list):
        for i, (x, y) in enumerate(zip(a, b)):
            z = cho_lech(x, y, f'{duong}[{i}]')
            if z:
                return z
        return f'{duong}: dài {len(a)} ≠ {len(b)}' if len(a) != len(b) else None
    return None if a == b else f'{duong}: {str(a)[:120]!r} ≠ {str(b)[:120]!r}'


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--so', type=int, default=3000, help='tổng số ca (chia đều theo hàm)')
    ap.add_argument('--hat', type=int, default=1)
    ap.add_argument('--ham', nargs='*', default=list(C.SINH))
    ap.add_argument('--in-lech', type=int, default=3, help='số ca lệch in chi tiết mỗi hàm')
    ap.add_argument('--luu-lech', default=None, help='ghi các ca lệch ra file JSON này')
    a = ap.parse_args()
    f = nhi_phan()
    r = random.Random(a.hat)
    ca, kq = [], []
    t0 = time.time()
    with C.thu_muc_tam() as tam:
        for i in range(a.so):
            ten = a.ham[i % len(a.ham)]
            x = C.sinh(ten, r, tam)
            if x is not None:
                ca.append(chuan(x[0]))
                kq.append(chuan(x[1]))
    t1 = time.time()
    p = subprocess.run([str(f)], input='\n'.join(json.dumps(c, ensure_ascii=False) for c in ca), capture_output=True, text=True,
                       encoding='utf-8', check=True)
    ra = [json.loads(x) for x in p.stdout.splitlines()]
    dem, lech, kc = Counter(), Counter(), Counter()
    ly_do, ca_lech = Counter(), []
    da_in = Counter()
    for c, k, x in zip(ca, kq, ra):
        ten = c[0]
        dem[ten] += 1
        if isinstance(x, dict) and set(x) == {'khong_chac'}:
            kc[ten] += 1
            ly_do[x['khong_chac']] += 1
            continue
        z = cho_lech(k, x)
        if z:
            lech[ten] += 1
            ca_lech.append([c, k, x])
            if da_in[ten] < a.in_lech:
                da_in[ten] += 1
                print(f'LỆCH {ten}: {z}')
    print(f'\n{len(ca)} ca (sinh {t1 - t0:.0f} giây, Rust {time.time() - t1:.1f} giây)')
    for ten in sorted(dem):
        print(f'  {ten:15} {dem[ten]:6} ca  lệch {lech[ten]:4}  không chắc {kc[ten]:4}')
    if ly_do:
        print('  lý do không chắc:', ', '.join(f'{k} {n}' for k, n in ly_do.most_common()))
    if a.luu_lech and ca_lech:
        Path(a.luu_lech).write_text(json.dumps(ca_lech, ensure_ascii=False), encoding='utf-8')
    return 1 if lech else 0


if __name__ == '__main__':
    sys.exit(main())
