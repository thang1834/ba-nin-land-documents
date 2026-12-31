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

from trung_tam.loi import overloaded

LOG = logging.getLogger(__name__)
POOL_TIMEOUT_SECONDS = 10            # chờ kết nối của bể tối đa bấy nhiêu giây (SQLAlchemy mặc định 30) rồi 503 `qua_tai` (loi.py)
WARN_INTERVAL_SECONDS = 5               # cổng đầy: tối đa một dòng cảnh báo mỗi bấy nhiêu giây (quá tải thì hàng trăm yêu cầu bị từ chối liền nhau)


def create_db_engine(url):
    # pool_pre_ping: máy chủ chạy lâu, PostgreSQL khởi động lại / mạng chập thì kết nối cũ trong pool bị bỏ thay vì lỗi yêu cầu đầu
    return create_engine(url, pool_pre_ping=True, pool_size=5, max_overflow=5, pool_timeout=POOL_TIMEOUT_SECONDS)


def create_factory(engine):
    return sessionmaker(bind=engine, expire_on_commit=False)


def escape_like(text):
    """Thoát ký tự đại diện của LIKE / ILIKE (dấu chéo ngược, `%`, `_`) trong chữ người dùng gõ, dùng kèm escape là dấu chéo ngược
    (#1031): tìm `tu=%` chỉ khớp ô có dấu % thật, không liệt kê cả địa bàn. Bản Rust: csdl::thoat_like."""
    return text.replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_')


class Gate:
    """Tối đa `so_cho` yêu cầu giữ phiên CSDL cùng lúc; yêu cầu tới sau xếp hàng (vào trước ra trước) tối đa `cho_giay` giây rồi nhận 503.
    Không có cổng thì quá 40 yêu cầu cùng lúc là kẹt: yêu cầu đang giữ kết nối chờ một luồng của nhóm luồng chung, mà mọi luồng đang ngồi
    chờ kết nối — đứng tới hết hạn của bể rồi 500. Người chờ nằm trên vòng sự kiện: không chiếm luồng, không chiếm kết nối. Trả chỗ từ
    luồng nào cũng được (nha() chạy trong nhóm luồng); người chờ ở vòng sự kiện nào được gọi dậy trên vòng đó."""

    def __init__(self, slot_count, wait_seconds):
        self.slot_count, self.wait_seconds = slot_count, wait_seconds
        self._lock, self._active, self._queue = threading.Lock(), 0, deque()
        self._rejected_since_warn, self._last_warn_at = 0, float('-inf')
        self.total_rejected = 0                           # từ lúc khởi động — số đo (routers/so_do.py)

    async def enter(self, route='?'):
        """Lấy một chỗ → hàm trả chỗ (gọi lại lần nữa không làm gì). Hết `cho_giay` giây chưa tới lượt → ApiError 503 `qua_tai` (`route` chỉ
        để ghi nhật ký)."""
        with self._lock:
            waiter = None
            if self._active < self.slot_count:
                self._active += 1
            else:
                waiter = SimpleNamespace(loop=asyncio.get_running_loop(), event=asyncio.Event(), granted=False)
                self._queue.append(waiter)
        if waiter is not None:
            try:
                await asyncio.wait_for(waiter.event.wait(), self.wait_seconds)
            except BaseException as e:
                with self._lock:
                    granted = waiter.granted
                    if not granted:
                        self._queue.remove(waiter)
                if not isinstance(e, TimeoutError):         # yêu cầu bị hủy lúc đang chờ: chỗ vừa được trao thì trả lại
                    if granted:
                        self._release()
                    raise
                if not granted:
                    self._warn(route)
                    raise overloaded() from None
        release_box = [self._release]
        return lambda: release_box.pop()() if release_box else None

    def _warn(self, route):
        with self._lock:
            self._rejected_since_warn += 1
            self.total_rejected += 1
            now = time.monotonic()
            if now - self._last_warn_at < WARN_INTERVAL_SECONDS:
                return
            rejected, self._rejected_since_warn, self._last_warn_at = self._rejected_since_warn, 0, now
            active, waiting = self._active, len(self._queue)
        LOG.warning('cổng phiên CSDL đầy · %s chờ quá %g giây → 503 · đang giữ %d / %d chỗ, đang chờ %d · %d lượt bị từ chối từ dòng trước',
                    route, self.wait_seconds, active, self.slot_count, waiting, rejected)

    def status(self):
        """{so_cho, dang_giu, dang_cho, tu_choi} — số đo (routers/so_do.py); tu_choi: số 503 từ lúc khởi động."""
        with self._lock:
            return {'so_cho': self.slot_count, 'dang_giu': self._active, 'dang_cho': len(self._queue), 'tu_choi': self.total_rejected}

    def _release(self):
        with self._lock:
            while self._queue:
                waiter = self._queue.popleft()
                try:
                    waiter.loop.call_soon_threadsafe(waiter.event.set)
                except RuntimeError:                        # vòng sự kiện của người chờ đã đóng
                    continue
                waiter.granted = True                             # trao thẳng chỗ cho người chờ lâu nhất
                return
            self._active -= 1


async def hold_slot(request: Request):
    """Dependency của phien_csdl: một chỗ của cổng, giữ tới khi phiên của yêu cầu đóng (hoặc tới nha() / tra_cho())."""
    release_value = await request.app.state.gate.enter(f'{request.method} {getattr(request.scope.get("route"), "path", "?")}')
    try:
        yield release_value
    finally:
        release_value()


def db_session(request: Request, release=Depends(hold_slot, scope='function')):
    """Dependency: phiên của yêu cầu, commit khi tuyến trả về bình thường."""
    session = request.app.state.session_factory()
    session.info['tra_cho'] = release
    try:
        yield session
        session.commit()
    except BaseException:
        session.rollback()
        raise
    finally:
        session.close()


SESSION = Depends(db_session, scope='function')


def release(session):
    """Trả kết nối về bể giữa yêu cầu — trước khi chờ lâu (thân yêu cầu, long-poll). Phiên dùng tiếp được: câu sau mở giao dịch mới, ngữ
    cảnh lịch sử (lich_su) được đặt lại; bản ghi đã đọc tách khỏi phiên — cần sửa thì đọc lại. Gọi trong nhóm luồng: câu SQL sau đó phải
    xin kết nối từ bể, chạy trên vòng sự kiện thì bể cạn là đứng cả máy chủ. Chỗ của cổng (Cong) cũng trả luôn: lượt chờ lâu không chiếm
    chỗ của yêu cầu khác."""
    session.commit()
    session.close()
    return_slot(session)


def return_slot(session):
    """Trả chỗ của cổng (Cong) giữa yêu cầu — gọi ngay sau khi phiên đã nhả kết nối (rollback / commit) mà yêu cầu còn làm việc dài ngoài
    CSDL (chạy script, chờ lâu). Câu SQL sau đó của phiên mượn kết nối ngoài cổng; phiên không của yêu cầu (việc nền, test) thì không làm gì."""
    session.info.pop('tra_cho', lambda: None)()
