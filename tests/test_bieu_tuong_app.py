"""Logo / favicon của app (13/11/2026): chữ T trắng trong ô vuông đen bo góc. Giao diện chính lấy ui/web/public/ (Vite chép nguyên sang
dist/). Bản sao ở trang điện thoại của máy chủ tiếp nhận 8510 (data/templates/may_chu/) đã bỏ cùng máy chủ đó (16/11/2026)."""
from pathlib import Path

import pytest
from PIL import Image


ROOT = Path(__file__).resolve().parent.parent
PUBLIC = ROOT / 'ui' / 'web' / 'public'


@pytest.mark.ma_nguon                     # đọc nguồn Vue (ui/web/public, index.html, ThanhBen.vue) — bản đóng gói chỉ có ui/web/dist
def test_bo_bieu_tuong_du_va_khop_nhau():
    """favicon.svg; favicon.ico có cỡ 16 / 32 / 48 (tab trình duyệt, khay hệ thống); index.html trỏ đúng file; thanh bên mở hiện logo
    kèm chữ thangdz."""
    svg = (PUBLIC / 'favicon.svg').read_bytes()
    assert b'<svg' in svg and b'<script' not in svg
    co = Image.open(PUBLIC / 'favicon.ico').info['sizes']
    assert {(16, 16), (32, 32), (48, 48)} <= set(co)
    web = (ROOT / 'ui' / 'web' / 'index.html').read_text(encoding='utf-8')
    # đường dẫn TƯƠNG ĐỐI theo <base href> (16/11/2026, bản web): đúng cả ở / của máy chủ giao diện lẫn /lam-viec/ của máy chủ trung tâm
    assert '<base href="/">' in web and 'rel="icon" href="favicon.ico"' in web and 'rel="icon" href="favicon.svg"' in web
    tb = (ROOT / 'ui' / 'web' / 'src' / 'components' / 'chung' / 'ThanhBen.vue').read_text(encoding='utf-8')
    assert "const LOGO = 'favicon.svg'" in tb and ':src="LOGO"' in tb and '<span>thangdz</span>' in tb

