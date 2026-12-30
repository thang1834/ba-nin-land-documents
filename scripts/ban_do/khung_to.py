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

MIN_SIDE_M, MAX_SIDE_M = 300.0, 3000.0  # m: cạnh khung tờ hợp lệ (1/1000: 500–600, 1/2000: 700–1200, 1/5000: 2000–3000)
PADDING_M = 100.0                       # m: vùng đệm quanh khung khi lấy đoạn ranh (thửa vắt qua mép tờ vẫn khép kín)
_SHEET_TITLE_RE = re.compile(r'^\s*(?:tờ|to)\s*(?:số|so)\s*:?\s*(\d{1,4})\s*$', re.I)


def _rectangle_bounds(points):
    """Đa giác 4–5 đỉnh gần vuông/chữ nhật, cạnh trong khoảng khung → (xmin, ymin, xmax, ymax) hoặc None."""
    if len(points) not in (4, 5):
        return None
    if len(points) == 5 and hinh_hoc._khoa(points[0], 0.01) != hinh_hoc._khoa(points[-1], 0.01):
        return None
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    w, h = max(xs) - min(xs), max(ys) - min(ys)
    if not (MIN_SIDE_M <= w <= MAX_SIDE_M and MIN_SIDE_M <= h <= MAX_SIDE_M):
        return None
    # các đỉnh phải nằm trên mép khung bao (loại hình thoi/tứ giác xiên)
    for x, y in points:
        if min(abs(x - min(xs)), abs(x - max(xs))) > 0.5 and min(abs(y - min(ys)), abs(y - max(ys))) > 0.5:
            return None
    return (min(xs), min(ys), max(xs), max(ys))


def find_sheet_frames(raw):
    """
    → [{'to': int, 'khung': (xmin, ymin, xmax, ymax), 'level': str}] (rỗng nếu file không phải bản đồ tổng).
    Khung = hình chữ nhật lớn trên level có nhiều hình như vậy nhất; khung lồng nhau (tâm trùng) lấy khung trong (nhỏ hơn).
    Số tờ = chữ "TỜ SỐ N" có x trong khoảng khung, nằm ngoài khung và cách mép trên/dưới dưới 60 m.
    """
    frames_by_level = defaultdict(list)
    for segment in raw['doan']:
        bounds = _rectangle_bounds(segment['pts'])
        if bounds:
            frames_by_level[segment['level']].append(bounds)
    if not frames_by_level:
        return []
    level, rectangles = max(frames_by_level.items(), key=lambda kv: len(kv[1]))
    if len(rectangles) < 2:
        return []
    # chỉ giữ khung cỡ phổ biến nhất (±5 %): loại khung nhóm tờ 1 400 m, ô sơ đồ 360 m…
    size_counts = defaultdict(int)
    for bounds in rectangles:
        size_counts[round((bounds[2] - bounds[0]) / 10) * 10] += 1
    common_side = max(size_counts.items(), key=lambda kv: kv[1])[0]
    rectangles = [bounds for bounds in rectangles
                  if abs((bounds[2] - bounds[0]) - common_side) <= 0.05 * common_side
                  and abs((bounds[3] - bounds[1]) - common_side) <= 0.05 * common_side]
    # gộp khung lồng nhau (700 trong, 720 ngoài): tâm cách nhau < 15 m → giữ khung nhỏ nhất
    rectangles.sort(key=lambda bounds: (bounds[2] - bounds[0]) * (bounds[3] - bounds[1]))
    frames = []
    for bounds in rectangles:
        cx, cy = (bounds[0] + bounds[2]) / 2, (bounds[1] + bounds[3]) / 2
        if any(abs(cx - (frame[0] + frame[2]) / 2) < 15 and abs(cy - (frame[1] + frame[3]) / 2) < 15
               for frame in frames):
            continue
        frames.append(bounds)
    # chữ "TỜ SỐ N"
    sheet_titles = []
    for text in nhan.giai_ma_texts(raw['texts']):
        for line in text['lines']:
            match = _SHEET_TITLE_RE.match(line)
            if match:
                sheet_titles.append((int(match.group(1)), text['x'], text['y']))
    # Tiêu đề thật nằm NGAY DƯỚI mép dưới khung (≈20 m); chữ "TỜ SỐ N" sát mép trên/trái/phải là số tờ tiếp biên → bỏ.
    # Ghép tham lam theo khoảng cách tăng dần: mỗi tiêu đề một khung, mỗi khung một tiêu đề, mỗi số tờ một khung
    # (chữ của sơ đồ phân mảnh / tờ tiếp biên có thể cũng nằm dưới mép một khung khác nhưng xa hơn → thua).
    candidates = []
    for frame_index, frame in enumerate(frames):
        for title_index, (sheet_number, x, y) in enumerate(sheet_titles):
            distance = frame[1] - y
            if frame[0] - 5 <= x <= frame[2] + 5 and 2 <= distance <= 60:
                candidates.append((distance, frame_index, title_index, sheet_number))
    candidates.sort()
    result, used_frames, used_titles, used_sheet_numbers = [], set(), set(), set()
    for distance, frame_index, title_index, sheet_number in candidates:
        if frame_index in used_frames or title_index in used_titles or sheet_number in used_sheet_numbers:
            continue
        used_frames.add(frame_index)
        used_titles.add(title_index)
        used_sheet_numbers.add(sheet_number)
        result.append({'to': sheet_number, 'khung': frames[frame_index], 'level': level})
    result.sort(key=lambda item: item['to'])
    return result


def _bbox(points):
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    return min(xs), min(ys), max(xs), max(ys)


def split_by_frame(raw, sheet_frames, padding=PADDING_M):
    """
    → {sheet_number: raw_subset}. Đoạn: lấy mọi đoạn có khung bao giao với khung tờ nới thêm `padding` (thửa vắt mép vẫn dựng được);
    nhãn: chỉ lấy nhãn nằm trong khung tờ (để không gán nhãn tờ bên cạnh). Thửa cuối cùng được lọc theo tâm trong khung
    bởi xuat_ban_do.xu_ly (tham số `khung_giu`).
    """
    result = {}
    for sheet in sheet_frames:
        x0, y0, x1, y1 = sheet['khung']
        padded_x0, padded_y0, padded_x1, padded_y1 = x0 - padding, y0 - padding, x1 + padding, y1 + padding
        segments = []
        for segment in raw['doan']:
            if len(segment['pts']) < 2:
                continue
            bx0, by0, bx1, by1 = _bbox(segment['pts'])
            if bx1 >= padded_x0 and bx0 <= padded_x1 and by1 >= padded_y0 and by0 <= padded_y1:
                segments.append(segment)
        texts = [text for text in raw['texts'] if x0 <= text['x'] <= x1 and y0 <= text['y'] <= y1]
        result[sheet['to']] = {'doan': segments, 'texts': texts}
    return result


def point_in_frame(point, frame):
    return frame[0] <= point[0] <= frame[2] and frame[1] <= point[1] <= frame[3]


def belongs_to_frame(point, frame, all_frames):
    """
    Khung tờ 700 m đặt cách nhau 500 m nên chồng lên nhau 200 m → thửa ở vùng chồng chỉ thuộc tờ có tâm khung gần nhất
    (trong vùng chồng thửa vẫn được dựng ở cả hai tờ để không mất ranh, nhưng chỉ ghi vào một tờ).
    """
    if not point_in_frame(point, frame):
        return False
    cx, cy = (frame[0] + frame[2]) / 2, (frame[1] + frame[3]) / 2
    own_distance_sq = (point[0] - cx) ** 2 + (point[1] - cy) ** 2
    for other in all_frames:
        if other is frame or other == frame:
            continue
        other_cx, other_cy = (other[0] + other[2]) / 2, (other[1] + other[3]) / 2
        if (point[0] - other_cx) ** 2 + (point[1] - other_cy) ** 2 < own_distance_sq - 1e-6:
            return False
    return True
