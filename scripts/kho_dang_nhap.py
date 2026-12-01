"""
Đăng nhập tài khoản kho trên máy quản trị (scripts/kho/xac_thuc.py). Trình duyệt mở trang Google, người dùng tự gõ mật khẩu ở đó; token
lưu mã hóa (DPAPI) trong .secrets/, chỉ dùng được trên đúng máy và tài khoản Windows này.

  python -X utf8 scripts/kho_dang_nhap.py --kho                # đăng nhập tài khoản kho (config.KHO_EMAIL_MAC_DINH)
  python -X utf8 scripts/kho_dang_nhap.py --kho --trang-thai   # đang đăng nhập Gmail nào, dung lượng
  python -X utf8 scripts/kho_dang_nhap.py --kho --dang-xuat    # bỏ token trên máy này
  python -X utf8 scripts/kho_dang_nhap.py --kho --thu-hoi      # báo Google thu hồi token rồi bỏ (mất máy, lộ token)

Để cấp quyền Drive cho máy chủ trung tâm: trung_tam/trien_khai/dang_nhap_drive.py chỉ gửi token lên máy chủ khi Gmail vừa chọn trùng Gmail
đã đăng nhập ở đây. Đăng nhập Gmail từng người (chế độ kho Drive) đã gỡ 22/11/2026 — docs/kho-drive.md.

Cần trước: .secrets/google_client.json (OAuth client "Desktop" của Cloud project tài khoản kho). Lần đầu Google hiện "chưa xác minh ứng
dụng này": bấm Nâng cao → Đi tới ứng dụng (app riêng của nhóm, không qua xét duyệt của Google).

Bản Rust cùng việc (01/12/2026, mặc định tắt): `banin kho-dang-nhap` cùng tham số, dòng in, mã thoát, nội dung token; bật bằng
BANIN_LENH_RUST=kho-dang-nhap + BANIN_LENH_RUST_TEP (scripts/lenh_rust.py) — main() chạy bản Rust, nhường (mã 75: không phải Windows, file
client / token dạng lạ, --trang-thai lỗi ngoài KhoLoi, --thu-hoi mất mạng) thì chạy tiếp bản này.
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config  # noqa: E402
from kho import xac_thuc  # noqa: E402
from kho.drive_rest import DriveRest  # noqa: E402
from kho.loi import KhoLoi  # noqa: E402

OK, WARN, ERR = '✓', '⚠', '✗'


def dang_nhap():
    kho_email = config.kho_email()
    if not kho_email:
        print(f'{ERR} Chưa có Gmail tài khoản kho (config.KHO_EMAIL_MAC_DINH hoặc biến GTDD_KHO_EMAIL)')
        return 1
    creds = xac_thuc.dang_nhap_trinh_duyet(email_goi_y=kho_email)
    email = DriveRest(xac_thuc.phien_tu_creds(creds)).about(fields='user(emailAddress)')['user']['emailAddress']
    if email.casefold() != kho_email.casefold():
        print(f'{ERR} Vừa đăng nhập {email}, không phải tài khoản kho {kho_email} — KHÔNG lưu token. Chạy lại và chọn đúng tài khoản.')
        return 1
    print(f'{OK} Đã đăng nhập {email} (tài khoản kho); token mã hóa ở {xac_thuc.luu_token(creds).name}')
    return 0


def trang_thai():
    if not xac_thuc.co_token():
        print(f'{WARN} Máy này chưa đăng nhập tài khoản kho')
        return 1
    d = DriveRest(xac_thuc.phien_http()).about(fields='user(emailAddress),storageQuota')
    q = d.get('storageQuota') or {}
    da_dung, toi_da = (f'{int(q[k]) / 1024 ** 3:.1f} GB' if q.get(k) else 'không giới hạn' for k in ('usage', 'limit'))
    print(f'{OK} Tài khoản kho: {d["user"]["emailAddress"]} — đã dùng {da_dung} / {toi_da}')
    return 0


def _cau_loi_ngoai(e):
    """Lỗi ngoài KhoLoi (thư viện Google / mạng) → câu tiếng Việt cho dòng '✗': bấm Hủy / không cho phép trên trang Google (oauthlib
    AccessDeniedError, error=access_denied), bỏ tích quyền Drive / Sheets (oauthlib Warning 'Scope has changed'), còn lại — mất mạng lúc
    đổi mã, cổng bận… — nêu tên lỗi kèm cách làm."""
    s = str(e)
    if type(e).__name__ == 'AccessDeniedError' or 'access_denied' in s:
        return 'Bạn đã bấm Hủy / không cho phép trên trang Google — chạy lại lệnh và chọn Cho phép'
    if 'Scope has changed' in s:
        return 'Chưa tích đủ quyền Drive và Sheets trên trang Google — chạy lại lệnh và tích đủ các ô quyền'
    return f'Lỗi {type(e).__name__} ({s}) — kiểm mạng rồi chạy lại lệnh'


def main(argv=None):
    argv = sys.argv[1:] if argv is None else list(argv)
    import lenh_rust                    # BANIN_LENH_RUST có kho-dang-nhap: `banin kho-dang-nhap` (nhường mã 75 → bản này)
    ma = lenh_rust.chay_lenh('kho-dang-nhap', argv, Path(__file__).resolve().parents[1])
    if ma is not None:
        return ma
    p = argparse.ArgumentParser(description='Đăng nhập Google tài khoản kho (máy quản trị)')
    p.add_argument('--kho', action='store_true', required=True, help='làm với token TÀI KHOẢN KHO (máy quản trị) — bắt buộc')
    g = p.add_mutually_exclusive_group()
    g.add_argument('--trang-thai', action='store_true', help='đang đăng nhập Gmail nào, dung lượng')
    g.add_argument('--dang-xuat', action='store_true', help='bỏ token trên máy này (không báo Google)')
    g.add_argument('--thu-hoi', action='store_true', help='báo Google thu hồi token rồi bỏ token trên máy')
    a = p.parse_args(argv)
    try:
        if a.trang_thai:
            return trang_thai()
        if a.dang_xuat:
            print(f'{OK} Đã bỏ token trên máy này' if xac_thuc.dang_xuat() else f'{WARN} Máy này chưa đăng nhập')
            return 0
        if a.thu_hoi:
            print(f'{OK} Google đã thu hồi token, đã bỏ token trên máy' if xac_thuc.thu_hoi() else f'{WARN} Máy này chưa đăng nhập')
            return 0
        return dang_nhap()
    except KhoLoi as e:
        print(f'{ERR} {e}')
        return 1
    except Exception as e:  # noqa: BLE001 — lỗi ngoài KhoLoi: một dòng ✗ thay cho traceback
        print(f'{ERR} {_cau_loi_ngoai(e)}')
        return 1


if __name__ == '__main__':
    sys.exit(main())
