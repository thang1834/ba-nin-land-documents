"""So từng phép của bản Rust với OpenCV trên dữ liệu ngẫu nhiên (ảnh vân, hình khối, nhiễu — không dùng ảnh thật).

    python -X utf8 kiem_phep.py <thu-nghiem-anh.exe> [--lan 20] [--chi gauss,lsd]
"""

import argparse
import io
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageOps

from ong import Ong

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / 'scripts'))
from may_chu import anh as ANH  # noqa: E402
from may_chu import cccd as THE  # noqa: E402
from may_chu import nan as NAN  # noqa: E402

sys.stdout.reconfigure(encoding='utf-8')
BO = {}


def phep(ten):
    def gan(f):
        BO[ten] = f
        return f
    return gan


def anh_thu(r, w=None, h=None, kenh=3):
    """Ảnh ngẫu nhiên có mảng phẳng, dốc, nhiễu, hình chữ nhật xoay và chữ."""
    w, h = w or int(r.integers(180, 640)), h or int(r.integers(180, 640))
    nen = np.linspace(r.uniform(20, 235, kenh), r.uniform(20, 235, kenh), w)[None]
    a = np.repeat(nen, h, 0) + np.linspace(0, r.uniform(-50, 50), h)[:, None, None]
    a = np.ascontiguousarray(np.clip(a, 0, 255).astype('uint8'))
    for _ in range(int(r.integers(2, 6))):
        c = r.uniform([0, 0], [w, h])
        q = cv2.boxPoints(((float(c[0]), float(c[1])), (float(r.uniform(20, w)), float(r.uniform(20, h))), float(r.uniform(0, 180))))
        cv2.fillPoly(a, [q.astype(np.int32)], [int(x) for x in r.integers(0, 255, kenh)], lineType=cv2.LINE_AA)
    for _ in range(4):
        cv2.putText(a, 'THU 0123', (int(r.integers(0, w)), int(r.integers(0, h))), cv2.FONT_HERSHEY_SIMPLEX, float(r.uniform(0.4, 1.5)),
                    [int(x) for x in r.integers(0, 255, kenh)], 1, cv2.LINE_AA)
    a = cv2.GaussianBlur(a, (0, 0), float(r.uniform(0.4, 1.2)))
    a = np.clip(a + r.normal(0, r.uniform(0, 4), a.shape), 0, 255).astype('uint8')
    return a if kenh > 1 else a.reshape(h, w)


def xam_thu(r, w=None, h=None):
    return cv2.cvtColor(anh_thu(r, w, h), cv2.COLOR_BGR2GRAY)


def mat_na_thu(r):
    a = cv2.GaussianBlur(r.integers(0, 256, (int(r.integers(60, 300)), int(r.integers(60, 300))), dtype=np.uint8), (0, 0), float(r.uniform(1, 6)))
    return ((a > np.median(a)) * 255).astype('uint8')


def tu_giac(r, w, h, le=0.15):
    g = np.array([[0, 0], [w, 0], [w, h], [0, h]], float)
    return g + r.uniform(-le, le, (4, 2)) * [w, h] + (np.array([w, h]) / 2 - g) * 0.2


class So:
    def __init__(self):
        self.diem = self.lech = self.ca = self.dung = 0
        self.lon = 0.0

    def mang(self, a, b):
        a, b = np.asarray(a), np.asarray(b)
        self.ca += 1
        if a.shape != b.shape:
            self.lon = float('inf')
            self.diem += a.size
            self.lech += a.size
            return
        d = np.abs(a.astype('float64') - b.astype('float64'))
        self.diem += a.size
        self.lech += int((d > 0).sum())
        self.lon = max(self.lon, float(d.max()) if d.size else 0.0)
        self.dung += not d.any()


@phep('cvtColor BGR2GRAY')
def _(o, r, s):
    a = anh_thu(r)
    s.mang(cv2.cvtColor(a, cv2.COLOR_BGR2GRAY), o.goi('xam', a)['d'])


@phep('cvtColor BGR2LAB (mọi màu bước 5)')
def _(o, r, s):
    a = r.integers(0, 256, (300, 300, 3), dtype=np.uint8)
    s.mang(cv2.cvtColor(a, cv2.COLOR_BGR2LAB).astype('float32'), o.goi('lab', a)['d'])


@phep('cvtColor BGR2HSV (S, V)')
def _(o, r, s):
    a = r.integers(0, 256, (300, 300, 3), dtype=np.uint8)
    s.mang(cv2.cvtColor(a, cv2.COLOR_BGR2HSV)[..., 1:], o.goi('sv', a)['d'])


@phep('GaussianBlur u8 5, 7')
def _(o, r, s):
    a = anh_thu(r)
    for n in (5, 7):
        s.mang(cv2.GaussianBlur(a, (n, n), 0), o.goi('gauss', a, so=(n, 0))['d'])


@phep('GaussianBlur u8 σ 2, 4')
def _(o, r, s):
    a = anh_thu(r)
    for v in (2, 4):
        s.mang(cv2.GaussianBlur(a, (0, 0), v), o.goi('gauss_sigma', a, so=(v,))['d'])


@phep('resize INTER_AREA thu nhỏ')
def _(o, r, s):
    a = anh_thu(r)
    h, w = a.shape[:2]
    k = float(r.uniform(0.2, 0.99))
    co = (round(w * k), round(h * k))
    s.mang(cv2.resize(a, co, interpolation=cv2.INTER_AREA), o.goi('resize_area', a, so=co)['d'])
    s.mang(cv2.resize(a, None, fx=k, fy=k, interpolation=cv2.INTER_AREA), o.goi('resize_area', a, so=(*co, k))['d'])


@phep('resize INTER_AREA chia hết 2, 3, 4')
def _(o, r, s):
    for n in (2, 3, 4):
        a = anh_thu(r, 60 * n, 50 * n)
        s.mang(cv2.resize(a, (60, 50), interpolation=cv2.INTER_AREA), o.goi('resize_area', a, so=(60, 50))['d'])
        a = xam_thu(r, 60 * n, 50 * n)
        s.mang(cv2.resize(a, (60, 50), interpolation=cv2.INTER_AREA), o.goi('resize_area', a, so=(60, 50))['d'])


@phep('resize INTER_AREA phóng (bỏ lẹm)')
def _(o, r, s):
    a = anh_thu(r, 400, 300)
    s.mang(cv2.resize(a[6:-6, 6:-6], (400, 300), interpolation=cv2.INTER_AREA),
           o.goi('resize_area', np.ascontiguousarray(a[6:-6, 6:-6]), so=(400, 300))['d'])


@phep('resize INTER_NEAREST')
def _(o, r, s):
    a = xam_thu(r)
    h, w = a.shape
    co = (round(w * 0.83), round(h * 0.83))
    s.mang(cv2.resize(a, co, interpolation=cv2.INTER_NEAREST), o.goi('resize_gan', a, so=co)['d'])
    s.mang(cv2.resize(a, (w * 2 + 3, h + 7), interpolation=cv2.INTER_NEAREST), o.goi('resize_gan', a, so=(w * 2 + 3, h + 7))['d'])


@phep('resize INTER_LINEAR_EXACT 0,8')
def _(o, r, s):
    a = xam_thu(r)
    s.mang(cv2.resize(a, None, fx=0.8, fy=0.8, interpolation=cv2.INTER_LINEAR_EXACT), o.goi('resize_chinh_xac', a, so=(0.8,))['d'])


@phep('resize INTER_CUBIC 2×, 3×')
def _(o, r, s):
    a = xam_thu(r)
    for k in (2, 3):
        s.mang(cv2.resize(a, None, fx=k, fy=k, interpolation=cv2.INTER_CUBIC), o.goi('resize_bac_ba', a, so=(k,))['d'])


@phep('resize INTER_LINEAR f32')
def _(o, r, s):
    a = r.uniform(0, 1, (20, 32)).astype('float32')
    s.mang(cv2.resize(a, (1012, 638), interpolation=cv2.INTER_LINEAR), o.goi('resize_f32', a, so=(1012, 638))['d'])


@phep('blur f32 3 (lặp), 15 (gương)')
def _(o, r, s):
    a = r.integers(0, 256, (200, 300)).astype('float32')
    s.mang(cv2.blur(a, (3, 3), borderType=cv2.BORDER_REPLICATE), o.goi('blur_lap', a, so=(3,))['d'])
    s.mang(cv2.blur(a, (15, 15)), o.goi('blur_guong', a, so=(15,))['d'])


@phep('Laplacian CV_32F')
def _(o, r, s):
    a = xam_thu(r)
    s.mang(cv2.Laplacian(a, cv2.CV_32F), o.goi('laplacian', a)['d'])
    s.mang(cv2.Laplacian(a.astype('float32'), cv2.CV_32F, ksize=1), o.goi('laplacian', a)['d'])


@phep('warpPerspective bậc ba, viền lặp')
def _(o, r, s):
    a = anh_thu(r)
    q = tu_giac(r, a.shape[1], a.shape[0]).astype('float32')
    d = np.float32([[0, 0], [400, 0], [400, 250], [0, 250]])
    s.mang(cv2.warpPerspective(a, cv2.getPerspectiveTransform(q, d), (400, 250), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE),
           o.goi('warp', a, so=[*q.ravel(), *d.ravel(), 400, 250, 1])['d'])


@phep('warpPerspective song tuyến, ngoài đen')
def _(o, r, s):
    a = anh_thu(r)
    q = tu_giac(r, a.shape[1], a.shape[0]).astype('float32')
    d = np.float32([[0, 0], [400, 0], [400, 250], [0, 250]])
    s.mang(cv2.warpPerspective(a, cv2.getPerspectiveTransform(q, d), (400, 250)), o.goi('warp', a, so=[*q.ravel(), *d.ravel(), 400, 250, 0])['d'])


@phep('remap song tuyến f32')
def _(o, r, s):
    a = anh_thu(r).astype('float32') / 255
    x = r.uniform(-5, a.shape[1] + 5, (1, 2000)).astype('float32')
    y = r.uniform(-5, a.shape[0] + 5, (1, 2000)).astype('float32')
    s.mang(cv2.remap(a, x, y, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE), o.goi('remap', a, x, y)['d'])


@phep('threshold Otsu')
def _(o, r, s):
    a = xam_thu(r)
    s.mang([cv2.threshold(a, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)[0]], [o.goi('otsu', a)['v']])


@phep('Canny')
def _(o, r, s):
    a = xam_thu(r)
    for t in ((30, 100), (50, 150)):
        s.mang(cv2.Canny(a, *t), o.goi('canny', a, so=t)['d'])


@phep('erode / dilate / open / close chữ nhật, elip')
def _(o, r, s):
    m = mat_na_thu(r)
    for n, elip in ((3, 0), (7, 0), (15, 0), (9, 1), (41, 1)):
        k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (n, n)) if elip else np.ones((n, n), np.uint8)
        for i, op in enumerate((cv2.MORPH_DILATE, cv2.MORPH_ERODE, cv2.MORPH_OPEN, cv2.MORPH_CLOSE)):
            s.mang(cv2.morphologyEx(m, op, k), o.goi('hinh_thai', m, so=(n, elip, i))['d'])
    k = cv2.getStructuringElement(cv2.MORPH_RECT, (30, 3))
    s.mang(cv2.morphologyEx(m, cv2.MORPH_CLOSE, k), o.goi('hinh_thai', m, so=(30, 0, 3, 3))['d'])


@phep('adaptiveThreshold MEAN 31 INV')
def _(o, r, s):
    a = xam_thu(r)
    s.mang(cv2.adaptiveThreshold(a, 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY_INV, 31, 15), o.goi('nguong_tb', a, so=(31, 15, 1))['d'])


@phep('adaptiveThreshold GAUSSIAN 31')
def _(o, r, s):
    a = xam_thu(r)
    s.mang(cv2.adaptiveThreshold(a, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 31, 5), o.goi('nguong_gauss', a, so=(31, 5))['d'])


@phep('findContours ngoài (điểm, thứ tự)')
def _(o, r, s):
    m = mat_na_thu(r)
    v, _ = cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    v = [c.reshape(-1, 2).tolist() for c in v]
    s.mang([0], [0 if v == o.goi('vien', m)['v'] else 1])


@phep('connectedComponentsWithStats')
def _(o, r, s):
    m = mat_na_thu(r)
    n, _, st, _ = cv2.connectedComponentsWithStats(m)
    s.mang([0], [0 if sorted(map(tuple, st[1:, :4].tolist())) == sorted(map(tuple, o.goi('vung', m)['v'])) else 1])


@phep('approxPolyDP')
def _(o, r, s):
    v, _ = cv2.findContours(mat_na_thu(r), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    for c in v:
        cv = cv2.arcLength(c, True)
        for e in (0.01, 0.02, 0.05, 0.08):
            g = cv2.approxPolyDP(c, e * cv, True).reshape(-1, 2).tolist()
            s.mang([0], [0 if g == o.goi('xap_xi', so=[e * cv, *c.ravel()])['v'] else 1])


@phep('contourArea, arcLength, isContourConvex, convexHull, minAreaRect')
def _(o, r, s):
    v, _ = cv2.findContours(mat_na_thu(r), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    for c in v:
        k = o.goi('da_giac', so=c.ravel())
        s.mang([cv2.contourArea(c), cv2.arcLength(c, True), cv2.isContourConvex(c)], [k['dt'], k['cv'], k['tinh_loi']])
        if len(c) > 2:
            s.mang(cv2.convexHull(c).reshape(-1, 2), np.array(k['bao']).reshape(-1, 2))
            hcn = cv2.minAreaRect(c)
            s.mang(np.sort(hcn[1]).astype('float32'), np.sort(np.float32(k['co'])))
            g, t = cv2.boxPoints(hcn), np.float32(k['goc'])     # OpenCV 5 có khi đổi góc bắt đầu: so từng góc với góc gần nhất
            s.mang(g, t[np.linalg.norm(g[:, None] - t[None], axis=2).argmin(1)])


@phep('intersectConvexConvex')
def _(o, r, s):
    a, b = tu_giac(r, 300, 200).astype('float32'), (tu_giac(r, 300, 200) + r.uniform(-60, 60, 2)).astype('float32')
    s.mang([np.float32(cv2.intersectConvexConvex(a, b)[0])], [np.float32(o.goi('giao', so=[*a.ravel(), *b.ravel()])['v'])])


@phep('LSD (số đoạn, thứ tự, tọa độ)')
def _(o, r, s):
    a = xam_thu(r)
    d = cv2.createLineSegmentDetector().detect(a)[0].reshape(-1, 4)
    s.mang(d, np.frombuffer(o.goi('lsd', a)['d'], 'f4').reshape(-1, 4))


@phep('grabCut 4 lượt')
def _(o, r, s):
    a = anh_thu(r, 240, 180)
    m = np.full(a.shape[:2], cv2.GC_PR_BGD, np.uint8)
    m[:8], m[-8:], m[:, :8], m[:, -8:] = 0, 0, 0, 0
    m[50:130, 60:190] = cv2.GC_PR_FGD
    m[70:110, 80:170] = cv2.GC_FGD
    m2 = m.copy()
    cv2.setRNGSeed(20261111)
    cv2.grabCut(a, m, None, np.zeros((1, 65)), np.zeros((1, 65)), 4, cv2.GC_INIT_WITH_MASK)
    s.mang(m, o.goi('grabcut', a, m2, so=(4, 20261111))['d'])


@phep('Pillow: thumbnail, resize LANCZOS')
def _(o, r, s):
    a = anh_thu(r, int(r.integers(200, 900)), int(r.integers(200, 900)))
    im = Image.fromarray(a)
    b = im.copy()
    b.thumbnail((190, 190))
    s.mang(np.asarray(b), o.goi('pil_thumbnail', a, so=(190,))['d'])
    co = (int(im.width * 0.63), int(im.height * 0.63))
    s.mang(np.asarray(im.resize(co, Image.LANCZOS)), o.goi('pil_resize', a, so=(*co, 1))['d'])


@phep('Pillow: nan.nan (PERSPECTIVE BICUBIC)')
def _(o, r, s):
    a = anh_thu(r)
    q = np.clip(tu_giac(r, 1, 1), 0, 1)
    s.mang(np.asarray(NAN.straighten(Image.fromarray(a), q.tolist())), o.goi('pil_nan', a, so=q.ravel())['d'])


@phep('Pillow: convert L; anh.do_anh (nét, sáng)')
def _(o, r, s):
    a = anh_thu(r, 1500, 1100)
    s.mang(np.asarray(Image.fromarray(a).convert('L')), o.goi('pil_xam', a)['d'])
    b = io.BytesIO()
    Image.fromarray(a).save(b, 'PNG')
    d = ANH.measure_image(b.getvalue())
    s.mang(np.float32([d['net'], d['sang']]), np.float32(o.goi('do_anh', a)['v']))


@phep('EXIF: xoay 8 hướng (PNG)')
def _(o, r, s):
    for h in range(1, 9):
        im = Image.fromarray(anh_thu(r))
        ex = Image.Exif()
        ex[0x0112] = h
        b = io.BytesIO()
        im.save(b, 'PNG', exif=ex)
        s.mang(np.asarray(ImageOps.exif_transpose(Image.open(io.BytesIO(b.getvalue()))).convert('RGB')), o.goi('mo', b.getvalue())['d'])


@phep('giải nén JPEG q92 4:2:0 (zune-jpeg / libjpeg-turbo)')
def _(o, r, s):
    b = io.BytesIO()
    Image.fromarray(anh_thu(r)).save(b, 'JPEG', quality=92)
    s.mang(np.asarray(Image.open(b).convert('RGB')), o.goi('mo', b.getvalue())['d'])


@phep('cccd.lam_ro_the (cả hàm)')
def _(o, r, s):
    a = anh_thu(r, 1012, 638)
    s.mang(THE.clarify_card(a), o.goi('lam_ro', a)['d'])


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('exe')
    p.add_argument('--lan', type=int, default=20)
    p.add_argument('--chi', default='')
    n = p.parse_args()
    o = Ong(n.exe)
    chi = [x for x in n.chi.split(',') if x]
    print(f'{"phép":64s} {"ca trùng hệt":>14s} {"giá trị lệch":>14s} {"lệch lớn nhất":>14s}')
    for ten, f in BO.items():
        if chi and not any(c.lower() in ten.lower() for c in chi):
            continue
        r, s = np.random.default_rng(20261123), So()
        for _ in range(n.lan):
            f(o, r, s)
        print(f'{ten:64s} {s.dung:>6d}/{s.ca:<7d} {100 * s.lech / max(s.diem, 1):>12.4f} % {s.lon:>14.6g}')
    o.dong()


if __name__ == '__main__':
    main()
