"""
Chọn chạy một bước bằng script Python hay lệnh Rust (`banin <lệnh>`, mã ở rust/crates/banin) — docs/ke-hoach-rust.md GĐ3.

Biến môi trường, đọc ở mỗi lần chạy:
  BANIN_LENH_RUST      các lệnh bật, cách nhau dấu phẩy hoặc khoảng trắng ("buoc-0, tinh-trang"); không đặt = Python hết (mặc định)
  BANIN_LENH_RUST_TEP  đường dẫn nhị phân `banin`; không có file thì chạy Python và ghi một dòng cảnh báo

Lệnh Rust cùng tham số, cùng nhật ký từng dòng và mã thoát với script, nên nơi gọi không phải biết đang chạy bản nào.

Lệnh có thể NHƯỜNG bản Python (NHUONG: buoc-5, bao-cao-ngay): gặp đầu vào bản Rust không chắc làm trùng, nhị phân hoàn tác file đã ghi,
không in gì và thoát mã MA_NHUONG. Với các lệnh đó lenh() trả dòng lệnh chạy chính file này làm tấm đệm:
  python -X utf8 lenh_rust.py <nhị phân> <lệnh> <script> <tham số…>
chạy nhị phân (chung stdin / stdout / stderr), mã MA_NHUONG thì chạy script Python cùng tham số; mã thoát là của lượt cuối. Dừng tấm
đệm (hết giờ) không dừng tiến trình con đang chạy.
"""

import logging
import os
import subprocess
import sys
from pathlib import Path

BIEN, BIEN_TEP = 'BANIN_LENH_RUST', 'BANIN_LENH_RUST_TEP'
# script đã có bản Rust → lệnh con (rust/crates/banin/src/main.rs BANG)
LENH = {'0_kiem_tra.py': 'buoc-0', 'tinh_trang.py': 'tinh-trang', '5_export_ocr_report.py': 'buoc-5', 'bao_cao_ngay.py': 'bao-cao-ngay'}
NHUONG = {'buoc-5', 'bao-cao-ngay'}                       # lệnh có thể nhường bản Python (rust/crates/banin/src/nhuong.rs)
MA_NHUONG = 75


def lenh(script, doi_so, python=None):
    """Dòng lệnh chạy `script` (đường dẫn file .py) với `doi_so`: bản Rust khi lệnh của nó đang bật và có nhị phân, không thì Python."""
    ten = LENH.get(Path(script).name)
    py = python or sys.executable
    if ten and ten in os.environ.get(BIEN, '').replace(',', ' ').split():
        tep = os.environ.get(BIEN_TEP, '')
        if os.path.isfile(tep):
            if ten in NHUONG:
                return [py, '-X', 'utf8', str(Path(__file__).resolve()), tep, ten, str(script), *doi_so]
            return [tep, ten, *doi_so]
        logging.getLogger('lenh_rust').warning('%s bật %s nhưng %s không trỏ tới file nào — chạy bản Python', BIEN, ten, BIEN_TEP)
    return [py, '-X', 'utf8', str(script), *doi_so]


def dem(argv):
    """Tấm đệm: argv = [nhị phân, lệnh, script, tham số…] → mã thoát."""
    tep, ten, script, *doi_so = argv
    ma = subprocess.call([tep, ten, *doi_so])
    if ma == MA_NHUONG:
        ma = subprocess.call([sys.executable, '-X', 'utf8', script, *doi_so])
    return ma


if __name__ == '__main__':
    sys.exit(dem(sys.argv[1:]))
