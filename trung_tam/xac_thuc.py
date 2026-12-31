"""Danh tính và quyền của máy chủ trung tâm.

Đăng nhập: app (Tauri / điện thoại) tự làm OAuth Google + PKCE, gửi ID token lên POST /api/v1/dang-nhap/google; máy chủ kiểm chữ ký,
hạn, audience (client ID của app, cau_hinh.google_client_ids) và email đã xác minh — rồi email phải có sẵn trong `nguoi_dung`, chưa
khóa (không tự đăng ký: admin thêm người). Máy chủ cấp một chuỗi phiên ngẫu nhiên 32 byte, CSDL chỉ giữ sha256 của nó, gắn với một
`thiet_bi`; app, máy thợ, Bá Nin Quét, lệnh day_len gửi lại qua header `Authorization: Bearer <phiên>` (không tự gửi theo trình duyệt →
không cần chống CSRF). Bản web trong trình duyệt (BM-8 bước hai, 01/12/2026) đăng nhập với `cookie: true`: chuỗi về bằng cookie HttpOnly
(bao_mat.TEN_COOKIE — script của trang không đọc được), không nằm trong thân trả lời; yêu cầu sau đi bằng cookie đó. Có cả header lẫn
cookie thì dùng header. Yêu cầu ghi (không phải GET / HEAD / OPTIONS) đi bằng cookie phải từ chính trang của máy chủ (bao_mat.cung_nguon:
Sec-Fetch-Site / Origin) — không thì 403 khac_nguon, trước khi tìm phiên. Phiên web cũ giữ chuỗi trong localStorage (trước 01/12/2026) vẫn
dùng header tới khi hết hạn, hoặc tới khi giao diện mới đổi sang cookie (POST /api/v1/phien-web/cookie — doi_sang_cookie).

Mỗi yêu cầu (nguoi_hien_tai): phiên chưa đăng xuất, chưa hết hạn, thiết bị chưa bị thu hồi, người chưa bị khóa — kiểm lại từ CSDL mỗi
lần, nên thu hồi thiết bị / khóa người có hiệu lực ngay ở yêu cầu kế tiếp. Header X-BaNin-Ban (mã số bản app) thấp hơn
cau_hinh.ban_toi_thieu → 426 can_cap_nhat.

Hạn phiên: app `cau_hinh.han_phien_ngay` ngày tính từ lúc đăng nhập; bản web (thiết bị `web`) `cau_hinh.han_phien_web_gio` giờ tính từ
lần dùng cuối — mỗi yêu cầu đẩy hạn ra lại (ghi tối đa một lần mỗi CHAM_GIA_HAN), bỏ máy quá hạn đó mới phải đăng nhập lại — nhưng không
quá WEB_SESSION_CAP kể từ lúc đăng nhập (BM-8, 28/11/2026): dùng đều mỗi ngày thì 30 ngày cũng phải đăng nhập lại. Khóa máy thợ (thiết bị
`tho`, BM-6 29/11/2026): HAN_KHOA_THO tính từ lần dùng cuối, gia hạn cùng nhịp, không trần — máy thợ chạy liên tục không bao giờ phải cấp lại.

Đổi chuỗi phiên web (BM-8): yêu cầu `GET TUYEN_XOAY` đầu tiên bằng chuỗi đang dùng sau CHU_KY_XOAY (tính từ lúc đăng nhập / lần đổi
trước) nhận chuỗi mới ở header X-BaNin-Phien-Moi (bao_mat.LopBaoMat gắn); chuỗi cũ còn dùng được GIU_CHUOI_CU — yêu cầu đang bay, thẻ khác
của cùng máy chưa kịp đọc chuỗi mới (ui/web/src/api/trung-tam.ts đọc lại chuỗi mỗi lời gọi) không bị đứt. Chỉ đổi ở MỘT tuyến nhẹ mà bản
web gọi mỗi lần mở trang (danh sách địa bàn — AppShell.vue, dia-ban-tt.ts): lần đổi commit trước khi trả lời, yêu cầu bị hủy (F5, đổi
trang, mạng chập) trước khi header về là mất chuỗi mới — tuyến chậm (ảnh, PDF, luồng sự kiện) bị hủy thường xuyên nên không đổi ở đó.
Yêu cầu đi bằng cookie thì chuỗi mới về bằng Set-Cookie (không header): mọi thẻ của trình duyệt dùng chung cookie.
Chỉ phiên web: phiên app nằm trong Credential Manager / máy điện thoại, khóa máy thợ trên máy không người trông — đổi chuỗi ở đó phải sửa
cả app, không làm.

Phiên điện thoại (BM-5, 28/11/2026): phiên đăng nhập bằng mã ghép (routers/dang_nhap.py) của điện thoại — trang Bá Nin · Điện thoại của bản
web, app Bá Nin Quét — mang cờ `chi_dien_thoai` do máy chủ gán lúc đăng nhập: chỉ gọi được TUYEN_CUA_DIEN_THOAI (chụp / gửi hồ sơ, CCCD +
ký, ký bù, lô đơn, tripod, bản đồ xem không cần mạng), tuyến khác 403; hạn HAN_PHIEN_DIEN_THOAI tính từ lần dùng cuối (gia hạn như phiên
web), không quá WEB_SESSION_CAP từ lúc đăng nhập. Phiên đăng nhập Google không đổi. Mục đích của mã do NGƯỜI TẠO chọn trên máy tính
(`ma_ghep.muc_dich`), không theo loại thiết bị máy khách tự khai: mã cài máy thợ (chỉ quản trị viên tạo được — trang Quản trị → Thiết bị) cho
phiên `chi_cai_may_tho` của bộ cài `banin-cai` (rust/crates/tho/src/cai.rs), chỉ gọi được TUYEN_CUA_CAI_MAY_THO, hạn HAN_PHIEN_CAI_MAY_THO."""

import hashlib
import secrets
from dataclasses import dataclass
from datetime import timedelta

from fastapi import Depends
from sqlalchemy import DateTime, and_, case, func, or_, select, update
from starlette.requests import Request

from trung_tam import mo_hinh as MODELS
from trung_tam import lich_su as HISTORY, nhat_ky as AUDIT_LOG
from trung_tam import bao_mat as SECURITY
from trung_tam.bao_mat import OLD_SESSION_HEADER, NEW_SESSION_HEADER, NEW_SESSION_KEY
from trung_tam.csdl import SESSION
from trung_tam.loi import UPDATE_REQUIRED, NOT_SIGNED_IN, NOT_GRANTED, COOKIE_MIGRATED, INVALID_DATA, CROSS_ORIGIN, INSUFFICIENT_PERMISSION, INVALID_TOKEN, ApiError

VERSION_HEADER = 'X-BaNin-Ban'
LAST_USE_TOUCH = timedelta(minutes=5)       # ghi lần dùng cuối của thiết bị tối đa 5 phút một lần, không ghi mỗi yêu cầu
LEASE_EXTEND_TOUCH = timedelta(hours=1)           # phiên web: đẩy hạn ra lại tối đa một lần mỗi giờ
WEB_SESSION_CAP = timedelta(days=30)         # phiên web: trần tuyệt đối tính từ lúc đăng nhập — gia hạn không vượt
ROTATION_INTERVAL = timedelta(hours=24)           # phiên web: đổi chuỗi phiên tối đa một lần mỗi 24 giờ
KEEP_OLD_STRING = timedelta(minutes=10)        # chuỗi vừa bị đổi còn dùng được bấy lâu (cửa Rust xac_thuc.rs viết cùng số)
ROTATION_ROUTE = '/api/v1/dia-ban'              # tuyến GET duy nhất đổi chuỗi phiên web (cửa Rust xac_thuc.rs viết cùng đường dẫn)
SECONDS_COOKIE_WEB = int(WEB_SESSION_CAP.total_seconds())   # Max-Age cookie phiên web (hạn thật do CSDL quyết — cookie chỉ không giữ lâu hơn trần)
SAFE_METHODS = frozenset({'GET', 'HEAD', 'OPTIONS'})   # không cần chống CSRF (cửa Rust xac_thuc.rs viết cùng)
CROSS_ORIGIN_MESSAGE = 'Yêu cầu không gửi từ trang Bá Nin — tải lại trang rồi thử lại.'
# Thiết bị `tho` (khóa máy thợ — trung_tam/may_tho.py) chỉ gọi được đúng các tuyến (phương thức, mẫu đường dẫn) máy thợ cần: khóa nằm
# trên máy chạy không người trông, lộ khóa không được thành lộ quyền quản trị (thêm người, cấp quyền, hủy việc, nhập đè bảng / sổ…).
WORKER_ROUTE = frozenset({
    ('GET', '/api/v1/toi'),
    ('POST', '/api/v1/viec/nhan'), ('POST', '/api/v1/viec/{id_}/gia-han'), ('POST', '/api/v1/viec/{id_}/xong'),
    ('POST', '/api/v1/viec/{id_}/loi'),
    ('GET', '/api/v1/tho/viec/{id_}/goi'), ('GET', '/api/v1/tho/tep/{sha256}'), ('POST', '/api/v1/tho/viec/{id_}/ocr-xong'),
    ('POST', '/api/v1/tho/viec/{id_}/tep-xong'), ('PUT', '/api/v1/tho/thong-tin'), ('POST', '/api/v1/tho/viec/{id_}/nhat-ky'),
    ('POST', '/api/v1/nhap/tep/thieu'), ('PUT', '/api/v1/nhap/tep/{sha256}'), ('PUT', '/api/v1/nhap/dia-ban/{id_}/phien-ocr/{ma_phien}'),
    ('PUT', '/api/v1/nhap/phien-ocr/{id_}/ho-so'),
    # 28/11/2026 (người dùng chốt "cho máy thợ tự cập nhật nhị phân Rust"): bộ nhị phân Rust Windows để banin-tho tự cập nhật
    ('GET', '/api/v1/tho/ban-rust'), ('GET', '/api/v1/tho/ban-rust/{ban}/tep/{ten}'),
})
# Khóa máy thợ (BM-6, 29/11/2026): hạn tính từ lần dùng cuối — máy thợ hỏi việc mỗi 10 giây nên máy đang chạy không bao giờ hết hạn, máy
# bỏ không quá hạn thì khóa hết hiệu lực (cấp khóa mới). Khóa cấp trước đó (hạn 10 năm) bị rút về hạn này ở lần dùng kế (cửa Rust
# xac_thuc.rs và migration 784e302166f0 viết cùng số).
WORKER_KEY_EXPIRY = timedelta(days=90)
# Phiên điện thoại (cờ chi_dien_thoai) chỉ gọi được đúng các tuyến trang Bá Nin · Điện thoại (ui/web/src/components/chup/) và app Bá Nin
# Quét Android (ba-nin-quet/…/TrungTamClient.kt) gọi: mất điện thoại không thành mất quyền như chủ tài khoản (quản trị, sửa bảng, xuất…).
# Cửa Rust (rust/crates/may_chu/src/xac_thuc.rs TUYEN_CUA_DIEN_THOAI) chép cùng bảng — test_phien_dien_thoai.py so.
PHONE_ROUTE = frozenset({
    ('GET', '/api/v1/dia-ban'), ('GET', '/api/v1/dia-ban/{id_}/thon'), ('GET', '/api/v1/dia-ban/{id_}/cau-hinh-app'), ('POST', '/api/v1/dang-xuat'),
    ('POST', '/api/v1/phien-web/cookie'),         # trang Điện thoại của bản web: phiên ghép mã cũ (sessionStorage) đổi sang cookie
    # hồ sơ Tiếp nhận: chụp, gửi trang, mã, thôn, Hoàn tất, chụp bổ sung, dùng GT của hồ sơ khác
    ('GET', '/api/v1/dia-ban/{id_}/tiep-nhan'), ('POST', '/api/v1/dia-ban/{id_}/tiep-nhan'), ('GET', '/api/v1/dia-ban/{id_}/tiep-nhan/bo-sung'),
    ('GET', '/api/v1/tiep-nhan/{id_}'), ('DELETE', '/api/v1/tiep-nhan/{id_}'), ('POST', '/api/v1/tiep-nhan/{id_}/trang'),
    ('GET', '/api/v1/tiep-nhan/{id_}/trang/{trang_id}/anh'), ('DELETE', '/api/v1/tiep-nhan/{id_}/trang/{trang_id}'),
    ('PUT', '/api/v1/tiep-nhan/{id_}/ma'), ('PUT', '/api/v1/tiep-nhan/{id_}/thon'), ('POST', '/api/v1/tiep-nhan/{id_}/hoan-tat'),
    ('POST', '/api/v1/tiep-nhan/{id_}/mo-lai'), ('GET', '/api/v1/tiep-nhan/{id_}/nguon-gt'), ('POST', '/api/v1/tiep-nhan/{id_}/gt-tu/{nguon_id}'),
    # đơn đang mở trên máy tính (CCCD + ký), ký bù, lô đơn của app
    ('GET', '/api/v1/dia-ban/{id_}/don-mo'), ('POST', '/api/v1/don-mo/{id_}/anh'), ('POST', '/api/v1/dia-ban/{id_}/nhap-don/anh'),
    ('GET', '/api/v1/dia-ban/{id_}/don/chua-ky'), ('POST', '/api/v1/don/{id_}/chu-ky-cho'),
    ('POST', '/api/v1/dia-ban/{id_}/tep/thieu'), ('PUT', '/api/v1/dia-ban/{id_}/tep/{sha256}'), ('POST', '/api/v1/dia-ban/{id_}/don'),
    # tripod: máy tính bấm chụp
    ('POST', '/api/v1/dia-ban/{id_}/tripod/bat'), ('POST', '/api/v1/dia-ban/{id_}/tripod/tat'), ('GET', '/api/v1/dia-ban/{id_}/tripod/lenh'),
    ('POST', '/api/v1/tripod/lenh/{lenh_id}/anh'), ('POST', '/api/v1/tripod/lenh/{lenh_id}/loi'),
    # tab Bản đồ của app: tải tờ về máy để xem không cần mạng
    ('GET', '/api/v1/dia-ban/{id_}/ban-do/dien-thoai'), ('GET', '/api/v1/dia-ban/{id_}/ban-do/dien-thoai/to'),
})
PHONE_SESSION_EXPIRY = timedelta(hours=72)  # phiên điện thoại: hạn tính từ lần dùng cuối (cửa Rust xac_thuc.rs viết cùng số)
PHONE_MESSAGE = 'Điện thoại ghép bằng mã chỉ dùng để chụp, gửi hồ sơ và ký — việc này làm trên máy tính.'
# Phiên của mã cài máy thợ (cờ chi_cai_may_tho): đúng các tuyến bộ cài gọi — cấp khóa thợ, thu hồi thiết bị vừa cấp khi không lưu được
# khóa, đăng xuất phiên tạm (cửa Rust xac_thuc.rs TUYEN_CUA_CAI_MAY_THO chép cùng bảng). Tuyến vẫn đòi quản trị viên như thường.
WORKER_INSTALL_ROUTE = frozenset({
    ('POST', '/api/v1/quan-tri/may-tho'), ('POST', '/api/v1/quan-tri/thiet-bi/{id_}/thu-hoi'), ('POST', '/api/v1/dang-xuat'),
})
WORKER_INSTALL_SESSION_EXPIRY = timedelta(hours=1)  # phiên tạm của bộ cài: hạn từ lúc ghép, không gia hạn (bộ cài đăng xuất ngay sau khi cấp khóa)
WORKER_INSTALL_MESSAGE = 'Mã cài máy thợ chỉ dùng để bộ cài banin-cai cấp khóa thợ.'
PAIRING_CODE_PURPOSE = ('dien_thoai', 'cai_may_tho')


def _route_key(request):
    route = request.scope.get('route')
    return request.method, getattr(route, 'path', None)


def worker_route(request):
    """Yêu cầu này có thuộc các tuyến thiết bị `tho` được gọi không (so theo mẫu tuyến FastAPI đã khớp, không theo URL thô)."""
    return _route_key(request) in WORKER_ROUTE


def phone_route(request):
    """Như tuyen_cua_tho, cho phiên điện thoại (TUYEN_CUA_DIEN_THOAI)."""
    return _route_key(request) in PHONE_ROUTE


def worker_install_route(request):
    """Như tuyen_cua_tho, cho phiên của mã cài máy thợ (TUYEN_CUA_CAI_MAY_THO)."""
    return _route_key(request) in WORKER_INSTALL_ROUTE


@dataclass
class CurrentUser:
    user: MODELS.User
    device: MODELS.Device
    session_id: int
    phone_only: bool = False        # phiên điện thoại (BM-5): tiep_nhan.thay_duoc thu phạm vi hồ sơ
    worker_install_only: bool = False       # phiên của mã cài máy thợ: chỉ thu hồi được máy thợ chính phiên này vừa cấp
    from_cookie: bool = False             # yêu cầu đi bằng cookie phiên của bản web (không phải header Authorization)

    @property
    def is_admin(self):
        return self.user.vai == 'admin'


def hash_token(token):
    return hashlib.sha256(token.encode('utf-8')).hexdigest()


def check_google(id_token, client_ids):
    """ID token Google → claims (đã kiểm chữ ký, hạn, nơi cấp, audience, email đã xác minh). Test thay hàm này."""
    from google.auth import exceptions as ge
    from google.auth.transport import requests as greq
    from google.oauth2 import id_token as gid
    if not client_ids:
        raise ApiError(503, 'chua_cau_hinh', 'Máy chủ chưa cấu hình client đăng nhập Google — báo quản trị.')
    try:
        claims = gid.verify_oauth2_token(id_token, greq.Request(), audience=list(client_ids))
    except (ValueError, ge.GoogleAuthError):
        raise ApiError(401, INVALID_TOKEN, 'Đăng nhập Google không hợp lệ hoặc đã hết hạn — đăng nhập lại.') from None
    if not claims.get('email') or not claims.get('email_verified'):
        raise ApiError(401, INVALID_TOKEN, 'Tài khoản Google chưa xác minh email — không dùng được.')
    return claims


def check_app_version(request: Request):
    """→ mã số bản app trong header (None nếu không gửi). Có bản tối thiểu mà app gửi mã cũ hơn / mã sai → 426.
    Không gửi header thì không chặn: chỉ app Bá Nin (vỏ Tauri) gửi mã bản; lệnh day_len, máy thợ, Bá Nin Quét trên điện thoại không
    gửi — chặn cả chúng thì đặt bản tối thiểu là cắt hết các đường đó (lộ ra trên máy Oracle 15/11/2026)."""
    minimum = request.app.state.config.min_app_version
    value = request.headers.get(VERSION_HEADER)
    if value is None:
        return None
    value = value.strip()
    version = int(value) if value.isdigit() else None
    if minimum and (version is None or version < minimum):
        raise ApiError(426, UPDATE_REQUIRED, 'App đã cũ — cập nhật bản mới rồi mở lại.', ban_toi_thieu=minimum)
    return version


def sign_in(session, config, claims, name_device, device_kind, device_id=None, app_version=None, pairing_code=None):
    """claims đã kiểm → (chuỗi phiên, PhienDangNhap, User, ThietBi). thiet_bi_id: app đã có thiết bị từ lần trước (của đúng
    người này, chưa thu hồi, CÙNG loại vừa khai, không phải máy thợ) thì dùng lại, không thì tạo thiết bị mới — loại của một thiết bị
    không bao giờ đổi (trước 28/11/2026 dùng lại thì ghi đè loại: khóa thợ đổi được thành máy `windows` có phiên đầy đủ). ma_ghep: đăng
    nhập bằng mã ghép — mục đích của mã (MUC_DICH_MA_GHEP, người tạo chọn): 'cai_may_tho' → phiên của bộ cài (chi_cai_may_tho), mọi giá
    trị khác → phiên điện thoại (chi_dien_thoai); giới hạn đó theo mục đích của mã, không theo loại máy khách khai."""
    user = session.execute(select(MODELS.User).where(MODELS.User.email == claims['email'].strip().lower())).scalar()
    if user is None:
        raise ApiError(403, NOT_GRANTED, 'Gmail này chưa được cấp quyền dùng hệ thống — nhờ quản trị thêm.')
    if user.khoa:
        raise ApiError(403, NOT_GRANTED, 'Tài khoản đã bị khóa — liên hệ quản trị.')
    if not user.ho_ten and claims.get('name'):
        user.ho_ten = str(claims['name'])[:200]
    device = None
    if device_id is not None and pairing_code != 'cai_may_tho':       # bộ cài: luôn thiết bị mới (routers/quan_tri_nguoi.revoke dựa vào)
        device = session.execute(select(MODELS.Device).where(MODELS.Device.id == device_id, MODELS.Device.nguoi_dung_id == user.id,
                                                    MODELS.Device.loai == device_kind, MODELS.Device.loai != 'tho',
                                                    MODELS.Device.thu_hoi_luc.is_(None))).scalar()
    if device is None:
        device = MODELS.Device(nguoi_dung_id=user.id, ten=name_device, loai=device_kind, ban_app=app_version)
        session.add(device)
    else:
        device.ten, device.ban_app, device.dung_cuoi_luc = name_device, app_version, func.now()
    session.flush()
    token = secrets.token_urlsafe(32)
    installer = pairing_code == 'cai_may_tho'
    phone = pairing_code is not None and not installer
    lifetime = (PHONE_SESSION_EXPIRY if phone else WORKER_INSTALL_SESSION_EXPIRY if installer
           else min(timedelta(hours=config.web_session_hours), WEB_SESSION_CAP) if device_kind == 'web'
           else timedelta(days=config.session_days))
    session_row = MODELS.LoginSession(thiet_bi_id=device.id, bam=hash_token(token), het_han_luc=func.now() + lifetime, chi_dien_thoai=phone,
                          chi_cai_may_tho=installer)
    session.add(session_row)
    session.flush()
    session.refresh(session_row)
    AUDIT_LOG.write(session, CurrentUser(user, device, session_row.id), 'dang_nhap', 'thiet_bi', device.id, after={'ten': device.ten, 'loai': device.loai})
    return token, session_row, user, device


def get_string(request: Request):
    """→ (chuỗi phiên, đi bằng cookie không). Header Authorization: Bearer … có chuỗi thì dùng; không thì cookie phiên của bản web
    (bao_mat.TEN_COOKIE). Không có cả hai → ('', False); có cookie mà rỗng → ('', True)."""
    scheme, _, token = request.headers.get('Authorization', '').partition(' ')
    token = token.strip() if scheme.lower() == 'bearer' else ''
    if token:
        return token, False
    cookie = SECURITY.cookie_of(request.headers)
    return cookie or '', cookie is not None


def session_string(request: Request):
    """Chuỗi phiên của yêu cầu (header Authorization: Bearer …, không có thì cookie phiên) → '' khi không có."""
    return get_string(request)[0]


def check_same_origin(request: Request):
    """Chống CSRF cho yêu cầu đi bằng cookie: không do chính trang của máy chủ gửi → 403 khac_nguon."""
    if not SECURITY.same_origin(request.headers):
        raise ApiError(403, CROSS_ORIGIN, CROSS_ORIGIN_MESSAGE)


def check_cookie_sign_in(request: Request, device_kind):
    """Đăng nhập xin giữ phiên bằng cookie (`cookie: true`): chỉ bản web (thiết bị `web`), và chỉ từ chính trang của máy chủ — trang lạ
    không đăng nhập hộ trình duyệt của người khác vào tài khoản của nó."""
    if device_kind != 'web':
        raise ApiError(422, INVALID_DATA, 'Chỉ bản web giữ phiên bằng cookie.')
    check_same_origin(request)


def set_cookie(response, token, phone_only):
    """Gắn Set-Cookie giữ chuỗi phiên vào trả lời. Phiên điện thoại (ghép mã) là cookie của phiên trình duyệt: như sessionStorage trước
    đây, quét mã xong dùng tới khi đóng trình duyệt; phiên Google giữ tới trần 30 ngày (CSDL vẫn quyết hạn thật)."""
    response.headers.append('set-cookie', SECURITY.session_cookie(token, None if phone_only else SECONDS_COOKIE_WEB))
    response.headers['Cache-Control'] = 'no-store'


def change_to_cookie(request: Request, response, session, user):
    """Phiên web cũ (chuỗi trong localStorage / sessionStorage, gửi bằng header — trước 01/12/2026) → đổi chuỗi mới, trả bằng cookie;
    chuỗi cũ còn GIU_CHUOI_CU như lần đổi định kỳ (thẻ khác còn chạy giao diện cũ không đứt ngay), rồi hết — bản chép chuỗi nằm lại
    trong bộ nhớ trình duyệt không dùng được nữa. Chỉ phiên web. Gửi bằng chuỗi vừa bị đổi (còn trong GIU_CHUOI_CU — thẻ khác cùng máy
    vừa đổi xong, cookie mới đã về trình duyệt): 409 da_chuyen_cookie, không đổi gì — giao diện chỉ bỏ chuỗi cũ, không đăng xuất."""
    if user.device.loai != 'web' or user.worker_install_only:
        raise ApiError(422, INVALID_DATA, 'Chỉ bản web giữ phiên bằng cookie.')
    token = session_string(request)
    Session, new_token = MODELS.LoginSession, secrets.token_urlsafe(32)
    result = session.execute(update(Session).where(Session.id == user.session_id, Session.bam == hash_token(token))
                       .values(bam_cu=Session.bam, bam=hash_token(new_token), xoay_luc=func.now()))
    if not result.rowcount:                     # _nguoi đã nhận chuỗi này: nó là chuỗi vừa bị đổi (bam_cu)
        raise ApiError(409, COOKIE_MIGRATED, 'Phiên đã chuyển sang cookie ở thẻ khác.')
    session.commit()                          # trước khi trả lời: máy khách nhận cookie là chuỗi mới đã có trong CSDL
    set_cookie(response, new_token, user.phone_only)


def _valid_conditions():
    """Điều kiện của phiên còn hiệu lực (PhienDangNhap nối ThietBi): chưa đăng xuất, chưa hết hạn, thiết bị chưa thu hồi; phiên web chưa
    quá trần (phiên tạo trước khi có trần mà hạn đã gia hạn quá trần cũng dừng ở trần)."""
    return (MODELS.LoginSession.ket_thuc_luc.is_(None), MODELS.LoginSession.het_han_luc > func.now(), MODELS.Device.thu_hoi_luc.is_(None),
            or_(MODELS.Device.loai != 'web', MODELS.LoginSession.tao_luc > func.now() - WEB_SESSION_CAP))


def _old_still_valid():
    """Chuỗi trước lần đổi cuối của phiên (bam_cu) còn trong GIU_CHUOI_CU."""
    return MODELS.LoginSession.xoay_luc > func.now() - KEEP_OLD_STRING


def still_valid(session, digests):
    """Những băm chuỗi phiên trong `cac_bam` còn hiệu lực (chuỗi đang dùng, hay chuỗi vừa bị đổi còn trong GIU_CHUOI_CU) và người chưa
    bị khóa."""
    Session = MODELS.LoginSession
    return {digest for row in session.execute(
        select(Session.bam, case((_old_still_valid(), Session.bam_cu))).join(MODELS.Device, MODELS.Device.id == Session.thiet_bi_id)
        .join(MODELS.User, MODELS.User.id == MODELS.Device.nguoi_dung_id)
        .where(or_(Session.bam.in_(digests), Session.bam_cu.in_(digests)), MODELS.User.khoa.is_(False), *_valid_conditions())) for digest in row if digest in digests}


def find_session(session, token):
    """(PhienDangNhap, ThietBi, User) của chuỗi phiên còn hiệu lực (chưa đăng xuất, chưa hết hạn, thiết bị chưa thu hồi; chuỗi
    đang dùng hay chuỗi vừa bị đổi còn trong GIU_CHUOI_CU) → None khi không có. Không xét người bị khóa (nơi gọi xét)."""
    if not token:
        return None
    digest = hash_token(token)
    return session.execute(
        select(MODELS.LoginSession, MODELS.Device, MODELS.User)
        .join(MODELS.Device, MODELS.Device.id == MODELS.LoginSession.thiet_bi_id)
        .join(MODELS.User, MODELS.User.id == MODELS.Device.nguoi_dung_id)
        .where(or_(MODELS.LoginSession.bam == digest, and_(MODELS.LoginSession.bam_cu == digest, _old_still_valid())), *_valid_conditions())).first()


def _rotate(request, session, session_row, token, from_cookie):
    """Phiên web, `GET TUYEN_XOAY` bằng chuỗi đang dùng (không phải chuỗi cũ), đã CHU_KY_XOAY từ lúc đăng nhập / lần đổi trước: đổi chuỗi
    mới, chuỗi cũ giữ GIU_CHUOI_CU. Commit NGAY (chỉ có các lệnh ghi của xác thực — mốc giờ): yêu cầu lỗi về sau không hoàn lại lần đổi mà
    máy khách đã nhận. Dòng đang bị yêu cầu khác giữ thì bỏ lượt (yêu cầu sau đổi). Chỉ khi có nơi gắn header (bao_mat.LopBaoMat).
    Yêu cầu đi bằng cookie: chuỗi mới về bằng Set-Cookie; bằng header: hai header chuỗi mới + đầu băm chuỗi cũ."""
    new_headers = request.scope.get(NEW_SESSION_KEY)
    if new_headers is None or request.method != 'GET' or getattr(request.scope.get('route'), 'path', None) != ROTATION_ROUTE:
        return
    Session, new_token = MODELS.LoginSession, secrets.token_urlsafe(32)
    result = session.execute(update(Session).where(Session.id == select(Session.id).where(Session.id == session_row.id, Session.bam == hash_token(token),
                                                              func.coalesce(Session.xoay_luc, Session.tao_luc) < func.now() - ROTATION_INTERVAL)
                                       .with_for_update(skip_locked=True).scalar_subquery())
                       .values(bam_cu=Session.bam, bam=hash_token(new_token), xoay_luc=func.now()))
    if result.rowcount:
        session.commit()
        if from_cookie:
            new_headers.append([('set-cookie', SECURITY.session_cookie(new_token, None if session_row.chi_dien_thoai else SECONDS_COOKIE_WEB))])
        else:
            new_headers.append([(NEW_SESSION_HEADER, new_token), (OLD_SESSION_HEADER, hash_token(token)[:16])])


def current_user(request: Request, session=SESSION):
    """Dependency: người + thiết bị của yêu cầu. Không có / sai / hết hạn → 401; người bị khóa → 403."""
    return _current_user(request, session, check_app_version(request))


def new_version_user(request: Request, session=SESSION):
    """Như nguoi_hien_tai nhưng KHÔNG chặn app cũ (426) — chỉ cho tuyến app dùng để tự cập nhật (routers/goi_ma.py)."""
    value = request.headers.get(VERSION_HEADER, '').strip()
    return _current_user(request, session, int(value) if value.isdigit() else None)


def _current_user(request, session, version):
    token, from_cookie = get_string(request)
    if not token:
        raise ApiError(401, NOT_SIGNED_IN, 'Chưa đăng nhập.')
    if from_cookie and request.method not in SAFE_METHODS:
        check_same_origin(request)
    row = find_session(session, token)
    if row is None:
        raise ApiError(401, NOT_SIGNED_IN, 'Phiên đăng nhập đã hết hạn hoặc thiết bị đã bị thu hồi — đăng nhập lại.')
    session_row, device, user = row
    if user.khoa:
        raise ApiError(403, NOT_GRANTED, 'Tài khoản đã bị khóa — liên hệ quản trị.')
    if device.loai == 'tho' and not worker_route(request):
        raise ApiError(403, INSUFFICIENT_PERMISSION, 'Khóa máy thợ chỉ dùng để nhận và làm việc trong hàng đợi.')
    if session_row.chi_dien_thoai and not phone_route(request):
        raise ApiError(403, INSUFFICIENT_PERMISSION, PHONE_MESSAGE)
    if session_row.chi_cai_may_tho and not worker_install_route(request):
        raise ApiError(403, INSUFFICIENT_PERMISSION, WORKER_INSTALL_MESSAGE)
    # dòng đang bị yêu cầu khác của cùng máy giữ (vd Mở trên Google Sheets, hàng chục giây) thì bỏ qua: chỉ là mốc giờ, không đáng chờ
    session.execute(update(MODELS.Device).where(MODELS.Device.id == select(MODELS.Device.id)
                                          .where(MODELS.Device.id == device.id, MODELS.Device.dung_cuoi_luc < func.now() - LAST_USE_TOUCH)
                                          .with_for_update(key_share=True, skip_locked=True).scalar_subquery())
                  .values(dung_cuoi_luc=func.now(), **({'ban_app': version} if version is not None else {})))
    if (device.loai == 'web' or session_row.chi_dien_thoai) and not session_row.chi_cai_may_tho:     # phiên tạm của bộ cài: không gia hạn
        lifetime = PHONE_SESSION_EXPIRY if session_row.chi_dien_thoai else timedelta(hours=request.app.state.config.web_session_hours)
        new_deadline = func.least(func.now() + lifetime, MODELS.LoginSession.tao_luc + WEB_SESSION_CAP, type_=DateTime(timezone=True))
        session.execute(update(MODELS.LoginSession).where(MODELS.LoginSession.id == select(MODELS.LoginSession.id)
                                                    .where(MODELS.LoginSession.id == session_row.id,
                                                           MODELS.LoginSession.het_han_luc < new_deadline - LEASE_EXTEND_TOUCH)
                                                    .with_for_update(key_share=True, skip_locked=True).scalar_subquery())
                      .values(het_han_luc=new_deadline))
    elif device.loai == 'tho' and not session_row.chi_cai_may_tho:
        # khóa máy thợ: đẩy hạn ra lại tối đa mỗi giờ một lần; khóa cũ hạn dài hơn HAN_KHOA_THO thì rút về hạn này
        new_deadline = func.now() + WORKER_KEY_EXPIRY
        session.execute(update(MODELS.LoginSession).where(MODELS.LoginSession.id == select(MODELS.LoginSession.id)
                                                    .where(MODELS.LoginSession.id == session_row.id,
                                                           or_(MODELS.LoginSession.het_han_luc < new_deadline - LEASE_EXTEND_TOUCH,
                                                               MODELS.LoginSession.het_han_luc > new_deadline))
                                                    .with_for_update(key_share=True, skip_locked=True).scalar_subquery())
                      .values(het_han_luc=new_deadline))
    if device.loai == 'web':
        _rotate(request, session, session_row, token, from_cookie)
    user = CurrentUser(user, device, session_row.id, session_row.chi_dien_thoai, session_row.chi_cai_may_tho, from_cookie)
    if request.method not in ('GET', 'HEAD', 'OPTIONS'):
        HISTORY.set(session, user, source='ocr' if device.loai == 'tho' else 'tay')
    return user


SIGN_IN = Depends(current_user)
SIGN_IN_NEW_VERSION = Depends(new_version_user)


def admin_only(user: CurrentUser = SIGN_IN):
    if not user.is_admin:
        raise ApiError(403, INSUFFICIENT_PERMISSION, 'Chỉ quản trị viên làm được việc này.')
    return user


ADMIN = Depends(admin_only)


def check_permission(session, user, locality_id, can='xem'):
    """Người này được `can` ('xem' / 'sua') ở địa bàn này không — không thì 403. Admin được mọi địa bàn."""
    if user.is_admin:
        return
    role = session.execute(select(MODELS.LocalityPermission.vai).where(MODELS.LocalityPermission.nguoi_dung_id == user.user.id,
                                                       MODELS.LocalityPermission.dia_ban_id == locality_id)).scalar()
    if role is None or (can == 'sua' and role != 'sua'):
        raise ApiError(403, INSUFFICIENT_PERMISSION, 'Bạn không có quyền ' + ('sửa' if can == 'sua' else 'xem') + ' ở địa bàn này.')
