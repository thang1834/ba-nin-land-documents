"""
Câu thông báo cho người vận hành từ lỗi (exception) và dòng lỗi trong log (người dùng yêu cầu 03/11/2026: thông báo trên giao diện
không lộ code). Bỏ tên lớp lỗi Python, dòng Traceback, [Errno …], lệnh `python -X utf8 scripts/…`, chữ Anh của thư viện (requests,
Drive HTTP); lỗi không có câu tiếng Việt → một câu chung. Chi tiết kỹ thuật in ra stderr — cửa sổ đen của chay_giao_dien.bat, hoặc
khay.log khi chạy ở khay — kèm giờ, lỗi (exception) kèm traceback, để quản trị tra. Lỗi không lường trước của một yêu cầu còn
được máy chủ gắn mã lỗi và ghi vào loi_giao_dien.log (api/loi.py).
"""

import re
import sys
import traceback
from datetime import datetime
from pathlib import Path

from core import paths  # noqa: F401  (đưa scripts/ vào sys.path cho kho.loi)

LOI_CHUNG = ('lỗi chương trình — chụp màn hình gửi quản trị (chi tiết ở cửa sổ đen của chay_giao_dien.bat; chạy ở khay: chuột phải '
             'biểu tượng → Mở nhật ký)')
_LOI_PY = re.compile(r'^[A-Za-z_][\w.]*(?:Error|Exception|Exit)\b:?\s*')        # "RuntimeError: …" đầu câu
_KY_THUAT = re.compile(r'Error|Exception|Errno|HTTP|host=|port=|[Rr]etries|timed out|Timeout|Traceback|https?://|\w\(')
_DANG_NHAP = re.compile(r'(?:chạy|đăng nhập lại):?\s*`?python(?:\.exe)? -X utf8 scripts[\\/]kho_dang_nhap\.py( --kho)?`?')
_LENH = re.compile(r'(?:chạy:?\s*)?`?python(?:\.exe)? -X utf8 scripts[\\/][\w./\\-]+\.py(?: --?[\w-]+(?: [^\s\-—;`][^\s—;`]*)?)*`?')
_HTTP = re.compile(r'Drive HTTP (\d+)[^—;]*')
_ERRNO = re.compile(r'\[(?:Errno|WinError) -?\d+\]\s*')


def _co_tieng_viet(s):
    return any(c.isalpha() and ord(c) > 127 for c in s)


# đường dẫn tuyệt đối trong nháy (lỗi Windows / Python: "…: 'C:\\…\\so.xlsx'") — không tính khi xét câu có tiếng Việt không, vì thư
# mục cài có dấu ("Bá Nin Land Documents") làm mọi lỗi hệ thống trông như câu tiếng Việt
_DUONG_DAN = re.compile(r"""(['"])(?:[A-Za-z]:[\\/]|\\\\|/)[^'"]*\1""")


def _bo_ten_file(e):
    """Chữ của OSError trừ tên file / đường dẫn (e.filename, e.filename2): đường dẫn có dấu (thư mục "Bá Nin Land Documents") không
    được làm lỗi hệ thống tiếng Anh trông như câu tiếng Việt script tự ném."""
    s = str(e)
    for f in (getattr(e, 'filename', None), getattr(e, 'filename2', None)):
        if f is not None:
            s = s.replace(repr(f), '').replace(str(f), '')
    return s


def _ghi(x):
    """Chi tiết kỹ thuật ra stderr (cửa sổ đen của chay_giao_dien.bat / khay.log), không lên trang: giờ + repr; x là lỗi đã ném
    (có dấu vết) thì kèm traceback đầy đủ."""
    print(f'[giao diện] {datetime.now():%Y-%m-%d %H:%M:%S} chi tiết lỗi: {x!r}', file=sys.stderr)
    if isinstance(x, BaseException) and x.__traceback__ is not None:
        traceback.print_exception(x, file=sys.stderr)


def _bo_ngoac_ky_thuat(s):
    """Bỏ cụm trong ngoặc toàn chữ Anh kỹ thuật ("(HTTPSConnectionPool(host=…): Max retries …)") — ngoặc lồng nhau tính đủ."""
    i = 0
    while (i := s.find('(', i)) >= 0:
        sau, j = 0, len(s) - 1
        for k in range(i, len(s)):
            sau += {'(': 1, ')': -1}.get(s[k], 0)
            if sau == 0:
                j = k
                break
        trong = s[i + 1:j]
        if not _co_tieng_viet(trong) and _KY_THUAT.search(trong):
            dau = s[:i].rstrip()
            s, i = dau + s[j + 1:], len(dau)
        else:
            i += 1
    return s


def cau_chuoi(s):
    """Câu lỗi (chuỗi) → câu hiện trên trang: bỏ ✗ đầu, lệnh dòng lệnh, [Errno …], mã HTTP thô, ngoặc chữ Anh, tên lớp lỗi đầu câu;
    còn lại không có chữ tiếng Việt (chữ Anh của thư viện, tên cột / biến của KeyError…) → LOI_CHUNG."""
    goc = str(s or '').strip()
    if not goc:
        return ''
    s = goc.removeprefix('✗').strip()
    s = _DANG_NHAP.sub(lambda m: 'nhờ quản trị đăng nhập lại tài khoản kho' if m[1] else 'bấm "Đăng nhập lại" ở thanh bên', s)
    s = _LENH.sub('nhờ quản trị xử lý', s)
    s = _HTTP.sub(lambda m: f'Google Drive báo lỗi (mã {m[1]}) ', s)
    s = _ERRNO.sub('', s)
    s = _bo_ngoac_ky_thuat(s)
    s = _LOI_PY.sub('', s, count=1).strip()
    if not _co_tieng_viet(_DUONG_DAN.sub('', s)):                       # câu cho người dùng luôn có chữ có dấu; còn lại là chữ Anh / tên biến của code
        _ghi(goc)
        return LOI_CHUNG
    if s != goc.removeprefix('✗').strip():
        _ghi(goc)
    return s


def cau_loi(e):
    """Lỗi (exception, hoặc chuỗi) → câu tiếng Việt cho st.error / st.warning: lỗi kho HTTP, lỗi file Windows (đang mở, không thấy),
    KeyError (lấy câu bên trong, không có nháy), SystemExit '✗ …' của script; còn lại qua cau_chuoi."""
    if isinstance(e, str):
        return cau_chuoi(e)
    from kho.loi import KhoLoiHttp
    if isinstance(e, KhoLoiHttp):
        _ghi(e)
        if e.status == 404:
            return 'không thấy file / thư mục trên kho (đã vào thùng rác hoặc chưa được chia sẻ)'
        return f'Google Drive báo lỗi (mã {e.status}) — thử lại sau ít phút; lặp lại thì báo quản trị'
    if isinstance(e, OSError):
        if _co_tieng_viet(_bo_ten_file(e)):           # OSError script tự ném kèm câu tiếng Việt (không tính tên file: thư mục cài có dấu)
            return cau_chuoi(str(e))
        _ghi(e)
        ten = Path(str(e.filename)).name if getattr(e, 'filename', None) else ''
        if isinstance(e, PermissionError) or getattr(e, 'winerror', None) in (32, 33):
            return f'{ten + ": " if ten else ""}file đang mở ở chương trình khác (Excel?) hoặc máy không cho ghi — đóng file rồi làm lại'
        if isinstance(e, FileNotFoundError):
            return f'không thấy {ten or "file"}'
        return f'lỗi đọc / ghi {ten}' if ten else 'lỗi đọc / ghi file hoặc mất kết nối mạng — thử lại'
    if isinstance(e, KeyError) and e.args:
        return cau_chuoi(str(e.args[0]))
    return cau_chuoi(str(e))


def dong_log(ln):
    """Dòng lỗi của log (tien_trinh.tom_tat_log) → câu hiện dưới khung lỗi của trang; dòng 'Traceback …' → None (bỏ)."""
    s = (ln or '').strip()
    if not s or s.startswith('Traceback'):
        return None
    c = cau_chuoi(s)
    return '✗ ' + c if s.startswith('✗') else c
