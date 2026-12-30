"""Chia phiên Rà soát OCR cho nhiều người (chế độ máy) và gộp các bảng trả về bằng so ba chiều (13/11/2026, người dùng: "chạy bằng
local thì tôi hay chia ra cho đồng nghiệp cùng xử lý, xong sau đó merge lại hơi tốn thời gian … nên làm diffchecker để merge").

Chia: mỗi phần một ZIP (chỉ hồ sơ được giao + bảng rà soát đã lọc còn dòng của các hồ sơ đó), giải nén vào thư mục cài bản chỉ Rà soát.
Giao diện chia theo số phần, tên phần là "Phần 1", "Phần 2"… (13/11/2026, người dùng: "chia mấy phần là được, cần gì quan tâm chia cho
ai"); lõi vẫn nhận tên bất kỳ. Bảng trong ZIP mang tab ẩn `_CHIA` (mã lần chia, tên phần, mã hồ sơ được giao). Máy chính giữ `dot/<phiên>/chia/<mã lần chia>/`:
`goc.xlsx` (bảng lúc chia — bản gốc để so), `chia.json`, các ZIP.

Gộp: bảng rà soát không có cột người sửa / giờ sửa, nên so BA CHIỀU theo `ID dòng` × cột: bản gốc lúc chia, bảng chính hiện tại, từng
bảng trả về. Chỉ một bên đổi (hoặc nhiều bên đổi cùng giá trị) → tự gộp; đổi khác nhau → xung đột, người gộp chọn. Dòng thêm tay
(`<Mã>#tay<n>` mới, hoặc dòng không ID gõ trong Excel) → thêm (update_review tự đánh lại số). Dòng có ở gốc mà mất ở bảng trả về → đề
xuất xóa. Bảng không có tab `_CHIA` (chép cả phiên rồi sửa trực tiếp, không qua nút Chia): mặc định so thẳng với bảng chính hiện tại
(hai chiều — mọi ô khác coi là bảng kia sửa, dòng thiếu mặc định giữ); bảng chính đã sửa sau lúc chép thì người gộp chọn bản sao lưu lúc
chép làm bản gốc để so ba chiều.

Module thuần (không FastAPI): router ui/api/routers/ra_soat_ocr_chia_gop.py gọi vào.
"""

import json
import re
import shutil
import zipfile
from collections import Counter
from datetime import date, datetime
from pathlib import Path

import openpyxl

import excel_io
import loi_rust
from core import ra_soat
from ocr import ingest, review

SPLIT_TAB = '_CHIA'
SPLIT_DIR = 'chia'
BASE_FILE = 'goc.xlsx'
SPLIT_FILE = 'chia.json'
_LOG_DIR = 'gop_ra_soat'
COMPARE_COLUMNS = ['_trang_thai', '_ghi_chu'] + [column for column, _ in review.DATA_COLUMNS]
COLUMN_LABELS = {'_trang_thai': 'Trạng thái rà soát', '_ghi_chu': 'Ghi chú người kiểm',
            **{column: review.data_header(column, name) for column, name in review.DATA_COLUMNS}}
_MANUAL_ROW_RE = re.compile(r'.+#tay\d+')
BASE_SOURCE, MAIN_SOURCE = 'goc', 'chinh'
DELETE, KEEP = 'xoa', 'giu'


# ------------------------------------------------------------------------------------------------ giá trị ô
def cell_value(row, column):
    """Giá trị một cột của dòng read_review ('_ghi_chu' nằm ở khóa '_ghi_chu_kiem'); thiếu → ''."""
    value = row.get('_ghi_chu_kiem' if column == '_ghi_chu' else column, '')
    return '' if value is None else value


def cells_equal(first, second):
    """Hai giá trị ô coi là một: None = '', số lệch < 1e-9."""
    first, second = ('' if first is None else first), ('' if second is None else second)
    numeric = (int, float)
    if isinstance(first, numeric) and isinstance(second, numeric) and not isinstance(first, bool) and not isinstance(second, bool):
        return abs(first - second) < 1e-9
    return first == second


def display_text(value):
    """Giá trị ô → chữ hiện trên bảng so sánh (ngày dd/mm/yyyy, số bỏ .0)."""
    if value is None or value == '':
        return ''
    if isinstance(value, datetime):
        value = value.date()
    if isinstance(value, date):
        return f'{value.day:02d}/{value.month:02d}/{value.year:04d}'   # strftime %Y trên Linux không đệm năm < 1000 (parity Rust: 0999)
    if isinstance(value, float):
        return str(int(value)) if value.is_integer() else f'{value:.10g}'
    return str(value)


def _row_key(row):
    """Dấu vân một dòng (mã hồ sơ + mọi cột so) — nhận dòng thêm tay trùng nhau."""
    return (row['_ma_ho_so'],) + tuple(display_text(cell_value(row, column)) for column in COMPARE_COLUMNS)


# ------------------------------------------------------------------------------------------------ chia
def table_records(rows):
    """[{ma, row_count, chua}] theo thứ tự bảng — bảng hồ sơ của hộp Chia phiên."""
    result = {}
    for row in rows:
        code = row['_ma_ho_so']
        if not code:
            continue
        data = result.setdefault(code, {'ma': code, 'so_dong': 0, 'chua': 0})
        data['so_dong'] += 1
        data['chua'] += row['_trang_thai'] == review.STATUS_PENDING
    return list(result.values())


def _validate_assignments(assignments, table_codes):
    """assignments: [(tên người, [mã hồ sơ])] → [(tên, tên file an toàn, [mã])]; sai → ValueError (câu cho người dùng)."""
    result, seen_names, owner_of = [], set(), {}
    for name, codes in assignments:
        name = ' '.join(str(name or '').split())
        safe_name = ingest.dossier_folder_name(name)
        if not name or not safe_name:
            raise ValueError('Tên người nhận còn trống — gõ tên từng người.')
        if safe_name.casefold() in seen_names:
            raise ValueError(f'Tên người nhận "{name}" bị trùng — mỗi người một tên khác nhau.')
        seen_names.add(safe_name.casefold())
        codes = list(dict.fromkeys(codes))
        if not codes:
            raise ValueError(f'{name} chưa được giao hồ sơ nào — giao ít nhất một hồ sơ hoặc bỏ người này.')
        for code in codes:
            if code not in table_codes:
                raise ValueError(f'Hồ sơ {code} không có trong bảng rà soát — bấm ↻ Đọc lại rồi chia lại.')
            if code in owner_of:
                raise ValueError(f'Hồ sơ {code} đang giao cho cả {owner_of[code]} và {name} — mỗi hồ sơ chỉ giao một người.')
            owner_of[code] = name
        result.append((name, safe_name, codes))
    if not result:
        raise ValueError('Chưa giao hồ sơ cho ai.')
    return result


@loi_rust.choose_edit('loc_bang_ra_soat', lambda run, output, source, destination, codes, header: run(source, output or destination, codes, header), file_index=1)
def filter_table(source, destination, codes, header):
    """Chép bảng rà soát `source` sang `destination`, tab Rà soát chỉ còn dòng của các mã hồ sơ `codes` (giữ định dạng, ô vàng, tab phụ), thêm tab
    ẩn `_CHIA`: ô A1 = JSON `header`, từ A2 mỗi ô một mã hồ sơ. → số dòng còn lại."""
    codes = set(codes)
    workbook = review._open_for_write(source)
    worksheet = workbook[review.SHEET]
    code_column = review._header_map(worksheet)['Mã hồ sơ']
    dropped = [row_index for row_index in range(2, worksheet.max_row + 1) if review._text(worksheet.cell(row_index, code_column).value) not in codes]
    kept = worksheet.max_row - 1 - len(dropped)
    runs = []                                           # gộp dòng liền nhau thành khúc, xóa từ dưới lên (ít lần dời ô)
    for row_index in dropped:
        if runs and runs[-1][0] + runs[-1][1] == row_index:
            runs[-1][1] += 1
        else:
            runs.append([row_index, 1])
    for row_index, run_length in reversed(runs):
        worksheet.delete_rows(row_index, run_length)
    if worksheet.auto_filter.ref:
        worksheet.auto_filter.ref = f'A1:{openpyxl.utils.get_column_letter(worksheet.max_column)}{max(2, kept + 1)}'
    if SPLIT_TAB in workbook.sheetnames:
        del workbook[SPLIT_TAB]
    hidden_sheet = workbook.create_sheet(SPLIT_TAB)
    hidden_sheet['A1'] = json.dumps(header, ensure_ascii=False)
    for index, code in enumerate(sorted(codes), 2):
        excel_io.set_text(hidden_sheet.cell(index, 1), code)             # mã hồ sơ "=…" là chữ, không thành công thức
        hidden_sheet.cell(index, 1).number_format = '@'
    hidden_sheet.sheet_state = 'hidden'
    workbook.save(destination)
    return kept


def read_split_header(path):
    """Tab ẩn `_CHIA` của một bảng → {id, phien, nguoi, luc, bang, ma: [mã]}; bảng không có tab (hoặc tab hỏng) → None."""
    try:
        workbook = openpyxl.load_workbook(path, read_only=True)
    except Exception:                                  # noqa: BLE001 — file không phải xlsx: nơi gọi báo qua read_review
        return None
    try:
        if SPLIT_TAB not in workbook.sheetnames:
            return None
        lines = [row[0] if row else None for row in workbook[SPLIT_TAB].iter_rows(values_only=True)]
        header = json.loads(lines[0])
        if not isinstance(header, dict) or not header.get('id'):
            return None
        header['ma'] = [review._text(value) for value in lines[1:] if value not in (None, '')]
        return header
    except (ValueError, TypeError, IndexError):
        return None
    finally:
        workbook.close()


def split_session(paths, table_path, session_code, assignments, zip_prefix, moment=None):
    """Chia bảng `table_path` của phiên cho từng người. paths: config.batch_folder(phiên); assignments: [(tên người, [mã hồ sơ])]; zip_prefix: đường dẫn
    của thư mục phiên bên trong ZIP ('data/<tỉnh>/<xã>/dot/<phiên>'). → nội dung chia.json (thêm 'folder'). ValueError khi giao sai."""
    rows = review.read_review(table_path)
    assignments = _validate_assignments(assignments, {row['_ma_ho_so'] for row in rows})
    moment = moment or datetime.now()
    split_id = moment.strftime('%Y%m%d_%H%M%S')
    split_dir = paths['BATCH'] / SPLIT_DIR / split_id
    suffix = 1
    while split_dir.exists():
        suffix += 1
        split_dir = paths['BATCH'] / SPLIT_DIR / f'{split_id}_{suffix}'
    split_id = split_dir.name
    split_dir.mkdir(parents=True)
    shutil.copy2(table_path, split_dir / BASE_FILE)
    prefix = zip_prefix.strip('/')
    people = []
    for name, safe_name, codes in assignments:
        temp = split_dir / f'_{safe_name}.xlsx.tmp'
        row_count = filter_table(table_path, temp, codes, {'id': split_id, 'phien': session_code, 'nguoi': name, 'luc': moment.isoformat(timespec='seconds'),
                                           'bang': table_path.name})
        zip_name = f'{session_code}__{safe_name}.zip'
        missing = []
        try:
            with zipfile.ZipFile(split_dir / zip_name, 'w', zipfile.ZIP_STORED) as archive:           # PDF không nén thêm được: chỉ đóng gói
                archive.write(temp, f'{prefix}/{table_path.name}')
                for extra_path in (paths['MANIFEST'], paths['SUMMARY']):
                    if extra_path.is_file():
                        archive.write(extra_path, f'{prefix}/{extra_path.name}')
                for code in codes:
                    record_dir = paths['DOSSIER'] / ingest.dossier_folder_name(code)
                    if not record_dir.is_dir():
                        missing.append(code)
                        continue
                    for file_path in sorted(candidate_path for candidate_path in record_dir.rglob('*') if candidate_path.is_file()):
                        archive.write(file_path, f'{prefix}/ho_so/{file_path.relative_to(paths["DOSSIER"]).as_posix()}')
        finally:
            temp.unlink(missing_ok=True)
        people.append({'ten': name, 'ma': codes, 'so_dong': row_count, 'zip': zip_name, 'thieu_ho_so': missing, 'gop': None})
    result = {'id': split_id, 'phien': session_code, 'luc': moment.isoformat(timespec='seconds'), 'bang': table_path.name, 'nguoi': people}
    (split_dir / SPLIT_FILE).write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding='utf-8')
    return {**result, 'thu_muc': split_dir}


def list_splits(paths):
    """Các lần chia của phiên (nội dung chia.json), mới nhất trước."""
    base = paths['BATCH'] / SPLIT_DIR
    result = []
    for file_path in sorted(base.glob(f'*/{SPLIT_FILE}'), reverse=True) if base.is_dir() else []:
        try:
            result.append(json.loads(file_path.read_text(encoding='utf-8')))
        except (OSError, ValueError):
            continue
    return result


def split_json(split):
    """Nội dung chia.json của một lần chia → JSON cho hộp Chia phiên (giờ ở dạng hiện)."""
    return {'id': split['id'], 'luc': display_time(split.get('luc')), 'bang': split.get('bang', ''),
            'nguoi': [{'ten': person['ten'], 'so_ho_so': len(person.get('ma', [])), 'so_dong': person.get('so_dong', 0), 'zip': person.get('zip', ''),
                       'thieu_ho_so': person.get('thieu_ho_so', []), 'gop': display_time(person['gop']) if person.get('gop') else ''} for person in split.get('nguoi', [])]}


def mark_merged(paths, merged, moment=None):
    """Ghi giờ gộp vào chia.json. merged: [(mã lần chia, tên người)]."""
    moment = (moment or datetime.now()).isoformat(timespec='seconds')
    for split_id in {merged_id for merged_id, _ in merged}:
        file_path = paths['BATCH'] / SPLIT_DIR / split_id / SPLIT_FILE
        try:
            split_data = json.loads(file_path.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            continue
        for person in split_data.get('nguoi', []):
            if (split_id, person.get('ten')) in merged:
                person['gop'] = moment
        file_path.write_text(json.dumps(split_data, ensure_ascii=False, indent=1), encoding='utf-8')


# ------------------------------------------------------------------------------------------------ bản gốc để so
def base_candidates(paths):
    """Bản gốc chọn được cho bảng trả về không có tab `_CHIA`: bảng chính hiện tại (so thẳng hai bảng — mặc định của màn hình Gộp), bảng
    lúc chia của từng lần chia + các bản sao lưu của phiên, mới nhất trước. → [{khoa, nhan}] — `khoa` chỉ là tên trong danh sách này
    (base_path kiểm lại, không nhận đường dẫn; khóa MAIN_SOURCE không có đường dẫn — nơi gọi dùng dòng bảng chính)."""
    result = [{'khoa': MAIN_SOURCE, 'nhan': 'Bảng chính hiện tại (so thẳng hai bảng)'}]
    for split in list_splits(paths):
        if (paths['BATCH'] / SPLIT_DIR / split['id'] / BASE_FILE).is_file():
            result.append({'khoa': f'chia:{split["id"]}', 'nhan': f'Bảng lúc chia {display_time(split.get("luc"))}'})
    backup_dir = paths['REVIEW_BACKUP']
    for file_path in sorted(backup_dir.glob('*.xlsx'), key=lambda candidate_path: candidate_path.stat().st_mtime, reverse=True) if backup_dir.is_dir() else []:
        result.append({'khoa': f'sao_luu:{file_path.name}', 'nhan': f'Bản sao lưu {datetime.fromtimestamp(file_path.stat().st_mtime):%d/%m/%Y %H:%M:%S}'})
    return result


def display_time(iso_text):
    try:
        moment = datetime.fromisoformat(iso_text)
        return f'{moment.day:02d}/{moment.month:02d}/{moment.year:04d} {moment:%H:%M}'   # %Y Linux không đệm năm < 1000
    except (TypeError, ValueError):
        return str(iso_text or '')


def base_path(paths, key):
    """Khóa của base_candidates → Path; khóa lạ (và MAIN_SOURCE — không phải file) → None."""
    if key == MAIN_SOURCE or key not in {candidate['khoa'] for candidate in base_candidates(paths)}:
        return None
    kind, _, name = key.partition(':')
    return paths['BATCH'] / SPLIT_DIR / name / BASE_FILE if kind == 'chia' else paths['REVIEW_BACKUP'] / name


# ------------------------------------------------------------------------------------------------ so ba chiều
def compare_tables(main_rows, returned_tables):
    """So bảng chính hiện tại với các bảng trả về.

    main_rows: dòng read_review(full=True) của bảng chính. returned_tables: [{'nhan': tên người / tên file, 'rows': dòng bảng trả về, 'goc': dòng bản
    gốc của bảng đó, 'ma': tập mã hồ sơ được giao | None (cả bảng), 'hai_chieu': True khi không có bản gốc — 'goc' chính là dòng bảng
    chính (so thẳng hai bảng: mọi ô khác bảng chính coi là bảng kia sửa)}] — nguồn thứ i mang mã 'b<i>'.
    → {'o': [ô đổi], 'them': [dòng thêm], 'xoa': [dòng đề xuất xóa], 'canh_bao': [câu]}:
    - ô: {khoa, id, ma, cot, goc, chinh, ban: {nguồn: giá trị}, loai: 'tu_gop' | 'xung_dot', chon: nguồn mặc định | None}
    - thêm: {khoa, nguon, id, ma, dong}
    - xóa: {khoa, id, ma, nguon: [nguồn], chinh_da_sua, hai_chieu, ly_do (không xóa được vì…) | '', chon: 'xoa' | 'giu' | None} — dòng
      chỉ thiếu ở bảng so thẳng (hai_chieu) mặc định GIỮ: không có bản gốc thì không biết bảng kia xóa hay bảng chính mới thêm.
    """
    main_by_id = {row['_id']: row for row in main_rows if row['_id']}
    order = {row['_id']: index for index, row in enumerate(main_rows)}
    main_manual = Counter(_row_key(row) for row in main_rows if not row['_id'] or _MANUAL_ROW_RE.fullmatch(row['_id']))
    cells, added, deleted, warnings = {}, [], {}, []
    for index, table in enumerate(returned_tables):
        source, label, scope = f'b{index}', table['nhan'], table['ma']
        base = {row['_id']: row for row in table['goc'] if row['_id']}
        base_no_id = Counter(_row_key(row) for row in table['goc'] if not row['_id'])
        seen, outside, gone, unknown, dup_ids, already = set(), set(), [], [], [], 0
        for row in table['rows']:
            row_id, code = row['_id'], row['_ma_ho_so']
            if scope is not None and code and code not in scope:
                outside.add(code)
                continue
            if row_id and row_id in seen:
                dup_ids.append(row_id)
                continue
            if row_id and row_id in base:
                seen.add(row_id)
                base_row = base[row_id]
                changed = [column for column in COMPARE_COLUMNS if not cells_equal(cell_value(row, column), cell_value(base_row, column))]
                if not changed:
                    continue
                main_row = main_by_id.get(row_id)
                if main_row is None:
                    gone.append(row_id)
                    continue
                for column in changed:
                    item = cells.setdefault((row_id, column), {'khoa': f'o|{row_id}|{column}', 'id': row_id, 'ma': code, 'cot': column, 'goc': cell_value(base_row, column),
                                                 'chinh': cell_value(main_row, column), 'ban': {}})
                    item['ban'][source] = cell_value(row, column)
            elif not row_id or _MANUAL_ROW_RE.fullmatch(row_id):
                key = _row_key(row)
                if not row_id and base_no_id[key] > 0:              # dòng không ID đã có sẵn lúc chia
                    base_no_id[key] -= 1
                    continue
                if not code:
                    warnings.append(f'{label}: có dòng thêm tay không có Mã hồ sơ — bỏ qua.')
                    continue
                if main_manual[key] > 0:                             # gộp lại lần hai: dòng này đã vào bảng chính
                    main_manual[key] -= 1
                    already += 1
                    continue
                added.append({'khoa': f'them|{len(added)}', 'nguon': source, 'id': row_id, 'ma': code, 'dong': row})
            else:
                unknown.append(row_id)
        # so thẳng một bảng không có phần giao (sửa trực tiếp): hồ sơ vắng hẳn trong bảng đó là chưa ai làm, không phải bị xóa —
        # chỉ đề xuất xóa dòng của hồ sơ bảng đó có (17/11: gộp file nửa phiên + Xóa hết đã xóa dòng của 206 hồ sơ chưa kiểm)
        present = {row['_ma_ho_so'] for row in table['rows'] if row['_ma_ho_so']} if table.get('hai_chieu') and scope is None else None
        absent = set()
        for row_id, base_row in base.items():
            if row_id in seen or row_id not in main_by_id or (scope is not None and base_row['_ma_ho_so'] not in scope):
                continue
            if present is not None and base_row['_ma_ho_so'] not in present:
                absent.add(base_row['_ma_ho_so'])
                continue
            delete_item = deleted.setdefault(row_id, {'khoa': f'xoa|{row_id}', 'id': row_id, 'ma': base_row['_ma_ho_so'], 'nguon': [], 'hai_chieu': True,
                                     'chinh_da_sua': any(not cells_equal(cell_value(main_by_id[row_id], column), cell_value(base_row, column)) for column in COMPARE_COLUMNS)})
            delete_item['nguon'].append(source)
            delete_item['hai_chieu'] = delete_item['hai_chieu'] and bool(table.get('hai_chieu'))
        if outside:
            warnings.append(f'{label}: bỏ qua dòng của hồ sơ không giao cho người này ({summarize_list(sorted(outside))}).')
        if absent:
            warnings.append(f'{label}: không có {len(absent)} hồ sơ của bảng chính — coi là chưa làm, giữ nguyên ({summarize_list(sorted(absent))}).')
        if gone:
            warnings.append(f'{label}: bỏ qua phần sửa của dòng không còn trong bảng chính ({summarize_list(gone)}).')
        if unknown:
            warnings.append(f'{label}: bỏ qua dòng có ID không có ở bản gốc ({summarize_list(unknown)}).')
        if dup_ids:
            warnings.append(f'{label}: ID dòng bị lặp ({summarize_list(dup_ids)}) — chỉ lấy dòng đầu.')
        if already:
            warnings.append(f'{label}: {already} dòng thêm tay đã có trong bảng chính (bảng này gộp rồi?) — không thêm lần nữa.')
    cell_list = []
    for item in cells.values():
        distinct = []
        for value in item['ban'].values():
            if not any(cells_equal(value, key) for key in distinct):
                distinct.append(value)
        main_changed = not cells_equal(item['chinh'], item['goc'])
        if len(distinct) == 1 and cells_equal(item['chinh'], distinct[0]):
            continue                                             # bảng chính đã mang đúng giá trị này
        if len(distinct) == 1 and not main_changed:
            item['loai'], item['chon'] = 'tu_gop', next(iter(item['ban']))
        else:
            item['loai'], item['chon'] = 'xung_dot', None
        cell_list.append(item)
    cell_list.sort(key=lambda item: (order.get(item['id'], 0), COMPARE_COLUMNS.index(item['cot'])))
    delete_list = sorted(deleted.values(), key=lambda delete_item: order.get(delete_item['id'], 0))
    for delete_item in delete_list:
        delete_item['ly_do'] = ra_soat.delete_block_reason(main_rows, main_by_id[delete_item['id']]) or ''
        delete_item['chon'] = KEEP if delete_item['ly_do'] or delete_item['hai_chieu'] else None if delete_item['chinh_da_sua'] else DELETE
    return {'o': cell_list, 'them': added, 'xoa': delete_list, 'canh_bao': warnings}


def table_label(header):
    """Tên một bảng trả về trên màn hình Gộp: tên phần (tab `_CHIA`), không có thì tên file."""
    return header['nguoi'] or header['ten_tep']


def result_json(comparison, returned_tables, main_rows):
    """Kết quả compare_tables → JSON cho màn hình Gộp (giá trị ô ở dạng chữ hiện) — dùng chung cho máy chủ giao diện trên máy và máy chủ trung
    tâm. returned_tables: danh sách đã truyền cho compare_tables (mỗi phần tử có 'nhan', 'hai_chieu'); main_rows: dòng bảng chính lúc so."""
    labels = {f'b{index}': table['nhan'] for index, table in enumerate(returned_tables)}
    owner_names = {row['_id']: display_text(row.get('H')) for row in main_rows}

    def added(entry):
        row = entry['dong']
        return {'khoa': entry['khoa'], 'nguon': entry['nguon'], 'nguoi': labels[entry['nguon']], 'id': entry['id'], 'ma': entry['ma'], 'trang_thai': row['_trang_thai'],
                'o': [[COLUMN_LABELS[column], display_text(cell_value(row, column))] for column in COMPARE_COLUMNS[1:] if cell_value(row, column) != '']}
    return {'nguon': [{'ma': key, 'nhan': value} for key, value in labels.items()],
            'so_thang': all(table['hai_chieu'] for table in returned_tables),            # mọi bảng so thẳng: cột Bản gốc trùng cột Bảng chính, giao diện ẩn
            'o': [{'khoa': cell['khoa'], 'id': cell['id'], 'ma': cell['ma'], 'cot': COLUMN_LABELS[cell['cot']], 'goc': display_text(cell['goc']),
                   'chinh': display_text(cell['chinh']), 'ban': {key: display_text(value) for key, value in cell['ban'].items()}, 'loai': cell['loai'],
                   'chon': cell['chon']} for cell in comparison['o']],
            'them': [added(entry) for entry in comparison['them']],
            'xoa': [{'khoa': delete_item['khoa'], 'id': delete_item['id'], 'ma': delete_item['ma'], 'ten': owner_names.get(delete_item['id'], ''), 'nguoi': [labels[key] for key in delete_item['nguon']],
                     'chinh_da_sua': delete_item['chinh_da_sua'], 'ly_do': delete_item['ly_do'], 'chon': delete_item['chon']} for delete_item in comparison['xoa']],
            'canh_bao': comparison['canh_bao'],
            'thong_ke': {'tu_gop': sum(cell['loai'] == 'tu_gop' for cell in comparison['o']), 'xung_dot': sum(cell['loai'] == 'xung_dot' for cell in comparison['o']),
                         'them': len(comparison['them']), 'xoa': len(comparison['xoa'])}}


def summarize_list(values, limit=8):
    values = list(dict.fromkeys(values))
    return ', '.join(values[:limit]) + (f' … (+{len(values) - limit})' if len(values) > limit else '')


def unresolved_choices(result, choices):
    """Khóa của các mục xung đột chưa có lựa chọn."""
    missing = [item['khoa'] for item in result['o'] if (choices.get(item['khoa']) or item['chon']) is None]
    return missing + [delete_item['khoa'] for delete_item in result['xoa'] if (choices.get(delete_item['khoa']) or delete_item['chon']) is None]


def write_plan(result, choices, main_rows):
    """Phần tính của apply_merge (không đọc ghi) → {'changes', 'moi' (như update_review nhận), 'xoa': [ID dòng xóa được, theo thứ tự xóa], 'o':
    số ô sửa, 'co_trang_thai', 'canh_bao'}. Còn xung đột chưa chọn, lựa chọn không hợp lệ → ValueError."""
    missing = unresolved_choices(result, choices)
    if missing:
        raise ValueError(f'Còn {len(missing)} chỗ xung đột chưa chọn — chọn hết rồi ghi.')
    delete_list = [delete_item for delete_item in result['xoa'] if (choices.get(delete_item['khoa']) or delete_item['chon']) == DELETE]
    dropped = {delete_item['id'] for delete_item in delete_list}
    changes, cell_count, has_status = {}, 0, False
    for item in result['o']:
        choice = choices.get(item['khoa']) or item['chon']
        if choice == MAIN_SOURCE or item['id'] in dropped:
            continue
        if choice != BASE_SOURCE and choice not in item['ban']:
            raise ValueError(f'Lựa chọn không hợp lệ cho {item["id"]} · {COLUMN_LABELS[item["cot"]]}.')
        value = item['goc'] if choice == BASE_SOURCE else item['ban'][choice]
        if cells_equal(value, item['chinh']):
            continue
        changes.setdefault(item['id'], {})[item['cot']] = value
        cell_count += 1
        has_status = has_status or (item['cot'] == '_trang_thai' and value != review.STATUS_PENDING)
    new_rows = []
    for entry in result['them']:
        if choices.get(entry['khoa'], True) is False:
            continue
        row = entry['dong']
        new_row = {'_ma_ho_so': row['_ma_ho_so'], '_trang_thai': row['_trang_thai'], '_ghi_chu': cell_value(row, '_ghi_chu'),
              '_file_gcn': row.get('_file_gcn') or '', '_file_gt': row.get('_file_gt') or ''}
        new_row.update({column: cell_value(row, column) for column, _ in review.DATA_COLUMNS})
        new_rows.append(new_row)
        has_status = has_status or row['_trang_thai'] != review.STATUS_PENDING
    kept, deleted, warnings = list(main_rows), [], []
    for delete_item in delete_list:
        row = next((row for row in kept if row['_id'] == delete_item['id']), None)
        reason = ra_soat.delete_block_reason(kept, row) if row else 'dòng không còn trong bảng'
        if reason:
            warnings.append(f'Không xóa dòng {delete_item["id"]}: {reason}')
            continue
        kept.remove(row)
        deleted.append(delete_item['id'])
    return {'changes': changes, 'moi': new_rows, 'xoa': deleted, 'o': cell_count, 'co_trang_thai': has_status, 'canh_bao': warnings}


def apply_merge(path, result, choices, main_rows, backup_dir=None, mtime=None):
    """Ghi kết quả gộp vào bảng chính `path`. result: kết quả compare_tables; choices: {khóa mục: lựa chọn} — ô: 'goc' | 'chinh' | 'b<i>'; xóa: 'xoa'
    | 'giu'; thêm: True | False (thiếu → mặc định của compare_tables; thêm mặc định True). main_rows: dòng bảng chính lúc so.
    Một lần update_review cho mọi ô sửa + dòng thêm (một bản sao lưu, kiểm mtime), rồi xóa từng dòng. Còn xung đột chưa chọn →
    ValueError. → {'o', 'dong', 'them', 'xoa', 'co_trang_thai', 'canh_bao'}; lỗi ghi ném như update_review."""
    plan = write_plan(result, choices, main_rows)
    path = Path(path)
    if plan['changes'] or plan['moi']:
        review.update_review(path, plan['changes'], new_rows=plan['moi'], backup_dir=backup_dir, mtime=mtime)
        mtime = None
    for row_id in plan['xoa']:
        review.delete_review_row(path, row_id, backup_dir=backup_dir, mtime=mtime)
        mtime = None
    return {'o': plan['o'], 'dong': len(plan['changes']), 'them': len(plan['moi']), 'xoa': len(plan['xoa']), 'co_trang_thai': plan['co_trang_thai'],
            'canh_bao': plan['canh_bao']}


def write_merge_log(paths, content, moment=None):
    """Nhật ký một lần gộp → log/gop_ra_soat/<giờ>.json (giá trị ô ghi dạng chữ). → Path."""
    moment = moment or datetime.now()
    log_dir = paths['LOG'] / _LOG_DIR
    log_dir.mkdir(parents=True, exist_ok=True)
    log_file = log_dir / f'{moment:%Y%m%d_%H%M%S_%f}.json'
    log_file.write_text(json.dumps({'luc': moment.isoformat(timespec='seconds'), **content}, ensure_ascii=False, indent=1, default=display_text),
                 encoding='utf-8')
    return log_file
