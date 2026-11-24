#!/usr/bin/env bash
# Đổi sang bản mã mới trên máy chủ trung tâm (docs/may-chu-trung-tam.md mục 9). Chạy bằng root, sau khi dua_len.py đã giải nén
# bản mới vào /opt/banin/moi:  bash cap_nhat.sh <mã bản> [<sha256 của banin-phu-phan-loai gửi một mình — dua_len.py --rust>]
# Thứ tự: cài thư viện, cài phần Rust nếu gửi kèm (/opt/banin/moi/rust — dịch vụ cũ vẫn chạy) → dừng dịch vụ → đổi thư mục → nâng
# cấu trúc CSDL → rust.env → chạy lại (cửa Rust chỉ khi đang bật) → phần vận hành (cai_van_hanh.sh) → kiểm sống.
# Bản cũ nằm lại /opt/banin/cu tới lần cập nhật sau. Việc đang làm dở của máy làm việc hết hạn thuê thì được nhận lại (mục 5e).
set -euo pipefail
BAN="${1:-?}"
GOC=/opt/banin
MOI=$GOC/moi
APP=$GOC/app
PY=$GOC/venv/bin/python
VH_RUST=$GOC/van_hanh/banin-van-hanh-rust
# Lệnh vận hành (rust cai, rust chuan-bi): bản Rust đã bật (cai_van_hanh.sh --rust) → qua lệnh đã cài `banin-van-hanh` (vỏ chạy bản Rust,
# mã 75 → bản Python). Chưa bật, hay chưa có lệnh (lần cài đầu) → van_hanh.py của BẢN MỚI ($1) như trước — không qua vỏ: bản Python vỏ
# gọi (/opt/banin/van_hanh/van_hanh.py) là của bản cũ tới khi cai_van_hanh.sh ở cuối script này chép bản mới. Mã thoát giữ nguyên.
van_hanh() {
    local py=$1
    shift
    if [ -x "$VH_RUST" ] && command -v banin-van-hanh >/dev/null; then
        banin-van-hanh "$@"
    else
        "$PY" -X utf8 "$py" "$@"
    fi
}
[ -d "$MOI/trung_tam" ] || { echo "Chưa có bản mới ở $MOI"; exit 1; }

[ -x "$PY" ] || python3 -m venv $GOC/venv
"$PY" -m pip install -q --disable-pip-version-check -r "$MOI/requirements.txt" -r "$MOI/trung_tam/requirements.txt" -c "$MOI/constraints.txt"
"$PY" -m compileall -q "$MOI/trung_tam" "$MOI/scripts" "$MOI/ui" >/dev/null   # thư mục mã thuộc root, dịch vụ không ghi .pyc được
# Chromium + phông in PDF đơn (trang Nhập đơn trên bản web). Hỏng (mạng, kho gói) thì vẫn cập nhật: tuyến PDF trả 503 thieu_trinh_duyet,
# lần cập nhật sau cài lại.
bash "$MOI/trung_tam/trien_khai/cai_trinh_duyet.sh" || echo 'cap_nhat: CẢNH BÁO — chưa cài được trình duyệt in PDF (cai_trinh_duyet.sh)'
# Phần Rust gửi kèm (dua_len.py --rust-ci: cả bộ CI có SHA256SUMS; --rust: một banin-phu-phan-loai, sha256 ở $2): rust cai
# kiểm sha256, chạy thử từng nhị phân bằng người dùng banin rồi mới đổi /opt/banin/rust/hien_tai (bản trước giữ ở truoc —
# banin-van-hanh rust lui). Hỏng thì GIỮ bản Rust đang dùng và vẫn đưa phần Python lên (công tắc Rust mặc định tắt). Không gửi kèm: giữ.
CANH_BAO_RUST=
if [ -d "$MOI/rust" ]; then
    if ! van_hanh "$MOI/trung_tam/trien_khai/van_hanh.py" rust cai "$MOI/rust" --ma "$MOI" ${2:+--sha256 "$2"}; then
        CANH_BAO_RUST='cap_nhat: CẢNH BÁO — bộ Rust gửi kèm KHÔNG cài (xem dòng rust cai ở trên), máy chủ giữ bản Rust đang dùng'
        echo "$CANH_BAO_RUST"
    fi
fi
rm -rf "$MOI/rust"
echo "$BAN" > "$MOI/BAN"

systemctl stop banin-api banin-tho 2>/dev/null || true
rm -rf $GOC/cu
[ -d "$APP" ] && mv "$APP" $GOC/cu
mv "$MOI" "$APP"

set -a
. /etc/banin/trung_tam.env
set +a
(cd "$APP" && runuser -u banin -- "$PY" -m alembic -c trung_tam/alembic.ini upgrade head)

# banin-cua.service chép theo nhưng không bật (banin-van-hanh rust bat cua mới bật). rust.env: đường dẫn trỏ /opt/banin/rust/hien_tai,
# công tắc giữ nguyên (lần đầu: trống = Python, phủ phân loại như trước) — hỏng thì chỉ cảnh báo: dịch vụ đã dừng, phải chạy lại.
install -m 644 "$APP"/trung_tam/trien_khai/banin-api.service "$APP"/trung_tam/trien_khai/banin-tho.service \
    "$APP"/trung_tam/trien_khai/banin-cua.service /etc/systemd/system/
van_hanh "$APP"/trung_tam/trien_khai/van_hanh.py rust chuan-bi || echo 'cap_nhat: CẢNH BÁO — chưa ghi được /etc/banin/rust.env'
systemctl daemon-reload
systemctl enable -q banin-api banin-tho
systemctl restart banin-api banin-tho
systemctl try-restart banin-cua      # chỉ khi đang chạy (đã bật bằng banin-van-hanh rust bat cua): nạp nhị phân mới
bash "$APP"/trung_tam/trien_khai/cai_van_hanh.sh     # sao lưu, tự kiểm… theo bản mới (không đè cấu hình đã có)

for _ in $(seq 40); do
    if tra=$(curl -fsS -m 2 http://127.0.0.1:8600/api/v1/suc-khoe 2>/dev/null); then
        echo "cap_nhat: bản $BAN đang chạy — $tra"
        [ -z "$CANH_BAO_RUST" ] || echo "$CANH_BAO_RUST"
        exit 0
    fi
    sleep 0.5
done
echo 'cap_nhat: API không trả lời sau 20 giây — xem: journalctl -u banin-api -n 50'
exit 1
