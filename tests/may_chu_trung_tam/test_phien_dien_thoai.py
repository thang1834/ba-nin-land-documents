"""Phiên điện thoại (BM-5 của docs/ke-hoach-cai-thien.md, trung_tam/xac_thuc.py): phiên đăng nhập bằng mã ghép chỉ gọi được nhóm tuyến
chụp / gửi / ký (TUYEN_CUA_DIEN_THOAI) — tuyến khác 403 khong_du_quyen, kể cả mã do quản trị viên tạo; hạn 72 giờ tính từ lần dùng cuối,
không quá trần 30 ngày; quyền theo mục đích của mã người tạo chọn, không theo loại thiết bị máy khai — mã cài máy thợ (chỉ quản trị viên
tạo) cho phiên của bộ cài banin-cai, chỉ gọi được TUYEN_CUA_CAI_MAY_THO; không đường nào cho phiên đầy đủ. Bảng tuyến của cửa Rust
(rust/crates/may_chu/src/xac_thuc.rs) chép đúng bảng Python và không khớp nhầm tuyến khác. Dữ liệu giả."""

import re
from datetime import timedelta
from pathlib import Path

import pytest
from sqlalchemy import select, text

from trung_tam import mo_hinh as M
from trung_tam import xac_thuc
from trung_tam import tiep_nhan as TN
from trung_tam.routers.quan_tri_nguoi import INSTALLER_REVOKE_MESSAGE
from trung_tam.routers.tiep_nhan import CAU_HO_SO_DIEN_THOAI
from trung_tam.xac_thuc import CAU_CAI_MAY_THO, CAU_DIEN_THOAI, TUYEN_CUA_CAI_MAY_THO, TUYEN_CUA_DIEN_THOAI

from .test_ma_tran_phan_quyen import BANG

XT_RS = Path(__file__).resolve().parents[2] / 'rust' / 'crates' / 'may_chu' / 'src' / 'xac_thuc.rs'


def _mau(duong):
    return re.sub(r'\{[^}]*\}', '{}', duong)


def _bang_rust(ten='TUYEN_CUA_DIEN_THOAI'):
    chu = XT_RS.read_text('utf-8')
    khoi = re.search(rf'const {ten}: &\[\(Method, &str\)\] = &\[(.*?)\];', chu, re.S)
    assert khoi, 'mẫu đọc bảng tuyến điện thoại của cửa Rust không còn khớp'
    return re.findall(r'\(Method::(\w+),\s*"([^"]+)"\)', khoi.group(1))


def _khop_rust(mau, duong):
    """Chép xac_thuc.rs khop_mau: `{}` là một đoạn bất kỳ không rỗng."""
    a, b = mau.split('/'), duong.split('/')
    return len(a) == len(b) and all(m == x or (m == '{}' and x) for m, x in zip(a, b))


# ------------------------------------------------------------------------------------------------------------ bảng tuyến
def test_bang_tuyen_dien_thoai_khop_cua_rust_va_ton_tai():
    rs = _bang_rust()
    assert len(rs) == len(set(rs)) == len(TUYEN_CUA_DIEN_THOAI) == 34
    assert set(rs) == {(pt, _mau(d)) for pt, d in TUYEN_CUA_DIEN_THOAI}
    assert {(pt, d) for pt, d in TUYEN_CUA_DIEN_THOAI} <= {tuple(k.split(' ', 1)) for k in BANG}, 'tuyến điện thoại không còn trong app'
    # không tuyến nào của điện thoại chạm quản trị / mã ghép / máy thợ / nhập / sự kiện / tạo việc
    assert not [d for _, d in TUYEN_CUA_DIEN_THOAI if re.search(r'quan-tri|ma-ghep|nguoi-dung|thiet-bi|/tho/|/nhap/|su-kien|/viec|goi-ma|/toi', d)]
    chu = XT_RS.read_text('utf-8')
    assert f'const CAU_DIEN_THOAI: &str = "{CAU_DIEN_THOAI}";' in chu
    assert xac_thuc.HAN_PHIEN_DIEN_THOAI == timedelta(hours=72) and chu.count('CASE WHEN p.chi_dien_thoai THEN 72 ELSE $2 END') == 1
    assert chu.count('CASE WHEN chi_dien_thoai THEN 72 ELSE $2 END') == 2


def test_bang_tuyen_cai_may_tho_khop_cua_rust():
    """Phiên của mã cài máy thợ: đúng ba tuyến bộ cài gọi (rust/crates/tho/src/cai.rs — cấp khóa thợ, thu hồi thiết bị vừa cấp, đăng xuất)."""
    rs = _bang_rust('TUYEN_CUA_CAI_MAY_THO')
    assert set(TUYEN_CUA_CAI_MAY_THO) == {('POST', '/api/v1/quan-tri/may-tho'), ('POST', '/api/v1/quan-tri/thiet-bi/{id_}/thu-hoi'),
                                          ('POST', '/api/v1/dang-xuat')}
    assert len(rs) == len(set(rs)) == 3 and set(rs) == {(pt, _mau(d)) for pt, d in TUYEN_CUA_CAI_MAY_THO}
    assert set(TUYEN_CUA_CAI_MAY_THO) <= {tuple(k.split(' ', 1)) for k in BANG}
    assert f'const CAU_CAI_MAY_THO: &str = "{CAU_CAI_MAY_THO}";' in XT_RS.read_text('utf-8')
    # bộ cài gọi đúng các tuyến đó bằng phiên tạm
    cai = (XT_RS.parents[2] / 'tho' / 'src' / 'cai.rs').read_text('utf-8')
    assert '"/api/v1/quan-tri/may-tho"' in cai and '/api/v1/quan-tri/thiet-bi/{i}/thu-hoi' in cai and '"/api/v1/dang-xuat"' in cai


@pytest.mark.parametrize('ten, bang', [('TUYEN_CUA_DIEN_THOAI', TUYEN_CUA_DIEN_THOAI), ('TUYEN_CUA_CAI_MAY_THO', TUYEN_CUA_CAI_MAY_THO)])
def test_mau_rust_khong_khop_nham_tuyen_khac(ten, bang):
    """Cửa Rust so đường dẫn thật với mẫu `{}`, Python so mẫu tuyến FastAPI đã khớp: thay tham số của MỌI tuyến trong app bằng một giá trị
    thì mẫu Rust chỉ khớp đúng những tuyến có trong bảng Python."""
    rs = _bang_rust(ten)
    lech = []
    for khoa in BANG:
        pt, mau = khoa.split(' ', 1)
        for gt in ('1', 'abc'):
            duong = re.sub(r'\{[^}]*\}', gt, mau)
            if any(p == pt and _khop_rust(m, duong) for p, m in rs) != ((pt, mau) in bang):
                lech.append((khoa, duong))
    assert not lech, lech


# ------------------------------------------------------------------------------------------------------------ đăng nhập bằng mã ghép
@pytest.fixture
def db_thu(phien):
    db = M.DiaBan(ma='tinh_thu/xa_dt', ten_tinh='Tỉnh Thử', ten_xa='Xã Điện Thoại')
    phien.add(db)
    phien.flush()
    phien.add(M.Thon(dia_ban_id=db.id, ten='Thôn Một'))
    phien.commit()
    return db.id


def _ghep(may_khach, nguoi, loai='web', dia_ban_id=None, muc_dich=None):
    than = {'dia_ban_id': dia_ban_id, **({'muc_dich': muc_dich} if muc_dich else {})}
    ma = may_khach.post('/api/v1/ma-ghep', headers=nguoi, json=than).json()['ma']
    r = may_khach.post('/api/v1/dang-nhap/ma-ghep', json={'ma': ma, 'thiet_bi': {'ten': f'Điện thoại {loai}', 'loai': loai}})
    assert r.status_code == 200, r.text
    return {'Authorization': f'Bearer {r.json()["phien"]}'}, r.json()


def _pdn(phien, h):
    phien.expire_all()
    return phien.execute(select(M.PhienDangNhap).where(M.PhienDangNhap.bam == xac_thuc.bam(h['Authorization'].split(' ', 1)[1]))).scalar_one()


def _con_gio(phien, h):
    return phien.execute(text('SELECT extract(epoch FROM het_han_luc - now()) / 3600 FROM phien_dang_nhap WHERE id = :i'),
                         {'i': _pdn(phien, h).id}).scalar()


def _bi_chan(r):
    assert (r.status_code, r.json()['ma'], r.json()['loi']) == (403, 'khong_du_quyen', CAU_DIEN_THOAI), r.text[:300]


def test_phien_ma_ghep_chi_goi_duoc_tuyen_dien_thoai(phien, may_khach, vao, db_thu):
    nv = vao('nv@thu.vn', quyen={db_thu: 'sua'})
    for loai in ('web', 'android'):
        dt, tl = _ghep(may_khach, nv, loai, db_thu)
        assert tl['dia_ban_id'] == db_thu and 71.9 < _con_gio(phien, dt) <= 72 and _pdn(phien, dt).chi_dien_thoai
        assert may_khach.get('/api/v1/dia-ban', headers=dt).status_code == 200
        assert may_khach.get(f'/api/v1/dia-ban/{db_thu}/tiep-nhan', headers=dt, params={'cua_toi': 1}).status_code == 200
        r = may_khach.post(f'/api/v1/dia-ban/{db_thu}/tiep-nhan', headers=dt, json={'thon': 'Thôn Một'})
        assert r.status_code == 201, r.text
        for pt, duong, kw in (('GET', '/api/v1/toi', {}), ('POST', '/api/v1/ma-ghep', {'json': {}}), ('GET', '/api/v1/su-kien?mot_lan=1', {}),
                              ('GET', f'/api/v1/dia-ban/{db_thu}/viec', {}), ('POST', f'/api/v1/dia-ban/{db_thu}/tiep-nhan/chuyen', {'json': {}}),
                              ('GET', f'/api/v1/dia-ban/{db_thu}/don', {}), ('GET', '/api/v1/quan-tri/nguoi-dung', {})):
            _bi_chan(may_khach.request(pt, duong, headers=dt, **kw))
        assert may_khach.post('/api/v1/dang-xuat', headers=dt).status_code == 200
        assert may_khach.get('/api/v1/dia-ban', headers=dt).status_code == 401
    assert may_khach.get('/api/v1/toi', headers=nv).status_code == 200       # phiên Google của máy tính tạo mã không đổi


def _bi_chan_cai(r):
    assert (r.status_code, r.json()['ma'], r.json()['loi']) == (403, 'khong_du_quyen', CAU_CAI_MAY_THO), r.text[:300]


def test_ma_dien_thoai_cua_quan_tri_vien_khai_may_tinh_van_chi_la_dien_thoai(phien, may_khach, vao):
    """Loại thiết bị do máy khách tự khai: điện thoại (hay ai cầm mã ghép điện thoại của quản trị viên) khai `windows` / `mac` vẫn chỉ được
    nhóm tuyến điện thoại — không cấp được khóa thợ, không vào được quản trị."""
    admin = vao('qt@thu.vn', vai='admin')
    for loai in ('web', 'windows', 'mac', 'khac'):
        dt, _ = _ghep(may_khach, admin, loai)
        pdn = _pdn(phien, dt)
        assert pdn.chi_dien_thoai and not pdn.chi_cai_may_tho and 71.9 < _con_gio(phien, dt) <= 72, loai
        _bi_chan(may_khach.post('/api/v1/quan-tri/may-tho', headers=dt, json={'ten': 'Máy thợ'}))
        for duong in ('/api/v1/quan-tri/nguoi-dung', '/api/v1/quan-tri/may-tho', '/api/v1/quan-tri/thiet-bi', '/api/v1/toi'):
            _bi_chan(may_khach.get(duong, headers=dt))
    phien.expire_all()
    assert phien.execute(select(M.ThietBi).where(M.ThietBi.loai == 'tho')).scalars().all() == []


def test_ma_cai_may_tho_chi_quan_tri_vien_tao_chi_cap_khoa_tho(phien, may_khach, vao):
    """Mã cài máy thợ: chỉ quản trị viên tạo được; phiên của nó (máy khai loại gì cũng vậy) chỉ cấp khóa thợ / thu hồi / đăng xuất, hạn
    1 giờ không gia hạn; mục đích ghi vào nhật ký."""
    admin, nv = vao('qt@thu.vn', vai='admin'), vao('nv@thu.vn')
    r = may_khach.post('/api/v1/ma-ghep', headers=nv, json={'muc_dich': 'cai_may_tho'})
    assert (r.status_code, r.json()['ma']) == (403, 'khong_du_quyen'), r.text
    assert may_khach.post('/api/v1/ma-ghep', headers=admin, json={'muc_dich': 'quan_tri'}).status_code == 422
    assert may_khach.post('/api/v1/ma-ghep', headers=admin, json={'muc_dich': None}).status_code == 422
    cu = may_khach.post('/api/v1/quan-tri/may-tho', headers=admin, json={'ten': 'Máy thợ có sẵn'}).json()['thiet_bi']['id']
    may_qt = _pdn(phien, admin).thiet_bi_id
    for loai in ('windows', 'android', 'web'):
        cai, _ = _ghep(may_khach, admin, loai, muc_dich='cai_may_tho')
        pdn = _pdn(phien, cai)
        assert pdn.chi_cai_may_tho and not pdn.chi_dien_thoai and 0.9 < _con_gio(phien, cai) <= 1, loai
        r = may_khach.post('/api/v1/quan-tri/may-tho', headers=cai, json={'ten': f'Máy thợ {loai}'})
        assert r.status_code == 200, r.text
        # chỉ thu hồi được máy thợ chính phiên này vừa cấp: máy thợ có sẵn, máy của quản trị viên, chính thiết bị bộ cài → 403
        for khac in (cu, may_qt, pdn.thiet_bi_id):
            r2 = may_khach.post(f'/api/v1/quan-tri/thiet-bi/{khac}/thu-hoi', headers=cai)
            assert (r2.status_code, r2.json()['loi']) == (403, INSTALLER_REVOKE_MESSAGE), r2.text
        assert may_khach.post(f'/api/v1/quan-tri/thiet-bi/{r.json()["thiet_bi"]["id"]}/thu-hoi', headers=cai).status_code == 200
        for duong in ('/api/v1/toi', '/api/v1/dia-ban', '/api/v1/quan-tri/may-tho', '/api/v1/quan-tri/nguoi-dung', '/api/v1/quan-tri/thiet-bi'):
            _bi_chan_cai(may_khach.get(duong, headers=cai))
        _bi_chan_cai(may_khach.post('/api/v1/ma-ghep', headers=cai, json={'muc_dich': 'cai_may_tho'}))
        _bi_chan_cai(may_khach.post('/api/v1/quan-tri/nguoi-dung', headers=cai, json={'email': 'x@thu.vn', 'vai': 'admin'}))
        assert 0.9 < _con_gio(phien, cai) <= 1, 'không gia hạn'
        assert may_khach.post('/api/v1/dang-xuat', headers=cai).status_code == 200
    phien.expire_all()
    sau = phien.execute(select(M.NhatKy.sau).where(M.NhatKy.hanh_dong == 'tao_ma_ghep').order_by(M.NhatKy.id)).scalars().all()
    assert sau == [{'muc_dich': 'cai_may_tho'}] * 3
    tb = {t.id: t.thu_hoi_luc for t in phien.execute(select(M.ThietBi).where(M.ThietBi.id.in_((cu, may_qt)))).scalars()}
    assert tb == {cu: None, may_qt: None}


def test_muc_dich_la_trong_csdl_thi_van_la_phien_dien_thoai(phien, may_khach, vao):
    """Không đường nào cho phiên đầy đủ: mục đích lạ (dòng sửa tay, bản sau thêm mục đích) → phiên điện thoại."""
    admin = vao('qt@thu.vn', vai='admin')
    ma = may_khach.post('/api/v1/ma-ghep', headers=admin, json={}).json()['ma']
    phien.execute(text("UPDATE ma_ghep SET muc_dich = 'la' WHERE bam = :b"), {'b': xac_thuc.bam(ma)})
    phien.commit()
    r = may_khach.post('/api/v1/dang-nhap/ma-ghep', json={'ma': ma, 'thiet_bi': {'ten': 'Máy', 'loai': 'windows'}})
    assert r.status_code == 200, r.text
    dt = {'Authorization': f'Bearer {r.json()["phien"]}'}
    assert _pdn(phien, dt).chi_dien_thoai
    _bi_chan(may_khach.get('/api/v1/toi', headers=dt))


def test_phien_dien_thoai_gia_han_72_gio_khong_qua_tran(phien, may_khach, vao, db_thu):
    nv = vao('nv@thu.vn', quyen={db_thu: 'xem'})
    thon = f'/api/v1/dia-ban/{db_thu}/thon'                                   # tuyến điện thoại không đổi chuỗi phiên web
    web, _ = _ghep(may_khach, nv, 'web')
    app, _ = _ghep(may_khach, nv, 'android')
    for h in (web, app):
        phien.execute(text("UPDATE phien_dang_nhap SET het_han_luc = now() + interval '30 minutes' WHERE id = :i"), {'i': _pdn(phien, h).id})
        phien.commit()
        assert may_khach.get(thon, headers=h).status_code == 200
        assert 71.9 < _con_gio(phien, h) <= 72                               # gia hạn theo lần dùng, cả điện thoại có app (không phải web)
        phien.execute(text("UPDATE phien_dang_nhap SET tao_luc = now() - interval '30 days' + interval '2 hours', "
                           "het_han_luc = now() + interval '30 minutes' WHERE id = :i"), {'i': _pdn(phien, h).id})
        phien.commit()
        assert may_khach.get(thon, headers=h).status_code == 200
        assert 1.9 < _con_gio(phien, h) <= 2.01                              # đẩy tới trần 30 ngày, không quá
    # đổi chuỗi phiên mỗi 24 giờ: chỉ phiên web (app giữ chuỗi trong máy)
    for h in (web, app):
        phien.execute(text("UPDATE phien_dang_nhap SET tao_luc = now() - interval '25 hours' WHERE id = :i"), {'i': _pdn(phien, h).id})
    phien.commit()
    assert may_khach.get(xac_thuc.TUYEN_XOAY, headers=web).headers.get('x-banin-phien-moi')
    assert 'x-banin-phien-moi' not in may_khach.get(xac_thuc.TUYEN_XOAY, headers=app).headers


# ------------------------------------------------------------------------------------------------------------ dùng lại thiết bị (thiet_bi_id)
def _ghep_tb(may_khach, nguoi, loai, thiet_bi_id):
    ma = may_khach.post('/api/v1/ma-ghep', headers=nguoi, json={}).json()['ma']
    return may_khach.post('/api/v1/dang-nhap/ma-ghep', json={'ma': ma, 'thiet_bi': {'ten': f'Máy {loai}', 'loai': loai},
                                                            'thiet_bi_id': thiet_bi_id})


def _tb(phien, id_):
    phien.expire_all()
    t = phien.get(M.ThietBi, id_)
    return t.loai, t.nguoi_dung_id


def test_dung_lai_thiet_bi_khong_doi_loai_khong_lay_may_tho(phien, may_khach, vao):
    """thiet_bi_id chỉ dùng lại thiết bị của đúng người, cùng loại vừa khai, không phải máy thợ; khác thì tạo thiết bị mới — loại của
    thiết bị không bao giờ đổi. Trước đó khóa thợ + một mã ghép của quản trị viên khai `windows` với thiet_bi_id của máy thợ → máy thợ
    thành máy `windows`, khóa thợ (phiên 10 năm) thành phiên quản trị đầy đủ."""
    admin, nv = vao('qt@thu.vn', vai='admin'), vao('nv@thu.vn')
    r = may_khach.post('/api/v1/quan-tri/may-tho', headers=admin, json={'ten': 'Máy thợ'})
    khoa, tho = {'Authorization': f'Bearer {r.json()["khoa"]}'}, r.json()['thiet_bi']['id']
    assert may_khach.get('/api/v1/quan-tri/nguoi-dung', headers=khoa).status_code == 403
    for loai in ('windows', 'web'):                                           # máy thợ của chính quản trị viên
        r = _ghep_tb(may_khach, admin, loai, tho)
        assert r.status_code == 200 and r.json()['thiet_bi_id'] != tho, r.text
    assert _tb(phien, tho)[0] == 'tho'
    assert may_khach.get('/api/v1/quan-tri/nguoi-dung', headers=khoa).status_code == 403, 'khóa thợ không được thành phiên đầy đủ'
    assert may_khach.get('/api/v1/toi', headers=khoa).status_code == 200                       # khóa thợ vẫn chạy như cũ
    # không khai được `tho` lúc đăng nhập (khóa thợ chỉ cấp ở Quản trị)
    assert _ghep_tb(may_khach, admin, 'tho', None).status_code == 422
    assert _ghep_tb(may_khach, admin, 'tho', tho).status_code == 422
    # thiết bị của người khác: tạo thiết bị mới cho người đăng nhập, máy của người kia giữ nguyên
    r = _ghep_tb(may_khach, nv, 'android', None)
    may_nv = r.json()['thiet_bi_id']
    truoc = _tb(phien, may_nv)
    r = _ghep_tb(may_khach, admin, 'android', may_nv)
    assert r.status_code == 200 and r.json()['thiet_bi_id'] != may_nv and _tb(phien, may_nv) == truoc
    id_qt = phien.get(M.ThietBi, _pdn(phien, admin).thiet_bi_id).nguoi_dung_id
    assert _tb(phien, r.json()['thiet_bi_id']) == ('android', id_qt) and truoc[1] != id_qt
    # cùng người: cùng loại thì dùng lại, khác loại thì thiết bị mới (máy cũ giữ loại)
    a = _ghep_tb(may_khach, admin, 'android', None).json()['thiet_bi_id']
    assert _ghep_tb(may_khach, admin, 'android', a).json()['thiet_bi_id'] == a
    r = _ghep_tb(may_khach, admin, 'windows', a)
    assert r.status_code == 200 and r.json()['thiet_bi_id'] != a and _tb(phien, a)[0] == 'android'


# ------------------------------------------------------------------------------------------------------------ phạm vi hồ sơ Tiếp nhận
def test_phien_dien_thoai_chi_mo_ho_so_cua_minh_hoac_hom_nay(phien, may_khach, vao, db_thu, app_thu, goc_may_chu):
    """Điện thoại ghép bằng mã: hồ sơ của mình (mọi ngày) và hồ sơ hôm nay của người khác (Chụp bổ sung, Dùng GT của hồ sơ khác) — hồ sơ
    ngày khác của người khác: 403 (xem, ảnh, ghi), danh sách luôn chỉ hồ sơ của mình. Máy tính (phiên Google) vẫn thấy hết."""
    from trung_tam.kho_tep import KhoTep
    app_thu.state.kho_tep = KhoTep(goc_may_chu / 'kho_tep')
    nv1, nv2 = vao('nv1@thu.vn', quyen={db_thu: 'sua'}), vao('nv2@thu.vn', quyen={db_thu: 'sua'})
    dt, _ = _ghep(may_khach, nv1, 'android', db_thu)
    tao = lambda h: may_khach.post(f'/api/v1/dia-ban/{db_thu}/tiep-nhan', headers=h, json={'thon': 'Thôn Một'}).json()['id']   # noqa: E731
    khac_nay, khac_cu, cua_toi_cu = tao(nv2), tao(nv2), tao(nv1)
    cu = TN.hom_nay() - timedelta(days=3)
    phien.execute(text('UPDATE tn_ho_so SET ngay = :n WHERE id IN (:a, :b)'), {'n': cu, 'a': khac_cu, 'b': cua_toi_cu})
    phien.commit()
    for id_ in (khac_nay, cua_toi_cu):
        assert may_khach.get(f'/api/v1/tiep-nhan/{id_}', headers=dt).status_code == 200
    for pt, duong, kw in (('GET', f'/api/v1/tiep-nhan/{khac_cu}', {}), ('GET', f'/api/v1/tiep-nhan/{khac_cu}/trang/1/anh', {}),
                          ('POST', f'/api/v1/tiep-nhan/{khac_cu}/hoan-tat', {'json': {'rev': 1}}),
                          ('GET', f'/api/v1/tiep-nhan/{khac_cu}/nguon-gt', {}),
                          ('PUT', f'/api/v1/tiep-nhan/{khac_cu}/thon', {'json': {'thon': 'Thôn Một', 'rev': 1}}),
                          ('POST', f'/api/v1/tiep-nhan/{khac_cu}/mo-lai', {'json': {'rev': 1}})):
        r = may_khach.request(pt, duong, headers=dt, **kw)
        assert (r.status_code, r.json()['loi']) == (403, CAU_HO_SO_DIEN_THOAI), (duong, r.text[:300])
    for ngay in ('hom-nay', cu.isoformat()):
        r = may_khach.get(f'/api/v1/dia-ban/{db_thu}/tiep-nhan', headers=dt, params={'ngay': ngay})        # không gửi cua_toi vẫn chỉ của mình
        assert r.status_code == 200 and {h['id'] for h in r.json()['ho_so']} == ({cua_toi_cu} if ngay != 'hom-nay' else set()), r.text[:300]
    assert {h['id'] for h in may_khach.get(f'/api/v1/dia-ban/{db_thu}/tiep-nhan', headers=nv1, params={'ngay': cu.isoformat()})
            .json()['ho_so']} == {khac_cu, cua_toi_cu}
    assert may_khach.get(f'/api/v1/tiep-nhan/{khac_cu}', headers=nv1).status_code == 200


# ------------------------------------------------------------------------------------------------------------ migration
# Câu UPDATE backfill của migration b8e4d2a6f9c3
# (trung_tam/migrations/versions/20261128_b8e4d2a6f9c3_phien_dien_thoai.py, đã xóa trong đợt cắt Alembic→sqlx) — chép nguyên
# văn; phần thêm cột chi_dien_thoai / chi_cai_may_tho / ma_ghep.muc_dich của migration KHÔNG chép vì CSDL thử đã ở head (các cột
# đã có sẵn, mặc định false / 'dien_thoai'). `now()` trong PostgreSQL là mốc giao dịch nên dung_luc = tao_luc khớp đúng từng micro
# giây như bản cũ (cùng giao dịch ket_noi).
GAN_CO_DIEN_THOAI = """UPDATE phien_dang_nhap p
                     SET chi_dien_thoai = true, het_han_luc = least(p.het_han_luc, now() + interval '72 hours')
                    FROM ma_ghep m
                   WHERE m.thiet_bi_id = p.thiet_bi_id AND m.dung_luc = p.tao_luc
                     AND p.ket_thuc_luc IS NULL AND p.het_han_luc > now()"""


@pytest.mark.chi_python('chạy tay câu SQL backfill của migration b8e4d2a6f9c3 trong giao dịch của test')
def test_migration_gan_co_dien_thoai_cho_phien_ma_ghep_cu(ket_noi):
    """b8e4d2a6f9c3: phiên mã ghép cấp trước bản này còn hiệu lực → phiên điện thoại, hạn ≤ 72 giờ; phiên Google, phiên đã đăng xuất / hết
    hạn, phiên khác của cùng máy giữ nguyên.

    Không còn downgrade/upgrade (sqlx không hạ cấp): CSDL thử đã ở head nên gieo thẳng 4 phiên + 2 dòng ma_ghep bằng tay (cột
    chi_dien_thoai / chi_cai_may_tho mặc định false, ma_ghep.muc_dich mặc định 'dien_thoai') rồi chạy trực tiếp câu UPDATE backfill của
    migration (GAN_CO_DIEN_THOAI) — chỉ còn kiểm phần GÁN CỜ dữ liệu, không kiểm phần thêm cột của migration nữa."""
    q = lambda c, **k: ket_noi.execute(text(c), k)     # noqa: E731
    nd = q("INSERT INTO nguoi_dung (email) VALUES ('mg-cu@thu.vn') RETURNING id").scalar()
    tb = q("INSERT INTO thiet_bi (nguoi_dung_id, ten, loai) VALUES (:n, 'Điện thoại', 'android') RETURNING id", n=nd).scalar()
    may = q("INSERT INTO thiet_bi (nguoi_dung_id, ten, loai) VALUES (:n, 'Máy tính', 'windows') RETURNING id", n=nd).scalar()
    luc = "now() - interval '2 days'"

    def pdn(t, bam, tao, het='now() + interval \'28 days\'', ket=None):
        return q(f"INSERT INTO phien_dang_nhap (thiet_bi_id, bam, tao_luc, het_han_luc, ket_thuc_luc) VALUES (:t, :b, {tao}, {het}, "
                 f"{ket or 'NULL'}) RETURNING id", t=t, b=bam).scalar()
    ghep = pdn(tb, 'a' * 64, luc)
    google = pdn(tb, 'b' * 64, "now() - interval '1 day'")                     # cùng máy, đăng nhập Gmail sau đó
    da_xuat = pdn(tb, 'c' * 64, "now() - interval '3 days'", ket='now()')
    may_tinh = pdn(may, 'd' * 64, luc)                                         # cùng giờ nhưng máy khác, không mã ghép
    for t, tao in ((tb, luc), (tb, "now() - interval '3 days'")):
        q(f"INSERT INTO ma_ghep (bam, nguoi_dung_id, het_han_luc, dung_luc, thiet_bi_id) VALUES (md5(random()::text) || md5(random()::text), "
          f":n, {tao}, {tao}, :t)", n=nd, t=t)
    q(GAN_CO_DIEN_THOAI)
    ra = {r[0]: (r[1], r[2]) for r in q("SELECT id, chi_dien_thoai, extract(epoch FROM het_han_luc - now()) / 3600 FROM phien_dang_nhap")}
    assert ra[ghep][0] and 71.9 < ra[ghep][1] <= 72
    assert [ra[x][0] for x in (google, da_xuat, may_tinh)] == [False, False, False] and ra[google][1] > 600
