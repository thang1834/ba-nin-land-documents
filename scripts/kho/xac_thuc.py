"""
Đăng nhập tài khoản kho trên máy quản trị (scripts/kho_dang_nhap.py --kho): OAuth "Desktop" (trình duyệt mở trang Google, chuyển về
127.0.0.1, PKCE), phạm vi drive + spreadsheets. Token ở .secrets/ (config.STORE_TOKEN_FILE), mã hóa bằng Windows DPAPI — chỉ đúng tài khoản
Windows trên đúng máy giải mã được, chép sang máy khác là vô dụng. trung_tam/trien_khai/dang_nhap_drive.py so Gmail vừa chọn với token này
trước khi cấp quyền Drive cho máy chủ trung tâm.
Token không bao giờ đi qua biến môi trường, tham số dòng lệnh hay log.

Màn hình đồng ý của Cloud project phải ở trạng thái "In production": để "Testing" thì refresh token hết hạn sau 7 ngày.
"""

import json
import os
from pathlib import Path

import requests

import config
from kho.loi import StoreNotSignedIn, StoreError

SCOPES = ('https://www.googleapis.com/auth/drive', 'https://www.googleapis.com/auth/spreadsheets')
REVOKE_URL = 'https://oauth2.googleapis.com/revoke'
UA_GZIP = 'GTDD-kho (gzip)'          # User-Agent có "gzip": điều kiện để Google nén phản hồi


def _dpapi():
    try:
        import win32crypt
    except ImportError as e:   # pragma: no cover - chỉ chạy trên Windows
        raise StoreError('Thiếu pywin32 (win32crypt) để mã hóa token — pip install -r requirements.txt') from e
    return win32crypt


def encrypt(b):
    return _dpapi().CryptProtectData(b, 'GTDD kho', None, None, None, 0)


def decrypt(b):
    return _dpapi().CryptUnprotectData(b, None, None, None, 0)[1]


def token_path():
    return Path(config.STORE_TOKEN_FILE)


def has_token():
    return token_path().is_file()


def save_token(creds):
    """Ghi token (mã hóa) — ghi file tạm rồi thay thế, không để lại nửa file khi lỗi."""
    f = token_path()
    f.parent.mkdir(parents=True, exist_ok=True)
    center = f.with_suffix(f.suffix + '.tmp')
    center.write_bytes(encrypt(creds.to_json().encode('utf-8')))
    os.replace(center, f)
    return f


def read_token():
    """Credentials tài khoản kho đã lưu, hoặc None nếu máy này chưa đăng nhập."""
    f = token_path()
    if not f.is_file():
        return None
    from google.oauth2.credentials import Credentials
    try:
        info = json.loads(decrypt(f.read_bytes()).decode('utf-8'))
    except Exception as e:
        raise StoreNotSignedIn('Token tài khoản kho trên máy này không giải mã được (chép từ máy/tài khoản Windows khác?) — '
                              'đăng nhập lại: python -X utf8 scripts/kho_dang_nhap.py --kho') from e
    return Credentials.from_authorized_user_info(info, SCOPES)


def session_from_creds(creds):
    """requests.Session đã gắn token (tự làm mới access token khi hết hạn, trong bộ nhớ). Xin phản hồi nén gzip: Google chỉ nén khi
    có CẢ Accept-Encoding: gzip lẫn chữ "gzip" trong User-Agent (https://developers.google.com/workspace/drive/api/guides/performance,
    29/10/2026). Đo trên Drive thật 30/10/2026: phản hồi vốn đã nén trước khi thêm header này (requests mặc định gửi Accept-Encoding:
    gzip, deflate) nên không giảm thêm byte — giữ cho tường minh; tải nội dung file (drive_rest.tai_ve) xin bản không nén để tải tiếp
    bằng Range."""
    from google.auth.transport.requests import AuthorizedSession
    s = AuthorizedSession(creds)
    s.headers.update({'Accept-Encoding': 'gzip', 'User-Agent': UA_GZIP})
    return s


def http_session():
    creds = read_token()
    if creds is None:
        raise StoreNotSignedIn('Máy này chưa đăng nhập tài khoản kho — chạy: python -X utf8 scripts/kho_dang_nhap.py --kho')
    return session_from_creds(creds)


def check_client(client_file=None):
    """None nếu file OAuth client đúng loại "Desktop app" (khóa 'installed'); ngược lại câu báo lỗi. Client loại "Web application"
    chỉ nhận đúng địa chỉ chuyển hướng đã đăng ký nên không dùng được với đăng nhập qua 127.0.0.1 cổng ngẫu nhiên."""
    cf = Path(client_file or config.STORE_CLIENT_FILE)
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


def browser_sign_in(client_file=None, email_hint=None):
    """Mở trình duyệt cho người dùng tự đăng nhập Google (mật khẩu chỉ gõ trên trang của Google). Trả Credentials, CHƯA lưu —
    nơi gọi kiểm email rồi mới luu_token."""
    cf = Path(client_file or config.STORE_CLIENT_FILE)
    if not cf.is_file():
        raise StoreNotSignedIn(f'Thiếu {cf}: quản trị viên tạo OAuth client loại "Desktop" trong Google Cloud project của tài khoản kho, '
                              'tải file JSON về và đặt đúng tên này (xem docs/kho-drive.md)')
    error = check_client(cf)
    if error:
        raise StoreNotSignedIn(error)
    from google_auth_oauthlib.flow import InstalledAppFlow
    flow = InstalledAppFlow.from_client_secrets_file(str(cf), list(SCOPES))
    extra = {'login_hint': email_hint} if email_hint else {}
    creds = flow.run_local_server(host='127.0.0.1', port=0, access_type='offline', prompt='consent',
                                  authorization_prompt_message='Mở trang này để đăng nhập Google: {url}',
                                  success_message='Đã đăng nhập. Có thể đóng trang này và quay lại GTDD.', **extra)
    if not creds.refresh_token:
        raise StoreNotSignedIn('Google không trả refresh token — thu hồi quyền app trong tài khoản Google (Bảo mật → '
                              'Ứng dụng bên thứ ba) rồi đăng nhập lại')
    return creds


def sign_out():
    """Bỏ token trên máy này (không báo Google). Trả True nếu có token để bỏ."""
    f = token_path()
    if f.is_file():
        f.unlink()
        return True
    return False


def revoke():
    """Báo Google thu hồi token rồi bỏ token trên máy. Google thu hồi cả lượt cấp quyền nên các máy khác đăng nhập cùng Gmail
    với app này cũng có thể phải đăng nhập lại — dùng khi mất máy hoặc lộ token."""
    creds = read_token()
    if creds is None:
        return False
    r = requests.post(REVOKE_URL, data={'token': creds.refresh_token}, timeout=30)
    if r.status_code not in (200, 400):    # 400 = token đã vô hiệu từ trước
        raise StoreError(f'Google không nhận lệnh thu hồi (HTTP {r.status_code}); token trên máy vẫn giữ')
    sign_out()
    return True
