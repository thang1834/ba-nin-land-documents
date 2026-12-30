"""Trang Quản trị → Bộ bản đồ trên máy chủ trung tâm (18/11/2026, người dùng chốt "làm theo đề xuất": app Windows / bản web làm được như
bản trên máy) — phần không dính FastAPI của routers/quan_tri_ban_do.py. Làm như /api/quan-tri-ban-do/… của máy chủ giao diện trên máy
(ui/api/routers/quan_tri_ban_do.py, core/ban_do.py) nhưng trên CSDL + cây tệp của địa bàn:

- bộ = bảng bo_ban_do (thay ban_do/bo_ban_do.json): Thêm (mã tự sinh từ tên bằng chính core.ban_do.ma_bo_tu_ten, bộ đầu tiên thành bộ
  chính), Sửa tên / màu / xã cũ, Đặt bộ chính, Bỏ;
- file .dgn = cây tệp `dau_vao/ban_do/<bộ>/` (đưa lên bằng PUT /ban-do/dgn của routers/tho.py), tờ đã đọc = to_ban_do; trạng thái từng
  file (Đã đọc / Chưa đọc / Cần đọc lại / Lỗi) và tờ không rõ nguồn tính bằng CHÍNH luật của máy (kho.to_ban_do.sort_dgn) từ nguồn ghi ở
  to_ban_do.goc — so sha256 .dgn lúc đọc với tệp đang có trên máy chủ;
- đọc = việc `doc_ban_do` ở máy thợ (MicroStation — may_tho.xep_doc_ban_do), không phải bộ chạy của máy; đang có việc đọc bản đồ chờ /
  đang chạy ở địa bàn → 423 cho mọi lệnh đổi bộ / đọc (như can_khong_doc của máy).

Khác máy: Bỏ bộ là cất MỀM — bộ không còn hiện (bo_ban_do.bo_luc), tờ giữ nguyên trong CSDL, .dgn (và JSON tờ máy thợ đẩy về) dời trong
cây tệp sang `dau_vao/ban_do/_cu_<giờ>/<bộ>/` (`ban_do/_cu_<giờ>/<bộ>/`) — không xóa gì; máy xóa thư mục tờ đã đọc. Không có bố cục phẳng
cũ (chuyện thư mục trên máy). Tờ đẩy lên từ máy quản trị trước 18/11/2026 chưa có nguồn (goc NULL): không tính cho file nào, không bị coi
là không rõ nguồn. Mọi lệnh ghi khóa theo địa bàn (khóa tư vấn trong giao dịch) và ghi nhật ký + sự kiện 'ban_do' (ban_do.bao_doi); bộ vừa thêm / sửa /
đặt chính / bỏ mang dấu bo_ban_do.sua_web_luc — lượt day_len của máy quản trị không xóa / không đè bộ đó (ban_do.ap_bo)."""

import re
from datetime import datetime, timedelta, timezone
from pathlib import PurePosixPath

from sqlalchemy import delete, func, select, text, update

from trung_tam import ban_do as BDT
from trung_tam import mo_hinh as M
from trung_tam import tep_dia_ban as TDB
from trung_tam import viec as V
from trung_tam.loi import DATA_CHANGED, INVALID_DATA, ApiError

VN_TIME = timezone(timedelta(hours=7))
COLOR_RE = re.compile(r'^#[0-9a-fA-F]{6}$')
DGN = 'dau_vao/ban_do/'
MAP_PREFIX = 'ban_do/'
MESSAGE_IN_PROGRESS_READ = 'Đang đọc bản đồ ở máy thợ — chờ xong (hoặc Hủy việc ở bảng Việc đọc bản đồ) rồi làm lại.'


def wrong(field, message):
    return ApiError(422, INVALID_DATA, message, truong=field)


def key(session, db_id):
    """Mọi thao tác đổi bộ / file / đọc trên một địa bàn lần lượt (như _khoa_bo của máy): Bỏ bộ chạy song song Đọc không làm bộ vừa bỏ
    sống lại."""
    session.execute(text('SELECT pg_advisory_xact_lock(hashtext(:k))'), {'k': f'ban_do:bo:{db_id}'})


def open_read_job(session, db_id):
    """Việc đọc bản đồ đang chờ / đang chạy của địa bàn (mới nhất trước)."""
    return session.execute(select(M.Job).where(M.Job.dia_ban_id == db_id, M.Job.loai == 'doc_ban_do', M.Job.trang_thai.in_(V.OPEN))
                         .order_by(M.Job.id.desc())).scalars().all()


def need_no_read(session, db_id):
    if open_read_job(session, db_id):
        raise ApiError(423, 'dang_chay_viec', MESSAGE_IN_PROGRESS_READ)


def _sets(session, db_id, key_row=False):
    message = select(M.MapSet).where(M.MapSet.dia_ban_id == db_id, M.MapSet.bo_luc.is_(None)).order_by(M.MapSet.thu_tu, M.MapSet.id)
    return session.execute(message.with_for_update() if key_row else message).scalars().all()


def _set(items, ma):
    """Bộ đang dùng có mã `ma` (mã gửi từ trình duyệt đối chiếu danh sách trước khi ghép đường dẫn) — không có → 422."""
    ma = str(ma or '').strip()
    for b in items:
        if b.ma == ma:
            return b
    raise wrong('ma', 'Không có bộ này — tải lại trang.')


# ------------------------------------------------------------------------------------------------------------ file .dgn
def _kb(n):
    return f'{n / 1048576:.1f} MB' if n >= 1048576 else f'{n / 1024:.0f} KB'


def set_dgn(session, db_id, ma):
    """{tên file: dòng cây tệp} — .dgn nằm thẳng trong dau_vao/ban_do/<bộ>/ (không tính thư mục con)."""
    root = f'{DGN}{ma}/'
    return {d[len(root):]: r for d, r in TDB.read(session, db_id, root).items() if d.lower().endswith('.dgn') and '/' not in d[len(root):]}


def dgn_count(session, db):
    """Cột File .dgn của bảng bộ: {mã bộ: số file .dgn trên máy chủ}."""
    file = TDB.read(session, db.id, DGN)
    out = {}
    for b in _sets(session, db.id):
        root = f'{DGN}{b.ma}/'
        out[b.ma] = sum(1 for d in file if d.startswith(root) and d.lower().endswith('.dgn') and '/' not in d[len(root):])
    return out


def dgn_list(session, db_id, b):
    """(file, tờ không rõ nguồn) của bộ như core.ban_do.danh_sach_dgn — luật trạng thái của máy (kho.to_ban_do.sort_dgn): sha256 của .dgn
    đang có trên máy chủ so với sha_nguon tờ ghi lúc đọc; tờ không ghi sha thì so giờ."""
    BDT.error()
    from kho import to_ban_do as tb
    by_source = {}
    for sheet_count, parcel_number, root in session.execute(select(M.MapSheet.so_to, M.MapSheet.so_thua, M.MapSheet.goc).where(M.MapSheet.bo_id == b.id)):
        if root is None:                       # tờ đẩy lên trước khi có cột nguồn: không biết .dgn nào
            continue
        by_source.setdefault(root.get('nguon') or '', []).append({'to': str(sheet_count), 'xuat_luc': root.get('xuat_luc') or '',
                                                                  'loi': root.get('loi') or '', 'so_thua': parcel_number,
                                                                  'sha': root.get('sha_nguon') or ''})
    files = []
    for name, r in sorted(set_dgn(session, db_id, b.ma).items(), key=lambda x: x[0].lower()):
        edit_time = datetime.fromisoformat(r['sua_luc']).astimezone(VN_TIME).replace(tzinfo=None)
        files.append((name, r['co'], edit_time, r['sha256']))
    return tb.sort_dgn(files, by_source)


def file_table(session, db, ma):
    """Như GET /api/quan-tri-ban-do/bo/file của máy: bảng file .dgn (cột đã định dạng), file cần đọc, tờ không rõ nguồn."""
    BDT.error()
    from kho.to_ban_do import READABLE_EXTENSIONS
    b = _set(_sets(session, db.id), ma)
    items, no_clear = dgn_list(session, db.id, b)
    in_progress = {}                                 # việc đọc đang mở của bộ: file của nó hiện "Đang đọc…" (dgn rỗng = mọi file)
    for v in open_read_job(session, db.id):
        if (v.tham_so or {}).get('bo') == b.ma:
            in_progress = {'tat_ca': True} if not v.tham_so.get('dgn') else {**in_progress, **{PurePosixPath(d).name: True for d in v.tham_so['dgn']}}
            if in_progress.get('tat_ca'):
                break
    row = [{'ten': f['ten'], 'trang_thai': 'Đang đọc…' if in_progress.get('tat_ca') or f['ten'] in in_progress else f['trang_thai'],
             'to': ', '.join(f['to']) if len(f['to']) <= 8 else f'{len(f["to"])} tờ: ' + ', '.join(f['to'][:6]) + ' …',
             'so_to': len(f['to']), 'thua': f['so_thua'] or None,
             'doc_luc': f['doc_luc'].replace('T', ' ')[:16] if f['doc_luc'] else '', 'dung_luong': _kb(f['kich_thuoc']),
             'sua_luc': f['sua_luc'].strftime('%Y-%m-%d %H:%M'), 'loi': '; '.join(f['loi'])} for f in items]
    return {'ma': b.ma, 'ten': b.name, 'file': row, 'can_doc': [f['ten'] for f in items if f['trang_thai'] in READABLE_EXTENSIONS],
            'khong_ro': [{'to': str(t['to']), 'nguon': t['nguon'] or '?'} for t in no_clear], 'thu_muc': ''}


# ------------------------------------------------------------------------------------------------------------ bộ: thêm / sửa / chính / bỏ
def _check_sample(sample):
    if sample and not COLOR_RE.match(sample):
        raise wrong('mau', 'Màu phải dạng #rrggbb.')
    return sample


def _name(cfg, name, items, tru=None):
    """Tên gọn (NFC, một khoảng trắng); không có chữ / số hoặc trùng tên bộ khác (so như config.normalize_tdp) → 422 — như máy."""
    name = ' '.join(cfg.nfc(str(name or '')).split())
    if not re.search(r'\w', name):
        raise wrong('ten', 'Tên bộ phải có ít nhất một chữ hoặc số')
    if any(b is not tru and cfg.normalize_tdp(b.name) == cfg.normalize_tdp(name) for b in items):
        raise wrong('ten', f'Đã có bộ tên "{name}"')
    return name


def _snapshot(b):
    return {'ma': b.ma, 'ten': b.name, 'mau': b.mau, 'xa_cu': b.xa_cu, 'chinh': b.chinh}


def create_set(session, user, db, name, sample=''):
    """＋ Thêm bộ: mã từ tên (core.ban_do.ma_bo_tu_ten — trùng mã bộ đang dùng thì _2, _3); bộ đầu tiên thành bộ chính. → mã."""
    BD, cfg, _ = BDT.error()
    _check_sample(sample)
    key(session, db.id)
    need_no_read(session, db.id)
    items = _sets(session, db.id, key_row=True)
    name = _name(cfg, name, items)
    try:
        ma = BD.set_code_from_name(name, {b.ma for b in items})
    except ValueError as e:
        raise wrong('ten', str(e)) from None
    b = M.MapSet(dia_ban_id=db.id, ma=ma, ten=name, mau=sample or cfg.MAP_SET_COLORS[len(items) % len(cfg.MAP_SET_COLORS)],
                  thu_tu=max([x.thu_tu for x in items], default=-1) + 1, chinh=not any(x.chinh for x in items), sua_web_luc=func.now())
    session.add(b)
    session.flush()
    BDT.notify_change(session, user, db, 'them_bo', {'bo': _snapshot(b)})
    return ma


def edit_set(session, user, db, ma, name=None, sample=None, commune_old=None):
    """Lưu tên / màu / xã cũ (None = giữ; xa_cu '' = không thuộc xã cũ nào; xã cũ phải có trong bảng quy đổi tờ của địa bàn)."""
    _, cfg, _ = BDT.error()
    _check_sample(sample)
    if commune_old:
        commune_old = BDT.inside(cfg.nfc(commune_old), [m['ten'] for m in (BDT.convert(db) or {}).get('xa_cu', ())], 'xa_cu')
    key(session, db.id)
    need_no_read(session, db.id)
    items = _sets(session, db.id, key_row=True)
    b = _set(items, ma)
    before = _snapshot(b)
    if name is not None:
        b.name = _name(cfg, name, items, tru=b)
    if sample:
        b.mau = sample
    if commune_old is not None:
        b.xa_cu = cfg.nfc(commune_old)
    if _snapshot(b) != before:
        b.sua_luc = b.sua_web_luc = func.now()
        session.flush()
        BDT.notify_change(session, user, db, 'sua_bo', {'truoc': before, 'bo': _snapshot(b)})
    return b.ma


def set_primary_set(session, user, db, ma):
    key(session, db.id)
    need_no_read(session, db.id)
    items = _sets(session, db.id, key_row=True)
    b = _set(items, ma)
    if not b.chinh:
        old = next((x.ma for x in items if x.chinh), None)
        for x in items:
            x.chinh = x is b
        b.sua_web_luc = func.now()            # lượt day_len sau giữ bộ chính đặt ở đây (ban_do.ap_bo)
        session.flush()
        BDT.notify_change(session, user, db, 'bo_chinh', {'truoc': old, 'chinh': b.ma})
    return b.ma


def _change_prefix(session, db_id, old, new):
    """Dời mọi file của cây tệp dưới `cu` sang `moi` (đổi đường dẫn — tệp trong kho giữ nguyên) → số file."""
    r = session.execute(update(M.LocalityFile).where(M.LocalityFile.dia_ban_id == db_id, M.LocalityFile.duong.startswith(old, autoescape=True))
                      .values(duong=func.concat(new, func.substr(M.LocalityFile.duong, len(old) + 1)), phien_ban=M.LocalityFile.phien_ban + 1,
                              sua_luc=func.now()).execution_options(synchronize_session=False))
    return r.rowcount or 0


def remove_set(session, user, db, ma):
    """Bỏ bộ — cất mềm: bộ không còn hiện (bo_luc), tờ giữ trong CSDL; .dgn dời sang dau_vao/ban_do/_cu_<giờ>/<bộ>/, JSON tờ máy thợ đẩy
    về sang ban_do/_cu_<giờ>/<bộ>/ (bộ mới cùng tên không kéo nhầm). Bộ chính khi còn bộ khác → 422 (đặt bộ khác làm bộ chính trước).
    → mã bộ chính sau khi bỏ."""
    key(session, db.id)
    need_no_read(session, db.id)
    items = _sets(session, db.id, key_row=True)
    b = _set(items, ma)
    if b.chinh and len(items) > 1:
        raise wrong('ma', 'Đang là bộ chính: chọn bộ khác làm bộ chính rồi mới bỏ.')
    old = f'_cu_{datetime.now(VN_TIME):%Y%m%d_%H%M%S}'
    dgn_count_value = _change_prefix(session, db.id, f'{DGN}{b.ma}/', f'{DGN}{old}/{b.ma}/')
    so_json = _change_prefix(session, db.id, f'{MAP_PREFIX}{b.ma}/', f'{MAP_PREFIX}{old}/{b.ma}/')
    sheet_count = session.execute(select(func.count()).select_from(M.MapSheet).where(M.MapSheet.bo_id == b.id)).scalar_one()
    b.bo_luc, b.chinh, b.sua_luc, b.sua_web_luc = func.now(), False, func.now(), func.now()
    session.flush()
    BDT.notify_change(session, user, db, 'bo_bo', {'bo': _snapshot(b), 'so_to': sheet_count, 'so_dgn': dgn_count_value, 'so_json': so_json, 'cat_vao': f'{DGN}{old}/{b.ma}/'})
    return next((x.ma for x in items if x is not b and x.chinh), None)


# ------------------------------------------------------------------------------------------------------------ đọc (việc ở máy thợ)
def _sheet_count(s):
    s = str(s or '').strip()
    if s and not (s.isdigit() and int(s) > 0):
        raise wrong('so_to', 'Số tờ phải là số nguyên (ví dụ 85) hoặc để trống.')
    return s


def read(session, user, db, ma, type, name=(), sheet_count=''):
    """Đọc N file cần đọc / Đọc lại N file đã chọn [thành tờ N] / Đọc lại tất cả — như POST /api/quan-tri-ban-do/doc của máy, nhưng
    xếp việc `doc_ban_do` cho máy thợ (luôn đọc đè như --ghi-de --doc-lai của máy). Số tờ chỉ khi chọn đúng một file chưa đọc ra nhiều
    tờ. → (Viec, số tờ đã dùng)."""
    BDT.error()
    from kho.to_ban_do import READABLE_EXTENSIONS

    from trung_tam import may_tho as MT
    sheet_count = _sheet_count(sheet_count)
    key(session, db.id)
    need_no_read(session, db.id)
    b = _set(_sets(session, db.id), ma)
    items, _ = dgn_list(session, db.id, b)
    if type == 'can_doc':
        choose, sheet_count = [f['ten'] for f in items if f['trang_thai'] in READABLE_EXTENSIONS], ''
        if not choose:
            raise ApiError(422, 'khong_co_file', 'Không có file nào cần đọc.')
    elif type == 'chon':
        if not name:
            raise wrong('ten', 'Chưa chọn file nào.')
        has = {f['ten']: f for f in items}
        choose = list(dict.fromkeys(BDT.inside(t, has, 'ten', 'File này không còn trên máy chủ — tải lại trang.') for t in name))
        if len(choose) != 1 or len(has[choose[0]]['to']) > 1:
            sheet_count = ''                        # nhiều file / file tổng nhiều tờ: không nhận số tờ (--to tắt tách khung tờ)
    elif type == 'tat_ca':
        choose, sheet_count = [], ''
        if not items:
            raise ApiError(422, 'khong_co_file', f'Bộ "{b.name}" chưa có file .dgn nào.')
    else:
        raise wrong('kieu', 'Kiểu đọc không hợp lệ.')
    v = MT.queue_read_map(session, user, db, b.ma, [f'{DGN}{b.ma}/{t}' for t in choose], overwrite=True, sheet_count=sheet_count)
    return v, sheet_count


# ------------------------------------------------------------------------------------------------------------ tờ không rõ nguồn
def delete_unknown(session, user, db, ma, already_replace):
    """Xóa hẳn tờ không rõ nguồn của bộ (tính lại lúc bấm; khác số trình duyệt thấy → 409, không xóa gì) — dòng to_ban_do + JSON tờ máy
    thợ đẩy về trong cây tệp (ban_do/<bộ>/<tờ>.json; tệp trong kho giữ). Không đụng .dgn. → [tờ đã xóa]."""
    key(session, db.id)
    need_no_read(session, db.id)
    b = _set(_sets(session, db.id), ma)
    _, no_clear = dgn_list(session, db.id, b)
    if len(no_clear) != int(already_replace):
        raise ApiError(409, DATA_CHANGED, f'Danh sách tờ không rõ nguồn vừa đổi: lúc bấm thấy {already_replace} tờ, giờ là {len(no_clear)} tờ — '
                     'chưa xóa gì; xem lại danh sách rồi bấm Xóa hẳn lần nữa.', so_moi=len(no_clear))
    sheet = [str(t['to']) for t in no_clear]
    if sheet:
        session.execute(delete(M.MapSheet).where(M.MapSheet.bo_id == b.id, M.MapSheet.so_to.in_(sheet)))
        TDB.delete_files(session, db.id, [f'{MAP_PREFIX}{b.ma}/{t}.json' for t in sheet] + [f'{MAP_PREFIX}{b.ma}/raw/{t}.raw.json' for t in sheet])
        BDT.notify_change(session, user, db, 'xoa_to_khong_ro', {'bo': b.ma, 'to': sheet})
    return sheet
