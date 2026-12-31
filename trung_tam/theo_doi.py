"""Sổ theo dõi trong CSDL (bảng theo_doi_thua) — thay THEO_DOI_GCN.xlsx: mỗi thửa một dòng, khóa lạc quan theo dòng, lọc / tìm /
phân trang ngay trong CSDL (sổ một xã ~30.000 dòng).

Quy tắc không viết lại: cột nguồn / cột vàng / danh sách chọn / giá trị mặc định là của scripts/2_gcn_tracker.py; đọc file, kiểm thay
đổi (chỉ cột vàng, giá trị trong danh sách), quy tắc cột Kiểm tra, khóa tìm, "đã nộp" là của ui/core/tracker_io.py — `loi()` nạp cả hai.
Dòng đưa ra ngoài ở đúng dạng dict của tracker_io.load ({tên cột: chữ}).

Cột Xem hồ sơ của trang (17/11/2026 — thay cột Mở hồ sơ của trang trên máy): tim_ho_so() tìm bản ghi ho_so của một dòng theo đúng quy tắc
của trang trên máy (tracker_io.open_record_target), gan_mo() gắn kết quả vào từng dòng của một trang sổ, file_dossier() liệt kê file PDF của hồ sơ.

Cho Bước 5 trên máy chủ (trung_tam/bo_chay.py): dung_file() dựng lại file sổ xlsx trong vùng tạm bằng chính write_tracker của Bước 2;
Bước 5 đánh dấu "Đã thu GCN / CCCD", mã + phiên hồ sơ, tên file, ghi chú, thêm thửa vào HỒ SƠ OCR lên file đó; ap_tu_file() so file
sau khi chạy với bản lúc dựng và đưa đúng những ô Bước 5 đã đổi vào CSDL — ô mà người khác vừa sửa trong lúc Bước 5 chạy thì giữ của họ.
Ghi sổ nền (trung_tam/so_nen.py, 22/11/2026) không qua file: doc_so() đọc sổ thành dòng cho quy tắc đánh dấu của Bước 2
(2_gcn_tracker.RowRegister + danh_dau), ap_so() đưa ô đã đổi vào CSDL bằng cùng phần ghi với ap_tu_file."""

from sqlalchemy import bindparam, delete, func, insert, or_, select, text, update

from trung_tam import dong_bo, lich_su, nhat_ky
from trung_tam import mo_hinh as MODELS
from trung_tam import ra_soat as REVIEW


def error():
    """→ (core.tracker_io, module 2_gcn_tracker) của mã dùng chung với giao diện trên máy."""
    REVIEW.error()
    from core import tracker_io
    return tracker_io, tracker_io.T


def value_column():
    """Cột của sổ được lưu trong `gia_tri`: mọi cột trừ STT và Kiểm tra."""
    _, T = error()
    return [c for c in T.ALL_COLUMNS if c not in ('STT', T.CHECK_COLUMN)]


def _row_values(row):
    """Dòng dạng tracker_io.load → các cột của bản ghi (gia_tri + cột tính sẵn)."""
    tracker, _ = error()
    value = {c: v for c in value_column() if (v := tracker._text(row.get(c))) != ''}
    return {'gia_tri': value, 'khoa_tim': tracker.search_key(value), 'da_nop_gcn': tracker.certificate_submitted(value), 'da_nop_don': tracker.form_submitted(value)}


def row_from_record(bg):
    """Bản ghi → dòng dạng tracker_io.load (đủ ALL_COLUMNS: STT theo thứ tự trong tab, Kiểm tra tính lại)."""
    tracker, T = error()
    row = {c: bg.gia_tri.get(c, '') for c in value_column()}
    row['STT'] = str(bg.thu_tu + 1)
    row[T.CHECK_COLUMN] = tracker.check_rules(row)
    return row


def to_row(bg):
    return {**row_from_record(bg), 'id': bg.id, 'tab': bg.tab, 'phien_ban': bg.phien_ban}


# ------------------------------------------------------------------------------------------------------------ nhập
def import_ledger(session, locality, by_tab, overwrite=False):
    """Đưa sổ đọc từ file ({tab: [dòng dạng tracker_io.load]}) vào CSDL → {tab: số dòng}. Sổ trong CSDL đã có dòng: ghi_de=False →
    SystemExit; ghi_de=True → sổ thành đúng file: thửa cùng (tab, Mã tờ-thửa) sửa khi khác (giữ id, tăng phien_ban), thửa mới thêm, thửa
    không còn xóa — lịch sử từng ô chỉ có phần thật sự đổi (sổ trống: không ghi hàng chục nghìn dòng "thêm" vào lịch sử). Dòng thiếu Mã tờ-thửa (gõ tay
    dưới bảng) hoặc trùng mã trong cùng tab → SystemExit kèm cách sửa."""
    tracker, _ = error()
    has = session.execute(select(func.count()).select_from(MODELS.ParcelTracking).where(MODELS.ParcelTracking.dia_ban_id == locality.id)).scalar_one()
    if has and not overwrite:
        raise SystemExit(f'Sổ theo dõi của {locality.ma} trong CSDL đã có {has} dòng — không nhập đè. Muốn bỏ sổ trên máy chủ (kể cả phần '
                         'mọi người đã sửa ở đó) và nhập lại từ file: thêm --ghi-de.')
    result, version_write = {}, []
    for tab, items in by_tab.items():
        already_meet = set()
        for i, row in enumerate(items):
            key = tracker._text(row.get(tracker.KEY))
            if not key or key in already_meet:
                raise SystemExit(f'Sổ theo dõi, sheet "{tab}", dòng {i + 2}: ' + ('Mã tờ-thửa trùng với dòng phía trên' if key else 'trống Mã tờ-thửa')
                                 + ' — sửa trong Excel rồi nhập lại.')
            already_meet.add(key)
            version_write.append({'dia_ban_id': locality.id, 'tab': tab, 'ma_to_thua': key, 'thu_tu': i, **_row_values(row)})
        result[tab] = len(items)
    edit, deletions = [], []
    if has:
        version_write, edit, deletions = _compare_with_db(session, locality.id, version_write)
        for first in range(0, len(deletions), KEY_BATCH):
            session.execute(delete(MODELS.ParcelTracking).where(MODELS.ParcelTracking.id.in_(deletions[first:first + KEY_BATCH])).execution_options(synchronize_session=False))
        if edit:
            b = MODELS.ParcelTracking.__table__
            session.execute(update(b).where(b.c.id == bindparam('b_id')).values(
                {c: bindparam(f'b_{c}') for c in COLUMN_WRITE} | {'phien_ban': b.c.phien_ban + 1, 'sua_luc': func.now()}),
                [{'b_id': id_, **{f'b_{c}': d[c] for c in COLUMN_WRITE}} for id_, d in edit])
        session.expire_all()                                       # ghi thẳng bảng: bản ghi ORM đang giữ (nếu có) phải đọc lại
    else:
        lich_su.set(session, remove_add=True)
    for first in range(0, len(version_write), 2000):
        session.execute(insert(MODELS.ParcelTracking), version_write[first:first + 2000])
    if not has:
        lich_su.set(session, remove_add=False)
    summary = {'so_dong': result, 'ghi_de': bool(has)}
    nhat_ky.write(session, None, 'nhap', 'theo_doi', locality.id, before={'so_dong': has} if has else None, locality_id=locality.id,
                after={**summary, 'them': len(version_write), 'sua': len(edit), 'xoa': len(deletions)})
    dong_bo.emit(session, 'nhap', 'theo_doi', locality.id, locality.id, summary)
    return result


COLUMN_WRITE = ('thu_tu', 'gia_tri', 'khoa_tim', 'da_nop_gcn', 'da_nop_don')


def _compare_with_db(session, locality_id, version_write):
    """So các dòng sắp ghi với sổ trong CSDL (khóa cả sổ) → (dòng phải thêm, [(id, dòng)] phải sửa, [id] phải xóa)."""
    session.flush()
    T = MODELS.ParcelTracking
    has = {(d.tab, d.ma_to_thua): d for d in session.execute(select(T.id, T.tab, T.ma_to_thua, *(getattr(T, c) for c in COLUMN_WRITE))
                                                         .where(T.dia_ban_id == locality_id).order_by(T.id).with_for_update())}
    add, edit = [], []
    for d in version_write:
        old = has.pop((d['tab'], d['ma_to_thua']), None)
        if old is None:
            add.append(d)
        elif any(getattr(old, c) != d[c] for c in COLUMN_WRITE):
            edit.append((old.id, d))
    return add, edit, [d.id for d in has.values()]


# ------------------------------------------------------------------------------------------------------------ đọc / sửa
def tabs(session, locality_id):
    """[{ten, nhan, tong}] theo thứ tự sheet của sổ (THEO DÕI, HỒ SƠ OCR) — chỉ tab có dòng; `nhan` là tên hiện trên trang."""
    tracker, T = error()
    count = dict(session.execute(select(MODELS.ParcelTracking.tab, func.count()).where(MODELS.ParcelTracking.dia_ban_id == locality_id).group_by(MODELS.ParcelTracking.tab)).all())
    return [{'ten': t, 'nhan': tracker.SHEET_LABELS.get(t, t), 'tong': count[t]} for t in T.SHEETS_PARCEL if t in count]


def read(session, locality_id, tab, find='', filter_gcn=None, filter_form=None, remove_through=0, limit=100, sort='', giam=False, warning=False, filter=None,
        hoac=False):
    """Dòng của một tab, lọc trong CSDL → (tổng số dòng khớp, [bản ghi của trang]). tim: chữ người dùng gõ (có dấu hay không đều khớp —
    config.unaccented như ô Tìm trên máy); loc_gcn / loc_don: True = đã nộp, False = chưa nộp, None = tất cả; hoac: khớp một trong hai (chỉ khi cả hai cùng lọc —
    tracker_io.matches_submission_filters). Thứ tự: như trong sổ, hoặc
    theo cột `sap` (tăng / `giam`) trên cả các dòng đã lọc; canh_bao: chỉ dòng mà cột Kiểm tra có cảnh báo. loc: (các cột cần đọc,
    hàm {cột: chữ} → giữ dòng không) — lọc thêm trong bộ nhớ (thôn của thửa — trung_tam/theo_doi_thon.PhanThon.loc, 20/11/2026)."""
    tracker, _ = error()
    dk = [MODELS.ParcelTracking.dia_ban_id == locality_id, MODELS.ParcelTracking.tab == tab]
    key = tracker.paths.config.unaccented(find or '').strip()
    if key:
        dk.append(MODELS.ParcelTracking.khoa_tim.contains(key, autoescape=True))
    dk_submit = [column.is_(gt) for column, gt in ((MODELS.ParcelTracking.da_nop_gcn, filter_gcn), (MODELS.ParcelTracking.da_nop_don, filter_form)) if gt is not None]
    if hoac and len(dk_submit) == 2:
        dk.append(or_(*dk_submit))
    else:
        dk.extend(dk_submit)
    if sort or warning or filter:
        return _read_sorted(session, dk, sort, giam, warning, remove_through, limit, filter)
    total = session.execute(select(func.count()).select_from(MODELS.ParcelTracking).where(*dk)).scalar_one()
    items = session.execute(select(MODELS.ParcelTracking).where(*dk).order_by(MODELS.ParcelTracking.thu_tu, MODELS.ParcelTracking.id).offset(remove_through).limit(limit)).scalars().all()
    return total, items


def _read_sorted(session, dk, sort, giam, warning, remove_through, limit, filter=None):
    """Phần sắp theo cột / chỉ dòng có cảnh báo / lọc `loc` của doc(). Quy tắc sắp (số trước chữ, chữ bỏ dấu, "Tờ 2" trước "Tờ 10", ô
    trống luôn cuối — tracker_io.sort_records) và cột Kiểm tra (tracker_io.check_rules) là mã dùng chung với trang trên máy, không viết lại
    bằng SQL: lấy (id, đúng các ô cần) của MỌI dòng khớp bộ lọc, sắp / lọc trong bộ nhớ, rồi mới đọc đủ cột cho các dòng của trang."""
    tracker, T = error()
    need_check = warning or sort == T.CHECK_COLUMN
    get = list(tracker.CHECK_COLUMNS) if need_check else []
    if sort and sort not in ('STT', T.CHECK_COLUMN, *get):
        get.append(sort)
    for c in filter[0] if filter else ():
        if c not in get:
            get.append(c)
    row = session.execute(select(MODELS.ParcelTracking.id, MODELS.ParcelTracking.thu_tu, *[MODELS.ParcelTracking.gia_tri[c].astext for c in get])
                         .where(*dk).order_by(MODELS.ParcelTracking.thu_tu, MODELS.ParcelTracking.id)).all()
    items = [{'id': h[0], 'STT': h[1] + 1, **{c: h[2 + i] or '' for i, c in enumerate(get)}} for h in row]
    if need_check:
        for d in items:
            d[T.CHECK_COLUMN] = tracker.check_rules(d)
    if warning:
        items = [d for d in items if d[T.CHECK_COLUMN]]
    if filter:
        items = [d for d in items if filter[1](d)]
    if sort:
        items = tracker.sort_records(items, sort, giam)
    all_id = [d['id'] for d in items[remove_through:remove_through + limit]]
    by_id = {b.id: b for b in session.execute(select(MODELS.ParcelTracking).where(MODELS.ParcelTracking.id.in_(all_id))).scalars()} if all_id else {}
    return len(items), [by_id[i] for i in all_id if i in by_id]


def check_change(bg, change):
    """Thay đổi người dùng gửi ({cột: chữ}) → {cột: chữ đã chuẩn} chỉ gồm ô thật sự khác. Cột không phải cột vàng / giá trị ngoài danh
    sách chọn → ValueError (câu của tracker_io.validate)."""
    tracker, _ = error()
    clean = {c: tracker._text(v) for c, v in change.items()}
    error_value = tracker.validate({bg.ma_to_thua: clean})
    if error_value:
        raise ValueError('; '.join(error_value))
    return {c: v for c, v in clean.items() if v != bg.gia_tri.get(c, '')}


def value_after(bg, change):
    """gia_tri của bản ghi sau khi áp thay đổi + các cột tính sẵn (để cap_nhat ghi một lần)."""
    return _row_values({**bg.gia_tri, **change})


# ------------------------------------------------------------------------------------------------------------ hồ sơ của dòng (cột Xem hồ sơ)
def locality_dossier(session, locality_id):
    """Hồ sơ đã lên máy chủ của địa bàn → {khóa mã (config.dossier_code_key: tên thư mục hồ sơ, không kể hoa / thường): [(mã phiên, id hồ
    sơ)] xếp theo tên phiên}. Chỉ đọc ba cột ngắn của mọi hồ sơ — không đọc `ket_qua`."""
    tracker, _ = error()
    key = tracker.paths.config.dossier_code_key
    out = {}
    for dossier_id, ma, session_code in session.execute(select(MODELS.Dossier.id, MODELS.Dossier.ma, MODELS.OcrSession.ma).join(MODELS.OcrSession, MODELS.OcrSession.id == MODELS.Dossier.phien_ocr_id)
                                             .where(MODELS.OcrSession.dia_ban_id == locality_id)):
        out.setdefault(key(ma), []).append((session_code, dossier_id))
    for items in out.values():
        items.sort(key=lambda x: (x[0].casefold(), x[0]))
    return out


def dossier_by_c(session, locality_id, by_code, all_row):
    """Đơn ĐKĐĐ nhiều thửa (21/11/2026): Bước 5 ghi vào cột Đơn ĐKĐĐ của MỖI thửa ô C của dòng rà soát của thửa đó
    (CHUACOGIAY_<xã>_<tờ>_<thửa> của chính thửa), còn hồ sơ đơn mang mã của thửa đầu — thửa phụ không tìm được hồ sơ theo mã. Với các
    dòng mà không hồ sơ nào mang đúng mã trong sổ: tìm dòng rà soát (phiên của địa bàn) có ô C = mã ấy → {khóa mã trong sổ: [(mã phiên,
    mã hồ sơ)]} xếp theo tên phiên. Không dòng nào thiếu thì không hỏi CSDL."""
    tracker, _ = error()
    key = tracker.paths.config.dossier_code_key
    missing = set()
    for d in all_row:
        m = tracker.open_record_target(d)
        if m and key(tracker._text(m[0])) not in by_code:
            missing.add(tracker._text(m[0]))
    if not missing:
        return {}
    c = MODELS.ReviewRow.gia_tri['C'].astext
    out = {}
    for ma_c, code_dossier, session_code in session.execute(
            select(c, MODELS.ReviewRow.ma_ho_so, MODELS.OcrSession.ma).join(MODELS.OcrSession, MODELS.OcrSession.id == MODELS.ReviewRow.phien_ocr_id)
            .where(MODELS.OcrSession.dia_ban_id == locality_id, func.upper(func.trim(c)).in_(sorted({x.upper() for x in missing})))):
        items = out.setdefault(key(tracker._text(ma_c)), [])
        if (session_code, code_dossier) not in items:
            items.append((session_code, code_dossier))
    for items in out.values():
        items.sort(key=lambda x: (x[0].casefold(), x[0], x[1]))
    return out


def find_dossier(by_code, row, by_c=None):
    """Hồ sơ của một dòng sổ theo ĐÚNG quy tắc cột Mở hồ sơ của trang trên máy (tracker_io.open_record_target + tuyến mo-ho-so của
    ui/api/routers/so_theo_doi.py — ở đó là thư mục dot/<phiên>/ho_so/<Mã>/, ở đây là bản ghi ho_so): mã ở Hồ sơ GCN/GT, không có thì
    Đơn ĐKĐĐ; phiên ghi cùng mã có hồ sơ đó thì lấy, phiên trống / sai thì phiên đầu tiên theo tên có hồ sơ mang mã đó; mã chứa / \\ :
    không dùng được. Không hồ sơ nào mang mã đó → hồ sơ chứa dòng rà soát có ô C = mã (thửa phụ của đơn nhiều thửa — theo_c:
    ho_so_theo_c()), phiên ghi trong sổ trước. theo_ma: ho_so_dia_ban(). → None (dòng không ghi mã) | {'ma' (mã của hồ sơ tìm được; không
    có thì mã trong sổ), 'phien', 'ho_so_id' (None: máy chủ chưa có)}."""
    tracker, _ = error()
    key = tracker.paths.config.dossier_code_key
    m = tracker.open_record_target(row)
    if m is None:
        return None
    ma, session_code = tracker._text(m[0]), tracker._text(m[1])
    if any(x in ma for x in ('/', '\\', ':')):
        return {'ma': ma, 'phien': session_code, 'ho_so_id': None}
    items = by_code.get(key(ma), [])
    choose = next((x for x in items if x[0].casefold() == session_code.casefold()), items[0] if items else None)
    if choose:
        return {'ma': ma, 'phien': choose[0], 'ho_so_id': choose[1]}
    has = [(p, dossier, id_dossier) for p, dossier in (by_c or {}).get(key(ma), []) for p2, id_dossier in by_code.get(key(dossier), []) if p2 == p]
    choose = next((x for x in has if x[0].casefold() == session_code.casefold()), has[0] if has else None)
    if choose:
        return {'ma': choose[1], 'phien': choose[0], 'ho_so_id': choose[2]}
    return {'ma': ma, 'phien': session_code, 'ho_so_id': None}


def assign_open(session, locality_id, all_row):
    """Thêm '_mo' vào từng dòng (dạng ra_dong) của một trang sổ: None (dòng không ghi mã hồ sơ) | {'ma', 'phien', 'co': máy chủ có hồ sơ
    đó không}. Trang không dòng nào ghi mã thì không hỏi CSDL."""
    tracker, _ = error()
    by_code = locality_dossier(session, locality_id) if any(tracker.open_record_target(d) for d in all_row) else {}
    by_c = dossier_by_c(session, locality_id, by_code, all_row) if by_code else {}
    for d in all_row:
        m = find_dossier(by_code, d, by_c)
        d['_mo'] = m and {'ma': m['ma'], 'phien': m['phien'], 'co': m['ho_so_id'] is not None}
    return all_row


def dossier_file(session, dossier_id):
    """File PDF của một hồ sơ → [(id ho_so_tep, tên file, số trang, số byte, sha256)] theo tên ("<Mã> - GCN.pdf" trước "<Mã> - GT.pdf")."""
    items = session.execute(select(MODELS.DossierFile.id, MODELS.DossierFile.ten, MODELS.DossierFile.so_trang, MODELS.FileRecord.co, MODELS.FileRecord.sha256)
                       .join(MODELS.FileRecord, MODELS.FileRecord.id == MODELS.DossierFile.tep_id).where(MODELS.DossierFile.ho_so_id == dossier_id)).all()
    return sorted((tuple(t) for t in items if t[1].lower().endswith('.pdf')), key=lambda t: (t[1].casefold(), t[0]))


# ------------------------------------------------------------------------------------------------------------ cho Bước 5 trên máy chủ
def build_file(session, locality_id, path, filter=None):
    """Sổ trong CSDL → file xlsx như Bước 2 ghi (write_tracker: hai sheet thửa, công thức Kiểm tra, danh sách chọn) tại `duong` →
    {(tab, Mã tờ-thửa): dòng} của bản vừa dựng (để ap_tu_file so), hoặc None khi địa bàn chưa có sổ (không tạo file). loc(gia_tri) →
    bool: chỉ ghi những dòng này (Lưu vào hồ sơ của trang Nhập đơn chỉ cần các thửa của một đơn để đối chiếu — trung_tam/don_phien.py);
    địa bàn có sổ mà không dòng nào qua lọc vẫn ghi file (sổ không có thửa đó)."""
    _, T = error()
    import pandas as pd
    items = session.execute(select(MODELS.ParcelTracking).where(MODELS.ParcelTracking.dia_ban_id == locality_id)
                       .order_by(MODELS.ParcelTracking.tab.desc(), MODELS.ParcelTracking.thu_tu, MODELS.ParcelTracking.id)).scalars().all()   # THEO DÕI trước HỒ SƠ OCR
    if not items:
        return None
    if filter is not None:
        items = [b for b in items if filter(b.gia_tri or {})]
    column = value_column()
    df = pd.DataFrame([{c: b.gia_tri.get(c) for c in column} for b in items], columns=column)
    path.parent.mkdir(parents=True, exist_ok=True)
    T.write_tracker(df, [], path)
    return {(b.tab, b.ma_to_thua): {c: b.gia_tri.get(c, '') for c in column} for b in items}


KEY_BATCH = 5000                      # số Mã tờ-thửa mỗi câu hỏi IN (…): Bước 2 có thể đổi / thêm cả chục nghìn dòng một lượt
WRITE_LOCK_KEY = 731_420_004           # khóa tư vấn (kèm id địa bàn): khoa_ghi_so()


def ledger_write_lock(session, locality_id):
    """Giao dịch cuối của việc ghi sổ (Bước 5, Bước 2, ghi sổ nền — gọi ap_tu_file / ap_so) đi lần lượt theo địa bàn: hai làn của máy
    làm việc (trung_tam/lam_viec.py) chạy cùng lúc. Không khóa thì hai bên cùng thêm một thửa vào HỒ SƠ OCR (cùng thấy "chưa có" → vấp
    ràng buộc trùng, hai dòng cùng thu_tu), hay khóa dòng sổ / khóa sự kiện theo thứ tự ngược nhau (khóa chết). Gọi ĐẦU giao dịch, trước
    khi khóa thứ gì khác; giữ tới commit."""
    session.execute(text('SELECT pg_advisory_xact_lock(:a, :b)'), {'a': WRITE_LOCK_KEY % 2_000_000_000, 'b': int(locality_id) % 2_000_000_000})


def apply_from_file(session, locality_id, path, before, only_column=None):
    """Đưa những gì script (Bước 5, Bước 2) đã đổi trên file sổ vào CSDL → {'sua': số dòng, 'them': số dòng thêm, 'giu_cua_nguoi_khac':
    số ô không ghi}. So file sau khi chạy với `truoc` (bản lúc dựng): ô đổi được ghi vào dòng trong CSDL NẾU ô đó trong CSDL vẫn còn giá
    trị lúc dựng — ai đó vừa sửa đúng ô ấy trong lúc script chạy thì giữ giá trị của họ. Dòng mới (Bước 5 thêm thửa vào HỒ SƠ OCR, Bước
    2 thêm thửa vào THEO DÕI) nối cuối tab; thửa đó đã có trong CSDL (lượt chạy khác vừa thêm) thì không thêm lần hai.
    chi_cot: chỉ nhận ô đổi ở các cột này của dòng cũ (Bước 2 chỉ được điền COLUMN_FILL — nó ghi lại cả file nên ô khác có thể lệch cách
    viết mà không phải đổi thật); None = mọi cột."""
    tracker, _ = error()
    column = value_column()
    ledger_column = column if only_column is None else [c for c in column if c in only_column]
    result = {'sua': 0, 'them': 0, 'giu_cua_nguoi_khac': 0}
    for tab in tracker.parcel_sheets(path):
        row_file, _ = tracker.load(path, sheet=tab)
        change, new = {}, []
        for d in row_file:
            key = tracker._text(d.get(tracker.KEY))
            old = before.get((tab, key))
            if old is None:
                if key:
                    new.append(d)
                continue
            other = {c: tracker._text(d.get(c)) for c in ledger_column if tracker._text(d.get(c)) != old.get(c, '')}
            if other:
                change[key] = (old, other)
        _apply_tab(session, locality_id, tab, change, new, result)
    session.flush()
    return result


def read_ledger(session, locality_id):
    """Cả sổ của địa bàn → {sheet: {Mã tờ-thửa: {cột: chữ}}} theo thứ tự trong sổ, {} khi địa bàn chưa có sổ. Chỉ đọc ba cột, không dựng
    bản ghi ORM: sổ một xã ~30.000 dòng."""
    out = {}
    for tab, key, value in session.execute(select(MODELS.ParcelTracking.tab, MODELS.ParcelTracking.ma_to_thua, MODELS.ParcelTracking.gia_tri)
                                            .where(MODELS.ParcelTracking.dia_ban_id == locality_id).order_by(MODELS.ParcelTracking.thu_tu, MODELS.ParcelTracking.id)):
        out.setdefault(tab, {})[key] = value
    return out


def apply_ledger(session, locality_id, number):
    """Đưa những gì quy tắc đánh dấu đã đổi trên `so` (2_gcn_tracker.RowRegister dựng từ doc_so) vào CSDL — kết quả và cách giữ ô người khác
    vừa sửa như ap_tu_file."""
    tracker, T = error()
    result = {'sua': 0, 'them': 0, 'giu_cua_nguoi_khac': 0}
    for tab in T.SHEETS_PARCEL:
        change = {}
        for key, cell in number.change[tab].items():
            old = number.root[tab][key]
            other = {c: v for c, v in cell.items() if v != old.get(c, '')}
            if other:
                change[key] = (old, other)
        _apply_tab(session, locality_id, tab, change, list(number.new.values()) if tab == T.OCR_SHEET else [], result)
    session.flush()
    return result


def _apply_tab(session, locality_id, tab, change, new, result):
    """Ghi phần đã đổi của một sheet vào CSDL (ap_tu_file, ap_so), cộng vào kq. doi: {Mã tờ-thửa: (dòng lúc đọc, {cột: chữ mới})};
    moi: dòng thêm mới, theo thứ tự thêm."""
    tracker, _ = error()
    all_key = list(change)
    for first in range(0, len(all_key), KEY_BATCH):
        for bg in session.execute(select(MODELS.ParcelTracking).where(MODELS.ParcelTracking.dia_ban_id == locality_id, MODELS.ParcelTracking.tab == tab,
                                                            MODELS.ParcelTracking.ma_to_thua.in_(all_key[first:first + KEY_BATCH])).with_for_update()).scalars():
            old, other = change[bg.ma_to_thua]
            write = {c: v for c, v in other.items() if bg.gia_tri.get(c, '') == old.get(c, '')}
            result['giu_cua_nguoi_khac'] += sum(1 for c, v in other.items() if c not in write and bg.gia_tri.get(c, '') != v)   # ô đã đúng giá trị mới: không tính
            if write:
                for k, v in value_after(bg, write).items():
                    setattr(bg, k, v)
                bg.phien_ban, bg.sua_luc = bg.phien_ban + 1, func.now()
                result['sua'] += 1
    if new:                                 # thửa lượt chạy khác (phiên khác) vừa thêm vào sổ: đã có thì thôi, không thêm lần hai
        key_new, already_exists = [tracker._text(d[tracker.KEY]) for d in new], set()
        for first in range(0, len(key_new), KEY_BATCH):
            already_exists.update(session.execute(select(MODELS.ParcelTracking.ma_to_thua).where(
                MODELS.ParcelTracking.dia_ban_id == locality_id, MODELS.ParcelTracking.tab == tab,
                MODELS.ParcelTracking.ma_to_thua.in_(key_new[first:first + KEY_BATCH]))).scalars())
        new = [d for d in new if tracker._text(d[tracker.KEY]) not in already_exists]
    if new:
        session.flush()
        last = session.execute(select(func.coalesce(func.max(MODELS.ParcelTracking.thu_tu), -1)).where(MODELS.ParcelTracking.dia_ban_id == locality_id,
                                                                                           MODELS.ParcelTracking.tab == tab)).scalar_one()
        version_write = [{'dia_ban_id': locality_id, 'tab': tab, 'ma_to_thua': tracker._text(d[tracker.KEY]), 'thu_tu': last + i, **_row_values(d)}
                   for i, d in enumerate(new, 1)]
        for first in range(0, len(version_write), 2000):
            session.execute(insert(MODELS.ParcelTracking), version_write[first:first + 2000])
        result['them'] += len(new)
