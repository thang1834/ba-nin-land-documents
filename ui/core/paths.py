"""
Đường dẫn và tiện ích liệt kê dữ liệu cho giao diện: đưa scripts/ vào sys.path, nạp config,
nạp script có tên bắt đầu bằng số, liệt kê file đầu vào / đợt đã có của ĐỊA BÀN đang chọn (config.LOCALITY).
Chưa chọn địa bàn thì mọi hàm liệt kê trả về rỗng (máy chủ giao diện chặn trước khi vào trang).
"""

import importlib
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
SCRIPTS = ROOT / 'scripts'
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import config  # noqa: E402

PYTHON = os.environ.get('GTDD_PYTHON') or sys.executable      # Python chạy script (cho phép venv riêng cho UI)

def load_script(name):
    """Nạp script scripts/<name> theo tên module (tên bắt đầu bằng số nên không viết `import` thường được); sys.modules
    giữ cache và core/nap_lai thấy file đổi mà nạp lại. Theo tên chứ không theo đường dẫn: bản đóng gói chỉ còn file vỏ
    .py, mã nằm trong module đã biên dịch (dong_goi/)."""
    return importlib.import_module(Path(name).stem)


def has_locality():
    return bool(config.LOCALITY)


def batch_dirs(batch_code):
    return config.batch_folder(batch_code)


def list_raw_excel():
    folder = config.INPUT_EXCEL
    return sorted(entry for entry in folder.glob('*.xls*')) if folder and folder.exists() else []


def batch_tdp(batch_dirs):
    """(TDP, suy_tu_ten_file) của một đợt: khóa 'tdp' trong phan_loai.json (Bước 1 ghi); đợt cũ chưa có khóa thì suy từ tên
    file --moi đã đọc. Không có Bước 1 → ('', False)."""
    try:
        log = json.loads((batch_dirs['CLASSIFICATION'] / 'phan_loai.json').read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return '', False
    return tdp_from_log(log)


def tdp_from_log(log):
    """(TDP, suy_tu_ten_file) từ nội dung phan_loai.json. TDP về NFC, gộp khoảng trắng như Bước 1 ghi từ
    28/10/2026 — log cũ ghi tên gõ dấu tổ hợp từng làm ô Tổ dân phố ở thanh bên rerun mãi."""
    if log.get('tdp'):
        return ' '.join(config.nfc(log['tdp']).split()), False
    files = log.get('doc_file') or []
    return (config.tdp_from_filename(files[0].get('file', '')) if files else ''), True


def list_batches(dot_dir=None):
    """Mọi đợt của địa bàn: [(mã đợt, {'phan_loai': bool, 'ocr': bool, 'ocr_xong': bool, 'tdp': str, 'tdp_suy': bool,
    'moc_gd1': float})], thư mục mới sửa trước. 'moc_gd1' = mtime của PHAN_LOAI_DAT.xlsx (lúc chạy Bước 1), 0 nếu chưa có —
    dùng để chọn đợt Bước 1 mới nhất của một TDP (mtime thư mục đợt đổi cả khi lưu rà soát / chạy Bước 4-5 nên không dùng được).
    dot_dir: thư mục dot/ của một địa bàn trên máy (lệnh đẩy lên máy chủ trung tâm — không theo địa bàn đang chọn)."""
    folder = Path(dot_dir) if dot_dir is not None else config.BATCH_DIR
    if not folder or not folder.exists():
        return []
    result = []
    for entry in folder.iterdir():
        if not entry.is_dir():
            continue
        batch_dirs = config.batch_folder(entry.name, folder)
        tdp, inferred = batch_tdp(batch_dirs)
        step1_file = batch_dirs['CLASSIFICATION'] / config.CLASSIFICATION_FILE
        result.append((entry.name, {'phan_loai': step1_file.exists(), 'moc_gd1': step1_file.stat().st_mtime if step1_file.exists() else 0.0,
                             'ocr': batch_dirs['MANIFEST'].exists() or batch_dirs['DOSSIER'].exists(),
                             'ocr_xong': batch_dirs['SUMMARY'].exists(), 'tdp': tdp, 'tdp_suy': inferred}))
    return sorted(result, key=lambda t: (folder / t[0]).stat().st_mtime, reverse=True)


def list_tdp(include_unassigned=False, dot_dir=None):
    """{TDP: [mã đợt có Bước 1, Bước 1 chạy gần nhất trước]} của địa bàn — TDP là phạm vi làm việc (profile).
    Gom theo config.normalize_tdp (không phân biệt hoa/thường, NFC), tên hiển thị lấy của đợt mới nhất.
    include_unassigned=True: thêm khóa '' cho đợt có Bước 1 nhưng chưa gắn TDP. dot_dir: như list_dot."""
    result, names = {}, {}
    for code, info in sorted(list_batches(dot_dir), key=lambda t: t[1]['moc_gd1'], reverse=True):
        if not info['phan_loai'] or not (info['tdp'] or include_unassigned):
            continue
        key = config.normalize_tdp(info['tdp'])
        names.setdefault(key, info['tdp'])
        result.setdefault(names[key], []).append(code)
    return result


def selected_tdp():
    """TDP đang chọn ở thanh bên ('' = cả xã)."""
    return config.choose_tdp(config.LOCALITY) if config.LOCALITY else ''


def list_hamlets():
    """Danh sách thôn / TDP của địa bàn trong thon.json (config.read_villages — đơn vị OCR, người dùng chốt 02/11/2026); rỗng khi chưa có
    file (ô Thôn / TDP ở thanh bên khi đó lấy theo phiên Bước 1 như cũ)."""
    return config.read_villages() if config.LOCALITY else []


def hamlet_record_count(name):
    """Số hồ sơ (thư mục <Mã>/) đã có trong dau_vao/ho_so_quet/<thôn>/ — cột Hồ sơ của hộp sửa danh sách thôn; tên sai / chưa có → 0."""
    if not config.LOCALITY or config.unit_error(name):
        return 0
    folder = config.ocr_source_folder(name)
    return sum(1 for entry in folder.iterdir() if entry.is_dir()) if folder.is_dir() else 0


def hamlet_suggestions():
    """Tên gợi ý cho hộp sửa danh sách thôn (05/11/2026): thư mục con của dau_vao/ho_so_quet/ đã chứa thư mục hồ sơ (chia thôn bằng
    Explorer) và TDP của các phiên Bước 1 — bỏ tên đã có trong thon.json, tên trùng thư mục phường/xã (thư mục cả xã), thư mục bắt
    đầu bằng '_' (_cu_…) và tên không dùng được làm đơn vị OCR."""
    if not config.LOCALITY:
        return []
    base_dir, commune = config.INPUT_DOSSIER, config.LOCALITY.split('/')[-1]
    names = [entry.name for entry in sorted(base_dir.iterdir()) if entry.is_dir() and not entry.name.startswith('_')
           and any(child.is_dir() for child in entry.iterdir())] if base_dir.is_dir() else []
    seen, result = {config.normalize_tdp(item) for item in list_hamlets()}, []
    for item in names + list(list_tdp()):
        item = config.unit_name(item)
        if item and not config.unit_error(item) and config.normalize_name(item) != commune and config.normalize_tdp(item) not in seen:
            seen.add(config.normalize_tdp(item))
            result.append(item)
    return result


def filter_tdp():
    """TDP dùng để LỌC THỬA ở các trang Excel (Bản đồ…): TDP đang chọn nếu nó có phiên Bước 1 riêng (list_tdp), không thì '' = cả xã —
    thôn của thon.json chỉ là đơn vị OCR, Bước 1 có thể chạy một lần cho cả xã (Cẩm Lý)."""
    selected = selected_tdp()
    return selected if selected and config.normalize_tdp(selected) in {config.normalize_tdp(item) for item in list_tdp()} else ''


def list_runs():
    """Mã đợt đã có kết quả Bước 1 (PHAN_LOAI_DAT.xlsx), mới nhất trước."""
    return [code for code, info in list_batches() if info['phan_loai']]


def list_ocr_batches():
    """Mã đợt đã chạy Bước 4; kèm cờ hoàn tất (có tong_ket.json). Mới nhất trước."""
    return [(code, info['ocr_xong']) for code, info in list_batches() if info['ocr']]


def list_review_tables(batch_code):
    """Các bảng rà soát của một đợt, mới nhất trước (bảng chính "Rà soát <thôn>.xlsx" / ra_soat.xlsx và ra_soat_moi_*.xlsx)."""
    if not has_locality():
        return []
    folder = config.batch_folder(batch_code)['BATCH']
    return sorted(config.review_tables(folder), key=lambda table: table.stat().st_mtime, reverse=True)


def ocr_unit():
    """Đơn vị OCR của luồng hồ sơ quét (người dùng chốt 29/10/2026, theo thôn 02/11/2026): thôn / TDP đang chọn ở ô Địa bàn làm việc đầu trang; "(cả
    xã)" → TDP trùng tên thư mục phường nếu có, không thì tên thư mục phường (config.ocr_unit — cùng một tên trên mọi máy). Chưa
    kiểm tên dùng được không — bên gọi xét config.unit_error."""
    selected = selected_tdp()
    return config.ocr_unit(selected, tdp_list=() if selected else list(list_tdp()))


def units_sharing_session(unit):
    """Đơn vị khác (tổ trong list_tdp và đơn vị của "(cả xã)") ra CÙNG mã phiên ocr_<…> với unit — tên chỉ khác dấu / ký tự ('Xuân
    Đông' và 'Xuân Động'): hai thư mục nguồn, một phiên; Bước 4 dừng khi phiên đã là của đơn vị kia (config.other_unit_of_session).
    → [tên] (rỗng khi không trùng)."""
    units = list(dict.fromkeys([*list_hamlets(), *list_tdp()]))
    session = config.ocr_session_of(unit)
    names = [*units, config.ocr_unit('', tdp_list=units)]
    return [name for name in dict.fromkeys([config.unit_name(item) for item in names])
            if not config.unit_error(name) and config.normalize_tdp(name) != config.normalize_tdp(unit) and config.ocr_session_of(name) == session]


def form_unit_status(unit):
    """Hồ sơ đơn ĐKĐĐ chưa có GCN trong dau_vao/bieu_mau_da_ky/<đơn vị>/ (config.dkdd_status)."""
    return config.dkdd_status(unit)


def unit_status(unit):
    """Hồ sơ trong dau_vao/ho_so_quet/<đơn vị>/ và phần chưa OCR (config.unit_status: 'ho_so', 'sai', 'zip', 'da_ocr',
    'chua_ocr', 'chua_xong', 'thay', 'phien'…)."""
    return config.unit_status(unit)


def map_set_config():
    """Cấu hình bộ bản đồ của địa bàn: {'chinh': mã, 'bo': {mã: {'ten', 'mau'}}} (config.read_map_set); chưa chọn địa bàn → rỗng."""
    if not has_locality():
        return {'chinh': None, 'bo': {}}
    return config.read_map_set()


def _map_set(map_set_code):
    return map_set_code or map_set_config()['chinh']


def sort_sheets(sheet_numbers):
    return sorted(sheet_numbers, key=lambda sheet: (not str(sheet).isdigit(), int(sheet) if str(sheet).isdigit() else str(sheet)))


def list_map_sheets(map_set_code=None):
    """Số tờ đã đọc của một bộ bản đồ (mặc định bộ chính), tăng dần theo số."""
    map_set_code = _map_set(map_set_code)
    if not has_locality() or not map_set_code:
        return []
    folder = config.map_set_folder(map_set_code)['JSON']
    return sort_sheets(sheet_file.stem for sheet_file in folder.glob('*.json')) if folder.exists() else []


def list_locality_sheets():
    """Mọi số tờ đã đọc của địa bàn, gộp các bộ bản đồ (list_ban_do từng bộ), tăng dần theo số — danh sách chọn của cột Tờ bản đồ
    trong hộp sửa danh sách thôn (09/11/2026); chưa đọc bộ nào → []."""
    return sort_sheets({item for code in map_set_config()['bo'] for item in list_map_sheets(code)})


def open_folder(path):
    """Mở thư mục trong trình quản lý file của máy (Explorer / Finder)."""
    command = {'win32': 'explorer', 'darwin': 'open'}.get(sys.platform, 'xdg-open')
    subprocess.Popen([command, str(path)])


_FOLDER_PICKER_CODE = ('import sys, tkinter, tkinter.filedialog as fd\n'
                    'root = tkinter.Tk()\n'
                    'root.withdraw()\n'
                    'root.attributes("-topmost", True)\n'
                    'chosen = fd.askdirectory(parent=root, title=sys.argv[1], initialdir=sys.argv[2] or None, mustexist=True)\n'
                    'sys.stdout.buffer.write(str(chosen or "").encode("utf-8"))\n')


def choose_folder(title, start_dir=''):
    """Hộp chọn thư mục của hệ điều hành, mở trên chính máy này (giao diện chỉ nghe 127.0.0.1 nên người dùng ngồi tại máy) → đường dẫn đã
    chọn, '' khi bấm Hủy, None khi máy không mở được hộp thoại (Python thiếu tkinter, tiến trình con lỗi). tkinter chạy ở TIẾN TRÌNH CON:
    Tk phải ở luồng chính, luồng xử lý yêu cầu của máy chủ gọi thẳng thì treo; tham số và kết quả đi bằng UTF-8 nên thư mục tên tiếng Việt giữ
    nguyên. Chờ tới khi người dùng đóng hộp thoại (tối đa 15 phút)."""
    try:
        result = subprocess.run([PYTHON, '-X', 'utf8', '-c', _FOLDER_PICKER_CODE, title, str(start_dir or '')], capture_output=True, timeout=900,
                            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    except (OSError, subprocess.SubprocessError):
        return None
    if result.returncode != 0:
        return None
    chosen = result.stdout.decode('utf-8', 'replace').strip()
    return os.path.normpath(chosen) if chosen else ''


def tracker_path():
    return config.TRACKING_PATH


def rel(path):
    """Đường dẫn tương đối thư mục dự án để HIỂN THỊ; gốc dữ liệu nằm ngoài thư mục dự án (GTDD_DATA_ROOT, --data-root — thư mục CHỨA
    data/) → tương đối gốc đó, tức vẫn `data/<tỉnh>/<xã>/…` như khi dữ liệu nằm trong dự án; ngoài cả hai → chỉ tên file (không lộ đường
    dẫn tuyệt đối ra giao diện — 11/11/2026). Chỉ để hiển thị: đừng ghép kết quả với ROOT để mở file — giữ đường dẫn thật ở máy chủ."""
    resolved = Path(path).resolve()
    try:
        return str(resolved.relative_to(ROOT))
    except ValueError:
        pass
    try:
        return str(resolved.relative_to(Path(config.DATA_ROOT).resolve()))
    except (ValueError, AttributeError, OSError):
        return resolved.name


_CODE_VERSION = None


def code_version():
    """'<commit ngắn> <ngày commit>' của mã đang chạy (git log -1 trong thư mục dự án). Không có git hoặc không phải kho git
    (bản đóng gói của dong_goi/) thì lấy dòng "Mã nguồn: …" của PHIEN_BAN.txt; không có cả hai → ''.
    Hiện ở cuối thanh bên để biết giao diện đang chạy bản nào (26/10/2026: sửa xong mà máy vận hành vẫn chạy bản cũ, nhìn log không
    phân biệt được). Tính một lần mỗi tiến trình; sửa code rồi F5 thì core/nap_lai nạp lại module này nên giá trị cũng mới."""
    global _CODE_VERSION
    if _CODE_VERSION is None:
        try:
            process = subprocess.run(['git', '-C', str(ROOT), 'log', '-1', '--format=%h %cd', '--date=short'],
                               capture_output=True, text=True, timeout=5)
            _CODE_VERSION = process.stdout.strip() if process.returncode == 0 else ''
        except (OSError, subprocess.SubprocessError):
            _CODE_VERSION = ''
        if not _CODE_VERSION:
            try:
                lines = (ROOT / 'PHIEN_BAN.txt').read_text(encoding='utf-8').splitlines()
            except OSError:
                lines = []
            _CODE_VERSION = next((line.split(':', 1)[1].strip() for line in lines if line.startswith('Mã nguồn:')), '')
    return _CODE_VERSION
