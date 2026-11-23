"""Vé tải dùng một lần: trình duyệt mở một liên kết thường (thẻ <a> không gửi được header Authorization) để tải thẳng xuống đĩa, vé là
quyền. Bảng ve_tai (UNLOGGED) — cấp ở tiến trình này, dùng ở tiến trình khác được; chỉ giữ sha256 của vé (256 bit, không đoán được)."""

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


def dung(phien, ve, loai):
    """Lấy vé ra dùng → du_lieu; không có / đã dùng / hết hạn → None. Commit ngay: vé mất kể cả khi phần sau của yêu cầu báo lỗi, và hai
    yêu cầu cùng lúc chỉ một cái lấy được."""
    r = phien.execute(delete(M.VeTai).where(M.VeTai.bam == _bam(ve), M.VeTai.loai == loai)
                      .returning(M.VeTai.du_lieu, M.VeTai.het_han_luc >= _BAY_GIO).execution_options(**_KHONG_DO)).first()
    phien.commit()
    return r[0] if r is not None and r[1] else None
