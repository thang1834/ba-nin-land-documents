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

from trung_tam import mo_hinh as M
from trung_tam import lich_su, nhat_ky
from trung_tam import bao_mat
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


def _mau_tuyen(request):
    route = request.scope.get('route')
    return request.method, getattr(route, 'path', None)


def tuyen_cua_tho(request):
    """Yêu cầu này có thuộc các tuyến thiết bị `tho` được gọi không (so theo mẫu tuyến FastAPI đã khớp, không theo URL thô)."""
    return _mau_tuyen(request) in TUYEN_CUA_THO


def tuyen_cua_dien_thoai(request):
    """Như tuyen_cua_tho, cho phiên điện thoại (TUYEN_CUA_DIEN_THOAI)."""
    return _mau_tuyen(request) in TUYEN_CUA_DIEN_THOAI


def tuyen_cua_cai_may_tho(request):
    """Như tuyen_cua_tho, cho phiên của mã cài máy thợ (TUYEN_CUA_CAI_MAY_THO)."""
    return _mau_tuyen(request) in TUYEN_CUA_CAI_MAY_THO


@dataclass
class NguoiHienTai:
    nguoi: M.NguoiDung
    thiet_bi: M.ThietBi
    phien_id: int
    chi_dien_thoai: bool = False        # phiên điện thoại (BM-5): tiep_nhan.thay_duoc thu phạm vi hồ sơ
    chi_cai_may_tho: bool = False       # phiên của mã cài máy thợ: chỉ thu hồi được máy thợ chính phiên này vừa cấp
    tu_cookie: bool = False             # yêu cầu đi bằng cookie phiên của bản web (không phải header Authorization)

    @property
    def la_admin(self):
        return self.nguoi.vai == 'admin'


def bam(chuoi):
    return hashlib.sha256(chuoi.encode('utf-8')).hexdigest()


def kiem_google(id_token, client_ids):
    """ID token Google → claims (đã kiểm chữ ký, hạn, nơi cấp, audience, email đã xác minh). Test thay hàm này."""
    from google.auth import exceptions as ge
    from google.auth.transport import requests as greq
    from google.oauth2 import id_token as gid
    if not client_ids:
        raise LoiApi(503, 'chua_cau_hinh', 'Máy chủ chưa cấu hình client đăng nhập Google — báo quản trị.')
    try:
        tt = gid.verify_oauth2_token(id_token, greq.Request(), audience=list(client_ids))
    except (ValueError, ge.GoogleAuthError):
        raise LoiApi(401, TOKEN_SAI, 'Đăng nhập Google không hợp lệ hoặc đã hết hạn — đăng nhập lại.') from None
    if not tt.get('email') or not tt.get('email_verified'):
        raise LoiApi(401, TOKEN_SAI, 'Tài khoản Google chưa xác minh email — không dùng được.')
    return tt


def kiem_ban_app(request: Request):
    """→ mã số bản app trong header (None nếu không gửi). Có bản tối thiểu mà app gửi mã cũ hơn / mã sai → 426.
    Không gửi header thì không chặn: chỉ app Bá Nin (vỏ Tauri) gửi mã bản; lệnh day_len, máy thợ, Bá Nin Quét trên điện thoại không
    gửi — chặn cả chúng thì đặt bản tối thiểu là cắt hết các đường đó (lộ ra trên máy Oracle 15/11/2026)."""
    toi_thieu = request.app.state.cau_hinh.ban_toi_thieu
    gia_tri = request.headers.get(HEADER_BAN)
    if gia_tri is None:
        return None
    gia_tri = gia_tri.strip()
    ban = int(gia_tri) if gia_tri.isdigit() else None
    if toi_thieu and (ban is None or ban < toi_thieu):
        raise LoiApi(426, CAN_CAP_NHAT, 'App đã cũ — cập nhật bản mới rồi mở lại.', ban_toi_thieu=toi_thieu)
    return ban


def dang_nhap(phien, cau_hinh, claims, ten_thiet_bi, loai_thiet_bi, thiet_bi_id=None, ban_app=None, ma_ghep=None):
    """claims đã kiểm → (chuỗi phiên, PhienDangNhap, NguoiDung, ThietBi). thiet_bi_id: app đã có thiết bị từ lần trước (của đúng
    người này, chưa thu hồi, CÙNG loại vừa khai, không phải máy thợ) thì dùng lại, không thì tạo thiết bị mới — loại của một thiết bị
    không bao giờ đổi (trước 28/11/2026 dùng lại thì ghi đè loại: khóa thợ đổi được thành máy `windows` có phiên đầy đủ). ma_ghep: đăng
    nhập bằng mã ghép — mục đích của mã (MUC_DICH_MA_GHEP, người tạo chọn): 'cai_may_tho' → phiên của bộ cài (chi_cai_may_tho), mọi giá
    trị khác → phiên điện thoại (chi_dien_thoai); giới hạn đó theo mục đích của mã, không theo loại máy khách khai."""
    nd = phien.execute(select(M.NguoiDung).where(M.NguoiDung.email == claims['email'].strip().lower())).scalar()
    if nd is None:
        raise LoiApi(403, CHUA_DUOC_CAP, 'Gmail này chưa được cấp quyền dùng hệ thống — nhờ quản trị thêm.')
    if nd.khoa:
        raise LoiApi(403, CHUA_DUOC_CAP, 'Tài khoản đã bị khóa — liên hệ quản trị.')
    if not nd.ho_ten and claims.get('name'):
        nd.ho_ten = str(claims['name'])[:200]
    tb = None
    if thiet_bi_id is not None and ma_ghep != 'cai_may_tho':       # bộ cài: luôn thiết bị mới (routers/quan_tri_nguoi.thu_hoi dựa vào)
        tb = phien.execute(select(M.ThietBi).where(M.ThietBi.id == thiet_bi_id, M.ThietBi.nguoi_dung_id == nd.id,
                                                    M.ThietBi.loai == loai_thiet_bi, M.ThietBi.loai != 'tho',
                                                    M.ThietBi.thu_hoi_luc.is_(None))).scalar()
    if tb is None:
        tb = M.ThietBi(nguoi_dung_id=nd.id, ten=ten_thiet_bi, loai=loai_thiet_bi, ban_app=ban_app)
        phien.add(tb)
    else:
        tb.ten, tb.ban_app, tb.dung_cuoi_luc = ten_thiet_bi, ban_app, func.now()
    phien.flush()
    chuoi = secrets.token_urlsafe(32)
    cai = ma_ghep == 'cai_may_tho'
    dt = ma_ghep is not None and not cai
    han = (HAN_PHIEN_DIEN_THOAI if dt else HAN_PHIEN_CAI_MAY_THO if cai
           else min(timedelta(hours=cau_hinh.han_phien_web_gio), TRAN_PHIEN_WEB) if loai_thiet_bi == 'web'
           else timedelta(days=cau_hinh.han_phien_ngay))
    pdn = M.PhienDangNhap(thiet_bi_id=tb.id, bam=bam(chuoi), het_han_luc=func.now() + han, chi_dien_thoai=dt,
                          chi_cai_may_tho=cai)
    phien.add(pdn)
    phien.flush()
    phien.refresh(pdn)
    nhat_ky.ghi(phien, NguoiHienTai(nd, tb, pdn.id), 'dang_nhap', 'thiet_bi', tb.id, sau={'ten': tb.ten, 'loai': tb.loai})
    return chuoi, pdn, nd, tb


def lay_chuoi(request: Request):
    """→ (chuỗi phiên, đi bằng cookie không). Header Authorization: Bearer … có chuỗi thì dùng; không thì cookie phiên của bản web
    (bao_mat.TEN_COOKIE). Không có cả hai → ('', False); có cookie mà rỗng → ('', True)."""
    loai, _, chuoi = request.headers.get('Authorization', '').partition(' ')
    chuoi = chuoi.strip() if loai.lower() == 'bearer' else ''
    if chuoi:
        return chuoi, False
    c = bao_mat.cookie_cua(request.headers)
    return c or '', c is not None


def chuoi_phien(request: Request):
    """Chuỗi phiên của yêu cầu (header Authorization: Bearer …, không có thì cookie phiên) → '' khi không có."""
    return lay_chuoi(request)[0]


def kiem_cung_nguon(request: Request):
    """Chống CSRF cho yêu cầu đi bằng cookie: không do chính trang của máy chủ gửi → 403 khac_nguon."""
    if not bao_mat.cung_nguon(request.headers):
        raise LoiApi(403, KHAC_NGUON, CAU_KHAC_NGUON)


def kiem_dang_nhap_cookie(request: Request, loai_thiet_bi):
    """Đăng nhập xin giữ phiên bằng cookie (`cookie: true`): chỉ bản web (thiết bị `web`), và chỉ từ chính trang của máy chủ — trang lạ
    không đăng nhập hộ trình duyệt của người khác vào tài khoản của nó."""
    if loai_thiet_bi != 'web':
        raise LoiApi(422, DU_LIEU_SAI, 'Chỉ bản web giữ phiên bằng cookie.')
    kiem_cung_nguon(request)


def dat_cookie(response, chuoi, chi_dien_thoai):
    """Gắn Set-Cookie giữ chuỗi phiên vào trả lời. Phiên điện thoại (ghép mã) là cookie của phiên trình duyệt: như sessionStorage trước
    đây, quét mã xong dùng tới khi đóng trình duyệt; phiên Google giữ tới trần 30 ngày (CSDL vẫn quyết hạn thật)."""
    response.headers.append('set-cookie', bao_mat.cookie_phien(chuoi, None if chi_dien_thoai else GIAY_COOKIE_WEB))
    response.headers['Cache-Control'] = 'no-store'


def doi_sang_cookie(request: Request, response, phien, ai):
    """Phiên web cũ (chuỗi trong localStorage / sessionStorage, gửi bằng header — trước 01/12/2026) → đổi chuỗi mới, trả bằng cookie;
    chuỗi cũ còn GIU_CHUOI_CU như lần đổi định kỳ (thẻ khác còn chạy giao diện cũ không đứt ngay), rồi hết — bản chép chuỗi nằm lại
    trong bộ nhớ trình duyệt không dùng được nữa. Chỉ phiên web. Gửi bằng chuỗi vừa bị đổi (còn trong GIU_CHUOI_CU — thẻ khác cùng máy
    vừa đổi xong, cookie mới đã về trình duyệt): 409 da_chuyen_cookie, không đổi gì — giao diện chỉ bỏ chuỗi cũ, không đăng xuất."""
    if ai.thiet_bi.loai != 'web' or ai.chi_cai_may_tho:
        raise LoiApi(422, DU_LIEU_SAI, 'Chỉ bản web giữ phiên bằng cookie.')
    chuoi = chuoi_phien(request)
    P, moi = M.PhienDangNhap, secrets.token_urlsafe(32)
    kq = phien.execute(update(P).where(P.id == ai.phien_id, P.bam == bam(chuoi))
                       .values(bam_cu=P.bam, bam=bam(moi), xoay_luc=func.now()))
    if not kq.rowcount:                     # _nguoi đã nhận chuỗi này: nó là chuỗi vừa bị đổi (bam_cu)
        raise LoiApi(409, DA_CHUYEN_COOKIE, 'Phiên đã chuyển sang cookie ở thẻ khác.')
    phien.commit()                          # trước khi trả lời: máy khách nhận cookie là chuỗi mới đã có trong CSDL
    dat_cookie(response, moi, ai.chi_dien_thoai)


def _con_hieu_luc():
    """Điều kiện của phiên còn hiệu lực (PhienDangNhap nối ThietBi): chưa đăng xuất, chưa hết hạn, thiết bị chưa thu hồi; phiên web chưa
    quá trần (phiên tạo trước khi có trần mà hạn đã gia hạn quá trần cũng dừng ở trần)."""
    return (M.PhienDangNhap.ket_thuc_luc.is_(None), M.PhienDangNhap.het_han_luc > func.now(), M.ThietBi.thu_hoi_luc.is_(None),
            or_(M.ThietBi.loai != 'web', M.PhienDangNhap.tao_luc > func.now() - TRAN_PHIEN_WEB))


def _cu_con_dung():
    """Chuỗi trước lần đổi cuối của phiên (bam_cu) còn trong GIU_CHUOI_CU."""
    return M.PhienDangNhap.xoay_luc > func.now() - GIU_CHUOI_CU


def con_dung_duoc(phien, cac_bam):
    """Những băm chuỗi phiên trong `cac_bam` còn hiệu lực (chuỗi đang dùng, hay chuỗi vừa bị đổi còn trong GIU_CHUOI_CU) và người chưa
    bị khóa."""
    P = M.PhienDangNhap
    return {b for dong in phien.execute(
        select(P.bam, case((_cu_con_dung(), P.bam_cu))).join(M.ThietBi, M.ThietBi.id == P.thiet_bi_id)
        .join(M.NguoiDung, M.NguoiDung.id == M.ThietBi.nguoi_dung_id)
        .where(or_(P.bam.in_(cac_bam), P.bam_cu.in_(cac_bam)), M.NguoiDung.khoa.is_(False), *_con_hieu_luc())) for b in dong if b in cac_bam}


def tim_phien(phien, chuoi):
    """(PhienDangNhap, ThietBi, NguoiDung) của chuỗi phiên còn hiệu lực (chưa đăng xuất, chưa hết hạn, thiết bị chưa thu hồi; chuỗi
    đang dùng hay chuỗi vừa bị đổi còn trong GIU_CHUOI_CU) → None khi không có. Không xét người bị khóa (nơi gọi xét)."""
    if not chuoi:
        return None
    b = bam(chuoi)
    return phien.execute(
        select(M.PhienDangNhap, M.ThietBi, M.NguoiDung)
        .join(M.ThietBi, M.ThietBi.id == M.PhienDangNhap.thiet_bi_id)
        .join(M.NguoiDung, M.NguoiDung.id == M.ThietBi.nguoi_dung_id)
        .where(or_(M.PhienDangNhap.bam == b, and_(M.PhienDangNhap.bam_cu == b, _cu_con_dung())), *_con_hieu_luc())).first()


def _xoay(request, phien, pdn, chuoi, tu_cookie):
    """Phiên web, `GET TUYEN_XOAY` bằng chuỗi đang dùng (không phải chuỗi cũ), đã CHU_KY_XOAY từ lúc đăng nhập / lần đổi trước: đổi chuỗi
    mới, chuỗi cũ giữ GIU_CHUOI_CU. Commit NGAY (chỉ có các lệnh ghi của xác thực — mốc giờ): yêu cầu lỗi về sau không hoàn lại lần đổi mà
    máy khách đã nhận. Dòng đang bị yêu cầu khác giữ thì bỏ lượt (yêu cầu sau đổi). Chỉ khi có nơi gắn header (bao_mat.LopBaoMat).
    Yêu cầu đi bằng cookie: chuỗi mới về bằng Set-Cookie; bằng header: hai header chuỗi mới + đầu băm chuỗi cũ."""
    moi_ve = request.scope.get(KHOA_PHIEN_MOI)
    if moi_ve is None or request.method != 'GET' or getattr(request.scope.get('route'), 'path', None) != TUYEN_XOAY:
        return
    P, moi = M.PhienDangNhap, secrets.token_urlsafe(32)
    kq = phien.execute(update(P).where(P.id == select(P.id).where(P.id == pdn.id, P.bam == bam(chuoi),
                                                              func.coalesce(P.xoay_luc, P.tao_luc) < func.now() - CHU_KY_XOAY)
                                       .with_for_update(skip_locked=True).scalar_subquery())
                       .values(bam_cu=P.bam, bam=bam(moi), xoay_luc=func.now()))
    if kq.rowcount:
        phien.commit()
        if tu_cookie:
            moi_ve.append([('set-cookie', bao_mat.cookie_phien(moi, None if pdn.chi_dien_thoai else GIAY_COOKIE_WEB))])
        else:
            moi_ve.append([(HEADER_PHIEN_MOI, moi), (HEADER_PHIEN_CU, bam(chuoi)[:16])])


def nguoi_hien_tai(request: Request, phien=PHIEN):
    """Dependency: người + thiết bị của yêu cầu. Không có / sai / hết hạn → 401; người bị khóa → 403."""
    return _nguoi(request, phien, kiem_ban_app(request))


def nguoi_moi_ban(request: Request, phien=PHIEN):
    """Như nguoi_hien_tai nhưng KHÔNG chặn app cũ (426) — chỉ cho tuyến app dùng để tự cập nhật (routers/goi_ma.py)."""
    gia_tri = request.headers.get(HEADER_BAN, '').strip()
    return _nguoi(request, phien, int(gia_tri) if gia_tri.isdigit() else None)


def _nguoi(request, phien, ban):
    chuoi, tu_cookie = lay_chuoi(request)
    if not chuoi:
        raise LoiApi(401, CHUA_DANG_NHAP, 'Chưa đăng nhập.')
    if tu_cookie and request.method not in PHUONG_THUC_AN_TOAN:
        kiem_cung_nguon(request)
    dong = tim_phien(phien, chuoi)
    if dong is None:
        raise LoiApi(401, CHUA_DANG_NHAP, 'Phiên đăng nhập đã hết hạn hoặc thiết bị đã bị thu hồi — đăng nhập lại.')
    pdn, tb, nd = dong
    if nd.khoa:
        raise LoiApi(403, CHUA_DUOC_CAP, 'Tài khoản đã bị khóa — liên hệ quản trị.')
    if tb.loai == 'tho' and not tuyen_cua_tho(request):
        raise LoiApi(403, KHONG_DU_QUYEN, 'Khóa máy thợ chỉ dùng để nhận và làm việc trong hàng đợi.')
    if pdn.chi_dien_thoai and not tuyen_cua_dien_thoai(request):
        raise LoiApi(403, KHONG_DU_QUYEN, CAU_DIEN_THOAI)
    if pdn.chi_cai_may_tho and not tuyen_cua_cai_may_tho(request):
        raise LoiApi(403, KHONG_DU_QUYEN, CAU_CAI_MAY_THO)
    # dòng đang bị yêu cầu khác của cùng máy giữ (vd Mở trên Google Sheets, hàng chục giây) thì bỏ qua: chỉ là mốc giờ, không đáng chờ
    phien.execute(update(M.ThietBi).where(M.ThietBi.id == select(M.ThietBi.id)
                                          .where(M.ThietBi.id == tb.id, M.ThietBi.dung_cuoi_luc < func.now() - CHAM_DUNG_CUOI)
                                          .with_for_update(key_share=True, skip_locked=True).scalar_subquery())
                  .values(dung_cuoi_luc=func.now(), **({'ban_app': ban} if ban is not None else {})))
    if (tb.loai == 'web' or pdn.chi_dien_thoai) and not pdn.chi_cai_may_tho:     # phiên tạm của bộ cài: không gia hạn
        han = HAN_PHIEN_DIEN_THOAI if pdn.chi_dien_thoai else timedelta(hours=request.app.state.cau_hinh.han_phien_web_gio)
        moi_han = func.least(func.now() + han, M.PhienDangNhap.tao_luc + TRAN_PHIEN_WEB, type_=DateTime(timezone=True))
        phien.execute(update(M.PhienDangNhap).where(M.PhienDangNhap.id == select(M.PhienDangNhap.id)
                                                    .where(M.PhienDangNhap.id == pdn.id,
                                                           M.PhienDangNhap.het_han_luc < moi_han - CHAM_GIA_HAN)
                                                    .with_for_update(key_share=True, skip_locked=True).scalar_subquery())
                      .values(het_han_luc=moi_han))
    elif tb.loai == 'tho' and not pdn.chi_cai_may_tho:
        # khóa máy thợ: đẩy hạn ra lại tối đa mỗi giờ một lần; khóa cũ hạn dài hơn HAN_KHOA_THO thì rút về hạn này
        moi_han = func.now() + HAN_KHOA_THO
        phien.execute(update(M.PhienDangNhap).where(M.PhienDangNhap.id == select(M.PhienDangNhap.id)
                                                    .where(M.PhienDangNhap.id == pdn.id,
                                                           or_(M.PhienDangNhap.het_han_luc < moi_han - CHAM_GIA_HAN,
                                                               M.PhienDangNhap.het_han_luc > moi_han))
                                                    .with_for_update(key_share=True, skip_locked=True).scalar_subquery())
                      .values(het_han_luc=moi_han))
    if tb.loai == 'web':
        _xoay(request, phien, pdn, chuoi, tu_cookie)
    ai = NguoiHienTai(nd, tb, pdn.id, pdn.chi_dien_thoai, pdn.chi_cai_may_tho, tu_cookie)
    if request.method not in ('GET', 'HEAD', 'OPTIONS'):
        lich_su.dat(phien, ai, nguon='ocr' if tb.loai == 'tho' else 'tay')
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
    vai = phien.execute(select(M.QuyenDiaBan.vai).where(M.QuyenDiaBan.nguoi_dung_id == ai.nguoi.id,
                                                       M.QuyenDiaBan.dia_ban_id == dia_ban_id)).scalar()
    if vai is None or (can == 'sua' and vai != 'sua'):
        raise LoiApi(403, KHONG_DU_QUYEN, 'Bạn không có quyền ' + ('sửa' if can == 'sua' else 'xem') + ' ở địa bàn này.')
