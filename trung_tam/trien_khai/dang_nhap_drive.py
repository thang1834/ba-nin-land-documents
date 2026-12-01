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

GOC = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(GOC))
from trung_tam import cau_hinh  # noqa: E402

PHAM_VI = ['https://www.googleapis.com/auth/drive.file']
DICH = '/etc/banin/sao_luu_drive.json'


def _email(token):
    import requests
    r = requests.get('https://www.googleapis.com/drive/v3/about', params={'fields': 'user(emailAddress)'},
                     headers={'Authorization': f'Bearer {token}'}, timeout=30)
    r.raise_for_status()
    return r.json()['user']['emailAddress'].lower()


# Đúng quyền cai_van_hanh.sh đặt (root:banin 640): umask 077 để lại root 600 thì dịch vụ banin (API, banin-kho-drive) không đọc được token
LENH_GHI = (f'umask 077; cat > {DICH}.tmp && if getent group banin >/dev/null; then chown root:banin {DICH}.tmp && chmod 640 {DICH}.tmp; fi '
            f'&& mv {DICH}.tmp {DICH}')


def gmail_kho():
    """Gmail của token kho trên máy này; None: máy chưa đăng nhập kho, không so được. Token hết hạn → dừng, nói cách làm."""
    sys.path.insert(0, str(GOC / 'scripts'))
    try:
        from google.auth.transport.requests import Request
        from kho import xac_thuc
        kho = xac_thuc.doc_token()
    except Exception:  # noqa: BLE001 — không phải Windows / thiếu thư viện kho: không so
        return None
    if kho is None:
        return None
    from google.auth.exceptions import RefreshError
    try:
        kho.refresh(Request())
    except RefreshError:
        sys.exit('Dừng: token tài khoản kho trên máy này đã hết hạn nên không so được Gmail sắp chọn — đăng nhập lại trước: '
                 'python -X utf8 scripts/kho_dang_nhap.py --kho (hoặc thêm --tai-khoan-khac để không so)')
    return _email(kho.token)


def chay_rust(argv):
    """BANIN_LENH_RUST có `dang-nhap-drive` và có nhị phân: chạy bản Rust `banin dang-nhap-drive <argv>` (scripts/lenh_rust.py chay_lenh;
    rust/README.md mục Đưa bản lên, phát hành app) → mã thoát; None (tắt — mặc định, hay bản Rust nhường mã 75) → bản Python này chạy."""
    if str(GOC / 'scripts') not in sys.path:
        sys.path.append(str(GOC / 'scripts'))
    import lenh_rust
    return lenh_rust.chay_lenh('dang-nhap-drive', argv, GOC)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else list(argv)
    ma = chay_rust(argv)
    if ma is not None:
        sys.exit(ma)
    p = argparse.ArgumentParser(prog='python trung_tam/trien_khai/dang_nhap_drive.py',
                                description='Đăng nhập Drive (tài khoản kho, drive.file) cho sao lưu của máy chủ trung tâm')
    p.add_argument('may', help='<người>@<máy> sudo được không cần mật khẩu (máy Oracle: ubuntu@<IP>)')
    p.add_argument('--khoa', required=True, help='file khóa SSH riêng')
    p.add_argument('--client', default=str(cau_hinh.tep_env().parent / 'google_client.json'), help='file OAuth client (Desktop app)')
    p.add_argument('--tai-khoan-khac', action='store_true', help='không bắt Gmail đã chọn phải trùng Gmail kho của máy này')
    a = p.parse_args(argv)
    kho = None if a.tai_khoan_khac else gmail_kho()
    from google_auth_oauthlib.flow import InstalledAppFlow
    print('Trình duyệt sẽ mở trang Google — chọn Gmail KHO, đồng ý cho app tạo / sửa file của chính nó trên Drive.')
    creds = InstalledAppFlow.from_client_secrets_file(a.client, PHAM_VI).run_local_server(
        port=0, access_type='offline', prompt='consent', open_browser=True)
    if not creds.refresh_token:
        sys.exit('Google không trả refresh token — chạy lại')
    if kho is not None and kho != _email(creds.token):
        # KHÔNG thu hồi token vừa cấp: cùng client OAuth với kho, Google thu hồi cả quyền đã cấp cho client đó → token khác của
        # Gmail ấy cũng chết theo. Token chỉ nằm trong bộ nhớ, thoát là mất.
        sys.exit('Dừng: Gmail vừa chọn không phải Gmail kho của máy này — chạy lại và chọn đúng Gmail kho (không gửi gì lên máy chủ)')
    noi_dung = json.dumps(json.loads(creds.to_json()), ensure_ascii=False)
    subprocess.run(['ssh', '-i', a.khoa, '-o', 'BatchMode=yes', a.may,
                    f"sudo sh -c '{LENH_GHI}'"],
                   input=noi_dung.encode('utf-8'), check=True)
    print(f'Đã ghi token vào {DICH} trên {a.may}. Thử: ssh … sudo banin-van-hanh sao-luu')


if __name__ == '__main__':
    main()
