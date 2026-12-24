"""Bản web (GĐ9 — docs/ban-web.md): giao diện Vue (ui/web/dist, cùng bản dựng máy chủ giao diện 8501 dùng) phục vụ ở /lam-viec/ của
máy chủ trung tâm — mở trình duyệt, đăng nhập Google, làm thẳng trên máy chủ này, không cài app. Không cần đăng nhập để tải trang (trang
không chứa dữ liệu; mọi dữ liệu qua /api/v1 có kiểm phiên như app).

GET /lam-viec                  → 307 /lam-viec/
GET /lam-viec/{đường dẫn}      tệp trong bản dựng; đường không có tệp (đường của router trang: /lam-viec/ra_soat_ocr…) → index.html với
                               <base href="/lam-viec/"> (bản dựng dùng base './' + <base href="/">); assets/* không có → tìm trong bản
                               dựng của bản trước (web_dist_cu), không có nữa → 404
GET /api/v1/web/cau-hinh       {google_client_id} — client OAuth Web cho nút Đăng nhập bằng Google ('' = chưa bật đăng nhập web)
GET /api/v1/web/ban            {ban_web} — mã bản dựng đang phục vụ ('' = chưa có bản dựng); không cần đăng nhập, không chạm CSDL

Tên miền (16/11/2026, người dùng: "bản web chắc để là https://banin.id.vn thôi nhỉ"): bản web ở tên gốc (TRUNG_TAM_WEB_GOC); tên của
app (app.banin.id.vn) cùng máy chủ chỉ để app gọi API — mở / hay /lam-viec/ bằng tên đó thì 307 sang TRUNG_TAM_WEB_GOC cùng đường dẫn
(chuyen_goc_web). Đăng nhập Google chỉ chạy ở nguồn gốc đã khai trong Google Cloud Console nên trang không được ở hai tên.

Header: index.html có CSP chặt (script chỉ của trang + thư viện đăng nhập của Google), no-cache; assets/* (tên có băm) cache lâu;
mọi tệp nosniff. Đường dẫn ra ngoài thư mục bản dựng (.., đường tuyệt đối) → 404 như tệp không có.

Đưa bản mới lên (16/11/2026): tên tệp assets/* đổi theo băm, tab đang mở từ bản trước (index cũ trong bộ nhớ) xin chunk của trang theo tên
cũ → 404, trang thiếu CSS / JS vỡ bố cục (người dùng gặp ở Nhập đơn sau khi đưa 5bccdda8 lên). Hai lớp chặn: máy chủ còn phục vụ assets/*
của bản trước (web_dist_cu — /opt/banin/cu giữ tới lần cập nhật sau); trang gặp lỗi tải chunk thì tự tải lại một lần
(ui/web/src/api/tai-lai-chunk.ts).

Báo có bản mới (18/11/2026): tab mở từ trước lúc đưa lên vẫn chạy giao diện cũ trên API mới (người dùng gặp: bấm đơn chỉ ra PDF, không
nạp form) — chunk mới chưa từng được tải nên lớp tải lại khi chunk lỗi không bắt được. Máy chủ đưa MÃ BẢN DỰNG (ma_ban_web: 12 ký tự đầu
dau_nguon.txt của bản dựng, không có thì băm index.html) ở ba chỗ: thẻ <meta name="banin-ban-web"> chèn vào index.html (mã của chính
trang đang chạy), header X-BaNin-Ban-Web trên mọi trả lời /api/v1/* (GanMaBanWeb, gắn ở trung_tam/ung_dung.py) và GET /api/v1/web/ban
(tab hỏi khi được hiện lại / định kỳ). Trang so hai mã — khác thì hiện "Có bản mới — Tải lại" (ui/web/src/api/ban-web.ts)."""

import hashlib
import html
import re
from functools import lru_cache
from pathlib import Path

from fastapi import APIRouter
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse
from starlette.requests import Request

from trung_tam.bao_mat import CSP_WEB, PERMISSIONS_WEB
from trung_tam.loi import KHONG_CO, LoiApi

router = APIRouter()
GOC_WEB = '/lam-viec/'
BASE_DUNG = '<base href="/">'
CSP = CSP_WEB                                                # một nguồn CSP cho bản web: trung_tam/bao_mat.py (GĐ9-4)
HEADER_CHUNG = {'X-Content-Type-Options': 'nosniff', 'Referrer-Policy': 'same-origin'}
HEADER_TRANG = {**HEADER_CHUNG, 'Content-Security-Policy': CSP, 'Cache-Control': 'no-cache', 'X-Robots-Tag': 'noindex',
                'Permissions-Policy': PERMISSIONS_WEB}
CHUA_CO = 'Bản web chưa có trên máy chủ này.'
META_BAN = 'banin-ban-web'                                   # <meta name> mang mã bản dựng trong index.html (ui/web/src/api/ban-web.ts)
HEADER_BAN = 'X-BaNin-Ban-Web'
DAU_NGUON = 'dau_nguon.txt'                                  # npm run build ghi (ui/web/vite.config.ts, plugin gtdd-dau-nguon)


def thu_muc_dung(request):
    """Thư mục bản dựng (đã resolve) có index.html → None khi chưa có."""
    goc = Path(request.app.state.cau_hinh.web_dist or '')
    try:
        goc = goc.resolve()
    except OSError:
        return None
    return goc if (goc / 'index.html').is_file() else None


def chuyen_goc_web(request):
    """Đang mở bằng tên khác TRUNG_TAM_WEB_GOC → RedirectResponse 307 sang đó (giữ đường dẫn + truy vấn); không cần chuyển → None."""
    goc = request.app.state.cau_hinh.web_goc
    if not goc or f'{request.url.scheme}://{request.url.netloc}' == goc:
        return None
    dich = goc + request.url.path + (f'?{request.url.query}' if request.url.query else '')
    return RedirectResponse(dich, status_code=307)


def co_ban_web(request):
    """Trang đầu hiện nút Mở bản web khi có bản dựng và đã cấu hình client đăng nhập web."""
    return bool(thu_muc_dung(request) and request.app.state.cau_hinh.google_web_client_id)


def ma_ban_web(cau_hinh):
    """Mã bản dựng đang phục vụ: 12 ký tự đầu dau_nguon.txt, không có thì 12 ký tự đầu SHA-256 của index.html; chưa có bản dựng → ''.
    Nhớ theo thời điểm sửa của hai tệp (đưa bản mới lên thay thư mục bản dựng → mã mới ngay, không cần khởi động lại)."""
    goc = Path(cau_hinh.web_dist or '')
    try:
        dau = goc / DAU_NGUON
        return _ma_ban(str(goc), (goc / 'index.html').stat().st_mtime_ns, dau.stat().st_mtime_ns if dau.is_file() else 0)
    except OSError:
        return ''


@lru_cache(maxsize=8)
def _ma_ban(goc, _moc_index, moc_dau):
    goc = Path(goc)
    try:
        ma = (goc / DAU_NGUON).read_text(encoding='utf-8').strip()[:12] if moc_dau else ''
        if re.fullmatch(r'[0-9A-Za-z]+', ma):                # đi vào header + thuộc tính HTML: chỉ nhận chữ số / chữ
            return ma
        return hashlib.sha256((goc / 'index.html').read_bytes()).hexdigest()[:12]
    except OSError:
        return ''


class GanMaBanWeb:
    """Middleware ASGI: trả lời của /api/v1/* mang header X-BaNin-Ban-Web = mã bản dựng đang phục vụ (không có bản dựng thì không
    gắn). ASGI thuần (không BaseHTTPMiddleware) để luồng sự kiện /api/v1/su-kien vẫn đẩy từng khối."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope['type'] != 'http' or not scope['path'].startswith('/api/v1/'):
            return await self.app(scope, receive, send)
        ma = ma_ban_web(scope['app'].state.cau_hinh)

        async def gui(tin):
            if ma and tin['type'] == 'http.response.start':
                tin['headers'] = [*(tin.get('headers') or ()), (HEADER_BAN.lower().encode(), ma.encode())]
            await send(tin)

        await self.app(scope, receive, gui)


def _trang(goc, request):
    noi_dung = (goc / 'index.html').read_text(encoding='utf-8')
    if BASE_DUNG not in noi_dung:
        raise LoiApi(404, KHONG_CO, CHUA_CO)                 # bản dựng cũ (base '/'): không chạy được dưới /lam-viec/
    dau = f'<base href="{GOC_WEB}">'
    if ma := ma_ban_web(request.app.state.cau_hinh):
        dau += f'<meta name="{META_BAN}" content="{html.escape(ma, quote=True)}">'  # mã của chính trang này; ma đã lọc [0-9A-Za-z] ở _ma_ban, escape thêm cho chắc  # nosemgrep: python.django.security.injection.raw-html-format.raw-html-format
    return HTMLResponse(noi_dung.replace(BASE_DUNG, dau, 1), headers=HEADER_TRANG)


@router.api_route('/lam-viec', methods=['GET', 'HEAD'], include_in_schema=False)
def vao_web(request: Request):
    return chuyen_goc_web(request) or RedirectResponse(GOC_WEB, status_code=307)


@router.api_route('/lam-viec/{duong:path}', methods=['GET', 'HEAD'], include_in_schema=False)
def tep_web(duong: str, request: Request):
    if chuyen := chuyen_goc_web(request):
        return chuyen
    goc = thu_muc_dung(request)
    if goc is None:
        raise LoiApi(404, KHONG_CO, CHUA_CO)
    if duong in ('', 'index.html'):
        return _trang(goc, request)
    try:
        tep = (goc / duong).resolve()
    except (OSError, ValueError):
        tep = None
    if tep is not None and tep.is_relative_to(goc) and tep.is_file():
        bo_dem = 'public, max-age=31536000, immutable' if tep.parent == goc / 'assets' else 'no-cache'
        return FileResponse(tep, headers={**HEADER_CHUNG, 'Cache-Control': bo_dem})
    if duong.startswith('assets/') and (cu := _tep_ban_truoc(request, duong)):
        return FileResponse(cu, headers={**HEADER_CHUNG, 'Cache-Control': 'public, max-age=31536000, immutable'})
    if duong.startswith('assets/') or '.' in duong.rsplit('/', 1)[-1]:
        raise LoiApi(404, KHONG_CO, 'Không có tệp này trong bản web.')
    return _trang(goc, request)                              # đường của router trang (ra_soat_ocr, quan_tri/tt_nguoi…)


def _tep_ban_truoc(request, duong):
    """assets/<tệp> trong bản dựng của bản trước (web_dist_cu) → Path; không có / ra ngoài thư mục assets của nó → None."""
    try:
        goc = (Path(request.app.state.cau_hinh.web_dist_cu or '') / 'assets').resolve()
        tep = (goc.parent / duong).resolve()
    except (OSError, ValueError):
        return None
    return tep if request.app.state.cau_hinh.web_dist_cu and tep.parent == goc and tep.is_file() else None


@router.get('/api/v1/web/cau-hinh')
def cau_hinh_web(request: Request):
    return {'google_client_id': request.app.state.cau_hinh.google_web_client_id or ''}


@router.get('/api/v1/web/ban')
def ban_web(request: Request):
    return {'ban_web': ma_ban_web(request.app.state.cau_hinh)}
