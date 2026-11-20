"""Ai đang làm hồ sơ nào ở trang Rà soát OCR (20/11/2026 — người dùng: "người này người kia cùng làm 1 hồ sơ cùng lúc, … để mọi người
biết ai đang làm hồ sơ nào, phiên nào"). Chỉ để BIẾT, không khóa: hai người vẫn mở / sửa được cùng hồ sơ (khóa lạc quan theo dòng ở
routers/ra_soat.py lo việc ghi đè).

Giữ trong bộ nhớ của máy chủ (app.state.dang_lam), không vào CSDL: uvicorn một tiến trình (__main__.py, như đếm tần suất ở bao_mat.py);
khởi động lại thì mất hết, mỗi trang gửi lại sau tối đa một nhịp. Mỗi TAB trình duyệt một mục (một người mở hai tab là hai mục); mục
không được gửi lại sau HET_HAN giây thì coi như đã rời (đóng máy, mất mạng — rời trang bình thường thì trang tự xóa mục của mình)."""

import threading
import time
from dataclasses import dataclass

HET_HAN = 90            # giây; trang gửi lại mỗi 20 giây (dang-lam.ts NHIP_MS) — tab ẩn lâu trình duyệt hãm hẹn giờ còn ~1 phút/lần


@dataclass
class Muc:
    nguoi_dung_id: int
    ten: str
    phien_ocr_id: int
    phien: str           # mã phiên OCR (trang ghép theo mã — ô Phiên nhớ theo mã)
    bang: str
    ma_ho_so: str
    ma_dong: str
    luc: float


class DangLam:
    """{địa bàn id: {(người dùng id, tab): Muc}}. Gọi từ nhóm luồng của FastAPI nên có khóa."""

    def __init__(self, dong_ho=time.monotonic):
        self._khoa = threading.Lock()
        self._theo_dia_ban: dict[int, dict[tuple[int, str], Muc]] = {}
        self._dong_ho = dong_ho

    def _don(self, ds):
        het = self._dong_ho() - HET_HAN
        for k in [k for k, m in ds.items() if m.luc < het]:
            del ds[k]

    def dat(self, dia_ban_id, nguoi_dung_id, tab, muc):
        """Ghi (hoặc thay) mục của tab này; `muc` None = tab không mở hồ sơ nào / đã rời trang (xóa mục)."""
        with self._khoa:
            ds = self._theo_dia_ban.setdefault(dia_ban_id, {})
            if muc is None:
                ds.pop((nguoi_dung_id, tab), None)
            else:
                muc.luc = self._dong_ho()
                ds[(nguoi_dung_id, tab)] = muc
            self._don(ds)

    def cua_dia_ban(self, dia_ban_id, tru_nguoi_dung_id=None):
        """→ các mục còn hạn của địa bàn, bỏ mục của `tru_nguoi_dung_id` (chính người hỏi — mọi tab của họ), xếp theo tên."""
        with self._khoa:
            ds = self._theo_dia_ban.get(dia_ban_id, {})
            self._don(ds)
            return sorted((m for m in ds.values() if m.nguoi_dung_id != tru_nguoi_dung_id), key=lambda m: (m.ten.lower(), m.ma_ho_so))
