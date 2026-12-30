"""
Chọn bản Python hay bản Rust (module `banin_loi`, rust/crates/anh) cho phần ảnh máy chủ trung tâm làm khi nhận trang — docs/ke-hoach-rust.md
GĐ5: tự dò 4 góc (paper_cut.goc_tu_do), nắn theo góc (nan.nan), chiều thẻ (cccd.rotate_card), làm rõ thẻ (cccd.clarify_card). Gắn ở
trung_tam/tiep_nhan.py (_goc_tu_do, _nhan_gt, _the_bgr, jpeg_trang — cả phần ảnh của đọc mã bìa).

Biến môi trường BANIN_ANH_RUST, đọc một lần lúc nạp (module tìm như scripts/loi_rust.py):
  0 / không đặt   bản Python (mặc định; không nạp gì, hàm Python chạy như cũ)
  1               bản Rust; không có module, bản Rust không chắc (KhongChac) hay lỗi → bản Python. Chiều thẻ (rotate_card) vẫn bản
                  Python: bản Rust không nhanh hơn (kiểm chéo 23/11/2026)
  so              chạy cả hai, trả bản Python, chỉ đếm lệch (MISMATCHES): góc khác kết luận (một bên có góc, một bên không), góc lệch quá
                  CORNER_TOLERANCE, chiều thẻ khác, ảnh làm rõ / nắn khác quá PIXEL_TOLERANCE ở quá PIXEL_RATIO điểm ảnh — không ghi ảnh, góc, giá trị

Giải nén JPEG luôn ở phía Python (OpenCV / Pillow — libjpeg-turbo) rồi đưa điểm ảnh sang Rust: bộ giải nén thuần Rust khác libjpeg-turbo
vài phần trăm điểm ảnh, đủ làm trang GT đổi góc (rust/thu-nghiem/anh mục 3). Ghi JPEG cũng ở Python (bộ ghi thuần Rust to hơn, chậm hơn).
"""

import logging
import os
from collections import Counter

import loi_rust

ENV_NAME = 'BANIN_ANH_RUST'
MODE = os.environ.get(ENV_NAME, '').strip().lower()
MISMATCHES = Counter()                        # chế độ so: việc (+ loại lệch) → số lần lệch
FALLBACKS = Counter()                         # việc → số lần bản Rust nhường bản Python
CORNER_TOLERANCE = 0.002                      # góc hai bên lệch quá mức này (0–1 theo cạnh ảnh; 2 px trên ảnh 1.000 px): lệch
PIXEL_TOLERANCE = 3                         # ảnh làm rõ / nắn: điểm ảnh lệch quá ngần này đơn vị …
PIXEL_RATIO = 1e-4                       # … ở quá 0,01 % số điểm ảnh: lệch
_log = logging.getLogger('loi_rust')
_MODULE = loi_rust.load() if MODE in ('1', 'so') else None
if _MODULE is not None and not hasattr(_MODULE, 'anh_goc_tu_do'):
    _log.warning('module banin_loi bản cũ, chưa có phần ảnh: dùng bản Python')
    _MODULE = None


def enabled():
    """Bản Rust có được dùng (chế độ 1 / so và nạp được module)."""
    return _MODULE is not None


def _choose(name, py, rust, compare, module=None, mode=None):
    """py(), rust() → kết quả cùng dạng; so_kq(Python, Rust) → tên loại lệch hoặc ''. Chế độ 1: bản Rust, lỗi / KhongChac → bản Python.
    Chế độ so: bản Python là kết quả; bản Rust lỗi khi bản Python chạy được là lệch."""
    module = module or _MODULE
    mode = mode or MODE
    if module is None or mode not in ('1', 'so'):
        return py()
    if mode == '1':
        try:
            return rust()
        except module.KhongChac:
            FALLBACKS[name] += 1
            return py()
        except Exception as error:  # noqa: BLE001 — bản Rust hỏng không được làm hỏng việc nhận trang
            FALLBACKS[name] += 1
            _log.warning('bản Rust lỗi, dùng bản Python: %s, %s', name, type(error).__name__)
            return py()
    result = py()
    try:
        rust_result = rust()
    except module.KhongChac:
        FALLBACKS[name] += 1
        return result
    except Exception as error:  # noqa: BLE001
        _count_mismatch(name, 'loi')
        _log.warning('bản Rust lỗi: %s, %s', name, type(error).__name__)
        return result
    try:
        kind = compare(result, rust_result)
    except Exception:  # noqa: BLE001 — phần so không bao giờ làm hỏng kết quả
        kind = 'so_hong'
    if kind:
        _count_mismatch(name, kind)
    return result


def _count_mismatch(name, kind):
    MISMATCHES[f'{name}:{kind}'] += 1
    count = MISMATCHES[f'{name}:{kind}']
    if count in (1, 10, 100, 1000):
        _log.warning('bản Rust lệch bản Python: %s (%s), lần thứ %d', name, kind, count)


def _np():
    import numpy as np
    return np


def compare_corners(a, b):
    """'' / 'ket_luan' (một bên có góc, một bên không) / 'goc' (cả hai có, lệch quá CORNER_TOLERANCE)."""
    if (a is None) != (b is None):
        return 'ket_luan'
    if a is None:
        return ''
    return 'goc' if max(abs(float(x) - float(y)) for p, q in zip(a, b) for x, y in zip(p, q)) > CORNER_TOLERANCE else ''


def compare_images(a, b):
    """'' / 'co' (khác cỡ) / 'diem' (quá PIXEL_RATIO điểm ảnh lệch quá PIXEL_TOLERANCE) — a, b: mảng numpy cùng kiểu u8."""
    np = _np()
    a, b = np.asarray(a), np.asarray(b)
    if a.shape != b.shape:
        return 'co'
    if not a.size:
        return ''
    over = np.abs(a.astype('int16') - b.astype('int16')) > PIXEL_TOLERANCE
    return 'diem' if over.mean() > PIXEL_RATIO else ''


def _bgr(image):
    np = _np()
    image = np.ascontiguousarray(image, dtype=np.uint8)
    if image.ndim != 3 or image.shape[2] != 3:
        raise TypeError('cần ảnh 3 kênh')
    return image.tobytes(), image.shape[1], image.shape[0]


def detect_corners(jpeg, kind, py, module=None, mode=None):
    """paper_cut.goc_tu_do(jpeg, loai) — py: hàm Python đó."""
    def rust():
        import cv2
        np = _np()
        image = cv2.imdecode(np.frombuffer(jpeg, np.uint8), cv2.IMREAD_COLOR)     # như cccd._explain
        if image is None:
            return None
        data, width, height = _bgr(image)
        return (module or _MODULE).anh_goc_tu_do(data, width, height, kind == 'GT')
    return _choose('goc_tu_do', lambda: py(jpeg, kind), rust, compare_corners, module, mode)


def orient_card(bgr, py, module=None, mode=None):
    """cccd.rotate_card(bgr). Chế độ 1 vẫn là bản Python (chế độ so vẫn đếm lệch): kiểm chéo 23/11/2026 trên 1.052 ảnh thẻ thật ×4 chiều,
    bản Rust nhường 618 lần (mặt trước không giải được mã QR) nên tính hai lần — chậm hơn bản Python ~55 % (bỏ hẳn phần mã QR, chỉ
    dựa ba dòng MRZ: vẫn chậm hơn ~45 %); một thẻ rxing giải được mã mà zxing-cpp không thấy → khác chiều bản Python."""
    if (mode or MODE) == '1':
        return py(bgr)
    return _choose('xoay_the', lambda: py(bgr), lambda: (module or _MODULE).anh_xoay_the(*_bgr(bgr)), lambda a, b: '' if a == b else 'chieu',
                 module, mode)


def enhance_card(bgr, py, module=None, mode=None):
    """cccd.clarify_card(bgr) → mảng BGR cùng cỡ."""
    def rust():
        data, width, height = _bgr(bgr)
        return _np().frombuffer((module or _MODULE).anh_lam_ro_the(data, width, height), dtype='uint8').reshape(height, width, 3).copy()
    return _choose('lam_ro_the', lambda: py(bgr), rust, compare_images, module, mode)


def flatten_page(image, corners, py, module=None, mode=None):
    """nan.nan(im, goc): ảnh PIL RGB → ảnh PIL đã nắn. Ảnh không phải RGB → bản Python."""
    def rust():
        from PIL import Image
        if image.mode != 'RGB':
            raise TypeError('chỉ nhận ảnh RGB')
        data, width, height = (module or _MODULE).anh_nan(image.tobytes(), image.width, image.height, [[float(x), float(y)] for x, y in corners])
        return Image.frombytes('RGB', (width, height), data)
    return _choose('nan', lambda: py(image, corners), rust, lambda a, b: compare_images(_np().asarray(a), _np().asarray(b)), module, mode)
