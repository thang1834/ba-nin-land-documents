#!/usr/bin/env bash
# Cài máy chủ trung tâm lần đầu trên Ubuntu 24.04 (docs/may-chu-trung-tam.md mục 9). Chạy bằng root; chạy lại được, không đè
# thứ đã có (CSDL, file cấu hình). dua_len.py --cai-dat gọi script này trước cap_nhat.sh.
#   bash cai_dat.sh <tên miền chính>[,<tên miền khác>…] [<client ID Google, phân cách dấu phẩy>]
# Nhiều tên miền (16/11/2026: app.banin.id.vn cùng 129-221-140-229.sslip.io): Caddy nhận HTTPS ở mọi tên; tên ĐẦU là tên chính (dòng đầu
# Caddyfile — cai_van_hanh.sh lấy làm TEN_MIEN tự kiểm chứng chỉ khi chưa có van_hanh.env). Cài lại phải đưa đủ các tên, không thì tên
# bỏ sót mất HTTPS.
set -euo pipefail
TEN_MIEN="${1:?Thiếu tên miền (ví dụ app.banin.id.vn,203-0-113-7.sslip.io)}"
[[ "$TEN_MIEN" =~ ^[A-Za-z0-9.-]+(,[A-Za-z0-9.-]+)*$ ]] || { echo "cai_dat: tên miền sai dạng: ${TEN_MIEN} (tên1,tên2… không dấu cách)" >&2; exit 2; }
DIA_CHI_CADDY="${TEN_MIEN//,/, }"
CLIENT_IDS="${2:-}"
export DEBIAN_FRONTEND=noninteractive

# PostgreSQL = CSDL; LibreOffice bản không giao diện = Bước 5 tính lại công thức báo cáo; Caddy = HTTPS (tự xin và gia hạn chứng thư)
apt-get update -q
apt-get install -y -q postgresql python3-venv libreoffice-calc-nogui caddy

# Dịch vụ chạy bằng người dùng riêng, không đăng nhập được; thư mục nhà giữ kho tệp
id banin >/dev/null 2>&1 || useradd --system --home-dir /var/lib/banin --create-home --shell /usr/sbin/nologin banin
install -d -o banin -g banin -m 700 /var/lib/banin /var/lib/banin/kho_tep /var/lib/banin/ban_app /var/lib/banin/goi_ma
install -d -m 755 /opt/banin /opt/banin/rust

# CSDL: role trùng tên người dùng hệ thống → vào qua socket của máy (peer), không có mật khẩu nào để lộ; PostgreSQL chỉ nghe 127.0.0.1
co() { runuser -u postgres -- psql -tAc "$1" | grep -q 1; }
co "select 1 from pg_roles where rolname = 'banin'" || runuser -u postgres -- createuser banin
co "select 1 from pg_database where datname = 'banin'" || runuser -u postgres -- createdb -O banin banin
# pg_stat_statements (truy vấn chậm — docs/quan-tri-may-chu.md mục 4): chỉ KIỂM, không sửa cấu hình, không khởi động lại PostgreSQL. Đã
# nạp qua shared_preload_libraries thì tạo extension trong CSDL banin; chưa thì in cách bật (người dùng quyết lúc khởi động lại). psql
# hỏng ở bước này chỉ cảnh báo — không làm hỏng lượt cài (set -e: lệnh trong điều kiện if / trước || không dừng script).
if ! nap="$(runuser -u postgres -- psql -tAc 'show shared_preload_libraries')"; then
  echo 'cai_dat: cảnh báo: không đọc được shared_preload_libraries — bỏ qua bước pg_stat_statements' >&2
elif [[ "$nap" == *pg_stat_statements* ]]; then
  runuser -u postgres -- psql -d banin -qc 'CREATE EXTENSION IF NOT EXISTS pg_stat_statements' || echo 'cai_dat: cảnh báo: không tạo được extension pg_stat_statements — xem docs/quan-tri-may-chu.md mục 4' >&2
else
  echo 'cai_dat: pg_stat_statements chưa nạp — cách bật (phải khởi động lại PostgreSQL): docs/quan-tri-may-chu.md mục 4'
fi

# Cấu hình của hai dịch vụ — chỉ ghi lần đầu (sửa tay về sau không bị đè)
install -d -o root -g banin -m 750 /etc/banin
if [ ! -f /etc/banin/trung_tam.env ]; then
    {
        echo 'TRUNG_TAM_DB_URL=postgresql+psycopg:///banin?host=/var/run/postgresql'
        echo 'TRUNG_TAM_KHO_TEP=/var/lib/banin/kho_tep'
        echo "TRUNG_TAM_GOOGLE_CLIENT_IDS=${CLIENT_IDS}"
    } > /etc/banin/trung_tam.env
    chown root:banin /etc/banin/trung_tam.env
    chmod 640 /etc/banin/trung_tam.env
fi
# Khóa cấu hình thêm về sau: máy đã cài từ trước chỉ được nối dòng còn thiếu (không đụng dòng đã có)
grep -q '^TRUNG_TAM_BAN_APP=' /etc/banin/trung_tam.env || echo 'TRUNG_TAM_BAN_APP=/var/lib/banin/ban_app' >> /etc/banin/trung_tam.env
grep -q '^TRUNG_TAM_GOI_MA=' /etc/banin/trung_tam.env || echo 'TRUNG_TAM_GOI_MA=/var/lib/banin/goi_ma' >> /etc/banin/trung_tam.env

# Lệnh quản trị (trung_tam/quan_tri.py) chạy bằng người dùng và cấu hình của dịch vụ:  sudo banin-quan-tri them-nguoi --email … --vai admin
# (vỏ trung_tam/trien_khai/banin-quan-tri: bản Rust khi đã `banin-van-hanh rust bat quan-tri`; cai_van_hanh.sh chép lại mỗi lần đưa bản)
install -m 755 "$(dirname "$0")/banin-quan-tri" /usr/local/bin/banin-quan-tri

# Tường lửa trong máy: ảnh Ubuntu của Oracle chỉ mở cổng 22, phải chèn 80 / 443 TRƯỚC dòng REJECT. Còn một lớp nữa ở mạng ảo của
# Oracle (Security List của subnet) — mở riêng, mục 9.
if ! iptables -C INPUT -p tcp -m state --state NEW -m multiport --dports 80,443 -j ACCEPT 2>/dev/null; then
    dong=$(iptables -L INPUT --line-numbers -n | awk '$2 == "REJECT" { print $1; exit }')
    iptables -I INPUT "${dong:-1}" -p tcp -m state --state NEW -m multiport --dports 80,443 -j ACCEPT
    command -v netfilter-persistent >/dev/null && netfilter-persistent save
fi

# Caddy: nhận HTTPS ở các tên miền, chuyển vào API đang nghe 127.0.0.1:8600. KHÔNG nén luồng sự kiện (/api/v1/su-kien): bộ nén giữ các
# khối nhỏ (một sự kiện, dòng ": ping") trong bộ đệm, app nối được mà không nhận được gì (đo 15/11/2026 với Caddy 2.6.2).
# request_body: chặn thân yêu cầu lớn ngay ở Caddy (cả thân không có Content-Length) — trên trần 300 MB của máy chủ (trung_tam/bao_mat.py)
# một chút để thân vừa quá trần vẫn tới máy chủ và nhận câu báo tiếng Việt. HSTS: trình duyệt đã vào bằng HTTPS thì không bao giờ thử HTTP,
# kể cả các tên miền con (includeSubDomains — BM-8, 28/11/2026).
cat > /etc/caddy/Caddyfile <<EOF
${DIA_CHI_CADDY} {
	request_body {
		max_size 320MiB
	}
	header Strict-Transport-Security "max-age=31536000; includeSubDomains"
	@nen not path /api/v1/su-kien
	encode @nen zstd gzip
	reverse_proxy 127.0.0.1:8600
}
EOF
systemctl enable -q caddy
systemctl reload caddy 2>/dev/null || systemctl restart caddy
# Cửa Rust đang bật (banin-van-hanh rust bat cua): Caddyfile vừa ghi lại trỏ thẳng Python — trỏ lại vào cửa
if systemctl is-enabled -q banin-cua 2>/dev/null && command -v banin-van-hanh >/dev/null; then
    banin-van-hanh rust bat cua || echo 'cai_dat: CẢNH BÁO — chưa trỏ lại Caddy vào cửa Rust (Caddy đang gửi thẳng Python)'
fi
echo "cai_dat: xong (${DIA_CHI_CADDY})"
