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

from trung_tam import dong_bo, nhat_ky
from trung_tam import mo_hinh as M
from trung_tam import ra_soat as RS
from trung_tam.loi import DU_LIEU_DOI, DU_LIEU_SAI, LoiApi

CACH_HAI_CAP = 'hai_cap'
TEN_HAI_CAP = 'bản đồ các xã cũ'
NHIEU_TO_TOI_DA = 40                    # như máy chủ giao diện (trang xin từng lô 20)
TIM_CHU_TOI_DA = 200
TIM_TU_RIENG_TOI_DA = 1024              # trần từ riêng của chỉ mục từ tim-chu (xem _chi_muc_tu): quá trần theo tỉ lệ mục thì quét thẳng
NHO_TO = 60                             # số tờ đã giải nén giữ trong nhớ (mỗi tờ vài trăm KB → vài MB đối tượng Python)
NHO_GON_TOI_DA = 2000                   # số bản gọn đã đóng gói một lứa (Cẩm Lý 198 tờ ~33 MB)
TRAN_TO_GIAI_NEN = 64 * 1024 * 1024     # #1029: JSON một tờ giải nén tối đa (tờ thật vài trăm KB); gzip phình hơn → từ chối, không nạp RAM
COT_THUA = ('so_thua', 'so_khac', 'ma_loai_dat', 'dien_tich', 'dien_tich_tinh', 'chu', 'dia_chi', 'ghi_chu', 'vn2000', 'canh_bao', 'wgs84',
            'tam')
CHUA_CO_BO = 'Chưa có bộ bản đồ nào trên máy chủ trung tâm — quản trị viên đẩy bản đồ lên bằng lệnh day_len.'
NHO_DL_TOI_DA = 4                       # số (địa bàn, TDP) giữ dữ liệu ghép / bản gọn trong nhớ (Cẩm Lý một bản ~ vài chục MB)
O_QUY_CHU = {'chu': 'Tên chủ', 'ghi_chu': 'Ghi chú'}          # ô trên thẻ → cột (như ui/api/routers/ban_do.COLUMN_MACHINE)
O_TRANG_THAI_DON = {'trang_thai': 'Trạng thái đơn', 'in_lai': 'In lại', 'ghi_chu_don': 'Ghi chú đơn'}  # ô tab Tiến độ đơn → cột (13/12/2026)
TRANG_THAI_DON = ('', 'đã thu đơn', 'đã thu hồi', 'đã scan gcn', 'đã kiểm, chưa ký', 'bán', 'đất đấu thầu')  # '' = chưa đánh dấu
IN_LAI = ('', 'đã in', 'chưa in')                                       # '' = chưa đánh dấu
HANG_LOAT_TOI_DA = 5000                   # số thửa tối đa một lần chuyển hàng loạt (D4: không giới hạn 200)
COT_QUY_CHU = (*O_QUY_CHU.values(), 'Thông tin chủ', *O_TRANG_THAI_DON.values())  # cột giữ ở quy_chu_sua (= quy_chu.COLUMN_EDIT + ba cột trạng thái đơn)
O_QUY_CHU_DAI = 2000                    # ký tự tối đa một ô
NGOAI_DS = 'Ngoài danh sách phân loại'   # = scripts/quy_chu.OUTSIDE_LIST (test giữ khớp): 'Sheet' của quy chủ thửa ngoài danh sách phân loại
GIO_VN = timezone(timedelta(hours=7))   # lúc sửa ghi như cột Thời điểm của nhật ký quy chủ (giờ máy ở Việt Nam, không múi giờ)

_KHOA = threading.Lock()
_NHO_TO = OrderedDict()                 # (id tờ, sha256) → JSON tờ
_NHO_DL = OrderedDict()                 # (id địa bàn, TDP) → (mốc, dữ liệu ghép)
_NHO_GON = OrderedDict()                # (id địa bàn, TDP) → {'moc', 'to': {khóa: bytes}}
_NHO_XD = OrderedDict()                 # (id địa bàn, dấu vân tay danh sách tờ) → chỉ mục xứ đồng đã bỏ dấu/xếp cho tim_chu
_NHO_TIM = OrderedDict()                # (id địa bàn, mốc dữ liệu ghép) → chỉ mục tên chủ đã bỏ dấu/xếp cho tim_chu
_NHO_MA_BD = OrderedDict()              # (id địa bàn, dấu vân tay nguồn tờ) → tập mã tờ-thửa có trên bản đồ (sheet "không có số thửa")
_NHO_CQC = OrderedDict()                # (id địa bàn, TDP, cach, mốc dữ liệu ghép, dấu vân tay tờ) → bytes JSON Cần quy chủ đã đóng gói
_NHO_DT = OrderedDict()                 # (id địa bàn, mốc/'', id tờ, sha256, tờ hiện, nhãn, bộ, tờ trong bộ, 2 cấp) → bytes JSON một tờ điện thoại


def loi():
    """→ (core.ban_do, config, core.paths) của mã dùng chung với giao diện trên máy."""
    RS.loi()
    import config
    from core import ban_do, paths
    return ban_do, config, paths


def _json(v):
    return json.dumps(v, ensure_ascii=False, allow_nan=False, separators=(',', ':')).encode('utf-8')


def sai(truong, cau):
    return LoiApi(422, DU_LIEU_SAI, cau, truong=truong)


def trong(v, ds, truong, cau='Không có trong danh sách — tải lại trang.'):
    v = str(v or '').strip()
    if v not in ds:
        raise sai(truong, cau)
    return v


# ------------------------------------------------------------------------------------------------------------ tờ gọn
def to_gon(tj):
    """JSON tờ đọc từ .dgn → dạng gọn trên máy chủ: chỉ số tờ, lỗi đọc và các khóa thửa trang Bản đồ dùng (BD.merge_parcels / geojson /
    ghep_hai_bo) + lớp xứ đồng (tên + tâm + ranh vùng, không phải thuộc tính thửa); bỏ thống kê, nguồn, tờ ứng viên…
    (máy quản trị vẫn giữ file đủ)."""
    return {'to': tj.get('to'), 'loi': tj.get('loi') or '',
            'thua': [{k: t[k] for k in COT_THUA if k in t} for t in tj.get('thua') or []],
            'xu_dong': tj.get('xu_dong') or []}


def dong_goi_to(tj):
    """→ (sha256 của JSON gọn, JSON gọn nén gzip). gzip mtime=0: cùng tờ cùng bytes."""
    b = _json(to_gon(tj))
    return hashlib.sha256(b).hexdigest(), gzip.compress(b, 6, mtime=0)


def mo_goi_to(noi_dung):
    """bytes gzip → (sha256, JSON tờ); không phải gzip JSON tờ → ValueError."""
    try:
        with gzip.GzipFile(fileobj=io.BytesIO(noi_dung)) as g:
            b = g.read(TRAN_TO_GIAI_NEN + 1)      # #1029: đọc có trần, gzip phình không nạp trọn vào RAM
        tj = json.loads(b) if len(b) <= TRAN_TO_GIAI_NEN else None
    except (OSError, EOFError, ValueError) as e:
        raise ValueError('không phải JSON tờ nén gzip') from e
    if len(b) > TRAN_TO_GIAI_NEN:
        raise ValueError('JSON tờ giải nén quá lớn — nghi gzip phình')
    if not isinstance(tj, dict) or not isinstance(tj.get('thua'), list):
        raise ValueError('JSON tờ thiếu danh sách thửa')
    return hashlib.sha256(b).hexdigest(), tj


# ------------------------------------------------------------------------------------------------------------ đọc CSDL
def cac_bo(phien, db_id):
    """(bo, theo_bo, tep): bo = {'chinh', 'bo': {mã: {'ten', 'mau'[, 'xa_cu']}}} theo thứ tự như bo_ban_do.json; theo_bo = {mã: [tờ]}
    xếp như paths.sort_sheets; tep = {(mã bộ, tờ): (id, sha256)}."""
    _, _, paths = loi()
    bo, ma_theo_id = {'chinh': None, 'bo': {}}, {}
    for b in phien.execute(select(M.BoBanDo).where(M.BoBanDo.dia_ban_id == db_id, M.BoBanDo.bo_luc.is_(None))
                           .order_by(M.BoBanDo.thu_tu, M.BoBanDo.id)).scalars():
        bo['bo'][b.ma] = {'ten': b.ten, 'mau': b.mau, **({'xa_cu': b.xa_cu} if b.xa_cu is not None else {})}
        ma_theo_id[b.id] = b.ma
        if b.chinh:
            bo['chinh'] = b.ma
    if bo['chinh'] not in bo['bo']:
        bo['chinh'] = next(iter(bo['bo']), None)
    theo_bo, tep = {m: [] for m in bo['bo']}, {}
    if ma_theo_id:
        for bo_id, so_to, id_, sha in phien.execute(select(M.ToBanDo.bo_id, M.ToBanDo.so_to, M.ToBanDo.id, M.ToBanDo.sha256)
                                                    .where(M.ToBanDo.bo_id.in_(list(ma_theo_id)))):
            theo_bo[ma_theo_id[bo_id]].append(so_to)
            tep[(ma_theo_id[bo_id], so_to)] = (id_, sha)
    return bo, {m: [str(t) for t in paths.sort_sheets(ds)] for m, ds in theo_bo.items()}, tep


def quy_doi(db):
    """Bảng quy đổi tờ của địa bàn như config.convert_sheet: dia_ban.json "convert_sheet" (cột cau_hinh) → SHEET_CONVERSION[mã] → None."""
    _, config, _ = loi()
    v = (db.cau_hinh or {}).get('quy_doi_to')
    return v if isinstance(v, dict) else config.SHEET_CONVERSION.get(db.ma)


def to_thon(phien, db_id):
    """[{'ten', 'to'}] — tờ 2 cấp của từng thôn có khai tờ (như config.read_sheet_villages), theo thứ tự thôn."""
    return [{'ten': t.ten, 'to': list(t.to_ban_do)} for t in phien.execute(select(M.Thon).where(M.Thon.dia_ban_id == db_id)
                                                                              .order_by(M.Thon.thu_tu, M.Thon.id)).scalars() if t.to_ban_do]


def doc_to(phien, id_, sha):
    """JSON tờ (nhớ theo id + sha256)."""
    k = (id_, sha)
    with _KHOA:
        if k in _NHO_TO:
            _NHO_TO.move_to_end(k)
            return _NHO_TO[k]
    _, tj = mo_goi_to(phien.execute(select(M.ToBanDo.noi_dung).where(M.ToBanDo.id == id_)).scalar_one())
    with _KHOA:
        _NHO_TO[k] = tj
        _NHO_TO.move_to_end(k)          # hai lượt cùng trượt một tờ: bản vừa cất là mới nhất, không bị đuổi ngay (cat của Rust)
        while len(_NHO_TO) > NHO_TO:
            _NHO_TO.popitem(last=False)
    return tj


def _moc(phien, db_id):
    """Phiên bản dữ liệu ghép của địa bàn: (số dòng, id lớn nhất) của hai bảng day_len đẩy (đẩy lại là thay cả bảng — id mới) + (số dòng,
    id lớn nhất, tổng phien_ban) của quy_chu_sua (mỗi lần sửa trên máy chủ tăng phien_ban của dòng thửa đó). Một câu SQL duy nhất
    (ba truy vấn con tổng hợp, mỗi truy vấn đúng một dòng) như moc của cửa Rust — trước đây ba câu riêng, mọi lượt đọc bản đồ
    (du_lieu / dien_thoai) đều trả thêm hai vòng hỏi CSDL chỉ để kiểm mốc nhớ đệm (#1221/#1235). Hình dạng mốc giữ nguyên."""
    def tong_hop(B, *them):
        return select(func.count().label('n'), func.max(B.id).label('m'), *them).where(B.dia_ban_id == db_id).subquery()
    p, q = tong_hop(M.PhanLoaiThua), tong_hop(M.QuyChuThua)
    s = tong_hop(M.QuyChuSua, func.coalesce(func.sum(M.QuyChuSua.phien_ban), 0).label('t'))
    a, b, c, d, e, f, g = phien.execute(select(p.c.n, p.c.m, q.c.n, q.c.m, s.c.n, s.c.m, s.c.t)).one()
    return (a, b), (c, d), (e, f, g)


def _luc_cot(d, cot):
    """Lúc sửa cột `cot` của một giá trị quy chủ: 'luc' theo cột (day_len từ 16/11/2026, quy_chu_sua), không có thì Thời điểm của thửa."""
    return str((d.get('luc') or {}).get(cot) or d.get('Thời điểm') or '')


def ghep_quy_chu(tu_may, tren_may_chu, ngoai=False):
    """Quy chủ của trang = nhật ký máy quản trị đã đẩy (quy_chu_thua: {mã: giá trị dạng quy_chu.moi_nhat}) phủ phần sửa trên máy chủ
    (quy_chu_sua: {mã: gia_tri}) theo TỪNG CỘT Tên chủ / Ghi chú (thẻ thửa trang Bản đồ) / Thông tin chủ (trang Nhập đơn: lưu đơn tự
    điền, Đối chiếu chủ — 17/11/2026, trước đó cột này chỉ có ở nhật ký máy quản trị) — lúc sửa mới hơn thắng (bằng nhau: máy chủ). Thời
    điểm của thửa = lúc sửa muộn nhất của các cột lấy. Không sửa dict đầu vào. Giá trị của thửa ngoài danh sách phân loại ('Sheet' =
    NGOAI_DS) không tính; ngoai=True: ngược lại — chỉ ghép các giá trị đó (tên để nhận diện trên bản đồ)."""
    la = (lambda d: (d.get('Sheet') == NGOAI_DS) == ngoai)
    out = {ma: dict(d) for ma, d in tu_may.items() if la(d)}
    for ma, g in tren_may_chu.items():
        if not la(g):
            continue
        r = out.get(ma)
        lay = [c for c in COT_QUY_CHU if c in g and (r is None or c not in r or _luc_cot(g, c) >= _luc_cot(r, c))]
        if not lay:
            continue
        r = out[ma] = dict(r or {'TDP': g.get('TDP', ''), 'Phiên': g.get('Phiên', '')})
        luc = dict(r.get('luc') or {})
        for c in lay:
            r[c] = g[c]
            luc[c] = _luc_cot(g, c)
        r['luc'] = luc
        r['Thời điểm'] = max([str(r.get('Thời điểm') or ''), *(luc[c] for c in lay)])
    return out


def cac_tdp(phien, db_id):
    """TDP có phiên Bước 1 riêng trên máy chủ (đẩy lên từ máy quản trị), theo thứ tự TDP — lựa chọn của ô Thôn / TDP; '' (phiên chưa
    gắn TDP — Bước 1 chạy một lần cho cả xã) không tính."""
    return [t for t, in phien.execute(select(M.PhanLoaiThua.tdp).where(M.PhanLoaiThua.dia_ban_id == db_id, M.PhanLoaiThua.tdp != '')
                                      .group_by(M.PhanLoaiThua.tdp).order_by(func.min(M.PhanLoaiThua.thu_tu_tdp)))]


def chon_tdp(phien, db, tdp):
    """tdp gửi lên → tên TDP như trên máy chủ (so bằng config.normalize_tdp: hoa / thường, NFC); '' = cả xã; TDP không có phiên Bước 1 riêng
    → 422 (ô Thôn / TDP chỉ liệt kê cac_tdp)."""
    tdp = str(tdp or '').strip()
    if not tdp:
        return ''
    _, config, _ = loi()
    for t in cac_tdp(phien, db.id):
        if config.normalize_tdp(t) == config.normalize_tdp(tdp):
            return t
    raise sai('tdp', 'Thôn / TDP này không có kết quả Bước 1 riêng trên máy chủ trung tâm — tải lại trang.')


def du_lieu(phien, db_id, tdp='', nho=True):
    """{'gd1' (Bước 1 gộp theo TDP, đã phủ quy chủ), 'cap_nhat' (kèm tên của thửa ngoài danh sách), 'moi_nk', 'ngoai' (quy chủ của thửa
    ngoài danh sách phân loại), 'dot' ({TDP: phiên}), 'tdp', 'loi_gd1' (''), 'moc'} — như
    du_lieu của máy chủ giao diện ở chế độ máy với TDP đang chọn `tdp` (đã qua choose_tdp). Nhớ theo (địa bàn, TDP) + mốc; bản nhớ chỉ đọc.
    nho=False (lượt ghi, đọc phần chính giao dịch này vừa ghi — chưa commit): không cất vào nhớ."""
    moc = _moc(phien, db_id)
    k = (db_id, tdp)
    with _KHOA:
        c = _NHO_DL.get(k)
        if c and c[0] == moc:
            _NHO_DL.move_to_end(k)          # trúng là vừa dùng (LRU như lay_dl của cửa Rust + mọi nhớ đệm khác ở file này):
            return c[1]                     # thiếu dòng này địa bàn nóng nhất bị đuổi trước địa bàn nguội (#1340)
    BD, _, _ = loi()
    theo_tdp = {}
    for tdp_b1, thu_tu, phien_b1, ma, gt in phien.execute(
            select(M.PhanLoaiThua.tdp, M.PhanLoaiThua.thu_tu_tdp, M.PhanLoaiThua.phien, M.PhanLoaiThua.ma_to_thua, M.PhanLoaiThua.gia_tri)
            .where(M.PhanLoaiThua.dia_ban_id == db_id).order_by(M.PhanLoaiThua.thu_tu_tdp, M.PhanLoaiThua.id)):
        theo_tdp.setdefault((thu_tu, tdp_b1), [phien_b1, {}])[1][ma] = gt
    xep = sorted(theo_tdp.items(), key=lambda x: x[0][0])
    qt = dict(phien.execute(select(M.QuyChuThua.ma_to_thua, M.QuyChuThua.gia_tri).where(M.QuyChuThua.dia_ban_id == db_id)).all())
    qs = dict(phien.execute(select(M.QuyChuSua.ma_to_thua, M.QuyChuSua.gia_tri).where(M.QuyChuSua.dia_ban_id == db_id)).all())
    moi, ngoai = ghep_quy_chu(qt, qs), ghep_quy_chu(qt, qs, ngoai=True)
    gd1 = BD.merge_step1_by_tdp([(t, ds) for (_, t), (_, ds) in xep], tdp)
    dl = {'gd1': BD.overlay_journal(gd1, moi), 'cap_nhat': BD.machine_updates(moi, ngoai, gd1), 'moi_nk': moi, 'ngoai': ngoai,
          'dot': {t: p for (_, t), (p, _) in xep}, 'tdp': tdp, 'loi_gd1': '', 'moc': (moc, tdp)}
    if nho:
        with _KHOA:
            _NHO_DL[k] = (moc, dl)
            _NHO_DL.move_to_end(k)
            while len(_NHO_DL) > NHO_DL_TOI_DA:
                _NHO_DL.popitem(last=False)
    return dl


def ds_to(theo_bo):
    _, _, paths = loi()
    return [str(t) for t in paths.sort_sheets({t for ds in theo_bo.values() for t in ds})]


def hai_cap(db, bo, theo_bo, cach):
    """cach → {tờ 2 cấp: [nguồn]} hoặc {} (theo bộ); cach lạ / địa bàn không có cách xem 2 cấp → 422 (như máy chủ giao diện)."""
    if not cach:
        return {}
    BD, _, _ = loi()
    hc = BD.two_level_sheets(bo, theo_bo, quy_doi(db)) if cach == CACH_HAI_CAP else {}
    if not hc:
        raise sai('cach', 'Địa bàn này không có cách xem tờ 2 cấp — tải lại trang.')
    return hc


def _can_bo(bo):
    if not bo['chinh']:
        raise LoiApi(409, 'chua_co_bo', CHUA_CO_BO)


# ------------------------------------------------------------------------------------------------------------ các lượt đọc của trang
def tong_quan(phien, db):
    """Như GET /api/ban-do/tong-quan của máy chủ giao diện (chế độ 'trung_tam'): bộ + số tờ, danh sách tờ, cách xem 2 cấp, tờ của thôn,
    có Bước 1, kèm `su_kien_id`. Không có phần đọc .dgn (việc của máy quản trị)."""
    BD, config, paths = loi()
    bo, theo_bo, _ = cac_bo(phien, db.id)
    out = {'dia_ban': db.ma, 'che_do': 'trung_tam', 'doc_duoc': False, 'ly_do_khong_doc': '', 'phang': None, 'dang_doc': None,
           'so_viec_xong': 0}
    qd = quy_doi(db)
    hc, doi_thua = BD.two_level_sheets(bo, theo_bo, qd), BD.sheet_parcel_pairs(qd)
    xa = BD.old_commune_of_set(bo, qd)
    out.update({
        'bo': {'chinh': bo['chinh'], 'ds': [{'ma': m, 'ten': b['ten'], 'mau': b['mau'], 'so_to': len(theo_bo[m]), 'xa_cu': (xa[m] or {}).get('ten', '')}
                                           for m, b in bo['bo'].items()]},
        'to': [{'to': t, 'nhan': BD.sheet_label(t, bo, theo_bo, '', {}), 'co_o_bo': [m for m in bo['bo'] if t in theo_bo[m]]} for t in ds_to(theo_bo)],
        'xa_cu': [m['ten'] for m in (qd or {}).get('xa_cu', ())],
        'hai_cap': {'to': [{'to': t, 'nhan': BD.two_level_sheet_label(t, hc[t], '', {}), 'doi_thua': t in doi_thua,
                            'nguon': [{'bo': n['bo'], 'ten': BD.set_name(bo, n['bo']), 'to_cu': n['to_cu'], 'xa_cu': n['xa_cu']} for n in hc[t]]}
                           for t in paths.sort_sheets(hc)]} if hc else None,
        'tdp': '', 'co_buoc_1': bool(du_lieu(phien, db.id)['dot']), 'to_thon': to_thon(phien, db.id), 'thu_muc_dgn_chinh': '',
        'tdp_ds': cac_tdp(phien, db.id),                       # ô Thôn / TDP (máy chủ trung tâm): TDP có phiên Bước 1 riêng
        # hộp Thêm bộ của trang Quản trị → Bộ bản đồ (như máy): tên = xã cũ chưa có bộ nào, màu kế tiếp trong bảng màu
        'goi_y_bo': {'ten': next((m['ten'] for m in (qd or {}).get('xa_cu', ()) if m['ten'] not in {x['ten'] for x in xa.values() if x}), ''),
                     'mau': config.MAP_SET_COLORS[len(bo['bo']) % len(config.MAP_SET_COLORS)]},
        'su_kien_id': dong_bo.id_su_kien_moi_nhat(phien),     # con trỏ: trang nghe sự kiện 'ban_do' (quản trị viên vừa đẩy bản đồ mới)
    })
    return out


def mot_to(phien, db, so_to, bo_phu='', cach='', tdp=''):
    """Như GET /api/ban-do/to: lớp bộ chính (ghép Bước 1 + quy chủ), lớp bộ phụ (chỉ bản vẽ, ghép hai bộ), khung, tâm → bytes JSON."""
    BD, _, paths = loi()
    tdp = chon_tdp(phien, db, tdp)
    bo, theo_bo, tep = cac_bo(phien, db.id)
    _can_bo(bo)
    hc = hai_cap(db, bo, theo_bo, cach)
    canh_bao, nguon = [], None
    if hc:
        so_to = trong(so_to, [str(t) for t in paths.sort_sheets(hc)], 'so_to')
        ng = hc[so_to]
        chinh, to_chinh = ng[0]['bo'], ng[0]['to_cu']
        to_phu_theo_bo = {n['bo']: n['to_cu'] for n in ng[1:]}
        phu = trong(bo_phu, list(to_phu_theo_bo), 'bo_phu') if bo_phu else None
        to_phu = to_phu_theo_bo.get(phu)
        nguon = {'xa_cu': ng[0]['xa_cu'], 'to_cu': to_chinh}
        if so_to in BD.sheet_parcel_pairs(quy_doi(db)):
            canh_bao.append(f'Tờ {so_to} đã đánh lại số thửa sau sáp nhập — số thửa trên bản vẽ {ng[0]["xa_cu"]} cũ (tờ {to_chinh}) có thể '
                            'khác Bước 1: kiểm số thửa trước khi quy chủ.')
    else:
        so_to = trong(so_to, ds_to(theo_bo), 'so_to')
        chinh = bo['chinh']
        phu = trong(bo_phu, list(bo['bo']), 'bo_phu') if bo_phu else None
        if phu == chinh:
            raise sai('bo_phu', 'Bộ so sánh phải khác bộ chính.')
        to_chinh = so_to if so_to in theo_bo[chinh] else None
        to_phu = so_to if phu and so_to in theo_bo[phu] else None
    dl = du_lieu(phien, db.id, tdp)
    loi_to = []

    def nap(ma_bo, to_file):
        tj = doc_to(phien, *tep[(ma_bo, to_file)])
        if tj.get('loi'):
            loi_to.append(f'Tờ {to_file} ({BD.set_name(bo, ma_bo)}): {tj["loi"]}')
        return BD.two_level_sheet(tj, so_to) if hc else tj

    tj = nap(chinh, to_chinh) if to_chinh is not None else {'to': BD.sheet_number_from_json(so_to), 'thua': [], 'loi': ''}
    thua = BD.merge_parcels(tj, dl['gd1'], dl['cap_nhat'], dl['tdp'])
    thua_phu = []
    if to_phu is not None:
        thua_phu = BD.merge_parcels(nap(phu, to_phu), {}, {})
        BD.merge_two_sets(thua, thua_phu)
    # xứ đồng: tờ đã xuất lại có sẵn lớp (tên + ranh) thì dùng; tờ cũ chưa có thì tính nhãn từ tên trong thửa
    xu_dong = tj.get('xu_dong') or BD.field_name_of_parcel(tj.get('thua') or [])
    khung = BD.bounds_wgs84(thua) or BD.bounds_wgs84(thua_phu)
    tam = [(khung[0][0] + khung[1][0]) / 2, (khung[0][1] + khung[1][1]) / 2] if khung else [21.27, 106.1]
    b_chinh = {'ma': chinh, 'ten': BD.set_name(bo, chinh), 'mau': bo['bo'][chinh]['mau']}
    b_phu = {'ma': phu, 'ten': BD.set_name(bo, phu), 'mau': bo['bo'][phu]['mau']} if thua_phu else None
    return _json({'dia_ban': db.ma, 'to': so_to, 'bo': {'chinh': b_chinh, 'phu': b_phu}, 'khung': khung, 'tam': tam,
                  'co_o_chinh': to_chinh is not None, 'chinh': BD.geojson(thua, chinh), 'phu': BD.geojson(thua_phu, phu or ''),
                  'xu_dong': xu_dong,
                  'mau_trang_thai': BD.STATUS_COLORS, 'loi': loi_to, 'tdp': dl['tdp'], 'cach': CACH_HAI_CAP if hc else '',
                  'nguon': nguon, 'canh_bao': canh_bao})


def _lua_gon(db_id, dl):
    k = (db_id, dl['tdp'])
    with _KHOA:
        g = _NHO_GON.get(k)
        if g is None or g['moc'] != dl['moc'] or len(g['to']) > NHO_GON_TOI_DA:
            g = _NHO_GON[k] = {'moc': dl['moc'], 'to': {}}
        _NHO_GON.move_to_end(k)
        while len(_NHO_GON) > NHO_DL_TOI_DA:
            _NHO_GON.popitem(last=False)
        return g


def _xu_dong_gon(BD, tj):
    """Xứ đồng của một tờ cho lớp tất cả tờ (#1079, 20/12/2026): cùng nguồn với GET /to (lớp đã xuất lại, không thì tính nhãn từ tên
    trong thửa) nhưng chỉ tên + tâm, bỏ đa giác ranh — nhìn cả xã chỉ cần nhãn, ranh mọi tờ làm gói nhieu-to phình; tờ đang mở
    (GET /to) vẫn có ranh đầy đủ."""
    ds = tj.get('xu_dong') or BD.field_name_of_parcel(tj.get('thua') or [])
    return [{'ten': e['ten'], 'tam': e['tam'], 'ranh': None} for e in ds if isinstance(e, dict) and 'ten' in e and 'tam' in e]


def nhieu_to(phien, db, so_to, cach='', tdp='', bo_xem=''):
    """Như GET /api/ban-do/nhieu-to: lớp chính gọn (BD.geojson_compact) + nhãn xứ đồng gọn (_xu_dong_gon) của tối đa NHIEU_TO_TOI_DA tờ
    → bytes JSON. Bản đóng gói từng tờ
    nhớ theo (tờ, sha256, số tờ hiện, tên / màu bộ[, chỉ bản vẽ]) trong lứa của mốc dữ liệu ghép.
    bo_xem (27/11/2026 — ô Phạm vi "Bộ …" của trang Bản đồ, người dùng: "cho phép xem toàn bộ tờ bản đồ theo bộ"): vẽ bản của bộ đó —
    theo bộ: các tờ của bộ; 2 cấp: các tờ 2 cấp có bộ đó trong nguồn. Thửa chỉ ghép Bước 1 + quy chủ khi bộ đó là lớp chính của tờ (theo
    bộ: bộ chính; 2 cấp: nguồn đầu) — bộ khác chỉ bản vẽ, như lớp so sánh của GET /to."""
    BD, _, paths = loi()
    tdp = chon_tdp(phien, db, tdp)
    bo, theo_bo, tep = cac_bo(phien, db.id)
    _can_bo(bo)
    hc = hai_cap(db, bo, theo_bo, cach)
    xem = trong(bo_xem, list(bo['bo']), 'bo') if bo_xem else ''
    if hc:
        hop_le = [str(t) for t in paths.sort_sheets(hc)]
        hop_le = [t for t in hop_le if any(n['bo'] == xem for n in hc[t])] if xem else hop_le
    else:
        hop_le = theo_bo.get(xem, []) if xem else theo_bo[bo['chinh']]
    ds = [x.strip() for x in str(so_to).split(',') if x.strip()]
    if not ds or len(ds) > NHIEU_TO_TOI_DA:
        raise sai('so_to', f'Mỗi lần xin từ 1 đến {NHIEU_TO_TOI_DA} tờ — tải lại trang.')
    hop = set(hop_le)
    ds = [t if t in hop else trong(t, hop_le, 'so_to') for t in ds]
    dl = du_lieu(phien, db.id, tdp)
    g = _lua_gon(db.id, dl)
    out = []
    for t in ds:
        if hc:
            n = next(n for n in hc[t] if n['bo'] == xem) if xem else hc[t][0]
            ma_bo, to_file, co_gd1 = n['bo'], n['to_cu'], n is hc[t][0]
        else:
            ma_bo, to_file = xem or bo['chinh'], t
            co_gd1 = ma_bo == bo['chinh']
        b_chinh = {'ma': ma_bo, 'ten': BD.set_name(bo, ma_bo), 'mau': bo['bo'][ma_bo]['mau']}
        id_sha = tep[(ma_bo, to_file)]
        khoa = (id_sha, t, bool(hc), b_chinh['ten'], b_chinh['mau']) + (() if co_gd1 else ('ban_ve',))
        with _KHOA:
            b = g['to'].get(khoa)
        if b is None:
            tj = doc_to(phien, *id_sha)
            loi_to = [f'Tờ {to_file} ({BD.set_name(bo, ma_bo)}): {tj["loi"]}'] if tj.get('loi') else []
            tj = BD.two_level_sheet(tj, t) if hc else tj
            thua = BD.merge_parcels(tj, dl['gd1'], dl['cap_nhat'], dl['tdp']) if co_gd1 else BD.merge_parcels(tj, {}, {})
            b = _json({'dia_ban': db.ma, 'to': t, 'cach': CACH_HAI_CAP if hc else '', 'bo': {'chinh': b_chinh, 'phu': None},
                       'chinh': BD.geojson_compact(thua), 'xu_dong': _xu_dong_gon(BD, tj), 'loi': loi_to})
            if not loi_to:
                with _KHOA:
                    g['to'][khoa] = b
        out.append(b)
    return b'{"to":[' + b','.join(out) + b'],"loi_gd1":' + _json(dl['loi_gd1']) + b'}'


def _ma_tren_ban_do(phien, db, bo, theo_bo, tep, hc):
    """Tập mã tờ-thửa có số thửa trên tờ bản đồ của cách xem đang chọn: 2 cấp = nguồn đầu của từng tờ hiện (lớp chính của
    GET /to), theo bộ = bộ chính. Nhớ theo dấu vân tay nguồn tờ (bộ, tờ, id, sha256, tờ hiện) như xứ đồng của tim_chu —
    không nhớ thì mỗi lượt mở thẻ Cần quy chủ lại đọc JSON cả ~313 tờ."""
    BD, _, paths = loi()
    if hc:
        nguon = [(ng[0]['bo'], ng[0]['to_cu'], str(t)) for t, ng in hc.items()]
    elif bo['chinh']:
        nguon = [(bo['chinh'], t, t) for t in theo_bo.get(bo['chinh'], [])]
    else:
        nguon = []
    ds_nguon = [(ma_bo, to_file, *tep[(ma_bo, to_file)], hien) for ma_bo, to_file, hien in nguon]
    khoa = (db.id, hashlib.sha256(repr(ds_nguon).encode()).hexdigest())
    with _KHOA:
        ma = _NHO_MA_BD.get(khoa)
        if ma is not None:
            _NHO_MA_BD.move_to_end(khoa)
            return ma
    ma = set()
    for ma_bo, to_file, id_, sha, hien in ds_nguon:
        for t in doc_to(phien, id_, sha).get('thua') or []:
            k = BD.parcel_key(hien, t.get('so_thua'))
            if k:
                ma.add(k)
    with _KHOA:
        _NHO_MA_BD[khoa] = ma
        while len(_NHO_MA_BD) > NHO_DL_TOI_DA:
            _NHO_MA_BD.popitem(last=False)
    return ma


def _khong_so_thua(dl, ma_ban_do):
    """Sheet con "không có số thửa trong tờ bản đồ" (21/12/2026): thửa trong sheet TDP (Bước 1, mọi sheet, trong phạm vi
    TDP đang chọn) mà mã tờ-thửa không có trong tập số thửa trên bản đồ — so theo đúng mã, thửa cùng số ở tờ khác
    không tính là có. Xếp theo tờ, thửa."""
    BD, _, _ = loi()
    out = [{'ma': khoa, 'to': str(r.get('Số tờ bản đồ', '')), 'thua': r.get('Số thứ tự thửa đất', ''),
            'chu': r.get('Tên chủ') or r.get('Thông tin chủ') or '', 'loai_dat': r.get('Mã loại đất', ''),
            'dien_tich': r.get('Diện tích', ''), 'sheet': r.get('Sheet nguồn', ''),
            'trang_thai_don': r.get('Trạng thái đơn', '')}
           for khoa, r in dl['gd1'].items() if khoa not in ma_ban_do and not BD.out_of_scope(r, dl['tdp'])]
    return sorted(out, key=lambda r: BD._sort_key(r['ma']))


def can_quy_chu(phien, db, cach='', tdp=''):
    """Như GET /api/ban-do/can-quy-chu (chế độ máy: 'Đã quy chủ' = Tên chủ đã phủ nhật ký; thửa Đất khác sửa trên bản đồ vẫn trong
    danh sách). Kèm `khong_so_thua`: sheet con "không có số thửa trong tờ bản đồ" của thẻ (21/12/2026). → bytes JSON
    đóng gói sẵn, nhớ theo mốc dữ liệu ghép (xem _NHO_CQC)."""
    BD, _, paths = loi()
    dl = du_lieu(phien, db.id, chon_tdp(phien, db, tdp))
    bo, theo_bo, tep = cac_bo(phien, db.id)
    hc = hai_cap(db, bo, theo_bo, cach)
    to_hc = [str(t) for t in paths.sort_sheets(hc)]
    # Thân đóng gói nhớ theo mốc dữ liệu ghép + dấu vân tay nguồn tờ: không nhớ thì mỗi lượt mở thẻ lại quét/xếp
    # ~15.600 thửa (danh_sach_quy_chu + khong_so_thua) rồi FastAPI mã hoá đệ quy dict vài MB (đo giả lập
    # 21/12/2026: ~69 ms quét/xếp + ~65 ms JSON ở quy mô Việt Yên). Dữ liệu/bản vẽ đổi → mốc/dấu đổi, không cũ.
    # Khóa phải mang cả tên bộ chính + tờ 2 cấp: đổi tên/màu bộ hay bảng quy đổi không đổi mốc dữ liệu ghép
    # lẫn dấu tờ, thiếu hai thứ này thân nhớ trả ten_bo_chinh/to_co_ban_do cũ (Kiểm tổng #746).
    ten_bo_chinh = TEN_HAI_CAP if hc else BD.set_name(bo, bo['chinh'])
    khoa = (db.id, dl['tdp'], cach, dl['moc'], ten_bo_chinh, tuple(to_hc),
            hashlib.sha256(repr(sorted((m, t, *tep[(m, t)]) for m in theo_bo for t in theo_bo[m])).encode()).hexdigest())
    with _KHOA:
        b = _NHO_CQC.get(khoa)
        if b is not None:
            _NHO_CQC.move_to_end(khoa)
            return b
    tu_ban_do = {m for m, d in dl['moi_nk'].items() if 'Tên chủ' in d}
    ds = BD.owner_assignment_list(dl['gd1'], dl['cap_nhat'], dl['tdp'], map_edited=tu_ban_do)
    b = _json({'co_buoc_1': bool(dl['dot']), 'loi': dl['loi_gd1'], 'con': sum(1 for r in ds if not r['Đã quy chủ']), 'tong': len(ds),
            'to_co_ban_do': to_hc if hc else ds_to(theo_bo),
            'to_bo_chinh': to_hc if hc else theo_bo.get(bo['chinh'], []) if bo['chinh'] else [],
            'ten_bo_chinh': ten_bo_chinh,
            'ds': [{'ma': r['Mã tờ-thửa'], 'to': str(r['Tờ']), 'thua': r['Thửa'], 'loai_dat': r['Loại đất'], 'dien_tich': r['Diện tích'],
                    'sheet': r['Sheet'], 'da_quy_chu': r['Đã quy chủ'], 'chu': r['Chủ xác minh']} for r in ds],
            'khong_so_thua': _khong_so_thua(dl, _ma_tren_ban_do(phien, db, bo, theo_bo, tep, hc))})
    with _KHOA:
        _NHO_CQC[khoa] = b
        while len(_NHO_CQC) > NHO_DL_TOI_DA * 2:
            _NHO_CQC.popitem(last=False)
    return b


def _chi_muc_tu(ds_goc):
    """Chỉ mục từ của các chuỗi đã bỏ dấu: {từ riêng: [vị trí mục]} (mỗi mục một lần cho mỗi từ riêng của nó, vị trí tăng
    dần). Từ của truy vấn không chứa khoảng trắng nên nó là chuỗi con của một chuỗi bỏ dấu khi và chỉ khi nó là chuỗi con
    của một từ riêng trong chuỗi đó — mỗi lượt gõ chỉ quét từ riêng (tên người/xứ đồng: vài trăm–vài nghìn) thay vì cả
    ~15.600 tên, rồi giao các danh sách vị trí. Từ riêng quá nhiều so với số mục (tên tự do gần như không lặp) thì trả
    None: quét thẳng như trước, không chậm hơn đường cũ (#1221/#1235)."""
    chi = {}
    for i, goc in enumerate(ds_goc):
        for w in set(goc.split()):
            chi.setdefault(w, []).append(i)
    return chi if len(chi) <= max(TIM_TU_RIENG_TOI_DA, len(ds_goc) // 2) else None


def _vi_tri_khop(chi_tu, tu):
    """Tập vị trí mục mà chuỗi bỏ dấu chứa mọi từ của truy vấn, qua chỉ mục _chi_muc_tu; rỗng khi một từ không khớp từ
    riêng nào. Giao bắt đầu từ tập ứng viên nhỏ nhất."""
    cac = []
    for t in tu:
        s = set()
        for w, vi_tri in chi_tu.items():
            if t in w:
                s.update(vi_tri)
        if not s:
            return set()
        cac.append(s)
    nho = min(cac, key=len)
    return {i for i in nho if all(i in s for s in cac)}


def _chi_muc_tim(db_id, dl):
    """Chỉ mục tìm theo tên chủ của dữ liệu ghép `dl`: ([(tên bỏ dấu, dòng kết quả)] đã xếp theo tờ, thửa, chỉ mục từ) —
    dựng một lần theo mốc dữ liệu ghép rồi nhớ (như xứ đồng dưới đây). Không nhớ thì mỗi lượt gõ lại bỏ dấu tên của cả
    ~15.600 thửa (đo giả lập 21/12/2026: ~160 ms/lượt chỉ riêng quét + bỏ dấu) rồi xếp lại kết quả; có nhớ mà quét thẳng
    vẫn ~7 ms/lượt ấm ở cỡ Việt Yên (benchmark #1340) nên kèm chỉ mục từ _chi_muc_tu. Nội dung dòng đúng như
    BD.search_by_owner dựng (chủ xác minh → Tên chủ → Thông tin chủ, thửa ngoài danh sách có tên quy chủ cũng vào)."""
    BD, _, _ = loi()
    khoa = (db_id, dl['moc'])
    with _KHOA:
        muc = _NHO_TIM.get(khoa)
        if muc is not None:
            _NHO_TIM.move_to_end(khoa)
            return muc
    gd1, cap_nhat = dl['gd1'], dl['cap_nhat']
    ds = []
    for ma, r in [*gd1.items(), *[(k, {}) for k in cap_nhat if k not in gd1]]:
        cn = cap_nhat.get(ma) or {}
        ten = [cn.get('Chủ sử dụng xác minh') or '', r.get('Tên chủ') or '', r.get('Thông tin chủ') or '']
        to, _, thua = ma.partition('_')
        ds.append((BD.strip_accents(' '.join(ten)),
                   {'ma': ma, 'to': to, 'thua': thua, 'chu': next((x for x in ten if x), ''),
                    'loai_dat': r.get('Mã loại đất') or '', 'dien_tich': r.get('Diện tích') or '', 'tdp': r.get('TDP') or '',
                    'trang_thai_don': r.get('Trạng thái đơn') or '', 'in_lai': r.get('In lại') or '',
                    'ghi_chu_don': r.get('Ghi chú đơn') or ''}))
    ds.sort(key=lambda x: BD._sort_key(x[1]['ma']))
    muc = (ds, _chi_muc_tu([goc for goc, _ in ds]))
    with _KHOA:
        _NHO_TIM[khoa] = muc
        _NHO_TIM.move_to_end(khoa)      # như _NHO_TO: bản vừa dựng là mới nhất dù lượt khác đã cất cùng khóa trước
        while len(_NHO_TIM) > NHO_DL_TOI_DA:
            _NHO_TIM.popitem(last=False)
    return muc


def _tim_trong_chi_muc(muc, q):
    """Tìm trong chỉ mục _chi_muc_tim: dòng có tên bỏ dấu chứa mọi từ của q (như BD.search_by_owner) → (tối đa TIM_CHU_TOI_DA
    dòng, tổng số khớp). Chỉ mục đã xếp sẵn nên kết quả giữ nguyên thứ tự; chỉ mục từ None (từ riêng quá nhiều) thì quét
    thẳng như trước."""
    BD, _, _ = loi()
    tu = list(dict.fromkeys(BD.strip_accents(q).split()))
    if not tu:
        return [], 0
    ds, chi_tu = muc
    if chi_tu is None:
        khop = [d for goc, d in ds if all(t in goc for t in tu)]
    else:
        khop = [ds[i][1] for i in sorted(_vi_tri_khop(chi_tu, tu))]
    return khop[:TIM_CHU_TOI_DA], len(khop)


def _chi_muc_xu_dong(cac_to):
    """Chỉ mục xứ đồng của [(tờ hiện, [{'ten', 'tam'}])]: ([(tên bỏ dấu, khóa khử trùng, khóa xếp tờ, dòng kết quả)]
    theo thứ tự gốc, chỉ mục từ) — bỏ dấu + khóa xếp tính một lần lúc dựng nhớ đệm thay vì mỗi lượt gõ (đo giả lập:
    ~100 ms/lượt với 313 tờ × 8 tên khi chưa nhớ; quét thẳng trên chỉ mục vẫn 1–3,6 ms/lượt ấm nên kèm _chi_muc_tu).
    Khử trùng/xếp vẫn làm lúc tìm như BD.search_field_names (trùng (tờ, khóa tên) lấy mục đầu trong số mục khớp, không phải
    mục đầu tuyệt đối)."""
    BD, _, _ = loi()
    ds = [(BD.strip_accents(ten), (str(to), BD._field_key(ten)), BD._sort_key(str(to) + '_0'),
           {'ten': ten, 'to': str(to), 'tam': list(e.get('tam') or [])})
          for to, ds_to in cac_to for e in ds_to or [] for ten in [e.get('ten') or '']]
    return ds, _chi_muc_tu([goc for goc, _, _, _ in ds])


def _tim_xu_dong_chi_muc(muc, q):
    """BD.search_field_names trên chỉ mục _chi_muc_xu_dong: khớp mọi từ, khử trùng (tờ, khóa tên) mục đầu, xếp tờ rồi tên bỏ dấu."""
    BD, _, _ = loi()
    tu = list(dict.fromkeys(BD.strip_accents(q).split()))
    if not tu:
        return []
    ds, chi_tu = muc
    vi_tri = sorted(_vi_tri_khop(chi_tu, tu)) if chi_tu is not None else range(len(ds))
    thay, khop = set(), []
    for i in vi_tri:
        goc, khoa, khoa_sap, d = ds[i]
        if khoa in thay or (chi_tu is None and not all(t in goc for t in tu)):
            continue
        thay.add(khoa)
        khop.append(((khoa_sap, goc), d))
    khop.sort(key=lambda x: x[0])
    return [d for _, d in khop[:50]]


def tim_chu(phien, db, q):
    """Như GET /api/ban-do/tim-chu: thửa Bước 1 cả xã có tên chủ chứa mọi từ đã gõ (không dấu cũng được)."""
    BD, _, _ = loi()
    dl = du_lieu(phien, db.id)
    ds, tong = _tim_trong_chi_muc(_chi_muc_tim(db.id, dl), q)
    bo, theo_bo, tep = cac_bo(phien, db.id)
    hc = BD.two_level_sheets(bo, theo_bo, quy_doi(db))
    to_hien = {(n['bo'], n['to_cu']): t for t, nguon in hc.items() for n in nguon}
    # Xứ đồng của mọi tờ chỉ đổi khi bản vẽ đổi: nhớ theo dấu vân tay (bộ, tờ, id, sha256, tờ hiện) — không nhớ thì mỗi lượt
    # gõ tìm lại đọc + giải nén + phân tích JSON của cả ~313 tờ (nhớ tờ chỉ giữ 60) rồi tính lại xu_dong_tu_thua, vài giây/lượt.
    ds_to = [(ma_bo, so_to, *tep[(ma_bo, so_to)], to_hien.get((ma_bo, so_to), so_to))
             for ma_bo in bo['bo'] for so_to in theo_bo[ma_bo]]
    khoa = (db.id, hashlib.sha256(repr(ds_to).encode()).hexdigest())
    with _KHOA:
        muc_xd = _NHO_XD.get(khoa)
        if muc_xd is not None:
            _NHO_XD.move_to_end(khoa)
    if muc_xd is None:
        cac_to = []
        for ma_bo, so_to, id_, sha, hien in ds_to:
            tj = doc_to(phien, id_, sha)
            cac_to.append((hien, tj.get('xu_dong') or BD.field_name_of_parcel(tj.get('thua') or [])))
        muc_xd = _chi_muc_xu_dong(cac_to)
        with _KHOA:
            _NHO_XD[khoa] = muc_xd
            _NHO_XD.move_to_end(khoa)
            while len(_NHO_XD) > NHO_DL_TOI_DA:
                _NHO_XD.popitem(last=False)
    return {'co_buoc_1': bool(dl['dot']), 'loi': dl['loi_gd1'], 'tong': tong, 'ds': ds,
            'xu_dong': _tim_xu_dong_chi_muc(muc_xd, q)}


# ------------------------------------------------------------------------------------------------------------ app điện thoại
def _cach_dien_thoai(phien, db, cach, ma_bo):
    """Cách xem của app Bá Nin Quét → (tep, xem, ds, ghep_b1): xem = {'cach', 'bo', 'ten'}; ds = {tờ hiện: (mã bộ, tờ trong bộ, nhãn)}
    theo thứ tự tờ; ghep_b1 = số tờ khớp khóa Bước 1 (tờ 2 cấp, hay bộ chính). cach None + ma_bo '' = mặc định: tờ 2 cấp khi địa bàn có
    bảng xã cũ, không thì bộ chính. cach 'hai_cap' = tờ 2 cấp (mọi bộ thuộc xã cũ, nguồn đầu là lớp chính như trang Bản đồ); cach '' =
    một bộ (ma_bo, '' = bộ chính) — xem được cả bộ không thuộc xã cũ nào."""
    BD, _, paths = loi()
    bo, theo_bo, tep = cac_bo(phien, db.id)
    _can_bo(bo)
    if cach is None:
        cach = CACH_HAI_CAP if not ma_bo and BD.two_level_sheets(bo, theo_bo, quy_doi(db)) else ''
    if cach:
        if ma_bo:
            raise sai('bo', 'Cách xem tờ 2 cấp gồm mọi bộ — không chọn bộ.')
        hc = hai_cap(db, bo, theo_bo, cach)
        ds = {str(t): (hc[t][0]['bo'], hc[t][0]['to_cu'], BD.two_level_sheet_label(t, hc[t], '', {})) for t in paths.sort_sheets(hc)}
        return tep, {'cach': cach, 'bo': '', 'ten': 'Tờ 2 cấp'}, ds, True
    ma = trong(ma_bo, list(bo['bo']), 'bo') if ma_bo else bo['chinh']
    return tep, {'cach': '', 'bo': ma, 'ten': BD.set_name(bo, ma)}, {t: (ma, t, t) for t in theo_bo[ma]}, ma == bo['chinh']


DT_DANG = 2        # dạng tờ của app: tăng khi thêm / đổi trường (2 = thêm wgs84, mau, status — 16/11/2026) → mọi tờ đổi phien_ban, app tải lại


def _phien_ban_dt(sha, moc, t):
    return hashlib.sha256(f'{DT_DANG}|{sha}|{moc}|{t}'.encode()).hexdigest()[:16]


def dien_thoai_ds(phien, db, cach=None, ma_bo=''):
    """Danh sách tờ cho app điện thoại tải về (cách xem như _cach_dien_thoai): các cách xem có (tờ 2 cấp? + từng bộ), cách đang xem và mỗi
    tờ một `phien_ban` — đổi khi bản vẽ đổi hay (cách xem ghép Bước 1) khi Bước 1 / quy chủ đổi: app chỉ tải lại tờ đổi."""
    BD, _, _ = loi()
    bo, theo_bo, _ = cac_bo(phien, db.id)
    _can_bo(bo)
    tep, xem, ds, ghep_b1 = _cach_dien_thoai(phien, db, cach, ma_bo)
    moc = repr(_moc(phien, db.id)) if ghep_b1 else ''
    xa = BD.old_commune_of_set(bo, quy_doi(db))
    return {'xem': xem, 'hai_cap': bool(BD.two_level_sheets(bo, theo_bo, quy_doi(db))), 'chinh': bo['chinh'],
            'bo': [{'ma': m, 'ten': b['ten'], 'so_to': len(theo_bo[m]), 'xa_cu': (xa[m] or {}).get('ten', '')} for m, b in bo['bo'].items()],
            'to': [{'to': t, 'nhan': nhan, 'phien_ban': _phien_ban_dt(tep[(m, tc)][1], moc, t)} for t, (m, tc, nhan) in ds.items()]}


def dien_thoai_to(phien, db, so_to, cach=None, ma_bo=''):
    """Tờ cho app điện thoại (tối đa NHIEU_TO_TOI_DA mỗi lần) → bytes JSON `{'to': [{to, nhan, bo, to_cu, loi, phien_ban, thua}]}`: thửa
    giữ tọa độ VN-2000 (bảng tọa độ đỉnh, chép tọa độ) và WGS84 [lon, lat] (vẽ khớp ảnh nền vệ tinh / đường phố); `chu` = chủ đã ghép như
    GeoJSON của trang (xác minh → Bước 1 + quy chủ → bản vẽ), `chu_ban_do` = chủ ghi trên bản vẽ; `dia_chi`, `trang_thai`, `mau` (màu tô
    theo trạng thái Bước 1) như GeoJSON."""
    BD, _, _ = loi()
    tep, xem, ds, ghep_b1 = _cach_dien_thoai(phien, db, cach, ma_bo)
    ten = [x.strip() for x in str(so_to).split(',') if x.strip()]
    if not ten or len(ten) > NHIEU_TO_TOI_DA:
        raise sai('so_to', f'Mỗi lần xin từ 1 đến {NHIEU_TO_TOI_DA} tờ.')
    ten = [trong(t, list(ds), 'so_to', 'Không có tờ này — tải lại danh sách tờ.') for t in ten]
    moc = repr(_moc(phien, db.id)) if ghep_b1 else ''
    dl = du_lieu(phien, db.id) if ghep_b1 else None
    # Thân từng tờ đóng gói nhớ như nhieu_to: app xin lại cùng lô tờ (tải lại/kiểm phien_ban) thì khỏi ghép + JSON
    # lại 40 tờ (đo giả lập 21/12/2026: ~57 ms/lượt 40 tờ × 50 thửa, tờ thật đa giác nhiều đỉnh còn hơn). Khóa mang
    # mốc dữ liệu ghép (qua moc) + sha256 tờ: Bước 1/quy chủ/bản vẽ đổi là khóa đổi, không trả bản cũ.
    out = []
    for t in ten:
        m, tc, nhan = ds[t]
        id_, sha = tep[(m, tc)]
        khoa = (db.id, moc, id_, sha, t, nhan, m, tc, bool(xem['cach']))
        with _KHOA:
            b = _NHO_DT.get(khoa)
            if b is not None:
                _NHO_DT.move_to_end(khoa)
        if b is None:
            tj = doc_to(phien, id_, sha)
            thua = BD.merge_parcels(BD.two_level_sheet(tj, t) if xem['cach'] else tj, dl['gd1'] if dl else {}, dl['cap_nhat'] if dl else {})
            b = _json({'to': t, 'nhan': nhan, 'bo': m, 'to_cu': tc, 'loi': tj.get('loi') or '', 'phien_ban': _phien_ban_dt(sha, moc, t),
                    'thua': [{'so_thua': x['so_thua'], 'so_khac': ', '.join(str(s) for s in x.get('so_khac') or []),
                              'ma_loai_dat': x.get('ma_loai_dat') or '', 'dien_tich': x.get('dien_tich'), 'dien_tich_tinh': x.get('dien_tich_tinh'),
                              'chu': x['chu_xac_minh'] or x['chu_gd1'] or x.get('chu') or '', 'chu_ban_do': x.get('chu') or '',
                              'dia_chi': x['dia_chi_gd1'] or x.get('dia_chi') or '', 'ghi_chu': x.get('ghi_chu') or '',
                              'canh_bao': x.get('canh_bao') or '', 'vn2000': x['vn2000'], 'wgs84': x.get('wgs84') or [],
                              'trang_thai': x['trang_thai'], 'mau': x['mau']} for x in thua if x.get('vn2000')]})
            with _KHOA:
                _NHO_DT[khoa] = b
                while len(_NHO_DT) > NHO_GON_TOI_DA:
                    _NHO_DT.popitem(last=False)
        out.append(b)
    return b'{"to":[' + b','.join(out) + b']}'


# ------------------------------------------------------------------------------------------------------------ thẻ thửa + quy chủ
def tim_thua(phien, db, so_to, ma, cach=''):
    """(JSON tờ lớp chính kèm 'ma_bo', thửa có mã ma) như _tim_thua của máy: theo bộ — tờ của bộ chính; cach=hai_cap — so_to là tờ 2 cấp,
    bản vẽ bộ nguồn đầu mang số tờ 2 cấp (mã thửa = khóa Bước 1). Tờ / thửa ngoài danh sách → 422."""
    BD, _, paths = loi()
    bo, theo_bo, tep = cac_bo(phien, db.id)
    _can_bo(bo)
    hc = hai_cap(db, bo, theo_bo, cach)
    if hc:
        so_to = trong(so_to, [str(t) for t in paths.sort_sheets(hc)], 'so_to')
        ma_bo, to_file = hc[so_to][0]['bo'], hc[so_to][0]['to_cu']
        tj = BD.two_level_sheet(doc_to(phien, *tep[(ma_bo, to_file)]), so_to)
    else:
        ma_bo = bo['chinh']
        so_to = trong(so_to, theo_bo[ma_bo], 'so_to')
        tj = doc_to(phien, *tep[(ma_bo, so_to)])
    ma = unicodedata.normalize('NFC', str(ma or '')).strip()
    t = next((x for x in tj.get('thua') or [] if x.get('so_thua') is not None and BD.parcel_key(tj['to'], x['so_thua']) == ma), None)
    if not ma or t is None:
        raise sai('ma', f'Không có thửa {ma[:30]} trên tờ {so_to} — tải lại trang rồi chọn lại.')
    return {**tj, 'ma_bo': ma_bo}, t


def _the(phien, db, dl, tj, t):
    """Dữ liệu tab Quy chủ của một thửa bộ chính (dạng the của máy, che_do 'trung_tam'): ô = Tên chủ / Ghi chú đã phủ quy chủ; lý do
    không sửa được (TDP khác khi đang chọn một TDP); 'ngoai_ds' — thửa không có trong Bước 1: vẫn sửa được, tên chỉ để nhận diện; sửa
    lần cuối lúc / bởi ai (sửa trên máy chủ). 'don' = ba ô tab Tiến độ đơn (13/12/2026), đọc từ cùng nguồn (gd1 đã phủ / ngoài danh sách)."""
    BD, _, _ = loi()
    ma = BD.parcel_key(tj['to'], t['so_thua'])
    g = BD.merge_parcels({'to': tj['to'], 'thua': [t]}, dl['gd1'], dl['cap_nhat'], dl['tdp'])[0]
    r = dl['gd1'].get(ma)
    cn = dl['cap_nhat'].get(ma) or {}
    out = {'ma': ma, 'to': str(tj['to']), 'so_thua': t['so_thua'], 'trang_thai': g['trang_thai'], 'tdp': g['tdp'], 'che_do': 'trung_tam',
           'chu_b1': g['chu_gd1'], 'sheet': g['sheet_nguon'], 'ly_do': '', 'sua_luc': cn.get('Cập nhật lúc', ''), 'phien': '',
           'o': {'chu': '', 'ghi_chu': ''}, 'don': {'trang_thai': '', 'in_lai': '', 'ghi_chu_don': ''}, 'ghi_nen': None, 'sua_boi': '', 'ngoai_ds': r is None}
    if g['trang_thai'] == 'TDP khác':
        out['ly_do'] = 'tdp_khac'
    elif r is None:
        n = dl['ngoai'].get(ma) or {}
        out['o'] = {k: BD.T.normalize_register(n.get(c)) for k, c in O_QUY_CHU.items()}
        out['don'] = {k: BD.T.normalize_register(n.get(c)) for k, c in O_TRANG_THAI_DON.items()}
    else:
        out['phien'] = dl['dot'].get(r.get('TDP', ''), '')
        out['o'] = {k: BD.T.normalize_register(r.get(c)) for k, c in O_QUY_CHU.items()}
        out['don'] = {k: BD.T.normalize_register(r.get(c)) for k, c in O_TRANG_THAI_DON.items()}
    # người sửa trên máy chủ — chỉ khi giá trị đang hiện là của lần sửa đó (máy quản trị sửa muộn hơn thì không nêu tên)
    sua = phien.execute(select(M.NguoiDung.ho_ten, M.NguoiDung.email, M.QuyChuSua.gia_tri)
                        .join(M.QuyChuSua, M.QuyChuSua.nguoi_dung_id == M.NguoiDung.id)
                        .where(M.QuyChuSua.dia_ban_id == db.id, M.QuyChuSua.ma_to_thua == ma)).first()
    if sua:
        hien = ((dl['ngoai'] if out['ngoai_ds'] else dl['moi_nk']).get(ma) or {}).get('luc') or {}
        if any(hien.get(c) == l for c, l in ((sua.gia_tri or {}).get('luc') or {}).items()):
            out['sua_boi'] = sua.ho_ten or sua.email.split('@')[0]
    return out


def the_thua(phien, db, so_to, ma, cach='', tdp=''):
    """Như GET /api/ban-do/thua của máy: mở tab Quy chủ của thẻ thửa. Không ghi gì."""
    tdp = chon_tdp(phien, db, tdp)
    tj, t = tim_thua(phien, db, so_to, ma, cach)
    return _the(phien, db, du_lieu(phien, db.id, tdp), tj, t)


def _props(dl, tj, t):
    """Thuộc tính GeoJSON mới của thửa vừa lưu (trang vá tại chỗ) — như _props của máy."""
    BD, _, _ = loi()
    p = BD.geojson(BD.merge_parcels({'to': tj['to'], 'thua': [t]}, dl['gd1'], dl['cap_nhat'], dl['tdp']), tj['ma_bo'])['features']
    return p[0]['properties'] if p else None


def khoa_thua(phien, db_id, ma):
    """Khóa tư vấn theo thửa, giữ tới hết giao dịch: hai lượt ghi quy chủ cùng thửa đi lần lượt (người sau đọc giá trị của người trước)."""
    phien.execute(text('SELECT pg_advisory_xact_lock(hashtext(:k))'), {'k': f'quy_chu:{db_id}:{ma}'})


def ghi_quy_chu_sua(phien, ai, db_id, ma, noi, truoc, sau):
    """Chỗ ghi quy chủ trên máy chủ, dùng chung cho thẻ thửa trang Bản đồ (luu_quy_chu: Tên chủ / Ghi chú) và trang Nhập đơn
    (trung_tam/chu_don.py: Thông tin chủ): các cột `sau` ({cột của COT_QUY_CHU: giá trị mới}) của thửa `ma` vào quy_chu_sua (một dòng
    mỗi thửa; 'luc' theo cột = bây giờ, giờ Việt Nam; noi = {'TDP', 'Phiên', 'Sheet'} của thửa lúc sửa; tăng phien_ban) + nhật ký (`truoc`
    / `sau` từng cột) + sự kiện 'quy_chu' (trang đang mở đọc lại thửa). Bên gọi giữ khoa_thua trước khi đọc giá trị để so. Dòng đang
    giữ tên của thửa lúc còn ngoài danh sách phân loại (Sheet = NGOAI_DS) mà nay ghi như thửa trong danh sách (hay ngược lại): bỏ các cột
    cũ — tên để nhận diện không thành quy chủ của danh sách. Trừ ba cột trạng thái đơn: tiến độ đơn không phụ thuộc quy chủ / danh sách,
    giữ lại cả giá trị lẫn 'luc' của chúng khi thửa đổi phía (13/12/2026)."""
    luc = datetime.now(GIO_VN).strftime('%Y-%m-%d %H:%M:%S')
    dong = phien.execute(select(M.QuyChuSua).where(M.QuyChuSua.dia_ban_id == db_id, M.QuyChuSua.ma_to_thua == ma)).scalar_one_or_none()
    g = dict(dong.gia_tri) if dong is not None else {}
    if (g.get('Sheet') == NGOAI_DS) != (noi.get('Sheet') == NGOAI_DS):
        giu = {c: g[c] for c in O_TRANG_THAI_DON.values() if c in g}
        giu_luc = {c: v for c, v in (g.get('luc') or {}).items() if c in O_TRANG_THAI_DON.values()}
        g = {**giu, 'luc': giu_luc} if giu or giu_luc else {}
    g.update({'luc': dict(g.get('luc') or {}), **noi})
    for cot, v in sau.items():
        g[cot] = v
        g['luc'][cot] = luc
    if dong is None:
        phien.add(M.QuyChuSua(dia_ban_id=db_id, ma_to_thua=ma, gia_tri=g, nguoi_dung_id=ai.nguoi.id))
    else:
        dong.gia_tri, dong.nguoi_dung_id, dong.phien_ban, dong.sua_luc = g, ai.nguoi.id, dong.phien_ban + 1, func.now()
    phien.flush()
    nhat_ky.ghi(phien, ai, 'sua', 'quy_chu', ma, truoc=truoc, sau=sau, dia_ban_id=db_id)
    dong_bo.phat(phien, 'sua', 'quy_chu', ma, db_id, {'ma': ma, 'cot': list(sau)})


def luu_quy_chu(phien, ai, db, so_to, ma, gia_tri, goc, cach='', tdp=''):
    """Như PUT /api/ban-do/quy-chu của máy (chế độ máy): chỉ ô đổi so với lúc mở thẻ (so bằng T.normalize_register); ô đổi mà giá trị hiện có khác
    lúc mở thẻ (người khác vừa sửa) → 409 du_lieu_doi kèm `xung_dot` + `the` mới, không ghi. Khóa tư vấn theo thửa (pg_advisory_xact_lock,
    giữ tới hết giao dịch): hai người lưu cùng thửa thì người sau đọc giá trị của người trước rồi mới so. Ghi quy_chu_sua + nhật ký (trước
    / sau từng cột) + sự kiện 'quy_chu' (trang khác đang mở đọc lại thửa). Thửa không có trong danh sách phân loại (18/11/2026): ghi với
    Sheet = NGOAI_DS (tên để nhận diện — không vào Bước 1 / Cần quy chủ / Tiến độ). → {'da_luu', 'cau', 'the', 'thua', 'xung_dot'}."""
    BD, _, _ = loi()
    for k in (*gia_tri, *goc):
        if k not in O_QUY_CHU:
            raise sai('gia_tri', f'Ô "{str(k)[:30]}" không sửa được từ bản đồ.')
    if any(len(str(v)) > O_QUY_CHU_DAI for v in gia_tri.values()):
        raise sai('gia_tri', f'Mỗi ô tối đa {O_QUY_CHU_DAI} ký tự.')
    tdp = chon_tdp(phien, db, tdp)
    tj, t = tim_thua(phien, db, so_to, ma, cach)
    ma = BD.parcel_key(tj['to'], t['so_thua'])
    khoa_thua(phien, db.id, ma)
    dl = du_lieu(phien, db.id, tdp, nho=False)
    the = _the(phien, db, dl, tj, t)
    if the['ly_do'] == 'tdp_khac':
        raise LoiApi(422, 'khong_sua_duoc', f'Thửa thuộc TDP {the["tdp"]} — ngoài Thôn / TDP đang chọn. Đổi thôn ở ô Địa bàn làm việc đầu '
                     'trang để cập nhật.')
    moi = {k: BD.T.normalize_register(v) for k, v in gia_tri.items()}
    goc = {k: BD.T.normalize_register(goc.get(k, '')) for k in O_QUY_CHU}
    doi = [k for k in O_QUY_CHU if k in moi and moi[k] != goc[k]]
    if not doi:
        return {'da_luu': [], 'cau': '', 'the': the, 'thua': None, 'xung_dot': []}
    xd = [{'o': k, 'cot': O_QUY_CHU[k], 'hien_tai': the['o'][k]} for k in doi if the['o'][k] != goc[k]]
    if xd:
        raise LoiApi(409, DU_LIEU_DOI, '; '.join(f'Không lưu "{x["cot"]}": người khác vừa sửa — giờ là "{x["hien_tai"]}"' for x in xd)
                     + '. Ô đã nạp lại giá trị mới, sửa lại nếu cần.', xung_dot=xd, the=the)
    r = dl['gd1'].get(ma)
    noi = {'TDP': '', 'Phiên': '', 'Sheet': NGOAI_DS} if r is None else {'TDP': r.get('TDP', ''), 'Phiên': the['phien'], 'Sheet': r.get('Sheet nguồn', '')}
    ghi_quy_chu_sua(phien, ai, db.id, ma, noi,
                    truoc={O_QUY_CHU[k]: goc[k] for k in doi}, sau={O_QUY_CHU[k]: moi[k] for k in doi})
    dl2 = du_lieu(phien, db.id, tdp, nho=False)
    return {'da_luu': [O_QUY_CHU[k] for k in doi], 'cau': f'Đã lưu thửa {ma}', 'the': _the(phien, db, dl2, tj, t), 'thua': _props(dl2, tj, t),
            'xung_dot': []}


def luu_trang_thai_don(phien, ai, db, so_to, ma, gia_tri, goc, cach='', tdp=''):
    """Như luu_quy_chu nhưng cho tab Tiến độ đơn (13/12/2026, D1–D6): chỉ ô đổi so với lúc mở thẻ; ô đổi mà giá trị hiện khác lúc
    mở thẻ (người khác vừa sửa) → 409 du_lieu_doi kèm `xung_dot` + `the` mới, không ghi. 'trang_thai' phải là một trong TRANG_THAI_DON,
    'in_lai' một trong IN_LAI, 'ghi_chu_don' chữ tự do (tối đa O_QUY_CHU_DAI ký tự). Ghi quy_chu_sua + nhật ký + sự kiện 'quy_chu' như
    quy chủ (trang khác đang mở đọc lại thửa). → {'da_luu', 'cau', 'the', 'thua', 'xung_dot'}."""
    BD, _, _ = loi()
    for k in (*gia_tri, *goc):
        if k not in O_TRANG_THAI_DON:
            raise sai('gia_tri', f'Ô "{str(k)[:30]}" không sửa được từ bản đồ.')
    if any(len(str(v)) > O_QUY_CHU_DAI for v in gia_tri.values()):
        raise sai('gia_tri', f'Mỗi ô tối đa {O_QUY_CHU_DAI} ký tự.')
    tdp = chon_tdp(phien, db, tdp)
    tj, t = tim_thua(phien, db, so_to, ma, cach)
    ma = BD.parcel_key(tj['to'], t['so_thua'])
    khoa_thua(phien, db.id, ma)
    dl = du_lieu(phien, db.id, tdp, nho=False)
    the = _the(phien, db, dl, tj, t)
    if the['ly_do'] == 'tdp_khac':
        raise LoiApi(422, 'khong_sua_duoc', f'Thửa thuộc TDP {the["tdp"]} — ngoài Thôn / TDP đang chọn. Đổi thôn ở ô Địa bàn làm việc đầu '
                     'trang để cập nhật.')
    moi = {k: BD.T.normalize_register(v) for k, v in gia_tri.items()}
    goc = {k: BD.T.normalize_register(goc.get(k, '')) for k in O_TRANG_THAI_DON}
    if moi.get('trang_thai', '') not in TRANG_THAI_DON:
        raise sai('gia_tri', f'Trạng thái đơn phải là một trong: {", ".join(repr(x) for x in TRANG_THAI_DON[1:])}.')
    if moi.get('in_lai', '') not in IN_LAI:
        raise sai('gia_tri', f'In lại phải là một trong: {", ".join(repr(x) for x in IN_LAI[1:])}.')
    doi = [k for k in O_TRANG_THAI_DON if k in moi and moi[k] != goc[k]]
    if not doi:
        return {'da_luu': [], 'cau': '', 'the': the, 'thua': None, 'xung_dot': []}
    xd = [{'o': k, 'cot': O_TRANG_THAI_DON[k], 'hien_tai': the['don'][k]} for k in doi if the['don'][k] != goc[k]]
    if xd:
        raise LoiApi(409, DU_LIEU_DOI, '; '.join(f'Không lưu "{x["cot"]}": người khác vừa sửa — giờ là "{x["hien_tai"]}"' for x in xd)
                     + '. Ô đã nạp lại giá trị mới, sửa lại nếu cần.', xung_dot=xd, the=the)
    r = dl['gd1'].get(ma)
    noi = {'TDP': '', 'Phiên': '', 'Sheet': NGOAI_DS} if r is None else {'TDP': r.get('TDP', ''), 'Phiên': the['phien'], 'Sheet': r.get('Sheet nguồn', '')}
    ghi_quy_chu_sua(phien, ai, db.id, ma, noi,
                    truoc={O_TRANG_THAI_DON[k]: goc[k] for k in doi}, sau={O_TRANG_THAI_DON[k]: moi[k] for k in doi})
    dl2 = du_lieu(phien, db.id, tdp, nho=False)
    return {'da_luu': [O_TRANG_THAI_DON[k] for k in doi], 'cau': f'Đã lưu trạng thái đơn thửa {ma}', 'the': _the(phien, db, dl2, tj, t),
            'thua': _props(dl2, tj, t), 'xung_dot': []}


def chuyen_trang_thai_don_hang_loat(phien, ai, db, ma_ds, trang_thai=None, in_lai=None):
    """Đổi trạng thái đơn / In lại cho các thửa ĐÃ CHỌN (17/12/2026, thay luật D4 chỉ 'đã kiểm, chưa ký' →
    'đã thu đơn' khiến hộp "Thửa của chủ này" không ấn được khi không thửa nào ở trạng thái đó): áp đúng giá trị
    người dùng chọn cho từng thửa được tick (một thửa hay hàng loạt như nhau), thửa đã đúng giá trị thì bỏ qua
    kèm lý do, thửa không có trong địa bàn bỏ qua. trang_thai/in_lai = None nghĩa là không đổi cột đó; '' = xóa
    đánh dấu. Mỗi thửa khóa tư vấn riêng theo thứ tự mã đã sắp; một giao dịch cho cả lượt.
    → {'da_chuyen', 'bo_qua', 'cau'}."""
    BD, _, _ = loi()
    doi = {}
    if trang_thai is not None:
        if trang_thai not in TRANG_THAI_DON:
            raise sai('trang_thai', f'Trạng thái đơn phải là một trong: {", ".join(repr(x) for x in TRANG_THAI_DON[1:])}.')
        doi['Trạng thái đơn'] = trang_thai
    if in_lai is not None:
        if in_lai not in IN_LAI:
            raise sai('in_lai', f'In lại phải là một trong: {", ".join(repr(x) for x in IN_LAI[1:])}.')
        doi['In lại'] = in_lai
    if not doi:
        raise sai('trang_thai', 'Chưa chọn trạng thái đơn hay In lại để đổi.')
    if not ma_ds:
        raise sai('ma', 'Chưa chọn thửa nào.')
    if len(ma_ds) > HANG_LOAT_TOI_DA:
        raise sai('ma', f'Tối đa {HANG_LOAT_TOI_DA} thửa một lần.')
    ma_ds = sorted({BD.T.normalize_register(m) for m in ma_ds if BD.T.normalize_register(m)})
    if any(len(m) > 80 for m in ma_ds):
        raise sai('ma', 'Mã tờ-thửa tối đa 80 ký tự.')
    dl = du_lieu(phien, db.id, '', nho=False)
    da_chuyen, bo_qua = [], []
    for ma in ma_ds:
        khoa_thua(phien, db.id, ma)
        rec = dl['gd1'].get(ma) or dl['moi_nk'].get(ma) or dl['ngoai'].get(ma)
        if rec is None:
            bo_qua.append({'ma': ma, 'ly_do': 'Không có thửa này trong địa bàn.'})
            continue
        truoc = {cot: BD.T.normalize_register(rec.get(cot)) for cot in doi}
        sau = {cot: v for cot, v in doi.items() if truoc[cot] != v}
        if not sau:
            bo_qua.append({'ma': ma, 'ly_do': 'Đã đúng giá trị đã chọn — không cần đổi.'})
            continue
        sheet = rec.get('Sheet nguồn') or rec.get('Sheet') or NGOAI_DS
        ghi_quy_chu_sua(phien, ai, db.id, ma,
                        {'TDP': rec.get('TDP', ''), 'Phiên': dl['dot'].get(rec.get('TDP', ''), ''), 'Sheet': sheet},
                        truoc={cot: truoc[cot] for cot in sau}, sau=sau)
        da_chuyen.append(ma)
    mo_ta = ', '.join(f'{cot} = "{v or "chưa đánh dấu"}"' for cot, v in doi.items())
    return {'da_chuyen': da_chuyen, 'bo_qua': bo_qua,
            'cau': f'Đã đổi {len(da_chuyen)} thửa ({mo_ta})' + (f', bỏ qua {len(bo_qua)} thửa' if bo_qua else '')}


def ap_dung_keo_sheet(phien, ai, db, tdp, se_keo):
    """Áp các ô kéo từ sheet TDP Drive về CSDL (đồng bộ hai chiều 17/12/2026): se_keo từ
    dong_bo_tdp.ke_hoach_keo_sheet [{ma, cot_csdl, tren_sheet, phia_csdl}]. Chỉ ghi thửa có trong danh sách
    phân loại thuộc đúng TDP; khóa từng thửa, ghi quy_chu_sua + nhật ký + sự kiện như sửa trên bản đồ.
    → {'da_keo': [mã], 'bo_qua': [{ma, ly_do}]}."""
    BD, _, _ = loi()
    dl = du_lieu(phien, db.id, '', nho=False)
    theo_ma = {}
    for x in se_keo:
        theo_ma.setdefault(x['ma'], {})[x['cot_csdl']] = x
    da_keo, bo_qua = [], []
    for ma in sorted(theo_ma):
        khoa_thua(phien, db.id, ma)
        rec = dl['gd1'].get(ma)
        if rec is None or BD.T.normalize_register(rec.get('TDP')) != tdp:
            bo_qua.append({'ma': ma, 'ly_do': f'Thửa không thuộc TDP {tdp} trong danh sách phân loại — không kéo về.'})
            continue
        truoc = {cot: BD.T.normalize_register(rec.get(cot)) for cot in theo_ma[ma]}
        sau = {cot: x['tren_sheet'] for cot, x in theo_ma[ma].items() if truoc[cot] != x['tren_sheet']}
        if not sau:
            continue
        ghi_quy_chu_sua(phien, ai, db.id, ma,
                        {'TDP': tdp, 'Phiên': dl['dot'].get(tdp, ''), 'Sheet': rec.get('Sheet nguồn', '')},
                        truoc={cot: truoc[cot] for cot in sau}, sau=sau)
        da_keo.append(ma)
    return {'da_keo': da_keo, 'bo_qua': bo_qua}

def ds_quy_chu_sua(phien, db):
    """Quy chủ sửa trên máy chủ của địa bàn (bảng quy_chu_sua) cho day_len kéo về máy quản trị: [{'ma', 'gia_tri' (cột, 'luc', TDP,
    Phiên, Sheet), 'nguoi' (họ tên / phần trước @ của người sửa lần cuối)}] theo mã."""
    out = []
    for ma, g, ho_ten, email in phien.execute(select(M.QuyChuSua.ma_to_thua, M.QuyChuSua.gia_tri, M.NguoiDung.ho_ten, M.NguoiDung.email)
                                              .outerjoin(M.NguoiDung, M.NguoiDung.id == M.QuyChuSua.nguoi_dung_id)
                                              .where(M.QuyChuSua.dia_ban_id == db.id).order_by(M.QuyChuSua.ma_to_thua)):
        out.append({'ma': ma, 'gia_tri': g, 'nguoi': ho_ten or (email or '').split('@')[0]})
    return out


def dong_nhat_ky_tu_may_chu(ds, nhat_ky):
    """Chạy ở MÁY QUẢN TRỊ (day_len): ds = ds_quy_chu_sua của máy chủ, nhat_ky = dòng nhật ký quy chủ của máy (quy_chu.read_journal) →
    các dòng nhật ký cần thêm: mỗi cột đã sửa trên máy chủ một dòng (Thời điểm = lúc sửa trên máy chủ, Máy = "Máy chủ trung tâm · <người>",
    Cũ = giá trị mới nhất của cột đó trong nhật ký máy lúc kéo). Dòng đã có (cùng mã, cột, giá trị, thời điểm) không thêm lại — kéo bao
    nhiêu lần cũng vậy. "Mới nhất" vẫn theo cột Thời điểm (quy_chu.moi_nhat): máy sửa cùng cột muộn hơn thì bản của máy vẫn thắng."""
    import quy_chu as QC
    da_co = {(d.get(QC.COLUMN_CODE), d.get('Cột'), d.get('Mới', ''), d.get('Thời điểm', '')) for d in nhat_ky}
    hien, hien_ngoai = QC.latest(nhat_ky), QC.outside_list(nhat_ky)
    out = []
    for r in ds:
        g = r['gia_tri'] or {}
        cu = (hien_ngoai if g.get('Sheet') == NGOAI_DS else hien).get(r['ma']) or {}
        for cot, luc in sorted((g.get('luc') or {}).items(), key=lambda x: x[1]):
            if cot not in COT_QUY_CHU or cot not in g or (r['ma'], cot, g[cot], luc) in da_co:
                continue
            out.append({'Thời điểm': luc, 'Máy': f'Máy chủ trung tâm · {r["nguoi"]}' if r['nguoi'] else 'Máy chủ trung tâm',
                        'TDP': g.get('TDP', ''), 'Phiên': g.get('Phiên', ''), 'Sheet': g.get('Sheet', ''), QC.COLUMN_CODE: r['ma'], 'Cột': cot,
                        'Cũ': cu.get(cot, ''), 'Mới': g[cot]})
    return out


# ------------------------------------------------------------------------------------------------------------ đọc trên máy quản trị
def doc_may(goc, ma):
    """Bản đồ của địa bàn `ma` trong thư mục dự án `goc` (chạy ở máy quản trị — lệnh day_len) → {'chinh', 'bo': [{'ma', 'ten', 'mau',
    'xa_cu'?, 'to': {tờ: đường dẫn JSON}}], 'phan_loai': [{'tdp', 'phien', 'luc', 'dong'}], 'quy_chu': {mã: …}, 'loi': [câu]}. Bộ theo
    bo_ban_do.json (config.read_map_set); Bước 1 = phiên mới nhất của từng TDP (paths.list_tdp, kể cả phiên chưa gắn TDP) đọc bằng
    BD.load_step1, 'luc' = lúc Bước 1 của phiên đó chạy ('thoi_gian' của phan_loai.json, giờ máy 'YYYY-MM-DDTHH:MM:SS'; '' khi không có) —
    máy chủ so với lượt Bước 1 chạy ở máy thợ (giu_buoc_1_may_tho); quy chủ = giá trị mới nhất của nhật ký quy chủ (quy_chu.moi_nhat) —
    đúng những thứ trang Bản đồ trên máy ghép."""
    BD, config, paths = loi()
    import quy_chu as QC
    dd = config.paths(goc, ma)
    cfg = config.read_map_set(dd['MAP_DIR'])
    out = {'chinh': cfg['chinh'], 'bo': [], 'phan_loai': [], 'quy_chu': {}, 'loi': []}
    for m, b in cfg['bo'].items():
        thu_muc = config.map_set_folder(m, dd['INPUT_MAP'], dd['MAP_DIR'])['JSON']
        to = {f.stem: f for f in sorted(thu_muc.glob('*.json'))} if thu_muc.is_dir() else {}
        out['bo'].append({'ma': m, 'ten': b['ten'], 'mau': b['mau'], **({'xa_cu': b['xa_cu']} if 'xa_cu' in b else {}), 'to': to})
    for tdp, cac_phien in paths.list_tdp(include_unassigned=True, dot_dir=dd['BATCH_DIR']).items():
        f = config.batch_folder(cac_phien[0], dd['BATCH_DIR'])['CLASSIFICATION'] / config.CLASSIFICATION_FILE
        try:
            luc = str(json.loads(f.with_name('phan_loai.json').read_text(encoding='utf-8')).get('thoi_gian') or '')
        except (OSError, ValueError, AttributeError):
            luc = ''
        try:
            out['phan_loai'].append({'tdp': tdp, 'phien': cac_phien[0], 'luc': luc, 'dong': BD.load_step1(f)})
        except (OSError, ValueError, KeyError) as e:
            out['loi'].append(f'Không đọc được kết quả Bước 1 phiên {cac_phien[0]}: {e}')
    try:
        out['quy_chu'] = moi_nhat_theo_cot(QC.read_journal(dd['MAP_JOURNAL']))
    except (OSError, ValueError) as e:
        out['loi'].append(f'Không đọc được nhật ký quy chủ: {e}')
    return out


def moi_nhat_theo_cot(nhat_ky):
    """quy_chu.moi_nhat kèm 'luc' = {cột: Thời điểm của lần sửa cuối cột đó} — máy chủ ghép từng cột với phần sửa trên máy chủ theo lúc
    sửa (ghep_quy_chu); Thời điểm của thửa chỉ là lần sửa cuối của bất kỳ cột nào. Kèm tên của thửa ngoài danh sách phân loại
    (quy_chu.outside_list, mang 'Sheet' = NGOAI_DS — thửa đã có trong moi_nhat thì bỏ): bản web cũng thấy tên gõ trên máy."""
    import quy_chu as QC
    out = QC.latest(nhat_ky)
    for ma, d in QC.outside_list(nhat_ky).items():
        out.setdefault(ma, {**d, 'TDP': '', 'Phiên': '', 'Sheet': NGOAI_DS})
    for d in QC._by_time(nhat_ky):
        ma, cot = d.get(QC.COLUMN_CODE), d.get('Cột')
        if ma in out and cot in QC.COLUMN_EDIT and (d.get('Sheet') == NGOAI_DS) == (out[ma].get('Sheet') == NGOAI_DS):
            out[ma].setdefault('luc', {})[cot] = d.get('Thời điểm', '')
    return out


# ------------------------------------------------------------------------------------------------------------ ghi (máy quản trị đẩy lên)
GIU_BO = {'them': 'thêm trên bản web, máy này không có', 'sua': 'sửa trên bản web, khác bản của máy này',
          'bo': 'đã bỏ trên bản web', 'chinh': 'được đặt làm bộ chính trên bản web'}


def ap_bo(phien, db, chinh, ds_bo, ghi_de=False):
    """Thay danh sách bộ của địa bàn: ds_bo = [{'ma', 'ten', 'mau', 'xa_cu'?, 'to': [số tờ máy quản trị đang có]}] theo thứ tự. Bộ không
    còn → xóa (kèm tờ); tờ không còn trong 'to' → xóa. Chỉ so với các bộ đang dùng (bo_luc NULL).
    Bộ làm trên trang Quản trị của bản web (sua_web_luc — 18/11/2026, như khai báo địa bàn / danh sách đã làm) thì máy chủ GIỮ bản của nó,
    trừ khi ghi_de: bộ chỉ có trên máy chủ không bị xóa; bộ sửa trên web khác bản gửi lên không bị đè (tờ của nó cũng không bị xóa); bộ
    đã bỏ trên web không được tạo lại; bộ chính đặt trên web giữ. Mỗi chỗ giữ một dòng 'giu_may_chu' {ma, ten, ly_do: them | sua | bo |
    chinh}. ghi_de: thay bằng bản gửi lên như trước, xóa dấu web. → {'them', 'sua', 'xoa' (mã bộ), 'xoa_to' (số tờ đã xóa), 'giu_may_chu'}."""
    # theo id (01/12/2026; trước đó không ORDER BY — thứ tự 'xoa' / 'giu_may_chu' theo vị trí dòng trong bảng). Bản Rust: nhap.rs bo_dang_dung
    co_san = {b.ma: b for b in phien.execute(select(M.BoBanDo).where(M.BoBanDo.dia_ban_id == db.id, M.BoBanDo.bo_luc.is_(None))
                                             .order_by(M.BoBanDo.id)).scalars()}
    bo_web = {b.ma: b for b in phien.execute(select(M.BoBanDo).where(M.BoBanDo.dia_ban_id == db.id, M.BoBanDo.bo_luc.is_not(None),
                                                                     M.BoBanDo.sua_web_luc.is_not(None)).order_by(M.BoBanDo.id)).scalars()
              if b.ma not in co_san}
    kq = {'them': [], 'sua': [], 'xoa': [], 'xoa_to': 0, 'giu_may_chu': []}
    giu_web = (lambda b: b is not None and b.sua_web_luc is not None and not ghi_de)

    def giu(b, ly_do):
        kq['giu_may_chu'].append({'ma': b.ma, 'ten': b.ten, 'ly_do': ly_do})
    moi = {b['ma'] for b in ds_bo}
    for ma, b in co_san.items():
        if ma not in moi:
            if giu_web(b):
                giu(b, 'them')
                continue
            phien.delete(b)
            kq['xoa'].append(ma)
    phien.flush()
    chinh_sv = next((b for b in co_san.values() if b.chinh and b.ma not in kq['xoa']), None)
    if giu_web(chinh_sv) and chinh_sv.ma != chinh:
        if chinh_sv.ma in moi:                         # bộ chỉ có trên máy chủ đã báo 'them'
            giu(chinh_sv, 'chinh')
        chinh = chinh_sv.ma
    for i, d in enumerate(ds_bo):
        gia_tri = {'ten': d['ten'], 'mau': d['mau'], 'xa_cu': d.get('xa_cu'), 'thu_tu': i, 'chinh': d['ma'] == chinh}
        b = co_san.get(d['ma'])
        if b is None and d['ma'] in bo_web and not ghi_de:
            giu(bo_web[d['ma']], 'bo')
            continue
        if giu_web(b):
            if any(getattr(b, k) != gia_tri[k] for k in ('ten', 'mau', 'xa_cu')):
                giu(b, 'sua')
            if b.chinh != gia_tri['chinh']:
                b.chinh = gia_tri['chinh']
                kq['sua'].append(b.ma)
            continue                                   # tên / màu / xã cũ / thứ tự và tờ (máy thợ đọc) giữ bản máy chủ
        if b is not None and ghi_de:
            b.sua_web_luc = None
        if b is None:
            b = M.BoBanDo(dia_ban_id=db.id, ma=d['ma'], **gia_tri)
            phien.add(b)
            phien.flush()
            kq['them'].append(d['ma'])
        else:
            if any(getattr(b, k) != v for k, v in gia_tri.items()):
                for k, v in gia_tri.items():
                    setattr(b, k, v)
                b.sua_luc = func.now()
                kq['sua'].append(d['ma'])
            r = phien.execute(delete(M.ToBanDo).where(M.ToBanDo.bo_id == b.id, M.ToBanDo.so_to.not_in([str(t) for t in d['to']])))
            kq['xoa_to'] += r.rowcount or 0
    phien.flush()
    return kq


def to_khac(phien, db, theo_bo):
    """theo_bo = {mã bộ: {tờ: sha256}} của máy quản trị → {mã bộ: [tờ máy chủ chưa có / sha256 khác]} (bộ chưa có trên máy chủ: mọi tờ)."""
    co = {}
    for ma, so_to, sha in phien.execute(select(M.BoBanDo.ma, M.ToBanDo.so_to, M.ToBanDo.sha256).join(M.ToBanDo, M.ToBanDo.bo_id == M.BoBanDo.id)
                                         .where(M.BoBanDo.dia_ban_id == db.id, M.BoBanDo.bo_luc.is_(None))):
        co[(ma, so_to)] = sha
    # bộ máy chủ không nhận (đã bỏ trên bản web — ap_bo giữ bản máy chủ): không hỏi tờ
    dung = set(phien.execute(select(M.BoBanDo.ma).where(M.BoBanDo.dia_ban_id == db.id, M.BoBanDo.bo_luc.is_(None))).scalars())
    return {ma: [t for t, sha in ds.items() if co.get((ma, str(t))) != sha] for ma, ds in theo_bo.items() if ma in dung}


def goc_to(tj):
    """Nguồn của một tờ trong JSON đủ (xuat_ban_do.py ghi): .dgn đọc ra tờ, lúc đọc, sha256 của .dgn lúc đọc, lỗi đọc → cột to_ban_do.goc (bảng
    file .dgn của trang Quản trị → Bộ bản đồ tính trạng thái như core.ban_do.danh_sach_dgn). Không nằm trong JSON gọn: sha256 của tờ (máy
    quản trị so để chỉ tải tờ đổi, app Bá Nin Quét so phien_ban) không đổi."""
    return {'nguon': str(tj.get('nguon') or ''), 'xuat_luc': str(tj.get('xuat_luc') or ''), 'sha_nguon': str(tj.get('sha_nguon') or ''),
            'loi': str(tj.get('loi') or '')[:300]}


def ap_to(phien, db, ma_bo, so_to, sha256, noi_dung, goc=None):
    """Ghi một tờ (nội dung gzip, đã kiểm sha256; goc: goc_to của JSON đủ — None = không đổi nguồn đang ghi). → 'them' | 'sua' |
    'khong_doi'. Bộ chưa có → LoiApi 404."""
    b = phien.execute(select(M.BoBanDo).where(M.BoBanDo.dia_ban_id == db.id, M.BoBanDo.ma == ma_bo, M.BoBanDo.bo_luc.is_(None))).scalar_one_or_none()
    if b is None:
        raise LoiApi(404, 'khong_co', f'Chưa có bộ "{ma_bo}" trên máy chủ — đẩy danh sách bộ trước.')
    try:
        sha, tj = mo_goi_to(noi_dung)
    except ValueError as e:
        raise sai('noi_dung', f'Tờ {so_to}: {e}.') from None
    if sha != sha256:
        raise LoiApi(422, 'sai_sha256', f'Tờ {so_to}: nội dung không khớp sha256 — đẩy lại.')
    t = phien.execute(select(M.ToBanDo).where(M.ToBanDo.bo_id == b.id, M.ToBanDo.so_to == so_to)).scalar_one_or_none()
    if t is not None and t.sha256 == sha:
        if goc is not None and t.goc != goc:            # đọc lại ra đúng tờ cũ (vd .dgn đổi tên): nội dung giữ, nguồn theo lần đọc mới
            t.goc = goc
        return 'khong_doi'
    if t is None:
        phien.add(M.ToBanDo(bo_id=b.id, so_to=so_to, sha256=sha, noi_dung=noi_dung, so_thua=len(tj['thua']), goc=goc))
        return 'them'
    t.sha256, t.noi_dung, t.so_thua, t.sua_luc = sha, noi_dung, len(tj['thua']), func.now()
    if goc is not None:
        t.goc = goc
    return 'sua'


def ap_phan_loai(phien, db, cac_tdp, quy_chu):
    """Thay kết quả Bước 1 + quy chủ của địa bàn. cac_tdp = [{'tdp', 'phien', 'dong': {Mã tờ-thửa: dòng nap_gd1}}] theo thứ tự TDP;
    quy_chu = {Mã tờ-thửa: giá trị mới nhất trong nhật ký (quy_chu.moi_nhat)}. → {'so_thua', 'so_tdp', 'so_quy_chu'}."""
    phien.execute(delete(M.PhanLoaiThua).where(M.PhanLoaiThua.dia_ban_id == db.id))
    phien.execute(delete(M.QuyChuThua).where(M.QuyChuThua.dia_ban_id == db.id))
    dong = [{'dia_ban_id': db.id, 'tdp': d['tdp'], 'thu_tu_tdp': i, 'phien': d['phien'], 'ma_to_thua': ma, 'gia_tri': gt}
            for i, d in enumerate(cac_tdp) for ma, gt in d['dong'].items()]
    for dau in range(0, len(dong), 2000):
        phien.execute(insert(M.PhanLoaiThua), dong[dau:dau + 2000])
    qc = [{'dia_ban_id': db.id, 'ma_to_thua': ma, 'gia_tri': gt} for ma, gt in quy_chu.items()]
    for dau in range(0, len(qc), 2000):
        phien.execute(insert(M.QuyChuThua), qc[dau:dau + 2000])
    return {'so_thua': len(dong), 'so_tdp': len(cac_tdp), 'so_quy_chu': len(qc)}


# ------------------------------------------------------------------------------------------------------------ hậu kiểm nhầm số thửa (#1115)
CANH_BAO_NHAM_TOI_DA = 100              # số dòng cảnh báo trả kèm một lượt import (tổng vẫn đếm đủ ở 'so')
LECH_DIEN_TICH_M2 = 1.0                 # như ui/core/ban_do.LECH_DIEN_TICH_*: diện tích coi là khớp khi lệch không quá 1 m² hoặc 1 %
LECH_DIEN_TICH_TY_LE = 0.01


def _so_thua_nguyen(v):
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


def _dien_tich_so(v):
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


def nham_so_thua_trong_to(bo, to, to_bo, thua_ds, phan_loai):
    """Đa giác nghi gán nhầm số thửa trong một tờ lớp chính (#1115, rà soát Việt Yên 16/12/2026: 48 mẫu chắc chắn, vd tờ 345 đa giác
    473,5 m² gán 246 trong khi phân loại chỉ có 345_249): so_thua KHÔNG có trong phan_loai ({Mã tờ-thửa: dòng Bước 1}) nhưng một số
    trong so_khac có trong phan_loai và diện tích nhãn của đa giác khớp cột Diện tích của số đó (lệch ≤ 1 m² hoặc ≤ 1 %); đa giác
    không có diện tích nhãn (nhãn diện tích nằm ngoài / level khác) thì đối chiếu bằng diện tích tính từ hình học
    (dien_tich_tinh) — trước đây các đa giác đó bị bỏ qua lặng lẽ dù so_khac khớp phân loại. so_thua đã
    khớp phân loại thì không cảnh báo dù so_khac cũng khớp. → [{'bo', 'to' (tờ hiện / 2 cấp), 'to_bo' (tờ trong bộ), 'so_thua',
    'so_khac' (số khớp), 'dien_tich'}] theo thứ tự đa giác / so_khac. Bản Rust: tuyen_ghi/nhap_hau_kiem.rs."""
    BD = loi()[0]
    out = []
    for t in thua_ds or []:
        if not isinstance(t, dict):
            continue
        so = _so_thua_nguyen(t.get('so_thua'))
        if so is None or BD.parcel_key(to, so) in phan_loai:
            continue
        dt = _dien_tich_so(t.get('dien_tich'))
        if dt is None:
            dt = _dien_tich_so(t.get('dien_tich_tinh'))   # không nhãn diện tích: hình học đa giác là số đối chiếu còn lại
        if dt is None or not isinstance(t.get('so_khac'), list):
            continue
        da_xet = set()
        for khac in t['so_khac']:
            k = _so_thua_nguyen(khac)
            if k is None or k == so or k in da_xet:
                continue
            da_xet.add(k)
            dong = phan_loai.get(BD.parcel_key(to, k))
            dt_pl = _dien_tich_so(dong.get('Diện tích')) if isinstance(dong, dict) else None
            if dt_pl is not None and (abs(dt - dt_pl) <= LECH_DIEN_TICH_M2
                                      or abs(dt - dt_pl) <= LECH_DIEN_TICH_TY_LE * max(dt, dt_pl)):
                out.append({'bo': bo, 'to': str(to), 'to_bo': str(to_bo), 'so_thua': so, 'so_khac': k, 'dien_tich': dt})
    return out


def _khoa_to(t):
    """Khóa xếp tờ: tờ số trước (theo giá trị), tờ chữ sau — hậu kiểm #1115 ở máy chủ và dry-run ở máy quản trị xếp như nhau."""
    return (0, int(t), '') if str(t).isascii() and str(t).isdigit() else (1, 0, str(t))


def canh_bao_nham_so_thua(phien, db, cac_to=None):
    """Hậu kiểm sau import bản đồ / phân loại (#1115): đối chiếu tờ lớp chính (nguồn đầu của tờ 2 cấp khi địa bàn xem hai cấp, không thì
    bộ chính — đúng lớp ghép Bước 1 ở mot_to) với phan_loai_thua đang có. cac_to = [(mã bộ, tờ trong bộ)] vừa import thì chỉ xét các
    tờ đó thuộc lớp chính; None = mọi tờ lớp chính (lượt thay phân loại). Chỉ cảnh báo, không chặn import: số đúng nằm ở so_khac thì
    đọc lại .dgn rồi đẩy lại, không sửa tay CSDL. Tờ hỏng không giải nén được thì bỏ qua (lỗi tờ đã báo ở trang Bản đồ).
    → {'so': tổng số đa giác nghi nhầm, 'ds': tối đa CANH_BAO_NHAM_TOI_DA dòng của nham_so_thua_trong_to, xếp theo tờ / bộ / số}."""
    phan_loai = {}
    for ma, gt in phien.execute(select(M.PhanLoaiThua.ma_to_thua, M.PhanLoaiThua.gia_tri)
                                .where(M.PhanLoaiThua.dia_ban_id == db.id)
                                .order_by(M.PhanLoaiThua.thu_tu_tdp, M.PhanLoaiThua.id)):
        phan_loai.setdefault(ma, gt)
    if not phan_loai:
        return {'so': 0, 'ds': []}
    BD = loi()[0]
    bo, theo_bo, tep = cac_bo(phien, db.id)
    hc = BD.two_level_sheets(bo, theo_bo, quy_doi(db))
    if hc:
        lop_chinh = [(ng[0]['bo'], ng[0]['to_cu'], to_hien) for to_hien, ng in hc.items()]
    elif bo['chinh']:
        lop_chinh = [(bo['chinh'], t, t) for t in theo_bo[bo['chinh']]]
    else:
        lop_chinh = []
    if cac_to is not None:
        can = {(str(b), str(t)) for b, t in cac_to}
        lop_chinh = [x for x in lop_chinh if (x[0], str(x[1])) in can]
    ds = []
    for ma_bo, to_bo, to_hien in sorted(lop_chinh, key=lambda x: (_khoa_to(x[2]), x[0])):
        try:
            tj = doc_to(phien, *tep[(ma_bo, str(to_bo))])
        except (KeyError, ValueError, OSError):
            continue
        ds += nham_so_thua_trong_to(ma_bo, to_hien, to_bo, tj.get('thua'), phan_loai)
    ds.sort(key=lambda d: (_khoa_to(d['to']), d['bo'], d['so_thua'], d['so_khac']))
    return {'so': len(ds), 'ds': ds[:CANH_BAO_NHAM_TOI_DA]}


def kiem_nham_so_thua_may(goc, ma):
    """Dry-run hậu kiểm nhầm số thửa (#1115) ngay trên máy quản trị — CHỈ ĐỌC file của máy này (doc_may: tờ JSON đã đọc từ .dgn +
    kết quả Bước 1 mới nhất từng TDP + quy đổi tờ trong dia_ban.json), không gọi máy chủ, không ghi file, không sửa CSDL: chạy trước
    khi đẩy để biết tờ nào phải đọc lại .dgn, chạy lại sau khi đọc lại để chắc mẫu đã hết rồi mới day_len thật. Lớp chính + tiêu chí
    đúng như canh_bao_nham_so_thua ở máy chủ (nguồn đầu tờ 2 cấp / bộ chính; phân loại trùng mã thì TDP đứng trước thắng như thứ tự
    ap_phan_loai ghi). Khác máy chủ: trả ĐỦ danh sách (không cắt CANH_BAO_NHAM_TOI_DA) gom theo tờ kèm nguồn .dgn của tờ để làm
    checklist đọc lại, và tờ lớp chính đang mang 'loi' (vd Bích Động tờ 100 trùng số thửa đa số) cũng vào checklist dù không mẫu nào
    khớp tiêu chí diện tích. Tờ JSON hỏng / không đọc được Bước 1 thì ghi vào 'loi' chứ không bỏ qua lặng lẽ như máy chủ.
    → {'so', 'ds' (đủ, xếp như máy chủ), 'theo_to': [{'bo', 'to', 'to_bo', 'nguon', 'loi_to', 'ds'}] chỉ tờ có mẫu hoặc có loi_to,
    'so_to_kiem', 'so_phan_loai', 'loi': [câu]}."""
    BD, config, _ = loi()
    bd = doc_may(goc, ma)
    phan_loai = {}
    for d in bd['phan_loai']:
        for ma_tt, gt in d['dong'].items():
            phan_loai.setdefault(ma_tt, gt)
    bo = {'chinh': bd['chinh'], 'bo': {b['ma']: {k: v for k, v in b.items() if k not in ('ma', 'to')} for b in bd['bo']}}
    theo_bo = {b['ma']: list(b['to']) for b in bd['bo']}
    tep = {(b['ma'], str(t)): f for b in bd['bo'] for t, f in b['to'].items()}
    dd = config.paths(goc, ma)
    hc = BD.two_level_sheets(bo, theo_bo, config.convert_sheet(ma, dd['LOCALITY_PATH']))
    if hc:
        lop_chinh = [(ng[0]['bo'], ng[0]['to_cu'], to_hien) for to_hien, ng in hc.items()]
    elif bd['chinh']:
        lop_chinh = [(bd['chinh'], t, t) for t in theo_bo.get(bd['chinh'], [])]
    else:
        lop_chinh = []
    loi_ds = [c for c in bd['loi'] if 'Bước 1' in c]   # lỗi nhật ký quy chủ của doc_may không dính hậu kiểm này
    theo_to, ds = [], []
    if not phan_loai:
        loi_ds.append('chưa đọc được kết quả Bước 1 nào trên máy này — không có phân loại để đối chiếu')
    for ma_bo, to_bo, to_hien in sorted(lop_chinh, key=lambda x: (_khoa_to(x[2]), x[0])):
        f = tep.get((ma_bo, str(to_bo)))
        try:
            tj = json.loads(f.read_text(encoding='utf-8')) if f else None
        except (OSError, ValueError) as e:
            loi_ds.append(f'tờ {to_bo} (bộ {ma_bo}) hỏng: {e}')
            continue
        if not isinstance(tj, dict):
            loi_ds.append(f'tờ {to_bo} (bộ {ma_bo}): JSON tờ không phải object')
            continue
        mau = nham_so_thua_trong_to(ma_bo, to_hien, to_bo, tj.get('thua'), phan_loai) if phan_loai else []
        mau.sort(key=lambda d: (d['so_thua'], d['so_khac']))
        loi_to = str(tj.get('loi') or '')
        if mau or loi_to:
            theo_to.append({'bo': ma_bo, 'to': str(to_hien), 'to_bo': str(to_bo), 'nguon': str(tj.get('nguon') or ''),
                            'loi_to': loi_to, 'ds': mau})
            ds += mau
    ds.sort(key=lambda d: (_khoa_to(d['to']), d['bo'], d['so_thua'], d['so_khac']))
    return {'so': len(ds), 'ds': ds, 'theo_to': theo_to, 'so_to_kiem': len(lop_chinh),
            'so_phan_loai': len(phan_loai), 'loi': loi_ds}


# Checklist CSV đọc lại .dgn (#1115): xuất từ đúng kết quả kiem_nham_so_thua_may ở trên để máy quản trị mở Excel / lọc theo tờ
# mà đọc lại từng tờ, tick cột cuối. Chỉ bản Python có đường này: dry-run --kiem-nham-so-thua vốn chỉ đọc file của máy quản trị và
# bản Rust day-len đã nhường cờ đó cho Python (mã 75, như --keo-ra-soat) nên không có bản Rust của CSV để giữ parity — tiêu chí
# hậu kiểm hai bản vẫn khóa nhau ở nham_so_thua_trong_to / nhap_hau_kiem.rs, CSV chỉ trình bày lại kết quả, không xét lại mẫu.
COT_CHECKLIST_NHAM_SO_THUA = (
    ('dia_ban', 'Địa bàn'), ('bo', 'Bộ bản đồ'), ('to', 'Tờ hiện'), ('to_bo', 'Tờ trong bộ'),
    ('nguon_dgn', 'Nguồn .dgn'), ('loai_canh_bao', 'Loại cảnh báo'),
    ('so_thua_dang_gan', 'Thửa đang gán'), ('so_khac_khop', 'Số khớp phân loại'),
    ('ma_to_thua_dang_gan', 'Mã tờ-thửa đang gán'), ('ma_to_thua_khop', 'Mã tờ-thửa khớp phân loại'),
    ('dien_tich_m2', 'Diện tích đối chiếu (m²)'), ('so_mau_gop', 'Số mẫu gộp'),
    ('canh_bao', 'Cảnh báo'), ('loi_to', 'Lỗi tờ'), ('hanh_dong_doc_lai', 'Hành động đọc lại'),
    ('da_doc_lai', 'Đã đọc lại (điền tay)'), ('ghi_chu_kiem_tra', 'Ghi chú kiểm tra (điền tay)'),
)
_SO_AM_CSV = re.compile(r'-\d+(?:[.,]\d+)?\Z')


def _o_csv_an_toan(o):
    """Ô chữ bắt đầu (sau khoảng trắng đầu) bằng `= + - @` → tiền tố `'` để Excel đọc là chữ, không chạy công thức / DDE khi mở
    checklist (CSV formula injection, như vbdlis_xuat_du_lieu.trung_hoa_o_csv #1030 — nguồn .dgn / lỗi tờ là chữ từ file của máy,
    không tin là an toàn). Số âm hợp lệ giữ nguyên."""
    if not isinstance(o, str):
        return o
    cat = o.lstrip(' \t\r\n')
    return "'" + o if cat[:1] in ('=', '+', '-', '@') and not _SO_AM_CSV.match(cat) else o


def dong_checklist_nham_so_thua(kq, ma=''):
    """Kết quả kiem_nham_so_thua_may → dòng checklist CSV (dict theo khóa COT_CHECKLIST_NHAM_SO_THUA, mọi ô là chuỗi trừ
    so_mau_gop): mỗi mẫu nghi nhầm một dòng; tờ lớp chính mang 'loi' mà không mẫu nào khớp vẫn một dòng riêng (đọc lại toàn bộ
    tờ, kiểu Bích Động tờ 100 — tờ vừa có mẫu vừa có lỗi thì lỗi nằm ở cột Lỗi tờ của từng dòng mẫu, hành động là đọc lại toàn
    bộ); chỗ không đối chiếu được (kq['loi']) mỗi câu một dòng đứng đầu như thứ tự in của dry-run. Dòng trùng hệt nhau (mọi cột
    trừ so_mau_gop — vd hai đa giác cùng gán sai một số, cùng số khớp, cùng diện tích) gộp thành một dòng, so_mau_gop đếm đủ để
    tổng cột này vẫn khớp số mẫu dry-run báo; khác diện tích / nguồn / lỗi thì vẫn là dòng riêng. Thứ tự ổn định bất kể thứ tự
    đầu vào: không đối chiếu được (theo câu) → tờ (số trước, chữ sau như _khoa_to) / bộ / tờ trong bộ / thửa đang gán / số khớp /
    diện tích. Sạch (không mẫu, không tờ lỗi, không lỗi đối chiếu) → []."""
    gop = {}

    def them(dong):
        khoa = tuple(dong[k] for k, _ in COT_CHECKLIST_NHAM_SO_THUA if k != 'so_mau_gop')
        if khoa in gop:
            gop[khoa]['so_mau_gop'] += 1
        else:
            gop[khoa] = {**dong, 'so_mau_gop': 1}

    def dong_moi(**o):
        return {k: str(o.get(k, '')) for k, _ in COT_CHECKLIST_NHAM_SO_THUA if k != 'so_mau_gop'}

    for cau in (kq or {}).get('loi') or []:
        them(dong_moi(dia_ban=ma, loai_canh_bao='Không đối chiếu được', canh_bao=cau,
                      hanh_dong_doc_lai='Kiểm tra file tờ / kết quả Bước 1 trên máy quản trị rồi chạy lại dry-run; '
                                        'không sửa tay CSDL'))
    for t in (kq or {}).get('theo_to') or []:
        if not isinstance(t, dict):
            continue
        bo, to, to_bo = str(t.get('bo') or ''), str(t.get('to') or ''), str(t.get('to_bo') or '')
        nguon, loi_to = str(t.get('nguon') or ''), str(t.get('loi_to') or '')
        mau_ds = [d for d in t.get('ds') or [] if isinstance(d, dict)]
        if not mau_ds:
            if loi_to:
                them(dong_moi(dia_ban=ma, bo=bo, to=to, to_bo=to_bo, nguon_dgn=nguon, loai_canh_bao='Tờ mang lỗi',
                              canh_bao=f'Tờ {to} (bộ {bo} tờ {to_bo}) đang mang lỗi, không mẫu nào khớp tiêu chí diện tích',
                              loi_to=loi_to,
                              hanh_dong_doc_lai='Đọc lại toàn bộ .dgn tờ này rồi chạy lại dry-run; không sửa tay JSON tờ / CSDL'))
            continue
        for d in mau_ds:
            so, khac = d.get('so_thua'), d.get('so_khac')
            dt = d.get('dien_tich')
            dt_chu = str(float(dt)) if isinstance(dt, (int, float)) and not isinstance(dt, bool) else str(dt or '')
            them(dong_moi(
                dia_ban=ma, bo=bo, to=to, to_bo=to_bo, nguon_dgn=nguon, loai_canh_bao='Mẫu nghi nhầm số thửa',
                so_thua_dang_gan='' if so is None else so, so_khac_khop='' if khac is None else khac,
                ma_to_thua_dang_gan=f'{to}_{so}' if so is not None and to else '',
                ma_to_thua_khop=f'{to}_{khac}' if khac is not None and to else '',
                dien_tich_m2=dt_chu,
                canh_bao=f'Đang gán thửa {so}, số khớp phân loại + diện tích {khac} ({dt_chu} m²)',
                loi_to=loi_to,
                hanh_dong_doc_lai=('Đọc lại toàn bộ .dgn tờ này (tờ đang mang lỗi) rồi chạy lại dry-run; '
                                   'không sửa tay JSON tờ / CSDL' if loi_to else
                                   'Đọc lại .dgn tờ này rồi chạy lại dry-run; không sửa tay JSON tờ / CSDL')))

    def khoa_xep(d):
        def so_o(k):
            v = d[k]
            return int(v) if v.lstrip('-').isdigit() else -1
        try:
            dt = float(d['dien_tich_m2'])
        except ValueError:
            dt = -1.0
        return (0 if d['loai_canh_bao'] == 'Không đối chiếu được' else 1, _khoa_to(d['to']), d['bo'],
                _khoa_to(d['to_bo']), so_o('so_thua_dang_gan'), so_o('so_khac_khop'), dt, d['nguon_dgn'],
                d['loi_to'], d['canh_bao'])

    return sorted(gop.values(), key=khoa_xep)


def checklist_nham_so_thua_csv(kq, ma=''):
    """Checklist đọc lại .dgn dạng CSV hoàn chỉnh (text): BOM utf-8-sig để Excel Windows mở đúng tiếng Việt, CRLF, csv.writer
    quote ô chứa dấu phẩy / ngoặc kép / xuống dòng (nguồn .dgn, lỗi tờ), ô nguy hiểm công thức qua _o_csv_an_toan. Sạch thì chỉ
    còn dòng tiêu đề. Người ghi file mở với newline='' để CRLF không nhân đôi trên Windows."""
    buf = io.StringIO(newline='')
    viet = csv.writer(buf, lineterminator='\r\n')
    viet.writerow([_o_csv_an_toan(nhan) for _, nhan in COT_CHECKLIST_NHAM_SO_THUA])
    for d in dong_checklist_nham_so_thua(kq, ma):
        viet.writerow([_o_csv_an_toan(d[k]) for k, _ in COT_CHECKLIST_NHAM_SO_THUA])
    return '\ufeff' + buf.getvalue()


def doc_checklist_nham_so_thua_csv(van_ban):
    """Checklist CSV đã xuất ở lượt dry-run trước → dòng dict theo khóa COT_CHECKLIST_NHAM_SO_THUA (so_mau_gop là int, ô còn lại
    chuỗi; ô đã trung hòa công thức lúc ghi giữ nguyên dạng có tiền tố `'` để so sánh hai phía cùng chuẩn). Tiêu đề khác đúng
    bộ cột checklist thì ValueError — không lặng lẽ so sánh nhầm file. Hai cột điền tay đọc về nhưng so sánh bỏ qua."""
    doc = csv.DictReader(io.StringIO((van_ban or '').lstrip('\ufeff')))
    if doc.fieldnames != [nhan for _, nhan in COT_CHECKLIST_NHAM_SO_THUA]:
        raise ValueError('file không phải checklist nhầm số thửa (tiêu đề cột khác bộ cột --xuat-csv)')
    dong = []
    for r in doc:
        d = {k: (r.get(nhan) or '') for k, nhan in COT_CHECKLIST_NHAM_SO_THUA}
        try:
            d['so_mau_gop'] = max(1, int(d['so_mau_gop']))
        except ValueError:
            d['so_mau_gop'] = 1
        dong.append(d)
    return dong


def so_sanh_checklist_nham_so_thua(cu, moi):
    """Hai lượt checklist (dòng của dong_checklist_nham_so_thua / doc_checklist_nham_so_thua_csv) → đối chiếu trước–sau đọc lại
    .dgn (#1115 bước 3 checklist): khóa một dòng là mọi cột trừ so_mau_gop + hai cột điền tay, ô qua _o_csv_an_toan để phía CSV
    cũ (đã trung hòa công thức) khớp phía kết quả mới; chênh số mẫu gộp tính theo trọng số. → {'het', 'con', 'moi'}: mỗi mục
    [(dòng, số mẫu)] — het: chỉ còn ở lượt cũ (đã sửa), con: còn ở cả hai (trọng số nhỏ hơn hai phía), moi: chỉ ở lượt mới
    (phát sinh ngoài checklist gốc, phải xử như mẫu gốc). Thứ tự theo khóa dòng để in ổn định."""
    khoa_cot = [k for k, _ in COT_CHECKLIST_NHAM_SO_THUA
                if k not in ('so_mau_gop', 'da_doc_lai', 'ghi_chu_kiem_tra')]

    def gom(dong_ds):
        ra = {}
        for d in dong_ds or []:
            khoa = tuple(str(_o_csv_an_toan(str(d.get(k, '')))) for k in khoa_cot)
            if khoa in ra:
                ra[khoa][1] += int(d.get('so_mau_gop') or 1)
            else:
                ra[khoa] = [d, int(d.get('so_mau_gop') or 1)]
        return ra

    cu_g, moi_g = gom(cu), gom(moi)
    het, con, moi_ds = [], [], []
    for khoa in sorted(set(cu_g) | set(moi_g)):
        n_cu = cu_g[khoa][1] if khoa in cu_g else 0
        n_moi = moi_g[khoa][1] if khoa in moi_g else 0
        if min(n_cu, n_moi):
            con.append((moi_g[khoa][0], min(n_cu, n_moi)))
        if n_cu > n_moi:
            het.append((cu_g[khoa][0], n_cu - n_moi))
        if n_moi > n_cu:
            moi_ds.append((moi_g[khoa][0], n_moi - n_cu))
    return {'het': het, 'con': con, 'moi': moi_ds}


def giu_buoc_1_may_tho(phien, db, cac_tdp):
    """Lượt đẩy của máy quản trị (cac_tdp như ap_phan_loai, mỗi TDP kèm 'luc' — doc_may) không được thay phần Bước 1 vừa chạy Ở MÁY THỢ
    trên máy chủ bằng bản cũ hơn của máy quản trị (17/11/2026): bảng giữ phiên Bước 1 MỚI NHẤT của từng TDP, chạy ở đâu cũng vậy — như
    paths.list_tdp của máy. TDP đang có trên máy chủ là của máy thợ = dòng nhật ký 'tho_buoc_1' gần nhất của TDP đó trùng phiên của các
    dòng đang có (may_tho.ghi_phan_loai_sau_buoc_1); giữ khi máy quản trị không gửi TDP đó, hoặc gửi bản chạy trước / không rõ lúc chạy.
    → (cac_tdp để ghi: TDP giữ lại đứng trước, rồi các TDP máy quản trị gửi; [{'tdp', 'phien', 'luc'}] các TDP giữ bản máy chủ)."""
    cfg = loi()[1]
    # cùng khóa với may_tho.ghi_phan_loai_sau_buoc_1: lượt đẩy và một việc Bước 1 báo xong cùng lúc thì lần lượt, không mất phần của nhau
    phien.execute(text('SELECT pg_advisory_xact_lock(hashtext(:k))'), {'k': f'phan_loai:{db.id}'})
    hien = {cfg.normalize_tdp(t): (t, p) for t, p in phien.execute(select(M.PhanLoaiThua.tdp, M.PhanLoaiThua.phien)
                                                                .where(M.PhanLoaiThua.dia_ban_id == db.id).distinct())}
    tho = {}
    if hien:
        for nk in phien.execute(select(M.NhatKy).where(M.NhatKy.dia_ban_id == db.id, M.NhatKy.doi_tuong == 'ban_do',
                                                       M.NhatKy.hanh_dong == 'tho_buoc_1').order_by(M.NhatKy.id.desc())).scalars():
            pl = (nk.sau or {}).get('phan_loai') or {}
            tho.setdefault(cfg.normalize_tdp(pl.get('tdp') or ''), (pl.get('phien'), nk.luc))
    gui = {cfg.normalize_tdp(d['tdp']): d for d in cac_tdp}
    giu = []
    for k, (t, p) in hien.items():
        if k not in tho or tho[k][0] != p:
            continue
        luc = tho[k][1].astimezone(GIO_VN).replace(tzinfo=None).isoformat(timespec='seconds')
        if k in gui and (gui[k].get('luc') or '') > luc:
            continue                                   # máy quản trị chạy Bước 1 của TDP này sau lượt ở máy thợ → bản của máy quản trị
        giu.append({'tdp': t, 'phien': p, 'luc': luc})
    if not giu:
        return list(cac_tdp), []
    khoa_giu = {cfg.normalize_tdp(g['tdp']) for g in giu}
    dong = {g['tdp']: {} for g in giu}
    for t, ma, gt in phien.execute(select(M.PhanLoaiThua.tdp, M.PhanLoaiThua.ma_to_thua, M.PhanLoaiThua.gia_tri)
                                   .where(M.PhanLoaiThua.dia_ban_id == db.id, M.PhanLoaiThua.tdp.in_(list(dong))).order_by(M.PhanLoaiThua.id)):
        dong[t][ma] = gt
    return ([{'tdp': g['tdp'], 'phien': g['phien'], 'dong': dong[g['tdp']]} for g in giu]
            + [d for d in cac_tdp if cfg.normalize_tdp(d['tdp']) not in khoa_giu]), giu


def bao_doi(phien, ai, db, hanh_dong, tom_tat):
    """Nhật ký + sự kiện 'ban_do' (trang đang mở biết bản đồ / Bước 1 trên máy chủ vừa đổi)."""
    nhat_ky.ghi(phien, ai, hanh_dong, 'ban_do', db.id, sau=tom_tat, dia_ban_id=db.id)
    dong_bo.phat(phien, 'sua', 'ban_do', db.id, db.id, {'hanh_dong': hanh_dong, **tom_tat})
