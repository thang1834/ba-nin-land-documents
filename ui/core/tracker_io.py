"""
Đọc và ghi sổ theo dõi THEO_DOI_GCN.xlsx cho màn Sổ theo dõi: chỉ sửa cột vàng (MANUAL_COLUMNS) theo khóa
"Mã tờ-thửa", giữ nguyên công thức cột Kiểm tra, dropdown, màu, độ rộng, sheet khác; sao lưu trước khi ghi.
Quy tắc cột/dropdown lấy từ scripts/2_gcn_tracker.py (không chép lại).
"""

import os
import shutil
from datetime import datetime
from pathlib import Path

import openpyxl

from core import paths

T = paths.load_script('2_gcn_tracker.py')
KEY = 'Mã tờ-thửa'
TEXT_FORMAT_COLS = {'Số CCCD', 'Mã hồ sơ'}


def _s(v):
    return '' if v is None else str(v).strip()


def check_rules(row):
    """Ba quy tắc của công thức cột Kiểm tra trong write_tracker (openpyxl không tính công thức nên tính lại ở đây)."""
    if _s(row.get('Tình trạng cấp GCN')) == 'Chưa cấp' and _s(row.get('Đã thu GCN')) != 'Không áp dụng':
        return 'Chưa cấp GCN → Đã thu GCN phải là Không áp dụng'
    if _s(row.get('Tình trạng giấy')) == 'Báo mất' and _s(row.get('Lý do chưa thu')) == '':
        return 'Báo mất: ghi lý do chưa thu, không đánh Không áp dụng'
    if _s(row.get('Xác minh chủ')) == 'Đã xác minh' and _s(row.get('Chủ sử dụng xác minh')) == '':
        return 'Đã xác minh nhưng trống chủ sử dụng'
    return ''


def load(path):
    """→ (danh sách dict theo ALL_COLUMNS, mtime). Giá trị chuỗi; Kiểm tra tính lại bằng check_rules."""
    path = Path(path)
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    ws = wb[T.TRACKER_SHEET]
    rows = list(ws.iter_rows(values_only=True))
    wb.close()          # read_only giữ file mở → Windows không cho ghi đè sau đó
    if not rows:
        return [], path.stat().st_mtime
    hdr = [_s(h) for h in rows[0]]
    out = []
    for r in rows[1:]:
        if all(v in (None, '') for v in r):
            continue
        d = dict(zip(hdr, r))
        rec = {c: T.text(d.get(c)) for c in T.ALL_COLUMNS if c != T.CHECK_COLUMN}
        rec[T.CHECK_COLUMN] = check_rules(rec)
        out.append(rec)
    return out, path.stat().st_mtime


def diff(original, edited):
    """So hai danh sách dict (cùng thứ tự, cùng khóa) → {Mã tờ-thửa: {cột vàng: giá trị mới}}."""
    by_key = {r[KEY]: r for r in original}
    changes = {}
    for e in edited:
        o = by_key.get(e[KEY])
        if o is None:
            continue
        d = {c: _s(e.get(c)) for c in T.MANUAL_COLUMNS if _s(e.get(c)) != _s(o.get(c))}
        if d:
            changes[e[KEY]] = d
    return changes


def validate(changes):
    """Từ chối cột không phải cột vàng và giá trị ngoài dropdown. → danh sách lỗi (rỗng = hợp lệ)."""
    errors = []
    for key, d in changes.items():
        for c, v in d.items():
            if c not in T.MANUAL_COLUMNS:
                errors.append(f'{key}: cột "{c}" không được sửa trên web')
            elif c in T.DROPDOWNS and v and v not in T.DROPDOWNS[c]:
                errors.append(f'{key}: "{c}" phải là một trong {T.DROPDOWNS[c]}')
    return errors


def apply_changes(path, changes, backup_dir=None):
    """Ghi thay đổi vào file (chỉ cột vàng). Sao lưu trước; ném PermissionError khi file đang mở; KeyError khi khóa lạ."""
    errors = validate(changes)
    if errors:
        raise ValueError('; '.join(errors))
    path = Path(path)
    backup_dir = Path(backup_dir) if backup_dir else paths.config.THEO_DOI_BACKUP
    wb = openpyxl.load_workbook(path)
    ws = wb[T.TRACKER_SHEET]
    hm = {_s(c.value): i for i, c in enumerate(ws[1], 1) if c.value not in (None, '')}
    key_col = hm[KEY]
    row_of = {}
    for r in range(2, ws.max_row + 1):
        v = ws.cell(r, key_col).value
        if v not in (None, ''):
            row_of[T.text(v)] = r
    for key in changes:
        if key not in row_of:
            raise KeyError(f'Không có thửa "{key}" trong sổ theo dõi')
    for key, d in changes.items():
        r = row_of[key]
        for c, v in d.items():
            cell = ws.cell(r, hm[c])
            cell.value = v if v != '' else None
            if c in TEXT_FORMAT_COLS:
                cell.number_format = '@'
    backup_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(path, backup_dir / f'{path.stem}_{datetime.now().strftime("%Y%m%d_%H%M%S")}.xlsx')
    tmp = path.with_name(path.stem + '.tmp.xlsx')
    wb.save(tmp)
    os.replace(tmp, path)
    return len(changes)
