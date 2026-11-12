"""
Đọc và ghi sổ theo dõi THEO_DOI_GCN.xlsx cho màn Sổ theo dõi: chỉ sửa cột vàng (MANUAL_COLUMNS) theo khóa
"Mã tờ-thửa", giữ nguyên công thức cột Kiểm tra, dropdown, màu, độ rộng, sheet khác; sao lưu trước khi ghi.
Quy tắc cột/dropdown lấy từ scripts/2_gcn_tracker.py (không chép lại).

Chế độ kho Drive (KHO_BACKEND=drive): sổ là Google Sheet trên kho — load_kho / apply_changes_kho đọc và ghi qua lớp bảng
(kho/bang.py) bằng Gmail đang đăng nhập; ghi kèm giá trị lúc nạp nên ô người khác vừa sửa trên trình duyệt không bị đè.
"""

import re
import threading
import unicodedata
from pathlib import Path

import openpyxl
from openpyxl.utils.cell import column_index_from_string
from openpyxl.utils.datetime import from_excel

from core import paths

T = paths.load_script('2_gcn_tracker.py')
KEY = 'Mã tờ-thửa'


def _s(v):
    """Chuỗi so / ghi: NFC + bỏ khoảng trắng hai đầu — ô sổ gõ dấu tổ hợp khớp dropdown, tiêu đề và giá trị người sửa trên web."""
    return '' if v is None else unicodedata.normalize('NFC', str(v)).strip()


COT_TIM = (KEY, 'Thông tin chủ', 'Chủ sử dụng xác minh', T.HO_SO_GCN, T.DON_DKDD)     # ô Tìm của trang Sổ theo dõi


def khoa_tim(rec):
    """Khóa cho ô Tìm của trang Sổ theo dõi: COT_TIM (mã tờ-thửa, chủ BĐĐC, chủ xác minh, mã hồ sơ GCN/GT, mã đơn ĐKĐĐ) gấp dấu
    (config.khong_dau) — gõ có dấu hay không, dấu gộp hay dấu rời đều khớp; tính một lần lúc nạp (loader có cache)."""
    return paths.config.khong_dau(' '.join(str(rec.get(c, '') or '') for c in COT_TIM))


LOC_NOP = ['(tất cả)', 'Đã nộp', 'Chưa nộp']     # hai ô lọc của trang Sổ theo dõi (06/11/2026, thay Xác minh chủ / Tình trạng cấp GCN)


def da_nop_gcn(rec):
    """Thửa đã nộp hồ sơ GCN/GT: có mã ở "Hồ sơ GCN/GT" hoặc "Đã thu GCN" = Đã thu GCN (Bước 5 ghi cả hai; người nhập tay có thể chỉ
    đánh một ô)."""
    return bool(_s(rec.get(T.HO_SO_GCN))) or _s(rec.get(T.DA_THU)) == T.DA_THU


def da_nop_don(rec):
    """Thửa đã nộp đơn ĐKĐĐ (chưa có GCN): có mã ở "Đơn ĐKĐĐ" hoặc "Đã thu CCCD" = Đã thu CCCD (Bước 5 ghi cả hai cho dòng đơn)."""
    return bool(_s(rec.get(T.DON_DKDD))) or _s(rec.get(T.DA_THU_CCCD)) == T.DA_THU_CCCD


def khop_loc_nop(rec, loc_gcn, loc_don):
    """Dòng khớp hai ô lọc LOC_NOP của trang Sổ theo dõi (Hồ sơ GCN/GT, Đơn ĐKĐĐ)."""
    def khop(loc, da):
        return loc == LOC_NOP[0] or (loc == 'Đã nộp') == da
    return khop(loc_gcn, da_nop_gcn(rec)) and khop(loc_don, da_nop_don(rec))


def cot_thieu(tieu_de):
    """Cột của cấu trúc sổ hiện hành (trừ Kiểm tra) không có trong dòng tiêu đề — sổ cấu trúc cũ chưa chạy Bước 2 để chuyển."""
    co = {_s(h) for h in tieu_de}
    return [c for c in T.ALL_COLUMNS if c != T.CHECK_COLUMN and c not in co]


def check_rules(row):
    """Ba quy tắc của công thức cột Kiểm tra trong write_tracker (openpyxl không tính công thức nên tính lại ở đây)."""
    if _s(row.get('Tình trạng cấp GCN')) == 'Chưa cấp' and _s(row.get('Đã thu GCN')) != 'Không áp dụng':
        return 'Chưa cấp GCN → Đã thu GCN phải là Không áp dụng'
    if _s(row.get('Tình trạng giấy')) == 'Báo mất' and _s(row.get('Lý do chưa thu')) == '':
        return 'Báo mất: ghi lý do chưa thu, không đánh Không áp dụng'
    if _s(row.get('Xác minh chủ')) == 'Đã xác minh' and _s(row.get('Chủ sử dụng xác minh')) == '':
        return 'Đã xác minh nhưng trống chủ sử dụng'
    return ''


def cac_sheet(path):
    """Các sheet thửa có trong sổ .xlsx, theo thứ tự T.CAC_SHEET_THUA (THEO DÕI, HỒ SƠ OCR) — ô chọn sheet của trang Sổ theo dõi."""
    wb = openpyxl.load_workbook(path, read_only=True)
    try:
        return [s for s in T.CAC_SHEET_THUA if s in wb.sheetnames]
    finally:
        wb.close()


# ---------- đọc nhanh một sheet (sổ 28 nghìn dòng: iter_rows của openpyxl ~5 giây, ở đây ~1,5 giây) ----------
# openpyxl 3.1 ghi mọi ô chữ thành chuỗi nội tuyến (<is><t>…</t></is>) và đọc lại từng ô qua lớp mô tả chậm. dong_nhanh đọc thẳng XML
# của sheet bằng mẫu CHẶT: chỉ nhận đúng các dạng ô đã biết (chuỗi nội tuyến, chuỗi dùng chung, số, ngày theo định dạng, đúng/sai, kết
# quả công thức); số ô khớp mẫu phải bằng số thẻ <c của sheet — thấy dạng khác (chữ nhiều định dạng, CDATA, ô thiếu tọa độ, file không
# phải UTF-8…) thì trả None để load() đọc bằng iter_rows như trước. Kết quả từng ô giống hệt iter_rows(values_only=True).
_HANG_XML = re.compile(r'r="(\d+)"[^<>]*?>')
_O_XML = re.compile(
    r'<c r="([A-Z]+)\d+"(?: s="(\d+)")?(?: t="(\w+)")?'
    r'(?:/>|>(?:<f[^<>]*?(?:/>|>[^<]*</f>))?'
    r'(?:<v>([^<]*)</v>|<v/>|(<is>)<t(?: xml:space="preserve")?(?:/>|>([^<]*)</t>)</is>)?</c>)')
_THAM_XML = re.compile(r'&(?:#x([0-9a-fA-F]+)|#(\d+)|(amp|lt|gt|quot|apos));|&')
_TEN_THAM = {'amp': '&', 'lt': '<', 'gt': '>', 'quot': '"', 'apos': "'"}


def _thay_tham(m):
    if m.group(1):
        return chr(int(m.group(1), 16))
    if m.group(2):
        return chr(int(m.group(2)))
    return _TEN_THAM[m.group(3)]                # '&' trần (XML sai) → KeyError → dong_nhanh trả None


def _chu_xml(s):
    """Chữ trong XML → chuỗi như bộ phân tích XML trả: xuống dòng \\r\\n / \\r thành \\n, rồi thay tham chiếu (&amp; &#10; …)."""
    if '\r' in s:
        s = s.replace('\r\n', '\n').replace('\r', '\n')
    return _THAM_XML.sub(_thay_tham, s) if '&' in s else s


def dong_nhanh(wb, ws):
    """Các dòng của sheet ws (sổ mở read_only + data_only) → [[giá trị theo cột]…] từ dòng 1, dòng trống giữa chừng bỏ qua, dòng ngắn
    không đệm; None khi sheet có dạng mẫu không nhận (người gọi đọc bằng ws.iter_rows)."""
    try:
        raw = wb._archive.read(ws._worksheet_path)
        chung, moc = ws._shared_strings, wb.epoch
        ngay, khoang = {str(i) for i in wb._date_formats}, {str(i) for i in wb._timedelta_formats}
        max_row, max_col = ws.max_row, ws.max_column
        ma = re.match(rb'<\?xml[^>]*?encoding=["\']([\w-]+)', raw)
        if ma and ma.group(1).lower() != b'utf-8':
            return None
        raw = raw.decode('utf-8')
        khuc = raw.split('<row ')
        if '<sheetData' not in raw or '<row>' in raw or '<row/>' in raw or '<c>' in raw or '<c/>' in raw or '<c ' in khuc[0]:
            return None
        out, truoc, cot_cua = [], 0, {}
        for k in khuc[1:]:
            m = _HANG_XML.match(k)
            if m is None:
                return None
            r = int(m.group(1))
            if r <= truoc or (not out and r != 1):          # dòng lộn thứ tự / sheet không bắt đầu từ dòng 1: iter_rows xử lý riêng
                return None
            truoc = r
            o = _O_XML.findall(k)
            if len(o) != k.count('<c '):
                return None
            if max_row is not None and r > max_row:
                continue
            hang = []
            for chu_cot, s, t, v, co_is, chuoi in o:
                if t == 'inlineStr':
                    if not co_is:
                        continue
                    gt = _chu_xml(chuoi)
                elif not v:
                    continue
                elif not t or t == 'n':
                    gt = float(v) if ('.' in v or 'E' in v or 'e' in v) else int(v)
                    if s in ngay:
                        try:
                            gt = from_excel(gt, moc, timedelta=s in khoang)
                        except (OverflowError, ValueError):
                            gt = '#VALUE!'
                elif t == 's':
                    gt = chung[int(v)]
                elif t == 'b':
                    gt = bool(int(v))
                elif t == 'str' or t == 'e':
                    gt = _chu_xml(v)
                else:
                    return None
                c = cot_cua.get(chu_cot) or cot_cua.setdefault(chu_cot, column_index_from_string(chu_cot))
                if max_col is not None and c > max_col:
                    continue
                if len(hang) < c:
                    hang.extend([None] * (c - len(hang)))
                hang[c - 1] = gt
            if max_col is None and o:                       # sheet không ghi <dimension>: iter_rows lấy bề rộng dòng theo ô CUỐI trong file
                del hang[column_index_from_string(o[-1][0]):]
            out.append(hang)
        return out
    except Exception:                                       # noqa: BLE001 — openpyxl bản khác / XML lạ: đọc bằng iter_rows
        return None


def load(path, thieu=None, sheet=None):
    """→ (danh sách dict theo ALL_COLUMNS, mtime) của sheet thửa `sheet` (mặc định THEO DÕI; HỒ SƠ OCR — 06/11/2026). Giá trị chuỗi NFC
    (T.chuan_so, như load_kho đọc Sheet đã NFC); Kiểm tra tính lại bằng check_rules. thieu (list): nhận thêm các cột sổ chưa có
    (cot_thieu — sổ cấu trúc cũ; ô của chúng để trống). Sổ không có sheet THEO DÕI (đổi tên / xóa trong Excel) → ValueError có câu
    cách xử lý; không có sheet HỒ SƠ OCR → danh sách rỗng."""
    path = Path(path)
    sheet = sheet or T.TRACKER_SHEET
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    if sheet not in wb.sheetnames:
        wb.close()
        if sheet != T.TRACKER_SHEET:
            return [], path.stat().st_mtime
        raise ValueError(f'Sổ {path.name} không có sheet "{T.TRACKER_SHEET}" (đã đổi tên hoặc xóa trong Excel?) — mở bằng Excel đặt lại '
                         f'tên sheet "{T.TRACKER_SHEET}" (hoặc lấy bản trong theo_doi/sao_luu/) rồi tải lại trang (F5).')
    ws = wb[sheet]
    rows = dong_nhanh(wb, ws)
    if rows is None:
        rows = list(ws.iter_rows(values_only=True))
    wb.close()          # read_only giữ file mở → Windows không cho ghi đè sau đó
    if not rows:
        return [], path.stat().st_mtime
    hdr = [_s(h) for h in rows[0]]
    if thieu is not None:
        thieu += cot_thieu(hdr)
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


_KHOA_GHI = threading.Lock()       # hai tab (hai yêu cầu cùng tiến trình máy chủ) lưu cùng lúc: nạp-sửa-ghi lần lượt, không mất sửa


SoDaDoi = T.SoDaDoi        # apply_changes: sổ bị ghi ở nơi khác (Bước 2 / Bước 5 chạy ngoài app, Excel) trong lúc đang lưu — không ghi


class DoiNgoai(RuntimeError):
    """apply_changes(goc=…): ô sắp ghi không còn giữ giá trị lúc bắt đầu sửa trên bản sổ vừa nạp TRONG khóa ghi (tab khác / Excel / máy
    khác đã sửa đúng ô đó) — không ghi gì. .o = [(Mã tờ-thửa, cột)]."""

    def __init__(self, o):
        super().__init__(f'{len(o)} ô đã bị sửa ngoài')
        self.o = o


def apply_changes(path, changes, backup_dir=None, sheet=None, goc=None):
    """Ghi thay đổi vào sheet thửa `sheet` của file (mặc định THEO DÕI; chỉ cột vàng). Mọi lần ghi trong tiến trình đi lần lượt (khóa),
    áp lên bản vừa nạp trong khóa, qua tên tạm riêng mỗi lần rồi os.replace. Sao lưu trước; ném SoDaDoi khi sổ bị ghi ở nơi khác giữa
    lúc nạp và lúc ghi (không đè), PermissionError khi file đang mở; KeyError khi khóa lạ. goc = {khóa: {cột: giá trị lúc bắt đầu sửa}}
    (giao diện mới, 10/11/2026): so ngay trên bản nạp trong khóa — ô đã khác cả giá trị gốc lẫn giá trị mới → DoiNgoai, không ghi gì
    (05 "Bổ sung sau soát" A10; nơi khác đã ghi đúng giá trị mình gõ thì không coi là xung đột — D.161, B32)."""
    errors = validate(changes)
    if errors:
        raise ValueError('; '.join(errors))
    with _KHOA_GHI:
        return _ghi_so(Path(path), changes, backup_dir, sheet or T.TRACKER_SHEET, goc)


def _ghi_so(path, changes, backup_dir, sheet=None, goc=None):
    """Thân apply_changes (chạy trong khóa ghi). Nạp / ghi ô / lưu dùng chung với Bước 5 (2_gcn_tracker.mo_so, dat_o, luu_so)."""
    backup_dir = Path(backup_dir) if backup_dir else paths.config.THEO_DOI_BACKUP
    wb, ws, hm, row_of, dau = T.mo_so(path, sheet or T.TRACKER_SHEET)
    for key in changes:
        if key == '':                              # dòng gõ tay dưới bảng trong Excel: không có khóa để ghi theo
            raise KeyError('Dòng có Mã tờ-thửa trống trong sổ (gõ tay dưới bảng trong Excel?) không lưu được — điền Mã tờ-thửa cho '
                           'dòng đó bằng Excel, hoặc bỏ sửa ở dòng đó ("↻ Đọc lại")')
        if key not in row_of:
            raise KeyError(f'Không có thửa "{key}" trong sổ theo dõi — sổ vừa bị sửa ngoài? Bấm "↻ Đọc lại" rồi sửa lại')
    if goc is not None:
        doi = [(key, c) for key, d in changes.items() for c, v in d.items()
               if c in hm and _s(T.chuan_so(ws.cell(row_of[key], hm[c]).value)) not in (_s(goc.get(key, {}).get(c)), _s(v))]
        if doi:
            raise DoiNgoai(doi)
    for key, d in changes.items():
        for c, v in d.items():
            T.dat_o(ws, hm, row_of[key], c, v)
    T.luu_so(wb, path, dau, backup_dir)
    return len(changes)


# ---------- chế độ kho Drive: Google Sheet ----------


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


def load_kho(b, t, thieu=None):
    """Như load nhưng từ Google Sheet t: danh sách dict theo ALL_COLUMNS (chuỗi); Kiểm tra tính lại bằng check_rules. thieu như load
    (Sheet chưa nâng cấu trúc — biết được khi sổ có ít nhất một dòng)."""
    from kho.bang import BangRef
    out = []
    dong = b.doc(BangRef(t.id, T.TRACKER_SHEET), T.cot_sheets())
    if thieu is not None and dong:
        thieu += cot_thieu([c for c in dong[0] if c != '_dong'])
    for r in dong:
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
