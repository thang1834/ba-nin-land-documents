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
#      onnxruntime từ 1.31) và thư mục mô hình của wheel rapidocr cùng bản ghim — pip download, không cài gói nào vào Python của máy;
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

TAM="$(mktemp -d)"
trap 'rm -rf "$TAM"' EXIT
PY=python3
PYV="$($PY -c 'import sys; print(f"{sys.version_info.major}{sys.version_info.minor}")')"
echo "Tải wheel onnxruntime $ORT_BAN (aarch64, cp$PYV) và rapidocr $OCR_BAN…"
$PY -m pip download --quiet --no-deps --only-binary=:all: --platform manylinux_2_27_aarch64 --platform manylinux_2_28_aarch64 \
    --python-version "$PYV" -d "$TAM/ort" "onnxruntime==$ORT_BAN"
$PY -m pip download --quiet --no-deps --only-binary=:all: -d "$TAM/ocr" "rapidocr==$OCR_BAN"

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
rm -rf "$GOC/mo_hinh"
mv "$GOC/mo_hinh.moi" "$GOC/mo_hinh"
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
