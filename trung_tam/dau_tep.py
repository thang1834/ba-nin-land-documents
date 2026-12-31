"""Header Content-Disposition của tệp phát cho trình duyệt (docs/quy-uoc-ten-file.md, #1041).

Một chỗ duy nhất dựng header tên file có dấu cho máy chủ trung tâm: tuyến tải file cây tệp địa bàn
(routers/tho.py), gói ZIP (goi_zip.py) và xem tệp của một đơn (routers/don_dkdd.py) — trước đây hai
chỗ sau chỉ có `filename*`, thiếu bản ASCII dự phòng cho trình duyệt / proxy cũ. Bản Rust:
tep/mod.rs `dau_ten_file` (cùng kỳ vọng, test hai bên giữ khớp nhau)."""

import unicodedata
from urllib.parse import quote


def file_name_prefix(name: str, disposition: str = 'attachment', fallback: str = 'tai_ve') -> str:
    """Content-Disposition chuẩn RFC 5987: `filename` ASCII bỏ dấu đúng cho trình duyệt cũ,
    `filename*` UTF-8 giữ nguyên tên hiển thị có dấu. Không đặt tên có dấu thẳng vào `filename=`.
    Bản ASCII bỏ thêm dấu nháy / gạch chéo ngược / ký tự điều khiển (tên file có thể do người dùng
    đặt — không để vỡ header); `filename*` qua quote nên giữ nguyên tên hiển thị. Tên toàn ký tự
    bị lọc thì bản ASCII là `fallback` (mặc định `tai_ve`; tải đơn/thông báo truyền tên dự phòng
    riêng `Don_dang_ky.*`/`Thong_bao.*` — #1033)."""
    ascii_name = unicodedata.normalize('NFD', name.replace('đ', 'd').replace('Đ', 'D'))
    ascii_name = ''.join(char for char in ascii_name if not unicodedata.combining(char))
    ascii_name = ''.join(char for char in ascii_name.encode('ascii', 'ignore').decode()
                        if char not in '"\\' and 32 <= ord(char) != 127) or fallback
    return f'{disposition}; filename="{ascii_name}"; filename*=UTF-8\'\'{quote(name)}'
