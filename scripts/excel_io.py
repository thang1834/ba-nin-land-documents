"""
Đọc Excel đầu vào cho đúng giá trị: openpyxl là bộ đọc chính, LibreOffice là bước tiền xử lý
khi openpyxl không đọc được giá trị thật.

Hai trường hợp cần LibreOffice:
- File không phải .xlsx/.xlsm (.xls, .ods, .csv...): chuyển sang .xlsx rồi đọc.
- File .xlsx có công thức nhưng không lưu giá trị tính (một số phần mềm xuất file như vậy):
  openpyxl data_only trả None → tính lại bằng LibreOffice rồi đọc bản đã tính.

File nguồn không bao giờ bị sửa; bản chuyển đổi nằm ở thư mục tạm riêng của mỗi lần đọc.
"""

import subprocess
import tempfile
from pathlib import Path

import openpyxl

import config

OPENPYXL_SUFFIXES = {'.xlsx', '.xlsm'}


def _uncached_formulas(path):
    """Số ô có công thức mà bản data_only không có giá trị."""
    wb_f = openpyxl.load_workbook(path, data_only=False)
    wb_v = openpyxl.load_workbook(path, data_only=True)
    n = 0
    for ws_f in wb_f.worksheets:
        ws_v = wb_v[ws_f.title]
        for row in ws_f.iter_rows():
            for cell in row:
                if cell.data_type == 'f' and ws_v[cell.coordinate].value is None:
                    n += 1
    return n


def convert_with_libreoffice(path, out_dir):
    """Chuyển/tính lại file bằng LibreOffice headless → .xlsx trong out_dir. Trả về đường dẫn mới."""
    soffice = config.find_libreoffice()
    if not soffice:
        raise RuntimeError('Không tìm thấy LibreOffice (cần để chuyển .xls/.ods hoặc tính lại công thức)')
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    cmd = [str(soffice), '--headless', '--norestore', '--convert-to', 'xlsx', '--outdir', str(out_dir), str(path)]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
    out = out_dir / (Path(path).stem + '.xlsx')
    if proc.returncode != 0 or not out.exists():
        raise RuntimeError(f'LibreOffice không chuyển được {Path(path).name}: {proc.stderr.strip() or proc.stdout.strip()}')
    return out


def load_values(path, log=None):
    """
    Trả về openpyxl Workbook (data_only=True) với giá trị đúng. `log` (dict, tùy chọn) nhận
    'doc_bang' = 'openpyxl' | 'libreoffice→openpyxl' và lý do.
    """
    path = Path(path)
    if not path.exists():
        raise SystemExit(f'✗ Không thấy file: {path}')
    reason = None
    if path.suffix.lower() not in OPENPYXL_SUFFIXES:
        reason = f'định dạng {path.suffix} — chuyển sang .xlsx bằng LibreOffice'
    else:
        n = _uncached_formulas(path)
        if n:
            reason = f'{n} ô công thức chưa có giá trị lưu — tính lại bằng LibreOffice'
    if reason:
        tmp = tempfile.mkdtemp(prefix='gtdd_xlsx_')
        converted = convert_with_libreoffice(path, tmp)
        print(f'   ⚠ {path.name}: {reason}')
        if log is not None:
            log['doc_bang'] = 'libreoffice→openpyxl'
            log['ly_do'] = reason
        return openpyxl.load_workbook(converted, data_only=True)
    if log is not None:
        log['doc_bang'] = 'openpyxl'
    return openpyxl.load_workbook(path, data_only=True)
