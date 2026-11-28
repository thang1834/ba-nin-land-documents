"""Lớp bảo mật chung của máy chủ trung tâm khi mở ra Internet (docs/bao-mat-luu-tru.md mục 6, docs/ban-web.md mục 3) — một middleware
ASGI bọc MỌI yêu cầu, gắn ở trung_tam/ung_dung.py:

1. IP thật (ip_that): máy chủ nghe 127.0.0.1 sau Caddy, nên chỉ tin X-Forwarded-For khi kết nối đến từ proxy trên chính máy (TIN_PROXY).
   Lấy phần tử CUỐI của header (Caddy ghi IP vừa nối tới nó; phần trước do máy khách tự ghi, giả được). uvicorn chạy mặc định cũng đã
   thay scope['client'] theo cùng quy tắc (proxy_headers, FORWARDED_ALLOW_IPS=127.0.0.1) — khi đó IP trong scope đã là IP thật.
2. Giới hạn tần suất (thu): TUYEN_GIOI_HAN — các tuyến không cần đăng nhập mà nhận thông tin đăng nhập — mỗi IP tối đa SO_LAN lần
   trong CUA_SO_GIAY giây mỗi tuyến, quá thì 429 `qua_nhieu_lan` + Retry-After. Tính cả lần đúng lẫn lần sai. Đếm ở bảng
   gioi_han_dang_nhap (UNLOGGED, KT-6 28/11/2026 — trước trong bộ nhớ tiến trình): mọi tiến trình đếm chung, khởi động lại tiến trình
   không đếm lại. Mỗi lần đếm giữ một chỗ của cổng phiên CSDL (csdl.Cong) như một yêu cầu — dồn đăng nhập không chiếm hết luồng / kết nối.
   Không tới được CSDL thì lỗi như tuyến đăng nhập (cũng cần CSDL) — không cho qua mà không đếm.
3. Cỡ thân: Content-Length vượt trần → 413 `qua_lon` trước khi đọc thân; thân không có Content-Length (chunked) thì đếm khi đọc, vượt
   trần cũng trả 413. Trần TRAN_THAN (= tuyến lớn nhất, nhap.py) khi có header Authorization; không có thì TRAN_KHONG_DANG_NHAP — tuyến
   không đăng nhập chỉ nhận JSON nhỏ (đăng nhập), mà FastAPI đọc hết thân TRƯỚC khi kiểm phiên. Mỗi tuyến tải lên vẫn giữ trần riêng.
   Caddy chặn thêm một lớp (request_body trong cai_dat.sh).
4. Header: mọi trả lời có X-Content-Type-Options: nosniff + Referrer-Policy + COOP + CORP; trả lời HTML chưa tự đặt CSP thì gắn CSP_WEB +
   Permissions-Policy. Không xét đường dẫn hay tên miền: trang HTML duy nhất không tự đặt CSP là bản web (SPA ui/web/dist — đặt ở
   https://banin.id.vn, đường dẫn do GĐ9-1 chốt), trang đầu / tự đặt CSP chặt hơn và được giữ. HSTS đặt ở Caddy.
5. Chuỗi phiên web mới (xac_thuc._xoay — đổi định kỳ): header X-BaNin-Phien-Moi (+ X-BaNin-Phien-Cu: đầu băm chuỗi bị đổi) trên trả lời
   của yêu cầu vừa đổi, kèm Cache-Control: no-store đè cái tuyến đặt — trình duyệt nhớ trả lời (ảnh `private, max-age`…) là nhớ cả chuỗi
   mới, phát lại sau khi đăng nhập lại thì giao diện ghi đè phiên đang dùng bằng chuỗi đã chết."""

import json
import logging
import math
from datetime import timedelta

from sqlalchemy import delete, func, select, tuple_, update
from sqlalchemy.dialects.postgresql import insert
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import Headers, MutableHeaders

from trung_tam import mo_hinh as M
from trung_tam.loi import LoiApi

nhat_ky = logging.getLogger('trung_tam')

TIN_PROXY = frozenset({'127.0.0.1', '::1'})
TRAN_THAN = 300 * 1024 * 1024                 # = trung_tam/routers/nhap.py CO_TEP_TOI_DA (tuyến tải lên lớn nhất)
TRAN_KHONG_DANG_NHAP = 1024 * 1024
SO_LAN, CUA_SO_GIAY = 10, 60
TUYEN_GIOI_HAN = frozenset({('POST', '/api/v1/dang-nhap/google'), ('POST', '/api/v1/dang-nhap/ma-ghep')})
_BAY_GIO = func.clock_timestamp()             # giờ của CSDL, chung mọi tiến trình (now() đứng yên suốt một giao dịch)

# Bản web (docs/ban-web.md mục 2): script ngoài chỉ có Google Identity Services; ảnh nền trang Bản đồ (ui/web/src/components/chung/
# ban-do/ban-do-leaflet.ts: Google vệ tinh / bản đồ, Esri, OSM); blob: = ảnh trang / PDF tải bằng fetch rồi mở bằng URL blob.
# style-src 'unsafe-inline': Nuxt UI / Reka đặt style trong thẻ.
# SCRIPT_XEM_TRUOC: băm của script nội tuyến trong bản xem trước đơn / Thông báo (core/don_dang_ky.html_don — tự co vừa trang, lật trang,
# In; hai biến thể tu_in). Trang Nhập đơn đặt bản xem trước vào khung srcdoc (PrintFrame.vue), khung kế thừa CSP này nên chỉ cho đúng
# hai script đó chạy, không mở 'unsafe-inline'. Sửa _JS / _JS_IN của html_don thì băm đổi — test_nhap_don_web.py báo.
SCRIPT_XEM_TRUOC = ("'sha256-iDhjr2i8+q3aiCh/tYeY3PmR4x5AZATXrR9OJhrvsdY='", "'sha256-rU03pKndxXdqrNF9E8R9jEmTIJwOWlj7OIw5QGlzrV8='")
CSP_WEB = '; '.join((
    "default-src 'self'",
    "script-src 'self' https://accounts.google.com/gsi/client " + ' '.join(SCRIPT_XEM_TRUOC),
    "style-src 'self' 'unsafe-inline' https://accounts.google.com/gsi/style",
    "img-src 'self' data: blob: https://mt1.google.com https://server.arcgisonline.com https://tile.openstreetmap.org",
    "connect-src 'self' https://accounts.google.com/gsi/",
    "frame-src 'self' blob: https://accounts.google.com/gsi/",
    "object-src 'none'", "base-uri 'self'", "form-action 'self'", "frame-ancestors 'none'",
))
# camera=(self) (19/11/2026): mục Tripod của trang Điện thoại (/lam-viec/chup — MucTripod.vue) mở camera trực tiếp bằng getUserMedia;
# camera=() làm trình duyệt từ chối ngay (NotAllowedError) không hỏi người dùng. Chỉ trang của chính tên miền, không trang nhúng.
PERMISSIONS_WEB = 'camera=(self), microphone=(), geolocation=()'
# Cách ly (BM-8, 28/11/2026): COOP — trang lạ mở trang ta (hay được trang ta mở) không giữ được tham chiếu cửa sổ; `allow-popups` vì nút
# Google (DangNhapWeb.vue, ux_mode popup) cần đọc cửa sổ bật lên của nó. CORP — trang lạ không nhúng được ảnh / PDF / dữ liệu của máy chủ
# (thẻ img, script…); mọi thứ của bản web đều cùng nguồn gốc (app mở thẳng /lam-viec/; trang ở banin.id.vn chỉ gọi chính nó).
COOP = 'same-origin-allow-popups'
CORP = 'same-origin'
# Chuỗi phiên web mới sau lần đổi định kỳ (xac_thuc._xoay): tuyến ghi (chuỗi mới, 16 ký tự đầu băm chuỗi bị đổi) vào danh sách
# scope[KHOA_PHIEN_MOI] (lớp này đặt), lớp này gắn hai header — giao diện chỉ nhận chuỗi mới khi đầu băm khớp chuỗi nó vừa gửi.
KHOA_PHIEN_MOI = 'banin.phien_moi'
HEADER_PHIEN_MOI = 'X-BaNin-Phien-Moi'
HEADER_PHIEN_CU = 'X-BaNin-Phien-Cu'


def ip_that(scope, headers=None):
    """IP của máy khách: kết nối từ proxy tin được (Caddy trên máy) thì lấy phần tử cuối X-Forwarded-For, không thì IP kết nối."""
    ip = (scope.get('client') or ('?', 0))[0]
    if ip in TIN_PROXY:
        xff = (headers or Headers(scope=scope)).get('x-forwarded-for', '')
        cuoi = xff.rsplit(',', 1)[-1].strip()
        if cuoi:
            return cuoi
    return ip


def thu(phien, tuyen, ip, so_lan=SO_LAN, cua_so=CUA_SO_GIAY):
    """Ghi một lần cho (tuyến, IP) → 0 khi được; quá giới hạn → số giây phải chờ (> 0), lần này không được ghi. Cửa sổ trượt: dòng của
    (tuyến, IP) giữ thời điểm các lần trong `cua_so` giây gần nhất, khóa dòng (FOR UPDATE) tới hết giao dịch — hai lần cùng lúc ở hai
    tiến trình không cùng lọt quá `so_lan`. Dòng có lần cuối đã ra khỏi cửa sổ được dọn ở mỗi lần gọi (SKIP LOCKED: không chờ nhau)."""
    B = M.GioiHanDangNhap
    khoa = (B.tuyen == tuyen, B.ip == ip)
    # dòng vừa bị lượt dọn của tiến trình khác xóa (FOR UPDATE thấy trống sau khi chờ) thì tạo lại
    while (dong := phien.execute(select(B.lan, _BAY_GIO).where(*khoa).with_for_update()).first()) is None:
        phien.execute(insert(B).values(tuyen=tuyen, ip=ip, luc=_BAY_GIO).on_conflict_do_nothing())
    han = dong[1] - timedelta(seconds=cua_so)
    lan = [t for t in dong[0] if t > han]
    cho = (lan[0] - han).total_seconds() if len(lan) >= so_lan else 0
    if not cho:
        lan.append(dong[1])
    phien.execute(update(B).where(*khoa).values(lan=lan, luc=lan[-1]))
    phien.execute(delete(B).where(tuple_(B.tuyen, B.ip).in_(
        select(B.tuyen, B.ip).where(B.luc <= han).with_for_update(skip_locked=True))).execution_options(synchronize_session=False))
    return cho


def _thu_mot_lan(nha_may, tuyen, ip):
    with nha_may.begin() as phien:
        return thu(phien, tuyen, ip)


async def _dem(state, tuyen, ip):
    """Một lần đếm: chỗ của cổng phiên CSDL (hết hạn chờ → LoiApi 503 `qua_tai`), rồi một giao dịch ngắn trong nhóm luồng."""
    tra = await state.cong.vao(f'POST {tuyen}')
    try:
        return await run_in_threadpool(_thu_mot_lan, state.nha_may_phien, tuyen, ip)
    finally:
        tra()


async def _tra_json(send, status, than, them=()):
    noi_dung = json.dumps(than, ensure_ascii=False).encode('utf-8')
    await send({'type': 'http.response.start', 'status': status,
                'headers': [(b'content-type', b'application/json'), (b'content-length', str(len(noi_dung)).encode()),
                            (b'x-content-type-options', b'nosniff'), *them]})
    await send({'type': 'http.response.body', 'body': noi_dung})


def _qua_lon(tran):
    return {'loi': f'Yêu cầu quá lớn (tối đa {tran // (1024 * 1024)} MB).', 'ma': 'qua_lon'}


class LopBaoMat:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope['type'] != 'http':
            return await self.app(scope, receive, send)
        headers = Headers(scope=scope)
        duong = scope['path']

        if (scope['method'], duong) in TUYEN_GIOI_HAN:
            ip = ip_that(scope, headers)
            try:
                cho = await _dem(scope['app'].state, duong, ip)
            except LoiApi as e:                                     # cổng phiên CSDL đầy: 503 `qua_tai` như mọi tuyến
                return await _tra_json(send, e.status, e.than(), [(b'retry-after', str(e.chi_tiet['thu_lai_sau']).encode())])
            if cho:
                nhat_ky.warning('quá giới hạn tần suất · %s %s · IP %s', scope['method'], duong, ip)
                giay = max(1, math.ceil(cho))
                return await _tra_json(send, 429, {'loi': f'Thử quá nhiều lần — đợi {giay} giây rồi thử lại.', 'ma': 'qua_nhieu_lan'},
                                       [(b'retry-after', str(giay).encode())])

        tran = TRAN_THAN if 'authorization' in headers else TRAN_KHONG_DANG_NHAP
        dai = headers.get('content-length')
        if dai is not None and dai.strip().isdigit() and int(dai) > tran:
            return await _tra_json(send, 413, _qua_lon(tran))

        da_doc, qua, da_gui = 0, False, False
        phien_moi = scope[KHOA_PHIEN_MOI] = []

        async def nhan():
            nonlocal da_doc, qua
            tin = await receive()
            if tin['type'] == 'http.request' and dai is None:
                da_doc += len(tin.get('body', b''))
                if da_doc > tran:
                    qua = True
                    return {'type': 'http.disconnect'}     # tuyến thôi đọc; trả lời của nó bị thay bằng 413 ở gui()
            return tin

        async def gui(tin):
            nonlocal da_gui
            if qua:
                if not da_gui:
                    da_gui = True
                    await _tra_json(send, 413, _qua_lon(tran))
                return
            if tin['type'] == 'http.response.start':
                da_gui = True
                tin['headers'] = list(tin.get('headers') or ())
                h = MutableHeaders(scope=tin)
                h.setdefault('X-Content-Type-Options', 'nosniff')
                h.setdefault('Referrer-Policy', 'same-origin')
                h.setdefault('Cross-Origin-Opener-Policy', COOP)
                h.setdefault('Cross-Origin-Resource-Policy', CORP)
                if phien_moi:
                    h[HEADER_PHIEN_MOI], h[HEADER_PHIEN_CU] = phien_moi[-1]
                    h['Cache-Control'] = 'no-store'
                if h.get('content-type', '').startswith('text/html') and 'content-security-policy' not in h:
                    h['Content-Security-Policy'] = CSP_WEB
                    h.setdefault('Permissions-Policy', PERMISSIONS_WEB)
            await send(tin)

        try:
            await self.app(scope, nhan, gui)
        except Exception:
            if not qua:
                raise
        if qua and not da_gui:
            await _tra_json(send, 413, _qua_lon(tran))
