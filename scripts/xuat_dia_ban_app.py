"""
Export every locality's configuration (province, commune, commune code, former communes, villages, former villages, map sheets — as on the
Admin page) to one JSON file bundled into the Ba Nin Quet phone app when the APK is built (ba-nin-quet/App/Android: local.properties
`banin.diaBan`). The app uses this copy until it is paired with a receiving server; once paired it fetches the current copy via GET /api/dia-ban.

    python -X utf8 scripts/xuat_dia_ban_app.py --ra <file.json>
    python -X utf8 scripts/xuat_dia_ban_app.py --ra <file.json> --goc <thư mục chứa data/>

Rust counterpart (01/12/2026, off by default): `banin xuat-dia-ban-app` with the same arguments, printed lines, exit codes and output bytes
(apart from the tao_luc timestamp); enable it with BANIN_LENH_RUST=xuat-dia-ban-app + BANIN_LENH_RUST_TEP (scripts/lenh_rust.py).
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config  # noqa: E402


def main(argv=None):
    argv = sys.argv[1:] if argv is None else list(argv)
    import lenh_rust                    # BANIN_LENH_RUST lists xuat-dia-ban-app: run `banin xuat-dia-ban-app` (this copy by default)
    rust_exit = lenh_rust.chay_lenh('xuat-dia-ban-app', argv, Path(__file__).resolve().parents[1])
    if rust_exit is not None:
        return rust_exit
    parser = argparse.ArgumentParser(description='Xuất cấu hình địa bàn cho app điện thoại Bá Nin Quét (đóng vào APK lúc dựng).')
    parser.add_argument('--ra', dest='output', metavar='RA', required=True, help='file JSON ghi ra')
    parser.add_argument('--goc', dest='root', metavar='GOC',
                        help='thư mục chứa data/ (mặc định: thư mục dự án, hoặc GTDD_DATA_ROOT)')
    args = parser.parse_args(argv)
    payload = config.cau_hinh_app_tat_ca(Path(args.root) if args.root else None)
    if not payload['dia_ban']:
        print('Chưa có địa bàn nào trong data/ — tạo địa bàn ở trang Quản trị trước', file=sys.stderr)
        return 1
    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = output_path.with_name(output_path.name + '.tam')
    temp_path.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding='utf-8')
    temp_path.replace(output_path)
    print(f'Đã ghi {len(payload["dia_ban"])} địa bàn: {", ".join(locality["ma"] for locality in payload["dia_ban"])}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
