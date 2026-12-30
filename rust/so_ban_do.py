"""
Bộ so cổng (d) của docs/ke-hoach-rust.md: mọi file .dgn thật của các bộ bản đồ qua bản Python và bản Rust, so từng tờ.

Mỗi bộ (data/<tỉnh>/<xã>/dau_vao/ban_do/<bộ>/*.dgn):
  1. MicroStation (bản Python `doc_dgn`, một phiên ngầm) xuất DXF từ bản chép của .dgn;
  2. đọc DXF bằng `doc_dgn.read_dxf` (Python) và `dxf_sang_raw` (Rust, crate `ban_do`) → so dữ liệu thô từng bit;
  3. dựng tờ: `xuat_ban_do.py --tu-raw` (Python) và `banin xuat-ban-do --tu-raw` (Rust) trên dữ liệu thô vừa đọc → so JSON từng tờ
     (bỏ `xuat_luc`; `bo_level` không theo thứ tự — bản Python duyệt set chuỗi).
--raw-cu: bỏ bước 1–2, dựng từ raw/ đã lưu trong data (không cần MicroStation).
--microstation (cổng GĐ6): mỗi bản tự đọc .dgn qua MicroStation — `xuat_ban_do.py --doc-lai` (pywin32 + ezdxf) rồi
  `banin xuat-ban-do --doc-lai` (crate microstation + ban_do::dxf; gọi thẳng nhị phân: nhường = mã 75, đếm riêng, lý do qua
  BANIN_LENH_NHUONG), lần lượt trên cùng bản chép .dgn; so raw/ từng byte, tờ (như trên), mã thoát, nhật ký (bỏ số giây / MB, giai
  đoạn 2 không theo thứ tự); sau mỗi lượt không còn ustation.exe, không còn DXF tạm gtdd_*.dxf mới. Máy đang có ustation.exe (người
  dùng, máy thợ `doc_ban_do`) thì dừng, không đụng vào. `--them "<tham số>"` thêm tham số cho cả hai bản (vd `--phien-ms 3`).

  python -X utf8 rust/so_ban_do.py <data> <thư mục tạm> --banin <banin.exe> --dxf <dxf_sang_raw.exe> [--song-song N] [--raw-cu]
  python -X utf8 rust/so_ban_do.py <data> <thư mục tạm> --banin <banin.exe> --microstation [--song-song N] [--them "--phien-ms 3"]

Chỉ in số tổng hợp (số file, tờ, thửa, chỗ lệch, giây) — không in tên chủ, số thửa hay tọa độ. Thư mục tạm chứa bản chép dữ liệu thật:
xóa khi xong (trừ --giu).
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

GOC = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(GOC / 'scripts'))
import config  # noqa: E402
import xuat_ban_do as X  # noqa: E402
from ban_do import doc_dgn  # noqa: E402


def ten_raw(f):
    so = X.sheet_number_from_name(f.name)
    return f'{so[0]}.raw.json' if so else f'_tong_{config.normalize_name(f.stem) or "file"}.raw.json'


def cac_bo(data):
    for dgn in sorted(data.glob('*/*/dau_vao/ban_do/*')):
        files = sorted(dgn.glob('*.dgn'))
        if files:
            yield dgn.parents[2], dgn.name, files


def xuat_dxf(files, tm):
    """→ {i: đường dẫn DXF}; file không xuất được bỏ qua (đếm ở người gọi)."""
    (tm / 'dgn').mkdir(parents=True)
    (tm / 'dxf').mkdir()
    ra = {}
    with doc_dgn.MicroStationSession(pid_dir=tm, log=lambda s: None) as ms:
        for i, f in enumerate(files):
            ban = tm / 'dgn' / f'f{i}.dgn'
            shutil.copy2(f, ban)
            try:
                tam = doc_dgn.export_dxf(ban, pid_dir=tm, log=lambda s: None, ms=ms)
            except doc_dgn.MicroStationError:
                continue
            ra[i] = tm / 'dxf' / f'{i}.dxf'
            shutil.move(tam, ra[i])
            doc_dgn._delete_temp_dxf(tam)
    return ra


def lech_raw(a, b):
    """Số đoạn / nhãn khác nhau giữa hai dữ liệu thô (không giá trị)."""
    if a == b:
        return 0
    n = abs(len(a['doan']) - len(b['doan'])) + abs(len(a['texts']) - len(b['texts']))
    n += sum(x != y for x, y in zip(a['doan'], b['doan'])) + sum(x != y for x, y in zip(a['texts'], b['texts']))
    return max(n, 1)


def chuan_to(p, nhieu_file=False):
    """JSON tờ để so. nhieu_file: tờ có nhiều file cùng số — bản Python ghi tờ của file có tiến trình xong sau (không tất định), bản Rust
    của file sau cùng: bỏ nguon / sha_nguon / to_ung_vien (phần còn lại dựng từ cùng raw/<tờ>.raw.json nên phải trùng)."""
    t = json.loads(p.read_text(encoding='utf-8'))
    for k in ('xuat_luc', *(('nguon', 'sha_nguon', 'to_ung_vien') if nhieu_file else ())):
        t.pop(k, None)
    if isinstance(t.get('thong_ke', {}).get('bo_level'), dict):
        t['thong_ke']['bo_level'] = dict(sorted(t['thong_ke']['bo_level'].items()))
    return json.dumps(t, ensure_ascii=False)


def cho_lech(a, b, duong=''):
    """Đường khóa đầu tiên hai giá trị JSON khác nhau (không in giá trị)."""
    if type(a) is not type(b):
        return f'{duong} (kiểu)'
    if isinstance(a, dict):
        if list(a) != list(b):
            return f'{duong} (khóa)'
        return next((x for k in a if (x := cho_lech(a[k], b[k], f'{duong}.{k}'))), '')
    if isinstance(a, list):
        if len(a) != len(b):
            return f'{duong} (dài {len(a)} / {len(b)})'
        return next((x for i, (u, v) in enumerate(zip(a, b)) if (x := cho_lech(u, v, f'{duong}[{i}]'))), '')
    return '' if a == b else duong


def chay(lenh, env=None):
    t0 = time.perf_counter()
    r = subprocess.run(lenh, cwd=GOC, capture_output=True, text=True, encoding='utf-8', errors='replace',
                       env={**os.environ, 'PYTHONUTF8': '1', **(env or {})})
    return r.returncode, time.perf_counter() - t0


def ustation():
    out = subprocess.run(['tasklist', '/FI', 'IMAGENAME eq ustation.exe', '/NH'], capture_output=True, text=True, errors='replace').stdout
    return out.lower().count('ustation.exe')


def dxf_tam():
    return {p.name for p in Path(tempfile.gettempdir()).glob('gtdd_*.dxf')}


def nhat_ky(chu, out):
    """Nhật ký để so: bỏ dòng tiến độ, số giây / MB, thư mục ghi; dòng dựng tờ giai đoạn 2 bỏ [k/n] và xếp lại (bản Python in theo tờ xong
    trước)."""
    dau, sau, gd2 = [], [], False
    for d in chu.replace(str(out), '<out>').splitlines():
        if '…đang ghi DXF' in d:
            continue
        d = re.sub(r'DXF [\d.]+ MB sau \d+ giây', 'DXF _ MB sau _ giây', d)
        d = re.sub(r' — phiên (\d+), \d+ giây$', r' — phiên \1, _ giây', d)
        d = re.sub(r'sẵn sàng \(ustation\.exe \d+\)', 'sẵn sàng (ustation.exe _)', d)
        if d.startswith('GIAI ĐOẠN 2/2'):
            gd2 = True
        if gd2 and re.match(r'  \[\d+/\d+\] ', d):
            sau.append(re.sub(r'^  \[\d+/\d+\] ', '  ', d))
        else:
            dau.append(d)
    return dau + sorted(sau)


def cong_microstation(a, tam):
    """Cổng GĐ6: mỗi bộ đọc .dgn qua MicroStation bằng cả hai bản, so raw / tờ / nhật ký / mã thoát, đo giờ. → (số tổng hợp, mã thoát)"""
    tong = {'file': 0, 'to': 0, 'thua': 0, 'raw_lech': 0, 'raw_thieu': 0, 'to_lech': 0, 'thieu_to': 0, 'ma_lech': 0, 'nhat_ky_lech': 0,
            'nhuong': 0, 'to_nhieu_file': 0, 'giay_py': 0.0, 'giay_rs': 0.0, 'ustation_sot': 0, 'dxf_sot': 0}
    ly_do = tam / 'nhuong.txt'
    for k, (_dia_ban, _bo, files) in enumerate(cac_bo(Path(a.data))):
        if ustation():
            print('Máy đang có ustation.exe (người dùng / máy thợ) — dừng, không đụng vào', flush=True)
            return tong, 2
        tm = tam / f'bo{k}'
        (tm / 'dgn').mkdir(parents=True)
        ban = []
        for f in files:
            shutil.copy2(f, tm / 'dgn' / f.name)
            ban.append(tm / 'dgn' / f.name)
        tong['file'] += len(files)
        argv = ['--dgn', *map(str, ban), '--doc-lai', '--song-song', str(a.song_song), *a.them.split()]
        ra_a, ra_b = tm / 'a', tm / 'b'
        truoc = dxf_tam()
        t0 = time.perf_counter()
        r = subprocess.run([sys.executable, '-X', 'utf8', str(GOC / 'scripts' / 'xuat_ban_do.py'), *argv, '--out', str(ra_a)], cwd=GOC,
                           capture_output=True, text=True, encoding='utf-8', errors='replace', env={**os.environ, 'PYTHONUTF8': '1'})
        gp = time.perf_counter() - t0
        mp, log_a = r.returncode, r.stdout
        tong['ustation_sot'] += ustation()
        t0 = time.perf_counter()
        r = subprocess.run([a.banin, 'xuat-ban-do', *argv, '--out', str(ra_b)], cwd=GOC, capture_output=True, text=True, encoding='utf-8',
                           errors='replace', env={**os.environ, 'BANIN_LENH_NHUONG': str(ly_do)})
        gr = time.perf_counter() - t0
        mr, log_b = r.returncode, r.stdout
        tong['ustation_sot'] += ustation()
        tong['dxf_sot'] += len(dxf_tam() - truoc)
        tong['giay_py'] += gp
        tong['giay_rs'] += gr
        if mr == 75:
            tong['nhuong'] += 1
            print(f'bộ {k + 1}: bản Rust nhường', flush=True)
            shutil.rmtree(tm, ignore_errors=True)
            continue
        tong['ma_lech'] += mp != mr
        la, lb = nhat_ky(log_a, ra_a), nhat_ky(log_b, ra_b)
        if la != lb:
            tong['nhat_ky_lech'] += 1
            i = next((i for i, (x, y) in enumerate(zip(la, lb)) if x != y), min(len(la), len(lb)))
            print(f'  nhật ký lệch: bộ {k + 1}, dòng {i + 1} (số dòng {len(la)} / {len(lb)})', flush=True)
        raw_a = {p.name: p.read_bytes() for p in (ra_a / 'raw').glob('*.json')}
        raw_b = {p.name: p.read_bytes() for p in (ra_b / 'raw').glob('*.json')}
        tong['raw_thieu'] += len(set(raw_a) ^ set(raw_b))
        tong['raw_lech'] += sum(raw_a[t] != raw_b[t] for t in raw_a if t in raw_b)
        to_a = sorted(p.name for p in ra_a.glob('*.json'))
        to_b = {p.name for p in ra_b.glob('*.json')}
        tong['thieu_to'] += len(set(to_a) ^ to_b)
        so = [(X.sheet_number_from_name(f.name) or [None])[0] for f in files]
        nhieu = {f'{x}.json' for x in so if x is not None and so.count(x) > 1}
        tong['to_nhieu_file'] += len(nhieu)
        for t in to_a:
            tong['to'] += 1
            tong['thua'] += len(json.loads((ra_a / t).read_text(encoding='utf-8'))['thua'])
            if t in to_b:
                a_, b_ = (chuan_to(r_ / t, t in nhieu) for r_ in (ra_a, ra_b))
                if a_ != b_:
                    tong['to_lech'] += 1
                    print(f'  lệch: bộ {k + 1}, {t}: {cho_lech(json.loads(a_), json.loads(b_))}', flush=True)
        print(f'bộ {k + 1}: {len(files)} file, {len(to_a)} tờ, mã thoát {mp}/{mr}, {gp:.1f} / {gr:.1f} giây', flush=True)
        if not a.giu:
            shutil.rmtree(tm, ignore_errors=True)
    if ly_do.exists():
        print('lý do nhường:', sorted(set(ly_do.read_text(encoding='utf-8').splitlines())), flush=True)
    xau = (tong['raw_lech'] or tong['raw_thieu'] or tong['to_lech'] or tong['thieu_to'] or tong['ma_lech'] or tong['nhat_ky_lech']
           or tong['nhuong'] or tong['ustation_sot'] or tong['dxf_sot'])
    return tong, 1 if xau else 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[1])
    ap.add_argument('data')
    ap.add_argument('tam')
    ap.add_argument('--banin', required=True)
    ap.add_argument('--dxf', help='nhị phân dxf_sang_raw (cargo build --release -p ban_do --example dxf_sang_raw)')
    ap.add_argument('--song-song', type=int, default=max(1, (os.cpu_count() or 2) - 1))
    ap.add_argument('--raw-cu', action='store_true')
    ap.add_argument('--microstation', action='store_true')
    ap.add_argument('--giu', action='store_true')
    ap.add_argument('--them', default='', help='--microstation: tham số thêm cho cả hai bản, vd "--phien-ms 3"')
    a = ap.parse_args(argv)
    tam = Path(a.tam)
    tam.mkdir(parents=True, exist_ok=True)
    if a.microstation:
        try:
            tong, ma = cong_microstation(a, tam)
        finally:
            if not a.giu:
                shutil.rmtree(tam, ignore_errors=True)
        print(json.dumps({k: round(v, 2) if isinstance(v, float) else v for k, v in tong.items()}, ensure_ascii=False))
        return ma
    tong = {'file': 0, 'xuat_dxf_loi': 0, 'raw_lech': 0, 'dxf_py': 0.0, 'dxf_rs': 0.0, 'to': 0, 'thua': 0, 'to_lech': 0,
            'thieu_to': 0, 'ma_lech': 0, 'to_nhieu_file': 0, 'dung_py': 0.0, 'dung_rs': 0.0, 'ms': 0.0}
    try:
        for k, (dia_ban, bo, files) in enumerate(cac_bo(Path(a.data))):
            tm = tam / f'bo{k}'
            ra_a, ra_b = tm / 'a', tm / 'b'
            (ra_a / 'raw').mkdir(parents=True)
            (ra_b / 'raw').mkdir(parents=True)
            tong['file'] += len(files)
            if a.raw_cu:
                for f in files:
                    cu = dia_ban / 'ban_do' / bo / 'raw' / ten_raw(f)
                    if cu.exists():
                        shutil.copy(cu, ra_a / 'raw' / cu.name)
                        shutil.copy(cu, ra_b / 'raw' / cu.name)
            else:
                t0 = time.perf_counter()
                dxf = xuat_dxf(files, tm)
                tong['ms'] += time.perf_counter() - t0
                tong['xuat_dxf_loi'] += len(files) - len(dxf)
                cap = []
                for i, p in dxf.items():
                    t0 = time.perf_counter()
                    raw = doc_dgn.read_dxf(p, log=lambda s: None)
                    tong['dxf_py'] += time.perf_counter() - t0
                    (ra_a / 'raw' / ten_raw(files[i])).write_text(json.dumps(raw, ensure_ascii=False), encoding='utf-8')
                    cap += [str(p), str(ra_b / 'raw' / ten_raw(files[i]))]
                giay = []
                for j in range(0, len(cap), 20):                     # Windows giới hạn dòng lệnh 32 767 ký tự
                    giay += subprocess.run([a.dxf, *cap[j:j + 20]], capture_output=True, text=True).stdout.split()
                tong['dxf_rs'] += sum(float(g) for g in giay if g != 'loi')
                for i in dxf:
                    pa, pb = ra_a / 'raw' / ten_raw(files[i]), ra_b / 'raw' / ten_raw(files[i])
                    if not pb.exists() or lech_raw(json.loads(pa.read_text(encoding='utf-8')), json.loads(pb.read_text(encoding='utf-8'))):
                        tong['raw_lech'] += 1
                shutil.rmtree(tm / 'dxf', ignore_errors=True)
                shutil.rmtree(tm / 'dgn', ignore_errors=True)
            argv = ['--dgn', *map(str, files), '--tu-raw', '--song-song', str(a.song_song)]
            mp, gp = chay([sys.executable, '-X', 'utf8', str(GOC / 'scripts' / 'xuat_ban_do.py'), *argv, '--out', str(ra_a)])
            mr, gr = chay([a.banin, 'xuat-ban-do', *argv, '--out', str(ra_b)])
            tong['dung_py'] += gp
            tong['dung_rs'] += gr
            tong['ma_lech'] += mp != mr
            to_a = sorted(p.name for p in ra_a.glob('*.json'))
            to_b = {p.name for p in ra_b.glob('*.json')}
            tong['thieu_to'] += len(set(to_a) ^ to_b)
            so = [(X.sheet_number_from_name(f.name) or [None])[0] for f in files]
            nhieu = {f'{x}.json' for x in so if x is not None and so.count(x) > 1}
            tong['to_nhieu_file'] += len(nhieu)
            for t in to_a:
                tong['to'] += 1
                tong['thua'] += len(json.loads((ra_a / t).read_text(encoding='utf-8'))['thua'])
                a_, b_ = (chuan_to(r / t, t in nhieu) for r in (ra_a, ra_b)) if t in to_b else ('', '')
                if t in to_b and a_ != b_:
                    tong['to_lech'] += 1
                    print(f'  lệch: bộ {k + 1}, {t}: {cho_lech(json.loads(a_), json.loads(b_))}', flush=True)
            print(f'bộ {k + 1}: {len(files)} file, {len(to_a)} tờ, mã thoát {mp}/{mr}, dựng {gp:.1f} / {gr:.1f} giây', flush=True)
            if not a.giu:
                shutil.rmtree(tm, ignore_errors=True)
    finally:
        if not a.giu:
            shutil.rmtree(tam, ignore_errors=True)
    print(json.dumps({k: round(v, 2) if isinstance(v, float) else v for k, v in tong.items()}, ensure_ascii=False))
    return 0 if not (tong['raw_lech'] or tong['to_lech'] or tong['thieu_to'] or tong['ma_lech']) else 1


if __name__ == '__main__':
    sys.exit(main())
