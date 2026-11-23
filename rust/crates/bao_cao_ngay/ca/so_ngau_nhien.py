"""So bản Python và bản Rust của báo cáo ngày trên hàng nghìn ca ngẫu nhiên có cấu trúc (sinh.py, dữ liệu giả, mỗi hạt ~390 lời gọi
gồm ~60 lời gọi trên workbook có sửa tay). Bản Rust chạy qua ví dụ `goi` (một tiến trình, JSON từng dòng qua stdin). Chỉ in tên hàm và
số đếm (lệch / nhường), không in giá trị — ca lệch đầu tiên của mỗi hàm ghi ra file --ghi để xem lại.

  cargo build --release -p bao_cao_ngay --example goi           (trong rust/)
  python -X utf8 rust/crates/bao_cao_ngay/ca/so_ngau_nhien.py [--hat 1] [--so-hat 10] [--nhi-phan <đường dẫn goi>] [--ghi lech.json]
"""

import argparse
import json
import os
import random
import subprocess
import sys
from collections import Counter
from pathlib import Path

THU_MUC = Path(__file__).resolve().parent
sys.path.insert(0, str(THU_MUC))

import chung  # noqa: E402
from sinh import sinh  # noqa: E402


def tim_nhi_phan():
    goc = Path(os.environ.get('CARGO_TARGET_DIR') or THU_MUC.parents[2] / 'target')
    for p in (goc / 'release' / 'examples' / 'goi', goc / 'release' / 'examples' / 'goi.exe'):
        if p.exists():
            return p
    return None


def chuan(v):
    """Dạng so: bỏ "sua" (bản Python không có), khóa xếp, số theo kiểu Python (1 khác 1.0)."""
    if isinstance(v, dict):
        v = {k: x for k, x in v.items() if k != 'sua'}
    return json.dumps(v, ensure_ascii=False, sort_keys=True)


def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument('--hat', type=int, default=1, help='hạt đầu (mặc định 1; bộ cố định dùng 2026)')
    p.add_argument('--so-hat', type=int, default=10, help='số hạt (mỗi hạt ~390 lời gọi)')
    p.add_argument('--nhi-phan', help='đường dẫn ví dụ goi đã dựng (mặc định tìm ở CARGO_TARGET_DIR / rust/target)')
    p.add_argument('--ghi', help='ghi ca lệch đầu tiên của mỗi hàm ra file JSON này')
    a = p.parse_args()
    nhi_phan = Path(a.nhi_phan) if a.nhi_phan else tim_nhi_phan()
    if not nhi_phan or not nhi_phan.exists():
        print('✗ chưa dựng ví dụ goi: cd rust && cargo build --release -p bao_cao_ngay --example goi')
        return 2
    ca = []
    for hat in range(a.hat, a.hat + a.so_hat):
        for ten, tham in sinh(random.Random(hat), 1):
            vao, ra = chung.goi(ten, tham)
            ca.append((ten, vao, ra))
    dau_vao = ''.join(json.dumps({'ham': t, 'vao': v}, ensure_ascii=False) + '\n' for t, v, _ in ca)
    kq = subprocess.run([str(nhi_phan)], input=dau_vao, capture_output=True, text=True, encoding='utf-8', check=False)
    if kq.returncode != 0:
        print(f'✗ nhị phân lỗi (mã {kq.returncode})')
        return 2
    dong = kq.stdout.splitlines()
    if len(dong) != len(ca):
        print(f'✗ nhị phân trả {len(dong)} dòng cho {len(ca)} ca')
        return 2
    so, lech, nhuong, mau_lech = Counter(), Counter(), Counter(), {}
    for (ten, vao, ra), r in zip(ca, dong):
        so[ten] += 1
        r = json.loads(r)
        if isinstance(r, dict) and '$nhuong' in r:
            nhuong[ten] += 1
            continue
        if chuan(r) != chuan(ra):
            lech[ten] += 1
            mau_lech.setdefault(ten, {'ham': ten, 'vao': vao, 'python': ra, 'rust': r})
    for ten in so:
        print(f'{ten:20} {so[ten]:6} ca  lệch {lech[ten]:4}  nhường {nhuong[ten]:4}')
    print(f'Tổng {sum(so.values())} ca, lệch {sum(lech.values())}, nhường {sum(nhuong.values())}')
    if a.ghi and mau_lech:
        Path(a.ghi).write_text(json.dumps(list(mau_lech.values()), ensure_ascii=False), encoding='utf-8')
    return 1 if lech else 0


if __name__ == '__main__':
    sys.exit(main())
