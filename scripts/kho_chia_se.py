"""
Chia sẻ thư mục kho cho Gmail từng người — chỉ máy quản trị, chạy bằng token kho (đăng nhập trước: kho_dang_nhap.py --kho).
Chia theo thư mục địa bàn <tinh>/<phuong> (hoặc thư mục dùng chung như templates, chuan); không chia cả gốc, không có chia sẻ
công khai. Người được chia sẻ thấy địa bàn đó trong app sau khi đăng nhập Gmail của mình.

  python -X utf8 scripts/kho_chia_se.py --tao "Bắc Ninh/Cẩm Lý" _he_thong templates chuan # tạo / nhận thư mục, gắn thuộc tính
  python -X utf8 scripts/kho_chia_se.py --them-nguoi ten@gmail.com "Bắc Ninh/Cẩm Lý"     # trọn gói cho một người làm (dưới)
  python -X utf8 scripts/kho_chia_se.py --liet-ke bac_ninh/viet_yen
  python -X utf8 scripts/kho_chia_se.py --cap bac_ninh/viet_yen ten@gmail.com              # quyền sửa (writer)
  python -X utf8 scripts/kho_chia_se.py --cap bac_ninh/viet_yen ten@gmail.com --vai reader # chỉ xem
  python -X utf8 scripts/kho_chia_se.py --thu bac_ninh/viet_yen ten@gmail.com              # bỏ quyền
Thư mục địa bàn và thư mục dùng chung phải tạo bằng --tao (hoặc chạy --tao lên thư mục đã tạo tay trên web): lệnh gắn thuộc tính
để người chỉ được chia sẻ thư mục đó vẫn tìm thấy nó (họ không thấy thư mục gốc). Gõ tên có dấu ("Bắc Ninh/Cẩm Lý"): đường dẫn
trong app là bản không dấu (bac_ninh/cam_ly, như data/), còn trên Drive thư mục mang đúng tên có dấu — chưa có thì tạo tên đó,
đã có với tên khác thì đổi theo. Gõ không dấu thì giữ nguyên tên đang có trên Drive. Mọi lệnh dưới nhận cả hai cách gõ. --them-nguoi cấp trọn gói: sửa các địa bàn được giao và _he_thong (khóa, nhật ký, số liệu
dung lượng), xem templates và chuan.
Trước khi bỏ quyền một người nghỉ: chạy kho_nhan_so_huu.py để file họ tạo đã về kho.
Trang Quản trị kho của giao diện (chế độ kho, máy quản trị) làm được --liet-ke, --them-nguoi, --thu bằng cùng các hàm kho/chia_se.py,
và tạo + chia sẻ địa bàn theo yêu cầu thành viên gửi từ hộp Thêm địa bàn (kho/yeu_cau.py loại 'dia_ban') — không cần chạy --tao / --them-nguoi tay.
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from kho import chia_se, mo_kho  # noqa: E402
from kho.kho import tach_ten_hien_thi  # noqa: E402
from kho.loi import KhoLoi  # noqa: E402

OK, WARN, ERR = '✓', '⚠', '✗'
TEN_VAI = chia_se.TEN_VAI


def _logic(ten):
    """Thư mục gõ có dấu ("Bắc Ninh/Cẩm Lý") hay không dấu (bac_ninh/cam_ly) đều ra đường dẫn logic không dấu."""
    return tach_ten_hien_thi(ten)[0] if ten else ten


def _in(ds):
    for q in ds:
        print(f'   {q["email"] or q["loai"]}: {TEN_VAI.get(q["vai"], q["vai"])}' + (' (chờ nhận sở hữu)' if q['cho_nhan'] else ''))


def main(argv=None, kho=None):
    p = argparse.ArgumentParser(description='Chia sẻ thư mục kho theo địa bàn (chỉ quản trị, token kho)')
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument('--tao', nargs='+', metavar='THU_MUC',
                   help='tạo (hoặc nhận thư mục tạo tay) địa bàn <tinh>/<phuong> hay _he_thong / templates / chuan / _thu_nghiem, gắn thuộc tính')
    g.add_argument('--them-nguoi', nargs='+', metavar='EMAIL_ROI_DIA_BAN',
                   help='EMAIL DIA_BAN [DIA_BAN ...]: sửa các địa bàn và _he_thong, xem templates và chuan')
    g.add_argument('--liet-ke', metavar='THU_MUC', help='ai đang có quyền với thư mục (ví dụ bac_ninh/viet_yen)')
    g.add_argument('--cap', nargs=2, metavar=('THU_MUC', 'EMAIL'), help='cấp quyền cho Gmail')
    g.add_argument('--thu', nargs=2, metavar=('THU_MUC', 'EMAIL'), help='bỏ quyền của Gmail')
    p.add_argument('--vai', choices=chia_se.VAI_TRO, default='writer', help='với --cap: writer (sửa, mặc định), commenter, reader')
    p.add_argument('--gui-thu', action='store_true', help='với --cap: Google gửi thư báo cho người được chia sẻ')
    a = p.parse_args(argv)
    try:
        kho = kho or mo_kho('kho')
        if a.tao:
            for ten in a.tao:
                t = kho.dam_bao_diem_vao(*tach_ten_hien_thi(ten))
                print(f'{OK} Thư mục {t.duong_dan} ("{t.ten_drive}" trên Drive) sẵn sàng để chia sẻ (ID {t.id})')
        elif a.them_nguoi:
            if len(a.them_nguoi) < 2:
                raise ValueError('--them-nguoi cần EMAIL rồi ít nhất một địa bàn <tinh>/<phuong>')
            email = a.them_nguoi[0]
            for p, vai in chia_se.them_nguoi(kho, email, [_logic(x) for x in a.them_nguoi[1:]]):
                print(f'{OK} {email}: {TEN_VAI[vai]} {p}')
            print(f'{WARN} App Google đang ở chế độ Testing: thêm {email} vào Test users (Google Auth Platform → Audience) trước khi '
                  'người đó đăng nhập; token hết hạn sau 7 ngày thì đăng nhập lại')
        elif a.liet_ke:
            print(f'{OK} Quyền với {_logic(a.liet_ke)}:')
            _in(chia_se.liet_ke_quyen(kho, _logic(a.liet_ke)))
        elif a.cap:
            ds = chia_se.cap_quyen(kho, _logic(a.cap[0]), a.cap[1], a.vai, gui_thu=a.gui_thu)
            print(f'{OK} Đã cấp quyền {TEN_VAI[a.vai]} {_logic(a.cap[0])} cho {a.cap[1]}; hiện có:')
            _in(ds)
        else:
            p = _logic(a.thu[0])
            co = chia_se.thu_quyen(kho, p, a.thu[1])
            print(f'{OK} Đã bỏ quyền của {a.thu[1]} với {p}' if co else f'{OK} {a.thu[1]} vốn không có quyền riêng với {p}')
        return 0
    except (KhoLoi, ValueError) as e:
        print(f'{ERR} {e}')
        return 1


if __name__ == '__main__':
    sys.exit(main())
