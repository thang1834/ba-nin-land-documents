"""So bản Rust (module `banin_loi`: rust/crates/anh, rust/crates/ocr) với bản Python trên ẢNH THẬT của máy — cổng GĐ5 của
docs/ke-hoach-rust.md: tỷ lệ đúng từng trường không thấp hơn Python, thời gian mỗi trang không chậm hơn.

Ảnh thật chỉ đọc tại chỗ trong <data> (không chép ra đĩa, không ghi gì vào data), chỉ in số tổng hợp — không in tên file, mã, chữ, số CCCD.

    BANIN_LOI_RUST_TEP=<banin_loi.dll> python -X utf8 rust/so_gd5.py <thư mục data> [--so-trang 40] [--luong 8] [--so-file 30]
        [--phan goc,the,qr,ocr,ma,ma_rs,ma_vung,rename]

Phần (đáp án lấy từ đâu):
  goc  goc_tu_do trên trang GT / GCN thật (nhúng trong PDF hồ sơ quét): cùng kết luận, lệch góc; thẻ thật / trang GCN thật ghép lên nền
       giả (có góc thật, rust/thu-nghiem/anh/sinh_anh.py): tỷ lệ đúng góc (≤ 15 px). Thời gian một luồng và --luong luồng song song.
  the  thẻ đã cắt của Nhập đơn (đúng chiều) xoay 0 / 90 / 180 / 270: tỷ lệ đúng chiều (rotate_card); làm rõ (clarify_card) lệch điểm ảnh.
  qr   ảnh mặt trước thẻ của Nhập đơn: số CCCD đọc từ QR đúng với số đã lưu trong đơn.
  ocr  RapidOCR (khung_dong) trang GCN đầu + trang GT: dòng trùng, ký tự trùng (khoảng cách sửa), thời gian.
  ma   đọc mã bìa (code_suggestion.read_code như doc_bia_nen) với khung_dong bản Rust (BANIN_OCR_RUST): mã đúng với mã trong tên file PDF, số mã
       "chắc", thời gian.
  ma_rs  đọc mã bìa CẢ ĐƯỜNG bằng Rust (BANIN_MA_RUST: biến thể ảnh + RapidOCR + bỏ phiếu) so với bản Python thuần, như ma; rồi khoanh
       vùng (read_code_region) quanh dòng mã bản Python tìm được, nới như người kéo khung: mã đúng.
  ma_vung  khoanh vùng đọc mã như tuyến doc-vung của cửa Rust (GĐ G): lệnh `banin-ocr --vung` (tiến trình con mỗi lần, ảnh qua đầu
       vào chuẩn, giải nén bằng crate `image` — không qua Pillow như ma_rs) so với code_suggestion.read_code_region bản Python thuần, vùng quanh
       dòng mã bản Python tìm được: mã đúng, cùng kết quả, nhường, giây mỗi lần (kể cả nạp mô hình của tiến trình con — như tuyến).
       Cần BANIN_OCR_TEP (nhị phân banin-ocr) và onnxruntime ≥ 1.31 + rapidocr của Python.
  rename  Đổi tên theo mã GCN (doi_ten_gcn.read_pdf_code — dựng từng trang, nhận loại trang, đọc mã bìa) trên --so-file PDF GCN thật bốc
       ngẫu nhiên: mã GCN đầu đúng với mã trong tên file, số GCN tìm được, giây mỗi trang (cả dựng trang bằng pdfium, hai bên như nhau).
"""

import argparse
import hashlib
import json
import os
import random
import re
import sys
import tempfile
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

os.environ.setdefault('GTDD_DATA_ROOT', tempfile.gettempdir())        # config của dự án: không đụng dữ liệu thật
GOC = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(GOC / 'scripts'), str(GOC / 'rust' / 'thu-nghiem' / 'anh')]
import cv2  # noqa: E402
import numpy as np  # noqa: E402

import anh_rust as AR  # noqa: E402
import loi_rust  # noqa: E402
import ocr_rust as OR  # noqa: E402
from may_chu import cat_giay as GIAY  # noqa: E402
from may_chu import cccd as THE  # noqa: E402
from may_chu import goi_y_ma  # noqa: E402
from ocr import toa_do  # noqa: E402

sys.stdout.reconfigure(encoding='utf-8')
M = loi_rust.load()
if M is None or not hasattr(M, 'anh_goc_tu_do'):
    sys.exit('cần BANIN_LOI_RUST_TEP trỏ tới banin_loi đã dựng (cargo build --release -p banin_loi_py)')
PY_KHUNG = getattr(toa_do.khung_dong, '__wrapped__', toa_do.khung_dong)


def giai(b):
    return cv2.imdecode(np.frombuffer(b, np.uint8), cv2.IMREAD_COLOR)


def pv(v, p):
    return float(np.percentile(v, p)) if len(v) else float('nan')


def do(f, ds, luong=1):
    """(kết quả theo thứ tự, ms / ảnh tính bằng tổng thời gian chờ chia số ảnh)."""
    t = time.perf_counter()
    if luong <= 1:
        kq = [f(x) for x in ds]
    else:
        with ThreadPoolExecutor(luong) as ex:
            kq = list(ex.map(f, ds))
    return kq, (time.perf_counter() - t) * 1000 / max(1, len(ds))


# ---------------------------------------------------------------- ảnh thật
def anh_pdf(p, trang=1):
    """Ảnh JPEG nhúng trong `trang` trang đầu của PDF (bỏ ảnh nhỏ)."""
    import pypdfium2 as pdfium
    import pypdfium2.raw as R
    doc = pdfium.PdfDocument(str(p))
    try:
        for i in range(min(len(doc), trang)):
            for ob in doc[i].get_objects(filter=[R.FPDF_PAGEOBJ_IMAGE], max_depth=2):
                if 'DCTDecode' in ob.get_filters():
                    b = bytes(ob.get_data(decode_simple=False))
                    w, h = ob.get_px_size()
                    if min(w, h) >= 300 and b[:2] == b'\xff\xd8':
                        yield b
    finally:
        doc.close()


MA_TEN = re.compile(r'^\s*([A-Z]{1,2})\s?(\d{6}|\d{8})(?!\d)')


def bo_that(data, so_trang, hat=20261123):
    """{'gcn': [(jpeg, mã)], 'gt': [jpeg], 'the': [(truoc, sau, cccd)]} — PDF bốc ngẫu nhiên, mỗi PDF một ảnh (trang đầu)."""
    data = Path(data)
    ra = {'gcn': [], 'gt': [], 'the': []}
    da = set()
    for j in sorted(data.glob('*/*/nhap_don/*/*/*.json')):
        try:
            cccd = json.loads(j.read_text(encoding='utf-8')).get('du_lieu', {}).get('cccd') or ''
        except (OSError, ValueError):
            continue
        tr, sa = j.parent / 'truoc.jpg', j.parent / 'sau.jpg'
        if tr.is_file():
            ra['the'].append((tr.read_bytes(), sa.read_bytes() if sa.is_file() else None, re.sub(r'\D', '', cccd)))
    pdf = sorted(data.glob('*/*/dau_vao/ho_so_quet/**/*.pdf'))
    random.Random(hat).shuffle(pdf)
    for p in pdf:
        loai = 'gt' if re.search(r'[ _-]GT\b', p.stem) else 'gcn' if re.search(r'[ _-]GCN\b', p.stem) else None
        if loai is None or len(ra[loai]) >= so_trang:
            continue
        m = MA_TEN.match(p.stem)
        if loai == 'gcn' and not m:
            continue
        try:
            b = next(anh_pdf(p), None)
        except Exception:  # noqa: BLE001 — PDF lạ: bỏ
            continue
        if b is None or hashlib.sha256(b).digest() in da:
            continue
        da.add(hashlib.sha256(b).digest())
        ra[loai].append((b, f'{m[1]} {m[2]}') if loai == 'gcn' else b)
        if len(ra['gt']) >= so_trang and len(ra['gcn']) >= so_trang:
            break
    return ra


# ---------------------------------------------------------------- góc
def goc_py(jpeg, loai):
    return GIAY.root_from_measure(jpeg, loai)


def goc_rs(jpeg, loai):
    return AR.detect_corners(jpeg, loai, GIAY.root_from_measure, module=M, mode='1')


def lech_goc(a, b, w, h):
    return max(max(abs(p[0] - q[0]) * (w - 1), abs(p[1] - q[1]) * (h - 1)) for p, q in zip(a, b))


def phan_goc(b, luong):
    print('\n== Góc (goc_tu_do)')
    print('| Bộ ảnh (số ảnh) | Cùng kết luận | Có góc Py / Rust | Lệch lớn nhất (px) | ms một luồng Py / Rust | ms', luong,
          'luồng Py / Rust |')
    for ten, loai, ds in (('trang GT thật', 'GT', b['gt']), ('trang GCN thật', 'GCN', [x for x, _ in b['gcn']])):
        py, t1 = do(lambda j: goc_py(j, loai), ds)
        rs, t2 = do(lambda j: goc_rs(j, loai), ds)
        _, t3 = do(lambda j: goc_py(j, loai), ds, luong)
        _, t4 = do(lambda j: goc_rs(j, loai), ds, luong)
        cung = sum((p is None) == (r is None) for p, r in zip(py, rs))
        lech = [lech_goc(p, r, *giai(j).shape[1::-1]) for j, p, r in zip(ds, py, rs) if p and r]
        print(f'| {ten} ({len(ds)}) | {cung}/{len(ds)} | {sum(p is not None for p in py)} / {sum(r is not None for r in rs)} | '
              f'{max(lech, default=0):.3g} | {t1:.0f} / {t2:.0f} | {t3:.0f} / {t4:.0f} |')
    # ghép ảnh thật lên nền giả: có góc thật
    import sinh_anh as GIA
    from so_sanh import bo_ghep
    the = [x[0] for x in b['the'] if giai(x[0]) is not None and sorted(giai(x[0]).shape[:2]) == [638, 1012]]
    the += [x[1] for x in b['the'] if x[1] and giai(x[1]) is not None and sorted(giai(x[1]).shape[:2]) == [638, 1012]]
    for ten, loai, bo in (('thẻ thật ghép nền giả', 'GT', list(bo_ghep(the[:80], 7))),
                          ('GCN thật ghép nền giả', 'GCN', list(bo_ghep([x for x, _ in b['gcn']][:40], 8, True)))):
        dung = Counter()
        for a, that in bo:
            j = cv2.imencode('.jpg', a, [cv2.IMWRITE_JPEG_QUALITY, 92])[1].tobytes()
            h, w = a.shape[:2]
            for ben, f in (('py', goc_py), ('rs', goc_rs)):
                g = f(j, loai)
                if g is None:
                    continue
                q = np.array(g) * [w - 1, h - 1]
                if loai == 'GCN':                                  # bỏ phần nới NOI quanh tâm (cùng phép cho hai bên)
                    t = q.mean(0)
                    q = t + (q - t) / (1 + GIAY.NOI)
                if max(min(np.hypot(*(q[i] - p)) for i in range(4)) for p in np.array(that)) <= 15:
                    dung[ben] += 1
        print(f'| {ten} ({len(bo)}) | đúng góc thật (≤ 15 px) Py / Rust: {dung["py"]} / {dung["rs"]} |')
    del GIA


# ---------------------------------------------------------------- chiều thẻ, làm rõ
def phan_the(b, luong):
    print('\n== Chiều thẻ (xoay_the), làm rõ (lam_ro_the)')
    cac = []
    for tr, sa, _ in b['the']:
        for x in (tr, sa):
            a = giai(x) if x else None
            if a is not None and sorted(a.shape[:2]) == [638, 1012]:
                cac.append(a if a.shape[1] == 1012 else cv2.rotate(a, cv2.ROTATE_90_CLOCKWISE))
    ca = []
    for i, a in enumerate(cac):                                    # thẻ đã cắt đúng chiều; xoay k → cần xoay ngược (360 − k) % 360
        k = (0, 90, 180, 270)[i % 4]
        t = a if k == 0 else cv2.rotate(a, {90: cv2.ROTATE_90_CLOCKWISE, 180: cv2.ROTATE_180, 270: cv2.ROTATE_90_COUNTERCLOCKWISE}[k])
        ca.append((t, (360 - k) % 360))
    py, t1 = do(lambda c: THE.rotate_card(c[0]), ca)
    AR.FALLBACKS.clear()
    rs, t2 = do(lambda c: AR.orient_card(c[0], THE.rotate_card, module=M, mode='1'), ca)
    tu_lam = 0
    for c in ca:
        try:
            M.anh_xoay_the(*AR._bgr(c[0]))
            tu_lam += 1
        except M.KhongChac:
            pass
    dung_py = sum(p == c[1] for p, c in zip(py, ca))
    dung_rs = sum(r == c[1] for r, c in zip(rs, ca))
    print(f'| xoay_the ({len(ca)} ảnh thẻ, 4 chiều) | đúng Py {dung_py} / Rust {dung_rs} | trùng nhau {sum(p == r for p, r in zip(py, rs))} '
          f'| Rust tự trả lời {tu_lam}, nhường Python {len(ca) - tu_lam} | ms Py / Rust (gồm nhường) {t1:.0f} / {t2:.0f} |')
    the = [c for c in cac[:80]]
    py, t1 = do(THE.clarify_card, the)
    rs, t2 = do(lambda a: AR.enhance_card(a, THE.clarify_card, module=M, mode='1'), the)
    _, t3 = do(THE.clarify_card, the, luong)
    _, t4 = do(lambda a: AR.enhance_card(a, THE.clarify_card, module=M, mode='1'), the, luong)
    lech = [np.abs(p.astype(int) - r.astype(int)) for p, r in zip(py, rs)]
    print(f'| lam_ro_the ({len(the)}) | điểm lệch > 3: {sum(int((x > 3).sum()) for x in lech)} / {sum(x.size for x in lech)}, lớn nhất '
          f'{max(int(x.max()) for x in lech)} | ảnh vượt ngưỡng so {sum(AR.compare_images(p, r) != "" for p, r in zip(py, rs))} '
          f'| ms một luồng Py / Rust {t1:.0f} / {t2:.0f} | {luong} luồng {t3:.0f} / {t4:.0f} |')


# ---------------------------------------------------------------- QR
def phan_qr(b):
    print('\n== Số CCCD từ QR (doc_qr) — đáp án: số CCCD lưu trong đơn')
    ca = [(tr, c) for tr, _, c in b['the'] if len(c) == 12]

    def rs_qr(j):
        a = giai(j)
        s = M.anh_doc_qr(*AR._bgr(a)) if a is not None else None
        return THE.parse_qr(s) if s else None

    py, t1 = do(lambda c: THE.read_qr(c[0]), ca)
    rs, t2 = do(lambda c: rs_qr(c[0]), ca)
    so = lambda k: (k or {}).get('so') or (k or {}).get('cccd') or ''
    print(f'| {len(ca)} ảnh mặt trước | đọc được Py {sum(bool(k) for k in py)} / Rust {sum(bool(k) for k in rs)} | đúng số CCCD Py '
          f'{sum(so(k) == c for k, (_, c) in zip(py, ca))} / Rust {sum(so(k) == c for k, (_, c) in zip(rs, ca))} | cùng kết quả '
          f'{sum(k == r for k, r in zip(py, rs))} | ms Py / Rust {t1:.0f} / {t2:.0f} |')


# ---------------------------------------------------------------- OCR
def lev(a, b):
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def rs_khung():
    return OR.choose_frame_row(PY_KHUNG, m=M, mode='1')


def phan_ocr(b, luong):
    print(f'\n== RapidOCR khung_dong (CPU, {luong} luồng onnxruntime)')
    ds = [x for x, _ in b['gcn']] + b['gt']
    rk = rs_khung()
    PY_KHUNG(ds[0], luong)
    rk(ds[0])                                                      # làm nóng / nạp mô hình hai bên
    py, t1 = do(lambda j: PY_KHUNG(j, luong), ds)
    rs, t2 = do(rk, ds)
    dong = sum(len(p) for p in py)
    trung = sum(1 for p, r in zip(py, rs) for x, y in zip(p, r) if x == y)
    chu = sum(len(x[0]) for p in py for x in p)
    sai = sum(lev(' '.join(x[0] for x in p), ' '.join(x[0] for x in r)) for p, r in zip(py, rs))
    print(f'| {len(ds)} trang ({len(b["gcn"])} GCN đầu, {len(b["gt"])} GT) | dòng Py / Rust {dong} / {sum(len(r) for r in rs)} | '
          f'dòng trùng hệt {trung} ({100 * trung / max(1, dong):.2f} %) | ký tự trùng {100 * (1 - sai / max(1, chu)):.3f} % '
          f'({sai} sửa / {chu}) | trang trùng hệt {sum(p == r for p, r in zip(py, rs))} | ms / trang Py / Rust {t1:.0f} / {t2:.0f} |')


def phan_ma(b, luong):
    print(f'\n== Đọc mã bìa (goi_y_ma.doc_ma, {luong} luồng onnxruntime) — đáp án: mã trong tên file PDF')
    ca = b['gcn']
    rk = rs_khung()
    ben = {'py': lambda im, l=None: PY_KHUNG(im, luong), 'rs': lambda im, l=None: rk(im)}
    kq, tg = {'py': [], 'rs': []}, Counter()
    PY_KHUNG(ca[0][0], luong)
    rk(ca[0][0])                                                   # làm nóng / nạp mô hình hai bên
    for i, (j, _) in enumerate(ca):                              # xen kẽ từng trang (lượt chẵn Python trước): máy bận không lệch về một bên
        for k in (('py', 'rs') if i % 2 == 0 else ('rs', 'py')):
            toa_do.khung_dong = ben[k]
            t = time.perf_counter()
            kq[k].append(goi_y_ma.read_code(j, luong))
            tg[k] += (time.perf_counter() - t) * 1000 / len(ca)
    toa_do.khung_dong = PY_KHUNG
    (py, t1), (rs, t2) = (kq['py'], tg['py']), (kq['rs'], tg['rs'])
    gon = lambda s: re.sub(r'\s', '', s or '')
    dung = lambda ds: sum(gon(k['ma']) == gon(c) for k, (_, c) in zip(ds, ca))
    chac = lambda ds: sum(not k['can_kiem'] for k in ds)
    chac_dung = lambda ds: sum(not k['can_kiem'] and gon(k['ma']) == gon(c) for k, (_, c) in zip(ds, ca))
    print(f'| {len(ca)} trang GCN đầu | mã đúng Py {dung(py)} / Rust {dung(rs)} | chắc Py {chac(py)} / Rust {chac(rs)} (chắc mà sai: '
          f'Py {chac(py) - chac_dung(py)} / Rust {chac(rs) - chac_dung(rs)}) | cùng mã, cùng cần kiểm '
          f'{sum((p["ma"], p["can_kiem"]) == (r["ma"], r["can_kiem"]) for p, r in zip(py, rs))} | s / trang Py / Rust '
          f'{t1 / 1000:.2f} / {t2 / 1000:.2f} |')


# ---------------------------------------------------------------- đọc mã cả đường (BANIN_MA_RUST)
TD = vars(toa_do)


def gon(s):
    return re.sub(r'\s', '', s or '')


def _py_ham(f):
    return getattr(f, '__wrapped__', f)


def _xen_ke(ca, ben):
    """ca: [đầu vào]; ben: {'py': f, 'rs': f} → ({bên: [kết quả]}, {bên: giây / ca}) — xen kẽ từng ca, lượt chẵn Python trước."""
    kq, tg = {'py': [], 'rs': []}, Counter()
    for i, x in enumerate(ca):
        for k in (('py', 'rs') if i % 2 == 0 else ('rs', 'py')):
            t = time.perf_counter()
            kq[k].append(ben[k](x))
            tg[k] += (time.perf_counter() - t) / len(ca)
    return kq, tg


def _dem(ds, dap_an):
    """(mã đúng, chắc, chắc mà sai) — dap_an: mã đúng theo thứ tự."""
    return (sum(gon(k['ma']) == gon(c) for k, c in zip(ds, dap_an)), sum(not k['can_kiem'] for k in ds),
            sum(not k['can_kiem'] and gon(k['ma']) != gon(c) for k, c in zip(ds, dap_an)))


def phan_ma_rs(b, luong):
    print(f'\n== Đọc mã bìa cả đường Rust (BANIN_MA_RUST, ocr_doc_ma) — Python thuần vs Rust, onnxruntime {luong} luồng hai bên')
    ca = b['gcn']
    dap_an = [c for _, c in ca]
    py_ma, py_vung = _py_ham(goi_y_ma.read_code), _py_ham(goi_y_ma.read_code_region)
    toa_do.khung_dong = PY_KHUNG
    rs_ma = OR.choose_read_code(py_ma, m=M, mode='1', namespace=TD)
    rs_vung = OR.choose_read_code_region(py_vung, m=M, mode='1', namespace=TD)
    py_ma(ca[0][0], luong)
    rs_ma(ca[0][0], luong)                                         # làm nóng / nạp mô hình hai bên
    OR.CODE_FALLBACKS.clear()
    kq, tg = _xen_ke([j for j, _ in ca], {'py': lambda j: py_ma(j, luong), 'rs': lambda j: rs_ma(j, luong)})
    py, rs = kq['py'], kq['rs']
    (d1, c1, s1), (d2, c2, s2) = _dem(py, dap_an), _dem(rs, dap_an)
    cung = sum(all(p.get(k) == r.get(k) for k in ('ma', 'can_kiem', 'ly_do', 'ung_vien')) for p, r in zip(py, rs))
    khung = sum(not OR._frame_differs(p.get('khung'), r.get('khung')) for p, r in zip(py, rs))
    print(f'| {len(ca)} trang GCN đầu | mã đúng Py {d1} / Rust {d2} | chắc Py {c1} / Rust {c2} (chắc mà sai: Py {s1} / Rust {s2}) | '
          f'cùng mã, cần kiểm, lý do, ứng viên {cung} | cùng khung {khung} | nhường {OR.CODE_FALLBACKS["doc_ma"]} | s / trang Py / Rust '
          f'{tg["py"]:.2f} / {tg["rs"]:.2f} |')
    # khoanh vùng: quanh dòng mã bản Python tìm được, nới ra như người kéo khung (ngang 30 %, dọc một dòng mỗi phía)
    vc = []
    for (j, c), p in zip(ca, py):
        k = p.get('khung')
        if k:
            dx, dy = (k[2] - k[0]) * 0.3, (k[3] - k[1])
            vc.append((j, [k[0] - dx, k[1] - dy, k[2] + dx, k[3] + dy], c))
    if not vc:
        return
    OR.CODE_FALLBACKS.clear()
    kq, tg = _xen_ke(vc, {'py': lambda x: py_vung(x[0], x[1], luong), 'rs': lambda x: rs_vung(x[0], x[1], luong)})
    dv = lambda ds: sum(gon(k['ma']) == gon(c) for k, (_, _, c) in zip(ds, vc))  # noqa: E731
    print(f'| khoanh vùng {len(vc)} trang có khung | mã đúng Py {dv(kq["py"])} / Rust {dv(kq["rs"])} | cùng kết quả '
          f'{sum(p == r for p, r in zip(kq["py"], kq["rs"]))} | nhường {OR.CODE_FALLBACKS["doc_ma_vung"]} | s / lần Py / Rust '
          f'{tg["py"]:.2f} / {tg["rs"]:.2f} |')


def _vung_quanh_ma(ca, luong):
    """[(jpeg, vùng nới quanh dòng mã bản Python tìm được, mã đúng)] — nới như người kéo khung (ngang 30 %, dọc một dòng mỗi phía)."""
    py_ma = _py_ham(goi_y_ma.read_code)
    vc = []
    for j, c in ca:
        k = py_ma(j, luong).get('khung')
        if k:
            dx, dy = (k[2] - k[0]) * 0.3, (k[3] - k[1])
            vc.append((j, [k[0] - dx, k[1] - dy, k[2] + dx, k[3] + dy], c))
    return vc


def phan_ma_vung_lenh(b, luong):
    import subprocess

    import rapidocr
    tep = os.environ.get('BANIN_OCR_TEP')
    ort = OR._ort_library()
    if not (tep and Path(tep).is_file() and ort):
        print('\n== ma_vung: bỏ qua — cần BANIN_OCR_TEP (banin-ocr) và onnxruntime của Python')
        return
    mo_hinh = str(Path(rapidocr.__file__).parent / 'models')
    print(f'\n== Khoanh vùng đọc mã bằng lệnh banin-ocr (tuyến doc-vung của cửa, GĐ G) — Python thuần vs banin-ocr, {luong} luồng hai bên')
    toa_do.khung_dong = PY_KHUNG
    vc = _vung_quanh_ma(b['gcn'], luong)
    if not vc:
        return
    py_vung = _py_ham(goi_y_ma.read_code_region)

    def rs(x):
        v = ','.join(str(min(max(float(t), 0.0), 1.0)) for t in x[1])
        r = subprocess.run([tep, '--ort', ort, '--mo-hinh', mo_hinh, '--luong', str(luong), '--vung', v, '-'], input=x[0],
                           capture_output=True, timeout=300)
        d = json.loads(r.stdout.decode('utf-8').splitlines()[0]) if r.returncode == 0 and r.stdout else {'loi': 'không chạy'}
        return d if 'ma' not in d else {'ma': d['ma'], 'ung_vien': d['ung_vien']}
    kq, tg = _xen_ke(vc, {'py': lambda x: py_vung(x[0], x[1], luong), 'rs': rs})
    dv = lambda ds: sum(gon(k.get('ma')) == gon(c) for k, (_, _, c) in zip(ds, vc))  # noqa: E731
    nhuong = sum('nhuong' in r for r in kq['rs'])
    loi = sum('loi' in r for r in kq['rs'])
    print(f'| khoanh vùng {len(vc)} trang có khung | mã đúng Py {dv(kq["py"])} / lệnh {dv(kq["rs"])} | cùng kết quả '
          f'{sum(p == r for p, r in zip(kq["py"], kq["rs"]))} | nhường {nhuong} | lỗi {loi} | s / lần Py / lệnh (kể cả nạp mô hình) '
          f'{tg["py"]:.2f} / {tg["rs"]:.2f} |')


def phan_doi_ten(data, so_file, luong, hat=20261124):
    import doi_ten_gcn as DT
    pdf = [p for p in sorted(Path(data).glob('*/*/dau_vao/ho_so_quet/**/*.pdf'))
           if re.search(r'[ _-]GCN\b', p.stem) and MA_TEN.match(p.stem)]
    random.Random(hat).shuffle(pdf)
    ca = [(p, '{} {}'.format(*MA_TEN.match(p.stem).groups())) for p in pdf[:so_file]]
    dap_an = [c for _, c in ca]
    print(f'\n== Đổi tên theo mã GCN (doc_ma_pdf, {len(ca)} PDF GCN thật, onnxruntime {luong} luồng hai bên) — đáp án: mã trong tên file')
    toa_do.khung_dong = PY_KHUNG
    py_nhan, py_ma = _py_ham(DT._page_label), _py_ham(goi_y_ma.read_code)
    rs_nhan = OR.choose_receive_page(py_nhan, m=M, mode='1', namespace=TD)
    rs_ma = OR.choose_read_code(py_ma, m=M, mode='1', namespace=TD)
    ben = {'py': (py_nhan, py_ma), 'rs': (rs_nhan, rs_ma)}

    def doc(k):
        def f(x):
            DT._page_label, goi_y_ma.read_code = ben[k]
            return DT.read_pdf_code(x[0], luong)
        return f
    doc('py')(ca[0])
    doc('rs')(ca[0])                                               # làm nóng
    OR.CODE_FALLBACKS.clear()
    kq, tg = _xen_ke(ca, {'py': doc('py'), 'rs': doc('rs')})
    DT._page_label, goi_y_ma.read_code = py_nhan, py_ma
    py, rs = kq['py'], kq['rs']
    trang = max(1, sum(k['so_trang'] for k in py))
    (d1, c1, s1), (d2, c2, s2) = _dem(py, dap_an), _dem(rs, dap_an)
    gcn = lambda ds: sum(max(1, len(k['gcn'])) if k.get('trang') else 0 for k in ds)  # noqa: E731
    cung = sum(all(p.get(k) == r.get(k) for k in ('ma', 'can_kiem', 'ly_do', 'cac_trang')) and len(p['gcn']) == len(r['gcn'])
               for p, r in zip(py, rs))
    print(f'| {len(ca)} PDF, {trang} trang | mã đúng Py {d1} / Rust {d2} | chắc Py {c1} / Rust {c2} (chắc mà sai: Py {s1} / Rust {s2}) '
          f'| GCN tìm được Py {gcn(py)} / Rust {gcn(rs)} | cùng kết quả (mã, cần kiểm, lý do, trang) {cung} | nhường {dict(OR.CODE_FALLBACKS)} '
          f'| s / trang Py / Rust {tg["py"] * len(ca) / trang:.2f} / {tg["rs"] * len(ca) / trang:.2f} |')


def main():
    p = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    p.add_argument('data')
    p.add_argument('--so-trang', type=int, default=40)
    p.add_argument('--luong', type=int, default=8)
    p.add_argument('--phan', default='goc,the,qr,ocr,ma')
    p.add_argument('--so-file', type=int, default=30, help='số PDF GCN cho phần doi_ten')
    p.add_argument('--gpu', action='store_true', help='RapidOCR theo toa_do.loai_gpu() (mặc định ép CPU cả hai bên)')
    n = p.parse_args()
    if not n.gpu:
        toa_do.loai_gpu = lambda: ''
    t = time.perf_counter()
    b = bo_that(n.data, n.so_trang)
    print(f'Ảnh thật: {len(b["gcn"])} trang GCN đầu, {len(b["gt"])} trang GT, {len(b["the"])} đơn có ảnh thẻ '
          f'({time.perf_counter() - t:.0f} s đọc)')
    phan = n.phan.split(',')
    if 'goc' in phan:
        phan_goc(b, n.luong)
    if 'the' in phan:
        phan_the(b, n.luong)
    if 'qr' in phan:
        phan_qr(b)
    if 'ocr' in phan:
        phan_ocr(b, n.luong)
    if 'ma' in phan:
        phan_ma(b, n.luong)
    if 'ma_rs' in phan:
        phan_ma_rs(b, n.luong)
    if 'ma_vung' in phan:
        phan_ma_vung_lenh(b, n.luong)
    if 'doi_ten' in phan:
        phan_doi_ten(n.data, n.so_file, n.luong)


if __name__ == '__main__':
    main()
