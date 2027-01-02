"""Bản đồ trong CSDL (GĐ4) — phần không dính FastAPI: bộ, tờ (JSON gọn nén gzip), kết quả Bước 1 + quy chủ để ghép, các lượt đọc của
trang Bản đồ (tổng quan, một tờ, nhiều tờ, Cần quy chủ, tìm theo tên) và phần ghi CSDL khi máy quản trị đẩy bản đồ lên.

Quy tắc không viết lại: trạng thái / màu, ghép Bước 1 + quy chủ, ghép hai bộ, GeoJSON (đủ / gọn), cách xem tờ 2 cấp, Cần quy chủ, tìm theo
tên chủ, nhãn tờ đều gọi ui/core/ban_do.py như máy chủ giao diện trên máy (ui/api/routers/ban_do.py). Dữ liệu ghép là của chế độ máy:
Bước 1 phủ nhật ký quy chủ (BD.overlay_journal), thửa đã sửa trên bản đồ lấy từ nhật ký (BD.updates_from_journal).

Thôn / TDP (16/11/2026): mỗi lượt đọc nhận `tdp` — một TDP có phiên Bước 1 riêng (cột phan_loai_thua.tdp, như paths.filter_tdp của máy:
TDP không có phiên riêng thì không lọc được), '' = cả xã. Thửa TDP khác tô xám, Cần quy chủ chỉ trong TDP, thửa có ở hai TDP lấy bản của
TDP đang chọn — đúng như máy (BD.merge_step1_by_tdp, BD.merge_parcels, BD.owner_assignment_list với tdp_chon).

Quy chủ trên máy chủ (16/11/2026): thẻ thửa sửa Tên chủ / Ghi chú như tab Quy chủ của máy (ui/api/routers/ban_do.py — chỉ ô đổi so với
lúc mở thẻ; ô người khác vừa sửa → 409, không đè). Ghi vào bảng quy_chu_sua (một dòng mỗi thửa, khóa tư vấn theo thửa trong giao dịch),
tách khỏi quy_chu_thua mà day_len thay cả bảng. Dữ liệu ghép phủ hai nguồn theo TỪNG CỘT, lúc sửa mới hơn thắng (ghep_quy_chu).
Thửa không có trong danh sách phân loại (18/11/2026) cũng quy chủ được — tên chỉ để nhận diện: giá trị mang 'Sheet' = NGOAI_DS (như
dòng nhật ký của máy — quy_chu.NGOAI_DS), ghep_quy_chu bỏ, chỉ bản đồ đọc (ghep_quy_chu(…, ngoai=True) → BD.machine_updates).

Đọc DGN vẫn ở máy quản trị (cần MicroStation): lệnh day_len đọc tờ JSON đã đọc, bỏ khóa trang không dùng (to_gon), nén, chỉ tải tờ có
sha256 khác. Nhớ đệm trong tiến trình (mỗi tiến trình một bản — đệm đọc thuần, mốc hỏi lại CSDL mỗi lượt: tiến trình khác ghi thì lượt
sau dựng lại, không đọc bản cũ — docs/may-chu-trung-tam.md mục 11): JSON tờ theo (id, sha256); dữ liệu ghép theo (địa bàn, TDP) + mốc
của ba bảng; bản gọn đã đóng gói của lớp tất cả tờ theo mốc dữ liệu ghép — F5 không giải nén / ghép / đóng gói lại."""

import csv
import gzip
import hashlib
import io
import json
import math
import re
import threading
import unicodedata
from collections import OrderedDict
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, func, insert, select, text

from trung_tam import cap_dia_ban, dong_bo, nhat_ky
from trung_tam import mo_hinh as M
from trung_tam import ra_soat as RS
from trung_tam.loi import DATA_CHANGED, INVALID_DATA, ApiError

TWO_LEVEL_WAY = 'hai_cap'
TWO_LEVEL_NAME = 'bản đồ các xã cũ'
MAX_MANY_SHEETS = 40                    # như máy chủ giao diện (trang xin từng lô 20)
MAX_OWNER_SEARCH = 200
MAX_PRIVATE_WORD_SEARCH = 1024              # trần từ riêng của chỉ mục từ tim-chu (xem _chi_muc_tu): quá trần theo tỉ lệ mục thì quét thẳng
CACHE_SHEET = 60                             # số tờ đã giải nén giữ trong nhớ (mỗi tờ vài trăm KB → vài MB đối tượng Python)
MAX_COMPACT_CACHE = 2000                   # số bản gọn đã đóng gói một lứa (Cẩm Lý 198 tờ ~33 MB)
SHEET_EXTRACT_CAP = 64 * 1024 * 1024     # #1029: JSON một tờ giải nén tối đa (tờ thật vài trăm KB); gzip phình hơn → từ chối, không nạp RAM
PARCEL_COLUMN = ('so_thua', 'so_khac', 'ma_loai_dat', 'dien_tich', 'dien_tich_tinh', 'chu', 'dia_chi', 'ghi_chu', 'vn2000', 'canh_bao', 'wgs84',
            'tam')
NO_SET_YET = 'Chưa có bộ bản đồ nào trên máy chủ trung tâm — quản trị viên đẩy bản đồ lên bằng lệnh day_len.'
MAX_DATA_CACHE = 4                       # số (địa bàn, TDP) giữ dữ liệu ghép / bản gọn trong nhớ (Cẩm Lý một bản ~ vài chục MB)
CELL_OWNER_ASSIGNMENT = {'chu': 'Tên chủ', 'ghi_chu': 'Ghi chú'}          # ô trên thẻ → cột (như ui/api/routers/ban_do.COLUMN_MACHINE)
CELL_FORM_STATUS = {'trang_thai': 'Trạng thái đơn', 'in_lai': 'In lại', 'ghi_chu_don': 'Ghi chú đơn'}  # ô tab Tiến độ đơn → cột (13/12/2026)
FORM_STATUS = ('', 'đã thu đơn', 'đã thu hồi', 'đã scan gcn', 'đã kiểm, chưa ký', 'bán', 'đất đấu thầu')  # '' = chưa đánh dấu
REPRINT = ('', 'đã in', 'chưa in')                                       # '' = chưa đánh dấu
MAX_BATCH = 5000                   # số thửa tối đa một lần chuyển hàng loạt (D4: không giới hạn 200)
COLUMN_OWNER_ASSIGNMENT = (*CELL_OWNER_ASSIGNMENT.values(), 'Thông tin chủ', *CELL_FORM_STATUS.values())  # cột giữ ở quy_chu_sua (= quy_chu.COLUMN_EDIT + ba cột trạng thái đơn)
LONG_OWNER_ASSIGNMENT_CELL = 2000                    # ký tự tối đa một ô
OUTSIDE_LIST = 'Ngoài danh sách phân loại'   # = scripts/quy_chu.OUTSIDE_LIST (test giữ khớp): 'Sheet' của quy chủ thửa ngoài danh sách phân loại
VN_TIME = timezone(timedelta(hours=7))   # lúc sửa ghi như cột Thời điểm của nhật ký quy chủ (giờ máy ở Việt Nam, không múi giờ)

_KEY = threading.Lock()
_CACHE_SHEET = OrderedDict()                 # (id tờ, sha256) → JSON tờ
_CACHE_DL = OrderedDict()                 # (id địa bàn, TDP) → (mốc, dữ liệu ghép)
_CACHE_COMPACT = OrderedDict()                # (id địa bàn, TDP) → {'moc', 'to': {khóa: bytes}}
_CACHE_XD = OrderedDict()                 # (id địa bàn, dấu vân tay danh sách tờ) → chỉ mục xứ đồng đã bỏ dấu/xếp cho tim_chu
_CACHE_FIND = OrderedDict()                # (id địa bàn, mốc dữ liệu ghép) → chỉ mục tên chủ đã bỏ dấu/xếp cho tim_chu
_CACHE_CODE_BD = OrderedDict()              # (id địa bàn, dấu vân tay nguồn tờ) → tập mã tờ-thửa có trên bản đồ (sheet "không có số thửa")
_CACHE_CQC = OrderedDict()                # (id địa bàn, TDP, cach, mốc dữ liệu ghép, dấu vân tay tờ) → bytes JSON Cần quy chủ đã đóng gói
_CACHE_DT = OrderedDict()                 # (id địa bàn, mốc/'', id tờ, sha256, tờ hiện, nhãn, bộ, tờ trong bộ, 2 cấp) → bytes JSON một tờ điện thoại


def error():
    """→ (core.ban_do, config, core.paths) của mã dùng chung với giao diện trên máy."""
    RS.error()
    import config
    from core import ban_do, paths
    return ban_do, config, paths


def _json(v):
    return json.dumps(v, ensure_ascii=False, allow_nan=False, separators=(',', ':')).encode('utf-8')


def wrong(field, message):
    return ApiError(422, INVALID_DATA, message, truong=field)


def inside(v, items, field, message='Không có trong danh sách — tải lại trang.'):
    v = str(v or '').strip()
    if v not in items:
        raise wrong(field, message)
    return v


# ------------------------------------------------------------------------------------------------------------ tờ gọn
def compact_sheet(tj):
    """JSON tờ đọc từ .dgn → dạng gọn trên máy chủ: chỉ số tờ, lỗi đọc và các khóa thửa trang Bản đồ dùng (BD.merge_parcels / geojson /
    ghep_hai_bo) + lớp xứ đồng (tên + tâm + ranh vùng, không phải thuộc tính thửa); bỏ thống kê, nguồn, tờ ứng viên…
    (máy quản trị vẫn giữ file đủ)."""
    return {'to': tj.get('to'), 'loi': tj.get('loi') or '',
            'thua': [{k: t[k] for k in PARCEL_COLUMN if k in t} for t in tj.get('thua') or []],
            'xu_dong': tj.get('xu_dong') or []}


def pack_sheet(tj):
    """→ (sha256 của JSON gọn, JSON gọn nén gzip). gzip mtime=0: cùng tờ cùng bytes."""
    b = _json(compact_sheet(tj))
    return hashlib.sha256(b).hexdigest(), gzip.compress(b, 6, mtime=0)


def unpack_sheet(place_build):
    """bytes gzip → (sha256, JSON tờ); không phải gzip JSON tờ → ValueError."""
    try:
        with gzip.GzipFile(fileobj=io.BytesIO(place_build)) as g:
            b = g.read(SHEET_EXTRACT_CAP + 1)      # #1029: đọc có trần, gzip phình không nạp trọn vào RAM
        tj = json.loads(b) if len(b) <= SHEET_EXTRACT_CAP else None
    except (OSError, EOFError, ValueError) as e:
        raise ValueError('không phải JSON tờ nén gzip') from e
    if len(b) > SHEET_EXTRACT_CAP:
        raise ValueError('JSON tờ giải nén quá lớn — nghi gzip phình')
    if not isinstance(tj, dict) or not isinstance(tj.get('thua'), list):
        raise ValueError('JSON tờ thiếu danh sách thửa')
    return hashlib.sha256(b).hexdigest(), tj


# ------------------------------------------------------------------------------------------------------------ đọc CSDL
def sets(session, db_id):
    """(bo, theo_bo, tep): bo = {'chinh', 'bo': {mã: {'ten', 'mau'[, 'xa_cu']}}} theo thứ tự như bo_ban_do.json; theo_bo = {mã: [tờ]}
    xếp như paths.sort_sheets; tep = {(mã bộ, tờ): (id, sha256)}."""
    _, _, paths = error()
    bo, code_by_id = {'chinh': None, 'bo': {}}, {}
    for b in session.execute(select(M.MapSet).where(M.MapSet.dia_ban_id == db_id, M.MapSet.bo_luc.is_(None))
                           .order_by(M.MapSet.thu_tu, M.MapSet.id)).scalars():
        bo['bo'][b.ma] = {'ten': b.ten, 'mau': b.mau, **({'xa_cu': b.xa_cu} if b.xa_cu is not None else {})}
        code_by_id[b.id] = b.ma
        if b.chinh:
            bo['chinh'] = b.ma
    if bo['chinh'] not in bo['bo']:
        bo['chinh'] = next(iter(bo['bo']), None)
    by_remove, file = {m: [] for m in bo['bo']}, {}
    if code_by_id:
        for bo_id, sheet_count, id_, sha in session.execute(select(M.MapSheet.bo_id, M.MapSheet.so_to, M.MapSheet.id, M.MapSheet.sha256)
                                                    .where(M.MapSheet.bo_id.in_(list(code_by_id)))):
            by_remove[code_by_id[bo_id]].append(sheet_count)
            file[(code_by_id[bo_id], sheet_count)] = (id_, sha)
    return bo, {m: [str(t) for t in paths.sort_sheets(items)] for m, items in by_remove.items()}, file


def convert(db):
    """Bảng quy đổi tờ của địa bàn như config.convert_sheet: dia_ban.json "convert_sheet" (cột cau_hinh) → SHEET_CONVERSION[mã] → None."""
    _, config, _ = error()
    v = (db.cau_hinh or {}).get('quy_doi_to')
    return v if isinstance(v, dict) else config.SHEET_CONVERSION.get(db.ma)


def hamlet_sheet(session, db_id):
    """[{'ten', 'to'}] — tờ 2 cấp của từng thôn có khai tờ (như config.read_sheet_villages), theo thứ tự thôn."""
    return [{'ten': t.ten, 'to': list(t.to_ban_do)} for t in session.execute(select(M.Hamlet).where(M.Hamlet.dia_ban_id == db_id)
                                                                              .order_by(M.Hamlet.thu_tu, M.Hamlet.id)).scalars() if t.to_ban_do]


def read_sheet(session, id_, sha):
    """JSON tờ (nhớ theo id + sha256)."""
    k = (id_, sha)
    with _KEY:
        if k in _CACHE_SHEET:
            _CACHE_SHEET.move_to_end(k)
            return _CACHE_SHEET[k]
    _, tj = unpack_sheet(session.execute(select(M.MapSheet.noi_dung).where(M.MapSheet.id == id_)).scalar_one())
    with _KEY:
        _CACHE_SHEET[k] = tj
        _CACHE_SHEET.move_to_end(k)          # hai lượt cùng trượt một tờ: bản vừa cất là mới nhất, không bị đuổi ngay (cat của Rust)
        while len(_CACHE_SHEET) > CACHE_SHEET:
            _CACHE_SHEET.popitem(last=False)
    return tj


def _timestamp(session, db_id):
    """Phiên bản dữ liệu ghép của địa bàn: (số dòng, id lớn nhất) của hai bảng day_len đẩy (đẩy lại là thay cả bảng — id mới) + (số dòng,
    id lớn nhất, tổng phien_ban) của quy_chu_sua (mỗi lần sửa trên máy chủ tăng phien_ban của dòng thửa đó). Một câu SQL duy nhất
    (ba truy vấn con tổng hợp, mỗi truy vấn đúng một dòng) như moc của cửa Rust — trước đây ba câu riêng, mọi lượt đọc bản đồ
    (du_lieu / dien_thoai) đều trả thêm hai vòng hỏi CSDL chỉ để kiểm mốc nhớ đệm (#1221/#1235). Hình dạng mốc giữ nguyên."""
    def tong_hop(B, *add):
        return select(func.count().label('n'), func.max(B.id).label('m'), *add).where(B.dia_ban_id == db_id).subquery()
    p, q = tong_hop(M.ParcelClassification), tong_hop(M.ParcelOwnerAssignment)
    s = tong_hop(M.OwnerAssignmentEdit, func.coalesce(func.sum(M.OwnerAssignmentEdit.phien_ban), 0).label('t'))
    a, b, c, d, e, f, g = session.execute(select(p.c.n, p.c.m, q.c.n, q.c.m, s.c.n, s.c.m, s.c.t)).one()
    return (a, b), (c, d), (e, f, g)


def _time_column(d, column):
    """Lúc sửa cột `cot` của một giá trị quy chủ: 'luc' theo cột (day_len từ 16/11/2026, quy_chu_sua), không có thì Thời điểm của thửa."""
    return str((d.get('luc') or {}).get(column) or d.get('Thời điểm') or '')


def join_owner_assignment(from_machine, on_server, outside=False):
    """Quy chủ của trang = nhật ký máy quản trị đã đẩy (quy_chu_thua: {mã: giá trị dạng quy_chu.moi_nhat}) phủ phần sửa trên máy chủ
    (quy_chu_sua: {mã: gia_tri}) theo TỪNG CỘT Tên chủ / Ghi chú (thẻ thửa trang Bản đồ) / Thông tin chủ (trang Nhập đơn: lưu đơn tự
    điền, Đối chiếu chủ — 17/11/2026, trước đó cột này chỉ có ở nhật ký máy quản trị) — lúc sửa mới hơn thắng (bằng nhau: máy chủ). Thời
    điểm của thửa = lúc sửa muộn nhất của các cột lấy. Không sửa dict đầu vào. Giá trị của thửa ngoài danh sách phân loại ('Sheet' =
    NGOAI_DS) không tính; ngoai=True: ngược lại — chỉ ghép các giá trị đó (tên để nhận diện trên bản đồ)."""
    is_ = (lambda d: (d.get('Sheet') == OUTSIDE_LIST) == outside)
    out = {ma: dict(d) for ma, d in from_machine.items() if is_(d)}
    for ma, g in on_server.items():
        if not is_(g):
            continue
        r = out.get(ma)
        get = [c for c in COLUMN_OWNER_ASSIGNMENT if c in g and (r is None or c not in r or _time_column(g, c) >= _time_column(r, c))]
        if not get:
            continue
        r = out[ma] = dict(r or {'TDP': g.get('TDP', ''), 'Phiên': g.get('Phiên', '')})
        time = dict(r.get('luc') or {})
        for c in get:
            r[c] = g[c]
            time[c] = _time_column(g, c)
        r['luc'] = time
        r['Thời điểm'] = max([str(r.get('Thời điểm') or ''), *(time[c] for c in get)])
    return out


def tdp_list(session, db_id):
    """TDP có phiên Bước 1 riêng trên máy chủ (đẩy lên từ máy quản trị), theo thứ tự TDP — lựa chọn của ô Thôn / TDP; '' (phiên chưa
    gắn TDP — Bước 1 chạy một lần cho cả xã) không tính."""
    return [t for t, in session.execute(select(M.ParcelClassification.tdp).where(M.ParcelClassification.dia_ban_id == db_id, M.ParcelClassification.tdp != '')
                                      .group_by(M.ParcelClassification.tdp).order_by(func.min(M.ParcelClassification.thu_tu_tdp)))]


def choose_tdp(session, db, tdp):
    """tdp gửi lên → tên TDP như trên máy chủ (so bằng config.normalize_tdp: hoa / thường, NFC); '' = cả xã; TDP không có phiên Bước 1 riêng
    → 422 (ô Thôn / TDP chỉ liệt kê cac_tdp)."""
    tdp = str(tdp or '').strip()
    if not tdp:
        return ''
    _, config, _ = error()
    for t in tdp_list(session, db.id):
        if config.normalize_tdp(t) == config.normalize_tdp(tdp):
            return t
    raise wrong('tdp', f'{cap_dia_ban.first_hamlet(db)} này không có kết quả Bước 1 riêng trên máy chủ trung tâm — tải lại trang.')


def data(session, db_id, tdp='', cache=True):
    """{'gd1' (Bước 1 gộp theo TDP, đã phủ quy chủ), 'cap_nhat' (kèm tên của thửa ngoài danh sách), 'moi_nk', 'ngoai' (quy chủ của thửa
    ngoài danh sách phân loại), 'dot' ({TDP: phiên}), 'tdp', 'loi_gd1' (''), 'moc'} — như
    du_lieu của máy chủ giao diện ở chế độ máy với TDP đang chọn `tdp` (đã qua choose_tdp). Nhớ theo (địa bàn, TDP) + mốc; bản nhớ chỉ đọc.
    nho=False (lượt ghi, đọc phần chính giao dịch này vừa ghi — chưa commit): không cất vào nhớ."""
    timestamp = _timestamp(session, db_id)
    k = (db_id, tdp)
    with _KEY:
        c = _CACHE_DL.get(k)
        if c and c[0] == timestamp:
            _CACHE_DL.move_to_end(k)          # trúng là vừa dùng (LRU như lay_dl của cửa Rust + mọi nhớ đệm khác ở file này):
            return c[1]                     # thiếu dòng này địa bàn nóng nhất bị đuổi trước địa bàn nguội (#1340)
    BD, _, _ = error()
    by_tdp = {}
    for tdp_b1, order, session_b1, ma, gt in session.execute(
            select(M.ParcelClassification.tdp, M.ParcelClassification.thu_tu_tdp, M.ParcelClassification.phien, M.ParcelClassification.ma_to_thua, M.ParcelClassification.gia_tri)
            .where(M.ParcelClassification.dia_ban_id == db_id).order_by(M.ParcelClassification.thu_tu_tdp, M.ParcelClassification.id)):
        by_tdp.setdefault((order, tdp_b1), [session_b1, {}])[1][ma] = gt
    arrange = sorted(by_tdp.items(), key=lambda x: x[0][0])
    qt = dict(session.execute(select(M.ParcelOwnerAssignment.ma_to_thua, M.ParcelOwnerAssignment.gia_tri).where(M.ParcelOwnerAssignment.dia_ban_id == db_id)).all())
    qs = dict(session.execute(select(M.OwnerAssignmentEdit.ma_to_thua, M.OwnerAssignmentEdit.gia_tri).where(M.OwnerAssignmentEdit.dia_ban_id == db_id)).all())
    new, outside = join_owner_assignment(qt, qs), join_owner_assignment(qt, qs, outside=True)
    gd1 = BD.merge_step1_by_tdp([(t, items) for (_, t), (_, items) in arrange], tdp)
    data_value = {'gd1': BD.overlay_journal(gd1, new), 'cap_nhat': BD.machine_updates(new, outside, gd1), 'moi_nk': new, 'ngoai': outside,
          'dot': {t: p for (_, t), (p, _) in arrange}, 'tdp': tdp, 'loi_gd1': '', 'moc': (timestamp, tdp)}
    if cache:
        with _KEY:
            _CACHE_DL[k] = (timestamp, data_value)
            _CACHE_DL.move_to_end(k)
            while len(_CACHE_DL) > MAX_DATA_CACHE:
                _CACHE_DL.popitem(last=False)
    return data_value


def sheet_list(by_remove):
    _, _, paths = error()
    return [str(t) for t in paths.sort_sheets({t for items in by_remove.values() for t in items})]


def two_level(db, bo, by_remove, way):
    """cach → {tờ 2 cấp: [nguồn]} hoặc {} (theo bộ); cach lạ / địa bàn không có cách xem 2 cấp → 422 (như máy chủ giao diện)."""
    if not way:
        return {}
    BD, _, _ = error()
    hc = BD.two_level_sheets(bo, by_remove, convert(db)) if way == TWO_LEVEL_WAY else {}
    if not hc:
        raise wrong('cach', 'Địa bàn này không có cách xem tờ 2 cấp — tải lại trang.')
    return hc


def _need_set(bo):
    if not bo['chinh']:
        raise ApiError(409, 'chua_co_bo', NO_SET_YET)


# ------------------------------------------------------------------------------------------------------------ các lượt đọc của trang
def overview(session, db):
    """Như GET /api/ban-do/tong-quan của máy chủ giao diện (chế độ 'trung_tam'): bộ + số tờ, danh sách tờ, cách xem 2 cấp, tờ của thôn,
    có Bước 1, kèm `su_kien_id`. Không có phần đọc .dgn (việc của máy quản trị)."""
    BD, config, paths = error()
    bo, by_remove, _ = sets(session, db.id)
    out = {'dia_ban': db.ma, 'che_do': 'trung_tam', 'doc_duoc': False, 'ly_do_khong_doc': '', 'phang': None, 'dang_doc': None,
           'so_viec_xong': 0}
    qd = convert(db)
    hc, change_parcel = BD.two_level_sheets(bo, by_remove, qd), BD.sheet_parcel_pairs(qd)
    xa = BD.old_commune_of_set(bo, qd)
    out.update({
        'bo': {'chinh': bo['chinh'], 'ds': [{'ma': m, 'ten': b['ten'], 'mau': b['mau'], 'so_to': len(by_remove[m]), 'xa_cu': (xa[m] or {}).get('ten', '')}
                                           for m, b in bo['bo'].items()]},
        'to': [{'to': t, 'nhan': BD.sheet_label(t, bo, by_remove, '', {}), 'co_o_bo': [m for m in bo['bo'] if t in by_remove[m]]} for t in sheet_list(by_remove)],
        'xa_cu': [m['ten'] for m in (qd or {}).get('xa_cu', ())],
        'hai_cap': {'to': [{'to': t, 'nhan': BD.two_level_sheet_label(t, hc[t], '', {}), 'doi_thua': t in change_parcel,
                            'nguon': [{'bo': n['bo'], 'ten': BD.set_name(bo, n['bo']), 'to_cu': n['to_cu'], 'xa_cu': n['xa_cu']} for n in hc[t]]}
                           for t in paths.sort_sheets(hc)]} if hc else None,
        'tdp': '', 'co_buoc_1': bool(data(session, db.id)['dot']), 'to_thon': hamlet_sheet(session, db.id), 'thu_muc_dgn_chinh': '',
        'tdp_ds': tdp_list(session, db.id),                       # ô Thôn / TDP (máy chủ trung tâm): TDP có phiên Bước 1 riêng
        # hộp Thêm bộ của trang Quản trị → Bộ bản đồ (như máy): tên = xã cũ chưa có bộ nào, màu kế tiếp trong bảng màu
        'goi_y_bo': {'ten': next((m['ten'] for m in (qd or {}).get('xa_cu', ()) if m['ten'] not in {x['ten'] for x in xa.values() if x}), ''),
                     'mau': config.MAP_SET_COLORS[len(bo['bo']) % len(config.MAP_SET_COLORS)]},
        'su_kien_id': dong_bo.latest_event_id(session),     # con trỏ: trang nghe sự kiện 'ban_do' (quản trị viên vừa đẩy bản đồ mới)
    })
    return out


def one_sheet(session, db, sheet_count, remove_overlay='', way='', tdp=''):
    """Như GET /api/ban-do/to: lớp bộ chính (ghép Bước 1 + quy chủ), lớp bộ phụ (chỉ bản vẽ, ghép hai bộ), khung, tâm → bytes JSON."""
    BD, _, paths = error()
    tdp = choose_tdp(session, db, tdp)
    bo, by_remove, file = sets(session, db.id)
    _need_set(bo)
    hc = two_level(db, bo, by_remove, way)
    warning, source = [], None
    if hc:
        sheet_count = inside(sheet_count, [str(t) for t in paths.sort_sheets(hc)], 'so_to')
        ng = hc[sheet_count]
        main, sheet_main = ng[0]['bo'], ng[0]['to_cu']
        sheet_overlay_by_remove = {n['bo']: n['to_cu'] for n in ng[1:]}
        overlay = inside(remove_overlay, list(sheet_overlay_by_remove), 'bo_phu') if remove_overlay else None
        sheet_overlay = sheet_overlay_by_remove.get(overlay)
        source = {'xa_cu': ng[0]['xa_cu'], 'to_cu': sheet_main}
        if sheet_count in BD.sheet_parcel_pairs(convert(db)):
            warning.append(f'Tờ {sheet_count} đã đánh lại số thửa sau sáp nhập — số thửa trên bản vẽ {ng[0]["xa_cu"]} cũ (tờ {sheet_main}) có thể '
                            'khác Bước 1: kiểm số thửa trước khi quy chủ.')
    else:
        sheet_count = inside(sheet_count, sheet_list(by_remove), 'so_to')
        main = bo['chinh']
        overlay = inside(remove_overlay, list(bo['bo']), 'bo_phu') if remove_overlay else None
        if overlay == main:
            raise wrong('bo_phu', 'Bộ so sánh phải khác bộ chính.')
        sheet_main = sheet_count if sheet_count in by_remove[main] else None
        sheet_overlay = sheet_count if overlay and sheet_count in by_remove[overlay] else None
    data_value = data(session, db.id, tdp)
    error_sheet = []

    def nap(ma_bo, to_file):
        tj = read_sheet(session, *file[(ma_bo, to_file)])
        if tj.get('loi'):
            error_sheet.append(f'Tờ {to_file} ({BD.set_name(bo, ma_bo)}): {tj["loi"]}')
        return BD.two_level_sheet(tj, sheet_count) if hc else tj

    tj = nap(main, sheet_main) if sheet_main is not None else {'to': BD.sheet_number_from_json(sheet_count), 'thua': [], 'loi': ''}
    parcel = BD.merge_parcels(tj, data_value['gd1'], data_value['cap_nhat'], data_value['tdp'])
    parcel_overlay = []
    if sheet_overlay is not None:
        parcel_overlay = BD.merge_parcels(nap(overlay, sheet_overlay), {}, {})
        BD.merge_two_sets(parcel, parcel_overlay)
    # xứ đồng: tờ đã xuất lại có sẵn lớp (tên + ranh) thì dùng; tờ cũ chưa có thì tính nhãn từ tên trong thửa
    process_row = tj.get('xu_dong') or BD.field_name_of_parcel(tj.get('thua') or [])
    frame = BD.bounds_wgs84(parcel) or BD.bounds_wgs84(parcel_overlay)
    temp = [(frame[0][0] + frame[1][0]) / 2, (frame[0][1] + frame[1][1]) / 2] if frame else [21.27, 106.1]
    b_main = {'ma': main, 'ten': BD.set_name(bo, main), 'mau': bo['bo'][main]['mau']}
    b_overlay = {'ma': overlay, 'ten': BD.set_name(bo, overlay), 'mau': bo['bo'][overlay]['mau']} if parcel_overlay else None
    return _json({'dia_ban': db.ma, 'to': sheet_count, 'bo': {'chinh': b_main, 'phu': b_overlay}, 'khung': frame, 'tam': temp,
                  'co_o_chinh': sheet_main is not None, 'chinh': BD.geojson(parcel, main), 'phu': BD.geojson(parcel_overlay, overlay or ''),
                  'xu_dong': process_row,
                  'mau_trang_thai': BD.STATUS_COLORS, 'loi': error_sheet, 'tdp': data_value['tdp'], 'cach': TWO_LEVEL_WAY if hc else '',
                  'nguon': source, 'canh_bao': warning})


def _compact_choice(db_id, data):
    k = (db_id, data['tdp'])
    with _KEY:
        g = _CACHE_COMPACT.get(k)
        if g is None or g['moc'] != data['moc'] or len(g['to']) > MAX_COMPACT_CACHE:
            g = _CACHE_COMPACT[k] = {'moc': data['moc'], 'to': {}}
        _CACHE_COMPACT.move_to_end(k)
        while len(_CACHE_COMPACT) > MAX_DATA_CACHE:
            _CACHE_COMPACT.popitem(last=False)
        return g


def _process_compact_row(BD, tj):
    """Xứ đồng của một tờ cho lớp tất cả tờ (#1079, 20/12/2026): cùng nguồn với GET /to (lớp đã xuất lại, không thì tính nhãn từ tên
    trong thửa) nhưng chỉ tên + tâm, bỏ đa giác ranh — nhìn cả xã chỉ cần nhãn, ranh mọi tờ làm gói nhieu-to phình; tờ đang mở
    (GET /to) vẫn có ranh đầy đủ."""
    items = tj.get('xu_dong') or BD.field_name_of_parcel(tj.get('thua') or [])
    return [{'ten': e['ten'], 'tam': e['tam'], 'ranh': None} for e in items if isinstance(e, dict) and 'ten' in e and 'tam' in e]


def many_sheets(session, db, sheet_count, way='', tdp='', remove_view=''):
    """Như GET /api/ban-do/nhieu-to: lớp chính gọn (BD.geojson_compact) + nhãn xứ đồng gọn (_xu_dong_gon) của tối đa NHIEU_TO_TOI_DA tờ
    → bytes JSON. Bản đóng gói từng tờ
    nhớ theo (tờ, sha256, số tờ hiện, tên / màu bộ[, chỉ bản vẽ]) trong lứa của mốc dữ liệu ghép.
    bo_xem (27/11/2026 — ô Phạm vi "Bộ …" của trang Bản đồ, người dùng: "cho phép xem toàn bộ tờ bản đồ theo bộ"): vẽ bản của bộ đó —
    theo bộ: các tờ của bộ; 2 cấp: các tờ 2 cấp có bộ đó trong nguồn. Thửa chỉ ghép Bước 1 + quy chủ khi bộ đó là lớp chính của tờ (theo
    bộ: bộ chính; 2 cấp: nguồn đầu) — bộ khác chỉ bản vẽ, như lớp so sánh của GET /to."""
    BD, _, paths = error()
    tdp = choose_tdp(session, db, tdp)
    bo, by_remove, file = sets(session, db.id)
    _need_set(bo)
    hc = two_level(db, bo, by_remove, way)
    view = inside(remove_view, list(bo['bo']), 'bo') if remove_view else ''
    if hc:
        box_rate = [str(t) for t in paths.sort_sheets(hc)]
        box_rate = [t for t in box_rate if any(n['bo'] == view for n in hc[t])] if view else box_rate
    else:
        box_rate = by_remove.get(view, []) if view else by_remove[bo['chinh']]
    items = [x.strip() for x in str(sheet_count).split(',') if x.strip()]
    if not items or len(items) > MAX_MANY_SHEETS:
        raise wrong('so_to', f'Mỗi lần xin từ 1 đến {MAX_MANY_SHEETS} tờ — tải lại trang.')
    box = set(box_rate)
    items = [t if t in box else inside(t, box_rate, 'so_to') for t in items]
    data_value = data(session, db.id, tdp)
    g = _compact_choice(db.id, data_value)
    out = []
    for t in items:
        if hc:
            n = next(n for n in hc[t] if n['bo'] == view) if view else hc[t][0]
            ma_bo, to_file, co_gd1 = n['bo'], n['to_cu'], n is hc[t][0]
        else:
            ma_bo, to_file = view or bo['chinh'], t
            co_gd1 = ma_bo == bo['chinh']
        b_main = {'ma': ma_bo, 'ten': BD.set_name(bo, ma_bo), 'mau': bo['bo'][ma_bo]['mau']}
        id_sha = file[(ma_bo, to_file)]
        key = (id_sha, t, bool(hc), b_main['ten'], b_main['mau']) + (() if co_gd1 else ('ban_ve',))
        with _KEY:
            b = g['to'].get(key)
        if b is None:
            tj = read_sheet(session, *id_sha)
            error_sheet = [f'Tờ {to_file} ({BD.set_name(bo, ma_bo)}): {tj["loi"]}'] if tj.get('loi') else []
            tj = BD.two_level_sheet(tj, t) if hc else tj
            parcel = BD.merge_parcels(tj, data_value['gd1'], data_value['cap_nhat'], data_value['tdp']) if co_gd1 else BD.merge_parcels(tj, {}, {})
            b = _json({'dia_ban': db.ma, 'to': t, 'cach': TWO_LEVEL_WAY if hc else '', 'bo': {'chinh': b_main, 'phu': None},
                       'chinh': BD.geojson_compact(parcel), 'xu_dong': _process_compact_row(BD, tj), 'loi': error_sheet})
            if not error_sheet:
                with _KEY:
                    g['to'][key] = b
        out.append(b)
    return b'{"to":[' + b','.join(out) + b'],"loi_gd1":' + _json(data_value['loi_gd1']) + b'}'


def _code_on_map(session, db, bo, by_remove, file, hc):
    """Tập mã tờ-thửa có số thửa trên tờ bản đồ của cách xem đang chọn: 2 cấp = nguồn đầu của từng tờ hiện (lớp chính của
    GET /to), theo bộ = bộ chính. Nhớ theo dấu vân tay nguồn tờ (bộ, tờ, id, sha256, tờ hiện) như xứ đồng của tim_chu —
    không nhớ thì mỗi lượt mở thẻ Cần quy chủ lại đọc JSON cả ~313 tờ."""
    BD, _, paths = error()
    if hc:
        source = [(ng[0]['bo'], ng[0]['to_cu'], str(t)) for t, ng in hc.items()]
    elif bo['chinh']:
        source = [(bo['chinh'], t, t) for t in by_remove.get(bo['chinh'], [])]
    else:
        source = []
    list_source = [(ma_bo, to_file, *file[(ma_bo, to_file)], show) for ma_bo, to_file, show in source]
    key = (db.id, hashlib.sha256(repr(list_source).encode()).hexdigest())
    with _KEY:
        ma = _CACHE_CODE_BD.get(key)
        if ma is not None:
            _CACHE_CODE_BD.move_to_end(key)
            return ma
    ma = set()
    for ma_bo, to_file, id_, sha, show in list_source:
        for t in read_sheet(session, id_, sha).get('thua') or []:
            k = BD.parcel_key(show, t.get('so_thua'))
            if k:
                ma.add(k)
    with _KEY:
        _CACHE_CODE_BD[key] = ma
        while len(_CACHE_CODE_BD) > MAX_DATA_CACHE:
            _CACHE_CODE_BD.popitem(last=False)
    return ma


def _no_parcel_number(data, code_map):
    """Sheet con "không có số thửa trong tờ bản đồ" (21/12/2026): thửa trong sheet TDP (Bước 1, mọi sheet, trong phạm vi
    TDP đang chọn) mà mã tờ-thửa không có trong tập số thửa trên bản đồ — so theo đúng mã, thửa cùng số ở tờ khác
    không tính là có. Xếp theo tờ, thửa."""
    BD, _, _ = error()
    out = [{'ma': key, 'to': str(r.get('Số tờ bản đồ', '')), 'thua': r.get('Số thứ tự thửa đất', ''),
            'chu': r.get('Tên chủ') or r.get('Thông tin chủ') or '', 'loai_dat': r.get('Mã loại đất', ''),
            'dien_tich': r.get('Diện tích', ''), 'sheet': r.get('Sheet nguồn', ''),
            'trang_thai_don': r.get('Trạng thái đơn', '')}
           for key, r in data['gd1'].items() if key not in code_map and not BD.out_of_scope(r, data['tdp'])]
    return sorted(out, key=lambda r: BD._sort_key(r['ma']))


def need_owner_assignment(session, db, way='', tdp=''):
    """Như GET /api/ban-do/can-quy-chu (chế độ máy: 'Đã quy chủ' = Tên chủ đã phủ nhật ký; thửa Đất khác sửa trên bản đồ vẫn trong
    danh sách). Kèm `khong_so_thua`: sheet con "không có số thửa trong tờ bản đồ" của thẻ (21/12/2026). → bytes JSON
    đóng gói sẵn, nhớ theo mốc dữ liệu ghép (xem _NHO_CQC)."""
    BD, _, paths = error()
    data_value = data(session, db.id, choose_tdp(session, db, tdp))
    bo, by_remove, file = sets(session, db.id)
    hc = two_level(db, bo, by_remove, way)
    sheet_hc = [str(t) for t in paths.sort_sheets(hc)]
    # Thân đóng gói nhớ theo mốc dữ liệu ghép + dấu vân tay nguồn tờ: không nhớ thì mỗi lượt mở thẻ lại quét/xếp
    # ~15.600 thửa (danh_sach_quy_chu + khong_so_thua) rồi FastAPI mã hoá đệ quy dict vài MB (đo giả lập
    # 21/12/2026: ~69 ms quét/xếp + ~65 ms JSON ở quy mô Việt Yên). Dữ liệu/bản vẽ đổi → mốc/dấu đổi, không cũ.
    # Khóa phải mang cả tên bộ chính + tờ 2 cấp: đổi tên/màu bộ hay bảng quy đổi không đổi mốc dữ liệu ghép
    # lẫn dấu tờ, thiếu hai thứ này thân nhớ trả ten_bo_chinh/to_co_ban_do cũ (Kiểm tổng #746).
    bundle_name_main = TWO_LEVEL_NAME if hc else BD.set_name(bo, bo['chinh'])
    key = (db.id, data_value['tdp'], way, data_value['moc'], bundle_name_main, tuple(sheet_hc),
            hashlib.sha256(repr(sorted((m, t, *file[(m, t)]) for m in by_remove for t in by_remove[m])).encode()).hexdigest())
    with _KEY:
        b = _CACHE_CQC.get(key)
        if b is not None:
            _CACHE_CQC.move_to_end(key)
            return b
    from_map = {m for m, d in data_value['moi_nk'].items() if 'Tên chủ' in d}
    items = BD.owner_assignment_list(data_value['gd1'], data_value['cap_nhat'], data_value['tdp'], map_edited=from_map)
    b = _json({'co_buoc_1': bool(data_value['dot']), 'loi': data_value['loi_gd1'], 'con': sum(1 for r in items if not r['Đã quy chủ']), 'tong': len(items),
            'to_co_ban_do': sheet_hc if hc else sheet_list(by_remove),
            'to_bo_chinh': sheet_hc if hc else by_remove.get(bo['chinh'], []) if bo['chinh'] else [],
            'ten_bo_chinh': bundle_name_main,
            'ds': [{'ma': r['Mã tờ-thửa'], 'to': str(r['Tờ']), 'thua': r['Thửa'], 'loai_dat': r['Loại đất'], 'dien_tich': r['Diện tích'],
                    'sheet': r['Sheet'], 'da_quy_chu': r['Đã quy chủ'], 'chu': r['Chủ xác minh']} for r in items],
            'khong_so_thua': _no_parcel_number(data_value, _code_on_map(session, db, bo, by_remove, file, hc))})
    with _KEY:
        _CACHE_CQC[key] = b
        while len(_CACHE_CQC) > MAX_DATA_CACHE * 2:
            _CACHE_CQC.popitem(last=False)
    return b


def _index_from(list_root):
    """Chỉ mục từ của các chuỗi đã bỏ dấu: {từ riêng: [vị trí mục]} (mỗi mục một lần cho mỗi từ riêng của nó, vị trí tăng
    dần). Từ của truy vấn không chứa khoảng trắng nên nó là chuỗi con của một chuỗi bỏ dấu khi và chỉ khi nó là chuỗi con
    của một từ riêng trong chuỗi đó — mỗi lượt gõ chỉ quét từ riêng (tên người/xứ đồng: vài trăm–vài nghìn) thay vì cả
    ~15.600 tên, rồi giao các danh sách vị trí. Từ riêng quá nhiều so với số mục (tên tự do gần như không lặp) thì trả
    None: quét thẳng như trước, không chậm hơn đường cũ (#1221/#1235)."""
    only = {}
    for i, root in enumerate(list_root):
        for w in set(root.split()):
            only.setdefault(w, []).append(i)
    return only if len(only) <= max(MAX_PRIVATE_WORD_SEARCH, len(list_root) // 2) else None


def _position_match(only_from, from_):
    """Tập vị trí mục mà chuỗi bỏ dấu chứa mọi từ của truy vấn, qua chỉ mục _chi_muc_tu; rỗng khi một từ không khớp từ
    riêng nào. Giao bắt đầu từ tập ứng viên nhỏ nhất."""
    sets = []
    for t in from_:
        s = set()
        for w, position in only_from.items():
            if t in w:
                s.update(position)
        if not s:
            return set()
        sets.append(s)
    cache = min(sets, key=len)
    return {i for i in cache if all(i in s for s in sets)}


def _index_find(db_id, data):
    """Chỉ mục tìm theo tên chủ của dữ liệu ghép `dl`: ([(tên bỏ dấu, dòng kết quả)] đã xếp theo tờ, thửa, chỉ mục từ) —
    dựng một lần theo mốc dữ liệu ghép rồi nhớ (như xứ đồng dưới đây). Không nhớ thì mỗi lượt gõ lại bỏ dấu tên của cả
    ~15.600 thửa (đo giả lập 21/12/2026: ~160 ms/lượt chỉ riêng quét + bỏ dấu) rồi xếp lại kết quả; có nhớ mà quét thẳng
    vẫn ~7 ms/lượt ấm ở cỡ Việt Yên (benchmark #1340) nên kèm chỉ mục từ _chi_muc_tu. Nội dung dòng đúng như
    BD.search_by_owner dựng (chủ xác minh → Tên chủ → Thông tin chủ, thửa ngoài danh sách có tên quy chủ cũng vào)."""
    BD, _, _ = error()
    key = (db_id, data['moc'])
    with _KEY:
        item = _CACHE_FIND.get(key)
        if item is not None:
            _CACHE_FIND.move_to_end(key)
            return item
    gd1, update = data['gd1'], data['cap_nhat']
    items = []
    for ma, r in [*gd1.items(), *[(k, {}) for k in update if k not in gd1]]:
        cn = update.get(ma) or {}
        name = [cn.get('Chủ sử dụng xác minh') or '', r.get('Tên chủ') or '', r.get('Thông tin chủ') or '']
        sheet, _, parcel = ma.partition('_')
        items.append((BD.strip_accents(' '.join(name)),
                   {'ma': ma, 'to': sheet, 'thua': parcel, 'chu': next((x for x in name if x), ''),
                    'loai_dat': r.get('Mã loại đất') or '', 'dien_tich': r.get('Diện tích') or '', 'tdp': r.get('TDP') or '',
                    'trang_thai_don': r.get('Trạng thái đơn') or '', 'in_lai': r.get('In lại') or '',
                    'ghi_chu_don': r.get('Ghi chú đơn') or ''}))
    items.sort(key=lambda x: BD._sort_key(x[1]['ma']))
    item = (items, _index_from([root for root, _ in items]))
    with _KEY:
        _CACHE_FIND[key] = item
        _CACHE_FIND.move_to_end(key)      # như _CACHE_SHEET: bản vừa dựng là mới nhất dù lượt khác đã cất cùng khóa trước
        while len(_CACHE_FIND) > MAX_DATA_CACHE:
            _CACHE_FIND.popitem(last=False)
    return item


def _find_in_index(item, q):
    """Tìm trong chỉ mục _chi_muc_tim: dòng có tên bỏ dấu chứa mọi từ của q (như BD.search_by_owner) → (tối đa TIM_CHU_TOI_DA
    dòng, tổng số khớp). Chỉ mục đã xếp sẵn nên kết quả giữ nguyên thứ tự; chỉ mục từ None (từ riêng quá nhiều) thì quét
    thẳng như trước."""
    BD, _, _ = error()
    from_ = list(dict.fromkeys(BD.strip_accents(q).split()))
    if not from_:
        return [], 0
    items, only_from = item
    if only_from is None:
        match = [d for root, d in items if all(t in root for t in from_)]
    else:
        match = [items[i][1] for i in sorted(_position_match(only_from, from_))]
    return match[:MAX_OWNER_SEARCH], len(match)


def _index_process_row(all_sheet):
    """Chỉ mục xứ đồng của [(tờ hiện, [{'ten', 'tam'}])]: ([(tên bỏ dấu, khóa khử trùng, khóa xếp tờ, dòng kết quả)]
    theo thứ tự gốc, chỉ mục từ) — bỏ dấu + khóa xếp tính một lần lúc dựng nhớ đệm thay vì mỗi lượt gõ (đo giả lập:
    ~100 ms/lượt với 313 tờ × 8 tên khi chưa nhớ; quét thẳng trên chỉ mục vẫn 1–3,6 ms/lượt ấm nên kèm _chi_muc_tu).
    Khử trùng/xếp vẫn làm lúc tìm như BD.search_field_names (trùng (tờ, khóa tên) lấy mục đầu trong số mục khớp, không phải
    mục đầu tuyệt đối)."""
    BD, _, _ = error()
    items = [(BD.strip_accents(name), (str(sheet), BD._field_key(name)), BD._sort_key(str(sheet) + '_0'),
           {'ten': name, 'to': str(sheet), 'tam': list(e.get('tam') or [])})
          for sheet, sheet_list_value in all_sheet for e in sheet_list_value or [] for name in [e.get('ten') or '']]
    return items, _index_from([root for root, _, _, _ in items])


def _find_process_row_index(item, q):
    """BD.search_field_names trên chỉ mục _chi_muc_xu_dong: khớp mọi từ, khử trùng (tờ, khóa tên) mục đầu, xếp tờ rồi tên bỏ dấu."""
    BD, _, _ = error()
    from_ = list(dict.fromkeys(BD.strip_accents(q).split()))
    if not from_:
        return []
    items, only_from = item
    position = sorted(_position_match(only_from, from_)) if only_from is not None else range(len(items))
    replace, match = set(), []
    for i in position:
        root, key, key_sort, d = items[i]
        if key in replace or (only_from is None and not all(t in root for t in from_)):
            continue
        replace.add(key)
        match.append(((key_sort, root), d))
    match.sort(key=lambda x: x[0])
    return [d for _, d in match[:50]]


def find_owner(session, db, q):
    """Như GET /api/ban-do/tim-chu: thửa Bước 1 cả xã có tên chủ chứa mọi từ đã gõ (không dấu cũng được)."""
    BD, _, _ = error()
    data_value = data(session, db.id)
    items, total = _find_in_index(_index_find(db.id, data_value), q)
    bo, by_remove, file = sets(session, db.id)
    hc = BD.two_level_sheets(bo, by_remove, convert(db))
    sheet_show = {(n['bo'], n['to_cu']): t for t, source in hc.items() for n in source}
    # Xứ đồng của mọi tờ chỉ đổi khi bản vẽ đổi: nhớ theo dấu vân tay (bộ, tờ, id, sha256, tờ hiện) — không nhớ thì mỗi lượt
    # gõ tìm lại đọc + giải nén + phân tích JSON của cả ~313 tờ (nhớ tờ chỉ giữ 60) rồi tính lại xu_dong_tu_thua, vài giây/lượt.
    sheet_list_value = [(ma_bo, sheet_count, *file[(ma_bo, sheet_count)], sheet_show.get((ma_bo, sheet_count), sheet_count))
             for ma_bo in bo['bo'] for sheet_count in by_remove[ma_bo]]
    key = (db.id, hashlib.sha256(repr(sheet_list_value).encode()).hexdigest())
    with _KEY:
        item_xd = _CACHE_XD.get(key)
        if item_xd is not None:
            _CACHE_XD.move_to_end(key)
    if item_xd is None:
        all_sheet = []
        for ma_bo, sheet_count, id_, sha, show in sheet_list_value:
            tj = read_sheet(session, id_, sha)
            all_sheet.append((show, tj.get('xu_dong') or BD.field_name_of_parcel(tj.get('thua') or [])))
        item_xd = _index_process_row(all_sheet)
        with _KEY:
            _CACHE_XD[key] = item_xd
            _CACHE_XD.move_to_end(key)
            while len(_CACHE_XD) > MAX_DATA_CACHE:
                _CACHE_XD.popitem(last=False)
    return {'co_buoc_1': bool(data_value['dot']), 'loi': data_value['loi_gd1'], 'tong': total, 'ds': items,
            'xu_dong': _find_process_row_index(item_xd, q)}


# ------------------------------------------------------------------------------------------------------------ app điện thoại
def _phone_format(session, db, way, ma_bo):
    """Cách xem của app Bá Nin Quét → (tep, xem, ds, ghep_b1): xem = {'cach', 'bo', 'ten'}; ds = {tờ hiện: (mã bộ, tờ trong bộ, nhãn)}
    theo thứ tự tờ; ghep_b1 = số tờ khớp khóa Bước 1 (tờ 2 cấp, hay bộ chính). cach None + ma_bo '' = mặc định: tờ 2 cấp khi địa bàn có
    bảng xã cũ, không thì bộ chính. cach 'hai_cap' = tờ 2 cấp (mọi bộ thuộc xã cũ, nguồn đầu là lớp chính như trang Bản đồ); cach '' =
    một bộ (ma_bo, '' = bộ chính) — xem được cả bộ không thuộc xã cũ nào."""
    BD, _, paths = error()
    bo, by_remove, file = sets(session, db.id)
    _need_set(bo)
    if way is None:
        way = TWO_LEVEL_WAY if not ma_bo and BD.two_level_sheets(bo, by_remove, convert(db)) else ''
    if way:
        if ma_bo:
            raise wrong('bo', 'Cách xem tờ 2 cấp gồm mọi bộ — không chọn bộ.')
        hc = two_level(db, bo, by_remove, way)
        items = {str(t): (hc[t][0]['bo'], hc[t][0]['to_cu'], BD.two_level_sheet_label(t, hc[t], '', {})) for t in paths.sort_sheets(hc)}
        return file, {'cach': way, 'bo': '', 'ten': 'Tờ 2 cấp'}, items, True
    ma = inside(ma_bo, list(bo['bo']), 'bo') if ma_bo else bo['chinh']
    return file, {'cach': '', 'bo': ma, 'ten': BD.set_name(bo, ma)}, {t: (ma, t, t) for t in by_remove[ma]}, ma == bo['chinh']


DT_IN_PROGRESS = 2        # dạng tờ của app: tăng khi thêm / đổi trường (2 = thêm wgs84, mau, status — 16/11/2026) → mọi tờ đổi phien_ban, app tải lại


def _phone_version(sha, timestamp, t):
    return hashlib.sha256(f'{DT_IN_PROGRESS}|{sha}|{timestamp}|{t}'.encode()).hexdigest()[:16]


def phone_list(session, db, way=None, ma_bo=''):
    """Danh sách tờ cho app điện thoại tải về (cách xem như _cach_dien_thoai): các cách xem có (tờ 2 cấp? + từng bộ), cách đang xem và mỗi
    tờ một `phien_ban` — đổi khi bản vẽ đổi hay (cách xem ghép Bước 1) khi Bước 1 / quy chủ đổi: app chỉ tải lại tờ đổi."""
    BD, _, _ = error()
    bo, by_remove, _ = sets(session, db.id)
    _need_set(bo)
    file, view, items, join_b1 = _phone_format(session, db, way, ma_bo)
    timestamp = repr(_timestamp(session, db.id)) if join_b1 else ''
    xa = BD.old_commune_of_set(bo, convert(db))
    return {'xem': view, 'hai_cap': bool(BD.two_level_sheets(bo, by_remove, convert(db))), 'chinh': bo['chinh'],
            'bo': [{'ma': m, 'ten': b['ten'], 'so_to': len(by_remove[m]), 'xa_cu': (xa[m] or {}).get('ten', '')} for m, b in bo['bo'].items()],
            'to': [{'to': t, 'nhan': receive, 'phien_ban': _phone_version(file[(m, tc)][1], timestamp, t)} for t, (m, tc, receive) in items.items()]}


def sheet_phones(session, db, sheet_count, way=None, ma_bo=''):
    """Tờ cho app điện thoại (tối đa NHIEU_TO_TOI_DA mỗi lần) → bytes JSON `{'to': [{to, nhan, bo, to_cu, loi, phien_ban, thua}]}`: thửa
    giữ tọa độ VN-2000 (bảng tọa độ đỉnh, chép tọa độ) và WGS84 [lon, lat] (vẽ khớp ảnh nền vệ tinh / đường phố); `chu` = chủ đã ghép như
    GeoJSON của trang (xác minh → Bước 1 + quy chủ → bản vẽ), `chu_ban_do` = chủ ghi trên bản vẽ; `dia_chi`, `trang_thai`, `mau` (màu tô
    theo trạng thái Bước 1) như GeoJSON."""
    BD, _, _ = error()
    file, view, items, join_b1 = _phone_format(session, db, way, ma_bo)
    name = [x.strip() for x in str(sheet_count).split(',') if x.strip()]
    if not name or len(name) > MAX_MANY_SHEETS:
        raise wrong('so_to', f'Mỗi lần xin từ 1 đến {MAX_MANY_SHEETS} tờ.')
    name = [inside(t, list(items), 'so_to', 'Không có tờ này — tải lại danh sách tờ.') for t in name]
    timestamp = repr(_timestamp(session, db.id)) if join_b1 else ''
    data_value = data(session, db.id) if join_b1 else None
    # Thân từng tờ đóng gói nhớ như nhieu_to: app xin lại cùng lô tờ (tải lại/kiểm phien_ban) thì khỏi ghép + JSON
    # lại 40 tờ (đo giả lập 21/12/2026: ~57 ms/lượt 40 tờ × 50 thửa, tờ thật đa giác nhiều đỉnh còn hơn). Khóa mang
    # mốc dữ liệu ghép (qua moc) + sha256 tờ: Bước 1/quy chủ/bản vẽ đổi là khóa đổi, không trả bản cũ.
    out = []
    for t in name:
        m, tc, receive = items[t]
        id_, sha = file[(m, tc)]
        key = (db.id, timestamp, id_, sha, t, receive, m, tc, bool(view['cach']))
        with _KEY:
            b = _CACHE_DT.get(key)
            if b is not None:
                _CACHE_DT.move_to_end(key)
        if b is None:
            tj = read_sheet(session, id_, sha)
            parcel = BD.merge_parcels(BD.two_level_sheet(tj, t) if view['cach'] else tj, data_value['gd1'] if data_value else {}, data_value['cap_nhat'] if data_value else {})
            b = _json({'to': t, 'nhan': receive, 'bo': m, 'to_cu': tc, 'loi': tj.get('loi') or '', 'phien_ban': _phone_version(sha, timestamp, t),
                    'thua': [{'so_thua': x['so_thua'], 'so_khac': ', '.join(str(s) for s in x.get('so_khac') or []),
                              'ma_loai_dat': x.get('ma_loai_dat') or '', 'dien_tich': x.get('dien_tich'), 'dien_tich_tinh': x.get('dien_tich_tinh'),
                              'chu': x['chu_xac_minh'] or x['chu_gd1'] or x.get('chu') or '', 'chu_ban_do': x.get('chu') or '',
                              'dia_chi': x['dia_chi_gd1'] or x.get('dia_chi') or '', 'ghi_chu': x.get('ghi_chu') or '',
                              'canh_bao': x.get('canh_bao') or '', 'vn2000': x['vn2000'], 'wgs84': x.get('wgs84') or [],
                              'trang_thai': x['trang_thai'], 'mau': x['mau']} for x in parcel if x.get('vn2000')]})
            with _KEY:
                _CACHE_DT[key] = b
                while len(_CACHE_DT) > MAX_COMPACT_CACHE:
                    _CACHE_DT.popitem(last=False)
        out.append(b)
    return b'{"to":[' + b','.join(out) + b']}'


# ------------------------------------------------------------------------------------------------------------ thẻ thửa + quy chủ
def find_parcel(session, db, sheet_count, ma, way=''):
    """(JSON tờ lớp chính kèm 'ma_bo', thửa có mã ma) như _tim_thua của máy: theo bộ — tờ của bộ chính; cach=hai_cap — so_to là tờ 2 cấp,
    bản vẽ bộ nguồn đầu mang số tờ 2 cấp (mã thửa = khóa Bước 1). Tờ / thửa ngoài danh sách → 422."""
    BD, _, paths = error()
    bo, by_remove, file = sets(session, db.id)
    _need_set(bo)
    hc = two_level(db, bo, by_remove, way)
    if hc:
        sheet_count = inside(sheet_count, [str(t) for t in paths.sort_sheets(hc)], 'so_to')
        ma_bo, to_file = hc[sheet_count][0]['bo'], hc[sheet_count][0]['to_cu']
        tj = BD.two_level_sheet(read_sheet(session, *file[(ma_bo, to_file)]), sheet_count)
    else:
        ma_bo = bo['chinh']
        sheet_count = inside(sheet_count, by_remove[ma_bo], 'so_to')
        tj = read_sheet(session, *file[(ma_bo, sheet_count)])
    ma = unicodedata.normalize('NFC', str(ma or '')).strip()
    t = next((x for x in tj.get('thua') or [] if x.get('so_thua') is not None and BD.parcel_key(tj['to'], x['so_thua']) == ma), None)
    if not ma or t is None:
        raise wrong('ma', f'Không có thửa {ma[:30]} trên tờ {sheet_count} — tải lại trang rồi chọn lại.')
    return {**tj, 'ma_bo': ma_bo}, t


def _card(session, db, data, tj, t):
    """Dữ liệu tab Quy chủ của một thửa bộ chính (dạng the của máy, che_do 'trung_tam'): ô = Tên chủ / Ghi chú đã phủ quy chủ; lý do
    không sửa được (TDP khác khi đang chọn một TDP); 'ngoai_ds' — thửa không có trong Bước 1: vẫn sửa được, tên chỉ để nhận diện; sửa
    lần cuối lúc / bởi ai (sửa trên máy chủ). 'don' = ba ô tab Tiến độ đơn (13/12/2026), đọc từ cùng nguồn (gd1 đã phủ / ngoài danh sách)."""
    BD, _, _ = error()
    ma = BD.parcel_key(tj['to'], t['so_thua'])
    g = BD.merge_parcels({'to': tj['to'], 'thua': [t]}, data['gd1'], data['cap_nhat'], data['tdp'])[0]
    r = data['gd1'].get(ma)
    cn = data['cap_nhat'].get(ma) or {}
    out = {'ma': ma, 'to': str(tj['to']), 'so_thua': t['so_thua'], 'trang_thai': g['trang_thai'], 'tdp': g['tdp'], 'che_do': 'trung_tam',
           'chu_b1': g['chu_gd1'], 'sheet': g['sheet_nguon'], 'ly_do': '', 'sua_luc': cn.get('Cập nhật lúc', ''), 'phien': '',
           'o': {'chu': '', 'ghi_chu': ''}, 'don': {'trang_thai': '', 'in_lai': '', 'ghi_chu_don': ''}, 'ghi_nen': None, 'sua_boi': '', 'ngoai_ds': r is None}
    if g['trang_thai'] == 'TDP khác':
        out['ly_do'] = 'tdp_khac'
    elif r is None:
        n = data['ngoai'].get(ma) or {}
        out['o'] = {k: BD.T.normalize_register(n.get(c)) for k, c in CELL_OWNER_ASSIGNMENT.items()}
        out['don'] = {k: BD.T.normalize_register(n.get(c)) for k, c in CELL_FORM_STATUS.items()}
    else:
        out['phien'] = data['dot'].get(r.get('TDP', ''), '')
        out['o'] = {k: BD.T.normalize_register(r.get(c)) for k, c in CELL_OWNER_ASSIGNMENT.items()}
        out['don'] = {k: BD.T.normalize_register(r.get(c)) for k, c in CELL_FORM_STATUS.items()}
    # người sửa trên máy chủ — chỉ khi giá trị đang hiện là của lần sửa đó (máy quản trị sửa muộn hơn thì không nêu tên)
    edit = session.execute(select(M.User.ho_ten, M.User.email, M.OwnerAssignmentEdit.gia_tri)
                        .join(M.OwnerAssignmentEdit, M.OwnerAssignmentEdit.nguoi_dung_id == M.User.id)
                        .where(M.OwnerAssignmentEdit.dia_ban_id == db.id, M.OwnerAssignmentEdit.ma_to_thua == ma)).first()
    if edit:
        show = ((data['ngoai'] if out['ngoai_ds'] else data['moi_nk']).get(ma) or {}).get('luc') or {}
        if any(show.get(c) == l for c, l in ((edit.gia_tri or {}).get('luc') or {}).items()):
            out['sua_boi'] = edit.ho_ten or edit.email.split('@')[0]
    return out


def parcel_card(session, db, sheet_count, ma, way='', tdp=''):
    """Như GET /api/ban-do/thua của máy: mở tab Quy chủ của thẻ thửa. Không ghi gì."""
    tdp = choose_tdp(session, db, tdp)
    tj, t = find_parcel(session, db, sheet_count, ma, way)
    return _card(session, db, data(session, db.id, tdp), tj, t)


def _props(data, tj, t):
    """Thuộc tính GeoJSON mới của thửa vừa lưu (trang vá tại chỗ) — như _props của máy."""
    BD, _, _ = error()
    p = BD.geojson(BD.merge_parcels({'to': tj['to'], 'thua': [t]}, data['gd1'], data['cap_nhat'], data['tdp']), tj['ma_bo'])['features']
    return p[0]['properties'] if p else None


def parcel_lock(session, db_id, ma):
    """Khóa tư vấn theo thửa, giữ tới hết giao dịch: hai lượt ghi quy chủ cùng thửa đi lần lượt (người sau đọc giá trị của người trước)."""
    session.execute(text('SELECT pg_advisory_xact_lock(hashtext(:k))'), {'k': f'quy_chu:{db_id}:{ma}'})


def write_owner_assignment_edit(session, user, db_id, ma, place, before, after):
    """Chỗ ghi quy chủ trên máy chủ, dùng chung cho thẻ thửa trang Bản đồ (luu_quy_chu: Tên chủ / Ghi chú) và trang Nhập đơn
    (trung_tam/chu_don.py: Thông tin chủ): các cột `sau` ({cột của COT_QUY_CHU: giá trị mới}) của thửa `ma` vào quy_chu_sua (một dòng
    mỗi thửa; 'luc' theo cột = bây giờ, giờ Việt Nam; noi = {'TDP', 'Phiên', 'Sheet'} của thửa lúc sửa; tăng phien_ban) + nhật ký (`truoc`
    / `sau` từng cột) + sự kiện 'quy_chu' (trang đang mở đọc lại thửa). Bên gọi giữ khoa_thua trước khi đọc giá trị để so. Dòng đang
    giữ tên của thửa lúc còn ngoài danh sách phân loại (Sheet = NGOAI_DS) mà nay ghi như thửa trong danh sách (hay ngược lại): bỏ các cột
    cũ — tên để nhận diện không thành quy chủ của danh sách. Trừ ba cột trạng thái đơn: tiến độ đơn không phụ thuộc quy chủ / danh sách,
    giữ lại cả giá trị lẫn 'luc' của chúng khi thửa đổi phía (13/12/2026)."""
    time = datetime.now(VN_TIME).strftime('%Y-%m-%d %H:%M:%S')
    row = session.execute(select(M.OwnerAssignmentEdit).where(M.OwnerAssignmentEdit.dia_ban_id == db_id, M.OwnerAssignmentEdit.ma_to_thua == ma)).scalar_one_or_none()
    g = dict(row.gia_tri) if row is not None else {}
    if (g.get('Sheet') == OUTSIDE_LIST) != (place.get('Sheet') == OUTSIDE_LIST):
        keep = {c: g[c] for c in CELL_FORM_STATUS.values() if c in g}
        keep_time = {c: v for c, v in (g.get('luc') or {}).items() if c in CELL_FORM_STATUS.values()}
        g = {**keep, 'luc': keep_time} if keep or keep_time else {}
    g.update({'luc': dict(g.get('luc') or {}), **place})
    for column, v in after.items():
        g[column] = v
        g['luc'][column] = time
    if row is None:
        session.add(M.OwnerAssignmentEdit(dia_ban_id=db_id, ma_to_thua=ma, gia_tri=g, nguoi_dung_id=user.user.id))
    else:
        row.gia_tri, row.nguoi_dung_id, row.phien_ban, row.sua_luc = g, user.user.id, row.phien_ban + 1, func.now()
    session.flush()
    nhat_ky.write(session, user, 'sua', 'quy_chu', ma, before=before, after=after, locality_id=db_id)
    dong_bo.emit(session, 'sua', 'quy_chu', ma, db_id, {'ma': ma, 'cot': list(after)})


def other_hamlet_message(db, name):
    """Câu 422 khi thửa thuộc thôn / TDP khác ô đang chọn — chữ thôn theo cấp địa bàn (#1677): xã / chưa biết cấp "thôn",
    phường "TDP", đặc khu "thôn / TDP" (cap_dia_ban). Bản Rust: tuyen_ghi/quy_chu.rs cau_tdp_khac."""
    t, first = cap_dia_ban.hamlet(db), cap_dia_ban.first_hamlet(db)
    return f'Thửa thuộc {t} {name} — ngoài {first} đang chọn. Đổi {t} ở ô Địa bàn làm việc đầu trang để cập nhật.'


def save_owner_assignment(session, user, db, sheet_count, ma, value, root, way='', tdp=''):
    """Như PUT /api/ban-do/quy-chu của máy (chế độ máy): chỉ ô đổi so với lúc mở thẻ (so bằng T.normalize_register); ô đổi mà giá trị hiện có khác
    lúc mở thẻ (người khác vừa sửa) → 409 du_lieu_doi kèm `xung_dot` + `the` mới, không ghi. Khóa tư vấn theo thửa (pg_advisory_xact_lock,
    giữ tới hết giao dịch): hai người lưu cùng thửa thì người sau đọc giá trị của người trước rồi mới so. Ghi quy_chu_sua + nhật ký (trước
    / sau từng cột) + sự kiện 'quy_chu' (trang khác đang mở đọc lại thửa). Thửa không có trong danh sách phân loại (18/11/2026): ghi với
    Sheet = NGOAI_DS (tên để nhận diện — không vào Bước 1 / Cần quy chủ / Tiến độ). → {'da_luu', 'cau', 'the', 'thua', 'xung_dot'}."""
    BD, _, _ = error()
    for k in (*value, *root):
        if k not in CELL_OWNER_ASSIGNMENT:
            raise wrong('gia_tri', f'Ô "{str(k)[:30]}" không sửa được từ bản đồ.')
    if any(len(str(v)) > LONG_OWNER_ASSIGNMENT_CELL for v in value.values()):
        raise wrong('gia_tri', f'Mỗi ô tối đa {LONG_OWNER_ASSIGNMENT_CELL} ký tự.')
    tdp = choose_tdp(session, db, tdp)
    tj, t = find_parcel(session, db, sheet_count, ma, way)
    ma = BD.parcel_key(tj['to'], t['so_thua'])
    parcel_lock(session, db.id, ma)
    data_value = data(session, db.id, tdp, cache=False)
    card = _card(session, db, data_value, tj, t)
    if card['ly_do'] == 'tdp_khac':
        raise ApiError(422, 'khong_sua_duoc', other_hamlet_message(db, card['tdp']))
    new = {k: BD.T.normalize_register(v) for k, v in value.items()}
    root = {k: BD.T.normalize_register(root.get(k, '')) for k in CELL_OWNER_ASSIGNMENT}
    change = [k for k in CELL_OWNER_ASSIGNMENT if k in new and new[k] != root[k]]
    if not change:
        return {'da_luu': [], 'cau': '', 'the': card, 'thua': None, 'xung_dot': []}
    xd = [{'o': k, 'cot': CELL_OWNER_ASSIGNMENT[k], 'hien_tai': card['o'][k]} for k in change if card['o'][k] != root[k]]
    if xd:
        raise ApiError(409, DATA_CHANGED, '; '.join(f'Không lưu "{x["cot"]}": người khác vừa sửa — giờ là "{x["hien_tai"]}"' for x in xd)
                     + '. Ô đã nạp lại giá trị mới, sửa lại nếu cần.', xung_dot=xd, the=card)
    r = data_value['gd1'].get(ma)
    place = {'TDP': '', 'Phiên': '', 'Sheet': OUTSIDE_LIST} if r is None else {'TDP': r.get('TDP', ''), 'Phiên': card['phien'], 'Sheet': r.get('Sheet nguồn', '')}
    write_owner_assignment_edit(session, user, db.id, ma, place,
                    before={CELL_OWNER_ASSIGNMENT[k]: root[k] for k in change}, after={CELL_OWNER_ASSIGNMENT[k]: new[k] for k in change})
    dl2 = data(session, db.id, tdp, cache=False)
    return {'da_luu': [CELL_OWNER_ASSIGNMENT[k] for k in change], 'cau': f'Đã lưu thửa {ma}', 'the': _card(session, db, dl2, tj, t), 'thua': _props(dl2, tj, t),
            'xung_dot': []}


def save_form_status(session, user, db, sheet_count, ma, value, root, way='', tdp=''):
    """Như luu_quy_chu nhưng cho tab Tiến độ đơn (13/12/2026, D1–D6): chỉ ô đổi so với lúc mở thẻ; ô đổi mà giá trị hiện khác lúc
    mở thẻ (người khác vừa sửa) → 409 du_lieu_doi kèm `xung_dot` + `the` mới, không ghi. 'trang_thai' phải là một trong TRANG_THAI_DON,
    'in_lai' một trong IN_LAI, 'ghi_chu_don' chữ tự do (tối đa O_QUY_CHU_DAI ký tự). Ghi quy_chu_sua + nhật ký + sự kiện 'quy_chu' như
    quy chủ (trang khác đang mở đọc lại thửa). → {'da_luu', 'cau', 'the', 'thua', 'xung_dot'}."""
    BD, _, _ = error()
    for k in (*value, *root):
        if k not in CELL_FORM_STATUS:
            raise wrong('gia_tri', f'Ô "{str(k)[:30]}" không sửa được từ bản đồ.')
    if any(len(str(v)) > LONG_OWNER_ASSIGNMENT_CELL for v in value.values()):
        raise wrong('gia_tri', f'Mỗi ô tối đa {LONG_OWNER_ASSIGNMENT_CELL} ký tự.')
    tdp = choose_tdp(session, db, tdp)
    tj, t = find_parcel(session, db, sheet_count, ma, way)
    ma = BD.parcel_key(tj['to'], t['so_thua'])
    parcel_lock(session, db.id, ma)
    data_value = data(session, db.id, tdp, cache=False)
    card = _card(session, db, data_value, tj, t)
    if card['ly_do'] == 'tdp_khac':
        raise ApiError(422, 'khong_sua_duoc', other_hamlet_message(db, card['tdp']))
    new = {k: BD.T.normalize_register(v) for k, v in value.items()}
    root = {k: BD.T.normalize_register(root.get(k, '')) for k in CELL_FORM_STATUS}
    if new.get('trang_thai', '') not in FORM_STATUS:
        raise wrong('gia_tri', f'Trạng thái đơn phải là một trong: {", ".join(repr(x) for x in FORM_STATUS[1:])}.')
    if new.get('in_lai', '') not in REPRINT:
        raise wrong('gia_tri', f'In lại phải là một trong: {", ".join(repr(x) for x in REPRINT[1:])}.')
    change = [k for k in CELL_FORM_STATUS if k in new and new[k] != root[k]]
    if not change:
        return {'da_luu': [], 'cau': '', 'the': card, 'thua': None, 'xung_dot': []}
    xd = [{'o': k, 'cot': CELL_FORM_STATUS[k], 'hien_tai': card['don'][k]} for k in change if card['don'][k] != root[k]]
    if xd:
        raise ApiError(409, DATA_CHANGED, '; '.join(f'Không lưu "{x["cot"]}": người khác vừa sửa — giờ là "{x["hien_tai"]}"' for x in xd)
                     + '. Ô đã nạp lại giá trị mới, sửa lại nếu cần.', xung_dot=xd, the=card)
    r = data_value['gd1'].get(ma)
    place = {'TDP': '', 'Phiên': '', 'Sheet': OUTSIDE_LIST} if r is None else {'TDP': r.get('TDP', ''), 'Phiên': card['phien'], 'Sheet': r.get('Sheet nguồn', '')}
    write_owner_assignment_edit(session, user, db.id, ma, place,
                    before={CELL_FORM_STATUS[k]: root[k] for k in change}, after={CELL_FORM_STATUS[k]: new[k] for k in change})
    dl2 = data(session, db.id, tdp, cache=False)
    return {'da_luu': [CELL_FORM_STATUS[k] for k in change], 'cau': f'Đã lưu trạng thái đơn thửa {ma}', 'the': _card(session, db, dl2, tj, t),
            'thua': _props(dl2, tj, t), 'xung_dot': []}


def change_status_form_batch(session, user, db, code_list, status=None, reprint=None):
    """Đổi trạng thái đơn / In lại cho các thửa ĐÃ CHỌN (17/12/2026, thay luật D4 chỉ 'đã kiểm, chưa ký' →
    'đã thu đơn' khiến hộp "Thửa của chủ này" không ấn được khi không thửa nào ở trạng thái đó): áp đúng giá trị
    người dùng chọn cho từng thửa được tick (một thửa hay hàng loạt như nhau), thửa đã đúng giá trị thì bỏ qua
    kèm lý do, thửa không có trong địa bàn bỏ qua. trang_thai/in_lai = None nghĩa là không đổi cột đó; '' = xóa
    đánh dấu. Mỗi thửa khóa tư vấn riêng theo thứ tự mã đã sắp; một giao dịch cho cả lượt.
    → {'da_chuyen', 'bo_qua', 'cau'}."""
    BD, _, _ = error()
    change = {}
    if status is not None:
        if status not in FORM_STATUS:
            raise wrong('trang_thai', f'Trạng thái đơn phải là một trong: {", ".join(repr(x) for x in FORM_STATUS[1:])}.')
        change['Trạng thái đơn'] = status
    if reprint is not None:
        if reprint not in REPRINT:
            raise wrong('in_lai', f'In lại phải là một trong: {", ".join(repr(x) for x in REPRINT[1:])}.')
        change['In lại'] = reprint
    if not change:
        raise wrong('trang_thai', 'Chưa chọn trạng thái đơn hay In lại để đổi.')
    if not code_list:
        raise wrong('ma', 'Chưa chọn thửa nào.')
    if len(code_list) > MAX_BATCH:
        raise wrong('ma', f'Tối đa {MAX_BATCH} thửa một lần.')
    code_list = sorted({BD.T.normalize_register(m) for m in code_list if BD.T.normalize_register(m)})
    if any(len(m) > 80 for m in code_list):
        raise wrong('ma', 'Mã tờ-thửa tối đa 80 ký tự.')
    data_value = data(session, db.id, '', cache=False)
    already_transfer, remove_through = [], []
    for ma in code_list:
        parcel_lock(session, db.id, ma)
        rec = data_value['gd1'].get(ma) or data_value['moi_nk'].get(ma) or data_value['ngoai'].get(ma)
        if rec is None:
            remove_through.append({'ma': ma, 'ly_do': 'Không có thửa này trong địa bàn.'})
            continue
        before = {column: BD.T.normalize_register(rec.get(column)) for column in change}
        after = {column: v for column, v in change.items() if before[column] != v}
        if not after:
            remove_through.append({'ma': ma, 'ly_do': 'Đã đúng giá trị đã chọn — không cần đổi.'})
            continue
        sheet = rec.get('Sheet nguồn') or rec.get('Sheet') or OUTSIDE_LIST
        write_owner_assignment_edit(session, user, db.id, ma,
                        {'TDP': rec.get('TDP', ''), 'Phiên': data_value['dot'].get(rec.get('TDP', ''), ''), 'Sheet': sheet},
                        before={column: before[column] for column in after}, after=after)
        already_transfer.append(ma)
    description = ', '.join(f'{column} = "{v or "chưa đánh dấu"}"' for column, v in change.items())
    return {'da_chuyen': already_transfer, 'bo_qua': remove_through,
            'cau': f'Đã đổi {len(already_transfer)} thửa ({description})' + (f', bỏ qua {len(remove_through)} thửa' if remove_through else '')}


def apply_pull_sheet(session, user, db, tdp, will_pull):
    """Áp các ô kéo từ sheet TDP Drive về CSDL (đồng bộ hai chiều 17/12/2026): se_keo từ
    dong_bo_tdp.ke_hoach_keo_sheet [{ma, cot_csdl, tren_sheet, phia_csdl}]. Chỉ ghi thửa có trong danh sách
    phân loại thuộc đúng TDP; khóa từng thửa, ghi quy_chu_sua + nhật ký + sự kiện như sửa trên bản đồ.
    → {'da_keo': [mã], 'bo_qua': [{ma, ly_do}]}."""
    BD, _, _ = error()
    data_value = data(session, db.id, '', cache=False)
    by_code = {}
    for x in will_pull:
        by_code.setdefault(x['ma'], {})[x['cot_csdl']] = x
    pulled, remove_through = [], []
    for ma in sorted(by_code):
        parcel_lock(session, db.id, ma)
        rec = data_value['gd1'].get(ma)
        if rec is None or BD.T.normalize_register(rec.get('TDP')) != tdp:
            remove_through.append({'ma': ma, 'ly_do': f'Thửa không thuộc TDP {tdp} trong danh sách phân loại — không kéo về.'})
            continue
        before = {column: BD.T.normalize_register(rec.get(column)) for column in by_code[ma]}
        after = {column: x['tren_sheet'] for column, x in by_code[ma].items() if before[column] != x['tren_sheet']}
        if not after:
            continue
        write_owner_assignment_edit(session, user, db.id, ma,
                        {'TDP': tdp, 'Phiên': data_value['dot'].get(tdp, ''), 'Sheet': rec.get('Sheet nguồn', '')},
                        before={column: before[column] for column in after}, after=after)
        pulled.append(ma)
    return {'da_keo': pulled, 'bo_qua': remove_through}

def owner_assignment_edit_list(session, db):
    """Quy chủ sửa trên máy chủ của địa bàn (bảng quy_chu_sua) cho day_len kéo về máy quản trị: [{'ma', 'gia_tri' (cột, 'luc', TDP,
    Phiên, Sheet), 'nguoi' (họ tên / phần trước @ của người sửa lần cuối)}] theo mã."""
    out = []
    for ma, g, full_name, email in session.execute(select(M.OwnerAssignmentEdit.ma_to_thua, M.OwnerAssignmentEdit.gia_tri, M.User.ho_ten, M.User.email)
                                              .outerjoin(M.User, M.User.id == M.OwnerAssignmentEdit.nguoi_dung_id)
                                              .where(M.OwnerAssignmentEdit.dia_ban_id == db.id).order_by(M.OwnerAssignmentEdit.ma_to_thua)):
        out.append({'ma': ma, 'gia_tri': g, 'nguoi': full_name or (email or '').split('@')[0]})
    return out


def log_line_from_server(items, log):
    """Chạy ở MÁY QUẢN TRỊ (day_len): ds = ds_quy_chu_sua của máy chủ, nhat_ky = dòng nhật ký quy chủ của máy (quy_chu.read_journal) →
    các dòng nhật ký cần thêm: mỗi cột đã sửa trên máy chủ một dòng (Thời điểm = lúc sửa trên máy chủ, Máy = "Máy chủ trung tâm · <người>",
    Cũ = giá trị mới nhất của cột đó trong nhật ký máy lúc kéo). Dòng đã có (cùng mã, cột, giá trị, thời điểm) không thêm lại — kéo bao
    nhiêu lần cũng vậy. "Mới nhất" vẫn theo cột Thời điểm (quy_chu.moi_nhat): máy sửa cùng cột muộn hơn thì bản của máy vẫn thắng."""
    import quy_chu as QC
    already_exists = {(d.get(QC.COLUMN_CODE), d.get('Cột'), d.get('Mới', ''), d.get('Thời điểm', '')) for d in log}
    show, show_outside = QC.latest(log), QC.outside_list(log)
    out = []
    for r in items:
        g = r['gia_tri'] or {}
        old = (show_outside if g.get('Sheet') == OUTSIDE_LIST else show).get(r['ma']) or {}
        for column, time in sorted((g.get('luc') or {}).items(), key=lambda x: x[1]):
            if column not in COLUMN_OWNER_ASSIGNMENT or column not in g or (r['ma'], column, g[column], time) in already_exists:
                continue
            out.append({'Thời điểm': time, 'Máy': f'Máy chủ trung tâm · {r["nguoi"]}' if r['nguoi'] else 'Máy chủ trung tâm',
                        'TDP': g.get('TDP', ''), 'Phiên': g.get('Phiên', ''), 'Sheet': g.get('Sheet', ''), QC.COLUMN_CODE: r['ma'], 'Cột': column,
                        'Cũ': old.get(column, ''), 'Mới': g[column]})
    return out


# ------------------------------------------------------------------------------------------------------------ đọc trên máy quản trị
def read_machine(root, ma):
    """Bản đồ của địa bàn `ma` trong thư mục dự án `goc` (chạy ở máy quản trị — lệnh day_len) → {'chinh', 'bo': [{'ma', 'ten', 'mau',
    'xa_cu'?, 'to': {tờ: đường dẫn JSON}}], 'phan_loai': [{'tdp', 'phien', 'luc', 'dong'}], 'quy_chu': {mã: …}, 'loi': [câu]}. Bộ theo
    bo_ban_do.json (config.read_map_set); Bước 1 = phiên mới nhất của từng TDP (paths.list_tdp, kể cả phiên chưa gắn TDP) đọc bằng
    BD.load_step1, 'luc' = lúc Bước 1 của phiên đó chạy ('thoi_gian' của phan_loai.json, giờ máy 'YYYY-MM-DDTHH:MM:SS'; '' khi không có) —
    máy chủ so với lượt Bước 1 chạy ở máy thợ (giu_buoc_1_may_tho); quy chủ = giá trị mới nhất của nhật ký quy chủ (quy_chu.moi_nhat) —
    đúng những thứ trang Bản đồ trên máy ghép."""
    BD, config, paths = error()
    import quy_chu as QC
    dd = config.paths(root, ma)
    cfg = config.read_map_set(dd['MAP_DIR'])
    out = {'chinh': cfg['chinh'], 'bo': [], 'phan_loai': [], 'quy_chu': {}, 'loi': []}
    for m, b in cfg['bo'].items():
        folder = config.map_set_folder(m, dd['INPUT_MAP'], dd['MAP_DIR'])['JSON']
        sheet = {f.stem: f for f in sorted(folder.glob('*.json'))} if folder.is_dir() else {}
        out['bo'].append({'ma': m, 'ten': b['ten'], 'mau': b['mau'], **({'xa_cu': b['xa_cu']} if 'xa_cu' in b else {}), 'to': sheet})
    for tdp, sessions in paths.list_tdp(include_unassigned=True, dot_dir=dd['BATCH_DIR']).items():
        f = config.batch_folder(sessions[0], dd['BATCH_DIR'])['CLASSIFICATION'] / config.CLASSIFICATION_FILE
        try:
            time = str(json.loads(f.with_name('phan_loai.json').read_text(encoding='utf-8')).get('thoi_gian') or '')
        except (OSError, ValueError, AttributeError):
            time = ''
        try:
            out['phan_loai'].append({'tdp': tdp, 'phien': sessions[0], 'luc': time, 'dong': BD.load_step1(f)})
        except (OSError, ValueError, KeyError) as e:
            out['loi'].append(f'Không đọc được kết quả Bước 1 phiên {sessions[0]}: {e}')
    try:
        out['quy_chu'] = latest_by_column(QC.read_journal(dd['MAP_JOURNAL']))
    except (OSError, ValueError) as e:
        out['loi'].append(f'Không đọc được nhật ký quy chủ: {e}')
    return out


def latest_by_column(log):
    """quy_chu.moi_nhat kèm 'luc' = {cột: Thời điểm của lần sửa cuối cột đó} — máy chủ ghép từng cột với phần sửa trên máy chủ theo lúc
    sửa (ghep_quy_chu); Thời điểm của thửa chỉ là lần sửa cuối của bất kỳ cột nào. Kèm tên của thửa ngoài danh sách phân loại
    (quy_chu.outside_list, mang 'Sheet' = NGOAI_DS — thửa đã có trong moi_nhat thì bỏ): bản web cũng thấy tên gõ trên máy."""
    import quy_chu as QC
    out = QC.latest(log)
    for ma, d in QC.outside_list(log).items():
        out.setdefault(ma, {**d, 'TDP': '', 'Phiên': '', 'Sheet': OUTSIDE_LIST})
    for d in QC._by_time(log):
        ma, column = d.get(QC.COLUMN_CODE), d.get('Cột')
        if ma in out and column in QC.COLUMN_EDIT and (d.get('Sheet') == OUTSIDE_LIST) == (out[ma].get('Sheet') == OUTSIDE_LIST):
            out[ma].setdefault('luc', {})[column] = d.get('Thời điểm', '')
    return out


# ------------------------------------------------------------------------------------------------------------ ghi (máy quản trị đẩy lên)
KEEP_SET = {'them': 'thêm trên bản web, máy này không có', 'sua': 'sửa trên bản web, khác bản của máy này',
          'bo': 'đã bỏ trên bản web', 'chinh': 'được đặt làm bộ chính trên bản web'}


def apply_set(session, db, main, list_remove, overwrite=False):
    """Thay danh sách bộ của địa bàn: ds_bo = [{'ma', 'ten', 'mau', 'xa_cu'?, 'to': [số tờ máy quản trị đang có]}] theo thứ tự. Bộ không
    còn → xóa (kèm tờ); tờ không còn trong 'to' → xóa. Chỉ so với các bộ đang dùng (bo_luc NULL).
    Bộ làm trên trang Quản trị của bản web (sua_web_luc — 18/11/2026, như khai báo địa bàn / danh sách đã làm) thì máy chủ GIỮ bản của nó,
    trừ khi ghi_de: bộ chỉ có trên máy chủ không bị xóa; bộ sửa trên web khác bản gửi lên không bị đè (tờ của nó cũng không bị xóa); bộ
    đã bỏ trên web không được tạo lại; bộ chính đặt trên web giữ. Mỗi chỗ giữ một dòng 'giu_may_chu' {ma, ten, ly_do: them | sua | bo |
    chinh}. ghi_de: thay bằng bản gửi lên như trước, xóa dấu web. → {'them', 'sua', 'xoa' (mã bộ), 'xoa_to' (số tờ đã xóa), 'giu_may_chu'}."""
    # theo id (01/12/2026; trước đó không ORDER BY — thứ tự 'xoa' / 'giu_may_chu' theo vị trí dòng trong bảng). Bản Rust: nhap.rs bo_dang_dung
    available = {b.ma: b for b in session.execute(select(M.MapSet).where(M.MapSet.dia_ban_id == db.id, M.MapSet.bo_luc.is_(None))
                                             .order_by(M.MapSet.id)).scalars()}
    bo_web = {b.ma: b for b in session.execute(select(M.MapSet).where(M.MapSet.dia_ban_id == db.id, M.MapSet.bo_luc.is_not(None),
                                                                     M.MapSet.sua_web_luc.is_not(None)).order_by(M.MapSet.id)).scalars()
              if b.ma not in available}
    result = {'them': [], 'sua': [], 'xoa': [], 'xoa_to': 0, 'giu_may_chu': []}
    keep_web = (lambda b: b is not None and b.sua_web_luc is not None and not overwrite)

    def giu(b, ly_do):
        result['giu_may_chu'].append({'ma': b.ma, 'ten': b.ten, 'ly_do': ly_do})
    new = {b['ma'] for b in list_remove}
    for ma, b in available.items():
        if ma not in new:
            if keep_web(b):
                giu(b, 'them')
                continue
            session.delete(b)
            result['xoa'].append(ma)
    session.flush()
    main_sv = next((b for b in available.values() if b.chinh and b.ma not in result['xoa']), None)
    if keep_web(main_sv) and main_sv.ma != main:
        if main_sv.ma in new:                         # bộ chỉ có trên máy chủ đã báo 'them'
            giu(main_sv, 'chinh')
        main = main_sv.ma
    for i, d in enumerate(list_remove):
        value = {'ten': d['ten'], 'mau': d['mau'], 'xa_cu': d.get('xa_cu'), 'thu_tu': i, 'chinh': d['ma'] == main}
        b = available.get(d['ma'])
        if b is None and d['ma'] in bo_web and not overwrite:
            giu(bo_web[d['ma']], 'bo')
            continue
        if keep_web(b):
            if any(getattr(b, k) != value[k] for k in ('ten', 'mau', 'xa_cu')):
                giu(b, 'sua')
            if b.chinh != value['chinh']:
                b.chinh = value['chinh']
                result['sua'].append(b.ma)
            continue                                   # tên / màu / xã cũ / thứ tự và tờ (máy thợ đọc) giữ bản máy chủ
        if b is not None and overwrite:
            b.sua_web_luc = None
        if b is None:
            b = M.MapSet(dia_ban_id=db.id, ma=d['ma'], **value)
            session.add(b)
            session.flush()
            result['them'].append(d['ma'])
        else:
            if any(getattr(b, k) != v for k, v in value.items()):
                for k, v in value.items():
                    setattr(b, k, v)
                b.sua_luc = func.now()
                result['sua'].append(d['ma'])
            r = session.execute(delete(M.MapSheet).where(M.MapSheet.bo_id == b.id, M.MapSheet.so_to.not_in([str(t) for t in d['to']])))
            result['xoa_to'] += r.rowcount or 0
    session.flush()
    return result


def other_sheet(session, db, by_remove):
    """theo_bo = {mã bộ: {tờ: sha256}} của máy quản trị → {mã bộ: [tờ máy chủ chưa có / sha256 khác]} (bộ chưa có trên máy chủ: mọi tờ)."""
    has = {}
    for ma, sheet_count, sha in session.execute(select(M.MapSet.ma, M.MapSheet.so_to, M.MapSheet.sha256).join(M.MapSheet, M.MapSheet.bo_id == M.MapSet.id)
                                         .where(M.MapSet.dia_ban_id == db.id, M.MapSet.bo_luc.is_(None))):
        has[(ma, sheet_count)] = sha
    # bộ máy chủ không nhận (đã bỏ trên bản web — ap_bo giữ bản máy chủ): không hỏi tờ
    build = set(session.execute(select(M.MapSet.ma).where(M.MapSet.dia_ban_id == db.id, M.MapSet.bo_luc.is_(None))).scalars())
    return {ma: [t for t, sha in items.items() if has.get((ma, str(t))) != sha] for ma, items in by_remove.items() if ma in build}


def sheet_root(tj):
    """Nguồn của một tờ trong JSON đủ (xuat_ban_do.py ghi): .dgn đọc ra tờ, lúc đọc, sha256 của .dgn lúc đọc, lỗi đọc → cột to_ban_do.goc (bảng
    file .dgn của trang Quản trị → Bộ bản đồ tính trạng thái như core.ban_do.danh_sach_dgn). Không nằm trong JSON gọn: sha256 của tờ (máy
    quản trị so để chỉ tải tờ đổi, app Bá Nin Quét so phien_ban) không đổi."""
    return {'nguon': str(tj.get('nguon') or ''), 'xuat_luc': str(tj.get('xuat_luc') or ''), 'sha_nguon': str(tj.get('sha_nguon') or ''),
            'loi': str(tj.get('loi') or '')[:300]}


def apply_sheet(session, db, ma_bo, sheet_count, sha256, place_build, root=None):
    """Ghi một tờ (nội dung gzip, đã kiểm sha256; goc: goc_to của JSON đủ — None = không đổi nguồn đang ghi). → 'them' | 'sua' |
    'khong_doi'. Bộ chưa có → ApiError 404."""
    b = session.execute(select(M.MapSet).where(M.MapSet.dia_ban_id == db.id, M.MapSet.ma == ma_bo, M.MapSet.bo_luc.is_(None))).scalar_one_or_none()
    if b is None:
        raise ApiError(404, 'khong_co', f'Chưa có bộ "{ma_bo}" trên máy chủ — đẩy danh sách bộ trước.')
    try:
        sha, tj = unpack_sheet(place_build)
    except ValueError as e:
        raise wrong('noi_dung', f'Tờ {sheet_count}: {e}.') from None
    if sha != sha256:
        raise ApiError(422, 'sai_sha256', f'Tờ {sheet_count}: nội dung không khớp sha256 — đẩy lại.')
    t = session.execute(select(M.MapSheet).where(M.MapSheet.bo_id == b.id, M.MapSheet.so_to == sheet_count)).scalar_one_or_none()
    if t is not None and t.sha256 == sha:
        if root is not None and t.goc != root:            # đọc lại ra đúng tờ cũ (vd .dgn đổi tên): nội dung giữ, nguồn theo lần đọc mới
            t.goc = root
        return 'khong_doi'
    if t is None:
        session.add(M.MapSheet(bo_id=b.id, so_to=sheet_count, sha256=sha, noi_dung=place_build, so_thua=len(tj['thua']), goc=root))
        return 'them'
    t.sha256, t.noi_dung, t.so_thua, t.sua_luc = sha, place_build, len(tj['thua']), func.now()
    if root is not None:
        t.goc = root
    return 'sua'


def apply_classification(session, db, tdp_list, owner_assignment):
    """Thay kết quả Bước 1 + quy chủ của địa bàn. cac_tdp = [{'tdp', 'phien', 'dong': {Mã tờ-thửa: dòng nap_gd1}}] theo thứ tự TDP;
    quy_chu = {Mã tờ-thửa: giá trị mới nhất trong nhật ký (quy_chu.moi_nhat)}. → {'so_thua', 'so_tdp', 'so_quy_chu'}."""
    session.execute(delete(M.ParcelClassification).where(M.ParcelClassification.dia_ban_id == db.id))
    session.execute(delete(M.ParcelOwnerAssignment).where(M.ParcelOwnerAssignment.dia_ban_id == db.id))
    row = [{'dia_ban_id': db.id, 'tdp': d['tdp'], 'thu_tu_tdp': i, 'phien': d['phien'], 'ma_to_thua': ma, 'gia_tri': gt}
            for i, d in enumerate(tdp_list) for ma, gt in d['dong'].items()]
    for first in range(0, len(row), 2000):
        session.execute(insert(M.ParcelClassification), row[first:first + 2000])
    qc = [{'dia_ban_id': db.id, 'ma_to_thua': ma, 'gia_tri': gt} for ma, gt in owner_assignment.items()]
    for first in range(0, len(qc), 2000):
        session.execute(insert(M.ParcelOwnerAssignment), qc[first:first + 2000])
    return {'so_thua': len(row), 'so_tdp': len(tdp_list), 'so_quy_chu': len(qc)}


# ------------------------------------------------------------------------------------------------------------ hậu kiểm nhầm số thửa (#1115)
MAX_MISMATCH_WARNING = 100              # số dòng cảnh báo trả kèm một lượt import (tổng vẫn đếm đủ ở 'so')
AREA_MISMATCH_M2 = 1.0                 # như ui/core/ban_do.LECH_DIEN_TICH_*: diện tích coi là khớp khi lệch không quá 1 m² hoặc 1 %
AREA_MISMATCH_RATIO = 0.01


def _parcel_number_original(v):
    """Số thửa của đa giác / so_khac → int; dạng lạ (chữ không phải số, số thập phân, bool) → None."""
    if isinstance(v, bool):
        return None
    if isinstance(v, int):
        return v
    if isinstance(v, float) and v.is_integer() and abs(v) < 2**53:
        return int(v)
    if isinstance(v, str) and v.strip().isascii() and v.strip().isdigit():
        return int(v.strip())
    return None


def _area_number(v):
    """Diện tích nhãn của đa giác / cột Diện tích của phân loại → float dương; chữ '473,5' / '1.234,5' đọc như số thập phân Việt;
    dạng lạ / không dương / không hữu hạn → None."""
    if isinstance(v, bool):
        return None
    if isinstance(v, str):
        s = ''.join(v.split())
        if '_' in s:
            return None
        if ',' in s and '.' in s:
            s = s.replace('.', '').replace(',', '.')
        elif ',' in s:
            s = s.replace(',', '.')
        try:
            v = float(s)
        except ValueError:
            return None
    if not isinstance(v, (int, float)):
        return None
    v = float(v)
    return v if math.isfinite(v) and v > 0 else None


def parcel_number_mismatch_inside_sheet(bo, sheet, to_bo, parcel_list, classification):
    """Đa giác nghi gán nhầm số thửa trong một tờ lớp chính (#1115, rà soát Việt Yên 16/12/2026: 48 mẫu chắc chắn, vd tờ 345 đa giác
    473,5 m² gán 246 trong khi phân loại chỉ có 345_249): so_thua KHÔNG có trong phan_loai ({Mã tờ-thửa: dòng Bước 1}) nhưng một số
    trong so_khac có trong phan_loai và diện tích nhãn của đa giác khớp cột Diện tích của số đó (lệch ≤ 1 m² hoặc ≤ 1 %); đa giác
    không có diện tích nhãn (nhãn diện tích nằm ngoài / level khác) thì đối chiếu bằng diện tích tính từ hình học
    (dien_tich_tinh) — trước đây các đa giác đó bị bỏ qua lặng lẽ dù so_khac khớp phân loại. so_thua đã
    khớp phân loại thì không cảnh báo dù so_khac cũng khớp. → [{'bo', 'to' (tờ hiện / 2 cấp), 'to_bo' (tờ trong bộ), 'so_thua',
    'so_khac' (số khớp), 'dien_tich'}] theo thứ tự đa giác / so_khac. Bản Rust: tuyen_ghi/nhap_hau_kiem.rs."""
    BD = error()[0]
    out = []
    for t in parcel_list or []:
        if not isinstance(t, dict):
            continue
        number = _parcel_number_original(t.get('so_thua'))
        if number is None or BD.parcel_key(sheet, number) in classification:
            continue
        dt = _area_number(t.get('dien_tich'))
        if dt is None:
            dt = _area_number(t.get('dien_tich_tinh'))   # không nhãn diện tích: hình học đa giác là số đối chiếu còn lại
        if dt is None or not isinstance(t.get('so_khac'), list):
            continue
        already_evaluate = set()
        for other in t['so_khac']:
            k = _parcel_number_original(other)
            if k is None or k == number or k in already_evaluate:
                continue
            already_evaluate.add(k)
            row = classification.get(BD.parcel_key(sheet, k))
            dt_pl = _area_number(row.get('Diện tích')) if isinstance(row, dict) else None
            if dt_pl is not None and (abs(dt - dt_pl) <= AREA_MISMATCH_M2
                                      or abs(dt - dt_pl) <= AREA_MISMATCH_RATIO * max(dt, dt_pl)):
                out.append({'bo': bo, 'to': str(sheet), 'to_bo': str(to_bo), 'so_thua': number, 'so_khac': k, 'dien_tich': dt})
    return out


def _key_sheet(t):
    """Khóa xếp tờ: tờ số trước (theo giá trị), tờ chữ sau — hậu kiểm #1115 ở máy chủ và dry-run ở máy quản trị xếp như nhau."""
    return (0, int(t), '') if str(t).isascii() and str(t).isdigit() else (1, 0, str(t))


def mismatch_warning_parcel_number(session, db, all_sheet=None):
    """Hậu kiểm sau import bản đồ / phân loại (#1115): đối chiếu tờ lớp chính (nguồn đầu của tờ 2 cấp khi địa bàn xem hai cấp, không thì
    bộ chính — đúng lớp ghép Bước 1 ở mot_to) với phan_loai_thua đang có. cac_to = [(mã bộ, tờ trong bộ)] vừa import thì chỉ xét các
    tờ đó thuộc lớp chính; None = mọi tờ lớp chính (lượt thay phân loại). Chỉ cảnh báo, không chặn import: số đúng nằm ở so_khac thì
    đọc lại .dgn rồi đẩy lại, không sửa tay CSDL. Tờ hỏng không giải nén được thì bỏ qua (lỗi tờ đã báo ở trang Bản đồ).
    → {'so': tổng số đa giác nghi nhầm, 'ds': tối đa CANH_BAO_NHAM_TOI_DA dòng của nham_so_thua_trong_to, xếp theo tờ / bộ / số}."""
    classification = {}
    for ma, gt in session.execute(select(M.ParcelClassification.ma_to_thua, M.ParcelClassification.gia_tri)
                                .where(M.ParcelClassification.dia_ban_id == db.id)
                                .order_by(M.ParcelClassification.thu_tu_tdp, M.ParcelClassification.id)):
        classification.setdefault(ma, gt)
    if not classification:
        return {'so': 0, 'ds': []}
    BD = error()[0]
    bo, by_remove, file = sets(session, db.id)
    hc = BD.two_level_sheets(bo, by_remove, convert(db))
    if hc:
        layer_main = [(ng[0]['bo'], ng[0]['to_cu'], sheet_show) for sheet_show, ng in hc.items()]
    elif bo['chinh']:
        layer_main = [(bo['chinh'], t, t) for t in by_remove[bo['chinh']]]
    else:
        layer_main = []
    if all_sheet is not None:
        can = {(str(b), str(t)) for b, t in all_sheet}
        layer_main = [x for x in layer_main if (x[0], str(x[1])) in can]
    items = []
    for ma_bo, to_bo, sheet_show in sorted(layer_main, key=lambda x: (_key_sheet(x[2]), x[0])):
        try:
            tj = read_sheet(session, *file[(ma_bo, str(to_bo))])
        except (KeyError, ValueError, OSError):
            continue
        items += parcel_number_mismatch_inside_sheet(ma_bo, sheet_show, to_bo, tj.get('thua'), classification)
    items.sort(key=lambda d: (_key_sheet(d['to']), d['bo'], d['so_thua'], d['so_khac']))
    return {'so': len(items), 'ds': items[:MAX_MISMATCH_WARNING]}


def check_parcel_number_mismatch_machine(root, ma):
    """Dry-run hậu kiểm nhầm số thửa (#1115) ngay trên máy quản trị — CHỈ ĐỌC file của máy này (doc_may: tờ JSON đã đọc từ .dgn +
    kết quả Bước 1 mới nhất từng TDP + quy đổi tờ trong dia_ban.json), không gọi máy chủ, không ghi file, không sửa CSDL: chạy trước
    khi đẩy để biết tờ nào phải đọc lại .dgn, chạy lại sau khi đọc lại để chắc mẫu đã hết rồi mới day_len thật. Lớp chính + tiêu chí
    đúng như canh_bao_nham_so_thua ở máy chủ (nguồn đầu tờ 2 cấp / bộ chính; phân loại trùng mã thì TDP đứng trước thắng như thứ tự
    ap_phan_loai ghi). Khác máy chủ: trả ĐỦ danh sách (không cắt CANH_BAO_NHAM_TOI_DA) gom theo tờ kèm nguồn .dgn của tờ để làm
    checklist đọc lại, và tờ lớp chính đang mang 'loi' (vd Bích Động tờ 100 trùng số thửa đa số) cũng vào checklist dù không mẫu nào
    khớp tiêu chí diện tích. Tờ JSON hỏng / không đọc được Bước 1 thì ghi vào 'loi' chứ không bỏ qua lặng lẽ như máy chủ.
    → {'so', 'ds' (đủ, xếp như máy chủ), 'theo_to': [{'bo', 'to', 'to_bo', 'nguon', 'loi_to', 'ds'}] chỉ tờ có mẫu hoặc có loi_to,
    'so_to_kiem', 'so_phan_loai', 'loi': [câu]}."""
    BD, config, _ = error()
    bd = read_machine(root, ma)
    classification = {}
    for d in bd['phan_loai']:
        for ma_tt, gt in d['dong'].items():
            classification.setdefault(ma_tt, gt)
    bo = {'chinh': bd['chinh'], 'bo': {b['ma']: {k: v for k, v in b.items() if k not in ('ma', 'to')} for b in bd['bo']}}
    by_remove = {b['ma']: list(b['to']) for b in bd['bo']}
    file = {(b['ma'], str(t)): f for b in bd['bo'] for t, f in b['to'].items()}
    dd = config.paths(root, ma)
    hc = BD.two_level_sheets(bo, by_remove, config.convert_sheet(ma, dd['LOCALITY_PATH']))
    if hc:
        layer_main = [(ng[0]['bo'], ng[0]['to_cu'], sheet_show) for sheet_show, ng in hc.items()]
    elif bd['chinh']:
        layer_main = [(bd['chinh'], t, t) for t in by_remove.get(bd['chinh'], [])]
    else:
        layer_main = []
    error_list = [c for c in bd['loi'] if 'Bước 1' in c]   # lỗi nhật ký quy chủ của doc_may không dính hậu kiểm này
    by_sheet, items = [], []
    if not classification:
        error_list.append('chưa đọc được kết quả Bước 1 nào trên máy này — không có phân loại để đối chiếu')
    for ma_bo, to_bo, sheet_show in sorted(layer_main, key=lambda x: (_key_sheet(x[2]), x[0])):
        f = file.get((ma_bo, str(to_bo)))
        try:
            tj = json.loads(f.read_text(encoding='utf-8')) if f else None
        except (OSError, ValueError) as e:
            error_list.append(f'tờ {to_bo} (bộ {ma_bo}) hỏng: {e}')
            continue
        if not isinstance(tj, dict):
            error_list.append(f'tờ {to_bo} (bộ {ma_bo}): JSON tờ không phải object')
            continue
        sample = parcel_number_mismatch_inside_sheet(ma_bo, sheet_show, to_bo, tj.get('thua'), classification) if classification else []
        sample.sort(key=lambda d: (d['so_thua'], d['so_khac']))
        error_sheet = str(tj.get('loi') or '')
        if sample or error_sheet:
            by_sheet.append({'bo': ma_bo, 'to': str(sheet_show), 'to_bo': str(to_bo), 'nguon': str(tj.get('nguon') or ''),
                            'loi_to': error_sheet, 'ds': sample})
            items += sample
    items.sort(key=lambda d: (_key_sheet(d['to']), d['bo'], d['so_thua'], d['so_khac']))
    return {'so': len(items), 'ds': items, 'theo_to': by_sheet, 'so_to_kiem': len(layer_main),
            'so_phan_loai': len(classification), 'loi': error_list}


# Checklist CSV đọc lại .dgn (#1115): xuất từ đúng kết quả kiem_nham_so_thua_may ở trên để máy quản trị mở Excel / lọc theo tờ
# mà đọc lại từng tờ, tick cột cuối. Chỉ bản Python có đường này: dry-run --kiem-nham-so-thua vốn chỉ đọc file của máy quản trị và
# bản Rust day-len đã nhường cờ đó cho Python (mã 75, như --keo-ra-soat) nên không có bản Rust của CSV để giữ parity — tiêu chí
# hậu kiểm hai bản vẫn khóa nhau ở nham_so_thua_trong_to / nhap_hau_kiem.rs, CSV chỉ trình bày lại kết quả, không xét lại mẫu.
COLUMN_CHECKLIST_PARCEL_NUMBER_MISMATCH = (
    ('dia_ban', 'Địa bàn'), ('bo', 'Bộ bản đồ'), ('to', 'Tờ hiện'), ('to_bo', 'Tờ trong bộ'),
    ('nguon_dgn', 'Nguồn .dgn'), ('loai_canh_bao', 'Loại cảnh báo'),
    ('so_thua_dang_gan', 'Thửa đang gán'), ('so_khac_khop', 'Số khớp phân loại'),
    ('ma_to_thua_dang_gan', 'Mã tờ-thửa đang gán'), ('ma_to_thua_khop', 'Mã tờ-thửa khớp phân loại'),
    ('dien_tich_m2', 'Diện tích đối chiếu (m²)'), ('so_mau_gop', 'Số mẫu gộp'),
    ('canh_bao', 'Cảnh báo'), ('loi_to', 'Lỗi tờ'), ('hanh_dong_doc_lai', 'Hành động đọc lại'),
    ('da_doc_lai', 'Đã đọc lại (điền tay)'), ('ghi_chu_kiem_tra', 'Ghi chú kiểm tra (điền tay)'),
)
_NEGATIVE_NUMBER_CSV = re.compile(r'-\d+(?:[.,]\d+)?\Z')


def _cell_csv_safe(cell):
    """Ô chữ bắt đầu (sau khoảng trắng đầu) bằng `= + - @` → tiền tố `'` để Excel đọc là chữ, không chạy công thức / DDE khi mở
    checklist (CSV formula injection, như vbdlis_xuat_du_lieu.trung_hoa_o_csv #1030 — nguồn .dgn / lỗi tờ là chữ từ file của máy,
    không tin là an toàn). Số âm hợp lệ giữ nguyên."""
    if not isinstance(cell, str):
        return cell
    cut = cell.lstrip(' \t\r\n')
    return "'" + cell if cut[:1] in ('=', '+', '-', '@') and not _NEGATIVE_NUMBER_CSV.match(cut) else cell


def mismatch_checklist_row_parcel_number(result, ma=''):
    """Kết quả kiem_nham_so_thua_may → dòng checklist CSV (dict theo khóa COT_CHECKLIST_NHAM_SO_THUA, mọi ô là chuỗi trừ
    so_mau_gop): mỗi mẫu nghi nhầm một dòng; tờ lớp chính mang 'loi' mà không mẫu nào khớp vẫn một dòng riêng (đọc lại toàn bộ
    tờ, kiểu Bích Động tờ 100 — tờ vừa có mẫu vừa có lỗi thì lỗi nằm ở cột Lỗi tờ của từng dòng mẫu, hành động là đọc lại toàn
    bộ); chỗ không đối chiếu được (kq['loi']) mỗi câu một dòng đứng đầu như thứ tự in của dry-run. Dòng trùng hệt nhau (mọi cột
    trừ so_mau_gop — vd hai đa giác cùng gán sai một số, cùng số khớp, cùng diện tích) gộp thành một dòng, so_mau_gop đếm đủ để
    tổng cột này vẫn khớp số mẫu dry-run báo; khác diện tích / nguồn / lỗi thì vẫn là dòng riêng. Thứ tự ổn định bất kể thứ tự
    đầu vào: không đối chiếu được (theo câu) → tờ (số trước, chữ sau như _khoa_to) / bộ / tờ trong bộ / thửa đang gán / số khớp /
    diện tích. Sạch (không mẫu, không tờ lỗi, không lỗi đối chiếu) → []."""
    gop = {}

    def them(row):
        key = tuple(row[k] for k, _ in COLUMN_CHECKLIST_PARCEL_NUMBER_MISMATCH if k != 'so_mau_gop')
        if key in gop:
            gop[key]['so_mau_gop'] += 1
        else:
            gop[key] = {**row, 'so_mau_gop': 1}

    def dong_moi(**cell):
        return {k: str(cell.get(k, '')) for k, _ in COLUMN_CHECKLIST_PARCEL_NUMBER_MISMATCH if k != 'so_mau_gop'}

    for message in (result or {}).get('loi') or []:
        them(dong_moi(dia_ban=ma, loai_canh_bao='Không đối chiếu được', canh_bao=message,
                      hanh_dong_doc_lai='Kiểm tra file tờ / kết quả Bước 1 trên máy quản trị rồi chạy lại dry-run; '
                                        'không sửa tay CSDL'))
    for t in (result or {}).get('theo_to') or []:
        if not isinstance(t, dict):
            continue
        bo, sheet, to_bo = str(t.get('bo') or ''), str(t.get('to') or ''), str(t.get('to_bo') or '')
        source, error_sheet = str(t.get('nguon') or ''), str(t.get('loi_to') or '')
        sample_list = [d for d in t.get('ds') or [] if isinstance(d, dict)]
        if not sample_list:
            if error_sheet:
                them(dong_moi(dia_ban=ma, bo=bo, to=sheet, to_bo=to_bo, nguon_dgn=source, loai_canh_bao='Tờ mang lỗi',
                              canh_bao=f'Tờ {sheet} (bộ {bo} tờ {to_bo}) đang mang lỗi, không mẫu nào khớp tiêu chí diện tích',
                              loi_to=error_sheet,
                              hanh_dong_doc_lai='Đọc lại toàn bộ .dgn tờ này rồi chạy lại dry-run; không sửa tay JSON tờ / CSDL'))
            continue
        for d in sample_list:
            number, other = d.get('so_thua'), d.get('so_khac')
            dt = d.get('dien_tich')
            dt_chu = str(float(dt)) if isinstance(dt, (int, float)) and not isinstance(dt, bool) else str(dt or '')
            them(dong_moi(
                dia_ban=ma, bo=bo, to=sheet, to_bo=to_bo, nguon_dgn=source, loai_canh_bao='Mẫu nghi nhầm số thửa',
                so_thua_dang_gan='' if number is None else number, so_khac_khop='' if other is None else other,
                ma_to_thua_dang_gan=f'{sheet}_{number}' if number is not None and sheet else '',
                ma_to_thua_khop=f'{sheet}_{other}' if other is not None and sheet else '',
                dien_tich_m2=dt_chu,
                canh_bao=f'Đang gán thửa {number}, số khớp phân loại + diện tích {other} ({dt_chu} m²)',
                loi_to=error_sheet,
                hanh_dong_doc_lai=('Đọc lại toàn bộ .dgn tờ này (tờ đang mang lỗi) rồi chạy lại dry-run; '
                                   'không sửa tay JSON tờ / CSDL' if error_sheet else
                                   'Đọc lại .dgn tờ này rồi chạy lại dry-run; không sửa tay JSON tờ / CSDL')))

    def khoa_xep(d):
        def so_o(k):
            v = d[k]
            return int(v) if v.lstrip('-').isdigit() else -1
        try:
            dt = float(d['dien_tich_m2'])
        except ValueError:
            dt = -1.0
        return (0 if d['loai_canh_bao'] == 'Không đối chiếu được' else 1, _key_sheet(d['to']), d['bo'],
                _key_sheet(d['to_bo']), so_o('so_thua_dang_gan'), so_o('so_khac_khop'), dt, d['nguon_dgn'],
                d['loi_to'], d['canh_bao'])

    return sorted(gop.values(), key=khoa_xep)


def checklist_parcel_number_mismatch_csv(result, ma=''):
    """Checklist đọc lại .dgn dạng CSV hoàn chỉnh (text): BOM utf-8-sig để Excel Windows mở đúng tiếng Việt, CRLF, csv.writer
    quote ô chứa dấu phẩy / ngoặc kép / xuống dòng (nguồn .dgn, lỗi tờ), ô nguy hiểm công thức qua _o_csv_an_toan. Sạch thì chỉ
    còn dòng tiêu đề. Người ghi file mở với newline='' để CRLF không nhân đôi trên Windows."""
    buf = io.StringIO(newline='')
    write = csv.writer(buf, lineterminator='\r\n')
    write.writerow([_cell_csv_safe(receive) for _, receive in COLUMN_CHECKLIST_PARCEL_NUMBER_MISMATCH])
    for d in mismatch_checklist_row_parcel_number(result, ma):
        write.writerow([_cell_csv_safe(d[k]) for k, _ in COLUMN_CHECKLIST_PARCEL_NUMBER_MISMATCH])
    return '\ufeff' + buf.getvalue()


def read_checklist_parcel_number_mismatch_csv(van_ban):
    """Checklist CSV đã xuất ở lượt dry-run trước → dòng dict theo khóa COT_CHECKLIST_NHAM_SO_THUA (so_mau_gop là int, ô còn lại
    chuỗi; ô đã trung hòa công thức lúc ghi giữ nguyên dạng có tiền tố `'` để so sánh hai phía cùng chuẩn). Tiêu đề khác đúng
    bộ cột checklist thì ValueError — không lặng lẽ so sánh nhầm file. Hai cột điền tay đọc về nhưng so sánh bỏ qua."""
    read = csv.DictReader(io.StringIO((van_ban or '').lstrip('\ufeff')))
    if read.fieldnames != [receive for _, receive in COLUMN_CHECKLIST_PARCEL_NUMBER_MISMATCH]:
        raise ValueError('file không phải checklist nhầm số thửa (tiêu đề cột khác bộ cột --xuat-csv)')
    row = []
    for r in read:
        d = {k: (r.get(receive) or '') for k, receive in COLUMN_CHECKLIST_PARCEL_NUMBER_MISMATCH}
        try:
            d['so_mau_gop'] = max(1, int(d['so_mau_gop']))
        except ValueError:
            d['so_mau_gop'] = 1
        row.append(d)
    return row


def compare_checklist_parcel_number_mismatch(old, new):
    """Hai lượt checklist (dòng của dong_checklist_nham_so_thua / doc_checklist_nham_so_thua_csv) → đối chiếu trước–sau đọc lại
    .dgn (#1115 bước 3 checklist): khóa một dòng là mọi cột trừ so_mau_gop + hai cột điền tay, ô qua _o_csv_an_toan để phía CSV
    cũ (đã trung hòa công thức) khớp phía kết quả mới; chênh số mẫu gộp tính theo trọng số. → {'het', 'con', 'moi'}: mỗi mục
    [(dòng, số mẫu)] — het: chỉ còn ở lượt cũ (đã sửa), con: còn ở cả hai (trọng số nhỏ hơn hai phía), moi: chỉ ở lượt mới
    (phát sinh ngoài checklist gốc, phải xử như mẫu gốc). Thứ tự theo khóa dòng để in ổn định."""
    key_column = [k for k, _ in COLUMN_CHECKLIST_PARCEL_NUMBER_MISMATCH
                if k not in ('so_mau_gop', 'da_doc_lai', 'ghi_chu_kiem_tra')]

    def gom(row_list):
        out = {}
        for d in row_list or []:
            key = tuple(str(_cell_csv_safe(str(d.get(k, '')))) for k in key_column)
            if key in out:
                out[key][1] += int(d.get('so_mau_gop') or 1)
            else:
                out[key] = [d, int(d.get('so_mau_gop') or 1)]
        return out

    old_g, new_g = gom(old), gom(new)
    expired, remaining, new_list = [], [], []
    for key in sorted(set(old_g) | set(new_g)):
        n_old = old_g[key][1] if key in old_g else 0
        n_new = new_g[key][1] if key in new_g else 0
        if min(n_old, n_new):
            remaining.append((new_g[key][0], min(n_old, n_new)))
        if n_old > n_new:
            expired.append((old_g[key][0], n_old - n_new))
        if n_new > n_old:
            new_list.append((new_g[key][0], n_new - n_old))
    return {'het': expired, 'con': remaining, 'moi': new_list}


def keep_step1_worker(session, db, tdp_list):
    """Lượt đẩy của máy quản trị (cac_tdp như ap_phan_loai, mỗi TDP kèm 'luc' — doc_may) không được thay phần Bước 1 vừa chạy Ở MÁY THỢ
    trên máy chủ bằng bản cũ hơn của máy quản trị (17/11/2026): bảng giữ phiên Bước 1 MỚI NHẤT của từng TDP, chạy ở đâu cũng vậy — như
    paths.list_tdp của máy. TDP đang có trên máy chủ là của máy thợ = dòng nhật ký 'tho_buoc_1' gần nhất của TDP đó trùng phiên của các
    dòng đang có (may_tho.ghi_phan_loai_sau_buoc_1); giữ khi máy quản trị không gửi TDP đó, hoặc gửi bản chạy trước / không rõ lúc chạy.
    → (cac_tdp để ghi: TDP giữ lại đứng trước, rồi các TDP máy quản trị gửi; [{'tdp', 'phien', 'luc'}] các TDP giữ bản máy chủ)."""
    cfg = error()[1]
    # cùng khóa với may_tho.ghi_phan_loai_sau_buoc_1: lượt đẩy và một việc Bước 1 báo xong cùng lúc thì lần lượt, không mất phần của nhau
    session.execute(text('SELECT pg_advisory_xact_lock(hashtext(:k))'), {'k': f'phan_loai:{db.id}'})
    show = {cfg.normalize_tdp(t): (t, p) for t, p in session.execute(select(M.ParcelClassification.tdp, M.ParcelClassification.phien)
                                                                .where(M.ParcelClassification.dia_ban_id == db.id).distinct())}
    worker = {}
    if show:
        for nk in session.execute(select(M.AuditLog).where(M.AuditLog.dia_ban_id == db.id, M.AuditLog.doi_tuong == 'ban_do',
                                                       M.AuditLog.hanh_dong == 'tho_buoc_1').order_by(M.AuditLog.id.desc())).scalars():
            pl = (nk.sau or {}).get('phan_loai') or {}
            worker.setdefault(cfg.normalize_tdp(pl.get('tdp') or ''), (pl.get('phien'), nk.luc))
    gui = {cfg.normalize_tdp(d['tdp']): d for d in tdp_list}
    keep = []
    for k, (t, p) in show.items():
        if k not in worker or worker[k][0] != p:
            continue
        time = worker[k][1].astimezone(VN_TIME).replace(tzinfo=None).isoformat(timespec='seconds')
        if k in gui and (gui[k].get('luc') or '') > time:
            continue                                   # máy quản trị chạy Bước 1 của TDP này sau lượt ở máy thợ → bản của máy quản trị
        keep.append({'tdp': t, 'phien': p, 'luc': time})
    if not keep:
        return list(tdp_list), []
    key_keep = {cfg.normalize_tdp(g['tdp']) for g in keep}
    row = {g['tdp']: {} for g in keep}
    for t, ma, gt in session.execute(select(M.ParcelClassification.tdp, M.ParcelClassification.ma_to_thua, M.ParcelClassification.gia_tri)
                                   .where(M.ParcelClassification.dia_ban_id == db.id, M.ParcelClassification.tdp.in_(list(row))).order_by(M.ParcelClassification.id)):
        row[t][ma] = gt
    return ([{'tdp': g['tdp'], 'phien': g['phien'], 'dong': row[g['tdp']]} for g in keep]
            + [d for d in tdp_list if cfg.normalize_tdp(d['tdp']) not in key_keep]), keep


def notify_change(session, user, db, action, summary):
    """Nhật ký + sự kiện 'ban_do' (trang đang mở biết bản đồ / Bước 1 trên máy chủ vừa đổi)."""
    nhat_ky.write(session, user, action, 'ban_do', db.id, after=summary, locality_id=db.id)
    dong_bo.emit(session, 'sua', 'ban_do', db.id, db.id, {'hanh_dong': action, **summary})
