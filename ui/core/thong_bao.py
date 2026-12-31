"""
Câu thông báo cho người vận hành từ lỗi (exception) và dòng lỗi trong log (người dùng yêu cầu 03/11/2026: thông báo trên giao diện
không lộ code). Bỏ tên lớp lỗi Python, dòng Traceback, [Errno …], lệnh `python -X utf8 scripts/…`, chữ Anh của thư viện;
lỗi không có câu tiếng Việt → một câu chung. Chi tiết kỹ thuật in ra stderr — cửa sổ đen của chay_giao_dien.bat, hoặc
khay.log khi chạy ở khay — kèm giờ, lỗi (exception) kèm traceback, để quản trị tra. Lỗi không lường trước của một yêu cầu còn
được máy chủ gắn mã lỗi và ghi vào loi_giao_dien.log (api/loi.py).
"""

import re
import sys
import traceback
from datetime import datetime
from pathlib import Path


GENERIC_ERROR_MESSAGE = 'lỗi chương trình — chụp màn hình gửi quản trị'
_PY_ERROR_RE = re.compile(r'^[A-Za-z_][\w.]*(?:Error|Exception|Exit)\b:?\s*')        # "RuntimeError: …" đầu câu
_TECHNICAL_RE = re.compile(r'Error|Exception|Errno|HTTP|host=|port=|[Rr]etries|timed out|Timeout|Traceback|https?://|\w\(')
_COMMAND_RE = re.compile(r'(?:chạy:?\s*)?`?python(?:\.exe)? -X utf8 scripts[\\/][\w./\\-]+\.py(?: --?[\w-]+(?: [^\s\-—;`][^\s—;`]*)?)*`?')
_ERRNO = re.compile(r'\[(?:Errno|WinError) -?\d+\]\s*')


def _has_vietnamese(text):
    return any(char.isalpha() and ord(char) > 127 for char in text)


# đường dẫn tuyệt đối trong nháy (lỗi Windows / Python: "…: 'C:\\…\\so.xlsx'") — không tính khi xét câu có tiếng Việt không, vì thư
# mục cài có dấu ("Bá Nin Land Documents") làm mọi lỗi hệ thống trông như câu tiếng Việt
_PATH_RE = re.compile(r"""(['"])(?:[A-Za-z]:[\\/]|\\\\|/)[^'"]*\1""")


def _strip_file_names(error):
    """Chữ của OSError trừ tên file / đường dẫn (e.filename, e.filename2): đường dẫn có dấu (thư mục "Bá Nin Land Documents") không
    được làm lỗi hệ thống tiếng Anh trông như câu tiếng Việt script tự ném."""
    text = str(error)
    for path in (getattr(error, 'filename', None), getattr(error, 'filename2', None)):
        if path is not None:
            text = text.replace(repr(path), '').replace(str(path), '')
    return text


def _log_detail(detail):
    """Chi tiết kỹ thuật ra stderr (cửa sổ đen của chay_giao_dien.bat / khay.log), không lên trang: giờ + repr; detail là lỗi đã ném
    (có dấu vết) thì kèm traceback đầy đủ."""
    print(f'[giao diện] {datetime.now():%Y-%m-%d %H:%M:%S} chi tiết lỗi: {detail!r}', file=sys.stderr)
    if isinstance(detail, BaseException) and detail.__traceback__ is not None:
        traceback.print_exception(detail, file=sys.stderr)


def _strip_technical_parens(text):
    """Bỏ cụm trong ngoặc toàn chữ Anh kỹ thuật ("(HTTPSConnectionPool(host=…): Max retries …)") — ngoặc lồng nhau tính đủ."""
    index = 0
    while (index := text.find('(', index)) >= 0:
        depth, end = 0, len(text) - 1
        for pos in range(index, len(text)):
            depth += {'(': 1, ')': -1}.get(text[pos], 0)
            if depth == 0:
                end = pos
                break
        inside = text[index + 1:end]
        if not _has_vietnamese(inside) and _TECHNICAL_RE.search(inside):
            head = text[:index].rstrip()
            text, index = head + text[end + 1:], len(head)
        else:
            index += 1
    return text


def message_from_text(message):
    """Câu lỗi (chuỗi) → câu hiện trên trang: bỏ ✗ đầu, lệnh dòng lệnh, [Errno …], ngoặc chữ Anh, tên lớp lỗi đầu câu;
    còn lại không có chữ tiếng Việt (chữ Anh của thư viện, tên cột / biến của KeyError…) → GENERIC_ERROR_MESSAGE."""
    original = str(message or '').strip()
    if not original:
        return ''
    text = original.removeprefix('✗').strip()
    text = _COMMAND_RE.sub('nhờ quản trị xử lý', text)
    text = _ERRNO.sub('', text)
    text = _strip_technical_parens(text)
    text = _PY_ERROR_RE.sub('', text, count=1).strip()
    if not _has_vietnamese(_PATH_RE.sub('', text)):                       # câu cho người dùng luôn có chữ có dấu; còn lại là chữ Anh / tên biến của code
        _log_detail(original)
        return GENERIC_ERROR_MESSAGE
    if text != original.removeprefix('✗').strip():
        _log_detail(original)
    return text


def message_from_error(error):
    """Lỗi (exception, hoặc chuỗi) → câu tiếng Việt cho st.error / st.warning: lỗi file Windows (đang mở, không thấy),
    KeyError (lấy câu bên trong, không có nháy), SystemExit '✗ …' của script; còn lại qua message_from_text."""
    if isinstance(error, str):
        return message_from_text(error)
    if isinstance(error, OSError):
        if _has_vietnamese(_strip_file_names(error)):           # OSError script tự ném kèm câu tiếng Việt (không tính tên file: thư mục cài có dấu)
            return message_from_text(str(error))
        _log_detail(error)
        name = Path(str(error.filename).replace('\\', '/')).name if getattr(error, 'filename', None) else ''
        if isinstance(error, PermissionError) or getattr(error, 'winerror', None) in (32, 33):
            return f'{name + ": " if name else ""}file đang mở ở chương trình khác, đóng file rồi làm lại'
        if isinstance(error, FileNotFoundError):
            return f'không thấy {name or "file"}'
        return f'lỗi đọc / ghi {name}' if name else 'lỗi đọc / ghi file hoặc mất kết nối mạng — thử lại'
    if isinstance(error, KeyError) and error.args:
        return message_from_text(str(error.args[0]))
    return message_from_text(str(error))


def message_from_log_line(line):
    """Dòng lỗi của log (tien_trinh.summarize_log) → câu hiện dưới khung lỗi của trang; dòng 'Traceback …' → None (bỏ)."""
    text = (line or '').strip()
    if not text or text.startswith('Traceback'):
        return None
    message = message_from_text(text)
    return '✗ ' + message if text.startswith('✗') else message
