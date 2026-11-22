#!/usr/bin/env bash
# Chạy cả thử nghiệm Excel: dữ liệu giả → bản Python (chuẩn) → hai cách Rust → so từng ô → cổng kiểm LibreOffice.
#   bash chay.sh <thư mục làm việc> [số dòng=40]      (cần: cargo build --release trước, CARGO_TARGET_DIR đã đặt)
set -u
S=$1
N=${2:-40}
D=$(cd "$(dirname "$0")" && pwd)
B=${CARGO_TARGET_DIR:-$D/../target}/release/mau-excel
PY="python -X utf8 -B"
[ -f "$S/mau_trang.xlsx" ] || $PY "$D/chuan.py" du-lieu "$S"
for m in trang kho lo excel; do
  [ -f "$S/mau_$m.xlsx" ] || continue
  echo "===== mẫu $m, $N dòng"
  echo "Python  $($PY "$D/chuan.py" python "$S/mau_$m.xlsx" "$S/ca_$N.json" "$S/py_${m}_$N.xlsx") s"
  for c in xml umya; do
    echo "----- $c: $("$B" $c "$S/mau_$m.xlsx" "$S/ca_$N.json" "$S/${c}_${m}_$N.xlsx") s"
    if [ $c = xml ]; then
      $PY "$D/so_sanh.py" "$S/py_${m}_$N.xlsx" "$S/${c}_${m}_$N.xlsx"
    else
      $PY "$D/so_sanh.py" "$S/py_${m}_$N.xlsx" "$S/${c}_${m}_$N.xlsx" --sheet "BIEU 01"
    fi
  done
done
