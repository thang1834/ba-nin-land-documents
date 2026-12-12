#!/usr/bin/env bash
# Đổi sang bản mã mới trên máy chủ trung tâm (docs/may-chu-trung-tam.md mục 9). Chạy bằng root, sau khi dua_len.py đã giải nén
# bản mới vào /opt/banin/moi:  bash cap_nhat.sh <mã bản> [<sha256 của banin-phu-phan-loai gửi một mình — dua_len.py --rust>]
# Thứ tự: đếm migration sqlx của bản mới (trước mọi thay đổi), cài thư viện, cài phần Rust nếu gửi kèm (/opt/banin/moi/rust — dịch vụ cũ
# vẫn chạy) → dừng dịch vụ → đổi thư mục → nâng cấu trúc CSDL (`banin-csdl len`, đọc TRUNG_TAM_DB_URL) → rust.env → chạy lại (cửa Rust
# chỉ khi đang bật) → kiểm khói → đánh dấu bản đã qua kiểm khói → phần vận hành (cai_van_hanh.sh).
# Bản cũ nằm lại /opt/banin/cu tới lần cập nhật sau. Việc đang làm dở của máy làm việc hết hạn thuê thì được nhận lại (mục 5e).
# Mọi thứ in ra đi vào /var/log/banin-cap-nhat.log (lượt trước: .truoc) và được chép ra màn hình: mất phiên ssh giữa chừng thì script vẫn
# chạy tới cùng, kết quả đọc lại ở tệp đó.
#
# Bản mới không lên (banin-csdl len lỗi, systemd không chạy được, kiểm khói không đạt) thì TỰ LÙI — hàm lui_ban: bản cũ về lại /opt/banin/app và
# chạy lại, bản hỏng giữ ở /opt/banin/hong tới lần đưa lên sau. KHÔNG hạ cấu trúc CSDL: bản cũ chạy trên cấu trúc mới, nên migration
# chỉ được thêm (mục 6). Mã thoát:
#    0  bản mới đang chạy
#   41  đã tự lùi, bản cũ đang chạy lại
#   42  không lùi được (chưa có bản cũ, không đổi được thư mục, hoặc bản cũ cũng không qua kiểm khói) — máy chủ đang KHÔNG phục vụ đủ
#   43  đang có một lượt cap_nhat.sh khác chạy — lượt này không làm gì
#   mã khác  hỏng trước khi dừng dịch vụ (mã đang chạy chưa đổi), hoặc cai_van_hanh.sh hỏng sau khi bản mới đã chạy — xem dòng cuối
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
# Lượt kiểm lại cũng được thử tới chừng này giây: một lần hỏi chậm quá 2 giây lúc máy bận (sao lưu phút 05, máy làm việc vừa nhận lại
# việc) không phải là bản hỏng — dịch vụ chết rồi sống lại thì đã có NRestarts bắt.
KIEM_LAI_GIAY=10
NHAT_KY=/var/log/banin-cap-nhat.log
# Khóa một lượt: script sống qua mất ssh, nên người vận hành thấy "ssh thoát mã 255" rồi chạy lại ngay sẽ có hai lượt cùng dừng dịch vụ
# và đổi app / cu / hong chéo nhau
KHOA=/run/lock/banin-cap-nhat.lock
# Tệp dấu trong thư mục bản mã: bản này đã qua kiểm khói. Chỉ bản có dấu mới được giữ làm bản cũ để lùi về (xem chỗ đổi thư mục).
DAU_KIEM=DA_KIEM_KHOI
MA_DA_LUI=41
MA_KHONG_LUI=42
MA_DANG_CHAY=43
RUST_CU=
RUST_MOI=
CSDL_CU=
DAU=
DA_NANG=
LY_DO=
SUC_KHOE=
TEE=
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

# /api/v1/suc-khoe trả 200 → thân trả lời ở $SUC_KHOE. Tuyến này đọc bảng _sqlx_migrations (`ban_csdl` dạng sqlx-NNNN):
# API sống và tới được CSDL.
suc_khoe() {
    SUC_KHOE=$(curl -fsS -m 2 "$API/api/v1/suc-khoe" 2>/dev/null)
}

# Một lượt kiểm khói, không cần đăng nhập: kiem_khoi <bản sqlx của bản mã, dạng sqlx-NNNN>. Chưa đạt → trả 1, lý do ở $LY_DO.
# Bản trống = không so cấu trúc (bản cũ sau khi lùi: cấu trúc có thể đã nâng lên bản mới).
kiem_khoi() {
    local dau=$1 goc=${TRUNG_TAM_WEB_GOC:-} ten=() trang
    LY_DO='/api/v1/suc-khoe không trả lời'
    suc_khoe || return 1
    if [ -n "$dau" ]; then
        LY_DO="cấu trúc CSDL chưa ở bản $dau của bản mã — /api/v1/suc-khoe trả $SUC_KHOE"
        grep -q "\"ban_csdl\": *\"$dau\"" <<<"$SUC_KHOE" || return 1
    fi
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

# cho <số giây> <lệnh kiểm…>: thử lại mỗi nửa giây tới khi lệnh kiểm đạt hoặc hết hạn theo đồng hồ (ít nhất một lần thử; một lần thử
# của kiem_khoi dài nhất 7 giây — hai lệnh curl có trần 2 và 5 giây)
cho() {
    local het=$((SECONDS + $1))
    shift
    while :; do
        if "$@"; then
            return 0
        fi
        [ "$SECONDS" -lt "$het" ] || return 1
        sleep 0.5
    done
}

# Số migration sqlx kỳ vọng của bản mã ở thư mục $1 (không cần CSDL): đếm file trong rust/crates/csdl/migrations
# (dua_len.py gói thư mục này theo bản mã). In "sqlx-NNNN" (NNNN lpad 4, số file). Thư mục thiếu, không có file, tên không
# dạng NNNN_<mô tả>.sql hay số không liền từ 0001 → in câu ra stderr, trả 1 (dừng khi chưa đụng gì, như kiem_dau cũ).
doc_dau() {
    local dir=$1/rust/crates/csdl/migrations f ten so=0 so_truoc=0
    [ -d "$dir" ] || { echo "cap_nhat: không thấy thư mục migration sqlx $dir trong bản mã" >&2; return 1; }
    for f in "$dir"/*.sql; do
        [ -e "$f" ] || { echo "cap_nhat: không có file migration nào trong $dir" >&2; return 1; }
        ten=${f##*/}
        [[ "$ten" =~ ^([0-9]{4})_[a-z0-9_]+\.sql$ ]] || { echo "cap_nhat: tên migration lạ: $ten (cần dạng NNNN_<mô tả>.sql)" >&2; return 1; }
        so=$((10#${BASH_REMATCH[1]}))
        [ "$so" -eq $((so_truoc + 1)) ] || { echo "cap_nhat: migration không liền nhau: $ten (cần số $((so_truoc + 1)) sau file trước)" >&2; return 1; }
        so_truoc=$so
    done
    [ "$so_truoc" -ge 1 ] || { echo "cap_nhat: không có file migration nào trong $dir" >&2; return 1; }
    printf 'sqlx-%04d' "$so_truoc"
}

# Số lần systemd đã phải tự chạy lại hai dịch vụ (đổi giữa hai lần hỏi = có dịch vụ vừa chết rồi sống lại)
dem_chay_lai() {
    systemctl show -p NRestarts --value banin-api banin-tho 2>/dev/null | xargs || true
}

# Kiểm khói đủ, gọi ngay sau `systemctl restart`: kiem_khoi_du <head | trống>. Đạt trong hạn, $ON_DINH_GIAY giây sau còn đạt, và trong
# lúc đó systemd không phải tự chạy lại dịch vụ nào. Chưa đạt → trả 1, lý do ở $LY_DO.
kiem_khoi_du() {
    local dau=$1 chay_lai
    chay_lai=$(dem_chay_lai)
    if ! cho "$HAN_GIAY" kiem_khoi "$dau"; then
        LY_DO="kiểm khói không đạt sau $HAN_GIAY giây: $LY_DO"
        return 1
    fi
    sleep "$ON_DINH_GIAY"
    if ! cho "$KIEM_LAI_GIAY" kiem_khoi "$dau"; then
        LY_DO="kiểm khói lần hai (sau $ON_DINH_GIAY giây, thử tới $KIEM_LAI_GIAY giây) không đạt: $LY_DO"
        return 1
    fi
    if [ "$(dem_chay_lai)" != "$chay_lai" ]; then
        LY_DO='banin-api / banin-tho chết rồi được systemd chạy lại trong lúc kiểm khói'
        return 1
    fi
}

# Đọc + kiểm số migration sqlx của bản mới: kiem_dau <câu tả máy chủ đang ở trạng thái nào>. Đếm file lỗi → trả 1, $DAU trống.
# Đếm được mà không dạng sqlx-NNNN → in câu rồi thoát 1.
kiem_dau() {
    DAU=$(doc_dau "$MOI") || {
        DAU=
        return 1
    }
    case "$DAU" in
        sqlx-[0-9][0-9][0-9][0-9])
            ;;
        *)
            echo "cap_nhat: bản mới phải có số migration sqlx dạng sqlx-NNNN (đang có: ${DAU:-không có}) — $1"
            exit 1
            ;;
    esac
}

# Cửa Rust: chỉ khi đang chạy (đã bật bằng banin-van-hanh rust bat cua) thì nạp nhị phân mới. Không lùi vì lệnh này: unit không chạy
# hay nhị phân hỏng (Type=simple) nó vẫn trả 0, và cửa chết thì Caddy tự gửi thẳng sang Python — chỉ cảnh báo khi systemd từ chối.
chay_lai_cua() {
    systemctl try-restart banin-cua \
        || echo 'cap_nhat: CẢNH BÁO — banin-cua không khởi động lại được, Caddy tự gửi thẳng sang Python (journalctl -u banin-cua -n 50)'
}

# Thoát: đóng đầu ra của script rồi chờ tee (tối đa 5 giây) chép nốt dòng cuối ra màn hình / tệp nhật ký
ket_thuc() {
    local ma=$?
    exec >&- 2>&-
    for _ in $(seq 50); do
        kill -0 "$TEE" 2>/dev/null || break
        sleep 0.1
    done
    exit "$ma"
}

# banin-cua.service chép theo nhưng không bật (banin-van-hanh rust bat cua mới bật)
chep_don_vi() {
    install -m 644 "$APP"/trung_tam/trien_khai/banin-api.service "$APP"/trung_tam/trien_khai/banin-tho.service \
        "$APP"/trung_tam/trien_khai/banin-cua.service /etc/systemd/system/
}

# Tự lùi: lui_ban <vì sao bản mới không lên>. Gọi sau khi đã đổi thư mục (bản mới ở $APP, bản cũ ở $CU); luôn thoát (41 / 42) và chỉ
# thoát 41 khi bản cũ đã qua kiểm khói đủ.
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
    if { [ -e "$APP" ] && ! mv "$APP" "$HONG"; } || ! mv "$CU" "$APP"; then
        echo "cap_nhat: HỎNG, KHÔNG LÙI ĐƯỢC — không đổi được thư mục ($APP sang $HONG, $CU về $APP); dịch vụ đang dừng — xem: ls -l $GOC"
        exit $MA_KHONG_LUI
    fi
    # Thư viện: mất mạng thì bỏ sớm (thử lại 1 lần, mỗi lần chờ 15 giây) — dịch vụ đang dừng, đừng kéo dài.
    # requirements-cpu.txt (onnxruntime bản CPU) có từ 28/11/2026; bản cũ hơn ghi onnxruntime ngay trong requirements.txt
    local cpu_cu=()
    [ -f "$APP/requirements-cpu.txt" ] && cpu_cu=(-r "$APP/requirements-cpu.txt")
    if ! cmp -s "$APP/constraints.txt" "$HONG/constraints.txt" || ! cmp -s "$APP/requirements.txt" "$HONG/requirements.txt" \
            || ! cmp -s "$APP/requirements-cpu.txt" "$HONG/requirements-cpu.txt" \
            || ! cmp -s "$APP/trung_tam/requirements.txt" "$HONG/trung_tam/requirements.txt"; then
        "$PY" -m pip install -q --disable-pip-version-check --retries 1 --timeout 15 -r "$APP/requirements.txt" "${cpu_cu[@]}" \
            -r "$APP/trung_tam/requirements.txt" -c "$APP/constraints.txt" \
            || echo 'cap_nhat: CẢNH BÁO — chưa cài lại được thư viện của bản cũ, bản cũ chạy trên thư viện của bản hỏng'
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
    chay_lai_cua
    if [ -n "$DA_NANG" ] && [ "$DAU" != "$CSDL_CU" ]; then
        echo "cap_nhat: CẢNH BÁO — cấu trúc CSDL đã nâng lên bản $DAU (trước: ${CSDL_CU:-không rõ}) và không hạ lại; bản cũ chạy trên cấu trúc mới"
    fi
    # Bản cũ cũng phải qua kiểm khói đủ (API, trang web, banin-tho không chết lặp) mới được báo là đã lùi — chỉ không so head
    if kiem_khoi_du ''; then
        echo "cap_nhat: ĐÃ TỰ LÙI — bản $ban_cu đang chạy lại — $SUC_KHOE." \
            "Mã của bản $BAN giữ ở $HONG; nhật ký: journalctl -u banin-api -u banin-tho -n 100"
        exit $MA_DA_LUI
    fi
    echo "cap_nhat: HỎNG, KHÔNG LÙI ĐƯỢC — đã đổi về bản $ban_cu nhưng nó cũng không qua kiểm khói ($LY_DO);" \
        "máy chủ đang KHÔNG phục vụ đủ. Mã của bản $BAN ở $HONG; xem: journalctl -u banin-api -u banin-tho -n 100"
    exit $MA_KHONG_LUI
}

# Hỏng lúc chuyển bản đang chạy sang cu (dịch vụ đã dừng, bản mới chưa vào app — chưa tới vùng tự lùi): chạy lại dịch vụ với bản
# còn ở app rồi thoát 42 — không để máy chủ nằm chết mà không có dòng báo nào.
hong_luc_chuyen_ban_cu() {
    trap - ERR
    set +e
    systemctl start banin-api banin-tho
    echo "cap_nhat: HỎNG, KHÔNG LÙI ĐƯỢC — không chuyển được bản đang chạy sang $CU ($1); bản mới CHƯA lên, đã chạy lại dịch vụ với" \
        "bản đang ở $APP — kiểm: bash cap_nhat.sh kiem-khoi; xem: ls -l $GOC"
    exit $MA_KHONG_LUI
}

# bash cap_nhat.sh kiem-khoi — chỉ chạy kiểm khói trên bản ĐANG chạy ở /opt/banin/app, không đổi gì: thử trên máy thật rằng bốn phép
# kiểm đạt với một bản tốt, trước khi để một lượt đưa lên tự lùi theo chúng
if [ "$BAN" = kiem-khoi ]; then
    set -a
    . /etc/banin/trung_tam.env
    set +a
    DAU=$(doc_dau "$APP") || { echo "cap_nhat: không đếm được migration sqlx của bản đang chạy ở $APP (lỗi in ở trên) — kiểm khói không so được cấu trúc CSDL"; exit 1; }
    if kiem_khoi "$DAU"; then
        echo "cap_nhat: kiểm khói ĐẠT trên bản $(cat "$APP/BAN") đang chạy — $SUC_KHOE; số lần systemd tự chạy lại: $(dem_chay_lai)"
        exit 0
    fi
    echo "cap_nhat: kiểm khói KHÔNG ĐẠT trên bản $(cat "$APP/BAN") đang chạy: $LY_DO"
    exit 1
fi

[ -d "$MOI/trung_tam" ] || { echo "Chưa có bản mới ở $MOI"; exit 1; }

# Một lượt một lúc (flock không chờ, giữ tới khi script thoát) — lấy khóa trước khi đụng bất cứ thứ gì, kể cả tệp nhật ký
exec 9>"$KHOA"
MA_KHOA=0
flock -n 9 || MA_KHOA=$?
if [ "$MA_KHOA" = 1 ]; then
    echo "cap_nhat: đang có một lượt cập nhật khác chạy — lượt này không làm gì; theo dõi lượt kia: sudo tail -f $NHAT_KY"
    exit $MA_DANG_CHAY
elif [ "$MA_KHOA" != 0 ]; then
    echo "cap_nhat: không lấy được khóa một lượt (flock thoát mã $MA_KHOA) — chưa làm gì"
    exit 1
fi

# Từ đây script không được chết vì mất phiên ssh: bỏ qua HUP / PIPE, mọi đầu ra vào tệp nhật ký (ghi tệp không bao giờ hỏng vì màn
# hình), tee chép ra màn hình — `tee -p`: màn hình mất thì vẫn ghi tệp. Chỉ `trap '' PIPE` là không đủ: echo ra ống đã đóng báo lỗi
# và `set -e` giết script giữa lúc dịch vụ đang dừng.
trap '' HUP PIPE
[ ! -f "$NHAT_KY" ] || mv -f "$NHAT_KY" "$NHAT_KY.truoc"
(umask 077 && : > "$NHAT_KY")
exec > >(tee -p -a "$NHAT_KY" 9>&-) 2>&1
TEE=$!
trap ket_thuc EXIT
echo "cap_nhat: $(date '+%F %T') đưa bản $BAN — nhật ký lượt này ở $NHAT_KY"
CHUA_DUNG='dịch vụ chưa dừng, mã đang chạy chưa đổi (thư viện trong venv chung có thể đã cài dở)'
trap 'echo "cap_nhat: hỏng ở dòng $LINENO trước khi dừng dịch vụ — $CHUA_DUNG"' ERR

# Số migration sqlx của bản mới đọc TRƯỚC mọi thay đổi (không cần CSDL, không cần venv): file migration thiếu / tên lạ / số
# không liền thì dừng khi chưa đụng gì.
# Lần cài đầu chưa có venv, hoặc thư viện đang cài không nạp nổi mã của bản mới: cài thư viện rồi mới đọc lại (trước phần Rust) —
# giữ thứ tự cũ: đọc lại chỉ để chắc, số đã có thì không đọc lại.
DA_CAI='thư viện của bản mới đã cài vào venv chung; dịch vụ chưa dừng, mã đang chạy chưa đổi'
if [ -x "$PY" ]; then
    kiem_dau 'chưa đổi gì, bản đang chạy giữ nguyên' \
        || echo 'cap_nhat: chưa đếm được migration sqlx của bản mới (lỗi in ở trên) — cài thư viện của bản mới rồi đếm lại'
else
    python3 -m venv $GOC/venv
fi
# requirements-cpu.txt: onnxruntime bản CPU (máy chủ ARM chạy RapidOCR bằng CPU) — tách khỏi requirements.txt 28/11/2026 cho máy GPU
"$PY" -m pip install -q --disable-pip-version-check -r "$MOI/requirements.txt" -r "$MOI/requirements-cpu.txt" \
    -r "$MOI/trung_tam/requirements.txt" -c "$MOI/constraints.txt"
"$PY" -m compileall -q "$MOI/trung_tam" "$MOI/scripts" "$MOI/ui" >/dev/null   # thư mục mã thuộc root, dịch vụ không ghi .pyc được
if [ -z "$DAU" ]; then
    kiem_dau "$DA_CAI" || {
        echo "cap_nhat: không đếm được migration sqlx của bản mới (lỗi in ở trên) — $DA_CAI"
        exit 1
    }
fi
# Nâng cấu trúc CSDL cần `banin-csdl len` — thiếu thì dừng TRƯỚC khi dừng dịch vụ (dịch vụ chưa dừng, mã đang chạy chưa đổi).
# Lần cài đầu máy chủ chưa có nhị phân này: dựng từ rust/crates/csdl rồi chép vào /usr/local/bin/banin-csdl trước khi đưa bản lên.
command -v banin-csdl >/dev/null || { echo 'cap_nhat: không thấy lệnh banin-csdl (/usr/local/bin/banin-csdl) — chưa nâng được cấu trúc CSDL; dựng từ rust/crates/csdl rồi chép vào /usr/local/bin/banin-csdl, sau đó chạy lại cap_nhat.sh'; exit 1; }
# Chromium + phông in PDF đơn (trang Nhập đơn trên bản web). Hỏng (mạng, kho gói) thì vẫn cập nhật: tuyến PDF trả 503 thieu_trinh_duyet,
# lần cập nhật sau cài lại.
bash "$MOI/trung_tam/trien_khai/cai_trinh_duyet.sh" || echo 'cap_nhat: CẢNH BÁO — chưa cài được trình duyệt in PDF (cai_trinh_duyet.sh)'
# Phần Rust gửi kèm (dua_len.py --rust-ci: cả bộ CI có SHA256SUMS; --rust: một banin-phu-phan-loai, sha256 ở $2): rust cai
# kiểm sha256, chạy thử từng nhị phân bằng người dùng banin rồi mới đổi /opt/banin/rust/hien_tai (bản trước giữ ở truoc —
# banin-van-hanh rust lui). Hỏng thì GIỮ bản Rust đang dùng và vẫn đưa phần Python lên (công tắc Rust mặc định tắt). Không gửi kèm: giữ.
RUST_CU=$(readlink "$GOC/rust/hien_tai" 2>/dev/null || true)
CANH_BAO_RUST=
# Dời thư mục migration sqlx ra khỏi $MOI/rust TRƯỚC khi `rust cai`: lệnh đó chép MỌI file trong $MOI/rust vào bộ Rust cài
# (/opt/banin/rust/<bản>/, kèm SHA256SUMS) — file migration không thuộc bộ đó. Số kỳ vọng đã ở $DAU nên dời đi không mất gì.
if [ -d "$MOI/rust/crates/csdl/migrations" ]; then
    mkdir -p "$MOI/.migrations_csdl" && mv "$MOI/rust/crates/csdl/migrations" "$MOI/.migrations_csdl/"
fi
# Gói deploy luôn có rust/crates/csdl/migrations nên $MOI/rust luôn tồn tại — chỉ chạy `rust cai` khi thư mục còn file thật
# (bộ Rust gửi kèm đã giải nén vào đó); lượt không gửi kèm thì bỏ qua, không in cảnh báo "bộ Rust KHÔNG cài" oan.
if [ -d "$MOI/rust" ] && [ -n "$(find "$MOI/rust" -type f -print -quit)" ]; then
    if ! van_hanh "$MOI/trung_tam/trien_khai/van_hanh.py" rust cai "$MOI/rust" --ma "$MOI" ${2:+--sha256 "$2"}; then
        CANH_BAO_RUST='cap_nhat: CẢNH BÁO — bộ Rust gửi kèm KHÔNG cài (xem dòng rust cai ở trên), máy chủ giữ bản Rust đang dùng'
        echo "$CANH_BAO_RUST"
    fi
fi
rm -rf "$MOI/rust"
# Trả thư mục migration về chỗ trong bản mã ($APP/rust/crates/csdl/migrations sau khi đổi thư mục) để `cap_nhat.sh kiem-khoi`
# đếm lại được và lần đưa lên sau đối chiếu.
if [ -d "$MOI/.migrations_csdl/migrations" ]; then
    mkdir -p "$MOI/rust/crates/csdl" && mv "$MOI/.migrations_csdl/migrations" "$MOI/rust/crates/csdl/migrations"
    rmdir "$MOI/.migrations_csdl"
fi
RUST_MOI=$(readlink "$GOC/rust/hien_tai" 2>/dev/null || true)
echo "$BAN" > "$MOI/BAN"
CSDL_CU=$(curl -fsS -m 2 "$API/api/v1/suc-khoe" 2>/dev/null | sed -n 's/.*"ban_csdl": *"\([^"]*\)".*/\1/p' || true)
[ "$DAU" = "$CSDL_CU" ] || echo "cap_nhat: lượt này nâng cấu trúc CSDL ${CSDL_CU:-(không rõ)} → $DAU"
# Chuyển tiếp: bản đang chạy được đưa lên trước khi có tệp dấu (và chưa bản nào có dấu) — nó đang trả lời /suc-khoe thì coi là bản tốt
if [ -n "$CSDL_CU" ] && [ -d "$APP" ] && [ ! -f "$APP/$DAU_KIEM" ] && [ ! -f "$CU/$DAU_KIEM" ]; then
    touch "$APP/$DAU_KIEM"
fi
# Biến của dịch vụ (`banin-csdl len` đọc TRUNG_TAM_DB_URL, kiểm khói cần TRUNG_TAM_WEB_GOC) — nạp khi dịch vụ còn chạy: hỏng thì chưa đụng gì
set -a
. /etc/banin/trung_tam.env
set +a

# Từ lúc dừng dịch vụ tới khi xong, Ctrl+C / lệnh kill thường (INT, TERM) không được cắt ngang: cắt giữa chừng là máy chủ nằm chết
# hoặc một bản tốt bị bỏ dở chưa có dấu. (tee bị giết thì chưa chặn được — docs/may-chu-trung-tam.md mục 9, phần chưa làm.)
trap '' INT TERM
trap 'hong_luc_chuyen_ban_cu "lệnh ở dòng $LINENO: $BASH_COMMAND"' ERR
systemctl stop banin-api banin-tho 2>/dev/null || true
# Bản nào làm bản cũ (cu) để lùi về. T = thư mục có tệp dấu đã qua kiểm khói, D = có thư mục nhưng thiếu dấu, 0 = không có thư mục:
#   app T, cu T / D / 0  → app thành cu (bản đang chạy là bản tốt mới nhất; cu trước đó bỏ)
#   app D, cu T          → GIỮ cu; app (bản dở của một lượt bị ngắt) sang hong
#   app D, cu D / 0      → app thành cu (chưa bản nào có dấu — như trước khi có tệp dấu)
#   app 0, cu T / D      → GIỮ cu (lượt trước dừng giữa hai lần đổi thư mục: cu là bản duy nhất còn lại)
#   app 0, cu 0          → lần cài đầu, không có bản cũ
# Tức là: cu chỉ bị thay khi app có thật VÀ (app có dấu hoặc cu không có dấu). Không bao giờ xóa cu khi không có gì tốt hơn thế chỗ.
if [ -d "$APP" ] && { [ -f "$APP/$DAU_KIEM" ] || [ ! -f "$CU/$DAU_KIEM" ]; }; then
    rm -rf "$CU" "$HONG"
    mv "$APP" "$CU"
else
    rm -rf "$HONG"
    if [ -d "$APP" ]; then
        echo "cap_nhat: bản $(cat "$APP/BAN" 2>/dev/null || echo '?') ở $APP chưa từng qua kiểm khói (lượt đưa lên trước bị ngắt) —" \
            "chuyển sang $HONG; giữ bản $(cat "$CU/BAN" 2>/dev/null || echo '?') ở $CU làm bản cũ để lùi về"
        mv "$APP" "$HONG"
    elif [ -d "$CU" ]; then
        echo "cap_nhat: $APP không có (lượt trước dừng giữa lúc đổi thư mục) — giữ bản $(cat "$CU/BAN" 2>/dev/null || echo '?') ở $CU" \
            'làm bản cũ để lùi về'
    fi
fi
# Từ đây dịch vụ đã dừng và bản cũ đã nằm ở cu: lệnh nào hỏng cũng tự lùi, không để máy chủ nằm chết
trap 'lui_ban "lệnh ở dòng $LINENO của cap_nhat.sh hỏng: $BASH_COMMAND"' ERR
mv "$MOI" "$APP"

# Nâng cấu trúc CSDL bằng sqlx (không --db — TRUNG_TAM_DB_URL đã nạp ở trên bằng set -a). Mỗi migration chạy trong một giao dịch
# riêng (không phải cả lượt trong một giao dịch như Alembic trước đây): lỗi ở migration nào thì các migration đã chạy trước nó giữ
# nguyên, cấu trúc không về như trước lượt này — chiến lược lùi không đổi (bản cũ chạy trên cấu trúc mới, không hạ cấu trúc).
# Chạy bằng runuser -u banin (như Alembic trước đây): TRUNG_TAM_DB_URL không có người dùng / mật khẩu, xác thực peer qua socket
# theo người dùng hệ điều hành — chạy bằng root thì lỗi `role "root" does not exist` (chỉ có role banin / postgres).
runuser -u banin -- banin-csdl len \
    || lui_ban 'banin-csdl len lỗi (các migration đã chạy giữ nguyên; bản cũ chạy trên cấu trúc mới)'
DA_NANG=1

chep_don_vi || lui_ban 'không chép được đơn vị systemd của bản mới'
# rust.env: đường dẫn trỏ /opt/banin/rust/hien_tai, công tắc giữ nguyên (lần đầu: trống = Python, phủ phân loại như trước) — hỏng thì
# chỉ cảnh báo: dịch vụ đã dừng, phải chạy lại.
van_hanh "$APP"/trung_tam/trien_khai/van_hanh.py rust chuan-bi || echo 'cap_nhat: CẢNH BÁO — chưa ghi được /etc/banin/rust.env'
systemctl daemon-reload
systemctl enable -q banin-api banin-tho
systemctl restart banin-api banin-tho
chay_lai_cua

# Kiểm khói: /api/v1/suc-khoe (API + CSDL), cấu trúc CSDL đúng bản sqlx của bản mã, trang /lam-viec/ của bản web, banin-tho đang chạy
kiem_khoi_du "$DAU" || lui_ban "$LY_DO"
trap - ERR
touch "$APP/$DAU_KIEM" \
    || echo "cap_nhat: CẢNH BÁO — chưa ghi được tệp dấu $APP/$DAU_KIEM: lượt đưa lên sau sẽ coi bản này là bản dở, lùi thì về bản trước nó"

# Phần vận hành (sao lưu, tự kiểm…) theo bản mới, không đè cấu hình đã có — chỉ sau khi bản mới đã chạy, để lùi thì không phải lùi phần này
if ! bash "$APP"/trung_tam/trien_khai/cai_van_hanh.sh; then
    echo "cap_nhat: CẢNH BÁO — bản $BAN đang chạy nhưng cai_van_hanh.sh hỏng: phần vận hành (sao lưu, tự kiểm) còn theo bản trước —" \
        'chạy lại dua_len.py với --chi-van-hanh'
    exit 1
fi
echo "cap_nhat: bản $BAN đang chạy — $SUC_KHOE"
[ -z "$CANH_BAO_RUST" ] || echo "$CANH_BAO_RUST"
