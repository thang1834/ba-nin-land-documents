#!/usr/bin/env bash
# Đổi sang bản mã mới trên máy chủ trung tâm (docs/may-chu-trung-tam.md mục 9). Chạy bằng root, sau khi dua_len.py đã giải nén
# bản mới vào /opt/banin/moi:  bash cap_nhat.sh <mã bản>
# Thứ tự: cài thư viện (dịch vụ cũ vẫn chạy) → dừng dịch vụ → đổi thư mục → nâng cấu trúc CSDL → chạy lại → phần vận hành
# (cai_van_hanh.sh) → kiểm sống.
# Bản cũ nằm lại /opt/banin/cu tới lần cập nhật sau. Việc đang làm dở của máy làm việc hết hạn thuê thì được nhận lại (mục 5e).
set -euo pipefail
BAN="${1:-?}"
GOC=/opt/banin
MOI=$GOC/moi
APP=$GOC/app
PY=$GOC/venv/bin/python
[ -d "$MOI/trung_tam" ] || { echo "Chưa có bản mới ở $MOI"; exit 1; }

[ -x "$PY" ] || python3 -m venv $GOC/venv
"$PY" -m pip install -q --disable-pip-version-check -r "$MOI/requirements.txt" -r "$MOI/trung_tam/requirements.txt" -c "$MOI/constraints.txt"
"$PY" -m compileall -q "$MOI/trung_tam" "$MOI/scripts" "$MOI/ui" >/dev/null   # thư mục mã thuộc root, dịch vụ không ghi .pyc được
# Chromium + phông in PDF đơn (trang Nhập đơn trên bản web). Hỏng (mạng, kho gói) thì vẫn cập nhật: tuyến PDF trả 503 thieu_trinh_duyet,
# lần cập nhật sau cài lại.
bash "$MOI/trung_tam/trien_khai/cai_trinh_duyet.sh" || echo 'cap_nhat: CẢNH BÁO — chưa cài được trình duyệt in PDF (cai_trinh_duyet.sh)'
echo "$BAN" > "$MOI/BAN"

systemctl stop banin-api banin-tho 2>/dev/null || true
rm -rf $GOC/cu
[ -d "$APP" ] && mv "$APP" $GOC/cu
mv "$MOI" "$APP"

set -a
. /etc/banin/trung_tam.env
set +a
(cd "$APP" && runuser -u banin -- "$PY" -m alembic -c trung_tam/alembic.ini upgrade head)

install -m 644 "$APP"/trung_tam/trien_khai/banin-api.service "$APP"/trung_tam/trien_khai/banin-tho.service /etc/systemd/system/
systemctl daemon-reload
systemctl enable -q banin-api banin-tho
systemctl restart banin-api banin-tho
bash "$APP"/trung_tam/trien_khai/cai_van_hanh.sh     # sao lưu, tự kiểm… theo bản mới (không đè cấu hình đã có)

for _ in $(seq 40); do
    if tra=$(curl -fsS -m 2 http://127.0.0.1:8600/api/v1/suc-khoe 2>/dev/null); then
        echo "cap_nhat: bản $BAN đang chạy — $tra"
        exit 0
    fi
    sleep 0.5
done
echo 'cap_nhat: API không trả lời sau 20 giây — xem: journalctl -u banin-api -n 50'
exit 1
