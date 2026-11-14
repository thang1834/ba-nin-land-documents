#!/bin/bash
# Cập nhật Bá Nin Quét trên Mac và mọi iPhone đã ghép từ CÙNG một commit, cùng số build: hai bên không bao giờ lệch bản
# (đồng bộ đơn báo "Bá Nin Quét trên Mac và iPhone khác bản" khi một bên có trường mới mà bên kia chưa biết).
#
# Dùng (từ thư mục ba-nin-quet/, ở thư mục chính hay worktree đều được):
#   scripts/update-all.sh                       origin/main vừa fetch
#   scripts/update-all.sh <nhánh|commit>        bản đó; bản chưa commit: git add file mới rồi
#                                               scripts/update-all.sh "$(git stash create 'cập nhật')"
#   scripts/update-all.sh <ref> "<ghi chú>"     ghi chú hiện ở hộp Cập nhật của app Mac
#
# Các bước:
#   1. Chép nguồn sạch của ref, dựng app Mac bằng scripts/build-release.sh vào release/ của thư mục chính (nguồn cập nhật
#      của app Mac đang cài), số build = số commit của ref.
#   2. App Mac đang mở: bảo nó tự cập nhật (thông báo `SDInstallRequest` trong Info.plist) — app làm như bấm Cập nhật app…
#      › Cập nhật ngay: kiểm chữ ký, ghi nốt đơn, thay app rồi tự mở lại; đang quét thì hộp Cập nhật báo bận, bấm lại sau.
#      App đang tắt: thay thẳng gói app rồi mở. App đang mở là bản cũ chưa biết lệnh: nhắc bấm tay một lần.
#   3. scripts/iphone-install.sh cùng ref lên mọi iPhone với tới được. Máy đang khóa hay khác Wi‑Fi thì lượt tự gia hạn
#      (15 phút một lần) cài cho nó khi máy sẵn sàng.
#
# Biến môi trường: SMARTDOC_MAC_APP (đường dẫn app Mac đang cài, mặc định app đang chạy hoặc /Applications/SmartDocScanner.app,
#   /Applications/BaNinQuet.app), SMARTDOC_SKIP_IPHONE=1 (chỉ Mac), SMARTDOC_SKIP_MAC=1 (chỉ iPhone); các biến của
#   build-release.sh và iphone-install.sh.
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

REF="${1:-}"
NOTES="${2:-}"
if [ -z "$REF" ]; then
  git -C "$APP_DIR" fetch -q origin
  REF=origin/main
fi
SHA="$(git -C "$APP_DIR" rev-parse --verify --quiet "$REF^{commit}")" || { say "Không có commit '$REF'."; exit 1; }
BUILD="$(git -C "$APP_DIR" rev-list --count "$SHA")"
[ -n "$NOTES" ] || NOTES="$(git -C "$APP_DIR" log -1 --format=%s "$SHA")"
say "Cập nhật Mac và iPhone lên ${SHA:0:8} (build $BUILD)."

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
is_running() { lsappinfo info -only pid -app "$BUNDLE_ID" 2>/dev/null | grep -q 'pid = [0-9]'; }

build_mac() {
  local src
  src="$(mktemp -d)"
  if ! git -C "$TOP" archive "$SHA:$PREFIX" App Packages VERSION | tar -x -C "$src"; then
    rm -rf "$src"
    say "Không chép được nguồn của ${SHA:0:8}."
    return 1
  fi
  local ok=0
  SMARTDOC_SRC="$src" SMARTDOC_REV="$SHA" SMARTDOC_OUT="$MAIN_APP_DIR/release" \
    SMARTDOC_DERIVED="$MAIN_APP_DIR/build/release" SMARTDOC_FEED="file://$MAIN_APP_DIR/release/latest.json" \
    "$HERE/build-release.sh" "" "$NOTES" >&2 || ok=1
  rm -rf "$src"
  [ "$ok" -eq 0 ] || { say "Dựng app Mac lỗi."; return 1; }
  FRESH="$MAIN_APP_DIR/build/release/Build/Products/Release/BaNinQuet.app"
  [ "$(plist_value "$FRESH" CFBundleVersion)" = "$BUILD" ] || { say "Dựng app Mac lỗi (xem build-release.sh)."; return 1; }
  say "Mac: đã dựng build $BUILD vào $MAIN_APP_DIR/release."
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

install_mac() {
  local app have request waited=0
  app="$(installed_mac_app)"
  have="$(plist_value "$app" CFBundleVersion)"
  if [ -n "$have" ] && [ "$have" -ge "$BUILD" ]; then
    say "Mac: $app đã ở build $have."
    return 0
  fi
  if ! is_running; then
    replace_closed_app "$app" || { say "Mac: không thay được $app."; return 1; }
    /usr/bin/open "$app"
    say "Mac: đã cài build $BUILD vào $app và mở app."
    return 0
  fi
  request="$(plist_value "$app" SDInstallRequest)"
  if [ -z "$request" ]; then
    say "Mac: app đang mở là bản cũ chưa biết lệnh tự cập nhật. Trong app bấm Cập nhật app… › Cập nhật ngay (một lần;"
    say "     từ bản này về sau script tự cài)."
    return 1
  fi
  /usr/bin/osascript -l JavaScript -e 'function run(argv) {
    ObjC.import("Foundation");
    $.NSDistributedNotificationCenter.defaultCenter.postNotificationNameObjectUserInfoDeliverImmediately(argv[0], $(), $(), true);
  }' "$request" >/dev/null
  say "Mac: đã bảo app tự cập nhật, chờ app thay xong…"
  while [ "$waited" -lt 180 ]; do
    sleep 2
    waited=$((waited + 2))
    [ "$(plist_value "$app" CFBundleVersion)" = "$BUILD" ] && { say "Mac: đã lên build $BUILD."; return 0; }
  done
  say "Mac: app chưa tự cập nhật sau 3 phút (đang quét hay có hộp thoại mở?). Xem hộp Cập nhật trong app, hoặc bấm"
  say "     Cập nhật app… › Cập nhật ngay."
  return 1
}

failed=0
if [ "${SMARTDOC_SKIP_MAC:-}" != 1 ]; then
  # Mac dựng lỗi thì dừng, không cài iPhone: cài một bên là hai bên lệch bản. Dựng được mà app chưa thay (đang quét, bản
  # cũ chưa biết lệnh) thì vẫn cài iPhone — bản Mac đã nằm ở nguồn cập nhật, bấm một nút là cùng bản.
  build_mac || { say "Dừng, chưa cài bên nào."; exit 1; }
  install_mac || failed=1
fi
if [ "${SMARTDOC_SKIP_IPHONE:-}" != 1 ]; then
  SMARTDOC_PHONE_REF="$SHA" "$HERE/iphone-install.sh" || failed=1
fi
if [ "$failed" -eq 0 ]; then
  say "Xong: Mac và iPhone cùng build $BUILD."
else
  say "Chưa đủ hai bên (xem các dòng trên). iPhone chưa với tới thì lượt tự gia hạn cài khi máy sẵn sàng."
  exit 1
fi
