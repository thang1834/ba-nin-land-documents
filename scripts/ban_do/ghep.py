"""
Ghép nhãn chữ vào đa giác thửa và rút ra thuộc tính: số thửa, loại đất, diện tích, tên chủ, địa chỉ.

Mỗi tờ gắn nhãn một kiểu (text node 5 dòng, hoặc text rời ở nhiều level, hoặc cả hai kiểu cũ/mới chồng lên nhau),
nên không dựa vào level mà gom mọi chữ nằm trong đa giác rồi phân loại theo nội dung (ban_do.nhan.classify).
Số thửa: nếu một đa giác có nhiều số nguyên (số tờ, số thửa cũ, số thửa mới…) thì loại số trùng số tờ, rồi ưu tiên
level "chủ đạo" = level có số nguyên rơi vào nhiều đa giác nhất trên cả tờ; các số còn lại ghi vào `so_khac`. Còn nhiều số
cùng ưu tiên (thửa tí hon / thửa mương không có ranh riêng, nhãn đặt trong thửa bên cạnh) thì chọn số có nhãn diện tích đi kèm
khớp diện tích tính (_chon_theo_dien_tich).
"""

import math
import re
import unicodedata
from collections import Counter, defaultdict

from . import hinh_hoc, nhan

_ADDRESS = re.compile(r'^(thôn|tdp|tổ|khu|phố|xóm|xã|phường|thị trấn|tt\.|ấp|làng)\b', re.I)
_NOT_OWNER_TEXT = re.compile(r'^(đường|đg\.|tl\.?|ql\.?|ao|hồ|mương|rãnh|kênh|sông|ngòi|suối|ngõ|tim đường|sửa ranh|tách thửa|gộp thửa)\b', re.I)
# Tên thôn / xã (để loại khỏi tên xứ đồng): cố ý KHÔNG gồm khu / tổ / phố — tên xứ đồng có thể mở đầu bằng "Khu"
# ("Khu Sau Làng" ở Cẩm Lý). "Xóm" vẫn loại (tên xóm, không phải tên đồng).
_VILLAGE = re.compile(r'^(thôn|tdp|xã|phường|thị trấn|tt\.|ấp|làng|xóm)\b', re.I)
# Level mang tên + ranh xứ đồng (phân tích 12/12/2026, docs/phan-tich-level-ban-do-viet-yen.md).
# ĐIỀN SAU khi có bảng phân tích 4 bộ Việt Yên — tập rỗng = chưa trích xứ đồng.
FIELD_LINE_LEVELS = frozenset()
AREA_MISMATCH_M2 = 1.0
AREA_MISMATCH_RATIO = 0.01
LABEL_AREA_ASSIGNMENT = 10.0         # m: nhãn diện tích cách số thửa tối đa từng này (cùng level) thì coi là của số đó
MATCH_CHOOSE_NUMBER = 0.02        # đa giác nhiều số: số có diện tích nhãn lệch diện tích tính ≤ 2 % thì chọn số đó
LABEL_PENALTY_ABOVE = 5.0      # m: nhãn diện tích nằm trên số thửa tính xa thêm từng này (bố cục chuẩn: diện tích dưới số)
SMALL_LAND_COMMUNES = 30.0         # m: nhãn đặt nhờ cách thửa không số (tới mép thửa) tối đa từng này thì xét ghép


def _choose_by_area(candidates, position, computed_area, dominant_level):
    """Đa giác chứa nhiều số thửa cùng ưu tiên → số có nhãn diện tích đi kèm (cùng level, ≤ GAN_NHAN_DT) khớp diện tích tính
    (≤ KHOP_CHON_SO); không số nào khớp → None (giữ cách chọn cũ). 04/11/2026, Cẩm Lý tờ 43: đa giác 342 m² chứa "95 / BCS / 3,5"
    (thửa 3,5 m² không có ranh riêng) và "96 / LUC / 342,5" — trước chọn 95, thửa 96 coi như thiếu (270 số thiếu kiểu này ở 17 tờ).
    Chỉ xét số trên level chủ đạo: số hệ cũ ở level khác cũng có nhãn diện tích khớp (Đan Hội-NN tờ 62: chọn nhầm 6186… thay 1, 2, 3).
    Mỗi nhãn diện tích thuộc về số GẦN NÓ NHẤT (ghép 1–1): số không có nhãn diện tích riêng không mượn của số bên cạnh (tờ 44: đa giác
    685 m² chứa "51 / LUC / 685.4" và "65" không kèm diện tích — trước cả hai cùng nhận 685.4, hòa thì số đầu 65 thắng)."""
    number = [(v, x, y) for v, lv, x, y in position['so'] if v in candidates and lv == dominant_level]
    tot = None
    for a, lv2, x2, y2 in position['dien_tich']:
        if lv2 != dominant_level or not a or not number:
            continue
        # nhãn diện tích nằm NGAY DƯỚI số thửa của nó (Cẩm Lý 2 119 thửa: dy −3,3 m / −6,4 m, dx −0,8 m) → số mà nhãn nằm dưới được
        # ưu tiên hơn số mà nhãn nằm trên dù gần hơn (tờ 116: "159.2" dưới "70" 3,4 m, trên "82" 3,2 m)
        d, v = min((math.dist((x, y), (x2, y2)) + (0 if y2 < y else LABEL_PENALTY_ABOVE), v) for v, x, y in number)
        if d <= LABEL_AREA_ASSIGNMENT:
            mismatch = abs(a - computed_area) / a
            if mismatch <= MATCH_CHOOSE_NUMBER and (tot is None or mismatch < tot[0]):
                tot = (mismatch, v)
    if tot:
        return tot[1]
    # 16/12/2026 (Hồng Thái tờ 27 = tờ 345): nhãn "246" của thửa nhỏ (leader) nằm trong đa giác CLN 473,5 m² của thửa 249;
    # cặp 249/473,5 ở level khác level chủ đạo nên vòng trên bỏ qua và giữ số đầu 246. Cặp số–diện tích trong CÙNG text node
    # là bằng chứng chắc nhất (không phụ thuộc level/khoảng cách): số nào có diện tích node khớp diện tích tính thì chọn số đó,
    # chỉ khi khớp duy nhất tốt nhất để không đoán khi hai số cùng khớp.
    match = sorted((abs(a - computed_area) / a, v) for v, a in position.get('cap_node', []) if v in candidates and a
                  and abs(a - computed_area) / a <= MATCH_CHOOSE_NUMBER)
    if match and (len(match) == 1 or match[0][0] < match[1][0] or match[0][1] == match[1][1]):
        return match[0][1]
    # Nhãn rời: nới sang cặp số–diện tích cùng level với nhau (không nhất thiết level chủ đạo), vẫn ghép 1–1 theo khoảng cách
    # và chỉ nhận khi một số khớp duy nhất tốt nhất.
    match = []
    for a, lv2, x2, y2 in position['dien_tich']:
        same = [(v, x, y) for v, lv, x, y in position['so'] if v in candidates and lv == lv2]
        if not a or not same:
            continue
        d, v = min((math.dist((x, y), (x2, y2)) + (0 if y2 < y else LABEL_PENALTY_ABOVE), v) for v, x, y in same)
        if d <= LABEL_AREA_ASSIGNMENT and abs(a - computed_area) / a <= MATCH_CHOOSE_NUMBER:
            match.append((abs(a - computed_area) / a, v))
    match.sort()
    if match and (len(match) == 1 or match[0][0] < match[1][0] or match[0][1] == match[1][1]):
        return match[0][1]
    return None


def _find_polygon(p, polygon, frame, area):
    """Đa giác NHỎ NHẤT chứa điểm p: mặt đường / mương bao trùm khối thửa không chạm mép (thuật toán mặt không trừ lỗ) thì nhãn
    trong khối vẫn vào thửa của nó — trước 31/10/2026 lấy đa giác đầu tiên, tờ NN Đan Hội 67 một mặt 50 ha nuốt 400 số."""
    pending = [i for i, pts in enumerate(polygon)
            if frame[i][0] <= p[0] <= frame[i][2] and frame[i][1] <= p[1] <= frame[i][3] and hinh_hoc.point_in_polygon(p, pts)]
    return min(pending, key=area.__getitem__) if pending else None


def _distance_to_parcel(p, pts):
    """Khoảng cách từ điểm p tới thửa (0 nếu nằm trong)."""
    if hinh_hoc.point_in_polygon(p, pts):
        return 0.0
    return min(hinh_hoc._distance_segment(p, a, b)[0] for a, b in zip(pts, pts[1:] + pts[:1]))


def _merge_small_parcel_labels(parcel, number_label, area_label, dominant_level, sheet_number):
    """Thửa nhỏ có nhãn đặt nhờ (14/11/2026): nhãn số thửa nằm trong thửa bên cạnh (đã có số khác) hoặc ngoài mọi thửa, còn thửa của
    nó không có nhãn → "không số". Cẩm Lý tờ 25 dựng đủ 938 = 938 thửa ghi trên tờ mà thiếu 68 số, đúng 66 thửa không số. Ghép số
    chưa thửa nào mang (level chủ đạo, khác số tờ) có diện tích đi kèm — dòng sau của text node, hoặc nhãn diện tích cùng level gần nhất
    ≤ GAN_NHAN_DT (ưu tiên nằm dưới số) — với thửa không số cách nhãn ≤ XA_DAT_NHO mà diện tích tính khớp diện tích nhãn ≤ KHOP_CHON_SO;
    nhiều cặp thì cặp gần nhất trước, mỗi số / thửa một lần. Thửa ghép được ghi cảnh báo để người dùng biết số là suy ra. → số thửa ghép."""
    if dominant_level is None:
        return 0
    already_has = {t['so_thua'] for t in parcel if t['so_thua'] is not None}
    empty = [i for i, t in enumerate(parcel) if t['so_thua'] is None]
    if not empty:
        return 0
    cap = []
    level_area = [d for d in area_label if d[1] == dominant_level]
    for k, n in enumerate(number_label):
        if n['level'] != dominant_level or n['so'] in already_has or n['so'] in (0, sheet_number):
            continue
        a = n.get('dien_tich')
        if a is None:
            assign = [(math.dist((n['x'], n['y']), (x, y)) + (0 if y < n['y'] else LABEL_PENALTY_ABOVE), v) for v, lv, x, y in level_area]
            a = min(assign)[1] if assign and min(assign)[0] <= LABEL_AREA_ASSIGNMENT else None
        if not a:
            continue
        for i in empty:
            t = parcel[i]
            if abs(t['dien_tich_tinh'] - a) <= max(AREA_MISMATCH_M2, MATCH_CHOOSE_NUMBER * a):
                d = _distance_to_parcel((n['x'], n['y']), t['vn2000'])
                if d <= SMALL_LAND_COMMUNES:
                    cap.append((d, k, i, a))
    uses_number, uses_parcel, merge_count = set(), set(), 0
    for d, k, i, a in sorted(cap):
        n = number_label[k]
        if n['so'] in uses_number or i in uses_parcel:
            continue
        uses_number.add(n['so'])
        uses_parcel.add(i)
        t = parcel[i]
        t['so_thua'], t['dien_tich'] = n['so'], a
        t['ma_loai_dat'] = t['ma_loai_dat'] or n.get('loai_dat', '')
        t['canh_bao'] = '; '.join(filter(None, [c for c in t['canh_bao'].split('; ')
                                                if c != 'không có số thửa' and not c.startswith('diện tích nhãn')]
                                       + [f'số thửa lấy từ nhãn đặt ngoài thửa (cách {d:.0f} m)' if d else '']))
        merge_count += 1
    # số đã về thửa của nó: bỏ khỏi số khác / cảnh báo "nhiều số thửa" của thửa chứa nhãn
    for t in parcel:
        if uses_number & set(t['so_khac']):
            t['so_khac'] = [v for v in t['so_khac'] if v not in uses_number]
            warning = []
            for c in t['canh_bao'].split('; ') if t['canh_bao'] else []:
                for sentence_prefix in ('nhiều số thửa trong một thửa: ', 'nhiều số thửa chưa chọn được theo diện tích: '):
                    if c.startswith(sentence_prefix):
                        remaining = [v for v in _number_inside(c) if v not in uses_number]
                        c = f'{sentence_prefix}{remaining}' if len(remaining) > 1 else ''
                        break
                warning.append(c)
            t['canh_bao'] = '; '.join(filter(None, warning))
    return merge_count


def _number_inside(c):
    """'nhiều số thửa trong một thửa: [3, 5]' → [3, 5]."""
    return [int(v) for v in re.findall(r'\d+', c.split(':', 1)[1])]


def merge_parcels(polygon, texts, land_type_code, sheet_number=None, total_parcels=None):
    """
    da_giac: [[(x, y), ...]]; texts: [{'level', 'lines', 'x', 'y'}]; ma_loai_dat: tập mã hợp lệ; so_to: số tờ (để loại);
    tong_so_thua: "Tổng số thửa" ghi dưới khung tờ — chọn level chủ đạo chỉ đếm số ≤ từng này (số hiện hành đánh 1…N theo tờ).
    → (thua: [dict], thong_ke: dict). Mỗi thửa: so_thua, so_khac, ma_loai_dat, dien_tich, dien_tich_tinh, chu, dia_chi,
      ghi_chu, vn2000, canh_bao (chuỗi, '' nếu ổn).
    """
    frame = [hinh_hoc.bounding_box(p) for p in polygon]
    area = [abs(hinh_hoc.area(p)) for p in polygon]
    gom = [defaultdict(list) for _ in polygon]     # mỗi đa giác: loại → [(giá trị, level, là dòng đầu text node)]
    position = [defaultdict(list) for _ in polygon]  # mỗi đa giác: 'so' / 'dien_tich' → [(giá trị, level, x, y)]
    outside_label = Counter()
    number_label, area_label = [], []                      # mọi nhãn số thửa / diện tích của tờ, cả ngoài đa giác (_ghep_nhan_dat_nho)
    texts = nhan.decode_texts(texts)
    # Số tờ CŨ đứng đầu node kiểu cũ [tờ cũ, thửa, …] khi số tờ xuất (so_to, lấy từ tên file) là số tờ MỚI:
    # Bích Động tờ 100 (dc100-19.dgn, rà soát 16/12/2026 #1115) có 183/194 đa giác cùng so_thua=19 — đúng số
    # thứ hai trong tên file. Đầu node lặp lại ở đa số node mà dòng hai gần như không trùng nhau thì đầu node
    # là số tờ (số thửa không lặp kiểu đó), bỏ như số tờ kể cả khi khác so_to. Ngưỡng cao để không đoán:
    # ≥10 node, ≥1/2 số node hai dòng đầu là số, ≥80 % dòng hai khác nhau.
    first_pairs = [(p[0][1], p[1][1]) for t in texts
               if len(p := [nhan.classify(d, land_type_code) for d in nhan.split_lines(t['lines'])]) > 1
               and p[0][0] == p[1][0] == 'so']
    old_sheet_number = None
    if first_pairs:
        first_part, first_count = Counter(d for d, _ in first_pairs).most_common(1)[0]
        second_parts = [h for d, h in first_pairs if d == first_part]
        if first_count >= 10 and first_count * 2 >= len(first_pairs) and len(set(second_parts)) * 5 >= first_count * 4:
            old_sheet_number = first_part
    for t in texts:
        i = _find_polygon((t['x'], t['y']), polygon, frame, area)
        line = [unicodedata.normalize('NFC', d) for d in nhan.split_lines(t['lines'])]   # nhãn DGN Unicode có thể lưu dấu rời
        # Nhãn nhiều dòng: gCadas [thửa, diện tích, loại đất, chủ, địa chỉ] hoặc kiểu cũ [tờ, thửa, loại đất, chủ, địa chỉ]
        # hoặc phân số "thửa/diện tích". Dòng đầu trùng số tờ (và còn dòng sau) là số tờ → bỏ; dòng đầu còn lại là số thửa
        # (kể cả khi trùng số tờ); số nguyên ngay sau số thửa là diện tích làm tròn.
        la_node = len(t['lines']) > 1 or len(line) > 1
        classify = [nhan.classify(d, land_type_code) for d in line]
        if la_node and len(classify) > 1 and classify[0][0] == 'so' and classify[0][1] in (sheet_number, old_sheet_number) \
                and classify[1][0] == 'so':
            classify = classify[1:]
        if i is None and (len(t['lines']) > 1 or any(kind == 'so' for kind, _ in classify)):
            outside_label[t['level']] += 1
        before = None
        cua_node = {}                              # diện tích / loại đất trong cùng text node với số thửa ở dòng đầu
        for j, (kind, value) in enumerate(classify):
            if kind == 'so' and j == 1 and before == 'so':
                kind, value = 'dien_tich', float(value)
            if kind and i is not None:
                gom[i][kind].append((value, t['level'], la_node and j == 0))
                if kind in ('so', 'dien_tich'):
                    position[i][kind].append((value, t['level'], t['x'], t['y']))
            if kind == 'dien_tich' and j > 0:
                cua_node.setdefault('dien_tich', value)
            elif kind == 'loai_dat' and j > 0:
                cua_node.setdefault('loai_dat', value)
            before = kind
        if i is not None and classify and classify[0][0] == 'so' and classify[0][1] and cua_node.get('dien_tich'):
            position[i]['cap_node'].append((classify[0][1], cua_node['dien_tich']))
        if classify and classify[0] != ('so', 0) and classify[0][0] == 'so':
            number_label.append({'so': classify[0][1], 'level': t['level'], 'x': t['x'], 'y': t['y'], 'i': i, **cua_node})
        elif classify and classify[0][0] == 'dien_tich' and not la_node:
            area_label.append((classify[0][1], t['level'], t['x'], t['y']))
    level_counts = Counter()
    numbers_by_level = defaultdict(list)
    for g in gom:
        # tờ ghi tổng số thửa N: số hệ cũ (đánh cả xã, 4 000+) không tính — đa giác dựng từ mọi level chứa nhiều số cũ hơn số hiện
        # hành (Cẩm Lý tờ 30 05/11/2026: 2 606 số cũ Level 5, 762 số mới Level 13 → chọn nhầm Level 5)
        for lv in {lv for v, lv, _ in g['so'] if v not in (0, sheet_number, old_sheet_number) and (not total_parcels or v <= total_parcels)}:
            level_counts[lv] += 1
        for v, lv, _ in g['so']:
            numbers_by_level[lv].append(v)
    # Hòa số đa giác (mỗi đa giác có cả số hệ cũ lẫn số hiện hành) → level có số nhỏ hơn (trung vị): số hiện hành đánh từ 1 theo
    # tờ, số hệ cũ đánh cả xã (6000+). Trước 04/11/2026 hòa thì theo thứ tự duyệt tập hợp — đổi giữa các lần chạy (tờ 94 Cẩm Lý).
    dominant_level = min(level_counts, key=lambda lv: (-level_counts[lv], sorted(numbers_by_level[lv])[len(numbers_by_level[lv]) // 2], lv)) if level_counts else None

    parcel = []
    for pts, g, vt in zip(polygon, gom, position):
        computed_area = abs(hinh_hoc.area(pts))
        warning = []
        number = g['so']
        # số thửa đánh từ 1: nhãn "0" (Minh Đức tờ 48 = 278, rà soát #1115: 278_0 → đúng 276) không phải số thửa
        preferred = [v for v, lv, first_part in number if first_part and v]
        if not preferred:
            other_sheet = [v for v, lv, first_part in number if v not in (0, sheet_number, old_sheet_number)]
            # số trùng số tờ chỉ là số thửa khi đa giác không còn số nào khác (tờ 1 Cẩm Lý: thửa 1 — trước 05/11/2026 thửa không số)
            preferred = [v for v, lv, first_part in number if lv == dominant_level and v in other_sheet] or other_sheet or [v for v, lv, first_part in number if v]
        parcel_number = preferred[0] if preferred else None
        # ứng viên chọn theo diện tích gồm cả số trên level chủ đạo: khối chữ nhiều dòng của thửa tí hon đặt trong thửa bên cạnh
        # chiếm ưu tiên "dòng đầu" (tờ 44: khối "65 / 8.6 / BCS" trong thửa "51 / 685.4" 685 m²)
        choose = set(preferred) | {v for v, lv, first_part in number if lv == dominant_level and v not in (0, sheet_number, old_sheet_number)}
        chosen_area = _choose_by_area(choose, vt, computed_area, dominant_level) if len(choose) > 1 else None
        if chosen_area is not None:
            parcel_number = chosen_area
        other_number = sorted({v for v, lv, first_part in number if v != parcel_number and v not in (0, sheet_number, old_sheet_number)})
        if parcel_number is None:
            warning.append('không có số thửa')
        elif len(choose) > 1 and chosen_area is None:
            # kiểm tra sau import: nhiều số mà diện tích không chọn được → số đang gán có thể là nhãn đặt nhờ của thửa bên cạnh
            warning.append(f'nhiều số thửa chưa chọn được theo diện tích: {sorted(choose)}')
        elif len(set(preferred)) > 1:
            warning.append(f'nhiều số thửa trong một thửa: {sorted(set(preferred))}')
        dts = [v for v, lv, first_part in g['dien_tich']]
        area_2 = min(dts, key=lambda v: abs(v - computed_area)) if dts else None
        if area_2 is not None:
            mismatch = abs(area_2 - computed_area)
            if mismatch > AREA_MISMATCH_M2 and mismatch > AREA_MISMATCH_RATIO * max(area_2, computed_area):
                warning.append(f'diện tích nhãn {area_2} khác diện tích tính {computed_area:.1f}')
        lds = []
        for v, lv, first_part in g['loai_dat']:
            if v not in lds:
                lds.append(v)
        if len(lds) > 1:
            warning.append(f'nhiều loại đất: {lds}')
        owner, address, note = '', '', []
        for v, lv, first_part in g['ten']:
            if _ADDRESS.match(v):
                address = address or v
            elif not owner and not re.search(r'\d', v) and not _NOT_OWNER_TEXT.match(v) and ' ' in v.strip():
                owner = v
            else:
                note.append(v)
        parcel.append({
            'so_thua': parcel_number, 'so_khac': other_number, 'ma_loai_dat': lds[0] if lds else '', 'dien_tich': area_2,
            'dien_tich_tinh': round(computed_area, 1), 'chu': owner, 'dia_chi': address, 'ghi_chu': '; '.join(note),
            'vn2000': [(round(x, 3), round(y, 3)) for x, y in pts], 'canh_bao': '; '.join(warning),
        })
    small_land = _merge_small_parcel_labels(parcel, number_label, area_label, dominant_level, sheet_number)
    number_count = Counter(t['so_thua'] for t in parcel if t['so_thua'] is not None)
    trung = sorted(s for s, n in number_count.items() if n > 1)
    for t in parcel:
        if t['so_thua'] in trung:
            t['canh_bao'] = '; '.join(filter(None, [t['canh_bao'], f'trùng số thửa {t["so_thua"]}']))
    statistics = {
        'so_da_giac': len(polygon),
        'co_so_thua': sum(1 for t in parcel if t['so_thua'] is not None),
        'trung_so_thua': trung,
        'nhan_ngoai_da_giac': dict(outside_label),
        'level_so_thua': dominant_level,
        'ghep_nhan_dat_nho': small_land,
        **({'so_to_cu_trong_node': old_sheet_number} if old_sheet_number is not None and old_sheet_number != sheet_number else {}),
    }
    return parcel, statistics


def _level_number(name):
    """'Level 45' / '45' → '45'; tên level không phải số → tên đã strip (như xuat_ban_do.so_level)."""
    m = re.fullmatch(r'\s*(?:level\s*)?(\d+)\s*', name or '', re.I)
    return m.group(1) if m else (name or '').strip()


def field_lines(texts, segment, land_type_code, field_line_levels=None):
    """Chữ + ranh xứ đồng của tờ → [{'ten', 'tam', 'ranh'}] (tọa độ VN-2000; xu_ly đổi sang WGS84).
    texts: [{'level', 'lines', 'x', 'y'}] (đã Unicode qua nhan.decode_texts); doan: [{'level', 'kind', 'pts'}];
    level_xu_dong: tập tên level mang tên + ranh xứ đồng (so theo số level, 'Level 45' = '45'); None = LEVEL_XU_DONG.
    - Tên: chữ trên level xứ đồng, phân loại 'ten' (có chữ cái); bỏ số / diện tích / mã đất / tên thôn / tên
      đường-mương. Tên xứ đồng là tên vùng, thường nằm ngoài đa giác thửa nên ghep() đã bỏ — ở đây xét riêng.
    - Ranh: đa giác dựng từ nét trên level xứ đồng (hinh_hoc.build_polygons); tên nào có điểm chèn trong đa giác
      nào thì gắn ranh đó; không đa giác nào chứa thì ranh None (chỉ có tên + tâm).
    - Gom theo (tên, ranh): cùng tên trong một vùng → một mục (tam = điểm chèn đầu tiên); cùng tên ở hai
      vùng rời nhau → hai mục. Sắp xếp theo (tên, tam) để hai bản ra cùng thứ tự.
    """
    if field_line_levels is None:
        field_line_levels = FIELD_LINE_LEVELS
    lv_xd = {_level_number(lv) for lv in field_line_levels}
    if not lv_xd:
        return []
    list_name = []
    for t in nhan.decode_texts(texts):
        if _level_number(t['level']) not in lv_xd:
            continue
        line = [unicodedata.normalize('NFC', d) for d in nhan.split_lines(t['lines'])]
        name = ' '.join(line).strip()
        if not name:
            continue
        kind, _ = nhan.classify(name, land_type_code)
        if kind != 'ten' or _VILLAGE.match(name) or _NOT_OWNER_TEXT.match(name):
            continue
        list_name.append((name, t['x'], t['y']))
    net = [s['pts'] for s in segment if _level_number(s['level']) in lv_xd and len(s['pts']) >= 2]
    polygon = hinh_hoc.build_polygons(net, split_cut=True)[0] if net else []
    frame = [hinh_hoc.bounding_box(p) for p in polygon]
    area = [abs(hinh_hoc.area(p)) for p in polygon]
    gom = {}
    for name, x, y in list_name:
        i = _find_polygon((x, y), polygon, frame, area)
        k = (name, i)
        if k not in gom:
            gom[k] = {'ten': name, 'tam': (x, y), 'ranh': polygon[i] if i is not None else None}
    return sorted(gom.values(), key=lambda e: (e['ten'], e['tam'][0], e['tam'][1]))
