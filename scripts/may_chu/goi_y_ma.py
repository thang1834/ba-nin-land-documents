"""Đọc mã hồ sơ (số phát hành GCN, ví dụ "AA 00118474", "CV 318011") từ ảnh trang GCN đầu bằng RapidOCR (ocr/toa_do.py — offline,
không gửi ảnh ra ngoài). Người dùng chốt 09/11/2026: máy tự đặt mã, người chụp không phải xác nhận, sai thì sửa trên trang Tiếp nhận;
can_kiem=True khi không đọc được, điểm thấp hoặc hai mã khác nhau cùng xuất hiện (trang Tiếp nhận xếp lên đầu, chặn chuyển)."""

import re
from collections import Counter

from ocr import toa_do

# 2 chữ cái + 6 hoặc 8 chữ số, có thể cách một khoảng trắng; không dính vào chữ/số khác ("CCCD 012345678901" không khớp)
MA_GCN_RE = re.compile(r'(?<![A-Z0-9])([A-Z]{2})\s?(\d{6}|\d{8})(?![0-9])')
DIEM_CHAC = 0.7          # tổng điểm (conf × trọng số) dưới ngưỡng → cần kiểm
TY_LE_NHAM = 0.8         # mã thứ hai đạt ≥ 80 % điểm mã đầu → hai ứng viên, cần kiểm
_SUA_SO = str.maketrans({'O': '0', 'Ô': '0', 'Q': '0', 'D': '0', 'I': '1', 'L': '1', 'B': '8', 'S': '5', 'Z': '2'})


def _ung_vien_trong_dong(text):
    """Các mã trong một dòng chữ OCR: chữ hoa, sửa chữ nhận nhầm số trong phần số (O→0, I→1, B→8…)."""
    t = text.upper()
    out = []
    # phần đầu 2 chữ cái giữ nguyên, phần sau sửa chữ→số: thử trên chuỗi đã sửa mọi vị trí từ ký tự thứ 3 của mỗi cụm
    for m in re.finditer(r'(?<![A-Z0-9])([A-Z]{2})\s?([A-Z0-9]{6}|[A-Z0-9]{8})(?![A-Z0-9])', t):
        so = m[2].translate(_SUA_SO)
        if so.isdigit() and set(so) != {'0'}:
            out.append(f'{m[1]} {so}')
    for m in MA_GCN_RE.finditer(t):           # dạng đã sạch (có thể trùng với trên — Counter gộp)
        ma = f'{m[1]} {m[2]}'
        if set(m[2]) != {'0'} and ma not in out:
            out.append(ma)
    return out


def goi_y_ma(anh, luong=2, *, dong=None):
    """→ (mã | None, can_kiem, [ứng viên theo điểm giảm]). anh: bytes JPEG trang GCN đầu. dong: kết quả khung_dong sẵn (test)."""
    if dong is None:
        if not toa_do.co_rapidocr():
            return None, True, []
        try:
            dong = toa_do.khung_dong(anh, luong)
        except Exception:                      # model lỗi / ảnh lạ: không chặn tải lên, chỉ không có mã
            return None, True, []
    diem = Counter()
    for text, x0, y0, x1, y1, conf in dong:
        if re.fullmatch(r'\D*\d{12}\D*', text.strip()):      # số CCCD 12 chữ số: không phải mã GCN
            continue
        for ma in _ung_vien_trong_dong(text):
            diem[ma] += float(conf) * (1.5 if y0 > 0.6 else 1.0)       # số phát hành in ở mép dưới bìa
    if not diem:
        return None, True, []
    xep = diem.most_common()
    ma, d = xep[0]
    can_kiem = d < DIEM_CHAC or (len(xep) > 1 and xep[1][1] >= d * TY_LE_NHAM)
    return ma, can_kiem, [m for m, _ in xep[:3]]
