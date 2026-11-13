#!/bin/sh
# Chép file tải về của phiên bản hiện tại vào site/downloads/ để đưa lên host tĩnh.
# Dùng: ./site/sync-downloads.sh            (lấy phiên bản trong VERSION)
set -e
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
VERSION="${1:-$(cat "$ROOT/VERSION")}"
OUT="$ROOT/site/downloads"
mkdir -p "$OUT"
copy() { [ -f "$1" ] && cp "$1" "$OUT/" && echo "  + $(basename "$1")" || echo "  - thiếu: $1"; }
echo "Phiên bản $VERSION -> $OUT"
copy "$ROOT/release/SmartDocScanner-$VERSION-macos-arm64.dmg"
copy "$ROOT/release/SmartDocScanner-$VERSION-macos-arm64-portable.zip"
copy "$ROOT/release/windows/$VERSION/SmartDocScanner-$VERSION-win-x64-setup.exe"
copy "$ROOT/release/windows/$VERSION/SmartDocScanner-$VERSION-win-x64-portable.zip"
copy "$ROOT/docs/quick-start.vi.md"
copy "$ROOT/docs/windows.vi.txt"
copy "$ROOT/docs/troubleshooting.vi.md"
