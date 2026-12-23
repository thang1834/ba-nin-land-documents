"""Lớp bảo mật chung của máy chủ trung tâm khi mở ra Internet (docs/bao-mat-luu-tru.md mục 6, docs/ban-web.md mục 3) — một middleware
ASGI bọc MỌI yêu cầu, gắn ở trung_tam/ung_dung.py:

1. IP thật (ip_that): máy chủ nghe 127.0.0.1 sau Caddy, nên chỉ tin X-Forwarded-For khi kết nối đến từ proxy trên chính máy (TIN_PROXY).
   Lấy phần tử CUỐI của header (Caddy ghi IP vừa nối tới nó; phần trước do máy khách tự ghi, giả được). uvicorn chạy mặc định cũng đã
   thay scope['client'] theo cùng quy tắc (proxy_headers, FORWARDED_ALLOW_IPS=127.0.0.1) — khi đó IP trong scope đã là IP thật.
2. Giới hạn tần suất (thu): TUYEN_GIOI_HAN — các tuyến không cần đăng nhập mà nhận thông tin đăng nhập — mỗi IP tối đa SO_LAN lần
   trong CUA_SO_GIAY giây mỗi tuyến, quá thì 429 `qua_nhieu_lan` + Retry-After. Tính cả lần đúng lẫn lần sai. Đếm ở bảng
   gioi_han_dang_nhap (UNLOGGED, KT-6 28/11/2026 — trước trong bộ nhớ tiến trình): mọi tiến trình đếm chung, khởi động lại tiến trình
   không đếm lại. Lần đếm đi qua cổng RIÊNG nhỏ (SO_CHO_DEM chỗ — không phải cổng phiên CSDL app.state.cong của các tuyến): dồn đăng nhập
   không làm 503 tuyến khác. CSDL trả "bị chặn tới T" thì tiến trình nhớ (tuyến, IP) → T (_chan, trần TRAN_NHO_CHAN khóa) và tới T trả
   429 ngay, không hỏi CSDL, không giữ chỗ cổng nào — đúng vì lần bị chặn không được ghi, các tiến trình khác chỉ thêm lần mới hơn: CSDL
   chắc chắn còn chặn tới T. Giao dịch đếm có lock_timeout (HAN_KHOA_DEM); quá hạn / bể hết chỗ / không tới được CSDL → 503 (có CORS như
   429) — không cho qua mà không đếm. Dòng đã ra khỏi cửa sổ dọn thỉnh thoảng (mỗi DON_CACH_GIAY giây một lần mỗi tiến trình — don).
3. Cỡ thân: Content-Length vượt trần → 413 `qua_lon` trước khi đọc thân; thân không có Content-Length (chunked) thì đếm khi đọc, vượt
   trần cũng trả 413. Trần TRAN_THAN (= tuyến lớn nhất, nhap.py) khi có header Authorization; không có thì TRAN_KHONG_DANG_NHAP — tuyến
   không đăng nhập chỉ nhận JSON nhỏ (đăng nhập), mà FastAPI đọc hết thân TRƯỚC khi kiểm phiên. Mỗi tuyến tải lên vẫn giữ trần riêng.
   Caddy chặn thêm một lớp (request_body trong cai_dat.sh). Header Authorization/cookie giả vẫn nâng được trần (chưa xác thực ở lớp này —
   #1029) nên thân lớn hơn TRAN_KHONG_DANG_NHAP phải giữ một trong SO_THAN_LON chỗ đồng thời, hết chỗ → 503 `qua_tai` + Retry-After:
   kẻ tấn công không mở được vô hạn thân 300 MB vào RAM cùng lúc, tuyến thường không bị ảnh hưởng.
4. Header: mọi trả lời có X-Content-Type-Options: nosniff + Referrer-Policy + COOP + CORP (kể cả lỗi lớp này tự trả 413/429/503);
   trả lời JSON của API chưa tự đặt Cache-Control thì gắn no-store (#1034 — dữ liệu phiên không nằm lại bộ nhớ đệm trung gian/trình duyệt);
   trả lời HTML chưa tự đặt CSP thì gắn CSP_WEB +
   Permissions-Policy; trả lời ảnh (`image/*`) chưa tự đặt CSP thì gắn `Content-Security-Policy: sandbox` (#1033 — ảnh
   người dùng đưa lên hiện inline ở bốn tuyến don-mo/ra-soat-dong/tiep-nhan/viec, mở thẳng URL ảnh (SVG mang script,
   tệp giả dạng ảnh) không chạy script cùng nguồn gốc; thẻ `<img>` không bị ảnh hưởng). Không xét đường dẫn hay tên miền: trang HTML duy nhất không tự đặt CSP là bản web (SPA ui/web/dist — đặt ở
   https://banin.id.vn, đường dẫn do GĐ9-1 chốt), trang đầu / tự đặt CSP chặt hơn và được giữ. HSTS đặt ở Caddy.
5. Chuỗi phiên web mới (xac_thuc._xoay — đổi định kỳ): header X-BaNin-Phien-Moi (+ X-BaNin-Phien-Cu: đầu băm chuỗi bị đổi) trên trả lời
   của yêu cầu vừa đổi, kèm Cache-Control: no-store đè cái tuyến đặt — trình duyệt nhớ trả lời (ảnh `private, max-age`…) là nhớ cả chuỗi
   mới, phát lại sau khi đăng nhập lại thì giao diện ghi đè phiên đang dùng bằng chuỗi đã chết. Yêu cầu đi bằng cookie phiên (mục 6) thì
   chuỗi mới về bằng Set-Cookie thay hai header đó — giao diện không bao giờ thấy chuỗi.
6. Cookie phiên của bản web (BM-8 bước hai, 01/12/2026): bản web giữ phiên trong cookie TEN_COOKIE (HttpOnly, Secure, SameSite=Strict,
   Path=/ — tiền tố __Host-: chỉ đúng tên miền đã đặt, tên miền con không ghi đè được), script của trang không đọc được chuỗi. Có cookie
   cũng tính là "có đăng nhập" cho trần thân (mục 3). Đăng xuất (POST /api/v1/dang-xuat) gửi kèm cookie từ chính trang (cung_nguon) thì
   trả lời luôn mang Set-Cookie xóa cookie — kể cả khi phiên đã hết (401): cookie chết không nằm lại trình duyệt. Chống CSRF (cung_nguon)
   ở xac_thuc._nguoi cho yêu cầu ghi đi bằng cookie."""

import json
import logging
import math
import time
from datetime import timedelta

from sqlalchemy import DateTime, delete, func, select, text, tuple_, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import OperationalError, SQLAlchemyError
from sqlalchemy.exc import TimeoutError as HetChoBe
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import Headers, MutableHeaders
from starlette.requests import cookie_parser

from trung_tam import csdl
from trung_tam import mo_hinh as M
from trung_tam.loi import CSDL_LOI, THU_LAI_SAU_GIAY, LoiApi, qua_tai

nhat_ky = logging.getLogger('trung_tam')

TIN_PROXY = frozenset({'127.0.0.1', '::1'})
TRAN_THAN = 300 * 1024 * 1024                 # = trung_tam/routers/nhap.py CO_TEP_TOI_DA (tuyến tải lên lớn nhất)
TRAN_KHONG_DANG_NHAP = 1024 * 1024
SO_THAN_LON = 6                              # thân > TRAN_KHONG_DANG_NHAP đồng thời tối đa (#1029); quá → 503 qua_tai
SO_LAN, CUA_SO_GIAY = 10, 60
TUYEN_GIOI_HAN = frozenset({('POST', '/api/v1/dang-nhap/google'), ('POST', '/api/v1/dang-nhap/ma-ghep')})
_BAY_GIO = func.clock_timestamp(type_=DateTime(timezone=True))   # giờ của CSDL, chung mọi tiến trình (now() đứng yên suốt một giao dịch)
SO_CHO_DEM, CHO_DEM_GIAY = 2, 5               # cổng riêng của lần đếm: số giao dịch đếm cùng lúc, hạn xếp hàng (giây) rồi 503
HAN_KHOA_DEM = '2s'                           # lock_timeout của giao dịch đếm (các lần cùng IP chờ nhau trên một dòng)
TRAN_NHO_CHAN = 10_000                        # số (tuyến, IP) đang bị chặn nhớ trong tiến trình; đầy thì bỏ khóa hết hạn, rồi khóa cũ nhất
DON_CACH_GIAY = 60                            # mỗi tiến trình dọn dòng đã ra khỏi cửa sổ tối đa một lần mỗi bấy nhiêu giây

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
# Ảnh hiện inline (#1033): sandbox như tệp đơn / PDF hồ sơ tự đặt ở tuyến của chúng (don_dkdd.tep_don, so_theo_doi.tep_ho_so);
# gắn ở lớp chung để tuyến ảnh mới không sót — cửa Rust tep/mod.rs::ra gắn cùng header cho trả lời image/*.
CSP_IMAGE = 'sandbox'
# Cách ly (BM-8, 28/11/2026): COOP — trang lạ mở trang ta (hay được trang ta mở) không giữ được tham chiếu cửa sổ; `allow-popups` vì nút
# Google (DangNhapWeb.vue, ux_mode popup) cần đọc cửa sổ bật lên của nó. CORP — trang lạ không nhúng được ảnh / PDF / dữ liệu của máy chủ
# (thẻ img, script…); mọi thứ của bản web đều cùng nguồn gốc (app mở thẳng /lam-viec/; trang ở banin.id.vn chỉ gọi chính nó).
COOP = 'same-origin-allow-popups'
CORP = 'same-origin'
# Chuỗi phiên web mới sau lần đổi định kỳ (xac_thuc._xoay): tuyến ghi danh sách header (tên, giá trị) vào danh sách scope[KHOA_PHIEN_MOI]
# (lớp này đặt), lớp này gắn vào trả lời — Set-Cookie khi yêu cầu đi bằng cookie; không thì hai header chuỗi mới + 16 ký tự đầu băm chuỗi
# bị đổi (máy khách gửi header Authorization — bản web trước 01/12/2026 — chỉ nhận chuỗi mới khi đầu băm khớp chuỗi nó vừa gửi).
KHOA_PHIEN_MOI = 'banin.phien_moi'
HEADER_PHIEN_MOI = 'X-BaNin-Phien-Moi'
HEADER_PHIEN_CU = 'X-BaNin-Phien-Cu'
# Cookie phiên của bản web (mục 6 đầu tệp; cửa Rust xac_thuc.rs viết cùng tên, cùng cách đọc). SameSite=Strict: bản web không cần cookie ở
# lần mở trang từ liên kết nơi khác (trang /lam-viec/ không cần đăng nhập, lời gọi API sau đó cùng tên miền nên có cookie) — Lax không
# thêm được gì mà mở thêm yêu cầu GET từ trang lạ.
TEN_COOKIE = '__Host-banin_phien'
_THUOC_TINH_COOKIE = 'Path=/; Secure; HttpOnly; SameSite=Strict'
COOKIE_XOA = f'{TEN_COOKIE}=; {_THUOC_TINH_COOKIE}; Max-Age=0'
TUYEN_DANG_XUAT = ('POST', '/api/v1/dang-xuat')


def cookie_phien(chuoi, giay=None):
    """Giá trị Set-Cookie giữ chuỗi phiên. giay=None: cookie của phiên trình duyệt (đóng trình duyệt là mất — phiên điện thoại ghép mã)."""
    return f'{TEN_COOKIE}={chuoi}; {_THUOC_TINH_COOKIE}' + (f'; Max-Age={giay}' if giay else '')


def cookie_cua(headers):
    """Cookie phiên trong header Cookie (None: không có) — như request.cookies của Starlette: header Cookie đầu tiên, tách theo ';',
    tên trùng thì lấy lần cuối."""
    return cookie_parser(headers.get('cookie', '')).get(TEN_COOKIE)


def cung_nguon(headers):
    """Yêu cầu do chính trang của máy chủ gửi (chống CSRF cho yêu cầu đi bằng cookie): có Sec-Fetch-Site (mọi trình duyệt từ 2023) thì
    phải là `same-origin`; không có thì Origin phải trùng Host (`scheme://host[:cổng]`). Không có cả hai → không nhận."""
    sfs = headers.get('sec-fetch-site')
    if sfs is not None:
        return sfs.strip().lower() == 'same-origin'
    goc, host = headers.get('origin'), headers.get('host')
    if not goc or not host:
        return False
    _, co, sau = goc.partition('://')
    return bool(co) and sau.strip().lower() == host.strip().lower()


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
    tiến trình không cùng lọt quá `so_lan`. Dòng đã ra khỏi cửa sổ không dọn ở đây (don)."""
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
    return cho


def don(phien, cua_so=CUA_SO_GIAY):
    """Xóa các dòng có lần cuối đã ra khỏi cửa sổ — theo chỉ mục trên luc; SKIP LOCKED: không chờ dòng đang có lần đếm giữ."""
    B = M.GioiHanDangNhap
    phien.execute(delete(B).where(tuple_(B.tuyen, B.ip).in_(
        select(B.tuyen, B.ip).where(B.luc <= _BAY_GIO - timedelta(seconds=cua_so)).with_for_update(skip_locked=True)))
        .execution_options(synchronize_session=False))


def _loi_dem(e):
    """Lỗi CSDL lúc đếm → LoiApi 503 như tuyến thường: bể hết chỗ / chờ khóa dòng quá HAN_KHOA_DEM = bận; còn lại = chưa tới được CSDL."""
    if isinstance(e, HetChoBe) or (isinstance(e, OperationalError) and getattr(e.orig, 'sqlstate', None) == '55P03'):
        return qua_tai()
    return LoiApi(503, CSDL_LOI, 'Máy chủ chưa tới được cơ sở dữ liệu — đợi vài giây rồi thử lại.', thu_lai_sau=THU_LAI_SAU_GIAY)


async def _tra_json(send, status, than, them=()):
    noi_dung = json.dumps(than, ensure_ascii=False).encode('utf-8')
    await send({'type': 'http.response.start', 'status': status,
                'headers': [(b'content-type', b'application/json'), (b'content-length', str(len(noi_dung)).encode()),
                            (b'x-content-type-options', b'nosniff'), (b'referrer-policy', b'same-origin'),
                            (b'cross-origin-opener-policy', COOP.encode()), (b'cross-origin-resource-policy', CORP.encode()),
                            (b'cache-control', b'no-store'), *them]})
    await send({'type': 'http.response.body', 'body': noi_dung})


def _qua_lon(tran):
    return {'loi': f'Yêu cầu quá lớn (tối đa {tran // (1024 * 1024)} MB).', 'ma': 'qua_lon'}


class LopBaoMat:
    def __init__(self, app):
        self.app = app
        self._cong = csdl.Cong(SO_CHO_DEM, CHO_DEM_GIAY)
        self._chan = {}                     # (tuyến, IP) → time.monotonic() lúc hết bị chặn; chỉ dùng trên vòng sự kiện
        self._than_lon = 0                  # số thân lớn đang giữ chỗ (SO_THAN_LON); chỉ đụng trên vòng sự kiện
        self._don_luc = float('-inf')

    def _con_chan(self, khoa):
        """Số giây (tuyến, IP) còn bị chặn theo lần CSDL trả lời gần nhất; 0 = phải hỏi CSDL."""
        het = self._chan.get(khoa)
        if het is None:
            return 0
        con = het - time.monotonic()
        if con <= 0:
            del self._chan[khoa]
            return 0
        return con

    def _nho_chan(self, khoa, cho):
        luc = time.monotonic()
        if len(self._chan) >= TRAN_NHO_CHAN:
            for k in [k for k, het in self._chan.items() if het <= luc]:
                del self._chan[k]
            while len(self._chan) >= TRAN_NHO_CHAN:
                del self._chan[next(iter(self._chan))]          # dict giữ thứ tự thêm: khóa nhớ lâu nhất
        self._chan.pop(khoa, None)
        self._chan[khoa] = luc + cho

    def _thu_mot_lan(self, nha_may, tuyen, ip):
        luc = time.monotonic()
        lam_don = luc - self._don_luc >= DON_CACH_GIAY
        if lam_don:
            self._don_luc = luc
        with nha_may.begin() as phien:
            phien.execute(text("SELECT set_config('lock_timeout', :v, true)"), {'v': HAN_KHOA_DEM})
            cho = thu(phien, tuyen, ip)
            if lam_don:
                don(phien)
        return cho

    async def _dem(self, state, tuyen, ip):
        """Một lần đếm: chỗ của cổng riêng (hết hạn chờ → LoiApi 503 `qua_tai`), rồi một giao dịch ngắn trong nhóm luồng."""
        tra = await self._cong.vao(f'đếm POST {tuyen}')
        try:
            return await run_in_threadpool(self._thu_mot_lan, state.nha_may_phien, tuyen, ip)
        except SQLAlchemyError as e:
            nhat_ky.warning('không đếm được lần đăng nhập · POST %s · %s', tuyen, type(getattr(e, 'orig', None) or e).__name__)
            raise _loi_dem(e) from None
        finally:
            tra()

    async def __call__(self, scope, receive, send):
        if scope['type'] != 'http':
            return await self.app(scope, receive, send)
        headers = Headers(scope=scope)
        duong = scope['path']

        if (scope['method'], duong) in TUYEN_GIOI_HAN:
            ip = ip_that(scope, headers)
            cho = self._con_chan((duong, ip))
            if not cho:
                try:
                    cho = await self._dem(scope['app'].state, duong, ip)
                except LoiApi as e:                                 # cổng đếm đầy, chờ khóa quá hạn, mất CSDL: 503 như mọi tuyến
                    return await _tra_json(send, e.status, e.than(), [(b'retry-after', str(e.chi_tiet['thu_lai_sau']).encode())])
                if cho:
                    self._nho_chan((duong, ip), cho)
            if cho:
                nhat_ky.warning('quá giới hạn tần suất · %s %s · IP %s', scope['method'], duong, ip)
                giay = max(1, math.ceil(cho))
                return await _tra_json(send, 429, {'loi': f'Thử quá nhiều lần — đợi {giay} giây rồi thử lại.', 'ma': 'qua_nhieu_lan'},
                                       [(b'retry-after', str(giay).encode())])

        co_cookie = cookie_cua(headers) is not None
        tran = TRAN_THAN if 'authorization' in headers or co_cookie else TRAN_KHONG_DANG_NHAP
        xoa_cookie = (scope['method'], duong) == TUYEN_DANG_XUAT and co_cookie and cung_nguon(headers)
        dai = headers.get('content-length')
        if dai is not None and dai.strip().isdigit() and int(dai) > tran:
            return await _tra_json(send, 413, _qua_lon(tran))

        giu_cho = False                     # thân lớn đã giữ một chỗ SO_THAN_LON chưa (nhả ở finally)

        def xin_cho():
            nonlocal giu_cho
            if giu_cho:
                return True
            if self._than_lon >= SO_THAN_LON:
                return False
            self._than_lon += 1
            giu_cho = True
            return True

        if dai is not None and dai.strip().isdigit() and int(dai) > TRAN_KHONG_DANG_NHAP and not xin_cho():
            return await _tra_json(send, 503, qua_tai().than(), [(b'retry-after', str(THU_LAI_SAU_GIAY).encode())])

        da_doc, qua, da_gui, het_cho = 0, False, False, False
        phien_moi = scope[KHOA_PHIEN_MOI] = []

        async def nhan():
            nonlocal da_doc, qua, het_cho
            tin = await receive()
            if tin['type'] == 'http.request' and dai is None:
                da_doc += len(tin.get('body', b''))
                if da_doc > tran:
                    qua = True
                    return {'type': 'http.disconnect'}     # tuyến thôi đọc; trả lời của nó bị thay bằng 413 ở gui()
                if da_doc > TRAN_KHONG_DANG_NHAP and not xin_cho():
                    het_cho = True
                    return {'type': 'http.disconnect'}     # như trên, trả lời bị thay bằng 503 ở gui()
            return tin

        async def gui(tin):
            nonlocal da_gui
            if qua or het_cho:
                if not da_gui:
                    da_gui = True
                    if qua:
                        await _tra_json(send, 413, _qua_lon(tran))
                    else:
                        await _tra_json(send, 503, qua_tai().than(), [(b'retry-after', str(THU_LAI_SAU_GIAY).encode())])
                return
            if tin['type'] == 'http.response.start':
                da_gui = True
                tin['headers'] = list(tin.get('headers') or ())
                h = MutableHeaders(scope=tin)
                h.setdefault('X-Content-Type-Options', 'nosniff')
                h.setdefault('Referrer-Policy', 'same-origin')
                h.setdefault('Cross-Origin-Opener-Policy', COOP)
                h.setdefault('Cross-Origin-Resource-Policy', CORP)
                if h.get('content-type', '').startswith('application/json'):
                    h.setdefault('Cache-Control', 'no-store')
                if phien_moi or xoa_cookie:
                    for ten, gt in (phien_moi[-1] if phien_moi else [('set-cookie', COOKIE_XOA)]):
                        h.append(ten, gt)
                    h['Cache-Control'] = 'no-store'
                kieu = h.get('content-type', '').lower()
                if kieu.startswith('text/html') and 'content-security-policy' not in h:
                    h['Content-Security-Policy'] = CSP_WEB
                    h.setdefault('Permissions-Policy', PERMISSIONS_WEB)
                elif kieu.startswith('image/') and 'content-security-policy' not in h:
                    h['Content-Security-Policy'] = CSP_IMAGE
            await send(tin)

        try:
            await self.app(scope, nhan, gui)
        except Exception:
            if not (qua or het_cho):
                raise
        finally:
            if giu_cho:
                self._than_lon -= 1
        if (qua or het_cho) and not da_gui:
            if qua:
                await _tra_json(send, 413, _qua_lon(tran))
            else:
                await _tra_json(send, 503, qua_tai().than(), [(b'retry-after', str(THU_LAI_SAU_GIAY).encode())])
