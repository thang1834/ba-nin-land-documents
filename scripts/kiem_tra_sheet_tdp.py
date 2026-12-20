"""Kiểm tra khô (dry-run) file sheet TDP Việt Yên trước import / ánh xạ Drive — CLI máy quản trị (#1079).

Chỉ đọc .xlsx tại máy, không ghi DB/sheet/Drive. Mã thoát 0 = đạt (chỉ cảnh báo), 1 = có lỗi chặn.
Ví dụ Thiết Sơn: python -X utf8 scripts/kiem_tra_sheet_tdp.py TDP_Thiet_Son.xlsx --tdp "Thiết Sơn"
--tong-ky-vong 227 --ky-vong-to 328=112,329=10,330=81,331=24
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))   # gốc repo
from trung_tam.kiem_tra_sheet_tdp import kiem_tra  # noqa: E402


def main(argv=None):
    p = argparse.ArgumentParser(description='Kiểm tra khô file sheet TDP Việt Yên trước import/ánh xạ Drive '
                                            '(chỉ đọc, không ghi DB/sheet/Drive).')
    p.add_argument('tep', help='file .xlsx sheet TDP tại máy (bản tải tươi từ Drive nếu đã có file chính thức)')
    p.add_argument('--tdp', default='', help='tên TDP để kiểm ánh xạ Drive trong FILE_TDP_MAC_DINH (vd "Thiết Sơn")')
    p.add_argument('--tong-ky-vong', type=int, help='tổng thửa kỳ vọng ở sheet nguồn (vd 227)')
    p.add_argument('--ky-vong-to', help='số thửa kỳ vọng từng tờ 2 cấp, dạng 328=112,329=10,330=81,331=24')
    p.add_argument('--bao-cao', help='ghi báo cáo đầy đủ (JSON, chỉ mã tờ-thửa + số đếm) vào đường dẫn này')
    a = p.parse_args(argv)

    ky_vong_to = {}
    if a.ky_vong_to:
        for muc in a.ky_vong_to.split(','):
            to, _, so = muc.partition('=')
            if not to.strip().isdigit() or not so.strip().isdigit():
                p.error(f'--ky-vong-to sai dạng: {muc!r} (cần tờ=số, vd 328=112)')
            ky_vong_to[to.strip()] = int(so)
    bc = kiem_tra(a.tep, tdp=a.tdp, tong_ky_vong=a.tong_ky_vong, ky_vong_to=ky_vong_to)
    tk = bc['thong_ke']
    print(f"DRY-RUN kiểm tra sheet TDP {tk['tep']} (sha256 {tk['sha256'][:12]}…): "
          f"nguồn {tk['thua_nguon']} thửa, Chi tiết {tk['thua_chi_tiet']} thửa, "
          f"theo tờ {tk['theo_to']}, tổng diện tích nguồn {tk['tong_dien_tich_nguon']} m². "
          'Chưa ghi gì vào DB/sheet/Drive.')
    for x in bc['loi']:
        print(f"  LỖI [{x['loai']}] { {k: v for k, v in x.items() if k != 'loai'} }")
    for x in bc['canh_bao']:
        print(f"  CẢNH BÁO [{x['loai']}] { {k: v for k, v in x.items() if k != 'loai'} }")
    print('ĐẠT — không lỗi chặn.' if bc['ok'] else f"CHƯA ĐẠT — {len(bc['loi'])} mục lỗi, sửa file rồi kiểm lại, chưa import/ánh xạ.")
    if a.bao_cao:
        Path(a.bao_cao).write_text(json.dumps(bc, ensure_ascii=False, indent=1), encoding='utf-8')
    return 0 if bc['ok'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
