"""GET / — trang đầu của máy chủ trung tâm khi mở tên miền bằng trình duyệt: nút tải app Windows và APK Bá Nin Quét (Android).
Không cần đăng nhập (bộ cài không chứa dữ liệu của ai — docs/may-chu-trung-tam.md mục 5k). Trang chỉ ghi số bản đang phát, không lộ
gì khác của máy chủ. Nút chính Vào làm việc (bản web /lam-viec/ — routers/web.py) chỉ có khi có bản dựng và đã cấu hình client đăng
nhập web; mở bằng tên của app khi đã đặt TRUNG_TAM_WEB_GOC → chuyển sang tên của bản web. Dưới ba nút là mục ngắn nói mỗi nút dùng khi
nào (GĐ9-4). HTML ở trung_tam/trang_dau.html, không có JavaScript; CSP chặn mọi thứ ngoài CSS viết trong trang.
Ngôn ngữ vi/en (#1046 đợt 149): ?lang=vi|en thắng, không có thì theo Accept-Language (en khi trình duyệt ưu tiên
English trước tiếng Việt), mặc định tiếng Việt nguyên văn; nút VI/EN trên trang đổi qua ?lang=."""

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
# Chữ trang đầu vi/en (#1046 đợt 149) — tiếng Việt là bản gốc nguyên văn như trước; khóa td.* như quy ước khóa web.
TEXTS = {
    'vi': {
        'phu': 'Hồ sơ đất đai', 'vao_lam_viec': 'Vào làm việc', 'dang_nhap_gmail': 'Đăng nhập bằng Gmail',
        'ban_web': 'Bản web', 'sap_co': 'Sắp có', 'tai_windows': 'Tải app Windows',
        'tai_android': 'Tải Bá Nin Quét (Android)', 'chua_phat_hanh': 'Chưa phát hành', 'ban': 'Bản {ban}',
        'dong_web': ('<li><b>Vào làm việc</b>: làm ngay trên trình duyệt, không cài gì. Đăng nhập bằng Gmail đã được quản trị viên cấp quyền; '
                     'máy nhớ đăng nhập, bỏ không dùng quá 7 ngày hoặc bấm Đăng xuất mới phải đăng nhập lại.</li>'),
        'dong_windows': '<li><b>App Windows</b>: các trang làm việc trong một cửa sổ riêng trên máy tính — giữ đăng nhập giữa các lần mở, tự báo khi có bản mới.</li>',
        'dong_android': '<li><b>Bá Nin Quét</b>: chụp hồ sơ, CCCD và chữ ký bằng điện thoại Android. Mở tệp .apk trên điện thoại để cài; máy hỏi thì cho phép cài từ trình duyệt.</li>',
    },
    'en': {
        'phu': 'Land records', 'vao_lam_viec': 'Open workspace', 'dang_nhap_gmail': 'Sign in with Gmail',
        'ban_web': 'Web app', 'sap_co': 'Coming soon', 'tai_windows': 'Download Windows app',
        'tai_android': 'Download Bá Nin Scan (Android)', 'chua_phat_hanh': 'Not released yet', 'ban': 'Version {ban}',
        'dong_web': ('<li><b>Open workspace</b>: work right in the browser, nothing to install. Sign in with a Gmail account '
                     'granted access by an administrator; this device stays signed in until 7 days without use or you sign out.</li>'),
        'dong_windows': '<li><b>Windows app</b>: the workspace pages in their own window on your computer — stays signed in between launches and tells you when a new version is out.</li>',
        'dong_android': '<li><b>Bá Nin Scan</b>: photograph records, ID cards and signatures with an Android phone. Open the .apk file on the phone to install; allow installation from the browser if asked.</li>',
    },
}


def ngon_ngu(request) -> str:
    """Ngôn ngữ trang đầu: ?lang=vi|en thắng; không có thì Accept-Language — en chỉ khi English đứng trước tiếng Việt."""
    lang = request.query_params.get('lang')
    if lang in TEXTS:
        return lang
    accept = request.headers.get('accept-language', '').lower()
    vi, en = accept.find('vi'), accept.find('en')
    return 'en' if en >= 0 and (vi < 0 or en < vi) else 'vi'


def _button(request, platform, label, kind, texts, css_class=''):
    """Nút tải bản đang phát của một nền; chưa phát hành → nút mờ không bấm được."""
    release = doc_ban(request, platform)
    if not release:
        return f'<span class="nut tat"><b>{label}</b><span class="ban">{texts["chua_phat_hanh"]}</span></span>'
    version = escape(str(release[0]['ban']))
    return (f'<a class="nut {css_class}" href="/api/v1/ban-app/{platform}/bo-cai"><b>{label}</b>'
            f'<span class="ban">{texts["ban"].format(ban=version)} · {kind}</span></a>')


@router.api_route('/', methods=['GET', 'HEAD'], include_in_schema=False)
def trang_dau(request: Request):
    if not request.url.query and (redirect := chuyen_goc_web(request)):
        return redirect                                    # tên của app (app.banin.id.vn) → tên của bản web; liên kết /?ghep= giữ nguyên
    lang = ngon_ngu(request)
    texts = TEXTS[lang]
    has_web = co_ban_web(request)
    if has_web:
        web_button = f'<a class="nut chinh" href="{GOC_WEB}"><b>{texts["vao_lam_viec"]}</b><span class="ban">{texts["dang_nhap_gmail"]}</span></a>'
    else:
        web_button = f'<span class="nut tat"><b>{texts["ban_web"]}</b><span class="ban">{texts["sap_co"]}</span></span>'
    html = TEMPLATE.substitute(lang=lang, dang_vi='dang' if lang == 'vi' else '', dang_en='dang' if lang == 'en' else '', phu=texts['phu'], nut_web=web_button, dong_web=texts['dong_web'] if has_web else '',
                               dong_windows=texts['dong_windows'], dong_android=texts['dong_android'],
                               nut_windows=_button(request, NEN_WINDOWS, texts['tai_windows'], '.exe', texts, '' if has_web else 'chinh'),
                               nut_android=_button(request, NEN_ANDROID, texts['tai_android'], '.apk', texts))
    return HTMLResponse(html, headers={'Content-Security-Policy': CSP, 'X-Content-Type-Options': 'nosniff',
                                       'Referrer-Policy': 'no-referrer', 'Cache-Control': 'no-cache'})
