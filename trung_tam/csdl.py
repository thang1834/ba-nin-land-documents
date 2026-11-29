"""Kết nối CSDL: một engine cho cả tiến trình, mỗi yêu cầu một phiên (Session) — xong không lỗi thì commit, lỗi thì rollback.

Tuyến lấy phiên bằng `phien: Session = PHIEN`; mọi thay đổi của một yêu cầu (bản ghi, nhật ký, sự kiện) nằm trong một giao dịch.
PHIEN dùng scope='function': commit chạy XONG trước khi gửi phản hồi — commit hỏng (vi phạm ràng buộc, mất kết nối) thì người gọi
nhận lỗi, không nhận 200 cho thứ chưa ghi. Test thay phiên bằng phiên gắn vào giao dịch ngoài để rollback sau mỗi test
(tests/may_chu_trung_tam/conftest.py).

Cổng (Cong, 28/11/2026): số yêu cầu giữ phiên cùng lúc có trần, thấp hơn số kết nối của bể — yêu cầu tới sau xếp hàng trên vòng sự kiện
rồi mới mượn luồng; chờ quá hạn thì 503 `qua_tai` kèm Retry-After (docs/may-chu-trung-tam.md mục 11)."""

import asyncio
import logging
import threading
import time
from collections import deque
from types import SimpleNamespace

from fastapi import Depends
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from starlette.requests import Request

from trung_tam.loi import qua_tai

LOG = logging.getLogger(__name__)
HAN_CHO_BE_GIAY = 10            # chờ kết nối của bể tối đa bấy nhiêu giây (SQLAlchemy mặc định 30) rồi 503 `qua_tai` (loi.py)
BAO_CACH_GIAY = 5               # cổng đầy: tối đa một dòng cảnh báo mỗi bấy nhiêu giây (quá tải thì hàng trăm yêu cầu bị từ chối liền nhau)


def tao_engine(url):
    # pool_pre_ping: máy chủ chạy lâu, PostgreSQL khởi động lại / mạng chập thì kết nối cũ trong pool bị bỏ thay vì lỗi yêu cầu đầu
    return create_engine(url, pool_pre_ping=True, pool_size=5, max_overflow=5, pool_timeout=HAN_CHO_BE_GIAY)


def tao_nha_may(engine):
    return sessionmaker(bind=engine, expire_on_commit=False)


class Cong:
    """Tối đa `so_cho` yêu cầu giữ phiên CSDL cùng lúc; yêu cầu tới sau xếp hàng (vào trước ra trước) tối đa `cho_giay` giây rồi nhận 503.
    Không có cổng thì quá 40 yêu cầu cùng lúc là kẹt: yêu cầu đang giữ kết nối chờ một luồng của nhóm luồng chung, mà mọi luồng đang ngồi
    chờ kết nối — đứng tới hết hạn của bể rồi 500. Người chờ nằm trên vòng sự kiện: không chiếm luồng, không chiếm kết nối. Trả chỗ từ
    luồng nào cũng được (nha() chạy trong nhóm luồng); người chờ ở vòng sự kiện nào được gọi dậy trên vòng đó."""

    def __init__(self, so_cho, cho_giay):
        self.so_cho, self.cho_giay = so_cho, cho_giay
        self._khoa, self._dang, self._hang = threading.Lock(), 0, deque()
        self._tu_choi, self._bao_luc = 0, float('-inf')
        self.tong_tu_choi = 0                           # từ lúc khởi động — số đo (routers/so_do.py)

    async def vao(self, tuyen='?'):
        """Lấy một chỗ → hàm trả chỗ (gọi lại lần nữa không làm gì). Hết `cho_giay` giây chưa tới lượt → LoiApi 503 `qua_tai` (`tuyen` chỉ
        để ghi nhật ký)."""
        with self._khoa:
            cho = None
            if self._dang < self.so_cho:
                self._dang += 1
            else:
                cho = SimpleNamespace(vong=asyncio.get_running_loop(), co=asyncio.Event(), duoc=False)
                self._hang.append(cho)
        if cho is not None:
            try:
                await asyncio.wait_for(cho.co.wait(), self.cho_giay)
            except BaseException as e:
                with self._khoa:
                    duoc = cho.duoc
                    if not duoc:
                        self._hang.remove(cho)
                if not isinstance(e, TimeoutError):         # yêu cầu bị hủy lúc đang chờ: chỗ vừa được trao thì trả lại
                    if duoc:
                        self._ra()
                    raise
                if not duoc:
                    self._bao(tuyen)
                    raise qua_tai() from None
        con = [self._ra]
        return lambda: con.pop()() if con else None

    def _bao(self, tuyen):
        with self._khoa:
            self._tu_choi += 1
            self.tong_tu_choi += 1
            luc = time.monotonic()
            if luc - self._bao_luc < BAO_CACH_GIAY:
                return
            so, self._tu_choi, self._bao_luc = self._tu_choi, 0, luc
            dang, cho = self._dang, len(self._hang)
        LOG.warning('cổng phiên CSDL đầy · %s chờ quá %g giây → 503 · đang giữ %d / %d chỗ, đang chờ %d · %d lượt bị từ chối từ dòng trước',
                    tuyen, self.cho_giay, dang, self.so_cho, cho, so)

    def trang_thai(self):
        """{so_cho, dang_giu, dang_cho, tu_choi} — số đo (routers/so_do.py); tu_choi: số 503 từ lúc khởi động."""
        with self._khoa:
            return {'so_cho': self.so_cho, 'dang_giu': self._dang, 'dang_cho': len(self._hang), 'tu_choi': self.tong_tu_choi}

    def _ra(self):
        with self._khoa:
            while self._hang:
                cho = self._hang.popleft()
                try:
                    cho.vong.call_soon_threadsafe(cho.co.set)
                except RuntimeError:                        # vòng sự kiện của người chờ đã đóng
                    continue
                cho.duoc = True                             # trao thẳng chỗ cho người chờ lâu nhất
                return
            self._dang -= 1


async def giu_cho(request: Request):
    """Dependency của phien_csdl: một chỗ của cổng, giữ tới khi phiên của yêu cầu đóng (hoặc tới nha() / tra_cho())."""
    tra = await request.app.state.cong.vao(f'{request.method} {getattr(request.scope.get("route"), "path", "?")}')
    try:
        yield tra
    finally:
        tra()


def phien_csdl(request: Request, tra=Depends(giu_cho, scope='function')):
    """Dependency: phiên của yêu cầu, commit khi tuyến trả về bình thường."""
    phien = request.app.state.nha_may_phien()
    phien.info['tra_cho'] = tra
    try:
        yield phien
        phien.commit()
    except BaseException:
        phien.rollback()
        raise
    finally:
        phien.close()


PHIEN = Depends(phien_csdl, scope='function')


def nha(phien):
    """Trả kết nối về bể giữa yêu cầu — trước khi chờ lâu (thân yêu cầu, long-poll). Phiên dùng tiếp được: câu sau mở giao dịch mới, ngữ
    cảnh lịch sử (lich_su) được đặt lại; bản ghi đã đọc tách khỏi phiên — cần sửa thì đọc lại. Gọi trong nhóm luồng: câu SQL sau đó phải
    xin kết nối từ bể, chạy trên vòng sự kiện thì bể cạn là đứng cả máy chủ. Chỗ của cổng (Cong) cũng trả luôn: lượt chờ lâu không chiếm
    chỗ của yêu cầu khác."""
    phien.commit()
    phien.close()
    tra_cho(phien)


def tra_cho(phien):
    """Trả chỗ của cổng (Cong) giữa yêu cầu — gọi ngay sau khi phiên đã nhả kết nối (rollback / commit) mà yêu cầu còn làm việc dài ngoài
    CSDL (chạy script, chờ lâu). Câu SQL sau đó của phiên mượn kết nối ngoài cổng; phiên không của yêu cầu (việc nền, test) thì không làm gì."""
    phien.info.pop('tra_cho', lambda: None)()


def cau_hinh_alembic(ket_noi=None):
    """Config Alembic của trung_tam/alembic.ini; ket_noi: chạy migration trên kết nối sẵn có (test, lệnh quản trị) thay vì tự mở."""
    from pathlib import Path

    from alembic.config import Config
    cfg = Config(str(Path(__file__).resolve().parent / 'alembic.ini'))
    if ket_noi is not None:
        cfg.attributes['connection'] = ket_noi
    return cfg
