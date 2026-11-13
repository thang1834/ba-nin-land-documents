#!/bin/bash
# Đo bộ đọc seri trên các lô có tên sẵn. Chỉ in thống kê.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
swift build -c release --package-path "$ROOT/Packages/SmartDocCore" --product serial-eval >/dev/null
"$ROOT/Packages/SmartDocCore/.build/release/serial-eval" "${1:?Thiếu thư mục chứa các lô}"
