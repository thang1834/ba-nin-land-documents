#!/bin/bash
# Gửi bản Bá Nin Quét mới tới app Mac và các iPhone đã ghép, như Apple đẩy bản cập nhật: không cài lên máy nào, app tự
# thấy có bản mới và báo (chấm đỏ, số 1), người dùng bấm Cập nhật ngay khi tiện. Hai bên cùng một commit, cùng số bản.
#
# Dùng (từ thư mục ba-nin-quet/, ở thư mục chính hay worktree đều được):
#   scripts/update-all.sh                       origin/main vừa fetch
#   scripts/update-all.sh <nhánh|commit>        bản đó; bản chưa commit: git add file mới rồi
#                                               scripts/update-all.sh "$(git stash create 'cập nhật')"
#   scripts/update-all.sh <ref> "<ghi chú>"     ghi chú hiện ở hộp Cập nhật phần mềm của Mac và iPhone
#   scripts/update-all.sh --cai-ngay [ref] …    gửi rồi cài luôn lên Mac và mọi iPhone với tới được (máy còn bản chưa có
#                                               Cập nhật phần mềm, hay cần gấp)
#
# Số bản theo kiểu Apple (scripts/next-version.sh): 27.2, 27.2.1… — số đầu là năm mùa (lên năm sau từ tháng 9 như iOS),
# số giữa là tháng trong mùa, số cuối là lần gửi thứ mấy trong tháng. Build là số commit của ref.
#
# Các bước:
#   1. Chép nguồn sạch của ref, dựng app Mac bằng scripts/build-release.sh vào release/ của thư mục chính (nguồn cập nhật
#      của app Mac đang cài) rồi bảo app Mac kiểm ngay (thông báo `SDCheckRequest` trong Info.plist): nút Cập nhật có
#      chấm đỏ, Dock có số 1, Cài đặt › Chung › Cập nhật phần mềm báo bản mới.
#   2. scripts/iphone-install.sh --publish cùng ref, cùng số bản: dựng sẵn bản iPhone vào kho cài iPhone của Mac này.
#      iPhone đã ghép hỏi qua đồng bộ, báo ở Cài đặt › Cập nhật phần mềm; bấm Cập nhật ngay thì app Mac cài cho máy ấy.
#   Với --cai-ngay thêm: app Mac đang mở thì được bảo tự cập nhật (`SDInstallRequest`, như bấm Cập nhật ngay), đang tắt
#   thì thay gói app rồi mở; iPhone: scripts/iphone-install.sh --install-all.
#
# Biến môi trường: SMARTDOC_VERSION (đặt số bản thay vì tự tính), SMARTDOC_MAC_APP (đường dẫn app Mac đang cài, mặc định
#   app đang chạy hoặc /Applications/SmartDocScanner.app, /Applications/BaNinQuet.app), SMARTDOC_SKIP_IPHONE=1 (chỉ Mac),
#   SMARTDOC_SKIP_MAC=1 (chỉ iPhone); các biến của build-release.sh và iphone-install.sh.
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
APP_DIR="$(cd "$HERE/.." && pwd)"
PREFIX="$(git -C "$APP_DIR" rev-parse --show-prefix)"
# Gốc của worktree đang đứng: `git archive` hiểu đường dẫn theo thư mục chạy lệnh, nên chạy từ gốc.
TOP="$(git -C "$APP_DIR" rev-parse --show-toplevel)"
# Thư mục chính của repo (worktree dùng chung .git): release/ ở đó là nguồn cập nhật app Mac đang cài đọc.
MAIN_ROOT="$(dirname "$(git -C "$APP_DIR" rev-parse --path-format=absolute --git-common-dir)")"
MAIN_APP_DIR="$MAIN_ROOT/$PREFIX"
MAIN_APP_DIR="${MAIN_APP_DIR%/}"
BUNDLE_ID="com.stephhoang.smartdocscanner"

say() { printf '%s %s\n' "$(date '+%H:%M:%S')" "$*" >&2; }

INSTALL_NOW=0
if [ "${1:-}" = "--cai-ngay" ]; then
  INSTALL_NOW=1
  shift
fi
REF="${1:-}"
NOTES="${2:-}"
if [ -z "$REF" ]; then
  git -C "$APP_DIR" fetch -q origin
  REF=origin/main
fi
SHA="$(git -C "$APP_DIR" rev-parse --verify --quiet "$REF^{commit}")" || { say "Không có commit '$REF'."; exit 1; }
BUILD="$(git -C "$APP_DIR" rev-list --count "$SHA")"
[ -n "$NOTES" ] || NOTES="$(git -C "$APP_DIR" log -1 --format=%s "$SHA")"
VERSION="${SMARTDOC_VERSION:-$("$HERE/next-version.sh")}"
say "Gửi bản $VERSION ($BUILD) từ ${SHA:0:8} tới Mac và iPhone."

# Đường dẫn app Mac đang cài: app đang chạy, không thì chỗ cài quen.
installed_mac_app() {
  if [ -n "${SMARTDOC_MAC_APP:-}" ]; then echo "$SMARTDOC_MAC_APP"; return; fi
  local running
  running="$(lsappinfo info -only bundlepath -app "$BUNDLE_ID" 2>/dev/null | sed -n 's/.*="\(.*\)"$/\1/p')"
  if [ -n "$running" ]; then echo "$running"; return; fi
  for candidate in /Applications/SmartDocScanner.app /Applications/BaNinQuet.app; do
    [ -d "$candidate" ] && { echo "$candidate"; return; }
  done
  echo /Applications/BaNinQuet.app
}

plist_value() { /usr/libexec/PlistBuddy -c "Print :$2" "$1/Contents/Info.plist" 2>/dev/null || true; }
# `lsappinfo` có lúc trả bundleID rỗng cho app đang chạy: đối chiếu thêm tiến trình theo gói app.
is_running() {
  lsappinfo info -only pid -app "$BUNDLE_ID" 2>/dev/null | grep -q 'pid = [0-9]' && return 0
  pgrep -f "$(installed_mac_app)/Contents/MacOS/" >/dev/null 2>&1
}

# Gửi một thông báo phân tán của macOS (chỉ tiến trình trên máy này nghe được) tới app Mac.
post() {
  /usr/bin/osascript -l JavaScript -e 'function run(argv) {
    ObjC.import("Foundation");
    $.NSDistributedNotificationCenter.defaultCenter.postNotificationNameObjectUserInfoDeliverImmediately(argv[0], $(), $(), true);
  }' "$1" >/dev/null
}

build_mac() {
  local src
  src="$(mktemp -d)"
  if ! git -C "$TOP" archive "$SHA:$PREFIX" App Packages | tar -x -C "$src"; then
    rm -rf "$src"
    say "Không chép được nguồn của ${SHA:0:8}."
    return 1
  fi
  local ok=0
  SMARTDOC_SRC="$src" SMARTDOC_REV="$SHA" SMARTDOC_OUT="$MAIN_APP_DIR/release" \
    SMARTDOC_DERIVED="$MAIN_APP_DIR/build/release" SMARTDOC_FEED="file://$MAIN_APP_DIR/release/latest.json" \
    "$HERE/build-release.sh" "$VERSION" "$NOTES" >&2 || ok=1
  rm -rf "$src"
  [ "$ok" -eq 0 ] || { say "Dựng app Mac lỗi."; return 1; }
  FRESH="$MAIN_APP_DIR/build/release/Build/Products/Release/BaNinQuet.app"
  [ "$(plist_value "$FRESH" CFBundleVersion)" = "$BUILD" ] || { say "Dựng app Mac lỗi (xem build-release.sh)."; return 1; }
  say "Mac: đã gửi bản $VERSION ($BUILD) vào $MAIN_APP_DIR/release."
}

# App Mac đang mở: bảo nó kiểm ngay để báo có bản mới, khỏi chờ lượt tự kiểm 30 phút.
announce_mac() {
  local app request
  app="$(installed_mac_app)"
  is_running || return 0
  request="$(plist_value "$app" SDCheckRequest)"
  if [ -n "$request" ]; then
    post "$request"
    say "Mac: app đang mở đã được báo có bản mới (nút Cập nhật có chấm đỏ)."
  else
    say "Mac: app đang mở là bản cũ chưa tự kiểm; trong app bấm Cập nhật phần mềm… › Cập nhật ngay (một lần)."
  fi
}

# Thay gói app khi app đang tắt: chép bản mới cạnh bản cũ, đổi chỗ, lỗi thì trả bản cũ.
replace_closed_app() {
  local app="$1" parent tmp backup
  parent="$(dirname "$app")"
  tmp="$parent/.BaNinQuet-new-$$.app"
  backup="$parent/.BaNinQuet-old-$$.app"
  rm -rf "$tmp"
  /usr/bin/ditto "$FRESH" "$tmp"
  [ -d "$app" ] && mv "$app" "$backup"
  if mv "$tmp" "$app"; then
    rm -rf "$backup"
  else
    rm -rf "$tmp"
    [ -d "$backup" ] && mv "$backup" "$app"
    return 1
  fi
}

# Chỉ với --cai-ngay.
install_mac() {
  local app have request waited=0
  app="$(installed_mac_app)"
  have="$(plist_value "$app" CFBundleVersion)"
  if [ -n "$have" ] && [ "$have" -ge "$BUILD" ] && [ "$(plist_value "$app" CFBundleShortVersionString)" = "$VERSION" ]; then
    say "Mac: $app đã ở bản $VERSION ($have)."
    return 0
  fi
  if ! is_running "$app"; then
    replace_closed_app "$app" || { say "Mac: không thay được $app."; return 1; }
    /usr/bin/open "$app"
    say "Mac: đã cài bản $VERSION ($BUILD) vào $app và mở app."
    return 0
  fi
  request="$(plist_value "$app" SDInstallRequest)"
  if [ -z "$request" ]; then
    say "Mac: app đang mở là bản cũ chưa biết lệnh tự cập nhật. Trong app bấm Cập nhật phần mềm… › Cập nhật ngay."
    return 1
  fi
  post "$request"
  say "Mac: đã bảo app tự cập nhật, chờ app thay xong…"
  while [ "$waited" -lt 180 ]; do
    sleep 2
    waited=$((waited + 2))
    [ "$(plist_value "$app" CFBundleVersion)" = "$BUILD" ] && { say "Mac: đã lên bản $VERSION ($BUILD)."; return 0; }
  done
  say "Mac: app chưa tự cập nhật sau 3 phút (đang quét hay có hộp thoại mở?). Trong app bấm Cập nhật phần mềm… ›"
  say "     Cập nhật ngay."
  return 1
}

failed=0
if [ "${SMARTDOC_SKIP_MAC:-}" != 1 ]; then
  # Mac dựng lỗi thì dừng, không gửi iPhone: hai bên phải có cùng bản để chọn.
  build_mac || { say "Dừng, chưa gửi bên nào."; exit 1; }
  if [ "$INSTALL_NOW" -eq 1 ]; then install_mac || failed=1; else announce_mac; fi
fi
if [ "${SMARTDOC_SKIP_IPHONE:-}" != 1 ]; then
  if SMARTDOC_PHONE_REF="$SHA" SMARTDOC_PHONE_VERSION="$VERSION" SMARTDOC_PHONE_NOTES="$NOTES" \
      "$HERE/iphone-install.sh" --publish; then
    if [ "$INSTALL_NOW" -eq 1 ]; then "$HERE/iphone-install.sh" --install-all || failed=1; fi
  else
    failed=1
  fi
fi
if [ "$failed" -ne 0 ]; then
  say "Chưa xong (xem các dòng trên)."
  exit 1
fi
if [ "$INSTALL_NOW" -eq 1 ]; then
  say "Xong: đã cài bản $VERSION ($BUILD) lên Mac và các iPhone với tới được."
else
  say "Xong: đã gửi bản $VERSION ($BUILD). Mac và iPhone báo có bản cập nhật; người dùng bấm Cập nhật ngay khi tiện."
fi
