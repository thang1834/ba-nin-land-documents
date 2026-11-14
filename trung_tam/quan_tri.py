"""Lệnh quản trị chạy trên máy chủ (không qua API — dùng khi chưa có ai đăng nhập được, ví dụ tạo admin đầu tiên).

python -m trung_tam.quan_tri them-nguoi --email ten@gmail.com [--ho-ten "…"] [--vai admin|nhan_vien]
    Thêm người (hoặc đổi họ tên / vai, mở khóa nếu đã có). Ghi nhật ký với người làm = trống (lệnh máy chủ)."""

import argparse
import sys

from sqlalchemy import select

from trung_tam import mo_hinh as M
from trung_tam import nhat_ky
from trung_tam.cau_hinh import CauHinh
from trung_tam.csdl import tao_engine, tao_nha_may

COT = ('email', 'ho_ten', 'vai', 'khoa')


def them_nguoi(phien, email, ho_ten='', vai='nhan_vien'):
    """→ (NguoiDung, đã có từ trước hay không). Đã có thì cập nhật họ tên (nếu truyền), vai, mở khóa; tăng phien_ban."""
    if vai not in M.VAI_NGUOI:
        raise SystemExit(f'Vai phải là một trong: {", ".join(M.VAI_NGUOI)}')
    email = email.strip().lower()
    nd = phien.execute(select(M.NguoiDung).where(M.NguoiDung.email == email).with_for_update()).scalar()
    if nd is None:
        nd = M.NguoiDung(email=email, ho_ten=ho_ten.strip(), vai=vai)
        phien.add(nd)
        phien.flush()
        nhat_ky.ghi(phien, None, 'them', 'nguoi_dung', nd.id, sau=nhat_ky.anh(nd, COT))
        return nd, False
    truoc = nhat_ky.anh(nd, COT)
    nd.ho_ten = ho_ten.strip() or nd.ho_ten
    nd.vai, nd.khoa, nd.phien_ban = vai, False, nd.phien_ban + 1
    phien.flush()
    nhat_ky.ghi(phien, None, 'sua', 'nguoi_dung', nd.id, truoc=truoc, sau=nhat_ky.anh(nd, COT))
    return nd, True


def main(argv=None):
    p = argparse.ArgumentParser(prog='python -m trung_tam.quan_tri', description='Lệnh quản trị máy chủ trung tâm')
    lenh = p.add_subparsers(dest='lenh', required=True)
    tn = lenh.add_parser('them-nguoi', help='thêm người dùng (hoặc đổi vai / mở khóa người đã có)')
    tn.add_argument('--email', required=True, help='Gmail người dùng đăng nhập')
    tn.add_argument('--ho-ten', default='', help='họ tên hiển thị (để trống thì lấy tên Google lúc đăng nhập đầu)')
    tn.add_argument('--vai', default='nhan_vien', choices=M.VAI_NGUOI, help='admin hoặc nhan_vien (mặc định)')
    a = p.parse_args(argv)
    engine = tao_engine(CauHinh.tu_moi_truong().db_url)
    with tao_nha_may(engine).begin() as phien:
        nd, da_co = them_nguoi(phien, a.email, a.ho_ten, a.vai)
        print(f'{"Đã cập nhật" if da_co else "Đã thêm"} {nd.email} (vai {nd.vai})')
    engine.dispose()
    return 0


if __name__ == '__main__':
    sys.exit(main())
