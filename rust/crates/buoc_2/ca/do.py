"""Đo quy tắc đánh dấu của Bước 5 (danh_dau trên RowRegister — đường ghi sổ nền của máy chủ) trên sổ giả: bản Python và bản Rust, cùng đầu vào.

    python -X utf8 rust/crates/buoc_2/ca/do.py [--thua 30000] [--cap-nhat 5000] [--lan 5]

Sổ giả: `--thua` dòng THEO DÕI (mọi cột có giá trị bịa), `--cap-nhat` hồ sơ: phần lớn thửa đã có trong sổ, 3 % thửa chưa có kèm thông tin
GCN (thêm vào HỒ SƠ OCR — phải đọc tên chủ của cả sổ), 2 % thửa không có. Bản Python đo RowRegister(...) + danh_dau + phần so của ap_so; bản Rust
đo cùng việc qua ví dụ do_danh_dau (cargo build --release -p buoc_2 --example do_danh_dau).
"""

import argparse
import json
import os
import random
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ca_b2 as C  # noqa: E402

T = C.T
RUST = Path(__file__).resolve().parents[3]


def dung(n_thua, n_cap, hat=7):
    r = random.Random(hat)
    so = {}
    for i in range(n_thua):
        k = f'{i // 200 + 1}_{i % 200 + 1}'
        so[k] = {c: str(C.o_cot(r, c, 0)) if c != C.KHOA else k for c in T.ALL_COLUMNS if c not in ('STT', T.CHECK_COLUMN)}
        so[k] = {c: ('' if v == 'None' else v) for c, v in so[k].items()}
    khoa = list(so)
    cap, thua, tep = {}, {}, {}
    for j in range(n_cap):
        x = r.random()
        k = r.choice(khoa) if x < 0.95 else f'9{j}_{j}' if x < 0.98 else f'8{j}_{j}'
        cap[k] = (f'AA {100000 + j}', 'ocr_trieu')
        if x < 0.98:
            thua[k] = {'V': str(j % 90), 'W': str(j % 200), 'T': '3', 'U': '7', 'xa_cu': r.choice(['', 'Đan Hội']),
                       'chu': r.sample(C.TEN, 2), 'dien_tich': f'{r.randint(50, 900)},{r.randint(0, 9)}', 'ma_loai': 'ONT', 'dia_chi': 'Thôn Triệu'}
        tep[k] = (f'AA {j} - GCN.pdf', f'AA {j} - GT.pdf' if r.random() < 0.5 else '')
    return {T.TRACKER_SHEET: so}, cap, thua, tep


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--thua', type=int, default=30000)
    ap.add_argument('--cap-nhat', type=int, default=5000)
    ap.add_argument('--lan', type=int, default=5)
    a = ap.parse_args()
    theo_tab, cap, thua, tep = dung(a.thua, a.cap_nhat)
    tg = []
    for _ in range(a.lan):
        t = time.perf_counter()
        so = T.RowRegister(theo_tab)
        kq, _ = T.danh_dau(so, cap, 'gcn', thua, tep)
        for tab in T.SHEETS_PARCEL:                     # phần so của theo_doi.ap_so
            for khoa, o in so.doi[tab].items():
                cu = so.goc[tab][khoa]
                {c: v for c, v in o.items() if v != cu.get(c, '')}
        tg.append(time.perf_counter() - t)
    tg.sort()
    print(f'sổ {a.thua} thửa, {len(cap)} cập nhật: danh_dau {len(kq["danh_dau"])} them {len(kq["them"])} ghi_chu {len(kq["ghi_chu"])} '
          f'da_co {len(kq["da_co"])} khong_co {len(kq["khong_co"])}')
    print(f'Python: nhỏ nhất {tg[0]:.4f} giây, giữa {tg[len(tg) // 2]:.4f} giây')
    subprocess.run(['cargo', 'build', '--release', '-q', '-p', 'buoc_2', '--example', 'do_danh_dau'], cwd=RUST, check=True)
    f = Path(os.environ.get('CARGO_TARGET_DIR', RUST / 'target')) / 'release' / 'examples' / ('do_danh_dau.exe' if os.name == 'nt' else 'do_danh_dau')
    with tempfile.TemporaryDirectory() as tam:
        j = Path(tam) / 'do.json'
        tham = C.ca_danh_dau_dong.__globals__['ma_tham_dd'](cap, 'gcn', thua, tep)
        so_json = [[t, [[k, [[c, v] for c, v in d.items()]] for k, d in dong.items()]] for t, dong in theo_tab.items()]
        j.write_text(json.dumps({'so': so_json, 'ts': tham}, ensure_ascii=False), encoding='utf-8')
        subprocess.run([str(f), str(j), str(a.lan)], check=True)


if __name__ == '__main__':
    main()
