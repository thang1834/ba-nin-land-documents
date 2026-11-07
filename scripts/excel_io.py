"""
Đọc Excel đầu vào cho đúng giá trị: openpyxl là bộ đọc chính, LibreOffice là bước tiền xử lý
khi openpyxl không đọc được giá trị thật.

Hai trường hợp cần LibreOffice:
- File không phải .xlsx/.xlsm (.xls, .ods, .csv...): chuyển sang .xlsx rồi đọc.
- File .xlsx có công thức nhưng không lưu giá trị tính (một số phần mềm xuất file như vậy):
  openpyxl data_only trả None → tính lại bằng LibreOffice rồi đọc bản đã tính.

File nguồn không bao giờ bị sửa; bản chuyển đổi nằm ở thư mục tạm riêng của mỗi lần đọc, xóa ngay sau khi nạp (bản chuyển đổi của
Excel TDP có tên chủ, CCCD, địa chỉ — trước 29/10/2026 nằm lại %TEMP%\\gtdd_xlsx_* mãi, rà soát T4-111).

Mọi lệnh LibreOffice (kể cả tính lại báo cáo Bước 5, ocr/excel_report.py) đi qua lenh_soffice(): chạy với hồ sơ người dùng
riêng của tiến trình (data/_he_thong/libreoffice/p<pid>/) nên không bị "nuốt" bởi cửa sổ LibreOffice đang mở — soffice headless
dùng chung hồ sơ với một LibreOffice đang chạy sẽ chuyển việc cho tiến trình đó và chờ mãi (26/10/2026: Bước 1 đứng ở "Đọc file
nguồn" không in gì) — và hai bước chạy cùng lúc không giẫm hồ sơ của nhau (rà soát T4-110 / T11-101).
Từng pha chậm (kiểm công thức, chuyển file) đều in một dòng trước khi làm để log trên giao diện cho thấy đang ở đâu.
"""

import atexit
import locale
import os
import re
import shutil
import subprocess
import tempfile
import time
import unicodedata
from pathlib import Path

import openpyxl

import config

OPENPYXL_SUFFIXES = {'.xlsx', '.xlsm'}
LO_TIMEOUT = 300                                # giây chờ tối đa một lệnh LibreOffice headless
HO_SO_DAI = 140                                 # đường dẫn hồ sơ LibreOffice dài hơn từng này ký tự thì soffice có thể tự dừng 0xC0000409
                                                # (đo 29/10/2026, LibreOffice trên máy phát triển: ≤ 147 chạy; 150–160 lần nào cũng dừng;
                                                # ≥ 164 lần đầu của hồ sơ mới dừng, lần sau chạy)


def pham_vi_du_lieu(ws):
    """(dòng cuối, cột cuối) có giá trị thật trên sheet. ws.max_row / max_column tính cả ô chỉ có định dạng (sheet kẻ khung tới đáy
    có thể là cả triệu dòng) và ws.cell(r, c) tạo ô mới cho ô chưa có, nên vòng lặp tới max_row trên sheet như vậy vừa chậm vừa tốn RAM
    (Bước 1 "đứng" ở Đọc file nguồn, 26/10/2026). Đọc thẳng bảng ô đã nạp, không tạo ô. (Chuyển từ 1_process_land_data sang đây
    07/11/2026 để da_lam.py dùng chung.)"""
    cells = getattr(ws, '_cells', None)
    if cells is None:                                   # openpyxl đổi cấu trúc trong → dùng kích thước khai báo như trước
        return ws.max_row, ws.max_column
    r_max = c_max = 0
    for (r, c), cell in cells.items():
        if cell.value not in (None, ''):
            if r > r_max:
                r_max = r
            if c > c_max:
                c_max = c
    return r_max, c_max


def chuan_hoa_ten_cot(s):
    """Tên cột / tên sheet để so khớp: NFC (file gõ kiểu tổ hợp vẫn khớp), khoảng trắng cứng và xuống dòng trong ô thành một dấu cách,
    bỏ khoảng trắng hai đầu. None → ''."""
    if s is None:
        return ''
    s = unicodedata.normalize('NFC', str(s)).replace(' ', ' ')
    return re.sub(r'\s+', ' ', s).strip()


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


_ho_so_da_tao = set()                          # hồ sơ p<pid> tiến trình này đã tạo (đã đăng ký xóa lúc thoát)


def thu_muc_ho_so_lo():
    """Hồ sơ người dùng riêng cho LibreOffice headless của TIẾN TRÌNH này: data/_he_thong/libreoffice/p<pid>/, tạo lần đầu mất vài
    giây. Mỗi tiến trình một hồ sơ: trước 29/10/2026 mọi lệnh dùng chung data/_he_thong/libreoffice/, Bước 1 chuyển .xls đúng lúc báo
    cáo ngày theo lịch tính lại (hay Bước 5 kiểm công thức, hay pytest cùng app trên một cây) thì soffice thứ hai trao việc cho bản
    đang chạy rồi thoát mã 1, không ra file, không lời nào (rà soát T4-110 / T11-101). Tiến trình thoát thì xóa hồ sơ của nó (atexit);
    hồ sơ sót của tiến trình đã chết (bị giết, soffice.bin còn giữ file lúc thoát) dọn ở lần tạo hồ sơ sau."""
    goc = Path(config.HE_THONG_DIR) / 'libreoffice'
    d = goc / f'p{os.getpid()}'
    if d not in _ho_so_da_tao:
        _ho_so_da_tao.add(d)
        _don_ho_so_cu(goc)
        atexit.register(shutil.rmtree, d, True)
    d.mkdir(parents=True, exist_ok=True)
    return d


def _don_ho_so_cu(goc):
    """Xóa hồ sơ p<pid> dưới goc của tiến trình không còn chạy."""
    if not goc.is_dir():
        return
    from kho.vung_tam import _pid_song
    for d in goc.glob('p*'):
        so = d.name[1:]
        if d.is_dir() and so.isdigit() and int(so) != os.getpid() and not _pid_song(int(so)):
            shutil.rmtree(d, ignore_errors=True)


def lenh_soffice(*tham_so):
    """Lệnh LibreOffice headless với hồ sơ riêng: [soffice, --headless, --norestore, -env:UserInstallation=file:///…, *tham_so].
    Ném RuntimeError khi máy chưa cài LibreOffice."""
    soffice = config.find_libreoffice()
    if not soffice:
        raise RuntimeError('Không tìm thấy LibreOffice (cần để chuyển .xls/.ods hoặc tính lại công thức)')
    return [str(soffice), '--headless', '--norestore', f'-env:UserInstallation={thu_muc_ho_so_lo().resolve().as_uri()}', *tham_so]


def ly_do_soffice(proc):
    """'mã thoát …: <câu soffice in>' cho thông báo khi soffice thoát mà không ra file — trước 29/10/2026 chỉ in stderr, thường trống,
    nên câu lỗi không có lý do (rà soát T8-211 / T11-101)."""
    ma = proc.returncode
    if isinstance(ma, int) and not 0 <= ma < 256:
        ma = f'0x{ma & 0xFFFFFFFF:08X}'
    chi_tiet = ((proc.stderr or '').strip() or (proc.stdout or '').strip())[-300:]
    kq = f'mã thoát {ma}: {chi_tiet}' if chi_tiet else f'mã thoát {ma}, LibreOffice không in lý do'
    ho_so = thu_muc_ho_so_lo().resolve()
    if ma == '0xC0000409' and len(str(ho_so)) > HO_SO_DAI:      # mã fast-fail chung: chỉ đổ cho đường dẫn khi hồ sơ thật sự nằm sâu
        kq += f' — LibreOffice không tạo được hồ sơ {ho_so} vì đường dẫn quá dài: đặt dữ liệu ở thư mục ngắn (ví dụ C:\\BaNin)'
    return kq


def chay_soffice(cmd, viec, timeout=LO_TIMEOUT, ra=None):
    """subprocess.run cho lệnh LibreOffice: hết giờ → RuntimeError nói rõ việc và cách xử lý (tiến trình con bị giết). ra (file lệnh phải
    tạo): soffice thoát mã khác 0 mà chưa có file thì chạy lại đúng một lần — mỗi tiến trình một hồ sơ mới (thu_muc_ho_so_lo), ở đường
    dẫn dài lần khởi động đầu của hồ sơ mới tự dừng 0xC0000409, lần sau chạy (rà soát RV-3).
    soffice in theo bảng mã ANSI của Windows (locale.getencoding(), không theo chế độ -X utf8 của script): đọc bằng bảng mã đó,
    errors='replace' — trước 29/10/2026 đường dẫn có dấu làm luồng đọc stdout chết, log có traceback '_readerthread' (rà soát T4-208)."""
    for lan in range(2 if ra is not None else 1):
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, encoding=locale.getencoding(), errors='replace', timeout=timeout)
        except subprocess.TimeoutExpired:
            raise RuntimeError(f'LibreOffice không trả lời sau {timeout} s khi {viec}. Kết thúc tiến trình soffice.exe / soffice.bin còn '
                               'treo (Task Manager), đóng cửa sổ LibreOffice rồi chạy lại; nếu vẫn vậy, mở file bằng Excel và Lưu dưới '
                               'dạng .xlsx') from None
        if ra is None or proc.returncode == 0 or Path(ra).exists():
            break
        if lan == 0:
            print(f'   · LibreOffice dừng khi {viec} ({ly_do_soffice(proc)}) — chạy lại một lần', flush=True)
    return proc


def convert_with_libreoffice(path, out_dir, timeout=LO_TIMEOUT):
    """Chuyển/tính lại file bằng LibreOffice headless → .xlsx trong out_dir. Trả về đường dẫn mới."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    cmd = lenh_soffice('--convert-to', 'xlsx', '--outdir', str(out_dir), str(path))
    print(f'   · LibreOffice đang chuyển {Path(path).name} (chờ tối đa {timeout} s)…', flush=True)
    t0 = time.time()
    out = out_dir / (Path(path).stem + '.xlsx')
    proc = chay_soffice(cmd, f'chuyển {Path(path).name}', timeout=timeout, ra=out)
    if proc.returncode != 0 or not out.exists():
        raise RuntimeError(f'LibreOffice không chuyển được {Path(path).name} — chạy lại; còn lỗi thì kết thúc soffice.exe / soffice.bin '
                           'còn chạy trong Task Manager, hoặc mở file bằng Excel, Lưu dưới dạng .xlsx rồi chạy lại. '
                           f'Chi tiết: {ly_do_soffice(proc)}')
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
        # nạp thường (không read_only) đọc hết rồi đóng file → xóa được; file còn bị giữ (diệt virus / lập chỉ mục đang quét) thì bỏ
        # qua lỗi dọn, không làm hỏng lần đọc đã xong (rà soát RV-8)
        with tempfile.TemporaryDirectory(prefix='gtdd_xlsx_', ignore_cleanup_errors=True) as tmp:
            wb = openpyxl.load_workbook(convert_with_libreoffice(path, tmp), data_only=True)
        if log is not None:
            log['doc_bang'] = 'libreoffice→openpyxl'
            log['ly_do'] = reason
        return wb
    if log is not None:
        log['doc_bang'] = 'openpyxl'
    return openpyxl.load_workbook(path, data_only=True)
