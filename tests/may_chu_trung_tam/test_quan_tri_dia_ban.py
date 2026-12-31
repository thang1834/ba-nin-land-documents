"""Trang Quản trị trên bản web — các mục địa bàn (trung_tam/routers/quan_tri_dia_ban.py): cùng khuôn với /api/quan-tri-dia-ban/* của 8501,
nguồn là CSDL. Tỉnh (bảng `tinh`), xã (tên / mã xã / Địa chỉ 2 cấp trong cau_hinh), bảng thôn thay cả bảng, bảng tờ, quy đổi tờ, tổng quan."""

import pytest

from trung_tam import mo_hinh as M

URL = '/api/v1/quan-tri-dia-ban'
# Địa bàn giả thu_nghiem/que_thu: mã thật (bac_ninh/cam_ly…) có bảng sẵn trong config.ADDRESS_2_LEVEL / SHEET_CONVERSION làm lệch phép so


@pytest.fixture
def qt(vao):
    return vao('qt@gmail.com', vai='admin')


def _tao_xa(kh, h, tinh='Thử Nghiệm', cap='Tỉnh', xa='Quế Thử', ma_xa='07519'):
    r = kh.post(f'{URL}/tinh', headers=h, json={'ten': tinh, 'cap': cap})
    assert r.status_code == 200, r.text
    ma_tinh = r.json()['ma']
    r = kh.post(f'{URL}/tao', headers=h, json={'tinh_ma': ma_tinh, 'phuong': xa, 'ma_xa': ma_xa})
    assert r.status_code == 200, r.text
    return r.json()['dia_ban']


def _thon(*ten, **theo):
    return [{'ten': t, 'to_ban_do': theo.get(t, []), 'thon_cu': [], 'ten_cu': []} for t in ten]


def test_chi_quan_tri_vien(may_khach, vao):
    nv = vao('nv@gmail.com')
    for method, duong in (('get', '/tong-quan'), ('get', '/thon-moi-xa'), ('post', '/tinh'), ('put', '/xa'), ('put', '/thon'), ('get', '/to')):
        assert getattr(may_khach, method)(URL + duong).status_code == 401, duong
        assert getattr(may_khach, method)(URL + duong, headers=nv).status_code == 403, duong


def test_tinh_them_sua_va_tao_xa(may_khach, qt, phien):
    assert may_khach.post(f'{URL}/tinh', headers=qt, json={'ten': 'Thử Nghiệm', 'cap': 'Huyện'}).status_code == 422
    assert may_khach.post(f'{URL}/tinh', headers=qt, json={'ten': 'Thử/Nghiệm', 'cap': 'Tỉnh'}).status_code == 422
    r = may_khach.post(f'{URL}/tinh', headers=qt, json={'ten': '  Thử   Nghiệm ', 'cap': 'Tỉnh'})
    assert r.json() == {'ma': 'thu_nghiem', 'ten': 'Thử Nghiệm', 'cap': 'Tỉnh'}
    r = may_khach.post(f'{URL}/tinh', headers=qt, json={'ten': 'Thử Nghiệm', 'cap': 'Tỉnh'})
    assert r.status_code == 422 and 'Đã có tỉnh' in r.json()['loi']
    tq = may_khach.get(f'{URL}/tong-quan', headers=qt).json()
    assert tq['ds'] == [] and tq['tinh'] == [{'ma': 'thu_nghiem', 'ten': 'Thử Nghiệm', 'cap': 'Tỉnh', 'rieng': True}]

    # hộp Thêm xã / phường: kiểm từng lần gõ rồi tạo
    k = may_khach.post(f'{URL}/kiem-ten', headers=qt, json={'tinh_ma': 'thu_nghiem', 'phuong': 'Quế Thử', 'ma_xa': '0751'}).json()
    assert k['du'] is False and k['loi']
    k = may_khach.post(f'{URL}/kiem-ten', headers=qt, json={'tinh_ma': 'tinh_la', 'phuong': 'Quế Thử', 'ma_xa': ''}).json()
    assert k['du'] is False and 'Chọn tỉnh / thành phố trong danh sách' in k['loi'][0]
    k = may_khach.post(f'{URL}/kiem-ten', headers=qt, json={'tinh_ma': 'thu_nghiem', 'phuong': 'Quế Thử', 'ma_xa': '07519'}).json()
    assert (k['ma'], k['du'], k['da_co'], k['nut'], k['tinh']) == ('thu_nghiem/que_thu', True, False, 'Tạo địa bàn', 'Thử Nghiệm')
    assert may_khach.post(f'{URL}/tao', headers=qt, json={'tinh_ma': 'thu_nghiem', 'phuong': '', 'ma_xa': ''}).status_code == 422
    assert may_khach.post(f'{URL}/tao', headers=qt, json={'tinh_ma': 'thu_nghiem', 'phuong': 'Quế Thử', 'ma_xa': '07519'}).json()['dia_ban'] == 'thu_nghiem/que_thu'
    db = phien.query(M.Locality).filter_by(ma='thu_nghiem/que_thu').one()
    assert (db.ten_tinh, db.ten_xa, db.ma_xa, db.cau_hinh) == ('Thử Nghiệm', 'Quế Thử', '07519', {'ten': ['Thử Nghiệm', 'Quế Thử'], 'ma_xa': '07519'})
    k = may_khach.post(f'{URL}/kiem-ten', headers=qt, json={'tinh_ma': 'thu_nghiem', 'phuong': 'quế thử', 'ma_xa': ''}).json()
    assert k['da_co'] is True and k['nut'] == 'Chuyển sang'
    assert may_khach.post(f'{URL}/tao', headers=qt, json={'tinh_ma': 'thu_nghiem', 'phuong': 'Quế Thử', 'ma_xa': ''}).json()['dia_ban'] == 'thu_nghiem/que_thu'
    assert phien.query(M.Locality).count() == 1                                   # đã có: không tạo thêm, không ghi đè mã xã
    # app thấy địa bàn mới qua tuyến sẵn có
    assert [d['ma'] for d in may_khach.get('/api/v1/dia-ban', headers=qt).json()] == ['thu_nghiem/que_thu']

    # sửa tỉnh: tên + cấp cho bản ghi riêng và mọi xã của tỉnh
    assert may_khach.put(f'{URL}/tinh', headers=qt, json={'tinh': 'tinh_la', 'ten': 'X', 'cap': ''}).status_code == 422
    r = may_khach.put(f'{URL}/xa', headers=qt, json={'dia_ban': 'thu_nghiem/que_thu', 'ten': 'Quế Thử', 'ma_xa': '', 'cap_xa': 'Xã', 'xa_cu': ['Vũ Xá', 'Đan Hội']})
    assert r.status_code == 200, r.text
    r = may_khach.put(f'{URL}/tinh', headers=qt, json={'tinh': 'thu_nghiem', 'ten': 'Thử Nghiệm Mới', 'cap': 'Thành phố'})
    assert r.status_code == 200 and r.json()['doi_ten'] == ['thu_nghiem/que_thu'] and r.json()['doi_cap'] == ['thu_nghiem/que_thu']
    phien.expire_all()
    db = phien.query(M.Locality).filter_by(ma='thu_nghiem/que_thu').one()
    assert db.ten_tinh == 'Thử Nghiệm Mới' and db.cau_hinh['ten'] == ['Thử Nghiệm Mới', 'Quế Thử']
    assert db.cau_hinh['dia_chi_2_cap'] == {'xa_moi': 'Xã Quế Thử', 'tinh_moi': 'Thành phố Thử Nghiệm Mới', 'xa_cu': ['Vũ Xá', 'Đan Hội'], 'thon_doi': {}}
    tq = may_khach.get(f'{URL}/tong-quan', headers=qt).json()
    assert tq['tinh'] == [{'ma': 'thu_nghiem', 'ten': 'Thử Nghiệm Mới', 'cap': 'Thành phố', 'rieng': True}]
    x = tq['ds'][0]
    assert (x['cap_tinh'], x['cap_xa'], x['ma_xa'], x['dia_chi_2_cap'], x['xa_cu'], x['tren_may']) == ('Thành phố', 'Xã', '07519', True, ['Vũ Xá', 'Đan Hội'], True)
    # ô Địa bàn làm việc của bản web ghi chữ cấp thật (17/11/2026): danh sách địa bàn trả cùng province_level_name / commune_level_name với Tổng quan
    d = may_khach.get('/api/v1/dia-ban', headers=qt).json()[0]
    assert (d['ma'], d['cap_tinh'], d['cap_xa']) == ('thu_nghiem/que_thu', 'Thành phố', 'Xã')


def test_sua_xa_kiem_het_roi_moi_ghi(may_khach, qt, phien):
    ma = _tao_xa(may_khach, qt)
    sua = lambda **kw: may_khach.put(f'{URL}/xa', headers=qt, json={'dia_ban': ma, 'ten': 'Quế Thử', 'ma_xa': '', 'cap_xa': '', **kw})   # noqa: E731
    assert sua(dia_ban='thu_nghiem/khong_co').status_code == 404
    assert sua(ten='Quế/Thử').json()['truong'] == 'ten'
    assert sua(ten='').json()['truong'] == 'ten'
    assert sua(ma_xa='123').json()['truong'] == 'ma_xa'
    assert sua(cap_xa='Huyện').json()['truong'] == 'cap_xa'
    assert sua(xa_cu=['Vũ Xá']).json()['truong'] == 'cap_xa'                    # có xã cũ mà chưa chọn cấp
    phien.expire_all()
    db = phien.query(M.Locality).filter_by(ma=ma).one()
    assert db.ten_xa == 'Quế Thử' and 'dia_chi_2_cap' not in db.cau_hinh and db.phien_ban == 1
    r = sua(ten='Quế Thử Mới', ma_xa='07520', cap_xa='Phường')
    assert r.status_code == 200 and r.json()['dia_ban'] == ma
    phien.expire_all()
    db = phien.query(M.Locality).filter_by(ma=ma).one()
    assert (db.ten_xa, db.ma_xa, db.phien_ban) == ('Quế Thử Mới', '07520', 2)
    assert db.cau_hinh['dia_chi_2_cap']['xa_moi'] == 'Phường Quế Thử Mới' and db.cau_hinh['dia_chi_2_cap']['tinh_moi'] == 'Tỉnh Thử Nghiệm'
    nk = phien.query(M.AuditLog).filter_by(doi_tuong='dia_ban', hanh_dong='sua').one()
    assert nk.nguoi_dung_id is not None and nk.sau['ten_xa'] == 'Quế Thử Mới'      # nhật ký ghi quản trị viên đã sửa


def test_bang_thon_thay_ca_bang(may_khach, qt, phien):
    ma = _tao_xa(may_khach, qt)
    luu = lambda dong: may_khach.put(f'{URL}/thon', headers=qt, json={'dong': dong, 'them': [], 'dia_ban': ma})      # noqa: E731
    k = may_khach.post(f'{URL}/thon/kiem', headers=qt, json={'dong': _thon('An Đức', 'an đức', 'Sai/Tên', **{'An Đức': ['12-10']}), 'them': [], 'dia_ban': ma}).json()
    assert k['trung'] == ['an đức'] and any('Sai/Tên' in c for c in k['loi']) and any('Tờ bản đồ' in c for c in k['loi'])
    r = luu(_thon('An Đức', 'Sai/Tên'))
    assert r.status_code == 422 and r.json()['loi_dong'] and phien.query(M.Hamlet).count() == 0
    r = luu(_thon('An Đức', 'Chợ Sa', 'Tam Kiệu', **{'An Đức': ['012', '14-16'], 'Chợ Sa': ['16']}))
    assert r.status_code == 200 and r.json() == {'thon': ['An Đức', 'Chợ Sa', 'Tam Kiệu'], 'dia_ban': ma}
    bang = may_khach.get(f'{URL}/thon-moi-xa', headers=qt).json()['xa']
    assert len(bang) == 1 and bang[0]['ma'] == ma and bang[0]['ten_tinh'] == 'Thử Nghiệm' and bang[0]['co_dia_chi'] is False
    assert [(d['ten'], d['to_ban_do']) for d in bang[0]['dong']] == [('An Đức', ['12', '14', '15', '16']), ('Chợ Sa', ['16']), ('Tam Kiệu', [])]
    assert bang[0]['to_chon'] == ['12', '14', '15', '16'] and any('16' in c and 'nhiều thôn' in c for c in bang[0]['ghi_chu'])
    id_cu = {t.ten: t.id for t in phien.query(M.Hamlet)}

    # tên thôn cũ trong địa chỉ: phải khai Địa chỉ 2 cấp của xã trước
    co_ten_cu = [{'ten': 'An Đức', 'to_ban_do': ['12'], 'thon_cu': [{'ten': 'Đức Cũ', 'to': ['3']}], 'ten_cu': ['Đức Thượng']},
                 {'ten': 'Tam Kiệu Mới', 'to_ban_do': [], 'thon_cu': [], 'ten_cu': []}]
    r = luu(co_ten_cu)
    assert r.status_code == 422 and 'chưa khai Địa chỉ 2 cấp' in r.json()['loi']
    assert may_khach.put(f'{URL}/xa', headers=qt, json={'dia_ban': ma, 'ten': 'Quế Thử', 'ma_xa': '', 'cap_xa': 'Xã'}).status_code == 200
    # đổi tên Tam Kiệu, bỏ Chợ Sa, thêm thôn cũ + tên cũ cho An Đức
    assert luu(co_ten_cu).json()['thon'] == ['An Đức', 'Tam Kiệu Mới']
    phien.expire_all()
    thon = {t.ten: t for t in phien.query(M.Hamlet)}
    assert set(thon) == {'An Đức', 'Tam Kiệu Mới'} and thon['An Đức'].id == id_cu['An Đức']       # thôn giữ tên thì giữ bản ghi
    assert thon['An Đức'].to_ban_do == ['12'] and thon['An Đức'].thon_cu == {'Đức Cũ': ['3']} and thon['Tam Kiệu Mới'].thu_tu == 1
    db = phien.query(M.Locality).filter_by(ma=ma).one()
    assert db.cau_hinh['dia_chi_2_cap']['thon_doi'] == {'Đức Thượng': 'An Đức'}
    assert sorted(n.truoc['ten'] for n in phien.query(M.AuditLog).filter_by(doi_tuong='thon', hanh_dong='xoa')) == ['Chợ Sa', 'Tam Kiệu']
    d = may_khach.get(f'{URL}/thon-moi-xa', headers=qt).json()['xa'][0]
    assert d['co_dia_chi'] is True and d['dong'][0]['ten_cu'] == ['Đức Thượng'] and d['dong'][0]['thon_cu'] == [{'ten': 'Đức Cũ', 'to': ['3']}]
    # app đọc thôn qua tuyến sẵn có thấy đúng bảng mới
    assert [t['ten'] for t in may_khach.get(f'/api/v1/dia-ban/{db.id}/thon', headers=qt).json()] == ['An Đức', 'Tam Kiệu Mới']


def test_thon_goi_y_va_canh_bao_theo_ho_so_quet(may_khach, qt, phien):
    ma = _tao_xa(may_khach, qt)
    db = phien.query(M.Locality).filter_by(ma=ma).one()
    tep = M.FileRecord(sha256='a' * 64, co=3)
    phien.add(tep)
    phien.flush()
    phien.add_all([M.ScannedDossier(dia_ban_id=db.id, loai='gcn', don_vi=dv, duong=duong, tep_id=tep.id)
                   for dv, duong in (('Liên Phong', 'AB 1/AB 1 - GCN.pdf'), ('Liên Phong', 'AB 1/AB 1 - CCCD.pdf'), ('Liên Phong', 'AB 2/AB 2 - GCN.pdf'),
                                     ('An Đức', 'AC 1/AC 1 - GCN.pdf'))])
    phien.commit()
    assert may_khach.put(f'{URL}/thon', headers=qt, json={'dong': _thon('An Đức'), 'them': [], 'dia_ban': ma}).status_code == 200
    d = may_khach.get(f'{URL}/thon-moi-xa', headers=qt).json()['xa'][0]
    assert d['goi_y'] == ['Liên Phong'] and d['dong'][0]['so_ho_so'] == 1
    assert may_khach.put(f'{URL}/thon', headers=qt, json={'dong': _thon('An Đức'), 'them': ['Thôn Lạ'], 'dia_ban': ma}).status_code == 422
    assert may_khach.put(f'{URL}/thon', headers=qt, json={'dong': _thon('An Đức'), 'them': ['Liên Phong'], 'dia_ban': ma}).json()['thon'] == ['An Đức', 'Liên Phong']
    k = may_khach.post(f'{URL}/thon/kiem', headers=qt, json={'dong': _thon('An Đức'), 'them': [], 'dia_ban': ma}).json()
    assert k['loi'] == [] and any('Liên Phong' in c and '2 hồ sơ' in c for c in k['canh_bao'])       # bỏ thôn đã có hồ sơ: chỉ cảnh báo
    tq = may_khach.get(f'{URL}/tong-quan', headers=qt).json()['ds'][0]
    assert (tq['so_thon'], tq['so_ho_so'], tq['so_phien'], tq['so_to']) == (2, 3, 0, 0)


def test_bang_to_va_quy_doi_to(may_khach, qt, phien):
    ma = _tao_xa(may_khach, qt)
    q = {'dia_ban': ma}
    r = may_khach.put(f'{URL}/to', headers=qt, params=q, json={'dong': [{'to': '5', 'thon': ['An Đức']}]})
    assert r.status_code == 422 and 'chưa có thôn nào' in r.json()['loi']
    may_khach.put(f'{URL}/thon', headers=qt, json={'dong': _thon('An Đức', 'Chợ Sa', **{'An Đức': ['1', '2']}), 'them': [], 'dia_ban': ma})
    b = may_khach.get(f'{URL}/to', headers=qt, params=q).json()
    assert b['thon'] == ['An Đức', 'Chợ Sa'] and [(d['to'], d['thon']) for d in b['dong']] == [('1', ['An Đức']), ('2', ['An Đức'])]
    r = may_khach.put(f'{URL}/to', headers=qt, params=q, json={'dong': [{'to': '2', 'thon': ['Thôn Lạ']}]})
    assert r.status_code == 422 and r.json()['loi_dong']
    b = may_khach.put(f'{URL}/to', headers=qt, params=q, json={'dong': [{'to': '2', 'thon': ['An Đức', 'chợ sa']}, {'to': '130-131', 'thon': ['Chợ Sa']}]}).json()
    assert [(d['to'], d['thon']) for d in b['dong']] == [('2', ['An Đức', 'Chợ Sa']), ('130', ['Chợ Sa']), ('131', ['Chợ Sa'])]
    phien.expire_all()
    assert {t.ten: t.to_ban_do for t in phien.query(M.Hamlet)} == {'An Đức': ['2'], 'Chợ Sa': ['2', '130', '131']}
    assert may_khach.get(f'{URL}/to', headers=qt, params={'dia_ban': 'x/khong_co'}).status_code == 404

    # quy đổi tờ: chưa khai → lưu bảng theo xã cũ → tính thử → cột "tờ trên GCN cũ" của bảng tờ → bỏ khai báo
    assert may_khach.get(f'{URL}/quy-doi-to', headers=qt, params=q).json() == {'bang': {}, 'nguon': '', 'thon': ['An Đức', 'Chợ Sa']}
    bang = {'xa_cu': [{'ten': 'Quế Thử', 'to_tu': 1, 'to_den': 129, 'cong': 0}, {'ten': 'Vũ Xá', 'to_tu': 1, 'to_den': 47, 'cong': 129}]}
    r = may_khach.put(f'{URL}/quy-doi-to', headers=qt, params=q, json={'bang': {'xa_cu': [{'ten': '', 'to_tu': 1, 'to_den': 2, 'cong': 1}]}})
    assert r.status_code == 422 and r.json()['truong'] == 'bang'
    r = may_khach.put(f'{URL}/quy-doi-to', headers=qt, params=q, json={'bang': bang})
    assert r.status_code == 200 and r.json()['nguon'] == 'file' and [x['ten'] for x in r.json()['bang']['xa_cu']] == ['Quế Thử', 'Vũ Xá']
    assert may_khach.post(f'{URL}/quy-doi-to/thu', headers=qt, params=q, json={'to': '2', 'xa_cu': 'Vũ Xá'}).json()['to'] == '131'
    assert may_khach.post(f'{URL}/quy-doi-to/thu', headers=qt, params=q, json={'to': 'ab', 'xa_cu': ''}).status_code == 422
    b = may_khach.get(f'{URL}/to', headers=qt, params=q).json()
    assert next(d for d in b['dong'] if d['to'] == '131')['tu'] == ['Vũ Xá 2']
    tq = may_khach.get(f'{URL}/tong-quan', headers=qt).json()['ds'][0]
    assert tq['quy_doi_to'] is True and tq['so_to'] == 3
    assert may_khach.put(f'{URL}/quy-doi-to', headers=qt, params=q, json={'bang': None}).json()['nguon'] == ''
    phien.expire_all()
    assert 'quy_doi_to' not in phien.query(M.Locality).filter_by(ma=ma).one().cau_hinh


def test_cat_xa_mem_va_dua_lai(may_khach, qt, vao, phien):
    """Nút Cất của mục Xã / phường (18/11/2026): cất mềm — địa bàn rời mọi danh sách (Quản trị, ô Địa bàn, /toi, Tiến độ), dữ liệu giữ
    nguyên, nhật ký; đang có việc mở → 423; Thêm xã / phường cùng tên thì đưa lại."""
    ma = _tao_xa(may_khach, qt)
    db = phien.query(M.Locality).filter_by(ma=ma).one()
    may_khach.put(f'{URL}/thon', headers=qt, json={'dong': _thon('An Đức'), 'them': [], 'dia_ban': ma})
    nv = vao('nv@gmail.com', quyen={db.id: 'sua'})
    assert may_khach.post(f'{URL}/cat', headers=nv, json={'dia_ban': ma}).status_code == 403
    assert may_khach.post(f'{URL}/cat', headers=qt, json={'dia_ban': 'x/khong_co'}).status_code == 404
    v = M.Job(dia_ban_id=db.id, loai='bao_cao', tham_so={})
    phien.add(v)
    phien.commit()
    r = may_khach.post(f'{URL}/cat', headers=qt, json={'dia_ban': ma})
    assert r.status_code == 423 and 'đang có việc' in r.json()['loi']
    v.trang_thai = 'huy'
    phien.commit()
    r = may_khach.post(f'{URL}/cat', headers=qt, json={'dia_ban': ma})
    assert r.status_code == 200 and r.json() == {'dia_ban': ma}
    assert may_khach.post(f'{URL}/cat', headers=qt, json={'dia_ban': ma}).status_code == 404       # đã cất
    assert may_khach.get(f'{URL}/tong-quan', headers=qt).json()['ds'] == []
    assert may_khach.get(f'{URL}/thon-moi-xa', headers=qt).json()['xa'] == []
    assert may_khach.get('/api/v1/dia-ban', headers=qt).json() == [] and may_khach.get('/api/v1/dia-ban', headers=nv).json() == []
    assert may_khach.get('/api/v1/toi', headers=nv).json()['quyen'] == []
    assert may_khach.get('/api/v1/tien-do/tong-quan', headers=qt).json()['dong'] == []
    phien.expire_all()
    db = phien.query(M.Locality).filter_by(ma=ma).one()
    assert db.cat_luc is not None and [t.ten for t in phien.query(M.Hamlet).filter_by(dia_ban_id=db.id)] == ['An Đức']
    assert phien.query(M.AuditLog).filter_by(doi_tuong='dia_ban', hanh_dong='cat', dia_ban_id=db.id).count() == 1
    # Thêm xã / phường cùng tên: hộp báo đã cất, nút Đưa lại → địa bàn trở lại như lúc cất
    k = may_khach.post(f'{URL}/kiem-ten', headers=qt, json={'tinh_ma': 'thu_nghiem', 'phuong': 'Quế Thử', 'ma_xa': ''}).json()
    assert (k['da_co'], k['da_cat'], k['nut']) == (True, True, 'Đưa lại') and 'đã cất' in k['chu_thich']
    assert may_khach.post(f'{URL}/tao', headers=qt, json={'tinh_ma': 'thu_nghiem', 'phuong': 'Quế Thử', 'ma_xa': ''}).json()['dia_ban'] == ma
    assert [d['ma'] for d in may_khach.get('/api/v1/dia-ban', headers=nv).json()] == [ma]
    assert may_khach.get(f'{URL}/tong-quan', headers=qt).json()['ds'][0]['so_thon'] == 1
    assert phien.query(M.AuditLog).filter_by(doi_tuong='dia_ban', hanh_dong='dua_lai', dia_ban_id=db.id).count() == 1


def test_phuong_cau_ghi_tdp(may_khach, qt, phien):
    """Phường có tổ dân phố (28/11/2026): câu của mục Tờ bản đồ / kiểm bảng thôn ghi TDP; xã giữ thôn (các test trên)."""
    ma = _tao_xa(may_khach, qt)
    r = may_khach.put(f'{URL}/xa', headers=qt, json={'dia_ban': ma, 'ten': 'Quế Thử', 'ma_xa': '', 'cap_xa': 'Phường', 'xa_cu': []})
    assert r.status_code == 200, r.text
    q = {'dia_ban': ma}
    r = may_khach.put(f'{URL}/to', headers=qt, params=q, json={'dong': [{'to': '5', 'thon': ['An Đức']}]})
    assert r.json()['loi'] == 'Địa bàn chưa có TDP nào — khai danh sách TDP ở mục Thôn / TDP rồi mới gán tờ.'
    may_khach.put(f'{URL}/thon', headers=qt, json={'dong': _thon('An Đức', 'Chợ Sa', **{'An Đức': ['1'], 'Chợ Sa': ['1']}), 'them': [], 'dia_ban': ma})
    r = may_khach.put(f'{URL}/to', headers=qt, params=q, json={'dong': [{'to': '2', 'thon': ['Thôn Lạ']}]})
    assert r.json()['loi_dong'] == ['Tờ 2: không có TDP "Thôn Lạ" trong danh sách TDP']
    k = may_khach.post(f'{URL}/thon/kiem', headers=qt, json={'dong': _thon('An Đức', 'Chợ Sa', **{'An Đức': ['1'], 'Chợ Sa': ['1']}),
                                                            'them': [], 'dia_ban': ma}).json()
    assert k['ghi_chu'] == ['1 tờ gán cho nhiều TDP (thửa của tờ tính cho mọi TDP có tờ đó): 1 (An Đức, Chợ Sa)']
    x = next(x for x in may_khach.get(f'{URL}/thon-moi-xa', headers=qt).json()['xa'] if x['ma'] == ma)
    assert x['cap_xa'] == 'Phường' and x['ghi_chu'][0].startswith('1 tờ gán cho nhiều TDP')
