"""
Dựng gói phát cho máy khác KHÔNG kèm mã nguồn: biên dịch scripts/ và ui/ bằng Nuitka thành .pyd (mã máy), kèm Python 3.13
và thư viện đúng phiên bản máy dựng, nén thành dist/BaNin_<ngày>_<commit>.zip (thư mục gốc BaNin/). Máy nhận chỉ cần
LibreOffice: giải nén vào C:\\, bấm C:\\BaNin\\chay_giao_dien.bat. Chi tiết: docs/dong-goi.md.

Máy dựng cần: Python 3.13 (chính bản sẽ kèm gói — .pyd chỉ chạy trên đúng 3.13), Visual Studio 2022 trở lên có bộ C++ x64
(Nuitka 4.3 chưa tự dò được VS 2026 nên chạy trong môi trường vcvars64.bat), Nuitka: pip install -r dong_goi/requirements.txt.

Các bước (thư mục dựng mặc định .dong_goi/ trong thư mục dự án, git bỏ qua; mọi bước đi qua tên ngắn 8.3 không dấu của nó — duong_ngan):
  1. Chép file theo git: scripts/, ui/ (của ui/web chỉ bản dựng ui/web/dist — giao diện Vue đã dựng sẵn, không kèm nguồn .vue / .ts),
     data/templates/, chay_giao_dien.bat, thêm .secrets/google_client.json — trừ phần quản trị (QUAN_TRI: router Quản trị kho, Quản trị
     địa bàn, quản lý bản đồ, đóng gói của máy chủ giao diện, script quản trị kho; quản trị làm ở máy chạy mã nguồn), xuat_ban_do_ngam.bat (đọc
     bản đồ là việc của quản trị viên — 13/11/2026) và kho_thu_*.py. Trong bản dựng Vue của gói, chunk
     của trang Quản trị thay bằng vỏ rỗng (bo_trang_quan_tri_web — mã trang không đi kèm). Kèm cấu hình địa bàn
     (--dia-ban: dia_ban.json + thon.json của từng địa bàn → cau_hinh_dia_ban/<tỉnh>/<xã>/; máy nhận tự chép vào data/ lúc khởi
     động — config.nap_cau_hinh_goi). Gói ghi
     PHIEN_BAN.txt → config.BAN_PHAT_HANH: app ẩn phần quản trị. Chế độ kho của gói (--che-do, 14/11/2026): mặc định "may" — dòng
     DAU_CHE_DO_MAY → config.GOI_CHE_DO_MAY: làm trên data\\ của máy nhận, có Lưu vào hồ sơ / đơn đã lưu ở Nhập đơn, Tiến độ,
     Báo cáo ngày (các phần đó chưa chạy ở chế độ kho); "drive" — không có dòng đó, mặc định chế độ kho Drive. Bản --chi-ra-soat: không kèm
     OAuth client, PHIEN_BAN.txt thêm dòng DAU_CHI_RA_SOAT → config.CHI_RA_SOAT: chỉ trang Rà soát OCR,
     luôn chế độ local; thư mục gốc BaNin_RaSoat/. Bản --chi-doi-ten (10/11/2026): như trên nhưng dòng DAU_CHI_DOI_TEN →
     config.CHI_DOI_TEN: chỉ trang Đổi tên theo mã GCN (không cần địa bàn); thư mục gốc BaNin_DoiTen/.
     Bản --khong-ocr (11/11/2026): file như bản đầy đủ (kèm OAuth client), PHIEN_BAN.txt thêm dòng DAU_KHONG_OCR → config.KHONG_OCR:
     không có trang Đổi tên theo mã GCN, trang Chạy bước OCR chỉ còn Bước 5, thư mục gốc
     BaNin_KhongOCR/.
  2. (Bỏ từ 11/2026: biến trang Streamlit thành hàm — giao diện là máy chủ FastAPI, gói api/ dưới ui/ biên dịch như core/.)
  3. Nuitka --module: thư mục có __init__.py biên dịch cả gói; module cấp cao từng file; tên bắt đầu bằng số (Nuitka sinh
     mã C sai) biên dịch dưới tên _m_<tên>.
  4. Script có khối __main__ (chạy bằng đường dẫn: giao diện, chay_tren_kho, Task Scheduler) → vỏ cùng tên gọi main() của
     bản biên dịch; mọi .py khác xóa.
  5. Python: chép bản đang chạy (bỏ site-packages), cài requirements.txt (trừ pytest) ghim đúng phiên bản pip freeze máy dựng.
  Gốc gói có HUONG_DAN_SU_DUNG.md cho người nhận — chép từ dong_goi/huong_dan/<thư mục gốc>.md (mỗi bản một file, 11/11/2026).
  6. Kiểm: mọi .py còn lại là vỏ; Python của gói import được mọi module đã biên dịch; cả bộ tests/ chạy trên cây đã biên dịch;
     Python của gói chạy THẬT máy chủ giao diện (cổng phụ, dữ liệu rỗng): sức khỏe, trang HTML, danh sách trang đúng bản, không có
     tuyến Quản trị kho / Quản trị địa bàn, địa bàn kèm cấu hình có trong danh sách địa bàn; gói chế độ máy chạy máy chủ đó không đặt
     KHO_BACKEND và đòi chế độ local (gói kho Drive chạy thử với KHO_BACKEND=local — không đăng nhập Google được).
     (bản --chi-doi-ten: chỉ test trang Đổi tên + RapidOCR, TEST_CHI_DOI_TEN; bản --khong-ocr: thêm kiểm thanh bước luồng OCR của gói
     chỉ còn Bước 5).

Dùng:
  python -X utf8 dong_goi/dong_goi.py                    # cây git phải sạch: gói ứng đúng một commit
  python -X utf8 dong_goi/dong_goi.py --chua-commit      # thử khi còn sửa chưa commit (PHIEN_BAN.txt ghi rõ)
  python -X utf8 dong_goi/dong_goi.py --chi-ra-soat      # bản chỉ trang Rà soát OCR, đọc data/ trên máy → BaNin_RaSoat_<ngày>_<commit>.zip
  python -X utf8 dong_goi/dong_goi.py --chi-doi-ten      # bản chỉ trang Đổi tên theo mã GCN → BaNin_DoiTen_<ngày>_<commit>.zip
  python -X utf8 dong_goi/dong_goi.py --khong-ocr        # bản đầy đủ trừ trang Đổi tên theo mã GCN và Bước 4 (vẫn có Bước 5)
                                                         # → BaNin_KhongOCR_<ngày>_<commit>.zip
  --google-client PATH   OAuth client Desktop đi kèm gói (mặc định .secrets/google_client.json; bản --chi-ra-soat không kèm)
  --thu-muc DIR          thư mục dựng (mặc định .dong_goi/ trong thư mục dự án; đường dẫn có dấu đi qua tên ngắn 8.3, ổ không có tên
                         ngắn thì phải không dấu; BaNin/ hay BaNin_RaSoat/, thu_test/, log/ trong đó dựng lại mỗi lần)
  --song-song N          số lần biên dịch chạy cùng lúc (mặc định 4)
  --che-do may|drive     chế độ kho của gói (mặc định may: làm trên data\\ của máy nhận, đủ Lưu vào hồ sơ / Tiến độ;
                         drive: kho chung Google Drive, người dùng đăng nhập Gmail); bản --chi-ra-soat / --chi-doi-ten luôn chế độ máy
  --dia-ban T/X[,T/X]    địa bàn kèm cấu hình vào gói (mặc định mọi địa bàn trong data/; "khong" = không kèm) — bản đóng gói không có
                         trang Quản trị địa bàn nên danh sách thôn, mã xã, quy đổi tờ… đi theo gói; đổi cấu hình thì dựng lại gói

macOS (02/11/2026): chỉ dựng bản --chi-ra-soat, trên máy Mac cùng loại chip với máy nhận (Apple Silicon / Intel), cần Python 3.13
(python.org) + Xcode Command Line Tools (clang) + Nuitka. Mã biên dịch thành .so; gói KHÔNG kèm Python (chép Python framework
của macOS sang máy khác không chạy) mà kèm requirements.txt + constraints.txt: chay_giao_dien.command lần đầu tạo python/ (venv
từ Python 3.13 của máy nhận) và cài đúng phiên bản máy dựng. Bước kiểm dựng đúng môi trường đó → BaNin_RaSoat_mac_<ngày>_<commit>.zip.
"""

import argparse
import ast
import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WINDOWS = sys.platform == 'win32'
VSWHERE = Path(os.environ.get('ProgramFiles(x86)', r'C:\Program Files (x86)')) / 'Microsoft Visual Studio' / 'Installer' / 'vswhere.exe'
# Thư mục dựng (13/11/2026, người dùng: "sao đóng gói vẫn để trong ổ c, hãy để vào thư mục dự án"): mặc định <dự án>/.dong_goi/ (git bỏ
# qua, như .thu/ của máy chủ thử) thay C:\GTDD_DONG_GOI. Đường dẫn dự án có dấu ("Bá Nin Land Documents") nên mọi bước dựng đi qua tên
# ngắn 8.3 của thư mục dựng (duong_ngan) — MSVC / Nuitka vẫn chỉ thấy đường dẫn không dấu như khi dựng ở C:\.
THU_MUC_DUNG = '.dong_goi'
# docs/HUONG_DAN_SU_DUNG.md không vào gói (docs/ không chép): có phần quản trị và lệnh dòng lệnh; người dùng đọc trang Hỏi đáp và
# HUONG_DAN_SU_DUNG.md ở gốc gói — hướng dẫn riêng từng bản, nguồn dong_goi/huong_dan/<thư mục gốc>.md (11/11/2026, người dùng: "thêm 1 bản
# hướng dẫn sử dụng khi đóng gói, viết bằng file md")
HUONG_DAN = ROOT / 'dong_goi' / 'huong_dan'
TEN_HUONG_DAN = 'HUONG_DAN_SU_DUNG.md'
CHEP = ('scripts/', 'ui/', 'data/templates/', 'chay_giao_dien.bat', 'chay_giao_dien.command')
# Giao diện Vue: chỉ bản dựng (phiên điều phối dựng và commit sau mỗi lần gộp — docs/chuyen-giao-dien/quy-uoc.md mục 8); nguồn .vue / .ts,
# package.json… không vào gói. Bản dựng không có source map (vite.config.ts: sourcemap: false).
WEB, WEB_DIST = 'ui/web/', 'ui/web/dist/'
# Bản dựng phải ứng đúng nguồn: `npm run build` ghi dist/dau_nguon.txt = dấu nguồn (ui/web/dau-nguon.mjs); dau_nguon_web tính lại
# cùng cách trên cây mã — lệch (dist dựng từ nguồn cũ, nguồn sửa sau lần dựng) thì dừng. dist chép từ đĩa (đã kiểm dấu), không theo
# danh sách file trong git (dựng lại thì tên file băm đổi).
DAU_NGUON = 'dau_nguon.txt'
DAU_FILE_GOC = ('index.html', 'vite.config.ts', 'package-lock.json')
DAU_BO_QUA = {'src/route-map.d.ts'}
# File khởi động của hệ kia không vào gói: Windows chạy .bat, macOS chạy .command
CHI_WINDOWS, CHI_MAC = {'chay_giao_dien.bat'}, {'chay_giao_dien.command'}
# Phần quản trị không phát cho người dùng (28/10/2026): mã người dùng không được import các module này ở cấp module.
# 13/11/2026 (người dùng: quản lý bản đồ "chỉ quản trị viên"): router quan_tri_ban_do.py (bộ, tải / đọc .dgn — mục Bộ bản đồ của trang
# Quản trị) và xuat_ban_do_ngam.bat (đọc bản đồ ngầm; không còn ở CHEP) không vào gói — người dùng gói chỉ xem bản đồ và quy chủ.
# 14/11/2026: router quan_tri_dong_goi.py (mục Đóng gói — chạy chính script này từ trang Quản trị) cũng không vào gói.
QUAN_TRI = {'ui/core/quan_tri_kho.py', 'scripts/kho_chia_se.py', 'scripts/kho_nhan_so_huu.py',
            'scripts/kho_chuyen_len.py', 'scripts/kho_keo_ve.py', 'ui/api/routers/quan_tri_kho.py',
            'ui/api/routers/quan_tri_dia_ban.py', 'ui/core/quan_tri_dia_ban.py', 'ui/api/routers/quan_tri_ban_do.py',
            'ui/api/routers/quan_tri_dong_goi.py'}
BO_QUA = {'scripts/kho_thu_sheets.py', 'scripts/kho_thu_song.py'} | QUAN_TRI     # kho_thu_*: kiểm sống trên Drive thật, cần tests/
# Trang Quản trị (12/11/2026, người dùng: "trang này quản trị viên dùng, đóng gói cho user không bao giờ gửi kèm"; 13/11/2026 gộp hai
# trang Quản trị địa bàn + Quản trị kho thành một trang /quan_tri): ngoài hai router và phần thuần Python ở QUAN_TRI, chunk của trang
# trong bản dựng Vue (assets/quan_tri-<băm>.js / .css — trang và mọi thành phần components/quan_tri_dia_ban/, components/quan_tri_kho/, components/quan_tri_ban_do/,
# components/quan_tri_dong_goi/
# chỉ trang đó dùng) được THAY bằng vỏ rỗng trong gói: mã trang không đi kèm, còn tên file giữ nguyên để bảng nạp chunk của index không
# trỏ vào file thiếu. DAU_QUAN_TRI_WEB: chuỗi chỉ mã trang đó có — sau khi thay không được còn ở file nào.
TRANG_QUAN_TRI_WEB = ('quan_tri',)
VO_TRANG_JS = 'export default{render(){return null}};\n'
DAU_QUAN_TRI_WEB = ('/api/quan-tri-dia-ban', '/api/quan-tri-kho', '/api/quan-tri-ban-do', '/api/quan-tri-dong-goi')
# 16/11/2026, người dùng chọn "Có, kèm (b)": gói vẫn có trang Quản trị nhưng CHỈ các mục máy chủ trung tâm (người dùng / thiết bị / nhật ký /
# địa chỉ máy chủ), hiện với quản trị viên máy chủ trung tâm — trang riêng pages/quan_tri_trung_tam.vue (chunk quan_tri_trung_tam-*.js,
# thành phần components/quan_tri_trung_tam/ dùng chung với trang quan_tri), GIỮ trong gói; bo_trang_quan_tri_web kiểm nó còn nguyên.
TRANG_GIU_WEB = ('quan_tri_trung_tam',)
# Cấu hình địa bàn kèm gói (12/11/2026, người dùng chốt "kèm sẵn trong gói"): bản đóng gói không sửa được danh sách thôn, mã xã, quy đổi
# tờ… nên gói mang dia_ban.json + thon.json của từng địa bàn ở <gói>/cau_hinh_dia_ban/<tỉnh>/<xã>/ (cùng tên với config.CAU_HINH_GOI_DIR);
# máy chủ giao diện của gói chép vào data/ lúc khởi động (config.nap_cau_hinh_goi). Đổi cấu hình = dựng lại gói.
CAU_HINH_GOI = 'cau_hinh_dia_ban'
TEP_CAU_HINH = ('dia_ban.json', 'thon.json')
KHONG_KEM = 'khong'
_KHONG_DIA_BAN = {'templates', 'chuan'}
TEN_GOC = 'BaNin'                       # thư mục gốc trong ZIP → C:\BaNin
# Bản chỉ Rà soát OCR (--chi-ra-soat, 01/11/2026): mã như bản đầy đủ, PHIEN_BAN.txt thêm dòng DAU_CHI_RA_SOAT (cùng chữ với
# config.DAU_CHI_RA_SOAT) → app chỉ có trang Rà soát OCR, đọc data/ trên máy; cài vào thư mục riêng để không đè bản đầy đủ
TEN_GOC_RA_SOAT = 'BaNin_RaSoat'
DAU_CHI_RA_SOAT = 'Bản: chỉ Rà soát OCR'
# Bản chỉ Đổi tên theo mã GCN (--chi-doi-ten, 10/11/2026): cùng cách — dòng DAU_CHI_DOI_TEN (cùng chữ với config.DAU_CHI_DOI_TEN) →
# app chỉ có trang Đổi tên theo mã GCN
TEN_GOC_DOI_TEN = 'BaNin_DoiTen'
DAU_CHI_DOI_TEN = 'Bản: chỉ Đổi tên theo mã GCN'
# Bản không chạy OCR (--khong-ocr, 11/11/2026 — người dùng: "đóng gói 1 version có đủ, trừ doi_ten_gcn và Bước 4 — OCR hồ sơ quét. Nhất
# định có bước 5"): file và mã như bản đầy đủ (kèm OAuth client, mặc định kho Drive), dòng DAU_KHONG_OCR (cùng chữ với config.DAU_KHONG_OCR)
# → app không có trang Đổi tên theo mã GCN, trang Chạy bước OCR chỉ còn Bước 5
TEN_GOC_KHONG_OCR = 'BaNin_KhongOCR'
DAU_KHONG_OCR = 'Bản: không chạy OCR'
# Chế độ kho của gói (--che-do, 14/11/2026 — người dùng chọn "Chế độ máy" khi gói kho Drive không có trang Tiếp nhận, mã QR điện thoại ở
# Nhập đơn, Tiến độ, Báo cáo ngày): "may" ghi dòng DAU_CHE_DO_MAY (cùng chữ với config.DAU_CHE_DO_MAY) → kho.che_do() mặc định 'local'
CHE_DO_GOI = ('may', 'drive')
DAU_CHE_DO_MAY = 'Chế độ: máy'
CONG_THU = 8597                     # cổng phụ chạy thử máy chủ giao diện của gói ở bước [7] (không đụng 8501 / 8502)
# Bước kiểm [7] của bản chỉ Đổi tên chỉ chạy test của trang đó + RapidOCR (11/11/2026, người dùng: "tôi chỉ cần đóng gói phần
# doi_ten_gcn thôi" — cả bộ ~35–40 phút, bộ này vài phút); mã khác vẫn biên dịch và phải nạp được (bước kiểm nạp module)
TEST_CHI_DOI_TEN = ('tests/test_doi_ten_gcn.py', 'tests/api/test_api_doi_ten_gcn.py', 'tests/test_toa_do.py',
                    'tests/api/test_api_bo_sung_d.py::test_doi_ten_noi_gcn_va_an_cot_ban_dong_goi',     # ẩn cột ở bản đóng gói
                    'tests/api/test_api_bo_sung_d.py::test_doi_ten_cau_may_toc_do_va_so_luong_song_song')  # dòng cấu hình máy, GPU
GIO_TEST_TOI_DA = 90 * 60           # giây chờ bộ test trên cây biên dịch (bình thường 15–30 phút); quá thì dừng thay vì treo cả lần dựng
DONG_VO_TOI_DA = 12


class LoiDongGoi(Exception):
    pass


# ----------------------------------------------------------------------------
# Biến đổi mã (thuần, có test: tests/test_dong_goi.py)
# ----------------------------------------------------------------------------
def chon_file(ds, mac=False):
    """File (đường dẫn kiểu git) đưa vào gói."""
    bo = BO_QUA | (CHI_WINDOWS if mac else CHI_MAC)
    return sorted(f for f in ds if f.startswith(CHEP) and f not in bo and not f.startswith(WEB))


def dau_nguon_web(web):
    """Dấu nguồn của giao diện Vue trong thư mục web (ui/web) — giống hệt dauNguon của ui/web/dau-nguon.mjs: SHA-256 qua các file src/**
    và DAU_FILE_GOC (trừ DAU_BO_QUA), đường dẫn posix xếp tăng, mỗi file `<đường dẫn>\0<nội dung CRLF → LF>\0`."""
    web = Path(web)
    ds = sorted({p.relative_to(web).as_posix() for p in (web / 'src').rglob('*') if p.is_file()} | set(DAU_FILE_GOC))
    h = hashlib.sha256()
    for p in ds:
        if p in DAU_BO_QUA:
            continue
        h.update(p.encode('utf-8') + b'\0' + (web / p).read_bytes().replace(b'\r\n', b'\n') + b'\0')
    return h.hexdigest()


def kiem_dist(web):
    """'' nếu ui/web/dist dựng đúng từ nguồn hiện tại, không thì câu lỗi."""
    web = Path(web)
    if not (web / 'dist' / 'index.html').is_file():
        return 'chưa có bản dựng giao diện ui/web/dist/index.html'
    f = web / 'dist' / DAU_NGUON
    if not f.is_file():
        return f'bản dựng ui/web/dist không có {DAU_NGUON} (dựng bằng bản cũ của vite.config.ts) — không biết nó ứng với nguồn nào'
    if f.read_text(encoding='utf-8').strip() != dau_nguon_web(web):
        return 'bản dựng ui/web/dist không khớp nguồn ui/web/src (nguồn sửa sau lần dựng)'
    return ''


def bo_trang_quan_tri_web(dist):
    """Thay chunk của các trang quản trị (TRANG_QUAN_TRI_WEB) trong bản dựng Vue CỦA GÓI bằng vỏ rỗng — .js thành một thành phần không vẽ
    gì, .css rỗng — rồi kiểm không file nào của bản dựng còn chuỗi DAU_QUAN_TRI_WEB. → tên các file đã thay. Bản dựng không có chunk, chunk
    xuất thêm thứ khác ngoài thành phần trang (file khác đang dùng chung mã với nó), hay còn sót chuỗi → LoiDongGoi."""
    assets = Path(dist) / 'assets'
    da = []
    for ten in TRANG_QUAN_TRI_WEB:
        js = sorted(assets.glob(f'{ten}-*.js'))
        if not js:
            raise LoiDongGoi(f'Bản dựng giao diện không có chunk {ten}-*.js — trang đổi tên hay bị gộp vào chunk khác? Sửa TRANG_QUAN_TRI_WEB')
        for f in js:
            s = f.read_text(encoding='utf-8')
            if len(re.findall(r'\bexport\s*[{*]|\bexport default\b', s)) != 1 or not re.search(r'export\s*\{\s*[\w$]+ as default\s*\}\s*;?\s*$', s):
                raise LoiDongGoi(f'Chunk {f.name} không chỉ xuất thành phần trang (file khác dùng chung mã với trang quản trị?) — không thay '
                                 'bằng vỏ được; để mã chỉ trang quản trị dùng trong components của trang đó')
            f.write_text(VO_TRANG_JS, encoding='utf-8')
            da.append(f.name)
        for f in sorted(assets.glob(f'{ten}-*.css')):
            f.write_text('', encoding='utf-8')
            da.append(f.name)
    con = sorted(f.relative_to(dist).as_posix() for f in Path(dist).rglob('*')
                 if f.is_file() and f.suffix in ('.js', '.css', '.html')
                 and any(d in f.read_text(encoding='utf-8', errors='ignore') for d in DAU_QUAN_TRI_WEB))
    if con:
        raise LoiDongGoi(f'Bản dựng giao diện của gói còn mã trang quản trị ({", ".join(DAU_QUAN_TRI_WEB)}) ở: {", ".join(con)}')
    for ten in TRANG_GIU_WEB:                     # trang Quản trị máy chủ trung tâm phải còn nguyên (không bị thay, không bị gộp mất)
        if not any(f.read_text(encoding='utf-8') != VO_TRANG_JS for f in assets.glob(f'{ten}-*.js')):
            raise LoiDongGoi(f'Bản dựng giao diện của gói thiếu chunk {ten}-*.js (trang Quản trị máy chủ trung tâm) — trang đổi tên? Sửa TRANG_GIU_WEB')
    return da


def dia_ban_co(data):
    """Địa bàn có trong thư mục data/ (như config.liet_ke_dia_ban): <tỉnh>/<xã> có dau_vao/, bỏ thư mục hệ thống và thư mục bắt đầu bằng '_'."""
    data = Path(data)
    if not data.is_dir():
        return []
    return [f'{t.name}/{x.name}' for t in sorted(p for p in data.iterdir() if p.is_dir() and not p.name.startswith('_') and p.name not in _KHONG_DIA_BAN)
            for x in sorted(p for p in t.iterdir() if p.is_dir() and (p / 'dau_vao').is_dir())]


def chep_cau_hinh_dia_ban(data, goi, chon=''):
    """Chép cấu hình địa bàn (TEP_CAU_HINH) từ data/<tỉnh>/<xã>/ vào <gói>/cau_hinh_dia_ban/<tỉnh>/<xã>/ → [(địa bàn, [file đã chép])].
    chon: '' = mọi địa bàn có trong data/; 'a/b,c/d' = đúng các địa bàn đó (không có trong data/ → LoiDongGoi); 'khong' = không kèm.
    Địa bàn chưa có file nào vẫn có dia_ban.json '{}' (để máy nhận tạo được thư mục địa bàn). File JSON hỏng → LoiDongGoi."""
    if chon.strip().lower() == KHONG_KEM:
        return []
    co = dia_ban_co(data)
    ds = [s.strip().replace('\\', '/') for s in chon.split(',') if s.strip()] or co
    la = [d for d in ds if d not in co]
    if la:
        raise LoiDongGoi(f'--dia-ban: không có trong data/: {", ".join(la)} (đang có: {", ".join(co) or "chưa có địa bàn nào"})')
    out = []
    for db in ds:
        dich = Path(goi) / CAU_HINH_GOI / db
        dich.mkdir(parents=True, exist_ok=True)
        da = []
        for ten in TEP_CAU_HINH:
            f = Path(data) / db / ten
            if not f.is_file():
                continue
            try:
                if not isinstance(json.loads(f.read_text(encoding='utf-8')), dict):
                    raise ValueError
            except ValueError:
                raise LoiDongGoi(f'--dia-ban: {db}/{ten} hỏng (không đọc được) — sửa ở trang Quản trị địa bàn rồi dựng lại') from None
            shutil.copy2(f, dich / ten)
            da.append(ten)
        if not da:
            (dich / TEP_CAU_HINH[0]).write_text('{}', encoding='utf-8')
        out.append((db, da))
    return out


def huong_dan_goi(ten_goc):
    """File hướng dẫn sử dụng gửi kèm bản có thư mục gốc ten_goc (BaNin / BaNin_RaSoat / BaNin_DoiTen / BaNin_KhongOCR) — vào gốc gói thành
    TEN_HUONG_DAN."""
    return HUONG_DAN / f'{ten_goc}.md'




def khoi_main(src, ten):
    """Lời gọi trong khối `if __name__ == '__main__':` ('main()' / 'sys.exit(main())'); None nếu không có khối."""
    for node in ast.parse(src, ten).body:
        if isinstance(node, ast.If) and ast.unparse(node.test) == "__name__ == '__main__'":
            goi = [ast.unparse(s) for s in node.body]
            if goi in (['main()'], ['sys.exit(main())']):
                return goi[0]
            raise LoiDongGoi(f'{ten}:{node.lineno}: khối __main__ chỉ được gọi main() hoặc sys.exit(main())')
    return None


def ten_bien_dich(stem):
    """Tên module khi biên dịch: Nuitka sinh mã C sai cho tên bắt đầu bằng số → _m_<tên>."""
    return stem if stem.isidentifier() else f'_m_{stem}'


def vo_script(stem, goi_main):
    """Vỏ cùng tên script: chạy bằng đường dẫn thì gọi main() bản biên dịch; import theo tên (tên bắt đầu bằng số, không có
    .pyd cùng tên) thì trả về module biên dịch. Tên hợp lệ thì .pyd cùng tên được nạp trước vỏ khi import."""
    mod = ten_bien_dich(stem)
    return (f'# Vỏ của {stem}.py: mã đã biên dịch nằm trong {mod}.*.pyd (dong_goi)\n'
            'import importlib\nimport sys\n\n'
            f"_m = importlib.import_module('{mod}')\n"
            "if __name__ == '__main__':\n"
            f"    {goi_main.replace('main()', '_m.main()')}\n"
            f"elif __name__ == '{stem}':\n"
            '    sys.modules[__name__] = _m\n')


def kiem_vo(goc):
    """.py nào dưới goc (ngoài python/) không phải vỏ: dài quá DONG_VO_TOI_DA dòng hoặc có def / class / lambda."""
    sai = []
    for p in sorted(goc.rglob('*.py')):
        if (goc / 'python') in p.parents:
            continue
        src = p.read_text(encoding='utf-8')
        co_ham = any(isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)) for n in ast.walk(ast.parse(src)))
        if co_ham or len(src.splitlines()) > DONG_VO_TOI_DA:
            sai.append(p.relative_to(goc).as_posix())
    return sai


# ----------------------------------------------------------------------------
# Các bước dựng
# ----------------------------------------------------------------------------
def _git(*tham_so):
    return subprocess.run(['git', *tham_so], cwd=ROOT, capture_output=True, check=True).stdout.decode('utf-8')


def duong_ngan(p):
    """Tạo thư mục p nếu chưa có → đường dẫn tuyệt đối của nó; trên Windows ở dạng tên ngắn 8.3 (GetShortPathNameW: "Bá Nin Land
    Documents" → "BNINLA~1") để MSVC / Nuitka chỉ thấy đường dẫn không dấu. Không resolve(): nó mở lại tên dài có dấu. Ổ không có tên
    ngắn cho phần có dấu → trả nguyên (main dừng: thư mục dựng phải không dấu)."""
    p = Path(os.path.abspath(p))
    p.mkdir(parents=True, exist_ok=True)
    if not WINDOWS:
        return p
    import ctypes
    from ctypes import wintypes
    ham = ctypes.windll.kernel32.GetShortPathNameW
    ham.argtypes, ham.restype = (wintypes.LPCWSTR, wintypes.LPWSTR, wintypes.DWORD), wintypes.DWORD
    buf = ctypes.create_unicode_buffer(32768)
    return Path(buf.value) if ham(str(p), buf, len(buf)) else p


def env_msvc():
    """Biến môi trường của vcvars64.bat thuộc bản Visual Studio mới nhất có bộ C++ x64."""
    vs = subprocess.run([str(VSWHERE), '-latest', '-products', '*', '-requires', 'Microsoft.VisualStudio.Component.VC.Tools.x86.x64',
                         '-property', 'installationPath'], capture_output=True, text=True).stdout.strip() if VSWHERE.is_file() else ''
    bat = Path(vs) / 'VC' / 'Auxiliary' / 'Build' / 'vcvars64.bat'
    if not vs or not bat.is_file():
        raise LoiDongGoi('Không thấy Visual Studio có bộ C++ x64: cài Build Tools, chọn "Desktop development with C++"')
    # cmd /u: lệnh set in UTF-16 (PATH có thể có chữ có dấu); chuỗi lệnh truyền nguyên văn vì list2cmdline thêm \" mà cmd không hiểu
    out = subprocess.run(f'cmd /u /c ""{bat}" >nul && set"', capture_output=True, check=True).stdout.decode('utf-16-le')
    return dict(d.split('=', 1) for d in out.splitlines() if '=' in d and not d.startswith('='))


def env_python_goi():
    env = {**os.environ, 'PYTHONNOUSERSITE': '1', 'PYTHONUTF8': '1', 'PIP_DISABLE_PIP_VERSION_CHECK': '1'}
    env.pop('PYTHONHOME', None)
    env.pop('PYTHONPATH', None)
    return env


def bien_dich(cwd, ten, la_goi, env, jobs, log):
    """Nuitka --module trong thư mục cwd (.pyd ra cạnh nguồn). Trả None nếu được, không thì đường dẫn log."""
    lenh = [sys.executable, '-m', 'nuitka', '--module', ten, '--nofollow-imports', '--python-flag=no_docstrings',
            '--no-pyi-file', '--remove-output', f'--jobs={jobs}'] + ([f'--include-package={ten}'] if la_goi else [])
    with open(log, 'w', encoding='utf-8', errors='replace') as f:
        r = subprocess.run(lenh, cwd=cwd, env=env, stdin=subprocess.DEVNULL, stdout=f, stderr=subprocess.STDOUT)
    return None if r.returncode == 0 else log


def thu_vien_goi(requirements, freeze):
    """(dòng cài, dòng ghim) cho Python của gói Windows từ chữ requirements.txt và `pip freeze` máy dựng: bỏ chú thích, dòng trống,
    pytest; onnxruntime → onnxruntime-directml (11/11/2026): RapidOCR của máy nhận đọc bằng card màn hình bất kỳ có DirectX 12 (không
    có card thì bản này vẫn chạy CPU); ghim mọi gói `tên==bản` của máy dựng trừ onnxruntime* (máy dựng có thể là bản CPU / CUDA)."""
    can = [re.sub(r'^onnxruntime\b(?![-_])', 'onnxruntime-directml', d) for d in requirements.splitlines()
           if d.strip() and not d.lstrip().startswith('#') and not d.lower().startswith('pytest')]
    ghim = [d for d in freeze.splitlines() if re.fullmatch(r'[A-Za-z0-9_.\-]+==\S+', d) and not d.lower().startswith('onnxruntime')]
    return can, ghim


def kem_python(dich, thu_muc):
    """Chép Python đang chạy (bỏ site-packages, test) vào dich, cài thư viện của requirements.txt (trừ pytest) đúng phiên
    bản đang dùng ở máy dựng (pip freeze làm constraints) — thu_vien_goi, onnxruntime thành bản DirectML."""
    goc = Path(sys.base_prefix)
    dich.mkdir()
    for f in goc.iterdir():
        if f.is_file() and (f.suffix.lower() in ('.exe', '.dll') or f.name == 'LICENSE.txt'):
            shutil.copy2(f, dich / f.name)
    shutil.copytree(goc / 'DLLs', dich / 'DLLs')
    if (goc / 'tcl').is_dir():      # thư viện Tcl/Tk của tkinter — thiếu thì nút Chọn thư mục không mở được hộp thoại (10/11/2026)
        shutil.copytree(goc / 'tcl', dich / 'tcl', ignore=shutil.ignore_patterns('__pycache__'))
    shutil.copytree(goc / 'Lib', dich / 'Lib', ignore=shutil.ignore_patterns('site-packages', 'test', 'idlelib', 'turtledemo', '__pycache__'))
    freeze = subprocess.run([sys.executable, '-m', 'pip', 'freeze', '--exclude-editable'], capture_output=True, text=True, check=True).stdout
    can, ghim = thu_vien_goi((ROOT / 'requirements.txt').read_text(encoding='utf-8'), freeze)
    (thu_muc / 'requirements.txt').write_text('\n'.join(can) + '\n', encoding='utf-8')
    (thu_muc / 'constraints.txt').write_text('\n'.join(ghim) + '\n', encoding='utf-8')
    py, env = str(dich / 'python.exe'), env_python_goi()
    subprocess.run([py, '-m', 'ensurepip'], env=env, check=True, capture_output=True)     # cảnh báo "Scripts not on PATH" vô ích
    subprocess.run([py, '-m', 'pip', 'install', '-q', '--no-warn-script-location', '-r', str(thu_muc / 'requirements.txt'),
                    '-c', str(thu_muc / 'constraints.txt')], env=env, check=True)
    shutil.rmtree(dich / 'Scripts', ignore_errors=True)      # pip.exe… trỏ đường dẫn tuyệt đối máy dựng: không dùng
    return dich / 'python.exe'


def kem_thu_vien_mac(goi, thu_muc):
    """macOS: gói không kèm Python — ghi requirements.txt (trừ pytest, pywin32) + constraints.txt (pip freeze máy dựng) vào gốc gói
    cho chay_giao_dien.command; dựng venv kiểm thu_muc/py_mac đúng cách file đó làm. Trả đường dẫn python của venv."""
    can = [d for d in (ROOT / 'requirements.txt').read_text(encoding='utf-8').splitlines()
           if d.strip() and not d.lstrip().startswith('#') and not d.lower().startswith(('pytest', 'pywin32'))]
    freeze = subprocess.run([sys.executable, '-m', 'pip', 'freeze', '--exclude-editable'], capture_output=True, text=True, check=True).stdout
    (goi / 'requirements.txt').write_text('\n'.join(can) + '\n', encoding='utf-8')
    (goi / 'constraints.txt').write_text('\n'.join(d for d in freeze.splitlines() if re.fullmatch(r'[A-Za-z0-9_.\-]+==\S+', d)) + '\n',
                                         encoding='utf-8')
    venv = thu_muc / 'py_mac'
    _xoa(venv)
    subprocess.run([sys.executable, '-m', 'venv', str(venv)], check=True)
    py = venv / 'bin' / 'python3'
    subprocess.run([str(py), '-m', 'pip', 'install', '-q', '--disable-pip-version-check', '-r', str(goi / 'requirements.txt'),
                    '-c', str(goi / 'constraints.txt')], env=env_python_goi(), check=True)
    return py


def _xoa(p):
    if p.exists():
        shutil.rmtree(p)


def chay_test(lenh, cwd):
    """Chạy bộ test trên cây đã biên dịch, chờ tối đa GIO_TEST_TOI_DA. Quá giờ: nếu pytest đã in dòng tổng kết toàn 'passed' (mọi test
    qua nhưng tiến trình không thoát — gặp 10/11/2026) thì coi là đạt và ghi rõ; còn lại coi là hỏng."""
    try:
        return subprocess.run(lenh, cwd=cwd, capture_output=True, text=True, timeout=GIO_TEST_TOI_DA)
    except subprocess.TimeoutExpired as e:
        ra = e.stdout if isinstance(e.stdout, str) else (e.stdout or b'').decode('utf-8', 'replace')
        cuoi = (ra.strip().splitlines() or [''])[-1]
        dat = bool(re.search(r'\d+ passed', cuoi)) and not re.search(r'failed|error', cuoi)
        ghi = f'{cuoi} — pytest không thoát sau {GIO_TEST_TOI_DA // 60} phút, đã dừng' if dat else f'pytest quá {GIO_TEST_TOI_DA // 60} phút chưa xong'
        return subprocess.CompletedProcess(lenh, 0 if dat else 1, ra + '\n' + ghi + '\n', '')


def _lay(cong, duong, accept='application/json'):
    rq = urllib.request.Request(f'http://127.0.0.1:{cong}{duong}', headers={'Accept': accept})
    try:
        with urllib.request.urlopen(rq, timeout=5) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def kiem_trang(trang, chi_ra_soat=False, chi_doi_ten=False, khong_ocr=False):
    """Danh sách mã trang máy chủ của gói trả ở /api/he-thong/khoi-dong đúng bản không → câu lỗi ('' = đúng)."""
    mong = ['doi_ten_gcn'] if chi_doi_ten else ['ra_soat_ocr'] if chi_ra_soat else None
    if mong is not None:
        return '' if trang == mong else f'bản một trang phải chỉ có {mong}, máy chủ trả {trang}'
    if {'quan_tri', 'quan_tri_kho', 'quan_tri_dia_ban'} & set(trang) or not {'luong_excel', 'ra_soat_ocr', 'ban_do', 'huong_dan'} <= set(trang):
        return f'bản đầy đủ phải đủ trang người dùng và không có trang Quản trị, máy chủ trả {trang}'
    if khong_ocr and ('doi_ten_gcn' in trang or 'luong_ocr' not in trang):
        return f'bản không chạy OCR phải không có trang Đổi tên theo mã GCN và vẫn có trang Chạy bước OCR (Bước 5), máy chủ trả {trang}'
    return ''


def kiem_may_chu(py, cwd, env, du_lieu, chi_ra_soat=False, chi_doi_ten=False, khong_ocr=False, cong=CONG_THU, cho=120, dia_ban=(),
                 che_do_may=False):
    """Python CỦA GÓI chạy thật scripts/may_chu_giao_dien.py (cổng phụ, cây dữ liệu rỗng, chế độ máy): --help và bộ test (chạy bằng
    Python máy dựng) không bắt được gói thiếu uvicorn / python-multipart hay bản dựng web. Kiểm: sức khỏe có dấu gtdd-giao-dien, GET /
    ra index.html của SPA, danh sách trang đúng bản, không có tuyến /api/quan-tri-kho, /api/quan-tri-dia-ban (router quản trị không vào
    gói), và các địa bàn kèm cấu hình (dia_ban) đã có trong danh sách địa bàn của cây dữ liệu rỗng (config.nap_cau_hinh_goi). Gói chế độ
    máy (che_do_may): chạy không đặt KHO_BACKEND, đòi /api/he-thong/khoi-dong báo chế độ local — như máy nhận (14/11/2026: gói kho Drive
    không có Lưu vào hồ sơ / Tiến độ mà bước kiểm không thấy vì luôn chạy KHO_BACKEND=local). → câu tóm tắt."""
    _xoa(du_lieu)
    (du_lieu / 'data').mkdir(parents=True)
    log = du_lieu / 'may_chu.log'
    with open(log, 'w', encoding='utf-8', errors='replace') as f:
        env_may_chu = {k: v for k, v in env.items() if k != 'KHO_BACKEND'} if che_do_may else {**env, 'KHO_BACKEND': 'local'}
        p = subprocess.Popen([str(py), '-X', 'utf8', 'scripts/may_chu_giao_dien.py', '--cong', str(cong), '--data-root', str(du_lieu)],
                             cwd=cwd, env=env_may_chu, stdin=subprocess.DEVNULL, stdout=f, stderr=subprocess.STDOUT)
    try:
        het = time.monotonic() + cho
        while True:
            if p.poll() is not None:
                ra = log.read_text(encoding='utf-8', errors='replace')[-1500:]
                raise LoiDongGoi(f'Máy chủ giao diện của gói thoát (mã {p.returncode}):\n{ra}')
            try:
                if b'gtdd-giao-dien' in _lay(cong, '/api/he-thong/suc-khoe')[1]:
                    break
            except OSError:
                pass
            if time.monotonic() > het:
                raise LoiDongGoi(f'Máy chủ giao diện của gói không lên sau {cho} giây, xem {log}')
            time.sleep(1)
        ma, than = _lay(cong, '/', 'text/html')
        if ma != 200 or b'<div id="app"' not in than:
            raise LoiDongGoi(f'GET / của máy chủ gói không ra trang giao diện (mã {ma})')
        kd = json.loads(_lay(cong, '/api/he-thong/khoi-dong')[1])
        trang = [t['ma'] for t in kd['trang']]
        sai = kiem_trang(trang, chi_ra_soat, chi_doi_ten, khong_ocr) or ('' if kd.get('ban_phat_hanh') else 'máy chủ gói không nhận PHIEN_BAN.txt')
        if not sai and che_do_may and kd.get('che_do_kho') != 'local':
            sai = f'gói chế độ máy mà máy chủ chạy chế độ {kd.get("che_do_kho")!r} — Lưu vào hồ sơ, Tiến độ sẽ bị chặn'
        if sai:
            raise LoiDongGoi(f'Máy chủ giao diện của gói: {sai}')
        ma_qt = _lay(cong, '/api/quan-tri-kho/trang-thai')[0]
        if ma_qt != 404:
            raise LoiDongGoi(f'Máy chủ gói còn tuyến Quản trị kho (/api/quan-tri-kho/trang-thai → {ma_qt}, phải 404)')
        ma_db = _lay(cong, '/api/quan-tri-dia-ban/tong-quan')[0]
        if ma_db != 404:
            raise LoiDongGoi(f'Máy chủ gói còn tuyến Quản trị địa bàn (/api/quan-tri-dia-ban/tong-quan → {ma_db}, phải 404)')
        ma_dg = _lay(cong, '/api/quan-tri-dong-goi')[0]
        if ma_dg != 404:
            raise LoiDongGoi(f'Máy chủ gói còn tuyến Đóng gói (/api/quan-tri-dong-goi → {ma_dg}, phải 404)')
        if dia_ban:
            co = {d['ma'] for d in json.loads(_lay(cong, '/api/dia-ban/danh-sach')[1])['ds']}
            if not set(dia_ban) <= co:
                raise LoiDongGoi(f'Máy chủ gói không nạp cấu hình địa bàn kèm gói: cần {sorted(dia_ban)}, danh sách địa bàn chỉ có {sorted(co)}')
        return (f'máy chủ giao diện của gói chạy được (cổng {cong}): {len(trang)} trang ({", ".join(trang)}), không có Quản trị kho, '
                'Quản trị địa bàn' + (', chế độ máy' if che_do_may else ''))
    finally:
        p.terminate()
        try:
            p.wait(15)
        except subprocess.TimeoutExpired:
            p.kill()


def main():
    p = argparse.ArgumentParser(description='Dựng gói phát cho máy khác: mã biên dịch bằng Nuitka (không kèm nguồn), kèm Python, '
                                            'nén ZIP vào dist/')
    p.add_argument('--google-client', default=str(ROOT / '.secrets' / 'google_client.json'), help='OAuth client Desktop đi kèm gói')
    p.add_argument('--thu-muc', default=str(ROOT / THU_MUC_DUNG),
                   help=f'thư mục dựng (mặc định {THU_MUC_DUNG}/ trong thư mục dự án; đường dẫn có dấu đi qua tên ngắn 8.3)')
    p.add_argument('--song-song', type=int, default=4, help='số lần biên dịch chạy cùng lúc (mặc định 4)')
    p.add_argument('--che-do', choices=CHE_DO_GOI, default='may',
                   help='chế độ kho của gói: may (mặc định — data\\ của máy nhận, có Lưu vào hồ sơ, Tiến độ) hoặc drive (kho '
                        'chung Google Drive); bản --chi-ra-soat / --chi-doi-ten luôn chế độ máy')
    p.add_argument('--chua-commit', action='store_true', help='cho dựng khi cây git còn sửa chưa commit (PHIEN_BAN.txt ghi rõ)')
    p.add_argument('--chi-ra-soat', action='store_true', help='bản chỉ có trang Rà soát OCR, đọc data/ trên máy (không kho Drive, không '
                                                              'kèm OAuth client) → dist/BaNin_RaSoat_<ngày>_<commit>.zip')
    p.add_argument('--chi-doi-ten', action='store_true', help='bản chỉ có trang Đổi tên theo mã GCN (làm trên thư mục của máy, không kho '
                                                              'Drive, không kèm OAuth client) → dist/BaNin_DoiTen_<ngày>_<commit>.zip')
    p.add_argument('--khong-ocr', action='store_true', help='bản đầy đủ trừ trang Đổi tên theo mã GCN và Bước 4 OCR hồ sơ quét (trang Chạy '
                                                            'bước OCR chỉ còn Bước 5) → dist/BaNin_KhongOCR_<ngày>_<commit>.zip')
    p.add_argument('--dia-ban', default='', metavar='TINH/XA[,…]',
                   help='địa bàn kèm cấu hình vào gói (dia_ban.json + thon.json trong data/<tỉnh>/<xã>/ — bản đóng gói không sửa được cấu hình '
                        f'địa bàn); cách nhau dấu phẩy; bỏ trống = mọi địa bàn trong data/; "{KHONG_KEM}" = không kèm (bản --chi-doi-ten không kèm)')
    a = p.parse_args()
    t0 = datetime.now()
    if a.chi_ra_soat + a.chi_doi_ten + a.khong_ocr > 1:
        raise LoiDongGoi('Chọn một trong ba: --chi-ra-soat, --chi-doi-ten hoặc --khong-ocr')
    mot_trang = a.chi_ra_soat or a.chi_doi_ten          # bản một trang: không đăng nhập Google, dấu riêng trong PHIEN_BAN.txt
    che_do_may = a.che_do == 'may' and not mot_trang    # bản một trang tự luôn chế độ máy (config.CHI_RA_SOAT / CHI_DOI_TEN), khỏi ghi dấu

    print('[1] Kiểm máy dựng')
    if not WINDOWS and not a.chi_ra_soat:
        raise LoiDongGoi('Trên macOS chỉ dựng bản --chi-ra-soat (bản đầy đủ cần MicroStation, Tesseract… của Windows)')
    if sys.version_info[:2] != (3, 13):
        raise LoiDongGoi(f'Cần Python 3.13 (đang {platform.python_version()})')
    thu_muc, client = duong_ngan(a.thu_muc), Path(a.google_client)
    if not str(thu_muc).isascii():
        raise LoiDongGoi(f'Thư mục dựng phải không dấu: {thu_muc} — ổ đĩa không có tên ngắn 8.3 cho phần có dấu, truyền --thu-muc là '
                         'đường dẫn không dấu')
    if not mot_trang and not client.is_file():
        raise LoiDongGoi(f'Không thấy {client} (OAuth client Desktop của tài khoản kho) — truyền --google-client')
    # stdin đóng: chưa nạp vcvars nên Nuitka không thấy VS 2026 và hỏi tải Zig — nhận "no" ngay, vẫn in phiên bản, mã thoát 0
    nuitka = subprocess.run([sys.executable, '-m', 'nuitka', '--version'], capture_output=True, text=True, stdin=subprocess.DEVNULL)
    if nuitka.returncode:
        raise LoiDongGoi('Chưa cài Nuitka: pip install -r dong_goi/requirements.txt')
    commit = _git('rev-parse', '--short', 'HEAD').strip()
    chua_commit = bool(_git('status', '--porcelain', '--untracked-files=no').strip())
    if chua_commit and not a.chua_commit:
        raise LoiDongGoi('Cây git còn sửa chưa commit: commit trước (gói ứng đúng một commit), hoặc --chua-commit để thử')
    env_bd = env_msvc() if WINDOWS else dict(os.environ)          # macOS: Nuitka tự tìm clang (Xcode Command Line Tools)
    print(f'   ✓ Python {platform.python_version()}, Nuitka {nuitka.stdout.split()[0]}, {"MSVC" if WINDOWS else platform.machine()}, commit {commit}'
          + (' (+ sửa chưa commit)' if chua_commit else '') + f'; thư mục dựng {thu_muc}')

    ten_goc = TEN_GOC_RA_SOAT if a.chi_ra_soat else TEN_GOC_DOI_TEN if a.chi_doi_ten else TEN_GOC_KHONG_OCR if a.khong_ocr else TEN_GOC
    goi, thu, log_dir = thu_muc / ten_goc, thu_muc / 'thu_test', thu_muc / 'log'
    for d in (goi, thu, log_dir):
        _xoa(d)
    log_dir.mkdir(parents=True)

    print('[2] Chép mã theo git')
    tat_ca = [f for f in _git('ls-files', '-z').split('\0') if f]
    vao_goi = chon_file(tat_ca, mac=not WINDOWS)
    for f in vao_goi:
        (goi / f).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / f, goi / f)
    if not WINDOWS:                       # Finder chỉ chạy .command có quyền thực thi (git trên Windows không giữ được bit này)
        (goi / 'chay_giao_dien.command').chmod(0o755)
    if not mot_trang:                     # bản một trang không đăng nhập Google
        (goi / '.secrets').mkdir()
        shutil.copy2(client, goi / '.secrets' / 'google_client.json')
    shutil.copy2(huong_dan_goi(ten_goc), goi / TEN_HUONG_DAN)
    print(f'   ✓ {len(vao_goi)} file + {TEN_HUONG_DAN}' + ('' if mot_trang else ' + .secrets/google_client.json'))

    sai = kiem_dist(ROOT / WEB)
    if sai:
        raise LoiDongGoi(f'{sai[0].upper() + sai[1:]}: dựng lại (cd ui/web ; npm ci ; npm run build); nhánh tích hợp thì phiên điều phối '
                         'dựng rồi commit: git add -f ui/web/dist')
    shutil.copytree(ROOT / WEB_DIST, goi / WEB_DIST)
    print(f'   ✓ bản dựng giao diện khớp nguồn: {sum(1 for f in (goi / WEB_DIST).rglob("*") if f.is_file())} file trong {WEB_DIST}')
    print(f'   ✓ trang quản trị địa bàn không vào gói — thay bằng vỏ rỗng: {", ".join(bo_trang_quan_tri_web(goi / WEB_DIST))}; '
          'giữ trang Quản trị máy chủ trung tâm')
    cau_hinh = [] if a.chi_doi_ten else chep_cau_hinh_dia_ban(ROOT / 'data', goi, a.dia_ban)
    print('   ✓ cấu hình địa bàn kèm gói: ' + ('; '.join(f'{db} ({", ".join(tep) or "chưa khai gì"})' for db, tep in cau_hinh) or 'không kèm'))
    ui, scripts = goi / 'ui', goi / 'scripts'

    print('[4] Biên dịch (Nuitka)')
    vo, viec, module = {}, [], []
    for f in sorted(scripts.glob('*.py')):
        goi_main = khoi_main(f.read_text(encoding='utf-8'), f'scripts/{f.name}')
        if goi_main:
            vo[f] = goi_main
        mod = ten_bien_dich(f.stem)
        if mod != f.stem:
            shutil.copy2(f, scripts / f'{mod}.py')
        viec.append((scripts, f'{mod}.py', False))
        module.append(f.stem)
    for goc in (scripts, ui):
        for d in sorted(x for x in goc.iterdir() if (x / '__init__.py').is_file()):
            viec.append((goc, d.name, True))
            module += [d.name] + ['.'.join((d.name, *s.relative_to(d).with_suffix('').parts)) for s in sorted(d.rglob('*.py'))
                                  if s.name != '__init__.py']
    jobs = max(1, (os.cpu_count() or 4) // a.song_song)
    loi = []
    with ThreadPoolExecutor(a.song_song) as ex:
        tuong_lai = {ex.submit(bien_dich, cwd, ten, la_goi, env_bd, jobs, log_dir / f'{Path(ten).stem}.log'): ten
                     for cwd, ten, la_goi in viec}
        for i, t in enumerate(as_completed(tuong_lai), 1):
            if t.result():
                loi.append(t.result())
            print(f'   {"✗" if t.result() else "✓"} {i}/{len(viec)} {tuong_lai[t]} ({(datetime.now() - t0).seconds // 60} phút)', flush=True)
    if loi:
        raise LoiDongGoi('Biên dịch lỗi, xem log: ' + ', '.join(str(x) for x in loi))

    print('[5] Thay mã nguồn bằng vỏ')
    for f in scripts.glob('*.py'):
        f.unlink()
    for f, goi_main in vo.items():
        f.write_text(vo_script(f.stem, goi_main), encoding='utf-8')
    for goc in (scripts, ui):
        for d in [x for x in goc.iterdir() if (x / '__init__.py').is_file()]:
            shutil.rmtree(d)
    for d in list(goi.rglob('__pycache__')):
        shutil.rmtree(d)
    sai = kiem_vo(goi)
    if sai:
        raise LoiDongGoi(f'Còn .py không phải vỏ trong gói: {sai}')
    print(f'   ✓ {len(vo)} vỏ script; không còn mã nguồn')

    print('[6] Kèm Python và thư viện' if WINDOWS else '[6] Danh sách thư viện (chay_giao_dien.command tự cài lần đầu)')
    py = kem_python(goi / 'python', thu_muc) if WINDOWS else kem_thu_vien_mac(goi, thu_muc)
    if WINDOWS:     # dấu thư viện (trung_tam/goi_ma.py): app cập nhật thư mục lần đầu khỏi tải lại python/ khi thư viện không đổi
        sys.path.insert(0, str(ROOT))
        from trung_tam import goi_ma
        (goi / goi_ma.TEN_DAU_PYTHON).write_text(goi_ma.dau_python_thu_muc(goi) + '\n', encoding='utf-8')
    # Dòng "Mã nguồn:" cùng dạng git log -1 → thanh bên hiện được (core.paths.phien_ban_ma) khi máy cài từ gói không có git
    ma_nguon = _git('log', '-1', '--format=%h %cd', '--date=short').strip()
    (goi / 'PHIEN_BAN.txt').write_text(
        f'Mã nguồn: {ma_nguon}{" (+ sửa chưa commit)" if chua_commit else ""}\nDựng: {datetime.now():%d/%m/%Y %H:%M}\n'
        f'Python: {platform.python_version()}\nNuitka: {nuitka.stdout.split()[0]}\n'
        + (f'Cấu hình địa bàn kèm gói: {", ".join(db for db, _ in cau_hinh)}\n' if cau_hinh else '')
        + (f'{DAU_CHE_DO_MAY} (làm trên data\\ của máy này, không kho Drive)\n' if che_do_may else ''), encoding='utf-8')

    print('[7] Kiểm trên bản sao (thu_test/: mã biên dịch + tests/, docs/… theo git)')
    shutil.copytree(goi, thu, ignore=lambda d, ds: ['python'] if Path(d) == goi else [])
    for f in tat_ca:      # mã không phát (quản trị, kho_thu_*) không chép: test của nó tự bỏ qua (tests/conftest.py, ngoai_goi)
        # ba-nin-quet/ là app Bá Nin Quét riêng (Mac / iPhone / Windows), không thuộc gói hay bộ test của gói
        if f not in vao_goi and not f.startswith(('scripts/', 'ui/', 'ba-nin-quet/')) and not (thu / f).exists() and (ROOT / f).is_file():
            (thu / f).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT / f, thu / f)
    py, env = str(py), env_python_goi()
    nap = ('import importlib, sys; sys.path[:0] = ["scripts", "ui"]; ms = sys.argv[1:]; '
           'kq = [(m, hasattr(importlib.import_module(m), "__compiled__")) for m in ms]; '
           'chua = [m for m, c in kq if not c]; print(len(ms), "module, chua bien dich:", chua); sys.exit(1 if chua else 0)')
    r = subprocess.run([py, '-X', 'utf8', '-c', nap, *module], cwd=thu, env=env, capture_output=True, text=True)
    if r.returncode:
        raise LoiDongGoi(f'Python của gói không nạp được module:\n{r.stdout[-1500:]}{r.stderr[-1500:]}')
    print(f'   ✓ Python của gói nạp {r.stdout.strip()}')
    r = subprocess.run([py, '-X', 'utf8', 'scripts/0_kiem_tra.py', '--help'], cwd=thu, env=env, capture_output=True, text=True)
    if r.returncode:
        raise LoiDongGoi(f'0_kiem_tra.py --help lỗi:\n{r.stdout[-800:]}{r.stderr[-800:]}')
    if WINDOWS:             # hộp chọn thư mục (core.paths.chon_thu_muc) chạy tkinter bằng Python của gói: thiếu tcl\ thì nút không mở gì
        r = subprocess.run([py, '-X', 'utf8', '-c', 'import tkinter; t = tkinter.Tk(); t.withdraw(); t.destroy(); print("ok")'],
                           cwd=thu, env=env, capture_output=True, text=True)
        if r.returncode or r.stdout.strip() != 'ok':
            raise LoiDongGoi(f'Python của gói không mở được tkinter (hộp chọn thư mục):\n{r.stdout[-800:]}{r.stderr[-800:]}')
        print('   ✓ Python của gói mở được tkinter (hộp chọn thư mục)')
        r = subprocess.run([py, '-X', 'utf8', '-c', 'import onnxruntime as o; print(" ".join(o.get_available_providers()))'],
                           cwd=thu, env=env, capture_output=True, text=True)
        if r.returncode or 'DmlExecutionProvider' not in r.stdout:
            raise LoiDongGoi(f'onnxruntime của gói không có DirectML (đọc mã / tọa độ ô bằng GPU):\n{r.stdout[-800:]}{r.stderr[-800:]}')
        print('   ✓ onnxruntime của gói có DirectML (RapidOCR đọc bằng GPU)')
    # Bỏ test_nap_lai (nạp lại khi sửa file .py không áp dụng cho .pyd) và test_dong_goi (kiểm quy ước trên mã nguồn); bản chỉ Đổi tên:
    # chỉ test của trang đó (TEST_CHI_DOI_TEN)
    bo_test = list(TEST_CHI_DOI_TEN) if a.chi_doi_ten else ['tests', '--ignore=tests/test_nap_lai.py', '--ignore=tests/test_dong_goi.py']
    r = chay_test([sys.executable, '-X', 'utf8', '-m', 'pytest', *bo_test, '-q', '-p', 'no:cacheprovider'], thu)
    print('   ' + ('(test trang Đổi tên + RapidOCR) ' if a.chi_doi_ten else '') + (r.stdout.strip().splitlines() or ['?'])[-1])
    if r.returncode:
        (log_dir / 'pytest.log').write_text(r.stdout + r.stderr, encoding='utf-8')
        raise LoiDongGoi(f'tests/ hỏng trên cây đã biên dịch, xem {log_dir / "pytest.log"}')
    if a.chi_ra_soat:       # bộ test chạy như bản đầy đủ (mọi trang); dấu bản chỉ Rà soát OCR ghi sau rồi kiểm riêng
        for d in (goi, thu):
            with open(d / 'PHIEN_BAN.txt', 'a', encoding='utf-8') as f:
                f.write(f'{DAU_CHI_RA_SOAT} (đọc data\\ trên máy, không kho Drive)\n')
        kiem = 'import sys; sys.path[:0] = ["scripts"]; import config, kho; print(config.CHI_RA_SOAT, kho.che_do())'
        r = subprocess.run([py, '-X', 'utf8', '-c', kiem], cwd=thu, env={**env, 'KHO_BACKEND': 'drive'}, capture_output=True, text=True)
        if r.stdout.split() != ['True', 'local']:
            raise LoiDongGoi(f'Bản chỉ Rà soát OCR không nhận dấu trong PHIEN_BAN.txt:\n{r.stdout[-800:]}{r.stderr[-800:]}')
        print('   ✓ Bản chỉ Rà soát OCR: config.CHI_RA_SOAT bật, chế độ local kể cả khi máy đặt KHO_BACKEND=drive')

    if a.chi_doi_ten:       # như bản chỉ Rà soát OCR: test chạy trên bản đầy đủ rồi mới ghi dòng dấu và kiểm riêng
        for d in (goi, thu):
            with open(d / 'PHIEN_BAN.txt', 'a', encoding='utf-8') as f:
                f.write(f'{DAU_CHI_DOI_TEN} (làm trên thư mục của máy, không kho Drive)\n')
        kiem = 'import sys; sys.path[:0] = ["scripts"]; import config, kho; print(config.CHI_DOI_TEN, config.CHI_RA_SOAT, kho.che_do())'
        r = subprocess.run([py, '-X', 'utf8', '-c', kiem], cwd=thu, env={**env, 'KHO_BACKEND': 'drive'}, capture_output=True, text=True)
        if r.stdout.split() != ['True', 'False', 'local']:
            raise LoiDongGoi(f'Bản chỉ Đổi tên theo mã GCN không nhận dấu trong PHIEN_BAN.txt:\n{r.stdout[-800:]}{r.stderr[-800:]}')
        print('   ✓ Bản chỉ Đổi tên theo mã GCN: config.CHI_DOI_TEN bật, chế độ local kể cả khi máy đặt KHO_BACKEND=drive')

    if a.khong_ocr:         # cùng cách: test chạy trên bản đầy đủ (mọi trang, cả Bước 4) rồi mới ghi dòng dấu và kiểm riêng
        for d in (goi, thu):
            with open(d / 'PHIEN_BAN.txt', 'a', encoding='utf-8') as f:
                f.write(f'{DAU_KHONG_OCR} (không có trang Đổi tên theo mã GCN và Bước 4; Bước 5 vẫn có)\n')
        kiem = ('import sys; sys.path[:0] = ["scripts", "ui"]; import config; from core import commands; '
                'print(config.KHONG_OCR, config.CHI_RA_SOAT, config.CHI_DOI_TEN, *commands.buoc_cua("ocr"))')
        r = subprocess.run([py, '-X', 'utf8', '-c', kiem], cwd=thu, env=env, capture_output=True, text=True)
        if r.stdout.split() != ['True', 'False', 'False', '5']:
            raise LoiDongGoi(f'Bản không chạy OCR không nhận dấu trong PHIEN_BAN.txt:\n{r.stdout[-800:]}{r.stderr[-800:]}')
        print('   ✓ Bản không chạy OCR: config.KHONG_OCR bật, thanh bước luồng OCR chỉ còn Bước 5')

    if not mot_trang:       # chế độ kho mặc định của gói khi máy nhận không đặt KHO_BACKEND
        kiem = 'import sys; sys.path[:0] = ["scripts"]; import config, kho; print(config.GOI_CHE_DO_MAY, kho.che_do())'
        r = subprocess.run([py, '-X', 'utf8', '-c', kiem], cwd=thu, env={k: v for k, v in env.items() if k != 'KHO_BACKEND'},
                           capture_output=True, text=True)
        if r.stdout.split() != ([str(che_do_may), 'local' if che_do_may else 'drive']):
            raise LoiDongGoi(f'Gói không nhận đúng chế độ {a.che_do} (dòng {DAU_CHE_DO_MAY!r} trong PHIEN_BAN.txt):\n{r.stdout[-800:]}{r.stderr[-800:]}')
        print('   ✓ ' + ('Chế độ máy: config.GOI_CHE_DO_MAY bật, kho.che_do() local khi máy không đặt KHO_BACKEND' if che_do_may else
                         'Chế độ kho Drive: kho.che_do() drive khi máy không đặt KHO_BACKEND'))

    print('   ✓ ' + kiem_may_chu(py, thu, env, thu_muc / 'du_lieu_thu', a.chi_ra_soat, a.chi_doi_ten, a.khong_ocr,
                                    dia_ban=[db for db, _ in cau_hinh], che_do_may=che_do_may))

    print('[8] Nén ZIP')
    (ROOT / 'dist').mkdir(exist_ok=True)
    zp = ROOT / 'dist' / f'{ten_goc}{"" if WINDOWS else "_mac"}_{datetime.now():%Y%m%d}_{commit}.zip'
    with zipfile.ZipFile(zp, 'w', zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for f in sorted(goi.rglob('*')):
            if f.is_file():
                z.write(f, Path(ten_goc) / f.relative_to(goi))
    print(f'   ✓ {zp} ({zp.stat().st_size / 1e6:.0f} MB) — {(datetime.now() - t0).seconds // 60} phút')


if __name__ == '__main__':
    try:
        main()
    except LoiDongGoi as e:
        sys.exit(f'✗ {e}')
