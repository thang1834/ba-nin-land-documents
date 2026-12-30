"""Danh tính + quyền của máy chủ trung tâm (GĐ1, PR 2): đăng nhập bằng ID token Google (giả), phiên, thiết bị, khóa người, quyền địa
bàn, chặn app cũ, quản trị người dùng, nhật ký, lệnh tạo admin đầu tiên."""

import dataclasses

import pytest
from sqlalchemy import select, text

from trung_tam import mo_hinh as M
from trung_tam import xac_thuc
from trung_tam.loi import ApiError
from trung_tam.quan_tri import add_user

TB = {'ten': 'Máy văn phòng', 'loai': 'windows'}
KIEM_GOOGLE_THAT = xac_thuc.check_google          # trước khi fixture google_gia thay


@pytest.fixture(autouse=True)
def google_gia(gia_lap):
    """ID token giả 'gia-ten:<email>' → claims đã xác minh, kèm tên; 'chua-xac-minh:<email>' → email chưa xác minh; còn lại → token sai
    (gia_lap.py)."""


def _nguoi(phien, email, vai='nhan_vien', **kw):
    nd = M.User(email=email, vai=vai, **kw)
    phien.add(nd)
    phien.flush()
    return nd


def _dang_nhap(kh, email, tb=None, **kw):
    r = kh.post('/api/v1/dang-nhap/google', json={'id_token': f'gia-ten:{email}', 'thiet_bi': tb or TB, **kw})
    assert r.status_code == 200, r.text
    return r.json()


def _h(dn):
    return {'Authorization': f'Bearer {dn["phien"]}'}


@pytest.fixture
def admin(phien, may_khach):
    _nguoi(phien, 'admin@gmail.com', 'admin')
    phien.commit()
    return _h(_dang_nhap(may_khach, 'admin@gmail.com'))


# ---------------------------------------------------------------------------------------------------------------- đăng nhập
def test_dang_nhap_cap_phien_chi_luu_bam(phien, may_khach):
    _nguoi(phien, 'a@gmail.com')
    phien.commit()
    dn = _dang_nhap(may_khach, 'A@Gmail.com')
    assert dn['nguoi']['email'] == 'a@gmail.com' and dn['nguoi']['ho_ten'] == 'Tên Google' and len(dn['phien']) >= 40
    pdn = phien.execute(select(M.LoginSession)).scalar_one()
    assert pdn.bam == xac_thuc.hash_token(dn['phien']) and dn['phien'] not in pdn.bam
    toi = may_khach.get('/api/v1/toi', headers=_h(dn)).json()
    assert toi['nguoi']['email'] == 'a@gmail.com' and toi['thiet_bi']['ten'] == 'Máy văn phòng' and toi['quyen'] == []


@pytest.mark.parametrize('token, ma', [('gia-ten:la@gmail.com', 'chua_duoc_cap'), ('chua-xac-minh:a@gmail.com', 'token_sai'),
                                       ('rac-rac-rac-rac', 'token_sai')])
def test_dang_nhap_bi_tu_choi(phien, may_khach, token, ma):
    _nguoi(phien, 'a@gmail.com')
    phien.commit()
    r = may_khach.post('/api/v1/dang-nhap/google', json={'id_token': token, 'thiet_bi': TB})
    assert r.json()['ma'] == ma and r.status_code == (403 if ma == 'chua_duoc_cap' else 401)


def test_nguoi_bi_khoa_khong_dang_nhap_va_mat_phien_ngay(phien, may_khach):
    nd = _nguoi(phien, 'a@gmail.com')
    phien.commit()
    dn = _dang_nhap(may_khach, 'a@gmail.com')
    nd.khoa = True
    phien.commit()
    assert may_khach.get('/api/v1/toi', headers=_h(dn)).json()['ma'] == 'chua_duoc_cap'
    r = may_khach.post('/api/v1/dang-nhap/google', json={'id_token': 'gia-ten:a@gmail.com', 'thiet_bi': TB})
    assert r.status_code == 403 and r.json()['ma'] == 'chua_duoc_cap'


@pytest.mark.parametrize('h', [{}, {'Authorization': 'Bearer sai-hoan-toan'}, {'Authorization': 'Basic abc'}])
def test_khong_co_phien_hop_le_la_401(may_khach, h):
    r = may_khach.get('/api/v1/toi', headers=h)
    assert r.status_code == 401 and r.json()['ma'] == 'chua_dang_nhap'


def test_dang_xuat_va_het_han(phien, may_khach):
    _nguoi(phien, 'a@gmail.com')
    phien.commit()
    dn1, dn2 = _dang_nhap(may_khach, 'a@gmail.com'), _dang_nhap(may_khach, 'a@gmail.com')
    assert may_khach.post('/api/v1/dang-xuat', headers=_h(dn1)).status_code == 200
    assert may_khach.get('/api/v1/toi', headers=_h(dn1)).status_code == 401
    assert may_khach.get('/api/v1/toi', headers=_h(dn2)).status_code == 200
    phien.execute(text("UPDATE phien_dang_nhap SET het_han_luc = now() - interval '1 second'"))
    phien.commit()
    assert may_khach.get('/api/v1/toi', headers=_h(dn2)).status_code == 401


def test_dung_lai_thiet_bi_cu_chi_khi_cua_minh_va_chua_thu_hoi(phien, may_khach):
    _nguoi(phien, 'a@gmail.com')
    _nguoi(phien, 'b@gmail.com')
    phien.commit()
    a = _dang_nhap(may_khach, 'a@gmail.com')
    assert _dang_nhap(may_khach, 'a@gmail.com', thiet_bi_id=a['thiet_bi_id'])['thiet_bi_id'] == a['thiet_bi_id']
    assert _dang_nhap(may_khach, 'b@gmail.com', thiet_bi_id=a['thiet_bi_id'])['thiet_bi_id'] != a['thiet_bi_id']


def test_kiem_google_that_chua_cau_hinh_client_bao_ro():
    """Máy chủ chưa có client ID nào (không biến môi trường, không .secrets/google_client.json) → 503 câu rõ, không gọi Google."""
    with pytest.raises(ApiError) as loi:
        KIEM_GOOGLE_THAT('bat-ky', ())
    assert loi.value.status == 503 and loi.value.code == 'chua_cau_hinh'


# ---------------------------------------------------------------------------------------------------------------- thiết bị, bản app
def test_thu_hoi_thiet_bi_co_hieu_luc_ngay(phien, may_khach, admin):
    _nguoi(phien, 'a@gmail.com')
    phien.commit()
    may_tinh = _dang_nhap(may_khach, 'a@gmail.com')
    dien_thoai = _dang_nhap(may_khach, 'a@gmail.com', tb={'ten': 'Điện thoại', 'loai': 'android'})
    r = may_khach.post(f'/api/v1/quan-tri/thiet-bi/{dien_thoai["thiet_bi_id"]}/thu-hoi', headers=admin)
    assert r.status_code == 200 and r.json()['thu_hoi_luc']
    assert may_khach.get('/api/v1/toi', headers=_h(dien_thoai)).status_code == 401
    toi = may_khach.get('/api/v1/toi', headers=_h(may_tinh)).json()
    assert [tb['ten'] for tb in toi['cac_thiet_bi']] == ['Máy văn phòng']


def test_app_cu_bi_chan_426(phien, may_khach, app_thu):
    _nguoi(phien, 'a@gmail.com')
    phien.commit()
    dn = _dang_nhap(may_khach, 'a@gmail.com')
    app_thu.state.config = dataclasses.replace(app_thu.state.config, min_app_version=5)
    for h in ({'X-BaNin-Ban': '4'}, {'X-BaNin-Ban': 'abc'}, {'X-BaNin-Ban': ''}):
        r = may_khach.get('/api/v1/toi', headers={**_h(dn), **h})
        assert r.status_code == 426 and r.json() == {**r.json(), 'ma': 'can_cap_nhat', 'ban_toi_thieu': 5}
    assert may_khach.get('/api/v1/toi', headers={**_h(dn), 'X-BaNin-Ban': '5'}).status_code == 200
    # không gửi mã bản (day_len, máy thợ, điện thoại) thì không chặn — chỉ app gửi mã cũ mới bị chặn
    assert may_khach.get('/api/v1/toi', headers=_h(dn)).status_code == 200
    r = may_khach.post('/api/v1/dang-nhap/google', json={'id_token': 'gia-ten:a@gmail.com', 'thiet_bi': TB}, headers={'X-BaNin-Ban': '4'})
    assert r.status_code == 426
    assert may_khach.get('/api/v1/suc-khoe').status_code == 200          # kiểm sức khỏe không cần bản app
    assert phien.execute(select(M.Device.ban_app)).scalar() in (None, 5)


# ---------------------------------------------------------------------------------------------------------------- quản trị người dùng
def test_chi_admin_vao_quan_tri(phien, may_khach):
    _nguoi(phien, 'a@gmail.com')
    phien.commit()
    r = may_khach.get('/api/v1/quan-tri/nguoi-dung', headers=_h(_dang_nhap(may_khach, 'a@gmail.com')))
    assert r.status_code == 403 and r.json()['ma'] == 'khong_du_quyen'


def test_them_nguoi_chu_thuong_va_khong_trung(may_khach, admin):
    r = may_khach.post('/api/v1/quan-tri/nguoi-dung', headers=admin, json={'email': ' Moi@Gmail.com ', 'ho_ten': 'Người Mới'})
    assert r.status_code == 422                                             # khoảng trắng ngoài email: sai mẫu
    r = may_khach.post('/api/v1/quan-tri/nguoi-dung', headers=admin, json={'email': 'Moi@Gmail.com', 'ho_ten': 'Người Mới'})
    assert r.status_code == 201 and r.json()['email'] == 'moi@gmail.com' and r.json()['vai'] == 'nhan_vien'
    r = may_khach.post('/api/v1/quan-tri/nguoi-dung', headers=admin, json={'email': 'moi@gmail.com'})
    assert r.status_code == 409 and r.json()['ma'] == 'da_co'
    assert [n['email'] for n in may_khach.get('/api/v1/quan-tri/nguoi-dung', headers=admin).json()] == ['admin@gmail.com',
                                                                                                         'moi@gmail.com']


def test_sua_nguoi_khoa_lac_quan_409(phien, may_khach, admin):
    nd = _nguoi(phien, 'a@gmail.com')
    phien.commit()
    r1 = may_khach.patch(f'/api/v1/quan-tri/nguoi-dung/{nd.id}', headers=admin, json={'phien_ban': 1, 'ho_ten': 'Tên A'})
    assert r1.status_code == 200 and r1.json()['phien_ban'] == 2
    r2 = may_khach.patch(f'/api/v1/quan-tri/nguoi-dung/{nd.id}', headers=admin, json={'phien_ban': 1, 'vai': 'admin'})
    assert r2.status_code == 409 and r2.json()['ma'] == 'du_lieu_doi' and r2.json()['hien_tai']['ho_ten'] == 'Tên A'
    assert may_khach.patch('/api/v1/quan-tri/nguoi-dung/999999', headers=admin, json={'phien_ban': 1}).status_code == 404


def test_admin_khong_tu_khoa_minh(phien, may_khach, admin):
    toi = phien.execute(select(M.User).where(M.User.email == 'admin@gmail.com')).scalar_one()
    for thay in ({'khoa': True}, {'vai': 'nhan_vien'}):
        r = may_khach.patch(f'/api/v1/quan-tri/nguoi-dung/{toi.id}', headers=admin, json={'phien_ban': toi.phien_ban, **thay})
        assert r.status_code == 422


def test_quyen_dia_ban_cap_bo_va_kiem(phien, may_khach, admin):
    nd = _nguoi(phien, 'a@gmail.com')
    db = M.Locality(ma='bac_ninh/cam_ly', ten_tinh='Bắc Ninh', ten_xa='Cẩm Lý')
    phien.add(db)
    phien.commit()
    duong = f'/api/v1/quan-tri/nguoi-dung/{nd.id}/quyen/bac_ninh/cam_ly'
    assert may_khach.put(duong, headers=admin, json={'vai': 'xem'}).json() == {'nguoi_dung_id': nd.id, 'dia_ban': 'bac_ninh/cam_ly',
                                                                                'vai': 'xem'}
    dn = _dang_nhap(may_khach, 'a@gmail.com')
    assert may_khach.get('/api/v1/toi', headers=_h(dn)).json()['quyen'] == [{'dia_ban': 'bac_ninh/cam_ly', 'ten_xa': 'Cẩm Lý',
                                                                            'vai': 'xem'}]
    ai = xac_thuc.CurrentUser(nd, phien.execute(select(M.Device)).scalars().first(), 0)
    xac_thuc.check_permission(phien, ai, db.id, 'xem')
    with pytest.raises(ApiError) as loi:
        xac_thuc.check_permission(phien, ai, db.id, 'sua')
    assert loi.value.status == 403
    assert may_khach.put(duong, headers=admin, json={'vai': 'sua'}).status_code == 200
    xac_thuc.check_permission(phien, ai, db.id, 'sua')
    assert may_khach.delete(duong, headers=admin).status_code == 200
    with pytest.raises(ApiError):
        xac_thuc.check_permission(phien, ai, db.id, 'xem')
    assert may_khach.delete(duong, headers=admin).status_code == 404
    assert may_khach.put(f'/api/v1/quan-tri/nguoi-dung/{nd.id}/quyen/khong/co', headers=admin, json={'vai': 'xem'}).status_code == 404


def test_nhat_ky_ghi_dang_nhap_va_viec_quan_tri(phien, may_khach, admin):
    nd = _nguoi(phien, 'a@gmail.com')
    phien.commit()
    may_khach.patch(f'/api/v1/quan-tri/nguoi-dung/{nd.id}', headers=admin, json={'phien_ban': 1, 'vai': 'admin'})
    dong = phien.execute(select(M.AuditLog).order_by(M.AuditLog.id)).scalars().all()
    assert [(d.hanh_dong, d.doi_tuong) for d in dong] == [('dang_nhap', 'thiet_bi'), ('sua', 'nguoi_dung')]
    assert dong[1].truoc['vai'] == 'nhan_vien' and dong[1].sau['vai'] == 'admin' and dong[1].nguoi_dung_id is not None
    assert all('bam' not in (d.sau or {}) for d in dong)


def test_dang_nhap_hong_ghi_nhat_ky(phien, may_khach, admin):
    """Token sai, Gmail chưa được cấp, người bị khóa, mã ghép sai → một dòng dang_nhap_hong kèm IP (phiên riêng: giao dịch của yêu cầu bị
    bỏ). Email chỉ ghi khi token đã xác minh; lượt bị 429 không ghi."""
    _nguoi(phien, 'khoa@gmail.com', khoa=True)
    phien.commit()
    ip = {'X-Forwarded-For': '203.0.113.50'}

    def thu(token):
        return may_khach.post('/api/v1/dang-nhap/google', json={'id_token': token, 'thiet_bi': TB}, headers=ip)
    ma = [thu(t).json()['ma'] for t in ('gia-ten:La@gmail.com', 'chua-xac-minh:a@gmail.com', 'token-hong-hong', 'gia-ten:khoa@gmail.com')]
    assert ma == ['chua_duoc_cap', 'token_sai', 'token_sai', 'chua_duoc_cap']
    r = may_khach.post('/api/v1/dang-nhap/ma-ghep', json={'ma': 'x' * 30, 'thiet_bi': TB}, headers=ip)
    assert r.status_code == 401
    phien.expire_all()

    def hong():
        return phien.execute(select(M.AuditLog).where(M.AuditLog.hanh_dong == 'dang_nhap_hong').order_by(M.AuditLog.id)).scalars().all()
    nk = hong()
    assert [(n.email, n.sau['cach'], n.sau['ly_do']) for n in nk] == [
        ('la@gmail.com', 'google', 'chua_duoc_cap'), (None, 'google', 'token_sai'), (None, 'google', 'token_sai'),
        ('khoa@gmail.com', 'google', 'chua_duoc_cap'), (None, 'ma_ghep', 'token_sai')]
    assert all(n.sau['ip'] in ('testclient', '203.0.113.50') and n.sau['loai'] == 'windows' and n.nguoi_dung_id is None and n.ma is None for n in nk)
    assert not any('token-hong' in str(n.sau) or 'a@gmail.com' in str(n.sau) for n in nk)
    for _ in range(12):
        r = thu('token-hong-hong')
    assert r.status_code == 429
    so = len(hong())
    assert thu('token-hong-hong').status_code == 429 and len(hong()) == so


# ---------------------------------------------------------------------------------------------------------------- lệnh quản trị
def test_lenh_them_admin_dau_tien(phien):
    nd, da_co = add_user(phien, ' Sep@Gmail.com ', 'Sếp', 'admin')
    assert not da_co and nd.email == 'sep@gmail.com' and nd.vai == 'admin'
    nd.khoa = True
    phien.flush()
    nd2, da_co = add_user(phien, 'sep@gmail.com', role='admin')
    assert da_co and nd2.id == nd.id and not nd2.khoa and nd2.ho_ten == 'Sếp' and nd2.phien_ban == 2
    nk = phien.execute(select(M.AuditLog).order_by(M.AuditLog.id)).scalars().all()
    assert [d.hanh_dong for d in nk] == ['them', 'sua'] and nk[0].nguoi_dung_id is None
    with pytest.raises(SystemExit):
        add_user(phien, 'x@gmail.com', role='sep')


# ---------------------------------------------------------------------------------------------------------------- lệnh máy chủ
def test_lenh_quyen_khoa_va_thu_hoi_thiet_bi_co_hieu_luc_ngay(phien, may_khach, admin):
    """Lệnh quản trị trên máy chủ (docs/quan-tri-may-chu.md mục 2): quyền địa bàn, khóa người, thu hồi thiết bị — như tuyến admin."""
    from trung_tam import quan_tri as QT
    db = M.Locality(ma='tinh_thu/xa_thu', ten_tinh='Tỉnh', ten_xa='Xã')
    phien.add(db)
    _nguoi(phien, 'nv@gmail.com')
    phien.commit()
    h = _h(_dang_nhap(may_khach, 'nv@gmail.com'))
    assert may_khach.get(f'/api/v1/dia-ban/{db.id}/thon', headers=h).status_code == 403
    assert 'quyền xem' in QT.set_permission(phien, 'NV@gmail.com', 'tinh_thu/xa_thu', 'xem')
    phien.commit()
    assert may_khach.get(f'/api/v1/dia-ban/{db.id}/thon', headers=h).status_code == 200
    assert 'Đã bỏ' in QT.set_permission(phien, 'nv@gmail.com', 'tinh_thu/xa_thu', 'bo')
    phien.commit()
    assert may_khach.get(f'/api/v1/dia-ban/{db.id}/thon', headers=h).status_code == 403
    with pytest.raises(SystemExit):
        QT.set_permission(phien, 'khong@gmail.com', 'tinh_thu/xa_thu', 'xem')

    (tb, email), = [x for x in QT.device_list(phien) if x[1] == 'nv@gmail.com']
    assert 'Đã thu hồi' in QT.revoke_device(phien, tb.id)
    phien.commit()
    assert may_khach.get('/api/v1/toi', headers=h).status_code == 401
    assert not [x for x in QT.device_list(phien) if x[1] == 'nv@gmail.com']
    assert [x for x in QT.device_list(phien, 'nv@gmail.com', case_already_revoke=True)]

    h2 = _h(_dang_nhap(may_khach, 'nv@gmail.com'))
    assert 'Đã khóa' in QT.lock_user(phien, 'nv@gmail.com')
    phien.commit()
    assert may_khach.get('/api/v1/toi', headers=h2).status_code == 403            # người bị khóa: chua_duoc_cap
    with pytest.raises(SystemExit, match='admin cuối cùng'):
        QT.lock_user(phien, 'admin@gmail.com')
    hanh_dong = [n.hanh_dong for n in phien.execute(select(M.AuditLog).where(M.AuditLog.nguoi_dung_id.is_(None))).scalars()]
    assert {'cap_quyen', 'bo_quyen', 'thu_hoi', 'sua'} <= set(hanh_dong)
