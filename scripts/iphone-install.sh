#!/bin/bash
# Cài app SmartDoc lên iPhone bằng Apple ID miễn phí (Personal Team) và tự gia hạn trước khi chữ ký hết hạn 7 ngày.
#
# Dùng:
#   scripts/iphone-install.sh               chép nguồn mới nhất có app iPhone (main, không có thì claude/iphone-app), dựng, cài
#   scripts/iphone-install.sh --build-only  chép nguồn và dựng, không cài (kiểm chữ ký khi chưa nối iPhone)
#   scripts/iphone-install.sh --renew       dựng lại và cài chỉ khi chữ ký còn dưới 2 ngày (launchd gọi mỗi giờ)
#   scripts/iphone-install.sh --schedule    bật tự gia hạn
#   scripts/iphone-install.sh --unschedule  tắt tự gia hạn
#   scripts/iphone-install.sh --status      iPhone, hạn chữ ký, nhật ký gần nhất
#
# Lần đầu: cắm cáp, mở khóa iPhone, bấm Tin cậy; mở app lần đầu thì vào Cài đặt › Cài đặt chung › Quản lý VPN & thiết bị
# để tin cậy chứng chỉ. Sau đó iPhone mở khóa và cùng Wi‑Fi với Mac là cài được không cần cáp. Cài đè giữ nguyên dữ liệu
# trong app.
#
# Bản tự gia hạn dựng lại từ bản nguồn đã chép ra STATE, không đọc repo: tiến trình launchd không được đọc ~/Documents.
# Muốn đưa bản mới lên iPhone thì chạy tay lệnh không cờ.
#
# Biến môi trường: SMARTDOC_IPHONE (UDID hay tên iPhone; mặc định iPhone thật đầu tiên đã ghép với Mac),
#   SMARTDOC_PHONE_REF (nhánh/commit để dựng), SMARTDOC_TEAM.
set -euo pipefail

STATE="$HOME/Library/Application Support/SmartDocPhoneInstall"
SRC="$STATE/src"
DERIVED="$STATE/DerivedData"
LOG="$STATE/install.log"
EXPIRES="$STATE/expires"
NOTIFIED="$STATE/notified"
LABEL="com.stephhoang.smartdoc.iphone-install"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
TEAM="${SMARTDOC_TEAM:-N8S6Z3634C}"
APP="$DERIVED/Build/Products/Release-iphoneos/SmartDocPhone.app"
# Gia hạn sớm hai ngày: Mac ngủ hay iPhone đi vắng một hôm vẫn còn lượt sau.
RENEW_BEFORE=$((48 * 3600))

mkdir -p "$STATE"
export PATH="/usr/bin:/bin:/usr/sbin:/sbin:$PATH"

log() { printf '%s %s\n' "$(date '+%F %T')" "$*" | tee -a "$LOG" >&2; }
notify() { osascript -e "display notification \"$1\" with title \"SmartDoc iPhone\"" >/dev/null 2>&1 || true; }

# In "UDID<tab>tunnelState<tab>developerModeStatus" của iPhone thật đã ghép, hay không in gì.
find_device() {
  local json="$STATE/devices.json"
  xcrun devicectl list devices --json-output "$json" >/dev/null 2>&1 || return 0
  /usr/bin/python3 - "$json" "${SMARTDOC_IPHONE:-}" <<'PY'
import json, sys
want = sys.argv[2]
for d in json.load(open(sys.argv[1]))["result"]["devices"]:
    hp, dp, cp = d.get("hardwareProperties", {}), d.get("deviceProperties", {}), d.get("connectionProperties", {})
    if hp.get("reality") != "physical" or hp.get("platform") != "iOS" or cp.get("pairingState") != "paired":
        continue
    if want and want not in (hp.get("udid"), dp.get("name")):
        continue
    print(hp.get("udid", ""), cp.get("tunnelState", ""), dp.get("developerModeStatus", ""), sep="\t")
    break
PY
}

# Chép nguồn sạch của một commit (thư mục làm việc có thể còn mã dở của phiên khác).
snapshot() {
  local root ref sha count
  root="$(cd "$(dirname "$0")/.." && git rev-parse --show-toplevel)"
  ref="${SMARTDOC_PHONE_REF:-}"
  if [ -z "$ref" ]; then
    for candidate in main claude/iphone-app; do
      if git -C "$root" cat-file -e "$candidate:App/SmartDocPhone.xcodeproj/project.pbxproj" 2>/dev/null; then
        ref="$candidate"
        break
      fi
    done
  fi
  [ -n "$ref" ] || { log "Không có commit nào chứa App/SmartDocPhone.xcodeproj."; exit 1; }
  sha="$(git -C "$root" rev-parse --short "$ref")"
  count="$(git -C "$root" rev-list --count "$ref")"
  rm -rf "$SRC.new"
  mkdir -p "$SRC.new"
  git -C "$root" archive "$ref" App/SmartDocPhone.xcodeproj App/iOS Packages/SmartDocCore | tar -x -C "$SRC.new"
  rm -rf "$SRC"
  mv "$SRC.new" "$SRC"
  printf '%s %s %s\n' "$ref" "$sha" "$count" >"$STATE/source"
  log "Nguồn: $ref ($sha)."
}

# $1: UDID để dựng riêng cho máy ấy (lần đầu cần, để đăng ký máy vào team); trống thì dựng chung cho iOS.
build() {
  local destination="generic/platform=iOS" number
  [ -n "${1:-}" ] && destination="id=$1"
  number="$(cut -d' ' -f3 "$STATE/source" 2>/dev/null || echo 1)"
  log "Đang dựng bản Release…"
  if ! xcodebuild -project "$SRC/App/SmartDocPhone.xcodeproj" -scheme SmartDocPhone -configuration Release \
      -destination "$destination" -derivedDataPath "$DERIVED" -allowProvisioningUpdates \
      DEVELOPMENT_TEAM="$TEAM" CODE_SIGN_STYLE=Automatic CURRENT_PROJECT_VERSION="$number" \
      build >"$STATE/build.log" 2>&1; then
    grep -E "error:" "$STATE/build.log" | sort -u | head -5 | while IFS= read -r line; do log "$line"; done
    log "Dựng lỗi; toàn bộ ở $STATE/build.log."
    return 1
  fi
}

# Hạn chữ ký của bản vừa dựng, giây kể từ 1970.
expiry() {
  local raw
  raw="$(security cms -D -i "$APP/embedded.mobileprovision" 2>/dev/null | plutil -extract ExpirationDate raw -o - - 2>/dev/null)" || return 1
  date -j -u -f "%Y-%m-%dT%H:%M:%SZ" "$raw" +%s
}

describe() { date -r "$1" '+%H:%M ngày %d/%m'; }

# Tìm iPhone, dựng, cài. $1 = "auto" thì bỏ qua khi iPhone không với tới (không dựng vô ích mỗi giờ).
install_now() {
  local line udid tunnel devmode until
  line="$(find_device)"
  if [ -z "$line" ]; then
    log "Không thấy iPhone đã ghép với Mac này. Cắm cáp, mở khóa iPhone và bấm Tin cậy."
    return 1
  fi
  IFS=$'\t' read -r udid tunnel devmode <<<"$line"
  if [ "$devmode" = "disabled" ]; then
    log "Bật Cài đặt › Quyền riêng tư & Bảo mật › Chế độ nhà phát triển trên iPhone, khởi động lại máy rồi chạy lại."
    return 1
  fi
  if [ "${1:-}" = "auto" ] && [ "$tunnel" = "unavailable" ]; then
    log "iPhone chưa với tới (cần mở khóa, cùng Wi‑Fi với Mac); thử lại sau."
    return 1
  fi
  build "$udid" || return 1
  log "Đang cài lên iPhone…"
  if ! xcrun devicectl device install app --device "$udid" "$APP" >"$STATE/devicectl.log" 2>&1; then
    tail -3 "$STATE/devicectl.log" | while IFS= read -r line; do log "$line"; done
    log "Cài lỗi. iPhone cần mở khóa và cắm cáp hoặc cùng Wi‑Fi với Mac."
    return 1
  fi
  until="$(expiry)" && echo "$until" >"$EXPIRES"
  rm -f "$NOTIFIED"
  log "Đã cài SmartDoc lên iPhone, dùng được tới $(describe "${until:-0}")."
  notify "Đã cài SmartDoc lên iPhone, dùng được tới $(describe "${until:-0}")."
}

renew() {
  local now until last
  now="$(date +%s)"
  until="$(cat "$EXPIRES" 2>/dev/null || echo 0)"
  [ "$until" -gt 0 ] || exit 0
  [ "$until" -gt $((now + RENEW_BEFORE)) ] && exit 0
  [ -d "$SRC/App" ] || { log "Chưa có bản nguồn: chạy tay scripts/iphone-install.sh một lần."; exit 1; }
  install_now auto && exit 0
  # Báo khi còn dưới một ngày, nhiều nhất 12 giờ một lần, để khỏi làm phiền mỗi giờ.
  last="$(cat "$NOTIFIED" 2>/dev/null || echo 0)"
  if [ "$until" -lt $((now + 86400)) ] && [ $((now - last)) -gt $((12 * 3600)) ]; then
    echo "$now" >"$NOTIFIED"
    if [ "$until" -le "$now" ]; then
      notify "App SmartDoc trên iPhone đã hết hạn. Mở khóa iPhone, nối cùng Wi-Fi với Mac để cài lại."
    else
      notify "App SmartDoc trên iPhone hết hạn lúc $(describe "$until"). Mở khóa iPhone, nối cùng Wi-Fi với Mac."
    fi
  fi
  exit 1
}

schedule() {
  mkdir -p "$STATE/bin" "$HOME/Library/LaunchAgents"
  cp "$0" "$STATE/bin/iphone-install.sh"
  chmod +x "$STATE/bin/iphone-install.sh"
  cat >"$PLIST" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>$LABEL</string>
  <key>ProgramArguments</key>
  <array>
    <string>/bin/bash</string>
    <string>$STATE/bin/iphone-install.sh</string>
    <string>--renew</string>
  </array>
  <key>StartInterval</key><integer>3600</integer>
  <key>RunAtLoad</key><true/>
  <key>LowPriorityIO</key><true/>
  <key>ProcessType</key><string>Background</string>
  <key>StandardOutPath</key><string>$STATE/launchd.log</string>
  <key>StandardErrorPath</key><string>$STATE/launchd.log</string>
</dict>
</plist>
PLIST
  launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
  launchctl bootstrap "gui/$(id -u)" "$PLIST"
  log "Đã bật tự gia hạn: mỗi giờ kiểm một lần, chỉ dựng lại khi chữ ký còn dưới 2 ngày."
}

unschedule() {
  launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
  rm -f "$PLIST"
  log "Đã tắt tự gia hạn."
}

status() {
  local line udid tunnel devmode until
  line="$(find_device)"
  if [ -n "$line" ]; then
    IFS=$'\t' read -r udid tunnel devmode <<<"$line"
    echo "iPhone: $udid · kết nối: $tunnel · chế độ nhà phát triển: $devmode"
  else
    echo "iPhone: chưa ghép với Mac này"
  fi
  until="$(cat "$EXPIRES" 2>/dev/null || echo 0)"
  if [ "$until" -gt 0 ]; then echo "Hạn chữ ký: $(describe "$until")"; else echo "Hạn chữ ký: chưa cài lần nào"; fi
  if [ -f "$STATE/source" ]; then echo "Nguồn: $(cut -d' ' -f1,2 "$STATE/source")"; fi
  if launchctl print "gui/$(id -u)/$LABEL" >/dev/null 2>&1; then echo "Tự gia hạn: bật"; else echo "Tự gia hạn: tắt"; fi
  if [ -f "$LOG" ]; then
    echo "Nhật ký gần nhất:"
    tail -5 "$LOG"
  fi
}

case "${1:-}" in
  "") snapshot; install_now ;;
  --build-only) snapshot; build "" && log "Dựng xong, chữ ký tới $(describe "$(expiry)")." ;;
  --renew) renew ;;
  --schedule) schedule ;;
  --unschedule) unschedule ;;
  --status) status ;;
  *) sed -n '2,13p' "$0"; exit 2 ;;
esac
