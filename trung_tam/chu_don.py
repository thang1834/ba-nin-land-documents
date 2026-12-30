"""Thông tin chủ theo đơn đăng ký đất đai đã lưu trên máy chủ trung tâm (17/11/2026 — trang Nhập đơn của bản web có nốt phần của bản
trên máy; người dùng chốt 14/11/2026: Thông tin chủ = NGƯỜI ĐANG SỬ DỤNG, tức người khai đơn).

- Lưu đơn tự điền (dien_chu): thửa của đơn ở bốn sheet cần quy chủ mà ô "Thông tin chủ" còn trống nhận họ tên trên đơn; Lưu thay đổi đổi
  theo tên mới, thửa bỏ khỏi đơn và Hủy đơn trả ô về giá trị trước (chỉ khi ô vẫn đúng tên đơn này đã điền). Quy tắc là core/don_chu.plan_owner_fill
  — đúng hàm của bản trên máy; `don_dkdd.dien_chu` giữ {'ten', 'thua': {mã: giá trị trước}} như 'dien_chu' của sổ đơn trên máy.
- Báo lệch chủ: số thửa của đơn có Thông tin chủ (đã có tên) khác họ tên trên đơn (core/doi_chieu_chu.count_mismatches).
- Bảng Đối chiếu chủ (bang, dung_ten_don, giu_nguyen): core/doi_chieu_chu.build_table trên mọi đơn chưa hủy của địa bàn; "Giữ nguyên" nhớ
  ở bảng doi_chieu_giu (thay nhap_don/doi_chieu_chu.json của máy).

Không có chỗ lưu thứ hai: danh sách phân loại = Bước 1 + quy chủ của trang Bản đồ (ban_do.du_lieu cả xã), mọi lần ghi ô Thông tin chủ đi
qua ban_do.ghi_quy_chu_sua (bảng quy_chu_sua, cột 'Thông tin chủ' — nhật ký trước / sau, sự kiện 'quy_chu', khóa theo thửa); day_len kéo
về nhật ký quy chủ của máy quản trị như quy chủ trên Bản đồ. Thửa của đơn: đơn làm ở trang Nhập đơn (form.than) và đơn điện thoại Bá Nin
Quét gửi (form.form). Tuyến: routers/don_dkdd.py (lưu / hủy đơn), routers/doi_chieu_chu.py."""

import hashlib

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert

from trung_tam import ban_do as MAP
from trung_tam import mo_hinh as M
from trung_tam import nhat_ky
from trung_tam.loi import ApiError

OWNER_COLUMN = 'Thông tin chủ'
PARCEL_CODE_KEY = 'Mã tờ-thửa'                       # quy_chu.COT_MA
NO_STEP1_MESSAGE = 'Địa bàn chưa có danh sách phân loại Bước 1 trên máy chủ trung tâm — chưa có gì để đối chiếu.'


def _core():
    """→ (core.ban_do, core.don_chu, core.doi_chieu_chu, nhap_don_form.sach) của mã dùng chung với giao diện trên máy."""
    map_core = MAP.error()[0]
    from core import doi_chieu_chu, don_chu
    from core.nhap_don_form import sach as clean
    return map_core, don_chu, doi_chieu_chu, clean


def _compact(v):
    return ' '.join(str(v if v is not None else '').split())


def parcel_of(form):
    """[{'to', 'thua'}] của một đơn đã lưu (dòng trống cả tờ lẫn thửa bỏ). Đơn làm ở trang Nhập đơn: form.than = {mau, du_lieu} như thân
    dựng đơn (mẫu nhiều thửa: du_lieu.cac_thua). Đơn điện thoại Bá Nin Quét gửi: form.form (LandFormJson — parcel / parcels {sheet,
    number})."""
    f = form.form or {}
    body = f.get('than')
    if isinstance(body, dict) and isinstance(body.get('du_lieu'), dict):
        data = body['du_lieu']
        pairs = [(t.get('to'), t.get('thua')) for t in (data.get('cac_thua') or [] if form.mau == 'nnN' else [data]) if isinstance(t, dict)]
    else:
        phone_form = f.get('form') if isinstance(f.get('form'), dict) else {}
        pairs = [(t.get('sheet'), t.get('number')) for t in (phone_form.get('parcels') or [] if form.mau == 'nnN' else [phone_form.get('parcel')])
               if isinstance(t, dict)]
    return [{'to': _compact(a), 'thua': _compact(b)} for a, b in pairs if _compact(a) or _compact(b)]


def _code_of(map_core, clean):
    return lambda sheet, parcel: map_core.parcel_key(clean(sheet), clean(parcel)) if sheet and parcel else ''


def count_outside_list(session, locality_id, forms):
    """Số thửa trên các đơn `forms` KHÔNG có trong danh sách phân khai Bước 1 (cả xã) — dòng đáy cột Theo ngày của trang Nhập đơn (20/11/2026,
    người dùng: "hiển thị thêm số lượng không trùng ds phân khai", chọn "Không có trong danh sách"). Thửa thiếu tờ hoặc số thửa cũng tính
    (không ghép được). Địa bàn chưa có Bước 1 trên máy chủ → None (không hiện). Danh sách đọc qua ban_do.du_lieu (nhớ theo mốc)."""
    map_core, _, _, clean = _core()
    data = MAP.data(session, locality_id, '')
    if not data['dot']:
        return None
    code_of = _code_of(map_core, clean)
    return sum(1 for d in forms for t in parcel_of(d) if (code_of(t['to'], t['thua']) or None) not in data['gd1'])


def _write(session, actor, locality_id, rows):
    """Các dòng nhật ký quy chủ (core: cột Thông tin chủ, Cũ → Mới) → quy_chu_sua qua chỗ ghi chung của trang Bản đồ."""
    for d in rows:
        MAP.write_owner_assignment_edit(session, actor, locality_id, d[PARCEL_CODE_KEY], {'TDP': d['TDP'], 'Phiên': d['Phiên'], 'Sheet': d['Sheet']},
                            before={OWNER_COLUMN: d['Cũ']}, after={OWNER_COLUMN: d['Mới']})


# ------------------------------------------------------------------------------------------------------------ lưu / hủy đơn
def fill_owner(session, actor, form, delete=False):
    """Sau khi lưu đơn `form` (mới / cập nhật; đã flush) hoặc hủy (xoa): tự điền / đổi tên / trả ô Thông tin chủ theo core/don_chu.plan_owner_fill rồi
    ghi `form.dien_chu`. → {'dien': số thửa vừa điền / đổi tên, 'tra': số thửa trả về giá trị trước, 'lech': số thửa có Thông tin chủ
    khác họ tên trên đơn}. Địa bàn chưa có Bước 1 trên máy chủ, đơn không đọc được tờ / thửa → không ghi gì. Khóa các thửa liên quan
    (theo thứ tự mã) trước khi đọc giá trị — cùng khóa với thẻ thửa trang Bản đồ."""
    map_core, fill_core, compare_core, clean = _core()
    code_of = _code_of(map_core, clean)
    previous = form.dien_chu
    parcels = [] if delete else [m for t in parcel_of(form) if (m := code_of(t['to'], t['thua']))]
    result = {'dien': 0, 'tra': 0, 'lech': 0}
    if not parcels and not previous:
        return result
    for ma in sorted({*parcels, *((previous or {}).get('thua') or {})}):
        MAP.parcel_lock(session, form.dia_ban_id, ma)
    data = MAP.data(session, form.dia_ban_id, '')
    if not data['dot']:
        return result
    name = '' if delete else form.ho_ten
    computed, rows = fill_core.plan_owner_fill(data['gd1'], data['dot'], previous, parcels, name)
    _write(session, actor, form.dia_ban_id, rows)
    form.dien_chu = computed['dien_chu']
    updated = {d[PARCEL_CODE_KEY]: {**data['gd1'][d[PARCEL_CODE_KEY]], OWNER_COLUMN: d['Mới']} for d in rows}        # ô vừa ghi: so lệch trên giá trị mới, không đọc lại cả xã
    view = {m: updated.get(m) or data['gd1'][m] for m in parcels if m in data['gd1']}
    return {'dien': len(computed['dien']), 'tra': len(computed['tra']), 'lech': compare_core.count_mismatches(parcels, name, view)}


# ------------------------------------------------------------------------------------------------------------ bảng Đối chiếu chủ
def _hash(key):
    return hashlib.sha256(key.encode('utf-8')).hexdigest()


class _KeptSet:
    """Các dòng đã Giữ nguyên của địa bàn cho doi_chieu_chu.build_table (`khóa in kept`): bảng doi_chieu_giu giữ sha256 của khóa."""

    def __init__(self, digest):
        self.hashes = digest

    def __contains__(self, key):
        return _hash(key) in self.hashes


def table_of(session, locality_id, actor=None):
    """(dòng lệch, số dòng đã Giữ nguyên bị ẩn, dữ liệu ghép) — mọi đơn chưa hủy của địa bàn so với Thông tin chủ của danh sách phân loại
    (Bước 1 + quy chủ, cả xã). Địa bàn chưa có Bước 1 trên máy chủ → 422. Đơn của mọi người ở địa bàn (24/11/2026 — cùng địa bàn xem
    đơn của nhau; trước đó người không phải quản trị viên chỉ thấy đơn mình lưu). `actor` giữ trong chữ ký cho các nơi gọi."""
    map_core, _, compare_core, clean = _core()
    data = MAP.data(session, locality_id, '')
    if not data['dot']:
        raise ApiError(422, 'chua_co_buoc_1', NO_STEP1_MESSAGE)
    query = select(M.RegistrationForm).where(M.RegistrationForm.dia_ban_id == locality_id, M.RegistrationForm.trang_thai != 'huy')
    forms = session.execute(query.order_by(M.RegistrationForm.id)).scalars()
    form_rows = [(d.ngay_luu.isoformat(), {'id': str(d.id), 'ho_ten': d.ho_ten, 'thua': parcel_of(d), 'ma': d.ma, 'thon': d.thon}) for d in forms]
    kept = _KeptSet(set(session.execute(select(M.ReconcileHold.bam).where(M.ReconcileHold.dia_ban_id == locality_id)).scalars()))
    rows, hidden = compare_core.build_table(form_rows, data['gd1'], _code_of(map_core, clean), kept)
    return rows, hidden, data


def to_table(session, locality_id, actor=None):
    """Khuôn GET /api/nhap-don/doi-chieu-chu của 8501: dòng lệch, số theo kiểu lệch, số dòng đã Giữ nguyên, nhãn kiểu."""
    compare_core = _core()[2]
    rows, hidden, _ = table_of(session, locality_id, actor)
    counts = {k: 0 for k in compare_core.MISMATCH_LABELS}
    for d in rows:
        counts[d['kieu']] += 1
    return {'dong': rows, 'dem': counts, 'da_giu': hidden, 'kieu': compare_core.MISMATCH_LABELS}


def _pick(rows, ids):
    """Dòng của bảng hiện tại có id trong ids (dòng đã đổi / đã hết lệch từ lúc trang đọc: bỏ qua)."""
    wanted = set(ids)
    return [d for d in rows if d['id'] in wanted]


def build_form_name(session, actor, locality_id, ids):
    """Ghi họ tên trên đơn vào ô Thông tin chủ của các dòng chọn (một dòng hay áp hàng loạt). Hai dòng khác tên cùng một thửa → 422, chưa
    ghi gì. Khóa các thửa rồi lập lại bảng: ô người khác vừa sửa thì ghi theo giá trị mới nhất, dòng đã hết lệch bỏ qua. Ghi đè hẳn — hủy
    đơn sau đó không trả ô về tên cũ. → {'so_thua', 'bo_qua'}."""
    compare_core = _core()[2]
    rows, _, data = table_of(session, locality_id, actor)
    picked = _pick(rows, ids)
    names_by_parcel = {}
    for d in picked:
        names_by_parcel.setdefault(d['ma_thua'], set()).add(compare_core.normalize_name(d['ten_don']))
    conflicts = sorted(m for m, t in names_by_parcel.items() if len(t) > 1)
    if conflicts:
        raise ApiError(422, 'nhieu_ten', f'Thửa {", ".join(conflicts[:5])} có nhiều đơn khác tên đang được chọn cùng lúc — chọn một tên cho mỗi thửa.')
    for ma in sorted(names_by_parcel):
        MAP.parcel_lock(session, locality_id, ma)
    rows, _, data = table_of(session, locality_id, actor)
    picked = _pick(rows, ids)
    write_rows = compare_core.journal_rows(data['dot'], picked)
    _write(session, actor, locality_id, write_rows)
    return {'so_thua': len(write_rows), 'bo_qua': len(set(ids)) - len(picked)}


def keep_original(session, actor, locality_id, ids):
    """Đánh dấu đã xem, giữ Thông tin chủ hiện tại: dòng không hiện lại cho tới khi tên trên đơn hay Thông tin chủ đổi.
    → {'so_dong' (dòng mới giữ), 'bo_qua'}."""
    compare_core = _core()[2]
    rows, _, _ = table_of(session, locality_id, actor)
    picked = _pick(rows, ids)
    n = 0
    for digest, ma in {_hash(compare_core.keep_key(d['ma_thua'], d['ten_don'], d['chu_hien'])): d['ma_thua'] for d in picked}.items():
        n += session.execute(pg_insert(M.ReconcileHold).values(dia_ban_id=locality_id, bam=digest, ma_to_thua=ma, nguoi_dung_id=actor.user.id)
                           .on_conflict_do_nothing(index_elements=['dia_ban_id', 'bam']).returning(M.ReconcileHold.id)).scalar() is not None
    if n:
        nhat_ky.write(session, actor, 'giu_nguyen', 'doi_chieu_chu', after={'so_dong': n, 'thua': sorted({d['ma_thua'] for d in picked})[:50]},
                    locality_id=locality_id)
    return {'so_dong': n, 'bo_qua': len(set(ids)) - len(picked)}
