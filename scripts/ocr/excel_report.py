"""
Xuất báo cáo OCR theo mẫu Excel: sao chép mẫu, giữ nguyên cấu trúc (header, viền, CachNhap, danh mục,
công thức, dropdown), xóa dữ liệu đợt cũ còn trong mẫu, điền dòng mới và kiểm công thức bằng LibreOffice.

Mẫu BaoCao_ThuThap_OCR_mau_trang.xlsx (bản trắng của báo cáo thật 20-10) có 6 sheet: Data gốc, TrangThaiXacThucSoGiayTo,
CachNhap, DoiChieu, Đã quét hoàn chỉnh, Xem lại thông tin. Ba sheet dữ liệu chỉ còn dòng 4 (công thức + định dạng mẫu),
DoiChieu chỉ còn định dạng dòng 6; mẫu khác còn dữ liệu cũ ở các dòng đó thì vẫn bị xóa, KHÔNG đưa vào báo cáo mới.
"""

import copy
import locale
import re
import shutil
import subprocess
import tempfile
from datetime import date, datetime
from pathlib import Path

import openpyxl
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.formula.translate import Translator
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

import config
from ocr import validate
from ocr.review import nam_sinh, sach

SHEET_DATA = 'Data gốc'
SHEET_FULL = 'Đã quét hoàn chỉnh'
SHEET_REVIEW = 'Xem lại thông tin'
SHEET_DOI_CHIEU = 'DoiChieu'
SHEET_CACH_NHAP = 'CachNhap'
SHEET_TRANG_THAI = 'TrangThaiXacThucSoGiayTo'
SHEET_CHUA_DAT = 'Chưa đạt chuẩn'   # sheet thêm (--tach-chua-dat): cùng cột Data gốc + cột lý do; không có trong mẫu
CHUA_DAT_HEADER = 'Lý do chưa đạt chuẩn / vấn đề cần đối chiếu'
DATA_FIRST_ROW = 4           # Dòng 1-2 header, dòng 3 số thứ tự cột
DOI_CHIEU_FIRST_ROW = 6      # Dòng 1-3 tiêu đề/thống kê, 5 header
ROW_HEIGHT = 20.25
YELLOW = PatternFill('solid', fgColor='FFFFFF00')
FONT = Font(name='Times New Roman', size=12)
TEXT_COLUMNS = {'A', 'B', 'C', 'E', 'H', 'I', 'K', 'L', 'M', 'N', 'O', 'P', 'Q', 'R', 'S', 'T', 'U', 'V', 'W', 'X',
                'Z', 'AB', 'AE', 'AG', 'AJ', 'AL', 'AY', 'AZ', 'BA', 'BB', 'BC', 'BD', 'BE', 'BF', 'BH', 'BI'}
DATE_COLUMNS = {'D', 'J'}
NUMBER_COLUMNS = {'Y', 'AA', 'AF', 'AK', 'AS', 'AT'}
DATE_FORMAT = 'dd/mm/yyyy'
DOI_CHIEU_HEADERS = ['STT Data gốc', 'Mã hồ sơ', 'Họ và tên', 'CCCD / số định danh', 'Ngày sinh', 'Ngày cấp GCN',
                     'Tờ / thửa', 'Diện tích (m²)', 'File GCN', 'File GT', 'Số trang GCN / GT',
                     'Phân loại theo C,D,I,J', 'Thông tin cần đối chiếu', 'Thời hạn trên GCN']


def check_template(path):
    """Cổng kiểm mẫu: đúng sheet, header, vị trí cột B/C/D/I/J; trả về mô tả mẫu (formula patterns, DV)."""
    wb_f = openpyxl.load_workbook(path)               # công thức
    wb_v = openpyxl.load_workbook(path, data_only=True)  # cached values (chỉ để kiểm, không lưu)
    problems = []
    for s in (SHEET_DATA, SHEET_FULL, SHEET_REVIEW, SHEET_DOI_CHIEU, SHEET_CACH_NHAP, SHEET_TRANG_THAI):
        if s not in wb_f.sheetnames:
            problems.append(f'Thiếu sheet "{s}"')
    if problems:
        return None, problems
    ws = wb_f[SHEET_DATA]
    expect = {'B': 'Mã ĐVHC cấp xã', 'C': 'Số phát hành GCN', 'D': 'Ngày cấp GCN', 'I': 'Số định danh cá nhân/CCCD',
              'J': 'Ngày, tháng, năm sinh', 'H': 'Họ và tên chủ sử dụng/', 'T': 'Số tờ bản đồ ghi trên GCN',
              'U': 'Số thứ tự thửa đất ghi trên GCN', 'AX': 'Tên file quét GCN/CCCD', 'AY': 'Phân loại thửa đất'}
    for col, name in expect.items():
        v = ws[f'{col}1'].value
        if v != name:
            problems.append(f'{SHEET_DATA}!{col}1 = {v!r}, mong đợi {name!r}')
    for s in (SHEET_FULL, SHEET_REVIEW):
        for col in range(1, ws.max_column + 1):
            if wb_f[s].cell(1, col).value != ws.cell(1, col).value or wb_f[s].cell(2, col).value != ws.cell(2, col).value:
                problems.append(f'Header {s} cột {get_column_letter(col)} khác {SHEET_DATA}')
                break
    # Mẫu công thức lấy từ dòng dữ liệu đầu tiên của Data gốc (dòng 4)
    formulas = {}
    for col in range(1, ws.max_column + 1):
        c = ws.cell(DATA_FIRST_ROW, col)
        if isinstance(c.value, str) and c.value.startswith('='):
            formulas[get_column_letter(col)] = c.value
    if not formulas:
        problems.append(f'Dòng {DATA_FIRST_ROW} của {SHEET_DATA} không có công thức mẫu để sao chép')
    cached = {k: wb_v[SHEET_DATA][f'{k}{DATA_FIRST_ROW}'].value for k in formulas}
    info = {
        'formulas': formulas, 'cached_row4': cached,
        'dv': [(str(dv.sqref), dv.type, dv.formula1) for dv in ws.data_validations.dataValidation],
        'max_col': ws.max_column,
        'old_rows': {s: max(0, wb_f[s].max_row - DATA_FIRST_ROW + 1) for s in (SHEET_DATA, SHEET_FULL, SHEET_REVIEW)},
        'external_links': len(wb_f._external_links), 'defined_names': list(wb_f.defined_names.keys()),
    }
    return info, problems


def _clear_rows(ws, first_row):
    if ws.max_row >= first_row:
        ws.delete_rows(first_row, ws.max_row - first_row + 1)


def _style_row(ws, row, max_col, template_row_styles):
    ws.row_dimensions[row].height = ROW_HEIGHT
    for col in range(1, max_col + 1):
        cell = ws.cell(row, col)
        st = template_row_styles.get(col)
        if st:
            cell.font = copy.copy(st['font'])
            cell.border = copy.copy(st['border'])
            cell.alignment = copy.copy(st['alignment'])
            cell.number_format = st['number_format']
        else:
            cell.font = FONT
        if get_column_letter(col) in DATE_COLUMNS:
            cell.number_format = DATE_FORMAT      # hiển thị dd/mm/yyyy (mẫu để mm-dd-yy)


def _capture_styles(ws, row, max_col):
    styles = {}
    for col in range(1, max_col + 1):
        c = ws.cell(row, col)
        styles[col] = {'font': c.font, 'border': c.border, 'alignment': c.alignment, 'number_format': c.number_format}
    return styles


def _set_value(cell, col_letter, value):
    """Đặt giá trị đúng kiểu: text giữ 0 đầu, ngày là ngày Excel, số là số. Chuỗi bắt đầu '=' không thành công thức."""
    if value is None or value == '':
        cell.value = None
        return
    if col_letter in DATE_COLUMNS:
        if isinstance(value, (date, datetime)):
            cell.value = value if isinstance(value, datetime) else datetime(value.year, value.month, value.day)
            cell.number_format = DATE_FORMAT
        else:
            cell.value = nam_sinh(value) or None   # chỉ có năm (J theo GCN): ghi năm dạng chữ; ngày không đầy đủ khác: để trống
        return
    if col_letter in NUMBER_COLUMNS:
        cell.value = float(value) if not isinstance(value, (int, float)) else value
        cell.number_format = '0.0'
        return
    s = ILLEGAL_CHARACTERS_RE.sub('', str(value))   # ký tự điều khiển lẫn trong chữ OCR → openpyxl từ chối cả file
    if s.startswith('='):
        s = "'" + s    # không để chuỗi nguồn thành công thức
    cell.value = s
    if col_letter in TEXT_COLUMNS:
        cell.number_format = '@'


def _extend_validations(ws, last_row):
    """Mở rộng dropdown/giới hạn độ dài của mẫu tới dòng cuối."""
    new_list = []
    for dv in list(ws.data_validations.dataValidation):
        ranges = []
        for rng in str(dv.sqref).split():
            m = re.fullmatch(r'([A-Z]+)(\d+):([A-Z]+)(\d+)', rng)
            if m:
                ranges.append(f'{m.group(1)}{m.group(2)}:{m.group(3)}{max(int(m.group(4)), last_row)}')
            else:
                ranges.append(rng)
        ndv = DataValidation(type=dv.type, formula1=dv.formula1, formula2=dv.formula2, allow_blank=dv.allow_blank,
                             showDropDown=dv.showDropDown, operator=dv.operator)
        ndv.showErrorMessage, ndv.error, ndv.errorTitle = dv.showErrorMessage, dv.error, dv.errorTitle
        ndv.showInputMessage, ndv.prompt, ndv.promptTitle = dv.showInputMessage, dv.prompt, dv.promptTitle
        for r in ranges:
            ndv.add(r)
        new_list.append(ndv)
    ws.data_validations.dataValidation = []
    for ndv in new_list:
        ws.add_data_validation(ndv)


def write_report(template, rows, out_path, batch_id, stats, chua_dat=()):
    """
    rows: danh sách dict từ validate.build_rows (khóa là chữ cột + các khóa '_...') — dòng đạt chuẩn, vào Data gốc.
    chua_dat: dòng chưa đạt chuẩn (có '_ly_do_chua_dat'), ghi vào sheet riêng SHEET_CHUA_DAT cùng cột + cột lý do;
              không vào Data gốc / DoiChieu. Trả về (đường dẫn, thống kê bổ sung).
    """
    info, problems = check_template(template)
    if problems:
        raise SystemExit('✗ Mẫu không đạt cổng kiểm:\n  - ' + '\n  - '.join(problems))
    out_path = Path(out_path)
    if out_path.exists():
        raise SystemExit(f'✗ Đã có báo cáo {out_path}; không ghi đè')
    out_path.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(template, out_path)       # mẫu nguồn bất biến, làm việc trên bản sao
    try:
        return _dien_bao_cao(out_path, info, rows, chua_dat, stats, batch_id)
    except BaseException:
        out_path.unlink(missing_ok=True)      # không để lại bản sao mẫu dở (sẽ chặn "Đã có báo cáo" ở lần chạy lại)
        raise


def _dien_bao_cao(out_path, info, rows, chua_dat, stats, batch_id):
    wb = openpyxl.load_workbook(out_path)
    max_col = info['max_col']

    styles = {s: _capture_styles(wb[s], DATA_FIRST_ROW, max_col) for s in (SHEET_DATA, SHEET_FULL, SHEET_REVIEW)}
    dc_styles = _capture_styles(wb[SHEET_DOI_CHIEU], DOI_CHIEU_FIRST_ROW, len(DOI_CHIEU_HEADERS))
    for s in (SHEET_DATA, SHEET_FULL, SHEET_REVIEW):
        _clear_rows(wb[s], DATA_FIRST_ROW)
    _clear_rows(wb[SHEET_DOI_CHIEU], DOI_CHIEU_FIRST_ROW)
    ws_cd = None
    if chua_dat:
        # Sao chép Data gốc (đã xóa dữ liệu) để giữ header 3 dòng và định dạng; thêm cột lý do ở cuối
        ws_cd = wb.copy_worksheet(wb[SHEET_DATA])
        ws_cd.title = SHEET_CHUA_DAT
        ly_do_col = max_col + 1
        head = ws_cd.cell(1, ly_do_col)
        head.value = CHUA_DAT_HEADER
        head.font, head.border, head.alignment = (copy.copy(ws_cd.cell(1, max_col).font), copy.copy(ws_cd.cell(1, max_col).border),
                                                  Alignment(wrap_text=True, vertical='center', horizontal='center'))
        ws_cd.cell(3, ly_do_col).value = ly_do_col
        ws_cd.column_dimensions[get_column_letter(ly_do_col)].width = 70

    def fill_sheet(ws, items, template_styles):
        r = DATA_FIRST_ROW
        for stt, row, missing in items:
            _style_row(ws, r, max_col, template_styles)
            for col_letter, value in row.items():
                if col_letter.startswith('_'):
                    continue
                _set_value(ws[f'{col_letter}{r}'], col_letter, value)
            ws[f'A{r}'].value = stt
            ws[f'A{r}'].number_format = '@'
            ws[f'B{r}'].value = row.get('B') or None       # mã ĐVHC theo phường (ocr/dia_chi); trống = chưa tra được
            ws[f'B{r}'].number_format = '@'
            for col_letter, formula in info['formulas'].items():
                ws[f'{col_letter}{r}'].value = Translator(formula, origin=f'{col_letter}{DATA_FIRST_ROW}').translate_formula(f'{col_letter}{r}')
            if missing:
                for col in range(1, max_col + 1):
                    ws.cell(r, col).fill = YELLOW
            r += 1
        if r > DATA_FIRST_ROW:
            _extend_validations(ws, r - 1)
        return r - DATA_FIRST_ROW

    items_all, items_full, items_review = [], [], []
    for i, row in enumerate(rows, 1):
        missing = validate.ly_do_xem_lai(row)          # thiếu C/D/I/J, thiếu/không chuyển được X, bộ loại đất–diện tích lệch
        items_all.append((i, row, missing))
        (items_review if missing else items_full).append((i, row, missing))   # giữ STT nguồn
    n_all = fill_sheet(wb[SHEET_DATA], items_all, styles[SHEET_DATA])
    n_full = fill_sheet(wb[SHEET_FULL], items_full, styles[SHEET_FULL])
    n_review = fill_sheet(wb[SHEET_REVIEW], items_review, styles[SHEET_REVIEW])
    n_cd = 0
    if ws_cd is not None:
        items_cd = [(i, row, validate.ly_do_xem_lai(row)) for i, row in enumerate(chua_dat, 1)]
        n_cd = fill_sheet(ws_cd, items_cd, styles[SHEET_DATA])
        for i, row in enumerate(chua_dat):
            cell = ws_cd.cell(DATA_FIRST_ROW + i, ly_do_col)
            cell.value = sach(' | '.join(dict.fromkeys([row.get('_ly_do_chua_dat', '')] + list(row.get('_issues', [])))))
            cell.font, cell.alignment = FONT, Alignment(wrap_text=True, vertical='top')

    # DoiChieu
    ws = wb[SHEET_DOI_CHIEU]
    today = datetime.now()
    ws['A1'].value = f'ĐỐI CHIẾU KẾT QUẢ QUÉT OCR ({today.strftime("%d-%m-%Y")}, phiên {batch_id})'
    ws['A2'].value = (f'{stats.get("pdf_hop_le", 0)} PDF hợp lệ • {stats.get("pdf_bo_qua", 0)} bỏ qua • {stats.get("pdf_loi", 0)} lỗi • '
                      f'{stats.get("ho_so", 0)} hồ sơ • {n_all} dòng người–thửa đạt chuẩn ({n_full} đủ C,D,I,J; {n_review} cần bổ sung)'
                      + (f' • {n_cd} dòng chưa đạt chuẩn ở sheet "{SHEET_CHUA_DAT}", không có trong Data gốc' if n_cd else '') + '. '
                      f'Mã xã (cột B) theo phường sau sáp nhập: {", ".join(sorted({str(r.get("B")) for r in rows if r.get("B")})) or "chưa tra được"}. '
                      'Hoàn chỉnh = đủ C, D, I, J, có địa chỉ thửa 2 cấp, bộ loại đất–diện tích đủ đôi; không xác nhận nội dung đúng pháp lý.')
    ws['A3'].value = ('Một người một dòng trong từng hồ sơ. Diện tích thửa lặp theo người, không cộng tổng diện tích theo số dòng. '
                      'Giữ công thức của mẫu; số 0 ở ô công thức không xác nhận dữ liệu nguồn. Dữ liệu OCR chỉ nhập sau khi người kiểm đối chiếu ảnh.')
    r = DOI_CHIEU_FIRST_ROW
    for i, row in enumerate(rows, 1):
        values = [i, row.get('_ma_ho_so', ''), row.get('H', ''), row.get('I', ''), row.get('J', ''), row.get('D', ''),
                  f"{row.get('T', '')} / {row.get('U', '')}".strip(' /'), row.get('AA', ''), row.get('_file_gcn', ''),
                  row.get('_file_gt', ''), row.get('_so_trang', ''), '; '.join(validate.ly_do_xem_lai(row)) or row.get('_phan_loai', ''),
                  ' | '.join(dict.fromkeys(row.get('_issues', []))) or 'Không có vấn đề tự phát hiện; vẫn cần đối chiếu ảnh.',
                  row.get('_thoi_han', '') or 'Không đọc được / theo công thức mẫu']
        for col, v in enumerate(values, 1):
            cell = ws.cell(r, col)
            st = dc_styles.get(col)
            if st:
                cell.font, cell.border, cell.alignment, cell.number_format = copy.copy(st['font']), copy.copy(st['border']), copy.copy(st['alignment']), st['number_format']
            if col in (5, 6):
                _set_value(cell, 'D', v)
            elif col == 8:
                _set_value(cell, 'AA', v)
            elif col == 4:
                _set_value(cell, 'I', v)
            else:
                cell.value = sach(v) if v not in ('', None) else None
            if col in (1, 2, 3, 4, 7, 9, 10, 11, 12, 13, 14) and cell.value is not None:
                cell.number_format = '@' if col in (2, 4) else cell.number_format
        ws.row_dimensions[r].height = 105
        r += 1
    # File bỏ qua: STT trống
    for sk in stats.get('bo_qua', []):
        ws.cell(r, 2).value = sach(sk.get('ma_ho_so', ''))
        ws.cell(r, 9).value = sach(sk.get('ten_file', '')) if sk.get('loai') == 'GCN' else ''
        ws.cell(r, 10).value = sach(sk.get('ten_file', '')) if sk.get('loai') != 'GCN' else ''
        ws.cell(r, 12).value = 'Bỏ qua / lỗi'
        ws.cell(r, 13).value = sach(sk.get('ly_do', ''))
        for col in range(1, len(DOI_CHIEU_HEADERS) + 1):
            ws.cell(r, col).font = FONT
            ws.cell(r, col).alignment = Alignment(wrap_text=True, vertical='top')
        r += 1
    wb.save(out_path)
    return out_path, {'dong': n_all, 'du_CDIJ': n_full, 'can_bo_sung': n_review, 'chua_dat': n_cd, 'mau': info}


# ----------------------------------------------------------------------------
# Tính lại và kiểm bằng LibreOffice (trên bản sao)
# ----------------------------------------------------------------------------
def recalc_check(report_path, expected_rows, log_dir):
    """
    Chuyển bản sao qua LibreOffice headless để tính công thức, rồi đọc cached values:
    - không có #REF!/#VALUE!/#NAME?/#DIV/0!
    - Y = AA+AF+AK, AX tên file theo C, AZ = I, BG theo ngày cấp
    - Data gốc = Đã quét hoàn chỉnh + Xem lại thông tin, STT không trùng nhánh
    Trả về dict kết quả; 'dat' = False nghĩa là chưa đạt nghiệm thu.
    """
    result = {'engine': None, 'dat': False, 'loi': [], 'kiem': []}
    soffice = config.find_libreoffice()
    if not soffice:
        result['loi'].append('Không tìm thấy LibreOffice để tính lại công thức')
        return result
    result['engine'] = str(soffice)
    log_dir = Path(log_dir)
    log_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / 'in.xlsx'
        shutil.copy2(report_path, src)
        outdir = Path(tmp) / 'out'
        outdir.mkdir()
        import excel_io                       # cùng lệnh LibreOffice với hồ sơ riêng (không bị cửa sổ LibreOffice đang mở nuốt lệnh)
        cmd = excel_io.lenh_soffice('--convert-to', 'xlsx', '--outdir', str(outdir), str(src))
        conv = outdir / 'in.xlsx'
        try:
            for _ in range(2):                # thoát không ra file → chạy lại một lần: hồ sơ mới ở đường dẫn dài (excel_io, RV-3)
                proc = subprocess.run(cmd, capture_output=True, text=True, encoding=locale.getencoding(), errors='replace',
                                      timeout=600)     # soffice in theo bảng mã ANSI (như excel_io.chay_soffice)
                if proc.returncode == 0 or conv.exists():
                    break
        except Exception as e:  # noqa: BLE001
            result['loi'].append(f'LibreOffice lỗi: {e}')
            return result
        if not conv.exists():
            result['loi'].append('LibreOffice không tạo file — chạy lại Bước 5; còn lỗi thì kết thúc soffice.exe / soffice.bin còn chạy '
                                 f'trong Task Manager rồi chạy lại. Chi tiết: {excel_io.ly_do_soffice(proc)}')
            return result
        keep = log_dir / f'{Path(report_path).stem}_recalc_check.xlsx'
        shutil.copy2(conv, keep)
        result['ban_tinh_lai'] = str(keep)
        wb = openpyxl.load_workbook(conv, data_only=True)
        wb_f = openpyxl.load_workbook(report_path)
    for s in (SHEET_DATA, SHEET_FULL, SHEET_REVIEW):
        ws = wb[s]
        for row in ws.iter_rows(min_row=DATA_FIRST_ROW):
            for c in row:
                if isinstance(c.value, str) and c.value.startswith('#'):
                    result['loi'].append(f'{s}!{c.coordinate} = {c.value}')
    ws = wb[SHEET_DATA]
    n = 0
    for r in range(DATA_FIRST_ROW, ws.max_row + 1):
        if ws[f'A{r}'].value in (None, ''):
            continue
        n += 1
        aa, af, ak = (ws[f'{c}{r}'].value or 0 for c in ('AA', 'AF', 'AK'))
        y = ws[f'Y{r}'].value
        if y is not None and abs(float(y) - (float(aa) + float(af) + float(ak))) > 0.01:
            result['loi'].append(f'Data gốc!Y{r}={y} ≠ AA+AF+AK={aa}+{af}+{ak}')
        c_val, ax = ws[f'C{r}'].value, ws[f'AX{r}'].value
        if c_val and ax != f'{c_val}-GCN.pdf, {c_val}-GT.pdf':
            result['loi'].append(f'Data gốc!AX{r}={ax!r} không theo C={c_val!r}')
        if (ws[f'I{r}'].value or '') != (ws[f'AZ{r}'].value or ''):
            result['loi'].append(f'Data gốc!AZ{r} ≠ I{r}')
        if ws[f'D{r}'].value and not ws[f'BG{r}'].value:
            result['loi'].append(f'Data gốc!BG{r} trống dù có ngày cấp')
        b = ws[f'B{r}'].value
        if wb_f[SHEET_DATA][f'B{r}'].number_format != '@' or (b not in (None, '') and not re.fullmatch(r'\d+', str(b))):
            result['loi'].append(f'Data gốc!B{r} = {b!r} không phải mã xã dạng text')
    stt_full = [wb[SHEET_FULL][f'A{r}'].value for r in range(DATA_FIRST_ROW, wb[SHEET_FULL].max_row + 1) if wb[SHEET_FULL][f'A{r}'].value not in (None, '')]
    stt_rev = [wb[SHEET_REVIEW][f'A{r}'].value for r in range(DATA_FIRST_ROW, wb[SHEET_REVIEW].max_row + 1) if wb[SHEET_REVIEW][f'A{r}'].value not in (None, '')]
    result['kiem'].append(f'Data gốc {n} dòng = hoàn chỉnh {len(stt_full)} + xem lại {len(stt_rev)}')
    if n != len(stt_full) + len(stt_rev) or n != expected_rows:
        result['loi'].append(f'Số dòng không khớp: Data gốc {n}, hoàn chỉnh {len(stt_full)}, xem lại {len(stt_rev)}, mong đợi {expected_rows}')
    if set(stt_full) & set(stt_rev):
        result['loi'].append(f'STT nằm ở cả hai nhánh: {sorted(set(stt_full) & set(stt_rev))[:10]}')
    # Cấu trúc sau khi ghi (bản openpyxl): sheet, header, DV, external link
    for s in (SHEET_CACH_NHAP, SHEET_TRANG_THAI):
        if s not in wb_f.sheetnames:
            result['loi'].append(f'Mất sheet {s}')
    if not wb_f[SHEET_DATA].data_validations.dataValidation:
        result['loi'].append('Mất data validation ở Data gốc')
    result['kiem'].append(f'Validation Data gốc: {len(wb_f[SHEET_DATA].data_validations.dataValidation)} vùng; '
                          f'external links: {len(wb_f._external_links)}')
    result['dat'] = not result['loi']
    return result
