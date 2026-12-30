"""
Chọn bản Python hay bản Rust (module `banin_loi`, rust/crates/don) cho các hàm dựng file Word: đơn ĐKĐĐ, Thông báo kết quả, gộp, HTML xem
trước — docs/ke-hoach-rust.md GĐ3.

Biến môi trường BANIN_DON_RUST, đọc một lần lúc nạp (module tìm như scripts/loi_rust.py):
  0 / không đặt   bản Python (mặc định; hàm không bị bọc, không nạp gì)
  1               bản Rust; không có module hay bản Rust không chắc làm trùng thì bản Python
  so              chạy cả hai, trả bản Python, ghi chỗ lệch: tên hàm, số phần của file lệch, số lần — không ghi giá trị (họ tên, CCCD)

Bản Rust trả RustDocument (dưới) thay cho Document của python-docx; ValueError là kết quả thật, cùng câu với bản Python.
"""

import io
import logging
import os
import posixpath
import zipfile
from collections import Counter
from functools import wraps

import loi_rust

ENV_NAME = 'BANIN_DON_RUST'
MODE = os.environ.get(ENV_NAME, '').strip().lower()
DIFFS = Counter()                        # chế độ so: hàm → số lời gọi lệch
_log = logging.getLogger('loi_rust')
_M = loi_rust.load() if MODE in ('1', 'so') else None
if _M is not None and not hasattr(_M, 'don_tao'):
    _log.warning('module banin_loi bản cũ, chưa có phần đơn: dùng bản Python')
    _M = None


class RustDocument:
    """File Word bản Rust dựng. Ghi ra thì dùng thẳng; hỏi thứ khác (paragraphs, element…) thì mở bằng python-docx rồi trả của nó."""

    def __init__(self, rust):
        self.rust, self.read = rust, None

    def __getattr__(self, name):
        if name in ('rust', 'doc') or name.startswith('__'):      # copy / pickle hỏi lúc chưa chạy __init__
            raise AttributeError(name)
        if self.read is None:
            from docx import Document
            self.read = Document(io.BytesIO(self.rust.ghi()))
        return getattr(self.read, name)

    def is_pristine(self):
        """Chưa mở bằng python-docx (mở rồi thì có thể đã bị sửa)."""
        return self.read is None

    def save(self, f):
        if self.read is not None:
            return self.read.save(f)
        b = self.rust.ghi()
        if hasattr(f, 'write'):
            f.write(b)
        else:
            with open(f, 'wb') as g:
                g.write(b)


def _bytes(read):
    b = io.BytesIO()
    read.save(b)
    return b.getvalue()


def _wrap(call, diff_count, wrap_result, m, mode):
    """call(module, *tham số hàm) → kết quả bản Rust, None = để bản Python làm; diff_count(Python, Rust) → số chỗ lệch."""
    m = m or _M
    mode = mode or MODE

    def decorate(f):
        if m is None or mode not in ('1', 'so'):
            return f

        def try_rust(a, k):
            """(kết quả bản Rust, ValueError của bản Rust); (None, None) = để bản Python làm."""
            try:
                return call(m, *a, **k), None
            except (UnicodeEncodeError, m.PanicException):
                return None, None
            except ValueError as e:
                return None, e
            except Exception:  # noqa: BLE001 — KhongChac, TypeError, lỗi đọc mẫu…: bản Python chạy và báo lỗi của nó
                return None, None

        @wraps(f)
        def run_rust(*a, **k):
            r, error = try_rust(a, k)
            if error is not None:
                raise error
            return f(*a, **k) if r is None else wrap_result(r)

        @wraps(f)
        def run_compare(*a, **k):
            r, error = try_rust(a, k)
            try:
                result = f(*a, **k)
            except Exception as e:
                if r is not None or (error is not None and str(error) != str(e)):
                    _record_diff(f.__name__, 1)
                raise
            try:
                n = 1 if error is not None else 0 if r is None else diff_count(result, r)
            except Exception:  # noqa: BLE001 — phần so không bao giờ làm hỏng kết quả
                n = 1
            if n:
                _record_diff(f.__name__, n)
            return result
        return run_rust if mode == '1' else run_compare
    return decorate


def choose(call, m=None, mode=None):
    """Decorator cho hàm Python trả Document."""
    return _wrap(call, lambda result, r: len(number_docx(_bytes(result), r.ghi())), RustDocument, m, mode)


def choose_html(m=None, mode=None):
    """Decorator cho form_html(doc, …): file do bản Rust dựng (chế độ so: mọi file) thì bản Rust dựng HTML.
    Tham số Python title/auto_print/font (đợt 188, #1045) dịch sang tên phía Rust tieu_de/tu_in/phong khi gọi html()."""
    mode_value = mode or MODE

    def call(m, read, *a, **k):
        rust_kwargs = {{'title': 'tieu_de', 'auto_print': 'tu_in', 'font': 'phong'}.get(name, name): value
                       for name, value in k.items()}
        if isinstance(read, RustDocument) and read.is_pristine():
            return read.rust.html(*a, **rust_kwargs)
        return m.docx_mo(_bytes(read)).html(*a, **rust_kwargs) if mode_value == 'so' else None
    return _wrap(call, lambda result, r: int(result != r), str, m, mode)


def choose_merge(m=None, mode=None):
    """Decorator cho gop(docs)."""
    mode_value = mode or MODE

    def call(m, documents):
        if mode_value == 'so':
            return m.tb_gop([m.docx_mo(_bytes(d)) for d in documents])
        return m.tb_gop([d.rust for d in documents]) if all(isinstance(d, RustDocument) and d.is_pristine() for d in documents) else None
    return choose(call, m, mode)


def _record_diff(name, parts):
    DIFFS[name] += 1
    if DIFFS[name] in (1, 10, 100, 1000):
        _log.warning('bản Rust lệch bản Python: %s, %d phần (lần thứ %d)', name, parts, DIFFS[name])


# ---------------------------------------------------------------- so hai file Word
W = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'
TEXT_ELEMENTS = (f'{W}t', f'{W}delText', f'{W}instrText')


def _canonicalize(b):
    """XML → C14N, bỏ khoảng trắng thụt dòng giữa các thẻ."""
    from lxml import etree
    t = etree.fromstring(b)
    for e in t.iter():
        if not isinstance(e.tag, str):
            continue
        if e.tag not in TEXT_ELEMENTS and e.text and not e.text.strip():
            e.text = None
        if e.tail and not e.tail.strip():
            e.tail = None
    return etree.tostring(t, method='c14n', exclusive=True)


def _relationships(b, name):
    from lxml import etree
    base = posixpath.dirname(posixpath.dirname('/' + name))

    def target(e):
        t = e.get('Target')
        return t if e.get('TargetMode') == 'External' else posixpath.normpath(posixpath.join(base, t))
    return {(e.get('Id'), e.get('Type'), target(e), e.get('TargetMode') or 'Internal') for e in etree.fromstring(b)}


def _content_types(b, part_names):
    from lxml import etree
    t = etree.fromstring(b)
    by_part = {e.get('PartName').lower(): e.get('ContentType') for e in t if e.get('PartName')}
    by_extension = {e.get('Extension').lower(): e.get('ContentType') for e in t if e.get('Extension')}
    return {p: by_part.get('/' + p.lower(), by_extension.get(p.rsplit('.', 1)[-1].lower())) for p in part_names}


def number_docx(a, b):
    """Hai file Word (bytes) → [tên phần khác nhau]: XML so C14N, quan hệ / loại nội dung so theo tập, phần khác so từng byte."""
    za, zb = zipfile.ZipFile(io.BytesIO(a)), zipfile.ZipFile(io.BytesIO(b))
    pa, pb = set(za.namelist()), set(zb.namelist())
    different = sorted(pa ^ pb)
    for name in sorted(pa & pb):
        x, y = za.read(name), zb.read(name)
        if x == y:
            continue
        if name.endswith('.rels'):
            same = _relationships(x, name) == _relationships(y, name)
        elif name == '[Content_Types].xml':
            parts = {p for p in pa & pb if p != name}
            same = _content_types(x, parts) == _content_types(y, parts)
        else:
            same = name.endswith('.xml') and _canonicalize(x) == _canonicalize(y)
        if not same:
            different.append(name)
    return different
