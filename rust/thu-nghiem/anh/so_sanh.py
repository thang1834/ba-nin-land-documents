"""So bản Rust với bản Python đang chạy (`scripts/may_chu/paper_cut.py`, `cccd.py`) trên ảnh GIẢ và, khi có --that, trên ảnh thật của máy.
Ảnh thật chỉ đọc tại chỗ, điểm ảnh đi qua ống trong bộ nhớ, không ghi đĩa; chỉ in số tổng hợp (không tên file, không nội dung QR).

    python -X utf8 so_sanh.py <thu-nghiem-anh.exe>                         # ảnh giả
    python -X utf8 so_sanh.py <thu-nghiem-anh.exe> --that <thư mục data>   # thêm ảnh thật
    python -X utf8 so_sanh.py <thu-nghiem-anh.exe> --thoi-gian             # đo thời gian, bộ nhớ"""

import argparse
import hashlib
import os
import random
import re
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

os.environ.setdefault('GTDD_DATA_ROOT', tempfile.gettempdir())        # config của dự án: không đụng dữ liệu thật
import cv2
import numpy as np

import sinh_anh as GIA
from ong import Ong

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / 'scripts'))
from may_chu import cat_giay as GIAY  # noqa: E402
from may_chu import cccd as THE  # noqa: E402

sys.stdout.reconfigure(encoding='utf-8')


def lech(a, b):
    """Khoảng cách lớn nhất giữa các góc tương ứng (thử cả bốn cách xoay vòng)."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    return min(float(np.linalg.norm(a - np.roll(b, k, 0), axis=1).max()) for k in range(4))


def pv(v, ps=(50, 90, 99)):
    if not len(v):
        return '—'
    return ' / '.join(f'{np.percentile(v, p):.3g}' for p in ps) + f' / {max(v):.3g}'


class Bang:
    """Kết quả một hàm trên một bộ ảnh: Python thấy / Rust thấy, lệch góc giữa hai bên (px ảnh gốc), lệch so với góc thật."""

    def __init__(self, ten):
        self.ten, self.n = ten, 0
        self.ca_hai, self.chi_py, self.chi_rs, self.khong = 0, 0, 0, 0
        self.d, self.tr_py, self.tr_rs, self.t_py, self.t_rs, self.phan = [], [], [], [], [], []

    def them(self, py, rs, that, t_py, t_rs, canh):
        self.n += 1
        self.t_py.append(t_py * 1000)
        self.t_rs.append(t_rs * 1000)
        if py is not None and rs is not None:
            self.ca_hai += 1
            self.d.append(lech(py, rs))
            self.phan.append(self.d[-1] / canh * 100)
        elif py is not None:
            self.chi_py += 1
        elif rs is not None:
            self.chi_rs += 1
        else:
            self.khong += 1
        if that is not None:
            for kq, ds in ((py, self.tr_py), (rs, self.tr_rs)):
                if kq is not None:
                    ds.append(lech(that, kq))

    def in_ra(self):
        dong = lambda t, v: print(f'  {t:58s} {v}')
        print(f'\n{self.ten}: {self.n} ảnh')
        dong('cả hai thấy / chỉ Python / chỉ Rust / cả hai không', f'{self.ca_hai} / {self.chi_py} / {self.chi_rs} / {self.khong}')
        dong('cùng kết luận thấy / không', f'{100 * (self.ca_hai + self.khong) / max(self.n, 1):.2f} %')
        dong('lệch góc Python–Rust, px: p50 / p90 / p99 / lớn nhất', pv(self.d))
        dong('lệch góc Python–Rust, % cạnh dài', pv(self.phan))
        for ng in (0.5, 2, 10):
            dong(f'ảnh lệch quá {ng} px', f'{sum(x > ng for x in self.d)}')
        if self.tr_py or self.tr_rs:
            dong('so góc thật, Python, px: p50 / p90 / p99 / lớn nhất', pv(self.tr_py))
            dong('so góc thật, Rust', pv(self.tr_rs))
            dong('đúng (lệch ≤ 15 px so góc thật) Python / Rust', f'{sum(x <= 15 for x in self.tr_py)} / {sum(x <= 15 for x in self.tr_rs)}')
        dong('ms mỗi ảnh, trung vị Python (cv2 mặc định) / Rust 1 luồng', f'{np.median(self.t_py):.0f} / {np.median(self.t_rs):.0f}')


def dem(f):
    t = time.perf_counter()
    r = f()
    return r, time.perf_counter() - t


def mat_goc(g, a):
    """Góc thật nằm ngoài ảnh thì không chấm đúng / sai theo góc."""
    h, w = a.shape[:2]
    return None if g is None or (g < 0).any() or (g[:, 0] >= w).any() or (g[:, 1] >= h).any() else g


def so_goc(o, bo, ten, ham_py, lenh):
    """bo: (ảnh BGR, góc thật hoặc None)."""
    b = Bang(ten)
    for a, g in bo:
        py, t_py = dem(lambda: ham_py(a))
        k = o.goi(lenh, a)
        b.them(py, k['v'], None if g is None else mat_goc(g, a), t_py, k['giay'], max(a.shape[:2]))
    b.in_ra()
    return b


def so_goc_01(o, bo, ten, loai, lenh):
    """goc_tu_do: góc 0–1 (4 chữ số) trên cùng bytes JPEG, mỗi bên tự giải nén."""
    b = Bang(ten + ' (mỗi bên tự giải nén JPEG)')
    for j, a in bo:
        s = np.array([a.shape[1] - 1, a.shape[0] - 1])
        py, t_py = dem(lambda: GIAY.root_from_measure(j, loai))
        k = o.goi('loat', j, viec=lenh, luong=1)
        rs = k['v'][0]['v']
        b.them(None if py is None else np.array(py) * s, None if rs is None else np.array(rs) * s, None, t_py, k['giay'], max(a.shape[:2]))
    b.in_ra()


def so_the_khac(o, ds):
    """ds: ảnh thẻ đã cắt (BGR): chiều thẻ, vị trí QR, làm rõ, đọc QR."""
    chieu = chieu_dung = vt = vt_cung = 0
    d_vt, t = [], {'lam_ro': [[], []], 'xoay': [[], []], 'qr': [[], []]}
    lr_diem = lr_lech = lr_lon = 0
    qr = {'ca_hai': 0, 'chi_py': 0, 'chi_rs': 0, 'khong': 0, 'khac_chu': 0}
    for a in ds:
        py, t1 = dem(lambda: THE.rotate_card(a))
        k = o.goi('xoay_the', a)
        chieu += 1
        chieu_dung += py == k['v']
        t['xoay'][0].append(t1)
        t['xoay'][1].append(k['giay'])
        py = THE._vi_tri_qr(cv2.cvtColor(a, cv2.COLOR_BGR2GRAY))
        rs = o.goi('vi_tri_qr', a)['v']
        vt += 1
        vt_cung += (py is None) == (rs is None)
        if py is not None and rs is not None:
            d_vt.append(float(np.hypot(py[0] - rs[0], py[1] - rs[1])))
        py, t1 = dem(lambda: THE.clarify_card(a))
        k = o.goi('lam_ro', a)
        d = np.abs(py.astype(int) - k['d'].astype(int))
        lr_diem += d.size
        lr_lech += int((d > 0).sum())
        lr_lon = max(lr_lon, int(d.max()))
        t['lam_ro'][0].append(t1)
        t['lam_ro'][1].append(k['giay'])
        ok, buf = cv2.imencode('.png', a)
        py, t1 = dem(lambda: THE.read_qr(buf.tobytes()))
        k = o.goi('qr', a)
        rs = THE.parse_qr(k['v']) if k['v'] else None
        t['qr'][0].append(t1)
        t['qr'][1].append(k['giay'])
        bam = lambda x: hashlib.sha256(repr(sorted(x.items())).encode()).hexdigest()
        if py and rs:
            qr['ca_hai'] += 1
            qr['khac_chu'] += bam(py) != bam(rs)
        else:
            qr['chi_py' if py else 'chi_rs' if rs else 'khong'] += 1
    dong = lambda a, v: print(f'  {a:58s} {v}')
    print(f'\nẢnh thẻ đã cắt: {len(ds)} ảnh')
    dong('chiều thẻ (xoay_the) trùng', f'{chieu_dung}/{chieu}')
    dong('vị trí QR: cùng thấy / không', f'{vt_cung}/{vt}; lệch tâm p50 / p90 / p99 / lớn nhất (phần bề rộng): {pv(d_vt)}')
    dong('làm rõ: điểm ảnh lệch, lệch lớn nhất', f'{100 * lr_lech / max(lr_diem, 1):.4f} %, {lr_lon}')
    dong('đọc QR CCCD: cả hai / chỉ Python / chỉ Rust / không', f'{qr["ca_hai"]} / {qr["chi_py"]} / {qr["chi_rs"]} / {qr["khong"]}; khác nội dung {qr["khac_chu"]}')
    for ten, (p, q) in t.items():
        dong(f'ms trung vị Python / Rust: {ten}', f'{1000 * np.median(p):.0f} / {1000 * np.median(q):.0f}')


def jpeg(a, q=92):
    return cv2.imencode('.jpg', a, [cv2.IMWRITE_JPEG_QUALITY, q])[1].tobytes()


def giai(b):
    return cv2.imdecode(np.frombuffer(b, np.uint8), cv2.IMREAD_COLOR)


# ------------------------------------------------------------------------------------------------ ảnh thật
def anh_pdf(p, toi_da=3):
    """Ảnh JPEG nhúng trong PDF quét, tới `toi_da` trang (bỏ ảnh nhỏ)."""
    import pypdfium2 as pdfium
    import pypdfium2.raw as R
    doc = pdfium.PdfDocument(str(p))
    for i in range(min(len(doc), toi_da)):
        for ob in doc[i].get_objects(filter=[R.FPDF_PAGEOBJ_IMAGE], max_depth=2):
            if 'DCTDecode' in ob.get_filters():
                b = bytes(ob.get_data(decode_simple=False))
                w, h = ob.get_px_size()
                if min(w, h) >= 300 and b[:2] == b'\xff\xd8':
                    yield b
    doc.close()


def bo_that(goc, so_trang, hat=20261123):
    """{'the_da_cat', 'the_chup', 'gcn', 'gt'}: danh sách bytes JPEG."""
    goc = Path(goc)
    ra = {'the_da_cat': [], 'the_chup': [], 'gcn': [], 'gt': []}
    da = set()

    def them(nhom, b):
        k = hashlib.sha256(b).digest()
        if k not in da:
            da.add(k)
            ra[nhom].append(b)

    for p in sorted(goc.glob('*/*/nhap_don/*/*/*.jpg')):
        if p.name in ('truoc.jpg', 'sau.jpg'):
            b = p.read_bytes()
            a = giai(b)
            if a is not None:
                them('the_da_cat' if sorted(a.shape[:2]) == [638, 1012] else 'the_chup', b)
    for p in sorted(goc.glob('*/*/tiep_nhan/**/*.jpg')):
        them('gt' if p.name.startswith('GT') else 'gcn', p.read_bytes())
    r = random.Random(hat)
    pdf = sorted(goc.glob('*/*/dau_vao/ho_so_quet/**/*.pdf'))
    r.shuffle(pdf)
    for p in pdf:
        loai = 'gt' if re.search(r'(^|[ _-])GT', p.stem) else 'gcn' if re.search(r'GCN', p.stem) else None
        if loai is None or len(ra[loai]) >= so_trang:
            continue
        try:
            for b in anh_pdf(p):
                if len(ra[loai]) < so_trang:
                    them(loai, b)
        except Exception:  # noqa: BLE001 — PDF lạ: bỏ
            continue
        if len(ra['gt']) >= so_trang and len(ra['gcn']) >= so_trang:
            break
    return ra


def bo_ghep(ds, hat, gcn=False):
    """Ảnh thật (thẻ / trang giấy đã cắt) đặt lên nền giả trong bộ nhớ: có góc thật để chấm."""
    for i, b in enumerate(ds):
        r = np.random.default_rng(hat * 1000 + i)
        vat = giai(b)
        ten, ts = GIA.CA[i % len(GIA.CA)]
        if gcn:
            k = 1800 / max(vat.shape[:2])
            vat = cv2.resize(vat, None, fx=k, fy=k, interpolation=cv2.INTER_AREA) if k < 1 else vat
            m = np.full(vat.shape[:2], 255, np.uint8)
        else:
            m = GIA.the(np.random.default_rng(0), 'sau')[1]
            vat = vat if vat.shape[:2] == (638, 1012) else cv2.rotate(vat, cv2.ROTATE_90_CLOCKWISE)
        n = GIA.nen(r, 1800, 1350, GIA.NEN[i % len(GIA.NEN)])
        xoay = float(r.uniform(-15, 15)) + (0 if gcn else (0, 90, 180, 270)[i % 4])
        a, g = GIA.dat(r, n, vat, m, float(r.uniform(0.3, 0.5) if gcn else r.uniform(0.12, 0.45)), xoay)
        yield GIA.anh_sang(r, a, **ts), g


def that(o, goc, so_trang):
    b = bo_that(goc, so_trang)
    print('\n==== ẢNH THẬT:', ', '.join(f'{k} {len(v)}' for k, v in b.items()))
    bgr = lambda ds: ((giai(x), None) for x in ds)
    so_goc(o, bgr(b['gcn']), 'tim_gcn, ảnh trang GCN thật', GIAY.find_gcn, 'tim_gcn')
    so_goc_01(o, [(x, giai(x)) for x in b['gcn']], 'goc_tu_do GCN thật', 'GCN', 'goc_gcn')
    so_goc(o, bgr(b['gt']), 'tim_the, ảnh trang GT thật', lambda a: THE.find_card(a)[0], 'tim_the')
    so_goc_01(o, [(x, giai(x)) for x in b['gt']], 'goc_tu_do GT thật', 'GT', 'goc_gt')
    so_goc(o, bgr(b['the_chup']), 'tim_the, ảnh CCCD chụp của đơn (nguyên khung)', lambda a: THE.find_card(a)[0], 'tim_the')
    r = np.random.default_rng(5)
    chon = [b['the_da_cat'][i] for i in r.permutation(len(b['the_da_cat']))[:160]]
    so_goc(o, bo_ghep(chon, 7), 'tim_the, thẻ thật ghép lên nền giả', lambda a: THE.find_card(a)[0], 'tim_the')
    so_goc(o, bo_ghep(b['gcn'][:120], 8, True), 'tim_gcn, trang GCN thật ghép lên nền giả', GIAY.find_gcn, 'tim_gcn')
    so_the_khac(o, [giai(x) for x in b['the_da_cat'] + b['the_chup']])


def gia(o, so):
    print('==== ẢNH GIẢ')
    g = list(GIA.bo_gcn(so))
    so_goc(o, ((a, q) for _, a, q in g), 'tim_gcn, ảnh giả', GIAY.find_gcn, 'tim_gcn')
    so_goc_01(o, [(jpeg(a), a) for _, a, _ in g], 'goc_tu_do GCN giả', 'GCN', 'goc_gcn')
    t = list(GIA.bo_the(so))
    so_goc(o, ((a, q) for _, a, q in t), 'tim_the, ảnh giả', lambda a: THE.find_card(a)[0], 'tim_the')
    so_goc_01(o, [(jpeg(a), a) for _, a, _ in t], 'goc_tu_do GT giả', 'GT', 'goc_gt')
    so_the_khac(o, [a for _, a, _ in GIA.bo_qr(so)])


def bo_nho_dinh(pid):
    """RAM đỉnh (MB) của tiến trình trên Windows."""
    import ctypes
    from ctypes import wintypes

    class Dem(ctypes.Structure):
        _fields_ = [('cb', wintypes.DWORD), ('loi', wintypes.DWORD)] + [(f'x{i}', ctypes.c_size_t) for i in range(8)]
    k = ctypes.WinDLL('kernel32')
    k.OpenProcess.restype = wintypes.HANDLE
    h = k.OpenProcess(0x0410, False, pid)
    d = Dem()
    d.cb = ctypes.sizeof(d)
    ctypes.WinDLL('psapi').GetProcessMemoryInfo(wintypes.HANDLE(h), ctypes.byref(d), d.cb)
    k.CloseHandle(wintypes.HANDLE(h))
    return d.x0 / 2 ** 20


def thoi_gian(exe, so):
    """Ảnh giả cỡ 12 triệu điểm (điện thoại): giải nén JPEG + dò, một luồng và nhiều luồng; RAM đỉnh từng tiến trình."""
    bo = {'goc_gcn': [jpeg(a) for _, a, _ in GIA.bo_gcn(so, 11, 4000, 3000)], 'goc_gt': [jpeg(a) for _, a, _ in GIA.bo_the(so, 12, 4000, 3000)]}
    py = {'goc_gcn': lambda j: GIAY.root_from_measure(j, 'GCN'), 'goc_gt': lambda j: GIAY.root_from_measure(j, 'GT')}
    print(f'==== THỜI GIAN, {so} ảnh 12 triệu điểm mỗi loại, ms / ảnh (tổng thời gian chờ chia số ảnh), gồm giải nén JPEG')
    for viec, ds in bo.items():
        for luong in (1, 4, 8):
            o = Ong(exe)
            o.goi('loat', *ds[:2], viec=viec, luong=luong)
            _, t = dem(lambda: o.goi('loat', *ds, viec=viec, luong=luong))
            print(f'  {viec:8s} Rust {luong} luồng: {1000 * t / len(ds):7.0f}   RAM đỉnh {bo_nho_dinh(o.p.pid):.0f} MB')
            o.dong()
        for ten, cvl, luong in (('cv2 1 luồng, 1 việc', 1, 1), ('cv2 mặc định, 1 việc', -1, 1), ('cv2 1 luồng, 4 việc', 1, 4), ('cv2 1 luồng, 8 việc', 1, 8)):
            cv2.setNumThreads(cvl)
            py[viec](ds[0])
            with ThreadPoolExecutor(luong) as p:
                _, t = dem(lambda: list(p.map(py[viec], ds)))
            print(f'  {viec:8s} Python {ten}: {1000 * t / len(ds):7.0f}   RAM đỉnh tới lúc này {bo_nho_dinh(os.getpid()):.0f} MB')
    cv2.setNumThreads(-1)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('exe')
    p.add_argument('--so', type=int, default=84, help='số ảnh giả mỗi bộ')
    p.add_argument('--that', help='thư mục data')
    p.add_argument('--so-trang', type=int, default=250)
    p.add_argument('--thoi-gian', action='store_true')
    n = p.parse_args()
    if n.thoi_gian:
        return thoi_gian(n.exe, 24)
    o = Ong(n.exe)
    if n.that:
        that(o, n.that, n.so_trang)
    else:
        gia(o, n.so)
    o.dong()


if __name__ == '__main__':
    main()
