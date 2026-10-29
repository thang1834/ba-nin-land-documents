"""
Đọc Excel đầu vào cho đúng giá trị: openpyxl là bộ đọc chính, LibreOffice là bước tiền xử lý
khi openpyxl không đọc được giá trị thật.

Hai trường hợp cần LibreOffice:
- File không phải .xlsx/.xlsm (.xls, .ods, .csv...): chuyển sang .xlsx rồi đọc.
- File .xlsx có công thức nhưng không lưu giá trị tính (một số phần mềm xuất file như vậy):
  openpyxl data_only trả None → tính lại bằng LibreOffice rồi đọc bản đã tính.

File nguồn không bao giờ bị sửa; bản chuyển đổi nằm ở thư mục tạm riêng của mỗi lần đọc.

Mọi lệnh LibreOffice (kể cả tính lại báo cáo Bước 5, ocr/excel_report.py) đi qua lenh_soffice(): chạy với hồ sơ người dùng
riêng (data/_he_thong/libreoffice/) nên không bị "nuốt" bởi cửa sổ LibreOffice đang mở — soffice headless dùng chung hồ sơ với
một LibreOffice đang chạy sẽ chuyển việc cho tiến trình đó và chờ mãi (26/10/2026: Bước 1 đứng ở "Đọc file nguồn" không in gì).
Từng pha chậm (kiểm công thức, chuyển file) đều in một dòng trước khi làm để log trên giao diện cho thấy đang ở đâu.
"""

import locale
import subprocess
import tempfile
import time
from pathlib import Path

import openpyxl

import config

OPENPYXL_SUFFIXES = {'.xlsx', '.xlsm'}
LO_TIMEOUT = 300                                # giây chờ tối đa một lệnh LibreOffice headless


def _uncached_formulas(path):
    """Số ô có công thức mà bản data_only không có giá trị. Quét kiểu read-only (đọc luồng XML, không dựng từng ô) để file
    định dạng tới đáy sheet (max_row cả triệu dòng) không mất nhiều phút và nhiều GB như nạp thường."""
    co_cong_thuc = {}                           # sheet → {(dòng, cột)} của ô công thức
    wb_f = openpyxl.load_workbook(path, read_only=True, data_only=False)
    try:
        for ws in wb_f.worksheets:
            ws.reset_dimensions()               # bỏ <dimension> khai báo (có thể là cả triệu dòng trống) → chỉ duyệt dòng thật có trong XML
            toa_do = {(c.row, c.column) for row in ws.iter_rows() for c in row if getattr(c, 'data_type', None) == 'f'}
            if toa_do:
                co_cong_thuc[ws.title] = toa_do
    finally:
        wb_f.close()
    if not co_cong_thuc:
        return 0
    n = 0
    wb_v = openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        for ws in wb_v.worksheets:
            toa_do = co_cong_thuc.get(ws.title)
            if not toa_do:
                continue
            ws.reset_dimensions()               # ô đệm trống (EMPTY_CELL) không có row/column → getattr
            n += sum(1 for row in ws.iter_rows() for c in row
                     if c.value is None and (getattr(c, 'row', None), getattr(c, 'column', None)) in toa_do)
    finally:
        wb_v.close()
    return n


def thu_muc_ho_so_lo():
    """Hồ sơ người dùng riêng cho LibreOffice headless (data/_he_thong/libreoffice/), tạo lần đầu mất vài giây."""
    d = Path(config.HE_THONG_DIR) / 'libreoffice'
    d.mkdir(parents=True, exist_ok=True)
    return d


def lenh_soffice(*tham_so):
    """Lệnh LibreOffice headless với hồ sơ riêng: [soffice, --headless, --norestore, -env:UserInstallation=file:///…, *tham_so].
    Ném RuntimeError khi máy chưa cài LibreOffice."""
    soffice = config.find_libreoffice()
    if not soffice:
        raise RuntimeError('Không tìm thấy LibreOffice (cần để chuyển .xls/.ods hoặc tính lại công thức)')
    return [str(soffice), '--headless', '--norestore', f'-env:UserInstallation={thu_muc_ho_so_lo().resolve().as_uri()}', *tham_so]


def chay_soffice(cmd, viec, timeout=LO_TIMEOUT):
    """subprocess.run cho lệnh LibreOffice: hết giờ → RuntimeError nói rõ việc và cách xử lý (tiến trình con bị giết).
    soffice in theo bảng mã ANSI của Windows (locale.getencoding(), không theo chế độ -X utf8 của script): đọc bằng bảng mã đó,
    errors='replace' — trước 29/10/2026 đường dẫn có dấu làm luồng đọc stdout chết, log có traceback '_readerthread' (rà soát T4-208)."""
    try:
        return subprocess.run(cmd, capture_output=True, text=True, encoding=locale.getencoding(), errors='replace', timeout=timeout)
    except subprocess.TimeoutExpired:
        raise RuntimeError(f'LibreOffice không trả lời sau {timeout} s khi {viec}. Kết thúc tiến trình soffice.exe / soffice.bin còn treo '
                           '(Task Manager), đóng cửa sổ LibreOffice rồi chạy lại; nếu vẫn vậy, mở file bằng Excel và Lưu dưới dạng .xlsx') from None


def convert_with_libreoffice(path, out_dir, timeout=LO_TIMEOUT):
    """Chuyển/tính lại file bằng LibreOffice headless → .xlsx trong out_dir. Trả về đường dẫn mới."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    cmd = lenh_soffice('--convert-to', 'xlsx', '--outdir', str(out_dir), str(path))
    print(f'   · LibreOffice đang chuyển {Path(path).name} (chờ tối đa {timeout} s)…', flush=True)
    t0 = time.time()
    proc = chay_soffice(cmd, f'chuyển {Path(path).name}', timeout=timeout)
    out = out_dir / (Path(path).stem + '.xlsx')
    if proc.returncode != 0 or not out.exists():
        chi_tiet = (proc.stderr or '').strip() or (proc.stdout or '').strip() or f'mã thoát {proc.returncode}, không ra file'
        raise RuntimeError(f'LibreOffice không chuyển được {Path(path).name} — mở file bằng Excel, Lưu dưới dạng .xlsx rồi chạy lại. '
                           f'Chi tiết: {chi_tiet}')
    print(f'   · LibreOffice chuyển xong sau {time.time() - t0:.0f} s', flush=True)
    return out


def load_values(path, log=None):
    """
    Trả về openpyxl Workbook (data_only=True) với giá trị đúng. `log` (dict, tùy chọn) nhận
    'doc_bang' = 'openpyxl' | 'libreoffice→openpyxl' và lý do.
    """
    path = Path(path)
    if not path.exists():
        raise SystemExit(f'✗ Không thấy file: {path}')
    print(f'   · {path.name} ({path.stat().st_size / 1e6:.1f} MB): đang đọc…', flush=True)
    reason = None
    if path.suffix.lower() not in OPENPYXL_SUFFIXES:
        reason = f'định dạng {path.suffix} — chuyển sang .xlsx bằng LibreOffice'
    else:
        n = _uncached_formulas(path)
        if n:
            reason = f'{n} ô công thức chưa có giá trị lưu — tính lại bằng LibreOffice'
    if reason:
        print(f'   ⚠ {path.name}: {reason}', flush=True)
        tmp = tempfile.mkdtemp(prefix='gtdd_xlsx_')
        converted = convert_with_libreoffice(path, tmp)
        if log is not None:
            log['doc_bang'] = 'libreoffice→openpyxl'
            log['ly_do'] = reason
        return openpyxl.load_workbook(converted, data_only=True)
    if log is not None:
        log['doc_bang'] = 'openpyxl'
    return openpyxl.load_workbook(path, data_only=True)
