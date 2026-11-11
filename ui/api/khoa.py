"""Khóa của máy chủ giao diện: khóa đọc-ghi quanh ngữ cảnh địa bàn, khóa theo tên (phiên / đơn vị / bộ / file) — BusyGuard phần khóa.

Mọi lệnh ghi phải tự kiểm ở máy chủ, không nhờ nút bị khóa ở trình duyệt (10-tong-hop.md mục 5 điểm 3). Chờ khóa có hạn: quá hạn trả
423 thay vì treo yêu cầu.
"""

import threading
from contextlib import contextmanager

from api.loi import DANG_KHOA, LoiApi

CHO_GIAY = 30


class KhoaDocGhi:
    """Nhiều người đọc / một người ghi, ưu tiên người ghi đang chờ (đổi địa bàn không bị đói). Không gắn với luồng: phụ thuộc có yield
    của FastAPI có thể mở và nhả ở hai luồng khác nhau."""

    def __init__(self):
        self._c = threading.Condition()
        self._doc = 0
        self._ghi = False
        self._cho_ghi = 0

    def _cho(self, dieu_kien, giay):
        if not self._c.wait_for(dieu_kien, timeout=giay):
            raise LoiApi(423, DANG_KHOA, 'Đang đổi địa bàn / thôn hoặc đang có thao tác khác giữ dữ liệu — chờ vài giây rồi làm lại.')

    def mo_doc(self, giay=CHO_GIAY):
        with self._c:
            self._cho(lambda: not self._ghi and not self._cho_ghi, giay)
            self._doc += 1

    def nha_doc(self):
        with self._c:
            self._doc -= 1
            self._c.notify_all()

    @contextmanager
    def doc(self, giay=CHO_GIAY):
        self.mo_doc(giay)
        try:
            yield
        finally:
            self.nha_doc()

    @contextmanager
    def ghi(self, giay=CHO_GIAY):
        with self._c:
            self._cho_ghi += 1
            try:
                self._cho(lambda: not self._ghi and not self._doc, giay)
            finally:
                self._cho_ghi -= 1
            self._ghi = True
        try:
            yield
        finally:
            with self._c:
                self._ghi = False
                self._c.notify_all()


class KhoaTheoTen:
    """Khóa theo tên ('bao_cao_ngay:t/p', 'phien:ocr_…', 'bo:…'): thao tác thứ hai cùng tên trong lúc thứ nhất chưa xong → 423 dang_khoa
    (không xếp hàng — bấm lặp / hai tab cùng bấm không chạy hai lần), hoặc chờ tối đa `cho` giây nếu truyền."""

    def __init__(self):
        self._khoa = threading.Lock()
        self._dang = {}

    @contextmanager
    def giu(self, ten, cau='Thao tác này đang chạy ở tab khác — chờ xong rồi làm lại.', cho=0.0):
        with self._khoa:
            k = self._dang.setdefault(ten, threading.Lock())
        duoc = k.acquire(timeout=cho) if cho else k.acquire(blocking=False)
        if not duoc:
            raise LoiApi(423, DANG_KHOA, cau)
        try:
            yield
        finally:
            k.release()
