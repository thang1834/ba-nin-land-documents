"""GET / — trang đầu của máy chủ trung tâm khi mở tên miền bằng trình duyệt: nút tải app Windows và APK Bá Nin Quét (Android).
Không cần đăng nhập (bộ cài không chứa dữ liệu của ai — docs/may-chu-trung-tam.md mục 5k). Trang chỉ ghi số bản đang phát, không lộ
gì khác của máy chủ. HTML ở trung_tam/trang_dau.html, không có JavaScript; CSP chặn mọi thứ ngoài CSS viết trong trang."""

from html import escape
from pathlib import Path
from string import Template

from fastapi import APIRouter
from fastapi.responses import HTMLResponse
from starlette.requests import Request

from trung_tam.routers.ban_app import NEN_ANDROID, NEN_WINDOWS, doc_ban

router = APIRouter()
MAU = Template((Path(__file__).resolve().parents[1] / 'trang_dau.html').read_text(encoding='utf-8'))
CSP = "default-src 'none'; style-src 'unsafe-inline'; img-src data:; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"


def _nut(request, nen, ten, kieu, lop=''):
    """Nút tải bản đang phát của một nền; chưa phát hành → nút mờ không bấm được."""
    co = doc_ban(request, nen)
    if not co:
        return f'<span class="nut tat"><b>{ten}</b><span class="ban">Chưa phát hành</span></span>'
    ban = escape(str(co[0]['ban']))
    return (f'<a class="nut {lop}" href="/api/v1/ban-app/{nen}/bo-cai"><b>{ten}</b>'
            f'<span class="ban">Bản {ban} · {kieu}</span></a>')


@router.api_route('/', methods=['GET', 'HEAD'], include_in_schema=False)
def trang_dau(request: Request):
    html = MAU.substitute(nut_windows=_nut(request, NEN_WINDOWS, 'Tải app Windows', '.exe', 'chinh'),
                          nut_android=_nut(request, NEN_ANDROID, 'Tải Bá Nin Quét (Android)', '.apk'))
    return HTMLResponse(html, headers={'Content-Security-Policy': CSP, 'X-Content-Type-Options': 'nosniff',
                                       'Referrer-Policy': 'no-referrer', 'Cache-Control': 'no-cache'})
