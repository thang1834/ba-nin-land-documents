#!/bin/bash
# Khởi động giao diện web cục bộ trên macOS (chỉ máy này truy cập được: http://127.0.0.1:8501) — bấm đúp trong Finder.
# Gói macOS (dong_goi --chi-ra-soat dựng trên Mac) không kèm Python: lần đầu tạo môi trường python/ từ Python 3.13 của máy
# (python.org) và cài thư viện đúng phiên bản máy dựng (constraints.txt).
cd "$(dirname "$0")" || exit 1
export PYTHONUTF8=1 PYTHONNOUSERSITE=1
unset PYTHONHOME PYTHONPATH
xattr -dr com.apple.quarantine . 2>/dev/null     # gói tải từ mạng: bỏ cờ cách ly để macOS cho nạp mã đã biên dịch (.so)
dung() { echo "$1"; read -r -p "Nhan Enter de dong cua so"; exit 1; }
if [ ! -x python/bin/python3 ]; then
  PY313=$(command -v python3.13) || dung "Chua co Python 3.13: cai tu https://www.python.org/downloads/macos/ roi mo lai file nay"
  echo "Lan dau: tao moi truong Python va cai thu vien (can mang, vai phut)..."
  RANG=(); [ -f constraints.txt ] && RANG=(-c constraints.txt)
  "$PY313" -m venv python && python/bin/python3 -m pip install -q --disable-pip-version-check -r requirements.txt "${RANG[@]}" \
    || { rm -rf python; dung "Cai thu vien loi (xem dong tren) — kiem tra mang roi mo lai file nay"; }
fi
python/bin/python3 -c "import fastapi, uvicorn, python_multipart" 2>/dev/null || dung "Moi truong python/ hong: xoa thu muc python roi mo lai file nay"
[ -f ui/web/dist/index.html ] || dung "Goi thieu ban dung giao dien web ui/web/dist: tai lai goi"
echo "Mo trinh duyet tai http://127.0.0.1:8501  (dong cua so nay de tat giao dien)"
# mở trình duyệt khi máy chủ giao diện CỦA ỨNG DỤNG NÀY trả lời (tối đa 90 giây)
(for _ in $(seq 90); do curl -fs --max-time 2 http://127.0.0.1:8501/api/he-thong/suc-khoe | grep -q gtdd-giao-dien && { open http://127.0.0.1:8501; break; }; sleep 1; done) &
exec python/bin/python3 -X utf8 scripts/may_chu_giao_dien.py --cong 8501
