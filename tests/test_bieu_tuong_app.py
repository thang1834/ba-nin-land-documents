"""Logo / favicon của app (13/11/2026): chữ T trắng trong ô vuông đen bo góc. Giao diện chính lấy ui/web/public/ (Vite chép nguyên sang
dist/), trang điện thoại của máy chủ tiếp nhận lấy data/templates/may_chu/ (phục vụ ở /tinh/)."""
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from test_may_chu_api import GOC, may_chu  # noqa: F401 — fixture

ROOT = Path(__file__).resolve().parent.parent
PUBLIC = ROOT / 'ui' / 'web' / 'public'
MAY_CHU = ROOT / 'data' / 'templates' / 'may_chu'


@pytest.mark.ma_nguon                     # đọc nguồn Vue (ui/web/public, index.html, ThanhBen.vue) — bản đóng gói chỉ có ui/web/dist
def test_bo_bieu_tuong_du_va_khop_nhau():
    """Hai trang dùng cùng một hình: favicon.svg ở hai nơi giống hệt nhau; favicon.ico có cỡ 16 / 32 (tab trình duyệt, khay hệ thống);
    index.html của hai trang trỏ đúng file; thanh bên mở hiện logo kèm chữ thangdz."""
    svg = (PUBLIC / 'favicon.svg').read_bytes()
    assert svg == (MAY_CHU / 'favicon.svg').read_bytes() and b'<svg' in svg and b'<script' not in svg
    co = Image.open(PUBLIC / 'favicon.ico').info['sizes']
    assert {(16, 16), (32, 32), (48, 48)} <= set(co)
    assert Image.open(MAY_CHU / 'apple-touch-icon.png').size == (180, 180)
    web = (ROOT / 'ui' / 'web' / 'index.html').read_text(encoding='utf-8')
    assert 'rel="icon" href="/favicon.ico"' in web and 'rel="icon" href="/favicon.svg"' in web
    dt = (MAY_CHU / 'index.html').read_text(encoding='utf-8')
    assert 'rel="icon" href="/tinh/favicon.svg"' in dt and 'rel="apple-touch-icon" href="/tinh/apple-touch-icon.png"' in dt
    tb = (ROOT / 'ui' / 'web' / 'src' / 'components' / 'chung' / 'ThanhBen.vue').read_text(encoding='utf-8')
    assert 'src="/favicon.svg"' in tb and '<span>thangdz</span>' in tb


def test_trang_dien_thoai_phuc_vu_bieu_tuong(may_chu):  # noqa: F811
    c = TestClient(may_chu, base_url=GOC)
    r = c.get('/tinh/favicon.svg')
    assert r.status_code == 200 and r.headers['content-type'].startswith('image/svg+xml')
    r = c.get('/tinh/apple-touch-icon.png')
    assert r.status_code == 200 and r.headers['content-type'] == 'image/png'
