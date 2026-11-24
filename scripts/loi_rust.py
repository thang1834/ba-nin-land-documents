"""
Chọn bản Python hay bản Rust (module `banin_loi`, mã ở rust/crates/loi + rust/crates/py) cho các hàm thuần đã chuyển — docs/ke-hoach-rust.md GĐ2.

Biến môi trường BANIN_LOI_RUST, đọc một lần lúc nạp:
  0 / không đặt   bản Python (mặc định; hàm không bị bọc, không nạp gì)
  1               bản Rust; không có module thì bản Python
  so              chạy cả hai, trả bản Python, ghi chỗ lệch: tên hàm + số lần (hàm ghi file: số chỗ lệch), không ghi giá trị (họ tên, CCCD)

Hàm đọc / ghi file xlsx (chon_doc, chon_ghi, chon_sua): báo cáo Bước 5, bảng rà soát (ocr/review.py), nhật ký quy chủ và áp vào file phân loại
(quy_chu.py), chia bảng rà soát (ui/core/chia_gop_ra_soat.py) — danh sách ở rust/README.md.

Module tìm ở: BANIN_LOI_RUST_TEP (đường dẫn file .pyd / .so / .dll đã dựng), rồi `import banin_loi`.

Bản Rust nhường bản Python khi: kiểu tham số không nhận (TypeError), đầu vào ngoài phạm vi làm trùng (KhongChac), chuỗi có surrogate lẻ
(UnicodeEncodeError), lỗi trong Rust (PanicException). ValueError là kết quả thật (cùng câu với bản Python) nên ném tiếp.
"""

import hashlib
import importlib.machinery
import importlib.util
import logging
import os
import shutil
import sys
import tempfile
from collections import Counter
from contextlib import ExitStack
from functools import wraps
from pathlib import Path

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
            except (ValueError, SystemExit) as e:          # SystemExit: câu dừng của hàm đọc file (review.read_review)
                rs = None, str(e)
            try:
                kq = f(*a, **k), None
            except (ValueError, SystemExit) as e:
                if rs != (None, str(e)):
                    _lech(ten)
                raise
            if kq != rs:
                _lech(ten)
            return kq[0]
        return chay if che_do == '1' else so
    return boc


chon_doc = chon         # cho hàm đọc file: không có ca JSON như hàm thuần, so ở tests/test_bao_cao_5_rust.py


def chon_ghi(ten, goi, m=None, che_do=None):
    """Như `chon`, cho hàm GHI một file xlsx. goi(ham Rust, ra, *tham số) gọi bản Rust ghi ra file `ra` (None: đúng file của tham số) rồi trả
    kết quả cùng dạng (file ra, phần còn lại) với hàm Python. Chế độ so: bản Python ghi thật và là bản trả về; bản Rust ghi file tạm, so từng
    ô (trung_tam/so_xlsx.py) rồi xóa, chỉ ghi số chỗ lệch."""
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
                return goi(g, None, *a, **k)
            except nhuong:
                return f(*a, **k)

        @wraps(f)
        def so(*a, **k):
            kq = f(*a, **k)
            try:
                with tempfile.TemporaryDirectory(prefix='banin_so_', ignore_cleanup_errors=True) as tam:
                    ra = Path(tam) / 'rust.xlsx'
                    rs = goi(g, ra, *a, **k)
                    lech = len(_so_xlsx().so(kq[0], ra)) + (rs[1:] != kq[1:])
            except nhuong as e:
                _log.info('lõi Rust nhường bản Python: %s, %s', ten, type(e).__name__)
            except Exception as e:                          # noqa: BLE001 — so hỏng không được làm hỏng việc đã ghi xong
                _log.warning('không so được bản Rust: %s, %s', ten, type(e).__name__)
            else:
                if lech:
                    LECH[ten] += lech
                    _log.warning('lõi Rust lệch bản Python: %s, %d chỗ', ten, lech)
            return kq
        return chay if che_do == '1' else so
    return boc


def _goi_ra(g, ra, *a, **k):
    """Gọi bản Rust của hàm sửa tại chỗ: tham số `ra` thêm ở cuối."""
    return g(*a, **k, ra=ra)


def chon_sua(ten, goi=_goi_ra, tep=0, m=None, che_do=None):
    """Như `chon_ghi`, cho hàm ghi một file xlsx mà tham số thứ `tep` là đường dẫn file đó (0: sửa tại chỗ file của tham số đầu).
    goi(hàm Rust, ra, *tham số): ra None = làm đúng việc của hàm Python; ra khác None = ghi kết quả ra `ra` (không sao lưu, không kiểm giờ
    sửa). Chế độ so: chép file trước khi bản Python chạy; bản Python chạy thật và là bản trả về; bản Rust chạy trên bản chép (cùng tên file,
    cùng tên thư mục cha — câu lỗi, tên sao lưu như nhau) ghi ra file tạm; so kết quả trả về, có ghi / không ghi, và từng ô (trung_tam/
    so_xlsx.py); chỉ ghi số chỗ lệch. Bản Rust ném lỗi (trừ OSError của thư mục tạm) khi bản Python chạy được cũng là lệch; chuẩn bị so
    hỏng thì chỉ chạy bản Python."""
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
                return goi(g, None, *a, **k)
            except nhuong:
                return f(*a, **k)

        @wraps(f)
        def so(*a, **k):
            with ExitStack() as st:
                try:
                    tam = st.enter_context(tempfile.TemporaryDirectory(prefix='banin_so_', ignore_cleanup_errors=True))
                    p = Path(a[tep])
                    truoc = _dau_tep(p)
                    a2 = list(a)
                    if tep == 0:
                        a2[0] = Path(tam) / 'goc' / p.parent.name / p.name
                        a2[0].parent.mkdir(parents=True)
                        if truoc is not None:
                            shutil.copy2(p, a2[0])
                except Exception as e:                      # noqa: BLE001 — chuẩn bị so hỏng (thư mục tạm đầy, file bị khóa…): chỉ chạy bản Python
                    _log.warning('không so được bản Rust: %s, %s', ten, type(e).__name__)
                    return f(*a, **k)
                kq = f(*a, **k)
                ra = Path(tam) / 'rust.xlsx'
                try:
                    rs = goi(g, ra, *a2, **k)
                except nhuong as e:
                    _log.info('lõi Rust nhường bản Python: %s, %s', ten, type(e).__name__)
                    return kq
                except OSError as e:                        # đọc / ghi trong thư mục tạm hỏng: không so được
                    _log.warning('không so được bản Rust: %s, %s', ten, type(e).__name__)
                    return kq
                except (Exception, SystemExit) as e:        # noqa: BLE001 — bản Python chạy được mà bản Rust ném lỗi: lệch
                    LECH[ten] += 1
                    _log.warning('lõi Rust lệch bản Python: %s, bản Rust ném %s', ten, type(e).__name__)
                    return kq
                try:
                    ghi = p.is_file() and _dau_tep(p) != truoc
                    lech = (rs != kq) + (ghi != ra.is_file())
                    if ghi and ra.is_file():
                        with open(p, 'rb') as x, open(ra, 'rb') as y:          # đối tượng file: openpyxl không xét đuôi (.xlsx.tmp)
                            lech += len(_so_xlsx().so(x, y))
                except Exception as e:                      # noqa: BLE001 — so hỏng không được làm hỏng việc đã ghi xong
                    _log.warning('không so được bản Rust: %s, %s', ten, type(e).__name__)
                else:
                    if lech:
                        LECH[ten] += lech
                        _log.warning('lõi Rust lệch bản Python: %s, %d chỗ', ten, lech)
            return kq
        return chay if che_do == '1' else so
    return boc


def _dau_tep(p):
    """Dấu của file để biết bản Python có ghi không: giờ sửa, cỡ và băm nội dung (giờ sửa một mình không đủ — hai lần ghi sát
    nhau trong cùng nhịp đồng hồ Windows giữ nguyên giờ sửa); None nếu chưa có file."""
    if not p.is_file():
        return None
    st = p.stat()
    return st.st_mtime_ns, st.st_size, hashlib.sha256(p.read_bytes()).digest()


def _so_xlsx():
    """Module trung_tam/so_xlsx.py nạp theo đường dẫn: script chạy ngoài máy chủ không có trung_tam trong sys.path."""
    tep = Path(__file__).resolve().parents[1] / 'trung_tam' / 'so_xlsx.py'
    spec = importlib.util.spec_from_file_location('so_xlsx', tep)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _lech(ten):
    LECH[ten] += 1
    if LECH[ten] in (1, 10, 100, 1000):
        _log.warning('lõi Rust lệch bản Python: %s, %d lời gọi', ten, LECH[ten])
