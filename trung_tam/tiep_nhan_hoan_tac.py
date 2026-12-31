"""Lịch sử thao tác và Hoàn tác ở trang Tiếp nhận (CN-11, 29/11/2026 — docs/ke-hoach-cai-thien.md).

Lịch sử: các dòng nhat_ky của hồ sơ (doi_tuong 'tn_ho_so'), gộp theo lượt (một lần ghi — trung_tam/lich_su.py), mới nhất trước; lượt xem
ảnh không tính. Bản Python và cửa Rust ghi cùng các dòng đó nên khung Lịch sử đủ thao tác dù tuyến nào chạy.

Hoàn tác: trả hồ sơ về đúng như trước thao tác GẦN NHẤT của người (lượt mới nhất có người làm, chưa hoàn tác, không phải chính một lần
hoàn tác) — bấm tiếp thì lùi tiếp từng thao tác. Hàng trước / sau lấy ở bảng tn_lich_su do trigger của CSDL ghi (migration
c5e1a9d3f7b2) nên đúng với mọi đường sửa. Việc nền của máy chủ (tự dò thẻ GT, tự đọc mã bìa) không phải "thao tác gần nhất" nhưng vẫn
được tính khi so: ô / trang thao tác đó đổi mà nay khác (đã đổi tiếp) → 409 da_doi_sau, không ghi gì.

Không hoàn tác: hồ sơ Đã chuyển vào OCR (Thu hồi nếu cần sửa), hồ sơ đã dọn ảnh, lần Chuyển vào OCR, Thu hồi (kể cả lần điện thoại tự
thu hồi khi gửi thêm trang), tạo hồ sơ, dọn ảnh, thao tác làm trước khi có bảng tn_lich_su; trang đã xóa mà ảnh không còn trong kho tệp.
Hoàn tác lần Hủy: như Hủy, chỉ người gửi + quản trị viên. Trang bị bỏ — vì hoàn tác hay xóa thường — giữ khóa `op` đã dùng
(trang_da_bo): điện thoại mất phản hồi rồi gửi lại cùng op (hàng đợi gửi lại tới 24 giờ) thì trang không hiện lại. Chính lần hoàn tác vào nhật ký ('hoan_tac', sau.luot = lượt đã trả), nguồn
'khoi_phuc'."""

from datetime import datetime

from sqlalchemy import func, select, text

from trung_tam import lich_su as HISTORY
from trung_tam import nhat_ky as AUDIT_LOG
from trung_tam import mo_hinh as MODELS
from trung_tam import nhat_ky_xem as AUDIT_VIEW
from trung_tam import tiep_nhan as INTAKE
from trung_tam.loi import ApiError

UNDOABLE = ('them_trang', 'xoa_trang', 'xoay_trang', 'sua_trang', 'doi_nhom', 'nan_trang', 'sua_ma', 'doi_thon', 'chep_gt', 'mo_lai',
                 'hoan_tat', 'huy')
AUTOMATIC = ('tu_do_gt', 'goi_y_ma')               # việc nền của máy chủ: hiện trong lịch sử, không phải thao tác để hoàn tác
SKIPPED = ('xem_giay_to',)
ROW_LIMIT = 400                                    # số dòng nhật ký mới nhất của hồ sơ đọc cho khung Lịch sử
RECORD_COLUMNS = ('thon', 'ma', 'khoa_ma', 'ma_nguon', 'can_kiem', 'ly_do_kiem', 'trang_thai', 'mo_lai', 'hoan_tat_luc', 'gt_chep_tu')
PAGE_COLUMNS = ('loai', 'stt', 'tep_id', 'rong', 'cao', 'xoay', 'goc', 'canh_bao', 'op')
TIME_COLUMNS = ('hoan_tat_luc', 'tao_luc')
OWN_NAMES = {'them': 'Tạo hồ sơ'}
NOT_ALLOWED = {
    'them': 'Tạo hồ sơ không hoàn tác được — bấm Hủy hồ sơ nếu không cần.',
    'chuyen': 'Lần Chuyển vào OCR không hoàn tác được.',
    'thu_hoi': 'Thu hồi không hoàn tác được — bấm Chuyển vào OCR để chuyển lại.',
}
MOVED_MESSAGE = 'Hồ sơ đã chuyển vào OCR — không hoàn tác được (Thu hồi nếu cần sửa).'
CLEANED_MESSAGE = 'Ảnh của hồ sơ đã được dọn — không hoàn tác được.'
OLD_MESSAGE = 'Thao tác này làm trước khi có Hoàn tác — không hoàn tác được.'
NONE_MESSAGE = 'Chưa có thao tác nào để hoàn tác.'
PAGE_ACTIONS = {'doi_loai': 'đổi GCN ↔ GT', 'len': 'lên một chỗ', 'xuong': 'xuống một chỗ'}


def name(action):
    return OWN_NAMES.get(action) or AUDIT_VIEW.ACTION_NAME.get(action, action)


def _groups(session, record):
    """Các lượt của hồ sơ, mới nhất trước: [{luot, dong: [NhatKy cũ → mới]}]."""
    Log = MODELS.AuditLog
    rows = session.execute(select(Log).where(Log.doi_tuong == INTAKE.OBJECT, Log.doi_tuong_id == str(record.id), Log.hanh_dong.not_in(SKIPPED))
                       .order_by(Log.id.desc()).limit(ROW_LIMIT)).scalars().all()
    groups, by_turn = [], {}
    for row in rows:
        if row.luot not in by_turn:
            by_turn[row.luot] = {'luot': row.luot, 'dong': []}
            groups.append(by_turn[row.luot])
        by_turn[row.luot]['dong'].insert(0, row)
    return groups


def _undone(groups):
    return {row.sau.get('luot') for group in groups for row in group['dong'] if row.hanh_dong == 'hoan_tac' and isinstance(row.sau, dict)}


def _latest(groups):
    """Lượt sẽ được hoàn tác: mới nhất có người làm, không phải lần hoàn tác, chưa bị hoàn tác — None khi không có."""
    undone = _undone(groups)
    for group in groups:
        actions = [row.hanh_dong for row in group['dong']]
        if 'hoan_tac' in actions or group['luot'] in undone:
            continue
        if all(row.nguoi_dung_id is None for row in group['dong']) or all(item in AUTOMATIC for item in actions):
            continue
        return group
    return None


def _reason(session, actor, record, group):
    """Chữ vì sao lượt g không hoàn tác được — '' khi được."""
    if group is None:
        return NONE_MESSAGE
    if record.trang_thai == 'da_chuyen':
        return MOVED_MESSAGE
    if (record.chuyen or {}).get('don_anh'):
        return CLEANED_MESSAGE
    for row in group['dong']:
        if row.hanh_dong not in UNDOABLE and row.hanh_dong not in AUTOMATIC:
            return NOT_ALLOWED.get(row.hanh_dong) or f'{name(row.hanh_dong)} không hoàn tác được.'
    if any(row.hanh_dong == 'huy' for row in group['dong']) and not INTAKE.deletable(actor, record):
        return 'Chỉ người gửi hồ sơ này hoặc quản trị viên mới hoàn tác lần hủy được.'
    History = MODELS.IntakeHistory
    if not session.execute(select(func.count()).where(History.ho_so_id == record.id, History.luot == group['luot'])).scalar():
        return OLD_MESSAGE
    return ''


def _detail(row, page_labels):
    before = row.truoc if isinstance(row.truoc, dict) else {}
    after = row.sau if isinstance(row.sau, dict) else {}
    page_label = page_labels.get(after.get('trang', before.get('trang')), '')
    action = row.hanh_dong
    if action == 'them':
        return after.get('thon') or ''
    if action == 'them_trang':
        return ' '.join(item for item in (f"{after.get('loai', '')} {after.get('stt', '')}".strip(), '(thay trang cũ)' if after.get('thay') else '',
                                    '— từ file' if after.get('may_tinh') else '') if item)
    if action == 'xoa_trang':
        return f"{before.get('loai', '')} {before.get('stt', '')}".strip()
    if action == 'xoay_trang':
        return ' · '.join(item for item in (page_label, f"{after.get('xoay', 0)}°") if item)
    if action == 'sua_trang':
        return ' · '.join(item for item in (page_label, PAGE_ACTIONS.get(after.get('viec'), '')) if item)
    if action == 'nan_trang':
        return ' · '.join(item for item in (page_label, 'lấy lại ảnh gốc' if after.get('goc') is None else '') if item)
    if action == 'sua_ma':
        return f"{before.get('ma') or '(trống)'} → {after.get('ma') or ''}"
    if action == 'doi_thon':
        return f"{before.get('thon') or ''} → {after.get('thon') or ''}"
    if action == 'chep_gt':
        return f"{after.get('so_trang', 0)} trang GT"
    if action == 'chuyen':
        return after.get('ly_do') or INTAKE.STATUS_NAME.get(after.get('trang_thai'), '')
    if action == 'goi_y_ma':
        return after.get('ma') or ''
    if action == 'hoan_tac':
        return ', '.join(name(item) for item in after.get('viec') or ())
    return ''


def dossier_history(session, actor, record):
    """GET /tiep-nhan/{id}/lich-su → {thao_tac: [{luot, luc (giờ VN), ai, tu_dong, viec: [{hanh_dong, ten, chi_tiet}], da_hoan_tac,
    hoan_tac_duoc}], hoan_tac: {luot, ten} | null, ly_do}: `hoan_tac` là thao tác nút Hoàn tác sẽ trả; null thì `ly_do` nói vì sao."""
    groups = _groups(session, record)
    group = _latest(groups)
    reason = _reason(session, actor, record, group)
    undone = _undone(groups)
    page_labels = {before.id: f'{before.loai} {before.stt}' for before in INTAKE.pages(session, [record.id])[record.id]}
    user_ids = {row.nguoi_dung_id for item in groups for row in item['dong']} - {None}
    user_names = {user.id: user.ho_ten.strip() or user.email.split('@')[0]
              for user in session.execute(select(MODELS.User).where(MODELS.User.id.in_(user_ids))).scalars()} if user_ids else {}
    allowed = group is not None and not reason
    out = []
    for item in groups:
        last = item['dong'][-1]
        actor_id = next((row.nguoi_dung_id for row in item['dong'] if row.nguoi_dung_id is not None), None)
        out.append({'luot': item['luot'], 'luc': last.luc.astimezone(INTAKE.VN_TIME).isoformat(timespec='seconds'),
                   'ai': user_names.get(actor_id, '') if actor_id is not None else '', 'tu_dong': actor_id is None,
                   'viec': [{'hanh_dong': row.hanh_dong, 'ten': name(row.hanh_dong), 'chi_tiet': _detail(row, page_labels)} for row in item['dong']],
                   'da_hoan_tac': item['luot'] in undone, 'hoan_tac_duoc': allowed and item is group})
    return {'thao_tac': out, 'hoan_tac': {'luot': group['luot'], 'ten': ', '.join(name(row.hanh_dong) for row in group['dong'])} if allowed else None,
            'ly_do': '' if allowed else reason}


# ------------------------------------------------------------------------------------------------------------ hoàn tác
def removed_page(session, record_id, op):
    """Trang mang khóa `op` của hồ sơ đã bị bỏ (Xóa trang, chụp lại / Thay bằng file, Hoàn tác lần thêm, Dọn ảnh cũ — mọi đường xóa, cả
    cửa Rust, vì trigger ghi tn_lich_su) → bản dựng lại từ dòng xóa mới nhất (không thêm vào phiên CSDL) để nhan_trang trả như trang
    đã có; không thì None. Trang xóa trước khi có tn_lich_su (29/11/2026) không có dấu."""
    History = MODELS.IntakeHistory
    old = session.execute(select(History.truoc).where(History.ho_so_id == record_id, History.bang == 'tn_trang', History.viec == 'xoa', History.truoc['op'].astext == op)
                       .order_by(History.id.desc()).limit(1)).scalar()
    if old is None:
        return None
    return MODELS.IntakePage(id=old['id'], ho_so_id=record_id, op=op, tao_luc=_value('tao_luc', old.get('tao_luc')),
                     **{col: old.get(col) for col in PAGE_COLUMNS if col != 'op'})


def _changed():
    return ApiError(409, 'da_doi_sau', 'Hồ sơ đã đổi sau thao tác này — không hoàn tác được.')


_CURRENT_SQL = {
    'tn_ho_so': text("SELECT to_jsonb(t) - 'chuyen' - 'ma_ung_vien' FROM tn_ho_so t WHERE id = :id"),
    'tn_trang': text("SELECT to_jsonb(t) - 'chuyen' - 'ma_ung_vien' FROM tn_trang t WHERE id = :id"),
}


def _current(session, table, row_id):
    """Hàng đang có, cùng dạng với tn_lich_su (to_jsonb) — None khi không còn."""
    sql = _CURRENT_SQL[table]   # tên bảng không bind được: chỉ 2 câu hằng dựng sẵn, bang lạ → KeyError
    return session.execute(sql, {'id': row_id}).scalar()


def _value(column, value):
    return datetime.fromisoformat(value) if column in TIME_COLUMNS and isinstance(value, str) else value


def _restore_columns(obj, columns, item, current):
    """Ô lượt đó đổi: nay phải còn đúng giá trị sau lượt (không thì 409) → đặt lại giá trị trước lượt."""
    for col in columns:
        old, new = (item.truoc or {}).get(col), (item.sau or {}).get(col)
        if _value(col, old) == _value(col, new):
            continue
        if _value(col, current.get(col)) != _value(col, new):
            raise _changed()
        setattr(obj, col, _value(col, old))


def _restore(session, store, record, item):
    """Trả một dòng tn_lich_su của lượt (gọi từ dòng mới nhất về cũ nhất)."""
    session.flush()
    current = _current(session, item.bang, item.ban_ghi_id)
    if item.bang == 'tn_ho_so':
        if item.ban_ghi_id == record.id and item.viec == 'sua':
            _restore_columns(record, RECORD_COLUMNS, item, current or {})
        return
    if item.viec == 'them':                                   # trang lượt đó thêm → bỏ
        if current is None or current.get('ho_so_id') != record.id:
            raise _changed()
        session.delete(session.get(MODELS.IntakePage, item.ban_ghi_id))
    elif item.viec == 'xoa':                                  # trang lượt đó xóa / thay → thêm lại đúng như cũ (cùng id, ảnh, xoay, góc)
        old = item.truoc or {}
        if current is not None or old.get('ho_so_id') != record.id:
            raise _changed()
        file_row = session.get(MODELS.FileRecord, old.get('tep_id'))
        if file_row is None or store is None or not store.has_file(file_row.sha256):
            raise ApiError(409, 'mat_anh', 'Ảnh của trang đã xóa không còn trong kho tệp — không hoàn tác được.')
        op = old.get('op')
        if op and session.execute(select(MODELS.IntakePage.id).where(MODELS.IntakePage.ho_so_id == record.id, MODELS.IntakePage.op == op)).first():
            op = None
        session.add(MODELS.IntakePage(id=old['id'], ho_so_id=record.id, op=op, tao_luc=_value('tao_luc', old.get('tao_luc')),
                            **{col: old.get(col) for col in PAGE_COLUMNS if col != 'op'}))
    else:
        if current is None or current.get('ho_so_id') != record.id:
            raise _changed()
        _restore_columns(session.get(MODELS.IntakePage, item.ban_ghi_id), PAGE_COLUMNS, item, current)


def undo(session, actor, store, record, turn):
    """POST /tiep-nhan/{id}/hoan-tac {luot} (h đã khóa hàng): luot phải đúng thao tác nút Hoàn tác đang chỉ — có thao tác mới hơn thì 409
    da_co_thao_tac_moi. → True khi bìa đổi (tuyến hẹn đọc lại mã bìa)."""
    groups = _groups(session, record)
    group = _latest(groups)
    if group is None or group['luot'] != turn:
        raise ApiError(409, 'da_co_thao_tac_moi', 'Hồ sơ vừa có thao tác mới hơn — xem lại lịch sử rồi hoàn tác.')
    actions = [row.hanh_dong for row in group['dong']]
    if 'huy' in actions:
        INTAKE.check_delete(actor, record, 'hoàn tác lần hủy')
    if reason := _reason(session, actor, record, group):
        raise ApiError(409, 'khong_hoan_tac_duoc', reason)
    HISTORY.set(session, source='khoi_phuc')
    cover_before = INTAKE._cover_image(session, record.id)
    History = MODELS.IntakeHistory
    for item in session.execute(select(History).where(History.ho_so_id == record.id, History.luot == turn).order_by(History.id.desc())).scalars().all():
        _restore(session, store, record, item)
    cover_changed = INTAKE._after_cover_change(session, record, cover_before)
    INTAKE._edit(record)
    AUDIT_LOG.write(session, actor, 'hoan_tac', INTAKE.OBJECT, record.id, after={'luot': turn, 'viec': [item for item in actions if item not in AUTOMATIC]},
                locality_id=record.dia_ban_id)
    INTAKE.emit(session, 'sua', record)
    return cover_changed
