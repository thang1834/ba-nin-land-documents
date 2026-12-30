"""Giải mã PDF người dùng / điện thoại gửi lên trong tiến trình con có hạn giờ và trần bộ nhớ (BM-11, 28/11/2026 — docs/bao-mat-luu-tru.md
mục 6).

pypdfium2 (thư viện C) mở PDF lạ ngay trong tiến trình API thì một PDF hỏng / cố ý (hàng nghìn trang, đối tượng lồng vòng, luồng nén
bung ra vài GB) treo luồng hay ăn hết RAM của cả máy chủ. Ở đây mỗi lần giải mã là một tiến trình `python -m trung_tam.giai_ma <việc>`
mới: PDF qua stdin; kết quả qua stdout — một dòng JSON rồi các khối byte (không pickle: tiến trình con đọc dữ liệu lạ, không để nó gửi
đối tượng Python về). Quá TIMEOUT_SECONDS giây → giết tiến trình con, QuaHan (tuyến trả 422 TIMEOUT_CODE). Trần bộ nhớ MEMORY_LIMIT_BYTES: Linux (máy
chủ Oracle) resource.setrlimit(RLIMIT_AS) — bộ nhớ ảo; Windows (máy thử) job object giới hạn bộ nhớ cam kết của tiến trình — vượt thì
MemoryError → QuaNang (413 MEMORY_CODE). Mỗi tiến trình API chạy tối đa MAX_CONCURRENT tiến trình con cùng lúc (lượt khác chờ ≤ WAIT_SECONDS
giây, quá thì 503 qua_tai) — nhiều lượt tải PDF dồn một lúc không bật được N × MEMORY_LIMIT_BYTES. Tiến trình con chết giữa chừng (thư viện C hỏng) → Hong. Câu lỗi là câu cố định cho người
dùng; chữ của thư viện chỉ vào nhật ký (stderr của tiến trình con chuyển tiếp ra stderr máy chủ khi lỗi).

Chỉ dùng cho tệp từ người dùng / điện thoại: CCCD dạng PDF ở Nhập đơn (first_page_png), GT.pdf điện thoại gửi khi mở đơn để sửa
(card_images_from_gt_pdf), phiếu kê thửa đã ghi (anh_trang_phieu). Bước nội bộ đọc tệp kho (Bước 4 trên máy thợ, ảnh trang Rà soát) giữ như cũ.
Ảnh JPEG / PNG giữ giải mã trong tiến trình (đã có trần điểm ảnh trước khi giải mã — scripts/may_chu/anh.py, phieu_ke_thua.page_images).
Đo 28/11/2026 trên máy Windows đang tải nặng (PDF giả một trang A4): CCCD PDF 0,16 → 0,81 giây, GT.pdf 0,03 → 0,50 giây, phiếu kê thửa
0,03 → 0,58 giây — thêm ~0,5 giây nạp Python + thư viện mỗi lần (vì vậy hai hàm thẻ nằm ở core/the_pdf nhẹ, không nạp mẫu đơn)."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TIMEOUT_SECONDS = 30
# Đo 28/11/2026 (Windows, bộ nhớ cam kết nhỏ nhất để giải mã xong): CCCD PDF A4 quét 300 dpi ≤ 150 MB, phiếu kê thửa 10 trang A4 ≤ 200 MB,
# 10 trang A3 ≤ 400 MB, 10 trang khổ cực lớn (cạnh dài chặn ở 2500 px — trường hợp nặng nhất còn hợp lệ) ≤ 500 MB → trần 1 GiB
MEMORY_LIMIT_BYTES = 1024 ** 3
MAX_CONCURRENT = 2                            # tiến trình con giải mã cùng lúc mỗi tiến trình API: MAX_CONCURRENT × MEMORY_LIMIT_BYTES là phần RAM tối đa
WAIT_SECONDS = 10                           # chờ chỗ trống quá lâu → 503 qua_tai (Retry-After)
_SLOTS = threading.BoundedSemaphore(MAX_CONCURRENT)
TIMEOUT_CODE, MEMORY_CODE = 'giai_ma_qua_han', 'giai_ma_qua_nang'
TIMEOUT_MESSAGE = ('Tệp mở quá lâu (quá {seconds} giây) — tệp có thể hỏng hoặc quá nhiều trang; chụp lại thành ảnh JPG rồi chọn lại, hoặc '
               'tách bớt trang của PDF.')
MEMORY_MESSAGE = 'Tệp quá nặng để mở (cần quá nhiều bộ nhớ) — chụp lại thành ảnh JPG, hoặc tách bớt trang của PDF rồi chọn lại.'
BROKEN_MESSAGE = 'Không mở được tệp (tệp hỏng hoặc không đúng định dạng)'
# biến môi trường tiến trình con cần (Python, ngôn ngữ, cây dữ liệu GTDD_*) — không chuyển khóa / mật khẩu của máy chủ. Máy chủ Oracle chạy
# thẳng /opt/banin/venv/bin/python (banin-api.service: không VIRTUAL_ENV, không LD_LIBRARY_PATH — thư viện C của pypdfium2 / Pillow nằm
# trong gói), nên không cần chuyển hai biến đó. Thư mục tạm (TEMP / TMP / TMPDIR) là thư mục riêng mỗi lượt do _run_child tạo và xóa.
_KEPT_ENV_VARS = {'PATH', 'SYSTEMROOT', 'WINDIR', 'COMSPEC', 'HOME', 'USERPROFILE', 'LOCALAPPDATA', 'APPDATA', 'LANG', 'LC_ALL', 'LC_CTYPE'}
# một luồng cho thư viện số (nếu có nạp): OpenBLAS / OpenMP dựng sẵn vùng nhớ mỗi luồng theo số lõi — dưới trần RLIMIT_AS dễ không nạp được
_SINGLE_THREAD_ENV = {'OPENBLAS_NUM_THREADS': '1', 'OMP_NUM_THREADS': '1'}


class Overdue(ValueError):
    """Giải mã quá TIMEOUT_SECONDS giây — tiến trình con đã bị giết."""


class TooHeavy(ValueError):
    """Giải mã cần quá MEMORY_LIMIT_BYTES bộ nhớ."""


class Broken(ValueError):
    """Tiến trình con dừng bất thường / trả lời hỏng."""


# ------------------------------------------------------------------------------------------------------------ phía máy chủ
def run(job, data, timeout=None, memory_limit=None):
    """Chạy việc `job` (khóa của JOBS) trên `data` trong tiến trình con → (các khối byte, meta). Lỗi của việc → ValueError cùng câu
    (LoiPhieu của phiếu kê thửa: dựng lại đúng lớp); quá hạn / quá trần / chết giữa chừng → QuaHan / QuaNang / Hong. timeout / memory_limit bỏ
    trống: TIMEOUT_SECONDS / MEMORY_LIMIT_BYTES. Đã có MAX_CONCURRENT tiến trình con đang chạy mà chờ quá WAIT_SECONDS giây → ApiError 503 qua_tai (loi.overloaded,
    kèm Retry-After) — nơi gọi không được nuốt lỗi này."""
    if not _SLOTS.acquire(timeout=WAIT_SECONDS):
        from trung_tam.loi import overloaded
        raise overloaded()
    try:
        return _run_child(job, data, timeout or TIMEOUT_SECONDS, memory_limit or MEMORY_LIMIT_BYTES)
    finally:
        _SLOTS.release()


def _run_child(job, data, timeout, memory_limit):
    """Một tiến trình con. Thư mục tạm của nó (TEMP / TMP / TMPDIR) do phía này tạo và xóa ở finally — tiến trình con bị giết / chết
    giữa chừng thì khối `with tempfile…` của nó không kịp dọn."""
    temp_dir = tempfile.mkdtemp(prefix='banin_giai_ma_')
    try:
        env = {k: v for k, v in os.environ.items() if k.upper() in _KEPT_ENV_VARS or k.upper().startswith('GTDD_')}
        env.update(_SINGLE_THREAD_ENV, TEMP=temp_dir, TMP=temp_dir, TMPDIR=temp_dir,
                          PYTHONPATH=os.pathsep.join(str(ROOT / d) for d in ('ui', 'scripts')))
        process = subprocess.Popen([sys.executable, '-X', 'utf8', '-m', 'trung_tam.giai_ma', job, str(memory_limit)], cwd=ROOT, env=env,
                             stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        try:
            output, stderr_data = process.communicate(data, timeout=timeout)
        except subprocess.TimeoutExpired:
            process.kill()
            process.communicate()
            raise Overdue(TIMEOUT_MESSAGE.format(seconds=timeout)) from None
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)
    line, _, rest = output.partition(b'\n')
    try:
        header = json.loads(line)
    except ValueError:
        header = None
    if process.returncode != 0 or not isinstance(header, dict):
        print(f'[giải mã] {job}: tiến trình con dừng, mã {process.returncode}: {stderr_data[-2000:].decode("utf-8", "replace")}', file=sys.stderr)
        raise Broken(BROKEN_MESSAGE)
    if not header.get('ok'):
        if stderr_data:
            print(f'[giải mã] {job}: {stderr_data[-2000:].decode("utf-8", "replace")}', file=sys.stderr)
        if header.get('loai') == 'qua_nang':
            raise TooHeavy(MEMORY_MESSAGE)
        if header.get('loai') == 'phieu':
            from core import phieu_ke_thua as PK
            raise PK.ParcelSheetError(header['cau'], header['ma'], header['trang_thai'])
        raise ValueError(header.get('cau') or BROKEN_MESSAGE)
    sizes = header.get('co')
    if not isinstance(sizes, list) or not all(isinstance(n, int) and n >= 0 for n in sizes) or sum(sizes) != len(rest):
        print(f'[giải mã] {job}: trả lời lệch cỡ ({len(rest)} byte)', file=sys.stderr)
        raise Broken(BROKEN_MESSAGE)
    blocks, i = [], 0
    for n in sizes:
        blocks.append(rest[i:i + n])
        i += n
    return blocks, header.get('meta')


def first_page_png(pdf):
    """core/the_pdf.first_page_png trong tiến trình con → bytes PNG trang đầu."""
    return run('first_page_png', pdf)[0][0]


def card_images_from_gt_pdf(pdf):
    """core/the_pdf.card_images_from_gt_pdf trong tiến trình con → [(bytes JPEG, la_the)]."""
    blocks, meta = run('card_images_from_gt_pdf', pdf)
    return list(zip(blocks, meta))


def form_page_image(data):
    """core/phieu_ke_thua.page_images: PDF giải mã trong tiến trình con (quá hạn / quá trần → ParcelSheetError 422 / 413), ảnh giữ trong tiến
    trình (đã có trần điểm ảnh)."""
    from core import phieu_ke_thua as PK
    if data[:5] != b'%PDF-':
        return PK.page_images(data)
    from PIL import Image
    try:
        blocks, meta = run('anh_trang_phieu', data)
    except Overdue as e:
        raise PK.ParcelSheetError(str(e), TIMEOUT_CODE, 422) from None
    except TooHeavy as e:
        raise PK.ParcelSheetError(str(e), MEMORY_CODE, 413) from None
    return [Image.frombytes('RGB', tuple(c), b) for b, c in zip(blocks, meta)]


# ------------------------------------------------------------------------------------------------------------ phía tiến trình con
def _first_page_pdf(b):
    from core import the_pdf
    return [the_pdf.first_page_png(b)], None


def _card_from_gt_pdf(b):
    from core import the_pdf
    result = the_pdf.card_images_from_gt_pdf(b)
    return [x for x, _ in result], [is_ for _, is_ in result]


def _form_page_images(b):
    from core import phieu_ke_thua
    images = phieu_ke_thua.page_images(b)
    return [a.tobytes() for a in images], [list(a.size) for a in images]


JOBS = {'first_page_png': _first_page_pdf, 'card_images_from_gt_pdf': _card_from_gt_pdf, 'anh_trang_phieu': _form_page_images}


def _windows_memory_limit(memory_limit):
    """Job object giới hạn bộ nhớ cam kết của chính tiến trình này (JOB_OBJECT_LIMIT_PROCESS_MEMORY)."""
    import ctypes
    from ctypes import wintypes

    class Basic(ctypes.Structure):
        _fields_ = [('PerProcessUserTimeLimit', ctypes.c_int64), ('PerJobUserTimeLimit', ctypes.c_int64), ('LimitFlags', wintypes.DWORD),
                    ('MinimumWorkingSetSize', ctypes.c_size_t), ('MaximumWorkingSetSize', ctypes.c_size_t),
                    ('ActiveProcessLimit', wintypes.DWORD), ('Affinity', ctypes.c_size_t), ('PriorityClass', wintypes.DWORD),
                    ('SchedulingClass', wintypes.DWORD)]

    class Extended(ctypes.Structure):
        _fields_ = [('Basic', Basic), ('Io', ctypes.c_uint64 * 6), ('ProcessMemoryLimit', ctypes.c_size_t),
                    ('JobMemoryLimit', ctypes.c_size_t), ('PeakProcessMemoryUsed', ctypes.c_size_t), ('PeakJobMemoryUsed', ctypes.c_size_t)]

    kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel32.CreateJobObjectW.restype = wintypes.HANDLE
    kernel32.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
    kernel32.GetCurrentProcess.restype = wintypes.HANDLE
    kernel32.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    kernel32.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    job_handle = kernel32.CreateJobObjectW(None, None)
    info = Extended()
    info.Basic.LimitFlags = 0x100
    info.ProcessMemoryLimit = memory_limit
    if not (job_handle and kernel32.SetInformationJobObject(job_handle, 9, ctypes.byref(info), ctypes.sizeof(info))
            and kernel32.AssignProcessToJobObject(job_handle, kernel32.GetCurrentProcess())):
        raise OSError(ctypes.get_last_error(), 'không đặt được trần bộ nhớ (job object)')


def _child_main(job, memory_limit):
    """Tiến trình con: đặt trần bộ nhớ, đọc stdin, chạy việc, ghi kết quả ra stdout gốc (mọi thứ khác ghi vào fd 1 — thư viện C in
    cảnh báo — chuyển sang stderr để không lẫn vào kết quả)."""
    result_stream = os.fdopen(os.dup(1), 'wb')
    os.dup2(2, 1)
    sys.stdout = sys.stderr
    if os.name == 'nt':
        _windows_memory_limit(memory_limit)
    else:
        import resource
        resource.setrlimit(resource.RLIMIT_AS, (memory_limit, memory_limit))
    data = sys.stdin.buffer.read()
    blocks = []
    try:
        blocks, meta = JOBS[job](data)
        header = {'ok': True, 'co': [len(b) for b in blocks], 'meta': meta}
    except Exception as e:  # noqa: BLE001 — câu của lỗi gửi về máy chủ (nơi gọi đổi thành câu cho người dùng)
        import traceback
        traceback.print_exc()
        blocks, header = [], {'ok': False, 'loai': 'loi', 'cau': str(e)[:1000]}
        cause = e
        while cause is not None and not isinstance(cause, MemoryError):     # MemoryError bị thư viện bọc thành lỗi khác (except Exception)
            cause = cause.__cause__ or cause.__context__
        if cause is not None:
            header = {'ok': False, 'loai': 'qua_nang'}
        elif type(e).__name__ == 'ParcelSheetError':
            header.update(loai='phieu', ma=e.code, trang_thai=e.status)
    result_stream.write(json.dumps(header, ensure_ascii=False).encode('utf-8') + b'\n')
    for b in blocks:
        result_stream.write(b)
    result_stream.close()


if __name__ == '__main__':
    _child_main(sys.argv[1], int(sys.argv[2]))
