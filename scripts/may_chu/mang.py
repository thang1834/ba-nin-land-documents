"""Mã QR (PNG) — máy chủ trung tâm dùng cho mã ghép điện thoại (trung_tam/routers/dang_nhap.py). Phần IP LAN / liên kết trang điện thoại
của máy chủ tiếp nhận 8510 đã bỏ cùng máy chủ đó (16/11/2026)."""

import io


def qr_png(content, scale=6):
    """PNG mã QR (segno, thuần Python) của một chuỗi (liên kết ghép điện thoại)."""
    import segno
    output = io.BytesIO()
    segno.make(content, error='m').save(output, kind='png', scale=scale, border=2)
    return output.getvalue()
