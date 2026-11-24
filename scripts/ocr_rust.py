"""
Chọn bản Python hay bản Rust (module `banin_loi`, rust/crates/ocr) cho RapidOCR — `toa_do.khung_dong`, nên mọi chỗ đọc chữ bằng
RapidOCR đi theo: đọc mã bìa của trang Tiếp nhận (goi_y_ma.doc_ma / doc_ma_vung), Đổi tên theo mã GCN, khung ô của Bước 4 — docs/
ke-hoach-rust.md GĐ5.

Biến môi trường BANIN_OCR_RUST, đọc một lần lúc nạp (module tìm như scripts/loi_rust.py):
  0 / không đặt   bản Python (mặc định; khung_dong không bị bọc, không nạp gì)
  1               bản Rust; không có module / không nạp được mô hình (thiếu thư viện onnxruntime, sai bản…) / lỗi → bản Python
  so              chạy cả hai, trả bản Python, chỉ đếm lệch (LECH): số lời gọi lệch, số dòng lệch (chữ, khung lệch quá NGUONG_KHUNG hay
                  điểm lệch quá NGUONG_DIEM) — không ghi chữ, không ghi ảnh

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
