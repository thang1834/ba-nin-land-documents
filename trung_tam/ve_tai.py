"""Vé tải: trình duyệt mở một liên kết thường (thẻ <a> không gửi được header Authorization) để tải thẳng xuống đĩa, vé là quyền. Bảng
ve_tai (UNLOGGED) — cấp ở tiến trình này, dùng ở tiến trình khác được; chỉ giữ sha256 của vé (256 bit, không đoán được).

24/11/2026: vé dùng được NHIỀU LẦN tới hết hạn (trước: một lần, 2 phút) — tải tiếp một gói ZIP nhiều GB sau khi đứt mạng là trình duyệt
gọi lại đúng liên kết đó kèm Range (trung_tam/goi_zip.py). Phần gọi tự kiểm lại quyền của người được cấp mỗi lần dùng."""

import hashlib
import secrets
from datetime import timedelta

from sqlalchemy import delete, func, select

from trung_tam import mo_hinh as M

_BAY_GIO = func.clock_timestamp()
_KHONG_DO = {'synchronize_session': False}


def _bam(ve):
    return hashlib.sha256(ve.encode('utf-8')).hexdigest()


def cap(phien, loai, du_lieu, han_giay):
    """→ vé mới (chuỗi) mang `du_lieu`; vé quá hạn của mọi người được dọn luôn."""
    phien.execute(delete(M.VeTai).where(M.VeTai.bam.in_(
        select(M.VeTai.bam).where(M.VeTai.het_han_luc < _BAY_GIO).with_for_update(skip_locked=True))).execution_options(**_KHONG_DO))
    ve = secrets.token_urlsafe(32)
    phien.add(M.VeTai(bam=_bam(ve), loai=loai, du_lieu=du_lieu, het_han_luc=_BAY_GIO + timedelta(seconds=han_giay)))
    return ve


def doc(phien, ve, loai):
    """Vé còn hạn, đúng loại → du_lieu; không có / hết hạn / khác loại → None. Không xóa vé: dùng lại được tới hết hạn."""
    return phien.execute(select(M.VeTai.du_lieu).where(M.VeTai.bam == _bam(ve), M.VeTai.loai == loai, M.VeTai.het_han_luc >= _BAY_GIO)).scalar()
