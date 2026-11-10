"""Kiểm định danh từ trình duyệt trước khi ghép đường dẫn (IdentifierValidator — 10-tong-hop.md mục 3 và 5, 02 B.2, D.9).

Ở Streamlit ô chọn gửi chỉ số, máy chủ tự tra lại danh sách; API nhận chuỗi tự do nên MỌI định danh dùng để ghép đường dẫn (địa bàn,
phiên, thôn, bộ, tờ, bảng, tên file, ID dòng) phải: đúng dạng, và nằm trong danh sách máy chủ tự liệt kê. Sai → 422 du_lieu_sai kèm
`truong`, không đọc / ghi / tạo gì.
"""

import re
import unicodedata

import config

from api.loi import DU_LIEU_SAI, LoiApi

_CAM = re.compile(r'[\\/:*?"<>|\x00-\x1f]')
_TEN_WINDOWS = {'CON', 'PRN', 'AUX', 'NUL', *(f'COM{i}' for i in range(1, 10)), *(f'LPT{i}' for i in range(1, 10))}


def sai(truong, cau):
    return LoiApi(422, DU_LIEU_SAI, cau, truong=truong)


def nfc(s):
    return unicodedata.normalize('NFC', str(s if s is not None else '')).strip()


def ten_an_toan(gia_tri, truong='ten'):
    """Một thành phần đường dẫn (tên file / thư mục): không rỗng, không '..', không '/', '\\', ':', ký tự cấm Windows, không bắt đầu
    bằng dấu chấm, không tên dành riêng (CON, NUL…) → NFC."""
    s = nfc(gia_tri)
    if (not s or s in ('.', '..') or s.startswith('.') or _CAM.search(s) or s.rstrip(' .') != s
            or s.split('.')[0].upper() in _TEN_WINDOWS or len(s) > 200):
        raise sai(truong, f'Tên không hợp lệ: {s[:60]!r}')
    return s


def trong_danh_sach(gia_tri, danh_sach, truong, khoa=None):
    """gia_tri (so theo khoa, mặc định NFC) phải có trong danh_sach → phần tử khớp của danh sách (dạng máy chủ giữ)."""
    khoa = khoa or nfc
    k = khoa(gia_tri)
    for x in danh_sach:
        if khoa(x) == k:
            return x
    raise sai(truong, f'Không có {gia_tri!s:.60} trong danh sách hiện có — tải lại trang rồi chọn lại.')


def dia_ban(gia_tri, danh_sach, truong='dia_ban'):
    """Địa bàn '<tinh>/<phuong>' không dấu, chữ thường (config._tach_dia_ban) và có trong danh sách đang liệt kê."""
    s = str(gia_tri or '').strip()
    try:
        config._tach_dia_ban(s)
    except ValueError:
        raise sai(truong, 'Địa bàn phải dạng <tỉnh>/<phường> không dấu, chữ thường.') from None
    return trong_danh_sach(s, danh_sach, truong, khoa=str)


def ma_phien(gia_tri, danh_sach=None, truong='phien'):
    s = nfc(gia_tri)
    loi = config.loi_ma_phien(s)
    if loi:
        raise sai(truong, loi)
    return trong_danh_sach(s, danh_sach, truong) if danh_sach is not None else s


def thon(gia_tri, danh_sach, truong='tdp'):
    """Thôn / TDP: '' = cả xã; còn lại tên hợp lệ (config.loi_don_vi) và có trong danh sách (so bằng config.chuan_tdp)."""
    s = nfc(gia_tri)
    if not s:
        return ''
    loi = config.loi_don_vi(s)
    if loi:
        raise sai(truong, loi)
    return trong_danh_sach(s, danh_sach, truong, khoa=config.chuan_tdp)
