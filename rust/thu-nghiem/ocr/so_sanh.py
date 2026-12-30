"""So RapidOCR bản Python (scripts/ocr/toa_do.py) với bản Rust trên cùng điểm ảnh. Chỉ in số tổng hợp, không in / ghi chữ đọc được.

    python -X utf8 so_sanh.py <thu-nghiem-ocr.exe> [--may cpu|cuda|dml] [--that <thư mục data> --so-trang 30] [--doi resize,cat,hop,cls]
                              [--giai-nen] [--luot 2] [--luong 8] [--ort <onnxruntime.dll>] [--xen-ke]
    python -X utf8 so_sanh.py <thu-nghiem-ocr.exe> --doc-ma --that <thư mục data> [--so-trang 20]

Ảnh: thư mục `anh/` (ảnh giả), hoặc --that: bốc ngẫu nhiên (hạt giống cố định) trang PDF hồ sơ trong thư mục data, dựng tại chỗ bằng pdfium,
giữ trong bộ nhớ. Python và Rust chạy lần lượt, mỗi bên một tiến trình, bên trước thoát rồi bên sau mới nạp mô hình.
--giai-nen: gửi nguyên byte JPEG cho Rust tự giải nén (zune-jpeg) thay vì điểm ảnh Pillow đã giải nén.
"""
import argparse
import ctypes
import io
import multiprocessing as mp
import os
import random
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image

O_DAY = Path(__file__).resolve().parent
GOC = O_DAY.parents[2]
sys.path[:0] = [str(GOC / 'scripts'), str(O_DAY)]


def ram_mb(pid):
    """(đỉnh RAM MB) của tiến trình theo pid."""
    class Bo(ctypes.Structure):
        _fields_ = [('cb', ctypes.c_ulong), ('loi', ctypes.c_ulong)] + [(f'v{i}', ctypes.c_size_t) for i in range(8)]
    k = ctypes.windll.kernel32
    k.OpenProcess.restype = ctypes.c_void_p
    h = k.OpenProcess(0x0410, False, pid)
    b = Bo()
    b.cb = ctypes.sizeof(b)
    ctypes.windll.psapi.GetProcessMemoryInfo(ctypes.c_void_p(h), ctypes.byref(b), b.cb)
    k.CloseHandle(ctypes.c_void_p(h))
    return round(b.v0 / 2**20)


def card_mb(pid):
    """Bộ nhớ riêng của card (MB) tiến trình đang giữ — bộ đếm Windows, gồm cả vùng đệm onnxruntime giữ lại."""
    lenh = f"(Get-Counter '\\GPU Process Memory(pid_{pid}_*)\\Dedicated Usage' -ErrorAction SilentlyContinue).CounterSamples | Measure-Object CookedValue -Sum | % Sum"
    s = subprocess.run(['powershell', '-NoProfile', '-Command', lenh], capture_output=True, text=True).stdout.strip()
    try:
        return round(float(s.replace(',', '.')) / 2**20)
    except ValueError:
        return None


# ---------------------------------------------------------------- bên Python
def ben_python(ong, trang, may, luong, luot):
    import config
    from ocr import toa_do
    config.RAPIDOCR_GPU = may != 'cpu'
    config.RAPIDOCR_CPU_THREADS = luong
    t = time.perf_counter()
    engine = toa_do._get_engine(luong)
    ra, gio, buoc = [], [], []
    nap = None
    for lan in range(luot):
        dong_gio = []
        for a, _ in trang:
            t1 = time.perf_counter()
            img = Image.fromarray(a)
            if max(img.size) > toa_do.IMAGE_SIDE:
                img.thumbnail((toa_do.IMAGE_SIDE, toa_do.IMAGE_SIDE))
            kq = engine(np.array(img))
            dong_gio.append((time.perf_counter() - t1) * 1000)
            if nap is None:
                nap = time.perf_counter() - t
            if lan == luot - 1:
                buoc.append([1000 * (v or 0) for v in kq.elapse_list] if kq.boxes is not None else [0, 0, 0])
            if lan == 0:
                ra.append([(b.tolist(), x, float(d)) for b, x, d in zip(kq.boxes if kq.boxes is not None else [], kq.txts or [], kq.scores or [])])
        gio.append(dong_gio)
    ong.send((ra, gio, buoc, nap, toa_do.reader_machine(), ram_mb(os.getpid()), card_mb(os.getpid()) if may != 'cpu' else None))


# ---------------------------------------------------------------- so
def lev(a, b):
    from ocr import toa_do
    return toa_do._distance(a, b)


def hcn(h):
    xs, ys = [p[0] for p in h], [p[1] for p in h]
    return min(xs), min(ys), max(xs), max(ys)


def iou(a, b):
    w, h = min(a[2], b[2]) - max(a[0], b[0]), min(a[3], b[3]) - max(a[1], b[1])
    g = max(0, w) * max(0, h)
    s = lambda r: (r[2] - r[0]) * (r[3] - r[1])
    return g / (s(a) + s(b) - g) if g else 0.0


def ghep(py, ru):
    """Ghép hộp Python với hộp Rust theo IoU giảm dần (≥ 0,5)."""
    cap = sorted(((iou(hcn(p[0]), hcn(r[0])), i, j) for i, p in enumerate(py) for j, r in enumerate(ru)), reverse=True)
    dp, dr, ra = set(), set(), []
    for v, i, j in cap:
        if v >= 0.5 and i not in dp and j not in dr:
            dp.add(i)
            dr.add(j)
            ra.append((v, py[i], ru[j]))
    return ra


def khung(dong, w, h):
    """Dạng toa_do.row_frames (chữ, khung 0–1, điểm làm tròn) để đưa vào code_suggestion / doi_ten_gcn."""
    ra = []
    for hop, x, d in dong:
        if x.strip() and d >= 0.5:
            x0, y0, x1, y1 = hcn(hop)
            ra.append([x.strip(), round(max(0, x0 / w), 4), round(max(0, y0 / h), 4), round(min(1, x1 / w), 4), round(min(1, y1 / h), 4), round(d, 3)])
    return sorted(ra, key=lambda d: (d[2], d[1]))


def bao(py, ru, trang):
    import doi_ten_gcn
    from may_chu import goi_y_ma
    n_py, n_ru = sum(map(len, py)), sum(map(len, ru))
    cap = [c for p, r in zip(py, ru) for c in ghep(p, r)]
    trung4 = sum(np.abs(np.array(p[0]) - np.array(r[0])).max() < 0.01 for _, p, r in cap)
    chu = sum(p[1] == r[1] for _, p, r in cap)
    ky = [lev(p[1], r[1]) for _, p, r in cap]
    so_ky = sum(len(p[1]) for _, p, r in cap)
    lech_d = [abs(p[2] - r[2]) for _, p, r in cap]
    goc = [np.abs(np.array(p[0]) - np.array(r[0])).max() for _, p, r in cap]
    print(f'hộp: Python {n_py}, Rust {n_ru}, ghép được {len(cap)}; IoU trung bình {np.mean([c[0] for c in cap]):.5f}, nhỏ nhất {min(c[0] for c in cap):.4f}; '
          f'trùng hệt 4 góc {trung4} ({trung4 / n_py * 100:.2f} %), góc lệch lớn nhất {max(goc):.2f} px')
    print(f'chữ: trùng hệt {chu}/{len(cap)} ({chu / len(cap) * 100:.2f} % hộp ghép; {chu / n_py * 100:.2f} % hộp Python); khoảng cách sửa trung bình '
          f'{np.mean(ky):.4f} ký tự/dòng ({sum(ky)}/{so_ky} ký tự = {sum(ky) / so_ky * 100:.3f} %)')
    print(f'điểm: lệch trung bình {np.mean(lech_d):.6f}, lớn nhất {max(lech_d):.4f}; |lệch| ≤ 0,001: {np.mean(np.array(lech_d) <= 0.001) * 100:.2f} %')
    trang_het = sum(len(p) == len(r) and all(a[1] == b[1] for a, b in zip(p, r)) for p, r in zip(py, ru))
    loai = ma = co_ma = 0
    for p, r, (a, _) in zip(py, ru, trang):
        h, w = a.shape[:2]
        k = min(1, 1400 / max(h, w))
        kp, kr = khung(p, w * k, h * k), khung(r, w * k, h * k)
        loai += doi_ten_gcn._page_kind(kp) == doi_ten_gcn._page_kind(kr)
        mp_, mr = set(goi_y_ma._slip_of_variable_card(kp)), set(goi_y_ma._slip_of_variable_card(kr))
        ma += mp_ == mr
        co_ma += bool(mp_)
    print(f'trang: {len(py)}; cả trang trùng hệt chữ và thứ tự {trang_het}; loại trang (bìa / trong / khác) trùng {loai}/{len(py)}; '
          f'tập mã GCN trong trang trùng {ma}/{len(py)} (trang có mã: {co_ma})')


def bao_gio(ten, gio):
    for i, g in enumerate(gio):
        print(f'   {ten} lượt {i + 1}: trung bình {np.mean(g):.0f} ms/trang, trung vị {np.median(g):.0f}, lớn nhất {max(g):.0f}')


def doc_ma(a):
    """Đọc mã đủ đường của trang Đổi tên (nhận loại trang + bỏ phiếu đa biến thể) bằng Python rồi bằng Rust (thay toa_do.row_frames)."""
    import config
    import doi_ten_gcn
    from may_rust import MayRust
    from ocr import toa_do
    config.RAPIDOCR_GPU = a.may != 'cpu'
    tep = [p for p in sorted(Path(a.that).rglob('*.pdf')) if 'GCN' in p.name.upper()]
    random.Random(1).shuffle(tep)
    r = MayRust(a.exe)
    r.nap(a.may, a.luong)

    def khung_rust(anh, luong=None):
        im = toa_do._image(anh)
        j, _ = r.goi('ocr', im.tobytes(), w=im.width, h=im.height)
        co, _ = r.goi('co_thumbnail', w=im.width, h=im.height)
        return khung([(d['hop'], d['chu'], d['diem']) for d in j['dong']], co['w'], co['h'])

    goc = toa_do.row_frames
    dem = dict.fromkeys(('trang', 'bia', 'loai_trung', 'tu_khoa_trung', 'co_ma', 'ma_trung', 'chac', 'ca_ket_qua_trung', 'khung_trung'), 0)
    gio = [0.0, 0.0]
    for p in tep[:a.so_trang]:
        doc = doi_ten_gcn._open_pdf(p)
        for i in range(min(2, len(doc)) if doc else 0):
            kq = []
            for k, ham in enumerate((goc, khung_rust)):
                toa_do.row_frames = ham
                t = time.perf_counter()
                kq.append(doi_ten_gcn._read_page(doc, i, a.luong))
                gio[k] += time.perf_counter() - t
            toa_do.row_frames = goc
            x, y = kq
            dem['trang'] += 1
            dem['loai_trung'] += x['loai'] == y['loai']
            dem['tu_khoa_trung'] += x['tu_khoa'] == y['tu_khoa']
            if x['bia'] and y['bia']:
                bx, by = x['bia'], y['bia']
                dem['bia'] += 1
                dem['co_ma'] += bool(bx['ma'])
                dem['ma_trung'] += bx['ma'] == by['ma']
                dem['chac'] += not bx['can_kiem']
                dem['khung_trung'] += bx['khung'] == by['khung']
                dem['ca_ket_qua_trung'] += all(bx[k] == by[k] for k in ('ma', 'can_kiem', 'ly_do', 'ung_vien'))
    r.dong()
    print(f'đọc mã ({a.may}, {len(tep[:a.so_trang])} file):', dem, f'; tổng giây Python {gio[0]:.0f}, Rust {gio[1]:.0f}')


def lay_trang(a):
    if not a.that:
        ra = []
        for p in sorted((O_DAY / 'anh').glob('*.jpg')):
            b = p.read_bytes()
            ra.append((np.array(Image.open(io.BytesIO(b)).convert('RGB')), b))
        return ra
    import pypdfium2 as pdfium
    tep = sorted(Path(a.that).rglob('*.pdf'))
    random.Random(22112026).shuffle(tep)
    nhom = {k: [p for p in tep if k in p.name.upper()] for k in ('GCN', 'GT', 'DDK')}
    # nửa GCN (hai trang đầu), còn lại giấy tờ và đơn; xen kẽ dựng cạnh dài 1400 và 2800
    chon = [(p, t) for p in nhom['GCN'][:a.so_trang // 4] for t in (0, 1)]
    chon += [(p, 0) for p in nhom['GT'][:a.so_trang // 4 + 1]] + [(p, 0) for p in nhom['DDK'][:a.so_trang // 4 + 1]]
    ra, da = [], set()
    for i, (p, t) in enumerate(chon[:a.so_trang]):
        b = p.read_bytes()
        doc = pdfium.PdfDocument(b)
        if t < len(doc) and (hash(b), t) not in da:
            da.add((hash(b), t))
            w, h = doc[t].get_size()
            im = doc[t].render(scale=(1400 if i % 2 else 2800) / max(w, h)).to_pil().convert('RGB')
            ra.append((np.array(im), None))
        doc.close()
    return ra


def chay_python(a, trang):
    nhan, gui = mp.Pipe(False)
    tt = mp.Process(target=ben_python, args=(gui, trang, 'cpu' if a.doi_chieu_cpu else a.may, a.luong, a.luot))
    tt.start()
    py, gio, buoc, nap, may, ram, card = nhan.recv()
    tt.join()
    print(f'Python: {may}; nạp + trang đầu {nap:.1f} s; RAM đỉnh {ram} MB; card {card} MB')
    bao_gio('Python', gio)
    print('   Python từng bước (ms/trang, lượt cuối): det {:.1f}, cls {:.1f}, rec {:.1f}'.format(*np.mean(buoc, 0)))
    return py


def chay_rust(a, trang):
    from may_rust import ORT, MayRust
    r = MayRust(a.exe, a.ort or ORT)
    t0 = time.perf_counter()
    nap = r.nap(a.may, a.luong)
    doi = [d for d in a.doi.split(',') if d]
    ru, gio, buoc, den_dau = [], [], [], None
    for lan in range(a.luot):
        g = []
        for anh, byte in trang:
            t1 = time.perf_counter()
            if a.giai_nen and byte:
                j, _ = r.goi('ocr_tep', byte, doi=doi)
            else:
                j, _ = r.goi('ocr', anh.tobytes(), w=anh.shape[1], h=anh.shape[0], doi=doi)
            g.append((time.perf_counter() - t1) * 1000)
            den_dau = den_dau or time.perf_counter() - t0
            buoc.append(j['thoi_gian'])
            if lan == 0:
                ru.append([(d['hop'], d['chu'], d['diem']) for d in j['dong']])
        gio.append(g)
    print(f'Rust: {a.may}; nạp DLL CUDA {nap["giay_dll"]:.1f} s + mô hình {nap["giay"] - nap["giay_dll"]:.1f} s; tới hết trang đầu {den_dau:.1f} s; '
          f'RAM đỉnh {ram_mb(r.p.pid)} MB; card {card_mb(r.p.pid) if a.may != "cpu" else None} MB')
    bao_gio('Rust', gio)
    print('   Rust từng bước (ms/trang, lượt cuối): ' + ', '.join(f'{k} {np.mean([b[k] for b in buoc[-len(trang):]]):.1f}' for k in buoc[0]))
    r.dong()
    return ru


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('exe')
    p.add_argument('--may', default='cpu', choices=('cpu', 'cuda', 'dml'))
    p.add_argument('--that', default='')
    p.add_argument('--so-trang', type=int, default=32)
    p.add_argument('--doi', default='')
    p.add_argument('--giai-nen', action='store_true')
    p.add_argument('--luot', type=int, default=2)
    p.add_argument('--luong', type=int, default=8)
    p.add_argument('--ort', default='')
    p.add_argument('--doi-chieu-cpu', action='store_true', help='bên Python luôn chạy CPU (dùng khi --may dml: gói Python đang cài không có DirectML)')
    p.add_argument('--xen-ke', action='store_true', help='chạy Rust, Python, Rust, Python để thấy dao động của máy')
    p.add_argument('--doc-ma', action='store_true', help='so cả đường đọc mã GCN của trang Đổi tên trên --so-trang file GCN (cần --that)')
    a = p.parse_args()
    if a.read_code:
        return doc_ma(a)
    trang = lay_trang(a)
    print(f'{len(trang)} trang, cỡ {min(t.shape[1] for t, _ in trang)}–{max(t.shape[1] for t, _ in trang)} × '
          f'{min(t.shape[0] for t, _ in trang)}–{max(t.shape[0] for t, _ in trang)}; máy đọc {a.may}')
    for lan in range(2 if a.xen_ke else 1):
        ru = chay_rust(a, trang)
        py = chay_python(a, trang)
        if not lan:
            bao(py, ru, trang)


if __name__ == '__main__':
    main()
