"""Dry-run diff of Chi tiết vs the Đất ở/Đất NN split sheets in a Việt Yên TDP file — CLI (#1079).

Read-only on a local .xlsx: never writes DB/sheet/Drive and never fixes cells itself.
Exit codes: 0 = no mismatch, 1 = mismatched cells or structural errors
(duplicate/missing/extra keys, broken rows), 2 = file unreadable.
Example (Mỏ Thổ): python -X utf8 scripts/doi_chieu_lech_tdp.py TDP_Mo_Tho.xlsx --csv lech.csv
The report carries real values (owner names, notes) for manual fixing; add
--an-gia-tri before sharing it.
"""

import argparse
import csv
import json
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))   # repo root
from openpyxl.utils.exceptions import InvalidFileException  # noqa: E402

from trung_tam.doi_chieu_lech_tdp import doi_chieu  # noqa: E402

MAX_PRINTED_ROWS = 200          # mismatch rows printed at most; full list via --csv / --bao-cao
CSV_COLUMNS = ('ma', 'cot', 'sheet_nguon', 'ma_loai_dat', 'gia_tri_chi_tiet', 'gia_tri_nguon',
               'dang_chi_tiet', 'dang_nguon', 'dong_chi_tiet', 'dong_nguon')
VALUE_KIND_LABELS = {'tinh': 'tĩnh', 'cong_thuc': 'công thức'}


def _mask_values(report):
    """Copy of the report with mismatch values (owner names, notes) masked for sharing.

    Parcel codes, columns and counts stay as they are.
    """
    report = json.loads(json.dumps(report, ensure_ascii=False))
    for item in report['lech']:
        for key in ('gia_tri_chi_tiet', 'gia_tri_nguon'):
            item[key] = '•••' if item[key] else ''
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description='Đối chiếu khô lệch Chi tiết ↔ sheet phụ Đất ở/Đất NN của '
                                                 'file TDP Việt Yên (chỉ đọc, không ghi DB/sheet/Drive, không tự sửa).')
    parser.add_argument('file_path', metavar='tep',
                        help='file .xlsx sheet TDP tại máy (bản tải tươi từ Drive nếu đã có file chính thức)')
    parser.add_argument('--csv', help='ghi danh sách ô lệch đầy đủ vào CSV này (utf-8-sig, Excel mở đúng tiếng Việt)')
    parser.add_argument('--bao-cao', dest='report_path', metavar='BAO_CAO',
                        help='ghi báo cáo đầy đủ (JSON: lệch + lỗi cấu trúc + cảnh báo + thống kê) vào đường dẫn này')
    parser.add_argument('--an-gia-tri', dest='mask_values', action='store_true',
                        help='che giá trị ô lệch (tên chủ, ghi chú) trong mọi đầu ra để chia sẻ; chỉ còn mã tờ-thửa + cột + số đếm')
    args = parser.parse_args(argv)

    try:
        report = doi_chieu(args.file_path)
    except (OSError, zipfile.BadZipFile, InvalidFileException) as error:
        print(f'Không đọc được file {args.file_path}: {error}', file=sys.stderr)
        return 2
    if args.mask_values:
        report = _mask_values(report)
    stats = report['thong_ke']
    print(f"DRY-RUN đối chiếu lệch Chi tiết ↔ sheet phụ {stats['tep']} (sha256 {stats['sha256'][:12]}…): "
          f"Chi tiết {stats['thua_chi_tiet']} thửa, sheet nguồn {stats['thua_nguon']} thửa, "
          f"đối chiếu {stats['thua_doi_chieu']} thửa. Chưa ghi gì vào DB/sheet/Drive, chưa sửa ô nào.")
    print(f"  Ô lệch: {stats['o_lech']} ô trên {stats['thua_lech']} thửa; theo cột {stats['lech_theo_cot']}; "
          f"theo sheet nguồn {stats['lech_theo_sheet_nguon']}.")
    for item in report['lech'][:MAX_PRINTED_ROWS]:
        print(f"  LỆCH {item['ma']} · {item['cot']} · {item['sheet_nguon']}"
              f"{' (' + item['ma_loai_dat'] + ')' if item['ma_loai_dat'] else ''} · "
              f"Chi tiết {item['gia_tri_chi_tiet']!r} ({VALUE_KIND_LABELS[item['dang_chi_tiet']]}, dòng {item['dong_chi_tiet']}) ≠ "
              f"nguồn {item['gia_tri_nguon']!r} ({VALUE_KIND_LABELS[item['dang_nguon']]}, dòng {item['dong_nguon']})")
    if len(report['lech']) > MAX_PRINTED_ROWS:
        print(f"  … còn {len(report['lech']) - MAX_PRINTED_ROWS} ô lệch nữa, xem đầy đủ ở --csv / --bao-cao.")
    for item in report['loi_cau_truc']:
        print(f"  LỖI CẤU TRÚC [{item['loai']}] { {k: v for k, v in item.items() if k != 'loai'} }")
    for item in report['canh_bao']:
        print(f"  CẢNH BÁO [{item['loai']}] { {k: v for k, v in item.items() if k != 'loai'} }")
    print('KHÔNG LỆCH — Chi tiết khớp sheet phụ ở 4 cột đối chiếu.' if report['ok']
          else f"CÓ LỆCH — {stats['o_lech']} ô lệch, {len(report['loi_cau_truc'])} mục lỗi cấu trúc; "
               'người quản trị tự quyết sửa bên nào, lệnh này không tự sửa.')
    if args.csv:
        with open(args.csv, 'w', encoding='utf-8-sig', newline='') as handle:
            writer = csv.DictWriter(handle, fieldnames=CSV_COLUMNS)
            writer.writeheader()
            writer.writerows({k: item[k] for k in CSV_COLUMNS} for item in report['lech'])
    if args.report_path:
        Path(args.report_path).write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding='utf-8')
    return 0 if report['ok'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
