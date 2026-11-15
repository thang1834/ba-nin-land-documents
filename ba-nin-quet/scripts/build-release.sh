#!/bin/bash
# Build app Mac, tạo .dmg, bản portable và latest.json trong release/.
# Dùng: scripts/build-release.sh [phiên bản] [ghi chú]
#   phiên bản mặc định tính theo kiểu Apple bằng scripts/next-version.sh (27.2, 27.2.1…); thường chạy qua update-all.sh.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
# Thư mục làm việc có thể còn mã dở của phiên khác. Khi đó build từ bản xuất sạch của một commit:
#   SMARTDOC_SRC  thư mục nguồn cho xcodebuild (ví dụ `git archive <commit> | tar -x -C <thư mục>`), mặc định là repo;
#   SMARTDOC_REV  commit của bản xuất đó, để số build là số commit của đúng nó, mặc định HEAD.
# Nguồn cập nhật (FEED) và release/ vẫn theo repo.
SRC="${SMARTDOC_SRC:-$ROOT}"
VERSION="${1:-$("$ROOT/scripts/next-version.sh")}"
NOTES="${2:-Bản $VERSION}"
BUILD="$(git -C "$ROOT" rev-list --count "${SMARTDOC_REV:-HEAD}")"
TEAM="${SMARTDOC_TEAM:-N8S6Z3634C}"
OUT="${SMARTDOC_OUT:-$ROOT/release}"
# Nguồn cập nhật ghi vào app; scripts/update-all.sh chạy từ worktree thì trỏ về release/ của thư mục chính.
FEED="${SMARTDOC_FEED:-file://$ROOT/release/latest.json}"
NAME="BaNinQuet-$VERSION-macos-arm64"
DERIVED="${SMARTDOC_DERIVED:-$ROOT/build/release}"

mkdir -p "$OUT"
xcodebuild -project "$SRC/App/SmartDocScanner.xcodeproj" -scheme SmartDocScanner -configuration Release \
  -derivedDataPath "$DERIVED" clean build \
  MARKETING_VERSION="$VERSION" CURRENT_PROJECT_VERSION="$BUILD" SD_UPDATE_FEED="$FEED" \
  SD_GOOGLE_CLIENT_ID="${SMARTDOC_GOOGLE_CLIENT_ID:-}" \
  CODE_SIGN_IDENTITY="Apple Development" DEVELOPMENT_TEAM="$TEAM" CODE_SIGN_STYLE=Manual \
  CODE_SIGN_INJECT_BASE_ENTITLEMENTS=NO \
  | grep -E "error:|BUILD SUCCEEDED|BUILD FAILED" | sort -u

APP="$DERIVED/Build/Products/Release/BaNinQuet.app"
PORTABLE="$OUT/$NAME-portable.zip"
DMG="$OUT/$NAME.dmg"
rm -f "$PORTABLE" "$DMG"
/usr/bin/ditto -c -k --keepParent "$APP" "$PORTABLE"

STAGE="$(mktemp -d)"
trap 'rm -rf "$STAGE"' EXIT
/usr/bin/ditto "$APP" "$STAGE/BaNinQuet.app"
ln -s /Applications "$STAGE/Applications"
hdiutil create -quiet -volname "Bá Nin Quét" -srcfolder "$STAGE" -ov -format UDZO "$DMG"

SHA="$(shasum -a 256 "$PORTABLE" | cut -d' ' -f1)"
export VERSION BUILD SHA NOTES
export FILE="$(basename "$PORTABLE")"
python3 -I -c '
import json, os
print(json.dumps({"version": os.environ["VERSION"], "build": int(os.environ["BUILD"]), "file": os.environ["FILE"],
                  "sha256": os.environ["SHA"], "notes": os.environ["NOTES"]}, ensure_ascii=False, indent=2))' > "$OUT/latest.json"
( cd "$OUT" && shasum -a 256 "$(basename "$PORTABLE")" "$(basename "$DMG")" > SHA256SUMS.txt )
echo "Xong: $VERSION ($BUILD)"
ls -la "$OUT" | sed -n '2,$p'
