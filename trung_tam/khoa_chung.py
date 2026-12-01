"""Khóa giữa các tiến trình của máy chủ (API Python, cửa Rust…) bằng advisory lock của PostgreSQL giữ THEO KẾT NỐI: kết nối riêng ngoài bể
của app, đóng kết nối — kể cả khi tiến trình chết — là nhả khóa. Dùng cho việc kéo dài ngoài CSDL (Drive, luồng nền); khóa trong một giao
dịch thì dùng pg_advisory_xact_lock như các tuyến ghi.

Số khóa (tiến trình viết bằng ngôn ngữ khác phải tính giống): 8 byte đầu, big-endian, có dấu của sha256("banin:" + các phần nối bằng ":").
  sheet:<thuộc tính>:<id địa bàn>   tạo / thay nội dung một Google Sheet cố định (bao_cao_drive.dong_bo_chung)
  thu_muc_bang                      tạo thư mục "0. Bảng theo dõi" (lấy SAU khóa sheet, cùng kết nối)
  chia_se:<id Sheet>                thêm / bỏ người xem một Sheet
  nen                               tiến trình chạy các luồng nền (MotMinh)
  lich_bao_cao_ngay                 một lượt 23:00 Báo cáo ngày (thu_giu — lich_bao_cao_ngay.chay_luot, banin-may-chu lich-nen)
  tep:<sha256>                      khóa GIAO DỊCH (pg_advisory_xact_lock) giữa ghi ảnh Tiếp nhận và xóa ảnh đã dọn (tiep_nhan.khoa_tep)"""

import hashlib
import threading
from contextlib import contextmanager
from functools import lru_cache

from sqlalchemy import create_engine, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.pool import NullPool


def so(*phan):
    return int.from_bytes(hashlib.sha256(('banin:' + ':'.join(map(str, phan))).encode('utf-8')).digest()[:8], 'big', signed=True)


@lru_cache(maxsize=4)
def _may_rieng(url):
    return create_engine(url, poolclass=NullPool, isolation_level='AUTOCOMMIT')


def ket_noi_rieng(engine):
    """Kết nối mới tới cùng CSDL, ngoài bể, tự commit từng câu; người gọi đóng."""
    return _may_rieng(engine.url).connect()


def khoa_tren(kn, *phan):
    """Lấy khóa trên kết nối đang giữ khóa khác (nhả khi đóng kết nối)."""
    kn.execute(text('SELECT pg_advisory_lock(:k)'), {'k': so(*phan)})


@contextmanager
def giu(engine, *phan):
    """Giữ khóa trong khối with (chờ tới lượt) → kết nối đang giữ khóa."""
    kn = ket_noi_rieng(engine)
    try:
        khoa_tren(kn, *phan)
        yield kn
    finally:
        kn.close()


@contextmanager
def thu_giu(engine, *phan):
    """Thử lấy khóa, không chờ: → True (giữ tới hết khối with) | False (tiến trình khác đang giữ)."""
    kn = ket_noi_rieng(engine)
    try:
        yield bool(kn.execute(text('SELECT pg_try_advisory_lock(:k)'), {'k': so(*phan)}).scalar())
    finally:
        kn.close()


class MotMinh:
    """Một việc chỉ một tiến trình được làm: tiến trình nào lấy được khóa thì giữ tới khi nó tắt hay mất kết nối; tiến trình khác hỏi lại ở
    mỗi lượt và thay khi khóa nhả."""

    def __init__(self, engine, ten):
        self._engine, self._so, self._khoa, self._kn = engine, so(ten), threading.Lock(), None

    def la_minh(self):
        """Tiến trình này đang giữ (hoặc vừa lấy được) việc không. Không tới được CSDL → lỗi của SQLAlchemy."""
        with self._khoa:
            if self._kn is not None:
                try:
                    self._kn.execute(text('SELECT 1'))
                    return True
                except SQLAlchemyError:             # PostgreSQL khởi động lại: khóa đã nhả theo kết nối cũ
                    self.nha()
            kn = ket_noi_rieng(self._engine)
            try:
                if kn.execute(text('SELECT pg_try_advisory_lock(:k)'), {'k': self._so}).scalar():
                    self._kn, kn = kn, None
            finally:
                if kn is not None:
                    kn.close()
            return self._kn is not None

    def nha(self):
        kn, self._kn = self._kn, None
        if kn is not None:
            try:
                kn.close()
            except SQLAlchemyError:
                pass
