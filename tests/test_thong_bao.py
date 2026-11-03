"""core/thong_bao: câu lỗi trên giao diện không lộ code (người dùng yêu cầu 03/11/2026) — không tên lớp lỗi Python, Traceback,
[Errno …], lệnh `python -X utf8 scripts/…`, chữ Anh thô của thư viện."""

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'ui'))

from core import thong_bao as TB  # noqa: E402
from kho.loi import KhoChuaDangNhap, KhoLoiHttp, KhoMatKetNoi  # noqa: E402

LO_CODE = re.compile(r'python|scripts[\\/]|\.py\b|Traceback|Errno|WinError|\w+Error\b|HTTPS?Connection|Max retries')


def test_lenh_dang_nhap_thanh_cach_bam():
    c = TB.cau_loi(KhoChuaDangNhap('Google từ chối token (401) — đăng nhập lại: python -X utf8 scripts/kho_dang_nhap.py'))
    assert c == 'Google từ chối token (401) — bấm "Đăng nhập lại" ở thanh bên'
    c = TB.cau_loi(KhoChuaDangNhap('Chưa đăng nhập kho — chạy: python -X utf8 scripts/kho_dang_nhap.py --kho'))
    assert c == 'Chưa đăng nhập kho — nhờ quản trị đăng nhập lại tài khoản kho' and not LO_CODE.search(c)


def test_mat_ket_noi_bo_chu_anh_trong_ngoac(capsys):
    goc = ("Drive không phản hồi sau 5 lần thử (HTTPSConnectionPool(host='www.googleapis.com', port=443): Max retries exceeded "
           "with url: /drive/v3/files (Caused by NewConnectionError('Failed to establish a new connection')))")
    assert TB.cau_loi(KhoMatKetNoi(goc)) == 'Drive không phản hồi sau 5 lần thử'
    assert 'HTTPSConnectionPool' in capsys.readouterr().err            # chi tiết ra cửa sổ đen, không lên trang


def test_loi_http_drive():
    c = TB.cau_loi(KhoLoiHttp(500, 'Internal Server Error', '{"error": {"code": 500, "message": "Backend Error"}}'))
    assert c.startswith('Google Drive báo lỗi (mã 500)') and not LO_CODE.search(c)
    assert TB.cau_loi(KhoLoiHttp(404, 'Not Found', '')).startswith('không thấy file / thư mục trên kho')


def test_loi_file_windows():
    e = PermissionError(13, 'Permission denied', r'C:\data\cam_ly\ra_soat.xlsx')
    c = TB.cau_loi(e)
    assert c.startswith('ra_soat.xlsx: file đang mở') and not LO_CODE.search(c) and 'Permission' not in c
    assert TB.cau_loi(FileNotFoundError(2, 'No such file or directory', r'C:\x\so.xlsx')) == 'không thấy so.xlsx'
    assert TB.cau_loi(OSError('Không ghi được bảng: ổ đầy')) == 'Không ghi được bảng: ổ đầy'      # câu tiếng Việt giữ nguyên


def test_loi_python_khong_co_cau_viet_thanh_cau_chung():
    assert TB.cau_loi(KeyError('_trang_thai')) == TB.LOI_CHUNG
    assert TB.cau_loi(TypeError("unsupported operand type(s) for +: 'int' and 'str'")) == TB.LOI_CHUNG
    assert TB.cau_loi(ValueError('invalid literal for int() with base 10')) == TB.LOI_CHUNG
    assert TB.cau_loi(ValueError('Tên địa bàn chỉ gồm chữ, số, dấu cách')) == 'Tên địa bàn chỉ gồm chữ, số, dấu cách'
    assert TB.cau_loi(KeyError('Không có cột "Mã hồ sơ" trong bảng')) == 'Không có cột "Mã hồ sơ" trong bảng'   # không nháy repr
    assert TB.cau_loi(SystemExit('✗ Bảng rà soát thiếu sheet RA_SOAT')) == 'Bảng rà soát thiếu sheet RA_SOAT'


def test_dong_log():
    assert TB.dong_log('Traceback (most recent call last):') is None
    assert TB.dong_log('RuntimeError: hỏng hẳn') == 'hỏng hẳn'
    assert TB.dong_log('ZeroDivisionError: division by zero') == TB.LOI_CHUNG
    assert TB.dong_log('✗ Thiếu file mẫu — chạy python -X utf8 scripts/kiem_tra.py') == '✗ Thiếu file mẫu — nhờ quản trị xử lý'
    assert TB.dong_log('✗ [3/9] HS12: lỗi khi OCR') == '✗ [3/9] HS12: lỗi khi OCR'
