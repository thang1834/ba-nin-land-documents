"""So từng phép tính ảnh / hình học của bản Rust với Pillow, OpenCV, pyclipper trên dữ liệu ngẫu nhiên.

    python -X utf8 kiem_phep.py <thu-nghiem-ocr.exe>
"""
import sys

import cv2
import numpy as np
import pyclipper
from PIL import Image
from shapely.geometry import Polygon

from may_rust import MayRust

R = MayRust(sys.argv[1])
rng = np.random.default_rng(7)


def anh_thu(w, h):
    """Nửa số ảnh là nhiễu thuần, nửa là nét đậm nhạt (giống chữ)."""
    if rng.random() < 0.5:
        return rng.integers(0, 256, (h, w, 3), dtype=np.uint8)
    a = np.full((h, w, 3), 235, np.uint8)
    for _ in range(40):
        p = rng.integers(0, max(w, h), 4).tolist()
        cv2.line(a, (p[0] % w, p[1] % h), (p[2] % w, p[3] % h), rng.integers(0, 256, 3).tolist(), int(rng.integers(1, 4)), cv2.LINE_AA)
    return a


def lenh_anh(lenh, a, **kw):
    j, b = R.goi(lenh, a.tobytes(), w=a.shape[1], h=a.shape[0], **kw)
    return np.frombuffer(b, np.uint8).reshape(j['h'], j['w'], 3)


def bao(ten, lech):
    lech = np.concatenate([np.asarray(x).ravel() for x in lech]).astype(float)
    print(f'{ten:34s} {len(lech):>10,} giá trị  trùng {np.mean(lech == 0) * 100:8.4f} %  lệch lớn nhất {lech.max():.4g}  trung bình {lech.mean():.4g}')


def hieu(a, b):
    assert a.shape == b.shape, (a.shape, b.shape)
    return np.abs(a.astype(int) - b.astype(int))


ra = []
for _ in range(2000):
    w, h = (int(v) for v in rng.integers(20, 6000, 2))
    im = Image.new('1', (w, h))
    im.thumbnail((1400, 1400))
    j, _b = R.goi('co_thumbnail', w=w, h=h)
    ra.append([abs(im.size[0] - j['w']), abs(im.size[1] - j['h'])])
bao('cỡ thumbnail (Pillow)', ra)

ra = []
for _ in range(12):
    w, h = (int(v) for v in rng.integers(300, 900, 2))
    a = anh_thu(w, h)
    k = rng.uniform(0.3, 0.95)
    rw, rh = int(w * k), int(h * k)
    ra.append(hieu(lenh_anh('resize_pil', a, rw=rw, rh=rh), np.asarray(Image.fromarray(a).resize((rw, rh), Image.Resampling.BICUBIC))))
bao('thu nhỏ bicubic (Pillow)', ra)

ra = []
for i in range(60):
    w, h = (int(v) for v in rng.integers(20, 700, 2))
    a = anh_thu(w, h)
    rw, rh = (w // 2, h // 2) if i < 4 else (int(w * rng.uniform(0.4, 2)), int(h * rng.uniform(0.4, 2))) if i < 30 else (max(1, int(48 * w / h)), 48)
    if i < 4:
        a = a[:rh * 2, :rw * 2].copy()
    ra.append(hieu(lenh_anh('resize_cv', a, rw=rw, rh=rh), cv2.resize(a, (rw, rh))))
bao('resize song tuyến (OpenCV)', ra)

ra, ria = [], []
for i in range(60):
    a = anh_thu(400, 300)
    x, y, w, h, g = rng.uniform(40, 300), rng.uniform(40, 200), rng.uniform(40, 150), rng.uniform(12, 40), rng.uniform(-0.6, 0.6) if i % 2 else 0
    c, s = np.cos(g), np.sin(g)
    hop = np.round([[x + dx * c - dy * s, y + dx * s + dy * c] for dx, dy in ((0, 0), (w, 0), (w, h), (0, h))])
    if i % 5 == 4:
        hop += rng.integers(-3, 4, hop.shape)
    hop = np.clip(hop, 0, [399, 299]).astype(np.float32)
    rw = int(max(np.linalg.norm(hop[0] - hop[1]), np.linalg.norm(hop[2] - hop[3])))
    rh = int(max(np.linalg.norm(hop[0] - hop[3]), np.linalg.norm(hop[1] - hop[2])))
    if rw < 4 or rh < 4:
        continue
    m = cv2.getPerspectiveTransform(hop, np.float32([[0, 0], [rw, 0], [rw, rh], [0, rh]]))
    py = cv2.warpPerspective(a, m, (rw, rh), borderMode=cv2.BORDER_REPLICATE, flags=cv2.INTER_CUBIC)
    ra.append(hieu(lenh_anh('warp', a, rw=rw, rh=rh, so=hop.ravel().tolist()), py))
bao('cắt phối cảnh bicubic (OpenCV)', ra)

ra = []
for i in range(4000):
    n = int(rng.integers(3, 60))
    if i % 2:
        p = rng.integers(0, 60, (n, 2))
    else:
        g = rng.uniform(-0.5, 0.5)
        q = rng.uniform(-1, 1, (n, 2)) * [60, 12]
        p = np.round(q @ np.array([[np.cos(g), -np.sin(g)], [np.sin(g), np.cos(g)]]) + 100).astype(int)
    box = cv2.minAreaRect(p.reshape(-1, 1, 2).astype(np.int32))
    pt = sorted(list(cv2.boxPoints(box)), key=lambda v: v[0])
    i1, i4 = (0, 1) if pt[1][1] > pt[0][1] else (1, 0)
    i2, i3 = (2, 3) if pt[3][1] > pt[2][1] else (3, 2)
    py = np.array([pt[i1], pt[i2], pt[i3], pt[i4]])
    j = R.goi('hop_nho', so=p.ravel().tolist())[0]['hop']
    ra.append(np.max(np.abs(np.array(j[0]) - py)))
ra = np.array(ra)
bao('hình chữ nhật nhỏ nhất (OpenCV)', [np.where(ra < 0.01, 0, ra)])

ra, ria = [], []
for i in range(3000):
    g = rng.uniform(-0.6, 0.6) if i % 2 else 0
    w, h = rng.uniform(4, 400), rng.uniform(4, 40)
    q = np.array([[-w, -h], [w, -h], [w, h], [-w, h]]) / 2
    box = (q @ np.array([[np.cos(g), np.sin(g)], [-np.sin(g), np.cos(g)]]) + [300, 300]).astype(np.float32)
    po = Polygon(box)
    of = pyclipper.PyclipperOffset()
    of.AddPath(box, pyclipper.JT_ROUND, pyclipper.ET_CLOSEDPOLYGON)
    kq = of.Execute(po.area * 1.6 / po.length)
    py = cv2.boxPoints(cv2.minAreaRect(np.array(kq).reshape((-1, 1, 2))))
    ru = R.goi('noi_hop', so=box.astype(float).ravel().tolist())[0]['diem']
    rub = cv2.boxPoints(cv2.minAreaRect(np.array(ru, np.int32).reshape((-1, 1, 2))))
    ra.append(len(set(map(tuple, kq[0])) ^ set(map(tuple, ru))))
    ria.append(np.max(np.abs(np.sort(py, 0) - np.sort(rub, 0))))
bao('nới hộp: điểm khác pyclipper', [ra])
bao('nới hộp: góc hộp cuối', [ria])

ra = []
for i in range(1500):
    xs = rng.random((80, 200)).astype(np.float32)
    g = rng.uniform(-1.5, 1.5) if i % 2 else 0
    w, h = rng.uniform(4, 70), rng.uniform(4, 30)
    q = np.array([[-w, -h], [w, -h], [w, h], [-w, h]]) / 2
    box = (q @ np.array([[np.cos(g), np.sin(g)], [-np.sin(g), np.cos(g)]]) + [100, 40]).astype(np.float32)
    b = box.copy()
    x0, x1 = (int(np.clip(v, 0, 199)) for v in (np.floor(b[:, 0].min()), np.ceil(b[:, 0].max())))
    y0, y1 = (int(np.clip(v, 0, 79)) for v in (np.floor(b[:, 1].min()), np.ceil(b[:, 1].max())))
    mask = np.zeros((y1 - y0 + 1, x1 - x0 + 1), np.uint8)
    b[:, 0] -= x0
    b[:, 1] -= y0
    cv2.fillPoly(mask, b.reshape(1, -1, 2).astype(np.int32), 1)
    py = cv2.mean(xs[y0:y1 + 1, x0:x1 + 1], mask)[0]
    ru = R.goi('diem_hop', xs.tobytes(), w=200, h=80, so=box.astype(float).ravel().tolist())[0]['diem']
    ra.append(abs(py - ru))
ra = np.array(ra)
bao('điểm hộp (fillPoly + mean)', [np.where(ra < 1e-6, 0, ra)])

# cả chuỗi sau mô hình phát hiện, trên bản đồ xác suất tự sinh (nhiều dòng nghiêng, lỗ, chạm mép)
from rapidocr.ch_ppocr_det.main import TextDetector  # noqa: E402
from rapidocr.ch_ppocr_det.utils import DBPostProcess  # noqa: E402

hau = DBPostProcess(thresh=0.3, box_thresh=0.5, max_candidates=1000, unclip_ratio=1.6, use_dilation=True, score_mode='fast')
so_hop, trung, lech, so_py = 0, 0, [], 0
for i in range(60):
    xs = np.zeros((480, 640), np.float32)
    for _ in range(int(rng.integers(5, 40))):
        p = (float(rng.uniform(0, 640)), float(rng.uniform(0, 480)))
        kich = (float(rng.uniform(6, 260)), float(rng.uniform(3, 26)))
        cv2.fillPoly(xs, [cv2.boxPoints((p, kich, float(rng.uniform(-8, 8)) if i % 2 else 0)).astype(np.int32)], float(rng.uniform(0.35, 1)))
    xs = cv2.GaussianBlur(xs, (5, 5), 0) + rng.normal(0, 0.03, xs.shape).astype(np.float32)
    rw, rh = 1003, 751
    hop, _ = hau(xs[None, None], (rh, rw))
    hop = TextDetector.sorted_boxes(hop) if len(hop) else hop
    ru = np.array(R.goi('hop_tu_ban_do', xs.astype(np.float32).tobytes(), w=640, h=480, rw=rw, rh=rh)[0]['hop'])
    so_py += len(hop)
    so_hop += len(ru)
    s_py, s_ru = {tuple(h.ravel().tolist()) for h in hop}, {tuple(h.ravel().tolist()) for h in ru}
    trung += len(s_py & s_ru)
    if hop.shape == ru.shape:
        lech.append(np.abs(hop - ru).max())
print(f'chuỗi sau phát hiện: Python {so_py} hộp, Rust {so_hop}, trùng hệt cả 4 góc {trung} ({trung / so_py * 100:.2f} %); '
      f'{sum(v == 0 for v in lech)}/60 bản đồ trùng cả thứ tự')
R.dong()
