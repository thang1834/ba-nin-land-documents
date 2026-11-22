"""
Chọn bản Python hay bản Rust (module `banin_loi`, mã ở rust/crates/loi + rust/crates/py) cho các hàm thuần đã chuyển — docs/ke-hoach-rust.md GĐ2.

Biến môi trường BANIN_LOI_RUST, đọc một lần lúc nạp:
  0 / không đặt   bản Python (mặc định; hàm không bị bọc, không nạp gì)
  1               bản Rust; không có module thì bản Python
  so              chạy cả hai, trả bản Python, ghi chỗ lệch: tên hàm + số lần, không ghi giá trị (họ tên, CCCD)

Module tìm ở: BANIN_LOI_RUST_TEP (đường dẫn file .pyd / .so / .dll đã dựng), rồi `import banin_loi`.

Bản Rust nhường bản Python khi: kiểu tham số không nhận (TypeError), đầu vào ngoài phạm vi làm trùng (KhongChac), chuỗi có surrogate lẻ
(UnicodeEncodeError), lỗi trong Rust (PanicException). ValueError là kết quả thật (cùng câu với bản Python) nên ném tiếp.
"""

import importlib.machinery
import importlib.util
import logging
import os
import sys
from collections import Counter
from functools import wraps

BIEN, BIEN_TEP = 'BANIN_LOI_RUST', 'BANIN_LOI_RUST_TEP'
CHE_DO = os.environ.get(BIEN, '').strip().lower()
LECH = Counter()                        # chế độ so: hàm → số lời gọi lệch
_log = logging.getLogger('loi_rust')


def nap(tep=None):
    """Module banin_loi (None khi không có / không nạp được). Một bản suốt tiến trình, kể cả khi giao diện nạp lại code."""
    if 'banin_loi' in sys.modules:
        return sys.modules['banin_loi']
    tep = tep or os.environ.get(BIEN_TEP)
    try:
        if not tep:
            import banin_loi
            return banin_loi
        spec = importlib.util.spec_from_file_location('banin_loi', tep, loader=importlib.machinery.ExtensionFileLoader('banin_loi', str(tep)))
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
    except (ImportError, OSError) as e:
        _log.warning('không nạp được lõi Rust, dùng bản Python: %s', type(e).__name__)
        return None
    sys.modules['banin_loi'] = m
    return m


_M = nap() if CHE_DO in ('1', 'so') else None


def chon(ten, m=None, che_do=None):
    """Decorator đặt trên hàm Python đã có bản Rust cùng tên `ten` trong banin_loi. Chế độ 0: trả nguyên hàm."""
    m = m or _M
    che_do = che_do or CHE_DO

    def boc(f):
        g = getattr(m, ten, None) if che_do in ('1', 'so') else None
        if g is None:
            return f
        nhuong = (TypeError, UnicodeEncodeError, m.KhongChac, m.PanicException)

        @wraps(f)
        def chay(*a, **k):
            try:
                return g(*a, **k)
            except nhuong:
                return f(*a, **k)

        @wraps(f)
        def so(*a, **k):
            try:
                rs = g(*a, **k), None
            except nhuong:
                return f(*a, **k)
            except ValueError as e:
                rs = None, str(e)
            try:
                kq = f(*a, **k), None
            except ValueError as e:
                if rs != (None, str(e)):
                    _lech(ten)
                raise
            if kq != rs:
                _lech(ten)
            return kq[0]
        return chay if che_do == '1' else so
    return boc


def _lech(ten):
    LECH[ten] += 1
    if LECH[ten] in (1, 10, 100, 1000):
        _log.warning('lõi Rust lệch bản Python: %s, %d lời gọi', ten, LECH[ten])
