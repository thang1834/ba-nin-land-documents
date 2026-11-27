"""Cấu hình máy chủ trung tâm: biến môi trường trước, rồi file .secrets/trung_tam.env (dòng KHÓA=giá trị, # là chú thích).

TRUNG_TAM_DB_URL   chuỗi kết nối SQLAlchemy của CSDL chạy (postgresql+psycopg://người:mật khẩu@máy:cổng/tên)
TRUNG_TAM_DB_THU   CSDL riêng cho pytest (tests/may_chu_trung_tam/) — bị xóa sạch bảng mỗi lượt test
TRUNG_TAM_GOOGLE_CLIENT_IDS   client ID OAuth của các app được nhận ID token (phân cách bằng dấu phẩy); không đặt thì lấy client
                   của .secrets/google_client.json (client Desktop mà giao diện cục bộ đang dùng)
TRUNG_TAM_BAN_TOI_THIEU   mã số bản app thấp nhất còn được dùng (header X-BaNin-Ban); 0 = không chặn (mặc định)
TRUNG_TAM_HAN_PHIEN_NGAY  số ngày một phiên đăng nhập còn hiệu lực (mặc định 30)
TRUNG_TAM_KHO_TEP  thư mục kho tệp trên đĩa máy chủ (PDF quét của hồ sơ — trung_tam/kho_tep.py); không đặt thì máy chủ vẫn chạy,
                   chỉ phần ảnh trang và lệnh nhap-ho-so báo chưa cấu hình
TRUNG_TAM_KHO_DRIVE_TOKEN  token Drive của tài khoản kho (file JSON — trung_tam/kho_drive.py): đặt thì Drive giữ bản gốc, thư mục kho
                   tệp chỉ là bộ đệm; không đặt thì kho tệp chỉ ở trên đĩa
TRUNG_TAM_KHO_TEP_TRAN_GB  trần bộ đệm kho tệp trên đĩa khi có Drive (mặc định 20)
TRUNG_TAM_NGUON_GOC   các nguồn gốc (Origin) của trang được gọi máy chủ từ trong app, phân cách dấu phẩy — trang giao diện của app
                   gọi thẳng máy chủ bằng fetch nên trình duyệt hỏi CORS; mặc định NGUON_GOC_APP (cửa sổ giao diện của app Bá Nin)
TRUNG_TAM_BAN_APP  thư mục giữ bản app Bá Nin đã phát hành (bộ cài + ban.json theo từng nền — trung_tam/routers/ban_app.py) để app
                   tự cập nhật; không đặt thì máy chủ luôn trả lời "không có bản mới"
TRUNG_TAM_GOOGLE_WEB_CLIENT_ID  client OAuth loại Web cho bản web (/lam-viec/ — trung_tam/routers/web.py): trang lấy qua
                   /api/v1/web/cau-hinh để hiện nút Đăng nhập bằng Google; tự nhận ID token của client này (thêm vào CLIENT_IDS).
                   Không đặt thì bản web báo chưa bật đăng nhập
TRUNG_TAM_HAN_PHIEN_WEB_GIO  số giờ một phiên đăng nhập bản web còn hiệu lực kể từ lần dùng cuối (mặc định 168 = 7 ngày)
TRUNG_TAM_WEB_GOC  địa chỉ gốc của bản web (https://banin.id.vn): mở / hay /lam-viec/ bằng tên khác của cùng máy chủ
                   (app.banin.id.vn — tên app gọi API) thì chuyển sang đó; không đặt thì không chuyển
TRUNG_TAM_WEB_DIST thư mục bản dựng giao diện phục vụ ở /lam-viec/ (mặc định ui/web/dist của bản mã đang chạy)
TRUNG_TAM_WEB_DIST_CU  bản dựng của BẢN TRƯỚC (mặc định <thư mục mã>/../cu/ui/web/dist — cap_nhat.sh giữ bản trước ở /opt/banin/cu tới
                   lần cập nhật sau): tệp assets/* không có trong bản đang chạy thì lấy ở đây, tab đang mở từ bản trước không vỡ
TRUNG_TAM_GOI_MA   thư mục giữ gói mã của thư mục Bá Nin đã phát hành (<loại>/goi.json + hai tệp ZIP — trung_tam/goi_ma.py) để app
                   cập nhật cả phần trang + bước xử lý; không đặt thì máy chủ trả "chưa phát hành". Thư mục con ban_tho/: bộ nhị phân
                   Rust Windows để máy thợ tự cập nhật (trung_tam/ban_tho.py, 28/11/2026)
TRUNG_TAM_YEU_CAU_CUNG_LUC  số yêu cầu giữ phiên CSDL cùng lúc (cổng — trung_tam/csdl.py Cong; mặc định 8, tối thiểu 1; phải thấp hơn
                   10 kết nối của bể: phần còn lại cho luồng sự kiện, tripod, việc nền — đặt bằng / lớn hơn số kết nối của bể là quay
                   lại hiện tượng kẹt cũ); yêu cầu tới sau xếp hàng
TRUNG_TAM_CHO_CONG_GIAY  xếp hàng ở cổng tối đa bấy nhiêu giây (mặc định 15) rồi nhận 503 `qua_tai` kèm Retry-After

File .secrets/trung_tam.env do trung_tam/tao_csdl_dev.ps1 ghi trên máy dev; trên máy chủ thật đặt biến môi trường của dịch vụ.
Chạy từ worktree (.claude/worktrees/<tên>) thì đọc file của thư mục dự án chính — nơi giữ mọi bí mật."""

import json
import os
from dataclasses import dataclass
from pathlib import Path

GOC = Path(__file__).resolve().parent.parent
TEN_FILE = 'trung_tam.env'
# Trang giao diện trong app Bá Nin: máy chủ giao diện trên máy (cửa sổ giao-dien của vỏ Tauri) và nội dung gói trong app (Windows / Mac)
NGUON_GOC_APP = ('http://127.0.0.1:8501', 'http://tauri.localhost', 'tauri://localhost')


def tep_env():
    """Đường dẫn .secrets/trung_tam.env sẽ đọc (có thể chưa tồn tại)."""
    tep = GOC / '.secrets' / TEN_FILE
    if not tep.is_file() and GOC.parent.name == 'worktrees' and GOC.parent.parent.name == '.claude':
        tep = GOC.parents[2] / '.secrets' / TEN_FILE
    return tep


def doc_env(tep=None):
    """{khóa: giá trị} trong file env; không có file → {}."""
    tep = Path(tep) if tep else tep_env()
    if not tep.is_file():
        return {}
    gia_tri = {}
    for dong in tep.read_text(encoding='utf-8').splitlines():
        dong = dong.strip()
        if dong and not dong.startswith('#') and '=' in dong:
            khoa, _, gt = dong.partition('=')
            gia_tri[khoa.strip()] = gt.strip()
    return gia_tri


def lay(khoa, mac_dinh=None):
    """Biến môi trường, không có thì file env, không có nữa thì mac_dinh."""
    return os.environ.get(khoa) or doc_env().get(khoa) or mac_dinh


def client_id_mac_dinh():
    """client_id của .secrets/google_client.json (cùng chỗ tìm như tep_env) — () khi không có file / file lạ."""
    tep = tep_env().parent / 'google_client.json'
    try:
        du_lieu = json.loads(tep.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return ()
    ma = (du_lieu.get('installed') or du_lieu.get('web') or {}).get('client_id')
    return (ma,) if ma else ()


@dataclass(frozen=True)
class CauHinh:
    db_url: str
    google_client_ids: tuple = ()
    ban_toi_thieu: int = 0
    han_phien_ngay: int = 30
    kho_tep: str = ''
    kho_drive_token: str = ''
    kho_tep_tran_gb: float = 20.0
    nguon_goc: tuple = NGUON_GOC_APP
    ban_app: str = ''
    goi_ma: str = ''
    google_web_client_id: str = ''
    han_phien_web_gio: int = 168
    web_dist: str = str(GOC / 'ui' / 'web' / 'dist')
    web_dist_cu: str = str(GOC.parent / 'cu' / 'ui' / 'web' / 'dist')
    web_goc: str = ''
    yeu_cau_cung_luc: int = 8
    cho_cong_giay: float = 15.0

    @classmethod
    def tu_moi_truong(cls):
        url = lay('TRUNG_TAM_DB_URL')
        if not url:
            raise SystemExit(f'Thiếu TRUNG_TAM_DB_URL (biến môi trường hoặc {tep_env()}) — trên máy dev chạy '
                             'trung_tam/tao_csdl_dev.ps1 một lần')
        ids = tuple(x.strip() for x in (lay('TRUNG_TAM_GOOGLE_CLIENT_IDS') or '').split(',') if x.strip()) or client_id_mac_dinh()
        web_id = (lay('TRUNG_TAM_GOOGLE_WEB_CLIENT_ID') or '').strip()
        if web_id and web_id not in ids:
            ids = (*ids, web_id)
        return cls(db_url=url, google_client_ids=ids, ban_toi_thieu=int(lay('TRUNG_TAM_BAN_TOI_THIEU', '0')),
                   han_phien_ngay=int(lay('TRUNG_TAM_HAN_PHIEN_NGAY', '30')), kho_tep=lay('TRUNG_TAM_KHO_TEP', ''),
                   kho_drive_token=lay('TRUNG_TAM_KHO_DRIVE_TOKEN', ''), kho_tep_tran_gb=float(lay('TRUNG_TAM_KHO_TEP_TRAN_GB', '20')),
                   nguon_goc=tuple(x.strip() for x in (lay('TRUNG_TAM_NGUON_GOC') or '').split(',') if x.strip()) or NGUON_GOC_APP,
                   ban_app=lay('TRUNG_TAM_BAN_APP', ''),
                   goi_ma=lay('TRUNG_TAM_GOI_MA', ''), google_web_client_id=web_id,
                   han_phien_web_gio=int(lay('TRUNG_TAM_HAN_PHIEN_WEB_GIO', '168')),
                   web_dist=lay('TRUNG_TAM_WEB_DIST', str(GOC / 'ui' / 'web' / 'dist')),
                   web_dist_cu=lay('TRUNG_TAM_WEB_DIST_CU', str(GOC.parent / 'cu' / 'ui' / 'web' / 'dist')),
                   web_goc=(lay('TRUNG_TAM_WEB_GOC') or '').strip().rstrip('/'),
                   # tối thiểu 1: đặt 0 thì mọi yêu cầu nhận 503
                   yeu_cau_cung_luc=max(1, int(lay('TRUNG_TAM_YEU_CAU_CUNG_LUC', '8'))),
                   cho_cong_giay=float(lay('TRUNG_TAM_CHO_CONG_GIAY', '15')))
