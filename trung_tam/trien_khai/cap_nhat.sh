#!/usr/bin/env bash
# Đổi sang bản mã mới trên máy chủ trung tâm (docs/may-chu-trung-tam.md mục 9). Chạy bằng root, sau khi dua_len.py đã giải nén
# bản mới vào /opt/banin/moi:  bash cap_nhat.sh <mã bản> [<sha256 của banin-phu-phan-loai gửi một mình — dua_len.py --rust>]
# Thứ tự: cài thư viện, cài phần Rust nếu gửi kèm (/opt/banin/moi/rust — dịch vụ cũ vẫn chạy), đọc head Alembic của bản mới → dừng dịch
# vụ → đổi thư mục → nâng cấu trúc CSDL → rust.env → chạy lại (cửa Rust chỉ khi đang bật) → kiểm khói → phần vận hành (cai_van_hanh.sh).
# Bản cũ nằm lại /opt/banin/cu tới lần cập nhật sau. Việc đang làm dở của máy làm việc hết hạn thuê thì được nhận lại (mục 5e).
#
# Bản mới không lên (alembic lỗi, systemd không chạy được, kiểm khói không đạt) thì TỰ LÙI — hàm lui_ban: bản cũ về lại /opt/banin/app và
# chạy lại, bản hỏng giữ ở /opt/banin/hong tới lần đưa lên sau. KHÔNG hạ cấu trúc CSDL: bản cũ chạy trên cấu trúc mới, nên migration
# chỉ được thêm (mục 6). Mã thoát:
#    0  bản mới đang chạy
#   41  đã tự lùi, bản cũ đang chạy lại
#   42  không lùi được (chưa có bản cũ, hoặc bản cũ cũng không lên) — máy chủ đang KHÔNG phục vụ
#   mã khác  hỏng trước khi dừng dịch vụ (bản đang chạy giữ nguyên), hoặc cai_van_hanh.sh hỏng sau khi bản mới đã chạy — xem dòng cuối
# Chỉ kiểm khói bản đang chạy, không đổi gì:  bash cap_nhat.sh kiem-khoi   (0 = đạt, 1 = không đạt)
set -euo pipefail
BAN="${1:-?}"
GOC=/opt/banin
MOI=$GOC/moi
APP=$GOC/app
CU=$GOC/cu
HONG=$GOC/hong
PY=$GOC/venv/bin/python
VH_RUST=$GOC/van_hanh/banin-van-hanh-rust
API=http://127.0.0.1:8600
# Chờ bản mới (và bản cũ khi lùi) trả lời. Trước 28/11/2026 là 20 giây, khi hết hạn chỉ in câu báo. Nay hết hạn là LÙI, mà lùi nhầm một
# bản tốt (máy 2 nhân đang bận sao lưu / OCR, nạp thêm module Rust khi bật) đắt hơn chờ thêm 20 giây — nên nới gấp đôi. Chưa đo riêng
# thời gian khởi động trên máy thật; bản tốt thường qua ở vài giây đầu, hạn chỉ chạm tới khi bản hỏng.
HAN_GIAY=40
# Đạt lần đầu rồi còn chờ chừng này giây và kiểm lại: banin-tho hỏng lúc nạp mã thì chết sau một hai giây, systemd chạy lại sau 5 giây
# (RestartSec) — giữa hai lần chết `is-active` vẫn báo đang chạy.
ON_DINH_GIAY=6
MA_DA_LUI=41
MA_KHONG_LUI=42
RUST_CU=
RUST_MOI=
CSDL_CU=
DAU=
DA_NANG=
LY_DO=
SUC_KHOE=
CHAY_LAI=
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

# /api/v1/suc-khoe trả 200 → thân trả lời ở $SUC_KHOE. Tuyến này đọc bảng alembic_version: API sống và tới được CSDL.
suc_khoe() {
    SUC_KHOE=$(curl -fsS -m 2 "$API/api/v1/suc-khoe" 2>/dev/null)
}

# Kiểm khói bản mới, không cần đăng nhập: kiem_khoi <head Alembic của bản mã>. Chưa đạt → trả 1, lý do ở $LY_DO.
kiem_khoi() {
    local dau=$1 goc=${TRUNG_TAM_WEB_GOC:-} ten=() trang
    LY_DO='/api/v1/suc-khoe không trả lời'
    suc_khoe || return 1
    LY_DO="cấu trúc CSDL chưa ở bản $dau của bản mã — /api/v1/suc-khoe trả $SUC_KHOE"
    grep -q "\"ban_csdl\": *\"$dau\"" <<<"$SUC_KHOE" || return 1
    # Trang của bản web: gọi như Caddy gọi (tên miền + https của TRUNG_TAM_WEB_GOC) — gọi trần thì máy chủ trả 307 sang tên đó
    goc=${goc%/}
    [ -z "$goc" ] || ten=(-H "Host: ${goc#*://}" -H "X-Forwarded-Proto: ${goc%%://*}")
    LY_DO='trang /lam-viec/ của bản web không trả 200 kèm HTML'
    trang=$(curl -fsS -m 5 "${ten[@]}" "$API/lam-viec/" 2>/dev/null) || return 1
    grep -qi '<html' <<<"$trang" || return 1
    LY_DO='banin-tho không chạy'
    systemctl is-active --quiet banin-tho || return 1
    LY_DO=
}

# cho <số giây> <lệnh kiểm…>: thử lại mỗi nửa giây tới khi lệnh kiểm đạt
cho() {
    local lan=$(($1 * 2))
    shift
    for _ in $(seq "$lan"); do
        if "$@"; then
            return 0
        fi
        sleep 0.5
    done
    return 1
}

# Head Alembic của bản mã ở thư mục $1 (không cần CSDL) — nhiều head thì cách nhau dấu cách
doc_dau() {
    (cd "$1" && runuser -u banin -- "$PY" -m alembic -c trung_tam/alembic.ini heads) | awk 'NF { printf "%s%s", (n++ ? " " : ""), $1 }'
}

# Số lần systemd đã phải tự chạy lại hai dịch vụ (đổi giữa hai lần hỏi = có dịch vụ vừa chết rồi sống lại)
dem_chay_lai() {
    systemctl show -p NRestarts --value banin-api banin-tho 2>/dev/null | xargs || true
}

# banin-cua.service chép theo nhưng không bật (banin-van-hanh rust bat cua mới bật)
chep_don_vi() {
    install -m 644 "$APP"/trung_tam/trien_khai/banin-api.service "$APP"/trung_tam/trien_khai/banin-tho.service \
        "$APP"/trung_tam/trien_khai/banin-cua.service /etc/systemd/system/
}

# Tự lùi: lui_ban <vì sao bản mới không lên>. Gọi sau khi đã đổi thư mục (bản mới ở $APP, bản cũ ở $CU); luôn thoát (41 / 42).
# Lùi mã, đơn vị systemd, thư viện Python (khi bản mới đổi file thư viện) và bộ Rust (khi lượt này vừa đổi — bằng `rust lui` sẵn có).
# Không lùi: cấu trúc CSDL, rust.env (công tắc vốn giữ nguyên), phần vận hành (cai_van_hanh.sh chỉ chạy sau khi kiểm khói đạt).
lui_ban() {
    local ly_do=$1 ban_cu
    trap - ERR
    set +e
    echo "cap_nhat: bản $BAN KHÔNG LÊN — $ly_do"
    if [ ! -d "$CU/trung_tam" ]; then
        echo "cap_nhat: HỎNG, KHÔNG LÙI ĐƯỢC — chưa có bản cũ ở $CU (lần đưa lên đầu); xem: journalctl -u banin-api -u banin-tho -n 100"
        exit $MA_KHONG_LUI
    fi
    ban_cu=$(cat "$CU/BAN" 2>/dev/null || echo '?')
    echo "cap_nhat: tự lùi về bản $ban_cu …"
    systemctl stop banin-api banin-tho 2>/dev/null
    rm -rf "$HONG"
    mv "$APP" "$HONG"
    mv "$CU" "$APP"
    if ! cmp -s "$APP/constraints.txt" "$HONG/constraints.txt" || ! cmp -s "$APP/requirements.txt" "$HONG/requirements.txt" \
            || ! cmp -s "$APP/trung_tam/requirements.txt" "$HONG/trung_tam/requirements.txt"; then
        "$PY" -m pip install -q --disable-pip-version-check -r "$APP/requirements.txt" -r "$APP/trung_tam/requirements.txt" \
            -c "$APP/constraints.txt" || echo 'cap_nhat: CẢNH BÁO — chưa cài lại được thư viện của bản cũ, bản cũ chạy trên thư viện của bản hỏng'
    fi
    chep_don_vi || echo 'cap_nhat: CẢNH BÁO — chưa chép lại được đơn vị systemd của bản cũ'
    systemctl daemon-reload
    if [ "$RUST_MOI" != "$RUST_CU" ]; then
        if [ -n "$RUST_CU" ]; then
            van_hanh "$APP"/trung_tam/trien_khai/van_hanh.py rust lui --bat-chap-viec \
                || echo "cap_nhat: CẢNH BÁO — chưa lùi được bộ Rust về $RUST_CU (sudo banin-van-hanh rust lui)"
        else
            echo "cap_nhat: CẢNH BÁO — bộ Rust $RUST_MOI cài lần đầu ở lượt này vẫn giữ (chưa có bộ trước để lùi)"
        fi
    fi
    systemctl restart banin-api banin-tho
    systemctl try-restart banin-cua
    if [ -n "$DA_NANG" ] && [ "$DAU" != "$CSDL_CU" ]; then
        echo "cap_nhat: CẢNH BÁO — cấu trúc CSDL đã nâng lên bản $DAU (trước: ${CSDL_CU:-không rõ}) và không hạ lại; bản cũ chạy trên cấu trúc mới"
    fi
    if cho "$HAN_GIAY" suc_khoe; then
        echo "cap_nhat: ĐÃ TỰ LÙI — bản $ban_cu đang chạy lại — $SUC_KHOE." \
            "Mã của bản $BAN giữ ở $HONG; nhật ký: journalctl -u banin-api -u banin-tho -n 100"
        exit $MA_DA_LUI
    fi
    echo "cap_nhat: HỎNG, KHÔNG LÙI ĐƯỢC — đã đổi về bản $ban_cu nhưng nó cũng không trả lời /api/v1/suc-khoe sau $HAN_GIAY giây;" \
        "máy chủ đang KHÔNG phục vụ. Mã của bản $BAN ở $HONG; xem: journalctl -u banin-api -u banin-tho -n 100"
    exit $MA_KHONG_LUI
}

# bash cap_nhat.sh kiem-khoi — chỉ chạy kiểm khói trên bản ĐANG chạy ở /opt/banin/app, không đổi gì: thử trên máy thật rằng bốn phép
# kiểm đạt với một bản tốt, trước khi để một lượt đưa lên tự lùi theo chúng
if [ "$BAN" = kiem-khoi ]; then
    set -a
    . /etc/banin/trung_tam.env
    set +a
    DAU=$(doc_dau "$APP")
    if kiem_khoi "$DAU"; then
        echo "cap_nhat: kiểm khói ĐẠT trên bản $(cat "$APP/BAN") đang chạy — $SUC_KHOE; số lần systemd tự chạy lại: $(dem_chay_lai)"
        exit 0
    fi
    echo "cap_nhat: kiểm khói KHÔNG ĐẠT trên bản $(cat "$APP/BAN") đang chạy: $LY_DO"
    exit 1
fi

[ -d "$MOI/trung_tam" ] || { echo "Chưa có bản mới ở $MOI"; exit 1; }
trap 'echo "cap_nhat: hỏng ở dòng $LINENO trước khi dừng dịch vụ — bản đang chạy giữ nguyên, chưa đổi bản"' ERR

[ -x "$PY" ] || python3 -m venv $GOC/venv
"$PY" -m pip install -q --disable-pip-version-check -r "$MOI/requirements.txt" -r "$MOI/trung_tam/requirements.txt" -c "$MOI/constraints.txt"
"$PY" -m compileall -q "$MOI/trung_tam" "$MOI/scripts" "$MOI/ui" >/dev/null   # thư mục mã thuộc root, dịch vụ không ghi .pyc được
# Chromium + phông in PDF đơn (trang Nhập đơn trên bản web). Hỏng (mạng, kho gói) thì vẫn cập nhật: tuyến PDF trả 503 thieu_trinh_duyet,
# lần cập nhật sau cài lại.
bash "$MOI/trung_tam/trien_khai/cai_trinh_duyet.sh" || echo 'cap_nhat: CẢNH BÁO — chưa cài được trình duyệt in PDF (cai_trinh_duyet.sh)'
# Phần Rust gửi kèm (dua_len.py --rust-ci: cả bộ CI có SHA256SUMS; --rust: một banin-phu-phan-loai, sha256 ở $2): rust cai
# kiểm sha256, chạy thử từng nhị phân bằng người dùng banin rồi mới đổi /opt/banin/rust/hien_tai (bản trước giữ ở truoc —
# banin-van-hanh rust lui). Hỏng thì GIỮ bản Rust đang dùng và vẫn đưa phần Python lên (công tắc Rust mặc định tắt). Không gửi kèm: giữ.
RUST_CU=$(readlink "$GOC/rust/hien_tai" 2>/dev/null || true)
CANH_BAO_RUST=
if [ -d "$MOI/rust" ]; then
    if ! van_hanh "$MOI/trung_tam/trien_khai/van_hanh.py" rust cai "$MOI/rust" --ma "$MOI" ${2:+--sha256 "$2"}; then
        CANH_BAO_RUST='cap_nhat: CẢNH BÁO — bộ Rust gửi kèm KHÔNG cài (xem dòng rust cai ở trên), máy chủ giữ bản Rust đang dùng'
        echo "$CANH_BAO_RUST"
    fi
fi
rm -rf "$MOI/rust"
RUST_MOI=$(readlink "$GOC/rust/hien_tai" 2>/dev/null || true)
echo "$BAN" > "$MOI/BAN"
# Head Alembic của bản mới, đọc khi dịch vụ cũ còn chạy: file migration hỏng hay hai head thì dừng ở đây, chưa đụng gì
DAU=$(doc_dau "$MOI")
case "$DAU" in
    '' | *[[:space:]]*)
        echo "cap_nhat: bản mới phải có đúng một head Alembic (đang có: ${DAU:-không có}) — chưa dừng dịch vụ, bản đang chạy giữ nguyên"
        exit 1
        ;;
esac
CSDL_CU=$(curl -fsS -m 2 "$API/api/v1/suc-khoe" 2>/dev/null | sed -n 's/.*"ban_csdl": *"\([^"]*\)".*/\1/p' || true)
[ "$DAU" = "$CSDL_CU" ] || echo "cap_nhat: lượt này nâng cấu trúc CSDL ${CSDL_CU:-(không rõ)} → $DAU"

trap - ERR
systemctl stop banin-api banin-tho 2>/dev/null || true
rm -rf "$CU" "$HONG"
[ -d "$APP" ] && mv "$APP" "$CU"
mv "$MOI" "$APP"
# Từ đây dịch vụ đã dừng và thư mục đã đổi: lệnh nào hỏng cũng tự lùi, không để máy chủ nằm chết
trap 'lui_ban "lệnh ở dòng $LINENO của cap_nhat.sh hỏng: $BASH_COMMAND"' ERR

set -a
. /etc/banin/trung_tam.env
set +a
# Cả lượt nâng chạy trong MỘT giao dịch (migrations/env.py không đặt transaction_per_migration, PostgreSQL có DDL trong giao dịch):
# lỗi ở bản nào thì cấu trúc về nguyên như trước lượt này
(cd "$APP" && runuser -u banin -- "$PY" -m alembic -c trung_tam/alembic.ini upgrade head) \
    || lui_ban 'alembic upgrade head lỗi (cả lượt nâng nằm trong một giao dịch: cấu trúc CSDL giữ như trước)'
DA_NANG=1

chep_don_vi || lui_ban 'không chép được đơn vị systemd của bản mới'
# rust.env: đường dẫn trỏ /opt/banin/rust/hien_tai, công tắc giữ nguyên (lần đầu: trống = Python, phủ phân loại như trước) — hỏng thì
# chỉ cảnh báo: dịch vụ đã dừng, phải chạy lại.
van_hanh "$APP"/trung_tam/trien_khai/van_hanh.py rust chuan-bi || echo 'cap_nhat: CẢNH BÁO — chưa ghi được /etc/banin/rust.env'
systemctl daemon-reload
systemctl enable -q banin-api banin-tho
systemctl restart banin-api banin-tho
CHAY_LAI=$(dem_chay_lai)
systemctl try-restart banin-cua      # chỉ khi đang chạy (đã bật bằng banin-van-hanh rust bat cua): nạp nhị phân mới

# Kiểm khói: /api/v1/suc-khoe (API + CSDL), cấu trúc CSDL đúng head của bản mã, trang /lam-viec/ của bản web, banin-tho đang chạy
cho "$HAN_GIAY" kiem_khoi "$DAU" || lui_ban "kiểm khói không đạt sau $HAN_GIAY giây: $LY_DO"
sleep "$ON_DINH_GIAY"
kiem_khoi "$DAU" || lui_ban "kiểm khói lần hai (sau $ON_DINH_GIAY giây) không đạt: $LY_DO"
[ "$(dem_chay_lai)" = "$CHAY_LAI" ] || lui_ban 'banin-api / banin-tho chết rồi được systemd chạy lại trong lúc kiểm khói'
trap - ERR

# Phần vận hành (sao lưu, tự kiểm…) theo bản mới, không đè cấu hình đã có — chỉ sau khi bản mới đã chạy, để lùi thì không phải lùi phần này
if ! bash "$APP"/trung_tam/trien_khai/cai_van_hanh.sh; then
    echo "cap_nhat: CẢNH BÁO — bản $BAN đang chạy nhưng cai_van_hanh.sh hỏng: phần vận hành (sao lưu, tự kiểm) còn theo bản trước —" \
        'chạy lại dua_len.py với --chi-van-hanh'
    exit 1
fi
echo "cap_nhat: bản $BAN đang chạy — $SUC_KHOE"
[ -z "$CANH_BAO_RUST" ] || echo "$CANH_BAO_RUST"
