"""Cấp cho máy chủ trung tâm quyền ghi bản sao lưu lên Drive của tài khoản kho — chạy ở máy quản trị (docs/quan-tri-may-chu.md mục 3).

python trung_tam/trien_khai/dang_nhap_drive.py <người>@<máy> --khoa <khóa SSH> [--client <file OAuth client>]

Mở trình duyệt đăng nhập Google (chọn đúng Gmail KHO) với phạm vi drive.file — máy chủ chỉ thấy và sửa được file chính nó tạo (thư mục
"Bá Nin — sao lưu máy chủ"), không đọc được phần còn lại của kho. Token đi thẳng qua ssh vào /etc/banin/sao_luu_drive.json (root, 600),
không ghi ra đĩa máy này, không in ra màn hình. Chạy lại để thay token (đổi tài khoản, token bị thu hồi). Client OAuth mặc định là
.secrets/google_client.json (loại Desktop app, cùng client của kho)."""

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


def main(argv=None):
    p = argparse.ArgumentParser(prog='python trung_tam/trien_khai/dang_nhap_drive.py',
                                description='Đăng nhập Drive (tài khoản kho, drive.file) cho sao lưu của máy chủ trung tâm')
    p.add_argument('may', help='<người>@<máy> sudo được không cần mật khẩu (máy Oracle: ubuntu@<IP>)')
    p.add_argument('--khoa', required=True, help='file khóa SSH riêng')
    p.add_argument('--client', default=str(cau_hinh.tep_env().parent / 'google_client.json'), help='file OAuth client (Desktop app)')
    a = p.parse_args(argv)
    from google_auth_oauthlib.flow import InstalledAppFlow
    print('Trình duyệt sẽ mở trang Google — chọn Gmail KHO, đồng ý cho app tạo / sửa file của chính nó trên Drive.')
    creds = InstalledAppFlow.from_client_secrets_file(a.client, PHAM_VI).run_local_server(
        port=0, access_type='offline', prompt='consent', open_browser=True)
    if not creds.refresh_token:
        sys.exit('Google không trả refresh token — chạy lại')
    noi_dung = json.dumps(json.loads(creds.to_json()), ensure_ascii=False)
    subprocess.run(['ssh', '-i', a.khoa, '-o', 'BatchMode=yes', a.may,
                    f"sudo sh -c 'umask 077; cat > {DICH}.tmp && mv {DICH}.tmp {DICH}'"],
                   input=noi_dung.encode('utf-8'), check=True)
    print(f'Đã ghi token vào {DICH} trên {a.may}. Thử: ssh … sudo banin-van-hanh sao-luu')


if __name__ == '__main__':
    main()
