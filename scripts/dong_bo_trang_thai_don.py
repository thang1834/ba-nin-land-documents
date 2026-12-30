"""Sync form status from the database to the Viet Yen TDP sheets (D2) — admin-machine CLI.

The shared core lives in trung_tam/dong_bo_tdp.py (the map "push to Drive" button); this file only
keeps the command-line interface: dry-run by default, --ghi-that writes the local .xlsx copy (no Drive write).
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))   # repo root
from trung_tam.dong_bo_tdp import *  # noqa: E402,F401,F403
from trung_tam.dong_bo_tdp import DEFAULT_TDP_FILES, normalize, read_server_json, read_log, read_tdp_sheet, write_real, make_plan  # noqa: E402


def print_report(report, limit=200):
    print(f'DRY-RUN đồng bộ trạng thái đơn CSDL → sheet TDP: sẽ ghi {len(report["se_ghi"])} ô, '
          f'giống nhau {report["giong_nhau"]} ô, bỏ qua {len(report["bo_qua"])} mục. Chưa ghi gì vào sheet/Drive.')
    for x in report['se_ghi'][:limit]:
        marker = f' [XUNG ĐỘT {x["xung_dot"]}: DB thắng]' if x.get('xung_dot') else ''
        print(f'  GHI {x["tdp"]} {x["ma"]} {x["sheet"]}!{x["dia_chi"]} {x["cot"]}: {x["tren_sheet"]!r} → {x["phia_csdl"]!r}{marker}')
    for x in report['bo_qua'][:limit]:
        location = f' {x["sheet"]}!{x["dia_chi"]} {x["cot"]}' if 'dia_chi' in x else ''
        print(f'  BỎ QUA [{x["loai"]}] {x["tdp"] or "(không rõ TDP)"} {x["ma"]}{location}: {x["ly_do"]}')
    remaining = len(report['se_ghi']) + len(report['bo_qua']) - 2 * limit
    if remaining > 0:
        print('  … còn mục chưa in (xem --bao-cao để lấy đủ).')


def main(argv=None):
    parser = argparse.ArgumentParser(description='Đồng bộ trạng thái đơn CSDL → sheet TDP Việt Yên (D2), DB thắng khi xung đột. '
                                            'Mặc định dry-run; --ghi-that mới ghi bản sao tại máy, không ghi Drive.')
    parser.add_argument('--nhat-ky', dest='journal', metavar='NHAT_KY', help='nhật ký quy chủ máy quản trị sau day_len (ban_do/nhat_ky_quy_chu.xlsx)')
    parser.add_argument('--json-may-chu', dest='server_json', metavar='JSON_MAY_CHU', help='bản xuất quy_chu_sua dạng JSON (thay --nhat-ky)')
    parser.add_argument('--tep', dest='files', action='append', default=[], metavar='TDP=DUONG_DAN',
                   help='bản sao .xlsx sheet TDP tại máy, lặp lại cho từng TDP (vd --tep "Mỏ Thổ=...xlsx")')
    parser.add_argument('--moc', dest='baseline', metavar='MOC', help='file mốc JSON của lần đồng bộ trước ({"o": {"TDP|mã|Cột": "giá trị"}})')
    parser.add_argument('--cau-hinh', dest='config', metavar='CAU_HINH', help='JSON ánh xạ TDP → {drive_id, ten_file} ghi đè/thêm vào ánh xạ mặc định')
    parser.add_argument('--tdp', action='append', default=[], help='chỉ xét TDP này (lặp lại được)')
    parser.add_argument('--bao-cao', dest='report_path', metavar='BAO_CAO', help='ghi báo cáo kế hoạch đầy đủ (JSON) vào đường dẫn này')
    parser.add_argument('--liet-ke-file', dest='list_files', action='store_true', help='in ánh xạ TDP → file Drive rồi thoát')
    parser.add_argument('--ma', dest='codes', action='append', default=[], metavar='MA', help='chỉ xét mã tờ-thửa này (lặp lại được; thử một chủ)')
    parser.add_argument('--ghi-that', dest='write', action='store_true',
                   help='ghi thật vào bản sao .xlsx tại máy theo kế hoạch (DB thắng); mặc định chỉ dry-run')
    parser.add_argument('--xac-nhan-ghi-that', dest='confirm_write', action='store_true',
                   help='xác nhận đã duyệt bảng diff dry-run; bắt buộc kèm --ghi-that')
    parser.add_argument('--thu-muc-sao-luu', dest='backup_dir', metavar='THU_MUC_SAO_LUU', help='thư mục sao lưu file trước ghi (bắt buộc khi --ghi-that)')
    parser.add_argument('--moc-ra', dest='baseline_out', metavar='MOC_RA', help='ghi moc_de_xuat thành file mốc sau khi ghi thật + đối chiếu đạt')
    args = parser.parse_args(argv)

    tdp_files = dict(DEFAULT_TDP_FILES)
    if args.config:
        tdp_files.update(json.loads(Path(args.config).read_text(encoding='utf-8')))
    if args.list_files:
        for tdp, info in sorted(tdp_files.items()):
            print(f'{tdp}: {info.get("ten_file", "")} (Drive {info.get("drive_id", "?")})')
        return 0
    if bool(args.journal) == bool(args.server_json):
        parser.error('cần đúng một trong --nhat-ky / --json-may-chu')
    try:
        db_side = read_log(args.journal) if args.journal else read_server_json(args.server_json)
        sheets_by_tdp = {}
        for entry in args.files:
            tdp, sep, path = entry.partition('=')
            if not sep:
                parser.error(f'--tep phải dạng TDP=DUONG_DAN, nhận được {entry!r}')
            sheets_by_tdp[normalize(tdp)] = read_tdp_sheet(path)
        baseline = json.loads(Path(args.baseline).read_text(encoding='utf-8')) if args.baseline else None
    except (OSError, ValueError) as error:
        print(f'✗ {error}', file=sys.stderr)
        return 2
    if args.tdp:
        selected = {normalize(t) for t in args.tdp}
        db_side = {k: v for k, v in db_side.items() if k[0] in selected}
    if args.codes:
        selected_codes = {normalize(m) for m in args.codes}
        db_side = {k: v for k, v in db_side.items() if k[1] in selected_codes}
    # Local copy path per TDP for the real write (sheets_by_tdp only keeps the parsed data).
    paths_by_tdp = {}
    for entry in args.files:
        tdp, _, path = entry.partition('=')
        paths_by_tdp[normalize(tdp)] = path
    report = make_plan(db_side, sheets_by_tdp, baseline, tdp_files)
    print_report(report)
    if args.write:
        if not args.confirm_write or not args.backup_dir:
            parser.error('--ghi-that cần --xac-nhan-ghi-that (đã duyệt diff) và --thu-muc-sao-luu')
        try:
            for tdp in sorted({x['tdp'] for x in report['se_ghi']}):
                result = write_real(paths_by_tdp[tdp], [x for x in report['se_ghi'] if x['tdp'] == tdp],
                              args.backup_dir)
                print(f'ĐÃ GHI {tdp}: {result["da_ghi"]} ô vào {paths_by_tdp[tdp]}; sao lưu {result["sao_luu"]}; '
                      f'đối chiếu sau ghi đạt. Chưa tải lên Drive — bước tay riêng.')
        except (OSError, ValueError) as error:
            print(f'✗ {error}', file=sys.stderr)
            return 2
        if args.baseline_out:
            Path(args.baseline_out).write_text(json.dumps(report['moc_de_xuat'], ensure_ascii=False, indent=1),
                                       encoding='utf-8')
            print(f'Đã lưu mốc: {args.baseline_out}')
    if args.report_path:
        Path(args.report_path).write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding='utf-8')
        print(f'Báo cáo đầy đủ: {args.report_path} (moc_de_xuat chỉ lưu thành mốc sau khi ghi thật + kiểm chứng).')
    return 3 if report['bo_qua'] else 0


if __name__ == '__main__':
    raise SystemExit(main())
