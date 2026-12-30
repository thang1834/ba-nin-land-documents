"""Kiểm chéo cửa Rust trang Quản trị địa bàn / Bộ bản đồ (#685 GET bảng tờ, bảng thôn mọi xã; #687 tuyến ghi): dữ liệu dạng lạ trong CSDL
mà bản Python lỗi (500) hay đọc khác kiểu — bản Rust phải nhường, không tự trả 200 — và dạng hợp lệ trước kia bản Rust nhường thừa (mục quy
đổi thiếu 'cong') nay bản Rust trả trùng từng byte. Khác test_cua_rust_ghi_quan_tri.py: mỗi dạng lạ một địa bàn riêng `kc/<dạng>`, mỗi
bước ghi rõ bên nào phải trả lời (None = bên nào cũng được, chỉ cần trùng).

Cách so như test_cua_rust_ghi.py: cùng chuỗi yêu cầu chạy hai lượt trên CSDL gieo lại — thẳng Python, qua cửa — so trả lời và mọi bảng."""

import hashlib
import unicodedata

from sqlalchemy import text

from trung_tam import mo_hinh as M

from .test_cua_rust_ghi import GIO, B, _anh, _dien, _gieo, _so_anh, _so_tra_loi, may, sessionmaker_  # noqa: F401 — may: fixture

QD = '/api/v1/quan-tri-dia-ban'
BD = '/api/v1/dia-ban/{kc_%s}/quan-tri-ban-do'


def _sha(s):
    return hashlib.sha256(s.encode()).hexdigest()


def _gieo_kc(m):
    c = _gieo(m)
    with sessionmaker_(m) as p:
        def them(x):
            p.add(x)
            p.flush()
            return x
        db = {k: them(M.Locality(ma=f'kc/{k}', ten_tinh='Tỉnh K', ten_xa=f'Xã {k}', cau_hinh=ch)) for k, ch in (
            # mục số cộng 0 / thiếu 'cong' / tên rỗng: QT.sheet_sources bỏ qua hoặc ghi số trơn — bản Rust trước nhường cả bảng
            ('qd', {'quy_doi_to': {'xa_cu': [{'ten': 'A1', 'to_tu': 1, 'to_den': 10, 'cong': 100}, {'ten': 'A2', 'cong': 0},
                                             {'ten': '', 'to_tu': 1, 'to_den': 5, 'cong': 200}, {'to_tu': 1, 'to_den': 3}],
                                   'mac_dinh': 'không đọc tới'}}),
            # `bang.get('xa_cu') or …` = True → `for m in True` lỗi 500 ở bản Python
            ('qd_la', {'quy_doi_to': {'xa_cu': True, 'mac_dinh': [{'to_tu': 1, 'to_den': 9, 'cong': 100}]}}),
            # thôn cũ → None: QT.rename_pairs lỗi 500
            ('doi_null', {'dia_chi_2_cap': {'xa_moi': 'Xã N', 'tinh_moi': 'Tỉnh K', 'thon_doi': {'Cũ': None}}}),
            # ma_xa chữ số Ả Rập: re.fullmatch(r'\d{5}') của _ve_csdl nhận → cột ma_xa đổi theo
            ('ma_xa', {'ma_xa': '٠١٢٣٤'}),
            ('gio', {}), ('to_la', {}), ('to_xy', {}))}
        for k in ('qd', 'qd_la', 'doi_null'):
            p.add_all([M.Hamlet(dia_ban_id=db[k].id, ten='Một', thu_tu=0, to_ban_do=['101', '201', '5']),
                       M.Hamlet(dia_ban_id=db[k].id, ten='Hai', thu_tu=1)])
        tep = them(M.FileRecord(sha256=_sha('kc'), co=4096))
        for k, so_to, goc in (
                ('gio', '5', {'nguon': 'a.dgn', 'xuat_luc': '2026-02-30T10:00:00'}),     # ngày không có: fromisoformat lỗi 500
                ('to_la', '7', {'nguon': 'mat.dgn'}), ('to_la', 'x/../y', {'nguon': 'mat.dgn'}),     # chuan_duong của TDB.xoa lỗi 500
                ('to_xy', 'x/y', {'nguon': 'mat.dgn'})):                                   # đường dẫn chuẩn: Python xóa đúng nó
            bo = p.query(M.MapSet).filter_by(dia_ban_id=db[k].id).first() or them(
                M.MapSet(dia_ban_id=db[k].id, ma='b', ten='Bộ', mau='#111111', thu_tu=0, chinh=True))
            p.add(M.MapSheet(bo_id=bo.id, so_to=so_to, sha256=_sha(so_to), noi_dung=b'{}', so_thua=1, goc=goc))
        p.add_all([M.LocalityFile(dia_ban_id=db['gio'].id, duong='dau_vao/ban_do/b/a.dgn', tep_id=tep.id),
                   M.LocalityFile(dia_ban_id=db['to_xy'].id, duong='ban_do/b/x/y.json', tep_id=tep.id),
                   M.LocalityFile(dia_ban_id=db['to_xy'].id, duong='ban_do/b/x/raw/y.raw.json', tep_id=tep.id)])
        p.add_all([M.ScannedDossier(dia_ban_id=db['qd'].id, loai='gcn', don_vi=dv, duong=f'{dv}1/a.pdf', tep_id=tep.id)
                   for dv in ('Ba', unicodedata.normalize('NFD', 'Bốn'))])
        p.commit()
    c.update({f'kc_{k}': d.id for k, d in db.items()})
    return c


L500 = ('loi', 'ma_loi')       # 500 của bản Python: mã lỗi ngẫu nhiên mỗi lần
NFD_MOT = unicodedata.normalize('NFD', 'Một')
BUOC = [
    # --- GET của #685: dạng lạ nhường, dạng hợp lệ trả
    B('to_qd', 'admin', 'GET', QD + '/to?dia_ban=kc/qd'),
    B('to_qd_la', 'admin', 'GET', QD + '/to?dia_ban=kc/qd_la', 'python', bo=L500),
    B('thon_moi_xa_doi_null', 'admin', 'GET', QD + '/thon-moi-xa', 'python', bo=L500),
    B('to_khong_dang_nhap', None, 'GET', QD + '/to?dia_ban=kc/qd', None),
    B('to_nv', 'nv', 'GET', QD + '/to?dia_ban=kc/qd'),
    # --- PUT /to: bảng trả về dùng QT.sheet_sources
    B('to_luu_qd', 'admin', 'PUT', QD + '/to?dia_ban=kc/qd', json={'dong': [{'to': '101', 'thon': ['Hai']}, {'to': '201-202', 'thon': ['một']}]}),
    B('to_luu_qd_la', 'admin', 'PUT', QD + '/to?dia_ban=kc/qd_la', 'python', bo=L500, json={'dong': [{'to': '5', 'thon': ['Hai']}]}),
    B('to_luu_so_lon', 'admin', 'PUT', QD + '/to?dia_ban=kc/qd', None, json={'dong': [{'to': '9' * 25, 'thon': ['Hai']}]}),
    B('to_luu_kieu_long', 'admin', 'PUT', QD + '/to?dia_ban=kc/qd', None, json={'dong': [{'to': 3, 'thon': 'Hai'}]}),
    B('to_luu_truong_thua', 'admin', 'PUT', QD + '/to?dia_ban=kc/qd', None, json={'dong': [{'to': '5', 'thon': ['Hai'], 'x': [1]}], 'y': None}),
    B('to_luu_dia_ban_rong', 'admin', 'PUT', QD + '/to?dia_ban=', json={'dong': []}),
    B('to_luu_khong_dang_nhap', None, 'PUT', QD + '/to?dia_ban=kc/qd', None, json={}),
    # --- bảng thôn: thon_doi có giá trị null
    B('thon_kiem_doi_null', 'admin', 'POST', QD + '/thon/kiem', 'python', bo=L500, json={'dia_ban': 'kc/doi_null', 'dong': [{'ten': 'Một', 'ten_cu': ['Cũ']}]}),
    B('thon_luu_doi_null', 'admin', 'PUT', QD + '/thon', 'python', bo=L500, json={'dia_ban': 'kc/doi_null', 'dong': [{'ten': 'Một', 'ten_cu': ['Khác']}]}),
    # tên NFD, gợi ý NFD (chon_them so NFC), trường thừa
    B('thon_luu_nfd', 'admin', 'PUT', QD + '/thon', None, json={
        'dia_ban': 'kc/qd', 'them': ['Bốn', 'Ba'], 'dong': [{'ten': NFD_MOT, 'to_ban_do': ['101', ' 0201 '], 'thua': 1}, {'ten': 'Hai'}]}),
    B('thon_kiem_them_nfd', 'admin', 'POST', QD + '/thon/kiem', None, json={'dia_ban': 'kc/qd', 'them': [unicodedata.normalize('NFD', 'Bốn')]}),
    # --- hộp Sửa xã: ma_xa chữ số ngoài ASCII trong cau_hinh
    B('xa_ma_xa_unicode', 'admin', 'PUT', QD + '/xa', 'python', json={'dia_ban': 'kc/ma_xa', 'ten': 'Xã M'}),
    # --- Bộ bản đồ: giờ đọc ngày không có, tờ không làm đường dẫn được
    B('doc_gio_la', 'admin', 'POST', BD % 'gio' + '/doc', 'python', bo=L500, json={'ma': 'b', 'kieu': 'can_doc'}),
    B('xoa_to_la', 'admin', 'DELETE', BD % 'to_la' + '/to-khong-ro-nguon?ma=b&da_thay=2', 'python', bo=L500),
    B('xoa_to_xy', 'admin', 'DELETE', BD % 'to_xy' + '/to-khong-ro-nguon?ma=b&da_thay=1'),
    # --- quy đổi rỗng rồi xem lại bảng tờ (bảng {} → cột "tu" rỗng)
    B('qd_luu_rong', 'admin', 'PUT', QD + '/quy-doi-to?dia_ban=kc/qd', json={'bang': {}}),
    B('to_sau_qd_rong', 'admin', 'GET', QD + '/to?dia_ban=kc/qd'),
]


def _chay(m, kh):
    c = _gieo_kc(m)
    ra = []
    for b in BUOC:
        dau = dict(c['h'][b['ai']])
        ra.append(kh.request(b['pt'], _dien(b['duong'], c), headers=dau, **{k: _dien(v, c) for k, v in b['kw'].items()}))
    return ra, _bo_khoang(_anh(m)), c


def _bo_khoang(anh):
    """Bản Rust nhường SAU khi đã ghi (rollback, Python làm lại — như thiết kế) thì bộ đếm id nhật ký / sự kiện nhảy cóc: so theo thứ tự,
    id thay bằng số thứ tự."""
    for bang in ('nhat_ky', 'su_kien'):
        dong = sorted(anh[bang], key=lambda d: int(d['id']))
        anh[bang] = [{**d, 'id': str(i)} for i, d in enumerate(dong)]
    return anh


def test_dang_la_nhuong_dang_dung_tra_trung(may):
    ra_py, anh_py, _ = _chay(may, may.py)
    ra_rs, anh_rs, c = _chay(may, may.rs)
    lech = []
    for b, a, r in zip(BUOC, ra_py, ra_rs):
        if kq := _so_tra_loi(a, r, b['bo']):
            lech.append(f'{b["ten"]}: {", ".join(kq[:6])}')
        elif not b['bo'] and GIO.sub('GIỜ', a.content.decode()) != GIO.sub('GIỜ', r.content.decode()):
            lech.append(f'{b["ten"]}: thân khác từng byte')
        ai = r.headers.get('x-banin-cua', 'python')
        if b['mong'] is not None and ai != b['mong']:
            lech.append(f'{b["ten"]}: {ai} trả lời, mong {b["mong"]}')
    assert not lech, '\n'.join(lech)
    assert not (kq := _so_anh(anh_py, anh_rs)), '\n'.join(kq[:30])
    theo = {b['ten']: r for b, r in zip(BUOC, ra_rs)}
    # bản Python lỗi ở các dạng lạ — bản Rust nhường nên cũng là trả lời của Python
    for t in ('to_qd_la', 'thon_moi_xa_doi_null', 'to_luu_qd_la', 'thon_kiem_doi_null', 'doc_gio_la', 'xoa_to_la'):
        assert theo[t].status_code == 500, (t, theo[t].status_code)
    assert theo['to_qd'].json()['dong'][[d['to'] for d in theo['to_qd'].json()['dong']].index('201')]['tu'] == ['1']
    assert theo['xoa_to_xy'].json() == {'da_xoa': ['x/y']}
    with may.engine.connect() as kn:
        assert kn.execute(text("SELECT ma_xa FROM dia_ban WHERE ma = 'kc/ma_xa'")).scalar() == '٠١٢٣٤'
        assert kn.execute(text("SELECT count(*) FROM tep_dia_ban WHERE dia_ban_id = :d"), {'d': c['kc_to_xy']}).scalar() == 1
