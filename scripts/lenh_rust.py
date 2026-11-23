"""
Chọn chạy một bước bằng script Python hay lệnh Rust (`banin <lệnh>`, mã ở rust/crates/banin) — docs/ke-hoach-rust.md GĐ3.

Biến môi trường, đọc ở mỗi lần chạy:
  BANIN_LENH_RUST      các lệnh bật, cách nhau dấu phẩy hoặc khoảng trắng ("buoc-0, tinh-trang"); không đặt = Python hết (mặc định)
  BANIN_LENH_RUST_TEP  đường dẫn nhị phân `banin`; không có file thì chạy Python và ghi một dòng cảnh báo

`thong-bao` (Bước 5 --thong-bao, scripts/thong_bao_kq.xuat) không phải script riêng: xuat() hỏi nhi_phan('thong-bao'), gọi
`banin thong-bao` rồi tự làm bằng Python khi lệnh thoát mã MA_NHUONG (bản Rust chưa chắc làm trùng, chưa in / ghi gì) hay lỗi.

Lệnh Rust cùng tham số, cùng nhật ký từng dòng và mã thoát với script, nên nơi gọi không phải biết đang chạy bản nào.
"""

import logging
import os
import sys
from pathlib import Path

BIEN, BIEN_TEP = 'BANIN_LENH_RUST', 'BANIN_LENH_RUST_TEP'
MA_NHUONG = 75                          # rust/crates/banin/src/thong_bao.rs
# script đã có bản Rust → lệnh con (rust/crates/banin/src/main.rs BANG); thong_bao_kq.py không chạy như script: xuat() gọi nhi_phan()
LENH = {'0_kiem_tra.py': 'buoc-0', 'tinh_trang.py': 'tinh-trang', 'thong_bao_kq.py': 'thong-bao'}


def lenh(script, doi_so, python=None):
    """Dòng lệnh chạy `script` (đường dẫn file .py) với `doi_so`: bản Rust khi lệnh của nó đang bật và có nhị phân, không thì Python."""
    ten = LENH.get(Path(script).name)
    if ten and ten in os.environ.get(BIEN, '').replace(',', ' ').split():
        tep = os.environ.get(BIEN_TEP, '')
        if os.path.isfile(tep):
            return [tep, ten, *doi_so]
        logging.getLogger('lenh_rust').warning('%s bật %s nhưng %s không trỏ tới file nào — chạy bản Python', BIEN, ten, BIEN_TEP)
    return [python or sys.executable, '-X', 'utf8', str(script), *doi_so]


def nhi_phan(ten):
    """Đường dẫn nhị phân `banin` khi lệnh `ten` đang bật và có file; không thì None (bật mà thiếu file: một dòng cảnh báo) — cho phần
    gọi bản Rust trong cùng tiến trình Python (thong_bao_kq.xuat), tự chạy bản Python khi None hay khi lệnh nhường."""
    if ten not in os.environ.get(BIEN, '').replace(',', ' ').split():
        return None
    tep = os.environ.get(BIEN_TEP, '')
    if os.path.isfile(tep):
        return tep
    logging.getLogger('lenh_rust').warning('%s bật %s nhưng %s không trỏ tới file nào — chạy bản Python', BIEN, ten, BIEN_TEP)
    return None
