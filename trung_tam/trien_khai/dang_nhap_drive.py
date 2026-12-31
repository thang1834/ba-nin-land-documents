"""Cấp cho máy chủ trung tâm quyền ghi bản sao lưu lên Drive của tài khoản kho — chạy ở máy quản trị (docs/quan-tri-may-chu.md mục 3).

python trung_tam/trien_khai/dang_nhap_drive.py <người>@<máy> --khoa <khóa SSH> [--client <file OAuth client>]

Mở trình duyệt đăng nhập Google (chọn đúng Gmail KHO) với phạm vi drive.file — máy chủ chỉ thấy và sửa được file chính nó tạo (hai thư mục
"Bá Nin — hệ thống (không sửa)", "Bá Nin — Dữ liệu"), không đọc được phần còn lại của kho. Token đi thẳng qua ssh vào
/etc/banin/sao_luu_drive.json (root:banin 640 như cai_van_hanh.sh — dịch vụ banin đọc được; máy chưa có nhóm banin thì root, 600), không ghi ra
đĩa máy này, không in ra màn hình. Máy này đã đăng nhập tài khoản kho (scripts/kho_dang_nhap.py --kho) thì Gmail vừa chọn phải trùng Gmail
kho, không thì dừng, không gửi gì (--tai-khoan-khac: không so, dùng Gmail đã chọn; token kho trên máy này hết hạn thì dừng trước khi mở trình
duyệt). Chạy lại để thay token (đổi tài khoản, token hết hạn hay bị thu hồi). Client OAuth mặc định là .secrets/google_client.json
(loại Desktop app, cùng client của kho)."""

import argparse
import json
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT_ROOT))
from trung_tam import cau_hinh as config  # noqa: E402

SCOPES = ['https://www.googleapis.com/auth/drive.file']
TOKEN_DESTINATION = '/etc/banin/sao_luu_drive.json'


def _email(token):
    import requests
    response = requests.get('https://www.googleapis.com/drive/v3/about', params={'fields': 'user(emailAddress)'},
                     headers={'Authorization': f'Bearer {token}'}, timeout=30)
    response.raise_for_status()
    return response.json()['user']['emailAddress'].lower()


# Đúng quyền cai_van_hanh.sh đặt (root:banin 640): umask 077 để lại root 600 thì dịch vụ banin (API, banin-kho-drive) không đọc được token
WRITE_COMMAND = (f'umask 077; cat > {TOKEN_DESTINATION}.tmp && if getent group banin >/dev/null; '
                 f'then chown root:banin {TOKEN_DESTINATION}.tmp && chmod 640 {TOKEN_DESTINATION}.tmp; fi '
                 f'&& mv {TOKEN_DESTINATION}.tmp {TOKEN_DESTINATION}')


def store_gmail():
    """Gmail của token kho trên máy này; None: máy chưa đăng nhập kho, không so được. Token hết hạn → dừng, nói cách làm."""
    sys.path.insert(0, str(PROJECT_ROOT / 'scripts'))
    try:
        from google.auth.transport.requests import Request
        from kho import xac_thuc as store_auth
        store_credentials = store_auth.read_token()
    except Exception:  # noqa: BLE001 — không phải Windows / thiếu thư viện kho: không so
        return None
    if store_credentials is None:
        return None
    from google.auth.exceptions import RefreshError
    try:
        store_credentials.refresh(Request())
    except RefreshError:
        sys.exit('Dừng: token tài khoản kho trên máy này đã hết hạn nên không so được Gmail sắp chọn — đăng nhập lại trước: '
                 'python -X utf8 scripts/kho_dang_nhap.py --kho (hoặc thêm --tai-khoan-khac để không so)')
    return _email(store_credentials.token)


def run_rust(argv):
    """BANIN_LENH_RUST có `dang-nhap-drive` và có nhị phân: chạy bản Rust `banin dang-nhap-drive <argv>` (scripts/lenh_rust.py run_command;
    rust/README.md mục Đưa bản lên, phát hành app) → mã thoát; None (tắt — mặc định, hay bản Rust nhường mã 75) → bản Python này chạy."""
    if str(PROJECT_ROOT / 'scripts') not in sys.path:
        sys.path.append(str(PROJECT_ROOT / 'scripts'))
    import lenh_rust as rust_command
    return rust_command.run_command('dang-nhap-drive', argv, PROJECT_ROOT)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else list(argv)
    exit_code = run_rust(argv)
    if exit_code is not None:
        sys.exit(exit_code)
    parser = argparse.ArgumentParser(prog='python trung_tam/trien_khai/dang_nhap_drive.py',
                                description='Đăng nhập Drive (tài khoản kho, drive.file) cho sao lưu của máy chủ trung tâm')
    parser.add_argument('host', metavar='may', help='<người>@<máy> sudo được không cần mật khẩu (máy Oracle: ubuntu@<IP>)')
    parser.add_argument('--khoa', dest='key', metavar='KHOA', required=True, help='file khóa SSH riêng')
    parser.add_argument('--client', default=str(config.env_file().parent / 'google_client.json'), help='file OAuth client (Desktop app)')
    parser.add_argument('--tai-khoan-khac', dest='other_account', action='store_true', help='không bắt Gmail đã chọn phải trùng Gmail kho của máy này')
    args = parser.parse_args(argv)
    store_gmail_value = None if args.other_account else store_gmail()
    from google_auth_oauthlib.flow import InstalledAppFlow
    print('Trình duyệt sẽ mở trang Google — chọn Gmail KHO, đồng ý cho app tạo / sửa file của chính nó trên Drive.')
    credentials = InstalledAppFlow.from_client_secrets_file(args.client, SCOPES).run_local_server(
        port=0, access_type='offline', prompt='consent', open_browser=True)
    if not credentials.refresh_token:
        sys.exit('Google không trả refresh token — chạy lại')
    if store_gmail_value is not None and store_gmail_value != _email(credentials.token):
        # KHÔNG thu hồi token vừa cấp: cùng client OAuth với kho, Google thu hồi cả quyền đã cấp cho client đó → token khác của
        # Gmail ấy cũng chết theo. Token chỉ nằm trong bộ nhớ, thoát là mất.
        sys.exit('Dừng: Gmail vừa chọn không phải Gmail kho của máy này — chạy lại và chọn đúng Gmail kho (không gửi gì lên máy chủ)')
    payload = json.dumps(json.loads(credentials.to_json()), ensure_ascii=False)
    subprocess.run(['ssh', '-i', args.key, '-o', 'BatchMode=yes', args.host,
                    f"sudo sh -c '{WRITE_COMMAND}'"],
                   input=payload.encode('utf-8'), check=True)
    print(f'Đã ghi token vào {TOKEN_DESTINATION} trên {args.host}. Thử: ssh … sudo banin-van-hanh sao-luu')


if __name__ == '__main__':
    main()
