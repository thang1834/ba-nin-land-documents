"""core/thong_bao: câu lỗi trên giao diện không lộ code (người dùng yêu cầu 03/11/2026) — không tên lớp lỗi Python, Traceback,
[Errno …], lệnh `python -X utf8 scripts/…`, chữ Anh thô của thư viện."""

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'ui'))

from core import thong_bao as TB  # noqa: E402

LO_CODE = re.compile(r'python|scripts[\\/]|\.py\b|Traceback|Errno|WinError|\w+Error\b|HTTPS?Connection|Max retries')


def test_mat_ket_noi_bo_chu_anh_trong_ngoac(capsys):
    goc = ("Máy chủ không phản hồi sau 5 lần thử (HTTPSConnectionPool(host='a.example', port=443): Max retries exceeded "
           "with url: /x (Caused by NewConnectionError('Failed to establish a new connection')))")
    assert TB.message_from_error(RuntimeError(goc)) == 'Máy chủ không phản hồi sau 5 lần thử'
    assert 'HTTPSConnectionPool' in capsys.readouterr().err            # chi tiết ra cửa sổ đen, không lên trang


def test_loi_file_windows():
    e = PermissionError(13, 'Permission denied', r'C:\data\cam_ly\ra_soat.xlsx')
    c = TB.message_from_error(e)
    assert c.startswith('ra_soat.xlsx: file đang mở') and not LO_CODE.search(c) and 'Permission' not in c
    assert TB.message_from_error(FileNotFoundError(2, 'No such file or directory', r'C:\x\so.xlsx')) == 'không thấy so.xlsx'
    assert TB.message_from_error(OSError('Không ghi được bảng: ổ đầy')) == 'Không ghi được bảng: ổ đầy'      # câu tiếng Việt giữ nguyên


def test_message_from_error_duong_dan_co_dau_khong_lo_ra():
    """Thư mục cài có dấu ("Bá …"): lỗi hệ thống tiếng Anh kèm đường dẫn không được coi là câu tiếng Việt → không lộ đường dẫn."""
    goc = r'C:\Users\x\Bá Nin Land Documents\data'
    c = TB.message_from_error(PermissionError(13, 'Permission denied', goc + r'\templates\word\mau.docx'))
    assert c == 'mau.docx: file đang mở ở chương trình khác, đóng file rồi làm lại'
    assert TB.message_from_error(FileNotFoundError(2, 'No such file or directory', goc + r'\so.xlsx')) == 'không thấy so.xlsx'
    c = TB.message_from_error(OSError(22, 'Invalid argument', goc + r'\a.xlsx', None, goc + r'\b.xlsx'))
    assert c == 'lỗi đọc / ghi a.xlsx' and 'Documents' not in c
    assert TB.message_from_error(OSError(f'Không ghi được {goc}\\so.xlsx')) == f'Không ghi được {goc}\\so.xlsx'   # câu script tự ném vẫn giữ


def test_message_from_text_duong_dan_co_dau_khong_tinh_la_tieng_viet():
    """Chuỗi lỗi hệ thống tiếng Anh kèm đường dẫn có dấu trong nháy → câu chung (không lộ đường dẫn); câu tiếng Việt vẫn giữ."""
    for s in (r"Permission denied: 'C:\Users\x\Bá Nin Land Documents\so.xlsx'",
              r'[WinError 32] The process cannot access the file: "C:\Bá\a.xlsx"',
              r"Access is denied: '\\may\Bá\x'"):
        assert TB.message_from_text(s) == TB.GENERIC_ERROR_MESSAGE
    assert TB.message_from_text(r"Không mở được 'C:\Bá\so.xlsx'") == r"Không mở được 'C:\Bá\so.xlsx'"
    assert TB.message_from_text("Không thấy cột 'Họ tên'") == "Không thấy cột 'Họ tên'"


def test_loi_python_khong_co_cau_viet_thanh_cau_chung():
    assert TB.message_from_error(KeyError('_trang_thai')) == TB.GENERIC_ERROR_MESSAGE
    assert TB.message_from_error(TypeError("unsupported operand type(s) for +: 'int' and 'str'")) == TB.GENERIC_ERROR_MESSAGE
    assert TB.message_from_error(ValueError('invalid literal for int() with base 10')) == TB.GENERIC_ERROR_MESSAGE
    assert TB.message_from_error(ValueError('Tên địa bàn chỉ gồm chữ, số, dấu cách')) == 'Tên địa bàn chỉ gồm chữ, số, dấu cách'
    assert TB.message_from_error(KeyError('Không có cột "Mã hồ sơ" trong bảng')) == 'Không có cột "Mã hồ sơ" trong bảng'   # không nháy repr
    assert TB.message_from_error(SystemExit('✗ Bảng rà soát thiếu sheet RA_SOAT')) == 'Bảng rà soát thiếu sheet RA_SOAT'


def test_message_from_log_line():
    assert TB.message_from_log_line('Traceback (most recent call last):') is None
    assert TB.message_from_log_line('RuntimeError: hỏng hẳn') == 'hỏng hẳn'
    assert TB.message_from_log_line('ZeroDivisionError: division by zero') == TB.GENERIC_ERROR_MESSAGE
    assert TB.message_from_log_line('✗ Thiếu file mẫu — chạy python -X utf8 scripts/kiem_tra.py') == '✗ Thiếu file mẫu — nhờ quản trị xử lý'
    assert TB.message_from_log_line('✗ [3/9] HS12: lỗi khi OCR') == '✗ [3/9] HS12: lỗi khi OCR'


def test_chi_tiet_co_gio_va_traceback(capsys):
    """Chi tiết ra stderr (cửa sổ đen / khay.log) kèm giờ; lỗi đã ném kèm traceback đầy đủ — trước đây chỉ có repr."""
    import re

    def doc_file():
        raise OSError(5, 'Input/output error')

    try:
        doc_file()
    except OSError as e:
        assert TB.message_from_error(e) == 'lỗi đọc / ghi file hoặc mất kết nối mạng — thử lại'
    err = capsys.readouterr().err
    assert re.search(r'^\[giao diện\] \d{4}-\d\d-\d\d \d\d:\d\d:\d\d chi tiết lỗi: OSError\(', err, re.M)
    assert 'Traceback (most recent call last)' in err and 'in doc_file' in err
    TB.message_from_text('KeyError: _trang_thai')                        # chuỗi (dòng log): một dòng có giờ, không traceback
    err = capsys.readouterr().err
    assert re.search(r'\d\d:\d\d:\d\d chi tiết lỗi: ', err) and 'Traceback' not in err
    assert TB.GENERIC_ERROR_MESSAGE == 'lỗi chương trình — chụp màn hình gửi quản trị'
