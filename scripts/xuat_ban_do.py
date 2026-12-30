"""
Xuất thửa đất từ bản đồ địa chính DGN (MicroStation V8) ra JSON cho trang Bản đồ.

Cách làm: MicroStation V8i chạy ngầm (COM; giai đoạn 1 mở --phien-ms phiên song song, mặc định 3, mỗi phiên một tiến trình con) đọc đoạn ranh giới + nhãn chữ → dựng đa giác thửa từ mạng ranh (level
ranh chuẩn 10 / 23 / 31 / 32, level khác chỉ thêm khi dựng thêm thửa khớp diện tích nhãn; tờ không theo phân lớp chuẩn thì mọi level có
nét trừ ký hiệu / đồng mức / cạnh khung, bảng / level cắt ngang thửa; giữ cả thửa không nhãn; hoặc --level) → ghép nhãn trong từng đa giác thành số thửa / loại đất / diện tích /
chủ / địa chỉ (chữ TCVN3 chuyển sang Unicode) → chuyển VN-2000 sang WGS84 → ghi data/<địa bàn>/ban_do/<bộ>/<tờ>.json.

Dùng (<bộ> = bộ bản đồ, thư mục con trong dau_vao/ban_do/ và ban_do/ của địa bàn, ví dụ cam_ly; bỏ --bo = bộ chính
trong bo_ban_do.json — tờ ghi vào bộ theo --bo, không theo thư mục của file --dgn):
  python -X utf8 scripts/xuat_ban_do.py --dgn "data/<địa bàn>/dau_vao/ban_do/<bộ>/DC81.dgn" [--bo <bộ>] [--to 81] [--level "Level 10"]
  python -X utf8 scripts/xuat_ban_do.py [--bo <bộ>]     # mọi .dgn trong data/<địa bàn>/dau_vao/ban_do/<bộ>/
Số tờ mặc định = số đầu tiên trong tên file (DC81.dgn → 81, dc85-4.dgn → 85); tên dạng "dc85-4" có hai số → ghi cả hai
vào JSON (to_ung_vien) để trang Bản đồ cho chọn lại. JSON tờ ghi sha256 của .dgn lúc đọc (sha_nguon): trang Bản đồ so nội dung
để báo "Cần đọc lại", không so giờ sửa (chép / kéo dữ liệu về máy đổi giờ sửa mà không đổi file).
Tờ và raw ghi qua file .tmp rồi đổi tên: bị Hủy giữa chừng không để lại file cụt.
"""

import argparse
import hashlib
import json
import math
import os
import queue
import re
import sys
import time
import unicodedata
from collections import defaultdict
from datetime import datetime

from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config  # noqa: E402
from ban_do import doc_dgn, ghep, hinh_hoc, khung_to, nhan, toa_do  # noqa: E402


def sheet_number_from_name(name):
    """'DC81.dgn' → [81]; 'dc85-4.dgn' → [85, 4]; 'DC69 bich dong 1000 (1).dgn' → [69, 1000, 1]."""
    return [int(x) for x in re.findall(r'\d+', Path(name).stem)]


def _write_json(path, obj):
    """Ghi qua <tên>.<pid>.tmp rồi đổi tên. Tên tạm theo tiến trình: lượt đọc ngầm và Đọc lại trên
    trang cùng ghi một tờ thì mỗi bên đổi tên file tạm của mình — trước 29/10/2026 tên chung, bên sau FileNotFoundError, cả lượt chết."""
    tmp = Path(f'{path}.{os.getpid()}.tmp')
    tmp.write_text(json.dumps(obj, ensure_ascii=False), encoding='utf-8')
    os.replace(tmp, path)


def is_grid_segment(pts, step=100.0, tolerance=0.001):
    """Đoạn lưới km (thẳng đứng/ngang, tọa độ tròn 100 m) — không phải ranh thửa, nếu để sẽ cắt thửa thành mảnh."""
    if len(pts) != 2:
        return False
    (x1, y1), (x2, y2) = pts
    def is_round(v):
        return abs(v / step - round(v / step)) * step < tolerance
    return (abs(x1 - x2) < tolerance and is_round(x1)) or (abs(y1 - y2) < tolerance and is_round(y1))


SYMBOL_MAX_LENGTH = 2.0                     # m: nét ngắn hơn từng này là nét ký hiệu (lúa, cây, hình thoi quanh nhãn, gạch rào)
SYMBOL_RATIO = 0.8                   # level có từng này phần nét ngắn (≥ 5 nét) là level ký hiệu, không phải ranh
CONTOUR_LEVELS = ('25', '26')         # số level đường đồng mức (cái / con) trong bộ Cẩm Lý, nhãn độ cao ở Level 27
CONTOUR_MIN_MEDIAN_VERTICES = 10                    # đường đồng mức: trung vị số đỉnh mỗi nét ≥ từng này (ranh / mép đường cùng số level: 2–5 đỉnh)


def has_origin_vertex(pts):
    """Nét có đỉnh ở gốc tọa độ (0, 0) — nét lạc (bắt dính nhầm gốc / phần tử thiếu tọa độ khi xuất DXF), không phải ranh: tọa độ VN-2000
    ở Việt Nam không bao giờ gần (0, 0). Để lại thì nó cắt chéo thửa trên đường về gốc và khung bao của nó phủ hàng tỷ ô lưới
    (25/11/2026, Minh Đức tờ 28 / 38 / 53 / 73 / 75)."""
    return any(abs(p[0]) < 1 and abs(p[1]) < 1 for p in pts)


def level_number(name):
    """'Level 25' / '25' → '25'; tên level không phải số (_0, KHUNGTEN…) → None."""
    m = re.fullmatch(r'\s*(?:level\s*)?(\d+)\s*', name or '', re.I)
    return m.group(1) if m else None


def non_boundary_levels(segment):
    """Level nào của tờ không phải ranh thửa → {level: lý do}. Mọi level còn lại đều dùng làm ranh (05/11/2026: giữ nguyên hình
    vẽ — thửa không nhãn là thửa chưa quy chủ, không phải rác; trước đó chọn tham lam vài level theo số thửa có nhãn, bỏ sót ranh vẽ ở
    level khác như Level 58 tờ 1 Cẩm Lý). Hai loại bỏ đi, vì đưa vào sẽ cắt thửa thật thành mảnh:
    - ký hiệu: ≥ SYMBOL_RATIO nét ngắn hơn SYMBOL_MAX_LENGTH m (ký hiệu loại đất Level 11, gạch Level 4, hình thoi quanh nhãn);
    - đồng mức: số level trong CONTOUR_LEVELS và nét nhiều đỉnh (tờ 1 Cẩm Lý: 195 đường đồng mức Level 25/26 cắt 3 thửa rừng).
    Lưới km và khung tờ đã bỏ trước theo hình (is_grid_segment, khung_to._rectangle_bounds); khung, lưới, bảng vẽ rời bỏ ở frame_segments."""
    group = defaultdict(list)
    for s in segment:
        group[s['level']].append(s['pts'])
    kind = {}
    for lv, items in group.items():
        length = [sum(math.dist(a, b) for a, b in zip(p, p[1:])) for p in items]
        if len(items) >= 5 and sum(d < SYMBOL_MAX_LENGTH for d in length) >= SYMBOL_RATIO * len(items):
            kind[lv] = 'ký hiệu'
        elif level_number(lv) in CONTOUR_LEVELS and sorted(len(p) for p in items)[len(items) // 2] >= CONTOUR_MIN_MEDIAN_VERTICES:
            kind[lv] = 'đồng mức'
    return kind


FRAGMENT_MAX_AREA = 1.0                          # m²: đa giác không nhãn nhỏ hơn từng này là mảnh vụn giữa hai nét gần trùng — bỏ
CUT_LEVEL_MIN_GAIN = 3                        # bỏ một level mà thêm từng này thửa khớp diện tích nhãn → level cắt ngang thửa, không phải ranh
AREA_MATCH_TOLERANCE = 0.02                        # thửa "khớp diện tích nhãn": lệch ≤ 2 % (thửa dựng đúng: 98 % lệch < 0,5 %)
STANDARD_BOUNDARY_LEVELS = ('10', '23', '31', '32')   # phân lớp bản đồ địa chính: ranh thửa, mép đường giao thông, mép nước, kênh mương
STANDARD_RATIO = 0.5                     # level chuẩn dựng được ≥ từng này phần số thửa khớp của mọi level → tờ theo phân lớp chuẩn
MAX_BBOX_SIDE = 5000.0            # m: cạnh khung bao (rộng hoặc cao) tối đa của một level / của cả tờ — xem level_bboxes
MAX_SHEET_AREA_HA = 1000.0                 # ha: tổng diện tích thửa tối đa của một tờ — xem oversize_error


def level_bboxes(segment):
    """Khung bao của từng level → {level: (rộng m, cao m)}. Guard chống bbox khổng lồ (14/12/2026, Nghĩa Trung tờ 12 = tờ 2 cấp
    167): file DC12-167.dgn dùng level quy hoạch giao thông HTKT_GT_* + level 0 trải 10–18 km, exporter tự chọn lấy mọi level
    làm ranh → 1.217 đa giác, 21.911,7 ha phủ cả xã; sửa tay bằng --level 5 level ranh thật ra 176 thửa, 20,6 ha. Đối chiếu
    313 tờ Việt Yên đã xuất: trừ tờ hỏng đó, tờ thật rộng nhất 2,58 km, cao nhất 1,61 km, tổng diện tích lớn nhất 88,9 ha —
    ngưỡng MAX_BBOX_SIDE = 5 km tách rõ hai nhóm mà vẫn chừa chỗ cho tờ tỉ lệ nhỏ (1:5000 khung ~2,5 km)."""
    report = {}
    for s in segment:
        for x, y in s['pts']:
            b = report.setdefault(s['level'], [x, y, x, y])
            b[0], b[1] = min(b[0], x), min(b[1], y)
            b[2], b[3] = max(b[2], x), max(b[3], y)
    return {lv: (b[2] - b[0], b[3] - b[1]) for lv, b in report.items()}


def oversize_error(parcel):
    """Hậu kiểm sau khi dựng thửa → câu lỗi nếu khung bao mọi thửa hoặc tổng diện tích khổng lồ so với một tờ địa chính, '' nếu
    bình thường. Lưới an toàn thứ hai sau guard bỏ level ở xu_ly: bắt cả trường hợp --level chỉ định tay vẫn gồm level quy
    hoạch, hoặc mọi level đều khổng lồ nên guard không bỏ được level nào. Không bỏ thửa nào — JSON vẫn ghi để xem lại, nhưng
    'loi' hiện trên trang Bản đồ / Quản trị và lượt xuất tính là lỗi, không lặng lẽ đưa tờ hỏng lên bản đồ như tờ 167."""
    if not parcel:
        return ''
    xs = [p[0] for t in parcel for p in t['vn2000']]
    ys = [p[1] for t in parcel for p in t['vn2000']]
    width, height = max(xs) - min(xs), max(ys) - min(ys)
    total_ha = sum(t['dien_tich_tinh'] for t in parcel) / 10000
    if max(width, height) <= MAX_BBOX_SIDE and total_ha <= MAX_SHEET_AREA_HA:
        return ''
    return (f'Khung bao thửa {width / 1000:.1f}×{height / 1000:.1f} km, tổng diện tích {total_ha:,.1f} ha — khổng lồ so với một tờ '
            f'địa chính (tờ 167 hỏng: 18,1×16,2 km, 21.911,7 ha do level quy hoạch HTKT_GT_* + level 0 bị lấy làm ranh): '
            f'kiểm tra level ranh, xuất lại với --level chỉ gồm level ranh thật')


def dominant_number_error(parcel):
    """Hậu kiểm sau khi dựng thửa → câu lỗi nếu một số thửa chiếm đa số tờ, '' nếu bình thường (16/12/2026 #1115:
    Bích Động tờ 100 có 183/194 đa giác cùng so_thua=19, số đúng nằm ở so_khac — tờ hỏng mà vẫn lên bản đồ lặng lẽ).
    Trùng vài thửa là chuyện thường (chỉnh lý, nhãn đặt nhờ) nên chỉ chặn khi ≥20 đa giác và ≥1/2 số đa giác có số
    cùng một số: không tờ thật nào như vậy. Như oversize_error: JSON vẫn ghi để xem lại, 'loi' hiện trên trang
    Bản đồ / Quản trị và lượt xuất tính là lỗi — đọc lại .dgn trên máy quản trị rồi đẩy lại, không sửa tay DB."""
    count = {}
    for t in parcel:
        if t['so_thua'] is not None:
            count[t['so_thua']] = count.get(t['so_thua'], 0) + 1
    if not count:
        return ''
    number, n = max(count.items(), key=lambda area: area[1])
    total = sum(count.values())
    if n < 20 or n * 2 < total:
        return ''
    return (f'{n}/{total} đa giác cùng số thửa {number} — tờ hỏng (nhãn số tờ cũ / level nhãn sai như Bích Động tờ 100: '
            f'183/194 đa giác cùng số 19): kiểm tra số tờ trong tên file và level nhãn, đọc lại .dgn rồi đẩy lại')


def _area_matches(t):
    return bool(t['dien_tich']) and abs(t['dien_tich_tinh'] - t['dien_tich']) <= max(1.0, AREA_MATCH_TOLERANCE * t['dien_tich'])


def _parcel_match(parcel):
    """Thửa khớp diện tích nhãn → {(số thửa, diện tích tính làm tròn)}: so trước / sau khi thêm một level biết thửa nào dựng thêm,
    thửa nào bị cắt mất."""
    return {(t['so_thua'], round(t['dien_tich_tinh'])) for t in parcel if t['so_thua'] is not None and _area_matches(t)}


def elevation_levels(texts):
    """Level chữ ghi độ cao (tờ có đường đồng mức) → tập level, bỏ khỏi ghép nhãn — không thì "300" thành số thửa, "429,2" thành
    diện tích (05/11/2026: tờ 1 Cẩm Lý ra thửa 300, 350 thay cho 1, 2, 3). Hai kiểu (≥ 2 nhãn mỗi level):
    - độ cao đường đồng mức: mọi nhãn là số nguyên chia hết cho 25 (Level 27: 250, 300, 350, 400);
    - điểm độ cao: mọi nhãn là số thập phân dấu phẩy một chữ số hoặc dấu chấm đánh dấu điểm (Level 28: "256,9", ".")."""
    group = defaultdict(list)
    for t in texts:
        group[t['level']].append(' '.join(t['lines']).strip())
    return {lv for lv, items in group.items() if len(items) >= 2 and (
        all(d.isdigit() and int(d) % 25 == 0 for d in items)
        or (all(d == '.' or re.fullmatch(r'\d+,\d', d) for d in items) and any(d != '.' for d in items)))}


_TOTAL_PARCEL_NUMBER = re.compile(r'tổng\s*số\s*thửa\s*:?\s*(\d+)', re.I)


def written_parcel_total(texts):
    """Số thửa ghi dưới khung tờ ("Tổng số thửa : 37") → int hoặc None — để đối chiếu số thửa đọc được."""
    for t in nhan.decode_texts(texts):
        m = _TOTAL_PARCEL_NUMBER.search(unicodedata.normalize('NFC', ' '.join(t['lines'])))
        if m:
            return int(m.group(1))
    return None


def number_deviation(parcel, total):
    """Tách độ lệch giữa số thửa dựng được và "Tổng số thửa" N ghi trên tờ (14/11/2026): số dựng = N − thiếu + số mới + không số + trùng.
    → {'thieu': [số 1…N không có thửa], 'so_moi': [số ngoài 1…N — thường cấp khi chỉnh lý], 'khong_so': int, 'trung': int (thửa dư
    do một số ở nhiều thửa)} hoặc None khi tờ không ghi N. Tờ 124 Cẩm Lý ghi 374, dựng 375: bỏ 6 số khi chỉnh lý, cấp 7 số 375–381 —
    bản đồ đúng, số ghi đã cũ. Thiếu nhiều mà ít số mới (tờ 51: thiếu 72) thường là ranh chưa khép kín."""
    if not total:
        return None
    count = defaultdict(int)
    for t in parcel:
        if t['so_thua'] is not None:
            count[t['so_thua']] += 1
    return {'thieu': [s for s in range(1, total + 1) if s not in count], 'so_moi': sorted(s for s in count if not 1 <= s <= total),
            'khong_so': sum(1 for t in parcel if t['so_thua'] is None), 'trung': sum(n - 1 for n in count.values())}


def describe_deviation(account):
    """Đuôi dòng log của tờ: ', tờ ghi N thửa (thiếu a số, b số mới, c không số, d trùng)' — trang Quản trị đọc lại (ban_do.RE_DUNG_TO)."""
    if not account.get('tong_so_thua_ghi'):
        return ''
    l = account.get('lech_so_ghi')
    return f', tờ ghi {account["tong_so_thua_ghi"]} thửa' + (
        f' (thiếu {len(l["thieu"])} số, {len(l["so_moi"])} số mới, {l["khong_so"]} không số, {l["trung"]} trùng)' if l else '')


AXIS_RATIO = 0.3                       # level có từng này phần cạnh đứng / ngang tuyệt đối (≥ 20 cạnh): có khung / lưới / bảng — bỏ các cạnh đó


def _is_axis_aligned(a, b):
    return abs(a[0] - b[0]) < 0.01 or abs(a[1] - b[1]) < 0.01


def frame_segments(segments, dropped_levels):
    """Khung tờ, lưới, bảng (ghi chú thửa nhỏ, tọa độ đỉnh, chỉnh lý), sơ đồ phân mảnh, gạch phân số nhãn vẽ bằng cạnh thẳng đứng /
    nằm ngang tuyệt đối (lệch < 1 cm); ranh thửa đo đạc gần như không có cạnh như vậy. Level có ≥ AXIS_RATIO cạnh như thế (Cẩm Lý tờ 9
    Level 55: bảng 219 ô, trước đây thành 208 "thửa"; "_0", Level 63: khung + bảng + mép đường) → bỏ riêng các cạnh đó, nét còn lại
    tách thành đoạn; level không còn nét nào ghi vào bo_level 'khung, lưới, bảng'. Không còn bảng thì không cần cắt theo khung tờ —
    thửa vắt mép khung giữ nguyên. → (doan mới, {level: số cạnh bỏ} của level còn nét)."""
    count = defaultdict(lambda: [0, 0])
    for s in segments:
        if s['level'] not in dropped_levels:
            for a, b in zip(s['pts'], s['pts'][1:]):
                count[s['level']][0] += _is_axis_aligned(a, b)
                count[s['level']][1] += 1
    axis_levels = {lv for lv, (axis, n) in count.items() if n >= 20 and axis >= AXIS_RATIO * n}
    new = []
    for s in segments:
        if s['level'] not in axis_levels:
            new.append(s)
            continue
        segment_remaining = [s['pts'][0]]
        for a, b in zip(s['pts'], s['pts'][1:]):
            if _is_axis_aligned(a, b):
                if len(segment_remaining) > 1:
                    new.append({**s, 'pts': segment_remaining})
                segment_remaining = [b]
            else:
                segment_remaining.append(b)
        if len(segment_remaining) > 1:
            new.append({**s, 'pts': segment_remaining})
    remaining = {s['level'] for s in new}
    for lv in axis_levels - remaining:
        dropped_levels[lv] = 'khung, lưới, bảng'
    return new, {lv: count[lv][0] for lv in sorted(axis_levels & remaining)}


def process(raw, sheet_number, land_kind_codes, level=None, central_meridian=config.VN2000_CENTRAL_MERIDIAN,
          frame=config.MAP_WGS84_FRAME, log=lambda s: None, keep_frame=None):
    """
    raw từ doc_dgn.read → dict JSON của tờ (không ghi file). Tách khỏi I/O để test được không cần MicroStation.
    Level ranh, không chỉ định (14/11/2026): level ranh chuẩn STANDARD_BOUNDARY_LEVELS (ranh thửa, giao thông, thủy hệ); level khác chỉ thêm
    khi dựng thêm thửa khớp diện tích nhãn mà không cắt hỏng thửa đã khớp, không đẻ mặt không nhãn (thửa chỉnh lý vẽ ở Level 2 / 7 / 8).
    Trước đó dùng MỌI level có nét (05/11/2026): khung trong vẽ bằng 4 nét rời (Level 62 tờ 117 Cẩm Lý) thành "thửa" 49 ha phủ cả tờ,
    ranh khu bao thổ cư / xứ đồng (Level 45, 60) thành thửa 9 ha, cả một tờ khác dán đè (Level 49 tờ 41) chồng lên thửa thật. Tờ không
    theo phân lớp chuẩn (level chuẩn dựng < STANDARD_RATIO số thửa khớp — Đan Hội-Ở tờ 48–58) vẫn dùng mọi level có nét. Cả hai cách đều
    bỏ level ký hiệu / đồng mức (non_boundary_levels), cạnh khung / lưới / bảng (frame_segments), level khung bao khổng lồ nghi quy
    hoạch/toàn xã (level_bboxes, sự cố tờ 167) và level cắt ngang thửa khớp diện tích nhãn
    (CUT_LEVEL_MIN_GAIN); tách nét tại chỗ cắt chéo; giữ mọi đa giác kể cả không nhãn (thửa chưa quy chủ). Nhãn độ cao (tờ có đồng mức) không
    ghép vào thửa. --level "A+B": chỉ dùng đúng các level đó (không qua guard khung bao, nhưng hậu kiểm oversize_error vẫn báo
    nếu kết quả khổng lồ).
    khung_giu: (khung tờ, [mọi khung tờ]) VN-2000 — chỉ giữ thửa có tâm trong khung và gần tâm khung này nhất (tách từ file tổng).
    Bản vẽ không có đoạn nào làm ranh được (trống, chỉ còn lưới km / khung tờ) → tờ không có thửa, 'loi' nói rõ lý do.
    """
    segment = [s for s in raw['doan'] if not is_grid_segment(s['pts'])]
    net_root = sum(1 for s in segment if has_origin_vertex(s['pts']))
    segment = [s for s in segment if not has_origin_vertex(s['pts'])]
    # khung tờ (hình chữ nhật lớn) không phải ranh thửa: bỏ để không cắt thửa vắt mép và không tạo "thửa" là cả tờ
    segment = [s for s in segment if khung_to._rectangle_bounds(s['pts']) is None]
    set_level = {} if level else non_boundary_levels(segment)
    net_frame = {}
    if not level:
        segment, net_frame = frame_segments(segment, set_level)
        # guard bbox khổng lồ: level khung bao > MAX_BBOX_SIDE nghi là level quy hoạch / toàn xã dán kèm (tờ 167), không
        # phải ranh của tờ này → bỏ như level không ranh, ghi lý do vào bo_level. Chỉ bỏ khi còn level ứng viên khác: mọi level
        # đều khổng lồ (file tổng chưa tách khung?) thì giữ nguyên, hậu kiểm oversize_error sẽ báo. --level chỉ định tay
        # là quyết định của người xuất nên không qua guard này.
        report = level_bboxes(segment)
        response_staff = {lv for lv in report if lv not in set_level}
        no_batch = {lv for lv in response_staff if max(report[lv]) > MAX_BBOX_SIDE}
        if no_batch and no_batch != response_staff:
            for lv in sorted(no_batch):
                set_level[lv] = (f'khung bao {report[lv][0] / 1000:.1f}×{report[lv][1] / 1000:.1f} km — nghi level quy hoạch/toàn xã '
                                f'(tờ 167), --level để ép dùng')
            segment = [s for s in segment if s['level'] not in no_batch]
    height = elevation_levels(raw['texts']) if 'đồng mức' in set_level.values() else set()
    texts = [t for t in raw['texts'] if t['level'] not in height]
    total = written_parcel_total(raw['texts'])
    has_net = {s['level'] for s in segment if s['kind'] == 'line' or len(s['pts']) >= 3}   # shape hai điểm không làm ranh được
    tap = set(level.split('+')) if level else has_net - set(set_level)
    if height:
        log(f'  bỏ nhãn độ cao đồng mức ở level {", ".join(sorted(height))}')

    def use(tap):
        done_giac, account_shape = hinh_hoc.build_polygons([s['pts'] for s in segment if s['level'] in tap], split_cut=True)
        parcel, account = ghep.merge_parcels(done_giac, texts, land_kind_codes, sheet_number, total)
        return parcel, {**account_shape, **account}, sum(1 for t in parcel if t['so_thua'] is not None and _area_matches(t))

    def no_number(parcel):
        return sum(1 for t in parcel if t['so_thua'] is None and t['dien_tich_tinh'] >= FRAGMENT_MAX_AREA)

    parcel, account, match_value = use(tap)
    # phân lớp chuẩn: chỉ level ranh chuẩn; level còn lại (them) xét thêm từng cái sau khi bỏ level cắt ngang
    add = set()
    standard = {lv for lv in tap if level_number(lv) in STANDARD_BOUNDARY_LEVELS} if not level else set()
    if standard and standard != tap:
        result = use(standard)
        if result[2] >= STANDARD_RATIO * match_value:
            add, tap = tap - standard, set(standard)
            parcel, account, match_value = result
        else:
            log(f'  tờ không theo phân lớp chuẩn (level ranh 10/23/31/32 chỉ dựng {result[2]}/{match_value} thửa khớp diện tích nhãn): '
                'dùng mọi level có nét')
    # level cắt ngang thửa: bỏ nó thì thêm ≥ CUT_LEVEL_MIN_GAIN thửa khớp diện tích nhãn → không phải ranh thửa (ranh xứ đồng Level 45 tờ
    # 44, đường thẳng 1 km Level 60 tờ 71, lưới ô Level 28 tờ 55). Bỏ từng level một, level làm khớp thêm nhiều nhất trước; vòng sau
    # chỉ thử lại các level vòng trước cũng đạt ngưỡng (thử lại cả tờ mỗi vòng: tờ 113 mất 2 phút).
    retry = sorted(tap) if not level else []
    while len(tap) > 1 and retry:
        collect = [(lv, use(tap - {lv})) for lv in retry]
        lv, (thua2, tk2, khop2) = max(collect, key=lambda x: x[1][2])
        if khop2 - match_value < CUT_LEVEL_MIN_GAIN:
            break
        set_level[lv] = f'cắt ngang {khop2 - match_value} thửa khớp diện tích nhãn'
        tap.discard(lv)
        retry = [l for l, result in collect if l != lv and result[2] - match_value >= CUT_LEVEL_MIN_GAIN]
        parcel, account, match_value = thua2, tk2, khop2
    # level ngoài phân lớp chuẩn: thêm level dựng thêm nhiều thửa khớp diện tích nhãn nhất (trừ thửa khớp bị cắt mất) khi số mất ≤
    # nửa số dựng thêm và mặt không nhãn mới ≤ nửa số khớp thêm (tờ 89 Level 2: thửa tách 120–123, +4 / −0; tờ 80 Level 60: ranh bao
    # thổ cư khép thửa 54 "54 / 94949.8"; tờ 41 Level 49 — một tờ khác dán đè: +123 / −21 nhưng 84 mặt không nhãn → không thêm); vòng
    # sau chỉ thử lại level vòng trước cũng đạt
    retry = sorted(add)
    while retry:
        good, ks = _parcel_match(parcel), no_number(parcel)
        candidates = []
        for lv in retry:
            result = use(tap | {lv})
            new = _parcel_match(result[0])
            can, face = len(new - good), len(good - new)
            if can - face >= 1 and face <= can / 2 and no_number(result[0]) - ks <= (can - face) / 2:
                candidates.append((can - face, lv, result))
        if not candidates:
            break
        more, lv, result = min(candidates, key=lambda x: (-x[0], x[1]))
        tap.add(lv)
        parcel, account, match_value = result
        log(f'  thêm level "{lv}" (ngoài phân lớp chuẩn): thêm {more} thửa khớp diện tích nhãn')
        retry = [l for _, l, _ in candidates if l != lv]
    for lv in add - tap:
        set_level[lv] = 'ngoài phân lớp ranh chuẩn, không dựng thêm thửa khớp diện tích nhãn'
    if net_frame:
        log('  bỏ cạnh khung / bảng (đứng, ngang tuyệt đối): ' + ', '.join(f'"{lv}" {n}' for lv, n in net_frame.items()))
    if net_root:
        log(f'  bỏ {net_root} nét lạc nối về gốc tọa độ (0, 0)')
    if set_level:
        log('  bỏ level không phải ranh: ' + ', '.join(f'"{lv}" ({reason})' for lv, reason in sorted(set_level.items())))
    # mảnh vụn: đa giác không nhãn < FRAGMENT_MAX_AREA m² là khe giữa hai nét gần trùng (ranh vẽ lại ở level khác lệch vài cm), không phải thửa
    fragment = sum(1 for t in parcel if t['so_thua'] is None and t['dien_tich_tinh'] < FRAGMENT_MAX_AREA)
    parcel = [t for t in parcel if t['so_thua'] is not None or t['dien_tich_tinh'] >= FRAGMENT_MAX_AREA]
    account_shape = {k: account[k] for k in ('dinh', 'canh', 'canh_cut')}
    account = {**{k: v for k, v in account.items() if k not in account_shape}, 'so_da_giac': len(parcel), 'bo_manh_vun': fragment, 'bo_level': set_level,
          'bo_canh_khung': net_frame, **({'bo_net_goc': net_root} if net_root else {}), 'tong_so_thua_ghi': total}
    level = '+'.join(sorted(tap))
    if keep_frame:
        before = len(parcel)
        k0, items_frame = keep_frame
        parcel = [t for t in parcel if khung_to.belongs_to_frame(hinh_hoc.center(t['vn2000']), k0, items_frame)]
        account = {**account, 'so_da_giac': len(parcel), 'co_so_thua': sum(1 for t in parcel if t['so_thua'] is not None),
              'bo_ngoai_khung': before - len(parcel)}
    account['lech_so_ghi'] = number_deviation(parcel, total)
    log(f'  chọn level "{level}", đang chuyển tọa độ {len(parcel)} thửa sang WGS84…')
    for t in parcel:
        xs, ys = zip(*t['vn2000'])
        lons, lats = toa_do.vn2000_to_wgs84(xs, ys, central_meridian)
        t['wgs84'] = [(round(lon, 7), round(lat, 7)) for lon, lat in zip(lons, lats)]
        cx, cy = hinh_hoc.center(t['vn2000'])
        lon, lat = toa_do.vn2000_to_wgs84([cx], [cy], central_meridian)
        t['tam'] = (round(lon[0], 7), round(lat[0], 7))
    # xứ đồng: tên + ranh vùng (không phải thuộc tính thửa) — chỉ khi có level xứ đồng; tách từ file tổng thì
    # chỉ giữ xứ đồng có tâm trong khung (cùng luật như thửa)
    hamlets = []
    for e in ghep.field_lines(raw['texts'], raw['doan'], land_kind_codes):
        if keep_frame and not khung_to.belongs_to_frame(e['tam'], *keep_frame):
            continue
        lon, lat = toa_do.vn2000_to_wgs84([e['tam'][0]], [e['tam'][1]], central_meridian)
        boundary = None
        if e['ranh']:
            xs, ys = zip(*e['ranh'])
            lons, lats = toa_do.vn2000_to_wgs84(xs, ys, central_meridian)
            boundary = [(round(x, 7), round(y, 7)) for x, y in zip(lons, lats)]
        hamlets.append({'ten': e['ten'], 'tam': (round(lon[0], 7), round(lat[0], 7)), 'ranh': boundary})
    if hamlets:
        log(f'  xứ đồng: {len(hamlets)} vùng')
    error = ''
    if not has_net:
        error = ('Bản vẽ không có đoạn nào làm ranh thửa được (đã bỏ lưới km và khung tờ): file .dgn trống hoặc không phải '
               'bản đồ địa chính')
    elif oversize_error(parcel):
        error = oversize_error(parcel)
    elif dominant_number_error(parcel):
        error = dominant_number_error(parcel)
    elif parcel and not toa_do.check_bounds(*parcel[0]['tam'], frame):
        error = (f'Tọa độ WGS84 {parcel[0]["tam"]} nằm ngoài khung {frame}: kiểm tra VN2000_KINH_TUYEN_TRUC '
               f'(đang {central_meridian}) trong scripts/config.py')
    return {
        'to': sheet_number, 'level_ranh': level, 'xuat_luc': datetime.now().isoformat(timespec='seconds'),
        'kinh_tuyen_truc': central_meridian, 'thua': parcel, 'xu_dong': hamlets,
        'thong_ke': {**account_shape, **account}, 'loi': error,
    }




def _process_work(work):
    """
    Một tờ (chạy trong tiến trình con). viec = dict: raw_path, to, ma_loai_dat, level, khung (hoặc None), cac_khung, nguon,
    to_ung_vien. Tờ tách từ file tổng: nạp raw cả file rồi lấy phần trong khung (nới 100 m) ngay trong tiến trình con.
    """
    raw = json.loads(Path(work['raw_path']).read_text(encoding='utf-8'))
    keep_frame = None
    if work['khung']:
        raw = khung_to.split_by_frame(raw, [{'to': work['to'], 'khung': work['khung']}])[work['to']]
        keep_frame = (work['khung'], work['cac_khung'])
    result = process(raw, work['to'], work['ma_loai_dat'], work['level'], keep_frame=keep_frame)
    result['nguon'] = work['nguon']
    result['sha_nguon'] = work.get('sha_nguon') or ''
    result['to_ung_vien'] = work['to_ung_vien']
    if work['khung']:
        result['khung_vn2000'] = list(work['khung'])
    return work['to'], result


def main(argv=None):
    apply = argparse.ArgumentParser(description='Xuất thửa đất từ DGN ra JSON cho trang Bản đồ')
    apply.add_argument('--dgn', nargs='*', help='file .dgn; bỏ trống = mọi .dgn trong dau_vao/ban_do/<bộ>/ của địa bàn (bộ theo --bo)')
    apply.add_argument('--to', type=int, help='số tờ (mặc định: số đầu tiên trong tên file; chỉ dùng khi xuất một file)')
    apply.add_argument('--level', default=config.MAP_BOUNDARY_LEVEL, help='level ranh thửa, "A" hoặc "A+B+C" (mặc định tự chọn)')
    apply.add_argument('--bo', default=None, help='bộ bản đồ (thư mục con trong dau_vao/ban_do và ban_do của địa bàn; mặc định: bộ chính trong bo_ban_do.json)')
    apply.add_argument('--out', default=None, help='thư mục ghi JSON (mặc định ban_do/<bộ>/ của địa bàn)')
    config.add_locality_argument(apply)
    apply.add_argument('--tu-raw', action='store_true',
                    help='không mở MicroStation: xử lý lại từ <out>/raw/<tờ>.raw.json đã lưu lần xuất trước (đổi quy tắc ghép/level)')
    apply.add_argument('--cach', choices=['dxf', 'com'], default='dxf',
                    help='dxf: MicroStation tự xuất DXF rồi đọc (nhanh, mặc định); com: quét từng phần tử qua COM (chậm, dự phòng)')
    apply.add_argument('--ghi-de', action='store_true',
                    help='file tổng: ghi đè <tờ>.json đã có từ file tờ riêng (mặc định bỏ qua tờ đã có)')
    apply.add_argument('--song-song', type=int, default=max(1, (os.cpu_count() or 2) - 1),
                    help='số tờ dựng thửa cùng lúc (mặc định = số nhân CPU − 1)')
    apply.add_argument('--phien-ms', type=int, default=config.MAP_SESSION_MS,
                    help=f'số phiên MicroStation ngầm đọc .dgn cùng lúc ở giai đoạn 1 (mặc định {config.MAP_SESSION_MS}; 1 = tuần tự); '
                         'phiên không mở được (giấy phép, bộ nhớ) thì file của nó tự đọc tuần tự')
    apply.add_argument('--doc-lai', action='store_true',
                    help='đọc lại qua MicroStation cả khi raw/<tờ>.raw.json còn mới hơn file DGN (mặc định dùng lại raw)')
    a = apply.parse_args(argv)
    if not (a.dgn and a.out):
        config.apply_locality(a)
    tm = None
    if not (a.dgn and a.out):
        code_set = a.bo or config.read_map_set()['chinh'] or config.default_map_set()[0]
        tm = config.map_set_folder(code_set)
    a.out = a.out or str(tm['JSON'])
    files = [Path(f) for f in a.dgn] if a.dgn else sorted(tm['DGN'].glob('*.dgn'))
    if not files:
        print(f'Không có file .dgn nào (đặt vào {tm["DGN"] if tm else "--dgn"} hoặc truyền --dgn)')
        return 1
    if a.to is not None and len(files) > 1:
        print('--to chỉ dùng khi xuất một file')
        return 1
    land_kind_codes = nhan.land_type_codes_from_json(json.load(open(config.LAND_CODES_JSON, encoding='utf-8')))
    out_dir = Path(a.out)
    raw_dir = out_dir / 'raw'
    raw_dir.mkdir(parents=True, exist_ok=True)
    error = 0
    work = []
    done_set = {}                                       # tờ → file riêng trong đợt này (ưu tiên hơn file tổng)
    n = len(files)
    print(f'GIAI ĐOẠN 1/2: đọc {n} file DGN' + (' từ raw đã lưu' if a.tu_raw else f' qua MicroStation ({max(1, a.phien_ms)} phiên ngầm)'))
    count = [0]

    def print_row(f, sheet_number, response_staff, add=''):
        count[0] += 1
        print(f'[{count[0]}/{n}] [{f.name}] tờ {"?" if sheet_number is None else sheet_number} (ứng viên {response_staff}){add}')

    # ---- 1a. xét từng file: số tờ, raw còn mới hơn DGN thì dùng lại ngay; còn lại xếp hàng đọc qua MicroStation
    can_ms = []                                       # [(f, so_to, ung_vien, raw_path)]
    for f in files:
        response_staff = sheet_number_from_name(f.name)
        sheet_number = a.to if a.to is not None else (response_staff[0] if response_staff else None)
        # Tên không có số (tong.dgn): có thể là file tổng (khung "TỜ SỐ N") — đọc rồi mới biết (_add_work); trước 03/11/2026 báo lỗi ngay
        # nên file tổng đặt tên không số không bao giờ được đọc. Dữ liệu thô của nó lưu theo tên file.
        raw_path = raw_dir / (f'{sheet_number}.raw.json' if sheet_number is not None else f'_tong_{config.normalize_name(f.stem) or "file"}.raw.json')
        use_raw = a.tu_raw or (not a.doc_lai and raw_path.exists() and raw_path.stat().st_mtime >= f.stat().st_mtime)
        if not use_raw:
            can_ms.append((f, sheet_number, response_staff, raw_path))
            continue
        print_row(f, sheet_number, response_staff)
        if not raw_path.exists():
            print(f'  ✗ chưa có {raw_path} (phải đọc qua MicroStation ít nhất một lần)')
            error += 1
            continue
        if not a.tu_raw:
            print('  dùng lại dữ liệu thô đã đọc (mới hơn file DGN; --doc-lai để đọc lại)')
        raw = json.loads(raw_path.read_text(encoding='utf-8'))
        error += _add_work(a, raw, raw_path, f, sheet_number, response_staff, land_kind_codes, work, done_set)

    # ---- 1b. đọc qua MicroStation: K phiên ngầm song song (mỗi phiên một tiến trình con, chia file vòng tròn);
    #          phiên nào không mở được MicroStation (giấy phép, bộ nhớ) thì file của nó đọc tuần tự bằng một phiên ở đây
    if can_ms and not (read_can := doc_dgn.can_read())[0]:       # macOS / thiếu pywin32: một dòng thay vì mỗi file một lỗi
        print(f'✗ {read_can[1]} — {len(can_ms)} file cần đọc qua MicroStation chưa đọc')
        error += len(can_ms)
        can_ms = []
    remaining_again = can_ms
    if can_ms and a.phien_ms > 1 and len(can_ms) > 1:
        remaining_again, done_ms, error_ms = _read_parallel(can_ms, a, out_dir, print_row)
        error += error_ms
        for f, sheet_number, response_staff, raw_path in done_ms:
            raw = json.loads(raw_path.read_text(encoding='utf-8'))
            error += _add_work(a, raw, raw_path, f, sheet_number, response_staff, land_kind_codes, work, done_set)
        if remaining_again:
            print(f'  → {len(remaining_again)} file còn lại đọc tuần tự bằng một phiên')
    if remaining_again:
        session = None                                  # một MicroStation ẩn cho cả lượt (mở ở file đầu, thoát ở cuối)
        try:
            for f, sheet_number, response_staff, raw_path in remaining_again:
                print_row(f, sheet_number, response_staff)
                try:
                    if session is None:
                        session = doc_dgn.MicroStationSession(pid_dir=out_dir, log=print).__enter__()
                    raw = doc_dgn.read(f, log=print, method=a.cach, pid_dir=out_dir, ms=session)
                except doc_dgn.MicroStationError as e:
                    print(f'  ✗ {e}')
                    error += 1
                    continue
                _write_json(raw_path, raw)                  # để chạy lại (--tu-raw) không cần MicroStation
                error += _add_work(a, raw, raw_path, f, sheet_number, response_staff, land_kind_codes, work, done_set)
        finally:
            if session is not None:
                session.__exit__(None, None, None)
    return _explain_segment_2(a, work, done_set, out_dir, error)


def _gate_receive_ms(idx, items_file, out_dir, way, q):
    """Tiến trình con: MỘT phiên MicroStation ngầm đọc lần lượt các file được chia, ghi raw, báo từng file qua hàng đợi q.
    Thông điệp: ('loi_phien', idx, lỗi, [file bỏ lại]) khi không mở được MicroStation; ('xong', idx, file, lỗi|None, [dòng log], giây);
    ('het', idx) khi kết thúc. Log MicroStation gom theo file để các phiên không in chen nhau."""
    row = []
    log = row.append
    try:
        session = doc_dgn.MicroStationSession(pid_dir=out_dir, log=log).__enter__()
    except doc_dgn.MicroStationAlreadyOpen:
        # COM đơn thể hiện: không có ustation.exe mới, đối tượng là MicroStation của phiên khác → phiên tự từ chối, không dùng chung
        q.put(('loi_phien', idx, 'MicroStation không mở thêm được cửa sổ riêng (COM đơn thể hiện)', [p for p, _ in items_file]))
        q.put(('het', idx))
        return
    except doc_dgn.MicroStationError as e:
        q.put(('loi_phien', idx, str(e), [p for p, _ in items_file]))
        q.put(('het', idx))
        return
    q.put(('san_sang', idx, session.pid))
    try:
        for path, raw_path in items_file:
            row.clear()
            t0 = time.time()
            error = None
            try:
                raw = doc_dgn.read(Path(path), log=log, method=way, pid_dir=out_dir, ms=session)
                _write_json(raw_path, raw)
            except doc_dgn.MicroStationError as e:
                error = str(e)
            except Exception as e:                    # phiên lỗi lạ: báo rồi đọc tiếp file sau, không làm chết cả lượt
                error = f'{type(e).__name__}: {e}'
            q.put(('xong', idx, path, error, list(row), time.time() - t0))
    finally:
        try:
            session.__exit__(None, None, None)
        except Exception:
            pass
        q.put(('het', idx))


def _read_parallel(can_ms, a, out_dir, print_row):
    """Giai đoạn 1 song song: chia can_ms vòng tròn cho K = min(--phien-ms, số file) tiến trình con, mỗi tiến trình một MicroStation ngầm.
    → (file còn lại phải đọc tuần tự: của phiên không mở được / chết giữa chừng, file đã đọc xong, số lỗi)."""
    import multiprocessing as mp
    ctx = mp.get_context('spawn')
    q = ctx.Queue()
    k = min(a.phien_ms, len(can_ms))
    group = [can_ms[i::k] for i in range(k)]
    print(f'  {k} phiên MicroStation ngầm, mỗi phiên {", ".join(str(len(nh)) for nh in group)} file')
    by_dd = {str(f): (f, sheet_number, response_staff, rp) for f, sheet_number, response_staff, rp in can_ms}
    done_2, remaining_again, that_article, error, in_progress_run = [], [], set(), 0, 0
    procs, for_start = [], []
    # khởi động phiên LẦN LƯỢT: chờ phiên trước báo 'ready' (có ustation.exe riêng) hoặc rút lui rồi mới mở phiên sau,
    # để hai phiên không cùng nhận một cửa sổ MicroStation vừa sinh
    for i, nh in enumerate(group, 1):
        p = ctx.Process(target=_gate_receive_ms, args=(i, [(str(f), str(rp)) for f, _, _, rp in nh], str(out_dir), a.cach, q), daemon=True)
        p.start()
        procs.append(p)
        in_progress_run += 1
        t0 = time.time()
        while time.time() - t0 < 180:
            try:
                msg = q.get(timeout=2)
            except queue.Empty:
                if not p.is_alive():
                    break
                continue
            if msg[0] == 'san_sang':
                print(f'  phiên {msg[1]} sẵn sàng (ustation.exe {msg[2]})')
                break
            for_start.append(msg)           # 'loi_phien'/'het'/'xong' đến sớm → xử lý ở vòng dưới
            if msg[0] == 'het':
                break
    while in_progress_run:
        if for_start:
            msg = for_start.pop(0)
        else:
            try:
                msg = q.get(timeout=2)
            except queue.Empty:
                if not any(p.is_alive() for p in procs):
                    break
                continue
        if msg[0] == 'san_sang':
            continue
        if msg[0] == 'loi_phien':
            _, idx, e, set_again = msg
            print(f'  phiên {idx} rút lui: {e} → {len(set_again)} file của phiên này đọc tuần tự sau')
            remaining_again += [by_dd[p] for p in set_again]
        elif msg[0] == 'xong':
            _, idx, path, e, row, paper = msg
            f, sheet_number, response_staff, rp = by_dd[path]
            print_row(f, sheet_number, response_staff, f' — phiên {idx}, {paper:.0f} giây')
            for d in row:
                print(d)
            if e:
                print(f'  ✗ {e}')
                error += 1
                that_article.add(path)
            else:
                done_2.append((f, sheet_number, response_staff, rp))
        elif msg[0] == 'het':
            in_progress_run -= 1
    for p in procs:
        p.join(timeout=30)
    done = {str(x[0]) for x in done_2} | {str(x[0]) for x in remaining_again} | that_article
    rot = [by_dd[p] for p in by_dd if p not in done]            # phiên chết bất thường, không báo gì
    if rot:
        print(f'  ✗ {len(rot)} file không có kết quả từ phiên song song, đọc tuần tự sau')
        remaining_again += rot
    return remaining_again, done_2, error


def _sha256(f):
    """sha256 của file .dgn; không còn file (--tu-raw chỉ với dữ liệu thô) → '' (trang so giờ như tờ đọc trước 04/11/2026)."""
    h = hashlib.sha256()
    try:
        with open(f, 'rb') as file:
            for block in iter(lambda: file.read(1 << 20), b''):
                h.update(block)
    except OSError:
        return ''
    return h.hexdigest()


def _add_work(a, raw, raw_path, f, sheet_number, response_staff, land_kind_codes, work, done_set):
    """Một file đã đọc → một việc (tờ riêng) hoặc nhiều việc (file tổng tách theo khung tờ). → số lỗi (1: tên không có số tờ mà file không
    phải file tổng)."""
    if True:
        frame = khung_to.find_sheet_frames(raw) if a.to is None else []
        sha = _sha256(f)                              # ghi vào tờ (sha_nguon): trang Bản đồ so nội dung .dgn, không so giờ sửa
        if len(frame) >= 2:
            print(f'  file tổng: {len(frame)} khung tờ có tiêu đề ({frame[0]["to"]}…{frame[-1]["to"]}, level "{frame[0]["level"]}")')
            items_frame = [k['khung'] for k in frame]
            for k in frame:
                work.append({'raw_path': str(raw_path), 'to': k['to'], 'ma_loai_dat': land_kind_codes, 'level': a.level,
                             'khung': k['khung'], 'cac_khung': items_frame, 'nguon': f.name, 'sha_nguon': sha, 'to_ung_vien': [k['to']],
                             'tong': True})
        elif sheet_number is None:
            print('  ✗ không đoán được số tờ: tên file không có số tờ và file không có khung "TỜ SỐ N" của file tổng')
            return 1
        else:
            work.append({'raw_path': str(raw_path), 'to': sheet_number, 'ma_loai_dat': land_kind_codes, 'level': a.level,
                         'khung': None, 'cac_khung': None, 'nguon': f.name, 'sha_nguon': sha, 'to_ung_vien': response_staff, 'tong': False})
            done_set[sheet_number] = f.name
    return 0


def _explain_segment_2(a, work, done_set, out_dir, error):
    error_gd1 = error                                     # file không đọc được ở giai đoạn 1: không trừ vào số tờ giai đoạn 2 đã ghi (rà soát T9-904)
    # Tờ tách từ file tổng: bỏ nếu cùng đợt có file riêng, hoặc đã có JSON từ file riêng (trừ --ghi-de)
    choose = []
    for v in work:
        if v['tong']:
            if v['to'] in done_set:
                print(f'  tờ {v["to"]} (file tổng): có file riêng "{done_set[v["to"]]}" trong lần đọc này, bỏ qua')
                continue
            out = out_dir / f'{v["to"]}.json'
            if out.exists() and not a.ghi_de:
                old = json.loads(out.read_text(encoding='utf-8'))
                if 'khung_vn2000' not in old:
                    print(f'  tờ {v["to"]} (file tổng): đã có từ file riêng "{old.get("nguon", "?")}", bỏ qua (dùng --ghi-de để thay)')
                    continue
        choose.append(v)

    # ---- Giai đoạn 2: dựng thửa song song
    print(f'GIAI ĐOẠN 2/2: dựng thửa {len(choose)} tờ, {a.song_song} tiến trình song song…')
    from concurrent.futures import ProcessPoolExecutor, as_completed
    from concurrent.futures.process import BrokenProcessPool
    done = 0
    then = []                                          # việc rơi vì pool vỡ (một tiến trình bị hệ thống ngắt, thường thiếu RAM ở tờ lớn) → dựng lại tuần tự
    # không có tờ nào thì không mở pool: tiến trình con thừa, và test giả lập macOS (sys.platform = 'darwin' trên Windows) làm
    # multiprocessing đi nhánh POSIX → ModuleNotFoundError _posixsubprocess (05/11/2026)
    if choose:
        with ProcessPoolExecutor(max_workers=a.song_song) as ex:
            tuong_again = {ex.submit(_process_work, v): v for v in choose}
            for fut in as_completed(tuong_again):
                v = tuong_again[fut]
                done += 1
                try:
                    to_j, result = fut.result()
                except BrokenProcessPool as e:
                    print(f'  [{done}/{len(choose)}] tờ {v["to"]} ({v["nguon"]}): pool bị ngắt ({e}); sẽ dựng lại tuần tự')
                    then.append(v)
                    continue
                except Exception as e:
                    print(f'  [{done}/{len(choose)}] ✗ tờ {v["to"]} ({v["nguon"]}): {e}')
                    error += 1
                    continue
                account = result['thong_ke']
                print(f'  [{done}/{len(choose)}] tờ {to_j} ({v["nguon"]}): level "{result["level_ranh"]}", {account["so_da_giac"]} thửa, '
                      f'{account["co_so_thua"]} có số thửa, {account["canh_cut"]} đoạn cụt bị bỏ, trùng số {account["trung_so_thua"] or "không"}, '
                      f'{sum(1 for t in result["thua"] if t["canh_bao"])} cảnh báo'
                      + (f', bỏ {account["bo_ngoai_khung"]} thửa ngoài khung' if account.get('bo_ngoai_khung') else '')
                      + (f', bỏ {account["bo_net_goc"]} nét lạc nối về gốc tọa độ (0, 0)' if account.get('bo_net_goc') else '')
                      + describe_deviation(account))
                if result['loi']:
                    print(f'  ✗ {result["loi"]}')
                    error += 1
                _write_json(out_dir / f'{to_j}.json', result)
    for i, v in enumerate(then, 1):
        print(f'  dựng lại tuần tự {i}/{len(then)}: tờ {v["to"]} ({v["nguon"]})…')
        try:
            to_j, result = _process_work(v)
        except Exception as e:
            print(f'  ✗ tờ {v["to"]} ({v["nguon"]}): {e}')
            error += 1
            continue
        account = result['thong_ke']
        print(f'  tờ {to_j} ({v["nguon"]}): level "{result["level_ranh"]}", {account["so_da_giac"]} thửa, {account["co_so_thua"]} có số thửa'
              + describe_deviation(account) + (f'  ✗ {result["loi"]}' if result['loi'] else ''))
        if result['loi']:
            error += 1
        _write_json(out_dir / f'{to_j}.json', result)
    print(f'XONG: {len(choose) - (error - error_gd1)}/{len(choose)} tờ ghi vào {out_dir}' + (f', {error} lỗi' if error else ''))
    return 1 if error else 0


if __name__ == '__main__':
    sys.exit(main())
