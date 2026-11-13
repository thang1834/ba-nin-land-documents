#!/bin/sh
# Đẩy thư mục site/ lên GitHub Pages (repo riêng, chỉ chứa landing page và file tải về).
# Lần đầu: gh repo create stephhoang30/smartdoc-scanner-site --public
# Sau đó:  ./site/sync-downloads.sh && ./site/deploy.sh
set -e
REPO="${REPO:-stephhoang30/smartdoc-scanner-site}"
SITE="$(cd "$(dirname "$0")" && pwd)"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
git clone -q --depth 1 "git@github.com:$REPO.git" "$WORK" 2>/dev/null || git -C "$WORK" init -q -b main
find "$WORK" -mindepth 1 -maxdepth 1 ! -name .git -exec rm -rf {} +
cp -R "$SITE"/. "$WORK"/
rm -f "$WORK/deploy.sh" "$WORK/sync-downloads.sh"
touch "$WORK/.nojekyll"
cd "$WORK"
git add -A
git -c user.name=stephhoang30 -c user.email=bisadethur15@gmail.com commit -q -m "Deploy site $(date '+%Y-%m-%d %H:%M')" || { echo "Không có thay đổi."; exit 0; }
git remote get-url origin >/dev/null 2>&1 || git remote add origin "git@github.com:$REPO.git"
git push -q -u origin main
# Bật Pages lần đầu (bỏ qua nếu đã bật)
gh api -X POST "repos/$REPO/pages" -f build_type=legacy -f 'source[branch]=main' -f 'source[path]=/' >/dev/null 2>&1 || true
echo "Đã đẩy lên https://github.com/$REPO"
echo "Trang: https://$(echo "$REPO" | cut -d/ -f1).github.io/$(echo "$REPO" | cut -d/ -f2)/"
