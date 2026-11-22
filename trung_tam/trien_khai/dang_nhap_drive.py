"""Cấp cho máy chủ trung tâm quyền ghi bản sao lưu lên Drive của tài khoản kho — chạy ở máy quản trị (docs/quan-tri-may-chu.md mục 3).

python trung_tam/trien_khai/dang_nhap_drive.py <người>@<máy> --khoa <khóa SSH> [--client <file OAuth client>]

Mở trình duyệt đăng nhập Google (chọn đúng Gmail KHO) với phạm vi drive.file — máy chủ chỉ thấy và sửa được file chính nó tạo (hai thư mục
"Bá Nin — hệ thống (không sửa)", "Bá Nin — Dữ liệu"), không đọc được phần còn lại của kho. Token đi thẳng qua ssh vào
/etc/banin/sao_luu_drive.json (root, 600), không ghi ra đĩa máy này, không in ra màn hình. Máy này đã đăng nhập tài khoản kho (scripts/kho_dang_nhap.py --kho) thì Gmail vừa chọn
phải trùng Gmail kho, không thì dừng, không gửi gì (--tai-khoan-khac: vẫn dùng Gmail đã chọn). Chạy lại để thay token (đổi tài khoản,
token bị thu hồi). Client OAuth mặc định là .secrets/google_client.json (loại Desktop app, cùng client của kho)."""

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


def cung_tai_khoan_kho(creds):
    """Gmail của creds trùng Gmail của token kho trên máy này? Máy chưa đăng nhập kho thì không so được → coi là trùng."""
    sys.path.insert(0, str(GOC / 'scripts'))
    try:
        from google.auth.transport.requests import Request
        from kho import xac_thuc
        kho = xac_thuc.doc_token('kho')
    except Exception:  # noqa: BLE001 — không phải Windows / thiếu thư viện kho: không so
        return True
    if kho is None:
        return True
    kho.refresh(Request())
    return _email(kho.token) == _email(creds.token)


def main(argv=None):
    p = argparse.ArgumentParser(prog='python trung_tam/trien_khai/dang_nhap_drive.py',
                                description='Đăng nhập Drive (tài khoản kho, drive.file) cho sao lưu của máy chủ trung tâm')
    p.add_argument('may', help='<người>@<máy> sudo được không cần mật khẩu (máy Oracle: ubuntu@<IP>)')
    p.add_argument('--khoa', required=True, help='file khóa SSH riêng')
    p.add_argument('--client', default=str(cau_hinh.tep_env().parent / 'google_client.json'), help='file OAuth client (Desktop app)')
    p.add_argument('--tai-khoan-khac', action='store_true', help='không bắt Gmail đã chọn phải trùng Gmail kho của máy này')
    a = p.parse_args(argv)
    from google_auth_oauthlib.flow import InstalledAppFlow
    print('Trình duyệt sẽ mở trang Google — chọn Gmail KHO, đồng ý cho app tạo / sửa file của chính nó trên Drive.')
    creds = InstalledAppFlow.from_client_secrets_file(a.client, PHAM_VI).run_local_server(
        port=0, access_type='offline', prompt='consent', open_browser=True)
    if not creds.refresh_token:
        sys.exit('Google không trả refresh token — chạy lại')
    if not a.tai_khoan_khac and not cung_tai_khoan_kho(creds):
        # KHÔNG thu hồi token vừa cấp: cùng client OAuth với kho, Google thu hồi cả quyền đã cấp cho client đó → token làm việc của
        # máy này (kho.xac_thuc, vai 'nguoi') cũng chết theo. Token chỉ nằm trong bộ nhớ, thoát là mất.
        sys.exit('Dừng: Gmail vừa chọn không phải Gmail kho của máy này — chạy lại và chọn đúng Gmail kho (không gửi gì lên máy chủ)')
    noi_dung = json.dumps(json.loads(creds.to_json()), ensure_ascii=False)
    subprocess.run(['ssh', '-i', a.khoa, '-o', 'BatchMode=yes', a.may,
                    f"sudo sh -c 'umask 077; cat > {DICH}.tmp && mv {DICH}.tmp {DICH}'"],
                   input=noi_dung.encode('utf-8'), check=True)
    print(f'Đã ghi token vào {DICH} trên {a.may}. Thử: ssh … sudo banin-van-hanh sao-luu')


if __name__ == '__main__':
    main()
