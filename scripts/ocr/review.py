"""
Bảng rà soát (ra_soat.xlsx): nơi người kiểm đối chiếu ảnh và SỬA trực tiếp giá trị trước khi xuất báo cáo.

- GĐ 4 ghi bảng với giá trị OCR; mỗi dòng người–thửa có "ID dòng" (mã hồ sơ#thứ tự) để truy về JSON.
- Người kiểm sửa ngay trong các cột dữ liệu, đặt "Trạng thái rà soát" = Đã kiểm / Loại bỏ, ghi "Ghi chú người kiểm".
  Có thể thêm dòng mới (ID để trống, điền Mã hồ sơ) cho người/thửa máy không đọc được.
- GĐ 5 đọc lại bảng: giá trị trong bảng là giá trị nhập; khác giá trị OCR thì ghi cũ → mới vào DoiChieu.

Chế độ kho Drive: bảng là Google Sheet cùng cột (tao_ra_soat_sheets / doc_ra_soat_sheets / sua_ra_soat_sheets, cuối file).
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
from ocr.extract import fold
from ocr.validate import REL_GT_NGUOI_KHAC, TRANSFER_RE, cot_bat_buoc, ngay

SHEET = 'Rà soát'
STATUS_CHUA = 'Chưa kiểm'
STATUS_DA = 'Đã kiểm'
STATUS_LOAI = 'Loại bỏ'
STATUSES = [STATUS_CHUA, STATUS_DA, STATUS_LOAI]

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
COT_NGAY_TU_DO = 'J'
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
REL_DO = ('Trên GCN, thiếu GT', 'Không đọc được người nào', 'Thẻ không đọc được số định danh')
REL_XANH = ('Chủ trên GCN (', 'Chỉ có GT, chưa thấy tên trên GCN', 'Đơn ĐKĐĐ và thẻ CCCD lệch',   # ocr/don_dkdd.REL_LECH
            REL_GT_NGUOI_KHAC)                                                           # GT là người khác → O/P/Q
SO_KHAC_RE = re.compile(r'Số giấy tờ trên GCN \((\d+)\) khác GT \((\d+)\)')
ISSUE_VANG = ('mờ', 'viết tay', 'không đọc được', 'hai lượt đọc', 'không chuẩn hóa', 'không đủ ngày', 'suy ra từ dòng thôn')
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


TAB_BO_QUA, TAB_HO_SO, TAB_HUONG_DAN = 'File bỏ qua - cảnh báo', 'Hồ sơ', 'HƯỚNG DẪN'
COT_BO_QUA = ['Mã hồ sơ', 'Tên file', 'Trạng thái', 'Lý do', 'Cảnh báo']
KHOA_BO_QUA = ('ma_ho_so', 'ten_file', 'trang_thai', 'ly_do', 'canh_bao')


def sach(v):
    """Chuỗi OCR/lớp chữ PDF có thể lẫn ký tự điều khiển → openpyxl từ chối cả file (IllegalCharacterError); bỏ chúng đi."""
    return ILLEGAL_CHARACTERS_RE.sub('', v) if isinstance(v, str) else v


def sach_sau(obj):
    """Bỏ ký tự điều khiển trong mọi chuỗi của cấu trúc dict/list (JSON hồ sơ) — để JSON, bảng rà soát và báo cáo cùng một giá trị."""
    if isinstance(obj, str):
        return sach(obj)
    if isinstance(obj, list):
        return [sach_sau(x) for x in obj]
    if isinstance(obj, tuple):
        return tuple(sach_sau(x) for x in obj)
    if isinstance(obj, dict):
        return {k: sach_sau(v) for k, v in obj.items()}
    return obj


_sach = sach


def nam_sinh(v):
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
        return nam_sinh(v) or (_chu(v) if col == COT_NGAY_TU_DO else '') or None
    if col in NUM_COLS:
        try:
            return float(v)
        except (TypeError, ValueError):
            return None
    return str(v)


def _key_cols(r):
    """Cột quan trọng của dòng: dòng đơn ĐKĐĐ không có ngày cấp D (ocr/don_dkdd, 05/11/2026)."""
    from ocr import don_dkdd
    return tuple(c for c in KEY_COLS if c != 'D') if don_dkdd.la_dong_ddk(r) else KEY_COLS


def o_vang(r):
    """Cột dữ liệu tô vàng của một dòng Bước 4: trống ở cột quan trọng, độ tin cậy thấp, thiếu C/D/I/J (dòng đơn ĐKĐĐ: C/I/J/T/U —
    validate.cot_bat_buoc) (chung xlsx và Sheet)."""
    missing = {k for k in cot_bat_buoc(r) if r.get(k) in ('', None)
               or (k == 'J' and not isinstance(r[k], date))}        # J chỉ có năm sinh cũng tô vàng (chưa đủ ngày)
    return [c for c, _ in DATA_COLUMNS if (_cell_value(c, r.get(c)) is None and c in _key_cols(r)) or _low_conf(r, c) or c in missing]


def _low_conf(r, c):
    src = (r.get('_fields_src') or {}).get(c)
    return bool(src and src.get('conf') is not None and src['conf'] < 70)


def _khong_khop_hoac_chuyen_quyen(r):
    """GCN/GT lệch tên hoặc số giấy tờ cùng loại (CMND 9 số trên GCN, CCCD 12 số trên GT là đổi giấy tờ, không tính),
    hoặc GCN có biến động/nguồn gốc chuyển nhượng, thừa kế, tặng cho."""
    rel = r.get('_rel') or ''
    if rel.startswith(REL_XANH) or 'số gần giống' in rel:
        return True
    for i in r.get('_issues', []):
        m = SO_KHAC_RE.search(i)
        if m and len(m.group(1)) == len(m.group(2)) or 'số giấy tờ ở phần biến động' in i or TRANSFER_RE.search(fold(i)):
            return True
    return bool(TRANSFER_RE.search(fold(str(r.get('AB') or ''))))


def muc_canh_bao(r):
    """'do' / 'xanh' / 'vang' / '' cho cả hàng rà soát (ưu tiên theo thứ tự đó).
    Đỏ: hồ sơ không có GCN hoặc GT, có trang chưa OCR xong, người không có thẻ GT / thẻ không đọc được số, hoặc quét được
    trang nhưng không ra thông tin nào (GCN trống cả C, T, U; người trống cả H, I, J).
    Xanh: GCN/GT không khớp hoặc có chuyển quyền (_khong_khop_hoac_chuyen_quyen).
    Vàng: thiếu một trường quan trọng (KEY_COLS), ô độ tin cậy thấp, hoặc vấn đề tự phát hiện nói đọc mờ / viết tay.
    Dòng đơn ĐKĐĐ: không xét D; '_file_gcn' là file đơn; đơn và thẻ CCCD lệch tên / số → xanh (REL_XANH)."""
    empty = {c for c in _key_cols(r) if r.get(c) in ('', None)}
    rel = r.get('_rel') or ''
    if (r.get('_phan_loai') == 'Chưa OCR xong' or not r.get('_file_gcn') or not r.get('_file_gt')
            or rel.startswith(REL_DO) or {'C', 'T', 'U'} <= empty or {'H', 'I', 'J'} <= empty):
        return 'do'
    if _khong_khop_hoac_chuyen_quyen(r):
        return 'xanh'
    if empty or any(_low_conf(r, c) for c, _ in DATA_COLUMNS) \
            or any(k in i for i in r.get('_issues', []) for k in ISSUE_VANG):
        return 'vang'
    return ''


def write_review(path, rows, skipped, ho_so_counts):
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
        vang = set(o_vang(r))
        values = [r.get('_id', ''), r.get('_ma_ho_so', ''), STATUS_CHUA, '', r.get('_phan_loai', ''), r.get('_rel', ''),
                  ' | '.join(dict.fromkeys(r.get('_issues', []))), r.get('_file_gcn', ''), r.get('_file_gt', ''), r.get('_so_trang', '')]
        values += [_cell_value(c, r.get(c)) for c, _ in DATA_COLUMNS]
        ws.append([_sach(v) for v in values])
        row_no = ws.max_row
        row_fill = {'do': ROW_RED, 'xanh': ROW_GREEN, 'vang': ROW_YELLOW}.get(muc_canh_bao(r))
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
            if c in vang:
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

    ws2 = wb.create_sheet(TAB_BO_QUA)
    ws2.append(COT_BO_QUA)
    for s in skipped:
        ws2.append([_sach(s.get(k, '')) for k in KHOA_BO_QUA])
    ws3 = wb.create_sheet(TAB_HO_SO)
    ws3.append(['Mã hồ sơ', 'GCN', 'GT'])
    for ma, (n_gcn, n_gt) in ho_so_counts.items():
        ws3.append([ma, n_gcn, n_gt])
    ws4 = wb.create_sheet(TAB_HUONG_DAN)
    for line in GUIDE:
        ws4.append([line])
    ws4.column_dimensions['A'].width = 130
    _luu_qua_tam(wb, path)


def _mo_ghi(path):
    """openpyxl.load_workbook để sửa rồi ghi lại, ô công thức của tab Rà soát (người kiểm gõ '=B2' bằng Excel / LibreOffice) đổi thành
    giá trị đang hiện: openpyxl ghi lại công thức mà không giữ giá trị tính sẵn → lần đọc sau (data_only) ô thành trống (02/11/2026).
    Công thức chưa có giá trị tính sẵn mà chỉ trỏ một ô ('=B59', '=$B$59') thì lấy giá trị ô đó."""
    wb = openpyxl.load_workbook(path)
    if SHEET not in wb.sheetnames:
        return wb
    ws = wb[SHEET]
    cong_thuc = [c for row in ws.iter_rows(min_row=2) for c in row if c.data_type == 'f']
    if cong_thuc:
        ws_gt = openpyxl.load_workbook(path, data_only=True)[SHEET]
        for c in cong_thuc:
            v = ws_gt[c.coordinate].value
            if v is None and (m := re.fullmatch(r'=\$?([A-Z]{1,3})\$?(\d+)', str(c.value).strip())):
                v = ws_gt[f'{m[1]}{m[2]}'].value
            c.value = v
    return wb


def _luu_qua_tam(wb, path):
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


def _chu(v):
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
        if col == COT_NGAY_TU_DO:   # J: năm giữ năm; chữ là ngày đủ (gõ trong Excel, ô dạng chữ) → date; chữ khác giữ nguyên
            return nam_sinh(v) or ngay(v) or _chu(v)
        return nam_sinh(v)          # D: chỉ có năm giữ năm; chuỗi ngày không đầy đủ khác: để trống, người kiểm ghi chú
    if col in NUM_COLS:
        try:
            return float(v)
        except (TypeError, ValueError):
            return ''
    s = _chu(v)
    if col in TEXT_COLS and s.endswith('.0') and s[:-2].isdigit():
        s = s[:-2]
    return s


def data_header(c, name):
    """Tiêu đề cột dữ liệu trong bảng: 'C · Số phát hành GCN'; cột nội bộ ('_thoi_han') chỉ ghi tên."""
    return f'{c} · {name}' if not c.startswith('_') else name


def _header_map(ws):
    """{tiêu đề: chỉ số cột 1-based} của dòng 1 (tiêu đề NFC)."""
    return {_chu(c.value): i for i, c in enumerate(ws[1], 1) if c.value not in (None, '')}


def _number_format(c):
    return 'dd/mm/yyyy' if c in DATE_COLS else '@' if c in TEXT_COLS else '0.0' if c in NUM_COLS else None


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
            '_id': _chu(g(hm['ID dòng'])),
            '_ma_ho_so': _chu(g(hm['Mã hồ sơ'])),
            '_trang_thai': _chu(g(hm['Trạng thái rà soát'])) or STATUS_CHUA,
            '_ghi_chu_kiem': _chu(g(hm['Ghi chú người kiểm'])) if 'Ghi chú người kiểm' in hm else '',
        }
        for c, i in data_idx.items():
            rec[c] = _norm_read(c, g(i))
        if full:
            rec['_row'] = r
            for k, h in meta.items():
                rec[k] = _chu(g(hm[h])) if h in hm else ''
            rec['_yellow'] = {c for c, i in data_idx.items()
                              if (cells[i - 1].fill is not None and cells[i - 1].fill.fgColor is not None
                                  and str(cells[i - 1].fill.fgColor.rgb).endswith('FFFF00'))}
        out.append(rec)
    return out


_KHOA_GHI = threading.Lock()       # hai tab (hai yêu cầu song song trong cùng máy chủ giao diện) lưu cùng lúc: đọc-sửa-ghi lần lượt, không mất sửa


class BangDaDoi(RuntimeError):
    """update_review(mtime=…): bảng trên đĩa đã đổi (Excel, tab khác vừa lưu) sau khi trang nạp — không ghi."""


def update_review(path, changes, new_rows=(), backup_dir=None, mtime=None):
    """Ghi sửa đổi của người kiểm vào bảng đang có, giữ nguyên định dạng/dropdown/ô vàng.

    changes: {ID dòng: {'_trang_thai'|'_ghi_chu'|<chữ cột>: giá trị}} — tìm dòng theo ID (người dùng có thể đã sắp xếp
    trong Excel). new_rows: dict có '_ma_ho_so' + cột dữ liệu (+ '_trang_thai', '_ghi_chu'); ID sinh "<mã>#tay<n>".
    mtime: mtime của file lúc trang nạp — khác mtime hiện tại thì ném BangDaDoi, không ghi. Mọi lần ghi trong tiến trình đi lần
    lượt (khóa), qua tên tạm riêng mỗi lần rồi os.replace. Ném KeyError khi ID không có, PermissionError khi file đang mở.
    Trả (số dòng sửa, số dòng thêm)."""
    path = Path(path)
    with _KHOA_GHI:                        # kiểm mtime trong khóa: lần lưu của tab khác vừa xong cũng bị thấy
        if mtime is not None and path.stat().st_mtime != mtime:
            raise BangDaDoi(f'{path.name} đã đổi sau khi nạp')
        return _ghi_review(path, changes, new_rows, backup_dir)


def _ghi_review(path, changes, new_rows, backup_dir):
    """Thân update_review (chạy trong khóa ghi)."""
    import os
    import shutil
    import tempfile
    from datetime import datetime as _dt

    wb = _mo_ghi(path)
    ws = wb[SHEET]
    hm = _header_map(ws)
    col_of = {'_trang_thai': hm['Trạng thái rà soát'], '_ghi_chu': hm['Ghi chú người kiểm']}
    col_of.update({c: hm[data_header(c, name)] for c, name in DATA_COLUMNS if data_header(c, name) in hm})
    # Bảng tạo trước 05/11/2026 chưa có cột mới của DATA_COLUMNS (AJ/AK/AL, AZ — cachnhap): có giá trị cần ghi thì thêm cột vào cuối
    # bảng (tiêu đề cùng kiểu cột dữ liệu), không bỏ lặng lẽ giá trị người kiểm nhập trên form
    can = {k for vals in [*changes.values(), *new_rows] for k, v in vals.items() if v not in ('', None)}
    mau_td = ws.cell(1, col_of['C']) if 'C' in col_of else None
    for c, name in DATA_COLUMNS:
        if c in can and c not in col_of and not c.startswith('_'):
            col_of[c] = ws.max_column + 1
            o = ws.cell(1, col_of[c])
            o.value = data_header(c, name)
            if mau_td is not None:
                o.font, o.fill, o.alignment, o.border = (copy(mau_td.font), copy(mau_td.fill), copy(mau_td.alignment), copy(mau_td.border))
    id_col = hm['ID dòng']
    rows_by_id = {}
    for r in range(2, ws.max_row + 1):
        v = ws.cell(r, id_col).value
        if v not in (None, ''):
            rows_by_id[_chu(v)] = r
    for _id in changes:
        if _id not in rows_by_id:
            raise KeyError(f'Không có dòng ID "{_id}" trong {path.name}')

    def put(r, key, value):
        c = col_of.get(key)
        if c is None:
            return
        cell = ws.cell(r, c)
        cell.value = sach((None if value in ('', None) else str(value)) if key.startswith('_') else _cell_value(key, value))
        fmt = _number_format(key)
        if fmt:
            cell.number_format = fmt

    for _id, vals in changes.items():
        r = rows_by_id[_id]
        for k, v in vals.items():
            put(r, k, v)
    n_add = 0
    for nr in new_rows:
        ma = str(nr.get('_ma_ho_so') or '').strip()
        if not ma:
            raise ValueError('Dòng thêm tay phải có Mã hồ sơ')
        # số lớn nhất + 1 (như sua_ra_soat_sheets): đếm số dòng tay thì xóa tay1 (nút 🗑) xong thêm mới trùng ID tay2 còn lại
        n = max((int(m[1]) for k in rows_by_id if (m := re.fullmatch(re.escape(ma) + r'#tay(\d+)', k))), default=0) + 1
        new_id = f'{ma}#tay{n}'
        r = ws.max_row + 1
        ws.cell(r, id_col).value = new_id
        ws.cell(r, hm['Mã hồ sơ']).value = ma
        if 'Quan hệ theo tài liệu' in hm:
            ws.cell(r, hm['Quan hệ theo tài liệu']).value = 'Dòng người kiểm thêm tay'
        for k in ('_file_gcn', '_file_gt'):            # ảnh hồ sơ của dòng tay (trang Rà soát hiện khung ảnh theo hai cột này)
            if nr.get(k) and _META_DOC[k] in hm:
                ws.cell(r, hm[_META_DOC[k]]).value = sach(str(nr[k]))
        put(r, '_trang_thai', nr.get('_trang_thai') or STATUS_DA)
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
        config.don_sao_luu(backup_dir)                      # giữ 30 bản gần nhất + mỗi ngày một bản, không để sao lưu phình vài GB/ngày (11/11/2026)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f'{path.stem}.', suffix='.tmp')     # không trùng 'ra_soat*.xlsx' của list_ra_soat
    os.close(fd)
    try:
        wb.save(tmp)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise
    return len(changes), n_add


def xoa_dong_review(path, row_id, backup_dir=None, mtime=None):
    """Xóa hẳn dòng ID `row_id` khỏi tab Rà soát của bảng xlsx (dòng thừa — nút 🗑 của trang Rà soát). Cùng khóa ghi, kiểm mtime
    (BangDaDoi), sao lưu và ghi qua tên tạm như update_review. → {tiêu đề: giá trị} của dòng vừa xóa. KeyError khi không có ID,
    ValueError khi ID có ở nhiều dòng (không đoán dòng nào thừa), PermissionError khi file đang mở."""
    import shutil
    from datetime import datetime as _dt
    path = Path(path)
    with _KHOA_GHI:
        if mtime is not None and path.stat().st_mtime != mtime:
            raise BangDaDoi(f'{path.name} đã đổi sau khi nạp')
        wb = _mo_ghi(path)
        ws = wb[SHEET]
        hm = _header_map(ws)
        hang =[r for r in range(2, ws.max_row + 1) if _chu(ws.cell(r, hm['ID dòng']).value) == row_id]
        if not hang:
            raise KeyError(f'Không có dòng ID "{row_id}" trong {path.name}')
        if len(hang) > 1:
            raise ValueError(f'ID "{row_id}" có ở {len(hang)} dòng (dòng {", ".join(map(str, hang))} của {path.name}) — xóa dòng thừa bằng '
                             'Excel')
        cu = {ten: ws.cell(hang[0], c).value for ten, c in hm.items()}
        ws.delete_rows(hang[0])
        if backup_dir:
            Path(backup_dir).mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, Path(backup_dir) / f'{path.parent.name}_{path.stem}_{_dt.now().strftime("%Y%m%d_%H%M%S_%f")}.xlsx')
            config.don_sao_luu(backup_dir)                      # giữ 30 bản gần nhất + mỗi ngày một bản, không để sao lưu phình vài GB/ngày (11/11/2026)
        _luu_qua_tam(wb, path)
    return cu


# ---------- OCR theo đơn vị (29/10/2026): nối dòng hồ sơ mới vào bảng đang rà soát ----------
def id_cho_loi(ma):
    """ID dòng chờ của hồ sơ lỗi khi OCR ở phiên OCR theo đơn vị (4_ocr_processor._dong_ho_so_loi): '<Mã>#0' — không trùng dòng máy
    đọc '<Mã>#1…' khi hồ sơ được OCR lại vào cùng phiên (phiên theo ngày vẫn '<Mã>#1', OCR lại bằng mã phiên mới)."""
    return f'{ma}#0'


def ma_co_dong_may(ids, tu=None):
    """Mã hồ sơ có ít nhất một dòng máy đọc ('<Mã>#<n>', n ≥ 1; không tính dòng chờ '#0' và dòng thêm tay '#tay<n>') trong các ID.
    tu: hàm mã → số n nhỏ nhất được tính (hồ sơ OCR lại vào cùng phiên: dòng của lần OCR trước, số nhỏ hơn ID đầu của JSON hiện hành,
    không tính — rà soát RV-4)."""
    return {m[1] for i in ids if (m := re.fullmatch(r'(.+)#([1-9]\d*)', str(i or ''))) and (tu is None or int(m[2]) >= tu(m[1]))}


def da_ra_soat(trang_thai, ghi_chu, gia_tri, may=None):
    """Dòng bảng rà soát đã có người kiểm đụng tới: trạng thái khác "Chưa kiểm", có ghi chú người kiểm, hoặc (may: dòng máy đọc lúc OCR —
    JSON, ngày đã khôi phục) một ô dữ liệu khác giá trị máy đọc. gia_tri {chữ cột: giá trị} đọc như read_review (_norm_read); giá trị máy
    đọc so sau khi qua đúng đường ghi rồi đọc lại của bảng (_cell_value → sach → _norm_read), số so lệch < 1e-9. Hồ sơ OCR lại (RV-4):
    dòng cũ chưa ai đụng thì đặt Loại bỏ, đã đụng thì giữ. may None (không còn giá trị máy đọc cũ để so — lần OCR lại thứ hai trở đi,
    lần trước bị ngắt / nối bảng hỏng) → coi là đã rà soát: không đoán được người kiểm đã sửa ô chưa thì giữ (rà soát R4-1)."""
    if may is None or (trang_thai or STATUS_CHUA) != STATUS_CHUA or ghi_chu:
        return True
    for c, _ in DATA_COLUMNS:
        a, b = _norm_read(c, sach(_cell_value(c, may.get(c)))), gia_tri.get(c, '')
        if a != b and not (isinstance(a, float) and isinstance(b, float) and abs(a - b) < 1e-9):
            return True
    return False


def cac_id_review(path):
    """ID dòng của bảng rà soát xlsx (chỉ đọc)."""
    wb = openpyxl.load_workbook(path, read_only=True)
    try:
        ws = wb[SHEET]
        hang = ws.iter_rows(values_only=True)
        tieu_de = [_chu(v) for v in next(hang, ())]
        if 'ID dòng' not in tieu_de:
            return set()
        i = tieu_de.index('ID dòng')
        return {_chu(r[i]) for r in hang if i < len(r) and r[i] not in (None, '')}
    finally:
        wb.close()


def _dong_xlsx(ws, r, hm):
    """Ghi một dòng Bước 4 (validate.build_rows) vào cuối sheet theo tiêu đề (hm: {tiêu đề: cột}), cùng màu hàng / ô vàng / định dạng số
    như write_review. → số dòng trên sheet."""
    row_no = ws.max_row + 1
    meta = {'ID dòng': r.get('_id', ''), 'Mã hồ sơ': r.get('_ma_ho_so', ''), 'Trạng thái rà soát': STATUS_CHUA,
            _META_DOC['_phan_loai']: r.get('_phan_loai', ''), _META_DOC['_rel']: r.get('_rel', ''),
            _META_DOC['_issues']: ' | '.join(dict.fromkeys(r.get('_issues', []))), _META_DOC['_file_gcn']: r.get('_file_gcn', ''),
            _META_DOC['_file_gt']: r.get('_file_gt', ''), _META_DOC['_so_trang']: r.get('_so_trang', '')}
    for ten, v in meta.items():
        if ten in hm:
            ws.cell(row_no, hm[ten]).value = _sach(v)
    vang = set(o_vang(r))
    for c, name in DATA_COLUMNS:
        j = hm.get(data_header(c, name))
        if j is None:
            continue
        cell = ws.cell(row_no, j)
        cell.value = _sach(_cell_value(c, r.get(c)))
        fmt = _number_format(c)
        if fmt:
            cell.number_format = fmt
        if c in vang:
            cell.fill = YELLOW
    row_fill = {'do': ROW_RED, 'xanh': ROW_GREEN, 'vang': ROW_YELLOW}.get(muc_canh_bao(r))
    if row_fill:
        for j in range(1, ws.max_column + 1):
            if ws.cell(row_no, j).fill != YELLOW:
                ws.cell(row_no, j).fill = row_fill
    return row_no


def _thay_tab_xlsx(wb, ten, tieu_de, dong):
    """Thay nội dung tab phụ (File bỏ qua, Hồ sơ) của bảng xlsx; chưa có thì tạo. → True khi nội dung đổi."""
    moi = [list(tieu_de)] + [[_sach(v) for v in d] for d in dong]
    if ten in wb.sheetnames:
        ws = wb[ten]
        cu = [[v for v in r] for r in ws.iter_rows(values_only=True)]
        if [[('' if v is None else v) for v in r] for r in cu] == [[('' if v is None else v) for v in r] for r in moi]:
            return False
        ws.delete_rows(1, ws.max_row)
    else:
        ws = wb.create_sheet(ten)
    for d in moi:
        ws.append(d)
    return True


def noi_review(path, rows, skipped, ho_so_counts, cho_loai_bo=(), ghi_chu_loai_bo='', backup_dir=None, lan_thu=5, dong_cu=None):
    """OCR theo đơn vị: nối dòng Bước 4 của hồ sơ mới vào cuối bảng rà soát xlsx ĐANG CÓ — giữ nguyên mọi dòng cũ, giá trị người kiểm
    đã sửa, trạng thái, định dạng; dòng có ID đã có thì bỏ (chạy lại không nhân dòng). cho_loai_bo: mã hồ sơ từng lỗi khi OCR, nay đã
    có kết quả (JSON) — dòng chờ '<Mã>#0' ("Chưa OCR xong") còn "Chưa kiểm" được đặt "Loại bỏ" kèm ghi_chu_loai_bo (dòng máy đọc mới nằm
    dưới). dong_cu {ID: dòng máy đọc cũ | None}: dòng máy đọc của lần OCR trước của hồ sơ đã OCR lại (RV-4) — chưa ai đụng (da_ra_soat)
    thì đặt "Loại bỏ" kèm ghi_chu_loai_bo, đã rà soát hoặc None (không còn giá trị máy đọc cũ để so — R4-1) thì giữ nguyên. Tab "File bỏ qua - cảnh báo" và "Hồ sơ" dựng lại theo manifest gộp (skipped, ho_so_counts như write_review).
    Sao lưu bảng cũ vào backup_dir (log/sao_luu_ra_soat) trước khi ghi; ghi qua tên tạm rồi os.replace; bảng đổi trên đĩa giữa lúc
    nối (trang Rà soát / Excel vừa lưu) thì đọc lại và nối lại, quá lan_thu lần → BangDaDoi. Không có gì đổi thì không ghi.
    → (số dòng thêm, số dòng đặt Loại bỏ, [ID dòng cũ của dong_cu đã rà soát nên giữ — trừ dòng đã "Loại bỏ"])."""
    import os
    import shutil
    import tempfile
    from datetime import datetime as _dt
    path = Path(path)
    with _KHOA_GHI:
        for _ in range(lan_thu):
            mtime = path.stat().st_mtime
            wb = _mo_ghi(path)
            ws = wb[SHEET]
            hm = _header_map(ws)
            id_col, st_col, gc_col = hm['ID dòng'], hm['Trạng thái rà soát'], hm['Ghi chú người kiểm']
            co = {}
            for r in range(2, ws.max_row + 1):
                v = ws.cell(r, id_col).value
                if v not in (None, ''):
                    co[_chu(v)] = r
            n_loai = 0
            for ma in cho_loai_bo:
                r = co.get(id_cho_loi(ma))
                if r and (_chu(ws.cell(r, st_col).value) or STATUS_CHUA) == STATUS_CHUA:
                    ws.cell(r, st_col).value = STATUS_LOAI
                    if not _chu(ws.cell(r, gc_col).value):
                        ws.cell(r, gc_col).value = _sach(ghi_chu_loai_bo)
                    n_loai += 1
            giu = []
            for i, may in (dong_cu or {}).items():
                r = co.get(i)
                if not r:
                    continue
                tt = _chu(ws.cell(r, st_col).value) or STATUS_CHUA
                gt = {c: _norm_read(c, ws.cell(r, hm[data_header(c, n)]).value) for c, n in DATA_COLUMNS if data_header(c, n) in hm}
                if not da_ra_soat(tt, _chu(ws.cell(r, gc_col).value), gt, may):
                    ws.cell(r, st_col).value = STATUS_LOAI
                    ws.cell(r, gc_col).value = _sach(ghi_chu_loai_bo)
                    n_loai += 1
                elif tt != STATUS_LOAI:
                    giu.append(i)
            n_them = 0
            col_letter = get_column_letter(st_col)
            for d in rows:
                if not d.get('_id') or d['_id'] in co:
                    continue
                r = _dong_xlsx(ws, d, hm)
                co[d['_id']] = r
                n_them += 1
                for dv in ws.data_validations.dataValidation:
                    if col_letter in str(dv.sqref) and not dv.sqref.__contains__(f'{col_letter}{r}'):
                        dv.add(f'{col_letter}{r}')
            if n_them:
                ws.auto_filter.ref = f'A1:{get_column_letter(ws.max_column)}{max(2, ws.max_row)}'
            doi_tab = _thay_tab_xlsx(wb, TAB_BO_QUA, COT_BO_QUA, [[s.get(k, '') for k in KHOA_BO_QUA] for s in skipped])
            doi_tab = _thay_tab_xlsx(wb, TAB_HO_SO, ['Mã hồ sơ', 'GCN', 'GT'],
                                     [[ma, g, t] for ma, (g, t) in ho_so_counts.items()]) or doi_tab
            if not (n_them or n_loai or doi_tab):
                return 0, 0, giu
            if backup_dir:
                Path(backup_dir).mkdir(parents=True, exist_ok=True)
                shutil.copy2(path, Path(backup_dir) / f'{path.parent.name}_{path.stem}_{_dt.now().strftime("%Y%m%d_%H%M%S_%f")}.xlsx')
                config.don_sao_luu(backup_dir)                      # giữ 30 bản gần nhất + mỗi ngày một bản, không để sao lưu phình vài GB/ngày (11/11/2026)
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
            return n_them, n_loai, giu
    raise BangDaDoi(f'{path.name} đổi liên tục trong lúc nối dòng — đóng Excel / dừng lưu ở trang Rà soát rồi chạy lại')


def noi_ra_soat_sheets(b, sheet_id, rows, skipped, ho_so_counts, cho_loai_bo=(), ghi_chu_loai_bo='', dong_cu=None):
    """Như noi_review cho bảng rà soát Google Sheet trên kho: thêm dòng mới (them_dong_ra_soat — bỏ ID đã có), dòng chờ '<Mã>#0' còn
    "Chưa kiểm" của mã trong cho_loai_bo và dòng cũ chưa ai đụng của dong_cu (hồ sơ OCR lại, RV-4) đặt "Loại bỏ" (upsert theo ID, kỳ
    vọng giá trị vừa đọc của cả dòng — trạng thái, ghi chú và, với dòng của dong_cu, mọi ô dữ liệu: người kiểm vừa sửa ô nào trên trình
    duyệt giữa lúc đọc và lúc ghi thì không ghi gì vào dòng đó, rà soát R4-4), dựng lại hai tab phụ. → (số dòng thêm, số dòng đặt Loại
    bỏ, [ID dòng cũ của dong_cu đã rà soát nên giữ])."""
    from kho import kieu
    from kho.bang import BangRef
    ref = BangRef(sheet_id, SHEET)
    n_loai, giu = 0, []
    if cho_loai_bo or dong_cu:
        can = {id_cho_loi(ma) for ma in cho_loai_bo}
        st, gc = _TEN_META['_trang_thai'], _TEN_META['_ghi_chu']
        dong, ky_vong = [], {}
        for d in b.doc(ref, cot_sheets()):
            i = kieu.chuoi(d.get('ID dòng'))
            tt = kieu.chuoi(d.get(st)) or STATUS_CHUA
            if i in can and tt == STATUS_CHUA:
                dong.append({'ID dòng': i, st: STATUS_LOAI, gc: kieu.chuoi(d.get(gc)) or sach(ghi_chu_loai_bo)})
                ky_vong[i] = {st: d.get(st, ''), gc: d.get(gc, '')}
            elif i in (dong_cu or {}):
                gt = {c: _norm_read(c, d.get(data_header(c, n))) for c, n in DATA_COLUMNS if data_header(c, n) in d}
                if not da_ra_soat(tt, kieu.chuoi(d.get(gc)), gt, dong_cu[i]):
                    dong.append({'ID dòng': i, st: STATUS_LOAI, gc: sach(ghi_chu_loai_bo)})
                    ky_vong[i] = {st: d.get(st, ''), gc: d.get(gc, ''),
                                  **{h: d[h] for c, n in DATA_COLUMNS if (h := data_header(c, n)) in d}}
                elif tt != STATUS_LOAI:
                    giu.append(i)
        if dong:
            kq = b.upsert_theo_khoa(ref, cot_sheets(), 'ID dòng', dong, cot_ghi=[st, gc], ky_vong=ky_vong, ky_vong_ca_dong=True)
            xd = {x['khoa'] for x in kq.xung_dot}
            n_loai = len(dong) - len(xd)
            giu += sorted(i for i in xd if i in (dong_cu or {}))     # vừa có người sửa trên trình duyệt: giữ, báo như dòng đã rà soát
    kq = them_dong_ra_soat(b, ref, rows) if rows else None
    thay_tab_phu(b, sheet_id, skipped, ho_so_counts)
    return (len(kq.them) if kq is not None else 0), n_loai, giu


def ids_ra_soat_sheets(b, sheet_id):
    """ID dòng của bảng rà soát Google Sheet (một lượt đọc)."""
    from kho import kieu
    from kho.bang import BangRef
    return {i for d in b.doc(BangRef(sheet_id, SHEET)) if (i := kieu.chuoi(d.get('ID dòng')))}


# ---------- bảng rà soát trên Google Sheets (chế độ kho) ----------
# Cùng cột với ra_soat.xlsx. Ô vàng và màu hàng không nằm ở định dạng ô (Sheets không giữ định dạng của dòng thêm, người sửa trên
# web có thể xóa màu) mà ở hai cột ẩn của máy: 'Ô vàng (máy)' = chữ cột báo cáo cách dấu phẩy, 'Mức cảnh báo (máy)' = do / xanh /
# vang; Sheet tô bằng định dạng có điều kiện, giao diện đọc thẳng hai cột này. Người kiểm sửa cột dữ liệu, Trạng thái, Ghi chú
# (cột người nhập — lưu kèm giá trị lúc nạp, ô người khác vừa sửa không bị đè); máy chỉ ghi các cột đó ở dòng mới.

COT_O_VANG, COT_MUC = 'Ô vàng (máy)', 'Mức cảnh báo (máy)'
PHIEN_BAN_SHEETS = 1
_TEN_META = {'_trang_thai': 'Trạng thái rà soát', '_ghi_chu': 'Ghi chú người kiểm'}
_META_DOC = {'_phan_loai': 'Phân loại C,D,I,J (OCR)', '_rel': 'Quan hệ theo tài liệu', '_issues': 'Vấn đề tự phát hiện',
             '_file_gcn': 'File GCN', '_file_gt': 'File GT', '_so_trang': 'Trang GCN / GT'}
MAU_HANG = {'do': 'FFC7CE', 'xanh': 'C6EFCE', 'vang': 'FFEB9C'}           # như ROW_RED / ROW_GREEN / ROW_YELLOW của xlsx


def cot_sheets():
    """Cột của bảng rà soát trên Google Sheets (kho/kieu.Cot), theo thứ tự cột của ra_soat.xlsx + hai cột ẩn của máy."""
    from kho.kieu import CHUOI, NGAY, NGUOI, SO, Cot
    meta = [Cot('ID dòng'), Cot('Mã hồ sơ'), Cot(_TEN_META['_trang_thai'], chu=NGUOI, ds=tuple(STATUSES)),
            Cot(_TEN_META['_ghi_chu'], chu=NGUOI)] + [Cot(t) for t in META_COLUMNS[4:]]
    data = [Cot(data_header(c, name), NGAY if c in DATE_COLS else SO if c in NUM_COLS else CHUOI, chu=NGUOI,
                mau_so='0.0' if c in NUM_COLS else None) for c, name in DATA_COLUMNS]
    return meta + data + [Cot(COT_O_VANG, an=True), Cot(COT_MUC, an=True)]


def _dong_sheets(r):
    """Dòng Bước 4 (validate.build_rows) → dict theo tiêu đề của bảng trên Sheet."""
    d = {'ID dòng': r.get('_id', ''), 'Mã hồ sơ': r.get('_ma_ho_so', ''), _TEN_META['_trang_thai']: STATUS_CHUA,
         _META_DOC['_phan_loai']: r.get('_phan_loai', ''), _META_DOC['_rel']: r.get('_rel', ''),
         _META_DOC['_issues']: ' | '.join(dict.fromkeys(r.get('_issues', []))), _META_DOC['_file_gcn']: r.get('_file_gcn', ''),
         _META_DOC['_file_gt']: r.get('_file_gt', ''), _META_DOC['_so_trang']: r.get('_so_trang', ''),
         COT_O_VANG: ','.join(o_vang(r)), COT_MUC: muc_canh_bao(r)}
    d.update({data_header(c, name): _cell_value(c, r.get(c)) for c, name in DATA_COLUMNS})
    return {k: sach(v) for k, v in d.items()}


def _mau(hex6):
    return {'red': int(hex6[0:2], 16) / 255, 'green': int(hex6[2:4], 16) / 255, 'blue': int(hex6[4:6], 16) / 255}


def _to_mau(b, ref, cot):
    """Định dạng có điều kiện cho bảng mới tạo (cột theo đúng thứ tự cot): ô vàng theo 'Ô vàng (máy)' (ưu tiên), màu hàng theo
    'Mức cảnh báo (máy)'. Công thức viết kiểu Excel rồi đổi theo locale của bảng."""
    from kho import kieu
    sid, locale = b.sheet_id(ref), b.locale(ref.file_id)
    vt = {c.ten: i for i, c in enumerate(cot)}
    lv, lm = kieu.chu_cot(vt[COT_O_VANG]), kieu.chu_cot(vt[COT_MUC])

    def luat(i0, i1, f, mau):
        return {'ranges': [{'sheetId': sid, 'startRowIndex': 1, 'startColumnIndex': i0, 'endColumnIndex': i1}],
                'booleanRule': {'condition': {'type': 'CUSTOM_FORMULA', 'values': [{'userEnteredValue': kieu.cong_thuc(f, locale)}]},
                                'format': {'backgroundColor': _mau(mau)}}}
    rq = [luat(vt[data_header(c, n)], vt[data_header(c, n)] + 1, f'=ISNUMBER(SEARCH(",{c},",","&${lv}2&","))', 'FFFF00')
          for c, n in DATA_COLUMNS]
    rq += [luat(0, len(cot), f'=${lm}2="{muc}"', mau) for muc, mau in MAU_HANG.items()]
    return [{'addConditionalFormatRule': {'index': i, 'rule': r}} for i, r in enumerate(rq)]


def khoi_phuc_ngay(rows):
    """Dòng đọc lại từ JSON hồ sơ: cột ngày (D, J) là chuỗi ISO → date như lúc OCR (để ghi bảng / báo cáo đúng kiểu). Sửa tại chỗ."""
    for r in rows:
        for k in DATE_COLS:
            if isinstance(r.get(k), str) and len(r[k]) == 10:
                try:
                    r[k] = datetime.fromisoformat(r[k]).date()
                except ValueError:
                    pass
    return rows


def them_dong_ra_soat(b, ref, rows):
    """Thêm dòng Bước 4 vào cuối bảng rà soát trên Sheet, bỏ ID dòng đã có (chạy lại / máy khác đã thêm không nhân dòng). → KetQua."""
    return b.them_dong(ref, cot_sheets(), [_dong_sheets(r) for r in rows], khoa='ID dòng')


def thay_tab_phu(b, sheet_id, skipped, ho_so_counts):
    """Tab 'File bỏ qua - cảnh báo' và 'Hồ sơ' của bảng rà soát trên Sheet (dựng lại theo manifest)."""
    from kho.bang import BangRef
    b.thay_tab(BangRef(sheet_id, TAB_BO_QUA), COT_BO_QUA, [[sach(x.get(k, '')) for k in KHOA_BO_QUA] for x in skipped])
    b.thay_tab(BangRef(sheet_id, TAB_HO_SO), ['Mã hồ sơ', 'GCN', 'GT'], [[ma, g, t] for ma, (g, t) in ho_so_counts.items()])


def tao_ra_soat_sheets(b, sheet_id, rows, skipped, ho_so_counts):
    """Bước 4 trên kho: dựng bảng rà soát trong Google Sheet MỚI sheet_id (kho.Kho.tao_sheet) như write_review. → số dòng.
    rows rỗng: khung chưa có dòng (phiên nhiều máy — các máy thêm dòng từng hồ sơ bằng them_dong_ra_soat)."""
    from kho.bang import BangRef
    ref, cot = BangRef(sheet_id, SHEET), cot_sheets()
    b.dam_bao_cau_truc(ref, cot, PHIEN_BAN_SHEETS)
    if rows:
        them_dong_ra_soat(b, ref, rows)
    thay_tab_phu(b, sheet_id, skipped, ho_so_counts)
    b.thay_tab(BangRef(sheet_id, TAB_HUONG_DAN), ['Hướng dẫn'], [[x] for x in GUIDE])
    b.sr.sheets_cap_nhat(sheet_id, _to_mau(b, ref, cot))
    return len(rows)


def doc_ra_soat_sheets(b, ref, full=False):
    """Như read_review nhưng từ Google Sheet. full=True thêm '_row' (dòng trên Sheet), các cột thông tin, '_yellow' (từ cột ẩn
    'Ô vàng (máy)') và '_goc' (giá trị ô lúc nạp theo tiêu đề — gửi lại làm kỳ vọng khi lưu)."""
    from kho import kieu
    out = []
    for d in b.doc(ref, cot_sheets()):
        rec = {'_id': kieu.chuoi(d.get('ID dòng')), '_ma_ho_so': kieu.chuoi(d.get('Mã hồ sơ')),
               '_trang_thai': kieu.chuoi(d.get(_TEN_META['_trang_thai'])) or STATUS_CHUA,
               '_ghi_chu_kiem': kieu.chuoi(d.get(_TEN_META['_ghi_chu']))}
        for c, name in DATA_COLUMNS:
            if data_header(c, name) in d:
                rec[c] = _norm_read(c, d[data_header(c, name)])
        if full:
            rec['_row'] = d['_dong']
            for k, h in _META_DOC.items():
                rec[k] = kieu.chuoi(d.get(h))
            rec['_yellow'] = {x for x in kieu.chuoi(d.get(COT_O_VANG)).split(',') if x}
            rec['_goc'] = {k: v for k, v in d.items() if k != '_dong'}
        out.append(rec)
    return out


def sua_ra_soat_sheets(b, ref, changes, goc, new_rows=()):
    """Như update_review nhưng trên Google Sheet: changes {ID dòng: {'_trang_thai'|'_ghi_chu'|<chữ cột>: giá trị}}, goc {ID dòng: dòng
    đọc bằng doc_ra_soat_sheets(full=True)} — ô đã bị người khác sửa sau khi nạp thì không đè (KetQua.xung_dot, kèm 'moi' = giá trị
    người kiểm vừa nhập để trang nhắc lại). new_rows: dòng thêm tay, ID "<mã>#tay<n>" (n lớn nhất + 1; trùng do hai người thêm cùng
    lúc thì lấy số kế). → (KetQua, số dòng thêm)."""
    from kho import kieu
    from kho.bang import KetQua
    from kho.loi import KhoLoi
    cot = cot_sheets()
    ten = {**_TEN_META, **{c: data_header(c, n) for c, n in DATA_COLUMNS}}

    def gt(k, v):
        return sach((None if v in ('', None) else str(v)) if k.startswith('_') else _cell_value(k, v))
    dong, cot_ghi, ky_vong = [], set(), {}
    for _id, vals in changes.items():
        cu = (goc.get(_id) or {}).get('_goc', {})
        d, kv = {'ID dòng': _id}, {}
        for k, v in vals.items():
            if k in ten:
                d[ten[k]], kv[ten[k]] = gt(k, v), cu.get(ten[k], '')
                cot_ghi.add(ten[k])
        dong.append(d)
        ky_vong[_id] = kv
    kq = b.upsert_theo_khoa(ref, cot, 'ID dòng', dong, cot_ghi=sorted(cot_ghi), ky_vong=ky_vong) if dong else KetQua()
    nguoc = {h: k for k, h in ten.items()}
    for x in kq.xung_dot:
        if nguoc.get(x['cot']) in changes.get(x['khoa'], {}):
            x['moi'] = changes[x['khoa']][nguoc[x['cot']]]
    so_them = 0
    for nr in new_rows:
        ma = sach(str(nr.get('_ma_ho_so') or '').strip())
        if not ma:
            raise ValueError('Dòng thêm tay phải có Mã hồ sơ')
        d = {'Mã hồ sơ': ma, _META_DOC['_rel']: 'Dòng người kiểm thêm tay', _TEN_META['_trang_thai']: nr.get('_trang_thai') or STATUS_DA,
             _TEN_META['_ghi_chu']: gt('_ghi_chu', nr.get('_ghi_chu') or '')}
        d.update({_META_DOC[k]: gt(k, nr[k]) for k in ('_file_gcn', '_file_gt') if nr.get(k)})
        d.update({data_header(c, n): gt(c, nr[c]) for c, n in DATA_COLUMNS if c in nr})
        for _ in range(5):
            so = [int(m[1]) for x in b.doc(ref) if (m := re.fullmatch(re.escape(ma) + r'#tay(\d+)', kieu.chuoi(x.get('ID dòng'))))]
            if b.them_dong(ref, cot, [{**d, 'ID dòng': f'{ma}#tay{max(so, default=0) + 1}'}], khoa='ID dòng').them:
                so_them += 1
                break
        else:
            raise KhoLoi(f'Không thêm được dòng tay cho {ma}: ID trùng liên tục')
    return kq, so_them


def xoa_dong_ra_soat_sheets(b, ref, row_id):
    """Như xoa_dong_review trên Google Sheet (Bang.xoa_dong: kiểm lại sau khi xóa, nội dung dòng vào _NHAT_KY). → (KetQua, dòng vừa
    xóa)."""
    return b.xoa_dong(ref, 'ID dòng', row_id, cot_sheets())


# ---------- chuyển giữa bảng xlsx trên máy và Google Sheet (kho_chuyen_len.py / kho_keo_ve.py) ----------
def _muc_tu_mau(fill):
    """Màu cả hàng của ra_soat.xlsx (ROW_RED / ROW_GREEN / ROW_YELLOW) → mức cảnh báo 'do' / 'xanh' / 'vang' / ''."""
    rgb = str(getattr(getattr(fill, 'fgColor', None), 'rgb', '') or '').upper()
    return next((muc for muc, mau in MAU_HANG.items() if rgb.endswith(mau)), '')


def chuyen_ra_soat_sheets(b, sheet_id, path):
    """Chuyển dữ liệu lên kho: bảng ra_soat*.xlsx trên máy → Google Sheet MỚI sheet_id, dựng như tao_ra_soat_sheets nhưng giữ phần
    người kiểm đã nhập (trạng thái, ghi chú, giá trị đã sửa, dòng thêm tay). Ô vàng và màu hàng lấy từ định dạng ô của xlsx sang hai
    cột ẩn của máy; dòng thêm tay chưa có ID dòng nhận '<Mã>#tay<n>' như khi thêm trên kho. Chạy lại trên bảng dựng dở: dòng đã có
    (theo ID) không thêm lần nữa. → số dòng của bảng xlsx."""
    from kho.bang import BangRef
    wb = openpyxl.load_workbook(path, data_only=True)
    if SHEET not in wb.sheetnames:
        raise ValueError(f'{path} không có sheet "{SHEET}"')
    ws = wb[SHEET]
    hm = _header_map(ws)
    if 'Mã hồ sơ' not in hm:
        raise ValueError(f'Bảng rà soát {path} thiếu cột "Mã hồ sơ"')
    data_idx = {c: hm[data_header(c, name)] for c, name in DATA_COLUMNS if data_header(c, name) in hm}
    ten_cot = dict(DATA_COLUMNS)

    def chu(o):
        return '' if o is None or o.value is None else sach(str(o.value).strip())
    rows = []
    for r in range(2, ws.max_row + 1):
        cells = ws[r]
        if all(c.value in (None, '') for c in cells):
            continue
        d = {h: chu(cells[hm[h] - 1]) if h in hm else '' for h in META_COLUMNS}
        d[_TEN_META['_trang_thai']] = d[_TEN_META['_trang_thai']] or STATUS_CHUA
        for c, i in data_idx.items():
            d[data_header(c, ten_cot[c])] = sach(_cell_value(c, _norm_read(c, cells[i - 1].value)))
        d[COT_O_VANG] = ','.join(c for c, i in data_idx.items() if str(getattr(cells[i - 1].fill.fgColor, 'rgb', '')).endswith('FFFF00'))
        d[COT_MUC] = _muc_tu_mau(cells[0].fill)
        rows.append(d)
    so = {}
    for d in rows:
        if m := re.fullmatch(r'(.+)#tay(\d+)', d['ID dòng']):
            so[m[1]] = max(so.get(m[1], 0), int(m[2]))
    for d in rows:
        if not d['ID dòng']:
            so[d['Mã hồ sơ']] = so.get(d['Mã hồ sơ'], 0) + 1
            d['ID dòng'] = f'{d["Mã hồ sơ"]}#tay{so[d["Mã hồ sơ"]]}'

    def tab(ten, so_cot):
        if ten not in wb.sheetnames:
            return []
        return [[sach(v) for v in (list(x) + [None] * so_cot)[:so_cot]] for x in wb[ten].iter_rows(min_row=2, values_only=True)
                if any(v not in (None, '') for v in x)]
    ref, cot = BangRef(sheet_id, SHEET), cot_sheets()
    moi = b.dam_bao_cau_truc(ref, cot, PHIEN_BAN_SHEETS)
    if rows:
        b.them_dong(ref, cot, rows, khoa='ID dòng')
    b.thay_tab(BangRef(sheet_id, TAB_BO_QUA), COT_BO_QUA, tab(TAB_BO_QUA, len(COT_BO_QUA)))
    b.thay_tab(BangRef(sheet_id, TAB_HO_SO), ['Mã hồ sơ', 'GCN', 'GT'], tab(TAB_HO_SO, 3))
    b.thay_tab(BangRef(sheet_id, TAB_HUONG_DAN), ['Hướng dẫn'], [[x] for x in GUIDE])
    if moi or not _co_to_mau(b, sheet_id):                   # định dạng có điều kiện thêm một lần — cả khi lần trước ngắt trước bước này
        b.sr.sheets_cap_nhat(sheet_id, _to_mau(b, ref, cot))
    return len(rows)


def _co_to_mau(b, sheet_id):
    """Tab Rà soát đã có định dạng có điều kiện (ô vàng / màu hàng theo hai cột ẩn của máy) chưa."""
    d = b.sr.sheets_lay(sheet_id, fields='sheets(properties(title),conditionalFormats)')
    return any(s['properties']['title'] == SHEET and s.get('conditionalFormats') for s in d.get('sheets') or [])


def to_mau_tu_cot_may(path):
    """Kéo về máy: bảng rà soát xuất từ Google Sheet ra xlsx không còn ô vàng / màu hàng (trên Sheet là định dạng có điều kiện theo
    hai cột ẩn của máy) — tô lại như write_review để read_review và giao diện trên máy thấy đúng. → số dòng có tô."""
    wb = openpyxl.load_workbook(path)
    if SHEET not in wb.sheetnames:
        return 0
    ws = wb[SHEET]
    hm = _header_map(ws)
    data_idx = {c: hm[data_header(c, name)] for c, name in DATA_COLUMNS if data_header(c, name) in hm}
    nen_hang = {'do': ROW_RED, 'xanh': ROW_GREEN, 'vang': ROW_YELLOW}
    so_cot, n = ws.max_column, 0
    for r in range(2, ws.max_row + 1):
        vang = [c for c in str(ws.cell(r, hm[COT_O_VANG]).value or '').split(',') if c in data_idx] if COT_O_VANG in hm else []
        nen = nen_hang.get(str(ws.cell(r, hm[COT_MUC]).value or '').strip()) if COT_MUC in hm else None
        if nen:
            for j in range(1, so_cot + 1):
                ws.cell(r, j).fill = nen
        for c in vang:
            ws.cell(r, data_idx[c]).fill = YELLOW
        n += bool(nen or vang)
    _luu_qua_tam(wb, path)
    return n
