"""Giải mã PDF người dùng / điện thoại gửi lên trong tiến trình con có hạn giờ và trần bộ nhớ (BM-11, 28/11/2026 — docs/bao-mat-luu-tru.md
mục 6).

pypdfium2 (thư viện C) mở PDF lạ ngay trong tiến trình API thì một PDF hỏng / cố ý (hàng nghìn trang, đối tượng lồng vòng, luồng nén
bung ra vài GB) treo luồng hay ăn hết RAM của cả máy chủ. Ở đây mỗi lần giải mã là một tiến trình `python -m trung_tam.giai_ma <việc>`
mới: PDF qua stdin; kết quả qua stdout — một dòng JSON rồi các khối byte (không pickle: tiến trình con đọc dữ liệu lạ, không để nó gửi
đối tượng Python về). Quá HAN_GIAY giây → giết tiến trình con, QuaHan (tuyến trả 422 MA_QUA_HAN). Trần bộ nhớ TRAN_BO_NHO: Linux (máy
chủ Oracle) resource.setrlimit(RLIMIT_AS) — bộ nhớ ảo; Windows (máy thử) job object giới hạn bộ nhớ cam kết của tiến trình — vượt thì
MemoryError → QuaNang (413 MA_QUA_NANG). Mỗi tiến trình API chạy tối đa CUNG_LUC tiến trình con cùng lúc (lượt khác chờ ≤ CHO_GIAY
giây, quá thì 503 qua_tai) — nhiều lượt tải PDF dồn một lúc không bật được N × TRAN_BO_NHO. Tiến trình con chết giữa chừng (thư viện C hỏng) → Hong. Câu lỗi là câu cố định cho người
dùng; chữ của thư viện chỉ vào nhật ký (stderr của tiến trình con chuyển tiếp ra stderr máy chủ khi lỗi).

Chỉ dùng cho tệp từ người dùng / điện thoại: CCCD dạng PDF ở Nhập đơn (trang_dau_pdf), GT.pdf điện thoại gửi khi mở đơn để sửa
(the_tu_gt_pdf), phiếu kê thửa đã ghi (anh_trang_phieu). Bước nội bộ đọc tệp kho (Bước 4 trên máy thợ, ảnh trang Rà soát) giữ như cũ.
Ảnh JPEG / PNG giữ giải mã trong tiến trình (đã có trần điểm ảnh trước khi giải mã — scripts/may_chu/anh.py, phieu_ke_thua.anh_trang).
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

GOC = Path(__file__).resolve().parent.parent
HAN_GIAY = 30
# Đo 28/11/2026 (Windows, bộ nhớ cam kết nhỏ nhất để giải mã xong): CCCD PDF A4 quét 300 dpi ≤ 150 MB, phiếu kê thửa 10 trang A4 ≤ 200 MB,
# 10 trang A3 ≤ 400 MB, 10 trang khổ cực lớn (cạnh dài chặn ở 2500 px — trường hợp nặng nhất còn hợp lệ) ≤ 500 MB → trần 1 GiB
TRAN_BO_NHO = 1024 ** 3
CUNG_LUC = 2                            # tiến trình con giải mã cùng lúc mỗi tiến trình API: CUNG_LUC × TRAN_BO_NHO là phần RAM tối đa
CHO_GIAY = 10                           # chờ chỗ trống quá lâu → 503 qua_tai (Retry-After)
_CHO = threading.BoundedSemaphore(CUNG_LUC)
MA_QUA_HAN, MA_QUA_NANG = 'giai_ma_qua_han', 'giai_ma_qua_nang'
CAU_QUA_HAN = ('Tệp mở quá lâu (quá {giay} giây) — tệp có thể hỏng hoặc quá nhiều trang; chụp lại thành ảnh JPG rồi chọn lại, hoặc '
               'tách bớt trang của PDF.')
CAU_QUA_NANG = 'Tệp quá nặng để mở (cần quá nhiều bộ nhớ) — chụp lại thành ảnh JPG, hoặc tách bớt trang của PDF rồi chọn lại.'
CAU_HONG = 'Không mở được tệp (tệp hỏng hoặc không đúng định dạng)'
# biến môi trường tiến trình con cần (Python, ngôn ngữ, cây dữ liệu GTDD_*) — không chuyển khóa / mật khẩu của máy chủ. Máy chủ Oracle chạy
# thẳng /opt/banin/venv/bin/python (banin-api.service: không VIRTUAL_ENV, không LD_LIBRARY_PATH — thư viện C của pypdfium2 / Pillow nằm
# trong gói), nên không cần chuyển hai biến đó. Thư mục tạm (TEMP / TMP / TMPDIR) là thư mục riêng mỗi lượt do _chay tạo và xóa.
_GIU_BIEN = {'PATH', 'SYSTEMROOT', 'WINDIR', 'COMSPEC', 'HOME', 'USERPROFILE', 'LOCALAPPDATA', 'APPDATA', 'LANG', 'LC_ALL', 'LC_CTYPE'}
# một luồng cho thư viện số (nếu có nạp): OpenBLAS / OpenMP dựng sẵn vùng nhớ mỗi luồng theo số lõi — dưới trần RLIMIT_AS dễ không nạp được
_MOT_LUONG = {'OPENBLAS_NUM_THREADS': '1', 'OMP_NUM_THREADS': '1'}


class QuaHan(ValueError):
    """Giải mã quá HAN_GIAY giây — tiến trình con đã bị giết."""


class QuaNang(ValueError):
    """Giải mã cần quá TRAN_BO_NHO bộ nhớ."""


class Hong(ValueError):
    """Tiến trình con dừng bất thường / trả lời hỏng."""


# ------------------------------------------------------------------------------------------------------------ phía máy chủ
def chay(viec, du_lieu, han=None, tran=None):
    """Chạy việc `viec` (khóa của VIEC) trên `du_lieu` trong tiến trình con → (các khối byte, meta). Lỗi của việc → ValueError cùng câu
    (LoiPhieu của phiếu kê thửa: dựng lại đúng lớp); quá hạn / quá trần / chết giữa chừng → QuaHan / QuaNang / Hong. han / tran bỏ
    trống: HAN_GIAY / TRAN_BO_NHO. Đã có CUNG_LUC tiến trình con đang chạy mà chờ quá CHO_GIAY giây → LoiApi 503 qua_tai (loi.qua_tai,
    kèm Retry-After) — nơi gọi không được nuốt lỗi này."""
    if not _CHO.acquire(timeout=CHO_GIAY):
        from trung_tam.loi import qua_tai
        raise qua_tai()
    try:
        return _chay(viec, du_lieu, han or HAN_GIAY, tran or TRAN_BO_NHO)
    finally:
        _CHO.release()


def _chay(viec, du_lieu, han, tran):
    """Một tiến trình con. Thư mục tạm của nó (TEMP / TMP / TMPDIR) do phía này tạo và xóa ở finally — tiến trình con bị giết / chết
    giữa chừng thì khối `with tempfile…` của nó không kịp dọn."""
    tam = tempfile.mkdtemp(prefix='banin_giai_ma_')
    try:
        moi_truong = {k: v for k, v in os.environ.items() if k.upper() in _GIU_BIEN or k.upper().startswith('GTDD_')}
        moi_truong.update(_MOT_LUONG, TEMP=tam, TMP=tam, TMPDIR=tam,
                          PYTHONPATH=os.pathsep.join(str(GOC / d) for d in ('ui', 'scripts')))
        p = subprocess.Popen([sys.executable, '-X', 'utf8', '-m', 'trung_tam.giai_ma', viec, str(tran)], cwd=GOC, env=moi_truong,
                             stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        try:
            ra, loi = p.communicate(du_lieu, timeout=han)
        except subprocess.TimeoutExpired:
            p.kill()
            p.communicate()
            raise QuaHan(CAU_QUA_HAN.format(giay=han)) from None
    finally:
        shutil.rmtree(tam, ignore_errors=True)
    dong, _, con = ra.partition(b'\n')
    try:
        dau = json.loads(dong)
    except ValueError:
        dau = None
    if p.returncode != 0 or not isinstance(dau, dict):
        print(f'[giải mã] {viec}: tiến trình con dừng, mã {p.returncode}: {loi[-2000:].decode("utf-8", "replace")}', file=sys.stderr)
        raise Hong(CAU_HONG)
    if not dau.get('ok'):
        if loi:
            print(f'[giải mã] {viec}: {loi[-2000:].decode("utf-8", "replace")}', file=sys.stderr)
        if dau.get('loai') == 'qua_nang':
            raise QuaNang(CAU_QUA_NANG)
        if dau.get('loai') == 'phieu':
            from core import phieu_ke_thua as PK
            raise PK.LoiPhieu(dau['cau'], dau['ma'], dau['trang_thai'])
        raise ValueError(dau.get('cau') or CAU_HONG)
    co = dau.get('co')
    if not isinstance(co, list) or not all(isinstance(n, int) and n >= 0 for n in co) or sum(co) != len(con):
        print(f'[giải mã] {viec}: trả lời lệch cỡ ({len(con)} byte)', file=sys.stderr)
        raise Hong(CAU_HONG)
    khoi, i = [], 0
    for n in co:
        khoi.append(con[i:i + n])
        i += n
    return khoi, dau.get('meta')


def trang_dau_pdf(pdf):
    """core/the_pdf.trang_dau_pdf trong tiến trình con → bytes PNG trang đầu."""
    return chay('trang_dau_pdf', pdf)[0][0]


def the_tu_gt_pdf(pdf):
    """core/the_pdf.the_tu_gt_pdf trong tiến trình con → [(bytes JPEG, la_the)]."""
    khoi, meta = chay('the_tu_gt_pdf', pdf)
    return list(zip(khoi, meta))


def anh_trang_phieu(du_lieu):
    """core/phieu_ke_thua.anh_trang: PDF giải mã trong tiến trình con (quá hạn / quá trần → LoiPhieu 422 / 413), ảnh giữ trong tiến
    trình (đã có trần điểm ảnh)."""
    from core import phieu_ke_thua as PK
    if du_lieu[:5] != b'%PDF-':
        return PK.anh_trang(du_lieu)
    from PIL import Image
    try:
        khoi, meta = chay('anh_trang_phieu', du_lieu)
    except QuaHan as e:
        raise PK.LoiPhieu(str(e), MA_QUA_HAN, 422) from None
    except QuaNang as e:
        raise PK.LoiPhieu(str(e), MA_QUA_NANG, 413) from None
    return [Image.frombytes('RGB', tuple(c), b) for b, c in zip(khoi, meta)]


# ------------------------------------------------------------------------------------------------------------ phía tiến trình con
def _trang_dau_pdf(b):
    from core import the_pdf
    return [the_pdf.trang_dau_pdf(b)], None


def _the_tu_gt_pdf(b):
    from core import the_pdf
    ra = the_pdf.the_tu_gt_pdf(b)
    return [x for x, _ in ra], [la for _, la in ra]


def _anh_trang_phieu(b):
    from core import phieu_ke_thua
    anh = phieu_ke_thua.anh_trang(b)
    return [a.tobytes() for a in anh], [list(a.size) for a in anh]


VIEC = {'trang_dau_pdf': _trang_dau_pdf, 'the_tu_gt_pdf': _the_tu_gt_pdf, 'anh_trang_phieu': _anh_trang_phieu}


def _tran_windows(tran):
    """Job object giới hạn bộ nhớ cam kết của chính tiến trình này (JOB_OBJECT_LIMIT_PROCESS_MEMORY)."""
    import ctypes
    from ctypes import wintypes

    class Basic(ctypes.Structure):
        _fields_ = [('PerProcessUserTimeLimit', ctypes.c_int64), ('PerJobUserTimeLimit', ctypes.c_int64), ('LimitFlags', wintypes.DWORD),
                    ('MinimumWorkingSetSize', ctypes.c_size_t), ('MaximumWorkingSetSize', ctypes.c_size_t),
                    ('ActiveProcessLimit', wintypes.DWORD), ('Affinity', ctypes.c_size_t), ('PriorityClass', wintypes.DWORD),
                    ('SchedulingClass', wintypes.DWORD)]

    class Mo_rong(ctypes.Structure):
        _fields_ = [('Basic', Basic), ('Io', ctypes.c_uint64 * 6), ('ProcessMemoryLimit', ctypes.c_size_t),
                    ('JobMemoryLimit', ctypes.c_size_t), ('PeakProcessMemoryUsed', ctypes.c_size_t), ('PeakJobMemoryUsed', ctypes.c_size_t)]

    k32 = ctypes.WinDLL('kernel32', use_last_error=True)
    k32.CreateJobObjectW.restype = wintypes.HANDLE
    k32.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
    k32.GetCurrentProcess.restype = wintypes.HANDLE
    k32.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    k32.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    job = k32.CreateJobObjectW(None, None)
    tt = Mo_rong()
    tt.Basic.LimitFlags = 0x100
    tt.ProcessMemoryLimit = tran
    if not (job and k32.SetInformationJobObject(job, 9, ctypes.byref(tt), ctypes.sizeof(tt))
            and k32.AssignProcessToJobObject(job, k32.GetCurrentProcess())):
        raise OSError(ctypes.get_last_error(), 'không đặt được trần bộ nhớ (job object)')


def _con(viec, tran):
    """Tiến trình con: đặt trần bộ nhớ, đọc stdin, chạy việc, ghi kết quả ra stdout gốc (mọi thứ khác ghi vào fd 1 — thư viện C in
    cảnh báo — chuyển sang stderr để không lẫn vào kết quả)."""
    ra = os.fdopen(os.dup(1), 'wb')
    os.dup2(2, 1)
    sys.stdout = sys.stderr
    if os.name == 'nt':
        _tran_windows(tran)
    else:
        import resource
        resource.setrlimit(resource.RLIMIT_AS, (tran, tran))
    du_lieu = sys.stdin.buffer.read()
    khoi = []
    try:
        khoi, meta = VIEC[viec](du_lieu)
        dau = {'ok': True, 'co': [len(b) for b in khoi], 'meta': meta}
    except Exception as e:  # noqa: BLE001 — câu của lỗi gửi về máy chủ (nơi gọi đổi thành câu cho người dùng)
        import traceback
        traceback.print_exc()
        khoi, dau = [], {'ok': False, 'loai': 'loi', 'cau': str(e)[:1000]}
        x = e
        while x is not None and not isinstance(x, MemoryError):     # MemoryError bị thư viện bọc thành lỗi khác (except Exception)
            x = x.__cause__ or x.__context__
        if x is not None:
            dau = {'ok': False, 'loai': 'qua_nang'}
        elif type(e).__name__ == 'LoiPhieu':
            dau.update(loai='phieu', ma=e.ma, trang_thai=e.trang_thai)
    ra.write(json.dumps(dau, ensure_ascii=False).encode('utf-8') + b'\n')
    for b in khoi:
        ra.write(b)
    ra.close()


if __name__ == '__main__':
    _con(sys.argv[1], int(sys.argv[2]))
