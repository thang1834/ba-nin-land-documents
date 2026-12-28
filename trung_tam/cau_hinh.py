"""Cấu hình máy chủ trung tâm: biến môi trường trước, rồi file .secrets/trung_tam.env (dòng KHÓA=giá trị, # là chú thích).

Mỗi biến khai MỘT lần ở BANG (tên, kiểu, mặc định, khoảng hợp lệ, mô tả, có phải bí mật). CauHinh.tu_moi_truong dựng cấu hình từ bảng đó
và kiểm, chia hai nhóm. SAI (số không đọc được, thiếu / hỏng chuỗi kết nối — mã cũ cũng hỏng ngay ở các giá trị này): dừng với MỘT
thông báo liệt kê mọi biến sai (tên, giá trị — che nếu là bí mật, vì sao sai, ví dụ đúng), không traceback. ĐÁNG NGỜ (hạn phiên ngoài
khoảng, nan / inf, địa chỉ gốc sai dạng, token Drive / thư mục không dùng được — mã cũ vẫn chạy): máy chủ vẫn chạy với đúng giá trị đã đặt,
lúc khởi động (khoi_dong=True — trung_tam/ung_dung.py) ghi một khối mức ERROR vào nhật ký; tên TRUNG_TAM_* lạ, cặp biến thiếu, thư mục
chưa có thì nhắc mức WARNING. Bảng biến ở docs/may-chu-trung-tam.md mục 2 sinh từ BANG (bang_markdown — tests/test_tai_lieu_khop_ma.py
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
GOC = Path(__file__).resolve().parent.parent
TEN_FILE = 'trung_tam.env'
# Nguồn gốc (Origin) được gọi máy chủ bằng fetch — bảo mật chặt #1034 (Walter chốt 28/12/2026): chỉ tên miền Bá Nin
# (banin.id.vn + tên con, https), localhost dev (Vite 5173; 127.0.0.1:8501 = cửa sổ giao diện cục bộ của app 0.3.0 – 0.6.x,
# gỡ khỏi mã nguồn 24/11/2026 nhưng máy còn app cũ vẫn gọi được — GIỮ tới khi nâng TRUNG_TAM_BAN_TOI_THIEU lên 700) và nội
# dung gói trong app Tauri. TRUNG_TAM_NGUON_GOC đặt nguồn ngoài danh sách này (kể cả "*") thì bị LỌC BỎ + cảnh báo lúc khởi
# động, không bao giờ trả Access-Control-Allow-Origin cho trang lạ. Hai bản phải khớp: rust/crates/may_chu/src/cau_hinh.rs.
NGUON_GOC_APP = ('https://banin.id.vn', 'http://127.0.0.1:8501', 'http://127.0.0.1:5173', 'http://localhost:5173',
                 'http://tauri.localhost', 'tauri://localhost')


def nguon_goc_duoc_phep(x):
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
SO_KET_NOI_BE = 10              # csdl.tao_engine: pool_size 5 + max_overflow 5 (tests/may_chu_trung_tam/test_cau_hinh.py so)
# Nhóm ĐÁNG NGỜ = giá trị mà mã trước 28/11/2026 vẫn nhận và chạy (hạn phiên ngoài khoảng, nan / inf, địa chỉ gốc sai dạng, token Drive hay
# thư mục không dùng được): chỉ báo, KHÔNG dừng — chưa ai soát /etc/banin/trung_tam.env thật, mà Alembic trong cap_nhat.sh đọc cấu hình sau
# khi dịch vụ đã dừng. True = nhóm này cũng dừng như nhóm SAI; chỉ bật sau khi `python -m trung_tam.cau_hinh` trên máy chủ thật sạch.
DANG_NGO_LA_DUNG = False
DAU_BANG = ('<!-- bảng biến: sinh từ BANG của trung_tam/cau_hinh.py, đừng sửa tay — sửa ở BANG rồi chép lại kết quả của '
            '`python -X utf8 -m trung_tam.cau_hinh --bang-tai-lieu` -->')
CUOI_BANG = '<!-- hết bảng biến -->'
KIEU = {'ket_noi': 'chuỗi kết nối', 'chuoi': 'chuỗi', 'nguyen': 'số nguyên', 'thuc': 'số', 'danh_sach': 'danh sách, phân cách dấu phẩy',
        'thu_muc': 'thư mục', 'tep_json': 'tệp JSON', 'dia_chi': 'địa chỉ gốc'}


@dataclass(frozen=True)
class Bien:
    """Một biến môi trường — một dòng của BANG."""
    ten: str
    kieu: str                   # khóa của KIEU
    mo_ta: str                  # cột "Dùng cho" của bảng tài liệu (Markdown, đường dẫn tương đối tính từ docs/)
    thuoc_tinh: str = ''        # thuộc tính của CauHinh; '' = biến đọc ở nơi khác (doc_tai): chỉ liệt kê, không kiểm giá trị
    mac_dinh: object = ''
    mac_dinh_chu: str = ''      # chữ ở bảng tài liệu khi mặc định không viết thẳng ra được (đường dẫn theo máy…)
    bat_buoc: bool = False
    toi_thieu: object = None    # ngoài [toi_thieu, toi_da] là ĐÁNG NGỜ — chỉ đặt cho giá trị chắc chắn làm hỏng chức năng
    toi_da: object = None
    kiem: bool = False          # thư mục của biến ĐÃ ĐẶT được kiểm lúc khởi động: chưa có = nhắc; không phải thư mục / thiếu quyền = ĐÁNG NGỜ
    can_ghi: bool = False       # thư mục phải ghi được
    hong: str = ''              # chức năng hỏng khi giá trị ĐÁNG NGỜ — nối sau "máy chủ vẫn chạy nhưng"
    chon: tuple = ()            # kiểu chuoi: chỉ nhận một trong các giá trị này — giá trị khác là ĐÁNG NGỜ
    bi_mat: bool = False        # không bao giờ in giá trị
    vi_du: str = ''
    doc_tai: str = ''


BANG = (
    Bien('TRUNG_TAM_DB_URL', 'ket_noi', 'CSDL chạy, dạng `postgresql+psycopg://người:mật khẩu@máy:cổng/tên`', 'db_url', bat_buoc=True,
         bi_mat=True, vi_du='postgresql+psycopg://người:mật khẩu@máy:cổng/tên'),
    Bien('TRUNG_TAM_DB_THU', 'ket_noi', 'CSDL riêng cho pytest — **bị xóa sạch** đầu mỗi lượt test, không trỏ vào CSDL thật', bi_mat=True,
         doc_tai='tests/may_chu_trung_tam/conftest.py'),
    Bien('TRUNG_TAM_GOOGLE_CLIENT_IDS', 'danh_sach', 'Client ID OAuth của các app được nhận ID token', 'google_client_ids', (),
         'client của `.secrets/google_client.json`', vi_du='1234-abc.apps.googleusercontent.com'),
    Bien('TRUNG_TAM_BAN_TOI_THIEU', 'nguyen', 'Mã số bản app thấp nhất còn dùng được (header `X-BaNin-Ban`); `0` = không chặn. Chỉ chặn yêu '
         'cầu **có** header mà mã thấp hơn / sai — không gửi header (lệnh `day_len`, máy thợ, Bá Nin Quét) thì không chặn',
         'ban_toi_thieu', 0, vi_du='200'),
    Bien('TRUNG_TAM_HAN_PHIEN_NGAY', 'nguyen', 'Số ngày một phiên đăng nhập còn hiệu lực', 'han_phien_ngay', 30, toi_thieu=1, toi_da=36500,
         hong='phiên đăng nhập của app hết hạn ngay lúc tạo hoặc đăng nhập lỗi', vi_du='30'),
    Bien('TRUNG_TAM_GOOGLE_WEB_CLIENT_ID', 'chuoi', 'Client OAuth loại *Web application* cho **bản web** (`/lam-viec/` — mục 5p): trang lấy '
         'qua `/api/v1/web/cau-hinh` để vẽ nút Đăng nhập bằng Google; máy chủ tự nhận ID token của client này (thêm vào '
         '`TRUNG_TAM_GOOGLE_CLIENT_IDS`). Không đặt thì bản web báo chưa bật đăng nhập và nút *Mở bản web* ở trang đầu mờ',
         'google_web_client_id', vi_du='1234-web.apps.googleusercontent.com'),
    Bien('TRUNG_TAM_HAN_PHIEN_WEB_GIO', 'nguyen', 'Số giờ một phiên đăng nhập của bản web (thiết bị loại `web`) còn hiệu lực kể từ lần dùng '
         'cuối (168 = 7 ngày)', 'han_phien_web_gio', 168, toi_thieu=1, toi_da=876000,
         hong='phiên đăng nhập của bản web hết hạn ngay lúc tạo hoặc đăng nhập lỗi', vi_du='168'),
    Bien('TRUNG_TAM_WEB_GOC', 'dia_chi', 'Địa chỉ gốc của bản web (`https://banin.id.vn`; dấu `/` cuối được bỏ). Đặt thì mở `/` (không truy '
         'vấn) hay `/lam-viec/…` bằng tên khác của cùng máy chủ (`app.banin.id.vn` — tên app gọi API) → `307` sang đây, giữ đường dẫn. '
         'Không đặt thì không chuyển. Chỉ đặt khi tên đó đã chạy (DNS + Caddy)', 'web_goc',
         hong='mở trang đầu và /lam-viec/ bị chuyển hướng tới địa chỉ sai', vi_du='https://banin.id.vn'),
    Bien('TRUNG_TAM_WEB_DIST', 'thu_muc', 'Thư mục bản dựng giao diện phục vụ ở `/lam-viec/` (`dua_len.py` gói kèm `ui/web/dist`)',
         'web_dist', str(GOC / 'ui' / 'web' / 'dist'), '`ui/web/dist` của bản mã đang chạy', kiem=True,
         hong='bản web không mở được (404)', vi_du='/opt/banin/app/ui/web/dist'),
    Bien('TRUNG_TAM_WEB_DIST_CU', 'thu_muc', 'Bản dựng của **bản trước** (`cap_nhat.sh` giữ bản trước ở `/opt/banin/cu` tới lần cập nhật '
         'sau): `assets/*` không có trong bản đang chạy thì lấy ở đây (mục 5p). Chưa có thư mục (lần cài đầu) cũng được',
         'web_dist_cu', str(GOC.parent / 'cu' / 'ui' / 'web' / 'dist'), '`<thư mục mã>/../cu/ui/web/dist`'),
    Bien('TRUNG_TAM_KHO_TEP', 'thu_muc', 'Thư mục kho tệp trên đĩa máy chủ (PDF quét của hồ sơ — mục 5d). Không đặt thì máy chủ vẫn chạy; '
         'ảnh trang trả 503 và lệnh `nhap-ho-so` dừng', 'kho_tep', kiem=True, can_ghi=True, hong='không nhận, không mở được tệp hồ sơ',
         vi_du='/var/lib/banin/kho_tep'),
    Bien('TRUNG_TAM_KHO_DRIVE_TOKEN', 'tep_json', 'Token Drive của tài khoản kho (cùng token sao lưu `/etc/banin/sao_luu_drive.json`). Đặt '
         'thì **Drive giữ bản gốc** của kho tệp, thư mục `TRUNG_TAM_KHO_TEP` chỉ là bộ đệm (mục 5d). Không đặt thì kho tệp chỉ ở trên đĩa '
         '(máy dev). Cũng là tài khoản giữ **bản Google Sheet cố định** của Báo cáo ngày (mục 5t) — không đặt thì tab không có nút Mở trên '
         'Google Sheets / Chia sẻ', 'kho_drive_token',
         hong='không dùng được Drive: tệp đã dọn khỏi đĩa không tải lại được, Google Sheet không mở được',
         vi_du='/etc/banin/sao_luu_drive.json'),
    Bien('TRUNG_TAM_KHO_TEP_TRAN_GB', 'thuc', 'Trần bộ đệm kho tệp trên đĩa khi có Drive, GB (`0` hay số âm = không dọn bộ đệm)',
         'kho_tep_tran_gb', 20.0, hong='bộ đệm kho tệp không được dọn', vi_du='20'),
    Bien('TRUNG_TAM_NGUON_GOC', 'danh_sach', 'Các nguồn gốc (Origin) được gọi máy chủ bằng `fetch` — máy chủ trả header CORS cho đúng '
         'các nguồn gốc này (`ung_dung.py`, không cookie nên không bật `allow_credentials`). Bảo mật chặt #1034: chỉ nhận '
         '`https://banin.id.vn` + tên con, `localhost`/`127.0.0.1` (dev) và nguồn gốc Tauri của app; nguồn khác (kể cả `*`) bị lọc bỏ '
         '+ cảnh báo lúc khởi động. Mặc định `cau_hinh.NGUON_GOC_APP`', 'nguon_goc', NGUON_GOC_APP, '`cau_hinh.NGUON_GOC_APP`',
         vi_du='https://banin.id.vn,http://tauri.localhost,tauri://localhost'),
    Bien('TRUNG_TAM_BAN_APP', 'thu_muc', 'Thư mục giữ bản app Bá Nin đã phát hành (bộ cài + `ban.json` theo từng nền) để app tự cập nhật — '
         'mục 5k. Không đặt thì máy chủ luôn trả lời "không có bản mới"', 'ban_app', kiem=True,
         hong='app không tự cập nhật được', vi_du='/var/lib/banin/ban_app'),
    Bien('TRUNG_TAM_GOI_MA', 'thu_muc', 'Thư mục giữ gói mã của thư mục Bá Nin đã phát hành (`<loại>/goi.json` + các tệp ZIP) để app cập '
         'nhật cả phần trang + bước xử lý — mục 5l. Không đặt thì tuyến gói mã trả "chưa phát hành". Thư mục con `ban_tho/`: bộ '
         'nhị phân Rust Windows để máy thợ tự cập nhật — mục 5n', 'goi_ma', kiem=True,
         hong='app không cập nhật được gói mã', vi_du='/var/lib/banin/goi_ma'),
    Bien('TRUNG_TAM_YEU_CAU_CUNG_LUC', 'nguyen', 'Số yêu cầu được giữ phiên CSDL cùng lúc — cổng `csdl.Cong`, mục 11 (đặt nhỏ hơn 1 thì '
         'tính là 1). Phải thấp hơn 10 kết nối của bể (`csdl.tao_engine`: 5 + 5): phần còn lại dành cho luồng sự kiện, tripod, việc nền, '
         '`/suc-khoe` — **đặt bằng hoặc lớn hơn số kết nối của bể là quay lại hiện tượng kẹt cũ** (yêu cầu giữ kết nối chờ luồng, luồng '
         'chờ kết nối; máy chủ vẫn chạy, nhật ký có cảnh báo). Yêu cầu tới sau xếp hàng', 'yeu_cau_cung_luc', 8, vi_du='8'),
    Bien('TRUNG_TAM_CHO_CONG_GIAY', 'thuc', 'Một yêu cầu xếp hàng ở cổng tối đa bấy nhiêu giây rồi nhận `503 qua_tai` kèm `Retry-After`. '
         'Người chờ nằm trên vòng sự kiện, không tốn luồng hay kết nối, nên hạn để dài: lệnh ghi của bản web không tự thử lại, chờ được '
         'thì hơn nhận 503', 'cho_cong_giay', 15.0, hong='hạn xếp hàng ở cổng phiên CSDL không còn đúng', vi_du='15'),
    Bien('TRUNG_TAM_CHAM_MS', 'nguyen', 'Ngưỡng **chậm**, mili-giây: yêu cầu (tới dòng đầu trả lời) hay câu SQL chạy lâu hơn thì ghi một dòng '
         '`yêu cầu chậm` / `truy vấn chậm` kèm mã yêu cầu vào nhật ký (`trung_tam/quan_sat.py`, mục 11a). `0` hay số âm = không ghi. Cửa '
         'Rust đọc cùng biến', 'cham_ms', 500, vi_du='500'),
    Bien('TRUNG_TAM_HAN_LUU', 'chuoi', 'Tự dọn theo hạn lưu mỗi đêm (`python -m trung_tam.han_luu`, timer `banin-han-luu` — BM-13, '
         '[quan-tri-may-chu.md](quan-tri-may-chu.md) mục 3, *Hạn lưu*): `tat` = không làm gì, `thu` = chỉ liệt kê những gì quá hạn vào '
         'nhật ký, `bat` = xóa thật. Không đụng gì trên Drive', 'han_luu', 'tat', '`tat` (tắt)', chon=('tat', 'thu', 'bat'),
         hong='tự dọn theo hạn lưu không chạy (tính như `tat`)', vi_du='thu'),
    Bien('TRUNG_TAM_PHU_RUST', 'chuoi', 'Nhị phân Rust phủ danh sách phân loại (mục 5n; có thì dùng). `0` = luôn dùng bản Python. Máy chủ '
         'thật: đặt ở `/etc/banin/rust.env` (trỏ `/opt/banin/rust/hien_tai/…`), đổi bằng `banin-van-hanh rust bat\\|tat phu` — '
         '[quan-tri-may-chu.md](quan-tri-may-chu.md) mục 7; cùng cách cho các biến `BANIN_…_RUST` ở bảng dưới',
         mac_dinh_chu='`/opt/banin/rust/banin-phu-phan-loai`', doc_tai='trung_tam/phan_loai_sheet.py'),
    Bien('TRUNG_TAM_SO_NEN_CU', 'chuoi', '`1` = máy làm việc ghi sổ theo dõi nền theo đường cũ (vùng tạm xlsx + script Bước 5, chậm) — '
         'đường lùi của mục 5h. Không đặt thì đi thẳng trên CSDL', doc_tai='trung_tam/so_nen.py'),
    Bien('TRUNG_TAM_SO_DO_TEP', 'chuoi', 'Tệp `banin-api` ghi ảnh số đo theo tuyến (tối đa một lần mỗi phút) cho `banin-van-hanh '
         'kiem-tra` báo khi vượt ngưỡng và gửi bảng 10 tuyến chậm nhất mỗi tuần (PC-1, [quan-tri-may-chu.md](quan-tri-may-chu.md) mục 4). '
         'Máy chủ thật: `/var/lib/banin/so_do.json` (chỗ kiem-tra đọc). Không đặt thì không ghi', vi_du='/var/lib/banin/so_do.json',
         doc_tai='trung_tam/quan_sat.py'),
    Bien('TRUNG_TAM_NEN_HANG_VIEC', 'chuoi', '`1` = dò thẻ trang GT, đưa file Báo cáo ngày lên Google Sheet và xóa khỏi đĩa ảnh Dọn ảnh cũ '
         'vừa bỏ là việc trong hàng việc (máy '
         'làm việc `banin-tho` làm — tiến trình API chết giữa chừng không mất), báo máy tính tripod ghi cùng giao dịch nhận ảnh (KT-5 phần 2, '
         '[quan-tri-may-chu.md](quan-tri-may-chu.md) mục 8). Không đặt thì chạy nền trong tiến trình API như trước',
         doc_tai='trung_tam/viec.py'),
    Bien('TRUNG_TAM_ANH_SO', 'chuoi', 'Chạy song song việc ảnh trên máy thợ (GĐ B của *Đẩy xử lý ảnh / PDF / OCR sang máy thợ*, '
         '[ke-hoach-rust.md](ke-hoach-rust.md) GĐ5 — 01/12/2026): `gt` (dò thẻ trang GT — cần cả `TRUNG_TAM_NEN_HANG_VIEC=1`), `bia` (đọc '
         'mã bìa — máy thợ cần rapidocr + onnxruntime trong Python của máy, chỉ đặt khi có), `nhan` (so nhãn mờ / tối — GĐ C: mỗi trang vừa '
         'nhận, sau khi trả lời, bản Rust `banin_loi.anh_do_anh_tep` tính trên byte gốc cạnh bản Python, ghi một việc so đã xong; cần '
         '`libbanin_loi.so` có hàm đó), `1` = chỉ `gt`, nhiều mục cách dấu phẩy. Mỗi việc `do_gt` / `doc_bia` xếp thêm việc '
         '`anh_trang` chế độ so cho máy thợ (`banin-tho --loai anh_trang`): máy chủ vẫn làm và ghi như cũ, máy thợ chỉ ghi kết quả vào '
         'việc của nó (`POST /tho/viec/{id}/anh-so`); so bằng `python -m trung_tam.anh_so` (mục 10, đoạn *Tuyến chỉ có bản Rust*). Không '
         'đặt thì như trước',
         doc_tai='trung_tam/tiep_nhan.py'),
    Bien('TRUNG_TAM_PHIEN', 'chuoi', 'Chuỗi phiên đăng nhập cho lệnh `day_len` và `tho dang-ky` chạy ở **máy quản trị** (mục 5i) khi không '
         'dùng phiên của app Bá Nin — không phải biến của máy chủ', bi_mat=True, doc_tai='trung_tam/day_len.py'),
    Bien('TRUNG_TAM_KHOA_THO', 'chuoi', 'Khóa thợ của **máy thợ** (mục 5n) khi không lấy từ Windows Credential Manager — không phải biến '
         'của máy chủ', bi_mat=True, doc_tai='trung_tam/tho.py'),
)
_MD = {b.thuoc_tinh: b.mac_dinh for b in BANG if b.thuoc_tinh}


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


def tom_tat_ket_noi(url):
    """Chuỗi kết nối → 'loại · máy <máy[:cổng]> · CSDL <tên>' — không người dùng, không mật khẩu. Không chắc tách đúng (mật khẩu có ký tự
    lạ) thì không in gì của chuỗi."""
    try:
        u = urlsplit(url)
        may, cong = u.hostname or parse_qs(u.query).get('host', [''])[0], u.port
    except ValueError:
        return '(không tách được — ẩn)'
    if not u.scheme or '@' in u.path + u.query + u.fragment:
        return '(không tách được — ẩn)'
    return f'{u.scheme} · máy {may or "?"}{f":{cong}" if cong else ""} · CSDL {u.path.lstrip("/") or "?"}'


def _hien(b, tho):
    """Giá trị thô của một biến để in ra: bí mật thì không bao giờ in."""
    if b.bi_mat:
        return '(ẩn)'
    return tho if len(tho) <= 120 else tho[:120] + '…'


def _khoang(b):
    if b.chon:
        return 'một trong ' + ', '.join(f'`{x}`' for x in b.chon)
    if b.toi_thieu is not None and b.toi_da is not None:
        return f'từ {b.toi_thieu} đến {b.toi_da}'
    return f'từ {b.toi_thieu} trở lên' if b.toi_thieu is not None else f'không quá {b.toi_da}' if b.toi_da is not None else ''


def _doi(b, tho):
    """Giá trị thô (đã đặt) → (giá trị của thuộc tính, mức '' | 'loi' | 'ngo', câu). 'loi': mã trước 28/11/2026 cũng hỏng ngay ở giá trị này
    (int() / float() ném ValueError, SQLAlchemy không đọc được chuỗi kết nối). 'ngo': mã cũ vẫn chạy — GIỮ NGUYÊN giá trị người đặt, không kẹp."""
    if b.kieu in ('nguyen', 'thuc'):
        try:
            so = int(tho) if b.kieu == 'nguyen' else float(tho)
        except ValueError:
            return b.mac_dinh, 'loi', f'phải là số{" nguyên" if b.kieu == "nguyen" else ""}, không kèm chữ hay đơn vị'
        if isinstance(so, float) and not math.isfinite(so):
            return so, 'ngo', 'không phải số hữu hạn'
        if (b.toi_thieu is not None and so < b.toi_thieu) or (b.toi_da is not None and so > b.toi_da):
            return so, 'ngo', f'ngoài khoảng {_khoang(b)}'
        return so, '', ''
    if b.kieu == 'danh_sach':
        return tuple(x.strip() for x in tho.split(',') if x.strip()), '', ''
    if b.kieu == 'chuoi':
        if b.chon and tho.strip() not in b.chon:
            return tho.strip(), 'ngo', f'phải là {_khoang(b)}'
        return tho.strip(), '', ''
    if b.kieu == 'dia_chi':
        goc = tho.strip().rstrip('/')
        try:
            u = urlsplit(goc)
            u.port                                                  # noqa: B018 — cổng không phải số → ValueError
            sai = u.scheme not in ('http', 'https') or not u.hostname or u.path or u.query or u.fragment or u.username
        except ValueError:
            sai = True
        return goc, 'ngo' if goc and sai else '', 'không phải địa chỉ gốc dạng https://tên-miền[:cổng] (có http:// hay https://, không có đường dẫn)'
    if b.kieu == 'ket_noi':
        from sqlalchemy.engine import make_url                      # đúng phép đọc của create_engine (csdl.tao_engine)
        from sqlalchemy.exc import ArgumentError
        try:
            make_url(tho)
        except (ArgumentError, ValueError):                         # cổng không phải số: make_url ném ValueError
            return tho, 'loi', 'không phải chuỗi kết nối (dạng `loại://…`)'
    return tho, '', ''


def _kiem_duong_dan(b, duong):
    """Tệp / thư mục của một biến đã đặt → (mức 'ngo' | 'canh_bao' | '', tình trạng viết ngắn). "Chưa có" chỉ khi hệ thống nói đúng là
    không có (FileNotFoundError); stat hỏng vì lý do khác — thường là người dùng dịch vụ không đi qua được thư mục cha — là thiếu quyền,
    không phải chưa có (Path.exists() trả False cho cả hai)."""
    p = Path(duong)
    try:
        try:
            che_do = os.stat(p).st_mode
        except (FileNotFoundError, NotADirectoryError):
            che_do = None
        except (OSError, ValueError):                               # ValueError: đường dẫn có ký tự NUL
            return 'ngo', 'không truy cập được đường dẫn này (thiếu quyền ở thư mục cha?)'
        if b.kieu == 'tep_json':
            if che_do is None or not stat.S_ISREG(che_do):
                return 'ngo', 'không có tệp này'
            try:
                du_lieu = json.loads(p.read_text(encoding='utf-8'))
            except ValueError:
                return 'ngo', 'tệp không phải JSON'
            return ('', 'đọc được') if isinstance(du_lieu, dict) else ('ngo', 'tệp không phải JSON của token')
        if che_do is None:
            return 'canh_bao', 'chưa có thư mục này'
        if not stat.S_ISDIR(che_do):
            return 'ngo', 'không phải thư mục'
        if not os.access(p, os.R_OK | os.X_OK | (os.W_OK if b.can_ghi else 0)):
            return 'ngo', f'người dùng đang chạy không có quyền đọc{" / ghi" if b.can_ghi else ""}'
    except OSError:
        return 'ngo', 'người dùng đang chạy không đọc được'
    return '', 'có' + (', ghi được' if b.can_ghi else '')


def doc_bang(khoi_dong=False):
    """Đọc mọi biến của BANG → (gia_tri {thuộc tính: giá trị}, tho {tên biến: (giá trị thô | None, nơi lấy)}, loi, dang_ngo, canh_bao).
    loi, dang_ngo: [(Bien, giá trị để in, vì sao)]. loi (SAI): cấu hình không dùng được — máy chủ không khởi động, như mã trước 28/11/2026
    cũng hỏng ở đúng các giá trị đó. dang_ngo (ĐÁNG NGỜ): giá trị mã cũ vẫn chạy nhưng làm hỏng một chức năng — báo, giữ nguyên giá trị
    (DANG_NGO_LA_DUNG = True thì chuyển hết sang loi). canh_bao: câu nhắc nhẹ hơn (tên lạ, cặp biến, thư mục chưa có). khoi_dong: kiểm
    cả tệp / thư mục."""
    tep = doc_env()
    gia_tri, tho, loi, dang_ngo, canh_bao = {}, {}, [], [], []
    for b in BANG:
        # như lay(): chuỗi trống coi như không đặt
        t, noi = os.environ.get(b.ten) or None, 'biến môi trường'
        if t is None:
            t, noi = tep.get(b.ten) or None, 'tệp env'
        tho[b.ten] = (t, noi if t is not None else '')
        if not b.thuoc_tinh:
            continue
        if t is None:
            gia_tri[b.thuoc_tinh] = b.mac_dinh
            if b.bat_buoc:
                loi.append((b, '', 'chưa đặt — trên máy dev chạy trung_tam/tao_csdl_dev.ps1 một lần'))
            continue
        gia_tri[b.thuoc_tinh], muc, cau = _doi(b, t)
        if not muc and khoi_dong and (b.kiem or b.kieu == 'tep_json'):
            muc, cau = _kiem_duong_dan(b, t)
        if muc == 'loi':
            loi.append((b, _hien(b, t), cau))
        elif muc == 'ngo':
            dang_ngo.append((b, _hien(b, t), f'{cau} — máy chủ vẫn chạy nhưng {b.hong}'))
        elif muc:
            canh_bao.append(f'{b.ten}={t}: {cau}')
    dat = {b.ten for b in BANG if tho[b.ten][0] is not None}
    web_id = gia_tri['google_web_client_id']
    ids = gia_tri['google_client_ids'] or client_id_mac_dinh()
    gia_tri['google_client_ids'] = (*ids, web_id) if web_id and web_id not in ids else ids
    gia_tri['nguon_goc'] = gia_tri['nguon_goc'] or NGUON_GOC_APP
    so_cho = gia_tri['yeu_cau_cung_luc']
    gia_tri['yeu_cau_cung_luc'] = max(1, so_cho)                # tối thiểu 1: đặt 0 thì mọi yêu cầu nhận 503

    # Đáng ngờ nhưng máy chủ vẫn chạy được như trước: chỉ cảnh báo
    if so_cho < 1:
        canh_bao.append(f'TRUNG_TAM_YEU_CAU_CUNG_LUC={so_cho}: nhỏ hơn 1, tính là 1')
    if so_cho >= SO_KET_NOI_BE:
        canh_bao.append(f'TRUNG_TAM_YEU_CAU_CUNG_LUC={so_cho}: bằng / lớn hơn {SO_KET_NOI_BE} kết nối của bể CSDL — nhiều yêu cầu cùng lúc '
                        'là kẹt như trước khi có cổng; đặt thấp hơn (mặc định 8)')
    if gia_tri['ban_toi_thieu'] < 0:
        canh_bao.append(f'TRUNG_TAM_BAN_TOI_THIEU={gia_tri["ban_toi_thieu"]}: số âm, không chặn bản app nào (như 0)')
    if gia_tri['cho_cong_giay'] < 0:
        canh_bao.append(f'TRUNG_TAM_CHO_CONG_GIAY={gia_tri["cho_cong_giay"]:g}: số âm, cổng đầy là trả 503 ngay (như 0)')
    if 'TRUNG_TAM_KHO_DRIVE_TOKEN' in dat and gia_tri['kho_tep_tran_gb'] <= 0:
        canh_bao.append(f'TRUNG_TAM_KHO_TEP_TRAN_GB={gia_tri["kho_tep_tran_gb"]:g}: không dọn bộ đệm kho tệp — đĩa đầy dần')
    # Bảo mật chặt #1034: lọc cứng nguồn gốc CORS ngoài tên miền Bá Nin / localhost dev / Tauri (kể cả "*") — cảnh báo
    # từng nguồn bị bỏ, máy chủ vẫn chạy với phần còn lại (trống thì về mặc định), không dừng dịch vụ vì env cũ.
    giu = tuple(x for x in gia_tri['nguon_goc'] if nguon_goc_duoc_phep(x))
    for x in gia_tri['nguon_goc']:
        if x not in giu:
            canh_bao.append(f'TRUNG_TAM_NGUON_GOC có "{x}": ngoài tên miền Bá Nin / localhost dev / Tauri — đã lọc bỏ, '
                            'trình duyệt ở nguồn gốc đó không gọi được máy chủ (bảo mật chặt #1034)')
    gia_tri['nguon_goc'] = giu or NGUON_GOC_APP
    if not gia_tri['google_client_ids']:
        canh_bao.append('Không có client ID Google nào (TRUNG_TAM_GOOGLE_CLIENT_IDS, TRUNG_TAM_GOOGLE_WEB_CLIENT_ID trống và không có '
                        '.secrets/google_client.json) — không ai đăng nhập mới được')
    # Biến đi theo cặp
    if 'TRUNG_TAM_KHO_DRIVE_TOKEN' in dat and 'TRUNG_TAM_KHO_TEP' not in dat:
        canh_bao.append('Đặt TRUNG_TAM_KHO_DRIVE_TOKEN mà thiếu TRUNG_TAM_KHO_TEP: Drive chỉ dùng cho Google Sheet, máy chủ không có kho tệp')
    if 'TRUNG_TAM_KHO_TEP_TRAN_GB' in dat and 'TRUNG_TAM_KHO_DRIVE_TOKEN' not in dat:
        canh_bao.append('Đặt TRUNG_TAM_KHO_TEP_TRAN_GB mà thiếu TRUNG_TAM_KHO_DRIVE_TOKEN: trần bộ đệm chỉ có tác dụng khi Drive giữ bản gốc')
    if gia_tri['web_goc'] and not web_id:
        canh_bao.append('Đặt TRUNG_TAM_WEB_GOC mà thiếu TRUNG_TAM_GOOGLE_WEB_CLIENT_ID: chuyển sang tên của bản web nhưng bản web chưa bật '
                        'đăng nhập')
    dist = gia_tri['web_dist']                                  # os.path.*: không ném lỗi khi thiếu quyền (Path.is_dir trước 3.12 thì ném)
    if khoi_dong and 'TRUNG_TAM_WEB_DIST' in dat and os.path.isdir(dist) and not os.path.isfile(os.path.join(dist, 'index.html')):
        canh_bao.append(f'TRUNG_TAM_WEB_DIST={gia_tri["web_dist"]}: thư mục chưa có index.html — bản web báo chưa có bản dựng')
    # Tên TRUNG_TAM_* không có trong bảng: thường là gõ nhầm tên, máy chủ đang chạy với mặc định
    ten_bang = [b.ten for b in BANG]
    for ten in sorted(k for k in {*os.environ, *tep} if k.startswith('TRUNG_TAM_') and k not in ten_bang):
        gan = difflib.get_close_matches(ten[10:], [t[10:] for t in ten_bang], 1, 0.75)      # so phần sau TRUNG_TAM_
        canh_bao.append(f'{ten}: không có biến nào tên này — máy chủ bỏ qua' + (f' (có phải TRUNG_TAM_{gan[0]}?)' if gan else ''))
    if DANG_NGO_LA_DUNG:
        loi, dang_ngo = loi + dang_ngo, []
    return gia_tri, tho, loi, dang_ngo, canh_bao


def _dong(ds):
    """Mỗi biến của loi / dang_ngo một dòng: tên, giá trị (bí mật đã ẩn), vì sao, ví dụ đúng."""
    return [f'  - {b.ten}{f"={hien}" if hien else ""}: {vi_sao}.' + (f' Ví dụ: {b.ten}={b.vi_du}' if b.vi_du else '') for b, hien, vi_sao in ds]


def _noi_sua():
    tep = tep_env()
    return f'biến môi trường hoặc {tep}' if tep.is_file() else 'biến môi trường của dịch vụ — máy chủ thật: /etc/banin/trung_tam.env'


def cau_loi(loi):
    """Một thông báo cho mọi biến sai."""
    return f'Cấu hình máy chủ trung tâm sai {len(loi)} biến — sửa ({_noi_sua()}) rồi chạy lại:\n' + '\n'.join(_dong(loi))


def cau_dang_ngo(dang_ngo):
    """Một khối cho mọi biến đáng ngờ (nhật ký lúc khởi động, mức ERROR)."""
    return (f'Cấu hình máy chủ trung tâm ĐÁNG NGỜ {len(dang_ngo)} biến — máy chủ vẫn chạy; sửa ({_noi_sua()}) rồi khởi động lại:\n'
            + '\n'.join(_dong(dang_ngo)))


@dataclass(frozen=True)
class CauHinh:
    db_url: str
    google_client_ids: tuple = _MD['google_client_ids']
    ban_toi_thieu: int = _MD['ban_toi_thieu']
    han_phien_ngay: int = _MD['han_phien_ngay']
    kho_tep: str = _MD['kho_tep']
    kho_drive_token: str = _MD['kho_drive_token']
    kho_tep_tran_gb: float = _MD['kho_tep_tran_gb']
    nguon_goc: tuple = _MD['nguon_goc']
    ban_app: str = _MD['ban_app']
    goi_ma: str = _MD['goi_ma']
    google_web_client_id: str = _MD['google_web_client_id']
    han_phien_web_gio: int = _MD['han_phien_web_gio']
    web_dist: str = _MD['web_dist']
    web_dist_cu: str = _MD['web_dist_cu']
    web_goc: str = _MD['web_goc']
    yeu_cau_cung_luc: int = _MD['yeu_cau_cung_luc']
    cho_cong_giay: float = _MD['cho_cong_giay']
    cham_ms: int = _MD['cham_ms']
    han_luu: str = _MD['han_luu']

    @classmethod
    def tu_moi_truong(cls, khoi_dong=False):
        """Cấu hình từ biến môi trường + file env; có biến SAI → SystemExit với một thông báo liệt kê hết (cau_loi). khoi_dong=True
        (máy chủ API sắp nhận yêu cầu): kiểm cả tệp / thư mục; biến ĐÁNG NGỜ ghi một khối mức ERROR vào nhật ký (máy chủ vẫn chạy với
        đúng giá trị đã đặt), câu nhắc nhẹ hơn ghi mức WARNING."""
        gia_tri, _, loi, dang_ngo, canh_bao = doc_bang(khoi_dong)
        if loi:
            raise SystemExit(cau_loi(loi) + '\nXem cả cấu hình đang hiệu lực: python -X utf8 -m trung_tam.cau_hinh')
        if khoi_dong:
            if dang_ngo:
                LOG.error('%s', cau_dang_ngo(dang_ngo))
            for cau in canh_bao:
                LOG.warning('cấu hình: %s', cau)
        return cls(**gia_tri)


def bang_markdown():
    """Bảng biến của docs/may-chu-trung-tam.md mục 2 (giữa DAU_BANG và CUOI_BANG)."""
    dong = ['| Biến | Kiểu · mặc định · hợp lệ | Dùng cho |', '|---|---|---|']
    for b in BANG:
        md = 'bắt buộc' if b.bat_buoc else f'mặc định {b.mac_dinh_chu or f"`{b.mac_dinh:g}`"}' if b.mac_dinh_chu or b.mac_dinh != '' else 'không đặt'
        o = ' · '.join(x for x in (KIEU[b.kieu] + (', bí mật' if b.bi_mat else ''), md, _khoang(b)) if x)
        dong.append(f'| `{b.ten}` | {o} | {b.mo_ta}' + (f'. Đọc tại `{b.doc_tai}`, không qua bảng kiểm' if b.doc_tai else '') + ' |')
    return '\n'.join(dong)


def in_cau_hinh(in_ra=print):
    """In cấu hình đang hiệu lực (che bí mật) rồi hai nhóm SAI / ĐÁNG NGỜ → mã thoát: 1 có biến SAI, 2 chỉ có dòng ĐÁNG NGỜ, 0 sạch."""
    gia_tri, tho, loi, dang_ngo, canh_bao = doc_bang(khoi_dong=True)
    tep, sai = tep_env(), {b.ten for b, _, _ in loi}
    in_ra(f'Cấu hình máy chủ trung tâm đang hiệu lực — biến môi trường trước, rồi {tep} ({"có" if tep.is_file() else "chưa có"}):')
    for b in BANG:
        t, noi = tho[b.ten]
        if t is None and not b.thuoc_tinh:
            continue
        if b.ten in sai:
            hien = '(sai — xem cuối)'
        elif b.kieu == 'ket_noi':
            hien = tom_tat_ket_noi(t)
        elif b.bi_mat:
            hien = '(đã đặt — ẩn)'
        elif not b.thuoc_tinh:
            hien = _hien(b, t)
        else:
            gt = gia_tri[b.thuoc_tinh]
            hien = ', '.join(gt) if isinstance(gt, tuple) else f'{gt:g}' if isinstance(gt, float) else str(gt)
            hien = hien or '(không đặt)'
            if hien != '(không đặt)' and b.kieu in ('thu_muc', 'tep_json'):
                hien += f' ({_kiem_duong_dan(b, gt)[1]})'
        in_ra(f'  {b.ten} = {hien}   [{noi or "mặc định"}]' + (f' — đọc tại {b.doc_tai}' if b.doc_tai else ''))
    if loi:
        in_ra(f'SAI (máy chủ sẽ không khởi động) — {len(loi)} biến:')
        for dong in _dong(loi):
            in_ra(dong)
    if dang_ngo or canh_bao:
        in_ra(f'ĐÁNG NGỜ (máy chủ vẫn chạy nhưng có chức năng hỏng hoặc chạy khác ý) — {len(dang_ngo) + len(canh_bao)} dòng:')
        for dong in _dong(dang_ngo) + [f'  - {cau}' for cau in canh_bao]:
            in_ra(dong)
    in_ra('Cấu hình SAI — sửa các dòng SAI rồi chạy lại.' if loi else
          'Cấu hình dùng được, còn dòng ĐÁNG NGỜ — sửa trước khi đưa bản lên / khởi động lại.' if dang_ngo or canh_bao else 'Cấu hình hợp lệ.')
    return 1 if loi else 2 if dang_ngo or canh_bao else 0


def main(argv=None):
    p = argparse.ArgumentParser(prog='python -m trung_tam.cau_hinh', description='In cấu hình máy chủ trung tâm đang hiệu lực (che bí mật) '
                                'và kiểm như lúc khởi động')
    p.add_argument('--bang-tai-lieu', action='store_true', help='in bảng biến (Markdown) của docs/may-chu-trung-tam.md mục 2 rồi thoát')
    a = p.parse_args(argv)
    if a.bang_tai_lieu:
        print(bang_markdown())
        return 0
    return in_cau_hinh()


if __name__ == '__main__':
    raise SystemExit(main())
