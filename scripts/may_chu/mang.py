"""Địa chỉ IP trong mạng LAN của máy và mã QR dẫn điện thoại tới trang chụp hồ sơ."""

import io
import socket

import config


def ip_lan(mac_dinh='127.0.0.1'):
    """IP của card mạng đang dùng để ra ngoài (mẹo UDP connect tới địa chỉ thử nghiệm 192.0.2.1 — không gửi gói nào); không có mạng
    → mac_dinh. Biến môi trường GTDD_MAY_CHU_IP ghi đè (máy nhiều card mạng)."""
    import os
    if os.environ.get('GTDD_MAY_CHU_IP'):
        return os.environ['GTDD_MAY_CHU_IP'].strip()
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(('192.0.2.1', 9))
            return s.getsockname()[0]
    except OSError:
        return mac_dinh


def url_dien_thoai(ip=None, cong=None, pin=None, https=False, van_tay=None):
    """Liên kết trang điện thoại; https=True khi máy chủ tiếp nhận chạy HTTPS (chứng chỉ tự ký — may_chu/tls.py). van_tay: vân tay
    SHA-256 của CA (tls.ChungChi.van_tay) → thêm `fp=` (chỉ khi HTTPS) để app Bá Nin Quét kiểm CA tải ở /ca.crt TRƯỚC khi gửi PIN;
    trang web điện thoại bỏ qua tham số này."""
    u = f'{"https" if https else "http"}://{ip or ip_lan()}:{cong or config.MAY_CHU_CONG}/'
    q = ([f'pin={pin}'] if pin else []) + ([f'fp={van_tay}'] if https and van_tay else [])
    return f'{u}?{"&".join(q)}' if q else u


def qr_png(noi_dung, ty_le=6):
    """PNG mã QR (segno, thuần Python) của một chuỗi (URL kèm PIN)."""
    import segno
    ra = io.BytesIO()
    segno.make(noi_dung, error='m').save(ra, kind='png', scale=ty_le, border=2)
    return ra.getvalue()


def qr_chu(noi_dung):
    """Mã QR dạng chữ cho cửa sổ lệnh (--in-qr)."""
    import segno
    ra = io.StringIO()
    segno.make(noi_dung, error='m').terminal(out=ra, compact=True, border=1)
    return ra.getvalue()


def dau_goc(root):
    """Dấu của thư mục gốc dữ liệu (chứa data/): băm đường dẫn đã resolve, chữ thường theo hệ điều hành. Máy chủ tiếp nhận trả dấu này
    ở /api/suc-khoe để máy chủ giao diện biết hai bên có cùng data/ không (bản sao thử vs data/ thật) — không lộ đường dẫn ra mạng."""
    import hashlib
    import os
    from pathlib import Path
    return hashlib.sha1(os.path.normcase(str(Path(root).resolve())).encode('utf-8')).hexdigest()[:16]

