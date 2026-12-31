"""Cơ chế đồng bộ của máy chủ trung tâm (GĐ1, PR 3) trên tuyến mẫu địa bàn / thôn: khóa lạc quan, chống gửi trùng, nhật ký, sự kiện
SSE theo quyền, nhập địa bàn từ data/."""

import asyncio
import json

import pytest
from sqlalchemy import func, select, text

from trung_tam import dong_bo
from trung_tam import mo_hinh as M
from trung_tam.quan_tri import import_locality
from trung_tam.routers import su_kien as RSK


@pytest.fixture
def dia_ban(phien):
    db = M.Locality(ma='bac_ninh/cam_ly', ten_tinh='Bắc Ninh', ten_xa='Cẩm Lý', ma_xa='07519')
    phien.add(db)
    phien.commit()
    return db


def _them_thon(kh, h, db_id, ten='Trung Tâm', **kw):
    return kh.post(f'/api/v1/dia-ban/{db_id}/thon', headers=h, json={'ten': ten, **kw})


def _su_kien(kh, h, tu=0):
    r = kh.get(f'/api/v1/su-kien?tu={tu}&mot_lan=1', headers=h)
    assert r.status_code == 200 and r.headers['content-type'].startswith('text/event-stream')
    ds = []
    for khoi in r.text.split('\n\n'):
        dong = dict(x.split(': ', 1) for x in khoi.splitlines() if ': ' in x and not x.startswith(':'))
        if dong:
            ds.append({'id': int(dong['id']), 'loai': dong['event'], **json.loads(dong['data'])})
    return ds


# ------------------------------------------------------------------------------------------------------------ khóa lạc quan
def test_hai_nguoi_sua_cung_thon_nguoi_sau_nhan_409(may_khach, vao, dia_ban):
    a, b = vao('a@gmail.com', quyen={dia_ban.id: 'sua'}), vao('b@gmail.com', quyen={dia_ban.id: 'sua'})
    t = _them_thon(may_khach, a, dia_ban.id, to_ban_do=['012', '13', '13', ' ']).json()
    assert t['to_ban_do'] == ['12', '13'] and t['phien_ban'] == 1
    ra = may_khach.patch(f'/api/v1/thon/{t["id"]}', headers=a, json={'phien_ban': 1, 'to_ban_do': ['12', '13', '14']})
    rb = may_khach.patch(f'/api/v1/thon/{t["id"]}', headers=b, json={'phien_ban': 1, 'ten': 'Trung Tâm Mới'})
    assert ra.status_code == 200 and ra.json()['phien_ban'] == 2
    assert rb.status_code == 409 and rb.json()['ma'] == 'du_lieu_doi' and rb.json()['hien_tai']['to_ban_do'] == ['12', '13', '14']
    assert may_khach.patch(f'/api/v1/thon/{t["id"]}', headers=b, json={'phien_ban': 2, 'ten': 'Trung Tâm Mới'}).json()['phien_ban'] == 3


def test_xoa_thon_dung_phien_ban_va_con_trong_nhat_ky(phien, may_khach, vao, dia_ban):
    h = vao('a@gmail.com', quyen={dia_ban.id: 'sua'})
    t = _them_thon(may_khach, h, dia_ban.id, thon_cu={'Chợ Sa': ['5']}).json()
    may_khach.patch(f'/api/v1/thon/{t["id"]}', headers=h, json={'phien_ban': 1, 'thu_tu': 3})
    assert may_khach.delete(f'/api/v1/thon/{t["id"]}?phien_ban=1', headers=h).status_code == 409
    assert may_khach.delete(f'/api/v1/thon/{t["id"]}?phien_ban=2', headers=h).json() == {'ok': True, 'id': t['id']}
    assert may_khach.delete(f'/api/v1/thon/{t["id"]}?phien_ban=2', headers=h).status_code == 404
    xoa = phien.execute(select(M.AuditLog).where(M.AuditLog.hanh_dong == 'xoa')).scalar_one()
    assert xoa.truoc == {'ten': 'Trung Tâm', 'thu_tu': 3, 'to_ban_do': [], 'thon_cu': {'Chợ Sa': ['5']}}


def test_thon_cu_giu_thu_tu_gui_len(may_khach, vao, dia_ban):
    """17/11/2026: thôn cũ trả về đúng thứ tự đã gửi (không xếp lại theo độ dài tên như JSONB dạng object); PATCH chỉ đổi thứ tự cũng ghi."""
    h = vao('a@gmail.com', quyen={dia_ban.id: 'sua'})
    t = _them_thon(may_khach, h, dia_ban.id, thon_cu={'Xóm Dài Hơn': ['3'], 'Cũ': ['01']}).json()
    assert list(t['thon_cu'].items()) == [('Xóm Dài Hơn', ['3']), ('Cũ', ['1'])]
    r = may_khach.patch(f'/api/v1/thon/{t["id"]}', headers=h, json={'phien_ban': 1, 'thon_cu': {'Cũ': ['1'], 'Xóm Dài Hơn': ['3']}})
    assert r.status_code == 200 and list(r.json()['thon_cu']) == ['Cũ', 'Xóm Dài Hơn']
    r = may_khach.patch(f'/api/v1/thon/{t["id"]}', headers=h, json={'phien_ban': 2, 'thon_cu': {'Xóm Dài Hơn': ['3'], 'Giữa': [], 'Cũ': ['1']}})
    assert list(may_khach.get(f'/api/v1/dia-ban/{dia_ban.id}/thon', headers=h).json()[0]['thon_cu']) == ['Xóm Dài Hơn', 'Giữa', 'Cũ']


def test_trung_ten_thon_409_khong_hong_giao_dich(may_khach, vao, dia_ban):
    h = vao('a@gmail.com', quyen={dia_ban.id: 'sua'})
    _them_thon(may_khach, h, dia_ban.id, ten='Thôn  A ')
    r = _them_thon(may_khach, h, dia_ban.id, ten='Thôn A')
    assert r.status_code == 409 and r.json()['ma'] == 'da_co'
    b = _them_thon(may_khach, h, dia_ban.id, ten='Thôn B').json()
    assert may_khach.patch(f'/api/v1/thon/{b["id"]}', headers=h, json={'phien_ban': 1, 'ten': 'Thôn A'}).status_code == 409
    assert [t['ten'] for t in may_khach.get(f'/api/v1/dia-ban/{dia_ban.id}/thon', headers=h).json()] == ['Thôn A', 'Thôn B']


# ------------------------------------------------------------------------------------------------------------ chống gửi trùng
def test_gui_lai_cung_khoa_khong_tao_trung(phien, may_khach, vao, dia_ban):
    h = {**vao('a@gmail.com', quyen={dia_ban.id: 'sua'}), 'Idempotency-Key': 'k-123'}
    r1 = _them_thon(may_khach, h, dia_ban.id)
    r2 = _them_thon(may_khach, h, dia_ban.id)
    assert r1.status_code == r2.status_code == 201 and r1.json() == r2.json()
    assert r2.headers.get('Idempotent-Replayed') == 'true' and 'Idempotent-Replayed' not in r1.headers
    assert phien.execute(select(func.count()).select_from(M.Hamlet)).scalar() == 1
    assert phien.execute(select(func.count()).select_from(M.AuditLog).where(M.AuditLog.doi_tuong == 'thon')).scalar() == 1
    assert phien.execute(select(func.count()).select_from(M.Event).where(M.Event.doi_tuong == 'thon')).scalar() == 1
    r3 = _them_thon(may_khach, h, dia_ban.id, ten='Khác')
    assert r3.status_code == 422 and r3.json()['ma'] == 'khoa_lap_khac'


def test_lan_dau_loi_thi_gui_lai_duoc_lam_lai(phien, may_khach, vao, dia_ban):
    h = vao('a@gmail.com', quyen={dia_ban.id: 'sua'})
    _them_thon(may_khach, h, dia_ban.id)
    hk = {**h, 'Idempotency-Key': 'k-loi'}
    assert _them_thon(may_khach, hk, dia_ban.id).status_code == 409            # trùng tên: lỗi, chỗ giữ khóa rollback theo
    assert phien.execute(select(func.count()).select_from(M.ReplayLock).where(M.ReplayLock.khoa == 'k-loi')).scalar() == 0
    may_khach.delete(f'/api/v1/thon/{phien.execute(select(M.Hamlet.id)).scalar()}?phien_ban=1', headers=h)
    assert _them_thon(may_khach, hk, dia_ban.id).status_code == 201


def test_khoa_lap_qua_dai_bi_tu_choi(may_khach, vao, dia_ban):
    h = {**vao('a@gmail.com', quyen={dia_ban.id: 'sua'}), 'Idempotency-Key': 'x' * 101}
    assert _them_thon(may_khach, h, dia_ban.id).status_code == 422


# ------------------------------------------------------------------------------------------------------------ quyền
def test_quyen_xem_sua_theo_dia_ban(may_khach, vao, dia_ban):
    admin = vao('admin@gmail.com', 'admin')
    khac = may_khach.post('/api/v1/dia-ban', headers=admin, json={'ma': 'bac_ninh/viet_yen', 'ten_tinh': 'Bắc Ninh',
                                                                  'ten_xa': 'Việt Yên'}).json()
    xem = vao('xem@gmail.com', quyen={dia_ban.id: 'xem'})
    assert [d['ma'] for d in may_khach.get('/api/v1/dia-ban', headers=xem).json()] == ['bac_ninh/cam_ly']
    assert [d['ma'] for d in may_khach.get('/api/v1/dia-ban', headers=admin).json()] == ['bac_ninh/cam_ly', 'bac_ninh/viet_yen']
    assert may_khach.get(f'/api/v1/dia-ban/{dia_ban.id}/thon', headers=xem).status_code == 200
    assert may_khach.get(f'/api/v1/dia-ban/{khac["id"]}/thon', headers=xem).status_code == 403
    assert _them_thon(may_khach, xem, dia_ban.id).status_code == 403
    assert may_khach.post('/api/v1/dia-ban', headers=xem, json={'ma': 'a/b', 'ten_tinh': 'A', 'ten_xa': 'B'}).status_code == 403
    r = may_khach.post('/api/v1/dia-ban', headers=admin, json={'ma': 'bac_ninh/cam_ly', 'ten_tinh': 'X', 'ten_xa': 'Y'})
    assert r.status_code == 409 and r.json()['ma'] == 'da_co'
    r = may_khach.patch(f'/api/v1/dia-ban/{dia_ban.id}', headers=admin, json={'phien_ban': 1, 'ma_xa': '07520'})
    assert r.status_code == 200 and r.json()['ma_xa'] == '07520' and r.json()['ten_xa'] == 'Cẩm Lý'


# ------------------------------------------------------------------------------------------------------------ sự kiện
def test_su_kien_theo_quyen_va_con_tro(phien, may_khach, vao, dia_ban):
    admin = vao('admin@gmail.com', 'admin')
    nv = vao('nv@gmail.com')
    t = _them_thon(may_khach, admin, dia_ban.id).json()
    may_khach.patch(f'/api/v1/thon/{t["id"]}', headers=admin, json={'phien_ban': 1, 'thu_tu': 2})
    ds = _su_kien(may_khach, admin)
    assert [(s['loai'], s['doi_tuong']) for s in ds] == [('them', 'thon'), ('sua', 'thon')]
    assert ds[1]['du_lieu']['thu_tu'] == 2 and ds[1]['dia_ban_id'] == dia_ban.id and ds[0]['id'] < ds[1]['id']
    assert _su_kien(may_khach, admin, ds[0]['id'])[0]['id'] == ds[1]['id']                  # kết nối lại từ con trỏ
    assert _su_kien(may_khach, nv) == []                                                       # chưa có quyền địa bàn
    phien.add(M.LocalityPermission(nguoi_dung_id=phien.execute(select(M.User.id).where(M.User.email == 'nv@gmail.com'))
                            .scalar(), dia_ban_id=dia_ban.id, vai='xem'))
    phien.commit()
    assert len(_su_kien(may_khach, nv)) == 2
    r = may_khach.get('/api/v1/su-kien?mot_lan=1', headers={**admin, 'Last-Event-ID': str(ds[0]['id'])})
    assert f'id: {ds[1]["id"]}' in r.text and f'id: {ds[0]["id"]}\n' not in r.text
    assert may_khach.get('/api/v1/su-kien?mot_lan=1', headers=admin).text == ''                # không gửi tu: chỉ sự kiện mới


@pytest.mark.nhieu_ket_noi
@pytest.mark.chi_python('chạy thẳng bộ sinh SSE')
def test_luong_su_kien_ping_danh_thuc_va_het_phien(phien, app_thu, vao, dia_ban, monkeypatch):
    """Bộ sinh bất đồng bộ: im lặng → ping; sự kiện mới đánh thức ngay ở nhịp sau, sự kiện của địa bàn khác thì không tới; thiết bị bị thu
    hồi giữa chừng → het_phien rồi đóng; đóng xong không còn ai thì luồng canh tự dừng."""
    monkeypatch.setattr(RSK, 'POLL_INTERVAL_SECONDS', 0.05)
    khac = M.Locality(ma='t/khac', ten_tinh='T', ten_xa='Khác')
    phien.add(khac)
    h = vao('a@gmail.com', quyen={dia_ban.id: 'xem'})
    chuong, nha_may = app_thu.state.event_hub, app_thu.state.session_factory

    def phat(*ds):
        for i, db_id in ds:
            with nha_may.begin() as p:
                dong_bo.emit(p, 'them', 'thu', i, db_id)

    async def chay():
        luong = RSK.luong_su_kien(nha_may, chuong, h['Authorization'].split(' ', 1)[1], 0, False, ping=0.4)
        ra = [await anext(luong)]
        await asyncio.to_thread(phat, (1, dia_ban.id), (2, khac.id), (3, dia_ban.id))
        while len(ra) < 3 or ': ping' in ra[-1]:
            ra.append(await anext(luong))
        phien.execute(text('UPDATE thiet_bi SET thu_hoi_luc = now()'))
        phien.commit()
        return ra, [x async for x in luong]

    ra, con = asyncio.run(asyncio.wait_for(chay(), 20))
    assert ra[0] == ': ping\n\n'
    assert [json.loads(x.split('data: ')[1])['doi_tuong_id'] for x in ra if x.startswith('id: ')] == ['1', '3']
    assert con[-1] == 'event: het_phien\ndata: {}\n\n' and set(con[:-1]) <= {': ping\n\n'}
    canh = chuong._thread
    if canh is not None:
        canh.join(5)
    assert chuong._thread is None and not chuong._listeners


@pytest.mark.nhieu_ket_noi
@pytest.mark.chi_python('chạy thẳng bộ sinh SSE')
def test_luong_su_kien_khong_ngu_quen_khi_su_kien_den_giua_luc_doc(phien, app_thu, vao, dia_ban, monkeypatch):
    """Sự kiện commit ngay SAU lần đọc mà trước khi luồng ngủ: vẫn tới ở nhịp sau."""
    monkeypatch.setattr(RSK, 'POLL_INTERVAL_SECONDS', 0.05)
    h = vao('a@gmail.com', quyen={dia_ban.id: 'xem'})
    nha_may, doc_that, lan = app_thu.state.session_factory, RSK._read_once, []

    def doc(*a):
        kq = doc_that(*a)
        if len(lan) < 5:
            lan.append(1)
            with nha_may.begin() as p:
                dong_bo.emit(p, 'them', 'thu', len(lan), dia_ban.id)
        return kq

    monkeypatch.setattr(RSK, '_read_once', doc)

    async def chay():
        luong = RSK.luong_su_kien(nha_may, app_thu.state.event_hub, h['Authorization'].split(' ', 1)[1], 0, False, ping=30)
        ra = [await anext(luong) for _ in range(5)]
        await luong.aclose()
        return ra

    ra = asyncio.run(asyncio.wait_for(chay(), 20))
    assert [json.loads(x.split('data: ')[1])['doi_tuong_id'] for x in ra] == ['1', '2', '3', '4', '5']


@pytest.mark.nhieu_ket_noi
@pytest.mark.chi_python('xen vào giữa lượt hỏi của luồng canh')
def test_luong_vao_giua_luot_hoi_cua_luong_canh_khong_bo_lo_su_kien(phien, app_thu, vao, dia_ban, monkeypatch):
    """Luồng B mở (đọc lần đầu chưa có gì) đúng lúc luồng canh đã chụp danh sách mà chưa hỏi CSDL, sự kiện commit trước câu hỏi: luồng canh
    thấy id mới nhưng B không có trong danh sách đã chụp — B vẫn phải được đánh thức (trước: chờ tới sự kiện sau mới nhận)."""
    import threading
    monkeypatch.setattr(RSK, 'POLL_INTERVAL_SECONDS', 0.05)
    h = vao('a@gmail.com', quyen={dia_ban.id: 'xem'})
    chuoi, nha_may, chuong = h['Authorization'].split(' ', 1)[1], app_thu.state.session_factory, app_thu.state.event_hub
    chan, trong_hoi, tiep, hoi_that = threading.Event(), threading.Event(), threading.Event(), chuong._poll

    def hoi(cac_bam):
        if chan.is_set():
            chan.clear()
            trong_hoi.set()
            assert tiep.wait(10)
        return hoi_that(cac_bam)
    monkeypatch.setattr(chuong, '_poll', hoi)

    def phat():
        with nha_may.begin() as p:
            dong_bo.emit(p, 'them', 'thu', 1, dia_ban.id)

    def moi_nhat():
        with nha_may() as p:
            return dong_bo.latest_event_id(p)

    async def chay():
        tu = await asyncio.to_thread(moi_nhat)
        a = RSK.luong_su_kien(nha_may, chuong, chuoi, tu, False, ping=30)
        ta = asyncio.ensure_future(anext(a))                # A giữ luồng canh chạy
        await asyncio.sleep(0.3)
        chan.set()
        assert await asyncio.to_thread(trong_hoi.wait, 5)   # luồng canh đã chụp [A], đang chờ trước câu hỏi
        b = RSK.luong_su_kien(nha_may, chuong, chuoi, tu, False, ping=30)
        tb = asyncio.ensure_future(anext(b))
        while len(chuong._listeners) < 2:
            await asyncio.sleep(0.01)
        await asyncio.sleep(0.3)                            # B đã đọc lần đầu (chưa có gì), đang ngủ
        await asyncio.to_thread(phat)
        tiep.set()
        try:
            return await asyncio.wait_for(asyncio.shield(tb), 3)
        finally:
            for t, g in ((ta, a), (tb, b)):
                t.cancel()
                await asyncio.gather(t, return_exceptions=True)
                await g.aclose()

    ra = asyncio.run(asyncio.wait_for(chay(), 20))
    assert json.loads(ra.split('data: ')[1])['doi_tuong_id'] == '1'


def test_phat_su_kien_giu_khoa_tu_van_toi_commit(phien):
    dong_bo.emit(phien, 'them', 'thu', 1)
    assert phien.execute(text("SELECT count(*) FROM pg_locks WHERE locktype = 'advisory' AND pid = pg_backend_pid()")).scalar() == 1


# ------------------------------------------------------------------------------------------------------------ nhật ký (admin)
def test_xem_nhat_ky_loc_va_chi_admin(may_khach, vao, dia_ban):
    admin = vao('admin@gmail.com', 'admin')
    t = _them_thon(may_khach, admin, dia_ban.id).json()
    may_khach.patch(f'/api/v1/thon/{t["id"]}', headers=admin, json={'phien_ban': 1, 'thu_tu': 5})
    nk = may_khach.get(f'/api/v1/nhat-ky?doi_tuong=thon&dia_ban_id={dia_ban.id}', headers=admin).json()
    assert [d['hanh_dong'] for d in nk] == ['sua', 'them'] and nk[0]['truoc']['thu_tu'] == 0 and nk[0]['sau']['thu_tu'] == 5
    assert may_khach.get(f'/api/v1/nhat-ky?truoc_id={nk[0]["id"]}&doi_tuong=thon', headers=admin).json()[0]['id'] == nk[1]['id']
    assert may_khach.get('/api/v1/nhat-ky', headers=vao('nv@gmail.com')).status_code == 403


# ------------------------------------------------------------------------------------------------------------ nhập địa bàn từ data/
def test_nhap_dia_ban_tu_data_chay_lai_khong_trung(phien, tmp_path):
    goc = tmp_path / 'du_an'
    db_dir = goc / 'data' / 'tinh_t' / 'xa_p'
    db_dir.mkdir(parents=True)
    thon = {'thon': ['Thôn A', 'Thôn B'], 'to_ban_do': {'Thôn A': ['01', '2']}, 'thon_cu': {'Thôn B': {'Cũ Một': ['3']}}}
    (db_dir / 'thon.json').write_text(json.dumps(thon, ensure_ascii=False), encoding='utf-8')
    (db_dir / 'dia_ban.json').write_text(json.dumps({'ma_xa': '01234', 'ten': ['Tỉnh T', 'Xã P']}, ensure_ascii=False),
                                         encoding='utf-8')
    kq = import_locality(phien, 'tinh_t/xa_p', goc)
    assert kq == {'dia_ban': 'them', 'them': ['Thôn A', 'Thôn B'], 'sua': [], 'chi_trong_csdl': []}
    db = phien.execute(select(M.Locality)).scalar_one()
    assert (db.ten_tinh, db.ten_xa, db.ma_xa) == ('Tỉnh T', 'Xã P', '01234')
    a, b = phien.execute(select(M.Hamlet).order_by(M.Hamlet.thu_tu)).scalars().all()
    assert a.to_ban_do == ['1', '2'] and b.thon_cu == {'Cũ Một': ['3']} and b.thu_tu == 1
    assert import_locality(phien, 'tinh_t/xa_p', goc) == {'dia_ban': None, 'them': [], 'sua': [], 'chi_trong_csdl': []}
    thon['thon'] = ['Thôn A']
    thon['to_ban_do']['Thôn A'] = ['1', '2', '7']
    (db_dir / 'thon.json').write_text(json.dumps(thon, ensure_ascii=False), encoding='utf-8')
    assert import_locality(phien, 'tinh_t/xa_p', goc) == {'dia_ban': None, 'them': [], 'sua': ['Thôn A'], 'chi_trong_csdl': ['Thôn B']}
    assert phien.execute(select(M.Hamlet.phien_ban).where(M.Hamlet.ten == 'Thôn A')).scalar() == 2
    assert phien.execute(select(func.count()).select_from(M.Event)).scalar() == 4             # địa bàn + 2 thôn + 1 lần sửa
    with pytest.raises(SystemExit):
        import_locality(phien, 'Tinh T/xa', goc)
