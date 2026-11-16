"""Mã QR (PNG) — máy chủ trung tâm dùng cho mã ghép điện thoại (trung_tam/routers/dang_nhap.py). Phần IP LAN / liên kết trang điện thoại
của máy chủ tiếp nhận 8510 đã bỏ cùng máy chủ đó (16/11/2026)."""

import io


def qr_png(noi_dung, ty_le=6):
    """PNG mã QR (segno, thuần Python) của một chuỗi (liên kết ghép điện thoại)."""
    import segno
    ra = io.BytesIO()
    segno.make(noi_dung, error='m').save(ra, kind='png', scale=ty_le, border=2)
    return ra.getvalue()
