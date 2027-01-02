"""Dry-run check of a Viet Yen TDP sheet file before import / Drive mapping — admin CLI (#1079).

Reads the local .xlsx only; writes nothing to the DB, sheet or Drive.
Exit code 0 = pass (warnings only), 1 = blocking errors present,
2 = could not read the file / write the JSON report (nothing checked).
Example (Thiet Son): python -X utf8 scripts/kiem_tra_sheet_tdp.py TDP_Thiet_Son.xlsx --tdp "Thiết Sơn"
--tong-ky-vong 227 --ky-vong-to 328=112,329=10,330=81,331=24
"""

import argparse
import json
import sys
import zipfile
from pathlib import Path

from openpyxl.utils.exceptions import InvalidFileException

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))   # repo root
from trung_tam.kiem_tra_sheet_tdp import LIST_LIMIT, validate_sheet  # noqa: E402


def _describe_item(item):
    """Một dòng tóm tắt mục lỗi/cảnh báo bằng tiếng Việt (chỉ dùng mã tờ-thửa + tên cột + số đếm)."""
    kind = item['loai']
    if kind == 'thieu_sheet':
        return f"thiếu sheet {', '.join(item['sheet'])}"
    if kind == 'thieu_cot':
        return f"sheet {item['sheet']} thiếu cột {', '.join(item['cot'])}"
    if kind == 'cot_trung':
        return f"sheet {item['sheet']} có cột tiêu đề trùng: {', '.join(item['cot'])}"
    if kind == 'ma_trung':
        return f"sheet {item['sheet']} có {item['so']} mã trùng"
    if kind == 'dong_ma_hong':
        return f"sheet {item['sheet']} có {item['so']} dòng mã tờ-thửa hỏng (dòng {', '.join(map(str, item['dong']))})"
    if kind == 'ma_3_cap_hong':
        return f"sheet {item['sheet']} có {item['so']} thửa hỏng cặp tờ-thửa 3 cấp"
    if kind == 'lookup_sai_dong_cot':
        return f"{item['so']} công thức cột {item['cot']} ở Chi tiết trỏ/ghép sai sheet/cột/dòng của thửa"
    if kind == 'ma_trung_giua_sheet_nguon':
        return f"mã {', '.join(item['ma'])} trùng giữa các sheet nguồn (thấy ở sheet {item['sheet']})"
    if kind == 'thieu_o_chi_tiet':
        return f"{item['so']} thửa thiếu ở Chi tiết"
    if kind == 'thua_o_chi_tiet':
        return f"{item['so']} thửa thừa ở Chi tiết"
    if kind == 'lech_chi_tiet_nguon':
        return f"{item['so']} thửa lệch cột {item['cot']}"
    if kind == 'chi_tiet_go_truc_tiep':
        return f"{item['so']} ô cột {item['cot']} bị gõ trực tiếp"
    if kind == 'lookup_trong':
        return f"{item['so']} ô lookup cột {item['cot']} ở Chi tiết trống hẳn"
    if kind == 'lookup_hang_so':
        return f"{item['so']} ô lookup cột {item['cot']} ở Chi tiết là công thức hằng số, không trỏ sheet nguồn"
    if kind == 'lookup_ref_hong':
        return f"{item['so']} ô lookup cột {item['cot']} ở Chi tiết chứa tham chiếu hỏng #REF!"
    if kind == 'lookup_loi_cong_thuc':
        return f"{item['so']} ô lookup cột {item['cot']} ở Chi tiết chứa hằng lỗi công thức (#VALUE!/#DIV/0!/…)"
    if kind == 'lookup_tham_chieu_dong':
        return f"{item['so']} ô lookup cột {item['cot']} ở Chi tiết dùng tham chiếu động OFFSET/INDIRECT"
    if kind == 'ngoai_danh_muc':
        return f"{item['so']} thửa có cột {item['cot']} ngoài danh mục"
    if kind == 'dien_tich_hong':
        return f"{item['so']} thửa có diện tích không phải số dương hữu hạn"
    if kind == 'thieu_ma_loai_dat':
        return f"{item['so']} thửa thiếu mã loại đất"
    if kind == 'danh_muc_thieu':
        return f"Danh mục thiếu giá trị {', '.join(item['gia_tri'])}"
    if kind == 'tong_lech_ky_vong':
        return f"tổng thửa nguồn {item['thuc_te']}, kỳ vọng {item['ky_vong']}"
    if kind == 'to_lech_ky_vong':
        return f"tờ {item['to']} có {item['thuc_te']} thửa, kỳ vọng {item['ky_vong']}"
    if kind == 'to_ngoai_ky_vong':
        return f"tờ {item['to']} có {item['so']} thửa ngoài danh sách tờ kỳ vọng"
    if kind == 'lookup_khong_tro_nguon':
        return f"{item['so']} công thức cột {item['cot']} ở Chi tiết không trỏ sheet nguồn nào"
    if kind == 'tong_hop_lech':
        return f"Tổng hợp ghi {item['tong_hop']} thửa, nguồn có {item['thua_nguon']} thửa"
    if kind == 'filter_thua':
        return f"vùng lọc {item['filter']} kéo quá dòng dữ liệu cuối {item['dong_du_lieu_cuoi']}"
    if kind == 'chu_trong':
        return f"{item['so']} thửa trống thông tin chủ"
    if kind == 'chua_anh_xa_drive':
        return f"TDP {item['tdp']} chưa có ánh xạ Drive"
    return str({k: v for k, v in item.items() if k not in ('loai', 'giai_thich', 'goi_y')})


def _print_item(item):
    print(f"  [{item['loai']}] {_describe_item(item)}")
    if item.get('giai_thich'):
        print(f"    Vì sao: {item['giai_thich']}")
    if item.get('goi_y'):
        print(f"    Gợi ý: {item['goi_y']}")
    if 'ma' in item and item['ma']:
        row_code = f"    Mã: {', '.join(item['ma'])}"
        if item.get('con_lai'):
            row_code += f" — còn {item['con_lai']} mã chưa liệt kê (giới hạn {LIST_LIMIT} mã mỗi mục)"
        print(row_code)


def main(argv=None):
    parser = argparse.ArgumentParser(description='Kiểm tra khô file sheet TDP Việt Yên trước import/ánh xạ Drive '
                                                 '(chỉ đọc, không ghi DB/sheet/Drive).')
    parser.add_argument('path', metavar='tep',
                        help='file .xlsx sheet TDP tại máy (bản tải tươi từ Drive nếu đã có file chính thức)')
    parser.add_argument('--tdp', default='', help='tên TDP để kiểm ánh xạ Drive trong DEFAULT_TDP_FILES (vd "Thiết Sơn")')
    parser.add_argument('--tong-ky-vong', dest='expected_total', metavar='TONG_KY_VONG', type=int,
                        help='tổng thửa kỳ vọng ở sheet nguồn (vd 227)')
    parser.add_argument('--ky-vong-to', dest='expected_per_sheet', metavar='KY_VONG_TO',
                        help='số thửa kỳ vọng từng tờ 2 cấp, dạng 328=112,329=10,330=81,331=24')
    parser.add_argument('--bao-cao', dest='report_path', metavar='REPORT',
                        help='ghi báo cáo đầy đủ (JSON, chỉ mã tờ-thửa + số đếm) vào đường dẫn này')
    args = parser.parse_args(argv)

    if args.expected_total is not None and args.expected_total < 0:
        parser.error(f'--tong-ky-vong âm: {args.expected_total} (tổng thửa kỳ vọng không âm)')
    expected_per_sheet = {}
    if args.expected_per_sheet:
        for entry in args.expected_per_sheet.split(','):
            sheet, _, count = entry.partition('=')
            if not sheet.strip().isdigit() or not count.strip().isdigit() or int(sheet) < 1:
                parser.error(f'--ky-vong-to sai dạng: {entry!r} (cần tờ=số, vd 328=112)')
            if sheet.strip() in expected_per_sheet:
                # Trùng tờ mà ghi đè lặng lẽ thì kỳ vọng kiểm thật khác kỳ vọng gõ vào.
                parser.error(f'--ky-vong-to trùng tờ {sheet.strip()}: {entry!r} (mỗi tờ một dòng kỳ vọng)')
            expected_per_sheet[sheet.strip()] = int(count)
    try:
        report = validate_sheet(args.path, tdp=args.tdp, expected_total=args.expected_total,
                                expected_per_sheet=expected_per_sheet)
    except (OSError, zipfile.BadZipFile, InvalidFileException) as error:
        # File tải hỏng / không phải .xlsx (BadZipFile, InvalidFileException)
        # cũng là chưa kiểm được gì, không phải lỗi chặn của sheet (mã 1).
        detail = getattr(error, 'strerror', None) or error
        print(f'Không đọc được file sheet TDP {args.path!r}: {detail} — '
              'kiểm tra đường dẫn/bản tải tươi từ Drive rồi chạy lại, chưa kiểm gì.', file=sys.stderr)
        return 2
    stats = report['thong_ke']
    summary = report['tom_tat']
    print(f"DRY-RUN kiểm tra sheet TDP {stats['tep']} (sha256 {stats['sha256'][:12]}…): "
          f"nguồn {stats['thua_nguon']} thửa, Chi tiết {stats['thua_chi_tiet']} thửa, "
          f"theo tờ {stats['theo_to']}, tổng diện tích nguồn {stats['tong_dien_tich_nguon']} m². "
          'Chưa ghi gì vào DB/sheet/Drive.')
    group = ', '.join(f"{kind} ×{number}" for kind, number in summary['nhom_loi_chan'].items())
    print(f"TÓM TẮT: nguồn {summary['thua_nguon']} thửa, Chi tiết {summary['thua_chi_tiet']} thửa; "
          f"{summary['so_loi_chan']} mục lỗi chặn"
          + (f" ({group})" if group else '')
          + f", {summary['so_canh_bao']} cảnh báo (không chặn).")
    if report['loi']:
        print(f"LỖI CHẶN ({len(report['loi'])} mục) — phải sửa trước khi import/ánh xạ:")
        for item in report['loi']:
            _print_item(item)
    if report['canh_bao']:
        print(f"CẢNH BÁO ({len(report['canh_bao'])} mục) — không chặn, chỉ nhắc:")
        for item in report['canh_bao']:
            _print_item(item)
    if report['ok']:
        print('ĐẠT — không lỗi chặn.'
              + (f" {len(report['canh_bao'])} cảnh báo (không chặn)." if report['canh_bao'] else ''))
    else:
        print(f"CHƯA ĐẠT — {len(report['loi'])} mục lỗi chặn, {len(report['canh_bao'])} cảnh báo (không chặn); "
              'sửa file rồi kiểm lại, chưa import/ánh xạ.')
    if args.report_path:
        try:
            Path(args.report_path).write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding='utf-8')
        except OSError as error:
            print(f'Không ghi được báo cáo {args.report_path!r}: {error.strerror or error} — '
                  'kết quả kiểm ở trên vẫn đúng, chỉ thiếu file JSON.', file=sys.stderr)
            return 2
    return 0 if report['ok'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
