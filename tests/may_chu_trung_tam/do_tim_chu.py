"""Đo baseline tìm-chu (tim-chu) sau #1219/#1231 trên dữ liệu tổng hợp seed 20261123 (#1340). Không phải test của bộ
(tên không bắt đầu bằng test_): chạy tay.

    BANIN_DO_LAN=10 python -X utf8 -m pytest tests/may_chu_trung_tam/do_tim_chu.py -q -s

Hai phần:
- Trong bộ nhớ (luôn chạy, không CSDL/HTTP/Rust): 3 cỡ S 300 / M 30.000 / L ~15.650 thửa, bộ truy vấn cố định, đo lạnh +
  trung vị/p95 ấm của đường chỉ mục thật (BDT._chi_muc_tim/_tim_trong_chi_muc + xứ đồng), tách giai đoạn dựng chỉ mục /
  quét / đóng gói JSON / dấu vân tay, lạnh sau sửa một tên quy chủ, kịch bản gõ phím 20 người × 5 lần. Đối chiếu kết quả
  với BD.search_by_owner / BD.search_field_names quét trực tiếp (đường gốc) — lệch là lỗi.
- HTTP đầu-cuối (chỉ khi có CSDL thử + nhị phân banin-may-chu, dùng lại fixture `hai`/`_gieo` của do_ban_do.py, cỡ M):
  Python ↔ Rust cùng bộ truy vấn, so byte + đầu x-banin-cua, lạnh sau sửa, gõ phím 20 người × 5, bộ nhớ cửa Rust.
  Thiếu CSDL thử/bản dựng Rust thì bỏ qua nhẹ nhàng (fixture tự skip), phần trong bộ nhớ vẫn cho baseline quét.

Baseline đo 23/12/2026 ghi ở docs/benchmark-tim-chu.md. Dữ liệu giả, không PII."""

import hashlib
import json
import os
import random
import statistics
import time
from types import SimpleNamespace
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import quote

import pytest

from trung_tam import ban_do as BDT

# Cùng seed + cùng nhóm họ/đệm/tên với _gieo trong do_ban_do.py (không import do_ban_do ở đây để phần trong bộ nhớ
# chạy được không cần httpx/CSDL; phần HTTP import fixture hai ở trong test).
HO = ('Nguyễn', 'Trần', 'Lê', 'Phạm', 'Hoàng', 'Vũ', 'Đặng', 'Bùi')
DEM = ('Văn', 'Thị', 'Đức', 'Minh', 'Ngọc', 'Hữu')
TEN = ('An', 'Bình', 'Cường', 'Dũng', 'Giang', 'Hà', 'Khánh', 'Lan', 'Mai', 'Nam', 'Tuấn', 'Yến')
XU_DONG = ('Đồng Cửa', 'Đồng Bãi', 'Xứ Chùa', 'Đồng Sau', 'Bãi Cháy', 'Đồng Trước', 'Xứ Đình', 'Đồng Mới')
CO = {'S': (6, 50), 'M': (60, 500), 'L': (313, 50)}          # (số tờ, thửa/tờ) → 300 / 30.000 / 15.650 thửa
TRUY_VAN = ('a', 'nguyen', 'nguyen van', 'nguyen van an', 'hoang thi yen', 'khong co ai nay', 'dong cua', 'đồng cửa', '')
GO_PHIM = ('n', 'ng', 'ngu', 'nguy', 'nguyen')


def _du_lieu(co):
    """Dữ liệu ghép tổng hợp cỡ `co`: (dl cho _chi_muc_tim, cac_to cho xứ đồng). ~2.000 dòng quy chủ (cỡ S: mọi thửa
    thứ 15 như _gieo), 5 thửa ngoài danh sách phân loại chỉ có tên quy chủ, 8 tên xứ đồng/tờ."""
    so_to, thua_moi_to = CO[co]
    r = random.Random(20261123)
    gd1, cap_nhat = {}, {}
    for to in range(1, so_to + 1):
        for s in range(1, thua_moi_to + 1):
            ma = f'{to}_{s}'
            gd1[ma] = {'Tên chủ': f'{r.choice(HO)} {r.choice(DEM)} {r.choice(TEN)}' if s % 3 else '',
                       'Thông tin chủ': '', 'Mã loại đất': 'ONT', 'Diện tích': str(100 + s), 'TDP': 'TDP Đo',
                       'Trạng thái đơn': '', 'In lại': '', 'Ghi chú đơn': ''}
            if s % 15 == 0 and len(cap_nhat) < 2000:
                cap_nhat[ma] = {'Chủ sử dụng xác minh': f'{r.choice(HO)} Quy {r.choice(TEN)}'}
    for ma in list(gd1)[::7]:                              # bù quy chủ tới ~2.000 dòng (cỡ L thửa/tờ ít)
        if len(cap_nhat) >= 2000:
            break
        cap_nhat.setdefault(ma, {'Chủ sử dụng xác minh': f'{r.choice(HO)} Quy {r.choice(TEN)}'})
    for i in range(1, 6):
        cap_nhat[f'999_{i}'] = {'Chủ sử dụng xác minh': f'Ngoài Danh Sách {i}'}
    dl = {'gd1': gd1, 'cap_nhat': cap_nhat, 'moc': ((1, 1), (0, None), (0, None, 0)), 'tdp': ''}
    cac_to = [(str(to), [{'ten': ten, 'tam': [106.1, 21.23]} for ten in XU_DONG]) for to in range(1, so_to + 1)]
    return dl, cac_to


def _p95(ds):
    return sorted(ds)[max(0, -(-95 * len(ds) // 100) - 1)] if ds else 0.0


def _ms(a):
    return (time.perf_counter() - a) * 1000


def _do_co(co, lan):
    """Đo một cỡ trong bộ nhớ → dict số đo (ms). Khẳng định kết quả chỉ mục khớp đường gốc BD.search_by_owner/tim_xu_dong."""
    BD, _, _ = BDT.error()
    dl, cac_to = _du_lieu(co)
    BDT._CACHE_FIND.clear()
    BDT._CACHE_XD.clear()
    a = time.perf_counter()
    muc = BDT._index_find(9, dl)
    dung_chi_muc = _ms(a)
    assert BDT._index_find(9, dl) is muc                  # ấm: lượt hai không dựng lại chỉ mục
    a = time.perf_counter()
    muc_xd = BDT._index_process_row(cac_to)
    dung_xd = _ms(a)
    a = time.perf_counter()
    hashlib.sha256(repr([(to, len(ds)) for to, ds in cac_to]).encode()).hexdigest()
    dau_van_tay = _ms(a)
    dong = {}
    for q in TRUY_VAN:
        def mot_luot(q=q):
            ds, tong = BDT._find_in_index(muc, q)
            xd = BDT._find_process_row_index(muc_xd, q)
            than = json.dumps({'tong': tong, 'ds': ds, 'xu_dong': xd}, ensure_ascii=False).encode()
            return ds, tong, xd, len(than)
        a = time.perf_counter()
        ds, tong, xd, so_byte = mot_luot()
        lanh = _ms(a)
        assert (ds, tong) == BD.search_by_owner(dl['gd1'], dl['cap_nhat'], q, BDT.MAX_OWNER_SEARCH), (co, q)
        assert xd == BD.search_field_names(cac_to, q), (co, q)
        am = []
        for _ in range(lan):
            a = time.perf_counter()
            mot_luot()
            am.append(_ms(a))
        dong[q] = {'lanh': lanh, 'trung_vi': statistics.median(am), 'p95': _p95(am), 'tong': tong, 'byte': so_byte}
    # lạnh sau sửa: đổi tên một thửa quy chủ → mốc đổi → dựng lại chỉ mục + lượt tìm đầu tiên
    dl2 = {**dl, 'cap_nhat': {**dl['cap_nhat'], '1_15': {'Chủ sử dụng xác minh': 'Sửa Lần Một'}},
           'moc': ((2, 2), (0, None), (0, None, 0))}
    a = time.perf_counter()
    muc2 = BDT._index_find(9, dl2)
    BDT._find_in_index(muc2, 'nguyen van')
    lanh_sau_sua = _ms(a)
    # gõ phím đồng thời: 20 người × 5 lần gõ trên chỉ mục ấm (trong tiến trình, không HTTP)
    def go(_):
        return [BDT._find_in_index(muc, q)[1] for q in GO_PHIM]
    a = time.perf_counter()
    with ThreadPoolExecutor(20) as tp:
        list(tp.map(go, range(20)))
    go_phim = _ms(a)
    return {'thua': len(dl['gd1']), 'quy_chu': len(dl['cap_nhat']), 'dung_chi_muc': dung_chi_muc, 'dung_xd': dung_xd,
            'dau_van_tay': dau_van_tay, 'lanh_sau_sua': lanh_sau_sua, 'go_phim_20x5': go_phim, 'truy_van': dong}


def test_do_tim_chu_trong_bo_nho():
    lan = int(os.environ.get('BANIN_DO_LAN') or 10)
    cos = [c.strip() for c in (os.environ.get('BANIN_DO_CO') or 'S,M,L').split(',') if c.strip() in CO]
    for co in cos:
        kq = _do_co(co, lan)
        print(f"\ncỡ {co}: {kq['thua']} thửa, {kq['quy_chu']} quy chủ; dựng chỉ mục {kq['dung_chi_muc']:.1f} ms, "
              f"dựng xứ đồng {kq['dung_xd']:.1f} ms, dấu vân tay {kq['dau_van_tay']:.2f} ms, "
              f"lạnh sau sửa {kq['lanh_sau_sua']:.1f} ms, gõ phím 20×5 {kq['go_phim_20x5']:.0f} ms")
        print(f"{'truy vấn':18} {'lạnh':>8} {'trung vị ấm':>12} {'p95 ấm':>8} {'tổng khớp':>10} {'byte':>8}")
        for q, d in kq['truy_van'].items():
            print(f"{q or '(rỗng)':18} {d['lanh']:8.2f} {d['trung_vi']:12.2f} {d['p95']:8.2f} {d['tong']:10} {d['byte']:8}")


class _KetQuaGia:
    """Kết quả giả cho _PhienGia: đủ one/scalars/all/iter/scalar/first mà đường tim_chu dùng."""

    def __init__(self, dong=(), mot=(0, None), scalar=None):
        self._dong, self._mot, self._scalar = list(dong), mot, scalar

    def one(self):
        return self._mot

    def scalars(self):
        return iter(self._dong)

    def all(self):
        return list(self._dong)

    def __iter__(self):
        return iter(self._dong)

    def scalar(self):
        return self._scalar

    def first(self):
        return None


class _PhienGia:
    """Phiên SQLAlchemy giả ghi lại mọi execute/get của một lượt tim-chu (đếm SQL/lượt gõ, giả thuyết 1 của #1340)
    mà không cần PostgreSQL: trả dữ liệu tổng hợp tối thiểu theo bảng trong câu lệnh (1 bộ, 3 tờ). Đếm là số câu
    lệnh ứng dụng phát ra, không phải thời gian SQL — thời gian thật vẫn cần lượt HTTP trên máy có CSDL thử."""

    def __init__(self, db, moc=(0, None, 0, None, 0, None, 0)):
        self.db, self.ghi, self.moc = db, [], moc

    def get(self, _model, _id):
        self.ghi.append('GET dia_ban')
        return self.db

    def execute(self, stmt):
        s = str(stmt)
        self.ghi.append(s)
        if 'quyen_dia_ban' in s:
            return _KetQuaGia(scalar='xem')
        if 'phien_dang_nhap' in s:
            return _KetQuaGia()
        if 'count(' in s:       # _moc gộp một câu: (n, m) phan_loai + (n, m) quy_chu_thua + (n, m, t) quy_chu_sua
            return _KetQuaGia(mot=self.moc)
        if 'bo_ban_do' in s:
            return _KetQuaGia(dong=[SimpleNamespace(id=1, ma='chinh', ten='Bộ chính', mau='', xa_cu=None, chinh=True)])
        if 'to_ban_do' in s:
            return _KetQuaGia(dong=[(1, str(t), 100 + t, f'sha{t}') for t in (1, 2, 3)])
        return _KetQuaGia()          # phan_loai_thua / quy_chu_thua / quy_chu_sua lúc lạnh: bảng rỗng tổng hợp


def dem_sql_tim_chu():
    """Đếm SQL của một lượt GET tim-chu phía Python bằng _PhienGia chạy qua mã thật (xác thực phiên + _db/kiem_quyen
    + BDT.tim_chu): ấm (nhớ đệm dữ liệu ghép/chỉ mục/xứ đồng đã có) cho admin và người thường, phần thêm khi lạnh
    dữ liệu ghép, và số lần doc_to khi lạnh xứ đồng (mỗi tờ chưa nhớ = 1 SQL đọc noi_dung, nhớ tờ giữ _CACHE_SHEET tờ).
    Khôi phục mọi nhớ đệm sau khi đếm. → dict số câu lệnh."""
    from trung_tam import mo_hinh as M
    from trung_tam import xac_thuc
    db = SimpleNamespace(id=9, ma='do', cau_hinh={})
    dl, _ = _du_lieu('S')
    luu = {ten: dict(getattr(BDT, ten)) for ten in ('_CACHE_DL', '_CACHE_XD', '_CACHE_FIND', '_CACHE_SHEET')}
    doc_to_that, dem_doc = BDT.read_sheet, []
    try:
        BDT._CACHE_DL.clear(); BDT._CACHE_XD.clear(); BDT._CACHE_FIND.clear(); BDT._CACHE_SHEET.clear()
        BDT.read_sheet = lambda _p, id_, _sha: dem_doc.append(id_) or {'xu_dong': [{'ten': 'Đồng Cửa', 'tam': [1, 2]}]}
        moc = BDT._timestamp(_PhienGia(db), 9)
        dl = {**dl, 'dot': {'': 'do'}, 'loi_gd1': '', 'moc': (moc, '')}
        BDT._CACHE_DL[(9, '')] = (moc, dl)
        BDT.find_owner(_PhienGia(db), db, 'nguyen van')       # dựng chỉ mục + xứ đồng (lạnh, không đếm ở lượt này)
        out = {}
        for ten, vai in (('am_admin', 'admin'), ('am_thuong', 'nhan_vien')):
            phien = _PhienGia(db)
            xac_thuc.find_session(phien, 'chuoi-gia')          # xác thực: 1 SQL join phiên/thiết bị/người
            ai = SimpleNamespace(user=SimpleNamespace(id=1, vai=vai), is_admin=(vai == 'admin'))
            phien.get(M.Locality, 9)                          # _db: 1 GET địa bàn
            xac_thuc.check_permission(phien, ai, 9, 'xem')        # admin 0 SQL, người thường 1 SQL quyền địa bàn
            BDT.find_owner(phien, db, 'nguyen van')
            out[ten] = len(phien.ghi)
            out[ten + '_chi_tiet'] = phien.ghi
        phien = _PhienGia(db)                               # lạnh dữ liệu ghép: mốc khớp nhưng nhớ bị đuổi
        BDT._CACHE_DL.clear()
        BDT.data(phien, 9)
        out['lanh_du_lieu'] = len(phien.ghi)                # _moc 1 (gộp ba bảng) + phan_loai/quy_chu_thua/quy_chu_sua 3
        BDT._CACHE_DL[(9, '')] = (moc, dl)
        BDT._CACHE_XD.clear(); dem_doc.clear()                # lạnh xứ đồng: doc_to từng tờ của bộ
        BDT.find_owner(_PhienGia(db), db, 'dong cua')
        out['lanh_xu_dong_doc_to'] = len(dem_doc)
        return out
    finally:
        BDT.read_sheet = doc_to_that
        for ten, cu in luu.items():
            getattr(BDT, ten).clear(); getattr(BDT, ten).update(cu)


def test_do_tim_chu_dem_sql():
    kq = dem_sql_tim_chu()
    print(f"\nSQL/lượt gõ tim-chu (phiên giả, mã thật): ấm admin {kq['am_admin']}, ấm người thường {kq['am_thuong']}, "
          f"lạnh dữ liệu ghép {kq['lanh_du_lieu']}, lạnh xứ đồng doc_to {kq['lanh_xu_dong_doc_to']} tờ (mỗi tờ 1 SQL)")
    assert kq['am_thuong'] == kq['am_admin'] + 1            # chênh duy nhất: SQL quyền địa bàn của người thường


def dem_duoi_nho():
    """Đuổi nhớ đệm tim-chu (giả thuyết 5 của #1340): _CACHE_DL/_CACHE_FIND/_CACHE_XD đều giữ NHO_DL_TOI_DA=4 mục LRU,
    khóa theo địa bàn (+ mốc dữ liệu ghép / dấu vân tay tờ), không TTL — mốc/dấu đổi là khóa đổi. Chạy mã thật
    BDT.tim_chu qua _PhienGia cho nhiều địa bàn giả (mỗi địa bàn 1 bộ 3 tờ như dem_sql_tim_chu) và đếm mỗi lượt:
    SQL (ấm 3 = _moc 1 + cac_bo 2; lạnh dữ liệu ghép 6), doc_to (lạnh xứ đồng 3 tờ), lạnh chỉ mục tên chủ (khóa
    (địa bàn, mốc) chưa có trong _CACHE_FIND trước lượt). Kịch bản: vòng tròn 4/5/8 địa bàn × 3 vòng; địa bàn nóng 1
    xen kẽ 2–5 (trúng nhớ phải làm mới LRU, không bị đuổi trước địa bàn nguội); một địa bàn sửa quy chủ 4 lần
    liên tiếp (mốc đổi → 4 bản chỉ mục cùng địa bàn chiếm hết chỗ, địa bàn khác bị đuổi khỏi _CACHE_FIND dù dữ liệu
    ghép/xứ đồng còn ấm). Số đếm xác định, không đo thời gian — chi phí dựng lại một chỉ mục cỡ L xem
    docs/benchmark-tim-chu.md. Khôi phục mọi nhớ đệm sau khi đếm. → dict kịch bản → số đếm."""
    luu = {ten: dict(getattr(BDT, ten)) for ten in ('_CACHE_DL', '_CACHE_XD', '_CACHE_FIND', '_CACHE_SHEET')}
    doc_to_that, dem_doc = BDT.read_sheet, []

    def xoa():
        for ten in luu:
            getattr(BDT, ten).clear()

    def goi(db_id, moc=(0, None, 0, None, 0, None, 0)):
        db = SimpleNamespace(id=db_id, ma=f'do{db_id}', cau_hinh={})
        phien = _PhienGia(db, moc)
        khoa_tim = (db_id, (((moc[0], moc[1]), (moc[2], moc[3]), (moc[4], moc[5], moc[6])), ''))
        lanh_tim = khoa_tim not in BDT._CACHE_FIND
        truoc = len(dem_doc)
        BDT.find_owner(phien, db, 'nguyen van')
        sql, doc = len(phien.ghi), len(dem_doc) - truoc
        return {'sql': sql, 'doc_to': doc, 'lanh_dl': sql > 3, 'lanh_tim': lanh_tim, 'lanh_xd': doc > 0,
                'am': sql == 3 and doc == 0 and not lanh_tim}

    def tong(ds):
        return {'luot': len(ds), 'sql': sum(d['sql'] for d in ds), 'doc_to': sum(d['doc_to'] for d in ds),
                'lanh_dl': sum(d['lanh_dl'] for d in ds), 'lanh_tim': sum(d['lanh_tim'] for d in ds),
                'lanh_xd': sum(d['lanh_xd'] for d in ds), 'am': sum(d['am'] for d in ds)}

    try:
        BDT.read_sheet = lambda _p, id_, _sha: dem_doc.append(id_) or {'xu_dong': [{'ten': 'Đồng Cửa', 'tam': [1, 2]}]}
        out = {}
        for n in (4, 5, 8):
            xoa(); dem_doc.clear()
            out[f'vong_{n}'] = tong([goi(db) for _ in range(3) for db in range(1, n + 1)])
        xoa(); dem_doc.clear()
        ds = [(db, goi(db)) for db in (1, 2, 3, 4, 1, 5, 1, 2, 1, 3, 1, 4, 1, 5, 1)]
        out['nong'] = {**tong([d for _, d in ds]),
                       'db1_lap': [(d['sql'], d['doc_to'], d['lanh_tim']) for db, d in ds if db == 1][1:]}
        xoa(); dem_doc.clear()
        ds = [goi(db) for db in (1, 2, 3, 4)]
        ds += [goi(1, (0, None, 0, None, 1, 1, i)) for i in range(1, 5)]   # sửa quy chủ 4 lần: mốc đổi mỗi lần
        tim_sau_sua = sorted(db for db, _ in BDT._CACHE_FIND)
        out['sua'] = {**tong(ds + [goi(2)]), 'tim_sau_sua': tim_sau_sua}
        return out
    finally:
        BDT.read_sheet = doc_to_that
        for ten, cu in luu.items():
            getattr(BDT, ten).clear(); getattr(BDT, ten).update(cu)


def test_do_tim_chu_duoi_nho():
    kq = dem_duoi_nho()
    print(f"\nĐuổi nhớ đệm tim-chu (giữ {BDT.MAX_DATA_CACHE} mục/nhớ, phiên giả, mã thật):")
    for ten, d in kq.items():
        print(f"  {ten}: {d['luot']} lượt, SQL {d['sql']}, doc_to {d['doc_to']}, lạnh dữ liệu ghép {d['lanh_dl']}, "
              f"lạnh chỉ mục {d['lanh_tim']}, lạnh xứ đồng {d['lanh_xd']}, ấm hẳn {d['am']}")


def test_do_tim_chu_http(hai):
    """Đầu-cuối cỡ M qua HTTP: Python ↔ Rust cùng truy vấn, so byte + x-banin-cua; lạnh sau sửa; gõ phím 20×5.
    Fixture `hai` của do_ban_do tự skip khi thiếu CSDL thử / bản dựng Rust."""
    from .do_ban_do import _bo_nho
    kq_sql = dem_sql_tim_chu()
    print(f"SQL/lượt gõ (phiên giả): ấm admin {kq_sql['am_admin']}, ấm người thường {kq_sql['am_thuong']}, "
          f"lạnh dữ liệu ghép {kq_sql['lanh_du_lieu']}")
    db_id, py, rs, _so_dong, sua, pid = hai
    lan = int(os.environ.get('BANIN_DO_LAN') or 10)
    g = f'/api/v1/dia-ban/{db_id}/ban-do/tim-chu?q='
    lech = []
    print(f"\nHTTP cỡ M (fixture do_ban_do): lạnh / trung vị ấm / p95 ấm, {lan} lượt ấm (ms)")
    for q in TRUY_VAN:
        d = g + quote(q)
        so = {}
        for ten, kh in (('Python', py), ('Rust', rs)):
            t = []
            for _ in range(lan + 1):
                a = time.perf_counter()
                kh.get(d).raise_for_status()
                t.append(_ms(a))
            so[ten] = (t[0], statistics.median(t[1:]), _p95(t[1:]))
        a, b = py.get(d), rs.get(d)
        if b.headers.get('x-banin-cua') != 'rust':
            lech.append(f'{q!r}: Python trả lời thay cửa Rust')
        elif a.content != b.content:
            lech.append(f'{q!r}: khác byte Python↔Rust')
        print(f"{q or '(rỗng)':18} Python {so['Python'][0]:7.1f} / {so['Python'][1]:7.1f} / {so['Python'][2]:7.1f}   "
              f"Rust {so['Rust'][0]:7.1f} / {so['Rust'][1]:7.1f} / {so['Rust'][2]:7.1f}")
    sua(1)                                                  # lạnh sau sửa một tên quy chủ
    for ten, kh in (('Python', py), ('Rust', rs)):
        a = time.perf_counter()
        kh.get(g + 'nguyen%20van').raise_for_status()
        print(f'lạnh sau sửa ({ten}): {_ms(a):.1f} ms')
    _bo_nho(pid, 'trước gõ phím')
    for ten, kh in (('Python', py), ('Rust', rs)):
        def go(_):
            return [kh.get(g + quote(q)).status_code for q in GO_PHIM]
        a = time.perf_counter()
        with ThreadPoolExecutor(20) as tp:
            ma = list(tp.map(go, range(20)))
        assert all(m == 200 for x in ma for m in x)
        print(f'gõ phím 20 người × 5 ({ten}): {_ms(a):.0f} ms')
    _bo_nho(pid, 'sau gõ phím')
    print('\n'.join(lech) or 'mọi truy vấn trùng byte Python↔Rust')
    assert not lech


@pytest.fixture(scope='module')
def hai(engine_thu, url_thu, tmp_path_factory):
    """Dùng lại fixture hai của do_ban_do (gieo cỡ M + hai máy chủ Python/Rust); thiếu CSDL thử/Rust thì skip ở đó."""
    from . import do_ban_do
    yield from do_ban_do.hai.__wrapped__(engine_thu, url_thu, tmp_path_factory)
