"""Bản đồ trong CSDL (GĐ4) — phần không dính FastAPI: bộ, tờ (JSON gọn nén gzip), kết quả Bước 1 + quy chủ để ghép, các lượt đọc của
trang Bản đồ (tổng quan, một tờ, nhiều tờ, Cần quy chủ, tìm theo tên) và phần ghi CSDL khi máy quản trị đẩy bản đồ lên.

Quy tắc không viết lại: trạng thái / màu, ghép Bước 1 + quy chủ, ghép hai bộ, GeoJSON (đủ / gọn), cách xem tờ 2 cấp, Cần quy chủ, tìm theo
tên chủ, nhãn tờ đều gọi ui/core/ban_do.py như máy chủ giao diện trên máy (ui/api/routers/ban_do.py). Dữ liệu ghép là của chế độ máy:
Bước 1 phủ nhật ký quy chủ (BD.phu_nhat_ky), thửa đã sửa trên bản đồ lấy từ nhật ký (BD.cap_nhat_tu_nhat_ky). Phạm vi luôn là cả xã
(máy chủ không có "Thôn / TDP đang làm" của từng người).

Đọc DGN vẫn ở máy quản trị (cần MicroStation): lệnh day_len đọc tờ JSON đã đọc, bỏ khóa trang không dùng (to_gon), nén, chỉ tải tờ có
sha256 khác. Nhớ đệm trong tiến trình (một tiến trình uvicorn): JSON tờ theo (id, sha256); dữ liệu ghép theo mốc của hai bảng; bản gọn đã
đóng gói của lớp tất cả tờ theo mốc dữ liệu ghép — F5 không giải nén / ghép / đóng gói lại."""

import gzip
import hashlib
import json
import threading
from collections import OrderedDict

from sqlalchemy import delete, func, insert, select

from trung_tam import dong_bo, nhat_ky
from trung_tam import mo_hinh as M
from trung_tam import ra_soat as RS
from trung_tam.loi import DU_LIEU_SAI, LoiApi

CACH_HAI_CAP = 'hai_cap'
TEN_HAI_CAP = 'bản đồ các xã cũ'
NHIEU_TO_TOI_DA = 40                    # như máy chủ giao diện (trang xin từng lô 20)
TIM_CHU_TOI_DA = 200
NHO_TO = 60                             # số tờ đã giải nén giữ trong nhớ (mỗi tờ vài trăm KB → vài MB đối tượng Python)
NHO_GON_TOI_DA = 2000                   # số bản gọn đã đóng gói một lứa (Cẩm Lý 198 tờ ~33 MB)
COT_THUA = ('so_thua', 'so_khac', 'ma_loai_dat', 'dien_tich', 'dien_tich_tinh', 'chu', 'dia_chi', 'ghi_chu', 'vn2000', 'canh_bao', 'wgs84',
            'tam')
CHUA_CO_BO = 'Chưa có bộ bản đồ nào trên máy chủ trung tâm — quản trị viên đẩy bản đồ lên bằng lệnh day_len.'

_KHOA = threading.Lock()
_NHO_TO = OrderedDict()                 # (id tờ, sha256) → JSON tờ
_NHO_DL = {}                            # id địa bàn → (mốc, dữ liệu ghép)
_NHO_GON = {}                           # id địa bàn → {'moc', 'to': {khóa: bytes}}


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
    """JSON tờ đọc từ .dgn → dạng gọn trên máy chủ: chỉ số tờ, lỗi đọc và các khóa thửa trang Bản đồ dùng (BD.ghep / geojson /
    ghep_hai_bo); bỏ thống kê, nguồn, tờ ứng viên… (máy quản trị vẫn giữ file đủ)."""
    return {'to': tj.get('to'), 'loi': tj.get('loi') or '',
            'thua': [{k: t[k] for k in COT_THUA if k in t} for t in tj.get('thua') or []]}


def dong_goi_to(tj):
    """→ (sha256 của JSON gọn, JSON gọn nén gzip). gzip mtime=0: cùng tờ cùng bytes."""
    b = _json(to_gon(tj))
    return hashlib.sha256(b).hexdigest(), gzip.compress(b, 6, mtime=0)


def mo_goi_to(noi_dung):
    """bytes gzip → (sha256, JSON tờ); không phải gzip JSON tờ → ValueError."""
    try:
        b = gzip.decompress(noi_dung)
        tj = json.loads(b)
    except (OSError, EOFError, ValueError) as e:
        raise ValueError('không phải JSON tờ nén gzip') from e
    if not isinstance(tj, dict) or not isinstance(tj.get('thua'), list):
        raise ValueError('JSON tờ thiếu danh sách thửa')
    return hashlib.sha256(b).hexdigest(), tj


# ------------------------------------------------------------------------------------------------------------ đọc CSDL
def cac_bo(phien, db_id):
    """(bo, theo_bo, tep): bo = {'chinh', 'bo': {mã: {'ten', 'mau'[, 'xa_cu']}}} theo thứ tự như bo_ban_do.json; theo_bo = {mã: [tờ]}
    xếp như paths.sap_xep_to; tep = {(mã bộ, tờ): (id, sha256)}."""
    _, _, paths = loi()
    bo, ma_theo_id = {'chinh': None, 'bo': {}}, {}
    for b in phien.execute(select(M.BoBanDo).where(M.BoBanDo.dia_ban_id == db_id).order_by(M.BoBanDo.thu_tu, M.BoBanDo.id)).scalars():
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
    return bo, {m: [str(t) for t in paths.sap_xep_to(ds)] for m, ds in theo_bo.items()}, tep


def quy_doi(db):
    """Bảng quy đổi tờ của địa bàn như config.quy_doi_to: dia_ban.json "quy_doi_to" (cột cau_hinh) → QUY_DOI_TO[mã] → None."""
    _, config, _ = loi()
    v = (db.cau_hinh or {}).get('quy_doi_to')
    return v if isinstance(v, dict) else config.QUY_DOI_TO.get(db.ma)


def to_thon(phien, db_id):
    """[{'ten', 'to'}] — tờ 2 cấp của từng thôn có khai tờ (như config.doc_to_thon), theo thứ tự thôn."""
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
        while len(_NHO_TO) > NHO_TO:
            _NHO_TO.popitem(last=False)
    return tj


def _moc(phien, db_id):
    """Phiên bản dữ liệu ghép của địa bàn: (số dòng, id lớn nhất) của hai bảng — đẩy lại là thay cả bảng (id mới)."""
    return tuple(tuple(phien.execute(select(func.count(), func.max(B.id)).where(B.dia_ban_id == db_id)).one())
                 for B in (M.PhanLoaiThua, M.QuyChuThua))


def du_lieu(phien, db_id):
    """{'gd1' (Bước 1 gộp theo TDP, đã phủ nhật ký quy chủ), 'cap_nhat', 'moi_nk', 'dot' ({TDP: phiên}), 'tdp' (''), 'loi_gd1' (''),
    'moc'} — như du_lieu của máy chủ giao diện ở chế độ máy. Nhớ theo mốc; bản nhớ chỉ đọc."""
    moc = _moc(phien, db_id)
    with _KHOA:
        c = _NHO_DL.get(db_id)
    if c and c[0] == moc:
        return c[1]
    BD, _, _ = loi()
    theo_tdp = {}
    for tdp, thu_tu, phien_b1, ma, gt in phien.execute(
            select(M.PhanLoaiThua.tdp, M.PhanLoaiThua.thu_tu_tdp, M.PhanLoaiThua.phien, M.PhanLoaiThua.ma_to_thua, M.PhanLoaiThua.gia_tri)
            .where(M.PhanLoaiThua.dia_ban_id == db_id).order_by(M.PhanLoaiThua.thu_tu_tdp, M.PhanLoaiThua.id)):
        theo_tdp.setdefault((thu_tu, tdp), [phien_b1, {}])[1][ma] = gt
    xep = sorted(theo_tdp.items(), key=lambda x: x[0][0])
    moi = dict(phien.execute(select(M.QuyChuThua.ma_to_thua, M.QuyChuThua.gia_tri).where(M.QuyChuThua.dia_ban_id == db_id)).all())
    gd1 = BD.gop_gd1_theo_tdp([(tdp, ds) for (_, tdp), (_, ds) in xep], '')
    dl = {'gd1': BD.phu_nhat_ky(gd1, moi), 'cap_nhat': BD.cap_nhat_tu_nhat_ky(moi), 'moi_nk': moi,
          'dot': {tdp: p for (_, tdp), (p, _) in xep}, 'tdp': '', 'loi_gd1': '', 'moc': moc}
    with _KHOA:
        _NHO_DL[db_id] = (moc, dl)
    return dl


def ds_to(theo_bo):
    _, _, paths = loi()
    return [str(t) for t in paths.sap_xep_to({t for ds in theo_bo.values() for t in ds})]


def hai_cap(db, bo, theo_bo, cach):
    """cach → {tờ 2 cấp: [nguồn]} hoặc {} (theo bộ); cach lạ / địa bàn không có cách xem 2 cấp → 422 (như máy chủ giao diện)."""
    if not cach:
        return {}
    BD, _, _ = loi()
    hc = BD.to_hai_cap(bo, theo_bo, quy_doi(db)) if cach == CACH_HAI_CAP else {}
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
    BD, _, paths = loi()
    bo, theo_bo, _ = cac_bo(phien, db.id)
    out = {'dia_ban': db.ma, 'che_do': 'trung_tam', 'doc_duoc': False, 'ly_do_khong_doc': '', 'phang': None, 'loi_kho': '', 'dang_doc': None,
           'so_viec_xong': 0}
    qd = quy_doi(db)
    hc, doi_thua = BD.to_hai_cap(bo, theo_bo, qd), BD.to_doi_thua(qd)
    xa = BD.xa_cu_cua_bo(bo, qd)
    out.update({
        'bo': {'chinh': bo['chinh'], 'ds': [{'ma': m, 'ten': b['ten'], 'mau': b['mau'], 'so_to': len(theo_bo[m]), 'xa_cu': (xa[m] or {}).get('ten', '')}
                                           for m, b in bo['bo'].items()]},
        'to': [{'to': t, 'nhan': BD.nhan_to(t, bo, theo_bo, '', {}), 'co_o_bo': [m for m in bo['bo'] if t in theo_bo[m]]} for t in ds_to(theo_bo)],
        'xa_cu': [m['ten'] for m in (qd or {}).get('xa_cu', ())],
        'hai_cap': {'to': [{'to': t, 'nhan': BD.nhan_to_hai_cap(t, hc[t], '', {}), 'doi_thua': t in doi_thua,
                            'nguon': [{'bo': n['bo'], 'ten': BD.ten_bo(bo, n['bo']), 'to_cu': n['to_cu'], 'xa_cu': n['xa_cu']} for n in hc[t]]}
                           for t in paths.sap_xep_to(hc)]} if hc else None,
        'tdp': '', 'co_buoc_1': bool(du_lieu(phien, db.id)['dot']), 'to_thon': to_thon(phien, db.id), 'thu_muc_dgn_chinh': '',
        'su_kien_id': dong_bo.id_su_kien_moi_nhat(phien),     # con trỏ: trang nghe sự kiện 'ban_do' (quản trị viên vừa đẩy bản đồ mới)
    })
    return out


def mot_to(phien, db, so_to, bo_phu='', cach=''):
    """Như GET /api/ban-do/to: lớp bộ chính (ghép Bước 1 + quy chủ), lớp bộ phụ (chỉ bản vẽ, ghép hai bộ), khung, tâm → bytes JSON."""
    BD, _, paths = loi()
    bo, theo_bo, tep = cac_bo(phien, db.id)
    _can_bo(bo)
    hc = hai_cap(db, bo, theo_bo, cach)
    canh_bao, nguon = [], None
    if hc:
        so_to = trong(so_to, [str(t) for t in paths.sap_xep_to(hc)], 'so_to')
        ng = hc[so_to]
        chinh, to_chinh = ng[0]['bo'], ng[0]['to_cu']
        to_phu_theo_bo = {n['bo']: n['to_cu'] for n in ng[1:]}
        phu = trong(bo_phu, list(to_phu_theo_bo), 'bo_phu') if bo_phu else None
        to_phu = to_phu_theo_bo.get(phu)
        nguon = {'xa_cu': ng[0]['xa_cu'], 'to_cu': to_chinh}
        if so_to in BD.to_doi_thua(quy_doi(db)):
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
    dl = du_lieu(phien, db.id)
    loi_to = []

    def nap(ma_bo, to_file):
        tj = doc_to(phien, *tep[(ma_bo, to_file)])
        if tj.get('loi'):
            loi_to.append(f'Tờ {to_file} ({BD.ten_bo(bo, ma_bo)}): {tj["loi"]}')
        return BD.to_2_cap(tj, so_to) if hc else tj

    tj = nap(chinh, to_chinh) if to_chinh is not None else {'to': BD.so_to_json(so_to), 'thua': [], 'loi': ''}
    thua = BD.ghep(tj, dl['gd1'], dl['cap_nhat'], dl['tdp'])
    thua_phu = []
    if to_phu is not None:
        thua_phu = BD.ghep(nap(phu, to_phu), {}, {})
        BD.ghep_hai_bo(thua, thua_phu)
    khung = BD.khung_bao_wgs84(thua) or BD.khung_bao_wgs84(thua_phu)
    tam = [(khung[0][0] + khung[1][0]) / 2, (khung[0][1] + khung[1][1]) / 2] if khung else [21.27, 106.1]
    b_chinh = {'ma': chinh, 'ten': BD.ten_bo(bo, chinh), 'mau': bo['bo'][chinh]['mau']}
    b_phu = {'ma': phu, 'ten': BD.ten_bo(bo, phu), 'mau': bo['bo'][phu]['mau']} if thua_phu else None
    return _json({'dia_ban': db.ma, 'to': so_to, 'bo': {'chinh': b_chinh, 'phu': b_phu}, 'khung': khung, 'tam': tam,
                  'co_o_chinh': to_chinh is not None, 'chinh': BD.geojson(thua, chinh), 'phu': BD.geojson(thua_phu, phu or ''),
                  'mau_trang_thai': BD.TRANG_THAI, 'loi': loi_to, 'tdp': dl['tdp'], 'cach': CACH_HAI_CAP if hc else '',
                  'nguon': nguon, 'canh_bao': canh_bao})


def _lua_gon(db_id, dl):
    with _KHOA:
        g = _NHO_GON.get(db_id)
        if g is None or g['moc'] != dl['moc'] or len(g['to']) > NHO_GON_TOI_DA:
            g = _NHO_GON[db_id] = {'moc': dl['moc'], 'to': {}}
        return g


def nhieu_to(phien, db, so_to, cach=''):
    """Như GET /api/ban-do/nhieu-to: lớp chính gọn (BD.geojson_gon) của tối đa NHIEU_TO_TOI_DA tờ → bytes JSON. Bản đóng gói từng tờ
    nhớ theo (tờ, sha256, số tờ hiện, tên / màu bộ) trong lứa của mốc dữ liệu ghép."""
    BD, _, paths = loi()
    bo, theo_bo, tep = cac_bo(phien, db.id)
    _can_bo(bo)
    hc = hai_cap(db, bo, theo_bo, cach)
    hop_le = [str(t) for t in paths.sap_xep_to(hc)] if hc else theo_bo[bo['chinh']]
    ds = [x.strip() for x in str(so_to).split(',') if x.strip()]
    if not ds or len(ds) > NHIEU_TO_TOI_DA:
        raise sai('so_to', f'Mỗi lần xin từ 1 đến {NHIEU_TO_TOI_DA} tờ — tải lại trang.')
    ds = [trong(t, hop_le, 'so_to') for t in ds]
    dl = du_lieu(phien, db.id)
    g = _lua_gon(db.id, dl)
    out = []
    for t in ds:
        ma_bo, to_file = (hc[t][0]['bo'], hc[t][0]['to_cu']) if hc else (bo['chinh'], t)
        b_chinh = {'ma': ma_bo, 'ten': BD.ten_bo(bo, ma_bo), 'mau': bo['bo'][ma_bo]['mau']}
        id_sha = tep[(ma_bo, to_file)]
        khoa = (id_sha, t, bool(hc), b_chinh['ten'], b_chinh['mau'])
        with _KHOA:
            b = g['to'].get(khoa)
        if b is None:
            tj = doc_to(phien, *id_sha)
            loi_to = [f'Tờ {to_file} ({BD.ten_bo(bo, ma_bo)}): {tj["loi"]}'] if tj.get('loi') else []
            thua = BD.ghep(BD.to_2_cap(tj, t) if hc else tj, dl['gd1'], dl['cap_nhat'], dl['tdp'])
            b = _json({'dia_ban': db.ma, 'to': t, 'cach': CACH_HAI_CAP if hc else '', 'bo': {'chinh': b_chinh, 'phu': None},
                       'chinh': BD.geojson_gon(thua), 'loi': loi_to})
            if not loi_to:
                with _KHOA:
                    g['to'][khoa] = b
        out.append(b)
    return b'{"to":[' + b','.join(out) + b'],"loi_gd1":' + _json(dl['loi_gd1']) + b'}'


def can_quy_chu(phien, db, cach=''):
    """Như GET /api/ban-do/can-quy-chu (chế độ máy: 'Đã quy chủ' = Tên chủ đã phủ nhật ký; thửa Đất khác sửa trên bản đồ vẫn trong
    danh sách)."""
    BD, _, paths = loi()
    dl = du_lieu(phien, db.id)
    bo, theo_bo, _ = cac_bo(phien, db.id)
    hc = hai_cap(db, bo, theo_bo, cach)
    to_hc = [str(t) for t in paths.sap_xep_to(hc)]
    tu_ban_do = {m for m, d in dl['moi_nk'].items() if 'Tên chủ' in d}
    ds = BD.danh_sach_quy_chu(dl['gd1'], dl['cap_nhat'], dl['tdp'], tu_ban_do=tu_ban_do)
    return {'co_buoc_1': bool(dl['dot']), 'loi': dl['loi_gd1'], 'con': sum(1 for r in ds if not r['Đã quy chủ']), 'tong': len(ds),
            'to_co_ban_do': to_hc if hc else ds_to(theo_bo),
            'to_bo_chinh': to_hc if hc else theo_bo.get(bo['chinh'], []) if bo['chinh'] else [],
            'ten_bo_chinh': TEN_HAI_CAP if hc else BD.ten_bo(bo, bo['chinh']),
            'ds': [{'ma': r['Mã tờ-thửa'], 'to': str(r['Tờ']), 'thua': r['Thửa'], 'loai_dat': r['Loại đất'], 'dien_tich': r['Diện tích'],
                    'sheet': r['Sheet'], 'da_quy_chu': r['Đã quy chủ'], 'chu': r['Chủ xác minh']} for r in ds]}


def tim_chu(phien, db, q):
    """Như GET /api/ban-do/tim-chu: thửa Bước 1 cả xã có tên chủ chứa mọi từ đã gõ (không dấu cũng được)."""
    BD, _, _ = loi()
    dl = du_lieu(phien, db.id)
    ds, tong = BD.tim_theo_chu(dl['gd1'], dl['cap_nhat'], q, TIM_CHU_TOI_DA)
    return {'co_buoc_1': bool(dl['dot']), 'loi': dl['loi_gd1'], 'tong': tong, 'ds': ds}


# ------------------------------------------------------------------------------------------------------------ đọc trên máy quản trị
def doc_may(goc, ma):
    """Bản đồ của địa bàn `ma` trong thư mục dự án `goc` (chạy ở máy quản trị — lệnh day_len) → {'chinh', 'bo': [{'ma', 'ten', 'mau',
    'xa_cu'?, 'to': {tờ: đường dẫn JSON}}], 'phan_loai': [{'tdp', 'phien', 'dong'}], 'quy_chu': {mã: …}, 'loi': [câu]}. Bộ theo
    bo_ban_do.json (config.doc_bo_ban_do); Bước 1 = phiên mới nhất của từng TDP (paths.list_tdp, kể cả phiên chưa gắn TDP) đọc bằng
    BD.nap_gd1; quy chủ = giá trị mới nhất của nhật ký quy chủ (quy_chu.moi_nhat) — đúng những thứ trang Bản đồ trên máy ghép."""
    BD, config, paths = loi()
    import quy_chu as QC
    dd = config.duong_dan(goc, ma)
    cfg = config.doc_bo_ban_do(dd['BAN_DO_DIR'])
    out = {'chinh': cfg['chinh'], 'bo': [], 'phan_loai': [], 'quy_chu': {}, 'loi': []}
    for m, b in cfg['bo'].items():
        thu_muc = config.thu_muc_bo_ban_do(m, dd['INPUT_BAN_DO'], dd['BAN_DO_DIR'])['JSON']
        to = {f.stem: f for f in sorted(thu_muc.glob('*.json'))} if thu_muc.is_dir() else {}
        out['bo'].append({'ma': m, 'ten': b['ten'], 'mau': b['mau'], **({'xa_cu': b['xa_cu']} if 'xa_cu' in b else {}), 'to': to})
    for tdp, cac_phien in paths.list_tdp(ca_chua_gan=True, dot_dir=dd['DOT_DIR']).items():
        f = config.thu_muc_dot(cac_phien[0], dd['DOT_DIR'])['PHAN_LOAI'] / config.PHAN_LOAI_FILE
        try:
            out['phan_loai'].append({'tdp': tdp, 'phien': cac_phien[0], 'dong': BD.nap_gd1(f)})
        except (OSError, ValueError, KeyError) as e:
            out['loi'].append(f'Không đọc được kết quả Bước 1 phiên {cac_phien[0]}: {e}')
    try:
        out['quy_chu'] = QC.moi_nhat(QC.doc_nhat_ky(dd['BAN_DO_NHAT_KY']))
    except (OSError, ValueError) as e:
        out['loi'].append(f'Không đọc được nhật ký quy chủ: {e}')
    return out


# ------------------------------------------------------------------------------------------------------------ ghi (máy quản trị đẩy lên)
def ap_bo(phien, db, chinh, ds_bo):
    """Thay danh sách bộ của địa bàn: ds_bo = [{'ma', 'ten', 'mau', 'xa_cu'?, 'to': [số tờ máy quản trị đang có]}] theo thứ tự. Bộ không
    còn → xóa (kèm tờ); tờ không còn trong 'to' → xóa. → {'them', 'sua', 'xoa' (mã bộ), 'xoa_to' (số tờ đã xóa)}."""
    co_san = {b.ma: b for b in phien.execute(select(M.BoBanDo).where(M.BoBanDo.dia_ban_id == db.id)).scalars()}
    kq = {'them': [], 'sua': [], 'xoa': [], 'xoa_to': 0}
    moi = {b['ma'] for b in ds_bo}
    for ma, b in co_san.items():
        if ma not in moi:
            phien.delete(b)
            kq['xoa'].append(ma)
    phien.flush()
    for i, d in enumerate(ds_bo):
        gia_tri = {'ten': d['ten'], 'mau': d['mau'], 'xa_cu': d.get('xa_cu'), 'thu_tu': i, 'chinh': d['ma'] == chinh}
        b = co_san.get(d['ma'])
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
                                         .where(M.BoBanDo.dia_ban_id == db.id)):
        co[(ma, so_to)] = sha
    return {ma: [t for t, sha in ds.items() if co.get((ma, str(t))) != sha] for ma, ds in theo_bo.items()}


def ap_to(phien, db, ma_bo, so_to, sha256, noi_dung):
    """Ghi một tờ (nội dung gzip, đã kiểm sha256). → 'them' | 'sua' | 'khong_doi'. Bộ chưa có → LoiApi 404."""
    b = phien.execute(select(M.BoBanDo).where(M.BoBanDo.dia_ban_id == db.id, M.BoBanDo.ma == ma_bo)).scalar_one_or_none()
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
        return 'khong_doi'
    if t is None:
        phien.add(M.ToBanDo(bo_id=b.id, so_to=so_to, sha256=sha, noi_dung=noi_dung, so_thua=len(tj['thua'])))
        return 'them'
    t.sha256, t.noi_dung, t.so_thua, t.sua_luc = sha, noi_dung, len(tj['thua']), func.now()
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


def bao_doi(phien, ai, db, hanh_dong, tom_tat):
    """Nhật ký + sự kiện 'ban_do' (trang đang mở biết bản đồ / Bước 1 trên máy chủ vừa đổi)."""
    nhat_ky.ghi(phien, ai, hanh_dong, 'ban_do', db.id, sau=tom_tat, dia_ban_id=db.id)
    dong_bo.phat(phien, 'sua', 'ban_do', db.id, db.id, {'hanh_dong': hanh_dong, **tom_tat})
