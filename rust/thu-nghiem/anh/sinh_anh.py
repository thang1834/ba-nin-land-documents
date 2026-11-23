"""Bộ ảnh GIẢ (sinh trong bộ nhớ, hạt giống cố định — không cần lưu vào git): tờ GCN và tấm thẻ trên nhiều nền, nghiêng, bóng đổ, lóa,
mờ, mất góc; mã QR kiểu CCCD ở nhiều cỡ. Chữ và số đều bịa.

    for ten, loai, anh, goc in bo_gcn(60): …      # goc: 4 góc thật (điểm ảnh) trên-trái, trên-phải, dưới-phải, dưới-trái"""

import cv2
import numpy as np
import zxingcpp

QR_GIA = '000000000{:03d}|999999999|NGUYỄN VĂN THỬ {}|01012000|Nam|Thôn Giả, Xã Thử Nghiệm, Huyện Không Có, Tỉnh Mẫu|01012024||'
NEN = ('go_toi', 'go_sang', 'xam', 'xanh', 'be', 'vai', 'ban_phim', 'trang_nga')


def nen(r, w, h, loai):
    mau = {'go_toi': (30, 50, 80), 'go_sang': (110, 150, 190), 'xam': (120, 120, 120), 'xanh': (140, 90, 40), 'be': (185, 205, 215),
           'vai': (170, 170, 190), 'ban_phim': (45, 45, 45), 'trang_nga': (215, 225, 228)}[loai]
    a = np.full((h, w, 3), mau, np.float32)
    nho = r.normal(0, 1, (h // 8 + 1, w // 8 + 1)).astype('float32')
    if loai.startswith('go'):
        van = cv2.resize(r.normal(0, 1, (h // 6 + 1, 6)).astype('float32'), (w, h), interpolation=cv2.INTER_CUBIC)
        a += van[..., None] * 14
    elif loai == 'vai':
        y, x = np.mgrid[0:h, 0:w]
        a += (np.sin(x / 5) * np.sin(y / 5) * 12)[..., None]
    elif loai == 'ban_phim':
        o = max(40, w // 18)
        for yy in range(o // 3, h, o):
            for xx in range(o // 3, w, o):
                cv2.rectangle(a, (xx, yy), (xx + o * 3 // 4, yy + o * 3 // 4), (75, 75, 78), -1)
    a += cv2.resize(nho, (w, h), interpolation=cv2.INTER_CUBIC)[..., None] * 5
    return a


def _chu(a, r, x0, y0, x1, y1, buoc, co, mau=(40, 40, 40)):
    for y in range(y0 + buoc, y1, buoc):
        dai = int((x1 - x0) * r.uniform(0.4, 1))
        cv2.putText(a, ''.join(r.choice(list('ABCDEGHIKLMNOPQRSTUVXY 0123456789'), max(3, dai // int(22 * co)))), (x0, y),
                    cv2.FONT_HERSHEY_SIMPLEX, co, mau, 2, cv2.LINE_AA)


def to_gcn(r, kieu):
    """Tờ giấy / cuốn GCN mở đôi 1.754 × 1.240 (BGR)."""
    a = np.full((1240, 1754, 3), (238, 240, 244), np.uint8)
    if kieu == 'bia_do':
        a[:, 877:] = (70, 60, 190)
        cv2.putText(a, 'GIAY CHUNG NHAN', (960, 420), cv2.FONT_HERSHEY_DUPLEX, 2.2, (90, 220, 240), 4, cv2.LINE_AA)
        _chu(a, r, 60, 80, 820, 1180, 56, 0.9)
    elif kieu == 'so_do':
        _chu(a, r, 60, 80, 820, 1180, 52, 0.9)
        for _ in range(9):
            p = r.uniform([930, 200], [1690, 1000], (5, 2)).astype(np.int32)
            cv2.polylines(a, [p], True, (30, 30, 30), 3, cv2.LINE_AA)
        cv2.rectangle(a, (900, 120), (1710, 1150), (60, 60, 60), 3)
    else:
        _chu(a, r, 60, 80, 820, 1180, 52, 0.9)
        _chu(a, r, 930, 80, 1690, 1180, 52, 0.9)
        for y in range(200, 1200, 160):
            cv2.line(a, (930, y), (1690, y), (80, 80, 80), 2)
    return a


def anh_qr(chuoi, px):
    b = zxingcpp.create_barcode(chuoi, zxingcpp.BarcodeFormat.QRCode, ec_level='M')
    q = np.array(zxingcpp.write_barcode_to_image(b, scale=1, add_quiet_zones=False))
    return cv2.resize(q, (px, px), interpolation=cv2.INTER_AREA if px < q.shape[0] else cv2.INTER_NEAREST)


def the(r, mat, so=1):
    """Tấm thẻ 1012 × 638: mặt trước có mã QR góc phải trên, mặt sau có ba dòng MRZ ở đáy."""
    y, x = np.mgrid[0:638, 0:1012]
    a = np.stack([225 + 8 * np.sin(x / 60), 232 + 6 * np.sin(y / 45 + x / 90), 216 + 10 * np.cos((x + y) / 70)], 2).astype(np.uint8)
    for i in range(0, 1000, 26):
        cv2.ellipse(a, (i, 330), (120, 60), 20, 0, 360, (205, 222, 205), 1, cv2.LINE_AA)
    if mat == 'truoc':
        cv2.rectangle(a, (50, 220), (310, 570), (150, 150, 170), -1)
        cv2.circle(a, (180, 350), 85, (120, 140, 180), -1)
        cv2.putText(a, 'CAN CUOC CONG DAN', (330, 200), cv2.FONT_HERSHEY_DUPLEX, 1.3, (40, 40, 180), 2, cv2.LINE_AA)
        _chu(a, r, 340, 230, 960, 600, 50, 0.8)
        q = anh_qr(QR_GIA.format(so, so), 165)
        a[25:25 + 165 + 14, 820:820 + 165 + 14] = 250
        a[32:32 + 165, 827:827 + 165] = q[..., None]
    else:
        _chu(a, r, 60, 40, 560, 300, 46, 0.7)
        cv2.rectangle(a, (640, 60), (800, 280), (170, 160, 150), -1)
        cv2.rectangle(a, (820, 60), (980, 280), (170, 160, 150), -1)
        cv2.circle(a, (180, 350), 60, (60, 60, 200), 3)
        for i, d in enumerate((f'IDVNM2000000001000000000{so:03d}<<1', '0001018M4001010VNM<<<<<<<<<<<8', 'NGUYEN<<VAN<THU<<<<<<<<<<<<<<<')):
            cv2.putText(a, d, (45, 490 + 52 * i), cv2.FONT_HERSHEY_PLAIN, 2.75, (25, 25, 25), 3, cv2.LINE_AA)
    m = np.zeros((638, 1012), np.uint8)
    b = 38
    cv2.rectangle(m, (b, 0), (1011 - b, 637), 255, -1)
    cv2.rectangle(m, (0, b), (1011, 637 - b), 255, -1)
    for c in ((b, b), (1011 - b, b), (1011 - b, 637 - b), (b, 637 - b)):
        cv2.circle(m, c, b, 255, -1)
    return a, m


def dat(r, n, vat, mat_na, ti_dien_tich, xoay_do, nghieng=0.06, lech=0.06):
    """Đặt `vat` lên nền `n` (f32) bằng phép phối cảnh ngẫu nhiên, có bóng đổ mềm → (ảnh f32, 4 góc thật theo chiều vật)."""
    h, w = n.shape[:2]
    vh, vw = vat.shape[:2]
    k = np.sqrt(ti_dien_tich * w * h / (vw * vh))
    g = np.array([[-vw, -vh], [vw, -vh], [vw, vh], [-vw, vh]], float) / 2 * k
    t = np.radians(xoay_do)
    g = g @ np.array([[np.cos(t), np.sin(t)], [-np.sin(t), np.cos(t)]])
    g *= 1 + r.uniform(-nghieng, nghieng, (4, 1))
    g += [w / 2 + r.uniform(-lech, lech) * w, h / 2 + r.uniform(-lech, lech) * h]
    M = cv2.getPerspectiveTransform(np.float32([[0, 0], [vw, 0], [vw, vh], [0, vh]]), g.astype('float32'))
    nho = cv2.warpPerspective(vat, M, (w, h), flags=cv2.INTER_AREA).astype('float32')
    m = cv2.warpPerspective(mat_na, M, (w, h), flags=cv2.INTER_LINEAR).astype('float32') / 255
    bong = cv2.GaussianBlur(np.roll(m, (int(h * 0.008), int(w * 0.008)), (0, 1)), (0, 0), max(3, w * 0.006))
    n = n * (1 - 0.45 * bong[..., None])
    return n * (1 - m[..., None]) + nho * m[..., None], g


def anh_sang(r, a, bong=0.0, loa=False, mo=0.0, nhieu=3.0, ngam=0.0):
    h, w = a.shape[:2]
    y, x = np.mgrid[0:h, 0:w].astype('float32')
    goc = r.uniform(0, 2 * np.pi)
    doc = (x / w - 0.5) * np.cos(goc) + (y / h - 0.5) * np.sin(goc)
    a = a * (1 + 0.12 * doc)[..., None]
    if bong:                                        # bóng người / điện thoại: một mép mềm cắt ngang
        a = a * (1 - bong / (1 + np.exp(-(doc + r.uniform(-0.15, 0.15)) * 40)))[..., None]
    if loa:
        cx, cy = r.uniform(0.35, 0.65) * w, r.uniform(0.35, 0.65) * h
        a = a + (190 * np.exp(-((x - cx) ** 2 + (y - cy) ** 2) / (2 * (0.05 * w) ** 2)))[..., None]
    if ngam:
        a = a * np.array([1 - ngam, 1 - ngam / 3, 1 + ngam / 3], 'float32')
    if mo:
        a = cv2.GaussianBlur(a, (0, 0), mo)
    return np.clip(a + r.normal(0, nhieu, a.shape), 0, 255).astype(np.uint8)


CA = (('thuong', {}), ('bong', {'bong': 0.45}), ('bong_dam', {'bong': 0.62}), ('loa', {'loa': True}), ('mo', {'mo': 2.2}),
      ('ngam_vang', {'ngam': 0.18}), ('nhieu', {'nhieu': 9.0}))


def bo_gcn(so, hat=1, w=2000, h=1500):
    for i in range(so):
        r = np.random.default_rng(hat * 1000 + i)
        n = nen(r, w, h, NEN[i % len(NEN)])
        ten, ts = CA[i % len(CA)]
        kieu = ('mo_doi', 'bia_do', 'so_do')[i % 3]
        vat = to_gcn(r, kieu)
        xoay = float(r.uniform(-12, 12)) + (90 if i % 5 == 4 else 0)
        # mất góc: tờ giấy lệch ra ngoài khung
        lech, ti = (0.22, 0.55) if i % 6 == 5 else (0.04, float(r.uniform(0.3, 0.55)))
        a, g = dat(r, n, vat, np.full(vat.shape[:2], 255, np.uint8), ti, xoay, lech=lech)
        yield f'{NEN[i % len(NEN)]}/{ten}/{kieu}{"/mat_goc" if i % 6 == 5 else ""}', anh_sang(r, a, **ts), g


def bo_the(so, hat=2, w=1600, h=1200):
    for i in range(so):
        r = np.random.default_rng(hat * 1000 + i)
        n = nen(r, w, h, NEN[(i * 3 + 1) % len(NEN)])
        ten, ts = CA[(i * 2) % len(CA)]
        mat = 'truoc' if i % 2 == 0 else 'sau'
        vat, m = the(r, mat, i)
        xoay = float(r.uniform(-25, 25)) + (0, 90, 180, 270)[i % 4]
        a, g = dat(r, n, vat, m, float(r.uniform(0.1, 0.45)), xoay, lech=0.2 if i % 9 == 8 else 0.06)
        yield f'{NEN[(i * 3 + 1) % len(NEN)]}/{ten}/{mat}/{int(xoay)}', anh_sang(r, a, **ts), g


def bo_qr(so, hat=3):
    """Thẻ mặt trước đã nắn, mã QR ở nhiều cỡ ô và độ mờ / nhiễu / nghiêng."""
    for i in range(so):
        r = np.random.default_rng(hat * 1000 + i)
        vat, _ = the(r, 'truoc', i)
        k = float(r.uniform(0.75, 2.2))
        a = cv2.resize(vat, None, fx=k, fy=k, interpolation=cv2.INTER_AREA if k < 1 else cv2.INTER_CUBIC).astype('float32')
        h, w = a.shape[:2]
        M = cv2.getRotationMatrix2D((w / 2, h / 2), float(r.uniform(-8, 8)), 1)
        a = cv2.warpAffine(a, M, (w, h), borderValue=(90, 90, 90), flags=cv2.INTER_CUBIC)
        yield f'k{k:.2f}', anh_sang(r, a, mo=float(r.uniform(0, 1.6)), nhieu=float(r.uniform(1, 8)), bong=0.4 * (i % 3 == 0)), None
