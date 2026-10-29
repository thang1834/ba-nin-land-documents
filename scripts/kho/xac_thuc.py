"""
Đăng nhập Google cho kho: OAuth "Desktop" (trình duyệt mở trang Google, chuyển về 127.0.0.1, PKCE), phạm vi drive + spreadsheets.

Hai vai, mỗi vai một file token trong .secrets/ (config.KHO_TOKEN_FILES), mã hóa bằng Windows DPAPI — chỉ đúng tài khoản Windows
trên đúng máy giải mã được, chép sang máy khác là vô dụng:
  'nguoi'  Gmail của người đang làm trên máy này (mọi thao tác thường ngày; lịch sử Drive/Sheets ghi đúng người)
  'kho'    tài khoản kho — chỉ máy quản trị (nhận chuyển sở hữu, chuyển dữ liệu lên, đổi cấu trúc bảng)
Token không bao giờ đi qua biến môi trường, tham số dòng lệnh hay log; tiến trình con tự đọc file.

Màn hình đồng ý của Cloud project phải ở trạng thái "In production": để "Testing" thì refresh token hết hạn sau 7 ngày.
"""

import json
import os
from pathlib import Path

import requests

import config
from kho.loi import KhoChuaDangNhap, KhoLoi

PHAM_VI = ('https://www.googleapis.com/auth/drive', 'https://www.googleapis.com/auth/spreadsheets')
VAI = ('nguoi', 'kho')
URL_THU_HOI = 'https://oauth2.googleapis.com/revoke'
UA_GZIP = 'GTDD-kho (gzip)'          # User-Agent có "gzip": điều kiện để Google nén phản hồi


def _dpapi():
    try:
        import win32crypt
    except ImportError as e:   # pragma: no cover - chỉ chạy trên Windows
        raise KhoLoi('Thiếu pywin32 (win32crypt) để mã hóa token — pip install -r requirements.txt') from e
    return win32crypt


def ma_hoa(b):
    return _dpapi().CryptProtectData(b, 'GTDD kho', None, None, None, 0)


def giai_ma(b):
    return _dpapi().CryptUnprotectData(b, None, None, None, 0)[1]


def duong_dan_token(vai):
    if vai not in VAI:
        raise ValueError(f'Vai không hợp lệ: {vai!r} (chỉ {VAI})')
    return Path(config.KHO_TOKEN_FILES[vai])


def co_token(vai='nguoi'):
    return duong_dan_token(vai).is_file()


def luu_token(creds, vai):
    """Ghi token (mã hóa) — ghi file tạm rồi thay thế, không để lại nửa file khi lỗi."""
    f = duong_dan_token(vai)
    f.parent.mkdir(parents=True, exist_ok=True)
    tam = f.with_suffix(f.suffix + '.tmp')
    tam.write_bytes(ma_hoa(creds.to_json().encode('utf-8')))
    os.replace(tam, f)
    return f


def doc_token(vai='nguoi'):
    """Credentials đã lưu, hoặc None nếu máy này chưa đăng nhập vai đó."""
    f = duong_dan_token(vai)
    if not f.is_file():
        return None
    from google.oauth2.credentials import Credentials
    try:
        info = json.loads(giai_ma(f.read_bytes()).decode('utf-8'))
    except Exception as e:
        raise KhoChuaDangNhap(f'Token {vai} trên máy này không giải mã được (chép từ máy/tài khoản Windows khác?) — '
                              'đăng nhập lại: python -X utf8 scripts/kho_dang_nhap.py' + (' --kho' if vai == 'kho' else '')) from e
    return Credentials.from_authorized_user_info(info, PHAM_VI)


def moc_token(vai='nguoi'):
    """Mốc của file token (giờ sửa ns, cỡ) — đổi khi đăng nhập lại; None nếu chưa có. Không đọc nội dung token."""
    try:
        st = duong_dan_token(vai).stat()
    except OSError:
        return None
    return st.st_mtime_ns, st.st_size


def phien_tu_creds(creds):
    """requests.Session đã gắn token (tự làm mới access token khi hết hạn, trong bộ nhớ). Xin phản hồi nén gzip: Google chỉ nén khi
    có CẢ Accept-Encoding: gzip lẫn chữ "gzip" trong User-Agent (https://developers.google.com/workspace/drive/api/guides/performance,
    29/10/2026). Đo trên Drive thật 30/10/2026: phản hồi vốn đã nén trước khi thêm header này (requests mặc định gửi Accept-Encoding:
    gzip, deflate) nên không giảm thêm byte — giữ cho tường minh; tải nội dung file (drive_rest.tai_ve) xin bản không nén để tải tiếp
    bằng Range."""
    from google.auth.transport.requests import AuthorizedSession
    s = AuthorizedSession(creds)
    s.headers.update({'Accept-Encoding': 'gzip', 'User-Agent': UA_GZIP})
    return s


def phien_http(vai='nguoi'):
    creds = doc_token(vai)
    if creds is None:
        raise KhoChuaDangNhap(('Máy này chưa đăng nhập Gmail của bạn' if vai == 'nguoi' else 'Máy này chưa đăng nhập tài khoản kho')
                              + ' — chạy: python -X utf8 scripts/kho_dang_nhap.py' + (' --kho' if vai == 'kho' else ''))
    return phien_tu_creds(creds)


def kiem_client(client_file=None):
    """None nếu file OAuth client đúng loại "Desktop app" (khóa 'installed'); ngược lại câu báo lỗi. Client loại "Web application"
    chỉ nhận đúng địa chỉ chuyển hướng đã đăng ký nên không dùng được với đăng nhập qua 127.0.0.1 cổng ngẫu nhiên."""
    cf = Path(client_file or config.KHO_CLIENT_FILE)
    try:
        d = json.loads(cf.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return f'{cf.name} không đọc được hoặc không phải file JSON tải từ Google Cloud'
    if isinstance(d, dict) and 'installed' in d:
        return None
    if isinstance(d, dict) and 'web' in d:
        return (f'{cf.name} là OAuth client loại "Web application" — cần loại "Desktop app": Google Auth Platform → Clients → '
                'Create client → Application type "Desktop app", tải JSON của client mới đặt vào .secrets/google_client.json')
    return f'{cf.name} không phải file OAuth client của Google'


def dang_nhap_trinh_duyet(client_file=None, email_goi_y=None):
    """Mở trình duyệt cho người dùng tự đăng nhập Google (mật khẩu chỉ gõ trên trang của Google). Trả Credentials, CHƯA lưu —
    nơi gọi kiểm email rồi mới luu_token."""
    cf = Path(client_file or config.KHO_CLIENT_FILE)
    if not cf.is_file():
        raise KhoChuaDangNhap(f'Thiếu {cf}: quản trị viên tạo OAuth client loại "Desktop" trong Google Cloud project của tài khoản kho, '
                              'tải file JSON về và đặt đúng tên này (xem docs/kho-drive.md)')
    loi = kiem_client(cf)
    if loi:
        raise KhoChuaDangNhap(loi)
    from google_auth_oauthlib.flow import InstalledAppFlow
    flow = InstalledAppFlow.from_client_secrets_file(str(cf), list(PHAM_VI))
    extra = {'login_hint': email_goi_y} if email_goi_y else {}
    creds = flow.run_local_server(host='127.0.0.1', port=0, access_type='offline', prompt='consent',
                                  authorization_prompt_message='Mở trang này để đăng nhập Google: {url}',
                                  success_message='Đã đăng nhập. Có thể đóng trang này và quay lại GTDD.', **extra)
    if not creds.refresh_token:
        raise KhoChuaDangNhap('Google không trả refresh token — thu hồi quyền app trong tài khoản Google (Bảo mật → '
                              'Ứng dụng bên thứ ba) rồi đăng nhập lại')
    return creds


def dang_xuat(vai='nguoi'):
    """Bỏ token trên máy này (không báo Google). Trả True nếu có token để bỏ."""
    f = duong_dan_token(vai)
    if f.is_file():
        f.unlink()
        return True
    return False


def thu_hoi(vai='nguoi'):
    """Báo Google thu hồi token rồi bỏ token trên máy. Google thu hồi cả lượt cấp quyền nên các máy khác đăng nhập cùng Gmail
    với app này cũng có thể phải đăng nhập lại — dùng khi mất máy hoặc lộ token."""
    creds = doc_token(vai)
    if creds is None:
        return False
    r = requests.post(URL_THU_HOI, data={'token': creds.refresh_token}, timeout=30)
    if r.status_code not in (200, 400):    # 400 = token đã vô hiệu từ trước
        raise KhoLoi(f'Google không nhận lệnh thu hồi (HTTP {r.status_code}); token trên máy vẫn giữ')
    dang_xuat(vai)
    return True
