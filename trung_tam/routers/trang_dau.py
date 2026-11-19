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
MAU = Template((Path(__file__).resolve().parents[1] / 'trang_dau.html').read_text(encoding='utf-8'))
CSP = "default-src 'none'; style-src 'unsafe-inline'; img-src data:; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
# Dòng giải thích nút Vào làm việc trong mục "dùng cái nào" dưới ba nút — chỉ khi có bản web (cùng điều kiện với nút).
DONG_WEB = ('<li><b>Vào làm việc</b>: làm ngay trên trình duyệt, không cài gì. Đăng nhập bằng Gmail đã được quản trị viên cấp quyền; '
            'máy nhớ đăng nhập, bỏ không dùng quá 7 ngày hoặc bấm Đăng xuất mới phải đăng nhập lại.</li>')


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
    if not request.url.query and (chuyen := chuyen_goc_web(request)):
        return chuyen                                    # tên của app (app.banin.id.vn) → tên của bản web; liên kết /?ghep= giữ nguyên
    co_web = co_ban_web(request)
    if co_web:
        nut_web = f'<a class="nut chinh" href="{GOC_WEB}"><b>Vào làm việc</b><span class="ban">Đăng nhập bằng Gmail</span></a>'
    else:
        nut_web = '<span class="nut tat"><b>Bản web</b><span class="ban">Sắp có</span></span>'
    html = MAU.substitute(nut_web=nut_web, dong_web=DONG_WEB if co_web else '', nut_windows=_nut(request, NEN_WINDOWS, 'Tải app Windows', '.exe', '' if co_web else 'chinh'),
                          nut_android=_nut(request, NEN_ANDROID, 'Tải Bá Nin Quét (Android)', '.apk'))
    return HTMLResponse(html, headers={'Content-Security-Policy': CSP, 'X-Content-Type-Options': 'nosniff',
                                       'Referrer-Policy': 'no-referrer', 'Cache-Control': 'no-cache'})
