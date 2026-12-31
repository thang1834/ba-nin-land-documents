"""Xóa theo hồ sơ và xóa ảnh hồ sơ đã bàn giao quá hạn — lệnh của quản trị viên (BM-13, người dùng chốt 29/11/2026; tuyến ở
trung_tam/routers/quan_tri_xoa.py, nút ở trang Quản trị → Hạn lưu).

Hồ sơ = mọi thứ của một mã hồ sơ (so bằng config.dossier_code_key; mã có khóa rỗng — ".", "***" — bị từ chối) trong MỘT địa bàn:
  - tệp trên máy chủ: ảnh trang Tiếp nhận (+ PDF đã ghép lúc chuyển), PDF hồ sơ của phiên OCR (ho_so_tep), bản quét chờ OCR
    (ho_so_quet), tệp cây tệp nằm dưới thư mục / mang tên mã (tep_dia_ban), PDF đơn / CCCD / chữ ký / hai mặt thẻ của đơn ĐKĐĐ, ảnh gốc
    CCCD / chữ ký của đơn đang mở (don_mo) mà đơn đã lưu từ đó;
  - hàng có dữ liệu cá nhân: dòng rà soát, đơn ĐKĐĐ, đơn đang mở, dòng sổ theo dõi ghi mã này, dòng danh sách đã làm, kết quả OCR (ho_so).
Tệp còn chỗ khác dùng (hồ sơ khác, địa bàn khác đã tải lên) thì giữ — số đếm `tep_giu`.

xoa_theo_yeu_cau (khi dân yêu cầu / nhập nhầm): xóa các tệp trên; ẩn danh hàng — bỏ họ tên, số giấy tờ, ngày sinh, giới tính, địa chỉ
thường trú, pháp nhân, lý do thay đổi (giữ mã, tờ / thửa, địa chỉ thửa, ngày); dòng rà soát thành Loại bỏ, đơn thành Đã hủy (ô Thông tin
chủ đơn đã tự điền trả về như trước — OWNER_FORM.dien_chu); khóa tìm của sổ tính lại; dòng sổ ghi cả mã hồ sơ khác chỉ bị bỏ mã này khỏi
ô (dữ liệu, lịch sử giữ); sự kiện cũ của các dòng bỏ phần `dong`, sự kiện mới phát cho dòng vừa sửa; bỏ trước / sau của các dòng
lich_su / nhat_ky GẮN với hồ sơ (bản ghi bị ẩn danh, mã hồ sơ, lượt hiện tại, lần ghi ô Thông tin chủ của thửa đơn đã tự điền có giá
trị đúng bằng họ tên đã điền — không dò chuỗi tự do: tên / địa chỉ / ngày sinh giống nhau giữa hai hồ sơ không làm mất lịch sử hồ sơ
khác) qua đường có kiểm soát của trigger chỉ-thêm (migration dcb436a69fc2: cờ phiên banin.an_danh mang danh sách bản ghi đang ẩn danh và
id từng dòng nhat_ky / lich_su được bỏ nội dung). Từ chối khi địa bàn có việc OCR chờ / đang
chạy đụng tới mã (máy thợ chạy xong sẽ ghi lại dữ liệu). Một dòng nhat_ky `xoa_theo_yeu_cau` (ai, lúc, lý do, số đếm) — không chép dữ
liệu đã xóa vào đâu cả.

xoa_anh_ban_giao (giữ suốt dự án, dọn ảnh sau bàn giao): hồ sơ mà lần bàn giao gần nhất (ban_giao) cũ hơn THANG_BAN_GIAO tháng — chỉ xóa
tệp vào kho TRƯỚC lần bàn giao đó, hàng giữ nguyên (mã, tờ / thửa, ngày). Chỉ khi Drive giữ bản gốc kho tệp và mọi tệp sẽ xóa của hồ sơ
đã có dấu lên Drive (như trung_tam.han_luu); hồ sơ có tệp chưa lên Drive hay đang có việc OCR mở thì bỏ qua (kết quả ghi lý do). Mỗi địa
bàn một dòng nhat_ky `xoa_anh_ban_giao` (số hồ sơ, số tệp, danh sách mã).

Cả hai KHÔNG gọi Drive: bản trên Drive còn nguyên (quản trị viên xóa tay nếu cần); bản trong data/ của máy quản trị và báo cáo Bước 5 đã
xuất (một tệp nhiều hồ sơ) cũng không đổi. Bên gọi xóa tệp khỏi đĩa SAU khi giao dịch ghi xong, như Dọn ảnh cũ (xoa_dia): từng tệp dưới
khóa theo sha256 và chỉ khi không còn dòng `tep` nào (tiep_nhan.xoa_tep_neu_bo — tệp cùng nội dung vừa được gửi lại thì giữ), hay qua
hàng việc của máy làm việc (tiep_nhan.hen_xoa_anh) khi TRUNG_TAM_NEN_HANG_VIEC bật."""

import re
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, func, null, or_, select, text, true, update

from trung_tam import lich_su as HISTORY
from trung_tam import mo_hinh as MODELS
from trung_tam import nhat_ky as AUDIT_LOG
from trung_tam import tiep_nhan as INTAKE

VN_TIME = timezone(timedelta(hours=7))
HANDOVER_MONTH = 12
# cột báo cáo của dòng rà soát mang dữ liệu cá nhân (scripts/ocr/review.DATA_COLUMNS): họ tên, số định danh, ngày sinh, giới tính, địa
# chỉ thường trú, pháp nhân + vai trò, người sử dụng hiện tại (tên, CCCD, địa chỉ), lý do thay đổi (chữ tự do), số CMND trên GCN
PERSONAL_COLUMNS = ('H', 'I', 'J', 'K', 'L', 'M', 'N', 'O', 'P', 'Q', 'R', 'AZ')
TRACKER_CODE_COLUMNS = ('Hồ sơ GCN/GT', 'Đơn ĐKĐĐ')                                 # cột sổ theo dõi ghi mã hồ sơ (scripts/2_gcn_tracker.py)
TRACKER_PERSONAL_COLUMNS = ('Chủ sử dụng xác minh', 'Tên file GCN', 'Tên file CCCD')
OWNER_COLUMN = 'Thông tin chủ'                                                 # OWNER_FORM.COLUMN — ô đơn tự điền vào danh sách phân loại
HISTORY_TABLES = ('ra_soat_dong', 'don_dkdd', 'theo_doi_thua')             # bảng có trigger lich_su_ghi mà lệnh này ẩn danh
COMMAND_AUDIT_ACTIONS = ('xoa_theo_yeu_cau', 'xoa_anh_ban_giao')                  # dòng nhật ký của chính hai lệnh này: không bao giờ bỏ nội dung
DELETED_NOTE = 'Đã xóa dữ liệu cá nhân theo yêu cầu'
DRIVE_MESSAGE = 'Bản trên Drive (kho tệp, sao lưu) và trong data/ của máy quản trị không bị xóa — xóa tay nếu cần.'
_SEGMENT = re.compile(r'[0-9a-z]+')


def _key():
    return INTAKE.error()[0].dossier_code_key


def valid_code(ma):
    """Mã có khóa so khác rỗng ("." / "..." / "***" / khoảng trắng → khóa rỗng, sẽ khớp mọi dòng không mã → không nhận)."""
    return bool(_key()(ma or ''))


def _coarse_filter(column, k):
    """Lọc thô trong SQL trước khi so đủ khóa ở Python (không kéo cả bảng về): cột chứa khúc chữ-số dài nhất của khóa."""
    segment = max(_SEGMENT.findall(k), key=len, default='')
    return column.ilike(f'%{segment}%') if segment else true()


def _path_matches(path, k, key_fn):
    """Đường dẫn có một khúc là thư mục mã, hay tệp "<mã> - GCN…" / "<mã> - GT…"."""
    for segment in (path or '').split('/'):
        m = re.match(r'^(.+?) - (?:GCN|GT)\b', segment)
        if key_fn(segment) == k or (m and key_fn(m.group(1)) == k):
            return True
    return False


# cột đi cặp với mã ở ô Hồ sơ GCN/GT / Đơn ĐKĐĐ (scripts/2_gcn_tracker.py): ô mã hết mã thì bỏ cùng
PAIRED_COLUMNS = {'Hồ sơ GCN/GT': ('Phiên GCN/GT', 'Đã thu GCN'), 'Đơn ĐKĐĐ': ('Phiên ĐKĐĐ',)}
FILE_NAME_COLUMNS = {'Tên file GCN': (), 'Tên file CCCD': ('Đã thu CCCD',)}    # tên tệp mang mã này → bỏ (+ ô đã thu đi cùng)


def _remove_code_from_tracker(values, k, key_fn):
    """values của dòng sổ ghi cả mã hồ sơ khác, bỏ mã khóa `k`: mã bỏ khỏi ô (giữ dấu ngăn gốc — xuống dòng / chấm phẩy / phẩy); ô mã hết
    mã thì bỏ luôn các cột đi cặp (PAIRED_COLUMNS); tên tệp mang mã này (FILE_NAME_COLUMNS) bỏ cùng ô đã thu đi cùng. Cột khác giữ nguyên."""
    values = dict(values)
    for c, paired in PAIRED_COLUMNS.items():
        if c not in values:
            continue
        cell = str(values[c])
        remaining = [x for x in _codes_in_cell(cell) if key_fn(x) != k]
        if remaining:
            values[c] = ('\n' if '\n' in cell else '; ' if ';' in cell else ', ').join(remaining)
        else:
            for x in (c, *paired):
                values.pop(x, None)
    for c, paired in FILE_NAME_COLUMNS.items():
        if _path_matches(str(values.get(c) or ''), k, key_fn):
            for x in (c, *paired):
                values.pop(x, None)
    return values


def _codes_in_cell(cell):
    """Các mã trong một ô sổ (ngăn bằng dấu phẩy / chấm phẩy / xuống dòng)."""
    return [x.strip() for x in re.split(r'[,;\n]', str(cell or '')) if x.strip()]


def _open_form_ids(d):
    """Id đơn đang mở (don_mo) mà đơn `d` đã lưu từ đó: form.than.don_id, hay mã khách "web-<id>" của bản web."""
    body = (d.form or {}).get('than')
    out = {str(body.get('don_id') or '')} if isinstance(body, dict) else set()
    out.add(d.ma_khach[4:] if d.ma_khach.startswith('web-') else '')
    return {int(x) for x in out if x.isdigit() and len(x) <= 18}


def find(session, db_id, ma):
    """Mọi thứ của mã `ma` ở địa bàn → dict danh sách id / bản ghi (không đọc nội dung lớn)."""
    key_fn = _key()
    k = key_fn(ma)
    ocr_sessions = select(MODELS.OcrSession.id).where(MODELS.OcrSession.dia_ban_id == db_id)
    intake_records = session.execute(select(MODELS.IntakeDossier).where(MODELS.IntakeDossier.dia_ban_id == db_id, MODELS.IntakeDossier.khoa_ma == k)).scalars().all()
    ocr_record_ids = [i for i, m in session.execute(select(MODELS.Dossier.id, MODELS.Dossier.ma).where(MODELS.Dossier.phien_ocr_id.in_(ocr_sessions), _coarse_filter(MODELS.Dossier.ma, k)))
             if key_fn(m) == k]
    review_ids = [i for i, m in session.execute(select(MODELS.ReviewRow.id, MODELS.ReviewRow.ma_ho_so)
                                        .where(MODELS.ReviewRow.phien_ocr_id.in_(ocr_sessions), _coarse_filter(MODELS.ReviewRow.ma_ho_so, k))) if key_fn(m) == k]
    scan_ids = [i for i, d in session.execute(select(MODELS.ScannedDossier.id, MODELS.ScannedDossier.duong)
                                        .where(MODELS.ScannedDossier.dia_ban_id == db_id, _coarse_filter(MODELS.ScannedDossier.duong, k))) if _path_matches(d, k, key_fn)]
    tree_ids = [i for i, d in session.execute(select(MODELS.LocalityFile.id, MODELS.LocalityFile.duong)
                                       .where(MODELS.LocalityFile.dia_ban_id == db_id, _coarse_filter(MODELS.LocalityFile.duong, k))) if _path_matches(d, k, key_fn)]
    forms = session.execute(select(MODELS.RegistrationForm).where(MODELS.RegistrationForm.dia_ban_id == db_id, MODELS.RegistrationForm.khoa_ma == k)).scalars().all()
    open_form_ids = set().union(*(_open_form_ids(d) for d in forms))
    open_forms = (session.execute(select(MODELS.OpenForm).where(MODELS.OpenForm.dia_ban_id == db_id, MODELS.OpenForm.id.in_(open_form_ids))).scalars().all()
              if open_form_ids else [])
    # dòng sổ chỉ ghi mã này → ẩn danh cả dòng; dòng ghi thêm mã hồ sơ khác (cùng ô hay ô kia) → chỉ bỏ mã này khỏi ô
    tracker_ids, shared_tracker_ids = [], []
    for s in session.execute(select(MODELS.ParcelTracking).where(MODELS.ParcelTracking.dia_ban_id == db_id, _coarse_filter(MODELS.ParcelTracking.khoa_tim, k),
                                                      or_(*(MODELS.ParcelTracking.gia_tri.has_key(c) for c in TRACKER_CODE_COLUMNS)))).scalars():
        codes = [key_fn(x) for c in TRACKER_CODE_COLUMNS for x in _codes_in_cell(s.gia_tri.get(c))]
        if k in codes:
            (tracker_ids if set(codes) == {k} else shared_tracker_ids).append(s.id)
    done_ids = [i for (i,) in session.execute(select(MODELS.DoneRow.id).where(MODELS.DoneRow.dia_ban_id == db_id, MODELS.DoneRow.khoa_ma == k))]
    return {'db_id': db_id, 'k': k, 'tn': intake_records, 'ho_so': ocr_record_ids, 'dong': review_ids, 'quet': scan_ids, 'cay': tree_ids, 'don': forms, 'don_mo': open_forms,
            'so': tracker_ids, 'so_chung': shared_tracker_ids, 'da_lam': done_ids}


def ocr_lock(session, db_id):
    """Giữ khóa xếp OCR (`ocr:<địa bàn>:<mã phiên>` — may_tho.xep_ocr, don_phien) của mọi phiên OCR của địa bàn tới hết giao dịch: không
    ai xếp được việc OCR mới vào giữa lúc kiểm viec_ocr_mo và lúc xóa."""
    for ma in sorted(session.execute(select(MODELS.OcrSession.ma).where(MODELS.OcrSession.dia_ban_id == db_id)).scalars()):
        session.execute(text('SELECT pg_advisory_xact_lock(hashtext(:k))'), {'k': f'ocr:{db_id}:{ma}'})


def open_ocr_job(session, db_id, k):
    """Việc OCR chờ / đang chạy của địa bàn có thể ghi lại dữ liệu của khóa `k` (máy thợ chạy xong Bước 4 ghi hồ sơ / dòng rà soát /
    bản quét): việc của Tiếp nhận / Nhập đơn (tham_so.ho_so) hay một lô (tham_so.nhom) chỉ tính khi có mã này; việc cả đơn vị / dựng lại
    bảng luôn tính. → [Viec]."""
    from trung_tam.may_tho import KIND_OCR
    key_fn = _key()
    out = []
    for v in session.execute(select(MODELS.Job).where(MODELS.Job.dia_ban_id == db_id, MODELS.Job.loai == KIND_OCR,
                                                MODELS.Job.trang_thai.in_(('cho', 'dang_lam'))).order_by(MODELS.Job.id)).scalars():
        params = v.tham_so or {}
        if isinstance(params.get('ho_so'), list):
            matched = any(isinstance(h, dict) and key_fn(str(h.get('ma') or '')) == k for h in params['ho_so'])
        elif isinstance(params.get('nhom'), list):
            matched = k in params['nhom']
        else:
            matched = True
        if matched:
            out.append(v)
    return out


def _file_ids(session, t, before=None):
    """Id tệp của mọi thứ trong `t` (kết quả tim) → set. `before`: chỉ tệp vào kho từ lúc đó trở về trước."""
    intake_ids = [h.id for h in t['tn']]
    ids = set(session.execute(select(MODELS.IntakePage.tep_id).where(MODELS.IntakePage.ho_so_id.in_(intake_ids))).scalars())
    sha = [x.get('sha256') for h in t['tn'] for x in ((h.chuyen or {}).get('tep') or []) if isinstance(x, dict)]
    if sha:
        ids |= set(session.execute(select(MODELS.FileRecord.id).where(MODELS.FileRecord.sha256.in_([s for s in sha if s]))).scalars())
    ids |= set(session.execute(select(MODELS.DossierFile.tep_id).where(MODELS.DossierFile.ho_so_id.in_(t['ho_so']))).scalars())
    ids |= set(session.execute(select(MODELS.ScannedDossier.tep_id).where(MODELS.ScannedDossier.id.in_(t['quet']))).scalars())
    ids |= set(session.execute(select(MODELS.LocalityFile.tep_id).where(MODELS.LocalityFile.id.in_(t['cay']))).scalars())
    for d in t['don']:
        ids |= {x for x in (d.tep_don_id, d.tep_cccd_id, d.tep_chu_ky_id, d.tep_truoc_id, d.tep_sau_id, d.chu_ky_cho_tep_id) if x}
    ids |= {x['tep_id'] for open_form in t['don_mo'] for x in (open_form.anh or {}).values() if isinstance(x, dict) and x.get('tep_id')}
    if before is not None and ids:
        ids = set(session.execute(select(MODELS.FileRecord.id).where(MODELS.FileRecord.id.in_(ids), MODELS.FileRecord.tao_luc <= before)).scalars())
    return ids


def _records(t):
    return {'ra_soat_dong': t['dong'], 'don_dkdd': [d.id for d in t['don']], 'theo_doi_thua': t['so'], 'tn_ho_so': [h.id for h in t['tn']],
            'ho_so': t['ho_so'], 'don_mo': [d.id for d in t['don_mo']]}


def trace(session, t):
    """Phần cần đọc TRƯỚC khi ẩn danh để dò vết ô Thông tin chủ mà đơn của hồ sơ đã tự điền (OWNER_FORM.dien_chu) → ([mã tờ-thửa], [họ tên],
    [lượt]): thửa đơn đang giữ (don.dien_chu['thua']); mọi họ tên đơn đã mang (hiện tại, đã điền, và tên cũ trong lịch sử đơn — trước một
    lần Lưu thay đổi); các lượt ghi đơn (lich_su của don_dkdd — cột luot không bao giờ bị bỏ), vì lần tự điền / trả ô đi cùng lượt lưu /
    sửa / hủy đơn: đơn đã Hủy (dien_chu đã trả), thửa đã bỏ khỏi đơn vẫn tìm được."""
    parcels = sorted({m for d in t['don'] for m in ((d.dien_chu or {}).get('thua') or {})})
    names = {x for d in t['don'] for x in (str((d.dien_chu or {}).get('ten') or '').strip(), d.ho_ten.strip()) if x}
    turns = set()
    if t['don']:
        for turn, before_value, after_value in session.execute(select(MODELS.History.luot, MODELS.History.truoc, MODELS.History.sau).where(
                MODELS.History.bang == 'don_dkdd', MODELS.History.ban_ghi_id.in_([d.id for d in t['don']]))):
            turns.add(turn)
            names |= {str(v['ho_ten']).strip() for v in (before_value, after_value) if isinstance(v, dict) and str(v.get('ho_ten') or '').strip()}
    return parcels, sorted(names), sorted(turns)


def _trace_conditions(session, t, trace):
    """Điều kiện chọn dòng lich_su / nhat_ky GẮN với hồ sơ: theo bản ghi (bảng + id), theo mã hồ sơ (lich_su.ma_ho_so, nhat_ky.ma — so
    khóa, kể cả dòng mà bản ghi đã mất), và lần ghi ô Thông tin chủ của thửa đơn đã tự điền mà giá trị cũ / mới ĐÚNG BẰNG họ tên đã điền
    (dau_vet — bảng quy_chu_sua / nhật ký quy_chu). Không dò chuỗi tự do. → (điều kiện lich_su, điều kiện nhat_ky) — có thể rỗng."""
    key_fn, k, db_id, bg = _key(), t['k'], t['db_id'], _records(t)
    history_conditions = [(MODELS.History.bang == b) & MODELS.History.ban_ghi_id.in_(ids) for b, ids in bg.items() if ids and b in HISTORY_TABLES]
    audit_conditions = [(MODELS.AuditLog.doi_tuong == b) & MODELS.AuditLog.doi_tuong_id.in_([str(i) for i in ids]) for b, ids in bg.items() if ids]
    history_ids = [i for i, m in session.execute(select(MODELS.History.id, MODELS.History.ma_ho_so).where(MODELS.History.dia_ban_id == db_id,
                                                                                    _coarse_filter(MODELS.History.ma_ho_so, k))) if key_fn(m or '') == k]
    audit_ids = [i for i, m in session.execute(select(MODELS.AuditLog.id, MODELS.AuditLog.ma).where(MODELS.AuditLog.dia_ban_id == db_id, _coarse_filter(MODELS.AuditLog.ma, k)))
          if key_fn(m or '') == k]
    if history_ids:
        history_conditions.append(MODELS.History.id.in_(history_ids))
    if audit_ids:
        audit_conditions.append(MODELS.AuditLog.id.in_(audit_ids))
    parcels, names, turns = trace
    if names and (parcels or turns):
        history_match = or_(MODELS.History.ma.in_(parcels), MODELS.History.luot.in_(turns))
        audit_match = or_(MODELS.AuditLog.doi_tuong_id.in_(parcels), MODELS.AuditLog.luot.in_(turns))
        history_conditions.append((MODELS.History.bang == 'quy_chu_sua') & history_match
                     & or_(MODELS.History.truoc[OWNER_COLUMN].astext.in_(names), MODELS.History.sau[OWNER_COLUMN].astext.in_(names)))
        audit_conditions.append((MODELS.AuditLog.doi_tuong == 'quy_chu') & audit_match
                     & or_(MODELS.AuditLog.truoc[OWNER_COLUMN].astext.in_(names), MODELS.AuditLog.sau[OWNER_COLUMN].astext.in_(names)))
    return history_conditions, audit_conditions


def _trace_scope(table, db_id, conditions):
    """Dòng còn nội dung (trước / sau) thỏa một trong `dk` — lich_su của địa bàn; nhat_ky của địa bàn hay dòng chung (bản ghi gắn theo
    id), trừ dòng nhật ký của chính hai lệnh này."""
    if table is MODELS.History:
        scope = [MODELS.History.dia_ban_id == db_id]
    else:
        scope = [or_(MODELS.AuditLog.dia_ban_id == db_id, MODELS.AuditLog.dia_ban_id.is_(None)), MODELS.AuditLog.hanh_dong.not_in(COMMAND_AUDIT_ACTIONS)]
    return [*scope, or_(*conditions), or_(table.truoc.is_not(None), table.sau.is_not(None))]


def _count_trace(session, t):
    history_conditions, audit_conditions = _trace_conditions(session, t, trace(session, t))
    n = session.execute(select(func.count()).select_from(MODELS.History).where(*_trace_scope(MODELS.History, t['db_id'], history_conditions))).scalar() if history_conditions else 0
    if audit_conditions:
        n += session.execute(select(func.count()).select_from(MODELS.AuditLog).where(*_trace_scope(MODELS.AuditLog, t['db_id'], audit_conditions))).scalar()
    return n


def count(session, t):
    """Số đếm (không dữ liệu cá nhân) cho phần xem trước và dòng nhật ký — kể cả số dòng nhật ký / lịch sử sẽ bị bỏ nội dung."""
    return {'ho_so_tiep_nhan': len(t['tn']),
            'trang_tiep_nhan': session.execute(select(func.count()).select_from(MODELS.IntakePage)
                                             .where(MODELS.IntakePage.ho_so_id.in_([h.id for h in t['tn']]))).scalar(),
            'ho_so_ocr': len(t['ho_so']), 'ban_quet': len(t['quet']), 'tep_cay': len(t['cay']), 'don': len(t['don']),
            'don_mo': len(t['don_mo']), 'dong_ra_soat': len(t['dong']), 'dong_so_theo_doi': len(t['so']),
            'dong_so_chung': len(t['so_chung']), 'dong_da_lam': len(t['da_lam']),
            'tep': len(_file_ids(session, t)), 'dong_nhat_ky': _count_trace(session, t)}


def _detach_files(session, t, ids):
    """Bỏ mọi chỗ hồ sơ `t` trỏ tới các tệp `ids` rồi xóa tệp không còn ai dùng (dòng tep_tai_len của địa bàn này đi cùng tệp; tệp còn
    hồ sơ / địa bàn khác dùng — khóa ngoại RESTRICT — thì giữ nguyên, cả dòng tải lên) → [sha256 đã xóa khỏi CSDL]."""
    if not ids:
        return []
    db_id, intake_ids = t['db_id'], [h.id for h in t['tn']]
    detached_pages = set(session.execute(select(MODELS.IntakePage.ho_so_id).where(MODELS.IntakePage.ho_so_id.in_(intake_ids), MODELS.IntakePage.tep_id.in_(ids))).scalars())
    session.execute(delete(MODELS.IntakePage).where(MODELS.IntakePage.ho_so_id.in_(intake_ids), MODELS.IntakePage.tep_id.in_(ids)))
    moment = datetime.now(VN_TIME).isoformat(timespec='seconds')
    for h in t['tn']:
        if h.id in detached_pages:
            h.chuyen = {**(h.chuyen or {}), 'don_anh': moment}        # như Dọn ảnh cũ: không thu hồi được nữa
            INTAKE._edit(h)
            INTAKE.emit(session, 'sua', h)
    session.execute(delete(MODELS.DossierFile).where(MODELS.DossierFile.ho_so_id.in_(t['ho_so']), MODELS.DossierFile.tep_id.in_(ids)))
    session.execute(delete(MODELS.ScannedDossier).where(MODELS.ScannedDossier.id.in_(t['quet']), MODELS.ScannedDossier.tep_id.in_(ids)))
    session.execute(delete(MODELS.LocalityFile).where(MODELS.LocalityFile.id.in_(t['cay']), MODELS.LocalityFile.tep_id.in_(ids)))
    for d in t['don']:
        for c in ('tep_don_id', 'tep_cccd_id', 'tep_chu_ky_id', 'tep_truoc_id', 'tep_sau_id', 'chu_ky_cho_tep_id'):
            if getattr(d, c) in ids:
                setattr(d, c, None)
    for open_form in t['don_mo']:
        images = {k: v for k, v in (open_form.anh or {}).items() if not (isinstance(v, dict) and v.get('tep_id') in ids)}
        if images != (open_form.anh or {}):
            open_form.anh = images
    session.flush()
    deleted = []
    for file_id in sorted(ids):
        file_row = session.get(MODELS.FileRecord, file_id)
        if file_row is None:
            continue
        savepoint = session.begin_nested()
        try:
            session.execute(delete(MODELS.UploadedFile).where(MODELS.UploadedFile.dia_ban_id == db_id, MODELS.UploadedFile.tep_id == file_id))
            session.delete(file_row)
            session.flush()
            savepoint.commit()
            deleted.append(file_row.sha256)
        except Exception:                                           # còn chỗ khác dùng (khóa ngoại RESTRICT): giữ
            savepoint.rollback()
    return deleted


def delete_disk(session, bg, app, db_id, deleted):
    """Hẹn bỏ các tệp vừa xóa dòng `tep` khỏi đĩa máy chủ (không gọi Drive), như Dọn ảnh cũ: TRUNG_TAM_NEN_HANG_VIEC bật → một việc
    delete_image trong giao dịch này (máy làm việc xóa — INTAKE.lam_xoa_anh); không → BackgroundTasks `bg` chạy INTAKE.xoa_tep_neu_bo từng tệp sau khi
    phản hồi (giao dịch đã commit): giữ khóa theo sha256 từ lúc xét tới lúc xóa, còn dòng `tep` (gửi lại cùng nội dung) thì giữ tệp."""
    from trung_tam import viec as JOBS
    if not deleted or app.state.file_store is None:
        return
    if JOBS.background_via_queue():
        INTAKE.schedule_delete_image(session, db_id, deleted)
        return
    for sha in deleted:
        bg.add_task(INTAKE.delete_file_if_removed, app.state.session_factory, app.state.file_store, sha)


def _clear_trace(session, t, trace, flag):
    """Bỏ trước / sau của dòng lich_su / nhat_ky gắn với hồ sơ (_trace_conditions) và của lượt hiện tại (chính lệnh này: trả ô Thông tin chủ…,
    và lần bỏ mã khỏi dòng sổ ghi chung — dòng lịch sử của riêng lần sửa đó cũng mất nội dung, các dòng cũ của dòng sổ giữ).
    Trigger chỉ-thêm chỉ cho đặt hai cột đó thành rỗng ở dòng có id trong danh sách của cờ banin.an_danh — chọn id trước, ghi vào cờ
    (nối sau `flag`, phần bản ghi đang ẩn danh), rồi sửa đúng các id đó."""
    history_conditions, audit_conditions = _trace_conditions(session, t, trace)
    current_turn = (session.info.get('lich_su') or {}).get('luot')
    if current_turn:
        history_conditions.append(MODELS.History.luot == current_turn)
        audit_conditions.append(MODELS.AuditLog.luot == current_turn)
    history_ids = session.execute(select(MODELS.History.id).where(*_trace_scope(MODELS.History, t['db_id'], history_conditions))).scalars().all() if history_conditions else []
    audit_ids = session.execute(select(MODELS.AuditLog.id).where(*_trace_scope(MODELS.AuditLog, t['db_id'], audit_conditions))).scalars().all() if audit_conditions else []
    _set_flag(session, flag + ''.join(f'lich_su:{i},' for i in history_ids) + ''.join(f'nhat_ky:{i},' for i in audit_ids))
    if history_ids:
        session.execute(update(MODELS.History).where(MODELS.History.id.in_(history_ids)).values(truoc=null(), sau=null()))
    if audit_ids:
        session.execute(update(MODELS.AuditLog).where(MODELS.AuditLog.id.in_(audit_ids)).values(truoc=null(), sau=null()))
    return len(history_ids) + len(audit_ids)


def _set_flag(session, values):
    session.execute(text("SELECT set_config('banin.an_danh', :g, true)"), {'g': values})


def delete_on_request(session, user, db_id, ma, ly_do):
    """Lệnh xóa theo hồ sơ → (số đếm, [sha256 cần bỏ khỏi đĩa]). Không thấy gì của mã → ({…0}, []) và không ghi gì. Bên gọi đã kiểm
    ma_hop_le và viec_ocr_mo."""
    from trung_tam import chu_don as OWNER_FORM
    from trung_tam import dong_bo as SYNC
    from trung_tam import ra_soat as REVIEW
    from trung_tam import theo_doi as TRACKING
    HISTORY.set(session, user, source='tay')
    t = find(session, db_id, ma)
    counts = count(session, t)
    if not any(v for v in counts.values()):
        return counts, []
    bg = _records(t)
    trace_value = trace(session, t)
    # lich_su_ghi vẫn ghi mọi thay đổi; chỉ các dòng này (đang ẩn danh) thì dòng lịch sử bỏ trước / sau. Cờ chỉ sống trong giao dịch này
    flag = ',' + ''.join(f'{b}:{i},' for b in HISTORY_TABLES for i in bg[b])
    _set_flag(session, flag)
    for d in t['don']:
        if d.dien_chu:
            OWNER_FORM.fill_owner(session, user, d, delete=True)         # ô Thông tin chủ đơn này đã tự điền trả về như trước
        d.ho_ten, d.form, d.dien_chu, d.chu_ky_cho_boi = '', {'thua': OWNER_FORM.parcel_of(d)}, None, ''
        d.trang_thai, d.phien_ban, d.sua_luc = 'huy', d.phien_ban + 1, func.now()
    for open_form in t['don_mo']:
        open_form.ket_qua, open_form.dong_luc = {}, open_form.dong_luc or func.now()
        open_form.phien_ban, open_form.sua_luc = open_form.phien_ban + 1, func.now()
    session.flush()
    deleted = _detach_files(session, t, _file_ids(session, t))
    counts['tep_xoa'], counts['tep_giu'] = len(deleted), counts['tep'] - len(deleted)
    session.execute(delete(MODELS.Dossier).where(MODELS.Dossier.id.in_(t['ho_so'])))
    for r in session.execute(select(MODELS.ReviewRow).where(MODELS.ReviewRow.id.in_(t['dong']))).scalars():
        r.gia_tri = {c: v for c, v in r.gia_tri.items() if c not in PERSONAL_COLUMNS}
        r.may, r.ghi_chu, r.trang_thai = {}, DELETED_NOTE, _removed_status()
        r.phien_ban, r.sua_luc = r.phien_ban + 1, func.now()
    for s in session.execute(select(MODELS.ParcelTracking).where(MODELS.ParcelTracking.id.in_(t['so']))).scalars():
        for c, v in TRACKING._row_values({c: v for c, v in s.gia_tri.items() if c not in TRACKER_PERSONAL_COLUMNS}).items():
            setattr(s, c, v)                                # gia_tri + khóa tìm / hai ô lọc tính lại
        s.phien_ban, s.sua_luc = s.phien_ban + 1, func.now()
    key_fn = _key()
    for s in session.execute(select(MODELS.ParcelTracking).where(MODELS.ParcelTracking.id.in_(t['so_chung']))).scalars():
        values = _remove_code_from_tracker(s.gia_tri, t['k'], key_fn)       # dòng có cả mã hồ sơ khác: chỉ bỏ mã này, dữ liệu của hồ sơ kia giữ
        for c, v in TRACKING._row_values(values).items():
            setattr(s, c, v)
        s.phien_ban, s.sua_luc = s.phien_ban + 1, func.now()
    session.execute(update(MODELS.DoneRow).where(MODELS.DoneRow.id.in_(t['da_lam'])).values(chu=None, dia_chi=None))
    session.execute(delete(MODELS.IntakeHistory).where(MODELS.IntakeHistory.ho_so_id.in_([h.id for h in t['tn']])))
    for b in ('ra_soat_dong', 'theo_doi_thua'):            # sự kiện cũ mang cả dòng (`dong`) — nghe lại từ con trỏ cũ không thấy nữa
        if bg[b]:
            session.execute(update(MODELS.Event).where(MODELS.Event.doi_tuong == b, MODELS.Event.doi_tuong_id.in_([str(i) for i in bg[b]]),
                                                 MODELS.Event.du_lieu.has_key('dong')).values(du_lieu=MODELS.Event.du_lieu.op('-')('dong')))
    session.flush()
    counts['dong_nhat_ky'] = _clear_trace(session, t, trace_value, flag)
    _set_flag(session, '')
    for d in t['don']:
        session.refresh(d)
        _emit_form(session, d)
    for r in session.execute(select(MODELS.ReviewRow).where(MODELS.ReviewRow.id.in_(t['dong']))).scalars():
        SYNC.emit(session, 'sua', 'ra_soat_dong', r.id, db_id, {'phien_ocr_id': r.phien_ocr_id, 'bang': r.bang, 'id': r.id,
                                                                'ma_dong': r.ma_dong, 'dong': REVIEW.to_row(r, REVIEW.same_dossier(session, r))})
    for s in session.execute(select(MODELS.ParcelTracking).where(MODELS.ParcelTracking.id.in_(t['so'] + t['so_chung']))).scalars():
        SYNC.emit(session, 'sua', 'theo_doi_thua', s.id, db_id, {'tab': s.tab, 'dong': TRACKING.to_row(s)})
    AUDIT_LOG.write(session, user, 'xoa_theo_yeu_cau', 'ho_so', ma, after={'ma': ma, 'ly_do': ly_do, 'dem': counts}, locality_id=db_id)
    return counts, deleted


def _removed_status():
    from trung_tam.ra_soat import error as review_core
    return review_core()[1].STATUS_REJECTED


def _emit_form(session, d):
    from trung_tam import dong_bo as SYNC
    SYNC.emit(session, 'sua', 'don_dkdd', d.id, d.dia_ban_id, {'ngay_luu': d.ngay_luu.isoformat(), 'trang_thai': d.trang_thai,
                                                               'phien_ban': d.phien_ban})


# ------------------------------------------------------------------------------------------------------------ ảnh hồ sơ đã bàn giao
def overdue_handover_code(session, db_id):
    """Hồ sơ của địa bàn mà lần bàn giao gần nhất cũ hơn THANG_BAN_GIAO tháng → [(mã, lúc bàn giao gần nhất)] (một mã mỗi khóa)."""
    cutoff = func.now() - func.make_interval(0, HANDOVER_MONTH)   # make_interval(years, months, ...): SQLAlchemy không nhận kwarg months=
    query = (select(func.min(MODELS.Handover.ma_ho_so), func.max(MODELS.Handover.tao_luc)).where(MODELS.Handover.dia_ban_id == db_id)
           .group_by(MODELS.Handover.khoa_ma).having(func.max(MODELS.Handover.tao_luc) < cutoff).order_by(func.min(MODELS.Handover.ma_ho_so)))
    return [tuple(r) for r in session.execute(query)]


def _handover_candidates(session, store, db_id):
    """→ ([(mã, kết quả tim, id tệp sẽ xóa)], {lý do bỏ qua: số hồ sơ}). Chỉ tệp vào kho trước lần bàn giao gần nhất; hồ sơ có tệp chưa
    lên Drive (không dấu) hay đang có việc OCR mở thì bỏ qua; máy chủ không có Drive giữ bản gốc → không hồ sơ nào."""
    from trung_tam.han_luu import has_drive
    overdue = overdue_handover_code(session, db_id)
    if not has_drive(store):
        return [], ({'khong_drive': len(overdue)} if overdue else {})
    out, skipped = [], {}
    for ma, moment in overdue:
        t = find(session, db_id, ma)
        ids = _file_ids(session, t, before=moment)
        if not ids:
            continue
        ly_do = ''
        if open_ocr_job(session, db_id, t['k']):
            ly_do = 'dang_ocr'
        elif not all(store.stamp_path(s).is_file() for s in session.execute(select(MODELS.FileRecord.sha256).where(MODELS.FileRecord.id.in_(ids))).scalars()):
            ly_do = 'chua_len_drive'
        if ly_do:
            skipped[ly_do] = skipped.get(ly_do, 0) + 1
        else:
            out.append((ma, t, ids))
    return out, skipped


def view_handover_image(session, store, db_id):
    """Xem trước → {ho_so: [{ma, tep}], bo_qua: {lý do: số hồ sơ}}."""
    candidates, skipped = _handover_candidates(session, store, db_id)
    return {'ho_so': [{'ma': ma, 'tep': len(ids)} for ma, _, ids in candidates], 'bo_qua': skipped}


def delete_handover_image(session, user, store, db_id):
    """Xóa tệp (vào kho trước lần bàn giao) của mọi hồ sơ quá hạn sau bàn giao, giữ hàng → (tóm tắt, [sha256 cần bỏ khỏi đĩa])."""
    HISTORY.set(session, user, source='tay')
    ocr_lock(session, db_id)
    candidates, skipped = _handover_candidates(session, store, db_id)
    deleted, ma = [], []
    for m, t, ids in candidates:                                    # tệp dùng chung còn giữ thì hồ sơ vẫn mất liên kết — vẫn ghi mã
        deleted += _detach_files(session, t, ids)
        ma.append(m)
    summary = {'ho_so': len(ma), 'tep_xoa': len(deleted), 'bo_qua': skipped}
    if ma:
        AUDIT_LOG.write(session, user, 'xoa_anh_ban_giao', 'dia_ban', db_id, after={**summary, 'thang': HANDOVER_MONTH, 'ma': ma}, locality_id=db_id)
    return summary, deleted
