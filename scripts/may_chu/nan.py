"""Chỉnh 4 góc trang (14/11/2026, học "Chỉnh bốn góc" của CamScan): người kiểm chấm 4 góc tờ giấy trên ảnh trang ở trang Tiếp nhận,
máy nắn phẳng phối cảnh về hình chữ nhật. Ảnh gốc của trang không ghi lại — góc lưu trong trang['goc'] như số độ trang['xoay'], áp lúc
xem (ảnh trang ở trang Tiếp nhận) và lúc ghép PDF (chuyen._page_image); bỏ góc ("Lấy lại ảnh gốc") là về ảnh gốc.

Góc: [[x, y] × 4], 0–1 theo ẢNH GỐC (file trang, chưa xoay), thứ tự trái trên, phải trên, phải dưới, trái dưới theo chiều ảnh gốc.
Ảnh hiện = ảnh gốc → nắn theo góc → xoay. Người chấm trên ảnh đã xoay: doi_khung(…, ve_goc=True) đổi về khung ảnh gốc (đổi toạ độ +
xếp lại thứ tự góc), nên xoay thêm sau khi nắn vẫn đúng. Chỉ dùng PIL + numpy (không cần OpenCV)."""

import io
import math

DIEN_TICH_TOI_THIEU = 0.05      # tứ giác nhỏ hơn 5 % diện tích ảnh: chấm nhầm, không phải tờ giấy
CANH_TOI_THIEU = 32             # ảnh nắn ra có cạnh dưới ngần này điểm ảnh: vùng chọn quá hẹp
CAU_THU_TU = 'Chấm 4 góc theo thứ tự trái trên, phải trên, phải dưới, trái dưới của tờ giấy'


def kiem_goc(goc):
    """→ [[x, y] × 4] đã làm tròn 4 chữ số; sai → ValueError (câu tiếng Việt): không đủ 4 điểm số, ngoài ảnh, tứ giác không lồi / sai
    thứ tự, diện tích dưới DIEN_TICH_TOI_THIEU."""
    try:
        diem = [[float(v) for v in p] for p in goc]
    except (TypeError, ValueError):
        raise ValueError('Cần đủ 4 góc, mỗi góc hai số') from None
    if len(diem) != 4 or any(len(p) != 2 or not all(math.isfinite(v) for v in p) for p in diem):
        raise ValueError('Cần đủ 4 góc, mỗi góc hai số')
    if any(v < -0.01 or v > 1.01 for p in diem for v in p):
        raise ValueError('Góc nằm ngoài ảnh — chấm lại trong ảnh')
    diem = [[round(min(max(v, 0.0), 1.0), 4) for v in p] for p in diem]
    # y hướng xuống: đi trái trên → phải trên → phải dưới → trái dưới là chiều kim đồng hồ, tích có hướng mọi đỉnh > 0
    for i in range(4):
        a, b, c = diem[i], diem[(i + 1) % 4], diem[(i + 2) % 4]
        if (b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0]) <= 0:
            raise ValueError(CAU_THU_TU)
    if dien_tich(diem) < DIEN_TICH_TOI_THIEU:
        raise ValueError('Vùng chọn quá nhỏ — chấm đúng 4 góc tờ giấy')
    return diem


def dien_tich(diem):
    """Diện tích tứ giác (công thức dây giày), theo phần của ảnh khi toạ độ 0–1."""
    return abs(sum(diem[i][0] * diem[(i + 1) % 4][1] - diem[(i + 1) % 4][0] * diem[i][1] for i in range(4))) / 2


def _xoay_diem(p, k, ve_goc):
    """Một điểm 0–1 qua phép xoay k × 90° theo chiều kim đồng hồ (ảnh gốc → ảnh hiện), hay ngược lại khi ve_goc."""
    x, y = p
    if k == 1:
        return [y, 1 - x] if ve_goc else [1 - y, x]
    if k == 2:
        return [1 - x, 1 - y]
    if k == 3:
        return [1 - y, x] if ve_goc else [y, 1 - x]
    return [x, y]


def doi_khung(goc, xoay, ve_goc=True):
    """Góc chấm trên ảnh đã xoay `xoay` độ (ve_goc=True) → góc theo ảnh gốc, hoặc ngược lại (ve_goc=False, để vẽ lại góc đã lưu lên
    ảnh đang hiện). Đổi toạ độ từng điểm và xếp lại thứ tự để góc thứ nhất luôn là trái trên của chính khung đó."""
    k = int(xoay or 0) % 360 // 90
    doi = [[round(v, 4) for v in _xoay_diem(p, k, ve_goc)] for p in goc]
    return [doi[(i + k) % 4] for i in range(4)] if ve_goc else [doi[(i - k) % 4] for i in range(4)]


def _he_so(dich, nguon):
    """8 hệ số PERSPECTIVE của PIL: điểm ảnh ra (dich) → điểm ảnh vào (nguon)."""
    import numpy as np
    a, b = [], []
    for (x, y), (u, v) in zip(dich, nguon):
        a.append([x, y, 1, 0, 0, 0, -u * x, -u * y])
        b.append(u)
        a.append([0, 0, 0, x, y, 1, -v * x, -v * y])
        b.append(v)
    return [float(h) for h in np.linalg.solve(np.array(a, float), np.array(b, float))]


def nan(im, goc):
    """Ảnh PIL → ảnh PIL đã nắn theo góc (0–1 theo chính ảnh này), cỡ theo cạnh dài nhất mỗi chiều."""
    from PIL import Image
    w, h = im.size
    p = [(x * (w - 1), y * (h - 1)) for x, y in goc]
    kc = lambda a, b: math.hypot(a[0] - b[0], a[1] - b[1])
    rong = int(round(max(kc(p[0], p[1]), kc(p[3], p[2])))) + 1        # điểm ảnh 0 … rong − 1: góc ở mép ảnh thì ra đủ cỡ ảnh
    cao = int(round(max(kc(p[0], p[3]), kc(p[1], p[2])))) + 1
    if min(rong, cao) < CANH_TOI_THIEU:
        raise ValueError('Vùng chọn quá hẹp — chấm đúng 4 góc tờ giấy')
    he = _he_so([(0, 0), (rong - 1, 0), (rong - 1, cao - 1), (0, cao - 1)], p)
    return im.transform((rong, cao), Image.Transform.PERSPECTIVE, he, Image.Resampling.BICUBIC)


def anh_trang(du_lieu, trang):
    """bytes JPEG ảnh gốc (hoặc ảnh nhỏ) của một trang → JPEG như trang hiện ra: nắn theo trang['goc'] rồi xoay trang['xoay'] (chiều kim
    đồng hồ). Không có cả hai → trả nguyên byte."""
    goc = trang.get('goc')
    xoay = int(trang.get('xoay') or 0) % 360
    if not goc and not xoay:
        return du_lieu
    from PIL import Image
    with Image.open(io.BytesIO(du_lieu)) as im:
        ra = im.convert('RGB')
        if goc:
            ra = nan(ra, goc)
        if xoay:
            ra = ra.rotate(-xoay, expand=True)
        buf = io.BytesIO()
        ra.save(buf, 'JPEG', quality=92)
    return buf.getvalue()
