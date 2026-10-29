"""
Đăng nhập Google cho kho dữ liệu chung (scripts/kho/). Trình duyệt mở trang Google, người dùng tự gõ mật khẩu ở đó; token lưu
mã hóa (DPAPI) trong .secrets/, chỉ dùng được trên đúng máy và tài khoản Windows này.

  python -X utf8 scripts/kho_dang_nhap.py                 # đăng nhập Gmail CỦA BẠN (mỗi người, mỗi máy một lần)
  python -X utf8 scripts/kho_dang_nhap.py --kho           # chỉ máy quản trị: đăng nhập tài khoản kho (config.KHO_EMAIL_MAC_DINH)
  python -X utf8 scripts/kho_dang_nhap.py --trang-thai    # như mục [0] Kho của Bước 0: đăng nhập ai, được chia sẻ địa bàn nào,
                                                          #   dung lượng, file chờ chuyển sở hữu
  python -X utf8 scripts/kho_dang_nhap.py --dang-xuat     # bỏ token trên máy này
  python -X utf8 scripts/kho_dang_nhap.py --thu-hoi       # báo Google thu hồi token rồi bỏ (mất máy, lộ token)
Thêm --kho vào ba lệnh cuối để làm với token kho thay cho token của bạn.

Cần trước: .secrets/google_client.json (OAuth client "Desktop" của Cloud project tài khoản kho — chép một lần vào bản đóng gói).
Gmail kho và ID thư mục gốc có sẵn trong config.py. Mỗi người thấy màn hình "Google chưa xác minh ứng dụng này" ở lần đầu:
bấm Nâng cao → Đi tới ứng dụng (app riêng của nhóm, không qua xét duyệt của Google).
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config  # noqa: E402
from kho import dung_luong, kiem_tra, ten_may, xac_thuc  # noqa: E402
from kho.drive_rest import DriveRest  # noqa: E402
from kho.kho import Kho, NguoiLam  # noqa: E402
from kho.loi import KhoLoi  # noqa: E402

OK, WARN, ERR = '✓', '⚠', '✗'


def _goc():
    return config.kho_goc_id()


def dang_nhap(vai):
    kho_email = config.kho_email()
    if vai == 'kho' and not kho_email:
        print(f'{ERR} Chưa có Gmail tài khoản kho (config.KHO_EMAIL_MAC_DINH hoặc biến GTDD_KHO_EMAIL)')
        return 1
    creds = xac_thuc.dang_nhap_trinh_duyet(email_goi_y=kho_email if vai == 'kho' else None)
    dr = DriveRest(xac_thuc.phien_tu_creds(creds))
    email = dr.about(fields='user(emailAddress)')['user']['emailAddress']
    if vai == 'kho' and email.casefold() != kho_email.casefold():
        print(f'{ERR} Vừa đăng nhập {email}, không phải tài khoản kho {kho_email} — KHÔNG lưu token. Chạy lại và chọn đúng tài khoản.')
        return 1
    if vai == 'nguoi' and kho_email and email.casefold() == kho_email.casefold():
        print(f'{ERR} {email} là tài khoản kho — mỗi người đăng nhập bằng Gmail của mình để lịch sử ghi đúng người làm. '
              'Máy quản trị đăng nhập tài khoản kho bằng --kho.')
        return 1
    noi = xac_thuc.luu_token(creds, vai)
    print(f'{OK} Đã đăng nhập {email} ({"tài khoản kho" if vai == "kho" else "người làm trên máy này"}); token mã hóa ở {noi.name}')
    if vai == 'kho':
        ket_qua = [kiem_tra.kiem_quyen_goc(dr, _goc())]
    else:
        ket_qua = kiem_tra.kiem_dia_ban(Kho(dr, _goc(), kho_email, NguoiLam(may=ten_may(), email=email)))
    for ky_hieu, cau in ket_qua:
        print(f'{ky_hieu} {cau}')
    return 0


def trang_thai(vai):
    """Vai người: đủ mục [0] Kho của Bước 0. Vai kho: tài khoản kho, dung lượng kho, quyền với thư mục gốc."""
    muc = []

    def report(level, msg):
        print(f'{level} {msg}')
        muc.append(level)

    if vai == 'nguoi':
        kiem_tra.kiem_kho(report, bat_buoc=True, dia_ban=config.DIA_BAN)
        return 1 if ERR in muc else 0
    if not xac_thuc.co_token('kho'):
        print(f'{WARN} Máy này chưa đăng nhập tài khoản kho')
        return 1
    dr = DriveRest(xac_thuc.phien_http('kho'))
    dl = dung_luong.doc(dr)
    report(OK, f'Tài khoản kho: {dl.email}')
    report(*dung_luong.danh_gia_kho(dl))
    report(*kiem_tra.kiem_quyen_goc(dr, _goc()))
    return 1 if ERR in muc else 0


def _cau_loi_ngoai(e):
    """Lỗi ngoài KhoLoi (thư viện Google / mạng) → câu tiếng Việt cho dòng '✗' (thanh bên giao diện hiện đúng dòng này): bấm Hủy / không
    cho phép trên trang Google (oauthlib AccessDeniedError, error=access_denied), bỏ tích quyền Drive / Sheets (oauthlib Warning
    'Scope has changed'), còn lại — mất mạng lúc đổi mã, cổng bận… — nêu tên lỗi kèm cách làm."""
    s = str(e)
    if type(e).__name__ == 'AccessDeniedError' or 'access_denied' in s:
        return 'Bạn đã bấm Hủy / không cho phép trên trang Google — bấm Đăng nhập Google lại và chọn Cho phép'
    if 'Scope has changed' in s:
        return 'Chưa tích đủ quyền Drive và Sheets trên trang Google — bấm Đăng nhập Google lại và tích đủ các ô quyền'
    return (f'Lỗi {type(e).__name__} ({s}) — kiểm mạng rồi làm lại (bấm Đăng nhập Google lại); vẫn lỗi thì gửi nguyên dòng này cho '
            'quản trị')


def main(argv=None):
    p = argparse.ArgumentParser(description='Đăng nhập Google cho kho dữ liệu chung (Drive + Sheets)')
    p.add_argument('--kho', action='store_true', help='làm với token TÀI KHOẢN KHO (chỉ máy quản trị) thay cho Gmail của bạn')
    g = p.add_mutually_exclusive_group()
    g.add_argument('--trang-thai', action='store_true', help='đăng nhập ai, được chia sẻ địa bàn nào, dung lượng, file chờ chuyển sở hữu')
    g.add_argument('--dang-xuat', action='store_true', help='bỏ token trên máy này (không báo Google)')
    g.add_argument('--thu-hoi', action='store_true', help='báo Google thu hồi token rồi bỏ token trên máy')
    a = p.parse_args(argv)
    vai = 'kho' if a.kho else 'nguoi'
    try:
        if a.trang_thai:
            return trang_thai(vai)
        if a.dang_xuat:
            print(f'{OK} Đã bỏ token trên máy này' if xac_thuc.dang_xuat(vai) else f'{WARN} Máy này chưa đăng nhập')
            return 0
        if a.thu_hoi:
            print(f'{OK} Google đã thu hồi token, đã bỏ token trên máy' if xac_thuc.thu_hoi(vai) else f'{WARN} Máy này chưa đăng nhập')
            return 0
        return dang_nhap(vai)
    except KhoLoi as e:
        print(f'{ERR} {e}')
        return 1
    except Exception as e:  # noqa: BLE001 — lỗi ngoài KhoLoi: một dòng ✗ thay cho traceback
        print(f'{ERR} {_cau_loi_ngoai(e)}')
        return 1


if __name__ == '__main__':
    sys.exit(main())
