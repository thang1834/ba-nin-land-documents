#!/usr/bin/env bash
# Cài OCR cho tuyến khoanh vùng đọc mã của cửa Rust (doc-vung, GĐ G của docs/ke-hoach-rust.md) trên máy chủ trung tâm — CHUẨN BỊ, chưa
# chạy trên máy chủ thật (01/12/2026). Chạy bằng root trên máy chủ (Oracle ARM64, Ubuntu):
#
#   sudo bash cai_ocr.sh <tệp banin-ocr đích gnu của máy chủ>
#
# banin-ocr dựng ĐÍCH GNU (nạp onnxruntime động — bộ musl tĩnh của máy chủ không nạp được), trên máy ARM64 Linux (máy chạy GitHub
# ubuntu-24.04-arm như arm64.yml, hay chính máy chủ có cargo):
#   cd rust && cargo build --release --locked -p ocr --bin banin-ocr      →  target/release/banin-ocr
#
# Script làm:
#   1. chép banin-ocr vào /opt/banin/ocr/banin-ocr;
#   2. lấy thư viện onnxruntime aarch64 (libonnxruntime.so*) từ wheel onnxruntime CÙNG BẢN GHIM của constraints.txt (ort api-31 cần
#      onnxruntime từ 1.31) và thư mục mô hình của wheel rapidocr cùng bản ghim — pip download --require-hashes theo sha256 ghi sẵn
#      dưới (băm mọi wheel aarch64 / py3-none-any của bản ghim trên PyPI, đọc 16/12/2026), không cài gói nào vào Python của máy;
#      constraints.txt nâng bản mà bảng băm chưa sửa thì dừng;
#   3. chạy thử: banin-ocr nạp onnxruntime + mô hình (không đọc ảnh) — hỏng thì dừng, không ghi cấu hình;
#   4. ghi BANIN_CUA_OCR / BANIN_CUA_OCR_ORT / BANIN_CUA_OCR_MO_HINH vào /etc/banin/trung_tam.env (dịch vụ banin-cua đọc qua
#      EnvironmentFile) rồi khởi động lại banin-cua.
# Không đặt ba biến (hay gỡ dòng của chúng) thì cửa Rust nhường tuyến doc-vung cho bản Python như trước. Gỡ: xóa ba dòng trong
# /etc/banin/trung_tam.env, systemctl restart banin-cua.
set -euo pipefail

NGUON="${1:?cần đường dẫn tệp banin-ocr (đích gnu của máy chủ)}"
GOC=/opt/banin/ocr
ENV=/etc/banin/trung_tam.env
THU_MUC_RANG_BUOC="$(cd "$(dirname "$0")/../.." && pwd)"
RANG_BUOC="$THU_MUC_RANG_BUOC/constraints.txt"

[ "$(id -u)" = 0 ] || { echo "Dừng: chạy bằng root (sudo)"; exit 1; }
[ -f "$NGUON" ] || { echo "Dừng: không có tệp $NGUON"; exit 1; }
file -b "$NGUON" | grep -q 'ARM aarch64' || { echo "Dừng: $NGUON không phải nhị phân ARM64: $(file -b "$NGUON")"; exit 1; }
file -b "$NGUON" | grep -q 'dynamically linked' || { echo "Dừng: banin-ocr phải là đích gnu (liên kết động) — bản musl tĩnh không nạp được onnxruntime"; exit 1; }
[ -f "$RANG_BUOC" ] || { echo "Dừng: không thấy $RANG_BUOC (chạy từ thư mục mã của máy chủ: /opt/banin/app/trung_tam/trien_khai)"; exit 1; }

ban() { grep -E "^$1==" "$RANG_BUOC" | head -n1 | cut -d= -f3; }
ORT_BAN="$(ban onnxruntime)"
OCR_BAN="$(ban rapidocr)"
[ -n "$ORT_BAN" ] && [ -n "$OCR_BAN" ] || { echo "Dừng: constraints.txt thiếu bản ghim onnxruntime / rapidocr"; exit 1; }
# sha256 các wheel của bản ghim (https://pypi.org/pypi/<gói>/<bản>/json, đọc 16/12/2026)
BAN_BAM_ORT=1.32.0
BAN_BAM_OCR=3.10.1
if [ "$ORT_BAN" != "$BAN_BAM_ORT" ] || [ "$OCR_BAN" != "$BAN_BAM_OCR" ]; then
    echo "Dừng: constraints.txt ghim onnxruntime $ORT_BAN / rapidocr $OCR_BAN, bảng băm của script là $BAN_BAM_ORT / $BAN_BAM_OCR — sửa bảng băm"
    exit 1
fi
BAM_ORT=(
    2303372a85299b6757b0e11e1cbf13e410ddf7e10c37f4b37e99d1c90e7daf7c   # cp311 manylinux_2_28_aarch64
    e36c187006e7a7c8b8d6d57f1a209dd63f52430dca6c282b177718ad6b841054   # cp312
    54d02baff2df38777b4c3cc7af326406fe8b8a48f54720f4c446d2d327920a79   # cp313
    b01314ab8aa8176919818b19b899cd1cd72b5e4fc33e1127396f043206b6ceed   # cp313t
    4135431395c1f37de0811f452c20a8b774f51812fda6c49611ed9899bbdbeeb4   # cp314
    2c4338c899144fd055a86c1d89424001db60e48a474e198c0fd0d1d577e4b663   # cp314t
)
BAM_OCR=(2ee479ab844a802aaffb22b8dd3ae05b5a5f73094578cfdd533c16bf8431a31d)   # py3-none-any

TAM="$(mktemp -d)"
trap 'rm -rf "$TAM"' EXIT
PY=python3
PYV="$($PY -c 'import sys; print(f"{sys.version_info.major}{sys.version_info.minor}")')"
echo "Tải wheel onnxruntime $ORT_BAN (aarch64, cp$PYV) và rapidocr $OCR_BAN (kiểm sha256)…"
{ printf 'onnxruntime==%s' "$ORT_BAN"; printf ' --hash=sha256:%s' "${BAM_ORT[@]}"; echo; } > "$TAM/ort.txt"
{ printf 'rapidocr==%s' "$OCR_BAN"; printf ' --hash=sha256:%s' "${BAM_OCR[@]}"; echo; } > "$TAM/ocr.txt"
$PY -m pip download --quiet --no-deps --require-hashes --only-binary=:all: --platform manylinux_2_27_aarch64 \
    --platform manylinux_2_28_aarch64 --python-version "$PYV" -d "$TAM/ort" -r "$TAM/ort.txt"
$PY -m pip download --quiet --no-deps --require-hashes --only-binary=:all: -d "$TAM/ocr" -r "$TAM/ocr.txt"

mkdir -p "$GOC/onnxruntime" "$GOC/mo_hinh.moi"
(cd "$TAM/ort" && $PY -m zipfile -e ./*.whl x)
cp "$TAM"/ort/x/onnxruntime/capi/libonnxruntime.so* "$GOC/onnxruntime/"
(cd "$TAM/ocr" && $PY -m zipfile -e ./*.whl x)
cp -r "$TAM"/ocr/x/rapidocr/models/. "$GOC/mo_hinh.moi/"
install -m 755 "$NGUON" "$GOC/banin-ocr.moi"
ORT="$(ls "$GOC"/onnxruntime/libonnxruntime.so.* 2>/dev/null | sort -V | tail -n1)"
[ -n "$ORT" ] || ORT="$GOC/onnxruntime/libonnxruntime.so"

echo "Chạy thử banin-ocr (nạp onnxruntime + mô hình)…"
if ! "$GOC/banin-ocr.moi" --ort "$ORT" --mo-hinh "$GOC/mo_hinh.moi" --luong 1; then
    rm -rf "$GOC/banin-ocr.moi" "$GOC/mo_hinh.moi"
    echo "Dừng: banin-ocr không nạp được onnxruntime / mô hình — chưa đổi cấu hình"
    exit 1
fi
# mô hình: cũ sang .cu, mới vào chỗ, rồi mới xóa cũ (không có mô hình chỉ trong khoảng giữa hai lần mv)
rm -rf "$GOC/mo_hinh.cu"
if [ -d "$GOC/mo_hinh" ]; then mv "$GOC/mo_hinh" "$GOC/mo_hinh.cu"; fi
mv "$GOC/mo_hinh.moi" "$GOC/mo_hinh"
rm -rf "$GOC/mo_hinh.cu"
mv "$GOC/banin-ocr.moi" "$GOC/banin-ocr"
chown -R root:root "$GOC" && chmod -R a+rX "$GOC"

sed -i '/^BANIN_CUA_OCR\(_ORT\|_MO_HINH\)\?=/d' "$ENV"
{
    echo "BANIN_CUA_OCR=$GOC/banin-ocr"
    echo "BANIN_CUA_OCR_ORT=$ORT"
    echo "BANIN_CUA_OCR_MO_HINH=$GOC/mo_hinh"
} >> "$ENV"
systemctl restart banin-cua
echo "Xong: cửa Rust đọc vùng bằng $GOC/banin-ocr (onnxruntime $ORT_BAN, rapidocr $OCR_BAN). Bật tuyến: dòng \"rust ghi\" của doc-vung trong cua_tuyen.txt."
