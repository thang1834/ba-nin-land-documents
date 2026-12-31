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


def lock_number(*parts):
    return int.from_bytes(hashlib.sha256(('banin:' + ':'.join(map(str, parts))).encode('utf-8')).digest()[:8], 'big', signed=True)


@lru_cache(maxsize=4)
def _own_engine(url):
    return create_engine(url, poolclass=NullPool, isolation_level='AUTOCOMMIT')


def private_connection(engine):
    """Kết nối mới tới cùng CSDL, ngoài bể, tự commit từng câu; người gọi đóng."""
    return _own_engine(engine.url).connect()


def lock_on(connection, *parts):
    """Lấy khóa trên kết nối đang giữ khóa khác (nhả khi đóng kết nối)."""
    connection.execute(text('SELECT pg_advisory_lock(:k)'), {'k': lock_number(*parts)})


@contextmanager
def keep(engine, *parts):
    """Giữ khóa trong khối with (chờ tới lượt) → kết nối đang giữ khóa."""
    connection = private_connection(engine)
    try:
        lock_on(connection, *parts)
        yield connection
    finally:
        connection.close()


@contextmanager
def try_hold(engine, *parts):
    """Thử lấy khóa, không chờ: → True (giữ tới hết khối with) | False (tiến trình khác đang giữ)."""
    connection = private_connection(engine)
    try:
        yield bool(connection.execute(text('SELECT pg_try_advisory_lock(:k)'), {'k': lock_number(*parts)}).scalar())
    finally:
        connection.close()


class Alone:
    """Một việc chỉ một tiến trình được làm: tiến trình nào lấy được khóa thì giữ tới khi nó tắt hay mất kết nối; tiến trình khác hỏi lại ở
    mỗi lượt và thay khi khóa nhả."""

    def __init__(self, engine, name):
        self._engine, self._number, self._mutex, self._connection = engine, lock_number(name), threading.Lock(), None

    def is_alone(self):
        """Tiến trình này đang giữ (hoặc vừa lấy được) việc không. Không tới được CSDL → lỗi của SQLAlchemy."""
        with self._mutex:
            if self._connection is not None:
                try:
                    self._connection.execute(text('SELECT 1'))
                    return True
                except SQLAlchemyError:             # PostgreSQL khởi động lại: khóa đã nhả theo kết nối cũ
                    self.release()
            connection = private_connection(self._engine)
            try:
                if connection.execute(text('SELECT pg_try_advisory_lock(:k)'), {'k': self._number}).scalar():
                    self._connection, connection = connection, None
            finally:
                if connection is not None:
                    connection.close()
            return self._connection is not None

    def release(self):
        connection, self._connection = self._connection, None
        if connection is not None:
            try:
                connection.close()
            except SQLAlchemyError:
                pass
