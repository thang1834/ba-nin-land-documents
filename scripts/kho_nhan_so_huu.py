"""
Việc của máy quản trị (token kho — đăng nhập trước: kho_dang_nhap.py --kho): nhận sở hữu mọi file người trong nhóm đã đề nghị
chuyển về kho, rồi ghi dung lượng kho vào _he_thong/dung_luong.json cho mọi máy đọc (người trong nhóm không xem được dung lượng
của tài khoản kho). Giai đoạn 2 sẽ đặt chạy định kỳ (Task Scheduler) và thêm dọn khóa hết hạn, làm các yêu cầu chỉ chủ sở hữu
làm được.

  python -X utf8 scripts/kho_nhan_so_huu.py               # nhận + ghi dung lượng
  python -X utf8 scripts/kho_nhan_so_huu.py --chi-xem     # liệt kê file chưa thuộc kho, không nhận
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from kho import dung_luong, mo_kho, so_huu  # noqa: E402
from kho.loi import KhoLoi  # noqa: E402

OK, WARN, ERR = '✓', '⚠', '✗'


def main(argv=None, kho=None):
    p = argparse.ArgumentParser(description='Máy quản trị: nhận sở hữu file về kho, ghi dung lượng kho')
    p.add_argument('--chi-xem', action='store_true', help='chỉ liệt kê file chưa thuộc kho (ai sở hữu, đã đề nghị chưa)')
    a = p.parse_args(argv)
    try:
        kho = kho or mo_kho('kho')
        if a.chi_xem:
            ds = so_huu.cho_chuyen(kho.dr, kho.ai.email)
            print(f'{OK} {len(ds)} file chưa thuộc kho')
            for f in ds:
                print(f'   {f["name"]} — {f["chu"]}, tạo {f["tao_luc"]}, ' + ('đã đề nghị' if f['quyen_id'] else 'CHƯA đề nghị'))
            return 0
        kq = so_huu.nhan_so_huu(kho.dr, kho.ai.email)
        print(f'{OK} Đã nhận sở hữu {len(kq.xong)} file')
        if kq.chua_de_nghi:
            print(f'{WARN} {len(kq.chua_de_nghi)} file chưa thuộc kho mà chủ chưa đề nghị chuyển (tải thẳng trên web?) — '
                  'app của người tạo sẽ đề nghị khi họ mở app; xem: --chi-xem')
        for fid, ly_do in kq.loi:
            print(f'{ERR} {fid}: {ly_do}')
        dl = dung_luong.doc(kho.dr)
        dung_luong.ghi_ban_ghi_kho(kho, dl)
        ky_hieu, cau = dung_luong.danh_gia_kho(dl)
        print(f'{ky_hieu} {cau} — đã ghi {dung_luong.BAN_GHI_KHO}')
        return 1 if kq.loi else 0
    except KhoLoi as e:
        print(f'{ERR} {e}')
        return 1


if __name__ == '__main__':
    sys.exit(main())
