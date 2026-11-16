"""Quyền dùng phần quản trị (trang Quản trị: địa bàn, bộ bản đồ, kho Drive) của BẢN ĐÓNG GÓI — theo Gmail đăng nhập app Bá Nin.

16/11/2026, người dùng: "giờ đóng gói thì đóng gói full trừ ocr thôi. Đăng nhập tài khoản admin thì hiển thị phần admin". Gói gửi người
dùng có đủ phần quản trị, nhưng chỉ người đăng nhập app bằng Gmail quản trị viên của máy chủ trung tâm mới dùng được:
- Trang giao diện (chạy trong app) gửi kèm phiên máy chủ trung tâm mà app trao (ui/web/src/api/client.ts → header `X-BaNin-Phien`) ở
  mọi lời gọi /api/quan-tri-…; mở bằng trình duyệt thường thì không có phiên.
- Máy chủ giao diện hỏi máy chủ trung tâm `GET /api/v1/toi` bằng phiên đó; vai `admin` mới cho qua, còn lại 403. Kết quả nhớ
  NHO_GIAY giây theo băm của phiên (không giữ chuỗi phiên).
- Địa chỉ máy chủ trung tâm: lấy từ cài đặt của app (config.CAI_DAT_APP, khóa mayChu), không nhận từ trang — trang không trỏ được việc
  kiểm sang máy chủ khác; chưa có thì địa chỉ gắn sẵn (config.MAY_CHU_TRUNG_TAM_MAC_DINH).
Bản chạy mã nguồn (máy quản trị, không có PHIEN_BAN.txt) không qua cổng này — như trước.
Cổng này bảo vệ phần quản trị trên chính máy đó; quyền trên dữ liệu chung vẫn do máy chủ trung tâm / Google Drive tự kiểm."""

import hashlib
import json
import threading
import time
import urllib.error
import urllib.request

import config
from fastapi import Request

from api.loi import LoiApi

HEADER = 'X-BaNin-Phien'
NHO_GIAY = 300
HAN_HOI = 10
CHUA_DANG_NHAP = 'Phần quản trị chỉ dùng được trong app Bá Nin, đăng nhập bằng Gmail quản trị viên — mở app rồi đăng nhập lại.'
KHONG_PHAI_QUAN_TRI = 'Gmail đang đăng nhập app không phải quản trị viên của máy chủ trung tâm — phần quản trị chỉ dành cho quản trị viên.'
MAT_KET_NOI = 'Không hỏi được máy chủ trung tâm để kiểm quyền quản trị — kiểm mạng rồi thử lại.'

_nho: dict[str, tuple[float, bool]] = {}
_khoa = threading.Lock()


def may_chu():
    """Địa chỉ máy chủ trung tâm app Bá Nin đang dùng (https, bỏ / cuối); không đọc được cài đặt app → địa chỉ gắn sẵn."""
    try:
        v = json.loads(config.CAI_DAT_APP.read_text(encoding='utf-8')).get('mayChu', '')
    except (OSError, ValueError, AttributeError):
        v = ''
    v = str(v or '').strip().rstrip('/')
    return v if v.startswith('https://') else config.MAY_CHU_TRUNG_TAM_MAC_DINH


def hoi_vai(phien, goc=None):
    """Vai của phiên trên máy chủ trung tâm: 'admin' / 'nhan_vien' / None (phiên hết, bị thu hồi). Mất mạng → LoiApi 503."""
    yc = urllib.request.Request(f'{goc or may_chu()}/api/v1/toi', headers={'Authorization': f'Bearer {phien}', 'Accept': 'application/json'})
    try:
        with urllib.request.urlopen(yc, timeout=HAN_HOI) as r:
            return (json.loads(r.read().decode('utf-8')).get('nguoi') or {}).get('vai')
    except urllib.error.HTTPError as e:
        if e.code in (401, 403):
            return None
        raise LoiApi(503, 'mat_ket_noi_trung_tam', MAT_KET_NOI) from None
    except (OSError, ValueError):
        raise LoiApi(503, 'mat_ket_noi_trung_tam', MAT_KET_NOI) from None


def la_quan_tri(phien, hoi=None, bay_gio=time.monotonic):
    """Phiên này của quản trị viên máy chủ trung tâm không (nhớ NHO_GIAY giây theo băm phiên)."""
    if not phien:
        return False
    khoa = hashlib.sha256(phien.encode('utf-8')).hexdigest()
    with _khoa:
        nho = _nho.get(khoa)
        if nho and nho[0] > bay_gio():
            return nho[1]
    co = (hoi or hoi_vai)(phien) == 'admin'
    with _khoa:
        _nho[khoa] = (bay_gio() + NHO_GIAY, co)
    return co


def can_quan_tri(request: Request):
    """Cổng của các router quản trị: bản mã nguồn qua; bản đóng gói đòi phiên quản trị viên máy chủ trung tâm (401 / 403)."""
    if not config.BAN_PHAT_HANH:
        return
    phien = request.headers.get(HEADER, '').strip()
    if not phien:
        raise LoiApi(401, 'can_dang_nhap_quan_tri', CHUA_DANG_NHAP)
    if not la_quan_tri(phien):
        raise LoiApi(403, 'khong_phai_quan_tri', KHONG_PHAI_QUAN_TRI)
