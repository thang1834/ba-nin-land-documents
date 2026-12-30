"""
Bảng rà soát (ra_soat.xlsx): nơi người kiểm đối chiếu ảnh và SỬA trực tiếp giá trị trước khi xuất báo cáo.

- GĐ 4 ghi bảng với giá trị OCR; mỗi dòng người–thửa có "ID dòng" (mã hồ sơ#thứ tự) để truy về JSON.
- Người kiểm sửa ngay trong các cột dữ liệu, đặt "Trạng thái rà soát" = Đã kiểm / Loại bỏ, ghi "Ghi chú người kiểm".
  Có thể thêm dòng mới (ID để trống, điền Mã hồ sơ) cho người/thửa máy không đọc được.
- GĐ 5 đọc lại bảng: giá trị trong bảng là giá trị nhập; khác giá trị OCR thì ghi cũ → mới vào DoiChieu.
"""

import re
import threading
from copy import copy
import unicodedata
from datetime import date, datetime
from pathlib import Path

import openpyxl
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

import config
import loi_rust
from excel_io import set_text, text_row
from ocr.extract import fold
from ocr.validate import REL_ID_DOC_OTHER_PERSON, TRANSFER_RE, required_columns, to_date

SHEET = 'Rà soát'
STATUS_PENDING = 'Chưa kiểm'
STATUS_DONE = 'Đã kiểm'
STATUS_REJECTED = 'Loại bỏ'
STATUSES = [STATUS_PENDING, STATUS_DONE, STATUS_REJECTED]

META_COLUMNS = ['ID dòng', 'Mã hồ sơ', 'Trạng thái rà soát', 'Ghi chú người kiểm', 'Phân loại C,D,I,J (OCR)',
                'Quan hệ theo tài liệu', 'Vấn đề tự phát hiện', 'File GCN', 'File GT', 'Trang GCN / GT']
# Cột dữ liệu đúng chữ cột của báo cáo → tiêu đề hiển thị
DATA_COLUMNS = [
    ('C', 'Số phát hành GCN'), ('D', 'Ngày cấp GCN'), ('E', 'Số vào sổ GCN'),
    ('H', 'Họ và tên'), ('I', 'Số định danh / CCCD'), ('J', 'Ngày sinh'), ('K', 'Giới tính'), ('L', 'Địa chỉ thường trú'),
    ('M', 'Pháp nhân trên GCN'), ('N', 'Vai trò pháp nhân'),
    ('O', 'Tên người SD hiện tại'), ('P', 'CCCD người SD hiện tại'), ('Q', 'Địa chỉ người SD hiện tại (2 cấp)'), ('R', 'Lý do thay đổi'),
    ('T', 'Số tờ ghi trên GCN'), ('U', 'Số thửa ghi trên GCN'), ('V', 'Số tờ BĐĐC'), ('W', 'Số thửa BĐĐC'),
    ('X', 'Địa chỉ thửa đất'), ('Z', 'Loại đất 1'), ('AA', 'Diện tích 1'), ('AB', 'Nguồn gốc 1'),
    ('AE', 'Loại đất 2'), ('AF', 'Diện tích 2'), ('AG', 'Nguồn gốc 2'),
    ('AJ', 'Loại đất 3'), ('AK', 'Diện tích 3'), ('AL', 'Nguồn gốc 3'), ('AY', 'Phân loại thửa đất'),
    ('AZ', 'Số CMND trên GCN'),
    ('_thoi_han', 'Thời hạn trên GCN (ghi chú, không vào báo cáo)'),
]
DATE_COLS = {'D', 'J'}
# J (ngày sinh) nhập tự do trên form Rà soát (10/11/2026, người dùng yêu cầu): ngoài ngày đủ và năm trơn, chữ khác cũng được GIỮ trong
# bảng (D: chữ không phải ngày vẫn bỏ như trước)
FREE_DATE_COLUMNS = 'J'
NUM_COLS = {'AA', 'AF', 'AK'}
TEXT_COLS = {'C', 'E', 'I', 'P', 'T', 'U', 'V', 'W', 'AZ'}
YELLOW = PatternFill('solid', fgColor='FFFFFF00')
# Màu cả hàng (nhạt hơn ô vàng FFFF00 để read_review vẫn nhận đúng ô vàng): đỏ = thiếu/không quét được GCN hoặc GT,
# xanh lục = GCN/GT không khớp nhau (tên/số giấy tờ) hoặc có chuyển nhượng/thừa kế/tặng cho,
# vàng nhạt = quét được nhưng thiếu trường quan trọng, đọc mờ hoặc chữ viết tay không chắc
ROW_RED = PatternFill('solid', fgColor='FFFFC7CE')
ROW_GREEN = PatternFill('solid', fgColor='FFC6EFCE')
ROW_YELLOW = PatternFill('solid', fgColor='FFFFEB9C')
KEY_COLS = ('C', 'D', 'H', 'I', 'J', 'T', 'U', 'AA')
REL_RED = ('Trên GCN, thiếu GT', 'Không đọc được người nào', 'Thẻ không đọc được số định danh')
REL_GREEN = ('Chủ trên GCN (', 'Chỉ có GT, chưa thấy tên trên GCN', 'Đơn ĐKĐĐ và thẻ CCCD lệch',   # ocr/don_dkdd.REL_MISMATCH
            REL_ID_DOC_OTHER_PERSON)                                                           # GT là người khác → O/P/Q
OTHER_NUMBER_RE = re.compile(r'Số giấy tờ trên GCN \((\d+)\) khác GT \((\d+)\)')
YELLOW_ISSUE = ('mờ', 'viết tay', 'không đọc được', 'hai lượt đọc', 'không chuẩn hóa', 'không đủ ngày', 'suy ra từ dòng thôn')
HEAD_META = PatternFill('solid', fgColor='D6E4F0')
HEAD_DATA = PatternFill('solid', fgColor='FFF2CC')
GUIDE = [
    'Cột xanh: thông tin nhận dạng dòng và cảnh báo tự động — không sửa (trừ Trạng thái và Ghi chú người kiểm).',
    'Cột vàng: giá trị máy đọc. Đối chiếu với ảnh trang trong ho_so/<Mã hồ sơ>/ (file, trang ghi ở cột File / Trang) và SỬA TRỰC TIẾP vào ô.',
    'Hàng tô đỏ: hồ sơ thiếu GCN/GT, trang chưa OCR được, người không có thẻ GT, hoặc không đọc được thông tin nào của GCN/GT.',
    'Hàng tô xanh lục: GCN và GT không khớp (tên, số giấy tờ cùng loại) hoặc có chuyển nhượng / thừa kế / tặng cho.',
    'Hàng tô vàng nhạt: đã quét được nhưng thiếu trường quan trọng, đọc mờ hoặc chữ viết tay không chắc — xem cột Vấn đề.',
    'Ô tô vàng: trống hoặc đọc mờ. Dòng không có căn cứ (thẻ rác, trang trắng) → Trạng thái = Loại bỏ.',
    'Trạng thái rà soát: Chưa kiểm (mặc định) / Đã kiểm / Loại bỏ. GĐ 5 chỉ xuất bình thường khi mọi dòng đã kiểm.',
    'Thêm dòng mới cho người/thửa máy không đọc được: để trống ID dòng, điền Mã hồ sơ và các cột dữ liệu, đặt Đã kiểm.',
    'Ngày nhập dạng ngày đầy đủ dd/mm/yyyy; J (ngày sinh) chỉ có năm thì ghi năm (1965), chữ khác được giữ nguyên nhưng tính là chưa '
    'đủ ngày. Số định danh/mã là chữ (giữ 0 đầu); I: gõ số CCCD, người đã chết ghi Chết.',
    'Ký hiệu đất cũ trên GCN (T, Vườn, RT.S, Lúa, Màu, Ao) đã tự quy đổi sang mã hiện hành (ONT, CLN, RSX, LUC, HNK, NTS): '
    'ô Loại đất tô vàng kèm ghi chú ở cột Vấn đề — đối chiếu ảnh, sửa nếu sai (ví dụ Lúa là LUK).',
    'H = tên trên GCN (tên đã đính chính nếu trang Những thay đổi có đính chính). I/J: thẻ GT cùng tên với H → CCCD 12 số / ngày sinh '
    'trên GT; không có → số giấy tờ / năm sinh trên GCN; không có → để trống. K theo danh xưng GCN (Ông = Nam, Bà = Nữ); L = địa chỉ '
    'thường trú ghi trên GCN. M/N theo dòng tên chủ trên GCN (Hộ gia đình: Chủ hộ, Vợ/Chồng, Thành viên; Cá nhân; Vợ chồng).',
    'Trang Những thay đổi có chuyển nhượng / tặng cho / thừa kế / phân chia…: H–N là NGƯỜI NHẬN ở lần thay đổi cuối (tên, số giấy tờ, năm '
    'sinh, danh xưng, địa chỉ ghi trong dòng thay đổi; I/J theo thẻ GT cùng tên nếu có), chủ cũ không lập dòng (tên ở cột Vấn đề). '
    'Chỉ chuyển một phần thửa (giảm diện tích / phần còn lại) thì giữ chủ ở trang cấp. Có chuyển quyền thì O/P/Q/R máy để trống.',
    'Không có chuyển quyền mà thẻ GT là của người khác (không thẻ nào khớp chủ trên GCN): H–N theo GCN, O/P/Q là người trên thẻ GT '
    '(tên, số CCCD, nơi thường trú đổi sang 2 cấp — không đổi được thì giữ như thẻ, ô Q tô vàng); nhiều chủ / nhiều thẻ ghép theo thứ '
    'tự, thẻ thừa ghi ở cột Vấn đề. R máy để trống.',
    'T/U theo GCN ("—", "0", "00", tên thôn, "Mảnh trích đo" → để trống); V quy đổi từ T theo bảng của xã, W = U. X giữ địa chỉ như GCN. '
    'AB/AG/AL tính theo sổ đỏ (cấp trước 10/12/2009) / sổ hồng và loại đất ở — màu bìa khác thì sửa. AZ = số CMND ghi trên GCN.',
    'Mỗi người trên GCN một dòng × mỗi thửa (GCN đã chuyển quyền: mỗi người nhận một dòng × mỗi thửa); lặp thông tin thửa, không cộng '
    'diện tích.',
    'GĐ 5 sẽ ghi vào DoiChieu mọi ô người kiểm sửa khác giá trị máy đọc (cũ → mới) cùng Ghi chú người kiểm.',
]


SKIPPED_TAB, DOSSIER_TAB, GUIDE_TAB = 'File bỏ qua - cảnh báo', 'Hồ sơ', 'HƯỚNG DẪN'
SKIP_COLUMNS = ['Mã hồ sơ', 'Tên file', 'Trạng thái', 'Lý do', 'Cảnh báo']
SKIP_KEY = ('ma_ho_so', 'ten_file', 'trang_thai', 'ly_do', 'canh_bao')


def clean(v):
    """Chuỗi OCR/lớp chữ PDF có thể lẫn ký tự điều khiển → openpyxl từ chối cả file (IllegalCharacterError); bỏ chúng đi."""
    return ILLEGAL_CHARACTERS_RE.sub('', v) if isinstance(v, str) else v


def deep_clean(obj):
    """Bỏ ký tự điều khiển trong mọi chuỗi của cấu trúc dict/list (JSON hồ sơ) — để JSON, bảng rà soát và báo cáo cùng một giá trị."""
    if isinstance(obj, str):
        return clean(obj)
    if isinstance(obj, list):
        return [deep_clean(x) for x in obj]
    if isinstance(obj, tuple):
        return tuple(deep_clean(x) for x in obj)
    if isinstance(obj, dict):
        return {k: deep_clean(v) for k, v in obj.items()}
    return obj


_clean = clean


def birth_year(v):
    """Ô ngày chỉ có năm ("1965" — J theo GCN chỉ ghi năm sinh, chốt 03/11/2026) → chuỗi năm; không phải → ''."""
    if isinstance(v, (int, float)) and not isinstance(v, bool) and float(v).is_integer() and 1800 <= v <= 2100:
        return str(int(v))
    s = str(v).strip() if isinstance(v, str) else ''
    return s if re.fullmatch(r'(18|19|20)\d\d', s) else ''

def _cell_value(col, v):
    if v in ('', None):
        return None
    if col in DATE_COLS:
        if isinstance(v, date):
            return datetime(v.year, v.month, v.day)
        return birth_year(v) or (_text(v) if col == FREE_DATE_COLUMNS else '') or None
    if col in NUM_COLS:
        try:
            return float(v)
        except (TypeError, ValueError):
            return None
    return str(v)


def _key_cols(r):
    """Cột quan trọng của dòng: dòng đơn ĐKĐĐ không có ngày cấp D (ocr/don_dkdd, 05/11/2026)."""
    from ocr import don_dkdd
    return tuple(c for c in KEY_COLS if c != 'D') if don_dkdd.is_ddk_row(r) else KEY_COLS


def yellow_cell(r):
    """Cột dữ liệu tô vàng của một dòng Bước 4: trống ở cột quan trọng, độ tin cậy thấp, thiếu C/D/I/J (dòng đơn ĐKĐĐ: C/I/J/T/U —
    validate.required_columns) (chung xlsx và Sheet)."""
    missing = {k for k in required_columns(r) if r.get(k) in ('', None)
               or (k == 'J' and not isinstance(r[k], date))}        # J chỉ có năm sinh cũng tô vàng (chưa đủ ngày)
    return [c for c, _ in DATA_COLUMNS if (_cell_value(c, r.get(c)) is None and c in _key_cols(r)) or _low_conf(r, c) or c in missing]


def _low_conf(r, c):
    src = (r.get('_fields_src') or {}).get(c)
    return bool(src and src.get('conf') is not None and src['conf'] < 70)


def _mismatch_or_transfer(r):
    """GCN/GT lệch tên hoặc số giấy tờ cùng loại (CMND 9 số trên GCN, CCCD 12 số trên GT là đổi giấy tờ, không tính),
    hoặc GCN có biến động/nguồn gốc chuyển nhượng, thừa kế, tặng cho."""
    rel = r.get('_rel') or ''
    if rel.startswith(REL_GREEN) or 'số gần giống' in rel:
        return True
    for i in r.get('_issues', []):
        m = OTHER_NUMBER_RE.search(i)
        if m and len(m.group(1)) == len(m.group(2)) or 'số giấy tờ ở phần biến động' in i or TRANSFER_RE.search(fold(i)):
            return True
    return bool(TRANSFER_RE.search(fold(str(r.get('AB') or ''))))


def warning_level(r):
    """'do' / 'xanh' / 'vang' / '' cho cả hàng rà soát (ưu tiên theo thứ tự đó).
    Đỏ: hồ sơ không có GCN hoặc GT, có trang chưa OCR xong, người không có thẻ GT / thẻ không đọc được số, hoặc quét được
    trang nhưng không ra thông tin nào (GCN trống cả C, T, U; người trống cả H, I, J).
    Xanh: GCN/GT không khớp hoặc có chuyển quyền (_khong_khop_hoac_chuyen_quyen).
    Vàng: thiếu một trường quan trọng (KEY_COLS), ô độ tin cậy thấp, hoặc vấn đề tự phát hiện nói đọc mờ / viết tay.
    Dòng đơn ĐKĐĐ: không xét D; '_file_gcn' là file đơn; đơn và thẻ CCCD lệch tên / số → xanh (REL_XANH)."""
    empty = {c for c in _key_cols(r) if r.get(c) in ('', None)}
    rel = r.get('_rel') or ''
    if (r.get('_phan_loai') == 'Chưa OCR xong' or not r.get('_file_gcn') or not r.get('_file_gt')
            or rel.startswith(REL_RED) or {'C', 'T', 'U'} <= empty or {'H', 'I', 'J'} <= empty):
        return 'do'
    if _mismatch_or_transfer(r):
        return 'xanh'
    if empty or any(_low_conf(r, c) for c, _ in DATA_COLUMNS) \
            or any(k in i for i in r.get('_issues', []) for k in YELLOW_ISSUE):
        return 'vang'
    return ''


@loi_rust.choose_edit('tao_ra_soat')
def write_review(path, rows, skipped, dossier_counts):
    """rows: dict theo chữ cột + khóa '_...' (từ validate.build_rows, đã có '_id')."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = SHEET
    headers = META_COLUMNS + [f'{c} · {name}' if not c.startswith('_') else name for c, name in DATA_COLUMNS]
    ws.append(headers)
    for i, h in enumerate(headers, 1):
        cell = ws.cell(1, i)
        cell.font = Font(bold=True)
        cell.fill = HEAD_META if i <= len(META_COLUMNS) else HEAD_DATA
        cell.alignment = Alignment(wrap_text=True, vertical='center', horizontal='center')
        ws.column_dimensions[get_column_letter(i)].width = 18
    ws.row_dimensions[1].height = 45
    for r in rows:
        yellow = set(yellow_cell(r))
        values = [r.get('_id', ''), r.get('_ma_ho_so', ''), STATUS_PENDING, '', r.get('_phan_loai', ''), r.get('_rel', ''),
                  ' | '.join(dict.fromkeys(r.get('_issues', []))), r.get('_file_gcn', ''), r.get('_file_gt', ''), r.get('_so_trang', '')]
        values += [_cell_value(c, r.get(c)) for c, _ in DATA_COLUMNS]
        ws.append(text_row(ws, [_clean(v) for v in values]))
        row_no = ws.max_row
        row_fill = {'do': ROW_RED, 'xanh': ROW_GREEN, 'vang': ROW_YELLOW}.get(warning_level(r))
        if row_fill:
            for j in range(1, len(headers) + 1):
                ws.cell(row_no, j).fill = row_fill
        for j, (c, _) in enumerate(DATA_COLUMNS, len(META_COLUMNS) + 1):
            cell = ws.cell(row_no, j)
            if c in DATE_COLS:
                cell.number_format = 'dd/mm/yyyy'
            elif c in TEXT_COLS:
                cell.number_format = '@'
            elif c in NUM_COLS:
                cell.number_format = '0.0'
            if c in yellow:
                cell.fill = YELLOW
    last = max(2, ws.max_row + 200)      # chừa chỗ cho dòng thêm tay
    dv = DataValidation(type='list', formula1='"' + ','.join(STATUSES) + '"', allow_blank=False)
    dv.error, dv.showErrorMessage = 'Chọn Chưa kiểm / Đã kiểm / Loại bỏ', True
    ws.add_data_validation(dv)
    dv.add(f'C2:C{last}')
    ws.column_dimensions['D'].width = 30
    ws.column_dimensions['G'].width = 60
    ws.freeze_panes = 'E2'
    ws.auto_filter.ref = f'A1:{get_column_letter(len(headers))}{max(2, ws.max_row)}'

    ws2 = wb.create_sheet(SKIPPED_TAB)
    ws2.append(SKIP_COLUMNS)
    for s in skipped:
        ws2.append(text_row(ws2, [_clean(s.get(k, '')) for k in SKIP_KEY]))
    ws3 = wb.create_sheet(DOSSIER_TAB)
    ws3.append(['Mã hồ sơ', 'GCN', 'GT'])
    for code, (n_gcn, id_doc_count) in dossier_counts.items():
        ws3.append(text_row(ws3, [code, n_gcn, id_doc_count]))
    ws4 = wb.create_sheet(GUIDE_TAB)
    for line in GUIDE:
        ws4.append([line])
    ws4.column_dimensions['A'].width = 130
    _save_via_temp(wb, path)


def _open_for_write(path):
    """openpyxl.load_workbook để sửa rồi ghi lại, ô công thức của tab Rà soát (người kiểm gõ '=B2' bằng Excel / LibreOffice) đổi thành
    giá trị đang hiện: openpyxl ghi lại công thức mà không giữ giá trị tính sẵn → lần đọc sau (data_only) ô thành trống (02/11/2026).
    Công thức chưa có giá trị tính sẵn mà chỉ trỏ một ô ('=B59', '=$B$59') thì lấy giá trị ô đó."""
    wb = openpyxl.load_workbook(path)
    if SHEET not in wb.sheetnames:
        return wb
    ws = wb[SHEET]
    formula = [c for row in ws.iter_rows(min_row=2) for c in row if c.data_type == 'f']
    if formula:
        id_doc_sheet = openpyxl.load_workbook(path, data_only=True)[SHEET]
        for c in formula:
            v = id_doc_sheet[c.coordinate].value
            if v is None and (m := re.fullmatch(r'=\$?([A-Z]{1,3})\$?(\d+)', str(c.value).strip())):
                v = id_doc_sheet[f'{m[1]}{m[2]}'].value
            set_text(c, v)
    return wb


def _save_via_temp(wb, path):
    """Lưu workbook qua tên tạm riêng rồi os.replace (như update_review): Bước 4 bị Dừng / mất điện giữa lúc lưu thì bảng cũ còn
    nguyên hoặc chưa có, không để lại ra_soat.xlsx cụt. Tên tạm '<stem>.….tmp' không trùng mẫu 'ra_soat*.xlsx' của list_ra_soat."""
    import os
    import tempfile
    path = Path(path)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f'{path.stem}.', suffix='.tmp')
    os.close(fd)
    try:
        wb.save(tmp)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def _text(v):
    """Ô chữ đọc từ bảng xlsx (biên đọc): NFC + bỏ khoảng trắng hai đầu; None → ''. Người kiểm gõ dấu tổ hợp trong Excel (trạng thái
    "Đã kiểm", tên) vẫn khớp hằng số và giá trị máy đọc."""
    return '' if v is None else unicodedata.normalize('NFC', str(v)).strip()


def _norm_read(col, v):
    if v is None:
        return ''
    if col in DATE_COLS:
        if isinstance(v, datetime):
            return v.date()
        if isinstance(v, date):
            return v
        if col == FREE_DATE_COLUMNS:   # J: năm giữ năm; chữ là ngày đủ (gõ trong Excel, ô dạng chữ) → date; chữ khác giữ nguyên
            return birth_year(v) or to_date(v) or _text(v)
        return birth_year(v)          # D: chỉ có năm giữ năm; chuỗi ngày không đầy đủ khác: để trống, người kiểm ghi chú
    if col in NUM_COLS:
        try:
            return float(v)
        except (TypeError, ValueError):
            return ''
    s = _text(v)
    if col in TEXT_COLS and s.endswith('.0') and s[:-2].isdigit():
        s = s[:-2]
    return s


def data_header(c, name):
    """Tiêu đề cột dữ liệu trong bảng: 'C · Số phát hành GCN'; cột nội bộ ('_thoi_han') chỉ ghi tên."""
    return f'{c} · {name}' if not c.startswith('_') else name


def _header_map(ws):
    """{tiêu đề: chỉ số cột 1-based} của dòng 1 (tiêu đề NFC)."""
    return {_text(c.value): i for i, c in enumerate(ws[1], 1) if c.value not in (None, '')}


def _number_format(c):
    return 'dd/mm/yyyy' if c in DATE_COLS else '@' if c in TEXT_COLS else '0.0' if c in NUM_COLS else None


@loi_rust.choose_read('doc_ra_soat')
def read_review(path, full=False):
    """→ danh sách dict: {'_id', '_ma_ho_so', '_trang_thai', '_ghi_chu_kiem', <cột dữ liệu>...} theo thứ tự bảng.
    full=True (giao diện web) thêm: '_row' (dòng Excel), '_phan_loai', '_rel', '_issues', '_file_gcn', '_file_gt',
    '_so_trang', '_yellow' (tập cột đang tô vàng). GĐ 5 dùng dạng mặc định, không đổi hành vi. File hỏng (cụt, ghi dở, không phải
    xlsx) → SystemExit '✗ Không đọc được bảng rà soát …' kèm cách dựng lại (Bước 5 in ra, trang Rà soát hiện st.error)."""
    import zipfile
    from openpyxl.utils.exceptions import InvalidFileException
    try:
        wb = openpyxl.load_workbook(path, data_only=True)
    except (zipfile.BadZipFile, KeyError, InvalidFileException) as e:
        raise SystemExit(f'✗ Không đọc được bảng rà soát {path} ({type(e).__name__}: {e}) — file hỏng hoặc ghi dở (Bước 4 bị Dừng giữa '
                         'lúc lưu?): lấy bản sao lưu trong log/sao_luu_ra_soat/ của phiên (nếu có), hoặc đổi tên file hỏng rồi chạy Bước 4 chế độ '
                         '"Chỉ tạo lại bảng rà soát" (--chi-tao-ra-soat) để dựng lại') from e
    if SHEET not in wb.sheetnames:
        raise SystemExit(f'✗ {path} không có sheet "{SHEET}"')
    ws = wb[SHEET]
    hm = _header_map(ws)
    for need in ('ID dòng', 'Mã hồ sơ', 'Trạng thái rà soát'):
        if need not in hm:
            raise SystemExit(f'✗ Bảng rà soát thiếu cột "{need}"')
    data_idx = {c: hm[data_header(c, name)] for c, name in DATA_COLUMNS if data_header(c, name) in hm}
    meta = {'_phan_loai': 'Phân loại C,D,I,J (OCR)', '_rel': 'Quan hệ theo tài liệu', '_issues': 'Vấn đề tự phát hiện',
            '_file_gcn': 'File GCN', '_file_gt': 'File GT', '_so_trang': 'Trang GCN / GT'}
    out = []
    # iter_rows, không ws[r]: ws[r] tính lại max_column (quét mọi ô của sheet) ở MỖI dòng — bảng 1.500 dòng mất 6 giây thay vì 0,6
    for r, cells in enumerate(ws.iter_rows(min_row=2), 2):
        if all(c.value in (None, '') for c in cells):
            continue
        g = lambda i: cells[i - 1].value  # noqa: E731
        rec = {
            '_id': _text(g(hm['ID dòng'])),
            '_ma_ho_so': _text(g(hm['Mã hồ sơ'])),
            '_trang_thai': _text(g(hm['Trạng thái rà soát'])) or STATUS_PENDING,
            '_ghi_chu_kiem': _text(g(hm['Ghi chú người kiểm'])) if 'Ghi chú người kiểm' in hm else '',
        }
        for c, i in data_idx.items():
            rec[c] = _norm_read(c, g(i))
        if full:
            rec['_row'] = r
            for k, h in meta.items():
                rec[k] = _text(g(hm[h])) if h in hm else ''
            rec['_yellow'] = {c for c, i in data_idx.items()
                              if (cells[i - 1].fill is not None and cells[i - 1].fill.fgColor is not None
                                  and str(cells[i - 1].fill.fgColor.rgb).endswith('FFFF00'))}
        out.append(rec)
    return out


_WRITE_LOCK = threading.Lock()       # hai tab (hai yêu cầu song song trong cùng máy chủ giao diện) lưu cùng lúc: đọc-sửa-ghi lần lượt, không mất sửa


class ReviewChanged(RuntimeError):
    """update_review(mtime=…): bảng trên đĩa đã đổi (Excel, tab khác vừa lưu) sau khi trang nạp — không ghi."""


def update_review(path, changes, new_rows=(), backup_dir=None, mtime=None):
    """Ghi sửa đổi của người kiểm vào bảng đang có, giữ nguyên định dạng/dropdown/ô vàng.

    changes: {ID dòng: {'_trang_thai'|'_ghi_chu'|<chữ cột>: giá trị}} — tìm dòng theo ID (người dùng có thể đã sắp xếp
    trong Excel). new_rows: dict có '_ma_ho_so' + cột dữ liệu (+ '_trang_thai', '_ghi_chu'); ID sinh "<mã>#tay<n>".
    mtime: mtime của file lúc trang nạp — khác mtime hiện tại thì ném BangDaDoi, không ghi. Mọi lần ghi trong tiến trình đi lần
    lượt (khóa), qua tên tạm riêng mỗi lần rồi os.replace. Ném KeyError khi ID không có, PermissionError khi file đang mở.
    Trả (số dòng sửa, số dòng thêm)."""
    path = Path(path)
    with _WRITE_LOCK:                        # kiểm mtime trong khóa: lần lưu của tab khác vừa xong cũng bị thấy
        if mtime is not None and path.stat().st_mtime != mtime:
            raise ReviewChanged(f'{path.name} đã đổi sau khi nạp')
        return _write_review(path, changes, new_rows, backup_dir)


@loi_rust.choose_edit('sua_ra_soat')
def _write_review(path, changes, new_rows, backup_dir):
    """Thân update_review (chạy trong khóa ghi)."""
    import os
    import shutil
    import tempfile
    from datetime import datetime as _dt

    wb = _open_for_write(path)
    ws = wb[SHEET]
    hm = _header_map(ws)
    col_of = {'_trang_thai': hm['Trạng thái rà soát'], '_ghi_chu': hm['Ghi chú người kiểm']}
    col_of.update({c: hm[data_header(c, name)] for c, name in DATA_COLUMNS if data_header(c, name) in hm})
    # Bảng tạo trước 05/11/2026 chưa có cột mới của DATA_COLUMNS (AJ/AK/AL, AZ — cachnhap): có giá trị cần ghi thì thêm cột vào cuối
    # bảng (tiêu đề cùng kiểu cột dữ liệu), không bỏ lặng lẽ giá trị người kiểm nhập trên form
    need = {k for vals in [*changes.values(), *new_rows] for k, v in vals.items() if v not in ('', None)}
    template_cell = ws.cell(1, col_of['C']) if 'C' in col_of else None
    for c, name in DATA_COLUMNS:
        if c in need and c not in col_of and not c.startswith('_'):
            col_of[c] = ws.max_column + 1
            o = ws.cell(1, col_of[c])
            o.value = data_header(c, name)
            if template_cell is not None:
                o.font, o.fill, o.alignment, o.border = (copy(template_cell.font), copy(template_cell.fill), copy(template_cell.alignment), copy(template_cell.border))
    id_col = hm['ID dòng']
    rows_by_id = {}
    for r in range(2, ws.max_row + 1):
        v = ws.cell(r, id_col).value
        if v not in (None, ''):
            rows_by_id[_text(v)] = r
    for _id in changes:
        if _id not in rows_by_id:
            raise KeyError(f'Không có dòng ID "{_id}" trong {path.name}')

    def put(r, key, value):
        c = col_of.get(key)
        if c is None:
            return
        cell = ws.cell(r, c)
        set_text(cell, clean((None if value in ('', None) else str(value)) if key.startswith('_') else _cell_value(key, value)))
        fmt = _number_format(key)
        if fmt:
            cell.number_format = fmt

    for _id, vals in changes.items():
        r = rows_by_id[_id]
        for k, v in vals.items():
            put(r, k, v)
    n_add = 0
    for nr in new_rows:
        code = str(nr.get('_ma_ho_so') or '').strip()
        if not code:
            raise ValueError('Dòng thêm tay phải có Mã hồ sơ')
        # số lớn nhất + 1: đếm số dòng tay thì xóa tay1 (nút 🗑) xong thêm mới trùng ID tay2 còn lại
        n = max((int(m[1]) for k in rows_by_id if (m := re.fullmatch(re.escape(code) + r'#tay(\d+)', k))), default=0) + 1
        new_id = f'{code}#tay{n}'
        r = ws.max_row + 1
        set_text(ws.cell(r, id_col), new_id)
        set_text(ws.cell(r, hm['Mã hồ sơ']), code)
        if 'Quan hệ theo tài liệu' in hm:
            ws.cell(r, hm['Quan hệ theo tài liệu']).value = 'Dòng người kiểm thêm tay'
        for k in ('_file_gcn', '_file_gt'):            # ảnh hồ sơ của dòng tay (trang Rà soát hiện khung ảnh theo hai cột này)
            if nr.get(k) and _READ_META[k] in hm:
                set_text(ws.cell(r, hm[_READ_META[k]]), clean(str(nr[k])))
        put(r, '_trang_thai', nr.get('_trang_thai') or STATUS_DONE)
        put(r, '_ghi_chu', nr.get('_ghi_chu') or '')
        for c, _ in DATA_COLUMNS:
            if c in nr:
                put(r, c, nr[c])
        for c, _ in DATA_COLUMNS:
            fmt = _number_format(c)
            if fmt and c in col_of:
                ws.cell(r, col_of[c]).number_format = fmt
        rows_by_id[new_id] = r
        n_add += 1
        col_letter = get_column_letter(col_of['_trang_thai'])
        for dv in ws.data_validations.dataValidation:
            if col_letter in str(dv.sqref) and not dv.sqref.__contains__(f'{col_letter}{r}'):
                dv.add(f'{col_letter}{r}')
    if backup_dir:
        Path(backup_dir).mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, Path(backup_dir) / f'{path.parent.name}_{path.stem}_{_dt.now().strftime("%Y%m%d_%H%M%S_%f")}.xlsx')
        config.clean_backups(backup_dir)                      # giữ 30 bản gần nhất + mỗi ngày một bản, không để sao lưu phình vài GB/ngày (11/11/2026)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f'{path.stem}.', suffix='.tmp')     # không trùng 'ra_soat*.xlsx' của list_ra_soat
    os.close(fd)
    try:
        wb.save(tmp)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise
    return len(changes), n_add


def delete_review_row(path, row_id, backup_dir=None, mtime=None):
    """Xóa hẳn dòng ID `row_id` khỏi tab Rà soát của bảng xlsx (dòng thừa — nút 🗑 của trang Rà soát). Cùng khóa ghi, kiểm mtime
    (BangDaDoi), sao lưu và ghi qua tên tạm như update_review. → {tiêu đề: giá trị} của dòng vừa xóa. KeyError khi không có ID,
    ValueError khi ID có ở nhiều dòng (không đoán dòng nào thừa), PermissionError khi file đang mở."""
    path = Path(path)
    with _WRITE_LOCK:
        if mtime is not None and path.stat().st_mtime != mtime:
            raise ReviewChanged(f'{path.name} đã đổi sau khi nạp')
        return _delete_row(path, row_id, backup_dir)


@loi_rust.choose_edit('xoa_dong_ra_soat')
def _delete_row(path, row_id, backup_dir):
    """Thân xoa_dong_review (trong khóa ghi, đã kiểm mtime)."""
    import shutil
    from datetime import datetime as _dt
    wb = _open_for_write(path)
    ws = wb[SHEET]
    hm = _header_map(ws)
    row =[r for r in range(2, ws.max_row + 1) if _text(ws.cell(r, hm['ID dòng']).value) == row_id]
    if not row:
        raise KeyError(f'Không có dòng ID "{row_id}" trong {path.name}')
    if len(row) > 1:
        raise ValueError(f'ID "{row_id}" có ở {len(row)} dòng (dòng {", ".join(map(str, row))} của {path.name}) — xóa dòng thừa bằng '
                         'Excel')
    old = {name: ws.cell(row[0], c).value for name, c in hm.items()}
    ws.delete_rows(row[0])
    if backup_dir:
        Path(backup_dir).mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, Path(backup_dir) / f'{path.parent.name}_{path.stem}_{_dt.now().strftime("%Y%m%d_%H%M%S_%f")}.xlsx')
        config.clean_backups(backup_dir)                      # giữ 30 bản gần nhất + mỗi ngày một bản, không để sao lưu phình vài GB/ngày (11/11/2026)
    _save_via_temp(wb, path)
    return old


# ---------- OCR theo đơn vị (29/10/2026): nối dòng hồ sơ mới vào bảng đang rà soát ----------
def id_for_error(code):
    """ID dòng chờ của hồ sơ lỗi khi OCR ở phiên OCR theo đơn vị (4_ocr_processor._row_dossier_error): '<Mã>#0' — không trùng dòng máy
    đọc '<Mã>#1…' khi hồ sơ được OCR lại vào cùng phiên (phiên theo ngày vẫn '<Mã>#1', OCR lại bằng mã phiên mới)."""
    return f'{code}#0'


def code_with_machine_row(ids, min_row_fn=None):
    """Mã hồ sơ có ít nhất một dòng máy đọc ('<Mã>#<n>', n ≥ 1; không tính dòng chờ '#0' và dòng thêm tay '#tay<n>') trong các ID.
    tu: hàm mã → số n nhỏ nhất được tính (hồ sơ OCR lại vào cùng phiên: dòng của lần OCR trước, số nhỏ hơn ID đầu của JSON hiện hành,
    không tính — rà soát RV-4)."""
    return {m[1] for i in ids if (m := re.fullmatch(r'(.+)#([1-9]\d*)', str(i or ''))) and (min_row_fn is None or int(m[2]) >= min_row_fn(m[1]))}


def already_reviewed(status, note, value, machine=None):
    """Dòng bảng rà soát đã có người kiểm đụng tới: trạng thái khác "Chưa kiểm", có ghi chú người kiểm, hoặc (may: dòng máy đọc lúc OCR —
    JSON, ngày đã khôi phục) một ô dữ liệu khác giá trị máy đọc. gia_tri {chữ cột: giá trị} đọc như read_review (_norm_read); giá trị máy
    đọc so sau khi qua đúng đường ghi rồi đọc lại của bảng (_cell_value → sach → _norm_read), số so lệch < 1e-9. Hồ sơ OCR lại (RV-4):
    dòng cũ chưa ai đụng thì đặt Loại bỏ, đã đụng thì giữ. may None (không còn giá trị máy đọc cũ để so — lần OCR lại thứ hai trở đi,
    lần trước bị ngắt / nối bảng hỏng) → coi là đã rà soát: không đoán được người kiểm đã sửa ô chưa thì giữ (rà soát R4-1)."""
    if machine is None or (status or STATUS_PENDING) != STATUS_PENDING or note:
        return True
    for c, _ in DATA_COLUMNS:
        a, b = _norm_read(c, clean(_cell_value(c, machine.get(c)))), value.get(c, '')
        if a != b and not (isinstance(a, float) and isinstance(b, float) and abs(a - b) < 1e-9):
            return True
    return False


@loi_rust.choose_read('cac_id_ra_soat')
def review_ids(path):
    """ID dòng của bảng rà soát xlsx (chỉ đọc)."""
    wb = openpyxl.load_workbook(path, read_only=True)
    try:
        ws = wb[SHEET]
        row = ws.iter_rows(values_only=True)
        title = [_text(v) for v in next(row, ())]
        if 'ID dòng' not in title:
            return set()
        i = title.index('ID dòng')
        return {_text(r[i]) for r in row if i < len(r) and r[i] not in (None, '')}
    finally:
        wb.close()


def _xlsx_row(ws, r, hm):
    """Ghi một dòng Bước 4 (validate.build_rows) vào cuối sheet theo tiêu đề (hm: {tiêu đề: cột}), cùng màu hàng / ô vàng / định dạng số
    như write_review. → số dòng trên sheet."""
    row_no = ws.max_row + 1
    meta = {'ID dòng': r.get('_id', ''), 'Mã hồ sơ': r.get('_ma_ho_so', ''), 'Trạng thái rà soát': STATUS_PENDING,
            _READ_META['_phan_loai']: r.get('_phan_loai', ''), _READ_META['_rel']: r.get('_rel', ''),
            _READ_META['_issues']: ' | '.join(dict.fromkeys(r.get('_issues', []))), _READ_META['_file_gcn']: r.get('_file_gcn', ''),
            _READ_META['_file_gt']: r.get('_file_gt', ''), _READ_META['_so_trang']: r.get('_so_trang', '')}
    for name_2, v in meta.items():
        if name_2 in hm:
            set_text(ws.cell(row_no, hm[name_2]), _clean(v))
    yellow = set(yellow_cell(r))
    for c, name in DATA_COLUMNS:
        j = hm.get(data_header(c, name))
        if j is None:
            continue
        cell = ws.cell(row_no, j)
        set_text(cell, _clean(_cell_value(c, r.get(c))))
        fmt = _number_format(c)
        if fmt:
            cell.number_format = fmt
        if c in yellow:
            cell.fill = YELLOW
    row_fill = {'do': ROW_RED, 'xanh': ROW_GREEN, 'vang': ROW_YELLOW}.get(warning_level(r))
    if row_fill:
        for j in range(1, ws.max_column + 1):
            if ws.cell(row_no, j).fill != YELLOW:
                ws.cell(row_no, j).fill = row_fill
    return row_no


def _replace_xlsx_tab(wb, name, title, row):
    """Thay nội dung tab phụ (File bỏ qua, Hồ sơ) của bảng xlsx; chưa có thì tạo. → True khi nội dung đổi."""
    is_own_process = [list(title)] + [[_clean(v) for v in d] for d in row]
    if name in wb.sheetnames:
        ws = wb[name]
        old = [[v for v in r] for r in ws.iter_rows(values_only=True)]
        if [[('' if v is None else v) for v in r] for r in old] == [[('' if v is None else v) for v in r] for r in is_own_process]:
            return False
        ws.delete_rows(1, ws.max_row)
    else:
        ws = wb.create_sheet(name)
    for d in is_own_process:
        ws.append(text_row(ws, d))
    return True


def append_review(path, rows, skipped, dossier_counts, pending_removal=(), removal_note='', backup_dir=None, attempt=5, old_rows=None):
    """OCR theo đơn vị: nối dòng Bước 4 của hồ sơ mới vào cuối bảng rà soát xlsx ĐANG CÓ — giữ nguyên mọi dòng cũ, giá trị người kiểm
    đã sửa, trạng thái, định dạng; dòng có ID đã có thì bỏ (chạy lại không nhân dòng). cho_loai_bo: mã hồ sơ từng lỗi khi OCR, nay đã
    có kết quả (JSON) — dòng chờ '<Mã>#0' ("Chưa OCR xong") còn "Chưa kiểm" được đặt "Loại bỏ" kèm ghi_chu_loai_bo (dòng máy đọc mới nằm
    dưới). dong_cu {ID: dòng máy đọc cũ | None}: dòng máy đọc của lần OCR trước của hồ sơ đã OCR lại (RV-4) — chưa ai đụng (da_ra_soat)
    thì đặt "Loại bỏ" kèm ghi_chu_loai_bo, đã rà soát hoặc None (không còn giá trị máy đọc cũ để so — R4-1) thì giữ nguyên. Tab "File bỏ qua - cảnh báo" và "Hồ sơ" dựng lại theo manifest gộp (skipped, ho_so_counts như write_review).
    Sao lưu bảng cũ vào backup_dir (log/sao_luu_ra_soat) trước khi ghi; ghi qua tên tạm rồi os.replace; bảng đổi trên đĩa giữa lúc
    nối (trang Rà soát / Excel vừa lưu) thì đọc lại và nối lại, quá lan_thu lần → BangDaDoi. Không có gì đổi thì không ghi.
    → (số dòng thêm, số dòng đặt Loại bỏ, [ID dòng cũ của dong_cu đã rà soát nên giữ — trừ dòng đã "Loại bỏ"])."""
    path = Path(path)
    with _WRITE_LOCK:
        return _append(path, rows, skipped, dossier_counts, pending_removal, removal_note, backup_dir, attempt, old_rows)


@loi_rust.choose_edit('noi_ra_soat')
def _append(path, rows, skipped, dossier_counts, pending_removal, removal_note, backup_dir, attempt, old_rows):
    """Thân noi_review (trong khóa ghi)."""
    import os
    import shutil
    import tempfile
    from datetime import datetime as _dt
    for _ in range(attempt):
        mtime = path.stat().st_mtime
        wb = _open_for_write(path)
        ws = wb[SHEET]
        hm = _header_map(ws)
        id_col, st_col, gc_col = hm['ID dòng'], hm['Trạng thái rà soát'], hm['Ghi chú người kiểm']
        has = {}
        for r in range(2, ws.max_row + 1):
            v = ws.cell(r, id_col).value
            if v not in (None, ''):
                has[_text(v)] = r
        type_count = 0
        for code in pending_removal:
            r = has.get(id_for_error(code))
            if r and (_text(ws.cell(r, st_col).value) or STATUS_PENDING) == STATUS_PENDING:
                ws.cell(r, st_col).value = STATUS_REJECTED
                if not _text(ws.cell(r, gc_col).value):
                    set_text(ws.cell(r, gc_col), _clean(removal_note))
                type_count += 1
        giu = []
        for i, machine in (old_rows or {}).items():
            r = has.get(i)
            if not r:
                continue
            tt = _text(ws.cell(r, st_col).value) or STATUS_PENDING
            id_doc = {c: _norm_read(c, ws.cell(r, hm[data_header(c, n)]).value) for c, n in DATA_COLUMNS if data_header(c, n) in hm}
            if not already_reviewed(tt, _text(ws.cell(r, gc_col).value), id_doc, machine):
                ws.cell(r, st_col).value = STATUS_REJECTED
                set_text(ws.cell(r, gc_col), _clean(removal_note))
                type_count += 1
            elif tt != STATUS_REJECTED:
                giu.append(i)
        added_count = 0
        col_letter = get_column_letter(st_col)
        for d in rows:
            if not d.get('_id') or d['_id'] in has:
                continue
            r = _xlsx_row(ws, d, hm)
            has[d['_id']] = r
            added_count += 1
            for dv in ws.data_validations.dataValidation:
                if col_letter in str(dv.sqref) and not dv.sqref.__contains__(f'{col_letter}{r}'):
                    dv.add(f'{col_letter}{r}')
        if added_count:
            ws.auto_filter.ref = f'A1:{get_column_letter(ws.max_column)}{max(2, ws.max_row)}'
        change_tab = _replace_xlsx_tab(wb, SKIPPED_TAB, SKIP_COLUMNS, [[s.get(k, '') for k in SKIP_KEY] for s in skipped])
        change_tab = _replace_xlsx_tab(wb, DOSSIER_TAB, ['Mã hồ sơ', 'GCN', 'GT'],
                                 [[code, g, t] for code, (g, t) in dossier_counts.items()]) or change_tab
        if not (added_count or type_count or change_tab):
            return 0, 0, giu
        if backup_dir:
            Path(backup_dir).mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, Path(backup_dir) / f'{path.parent.name}_{path.stem}_{_dt.now().strftime("%Y%m%d_%H%M%S_%f")}.xlsx')
            config.clean_backups(backup_dir)                      # giữ 30 bản gần nhất + mỗi ngày một bản, không để sao lưu phình vài GB/ngày (11/11/2026)
        fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f'{path.stem}.', suffix='.tmp')
        os.close(fd)
        try:
            wb.save(tmp)
            if path.stat().st_mtime != mtime:          # trang Rà soát / Excel vừa lưu bảng: đọc lại, nối lại trên bản mới
                Path(tmp).unlink(missing_ok=True)
                continue
            os.replace(tmp, path)
        except BaseException:
            Path(tmp).unlink(missing_ok=True)
            raise
        return added_count, type_count, giu
    raise ReviewChanged(f'{path.name} đổi liên tục trong lúc nối dòng — đóng Excel / dừng lưu ở trang Rà soát rồi chạy lại')


_READ_META = {'_phan_loai': 'Phân loại C,D,I,J (OCR)', '_rel': 'Quan hệ theo tài liệu', '_issues': 'Vấn đề tự phát hiện',
             '_file_gcn': 'File GCN', '_file_gt': 'File GT', '_so_trang': 'Trang GCN / GT'}


def restore_dates(rows):
    """Dòng đọc lại từ JSON hồ sơ: cột ngày (D, J) là chuỗi ISO → date như lúc OCR (để ghi bảng / báo cáo đúng kiểu). Sửa tại chỗ."""
    for r in rows:
        for k in DATE_COLS:
            if isinstance(r.get(k), str) and len(r[k]) == 10:
                try:
                    r[k] = datetime.fromisoformat(r[k]).date()
                except ValueError:
                    pass
    return rows
