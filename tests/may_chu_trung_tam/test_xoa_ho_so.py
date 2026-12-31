"""Xóa theo hồ sơ và xóa ảnh hồ sơ đã bàn giao quá 12 tháng (BM-13 — trung_tam/xoa_ho_so.py, routers/quan_tri_xoa.py, migration
dcb436a69fc2): chỉ quản trị viên; mặc định chỉ đếm; xóa thật thì không còn họ tên / số CCCD của hồ sơ ở BẤT KỲ bảng nào (kể cả nhat_ky,
lich_su chỉ thêm, su_kien, don_mo), hồ sơ khác giữ nguyên — kể cả lịch sử của hồ sơ khác cùng địa chỉ / ngày sinh / tên gần giống —,
tệp trên máy chủ bỏ (tệp dùng chung giữ), Drive không bị gọi; trigger vẫn chặn sửa tùy ý, lich_su_ghi vẫn ghi (chỉ dòng đang ẩn danh
bỏ nội dung). Xóa ảnh đã bàn giao: chỉ khi có Drive và tệp đã lên Drive, chỉ tệp có trước lần bàn giao."""

import json
from datetime import date, datetime, timedelta, timezone

import pytest
from sqlalchemy import func, select, text, update
from sqlalchemy.exc import DBAPIError

from trung_tam import mo_hinh as M
from trung_tam import nhat_ky
from trung_tam import tiep_nhan as TN
from trung_tam.kho_tep import FileStore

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
    k = FileStore(goc_may_chu / 'kho_tep', drive=lambda: drive_cam)
    app_thu.state.file_store = k
    return k


def _tep(phien, kho, goc, noi_dung):
    f = goc / 'nguon.bin'
    f.write_bytes(noi_dung)
    sha, co, _ = kho.import_file(f)
    t = M.FileRecord(sha256=sha, co=co)
    phien.add(t)
    phien.flush()
    return t


def _ho_so(phien, kho, goc, db, po, ma, ten, cccd):
    """Một hồ sơ có mặt ở mọi bảng mà lệnh xóa đụng tới → [sha256 tệp]."""
    khoa = TN.error()[0].dossier_code_key(ma)
    sha = []

    def tep(nd):
        t = _tep(phien, kho, goc, f'{ma} {nd}'.encode())
        sha.append(t.sha256)
        return t.id
    h = M.IntakeDossier(dia_ban_id=db.id, ngay=TN.today(), thon='Thôn Một', ma=ma, khoa_ma=khoa, trang_thai='da_chuyen')
    phien.add(h)
    phien.flush()
    phien.add(M.IntakePage(ho_so_id=h.id, loai='GCN', stt=1, tep_id=tep('trang'), rong=10, cao=10))
    hs = M.Dossier(phien_ocr_id=po.id, ma=ma, ket_qua={'trang': [{'van_ban': f'Ông {ten} CCCD {cccd}'}]})
    phien.add(hs)
    phien.flush()
    phien.add(M.DossierFile(ho_so_id=hs.id, ten=f'{ma} - GCN.pdf', tep_id=tep('pdf')))
    dong = M.ReviewRow(phien_ocr_id=po.id, bang='ra_soat.xlsx', ma_dong=f'{ma}#1', ma_ho_so=ma,
                        gia_tri={'C': ma, 'H': ten, 'I': cccd, 'J': {'ngay': '1970-01-02'}, 'V': '12', 'W': '34', 'X': 'Thôn Một'},
                        may={'_issues': f'tên {ten}'})
    phien.add(dong)
    phien.flush()
    nhat_ky.write(phien, None, 'sua', 'ra_soat_dong', dong.id, before={'H': 'cũ'}, after={'H': ten, 'ma_ho_so': ma}, locality_id=db.id)
    phien.add(M.ScannedDossier(dia_ban_id=db.id, don_vi='Thôn Một', duong=f'{ma}/{ma} - GCN.pdf', tep_id=tep('quet')))
    phien.add(M.LocalityFile(dia_ban_id=db.id, duong=f'dau_vao/ho_so_quet/Thôn Một/{ma}/{ma} - GT.pdf', tep_id=tep('cay')))
    tep_cccd = tep('cccd')
    phien.add(M.UploadedFile(dia_ban_id=db.id, tep_id=tep_cccd))          # đơn chỉ nhận tệp đã tải lên (khóa ngoại RESTRICT tới tep)
    phien.add(M.RegistrationForm(dia_ban_id=db.id, ma_khach=f'k-{ma}', ma=ma, khoa_ma=khoa, thon='Thôn Một', ho_ten=ten, ngay_luu=datetime.now(timezone(timedelta(hours=7))).date(),
                        nguon='may_tinh', form={'than': {'mau': '', 'du_lieu': {'ho_ten': ten, 'so_cccd': cccd, 'to': '12', 'thua': '34'}}},
                        tep_cccd_id=tep_cccd))
    so = M.ParcelTracking(dia_ban_id=db.id, tab='THEO DÕI', ma_to_thua=f'12_3{ma[-1]}', thu_tu=int(ma[-1]),
                       gia_tri={'Hồ sơ GCN/GT': ma, 'Chủ sử dụng xác minh': ten, 'Diện tích': '100'},
                       khoa_tim=f'12_3{ma[-1]} {ma} {ten}'.lower())
    phien.add(so)
    phien.flush()
    phien.add(M.Event(dia_ban_id=db.id, loai='sua', doi_tuong='ra_soat_dong', doi_tuong_id=str(dong.id),
                       du_lieu={'id': dong.id, 'dong': {'H': ten, 'I': cccd}}))
    phien.add(M.Event(dia_ban_id=db.id, loai='sua', doi_tuong='theo_doi_thua', doi_tuong_id=str(so.id),
                       du_lieu={'tab': so.tab, 'dong': {'Chủ sử dụng xác minh': ten}}))
    phien.add(M.DoneRow(dia_ban_id=db.id, dong=int(ma[-1]), ma=ma, khoa_ma=khoa, to_thua='12_34', chu=ten, dia_chi='Thôn Một'))
    phien.flush()
    return sha


@pytest.fixture
def the_gioi(phien, kho, goc_may_chu, vao):
    db = M.Locality(ma='tinh_t/xa_x', ten_tinh='Tỉnh T', ten_xa='Xã X')
    phien.add(db)
    phien.flush()
    po = M.OcrSession(dia_ban_id=db.id, ma='ocr_thon_mot')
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
                               'don_mo': 0, 'dong_ra_soat': 1, 'dong_so_theo_doi': 1, 'dong_so_chung': 0, 'dong_da_lam': 1, 'tep': 5,
                               'dong_nhat_ky': 4}       # lich_su thêm dòng rà soát / đơn / sổ + nhat_ky sửa dòng rà soát
    phien.expire_all()
    assert _con(phien, TEN) and _con(phien, CCCD)                    # chưa xóa gì
    assert may_khach.post(f'/api/v1/quan-tri/dia-ban/{db.id}/xoa-ho-so', headers=the_gioi['qt'],
                          json={'ma': 'XY 1', 'ly_do': 'nhập nhầm', 'thu': False}).status_code == 404


@pytest.mark.chi_python('đọc mọi bảng CSDL và kho tệp trên đĩa của tiến trình này')
def test_xoa_that_khong_con_ten_cccd_o_bang_nao(may_khach, phien, the_gioi, kho, drive_cam, goc_may_chu):
    db = the_gioi['db']
    # đơn lưu từ một đơn đang mở (bản web): ảnh gốc CCCD + kết quả đọc thẻ nằm ở don_mo
    nd = phien.execute(select(M.User).where(M.User.email == 'nv@gmail.com')).scalar_one()
    goc = _tep(phien, kho, goc_may_chu, b'anh goc cccd')
    sha_goc = goc.sha256
    dm = M.OpenForm(dia_ban_id=db.id, nguoi_dung_id=nd.id, anh={'truoc': {'tep_id': goc.id, 'sha256': goc.sha256, 'luc': 'x'}},
                 ket_qua={'cccd': {'so': CCCD, 'ho_ten': TEN, 'nguon': 'qr'}})
    phien.add(dm)
    phien.flush()
    don = phien.execute(select(M.RegistrationForm).where(M.RegistrationForm.ma == MA)).scalar_one()
    don.form = {**don.form, 'than': {**don.form['than'], 'don_id': str(dm.id)}}
    phien.commit()
    r = _goi(may_khach, the_gioi['qt'], db.id, thu=False)
    assert r.status_code == 200, r.text
    assert 'Drive' in r.json()['cau'] and 'xóa tay nếu cần' in r.json()['cau'] and '(6 tệp)' in r.json()['cau']
    assert (r.json()['dem']['don_mo'], r.json()['dem']['tep_xoa'], r.json()['dem']['tep_giu']) == (1, 6, 0)
    phien.expire_all()
    assert _con(phien, TEN) == {} and _con(phien, CCCD) == {} and _con(phien, 'Bímật') == {}
    assert _con(phien, TEN_GIU) and _con(phien, CCCD_GIU)            # hồ sơ khác giữ nguyên
    assert not any(kho.path_of(s).is_file() for s in [*the_gioi['sha'], sha_goc])
    assert phien.get(M.OpenForm, dm.id).anh == {} and phien.get(M.OpenForm, dm.id).ket_qua == {}
    so = phien.execute(select(M.ParcelTracking).where(M.ParcelTracking.gia_tri['Hồ sơ GCN/GT'].astext == MA)).scalar_one()
    assert 'bimat' not in so.khoa_tim and 'ab 10000001' in so.khoa_tim.lower()     # ô Tìm của sổ không ra theo tên nữa
    moi = phien.execute(select(M.Event).where(M.Event.doi_tuong == 'ra_soat_dong').order_by(M.Event.id.desc()).limit(1)).scalar_one()
    d_ma = phien.execute(select(M.ReviewRow.id).where(M.ReviewRow.ma_ho_so == MA)).scalar_one()
    assert moi.doi_tuong_id == str(d_ma) and 'dong' in moi.du_lieu          # sự kiện mới cho dòng vừa sửa (dòng đã ẩn danh)
    assert all(kho.path_of(s).is_file() for s in the_gioi['sha_giu'])
    assert drive_cam.goi == []
    d = phien.execute(select(M.ReviewRow).where(M.ReviewRow.ma_ho_so == MA)).scalar_one()
    assert (d.gia_tri, d.trang_thai) == ({'C': MA, 'V': '12', 'W': '34', 'X': 'Thôn Một'}, 'Loại bỏ')   # giữ mã + tờ / thửa
    don = phien.execute(select(M.RegistrationForm).where(M.RegistrationForm.ma == MA)).scalar_one()
    assert (don.ho_ten, don.trang_thai, don.tep_cccd_id, don.form) == ('', 'huy', None, {'thua': [{'to': '12', 'thua': '34'}]})
    assert phien.execute(select(func.count()).select_from(M.Dossier).where(M.Dossier.ma == MA)).scalar() == 0
    nk = phien.execute(select(M.AuditLog).where(M.AuditLog.hanh_dong == 'xoa_theo_yeu_cau')).scalar_one()
    assert nk.sau['ly_do'] == 'Dân yêu cầu' and nk.sau['ma'] == MA and nk.email == 'qt@gmail.com'
    assert json.dumps(nk.sau, ensure_ascii=False).count(MA) == 1
    assert _goi(may_khach, the_gioi['qt'], db.id).json()['dem']['tep'] == 0                     # lần sau: không còn tệp nào


@pytest.mark.parametrize('cau', ["UPDATE nhat_ky SET truoc = NULL, sau = NULL", "UPDATE nhat_ky SET hanh_dong = 'x', truoc = NULL, sau = NULL",
                                 "UPDATE nhat_ky SET sau = '{}'::jsonb", "UPDATE lich_su SET ma = 'x', truoc = NULL, sau = NULL",
                                 'DELETE FROM lich_su'])
def test_trigger_chi_cho_bo_noi_dung_khi_co_co(phien, the_gioi, cau):
    """Không cờ: mọi UPDATE bị chặn. Cờ banin.an_danh liệt kê đủ id: chỉ được đặt trước / sau thành rỗng, sửa khác / xóa vẫn bị chặn.
    Cờ chỉ liệt kê một phần (hay cờ chữ khác — "on"): dòng ngoài danh sách vẫn bị chặn."""
    phien.execute(text("SELECT set_config('banin.don_nhat_ky', '', true)"))
    bat = cau == 'UPDATE nhat_ky SET truoc = NULL, sau = NULL'
    with pytest.raises(DBAPIError) as e, phien.begin_nested():
        phien.execute(text(cau))
    assert 'chỉ thêm' in str(e.value)
    ds = [f'{b}:{i}' for b in ('nhat_ky', 'lich_su') for i in phien.execute(text(f'SELECT id FROM {b}')).scalars()]
    for thieu in ('on', ',' + ','.join(ds[1:]) + ','):
        phien.execute(text("SELECT set_config('banin.an_danh', :g, true)"), {'g': thieu})
        with pytest.raises(DBAPIError), phien.begin_nested():
            phien.execute(text(cau))
    phien.execute(text("SELECT set_config('banin.an_danh', :g, true)"), {'g': ',' + ','.join(ds) + ','})
    if bat:
        assert phien.execute(text(cau)).rowcount > 0
    else:
        with pytest.raises(DBAPIError), phien.begin_nested():
            phien.execute(text(cau))
    phien.execute(text("SELECT set_config('banin.an_danh', '', true)"))


def _ban_giao(phien, db, ma, ngay):
    phien.add(M.Handover(dia_ban_id=db.id, bao_cao='dot/x/bao_cao/a.xlsx', ma_ho_so=ma, khoa_ma=TN.error()[0].dossier_code_key(ma),
                        ngay=datetime.now(timezone(timedelta(hours=7))).date(), tao_luc=datetime.now(timezone.utc) - timedelta(days=ngay)))


def _cu_va_len_drive(phien, kho, sha, dau=True):
    """Tệp vào kho 500 ngày trước (trước lần bàn giao) và — dau=True — đã có dấu lên Drive."""
    phien.execute(update(M.FileRecord).where(M.FileRecord.sha256.in_(sha)).values(tao_luc=datetime.now(timezone.utc) - timedelta(days=500)))
    for s in sha if dau else ():
        kho.stamp_path(s).parent.mkdir(parents=True, exist_ok=True)
        kho.stamp_path(s).write_text('id-drive', encoding='ascii')


def test_xoa_anh_ban_giao_qua_12_thang_giu_hang(may_khach, phien, the_gioi, kho, goc_may_chu):
    db = the_gioi['db']
    _ban_giao(phien, db, MA, 400)
    _ban_giao(phien, db, MA_GIU, 30)
    _cu_va_len_drive(phien, kho, the_gioi['sha'])
    # tệp vào kho SAU lần bàn giao (bổ sung sau) — giữ
    hs = phien.execute(select(M.Dossier).where(M.Dossier.ma == MA)).scalar_one()
    moi = _tep(phien, kho, goc_may_chu, b'bo sung sau ban giao')
    phien.add(M.DossierFile(ho_so_id=hs.id, ten=f'{MA} - GCN bo sung.pdf', tep_id=moi.id))
    phien.commit()
    duong = f'/api/v1/quan-tri/dia-ban/{db.id}/xoa-anh-ban-giao'
    assert may_khach.post(duong, headers=the_gioi['nv'], json={}).status_code == 403
    r = may_khach.post(duong, headers=the_gioi['qt'], json={})
    assert r.status_code == 200 and r.json() == {'thang': 12, 'ho_so': [{'ma': MA, 'tep': 5}], 'bo_qua': {}}
    assert all(kho.path_of(s).is_file() for s in the_gioi['sha'])      # xem trước không xóa gì
    r = may_khach.post(duong, headers=the_gioi['qt'], json={'thu': False})
    assert r.status_code == 200 and (r.json()['ho_so'], r.json()['tep_xoa']) == (1, 5) and 'Drive' in r.json()['cau']
    assert not any(kho.path_of(s).is_file() for s in the_gioi['sha']) and all(kho.path_of(s).is_file() for s in the_gioi['sha_giu'])
    assert kho.path_of(moi.sha256).is_file()
    phien.expire_all()
    d = phien.execute(select(M.ReviewRow).where(M.ReviewRow.ma_ho_so == MA)).scalar_one()
    assert d.gia_tri['H'] == TEN and d.gia_tri['V'] == '12'          # hàng giữ nguyên
    assert phien.execute(select(M.DossierFile.tep_id).where(M.DossierFile.ho_so_id == hs.id)).scalars().all() == [moi.id]
    nk = phien.execute(select(M.AuditLog).where(M.AuditLog.hanh_dong == 'xoa_anh_ban_giao')).scalar_one().sau
    assert (nk['ho_so'], nk['tep_xoa'], nk['ma']) == (1, 5, [MA])
    assert may_khach.post(duong, headers=the_gioi['qt'], json={}).json()['ho_so'] == []


def test_xoa_anh_ban_giao_can_drive_va_dau(may_khach, phien, the_gioi, kho, app_thu, goc_may_chu):
    """Không Drive giữ bản gốc → không xóa gì; tệp chưa có dấu lên Drive (bản duy nhất) → hồ sơ bỏ qua; việc OCR mở → bỏ qua."""
    db = the_gioi['db']
    _ban_giao(phien, db, MA, 400)
    _ban_giao(phien, db, MA_GIU, 400)
    _cu_va_len_drive(phien, kho, the_gioi['sha'])
    _cu_va_len_drive(phien, kho, the_gioi['sha_giu'][:-1])
    _cu_va_len_drive(phien, kho, the_gioi['sha_giu'][-1:], dau=False)
    phien.commit()
    duong = f'/api/v1/quan-tri/dia-ban/{db.id}/xoa-anh-ban-giao'
    r = may_khach.post(duong, headers=the_gioi['qt'], json={})
    assert r.json()['ho_so'] == [{'ma': MA, 'tep': 5}] and r.json()['bo_qua'] == {'chua_len_drive': 1}
    phien.add(M.Job(dia_ban_id=db.id, loai='ocr', tham_so={'ho_so': [{'id': 1, 'ma': MA, 'tep': []}]}))
    phien.commit()
    assert may_khach.post(duong, headers=the_gioi['qt'], json={}).json()['bo_qua'] == {'chua_len_drive': 1, 'dang_ocr': 1}
    app_thu.state.file_store = FileStore(goc_may_chu / 'kho_tep')                  # không Drive
    r = may_khach.post(duong, headers=the_gioi['qt'], json={'thu': False})
    assert (r.json()['ho_so'], r.json()['tep_xoa'], r.json()['bo_qua']) == (0, 0, {'khong_drive': 2})
    assert all(kho.path_of(s).is_file() for s in [*the_gioi['sha'], *the_gioi['sha_giu']])


def test_ho_so_khac_cung_dia_chi_ngay_sinh_ten_gan_giong_giu_lich_su(may_khach, phien, the_gioi):
    """Dò nhật ký theo gắn kết với hồ sơ, không theo chuỗi: hồ sơ khác cùng địa chỉ, ngày sinh, tên chứa tên hồ sơ bị xóa giữ nguyên."""
    db = the_gioi['db']
    d, d_giu = (phien.execute(select(M.ReviewRow).where(M.ReviewRow.ma_ho_so == m)).scalar_one() for m in (MA, MA_GIU))
    chung = {'L': 'Thôn Một, Xã X, Tỉnh T', 'J': '02/01/1970'}
    nhat_ky.write(phien, None, 'sua', 'ra_soat_dong', d.id, after={**chung, 'H': TEN}, locality_id=db.id)
    nhat_ky.write(phien, None, 'sua', 'ra_soat_dong', d_giu.id, after={**chung, 'H': TEN + ' Anh'}, locality_id=db.id)
    nhat_ky.write(phien, None, 'sua', 'thon', 7, after={'ghi_chu': f'nhắc {TEN} Anh ở Thôn Một, Xã X, Tỉnh T'}, locality_id=db.id)
    phien.commit()
    nk_truoc = dict(phien.execute(select(M.AuditLog.id, M.AuditLog.sau).where(M.AuditLog.sau.is_not(None))).all())
    ls_truoc = dict(phien.execute(select(M.History.id, M.History.sau).where(M.History.ma_ho_so == MA_GIU)).all())
    assert ls_truoc
    r = _goi(may_khach, the_gioi['qt'], db.id)
    assert r.json()['dem']['dong_nhat_ky'] == 5                       # 4 của fixture + dòng vừa ghi cho dòng rà soát của hồ sơ này
    assert _goi(may_khach, the_gioi['qt'], db.id, thu=False).status_code == 200
    phien.expire_all()
    nk_sau = dict(phien.execute(select(M.AuditLog.id, M.AuditLog.sau).where(M.AuditLog.id.in_(nk_truoc))).all())
    mat = {i for i in nk_truoc if nk_sau[i] is None}
    assert len(mat) == 2 and all(TEN in str(nk_truoc[i]) and TEN + ' Anh' not in str(nk_truoc[i]) for i in mat)
    assert dict(phien.execute(select(M.History.id, M.History.sau).where(M.History.ma_ho_so == MA_GIU)).all()) == ls_truoc


@pytest.mark.chi_python('đọc kho tệp trên đĩa của tiến trình này')
def test_tep_dung_chung_dia_ban_khac_giu(may_khach, phien, the_gioi, kho):
    """Tệp CCCD của đơn mà địa bàn khác cũng đã tải lên: giữ (dòng tải lên + tệp), câu báo nói rõ; tệp còn lại xóa đủ."""
    db = the_gioi['db']
    khac = M.Locality(ma='tinh_t/xa_y', ten_tinh='Tỉnh T', ten_xa='Xã Y')
    phien.add(khac)
    phien.flush()
    don = phien.execute(select(M.RegistrationForm).where(M.RegistrationForm.ma == MA)).scalar_one()
    sha_cccd = phien.get(M.FileRecord, don.tep_cccd_id).sha256
    phien.add(M.UploadedFile(dia_ban_id=khac.id, tep_id=don.tep_cccd_id))
    phien.commit()
    r = _goi(may_khach, the_gioi['qt'], db.id, thu=False)
    assert r.status_code == 200, r.text
    assert (r.json()['dem']['tep_xoa'], r.json()['dem']['tep_giu']) == (4, 1)
    assert '1 tệp còn hồ sơ / địa bàn khác dùng' in r.json()['cau']
    assert kho.path_of(sha_cccd).is_file() and sum(kho.path_of(s).is_file() for s in the_gioi['sha']) == 1
    phien.expire_all()
    assert phien.get(M.RegistrationForm, don.id).tep_cccd_id is None
    assert phien.execute(select(func.count()).select_from(M.UploadedFile).where(M.UploadedFile.dia_ban_id == khac.id)).scalar() == 1


@pytest.mark.parametrize('ma', ['.', '...', '***', ' / '])
def test_ma_khoa_rong_bi_tu_choi(may_khach, the_gioi, ma):
    for thu in (True, False):
        r = may_khach.post(f'/api/v1/quan-tri/dia-ban/{the_gioi["db"].id}/xoa-ho-so', headers=the_gioi['qt'],
                           json={'ma': ma, 'ly_do': 'nhập nhầm', 'thu': thu})
        assert r.status_code == 422, r.text


def test_viec_ocr_mo_dung_toi_ma_thi_409(may_khach, phien, the_gioi):
    db = the_gioi['db']
    phien.add(M.Job(dia_ban_id=db.id, loai='ocr', tham_so={'ho_so': [{'id': 1, 'ma': MA_GIU, 'tep': []}]}))
    phien.add(M.Job(dia_ban_id=db.id, loai='ocr', trang_thai='xong', tham_so={'don_vi': 'Thôn Một'}))
    phien.commit()
    assert _goi(may_khach, the_gioi['qt'], db.id).status_code == 200            # việc của mã khác / việc đã xong: không chặn
    phien.add(M.Job(dia_ban_id=db.id, loai='ocr', trang_thai='dang_lam', tham_so={'nhom': [TN.error()[0].dossier_code_key(MA)]}))
    phien.commit()
    for thu in (True, False):
        r = _goi(may_khach, the_gioi['qt'], db.id, thu=thu)
        assert r.status_code == 409 and 'việc OCR' in r.json()['loi'], r.text
    phien.expire_all()
    assert phien.execute(select(M.ReviewRow).where(M.ReviewRow.ma_ho_so == MA)).scalar_one().gia_tri['H'] == TEN


def test_lich_su_van_ghi_khi_co_co(phien, the_gioi):
    """Cờ banin.an_danh không tắt lich_su_ghi: dòng có trong danh sách của cờ → dòng lịch sử bỏ trước / sau (còn ai, lúc, việc); dòng
    khác ghi đủ; sửa thẳng (không lượt) vẫn có cảnh báo sua_thang."""
    d, d_giu = (phien.execute(select(M.ReviewRow).where(M.ReviewRow.ma_ho_so == m)).scalar_one() for m in (MA, MA_GIU))
    phien.execute(text("SELECT set_config('banin.an_danh', :g, true)"), {'g': f',ra_soat_dong:{d.id},'})
    for r in (d, d_giu):
        phien.execute(text("UPDATE ra_soat_dong SET ghi_chu = 'đổi' WHERE id = :i"), {'i': r.id})
    ls = dict(phien.execute(select(M.History.ban_ghi_id, M.History.sau).where(M.History.bang == 'ra_soat_dong',
                                                                         M.History.viec == 'sua')).all())
    assert set(ls) == {d.id, d_giu.id} and ls[d.id] is None and ls[d_giu.id] == {'ghi_chu': 'đổi'}
    assert phien.execute(select(func.count()).select_from(M.AuditLog).where(M.AuditLog.hanh_dong == 'sua_thang')).scalar() >= 1
    phien.execute(text("SELECT set_config('banin.an_danh', '', true)"))


def test_thong_tin_chu_don_da_tu_dien_bo_noi_dung(may_khach, phien, the_gioi):
    """Đơn đã tự điền ô Thông tin chủ (don.dien_chu): các lần ghi ô đó ở thửa của đơn mà giá trị ĐÚNG BẰNG họ tên đơn (lich_su
    quy_chu_sua, nhật ký quy_chu) bị bỏ nội dung; cùng thửa nhưng tên khác, và thửa khác cùng tên giữ nguyên."""
    db = the_gioi['db']
    nd = phien.execute(select(M.User).where(M.User.email == 'qt@gmail.com')).scalar_one()
    cot = 'Thông tin chủ'
    phien.execute(text("SELECT set_config('banin.luot', 'l-quy-chu-tay', true)"))   # lượt riêng, không phải lượt ghi đơn
    q = M.OwnerAssignmentEdit(dia_ban_id=db.id, ma_to_thua='12_34', gia_tri={cot: 'Chủ cũ', 'Sheet': 'A'}, nguoi_dung_id=nd.id)
    khac = M.OwnerAssignmentEdit(dia_ban_id=db.id, ma_to_thua='12_99', gia_tri={cot: TEN, 'Sheet': 'A'}, nguoi_dung_id=nd.id)
    phien.add_all([q, khac])
    phien.flush()
    q.gia_tri, q.phien_ban = {cot: TEN, 'Sheet': 'A'}, 2                         # lần lưu đơn tự điền
    phien.flush()
    nhat_ky.write(phien, None, 'sua', 'quy_chu', '12_34', before={cot: 'Chủ trước nữa'}, after={cot: 'Chủ cũ'}, locality_id=db.id)
    nhat_ky.write(phien, None, 'sua', 'quy_chu', '12_99', before={cot: ''}, after={cot: TEN}, locality_id=db.id)
    nhat_ky.write(phien, None, 'sua', 'quy_chu', '12_34', before={cot: 'Chủ cũ'}, after={cot: TEN}, locality_id=db.id)
    don = phien.execute(select(M.RegistrationForm).where(M.RegistrationForm.ma == MA)).scalar_one()
    don.dien_chu = {'ten': TEN, 'thua': {'12_34': 'Chủ cũ'}}
    phien.commit()
    ls = dict(phien.execute(select(M.History.id, M.History.sau).where(M.History.bang == 'quy_chu_sua')).all())
    co_ten = {i for i, v in ls.items() if v and v.get(cot) == TEN}
    assert len(co_ten) == 2                                                    # 12_34 sửa thành TEN + 12_99 thêm với TEN
    assert _goi(may_khach, the_gioi['qt'], db.id).json()['dem']['dong_nhat_ky'] == 4 + 2  # + lich_su 12_34 + nhật ký `bo`
    assert _goi(may_khach, the_gioi['qt'], db.id, thu=False).status_code == 200
    phien.expire_all()
    nk = phien.execute(select(M.AuditLog.doi_tuong_id, M.AuditLog.truoc, M.AuditLog.sau).where(M.AuditLog.doi_tuong == 'quy_chu')
                       .order_by(M.AuditLog.id)).all()
    assert [(m, t is None, s is None) for m, t, s in nk] == [('12_34', False, False), ('12_99', False, False), ('12_34', True, True)]
    sau = {i: (v, m) for i, v, m in phien.execute(select(M.History.id, M.History.sau, M.History.ma).where(M.History.id.in_(ls)))}
    assert [m for i, (v, m) in sau.items() if v is None] == ['12_34']        # chỉ lần ghi TEN ở thửa của đơn
    assert all(v is not None for i, (v, m) in sau.items() if m == '12_99')


def test_dong_so_ghi_hai_ma_chi_bo_ma_nay(may_khach, phien, the_gioi):
    """Dòng sổ ghi cả mã hồ sơ khác (cùng ô, hay mã đơn ở ô Đơn ĐKĐĐ): chỉ bỏ mã này khỏi ô (giữ dấu ngăn gốc); ô mã hết mã thì bỏ cột
    đi cặp (Phiên ĐKĐĐ), tên tệp mang mã này bỏ cùng ô đã thu; Chủ sử dụng xác minh / tên tệp của hồ sơ kia và lịch sử dòng giữ nguyên."""
    db = the_gioi['db']
    giu = phien.execute(select(M.ParcelTracking).where(M.ParcelTracking.gia_tri['Hồ sơ GCN/GT'].astext == MA_GIU)).scalar_one()
    giu.gia_tri = {**giu.gia_tri, 'Hồ sơ GCN/GT': f'{MA_GIU}\n{MA}\nXY 5', 'Phiên GCN/GT': 'ocr_x', 'Đơn ĐKĐĐ': MA, 'Phiên ĐKĐĐ': 'ddk_x',
                   'Tên file GCN': f'{MA_GIU} - GCN.pdf', 'Tên file CCCD': f'{MA} - GT.pdf', 'Đã thu CCCD': 'Đã thu CCCD'}
    giu.khoa_tim += f' {MA}'.lower()                                         # máy chủ tính lại khóa tìm mỗi lần ghi
    phien.commit()
    ls_truoc = dict(phien.execute(select(M.History.id, M.History.sau).where(M.History.bang == 'theo_doi_thua',
                                                                           M.History.ban_ghi_id == giu.id)).all())
    r = _goi(may_khach, the_gioi['qt'], db.id)
    assert (r.json()['dem']['dong_so_theo_doi'], r.json()['dem']['dong_so_chung']) == (1, 1)
    assert _goi(may_khach, the_gioi['qt'], db.id, thu=False).status_code == 200
    phien.expire_all()
    g = phien.get(M.ParcelTracking, giu.id).gia_tri
    assert g == {'Hồ sơ GCN/GT': f'{MA_GIU}\nXY 5', 'Phiên GCN/GT': 'ocr_x', 'Chủ sử dụng xác minh': TEN_GIU, 'Diện tích': '100',
                 'Tên file GCN': f'{MA_GIU} - GCN.pdf'}
    assert MA.lower() not in phien.get(M.ParcelTracking, giu.id).khoa_tim.lower()
    ls_sau = dict(phien.execute(select(M.History.id, M.History.sau).where(M.History.id.in_(ls_truoc))).all())
    assert ls_sau == ls_truoc                                                  # lịch sử của dòng hồ sơ kia không bị bỏ


@pytest.mark.chi_python('đọc kho tệp trên đĩa của tiến trình này')
def test_xoa_dia_duoi_khoa_tep_giu_tep_vua_gui_lai(may_khach, phien, the_gioi, kho, app_thu, monkeypatch):
    """Tệp bỏ khỏi đĩa qua TN.xoa_tep_neu_bo (khóa theo sha256, xét lại dòng `tep`): tệp cùng nội dung vừa được gửi lại (có lại dòng
    `tep` sau commit) thì giữ; tệp khác xóa."""
    goc, giu = TN.delete_file_if_removed, []

    def xoa(nha_may, kho_, sha):
        if not giu:                                                   # gửi lại đúng tệp này ngay trước lúc dọn
            giu.append(sha)
            with nha_may.begin() as p:
                p.add(M.FileRecord(sha256=sha, co=1))
        return goc(nha_may, kho_, sha)
    monkeypatch.setattr(TN, 'delete_file_if_removed', xoa)
    assert _goi(may_khach, the_gioi['qt'], the_gioi['db'].id, thu=False).status_code == 200
    assert kho.path_of(giu[0]).is_file()
    assert [kho.path_of(s).is_file() for s in the_gioi['sha'] if s != giu[0]] == [False] * 4


@pytest.mark.chi_python('đọc kho tệp trên đĩa của tiến trình này')
def test_xoa_dia_qua_hang_viec_khi_bat(may_khach, phien, the_gioi, kho, monkeypatch):
    """TRUNG_TAM_NEN_HANG_VIEC=1: lệnh không xóa tệp trong tiến trình API mà xếp một việc delete_image (máy làm việc xóa — TN.lam_xoa_anh)."""
    from trung_tam import viec as V
    monkeypatch.setenv(V.JOB_QUEUE_BACKGROUND, '1')
    assert _goi(may_khach, the_gioi['qt'], the_gioi['db'].id, thu=False).status_code == 200
    assert all(kho.path_of(s).is_file() for s in the_gioi['sha'])
    phien.expire_all()
    v = phien.execute(select(M.Job).where(M.Job.loai == TN.JOB_KIND_DELETE_IMAGE)).scalar_one()
    assert sorted(v.tham_so['sha256']) == sorted(the_gioi['sha'])


def test_thong_tin_chu_don_da_huy_thua_da_bo_ten_cu(may_khach, phien, the_gioi):
    """Đơn đã Hủy trước khi Xóa (dien_chu đã trả), thửa đã bỏ khỏi đơn, tên cũ trước một lần Lưu thay đổi: các lần ghi ô Thông tin chủ
    CÙNG LƯỢT với một lần ghi đơn (lich_su của don_dkdd) mà giá trị đúng bằng một họ tên đơn từng mang → bỏ nội dung. Lần ghi ở lượt
    khác (người khác quy chủ tay cùng tên) và cùng lượt mà tên khác giữ nguyên."""
    db = the_gioi['db']
    cot, moi = 'Thông tin chủ', 'Nguyễn Văn Đổitên'
    nd = phien.execute(select(M.User).where(M.User.email == 'qt@gmail.com')).scalar_one()
    don = phien.execute(select(M.RegistrationForm).where(M.RegistrationForm.ma == MA)).scalar_one()

    def luot(ten):
        phien.execute(text("SELECT set_config('banin.luot', :l, true)"), {'l': ten})
    luot('l-luu')                                                       # lưu đơn: tự điền thửa 55_66 (sau đó bỏ khỏi đơn)
    q = M.OwnerAssignmentEdit(dia_ban_id=db.id, ma_to_thua='55_66', gia_tri={cot: TEN}, nguoi_dung_id=nd.id)
    phien.add_all([q, M.OwnerAssignmentEdit(dia_ban_id=db.id, ma_to_thua='55_67', gia_tri={cot: 'Chủ khác cùng lượt'}, nguoi_dung_id=nd.id)])
    don.so_thua = 2
    nhat_ky.write(phien, None, 'sua', 'quy_chu', '55_66', before={cot: ''}, after={cot: TEN}, locality_id=db.id)
    phien.commit()
    luot('l-doi-ten')                                                   # Lưu thay đổi: đổi tên → ô đổi theo
    don.ho_ten, q.gia_tri = moi, {cot: moi}
    phien.commit()
    luot('l-huy')                                                       # Hủy đơn: ô trả về trống
    don.trang_thai, don.dien_chu, q.gia_tri = 'huy', None, {cot: ''}
    nhat_ky.write(phien, None, 'sua', 'quy_chu', '55_66', before={cot: moi}, after={cot: ''}, locality_id=db.id)
    phien.commit()
    luot('l-nguoi-khac')                                                # quy chủ tay cùng tên, không gắn đơn
    phien.add(M.OwnerAssignmentEdit(dia_ban_id=db.id, ma_to_thua='77_88', gia_tri={cot: TEN}, nguoi_dung_id=nd.id))
    nhat_ky.write(phien, None, 'sua', 'quy_chu', '77_88', before={cot: ''}, after={cot: TEN}, locality_id=db.id)
    phien.commit()
    assert _goi(may_khach, the_gioi['qt'], db.id, thu=False).status_code == 200
    phien.expire_all()
    ls = phien.execute(select(M.History.ma, M.History.luot, M.History.truoc, M.History.sau).where(M.History.bang == 'quy_chu_sua')
                       .order_by(M.History.id)).all()
    assert [(m, lu, t is None and s is None) for m, lu, t, s in ls] == [
        ('55_66', 'l-luu', True), ('55_67', 'l-luu', False), ('55_66', 'l-doi-ten', True), ('55_66', 'l-huy', True),
        ('77_88', 'l-nguoi-khac', False)]
    nk = phien.execute(select(M.AuditLog.doi_tuong_id, M.AuditLog.sau).where(M.AuditLog.doi_tuong == 'quy_chu').order_by(M.AuditLog.id)).all()
    assert [(m, s is None) for m, s in nk] == [('55_66', True), ('55_66', True), ('77_88', False)]
