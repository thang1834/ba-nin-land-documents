"""So bản Rust với bản Python trên hàng nghìn ca ngẫu nhiên có cấu trúc (dữ liệu giả, sinh như sinh_ca.py) — không ghi ca ra file.

  cd rust && cargo build --release -p buoc_5 --examples
  python -X utf8 rust/crates/buoc_5/ca/so_ngau_nhien.py [số ca, mặc định 3000] [hạt giống]

Nhị phân ví dụ `so` tìm ở BUOC5_SO, CARGO_TARGET_DIR, rust/target. In số ca, số lệch (kèm vài ca lệch đầu), số ca bản Rust nhường
bản Python (KhongChac) theo hàm; mã thoát 1 khi có lệch.
"""

import json
import os
import random
import subprocess
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sinh_ca as S  # noqa: E402


def nhi_phan():
    ten = 'so.exe' if os.name == 'nt' else 'so'
    cho = [os.environ.get('BUOC5_SO')]
    for goc in (os.environ.get('CARGO_TARGET_DIR'), S.GOC_DU_AN / 'rust' / 'target'):
        if goc:
            cho += [Path(goc) / 'release' / 'examples' / ten, Path(goc) / 'debug' / 'examples' / ten]
    for p in cho:
        if p and Path(p).is_file():
            return str(p)
    raise SystemExit('Chưa dựng ví dụ so: cd rust && cargo build --release -p buoc_5 --examples')


def main():
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 3000
    rd = random.Random(int(sys.argv[2]) if len(sys.argv) > 2 else 7)
    ca = []
    for i in range(n):
        if i % 4 == 3:
            vao, kq = S.chay_ca(S.kich_ban(rd))
            ca.append(['chay', [vao], kq])
        else:
            ham, vao = S.ca_don_le(rd)
            ca.append([ham, S.ma_hoa(vao), S.ket_qua(ham, vao)])
    p = subprocess.run([nhi_phan()], input=json.dumps([[h, v] for h, v, _ in ca], ensure_ascii=False), capture_output=True,
                       text=True, encoding='utf-8')
    if p.returncode:
        raise SystemExit(f'nhị phân so lỗi {p.returncode}:\n{p.stderr[-3000:]}')
    ket = json.loads(p.stdout)
    lech, nhuong, theo = [], Counter(), Counter()
    for (ham, vao, mong), r in zip(ca, ket):
        theo[ham] += 1
        if isinstance(r, dict) and '$khong_chac' in r:
            nhuong[ham + (' (Python cũng lỗi)' if isinstance(mong, dict) and '$loi' in mong else '')] += 1
        elif r != mong:
            lech.append((ham, vao, mong, r))
    print(f'{n} ca ({dict(theo)}), {len(lech)} lệch, nhường Python {sum(nhuong.values())}: {dict(nhuong)}')
    for ham, vao, mong, r in lech[:3]:
        print(f'--- {ham}\n  vào: {json.dumps(vao, ensure_ascii=False)[:1500]}\n  Python: {json.dumps(mong, ensure_ascii=False)[:3000]}\n'
              f'  Rust:   {json.dumps(r, ensure_ascii=False)[:3000]}')
    return 1 if lech else 0


if __name__ == '__main__':
    sys.exit(main())
