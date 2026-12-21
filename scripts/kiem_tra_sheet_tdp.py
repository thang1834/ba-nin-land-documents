"""Dry-run check of a Viet Yen TDP sheet file before import / Drive mapping — admin CLI (#1079).

Reads the local .xlsx only; writes nothing to the DB, sheet or Drive.
Exit code 0 = pass (warnings only), 1 = blocking errors present.
Example (Thiet Son): python -X utf8 scripts/kiem_tra_sheet_tdp.py TDP_Thiet_Son.xlsx --tdp "Thiết Sơn"
--tong-ky-vong 227 --ky-vong-to 328=112,329=10,330=81,331=24
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))   # repo root
from trung_tam.kiem_tra_sheet_tdp import validate_sheet  # noqa: E402


def main(argv=None):
    parser = argparse.ArgumentParser(description='Kiểm tra khô file sheet TDP Việt Yên trước import/ánh xạ Drive '
                                                 '(chỉ đọc, không ghi DB/sheet/Drive).')
    parser.add_argument('path', metavar='tep',
                        help='file .xlsx sheet TDP tại máy (bản tải tươi từ Drive nếu đã có file chính thức)')
    parser.add_argument('--tdp', default='', help='tên TDP để kiểm ánh xạ Drive trong FILE_TDP_MAC_DINH (vd "Thiết Sơn")')
    parser.add_argument('--tong-ky-vong', dest='expected_total', metavar='TONG_KY_VONG', type=int,
                        help='tổng thửa kỳ vọng ở sheet nguồn (vd 227)')
    parser.add_argument('--ky-vong-to', dest='expected_per_sheet', metavar='KY_VONG_TO',
                        help='số thửa kỳ vọng từng tờ 2 cấp, dạng 328=112,329=10,330=81,331=24')
    parser.add_argument('--bao-cao', dest='report_path', metavar='BAO_CAO',
                        help='ghi báo cáo đầy đủ (JSON, chỉ mã tờ-thửa + số đếm) vào đường dẫn này')
    args = parser.parse_args(argv)

    expected_per_sheet = {}
    if args.expected_per_sheet:
        for entry in args.expected_per_sheet.split(','):
            sheet, _, count = entry.partition('=')
            if not sheet.strip().isdigit() or not count.strip().isdigit():
                parser.error(f'--ky-vong-to sai dạng: {entry!r} (cần tờ=số, vd 328=112)')
            expected_per_sheet[sheet.strip()] = int(count)
    report = validate_sheet(args.path, tdp=args.tdp, expected_total=args.expected_total,
                            expected_per_sheet=expected_per_sheet)
    stats = report['thong_ke']
    print(f"DRY-RUN kiểm tra sheet TDP {stats['tep']} (sha256 {stats['sha256'][:12]}…): "
          f"nguồn {stats['thua_nguon']} thửa, Chi tiết {stats['thua_chi_tiet']} thửa, "
          f"theo tờ {stats['theo_to']}, tổng diện tích nguồn {stats['tong_dien_tich_nguon']} m². "
          'Chưa ghi gì vào DB/sheet/Drive.')
    for item in report['loi']:
        print(f"  LỖI [{item['loai']}] { {k: v for k, v in item.items() if k != 'loai'} }")
    for item in report['canh_bao']:
        print(f"  CẢNH BÁO [{item['loai']}] { {k: v for k, v in item.items() if k != 'loai'} }")
    print('ĐẠT — không lỗi chặn.' if report['ok'] else f"CHƯA ĐẠT — {len(report['loi'])} mục lỗi, sửa file rồi kiểm lại, chưa import/ánh xạ.")
    if args.report_path:
        Path(args.report_path).write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding='utf-8')
    return 0 if report['ok'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
