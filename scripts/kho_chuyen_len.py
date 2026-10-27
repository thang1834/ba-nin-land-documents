"""
Chuyển dữ liệu data/ trên máy lên kho Drive (kế hoạch §9, giai đoạn 6) — chạy ở máy quản trị bằng tài khoản kho (đăng nhập trước:
kho_dang_nhap.py --kho), nên mọi file thuộc kho ngay. Mặc định CHẠY THỬ: chỉ so trên máy với kho rồi báo sẽ làm gì; --xac-nhan mới
tải lên. Chạy lại được: file đã có cùng nội dung bỏ qua, bị ngắt thì làm tiếp phần còn thiếu; không ghi đè gì đã có trên kho.

  python -X utf8 scripts/kho_chuyen_len.py                                       # chạy thử mọi địa bàn trong data/ + chuan, mẫu báo cáo
  python -X utf8 scripts/kho_chuyen_len.py --dia-ban bac_ninh/viet_yen           # một địa bàn (lặp lại --dia-ban cho nhiều)
  python -X utf8 scripts/kho_chuyen_len.py --dia-ban bac_ninh/viet_yen --xac-nhan
  (--khong-chung: không đưa data/chuan/ và data/templates/excel/; --luong N: số luồng tải lên và tạo thư mục, mặc định 8)

Thư mục còn thiếu tạo theo từng tầng, các thư mục cùng tầng song song; file vừa liệt kê thấy chưa có trên kho tải lên thẳng, không dò lại
từng file (27/10/2026: Việt Yên 1.038 file / 96 thư mục mất 28 phút khi tạo thư mục lần lượt và dò từng file).

Đưa gì, thành gì (bảng nào thành Google Sheet, bản xlsx gốc ở _goc_xlsx/): xem scripts/kho/chuyen.py. Địa bàn phải có sẵn trên kho
(quản trị tạo: kho_chia_se.py --tao "<Tỉnh>/<Phường>"). Báo cáo: data/_he_thong/chuyen_kho/BAO_CAO_<giờ>.md/.json (số file, dung
lượng, file không ghi đè, số dòng bảng trên máy so với Google Sheet). Xong thì dựng lại bảng TRANG_THAI trên kho bằng tinh_trang.py
--dung-lai-chi-muc ở chế độ kho (lệnh in ở cuối). Bản trên máy giữ nguyên — xóa tay khi đã thí điểm xong (kế hoạch: giữ 14 ngày).
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config  # noqa: E402
from kho import chuyen, mo_kho  # noqa: E402
from kho.bang import mo_bang  # noqa: E402
from kho.kho import tach_ten_hien_thi  # noqa: E402
from kho.loi import KhoLoi  # noqa: E402

OK, WARN, ERR = '✓', '⚠', '✗'
HIEN_TOI_DA = 20                   # số dòng "không ghi đè" / lỗi in ra màn hình (đủ cả trong báo cáo)


def in_ke_hoach(tt, chay_thu):
    print(f'   Trên máy {chuyen.so_viec(tt)}:')
    for lam in (chuyen.TAI_LEN, chuyen.CHUYEN, chuyen.CHUYEN_LAI, chuyen.DA_CO, chuyen.KHAC):
        n = tt['dem'].get(lam)
        if n:
            print(f'     {chuyen.TEN_LAM[lam]}: {n}')
    if tt['byte_can_lam']:
        print(f'     dung lượng {"cần tải lên" if chay_thu else "đã chuyển"}: {chuyen.co(tt["byte_can_lam"])}')
    for x in tt['khac'][:HIEN_TOI_DA]:
        print(f'{WARN} {x["p"]}: {x["ly_do"]}')
    if len(tt['khac']) > HIEN_TOI_DA:
        print(f'{WARN} … và {len(tt["khac"]) - HIEN_TOI_DA} file nữa (xem báo cáo)')


def main(argv=None, kho=None, bang=None, tao_kho=None):
    p = argparse.ArgumentParser(description='Chuyển data/ trên máy lên kho Drive (máy quản trị, tài khoản kho)')
    p.add_argument('--dia-ban', action='append', metavar='TINH/PHUONG',
                   help='địa bàn cần chuyển, lặp lại cho nhiều (mặc định: mọi địa bàn trong data/)')
    p.add_argument('--khong-chung', action='store_true', help='không đưa data/chuan/ và data/templates/excel/')
    p.add_argument('--xac-nhan', action='store_true', help='tải lên thật (mặc định chỉ chạy thử)')
    p.add_argument('--luong', type=int, default=8, help='số luồng tải lên và tạo thư mục song song (mặc định 8)')
    a = p.parse_args(argv)
    goc_data = Path(config.DATA_ROOT) / 'data'
    try:
        dia_ban = [tach_ten_hien_thi(x)[0] for x in a.dia_ban] if a.dia_ban else config.liet_ke_dia_ban(config.DATA_ROOT)
        khong_co = [db for db in dia_ban if not (goc_data / db).is_dir()]
        if khong_co:
            raise ValueError(f'Không có trên máy: {", ".join(f"data/{x}" for x in khong_co)}')
        if not dia_ban:
            raise ValueError('data/ chưa có địa bàn nào để chuyển')
        k = kho or mo_kho('kho', chuyen.VIEC)
        if not k.kho_email or k.ai.email.casefold() != k.kho_email.casefold():
            raise KhoLoi(f'Chuyển dữ liệu chạy bằng tài khoản kho {k.kho_email} ở máy quản trị (đang đăng nhập {k.ai.email}) — '
                         'đăng nhập: kho_dang_nhap.py --kho')
        co = {t.duong_dan for t in k.liet_ke_dia_ban()}
        thieu = [db for db in dia_ban if db not in co]
        if thieu:
            raise KhoLoi(f'Chưa có trên kho: {", ".join(thieu)} — quản trị tạo trước: kho_chia_se.py --tao "<Tỉnh>/<Phường>"')
        cay = chuyen.cay_can(dia_ban, not a.khong_chung)
        print(f'Chuyển lên kho{"" if a.xac_nhan else " — CHẠY THỬ (thêm --xac-nhan để tải lên thật)"}: {", ".join(cay)}')
        viec = chuyen.quet_len(goc_data, dia_ban, None if a.khong_chung else Path(config.MAU_ROOT) / 'data')
        chuyen.ke_hoach_len(viec, chuyen.liet_ke_kho(k, cay))
        in_ke_hoach(chuyen.tom_tat(viec), True)
        if a.xac_nhan and any(v.lam in chuyen.LAM for v in viec):
            print('Đang chuyển…')
            chuyen.chuyen_len(k, bang or mo_bang(k), viec, luong=a.luong,
                              tao_kho=tao_kho or (lambda: mo_kho('kho', chuyen.VIEC)))
        tt = chuyen.tom_tat(viec)
        _, tm = chuyen.ghi_bao_cao(config.HE_THONG_DIR / 'chuyen_kho', 'len', not a.xac_nhan, cay, tt)
        for x in tt['loi'][:HIEN_TOI_DA]:
            print(f'{ERR} {x["p"]}: {x["loi"]}')
        print(f'Báo cáo: {tm}')
        if not a.xac_nhan:
            return 0
        if tt['khop_100']:
            print(f'{OK} Khớp 100 %: mọi file đã có trên kho, bảng khớp số dòng. Bước tiếp — dựng lại bảng TRANG_THAI của từng địa bàn:')
            for db in dia_ban:
                print(f"   $env:KHO_BACKEND='drive'; $env:GTDD_DIA_BAN='{db}'; python -X utf8 scripts/tinh_trang.py --dung-lai-chi-muc")
            return 0
        print(f'{ERR} Chưa khớp 100 % — xem báo cáo, xử lý file không ghi đè / lỗi rồi chạy lại')
        return 1
    except (KhoLoi, ValueError) as e:
        print(f'{ERR} {e}')
        return 1


if __name__ == '__main__':
    sys.exit(main())
