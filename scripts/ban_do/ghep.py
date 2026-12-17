"""
Ghép nhãn chữ vào đa giác thửa và rút ra thuộc tính: số thửa, loại đất, diện tích, tên chủ, địa chỉ.

Mỗi tờ gắn nhãn một kiểu (text node 5 dòng, hoặc text rời ở nhiều level, hoặc cả hai kiểu cũ/mới chồng lên nhau),
nên không dựa vào level mà gom mọi chữ nằm trong đa giác rồi phân loại theo nội dung (ban_do.nhan.phan_loai).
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

_DIA_CHI = re.compile(r'^(thôn|tdp|tổ|khu|phố|xóm|xã|phường|thị trấn|tt\.|ấp|làng)\b', re.I)
_KHONG_PHAI_CHU = re.compile(r'^(đường|đg\.|tl\.?|ql\.?|ao|hồ|mương|rãnh|kênh|sông|ngòi|suối|ngõ|tim đường|sửa ranh|tách thửa|gộp thửa)\b', re.I)
# Tên thôn / xã (để loại khỏi tên xứ đồng): cố ý KHÔNG gồm khu / tổ / phố — tên xứ đồng có thể mở đầu bằng "Khu"
# ("Khu Sau Làng" ở Cẩm Lý). "Xóm" vẫn loại (tên xóm, không phải tên đồng).
_THON = re.compile(r'^(thôn|tdp|xã|phường|thị trấn|tt\.|ấp|làng|xóm)\b', re.I)
# Level mang tên + ranh xứ đồng (phân tích 12/12/2026, docs/phan-tich-level-ban-do-viet-yen.md).
# ĐIỀN SAU khi có bảng phân tích 4 bộ Việt Yên — tập rỗng = chưa trích xứ đồng.
LEVEL_XU_DONG = frozenset()
LECH_DIEN_TICH_M2 = 1.0
LECH_DIEN_TICH_TY_LE = 0.01
GAN_NHAN_DT = 10.0         # m: nhãn diện tích cách số thửa tối đa từng này (cùng level) thì coi là của số đó
KHOP_CHON_SO = 0.02        # đa giác nhiều số: số có diện tích nhãn lệch diện tích tính ≤ 2 % thì chọn số đó
PHAT_NHAN_TREN = 5.0      # m: nhãn diện tích nằm trên số thửa tính xa thêm từng này (bố cục chuẩn: diện tích dưới số)
XA_DAT_NHO = 30.0         # m: nhãn đặt nhờ cách thửa không số (tới mép thửa) tối đa từng này thì xét ghép


def _chon_theo_dien_tich(ung_vien, vi_tri, dt_tinh, level_chu_dao):
    """Đa giác chứa nhiều số thửa cùng ưu tiên → số có nhãn diện tích đi kèm (cùng level, ≤ GAN_NHAN_DT) khớp diện tích tính
    (≤ KHOP_CHON_SO); không số nào khớp → None (giữ cách chọn cũ). 04/11/2026, Cẩm Lý tờ 43: đa giác 342 m² chứa "95 / BCS / 3,5"
    (thửa 3,5 m² không có ranh riêng) và "96 / LUC / 342,5" — trước chọn 95, thửa 96 coi như thiếu (270 số thiếu kiểu này ở 17 tờ).
    Chỉ xét số trên level chủ đạo: số hệ cũ ở level khác cũng có nhãn diện tích khớp (Đan Hội-NN tờ 62: chọn nhầm 6186… thay 1, 2, 3).
    Mỗi nhãn diện tích thuộc về số GẦN NÓ NHẤT (ghép 1–1): số không có nhãn diện tích riêng không mượn của số bên cạnh (tờ 44: đa giác
    685 m² chứa "51 / LUC / 685.4" và "65" không kèm diện tích — trước cả hai cùng nhận 685.4, hòa thì số đầu 65 thắng)."""
    so = [(v, x, y) for v, lv, x, y in vi_tri['so'] if v in ung_vien and lv == level_chu_dao]
    tot = None
    for a, lv2, x2, y2 in vi_tri['dien_tich']:
        if lv2 != level_chu_dao or not a or not so:
            continue
        # nhãn diện tích nằm NGAY DƯỚI số thửa của nó (Cẩm Lý 2 119 thửa: dy −3,3 m / −6,4 m, dx −0,8 m) → số mà nhãn nằm dưới được
        # ưu tiên hơn số mà nhãn nằm trên dù gần hơn (tờ 116: "159.2" dưới "70" 3,4 m, trên "82" 3,2 m)
        d, v = min((math.dist((x, y), (x2, y2)) + (0 if y2 < y else PHAT_NHAN_TREN), v) for v, x, y in so)
        if d <= GAN_NHAN_DT:
            lech = abs(a - dt_tinh) / a
            if lech <= KHOP_CHON_SO and (tot is None or lech < tot[0]):
                tot = (lech, v)
    if tot:
        return tot[1]
    # 16/12/2026 (Hồng Thái tờ 27 = tờ 345): nhãn "246" của thửa nhỏ (leader) nằm trong đa giác CLN 473,5 m² của thửa 249;
    # cặp 249/473,5 ở level khác level chủ đạo nên vòng trên bỏ qua và giữ số đầu 246. Cặp số–diện tích trong CÙNG text node
    # là bằng chứng chắc nhất (không phụ thuộc level/khoảng cách): số nào có diện tích node khớp diện tích tính thì chọn số đó,
    # chỉ khi khớp duy nhất tốt nhất để không đoán khi hai số cùng khớp.
    khop = sorted((abs(a - dt_tinh) / a, v) for v, a in vi_tri.get('cap_node', []) if v in ung_vien and a
                  and abs(a - dt_tinh) / a <= KHOP_CHON_SO)
    if khop and (len(khop) == 1 or khop[0][0] < khop[1][0] or khop[0][1] == khop[1][1]):
        return khop[0][1]
    # Nhãn rời: nới sang cặp số–diện tích cùng level với nhau (không nhất thiết level chủ đạo), vẫn ghép 1–1 theo khoảng cách
    # và chỉ nhận khi một số khớp duy nhất tốt nhất.
    khop = []
    for a, lv2, x2, y2 in vi_tri['dien_tich']:
        cung = [(v, x, y) for v, lv, x, y in vi_tri['so'] if v in ung_vien and lv == lv2]
        if not a or not cung:
            continue
        d, v = min((math.dist((x, y), (x2, y2)) + (0 if y2 < y else PHAT_NHAN_TREN), v) for v, x, y in cung)
        if d <= GAN_NHAN_DT and abs(a - dt_tinh) / a <= KHOP_CHON_SO:
            khop.append((abs(a - dt_tinh) / a, v))
    khop.sort()
    if khop and (len(khop) == 1 or khop[0][0] < khop[1][0] or khop[0][1] == khop[1][1]):
        return khop[0][1]
    return None


def _tim_da_giac(p, da_giac, khung, dien_tich):
    """Đa giác NHỎ NHẤT chứa điểm p: mặt đường / mương bao trùm khối thửa không chạm mép (thuật toán mặt không trừ lỗ) thì nhãn
    trong khối vẫn vào thửa của nó — trước 31/10/2026 lấy đa giác đầu tiên, tờ NN Đan Hội 67 một mặt 50 ha nuốt 400 số."""
    chua = [i for i, pts in enumerate(da_giac)
            if khung[i][0] <= p[0] <= khung[i][2] and khung[i][1] <= p[1] <= khung[i][3] and hinh_hoc.diem_trong_da_giac(p, pts)]
    return min(chua, key=dien_tich.__getitem__) if chua else None


def _cach_thua(p, pts):
    """Khoảng cách từ điểm p tới thửa (0 nếu nằm trong)."""
    if hinh_hoc.diem_trong_da_giac(p, pts):
        return 0.0
    return min(hinh_hoc._khoang_cach_doan(p, a, b)[0] for a, b in zip(pts, pts[1:] + pts[:1]))


def _ghep_nhan_dat_nho(thua, nhan_so, nhan_dt, level_chu_dao, so_to):
    """Thửa nhỏ có nhãn đặt nhờ (14/11/2026): nhãn số thửa nằm trong thửa bên cạnh (đã có số khác) hoặc ngoài mọi thửa, còn thửa của
    nó không có nhãn → "không số". Cẩm Lý tờ 25 dựng đủ 938 = 938 thửa ghi trên tờ mà thiếu 68 số, đúng 66 thửa không số. Ghép số
    chưa thửa nào mang (level chủ đạo, khác số tờ) có diện tích đi kèm — dòng sau của text node, hoặc nhãn diện tích cùng level gần nhất
    ≤ GAN_NHAN_DT (ưu tiên nằm dưới số) — với thửa không số cách nhãn ≤ XA_DAT_NHO mà diện tích tính khớp diện tích nhãn ≤ KHOP_CHON_SO;
    nhiều cặp thì cặp gần nhất trước, mỗi số / thửa một lần. Thửa ghép được ghi cảnh báo để người dùng biết số là suy ra. → số thửa ghép."""
    if level_chu_dao is None:
        return 0
    da_co = {t['so_thua'] for t in thua if t['so_thua'] is not None}
    trong = [i for i, t in enumerate(thua) if t['so_thua'] is None]
    if not trong:
        return 0
    cap = []
    dt_level = [d for d in nhan_dt if d[1] == level_chu_dao]
    for k, n in enumerate(nhan_so):
        if n['level'] != level_chu_dao or n['so'] in da_co or n['so'] in (0, so_to):
            continue
        a = n.get('dien_tich')
        if a is None:
            gan = [(math.dist((n['x'], n['y']), (x, y)) + (0 if y < n['y'] else PHAT_NHAN_TREN), v) for v, lv, x, y in dt_level]
            a = min(gan)[1] if gan and min(gan)[0] <= GAN_NHAN_DT else None
        if not a:
            continue
        for i in trong:
            t = thua[i]
            if abs(t['dien_tich_tinh'] - a) <= max(LECH_DIEN_TICH_M2, KHOP_CHON_SO * a):
                d = _cach_thua((n['x'], n['y']), t['vn2000'])
                if d <= XA_DAT_NHO:
                    cap.append((d, k, i, a))
    dung_so, dung_thua, n_ghep = set(), set(), 0
    for d, k, i, a in sorted(cap):
        n = nhan_so[k]
        if n['so'] in dung_so or i in dung_thua:
            continue
        dung_so.add(n['so'])
        dung_thua.add(i)
        t = thua[i]
        t['so_thua'], t['dien_tich'] = n['so'], a
        t['ma_loai_dat'] = t['ma_loai_dat'] or n.get('loai_dat', '')
        t['canh_bao'] = '; '.join(filter(None, [c for c in t['canh_bao'].split('; ')
                                                if c != 'không có số thửa' and not c.startswith('diện tích nhãn')]
                                       + [f'số thửa lấy từ nhãn đặt ngoài thửa (cách {d:.0f} m)' if d else '']))
        n_ghep += 1
    # số đã về thửa của nó: bỏ khỏi số khác / cảnh báo "nhiều số thửa" của thửa chứa nhãn
    for t in thua:
        if dung_so & set(t['so_khac']):
            t['so_khac'] = [v for v in t['so_khac'] if v not in dung_so]
            canh_bao = []
            for c in t['canh_bao'].split('; ') if t['canh_bao'] else []:
                for dau_cau in ('nhiều số thửa trong một thửa: ', 'nhiều số thửa chưa chọn được theo diện tích: '):
                    if c.startswith(dau_cau):
                        con = [v for v in _so_trong(c) if v not in dung_so]
                        c = f'{dau_cau}{con}' if len(con) > 1 else ''
                        break
                canh_bao.append(c)
            t['canh_bao'] = '; '.join(filter(None, canh_bao))
    return n_ghep


def _so_trong(c):
    """'nhiều số thửa trong một thửa: [3, 5]' → [3, 5]."""
    return [int(v) for v in re.findall(r'\d+', c.split(':', 1)[1])]


def ghep(da_giac, texts, ma_loai_dat, so_to=None, tong_so_thua=None):
    """
    da_giac: [[(x, y), ...]]; texts: [{'level', 'lines', 'x', 'y'}]; ma_loai_dat: tập mã hợp lệ; so_to: số tờ (để loại);
    tong_so_thua: "Tổng số thửa" ghi dưới khung tờ — chọn level chủ đạo chỉ đếm số ≤ từng này (số hiện hành đánh 1…N theo tờ).
    → (thua: [dict], thong_ke: dict). Mỗi thửa: so_thua, so_khac, ma_loai_dat, dien_tich, dien_tich_tinh, chu, dia_chi,
      ghi_chu, vn2000, canh_bao (chuỗi, '' nếu ổn).
    """
    khung = [hinh_hoc.khung_bao(p) for p in da_giac]
    dt = [abs(hinh_hoc.dien_tich(p)) for p in da_giac]
    gom = [defaultdict(list) for _ in da_giac]     # mỗi đa giác: loại → [(giá trị, level, là dòng đầu text node)]
    vi_tri = [defaultdict(list) for _ in da_giac]  # mỗi đa giác: 'so' / 'dien_tich' → [(giá trị, level, x, y)]
    nhan_ngoai = Counter()
    nhan_so, nhan_dt = [], []                      # mọi nhãn số thửa / diện tích của tờ, cả ngoài đa giác (_ghep_nhan_dat_nho)
    texts = nhan.giai_ma_texts(texts)
    # Số tờ CŨ đứng đầu node kiểu cũ [tờ cũ, thửa, …] khi số tờ xuất (so_to, lấy từ tên file) là số tờ MỚI:
    # Bích Động tờ 100 (dc100-19.dgn, rà soát 16/12/2026 #1115) có 183/194 đa giác cùng so_thua=19 — đúng số
    # thứ hai trong tên file. Đầu node lặp lại ở đa số node mà dòng hai gần như không trùng nhau thì đầu node
    # là số tờ (số thửa không lặp kiểu đó), bỏ như số tờ kể cả khi khác so_to. Ngưỡng cao để không đoán:
    # ≥10 node, ≥1/2 số node hai dòng đầu là số, ≥80 % dòng hai khác nhau.
    cap_dau = [(p[0][1], p[1][1]) for t in texts
               if len(p := [nhan.phan_loai(d, ma_loai_dat) for d in nhan.tach_dong(t['lines'])]) > 1
               and p[0][0] == p[1][0] == 'so']
    so_to_cu = None
    if cap_dau:
        dau, n_dau = Counter(d for d, _ in cap_dau).most_common(1)[0]
        hai = [h for d, h in cap_dau if d == dau]
        if n_dau >= 10 and n_dau * 2 >= len(cap_dau) and len(set(hai)) * 5 >= n_dau * 4:
            so_to_cu = dau
    for t in texts:
        i = _tim_da_giac((t['x'], t['y']), da_giac, khung, dt)
        dong = [unicodedata.normalize('NFC', d) for d in nhan.tach_dong(t['lines'])]   # nhãn DGN Unicode có thể lưu dấu rời
        # Nhãn nhiều dòng: gCadas [thửa, diện tích, loại đất, chủ, địa chỉ] hoặc kiểu cũ [tờ, thửa, loại đất, chủ, địa chỉ]
        # hoặc phân số "thửa/diện tích". Dòng đầu trùng số tờ (và còn dòng sau) là số tờ → bỏ; dòng đầu còn lại là số thửa
        # (kể cả khi trùng số tờ); số nguyên ngay sau số thửa là diện tích làm tròn.
        la_node = len(t['lines']) > 1 or len(dong) > 1
        phan_loai = [nhan.phan_loai(d, ma_loai_dat) for d in dong]
        if la_node and len(phan_loai) > 1 and phan_loai[0][0] == 'so' and phan_loai[0][1] in (so_to, so_to_cu) \
                and phan_loai[1][0] == 'so':
            phan_loai = phan_loai[1:]
        if i is None and (len(t['lines']) > 1 or any(loai == 'so' for loai, _ in phan_loai)):
            nhan_ngoai[t['level']] += 1
        truoc = None
        cua_node = {}                              # diện tích / loại đất trong cùng text node với số thửa ở dòng đầu
        for j, (loai, gia_tri) in enumerate(phan_loai):
            if loai == 'so' and j == 1 and truoc == 'so':
                loai, gia_tri = 'dien_tich', float(gia_tri)
            if loai and i is not None:
                gom[i][loai].append((gia_tri, t['level'], la_node and j == 0))
                if loai in ('so', 'dien_tich'):
                    vi_tri[i][loai].append((gia_tri, t['level'], t['x'], t['y']))
            if loai == 'dien_tich' and j > 0:
                cua_node.setdefault('dien_tich', gia_tri)
            elif loai == 'loai_dat' and j > 0:
                cua_node.setdefault('loai_dat', gia_tri)
            truoc = loai
        if i is not None and phan_loai and phan_loai[0][0] == 'so' and phan_loai[0][1] and cua_node.get('dien_tich'):
            vi_tri[i]['cap_node'].append((phan_loai[0][1], cua_node['dien_tich']))
        if phan_loai and phan_loai[0] != ('so', 0) and phan_loai[0][0] == 'so':
            nhan_so.append({'so': phan_loai[0][1], 'level': t['level'], 'x': t['x'], 'y': t['y'], 'i': i, **cua_node})
        elif phan_loai and phan_loai[0][0] == 'dien_tich' and not la_node:
            nhan_dt.append((phan_loai[0][1], t['level'], t['x'], t['y']))
    dem_level = Counter()
    so_cua = defaultdict(list)
    for g in gom:
        # tờ ghi tổng số thửa N: số hệ cũ (đánh cả xã, 4 000+) không tính — đa giác dựng từ mọi level chứa nhiều số cũ hơn số hiện
        # hành (Cẩm Lý tờ 30 05/11/2026: 2 606 số cũ Level 5, 762 số mới Level 13 → chọn nhầm Level 5)
        for lv in {lv for v, lv, _ in g['so'] if v not in (0, so_to, so_to_cu) and (not tong_so_thua or v <= tong_so_thua)}:
            dem_level[lv] += 1
        for v, lv, _ in g['so']:
            so_cua[lv].append(v)
    # Hòa số đa giác (mỗi đa giác có cả số hệ cũ lẫn số hiện hành) → level có số nhỏ hơn (trung vị): số hiện hành đánh từ 1 theo
    # tờ, số hệ cũ đánh cả xã (6000+). Trước 04/11/2026 hòa thì theo thứ tự duyệt tập hợp — đổi giữa các lần chạy (tờ 94 Cẩm Lý).
    level_chu_dao = min(dem_level, key=lambda lv: (-dem_level[lv], sorted(so_cua[lv])[len(so_cua[lv]) // 2], lv)) if dem_level else None

    thua = []
    for pts, g, vt in zip(da_giac, gom, vi_tri):
        dt_tinh = abs(hinh_hoc.dien_tich(pts))
        canh_bao = []
        so = g['so']
        # số thửa đánh từ 1: nhãn "0" (Minh Đức tờ 48 = 278, rà soát #1115: 278_0 → đúng 276) không phải số thửa
        uu_tien = [v for v, lv, dau in so if dau and v]
        if not uu_tien:
            khac_to = [v for v, lv, dau in so if v not in (0, so_to, so_to_cu)]
            # số trùng số tờ chỉ là số thửa khi đa giác không còn số nào khác (tờ 1 Cẩm Lý: thửa 1 — trước 05/11/2026 thửa không số)
            uu_tien = [v for v, lv, dau in so if lv == level_chu_dao and v in khac_to] or khac_to or [v for v, lv, dau in so if v]
        so_thua = uu_tien[0] if uu_tien else None
        # ứng viên chọn theo diện tích gồm cả số trên level chủ đạo: khối chữ nhiều dòng của thửa tí hon đặt trong thửa bên cạnh
        # chiếm ưu tiên "dòng đầu" (tờ 44: khối "65 / 8.6 / BCS" trong thửa "51 / 685.4" 685 m²)
        chon = set(uu_tien) | {v for v, lv, dau in so if lv == level_chu_dao and v not in (0, so_to, so_to_cu)}
        chon_dt = _chon_theo_dien_tich(chon, vt, dt_tinh, level_chu_dao) if len(chon) > 1 else None
        if chon_dt is not None:
            so_thua = chon_dt
        so_khac = sorted({v for v, lv, dau in so if v != so_thua and v not in (0, so_to, so_to_cu)})
        if so_thua is None:
            canh_bao.append('không có số thửa')
        elif len(chon) > 1 and chon_dt is None:
            # kiểm tra sau import: nhiều số mà diện tích không chọn được → số đang gán có thể là nhãn đặt nhờ của thửa bên cạnh
            canh_bao.append(f'nhiều số thửa chưa chọn được theo diện tích: {sorted(chon)}')
        elif len(set(uu_tien)) > 1:
            canh_bao.append(f'nhiều số thửa trong một thửa: {sorted(set(uu_tien))}')
        dts = [v for v, lv, dau in g['dien_tich']]
        dien_tich = min(dts, key=lambda v: abs(v - dt_tinh)) if dts else None
        if dien_tich is not None:
            lech = abs(dien_tich - dt_tinh)
            if lech > LECH_DIEN_TICH_M2 and lech > LECH_DIEN_TICH_TY_LE * max(dien_tich, dt_tinh):
                canh_bao.append(f'diện tích nhãn {dien_tich} khác diện tích tính {dt_tinh:.1f}')
        lds = []
        for v, lv, dau in g['loai_dat']:
            if v not in lds:
                lds.append(v)
        if len(lds) > 1:
            canh_bao.append(f'nhiều loại đất: {lds}')
        chu, dia_chi, ghi_chu = '', '', []
        for v, lv, dau in g['ten']:
            if _DIA_CHI.match(v):
                dia_chi = dia_chi or v
            elif not chu and not re.search(r'\d', v) and not _KHONG_PHAI_CHU.match(v) and ' ' in v.strip():
                chu = v
            else:
                ghi_chu.append(v)
        thua.append({
            'so_thua': so_thua, 'so_khac': so_khac, 'ma_loai_dat': lds[0] if lds else '', 'dien_tich': dien_tich,
            'dien_tich_tinh': round(dt_tinh, 1), 'chu': chu, 'dia_chi': dia_chi, 'ghi_chu': '; '.join(ghi_chu),
            'vn2000': [(round(x, 3), round(y, 3)) for x, y in pts], 'canh_bao': '; '.join(canh_bao),
        })
    dat_nho = _ghep_nhan_dat_nho(thua, nhan_so, nhan_dt, level_chu_dao, so_to)
    dem_so = Counter(t['so_thua'] for t in thua if t['so_thua'] is not None)
    trung = sorted(s for s, n in dem_so.items() if n > 1)
    for t in thua:
        if t['so_thua'] in trung:
            t['canh_bao'] = '; '.join(filter(None, [t['canh_bao'], f'trùng số thửa {t["so_thua"]}']))
    thong_ke = {
        'so_da_giac': len(da_giac),
        'co_so_thua': sum(1 for t in thua if t['so_thua'] is not None),
        'trung_so_thua': trung,
        'nhan_ngoai_da_giac': dict(nhan_ngoai),
        'level_so_thua': level_chu_dao,
        'ghep_nhan_dat_nho': dat_nho,
        **({'so_to_cu_trong_node': so_to_cu} if so_to_cu is not None and so_to_cu != so_to else {}),
    }
    return thua, thong_ke


def _so_level(ten):
    """'Level 45' / '45' → '45'; tên level không phải số → tên đã strip (như xuat_ban_do.so_level)."""
    m = re.fullmatch(r'\s*(?:level\s*)?(\d+)\s*', ten or '', re.I)
    return m.group(1) if m else (ten or '').strip()


def xu_dong(texts, doan, ma_loai_dat, level_xu_dong=None):
    """Chữ + ranh xứ đồng của tờ → [{'ten', 'tam', 'ranh'}] (tọa độ VN-2000; xu_ly đổi sang WGS84).
    texts: [{'level', 'lines', 'x', 'y'}] (đã Unicode qua nhan.giai_ma_texts); doan: [{'level', 'kind', 'pts'}];
    level_xu_dong: tập tên level mang tên + ranh xứ đồng (so theo số level, 'Level 45' = '45'); None = LEVEL_XU_DONG.
    - Tên: chữ trên level xứ đồng, phân loại 'ten' (có chữ cái); bỏ số / diện tích / mã đất / tên thôn / tên
      đường-mương. Tên xứ đồng là tên vùng, thường nằm ngoài đa giác thửa nên ghep() đã bỏ — ở đây xét riêng.
    - Ranh: đa giác dựng từ nét trên level xứ đồng (hinh_hoc.dung_da_giac); tên nào có điểm chèn trong đa giác
      nào thì gắn ranh đó; không đa giác nào chứa thì ranh None (chỉ có tên + tâm).
    - Gom theo (tên, ranh): cùng tên trong một vùng → một mục (tam = điểm chèn đầu tiên); cùng tên ở hai
      vùng rời nhau → hai mục. Sắp xếp theo (tên, tam) để hai bản ra cùng thứ tự.
    """
    if level_xu_dong is None:
        level_xu_dong = LEVEL_XU_DONG
    lv_xd = {_so_level(lv) for lv in level_xu_dong}
    if not lv_xd:
        return []
    ten_ds = []
    for t in nhan.giai_ma_texts(texts):
        if _so_level(t['level']) not in lv_xd:
            continue
        dong = [unicodedata.normalize('NFC', d) for d in nhan.tach_dong(t['lines'])]
        ten = ' '.join(dong).strip()
        if not ten:
            continue
        loai, _ = nhan.phan_loai(ten, ma_loai_dat)
        if loai != 'ten' or _THON.match(ten) or _KHONG_PHAI_CHU.match(ten):
            continue
        ten_ds.append((ten, t['x'], t['y']))
    net = [s['pts'] for s in doan if _so_level(s['level']) in lv_xd and len(s['pts']) >= 2]
    da_giac = hinh_hoc.dung_da_giac(net, tach_cat=True)[0] if net else []
    khung = [hinh_hoc.khung_bao(p) for p in da_giac]
    dt = [abs(hinh_hoc.dien_tich(p)) for p in da_giac]
    gom = {}
    for ten, x, y in ten_ds:
        i = _tim_da_giac((x, y), da_giac, khung, dt)
        k = (ten, i)
        if k not in gom:
            gom[k] = {'ten': ten, 'tam': (x, y), 'ranh': da_giac[i] if i is not None else None}
    return sorted(gom.values(), key=lambda e: (e['ten'], e['tam'][0], e['tam'][1]))
