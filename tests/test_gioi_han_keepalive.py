"""Hồi quy WinError 10048 (Kiểm tổng #729): mọi httpx.Client socket thật trong tests phải dùng keep-alive hạn ngắn.

Tắt hẳn keep-alive (max_keepalive_connections=0, #1158) làm mỗi yêu cầu mở một kết nối TCP mới; phía khách đóng trước
nên cổng ephemeral nằm TIME_WAIT (Windows mặc định 120 giây, dải cổng động 16384) — 4 worker xdist gọi hàng chục nghìn
yêu cầu localhost là cạn cổng, 147 test vỡ WinError 10048. Hạn keepalive_expiry=1.0 giây ngắn hơn hạn keep-alive của
uvicorn (5 giây) nên pool tự đóng kết nối rỗi trước máy chủ, tránh cả WinError 10053/10054 của kết nối pool bị đóng sẵn
(#714/#716)."""

import re
from pathlib import Path

TESTS = Path(__file__).resolve().parent
MAU = re.compile(r'httpx\.Limits\(([^)]*)\)')


def test_moi_httpx_limits_deu_keepalive_han_ngan():
    sai = []
    dem = 0
    for tep in TESTS.rglob('*.py'):
        if tep == Path(__file__):
            continue
        for so, dong in enumerate(tep.read_text('utf-8').splitlines(), 1):
            for m in MAU.finditer(dong):
                dem += 1
                tham = m.group(1)
                han = re.search(r'keepalive_expiry=([\d.]+)', tham)
                if 'max_keepalive_connections=0' in tham or not han or float(han.group(1)) > 2:
                    sai.append(f'{tep.relative_to(TESTS)}:{so}: httpx.Limits({tham})')
    assert dem > 0, 'regex không quét được httpx.Limits nào — test xanh rỗng, kiểm tra lại mẫu MAU'
    assert not sai, ('httpx.Limits phải keep-alive hạn <=2 giây (tắt hẳn cạn cổng WinError 10048 #729, '
                     'hạn dài vỡ 10053/10054 #714/#716):\n' + '\n'.join(sai))


def test_khong_goi_httpx_mot_lan_ngoai_pool():
    # httpx.get/post tạo Client + kết nối mới mỗi lời gọi: TIME_WAIT cạn cổng (10048 #1164), vòng chờ máy chủ bật
    # (50 ms/lần) là nguồn chính. Lời gọi một lần phải qua http_that.goi (pool dùng chung, keep-alive hạn 1 giây).
    sai = [f'{tep.relative_to(TESTS)}:{so}' for tep in TESTS.rglob('*.py') if tep != Path(__file__)
           for so, dong in enumerate(tep.read_text('utf-8').splitlines(), 1)
           if re.search(r'httpx\.(get|post|put|delete|patch|head|options|request)\(', dong)]
    assert not sai, 'dùng http_that.goi thay httpx.get/post một lần (cạn cổng WinError 10048 #1164):\n' + '\n'.join(sai)
