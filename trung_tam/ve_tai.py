"""Vé tải: trình duyệt mở một liên kết thường (thẻ <a> không gửi được header Authorization) để tải thẳng xuống đĩa, vé là quyền. Bảng
ve_tai (UNLOGGED) — cấp ở tiến trình này, dùng ở tiến trình khác được; chỉ giữ sha256 của vé (256 bit, không đoán được).

24/11/2026: vé dùng được NHIỀU LẦN tới hết hạn (trước: một lần, 2 phút) — tải tiếp một gói ZIP nhiều GB sau khi đứt mạng là trình duyệt
gọi lại đúng liên kết đó kèm Range (trung_tam/goi_zip.py). Phần gọi tự kiểm lại quyền của người được cấp mỗi lần dùng.

Kiểm chéo 24/11/2026: vé nằm trong đường dẫn nên nhật ký truy cập của uvicorn (journalctl -u banin-api) ghi nguyên vé — AnVeTrongNhatKy
thay vé bằng "…" (trung_tam/__main__.py gắn vào logger uvicorn.access). Nhật ký `tai_zip` (luot_moi): lượt bắt đầu từ byte 0, hoặc IP
chưa có dòng nào cho đúng thứ đó trong hạn vé — xin Range từ byte 1 không còn tải trọn gói mà không để lại dòng nào."""

import hashlib
import logging
import re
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


def luot_moi(phien, dau, ip, han_giay, dia_ban_id, doi_tuong, doi_tuong_id, nguoi_id, khop=None):
    """Lượt tải này có ghi một dòng nhật ký `tai_zip` không: bắt đầu từ byte 0 thì có; tải tiếp (Range từ giữa gói) thì chỉ khi IP này chưa
    có dòng nào cho đúng thứ đó (đối tượng + người + `khop` trong `sau`) trong `han_giay` giây — liên kết lộ ra mà người khác dùng (IP khác)
    vẫn để lại dấu, còn trình duyệt của chính người tải tải tiếp thì không ghi trùng."""
    if dau == 0:
        return True
    dk = [M.NhatKy.dia_ban_id == dia_ban_id, M.NhatKy.luc >= func.now() - timedelta(seconds=han_giay), M.NhatKy.hanh_dong == 'tai_zip',
          M.NhatKy.doi_tuong == doi_tuong, M.NhatKy.doi_tuong_id == doi_tuong_id, M.NhatKy.nguoi_dung_id == nguoi_id,
          M.NhatKy.sau['ip'].astext == ip]
    dk += [M.NhatKy.sau[k].astext == str(v) for k, v in (khop or {}).items()]
    return phien.execute(select(M.NhatKy.id).where(*dk).limit(1)).first() is None


_VE_TRONG_DUONG = re.compile(r'(/api/v1/tai-zip-(?:ho-so|chia)/)[^/?#\s"]+')


class AnVeTrongNhatKy(logging.Filter):
    """Bộ lọc cho logger `uvicorn.access`: đường dẫn (đối thứ 3 của dòng nhật ký truy cập) có vé tải thì thay vé bằng "…" — vé dùng được
    nhiều lần trong 12 giờ, ai đọc được nhật ký dịch vụ cũng không lấy được gói."""

    def filter(self, record):
        a = record.args
        if isinstance(a, tuple) and len(a) >= 3 and isinstance(a[2], str) and '/tai-zip-' in a[2]:
            record.args = (*a[:2], _VE_TRONG_DUONG.sub(r'\1…', a[2]), *a[3:])
        return True
