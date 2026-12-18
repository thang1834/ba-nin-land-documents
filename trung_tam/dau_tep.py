"""Header Content-Disposition của tệp phát cho trình duyệt (docs/quy-uoc-ten-file.md, #1041).

Một chỗ duy nhất dựng header tên file có dấu cho máy chủ trung tâm: tuyến tải file cây tệp địa bàn
(routers/tho.py), gói ZIP (goi_zip.py) và xem tệp của một đơn (routers/don_dkdd.py) — trước đây hai
chỗ sau chỉ có `filename*`, thiếu bản ASCII dự phòng cho trình duyệt / proxy cũ. Bản Rust:
tep/mod.rs `dau_ten_file` (cùng kỳ vọng, test hai bên giữ khớp nhau)."""

import unicodedata
from urllib.parse import quote


def dau_ten_file(ten: str, cach: str = 'attachment') -> str:
    """Content-Disposition chuẩn RFC 5987: `filename` ASCII bỏ dấu đúng cho trình duyệt cũ,
    `filename*` UTF-8 giữ nguyên tên hiển thị có dấu. Không đặt tên có dấu thẳng vào `filename=`.
    Bản ASCII bỏ thêm dấu nháy / gạch chéo ngược / ký tự điều khiển (tên file có thể do người dùng
    đặt — không để vỡ header); `filename*` qua quote nên giữ nguyên tên hiển thị."""
    ascii_ten = unicodedata.normalize('NFD', ten.replace('đ', 'd').replace('Đ', 'D'))
    ascii_ten = ''.join(c for c in ascii_ten if not unicodedata.combining(c))
    ascii_ten = ''.join(c for c in ascii_ten.encode('ascii', 'ignore').decode()
                        if c not in '"\\' and 32 <= ord(c) != 127) or 'tai_ve'
    return f'{cach}; filename="{ascii_ten}"; filename*=UTF-8\'\'{quote(ten)}'
