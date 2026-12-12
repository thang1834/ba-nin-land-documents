"""Phân tích level bản đồ để tìm level mang tên + ranh xứ đồng — chạy trên máy quản trị (có file raw/).

Dùng sau khi đã xuất tờ (xuat_ban_do.py ghi <out>/raw/<tờ>.raw.json ở giai đoạn đọc .dgn):
  python -X utf8 scripts/ban_do/phan_tich_level_xu_dong.py data/bac_ninh/viet_yen/ban_do/bich_dong/raw
  python -X utf8 scripts/ban_do/phan_tich_level_xu_dong.py data/bac_ninh/viet_yen/ban_do/minh_duc/raw --to 12

Đọc mọi *.raw.json, giải mã chữ TCVN3 (nhan.giai_ma_texts), thống kê theo level (số chữ, số nét, chữ mẫu)
và đếm chữ khớp tên xứ đồng (cùng quy tắc khảo sát 12/12/2026 trên 313 tờ Việt Yên: bắt đầu bằng 'xứ đồng' /
'đồng' / 'xứ' hoặc đúng 'giữa đồng'; xem ui/core/ban_do.py _la_xu_dong). Level nào tập trung tên xứ đồng +
có nét khép kín là level cần điền vào ghep.LEVEL_XU_DONG (scripts/ban_do/ghep.py) để bộ xuất giữ lớp xứ đồng.
"""

import argparse
import json
import re
import sys
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # scripts/ — như xuat_ban_do.py (ban_do + loi_rust)
from ban_do import nhan  # noqa: E402

_HO = ('nguyễn', 'trần', 'lê', 'phạm', 'vũ', 'đỗ', 'đặng', 'bùi', 'hoàng', 'ngô', 'dương', 'đinh', 'lý')
_XD = re.compile(r'^(xứ đồng|đồng|xứ)\b', re.I)


def la_xu_dong(v):
    """Chữ có phải tên xứ đồng không (quy tắc khảo sát 12/12/2026; xem ui/core/ban_do.py _la_xu_dong)."""
    s = (v or '').strip()
    if not s:
        return False
    low = s.lower()
    if low.startswith(_HO):
        return False
    return bool(_XD.match(low)) or low == 'giữa đồng'


def so_level(ten):
    """'Level 45' / '45' → '45'; tên level không phải số → tên đã strip (như xuat_ban_do.so_level)."""
    m = re.fullmatch(r'\s*(?:level\s*)?(\d+)\s*', ten or '', re.I)
    return m.group(1) if m else (ten or '').strip()


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('raw_dir', help='thư mục raw/*.raw.json của một bộ (vd data/bac_ninh/viet_yen/ban_do/bich_dong/raw)')
    ap.add_argument('--to', type=int, default=None, help='chỉ phân tích một tờ (mặc định: mọi tờ trong thư mục)')
    a = ap.parse_args()
    raw_dir = Path(a.raw_dir)
    files = sorted(raw_dir.glob('*.raw.json'))
    if a.to is not None:
        files = [f for f in files if f.stem.split('.')[0] == str(a.to)]
    if not files:
        print(f'Không thấy file *.raw.json trong {raw_dir}'
              + (f' (tờ {a.to})' if a.to is not None else '')
              + ' — chạy xuat_ban_do.py từ .dgn trước để có file raw (xem docs/phan-tich-level-ban-do-viet-yen.md).')
        return 1
    chu = defaultdict(Counter)      # level → Counter(chữ đã giải mã)
    net = Counter()                 # level → số nét
    diem = Counter()                # level → tổng số đỉnh
    for f in files:
        raw = json.loads(f.read_text(encoding='utf-8'))
        for t in nhan.giai_ma_texts(raw.get('texts') or []):
            lv = so_level(t.get('level'))
            for d in nhan.tach_dong(t.get('lines') or []):
                s = unicodedata.normalize('NFC', d).strip()
                if s:
                    chu[lv][s] += 1
        for s in raw.get('doan') or []:
            lv = so_level(s.get('level'))
            net[lv] += 1
            diem[lv] += len(s.get('pts') or [])
    print(f'{len(files)} tờ raw, {sum(sum(c.values()) for c in chu.values())} chữ, '
          f'{sum(net.values())} nét — level theo số chữ giảm dần:')
    print(f'{"level":>8} {"chữ":>7} {"nét":>7} {"đỉnh":>8}  tên xứ đồng (số lần) / chữ mẫu')
    for lv in sorted(chu, key=lambda l: -sum(chu[l].values())):
        xd = Counter({s: n for s, n in chu[lv].items() if la_xu_dong(s)})
        mau = [s for s, _ in chu[lv].most_common(3)]
        xd_s = f'{sum(xd.values())} lần: ' + ', '.join(f'{s} ({n})' for s, n in xd.most_common(3)) if xd else '—'
        print(f'{lv:>8} {sum(chu[lv].values()):>7} {net.get(lv, 0):>7} {diem.get(lv, 0):>8}  {xd_s} | mẫu: {"; ".join(mau)}')
    # level chỉ có nét (không có chữ): ứng viên ranh vùng
    print('Level chỉ có nét (không chữ): ' + (', '.join(f'{lv} ({net[lv]} nét)' for lv in sorted(net, key=lambda l: -net[l]) if lv not in chu) or 'không có'))
    ung_vien = [lv for lv in chu if sum(n for s, n in chu[lv].items() if la_xu_dong(s)) >= 10]
    print('Ứng viên level xứ đồng (≥ 10 lần tên xứ đồng): ' + (', '.join(ung_vien) or 'không có — kiểm tra lại chữ mẫu ở trên'))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
