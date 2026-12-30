"""Sự kiện thay đổi cho app (Server-Sent Events).

GET /api/v1/su-kien?tu=<id>[&mot_lan=1]
    Luồng `text/event-stream`: mỗi sự kiện `id: <id>` / `event: <them|sua|xoa>` / `data: {"doi_tuong", "doi_tuong_id", "dia_ban_id",
    "du_lieu"}`. `tu` (hoặc header Last-Event-ID) = id cuối app đã nhận — kết nối lại không mất sự kiện; không gửi thì bắt đầu từ sự kiện
    mới nhất. 15 giây không gửi gì thì gửi dòng `: ping` giữ kết nối. Thiết bị bị thu hồi / phiên hết hạn / người bị khóa → gửi
    `event: het_phien` rồi đóng; quyền địa bàn đọc lại ở mỗi lần đọc sự kiện. `mot_lan=1`: gửi phần còn thiếu rồi đóng (app bắt kịp sau
    khi mất mạng, test).

Luồng đang mở không giữ kết nối CSDL, không hỏi CSDL riêng: MỘT luồng canh của tiến trình (Chuong) mỗi giây hỏi id sự kiện mới nhất và
những phiên đăng nhập nào còn dùng được, có gì mới mới đánh thức các luồng; luồng được đánh thức tự đọc phần của mình (_read_once — con trỏ
id, thứ tự commit và quyền như cũ). Mọi lần chạm CSDL của tuyến này (mở, đọc) là một hàm trọn vẹn — mượn kết nối, đọc, trả — chạy ở nhóm
SO_LUONG luồng riêng: bao nhiêu app mở cùng lúc cũng chỉ dùng chừng đó kết nối và không chiếm nhóm luồng chung. Trước 23/11/2026 lúc mở đi
qua phiên CSDL của yêu cầu, kết nối bị giữ qua nhiều lượt của nhóm luồng chung: 200 app mở cùng lúc (máy chủ vừa khởi động lại) thì mọi
luồng ngồi chờ kết nối, kết nối nằm ở yêu cầu đang chờ luồng — cả máy chủ đứng tới hết hạn 30 giây."""

import asyncio
import json
import logging
import threading
import time
from concurrent.futures import ThreadPoolExecutor

from fastapi import APIRouter, Request
from starlette.responses import StreamingResponse

from trung_tam import dong_bo, xac_thuc

LOG = logging.getLogger(__name__)
router = APIRouter(prefix='/api/v1')
MAX_EVENTS_PER_READ = 200                 # tối đa bao nhiêu sự kiện mỗi lần đọc
POLL_INTERVAL_SECONDS = 1.0
PING_INTERVAL_SECONDS = 15.0
POOL_WORKERS = 3
_POOL = ThreadPoolExecutor(POOL_WORKERS, thread_name_prefix='su_kien')


def _frame(event):
    payload = {'doi_tuong': event.doi_tuong, 'doi_tuong_id': event.doi_tuong_id, 'dia_ban_id': event.dia_ban_id, 'du_lieu': event.du_lieu}
    return f'id: {event.id}\nevent: {event.loai}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n'


async def _in_pool(func, *args):
    return await asyncio.get_running_loop().run_in_executor(_POOL, func, *args)


def _read_once(session_factory, token, cursor):
    """Một lần đọc (đồng bộ, chạy trong nhóm luồng): None khi phiên hết hiệu lực / người bị khóa, không thì các sự kiện mới."""
    with session_factory() as session:
        row = xac_thuc.tim_phien(session, token)
        if row is None or row[2].khoa:
            return None
        return dong_bo.doc_su_kien(session, xac_thuc.NguoiHienTai(row[2], row[1], row[0].id), cursor, MAX_EVENTS_PER_READ)


# ------------------------------------------------------------------------------------------------------------ đánh thức
class _Listener:
    """Một luồng đang mở: `flag` được đặt khi có thể có gì để đọc."""

    def __init__(self, token_hash):
        self.token_hash, self._loop, self.flag = token_hash, asyncio.get_running_loop(), asyncio.Event()

    def wake(self):
        try:
            self._loop.call_soon_threadsafe(self.flag.set)
        except RuntimeError:                    # vòng sự kiện đã đóng (máy chủ đang dừng)
            pass


class Chuong:
    """Luồng canh chung của các luồng sự kiện trong một tiến trình; chỉ chạy khi có luồng đang mở."""

    def __init__(self, session_factory):
        self._session_factory, self._lock, self._listeners, self._thread = session_factory, threading.Lock(), set(), None

    def join(self, token_hash):
        listener = _Listener(token_hash)
        with self._lock:
            self._listeners.add(listener)
            if self._thread is None:
                self._thread = threading.Thread(target=self._run, name='canh_su_kien', daemon=True)
                self._thread.start()
        return listener

    def leave(self, listener):
        with self._lock:
            self._listeners.discard(listener)

    def _poll(self, token_hashes):
        with self._session_factory() as session:
            return dong_bo.id_su_kien_moi_nhat(session), xac_thuc.con_dung_duoc(session, token_hashes)

    def _run(self):
        mark = None                              # None: lượt đầu / vừa không hỏi được → đánh thức tất cả
        while True:
            with self._lock:
                listeners = list(self._listeners)
                if not listeners:
                    self._thread = None
                    return
            try:
                latest, usable = self._poll({n.token_hash for n in listeners})
                before = set(listeners)
                with self._lock:                # luồng vào trong lúc hỏi: lần đọc đầu của nó có thể trước sự kiện câu hỏi vừa thấy
                    listeners = list(self._listeners)
                for n in listeners:
                    if latest != mark or n.token_hash not in usable or n not in before:
                        n.wake()
                mark = latest
            except Exception:                   # CSDL mất kết nối…: lượt sau hỏi lại, luồng canh không chết
                LOG.warning('Luồng canh sự kiện không hỏi được CSDL', exc_info=True)
                mark = None
            time.sleep(POLL_INTERVAL_SECONDS)


async def luong_su_kien(session_factory, bell, token, since, once, ping=PING_INTERVAL_SECONDS):
    """Bộ sinh các khối SSE. Đăng ký với `bell` TRƯỚC lần đọc đầu và xóa cờ TRƯỚC mỗi lần đọc: sự kiện commit sau lần đọc chắc chắn đặt lại
    cờ, không bao giờ ngủ quên."""
    cursor, clock = since, asyncio.get_running_loop().time
    listener = None if once else bell.join(xac_thuc.bam(token))
    try:
        ping_deadline = clock() + ping
        while True:
            if listener is not None:
                listener.flag.clear()
            while True:
                events = await _in_pool(_read_once, session_factory, token, cursor)
                if events is None:
                    yield 'event: het_phien\ndata: {}\n\n'
                    return
                for event in events:
                    yield _frame(event)
                    cursor, ping_deadline = event.id, clock() + ping
                if len(events) < MAX_EVENTS_PER_READ:
                    break
            if listener is None:
                return
            while not listener.flag.is_set():
                try:
                    await asyncio.wait_for(listener.flag.wait(), max(ping_deadline - clock(), 0))
                except TimeoutError:
                    yield ': ping\n\n'
                    ping_deadline = clock() + ping
            if clock() >= ping_deadline:               # cứ bị đánh thức mà không có gì của mình: vẫn giữ kết nối
                yield ': ping\n\n'
                ping_deadline = clock() + ping
    finally:
        if listener is not None:
            bell.leave(listener)


def _open(request, since):
    """Kiểm phiên đăng nhập như mọi tuyến (xac_thuc.nguoi_hien_tai) → con trỏ bắt đầu."""
    with request.app.state.nha_may_phien.begin() as session:
        xac_thuc.nguoi_hien_tai(request, session)
        if since is None and request.headers.get('Last-Event-ID', '').isdigit():
            since = int(request.headers['Last-Event-ID'])
        return dong_bo.id_su_kien_moi_nhat(session) if since is None else since


@router.get('/su-kien')
async def su_kien(request: Request, tu: int | None = None, mot_lan: bool = False):
    state = request.app.state
    since = await _in_pool(_open, request, tu)
    return StreamingResponse(luong_su_kien(state.nha_may_phien, state.chuong_su_kien, xac_thuc.chuoi_phien(request), since, mot_lan),
                             media_type='text/event-stream', headers={'Cache-Control': 'no-store', 'X-Accel-Buffering': 'no'})
