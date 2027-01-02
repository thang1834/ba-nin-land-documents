"""Lõi đồng bộ trạng thái đơn + quy chủ CSDL → sheet TDP Việt Yên (D2, 15/12/2026; quy chủ 19/12/2026) — dùng chung máy chủ + script.

Mặc định CHỈ chạy thử (dry-run). Ghi thật chỉ khi truyền --ghi-that kèm --xac-nhan-ghi-that, và chỉ ghi
vào bản sao .xlsx tại máy (tải tươi từ Drive trước, tải lên lại sau là bước tay có kiểm chứng riêng).

Trạng thái đơn đánh dấu trên bản đồ nằm ở bảng quy_chu_sua của máy chủ trung tâm (gia_tri: 'Trạng thái đơn',
'In lại', 'Ghi chú đơn' — trung_tam/ban_do.py O_TRANG_THAI_DON, migration 0008/0009). Lệnh day_len kéo các ô
này về nhật ký quy chủ của máy quản trị (ban_do/nhat_ky_quy_chu.xlsx) cùng quy chủ, nhưng quy_chu.moi_nhat
bỏ qua chúng (COT_SUA không có hai cột này) nên sheet TDP trên Drive không tự đổi theo. Module này lập
KẾ HOẠCH ghi từ trạng thái phía CSDL sang sheet TDP để người quản trị xem trước. Ghi thật (khi được xác
nhận): sao lưu bản sao tại máy → kiểm ô chưa đổi từ lúc lập kế hoạch → ghi sheet nguồn → khôi phục
autoFilter/filter views nguyên văn → đọc lại đối chiếu → mới lưu mốc (docs/dong-bo-trang-thai-don-sheet.md).

Luật an toàn (kế hoạch D2 + chốt khi triển khai):
- Chỉ đồng bộ 'Trạng thái đơn' → cột 'Trạng thái', 'In lại' → cột 'In lại' và 'Tên chủ' (quy chủ trên
  bản đồ) → cột 'Thông tin chủ' của sheet NGUỒN ('Đất ở', 'Đất NN', 'Đất khác' nếu có). Không bao giờ
  ghi 'Chi tiết' (công thức lookup), 'Tổng hợp', 'Danh mục', 'Đã loại bỏ', sheet 'Quy chủ' (cấu trúc
  riêng của Mỏ Thổ, Chi tiết lookup trỏ vào đó cho thửa liệt kê — chưa xác định từ code nên không ghi,
  tên chủ vẫn vào sheet nguồn) hay sheet trùng như 'Đất NN trừ tờ 126'. 'Ghi chú' quy chủ và
  'Ghi chú đơn' không đồng bộ (D5).
- Tên chủ CHỈ đẩy CSDL → sheet, không kéo ngược: sheet giữ tên chủ ghi cũ của hầu hết thửa, kéo ngược
  theo luật chưa-mốc/CSDL-trống sẽ biến tên cũ thành quy chủ hàng loạt. DB là nguồn sự thật.
- Cột dò theo dòng tiêu đề của từng sheet, không ghim chữ cái cột: 'In lại' là cột P ở file Mỏ Thổ nhưng
  cột Q ở các file TDP còn lại. Tờ/thửa lấy cặp 'Số tờ bản đồ'/'Số thứ tự thửa đất' đầu tiên (2 cấp).
- Ô phía CSDL trống ('chưa đánh dấu') mà chưa có mốc đồng bộ thì BỎ QUA, không xóa trạng thái sẵn có trên
  sheet: sheet đang là nơi giữ trạng thái của hàng trăm thửa chưa từng đánh dấu trên bản đồ. Riêng
  'Tên chủ' trống thì luôn bỏ qua, kể cả đã có mốc — chưa quy chủ không phải lệnh xóa tên chủ trên sheet.
- DB THẮNG khi xung đột (Walter chốt 15/12/2026): giá trị phía CSDL đã đánh dấu (khác trống) ghi đè ô
  sheet kể cả khi chưa có mốc hay ô sheet đã sửa tay từ lần đồng bộ trước; các ô đè như vậy vẫn liệt kê
  trong kế hoạch với 'xung_dot' để duyệt diff trước khi ghi thật. Ô đã giống nhau thì ghi nhận để gieo mốc.
- DB thắng không áp cho ô CSDL trống chưa có mốc (chưa đánh dấu ≠ lệnh xóa, xem trên) và không áp cho
  lệnh xóa trắng khi ô sheet đã sửa tay khác mốc: hai trường hợp đó vẫn bỏ qua + liệt kê.
- Thửa không thấy ở sheet nguồn, thấy ở từ hai dòng nguồn trở lên, TDP chưa có file, giá trị phía CSDL
  ngoài danh mục, ô sheet là công thức: đều bỏ qua + liệt kê lý do, không đoán.
"""

import hashlib
import io
import json
import zipfile
from datetime import datetime
from xml.etree import ElementTree as ET
import unicodedata
from pathlib import Path

import openpyxl
from openpyxl.utils import get_column_letter

from trung_tam.sheet_tdp import DEFAULT_TDP_FILES

# Cùng danh mục với trung_tam/ban_do.py TRANG_THAI_DON / IN_LAI (gồm 'đất đấu thầu' từ migration 0009);
# '' = chưa đánh dấu. Test giữ khớp bằng cách đọc hai hằng này, không nhập trung_tam (script máy quản trị).
FORM_STATUS = ('', 'đã thu đơn', 'đã thu hồi', 'đã scan gcn', 'đã kiểm, chưa ký', 'bán', 'đất đấu thầu')
REPRINT = ('', 'đã in', 'chưa in')
# Cột phía CSDL/nhật ký → (cột trên sheet TDP, danh mục giá trị được phép; None = chữ tự do, không danh mục)
COLUMN_SYNC = {'Trạng thái đơn': ('Trạng thái', FORM_STATUS), 'In lại': ('In lại', REPRINT),
               'Tên chủ': ('Thông tin chủ', None)}
# Cột được kéo ngược sheet → CSDL: chỉ trạng thái đơn. Tên chủ không kéo (xem docstring đầu file).
COLUMN_PULL = {cot: v for cot, v in COLUMN_SYNC.items() if cot != 'Tên chủ'}
SHEET_SOURCE = ('Đất ở', 'Đất NN', 'Đất khác')
OUTSIDE_LIST = 'Ngoài danh sách phân loại'   # = quy_chu.OUTSIDE_LIST: thửa ngoài danh sách phân loại, TDP thường trống

# Ánh xạ TDP → file Drive: trung_tam/sheet_tdp.py (dùng chung với nút "Mở Google Sheets" trên bản đồ).
# Ghi đè/thêm bằng --cau-hinh (JSON cùng dạng).


def normalize(v):
    """Giá trị ô → chữ NFC đã cắt khoảng trắng; None → ''. Số nguyên dạng 251.0 → '251' (mã tờ-thửa)."""
    if v is None:
        return ''
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    return unicodedata.normalize('NFC', str(v)).strip()


def _code(sheet, parcel):
    sheet, parcel = normalize(sheet), normalize(parcel)
    return f'{sheet}_{parcel}' if sheet and parcel else ''


# ------------------------------------------------------------------ phía CSDL (đã kéo về máy quản trị)
def read_log(path):
    """Nhật ký quy chủ của máy quản trị (sau day_len) → {(tdp, mã): {cột CSDL: giá trị mới nhất}}.

    Chỉ lấy các cột đồng bộ (trạng thái đơn + Tên chủ); 'Ghi chú đơn'/'Ghi chú' bỏ qua. Mới nhất theo cột Thời điểm (chữ
    'YYYY-MM-DD HH:MM:SS' so sánh được), hòa thì dòng sau thắng — như quy_chu.moi_nhat."""
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        ws = wb['NHAT KY'] if 'NHAT KY' in wb.sheetnames else wb[wb.sheetnames[0]]
        rows = ws.iter_rows(values_only=True)
        header = [normalize(c) for c in next(rows, ())]
        idx = {name: i for i, name in enumerate(header)}
        missing = [c for c in ('Thời điểm', 'TDP', 'Mã tờ-thửa', 'Cột', 'Mới') if c not in idx]
        if missing:
            raise ValueError(f'{path}: nhật ký thiếu cột {", ".join(missing)} — đúng file ban_do/nhat_ky_quy_chu.xlsx chưa?')
        out, time = {}, {}
        for r in rows:
            column = normalize(r[idx['Cột']])
            if column not in COLUMN_SYNC:
                continue
            ma, tdp = normalize(r[idx['Mã tờ-thửa']]), normalize(r[idx['TDP']])
            if not ma:
                continue
            key, time_point = (tdp, ma, column), normalize(r[idx['Thời điểm']])
            if key in time and time_point < time[key]:
                continue
            time[key] = time_point
            out.setdefault((tdp, ma), {})[column] = normalize(r[idx['Mới']])
        return out
    finally:
        wb.close()


def read_server_json(path):
    """Bản xuất quy_chu_sua dạng ds_quy_chu_sua ([{'ma', 'gia_tri': {'TDP', 'Trạng thái đơn', 'In lại', …}}])
    → cùng dạng read_journal. Dùng khi muốn dry-run thẳng từ dữ liệu máy chủ mà chưa qua day_len."""
    items = json.loads(Path(path).read_text(encoding='utf-8'))
    if isinstance(items, dict):
        items = items.get('ds') or items.get('quy_chu_sua') or []
    out = {}
    for r in items:
        g = r.get('gia_tri') or {}
        ma = normalize(r.get('ma') or r.get('ma_to_thua'))
        if not ma:
            continue
        cell = {column: normalize(g[column]) for column in COLUMN_SYNC if column in g}
        if cell:
            out[(normalize(g.get('TDP')), ma)] = cell
    return out


# ------------------------------------------------------------------ phía sheet TDP (bản sao .xlsx tại máy)
def read_tdp_sheet(path):
    """File sheet TDP (.xlsx tải về máy) → {mã tờ-thửa: [{'sheet', 'dong', 'o': {cột sheet: {'dia_chi',
    'gia_tri', 'cong_thuc'}}}]} chỉ từ sheet nguồn. Dòng tiêu đề dò trong 5 dòng đầu (có 'Trạng thái' +
    'In lại'); tờ/thửa lấy cặp 'Số tờ bản đồ'/'Số thứ tự thửa đất' đầu tiên (2 cấp). Thửa trùng nhiều dòng
    nguồn giữ cả để bên gọi bỏ qua. Đọc một lượt iter_rows (cell() trên read_only quét lại từ đầu mỗi ô)."""
    wb = openpyxl.load_workbook(io.BytesIO(path) if isinstance(path, (bytes, bytearray)) else path, read_only=True, data_only=False)
    try:
        out = {}
        for sn in SHEET_SOURCE:
            if sn not in wb.sheetnames:
                continue
            column = None
            for r, row in enumerate(wb[sn].iter_rows(values_only=True), 1):
                if column is None:
                    if r > 5:
                        break
                    name = [normalize(c) for c in row]
                    if all(c in name for c in ('Trạng thái', 'In lại', 'Số tờ bản đồ', 'Số thứ tự thửa đất')):
                        column = {c: name.index(c) for c in ('Trạng thái', 'In lại', 'Số tờ bản đồ', 'Số thứ tự thửa đất')}
                        if 'Thông tin chủ' in name:      # cột chủ sheet nguồn; thiếu thì lap_ke_hoach bỏ qua riêng cột này
                            column['Thông tin chủ'] = name.index('Thông tin chủ')
                    continue
                ma = _code(row[column['Số tờ bản đồ']], row[column['Số thứ tự thửa đất']])
                if not ma:
                    continue
                cell = {}
                for column_sheet in ('Trạng thái', 'In lại', 'Thông tin chủ'):
                    if column_sheet not in column:
                        cell[column_sheet] = {'dia_chi': None, 'gia_tri': '', 'cong_thuc': False}
                        continue
                    v = row[column[column_sheet]]
                    port_real = isinstance(v, str) and v.startswith('=')
                    cell[column_sheet] = {'dia_chi': f'{get_column_letter(column[column_sheet] + 1)}{r}',
                                    'gia_tri': '' if port_real else normalize(v), 'cong_thuc': port_real}
                out.setdefault(ma, []).append({'sheet': sn, 'dong': r, 'o': cell})
        return out
    finally:
        wb.close()


# ------------------------------------------------------------------ lập kế hoạch (dry-run)
def timestamp_lock(tdp, ma, column_sheet):
    return f'{tdp}|{ma}|{column_sheet}'


def make_plan(side_db, sheet_by_tdp, timestamp=None, file_tdp=None):
    """Kế hoạch đồng bộ (không ghi gì) → báo cáo dict: 'se_ghi', 'bo_qua' (kèm 'loai' + 'ly_do'),
    'giong_nhau' (số ô), 'moc_de_xuat' (mốc sau khi ghi thành công — chỉ lưu mốc khi đã ghi + kiểm chứng
    thật, dry-run không tự lưu). phia_csdl = read_journal/doc_json_may_chu; sheet_theo_tdp = {tdp: doc_sheet_tdp};
    moc = {'o': {khoa_moc: giá trị sheet lần đồng bộ trước}} hoặc None."""
    timestamp_cell = dict((timestamp or {}).get('o') or {})
    file_tdp = DEFAULT_TDP_FILES if file_tdp is None else file_tdp
    will_write, remove_through, same = [], [], 0
    timestamp_new = dict(timestamp_cell)

    def bo(tdp, ma, kind, ly_do, **add):
        remove_through.append({'tdp': tdp, 'ma': ma, 'loai': kind, 'ly_do': ly_do, **add})

    for (tdp, ma), cell_db in sorted(side_db.items()):
        if not tdp:
            bo(tdp, ma, 'khong_ro_tdp', 'Phía CSDL không ghi TDP (thửa ngoài danh sách phân loại?) — không biết ghi file nào.')
            continue
        if tdp not in file_tdp:
            bo(tdp, ma, 'tdp_chua_co_file', f'TDP {tdp} chưa có file sheet trạng thái trong ánh xạ — chưa đồng bộ.')
            continue
        if tdp not in sheet_by_tdp:
            bo(tdp, ma, 'chua_cung_cap_tep', f'Chưa cung cấp bản sao .xlsx của TDP {tdp} (--tep) để đối chiếu.')
            continue
        row_list = sheet_by_tdp[tdp].get(ma) or []
        if not row_list:
            bo(tdp, ma, 'khong_thay_tren_sheet', f'Không thấy thửa {ma} ở sheet nguồn của TDP {tdp}.')
            continue
        if len(row_list) > 1:
            place = ', '.join(f'{d["sheet"]} dòng {d["dong"]}' for d in row_list)
            bo(tdp, ma, 'trung_dong_nguon', f'Thửa {ma} có {len(row_list)} dòng nguồn ({place}) — không đoán dòng nào.')
            continue
        row = row_list[0]
        for column_db, (column_sheet, list_item) in COLUMN_SYNC.items():
            if column_db not in cell_db:
                continue
            new, cell = cell_db[column_db], row['o'][column_sheet]
            old, key = cell['gia_tri'], timestamp_lock(tdp, ma, column_sheet)
            shared = {'cot': column_sheet, 'sheet': row['sheet'], 'dia_chi': cell['dia_chi'],
                     'tren_sheet': old, 'phia_csdl': new, 'moc': timestamp_cell.get(key)}
            if cell['dia_chi'] is None:
                bo(tdp, ma, 'thieu_cot_sheet',
                   f'Sheet {row["sheet"]} không có cột {column_sheet} — không biết ghi ô nào.', **shared)
            elif list_item is not None and new not in list_item:
                bo(tdp, ma, 'gia_tri_la', f'Giá trị phía CSDL {new!r} ngoài danh mục cột {column_sheet}.', **shared)
            elif cell['cong_thuc']:
                bo(tdp, ma, 'o_cong_thuc', f'Ô {row["sheet"]}!{cell["dia_chi"]} là công thức — không ghi đè.', **shared)
            elif old == new:
                same += 1
                timestamp_new[key] = old
            elif not new and (key not in timestamp_cell or column_db == 'Tên chủ'):
                bo(tdp, ma, 'chua_danh_dau',
                   'Phía CSDL trống/chưa quy chủ — giữ giá trị sẵn có trên sheet, không xóa.', **shared)
            elif not new and old != timestamp_cell[key]:
                bo(tdp, ma, 'xung_dot_xoa_trang',
                   f'Phía CSDL xóa trắng nhưng ô sheet đã sửa tay từ lần đồng bộ trước (mốc {timestamp_cell[key]!r}, '
                   f'nay {old!r}) — DB thắng không áp cho lệnh xóa, giữ nguyên xử lý tay.', **shared)
            else:
                # DB thắng: giá trị đã đánh dấu ghi đè kể cả chưa mốc / đã sửa tay; vẫn đánh dấu xung đột
                # trong kế hoạch để bảng diff duyệt trước khi ghi thật thấy rõ ô nào bị đè.
                conflict = ''
                if old and key not in timestamp_cell:
                    conflict = 'chua_co_moc'
                elif key in timestamp_cell and old != timestamp_cell[key]:
                    conflict = 'sua_tay_sau_moc'
                will_write.append({'tdp': tdp, 'ma': ma, **shared, **({'xung_dot': conflict} if conflict else {})})
                timestamp_new[key] = new
    return {'se_ghi': will_write, 'bo_qua': remove_through, 'giong_nhau': same,
            'moc_de_xuat': {'phien_ban': 1, 'o': timestamp_new}}


# ------------------------------------------------------------------ ghi thật (bản sao tại máy)
# openpyxl mở-lưu làm mất/méo autoFilter, filter views (customSheetViews) và extLst của sheet TDP;
# khôi phục nguyên văn ba phần tử này từ file gốc ở tầng XML sau khi ghi ô.
_NS = 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'
_R_NS = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'
_KEPT_ELEMENT = ('autoFilter', 'customSheetViews', 'extLst')
# Thứ tự phần tử con của <worksheet> theo lược đồ OOXML (rút gọn các phần tử hay gặp) để chèn đúng chỗ.
_WS_ORDER = ('sheetPr', 'dimension', 'sheetViews', 'sheetFormatPr', 'cols', 'sheetData', 'sheetCalcPr',
              'sheetProtection', 'protectedRanges', 'scenarios', 'autoFilter', 'sortState', 'dataConsolidate',
              'customSheetViews', 'mergeCells', 'phoneticPr', 'conditionalFormatting', 'dataValidations',
              'hyperlinks', 'printOptions', 'pageMargins', 'pageSetup', 'headerFooter', 'rowBreaks',
              'colBreaks', 'customSheetProps', 'cellWatches', 'ignoredErrors', 'smartTags', 'drawing',
              'legacyDrawing', 'drawingHF', 'picture', 'oleObjects', 'controls', 'webPublishItems',
              'tableParts', 'extLst')


def _local_name(tag):
    return tag.rsplit('}', 1)[-1]


def _sheet_path_in_zip(zf):
    """{tên sheet: đường dẫn xl/worksheets/*.xml} qua workbook.xml + quan hệ, không đoán sheet1/2/3."""
    ET.register_namespace('', _NS)
    ET.register_namespace('r', _R_NS)
    wb = ET.fromstring(zf.read('xl/workbook.xml'))
    rels = ET.fromstring(zf.read('xl/_rels/workbook.xml.rels'))
    targets = {r.get('Id'): r.get('Target') for r in rels}
    out = {}
    for sh in wb.iter(f'{{{_NS}}}sheet'):
        target = targets.get(sh.get(f'{{{_R_NS}}}id'), '').lstrip('/')
        out[sh.get('name')] = target if target.startswith('xl/') else 'xl/' + target
    return out


def _restore_kept_element(root_bytes, new_bytes):
    """Bytes .xlsx sau openpyxl → bytes đã khôi phục autoFilter/customSheetViews/extLst nguyên văn từ gốc."""
    ET.register_namespace('', _NS)
    ET.register_namespace('r', _R_NS)
    with zipfile.ZipFile(io.BytesIO(root_bytes)) as zg, zipfile.ZipFile(io.BytesIO(new_bytes)) as zm:
        path_root, path_new = _sheet_path_in_zip(zg), _sheet_path_in_zip(zm)
        replace = {}
        for name, path in path_new.items():
            if name not in path_root:
                continue
            root = ET.fromstring(zg.read(path_root[name]))
            keep = { _local_name(e.tag): e for e in root if _local_name(e.tag) in _KEPT_ELEMENT }
            if not keep:
                continue
            new = ET.fromstring(zm.read(path))
            for e in list(new):
                if _local_name(e.tag) in _KEPT_ELEMENT:
                    new.remove(e)
            for name_pt, e in keep.items():
                position = len(new)
                for i, remaining in enumerate(new):
                    if _WS_ORDER.index(_local_name(remaining.tag)) > _WS_ORDER.index(name_pt) \
                            if _local_name(remaining.tag) in _WS_ORDER else False:
                        position = i
                        break
                new.insert(position, e)
            replace[path] = ET.tostring(new, encoding='UTF-8', xml_declaration=True)
        if not replace:
            return new_bytes
        count = io.BytesIO()
        with zipfile.ZipFile(count, 'w', zipfile.ZIP_DEFLATED) as zd:
            for item in zm.infolist():
                zd.writestr(item, replace.get(item.filename, zm.read(item.filename)))
        return count.getvalue()


def write_real(path, will_write, folder_backup, time=None):
    """Ghi các ô se_ghi (của đúng một TDP/file) vào bản sao .xlsx tại máy. Trả dict kết quả.

    Hàng rào: (1) ô hiện tại phải còn đúng 'tren_sheet' của kế hoạch — đổi từ lúc dry-run thì dừng,
    không ghi ô nào; (2) sao lưu file gốc (hậu tố ngày-giờ + checksum) trước khi ghi; (3) chỉ ghi
    sheet nguồn trong kế hoạch; (4) khôi phục autoFilter/filter views nguyên văn; (5) đọc lại đối
    chiếu từng ô đã ghi — lệch thì khôi phục từ sao lưu và báo lỗi. Tải lên Drive là bước tay riêng."""
    path = Path(path)
    root_bytes = path.read_bytes()
    current = read_tdp_sheet(path)
    for x in will_write:
        row_list = current.get(x['ma']) or []
        if len(row_list) != 1 or row_list[0]['sheet'] != x['sheet'] \
                or row_list[0]['o'][x['cot']]['dia_chi'] != x['dia_chi'] \
                or row_list[0]['o'][x['cot']]['gia_tri'] != x['tren_sheet'] \
                or row_list[0]['o'][x['cot']]['cong_thuc']:
            raise ValueError(f'{x["ma"]} {x["sheet"]}!{x["dia_chi"]} đã đổi từ lúc lập kế hoạch '
                             f'(kế hoạch {x["tren_sheet"]!r}) — dừng, chạy dry-run lại.')
    folder_backup = Path(folder_backup)
    folder_backup.mkdir(parents=True, exist_ok=True)
    first = (time or datetime.now()).strftime('%Y%m%d-%H%M%S')
    backup = folder_backup / f'{path.stem}-truoc-d2-{first}{path.suffix}'
    backup.write_bytes(root_bytes)
    wb = openpyxl.load_workbook(path)
    try:
        for x in will_write:
            wb[x['sheet']][x['dia_chi']] = x['phia_csdl'] or None
        count = io.BytesIO()
        wb.save(count)
    finally:
        wb.close()
    path.write_bytes(_restore_kept_element(root_bytes, count.getvalue()))
    after = read_tdp_sheet(path)
    mismatch = [x for x in will_write
            if (after.get(x['ma']) or [{}])[0].get('o', {}).get(x['cot'], {}).get('gia_tri') != x['phia_csdl']]
    if mismatch:
        path.write_bytes(root_bytes)
        raise ValueError(f'Đối chiếu sau ghi lệch {len(mismatch)} ô — đã khôi phục file gốc từ sao lưu {backup}.')
    return {'da_ghi': len(will_write), 'sao_luu': str(backup),
            'sha256_truoc': hashlib.sha256(root_bytes).hexdigest(),
            'sha256_sau': hashlib.sha256(path.read_bytes()).hexdigest()}


# ------------------------------------------------------------------ đẩy lên Drive từ máy chủ (nút "Đẩy lên Drive")
import base64
import os
import threading
import time

KEY_DEFAULT = '/etc/banin/tdp_drive.json'
DEFAULT_FOLDER = '/var/lib/banin/dong-bo-tdp'
MIME_XLSX = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
DRIVE_JSON_BODY_CAP = 16 * 1024 * 1024   # #1029: trần thân JSON Drive/token đọc vào RAM, như TRAN_THAN bản Rust (google/https.rs) — token + siêu dữ liệu chỉ vài KB
DRIVE_SHEET_BODY_CAP = 64 * 1024 * 1024  # #1029: trần sheet TDP xlsx tải về RAM — sheet thật vài MB, rộng hơn trần bảng nạp 30 MB / Excel máy thợ 60 MB
_TDP_LOCK = {}
_TDP_LOCK_GUARD = threading.Lock()


class SyncError(Exception):
    """Lỗi đẩy Drive có câu cho người dùng + mã HTTP gợi ý (router bọc thành ApiError)."""
    def __init__(self, status, message):
        super().__init__(message)
        self.status, self.message = status, message


def _read_capped_body(response, cap, what):
    """Đọc thân trả lời Drive theo khúc, tối đa cap byte thực (#1029): đếm byte nhận được (đã giải nén), không xét
    Content-Length — khai nhỏ / chunked không khai vẫn bị chặn, phần còn lại không đọc. Vượt trần → SyncError 502."""
    chunks, total = [], 0
    for chunk in response.iter_bytes(1024 * 1024):
        total += len(chunk)
        if total > cap:
            raise SyncError(502, f'Drive trả {what} vượt trần {cap // 1024 // 1024} MiB (#1029) — chưa ghi gì, thử lại sau.')
        chunks.append(chunk)
    return b''.join(chunks)


def _slug(tdp):
    s = unicodedata.normalize('NFD', tdp).replace('đ', 'd').replace('Đ', 'D')
    s = ''.join(c for c in s if not unicodedata.combining(c)).lower()
    return '-'.join(s.split())


def timestamp_path(tdp, folder=None):
    return Path(folder or os.environ.get('BANIN_DONG_BO_TDP_THU_MUC', DEFAULT_FOLDER)) / f'moc-{_slug(tdp)}.json'


def read_timestamp(tdp, folder=None):
    p = timestamp_path(tdp, folder)
    return json.loads(p.read_text(encoding='utf-8')) if p.exists() else None


def _tdp_lock(tdp):
    with _TDP_LOCK_GUARD:
        return _TDP_LOCK.setdefault(tdp, threading.Lock())


class DriveServiceAccount:
    """Drive API bằng service account: JWT RS256 tự ký (cryptography sẵn có), httpx sẵn có — không thêm dependency.
    Khóa JSON đọc từ BANIN_TDP_DRIVE_KHOA hoặc /etc/banin/tdp_drive.json; không hard-code, không log khóa/token."""

    def __init__(self, path_key=None, http=None):
        self.path_key = path_key or os.environ.get('BANIN_TDP_DRIVE_KHOA', KEY_DEFAULT)
        self._http = http
        self._token, self._expired = '', 0

    def _client(self):
        if self._http is None:
            import httpx
            self._http = httpx.Client(timeout=120, limits=httpx.Limits(max_keepalive_connections=20, keepalive_expiry=1.0))
        return self._http

    def _get_token(self):
        if self._token and time.time() < self._expired - 60:
            return self._token
        try:
            key = json.loads(Path(self.path_key).read_text(encoding='utf-8'))
        except OSError:
            raise SyncError(503, 'Máy chủ chưa có khóa service account Drive — chưa đẩy được.') from None
        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.hazmat.primitives.asymmetric import padding
        def b64(b):
            return base64.urlsafe_b64encode(b).rstrip(b'=').decode()
        now = int(time.time())
        first = b64(json.dumps({'alg': 'RS256', 'typ': 'JWT'}).encode())
        than = b64(json.dumps({'iss': key['client_email'], 'scope': 'https://www.googleapis.com/auth/drive',
                               'aud': 'https://oauth2.googleapis.com/token', 'iat': now, 'exp': now + 3600}).encode())
        sign = serialization.load_pem_private_key(key['private_key'].encode(), None).sign(
            f'{first}.{than}'.encode(), padding.PKCS1v15(), hashes.SHA256())
        # stream (#1029): thân token đọc theo khúc có trần, không nạp trọn thân phình vào RAM như client.post
        with self._client().stream('POST', 'https://oauth2.googleapis.com/token',
                                   data={'grant_type': 'urn:ietf:params:oauth:grant-type:jwt-bearer',
                                         'assertion': f'{first}.{than}.{b64(sign)}'}) as r:
            if r.status_code != 200:
                raise SyncError(502, 'Google từ chối khóa service account Drive — kiểm tra khóa trên máy chủ.')
            d = json.loads(_read_capped_body(r, DRIVE_JSON_BODY_CAP, 'thân token'))
        self._token, self._expired = d['access_token'], time.time() + int(d.get('expires_in', 3600))
        return self._token

    def _call(self, method, url, cap=None, what='thân trả lời', **kw):
        """Gọi Drive, trả thân (bytes) đọc theo khúc có trần cap (#1029; None → DRIVE_JSON_BODY_CAP).
        Mã lỗi xét trước khi đọc thân: thân lỗi phình không vào RAM."""
        # gộp header của chỗ gọi (update gửi Content-Type) với Authorization — truyền cả hai thành hai kwarg
        # `headers` là TypeError của httpx (lỗi 2ZYJX2, 22/12/2026: đẩy sheet lên Drive luôn 500)
        headers = {**kw.pop('headers', {}), 'Authorization': f'Bearer {self._get_token()}'}
        with self._client().stream(method, url, headers=headers, **kw) as r:
            if r.status_code in (401, 403):
                raise SyncError(403, 'Service account không có quyền với file sheet này — chia sẻ file quyền Editor cho service account rồi thử lại.')
            if r.status_code >= 400:
                raise SyncError(502, f'Drive trả lỗi {r.status_code} — chưa ghi gì, thử lại sau.')
            return _read_capped_body(r, DRIVE_JSON_BODY_CAP if cap is None else cap, what)

    def info(self, drive_id):
        return json.loads(self._call('GET', f'https://www.googleapis.com/drive/v3/files/{drive_id}',
                                     params={'fields': 'id,name,modifiedTime,md5Checksum,capabilities(canEdit)'}))

    def download(self, drive_id):
        return self._call('GET', f'https://www.googleapis.com/drive/v3/files/{drive_id}', params={'alt': 'media'},
                          cap=DRIVE_SHEET_BODY_CAP, what='sheet')

    def update(self, drive_id, place_build):
        return json.loads(self._call('PATCH', f'https://www.googleapis.com/upload/drive/v3/files/{drive_id}',
                                     params={'uploadType': 'media', 'fields': 'id,modifiedTime,md5Checksum'},
                                     content=place_build, headers={'Content-Type': MIME_XLSX}))


def _summary(report, limit=50):
    return {'se_ghi': len(report['se_ghi']), 'giong_nhau': report['giong_nhau'], 'bo_qua': len(report['bo_qua']),
            'xung_dot': sum(1 for x in report['se_ghi'] if x.get('xung_dot')),
            'chi_tiet_ghi': report['se_ghi'][:limit],
            'chi_tiet_bo_qua': [{'ma': x['ma'], 'loai': x['loai'], 'ly_do': x['ly_do']} for x in report['bo_qua'][:limit]]}


def _plan_code(tdp, md5_source, report):
    root = json.dumps({'tdp': tdp, 'md5': md5_source, 'se_ghi': report['se_ghi']}, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(root.encode()).hexdigest()


def _drive_plan(tdp, side_db, drive, folder=None):
    f = DEFAULT_TDP_FILES.get(tdp)
    if not f:
        raise SyncError(422, f'TDP {tdp} chưa có file sheet trên Drive — chưa đẩy được.')
    tt = drive.info(f['drive_id'])
    if not (tt.get('capabilities') or {}).get('canEdit'):
        raise SyncError(403, f'Service account chưa có quyền sửa file {f["ten_file"]} — chia sẻ quyền Editor rồi thử lại.')
    place_build = drive.download(f['drive_id'])
    md5 = hashlib.md5(place_build, usedforsecurity=False).hexdigest()
    if tt.get('md5Checksum') and tt['md5Checksum'] != md5:
        raise SyncError(502, 'File tải về không khớp md5 Drive báo — dừng, thử lại.')
    report = make_plan(side_db, {tdp: read_tdp_sheet(place_build)}, read_timestamp(tdp, folder))
    return f, tt, place_build, md5, report


def try_push_drive(tdp, side_db, drive=None, folder=None):
    """Chế độ thử: chỉ đọc Drive + lập kế hoạch, không ghi gì. Trả tóm tắt diff + ma_ke_hoach để xác nhận ghi."""
    drive = drive or DriveServiceAccount()
    key = _tdp_lock(tdp)
    if not key.acquire(blocking=False):
        raise SyncError(409, f'Đang có lượt đẩy sheet {tdp} chạy — đợi xong rồi thử lại.')
    try:
        f, tt, _nd, md5, report = _drive_plan(tdp, side_db, drive, folder)
        return {'tdp': tdp, 'ten_file': f['ten_file'], 'modified_time': tt.get('modifiedTime'), 'md5': md5,
                'ma_ke_hoach': _plan_code(tdp, md5, report), **_summary(report)}
    finally:
        key.release()


def _check_detail_lookup(place_build):
    """Chi tiết phải còn công thức lookup (không bị ghi giá trị cứng) sau ghi — đếm ô công thức cột Trạng thái/In lại."""
    wb = openpyxl.load_workbook(io.BytesIO(place_build), read_only=True, data_only=False)
    try:
        if 'Chi tiết' not in wb.sheetnames:
            return None
        column, count = None, 0
        for r, row in enumerate(wb['Chi tiết'].iter_rows(values_only=True), 1):
            if column is None:
                if r > 5:
                    break
                name = [normalize(c) for c in row]
                if 'Trạng thái' in name and 'In lại' in name:
                    column = (name.index('Trạng thái'), name.index('In lại'))
                continue
            count += sum(1 for i in column if isinstance(row[i], str) and row[i].startswith('='))
        return count
    finally:
        wb.close()


def write_push_drive(tdp, side_db, plan_code, drive=None, folder=None, time=None):
    """Chế độ ghi: kiểm lại md5/modifiedTime + ma_ke_hoach khớp lượt thử; lệch → dừng yêu cầu thử lại.
    Ghi bản tạm (sao lưu + kiểm chứng của ghi_that) → upload cùng file ID → tải lại kiểm chứng ô nguồn +
    Chi tiết còn lookup → mới lưu mốc. Trả kết quả kèm md5 trước/sau để router ghi nhật ký hệ thống."""
    drive = drive or DriveServiceAccount()
    folder = Path(folder or os.environ.get('BANIN_DONG_BO_TDP_THU_MUC', DEFAULT_FOLDER))
    key = _tdp_lock(tdp)
    if not key.acquire(blocking=False):
        raise SyncError(409, f'Đang có lượt đẩy sheet {tdp} chạy — đợi xong rồi thử lại.')
    try:
        f, tt, place_build, md5, report = _drive_plan(tdp, side_db, drive, folder)
        if _plan_code(tdp, md5, report) != plan_code:
            raise SyncError(409, 'Sheet hoặc dữ liệu đã đổi từ lúc xem diff — bấm Đẩy lên Drive để xem diff mới rồi xác nhận lại.')
        if not report['se_ghi']:
            return {'tdp': tdp, 'da_ghi': 0, 'md5_truoc': md5, 'md5_sau': md5, **_summary(report),
                    'cau': f'Sheet {f["ten_file"]} đã khớp CSDL — không có ô nào cần ghi.'}
        folder.mkdir(parents=True, exist_ok=True)
        temp = folder / f'{_slug(tdp)}-tam.xlsx'
        temp.write_bytes(place_build)
        result = write_real(temp, report['se_ghi'], folder / 'sao-luu', time=time)
        new = temp.read_bytes()
        after = drive.update(f['drive_id'], new)
        load_again = drive.download(f['drive_id'])
        md5_after = hashlib.md5(load_again, usedforsecurity=False).hexdigest()
        check = read_tdp_sheet(load_again)
        mismatch = [x for x in report['se_ghi']
                if (check.get(x['ma']) or [{}])[0].get('o', {}).get(x['cot'], {}).get('gia_tri') != x['phia_csdl']]
        if mismatch:
            raise SyncError(502, f'Đã upload nhưng tải lại kiểm chứng lệch {len(mismatch)} ô — chưa lưu mốc, kiểm tra file trên Drive ngay.')
        lookup = _check_detail_lookup(load_again)
        timestamp_path(tdp, folder).write_text(json.dumps(report['moc_de_xuat'], ensure_ascii=False, indent=1), encoding='utf-8')
        return {'tdp': tdp, 'da_ghi': result['da_ghi'], 'sao_luu': result['sao_luu'], 'md5_truoc': md5,
                'md5_sau': after.get('md5Checksum') or md5_after, 'modified_time_sau': after.get('modifiedTime'),
                'o_lookup_chi_tiet': lookup, **_summary(report),
                'cau': f'Đã đẩy {result["da_ghi"]} ô lên sheet {f["ten_file"]} và kiểm chứng đạt.'}
    finally:
        key.release()


# ------------------------------------------------------------------ kéo sheet → CSDL (hai chiều, 17/12/2026)
def pull_sheet_plan(tdp, side_db_day_enough, sheet, timestamp=None):
    """Kế hoạch kéo sửa tay trên sheet về CSDL theo mốc lần đồng bộ trước (không ghi gì).

    phia_csdl_day_du = {mã: {cột CSDL: giá trị hiện tại}} cho MỌI thửa của TDP (kể cả trống);
    sheet = doc_sheet_tdp(...). Luật theo từng ô, so với mốc:
    - sheet == CSDL → khớp, gieo/cập nhật mốc.
    - sheet đổi so mốc, CSDL còn bằng mốc (hoặc chưa có mốc mà CSDL trống) → kéo sheet về CSDL.
    - CSDL đổi so mốc, sheet còn bằng mốc → không kéo (lượt đẩy sẽ ghi CSDL lên sheet).
    - cả hai cùng đổi khác nhau → xung đột, DB thắng (Walter chốt 15/12): không kéo, liệt kê.
    - chưa có mốc, cả hai có giá trị khác nhau → xung đột DB thắng như trên.
    - giá trị sheet ngoài danh mục / ô công thức / trùng dòng nguồn → bỏ qua + lý do.
    - 'Tên chủ' không nằm trong kế hoạch kéo (chỉ đẩy CSDL → sheet, xem docstring đầu file).
    → {'se_keo', 'xung_dot', 'bo_qua', 'giong_nhau', 'moc_de_xuat'}; mốc đề xuất chỉ lưu sau khi
    đã áp kéo + đẩy xong (router), để lần sau phân biệt được phía nào vừa sửa."""
    timestamp_cell = dict((timestamp or {}).get('o') or {})
    timestamp_new = dict(timestamp_cell)
    will_pull, conflict, remove_through, same = [], [], [], 0
    for ma in sorted(sheet):
        row_list = sheet[ma]
        if ma not in side_db_day_enough:
            continue                       # thửa trên sheet không thuộc TDP/danh sách này — không đoán
        if len(row_list) > 1:
            remove_through.append({'ma': ma, 'loai': 'trung_dong_nguon',
                           'ly_do': f'Thửa {ma} có {len(row_list)} dòng nguồn trên sheet — không kéo.'})
            continue
        row = row_list[0]
        for column_db, (column_sheet, list_item) in COLUMN_PULL.items():
            cell = row['o'][column_sheet]
            on, db = cell['gia_tri'], normalize(side_db_day_enough[ma].get(column_db))
            key = timestamp_lock(tdp, ma, column_sheet)
            shared = {'ma': ma, 'cot_csdl': column_db, 'cot': column_sheet, 'sheet': row['sheet'],
                     'dia_chi': cell['dia_chi'], 'tren_sheet': on, 'phia_csdl': db, 'moc': timestamp_cell.get(key)}
            if cell['cong_thuc']:
                remove_through.append({**shared, 'loai': 'o_cong_thuc', 'ly_do': 'Ô sheet là công thức — không kéo.'})
            elif on not in list_item:
                remove_through.append({**shared, 'loai': 'gia_tri_la',
                               'ly_do': f'Giá trị trên sheet {on!r} ngoài danh mục cột {column_sheet} — không kéo.'})
            elif on == db:
                same += 1
                timestamp_new[key] = on
            elif key in timestamp_cell and on != timestamp_cell[key] and db == timestamp_cell[key]:
                will_pull.append(shared)
                timestamp_new[key] = on
            elif key not in timestamp_cell and not db:
                will_pull.append(shared)       # chưa mốc, CSDL trống: sheet là nơi giữ trạng thái → kéo về
                timestamp_new[key] = on
            elif key in timestamp_cell and on == timestamp_cell[key]:
                pass                       # chỉ CSDL đổi — lượt đẩy lo, mốc cập nhật ở kế hoạch đẩy
            else:
                conflict.append({**shared, 'loai': 'ca_hai_cung_sua',
                                 'ly_do': 'Cả sheet và CSDL cùng đổi khác nhau — DB thắng, giữ giá trị trên web.'})
    return {'se_keo': will_pull, 'xung_dot': conflict, 'bo_qua': remove_through, 'giong_nhau': same,
            'moc_de_xuat': {'phien_ban': 1, 'o': timestamp_new}}


def pull_from_drive(tdp, side_db_day_enough, drive=None, folder=None):
    """Đọc sheet TDP trên Drive + lập kế hoạch kéo về (không ghi CSDL, không lưu mốc — router áp dụng
    rồi đẩy ngược và mới lưu mốc gộp). Trả kế hoạch kèm md5/modified_time của file đã đọc."""
    drive = drive or DriveServiceAccount()
    f = DEFAULT_TDP_FILES.get(tdp)
    if not f:
        raise SyncError(422, f'TDP {tdp} chưa có file sheet trên Drive — chưa đồng bộ được.')
    tt = drive.info(f['drive_id'])
    place_build = drive.download(f['drive_id'])
    md5 = hashlib.md5(place_build, usedforsecurity=False).hexdigest()
    if tt.get('md5Checksum') and tt['md5Checksum'] != md5:
        raise SyncError(502, 'File tải về không khớp md5 Drive báo — dừng, thử lại.')
    kh = pull_sheet_plan(tdp, side_db_day_enough, read_tdp_sheet(place_build), read_timestamp(tdp, folder))
    return {'tdp': tdp, 'ten_file': f['ten_file'], 'modified_time': tt.get('modifiedTime'), 'md5': md5, **kh}


def save_timestamp(tdp, timestamp, folder=None):
    """Lưu mốc đồng bộ (sau khi kéo + đẩy đều xong và kiểm chứng đạt)."""
    folder = Path(folder or os.environ.get('BANIN_DONG_BO_TDP_THU_MUC', DEFAULT_FOLDER))
    folder.mkdir(parents=True, exist_ok=True)
    timestamp_path(tdp, folder).write_text(json.dumps(timestamp, ensure_ascii=False, indent=1), encoding='utf-8')
