"""CLI xuất file dữ liệu nạp extension VBDLIS (Giai đoạn 2).

Chạy trên máy quản trị (không phải trên máy chủ trung tâm — dữ liệu đợt làm việc nằm trên máy thợ):

    python -X utf8 scripts/vbdlis_xuat_du_lieu.py --tu-json ds.json --cau-hinh cau-hinh.json \\
        --dot "Cam Ly 01-12" --phan 2 --ra "chay tool Cam Ly 01-12"

- `--tu-json`: file JSON danh sách TB, đúng hình dạng skill dùng (`trung_tam/vbdlis_xuat_du_lieu.py`).
- `--cau-hinh`: file JSON cấu hình VBDLIS của địa bàn (lấy từ `GET /api/v1/dia-ban/{id}/vbdlis/cau-hinh`,
  trường `cau_hinh` trong đó) — không hard-code xã trong code.
- `--da-xuat` (tùy chọn): JSON chống trùng các đợt trước, `{'tb': [...], 'cccd_thua': [[cccd, [[to, thua], ...]]]}`.
- Ra: `du-lieu-<đợt>-Phan-k.csv` từng phần + `danh-sach-<đợt>.csv` + `khong-xuat-<đợt>.csv`.

Thoát 2 khi không có TB nào xuất được; in bảng từng phần (số TB / số thửa) và TB không xuất + lý do.
Thư mục `TB <số>/` chứa TBXN + DDK đã ký chỉ làm được khi có file ký số — exporter này không tự
tìm file ký số; xem `docs/vbdlis-xuat-du-lieu.md` mục "Cần xem".
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from trung_tam.vbdlis_xuat_du_lieu import xuat_dot


def main(argv=None):
    ap = argparse.ArgumentParser(description='Xuất file CSV nạp extension VBDLIS (Giai đoạn 2).')
    ap.add_argument('--tu-json', required=True, help='file JSON danh sách TB (hình dạng skill)')
    ap.add_argument('--cau-hinh', required=True, help='file JSON cấu hình VBDLIS của địa bàn')
    ap.add_argument('--dot', required=True, help='tên đợt (ghép vào tên file sau khi làm sạch: bỏ dấu, khoảng trắng thành -, docs/quy-uoc-ten-file.md)')
    ap.add_argument('--phan', type=int, default=1, help='số phần chia (cân theo số thửa)')
    ap.add_argument('--ra', required=True, help='thư mục ra')
    ap.add_argument('--da-xuat', help='file JSON chống trùng các đợt trước (tùy chọn)')
    ns = ap.parse_args(argv)

    ds_tb = json.loads(Path(ns.tu_json).read_text(encoding='utf-8'))
    cau_hinh = json.loads(Path(ns.cau_hinh).read_text(encoding='utf-8'))
    if isinstance(cau_hinh, dict) and 'cau_hinh' in cau_hinh:   # chấp nhận cả trả lời GET nguyên vẹn
        cau_hinh = cau_hinh['cau_hinh']
    da_xuat = json.loads(Path(ns.da_xuat).read_text(encoding='utf-8')) if ns.da_xuat else None
    try:
        bao_cao = xuat_dot(ds_tb, cau_hinh, ns.dot, ns.phan, ns.ra, da_xuat)
    except ValueError as e:
        print(f'Lỗi: {e}', file=sys.stderr)
        return 2
    print(f"Đợt {bao_cao['dot']}: {bao_cao['so_tb']} TB, {bao_cao['so_thua']} thửa, "
          f"{bao_cao['so_tb_khong_xuat']} TB không xuất")
    for p in bao_cao['phan']:
        print(f"  Phần {p['phan']}: {p['tep']} — {p['so_tb']} TB, {p['so_thua']} thửa")
    print(f"  Danh sách: {bao_cao['danh_sach']} — TB không xuất: {bao_cao['khong_xuat']}")
    for k in bao_cao['tb_khong_xuat']:
        print(f"  Không xuất TB {k['tb']}: {k['ly_do']}")
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
