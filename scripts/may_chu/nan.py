"""Chỉnh 4 góc trang (14/11/2026, học "Chỉnh bốn góc" của CamScan): người kiểm chấm 4 góc tờ giấy trên ảnh trang ở trang Tiếp nhận,
máy nắn phẳng phối cảnh về hình chữ nhật. Ảnh gốc của trang không ghi lại — góc lưu trong trang['goc'] như số độ trang['xoay'], áp lúc
xem (ảnh trang ở trang Tiếp nhận) và lúc ghép PDF (chuyen._page_image); bỏ góc ("Lấy lại ảnh gốc") là về ảnh gốc.

Góc: [[x, y] × 4], 0–1 theo ẢNH GỐC (file trang, chưa xoay), thứ tự trái trên, phải trên, phải dưới, trái dưới theo chiều ảnh gốc.
Ảnh hiện = ảnh gốc → nắn theo góc → xoay. Người chấm trên ảnh đã xoay: change_frame(…, ve_goc=True) đổi về khung ảnh gốc (đổi toạ độ +
xếp lại thứ tự góc), nên xoay thêm sau khi nắn vẫn đúng. Chỉ dùng PIL + numpy (không cần OpenCV)."""

import io
import math

AREA_TO_MISSING = 0.05      # tứ giác nhỏ hơn 5 % diện tích ảnh: chấm nhầm, không phải tờ giấy
SIDE_TO_MISSING = 32             # ảnh nắn ra có cạnh dưới ngần này điểm ảnh: vùng chọn quá hẹp
SENTENCE_ORDER = 'Chấm 4 góc theo thứ tự trái trên, phải trên, phải dưới, trái dưới của tờ giấy'


def check_root(corners):
    """→ [[x, y] × 4] đã làm tròn 4 chữ số; sai → ValueError (câu tiếng Việt): không đủ 4 điểm số, ngoài ảnh, tứ giác không lồi / sai
    thứ tự, diện tích dưới AREA_TO_MISSING."""
    try:
        points = [[float(value) for value in point] for point in corners]
    except (TypeError, ValueError):
        raise ValueError('Cần đủ 4 góc, mỗi góc hai số') from None
    if len(points) != 4 or any(len(point) != 2 or not all(math.isfinite(value) for value in point) for point in points):
        raise ValueError('Cần đủ 4 góc, mỗi góc hai số')
    if any(value < -0.01 or value > 1.01 for point in points for value in point):
        raise ValueError('Góc nằm ngoài ảnh — chấm lại trong ảnh')
    points = [[round(min(max(value, 0.0), 1.0), 4) for value in point] for point in points]
    # y hướng xuống: đi trái trên → phải trên → phải dưới → trái dưới là chiều kim đồng hồ, tích có hướng mọi đỉnh > 0
    for index in range(4):
        a, b, c = points[index], points[(index + 1) % 4], points[(index + 2) % 4]
        if (b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0]) <= 0:
            raise ValueError(SENTENCE_ORDER)
    if area(points) < AREA_TO_MISSING:
        raise ValueError('Vùng chọn quá nhỏ — chấm đúng 4 góc tờ giấy')
    return points


def area(points):
    """Diện tích tứ giác (công thức dây giày), theo phần của ảnh khi toạ độ 0–1."""
    return abs(sum(points[i][0] * points[(i + 1) % 4][1] - points[(i + 1) % 4][0] * points[i][1] for i in range(4))) / 2


def _rotate_point(point, turns, to_original):
    """Một điểm 0–1 qua phép xoay turns × 90° theo chiều kim đồng hồ (ảnh gốc → ảnh hiện), hay ngược lại khi to_original."""
    x, y = point
    if turns == 1:
        return [y, 1 - x] if to_original else [1 - y, x]
    if turns == 2:
        return [1 - x, 1 - y]
    if turns == 3:
        return [1 - y, x] if to_original else [y, 1 - x]
    return [x, y]


def change_frame(corners, rotation, draw_root=True):
    """Góc chấm trên ảnh đã xoay `xoay` độ (ve_goc=True) → góc theo ảnh gốc, hoặc ngược lại (ve_goc=False, để vẽ lại góc đã lưu lên
    ảnh đang hiện). Đổi toạ độ từng điểm và xếp lại thứ tự để góc thứ nhất luôn là trái trên của chính khung đó."""
    turns = int(rotation or 0) % 360 // 90
    rotated = [[round(value, 4) for value in _rotate_point(point, turns, draw_root)] for point in corners]
    return [rotated[(i + turns) % 4] for i in range(4)] if draw_root else [rotated[(i - turns) % 4] for i in range(4)]


def _coefficients(destination, source):
    """8 hệ số PERSPECTIVE của PIL: điểm ảnh ra (destination) → điểm ảnh vào (source)."""
    import numpy as np
    a, b = [], []
    for (x, y), (u, v) in zip(destination, source):
        a.append([x, y, 1, 0, 0, 0, -u * x, -u * y])
        b.append(u)
        a.append([0, 0, 0, x, y, 1, -v * x, -v * y])
        b.append(v)
    return [float(coefficient) for coefficient in np.linalg.solve(np.array(a, float), np.array(b, float))]


def straighten(image, corners):
    """Ảnh PIL → ảnh PIL đã nắn theo góc (0–1 theo chính ảnh này), cỡ theo cạnh dài nhất mỗi chiều."""
    from PIL import Image
    width, height = image.size
    points = [(x * (width - 1), y * (height - 1)) for x, y in corners]
    distance = lambda a, b: math.hypot(a[0] - b[0], a[1] - b[1])
    output_width = int(round(max(distance(points[0], points[1]), distance(points[3], points[2])))) + 1        # điểm ảnh 0 … output_width − 1: góc ở mép ảnh thì ra đủ cỡ ảnh
    output_height = int(round(max(distance(points[0], points[3]), distance(points[1], points[2])))) + 1
    if min(output_width, output_height) < SIDE_TO_MISSING:
        raise ValueError('Vùng chọn quá hẹp — chấm đúng 4 góc tờ giấy')
    coefficients = _coefficients([(0, 0), (output_width - 1, 0), (output_width - 1, output_height - 1), (0, output_height - 1)], points)
    return image.transform((output_width, output_height), Image.Transform.PERSPECTIVE, coefficients, Image.Resampling.BICUBIC)


def image_page(data, page):
    """bytes JPEG ảnh gốc (hoặc ảnh nhỏ) của một trang → JPEG như trang hiện ra: nắn theo trang['goc'] rồi xoay trang['xoay'] (chiều kim
    đồng hồ). Không có cả hai → trả nguyên byte."""
    corners = page.get('goc')
    rotation = int(page.get('xoay') or 0) % 360
    if not corners and not rotation:
        return data
    from PIL import Image
    with Image.open(io.BytesIO(data)) as image:
        output = image.convert('RGB')
        if corners:
            output = straighten(output, corners)
        if rotation:
            output = output.rotate(-rotation, expand=True)
        buffer = io.BytesIO()
        output.save(buffer, 'JPEG', quality=92)
    return buffer.getvalue()
