"""
Chọn bản Python hay bản Rust (module `banin_loi`, mã ở rust/crates/loi + rust/crates/py) cho các hàm thuần đã chuyển — docs/ke-hoach-rust.md GĐ2.

Biến môi trường BANIN_LOI_RUST, đọc một lần lúc nạp:
  0 / không đặt   bản Python (mặc định; hàm không bị bọc, không nạp gì)
  1               bản Rust; không có module thì bản Python
  so              chạy cả hai, trả bản Python, ghi chỗ lệch: tên hàm + số lần (hàm ghi file: số chỗ lệch), không ghi giá trị (họ tên, CCCD)

Hàm đọc / ghi file xlsx (choose_read, choose_write, choose_edit): báo cáo Bước 5, bảng rà soát (ocr/review.py), nhật ký quy chủ và áp vào file phân loại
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

ENV_NAME, ENV_FILE = 'BANIN_LOI_RUST', 'BANIN_LOI_RUST_TEP'
MODE = os.environ.get(ENV_NAME, '').strip().lower()
DIFFS = Counter()                        # chế độ so: hàm → số lời gọi lệch
_log = logging.getLogger('loi_rust')


def load(path=None):
    """Module banin_loi (None khi không có / không nạp được). Một bản suốt tiến trình, kể cả khi giao diện nạp lại code."""
    if 'banin_loi' in sys.modules:
        return sys.modules['banin_loi']
    path = path or os.environ.get(ENV_FILE)
    try:
        if not path:
            import banin_loi
            return banin_loi
        spec = importlib.util.spec_from_file_location('banin_loi', path, loader=importlib.machinery.ExtensionFileLoader('banin_loi', str(path)))
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
    except (ImportError, OSError) as e:
        _log.warning('không nạp được lõi Rust, dùng bản Python: %s', type(e).__name__)
        return None
    sys.modules['banin_loi'] = m
    return m


_M = load() if MODE in ('1', 'so') else None


def choose(name, m=None, mode=None):
    """Decorator đặt trên hàm Python đã có bản Rust cùng tên `name` trong banin_loi. Chế độ 0: trả nguyên hàm."""
    m = m or _M
    mode = mode or MODE

    def wrap(py_fn):
        rust_fn = getattr(m, name, None) if mode in ('1', 'so') else None
        if rust_fn is None:
            return py_fn
        fallback = (TypeError, UnicodeEncodeError, m.KhongChac, m.PanicException)

        @wraps(py_fn)
        def run(*args, **kwargs):
            try:
                return rust_fn(*args, **kwargs)
            except fallback:
                return py_fn(*args, **kwargs)

        @wraps(py_fn)
        def compare(*args, **kwargs):
            try:
                rust_result = rust_fn(*args, **kwargs), None
            except fallback:
                return py_fn(*args, **kwargs)
            except (ValueError, SystemExit) as e:          # SystemExit: câu dừng của hàm đọc file (review.read_review)
                rust_result = None, str(e)
            try:
                result = py_fn(*args, **kwargs), None
            except (ValueError, SystemExit) as e:
                if rust_result != (None, str(e)):
                    _record_diff(name)
                raise
            if result != rust_result:
                _record_diff(name)
            return result[0]
        return run if mode == '1' else compare
    return wrap


choose_read = choose         # cho hàm đọc file: không có ca JSON như hàm thuần, so ở tests/test_bao_cao_5_rust.py


def choose_write(name, call, m=None, mode=None):
    """Như `chon`, cho hàm GHI một file xlsx. call(hàm Rust, output, *tham số) gọi bản Rust ghi ra file `output` (None: đúng file của tham số) rồi trả
    kết quả cùng dạng (file output, phần còn lại) với hàm Python. Chế độ so: bản Python ghi thật và là bản trả về; bản Rust ghi file tạm, so từng
    ô (trung_tam/so_xlsx.py) rồi xóa, chỉ ghi số chỗ lệch."""
    m = m or _M
    mode = mode or MODE

    def wrap(py_fn):
        rust_fn = getattr(m, name, None) if mode in ('1', 'so') else None
        if rust_fn is None:
            return py_fn
        fallback = (TypeError, UnicodeEncodeError, m.KhongChac, m.PanicException)

        @wraps(py_fn)
        def run(*args, **kwargs):
            try:
                return call(rust_fn, None, *args, **kwargs)
            except fallback:
                return py_fn(*args, **kwargs)

        @wraps(py_fn)
        def compare(*args, **kwargs):
            result = py_fn(*args, **kwargs)
            try:
                with tempfile.TemporaryDirectory(prefix='banin_so_', ignore_cleanup_errors=True) as temp_dir:
                    output = Path(temp_dir) / 'rust.xlsx'
                    rust_result = call(rust_fn, output, *args, **kwargs)
                    diff_count = len(_xlsx_compare().number_of(result[0], output)) + (rust_result[1:] != result[1:])
            except fallback as e:
                _log.info('lõi Rust nhường bản Python: %s, %s', name, type(e).__name__)
            except Exception as e:                          # noqa: BLE001 — so hỏng không được làm hỏng việc đã ghi xong
                _log.warning('không so được bản Rust: %s, %s', name, type(e).__name__)
            else:
                if diff_count:
                    DIFFS[name] += diff_count
                    _log.warning('lõi Rust lệch bản Python: %s, %d chỗ', name, diff_count)
            return result
        return run if mode == '1' else compare
    return wrap


def _call_with_output(rust_fn, output, *args, **kwargs):
    """Gọi bản Rust của hàm sửa tại chỗ: tham số `ra` thêm ở cuối."""
    return rust_fn(*args, **kwargs, ra=output)


def choose_edit(name, call=_call_with_output, file_index=0, m=None, mode=None):
    """Như `choose_write`, cho hàm ghi một file xlsx mà tham số thứ `file_index` là đường dẫn file đó (0: sửa tại chỗ file của tham số đầu).
    call(hàm Rust, output, *tham số): output None = làm đúng việc của hàm Python; output khác None = ghi kết quả ra `output` (không sao lưu, không kiểm giờ
    sửa). Chế độ so: chép file trước khi bản Python chạy; bản Python chạy thật và là bản trả về; bản Rust chạy trên bản chép (cùng tên file,
    cùng tên thư mục cha — câu lỗi, tên sao lưu như nhau) ghi ra file tạm; so kết quả trả về, có ghi / không ghi, và từng ô (trung_tam/
    so_xlsx.py); chỉ ghi số chỗ lệch. Bản Rust ném lỗi (trừ OSError của thư mục tạm) khi bản Python chạy được cũng là lệch; chuẩn bị so
    hỏng thì chỉ chạy bản Python."""
    m = m or _M
    mode = mode or MODE

    def wrap(py_fn):
        rust_fn = getattr(m, name, None) if mode in ('1', 'so') else None
        if rust_fn is None:
            return py_fn
        fallback = (TypeError, UnicodeEncodeError, m.KhongChac, m.PanicException)

        @wraps(py_fn)
        def run(*args, **kwargs):
            try:
                return call(rust_fn, None, *args, **kwargs)
            except fallback:
                return py_fn(*args, **kwargs)

        @wraps(py_fn)
        def compare(*args, **kwargs):
            with ExitStack() as stack:
                try:
                    temp_dir = stack.enter_context(tempfile.TemporaryDirectory(prefix='banin_so_', ignore_cleanup_errors=True))
                    file_path = Path(args[file_index])
                    before = _file_stamp(file_path)
                    args2 = list(args)
                    if file_index == 0:
                        args2[0] = Path(temp_dir) / 'goc' / file_path.parent.name / file_path.name
                        args2[0].parent.mkdir(parents=True)
                        if before is not None:
                            shutil.copy2(file_path, args2[0])
                except Exception as e:                      # noqa: BLE001 — chuẩn bị so hỏng (thư mục tạm đầy, file bị khóa…): chỉ chạy bản Python
                    _log.warning('không so được bản Rust: %s, %s', name, type(e).__name__)
                    return py_fn(*args, **kwargs)
                result = py_fn(*args, **kwargs)
                output = Path(temp_dir) / 'rust.xlsx'
                try:
                    rust_result = call(rust_fn, output, *args2, **kwargs)
                except fallback as e:
                    _log.info('lõi Rust nhường bản Python: %s, %s', name, type(e).__name__)
                    return result
                except OSError as e:                        # đọc / ghi trong thư mục tạm hỏng: không so được
                    _log.warning('không so được bản Rust: %s, %s', name, type(e).__name__)
                    return result
                except (Exception, SystemExit) as e:        # noqa: BLE001 — bản Python chạy được mà bản Rust ném lỗi: lệch
                    DIFFS[name] += 1
                    _log.warning('lõi Rust lệch bản Python: %s, bản Rust ném %s', name, type(e).__name__)
                    return result
                try:
                    written = file_path.is_file() and _file_stamp(file_path) != before
                    diff_count = (rust_result != result) + (written != output.is_file())
                    if written and output.is_file():
                        with open(file_path, 'rb') as x, open(output, 'rb') as y:          # đối tượng file: openpyxl không xét đuôi (.xlsx.tmp)
                            diff_count += len(_xlsx_compare().number_of(x, y))
                except Exception as e:                      # noqa: BLE001 — so hỏng không được làm hỏng việc đã ghi xong
                    _log.warning('không so được bản Rust: %s, %s', name, type(e).__name__)
                else:
                    if diff_count:
                        DIFFS[name] += diff_count
                        _log.warning('lõi Rust lệch bản Python: %s, %d chỗ', name, diff_count)
            return result
        return run if mode == '1' else compare
    return wrap


def _file_stamp(file_path):
    """Dấu của file để biết bản Python có ghi không: giờ sửa, cỡ và băm nội dung (giờ sửa một mình không đủ — hai lần ghi sát
    nhau trong cùng nhịp đồng hồ Windows giữ nguyên giờ sửa); None nếu chưa có file."""
    if not file_path.is_file():
        return None
    stat_result = file_path.stat()
    return stat_result.st_mtime_ns, stat_result.st_size, hashlib.sha256(file_path.read_bytes()).digest()


def _xlsx_compare():
    """Module trung_tam/so_xlsx.py nạp theo đường dẫn: script chạy ngoài máy chủ không có trung_tam trong sys.path."""
    path = Path(__file__).resolve().parents[1] / 'trung_tam' / 'so_xlsx.py'
    spec = importlib.util.spec_from_file_location('so_xlsx', path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _record_diff(name):
    DIFFS[name] += 1
    if DIFFS[name] in (1, 10, 100, 1000):
        _log.warning('lõi Rust lệch bản Python: %s, %d lời gọi', name, DIFFS[name])
