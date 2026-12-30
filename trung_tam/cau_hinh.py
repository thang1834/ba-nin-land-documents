"""Cấu hình máy chủ trung tâm: biến môi trường trước, rồi file .secrets/trung_tam.env (dòng KHÓA=giá trị, # là chú thích).

Mỗi biến khai MỘT lần ở ENV_TABLE (tên, kiểu, mặc định, khoảng hợp lệ, mô tả, có phải bí mật). Config.from_env dựng cấu hình từ bảng đó
và kiểm, chia hai nhóm. SAI (số không đọc được, thiếu / hỏng chuỗi kết nối — mã cũ cũng hỏng ngay ở các giá trị này): dừng với MỘT
thông báo liệt kê mọi biến sai (tên, giá trị — che nếu là bí mật, vì sao sai, ví dụ đúng), không traceback. ĐÁNG NGỜ (hạn phiên ngoài
khoảng, nan / inf, địa chỉ gốc sai dạng, token Drive / thư mục không dùng được — mã cũ vẫn chạy): máy chủ vẫn chạy với đúng giá trị đã đặt,
lúc khởi động (khoi_dong=True — trung_tam/ung_dung.py) ghi một khối mức ERROR vào nhật ký; tên TRUNG_TAM_* lạ, cặp biến thiếu, thư mục
chưa có thì nhắc mức WARNING. Bảng biến ở docs/may-chu-trung-tam.md mục 2 sinh từ ENV_TABLE (markdown_table — tests/test_tai_lieu_khop_ma.py
so hai bên).

python -m trung_tam.cau_hinh                   in cấu hình đang hiệu lực (che bí mật) rồi hai nhóm SAI / ĐÁNG NGỜ như lúc khởi động; mã thoát
                                               1 có biến SAI, 2 chỉ có dòng ĐÁNG NGỜ, 0 sạch — chạy trước khi đưa bản lên
python -m trung_tam.cau_hinh --bang-tai-lieu   in bảng biến (Markdown) để chép vào docs/may-chu-trung-tam.md mục 2

File .secrets/trung_tam.env do trung_tam/tao_csdl_dev.ps1 ghi trên máy dev; trên máy chủ thật đặt biến môi trường của dịch vụ.
Chạy từ worktree (.claude/worktrees/<tên>) thì đọc file của thư mục dự án chính — nơi giữ mọi bí mật."""

import argparse
import difflib
import json
import logging
import math
import os
import stat
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

LOG = logging.getLogger(__name__)
ROOT = Path(__file__).resolve().parent.parent
FILE_NAME = 'trung_tam.env'
# Nguồn gốc (Origin) được gọi máy chủ bằng fetch — bảo mật chặt #1034 (Walter chốt 28/12/2026): chỉ tên miền Bá Nin
# (banin.id.vn + tên con, https), localhost dev (Vite 5173; 127.0.0.1:8501 = cửa sổ giao diện cục bộ của app 0.3.0 – 0.6.x,
# gỡ khỏi mã nguồn 24/11/2026 nhưng máy còn app cũ vẫn gọi được — GIỮ tới khi nâng TRUNG_TAM_BAN_TOI_THIEU lên 700) và nội
# dung gói trong app Tauri. TRUNG_TAM_NGUON_GOC đặt nguồn ngoài danh sách này (kể cả "*") thì bị LỌC BỎ + cảnh báo lúc khởi
# động, không bao giờ trả Access-Control-Allow-Origin cho trang lạ. Hai bản phải khớp: rust/crates/may_chu/src/cau_hinh.rs.
APP_ORIGINS = ('https://banin.id.vn', 'http://127.0.0.1:8501', 'http://127.0.0.1:5173', 'http://localhost:5173',
                 'http://tauri.localhost', 'tauri://localhost')


def allowed_origin(x):
    """Nguồn gốc CORS được phép (#1034): https://banin.id.vn + tên con, http(s)://localhost|127.0.0.1[:cổng] (dev),
    http://tauri.localhost, tauri://localhost. Còn lại (kể cả "*") không được phép."""
    if x in ('http://tauri.localhost', 'tauri://localhost'):
        return True
    try:
        p = urlsplit(x)
        _ = p.port
    except ValueError:      # vd https://[ — nguồn sai dạng thì lọc bỏ + cảnh báo, không sập khởi động
        return False
    if p.scheme not in ('http', 'https') or not p.hostname or p.path or p.query or p.fragment or p.username or p.password:
        return False
    if p.hostname in ('localhost', '127.0.0.1'):
        return True
    return p.scheme == 'https' and (p.hostname == 'banin.id.vn' or p.hostname.endswith('.banin.id.vn'))
POOL_CONNECTION_COUNT = 10              # csdl.tao_engine: pool_size 5 + max_overflow 5 (tests/may_chu_trung_tam/test_cau_hinh.py so)
# Nhóm ĐÁNG NGỜ = giá trị mà mã trước 28/11/2026 vẫn nhận và chạy (hạn phiên ngoài khoảng, nan / inf, địa chỉ gốc sai dạng, token Drive hay
# thư mục không dùng được): chỉ báo, KHÔNG dừng — chưa ai soát /etc/banin/trung_tam.env thật, mà Alembic trong cap_nhat.sh đọc cấu hình sau
# khi dịch vụ đã dừng. True = nhóm này cũng dừng như nhóm SAI; chỉ bật sau khi `python -m trung_tam.cau_hinh` trên máy chủ thật sạch.
SUSPICIOUS_IS_TRUE = False
TABLE_START = ('<!-- bảng biến: sinh từ ENV_TABLE của trung_tam/cau_hinh.py, đừng sửa tay — sửa ở ENV_TABLE rồi chép lại kết quả của '
            '`python -X utf8 -m trung_tam.cau_hinh --bang-tai-lieu` -->')
TABLE_END = '<!-- hết bảng biến -->'
KINDS = {'ket_noi': 'chuỗi kết nối', 'chuoi': 'chuỗi', 'nguyen': 'số nguyên', 'thuc': 'số', 'danh_sach': 'danh sách, phân cách dấu phẩy',
        'thu_muc': 'thư mục', 'tep_json': 'tệp JSON', 'dia_chi': 'địa chỉ gốc'}


@dataclass(frozen=True)
class EnvVar:
    """Một biến môi trường — một dòng của ENV_TABLE."""
    name: str
    type: str                   # khóa của KIEU
    description: str                  # cột "Dùng cho" của bảng tài liệu (Markdown, đường dẫn tương đối tính từ docs/)
    attribute: str = ''        # thuộc tính của Config; '' = biến đọc ở nơi khác (doc_tai): chỉ liệt kê, không kiểm giá trị
    default: object = ''
    default_text: str = ''      # chữ ở bảng tài liệu khi mặc định không viết thẳng ra được (đường dẫn theo máy…)
    required: bool = False
    minimum: object = None    # ngoài [toi_thieu, toi_da] là ĐÁNG NGỜ — chỉ đặt cho giá trị chắc chắn làm hỏng chức năng
    maximum: object = None
    check_exists: bool = False          # thư mục của biến ĐÃ ĐẶT được kiểm lúc khởi động: chưa có = nhắc; không phải thư mục / thiếu quyền = ĐÁNG NGỜ
    needs_write: bool = False       # thư mục phải ghi được
    broken_hint: str = ''              # chức năng hỏng khi giá trị ĐÁNG NGỜ — nối sau "máy chủ vẫn chạy nhưng"
    choices: tuple = ()            # kiểu chuoi: chỉ nhận một trong các giá trị này — giá trị khác là ĐÁNG NGỜ
    secret: bool = False        # không bao giờ in giá trị
    example: str = ''
    read_at: str = ''


ENV_TABLE = (
    EnvVar('TRUNG_TAM_DB_URL', 'ket_noi', 'CSDL chạy, dạng `postgresql+psycopg://người:mật khẩu@máy:cổng/tên`', 'db_url', required=True,
         secret=True, example='postgresql+psycopg://người:mật khẩu@máy:cổng/tên'),
    EnvVar('TRUNG_TAM_DB_THU', 'ket_noi', 'CSDL riêng cho pytest — **bị xóa sạch** đầu mỗi lượt test, không trỏ vào CSDL thật', secret=True,
         read_at='tests/may_chu_trung_tam/conftest.py'),
    EnvVar('TRUNG_TAM_GOOGLE_CLIENT_IDS', 'danh_sach', 'Client ID OAuth của các app được nhận ID token', 'google_client_ids', (),
         'client của `.secrets/google_client.json`', example='1234-abc.apps.googleusercontent.com'),
    EnvVar('TRUNG_TAM_BAN_TOI_THIEU', 'nguyen', 'Mã số bản app thấp nhất còn dùng được (header `X-BaNin-Ban`); `0` = không chặn. Chỉ chặn yêu '
         'cầu **có** header mà mã thấp hơn / sai — không gửi header (lệnh `day_len`, máy thợ, Bá Nin Quét) thì không chặn',
         'min_app_version', 0, example='200'),
    EnvVar('TRUNG_TAM_HAN_PHIEN_NGAY', 'nguyen', 'Số ngày một phiên đăng nhập còn hiệu lực', 'session_days', 30, minimum=1, maximum=36500,
         broken_hint='phiên đăng nhập của app hết hạn ngay lúc tạo hoặc đăng nhập lỗi', example='30'),
    EnvVar('TRUNG_TAM_GOOGLE_WEB_CLIENT_ID', 'chuoi', 'Client OAuth loại *Web application* cho **bản web** (`/lam-viec/` — mục 5p): trang lấy '
         'qua `/api/v1/web/cau-hinh` để vẽ nút Đăng nhập bằng Google; máy chủ tự nhận ID token của client này (thêm vào '
         '`TRUNG_TAM_GOOGLE_CLIENT_IDS`). Không đặt thì bản web báo chưa bật đăng nhập và nút *Mở bản web* ở trang đầu mờ',
         'google_web_client_id', example='1234-web.apps.googleusercontent.com'),
    EnvVar('TRUNG_TAM_HAN_PHIEN_WEB_GIO', 'nguyen', 'Số giờ một phiên đăng nhập của bản web (thiết bị loại `web`) còn hiệu lực kể từ lần dùng '
         'cuối (168 = 7 ngày)', 'web_session_hours', 168, minimum=1, maximum=876000,
         broken_hint='phiên đăng nhập của bản web hết hạn ngay lúc tạo hoặc đăng nhập lỗi', example='168'),
    EnvVar('TRUNG_TAM_WEB_GOC', 'dia_chi', 'Địa chỉ gốc của bản web (`https://banin.id.vn`; dấu `/` cuối được bỏ). Đặt thì mở `/` (không truy '
         'vấn) hay `/lam-viec/…` bằng tên khác của cùng máy chủ (`app.banin.id.vn` — tên app gọi API) → `307` sang đây, giữ đường dẫn. '
         'Không đặt thì không chuyển. Chỉ đặt khi tên đó đã chạy (DNS + Caddy)', 'web_origin',
         broken_hint='mở trang đầu và /lam-viec/ bị chuyển hướng tới địa chỉ sai', example='https://banin.id.vn'),
    EnvVar('TRUNG_TAM_WEB_DIST', 'thu_muc', 'Thư mục bản dựng giao diện phục vụ ở `/lam-viec/` (`dua_len.py` gói kèm `ui/web/dist`)',
         'web_dist', str(ROOT / 'ui' / 'web' / 'dist'), '`ui/web/dist` của bản mã đang chạy', check_exists=True,
         broken_hint='bản web không mở được (404)', example='/opt/banin/app/ui/web/dist'),
    EnvVar('TRUNG_TAM_WEB_DIST_CU', 'thu_muc', 'Bản dựng của **bản trước** (`cap_nhat.sh` giữ bản trước ở `/opt/banin/cu` tới lần cập nhật '
         'sau): `assets/*` không có trong bản đang chạy thì lấy ở đây (mục 5p). Chưa có thư mục (lần cài đầu) cũng được',
         'old_web_dist', str(ROOT.parent / 'cu' / 'ui' / 'web' / 'dist'), '`<thư mục mã>/../cu/ui/web/dist`'),
    EnvVar('TRUNG_TAM_KHO_TEP', 'thu_muc', 'Thư mục kho tệp trên đĩa máy chủ (PDF quét của hồ sơ — mục 5d). Không đặt thì máy chủ vẫn chạy; '
         'ảnh trang trả 503 và lệnh `nhap-ho-so` dừng', 'file_store', check_exists=True, needs_write=True, broken_hint='không nhận, không mở được tệp hồ sơ',
         example='/var/lib/banin/kho_tep'),
    EnvVar('TRUNG_TAM_KHO_DRIVE_TOKEN', 'tep_json', 'Token Drive của tài khoản kho (cùng token sao lưu `/etc/banin/sao_luu_drive.json`). Đặt '
         'thì **Drive giữ bản gốc** của kho tệp, thư mục `TRUNG_TAM_KHO_TEP` chỉ là bộ đệm (mục 5d). Không đặt thì kho tệp chỉ ở trên đĩa '
         '(máy dev). Cũng là tài khoản giữ **bản Google Sheet cố định** của Báo cáo ngày (mục 5t) — không đặt thì tab không có nút Mở trên '
         'Google Sheets / Chia sẻ', 'drive_token',
         broken_hint='không dùng được Drive: tệp đã dọn khỏi đĩa không tải lại được, Google Sheet không mở được',
         example='/etc/banin/sao_luu_drive.json'),
    EnvVar('TRUNG_TAM_KHO_TEP_TRAN_GB', 'thuc', 'Trần bộ đệm kho tệp trên đĩa khi có Drive, GB (`0` hay số âm = không dọn bộ đệm)',
         'file_store_cap_gb', 20.0, broken_hint='bộ đệm kho tệp không được dọn', example='20'),
    EnvVar('TRUNG_TAM_NGUON_GOC', 'danh_sach', 'Các nguồn gốc (Origin) được gọi máy chủ bằng `fetch` — máy chủ trả header CORS cho đúng '
         'các nguồn gốc này (`ung_dung.py`, không cookie nên không bật `allow_credentials`). Bảo mật chặt #1034: chỉ nhận '
         '`https://banin.id.vn` + tên con, `localhost`/`127.0.0.1` (dev) và nguồn gốc Tauri của app; nguồn khác (kể cả `*`) bị lọc bỏ '
         '+ cảnh báo lúc khởi động. Mặc định `cau_hinh.NGUON_GOC_APP`', 'origins', APP_ORIGINS, '`cau_hinh.NGUON_GOC_APP`',
         example='https://banin.id.vn,http://tauri.localhost,tauri://localhost'),
    EnvVar('TRUNG_TAM_BAN_APP', 'thu_muc', 'Thư mục giữ bản app Bá Nin đã phát hành (bộ cài + `ban.json` theo từng nền) để app tự cập nhật — '
         'mục 5k. Không đặt thì máy chủ luôn trả lời "không có bản mới"', 'app_version_dir', check_exists=True,
         broken_hint='app không tự cập nhật được', example='/var/lib/banin/ban_app'),
    EnvVar('TRUNG_TAM_GOI_MA', 'thu_muc', 'Thư mục giữ gói mã của thư mục Bá Nin đã phát hành (`<loại>/goi.json` + các tệp ZIP) để app cập '
         'nhật cả phần trang + bước xử lý — mục 5l. Không đặt thì tuyến gói mã trả "chưa phát hành". Thư mục con `ban_tho/`: bộ '
         'nhị phân Rust Windows để máy thợ tự cập nhật — mục 5n', 'package_dir', check_exists=True,
         broken_hint='app không cập nhật được gói mã', example='/var/lib/banin/goi_ma'),
    EnvVar('TRUNG_TAM_YEU_CAU_CUNG_LUC', 'nguyen', 'Số yêu cầu được giữ phiên CSDL cùng lúc — cổng `csdl.Gate`, mục 11 (đặt nhỏ hơn 1 thì '
         'tính là 1). Phải thấp hơn 10 kết nối của bể (`csdl.tao_engine`: 5 + 5): phần còn lại dành cho luồng sự kiện, tripod, việc nền, '
         '`/suc-khoe` — **đặt bằng hoặc lớn hơn số kết nối của bể là quay lại hiện tượng kẹt cũ** (yêu cầu giữ kết nối chờ luồng, luồng '
         'chờ kết nối; máy chủ vẫn chạy, nhật ký có cảnh báo). Yêu cầu tới sau xếp hàng', 'max_concurrent_requests', 8, example='8'),
    EnvVar('TRUNG_TAM_CHO_CONG_GIAY', 'thuc', 'Một yêu cầu xếp hàng ở cổng tối đa bấy nhiêu giây rồi nhận `503 qua_tai` kèm `Retry-After`. '
         'Người chờ nằm trên vòng sự kiện, không tốn luồng hay kết nối, nên hạn để dài: lệnh ghi của bản web không tự thử lại, chờ được '
         'thì hơn nhận 503', 'gate_wait_seconds', 15.0, broken_hint='hạn xếp hàng ở cổng phiên CSDL không còn đúng', example='15'),
    EnvVar('TRUNG_TAM_CHAM_MS', 'nguyen', 'Ngưỡng **chậm**, mili-giây: yêu cầu (tới dòng đầu trả lời) hay câu SQL chạy lâu hơn thì ghi một dòng '
         '`yêu cầu chậm` / `truy vấn chậm` kèm mã yêu cầu vào nhật ký (`trung_tam/quan_sat.py`, mục 11a). `0` hay số âm = không ghi. Cửa '
         'Rust đọc cùng biến', 'slow_ms', 500, example='500'),
    EnvVar('TRUNG_TAM_HAN_LUU', 'chuoi', 'Tự dọn theo hạn lưu mỗi đêm (`python -m trung_tam.han_luu`, timer `banin-han-luu` — BM-13, '
         '[quan-tri-may-chu.md](quan-tri-may-chu.md) mục 3, *Hạn lưu*): `tat` = không làm gì, `thu` = chỉ liệt kê những gì quá hạn vào '
         'nhật ký, `bat` = xóa thật. Không đụng gì trên Drive', 'retention', 'tat', '`tat` (tắt)', choices=('tat', 'thu', 'bat'),
         broken_hint='tự dọn theo hạn lưu không chạy (tính như `tat`)', example='thu'),
    EnvVar('TRUNG_TAM_PHU_RUST', 'chuoi', 'Nhị phân Rust phủ danh sách phân loại (mục 5n; có thì dùng). `0` = luôn dùng bản Python. Máy chủ '
         'thật: đặt ở `/etc/banin/rust.env` (trỏ `/opt/banin/rust/hien_tai/…`), đổi bằng `banin-van-hanh rust bat\\|tat phu` — '
         '[quan-tri-may-chu.md](quan-tri-may-chu.md) mục 7; cùng cách cho các biến `BANIN_…_RUST` ở bảng dưới',
         default_text='`/opt/banin/rust/banin-phu-phan-loai`', read_at='trung_tam/phan_loai_sheet.py'),
    EnvVar('TRUNG_TAM_SO_NEN_CU', 'chuoi', '`1` = máy làm việc ghi sổ theo dõi nền theo đường cũ (vùng tạm xlsx + script Bước 5, chậm) — '
         'đường lùi của mục 5h. Không đặt thì đi thẳng trên CSDL', read_at='trung_tam/so_nen.py'),
    EnvVar('TRUNG_TAM_SO_DO_TEP', 'chuoi', 'Tệp `banin-api` ghi ảnh số đo theo tuyến (tối đa một lần mỗi phút) cho `banin-van-hanh '
         'kiem-tra` báo khi vượt ngưỡng và gửi bảng 10 tuyến chậm nhất mỗi tuần (PC-1, [quan-tri-may-chu.md](quan-tri-may-chu.md) mục 4). '
         'Máy chủ thật: `/var/lib/banin/so_do.json` (chỗ kiem-tra đọc). Không đặt thì không ghi', example='/var/lib/banin/so_do.json',
         read_at='trung_tam/quan_sat.py'),
    EnvVar('TRUNG_TAM_NEN_HANG_VIEC', 'chuoi', '`1` = dò thẻ trang GT, đưa file Báo cáo ngày lên Google Sheet và xóa khỏi đĩa ảnh Dọn ảnh cũ '
         'vừa bỏ là việc trong hàng việc (máy '
         'làm việc `banin-tho` làm — tiến trình API chết giữa chừng không mất), báo máy tính tripod ghi cùng giao dịch nhận ảnh (KT-5 phần 2, '
         '[quan-tri-may-chu.md](quan-tri-may-chu.md) mục 8). Không đặt thì chạy nền trong tiến trình API như trước',
         read_at='trung_tam/viec.py'),
    EnvVar('TRUNG_TAM_ANH_SO', 'chuoi', 'Chạy song song việc ảnh trên máy thợ (GĐ B của *Đẩy xử lý ảnh / PDF / OCR sang máy thợ*, '
         '[ke-hoach-rust.md](ke-hoach-rust.md) GĐ5 — 01/12/2026): `gt` (dò thẻ trang GT — cần cả `TRUNG_TAM_NEN_HANG_VIEC=1`), `bia` (đọc '
         'mã bìa — máy thợ cần rapidocr + onnxruntime trong Python của máy, chỉ đặt khi có), `nhan` (so nhãn mờ / tối — GĐ C: mỗi trang vừa '
         'nhận, sau khi trả lời, bản Rust `banin_loi.anh_do_anh_tep` tính trên byte gốc cạnh bản Python, ghi một việc so đã xong; cần '
         '`libbanin_loi.so` có hàm đó), `1` = chỉ `gt`, nhiều mục cách dấu phẩy. Mỗi việc `do_gt` / `doc_bia` xếp thêm việc '
         '`anh_trang` chế độ so cho máy thợ (`banin-tho --loai anh_trang`): máy chủ vẫn làm và ghi như cũ, máy thợ chỉ ghi kết quả vào '
         'việc của nó (`POST /tho/viec/{id}/anh-so`); so bằng `python -m trung_tam.anh_so` (mục 10, đoạn *Tuyến chỉ có bản Rust*). Không '
         'đặt thì như trước',
         read_at='trung_tam/tiep_nhan.py'),
    EnvVar('TRUNG_TAM_PHIEN', 'chuoi', 'Chuỗi phiên đăng nhập cho lệnh `day_len` và `tho dang-ky` chạy ở **máy quản trị** (mục 5i) khi không '
         'dùng phiên của app Bá Nin — không phải biến của máy chủ', secret=True, read_at='trung_tam/day_len.py'),
    EnvVar('TRUNG_TAM_KHOA_THO', 'chuoi', 'Khóa thợ của **máy thợ** (mục 5n) khi không lấy từ Windows Credential Manager — không phải biến '
         'của máy chủ', secret=True, read_at='trung_tam/tho.py'),
)
_DEFAULTS = {b.attribute: b.default for b in ENV_TABLE if b.attribute}


def env_file():
    """Đường dẫn .secrets/trung_tam.env sẽ đọc (có thể chưa tồn tại)."""
    file = ROOT / '.secrets' / FILE_NAME
    if not file.is_file() and ROOT.parent.name == 'worktrees' and ROOT.parent.parent.name == '.claude':
        file = ROOT.parents[2] / '.secrets' / FILE_NAME
    return file


def read_env(file=None):
    """{khóa: giá trị} trong file env; không có file → {}."""
    file = Path(file) if file else env_file()
    if not file.is_file():
        return {}
    value = {}
    for row in file.read_text(encoding='utf-8').splitlines():
        row = row.strip()
        if row and not row.startswith('#') and '=' in row:
            key, _, gt = row.partition('=')
            value[key.strip()] = gt.strip()
    return value


def get(key, default=None):
    """Biến môi trường, không có thì file env, không có nữa thì mac_dinh."""
    return os.environ.get(key) or read_env().get(key) or default


def default_client_id():
    """client_id của .secrets/google_client.json (cùng chỗ tìm như tep_env) — () khi không có file / file lạ."""
    file = env_file().parent / 'google_client.json'
    try:
        data = json.loads(file.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return ()
    ma = (data.get('installed') or data.get('web') or {}).get('client_id')
    return (ma,) if ma else ()


def connection_summary(url):
    """Chuỗi kết nối → 'loại · máy <máy[:cổng]> · CSDL <tên>' — không người dùng, không mật khẩu. Không chắc tách đúng (mật khẩu có ký tự
    lạ) thì không in gì của chuỗi."""
    try:
        u = urlsplit(url)
        machine, port = u.hostname or parse_qs(u.query).get('host', [''])[0], u.port
    except ValueError:
        return '(không tách được — ẩn)'
    if not u.scheme or '@' in u.path + u.query + u.fragment:
        return '(không tách được — ẩn)'
    return f'{u.scheme} · máy {machine or "?"}{f":{port}" if port else ""} · CSDL {u.path.lstrip("/") or "?"}'


def _show(b, worker):
    """Giá trị thô của một biến để in ra: bí mật thì không bao giờ in."""
    if b.secret:
        return '(ẩn)'
    return worker if len(worker) <= 120 else worker[:120] + '…'


def _range(b):
    if b.choices:
        return 'một trong ' + ', '.join(f'`{x}`' for x in b.choices)
    if b.minimum is not None and b.maximum is not None:
        return f'từ {b.minimum} đến {b.maximum}'
    return f'từ {b.minimum} trở lên' if b.minimum is not None else f'không quá {b.maximum}' if b.maximum is not None else ''


def _change(b, worker):
    """Giá trị thô (đã đặt) → (giá trị của thuộc tính, mức '' | 'loi' | 'ngo', câu). 'loi': mã trước 28/11/2026 cũng hỏng ngay ở giá trị này
    (int() / float() ném ValueError, SQLAlchemy không đọc được chuỗi kết nối). 'ngo': mã cũ vẫn chạy — GIỮ NGUYÊN giá trị người đặt, không kẹp."""
    if b.type in ('nguyen', 'thuc'):
        try:
            number = int(worker) if b.type == 'nguyen' else float(worker)
        except ValueError:
            return b.default, 'loi', f'phải là số{" nguyên" if b.type == "nguyen" else ""}, không kèm chữ hay đơn vị'
        if isinstance(number, float) and not math.isfinite(number):
            return number, 'ngo', 'không phải số hữu hạn'
        if (b.minimum is not None and number < b.minimum) or (b.maximum is not None and number > b.maximum):
            return number, 'ngo', f'ngoài khoảng {_range(b)}'
        return number, '', ''
    if b.type == 'danh_sach':
        return tuple(x.strip() for x in worker.split(',') if x.strip()), '', ''
    if b.type == 'chuoi':
        if b.choices and worker.strip() not in b.choices:
            return worker.strip(), 'ngo', f'phải là {_range(b)}'
        return worker.strip(), '', ''
    if b.type == 'dia_chi':
        root = worker.strip().rstrip('/')
        try:
            u = urlsplit(root)
            u.port                                                  # noqa: B018 — cổng không phải số → ValueError
            wrong = u.scheme not in ('http', 'https') or not u.hostname or u.path or u.query or u.fragment or u.username
        except ValueError:
            wrong = True
        return root, 'ngo' if root and wrong else '', 'không phải địa chỉ gốc dạng https://tên-miền[:cổng] (có http:// hay https://, không có đường dẫn)'
    if b.type == 'ket_noi':
        from sqlalchemy.engine import make_url                      # đúng phép đọc của create_engine (csdl.tao_engine)
        from sqlalchemy.exc import ArgumentError
        try:
            make_url(worker)
        except (ArgumentError, ValueError):                         # cổng không phải số: make_url ném ValueError
            return worker, 'loi', 'không phải chuỗi kết nối (dạng `loại://…`)'
    return worker, '', ''


def _check_path(b, path):
    """Tệp / thư mục của một biến đã đặt → (mức 'ngo' | 'canh_bao' | '', tình trạng viết ngắn). "Chưa có" chỉ khi hệ thống nói đúng là
    không có (FileNotFoundError); stat hỏng vì lý do khác — thường là người dùng dịch vụ không đi qua được thư mục cha — là thiếu quyền,
    không phải chưa có (Path.exists() trả False cho cả hai)."""
    p = Path(path)
    try:
        try:
            mode = os.stat(p).st_mode
        except (FileNotFoundError, NotADirectoryError):
            mode = None
        except (OSError, ValueError):                               # ValueError: đường dẫn có ký tự NUL
            return 'ngo', 'không truy cập được đường dẫn này (thiếu quyền ở thư mục cha?)'
        if b.type == 'tep_json':
            if mode is None or not stat.S_ISREG(mode):
                return 'ngo', 'không có tệp này'
            try:
                data = json.loads(p.read_text(encoding='utf-8'))
            except ValueError:
                return 'ngo', 'tệp không phải JSON'
            return ('', 'đọc được') if isinstance(data, dict) else ('ngo', 'tệp không phải JSON của token')
        if mode is None:
            return 'canh_bao', 'chưa có thư mục này'
        if not stat.S_ISDIR(mode):
            return 'ngo', 'không phải thư mục'
        if not os.access(p, os.R_OK | os.X_OK | (os.W_OK if b.needs_write else 0)):
            return 'ngo', f'người dùng đang chạy không có quyền đọc{" / ghi" if b.needs_write else ""}'
    except OSError:
        return 'ngo', 'người dùng đang chạy không đọc được'
    return '', 'có' + (', ghi được' if b.needs_write else '')


def read_table(start=False):
    """Đọc mọi biến của ENV_TABLE → (gia_tri {thuộc tính: giá trị}, tho {tên biến: (giá trị thô | None, nơi lấy)}, loi, dang_ngo, canh_bao).
    loi, dang_ngo: [(Bien, giá trị để in, vì sao)]. loi (SAI): cấu hình không dùng được — máy chủ không khởi động, như mã trước 28/11/2026
    cũng hỏng ở đúng các giá trị đó. dang_ngo (ĐÁNG NGỜ): giá trị mã cũ vẫn chạy nhưng làm hỏng một chức năng — báo, giữ nguyên giá trị
    (DANG_NGO_LA_DUNG = True thì chuyển hết sang loi). canh_bao: câu nhắc nhẹ hơn (tên lạ, cặp biến, thư mục chưa có). khoi_dong: kiểm
    cả tệp / thư mục."""
    file = read_env()
    value, worker, error, suspicious, warning = {}, {}, [], [], []
    for b in ENV_TABLE:
        # như lay(): chuỗi trống coi như không đặt
        t, place = os.environ.get(b.name) or None, 'biến môi trường'
        if t is None:
            t, place = file.get(b.name) or None, 'tệp env'
        worker[b.name] = (t, place if t is not None else '')
        if not b.attribute:
            continue
        if t is None:
            value[b.attribute] = b.default
            if b.required:
                error.append((b, '', 'chưa đặt — trên máy dev chạy trung_tam/tao_csdl_dev.ps1 một lần'))
            continue
        value[b.attribute], item, message = _change(b, t)
        if not item and start and (b.check_exists or b.type == 'tep_json'):
            item, message = _check_path(b, t)
        if item == 'loi':
            error.append((b, _show(b, t), message))
        elif item == 'ngo':
            suspicious.append((b, _show(b, t), f'{message} — máy chủ vẫn chạy nhưng {b.broken_hint}'))
        elif item:
            warning.append(f'{b.name}={t}: {message}')
    land = {b.name for b in ENV_TABLE if worker[b.name][0] is not None}
    web_id = value['google_web_client_id']
    ids = value['google_client_ids'] or default_client_id()
    value['google_client_ids'] = (*ids, web_id) if web_id and web_id not in ids else ids
    value['origins'] = value['origins'] or APP_ORIGINS
    number_wait = value['max_concurrent_requests']
    value['max_concurrent_requests'] = max(1, number_wait)                # tối thiểu 1: đặt 0 thì mọi yêu cầu nhận 503

    # Đáng ngờ nhưng máy chủ vẫn chạy được như trước: chỉ cảnh báo
    if number_wait < 1:
        warning.append(f'TRUNG_TAM_YEU_CAU_CUNG_LUC={number_wait}: nhỏ hơn 1, tính là 1')
    if number_wait >= POOL_CONNECTION_COUNT:
        warning.append(f'TRUNG_TAM_YEU_CAU_CUNG_LUC={number_wait}: bằng / lớn hơn {POOL_CONNECTION_COUNT} kết nối của bể CSDL — nhiều yêu cầu cùng lúc '
                        'là kẹt như trước khi có cổng; đặt thấp hơn (mặc định 8)')
    if value['min_app_version'] < 0:
        warning.append(f'TRUNG_TAM_BAN_TOI_THIEU={value["min_app_version"]}: số âm, không chặn bản app nào (như 0)')
    if value['gate_wait_seconds'] < 0:
        warning.append(f'TRUNG_TAM_CHO_CONG_GIAY={value["gate_wait_seconds"]:g}: số âm, cổng đầy là trả 503 ngay (như 0)')
    if 'TRUNG_TAM_KHO_DRIVE_TOKEN' in land and value['file_store_cap_gb'] <= 0:
        warning.append(f'TRUNG_TAM_KHO_TEP_TRAN_GB={value["file_store_cap_gb"]:g}: không dọn bộ đệm kho tệp — đĩa đầy dần')
    # Bảo mật chặt #1034: lọc cứng nguồn gốc CORS ngoài tên miền Bá Nin / localhost dev / Tauri (kể cả "*") — cảnh báo
    # từng nguồn bị bỏ, máy chủ vẫn chạy với phần còn lại (trống thì về mặc định), không dừng dịch vụ vì env cũ.
    keep = tuple(x for x in value['origins'] if allowed_origin(x))
    for x in value['origins']:
        if x not in keep:
            warning.append(f'TRUNG_TAM_NGUON_GOC có "{x}": ngoài tên miền Bá Nin / localhost dev / Tauri — đã lọc bỏ, '
                            'trình duyệt ở nguồn gốc đó không gọi được máy chủ (bảo mật chặt #1034)')
    value['origins'] = keep or APP_ORIGINS
    if not value['google_client_ids']:
        warning.append('Không có client ID Google nào (TRUNG_TAM_GOOGLE_CLIENT_IDS, TRUNG_TAM_GOOGLE_WEB_CLIENT_ID trống và không có '
                        '.secrets/google_client.json) — không ai đăng nhập mới được')
    # Biến đi theo cặp
    if 'TRUNG_TAM_KHO_DRIVE_TOKEN' in land and 'TRUNG_TAM_KHO_TEP' not in land:
        warning.append('Đặt TRUNG_TAM_KHO_DRIVE_TOKEN mà thiếu TRUNG_TAM_KHO_TEP: Drive chỉ dùng cho Google Sheet, máy chủ không có kho tệp')
    if 'TRUNG_TAM_KHO_TEP_TRAN_GB' in land and 'TRUNG_TAM_KHO_DRIVE_TOKEN' not in land:
        warning.append('Đặt TRUNG_TAM_KHO_TEP_TRAN_GB mà thiếu TRUNG_TAM_KHO_DRIVE_TOKEN: trần bộ đệm chỉ có tác dụng khi Drive giữ bản gốc')
    if value['web_origin'] and not web_id:
        warning.append('Đặt TRUNG_TAM_WEB_GOC mà thiếu TRUNG_TAM_GOOGLE_WEB_CLIENT_ID: chuyển sang tên của bản web nhưng bản web chưa bật '
                        'đăng nhập')
    dist = value['web_dist']                                  # os.path.*: không ném lỗi khi thiếu quyền (Path.is_dir trước 3.12 thì ném)
    if start and 'TRUNG_TAM_WEB_DIST' in land and os.path.isdir(dist) and not os.path.isfile(os.path.join(dist, 'index.html')):
        warning.append(f'TRUNG_TAM_WEB_DIST={value["web_dist"]}: thư mục chưa có index.html — bản web báo chưa có bản dựng')
    # Tên TRUNG_TAM_* không có trong bảng: thường là gõ nhầm tên, máy chủ đang chạy với mặc định
    table_name = [b.name for b in ENV_TABLE]
    for name in sorted(k for k in {*os.environ, *file} if k.startswith('TRUNG_TAM_') and k not in table_name):
        attach = difflib.get_close_matches(name[10:], [t[10:] for t in table_name], 1, 0.75)      # so phần sau TRUNG_TAM_
        warning.append(f'{name}: không có biến nào tên này — máy chủ bỏ qua' + (f' (có phải TRUNG_TAM_{attach[0]}?)' if attach else ''))
    if SUSPICIOUS_IS_TRUE:
        error, suspicious = error + suspicious, []
    return value, worker, error, suspicious, warning


def _row(items):
    """Mỗi biến của loi / dang_ngo một dòng: tên, giá trị (bí mật đã ẩn), vì sao, ví dụ đúng."""
    return [f'  - {b.name}{f"={show}" if show else ""}: {position_copy}.' + (f' Ví dụ: {b.name}={b.example}' if b.example else '') for b, show, position_copy in items]


def _fix_hint():
    file = env_file()
    return f'biến môi trường hoặc {file}' if file.is_file() else 'biến môi trường của dịch vụ — máy chủ thật: /etc/banin/trung_tam.env'


def error_message(error):
    """Một thông báo cho mọi biến sai."""
    return f'Cấu hình máy chủ trung tâm sai {len(error)} biến — sửa ({_fix_hint()}) rồi chạy lại:\n' + '\n'.join(_row(error))


def suspicious_message(suspicious):
    """Một khối cho mọi biến đáng ngờ (nhật ký lúc khởi động, mức ERROR)."""
    return (f'Cấu hình máy chủ trung tâm ĐÁNG NGỜ {len(suspicious)} biến — máy chủ vẫn chạy; sửa ({_fix_hint()}) rồi khởi động lại:\n'
            + '\n'.join(_row(suspicious)))


@dataclass(frozen=True)
class Config:
    db_url: str
    google_client_ids: tuple = _DEFAULTS['google_client_ids']
    min_app_version: int = _DEFAULTS['min_app_version']
    session_days: int = _DEFAULTS['session_days']
    file_store: str = _DEFAULTS['file_store']
    drive_token: str = _DEFAULTS['drive_token']
    file_store_cap_gb: float = _DEFAULTS['file_store_cap_gb']
    origins: tuple = _DEFAULTS['origins']
    app_version_dir: str = _DEFAULTS['app_version_dir']
    package_dir: str = _DEFAULTS['package_dir']
    google_web_client_id: str = _DEFAULTS['google_web_client_id']
    web_session_hours: int = _DEFAULTS['web_session_hours']
    web_dist: str = _DEFAULTS['web_dist']
    old_web_dist: str = _DEFAULTS['old_web_dist']
    web_origin: str = _DEFAULTS['web_origin']
    max_concurrent_requests: int = _DEFAULTS['max_concurrent_requests']
    gate_wait_seconds: float = _DEFAULTS['gate_wait_seconds']
    slow_ms: int = _DEFAULTS['slow_ms']
    retention: str = _DEFAULTS['retention']

    @classmethod
    def from_env(cls, start=False):
        """Cấu hình từ biến môi trường + file env; có biến SAI → SystemExit với một thông báo liệt kê hết (cau_loi). khoi_dong=True
        (máy chủ API sắp nhận yêu cầu): kiểm cả tệp / thư mục; biến ĐÁNG NGỜ ghi một khối mức ERROR vào nhật ký (máy chủ vẫn chạy với
        đúng giá trị đã đặt), câu nhắc nhẹ hơn ghi mức WARNING."""
        value, _, error, suspicious, warning = read_table(start)
        if error:
            raise SystemExit(error_message(error) + '\nXem cả cấu hình đang hiệu lực: python -X utf8 -m trung_tam.cau_hinh')
        if start:
            if suspicious:
                LOG.error('%s', suspicious_message(suspicious))
            for message in warning:
                LOG.warning('cấu hình: %s', message)
        return cls(**value)


def markdown_table():
    """Bảng biến của docs/may-chu-trung-tam.md mục 2 (giữa DAU_BANG và CUOI_BANG)."""
    row = ['| Biến | Kiểu · mặc định · hợp lệ | Dùng cho |', '|---|---|---|']
    for b in ENV_TABLE:
        md = 'bắt buộc' if b.required else f'mặc định {b.default_text or f"`{b.default:g}`"}' if b.default_text or b.default != '' else 'không đặt'
        cell = ' · '.join(x for x in (KINDS[b.type] + (', bí mật' if b.secret else ''), md, _range(b)) if x)
        row.append(f'| `{b.name}` | {cell} | {b.description}' + (f'. Đọc tại `{b.read_at}`, không qua bảng kiểm' if b.read_at else '') + ' |')
    return '\n'.join(row)


def print_config(in_ra=print):
    """In cấu hình đang hiệu lực (che bí mật) rồi hai nhóm SAI / ĐÁNG NGỜ → mã thoát: 1 có biến SAI, 2 chỉ có dòng ĐÁNG NGỜ, 0 sạch."""
    value, worker, error, suspicious, warning = read_table(start=True)
    file, wrong = env_file(), {b.name for b, _, _ in error}
    in_ra(f'Cấu hình máy chủ trung tâm đang hiệu lực — biến môi trường trước, rồi {file} ({"có" if file.is_file() else "chưa có"}):')
    for b in ENV_TABLE:
        t, place = worker[b.name]
        if t is None and not b.attribute:
            continue
        if b.name in wrong:
            show = '(sai — xem cuối)'
        elif b.type == 'ket_noi':
            show = connection_summary(t)
        elif b.secret:
            show = '(đã đặt — ẩn)'
        elif not b.attribute:
            show = _show(b, t)
        else:
            gt = value[b.attribute]
            show = ', '.join(gt) if isinstance(gt, tuple) else f'{gt:g}' if isinstance(gt, float) else str(gt)
            show = show or '(không đặt)'
            if show != '(không đặt)' and b.type in ('thu_muc', 'tep_json'):
                show += f' ({_check_path(b, gt)[1]})'
        in_ra(f'  {b.name} = {show}   [{place or "mặc định"}]' + (f' — đọc tại {b.read_at}' if b.read_at else ''))
    if error:
        in_ra(f'SAI (máy chủ sẽ không khởi động) — {len(error)} biến:')
        for row in _row(error):
            in_ra(row)
    if suspicious or warning:
        in_ra(f'ĐÁNG NGỜ (máy chủ vẫn chạy nhưng có chức năng hỏng hoặc chạy khác ý) — {len(suspicious) + len(warning)} dòng:')
        for row in _row(suspicious) + [f'  - {message}' for message in warning]:
            in_ra(row)
    in_ra('Cấu hình SAI — sửa các dòng SAI rồi chạy lại.' if error else
          'Cấu hình dùng được, còn dòng ĐÁNG NGỜ — sửa trước khi đưa bản lên / khởi động lại.' if suspicious or warning else 'Cấu hình hợp lệ.')
    return 1 if error else 2 if suspicious or warning else 0


def main(argv=None):
    p = argparse.ArgumentParser(prog='python -m trung_tam.cau_hinh', description='In cấu hình máy chủ trung tâm đang hiệu lực (che bí mật) '
                                'và kiểm như lúc khởi động')
    p.add_argument('--bang-tai-lieu', action='store_true', help='in bảng biến (Markdown) của docs/may-chu-trung-tam.md mục 2 rồi thoát')
    a = p.parse_args(argv)
    if a.bang_tai_lieu:
        print(markdown_table())
        return 0
    return print_config()


if __name__ == '__main__':
    raise SystemExit(main())
