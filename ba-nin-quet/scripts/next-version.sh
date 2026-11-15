#!/bin/bash
# In số phiên bản cho bản sắp gửi, theo cách Apple đặt số iOS / macOS từ 2025 (iOS 26, 26.1, 26.0.1):
#
#   <mùa>.<tháng trong mùa>[.<lần thứ mấy trong tháng>]
#
#   mùa                  hai số cuối của năm; từ tháng 9 lên số năm sau, như iOS 27 ra tháng 9/2026 dùng cho cả năm 2027.
#   tháng trong mùa      tháng 9 là .0, tháng 10 là .1, tháng 11 là .2 … tháng 8 năm sau là .11.
#   lần trong tháng      bản đầu tiên của tháng không có số này (27.2); các bản sau trong tháng 27.2.1, 27.2.2…
#
# Số luôn tăng: sang tháng thì số giữa tăng, sang tháng 9 thì số đầu tăng. Build (số trong ngoặc) vẫn là số commit.
#
# Dùng: scripts/next-version.sh [bản trước] [ngày YYYY-MM-DD]
#   bản trước   mặc định lấy bản lớn nhất trong release/latest.json của thư mục chính (app Mac) và published.json của kho
#               cài iPhone (~/Library/Application Support/SmartDocPhoneInstall)
#   ngày        mặc định hôm nay
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
APP_DIR="$(cd "$HERE/.." && pwd)"
PREFIX="$(git -C "$APP_DIR" rev-parse --show-prefix 2>/dev/null || true)"
MAIN_ROOT="$(dirname "$(git -C "$APP_DIR" rev-parse --path-format=absolute --git-common-dir 2>/dev/null || echo "$APP_DIR/.git")")"
FEED="${MAIN_ROOT}/${PREFIX}release/latest.json"
PHONE="$HOME/Library/Application Support/SmartDocPhoneInstall/published.json"

/usr/bin/python3 -I - "${1:-}" "${2:-$(date +%F)}" "$FEED" "$PHONE" <<'PY'
import json, sys

previous, day, *files = sys.argv[1:]
year, month = (int(part) for part in day.split("-")[:2])
season = year % 100 + (1 if month >= 9 else 0)
base = (season, (month + 3) % 12)

def parts(text):
    try:
        return tuple(int(p) for p in text.split("."))
    except (AttributeError, ValueError):
        return ()

known = [parts(previous)] if previous else []
for path in files:
    try:
        known.append(parts(json.load(open(path)).get("version", "")))
    except (OSError, ValueError):
        pass
last = max(known, default=())

if last[:2] == base:
    patch = (last[2] if len(last) > 2 else 0) + 1
    print(f"{base[0]}.{base[1]}.{patch}")
elif last > base:
    # Đồng hồ máy lùi hay bản trước đặt tay cao hơn: vẫn tăng, không bao giờ gửi số nhỏ hơn bản đã gửi.
    print(".".join(map(str, last[:2] + ((last[2] if len(last) > 2 else 0) + 1,))))
else:
    print(f"{base[0]}.{base[1]}")
PY
