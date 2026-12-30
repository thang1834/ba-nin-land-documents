"""Ai đang làm hồ sơ nào ở trang Rà soát OCR (20/11/2026 — người dùng: "người này người kia cùng làm 1 hồ sơ cùng lúc, … để mọi người
biết ai đang làm hồ sơ nào, phiên nào"). Chỉ để BIẾT, không khóa: hai người vẫn mở / sửa được cùng hồ sơ (khóa lạc quan theo dòng ở
routers/ra_soat.py lo việc ghi đè).

Bảng dang_lam (UNLOGGED) — mọi tiến trình máy chủ thấy cùng một danh sách. Mỗi TAB trình duyệt một dòng (một người mở hai tab là hai
dòng); dòng không được gửi lại sau HET_HAN giây thì coi như đã rời (đóng máy, mất mạng — rời trang bình thường thì trang tự xóa dòng của
mình)."""

from dataclasses import asdict, dataclass
from datetime import timedelta

from sqlalchemy import delete, func, select, tuple_
from sqlalchemy.dialects.postgresql import insert as pg_insert

from trung_tam import mo_hinh as M

EXPIRED = 90            # giây; trang gửi lại mỗi 20 giây (dang-lam.ts NHIP_MS) — tab ẩn lâu trình duyệt hãm hẹn giờ còn ~1 phút/lần
_NOW = func.clock_timestamp()
_KEY = (M.Presence.dia_ban_id, M.Presence.nguoi_dung_id, M.Presence.tab)
_NO_SYNC = {'synchronize_session': False}


@dataclass
class Entry:
    ten: str
    phien_ocr_id: int
    phien: str           # mã phiên OCR (trang ghép theo mã — ô Phiên nhớ theo mã)
    bang: str
    ma_ho_so: str
    ma_dong: str


def set_entry(session, locality_id, user_id, tab, entry):
    """Ghi (hoặc thay) dòng của tab này; `entry` None = tab không mở hồ sơ nào / đã rời trang (xóa dòng)."""
    if entry is None:
        session.execute(delete(M.Presence).where(M.Presence.dia_ban_id == locality_id, M.Presence.nguoi_dung_id == user_id,
                                              M.Presence.tab == tab).execution_options(**_NO_SYNC))
    else:
        values = {**asdict(entry), 'luc': _NOW}
        session.execute(pg_insert(M.Presence).values(dia_ban_id=locality_id, nguoi_dung_id=user_id, tab=tab, **values)
                      .on_conflict_do_update(index_elements=['dia_ban_id', 'nguoi_dung_id', 'tab'], set_=values))
    # dòng đang bị yêu cầu khác giữ thì bỏ qua: hai máy cùng thức dậy, mỗi bên ghi dòng mình rồi dọn dòng bên kia sẽ khóa chéo
    session.execute(delete(M.Presence).where(tuple_(*_KEY).in_(
        select(*_KEY).where(M.Presence.dia_ban_id == locality_id, M.Presence.luc < _NOW - timedelta(seconds=EXPIRED))
        .with_for_update(skip_locked=True))).execution_options(**_NO_SYNC))


def of_locality(session, locality_id, exclude_user_id=None):
    """→ các dòng còn hạn của địa bàn, bỏ dòng của `exclude_user_id` (chính người hỏi — mọi tab của họ), xếp theo tên."""
    query = select(M.Presence).where(M.Presence.dia_ban_id == locality_id, M.Presence.luc >= _NOW - timedelta(seconds=EXPIRED))
    if exclude_user_id is not None:
        query = query.where(M.Presence.nguoi_dung_id != exclude_user_id)
    return sorted(session.execute(query.execution_options(populate_existing=True)).scalars(), key=lambda row: (row.ten.lower(), row.ma_ho_so))
