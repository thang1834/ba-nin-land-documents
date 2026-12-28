#!/usr/bin/env bash
# Trình duyệt in PDF đơn của trang Nhập đơn trên bản web (docs/may-chu-trung-tam.md mục 5q, 9): core/don_dang_ky.pdf_from_html tìm lệnh
# `chromium` trên PATH. Ubuntu 24.04 chỉ có Chromium dạng snap (snap không thấy /tmp của dịch vụ) → dùng Chrome for Testing bản
# Playwright (có cả arm64 cho máy Oracle), cài vào /opt/banin/trinh_duyet, /usr/local/bin/chromium trỏ vào đó.
# Phông thay phông Windows cùng cỡ chữ: Caladea = Cambria (đơn), Liberation Serif = Times New Roman (Thông báo kết quả) — đo 16/11/2026
# trên Ubuntu 24.04: đơn một thửa 1 trang, nhiều thửa 2 trang, như Edge trên Windows.
# Chạy bằng root; cap_nhat.sh gọi mỗi lần cập nhật — đã đúng bản PLAYWRIGHT thì không tải lại (lần đầu ~200 MB, 1–3 phút).
set -euo pipefail
PLAYWRIGHT=1.65.2
GOC=/opt/banin
export DEBIAN_FRONTEND=noninteractive

# Sandbox Chromium (#1033, bảo mật chặt 28/12/2026): mã gọi Chromium KHÔNG còn --no-sandbox, dịch vụ chạy người dùng
# riêng banin. Ubuntu 24.04 chặn không gian tên người dùng của tiến trình chưa có profile AppArmor
# (kernel.apparmor_restrict_unprivileged_userns=1) nên cấp quyền userns cho đúng nhị phân Chrome for Testing bằng
# profile unconfined (chỉ mở userns, không siết thêm). Chạy mỗi lần cap_nhat.sh gọi, kể cả khi trình duyệt đã đúng bản.
cai_profile_apparmor() {
    command -v apparmor_parser >/dev/null 2>&1 || return 0
    [ -d /etc/apparmor.d ] || return 0
    local tep=/etc/apparmor.d/banin-chromium tam
    tam=$(mktemp)
    cat > "$tam" <<'EOF'
# Bá Nin — sandbox Chromium in PDF (#1033): chỉ cấp quyền tạo không gian tên người dùng cho Chrome for Testing
# (cai_trinh_duyet.sh cài vào /opt/banin/trinh_duyet), còn lại unconfined như tiến trình thường.
abi <abi/4.0>,
include <tunables/global>

profile banin-chromium /opt/banin/trinh_duyet/**/chrome flags=(unconfined) {
  userns,
  include if exists <local/banin-chromium>
}
EOF
    if ! cmp -s "$tam" "$tep" 2>/dev/null; then
        install -m 644 "$tam" "$tep"
        apparmor_parser -r "$tep" || echo 'cai_trinh_duyet: CẢNH BÁO — nạp profile AppArmor banin-chromium hỏng, sandbox Chromium có thể không chạy'
    fi
    rm -f "$tam"
}
cai_profile_apparmor

thieu=()
for goi in libatomic1 fonts-liberation fonts-crosextra-caladea fonts-crosextra-carlito; do
    dpkg -s "$goi" >/dev/null 2>&1 || thieu+=("$goi")
done
if [ ${#thieu[@]} -gt 0 ]; then
    apt-get update -q
    apt-get install -y -q "${thieu[@]}"         # libatomic1: node đi kèm Playwright cần
fi

if [ -x /usr/local/bin/chromium ] && [ "$(cat $GOC/trinh_duyet/.phien_ban 2>/dev/null)" = "$PLAYWRIGHT" ]; then
    exit 0
fi
[ -x $GOC/playwright/bin/python ] || python3 -m venv $GOC/playwright
$GOC/playwright/bin/pip install -q --disable-pip-version-check "playwright==${PLAYWRIGHT}"
PLAYWRIGHT_BROWSERS_PATH=$GOC/trinh_duyet $GOC/playwright/bin/python -m playwright install --with-deps --no-shell chromium
chrome=$(find $GOC/trinh_duyet -type f -name chrome -perm -u+x | sort | tail -1)
[ -n "$chrome" ] || { echo "cai_trinh_duyet: không thấy Chromium sau khi cài" >&2; exit 1; }
ln -sf "$chrome" /usr/local/bin/chromium
echo "$PLAYWRIGHT" > $GOC/trinh_duyet/.phien_ban
echo "cai_trinh_duyet: $(chromium --version 2>/dev/null || echo "$chrome")"
