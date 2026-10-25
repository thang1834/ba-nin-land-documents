"""
Bảng rà soát (ra_soat.xlsx): nơi người kiểm đối chiếu ảnh và SỬA trực tiếp giá trị trước khi xuất báo cáo.

- GĐ 4 ghi bảng với giá trị OCR; mỗi dòng người–thửa có "ID dòng" (mã hồ sơ#thứ tự) để truy về JSON.
- Người kiểm sửa ngay trong các cột dữ liệu, đặt "Trạng thái rà soát" = Đã kiểm / Loại bỏ, ghi "Ghi chú người kiểm".
  Có thể thêm dòng mới (ID để trống, điền Mã hồ sơ) cho người/thửa máy không đọc được.
- GĐ 5 đọc lại bảng: giá trị trong bảng là giá trị nhập; khác giá trị OCR thì ghi cũ → mới vào DoiChieu.
"""

import re
from datetime import date, datetime
from pathlib import Path

import openpyxl
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

from ocr.extract import fold
from ocr.validate import TRANSFER_RE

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
    ('AE', 'Loại đất 2'), ('AF', 'Diện tích 2'), ('AG', 'Nguồn gốc 2'), ('AY', 'Phân loại thửa đất'),
    ('_thoi_han', 'Thời hạn trên GCN (ghi chú, không vào báo cáo)'),
]
DATE_COLS = {'D', 'J'}
NUM_COLS = {'AA', 'AF'}
TEXT_COLS = {'C', 'E', 'I', 'P', 'T', 'U', 'V', 'W'}
YELLOW = PatternFill('solid', fgColor='FFFFFF00')
# Màu cả hàng (nhạt hơn ô vàng FFFF00 để read_review vẫn nhận đúng ô vàng): đỏ = thiếu/không quét được GCN hoặc GT,
# xanh lục = GCN/GT không khớp nhau (tên/số giấy tờ) hoặc có chuyển nhượng/thừa kế/tặng cho,
# vàng nhạt = quét được nhưng thiếu trường quan trọng, đọc mờ hoặc chữ viết tay không chắc
ROW_RED = PatternFill('solid', fgColor='FFFFC7CE')
ROW_GREEN = PatternFill('solid', fgColor='FFC6EFCE')
ROW_YELLOW = PatternFill('solid', fgColor='FFFFEB9C')
KEY_COLS = ('C', 'D', 'H', 'I', 'J', 'T', 'U', 'AA')
REL_DO = ('Trên GCN, thiếu GT', 'Không đọc được người nào', 'Thẻ không đọc được số định danh')
REL_XANH = ('Chủ trên GCN (', 'Chỉ có GT, chưa thấy tên trên GCN')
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
    'Ngày nhập dạng ngày đầy đủ dd/mm/yyyy; chỉ có năm thì để trống ô và ghi vào Ghi chú. Số định danh/mã là chữ (giữ 0 đầu).',
    'Mã đất cũ ("T", ...) không tự đổi sang mã hiện hành: để trống Loại đất và ghi nguyên văn vào Ghi chú.',
    'Mỗi dòng là một cặp người–thửa; nhiều người chung thửa thì lặp thông tin thửa, không cộng diện tích.',
    'GĐ 5 sẽ ghi vào DoiChieu mọi ô người kiểm sửa khác giá trị máy đọc (cũ → mới) cùng Ghi chú người kiểm.',
]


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


def _cell_value(col, v):
    if v in ('', None):
        return None
    if col in DATE_COLS:
        if isinstance(v, date):
            return datetime(v.year, v.month, v.day)
        return None
    if col in NUM_COLS:
        try:
            return float(v)
        except (TypeError, ValueError):
            return None
    return str(v)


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
    Vàng: thiếu một trường quan trọng (KEY_COLS), ô độ tin cậy thấp, hoặc vấn đề tự phát hiện nói đọc mờ / viết tay."""
    empty = {c for c in KEY_COLS if r.get(c) in ('', None)}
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
        missing = {k for k in ('C', 'D', 'I', 'J') if r.get(k) in ('', None)}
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
            if cell.value is None and c in KEY_COLS or _low_conf(r, c) or c in missing:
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

    ws2 = wb.create_sheet('File bỏ qua - cảnh báo')
    ws2.append(['Mã hồ sơ', 'Tên file', 'Trạng thái', 'Lý do', 'Cảnh báo'])
    for s in skipped:
        ws2.append([_sach(s.get(k, '')) for k in ('ma_ho_so', 'ten_file', 'trang_thai', 'ly_do', 'canh_bao')])
    ws3 = wb.create_sheet('Hồ sơ')
    ws3.append(['Mã hồ sơ', 'GCN', 'GT'])
    for ma, (n_gcn, n_gt) in ho_so_counts.items():
        ws3.append([ma, n_gcn, n_gt])
    ws4 = wb.create_sheet('HƯỚNG DẪN')
    for line in GUIDE:
        ws4.append([line])
    ws4.column_dimensions['A'].width = 130
    wb.save(path)


def _norm_read(col, v):
    if v is None:
        return ''
    if col in DATE_COLS:
        if isinstance(v, datetime):
            return v.date()
        if isinstance(v, date):
            return v
        return ''          # chuỗi ngày không đầy đủ: để trống, người kiểm ghi chú
    if col in NUM_COLS:
        try:
            return float(v)
        except (TypeError, ValueError):
            return ''
    s = str(v).strip()
    if col in TEXT_COLS and s.endswith('.0') and s[:-2].isdigit():
        s = s[:-2]
    return s


def data_header(c, name):
    """Tiêu đề cột dữ liệu trong bảng: 'C · Số phát hành GCN'; cột nội bộ ('_thoi_han') chỉ ghi tên."""
    return f'{c} · {name}' if not c.startswith('_') else name


def _header_map(ws):
    """{tiêu đề: chỉ số cột 1-based} của dòng 1."""
    return {str(c.value).strip(): i for i, c in enumerate(ws[1], 1) if c.value not in (None, '')}


def _number_format(c):
    return 'dd/mm/yyyy' if c in DATE_COLS else '@' if c in TEXT_COLS else '0.0' if c in NUM_COLS else None


def read_review(path, full=False):
    """→ danh sách dict: {'_id', '_ma_ho_so', '_trang_thai', '_ghi_chu_kiem', <cột dữ liệu>...} theo thứ tự bảng.
    full=True (giao diện web) thêm: '_row' (dòng Excel), '_phan_loai', '_rel', '_issues', '_file_gcn', '_file_gt',
    '_so_trang', '_yellow' (tập cột đang tô vàng). GĐ 5 dùng dạng mặc định, không đổi hành vi."""
    wb = openpyxl.load_workbook(path, data_only=True)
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
    for r in range(2, ws.max_row + 1):
        cells = ws[r]
        if all(c.value in (None, '') for c in cells):
            continue
        g = lambda i: cells[i - 1].value  # noqa: E731
        rec = {
            '_id': str(g(hm['ID dòng']) or '').strip(),
            '_ma_ho_so': str(g(hm['Mã hồ sơ']) or '').strip(),
            '_trang_thai': str(g(hm['Trạng thái rà soát']) or STATUS_CHUA).strip() or STATUS_CHUA,
            '_ghi_chu_kiem': str(g(hm['Ghi chú người kiểm']) or '').strip() if 'Ghi chú người kiểm' in hm else '',
        }
        for c, i in data_idx.items():
            rec[c] = _norm_read(c, g(i))
        if full:
            rec['_row'] = r
            for k, h in meta.items():
                rec[k] = str(g(hm[h]) or '').strip() if h in hm else ''
            rec['_yellow'] = {c for c, i in data_idx.items()
                              if (cells[i - 1].fill is not None and cells[i - 1].fill.fgColor is not None
                                  and str(cells[i - 1].fill.fgColor.rgb).endswith('FFFF00'))}
        out.append(rec)
    return out


def update_review(path, changes, new_rows=(), backup_dir=None):
    """Ghi sửa đổi của người kiểm vào bảng đang có, giữ nguyên định dạng/dropdown/ô vàng.

    changes: {ID dòng: {'_trang_thai'|'_ghi_chu'|<chữ cột>: giá trị}} — tìm dòng theo ID (người dùng có thể đã sắp xếp
    trong Excel). new_rows: dict có '_ma_ho_so' + cột dữ liệu (+ '_trang_thai', '_ghi_chu'); ID sinh "<mã>#tay<n>".
    Ném KeyError khi ID không có, PermissionError khi file đang mở. Trả (số dòng sửa, số dòng thêm)."""
    import os
    import shutil
    from datetime import datetime as _dt

    path = Path(path)
    wb = openpyxl.load_workbook(path)
    ws = wb[SHEET]
    hm = _header_map(ws)
    col_of = {'_trang_thai': hm['Trạng thái rà soát'], '_ghi_chu': hm['Ghi chú người kiểm']}
    col_of.update({c: hm[data_header(c, name)] for c, name in DATA_COLUMNS if data_header(c, name) in hm})
    id_col = hm['ID dòng']
    rows_by_id = {}
    for r in range(2, ws.max_row + 1):
        v = ws.cell(r, id_col).value
        if v not in (None, ''):
            rows_by_id[str(v).strip()] = r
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
        n = sum(1 for k in rows_by_id if k.startswith(f'{ma}#tay')) + 1
        new_id = f'{ma}#tay{n}'
        r = ws.max_row + 1
        ws.cell(r, id_col).value = new_id
        ws.cell(r, hm['Mã hồ sơ']).value = ma
        if 'Quan hệ theo tài liệu' in hm:
            ws.cell(r, hm['Quan hệ theo tài liệu']).value = 'Dòng người kiểm thêm tay'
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
        shutil.copy2(path, Path(backup_dir) / f'{path.parent.name}_{path.stem}_{_dt.now().strftime("%Y%m%d_%H%M%S")}.xlsx')
    tmp = path.with_name(path.stem + '.tmp.xlsx')
    wb.save(tmp)
    os.replace(tmp, path)
    return len(changes), n_add
