"""Xóa theo hồ sơ và xóa ảnh hồ sơ đã bàn giao quá 12 tháng (BM-13 — trung_tam/xoa_ho_so.py, routers/quan_tri_xoa.py, migration
dcb436a69fc2): chỉ quản trị viên; mặc định chỉ đếm; xóa thật thì không còn họ tên / số CCCD của hồ sơ ở BẤT KỲ bảng nào (kể cả nhat_ky,
lich_su chỉ thêm), hồ sơ khác giữ nguyên, tệp trên máy chủ bỏ, Drive không bị gọi; trigger vẫn chặn sửa tùy ý."""

import json
from datetime import date, datetime, timedelta, timezone

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import DBAPIError

from trung_tam import mo_hinh as M
from trung_tam import nhat_ky
from trung_tam import tiep_nhan as TN
from trung_tam.kho_tep import KhoTep

TEN, CCCD = 'Nguyễn Văn Bímật', '001099012345'
TEN_GIU, CCCD_GIU = 'Trần Thị Giữlại', '001088054321'
MA, MA_GIU = 'AB 10000001', 'AB 10000002'


class DriveCam:
    def __init__(self):
        self.goi = []

    def __getattr__(self, ten):
        self.goi.append(ten)
        raise AssertionError(f'gọi Drive: {ten}')


@pytest.fixture
def drive_cam():
    return DriveCam()


@pytest.fixture
def kho(app_thu, goc_may_chu, drive_cam):
    k = KhoTep(goc_may_chu / 'kho_tep', drive=lambda: drive_cam)
    app_thu.state.kho_tep = k
    return k


def _tep(phien, kho, goc, noi_dung):
    f = goc / 'nguon.bin'
    f.write_bytes(noi_dung)
    sha, co, _ = kho.nhap(f)
    t = M.Tep(sha256=sha, co=co)
    phien.add(t)
    phien.flush()
    return t


def _ho_so(phien, kho, goc, db, po, ma, ten, cccd):
    """Một hồ sơ có mặt ở mọi bảng mà lệnh xóa đụng tới → [sha256 tệp]."""
    khoa = TN.loi()[0].khoa_ma_ho_so(ma)
    sha = []

    def tep(nd):
        t = _tep(phien, kho, goc, f'{ma} {nd}'.encode())
        sha.append(t.sha256)
        return t.id
    h = M.TnHoSo(dia_ban_id=db.id, ngay=TN.hom_nay(), thon='Thôn Một', ma=ma, khoa_ma=khoa, trang_thai='da_chuyen')
    phien.add(h)
    phien.flush()
    phien.add(M.TnTrang(ho_so_id=h.id, loai='GCN', stt=1, tep_id=tep('trang'), rong=10, cao=10))
    hs = M.HoSo(phien_ocr_id=po.id, ma=ma, ket_qua={'trang': [{'van_ban': f'Ông {ten} CCCD {cccd}'}]})
    phien.add(hs)
    phien.flush()
    phien.add(M.HoSoTep(ho_so_id=hs.id, ten=f'{ma} - GCN.pdf', tep_id=tep('pdf')))
    dong = M.RaSoatDong(phien_ocr_id=po.id, bang='ra_soat.xlsx', ma_dong=f'{ma}#1', ma_ho_so=ma,
                        gia_tri={'C': ma, 'H': ten, 'I': cccd, 'J': {'ngay': '1970-01-02'}, 'V': '12', 'W': '34', 'X': 'Thôn Một'},
                        may={'_issues': f'tên {ten}'})
    phien.add(dong)
    phien.flush()
    nhat_ky.ghi(phien, None, 'sua', 'ra_soat_dong', dong.id, truoc={'H': 'cũ'}, sau={'H': ten, 'ma_ho_so': ma}, dia_ban_id=db.id)
    phien.add(M.HoSoQuet(dia_ban_id=db.id, don_vi='Thôn Một', duong=f'{ma}/{ma} - GCN.pdf', tep_id=tep('quet')))
    phien.add(M.TepDiaBan(dia_ban_id=db.id, duong=f'dau_vao/ho_so_quet/Thôn Một/{ma}/{ma} - GT.pdf', tep_id=tep('cay')))
    phien.add(M.DonDkdd(dia_ban_id=db.id, ma_khach=f'k-{ma}', ma=ma, khoa_ma=khoa, thon='Thôn Một', ho_ten=ten, ngay_luu=date.today(),
                        nguon='may_tinh', form={'than': {'mau': '', 'du_lieu': {'ho_ten': ten, 'so_cccd': cccd, 'to': '12', 'thua': '34'}}},
                        tep_cccd_id=tep('cccd')))
    phien.add(M.TheoDoiThua(dia_ban_id=db.id, tab='THEO DÕI', ma_to_thua=f'12_3{ma[-1]}', thu_tu=int(ma[-1]),
                            gia_tri={'Hồ sơ GCN/GT': ma, 'Chủ sử dụng xác minh': ten, 'Diện tích': '100'}))
    phien.add(M.DaLamDong(dia_ban_id=db.id, dong=int(ma[-1]), ma=ma, khoa_ma=khoa, to_thua='12_34', chu=ten, dia_chi='Thôn Một'))
    phien.flush()
    return sha


@pytest.fixture
def the_gioi(phien, kho, goc_may_chu, vao):
    db = M.DiaBan(ma='tinh_t/xa_x', ten_tinh='Tỉnh T', ten_xa='Xã X')
    phien.add(db)
    phien.flush()
    po = M.PhienOcr(dia_ban_id=db.id, ma='ocr_thon_mot')
    phien.add(po)
    phien.flush()
    sha = _ho_so(phien, kho, goc_may_chu, db, po, MA, TEN, CCCD)
    sha_giu = _ho_so(phien, kho, goc_may_chu, db, po, MA_GIU, TEN_GIU, CCCD_GIU)
    phien.commit()
    return {'db': db, 'sha': sha, 'sha_giu': sha_giu, 'qt': vao('qt@gmail.com', vai='admin'),
            'nv': vao('nv@gmail.com', quyen={db.id: 'sua'})}


def _con(phien, chuoi):
    """Bảng (của schema public) còn chứa chuỗi → {bảng: số dòng}."""
    out = {}
    for (bang,) in phien.execute(text("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")):
        n = phien.execute(text(f'SELECT count(*) FROM "{bang}" t WHERE to_jsonb(t)::text LIKE :m'), {'m': f'%{chuoi}%'}).scalar()
        if n:
            out[bang] = n
    return out


def _goi(kh, h, db_id, **than):
    return kh.post(f'/api/v1/quan-tri/dia-ban/{db_id}/xoa-ho-so', headers=h, json={'ma': MA, 'ly_do': 'Dân yêu cầu', **than})


def test_chi_quan_tri_vien_va_mac_dinh_chi_dem(may_khach, phien, the_gioi):
    db = the_gioi['db']
    assert _goi(may_khach, the_gioi['nv'], db.id).status_code == 403
    assert _goi(may_khach, the_gioi['nv'], db.id, thu=False).status_code == 403
    r = _goi(may_khach, the_gioi['qt'], db.id)                       # thu mặc định true: chỉ đếm
    assert r.status_code == 200, r.text
    assert r.json()['dem'] == {'ho_so_tiep_nhan': 1, 'trang_tiep_nhan': 1, 'ho_so_ocr': 1, 'ban_quet': 1, 'tep_cay': 1, 'don': 1,
                               'dong_ra_soat': 1, 'dong_so_theo_doi': 1, 'dong_da_lam': 1, 'tep': 5}
    phien.expire_all()
    assert _con(phien, TEN) and _con(phien, CCCD)                    # chưa xóa gì
    assert may_khach.post(f'/api/v1/quan-tri/dia-ban/{db.id}/xoa-ho-so', headers=the_gioi['qt'],
                          json={'ma': 'XY 1', 'ly_do': 'nhập nhầm', 'thu': False}).status_code == 404


@pytest.mark.chi_python('đọc mọi bảng CSDL và kho tệp trên đĩa của tiến trình này')
def test_xoa_that_khong_con_ten_cccd_o_bang_nao(may_khach, phien, the_gioi, kho, drive_cam):
    db = the_gioi['db']
    r = _goi(may_khach, the_gioi['qt'], db.id, thu=False)
    assert r.status_code == 200, r.text
    assert 'Drive' in r.json()['cau'] and 'xóa tay nếu cần' in r.json()['cau']
    phien.expire_all()
    assert _con(phien, TEN) == {} and _con(phien, CCCD) == {} and _con(phien, 'Bímật') == {}
    assert _con(phien, TEN_GIU) and _con(phien, CCCD_GIU)            # hồ sơ khác giữ nguyên
    assert not any(kho.duong(s).is_file() for s in the_gioi['sha'])
    assert all(kho.duong(s).is_file() for s in the_gioi['sha_giu'])
    assert drive_cam.goi == []
    d = phien.execute(select(M.RaSoatDong).where(M.RaSoatDong.ma_ho_so == MA)).scalar_one()
    assert (d.gia_tri, d.trang_thai) == ({'C': MA, 'V': '12', 'W': '34', 'X': 'Thôn Một'}, 'Loại bỏ')   # giữ mã + tờ / thửa
    don = phien.execute(select(M.DonDkdd).where(M.DonDkdd.ma == MA)).scalar_one()
    assert (don.ho_ten, don.trang_thai, don.tep_cccd_id, don.form) == ('', 'huy', None, {'thua': [{'to': '12', 'thua': '34'}]})
    assert phien.execute(select(func.count()).select_from(M.HoSo).where(M.HoSo.ma == MA)).scalar() == 0
    nk = phien.execute(select(M.NhatKy).where(M.NhatKy.hanh_dong == 'xoa_theo_yeu_cau')).scalar_one()
    assert nk.sau['ly_do'] == 'Dân yêu cầu' and nk.sau['ma'] == MA and nk.email == 'qt@gmail.com'
    assert json.dumps(nk.sau, ensure_ascii=False).count(MA) == 1
    assert _goi(may_khach, the_gioi['qt'], db.id).json()['dem']['tep'] == 0                     # lần sau: không còn tệp nào


@pytest.mark.parametrize('cau', ["UPDATE nhat_ky SET truoc = NULL, sau = NULL", "UPDATE nhat_ky SET hanh_dong = 'x', truoc = NULL, sau = NULL",
                                 "UPDATE nhat_ky SET sau = '{}'::jsonb", "UPDATE lich_su SET ma = 'x', truoc = NULL, sau = NULL",
                                 'DELETE FROM lich_su'])
def test_trigger_chi_cho_bo_noi_dung_khi_co_co(phien, the_gioi, cau):
    """Không cờ: mọi UPDATE bị chặn. Có cờ banin.an_danh: chỉ được đặt trước / sau thành rỗng, sửa khác / xóa vẫn bị chặn."""
    phien.execute(text("SELECT set_config('banin.don_nhat_ky', '', true)"))
    bat = cau == 'UPDATE nhat_ky SET truoc = NULL, sau = NULL'
    with pytest.raises(DBAPIError) as e, phien.begin_nested():
        phien.execute(text(cau))
    assert 'chỉ thêm' in str(e.value)
    phien.execute(text("SELECT set_config('banin.an_danh', 'on', true)"))
    if bat:
        assert phien.execute(text(cau)).rowcount > 0
    else:
        with pytest.raises(DBAPIError), phien.begin_nested():
            phien.execute(text(cau))
    phien.execute(text("SELECT set_config('banin.an_danh', '', true)"))


def test_xoa_anh_ban_giao_qua_12_thang_giu_hang(may_khach, phien, the_gioi, kho):
    db = the_gioi['db']
    cu = datetime.now(timezone.utc) - timedelta(days=400)
    for ma, luc in ((MA, cu), (MA_GIU, datetime.now(timezone.utc) - timedelta(days=30))):
        phien.add(M.BanGiao(dia_ban_id=db.id, bao_cao='dot/x/bao_cao/a.xlsx', ma_ho_so=ma, khoa_ma=TN.loi()[0].khoa_ma_ho_so(ma),
                            ngay=date.today(), tao_luc=luc))
    phien.commit()
    duong = f'/api/v1/quan-tri/dia-ban/{db.id}/xoa-anh-ban-giao'
    assert may_khach.post(duong, headers=the_gioi['nv'], json={}).status_code == 403
    r = may_khach.post(duong, headers=the_gioi['qt'], json={})
    assert r.status_code == 200 and r.json() == {'thang': 12, 'ho_so': [{'ma': MA, 'tep': 5}]}
    assert all(kho.duong(s).is_file() for s in the_gioi['sha'])      # xem trước không xóa gì
    r = may_khach.post(duong, headers=the_gioi['qt'], json={'thu': False})
    assert r.status_code == 200 and (r.json()['ho_so'], r.json()['tep_xoa']) == (1, 5) and 'Drive' in r.json()['cau']
    assert not any(kho.duong(s).is_file() for s in the_gioi['sha']) and all(kho.duong(s).is_file() for s in the_gioi['sha_giu'])
    phien.expire_all()
    d = phien.execute(select(M.RaSoatDong).where(M.RaSoatDong.ma_ho_so == MA)).scalar_one()
    assert d.gia_tri['H'] == TEN and d.gia_tri['V'] == '12'          # hàng giữ nguyên
    nk = phien.execute(select(M.NhatKy).where(M.NhatKy.hanh_dong == 'xoa_anh_ban_giao')).scalar_one().sau
    assert (nk['ho_so'], nk['tep_xoa'], nk['ma']) == (1, 5, [MA])
    assert may_khach.post(duong, headers=the_gioi['qt'], json={}).json()['ho_so'] == []
