"""
Xuất thửa đất từ bản đồ địa chính DGN (MicroStation V8) ra JSON cho trang Bản đồ.

Cách làm: MicroStation V8i chạy ngầm (COM; giai đoạn 1 mở --phien-ms phiên song song, mặc định 3, mỗi phiên một tiến trình con) đọc đoạn ranh giới + nhãn chữ → dựng đa giác thửa từ mạng ranh (level ranh
tự chọn = level dựng được nhiều thửa có số nhất, bỏ hình ký hiệu quanh nhãn; hoặc --level) → ghép nhãn trong từng đa giác thành số thửa / loại đất / diện tích /
chủ / địa chỉ (chữ TCVN3 chuyển sang Unicode) → chuyển VN-2000 sang WGS84 → ghi data/<địa bàn>/ban_do/<bộ>/<tờ>.json.

Dùng (<bộ> = bộ bản đồ, thư mục con trong dau_vao/ban_do/ và ban_do/ của địa bàn, ví dụ truoc_quy_hoach; bỏ --bo = bộ chính
trong bo_ban_do.json — tờ ghi vào bộ theo --bo, không theo thư mục của file --dgn):
  python -X utf8 scripts/xuat_ban_do.py --dgn "data/<địa bàn>/dau_vao/ban_do/<bộ>/DC81.dgn" [--bo <bộ>] [--to 81] [--level "Level 10"]
  python -X utf8 scripts/xuat_ban_do.py [--bo <bộ>]     # mọi .dgn trong data/<địa bàn>/dau_vao/ban_do/<bộ>/
Số tờ mặc định = số đầu tiên trong tên file (DC81.dgn → 81, dc85-4.dgn → 85); tên dạng "dc85-4" có hai số → ghi cả hai
vào JSON (to_ung_vien) để trang Bản đồ cho chọn lại. JSON tờ ghi sha256 của .dgn lúc đọc (sha_nguon): trang Bản đồ so nội dung
để báo "Cần đọc lại", không so giờ sửa (chép / kéo dữ liệu về máy đổi giờ sửa mà không đổi file).
Chế độ kho Drive: chạy qua bộ chạy (chay_tren_kho.py --buoc ban_do -- xuat_ban_do.py --bo <bộ> …) — .dgn kéo về vùng tạm, tờ đẩy
lên kho. Tờ và raw ghi qua file .tmp rồi đổi tên: bị Hủy giữa chừng không để lại file cụt.
"""

import argparse
import hashlib
import json
import os
import queue
import re
import sys
import time
from collections import Counter
from datetime import datetime

from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config  # noqa: E402
from ban_do import doc_dgn, ghep, hinh_hoc, khung_to, nhan, toa_do  # noqa: E402


def so_to_tu_ten(ten):
    """'DC81.dgn' → [81]; 'dc85-4.dgn' → [85, 4]; 'DC69 bich dong 1000 (1).dgn' → [69, 1000, 1]."""
    return [int(x) for x in re.findall(r'\d+', Path(ten).stem)]


def _ghi_json(path, obj):
    """Ghi qua <tên>.<pid>.tmp rồi đổi tên (bộ chạy kho không đẩy file .tmp). Tên tạm theo tiến trình: lượt đọc ngầm và Đọc lại trên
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


def cac_level_ung_vien(doan, toi_da=8, it_nhat=20):
    """Các level nhiều đoạn nhất (ứng viên ranh thửa), nhiều đoạn trước."""
    dem = Counter(s['level'] for s in doan if s['kind'] == 'line' or len(s['pts']) >= 3)
    return [lv for lv, n in dem.most_common(toi_da) if n >= it_nhat] or [lv for lv, n in dem.most_common(1)]


TY_LE_KY_HIEU = 0.1                   # đa giác nhỏ hơn từng này lần diện tích ghi trên nhãn của nó: ký hiệu quanh nhãn, không phải thửa


def _ky_hieu(t):
    return bool(t['dien_tich']) and t['dien_tich_tinh'] < TY_LE_KY_HIEU * t['dien_tich']


def _diem(thua, tk):
    """Điểm = số thửa duy nhất − 0,3 × đa giác không nhãn − 1 × thửa trùng số (so với sổ theo dõi trên 3 tờ khó 92/117/153,
    công thức này chọn đúng level khớp sổ nhất; chỉ đếm "có số thửa" thì chọn nhầm lưới/khung). Đa giác có số thửa mà diện tích
    tính nhỏ hơn TY_LE_KY_HIEU × diện tích nhãn của nó tính như đa giác không nhãn: đó là ký hiệu vẽ quanh nhãn, không phải ranh
    (tờ NN Đan Hội 64/66/70/71: hình thoi 0,8 m² quanh mỗi số thửa ở Level 11 — mỗi hình chứa đúng một số nên trước 31/10/2026
    level đó điểm cao nhất, trang Bản đồ hiện toàn hình thoi tí hon thay cho thửa). → (điểm, số thửa duy nhất, số đa giác ký hiệu)."""
    co_so = [t['so_thua'] for t in thua if t['so_thua'] is not None and not _ky_hieu(t)]
    duy_nhat = len(set(co_so))
    return (duy_nhat - 0.3 * (tk['so_da_giac'] - len(co_so)) - 1.0 * (len(co_so) - duy_nhat), duy_nhat,
            tk['co_so_thua'] - len(co_so))


KHOP_DT = 0.02                        # thửa bổ sung: diện tích tính lệch diện tích nhãn tối đa (thửa dựng đúng: 98 % lệch < 0,5 %)


def _khop_dt(t):
    return bool(t['dien_tich']) and abs(t['dien_tich_tinh'] - t['dien_tich']) <= max(1.0, KHOP_DT * t['dien_tich'])


def _trong(t, p):
    return hinh_hoc.diem_trong_da_giac(hinh_hoc.tam(t['vn2000']), p['vn2000'])


def _so_cung_level(texts, level_so):
    """Số thửa (nhãn một dòng toàn chữ số) trên level nhãn số thửa của tờ — để phân biệt thửa gộp thật (hai số cùng hệ) với số
    hệ cũ / số khác level rơi vào so_khac (Cẩm Lý tờ 13: số thửa Level 13, số cũ 7209… Level 5)."""
    return {int(t['lines'][0].strip()) for t in nhan.giai_ma_texts([t for t in texts if t.get('level') == level_so])
            if len(t['lines']) == 1 and (t['lines'][0] or '').strip().isdigit()}


def _bo_sung(thua, tap, ung_vien, thu, log, so_he):
    """Bổ sung thửa thiếu sau khi đã chọn level ranh (04/11/2026, Cẩm Lý: 22 % số thửa trên nhãn không dựng được — ranh của thửa
    giao thông / thủy lợi / thửa sát mương vẽ ở level khác: Level 25/26/31/60, mà thêm cả level thì sinh hàng trăm mảnh không nhãn,
    điểm _diem giảm nên tham lam không chọn). Dựng lại với level đã chọn + từng level ứng viên còn lại (rồi + tất cả) và chỉ lấy
    thửa có số khớp diện tích nhãn (≤ KHOP_DT): (1) số chưa có thửa nào → thêm nếu không đè thửa có số đã có; (2) thửa đang gộp
    nhiều số (so_khac) → thay bằng các mảnh tách được nếu mọi mảnh đều khớp diện tích. Mảnh không nhãn, mảnh lệch diện tích bỏ
    qua — bản đồ không thêm rác. Đa giác không nhãn cũ nằm gọn trong thửa bổ sung bị bỏ. so_he: số thửa cùng level nhãn
    (_so_cung_level) — chỉ chúng trong so_khac mới là gộp; số hệ cũ / level khác trong so_khac không chặn. → (thửa, thêm, tách)."""
    def gop_that(t):
        return [s for s in t.get('so_khac') or [] if s in so_he]
    co_so = {t['so_thua'] for t in thua if t['so_thua'] is not None}
    gop = [t for t in thua if t['so_thua'] is not None and gop_that(t)]
    them = [lv for lv in ung_vien if lv not in tap]
    if not them:
        return thua, 0, 0
    tot, to_hop = {}, {}                              # số → thửa khớp diện tích (tổ hợp ít level thêm trước), số → tổ hợp
    for i, c in enumerate([tap | {lv} for lv in them] + ([tap | set(them)] if len(them) > 1 else [])):
        for t in thu(c)[4]:
            if t['so_thua'] is not None and not gop_that(t) and t['so_thua'] not in tot and _khop_dt(t):
                tot[t['so_thua']] = t
                to_hop[t['so_thua']] = i
    giu = list(thua)
    tach = 0
    for p in gop:                                     # (2) tách thửa gộp
        so = [p['so_thua'], *gop_that(p)]
        manh = [tot.get(s) for s in so]
        if all(m is not None and _trong(m, p) for m in manh):
            giu.remove(p)
            giu += manh
            co_so |= set(so)
            tach += 1
    co_nhan = [t for t in giu if t['so_thua'] is not None]
    moi = []
    for s, t in tot.items():                          # (1) số chưa có thửa
        if s in co_so:
            continue
        # thửa cùng một tổ hợp là các mặt của cùng đồ thị phẳng, không chồng nhau — không so (thửa lọt trong thửa khác như đảo:
        # tâm thửa đảo nằm trong vòng ngoài thửa bao, phép thử tâm báo nhầm là đè; tờ 13: thửa 22 trong thửa 26)
        if any(_trong(t, p) or _trong(p, t) for p in co_nhan + [m for m in moi if to_hop[m['so_thua']] != to_hop[s]]):
            continue
        moi.append(t)
    if moi:
        giu = [t for t in giu if t['so_thua'] is not None or not any(_trong(t, m) for m in moi)] + moi
    if moi or tach:
        log(f'  bổ sung {len(moi)} thửa, tách {tach} thửa gộp (ranh ở level khác, khớp diện tích nhãn)')
    return giu, len(moi), tach


def xu_ly(raw, so_to, ma_loai_dat, level=None, kinh_tuyen_truc=config.VN2000_KINH_TUYEN_TRUC,
          khung=config.BAN_DO_KHUNG_WGS84, log=lambda s: None, khung_giu=None):
    """
    raw từ doc_dgn.doc → dict JSON của tờ (không ghi file). Tách khỏi I/O để test được không cần MicroStation.
    Level ranh: nếu không chỉ định thì thử các level nhiều đoạn nhất, chọn level cho nhiều thửa có số thửa nhất
    (tên level khác nhau giữa các tờ / phần mềm: Level 10, Level 11, Level 63, KHUNGTEN…).
    khung_giu: (khung tờ, [mọi khung tờ]) VN-2000 — chỉ giữ thửa có tâm trong khung và gần tâm khung này nhất (tách từ file tổng).
    Bản vẽ không có đoạn nào làm ranh được (trống, chỉ còn lưới km / khung tờ) → tờ không có thửa, 'loi' nói rõ lý do.
    """
    doan = [s for s in raw['doan'] if not la_luoi(s['pts'])]
    # khung tờ (hình chữ nhật lớn) không phải ranh thửa: bỏ để không cắt thửa vắt mép và không tạo "thửa" là cả tờ
    doan = [s for s in doan if khung_to._chu_nhat(s['pts']) is None]
    texts = raw['texts']

    def thu(tap, tach_cat=False):
        da_giac, tk_hinh = hinh_hoc.dung_da_giac([s['pts'] for s in doan if s['level'] in tap], tach_cat=tach_cat)
        thua, tk = ghep.ghep(da_giac, texts, ma_loai_dat, so_to)
        diem, duy_nhat, ky_hieu = _diem(thua, tk)
        log(f'  level "{"+".join(sorted(tap))}": {tk["so_da_giac"]} đa giác, {tk["co_so_thua"]} có số thửa ({duy_nhat} duy nhất'
            + (f', {ky_hieu} là ký hiệu quanh nhãn' if ky_hieu else '') + f') → điểm {diem:.1f}')
        return (diem, tap, da_giac, tk_hinh, thua, tk)

    ung_vien = cac_level_ung_vien(doan)                # rỗng: không có đoạn nào làm ranh thửa được
    level_chi_dinh = bool(level)                       # --level: dùng đúng level đó, không bổ sung
    if level:
        tot = thu(set(level.split('+')))
    else:
        # Chọn tham lam: level đơn tốt nhất, rồi lần lượt thêm level nào làm điểm tăng (ranh thửa thường chia trên nhiều
        # level: ranh thửa + mép đường + mép thủy hệ; tờ 117 cần Level 10+32, file tổng cần Level 10+14+22+23…).
        log(f'  dựng thửa: {len(ung_vien)} level ứng viên, chọn tham lam…')
        tot = max((thu({lv}) for lv in ung_vien), key=lambda r: r[0]) if ung_vien else thu(set())
        con = [lv for lv in ung_vien if lv not in tot[1]]
        while con:
            thu_them = max((thu(tot[1] | {lv}) for lv in con), key=lambda r: r[0])
            if thu_them[0] <= tot[0] + 0.5:
                break
            tot = thu_them
            con = [lv for lv in con if lv not in tot[1]]
    _, tap, da_giac, tk_hinh, thua, tk = tot
    level = '+'.join(sorted(tap))
    if not level_chi_dinh:
        # bổ sung xét rộng hơn ứng viên chọn level (≥ 20 đoạn): ranh mương / đường có thể chỉ vài đường dài (tờ 13: Level 31 có 12)
        thua, n_them, n_tach = _bo_sung(thua, tap, cac_level_ung_vien(doan, toi_da=16, it_nhat=3),
                                        lambda c: thu(c, tach_cat=True), log,
                                        _so_cung_level(texts, tk.get('level_so_thua')))
        if n_them or n_tach:
            co = [t['so_thua'] for t in thua if t['so_thua'] is not None]
            tk = {**tk, 'so_da_giac': len(thua), 'co_so_thua': len(co), 'bo_sung': n_them, 'tach_gop': n_tach,
                  'trung_so_thua': sorted({s for s in co if co.count(s) > 1})}
    if khung_giu:
        truoc = len(thua)
        k0, cac_khung = khung_giu
        thua = [t for t in thua if khung_to.thuoc_khung(hinh_hoc.tam(t['vn2000']), k0, cac_khung)]
        tk = {**tk, 'so_da_giac': len(thua), 'co_so_thua': sum(1 for t in thua if t['so_thua'] is not None),
              'bo_ngoai_khung': truoc - len(thua)}
    log(f'  chọn level "{level}", đang chuyển tọa độ {len(thua)} thửa sang WGS84…')
    for t in thua:
        xs, ys = zip(*t['vn2000'])
        lons, lats = toa_do.vn2000_sang_wgs84(xs, ys, kinh_tuyen_truc)
        t['wgs84'] = [(round(lo, 7), round(la, 7)) for lo, la in zip(lons, lats)]
        cx, cy = hinh_hoc.tam(t['vn2000'])
        lo, la = toa_do.vn2000_sang_wgs84([cx], [cy], kinh_tuyen_truc)
        t['tam'] = (round(lo[0], 7), round(la[0], 7))
    loi = ''
    if not ung_vien:
        loi = ('Bản vẽ không có đoạn nào làm ranh thửa được (đã bỏ lưới km và khung tờ): file .dgn trống hoặc không phải '
               'bản đồ địa chính')
    elif thua and not toa_do.kiem_tra_khung(*thua[0]['tam'], khung):
        loi = (f'Tọa độ WGS84 {thua[0]["tam"]} nằm ngoài khung {khung}: kiểm tra VN2000_KINH_TUYEN_TRUC '
               f'(đang {kinh_tuyen_truc}) trong scripts/config.py')
    return {
        'to': so_to, 'level_ranh': level, 'xuat_luc': datetime.now().isoformat(timespec='seconds'),
        'kinh_tuyen_truc': kinh_tuyen_truc, 'thua': thua,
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
        raw = khung_to.tach_theo_khung(raw, [{'to': viec['to'], 'khung': viec['khung']}])[viec['to']]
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
        ma_bo = a.bo or config.doc_bo_ban_do()['chinh'] or config.BAN_DO_BO_MAC_DINH
        tm = config.thu_muc_bo_ban_do(ma_bo)
    a.out = a.out or str(tm['JSON'])
    files = [Path(f) for f in a.dgn] if a.dgn else sorted(tm['DGN'].glob('*.dgn'))
    if not files:
        print(f'Không có file .dgn nào (đặt vào {tm["DGN"] if tm else "--dgn"} hoặc truyền --dgn)')
        return 1
    if a.to is not None and len(files) > 1:
        print('--to chỉ dùng khi xuất một file')
        return 1
    ma_loai_dat = nhan.ma_loai_dat_tu_json(json.load(open(config.LAND_CODES_JSON, encoding='utf-8')))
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
    if can_ms and not (doc_duoc := doc_dgn.co_the_doc())[0]:       # macOS / thiếu pywin32: một dòng thay vì mỗi file một lỗi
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
                        phien = doc_dgn.PhienMicroStation(pid_dir=out_dir, log=print).__enter__()
                    raw = doc_dgn.doc(f, log=print, cach=a.cach, pid_dir=out_dir, ms=phien)
                except doc_dgn.LoiMicroStation as e:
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
        phien = doc_dgn.PhienMicroStation(pid_dir=out_dir, log=log).__enter__()
    except doc_dgn.MicroStationDangMo:
        # COM đơn thể hiện: không có ustation.exe mới, đối tượng là MicroStation của phiên khác → phiên tự từ chối, không dùng chung
        q.put(('loi_phien', idx, 'MicroStation không mở thêm được cửa sổ riêng (COM đơn thể hiện)', [p for p, _ in cac_file]))
        q.put(('het', idx))
        return
    except doc_dgn.LoiMicroStation as e:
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
                raw = doc_dgn.doc(Path(path), log=log, cach=cach, pid_dir=out_dir, ms=phien)
                _ghi_json(raw_path, raw)
            except doc_dgn.LoiMicroStation as e:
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
        khung = khung_to.tim_khung_to(raw) if a.to is None else []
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
                  + (f', bỏ {tk["bo_ngoai_khung"]} thửa ngoài khung' if tk.get('bo_ngoai_khung') else ''))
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
              + (f'  ✗ {kq["loi"]}' if kq['loi'] else ''))
        if kq['loi']:
            loi += 1
        _ghi_json(out_dir / f'{to_j}.json', kq)
    print(f'XONG: {len(chon) - (loi - loi_gd1)}/{len(chon)} tờ ghi vào {out_dir}' + (f', {loi} lỗi' if loi else ''))
    return 1 if loi else 0


if __name__ == '__main__':
    sys.exit(main())
