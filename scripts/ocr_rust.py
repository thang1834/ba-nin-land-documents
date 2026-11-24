"""
Chọn bản Python hay bản Rust (module `banin_loi`, rust/crates/ocr) cho RapidOCR — `toa_do.khung_dong`, nên mọi chỗ đọc chữ bằng
RapidOCR đi theo: đọc mã bìa của trang Tiếp nhận (goi_y_ma.doc_ma / doc_ma_vung), Đổi tên theo mã GCN, khung ô của Bước 4 — docs/
ke-hoach-rust.md GĐ5.

Biến môi trường BANIN_OCR_RUST, đọc một lần lúc nạp (module tìm như scripts/loi_rust.py):
  0 / không đặt   bản Python (mặc định; khung_dong không bị bọc, không nạp gì)
  1               bản Rust; không có module / không nạp được mô hình (thiếu thư viện onnxruntime, sai bản…) / lỗi → bản Python
  so              chạy cả hai, trả bản Python, chỉ đếm lệch (LECH): số lời gọi lệch, số dòng lệch (chữ, khung lệch quá NGUONG_KHUNG hay
                  điểm lệch quá NGUONG_DIEM) — không ghi chữ, không ghi ảnh

Biến môi trường BANIN_MA_RUST (cùng ba chế độ, đọc một lần lúc nạp): đọc mã bìa CẢ ĐƯỜNG bằng Rust — cắt biến thể ảnh, RapidOCR từng biến
thể, bỏ phiếu, vị trí dòng mã (rust/crates/ocr ma_bia + rust/crates/loi ma_bia): goi_y_ma.doc_ma (đọc mã bìa của trang Tiếp nhận, mã
từng bìa của Đổi tên theo mã GCN), goi_y_ma.doc_ma_vung (khoanh vùng) và nhận loại trang của Đổi tên theo mã GCN (doi_ten_gcn._nhan_trang).
Không phụ thuộc BANIN_OCR_RUST (bản Python nhường lại đọc theo công tắc đó). Nhường bản Python (NHUONG_MA): ảnh mà bản Rust không chắc
cắt / thu nhỏ như Pillow (lớn quá 4 lần cạnh đọc, quá nhỏ), RapidOCR bản Rust lỗi ở bất kỳ biến thể nào. Chế độ so đếm vào LECH_MA: lời
gọi lệch theo việc, và loại lệch '<việc>:ma' / ':can_kiem' / ':ly_do' / ':khung' / ':loai' / ':tu_khoa' / ':ung_vien' — không ghi mã.

Bản Rust dùng chính mô hình (thư mục models của gói rapidocr) và thư viện onnxruntime của gói Python đang cài (onnxruntime/capi/
onnxruntime.dll; Linux libonnxruntime.so*), hoặc BANIN_ORT_TEP (đường dẫn tuyệt đối tới thư viện onnxruntime). Máy như toa_do.loai_gpu():
CUDA (DLL CUDA / cuDNN nạp trước bằng onnxruntime.preload_dlls như bản Python), DirectML, hay CPU với số luồng của lời gọi đầu (như
toa_do._lay_engine: không nói thì toa_do.luong_toi_da(); --toa-do k tiến trình mỗi tiến trình luong_toi_da() // k). Một máy đọc mỗi tiến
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

BIEN, BIEN_ORT = 'BANIN_OCR_RUST', 'BANIN_ORT_TEP'
CHE_DO = os.environ.get(BIEN, '').strip().lower()
LECH = Counter()                        # chế độ so: 'loi_goi' (số lời gọi lệch), 'dong' (số dòng lệch), 'loi' (bản Rust lỗi)
NGUONG_KHUNG = 0.002                    # khung dòng lệch quá mức này (0–1): dòng lệch
NGUONG_DIEM = 0.01                      # điểm nhận chữ lệch quá mức này: dòng lệch
_log = logging.getLogger('loi_rust')
_khoa = threading.Lock()
_may = {}                               # 'tra': kết quả nạp (str máy đọc) hoặc None khi nạp hỏng — nạp một lần


def _tep_ort():
    """Thư viện onnxruntime: BANIN_ORT_TEP, không thì của gói onnxruntime đang cài; None khi không thấy."""
    tep = os.environ.get(BIEN_ORT)
    if tep:
        return tep if Path(tep).is_file() else None
    try:
        import onnxruntime
    except ImportError:
        return None
    capi = Path(onnxruntime.__file__).parent / 'capi'
    for mau in ('onnxruntime.dll', 'libonnxruntime.so*', 'libonnxruntime*.dylib'):
        thay = sorted(glob.glob(str(capi / mau)))
        if thay:
            return str(Path(thay[0]).resolve())
    return None


def _nap(m, td, luong=None):
    """Nạp máy đọc Rust một lần mỗi tiến trình → True khi dùng được. td: không gian tên của module toa_do; luong: số luồng onnxruntime của
    lời gọi đầu (như toa_do._lay_engine: None = luong_toi_da(), không quá luong_toi_da()) — --toa-do k tiến trình chia nhau luong_toi_da()."""
    with _khoa:
        if 'tra' not in _may:
            _may['tra'] = None
            try:
                import rapidocr
                ort = _tep_ort()
                if ort is None:
                    raise FileNotFoundError('không thấy thư viện onnxruntime')
                gpu = td['loai_gpu']()
                if gpu == 'CUDA':
                    import onnxruntime
                    onnxruntime.preload_dlls()          # CUDA / cuDNN của các gói pip nvidia-* vào tiến trình, như toa_do._lay_engine
                may = {'CUDA': 'cuda', 'DirectML': 'dml'}.get(gpu, 'cpu')
                toi_da = td['luong_toi_da']()
                luong = max(1, min(int(luong or toi_da), toi_da))
                _may['tra'] = m.ocr_nap(ort, str(Path(rapidocr.__file__).parent / 'models'), may, luong)
                _log.info('RapidOCR bản Rust: %s', _may['tra'])
            except Exception as e:  # noqa: BLE001 — không nạp được thì dùng bản Python suốt tiến trình
                # chỉ tên lớp lỗi: câu lỗi của onnxruntime / ort mang đường dẫn thư viện, mô hình (kiểm chéo 23/11/2026)
                _log.warning('không nạp được RapidOCR bản Rust, dùng bản Python: %s', type(e).__name__)
        return _may['tra'] is not None


def so_dong(a, b):
    """Số dòng lệch giữa hai kết quả khung_dong (thiếu / thừa dòng tính mỗi dòng một)."""
    n = abs(len(a) - len(b))
    for p, q in zip(a, b):
        if p[0] != q[0] or max(abs(float(x) - float(y)) for x, y in zip(p[1:5], q[1:5])) > NGUONG_KHUNG \
                or abs(float(p[5]) - float(q[5])) > NGUONG_DIEM:
            n += 1
    return n


def chon_khung_dong(f, m=None, che_do=None, td=None):
    """Bọc toa_do.khung_dong(anh, luong=None). Chế độ 0 / không có module: trả nguyên hàm. td: không gian tên của module toa_do (mặc
    định f.__globals__ — tra lúc gọi nên thấy cả chỗ vá). RapidOCR của tiến trình đã bị thay sau khi bọc (`_lay_engine` khác lúc bọc — test
    dùng RapidOCR giả) → bản Python."""
    che_do = che_do or CHE_DO
    if che_do not in ('1', 'so'):
        return f
    m = m or loi_rust.nap()
    if m is None or not hasattr(m, 'ocr_khung_dong'):
        if m is not None:
            _log.warning('module banin_loi bản cũ, chưa có OCR: dùng bản Python')
        return f
    td = f.__globals__ if td is None else td
    may_goc = td.get('_lay_engine')

    def dung_rust(luong=None):
        return td.get('_lay_engine') is may_goc and _nap(m, td, luong)

    def rust(anh):
        img = td['_anh'](anh)
        canh = td['CANH_ANH']
        if max(img.size) > canh:
            img = img.copy()
            img.thumbnail((canh, canh))
        return [list(d) for d in m.ocr_khung_dong(img.tobytes(), img.width, img.height)]

    @wraps(f)
    def chay(anh, luong=None):
        if not dung_rust(luong):
            return f(anh, luong)
        try:
            return rust(anh)
        except Exception as e:  # noqa: BLE001 — bản Rust hỏng / ảnh lạ: bản Python đọc (và báo lỗi của nó nếu có)
            _log.warning('RapidOCR bản Rust lỗi, dùng bản Python: %s', type(e).__name__)
            return f(anh, luong)

    @wraps(f)
    def so(anh, luong=None):
        kq = f(anh, luong)
        if not dung_rust(luong):
            return kq
        try:
            n = so_dong(kq, rust(anh))
        except Exception as e:  # noqa: BLE001
            LECH['loi'] += 1
            _log.warning('RapidOCR bản Rust lỗi: %s', type(e).__name__)
            return kq
        if n:
            LECH['loi_goi'] += 1
            LECH['dong'] += n
            if LECH['loi_goi'] in (1, 10, 100, 1000):
                _log.warning('RapidOCR bản Rust lệch bản Python: %d lời gọi, %d dòng', LECH['loi_goi'], LECH['dong'])
        return kq
    return chay if che_do == '1' else so


# ---------------------------------------------------------------- đọc mã bìa cả đường (BANIN_MA_RUST)
BIEN_MA = 'BANIN_MA_RUST'
CHE_DO_MA = os.environ.get(BIEN_MA, '').strip().lower()
LECH_MA = Counter()                     # chế độ so: việc → số lời gọi lệch; '<việc>:<loại>' → số lần; 'loi' → bản Rust lỗi
NHUONG_MA = Counter()                   # việc → số lần bản Rust nhường bản Python (KhongChac / lỗi)


def _boc_ma(ten, f, rust, khac, luong, m, che_do, td):
    """Bọc hàm đọc mã của goi_y_ma / doi_ten_gcn. rust(m, td, *a) → kết quả cùng dạng f(*a); khac(py, rs) → [loại lệch]; luong(a, kw) →
    số luồng onnxruntime của lời gọi (nạp máy đọc lần đầu). td: không gian tên của module toa_do (tra lúc gọi: test vá khung_dong /
    _lay_engine / co_rapidocr thì bản Python chạy). Lời gọi có `dong=` (test) luôn bản Python."""
    che_do = che_do or CHE_DO_MA
    if che_do not in ('1', 'so'):
        return f
    m = m or loi_rust.nap()
    if m is None or not hasattr(m, 'ocr_doc_ma'):
        if m is not None:
            _log.warning('module banin_loi bản cũ, chưa có đọc mã bìa: dùng bản Python')
        return f
    kd_goc, may_goc = td.get('khung_dong'), td.get('_lay_engine')

    def dung_rust(a, kw):
        return (kw.get('dong') is None and td.get('khung_dong') is kd_goc and td.get('_lay_engine') is may_goc
                and td['co_rapidocr']() and _nap(m, td, luong(a, kw)))

    @wraps(f)
    def chay(*a, **kw):
        if not dung_rust(a, kw):
            return f(*a, **kw)
        try:
            return rust(m, td, *a)
        except Exception as e:  # noqa: BLE001 — KhongChac / bản Rust hỏng / ảnh lạ: bản Python đọc (và báo lỗi của nó nếu có)
            NHUONG_MA[ten] += 1
            if not isinstance(e, m.KhongChac):
                _log.warning('đọc mã bản Rust lỗi, dùng bản Python: %s, %s', ten, type(e).__name__)
            return f(*a, **kw)

    @wraps(f)
    def so(*a, **kw):
        kq = f(*a, **kw)
        if not dung_rust(a, kw):
            return kq
        try:
            ds = khac(kq, rust(m, td, *a))
        except m.KhongChac:
            NHUONG_MA[ten] += 1
            return kq
        except Exception as e:  # noqa: BLE001
            LECH_MA['loi'] += 1
            _log.warning('đọc mã bản Rust lỗi: %s, %s', ten, type(e).__name__)
            return kq
        if ds:
            LECH_MA[ten] += 1
            for k in ds:
                LECH_MA[f'{ten}:{k}'] += 1
            if LECH_MA[ten] in (1, 10, 100, 1000):
                _log.warning('đọc mã bản Rust lệch bản Python: %s %d lời gọi (%s)', ten, LECH_MA[ten], ', '.join(ds))
        return kq
    return chay if che_do == '1' else so


def _rgb(td, anh):
    img = td['_anh'](anh)
    return img.tobytes(), img.width, img.height


def _lech_khung(a, b):
    if (a is None) != (b is None):
        return True
    return a is not None and max(abs(float(x) - float(y)) for x, y in zip(a, b)) > NGUONG_KHUNG


def chon_doc_ma(f, m=None, che_do=None, td=None):
    """Bọc goi_y_ma.doc_ma(anh, luong=2, *, dong=None). td: vars(toa_do)."""
    def rust(m, td, anh, luong=None):
        return m.ocr_doc_ma(*_rgb(td, anh))

    def khac(p, r):
        ds = [k for k in ('ma', 'can_kiem', 'ly_do', 'ung_vien') if p.get(k) != r.get(k)]
        return ds + ['khung'] * _lech_khung(p.get('khung'), r.get('khung'))
    return _boc_ma('doc_ma', f, rust, khac, lambda a, kw: a[1] if len(a) > 1 else kw.get('luong', 2), m, che_do, td)


def chon_doc_ma_vung(f, m=None, che_do=None, td=None):
    """Bọc goi_y_ma.doc_ma_vung(anh, vung, luong=2, *, dong=None)."""
    def rust(m, td, anh, vung, luong=None):
        ma, ung = m.ocr_doc_ma_vung(*_rgb(td, anh), [float(v) for v in vung])
        return {'ma': ma, 'ung_vien': list(ung)}

    def khac(p, r):
        return [k for k in ('ma', 'ung_vien') if p.get(k) != r.get(k)]
    return _boc_ma('doc_ma_vung', f, rust, khac, lambda a, kw: a[2] if len(a) > 2 else kw.get('luong', 2), m, che_do, td)


def chon_nhan_trang(f, m=None, che_do=None, td=None):
    """Bọc doi_ten_gcn._nhan_trang(img, luong=None) → (loại trang, số từ khóa mặt trong)."""
    def rust(m, td, img, luong=None):
        return tuple(m.ocr_nhan_trang(*_rgb(td, img)))

    def khac(p, r):
        return [k for k, x, y in zip(('loai', 'tu_khoa'), p, r) if x != y]
    return _boc_ma('nhan_trang', f, rust, khac, lambda a, kw: a[1] if len(a) > 1 else kw.get('luong'), m, che_do, td)
