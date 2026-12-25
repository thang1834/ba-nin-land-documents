#!/usr/bin/env bash
# Cài phần vận hành của máy chủ trung tâm (docs/quan-tri-may-chu.md): sao lưu ra Drive, thử khôi phục hằng tuần, tự kiểm 5 phút / lần,
# kho tệp lên Drive (khi đã bật), nhật ký có trần, dịch vụ tự chạy lại, khóa ssh root, cập nhật bảo mật tự khởi động lại máy. Chạy bằng root từ thư mục mã đã giải nén;
# chạy lại được (cap_nhat.sh gọi mỗi lần đổi bản; dua_len.py --chi-van-hanh gọi riêng) — không đè file cấu hình đã có.
#   bash cai_van_hanh.sh [<tên miền>] [--rust <tệp banin-van-hanh> | --python]
#                                          (không đưa tên miền thì lấy từ van_hanh.env đã có, hoặc tên đầu ở dòng đầu Caddyfile)
# Đưa tên miền thì ghi đè dòng TEN_MIEN của van_hanh.env đã có (đổi tên miền chính — 16/11/2026); các dòng khác không đụng.
# --rust <tệp>: dùng bản Rust của lệnh (nhị phân musl ARM64 `banin-van-hanh`, rust/crates/van_hanh) — chép vào
# /opt/banin/van_hanh/banin-van-hanh-rust; vỏ /usr/local/bin/banin-van-hanh chạy nó trước, nó thoát 75 (dòng lệnh dạng lạ) thì chạy bản
# Python. --python: bỏ bản Rust, về bản Python. Không đưa thì giữ lựa chọn đang có (mặc định: bản Python) — cap_nhat.sh gọi không đổi gì.
set -euo pipefail
NGUON="$(cd "$(dirname "$0")" && pwd)"
TEN_MIEN_DUA=''
RUST_DUA=''
VE_PYTHON=0
while [ $# -gt 0 ]; do
    case "$1" in
        --rust) RUST_DUA="${2:?--rust cần đường dẫn tệp banin-van-hanh}"; shift 2 ;;
        --python) VE_PYTHON=1; shift ;;
        *) TEN_MIEN_DUA="$1"; shift ;;
    esac
done
TEN_MIEN="$TEN_MIEN_DUA"
[ -n "$TEN_MIEN" ] || TEN_MIEN=$(sed -n 's/^TEN_MIEN=//p' /etc/banin/van_hanh.env 2>/dev/null || true)
# dòng đầu Caddyfile có thể là "tên1, tên2 {" (nhiều tên miền — cai_dat.sh): lấy tên đầu, bỏ dấu phẩy
[ -n "$TEN_MIEN" ] || TEN_MIEN=$(awk 'NF && $1 !~ /^#/ { sub(/,$/, "", $1); print $1; exit }' /etc/caddy/Caddyfile 2>/dev/null || true)

# Mã: tách khỏi /opt/banin/app để đổi bản app không làm mất lịch sao lưu (vẫn mượn kho.drive_rest của bản đang chạy)
install -d -m 755 /opt/banin/van_hanh
install -m 644 "$NGUON/van_hanh.py" /opt/banin/van_hanh/van_hanh.py
install -d -m 700 /var/lib/banin-van-hanh
# Bản Rust: thử chạy trước khi thay (dòng lệnh không có thì nhị phân đúng phải thoát 75 — nhường bản Python), hỏng thì giữ nguyên
if [ -n "$RUST_DUA" ]; then
    install -m 755 "$RUST_DUA" /opt/banin/van_hanh/banin-van-hanh-rust.moi       # 755: tệp chép từ Windows có thể chưa có bit chạy
    ma=0
    /opt/banin/van_hanh/banin-van-hanh-rust.moi khong-co-lenh >/dev/null 2>&1 || ma=$?
    if [ "$ma" -ne 75 ]; then
        rm -f /opt/banin/van_hanh/banin-van-hanh-rust.moi
        echo "cai_van_hanh: $RUST_DUA không chạy được trên máy này (mã $ma, cần 75) — giữ bản đang dùng" >&2
        exit 1
    fi
    mv -f /opt/banin/van_hanh/banin-van-hanh-rust.moi /opt/banin/van_hanh/banin-van-hanh-rust
elif [ "$VE_PYTHON" = 1 ]; then
    rm -f /opt/banin/van_hanh/banin-van-hanh-rust
fi
cat > /usr/local/bin/banin-van-hanh <<'EOF'
#!/bin/sh
# Bản Rust (/opt/banin/van_hanh/banin-van-hanh-rust, bật bằng cai_van_hanh.sh --rust) chạy trước; mã 75 = dòng lệnh nó không nhận
# chắc (trợ giúp, lỗi tham số…) → bản Python. Không có bản Rust: bản Python.
R=/opt/banin/van_hanh/banin-van-hanh-rust
if [ -x "$R" ]; then
    ma=0
    TZ=Asia/Ho_Chi_Minh "$R" "$@" || ma=$?
    [ "$ma" -eq 75 ] || exit "$ma"
fi
exec env PYTHONUTF8=1 PYTHONUNBUFFERED=1 TZ=Asia/Ho_Chi_Minh /opt/banin/venv/bin/python /opt/banin/van_hanh/van_hanh.py "$@"
EOF
chmod 755 /usr/local/bin/banin-van-hanh
# Vỏ lệnh quản trị banin-quan-tri (bản Rust khi `banin-van-hanh rust bat quan-tri`, còn lại bản Python): chép lại mỗi lần đưa bản
install -m 755 "$NGUON/banin-quan-tri" /usr/local/bin/banin-quan-tri

# Cấu hình (root, 600) — chỉ ghi lần đầu. Chủ đề ntfy ngẫu nhiên: ai biết tên thì đọc được tin, nên tin không mang dữ liệu người dùng
if [ ! -f /etc/banin/van_hanh.env ]; then
    (
        umask 077
        {
            echo "TEN_MIEN=${TEN_MIEN}"
            echo "NTFY_URL=https://ntfy.sh/banin-$(head -c 15 /dev/urandom | base32 | tr -d '=' | tr 'A-Z' 'a-z')"
            echo 'HC_URL='
        } > /etc/banin/van_hanh.env
    )
elif [ -n "$TEN_MIEN_DUA" ]; then
    if grep -q '^TEN_MIEN=' /etc/banin/van_hanh.env; then
        sed -i "s|^TEN_MIEN=.*|TEN_MIEN=${TEN_MIEN_DUA}|" /etc/banin/van_hanh.env
    else
        echo "TEN_MIEN=${TEN_MIEN_DUA}" >> /etc/banin/van_hanh.env
    fi
fi

# Khóa mã hóa bản dump CSDL (PC-2, /etc/banin/sao_luu_khoa — root, 600): sinh khi chưa có, có rồi thì không ghi đè; in dấu vân tay để
# đối chiếu bản sao khóa cất ở máy quản trị (docs/quan-tri-may-chu.md mục 3). Thiếu khóa thì sao-luu dừng, không tải bản thô lên Drive.
# Tệp khóa mất mà van_hanh.env đã ghi SAO_LUU_VAN_TAY (máy từng có khóa): khoa tao KHÔNG sinh khóa mới, in cảnh báo, thoát 1 — cài
# vẫn đi tiếp, sao lưu dừng (kiem-tra báo ntfy) tới khi chép lại bản sao khóa.
if ! /usr/local/bin/banin-van-hanh khoa tao; then
    echo "!!! CẢNH BÁO: chưa có khóa mã hóa bản sao lưu — sao lưu DỪNG tới khi chép lại bản sao khóa (docs/quan-tri-may-chu.md mục 3)" >&2
fi

# Lịch: sao lưu mỗi giờ (phút 05), thử khôi phục Chủ nhật 03:30 (giờ Việt Nam), tự kiểm mỗi 5 phút.
# MemoryMax=25% (12 GB: 3 GB, 28/11/2026, chưa đo): trần rộng cho mọi lượt chạy theo lịch (cả banin-kho-drive / muc-luc / ban-giao dưới đây) — tải lên Drive theo khúc, pg_dump / pg_restore
# chỉ là phía khách (tiến trình PostgreSQL nằm ở dịch vụ của nó), nên một lượt hỏng không kéo API / PostgreSQL vào hết bộ nhớ
don_vi() {   # <tên> <mô tả> <lệnh> <lịch [OnCalendar=…|OnUnitActiveSec=…]> [thêm vào [Service]]
    cat > "/etc/systemd/system/$1.service" <<EOF
[Unit]
Description=$2
After=network-online.target postgresql.service
Wants=network-online.target

[Service]
Type=oneshot
ExecStart=/usr/local/bin/banin-van-hanh $3
Nice=10
IOSchedulingClass=idle
MemoryMax=25%
${5:-}
EOF
    cat > "/etc/systemd/system/$1.timer" <<EOF
[Unit]
Description=$2 (lịch)

[Timer]
$4
Persistent=true

[Install]
WantedBy=timers.target
EOF
}
don_vi banin-sao-luu 'Ba Nin - sao luu ra Drive' sao-luu $'OnCalendar=*-*-* *:05:00 Asia/Ho_Chi_Minh\nRandomizedDelaySec=5min' 'TimeoutStartSec=6h'
don_vi banin-thu-khoi-phuc 'Ba Nin - thu khoi phuc ban sao luu' 'khoi-phuc --thu' 'OnCalendar=Sun *-*-* 03:30 Asia/Ho_Chi_Minh' 'TimeoutStartSec=1h'
don_vi banin-kiem-tra 'Ba Nin - tu kiem may chu' kiem-tra $'OnBootSec=2min\nOnUnitActiveSec=5min' 'TimeoutStartSec=2min'

# Kho tệp: Drive giữ bản gốc, đĩa là bộ đệm (trung_tam/kho_drive.py) — chỉ bật khi trung_tam.env có TRUNG_TAM_KHO_DRIVE_TOKEN (cách bật:
# docs/quan-tri-may-chu.md mục 3). Dùng chung token với sao lưu: nhóm banin đọc được (API tải tệp đã bị dọn, timer đưa tệp lên).
# Timer banin-kho-drive tắt có chủ đích thì deploy không bật lại (#1078): có tệp dấu /etc/banin/kho-drive-tat, hoặc timer đã có từ
# trước mà đang disabled/masked/masked-runtime, đều giữ tắt (muc-luc / ban-giao vẫn theo token như cũ). Đọc trạng thái TRƯỚC khi ghi
# đè unit ở dưới, và hỏi systemctl thẳng chứ không xét tệp unit có tồn tại không: timer masked là symlink trỏ /dev/null nên
# [ -f ... ] sai — xét tệp thì masked trông như cài lần đầu và deploy lại enable (systemctl từ chối unit masked, script hỏng).
# Cài lần đầu (is-enabled trả not-found/rỗng) và đang enabled thì bật như trước. Bật lại: xóa tệp dấu rồi
# systemctl enable --now banin-kho-drive.timer (masked thì unmask trước, xem thông báo ở bat_timer_drive).
KHO_DRIVE_TAT="${BANIN_KHO_DRIVE_TAT:-/etc/banin/kho-drive-tat}"
KHO_TIMER_TRUOC=$(systemctl is-enabled banin-kho-drive.timer 2>/dev/null || true)
bat_timer_drive() {
    if [ -z "$KHO_DRIVE" ]; then
        systemctl disable -q --now banin-kho-drive.timer banin-muc-luc.timer banin-ban-giao.timer 2>/dev/null || true
        return
    fi
    systemctl enable -q --now banin-muc-luc.timer banin-ban-giao.timer
    if [ "$KHO_TIMER_TRUOC" = masked ] || [ "$KHO_TIMER_TRUOC" = masked-runtime ]; then
        # Masked: disable/enable đều không áp được; chỉ dừng lượt đang chạy (nếu có) và giữ nguyên masked.
        systemctl stop banin-kho-drive.timer 2>/dev/null || true
        echo "cai_van_hanh: banin-kho-drive.timer đang masked có chủ đích — giữ masked, không bật (bật lại: rm -f $KHO_DRIVE_TAT && systemctl unmask banin-kho-drive.timer && bash cai_van_hanh.sh)"
    elif [ -e "$KHO_DRIVE_TAT" ] || [ "$KHO_TIMER_TRUOC" = disabled ]; then
        systemctl disable -q --now banin-kho-drive.timer
        echo "cai_van_hanh: banin-kho-drive.timer đang tắt có chủ đích — giữ tắt (bật lại: rm -f $KHO_DRIVE_TAT && systemctl enable --now banin-kho-drive.timer)"
    else
        systemctl enable -q --now banin-kho-drive.timer
    fi
}
cat > /etc/systemd/system/banin-kho-drive.service <<'EOF'
[Unit]
Description=Ba Nin - kho tep len Drive, don bo dem
After=network-online.target
Wants=network-online.target

[Service]
Type=oneshot
User=banin
Group=banin
WorkingDirectory=/opt/banin/app
EnvironmentFile=/etc/banin/trung_tam.env
EnvironmentFile=-/etc/banin/rust.env
Environment=PYTHONUTF8=1 PYTHONUNBUFFERED=1 HOME=/var/lib/banin TZ=Asia/Ho_Chi_Minh
ExecStart=/opt/banin/venv/bin/python -m trung_tam.kho_drive dong-bo
TimeoutStartSec=6h
Nice=10
IOSchedulingClass=idle
MemoryMax=25%
NoNewPrivileges=true
PrivateTmp=true
ProtectSystem=full
ProtectHome=true
EOF
# Timer đang masked (symlink -> /dev/null): ghi đè bằng cat > chỉ ghi vào /dev/null, unit vẫn masked mà lịch mới không vào —
# giữ nguyên symlink, không đụng cấu hình tắt; unmask xong chạy lại script này thì unit được ghi như thường (#1078).
if [ -L /etc/systemd/system/banin-kho-drive.timer ] && [ "$(readlink /etc/systemd/system/banin-kho-drive.timer)" = /dev/null ]; then
    echo "cai_van_hanh: banin-kho-drive.timer đang masked — giữ nguyên, không ghi đè unit"
else
    cat > /etc/systemd/system/banin-kho-drive.timer <<'EOF'
[Unit]
Description=Ba Nin - kho tep len Drive (lich)

[Timer]
OnBootSec=3min
OnUnitInactiveSec=2min

[Install]
WantedBy=timers.target
EOF
fi
# Thư mục "Bá Nin — Dữ liệu" trên Drive (trung_tam/muc_luc_drive.py): như dịch vụ trên, lệnh muc-luc, 15 phút / lần
sed -e 's/kho tep len Drive, don bo dem/thu muc Du lieu tren Drive/' -e 's/kho_drive dong-bo/kho_drive muc-luc/' \
    /etc/systemd/system/banin-kho-drive.service > /etc/systemd/system/banin-muc-luc.service
cat > /etc/systemd/system/banin-muc-luc.timer <<'EOF'
[Unit]
Description=Ba Nin - thu muc Du lieu tren Drive (lich)

[Timer]
OnBootSec=10min
OnUnitInactiveSec=15min

[Install]
WantedBy=timers.target
EOF
# Bàn giao tự động lên Drive (trung_tam/ban_giao_drive.py): báo cáo Bước 5 vừa xuất → thư mục "Bàn giao tự động — <xã>", 2 phút / lần
sed -e 's/kho tep len Drive, don bo dem/ban giao tu dong len Drive/' -e 's/kho_drive dong-bo/kho_drive ban-giao/' \
    /etc/systemd/system/banin-kho-drive.service > /etc/systemd/system/banin-ban-giao.service
cat > /etc/systemd/system/banin-ban-giao.timer <<'EOF'
[Unit]
Description=Ba Nin - ban giao tu dong len Drive (lich)

[Timer]
OnBootSec=4min
OnUnitInactiveSec=2min

[Install]
WantedBy=timers.target
EOF
# Việc nền theo lịch ra khỏi tiến trình API (KT-5, trung_tam/lich_nen.py): Báo cáo ngày 23:00, Sổ theo dõi / Danh sách phân loại lên
# Google Sheet 5 phút một lượt. CHỈ SINH, KHÔNG BẬT — bật / tắt bằng tay (docs/quan-tri-may-chu.md mục 8): chưa bật thì luồng nền trong
# API chạy như cũ; bật timer nào thì luồng đó trong API tự thôi (lich_nen.da_bat_timer). Lần chạy sau của script này giữ nguyên bật / tắt.
# ExecStart qua vỏ banin-lich-nen: BANIN_LICH_RUST=1 (rust.env, `banin-van-hanh rust bat lich`) thì bao-cao-ngay chạy cả lượt bằng Rust;
# SyslogIdentifier: nhật ký mang tên việc (ExecStart là /bin/sh thì journald ghi "sh").
for lv in bao-cao-ngay so-theo-doi-sheet phan-loai-sheet; do
    sed -e "s/kho tep len Drive, don bo dem/lich nen $lv/" -e 's/TimeoutStartSec=6h/TimeoutStartSec=1h/' \
        -e "s|^ExecStart=.*|ExecStart=/bin/sh /opt/banin/app/trung_tam/trien_khai/banin-lich-nen $lv\nSyslogIdentifier=banin-$lv|" \
        /etc/systemd/system/banin-kho-drive.service > "/etc/systemd/system/banin-$lv.service"
done
cat > /etc/systemd/system/banin-bao-cao-ngay.timer <<'EOF'
[Unit]
Description=Ba Nin - lich nen bao-cao-ngay (lich)

[Timer]
# như luồng cũ trong API: máy tắt đúng 23:00 thì hôm đó không chạy bù (không Persistent)
OnCalendar=*-*-* 23:00:00 Asia/Ho_Chi_Minh

[Install]
WantedBy=timers.target
EOF
for lv in so-theo-doi-sheet phan-loai-sheet; do
    cat > "/etc/systemd/system/banin-$lv.timer" <<EOF
[Unit]
Description=Ba Nin - lich nen $lv (lich)

[Timer]
OnBootSec=5min
OnUnitInactiveSec=5min

[Install]
WantedBy=timers.target
EOF
done
# Tự dọn theo hạn lưu (BM-13, trung_tam/han_luu.py): mỗi đêm 02:40. Timer luôn bật; việc chỉ làm theo TRUNG_TAM_HAN_LUU của trung_tam.env
# (mặc định tat — không làm gì; thu — chỉ liệt kê vào nhật ký; bat — xóa). Không đụng Drive. Chỉ bản Python (không qua vỏ Rust).
sed -e 's/kho tep len Drive, don bo dem/tu don theo han luu/' -e 's/TimeoutStartSec=6h/TimeoutStartSec=1h/' \
    -e 's|^ExecStart=.*|ExecStart=/opt/banin/venv/bin/python -m trung_tam.han_luu|' \
    /etc/systemd/system/banin-kho-drive.service > /etc/systemd/system/banin-han-luu.service
cat > /etc/systemd/system/banin-han-luu.timer <<'EOF'
[Unit]
Description=Ba Nin - tu don theo han luu (lich)

[Timer]
OnCalendar=*-*-* 02:40:00 Asia/Ho_Chi_Minh
Persistent=true

[Install]
WantedBy=timers.target
EOF
KHO_DRIVE=$(sed -n 's/^TRUNG_TAM_KHO_DRIVE_TOKEN=//p' /etc/banin/trung_tam.env 2>/dev/null || true)
if [ -n "$KHO_DRIVE" ] && [ -f "$KHO_DRIVE" ]; then
    chgrp banin "$KHO_DRIVE"
    chmod 640 "$KHO_DRIVE"
fi

# Dịch vụ nền tự chạy lại khi chết (banin-api / banin-tho đã có Restart= trong file .service của chúng)
for dv in postgresql@.service caddy.service; do
    install -d "/etc/systemd/system/${dv}.d"
    printf '[Unit]\nStartLimitIntervalSec=0\n\n[Service]\nRestart=on-failure\nRestartSec=5\n' > "/etc/systemd/system/${dv}.d/banin.conf"
done

# Nhật ký systemd: trần 1 GB (mặc định 10 % đĩa, tối đa 4 GB); PostgreSQL đã có logrotate của gói, Caddy ghi vào journald
install -d /etc/systemd/journald.conf.d
printf '[Journal]\nSystemMaxUse=1G\n' > /etc/systemd/journald.conf.d/banin.conf
systemctl restart systemd-journald

# ssh: chỉ đăng nhập bằng khóa, không vào thẳng root (người dùng ubuntu + sudo vẫn như cũ). Kiểm cấu hình trước khi nạp lại.
printf 'PermitRootLogin no\nPasswordAuthentication no\nKbdInteractiveAuthentication no\n' > /etc/ssh/sshd_config.d/60-banin.conf
sshd -t
systemctl reload ssh

# Cập nhật bảo mật tự động (gói unattended-upgrades của Ubuntu đã bật hằng ngày): cần khởi động lại thì tự làm lúc 03:30 giờ Việt Nam
# (máy đặt giờ UTC → 20:30), chỉ khi không ai đăng nhập ssh
cat > /etc/apt/apt.conf.d/52banin-tu-khoi-dong-lai <<'EOF'
Unattended-Upgrade::Automatic-Reboot "true";
Unattended-Upgrade::Automatic-Reboot-WithUsers "false";
Unattended-Upgrade::Automatic-Reboot-Time "20:30";
EOF

systemctl daemon-reload
systemctl enable -q --now banin-sao-luu.timer banin-thu-khoi-phuc.timer banin-kiem-tra.timer banin-han-luu.timer
bat_timer_drive
BAN_LENH=Python
[ -x /opt/banin/van_hanh/banin-van-hanh-rust ] && BAN_LENH=Rust
echo "cai_van_hanh: xong (${TEN_MIEN:-chưa có tên miền}; lệnh banin-van-hanh: bản $BAN_LENH)"
