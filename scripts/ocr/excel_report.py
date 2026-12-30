"""
Xuất báo cáo OCR theo mẫu Excel: sao chép mẫu, giữ nguyên cấu trúc (header, viền, CachNhap, danh mục, công thức, danh sách chọn),
xóa dữ liệu còn trong mẫu, điền dòng mới và kiểm công thức bằng LibreOffice.

Mẫu BaoCao_ThuThap_OCR_mau_trang.xlsx (05/11/2026: bản trắng của template BaoCao_ThuThap_OCR.xlsx người dùng gửi) có sheet BIEU 01
(dòng 1–3 tiêu đề, dòng 4 số thứ tự cột, dữ liệu từ dòng 5 — dòng 5 của mẫu chỉ còn công thức + định dạng), TrangThaiXacThucSoGiayTo
(danh sách chọn), CachNhap và ba sheet danh mục (LOAIMUCDICHSUDUNG, LOAINGUONGOCCHUYENQUYEN, LOAINGUONGOCSUDUNGDAT).
Quy định nhập cachnhap.txt: KHÔNG gõ đè các cột công thức Y, AC, AD, AH, AI, AM, AN, AX, BA, BC, BD, BG, BI, BJ — mỗi dòng chép công
thức dòng 5 của mẫu; riêng BC/BD (Số giấy tờ 2 = I, Loại giấy tờ 2) chỉ giữ khi I là số CCCD 12 số, còn lại để trống cả BC, BD, BE.
Cột C, D, E, I, J, T, U, V, W ghi dạng chữ (ngày dd/mm/yyyy) để Excel không tự đổi số / ngày.
Báo cáo thêm sheet DoiChieu (truy vết từng dòng, ghi chú người kiểm, file bỏ qua) và — khi --tach-chua-dat — "Chưa đạt chuẩn".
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
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.styles.cell_style import StyleArray
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

import config
import loi_rust
from excel_io import set_text
from ocr import validate
from ocr.review import FREE_DATE_COLUMNS, birth_year, clean

SHEET_DATA = 'BIEU 01'
COMPARE_SHEET = 'DoiChieu'           # sheet thêm: không có trong mẫu
HOW_TO_ENTER_SHEET = 'CachNhap'
STATUS_SHEET = 'TrangThaiXacThucSoGiayTo'
CATALOG_SHEET = ('LOAIMUCDICHSUDUNG', 'LOAINGUONGOCCHUYENQUYEN', 'LOAINGUONGOCSUDUNGDAT')
UNASSIGNED_SHEET = 'Chưa đạt chuẩn'      # sheet thêm (--tach-chua-dat): cùng cột BIEU 01 + cột lý do
UNASSIGNED_HEADER = 'Lý do chưa đạt chuẩn / vấn đề cần đối chiếu'
DATA_FIRST_ROW = 5                     # dòng 1–3 tiêu đề, dòng 4 số thứ tự cột (BI4/BJ4 có công thức của mẫu, giữ nguyên)
COMPARE_FIRST_ROW = 6                # DoiChieu: dòng 1–3 tiêu đề/thống kê, 5 header
ROW_HEIGHT = 20.25
YELLOW = PatternFill('solid', fgColor='FFFFFF00')
FONT = Font(name='Times New Roman', size=12)
# Cột công thức của mẫu (cachnhap: không gõ đè) — cổng kiểm đòi đủ ở dòng 5 của mẫu
FORMULA_COLUMNS = ('Y', 'AC', 'AD', 'AH', 'AI', 'AM', 'AN', 'AX', 'BA', 'BC', 'BD', 'BG', 'BI', 'BJ')
CCCD_COLUMN = ('BC', 'BD')                # công thức chỉ giữ khi I là CCCD 12 số
DATE_COLUMNS = {'D', 'J'}              # ghi chữ dd/mm/yyyy (J chỉ có năm: năm; J gõ tự do không phải ngày / năm: nguyên chữ)
NUMBER_COLUMNS = {'AA', 'AF', 'AK'}
DATE_FORMAT = '%d/%m/%Y'
# Tiêu đề cột (dòng 2; dòng 3 với cột con) mà cổng kiểm đòi đúng vị trí; so sau khi bỏ khoảng trắng hai đầu
TITLE = {('A', 1): 'Số TT', ('B', 1): 'Mã ĐVHC cấp xã', ('C', 2): 'Số phát hành GCN', ('D', 2): 'Ngày cấp GCN',
           ('E', 2): 'Số vào sổ GCN', ('H', 2): 'Họ và tên chủ sử dụng/', ('I', 2): 'Số định danh cá nhân/CCCD',
           ('J', 2): 'Ngày, tháng, năm sinh', ('T', 2): 'Số tờ bản đồ ghi trên GCN', ('U', 2): 'Số thứ tự thửa đất ghi trên GCN',
           ('V', 2): 'Số hiệu tờ trên bản đồ địa chính', ('W', 2): 'Số thứ tự thửa trên bản đồ địa chính', ('X', 2): 'Địa chỉ thửa đất',
           ('Z', 3): 'Loại đất', ('AB', 3): 'Nguồn gốc sử dụng', ('AJ', 3): 'Loại đất', ('AX', 2): 'Tên file quét GCN/CCCD',
           ('AY', 2): 'Phân loại thửa đất', ('AZ', 3): 'Số giấy tờ 1', ('BB', 3): 'Trạng thái xác thực số giấy tờ 1',
           ('BC', 3): 'Số giấy tờ 2', ('BE', 3): 'Trạng thái xác thực số giấy tờ 2', ('BG', 3): 'Loại giấy chứng nhận'}
COMPARE_HEADERS = ['STT BIEU 01', 'Mã hồ sơ', 'Họ và tên', 'CCCD / số định danh', 'Ngày sinh', 'Ngày cấp GCN',
                     'Tờ / thửa', 'Diện tích (m²)', 'File GCN', 'File GT', 'Số trang GCN / GT',
                     'Phân loại theo C,D,I,J', 'Thông tin cần đối chiếu', 'Thời hạn trên GCN']
COMPARE_WIDTH = [8, 16, 24, 16, 12, 12, 12, 12, 26, 26, 10, 26, 90, 30]


@loi_rust.choose_read('kiem_mau_5')
def check_template(path):
    """Cổng kiểm mẫu: đủ sheet, tiêu đề đúng vị trí, đủ công thức ở dòng 5 của BIEU 01 → (mô tả mẫu, [vấn đề])."""
    wb_f = openpyxl.load_workbook(path)
    problems = []
    for s in (SHEET_DATA, HOW_TO_ENTER_SHEET, STATUS_SHEET):
        if s not in wb_f.sheetnames:
            problems.append(f'Thiếu sheet "{s}"')
    if problems:
        return None, problems
    ws = wb_f[SHEET_DATA]
    for (col, row), name in TITLE.items():
        v = ws[f'{col}{row}'].value
        if str(v or '').strip() != name:
            problems.append(f'{SHEET_DATA}!{col}{row} = {v!r}, mong đợi {name!r}')
    formulas = {}
    for col in range(1, ws.max_column + 1):
        c = ws.cell(DATA_FIRST_ROW, col)
        if isinstance(c.value, str) and c.value.startswith('='):
            formulas[get_column_letter(col)] = c.value
    missing = [c for c in FORMULA_COLUMNS if c not in formulas]
    if missing:
        problems.append(f'Dòng {DATA_FIRST_ROW} của {SHEET_DATA} thiếu công thức mẫu ở cột {", ".join(missing)}')
    info = {
        'formulas': formulas,
        'dv': [(str(dv.sqref), dv.type, dv.formula1) for dv in ws.data_validations.dataValidation],
        'max_col': ws.max_column,
        'old_rows': max(0, ws.max_row - DATA_FIRST_ROW),
        'external_links': len(wb_f._external_links), 'defined_names': list(wb_f.defined_names.keys()),
    }
    return info, problems


def _clear_rows(ws, first_row):
    if ws.max_row >= first_row:
        ws.delete_rows(first_row, ws.max_row - first_row + 1)


def _style_row(ws, row, max_col, template_row_styles):
    ws.row_dimensions[row].height = ROW_HEIGHT
    for col in range(1, max_col + 1):
        ws.cell(row, col)._style = copy.copy(template_row_styles[col])


def _capture_styles(ws, row, max_col):
    """{cột: kiểu của ô mẫu}. `_style` là chỉ số vào bảng kiểu của workbook nên chỉ dùng được trong CÙNG workbook (kể cả sheet sao bằng
    copy_worksheet); chép thẳng chỉ số thay vì từng đối tượng phông / viền / nền, nhanh hơn nhiều lần ở phiên dài (22/11/2026). Chỉ năm
    phần dưới: bảo vệ ô và kiểu đặt tên của dòng mẫu không chép xuống, như trước nay."""
    styles = {}
    for col in range(1, max_col + 1):
        corner, styles[col] = ws.cell(row, col)._style, StyleArray()
        for part in ('fontId', 'borderId', 'alignmentId', 'fillId', 'numFmtId'):
            setattr(styles[col], part, getattr(corner, part))
    return styles


def date_text(value):
    """D / J ghi dạng chữ (cachnhap): ngày → 'dd/mm/yyyy'; chỉ có năm (J theo GCN) → '1965'; chuỗi dd/mm/yyyy giữ; khác → ''."""
    if isinstance(value, datetime):
        value = value.date()
    if isinstance(value, date):
        return value.strftime(DATE_FORMAT)
    d = validate.to_date(value)
    if d is not None:
        return d.strftime(DATE_FORMAT)
    return birth_year(value)


def _set_value(cell, col_letter, value):
    """Đặt giá trị đúng kiểu: cột diện tích là số; còn lại là chữ (giữ 0 đầu, ngày dd/mm/yyyy dạng chữ). Chuỗi bắt đầu '=' giữ nguyên
    văn trong một ô chữ, không thành công thức (excel_io.set_text — trước 28/11/2026 thêm dấu nháy vào đầu chuỗi)."""
    if value is None or value == '':
        cell.value = None
        return
    if col_letter in DATE_COLUMNS and (date_text(value) or col_letter != FREE_DATE_COLUMNS):
        cell.value = date_text(value) or None
        cell.number_format = '@'
        return                         # J gõ tự do mà không phải ngày / năm (10/11/2026): ghi nguyên chữ như ô chữ bên dưới
    if col_letter in NUMBER_COLUMNS:
        try:
            cell.value = float(value) if not isinstance(value, (int, float)) else value
        except (TypeError, ValueError):
            set_text(cell, clean(str(value)))
        cell.number_format = '0.0'
        return
    set_text(cell, ILLEGAL_CHARACTERS_RE.sub('', str(value)))   # ký tự điều khiển lẫn trong chữ OCR → openpyxl từ chối cả file
    cell.number_format = '@'


def _extend_validations(ws, last_row):
    """Mở rộng danh sách chọn / giới hạn độ dài của mẫu tới dòng cuối."""
    new_list = []
    for dv in list(ws.data_validations.dataValidation):
        ranges = []
        for rng in str(dv.sqref).split():
            m = re.fullmatch(r'([A-Z]+)(\d+):([A-Z]+)(\d+)', rng)
            if m:
                ranges.append(f'{m.group(1)}{m.group(2)}:{m.group(3)}{max(int(m.group(4)), last_row)}')
            else:
                ranges.append(rng)
        f1 = dv.formula1
        if f1 and '$A$56:$A$57' in f1:          # AY: mẫu chỉ liệt kê Loại 1–2, danh mục có tới Loại 5 (đơn ĐKĐĐ chưa có GCN, 05/11/2026)
            f1 = f1.replace('$A$56:$A$57', '$A$56:$A$60')
        ndv = DataValidation(type=dv.type, formula1=f1, formula2=dv.formula2, allow_blank=dv.allow_blank,
                             showDropDown=dv.showDropDown, operator=dv.operator)
        ndv.showErrorMessage, ndv.error, ndv.errorTitle = dv.showErrorMessage, dv.error, dv.errorTitle
        ndv.showInputMessage, ndv.prompt, ndv.promptTitle = dv.showInputMessage, dv.prompt, dv.promptTitle
        for r in ranges:
            ndv.add(r)
        new_list.append(ndv)
    ws.data_validations.dataValidation = []
    for ndv in new_list:
        ws.add_data_validation(ndv)


def _rust_version(function, output, template, rows, out_path, batch_id, stats, unassigned=()):
    """Gọi bản Rust (rust/crates/bao_cao_5) của write_report. Mẫu không đạt, đã có file, đầu vào lạ → KhongChac, bản Python làm."""
    out_path = Path(out_path)
    return out_path, function(Path(template), list(rows), output or out_path, str(batch_id), stats, list(unassigned), datetime.now().strftime('%d-%m-%Y'))


@loi_rust.choose_write('ghi_bao_cao_5', _rust_version)
def write_report(template, rows, out_path, batch_id, stats, unassigned=()):
    """
    rows: danh sách dict từ validate.build_rows (khóa là chữ cột + các khóa '_...') — dòng đạt chuẩn, vào BIEU 01.
    chua_dat: dòng chưa đạt chuẩn (có '_ly_do_chua_dat'), ghi vào sheet riêng SHEET_CHUA_DAT cùng cột + cột lý do;
              không vào BIEU 01 / DoiChieu. Trả về (đường dẫn, thống kê bổ sung).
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
        return _fill_report(out_path, info, rows, unassigned, stats, batch_id)
    except BaseException:
        out_path.unlink(missing_ok=True)      # không để lại bản sao mẫu dở (sẽ chặn "Đã có báo cáo" ở lần chạy lại)
        raise


def _row_values(row):
    """Giá trị ghi vào các cột nhập của BIEU 01: cột chữ của dòng + BB/BE tính từ AZ / I (validate.document_column)."""
    out = {k: v for k, v in row.items() if not k.startswith('_')}
    out.update(validate.document_column(row))
    return out


def _fill_report(out_path, info, rows, unassigned, stats, batch_id):
    wb = openpyxl.load_workbook(out_path)
    max_col = info['max_col']
    ws_data = wb[SHEET_DATA]
    styles = _capture_styles(ws_data, DATA_FIRST_ROW, max_col)
    _clear_rows(ws_data, DATA_FIRST_ROW)
    ws_cd = reason_column = None
    if unassigned:
        # Sao chép BIEU 01 (đã xóa dữ liệu) để giữ tiêu đề 4 dòng và định dạng; thêm cột lý do ở cuối
        ws_cd = wb.copy_worksheet(ws_data)
        ws_cd.title = UNASSIGNED_SHEET
        reason_column = max_col + 1
        head = ws_cd.cell(2, reason_column)
        head.value = UNASSIGNED_HEADER
        head.font, head.border, head.alignment = (copy.copy(ws_cd.cell(2, max_col).font), copy.copy(ws_cd.cell(2, max_col).border),
                                                  Alignment(wrap_text=True, vertical='center', horizontal='center'))
        ws_cd.cell(4, reason_column).value = '-'
        ws_cd.column_dimensions[get_column_letter(reason_column)].width = 70

    def fill_sheet(ws, items):
        r = DATA_FIRST_ROW
        for stt, row, missing in items:
            _style_row(ws, r, max_col, styles)
            for col_letter, value in _row_values(row).items():
                if col_letter in info['formulas']:
                    continue                  # không gõ đè cột công thức
                _set_value(ws[f'{col_letter}{r}'], col_letter, value)
            ws[f'A{r}'].value = stt
            set_text(ws[f'B{r}'], row.get('B') or None)     # mã ĐVHC cấp xã (ocr/dia_chi.commune_code); trống = chưa tra được
            ws[f'B{r}'].number_format = '@'
            has_cccd = validate.is_cccd(row.get('I'))
            for col_letter, formula in info['formulas'].items():
                if col_letter in CCCD_COLUMN and not has_cccd:
                    ws[f'{col_letter}{r}'].value = None   # I trống / CMND 9 số: để trống BC, BD (và BE)
                    continue
                ws[f'{col_letter}{r}'].value = Translator(formula, origin=f'{col_letter}{DATA_FIRST_ROW}').translate_formula(f'{col_letter}{r}')
            if missing:
                for col in range(1, max_col + 1):
                    ws.cell(r, col).fill = YELLOW
            r += 1
        if r > DATA_FIRST_ROW:
            _extend_validations(ws, r - 1)
        return r - DATA_FIRST_ROW

    items = [(i, row, validate.review_reason(row)) for i, row in enumerate(rows, 1)]
    n_all = fill_sheet(ws_data, items)
    n_review = sum(1 for _, _, m in items if m)
    n_unassigned = 0
    if ws_cd is not None:
        n_unassigned = fill_sheet(ws_cd, [(i, row, validate.review_reason(row)) for i, row in enumerate(unassigned, 1)])
        for i, row in enumerate(unassigned):
            cell = ws_cd.cell(DATA_FIRST_ROW + i, reason_column)
            set_text(cell, clean(' | '.join(dict.fromkeys([row.get('_ly_do_chua_dat', '')] + list(row.get('_issues', []))))))
            cell.font, cell.alignment = FONT, Alignment(wrap_text=True, vertical='top')

    _write_compare(wb, rows, stats, batch_id, n_all, n_review, n_unassigned)
    wb.save(out_path)
    return out_path, {'dong': n_all, 'du_CDIJ': n_all - n_review, 'can_bo_sung': n_review, 'chua_dat': n_unassigned, 'mau': info}


def _write_compare(wb, rows, stats, batch_id, n_all, n_review, n_unassigned):
    """Sheet DoiChieu (thêm vào cuối, không có trong mẫu): mỗi dòng BIEU 01 một dòng truy vết + file bỏ qua / dòng loại bỏ."""
    ws = wb.create_sheet(COMPARE_SHEET)
    vien = Side(style='thin')
    o_vien = Border(left=vien, right=vien, top=vien, bottom=vien)
    today = datetime.now()
    ws['A1'].value = f'ĐỐI CHIẾU KẾT QUẢ QUÉT OCR ({today.strftime("%d-%m-%Y")}, phiên {batch_id})'
    ws['A1'].font = Font(name='Times New Roman', size=14, bold=True)
    ws['A2'].value = (f'{stats.get("pdf_hop_le", 0)} PDF hợp lệ • {stats.get("pdf_bo_qua", 0)} bỏ qua • {stats.get("pdf_loi", 0)} lỗi • '
                      f'{stats.get("ho_so", 0)} hồ sơ • {n_all} dòng người–thửa đạt chuẩn ở {SHEET_DATA} ({n_all - n_review} hoàn chỉnh; '
                      f'{n_review} cần bổ sung, tô vàng)'
                      + (f' • {n_unassigned} dòng chưa đạt chuẩn ở sheet "{UNASSIGNED_SHEET}", không có trong {SHEET_DATA}' if n_unassigned else '') + '. '
                      f'Mã xã (cột B): {", ".join(sorted({str(r.get("B")) for r in rows if r.get("B")})) or "chưa tra được"}. '
                      'Hoàn chỉnh = đủ C, D, I, J, có địa chỉ thửa, bộ loại đất–diện tích đủ đôi; không xác nhận nội dung đúng pháp lý.')
    ws['A3'].value = ('Mỗi người có tên trên GCN một dòng × mỗi thửa. Diện tích thửa lặp theo người, không cộng tổng diện tích theo số dòng. '
                      'Giữ công thức của mẫu (Y, AC, AD, AH, AI, AM, AN, AX, BA, BC, BD, BG, BI, BJ); BC/BD chỉ có khi I là CCCD 12 số. '
                      'Dữ liệu OCR chỉ nhập sau khi người kiểm đối chiếu ảnh.')
    for c in ('A2', 'A3'):
        ws[c].font = FONT
    for col, (name, rong) in enumerate(zip(COMPARE_HEADERS, COMPARE_WIDTH), 1):
        cell = ws.cell(COMPARE_FIRST_ROW - 1, col)
        cell.value = name
        cell.font = Font(name='Times New Roman', size=12, bold=True)
        cell.alignment = Alignment(wrap_text=True, vertical='center', horizontal='center')
        cell.border = o_vien
        ws.column_dimensions[get_column_letter(col)].width = rong
    r = COMPARE_FIRST_ROW
    for i, row in enumerate(rows, 1):
        values = [i, row.get('_ma_ho_so', ''), row.get('H', ''), row.get('I', ''), date_text(row.get('J')), date_text(row.get('D')),
                  f"{row.get('T', '')} / {row.get('U', '')}".strip(' /'), row.get('AA', ''), row.get('_file_gcn', ''),
                  row.get('_file_gt', ''), row.get('_so_trang', ''), '; '.join(validate.review_reason(row)) or row.get('_phan_loai', ''),
                  ' | '.join(dict.fromkeys(row.get('_issues', []))) or 'Không có vấn đề tự phát hiện; vẫn cần đối chiếu ảnh.',
                  row.get('_thoi_han', '') or 'Không đọc được']
        for col, v in enumerate(values, 1):
            cell = ws.cell(r, col)
            if col == 8 and v not in ('', None):
                _set_value(cell, 'AA', v)
            else:
                set_text(cell, clean(v) if v not in ('', None) else None)
                if col in (2, 4, 5, 6):
                    cell.number_format = '@'
            cell.font, cell.border = FONT, o_vien
            cell.alignment = Alignment(wrap_text=True, vertical='top')
        r += 1
    # File bỏ qua / dòng loại bỏ khi rà soát: STT trống
    for sk in stats.get('bo_qua', []):
        set_text(ws.cell(r, 2), clean(sk.get('ma_ho_so', '')))
        set_text(ws.cell(r, 9), clean(sk.get('ten_file', '')) if sk.get('loai') == 'GCN' else '')
        set_text(ws.cell(r, 10), clean(sk.get('ten_file', '')) if sk.get('loai') != 'GCN' else '')
        ws.cell(r, 12).value = 'Bỏ qua / lỗi'
        set_text(ws.cell(r, 13), clean(sk.get('ly_do', '')))
        for col in range(1, len(COMPARE_HEADERS) + 1):
            ws.cell(r, col).font = FONT
            ws.cell(r, col).border = o_vien
            ws.cell(r, col).alignment = Alignment(wrap_text=True, vertical='top')
        r += 1
    ws.freeze_panes = f'A{COMPARE_FIRST_ROW}'


# ----------------------------------------------------------------------------
# Tính lại và kiểm bằng LibreOffice (trên bản sao)
# ----------------------------------------------------------------------------
def recalc_check(report_path, expected_rows, log_dir):
    """
    Chuyển bản sao qua LibreOffice headless để tính công thức, rồi đọc cached values của BIEU 01:
    - không có #REF!/#VALUE!/#NAME?/#DIV/0!
    - Y = AA+AF+AK, AX tên file theo C, BC = I khi I là CCCD 12 số (trống khi không), BG có khi có ngày cấp
    - số dòng đúng, cột B là mã xã dạng chữ; bản openpyxl còn sheet danh mục, danh sách chọn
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
        cmd = excel_io.soffice_command('--convert-to', 'xlsx', '--outdir', str(outdir), str(src))
        conv = outdir / 'in.xlsx'
        try:
            for _ in range(2):                # thoát không ra file → chạy lại một lần: hồ sơ mới ở đường dẫn dài (excel_io, RV-3)
                proc = excel_io._run_has_ceiling(cmd, 600)     # trần cứng giết cả cây soffice (Kiểm #728)
                if proc.returncode == 0 or conv.exists():
                    break
        except Exception as e:  # noqa: BLE001
            result['loi'].append(f'LibreOffice lỗi: {e}')
            return result
        if not conv.exists():
            result['loi'].append('LibreOffice không tạo file — chạy lại Bước 5; còn lỗi thì kết thúc soffice.exe / soffice.bin còn chạy '
                                 f'trong Task Manager rồi chạy lại. Chi tiết: {excel_io.reason_soffice(proc)}')
            return result
        keep = log_dir / f'{Path(report_path).stem}_recalc_check.xlsx'
        shutil.copy2(conv, keep)
        result['ban_tinh_lai'] = str(keep)
        error, check = _verify_recalc(conv, report_path, expected_rows)
    result['loi'] += error
    result['kiem'] += check
    result['dat'] = not result['loi']
    return result


@loi_rust.choose_read('kiem_tinh_lai_5')
def _verify_recalc(conv, report_path, expected_rows):
    """Phần kiểm của recalc_check: bản LibreOffice đã tính lại + báo cáo gốc → ([lỗi], [dòng kiểm])."""
    result = {'loi': [], 'kiem': []}
    wb = openpyxl.load_workbook(conv, data_only=True)
    wb_f = openpyxl.load_workbook(report_path)
    ws = wb[SHEET_DATA]
    for row in ws.iter_rows(min_row=DATA_FIRST_ROW):
        for c in row:
            if isinstance(c.value, str) and c.value.startswith('#'):
                result['loi'].append(f'{SHEET_DATA}!{c.coordinate} = {c.value}')
    wf = wb_f[SHEET_DATA]
    n = 0
    for r in range(DATA_FIRST_ROW, ws.max_row + 1):
        if ws[f'A{r}'].value in (None, ''):
            continue
        n += 1
        aa, af, ak = (ws[f'{c}{r}'].value or 0 for c in ('AA', 'AF', 'AK'))
        y = ws[f'Y{r}'].value
        try:
            if y is not None and abs(float(y) - (float(aa) + float(af) + float(ak))) > 0.01:
                result['loi'].append(f'{SHEET_DATA}!Y{r}={y} ≠ AA+AF+AK={aa}+{af}+{ak}')
        except (TypeError, ValueError):
            result['loi'].append(f'{SHEET_DATA}!Y{r}={y!r}: diện tích AA/AF/AK không phải số')
        c_val, ax = ws[f'C{r}'].value, ws[f'AX{r}'].value
        if c_val and ax != f'{c_val}-GCN.pdf, {c_val}-GT.pdf':
            result['loi'].append(f'{SHEET_DATA}!AX{r}={ax!r} không theo C={c_val!r}')
        i_val = str(ws[f'I{r}'].value or '')
        bc = str(ws[f'BC{r}'].value or '')
        if (bc != i_val) if validate.is_cccd(i_val) else bc:
            result['loi'].append(f'{SHEET_DATA}!BC{r}={bc!r} sai: BC = I khi I là CCCD 12 số, trống khi không (I={i_val!r})')
        side = [c for c in FORMULA_COLUMNS if c not in CCCD_COLUMN and not str(wf[f'{c}{r}'].value or '').startswith('=')]
        if side:
            result['loi'].append(f'{SHEET_DATA}!dòng {r}: mất công thức của mẫu ở {", ".join(side)}')
        if validate.to_date(ws[f'D{r}'].value) and not ws[f'BG{r}'].value:
            result['loi'].append(f'{SHEET_DATA}!BG{r} trống dù có ngày cấp')
        b = ws[f'B{r}'].value
        if wf[f'B{r}'].number_format != '@' or (b not in (None, '') and not re.fullmatch(r'\d+', str(b))):
            result['loi'].append(f'{SHEET_DATA}!B{r} = {b!r} không phải mã xã dạng text')
    result['kiem'].append(f'{SHEET_DATA} {n} dòng (mong đợi {expected_rows})')
    if n != expected_rows:
        result['loi'].append(f'Số dòng không khớp: {SHEET_DATA} {n}, mong đợi {expected_rows}')
    # Cấu trúc sau khi ghi (bản openpyxl): sheet, danh sách chọn, external link
    for s in (HOW_TO_ENTER_SHEET, STATUS_SHEET):
        if s not in wb_f.sheetnames:
            result['loi'].append(f'Mất sheet {s}')
    if not wf.data_validations.dataValidation:
        result['loi'].append(f'Mất danh sách chọn (data validation) ở {SHEET_DATA}')
    result['kiem'].append(f'Danh sách chọn {SHEET_DATA}: {len(wf.data_validations.dataValidation)} vùng; '
                          f'external links: {len(wb_f._external_links)}')
    return result['loi'], result['kiem']
