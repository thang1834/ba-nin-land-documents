"""
Quy chủ trên trang Bản đồ (chế độ máy) ghi thẳng vào file phân loại Bước 1 — PHAN_LOAI_DAT.xlsx của phiên Bước 1 mới nhất của tổ dân
phố — kèm nhật ký (người dùng chốt 05/11/2026; trước đó ghi riêng vào ban_do/CAP_NHAT_THUA.xlsx).

- Mỗi ô sửa trên thẻ thửa (cột Tên chủ, Ghi chú) ghi NGAY một dòng vào ban_do/nhat_ky_quy_chu.xlsx (write_journal): Thời điểm, Máy,
  TDP, Phiên, Sheet, Mã tờ-thửa, Cột, Cũ, Mới — biết sửa gì, ở đâu, ai (máy) sửa, lúc nào.
- File phân loại được cập nhật ở NỀN (arrange_write → luồng _chay → ap_dung): giá trị MỚI NHẤT của từng (Mã tờ-thửa, Cột) trong nhật ký
  (theo cột Thời điểm, không theo thứ tự dòng — 12/11/2026; nhật ký chép vào ban_do/sao_luu/ trước lần ghi đầu mỗi ngày)
  ghi vào mọi sheet có thửa đó (sheet của thửa + TỔNG HỢP; dòng giữ nguyên sheet, người dùng chọn 05/11/2026). Ghi đè chứ không cộng
  dồn nên gọi lại bao nhiêu lần cũng vậy. Ghi lại cả file mất ~15 giây với Cẩm Lý (3,9 MB, ~50.000 dòng) nên gom các thửa chờ vào một
  lần ghi; file đang mở trong Excel thì giữ lại, thử lại sau.
- Chạy lại Bước 1 (dựng lại file từ Excel TDP) gọi ap_dung ngay sau khi ghi file → tên đã quy chủ trên bản đồ không mất.
- Lưu đơn ở trang Nhập đơn đăng ký (12/11/2026, ui/core/don_chu.py) ghi cùng nhật ký này với Cột "Thông tin chủ": thửa ở sheet cần quy chủ
  chưa điền Thông tin chủ nhận họ tên trên đơn — cùng đường ghi nền, cùng được áp lại khi chạy lại Bước 1.
- Thửa KHÔNG có trong danh sách phân loại (18/11/2026, người dùng: "cũng cho quy chủ (để dễ nhận diện tên) chứ không thay đổi gì ở danh
  sách của chúng ta"): tên gõ trên bản đồ ghi vào nhật ký với cột Sheet = NGOAI_DS, chỉ để nhận diện (nhãn, tooltip, tìm theo tên).
  moi_nhat bỏ các dòng này — không áp vào file phân loại, không vào Tiến độ / Báo cáo ngày / Cần quy chủ; outside_list đọc riêng.
"""

import os
import platform
import shutil
import sys
import tempfile
import threading
import time
import traceback
import zipfile
from datetime import datetime
from pathlib import Path

import openpyxl
from openpyxl.styles import Font, PatternFill
from openpyxl.utils.exceptions import InvalidFileException

import config
import loi_rust

SHEET = 'NHAT KY'
COLUMN = ['Thời điểm', 'Máy', 'TDP', 'Phiên', 'Sheet', 'Mã tờ-thửa', 'Cột', 'Cũ', 'Mới']
COLUMN_EDIT = ('Tên chủ', 'Ghi chú', 'Thông tin chủ')   # cột của file phân loại ghi qua nhật ký: hai cột đầu từ bản đồ, cột cuối từ Nhập đơn
COLUMN_CODE = 'Mã tờ-thửa'
OUTSIDE_LIST = 'Ngoài danh sách phân loại'         # cột Sheet của dòng quy chủ thửa không có trong danh sách phân loại (chỉ để nhận diện)
BATCH_WAIT_SECONDS = 2.0                             # chờ thêm sau ô sửa đầu để gom các ô sửa liền nhau vào một lần ghi file
RETRY_SECONDS = 15.0                            # file phân loại đang mở trong Excel / vừa bị Bước 1 ghi lại → thử lại sau

_JOURNAL_LOCK = threading.Lock()                    # hai tab cùng ghi nhật ký: nạp-thêm-ghi lần lượt
_FILE_LOCK = threading.Lock()                  # luồng nền và Bước 1 trong cùng tiến trình không ghi file phân loại cùng lúc
_MARKS = {}                                      # {file phân loại: (mtime trước các lần apply_use liền nhau, mtime sau lần cuối)}


def marker_read(path, mtime):
    """mtime dùng làm khóa nhớ khi trang đọc file phân loại: file vừa do ap_dung ghi (chỉ đổi Tên chủ / Ghi chú — trang đã phủ nhật ký
    lên dữ liệu đọc trước đó) → mtime trước các lần ghi đó, khỏi đọc lại cả file (~5 giây với Cẩm Lý) sau mỗi lần quy chủ."""
    m = _MARKS.get(str(path))
    return m[0] if m and m[1] == mtime else mtime


def _text(v):
    return '' if v is None else config.nfc(str(v)).strip()


def name_machine():
    """Như kho.ten_may (không nạp gói kho): GTDD_MAY, tên máy Windows, tên máy hệ điều hành."""
    return os.environ.get('GTDD_MAY') or os.environ.get('COMPUTERNAME') or platform.node() or 'may'


# ---------------------------------------------------------------- nhật ký
def _open_journal(path, **kw):
    """openpyxl.load_workbook nhật ký; file hỏng / không phải Excel / thiếu sheet → ValueError nêu tên file và cách sửa."""
    try:
        wb = openpyxl.load_workbook(path, **kw)
    except (zipfile.BadZipFile, InvalidFileException, KeyError) as e:
        raise ValueError(f'{Path(path).name} hỏng hoặc không phải file Excel ({type(e).__name__}) — mở bản sao lưu, hoặc đổi tên '
                         f'file này để app tạo nhật ký mới') from e
    if SHEET not in wb.sheetnames:
        wb.close()
        raise ValueError(f'{Path(path).name} không có sheet "{SHEET}" (có: {", ".join(wb.sheetnames)}) — mở file trong Excel, đổi '
                         f'tên sheet về đúng "{SHEET}", lưu, đóng Excel rồi tải lại trang')
    return wb


def read_journal(path):
    """→ danh sách dòng (dict chuỗi theo COT, đúng thứ tự ghi); file chưa có → []; file hỏng → ValueError."""
    path = Path(path)
    if not path.exists():
        return []
    wb = _open_journal(path, read_only=True, data_only=True)
    try:
        row = wb[SHEET].iter_rows(values_only=True)
        first = [_text(c) for c in next(row, ())]
        return [{c: _text(r[first.index(c)]) if c in first and first.index(c) < len(r) else '' for c in COLUMN}
                for r in row if r and any(v not in (None, '') for v in r)]
    finally:
        wb.close()


def write_journal(path, rows):
    """Thêm các dòng (dict theo COT; thiếu Thời điểm / Máy thì tự điền) vào cuối nhật ký; chưa có file thì tạo. Ghi file tạm rồi đổi tên.
    PermissionError khi file nhật ký đang mở trong Excel; ValueError khi file hỏng."""
    path = Path(path)
    now_text = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    with _JOURNAL_LOCK:
        _write_journal(path, rows, now_text, name_machine())


@loi_rust.choose_edit('ghi_nhat_ky_quy_chu')
def _write_journal(path, rows, now_text, machine):
    """Thân write_journal (trong khóa nhật ký): ô Thời điểm / Máy trống nhận `luc` / `may`."""
    if path.exists():
        wb = _open_journal(path)
        ws = wb[SHEET]
        _backup_daily(path)                    # nhật ký là nguồn duy nhất của tên chủ sửa trên Bản đồ (12/11/2026)
    else:
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = SHEET
        ws.append(COLUMN)
        for c in ws[1]:
            c.font = Font(bold=True)
            c.fill = PatternFill('solid', fgColor='DDEBF7')
        for column_letter, width in zip('ABCDEFGHI', (20, 12, 14, 18, 22, 12, 10, 30, 30)):
            ws.column_dimensions[column_letter].width = width
        ws.freeze_panes = 'A2'
    for d in rows:
        ws.append([_text(d.get(c)) or (now_text if c == 'Thời điểm' else machine if c == 'Máy' else None) for c in COLUMN])
        for c in ws[ws.max_row]:
            if isinstance(c.value, str) and c.value.startswith('='):
                c.data_type = 's'                  # ghi chú "=> ..." là chữ, không phải công thức
    path.parent.mkdir(parents=True, exist_ok=True)
    _save_temp(wb, path)


def _by_time(journal):
    """Dòng nhật ký xếp theo cột Thời điểm (sắp ổn định: cùng thời điểm giữ thứ tự trong file). Dòng không đọc được thời điểm (trống,
    gõ tay) đi theo dòng đọc được đứng ngay trước nó — file chưa ai đụng thì vẫn đúng thứ tự ghi."""
    keys, previous = [], datetime.min
    for d in journal:
        try:
            previous = datetime.fromisoformat(str(d.get('Thời điểm') or '')).replace(tzinfo=None)
        except ValueError:
            pass
        keys.append(previous)
    return [journal[i] for i in sorted(range(len(keys)), key=keys.__getitem__)]


def latest(journal, tdp=None):
    """{Mã tờ-thửa: {cột: giá trị mới nhất, 'Thời điểm': lúc sửa cuối, 'TDP': …, 'Phiên': …}} từ nhật ký. tdp (không None): chỉ dòng
    của TDP đó (so bằng config.normalize_tdp; dòng hay file chưa gắn TDP thì coi là khớp). "Mới nhất" theo cột Thời điểm, không theo thứ tự
    dòng (12/11/2026): mở nhật ký trong Excel, sắp xếp rồi lưu từng làm tên cũ bị áp trở lại. Thời điểm ghi tới giây — hai lần sửa cùng
    một ô trong một giây thì theo thứ tự dòng. Dòng của thửa ngoài danh sách phân loại (Sheet = NGOAI_DS) không tính — outside_list."""
    out = {}
    for d in _by_time(journal):
        code, column = d.get(COLUMN_CODE), d.get('Cột')
        if not code or column not in COLUMN_EDIT or d.get('Sheet') == OUTSIDE_LIST:
            continue
        if tdp is not None and tdp and d.get('TDP') and config.normalize_tdp(d['TDP']) != config.normalize_tdp(tdp):
            continue
        r = out.setdefault(code, {})
        r[column] = d.get('Mới', '')
        r.update({'Thời điểm': d.get('Thời điểm', ''), 'TDP': d.get('TDP', ''), 'Phiên': d.get('Phiên', '')})
    return out


def outside_list(journal):
    """{Mã tờ-thửa: {cột: giá trị mới nhất, 'Thời điểm': lúc sửa cuối}} chỉ từ dòng của thửa ngoài danh sách phân loại (Sheet = NGOAI_DS):
    tên gõ trên bản đồ để nhận diện thửa, không thuộc danh sách phân loại (moi_nhat bỏ các dòng này)."""
    out = {}
    for d in _by_time(journal):
        code, column = d.get(COLUMN_CODE), d.get('Cột')
        if not code or column not in COLUMN_EDIT or d.get('Sheet') != OUTSIDE_LIST:
            continue
        r = out.setdefault(code, {})
        r[column] = d.get('Mới', '')
        r['Thời điểm'] = d.get('Thời điểm', '')
    return out


# ---------------------------------------------------------------- áp vào file phân loại
def _save_temp(wb, path, before_replace=None):
    """Ghi wb ra file tạm cạnh path rồi os.replace. truoc_khi_thay(): gọi sau khi save xong, ngay trước khi đổi tên — ném lỗi thì không
    đè path; file tạm luôn được dọn."""
    fd, temp = tempfile.mkstemp(dir=path.parent, prefix=f'{path.stem}.', suffix='.tmp')
    os.close(fd)
    try:
        wb.save(temp)
        if before_replace:
            before_replace()
        os.replace(temp, path)
    finally:
        if os.path.exists(temp):
            os.remove(temp)


def _backup_daily(path):
    """Chép path vào <thư mục file>/sao_luu/<tên>_<ngày>.xlsx nếu hôm nay chưa có bản nào: bản trước lần ghi đầu tiên trong ngày."""
    backup = path.parent / 'sao_luu' / f'{path.stem}_{datetime.now():%Y%m%d}.xlsx'
    if not backup.exists():
        backup.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, backup)


def _header_row(ws):
    """(số dòng tiêu đề, {tên cột: chỉ số cột 1-based}) — tiêu đề là dòng có ô 'Mã tờ-thửa' trong 3 dòng đầu (file Bước 1: dòng 2)."""
    for i, row in enumerate(ws.iter_rows(min_row=1, max_row=3, values_only=True), 1):
        names = [_text(v) for v in row]
        if COLUMN_CODE in names:
            return i, {t: j + 1 for j, t in enumerate(names) if t}
    return None, {}


def apply_use(path, journal_path, tdp=''):
    """Ghi giá trị mới nhất trong nhật ký (của tdp) vào file phân loại path: mọi sheet có cột 'Mã tờ-thửa' và cột cần sửa. Chỉ ghi
    file khi có ô đổi; bản sao lưu đầu tiên mỗi ngày vào <thư mục file>/sao_luu/. → {'o': số ô đã đổi, 'thua': số thửa có ô đổi,
    'thieu': [mã trong nhật ký không có trong file]}. RuntimeError khi file vừa bị ghi lại trong lúc đang áp (Bước 1 chạy lại) —
    không đè, gọi lại sau; PermissionError khi file đang mở trong Excel."""
    path = Path(path)
    wanted = latest(read_journal(journal_path), tdp)
    if not wanted or not path.exists():
        return {'o': 0, 'thua': 0, 'thieu': []}
    with _FILE_LOCK:
        first = path.stat()
        result = _apply_file(path, wanted, (first.st_mtime_ns, first.st_size))
        if result['o']:
            previous_mark = _MARKS.get(str(path))
            _MARKS[str(path)] = (previous_mark[0] if previous_mark and previous_mark[1] == first.st_mtime else first.st_mtime, path.stat().st_mtime)
    return result


@loi_rust.choose_edit('ap_quy_chu')
def _apply_file(path, wanted, first):
    """Thân ap_dung (trong khóa file): ghi `can` (moi_nhat) vào file phân loại. dau: (st_mtime_ns, st_size) lúc bắt đầu; file đổi trước
    khi thay → RuntimeError."""
    wb = openpyxl.load_workbook(path)
    present, changed, cells = set(), set(), 0              # mã có trong file / mã có ô đổi / số ô đổi
    for ws in wb.worksheets:
        header_row, column = _header_row(ws)
        if not header_row:
            continue
        for row in ws.iter_rows(min_row=header_row + 1):
            code = _text(row[column[COLUMN_CODE] - 1].value) if column[COLUMN_CODE] <= len(row) else ''
            if code not in wanted:
                continue
            present.add(code)
            for c in COLUMN_EDIT:
                if c not in wanted[code] or c not in column or column[c] > len(row):
                    continue
                o, new_value = row[column[c] - 1], wanted[code][c]
                if _text(o.value) != new_value:
                    o.value = new_value or None
                    if new_value.startswith('='):
                        o.data_type = 's'
                    cells += 1
                    changed.add(code)
    result = {'o': cells, 'thua': len(changed), 'thieu': sorted(set(wanted) - present)}
    if cells:
        def unchanged():
            # So dấu SAU khi save ra file tạm (save ~15 giây với Cẩm Lý), ngay trước os.replace — như 2_gcn_tracker.save_register. Trước
            # 12/11/2026 so trước khi save: Bước 1 (tiến trình con) thay file đúng lúc đang save thì bản cũ đè lên kết quả Bước 1.
            after = path.stat()
            if (after.st_mtime_ns, after.st_size) != first:
                raise RuntimeError(f'{path.name} vừa được ghi lại trong lúc áp nhật ký — thử lại')
        unchanged()                               # đã đổi ngay từ lúc nạp: khỏi sao lưu, khỏi save
        _backup_daily(path)
        _save_temp(wb, path, unchanged)
    wb.close()
    return result


# ---------------------------------------------------------------- ghi nền (trang Bản đồ)
_STATE = {'cho': {}, 'dang': '', 'loi': '', 'xong_luc': '', 'xong': {}}   # cho: {đường dẫn file: (nhật ký, tdp)}
_EVENT = threading.Event()
_THREAD = []


def arrange_write(path, journal_path, tdp=''):
    """Đưa file phân loại vào hàng chờ ghi nền (luồng _chay gom các ô sửa liền nhau, ghi một lần)."""
    _STATE['cho'][str(path)] = (str(journal_path), tdp)
    if not _THREAD or not _THREAD[0].is_alive():
        _THREAD[:] = [threading.Thread(target=_run, name='gtdd-quy-chu', daemon=True)]
        _THREAD[0].start()
    _EVENT.set()


def status():
    """{'cho': số file chờ ghi, 'dang': tên file đang ghi, 'loi': lỗi lần ghi gần nhất, 'xong_luc': giờ ghi xong gần nhất}."""
    return {'cho': len(_STATE['cho']), 'dang': _STATE['dang'], 'loi': _STATE['loi'], 'xong_luc': _STATE['xong_luc']}


def use_write_background(seconds=30.0):
    """Bỏ các file đang chờ ghi nền và chờ lần ghi đang chạy (nếu có) xong, tối đa giay giây. Test gọi sau mỗi ca (tests/conftest.py) để
    việc nền của ca trước không chạy chồng sang ca sau (ca sau hay thay tạm shutil / os.replace / openpyxl toàn cục)."""
    _STATE['cho'].clear()
    deadline = time.monotonic() + seconds
    while _STATE['dang'] and time.monotonic() < deadline:
        time.sleep(0.05)


def _run():
    while True:
        _EVENT.wait()
        time.sleep(BATCH_WAIT_SECONDS)
        _EVENT.clear()
        for path, (journal_path, tdp) in list(_STATE['cho'].items()):
            _STATE['dang'] = Path(path).name                  # đặt trước khi lấy khỏi hàng chờ: use_write_background không lọt khe
            if _STATE['cho'].pop(path, None) is None:         # vừa bị use_write_background bỏ
                _STATE['dang'] = ''
                continue
            try:
                _STATE['xong'][path] = apply_use(path, journal_path, tdp)
                _STATE['loi'] = ''
                _STATE['xong_luc'] = datetime.now().strftime('%H:%M:%S')
            except PermissionError:
                _STATE['loi'] = f'{Path(path).name} đang mở trong Excel — đóng Excel, app tự ghi lại sau ít giây'
                _STATE['cho'].setdefault(path, (journal_path, tdp))
            except (RuntimeError, OSError) as e:
                _STATE['loi'] = f'Chưa ghi được vào {Path(path).name}: {e} — app tự thử lại'
                _STATE['cho'].setdefault(path, (journal_path, tdp))
            except Exception as e:                     # lỗi khác (nhật ký / file phân loại hỏng → ValueError…): báo, ghi chi tiết, luồng
                # sống tiếp — trước 10/11/2026 luồng chết im, mọi ô sửa sau đó không bao giờ vào file. Không xếp lại (lỗi lặp lại mãi);
                # ô sửa kế tiếp xếp lại, apply_use áp mọi giá trị mới nhất của nhật ký nên không mất gì.
                reason = str(e) if isinstance(e, ValueError) else 'lỗi không lường trước — chi tiết ở cửa sổ đen của chay_giao_dien.bat'
                _STATE['loi'] = f'Chưa ghi được vào {Path(path).name}: {reason}. Sửa xong nguyên nhân, sửa lại một ô bất kỳ để ghi lại'
                print(f'[quy chủ ghi nền] lỗi khi ghi {path}:', file=sys.stderr)
                traceback.print_exc()
            finally:
                _STATE['dang'] = ''
        if _STATE['cho']:
            time.sleep(RETRY_SECONDS)
            _EVENT.set()
