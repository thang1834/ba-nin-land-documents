"""
Chọn chạy một bước bằng script Python hay lệnh Rust (`banin <lệnh>`, mã ở rust/crates/banin) — docs/ke-hoach-rust.md GĐ3.

Biến môi trường, đọc ở mỗi lần chạy:
  BANIN_LENH_RUST      các lệnh bật, cách nhau dấu phẩy hoặc khoảng trắng ("buoc-0, tinh-trang"); không đặt = Python hết (mặc định)
  BANIN_LENH_RUST_TEP  đường dẫn nhị phân `banin`; không có file thì chạy Python và ghi một dòng cảnh báo

Lệnh Rust cùng tham số, cùng nhật ký từng dòng và mã thoát với script, nên nơi gọi không phải biết đang chạy bản nào.
"""

import logging
import os
import sys
from pathlib import Path

BIEN, BIEN_TEP = 'BANIN_LENH_RUST', 'BANIN_LENH_RUST_TEP'
LENH = {'0_kiem_tra.py': 'buoc-0', 'tinh_trang.py': 'tinh-trang'}        # script đã có bản Rust → lệnh con (rust/crates/banin/src/main.rs BANG)


def lenh(script, doi_so, python=None):
    """Dòng lệnh chạy `script` (đường dẫn file .py) với `doi_so`: bản Rust khi lệnh của nó đang bật và có nhị phân, không thì Python."""
    ten = LENH.get(Path(script).name)
    if ten and ten in os.environ.get(BIEN, '').replace(',', ' ').split():
        tep = os.environ.get(BIEN_TEP, '')
        if os.path.isfile(tep):
            return [tep, ten, *doi_so]
        logging.getLogger('lenh_rust').warning('%s bật %s nhưng %s không trỏ tới file nào — chạy bản Python', BIEN, ten, BIEN_TEP)
    return [python or sys.executable, '-X', 'utf8', str(script), *doi_so]
