"""
Chọn bản Python hay bản Rust (module `banin_loi`, rust/crates/don) cho các hàm dựng file Word: đơn ĐKĐĐ, Thông báo kết quả, gộp, HTML xem
trước — docs/ke-hoach-rust.md GĐ3.

Biến môi trường BANIN_DON_RUST, đọc một lần lúc nạp (module tìm như scripts/loi_rust.py):
  0 / không đặt   bản Python (mặc định; hàm không bị bọc, không nạp gì)
  1               bản Rust; không có module hay bản Rust không chắc làm trùng thì bản Python
  so              chạy cả hai, trả bản Python, ghi chỗ lệch: tên hàm, số phần của file lệch, số lần — không ghi giá trị (họ tên, CCCD)

Bản Rust trả TaiLieu (dưới) thay cho Document của python-docx; ValueError là kết quả thật, cùng câu với bản Python.
"""

import io
import logging
import os
import posixpath
import zipfile
from collections import Counter
from functools import wraps

import loi_rust

BIEN = 'BANIN_DON_RUST'
CHE_DO = os.environ.get(BIEN, '').strip().lower()
LECH = Counter()                        # chế độ so: hàm → số lời gọi lệch
_log = logging.getLogger('loi_rust')
_M = loi_rust.nap() if CHE_DO in ('1', 'so') else None
if _M is not None and not hasattr(_M, 'don_tao'):
    _log.warning('module banin_loi bản cũ, chưa có phần đơn: dùng bản Python')
    _M = None


class TaiLieu:
    """File Word bản Rust dựng. Ghi ra thì dùng thẳng; hỏi thứ khác (paragraphs, element…) thì mở bằng python-docx rồi trả của nó."""

    def __init__(self, rust):
        self.rust, self.doc = rust, None

    def __getattr__(self, ten):
        if ten in ('rust', 'doc') or ten.startswith('__'):      # copy / pickle hỏi lúc chưa chạy __init__
            raise AttributeError(ten)
        if self.doc is None:
            from docx import Document
            self.doc = Document(io.BytesIO(self.rust.ghi()))
        return getattr(self.doc, ten)

    def nguyen(self):
        """Chưa mở bằng python-docx (mở rồi thì có thể đã bị sửa)."""
        return self.doc is None

    def save(self, f):
        if self.doc is not None:
            return self.doc.save(f)
        b = self.rust.ghi()
        if hasattr(f, 'write'):
            f.write(b)
        else:
            with open(f, 'wb') as g:
                g.write(b)


def _bytes(doc):
    b = io.BytesIO()
    doc.save(b)
    return b.getvalue()


def _chon(goi, so_kq, boc_kq, m, che_do):
    """goi(module, *tham số hàm) → kết quả bản Rust, None = để bản Python làm; so_kq(Python, Rust) → số chỗ lệch."""
    m = m or _M
    che_do = che_do or CHE_DO

    def boc(f):
        if m is None or che_do not in ('1', 'so'):
            return f

        def thu(a, k):
            """(kết quả bản Rust, ValueError của bản Rust); (None, None) = để bản Python làm."""
            try:
                return goi(m, *a, **k), None
            except (UnicodeEncodeError, m.PanicException):
                return None, None
            except ValueError as e:
                return None, e
            except Exception:  # noqa: BLE001 — KhongChac, TypeError, lỗi đọc mẫu…: bản Python chạy và báo lỗi của nó
                return None, None

        @wraps(f)
        def chay(*a, **k):
            r, loi = thu(a, k)
            if loi is not None:
                raise loi
            return f(*a, **k) if r is None else boc_kq(r)

        @wraps(f)
        def so(*a, **k):
            r, loi = thu(a, k)
            try:
                kq = f(*a, **k)
            except Exception as e:
                if r is not None or (loi is not None and str(loi) != str(e)):
                    _lech(f.__name__, 1)
                raise
            try:
                n = 1 if loi is not None else 0 if r is None else so_kq(kq, r)
            except Exception:  # noqa: BLE001 — phần so không bao giờ làm hỏng kết quả
                n = 1
            if n:
                _lech(f.__name__, n)
            return kq
        return chay if che_do == '1' else so
    return boc


def chon(goi, m=None, che_do=None):
    """Decorator cho hàm Python trả Document."""
    return _chon(goi, lambda kq, r: len(so_docx(_bytes(kq), r.ghi())), TaiLieu, m, che_do)


def chon_html(m=None, che_do=None):
    """Decorator cho html_don(doc, …): file do bản Rust dựng (chế độ so: mọi file) thì bản Rust dựng HTML."""
    che = che_do or CHE_DO

    def goi(m, doc, *a, **k):
        if isinstance(doc, TaiLieu) and doc.nguyen():
            return doc.rust.html(*a, **k)
        return m.docx_mo(_bytes(doc)).html(*a, **k) if che == 'so' else None
    return _chon(goi, lambda kq, r: int(kq != r), str, m, che_do)


def chon_gop(m=None, che_do=None):
    """Decorator cho gop(docs)."""
    che = che_do or CHE_DO

    def goi(m, docs):
        if che == 'so':
            return m.tb_gop([m.docx_mo(_bytes(d)) for d in docs])
        return m.tb_gop([d.rust for d in docs]) if all(isinstance(d, TaiLieu) and d.nguyen() for d in docs) else None
    return chon(goi, m, che_do)


def _lech(ten, phan):
    LECH[ten] += 1
    if LECH[ten] in (1, 10, 100, 1000):
        _log.warning('bản Rust lệch bản Python: %s, %d phần (lần thứ %d)', ten, phan, LECH[ten])


# ---------------------------------------------------------------- so hai file Word
W = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'
CO_CHU = (f'{W}t', f'{W}delText', f'{W}instrText')


def _chuan_hoa(b):
    """XML → C14N, bỏ khoảng trắng thụt dòng giữa các thẻ."""
    from lxml import etree
    t = etree.fromstring(b)
    for e in t.iter():
        if not isinstance(e.tag, str):
            continue
        if e.tag not in CO_CHU and e.text and not e.text.strip():
            e.text = None
        if e.tail and not e.tail.strip():
            e.tail = None
    return etree.tostring(t, method='c14n', exclusive=True)


def _quan_he(b, ten):
    from lxml import etree
    goc = posixpath.dirname(posixpath.dirname('/' + ten))

    def dich(e):
        t = e.get('Target')
        return t if e.get('TargetMode') == 'External' else posixpath.normpath(posixpath.join(goc, t))
    return {(e.get('Id'), e.get('Type'), dich(e), e.get('TargetMode') or 'Internal') for e in etree.fromstring(b)}


def _loai(b, cac_phan):
    from lxml import etree
    t = etree.fromstring(b)
    rieng = {e.get('PartName').lower(): e.get('ContentType') for e in t if e.get('PartName')}
    chung = {e.get('Extension').lower(): e.get('ContentType') for e in t if e.get('Extension')}
    return {p: rieng.get('/' + p.lower(), chung.get(p.rsplit('.', 1)[-1].lower())) for p in cac_phan}


def so_docx(a, b):
    """Hai file Word (bytes) → [tên phần khác nhau]: XML so C14N, quan hệ / loại nội dung so theo tập, phần khác so từng byte."""
    za, zb = zipfile.ZipFile(io.BytesIO(a)), zipfile.ZipFile(io.BytesIO(b))
    pa, pb = set(za.namelist()), set(zb.namelist())
    khac = sorted(pa ^ pb)
    for ten in sorted(pa & pb):
        x, y = za.read(ten), zb.read(ten)
        if x == y:
            continue
        if ten.endswith('.rels'):
            cung = _quan_he(x, ten) == _quan_he(y, ten)
        elif ten == '[Content_Types].xml':
            phan = {p for p in pa & pb if p != ten}
            cung = _loai(x, phan) == _loai(y, phan)
        else:
            cung = ten.endswith('.xml') and _chuan_hoa(x) == _chuan_hoa(y)
        if not cung:
            khac.append(ten)
    return khac
