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

from core import paths
import loi_rust
from excel_io import dong_nhanh  # noqa: E402 — core.paths đưa scripts/ vào sys.path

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


# Nhãn sheet và các cột ẩn sẵn của trang Sổ theo dõi — dùng chung cho máy chủ giao diện trên máy (ui/api/routers/so_theo_doi.py) và máy chủ
# trung tâm (trung_tam/routers/so_theo_doi.py trả kèm để trang không chép lại hằng)
TEN_SHEET = {T.TRACKER_SHEET: 'Thửa phân loại', T.OCR_SHEET: 'Hồ sơ OCR'}
AN_MAC_DINH = ('Loại đất', 'Sheet nguồn', 'Chủ sử dụng xác minh', 'Tình trạng cấp GCN', T.PHIEN_GCN, T.PHIEN_DKDD)
LOC_NOP = ['(tất cả)', 'Đã nộp', 'Chưa nộp']     # hai ô lọc của trang Sổ theo dõi (06/11/2026, thay Xác minh chủ / Tình trạng cấp GCN)


def da_nop_gcn(rec):
    """Thửa đã nộp hồ sơ GCN/GT: có mã ở "Hồ sơ GCN/GT" hoặc "Đã thu GCN" = Đã thu GCN (Bước 5 ghi cả hai; người nhập tay có thể chỉ
    đánh một ô)."""
    return bool(_s(rec.get(T.HO_SO_GCN))) or _s(rec.get(T.DA_THU)) == T.DA_THU


def da_nop_don(rec):
    """Thửa đã nộp đơn ĐKĐĐ (chưa có GCN): có mã ở "Đơn ĐKĐĐ" hoặc "Đã thu CCCD" = Đã thu CCCD (Bước 5 ghi cả hai cho dòng đơn)."""
    return bool(_s(rec.get(T.DON_DKDD))) or _s(rec.get(T.DA_THU_CCCD)) == T.DA_THU_CCCD


def khop_loc_nop(rec, loc_gcn, loc_don, hoac=False):
    """Dòng khớp hai ô lọc LOC_NOP của trang Sổ theo dõi (Hồ sơ GCN/GT, Đơn ĐKĐĐ). hoac (ô tích Một trong hai, 21/11/2026): khớp MỘT
    trong hai ô thay vì cả hai — chỉ khi cả hai ô đều đang lọc (một ô "(tất cả)" thì như thường): Đã nộp + Đã nộp = đã thu ít nhất một
    loại hồ sơ."""
    def khop(loc, da):
        return loc == LOC_NOP[0] or (loc == 'Đã nộp') == da
    a, b = khop(loc_gcn, da_nop_gcn(rec)), khop(loc_don, da_nop_don(rec))
    if hoac and LOC_NOP[0] not in (loc_gcn, loc_don):
        return a or b
    return a and b


# Cột Mở hồ sơ (máy) / Xem hồ sơ (máy chủ trung tâm) của trang Sổ theo dõi đọc các cột này — một quy tắc cho cả hai nơi (17/11/2026)
COT_MO_HO_SO = (T.HO_SO_GCN, T.PHIEN_GCN, T.DON_DKDD, T.PHIEN_DKDD)


def ma_mo_ho_so(r):
    """(mã, phiên) để mở bộ hồ sơ của dòng: Hồ sơ GCN/GT + Phiên GCN/GT, không có thì Đơn ĐKĐĐ + Phiên ĐKĐĐ; không mã → None (D.198).
    Tính trên giá trị ĐÃ LƯU (B29)."""
    for cot_ma, cot_phien in ((T.HO_SO_GCN, T.PHIEN_GCN), (T.DON_DKDD, T.PHIEN_DKDD)):
        ma, phien = str(r.get(cot_ma) or '').strip(), str(r.get(cot_phien) or '').strip()
        if ma:
            return ma, phien
    return None


# ---- sắp theo cột của trang Sổ theo dõi: dùng chung cho máy chủ giao diện trên máy và máy chủ trung tâm (16/11/2026)
_SO = re.compile(r'^-?\d+(?:[.,]\d+)?$')
_CHU_SO = re.compile(r'(\d+)')


@loi_rust.chon('khoa_sap')
def khoa_sap(v):
    """Khóa sắp một ô (13/11/2026, bảng dùng chung — sắp xếp như BangDuLieu): ô trống → None (luôn xuống cuối, kể cả khi giảm dần);
    số (kể cả "1,5") → (0, số); chữ → (1, chữ không dấu, chữ thường, các đoạn số so theo giá trị: "Tờ 2" trước "Tờ 10")."""
    s = str(v).strip() if v is not None else ''
    if not s:
        return None
    if _SO.match(s):
        return (0, float(s.replace(',', '.')), ())
    return (1, 0.0, tuple((0, int(x), '') if x.isdigit() else (1, 0, x) for x in _CHU_SO.split(paths.config.khong_dau(s)) if x))


def sap_xep(view, cot, giam):
    """Sắp các dòng đã lọc theo cột (ổn định: cùng giá trị giữ thứ tự trong sổ); ô trống luôn cuối."""
    co = [(khoa_sap(r.get(cot)), i, r) for i, r in enumerate(view)]
    day = sorted((x for x in co if x[0] is not None), key=lambda x: (x[0], x[1]))
    if giam:
        day = sorted(day, key=lambda x: x[0], reverse=True)
    return [r for _, _, r in day] + [r for k, _, r in co if k is None]


def cot_thieu(tieu_de):
    """Cột của cấu trúc sổ hiện hành (trừ Kiểm tra) không có trong dòng tiêu đề — sổ cấu trúc cũ chưa chạy Bước 2 để chuyển."""
    co = {_s(h) for h in tieu_de}
    return [c for c in T.ALL_COLUMNS if c != T.CHECK_COLUMN and c not in co]


# Các cột check_rules đọc — máy chủ trung tâm chỉ lấy đúng các ô này của cả sổ khi lọc "Chỉ dòng có cảnh báo" / sắp theo cột Kiểm tra
COT_KIEM_TRA = ('Tình trạng cấp GCN', 'Đã thu GCN', 'Tình trạng giấy', 'Lý do chưa thu', 'Xác minh chủ', 'Chủ sử dụng xác minh')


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
