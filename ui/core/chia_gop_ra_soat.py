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
COMPARE_COLUMNS = ['_trang_thai', '_ghi_chu'] + [c for c, _ in review.DATA_COLUMNS]
COLUMN_LABELS = {'_trang_thai': 'Trạng thái rà soát', '_ghi_chu': 'Ghi chú người kiểm',
            **{c: review.data_header(c, name) for c, name in review.DATA_COLUMNS}}
_MANUAL_ROW_RE = re.compile(r'.+#tay\d+')
BASE_SOURCE, MAIN_SOURCE = 'goc', 'chinh'
DELETE, KEEP = 'xoa', 'giu'


# ------------------------------------------------------------------------------------------------ giá trị ô
def cell_value(r, cot):
    """Giá trị một cột của dòng read_review ('_ghi_chu' nằm ở khóa '_ghi_chu_kiem'); thiếu → ''."""
    v = r.get('_ghi_chu_kiem' if cot == '_ghi_chu' else cot, '')
    return '' if v is None else v


def cells_equal(a, b):
    """Hai giá trị ô coi là một: None = '', số lệch < 1e-9."""
    a, b = ('' if a is None else a), ('' if b is None else b)
    numeric = (int, float)
    if isinstance(a, numeric) and isinstance(b, numeric) and not isinstance(a, bool) and not isinstance(b, bool):
        return abs(a - b) < 1e-9
    return a == b


def display_text(v):
    """Giá trị ô → chữ hiện trên bảng so sánh (ngày dd/mm/yyyy, số bỏ .0)."""
    if v is None or v == '':
        return ''
    if isinstance(v, datetime):
        v = v.date()
    if isinstance(v, date):
        return v.strftime('%d/%m/%Y')
    if isinstance(v, float):
        return str(int(v)) if v.is_integer() else f'{v:.10g}'
    return str(v)


def _row_key(r):
    """Dấu vân một dòng (mã hồ sơ + mọi cột so) — nhận dòng thêm tay trùng nhau."""
    return (r['_ma_ho_so'],) + tuple(display_text(cell_value(r, c)) for c in COMPARE_COLUMNS)


# ------------------------------------------------------------------------------------------------ chia
def table_records(rows):
    """[{ma, so_dong, chua}] theo thứ tự bảng — bảng hồ sơ của hộp Chia phiên."""
    result = {}
    for r in rows:
        code = r['_ma_ho_so']
        if not code:
            continue
        data = result.setdefault(code, {'ma': code, 'so_dong': 0, 'chua': 0})
        data['so_dong'] += 1
        data['chua'] += r['_trang_thai'] == review.STATUS_CHUA
    return list(result.values())


def _validate_assignments(giao, ma_bang):
    """giao: [(tên người, [mã hồ sơ])] → [(tên, tên file an toàn, [mã])]; sai → ValueError (câu cho người dùng)."""
    result, seen_names, owner_of = [], set(), {}
    for name, code in giao:
        name = ' '.join(str(name or '').split())
        safe_name = ingest.ten_thu_muc_ho_so(name)
        if not name or not safe_name:
            raise ValueError('Tên người nhận còn trống — gõ tên từng người.')
        if safe_name.casefold() in seen_names:
            raise ValueError(f'Tên người nhận "{name}" bị trùng — mỗi người một tên khác nhau.')
        seen_names.add(safe_name.casefold())
        code = list(dict.fromkeys(code))
        if not code:
            raise ValueError(f'{name} chưa được giao hồ sơ nào — giao ít nhất một hồ sơ hoặc bỏ người này.')
        for m in code:
            if m not in ma_bang:
                raise ValueError(f'Hồ sơ {m} không có trong bảng rà soát — bấm ↻ Đọc lại rồi chia lại.')
            if m in owner_of:
                raise ValueError(f'Hồ sơ {m} đang giao cho cả {owner_of[m]} và {name} — mỗi hồ sơ chỉ giao một người.')
            owner_of[m] = name
        result.append((name, safe_name, code))
    if not result:
        raise ValueError('Chưa giao hồ sơ cho ai.')
    return result


@loi_rust.chon_sua('loc_bang_ra_soat', lambda g, ra, source, dich, mas, head: g(source, ra or dich, mas, head), file_index=1)
def filter_table(source, dich, mas, head):
    """Chép bảng rà soát `nguon` sang `dich`, tab Rà soát chỉ còn dòng của các mã hồ sơ `mas` (giữ định dạng, ô vàng, tab phụ), thêm tab
    ẩn `_CHIA`: ô A1 = JSON `dau`, từ A2 mỗi ô một mã hồ sơ. → số dòng còn lại."""
    mas = set(mas)
    wb = review._mo_ghi(source)
    ws = wb[review.SHEET]
    cm = review._header_map(ws)['Mã hồ sơ']
    dropped = [r for r in range(2, ws.max_row + 1) if review._chu(ws.cell(r, cm).value) not in mas]
    kept = ws.max_row - 1 - len(dropped)
    runs = []                                           # gộp dòng liền nhau thành khúc, xóa từ dưới lên (ít lần dời ô)
    for r in dropped:
        if runs and runs[-1][0] + runs[-1][1] == r:
            runs[-1][1] += 1
        else:
            runs.append([r, 1])
    for r, n in reversed(runs):
        ws.delete_rows(r, n)
    if ws.auto_filter.ref:
        ws.auto_filter.ref = f'A1:{openpyxl.utils.get_column_letter(ws.max_column)}{max(2, kept + 1)}'
    if SPLIT_TAB in wb.sheetnames:
        del wb[SPLIT_TAB]
    hidden_ws = wb.create_sheet(SPLIT_TAB)
    hidden_ws['A1'] = json.dumps(head, ensure_ascii=False)
    for i, m in enumerate(sorted(mas), 2):
        excel_io.dat_chu(hidden_ws.cell(i, 1), m)             # mã hồ sơ "=…" là chữ, không thành công thức
        hidden_ws.cell(i, 1).number_format = '@'
    hidden_ws.sheet_state = 'hidden'
    wb.save(dich)
    return kept


def read_split_header(path):
    """Tab ẩn `_CHIA` của một bảng → {id, phien, nguoi, luc, bang, ma: [mã]}; bảng không có tab (hoặc tab hỏng) → None."""
    try:
        wb = openpyxl.load_workbook(path, read_only=True)
    except Exception:                                  # noqa: BLE001 — file không phải xlsx: nơi gọi báo qua read_review
        return None
    try:
        if SPLIT_TAB not in wb.sheetnames:
            return None
        lines = [r[0] if r else None for r in wb[SPLIT_TAB].iter_rows(values_only=True)]
        head = json.loads(lines[0])
        if not isinstance(head, dict) or not head.get('id'):
            return None
        head['ma'] = [review._chu(v) for v in lines[1:] if v not in (None, '')]
        return head
    except (ValueError, TypeError, IndexError):
        return None
    finally:
        wb.close()


def split_session(td, bang, phien, giao, tien_to_zip, luc=None):
    """Chia bảng `bang` của phiên cho từng người. td: config.thu_muc_dot(phiên); giao: [(tên người, [mã hồ sơ])]; tien_to_zip: đường dẫn
    của thư mục phiên bên trong ZIP ('data/<tỉnh>/<xã>/dot/<phiên>'). → nội dung chia.json (thêm 'thu_muc'). ValueError khi giao sai."""
    rows = review.read_review(bang)
    assignments = _validate_assignments(giao, {r['_ma_ho_so'] for r in rows})
    luc = luc or datetime.now()
    split_id = luc.strftime('%Y%m%d_%H%M%S')
    data = td['DOT'] / SPLIT_DIR / split_id
    n = 1
    while data.exists():
        n += 1
        data = td['DOT'] / SPLIT_DIR / f'{split_id}_{n}'
    split_id = data.name
    data.mkdir(parents=True)
    shutil.copy2(bang, data / BASE_FILE)
    prefix = tien_to_zip.strip('/')
    people = []
    for name, safe_name, code in assignments:
        temp = data / f'_{safe_name}.xlsx.tmp'
        row_count = filter_table(bang, temp, code, {'id': split_id, 'phien': phien, 'nguoi': name, 'luc': luc.isoformat(timespec='seconds'),
                                           'bang': bang.name})
        zip_name = f'{phien}__{safe_name}.zip'
        missing = []
        try:
            with zipfile.ZipFile(data / zip_name, 'w', zipfile.ZIP_STORED) as z:           # PDF không nén thêm được: chỉ đóng gói
                z.write(temp, f'{prefix}/{bang.name}')
                for x in (td['MANIFEST'], td['TONG_KET']):
                    if x.is_file():
                        z.write(x, f'{prefix}/{x.name}')
                for m in code:
                    record_dir = td['HO_SO'] / ingest.ten_thu_muc_ho_so(m)
                    if not record_dir.is_dir():
                        missing.append(m)
                        continue
                    for f in sorted(p for p in record_dir.rglob('*') if p.is_file()):
                        z.write(f, f'{prefix}/ho_so/{f.relative_to(td["HO_SO"]).as_posix()}')
        finally:
            temp.unlink(missing_ok=True)
        people.append({'ten': name, 'ma': code, 'so_dong': row_count, 'zip': zip_name, 'thieu_ho_so': missing, 'gop': None})
    result = {'id': split_id, 'phien': phien, 'luc': luc.isoformat(timespec='seconds'), 'bang': bang.name, 'nguoi': people}
    (data / SPLIT_FILE).write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding='utf-8')
    return {**result, 'thu_muc': data}


def list_splits(td):
    """Các lần chia của phiên (nội dung chia.json), mới nhất trước."""
    base = td['DOT'] / SPLIT_DIR
    result = []
    for f in sorted(base.glob(f'*/{SPLIT_FILE}'), reverse=True) if base.is_dir() else []:
        try:
            result.append(json.loads(f.read_text(encoding='utf-8')))
        except (OSError, ValueError):
            continue
    return result


def split_json(c):
    """Nội dung chia.json của một lần chia → JSON cho hộp Chia phiên (giờ ở dạng hiện)."""
    return {'id': c['id'], 'luc': display_time(c.get('luc')), 'bang': c.get('bang', ''),
            'nguoi': [{'ten': n['ten'], 'so_ho_so': len(n.get('ma', [])), 'so_dong': n.get('so_dong', 0), 'zip': n.get('zip', ''),
                       'thieu_ho_so': n.get('thieu_ho_so', []), 'gop': display_time(n['gop']) if n.get('gop') else ''} for n in c.get('nguoi', [])]}


def mark_merged(td, da_gop, luc=None):
    """Ghi giờ gộp vào chia.json. da_gop: [(mã lần chia, tên người)]."""
    luc = (luc or datetime.now()).isoformat(timespec='seconds')
    for split_id in {m for m, _ in da_gop}:
        f = td['DOT'] / SPLIT_DIR / split_id / SPLIT_FILE
        try:
            data = json.loads(f.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            continue
        for person in data.get('nguoi', []):
            if (split_id, person.get('ten')) in da_gop:
                person['gop'] = luc
        f.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding='utf-8')


# ------------------------------------------------------------------------------------------------ bản gốc để so
def base_candidates(td):
    """Bản gốc chọn được cho bảng trả về không có tab `_CHIA`: bảng chính hiện tại (so thẳng hai bảng — mặc định của màn hình Gộp), bảng
    lúc chia của từng lần chia + các bản sao lưu của phiên, mới nhất trước. → [{khoa, nhan}] — `khoa` chỉ là tên trong danh sách này
    (base_path kiểm lại, không nhận đường dẫn; khóa MAIN_SOURCE không có đường dẫn — nơi gọi dùng dòng bảng chính)."""
    result = [{'khoa': MAIN_SOURCE, 'nhan': 'Bảng chính hiện tại (so thẳng hai bảng)'}]
    for c in list_splits(td):
        if (td['DOT'] / SPLIT_DIR / c['id'] / BASE_FILE).is_file():
            result.append({'khoa': f'chia:{c["id"]}', 'nhan': f'Bảng lúc chia {display_time(c.get("luc"))}'})
    backup_dir = td['RA_SOAT_BACKUP']
    for f in sorted(backup_dir.glob('*.xlsx'), key=lambda p: p.stat().st_mtime, reverse=True) if backup_dir.is_dir() else []:
        result.append({'khoa': f'sao_luu:{f.name}', 'nhan': f'Bản sao lưu {datetime.fromtimestamp(f.stat().st_mtime):%d/%m/%Y %H:%M:%S}'})
    return result


def display_time(iso):
    try:
        return f'{datetime.fromisoformat(iso):%d/%m/%Y %H:%M}'
    except (TypeError, ValueError):
        return str(iso or '')


def base_path(td, khoa):
    """Khóa của base_candidates → Path; khóa lạ (và MAIN_SOURCE — không phải file) → None."""
    if khoa == MAIN_SOURCE or khoa not in {u['khoa'] for u in base_candidates(td)}:
        return None
    kind, _, name = khoa.partition(':')
    return td['DOT'] / SPLIT_DIR / name / BASE_FILE if kind == 'chia' else td['RA_SOAT_BACKUP'] / name


# ------------------------------------------------------------------------------------------------ so ba chiều
def compare_tables(chinh, ban):
    """So bảng chính hiện tại với các bảng trả về.

    chinh: dòng read_review(full=True) của bảng chính. ban: [{'nhan': tên người / tên file, 'rows': dòng bảng trả về, 'goc': dòng bản
    gốc của bảng đó, 'ma': tập mã hồ sơ được giao | None (cả bảng), 'hai_chieu': True khi không có bản gốc — 'goc' chính là dòng bảng
    chính (so thẳng hai bảng: mọi ô khác bảng chính coi là bảng kia sửa)}] — nguồn thứ i mang mã 'b<i>'.
    → {'o': [ô đổi], 'them': [dòng thêm], 'xoa': [dòng đề xuất xóa], 'canh_bao': [câu]}:
    - ô: {khoa, id, ma, cot, goc, chinh, ban: {nguồn: giá trị}, loai: 'tu_gop' | 'xung_dot', chon: nguồn mặc định | None}
    - thêm: {khoa, nguon, id, ma, dong}
    - xóa: {khoa, id, ma, nguon: [nguồn], chinh_da_sua, hai_chieu, ly_do (không xóa được vì…) | '', chon: 'xoa' | 'giu' | None} — dòng
      chỉ thiếu ở bảng so thẳng (hai_chieu) mặc định GIỮ: không có bản gốc thì không biết bảng kia xóa hay bảng chính mới thêm.
    """
    cm = {r['_id']: r for r in chinh if r['_id']}
    order = {r['_id']: i for i, r in enumerate(chinh)}
    main_manual = Counter(_row_key(r) for r in chinh if not r['_id'] or _MANUAL_ROW_RE.fullmatch(r['_id']))
    cells, added, deleted, warnings = {}, [], {}, []
    for i, b in enumerate(ban):
        source, nhan, scope = f'b{i}', b['nhan'], b['ma']
        base = {r['_id']: r for r in b['goc'] if r['_id']}
        base_no_id = Counter(_row_key(r) for r in b['goc'] if not r['_id'])
        seen, outside, gone, unknown, dup_ids, already = set(), set(), [], [], [], 0
        for r in b['rows']:
            _id, code = r['_id'], r['_ma_ho_so']
            if scope is not None and code and code not in scope:
                outside.add(code)
                continue
            if _id and _id in seen:
                dup_ids.append(_id)
                continue
            if _id and _id in base:
                seen.add(_id)
                g = base[_id]
                changed = [c for c in COMPARE_COLUMNS if not cells_equal(cell_value(r, c), cell_value(g, c))]
                if not changed:
                    continue
                m = cm.get(_id)
                if m is None:
                    gone.append(_id)
                    continue
                for c in changed:
                    item = cells.setdefault((_id, c), {'khoa': f'o|{_id}|{c}', 'id': _id, 'ma': code, 'cot': c, 'goc': cell_value(g, c),
                                                 'chinh': cell_value(m, c), 'ban': {}})
                    item['ban'][source] = cell_value(r, c)
            elif not _id or _MANUAL_ROW_RE.fullmatch(_id):
                key = _row_key(r)
                if not _id and base_no_id[key] > 0:              # dòng không ID đã có sẵn lúc chia
                    base_no_id[key] -= 1
                    continue
                if not code:
                    warnings.append(f'{nhan}: có dòng thêm tay không có Mã hồ sơ — bỏ qua.')
                    continue
                if main_manual[key] > 0:                             # gộp lại lần hai: dòng này đã vào bảng chính
                    main_manual[key] -= 1
                    already += 1
                    continue
                added.append({'khoa': f'them|{len(added)}', 'nguon': source, 'id': _id, 'ma': code, 'dong': r})
            else:
                unknown.append(_id)
        # so thẳng một bảng không có phần giao (sửa trực tiếp): hồ sơ vắng hẳn trong bảng đó là chưa ai làm, không phải bị xóa —
        # chỉ đề xuất xóa dòng của hồ sơ bảng đó có (17/11: gộp file nửa phiên + Xóa hết đã xóa dòng của 206 hồ sơ chưa kiểm)
        present = {r['_ma_ho_so'] for r in b['rows'] if r['_ma_ho_so']} if b.get('hai_chieu') and scope is None else None
        absent = set()
        for _id, g in base.items():
            if _id in seen or _id not in cm or (scope is not None and g['_ma_ho_so'] not in scope):
                continue
            if present is not None and g['_ma_ho_so'] not in present:
                absent.add(g['_ma_ho_so'])
                continue
            x = deleted.setdefault(_id, {'khoa': f'xoa|{_id}', 'id': _id, 'ma': g['_ma_ho_so'], 'nguon': [], 'hai_chieu': True,
                                     'chinh_da_sua': any(not cells_equal(cell_value(cm[_id], c), cell_value(g, c)) for c in COMPARE_COLUMNS)})
            x['nguon'].append(source)
            x['hai_chieu'] = x['hai_chieu'] and bool(b.get('hai_chieu'))
        if outside:
            warnings.append(f'{nhan}: bỏ qua dòng của hồ sơ không giao cho người này ({summarize_list(sorted(outside))}).')
        if absent:
            warnings.append(f'{nhan}: không có {len(absent)} hồ sơ của bảng chính — coi là chưa làm, giữ nguyên ({summarize_list(sorted(absent))}).')
        if gone:
            warnings.append(f'{nhan}: bỏ qua phần sửa của dòng không còn trong bảng chính ({summarize_list(gone)}).')
        if unknown:
            warnings.append(f'{nhan}: bỏ qua dòng có ID không có ở bản gốc ({summarize_list(unknown)}).')
        if dup_ids:
            warnings.append(f'{nhan}: ID dòng bị lặp ({summarize_list(dup_ids)}) — chỉ lấy dòng đầu.')
        if already:
            warnings.append(f'{nhan}: {already} dòng thêm tay đã có trong bảng chính (bảng này gộp rồi?) — không thêm lần nữa.')
    cell_list = []
    for item in cells.values():
        distinct = []
        for v in item['ban'].values():
            if not any(cells_equal(v, key) for key in distinct):
                distinct.append(v)
        main_changed = not cells_equal(item['chinh'], item['goc'])
        if len(distinct) == 1 and cells_equal(item['chinh'], distinct[0]):
            continue                                             # bảng chính đã mang đúng giá trị này
        if len(distinct) == 1 and not main_changed:
            item['loai'], item['chon'] = 'tu_gop', next(iter(item['ban']))
        else:
            item['loai'], item['chon'] = 'xung_dot', None
        cell_list.append(item)
    cell_list.sort(key=lambda item: (order.get(item['id'], 0), COMPARE_COLUMNS.index(item['cot'])))
    delete_list = sorted(deleted.values(), key=lambda x: order.get(x['id'], 0))
    for x in delete_list:
        x['ly_do'] = ra_soat.ly_do_khong_xoa(chinh, cm[x['id']]) or ''
        x['chon'] = KEEP if x['ly_do'] or x['hai_chieu'] else None if x['chinh_da_sua'] else DELETE
    return {'o': cell_list, 'them': added, 'xoa': delete_list, 'canh_bao': warnings}


def table_label(b):
    """Tên một bảng trả về trên màn hình Gộp: tên phần (tab `_CHIA`), không có thì tên file."""
    return b['nguoi'] or b['ten_tep']


def result_json(ss, ban, chinh):
    """Kết quả compare_tables → JSON cho màn hình Gộp (giá trị ô ở dạng chữ hiện) — dùng chung cho máy chủ giao diện trên máy và máy chủ trung
    tâm. ban: danh sách đã truyền cho compare_tables (mỗi phần tử có 'nhan', 'hai_chieu'); chinh: dòng bảng chính lúc so."""
    nhan = {f'b{i}': b['nhan'] for i, b in enumerate(ban)}
    owner_names = {r['_id']: display_text(r.get('H')) for r in chinh}

    def added(t):
        r = t['dong']
        return {'khoa': t['khoa'], 'nguon': t['nguon'], 'nguoi': nhan[t['nguon']], 'id': t['id'], 'ma': t['ma'], 'trang_thai': r['_trang_thai'],
                'o': [[COLUMN_LABELS[c], display_text(cell_value(r, c))] for c in COMPARE_COLUMNS[1:] if cell_value(r, c) != '']}
    return {'nguon': [{'ma': key, 'nhan': v} for key, v in nhan.items()],
            'so_thang': all(b['hai_chieu'] for b in ban),            # mọi bảng so thẳng: cột Bản gốc trùng cột Bảng chính, giao diện ẩn
            'o': [{'khoa': cells['khoa'], 'id': cells['id'], 'ma': cells['ma'], 'cot': COLUMN_LABELS[cells['cot']], 'goc': display_text(cells['goc']),
                   'chinh': display_text(cells['chinh']), 'ban': {key: display_text(v) for key, v in cells['ban'].items()}, 'loai': cells['loai'],
                   'chon': cells['chon']} for cells in ss['o']],
            'them': [added(t) for t in ss['them']],
            'xoa': [{'khoa': x['khoa'], 'id': x['id'], 'ma': x['ma'], 'ten': owner_names.get(x['id'], ''), 'nguoi': [nhan[key] for key in x['nguon']],
                     'chinh_da_sua': x['chinh_da_sua'], 'ly_do': x['ly_do'], 'chon': x['chon']} for x in ss['xoa']],
            'canh_bao': ss['canh_bao'],
            'thong_ke': {'tu_gop': sum(cells['loai'] == 'tu_gop' for cells in ss['o']), 'xung_dot': sum(cells['loai'] == 'xung_dot' for cells in ss['o']),
                         'them': len(ss['them']), 'xoa': len(ss['xoa'])}}


def summarize_list(assignments, n=8):
    assignments = list(dict.fromkeys(assignments))
    return ', '.join(assignments[:n]) + (f' … (+{len(assignments) - n})' if len(assignments) > n else '')


def unresolved_choices(result, chon):
    """Khóa của các mục xung đột chưa có lựa chọn."""
    missing = [item['khoa'] for item in result['o'] if (chon.get(item['khoa']) or item['chon']) is None]
    return missing + [x['khoa'] for x in result['xoa'] if (chon.get(x['khoa']) or x['chon']) is None]


def write_plan(result, chon, chinh):
    """Phần tính của apply_merge (không đọc ghi) → {'changes', 'moi' (như update_review nhận), 'xoa': [ID dòng xóa được, theo thứ tự xóa], 'o':
    số ô sửa, 'co_trang_thai', 'canh_bao'}. Còn xung đột chưa chọn, lựa chọn không hợp lệ → ValueError."""
    missing = unresolved_choices(result, chon)
    if missing:
        raise ValueError(f'Còn {len(missing)} chỗ xung đột chưa chọn — chọn hết rồi ghi.')
    delete_list = [x for x in result['xoa'] if (chon.get(x['khoa']) or x['chon']) == DELETE]
    dropped = {x['id'] for x in delete_list}
    changes, cell_count, has_status = {}, 0, False
    for item in result['o']:
        c = chon.get(item['khoa']) or item['chon']
        if c == MAIN_SOURCE or item['id'] in dropped:
            continue
        if c != BASE_SOURCE and c not in item['ban']:
            raise ValueError(f'Lựa chọn không hợp lệ cho {item["id"]} · {COLUMN_LABELS[item["cot"]]}.')
        v = item['goc'] if c == BASE_SOURCE else item['ban'][c]
        if cells_equal(v, item['chinh']):
            continue
        changes.setdefault(item['id'], {})[item['cot']] = v
        cell_count += 1
        has_status = has_status or (item['cot'] == '_trang_thai' and v != review.STATUS_CHUA)
    new_rows = []
    for t in result['them']:
        if chon.get(t['khoa'], True) is False:
            continue
        r = t['dong']
        new_row = {'_ma_ho_so': r['_ma_ho_so'], '_trang_thai': r['_trang_thai'], '_ghi_chu': cell_value(r, '_ghi_chu'),
              '_file_gcn': r.get('_file_gcn') or '', '_file_gt': r.get('_file_gt') or ''}
        new_row.update({c: cell_value(r, c) for c, _ in review.DATA_COLUMNS})
        new_rows.append(new_row)
        has_status = has_status or r['_trang_thai'] != review.STATUS_CHUA
    kept, deleted, warnings = list(chinh), [], []
    for x in delete_list:
        row = next((r for r in kept if r['_id'] == x['id']), None)
        reason = ra_soat.ly_do_khong_xoa(kept, row) if row else 'dòng không còn trong bảng'
        if reason:
            warnings.append(f'Không xóa dòng {x["id"]}: {reason}')
            continue
        kept.remove(row)
        deleted.append(x['id'])
    return {'changes': changes, 'moi': new_rows, 'xoa': deleted, 'o': cell_count, 'co_trang_thai': has_status, 'canh_bao': warnings}


def apply_merge(path, result, chon, chinh, backup_dir=None, mtime=None):
    """Ghi kết quả gộp vào bảng chính `path`. kq: kết quả compare_tables; chon: {khóa mục: lựa chọn} — ô: 'goc' | 'chinh' | 'b<i>'; xóa: 'xoa'
    | 'giu'; thêm: True | False (thiếu → mặc định của compare_tables; thêm mặc định True). chinh: dòng bảng chính lúc so.
    Một lần update_review cho mọi ô sửa + dòng thêm (một bản sao lưu, kiểm mtime), rồi xóa từng dòng. Còn xung đột chưa chọn →
    ValueError. → {'o', 'dong', 'them', 'xoa', 'co_trang_thai', 'canh_bao'}; lỗi ghi ném như update_review."""
    plan = write_plan(result, chon, chinh)
    path = Path(path)
    if plan['changes'] or plan['moi']:
        review.update_review(path, plan['changes'], new_rows=plan['moi'], backup_dir=backup_dir, mtime=mtime)
        mtime = None
    for _id in plan['xoa']:
        review.xoa_dong_review(path, _id, backup_dir=backup_dir, mtime=mtime)
        mtime = None
    return {'o': plan['o'], 'dong': len(plan['changes']), 'them': len(plan['moi']), 'xoa': len(plan['xoa']), 'co_trang_thai': plan['co_trang_thai'],
            'canh_bao': plan['canh_bao']}


def write_merge_log(td, noi_dung, luc=None):
    """Nhật ký một lần gộp → log/gop_ra_soat/<giờ>.json (giá trị ô ghi dạng chữ). → Path."""
    luc = luc or datetime.now()
    data = td['LOG'] / _LOG_DIR
    data.mkdir(parents=True, exist_ok=True)
    f = data / f'{luc:%Y%m%d_%H%M%S_%f}.json'
    f.write_text(json.dumps({'luc': luc.isoformat(timespec='seconds'), **noi_dung}, ensure_ascii=False, indent=1, default=display_text),
                 encoding='utf-8')
    return f
