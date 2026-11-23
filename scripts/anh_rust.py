"""
Chọn bản Python hay bản Rust (module `banin_loi`, rust/crates/anh) cho phần ảnh máy chủ trung tâm làm khi nhận trang — docs/ke-hoach-rust.md
GĐ5: tự dò 4 góc (cat_giay.goc_tu_do), nắn theo góc (nan.nan), chiều thẻ (cccd.xoay_the), làm rõ thẻ (cccd.lam_ro_the). Gắn ở
trung_tam/tiep_nhan.py (_goc_tu_do, _nhan_gt, _the_bgr, jpeg_trang — cả phần ảnh của đọc mã bìa).

Biến môi trường BANIN_ANH_RUST, đọc một lần lúc nạp (module tìm như scripts/loi_rust.py):
  0 / không đặt   bản Python (mặc định; không nạp gì, hàm Python chạy như cũ)
  1               bản Rust; không có module, bản Rust không chắc (KhongChac) hay lỗi → bản Python. Chiều thẻ (xoay_the) vẫn bản
                  Python: bản Rust không nhanh hơn (kiểm chéo 23/11/2026)
  so              chạy cả hai, trả bản Python, chỉ đếm lệch (LECH): góc khác kết luận (một bên có góc, một bên không), góc lệch quá
                  NGUONG_GOC, chiều thẻ khác, ảnh làm rõ / nắn khác quá NGUONG_DIEM ở quá TI_LE_DIEM điểm ảnh — không ghi ảnh, góc, giá trị

Giải nén JPEG luôn ở phía Python (OpenCV / Pillow — libjpeg-turbo) rồi đưa điểm ảnh sang Rust: bộ giải nén thuần Rust khác libjpeg-turbo
vài phần trăm điểm ảnh, đủ làm trang GT đổi góc (rust/thu-nghiem/anh mục 3). Ghi JPEG cũng ở Python (bộ ghi thuần Rust to hơn, chậm hơn).
"""

import logging
import os
from collections import Counter

import loi_rust

BIEN = 'BANIN_ANH_RUST'
CHE_DO = os.environ.get(BIEN, '').strip().lower()
LECH = Counter()                        # chế độ so: việc (+ loại lệch) → số lần lệch
NHUONG = Counter()                      # việc → số lần bản Rust nhường bản Python
NGUONG_GOC = 0.002                      # góc hai bên lệch quá mức này (0–1 theo cạnh ảnh; 2 px trên ảnh 1.000 px): lệch
NGUONG_DIEM = 3                         # ảnh làm rõ / nắn: điểm ảnh lệch quá ngần này đơn vị …
TI_LE_DIEM = 1e-4                       # … ở quá 0,01 % số điểm ảnh: lệch
_log = logging.getLogger('loi_rust')
_M = loi_rust.nap() if CHE_DO in ('1', 'so') else None
if _M is not None and not hasattr(_M, 'anh_goc_tu_do'):
    _log.warning('module banin_loi bản cũ, chưa có phần ảnh: dùng bản Python')
    _M = None


def bat():
    """Bản Rust có được dùng (chế độ 1 / so và nạp được module)."""
    return _M is not None


def _chon(ten, py, rust, so_kq, m=None, che_do=None):
    """py(), rust() → kết quả cùng dạng; so_kq(Python, Rust) → tên loại lệch hoặc ''. Chế độ 1: bản Rust, lỗi / KhongChac → bản Python.
    Chế độ so: bản Python là kết quả; bản Rust lỗi khi bản Python chạy được là lệch."""
    m = m or _M
    che_do = che_do or CHE_DO
    if m is None or che_do not in ('1', 'so'):
        return py()
    if che_do == '1':
        try:
            return rust()
        except m.KhongChac:
            NHUONG[ten] += 1
            return py()
        except Exception as e:  # noqa: BLE001 — bản Rust hỏng không được làm hỏng việc nhận trang
            NHUONG[ten] += 1
            _log.warning('bản Rust lỗi, dùng bản Python: %s, %s', ten, type(e).__name__)
            return py()
    kq = py()
    try:
        r = rust()
    except m.KhongChac:
        NHUONG[ten] += 1
        return kq
    except Exception as e:  # noqa: BLE001
        _lech(ten, 'loi')
        _log.warning('bản Rust lỗi: %s, %s', ten, type(e).__name__)
        return kq
    try:
        loai = so_kq(kq, r)
    except Exception:  # noqa: BLE001 — phần so không bao giờ làm hỏng kết quả
        loai = 'so_hong'
    if loai:
        _lech(ten, loai)
    return kq


def _lech(ten, loai):
    LECH[f'{ten}:{loai}'] += 1
    n = LECH[f'{ten}:{loai}']
    if n in (1, 10, 100, 1000):
        _log.warning('bản Rust lệch bản Python: %s (%s), lần thứ %d', ten, loai, n)


def _np():
    import numpy as np
    return np


def so_goc(a, b):
    """'' / 'ket_luan' (một bên có góc, một bên không) / 'goc' (cả hai có, lệch quá NGUONG_GOC)."""
    if (a is None) != (b is None):
        return 'ket_luan'
    if a is None:
        return ''
    return 'goc' if max(abs(float(x) - float(y)) for p, q in zip(a, b) for x, y in zip(p, q)) > NGUONG_GOC else ''


def so_anh(a, b):
    """'' / 'co' (khác cỡ) / 'diem' (quá TI_LE_DIEM điểm ảnh lệch quá NGUONG_DIEM) — a, b: mảng numpy cùng kiểu u8."""
    np = _np()
    a, b = np.asarray(a), np.asarray(b)
    if a.shape != b.shape:
        return 'co'
    if not a.size:
        return ''
    lech = np.abs(a.astype('int16') - b.astype('int16')) > NGUONG_DIEM
    return 'diem' if lech.mean() > TI_LE_DIEM else ''


def _bgr(img):
    np = _np()
    img = np.ascontiguousarray(img, dtype=np.uint8)
    if img.ndim != 3 or img.shape[2] != 3:
        raise TypeError('cần ảnh 3 kênh')
    return img.tobytes(), img.shape[1], img.shape[0]


def goc_tu_do(jpeg, loai, py, m=None, che_do=None):
    """cat_giay.goc_tu_do(jpeg, loai) — py: hàm Python đó."""
    def rust():
        import cv2
        np = _np()
        img = cv2.imdecode(np.frombuffer(jpeg, np.uint8), cv2.IMREAD_COLOR)     # như cccd._giai
        if img is None:
            return None
        b, w, h = _bgr(img)
        return (m or _M).anh_goc_tu_do(b, w, h, loai == 'GT')
    return _chon('goc_tu_do', lambda: py(jpeg, loai), rust, so_goc, m, che_do)


def xoay_the(bgr, py, m=None, che_do=None):
    """cccd.xoay_the(bgr). Chế độ 1 vẫn là bản Python (chế độ so vẫn đếm lệch): kiểm chéo 23/11/2026 trên 1.052 ảnh thẻ thật ×4 chiều,
    bản Rust nhường 618 lần (mặt trước không giải được mã QR) nên tính hai lần — chậm hơn bản Python ~55 % (bỏ hẳn phần mã QR, chỉ
    dựa ba dòng MRZ: vẫn chậm hơn ~45 %); một thẻ rxing giải được mã mà zxing-cpp không thấy → khác chiều bản Python."""
    if (che_do or CHE_DO) == '1':
        return py(bgr)
    return _chon('xoay_the', lambda: py(bgr), lambda: (m or _M).anh_xoay_the(*_bgr(bgr)), lambda a, b: '' if a == b else 'chieu',
                 m, che_do)


def lam_ro_the(bgr, py, m=None, che_do=None):
    """cccd.lam_ro_the(bgr) → mảng BGR cùng cỡ."""
    def rust():
        b, w, h = _bgr(bgr)
        return _np().frombuffer((m or _M).anh_lam_ro_the(b, w, h), dtype='uint8').reshape(h, w, 3).copy()
    return _chon('lam_ro_the', lambda: py(bgr), rust, so_anh, m, che_do)


def nan(im, goc, py, m=None, che_do=None):
    """nan.nan(im, goc): ảnh PIL RGB → ảnh PIL đã nắn. Ảnh không phải RGB → bản Python."""
    def rust():
        from PIL import Image
        if im.mode != 'RGB':
            raise TypeError('chỉ nhận ảnh RGB')
        b, w, h = (m or _M).anh_nan(im.tobytes(), im.width, im.height, [[float(x), float(y)] for x, y in goc])
        return Image.frombytes('RGB', (w, h), b)
    return _chon('nan', lambda: py(im, goc), rust, lambda a, b: so_anh(_np().asarray(a), _np().asarray(b)), m, che_do)
