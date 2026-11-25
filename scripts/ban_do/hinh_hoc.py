"""
Hình học thuần Python cho bản đồ thửa: dựng đa giác (mặt) từ mạng đoạn thẳng ranh giới, điểm trong đa giác,
diện tích, tâm, khung bao. Không phụ thuộc thư viện ngoài.

Ranh thửa trong DGN gCadas/Famis là các đoạn thẳng rời (level ranh, thường "Level 10"), không phải đa giác khép kín;
thửa = mặt (face) của đồ thị phẳng tạo bởi các đoạn đó. Đầu mút các đoạn đã nối khít (gCadas yêu cầu sửa lỗi
topology trước khi tạo thửa) nên chỉ cần gom điểm theo dung sai, không tính giao cắt giữa các đoạn.
"""

import math
from collections import defaultdict

import loi_rust

DUNG_SAI = 0.002       # m: hai đầu mút cách nhau dưới mức này coi là một đỉnh
DUNG_SAI_NOI = 0.05    # m: đầu mút cách một đoạn khác dưới mức này coi là giao chữ T chưa nối → chèn đỉnh


def _khoa(p, dung_sai):
    return (round(p[0] / dung_sai), round(p[1] / dung_sai))


def dien_tich(pts):
    """Diện tích có dấu (shoelace): dương nếu đa giác ngược chiều kim đồng hồ."""
    s = 0.0
    n = len(pts)
    for i in range(n):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % n]
        s += x1 * y2 - x2 * y1
    return s / 2.0


@loi_rust.chon('tam')
def tam(pts):
    """Tâm hình học (centroid) của đa giác; suy biến thì trả trung bình các đỉnh."""
    a = dien_tich(pts)
    if abs(a) < 1e-9:
        return (sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts))
    cx = cy = 0.0
    n = len(pts)
    for i in range(n):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % n]
        f = x1 * y2 - x2 * y1
        cx += (x1 + x2) * f
        cy += (y1 + y2) * f
    return (cx / (6 * a), cy / (6 * a))


def khung_bao(pts):
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    return (min(xs), min(ys), max(xs), max(ys))


def diem_trong_da_giac(p, pts):
    """Ray casting; điểm nằm đúng trên cạnh coi như trong."""
    x, y = p
    trong = False
    n = len(pts)
    for i in range(n):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % n]
        if (y1 > y) != (y2 > y):
            xg = x1 + (y - y1) * (x2 - x1) / (y2 - y1)
            if x < xg:
                trong = not trong
    return trong


def _khoang_cach_doan(p, a, b):
    """Khoảng cách từ p tới đoạn ab và tham số t (0..1) của hình chiếu."""
    ax, ay = a
    bx, by = b
    dx, dy = bx - ax, by - ay
    l2 = dx * dx + dy * dy
    t = 0.0 if l2 == 0 else max(0.0, min(1.0, ((p[0] - ax) * dx + (p[1] - ay) * dy) / l2))
    return math.hypot(p[0] - (ax + t * dx), p[1] - (ay + t * dy)), t


def noi_dau_mut(doan, dung_sai_noi=DUNG_SAI_NOI, dung_sai=DUNG_SAI):
    """
    Đầu mút của một đường nằm trên (hoặc cách dưới dung_sai_noi) một đoạn của đường khác mà không có đỉnh ở đó (giao
    kiểu chữ T chưa nối) → chèn đỉnh vào đoạn đó. Trả về danh sách đường mới (không sửa đầu vào).
    """
    dau_mut = []
    for duong in doan:
        if len(duong) >= 2:
            dau_mut.append(tuple(duong[0]))
            dau_mut.append(tuple(duong[-1]))
    dinh = {_khoa(p, dung_sai) for duong in doan for p in duong}
    # Lưới ô O_LUOI: mỗi đoạn chỉ xét đầu mút trong các ô phủ khung bao của nó (04/11/2026 — trước so mọi đầu mút với mọi đoạn,
    # tờ 15 000 đoạn mất ~15 s mỗi lượt dựng; kết quả không đổi: đầu mút ngoài khung bao đã bị bỏ qua ngay ở phép thử dưới).
    o_dau = defaultdict(list)
    for p in dau_mut:
        o_dau[(math.floor(p[0] / O_LUOI), math.floor(p[1] / O_LUOI))].append(p)
    ket_qua = []
    for duong in doan:
        moi = [tuple(duong[0])] if duong else []
        for i in range(len(duong) - 1):
            a, b = tuple(duong[i]), tuple(duong[i + 1])
            x0, x1 = sorted((a[0], b[0]))
            y0, y1 = sorted((a[1], b[1]))
            chen = []
            gan = [p for k in cac_o(a, b, O_LUOI, dung_sai_noi) for p in o_dau.get(k, ())]
            for p in gan:
                if p[0] < x0 - dung_sai_noi or p[0] > x1 + dung_sai_noi or p[1] < y0 - dung_sai_noi or p[1] > y1 + dung_sai_noi:
                    continue
                kp = _khoa(p, dung_sai)
                if kp == _khoa(a, dung_sai) or kp == _khoa(b, dung_sai):
                    continue
                d, t = _khoang_cach_doan(p, a, b)
                if d <= dung_sai_noi and 0.0 < t < 1.0:
                    chen.append((t, p))
            for t, p in sorted(chen):
                if _khoa(p, dung_sai) != _khoa(moi[-1], dung_sai):
                    moi.append(p)
            if _khoa(b, dung_sai) != _khoa(moi[-1], dung_sai):
                moi.append(b)
        ket_qua.append(moi)
    return ket_qua


O_LUOI = 25.0          # m: cạnh ô lưới khi tìm cặp đoạn cắt nhau (chỉ so đoạn chung ô)
O_TOI_DA = 10_000      # ô: khung bao của cạnh phủ quá số ô này thì chỉ lấy các ô dọc theo cạnh (cạnh thường phủ ≤ 40 ô)


def cac_o(a, b, o=O_LUOI, le=0.0):
    """Các ô lưới cạnh o mà cạnh ab (nới thêm le mét) có thể chạm: mọi ô trong khung bao — trừ khi khung bao phủ quá O_TOI_DA ô
    (25/11/2026, Minh Đức tờ 28 / 38 / 53 / 73 / 75: một nét lạc nối về gốc tọa độ (0, 0) phủ 1,5 tỷ ô, mỗi tiến trình dựng thửa ăn
    8–28 GB và treo cả máy): khi đó lấy ô của các điểm cách nhau o/2 dọc cạnh cùng 8 ô quanh mỗi điểm — mọi điểm của cạnh (và mọi điểm
    cách cạnh ≤ o/4) đều nằm trong số ô đó."""
    x0, x1 = sorted((a[0], b[0]))
    y0, y1 = sorted((a[1], b[1]))
    gx0, gx1 = math.floor((x0 - le) / o), math.floor((x1 + le) / o)
    gy0, gy1 = math.floor((y0 - le) / o), math.floor((y1 + le) / o)
    if (gx1 - gx0 + 1) * (gy1 - gy0 + 1) <= O_TOI_DA:
        return [(gx, gy) for gx in range(gx0, gx1 + 1) for gy in range(gy0, gy1 + 1)]
    n = math.ceil(math.hypot(b[0] - a[0], b[1] - a[1]) / (o / 2))
    ra = {}
    for i in range(n + 1):
        gx = math.floor((a[0] + (b[0] - a[0]) * i / n) / o)
        gy = math.floor((a[1] + (b[1] - a[1]) * i / n) / o)
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                ra[(gx + dx, gy + dy)] = None
    return list(ra)


def tach_giao_cat(doan, dung_sai=DUNG_SAI, o=O_LUOI):
    """
    Hai đoạn (của hai đường, hay hai đoạn không liền nhau của một đường) cắt chéo nhau mà không có đỉnh chung → chèn điểm giao
    vào cả hai. Ranh thửa thường vẽ trên nhiều level: bờ mương / mép đường (đường cong hàng chục đỉnh) cắt ngang ranh thửa mà không
    có đỉnh ở chỗ cắt — đồ thị phẳng không khép được mặt, thửa bị gộp hoặc mất (04/11/2026, Cẩm Lý tờ 13: Level 10 + Level 25 có
    229 chỗ cắt chéo không đỉnh, thiếu 13/36 thửa). Đoạn thừa vẽ lố qua ranh sau khi tách thành cạnh cụt, bị tỉa như cũ.
    Trả về danh sách đường mới (không sửa đầu vào).
    """
    ds = [[tuple(p) for p in duong] for duong in doan]
    canh = [(i, j) for i, duong in enumerate(ds) for j in range(len(duong) - 1) if duong[j] != duong[j + 1]]
    o_cua = defaultdict(list)
    for c, (i, j) in enumerate(canh):
        for k in cac_o(ds[i][j], ds[i][j + 1], o):
            o_cua[k].append(c)
    chen = defaultdict(list)          # (đường, đoạn) → [(t, điểm)]
    da_xet = set()
    for cac in o_cua.values():
        for x in range(len(cac)):
            c1 = cac[x]
            i1, j1 = canh[c1]
            a, b = ds[i1][j1], ds[i1][j1 + 1]
            for y in range(x + 1, len(cac)):
                c2 = cac[y]
                i2, j2 = canh[c2]
                if i1 == i2 and abs(j1 - j2) <= 1:
                    continue                                  # hai đoạn liền nhau của cùng đường
                cap = (c1, c2) if c1 < c2 else (c2, c1)
                if cap in da_xet:
                    continue
                da_xet.add(cap)
                c, d = ds[i2][j2], ds[i2][j2 + 1]
                if max(a[0], b[0]) < min(c[0], d[0]) or max(c[0], d[0]) < min(a[0], b[0]) \
                        or max(a[1], b[1]) < min(c[1], d[1]) or max(c[1], d[1]) < min(a[1], b[1]):
                    continue
                rx, ry = b[0] - a[0], b[1] - a[1]
                sx, sy = d[0] - c[0], d[1] - c[1]
                den = rx * sy - ry * sx
                if abs(den) < 1e-12:
                    continue                                  # song song / trùng phương
                t = ((c[0] - a[0]) * sy - (c[1] - a[1]) * sx) / den
                u = ((c[0] - a[0]) * ry - (c[1] - a[1]) * rx) / den
                if not (0.0 < t < 1.0 and 0.0 < u < 1.0):
                    continue
                p = (a[0] + t * rx, a[1] + t * ry)
                k = _khoa(p, dung_sai)
                if k in (_khoa(a, dung_sai), _khoa(b, dung_sai), _khoa(c, dung_sai), _khoa(d, dung_sai)):
                    continue                                  # đã có đỉnh ở đó
                chen[(i1, j1)].append((t, p))
                chen[(i2, j2)].append((u, p))
    if not chen:
        return ds
    ket_qua = []
    for i, duong in enumerate(ds):
        moi = duong[:1]
        for j in range(len(duong) - 1):
            for _, p in sorted(chen.get((i, j), ())):
                moi.append(p)
            moi.append(duong[j + 1])
        ket_qua.append(moi)
    return ket_qua


@loi_rust.chon('dung_da_giac')
def dung_da_giac(doan, dung_sai=DUNG_SAI, dung_sai_noi=DUNG_SAI_NOI, tach_cat=False):
    """
    doan: danh sách đường gấp khúc [[(x, y), ...], ...] (đoạn thẳng, linestring, hoặc shape đã khép kín).
    → (danh sách đa giác [[(x, y), ...]], thống kê {'dinh', 'canh', 'canh_cut'}).

    Thuật toán mặt của đồ thị phẳng: tại mỗi đỉnh sắp cạnh theo góc; đi theo cạnh có hướng, ở đỉnh tới luôn rẽ
    trái nhất (cạnh kế tiếp cạnh ngược chiều theo thứ tự ngược kim đồng hồ) → mỗi vòng là một mặt. Mặt có diện tích
    dương là thửa; mặt ngoài cùng của mỗi cụm có diện tích âm nên tự bị loại. Cạnh cụt (đầu mút bậc 1) được tỉa trước.
    tach_cat: tách đường tại chỗ cắt chéo không có đỉnh chung (tach_giao_cat) — xuat_ban_do dựng thửa luôn bật (05/11/2026: dựng từ
    mọi level, ranh mương Level 31 cắt ranh Level 10 không có đỉnh chung).
    """
    diem = {}        # khóa → (x, y) đại diện
    ke = defaultdict(set)
    doan = noi_dau_mut(doan, dung_sai_noi, dung_sai)
    if tach_cat:
        doan = tach_giao_cat(doan, dung_sai)
    for duong in doan:
        truoc = None
        for p in duong:
            k = _khoa(p, dung_sai)
            if k not in diem:
                diem[k] = (float(p[0]), float(p[1]))
            if truoc is not None and truoc != k:
                ke[truoc].add(k)
                ke[k].add(truoc)
            truoc = k
    # tỉa cạnh cụt lặp cho đến khi hết đỉnh bậc 1
    canh_cut = 0
    cut = [k for k, v in ke.items() if len(v) == 1]
    while cut:
        k = cut.pop()
        if len(ke[k]) != 1:
            continue
        (h,) = ke[k]
        ke[h].discard(k)
        ke[k].clear()
        canh_cut += 1
        if len(ke[h]) == 1:
            cut.append(h)
    goc = {}
    for k, hang in ke.items():
        x0, y0 = diem[k]
        goc[k] = sorted(hang, key=lambda h: math.atan2(diem[h][1] - y0, diem[h][0] - x0))
    da_tham = set()
    da_giac = []
    for u in list(goc):
        for v in goc[u]:
            if (u, v) in da_tham:
                continue
            vong = []
            a, b = u, v
            while (a, b) not in da_tham:
                da_tham.add((a, b))
                vong.append(diem[a])
                hang = goc[b]
                i = hang.index(a)
                c = hang[(i - 1) % len(hang)]   # rẽ trái nhất: cạnh liền trước cạnh ngược (b→a) trong thứ tự ngược kim đồng hồ
                a, b = b, c
            if len(vong) >= 3 and dien_tich(vong) > 1e-6:
                da_giac.append(vong)
    so_canh = sum(len(v) for v in ke.values()) // 2
    return da_giac, {'dinh': sum(1 for v in ke.values() if v), 'canh': so_canh, 'canh_cut': canh_cut}
