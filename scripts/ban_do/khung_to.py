"""
Tách file bản đồ tổng (nhiều tờ trong một DGN) theo khung tờ.

Quan sát trên "Tong bd-bs 2020.dgn" (Bích Động, 23/10/2026): mỗi tờ có khung vuông 700 m (kèm khung ngoài 720 m) trên
"Level 63" và dòng chữ "TỜ SỐ N" ngay dưới mép dưới khung (~20 m), cùng level; số N trùng số tờ trong tên file riêng
(TỜ SỐ 81 = DC81). Chữ "TỜ SỐ N" sát mép trên/trái/phải là số tờ tiếp biên, sơ đồ phân mảnh có ô 360 m, nhóm tờ có khung
1 400 m → chỉ giữ khung cỡ phổ biến nhất và tiêu đề nằm dưới mép dưới.
"""

import re
from collections import defaultdict

from . import hinh_hoc, nhan

CANH_MIN, CANH_MAX = 300.0, 3000.0     # m: cạnh khung tờ hợp lệ (1/1000: 500–600, 1/2000: 700–1200, 1/5000: 2000–3000)
DEM = 100.0                            # m: vùng đệm quanh khung khi lấy đoạn ranh (thửa vắt qua mép tờ vẫn khép kín)
_TO_SO = re.compile(r'^\s*(?:tờ|to)\s*(?:số|so)\s*:?\s*(\d{1,4})\s*$', re.I)


def _chu_nhat(pts):
    """Đa giác 4–5 đỉnh gần vuông/chữ nhật, cạnh trong khoảng khung → (xmin, ymin, xmax, ymax) hoặc None."""
    if len(pts) not in (4, 5):
        return None
    if len(pts) == 5 and hinh_hoc._khoa(pts[0], 0.01) != hinh_hoc._khoa(pts[-1], 0.01):
        return None
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    w, h = max(xs) - min(xs), max(ys) - min(ys)
    if not (CANH_MIN <= w <= CANH_MAX and CANH_MIN <= h <= CANH_MAX):
        return None
    # các đỉnh phải nằm trên mép khung bao (loại hình thoi/tứ giác xiên)
    for x, y in pts:
        if min(abs(x - min(xs)), abs(x - max(xs))) > 0.5 and min(abs(y - min(ys)), abs(y - max(ys))) > 0.5:
            return None
    return (min(xs), min(ys), max(xs), max(ys))


def tim_khung_to(raw):
    """
    → [{'to': int, 'khung': (xmin, ymin, xmax, ymax), 'level': str}] (rỗng nếu file không phải bản đồ tổng).
    Khung = hình chữ nhật lớn trên level có nhiều hình như vậy nhất; khung lồng nhau (tâm trùng) lấy khung trong (nhỏ hơn).
    Số tờ = chữ "TỜ SỐ N" có x trong khoảng khung, nằm ngoài khung và cách mép trên/dưới dưới 60 m.
    """
    theo_level = defaultdict(list)
    for s in raw['doan']:
        r = _chu_nhat(s['pts'])
        if r:
            theo_level[s['level']].append(r)
    if not theo_level:
        return []
    level, hcn = max(theo_level.items(), key=lambda kv: len(kv[1]))
    if len(hcn) < 2:
        return []
    # chỉ giữ khung cỡ phổ biến nhất (±5 %): loại khung nhóm tờ 1 400 m, ô sơ đồ 360 m…
    dem = defaultdict(int)
    for r in hcn:
        dem[round((r[2] - r[0]) / 10) * 10] += 1
    canh = max(dem.items(), key=lambda kv: kv[1])[0]
    hcn = [r for r in hcn if abs((r[2] - r[0]) - canh) <= 0.05 * canh and abs((r[3] - r[1]) - canh) <= 0.05 * canh]
    # gộp khung lồng nhau (700 trong, 720 ngoài): tâm cách nhau < 15 m → giữ khung nhỏ nhất
    hcn.sort(key=lambda r: (r[2] - r[0]) * (r[3] - r[1]))
    khung = []
    for r in hcn:
        cx, cy = (r[0] + r[2]) / 2, (r[1] + r[3]) / 2
        if any(abs(cx - (k[0] + k[2]) / 2) < 15 and abs(cy - (k[1] + k[3]) / 2) < 15 for k in khung):
            continue
        khung.append(r)
    # chữ "TỜ SỐ N"
    so_tai = []
    for t in nhan.giai_ma_texts(raw['texts']):
        for ln in t['lines']:
            m = _TO_SO.match(ln)
            if m:
                so_tai.append((int(m.group(1)), t['x'], t['y']))
    # Tiêu đề thật nằm NGAY DƯỚI mép dưới khung (≈20 m); chữ "TỜ SỐ N" sát mép trên/trái/phải là số tờ tiếp biên → bỏ.
    # Ghép tham lam theo khoảng cách tăng dần: mỗi tiêu đề một khung, mỗi khung một tiêu đề, mỗi số tờ một khung
    # (chữ của sơ đồ phân mảnh / tờ tiếp biên có thể cũng nằm dưới mép một khung khác nhưng xa hơn → thua).
    cap = []
    for i, k in enumerate(khung):
        for j, (so, x, y) in enumerate(so_tai):
            d = k[1] - y
            if k[0] - 5 <= x <= k[2] + 5 and 2 <= d <= 60:
                cap.append((d, i, j, so))
    cap.sort()
    ket_qua, da_khung, da_tieu_de, da_so = [], set(), set(), set()
    for d, i, j, so in cap:
        if i in da_khung or j in da_tieu_de or so in da_so:
            continue
        da_khung.add(i)
        da_tieu_de.add(j)
        da_so.add(so)
        ket_qua.append({'to': so, 'khung': khung[i], 'level': level})
    ket_qua.sort(key=lambda d: d['to'])
    return ket_qua


def _bbox(pts):
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    return min(xs), min(ys), max(xs), max(ys)


def tach_theo_khung(raw, khung_to, dem=DEM):
    """
    → {so_to: raw_con}. Đoạn: lấy mọi đoạn có khung bao giao với khung tờ nới thêm `dem` (thửa vắt mép vẫn dựng được);
    nhãn: chỉ lấy nhãn nằm trong khung tờ (để không gán nhãn tờ bên cạnh). Thửa cuối cùng được lọc theo tâm trong khung
    bởi xuat_ban_do.xu_ly (tham số `khung_giu`).
    """
    out = {}
    for d in khung_to:
        x0, y0, x1, y1 = d['khung']
        X0, Y0, X1, Y1 = x0 - dem, y0 - dem, x1 + dem, y1 + dem
        doan = []
        for s in raw['doan']:
            if len(s['pts']) < 2:
                continue
            bx0, by0, bx1, by1 = _bbox(s['pts'])
            if bx1 >= X0 and bx0 <= X1 and by1 >= Y0 and by0 <= Y1:
                doan.append(s)
        texts = [t for t in raw['texts'] if x0 <= t['x'] <= x1 and y0 <= t['y'] <= y1]
        out[d['to']] = {'doan': doan, 'texts': texts}
    return out


def trong_khung(p, khung):
    return khung[0] <= p[0] <= khung[2] and khung[1] <= p[1] <= khung[3]


def thuoc_khung(p, khung, cac_khung):
    """
    Khung tờ 700 m đặt cách nhau 500 m nên chồng lên nhau 200 m → thửa ở vùng chồng chỉ thuộc tờ có tâm khung gần nhất
    (trong vùng chồng thửa vẫn được dựng ở cả hai tờ để không mất ranh, nhưng chỉ ghi vào một tờ).
    """
    if not trong_khung(p, khung):
        return False
    cx, cy = (khung[0] + khung[2]) / 2, (khung[1] + khung[3]) / 2
    d0 = (p[0] - cx) ** 2 + (p[1] - cy) ** 2
    for k in cac_khung:
        if k is khung or k == khung:
            continue
        kx, ky = (k[0] + k[2]) / 2, (k[1] + k[3]) / 2
        if (p[0] - kx) ** 2 + (p[1] - ky) ** 2 < d0 - 1e-6:
            return False
    return True
