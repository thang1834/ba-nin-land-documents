#!/bin/bash
# Cài app Bá Nin Quét lên các iPhone bằng Apple ID miễn phí (Personal Team) và tự gia hạn trước khi chữ ký hết hạn 7 ngày.
#
# Dùng:
#   scripts/iphone-install.sh               chép nguồn mới nhất có app iPhone (main, không có thì commit đang đứng), dựng,
#                                           cài lên mọi iPhone đã ghép đang với tới được
#   scripts/iphone-install.sh --build-only  chép nguồn và dựng, không cài (kiểm chữ ký khi chưa nối iPhone)
#   scripts/iphone-install.sh --renew       cài lại cho máy nào chữ ký còn dưới 2 ngày hay còn bản cũ hơn bản nguồn đã
#                                           chép (launchd gọi 15 phút một lần)
#   scripts/iphone-install.sh --schedule    bật tự gia hạn
#   scripts/iphone-install.sh --unschedule  tắt tự gia hạn
#   scripts/iphone-install.sh --status      từng iPhone, hạn chữ ký, nhật ký gần nhất
#
# Mỗi iPhone mới: cắm cáp vào Mac này, mở khóa, bấm Tin cậy, bật Chế độ nhà phát triển, rồi chạy lệnh không cờ; mở app
# lần đầu thì vào Cài đặt › Cài đặt chung › Quản lý VPN & thiết bị để tin cậy chứng chỉ. Sau đó máy mở khóa và cùng
# Wi‑Fi với Mac là cài được không cần cáp. Cài đè giữ nguyên dữ liệu trong app. Team miễn phí chỉ nhận vài máy.
#
# Bản tự gia hạn dựng lại từ bản nguồn đã chép ra STATE, không đọc repo: tiến trình launchd không được đọc ~/Documents.
# Muốn đưa bản mới lên iPhone thì chạy tay lệnh không cờ — thường qua scripts/update-all.sh để Mac lên cùng bản. Máy nào
# lúc đó không với tới thì lượt tự gia hạn cài cho nó khi máy mở khóa, cùng Wi‑Fi (Mac và iPhone khác bản thì đồng bộ đơn
# báo lỗi).
#
# Biến môi trường: SMARTDOC_IPHONE (UDID hay tên máy, nhiều máy cách nhau bằng dấu phẩy; mặc định mọi iPhone thật đã
#   ghép với Mac), SMARTDOC_PHONE_REF (nhánh/commit để dựng), SMARTDOC_TEAM, SMARTDOC_GOOGLE_IOS_CLIENT_ID (Client ID
#   loại iOS cho Google Drive; nhớ lại cho các lượt tự gia hạn, không có thì dán trong app ở Cài đặt › Google Drive).
set -euo pipefail

STATE="$HOME/Library/Application Support/SmartDocPhoneInstall"
SRC="$STATE/src"
DERIVED="$STATE/DerivedData"
LOG="$STATE/install.log"
# Hạn chữ ký và lần báo cuối của từng máy, mỗi máy một file theo UDID.
EXPIRES="$STATE/expires"
NOTIFIED="$STATE/notified"
# Commit của bản đang cài trên từng máy ("chua-ro" khi chưa biết), để lượt tự gia hạn cài lại máy còn bản cũ.
INSTALLED="$STATE/installed"
LABEL="com.stephhoang.smartdoc.iphone-install"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
TEAM="${SMARTDOC_TEAM:-N8S6Z3634C}"
APP="$DERIVED/Build/Products/Release-iphoneos/SmartDocPhone.app"
# Gia hạn sớm hai ngày: Mac ngủ hay iPhone đi vắng một hôm vẫn còn lượt sau.
RENEW_BEFORE=$((48 * 3600))

mkdir -p "$STATE"
# Bản cũ ghi một file `expires` cho một máy; nay là thư mục.
[ -f "$EXPIRES" ] && rm -f "$EXPIRES"
[ -f "$NOTIFIED" ] && rm -f "$NOTIFIED"
mkdir -p "$EXPIRES" "$NOTIFIED" "$INSTALLED"
# Client ID không phải bí mật, nhưng tiến trình launchd không có biến môi trường của người dùng: ghi lại để bản tự gia
# hạn dựng lại vẫn còn kết nối Drive.
CLIENT_FILE="$STATE/google-ios-client-id"
if [ -n "${SMARTDOC_GOOGLE_IOS_CLIENT_ID:-}" ]; then printf '%s' "$SMARTDOC_GOOGLE_IOS_CLIENT_ID" > "$CLIENT_FILE"; fi
GOOGLE_CLIENT_ID="$(cat "$CLIENT_FILE" 2>/dev/null || true)"
export PATH="/usr/bin:/bin:/usr/sbin:/sbin:$PATH"

log() { printf '%s %s\n' "$(date '+%F %T')" "$*" | tee -a "$LOG" >&2; }
notify() { osascript -e "display notification \"$1\" with title \"Bá Nin Quét iPhone\"" >/dev/null 2>&1 || true; }
describe() { date -r "$1" '+%H:%M ngày %d/%m'; }

# Mỗi dòng "UDID<tab>tunnelState<tab>developerModeStatus<tab>tên" cho mọi iPhone thật đã ghép (lọc theo SMARTDOC_IPHONE).
find_devices() {
  local json="$STATE/devices.json"
  xcrun devicectl list devices --json-output "$json" </dev/null >/dev/null 2>&1 || return 0
  /usr/bin/python3 - "$json" "${SMARTDOC_IPHONE:-}" <<'PY'
import json, sys
wanted = {w.strip() for w in sys.argv[2].split(",") if w.strip()}
for d in json.load(open(sys.argv[1]))["result"]["devices"]:
    hp, dp, cp = d.get("hardwareProperties", {}), d.get("deviceProperties", {}), d.get("connectionProperties", {})
    if hp.get("reality") != "physical" or hp.get("platform") != "iOS" or cp.get("pairingState") != "paired":
        continue
    name = (dp.get("name") or hp.get("marketingName") or "iPhone").replace("\t", " ")
    if wanted and not wanted & {hp.get("udid"), name}:
        continue
    print(hp.get("udid", ""), cp.get("tunnelState", ""), dp.get("developerModeStatus", ""), name, sep="\t")
PY
}

# Chép nguồn sạch của một commit (thư mục làm việc có thể còn mã dở của phiên khác).
snapshot() {
  local root prefix ref sha count
  root="$(cd "$(dirname "$0")/.." && git rev-parse --show-toplevel)"
  # Từ 13/11/2026 app nằm trong thư mục ba-nin-quet/ của repo ba-nin-land-documents: đường dẫn trong commit có tiền tố đó.
  prefix="$(cd "$(dirname "$0")/.." && git rev-parse --show-prefix)"
  ref="${SMARTDOC_PHONE_REF:-}"
  if [ -z "$ref" ]; then
    # main chưa có app (nhánh chưa gộp) thì dựng từ commit đang đứng — vẫn là bản xuất của commit, không lấy mã dở.
    for candidate in main HEAD; do
      if git -C "$root" cat-file -e "$candidate:${prefix}App/SmartDocPhone.xcodeproj/project.pbxproj" 2>/dev/null; then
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
  # App/Config chỉ cần PhoneInfo.plist (Client ID Google của bản iPhone); commit cũ chưa có file này.
  local paths=(App/SmartDocPhone.xcodeproj App/iOS Packages/SmartDocCore)
  git -C "$root" cat-file -e "$ref:${prefix}App/Config/PhoneInfo.plist" 2>/dev/null && paths+=(App/Config/PhoneInfo.plist)
  git -C "$root" archive "$ref:$prefix" "${paths[@]}" | tar -x -C "$SRC.new"
  rm -rf "$SRC"
  mv "$SRC.new" "$SRC"
  printf '%s %s %s\n' "$ref" "$sha" "$count" >"$STATE/source"
  mac_settings
  log "Nguồn: $ref ($sha)."
}

# Địa bàn, mẫu đơn, dòng mẫu thửa đang dùng trên app Mac vào bản dựng, để khu Đơn trên iPhone có sẵn (app nhập lúc mở,
# xem `MacSettingsImport`). Chỉ vào bản nguồn đã chép ra STATE, không vào repo. Không chép khóa AI hay mã điện thoại.
mac_settings() {
  local out="$SRC/App/iOS/MacLandSettings.plist"
  if defaults export com.stephhoang.smartdocscanner - 2>/dev/null | /usr/bin/python3 -c '
import plistlib, sys
settings = plistlib.loads(sys.stdin.buffer.read())
keys = ["landFormLocalities", "landFormLocality", "landFormTemplate", "landFormParcelDefaults", "landFormHamlets"]
kept = {key: settings[key] for key in keys if key in settings}
if not kept: sys.exit(1)
sys.stdout.buffer.write(plistlib.dumps(kept, fmt=plistlib.FMT_XML))
' >"$out.tmp"; then
    mv "$out.tmp" "$out"
    log "Đã chép địa bàn từ app Mac."
  else
    rm -f "$out.tmp"
  fi
}

# $1: UDID để dựng riêng cho máy ấy và đăng ký máy vào team khi cần; trống thì dựng chung cho iOS. Lần dựng sau cùng
# nguồn chỉ ký lại nên nhanh.
build() {
  local number
  local -a destination=(-destination "generic/platform=iOS")
  [ -n "${1:-}" ] && destination=(-destination "id=$1" -allowProvisioningDeviceRegistration)
  number="$(cut -d' ' -f3 "$STATE/source" 2>/dev/null || echo 1)"
  if ! xcodebuild -project "$SRC/App/SmartDocPhone.xcodeproj" -scheme SmartDocPhone -configuration Release \
      "${destination[@]}" -derivedDataPath "$DERIVED" -allowProvisioningUpdates \
      DEVELOPMENT_TEAM="$TEAM" CODE_SIGN_STYLE=Automatic CURRENT_PROJECT_VERSION="$number" \
      SD_GOOGLE_CLIENT_ID="$GOOGLE_CLIENT_ID" \
      build </dev/null >"$STATE/build.log" 2>&1; then
    grep -E "error:" "$STATE/build.log" | sort -u | head -5 | while IFS= read -r line; do log "$line"; done
    if grep -qiE "maximum number of|device limit|reached the max" "$STATE/build.log"; then
      log "Team miễn phí đã đủ số máy. Chờ lượt đăng ký cũ hết hạn (khoảng một tuần) hoặc dùng tài khoản trả phí."
    fi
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

# Dựng và cài cho một máy. $1 UDID, $2 tên.
install_one() {
  local udid="$1" name="$2" until
  log "$name: đang dựng…"
  build "$udid" || return 1
  log "$name: đang cài…"
  if ! xcrun devicectl device install app --device "$udid" "$APP" </dev/null >"$STATE/devicectl.log" 2>&1; then
    tail -3 "$STATE/devicectl.log" | while IFS= read -r line; do log "$line"; done
    log "$name: cài lỗi. Máy cần mở khóa và cắm cáp hoặc cùng Wi‑Fi với Mac."
    return 1
  fi
  if until="$(expiry)"; then echo "$until" >"$EXPIRES/$udid"; else until=0; fi
  current_source >"$INSTALLED/$udid"
  rm -f "$NOTIFIED/$udid"
  log "$name: đã cài, dùng được tới $(describe "$until")."
  notify "$name: đã cài Bá Nin Quét, dùng được tới $(describe "$until")."
}

# Commit của bản nguồn đã chép ra STATE.
current_source() { cut -d' ' -f2 "$STATE/source" 2>/dev/null; }

# Máy $1 đang chạy bản khác bản nguồn đã chép (chưa ghi bản thì coi như cùng: máy cài trước khi có ghi chép này).
stale() {
  local have
  have="$(cat "$INSTALLED/$1" 2>/dev/null)" || return 1
  [ "$have" != "$(current_source)" ]
}

# $1 = "due" thì chỉ những máy đã cài và sắp hết hạn hay còn bản cũ; không thì mọi máy. Máy không với tới thì bỏ qua (không
# dựng vô ích).
install_all() {
  local mode="${1:-}" now udid tunnel devmode name until ok=0 failed=0 seen=0
  now="$(date +%s)"
  while IFS=$'\t' read -r udid tunnel devmode name; do
    [ -n "$udid" ] || continue
    seen=$((seen + 1))
    until="$(cat "$EXPIRES/$udid" 2>/dev/null || echo 0)"
    if [ "$mode" = "due" ]; then
      [ "$until" -gt 0 ] || continue
      [ "$until" -gt $((now + RENEW_BEFORE)) ] && ! stale "$udid" && continue
    elif [ "$until" -gt 0 ] && [ ! -f "$INSTALLED/$udid" ]; then
      # Lượt cài bản mới: máy đã cài mà lần này không cài được thì vẫn bị coi là bản cũ, lượt tự gia hạn cài tiếp.
      echo chua-ro >"$INSTALLED/$udid"
    fi
    if [ "$devmode" = "disabled" ]; then
      log "$name: bật Cài đặt › Quyền riêng tư & Bảo mật › Chế độ nhà phát triển, khởi động lại máy rồi chạy lại."
      failed=$((failed + 1))
      continue
    fi
    if [ "$tunnel" = "unavailable" ]; then
      log "$name: chưa với tới (cần mở khóa, cắm cáp hoặc cùng Wi‑Fi với Mac)."
      failed=$((failed + 1))
      warn "$udid" "$name" "$until" "$now"
      continue
    fi
    if install_one "$udid" "$name"; then ok=$((ok + 1)); else failed=$((failed + 1)); warn "$udid" "$name" "$until" "$now"; fi
  done < <(find_devices)
  if [ "$seen" -eq 0 ] && [ "$mode" != "due" ]; then
    log "Không thấy iPhone nào đã ghép với Mac này. Cắm cáp, mở khóa iPhone và bấm Tin cậy."
    return 1
  fi
  [ "$failed" -eq 0 ]
}

# Máy đã cài mà gia hạn chưa được: báo khi còn dưới một ngày, mỗi máy nhiều nhất 12 giờ một lần.
warn() {
  local udid="$1" name="$2" until="$3" now="$4" last
  [ "$until" -gt 0 ] || return 0
  [ "$until" -lt $((now + 86400)) ] || return 0
  last="$(cat "$NOTIFIED/$udid" 2>/dev/null || echo 0)"
  [ $((now - last)) -gt $((12 * 3600)) ] || return 0
  echo "$now" >"$NOTIFIED/$udid"
  if [ "$until" -le "$now" ]; then
    notify "$name: app Bá Nin Quét đã hết hạn. Mở khóa máy, nối cùng Wi-Fi với Mac để cài lại."
  else
    notify "$name: app Bá Nin Quét hết hạn lúc $(describe "$until"). Mở khóa máy, nối cùng Wi-Fi với Mac."
  fi
}

renew() {
  [ -d "$SRC/App" ] || exit 0
  install_all due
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
  <key>StartInterval</key><integer>900</integer>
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
  log "Đã bật tự gia hạn: 15 phút kiểm một lần, máy nào chữ ký còn dưới 2 ngày hay còn bản cũ thì cài lại."
}

# Bản launchd chạy là bản sao trong STATE/bin: chép lại mỗi lần cài bản mới để nó có cách làm mới nhất.
refresh_schedule() {
  [ -f "$PLIST" ] || return 0
  cp "$0" "$STATE/bin/iphone-install.sh.new" && chmod +x "$STATE/bin/iphone-install.sh.new" \
    && mv "$STATE/bin/iphone-install.sh.new" "$STATE/bin/iphone-install.sh"
  grep -q '<integer>900</integer>' "$PLIST" || schedule
}

unschedule() {
  launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
  rm -f "$PLIST"
  log "Đã tắt tự gia hạn."
}

status() {
  local udid tunnel devmode name until any=0
  while IFS=$'\t' read -r udid tunnel devmode name; do
    [ -n "$udid" ] || continue
    any=1
    until="$(cat "$EXPIRES/$udid" 2>/dev/null || echo 0)"
    if [ "$until" -gt 0 ]; then until="hạn tới $(describe "$until")"; else until="chưa cài"; fi
    if stale "$udid"; then until="$until · còn bản cũ, chờ cài lại"; fi
    echo "$name ($udid) · kết nối: $tunnel · chế độ nhà phát triển: $devmode · $until"
  done < <(find_devices)
  [ "$any" -eq 1 ] || echo "Chưa có iPhone nào ghép với Mac này."
  if [ -f "$STATE/source" ]; then echo "Nguồn: $(cut -d' ' -f1,2 "$STATE/source")"; fi
  if launchctl print "gui/$(id -u)/$LABEL" >/dev/null 2>&1; then echo "Tự gia hạn: bật"; else echo "Tự gia hạn: tắt"; fi
  if [ -f "$LOG" ]; then
    echo "Nhật ký gần nhất:"
    tail -5 "$LOG"
  fi
}

case "${1:-}" in
  "") snapshot; refresh_schedule; install_all ;;
  --build-only) snapshot; build "" && log "Dựng xong, chữ ký tới $(describe "$(expiry)")." ;;
  --renew) renew ;;
  --schedule) schedule ;;
  --unschedule) unschedule ;;
  --status) status ;;
  *) sed -n '2,14p' "$0"; exit 2 ;;
esac
