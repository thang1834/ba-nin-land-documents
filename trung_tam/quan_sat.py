"""Quan sát tối thiểu của máy chủ trung tâm (28/11/2026 — docs/ke-hoach-cai-thien.md PC-1, docs/may-chu-trung-tam.md mục 11a):

- Mã yêu cầu: mỗi yêu cầu HTTP một mã, trả lại ở header X-Request-Id. Yêu cầu đã mang header hợp lệ (MA_HOP_LE — cửa Rust đứng trước
  tự đặt rồi mới chuyển sang đây) thì dùng đúng mã đó, không thì sinh mới (16 chữ số hex). Mã đi kèm các dòng nhật ký của yêu cầu: lỗi
  500 (loi.py), yêu cầu chậm, truy vấn chậm — quản trị lấy mã ở header (công cụ của trình duyệt) rồi tìm trong `journalctl -u banin-api`.
- Yêu cầu chậm: từ lúc nhận tới lúc gửi dòng đầu trả lời quá TRUNG_TAM_CHAM_MS mili-giây → một dòng WARNING: thời gian, phương thức,
  MẪU tuyến (`/api/v1/dia-ban/{id_}/viec` — không id, không vé, không truy vấn), mã trả lời, mã yêu cầu.
- Truy vấn chậm: một câu SQL chạy quá ngưỡng đó → một dòng WARNING: thời gian, mã yêu cầu (`-` khi là luồng nền), câu SQL rút gọn — các
  chuỗi trong câu thay bằng '?', không bao giờ in tham số.
- Nhật ký truy cập của uvicorn (`uvicorn.access`, máy thật chạy mức info): AnTruyVanTrongNhatKy cắt chuỗi truy vấn `?…` của đường dẫn —
  `?q=<tên chủ>`, `?tim=`, `?token=` không nằm trong journald.
Không ghi thân yêu cầu, truy vấn của đường dẫn, header nào khác."""

import contextvars
import logging
import re
import secrets
import time
import weakref

from sqlalchemy import event
from starlette.datastructures import Headers

nhat_ky = logging.getLogger('trung_tam')

HEADER = 'X-Request-Id'
_TEN = HEADER.lower().encode()
KHOA = 'banin.ma_yeu_cau'                   # khóa của scope ASGI (loi.py đọc lại ở lỗi 500 — lớp bắt lỗi nằm ngoài mọi middleware)
MA_HOP_LE = re.compile(r'[A-Za-z0-9._-]{1,64}')   # = rust/crates/may_chu/src/ma_yeu_cau.rs, tests/may_chu_trung_tam/so_cua.py
DAI_CAU = 200
_CHUOI_SQL = re.compile(r"'(?:[^']|'')*'")

# Mã của yêu cầu đang chạy, cho dòng truy vấn chậm. uvicorn chạy mỗi yêu cầu trong một task riêng và nhóm luồng (tuyến sync) chạy trong
# bản sao ngữ cảnh của task đó: không cần đặt lại sau yêu cầu; luồng nền dựng lúc khởi động không có mã.
MA = contextvars.ContextVar('ma_yeu_cau', default='')


def nhan_ma(gia_tri):
    """Header X-Request-Id gửi lên → mã của yêu cầu: hợp lệ thì giữ, không có / lạ thì sinh mới."""
    return gia_tri if gia_tri and MA_HOP_LE.fullmatch(gia_tri) else secrets.token_hex(8)


def _tuyen(scope):
    return getattr(scope.get('route'), 'path', None) or '?'


class GanMaYeuCau:
    """Middleware ASGI ngoài cùng (ung_dung.py): gắn mã yêu cầu, ghi yêu cầu chậm. ASGI thuần — luồng sự kiện vẫn đẩy từng khối."""

    def __init__(self, app, cham_ms=0):
        self.app, self.cham_ms = app, cham_ms

    async def __call__(self, scope, receive, send):
        if scope['type'] != 'http':
            return await self.app(scope, receive, send)
        ma = nhan_ma(Headers(scope=scope).get(HEADER))
        scope[KHOA] = ma
        MA.set(ma)
        bat_dau = time.perf_counter()

        async def gui(tin):
            if tin['type'] == 'http.response.start':
                tin['headers'] = [*(h for h in tin.get('headers') or () if h[0].lower() != _TEN), (_TEN, ma.encode())]
                ms = (time.perf_counter() - bat_dau) * 1000
                if 0 < self.cham_ms <= ms:
                    nhat_ky.warning('yêu cầu chậm %d ms · %s %s → %d · mã %s', ms, scope['method'], _tuyen(scope), tin['status'], ma)
            await send(tin)

        await self.app(scope, receive, gui)


class AnTruyVanTrongNhatKy(logging.Filter):
    """Bộ lọc cho logger `uvicorn.access` (__main__.py): đối thứ 3 của dòng truy cập là đường dẫn kèm chuỗi truy vấn — bỏ phần từ '?'.
    Giữ đủ 5 đối (AccessFormatter của uvicorn tách đúng 5): phương thức, đường dẫn, mã trả lời vẫn như cũ."""

    def filter(self, record):
        a = record.args
        if isinstance(a, tuple) and len(a) >= 3 and isinstance(a[2], str) and '?' in a[2]:
            record.args = (*a[:2], a[2].split('?', 1)[0], *a[3:])
        return True


def rut_gon(cau):
    """Câu SQL cho nhật ký: chuỗi trong câu thành '?', gộp khoảng trắng, tối đa DAI_CAU ký tự."""
    cau = ' '.join(_CHUOI_SQL.sub("'?'", cau).split())
    return cau if len(cau) <= DAI_CAU else cau[:DAI_CAU] + '…'


_NGUONG = weakref.WeakKeyDictionary()       # engine → ngưỡng ms (một engine dùng chung cho nhiều app khi test)


def _truoc(conn, _cursor, _cau, _tham_so, _ngu_canh, _nhieu):
    conn.info['banin.bat_dau'] = time.perf_counter()


def _sau(conn, _cursor, cau, _tham_so, _ngu_canh, _nhieu):
    bat_dau = conn.info.pop('banin.bat_dau', None)
    if bat_dau is None:
        return
    ms = (time.perf_counter() - bat_dau) * 1000
    nguong = _NGUONG.get(conn.engine, 0)
    if 0 < nguong <= ms:
        nhat_ky.warning('truy vấn chậm %d ms · mã %s · %s', ms, MA.get() or '-', rut_gon(cau))


def gan_truy_van_cham(engine, cham_ms):
    """Ghi câu SQL chạy quá cham_ms mili-giây (≤ 0: không ghi). Gọi lại với cùng engine chỉ đổi ngưỡng."""
    if engine not in _NGUONG:
        event.listen(engine, 'before_cursor_execute', _truoc)
        event.listen(engine, 'after_cursor_execute', _sau)
    _NGUONG[engine] = cham_ms
