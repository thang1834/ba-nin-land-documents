"""Chặn hai giao diện trên cùng data/ (đợt chuyển giao diện 11/2026): máy chủ giao diện mới (FastAPI, scripts/may_chu_giao_dien.py) giữ
khóa file data/_he_thong/may_chu_giao_dien.lock suốt đời tiến trình (ui/api/khoi_dong.KhoaMotBan — khóa byte đầu bằng msvcrt / flock).
Giao diện Streamlit (ui/app.py) hỏi dang_giu() lúc mở trang: khóa ĐANG bị giữ thì từ chối chạy (hai giao diện cùng ghi sổ, bảng rà soát,
nhật ký quy chủ sẽ đè nhau). Chỉ file khóa còn sót sau khi máy chủ mới chết (không ai giữ) thì KHÔNG chặn — kiểm khóa thật, không kiểm
file tồn tại. Chiều ngược lại (máy chủ mới từ chối khi Streamlit đang chạy) do máy chủ mới tự kiểm. Thuần Python, không streamlit."""

import os
from pathlib import Path

TEN_KHOA = 'may_chu_giao_dien.lock'          # trùng ui/api/khoi_dong.TEN_KHOA của máy chủ mới
CAU = ('Máy chủ giao diện mới đang chạy trên cùng thư mục dữ liệu (data/) — không chạy hai giao diện cùng lúc vì sẽ ghi đè dữ liệu '
       'của nhau. Dùng giao diện mới ở http://127.0.0.1:8501, hoặc tắt nó trước (đóng cửa sổ đen của nó, hoặc chuột phải biểu tượng '
       'khay → Thoát) rồi tải lại trang này.')


def tep_khoa(root):
    return Path(root) / 'data' / '_he_thong' / TEN_KHOA


def dang_giu(root):
    """Có tiến trình khác đang giữ khóa của máy chủ giao diện mới trên data/ của root không (thử khóa byte đầu không chờ, được thì nhả)."""
    tep = tep_khoa(root)
    if not tep.is_file():
        return False
    try:
        f = open(tep, 'r+b')
    except OSError:
        return False
    try:
        if os.name == 'nt':
            import msvcrt
            f.seek(0)
            try:
                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
            except OSError:
                return True
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            try:
                fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError:
                return True
            fcntl.flock(f.fileno(), fcntl.LOCK_UN)
        return False
    finally:
        f.close()
