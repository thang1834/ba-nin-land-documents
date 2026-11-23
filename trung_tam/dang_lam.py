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

HET_HAN = 90            # giây; trang gửi lại mỗi 20 giây (dang-lam.ts NHIP_MS) — tab ẩn lâu trình duyệt hãm hẹn giờ còn ~1 phút/lần
_BAY_GIO = func.clock_timestamp()
_KHOA = (M.DangLam.dia_ban_id, M.DangLam.nguoi_dung_id, M.DangLam.tab)
_KHONG_DO = {'synchronize_session': False}


@dataclass
class Muc:
    ten: str
    phien_ocr_id: int
    phien: str           # mã phiên OCR (trang ghép theo mã — ô Phiên nhớ theo mã)
    bang: str
    ma_ho_so: str
    ma_dong: str


def dat(phien, dia_ban_id, nguoi_dung_id, tab, muc):
    """Ghi (hoặc thay) dòng của tab này; `muc` None = tab không mở hồ sơ nào / đã rời trang (xóa dòng)."""
    if muc is None:
        phien.execute(delete(M.DangLam).where(M.DangLam.dia_ban_id == dia_ban_id, M.DangLam.nguoi_dung_id == nguoi_dung_id,
                                              M.DangLam.tab == tab).execution_options(**_KHONG_DO))
    else:
        gia_tri = {**asdict(muc), 'luc': _BAY_GIO}
        phien.execute(pg_insert(M.DangLam).values(dia_ban_id=dia_ban_id, nguoi_dung_id=nguoi_dung_id, tab=tab, **gia_tri)
                      .on_conflict_do_update(index_elements=['dia_ban_id', 'nguoi_dung_id', 'tab'], set_=gia_tri))
    # dòng đang bị yêu cầu khác giữ thì bỏ qua: hai máy cùng thức dậy, mỗi bên ghi dòng mình rồi dọn dòng bên kia sẽ khóa chéo
    phien.execute(delete(M.DangLam).where(tuple_(*_KHOA).in_(
        select(*_KHOA).where(M.DangLam.dia_ban_id == dia_ban_id, M.DangLam.luc < _BAY_GIO - timedelta(seconds=HET_HAN))
        .with_for_update(skip_locked=True))).execution_options(**_KHONG_DO))


def cua_dia_ban(phien, dia_ban_id, tru_nguoi_dung_id=None):
    """→ các dòng còn hạn của địa bàn, bỏ dòng của `tru_nguoi_dung_id` (chính người hỏi — mọi tab của họ), xếp theo tên."""
    cau = select(M.DangLam).where(M.DangLam.dia_ban_id == dia_ban_id, M.DangLam.luc >= _BAY_GIO - timedelta(seconds=HET_HAN))
    if tru_nguoi_dung_id is not None:
        cau = cau.where(M.DangLam.nguoi_dung_id != tru_nguoi_dung_id)
    return sorted(phien.execute(cau.execution_options(populate_existing=True)).scalars(), key=lambda m: (m.ten.lower(), m.ma_ho_so))
