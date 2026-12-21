"""
Xuất cấu hình mọi địa bàn (tỉnh, xã, mã xã, xã cũ, thôn, thôn cũ, tờ bản đồ — như trang Quản trị) thành một file JSON để đóng vào app
điện thoại Bá Nin Quét lúc dựng APK (ba-nin-quet/App/Android: local.properties `banin.diaBan`). App dùng bản này khi chưa ghép nối máy
chủ tiếp nhận; ghép nối rồi thì lấy bản mới qua GET /api/dia-ban.

    python -X utf8 scripts/xuat_dia_ban_app.py --ra <file.json>
    python -X utf8 scripts/xuat_dia_ban_app.py --ra <file.json> --goc <thư mục chứa data/>

Bản Rust cùng việc (01/12/2026, mặc định tắt): `banin xuat-dia-ban-app` cùng tham số, dòng in, mã thoát, cùng byte file ra (trừ giờ
tao_luc); bật bằng BANIN_LENH_RUST=xuat-dia-ban-app + BANIN_LENH_RUST_TEP (scripts/lenh_rust.py).
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config  # noqa: E402


def main(argv=None):
    argv = sys.argv[1:] if argv is None else list(argv)
    import lenh_rust                    # BANIN_LENH_RUST có xuat-dia-ban-app: `banin xuat-dia-ban-app` (mặc định bản này)
    exit_code = lenh_rust.chay_lenh('xuat-dia-ban-app', argv, Path(__file__).resolve().parents[1])
    if exit_code is not None:
        return exit_code
    parser = argparse.ArgumentParser(description='Xuất cấu hình địa bàn cho app điện thoại Bá Nin Quét (đóng vào APK lúc dựng).')
    parser.add_argument('--ra', dest='output', metavar='RA', required=True, help='file JSON ghi ra')
    parser.add_argument('--goc', dest='root', metavar='GOC', help='thư mục chứa data/ (mặc định: thư mục dự án, hoặc GTDD_DATA_ROOT)')
    args = parser.parse_args(argv)
    config_data = config.cau_hinh_app_tat_ca(Path(args.root) if args.root else None)
    if not config_data['dia_ban']:
        print('Chưa có địa bàn nào trong data/ — tạo địa bàn ở trang Quản trị trước', file=sys.stderr)
        return 1
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    temp = output.with_name(output.name + '.tam')
    temp.write_text(json.dumps(config_data, ensure_ascii=False, indent=1), encoding='utf-8')
    temp.replace(output)
    print(f'Đã ghi {len(config_data["dia_ban"])} địa bàn: {", ".join(item["ma"] for item in config_data["dia_ban"])}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
