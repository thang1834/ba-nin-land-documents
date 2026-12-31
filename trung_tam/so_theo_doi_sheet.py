"""Google Sheet CỐ ĐỊNH "Sổ theo dõi theo thôn" của mỗi địa bàn để chia sẻ cho người ngoài nhóm xem (20/11/2026 — người dùng: "tạo link
ggsheets để tôi có thể share cho người khác xem"; chốt: tab Tổng hợp + mỗi thôn một tab thửa còn thiếu, chia sẻ theo Gmail chỉ xem).

Nội dung (chỉ sheet THEO DÕI — thửa của danh sách phân loại; HỒ SƠ OCR là thửa đã có hồ sơ nên không có gì "còn thiếu"):
- tab "Tổng hợp": số thửa / đã thu hồ sơ GCN/GT / đã nộp đơn ĐKĐĐ / còn thiếu / tỷ lệ xong của từng thôn, dòng Cả xã (mỗi thửa một lần),
  rồi bảng như vậy của từng thôn cũ (khi địa bàn có khai thôn cũ);
- mỗi thôn một tab (thêm tab "Chưa gán thôn" khi có): thửa CÒN THIẾU (chưa GCN, chưa đơn) của thôn đó, xếp theo tờ, thửa — kèm thôn cũ,
  tờ chung với thôn nào, chủ, địa chỉ, lý do chưa thu, ghi chú. Không đưa cột mã / phiên hồ sơ.
Chia thôn, "còn thiếu": trung_tam/theo_doi_thon.py (quy tắc Tách theo thôn của Bước 1).

Sheet nằm trên Drive tài khoản kho, cùng thư mục với Sheet Báo cáo ngày (trung_tam/bao_cao_drive.dong_bo_chung), nhận ra bằng thuộc
tính banin_so_theo_doi = id địa bàn. Bản trên Drive mang `dau` — dấu của dữ liệu làm ra nó (số dòng, id lớn nhất, giờ sửa gần nhất,
tổng phiên bản dòng của sheet THEO DÕI + thôn / tờ / thôn cũ đã khai + PHIEN_BAN của cách dựng): dấu không đổi thì không dựng lại.

Khi nào cập nhật: bấm Mở trên Google Sheets (đồng bộ ngay trong lời gọi), và luồng nền bat_dau() mỗi CHU_KY giây đưa bản mới lên cho
những địa bàn ĐÃ có Sheet (chưa ai bấm Mở thì không tạo) — người xem link thấy sổ chậm nhiều nhất vài phút. Lượt nền đó (luot) chạy
được ngoài API: timer banin-so-theo-doi-sheet (trung_tam/lich_nen.py, KT-5) — timer đã bật thì luồng trong API thôi."""

import hashlib
import io
import json
import logging
import re
import threading
import time
from datetime import datetime

from sqlalchemy import func, select

from trung_tam import bao_cao_drive as DAILY_REPORT_DRIVE
from trung_tam import cap_dia_ban as LOCALITY_LEVEL
from trung_tam import mo_hinh as MODELS
from trung_tam import so_sach as BOOKS
from trung_tam import theo_doi as TRACKING
from trung_tam import theo_doi_thon as VILLAGE_TRACKING

LOG = logging.getLogger(__name__)
LOCALITY_LOCK = 'banin_so_theo_doi'
VERSION = 2                   # 2: cột thôn của tab Tổng hợp theo cấp xã (28/11/2026). Đổi cách dựng (cột, tab) thì tăng: mọi Sheet được dựng lại ở lượt sau
SIGNATURE = 300                    # giây giữa hai lượt đồng bộ nền
SUMMARY_TAB = 'Tổng hợp'
SUMMARY_COLUMN = ['Số thửa', 'Đã thu hồ sơ GCN/GT', 'Đã nộp đơn ĐKĐĐ', 'Còn thiếu', 'Tỷ lệ xong']
PARCEL_COLUMN = ['Mã tờ-thửa', 'Số tờ bản đồ', 'Số thứ tự thửa đất', 'Số tờ bản đồ (3 cấp)', 'Số thứ tự thửa đất (3 cấp)', 'Xã 3 cấp',
            'Thôn cũ', 'Tờ chung với', 'Loại đất', 'Diện tích', 'Thông tin chủ', 'Địa chỉ thửa đất chi tiết', 'Lý do chưa thu', 'Ghi chú']
LEDGER_COLUMN = {'Số tờ bản đồ', 'Số thứ tự thửa đất', 'Số tờ bản đồ (3 cấp)', 'Số thứ tự thửa đất (3 cấp)', 'Diện tích'}
EMPTY = {'Mã tờ-thửa': 12, 'Xã 3 cấp': 16, 'Thôn cũ': 18, 'Tờ chung với': 18, 'Loại đất': 16, 'Thông tin chủ': 40,
        'Địa chỉ thửa đất chi tiết': 40, 'Lý do chưa thu': 24, 'Ghi chú': 30}


def tab_name(commune_name, commune_level=''):
    """Tên Sheet lúc tạo mới; phường: "Sổ theo dõi theo TDP — …" (config.village_owner, 28/11/2026). Sheet đã có giữ tên."""
    return f'Sổ theo dõi theo {LOCALITY_LEVEL._config().village_owner(commune_level)} — {commune_name}'


def stamp_of(session, locality):
    """Dấu của dữ liệu làm ra Sheet của địa bàn `db` (đổi khi sổ / thôn đổi)."""
    _, T = TRACKING.error()
    stats = session.execute(select(func.count(), func.max(MODELS.ParcelTracking.id), func.max(MODELS.ParcelTracking.sua_luc),
                              func.coalesce(func.sum(MODELS.ParcelTracking.phien_ban), 0))
                       .where(MODELS.ParcelTracking.dia_ban_id == locality.id, MODELS.ParcelTracking.tab == T.TRACKER_SHEET)).one()
    villages = session.execute(select(MODELS.Hamlet.ten, MODELS.Hamlet.thu_tu, MODELS.Hamlet.to_ban_do, MODELS.Hamlet.thon_cu).where(MODELS.Hamlet.dia_ban_id == locality.id)
                         .order_by(MODELS.Hamlet.thu_tu, MODELS.Hamlet.id)).all()
    # cấp xã ('Xã' / 'Phường' / 'Đặc khu' / '') luôn vào dấu: chữ của Sheet theo cấp (cột "Thôn" / "TDP" / "Thôn / TDP"…) — khai / đổi
    # cấp thì Sheet dựng lại (28/11/2026; cùng lần VERSION 2 nên xã đã có cấp không dựng lại thêm lần nào)
    payload = [VERSION, locality.ten_xa, [str(value) for value in stats], [list(title) for title in villages], LOCALITY_LEVEL.commune_level(locality)]
    return hashlib.sha256(json.dumps(payload, ensure_ascii=False, default=str).encode('utf-8')).hexdigest()


def has_ledger(session, locality_id):
    _, T = TRACKING.error()
    return session.execute(select(MODELS.ParcelTracking.id).where(MODELS.ParcelTracking.dia_ban_id == locality_id, MODELS.ParcelTracking.tab == T.TRACKER_SHEET)
                         .limit(1)).first() is not None


# ------------------------------------------------------------------------------------------------------------ dựng xlsx
def _number_cell(value):
    """Ô số (tờ, thửa, diện tích) ghi thành số để Sheets sắp / lọc đúng; '047', chữ → giữ chữ."""
    _, T = TRACKING.error()
    text = str(value or '').strip()
    if not T.REGISTER_RE.match(text):
        return text or None
    return float(text) if '.' in text else int(text)


def _sort_key(row):
    def number_key(value):
        text = str(value or '').strip()
        return (0, int(text), '') if text.isdigit() else (1, 0, text)
    return number_key(row.get('Số tờ bản đồ')), number_key(row.get('Số thứ tự thửa đất')), row.get('Mã tờ-thửa') or ''


def _tab_name(title, used):
    """Tên tab hợp lệ của Excel / Sheets (≤ 31 ký tự, không []:*?/\\), không trùng tab đã có."""
    base = re.sub(r'[\[\]:*?/\\]', '_', title).strip()[:31] or 'Thôn'
    name, index = base, 2
    while name.casefold() in used:
        suffix = f' ({index})'
        name, index = base[:31 - len(suffix)] + suffix, index + 1
    used.add(name.casefold())
    return name


def build_xlsx(session, locality, now=None):
    """Sheet của địa bàn dưới dạng xlsx (bytes) — Drive đổi thành Google Sheet khi tải lên."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter
    _, T = TRACKING.error()
    import excel_io as EXCEL_IO                             # scripts/ (TD.loi đặt đường dẫn): chữ '=…' của sổ / tên thôn ghi là ô chữ, không thành công thức
    now = now or datetime.now(BOOKS.VN_TIME)
    village_split = VILLAGE_TRACKING.HamletAssignment(session, locality.id)
    config = LOCALITY_LEVEL._config()
    village_word, whole_word = config.village_owner(village_split.commune_level), config.whole_commune_owner(village_split.commune_level)      # phường: TDP, cả phường
    # chỉ đọc đúng các ô cần (sổ một xã ~30.000 dòng): tờ + hai cờ của mọi dòng; đủ cột của tab thôn chỉ cho dòng còn thiếu
    values, conditions = MODELS.ParcelTracking.gia_tri, (MODELS.ParcelTracking.dia_ban_id == locality.id, MODELS.ParcelTracking.tab == T.TRACKER_SHEET)
    rows = [(map_no, map3_no, bool(has_gcn), bool(has_form)) for map_no, map3_no, has_gcn, has_form in session.execute(
        select(values[VILLAGE_TRACKING.COLUMN_SHEET].astext, values[VILLAGE_TRACKING.COLUMN_TO3].astext, MODELS.ParcelTracking.da_nop_gcn, MODELS.ParcelTracking.da_nop_don).where(*conditions))]
    read_columns = list(dict.fromkeys([*PARCEL_COLUMN, VILLAGE_TRACKING.COLUMN_TO3]))
    missing_rows = [dict(zip(read_columns, row)) for row in session.execute(
        select(*[values[cell].astext for cell in read_columns]).where(*conditions, MODELS.ParcelTracking.da_nop_gcn.is_(False), MODELS.ParcelTracking.da_nop_don.is_(False))
        .order_by(MODELS.ParcelTracking.thu_tu, MODELS.ParcelTracking.id))]
    bold, fill = Font(bold=True), PatternFill('solid', fgColor='EEEEEE')

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = SUMMARY_TAB
    sheet.append([f'SỔ THEO DÕI THEO {village_word.upper()} — {locality.ten_xa.upper()}'])
    sheet['A1'].font = Font(bold=True, size=13)
    sheet.append([f'Cập nhật lúc {now:%H:%M %d/%m/%Y}. Còn thiếu = chưa thu hồ sơ GCN/GT và chưa nộp đơn ĐKĐĐ. Thửa ở tờ chung của '
               f'nhiều {village_word} được tính cho mọi {village_word} có tờ đó.'])

    def table(heading, groups, whole_commune=None):
        sheet.append([])
        sheet.append([heading, *SUMMARY_COLUMN])
        for cell in sheet[sheet.max_row]:
            cell.font, cell.fill = bold, fill
        for group in groups + ([whole_commune] if whole_commune else []):
            sheet.append(EXCEL_IO.text_row(sheet, [group['ten'], group['tong'], group['gcn'], group['don'], group['thieu'],
                                             (group['tong'] - group['thieu']) / group['tong'] if group['tong'] else None]))
            sheet.cell(sheet.max_row, 6).number_format = '0.0%'
        if whole_commune:
            for cell in sheet[sheet.max_row]:
                cell.font = bold

    total = len(rows)
    gcn_count, form_count = sum(row[2] for row in rows), sum(row[3] for row in rows)
    whole_commune = {'ten': f'{whole_word[:1].upper()}{whole_word[1:]} (mỗi thửa một lần)', 'tong': total, 'gcn': gcn_count, 'don': form_count, 'thieu': sum(not row[2] and not row[3] for row in rows)}
    by_village = village_split.count_hamlets(rows, 'thon') if village_split.has_hamlet() else []
    table({'Xã': 'Thôn', 'Phường': 'TDP'}.get(village_split.commune_level, 'Thôn / TDP'), by_village, whole_commune)
    if village_split.has_hamlet('thon_cu'):
        table('Thôn cũ', village_split.count_hamlets(rows, 'thon_cu'))
    sheet.column_dimensions['A'].width = 30
    for index in range(2, 2 + len(SUMMARY_COLUMN)):
        sheet.column_dimensions[get_column_letter(index)].width = 18

    # mỗi thôn một tab: thửa còn thiếu của thôn đó
    by_tab = {group['ten']: [] for group in by_village}
    for row in missing_rows:                                # chỉ dòng còn thiếu (chưa nộp GCN, chưa nộp đơn)
        groups = village_split.group_of(row.get(VILLAGE_TRACKING.COLUMN_SHEET), row.get(VILLAGE_TRACKING.COLUMN_TO3), 'thon') if village_split.has_hamlet() else {village_split.unassigned('thon'): []}
        for title, old_villages in groups.items():
            by_tab.setdefault(title, []).append({**row, 'Thôn cũ': ', '.join(old_villages), 'Tờ chung với': ', '.join(value for value in groups if value != title)})
    used = {SUMMARY_TAB.casefold()}
    for title, tab_rows in by_tab.items():
        if not tab_rows and title == village_split.unassigned('thon'):
            continue
        tab_sheet = workbook.create_sheet(_tab_name(title, used))
        tab_sheet.append(['STT', *PARCEL_COLUMN])
        for cell in tab_sheet[1]:
            cell.font, cell.fill = bold, fill
            cell.alignment = Alignment(wrap_text=True, vertical='center')
        for index, row in enumerate(sorted(tab_rows, key=_sort_key), 1):
            tab_sheet.append(EXCEL_IO.text_row(tab_sheet, [index, *[_number_cell(row.get(cell)) if cell in LEDGER_COLUMN else (str(row.get(cell) or '') or None) for cell in PARCEL_COLUMN]]))
        tab_sheet.freeze_panes = 'C2'
        tab_sheet.auto_filter.ref = f'A1:{get_column_letter(1 + len(PARCEL_COLUMN))}{max(1, tab_sheet.max_row)}'
        tab_sheet.column_dimensions['A'].width = 6
        for index, cell in enumerate(PARCEL_COLUMN, 2):
            tab_sheet.column_dimensions[get_column_letter(index)].width = EMPTY.get(cell, 11)
    output = io.BytesIO()
    workbook.save(output)
    return output.getvalue()


# ------------------------------------------------------------------------------------------------------------ đồng bộ
def sync(drive, session, locality):
    """Sheet của địa bàn mang đúng dữ liệu hiện có (dựng + tải lên khi dấu đổi; chưa có thì tạo) → id Sheet."""
    return DAILY_REPORT_DRIVE.sync_shared(session.get_bind().engine, drive, LOCALITY_LOCK, locality.id, locality.ten_xa, tab_name(locality.ten_xa, LOCALITY_LEVEL.commune_level(locality)),
                             lambda: (stamp_of(session, locality), lambda: build_xlsx(session, locality)))


def sync_if_any(app, drive, locality_id):
    """Lượt nền cho một địa bàn: chỉ khi địa bàn ĐÃ có Sheet (đã có người bấm Mở) → id Sheet, không thì None."""
    if not DAILY_REPORT_DRIVE.has_sheet(app.state.engine, drive, LOCALITY_LOCK, locality_id):
        return None
    with app.state.session_factory() as session:
        locality = session.get(MODELS.Locality, locality_id)
        return sync(drive, session, locality) if locality is not None and has_ledger(session, locality_id) else None


def run_one_pass(app):
    """Đồng bộ mọi địa bàn có sổ và đã có Sheet. Lỗi của một địa bàn không chặn địa bàn sau. → {id địa bàn: id Sheet | None}."""
    if getattr(app.state, 'drive_store', None) is None:
        return {}
    drive = app.state.drive_store()
    with app.state.session_factory() as session:
        locality_ids = session.execute(select(MODELS.ParcelTracking.dia_ban_id).distinct().order_by(MODELS.ParcelTracking.dia_ban_id)).scalars().all()
    output = {}
    for locality_id in locality_ids:
        try:
            output[locality_id] = sync_if_any(app, drive, locality_id)
        except Exception:                       # Drive chậm / token hết hiệu lực: lượt sau thử lại
            LOG.warning('Không đưa được Sổ theo dõi theo thôn của địa bàn %s lên Google Sheet', locality_id, exc_info=True)
            output[locality_id] = None
    return output


def run_rust():
    """BANIN_LENH_RUST có drive-sheet: lượt này do `banin-may-chu kho-drive sheet so-theo-doi` làm (cùng Sheet, cùng dấu, cùng sheet_nho —
    rust/README.md mục Đồng bộ Sheet) → mã thoát; None (tắt, nhường) → bản Python làm lượt này."""
    from trung_tam import kho_drive as DRIVE_STORE
    return DRIVE_STORE.run_rust(['sheet', 'so-theo-doi'], command='drive-sheet')


def run_pass(app):
    """Một lượt nền: bản Rust (chay_rust) làm được thì thôi, không thì chay_mot_luot — luồng nền _vong và timer (`python -m
    trung_tam.lich_nen so-theo-doi-sheet`, KT-5) cùng gọi."""
    if run_rust() != 0:
        run_one_pass(app)


def _loop(app):
    from trung_tam import lich_nen as BACKGROUND_SCHEDULE
    while True:
        time.sleep(SIGNATURE)
        try:
            if app.state.background_lock.is_alone() and not BACKGROUND_SCHEDULE.timer_enabled('so-theo-doi-sheet'):     # timer đã bật: lượt do nó chạy
                run_pass(app)
        except Exception:                       # CSDL mất kết nối…: lượt sau thử lại, luồng không chết
            LOG.exception('Sổ theo dõi theo thôn: lượt đồng bộ Google Sheet hỏng')


def start(app):
    """Bật luồng nền đồng bộ (daemon: tắt theo tiến trình); nhiều tiến trình cùng bật thì chỉ một làm (app.state.background_lock)."""
    threading.Thread(target=_loop, args=(app,), name='so_theo_doi_sheet', daemon=True).start()
