"""Ranh giới của máy chủ giao diện (middleware ASGI thuần — không BaseHTTPMiddleware, xem api/loi.py).

Mối nguy: máy vận hành vừa mở giao diện vừa lướt web; API không đăng nhập mà chạy được script, ghi / xóa dữ liệu cá nhân
(02-ha-tang.md mục 11.3, 00-cong-nghe.md mục 2 "Bảo mật localhost"). Lớp này:
- Host: MỌI yêu cầu (kể cả GET, file tĩnh) phải là 127.0.0.1:<cổng> hoặc localhost:<cổng> — chặn DNS rebinding;
- yêu cầu ghi (POST / PUT / PATCH / DELETE): bắt buộc header `X-GTDD: 1` (trang khác nguồn muốn gửi phải qua preflight CORS, mà máy
  chủ không trả CORS), `Sec-Fetch-Site` (nếu có) phải same-origin, `Origin` (nếu có, kể cả "null") phải thuộc danh sách cho phép;
- GET /api/*: `Sec-Fetch-Site` cross-site / same-site → từ chối (trang lạ nhúng <img src=/api/…>);
- giới hạn cỡ thân: theo Content-Length và đếm khi đọc (thân gửi từng khúc); mặc định GIOI_HAN_MAC_DINH, tuyến tải lên khai riêng;
- phản hồi: /api/* và index.html `no-store`, file /assets/* (tên có băm) cache dài; nosniff, no-referrer, chỉ nhúng khung cùng nguồn.
Không CORS, không /docs. Thêm header `X-GTDD-Ma-Ban` (mã bản giao diện) cho mọi phản hồi /api để SPA nhắc tải lại khi máy chủ lên bản mới.
"""

from starlette.datastructures import Headers, MutableHeaders
from starlette.responses import JSONResponse

from api import loi as L

GHI = frozenset({'POST', 'PUT', 'PATCH', 'DELETE'})
GIOI_HAN_MAC_DINH = 2 * 1024 ** 2          # 2 MB: thân JSON thường; tuyến tải lên khai GIOI_HAN_THAN trong module router


def _tu_choi(cau, status=403, ma=L.RANH_GIOI):
    return JSONResponse({'loi': cau, 'ma': ma}, status_code=status, headers={'Cache-Control': 'no-store'})


class RanhGioi:
    """cong: cổng máy chủ (None = nhận mọi cổng — chỉ dùng khi chưa biết, ví dụ dựng app không qua kịch bản chạy).
    nguon_them: Origin được nhận thêm (máy chủ dev của Vite khi có cờ dev). gioi_han(path) → số byte tối đa của thân.
    ma_ban() → chuỗi mã bản giao diện."""

    def __init__(self, app, cong=None, nguon_them=(), gioi_han=None, ma_ban=None):
        self.app = app
        self.cong = cong
        self.host = {'127.0.0.1', 'localhost'}
        self.nguon = {f'http://{h}:{cong}' for h in self.host} | set(nguon_them) if cong else set(nguon_them)
        self.gioi_han = gioi_han or (lambda path: GIOI_HAN_MAC_DINH)
        self.ma_ban = ma_ban or (lambda: '')

    def _host_dung(self, host):
        if not host:
            return False
        ten, _, cong = host.rpartition(':') if host.count(':') == 1 else (host, '', '')
        ten = ten.lower()
        if ten not in self.host:
            return False
        return self.cong is None or cong == str(self.cong) or (not cong and self.cong == 80)

    def _nguon_dung(self, origin):
        if origin == 'null':
            return False
        if self.cong is None:                        # chưa biết cổng: Origin phải cùng host hợp lệ
            ten = origin.split('://', 1)[-1]
            return self._host_dung(ten)
        return origin in self.nguon

    async def __call__(self, scope, receive, send):
        if scope['type'] != 'http':                  # không có WebSocket (uvicorn ws='none'); lifespan đi thẳng
            if scope['type'] == 'websocket':
                return
            await self.app(scope, receive, send)
            return
        h = Headers(scope=scope)
        path = scope['path']
        api = path.startswith('/api/') or path == '/api'
        if not self._host_dung(h.get('host')):
            await _tu_choi('Yêu cầu không đến từ giao diện trên máy này (sai địa chỉ máy chủ) — mở giao diện bằng '
                           'http://127.0.0.1:<cổng>/.')(scope, receive, send)
            return
        site, origin = h.get('sec-fetch-site'), h.get('origin')
        if scope['method'] in GHI:
            if h.get('x-gtdd') != '1' or site not in (None, 'same-origin') or (origin is not None and not self._nguon_dung(origin)):
                await _tu_choi('Yêu cầu đến từ trang web khác hoặc thiếu dấu hiệu của giao diện — không nhận.')(scope, receive, send)
                return
        elif api and site in ('cross-site', 'same-site'):
            await _tu_choi('Yêu cầu đến từ trang web khác — không nhận.')(scope, receive, send)
            return

        toi_da = self.gioi_han(path)
        do_dai = h.get('content-length')
        if do_dai is not None:
            try:
                n = int(do_dai)
            except ValueError:
                n = toi_da + 1
            if n > toi_da:
                await L.json_loi(L.QuaLon(toi_da))(scope, receive, send)
                return
        da_doc = 0
        qua = None                                   # thân vượt giới hạn giữa chừng: khung có thể bọc lỗi thành 400 — thay bằng 413

        async def nhan():
            nonlocal da_doc, qua
            message = await receive()
            if message['type'] == 'http.request':
                da_doc += len(message.get('body', b''))
                if da_doc > toi_da:
                    qua = L.QuaLon(toi_da)
                    raise qua
            return message

        ma_ban = self.ma_ban() if api else ''
        da_gui = False

        async def gui(message):
            nonlocal da_gui
            if qua is not None:
                if not da_gui and message['type'] == 'http.response.start':
                    da_gui = True
                    await L.json_loi(qua)(scope, receive, send)
                return
            if message['type'] == 'http.response.start':
                da_gui = True
                hd = MutableHeaders(scope=message)
                if api and (hd.get('Cache-Control') or '').startswith('private, max-age='):
                    pass                         # ảnh trang Rà soát: URL có phiên bản file, tuyến tự đặt (05 mục 5 "nhớ đệm HTTP")
                elif api or not path.startswith('/assets/'):
                    hd['Cache-Control'] = 'no-store'
                elif message['status'] in (200, 206, 304):
                    hd['Cache-Control'] = 'public, max-age=31536000, immutable'
                hd['X-Content-Type-Options'] = 'nosniff'
                hd['Referrer-Policy'] = 'no-referrer'
                hd['X-Frame-Options'] = 'SAMEORIGIN'
                hd['Content-Security-Policy'] = "frame-ancestors 'self'"
                if ma_ban:
                    hd['X-GTDD-Ma-Ban'] = ma_ban
            await send(message)

        try:
            await self.app(scope, nhan, gui)
        except L.QuaLon as e:
            if not da_gui:
                await L.json_loi(e)(scope, receive, send)
