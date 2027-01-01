"""Kiểm chéo #773 (chữ thôn theo cấp địa bàn: phường → "TDP", "(cả phường)"; xã / chưa biết giữ "thôn", "cả xã"; đặc khu "thôn / TDP", "(cả đặc khu)")
qua cửa Rust: mọi tuyến Rust bị đổi — Tiếp nhận (thôn lạ, đổi thôn khi đã chuyển), báo cáo Bước 5 gom, Quản trị (bảng thôn mọi xã, kiểm
bảng thôn, bảng tờ), Báo cáo ngày (tạo file khi chưa có thôn), Sổ theo dõi xem theo thôn, Tiến độ — với địa bàn Cẩm Lý đặt lần lượt là
PHƯỜNG, ĐẶC KHU, XÃ (Địa chỉ 2 cấp khai trong CSDL, viết lạ NFD / hoa / khoảng trắng), xã theo bảng có sẵn và CHƯA BIẾT cấp (xa_moi không
có chữ cấp, số). Khác test của tác giả (địa bàn chưa biết cấp): mỗi cấp một lượt gieo lại, cùng chuỗi yêu cầu chạy thẳng Python rồi qua
cửa, so trả lời từng byte và mọi bảng; ghi rõ bên nào phải trả lời (nhánh nhường của phường) và chữ mong đợi ở câu lỗi."""

import unicodedata

import pytest
from sqlalchemy import text

from trung_tam import mo_hinh as M
from trung_tam import tiep_nhan as TN

from .test_cua_rust_ghi import GIO, B, _anh, _dien, _so_anh, _so_tra_loi, may, sessionmaker_  # noqa: F401 — may: fixture
from .test_cua_rust_bao_cao import _gieo_bc, may_bc  # noqa: F401 — may_bc: fixture (có kho tệp)
from .test_cua_rust_bao_cao_ngay import D0, D1, _bo_tep, _cay_tep, _gieo_bcn, _than, may_bcn  # noqa: F401 — may_bcn: fixture
from .test_cua_rust_ghi_quan_tri import _gieo_quan_tri

QD = '/api/v1/quan-tri-dia-ban'

# cấp → (Địa chỉ 2 cấp của Cẩm Lý trong cột cau_hinh | None = để bảng có sẵn, chữ thôn giữa câu, đầu câu, bên trả lời Sổ theo / Tiến độ)
CAP = {
    'phuong': ({'xa_moi': unicodedata.normalize('NFD', '  PHƯỜNG   Cẩm Lý'), 'tinh_moi': 'Thành phố Bắc Ninh', 'xa_cu': ['Cẩm Lý']},
               'TDP', 'TDP', 'python'),
    'dac_khu': ({'xa_moi': 'Đặc khu Cẩm Lý', 'tinh_moi': 'Thành phố Bắc Ninh', 'xa_cu': ['Cẩm Lý']}, 'thôn / TDP', 'Thôn / TDP', 'python'),
    'xa_csdl': ({'xa_moi': 'xã Cẩm Lý', 'tinh_moi': 'Thành phố Bắc Ninh', 'xa_cu': ['Cẩm Lý']}, 'thôn', 'Thôn', 'rust'),
    'xa_bang': (None, 'thôn', 'Thôn', 'rust'),
    'chua_biet': ({'xa_moi': 'Phường', 'tinh_moi': 'Thành phố Bắc Ninh', 'xa_cu': ['Cẩm Lý']}, 'thôn', 'Thôn', 'rust'),  # "Phường" trơn
}


def _buoc(mong_xem):
    return [
        # --- Quản trị: bảng thôn mọi xã (ghi chú tờ chung / tờ đã đọc chưa gán), kiểm bảng thôn (bỏ thôn có hồ sơ), bảng tờ
        B('thon_moi_xa', 'admin', 'GET', QD + '/thon-moi-xa'),
        B('thon_kiem_chung', 'admin', 'POST', QD + '/thon/kiem', json={
            'dia_ban': 'bac_ninh/cam_ly', 'dong': [{'ten': 'Alpha', 'to_ban_do': ['3', '12']}, {'ten': 'Beta', 'to_ban_do': ['3']}]}),
        B('thon_kiem_bo_alpha', 'admin', 'POST', QD + '/thon/kiem', json={'dia_ban': 'bac_ninh/cam_ly', 'dong': [{'ten': 'Beta'}]}),
        B('to_luu_thon_la', 'admin', 'PUT', QD + '/to?dia_ban=bac_ninh/cam_ly', json={'dong': [{'to': '3', 'thon': ['Zz']}]}),
        B('to_luu_khong_thon', 'admin', 'PUT', QD + '/to?dia_ban=hue/e', json={'dong': []}),
        # --- Sổ theo dõi: xem theo thôn (phường nhường), theo thôn cũ, chọn thôn khi chưa chọn Xem theo (luôn nhường)
        B('so_theo_thon', 'nv', 'GET', '/api/v1/dia-ban/{db0}/so-theo-doi?theo=thon', mong_xem),
        B('so_theo_thon_cu', 'nv', 'GET', '/api/v1/dia-ban/{db0}/so-theo-doi?theo=thon_cu'),
        B('so_chon_thon_khong_theo', 'nv', 'GET', '/api/v1/dia-ban/{db0}/so-theo-doi?thon=Alpha', 'python'),
        B('so_khong_quyen_phuong', 'nv2', 'GET', '/api/v1/dia-ban/{db0}/so-theo-doi?theo=thon'),   # 403 trước nhánh nhường
        # --- Tiến độ (phường nhường SAU kiểm quyền)
        B('tien_do', 'nv', 'GET', '/api/v1/dia-ban/{db0}/tien-do', mong_xem, bo=('su_kien_id',)),
        B('tien_do_tg', 'nv', 'GET', '/api/v1/dia-ban/{db0}/tien-do/theo-thoi-gian?ky=thang', mong_xem),
        B('tien_do_khong_quyen', 'nv2', 'GET', '/api/v1/dia-ban/{db0}/tien-do'),
        B('tien_do_khong_co', 'nv', 'GET', '/api/v1/dia-ban/999999/tien-do'),
        # --- Tiếp nhận: thôn lạ (tạo, đổi), đổi thôn khi hồ sơ đã chuyển
        B('tn_tao_thon_la', 'nv', 'POST', '/api/v1/dia-ban/{db0}/tiep-nhan', json={'thon': 'Không Có'}),
        B('tn_doi_thon_la', 'nv', 'PUT', '/api/v1/tiep-nhan/{h_da}/thon', json={'thon': 'Không Có'}),
        B('tn_doi_da_chuyen', 'nv', 'PUT', '/api/v1/tiep-nhan/{h_da}/thon', json={'thon': 'Beta'}),
    ]


def _dat_cap(m, c, cap):
    dc = CAP[cap][0]
    with sessionmaker_(m) as p:
        for i in (0, 3):                                    # Cẩm Lý (có thôn), hue/e (chưa có thôn)
            db = p.get(M.Locality, c[f'db{i}'])
            ch = {k: v for k, v in (db.cau_hinh or {}).items() if k != 'dia_chi_2_cap'}
            db.cau_hinh = {**ch, **({'dia_chi_2_cap': dc} if dc is not None else {})}
            if i == 3 and dc is None:
                db.cau_hinh = {'dia_chi_2_cap': {'xa_moi': 'Xã E', 'tinh_moi': 'Tỉnh Huế', 'xa_cu': []}}
        h = M.IntakeDossier(dia_ban_id=c['db0'], ngay=TN.today(), thon='Alpha', trang_thai='da_chuyen', nguoi_dung_id=c['id_nv'], ten_thiet_bi='Máy',
                     ma='AB 654321', khoa_ma='AB654321', chuyen={'luc': '2026-11-20T10:00:00+07:00', 'ly_do': '', 'tep': []})
        p.add(h)
        for i, (to, to3) in enumerate((('3', '1'), ('99', ''), ('3', '9'))):         # tờ 99: không thôn nào khai → nhóm chưa gán
            p.add(M.ParcelTracking(dia_ban_id=c['db0'], tab='THEO DÕI', ma_to_thua=f'{to}_{i}', thu_tu=i, da_nop_gcn=i == 2, da_nop_don=False,
                                gia_tri={'Mã tờ-thửa': f'{to}_{i}', 'Số tờ bản đồ': to, 'Số thứ tự thửa đất': str(i), 'Số tờ bản đồ (3 cấp)': to3}))
        p.flush()
        c['h_da'] = h.id
        p.commit()


def _chay(m, kh, cap, buoc):
    c = _gieo_quan_tri(m)
    _dat_cap(m, c, cap)
    ra = [kh.request(b['pt'], _dien(b['duong'], c), headers=dict(c['h'][b['ai']]), **{k: _dien(v, c) for k, v in b['kw'].items()})
          for b in buoc]
    return ra, _bo_khoang(_anh(m))


def _bo_khoang(anh):
    """Bản Rust nhường SAU khi đã ghi (rollback) thì id nhật ký / sự kiện nhảy cóc: so theo thứ tự."""
    for bang in ('nhat_ky', 'su_kien'):
        dong = sorted(anh[bang], key=lambda d: int(d['id']))
        anh[bang] = [{**d, 'id': str(i)} for i, d in enumerate(dong)]
    return anh


@pytest.mark.parametrize('cap', list(CAP))
def test_chu_thon_theo_cap_trung_python(may, cap):
    _, t, t_dau, mong_xem = CAP[cap]
    buoc = _buoc(mong_xem)
    ra_py, anh_py = _chay(may, may.py, cap, buoc)
    ra_rs, anh_rs = _chay(may, may.rs, cap, buoc)
    lech = []
    for b, a, r in zip(buoc, ra_py, ra_rs):
        if kq := _so_tra_loi(a, r, b['bo']):
            lech.append(f'{b["ten"]}: {", ".join(kq[:6])} | py {a.text[:160]} | rs {r.text[:160]}')
        elif not b['bo'] and GIO.sub('GIỜ', a.content.decode()) != GIO.sub('GIỜ', r.content.decode()):
            lech.append(f'{b["ten"]}: thân khác từng byte')
        ai = r.headers.get('x-banin-cua', 'python')
        if b['mong'] is not None and ai != b['mong']:
            lech.append(f'{b["ten"]}: {ai} trả lời, mong {b["mong"]} ({r.status_code} {r.text[:120]})')
    assert not lech, '\n'.join(lech)
    assert not (kq := _so_anh(anh_py, anh_rs)), '\n'.join(kq[:30])
    theo = {b['ten']: r for b, r in zip(buoc, ra_rs)}
    # chữ mong đợi (câu cũ nguyên chữ ở xã / chưa biết cấp)
    gc = next(x for x in theo['thon_moi_xa'].json()['xa'] if x['ten_xa'] == 'Cẩm Lý')['ghi_chu']
    assert any(f'chưa gán {t} nào (thửa của tờ không về {t} nào)' in g for g in gc), gc
    assert any(f'tờ gán cho nhiều {t} (thửa của tờ tính cho mọi {t} có tờ đó)' in g
               for g in theo['thon_kiem_chung'].json()['ghi_chu']), theo['thon_kiem_chung'].json()
    assert any(f'phiên OCR của {t} vẫn giữ nguyên' in g for g in theo['thon_kiem_bo_alpha'].json()['canh_bao'] or ()), theo['thon_kiem_bo_alpha'].text
    assert theo['to_luu_thon_la'].json()['loi'] == f'Tờ 3: không có {t} "Zz" trong danh sách {t}'
    assert theo['to_luu_khong_thon'].json()['loi'] == f'Địa bàn chưa có {t} nào — khai danh sách {t} ở mục Thôn / TDP rồi mới gán tờ.'
    assert theo['tn_tao_thon_la'].json()['loi'] == f'{t_dau} "Không Có" không có trong danh sách {t} của địa bàn.'
    assert theo['tn_doi_thon_la'].json()['loi'] == f'{t_dau} "Không Có" không có trong danh sách {t} của địa bàn.'
    assert theo['tn_doi_da_chuyen'].status_code == 409 and theo['tn_doi_da_chuyen'].json()['loi'].endswith(f'không đổi {t} ở đây được.')
    assert theo['so_khong_quyen_phuong'].status_code == 403 and theo['tien_do_khong_quyen'].status_code == 403
    assert theo['tien_do_khong_co'].status_code == 404
    nhom = [n['ten'] for n in theo['so_theo_thon'].json()['nhom_thon']]
    # Thứ tự nhóm không có ORDER BY bảo đảm (Kiểm #731 [dac_khu] đỏ): so tập hợp,
    # thứ tự từng byte py/rs đã được _so_tra_loi ở trên kiểm riêng.
    assert sorted(nhom) == sorted(['Alpha', f'Chưa gán {t}']), nhom     # Beta chưa khai tờ: không thành nhóm
    assert theo['so_theo_thon_cu'].json()['nhom_thon'][-1]['ten'] == 'Chưa gán thôn cũ'
    if cap in ('phuong', 'dac_khu'):   # "(cả phường)" / "(cả đặc khu)" (#1677), không còn "(cả xã)"
        td = theo['tien_do'].text
        assert '(cả xã)' not in td and '(chưa gán thôn)' not in td


def test_xa_moi_la_so_nhuong_python(may):
    """xa_moi không phải chữ: bản Python str(5) → '' (chưa biết cấp); bản Rust nhường (cac_cap) — trả lời vẫn của Python, không 500."""
    buoc = [B('tn_tao_thon_la', 'nv', 'POST', '/api/v1/dia-ban/{db0}/tiep-nhan', None, json={'thon': 'Không Có'}),
            B('to_luu_thon_la', 'admin', 'PUT', QD + '/to?dia_ban=bac_ninh/cam_ly', None, json={'dong': [{'to': '3', 'thon': ['Zz']}]})]

    def chay(kh):
        c = _gieo_quan_tri(may)
        _dat_cap(may, c, 'xa_csdl')
        with may.engine.begin() as kn:
            kn.execute(text("UPDATE dia_ban SET cau_hinh = jsonb_set(cau_hinh, '{dia_chi_2_cap,xa_moi}', '5') WHERE id = :i"), {'i': c['db0']})
        return [kh.request(b['pt'], _dien(b['duong'], c), headers=dict(c['h'][b['ai']]), **b['kw']) for b in buoc]
    ra_py, ra_rs = chay(may.py), chay(may.rs)
    for b, a, r in zip(buoc, ra_py, ra_rs):
        assert not _so_tra_loi(a, r, ()), b['ten']
        assert r.status_code == 422 and 'thôn' in r.json()['loi'], (b['ten'], r.text)


GOM = [
    B('gom_thieu_bang', 'nv', 'POST', '/api/v1/dia-ban/{db0}/bao-cao-gom', json={}),
    B('gom_rong', 'nv', 'POST', '/api/v1/dia-ban/{db0}/bao-cao-gom', json={'thon': []}),
    B('gom_la', 'nv', 'POST', '/api/v1/dia-ban/{db0}/bao-cao-gom', json={'thon': ['Alpha', 'Chưa OCR', 'Không có']}),
    B('gom_chua_xong', 'admin', 'POST', '/api/v1/dia-ban/{db1}/bao-cao-gom', json={}),
]


@pytest.mark.parametrize('cap', ['phuong', 'dac_khu', 'xa_csdl', 'chua_biet'])
def test_bao_cao_gom_bon_cau_loi_theo_cap(may_bc, cap):
    """Báo cáo Bước 5 gom (tuyen_ghi/bao_cao.rs): bốn câu lỗi theo cấp — Cẩm Lý (db0) và Xã A (db1) cùng cấp."""
    _, t, _, _ = CAP[cap]

    def chay(kh):
        c = _gieo_bc(may_bc)
        with sessionmaker_(may_bc) as p:
            for i in (0, 1):
                db = p.get(M.Locality, c[f'db{i}'])
                db.cau_hinh = {**(db.cau_hinh or {}), 'dia_chi_2_cap': CAP[cap][0]}
            p.commit()
        return [kh.request(b['pt'], _dien(b['duong'], c), headers=dict(c['h'][b['ai']]), **b['kw']) for b in GOM], _bo_khoang(_anh(may_bc))
    (ra_py, anh_py), (ra_rs, anh_rs) = chay(may_bc.py), chay(may_bc.rs)
    lech = [f'{b["ten"]}: {kq}' for b, a, r in zip(GOM, ra_py, ra_rs) if (kq := _so_tra_loi(a, r, ()))]
    lech += [f'{b["ten"]}: {r.headers.get("x-banin-cua", "python")} trả lời' for b, r in zip(GOM, ra_rs)
             if r.headers.get('x-banin-cua', 'python') != 'rust']
    assert not lech, '\n'.join(lech)
    assert not (kq := _so_anh(anh_py, anh_rs)), '\n'.join(kq[:30])
    loi = {b['ten']: r.json()['loi'] for b, r in zip(GOM, ra_rs)}
    assert loi['gom_rong'] == f'Bước 5 cần chọn phiên Bước 4 — chọn ít nhất một {t}'
    assert loi['gom_la'] == f'Chưa OCR, Không có chưa OCR xong (hoặc không có trong danh sách {t}) — bỏ khỏi báo cáo gom.'
    assert loi['gom_thieu_bang'].endswith(f'chưa có bảng rà soát trên máy chủ — bỏ {t} đó khỏi báo cáo gom.')
    assert loi['gom_chua_xong'] == f'Chưa {t} nào OCR xong trên máy chủ — chạy Bước 4 cho ít nhất một {t} trước.'


BCN = [
    B('tao', 'nv', 'POST', D0 + '/tao-file'),
    B('cap_nhat', 'nv', 'POST', D0 + '/cap-nhat'),
    B('tao_chua_thon', 'admin', 'POST', D1 + '/tao-file'),
    B('cn_chua_thon', 'admin', 'POST', D1 + '/cap-nhat'),
]
CHU_BCN = {'phuong': 'TDP', 'dac_khu': 'thôn / TDP', 'xa_csdl': 'thôn', 'xa_bang': 'thôn', 'chua_biet': 'thôn / TDP'}


@pytest.mark.parametrize('cap', list(CAP))
def test_bao_cao_ngay_chu_theo_cap(may_bcn, cap):
    """Báo cáo ngày (tuyen_ghi/bao_cao_ngay.rs): câu tạo / cập nhật file và "Chưa có … nào" theo cấp như cột Tên thôn; câu của script
    (cập nhật khi chưa có thôn) giữ "thôn / TDP" + "khai danh sách thôn". Xã theo bảng có sẵn: chỉ Cẩm Lý (db0); db1 thì chưa biết cấp."""
    def chay(kh):
        c = _gieo_bcn(may_bcn)
        dc = CAP[cap][0]
        with sessionmaker_(may_bcn) as p:
            for i in (0, 1):
                db = p.get(M.Locality, c[f'db{i}'])
                if dc is not None:
                    db.cau_hinh = {**(db.cau_hinh or {}), 'dia_chi_2_cap': dc}
            p.commit()
        ra = [kh.request(b['pt'], _dien(b['duong'], c), headers=c['h'][b['ai']], **b['kw']) for b in BCN]
        return ra, _bo_tep(_anh(may_bcn)), _cay_tep(may_bcn)
    (ra_py, anh_py, cay_py), (ra_rs, anh_rs, cay_rs) = chay(may_bcn.py), chay(may_bcn.rs)
    lech = []
    for b, a, r in zip(BCN, ra_py, ra_rs):
        if a.status_code != r.status_code or _than(a) != _than(r):
            lech.append(f'{b["ten"]}: {a.status_code} {a.text[:150]} | {r.status_code} {r.text[:150]}')
        if r.headers.get('x-banin-cua', 'python') != 'rust':
            lech.append(f'{b["ten"]}: python trả lời')
    assert not lech, '\n'.join(lech)
    assert not (kq := _so_anh(anh_py, anh_rs)), '\n'.join(kq[:30])
    assert cay_py == cay_rs
    j = {b['ten']: r.json() for b, r in zip(BCN, ra_rs)}
    t0 = CHU_BCN[cap]
    t1 = t0 if cap != 'xa_bang' else 'thôn / TDP'                  # db1 không có trong bảng có sẵn → chưa biết cấp
    k1 = CAP[cap][1] if cap != 'xa_bang' else 'thôn'
    assert j['tao']['cau'].startswith(f'Đã tạo file báo cáo theo mẫu BÁO CÁO CÔNG VIỆC: 2 {t0} (Alpha, Beta).'), j['tao']
    assert j['cap_nhat']['cau'] == f'Đã cập nhật báo cáo: 1 {t0} có số liệu.', j['cap_nhat']
    assert j['tao_chua_thon']['loi'] == f'Chưa có {t1} nào — khai danh sách {k1} ở trang Quản trị rồi mở lại trang.'
    assert j['cn_chua_thon']['loi'] == 'Chưa có thôn / TDP nào của địa bàn — khai danh sách thôn ở trang Quản trị.'
