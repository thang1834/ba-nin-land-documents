"""
Chọn chạy một bước bằng script Python hay lệnh Rust (`banin <lệnh>`, mã ở rust/crates/banin) — docs/ke-hoach-rust.md GĐ3.

Biến môi trường, đọc ở mỗi lần chạy:
  BANIN_LENH_RUST      các lệnh bật, cách nhau dấu phẩy hoặc khoảng trắng ("buoc-0, buoc-1"); không đặt = Python hết (mặc định)
  BANIN_LENH_RUST_TEP  đường dẫn nhị phân `banin`; không có file thì chạy Python và ghi một dòng cảnh báo
  BANIN_LENH_NHUONG    (tùy chọn) file nhận thêm một dòng "<lệnh>\t<lý do>" mỗi lần lệnh Rust nhường bản Python

`thong-bao` (Bước 5 --thong-bao, scripts/thong_bao_kq.xuat) không phải script riêng: xuat() hỏi second_part('thong-bao'), gọi
`banin thong-bao` rồi tự làm bằng Python khi lệnh thoát mã CODE_YIELD (bản Rust chưa chắc làm trùng, chưa in / ghi gì) hay lỗi.
`day-len` (python -m trung_tam.day_len, máy quản trị đẩy dữ liệu lên máy chủ trung tâm) cũng vậy: day_len.main() hỏi second_part('day-len'),
chạy `banin day-len <tham số>`, mã CODE_YIELD thì chạy tiếp bản Python cả lượt. Ba script triển khai ở máy quản trị
(trung_tam/trien_khai/dua_len.py, phat_hanh_app.py, phat_hanh_android.py) cũng vậy qua run_command() (lệnh dua-len, phat-hanh-app,
phat-hanh-android). `phat-hanh-goi` (trung_tam/trien_khai/phat_hanh_goi.py) cùng cách. `kho-drive` (python -m trung_tam.kho_drive dong-bo /
muc-luc, máy chủ) cũng vậy, nhưng nhị phân là `banin-may-chu` cạnh `banin` (kho_drive.chay_rust).

Lệnh Rust cùng tham số, cùng nhật ký từng dòng và mã thoát với script, nên nơi gọi không phải biết đang chạy bản nào.
Lệnh trong YIELD có thể gặp đầu vào bản Rust chưa chắc làm trùng: khi đó nó thoát mã CODE_YIELD mà không để lại gì (Bước 1, 2 nhường
trước khi in / ghi; Bước 5, báo cáo ngày hoàn tác file đã ghi và gom chữ in ra tới cuối lượt; xuat-ban-do đã đọc .dgn qua MicroStation
thì để lại raw/ vừa đọc — đúng file bản Python ghi — và nhật ký giai đoạn 1 đã in), và lớp bọc (chạy file này:
`python lenh_rust.py <nhị phân> <lệnh> <script> <tham số…>`) chạy script Python với cùng tham số. Dừng lớp bọc (hết giờ) không dừng
tiến trình con đang chạy.
"""

import logging
import os
import subprocess
import sys
from pathlib import Path

ENV_NAME, ENV_FILE = 'BANIN_LENH_RUST', 'BANIN_LENH_RUST_TEP'
# script đã có bản Rust → lệnh con (rust/crates/banin/src/main.rs BANG); thong_bao_kq.py không chạy như script: xuat() gọi second_part()
COMMAND = {'0_kiem_tra.py': 'buoc-0', '1_process_land_data.py': 'buoc-1', '2_gcn_tracker.py': 'buoc-2', 'tinh_trang.py': 'tinh-trang',
        '5_export_ocr_report.py': 'buoc-5', 'bao_cao_ngay.py': 'bao-cao-ngay', 'thong_bao_kq.py': 'thong-bao',
        'xuat_ban_do.py': 'xuat-ban-do'}
# lệnh có thể nhường bản Python (chạy qua lớp bọc); xuat-ban-do nhường khi DXF hay tờ dạng lạ
YIELD = {'buoc-1', 'buoc-2', 'buoc-5', 'bao-cao-ngay', 'xuat-ban-do'}
# trung_tam/day_len.py (python -m trung_tam.day_len, máy quản trị): main() gọi second_part('day-len') trong tiến trình, mã 75 → bản Python
COMMAND['day_len.py'] = 'day-len'
YIELD.add('day-len')
# trung_tam/trien_khai/{dua_len,phat_hanh_app,phat_hanh_android}.py (máy quản trị đưa bản lên / phát hành app): main() gọi run_command()
COMMAND.update({'dua_len.py': 'dua-len', 'phat_hanh_app.py': 'phat-hanh-app', 'phat_hanh_android.py': 'phat-hanh-android'})
YIELD.update({'dua-len', 'phat-hanh-app', 'phat-hanh-android'})
# trung_tam/trien_khai/dang_nhap_drive.py (máy quản trị cấp token Drive cho máy chủ): main() gọi run_command() như dua_len.py
COMMAND['dang_nhap_drive.py'] = 'dang-nhap-drive'
YIELD.add('dang-nhap-drive')
# Công cụ một lần chạy tay (scripts/doi_ten_bang_ra_soat.py): main() gọi run_command() như dua_len.py; nhường khi data/ không đọc được
COMMAND['doi_ten_bang_ra_soat.py'] = 'doi-ten-bang-ra-soat'
YIELD.add('doi-ten-bang-ra-soat')
# scripts/don_anh_trang.py, scripts/don_cu.py (dọn ảnh trang / bản cũ, chạy tay): cùng cách; don-anh-trang nhường khi thiếu pdfium, don-cu
# nhường lịch Task Scheduler và --tu-dong có ntfy
COMMAND.update({'don_anh_trang.py': 'don-anh-trang', 'don_cu.py': 'don-cu'})
YIELD.update({'don-anh-trang', 'don-cu'})
# scripts/xuat_dia_ban_app.py (xuất cấu hình địa bàn đóng vào APK): main() gọi run_command(); bản Rust không nhường
COMMAND['xuat_dia_ban_app.py'] = 'xuat-dia-ban-app'
# scripts/kho_dang_nhap.py (máy quản trị đăng nhập tài khoản kho): main() gọi run_command(); nhường khi không phải Windows, file client /
# token dạng lạ, --trang-thai lỗi ngoài StoreError, --thu-hoi mất mạng
COMMAND['kho_dang_nhap.py'] = 'kho-dang-nhap'
YIELD.add('kho-dang-nhap')
# trung_tam/trien_khai/phat_hanh_goi.py (máy quản trị phát gói mã): main() gọi second_part('phat-hanh-goi'), mã 75 → bản Python
COMMAND['phat_hanh_goi.py'] = 'phat-hanh-goi'
YIELD.add('phat-hanh-goi')
# kho-drive (trung_tam/kho_drive.py dong-bo / muc-luc, timer của máy chủ) không nằm trong COMMAND: không phải lệnh `banin` — kho_drive.chay_rust()
# hỏi second_part('kho-drive') rồi chạy banin-may-chu cạnh nhị phân đó (`banin-may-chu kho-drive …`), mã 75 → bản Python
# Bước 4: bản Rust làm --chi-tao-ra-soat và OCR theo đơn vị hồ sơ GCN (Windows); chế độ / trạng thái khác nhường mã 75
# (rust/crates/banin/src/buoc_4/)
COMMAND['4_ocr_processor.py'] = 'buoc-4'
YIELD.add('buoc-4')
# Đổi tên theo mã GCN ở máy thợ (python -m trung_tam.tho_doi_ten doc / doi): main() gọi run_command('doi-ten-gcn'), mã 75 → bản Python;
# bản Rust làm `doc` không --llm và `doi` (rust/crates/banin/src/doi_ten_gcn/)
COMMAND['tho_doi_ten.py'] = 'doi-ten-gcn'
YIELD.add('doi-ten-gcn')
CODE_YIELD = 75                          # rust/crates/banin/src/nhuong.rs
CODE_YIELD_NEXT = 76                     # nhuong.rs: lệnh đã ghi một phần rồi nhường — nơi gọi làm nốt (chỉ trung_tam/tho_doi_ten.py)


def second_part(name):
    """Đường dẫn nhị phân `banin` khi lệnh `name` đang bật và có file; không thì None (bật mà thiếu file: một dòng cảnh báo). lenh() dùng,
    và phần gọi bản Rust trong cùng tiến trình Python (thong_bao_kq.xuat: None hay lệnh nhường → tự chạy bản Python)."""
    if name not in os.environ.get(ENV_NAME, '').replace(',', ' ').split():
        return None
    binary = os.environ.get(ENV_FILE, '')
    if os.path.isfile(binary):
        return binary
    logging.getLogger('lenh_rust').warning('%s bật %s nhưng %s không trỏ tới file nào — chạy bản Python', ENV_NAME, name, ENV_FILE)
    return None


def _no_window():
    """Chạy bằng pythonw.exe (lịch Task Scheduler — don_cu.py --tu-dong): nhị phân console không bật cửa sổ đen (CREATE_NO_WINDOW)."""
    if os.name == 'nt' and Path(sys.executable).name.lower() == 'pythonw.exe':
        return {'creationflags': subprocess.CREATE_NO_WINDOW}
    return {}


def run_command(name, argv, root=None):
    """Lệnh `name` bật và có nhị phân: chạy `banin <name> <argv>` (vào ra chuẩn chung với tiến trình gọi) → mã thoát; None khi tắt, nhị phân
    không chạy được (một dòng cảnh báo) hay lệnh Rust nhường (CODE_YIELD) — nơi gọi chạy bản Python. root: gốc dự án của script gọi, đưa
    cho bản Rust qua BANIN_GOC (không thì nó tìm từ thư mục đang chạy — chạy script của kho khác bằng đường dẫn tuyệt đối sẽ lệch kho);
    BANIN_PYTHON (Python này) để bản Rust tìm đúng site-packages (pdfium, onnxruntime, mô hình rapidocr của gói đang cài). Mã
    CODE_YIELD_NEXT trả nguyên cho nơi gọi (chỉ nơi biết làm nốt mới gặp)."""
    binary = second_part(name)
    if not binary:
        return None
    try:
        code = subprocess.run([binary, name, *argv], env={**os.environ, 'BANIN_PYTHON': sys.executable, **({'BANIN_GOC': str(root)} if root else {})},
                            **_no_window()).returncode
    except OSError as e:
        logging.getLogger('lenh_rust').warning('không chạy được %s (%s) — chạy bản Python', binary, type(e).__name__)
        return None
    return None if code == CODE_YIELD else code


def command(script, args, python=None):
    """Dòng lệnh chạy `script` (đường dẫn file .py) với `args`: bản Rust khi lệnh của nó đang bật và có nhị phân, không thì Python."""
    name = COMMAND.get(Path(script).name)
    python = python or sys.executable
    binary = second_part(name) if name else None
    if binary:
        if name in YIELD:
            return [python, '-X', 'utf8', str(Path(__file__).resolve()), binary, name, str(script), *args]
        return [binary, name, *args]
    return [python, '-X', 'utf8', str(script), *args]


def run_unwrap(argv):
    """Lớp bọc: chạy `<nhị phân> <lệnh> <tham số>`; nhị phân trả CODE_YIELD thì chạy `<script> <tham số>` bằng Python này → mã thoát.
    BANIN_PYTHON (Python này) cho lệnh Rust gọi tiếp script Python khi bước con nhường (Bước 1 --roi-buoc-2 → Bước 2)."""
    binary, name, script, *args = argv
    code = subprocess.run([binary, name, *args], env={**os.environ, 'BANIN_PYTHON': sys.executable}).returncode
    if code == CODE_YIELD:
        code = subprocess.run([sys.executable, '-X', 'utf8', script, *args]).returncode
    return code


def main():
    return run_unwrap(sys.argv[1:])


if __name__ == '__main__':
    sys.exit(main())
