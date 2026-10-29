"""
Đọc và ghi sổ theo dõi THEO_DOI_GCN.xlsx cho màn Sổ theo dõi: chỉ sửa cột vàng (MANUAL_COLUMNS) theo khóa
"Mã tờ-thửa", giữ nguyên công thức cột Kiểm tra, dropdown, màu, độ rộng, sheet khác; sao lưu trước khi ghi.
Quy tắc cột/dropdown lấy từ scripts/2_gcn_tracker.py (không chép lại).

Chế độ kho Drive (KHO_BACKEND=drive): sổ là Google Sheet trên kho — load_kho / apply_changes_kho đọc và ghi qua lớp bảng
(kho/bang.py) bằng Gmail đang đăng nhập; ghi kèm giá trị lúc nạp nên ô người khác vừa sửa trên trình duyệt không bị đè.
"""

import os
import shutil
import tempfile
import threading
import unicodedata
from datetime import datetime
from pathlib import Path

import openpyxl

from core import paths

T = paths.load_script('2_gcn_tracker.py')
KEY = 'Mã tờ-thửa'
TEXT_FORMAT_COLS = {'Số CCCD', 'Mã hồ sơ'}


def _s(v):
    """Chuỗi so / ghi: NFC + bỏ khoảng trắng hai đầu — ô sổ gõ dấu tổ hợp khớp dropdown, tiêu đề và giá trị người sửa trên web."""
    return '' if v is None else unicodedata.normalize('NFC', str(v)).strip()


def khoa_tim(rec):
    """Khóa cho ô Tìm của trang Sổ theo dõi: Mã tờ-thửa + Tên chủ + Thông tin chủ gấp dấu (config.khong_dau) — gõ có dấu hay không,
    dấu gộp hay dấu rời đều khớp; tính một lần lúc nạp (loader có cache)."""
    return paths.config.khong_dau(f"{rec.get(KEY, '')} {rec.get('Tên chủ', '')} {rec.get('Thông tin chủ', '')}")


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
    """→ (danh sách dict theo ALL_COLUMNS, mtime). Giá trị chuỗi NFC (T.chuan_so, như load_kho đọc Sheet đã NFC); Kiểm tra tính lại
    bằng check_rules. Sổ không có sheet THEO DÕI (đổi tên / xóa trong Excel) → ValueError có câu cách xử lý."""
    path = Path(path)
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    if T.TRACKER_SHEET not in wb.sheetnames:
        wb.close()
        raise ValueError(f'Sổ {path.name} không có sheet "{T.TRACKER_SHEET}" (đã đổi tên hoặc xóa trong Excel?) — mở bằng Excel đặt lại '
                         f'tên sheet "{T.TRACKER_SHEET}" (hoặc lấy bản trong theo_doi/sao_luu/) rồi tải lại trang (F5).')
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
        rec = {c: T.chuan_so(d.get(c)) for c in T.ALL_COLUMNS if c != T.CHECK_COLUMN}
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


def gop_sua(sua, rows, hien, edited):
    """Đệm ô vàng đã sửa chưa lưu của trang Sổ theo dõi: sua = {Mã tờ-thửa: {cột: (giá trị lúc bắt đầu sửa, giá trị mới)}} (sửa tại
    chỗ). Gộp ô vừa sửa trên bảng (diff(hien, edited) — hien là các dòng đang hiện, đã phủ đệm) vào đệm; giá trị lúc bắt đầu sửa lấy
    từ sổ vừa nạp (rows) lần đầu ô được sửa — để lưu kèm, ô người khác sửa sau đó không bị đè. Ô mang đúng giá trị đang có trong sổ
    thì bỏ khỏi đệm. → sua."""
    theo_khoa = {r[KEY]: r for r in rows}
    for k, d in diff(hien, edited).items():
        o = sua.setdefault(k, {})
        for c, v in d.items():
            o[c] = (o[c][0] if c in o else _s(theo_khoa.get(k, {}).get(c)), v)
    for k in list(sua):
        if k in theo_khoa:
            sua[k] = {c: gm for c, gm in sua[k].items() if gm[1] != _s(theo_khoa[k].get(c))}
        if not sua[k]:
            del sua[k]
    return sua


def doi_ngoai(sua, rows):
    """Ô trong đệm sửa (gop_sua) mà sổ vừa nạp (rows) không còn giữ giá trị lúc bắt đầu sửa — đã bị ghi ngoài (Excel, máy khác) sau
    đó. → [(Mã tờ-thửa, cột)]."""
    theo_khoa = {r[KEY]: r for r in rows}
    return [(k, c) for k, o in sua.items() if k in theo_khoa for c, (g, _) in o.items() if _s(theo_khoa[k].get(c)) != g]


def validate(changes):
    """Từ chối cột không phải cột vàng và giá trị ngoài dropdown. → danh sách lỗi (rỗng = hợp lệ)."""
    errors = []
    for key, d in changes.items():
        for c, v in d.items():
            if c not in T.MANUAL_COLUMNS:
                errors.append(f'{key}: cột "{c}" không được sửa trên web')
            elif c in T.DROPDOWNS and _s(v) and _s(v) not in T.DROPDOWNS[c]:
                errors.append(f'{key}: "{c}" phải là một trong {T.DROPDOWNS[c]}')
    return errors


_KHOA_GHI = threading.Lock()       # hai tab (hai phiên Streamlit cùng tiến trình) lưu cùng lúc: nạp-sửa-ghi lần lượt, không mất sửa


class SoDaDoi(RuntimeError):
    """apply_changes: sổ bị ghi ở nơi khác (Bước 2 chạy ngoài app, Excel) trong lúc đang lưu — không ghi."""


def apply_changes(path, changes, backup_dir=None):
    """Ghi thay đổi vào file (chỉ cột vàng). Mọi lần ghi trong tiến trình đi lần lượt (khóa), áp lên bản vừa nạp trong khóa, qua tên
    tạm riêng mỗi lần rồi os.replace. Sao lưu trước; ném SoDaDoi khi sổ bị ghi ở nơi khác giữa lúc nạp và lúc ghi (không đè),
    PermissionError khi file đang mở; KeyError khi khóa lạ."""
    errors = validate(changes)
    if errors:
        raise ValueError('; '.join(errors))
    with _KHOA_GHI:
        return _ghi_so(Path(path), changes, backup_dir)


def _ghi_so(path, changes, backup_dir):
    """Thân apply_changes (chạy trong khóa ghi)."""
    backup_dir = Path(backup_dir) if backup_dir else paths.config.THEO_DOI_BACKUP
    dau = T.dau_so(path)
    wb = openpyxl.load_workbook(path)
    ws = wb[T.TRACKER_SHEET]
    hm = {_s(c.value): i for i, c in enumerate(ws[1], 1) if c.value not in (None, '')}
    key_col = hm[KEY]
    row_of = {}
    for r in range(2, ws.max_row + 1):
        v = ws.cell(r, key_col).value
        if v not in (None, ''):
            row_of[T.chuan_so(v)] = r
    for key in changes:
        if key == '':                              # dòng gõ tay dưới bảng trong Excel: không có khóa để ghi theo
            raise KeyError('Dòng có Mã tờ-thửa trống trong sổ (gõ tay dưới bảng trong Excel?) không lưu được — điền Mã tờ-thửa cho '
                           'dòng đó bằng Excel, hoặc bỏ sửa ở dòng đó ("↻ Đọc lại")')
        if key not in row_of:
            raise KeyError(f'Không có thửa "{key}" trong sổ theo dõi — sổ vừa bị sửa ngoài? Bấm "↻ Đọc lại" rồi sửa lại')
    for key, d in changes.items():
        r = row_of[key]
        for c, v in d.items():
            cell = ws.cell(r, hm[c])
            cell.value = v if v != '' else None
            if c in TEXT_FORMAT_COLS:
                cell.number_format = '@'
    backup_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(path, backup_dir / f'{path.stem}_{datetime.now().strftime("%Y%m%d_%H%M%S_%f")}.xlsx')   # tới micro giây: hai lần lưu trong một giây không đè nhau (T1-309)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f'{path.stem}.', suffix='.tmp')
    os.close(fd)
    try:
        wb.save(tmp)
        if T.dau_so(path) != dau:                  # Bước 2 dòng lệnh / Excel vừa ghi sổ sau lúc nạp: không đè bản đó
            raise SoDaDoi(f'{path.name} vừa được ghi ở nơi khác')
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise
    return len(changes)


# ---------- chế độ kho Drive: Google Sheet ----------

def tren_kho():
    import kho
    return kho.che_do() == 'drive'


def ket_noi_kho():
    """(Kho, Bang) bằng Gmail đang đăng nhập máy này; việc 'so_theo_doi' ghi vào tab _NHAT_KY của sổ."""
    import kho
    return kho.mo_kho_bang('nguoi', 'so_theo_doi')


NHO_SO_GIAY = 15            # trang Sổ theo dõi: phiên bản sổ trên kho nhớ ngần này giây (so_kho_nho)


def so_kho(k, dia_ban):
    """TepKho của sổ trên kho (None nếu chưa có) — đọc mỗi lần để có phiên bản Drive mới nhất (đổi khi có người sửa)."""
    return T.mo_so_kho(k, dia_ban, chuyen_xlsx=False)


def so_kho_nho(k, dia_ban):
    """so_kho nhớ NHO_SO_GIAY giây cho mỗi lượt vẽ trang Sổ theo dõi (trước 29/10/2026 mỗi ô sửa một lời gọi Drive): sửa của người
    khác hiện chậm tối đa chừng ấy — ô đã bị sửa trên trình duyệt vẫn không bị đè (ghi kèm giá trị lúc nạp). Lưu / ↻ Đọc lại / Bước 2
    chạy xong bỏ nhớ (quen_so_kho, kho_ui.lam_moi_sau_viec); khóa có mốc đăng nhập — đổi Gmail thì đọc bằng kết nối mới."""
    from core import kho_ui
    return kho_ui.nho(('so_kho', dia_ban, kho_ui.moc_dang_nhap()), lambda: so_kho(k, dia_ban), giay=NHO_SO_GIAY)


def quen_so_kho():
    from core import kho_ui
    kho_ui.lam_moi(('so_kho',))


def load_kho(b, t):
    """Như load nhưng từ Google Sheet t: danh sách dict theo ALL_COLUMNS (chuỗi); Kiểm tra tính lại bằng check_rules."""
    from kho.bang import BangRef
    out = []
    for r in b.doc(BangRef(t.id, T.TRACKER_SHEET), T.cot_sheets()):
        rec = {c: T.chuan_so(r.get(c)) for c in T.ALL_COLUMNS if c != T.CHECK_COLUMN}
        rec[T.CHECK_COLUMN] = check_rules(rec)
        out.append(rec)
    return out


def apply_changes_kho(b, t, changes, goc):
    """Ghi thay đổi cột vàng lên Google Sheet t theo khóa, kèm giá trị lúc nạp (goc: {khóa: dòng đã nạp}). → KetQua: ghi (khóa, cột),
    xung_dot (ô đã bị sửa trên trình duyệt sau khi nạp — không đè), khong_co (thửa không còn trong sổ). Không sao lưu: Sheet có lịch
    sử phiên bản và tab _NHAT_KY ghi email, cũ → mới. ValueError khi cột / giá trị không hợp lệ."""
    from kho.bang import BangRef
    errors = validate(changes)
    if errors:
        raise ValueError('; '.join(errors))
    return b.upsert_theo_khoa(BangRef(t.id, T.TRACKER_SHEET), T.cot_sheets(), KEY, [{KEY: k, **d} for k, d in changes.items()],
                              cot_ghi=sorted({c for d in changes.values() for c in d}),
                              ky_vong={k: {c: goc.get(k, {}).get(c, '') for c in d} for k, d in changes.items()})
