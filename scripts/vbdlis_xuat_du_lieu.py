"""CLI exporting the data files loaded by the VBDLIS extension (Phase 2).

Runs on the admin machine (not the central server — batch data lives on the worker machine):

    python -X utf8 scripts/vbdlis_xuat_du_lieu.py --tu-json ds.json --cau-hinh cau-hinh.json \\
        --dot "Cam Ly 01-12" --phan 2 --ra "chay tool Cam Ly 01-12"

- `--tu-json`: JSON list of notices (TB), in the shape the skill uses
  (`trung_tam/vbdlis_xuat_du_lieu.py`).
- `--cau-hinh`: JSON VBDLIS configuration for the locality (from
  `GET /api/v1/dia-ban/{id}/vbdlis/cau-hinh`, its `cau_hinh` field) — no commune is hard-coded.
- `--da-xuat` (optional): de-duplication JSON from earlier batches,
  `{'tb': [...], 'cccd_thua': [[cccd, [[to, thua], ...]]]}`.
- Output: `du-lieu-<batch>-Phan-k.csv` per part + `danh-sach-<batch>.csv` +
  `khong-xuat-<batch>.csv`.

Exits 2 when no notice can be exported; prints a per-part table (notices / parcels) and the
notices that were not exported with their reasons. The `TB <number>/` folders holding signed
TBXN + DDK files can only be built once the signed files exist — this exporter does not look
for signed files itself; see `docs/vbdlis-xuat-du-lieu.md`, "Cần xem" section.
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from trung_tam.vbdlis_xuat_du_lieu import export_batch


def main(argv=None):
    parser = argparse.ArgumentParser(description='Xuất file CSV nạp extension VBDLIS (Giai đoạn 2).')
    parser.add_argument('--tu-json', dest='notices_json', metavar='TU_JSON', required=True,
                        help='file JSON danh sách TB (hình dạng skill)')
    parser.add_argument('--cau-hinh', dest='config_json', metavar='CAU_HINH', required=True,
                        help='file JSON cấu hình VBDLIS của địa bàn')
    parser.add_argument('--dot', dest='batch_name', metavar='BATCH', required=True,
                        help='tên đợt (ghép vào tên file sau khi làm sạch: bỏ dấu, khoảng trắng thành -, docs/quy-uoc-ten-file.md)')
    parser.add_argument('--phan', dest='part_count', metavar='PHAN', type=int, default=1,
                        help='số phần chia (cân theo số thửa)')
    parser.add_argument('--ra', dest='output_dir', metavar='RA', required=True, help='thư mục ra')
    parser.add_argument('--da-xuat', dest='exported_json', metavar='DA_XUAT',
                        help='file JSON chống trùng các đợt trước (tùy chọn)')
    args = parser.parse_args(argv)

    notices = json.loads(Path(args.notices_json).read_text(encoding='utf-8'))
    config = json.loads(Path(args.config_json).read_text(encoding='utf-8'))
    if isinstance(config, dict) and 'cau_hinh' in config:   # accept the full GET response too
        config = config['cau_hinh']
    already_exported = (json.loads(Path(args.exported_json).read_text(encoding='utf-8'))
                        if args.exported_json else None)
    try:
        report = export_batch(notices, config, args.batch_name, args.part_count, args.output_dir,
                          already_exported)
    except ValueError as error:
        print(f'Lỗi: {error}', file=sys.stderr)
        return 2
    print(f"Đợt {report['dot']}: {report['so_tb']} TB, {report['so_thua']} thửa, "
          f"{report['so_tb_khong_xuat']} TB không xuất")
    for part in report['phan']:
        print(f"  Phần {part['phan']}: {part['tep']} — {part['so_tb']} TB, {part['so_thua']} thửa")
    print(f"  Danh sách: {report['danh_sach']} — TB không xuất: {report['khong_xuat']}")
    for skipped in report['tb_khong_xuat']:
        print(f"  Không xuất TB {skipped['tb']}: {skipped['ly_do']}")
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
