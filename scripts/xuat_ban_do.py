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


def so_to_tu_ten(ten):
    """'DC81.dgn' → [81]; 'dc85-4.dgn' → [85, 4]; 'DC69 bich dong 1000 (1).dgn' → [69, 1000, 1]."""
    return [int(x) for x in re.findall(r'\d+', Path(ten).stem)]


def _ghi_json(path, obj):
    """Ghi qua <tên>.<pid>.tmp rồi đổi tên. Tên tạm theo tiến trình: lượt đọc ngầm và Đọc lại trên
    trang cùng ghi một tờ thì mỗi bên đổi tên file tạm của mình — trước 29/10/2026 tên chung, bên sau FileNotFoundError, cả lượt chết."""
    tmp = Path(f'{path}.{os.getpid()}.tmp')
    tmp.write_text(json.dumps(obj, ensure_ascii=False), encoding='utf-8')
    os.replace(tmp, path)


def la_luoi(pts, buoc=100.0, dung_sai=0.001):
    """Đoạn lưới km (thẳng đứng/ngang, tọa độ tròn 100 m) — không phải ranh thửa, nếu để sẽ cắt thửa thành mảnh."""
    if len(pts) != 2:
        return False
    (x1, y1), (x2, y2) = pts
    def tron(v):
        return abs(v / buoc - round(v / buoc)) * buoc < dung_sai
    return (abs(x1 - x2) < dung_sai and tron(x1)) or (abs(y1 - y2) < dung_sai and tron(y1))


DAI_KY_HIEU = 2.0                     # m: nét ngắn hơn từng này là nét ký hiệu (lúa, cây, hình thoi quanh nhãn, gạch rào)
TY_LE_KY_HIEU = 0.8                   # level có từng này phần nét ngắn (≥ 5 nét) là level ký hiệu, không phải ranh
LEVEL_DONG_MUC = ('25', '26')         # số level đường đồng mức (cái / con) trong bộ Cẩm Lý, nhãn độ cao ở Level 27
DINH_DONG_MUC = 10                    # đường đồng mức: trung vị số đỉnh mỗi nét ≥ từng này (ranh / mép đường cùng số level: 2–5 đỉnh)


def la_net_goc(pts):
    """Nét có đỉnh ở gốc tọa độ (0, 0) — nét lạc (bắt dính nhầm gốc / phần tử thiếu tọa độ khi xuất DXF), không phải ranh: tọa độ VN-2000
    ở Việt Nam không bao giờ gần (0, 0). Để lại thì nó cắt chéo thửa trên đường về gốc và khung bao của nó phủ hàng tỷ ô lưới
    (25/11/2026, Minh Đức tờ 28 / 38 / 53 / 73 / 75)."""
    return any(abs(p[0]) < 1 and abs(p[1]) < 1 for p in pts)


def so_level(ten):
    """'Level 25' / '25' → '25'; tên level không phải số (_0, KHUNGTEN…) → None."""
    m = re.fullmatch(r'\s*(?:level\s*)?(\d+)\s*', ten or '', re.I)
    return m.group(1) if m else None


def level_khong_ranh(doan):
    """Level nào của tờ không phải ranh thửa → {level: lý do}. Mọi level còn lại đều dùng làm ranh (05/11/2026: giữ nguyên hình
    vẽ — thửa không nhãn là thửa chưa quy chủ, không phải rác; trước đó chọn tham lam vài level theo số thửa có nhãn, bỏ sót ranh vẽ ở
    level khác như Level 58 tờ 1 Cẩm Lý). Hai loại bỏ đi, vì đưa vào sẽ cắt thửa thật thành mảnh:
    - ký hiệu: ≥ TY_LE_KY_HIEU nét ngắn hơn DAI_KY_HIEU m (ký hiệu loại đất Level 11, gạch Level 4, hình thoi quanh nhãn);
    - đồng mức: số level trong LEVEL_DONG_MUC và nét nhiều đỉnh (tờ 1 Cẩm Lý: 195 đường đồng mức Level 25/26 cắt 3 thửa rừng).
    Lưới km và khung tờ đã bỏ trước theo hình (la_luoi, khung_to._rectangle_bounds); khung, lưới, bảng vẽ rời bỏ ở bo_net_khung."""
    nhom = defaultdict(list)
    for s in doan:
        nhom[s['level']].append(s['pts'])
    loai = {}
    for lv, ds in nhom.items():
        dai = [sum(math.dist(a, b) for a, b in zip(p, p[1:])) for p in ds]
        if len(ds) >= 5 and sum(d < DAI_KY_HIEU for d in dai) >= TY_LE_KY_HIEU * len(ds):
            loai[lv] = 'ký hiệu'
        elif so_level(lv) in LEVEL_DONG_MUC and sorted(len(p) for p in ds)[len(ds) // 2] >= DINH_DONG_MUC:
            loai[lv] = 'đồng mức'
    return loai


DT_VUN = 1.0                          # m²: đa giác không nhãn nhỏ hơn từng này là mảnh vụn giữa hai nét gần trùng — bỏ
NGUONG_CAT = 3                        # bỏ một level mà thêm từng này thửa khớp diện tích nhãn → level cắt ngang thửa, không phải ranh
KHOP_DT = 0.02                        # thửa "khớp diện tích nhãn": lệch ≤ 2 % (thửa dựng đúng: 98 % lệch < 0,5 %)
LEVEL_RANH_CHUAN = ('10', '23', '31', '32')   # phân lớp bản đồ địa chính: ranh thửa, mép đường giao thông, mép nước, kênh mương
TY_LE_CHUAN = 0.5                     # level chuẩn dựng được ≥ từng này phần số thửa khớp của mọi level → tờ theo phân lớp chuẩn
CANH_KHUNG_TOI_DA = 5000.0            # m: cạnh khung bao (rộng hoặc cao) tối đa của một level / của cả tờ — xem khung_bao_level
DT_TO_TOI_DA = 1000.0                 # ha: tổng diện tích thửa tối đa của một tờ — xem loi_khung_khong_lo


def khung_bao_level(doan):
    """Khung bao của từng level → {level: (rộng m, cao m)}. Guard chống bbox khổng lồ (14/12/2026, Nghĩa Trung tờ 12 = tờ 2 cấp
    167): file DC12-167.dgn dùng level quy hoạch giao thông HTKT_GT_* + level 0 trải 10–18 km, exporter tự chọn lấy mọi level
    làm ranh → 1.217 đa giác, 21.911,7 ha phủ cả xã; sửa tay bằng --level 5 level ranh thật ra 176 thửa, 20,6 ha. Đối chiếu
    313 tờ Việt Yên đã xuất: trừ tờ hỏng đó, tờ thật rộng nhất 2,58 km, cao nhất 1,61 km, tổng diện tích lớn nhất 88,9 ha —
    ngưỡng CANH_KHUNG_TOI_DA = 5 km tách rõ hai nhóm mà vẫn chừa chỗ cho tờ tỉ lệ nhỏ (1:5000 khung ~2,5 km)."""
    bao = {}
    for s in doan:
        for x, y in s['pts']:
            b = bao.setdefault(s['level'], [x, y, x, y])
            b[0], b[1] = min(b[0], x), min(b[1], y)
            b[2], b[3] = max(b[2], x), max(b[3], y)
    return {lv: (b[2] - b[0], b[3] - b[1]) for lv, b in bao.items()}


def loi_khung_khong_lo(thua):
    """Hậu kiểm sau khi dựng thửa → câu lỗi nếu khung bao mọi thửa hoặc tổng diện tích khổng lồ so với một tờ địa chính, '' nếu
    bình thường. Lưới an toàn thứ hai sau guard bỏ level ở xu_ly: bắt cả trường hợp --level chỉ định tay vẫn gồm level quy
    hoạch, hoặc mọi level đều khổng lồ nên guard không bỏ được level nào. Không bỏ thửa nào — JSON vẫn ghi để xem lại, nhưng
    'loi' hiện trên trang Bản đồ / Quản trị và lượt xuất tính là lỗi, không lặng lẽ đưa tờ hỏng lên bản đồ như tờ 167."""
    if not thua:
        return ''
    xs = [p[0] for t in thua for p in t['vn2000']]
    ys = [p[1] for t in thua for p in t['vn2000']]
    rong, cao = max(xs) - min(xs), max(ys) - min(ys)
    tong_ha = sum(t['dien_tich_tinh'] for t in thua) / 10000
    if max(rong, cao) <= CANH_KHUNG_TOI_DA and tong_ha <= DT_TO_TOI_DA:
        return ''
    return (f'Khung bao thửa {rong / 1000:.1f}×{cao / 1000:.1f} km, tổng diện tích {tong_ha:,.1f} ha — khổng lồ so với một tờ '
            f'địa chính (tờ 167 hỏng: 18,1×16,2 km, 21.911,7 ha do level quy hoạch HTKT_GT_* + level 0 bị lấy làm ranh): '
            f'kiểm tra level ranh, xuất lại với --level chỉ gồm level ranh thật')


def loi_trung_so_thua(thua):
    """Hậu kiểm sau khi dựng thửa → câu lỗi nếu một số thửa chiếm đa số tờ, '' nếu bình thường (16/12/2026 #1115:
    Bích Động tờ 100 có 183/194 đa giác cùng so_thua=19, số đúng nằm ở so_khac — tờ hỏng mà vẫn lên bản đồ lặng lẽ).
    Trùng vài thửa là chuyện thường (chỉnh lý, nhãn đặt nhờ) nên chỉ chặn khi ≥20 đa giác và ≥1/2 số đa giác có số
    cùng một số: không tờ thật nào như vậy. Như loi_khung_khong_lo: JSON vẫn ghi để xem lại, 'loi' hiện trên trang
    Bản đồ / Quản trị và lượt xuất tính là lỗi — đọc lại .dgn trên máy quản trị rồi đẩy lại, không sửa tay DB."""
    dem = {}
    for t in thua:
        if t['so_thua'] is not None:
            dem[t['so_thua']] = dem.get(t['so_thua'], 0) + 1
    if not dem:
        return ''
    so, n = max(dem.items(), key=lambda kv: kv[1])
    tong = sum(dem.values())
    if n < 20 or n * 2 < tong:
        return ''
    return (f'{n}/{tong} đa giác cùng số thửa {so} — tờ hỏng (nhãn số tờ cũ / level nhãn sai như Bích Động tờ 100: '
            f'183/194 đa giác cùng số 19): kiểm tra số tờ trong tên file và level nhãn, đọc lại .dgn rồi đẩy lại')


def _khop_dt(t):
    return bool(t['dien_tich']) and abs(t['dien_tich_tinh'] - t['dien_tich']) <= max(1.0, KHOP_DT * t['dien_tich'])


def _thua_khop(thua):
    """Thửa khớp diện tích nhãn → {(số thửa, diện tích tính làm tròn)}: so trước / sau khi thêm một level biết thửa nào dựng thêm,
    thửa nào bị cắt mất."""
    return {(t['so_thua'], round(t['dien_tich_tinh'])) for t in thua if t['so_thua'] is not None and _khop_dt(t)}


def level_nhan_do_cao(texts):
    """Level chữ ghi độ cao (tờ có đường đồng mức) → tập level, bỏ khỏi ghép nhãn — không thì "300" thành số thửa, "429,2" thành
    diện tích (05/11/2026: tờ 1 Cẩm Lý ra thửa 300, 350 thay cho 1, 2, 3). Hai kiểu (≥ 2 nhãn mỗi level):
    - độ cao đường đồng mức: mọi nhãn là số nguyên chia hết cho 25 (Level 27: 250, 300, 350, 400);
    - điểm độ cao: mọi nhãn là số thập phân dấu phẩy một chữ số hoặc dấu chấm đánh dấu điểm (Level 28: "256,9", ".")."""
    nhom = defaultdict(list)
    for t in texts:
        nhom[t['level']].append(' '.join(t['lines']).strip())
    return {lv for lv, ds in nhom.items() if len(ds) >= 2 and (
        all(d.isdigit() and int(d) % 25 == 0 for d in ds)
        or (all(d == '.' or re.fullmatch(r'\d+,\d', d) for d in ds) and any(d != '.' for d in ds)))}


_TONG_SO_THUA = re.compile(r'tổng\s*số\s*thửa\s*:?\s*(\d+)', re.I)


def tong_so_thua_ghi(texts):
    """Số thửa ghi dưới khung tờ ("Tổng số thửa : 37") → int hoặc None — để đối chiếu số thửa đọc được."""
    for t in nhan.decode_texts(texts):
        m = _TONG_SO_THUA.search(unicodedata.normalize('NFC', ' '.join(t['lines'])))
        if m:
            return int(m.group(1))
    return None


def lech_so_ghi(thua, tong):
    """Tách độ lệch giữa số thửa dựng được và "Tổng số thửa" N ghi trên tờ (14/11/2026): số dựng = N − thiếu + số mới + không số + trùng.
    → {'thieu': [số 1…N không có thửa], 'so_moi': [số ngoài 1…N — thường cấp khi chỉnh lý], 'khong_so': int, 'trung': int (thửa dư
    do một số ở nhiều thửa)} hoặc None khi tờ không ghi N. Tờ 124 Cẩm Lý ghi 374, dựng 375: bỏ 6 số khi chỉnh lý, cấp 7 số 375–381 —
    bản đồ đúng, số ghi đã cũ. Thiếu nhiều mà ít số mới (tờ 51: thiếu 72) thường là ranh chưa khép kín."""
    if not tong:
        return None
    dem = defaultdict(int)
    for t in thua:
        if t['so_thua'] is not None:
            dem[t['so_thua']] += 1
    return {'thieu': [s for s in range(1, tong + 1) if s not in dem], 'so_moi': sorted(s for s in dem if not 1 <= s <= tong),
            'khong_so': sum(1 for t in thua if t['so_thua'] is None), 'trung': sum(n - 1 for n in dem.values())}


def mo_ta_lech(tk):
    """Đuôi dòng log của tờ: ', tờ ghi N thửa (thiếu a số, b số mới, c không số, d trùng)' — trang Quản trị đọc lại (ban_do.RE_DUNG_TO)."""
    if not tk.get('tong_so_thua_ghi'):
        return ''
    l = tk.get('lech_so_ghi')
    return f', tờ ghi {tk["tong_so_thua_ghi"]} thửa' + (
        f' (thiếu {len(l["thieu"])} số, {len(l["so_moi"])} số mới, {l["khong_so"]} không số, {l["trung"]} trùng)' if l else '')


TRUC_LAN = 0.3                       # level có từng này phần cạnh đứng / ngang tuyệt đối (≥ 20 cạnh): có khung / lưới / bảng — bỏ các cạnh đó


def _la_truc(a, b):
    return abs(a[0] - b[0]) < 0.01 or abs(a[1] - b[1]) < 0.01


def bo_net_khung(doan, bo_level):
    """Khung tờ, lưới, bảng (ghi chú thửa nhỏ, tọa độ đỉnh, chỉnh lý), sơ đồ phân mảnh, gạch phân số nhãn vẽ bằng cạnh thẳng đứng /
    nằm ngang tuyệt đối (lệch < 1 cm); ranh thửa đo đạc gần như không có cạnh như vậy. Level có ≥ TRUC_LAN cạnh như thế (Cẩm Lý tờ 9
    Level 55: bảng 219 ô, trước đây thành 208 "thửa"; "_0", Level 63: khung + bảng + mép đường) → bỏ riêng các cạnh đó, nét còn lại
    tách thành đoạn; level không còn nét nào ghi vào bo_level 'khung, lưới, bảng'. Không còn bảng thì không cần cắt theo khung tờ —
    thửa vắt mép khung giữ nguyên. → (doan mới, {level: số cạnh bỏ} của level còn nét)."""
    dem = defaultdict(lambda: [0, 0])
    for s in doan:
        if s['level'] not in bo_level:
            for a, b in zip(s['pts'], s['pts'][1:]):
                dem[s['level']][0] += _la_truc(a, b)
                dem[s['level']][1] += 1
    lan = {lv for lv, (truc, n) in dem.items() if n >= 20 and truc >= TRUC_LAN * n}
    moi = []
    for s in doan:
        if s['level'] not in lan:
            moi.append(s)
            continue
        doan_con = [s['pts'][0]]
        for a, b in zip(s['pts'], s['pts'][1:]):
            if _la_truc(a, b):
                if len(doan_con) > 1:
                    moi.append({**s, 'pts': doan_con})
                doan_con = [b]
            else:
                doan_con.append(b)
        if len(doan_con) > 1:
            moi.append({**s, 'pts': doan_con})
    con = {s['level'] for s in moi}
    for lv in lan - con:
        bo_level[lv] = 'khung, lưới, bảng'
    return moi, {lv: dem[lv][0] for lv in sorted(lan & con)}


def xu_ly(raw, so_to, ma_loai_dat, level=None, kinh_tuyen_truc=config.VN2000_KINH_TUYEN_TRUC,
          khung=config.BAN_DO_KHUNG_WGS84, log=lambda s: None, khung_giu=None):
    """
    raw từ doc_dgn.read → dict JSON của tờ (không ghi file). Tách khỏi I/O để test được không cần MicroStation.
    Level ranh, không chỉ định (14/11/2026): level ranh chuẩn LEVEL_RANH_CHUAN (ranh thửa, giao thông, thủy hệ); level khác chỉ thêm
    khi dựng thêm thửa khớp diện tích nhãn mà không cắt hỏng thửa đã khớp, không đẻ mặt không nhãn (thửa chỉnh lý vẽ ở Level 2 / 7 / 8).
    Trước đó dùng MỌI level có nét (05/11/2026): khung trong vẽ bằng 4 nét rời (Level 62 tờ 117 Cẩm Lý) thành "thửa" 49 ha phủ cả tờ,
    ranh khu bao thổ cư / xứ đồng (Level 45, 60) thành thửa 9 ha, cả một tờ khác dán đè (Level 49 tờ 41) chồng lên thửa thật. Tờ không
    theo phân lớp chuẩn (level chuẩn dựng < TY_LE_CHUAN số thửa khớp — Đan Hội-Ở tờ 48–58) vẫn dùng mọi level có nét. Cả hai cách đều
    bỏ level ký hiệu / đồng mức (level_khong_ranh), cạnh khung / lưới / bảng (bo_net_khung), level khung bao khổng lồ nghi quy
    hoạch/toàn xã (khung_bao_level, sự cố tờ 167) và level cắt ngang thửa khớp diện tích nhãn
    (NGUONG_CAT); tách nét tại chỗ cắt chéo; giữ mọi đa giác kể cả không nhãn (thửa chưa quy chủ). Nhãn độ cao (tờ có đồng mức) không
    ghép vào thửa. --level "A+B": chỉ dùng đúng các level đó (không qua guard khung bao, nhưng hậu kiểm loi_khung_khong_lo vẫn báo
    nếu kết quả khổng lồ).
    khung_giu: (khung tờ, [mọi khung tờ]) VN-2000 — chỉ giữ thửa có tâm trong khung và gần tâm khung này nhất (tách từ file tổng).
    Bản vẽ không có đoạn nào làm ranh được (trống, chỉ còn lưới km / khung tờ) → tờ không có thửa, 'loi' nói rõ lý do.
    """
    doan = [s for s in raw['doan'] if not la_luoi(s['pts'])]
    net_goc = sum(1 for s in doan if la_net_goc(s['pts']))
    doan = [s for s in doan if not la_net_goc(s['pts'])]
    # khung tờ (hình chữ nhật lớn) không phải ranh thửa: bỏ để không cắt thửa vắt mép và không tạo "thửa" là cả tờ
    doan = [s for s in doan if khung_to._rectangle_bounds(s['pts']) is None]
    bo_level = {} if level else level_khong_ranh(doan)
    net_khung = {}
    if not level:
        doan, net_khung = bo_net_khung(doan, bo_level)
        # guard bbox khổng lồ: level khung bao > CANH_KHUNG_TOI_DA nghi là level quy hoạch / toàn xã dán kèm (tờ 167), không
        # phải ranh của tờ này → bỏ như level không ranh, ghi lý do vào bo_level. Chỉ bỏ khi còn level ứng viên khác: mọi level
        # đều khổng lồ (file tổng chưa tách khung?) thì giữ nguyên, hậu kiểm loi_khung_khong_lo sẽ báo. --level chỉ định tay
        # là quyết định của người xuất nên không qua guard này.
        bao = khung_bao_level(doan)
        ung_vien = {lv for lv in bao if lv not in bo_level}
        khong_lo = {lv for lv in ung_vien if max(bao[lv]) > CANH_KHUNG_TOI_DA}
        if khong_lo and khong_lo != ung_vien:
            for lv in sorted(khong_lo):
                bo_level[lv] = (f'khung bao {bao[lv][0] / 1000:.1f}×{bao[lv][1] / 1000:.1f} km — nghi level quy hoạch/toàn xã '
                                f'(tờ 167), --level để ép dùng')
            doan = [s for s in doan if s['level'] not in khong_lo]
    do_cao = level_nhan_do_cao(raw['texts']) if 'đồng mức' in bo_level.values() else set()
    texts = [t for t in raw['texts'] if t['level'] not in do_cao]
    tong = tong_so_thua_ghi(raw['texts'])
    co_net = {s['level'] for s in doan if s['kind'] == 'line' or len(s['pts']) >= 3}   # shape hai điểm không làm ranh được
    tap = set(level.split('+')) if level else co_net - set(bo_level)
    if do_cao:
        log(f'  bỏ nhãn độ cao đồng mức ở level {", ".join(sorted(do_cao))}')

    def dung(tap):
        da_giac, tk_hinh = hinh_hoc.build_polygons([s['pts'] for s in doan if s['level'] in tap], split_cut=True)
        thua, tk = ghep.merge_parcels(da_giac, texts, ma_loai_dat, so_to, tong)
        return thua, {**tk_hinh, **tk}, sum(1 for t in thua if t['so_thua'] is not None and _khop_dt(t))

    def khong_so(thua):
        return sum(1 for t in thua if t['so_thua'] is None and t['dien_tich_tinh'] >= DT_VUN)

    thua, tk, khop = dung(tap)
    # phân lớp chuẩn: chỉ level ranh chuẩn; level còn lại (them) xét thêm từng cái sau khi bỏ level cắt ngang
    them = set()
    chuan = {lv for lv in tap if so_level(lv) in LEVEL_RANH_CHUAN} if not level else set()
    if chuan and chuan != tap:
        kq = dung(chuan)
        if kq[2] >= TY_LE_CHUAN * khop:
            them, tap = tap - chuan, set(chuan)
            thua, tk, khop = kq
        else:
            log(f'  tờ không theo phân lớp chuẩn (level ranh 10/23/31/32 chỉ dựng {kq[2]}/{khop} thửa khớp diện tích nhãn): '
                'dùng mọi level có nét')
    # level cắt ngang thửa: bỏ nó thì thêm ≥ NGUONG_CAT thửa khớp diện tích nhãn → không phải ranh thửa (ranh xứ đồng Level 45 tờ
    # 44, đường thẳng 1 km Level 60 tờ 71, lưới ô Level 28 tờ 55). Bỏ từng level một, level làm khớp thêm nhiều nhất trước; vòng sau
    # chỉ thử lại các level vòng trước cũng đạt ngưỡng (thử lại cả tờ mỗi vòng: tờ 113 mất 2 phút).
    thu_lai = sorted(tap) if not level else []
    while len(tap) > 1 and thu_lai:
        thu = [(lv, dung(tap - {lv})) for lv in thu_lai]
        lv, (thua2, tk2, khop2) = max(thu, key=lambda x: x[1][2])
        if khop2 - khop < NGUONG_CAT:
            break
        bo_level[lv] = f'cắt ngang {khop2 - khop} thửa khớp diện tích nhãn'
        tap.discard(lv)
        thu_lai = [l for l, kq in thu if l != lv and kq[2] - khop >= NGUONG_CAT]
        thua, tk, khop = thua2, tk2, khop2
    # level ngoài phân lớp chuẩn: thêm level dựng thêm nhiều thửa khớp diện tích nhãn nhất (trừ thửa khớp bị cắt mất) khi số mất ≤
    # nửa số dựng thêm và mặt không nhãn mới ≤ nửa số khớp thêm (tờ 89 Level 2: thửa tách 120–123, +4 / −0; tờ 80 Level 60: ranh bao
    # thổ cư khép thửa 54 "54 / 94949.8"; tờ 41 Level 49 — một tờ khác dán đè: +123 / −21 nhưng 84 mặt không nhãn → không thêm); vòng
    # sau chỉ thử lại level vòng trước cũng đạt
    thu_lai = sorted(them)
    while thu_lai:
        tot, ks = _thua_khop(thua), khong_so(thua)
        dat = []
        for lv in thu_lai:
            kq = dung(tap | {lv})
            moi = _thua_khop(kq[0])
            duoc, mat = len(moi - tot), len(tot - moi)
            if duoc - mat >= 1 and mat <= duoc / 2 and khong_so(kq[0]) - ks <= (duoc - mat) / 2:
                dat.append((duoc - mat, lv, kq))
        if not dat:
            break
        hon, lv, kq = min(dat, key=lambda x: (-x[0], x[1]))
        tap.add(lv)
        thua, tk, khop = kq
        log(f'  thêm level "{lv}" (ngoài phân lớp chuẩn): thêm {hon} thửa khớp diện tích nhãn')
        thu_lai = [l for _, l, _ in dat if l != lv]
    for lv in them - tap:
        bo_level[lv] = 'ngoài phân lớp ranh chuẩn, không dựng thêm thửa khớp diện tích nhãn'
    if net_khung:
        log('  bỏ cạnh khung / bảng (đứng, ngang tuyệt đối): ' + ', '.join(f'"{lv}" {n}' for lv, n in net_khung.items()))
    if net_goc:
        log(f'  bỏ {net_goc} nét lạc nối về gốc tọa độ (0, 0)')
    if bo_level:
        log('  bỏ level không phải ranh: ' + ', '.join(f'"{lv}" ({ly_do})' for lv, ly_do in sorted(bo_level.items())))
    # mảnh vụn: đa giác không nhãn < DT_VUN m² là khe giữa hai nét gần trùng (ranh vẽ lại ở level khác lệch vài cm), không phải thửa
    vun = sum(1 for t in thua if t['so_thua'] is None and t['dien_tich_tinh'] < DT_VUN)
    thua = [t for t in thua if t['so_thua'] is not None or t['dien_tich_tinh'] >= DT_VUN]
    tk_hinh = {k: tk[k] for k in ('dinh', 'canh', 'canh_cut')}
    tk = {**{k: v for k, v in tk.items() if k not in tk_hinh}, 'so_da_giac': len(thua), 'bo_manh_vun': vun, 'bo_level': bo_level,
          'bo_canh_khung': net_khung, **({'bo_net_goc': net_goc} if net_goc else {}), 'tong_so_thua_ghi': tong}
    level = '+'.join(sorted(tap))
    if khung_giu:
        truoc = len(thua)
        k0, cac_khung = khung_giu
        thua = [t for t in thua if khung_to.belongs_to_frame(hinh_hoc.center(t['vn2000']), k0, cac_khung)]
        tk = {**tk, 'so_da_giac': len(thua), 'co_so_thua': sum(1 for t in thua if t['so_thua'] is not None),
              'bo_ngoai_khung': truoc - len(thua)}
    tk['lech_so_ghi'] = lech_so_ghi(thua, tong)
    log(f'  chọn level "{level}", đang chuyển tọa độ {len(thua)} thửa sang WGS84…')
    for t in thua:
        xs, ys = zip(*t['vn2000'])
        lons, lats = toa_do.vn2000_to_wgs84(xs, ys, kinh_tuyen_truc)
        t['wgs84'] = [(round(lo, 7), round(la, 7)) for lo, la in zip(lons, lats)]
        cx, cy = hinh_hoc.center(t['vn2000'])
        lo, la = toa_do.vn2000_to_wgs84([cx], [cy], kinh_tuyen_truc)
        t['tam'] = (round(lo[0], 7), round(la[0], 7))
    # xứ đồng: tên + ranh vùng (không phải thuộc tính thửa) — chỉ khi có level xứ đồng; tách từ file tổng thì
    # chỉ giữ xứ đồng có tâm trong khung (cùng luật như thửa)
    xu_dong_ds = []
    for e in ghep.field_lines(raw['texts'], raw['doan'], ma_loai_dat):
        if khung_giu and not khung_to.belongs_to_frame(e['tam'], *khung_giu):
            continue
        lo, la = toa_do.vn2000_to_wgs84([e['tam'][0]], [e['tam'][1]], kinh_tuyen_truc)
        ranh = None
        if e['ranh']:
            xs, ys = zip(*e['ranh'])
            lons, lats = toa_do.vn2000_to_wgs84(xs, ys, kinh_tuyen_truc)
            ranh = [(round(x, 7), round(y, 7)) for x, y in zip(lons, lats)]
        xu_dong_ds.append({'ten': e['ten'], 'tam': (round(lo[0], 7), round(la[0], 7)), 'ranh': ranh})
    if xu_dong_ds:
        log(f'  xứ đồng: {len(xu_dong_ds)} vùng')
    loi = ''
    if not co_net:
        loi = ('Bản vẽ không có đoạn nào làm ranh thửa được (đã bỏ lưới km và khung tờ): file .dgn trống hoặc không phải '
               'bản đồ địa chính')
    elif loi_khung_khong_lo(thua):
        loi = loi_khung_khong_lo(thua)
    elif loi_trung_so_thua(thua):
        loi = loi_trung_so_thua(thua)
    elif thua and not toa_do.check_bounds(*thua[0]['tam'], khung):
        loi = (f'Tọa độ WGS84 {thua[0]["tam"]} nằm ngoài khung {khung}: kiểm tra VN2000_KINH_TUYEN_TRUC '
               f'(đang {kinh_tuyen_truc}) trong scripts/config.py')
    return {
        'to': so_to, 'level_ranh': level, 'xuat_luc': datetime.now().isoformat(timespec='seconds'),
        'kinh_tuyen_truc': kinh_tuyen_truc, 'thua': thua, 'xu_dong': xu_dong_ds,
        'thong_ke': {**tk_hinh, **tk}, 'loi': loi,
    }




def _xu_ly_viec(viec):
    """
    Một tờ (chạy trong tiến trình con). viec = dict: raw_path, to, ma_loai_dat, level, khung (hoặc None), cac_khung, nguon,
    to_ung_vien. Tờ tách từ file tổng: nạp raw cả file rồi lấy phần trong khung (nới 100 m) ngay trong tiến trình con.
    """
    raw = json.loads(Path(viec['raw_path']).read_text(encoding='utf-8'))
    khung_giu = None
    if viec['khung']:
        raw = khung_to.split_by_frame(raw, [{'to': viec['to'], 'khung': viec['khung']}])[viec['to']]
        khung_giu = (viec['khung'], viec['cac_khung'])
    kq = xu_ly(raw, viec['to'], viec['ma_loai_dat'], viec['level'], khung_giu=khung_giu)
    kq['nguon'] = viec['nguon']
    kq['sha_nguon'] = viec.get('sha_nguon') or ''
    kq['to_ung_vien'] = viec['to_ung_vien']
    if viec['khung']:
        kq['khung_vn2000'] = list(viec['khung'])
    return viec['to'], kq


def main(argv=None):
    ap = argparse.ArgumentParser(description='Xuất thửa đất từ DGN ra JSON cho trang Bản đồ')
    ap.add_argument('--dgn', nargs='*', help='file .dgn; bỏ trống = mọi .dgn trong dau_vao/ban_do/<bộ>/ của địa bàn (bộ theo --bo)')
    ap.add_argument('--to', type=int, help='số tờ (mặc định: số đầu tiên trong tên file; chỉ dùng khi xuất một file)')
    ap.add_argument('--level', default=config.BAN_DO_LEVEL_RANH, help='level ranh thửa, "A" hoặc "A+B+C" (mặc định tự chọn)')
    ap.add_argument('--bo', default=None, help='bộ bản đồ (thư mục con trong dau_vao/ban_do và ban_do của địa bàn; mặc định: bộ chính trong bo_ban_do.json)')
    ap.add_argument('--out', default=None, help='thư mục ghi JSON (mặc định ban_do/<bộ>/ của địa bàn)')
    config.them_tham_so_dia_ban(ap)
    ap.add_argument('--tu-raw', action='store_true',
                    help='không mở MicroStation: xử lý lại từ <out>/raw/<tờ>.raw.json đã lưu lần xuất trước (đổi quy tắc ghép/level)')
    ap.add_argument('--cach', choices=['dxf', 'com'], default='dxf',
                    help='dxf: MicroStation tự xuất DXF rồi đọc (nhanh, mặc định); com: quét từng phần tử qua COM (chậm, dự phòng)')
    ap.add_argument('--ghi-de', action='store_true',
                    help='file tổng: ghi đè <tờ>.json đã có từ file tờ riêng (mặc định bỏ qua tờ đã có)')
    ap.add_argument('--song-song', type=int, default=max(1, (os.cpu_count() or 2) - 1),
                    help='số tờ dựng thửa cùng lúc (mặc định = số nhân CPU − 1)')
    ap.add_argument('--phien-ms', type=int, default=config.BAN_DO_PHIEN_MS,
                    help=f'số phiên MicroStation ngầm đọc .dgn cùng lúc ở giai đoạn 1 (mặc định {config.BAN_DO_PHIEN_MS}; 1 = tuần tự); '
                         'phiên không mở được (giấy phép, bộ nhớ) thì file của nó tự đọc tuần tự')
    ap.add_argument('--doc-lai', action='store_true',
                    help='đọc lại qua MicroStation cả khi raw/<tờ>.raw.json còn mới hơn file DGN (mặc định dùng lại raw)')
    a = ap.parse_args(argv)
    if not (a.dgn and a.out):
        config.ap_dung_dia_ban(a)
    tm = None
    if not (a.dgn and a.out):
        ma_bo = a.bo or config.doc_bo_ban_do()['chinh'] or config.bo_ban_do_mac_dinh()[0]
        tm = config.thu_muc_bo_ban_do(ma_bo)
    a.out = a.out or str(tm['JSON'])
    files = [Path(f) for f in a.dgn] if a.dgn else sorted(tm['DGN'].glob('*.dgn'))
    if not files:
        print(f'Không có file .dgn nào (đặt vào {tm["DGN"] if tm else "--dgn"} hoặc truyền --dgn)')
        return 1
    if a.to is not None and len(files) > 1:
        print('--to chỉ dùng khi xuất một file')
        return 1
    ma_loai_dat = nhan.land_type_codes_from_json(json.load(open(config.LAND_CODES_JSON, encoding='utf-8')))
    out_dir = Path(a.out)
    raw_dir = out_dir / 'raw'
    raw_dir.mkdir(parents=True, exist_ok=True)
    loi = 0
    viec = []
    da_dat = {}                                       # tờ → file riêng trong đợt này (ưu tiên hơn file tổng)
    n = len(files)
    print(f'GIAI ĐOẠN 1/2: đọc {n} file DGN' + (' từ raw đã lưu' if a.tu_raw else f' qua MicroStation ({max(1, a.phien_ms)} phiên ngầm)'))
    dem = [0]

    def in_dong(f, so_to, ung_vien, them=''):
        dem[0] += 1
        print(f'[{dem[0]}/{n}] [{f.name}] tờ {"?" if so_to is None else so_to} (ứng viên {ung_vien}){them}')

    # ---- 1a. xét từng file: số tờ, raw còn mới hơn DGN thì dùng lại ngay; còn lại xếp hàng đọc qua MicroStation
    can_ms = []                                       # [(f, so_to, ung_vien, raw_path)]
    for f in files:
        ung_vien = so_to_tu_ten(f.name)
        so_to = a.to if a.to is not None else (ung_vien[0] if ung_vien else None)
        # Tên không có số (tong.dgn): có thể là file tổng (khung "TỜ SỐ N") — đọc rồi mới biết (_them_viec); trước 03/11/2026 báo lỗi ngay
        # nên file tổng đặt tên không số không bao giờ được đọc. Dữ liệu thô của nó lưu theo tên file.
        raw_path = raw_dir / (f'{so_to}.raw.json' if so_to is not None else f'_tong_{config.chuan_hoa_ten(f.stem) or "file"}.raw.json')
        dung_raw = a.tu_raw or (not a.doc_lai and raw_path.exists() and raw_path.stat().st_mtime >= f.stat().st_mtime)
        if not dung_raw:
            can_ms.append((f, so_to, ung_vien, raw_path))
            continue
        in_dong(f, so_to, ung_vien)
        if not raw_path.exists():
            print(f'  ✗ chưa có {raw_path} (phải đọc qua MicroStation ít nhất một lần)')
            loi += 1
            continue
        if not a.tu_raw:
            print('  dùng lại dữ liệu thô đã đọc (mới hơn file DGN; --doc-lai để đọc lại)')
        raw = json.loads(raw_path.read_text(encoding='utf-8'))
        loi += _them_viec(a, raw, raw_path, f, so_to, ung_vien, ma_loai_dat, viec, da_dat)

    # ---- 1b. đọc qua MicroStation: K phiên ngầm song song (mỗi phiên một tiến trình con, chia file vòng tròn);
    #          phiên nào không mở được MicroStation (giấy phép, bộ nhớ) thì file của nó đọc tuần tự bằng một phiên ở đây
    if can_ms and not (doc_duoc := doc_dgn.can_read())[0]:       # macOS / thiếu pywin32: một dòng thay vì mỗi file một lỗi
        print(f'✗ {doc_duoc[1]} — {len(can_ms)} file cần đọc qua MicroStation chưa đọc')
        loi += len(can_ms)
        can_ms = []
    con_lai = can_ms
    if can_ms and a.phien_ms > 1 and len(can_ms) > 1:
        con_lai, xong_ms, loi_ms = _doc_song_song(can_ms, a, out_dir, in_dong)
        loi += loi_ms
        for f, so_to, ung_vien, raw_path in xong_ms:
            raw = json.loads(raw_path.read_text(encoding='utf-8'))
            loi += _them_viec(a, raw, raw_path, f, so_to, ung_vien, ma_loai_dat, viec, da_dat)
        if con_lai:
            print(f'  → {len(con_lai)} file còn lại đọc tuần tự bằng một phiên')
    if con_lai:
        phien = None                                  # một MicroStation ẩn cho cả lượt (mở ở file đầu, thoát ở cuối)
        try:
            for f, so_to, ung_vien, raw_path in con_lai:
                in_dong(f, so_to, ung_vien)
                try:
                    if phien is None:
                        phien = doc_dgn.MicroStationSession(pid_dir=out_dir, log=print).__enter__()
                    raw = doc_dgn.read(f, log=print, method=a.cach, pid_dir=out_dir, ms=phien)
                except doc_dgn.MicroStationError as e:
                    print(f'  ✗ {e}')
                    loi += 1
                    continue
                _ghi_json(raw_path, raw)                  # để chạy lại (--tu-raw) không cần MicroStation
                loi += _them_viec(a, raw, raw_path, f, so_to, ung_vien, ma_loai_dat, viec, da_dat)
        finally:
            if phien is not None:
                phien.__exit__(None, None, None)
    return _giai_doan_2(a, viec, da_dat, out_dir, loi)


def _cong_nhan_ms(idx, cac_file, out_dir, cach, q):
    """Tiến trình con: MỘT phiên MicroStation ngầm đọc lần lượt các file được chia, ghi raw, báo từng file qua hàng đợi q.
    Thông điệp: ('loi_phien', idx, lỗi, [file bỏ lại]) khi không mở được MicroStation; ('xong', idx, file, lỗi|None, [dòng log], giây);
    ('het', idx) khi kết thúc. Log MicroStation gom theo file để các phiên không in chen nhau."""
    dong = []
    log = dong.append
    try:
        phien = doc_dgn.MicroStationSession(pid_dir=out_dir, log=log).__enter__()
    except doc_dgn.MicroStationAlreadyOpen:
        # COM đơn thể hiện: không có ustation.exe mới, đối tượng là MicroStation của phiên khác → phiên tự từ chối, không dùng chung
        q.put(('loi_phien', idx, 'MicroStation không mở thêm được cửa sổ riêng (COM đơn thể hiện)', [p for p, _ in cac_file]))
        q.put(('het', idx))
        return
    except doc_dgn.MicroStationError as e:
        q.put(('loi_phien', idx, str(e), [p for p, _ in cac_file]))
        q.put(('het', idx))
        return
    q.put(('san_sang', idx, phien.pid))
    try:
        for path, raw_path in cac_file:
            dong.clear()
            t0 = time.time()
            loi = None
            try:
                raw = doc_dgn.read(Path(path), log=log, method=cach, pid_dir=out_dir, ms=phien)
                _ghi_json(raw_path, raw)
            except doc_dgn.MicroStationError as e:
                loi = str(e)
            except Exception as e:                    # phiên lỗi lạ: báo rồi đọc tiếp file sau, không làm chết cả lượt
                loi = f'{type(e).__name__}: {e}'
            q.put(('xong', idx, path, loi, list(dong), time.time() - t0))
    finally:
        try:
            phien.__exit__(None, None, None)
        except Exception:
            pass
        q.put(('het', idx))


def _doc_song_song(can_ms, a, out_dir, in_dong):
    """Giai đoạn 1 song song: chia can_ms vòng tròn cho K = min(--phien-ms, số file) tiến trình con, mỗi tiến trình một MicroStation ngầm.
    → (file còn lại phải đọc tuần tự: của phiên không mở được / chết giữa chừng, file đã đọc xong, số lỗi)."""
    import multiprocessing as mp
    ctx = mp.get_context('spawn')
    q = ctx.Queue()
    k = min(a.phien_ms, len(can_ms))
    nhom = [can_ms[i::k] for i in range(k)]
    print(f'  {k} phiên MicroStation ngầm, mỗi phiên {", ".join(str(len(nh)) for nh in nhom)} file')
    theo_dd = {str(f): (f, so_to, ung_vien, rp) for f, so_to, ung_vien, rp in can_ms}
    xong, con_lai, that_bai, loi, dang_chay = [], [], set(), 0, 0
    procs, cho_khoi_dong = [], []
    # khởi động phiên LẦN LƯỢT: chờ phiên trước báo 'san_sang' (có ustation.exe riêng) hoặc rút lui rồi mới mở phiên sau,
    # để hai phiên không cùng nhận một cửa sổ MicroStation vừa sinh
    for i, nh in enumerate(nhom, 1):
        p = ctx.Process(target=_cong_nhan_ms, args=(i, [(str(f), str(rp)) for f, _, _, rp in nh], str(out_dir), a.cach, q), daemon=True)
        p.start()
        procs.append(p)
        dang_chay += 1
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
            cho_khoi_dong.append(msg)           # 'loi_phien'/'het'/'xong' đến sớm → xử lý ở vòng dưới
            if msg[0] == 'het':
                break
    while dang_chay:
        if cho_khoi_dong:
            msg = cho_khoi_dong.pop(0)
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
            _, idx, e, bo_lai = msg
            print(f'  phiên {idx} rút lui: {e} → {len(bo_lai)} file của phiên này đọc tuần tự sau')
            con_lai += [theo_dd[p] for p in bo_lai]
        elif msg[0] == 'xong':
            _, idx, path, e, dong, giay = msg
            f, so_to, ung_vien, rp = theo_dd[path]
            in_dong(f, so_to, ung_vien, f' — phiên {idx}, {giay:.0f} giây')
            for d in dong:
                print(d)
            if e:
                print(f'  ✗ {e}')
                loi += 1
                that_bai.add(path)
            else:
                xong.append((f, so_to, ung_vien, rp))
        elif msg[0] == 'het':
            dang_chay -= 1
    for p in procs:
        p.join(timeout=30)
    da = {str(x[0]) for x in xong} | {str(x[0]) for x in con_lai} | that_bai
    rot = [theo_dd[p] for p in theo_dd if p not in da]            # phiên chết bất thường, không báo gì
    if rot:
        print(f'  ✗ {len(rot)} file không có kết quả từ phiên song song, đọc tuần tự sau')
        con_lai += rot
    return con_lai, xong, loi


def _sha256(f):
    """sha256 của file .dgn; không còn file (--tu-raw chỉ với dữ liệu thô) → '' (trang so giờ như tờ đọc trước 04/11/2026)."""
    h = hashlib.sha256()
    try:
        with open(f, 'rb') as tep:
            for khoi in iter(lambda: tep.read(1 << 20), b''):
                h.update(khoi)
    except OSError:
        return ''
    return h.hexdigest()


def _them_viec(a, raw, raw_path, f, so_to, ung_vien, ma_loai_dat, viec, da_dat):
    """Một file đã đọc → một việc (tờ riêng) hoặc nhiều việc (file tổng tách theo khung tờ). → số lỗi (1: tên không có số tờ mà file không
    phải file tổng)."""
    if True:
        khung = khung_to.find_sheet_frames(raw) if a.to is None else []
        sha = _sha256(f)                              # ghi vào tờ (sha_nguon): trang Bản đồ so nội dung .dgn, không so giờ sửa
        if len(khung) >= 2:
            print(f'  file tổng: {len(khung)} khung tờ có tiêu đề ({khung[0]["to"]}…{khung[-1]["to"]}, level "{khung[0]["level"]}")')
            cac_khung = [k['khung'] for k in khung]
            for k in khung:
                viec.append({'raw_path': str(raw_path), 'to': k['to'], 'ma_loai_dat': ma_loai_dat, 'level': a.level,
                             'khung': k['khung'], 'cac_khung': cac_khung, 'nguon': f.name, 'sha_nguon': sha, 'to_ung_vien': [k['to']],
                             'tong': True})
        elif so_to is None:
            print('  ✗ không đoán được số tờ: tên file không có số tờ và file không có khung "TỜ SỐ N" của file tổng')
            return 1
        else:
            viec.append({'raw_path': str(raw_path), 'to': so_to, 'ma_loai_dat': ma_loai_dat, 'level': a.level,
                         'khung': None, 'cac_khung': None, 'nguon': f.name, 'sha_nguon': sha, 'to_ung_vien': ung_vien, 'tong': False})
            da_dat[so_to] = f.name
    return 0


def _giai_doan_2(a, viec, da_dat, out_dir, loi):
    loi_gd1 = loi                                     # file không đọc được ở giai đoạn 1: không trừ vào số tờ giai đoạn 2 đã ghi (rà soát T9-904)
    # Tờ tách từ file tổng: bỏ nếu cùng đợt có file riêng, hoặc đã có JSON từ file riêng (trừ --ghi-de)
    chon = []
    for v in viec:
        if v['tong']:
            if v['to'] in da_dat:
                print(f'  tờ {v["to"]} (file tổng): có file riêng "{da_dat[v["to"]]}" trong lần đọc này, bỏ qua')
                continue
            out = out_dir / f'{v["to"]}.json'
            if out.exists() and not a.ghi_de:
                cu = json.loads(out.read_text(encoding='utf-8'))
                if 'khung_vn2000' not in cu:
                    print(f'  tờ {v["to"]} (file tổng): đã có từ file riêng "{cu.get("nguon", "?")}", bỏ qua (dùng --ghi-de để thay)')
                    continue
        chon.append(v)

    # ---- Giai đoạn 2: dựng thửa song song
    print(f'GIAI ĐOẠN 2/2: dựng thửa {len(chon)} tờ, {a.song_song} tiến trình song song…')
    from concurrent.futures import ProcessPoolExecutor, as_completed
    from concurrent.futures.process import BrokenProcessPool
    xong = 0
    roi = []                                          # việc rơi vì pool vỡ (một tiến trình bị hệ thống ngắt, thường thiếu RAM ở tờ lớn) → dựng lại tuần tự
    # không có tờ nào thì không mở pool: tiến trình con thừa, và test giả lập macOS (sys.platform = 'darwin' trên Windows) làm
    # multiprocessing đi nhánh POSIX → ModuleNotFoundError _posixsubprocess (05/11/2026)
    if chon:
        with ProcessPoolExecutor(max_workers=a.song_song) as ex:
            tuong_lai = {ex.submit(_xu_ly_viec, v): v for v in chon}
            for fut in as_completed(tuong_lai):
                v = tuong_lai[fut]
                xong += 1
                try:
                    to_j, kq = fut.result()
                except BrokenProcessPool as e:
                    print(f'  [{xong}/{len(chon)}] tờ {v["to"]} ({v["nguon"]}): pool bị ngắt ({e}); sẽ dựng lại tuần tự')
                    roi.append(v)
                    continue
                except Exception as e:
                    print(f'  [{xong}/{len(chon)}] ✗ tờ {v["to"]} ({v["nguon"]}): {e}')
                    loi += 1
                    continue
                tk = kq['thong_ke']
                print(f'  [{xong}/{len(chon)}] tờ {to_j} ({v["nguon"]}): level "{kq["level_ranh"]}", {tk["so_da_giac"]} thửa, '
                      f'{tk["co_so_thua"]} có số thửa, {tk["canh_cut"]} đoạn cụt bị bỏ, trùng số {tk["trung_so_thua"] or "không"}, '
                      f'{sum(1 for t in kq["thua"] if t["canh_bao"])} cảnh báo'
                      + (f', bỏ {tk["bo_ngoai_khung"]} thửa ngoài khung' if tk.get('bo_ngoai_khung') else '')
                      + (f', bỏ {tk["bo_net_goc"]} nét lạc nối về gốc tọa độ (0, 0)' if tk.get('bo_net_goc') else '')
                      + mo_ta_lech(tk))
                if kq['loi']:
                    print(f'  ✗ {kq["loi"]}')
                    loi += 1
                _ghi_json(out_dir / f'{to_j}.json', kq)
    for i, v in enumerate(roi, 1):
        print(f'  dựng lại tuần tự {i}/{len(roi)}: tờ {v["to"]} ({v["nguon"]})…')
        try:
            to_j, kq = _xu_ly_viec(v)
        except Exception as e:
            print(f'  ✗ tờ {v["to"]} ({v["nguon"]}): {e}')
            loi += 1
            continue
        tk = kq['thong_ke']
        print(f'  tờ {to_j} ({v["nguon"]}): level "{kq["level_ranh"]}", {tk["so_da_giac"]} thửa, {tk["co_so_thua"]} có số thửa'
              + mo_ta_lech(tk) + (f'  ✗ {kq["loi"]}' if kq['loi'] else ''))
        if kq['loi']:
            loi += 1
        _ghi_json(out_dir / f'{to_j}.json', kq)
    print(f'XONG: {len(chon) - (loi - loi_gd1)}/{len(chon)} tờ ghi vào {out_dir}' + (f', {loi} lỗi' if loi else ''))
    return 1 if loi else 0


if __name__ == '__main__':
    sys.exit(main())
