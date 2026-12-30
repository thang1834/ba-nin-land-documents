"""
Tọa độ thật của từng ô dữ liệu trên ảnh trang (08/11/2026) — khung dòng của RapidOCR (model PP-OCR của Paddle chạy onnxruntime).

OCR bằng LLM (ocr/llm_ocr.py) không trả tọa độ: ho_so/<Mã>/<Mã>.json chỉ ghi file + trang đã đọc mỗi ô (rows[]._fields_src). RapidOCR
phát hiện khung từng dòng chữ rất tốt trên nền GCN / thẻ CCCD (đo 08/11/2026 trên 10 hồ sơ thật: 1,7–2,2 s/trang, CPU); chữ nhận dạng
mất dấu tiếng Việt nhưng số, mã đọc đúng (số CCCD, mã GCN 100 %, tờ/thửa 83 %), chữ viết tay (ngày cấp, số vào sổ) thường không đọc được
— đủ để KHỚP giá trị ô (đã có trong JSON) với dòng chữ rồi lấy khung; không khớp → None, trang Rà soát giữ dải ước lượng (ra_soat.vi_tri_o).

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
COT_NGAY = {'D', 'J'}
COT_SO = {'AA', 'AF', 'AK'}
COT_MA = {'C', 'E', 'I', 'P', 'AZ'}                 # số giấy tờ / mã: so chữ số, bỏ khoảng cách
COT_TO_THUA = {'T', 'U', 'V', 'W'}                 # số ngắn: phải là từ riêng VÀ có từ khóa trong dòng
COT_CAN_TU_KHOA = COT_TO_THUA | {'K'}              # K "Nam" có trong "Lục Nam", "Việt Nam": chỉ nhận dòng có nhãn Giới tính
COT_LOAI_DAT = {'Z', 'AE', 'AJ'}
# Cột điền theo quy tắc, không chép từ giấy (mã xã, pháp nhân, vai trò, lý do, phân loại): không tìm trên ảnh
COT_KHONG_TIM = {'B', 'M', 'N', 'R', 'AY'}
# Từ khóa (regex trên chữ đã bỏ dấu) của cột — cộng điểm cho dòng có nhãn; tờ/thửa bắt buộc. Nhãn in OCR hay rơi nguyên âm ("tò bn dò s:
# 50" = tờ bản đồ số, "Thưra dt sô" = thửa đất số) nên mẫu tờ / thửa chỉ giữ phụ âm
TO_BAN_DO = (r'to\W*b\w*n\W*d\w*', r'to\W*so', r'b\w*n\W*do\W*so')
THUA_DAT = (r'th\w*a\W*d\w*t', r'thua\W*so') + TO_BAN_DO
TU_KHOA = {'C': ('so phat hanh', 'seri'), 'D': ('ngay', 'thang'), 'E': ('so vao so', 'vao so'), 'H': ('ong ', 'ba ', 'ho va ten', 'ho ten', 'full name'),
           'I': ('cccd', 'cmnd', 'dinh danh', 'so / no', 'so/no', 'can cuoc', 'no.'), 'J': ('ngay sinh', 'sinh nam', 'nam sinh', 'date of birth'),
           'K': ('gioi tinh', 'sex'), 'L': ('thuong tru', 'dia chi', 'residence'), 'O': ('bien dong', 'chuyen nhuong', 'thua ke', 'tang cho'),
           'P': ('bien dong', 'cccd', 'cmnd'), 'T': TO_BAN_DO, 'V': TO_BAN_DO, 'U': THUA_DAT, 'W': THUA_DAT, 'X': ('dia chi',),
           'Z': ('loai dat', 'muc dich'), 'AE': ('loai dat', 'muc dich'), 'AJ': ('loai dat', 'muc dich'), 'AA': ('dien tich',),
           'AF': ('dien tich',), 'AK': ('dien tich',), 'AB': ('nguon goc',), 'AG': ('nguon goc',), 'AL': ('nguon goc',), 'AZ': ('cmnd', 'cccd')}
TEN_LOAI_DAT = {'ONT': 'o tai nong thon', 'ODT': 'o tai do thi', 'CLN': 'cay lau nam', 'LUC': 'trong lua', 'LUK': 'trong lua',
                'BHK': 'hang nam', 'NTS': 'thuy san', 'RSX': 'rung san xuat', 'DGT': 'giao thong'}
DIEM_TOI_THIEU = 0.5                 # RapidOCR text_score: dòng dưới mức này bỏ
CANH_ANH = 1400                      # cạnh dài ảnh trang đưa vào RapidOCR: đo 08/11/2026 trên GCN thật 2000 px 4,1 s/trang → 1400 px 2,4 s, vẫn khớp đủ ô

_engine = None
_luong_engine = None                 # số luồng CPU onnxruntime của _engine (may_doc)
_khoa = threading.RLock()            # khung_dong giữ khóa rồi gọi _lay_engine (cùng luồng) → phải là RLock
_gpu_lui_cpu = False                 # gói GPU có nhưng phiên onnxruntime thật chạy CPU (thiếu DLL CUDA / cuDNN): co_gpu() → False (11/11/2026)
_loi_dll = ''                        # lỗi preload_dlls (CUDA) để ghi vào cảnh báo
_da_bao_cpu = False                  # cảnh báo lùi CPU chỉ in một lần mỗi tiến trình


THIEU_RAPIDOCR = 'thiếu rapidocr'   # ly_do_rapidocr khi máy không cài gói rapidocr (tùy chọn): Bước 4 im lặng như trước
GOI_PIP = {'cv2': 'opencv-python-headless'}
LOI_TRANG = 'ảnh trang hay RapidOCR lỗi'      # lỗi từng trang của gan_khung không phải lỗi import (bản Rust: mọi trang lỗi)


def _ly_do_import(e):
    """Lỗi import → lý do ngắn không lộ code: 'thiếu cv2 (gói opencv-python-headless)' / 'onnxruntime nạp lỗi'."""
    ten = (getattr(e, 'name', None) or '').split('.')[0]
    goi = f' (gói {GOI_PIP[ten]})' if ten in GOI_PIP else ''
    if isinstance(e, ModuleNotFoundError) and ten:
        return f'thiếu {ten}{goi}'
    return f'{ten or "thư viện"}{goi} nạp lỗi'


def ly_do_rapidocr():
    """'' khi RapidOCR dùng được, không thì lý do ngắn (THIEU_RAPIDOCR, 'thiếu onnxruntime', 'thiếu cv2 (gói opencv-python-headless)'…).
    Kiểm THẬT (28/11/2026): `import rapidocr` nạp lười nên vẫn qua khi gói opencv-python-headless còn metadata mà mất thư mục cv2 —
    máy chính khi đó OCR Bước 4 xong mà hồ sơ không có khung, không báo gì; nay import cả onnxruntime, cv2 và `from rapidocr import
    RapidOCR` (bắt ImportError / OSError — DLL hỏng). Không khởi tạo model."""
    try:
        import rapidocr  # noqa: F401
    except (ImportError, OSError):
        return THIEU_RAPIDOCR
    for ten in ('onnxruntime', 'cv2'):
        try:
            importlib.import_module(ten)
        except (ImportError, OSError) as e:
            return _ly_do_import(e if getattr(e, 'name', None) else ImportError(name=ten))
    try:
        from rapidocr import RapidOCR  # noqa: F401
    except (ImportError, OSError) as e:
        return _ly_do_import(e if getattr(e, 'name', None) else ImportError(name='rapidocr'))
    return ''


def co_rapidocr():
    """RapidOCR dùng được không (ly_do_rapidocr rỗng) — import muộn, không khởi tạo model."""
    return not ly_do_rapidocr()


def cach_sua_rapidocr(ly_do):
    """Cách sửa ngắn theo lý do của ly_do_rapidocr / lỗi trang."""
    if 'cv2' in ly_do:
        return ('cài lại opencv-python-headless đúng bản ghim: pip install --force-reinstall --no-deps opencv-python-headless -c '
                'constraints.txt (không cài thêm opencv-python — hai gói chung thư mục cv2, gỡ một gói là mất cả hai)')
    if 'onnxruntime' in ly_do:
        return 'cài một bản onnxruntime: pip install -r requirements-cpu.txt -c constraints.txt (máy GPU: docs/cai-dat.md)'
    if ly_do == LOI_TRANG:
        return 'kiểm PDF của phiên còn mở được không, rồi cài lại thư viện: pip install -r requirements.txt -c constraints.txt'
    return 'cài lại thư viện: pip install -r requirements.txt -c constraints.txt'


def canh_bao_khung(ly_do, tinh=None, thu=None):
    """Dòng ⚠ khi bật tọa độ ô mà RapidOCR không chạy được (tinh / thu None) hay chỉ tính được tinh/thu trang (≤ một nửa) — lý do ngắn
    + cách sửa, không traceback. Bản Rust (`banin buoc-4`, rust/crates/banin/src/buoc_4/don_vi.rs) in đúng câu này khi đếm trang."""
    dem = 'không tính được' if thu is None else f'chỉ tính được {tinh}/{thu} trang'
    return (f'   ⚠ Tọa độ ô: {dem} — {ly_do}; hồ sơ thiếu khung ô trên ảnh, trang Rà soát chỉ hiện dải ước lượng. Cách sửa: '
            f'{cach_sua_rapidocr(ly_do)}, rồi chạy Bước 4 --toa-do cho phiên.')


def loai_gpu():
    """GPU RapidOCR được chạy: 'CUDA' (gói onnxruntime-gpu, card NVIDIA), 'DirectML' (gói onnxruntime-directml, card bất kỳ có
    DirectX 12 trên Windows — 11/11/2026) hay '' (CPU: gói onnxruntime thường, hoặc config.RAPIDOCR_GPU tắt). Không nạp model."""
    import config
    if not getattr(config, 'RAPIDOCR_GPU', True):
        return ''
    try:
        import onnxruntime
        co = onnxruntime.get_available_providers()
    except Exception:  # noqa: BLE001 — thiếu gói / DLL hỏng: chạy CPU
        return ''
    return 'CUDA' if 'CUDAExecutionProvider' in co else 'DirectML' if 'DmlExecutionProvider' in co else ''


def co_gpu():
    """RapidOCR được chạy trên GPU (loai_gpu: CUDA hoặc DirectML) — và phiên onnxruntime thật (nếu engine đã dựng) không lùi về CPU."""
    return bool(loai_gpu()) and not _gpu_lui_cpu


def _kiem_gpu_that(gpu):
    """Sau khi dựng engine / đọc trang đầu: phiên onnxruntime thật chạy GPU hay đã lùi về CPU — gói onnxruntime-gpu luôn liệt kê CUDA
    dù thiếu DLL CUDA / cuDNN, còn RapidOCR và onnxruntime chỉ cảnh báo ở mức log đã tắt (rà soát 11/11/2026). Lùi CPU → ghi
    _gpu_lui_cpu (co_gpu / tien_trinh_toi_da theo thực tế) và in một dòng ⚠ một lần mỗi tiến trình, nêu cách cài."""
    global _gpu_lui_cpu, _da_bao_cpu
    if not gpu:
        return
    that = may_doc()
    if not that or not that.startswith('CPU'):
        return
    _gpu_lui_cpu = True
    if not _da_bao_cpu:
        _da_bao_cpu = True
        cach = ('cài onnxruntime-gpu kèm thư viện CUDA / cuDNN: pip install "onnxruntime-gpu[cuda,cudnn]" và driver NVIDIA mới'
                if gpu == 'CUDA' else 'card phải có DirectX 12; cài lại onnxruntime-directml')
        print(f'⚠ RapidOCR: máy có gói GPU ({gpu}) nhưng onnxruntime đang chạy CPU'
              + (f' — nạp DLL lỗi: {_loi_dll}' if _loi_dll else '') + f'. Để chạy GPU: {cach}. Đang đọc bằng {that}.', flush=True)


DML_CAU_HINH = {'performance_preference': 'high_performance', 'device_filter': 'gpu'}   # card mạnh nhất (card rời nếu máy có)

def _va_dml_rapidocr():
    """RapidOCR 3.10 đưa dml_ep_cfg cho onnxruntime dạng DictConfig (OmegaConf): onnxruntime từ chối ("'providers' values must be
    either strings or (string, dict) tuples") rồi lặng lẽ lùi về CPU; không đặt dml_ep_cfg thì nó đưa cấu hình CPU — chạy được trên card
    0 của DirectX nhưng không chọn được card. Thay ProviderConfig.dml_ep_cfg bằng hàm trả dict thường DML_CAU_HINH. Bản RapidOCR khác
    cấu trúc → để nguyên (card 0)."""
    import importlib
    try:
        pc = importlib.import_module('rapidocr.inference_engine.onnxruntime.provider_config')
        pc.ProviderConfig.dml_ep_cfg = lambda self: dict(DML_CAU_HINH)
    except (ImportError, AttributeError):
        pass


def luong_toi_da(so_luong_cpu=None):
    """Tổng số luồng CPU mọi RapidOCR của một lượt được dùng: config.RAPIDOCR_CPU_THREADS, 0 = nửa số luồng CPU của máy (so_luong_cpu,
    None = os.cpu_count()), ít nhất 1 — nửa còn lại cho Windows, giao diện và các luồng gọi LLM."""
    import os
    import config
    n = int(getattr(config, 'RAPIDOCR_CPU_THREADS', 0) or 0)
    return max(1, n if n > 0 else (so_luong_cpu or os.cpu_count() or 2) // 2)


def bo_nho_gpu_gb():
    """Bộ nhớ riêng (GB) của card màn hình lớn nhất trong máy — Windows ghi sẵn ở registry (HardwareInformation.qwMemorySize của từng
    card, không cần thư viện ngoài; đo 13/11/2026: RTX 3070 Laptop 8,0, card tích hợp AMD Radeon 0,5 — card tích hợp mượn RAM máy nên
    số này nhỏ). Không đọc được / hệ điều hành khác → None."""
    import sys
    if sys.platform != 'win32':
        return None
    import winreg
    lon = 0
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r'SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}') as goc:
            for i in range(64):
                try:
                    with winreg.OpenKey(goc, winreg.EnumKey(goc, i)) as card:
                        v = winreg.QueryValueEx(card, 'HardwareInformation.qwMemorySize')[0]
                except (PermissionError, FileNotFoundError):     # khóa con không phải card (Properties, Configuration)
                    continue
                except OSError:                   # hết khóa con
                    break
                lon = max(lon, v if isinstance(v, int) else int.from_bytes(v, 'little'))
    except OSError:
        return None
    return round(lon / 2**30, 1) if lon else None


def tien_trinh_toi_da(so_luong_cpu=None, tran_gpu=None):
    """Số tiến trình RapidOCR chạy song song tối đa: GPU → tran_gpu (trần riêng của nơi gọi — trang Đổi tên theo mã GCN tính theo bộ
    nhớ card) hoặc config.RAPIDOCR_GPU_PROCESSES (mỗi tiến trình hơn 1 GB bộ nhớ GPU); CPU → luong_toi_da (mỗi tiến trình ít nhất một
    luồng onnxruntime)."""
    import config
    return max(1, int(tran_gpu or getattr(config, 'RAPIDOCR_GPU_PROCESSES', 2))) if co_gpu() else luong_toi_da(so_luong_cpu)


def _lay_engine(luong=None):
    """Một RapidOCR cho cả tiến trình (khởi tạo ~1 s, model ~32 MB nạp một lần). loai_gpu() → chạy CUDA / DirectML. luong: số luồng
    CPU của onnxruntime (None = luong_toi_da()), không quá luong_toi_da() — giữ cả khi chạy GPU: thiếu thư viện CUDA thì onnxruntime
    lặng lẽ lùi về CPU. Đã có engine mà luong được chỉ rõ khác số luồng của engine đó → dựng lại (trang Đổi tên theo mã GCN đọc lần
    lượt 1 luồng trong tiến trình giao diện, nơi trang khác có thể đã dựng engine nửa số luồng CPU)."""
    global _engine, _luong_engine, _gpu_lui_cpu, _loi_dll
    with _khoa:
        toi_da = luong_toi_da()
        if _engine is None or (luong and max(1, min(int(luong), toi_da)) != _luong_engine):
            from rapidocr import RapidOCR
            _luong_engine = max(1, min(int(luong or toi_da), toi_da))
            params = {'Global.log_level': 'error', 'EngineConfig.onnxruntime.intra_op_num_threads': _luong_engine}
            gpu = loai_gpu()
            if gpu == 'DirectML':
                _va_dml_rapidocr()
                params['EngineConfig.onnxruntime.use_dml'] = True
            elif gpu == 'CUDA':
                import onnxruntime
                try:
                    onnxruntime.preload_dlls()        # CUDA / cuDNN từ các gói pip nvidia-*: không nạp trước thì phiên lùi về CPU
                except Exception as e:  # noqa: BLE001 — onnxruntime cũ không có hàm này / thiếu DLL: phiên tự lùi về CPU, _kiem_gpu_that báo
                    _loi_dll = f'{type(e).__name__}: {e}'
                onnxruntime.set_default_logger_severity(3)     # bỏ cảnh báo "No registered plugin EP device …" in rác vào log
                params['EngineConfig.onnxruntime.use_cuda'] = True
                # mỗi trang một cỡ ảnh: EXHAUSTIVE (mặc định của RapidOCR) dò lại thuật toán cuDNN mỗi cỡ mới — đo chậm hơn 20 %
                params['EngineConfig.onnxruntime.cuda_ep_cfg.cudnn_conv_algo_search'] = 'HEURISTIC'
                # arena_extend_strategy để mặc định (kNextPowerOfTwo): thử kSameAsRequested 13/11/2026 — bộ nhớ card một tiến trình tăng gấp đôi
            _engine = RapidOCR(params=params)
            _gpu_lui_cpu = False
            _kiem_gpu_that(gpu)                   # phiên dựng ngay → biết liền; model nạp lười → khung_dong kiểm sau trang đầu
        return _engine


def may_doc():
    """RapidOCR của tiến trình này chạy trên gì — 'GPU (CUDA)' / 'GPU (DirectML)' / 'CPU N luồng' — theo phiên onnxruntime thật (model nạp lười ở lần đọc
    đầu); chưa đọc trang nào → ''."""
    try:
        p = _engine.text_det.session.session.get_providers()[0]
    except Exception:  # noqa: BLE001
        return ''
    return {'CUDAExecutionProvider': 'GPU (CUDA)', 'DmlExecutionProvider': 'GPU (DirectML)'}.get(p, f'CPU {_luong_engine} luồng')


def _anh(anh):
    from PIL import Image, ImageOps
    if isinstance(anh, (bytes, bytearray)):
        anh = io.BytesIO(bytes(anh))
    if isinstance(anh, (str, Path, io.BytesIO)):
        return ImageOps.exif_transpose(Image.open(anh)).convert('RGB')
    return anh.convert('RGB') if anh.mode != 'RGB' else anh


def khung_dong(anh, luong=None):
    """Khung từng dòng chữ RapidOCR phát hiện trên ảnh trang (ảnh PIL / đường dẫn / bytes — đã xoay đúng hướng hiển thị):
    [[text, x0, y0, x1, y1, conf], …] tọa độ 0–1 theo (rộng, cao) ảnh, làm tròn 4 chữ số, xếp từ trên xuống; không có chữ → [].
    Đừng bỏ bước xoay dòng (use_cls) hay tăng mẻ nhận dạng (rec_batch_num) để đọc nhanh hơn — thử 13/11/2026 cho lượt nhận loại trang
    của trang Đổi tên theo mã GCN (0,79 → 0,44 giây/trang): mẻ 16 làm rụng dấu cách ("GIAY CHÚNG NHAN" → "GIAYCHUNG NHAN" — bìa không
    còn được nhận), bỏ cls làm mất chữ ở trang quét ngược; file gộp 346 trang sót 2 bìa + 2 trang mặt trong; mẻ 16 còn chiếm thêm
    ~0,5 GB bộ nhớ card mỗi tiến trình."""
    import numpy as np
    img = _anh(anh)
    if max(img.size) > CANH_ANH:                  # ảnh 300 dpi của Bước 4 (~2500 px): thu về CANH_ANH — det chạy nhanh gấp đôi, khung 0–1 không đổi
        img = img.copy()
        img.thumbnail((CANH_ANH, CANH_ANH))
    w, h = img.size
    with _khoa:                                   # RapidOCR dùng trạng thái chung trong lúc chạy — một trang một lúc mỗi tiến trình
        kq = _lay_engine(luong)(np.array(img))
        if not _da_bao_cpu and not _gpu_lui_cpu:
            _kiem_gpu_that(loai_gpu())            # model nạp lười: sau trang đầu mới biết phiên thật chạy GPU hay CPU
    out = []
    for hop, text, diem in zip(kq.boxes if kq.boxes is not None else [], kq.txts or [], kq.scores or []):
        if not str(text).strip() or float(diem) < DIEM_TOI_THIEU:
            continue
        xs, ys = [float(p[0]) for p in hop], [float(p[1]) for p in hop]
        out.append([str(text).strip(), round(max(0.0, min(xs) / w), 4), round(max(0.0, min(ys) / h), 4),
                    round(min(1.0, max(xs) / w), 4), round(min(1.0, max(ys) / h), 4), round(float(diem), 3)])
    out.sort(key=lambda d: (d[2], d[1]))
    return out


try:                                              # BANIN_OCR_RUST=1 / so: RapidOCR bản Rust (scripts/ocr_rust.py); tắt (mặc định) thì nguyên hàm
    import ocr_rust as _ocr_rust
    khung_dong = _ocr_rust.choose_frame_row(khung_dong)
except ImportError:
    pass


# ---------------------------------------------------------------- khớp giá trị ô với dòng chữ
def gon(s):
    """Bỏ dấu (đ → d), chữ thường, gọn khoảng trắng — chữ RapidOCR mất dấu / sai dấu so được với giá trị có dấu."""
    s = unicodedata.normalize('NFD', str(s or '')).replace('đ', 'd').replace('Đ', 'D')
    return re.sub(r'\s+', ' ', ''.join(ch for ch in s if not unicodedata.combining(ch)).lower()).strip()


def _ngay(v):
    """(ngày, tháng, năm) của giá trị ô ngày; chỉ năm → (None, None, năm); khác → None."""
    if isinstance(v, date):
        return v.day, v.month, v.year
    s = str(v or '').strip()
    if m := re.fullmatch(r'(\d{4})-(\d{1,2})-(\d{1,2})(?:[ T].*)?', s):
        return int(m[3]), int(m[2]), int(m[1])
    if m := re.fullmatch(r'(\d{1,2})/(\d{1,2})/(\d{4})', s):
        return int(m[1]), int(m[2]), int(m[3])
    return (None, None, int(s)) if re.fullmatch(r'(18|19|20)\d\d', s) else None


def _khoang_cach(a, b):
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


def _tim_gan(mau, g, sai):
    """Vị trí (đầu, cuối) của đoạn trong `g` gần `mau` nhất, cho phép tối đa `sai` ký tự khác (thay / thiếu / thừa). Khớp đúng trước;
    không có thì quét cửa sổ dài bằng mẫu ±1 — chuỗi ngắn nên đủ nhanh. None khi không đạt."""
    if not mau:
        return None
    i = g.find(mau)
    if i >= 0:
        return i, i + len(mau)
    if not sai or len(g) < len(mau) - sai or len(mau) > 30:
        return None
    tu = mau.split()
    if len(tu) >= 2 and not any(t in g for t in tu if len(t) >= 3):  # lọc nhanh (chữ nhiều từ): không từ nào có trong dòng → không quét
        return None
    tot = None
    for n in sorted(range(len(mau) - sai, len(mau) + sai + 1), key=lambda n: abs(n - len(mau))):   # cửa sổ dài bằng mẫu trước, rồi ±sai (OCR rơi chữ)
        if n <= 0:
            continue
        for i in range(0, max(1, len(g) - n + 1)):
            d = _khoang_cach(mau, g[i:i + n])
            if d <= sai and (tot is None or d < tot[0]):
                tot = (d, i, i + n)
    return (tot[1], tot[2]) if tot else None


def _so_trong(g):
    """Vị trí ký tự số trong `g` → chuỗi số liền (bỏ khoảng cách, dấu chấm giữa nhóm số) + bảng ánh xạ ngược chỉ số."""
    so, vi = [], []
    for i, ch in enumerate(g):
        if ch.isdigit() or ch.isalpha():
            so.append(ch)
            vi.append(i)
    return ''.join(so), vi


def _khop_dong(cot, v, g):
    """Giá trị `v` của cột `cot` có trong dòng đã gon `g`? → (đầu, cuối) của đoạn khớp trong g, hoặc None. Cách so theo loại cột:
    ngày đủ ngày-tháng-năm (chỉ năm: năm); diện tích số với dấu , hoặc .; mã / số giấy tờ so chữ-số bỏ khoảng cách, sai ≤ 1 ký tự khi
    dài ≥ 10; tờ/thửa là từ riêng; mã loại đất theo mã hoặc tên; chữ (tên, địa chỉ) bỏ dấu, chịu sai 1–2 ký tự hoặc ≥ 60 % từ."""
    if cot in COT_NGAY:
        n = _ngay(v)
        if not n:
            return None
        m_nam = re.search(rf'(?<!\d){n[2]}(?!\d)', g)
        if not m_nam:
            return None
        if n[0] is None:
            return m_nam.span()
        m_ng = re.search(rf'(?<!\d)0?{n[0]}(?!\d)', g)
        m_th = re.search(rf'(?<!\d)0?{n[1]}(?!\d)', g)
        if not (m_ng and m_th):
            return None
        return min(m_ng.start(), m_th.start(), m_nam.start()), max(m_ng.end(), m_th.end(), m_nam.end())
    if cot in COT_SO:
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
    gv = gon(v)
    if not gv:
        return None
    if cot in COT_TO_THUA:
        m = re.search(rf'(?<![\w.,]){re.escape(gv)}(?!\w)', g)
        return m.span() if m else None
    if cot in COT_MA:
        mau = re.sub(r'\W+', '', gv)
        if len(mau) < 4:
            m = re.search(rf'(?<!\w){re.escape(mau)}(?!\w)', g)
            return m.span() if m else None
        so, vi = _so_trong(g)
        kq = _tim_gan(mau, so, 1 if len(mau) >= 10 else 0)
        return (vi[kq[0]], vi[kq[1] - 1] + 1) if kq else None
    if cot in COT_LOAI_DAT:
        ten = TEN_LOAI_DAT.get(str(v).strip().upper())
        if ten and (i := g.find(ten)) >= 0:
            return i, i + len(ten)
        m = re.search(rf'(?<![a-z]){re.escape(gv)}(?![a-z])', g)
        return m.span() if m else None
    if cot == 'K':                                        # thẻ in "Giới tính / Sex: Nữ" — OCR hay rơi dấu thành "N": nhận chữ sau nhãn
        m = re.search(r'(?:gioi tinh|sex)[^:]*:\s*(n\w*)', g)
        return m.span(1) if m and (m[1] == gv or m[1] in ('n', 'nam', 'nu')) else None
    if len(gv) <= 2:                                      # chữ ngắn: từ riêng
        m = re.search(rf'(?<!\w){re.escape(gv)}(?!\w)', g)
        return m.span() if m else None
    kq = _tim_gan(gv, g, 2 if len(gv) >= 12 else 1 if len(gv) >= 6 else 0)
    if kq:
        return kq
    tu = [t for t in gv.split() if len(t) >= 2]
    co = [m for t in tu if (m := re.search(rf'(?<!\w){re.escape(t)}(?!\w)', g))]
    if len(tu) >= 2 and len(co) >= max(2, -(-6 * len(tu) // 10)):
        return min(m.start() for m in co), max(m.end() for m in co)
    return None


def _co_tu_khoa(tu_khoa, g):
    return any(re.search(t, g) for t in tu_khoa)


def _cung_dong(a, b):
    """Hai khung nằm cùng một dòng (y đè nhau ≥ 50 % khung thấp hơn)."""
    cao = min(a[4] - a[2], b[4] - b[2])
    return cao > 0 and min(a[4], b[4]) - max(a[2], b[2]) >= 0.5 * cao


def tim_khung(cot, gia_tri, khung):
    """Hộp [x0, y0, x1, y1] (0–1) của ô `cot` có giá trị `gia_tri` trong các khung dòng của trang (khung_dong). Điểm mỗi dòng khớp:
    +2 có từ khóa của cột trong dòng (TU_KHOA), +1 từ khóa ở khung kề trái cùng dòng (nhãn "Số / No." rồi số ở khung riêng trên thẻ);
    tờ / thửa bắt buộc có từ khóa (số ngắn xuất hiện khắp trang). Bề ngang thu về đoạn chữ khớp theo tỉ lệ ký tự trong dòng (± nửa ký
    tự), chiều cao lấy cả khung dòng. Nhiều dòng cùng điểm → dòng trên. Không khớp → None."""
    if gia_tri in ('', None) or not khung:
        return None
    tu_khoa = TU_KHOA.get(cot, ())
    tot = None
    for i, d in enumerate(khung):
        g = gon(d[0])
        kq = _khop_dong(cot, gia_tri, g)
        if not kq:
            continue
        diem = 2 if _co_tu_khoa(tu_khoa, g) else 0
        if not diem and tu_khoa:
            for k in khung:
                if k is not d and k[3] <= d[1] + 0.02 and _cung_dong(k, d) and _co_tu_khoa(tu_khoa, gon(k[0])):
                    diem = 1
                    break
        if cot in COT_CAN_TU_KHOA and not diem:
            continue
        if tot is None or diem > tot[0]:
            tot = (diem, i, kq, g)
    if tot is None:
        return None
    _, i, (dau, cuoi), g = tot
    text, x0, y0, x1, y1, _ = khung[i]
    n = max(len(g), 1)
    rong = (x1 - x0) / n
    return [round(max(x0, x0 + (dau - 0.5) * rong), 4), y0, round(min(x1, x0 + (cuoi + 0.5) * rong), 4), y1]


# ---------------------------------------------------------------- ghi vào JSON hồ sơ
KHONG_TIM_KHAC_TRANG = {'C', 'E'}       # mã GCN in nhiều chỗ (bìa, trang 2): chỉ tìm ở trang đã đọc; cột khác không có nguồn → tìm mọi trang


def _hop_le(b):
    return isinstance(b, (list, tuple)) and len(b) == 4 and all(isinstance(x, (int, float)) and 0 <= x <= 1 for x in b)


def gan_khung(ho_so, anh_cua, chi_thieu=True, luong=None, cot_bo=COT_KHONG_TIM, dem=None):
    """Ghi khung dòng + hộp từng ô vào dict JSON hồ sơ (sửa tại chỗ): documents[].pages[].khung = khung_dong(ảnh trang đã xoay theo
    'rotation'); rows[]._fields_src[cột].bbox = tim_khung(...) trên trang đã đọc ô (0–1); cột có giá trị mà không có nguồn (I/J/K/L lấy từ
    thẻ qua merge_cards) → tìm ở mọi trang: GCN trước, GT trước với K / J / I / L; tìm được thì thêm _fields_src[cột] kèm 'tu_khung': True.
    anh_cua(tên file, số trang, góc xoay) → ảnh (PIL / bytes / đường dẫn); ném lỗi → trang đó không có khung (bỏ qua).
    chi_thieu: trang đã có 'khung' giữ nguyên (chạy lại không tính lại); ô đã có hộp LLM ('hop': 'llm') giữ nguyên. dem (dict, tùy chọn)
    cộng dồn 'thu' (số trang thử tính) và 'ly_do' (lý do ngắn của trang lỗi đầu tiên) — Bước 4 báo ⚠ khi tính được ≤ một nửa
    (canh_bao_khung; 28/11/2026 lỗi từng trang bị nuốt hết, không ai biết). → số trang vừa tính."""
    trang = {}
    tinh = 0
    for doc in ho_so.get('documents', []):
        for pg in doc.get('pages', []):
            if not chi_thieu or not isinstance(pg.get('khung'), list):
                if dem is not None:
                    dem['thu'] = dem.get('thu', 0) + 1
                try:
                    pg['khung'] = khung_dong(anh_cua(doc['file'], pg['page'], int(pg.get('rotation') or 0)), luong)
                    tinh += 1
                except Exception as e:  # noqa: BLE001 — ảnh hỏng / không dựng được: trang không có khung, ô của nó giữ ước lượng
                    if dem is not None and not dem.get('ly_do'):
                        dem['ly_do'] = _ly_do_import(e) if isinstance(e, ImportError) else LOI_TRANG
                    continue
            if isinstance(pg.get('khung'), list):
                trang[(doc['file'], pg['page'])] = (doc.get('loai'), pg['khung'])
    _gan_o(ho_so.get('rows', []), trang, cot_bo)
    return tinh


def _gan_o(rows, trang, cot_bo):
    """Phần dòng của gan_khung: rows[]._fields_src[cột].bbox theo khung các trang (trang: {(file, trang): (loại, khung)}), sửa tại chỗ.
    BANIN_BUOC4_RUST=1 / so: bản Rust (scripts/buoc4_rust.py)."""
    gcn, gt = [k for k, (loai, _) in trang.items() if loai != 'GT'], [k for k, (loai, _) in trang.items() if loai == 'GT']
    thu_tu_gcn, thu_tu_gt = gcn + gt, gt + gcn
    for r in rows:
        src = r.get('_fields_src')
        if not isinstance(src, dict):
            src = r['_fields_src'] = {}
        the = None                                    # trang thẻ có số CCCD của dòng → J / K / L tìm ở đó trước (hồ sơ nhiều người)
        for c, v in sorted(r.items(), key=lambda kv: kv[0] != 'I'):
            if c.startswith('_') or c in cot_bo or v in ('', None):
                continue
            s = src.get(c)
            if isinstance(s, dict) and s.get('hop') == 'llm' and _hop_le(s.get('bbox')):      # hộp do LLM trả (gan_khung_llm): giữ nguyên
                continue
            if isinstance(s, dict) and s.get('file') and s.get('page') and not s.get('tu_khung'):
                k = (s['file'], s['page'])
                s['bbox'] = tim_khung(c, v, trang[k][1]) if k in trang else (s.get('bbox') if _hop_le(s.get('bbox')) else None)
                continue
            if c in KHONG_TIM_KHAC_TRANG:
                continue
            uu_tien = ([the] if the else []) + (thu_tu_gt if c in ('I', 'J', 'K', 'L') else thu_tu_gcn)
            for k in uu_tien:
                b = tim_khung(c, v, trang[k][1])
                if b:
                    src[c] = {'file': k[0], 'page': k[1], 'bbox': b, 'conf': None, 'tu_khung': True}
                    if c == 'I':
                        the = k
                    break
            else:
                if isinstance(s, dict) and s.get('tu_khung'):
                    src.pop(c, None)


try:                                              # BANIN_BUOC4_RUST=1 / so: bản Rust; tắt (mặc định) thì nguyên hàm
    import buoc4_rust as _buoc4_rust
    _gan_o = _buoc4_rust.wrap_assign_cells(_gan_o)
except ImportError:
    pass


def thieu_khung(ho_so):
    """JSON hồ sơ còn trang chưa có 'khung' (chưa tính tọa độ)? Trang không OCR được (status != ok) vẫn tính — chữ in vẫn phát hiện được."""
    return any(not isinstance(pg.get('khung'), list) for doc in ho_so.get('documents', []) for pg in doc.get('pages', []))


# ---------------------------------------------------------------- hồ sơ đã OCR: tính từ bản sao PDF cạnh JSON


def anh_trang_pdf(pdf, trang, goc=0, canh=CANH_ANH):
    """Ảnh PIL trang `trang` (1-based) của PDF, cạnh dài ≤ canh, xoay `goc` (PIL, ngược chiều kim đồng hồ — như khung ảnh hiển thị)."""
    import pypdfium2 as pdfium
    import config
    with config.PDFIUM_LOCK:                      # pypdfium2 không an toàn đa luồng: luồng khung của Bước 4 / trang Rà soát cùng dựng trang (11/11/2026)
        doc = pdfium.PdfDocument(str(pdf))
        try:
            pg = doc[trang - 1]
            w, h = pg.get_size()
            img = pg.render(scale=canh / max(w, h, 1.0)).to_pil().convert('RGB')
        finally:
            doc.close()
    return img.rotate(goc, expand=True) if goc else img


def tinh_json(json_path, luong=None, chi_thieu=True, pdf_cua=None, dem=None):
    """Tính khung + hộp ô cho một JSON hồ sơ đã OCR (ho_so/<Mã>/<Mã>.json; PDF nằm cùng thư mục, hoặc theo pdf_cua {tên file trong
    JSON: đường dẫn PDF} — Bước 4 đưa đúng file nó vừa OCR) rồi ghi lại qua <tên>.tmp + đổi tên (ngắt giữa chừng không để JSON cụt).
    dem: như gan_khung. → số trang vừa tính (0: đã đủ, không ghi). Lỗi đọc JSON → ném."""
    import json
    import os
    p = Path(json_path)
    with open(p, encoding='utf-8') as f:
        hs = json.load(f)
    if chi_thieu and not thieu_khung(hs):
        return 0
    n = gan_khung(hs, lambda f, tr, goc: anh_trang_pdf((pdf_cua or {}).get(f) or p.parent / f, tr, goc), chi_thieu=chi_thieu, luong=luong,
                  dem=dem)
    import config
    config.write_json(p, hs)                        # tên tạm theo pid + luồng: không trùng file tạm của Bước 4 / lượt --toa-do khác (11/11/2026)
    return n


# ---------------------------------------------------------------- đường LLM: hỏi model hộp của từng ô (08/11/2026 tối)
TEN_O = {'C': 'số phát hành GCN (số seri)', 'D': 'ngày cấp GCN', 'E': 'số vào sổ cấp GCN', 'H': 'họ và tên', 'I': 'số CCCD / định danh',
         'J': 'ngày sinh', 'K': 'giới tính', 'L': 'địa chỉ thường trú', 'O': 'tên người sử dụng hiện tại (phần biến động)',
         'P': 'số CCCD người sử dụng hiện tại', 'Q': 'địa chỉ người sử dụng hiện tại', 'T': 'số tờ bản đồ', 'U': 'số thửa đất',
         'V': 'số tờ bản đồ', 'W': 'số thửa đất', 'X': 'địa chỉ thửa đất', 'Z': 'loại đất', 'AE': 'loại đất', 'AJ': 'loại đất',
         'AA': 'diện tích', 'AF': 'diện tích', 'AK': 'diện tích', 'AB': 'nguồn gốc sử dụng', 'AG': 'nguồn gốc sử dụng',
         'AL': 'nguồn gốc sử dụng', 'AZ': 'số CMND trên GCN'}
PROMPT_HOP = ('Ảnh là một trang giấy tờ đất đai Việt Nam (Giấy chứng nhận quyền sử dụng đất, đơn đăng ký hoặc thẻ căn cước). Với MỖI mục '
              'dưới đây, tìm trên ảnh dòng chữ có đúng giá trị đó và trả về hộp bao sát phần chữ của GIÁ TRỊ (không gồm nhãn), tọa độ '
              'chuẩn hóa 0–1000 theo bề ngang (x) và chiều cao (y) của ảnh, gốc ở góc trên bên trái: [x_trái, y_trên, x_phải, y_dưới]. '
              'Trả về CHỈ một JSON dạng {"mã": [x0, y0, x1, y1], ...}; mục không có trên ảnh thì null, không đoán. Các mục:\n')
HOP_LLM_TOI_DA_TRANG = 0.6           # hộp LLM cao / rộng quá nửa trang là sai (một ô chỉ một dòng); bỏ


def _hop_llm_hop_le(b):
    """[x0, y0, x1, y1] 0–1000 từ LLM → 0–1 làm tròn 4 chữ số; sai dạng / ngoài trang / to quá → None."""
    if not (isinstance(b, (list, tuple)) and len(b) == 4):
        return None
    try:
        x0, y0, x1, y1 = (float(v) / 1000 for v in b)
    except (TypeError, ValueError):
        return None
    if not (0 <= x0 < x1 <= 1 and 0 <= y0 < y1 <= 1) or y1 - y0 > HOP_LLM_TOI_DA_TRANG or x1 - x0 > 0.98:
        return None
    return [round(x0, 4), round(y0, 4), round(x1, 4), round(y1, 4)]


# loại tài liệu của JSON hồ sơ → loại ảnh gửi model (config.LLM_IMAGE_KIND); loại khác: không ghi loại → llm_ocr.transcribe không gửi
LOAI_ANH_LLM = {'GCN': 'gcn', 'GT': 'gt'}


def hop_llm(anh_path, muc, transcribe=None, loai_anh=None):
    """Hỏi model OCR hộp của các ô trên ảnh trang `anh_path` (đường dẫn ảnh đã xoay đúng hướng). muc: {khóa: (cột, giá trị)} — khóa tùy ý,
    duy nhất ("H1", "I2"). → {khóa: [x0, y0, x1, y1] 0–1} chỉ gồm khóa model trả hộp hợp lệ; model lỗi / không trả JSON → {}.
    transcribe: hàm thay llm_ocr.transcribe (test). loai_anh: loại ảnh của trang ('gcn', 'gt' — config.LLM_SEND_ALLOWED)."""
    import json
    if not muc:
        return {}
    if transcribe is None:
        from ocr import llm_ocr
        transcribe = partial(llm_ocr.transcribe, loai_anh=loai_anh)
    prompt = PROMPT_HOP + '\n'.join(f'- {k}: {TEN_O.get(c, c)} = "{v}"' for k, (c, v) in muc.items())
    text, _ = transcribe(str(anh_path), prompt=prompt)
    m = re.search(r'\{.*\}', text or '', re.S)
    if not m:
        return {}
    try:
        d = json.loads(m.group(0))
    except ValueError:
        return {}
    out = {}
    for k in muc:
        b = _hop_llm_hop_le(d.get(k)) if isinstance(d, dict) else None
        if b:
            out[k] = b
    return out


def gan_khung_llm(ho_so, anh_cua, transcribe=None, song_song=4, cot_bo=COT_KHONG_TIM):
    """Hộp từng ô bằng LLM cho các trang CHƯA có 'khung' của JSON hồ sơ (sửa tại chỗ): mỗi trang MỘT yêu cầu gồm mọi ô cần hỏi — ô có
    nguồn ở trang đó (_fields_src), và ô có giá trị mà chưa có nguồn (I/J/K/L từ thẻ, X/Z…) hỏi trên mọi trang chưa có khung (trang thẻ
    trước), trang nào trả hộp trước thì nhận. Ghi _fields_src[cột] = {file, page, bbox, 'hop': 'llm'} (+ 'tu_khung' khi trước không có nguồn);
    trang đã hỏi đánh dấu khung = [] + 'hop_llm': True (không tính RapidOCR lười nữa). anh_cua(file, trang, góc) → đường dẫn ảnh;
    `song_song` trang gửi cùng lúc (chờ mạng). → số trang đã hỏi."""
    from concurrent.futures import ThreadPoolExecutor
    trang = [(doc, pg) for doc in ho_so.get('documents', []) for pg in doc.get('pages', [])
             if not isinstance(pg.get('khung'), list)]
    if not trang:
        return 0
    rows = ho_so.get('rows', [])
    for r in rows:
        if not isinstance(r.get('_fields_src'), dict):
            r['_fields_src'] = {}
    # mục hỏi mỗi trang: khóa "<cột><số dòng>" → (cột, giá trị, dòng, có nguồn ở trang này?)
    hoi = {}
    for doc, pg in trang:
        k_trang = (doc['file'], pg['page'])
        muc = {}
        for i, r in enumerate(rows, 1):
            for c, v in r.items():
                if c.startswith('_') or c in cot_bo or v in ('', None):
                    continue
                s = r['_fields_src'].get(c)
                if isinstance(s, dict) and s.get('hop') == 'llm' and _hop_le(s.get('bbox')):
                    continue
                co_nguon = isinstance(s, dict) and s.get('file') and s.get('page') and not s.get('tu_khung')
                if co_nguon and (s['file'], s['page']) != k_trang:
                    continue
                if not co_nguon and c in KHONG_TIM_KHAC_TRANG:
                    continue
                muc[f'{c}{i}'] = (c, v, i - 1, bool(co_nguon))
        hoi[k_trang] = muc

    anh = {}                                      # ảnh dựng TUẦN TỰ ở luồng gọi: pypdfium2 không an toàn đa luồng (chạy thật 08/11: trang
    for doc, pg in trang:                         # dựng song song ném lỗi → bị coi là model lỗi); chỉ yêu cầu mạng mới chạy song song
        k_trang = (doc['file'], pg['page'])
        if hoi[k_trang]:
            try:
                anh[k_trang] = anh_cua(doc['file'], pg['page'], int(pg.get('rotation') or 0))
            except Exception:  # noqa: BLE001 — ảnh hỏng: trang không có hộp, ô giữ ước lượng
                anh[k_trang] = None

    def _mot(doc_pg):
        doc, pg = doc_pg
        k_trang = (doc['file'], pg['page'])
        muc = hoi[k_trang]
        if not muc:
            return k_trang, {}
        if anh.get(k_trang) is None:
            return k_trang, None
        try:
            return k_trang, hop_llm(anh[k_trang], {k: (c, v) for k, (c, v, _, _) in muc.items()}, transcribe, LOAI_ANH_LLM.get(doc.get('loai')))
        except Exception:  # noqa: BLE001 — model lỗi: trang không có hộp, ô giữ ước lượng
            return k_trang, None
    with ThreadPoolExecutor(max_workers=max(1, song_song)) as ex:
        kq = dict(ex.map(_mot, trang))
    # thẻ trước GCN cho ô chưa có nguồn; trang có nguồn luôn thắng
    thu_tu = sorted(trang, key=lambda dp: dp[0].get('loai') != 'GT')
    for doc, pg in thu_tu:
        k_trang = (doc['file'], pg['page'])
        hop = kq.get(k_trang)
        if hop is None:
            continue
        pg['khung'], pg['hop_llm'] = [], True
        for k, b in hop.items():
            c, _, i, co_nguon = hoi[k_trang][k]
            src = rows[i]['_fields_src']
            s = src.get(c)
            if co_nguon:
                s.update(bbox=b, hop='llm')
            elif not (isinstance(s, dict) and s.get('hop') == 'llm' and _hop_le(s.get('bbox'))):
                src[c] = {'file': doc['file'], 'page': pg['page'], 'bbox': b, 'conf': None, 'tu_khung': True, 'hop': 'llm'}
    return sum(1 for dp in trang if kq.get((dp[0]['file'], dp[1]['page'])) is not None)


def tinh_json_llm(json_path, transcribe=None, song_song=4):
    """Như tinh_json nhưng hỏi LLM (gan_khung_llm): ảnh trang dựng từ bản sao PDF cạnh JSON vào thư mục tạm, ghi lại qua .tmp.
    → số trang đã hỏi (0: đã đủ, không ghi)."""
    import json
    import os
    import tempfile
    p = Path(json_path)
    with open(p, encoding='utf-8') as f:
        hs = json.load(f)
    if not thieu_khung(hs):
        return 0
    with tempfile.TemporaryDirectory(prefix='gtdd_hop_') as tam:
        def anh_cua(f, tr, goc):
            out = Path(tam) / f'{Path(f).stem}_{tr}.png'
            anh_trang_pdf(p.parent / f, tr, goc).save(out)
            return out
        n = gan_khung_llm(hs, anh_cua, transcribe, song_song)
    if not n:
        return 0
    import config
    config.write_json(p, hs)
    return n
