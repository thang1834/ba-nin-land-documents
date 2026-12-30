"""
Kiểm chéo INSERT lồng: DXF giả sinh ngẫu nhiên (hạt cố định) bằng ezdxf — 2–3 lớp block, block cha / con xoay, lật trục đùn, tỷ lệ
âm / không đều / tỷ lệ z, gốc block khác 0, block tự gọi lại — đọc bằng `doc_dgn.read_dxf` (ezdxf) và `dxf_sang_raw` (Rust,
`ban_do::dxf`), so dữ liệu thô từng bit. Không dùng dữ liệu thật.

  cargo build --release -p ban_do --example dxf_sang_raw
  python -X utf8 rust/so_dxf_long.py <thư mục tạm> --dxf <dxf_sang_raw.exe> [--so 2000] [--hat 1]

In {'trung', 'lech', 'rust_nhuong'}; mã thoát 1 khi có lệch. Thư mục tạm xóa khi xong.
"""

import argparse
import json
import random
import shutil
import subprocess
import sys
from pathlib import Path

GOC = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(GOC / 'scripts'))
import ezdxf  # noqa: E402
from ban_do import doc_dgn  # noqa: E402


def tao(rnd):
    def so(a=-1e3, b=1e3):
        return rnd.choice([0.0, round(rnd.uniform(a, b), rnd.choice([0, 1, 3, 6, 10]))])

    def ty_le():
        return rnd.choice([1.0, round(rnd.uniform(0.05, 20), rnd.choice([1, 3, 6])), 0.200002, 9.999907, 1000.0, 0.001])

    doc = ezdxf.new('R2010')
    sau = rnd.choice([2, 2, 3])
    ten = [f'B{i}' for i in range(sau)]
    for i, t in enumerate(ten):
        b = doc.blocks.new(t, base_point=(so(), so()) if rnd.random() < 0.5 else (0, 0))
        b.add_line((so(), so()), (so(), so()), dxfattribs={'layer': f'L{i}'})
        b.add_lwpolyline([(so(), so()), (so(), so()), (so(), so())], close=rnd.random() < 0.5, dxfattribs={'layer': 'P'})
        b.add_text('x', dxfattribs={'insert': (so(), so()), 'layer': 'T'})
        b.add_mtext('y', dxfattribs={'insert': (so(), so()), 'layer': 'M'})
    k = ty_le()
    i0 = doc.modelspace().add_blockref(ten[0], (so(-1e6, 1e6), so(-3e6, 3e6)), dxfattribs={
        'xscale': k, 'yscale': k if rnd.random() < 0.7 else ty_le(), 'rotation': rnd.choice([0.0, so(-360, 360)])})
    for e in [i0]:
        if rnd.random() < 0.15:
            e.dxf.extrusion = (0, 0, -1)
        if rnd.random() < 0.2:
            e.dxf.zscale = ty_le()
    for i in range(1, sau):
        kc = ty_le()
        e = doc.blocks.get(ten[i - 1]).add_blockref(ten[i], (so(), so()), dxfattribs={
            'xscale': kc, 'yscale': kc if rnd.random() < 0.7 else ty_le() * rnd.choice([1, -1]),
            'rotation': rnd.choice([0.0, so(-360, 360)])})
        if rnd.random() < 0.15:
            e.dxf.extrusion = (0, 0, -1)
        if rnd.random() < 0.2:
            e.dxf.zscale = ty_le()
    if rnd.random() < 0.1:                                       # block tự gọi lại: ezdxf trải tới 3 lớp
        doc.blocks.get(ten[0]).add_blockref(ten[0], (so(), so()), dxfattribs={'rotation': rnd.choice([0.0, so(-360, 360)])})
    return doc


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[1])
    ap.add_argument('tam')
    ap.add_argument('--dxf', required=True)
    ap.add_argument('--so', type=int, default=2000)
    ap.add_argument('--hat', type=int, default=1)
    a = ap.parse_args(argv)
    tm = Path(a.tam)
    tm.mkdir(parents=True, exist_ok=True)
    rnd = random.Random(a.hat)
    kq = {'trung': 0, 'lech': 0, 'rust_nhuong': 0}
    try:
        cap = []
        for j in range(a.so):
            tao(rnd).saveas(tm / f'{j}.dxf')
            cap += [str(tm / f'{j}.dxf'), str(tm / f'{j}.rs.json')]
        for j in range(0, len(cap), 40):
            subprocess.run([a.dxf, *cap[j:j + 40]], capture_output=True, text=True)
        for j in range(a.so):
            q = tm / f'{j}.rs.json'
            if not q.exists():
                kq['rust_nhuong'] += 1
                continue
            py = json.loads(json.dumps(doc_dgn.read_dxf(tm / f'{j}.dxf', log=lambda s: None)))
            kq['trung' if py == json.loads(q.read_text(encoding='utf-8')) else 'lech'] += 1
    finally:
        shutil.rmtree(tm, ignore_errors=True)
    print(kq)
    return 1 if kq['lech'] else 0


if __name__ == '__main__':
    sys.exit(main())
