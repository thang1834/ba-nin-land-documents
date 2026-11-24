"""
Dựng gói phát cho máy khác KHÔNG kèm mã nguồn: biên dịch scripts/ và ui/ bằng Nuitka thành .pyd (mã máy), kèm Python 3.13
và thư viện đúng phiên bản máy dựng, nén thành dist/BaNin_<ngày>_<commit>.zip (thư mục gốc BaNin/). Máy nhận chỉ cần
LibreOffice: giải nén vào C:\\, bấm C:\\BaNin\\chay_giao_dien.bat. Chi tiết: docs/dong-goi.md.

Máy dựng cần: Python 3.13 (chính bản sẽ kèm gói — .pyd chỉ chạy trên đúng 3.13), Visual Studio 2022 trở lên có bộ C++ x64
(Nuitka 4.3 chưa tự dò được VS 2026 nên chạy trong môi trường vcvars64.bat), Nuitka: pip install -r dong_goi/requirements.txt.

Các bước (thư mục dựng mặc định .dong_goi/ trong thư mục dự án, git bỏ qua; mọi bước đi qua tên ngắn 8.3 không dấu của nó — duong_ngan):
  1. Chép file theo git: scripts/, ui/ (của ui/web chỉ bản dựng ui/web/dist — giao diện Vue đã dựng sẵn, không kèm nguồn .vue / .ts),
     data/templates/, chay_giao_dien.bat — trừ QUAN_TRI (router Đóng gói: cần mã nguồn + Nuitka) và
     xuat_ban_do_ngam.bat. Từ 16/11/2026 gói có phần quản trị (Quản trị địa bàn, Bộ bản đồ) nhưng chỉ Gmail
     đăng nhập app là quản trị viên máy chủ trung tâm mới dùng được (ui/api/quyen_quan_tri.py). Kèm cấu hình địa bàn
     (--dia-ban: dia_ban.json + thon.json của từng địa bàn → cau_hinh_dia_ban/<tỉnh>/<xã>/; máy nhận tự chép vào data/ lúc khởi
     động — config.nap_cau_hinh_goi). Gói ghi
     PHIEN_BAN.txt → config.BAN_PHAT_HANH, kèm dòng DAU_CHE_DO_MAY (loại gói BaNin — trung_tam/goi_ma.py; chế độ kho Drive gỡ
     22/11/2026, mọi gói làm trên data\\ của máy nhận). Bản --chi-ra-soat: PHIEN_BAN.txt thêm dòng DAU_CHI_RA_SOAT → config.CHI_RA_SOAT: chỉ trang Rà soát OCR,
     luôn chế độ local; thư mục gốc BaNin_RaSoat/. Bản --chi-doi-ten (10/11/2026): như trên nhưng dòng DAU_CHI_DOI_TEN →
     config.CHI_DOI_TEN: chỉ trang Đổi tên theo mã GCN (không cần địa bàn); thư mục gốc BaNin_DoiTen/.
     Gói mặc định KHÔNG KÈM OCR (16/11/2026, người dùng: "giờ đóng gói thì đóng gói full trừ ocr thôi"): Python của gói không cài
     RapidOCR / onnxruntime (thu_vien_goi kem_ocr=False), PHIEN_BAN.txt thêm dòng DAU_KHONG_KEM_OCR → config.KHONG_OCR: Bước 4 và Đổi
     tên theo mã GCN chỉ làm ở máy chủ trung tâm (máy thợ). Thay cho bản --khong-ocr (11/11/2026, đã bỏ). Bản --chi-ra-soat /
     --chi-doi-ten vẫn kèm OCR như trước.
  2. (Bỏ từ 11/2026: biến trang Streamlit thành hàm — giao diện là máy chủ FastAPI, gói api/ dưới ui/ biên dịch như core/.)
  3. Nuitka --module: thư mục có __init__.py biên dịch cả gói; module cấp cao từng file; tên bắt đầu bằng số (Nuitka sinh
     mã C sai) biên dịch dưới tên _m_<tên>.
  4. Script có khối __main__ (chạy bằng đường dẫn: giao diện, Task Scheduler) → vỏ cùng tên gọi main() của
     bản biên dịch; mọi .py khác xóa.
  5. Python: chép bản đang chạy (bỏ site-packages), cài requirements.txt (trừ pytest) ghim đúng phiên bản pip freeze máy dựng.
  5b. (Windows, 24/11/2026) Nhị phân Rust: cargo build --release --locked các crate CRATE_RUST → bin/*.exe + bin/SHA256.txt; dòng
     "Nhị phân Rust …" trong PHIEN_BAN.txt. Công tắc BANIN_* vẫn tắt trên máy nhận. Không có cargo / crate dựng lỗi → cảnh báo, gói như cũ.
  Gốc gói có HUONG_DAN_SU_DUNG.md cho người nhận — chép từ dong_goi/huong_dan/<thư mục gốc>.md (mỗi bản một file, 11/11/2026).
  6. Kiểm: mọi .py còn lại là vỏ; Python của gói import được mọi module đã biên dịch; cả bộ tests/ chạy trên cây đã biên dịch;
     Python của gói chạy THẬT máy chủ giao diện (cổng phụ, dữ liệu rỗng): sức khỏe, trang HTML, danh sách trang đúng bản, không có
     tuyến Đóng gói, tuyến Quản trị địa bàn trả 401 khi không có phiên quản trị viên, địa bàn kèm cấu hình có trong danh sách địa bàn.
     (bản --chi-doi-ten: chỉ test trang Đổi tên + RapidOCR, TEST_CHI_DOI_TEN; gói mặc định: thêm kiểm không kèm RapidOCR /
     onnxruntime và thanh bước luồng OCR trên máy chỉ còn Bước 5).

Dùng:
  python -X utf8 dong_goi/dong_goi.py                    # gói đầy đủ trừ OCR; cây git phải sạch: gói ứng đúng một commit
  python -X utf8 dong_goi/dong_goi.py --chua-commit      # thử khi còn sửa chưa commit (PHIEN_BAN.txt ghi rõ)
  python -X utf8 dong_goi/dong_goi.py --chi-ra-soat      # bản chỉ trang Rà soát OCR, đọc data/ trên máy → BaNin_RaSoat_<ngày>_<commit>.zip
  python -X utf8 dong_goi/dong_goi.py --chi-doi-ten      # bản chỉ trang Đổi tên theo mã GCN → BaNin_DoiTen_<ngày>_<commit>.zip
  --thu-muc DIR          thư mục dựng (mặc định .dong_goi/ trong thư mục dự án; đường dẫn có dấu đi qua tên ngắn 8.3, ổ không có tên
                         ngắn thì phải không dấu; BaNin/ hay BaNin_RaSoat/, thu_test/, log/ trong đó dựng lại mỗi lần)
  --song-song N          số lần biên dịch chạy cùng lúc (mặc định 4)
  --dia-ban T/X[,T/X]    địa bàn kèm cấu hình vào gói (mặc định mọi địa bàn trong data/; "khong" = không kèm) — danh sách thôn, mã
                         xã, quy đổi tờ… đi theo gói (quản trị viên sửa được trên máy; cài gói có cấu hình khác thì gói thắng)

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
# 16/11/2026 (người dùng: "Đăng nhập tài khoản admin thì hiển thị phần admin"): phần quản trị VÀO gói, chặn theo đăng nhập ở API
# (ui/api/quyen_quan_tri.py); chỉ còn router Đóng gói không vào (cần mã nguồn + Nuitka — ui/api/trang.MODULE_CHI_MA_NGUON).
QUAN_TRI = {'ui/api/routers/quan_tri_dong_goi.py'}
# Cấu hình địa bàn kèm gói (12/11/2026, người dùng chốt "kèm sẵn trong gói"): bản đóng gói không sửa được danh sách thôn, mã xã, quy đổi
# tờ… nên gói mang dia_ban.json + thon.json của từng địa bàn ở <gói>/cau_hinh_dia_ban/<tỉnh>/<xã>/ (cùng tên với config.CAU_HINH_GOI_DIR);
# máy chủ giao diện của gói chép vào data/ lúc khởi động (config.nap_cau_hinh_goi; cùng bản gói thì giữ chỗ quản trị viên đã sửa trên máy).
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
# Bản không chạy OCR (--khong-ocr, 11/11/2026 → bỏ 16/11/2026, gói mặc định đã không kèm OCR): dòng DAU_KHONG_OCR còn ở gói cũ (loại
# BaNin_KhongOCR — trung_tam/goi_ma.loai_goi); máy cài gói đó lên gói mặc định khi quản trị phát gói mặc định cho cả loại đó
# (phat_hanh_goi.py --loai BaNin_KhongOCR).
DAU_KHONG_OCR = 'Bản: không chạy OCR'
# Gói mặc định không kèm OCR (16/11/2026): dòng DAU_KHONG_KEM_OCR (cùng chữ với config.DAU_KHONG_KEM_OCR; không phải dòng loại gói — gói
# vẫn loại BaNin). Thư viện chỉ để chạy OCR trên máy: không cài vào Python của gói (opencv vẫn cài — Nhập đơn cắt ảnh thẻ CCCD).
DAU_KHONG_KEM_OCR = 'OCR: không kèm trên máy'
THU_VIEN_OCR = ('rapidocr', 'onnxruntime')
THU_VIEN_GIU_KHI_BO_OCR = ('opencv-python-headless',)
# Dòng phân biệt với gói chế độ kho Drive cũ (gỡ 22/11/2026): máy chủ trung tâm và app xếp gói có dòng này vào loại BaNin, gói không có vào
# BaNin_Drive (trung_tam/goi_ma.loai_goi) — cùng chữ với goi_ma.DAU_CHE_DO_MAY, gói nào cũng ghi
DAU_CHE_DO_MAY = 'Chế độ: máy'
# Nhị phân Rust (24/11/2026, docs/dong-goi.md mục 7e): gói Windows mang bản dựng của rust/ (cargo build --release --locked) ở bin/ +
# bản kê sha256 bin/SHA256.txt (trung_tam/goi_ma.py TEN_KE_RUST — gói mã tách bin/ thành phần riêng). Máy nhận vẫn chạy bản Python: công
# tắc BANIN_LENH_RUST… không đặt; muốn bật thì trỏ BANIN_LENH_RUST_TEP vào bin\banin.exe. Không có cargo / dựng lỗi → gói như cũ + cảnh báo.
# banin-ocr cần onnxruntime.dll ngoài gói (gói mặc định không kèm OCR) — dựng được thì kèm.
# crate → nhị phân nó dựng ra: crate dựng lỗi thì không kèm nhị phân của nó (bản cũ còn trong release/ là của lần dựng khác)
CRATE_RUST = {'banin': ('banin',), 'tho': ('banin-tho', 'banin-tho-nen'), 'phu_phan_loai': ('banin-phu-phan-loai',), 'ocr': ('banin-ocr',)}
NHI_PHAN_RUST = tuple(t for ds in CRATE_RUST.values() for t in ds)
CONG_THU = 8597                    # cổng phụ chạy thử máy chủ giao diện của gói ở bước [7] (không đụng 8501 / 8502)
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
    bo = QUAN_TRI | (CHI_WINDOWS if mac else CHI_MAC)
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
    """File hướng dẫn sử dụng gửi kèm bản có thư mục gốc ten_goc (BaNin / BaNin_RaSoat / BaNin_DoiTen) — vào gốc gói thành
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


def thu_vien_goi(requirements, freeze, kem_ocr=True):
    """(dòng cài, dòng ghim) cho Python của gói Windows từ chữ requirements.txt và `pip freeze` máy dựng: bỏ chú thích, dòng trống,
    pytest; onnxruntime → onnxruntime-directml (11/11/2026): RapidOCR của máy nhận đọc bằng card màn hình bất kỳ có DirectX 12 (không
    có card thì bản này vẫn chạy CPU); ghim mọi gói `tên==bản` của máy dựng trừ onnxruntime* (máy dựng có thể là bản CPU / CUDA).
    kem_ocr=False (gói mặc định, 16/11/2026): bỏ THU_VIEN_OCR, thêm THU_VIEN_GIU_KHI_BO_OCR (trước đó cài theo rapidocr)."""
    can = [re.sub(r'^onnxruntime\b(?![-_])', 'onnxruntime-directml', d) for d in requirements.splitlines()
           if d.strip() and not d.lstrip().startswith('#') and not d.lower().startswith('pytest')]
    if not kem_ocr:
        can = [d for d in can if not re.match(rf'^({"|".join(THU_VIEN_OCR)})\b', d.lower())] + list(THU_VIEN_GIU_KHI_BO_OCR)
    ghim = [d for d in freeze.splitlines() if re.fullmatch(r'[A-Za-z0-9_.\-]+==\S+', d) and not d.lower().startswith('onnxruntime')]
    return can, ghim


def kem_python(dich, thu_muc, kem_ocr=True):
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
    can, ghim = thu_vien_goi((ROOT / 'requirements.txt').read_text(encoding='utf-8'), freeze, kem_ocr)
    (thu_muc / 'requirements.txt').write_text('\n'.join(can) + '\n', encoding='utf-8')
    (thu_muc / 'constraints.txt').write_text('\n'.join(ghim) + '\n', encoding='utf-8')
    py, env = str(dich / 'python.exe'), env_python_goi()
    subprocess.run([py, '-m', 'ensurepip'], env=env, check=True, capture_output=True)     # cảnh báo "Scripts not on PATH" vô ích
    subprocess.run([py, '-m', 'pip', 'install', '-q', '--no-warn-script-location', '-r', str(thu_muc / 'requirements.txt'),
                    '-c', str(thu_muc / 'constraints.txt')], env=env, check=True)
    shutil.rmtree(dich / 'Scripts', ignore_errors=True)      # pip.exe… trỏ đường dẫn tuyệt đối máy dựng: không dùng
    return dich / 'python.exe'


def dung_rust(thu_muc_dung):
    """cargo build --release --locked từng crate của CRATE_RUST trong rust/ (CARGO_TARGET_DIR của máy, không đặt thì
    <thư mục dựng>/rust-target) → (thư mục release, [cảnh báo], {nhị phân của crate dựng lỗi}); không có cargo → (None, [cảnh báo], {}).
    Crate dựng lỗi thì bỏ, crate khác vẫn dựng (banin-ocr cần onnxruntime lúc chạy, không cần lúc dựng)."""
    cargo = shutil.which('cargo')
    if not cargo:
        return None, ['không có cargo trên PATH (cài Rust: rustup.rs)'], set()
    target = Path(os.environ.get('CARGO_TARGET_DIR') or Path(thu_muc_dung) / 'rust-target')
    env = {**os.environ, 'CARGO_TARGET_DIR': str(target)}
    canh_bao, hong = [], set()
    for crate in CRATE_RUST:
        r = subprocess.run([cargo, 'build', '--release', '--locked', '-p', crate], cwd=ROOT / 'rust', env=env, capture_output=True,
                           text=True, encoding='utf-8', errors='replace', stdin=subprocess.DEVNULL)
        if r.returncode:
            cuoi = [d for d in r.stderr.strip().splitlines() if d.strip()][-1:] or ['?']
            canh_bao.append(f'crate {crate} dựng lỗi (mã {r.returncode}): {cuoi[0][:200]}')
            hong.update(CRATE_RUST[crate])
    return target / 'release', canh_bao, hong


def kem_rust(release, goi, bo=()):
    """Chép nhị phân NHI_PHAN_RUST có trong `release` (trừ `bo` — của crate vừa dựng lỗi) vào goi/bin/ + bản kê bin/SHA256.txt
    (goi_ma.ghi_ke_rust) → {tên: sha256}; không có nhị phân nào → {} (gói không có bin/)."""
    sys.path.insert(0, str(ROOT))
    from trung_tam import goi_ma
    co = [release / f'{t}.exe' for t in NHI_PHAN_RUST if t not in bo and release and (release / f'{t}.exe').is_file()]
    if not co:
        return {}
    d = goi / goi_ma.THU_MUC_RUST
    d.mkdir(parents=True, exist_ok=True)
    for f in co:
        shutil.copy2(f, d / f.name)
    ke = {f.name: goi_ma.sha256_tep(d / f.name) for f in co}
    (goi / goi_ma.TEN_KE_RUST).write_text(goi_ma.ghi_ke_rust(ke), encoding='utf-8', newline='\n')
    return ke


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


def kiem_trang(trang, chi_ra_soat=False, chi_doi_ten=False):
    """Danh sách mã trang máy chủ của gói trả ở /api/he-thong/khoi-dong đúng bản không → câu lỗi ('' = đúng). Gói mặc định: đủ trang
    người dùng (cả Đổi tên theo mã GCN và Chạy bước OCR — làm ở máy chủ trung tâm), thanh bên không liệt kê trang Quản trị (giao diện tự
    thêm cho quản trị viên)."""
    mong = ['doi_ten_gcn'] if chi_doi_ten else ['ra_soat_ocr'] if chi_ra_soat else None
    if mong is not None:
        return '' if trang == mong else f'bản một trang phải chỉ có {mong}, máy chủ trả {trang}'
    can = {'luong_excel', 'ra_soat_ocr', 'ban_do', 'huong_dan', 'luong_ocr', 'doi_ten_gcn'}
    if {'quan_tri', 'quan_tri_dia_ban'} & set(trang) or not can <= set(trang):
        return f'gói phải đủ trang người dùng và thanh bên không liệt kê trang Quản trị, máy chủ trả {trang}'
    return ''


def kiem_may_chu(py, cwd, env, du_lieu, chi_ra_soat=False, chi_doi_ten=False, cong=CONG_THU, cho=120, dia_ban=()):
    """Python CỦA GÓI chạy thật scripts/may_chu_giao_dien.py (cổng phụ, cây dữ liệu rỗng): --help và bộ test (chạy bằng
    Python máy dựng) không bắt được gói thiếu uvicorn / python-multipart hay bản dựng web. Kiểm: sức khỏe có dấu gtdd-giao-dien, GET /
    ra index.html của SPA, danh sách trang đúng bản, tuyến Quản trị địa bàn có nhưng trả 401 khi không có phiên quản trị
    viên (bản một trang thì không có — 404), không có tuyến Đóng gói, và các địa bàn kèm cấu hình (dia_ban) đã có trong danh sách địa bàn của cây dữ liệu rỗng (config.nap_cau_hinh_goi). → câu tóm tắt."""
    _xoa(du_lieu)
    (du_lieu / 'data').mkdir(parents=True)
    log = du_lieu / 'may_chu.log'
    with open(log, 'w', encoding='utf-8', errors='replace') as f:
        p = subprocess.Popen([str(py), '-X', 'utf8', 'scripts/may_chu_giao_dien.py', '--cong', str(cong), '--data-root', str(du_lieu)],
                             cwd=cwd, env={k: v for k, v in env.items() if k != 'KHO_BACKEND'}, stdin=subprocess.DEVNULL, stdout=f, stderr=subprocess.STDOUT)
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
        sai = kiem_trang(trang, chi_ra_soat, chi_doi_ten) or ('' if kd.get('ban_phat_hanh') else 'máy chủ gói không nhận PHIEN_BAN.txt')
        if sai:
            raise LoiDongGoi(f'Máy chủ giao diện của gói: {sai}')
        mong_qt = 404 if (chi_ra_soat or chi_doi_ten) else 401     # gói mặc định: có tuyến, không phiên quản trị viên → 401
        duong = '/api/quan-tri-dia-ban/tong-quan'
        ma = _lay(cong, duong)[0]
        if ma != mong_qt:
            raise LoiDongGoi(f'Máy chủ gói: tuyến Quản trị địa bàn ({duong} → {ma}, phải {mong_qt} khi không có phiên quản trị viên)')
        ma_dg = _lay(cong, '/api/quan-tri-dong-goi')[0]
        if ma_dg != 404:
            raise LoiDongGoi(f'Máy chủ gói còn tuyến Đóng gói (/api/quan-tri-dong-goi → {ma_dg}, phải 404)')
        if dia_ban:
            co = {d['ma'] for d in json.loads(_lay(cong, '/api/dia-ban/danh-sach')[1])['ds']}
            if not set(dia_ban) <= co:
                raise LoiDongGoi(f'Máy chủ gói không nạp cấu hình địa bàn kèm gói: cần {sorted(dia_ban)}, danh sách địa bàn chỉ có {sorted(co)}')
        return (f'máy chủ giao diện của gói chạy được (cổng {cong}): {len(trang)} trang ({", ".join(trang)}), tuyến quản trị chỉ mở cho '
                'quản trị viên, không có Đóng gói')
    finally:
        p.terminate()
        try:
            p.wait(15)
        except subprocess.TimeoutExpired:
            p.kill()


def main():
    p = argparse.ArgumentParser(description='Dựng gói phát cho máy khác: mã biên dịch bằng Nuitka (không kèm nguồn), kèm Python, '
                                            'nén ZIP vào dist/')
    p.add_argument('--thu-muc', default=str(ROOT / THU_MUC_DUNG),
                   help=f'thư mục dựng (mặc định {THU_MUC_DUNG}/ trong thư mục dự án; đường dẫn có dấu đi qua tên ngắn 8.3)')
    p.add_argument('--song-song', type=int, default=4, help='số lần biên dịch chạy cùng lúc (mặc định 4)')
    p.add_argument('--chua-commit', action='store_true', help='cho dựng khi cây git còn sửa chưa commit (PHIEN_BAN.txt ghi rõ)')
    p.add_argument('--chi-ra-soat', action='store_true', help='bản chỉ có trang Rà soát OCR, đọc data/ trên máy '
                                                              '→ dist/BaNin_RaSoat_<ngày>_<commit>.zip')
    p.add_argument('--chi-doi-ten', action='store_true', help='bản chỉ có trang Đổi tên theo mã GCN (làm trên thư mục của máy) '
                                                              '→ dist/BaNin_DoiTen_<ngày>_<commit>.zip')
    p.add_argument('--dia-ban', default='', metavar='TINH/XA[,…]',
                   help='địa bàn kèm cấu hình vào gói (dia_ban.json + thon.json trong data/<tỉnh>/<xã>/ — bản đóng gói không sửa được cấu hình '
                        f'địa bàn); cách nhau dấu phẩy; bỏ trống = mọi địa bàn trong data/; "{KHONG_KEM}" = không kèm (bản --chi-doi-ten không kèm)')
    a = p.parse_args()
    t0 = datetime.now()
    if a.chi_ra_soat and a.chi_doi_ten:
        raise LoiDongGoi('Chọn một trong hai: --chi-ra-soat hoặc --chi-doi-ten')
    mot_trang = a.chi_ra_soat or a.chi_doi_ten          # bản một trang: dấu riêng trong PHIEN_BAN.txt
    kem_ocr = mot_trang                                 # gói mặc định không kèm OCR (16/11/2026); bản một trang giữ như trước

    print('[1] Kiểm máy dựng')
    if not WINDOWS and not a.chi_ra_soat:
        raise LoiDongGoi('Trên macOS chỉ dựng bản --chi-ra-soat (bản đầy đủ cần MicroStation, Tesseract… của Windows)')
    if sys.version_info[:2] != (3, 13):
        raise LoiDongGoi(f'Cần Python 3.13 (đang {platform.python_version()})')
    thu_muc = duong_ngan(a.thu_muc)
    if not str(thu_muc).isascii():
        raise LoiDongGoi(f'Thư mục dựng phải không dấu: {thu_muc} — ổ đĩa không có tên ngắn 8.3 cho phần có dấu, truyền --thu-muc là '
                         'đường dẫn không dấu')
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

    ten_goc = TEN_GOC_RA_SOAT if a.chi_ra_soat else TEN_GOC_DOI_TEN if a.chi_doi_ten else TEN_GOC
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
    shutil.copy2(huong_dan_goi(ten_goc), goi / TEN_HUONG_DAN)
    print(f'   ✓ {len(vao_goi)} file + {TEN_HUONG_DAN}')

    sai = kiem_dist(ROOT / WEB)
    if sai:
        raise LoiDongGoi(f'{sai[0].upper() + sai[1:]}: dựng lại (cd ui/web ; npm ci ; npm run build); nhánh tích hợp thì phiên điều phối '
                         'dựng rồi commit: git add -f ui/web/dist')
    shutil.copytree(ROOT / WEB_DIST, goi / WEB_DIST)
    print(f'   ✓ bản dựng giao diện khớp nguồn: {sum(1 for f in (goi / WEB_DIST).rglob("*") if f.is_file())} file trong {WEB_DIST}')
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
    py = kem_python(goi / 'python', thu_muc, kem_ocr) if WINDOWS else kem_thu_vien_mac(goi, thu_muc)
    if WINDOWS:     # dấu thư viện (trung_tam/goi_ma.py): app cập nhật thư mục lần đầu khỏi tải lại python/ khi thư viện không đổi
        sys.path.insert(0, str(ROOT))
        from trung_tam import goi_ma
        (goi / goi_ma.TEN_DAU_PYTHON).write_text(goi_ma.dau_python_thu_muc(goi) + '\n', encoding='utf-8')
    ke_rust = {}
    if WINDOWS:     # nhị phân Rust (mục 7e): thiếu cargo / dựng lỗi thì gói như cũ
        print('[6b] Nhị phân Rust (cargo build --release --locked)')
        release, canh_bao, hong = dung_rust(thu_muc)
        ke_rust = kem_rust(release, goi, hong)
        for c in canh_bao:
            print(f'   ⚠ {c}')
        print(f'   ✓ {len(ke_rust)} nhị phân vào bin\\: {", ".join(sorted(ke_rust))} (máy nhận vẫn chạy bản Python tới khi bật công tắc)'
              if ke_rust else '   ⚠ Gói KHÔNG kèm nhị phân Rust — máy nhận chỉ chạy bản Python')
    # Dòng "Mã nguồn:" cùng dạng git log -1 → thanh bên hiện được (core.paths.phien_ban_ma) khi máy cài từ gói không có git
    ma_nguon = _git('log', '-1', '--format=%h %cd', '--date=short').strip()
    (goi / 'PHIEN_BAN.txt').write_text(
        f'Mã nguồn: {ma_nguon}{" (+ sửa chưa commit)" if chua_commit else ""}\nDựng: {datetime.now():%d/%m/%Y %H:%M}\n'
        f'Python: {platform.python_version()}\nNuitka: {nuitka.stdout.split()[0]}\n'
        + (f'Cấu hình địa bàn kèm gói: {", ".join(db for db, _ in cau_hinh)}\n' if cau_hinh else '')
        + (f'Nhị phân Rust (bin\\, công tắc tắt sẵn): {", ".join(sorted(ke_rust))}\n' if ke_rust else '')
        + ('' if mot_trang else f'{DAU_CHE_DO_MAY} (làm trên data\\ của máy này)\n'), encoding='utf-8')

    print('[7] Kiểm trên bản sao (thu_test/: mã biên dịch + tests/, docs/… theo git)')
    shutil.copytree(goi, thu, ignore=lambda d, ds: ['python'] if Path(d) == goi else [])
    for f in tat_ca:      # mã không phát (quản trị) không chép: test của nó tự bỏ qua (tests/conftest.py, ngoai_goi)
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
        if 'banin.exe' in ke_rust:      # nhị phân Rust của gói chạy được trên máy dựng (cùng Windows x64)
            r = subprocess.run([str(thu / 'bin' / 'banin.exe'), '--help'], capture_output=True, text=True, encoding='utf-8', errors='replace')
            if r.returncode or 'usage: banin' not in r.stdout:
                raise LoiDongGoi(f'bin\\banin.exe của gói không chạy:\n{r.stdout[-800:]}{r.stderr[-800:]}')
            print('   ✓ bin\\banin.exe của gói chạy được')
        if kem_ocr:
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
    if not kem_ocr:         # gói mặc định: bộ test chạy như bản có OCR (cả Bước 4 — bằng Python máy dựng); dòng dấu ghi sau rồi kiểm riêng
        for d in (goi, thu):
            with open(d / 'PHIEN_BAN.txt', 'a', encoding='utf-8') as f:
                f.write(f'{DAU_KHONG_KEM_OCR} (Bước 4, Đổi tên theo mã GCN làm ở máy chủ trung tâm)\n')
        kiem = ('import importlib.util as u, sys; sys.path[:0] = ["scripts", "ui"]; import config; from core import commands; '
                'print(*(u.find_spec(m) is None for m in ("rapidocr", "onnxruntime")), u.find_spec("cv2") is not None, '
                'config.KHONG_OCR, *commands.buoc_cua("ocr"))')
        r = subprocess.run([py, '-X', 'utf8', '-c', kiem], cwd=thu, env=env, capture_output=True, text=True)
        if r.stdout.split() != ['True', 'True', 'True', 'True', '5']:
            raise LoiDongGoi(f'Gói mặc định phải không có RapidOCR / onnxruntime, có opencv, nhận dòng {DAU_KHONG_KEM_OCR!r} (luồng OCR '
                             f'trên máy chỉ Bước 5):\n{r.stdout[-800:]}{r.stderr[-800:]}')
        print('   ✓ Không kèm OCR: không có RapidOCR / onnxruntime, có opencv (cắt ảnh thẻ CCCD), luồng OCR trên máy chỉ Bước 5')
    if a.chi_ra_soat:       # bộ test chạy như bản đầy đủ (mọi trang); dấu bản chỉ Rà soát OCR ghi sau rồi kiểm riêng
        for d in (goi, thu):
            with open(d / 'PHIEN_BAN.txt', 'a', encoding='utf-8') as f:
                f.write(f'{DAU_CHI_RA_SOAT} (đọc data\\ trên máy)\n')
        kiem = 'import sys; sys.path[:0] = ["scripts"]; import config; print(config.CHI_RA_SOAT)'
        r = subprocess.run([py, '-X', 'utf8', '-c', kiem], cwd=thu, env=env, capture_output=True, text=True)
        if r.stdout.split() != ['True']:
            raise LoiDongGoi(f'Bản chỉ Rà soát OCR không nhận dấu trong PHIEN_BAN.txt:\n{r.stdout[-800:]}{r.stderr[-800:]}')
        print('   ✓ Bản chỉ Rà soát OCR: config.CHI_RA_SOAT bật')

    if a.chi_doi_ten:       # như bản chỉ Rà soát OCR: test chạy trên bản đầy đủ rồi mới ghi dòng dấu và kiểm riêng
        for d in (goi, thu):
            with open(d / 'PHIEN_BAN.txt', 'a', encoding='utf-8') as f:
                f.write(f'{DAU_CHI_DOI_TEN} (làm trên thư mục của máy)\n')
        kiem = 'import sys; sys.path[:0] = ["scripts"]; import config; print(config.CHI_DOI_TEN, config.CHI_RA_SOAT)'
        r = subprocess.run([py, '-X', 'utf8', '-c', kiem], cwd=thu, env=env, capture_output=True, text=True)
        if r.stdout.split() != ['True', 'False']:
            raise LoiDongGoi(f'Bản chỉ Đổi tên theo mã GCN không nhận dấu trong PHIEN_BAN.txt:\n{r.stdout[-800:]}{r.stderr[-800:]}')
        print('   ✓ Bản chỉ Đổi tên theo mã GCN: config.CHI_DOI_TEN bật')

    print('   ✓ ' + kiem_may_chu(py, thu, env, thu_muc / 'du_lieu_thu', a.chi_ra_soat, a.chi_doi_ten,
                                    dia_ban=[db for db, _ in cau_hinh]))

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
