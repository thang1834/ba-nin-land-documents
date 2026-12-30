"""
Đăng nhập tài khoản kho trên máy quản trị (scripts/kho/xac_thuc.py). Trình duyệt mở trang Google, người dùng tự gõ mật khẩu ở đó; token
lưu mã hóa (DPAPI) trong .secrets/, chỉ dùng được trên đúng máy và tài khoản Windows này.

  python -X utf8 scripts/kho_dang_nhap.py --kho                # đăng nhập tài khoản kho (config.STORE_EMAIL_DEFAULT)
  python -X utf8 scripts/kho_dang_nhap.py --kho --trang-thai   # đang đăng nhập Gmail nào, dung lượng
  python -X utf8 scripts/kho_dang_nhap.py --kho --dang-xuat    # bỏ token trên máy này
  python -X utf8 scripts/kho_dang_nhap.py --kho --thu-hoi      # báo Google thu hồi token rồi bỏ (mất máy, lộ token)

Để cấp quyền Drive cho máy chủ trung tâm: trung_tam/trien_khai/dang_nhap_drive.py chỉ gửi token lên máy chủ khi Gmail vừa chọn trùng Gmail
đã đăng nhập ở đây. Đăng nhập Gmail từng người (chế độ kho Drive) đã gỡ 22/11/2026 — docs/kho-drive.md.

Cần trước: .secrets/google_client.json (OAuth client "Desktop" của Cloud project tài khoản kho). Lần đầu Google hiện "chưa xác minh ứng
dụng này": bấm Nâng cao → Đi tới ứng dụng (app riêng của nhóm, không qua xét duyệt của Google).

Bản Rust cùng việc (01/12/2026, mặc định tắt): `banin kho-dang-nhap` cùng tham số, dòng in, mã thoát, nội dung token; bật bằng
BANIN_LENH_RUST=kho-dang-nhap + BANIN_LENH_RUST_TEP (scripts/lenh_rust.py) — main() chạy bản Rust, nhường (mã 75: không phải Windows, file
client / token dạng lạ, --trang-thai lỗi ngoài StoreError, --thu-hoi mất mạng) thì chạy tiếp bản này.
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config  # noqa: E402
from kho import xac_thuc  # noqa: E402
from kho.drive_rest import DriveRest  # noqa: E402
from kho.loi import StoreError  # noqa: E402

OK, WARN, ERR = '✓', '⚠', '✗'


def sign_in():
    vault_email = config.vault_email()
    if not vault_email:
        print(f'{ERR} Chưa có Gmail tài khoản kho (config.STORE_EMAIL_DEFAULT hoặc biến GTDD_KHO_EMAIL)')
        return 1
    creds = xac_thuc.browser_sign_in(email_hint=vault_email)
    email = DriveRest(xac_thuc.session_from_creds(creds)).about(fields='user(emailAddress)')['user']['emailAddress']
    if email.casefold() != vault_email.casefold():
        print(f'{ERR} Vừa đăng nhập {email}, không phải tài khoản kho {vault_email} — KHÔNG lưu token. Chạy lại và chọn đúng tài khoản.')
        return 1
    print(f'{OK} Đã đăng nhập {email} (tài khoản kho); token mã hóa ở {xac_thuc.save_token(creds).name}')
    return 0


def show_status():
    if not xac_thuc.has_token():
        print(f'{WARN} Máy này chưa đăng nhập tài khoản kho')
        return 1
    account = DriveRest(xac_thuc.http_session()).about(fields='user(emailAddress),storageQuota')
    quota = account.get('storageQuota') or {}
    used, limit = (f'{int(quota[key]) / 1024 ** 3:.1f} GB' if quota.get(key) else 'không giới hạn' for key in ('usage', 'limit'))
    print(f'{OK} Tài khoản kho: {account["user"]["emailAddress"]} — đã dùng {used} / {limit}')
    return 0


def _external_error_message(error):
    """External (non-StoreError) error (Google library / network) → Vietnamese sentence for the '✗' line: user pressed Cancel /
    denied on the Google page (oauthlib AccessDeniedError, error=access_denied), unticked Drive / Sheets scope (oauthlib
    Warning 'Scope has changed'); anything else — network lost while exchanging the code, busy port… — names the error."""
    message = str(error)
    if type(error).__name__ == 'AccessDeniedError' or 'access_denied' in message:
        return 'Bạn đã bấm Hủy / không cho phép trên trang Google — chạy lại lệnh và chọn Cho phép'
    if 'Scope has changed' in message:
        return 'Chưa tích đủ quyền Drive và Sheets trên trang Google — chạy lại lệnh và tích đủ các ô quyền'
    return f'Lỗi {type(error).__name__} ({message}) — kiểm mạng rồi chạy lại lệnh'


def main(argv=None):
    argv = sys.argv[1:] if argv is None else list(argv)
    import lenh_rust                    # BANIN_LENH_RUST có kho-dang-nhap: `banin kho-dang-nhap` (nhường mã 75 → bản này)
    code = lenh_rust.run_command('kho-dang-nhap', argv, Path(__file__).resolve().parents[1])
    if code is not None:
        return code
    parser = argparse.ArgumentParser(description='Đăng nhập Google tài khoản kho (máy quản trị)')
    parser.add_argument('--kho', dest='vault', action='store_true', required=True, help='làm với token TÀI KHOẢN KHO (máy quản trị) — bắt buộc')
    group = parser.add_mutually_exclusive_group()
    group.add_argument('--trang-thai', dest='show_status', action='store_true', help='đang đăng nhập Gmail nào, dung lượng')
    group.add_argument('--dang-xuat', dest='sign_out', action='store_true', help='bỏ token trên máy này (không báo Google)')
    group.add_argument('--thu-hoi', dest='revoke', action='store_true', help='báo Google thu hồi token rồi bỏ token trên máy')
    args = parser.parse_args(argv)
    try:
        if args.show_status:
            return show_status()
        if args.sign_out:
            print(f'{OK} Đã bỏ token trên máy này' if xac_thuc.sign_out() else f'{WARN} Máy này chưa đăng nhập')
            return 0
        if args.revoke:
            print(f'{OK} Google đã thu hồi token, đã bỏ token trên máy' if xac_thuc.revoke() else f'{WARN} Máy này chưa đăng nhập')
            return 0
        return sign_in()
    except StoreError as error:
        print(f'{ERR} {error}')
        return 1
    except Exception as error:  # noqa: BLE001 — external error: one ✗ line instead of a traceback
        print(f'{ERR} {_external_error_message(error)}')
        return 1


if __name__ == '__main__':
    sys.exit(main())
