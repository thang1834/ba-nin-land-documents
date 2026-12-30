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

Ghi chữ nguyên văn (chu_thuan / dat_chu / dong_chu / sheet_chu): ô nhận chữ tự do (OCR, người nhập, file nguồn) luôn là ô chữ, kể cả khi chữ bắt đầu
bằng '=' — không thành công thức khi người nhận mở file.
"""

import atexit
import locale
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unicodedata
from pathlib import Path

import openpyxl
from openpyxl.cell.cell import Cell
from openpyxl.utils.cell import column_index_from_string
from openpyxl.utils.datetime import from_excel

import config
import loi_rust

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


# ---------- ghi chữ nguyên văn ----------
# openpyxl coi MỌI chuỗi '=…' gán vào cell.value là công thức. Chữ tự do (OCR, người nhập, file nguồn) mà thành công thức thì: người nhận
# mở file là Excel tính nó (=HYPERLINK(…), =cmd|…), và ô không có giá trị tính sẵn nên lần đọc lại (data_only) thành trống — mất chữ.
# Cách chặn: giữ ô là Ô CHỮ (kiểu 's'). Không thêm dấu nháy, không đổi nội dung → đọc lại đúng từng ký tự. Chữ bắt đầu bằng '+', '-', '@'
# vốn đã là ô chữ trong xlsx (khác CSV) nên không phải làm gì. Công thức CỐ Ý của chương trình / của mẫu thì gán thẳng cell.value.
# Bản Rust: xlsx::GiaTri::chu_thuan.
def chu_thuan(o):
    """Ô `o` vừa nhận chữ tự do: chuỗi '=…' giữ là ô chữ, không thành công thức. → o."""
    if o.data_type == 'f' and isinstance(o.value, str):
        o.data_type = 's'
    return o


def dat_chu(o, v):
    """o.value = v cho ô nhận chữ tự do (v không phải chuỗi thì như gán thường). → o."""
    o.value = v
    return chu_thuan(o)


def dong_chu(ws, dong):
    """Dòng cho ws.append(…) khi các ô là dữ liệu (không có công thức cố ý): chuỗi '=…' thành ô chữ, thứ khác để nguyên."""
    return [chu_thuan(Cell(ws, value=v)) if isinstance(v, str) and v.startswith('=') else v for v in dong]


def sheet_chu(ws):
    """Mọi ô chuỗi '=…' đang có của sheet thành ô chữ — cho sheet vừa dựng chỉ gồm dữ liệu (pandas to_excel, ws.append): gọi TRƯỚC khi
    chương trình đặt công thức cố ý vào sheet đó. Duyệt bảng ô đã có (như pham_vi_du_lieu), không tạo ô mới."""
    cells = getattr(ws, '_cells', None)
    for o in (cells.values() if cells is not None else (o for hang in ws.iter_rows() for o in hang)):
        chu_thuan(o)


@loi_rust.chon('chuan_hoa_ten_cot')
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


def _pid_song(pid):
    """PID còn là một tiến trình python đang chạy (PID đã bị cấp lại cho chương trình khác thì coi như đã chết)."""
    if not isinstance(pid, int) or pid <= 0:
        return False
    if os.name != 'nt':
        try:
            os.kill(pid, 0)
        except OSError:
            return False
        return True
    import ctypes
    from ctypes import wintypes
    k32 = ctypes.WinDLL('kernel32', use_last_error=True)
    k32.OpenProcess.argtypes, k32.OpenProcess.restype = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD], wintypes.HANDLE
    k32.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
    k32.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
    k32.CloseHandle.argtypes = [wintypes.HANDLE]
    h = k32.OpenProcess(0x1000, False, pid)              # PROCESS_QUERY_LIMITED_INFORMATION; không mở được = không phải của mình
    if not h:
        return False
    try:
        ma, n = wintypes.DWORD(), wintypes.DWORD(1024)
        if not k32.GetExitCodeProcess(h, ctypes.byref(ma)) or ma.value != 259:      # 259 = STILL_ACTIVE
            return False
        ten = ctypes.create_unicode_buffer(1024)
        if not k32.QueryFullProcessImageNameW(h, 0, ten, ctypes.byref(n)):
            return True
        exe = Path(ten.value).name.lower()
        return 'python' in exe or exe == Path(sys.executable).name.lower()
    finally:
        k32.CloseHandle(h)


def _don_ho_so_cu(goc):
    """Xóa hồ sơ p<pid> dưới goc của tiến trình không còn chạy."""
    if not goc.is_dir():
        return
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


def _chay_co_tran(cmd, timeout):
    """subprocess.run(capture_output, timeout) nhưng giết cả CÂY tiến trình khi hết giờ.

    subprocess.run(timeout=…) chỉ giết tiến trình trực tiếp (soffice.exe) rồi chờ đọc hết ống
    stdout/stderr; soffice.bin con cháu còn giữ ống thì communicate() treo vô hạn dù đã quá trần
    (mẫu treo Kiểm tổng #728). Ở đây tự Popen + communicate(timeout), hết giờ giết cây
    (taskkill /T trên Windows, killpg nơi khác) rồi mới ném TimeoutExpired như cũ."""
    import signal
    kw = {} if sys.platform == 'win32' else {'start_new_session': True}
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            text=True, encoding=locale.getencoding(), errors='replace', **kw)
    try:
        ra, loi = proc.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        if sys.platform == 'win32':
            subprocess.run(['taskkill', '/T', '/F', '/PID', str(proc.pid)], capture_output=True)
        else:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except (ProcessLookupError, PermissionError):
                proc.kill()
        try:
            proc.communicate(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
        raise
    return subprocess.CompletedProcess(cmd, proc.returncode, ra, loi)

def chay_soffice(cmd, viec, timeout=LO_TIMEOUT, ra=None):
    """subprocess.run cho lệnh LibreOffice: hết giờ → RuntimeError nói rõ việc và cách xử lý (tiến trình con bị giết). ra (file lệnh phải
    tạo): soffice thoát mã khác 0 mà chưa có file thì chạy lại đúng một lần — mỗi tiến trình một hồ sơ mới (thu_muc_ho_so_lo), ở đường
    dẫn dài lần khởi động đầu của hồ sơ mới tự dừng 0xC0000409, lần sau chạy (rà soát RV-3).
    soffice in theo bảng mã ANSI của Windows (locale.getencoding(), không theo chế độ -X utf8 của script): đọc bằng bảng mã đó,
    errors='replace' — trước 29/10/2026 đường dẫn có dấu làm luồng đọc stdout chết, log có traceback '_readerthread' (rà soát T4-208)."""
    for lan in range(2 if ra is not None else 1):
        try:
            proc = _chay_co_tran(cmd, timeout)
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


def _kiem_zip_office(path):
    """Chặn zip-bomb xlsx/xlsm trước khi openpyxl nạp vào RAM (#1028): chỉ đọc mục lục ZIP.
    Trần khớp trung_tam/kiem_office.py (tổng 200 MB, một mục 100 MB, 10.000 mục)."""
    import zipfile
    if not zipfile.is_zipfile(path):
        return
    with zipfile.ZipFile(path) as z:
        muc = z.infolist()
    if len(muc) > 10_000 or sum(m.file_size for m in muc) > 200 * 1024 * 1024 or \
            any(m.file_size > 100 * 1024 * 1024 for m in muc):
        raise SystemExit(f'✗ {Path(path).name}: file Office giải nén phình bất thường — nghi zip-bomb, không đọc')


def load_values(path, log=None):
    """
    Trả về openpyxl Workbook (data_only=True) với giá trị đúng. `log` (dict, tùy chọn) nhận
    'doc_bang' = 'openpyxl' | 'libreoffice→openpyxl' và lý do.
    """
    path = Path(path)
    if not path.exists():
        raise SystemExit(f'✗ Không thấy file: {path}')
    _kiem_zip_office(path)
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


# ---------- đọc nhanh một sheet (sổ 28 nghìn dòng: iter_rows của openpyxl ~5 giây, ở đây ~1,5 giây) ----------
# openpyxl 3.1 ghi mọi ô chữ thành chuỗi nội tuyến (<is><t>…</t></is>) và đọc lại từng ô qua lớp mô tả chậm. dong_nhanh đọc thẳng XML
# của sheet bằng mẫu CHẶT: chỉ nhận đúng các dạng ô đã biết (chuỗi nội tuyến, chuỗi dùng chung, số, ngày theo định dạng, đúng/sai, kết
# quả công thức); số ô khớp mẫu phải bằng số thẻ <c của sheet — thấy dạng khác (chữ nhiều định dạng, CDATA, ô thiếu tọa độ, file không
# phải UTF-8…) thì trả None để người gọi (tracker_io.load, ocr/don_dkdd._read_register_rows) đọc bằng iter_rows như trước. Kết quả từng ô giống hệt iter_rows(values_only=True).
_HANG_XML = re.compile(r'r="(\d+)"[^<>]*?>')
_O_XML = re.compile(
    r'<c r="([A-Z]+)\d+"(?: s="(\d+)")?(?: t="(\w+)")?'
    r'(?:/>|>(?:<f[^<>]*?(?:/>|>[^<]*</f>))?'
    r'(?:<v>([^<]*)</v>|<v/>|(<is>)<t(?: xml:space="preserve")?(?:/>|>([^<]*)</t>)</is>)?</c>)')
_THAM_XML = re.compile(r'&(?:#x([0-9a-fA-F]+)|#(\d+)|(amp|lt|gt|quot|apos));|&')
_TEN_THAM = {'amp': '&', 'lt': '<', 'gt': '>', 'quot': '"', 'apos': "'"}


def _thay_tham(m):
    if m.group(1):
        return chr(int(m.group(1), 16))
    if m.group(2):
        return chr(int(m.group(2)))
    return _TEN_THAM[m.group(3)]                # '&' trần (XML sai) → KeyError → dong_nhanh trả None


def _chu_xml(s):
    """Chữ trong XML → chuỗi như bộ phân tích XML trả: xuống dòng \\r\\n / \\r thành \\n, rồi thay tham chiếu (&amp; &#10; …)."""
    if '\r' in s:
        s = s.replace('\r\n', '\n').replace('\r', '\n')
    return _THAM_XML.sub(_thay_tham, s) if '&' in s else s


def dong_nhanh(wb, ws):
    """Các dòng của sheet ws (sổ mở read_only + data_only) → [[giá trị theo cột]…] từ dòng 1, dòng trống giữa chừng bỏ qua, dòng ngắn
    không đệm; None khi sheet có dạng mẫu không nhận (người gọi đọc bằng ws.iter_rows)."""
    try:
        raw = wb._archive.read(ws._worksheet_path)
        chung, moc = ws._shared_strings, wb.epoch
        ngay, khoang = {str(i) for i in wb._date_formats}, {str(i) for i in wb._timedelta_formats}
        max_row, max_col = ws.max_row, ws.max_column
        ma = re.match(rb'<\?xml[^>]*?encoding=["\']([\w-]+)', raw)
        if ma and ma.group(1).lower() != b'utf-8':
            return None
        raw = raw.decode('utf-8')
        khuc = raw.split('<row ')
        if '<sheetData' not in raw or '<row>' in raw or '<row/>' in raw or '<c>' in raw or '<c/>' in raw or '<c ' in khuc[0]:
            return None
        out, truoc, cot_cua = [], 0, {}
        for k in khuc[1:]:
            m = _HANG_XML.match(k)
            if m is None:
                return None
            r = int(m.group(1))
            if r <= truoc or (not out and r != 1):          # dòng lộn thứ tự / sheet không bắt đầu từ dòng 1: iter_rows xử lý riêng
                return None
            truoc = r
            o = _O_XML.findall(k)
            if len(o) != k.count('<c '):
                return None
            if max_row is not None and r > max_row:
                continue
            hang = []
            for chu_cot, s, t, v, co_is, chuoi in o:
                if t == 'inlineStr':
                    if not co_is:
                        continue
                    gt = _chu_xml(chuoi)
                elif not v:
                    continue
                elif not t or t == 'n':
                    gt = float(v) if ('.' in v or 'E' in v or 'e' in v) else int(v)
                    if s in ngay:
                        try:
                            gt = from_excel(gt, moc, timedelta=s in khoang)
                        except (OverflowError, ValueError):
                            gt = '#VALUE!'
                elif t == 's':
                    gt = chung[int(v)]
                elif t == 'b':
                    gt = bool(int(v))
                elif t == 'str' or t == 'e':
                    gt = _chu_xml(v)
                else:
                    return None
                c = cot_cua.get(chu_cot) or cot_cua.setdefault(chu_cot, column_index_from_string(chu_cot))
                if max_col is not None and c > max_col:
                    continue
                if len(hang) < c:
                    hang.extend([None] * (c - len(hang)))
                hang[c - 1] = gt
            if max_col is None and o:                       # sheet không ghi <dimension>: iter_rows lấy bề rộng dòng theo ô CUỐI trong file
                del hang[column_index_from_string(o[-1][0]):]
            out.append(hang)
        return out
    except Exception:                                       # noqa: BLE001 — openpyxl bản khác / XML lạ: đọc bằng iter_rows
        return None
