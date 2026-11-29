"""Thư mục này đặt vào PYTHONPATH thì MỌI tiến trình Python (kể cả `python -m …` do bản Rust gọi) đổi lời gọi Google sang máy chủ Google giả
ở biến GOOGLE_GIA (chay_python_google.py) — cho test_lich_nen_rust.py, nơi `banin-may-chu lich-nen` gọi lại bản Python bằng
`$BANIN_LICH_PYTHON -m trung_tam.lich_nen …`. Không đặt GOOGLE_GIA thì không làm gì. Không phải test (pytest không gom)."""

import os
import sys

if os.environ.get('GOOGLE_GIA'):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    import chay_python_google  # noqa: E402,F401  — vá requests
