"""Lớp bảo mật chung của máy chủ trung tâm khi mở ra Internet (docs/bao-mat-luu-tru.md mục 6, docs/ban-web.md mục 3) — một middleware
ASGI bọc MỌI yêu cầu, gắn ở trung_tam/ung_dung.py:

1. IP thật (ip_that): máy chủ nghe 127.0.0.1 sau Caddy, nên chỉ tin X-Forwarded-For khi kết nối đến từ proxy trên chính máy (TIN_PROXY).
   Lấy phần tử CUỐI của header (Caddy ghi IP vừa nối tới nó; phần trước do máy khách tự ghi, giả được). uvicorn chạy mặc định cũng đã
   thay scope['client'] theo cùng quy tắc (proxy_headers, FORWARDED_ALLOW_IPS=127.0.0.1) — khi đó IP trong scope đã là IP thật.
2. Giới hạn tần suất (thu): RATE_LIMITED_ROUTES — các tuyến không cần đăng nhập mà nhận thông tin đăng nhập — mỗi IP tối đa SO_LAN lần
   trong CUA_SO_GIAY giây mỗi tuyến, quá thì 429 `qua_nhieu_lan` + Retry-After. Tính cả lần đúng lẫn lần sai. Đếm ở bảng
   gioi_han_dang_nhap (UNLOGGED, KT-6 28/11/2026 — trước trong bộ nhớ tiến trình): mọi tiến trình đếm chung, khởi động lại tiến trình
   không đếm lại. Lần đếm đi qua cổng RIÊNG nhỏ (COUNT_SLOTS chỗ — không phải cổng phiên CSDL app.state.gate của các tuyến): dồn đăng nhập
   không làm 503 tuyến khác. CSDL trả "bị chặn tới T" thì tiến trình nhớ (tuyến, IP) → T (_blocked, trần TRAN_NHO_CHAN khóa) và tới T trả
   429 ngay, không hỏi CSDL, không giữ chỗ cổng nào — đúng vì lần bị chặn không được ghi, các tiến trình khác chỉ thêm lần mới hơn: CSDL
   chắc chắn còn chặn tới T. Giao dịch đếm có lock_timeout (COUNT_LOCK_TIMEOUT); quá hạn / bể hết chỗ / không tới được CSDL → 503 (có CORS như
   429) — không cho qua mà không đếm. Dòng đã ra khỏi cửa sổ dọn thỉnh thoảng (mỗi CLEANUP_INTERVAL_SECONDS giây một lần mỗi tiến trình — don).
3. Cỡ thân: Content-Length vượt trần → 413 `qua_lon` trước khi đọc thân; thân không có Content-Length (chunked) hay Content-Length dạng lạ (declared_length → None, #1029) thì đếm byte thực khi đọc, vượt
   trần cũng trả 413. Trần theo tuyến (body_limit): có header Authorization/cookie thì BODY_LIMIT 64 MB, riêng hai tuyến thân thô 300 MB giữ TRAN_THAN; không có thì TRAN_KHONG_DANG_NHAP — tuyến
   không đăng nhập chỉ nhận JSON nhỏ (đăng nhập), mà FastAPI đọc hết thân TRƯỚC khi kiểm phiên. Mỗi tuyến tải lên vẫn giữ trần riêng.
   Caddy chặn thêm một lớp (request_body trong cai_dat.sh). Header Authorization/cookie giả vẫn nâng được trần (chưa xác thực ở lớp này —
   #1029) nên thân lớn hơn TRAN_KHONG_DANG_NHAP phải giữ một trong SO_THAN_LON chỗ đồng thời, hết chỗ → 503 `qua_tai` + Retry-After:
   kẻ tấn công không mở được vô hạn thân lớn vào RAM cùng lúc, tuyến thường không bị ảnh hưởng.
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
from sqlalchemy.exc import TimeoutError as PoolTimeout
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import Headers, MutableHeaders
from starlette.requests import cookie_parser

from trung_tam import csdl
from trung_tam import mo_hinh as MODELS
from trung_tam.loi import DB_ERROR, RETRY_AFTER_SECONDS, ApiError, overloaded

logger = logging.getLogger('trung_tam')

INFO_PROXY = frozenset({'127.0.0.1', '::1'})
CAP_BODY = 300 * 1024 * 1024                 # = trung_tam/routers/nhap.py CO_TEP_TOI_DA (tuyến tải lên lớn nhất)
BODY_LIMIT = 64 * 1024 * 1024                 # #1029: trần thân tuyến thường có phiên — JSON/form lớn nhất hợp lệ là 64 MB
                                              # (TRAN_DAY_LEN cửa Rust; tệp thô 60 MB, ảnh 25 MB); chỉ hai tuyến thô dưới đây giữ 300 MB
CAP_NO_SIGN_IN = 1024 * 1024


def body_limit(method, path, has_session):
    """Trần thân theo tuyến (#1029): không phiên 1 MB; có phiên 64 MB, trừ hai tuyến thân thô stream ra đĩa giữ 300 MB
    (PUT tệp kho nhap/tep, PUT ZIP hồ sơ quét) — header Authorization/cookie giả không còn nâng mọi tuyến JSON lên 300 MB."""
    if not has_session:
        return CAP_NO_SIGN_IN
    if method == 'PUT' and (path.startswith('/api/v1/nhap/tep/') and '/' not in path[len('/api/v1/nhap/tep/'):]
                            or path.startswith('/api/v1/dia-ban/') and path.endswith('/ho-so-quet/zip')):
        return CAP_BODY
    return BODY_LIMIT


def declared_length(headers):
    """Content-Length khai báo → int; không có / dạng lạ (chữ, âm, rỗng) → None: đếm byte thực như thân chunked,
    khớp cửa Rust (`parse::<u64>().ok()` ở than_lon.rs / tep_excel.rs — dạng lạ không nâng trần, không 500).
    Chuỗi toàn chữ số dài bất thường (> 18 chữ số có nghĩa) trả mốc 10**18, quá mọi trần thân: không int() trực
    tiếp chuỗi hàng nghìn chữ số (Python chặn int() quá 4300 chữ số bằng ValueError — #1029). Chuỗi toàn số 0
    ('0', '000') là 0 thật, không phải dạng lạ: lstrip('0') rỗng thì int('0') — int('') là ValueError (Kiểm tổng #834)."""
    value = (headers.get('content-length') or '').strip()
    if not value or not value.isascii() or not value.isdigit():
        return None
    significant = value.lstrip('0')
    return int(significant or '0') if len(significant) <= 18 else 10 ** 18


NUMBER_BODY_BIG = 6                              # thân > TRAN_KHONG_DANG_NHAP đồng thời tối đa (#1029); quá → 503 qua_tai
NUMBER_TIME, OF_NUMBER_SECONDS = 10, 60
RATE_LIMITED_ROUTES = frozenset({('POST', '/api/v1/dang-nhap/google'), ('POST', '/api/v1/dang-nhap/ma-ghep')})
_DB_NOW = func.clock_timestamp(type_=DateTime(timezone=True))   # giờ của CSDL, chung mọi tiến trình (now() đứng yên suốt một giao dịch)
COUNT_SLOTS, COUNT_WAIT_SECONDS = 2, 5               # cổng riêng của lần đếm: số giao dịch đếm cùng lúc, hạn xếp hàng (giây) rồi 503
COUNT_LOCK_TIMEOUT = '2s'                           # lock_timeout của giao dịch đếm (các lần cùng IP chờ nhau trên một dòng)
CAP_CACHE_BLOCK = 10_000                        # số (tuyến, IP) đang bị chặn nhớ trong tiến trình; đầy thì bỏ khóa hết hạn, rồi khóa cũ nhất
CLEANUP_INTERVAL_SECONDS = 60                            # mỗi tiến trình dọn dòng đã ra khỏi cửa sổ tối đa một lần mỗi bấy nhiêu giây

# Bản web (docs/ban-web.md mục 2): script ngoài chỉ có Google Identity Services; ảnh nền trang Bản đồ (ui/web/src/components/chung/
# ban-do/ban-do-leaflet.ts: Google vệ tinh / bản đồ, Esri, OSM); blob: = ảnh trang / PDF tải bằng fetch rồi mở bằng URL blob.
# style-src 'unsafe-inline': Nuxt UI / Reka đặt style trong thẻ.
# SCRIPT_XEM_TRUOC: băm của script nội tuyến trong bản xem trước đơn / Thông báo (core/don_dang_ky.form_html — tự co vừa trang, lật trang,
# In; hai biến thể tu_in). Trang Nhập đơn đặt bản xem trước vào khung srcdoc (PrintFrame.vue), khung kế thừa CSP này nên chỉ cho đúng
# hai script đó chạy, không mở 'unsafe-inline'. Sửa _JS / _PRINT_JS của form_html thì băm đổi — test_nhap_don_web.py báo.
SCRIPT_VIEW_BEFORE = ("'sha256-iDhjr2i8+q3aiCh/tYeY3PmR4x5AZATXrR9OJhrvsdY='", "'sha256-rU03pKndxXdqrNF9E8R9jEmTIJwOWlj7OIw5QGlzrV8='")
# SCRIPT_SANG_TOI: băm script nội tuyến chống nháy sáng trong ui/web/index.html (#1047 — gắn .dark + nền trước khi gói
# giao diện tải xong). Sửa script đó thì tính lại băm ở đây và ở cửa Rust (tep/web.rs CSP_WEB); test_bao_mat.py khóa
# băm khớp index.html, test_cua_rust_tep.py khóa hai CSP bằng nhau.
SCRIPT_THEME = "'sha256-ZbZBWX3amBkKSF6O2bl9Eiqzmt5BWNkAVeck3C8dXqM='"
CSP_WEB = '; '.join((
    "default-src 'self'",
    "script-src 'self' https://accounts.google.com/gsi/client " + SCRIPT_THEME + ' ' + ' '.join(SCRIPT_VIEW_BEFORE),
    "style-src 'self' 'unsafe-inline' https://accounts.google.com/gsi/style",
    "img-src 'self' data: blob: https://mt1.google.com https://server.arcgisonline.com https://tile.openstreetmap.org",
    "connect-src 'self' https://accounts.google.com/gsi/",
    "frame-src 'self' blob: https://accounts.google.com/gsi/",
    "object-src 'none'", "base-uri 'self'", "form-action 'self'", "frame-ancestors 'none'",
))
# camera=(self) (19/11/2026): mục Tripod của trang Điện thoại (/lam-viec/chup — MucTripod.vue) mở camera trực tiếp bằng getUserMedia;
# camera=() làm trình duyệt từ chối ngay (NotAllowedError) không hỏi người dùng. Chỉ trang của chính tên miền, không trang nhúng.
PERMISSIONS_WEB = 'camera=(self), microphone=(), geolocation=()'
# Ảnh hiện inline (#1033): sandbox như tệp đơn / PDF hồ sơ tự đặt ở tuyến của chúng (don_dkdd.tep_don, so_theo_doi.file_dossier);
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
NEW_SESSION_KEY = 'banin.phien_moi'
NEW_SESSION_HEADER = 'X-BaNin-Phien-Moi'
OLD_SESSION_HEADER = 'X-BaNin-Phien-Cu'
# Cookie phiên của bản web (mục 6 đầu tệp; cửa Rust xac_thuc.rs viết cùng tên, cùng cách đọc). SameSite=Strict: bản web không cần cookie ở
# lần mở trang từ liên kết nơi khác (trang /lam-viec/ không cần đăng nhập, lời gọi API sau đó cùng tên miền nên có cookie) — Lax không
# thêm được gì mà mở thêm yêu cầu GET từ trang lạ.
NAME_COOKIE = '__Host-banin_phien'
_COOKIE_ATTRS = 'Path=/; Secure; HttpOnly; SameSite=Strict'
COOKIE_CLEAR = f'{NAME_COOKIE}=; {_COOKIE_ATTRS}; Max-Age=0'
LOGOUT_ROUTE = ('POST', '/api/v1/dang-xuat')


def session_cookie(value, seconds=None):
    """Giá trị Set-Cookie giữ chuỗi phiên. seconds=None: cookie của phiên trình duyệt (đóng trình duyệt là mất — phiên điện thoại ghép mã)."""
    return f'{NAME_COOKIE}={value}; {_COOKIE_ATTRS}' + (f'; Max-Age={seconds}' if seconds else '')


def cookie_of(headers):
    """Cookie phiên trong header Cookie (None: không có) — như request.cookies của Starlette: header Cookie đầu tiên, tách theo ';',
    tên trùng thì lấy lần cuối."""
    return cookie_parser(headers.get('cookie', '')).get(NAME_COOKIE)


def same_origin(headers):
    """Yêu cầu do chính trang của máy chủ gửi (chống CSRF cho yêu cầu đi bằng cookie): có Sec-Fetch-Site (mọi trình duyệt từ 2023) thì
    phải là `same-origin`; không có thì Origin phải trùng Host (`scheme://host[:cổng]`). Không có cả hai → không nhận."""
    sfs = headers.get('sec-fetch-site')
    if sfs is not None:
        return sfs.strip().lower() == 'same-origin'
    origin, host = headers.get('origin'), headers.get('host')
    if not origin or not host:
        return False
    _, sep, rest = origin.partition('://')
    return bool(sep) and rest.strip().lower() == host.strip().lower()


def real_ip(scope, headers=None):
    """IP của máy khách: kết nối từ proxy tin được (Caddy trên máy) thì lấy phần tử cuối X-Forwarded-For, không thì IP kết nối."""
    ip = (scope.get('client') or ('?', 0))[0]
    if ip in INFO_PROXY:
        xff = (headers or Headers(scope=scope)).get('x-forwarded-for', '')
        last = xff.rsplit(',', 1)[-1].strip()
        if last:
            return last
    return ip


def collect(session, route, ip, number_time=NUMBER_TIME, of_number=OF_NUMBER_SECONDS):
    """Ghi một lần cho (tuyến, IP) → 0 khi được; quá giới hạn → số giây phải chờ (> 0), lần này không được ghi. Cửa sổ trượt: dòng của
    (tuyến, IP) giữ thời điểm các lần trong `cua_so` giây gần nhất, khóa dòng (FOR UPDATE) tới hết giao dịch — hai lần cùng lúc ở hai
    tiến trình không cùng lọt quá `so_lan`. Dòng đã ra khỏi cửa sổ không dọn ở đây (don)."""
    table = MODELS.LoginRateLimit
    key = (table.tuyen == route, table.ip == ip)
    # dòng vừa bị lượt dọn của tiến trình khác xóa (FOR UPDATE thấy trống sau khi chờ) thì tạo lại
    while (row := session.execute(select(table.lan, _DB_NOW).where(*key).with_for_update()).first()) is None:
        session.execute(insert(table).values(tuyen=route, ip=ip, luc=_DB_NOW).on_conflict_do_nothing())
    cutoff = row[1] - timedelta(seconds=of_number)
    attempts = [t for t in row[0] if t > cutoff]
    wait = (attempts[0] - cutoff).total_seconds() if len(attempts) >= number_time else 0
    if not wait:
        attempts.append(row[1])
    session.execute(update(table).where(*key).values(lan=attempts, luc=attempts[-1]))
    return wait


def clean(session, of_number=OF_NUMBER_SECONDS):
    """Xóa các dòng có lần cuối đã ra khỏi cửa sổ — theo chỉ mục trên luc; SKIP LOCKED: không chờ dòng đang có lần đếm giữ."""
    table = MODELS.LoginRateLimit
    session.execute(delete(table).where(tuple_(table.tuyen, table.ip).in_(
        select(table.tuyen, table.ip).where(table.luc <= _DB_NOW - timedelta(seconds=of_number)).with_for_update(skip_locked=True)))
        .execution_options(synchronize_session=False))


def _count_error(e):
    """Lỗi CSDL lúc đếm → ApiError 503 như tuyến thường: bể hết chỗ / chờ khóa dòng quá COUNT_LOCK_TIMEOUT = bận; còn lại = chưa tới được CSDL."""
    if isinstance(e, PoolTimeout) or (isinstance(e, OperationalError) and getattr(e.orig, 'sqlstate', None) == '55P03'):
        return overloaded()
    return ApiError(503, DB_ERROR, 'Máy chủ chưa tới được cơ sở dữ liệu — đợi vài giây rồi thử lại.', thu_lai_sau=RETRY_AFTER_SECONDS)


async def _send_json(send, status, body, extra=()):
    # separators gọn như serde_json của cửa Rust: thân lỗi lớp ngoài (413/429/503) trùng từng byte hai bản
    payload = json.dumps(body, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
    await send({'type': 'http.response.start', 'status': status,
                'headers': [(b'content-type', b'application/json'), (b'content-length', str(len(payload)).encode()),
                            (b'x-content-type-options', b'nosniff'), (b'referrer-policy', b'same-origin'),
                            (b'cross-origin-opener-policy', COOP.encode()), (b'cross-origin-resource-policy', CORP.encode()),
                            (b'cache-control', b'no-store'), *extra]})
    await send({'type': 'http.response.body', 'body': payload})


def _too_large(limit):
    return {'loi': f'Yêu cầu quá lớn (tối đa {limit // (1024 * 1024)} MB).', 'ma': 'qua_lon'}


class SecurityLayer:
    def __init__(self, app):
        self.app = app
        self._count_gate = csdl.Gate(COUNT_SLOTS, COUNT_WAIT_SECONDS)
        self._blocked = {}                     # (tuyến, IP) → time.monotonic() lúc hết bị chặn; chỉ dùng trên vòng sự kiện
        self._large_bodies = 0                  # số thân lớn đang giữ chỗ (SO_THAN_LON); chỉ đụng trên vòng sự kiện
        self._cleaned_at = float('-inf')

    def _still_blocked(self, key):
        """Số giây (tuyến, IP) còn bị chặn theo lần CSDL trả lời gần nhất; 0 = phải hỏi CSDL."""
        expires = self._blocked.get(key)
        if expires is None:
            return 0
        remaining = expires - time.monotonic()
        if remaining <= 0:
            del self._blocked[key]
            return 0
        return remaining

    def _remember_block(self, key, wait):
        now = time.monotonic()
        if len(self._blocked) >= CAP_CACHE_BLOCK:
            for k in [k for k, expires in self._blocked.items() if expires <= now]:
                del self._blocked[k]
            while len(self._blocked) >= CAP_CACHE_BLOCK:
                del self._blocked[next(iter(self._blocked))]          # dict giữ thứ tự thêm: khóa nhớ lâu nhất
        self._blocked.pop(key, None)
        self._blocked[key] = now + wait

    def _count_once(self, factory, route, ip):
        now = time.monotonic()
        do_cleanup = now - self._cleaned_at >= CLEANUP_INTERVAL_SECONDS
        if do_cleanup:
            self._cleaned_at = now
        with factory.begin() as session:
            session.execute(text("SELECT set_config('lock_timeout', :v, true)"), {'v': COUNT_LOCK_TIMEOUT})
            wait = collect(session, route, ip)
            if do_cleanup:
                clean(session)
        return wait

    async def _count(self, state, route, ip):
        """Một lần đếm: chỗ của cổng riêng (hết hạn chờ → ApiError 503 `qua_tai`), rồi một giao dịch ngắn trong nhóm luồng."""
        release = await self._count_gate.enter(f'đếm POST {route}')
        try:
            return await run_in_threadpool(self._count_once, state.session_factory, route, ip)
        except SQLAlchemyError as e:
            logger.warning('không đếm được lần đăng nhập · POST %s · %s', route, type(getattr(e, 'orig', None) or e).__name__)
            raise _count_error(e) from None
        finally:
            release()

    async def __call__(self, scope, receive, send):
        if scope['type'] != 'http':
            return await self.app(scope, receive, send)
        headers = Headers(scope=scope)
        path = scope['path']

        if (scope['method'], path) in RATE_LIMITED_ROUTES:
            ip = real_ip(scope, headers)
            wait = self._still_blocked((path, ip))
            if not wait:
                try:
                    wait = await self._count(scope['app'].state, path, ip)
                except ApiError as e:                                 # cổng đếm đầy, chờ khóa quá hạn, mất CSDL: 503 như mọi tuyến
                    return await _send_json(send, e.status, e.body(), [(b'retry-after', str(e.detail['thu_lai_sau']).encode())])
                if wait:
                    self._remember_block((path, ip), wait)
            if wait:
                logger.warning('quá giới hạn tần suất · %s %s · IP %s', scope['method'], path, ip)
                seconds = max(1, math.ceil(wait))
                return await _send_json(send, 429, {'loi': f'Thử quá nhiều lần — đợi {seconds} giây rồi thử lại.', 'ma': 'qua_nhieu_lan'},
                                       [(b'retry-after', str(seconds).encode())])

        has_cookie = cookie_of(headers) is not None
        limit = body_limit(scope['method'], path, 'authorization' in headers or has_cookie)
        clear_cookie = (scope['method'], path) == LOGOUT_ROUTE and has_cookie and same_origin(headers)
        length = declared_length(headers)   # dạng lạ → None: đếm byte thực như chunked, không lọt trần (#1029)
        if length is not None and length > limit:
            return await _send_json(send, 413, _too_large(limit))

        held = False                     # thân lớn đã giữ một chỗ SO_THAN_LON chưa (nhả ở finally)

        def claim_slot():
            nonlocal held
            if held:
                return True
            if self._large_bodies >= NUMBER_BODY_BIG:
                return False
            self._large_bodies += 1
            held = True
            return True

        if length is not None and length > CAP_NO_SIGN_IN and not claim_slot():
            return await _send_json(send, 503, overloaded().body(), [(b'retry-after', str(RETRY_AFTER_SECONDS).encode())])

        read_bytes, too_big, sent, no_slot = 0, False, False, False
        new_session = scope[NEW_SESSION_KEY] = []

        async def receive_message():
            nonlocal read_bytes, too_big, no_slot
            message = await receive()
            if message['type'] == 'http.request' and length is None:
                read_bytes += len(message.get('body', b''))
                if read_bytes > limit:
                    too_big = True
                    return {'type': 'http.disconnect'}     # tuyến thôi đọc; trả lời của nó bị thay bằng 413 ở gui()
                if read_bytes > CAP_NO_SIGN_IN and not claim_slot():
                    no_slot = True
                    return {'type': 'http.disconnect'}     # như trên, trả lời bị thay bằng 503 ở gui()
            return message

        async def send_message(message):
            nonlocal sent
            if too_big or no_slot:
                if not sent:
                    sent = True
                    if too_big:
                        await _send_json(send, 413, _too_large(limit))
                    else:
                        await _send_json(send, 503, overloaded().body(), [(b'retry-after', str(RETRY_AFTER_SECONDS).encode())])
                return
            if message['type'] == 'http.response.start':
                sent = True
                message['headers'] = list(message.get('headers') or ())
                h = MutableHeaders(scope=message)
                h.setdefault('X-Content-Type-Options', 'nosniff')
                h.setdefault('Referrer-Policy', 'same-origin')
                h.setdefault('Cross-Origin-Opener-Policy', COOP)
                h.setdefault('Cross-Origin-Resource-Policy', CORP)
                if h.get('content-type', '').startswith('application/json'):
                    h.setdefault('Cache-Control', 'no-store')
                if new_session or clear_cookie:
                    for name, value in (new_session[-1] if new_session else [('set-cookie', COOKIE_CLEAR)]):
                        h.append(name, value)
                    h['Cache-Control'] = 'no-store'
                kind = h.get('content-type', '').lower()
                if kind.startswith('text/html') and 'content-security-policy' not in h:
                    h['Content-Security-Policy'] = CSP_WEB
                    h.setdefault('Permissions-Policy', PERMISSIONS_WEB)
                elif kind.startswith('image/') and 'content-security-policy' not in h:
                    h['Content-Security-Policy'] = CSP_IMAGE
            await send(message)

        try:
            await self.app(scope, receive_message, send_message)
        except Exception:
            if not (too_big or no_slot):
                raise
        finally:
            if held:
                self._large_bodies -= 1
        if (too_big or no_slot) and not sent:
            if too_big:
                await _send_json(send, 413, _too_large(limit))
            else:
                await _send_json(send, 503, overloaded().body(), [(b'retry-after', str(RETRY_AFTER_SECONDS).encode())])
