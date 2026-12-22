"""GET / — trang đầu của máy chủ trung tâm khi mở tên miền bằng trình duyệt: nút tải app Windows và APK Bá Nin Quét (Android).
Không cần đăng nhập (bộ cài không chứa dữ liệu của ai — docs/may-chu-trung-tam.md mục 5k). Trang chỉ ghi số bản đang phát, không lộ
gì khác của máy chủ. Nút chính Vào làm việc (bản web /lam-viec/ — routers/web.py) chỉ có khi có bản dựng và đã cấu hình client đăng
nhập web; mở bằng tên của app khi đã đặt TRUNG_TAM_WEB_GOC → chuyển sang tên của bản web. Dưới ba nút là mục ngắn nói mỗi nút dùng khi
nào (GĐ9-4). HTML ở trung_tam/trang_dau.html, không có JavaScript; CSP chặn mọi thứ ngoài CSS viết trong trang."""

from html import escape
from pathlib import Path
from string import Template

from fastapi import APIRouter
from fastapi.responses import HTMLResponse
from starlette.requests import Request

from trung_tam.routers.ban_app import NEN_ANDROID, NEN_WINDOWS, doc_ban
from trung_tam.routers.web import GOC_WEB, chuyen_goc_web, co_ban_web

router = APIRouter()
TEMPLATE = Template((Path(__file__).resolve().parents[1] / 'trang_dau.html').read_text(encoding='utf-8'))
CSP = "default-src 'none'; style-src 'unsafe-inline'; img-src data:; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
# Dòng giải thích nút Vào làm việc trong mục "dùng cái nào" dưới ba nút — chỉ khi có bản web (cùng điều kiện với nút).
WEB_ITEM = ('<li><b>Vào làm việc</b>: làm ngay trên trình duyệt, không cài gì. Đăng nhập bằng Gmail đã được quản trị viên cấp quyền; '
            'máy nhớ đăng nhập, bỏ không dùng quá 7 ngày hoặc bấm Đăng xuất mới phải đăng nhập lại.</li>')


def _button(request, platform, label, kind, css_class=''):
    """Nút tải bản đang phát của một nền; chưa phát hành → nút mờ không bấm được."""
    release = doc_ban(request, platform)
    if not release:
        return f'<span class="nut tat"><b>{label}</b><span class="ban">Chưa phát hành</span></span>'
    version = escape(str(release[0]['ban']))
    return (f'<a class="nut {css_class}" href="/api/v1/ban-app/{platform}/bo-cai"><b>{label}</b>'
            f'<span class="ban">Bản {version} · {kind}</span></a>')


@router.api_route('/', methods=['GET', 'HEAD'], include_in_schema=False)
def trang_dau(request: Request):
    if not request.url.query and (redirect := chuyen_goc_web(request)):
        return redirect                                    # tên của app (app.banin.id.vn) → tên của bản web; liên kết /?ghep= giữ nguyên
    has_web = co_ban_web(request)
    if has_web:
        web_button = f'<a class="nut chinh" href="{GOC_WEB}"><b>Vào làm việc</b><span class="ban">Đăng nhập bằng Gmail</span></a>'
    else:
        web_button = '<span class="nut tat"><b>Bản web</b><span class="ban">Sắp có</span></span>'
    html = TEMPLATE.substitute(nut_web=web_button, dong_web=WEB_ITEM if has_web else '', nut_windows=_button(request, NEN_WINDOWS, 'Tải app Windows', '.exe', '' if has_web else 'chinh'),
                          nut_android=_button(request, NEN_ANDROID, 'Tải Bá Nin Quét (Android)', '.apk'))
    return HTMLResponse(html, headers={'Content-Security-Policy': CSP, 'X-Content-Type-Options': 'nosniff',
                                       'Referrer-Policy': 'no-referrer', 'Cache-Control': 'no-cache'})
