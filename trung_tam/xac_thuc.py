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
quá TRAN_PHIEN_WEB kể từ lúc đăng nhập (BM-8, 28/11/2026): dùng đều mỗi ngày thì 30 ngày cũng phải đăng nhập lại. Khóa máy thợ (thiết bị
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
web), không quá TRAN_PHIEN_WEB từ lúc đăng nhập. Phiên đăng nhập Google không đổi. Mục đích của mã do NGƯỜI TẠO chọn trên máy tính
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
from trung_tam.bao_mat import HEADER_PHIEN_CU, HEADER_PHIEN_MOI, KHOA_PHIEN_MOI
from trung_tam.csdl import PHIEN
from trung_tam.loi import CAN_CAP_NHAT, CHUA_DANG_NHAP, CHUA_DUOC_CAP, DA_CHUYEN_COOKIE, DU_LIEU_SAI, KHAC_NGUON, KHONG_DU_QUYEN, TOKEN_SAI, LoiApi

HEADER_BAN = 'X-BaNin-Ban'
CHAM_DUNG_CUOI = timedelta(minutes=5)       # ghi lần dùng cuối của thiết bị tối đa 5 phút một lần, không ghi mỗi yêu cầu
CHAM_GIA_HAN = timedelta(hours=1)           # phiên web: đẩy hạn ra lại tối đa một lần mỗi giờ
TRAN_PHIEN_WEB = timedelta(days=30)         # phiên web: trần tuyệt đối tính từ lúc đăng nhập — gia hạn không vượt
CHU_KY_XOAY = timedelta(hours=24)           # phiên web: đổi chuỗi phiên tối đa một lần mỗi 24 giờ
GIU_CHUOI_CU = timedelta(minutes=10)        # chuỗi vừa bị đổi còn dùng được bấy lâu (cửa Rust xac_thuc.rs viết cùng số)
TUYEN_XOAY = '/api/v1/dia-ban'              # tuyến GET duy nhất đổi chuỗi phiên web (cửa Rust xac_thuc.rs viết cùng đường dẫn)
GIAY_COOKIE_WEB = int(TRAN_PHIEN_WEB.total_seconds())   # Max-Age cookie phiên web (hạn thật do CSDL quyết — cookie chỉ không giữ lâu hơn trần)
PHUONG_THUC_AN_TOAN = frozenset({'GET', 'HEAD', 'OPTIONS'})   # không cần chống CSRF (cửa Rust xac_thuc.rs viết cùng)
CAU_KHAC_NGUON = 'Yêu cầu không gửi từ trang Bá Nin — tải lại trang rồi thử lại.'
# Thiết bị `tho` (khóa máy thợ — trung_tam/may_tho.py) chỉ gọi được đúng các tuyến (phương thức, mẫu đường dẫn) máy thợ cần: khóa nằm
# trên máy chạy không người trông, lộ khóa không được thành lộ quyền quản trị (thêm người, cấp quyền, hủy việc, nhập đè bảng / sổ…).
TUYEN_CUA_THO = frozenset({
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
HAN_KHOA_THO = timedelta(days=90)
# Phiên điện thoại (cờ chi_dien_thoai) chỉ gọi được đúng các tuyến trang Bá Nin · Điện thoại (ui/web/src/components/chup/) và app Bá Nin
# Quét Android (ba-nin-quet/…/TrungTamClient.kt) gọi: mất điện thoại không thành mất quyền như chủ tài khoản (quản trị, sửa bảng, xuất…).
# Cửa Rust (rust/crates/may_chu/src/xac_thuc.rs TUYEN_CUA_DIEN_THOAI) chép cùng bảng — test_phien_dien_thoai.py so.
TUYEN_CUA_DIEN_THOAI = frozenset({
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
HAN_PHIEN_DIEN_THOAI = timedelta(hours=72)  # phiên điện thoại: hạn tính từ lần dùng cuối (cửa Rust xac_thuc.rs viết cùng số)
CAU_DIEN_THOAI = 'Điện thoại ghép bằng mã chỉ dùng để chụp, gửi hồ sơ và ký — việc này làm trên máy tính.'
# Phiên của mã cài máy thợ (cờ chi_cai_may_tho): đúng các tuyến bộ cài gọi — cấp khóa thợ, thu hồi thiết bị vừa cấp khi không lưu được
# khóa, đăng xuất phiên tạm (cửa Rust xac_thuc.rs TUYEN_CUA_CAI_MAY_THO chép cùng bảng). Tuyến vẫn đòi quản trị viên như thường.
TUYEN_CUA_CAI_MAY_THO = frozenset({
    ('POST', '/api/v1/quan-tri/may-tho'), ('POST', '/api/v1/quan-tri/thiet-bi/{id_}/thu-hoi'), ('POST', '/api/v1/dang-xuat'),
})
HAN_PHIEN_CAI_MAY_THO = timedelta(hours=1)  # phiên tạm của bộ cài: hạn từ lúc ghép, không gia hạn (bộ cài đăng xuất ngay sau khi cấp khóa)
CAU_CAI_MAY_THO = 'Mã cài máy thợ chỉ dùng để bộ cài banin-cai cấp khóa thợ.'
MUC_DICH_MA_GHEP = ('dien_thoai', 'cai_may_tho')


def _route_key(request):
    route = request.scope.get('route')
    return request.method, getattr(route, 'path', None)


def tuyen_cua_tho(request):
    """Yêu cầu này có thuộc các tuyến thiết bị `tho` được gọi không (so theo mẫu tuyến FastAPI đã khớp, không theo URL thô)."""
    return _route_key(request) in TUYEN_CUA_THO


def tuyen_cua_dien_thoai(request):
    """Như tuyen_cua_tho, cho phiên điện thoại (TUYEN_CUA_DIEN_THOAI)."""
    return _route_key(request) in TUYEN_CUA_DIEN_THOAI


def tuyen_cua_cai_may_tho(request):
    """Như tuyen_cua_tho, cho phiên của mã cài máy thợ (TUYEN_CUA_CAI_MAY_THO)."""
    return _route_key(request) in TUYEN_CUA_CAI_MAY_THO


@dataclass
class NguoiHienTai:
    nguoi: MODELS.NguoiDung
    thiet_bi: MODELS.ThietBi
    phien_id: int
    chi_dien_thoai: bool = False        # phiên điện thoại (BM-5): tiep_nhan.thay_duoc thu phạm vi hồ sơ
    chi_cai_may_tho: bool = False       # phiên của mã cài máy thợ: chỉ thu hồi được máy thợ chính phiên này vừa cấp
    from_cookie: bool = False             # yêu cầu đi bằng cookie phiên của bản web (không phải header Authorization)

    @property
    def la_admin(self):
        return self.nguoi.vai == 'admin'


def bam(token):
    return hashlib.sha256(token.encode('utf-8')).hexdigest()


def kiem_google(id_token, client_ids):
    """ID token Google → claims (đã kiểm chữ ký, hạn, nơi cấp, audience, email đã xác minh). Test thay hàm này."""
    from google.auth import exceptions as ge
    from google.auth.transport import requests as greq
    from google.oauth2 import id_token as gid
    if not client_ids:
        raise LoiApi(503, 'chua_cau_hinh', 'Máy chủ chưa cấu hình client đăng nhập Google — báo quản trị.')
    try:
        claims = gid.verify_oauth2_token(id_token, greq.Request(), audience=list(client_ids))
    except (ValueError, ge.GoogleAuthError):
        raise LoiApi(401, TOKEN_SAI, 'Đăng nhập Google không hợp lệ hoặc đã hết hạn — đăng nhập lại.') from None
    if not claims.get('email') or not claims.get('email_verified'):
        raise LoiApi(401, TOKEN_SAI, 'Tài khoản Google chưa xác minh email — không dùng được.')
    return claims


def kiem_ban_app(request: Request):
    """→ mã số bản app trong header (None nếu không gửi). Có bản tối thiểu mà app gửi mã cũ hơn / mã sai → 426.
    Không gửi header thì không chặn: chỉ app Bá Nin (vỏ Tauri) gửi mã bản; lệnh day_len, máy thợ, Bá Nin Quét trên điện thoại không
    gửi — chặn cả chúng thì đặt bản tối thiểu là cắt hết các đường đó (lộ ra trên máy Oracle 15/11/2026)."""
    minimum = request.app.state.cau_hinh.ban_toi_thieu
    value = request.headers.get(HEADER_BAN)
    if value is None:
        return None
    value = value.strip()
    version = int(value) if value.isdigit() else None
    if minimum and (version is None or version < minimum):
        raise LoiApi(426, CAN_CAP_NHAT, 'App đã cũ — cập nhật bản mới rồi mở lại.', ban_toi_thieu=minimum)
    return version


def dang_nhap(phien, cau_hinh, claims, ten_thiet_bi, loai_thiet_bi, thiet_bi_id=None, ban_app=None, ma_ghep=None):
    """claims đã kiểm → (chuỗi phiên, PhienDangNhap, NguoiDung, ThietBi). thiet_bi_id: app đã có thiết bị từ lần trước (của đúng
    người này, chưa thu hồi, CÙNG loại vừa khai, không phải máy thợ) thì dùng lại, không thì tạo thiết bị mới — loại của một thiết bị
    không bao giờ đổi (trước 28/11/2026 dùng lại thì ghi đè loại: khóa thợ đổi được thành máy `windows` có phiên đầy đủ). ma_ghep: đăng
    nhập bằng mã ghép — mục đích của mã (MUC_DICH_MA_GHEP, người tạo chọn): 'cai_may_tho' → phiên của bộ cài (chi_cai_may_tho), mọi giá
    trị khác → phiên điện thoại (chi_dien_thoai); giới hạn đó theo mục đích của mã, không theo loại máy khách khai."""
    user = phien.execute(select(MODELS.NguoiDung).where(MODELS.NguoiDung.email == claims['email'].strip().lower())).scalar()
    if user is None:
        raise LoiApi(403, CHUA_DUOC_CAP, 'Gmail này chưa được cấp quyền dùng hệ thống — nhờ quản trị thêm.')
    if user.khoa:
        raise LoiApi(403, CHUA_DUOC_CAP, 'Tài khoản đã bị khóa — liên hệ quản trị.')
    if not user.ho_ten and claims.get('name'):
        user.ho_ten = str(claims['name'])[:200]
    device = None
    if thiet_bi_id is not None and ma_ghep != 'cai_may_tho':       # bộ cài: luôn thiết bị mới (routers/quan_tri_nguoi.thu_hoi dựa vào)
        device = phien.execute(select(MODELS.ThietBi).where(MODELS.ThietBi.id == thiet_bi_id, MODELS.ThietBi.nguoi_dung_id == user.id,
                                                    MODELS.ThietBi.loai == loai_thiet_bi, MODELS.ThietBi.loai != 'tho',
                                                    MODELS.ThietBi.thu_hoi_luc.is_(None))).scalar()
    if device is None:
        device = MODELS.ThietBi(nguoi_dung_id=user.id, ten=ten_thiet_bi, loai=loai_thiet_bi, ban_app=ban_app)
        phien.add(device)
    else:
        device.ten, device.ban_app, device.dung_cuoi_luc = ten_thiet_bi, ban_app, func.now()
    phien.flush()
    token = secrets.token_urlsafe(32)
    installer = ma_ghep == 'cai_may_tho'
    phone = ma_ghep is not None and not installer
    lifetime = (HAN_PHIEN_DIEN_THOAI if phone else HAN_PHIEN_CAI_MAY_THO if installer
           else min(timedelta(hours=cau_hinh.han_phien_web_gio), TRAN_PHIEN_WEB) if loai_thiet_bi == 'web'
           else timedelta(days=cau_hinh.han_phien_ngay))
    session_row = MODELS.PhienDangNhap(thiet_bi_id=device.id, bam=bam(token), het_han_luc=func.now() + lifetime, chi_dien_thoai=phone,
                          chi_cai_may_tho=installer)
    phien.add(session_row)
    phien.flush()
    phien.refresh(session_row)
    AUDIT_LOG.ghi(phien, NguoiHienTai(user, device, session_row.id), 'dang_nhap', 'thiet_bi', device.id, sau={'ten': device.ten, 'loai': device.loai})
    return token, session_row, user, device


def lay_chuoi(request: Request):
    """→ (chuỗi phiên, đi bằng cookie không). Header Authorization: Bearer … có chuỗi thì dùng; không thì cookie phiên của bản web
    (bao_mat.TEN_COOKIE). Không có cả hai → ('', False); có cookie mà rỗng → ('', True)."""
    scheme, _, token = request.headers.get('Authorization', '').partition(' ')
    token = token.strip() if scheme.lower() == 'bearer' else ''
    if token:
        return token, False
    cookie = SECURITY.cookie_cua(request.headers)
    return cookie or '', cookie is not None


def chuoi_phien(request: Request):
    """Chuỗi phiên của yêu cầu (header Authorization: Bearer …, không có thì cookie phiên) → '' khi không có."""
    return lay_chuoi(request)[0]


def kiem_cung_nguon(request: Request):
    """Chống CSRF cho yêu cầu đi bằng cookie: không do chính trang của máy chủ gửi → 403 khac_nguon."""
    if not SECURITY.cung_nguon(request.headers):
        raise LoiApi(403, KHAC_NGUON, CAU_KHAC_NGUON)


def kiem_dang_nhap_cookie(request: Request, loai_thiet_bi):
    """Đăng nhập xin giữ phiên bằng cookie (`cookie: true`): chỉ bản web (thiết bị `web`), và chỉ từ chính trang của máy chủ — trang lạ
    không đăng nhập hộ trình duyệt của người khác vào tài khoản của nó."""
    if loai_thiet_bi != 'web':
        raise LoiApi(422, DU_LIEU_SAI, 'Chỉ bản web giữ phiên bằng cookie.')
    kiem_cung_nguon(request)


def dat_cookie(response, token, chi_dien_thoai):
    """Gắn Set-Cookie giữ chuỗi phiên vào trả lời. Phiên điện thoại (ghép mã) là cookie của phiên trình duyệt: như sessionStorage trước
    đây, quét mã xong dùng tới khi đóng trình duyệt; phiên Google giữ tới trần 30 ngày (CSDL vẫn quyết hạn thật)."""
    response.headers.append('set-cookie', SECURITY.cookie_phien(token, None if chi_dien_thoai else GIAY_COOKIE_WEB))
    response.headers['Cache-Control'] = 'no-store'


def doi_sang_cookie(request: Request, response, phien, ai):
    """Phiên web cũ (chuỗi trong localStorage / sessionStorage, gửi bằng header — trước 01/12/2026) → đổi chuỗi mới, trả bằng cookie;
    chuỗi cũ còn GIU_CHUOI_CU như lần đổi định kỳ (thẻ khác còn chạy giao diện cũ không đứt ngay), rồi hết — bản chép chuỗi nằm lại
    trong bộ nhớ trình duyệt không dùng được nữa. Chỉ phiên web. Gửi bằng chuỗi vừa bị đổi (còn trong GIU_CHUOI_CU — thẻ khác cùng máy
    vừa đổi xong, cookie mới đã về trình duyệt): 409 da_chuyen_cookie, không đổi gì — giao diện chỉ bỏ chuỗi cũ, không đăng xuất."""
    if ai.thiet_bi.loai != 'web' or ai.chi_cai_may_tho:
        raise LoiApi(422, DU_LIEU_SAI, 'Chỉ bản web giữ phiên bằng cookie.')
    token = chuoi_phien(request)
    Session, new_token = MODELS.PhienDangNhap, secrets.token_urlsafe(32)
    result = phien.execute(update(Session).where(Session.id == ai.phien_id, Session.bam == bam(token))
                       .values(bam_cu=Session.bam, bam=bam(new_token), xoay_luc=func.now()))
    if not result.rowcount:                     # _nguoi đã nhận chuỗi này: nó là chuỗi vừa bị đổi (bam_cu)
        raise LoiApi(409, DA_CHUYEN_COOKIE, 'Phiên đã chuyển sang cookie ở thẻ khác.')
    phien.commit()                          # trước khi trả lời: máy khách nhận cookie là chuỗi mới đã có trong CSDL
    dat_cookie(response, new_token, ai.chi_dien_thoai)


def _valid_conditions():
    """Điều kiện của phiên còn hiệu lực (PhienDangNhap nối ThietBi): chưa đăng xuất, chưa hết hạn, thiết bị chưa thu hồi; phiên web chưa
    quá trần (phiên tạo trước khi có trần mà hạn đã gia hạn quá trần cũng dừng ở trần)."""
    return (MODELS.PhienDangNhap.ket_thuc_luc.is_(None), MODELS.PhienDangNhap.het_han_luc > func.now(), MODELS.ThietBi.thu_hoi_luc.is_(None),
            or_(MODELS.ThietBi.loai != 'web', MODELS.PhienDangNhap.tao_luc > func.now() - TRAN_PHIEN_WEB))


def _old_still_valid():
    """Chuỗi trước lần đổi cuối của phiên (bam_cu) còn trong GIU_CHUOI_CU."""
    return MODELS.PhienDangNhap.xoay_luc > func.now() - GIU_CHUOI_CU


def con_dung_duoc(phien, digests):
    """Những băm chuỗi phiên trong `cac_bam` còn hiệu lực (chuỗi đang dùng, hay chuỗi vừa bị đổi còn trong GIU_CHUOI_CU) và người chưa
    bị khóa."""
    Session = MODELS.PhienDangNhap
    return {digest for row in phien.execute(
        select(Session.bam, case((_old_still_valid(), Session.bam_cu))).join(MODELS.ThietBi, MODELS.ThietBi.id == Session.thiet_bi_id)
        .join(MODELS.NguoiDung, MODELS.NguoiDung.id == MODELS.ThietBi.nguoi_dung_id)
        .where(or_(Session.bam.in_(digests), Session.bam_cu.in_(digests)), MODELS.NguoiDung.khoa.is_(False), *_valid_conditions())) for digest in row if digest in digests}


def tim_phien(phien, token):
    """(PhienDangNhap, ThietBi, NguoiDung) của chuỗi phiên còn hiệu lực (chưa đăng xuất, chưa hết hạn, thiết bị chưa thu hồi; chuỗi
    đang dùng hay chuỗi vừa bị đổi còn trong GIU_CHUOI_CU) → None khi không có. Không xét người bị khóa (nơi gọi xét)."""
    if not token:
        return None
    digest = bam(token)
    return phien.execute(
        select(MODELS.PhienDangNhap, MODELS.ThietBi, MODELS.NguoiDung)
        .join(MODELS.ThietBi, MODELS.ThietBi.id == MODELS.PhienDangNhap.thiet_bi_id)
        .join(MODELS.NguoiDung, MODELS.NguoiDung.id == MODELS.ThietBi.nguoi_dung_id)
        .where(or_(MODELS.PhienDangNhap.bam == digest, and_(MODELS.PhienDangNhap.bam_cu == digest, _old_still_valid())), *_valid_conditions())).first()


def _rotate(request, phien, session_row, token, from_cookie):
    """Phiên web, `GET TUYEN_XOAY` bằng chuỗi đang dùng (không phải chuỗi cũ), đã CHU_KY_XOAY từ lúc đăng nhập / lần đổi trước: đổi chuỗi
    mới, chuỗi cũ giữ GIU_CHUOI_CU. Commit NGAY (chỉ có các lệnh ghi của xác thực — mốc giờ): yêu cầu lỗi về sau không hoàn lại lần đổi mà
    máy khách đã nhận. Dòng đang bị yêu cầu khác giữ thì bỏ lượt (yêu cầu sau đổi). Chỉ khi có nơi gắn header (bao_mat.LopBaoMat).
    Yêu cầu đi bằng cookie: chuỗi mới về bằng Set-Cookie; bằng header: hai header chuỗi mới + đầu băm chuỗi cũ."""
    new_headers = request.scope.get(KHOA_PHIEN_MOI)
    if new_headers is None or request.method != 'GET' or getattr(request.scope.get('route'), 'path', None) != TUYEN_XOAY:
        return
    Session, new_token = MODELS.PhienDangNhap, secrets.token_urlsafe(32)
    result = phien.execute(update(Session).where(Session.id == select(Session.id).where(Session.id == session_row.id, Session.bam == bam(token),
                                                              func.coalesce(Session.xoay_luc, Session.tao_luc) < func.now() - CHU_KY_XOAY)
                                       .with_for_update(skip_locked=True).scalar_subquery())
                       .values(bam_cu=Session.bam, bam=bam(new_token), xoay_luc=func.now()))
    if result.rowcount:
        phien.commit()
        if from_cookie:
            new_headers.append([('set-cookie', SECURITY.cookie_phien(new_token, None if session_row.chi_dien_thoai else GIAY_COOKIE_WEB))])
        else:
            new_headers.append([(HEADER_PHIEN_MOI, new_token), (HEADER_PHIEN_CU, bam(token)[:16])])


def nguoi_hien_tai(request: Request, phien=PHIEN):
    """Dependency: người + thiết bị của yêu cầu. Không có / sai / hết hạn → 401; người bị khóa → 403."""
    return _current_user(request, phien, kiem_ban_app(request))


def nguoi_moi_ban(request: Request, phien=PHIEN):
    """Như nguoi_hien_tai nhưng KHÔNG chặn app cũ (426) — chỉ cho tuyến app dùng để tự cập nhật (routers/goi_ma.py)."""
    value = request.headers.get(HEADER_BAN, '').strip()
    return _current_user(request, phien, int(value) if value.isdigit() else None)


def _current_user(request, phien, version):
    token, from_cookie = lay_chuoi(request)
    if not token:
        raise LoiApi(401, CHUA_DANG_NHAP, 'Chưa đăng nhập.')
    if from_cookie and request.method not in PHUONG_THUC_AN_TOAN:
        kiem_cung_nguon(request)
    row = tim_phien(phien, token)
    if row is None:
        raise LoiApi(401, CHUA_DANG_NHAP, 'Phiên đăng nhập đã hết hạn hoặc thiết bị đã bị thu hồi — đăng nhập lại.')
    session_row, device, user = row
    if user.khoa:
        raise LoiApi(403, CHUA_DUOC_CAP, 'Tài khoản đã bị khóa — liên hệ quản trị.')
    if device.loai == 'tho' and not tuyen_cua_tho(request):
        raise LoiApi(403, KHONG_DU_QUYEN, 'Khóa máy thợ chỉ dùng để nhận và làm việc trong hàng đợi.')
    if session_row.chi_dien_thoai and not tuyen_cua_dien_thoai(request):
        raise LoiApi(403, KHONG_DU_QUYEN, CAU_DIEN_THOAI)
    if session_row.chi_cai_may_tho and not tuyen_cua_cai_may_tho(request):
        raise LoiApi(403, KHONG_DU_QUYEN, CAU_CAI_MAY_THO)
    # dòng đang bị yêu cầu khác của cùng máy giữ (vd Mở trên Google Sheets, hàng chục giây) thì bỏ qua: chỉ là mốc giờ, không đáng chờ
    phien.execute(update(MODELS.ThietBi).where(MODELS.ThietBi.id == select(MODELS.ThietBi.id)
                                          .where(MODELS.ThietBi.id == device.id, MODELS.ThietBi.dung_cuoi_luc < func.now() - CHAM_DUNG_CUOI)
                                          .with_for_update(key_share=True, skip_locked=True).scalar_subquery())
                  .values(dung_cuoi_luc=func.now(), **({'ban_app': version} if version is not None else {})))
    if (device.loai == 'web' or session_row.chi_dien_thoai) and not session_row.chi_cai_may_tho:     # phiên tạm của bộ cài: không gia hạn
        lifetime = HAN_PHIEN_DIEN_THOAI if session_row.chi_dien_thoai else timedelta(hours=request.app.state.cau_hinh.han_phien_web_gio)
        moi_han = func.least(func.now() + lifetime, MODELS.PhienDangNhap.tao_luc + TRAN_PHIEN_WEB, type_=DateTime(timezone=True))
        phien.execute(update(MODELS.PhienDangNhap).where(MODELS.PhienDangNhap.id == select(MODELS.PhienDangNhap.id)
                                                    .where(MODELS.PhienDangNhap.id == session_row.id,
                                                           MODELS.PhienDangNhap.het_han_luc < moi_han - CHAM_GIA_HAN)
                                                    .with_for_update(key_share=True, skip_locked=True).scalar_subquery())
                      .values(het_han_luc=moi_han))
    elif device.loai == 'tho' and not session_row.chi_cai_may_tho:
        # khóa máy thợ: đẩy hạn ra lại tối đa mỗi giờ một lần; khóa cũ hạn dài hơn HAN_KHOA_THO thì rút về hạn này
        moi_han = func.now() + HAN_KHOA_THO
        phien.execute(update(MODELS.PhienDangNhap).where(MODELS.PhienDangNhap.id == select(MODELS.PhienDangNhap.id)
                                                    .where(MODELS.PhienDangNhap.id == session_row.id,
                                                           or_(MODELS.PhienDangNhap.het_han_luc < moi_han - CHAM_GIA_HAN,
                                                               MODELS.PhienDangNhap.het_han_luc > moi_han))
                                                    .with_for_update(key_share=True, skip_locked=True).scalar_subquery())
                      .values(het_han_luc=moi_han))
    if device.loai == 'web':
        _rotate(request, phien, session_row, token, from_cookie)
    ai = NguoiHienTai(user, device, session_row.id, session_row.chi_dien_thoai, session_row.chi_cai_may_tho, from_cookie)
    if request.method not in ('GET', 'HEAD', 'OPTIONS'):
        HISTORY.dat(phien, ai, nguon='ocr' if device.loai == 'tho' else 'tay')
    return ai


DANG_NHAP = Depends(nguoi_hien_tai)
DANG_NHAP_MOI_BAN = Depends(nguoi_moi_ban)


def chi_admin(ai: NguoiHienTai = DANG_NHAP):
    if not ai.la_admin:
        raise LoiApi(403, KHONG_DU_QUYEN, 'Chỉ quản trị viên làm được việc này.')
    return ai


ADMIN = Depends(chi_admin)


def kiem_quyen(phien, ai, dia_ban_id, can='xem'):
    """Người này được `can` ('xem' / 'sua') ở địa bàn này không — không thì 403. Admin được mọi địa bàn."""
    if ai.la_admin:
        return
    role = phien.execute(select(MODELS.QuyenDiaBan.vai).where(MODELS.QuyenDiaBan.nguoi_dung_id == ai.nguoi.id,
                                                       MODELS.QuyenDiaBan.dia_ban_id == dia_ban_id)).scalar()
    if role is None or (can == 'sua' and role != 'sua'):
        raise LoiApi(403, KHONG_DU_QUYEN, 'Bạn không có quyền ' + ('sửa' if can == 'sua' else 'xem') + ' ở địa bàn này.')
