"""Đối chiếu đọc DGN bằng pycadkit với MicroStation/raw đã lưu, không ghi đè dữ liệu bản đồ.

Ví dụ trên máy quản trị (PowerShell, mỗi lệnh một dòng):
    pip install pycadkit==0.5.8
    python -X utf8 scripts\\so_dgn_khong_microstation.py <file.dgn> --cach-microstation dxf
    python -X utf8 scripts\\so_dgn_khong_microstation.py <thư-mục-dgn> --raw-dir <thư-mục-raw>

``--raw-dir`` dùng raw MicroStation đã lưu (``<stem>.raw.json`` hoặc ``<số tờ>.raw.json`` nếu
tên file bắt đầu bằng số tờ) nên không cần mở MicroStation. Không có ``--raw-dir`` thì đọc
MicroStation bằng ``--cach-microstation dxf|com``. Mã thoát 0 khi khớp, 1 khi lệch/lỗi.
"""

import argparse
import json
import math
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ban_do import doc_dgn  # noqa: E402
from ban_do.doc_dgn_cadkit import LoiCadkit, doc_cadkit  # noqa: E402


def _khoa_diem(p, sai_so):
    # Lượng tử theo sai số: đủ cho báo cáo; điểm nằm đúng ranh giới có thể báo lệch để xem tay.
    return tuple(round(float(v) / sai_so) for v in p[:2])


def _khoa_doan(d, sai_so):
    return (str(d.get('level', '')), str(d.get('kind', '')),
            tuple(_khoa_diem(p, sai_so) for p in d.get('pts', [])))


def _khoa_text(t, sai_so):
    return (str(t.get('level', '')), tuple(t.get('lines', [])),
            _khoa_diem((t.get('x', 0), t.get('y', 0)), sai_so))


def _dien_tich(pts):
    return abs(sum(x1 * y2 - x2 * y1
                   for (x1, y1), (x2, y2) in zip(pts, pts[1:] + pts[:1]))) / 2


def so_raw(chuan, thu, sai_so=1e-6):
    """So hai raw cùng schema; trả dict báo cáo, ``khop`` True khi không lệch phần tử."""
    ket = {}
    for ten, khoa in (('doan', _khoa_doan), ('texts', _khoa_text)):
        a, b = Counter(khoa(x, sai_so) for x in chuan.get(ten, [])), \
            Counter(khoa(x, sai_so) for x in thu.get(ten, []))
        ket[ten] = {'chuan': sum(a.values()), 'thu': sum(b.values()),
                    'thieu': sum((a - b).values()), 'thua': sum((b - a).values()),
                    'mau_thieu': [repr(x)[:300] for x in list((a - b).elements())[:5]],
                    'mau_thua': [repr(x)[:300] for x in list((b - a).elements())[:5]]}
    for ten in ('doan', 'texts'):
        ket[f'{ten}_theo_level'] = {
            'chuan': dict(Counter(str(x.get('level', '')) for x in chuan.get(ten, []))),
            'thu': dict(Counter(str(x.get('level', '')) for x in thu.get(ten, [])))}
    dt = lambda raw: sum(_dien_tich(d['pts']) for d in raw.get('doan', [])  # noqa: E731
                         if d.get('kind') == 'shape' and len(d.get('pts', [])) >= 3)
    ket['dien_tich_shape'] = {'chuan': dt(chuan), 'thu': dt(thu)}
    ket['dien_tich_shape']['lech'] = abs(ket['dien_tich_shape']['chuan']
                                         - ket['dien_tich_shape']['thu'])
    ket['khop'] = not any(ket[t]['thieu'] or ket[t]['thua'] for t in ('doan', 'texts'))
    return ket


def _raw_da_luu(path, raw_dir):
    ung_vien = [raw_dir / f'{path.stem}.raw.json']
    m = re.match(r'(\d+)', path.stem)
    if m:
        ung_vien.append(raw_dir / f'{int(m.group(1))}.raw.json')
    for p in ung_vien:
        if p.exists():
            return json.loads(p.read_text(encoding='utf-8')), p
    raise FileNotFoundError(f'không thấy raw đã lưu cho {path.name} trong {raw_dir}')


def _files(inputs):
    out = []
    for x in inputs:
        p = Path(x)
        out += sorted(p.rglob('*.dgn')) if p.is_dir() else [p]
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('duong_dan', nargs='+', help='file .dgn hoặc thư mục chứa .dgn')
    ap.add_argument('--raw-dir', help='thư mục raw MicroStation đã lưu; bỏ trống thì đọc MicroStation')
    ap.add_argument('--cach-microstation', choices=('dxf', 'com'), default='dxf')
    ap.add_argument('--sai-so', type=float, default=1e-6, help='sai số tọa độ, mét (mặc định 1e-6)')
    ap.add_argument('--json', help='ghi báo cáo JSON vào file này')
    a = ap.parse_args(argv)
    if not math.isfinite(a.sai_so) or a.sai_so <= 0:
        ap.error('--sai-so phải là số dương')
    bao_cao, loi = [], 0
    for f in _files(a.duong_dan):
        print(f'[{f}]')
        try:
            thu, meta = doc_cadkit(f, tra_meta=True)
            if a.raw_dir:
                chuan, raw_path = _raw_da_luu(f, Path(a.raw_dir))
                print(f'  raw chuẩn: {raw_path}')
            else:
                chuan = doc_dgn.doc(f, cach=a.cach_microstation)
            so = so_raw(chuan, thu, a.sai_so)
            muc = {'file': str(f), 'meta_cadkit': meta, 'so': so}
            print(f"  đoạn {so['doan']['thu']}/{so['doan']['chuan']} "
                  f"(thiếu {so['doan']['thieu']}, thừa {so['doan']['thua']}); "
                  f"nhãn {so['texts']['thu']}/{so['texts']['chuan']} "
                  f"(thiếu {so['texts']['thieu']}, thừa {so['texts']['thua']}); "
                  f"diện tích shape lệch {so['dien_tich_shape']['lech']:.9g} m²; "
                  f"{'KHỚP' if so['khop'] else 'LỆCH'}")
            if not so['khop']:
                loi += 1
                for ten in ('doan', 'texts'):
                    for mau in so[ten]['mau_thieu']:
                        print(f'  thiếu {ten}: {mau}')
                    for mau in so[ten]['mau_thua']:
                        print(f'  thừa {ten}: {mau}')
        except (LoiCadkit, doc_dgn.LoiMicroStation, OSError, ValueError) as e:
            loi += 1
            muc = {'file': str(f), 'loi': str(e)}
            print(f'  ✗ {e}')
        bao_cao.append(muc)
    if a.json:
        Path(a.json).write_text(json.dumps(bao_cao, ensure_ascii=False, indent=2,
                                            default=str), encoding='utf-8')
    print(f'Tổng: {len(bao_cao)} file, {loi} file lệch/lỗi')
    return 1 if loi else 0


if __name__ == '__main__':
    raise SystemExit(main())
