"""Phủ quy chủ lên danh sách phân loại (PHAN_LOAI_DAT.xlsx của một phiên Bước 1) — bản cho Google Sheet "Danh sách phân loại" và nút Tải
về của trang Chạy bước Excel (trung_tam/phan_loai_sheet.py; 21/11/2026 — người dùng: "khi quy chủ trên bản đồ thì cũng ghi vào danh sách
phân loại").

Như scripts/quy_chu.ap_dung của chế độ máy: giá trị quy chủ mới nhất của từng thửa (Tên chủ / Ghi chú sửa trên bản đồ, Thông tin chủ do
trang Nhập đơn tự điền) ghi vào MỌI sheet có cột 'Mã tờ-thửa' và cột đó (sheet của thửa + TỔNG HỢP). Khác chế độ máy: không sửa file Bước
1 trong kho tệp (mỗi lần quy chủ sẽ là một bản file mới trên Drive) — chỉ dựng một BẢN PHỦ khi cần; ô có quy chủ chữ đỏ đậm; thêm tab
TAB_QUY_CHU liệt kê mọi thửa đã quy chủ (kể cả thửa ngoài danh sách phân loại — chỉ để nhận diện, không ghi vào các sheet).

Thửa ĐÃ CÓ HỒ SƠ (21/11/2026 — người dùng: "những thửa đã có hồ sơ được bôi vàng hết chưa đã ghi tên hồ sơ chưa"; chốt: vàng cả dòng,
tính cả hồ sơ GCN/GT lẫn đơn ĐKĐĐ): thửa sổ theo dõi ghi đã nộp hồ sơ GCN/GT hoặc đơn ĐKĐĐ (`ho_so` — trung_tam/phan_loai_sheet.ho_so)
tô vàng cả dòng ở mọi sheet có thửa, cột "Tên hồ sơ" ghi mã hồ sơ GCN/GT và / hoặc mã đơn (cách nhau "; "); thửa đã nộp mà sổ không có
mã thì chỉ tô, giữ ô cũ.

Bản Rust cùng đầu vào, cùng kết quả: rust/crates/phu_phan_loai (phan_loai_sheet._phu dùng khi máy chủ có, hỏng thì lùi về đây). Sửa quy tắc ở
đây thì sửa cả bản đó.

Chạy ở TIẾN TRÌNH RIÊNG (`python -m trung_tam.phan_loai_phu <vào.xlsx> <quy_chu.json> <ra.xlsx>`): openpyxl nạp + ghi lại file Cẩm Lý
(4,5 MB, ~50.000 dòng) mất ~20 giây trên máy bàn, giữ GIL suốt lúc đó — chạy trong tiến trình API thì mọi yêu cầu khác chậm theo. Chỉ cần
openpyxl, không nạp config / CSDL."""

import io
import json
import sys
import unicodedata

import openpyxl
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter

COLUMN_CODE = 'Mã tờ-thửa'
COLUMN_EDIT = ('Tên chủ', 'Ghi chú', 'Thông tin chủ')           # = scripts/quy_chu.COLUMN_EDIT = trung_tam/ban_do.COT_QUY_CHU
COLUMN_DOSSIER = 'Tên hồ sơ'
ABSENT_SHEET = PatternFill('solid', fgColor='FFF2CC')            # cả dòng thửa đã có hồ sơ
OWNER_ASSIGNMENT_FONT = Font(color='C00000', bold=True)               # ô đã quy chủ
TAB_OWNER_ASSIGNMENT = 'Quy chủ trên bản đồ'
_TAB_COLUMNS = [COLUMN_CODE, *COLUMN_EDIT, 'Sửa lúc', 'Trong danh sách phân loại']
_TAB_WIDTHS = {COLUMN_CODE: 14, 'Tên chủ': 30, 'Ghi chú': 30, 'Thông tin chủ': 40, 'Sửa lúc': 20, 'Trong danh sách phân loại': 26}
CO, NO_REPLACE, OUTSIDE = 'Có', 'Không thấy trong file', 'Ngoài danh sách phân loại'


def _text(value):
    return '' if value is None else unicodedata.normalize('NFC', str(value)).strip()


def _force_text(cell):
    """Ô mang chữ bắt đầu bằng '=' giữ là chữ, không thành công thức (giá trị quy chủ do người gõ)."""
    if isinstance(cell.value, str) and cell.value.startswith('='):
        cell.data_type = 's'


def _header_columns(ws):
    """(số dòng tiêu đề, {tên cột: chỉ số 1-based}) — tiêu đề là dòng có ô 'Mã tờ-thửa' trong 3 dòng đầu (file Bước 1: dòng 2)."""
    for index, row in enumerate(ws.iter_rows(min_row=1, max_row=3, values_only=True), 1):
        names = [_text(value) for value in row]
        if COLUMN_CODE in names:
            return index, {name: position + 1 for position, name in enumerate(names) if name}
    return None, {}


def overlay(data, inside, outside, records=None):
    """data: bytes xlsx Bước 1; inside: {mã: {cột của COT_SUA: giá trị, 'Thời điểm': …}} quy chủ của thửa trong danh sách; outside: như vậy
    cho thửa ngoài danh sách; records: {mã: mã hồ sơ ('' = đã nộp mà sổ không ghi mã)} thửa đã có hồ sơ → (bytes xlsx đã phủ, {'o': số ô
    quy chủ, 'thua': số thửa quy chủ có trong file, 'thieu': số mã quy chủ không thấy, 'ho_so': số thửa có hồ sơ thấy trong file})."""
    inside = {_text(key): value for key, value in inside.items()}
    records = {_text(key): _text(value) for key, value in (records or {}).items()}
    records_found = set()
    wb = openpyxl.load_workbook(io.BytesIO(data))
    if TAB_OWNER_ASSIGNMENT in wb.sheetnames:                             # bản đã phủ đưa vào lại: dựng tab mới
        del wb[TAB_OWNER_ASSIGNMENT]
    found, cell_count = set(), 0
    for ws in wb.worksheets:
        header_row, columns = _header_columns(ws)
        if not header_row or COLUMN_CODE not in columns:
            continue
        column_count = max(columns.values())
        for row in ws.iter_rows(min_row=header_row + 1):
            if columns[COLUMN_CODE] > len(row):
                continue
            code = _text(row[columns[COLUMN_CODE] - 1].value)
            if code in records:
                records_found.add(code)
                for cell in row[:column_count]:
                    cell.fill = ABSENT_SHEET
                if records[code] and COLUMN_DOSSIER in columns and columns[COLUMN_DOSSIER] <= len(row):
                    cell = row[columns[COLUMN_DOSSIER] - 1]
                    cell.value = records[code]
                    _force_text(cell)
            if code not in inside:
                continue
            found.add(code)
            for column in COLUMN_EDIT:
                if column not in inside[code] or column not in columns or columns[column] > len(row):
                    continue
                cell, new_value = row[columns[column] - 1], _text(inside[code][column])
                if _text(cell.value) != new_value:
                    cell.value = new_value or None
                    _force_text(cell)
                cell.font = OWNER_ASSIGNMENT_FONT
                cell_count += 1
    ws = wb.create_sheet(TAB_OWNER_ASSIGNMENT)
    ws.append(_TAB_COLUMNS)
    for cell in ws[1]:
        cell.font = Font(bold=True)
    for code, entry, status in sorted([(key, entry, CO if key in found else NO_REPLACE) for key, entry in inside.items()]
                               + [(_text(key), entry, OUTSIDE) for key, entry in outside.items()]):
        ws.append([code, *(_text(entry.get(column)) or None for column in COLUMN_EDIT), _text(entry.get('Thời điểm')) or None, status])
        for cell in ws[ws.max_row]:
            _force_text(cell)
    for position, column in enumerate(_TAB_COLUMNS, 1):
        ws.column_dimensions[get_column_letter(position)].width = _TAB_WIDTHS[column]
    ws.freeze_panes = 'A2'
    buffer = io.BytesIO()
    wb.save(buffer)
    wb.close()
    return buffer.getvalue(), {'o': cell_count, 'thua': len(found), 'thieu': len(set(inside) - found), 'ho_so': len(records_found)}


def main(argv=None):
    input_path, overlay_path, output_path = (argv or sys.argv[1:])[:3]
    with open(overlay_path, encoding='utf-8') as handle:
        overlay_value = json.load(handle)
    with open(input_path, 'rb') as handle:
        output, result = overlay(handle.read(), overlay_value.get('can') or {}, overlay_value.get('ngoai') or {}, overlay_value.get('ho_so') or {})
    with open(output_path, 'wb') as handle:
        handle.write(output)
    print(json.dumps(result))


if __name__ == '__main__':
    main()
