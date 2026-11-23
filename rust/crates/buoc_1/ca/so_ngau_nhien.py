"""So bản Python và bản Rust của Bước 1 trên hàng nghìn ca ngẫu nhiên có cấu trúc (sinh bằng sinh_ca.py, dữ liệu giả).

    cargo build --release -p buoc_1 --examples        # trong rust/
    python -X utf8 rust/crates/buoc_1/ca/so_ngau_nhien.py [--so 3000] [--hat 1] [--nhi-phan <so_json>] [--luu <thư mục>]

Bản Python chạy qua py_b1 (song song nhiều tiến trình), bản Rust qua ví dụ `so_json` (một lần, mọi ca qua stdin). So chuỗi
`json.dumps` của hai kết quả (phân biệt 12 và 12.0, giữ thứ tự khóa). In số ca trùng / lệch / bản Rust nhường (khong_chac); ca lệch
ghi vào --luu (mặc định không ghi). Ca py_b1 đánh dấu "nhuong" (tên cột trùng) thì bản Rust phải nhường.
"""

import argparse
import copy
import json
import multiprocessing
import os
import random
import subprocess
import sys
from pathlib import Path

THU_MUC = Path(__file__).resolve().parent
sys.path.insert(0, str(THU_MUC))


def _mot(arg):
    hat, i = arg
    import py_b1
    import sinh_ca
    rng = random.Random(hat * 1_000_003 + i)
    ca = sinh_ca.sinh_phan_loai(rng) if i % 3 else sinh_ca.sinh_tach(rng)
    ca['ten'] = f'hat{hat}_{i}'
    ca = copy.deepcopy(ca)
    kq = py_b1.goi(ca)
    return ca, kq


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--so', type=int, default=3000)
    ap.add_argument('--hat', type=int, default=1)
    ap.add_argument('--nhi-phan', default=None)
    ap.add_argument('--luu', default=None)
    a = ap.parse_args()
    goc = THU_MUC.parents[3]
    nhi_phan = a.nhi_phan or str(Path(os.environ.get('CARGO_TARGET_DIR', goc / 'rust' / 'target')) / 'release' / 'examples' / 'so_json')
    with multiprocessing.Pool() as p:
        cap = p.map(_mot, [(a.hat, i) for i in range(a.so)], chunksize=20)
    import py_b1
    vao = json.dumps({'danh_muc': py_b1.DANH_MUC, 'ca': [c for c, _ in cap]}, ensure_ascii=False)
    r = subprocess.run([nhi_phan], input=vao.encode('utf-8'), capture_output=True, check=True)
    ra = json.loads(r.stdout.decode('utf-8'))
    trung, lech, nhuong = 0, [], {}
    for (ca, kq), kr in zip(cap, ra, strict=True):
        if 'nhuong' in kq and 'khong_chac' not in kr:
            lech.append({'ca': ca, 'python': kq, 'rust': kr})
            continue
        if 'khong_chac' in kr:
            nhuong[kr['khong_chac']] = nhuong.get(kr['khong_chac'], 0) + 1
            continue
        if json.dumps(kq, ensure_ascii=False) == json.dumps(kr, ensure_ascii=False):
            trung += 1
        else:
            lech.append({'ca': ca, 'python': kq, 'rust': kr})
    print(f'{a.so} ca: trùng {trung}, lệch {len(lech)}, Rust nhường {sum(nhuong.values())} {nhuong or ""}')
    for x in lech[:10]:
        print('  lệch:', x['ca']['ten'])
    if a.luu and lech:
        Path(a.luu).mkdir(parents=True, exist_ok=True)
        (Path(a.luu) / f'lech_{a.hat}.json').write_text(json.dumps(lech, ensure_ascii=False), encoding='utf-8')
    return 1 if lech else 0


if __name__ == '__main__':
    sys.exit(main())
