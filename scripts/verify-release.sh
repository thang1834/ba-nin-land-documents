#!/bin/bash
# Kiểm tra artifact trong release/. Mỗi dòng ghi PASS, FAIL hoặc thông tin.
set -u
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
OUT="${SMARTDOC_OUT:-$ROOT/release}"
fail=0
check() { if eval "$2" >/dev/null 2>&1; then echo "PASS  $1"; else echo "FAIL  $1"; fail=1; fi; }

# Lấy đúng gói latest.json trỏ tới. Sắp xếp theo tên sẽ xếp 1.0.10 trước 1.0.9.
PORTABLE="$OUT/$(python3 -I -c "import json,sys;print(json.load(open(sys.argv[1]))['file'])" "$OUT/latest.json")"
DMG="${PORTABLE%-portable.zip}.dmg"
echo "INFO  Kiểm tra $(basename "$PORTABLE")"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
/usr/bin/ditto -x -k "$PORTABLE" "$WORK"
APP="$WORK/SmartDocScanner.app"

check "checksum khớp SHA256SUMS" "cd '$OUT' && shasum -a 256 -c SHA256SUMS.txt"
check "latest.json trỏ đúng gói và SHA-256" "python3 -I -c \"import json,hashlib,sys;m=json.load(open('$OUT/latest.json'));sys.exit(0 if hashlib.sha256(open('$OUT/'+m['file'],'rb').read()).hexdigest()==m['sha256'] else 1)\""
check "chữ ký hợp lệ" "codesign --verify --deep --strict '$APP'"
SIGN="$(codesign -dv "$APP" 2>&1)"
check "hardened runtime" "echo '$SIGN' | grep 'runtime'"
check "có Team ID" "echo '$SIGN' | grep 'TeamIdentifier=[A-Z0-9]'"
check "không có quyền gỡ lỗi" "! codesign -d --entitlements - '$APP' 2>/dev/null | grep 'get-task-allow'"
ENT="$(codesign -d --entitlements - "$APP" 2>/dev/null)"
PLIST="$APP/Contents/Info.plist"
check "có quyền camera" "echo '$ENT' | grep -q 'com.apple.security.device.camera'"
check "có mô tả dùng camera" "/usr/libexec/PlistBuddy -c 'Print :NSCameraUsageDescription' '$PLIST'"
check "bật Continuity Camera" "/usr/libexec/PlistBuddy -c 'Print :NSCameraUseContinuityCameraDeviceType' '$PLIST' | grep -q true"
check "không xin microphone" "! echo '$ENT' | grep -q 'audio-input' && ! /usr/libexec/PlistBuddy -c 'Print :NSMicrophoneUsageDescription' '$PLIST' 2>/dev/null"
check "kiến trúc arm64" "lipo -archs '$APP/Contents/MacOS/SmartDocScanner' | grep -q arm64"
check "không phụ thuộc ngoài hệ thống" "! otool -L '$APP/Contents/MacOS/SmartDocScanner' | grep -E '/opt/homebrew|/usr/local|/Users/'"
check "DMG hợp lệ" "hdiutil verify -quiet '$DMG'"
check "gói không chứa dữ liệu hồ sơ" "! find '$APP' -iname '*.pdf' -o -iname '*.zip' | grep -q ."
echo "INFO  $(codesign -dv "$APP" 2>&1 | grep -E 'Authority=Apple|TeamIdentifier' | head -2 | tr '\n' ' ')"
if spctl --assess --type execute "$APP" >/dev/null 2>&1; then
  echo "INFO  Gatekeeper: cho phép"
else
  echo "INFO  Gatekeeper: chưa cho phép trên máy khác (cần Developer ID và notarize)"
fi
exit $fail
