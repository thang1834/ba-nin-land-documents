"""
Tọa độ thật của từng ô dữ liệu trên ảnh trang (08/11/2026) — khung dòng của RapidOCR (model PP-OCR của Paddle chạy onnxruntime).

OCR bằng LLM (ocr/llm_ocr.py) không trả tọa độ: ho_so/<Mã>/<Mã>.json chỉ ghi file + trang đã đọc mỗi ô (rows[]._fields_src). RapidOCR
phát hiện khung từng dòng chữ rất tốt trên nền GCN / thẻ CCCD (đo 08/11/2026 trên 10 hồ sơ thật: 1,7–2,2 s/trang, CPU); chữ nhận dạng
mất dấu tiếng Việt nhưng số, mã đọc đúng (số CCCD, mã GCN 100 %, tờ/thửa 83 %), chữ viết tay (ngày cấp, số vào sổ) thường không đọc được
— đủ để KHỚP giá trị ô (đã có trong JSON) với dòng chữ rồi lấy khung; không khớp → None, trang Rà soát giữ dải ước lượng (ra_soat.cell_positions).

- khung_dong(anh)            → [[text, x0, y0, x1, y1, conf], …] chuẩn hóa 0–1 theo cỡ trang (ảnh PIL / đường dẫn / bytes, ĐÃ xoay như hiển thị)
- bo_nho_gpu_gb()             → bộ nhớ riêng của card màn hình lớn nhất (registry Windows) — trang Đổi tên tính số tiến trình đọc theo đó
- tim_khung(cot, gia_tri, khung) → [x0, y0, x1, y1] (0–1) của ô, thu hẹp theo vị trí chữ trong dòng; None khi không khớp
- gan_khung(ho_so, anh_cua)   → ghi documents[].pages[].khung và rows[]._fields_src[cột].bbox vào dict JSON hồ sơ (gọi từ Bước 4, --toa-do,
                               trang Rà soát tính lười); anh_cua(file, trang, góc) trả ảnh trang
- co_rapidocr()               → thư viện có hay không (phụ thuộc TÙY CHỌN: rapidocr + onnxruntime; thiếu thì mọi thứ vẫn chạy với ước lượng);
                               ly_do_rapidocr() → lý do ngắn khi không (kiểm thật cả cv2 — 28/11/2026), canh_bao_khung → dòng ⚠ của Bước 4
- co_gpu() / luong_toi_da() / tien_trinh_toi_da() (10/11/2026, người dùng: "chạy bằng cả GPU, không để nhiều luồng tới mức full CPU" —
  Bước 4 --workers 16 dựng 16 RapidOCR × 8 luồng onnxruntime, CPU 95 %, GPU NVIDIA bỏ không): cài gói onnxruntime-gpu (CUDA) thì
  RapidOCR chạy GPU NVIDIA (config.RAPIDOCR_GPU) — đo 30 trang GCN thật 1.400 px trên RTX 3070 Laptop: 1,3 s/trang, 1,2 giây CPU/trang,
  ~1 GB bộ nhớ GPU mỗi tiến trình; CPU 8 luồng 2,5 s/trang, 15 giây CPU/trang. Luồng CPU của onnxruntime mọi RapidOCR một lượt cộng
  lại không quá luong_toi_da() (config.RAPIDOCR_CPU_THREADS; mặc định nửa số luồng CPU).
- DirectML (11/11/2026, người dùng: "tôi muốn chạy cả gpu nữa" cho trang Đổi tên theo mã GCN): gói onnxruntime-directml (card bất kỳ có
  DirectX 12 trên Windows, không cần CUDA; gói phát hành dong_goi cài sẵn bản này) → loai_gpu() 'DirectML', use_dml. Đo trên một trang
  GCN thật: RTX 3070 Laptop 0,40 s/trang, card tích hợp AMD Radeon của Ryzen 9 5900HS 0,79 s/trang, CPU một luồng 2,6–2,9 s/trang; đọc
  mã 15 file: 2,1 s/file chiếm ~1 nhân CPU, so với 10 s/file (1 luồng) / 5,9 s/file chiếm 7 nhân (mọi nhân); mã đọc ra y hệt CPU. PR
  #140 (10/11) tưởng DirectML không chạy: lỗi là RapidOCR 3.10 đưa dml_ep_cfg cho onnxruntime dạng DictConfig (OmegaConf) — onnxruntime
  từ chối rồi lặng lẽ lùi về CPU; _va_dml_rapidocr thay bằng dict thường DML_CAU_HINH (card mạnh nhất).
- hop_llm(ảnh, mục) / gan_khung_llm / tinh_json_llm → đường thứ hai (08/11/2026 tối, người dùng chọn sau khi thử): hỏi model OCR (ocr/llm_ocr,
  combo 9router) hộp của từng ô theo giá trị đã có, MỘT yêu cầu mỗi trang; đo trên 8 trang thật: GCN mẫu mới + thẻ 19/20 ô trúng tâm (lệch
  dọc ≤ 1,5 % trang), GCN mẫu cũ 3/7; 5,3 s/trang mỗi yêu cầu nhưng chờ mạng nên gửi song song — dùng cho --toa-do-llm (tính bù phiên cũ
  nhanh hơn RapidOCR trên máy này), tốn hạn mức 9router, ảnh rời máy như OCR. Hộp LLM ghi 'hop': 'llm' và trang đánh dấu khung = [] +
  'hop_llm' để gan_khung (RapidOCR) không ghi đè / tính lại.

Model: bộ mặc định của gói rapidocr 3.10 (PP-OCRv6 det small + rec small + cls, nằm sẵn trong wheel ~32 MB — không tải gì lần đầu, nên
gói Nuitka dong_goi/ chạy ngoại tuyến). Bản latin PP-OCRv3 (Rec.lang_type=LATIN) nhanh hơn 20 % nhưng phải tải thêm 9 MB về thư mục gói
và bỏ hết dấu; bộ mặc định còn giữ một phần dấu và đọc được cả vài dòng viết tay (ngày ký) — so trên GCN thật 08/11/2026.
Import rapidocr MUỘN (trong hàm): module này thuần Python, test bằng RapidOCR giả (tests/test_toa_do.py).
"""
import importlib
import io
import re
import threading
import unicodedata
from datetime import date
from functools import partial
from pathlib import Path

# Cột theo loại (trùng ocr/review: DATE_COLS, NUM_COLS, TEXT_COLS — lặp ở đây để module không kéo review/pandas khi chạy nền)
DATE_COLUMNS = {'D', 'J'}
NUMBER_COLUMNS = {'AA', 'AF', 'AK'}
CODE_COLUMNS = {'C', 'E', 'I', 'P', 'AZ'}                 # số giấy tờ / mã: so chữ số, bỏ khoảng cách
SHEET_PARCEL_COLUMNS = {'T', 'U', 'V', 'W'}                 # số ngắn: phải là từ riêng VÀ có từ khóa trong dòng
KEYWORD_REQUIRED_COLUMNS = SHEET_PARCEL_COLUMNS | {'K'}              # K "Nam" có trong "Lục Nam", "Việt Nam": chỉ nhận dòng có nhãn Giới tính
LAND_TYPE_COLUMNS = {'Z', 'AE', 'AJ'}
# Cột điền theo quy tắc, không chép từ giấy (mã xã, pháp nhân, vai trò, lý do, phân loại): không tìm trên ảnh
NOT_FOUND_COLUMNS = {'B', 'M', 'N', 'R', 'AY'}
# Từ khóa (regex trên chữ đã bỏ dấu) của cột — cộng điểm cho dòng có nhãn; tờ/thửa bắt buộc. Nhãn in OCR hay rơi nguyên âm ("tò bn dò s:
# 50" = tờ bản đồ số, "Thưra dt sô" = thửa đất số) nên mẫu tờ / thửa chỉ giữ phụ âm
MAP_SHEET = (r'to\W*b\w*n\W*d\w*', r'to\W*so', r'b\w*n\W*do\W*so')
LAND_PARCEL = (r'th\w*a\W*d\w*t', r'thua\W*so') + MAP_SHEET
KEYWORDS = {'C': ('so phat hanh', 'seri'), 'D': ('ngay', 'thang'), 'E': ('so vao so', 'vao so'), 'H': ('ong ', 'ba ', 'ho va ten', 'ho ten', 'full name'),
           'I': ('cccd', 'cmnd', 'dinh danh', 'so / no', 'so/no', 'can cuoc', 'no.'), 'J': ('ngay sinh', 'sinh nam', 'nam sinh', 'date of birth'),
           'K': ('gioi tinh', 'sex'), 'L': ('thuong tru', 'dia chi', 'residence'), 'O': ('bien dong', 'chuyen nhuong', 'thua ke', 'tang cho'),
           'P': ('bien dong', 'cccd', 'cmnd'), 'T': MAP_SHEET, 'V': MAP_SHEET, 'U': LAND_PARCEL, 'W': LAND_PARCEL, 'X': ('dia chi',),
           'Z': ('loai dat', 'muc dich'), 'AE': ('loai dat', 'muc dich'), 'AJ': ('loai dat', 'muc dich'), 'AA': ('dien tich',),
           'AF': ('dien tich',), 'AK': ('dien tich',), 'AB': ('nguon goc',), 'AG': ('nguon goc',), 'AL': ('nguon goc',), 'AZ': ('cmnd', 'cccd')}
LAND_TYPE_NAME = {'ONT': 'o tai nong thon', 'ODT': 'o tai do thi', 'CLN': 'cay lau nam', 'LUC': 'trong lua', 'LUK': 'trong lua',
                'BHK': 'hang nam', 'NTS': 'thuy san', 'RSX': 'rung san xuat', 'DGT': 'giao thong'}
MIN_SCORE = 0.5                 # RapidOCR text_score: dòng dưới mức này bỏ
IMAGE_SIDE = 1400                      # cạnh dài ảnh trang đưa vào RapidOCR: đo 08/11/2026 trên GCN thật 2000 px 4,1 s/trang → 1400 px 2,4 s, vẫn khớp đủ ô

_engine = None
_engine_threads = None                 # số luồng CPU onnxruntime của _engine (may_doc)
_lock = threading.RLock()            # khung_dong giữ khóa rồi gọi _lay_engine (cùng luồng) → phải là RLock
_gpu_fallback_cpu = False                 # gói GPU có nhưng phiên onnxruntime thật chạy CPU (thiếu DLL CUDA / cuDNN): co_gpu() → False (11/11/2026)
_dll_error = ''                        # lỗi preload_dlls (CUDA) để ghi vào cảnh báo
_cpu_warned = False                  # cảnh báo lùi CPU chỉ in một lần mỗi tiến trình


MISSING_RAPIDOCR = 'thiếu rapidocr'   # ly_do_rapidocr khi máy không cài gói rapidocr (tùy chọn): Bước 4 im lặng như trước
PIP_PACKAGE = {'cv2': 'opencv-python-headless'}
PAGE_ERROR = 'ảnh trang hay RapidOCR lỗi'      # lỗi từng trang của gan_khung không phải lỗi import (bản Rust: mọi trang lỗi)


def _import_reason(e):
    """Lỗi import → lý do ngắn không lộ code: 'thiếu cv2 (gói opencv-python-headless)' / 'onnxruntime nạp lỗi'."""
    name = (getattr(e, 'name', None) or '').split('.')[0]
    call = f' (gói {PIP_PACKAGE[name]})' if name in PIP_PACKAGE else ''
    if isinstance(e, ModuleNotFoundError) and name:
        return f'thiếu {name}{call}'
    return f'{name or "thư viện"}{call} nạp lỗi'


def rapidocr_reason():
    """'' khi RapidOCR dùng được, không thì lý do ngắn (THIEU_RAPIDOCR, 'thiếu onnxruntime', 'thiếu cv2 (gói opencv-python-headless)'…).
    Kiểm THẬT (28/11/2026): `import rapidocr` nạp lười nên vẫn qua khi gói opencv-python-headless còn metadata mà mất thư mục cv2 —
    máy chính khi đó OCR Bước 4 xong mà hồ sơ không có khung, không báo gì; nay import cả onnxruntime, cv2 và `from rapidocr import
    RapidOCR` (bắt ImportError / OSError — DLL hỏng). Không khởi tạo model."""
    try:
        import rapidocr  # noqa: F401
    except (ImportError, OSError):
        return MISSING_RAPIDOCR
    for name in ('onnxruntime', 'cv2'):
        try:
            importlib.import_module(name)
        except (ImportError, OSError) as e:
            return _import_reason(e if getattr(e, 'name', None) else ImportError(name=name))
    try:
        from rapidocr import RapidOCR  # noqa: F401
    except (ImportError, OSError) as e:
        return _import_reason(e if getattr(e, 'name', None) else ImportError(name='rapidocr'))
    return ''


def has_rapidocr():
    """RapidOCR dùng được không (ly_do_rapidocr rỗng) — import muộn, không khởi tạo model."""
    return not rapidocr_reason()


def rapidocr_fix(reason):
    """Cách sửa ngắn theo lý do của ly_do_rapidocr / lỗi trang."""
    if 'cv2' in reason:
        return ('cài lại opencv-python-headless đúng bản ghim: pip install --force-reinstall --no-deps opencv-python-headless -c '
                'constraints.txt (không cài thêm opencv-python — hai gói chung thư mục cv2, gỡ một gói là mất cả hai)')
    if 'onnxruntime' in reason:
        return 'cài một bản onnxruntime: pip install -r requirements-cpu.txt -c constraints.txt (máy GPU: docs/cai-dat.md)'
    if reason == PAGE_ERROR:
        return 'kiểm PDF của phiên còn mở được không, rồi cài lại thư viện: pip install -r requirements.txt -c constraints.txt'
    return 'cài lại thư viện: pip install -r requirements.txt -c constraints.txt'


def frame_warning(reason, computed=None, attempted=None):
    """Dòng ⚠ khi bật tọa độ ô mà RapidOCR không chạy được (tinh / thu None) hay chỉ tính được tinh/thu trang (≤ một nửa) — lý do ngắn
    + cách sửa, không traceback. Bản Rust (`banin buoc-4`, rust/crates/banin/src/buoc_4/don_vi.rs) in đúng câu này khi đếm trang."""
    count = 'không tính được' if attempted is None else f'chỉ tính được {computed}/{attempted} trang'
    return (f'   ⚠ Tọa độ ô: {count} — {reason}; hồ sơ thiếu khung ô trên ảnh, trang Rà soát chỉ hiện dải ước lượng. Cách sửa: '
            f'{rapidocr_fix(reason)}, rồi chạy Bước 4 --toa-do cho phiên.')


def gpu_type():
    """GPU RapidOCR được chạy: 'CUDA' (gói onnxruntime-gpu, card NVIDIA), 'DirectML' (gói onnxruntime-directml, card bất kỳ có
    DirectX 12 trên Windows — 11/11/2026) hay '' (CPU: gói onnxruntime thường, hoặc config.RAPIDOCR_GPU tắt). Không nạp model."""
    import config
    if not getattr(config, 'RAPIDOCR_GPU', True):
        return ''
    try:
        import onnxruntime
        has = onnxruntime.get_available_providers()
    except Exception:  # noqa: BLE001 — thiếu gói / DLL hỏng: chạy CPU
        return ''
    return 'CUDA' if 'CUDAExecutionProvider' in has else 'DirectML' if 'DmlExecutionProvider' in has else ''


def has_gpu():
    """RapidOCR được chạy trên GPU (loai_gpu: CUDA hoặc DirectML) — và phiên onnxruntime thật (nếu engine đã dựng) không lùi về CPU."""
    return bool(gpu_type()) and not _gpu_fallback_cpu


def _check_real_gpu(gpu):
    """Sau khi dựng engine / đọc trang đầu: phiên onnxruntime thật chạy GPU hay đã lùi về CPU — gói onnxruntime-gpu luôn liệt kê CUDA
    dù thiếu DLL CUDA / cuDNN, còn RapidOCR và onnxruntime chỉ cảnh báo ở mức log đã tắt (rà soát 11/11/2026). Lùi CPU → ghi
    _gpu_lui_cpu (co_gpu / tien_trinh_toi_da theo thực tế) và in một dòng ⚠ một lần mỗi tiến trình, nêu cách cài."""
    global _gpu_fallback_cpu, _cpu_warned
    if not gpu:
        return
    real = reader_machine()
    if not real or not real.startswith('CPU'):
        return
    _gpu_fallback_cpu = True
    if not _cpu_warned:
        _cpu_warned = True
        method = ('cài onnxruntime-gpu kèm thư viện CUDA / cuDNN: pip install "onnxruntime-gpu[cuda,cudnn]" và driver NVIDIA mới'
                if gpu == 'CUDA' else 'card phải có DirectX 12; cài lại onnxruntime-directml')
        print(f'⚠ RapidOCR: máy có gói GPU ({gpu}) nhưng onnxruntime đang chạy CPU'
              + (f' — nạp DLL lỗi: {_dll_error}' if _dll_error else '') + f'. Để chạy GPU: {method}. Đang đọc bằng {real}.', flush=True)


DML_CONFIG = {'performance_preference': 'high_performance', 'device_filter': 'gpu'}   # card mạnh nhất (card rời nếu máy có)

def _patch_dml_rapidocr():
    """RapidOCR 3.10 đưa dml_ep_cfg cho onnxruntime dạng DictConfig (OmegaConf): onnxruntime từ chối ("'providers' values must be
    either strings or (string, dict) tuples") rồi lặng lẽ lùi về CPU; không đặt dml_ep_cfg thì nó đưa cấu hình CPU — chạy được trên card
    0 của DirectX nhưng không chọn được card. Thay ProviderConfig.dml_ep_cfg bằng hàm trả dict thường DML_CAU_HINH. Bản RapidOCR khác
    cấu trúc → để nguyên (card 0)."""
    import importlib
    try:
        pc = importlib.import_module('rapidocr.inference_engine.onnxruntime.provider_config')
        pc.ProviderConfig.dml_ep_cfg = lambda self: dict(DML_CONFIG)
    except (ImportError, AttributeError):
        pass


def max_threads(cpu_count=None):
    """Tổng số luồng CPU mọi RapidOCR của một lượt được dùng: config.RAPIDOCR_CPU_THREADS, 0 = nửa số luồng CPU của máy (so_luong_cpu,
    None = os.cpu_count()), ít nhất 1 — nửa còn lại cho Windows, giao diện và các luồng gọi LLM."""
    import os
    import config
    n = int(getattr(config, 'RAPIDOCR_CPU_THREADS', 0) or 0)
    return max(1, n if n > 0 else (cpu_count or os.cpu_count() or 2) // 2)


def gpu_memory_gb():
    """Bộ nhớ riêng (GB) của card màn hình lớn nhất trong máy — Windows ghi sẵn ở registry (HardwareInformation.qwMemorySize của từng
    card, không cần thư viện ngoài; đo 13/11/2026: RTX 3070 Laptop 8,0, card tích hợp AMD Radeon 0,5 — card tích hợp mượn RAM máy nên
    số này nhỏ). Không đọc được / hệ điều hành khác → None."""
    import sys
    if sys.platform != 'win32':
        return None
    import winreg
    large = 0
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r'SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}') as corner:
            for i in range(64):
                try:
                    with winreg.OpenKey(corner, winreg.EnumKey(corner, i)) as card:
                        v = winreg.QueryValueEx(card, 'HardwareInformation.qwMemorySize')[0]
                except (PermissionError, FileNotFoundError):     # khóa con không phải card (Properties, Configuration)
                    continue
                except OSError:                   # hết khóa con
                    break
                large = max(large, v if isinstance(v, int) else int.from_bytes(v, 'little'))
    except OSError:
        return None
    return round(large / 2**30, 1) if large else None


def max_processes(cpu_count=None, gpu_cap=None):
    """Số tiến trình RapidOCR chạy song song tối đa: GPU → tran_gpu (trần riêng của nơi gọi — trang Đổi tên theo mã GCN tính theo bộ
    nhớ card) hoặc config.RAPIDOCR_GPU_PROCESSES (mỗi tiến trình hơn 1 GB bộ nhớ GPU); CPU → luong_toi_da (mỗi tiến trình ít nhất một
    luồng onnxruntime)."""
    import config
    return max(1, int(gpu_cap or getattr(config, 'RAPIDOCR_GPU_PROCESSES', 2))) if has_gpu() else max_threads(cpu_count)


def _get_engine(threads=None):
    """Một RapidOCR cho cả tiến trình (khởi tạo ~1 s, model ~32 MB nạp một lần). loai_gpu() → chạy CUDA / DirectML. luong: số luồng
    CPU của onnxruntime (None = luong_toi_da()), không quá luong_toi_da() — giữ cả khi chạy GPU: thiếu thư viện CUDA thì onnxruntime
    lặng lẽ lùi về CPU. Đã có engine mà luong được chỉ rõ khác số luồng của engine đó → dựng lại (trang Đổi tên theo mã GCN đọc lần
    lượt 1 luồng trong tiến trình giao diện, nơi trang khác có thể đã dựng engine nửa số luồng CPU)."""
    global _engine, _engine_threads, _gpu_fallback_cpu, _dll_error
    with _lock:
        maximum = max_threads()
        if _engine is None or (threads and max(1, min(int(threads), maximum)) != _engine_threads):
            from rapidocr import RapidOCR
            _engine_threads = max(1, min(int(threads or maximum), maximum))
            params = {'Global.log_level': 'error', 'EngineConfig.onnxruntime.intra_op_num_threads': _engine_threads}
            gpu = gpu_type()
            if gpu == 'DirectML':
                _patch_dml_rapidocr()
                params['EngineConfig.onnxruntime.use_dml'] = True
            elif gpu == 'CUDA':
                import onnxruntime
                try:
                    onnxruntime.preload_dlls()        # CUDA / cuDNN từ các gói pip nvidia-*: không nạp trước thì phiên lùi về CPU
                except Exception as e:  # noqa: BLE001 — onnxruntime cũ không có hàm này / thiếu DLL: phiên tự lùi về CPU, _kiem_gpu_that báo
                    _dll_error = f'{type(e).__name__}: {e}'
                onnxruntime.set_default_logger_severity(3)     # bỏ cảnh báo "No registered plugin EP device …" in rác vào log
                params['EngineConfig.onnxruntime.use_cuda'] = True
                # mỗi trang một cỡ ảnh: EXHAUSTIVE (mặc định của RapidOCR) dò lại thuật toán cuDNN mỗi cỡ mới — đo chậm hơn 20 %
                params['EngineConfig.onnxruntime.cuda_ep_cfg.cudnn_conv_algo_search'] = 'HEURISTIC'
                # arena_extend_strategy để mặc định (kNextPowerOfTwo): thử kSameAsRequested 13/11/2026 — bộ nhớ card một tiến trình tăng gấp đôi
            _engine = RapidOCR(params=params)
            _gpu_fallback_cpu = False
            _check_real_gpu(gpu)                   # phiên dựng ngay → biết liền; model nạp lười → khung_dong kiểm sau trang đầu
        return _engine


def reader_machine():
    """RapidOCR của tiến trình này chạy trên gì — 'GPU (CUDA)' / 'GPU (DirectML)' / 'CPU N luồng' — theo phiên onnxruntime thật (model nạp lười ở lần đọc
    đầu); chưa đọc trang nào → ''."""
    try:
        p = _engine.text_det.session.session.get_providers()[0]
    except Exception:  # noqa: BLE001
        return ''
    return {'CUDAExecutionProvider': 'GPU (CUDA)', 'DmlExecutionProvider': 'GPU (DirectML)'}.get(p, f'CPU {_engine_threads} luồng')


def _image(image):
    from PIL import Image, ImageOps
    if isinstance(image, (bytes, bytearray)):
        image = io.BytesIO(bytes(image))
    if isinstance(image, (str, Path, io.BytesIO)):
        return ImageOps.exif_transpose(Image.open(image)).convert('RGB')
    return image.convert('RGB') if image.mode != 'RGB' else image


def row_frames(image, threads=None):
    """Khung từng dòng chữ RapidOCR phát hiện trên ảnh trang (ảnh PIL / đường dẫn / bytes — đã xoay đúng hướng hiển thị):
    [[text, x0, y0, x1, y1, conf], …] tọa độ 0–1 theo (rộng, cao) ảnh, làm tròn 4 chữ số, xếp từ trên xuống; không có chữ → [].
    Đừng bỏ bước xoay dòng (use_cls) hay tăng mẻ nhận dạng (rec_batch_num) để đọc nhanh hơn — thử 13/11/2026 cho lượt nhận loại trang
    của trang Đổi tên theo mã GCN (0,79 → 0,44 giây/trang): mẻ 16 làm rụng dấu cách ("GIAY CHÚNG NHAN" → "GIAYCHUNG NHAN" — bìa không
    còn được nhận), bỏ cls làm mất chữ ở trang quét ngược; file gộp 346 trang sót 2 bìa + 2 trang mặt trong; mẻ 16 còn chiếm thêm
    ~0,5 GB bộ nhớ card mỗi tiến trình."""
    import numpy as np
    img = _image(image)
    if max(img.size) > IMAGE_SIDE:                  # ảnh 300 dpi của Bước 4 (~2500 px): thu về CANH_ANH — det chạy nhanh gấp đôi, khung 0–1 không đổi
        img = img.copy()
        img.thumbnail((IMAGE_SIDE, IMAGE_SIDE))
    w, h = img.size
    with _lock:                                   # RapidOCR dùng trạng thái chung trong lúc chạy — một trang một lúc mỗi tiến trình
        result = _get_engine(threads)(np.array(img))
        if not _cpu_warned and not _gpu_fallback_cpu:
            _check_real_gpu(gpu_type())            # model nạp lười: sau trang đầu mới biết phiên thật chạy GPU hay CPU
    out = []
    for valid, text, point in zip(result.boxes if result.boxes is not None else [], result.txts or [], result.scores or []):
        if not str(text).strip() or float(point) < MIN_SCORE:
            continue
        xs, ys = [float(p[0]) for p in valid], [float(p[1]) for p in valid]
        out.append([str(text).strip(), round(max(0.0, min(xs) / w), 4), round(max(0.0, min(ys) / h), 4),
                    round(min(1.0, max(xs) / w), 4), round(min(1.0, max(ys) / h), 4), round(float(point), 3)])
    out.sort(key=lambda d: (d[2], d[1]))
    return out


try:                                              # BANIN_OCR_RUST=1 / so: RapidOCR bản Rust (scripts/ocr_rust.py); tắt (mặc định) thì nguyên hàm
    import ocr_rust as _ocr_rust
    row_frames = _ocr_rust.choose_frame_row(row_frames)
except ImportError:
    pass


# ---------------------------------------------------------------- khớp giá trị ô với dòng chữ
def compact(s):
    """Bỏ dấu (đ → d), chữ thường, gọn khoảng trắng — chữ RapidOCR mất dấu / sai dấu so được với giá trị có dấu."""
    s = unicodedata.normalize('NFD', str(s or '')).replace('đ', 'd').replace('Đ', 'D')
    return re.sub(r'\s+', ' ', ''.join(ch for ch in s if not unicodedata.combining(ch)).lower()).strip()


def _date(v):
    """(ngày, tháng, năm) của giá trị ô ngày; chỉ năm → (None, None, năm); khác → None."""
    if isinstance(v, date):
        return v.day, v.month, v.year
    s = str(v or '').strip()
    if m := re.fullmatch(r'(\d{4})-(\d{1,2})-(\d{1,2})(?:[ T].*)?', s):
        return int(m[3]), int(m[2]), int(m[1])
    if m := re.fullmatch(r'(\d{1,2})/(\d{1,2})/(\d{4})', s):
        return int(m[1]), int(m[2]), int(m[3])
    return (None, None, int(s)) if re.fullmatch(r'(18|19|20)\d\d', s) else None


def _distance(a, b):
    """Khoảng cách Levenshtein (chuỗi ngắn — dòng chữ)."""
    if a == b:
        return 0
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def _find_near(pattern, g, wrong):
    """Vị trí (đầu, cuối) của đoạn trong `g` gần `mau` nhất, cho phép tối đa `sai` ký tự khác (thay / thiếu / thừa). Khớp đúng trước;
    không có thì quét cửa sổ dài bằng mẫu ±1 — chuỗi ngắn nên đủ nhanh. None khi không đạt."""
    if not pattern:
        return None
    i = g.find(pattern)
    if i >= 0:
        return i, i + len(pattern)
    if not wrong or len(g) < len(pattern) - wrong or len(pattern) > 30:
        return None
    words = pattern.split()
    if len(words) >= 2 and not any(t in g for t in words if len(t) >= 3):  # lọc nhanh (chữ nhiều từ): không từ nào có trong dòng → không quét
        return None
    tot = None
    for n in sorted(range(len(pattern) - wrong, len(pattern) + wrong + 1), key=lambda n: abs(n - len(pattern))):   # cửa sổ dài bằng mẫu trước, rồi ±sai (OCR rơi chữ)
        if n <= 0:
            continue
        for i in range(0, max(1, len(g) - n + 1)):
            d = _distance(pattern, g[i:i + n])
            if d <= wrong and (tot is None or d < tot[0]):
                tot = (d, i, i + n)
    return (tot[1], tot[2]) if tot else None


def _number_inside(g):
    """Vị trí ký tự số trong `g` → chuỗi số liền (bỏ khoảng cách, dấu chấm giữa nhóm số) + bảng ánh xạ ngược chỉ số."""
    number, position = [], []
    for i, ch in enumerate(g):
        if ch.isdigit() or ch.isalpha():
            number.append(ch)
            position.append(i)
    return ''.join(number), position


def _row_match(column, v, g):
    """Giá trị `v` của cột `cot` có trong dòng đã gon `g`? → (đầu, cuối) của đoạn khớp trong g, hoặc None. Cách so theo loại cột:
    ngày đủ ngày-tháng-năm (chỉ năm: năm); diện tích số với dấu , hoặc .; mã / số giấy tờ so chữ-số bỏ khoảng cách, sai ≤ 1 ký tự khi
    dài ≥ 10; tờ/thửa là từ riêng; mã loại đất theo mã hoặc tên; chữ (tên, địa chỉ) bỏ dấu, chịu sai 1–2 ký tự hoặc ≥ 60 % từ."""
    if column in DATE_COLUMNS:
        n = _date(v)
        if not n:
            return None
        year_match = re.search(rf'(?<!\d){n[2]}(?!\d)', g)
        if not year_match:
            return None
        if n[0] is None:
            return year_match.span()
        m_ng = re.search(rf'(?<!\d)0?{n[0]}(?!\d)', g)
        m_th = re.search(rf'(?<!\d)0?{n[1]}(?!\d)', g)
        if not (m_ng and m_th):
            return None
        return min(m_ng.start(), m_th.start(), year_match.start()), max(m_ng.end(), m_th.end(), year_match.end())
    if column in NUMBER_COLUMNS:
        try:
            x = float(str(v).replace(',', '.'))
        except ValueError:
            return None
        if x.is_integer():
            m = re.search(rf'(?<![\d.,]){int(x)}(?:[.,]0+)?(?!\d|[.,]\d)', g)
        else:
            a, b = repr(x).split('.')
            m = re.search(rf'(?<![\d.,]){a}[.,]{b}0*(?!\d)', g)
        return m.span() if m else None
    gv = compact(v)
    if not gv:
        return None
    if column in SHEET_PARCEL_COLUMNS:
        m = re.search(rf'(?<![\w.,]){re.escape(gv)}(?!\w)', g)
        return m.span() if m else None
    if column in CODE_COLUMNS:
        pattern = re.sub(r'\W+', '', gv)
        if len(pattern) < 4:
            m = re.search(rf'(?<!\w){re.escape(pattern)}(?!\w)', g)
            return m.span() if m else None
        number, position = _number_inside(g)
        result = _find_near(pattern, number, 1 if len(pattern) >= 10 else 0)
        return (position[result[0]], position[result[1] - 1] + 1) if result else None
    if column in LAND_TYPE_COLUMNS:
        name = LAND_TYPE_NAME.get(str(v).strip().upper())
        if name and (i := g.find(name)) >= 0:
            return i, i + len(name)
        m = re.search(rf'(?<![a-z]){re.escape(gv)}(?![a-z])', g)
        return m.span() if m else None
    if column == 'K':                                        # thẻ in "Giới tính / Sex: Nữ" — OCR hay rơi dấu thành "N": nhận chữ sau nhãn
        m = re.search(r'(?:gioi tinh|sex)[^:]*:\s*(n\w*)', g)
        return m.span(1) if m and (m[1] == gv or m[1] in ('n', 'nam', 'nu')) else None
    if len(gv) <= 2:                                      # chữ ngắn: từ riêng
        m = re.search(rf'(?<!\w){re.escape(gv)}(?!\w)', g)
        return m.span() if m else None
    result = _find_near(gv, g, 2 if len(gv) >= 12 else 1 if len(gv) >= 6 else 0)
    if result:
        return result
    words = [t for t in gv.split() if len(t) >= 2]
    has = [m for t in words if (m := re.search(rf'(?<!\w){re.escape(t)}(?!\w)', g))]
    if len(words) >= 2 and len(has) >= max(2, -(-6 * len(words) // 10)):
        return min(m.start() for m in has), max(m.end() for m in has)
    return None


def _has_keyword(keywords, g):
    return any(re.search(t, g) for t in keywords)


def _same_row(a, b):
    """Hai khung nằm cùng một dòng (y đè nhau ≥ 50 % khung thấp hơn)."""
    report = min(a[4] - a[2], b[4] - b[2])
    return report > 0 and min(a[4], b[4]) - max(a[2], b[2]) >= 0.5 * report


def find_frame(column, value, frames):
    """Hộp [x0, y0, x1, y1] (0–1) của ô `cot` có giá trị `gia_tri` trong các khung dòng của trang (khung_dong). Điểm mỗi dòng khớp:
    +2 có từ khóa của cột trong dòng (TU_KHOA), +1 từ khóa ở khung kề trái cùng dòng (nhãn "Số / No." rồi số ở khung riêng trên thẻ);
    tờ / thửa bắt buộc có từ khóa (số ngắn xuất hiện khắp trang). Bề ngang thu về đoạn chữ khớp theo tỉ lệ ký tự trong dòng (± nửa ký
    tự), chiều cao lấy cả khung dòng. Nhiều dòng cùng điểm → dòng trên. Không khớp → None."""
    if value in ('', None) or not frames:
        return None
    keywords = KEYWORDS.get(column, ())
    tot = None
    for i, d in enumerate(frames):
        g = compact(d[0])
        result = _row_match(column, value, g)
        if not result:
            continue
        point = 2 if _has_keyword(keywords, g) else 0
        if not point and keywords:
            for k in frames:
                if k is not d and k[3] <= d[1] + 0.02 and _same_row(k, d) and _has_keyword(keywords, compact(k[0])):
                    point = 1
                    break
        if column in KEYWORD_REQUIRED_COLUMNS and not point:
            continue
        if tot is None or point > tot[0]:
            tot = (point, i, result, g)
    if tot is None:
        return None
    _, i, (first, last), g = tot
    text, x0, y0, x1, y1, _ = frames[i]
    n = max(len(g), 1)
    rong = (x1 - x0) / n
    return [round(max(x0, x0 + (first - 0.5) * rong), 4), y0, round(min(x1, x0 + (last + 0.5) * rong), 4), y1]


# ---------------------------------------------------------------- ghi vào JSON hồ sơ
NOT_FOUND_OTHER_PAGE = {'C', 'E'}       # mã GCN in nhiều chỗ (bìa, trang 2): chỉ tìm ở trang đã đọc; cột khác không có nguồn → tìm mọi trang


def _valid(b):
    return isinstance(b, (list, tuple)) and len(b) == 4 and all(isinstance(x, (int, float)) and 0 <= x <= 1 for x in b)


def assign_frames(dossier, image_of, only_missing=True, threads=None, skip_columns=NOT_FOUND_COLUMNS, count=None):
    """Ghi khung dòng + hộp từng ô vào dict JSON hồ sơ (sửa tại chỗ): documents[].pages[].khung = khung_dong(ảnh trang đã xoay theo
    'rotation'); rows[]._fields_src[cột].bbox = tim_khung(...) trên trang đã đọc ô (0–1); cột có giá trị mà không có nguồn (I/J/K/L lấy từ
    thẻ qua merge_cards) → tìm ở mọi trang: GCN trước, GT trước với K / J / I / L; tìm được thì thêm _fields_src[cột] kèm 'tu_khung': True.
    anh_cua(tên file, số trang, góc xoay) → ảnh (PIL / bytes / đường dẫn); ném lỗi → trang đó không có khung (bỏ qua).
    chi_thieu: trang đã có 'khung' giữ nguyên (chạy lại không tính lại); ô đã có hộp LLM ('hop': 'llm') giữ nguyên. dem (dict, tùy chọn)
    cộng dồn 'thu' (số trang thử tính) và 'ly_do' (lý do ngắn của trang lỗi đầu tiên) — Bước 4 báo ⚠ khi tính được ≤ một nửa
    (canh_bao_khung; 28/11/2026 lỗi từng trang bị nuốt hết, không ai biết). → số trang vừa tính."""
    page = {}
    province = 0
    for read in dossier.get('documents', []):
        for pg in read.get('pages', []):
            if not only_missing or not isinstance(pg.get('khung'), list):
                if count is not None:
                    count['thu'] = count.get('thu', 0) + 1
                try:
                    pg['khung'] = row_frames(image_of(read['file'], pg['page'], int(pg.get('rotation') or 0)), threads)
                    province += 1
                except Exception as e:  # noqa: BLE001 — ảnh hỏng / không dựng được: trang không có khung, ô của nó giữ ước lượng
                    if count is not None and not count.get('ly_do'):
                        count['ly_do'] = _import_reason(e) if isinstance(e, ImportError) else PAGE_ERROR
                    continue
            if isinstance(pg.get('khung'), list):
                page[(read['file'], pg['page'])] = (read.get('loai'), pg['khung'])
    _assign_cells(dossier.get('rows', []), page, skip_columns)
    return province


def _assign_cells(rows, page, skip_columns):
    """Phần dòng của gan_khung: rows[]._fields_src[cột].bbox theo khung các trang (trang: {(file, trang): (loại, khung)}), sửa tại chỗ.
    BANIN_BUOC4_RUST=1 / so: bản Rust (scripts/buoc4_rust.py)."""
    gcn, id_doc = [k for k, (kind, _) in page.items() if kind != 'GT'], [k for k, (kind, _) in page.items() if kind == 'GT']
    gcn_order, id_doc_order = gcn + id_doc, id_doc + gcn
    for r in rows:
        src = r.get('_fields_src')
        if not isinstance(src, dict):
            src = r['_fields_src'] = {}
        card = None                                    # trang thẻ có số CCCD của dòng → J / K / L tìm ở đó trước (hồ sơ nhiều người)
        for c, v in sorted(r.items(), key=lambda kv: kv[0] != 'I'):
            if c.startswith('_') or c in skip_columns or v in ('', None):
                continue
            s = src.get(c)
            if isinstance(s, dict) and s.get('hop') == 'llm' and _valid(s.get('bbox')):      # hộp do LLM trả (gan_khung_llm): giữ nguyên
                continue
            if isinstance(s, dict) and s.get('file') and s.get('page') and not s.get('tu_khung'):
                k = (s['file'], s['page'])
                s['bbox'] = find_frame(c, v, page[k][1]) if k in page else (s.get('bbox') if _valid(s.get('bbox')) else None)
                continue
            if c in NOT_FOUND_OTHER_PAGE:
                continue
            preferred = ([card] if card else []) + (id_doc_order if c in ('I', 'J', 'K', 'L') else gcn_order)
            for k in preferred:
                b = find_frame(c, v, page[k][1])
                if b:
                    src[c] = {'file': k[0], 'page': k[1], 'bbox': b, 'conf': None, 'tu_khung': True}
                    if c == 'I':
                        card = k
                    break
            else:
                if isinstance(s, dict) and s.get('tu_khung'):
                    src.pop(c, None)


try:                                              # BANIN_BUOC4_RUST=1 / so: bản Rust; tắt (mặc định) thì nguyên hàm
    import buoc4_rust as _buoc4_rust
    _assign_cells = _buoc4_rust.wrap_assign_cells(_assign_cells)
except ImportError:
    pass


def missing_frames(dossier):
    """JSON hồ sơ còn trang chưa có 'khung' (chưa tính tọa độ)? Trang không OCR được (status != ok) vẫn tính — chữ in vẫn phát hiện được."""
    return any(not isinstance(pg.get('khung'), list) for read in dossier.get('documents', []) for pg in read.get('pages', []))


# ---------------------------------------------------------------- hồ sơ đã OCR: tính từ bản sao PDF cạnh JSON


def pdf_page_image(pdf, page, corner=0, side=IMAGE_SIDE):
    """Ảnh PIL trang `trang` (1-based) của PDF, cạnh dài ≤ canh, xoay `goc` (PIL, ngược chiều kim đồng hồ — như khung ảnh hiển thị)."""
    import pypdfium2 as pdfium
    import config
    with config.PDFIUM_LOCK:                      # pypdfium2 không an toàn đa luồng: luồng khung của Bước 4 / trang Rà soát cùng dựng trang (11/11/2026)
        read = pdfium.PdfDocument(str(pdf))
        try:
            pg = read[page - 1]
            w, h = pg.get_size()
            img = pg.render(scale=side / max(w, h, 1.0)).to_pil().convert('RGB')
        finally:
            read.close()
    return img.rotate(corner, expand=True) if corner else img


def compute_json(json_path, threads=None, only_missing=True, pdf_of=None, count=None):
    """Tính khung + hộp ô cho một JSON hồ sơ đã OCR (ho_so/<Mã>/<Mã>.json; PDF nằm cùng thư mục, hoặc theo pdf_cua {tên file trong
    JSON: đường dẫn PDF} — Bước 4 đưa đúng file nó vừa OCR) rồi ghi lại qua <tên>.tmp + đổi tên (ngắt giữa chừng không để JSON cụt).
    dem: như gan_khung. → số trang vừa tính (0: đã đủ, không ghi). Lỗi đọc JSON → ném."""
    import json
    import os
    p = Path(json_path)
    with open(p, encoding='utf-8') as f:
        hs = json.load(f)
    if only_missing and not missing_frames(hs):
        return 0
    n = assign_frames(hs, lambda f, tr, corner: pdf_page_image((pdf_of or {}).get(f) or p.parent / f, tr, corner), only_missing=only_missing, threads=threads,
                  count=count)
    import config
    config.write_json(p, hs)                        # tên tạm theo pid + luồng: không trùng file tạm của Bước 4 / lượt --toa-do khác (11/11/2026)
    return n


# ---------------------------------------------------------------- đường LLM: hỏi model hộp của từng ô (08/11/2026 tối)
CELL_NAMES = {'C': 'số phát hành GCN (số seri)', 'D': 'ngày cấp GCN', 'E': 'số vào sổ cấp GCN', 'H': 'họ và tên', 'I': 'số CCCD / định danh',
         'J': 'ngày sinh', 'K': 'giới tính', 'L': 'địa chỉ thường trú', 'O': 'tên người sử dụng hiện tại (phần biến động)',
         'P': 'số CCCD người sử dụng hiện tại', 'Q': 'địa chỉ người sử dụng hiện tại', 'T': 'số tờ bản đồ', 'U': 'số thửa đất',
         'V': 'số tờ bản đồ', 'W': 'số thửa đất', 'X': 'địa chỉ thửa đất', 'Z': 'loại đất', 'AE': 'loại đất', 'AJ': 'loại đất',
         'AA': 'diện tích', 'AF': 'diện tích', 'AK': 'diện tích', 'AB': 'nguồn gốc sử dụng', 'AG': 'nguồn gốc sử dụng',
         'AL': 'nguồn gốc sử dụng', 'AZ': 'số CMND trên GCN'}
BOX_PROMPT = ('Ảnh là một trang giấy tờ đất đai Việt Nam (Giấy chứng nhận quyền sử dụng đất, đơn đăng ký hoặc thẻ căn cước). Với MỖI mục '
              'dưới đây, tìm trên ảnh dòng chữ có đúng giá trị đó và trả về hộp bao sát phần chữ của GIÁ TRỊ (không gồm nhãn), tọa độ '
              'chuẩn hóa 0–1000 theo bề ngang (x) và chiều cao (y) của ảnh, gốc ở góc trên bên trái: [x_trái, y_trên, x_phải, y_dưới]. '
              'Trả về CHỈ một JSON dạng {"mã": [x0, y0, x1, y1], ...}; mục không có trên ảnh thì null, không đoán. Các mục:\n')
LLM_BOX_MAX_PAGES = 0.6           # hộp LLM cao / rộng quá nửa trang là sai (một ô chỉ một dòng); bỏ


def _valid_llm_box(b):
    """[x0, y0, x1, y1] 0–1000 từ LLM → 0–1 làm tròn 4 chữ số; sai dạng / ngoài trang / to quá → None."""
    if not (isinstance(b, (list, tuple)) and len(b) == 4):
        return None
    try:
        x0, y0, x1, y1 = (float(v) / 1000 for v in b)
    except (TypeError, ValueError):
        return None
    if not (0 <= x0 < x1 <= 1 and 0 <= y0 < y1 <= 1) or y1 - y0 > LLM_BOX_MAX_PAGES or x1 - x0 > 0.98:
        return None
    return [round(x0, 4), round(y0, 4), round(x1, 4), round(y1, 4)]


# loại tài liệu của JSON hồ sơ → loại ảnh gửi model (config.LLM_IMAGE_KIND); loại khác: không ghi loại → llm_ocr.transcribe không gửi
LLM_IMAGE_TYPES = {'GCN': 'gcn', 'GT': 'gt'}


def llm_box(image_path, item, transcribe=None, image_type=None):
    """Hỏi model OCR hộp của các ô trên ảnh trang `anh_path` (đường dẫn ảnh đã xoay đúng hướng). muc: {khóa: (cột, giá trị)} — khóa tùy ý,
    duy nhất ("H1", "I2"). → {khóa: [x0, y0, x1, y1] 0–1} chỉ gồm khóa model trả hộp hợp lệ; model lỗi / không trả JSON → {}.
    transcribe: hàm thay llm_ocr.transcribe (test). loai_anh: loại ảnh của trang ('gcn', 'gt' — config.LLM_SEND_ALLOWED)."""
    import json
    if not item:
        return {}
    if transcribe is None:
        from ocr import llm_ocr
        transcribe = partial(llm_ocr.transcribe, image_type=image_type)
    prompt = BOX_PROMPT + '\n'.join(f'- {k}: {CELL_NAMES.get(c, c)} = "{v}"' for k, (c, v) in item.items())
    text, _ = transcribe(str(image_path), prompt=prompt)
    m = re.search(r'\{.*\}', text or '', re.S)
    if not m:
        return {}
    try:
        d = json.loads(m.group(0))
    except ValueError:
        return {}
    out = {}
    for k in item:
        b = _valid_llm_box(d.get(k)) if isinstance(d, dict) else None
        if b:
            out[k] = b
    return out


def assign_frames_llm(dossier, image_of, transcribe=None, parallel=4, skip_columns=NOT_FOUND_COLUMNS):
    """Hộp từng ô bằng LLM cho các trang CHƯA có 'khung' của JSON hồ sơ (sửa tại chỗ): mỗi trang MỘT yêu cầu gồm mọi ô cần hỏi — ô có
    nguồn ở trang đó (_fields_src), và ô có giá trị mà chưa có nguồn (I/J/K/L từ thẻ, X/Z…) hỏi trên mọi trang chưa có khung (trang thẻ
    trước), trang nào trả hộp trước thì nhận. Ghi _fields_src[cột] = {file, page, bbox, 'hop': 'llm'} (+ 'tu_khung' khi trước không có nguồn);
    trang đã hỏi đánh dấu khung = [] + 'hop_llm': True (không tính RapidOCR lười nữa). anh_cua(file, trang, góc) → đường dẫn ảnh;
    `song_song` trang gửi cùng lúc (chờ mạng). → số trang đã hỏi."""
    from concurrent.futures import ThreadPoolExecutor
    page = [(read, pg) for read in dossier.get('documents', []) for pg in read.get('pages', [])
             if not isinstance(pg.get('khung'), list)]
    if not page:
        return 0
    rows = dossier.get('rows', [])
    for r in rows:
        if not isinstance(r.get('_fields_src'), dict):
            r['_fields_src'] = {}
    # mục hỏi mỗi trang: khóa "<cột><số dòng>" → (cột, giá trị, dòng, có nguồn ở trang này?)
    revoke = {}
    for read, pg in page:
        page_index = (read['file'], pg['page'])
        item = {}
        for i, r in enumerate(rows, 1):
            for c, v in r.items():
                if c.startswith('_') or c in skip_columns or v in ('', None):
                    continue
                s = r['_fields_src'].get(c)
                if isinstance(s, dict) and s.get('hop') == 'llm' and _valid(s.get('bbox')):
                    continue
                has_source = isinstance(s, dict) and s.get('file') and s.get('page') and not s.get('tu_khung')
                if has_source and (s['file'], s['page']) != page_index:
                    continue
                if not has_source and c in NOT_FOUND_OTHER_PAGE:
                    continue
                item[f'{c}{i}'] = (c, v, i - 1, bool(has_source))
        revoke[page_index] = item

    image = {}                                      # ảnh dựng TUẦN TỰ ở luồng gọi: pypdfium2 không an toàn đa luồng (chạy thật 08/11: trang
    for read, pg in page:                         # dựng song song ném lỗi → bị coi là model lỗi); chỉ yêu cầu mạng mới chạy song song
        page_index = (read['file'], pg['page'])
        if revoke[page_index]:
            try:
                image[page_index] = image_of(read['file'], pg['page'], int(pg.get('rotation') or 0))
            except Exception:  # noqa: BLE001 — ảnh hỏng: trang không có hộp, ô giữ ước lượng
                image[page_index] = None

    def _mot(read_pg):
        read, pg = read_pg
        page_index = (read['file'], pg['page'])
        item = revoke[page_index]
        if not item:
            return page_index, {}
        if image.get(page_index) is None:
            return page_index, None
        try:
            return page_index, llm_box(image[page_index], {k: (c, v) for k, (c, v, _, _) in item.items()}, transcribe, LLM_IMAGE_TYPES.get(read.get('loai')))
        except Exception:  # noqa: BLE001 — model lỗi: trang không có hộp, ô giữ ước lượng
            return page_index, None
    with ThreadPoolExecutor(max_workers=max(1, parallel)) as ex:
        result = dict(ex.map(_mot, page))
    # thẻ trước GCN cho ô chưa có nguồn; trang có nguồn luôn thắng
    order = sorted(page, key=lambda dp: dp[0].get('loai') != 'GT')
    for read, pg in order:
        page_index = (read['file'], pg['page'])
        valid = result.get(page_index)
        if valid is None:
            continue
        pg['khung'], pg['hop_llm'] = [], True
        for k, b in valid.items():
            c, _, i, has_source = revoke[page_index][k]
            src = rows[i]['_fields_src']
            s = src.get(c)
            if has_source:
                s.update(bbox=b, hop='llm')
            elif not (isinstance(s, dict) and s.get('hop') == 'llm' and _valid(s.get('bbox'))):
                src[c] = {'file': read['file'], 'page': pg['page'], 'bbox': b, 'conf': None, 'tu_khung': True, 'hop': 'llm'}
    return sum(1 for dp in page if result.get((dp[0]['file'], dp[1]['page'])) is not None)


def compute_json_llm(json_path, transcribe=None, parallel=4):
    """Như tinh_json nhưng hỏi LLM (gan_khung_llm): ảnh trang dựng từ bản sao PDF cạnh JSON vào thư mục tạm, ghi lại qua .tmp.
    → số trang đã hỏi (0: đã đủ, không ghi)."""
    import json
    import os
    import tempfile
    p = Path(json_path)
    with open(p, encoding='utf-8') as f:
        hs = json.load(f)
    if not missing_frames(hs):
        return 0
    with tempfile.TemporaryDirectory(prefix='gtdd_hop_') as center:
        def image_of(f, tr, corner):
            out = Path(center) / f'{Path(f).stem}_{tr}.png'
            pdf_page_image(p.parent / f, tr, corner).save(out)
            return out
        n = assign_frames_llm(hs, image_of, transcribe, parallel)
    if not n:
        return 0
    import config
    config.write_json(p, hs)
    return n
