#!/bin/bash
# Build app Mac, tạo .dmg, bản portable và latest.json trong release/.
# Dùng: scripts/build-release.sh [phiên bản] [ghi chú]
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
VERSION="${1:-$(cat "$ROOT/VERSION")}"
NOTES="${2:-Bản $VERSION}"
BUILD="$(git -C "$ROOT" rev-list --count HEAD)"
TEAM="${SMARTDOC_TEAM:-N8S6Z3634C}"
OUT="${SMARTDOC_OUT:-$ROOT/release}"
FEED="file://$ROOT/release/latest.json"
NAME="SmartDocScanner-$VERSION-macos-arm64"
DERIVED="${SMARTDOC_DERIVED:-$ROOT/build/release}"

mkdir -p "$OUT"
xcodebuild -project "$ROOT/App/SmartDocScanner.xcodeproj" -scheme SmartDocScanner -configuration Release \
  -derivedDataPath "$DERIVED" clean build \
  MARKETING_VERSION="$VERSION" CURRENT_PROJECT_VERSION="$BUILD" SD_UPDATE_FEED="$FEED" \
  SD_GOOGLE_CLIENT_ID="${SMARTDOC_GOOGLE_CLIENT_ID:-}" \
  CODE_SIGN_IDENTITY="Apple Development" DEVELOPMENT_TEAM="$TEAM" CODE_SIGN_STYLE=Manual \
  CODE_SIGN_INJECT_BASE_ENTITLEMENTS=NO \
  | grep -E "error:|BUILD SUCCEEDED|BUILD FAILED" | sort -u

APP="$DERIVED/Build/Products/Release/SmartDocScanner.app"
PORTABLE="$OUT/$NAME-portable.zip"
DMG="$OUT/$NAME.dmg"
rm -f "$PORTABLE" "$DMG"
/usr/bin/ditto -c -k --keepParent "$APP" "$PORTABLE"

STAGE="$(mktemp -d)"
trap 'rm -rf "$STAGE"' EXIT
/usr/bin/ditto "$APP" "$STAGE/SmartDocScanner.app"
ln -s /Applications "$STAGE/Applications"
hdiutil create -quiet -volname "SmartDoc Scanner" -srcfolder "$STAGE" -ov -format UDZO "$DMG"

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
