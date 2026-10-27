"""
Kéo dữ liệu trên kho Drive về máy (lùi về chạy trên máy với KHO_BACKEND=local, hoặc giữ bản sao ngoại tuyến — kế hoạch §9): cả cây
địa bàn cùng chuan/ và templates/excel/ về data/ (hoặc thư mục --dich); Google Sheet xuất xlsx, bảng rà soát tô lại ô vàng / màu hàng
theo cột ẩn của máy. Mặc định CHẠY THỬ: chỉ so rồi báo sẽ làm gì; --xac-nhan mới tải. Không ghi đè file trên máy đã sửa hay có sẵn từ
trước (chỉ báo); chạy lại chỉ tải phần trên kho mới đổi.

  python -X utf8 scripts/kho_keo_ve.py                                           # chạy thử mọi địa bàn Gmail này được chia sẻ
  python -X utf8 scripts/kho_keo_ve.py --dia-ban bac_ninh/viet_yen --xac-nhan    # một địa bàn về data/ (lặp lại --dia-ban cho nhiều)
  python -X utf8 scripts/kho_keo_ve.py --dia-ban bac_ninh/viet_yen --dich D:\\kho_sao --xac-nhan   # về thư mục khác
  (--vai kho: tài khoản kho ở máy quản trị, mặc định Gmail đang đăng nhập máy này; --khong-chung; --luong N, mặc định 4)

Bỏ phần chỉ kho dùng: _goc_xlsx/, _xlsx_cu/, _tam/, _xung_dot/, Sheet <tên>_xem, bảng TRANG_THAI (xem scripts/kho/chuyen.py).
Báo cáo: data/_he_thong/keo_ve/BAO_CAO_<giờ>.md/.json; dấu các lần kéo (để chạy lại không báo nhầm): <đích>/_he_thong/keo_ve/da_keo.json.
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config  # noqa: E402
from kho import chuyen, mo_kho  # noqa: E402
from kho.kho import tach_ten_hien_thi  # noqa: E402
from kho.loi import KhoLoi  # noqa: E402

OK, WARN, ERR = '✓', '⚠', '✗'
HIEN_TOI_DA = 20


def main(argv=None, kho=None, tao_kho=None):
    p = argparse.ArgumentParser(description='Kéo dữ liệu trên kho Drive về máy')
    p.add_argument('--dia-ban', action='append', metavar='TINH/PHUONG',
                   help='địa bàn cần kéo, lặp lại cho nhiều (mặc định: mọi địa bàn Gmail đang đăng nhập được chia sẻ)')
    p.add_argument('--dich', metavar='THU_MUC', help='thư mục đích thay cho data/ của dự án (cây con giống data/)')
    p.add_argument('--vai', choices=('nguoi', 'kho'), default='nguoi', help='tài khoản: Gmail đang đăng nhập (mặc định) hoặc kho')
    p.add_argument('--khong-chung', action='store_true', help='không kéo chuan/ và templates/excel/')
    p.add_argument('--xac-nhan', action='store_true', help='tải về thật (mặc định chỉ chạy thử)')
    p.add_argument('--luong', type=int, default=4, help='số luồng tải về song song (mặc định 4)')
    a = p.parse_args(argv)
    goc_dich = Path(a.dich) if a.dich else Path(config.DATA_ROOT) / 'data'
    try:
        k = kho or mo_kho(a.vai, 'keo_ve')
        co = {t.duong_dan for t in k.liet_ke_dia_ban()}          # người trong nhóm không thấy thư mục tỉnh: tìm địa bàn theo thuộc tính
        dia_ban = [tach_ten_hien_thi(x)[0] for x in a.dia_ban] if a.dia_ban else sorted(co)
        if not dia_ban:
            raise KhoLoi(f'{k.ai.email} chưa được chia sẻ địa bàn nào trên kho')
        thieu = [db for db in dia_ban if db not in co]
        if thieu:
            raise KhoLoi(f'Không thấy trên kho (chưa có, hoặc {k.ai.email} chưa được chia sẻ): {", ".join(thieu)}')
        cay = chuyen.cay_can(dia_ban, not a.khong_chung)
        print(f'Kéo về {goc_dich}{"" if a.xac_nhan else " — CHẠY THỬ (thêm --xac-nhan để tải về thật)"}: {", ".join(cay)}')
        da_keo = chuyen.doc_da_keo(goc_dich)
        viec = chuyen.ke_hoach_ve(chuyen.liet_ke_kho(k, cay), goc_dich, da_keo)
        tt = chuyen.tom_tat(viec)
        print(f'   {tt["so_file"]} file trên kho:')
        for lam in (chuyen.TAI_VE, chuyen.DA_CO, chuyen.KHAC):
            if tt['dem'].get(lam):
                print(f'     {chuyen.TEN_LAM[lam]}: {tt["dem"][lam]}')
        if tt['byte_can_lam']:
            print(f'     dung lượng cần tải: {chuyen.co(tt["byte_can_lam"])}')
        if a.xac_nhan and tt['dem'].get(chuyen.TAI_VE):
            print('Đang tải về…')
            chuyen.keo_ve(k, viec, goc_dich, da_keo, luong=a.luong, tao_kho=tao_kho or (lambda: mo_kho(a.vai, 'keo_ve')))
            tt = chuyen.tom_tat(viec)                            # cả file trên máy vừa đổi trong lúc kéo (giữ bản trên máy)
        for x in tt['khac'][:HIEN_TOI_DA]:
            print(f'{WARN} {x["p"]}: {x["ly_do"]}')
        if len(tt['khac']) > HIEN_TOI_DA:
            print(f'{WARN} … và {len(tt["khac"]) - HIEN_TOI_DA} file nữa (xem báo cáo)')
        _, tm = chuyen.ghi_bao_cao(config.HE_THONG_DIR / 'keo_ve', 've', not a.xac_nhan, cay, tt)
        for x in tt['loi'][:HIEN_TOI_DA]:
            print(f'{ERR} {x["p"]}: {x["loi"]}')
        print(f'Báo cáo: {tm}')
        if a.xac_nhan and not tt['loi']:
            print(f'{OK} Đã có trên máy mọi file của kho' + (f' — trừ {len(tt["khac"])} file giữ bản trên máy' if tt['khac'] else ''))
        return 1 if tt['loi'] else 0
    except (KhoLoi, ValueError) as e:
        print(f'{ERR} {e}')
        return 1


if __name__ == '__main__':
    sys.exit(main())
