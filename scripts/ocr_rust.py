"""
Chọn bản Python hay bản Rust (module `banin_loi`, rust/crates/ocr) cho RapidOCR — `toa_do.row_frames`, nên mọi chỗ đọc chữ bằng
RapidOCR đi theo: đọc mã bìa của trang Tiếp nhận (code_suggestion.read_code / read_code_region), Đổi tên theo mã GCN, khung ô của Bước 4 — docs/
ke-hoach-rust.md GĐ5.

Biến môi trường BANIN_OCR_RUST, đọc một lần lúc nạp (module tìm như scripts/loi_rust.py):
  0 / không đặt   bản Python (mặc định; khung_dong không bị bọc, không nạp gì)
  1               bản Rust; không có module / không nạp được mô hình (thiếu thư viện onnxruntime, sai bản…) / lỗi → bản Python
  so              chạy cả hai, trả bản Python, chỉ đếm lệch (DIFFS): số lời gọi lệch, số dòng lệch (chữ, khung lệch quá FRAME_TOLERANCE hay
                  điểm lệch quá SCORE_TOLERANCE) — không ghi chữ, không ghi ảnh

Biến môi trường BANIN_MA_RUST (cùng ba chế độ, đọc một lần lúc nạp): đọc mã bìa CẢ ĐƯỜNG bằng Rust — cắt biến thể ảnh, RapidOCR từng biến
thể, bỏ phiếu, vị trí dòng mã (rust/crates/ocr ma_bia + rust/crates/loi ma_bia): code_suggestion.read_code (đọc mã bìa của trang Tiếp nhận, mã
từng bìa của Đổi tên theo mã GCN), code_suggestion.read_code_region (khoanh vùng) và nhận loại trang của Đổi tên theo mã GCN (doi_ten_gcn._page_label).
Không phụ thuộc BANIN_OCR_RUST (bản Python nhường lại đọc theo công tắc đó). Nhường bản Python (CODE_FALLBACKS): ảnh mà bản Rust không chắc
cắt / thu nhỏ như Pillow (lớn quá 4 lần cạnh đọc, quá nhỏ), RapidOCR bản Rust lỗi ở bất kỳ biến thể nào. Chế độ so đếm vào CODE_DIFFS: lời
gọi lệch theo việc, và loại lệch '<việc>:ma' / ':can_kiem' / ':ly_do' / ':khung' / ':loai' / ':tu_khoa' / ':ung_vien' — không ghi mã.

Bản Rust dùng chính mô hình (thư mục models của gói rapidocr) và thư viện onnxruntime của gói Python đang cài (onnxruntime/capi/
onnxruntime.dll; Linux libonnxruntime.so*), hoặc BANIN_ORT_TEP (đường dẫn tuyệt đối tới thư viện onnxruntime). Máy như toa_do.gpu_type():
CUDA (DLL CUDA / cuDNN nạp trước bằng onnxruntime.preload_dlls như bản Python), DirectML, hay CPU với số luồng của lời gọi đầu (như
toa_do._get_engine: không nói thì toa_do.max_threads(); --toa-do k tiến trình mỗi tiến trình luong_toi_da() // k). Một máy đọc mỗi tiến
trình, giữ suốt tiến trình (đổi số luồng sau đó không dựng lại — bản Python thì dựng lại). Ảnh mở / xoay EXIF / thu về CANH_ANH bằng
Pillow như bản Python rồi mới đưa điểm ảnh sang Rust.
"""

import glob
import logging
import os
import threading
from collections import Counter
from functools import wraps
from pathlib import Path

import loi_rust

ENV_NAME, ENV_ORT = 'BANIN_OCR_RUST', 'BANIN_ORT_TEP'
MODE = os.environ.get(ENV_NAME, '').strip().lower()
DIFFS = Counter()                        # chế độ so: 'loi_goi' (số lời gọi lệch), 'dong' (số dòng lệch), 'loi' (bản Rust lỗi)
FRAME_TOLERANCE = 0.002                    # khung dòng lệch quá mức này (0–1): dòng lệch
SCORE_TOLERANCE = 0.01                      # điểm nhận chữ lệch quá mức này: dòng lệch
_log = logging.getLogger('loi_rust')
_lock = threading.Lock()
_reader = {}                               # 'result': kết quả nạp (str máy đọc) hoặc None khi nạp hỏng — nạp một lần


def _ort_library():
    """Thư viện onnxruntime: BANIN_ORT_TEP, không thì của gói onnxruntime đang cài; None khi không thấy."""
    path = os.environ.get(ENV_ORT)
    if path:
        return path if Path(path).is_file() else None
    try:
        import onnxruntime
    except ImportError:
        return None
    capi = Path(onnxruntime.__file__).parent / 'capi'
    for pattern in ('onnxruntime.dll', 'libonnxruntime.so*', 'libonnxruntime*.dylib'):
        found = sorted(glob.glob(str(capi / pattern)))
        if found:
            return str(Path(found[0]).resolve())
    return None


def _load_reader(m, namespace, threads=None):
    """Nạp máy đọc Rust một lần mỗi tiến trình → True khi dùng được. td: không gian tên của module toa_do; luong: số luồng onnxruntime của
    lời gọi đầu (như toa_do._get_engine: None = luong_toi_da(), không quá luong_toi_da()) — --toa-do k tiến trình chia nhau luong_toi_da()."""
    with _lock:
        if 'result' not in _reader:
            _reader['result'] = None
            try:
                import rapidocr
                ort = _ort_library()
                if ort is None:
                    raise FileNotFoundError('không thấy thư viện onnxruntime')
                gpu = namespace['gpu_type']()
                if gpu == 'CUDA':
                    import onnxruntime
                    onnxruntime.preload_dlls()          # CUDA / cuDNN của các gói pip nvidia-* vào tiến trình, như toa_do._get_engine
                provider = {'CUDA': 'cuda', 'DirectML': 'dml'}.get(gpu, 'cpu')
                max_threads = namespace['max_threads']()
                threads = max(1, min(int(threads or max_threads), max_threads))
                _reader['result'] = m.ocr_nap(ort, str(Path(rapidocr.__file__).parent / 'models'), provider, threads)
                _log.info('RapidOCR bản Rust: %s', _reader['result'])
            except Exception as e:  # noqa: BLE001 — không nạp được thì dùng bản Python suốt tiến trình
                # chỉ tên lớp lỗi: câu lỗi của onnxruntime / ort mang đường dẫn thư viện, mô hình (kiểm chéo 23/11/2026)
                _log.warning('không nạp được RapidOCR bản Rust, dùng bản Python: %s', type(e).__name__)
        return _reader['result'] is not None


def row_count(a, b):
    """Số dòng lệch giữa hai kết quả khung_dong (thiếu / thừa dòng tính mỗi dòng một)."""
    n = abs(len(a) - len(b))
    for p, q in zip(a, b):
        if p[0] != q[0] or max(abs(float(x) - float(y)) for x, y in zip(p[1:5], q[1:5])) > FRAME_TOLERANCE\
                or abs(float(p[5]) - float(q[5])) > SCORE_TOLERANCE:
            n += 1
    return n


def choose_frame_row(f, m=None, mode=None, namespace=None):
    """Bọc toa_do.row_frames(anh, luong=None). Chế độ 0 / không có module: trả nguyên hàm. namespace: không gian tên của module toa_do (mặc
    định f.__globals__ — tra lúc gọi nên thấy cả chỗ vá). RapidOCR của tiến trình đã bị thay sau khi bọc (`_get_engine` khác lúc bọc — test
    dùng RapidOCR giả) → bản Python."""
    mode = mode or MODE
    if mode not in ('1', 'so'):
        return f
    m = m or loi_rust.load()
    if m is None or not hasattr(m, 'ocr_khung_dong'):
        if m is not None:
            _log.warning('module banin_loi bản cũ, chưa có OCR: dùng bản Python')
        return f
    namespace = f.__globals__ if namespace is None else namespace
    original_engine = namespace.get('_get_engine')

    def use_rust(flow=None):
        return namespace.get('_get_engine') is original_engine and _load_reader(m, namespace, flow)

    def rust(image):
        img = namespace['_image'](image)
        max_side = namespace['IMAGE_SIDE']
        if max(img.size) > max_side:
            img = img.copy()
            img.thumbnail((max_side, max_side))
        return [list(d) for d in m.ocr_khung_dong(img.tobytes(), img.width, img.height)]

    @wraps(f)
    def run(image, flow=None):
        if not use_rust(flow):
            return f(image, flow)
        try:
            return rust(image)
        except Exception as e:  # noqa: BLE001 — bản Rust hỏng / ảnh lạ: bản Python đọc (và báo lỗi của nó nếu có)
            _log.warning('RapidOCR bản Rust lỗi, dùng bản Python: %s', type(e).__name__)
            return f(image, flow)

    @wraps(f)
    def compare(image, flow=None):
        result = f(image, flow)
        if not use_rust(flow):
            return result
        try:
            n = row_count(result, rust(image))
        except Exception as e:  # noqa: BLE001
            DIFFS['loi'] += 1
            _log.warning('RapidOCR bản Rust lỗi: %s', type(e).__name__)
            return result
        if n:
            DIFFS['loi_goi'] += 1
            DIFFS['dong'] += n
            if DIFFS['loi_goi'] in (1, 10, 100, 1000):
                _log.warning('RapidOCR bản Rust lệch bản Python: %d lời gọi, %d dòng', DIFFS['loi_goi'], DIFFS['dong'])
        return result
    return run if mode == '1' else compare


# ---------------------------------------------------------------- đọc mã bìa cả đường (BANIN_MA_RUST)
ENV_CODE = 'BANIN_MA_RUST'
CODE_MODE = os.environ.get(ENV_CODE, '').strip().lower()
CODE_DIFFS = Counter()                     # chế độ so: việc → số lời gọi lệch; '<việc>:<loại>' → số lần; 'loi' → bản Rust lỗi
CODE_FALLBACKS = Counter()                   # việc → số lần bản Rust nhường bản Python (KhongChac / lỗi)


def _wrap_code(name, f, rust, diff_kinds, thread_count, m, mode, namespace):
    """Bọc hàm đọc mã của code_suggestion / doi_ten_gcn. rust(m, namespace, *a) → kết quả cùng dạng f(*a); diff_kinds(py, rs) → [loại lệch]; thread_count(a, kw) →
    số luồng onnxruntime của lời gọi (nạp máy đọc lần đầu). namespace: không gian tên của module toa_do (tra lúc gọi: test vá khung_dong /
    _lay_engine / co_rapidocr thì bản Python chạy). Lời gọi có `dong=` (test) luôn bản Python."""
    mode = mode or CODE_MODE
    if mode not in ('1', 'so'):
        return f
    m = m or loi_rust.load()
    if m is None or not hasattr(m, 'ocr_doc_ma'):
        if m is not None:
            _log.warning('module banin_loi bản cũ, chưa có đọc mã bìa: dùng bản Python')
        return f
    original_frame_fn, original_engine = namespace.get('row_frames'), namespace.get('_get_engine')

    def use_rust(a, kw):
        return (kw.get('dong') is None and namespace.get('row_frames') is original_frame_fn and namespace.get('_get_engine') is original_engine
                and namespace['has_rapidocr']() and _load_reader(m, namespace, thread_count(a, kw)))

    @wraps(f)
    def run(*a, **kw):
        if not use_rust(a, kw):
            return f(*a, **kw)
        try:
            return rust(m, namespace, *a)
        except Exception as e:  # noqa: BLE001 — KhongChac / bản Rust hỏng / ảnh lạ: bản Python đọc (và báo lỗi của nó nếu có)
            CODE_FALLBACKS[name] += 1
            if not isinstance(e, m.KhongChac):
                _log.warning('đọc mã bản Rust lỗi, dùng bản Python: %s, %s', name, type(e).__name__)
            return f(*a, **kw)

    @wraps(f)
    def compare(*a, **kw):
        result = f(*a, **kw)
        if not use_rust(a, kw):
            return result
        try:
            kinds = diff_kinds(result, rust(m, namespace, *a))
        except m.KhongChac:
            CODE_FALLBACKS[name] += 1
            return result
        except Exception as e:  # noqa: BLE001
            CODE_DIFFS['loi'] += 1
            _log.warning('đọc mã bản Rust lỗi: %s, %s', name, type(e).__name__)
            return result
        if kinds:
            CODE_DIFFS[name] += 1
            for k in kinds:
                CODE_DIFFS[f'{name}:{k}'] += 1
            if CODE_DIFFS[name] in (1, 10, 100, 1000):
                _log.warning('đọc mã bản Rust lệch bản Python: %s %d lời gọi (%s)', name, CODE_DIFFS[name], ', '.join(kinds))
        return result
    return run if mode == '1' else compare


def _rgb(namespace, image):
    img = namespace['_image'](image)
    return img.tobytes(), img.width, img.height


def _frame_differs(a, b):
    if (a is None) != (b is None):
        return True
    return a is not None and max(abs(float(x) - float(y)) for x, y in zip(a, b)) > FRAME_TOLERANCE


def choose_read_code(f, m=None, mode=None, namespace=None):
    """Bọc code_suggestion.read_code(anh, luong=2, *, dong=None). namespace: vars(toa_do)."""
    def rust(m, namespace, image, flow=None):
        return m.ocr_doc_ma(*_rgb(namespace, image))

    def diff_kinds(p, r):
        kinds = [k for k in ('ma', 'can_kiem', 'ly_do', 'ung_vien') if p.get(k) != r.get(k)]
        return kinds + ['khung'] * _frame_differs(p.get('khung'), r.get('khung'))
    return _wrap_code('doc_ma', f, rust, diff_kinds, lambda a, kw: a[1] if len(a) > 1 else kw.get('luong', 2), m, mode, namespace)


def choose_read_code_region(f, m=None, mode=None, namespace=None):
    """Bọc code_suggestion.read_code_region(anh, vung, luong=2, *, dong=None)."""
    def rust(m, namespace, image, region, flow=None):
        code, candidates = m.ocr_doc_ma_vung(*_rgb(namespace, image), [float(v) for v in region])
        return {'ma': code, 'ung_vien': list(candidates)}

    def diff_kinds(p, r):
        return [k for k in ('ma', 'ung_vien') if p.get(k) != r.get(k)]
    return _wrap_code('doc_ma_vung', f, rust, diff_kinds, lambda a, kw: a[2] if len(a) > 2 else kw.get('luong', 2), m, mode, namespace)


def choose_receive_page(f, m=None, mode=None, namespace=None):
    """Bọc doi_ten_gcn._page_label(img, luong=None) → (loại trang, số từ khóa mặt trong)."""
    def rust(m, namespace, img, flow=None):
        return tuple(m.ocr_nhan_trang(*_rgb(namespace, img)))

    def diff_kinds(p, r):
        return [k for k, x, y in zip(('loai', 'tu_khoa'), p, r) if x != y]
    return _wrap_code('nhan_trang', f, rust, diff_kinds, lambda a, kw: a[1] if len(a) > 1 else kw.get('luong'), m, mode, namespace)
