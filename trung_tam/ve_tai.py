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

_NOW = func.clock_timestamp()
_NO_SYNC = {'synchronize_session': False}


def _ticket_hash(ticket):
    return hashlib.sha256(ticket.encode('utf-8')).hexdigest()


def cap(session, kind, payload, ttl_seconds):
    """→ vé mới (chuỗi) mang `payload`; vé quá hạn của mọi người được dọn luôn."""
    session.execute(delete(M.VeTai).where(M.VeTai.bam.in_(
        select(M.VeTai.bam).where(M.VeTai.het_han_luc < _NOW).with_for_update(skip_locked=True))).execution_options(**_NO_SYNC))
    ticket = secrets.token_urlsafe(32)
    session.add(M.VeTai(bam=_ticket_hash(ticket), loai=kind, du_lieu=payload, het_han_luc=_NOW + timedelta(seconds=ttl_seconds)))
    return ticket


def doc(session, ticket, kind):
    """Vé còn hạn, đúng loại → payload (cột `du_lieu`); không có / hết hạn / khác loại → None. Không xóa vé: dùng lại được tới hết hạn."""
    return session.execute(select(M.VeTai.du_lieu).where(M.VeTai.bam == _ticket_hash(ticket), M.VeTai.loai == kind, M.VeTai.het_han_luc >= _NOW)).scalar()


def luot_moi(session, start_byte, ip, ttl_seconds, dia_ban_id, target_type, target_id, user_id, match=None):
    """Lượt tải này có ghi một dòng nhật ký `tai_zip` không: bắt đầu từ byte 0 thì có; tải tiếp (Range từ giữa gói) thì chỉ khi IP này chưa
    có dòng nào cho đúng thứ đó (đối tượng + người + `match` trong `sau`) trong `ttl_seconds` giây — liên kết lộ ra mà người khác dùng (IP khác)
    vẫn để lại dấu, còn trình duyệt của chính người tải tải tiếp thì không ghi trùng."""
    if start_byte == 0:
        return True
    conditions = [M.NhatKy.dia_ban_id == dia_ban_id, M.NhatKy.luc >= func.now() - timedelta(seconds=ttl_seconds), M.NhatKy.hanh_dong == 'tai_zip',
          M.NhatKy.doi_tuong == target_type, M.NhatKy.doi_tuong_id == target_id, M.NhatKy.nguoi_dung_id == user_id,
          M.NhatKy.sau['ip'].astext == ip]
    conditions += [M.NhatKy.sau[k].astext == str(v) for k, v in (match or {}).items()]
    return session.execute(select(M.NhatKy.id).where(*conditions).limit(1)).first() is None


_TICKET_IN_PATH = re.compile(r'(/api/v1/tai-zip-(?:ho-so|chia)/)[^/?#\s"]+')


class AnVeTrongNhatKy(logging.Filter):
    """Bộ lọc cho logger `uvicorn.access`: đường dẫn (đối thứ 3 của dòng nhật ký truy cập) có vé tải thì thay vé bằng "…" — vé dùng được
    nhiều lần trong 12 giờ, ai đọc được nhật ký dịch vụ cũng không lấy được gói."""

    def filter(self, record):
        args = record.args
        if isinstance(args, tuple) and len(args) >= 3 and isinstance(args[2], str) and '/tai-zip-' in args[2]:
            record.args = (*args[:2], _TICKET_IN_PATH.sub(r'\1…', args[2]), *args[3:])
        return True
