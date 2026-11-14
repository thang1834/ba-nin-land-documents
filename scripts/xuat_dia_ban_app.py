"""
Xuất cấu hình mọi địa bàn (tỉnh, xã, mã xã, xã cũ, thôn, thôn cũ, tờ bản đồ — như trang Quản trị) thành một file JSON để đóng vào app
điện thoại Bá Nin Quét lúc dựng APK (ba-nin-quet/App/Android: local.properties `banin.diaBan`). App dùng bản này khi chưa ghép nối máy
chủ tiếp nhận; ghép nối rồi thì lấy bản mới qua GET /api/dia-ban.

    python -X utf8 scripts/xuat_dia_ban_app.py --ra <file.json>
    python -X utf8 scripts/xuat_dia_ban_app.py --ra <file.json> --goc <thư mục chứa data/>
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config  # noqa: E402


def main(argv=None):
    p = argparse.ArgumentParser(description='Xuất cấu hình địa bàn cho app điện thoại Bá Nin Quét (đóng vào APK lúc dựng).')
    p.add_argument('--ra', required=True, help='file JSON ghi ra')
    p.add_argument('--goc', help='thư mục chứa data/ (mặc định: thư mục dự án, hoặc GTDD_DATA_ROOT)')
    a = p.parse_args(argv)
    d = config.cau_hinh_app_tat_ca(Path(a.goc) if a.goc else None)
    if not d['dia_ban']:
        print('Chưa có địa bàn nào trong data/ — tạo địa bàn ở trang Quản trị trước', file=sys.stderr)
        return 1
    ra = Path(a.ra)
    ra.parent.mkdir(parents=True, exist_ok=True)
    tam = ra.with_name(ra.name + '.tam')
    tam.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding='utf-8')
    tam.replace(ra)
    print(f'Đã ghi {len(d["dia_ban"])} địa bàn: {", ".join(x["ma"] for x in d["dia_ban"])}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
