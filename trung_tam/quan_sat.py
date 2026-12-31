"""Quan sát tối thiểu của máy chủ trung tâm (28/11/2026 — docs/ke-hoach-cai-thien.md PC-1, docs/may-chu-trung-tam.md mục 11a):

- Mã yêu cầu: mỗi yêu cầu HTTP một mã, trả lại ở header X-Request-Id. Yêu cầu đã mang header hợp lệ (VALID_REQUEST_ID — cửa Rust đứng trước
  tự đặt rồi mới chuyển sang đây) thì dùng đúng mã đó, không thì sinh mới (16 chữ số hex). Mã đi kèm các dòng nhật ký của yêu cầu: lỗi
  500 (loi.py), yêu cầu chậm, truy vấn chậm — quản trị lấy mã ở header (công cụ của trình duyệt) rồi tìm trong `journalctl -u banin-api`.
- Yêu cầu chậm: từ lúc nhận tới lúc gửi dòng đầu trả lời quá TRUNG_TAM_CHAM_MS mili-giây → một dòng WARNING: thời gian, phương thức,
  MẪU tuyến (`/api/v1/dia-ban/{id_}/viec` — không id, không vé, không truy vấn), mã trả lời, mã yêu cầu.
- Truy vấn chậm: một câu SQL chạy quá ngưỡng đó → một dòng WARNING: thời gian, mã yêu cầu (`-` khi là luồng nền), câu SQL rút gọn — các
  chuỗi trong câu thay bằng '?', số trần từ 5 chữ số thay bằng ? (_SQL_LITERAL), không bao giờ in tham số.
- Nhật ký truy cập của uvicorn (`uvicorn.access`, máy thật chạy mức info): AnTruyVanTrongNhatKy cắt chuỗi truy vấn `?…` của đường dẫn —
  `?q=<tên chủ>`, `?tim=`, `?token=` không nằm trong journald.
- Số đo (29/11/2026, SoDo): đếm trong bộ nhớ của tiến trình, từ lúc khởi động — mỗi MẪU tuyến số yêu cầu, lỗi 5xx, số chậm, độ trễ trung
  bình / lớn nhất. Quản trị viên đọc ở GET /api/v1/quan-tri/so-do (routers/so_do.py). TRUNG_TAM_SO_DO_TEP đặt (mặc định không): sau
  một yêu cầu, tối đa SNAPSHOT_INTERVAL_SECONDS giây một lần, ghi ảnh số đo ra tệp đó (_write_snapshot) — `banin-van-hanh kiem-tra` (root) đọc để báo khi
  vượt ngưỡng và gửi bảng 10 tuyến chậm nhất mỗi tuần (trung_tam/trien_khai/van_hanh.py so_do_kiem).
Không ghi thân yêu cầu, truy vấn của đường dẫn, header nào khác."""

import contextvars
import json
import logging
import os
import re
import secrets
import threading
import time
import weakref

from sqlalchemy import event
from starlette.datastructures import Headers

logger = logging.getLogger('trung_tam')

HEADER = 'X-Request-Id'
_HEADER_NAME = HEADER.lower().encode()
# Header nội bộ: mẫu tuyến của yêu cầu (`<phương thức> <mẫu tuyến>`) để cửa Rust đếm số đo của tuyến chuyển tiếp (PC-1: số đo xuống
# PostgreSQL — rust/crates/may_chu/src/so_do.rs); cửa đọc rồi bỏ trước khi trả cho người gọi.
_ROUTE_HEADER_NAME = b'x-banin-tuyen'
SCOPE_KEY = 'banin.ma_yeu_cau'                   # khóa của scope ASGI (loi.py đọc lại ở lỗi 500 — lớp bắt lỗi nằm ngoài mọi middleware)
VALID_REQUEST_ID = re.compile(r'[A-Za-z0-9._-]{1,64}')   # = rust/crates/may_chu/src/ma_yeu_cau.rs, tests/may_chu_trung_tam/so_cua.py
MAX_SQL_LENGTH = 200
KNOWN_METHODS = frozenset({'GET', 'HEAD', 'POST', 'PUT', 'PATCH', 'DELETE', 'OPTIONS'})
# Hằng trong câu SQL cho nhật ký / số đo — một lượt quét, bên trái trước: chuỗi $$…$$ / $tag$…$tag$, chuỗi E'…' (thoát \x và ''), chuỗi
# '…' → '?'; số trần từ 5 chữ số (CCCD 12 số, mã GCN số ghép thẳng vào câu) → ?. Số nhỏ (LIMIT 50, id vài chữ số) và $1 giữ nguyên.
_SQL_LITERAL = re.compile(r"\$(?P<tag>(?:[A-Za-z_]\w*)?)\$.*?\$(?P=tag)\$|\b[Ee]'(?:[^'\\]|\\.|'')*'|'(?:[^']|'')*'|(?P<number>\b\d{5,}\b)", re.S)

# Mã của yêu cầu đang chạy, cho dòng truy vấn chậm. uvicorn chạy mỗi yêu cầu trong một task riêng và nhóm luồng (tuyến sync) chạy trong
# bản sao ngữ cảnh của task đó: không cần đặt lại sau yêu cầu; luồng nền dựng lúc khởi động không có mã.
REQUEST_ID = contextvars.ContextVar('ma_yeu_cau', default='')
SNAPSHOT_ENV_VAR = 'TRUNG_TAM_SO_DO_TEP'
SNAPSHOT_INTERVAL_SECONDS = 60


def _accept_request_id(value):
    """Header X-Request-Id gửi lên → mã của yêu cầu: hợp lệ thì giữ, không có / lạ thì sinh mới."""
    return value if value and VALID_REQUEST_ID.fullmatch(value) else secrets.token_hex(8)


def _route_pattern(scope):
    return getattr(scope.get('route'), 'path', None) or '?'


class Metrics:
    """Số đo của tiến trình API từ lúc khởi động: mỗi '<phương thức> <mẫu tuyến>' một dòng [số yêu cầu, số 5xx, số chậm, tổng ms, lớn
    nhất ms]. Mẫu tuyến (không id, không truy vấn) nên số dòng có trần = số tuyến; yêu cầu không khớp tuyến nào gom vào mẫu '?'."""

    def __init__(self, snapshot_path=None, rejected_count=None):
        """snapshot_path: đường dẫn ảnh số đo cho kiem-tra (_write_snapshot) — None thì không ghi; rejected_count() → số yêu cầu cổng phiên CSDL đã từ chối."""
        self.started_at = time.time()
        self._lock, self._routes = threading.Lock(), {}
        self.snapshot_path, self._rejected_count, self._last_written = snapshot_path, rejected_count, None

    def record(self, route, status_code, elapsed_ms, slow):
        with self._lock:
            row = self._routes.setdefault(route, [0, 0, 0, 0.0, 0.0])
            row[0] += 1
            row[1] += status_code >= 500
            row[2] += slow
            row[3] += elapsed_ms
            row[4] = max(row[4], elapsed_ms)
            now = time.monotonic()
            due = self.snapshot_path and (self._last_written is None or now - self._last_written >= SNAPSHOT_INTERVAL_SECONDS)
            if due:
                self._last_written = now
                routes_snapshot = {route: [x[0], x[1], x[2], float(x[3]), float(x[4])] for route, x in self._routes.items()}
        if due:
            self._write_snapshot(routes_snapshot)

    def _write_snapshot(self, routes_snapshot):
        """Ảnh số đo ra self.snapshot_path (ghi tệp tạm rồi thay — người đọc không thấy tệp dở): {pid, tu_luc, luc, tu_choi, tuyen: {mẫu tuyến: [số,
        5xx, chậm, tổng ms, lớn nhất ms]}} — số cộng dồn từ lúc tiến trình khởi động (pid + tu_luc nhận ra tiến trình). Hỏng (thư mục không
        ghi được…) chỉ ghi nhật ký: số đo không được làm hỏng yêu cầu."""
        payload = {'pid': os.getpid(), 'tu_luc': self.started_at, 'luc': time.time(), 'tu_choi': int(self._rejected_count()) if self._rejected_count else 0,
             'tuyen': routes_snapshot}
        tmp_path = f'{self.snapshot_path}.tmp'
        try:
            with open(tmp_path, 'w', encoding='utf-8') as f:
                json.dump(payload, f, ensure_ascii=False)
            os.replace(tmp_path, self.snapshot_path)
        except OSError as error:
            logger.warning('không ghi được ảnh số đo %s: %s', self.snapshot_path, type(error).__name__)

    def snapshot(self):
        """[{tuyen, so, loi_5xx, cham, tb_ms, lon_nhat_ms}] — tuyến tốn nhiều thời gian nhất (tổng ms) trước."""
        with self._lock:
            rows = sorted(self._routes.items(), key=lambda item: -item[1][3])
            return [{'tuyen': route, 'so': row[0], 'loi_5xx': row[1], 'cham': row[2], 'tb_ms': round(row[3] / row[0], 1), 'lon_nhat_ms': round(row[4], 1)}
                    for route, row in rows]


class AssignRequestId:
    """Middleware ASGI ngoài cùng (ung_dung.py): gắn mã yêu cầu, ghi yêu cầu chậm, đếm số đo (SoDo). ASGI thuần — luồng sự kiện vẫn đẩy
    từng khối."""

    def __init__(self, app, slow_ms=0, metrics=None):
        self.app, self.slow_ms, self.metrics = app, slow_ms, metrics if metrics is not None else Metrics()

    async def __call__(self, scope, receive, send):
        if scope['type'] != 'http':
            return await self.app(scope, receive, send)
        request_id = _accept_request_id(Headers(scope=scope).get(HEADER))
        scope[SCOPE_KEY] = request_id
        REQUEST_ID.set(request_id)
        started = time.perf_counter()
        responded = []

        def record(status_code):
            ms = (time.perf_counter() - started) * 1000
            slow = 0 < self.slow_ms <= ms
            method = scope['method'] if scope['method'] in KNOWN_METHODS else 'KHAC'     # phương thức lạ của máy quét không làm phình SoDo (nhãn phải ASCII: header x-banin-tuyen không nhận ký tự có dấu)
            self.metrics.record(f'{method} {_route_pattern(scope)}', status_code, ms, slow)
            responded.append(status_code)
            return ms, slow

        async def send_wrapper(message):
            if message['type'] == 'http.response.start':
                message['headers'] = [*(h for h in message.get('headers') or () if h[0].lower() not in (_HEADER_NAME, _ROUTE_HEADER_NAME)),
                                  (_HEADER_NAME, request_id.encode()), (_ROUTE_HEADER_NAME, f"{scope['method'] if scope['method'] in KNOWN_METHODS else 'KHAC'} {_route_pattern(scope)}".encode())]
                ms, slow = record(message['status'])
                if slow:
                    logger.warning('yêu cầu chậm %d ms · %s %s → %d · mã %s', ms, scope['method'], _route_pattern(scope), message['status'], request_id)
            await send(message)

        try:
            await self.app(scope, receive, send_wrapper)
        except Exception:
            if not responded:          # lỗi chưa bắt: lớp bắt lỗi của Starlette (ngoài mọi middleware) trả 500 — vẫn đếm
                record(500)
            raise


class HideQueryInLog(logging.Filter):
    """Bộ lọc cho logger `uvicorn.access` (__main__.py): đối thứ 3 của dòng truy cập là đường dẫn kèm chuỗi truy vấn — bỏ phần từ '?'.
    Giữ đủ 5 đối (AccessFormatter của uvicorn tách đúng 5): phương thức, đường dẫn, mã trả lời vẫn như cũ."""

    def filter(self, record):
        args = record.args
        if isinstance(args, tuple) and len(args) >= 3 and isinstance(args[2], str) and '?' in args[2]:
            record.args = (*args[:2], args[2].split('?', 1)[0], *args[3:])
        return True


def shorten(statement):
    """Câu SQL cho nhật ký: chuỗi trong câu thành '?', số trần từ 5 chữ số thành ? (_SQL_LITERAL), gộp khoảng trắng, tối đa MAX_SQL_LENGTH ký tự."""
    statement = ' '.join(_SQL_LITERAL.sub(lambda match: '?' if match['number'] else "'?'", statement).split())
    return statement if len(statement) <= MAX_SQL_LENGTH else statement[:MAX_SQL_LENGTH] + '…'


_THRESHOLDS = weakref.WeakKeyDictionary()       # engine → ngưỡng ms (một engine dùng chung cho nhiều app khi test)


def _before_execute(connection, _cursor, _statement, _parameters, _context, _executemany):
    connection.info['banin.bat_dau'] = time.perf_counter()


def _after_execute(connection, _cursor, statement, _parameters, _context, _executemany):
    started = connection.info.pop('banin.bat_dau', None)
    if started is None:
        return
    ms = (time.perf_counter() - started) * 1000
    threshold = _THRESHOLDS.get(connection.engine, 0)
    if 0 < threshold <= ms:
        logger.warning('truy vấn chậm %d ms · mã %s · %s', ms, REQUEST_ID.get() or '-', shorten(statement))


def attach_slow_query(engine, slow_ms):
    """Ghi câu SQL chạy quá slow_ms mili-giây (≤ 0: không ghi). Gọi lại với cùng engine chỉ đổi ngưỡng."""
    if engine not in _THRESHOLDS:
        event.listen(engine, 'before_cursor_execute', _before_execute)
        event.listen(engine, 'after_cursor_execute', _after_execute)
    _THRESHOLDS[engine] = slow_ms

