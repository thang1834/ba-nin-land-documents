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

TOLERANCE = 0.002       # m: hai đầu mút cách nhau dưới mức này coi là một đỉnh
JOIN_TOLERANCE = 0.05    # m: đầu mút cách một đoạn khác dưới mức này coi là giao chữ T chưa nối → chèn đỉnh


def _lock(p, tolerance):
    return (round(p[0] / tolerance), round(p[1] / tolerance))


def area(pts):
    """Diện tích có dấu (shoelace): dương nếu đa giác ngược chiều kim đồng hồ."""
    s = 0.0
    n = len(pts)
    for i in range(n):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % n]
        s += x1 * y2 - x2 * y1
    return s / 2.0


@loi_rust.choose('tam')
def center(pts):
    """Tâm hình học (centroid) của đa giác; suy biến thì trả trung bình các đỉnh."""
    a = area(pts)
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


def bounding_box(pts):
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    return (min(xs), min(ys), max(xs), max(ys))


def point_in_polygon(p, pts):
    """Ray casting; điểm nằm đúng trên cạnh coi như trong."""
    x, y = p
    empty = False
    n = len(pts)
    for i in range(n):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % n]
        if (y1 > y) != (y2 > y):
            xg = x1 + (y - y1) * (x2 - x1) / (y2 - y1)
            if x < xg:
                empty = not empty
    return empty


def _distance_segment(p, a, b):
    """Khoảng cách từ p tới đoạn ab và tham số t (0..1) của hình chiếu."""
    ax, that = a
    bx, by = b
    dx, dy = bx - ax, by - that
    l2 = dx * dx + dy * dy
    t = 0.0 if l2 == 0 else max(0.0, min(1.0, ((p[0] - ax) * dx + (p[1] - that) * dy) / l2))
    return math.hypot(p[0] - (ax + t * dx), p[1] - (that + t * dy)), t


def join_endpoints(segment, join_tolerance=JOIN_TOLERANCE, tolerance=TOLERANCE):
    """
    Đầu mút của một đường nằm trên (hoặc cách dưới dung_sai_noi) một đoạn của đường khác mà không có đỉnh ở đó (giao
    kiểu chữ T chưa nối) → chèn đỉnh vào đoạn đó. Trả về danh sách đường mới (không sửa đầu vào).
    """
    endpoint = []
    for path in segment:
        if len(path) >= 2:
            endpoint.append(tuple(path[0]))
            endpoint.append(tuple(path[-1]))
    # Lưới ô O_LUOI: mỗi đoạn chỉ xét đầu mút trong các ô phủ khung bao của nó (04/11/2026 — trước so mọi đầu mút với mọi đoạn,
    # tờ 15 000 đoạn mất ~15 s mỗi lượt dựng; kết quả không đổi: đầu mút ngoài khung bao đã bị bỏ qua ngay ở phép thử dưới).
    first_cell = defaultdict(list)
    for p in endpoint:
        first_cell[(math.floor(p[0] / GRID_CELL), math.floor(p[1] / GRID_CELL))].append(p)
    result = []
    for path in segment:
        new_name = [tuple(path[0])] if path else []
        for i in range(len(path) - 1):
            a, b = tuple(path[i]), tuple(path[i + 1])
            x0, x1 = sorted((a[0], b[0]))
            y0, y1 = sorted((a[1], b[1]))
            chen = []
            assign = [p for k in cells_for(a, b, GRID_CELL, join_tolerance) for p in first_cell.get(k, ())]
            for p in assign:
                if p[0] < x0 - join_tolerance or p[0] > x1 + join_tolerance or p[1] < y0 - join_tolerance or p[1] > y1 + join_tolerance:
                    continue
                kp = _lock(p, tolerance)
                if kp == _lock(a, tolerance) or kp == _lock(b, tolerance):
                    continue
                d, t = _distance_segment(p, a, b)
                if d <= join_tolerance and 0.0 < t < 1.0:
                    chen.append((t, p))
            for t, p in sorted(chen):
                if _lock(p, tolerance) != _lock(new_name[-1], tolerance):
                    new_name.append(p)
            if _lock(b, tolerance) != _lock(new_name[-1], tolerance):
                new_name.append(b)
        result.append(new_name)
    return result


GRID_CELL = 25.0          # m: cạnh ô lưới khi tìm cặp đoạn cắt nhau (chỉ so đoạn chung ô)
MAX_CELLS = 10_000      # ô: khung bao của cạnh phủ quá số ô này thì chỉ lấy các ô dọc theo cạnh (cạnh thường phủ ≤ 40 ô)


def cells_for(a, b, o=GRID_CELL, margin=0.0):
    """Các ô lưới cạnh o mà cạnh ab (nới thêm le mét) có thể chạm: mọi ô trong khung bao — trừ khi khung bao phủ quá O_TOI_DA ô
    (25/11/2026, Minh Đức tờ 28 / 38 / 53 / 73 / 75: một nét lạc nối về gốc tọa độ (0, 0) phủ 1,5 tỷ ô, mỗi tiến trình dựng thửa ăn
    8–28 GB và treo cả máy): khi đó lấy ô của các điểm cách nhau o/2 dọc cạnh cùng 8 ô quanh mỗi điểm — mọi điểm của cạnh (và mọi điểm
    cách cạnh ≤ o/4) đều nằm trong số ô đó."""
    x0, x1 = sorted((a[0], b[0]))
    y0, y1 = sorted((a[1], b[1]))
    gx0, gx1 = math.floor((x0 - margin) / o), math.floor((x1 + margin) / o)
    gy0, gy1 = math.floor((y0 - margin) / o), math.floor((y1 + margin) / o)
    if (gx1 - gx0 + 1) * (gy1 - gy0 + 1) <= MAX_CELLS:
        return [(gx, gy) for gx in range(gx0, gx1 + 1) for gy in range(gy0, gy1 + 1)]
    n = math.ceil(math.hypot(b[0] - a[0], b[1] - a[1]) / (o / 2))
    output = {}
    for i in range(n + 1):
        gx = math.floor((a[0] + (b[0] - a[0]) * i / n) / o)
        gy = math.floor((a[1] + (b[1] - a[1]) * i / n) / o)
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                output[(gx + dx, gy + dy)] = None
    return list(output)


def split_intersections(segment, tolerance=TOLERANCE, o=GRID_CELL):
    """
    Hai đoạn (của hai đường, hay hai đoạn không liền nhau của một đường) cắt chéo nhau mà không có đỉnh chung → chèn điểm giao
    vào cả hai. Ranh thửa thường vẽ trên nhiều level: bờ mương / mép đường (đường cong hàng chục đỉnh) cắt ngang ranh thửa mà không
    có đỉnh ở chỗ cắt — đồ thị phẳng không khép được mặt, thửa bị gộp hoặc mất (04/11/2026, Cẩm Lý tờ 13: Level 10 + Level 25 có
    229 chỗ cắt chéo không đỉnh, thiếu 13/36 thửa). Đoạn thừa vẽ lố qua ranh sau khi tách thành cạnh cụt, bị tỉa như cũ.
    Trả về danh sách đường mới (không sửa đầu vào).
    """
    ds = [[tuple(p) for p in path] for path in segment]
    side = [(i, j) for i, path in enumerate(ds) for j in range(len(path) - 1) if path[j] != path[j + 1]]
    o_cua = defaultdict(list)
    for c, (i, j) in enumerate(side):
        for k in cells_for(ds[i][j], ds[i][j + 1], o):
            o_cua[k].append(c)
    chen = defaultdict(list)          # (đường, đoạn) → [(t, điểm)]
    reviewed = set()
    for all in o_cua.values():
        for x in range(len(all)):
            c1 = all[x]
            i1, j1 = side[c1]
            a, b = ds[i1][j1], ds[i1][j1 + 1]
            for y in range(x + 1, len(all)):
                c2 = all[y]
                i2, j2 = side[c2]
                if i1 == i2 and abs(j1 - j2) <= 1:
                    continue                                  # hai đoạn liền nhau của cùng đường
                cap = (c1, c2) if c1 < c2 else (c2, c1)
                if cap in reviewed:
                    continue
                reviewed.add(cap)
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
                k = _lock(p, tolerance)
                if k in (_lock(a, tolerance), _lock(b, tolerance), _lock(c, tolerance), _lock(d, tolerance)):
                    continue                                  # đã có đỉnh ở đó
                chen[(i1, j1)].append((t, p))
                chen[(i2, j2)].append((u, p))
    if not chen:
        return ds
    result = []
    for i, path in enumerate(ds):
        new_name = path[:1]
        for j in range(len(path) - 1):
            for _, p in sorted(chen.get((i, j), ())):
                new_name.append(p)
            new_name.append(path[j + 1])
        result.append(new_name)
    return result


@loi_rust.choose('dung_da_giac')
def build_polygons(segment, tolerance=TOLERANCE, join_tolerance=JOIN_TOLERANCE, split_cut=False):
    """
    doan: danh sách đường gấp khúc [[(x, y), ...], ...] (đoạn thẳng, linestring, hoặc shape đã khép kín).
    → (danh sách đa giác [[(x, y), ...]], thống kê {'dinh', 'canh', 'canh_cut'}).

    Thuật toán mặt của đồ thị phẳng: tại mỗi đỉnh sắp cạnh theo góc; đi theo cạnh có hướng, ở đỉnh tới luôn rẽ
    trái nhất (cạnh kế tiếp cạnh ngược chiều theo thứ tự ngược kim đồng hồ) → mỗi vòng là một mặt. Mặt có diện tích
    dương là thửa; mặt ngoài cùng của mỗi cụm có diện tích âm nên tự bị loại. Cạnh cụt (đầu mút bậc 1) được tỉa trước.
    tach_cat: tách đường tại chỗ cắt chéo không có đỉnh chung (tach_giao_cat) — xuat_ban_do dựng thửa luôn bật (05/11/2026: dựng từ
    mọi level, ranh mương Level 31 cắt ranh Level 10 không có đỉnh chung).
    """
    point = {}        # khóa → (x, y) đại diện
    plan = defaultdict(set)
    segment = join_endpoints(segment, join_tolerance, tolerance)
    if split_cut:
        segment = split_intersections(segment, tolerance)
    for path in segment:
        before = None
        for p in path:
            k = _lock(p, tolerance)
            if k not in point:
                point[k] = (float(p[0]), float(p[1]))
            if before is not None and before != k:
                plan[before].add(k)
                plan[k].add(before)
            before = k
    # tỉa cạnh cụt lặp cho đến khi hết đỉnh bậc 1
    cropped_side = 0
    cut = [k for k, v in plan.items() if len(v) == 1]
    while cut:
        k = cut.pop()
        if len(plan[k]) != 1:
            continue
        (h,) = plan[k]
        plan[h].discard(k)
        plan[k].clear()
        cropped_side += 1
        if len(plan[h]) == 1:
            cut.append(h)
    corner = {}
    for k, row in plan.items():
        x0, y0 = point[k]
        corner[k] = sorted(row, key=lambda h: math.atan2(point[h][1] - y0, point[h][0] - x0))
    visited = set()
    polygon = []
    for u in list(corner):
        for v in corner[u]:
            if (u, v) in visited:
                continue
            vong = []
            a, b = u, v
            while (a, b) not in visited:
                visited.add((a, b))
                vong.append(point[a])
                row = corner[b]
                i = row.index(a)
                c = row[(i - 1) % len(row)]   # rẽ trái nhất: cạnh liền trước cạnh ngược (b→a) trong thứ tự ngược kim đồng hồ
                a, b = b, c
            if len(vong) >= 3 and area(vong) > 1e-6:
                polygon.append(vong)
    side_count = sum(len(v) for v in plan.values()) // 2
    return polygon, {'dinh': sum(1 for v in plan.values() if v), 'canh': side_count, 'canh_cut': cropped_side}
