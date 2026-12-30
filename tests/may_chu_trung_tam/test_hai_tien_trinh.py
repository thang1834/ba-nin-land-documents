"""Hai tiến trình máy chủ trung tâm chạy cùng lúc trên một CSDL (docs/may-chu-trung-tam.md mục 11): trạng thái chung nằm ở CSDL, khóa giữa
các tiến trình, luồng sự kiện mở hàng loạt và tuyến nhận tệp không giữ kết nối CSDL. Dữ liệu giả."""

import hashlib
import json
import socket
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy import select, text
from sqlalchemy.orm import sessionmaker

from tests.may_chu_trung_tam.test_bao_cao_drive import CHU, GiaDrive
from tests.may_chu_trung_tam.test_chia_gop import BANG, _bang_tra_ve, _chia, _dong_db, _nap, _so, _zip, du_lieu  # noqa: F401 (fixture)
from tests.may_chu_trung_tam.test_tiep_nhan import _jpeg, _tao
from trung_tam import bao_cao_drive as BCD
from trung_tam import dang_lam as DL
from trung_tam import dong_bo
from trung_tam import khoa_chung as KC
from trung_tam import mo_hinh as M
from trung_tam import tripod as KT
from trung_tam import ve_tai as VT
from trung_tam.kho_tep import FileStore

from .conftest import HTTP

pytestmark = pytest.mark.nhieu_ket_noi


@pytest.fixture
def kho(goc_may_chu, app_thu):
    k = FileStore(goc_may_chu / 'kho_tep')
    app_thu.state.file_store = k
    return k


@pytest.fixture
def dia_ban(phien):
    db = M.Locality(ma='t/x', ten_tinh='T', ten_xa='Xã X')
    phien.add(db)
    phien.flush()
    phien.add(M.Hamlet(dia_ban_id=db.id, ten='Thôn Một'))
    phien.commit()
    return db


@pytest.fixture
def kh2(khach_moi, may_hai):
    """Máy khách của tiến trình thứ hai — gọi kh2() sau khi test đã đặt cấu hình."""
    return lambda: khach_moi(app=may_hai())


def _cho(dk, giay=15):
    han = time.monotonic() + giay
    while not dk():
        assert time.monotonic() < han, 'quá giờ chờ'
        time.sleep(0.03)


def _song_song(*viec):
    with ThreadPoolExecutor(len(viec)) as ex:
        return [f.result(30) for f in [ex.submit(v) for v in viec]]


# ------------------------------------------------------------------------------------------------------------ trạng thái chung
def test_dang_lam_thay_nhau_qua_hai_tien_trinh(may_khach, kh2, vao, phien, dia_ban):
    po = M.OcrSession(dia_ban_id=dia_ban.id, ma='ocr_a')
    phien.add(po)
    phien.commit()
    a, b = vao('an@gmail.com', quyen={dia_ban.id: 'sua'}), vao('binh@gmail.com', quyen={dia_ban.id: 'sua'})
    k2, duong = kh2(), f'/api/v1/dia-ban/{dia_ban.id}/dang-lam'

    def mo(kh, h, ho_so):
        r = kh.put(duong, headers=h, json={'tab': 't', 'phien_ocr_id': po.id, 'ma_ho_so': ho_so})
        assert r.status_code == 200, r.text
        return [(n['ten'], n['ma_ho_so']) for n in r.json()['nguoi']]

    assert mo(may_khach, a, 'HS1') == []
    assert mo(k2, b, 'HS2') == [('an', 'HS1')]
    assert mo(may_khach, a, 'HS3') == [('binh', 'HS2')]
    assert k2.delete(duong, headers=a, params={'tab': 't'}).status_code == 204        # rời trang qua tiến trình kia
    assert mo(k2, b, 'HS2') == []


def test_dang_lam_hai_tab_het_han_cung_quay_lai_khong_khoa_cheo(phien, engine_thu):
    """Hai tab cùng quay lại sau khi đã quá hạn, mỗi bên ghi dòng mình rồi dọn dòng quá hạn: dòng bên kia đang giữ thì bỏ qua (không khóa
    chéo); bên kia vừa bị dọn dòng thì chờ bên này commit rồi ghi lại."""
    P = sessionmaker(bind=engine_thu)

    def muc(t):
        return DL.Entry('An', 3, 'p', 'b', t, t)
    with P.begin() as p:
        for t in 'abcd':
            DL.set_entry(p, 1, 7, t, muc(t))
        p.execute(text("UPDATE dang_lam SET luc = luc - interval '1 hour'"))
    p1, p2 = P(), P()
    try:
        for p in (p1, p2):
            p.execute(text("SET LOCAL lock_timeout = '5s'"))
        DL.set_entry(p1, 1, 7, 'a', muc('a'))                     # dọn luôn b, c, d (chưa ai giữ)
        xong = threading.Event()
        t = threading.Thread(target=lambda: (DL.set_entry(p2, 1, 7, 'b', muc('b')), xong.set()))
        t.start()
        assert not xong.wait(0.5)                           # b đang bị p1 xóa: chờ p1
        p1.commit()
        assert xong.wait(5)
        p2.commit()
        t.join(5)
        with P.begin() as p:
            p.execute(text("UPDATE dang_lam SET luc = luc - interval '1 hour'"))
        DL.set_entry(p1, 1, 7, 'c', muc('c'))                     # p1 giữ c (mới), dọn a, b
        DL.set_entry(p2, 1, 7, 'd', muc('d'))                     # a, b đang bị p1 giữ: bỏ qua, không chờ
        p2.commit()
        p1.commit()
    finally:
        p1.close()
        p2.close()
    with P() as p:
        assert [m.tab for m in DL.of_locality(p, 1)] == ['c', 'd']


def test_ve_tai_cap_o_tien_trinh_nay_dung_o_tien_trinh_kia_nhieu_lan(may_khach, kh2, vao, du_lieu, kho):  # noqa: F811
    db, po = du_lieu
    sua = vao('a@gmail.com', quyen={db.id: 'sua'})
    lan = _chia(may_khach, sua, po)['lan_chia']
    duong = f'/api/v1/phien-ocr/{po.id}/chia-gop/{lan["id"]}/ve-tai'
    k2 = kh2()
    ve = may_khach.post(duong, headers=sua, json={'phan': 'Phần 1'}).json()['duong']
    kq = _song_song(*[lambda kh=kh: (lambda r: (r.status_code, r.content))(kh.get(ve)) for kh in (may_khach, k2, may_khach, k2)])
    assert [m for m, _ in kq] == [200] * 4 and len({nd for _, nd in kq}) == 1                    # cả hai tiến trình ra đúng một gói
    # vé loại này không dùng được ở tuyến khác, và vẫn còn để dùng đúng chỗ
    ve = k2.post(duong, headers=sua, json={'phan': 'Phần 1'}).json()['duong']
    assert may_khach.get(ve.replace('tai-zip-chia', 'tai-zip-ho-so')).status_code == 404
    assert may_khach.get(ve).status_code == 200


def test_ve_tai_nhieu_ket_noi_cung_doc_duoc_den_het_han(phien, engine_thu):
    P = sessionmaker(bind=engine_thu)
    with P.begin() as p:
        ve = VT.issue_ticket(p, 'thu', {'a': 1}, 60)
        cu = VT.issue_ticket(p, 'thu', {'a': 2}, -1)

    def lay():
        with P() as p:
            return VT.read_ticket(p, ve, 'thu')
    assert _song_song(*[lay] * 4) == [{'a': 1}] * 4
    with P() as p:
        assert VT.read_ticket(p, cu, 'thu') is None and VT.read_ticket(p, ve, 'khac') is None and VT.read_ticket(p, 've-la', 'thu') is None
        VT.issue_ticket(p, 'thu', {}, 60)                # cấp vé mới dọn vé quá hạn của mọi người
        p.commit()
        assert len(p.execute(select(M.DownloadTicket)).scalars().all()) == 2


def test_gop_so_sanh_o_tien_trinh_nay_ghi_o_tien_trinh_kia(phien, may_khach, kh2, vao, du_lieu, kho, tmp_path):  # noqa: F811
    db, po = du_lieu
    sua = vao('a@gmail.com', quyen={db.id: 'sua'})
    lan = _chia(may_khach, sua, po, [{'ten': 'Phần 1', 'ma': ['HS1']}])['lan_chia']
    tv = _bang_tra_ve(_zip(may_khach, sua, po, lan, 'Phần 1'), tmp_path, sua={'HS1#1': {'H': 'TÊN MỚI'}}, xoa=['HS1#2'])
    token = _nap(may_khach, sua, po, tv).json()['token']
    tk = _so(may_khach, sua, po, token)['thong_ke']
    assert tk['tu_gop'] == 1
    k2, duong = kh2(), f'/api/v1/phien-ocr/{po.id}/chia-gop/ghi'
    # lỗi thì kết quả so còn nguyên: phiên đang OCR Ép chạy lại (423) rồi ghi lại được; hai lệnh ghi cùng lúc chỉ một lệnh ghi
    v = M.Job(dia_ban_id=db.id, loai='ocr', khoa_trung='ocr:x', trang_thai='dang_lam', tham_so={'phien': po.ma, 'nhom': [], 'force': True, 'bang': BANG})
    phien.add(v)
    phien.commit()
    ma1 = k2.post(duong, headers=sua, json={'token': token, 'chon': {}}).status_code
    phien.delete(v)
    phien.commit()
    ma = _song_song(*[lambda kh=kh: kh.post(duong, headers=sua, json={'token': token, 'chon': {}}).status_code for kh in (may_khach, k2)])
    assert (sorted(ma) if ma1 != 200 else [ma1]) in ([200, 409], [200])
    assert _dong_db(phien, 'HS1#1').gia_tri['H'] == 'TÊN MỚI' and _dong_db(phien, 'HS1#2') is None
    assert phien.execute(select(M.MergeLedgerResult)).scalars().all() == []


def test_tripod_dien_thoai_o_tien_trinh_nay_may_tinh_o_tien_trinh_kia(may_khach, kh2, vao, dia_ban, kho):
    nv = vao('nv@gmail.com', quyen={dia_ban.id: 'sua'})
    dt = vao('nv@gmail.com', thiet_bi={'ten': 'Điện thoại giá', 'loai': 'android'})
    k2, duong = kh2(), f'/api/v1/dia-ban/{dia_ban.id}/tripod'
    hs = _tao(may_khach, nv, dia_ban.id)
    assert may_khach.post(f'{duong}/bat', headers=dt, json={'rong': 3000, 'cao': 4000}).status_code == 200
    kq = {}
    th_dt = threading.Thread(target=lambda: kq.update(l=may_khach.get(f'{duong}/lenh', headers=dt).json()))
    th_dt.start()
    assert k2.get(duong, headers=nv).json()['san_sang']
    # hai máy tính (hai tiến trình) bấm Chụp cùng lúc: một lệnh một lúc
    th = [threading.Thread(target=lambda i=i, kh=kh: kq.update({i: kh.post(f'{duong}/chup', headers=nv, json={'ho_so_id': hs['id'], 'loai': 'GCN'})}))
          for i, kh in enumerate((k2, may_khach))]
    luc = time.monotonic()
    for t in th:
        t.start()
    th_dt.join(10)
    assert time.monotonic() - luc < 2                       # lệnh tới điện thoại trong vài nhịp hỏi CSDL, không phải hết lượt chờ 25 giây
    l = kq['l']['lenh']
    assert l['kieu'] == 'ho_so'
    r = k2.post(f'/api/v1/tripod/lenh/{l["id"]}/anh', headers=dt, files={'anh': ('a.jpg', _jpeg(), 'image/jpeg')})
    assert r.status_code == 200, r.text
    for t in th:
        t.join(10)
    ma = sorted(kq[i].status_code for i in (0, 1))
    assert ma == [200, 409] and {kq[0].json().get('ma'), kq[1].json().get('ma')} == {None, 'dang_chup'}
    ok = next(kq[i].json() for i in (0, 1) if kq[i].status_code == 200)
    assert ok['trang']['loai'] == 'GCN' and ok['thiet_bi'] == 'Điện thoại giá'
    assert k2.get(duong, headers=nv).json()['dang_chup'] is False


def test_tripod_lenh_va_dien_thoai_cua_tien_trinh_da_chet_tu_het(phien, engine_thu):
    """Tiến trình chờ ảnh chết giữa chừng: lệnh quá hạn không chặn lệnh sau, ảnh của nó không được nhận; tiến trình giữ lượt hỏi của điện
    thoại chết: quá ALIVE_SECONDS giây không nhịp thì không còn sẵn sàng. Lệnh đang mở chỉ giao một lần dù hai lượt hỏi cùng lúc."""
    P = sessionmaker(bind=engine_thu)
    TP, tb = KT.TP, {'id': 5, 'ten': 'ĐT'}
    with P.begin() as p:
        KT.enable(p, 1, 7, tb)
        cu = KT.command_out(p, 1, 7, 'ho_so', {'ho_so_id': 1}, 'x')

    def hoi():
        with P.begin() as p:
            return KT.ask(p, 1, 7, 5)
    assert sorted(l is not None for _, l in _song_song(hoi, hoi, hoi)) == [False, False, True]
    with P() as p, pytest.raises(TP.Capturing):
        KT.command_out(p, 1, 7, 'ho_so', {}, 'y')
    with P.begin() as p:
        p.execute(text("UPDATE tripod SET lenh_luc = lenh_luc - interval '1 minute'"))
        with pytest.raises(TP.HetHan):
            KT.command_of(p, cu, 5)
        moi = KT.command_out(p, 1, 7, 'ho_so', {}, 'y')
    KT.done(P, cu, {'muon': 1})                               # kết quả muộn của lệnh cũ không vào lệnh mới
    with P.begin() as p:
        assert KT.result(p, 1, 7, moi) == (False, None, '', 'ĐT') and KT.result(p, 1, 7, cu)[0] is False
        KT.remove_command(p, moi)
        p.execute(text("UPDATE tripod SET lan_cuoi = lan_cuoi - interval '10 seconds'"))
        assert KT.summary(p, 1, 7)['san_sang'] is False
        with pytest.raises(TP.NotReady):
            KT.command_out(p, 1, 7, 'ho_so', {}, 'z')
        KT.disable(p, 1, 7, 5)
        assert KT.ask(p, 1, 7, 5) == (False, None) and KT.summary(p, 1, 7)['thiet_bi'] is None


# ------------------------------------------------------------------------------------------------------------ khóa Google Sheet
class DriveCham(GiaDrive):
    """Drive thấy tệp mới tạo muộn (files.list chưa có) và tải lên chậm."""

    def __init__(self):
        super().__init__()
        self.luc_tao = {}

    def files_list(self, q, **kw):
        return [f for f in super().files_list(q, **kw) if time.monotonic() - self.luc_tao.get(f['id'], 0) > 1]

    def create(self, meta, fields=None):
        r = super().create(meta)
        self.luc_tao[r['id']] = time.monotonic()
        return r

    def upload(self, *a, **kw):
        time.sleep(0.2)
        return super().upload(*a, **kw)

    def create_permission(self, *a, **kw):
        time.sleep(0.2)
        return super().create_permission(*a, **kw)


@pytest.fixture
def nhu_hai_tien_trinh(monkeypatch):
    """Bỏ khóa trong tiến trình: chỉ còn khóa của PostgreSQL phân xử, như hai tiến trình."""
    monkeypatch.setattr(BCD, '_lock_for', lambda key: threading.Lock())


def test_hai_tien_trinh_cung_tao_chi_mot_sheet(phien, engine_thu, nhu_hai_tien_trinh):
    dr, dem = DriveCham(), []

    def dua(dau):
        def ban():
            dem.append(dau)
            return dau, lambda: dau.encode()
        return lambda: BCD.sync_shared(engine_thu, dr, 'banin_thu', 71, 'Xã X', 'Sheet thử', ban)
    ids = _song_song(dua('a'), dua('a'), dua('a'), dua('a'))
    (id_s, f), = dr.sheet()
    assert set(ids) == {id_s} and dr.so_tai_len == 1 and f['du_lieu'] == b'a' and len(dem) == 4
    _song_song(dua('b'), dua('b'))
    (_, f), = dr.sheet()
    assert f['du_lieu'] == b'b' and dr.so_tai_len == 2
    assert BCD.has_sheet(engine_thu, dr, 'banin_thu', 71) and not BCD.has_sheet(engine_thu, dr, 'banin_thu', 72)
    # hai loại Sheet của một xã tạo cùng lúc: một thư mục "0. Bảng theo dõi"
    _song_song(*[lambda k=k: BCD.sync_shared(engine_thu, dr, k, 73, 'Xã Y', k, lambda: ('d', lambda: b'd')) for k in ('banin_l1', 'banin_l2')])
    assert len([1 for t in dr.tep.values() if t['name'] == 'Xã Y']) == 1


def test_ban_nho_sheet_qua_han_thi_tim_lai_tren_drive(phien, engine_thu):
    dr = GiaDrive()

    def dua():
        return BCD.sync_shared(engine_thu, dr, 'banin_thu', 74, 'Xã X', 'S', lambda: ('a', lambda: b'a'))
    id_s = dua()
    dr.tep[id_s]['trashed'] = True                          # người dùng bỏ Sheet vào thùng rác
    assert dua() == id_s                                    # bản nhớ còn hạn
    phien.execute(text("UPDATE sheet_nho SET luc = luc - interval '2 hours'"))
    phien.commit()
    assert dua() != id_s


def test_hai_tien_trinh_cung_chia_se_mot_thu(phien, engine_thu):
    dr = DriveCham()
    id_s = dr.create({'name': 's', 'mimeType': BCD.MIME_SHEET})['id']
    kq = _song_song(*[lambda: BCD.add_viewer(engine_thu, dr, id_s, 'x@gmail.com', True)] * 3)
    assert sorted(kq) == [False, False, True] and dr.thu == [(id_s, 'x@gmail.com')]
    assert sorted(_song_song(*[lambda: BCD.remove_viewer(engine_thu, dr, id_s, 'x@gmail.com')] * 2)) == [False, True]
    assert [p['emailAddress'] for p in dr.tep[id_s]['quyen']] == [CHU]


def _giet(engine, kn):
    """Cắt kết nối kn từ phía PostgreSQL (tiến trình chết / CSDL khởi động lại)."""
    pid = kn.execute(text('SELECT pg_backend_pid()')).scalar()
    with engine.connect() as k:
        assert k.execute(text('SELECT pg_terminate_backend(:p)'), {'p': pid}).scalar()
        _cho(lambda: k.execute(text('SELECT count(*) FROM pg_stat_activity WHERE pid = :p'), {'p': pid}).scalar() == 0)


def test_khoa_nha_khi_loi_va_khi_tien_trinh_giu_chet(engine_thu):
    with pytest.raises(ZeroDivisionError):
        with KC.keep(engine_thu, 'thu', 1):
            1 / 0  # noqa: B018 — cố ý ném lỗi trong khối giữ khóa
    vao_duoc = threading.Event()

    def ke_tiep():
        with KC.keep(engine_thu, 'thu', 1):
            vao_duoc.set()
    with pytest.raises(Exception):                          # noqa: B017 — kết nối bị cắt: câu kế tiếp của bên giữ báo lỗi
        with KC.keep(engine_thu, 'thu', 1) as kn:
            t = threading.Thread(target=ke_tiep)
            t.start()
            assert not vao_duoc.wait(0.3)
            _giet(engine_thu, kn)
            assert vao_duoc.wait(5)                         # khóa nhả theo kết nối, không chờ bên giữ
            kn.execute(text('SELECT 1'))
    t.join(5)
    assert KC.lock_number('a', 1) != KC.lock_number('a', 2) and KC.lock_number('nen') == int.from_bytes(hashlib.sha256(b'banin:nen').digest()[:8], 'big', signed=True)


def test_luong_nen_chi_mot_tien_trinh_va_thay_khi_tien_trinh_giu_chet(engine_thu, app_thu, monkeypatch, request):
    a, b = KC.Alone(engine_thu, 'thu_nen'), KC.Alone(engine_thu, 'thu_nen')
    try:
        assert [a.is_alone(), b.is_alone(), a.is_alone(), b.is_alone()] == [True, False, True, False]
        _giet(engine_thu, a._connection)                            # a mất kết nối: b thay, a thôi
        assert [b.is_alone(), a.is_alone(), b.is_alone()] == [True, False, True]
        b.release()
        assert sum(_song_song(a.is_alone, b.is_alone)) == 1
    finally:
        a.release()
        b.release()


@pytest.mark.chi_python('chạy thẳng vòng của luồng nền')
def test_vong_nen_chi_chay_khi_giu_khoa(app_thu, monkeypatch):
    from trung_tam import lich_bao_cao_ngay, phan_loai_sheet, so_theo_doi_sheet

    class Dung(BaseException):
        pass
    cac = (lich_bao_cao_ngay, phan_loai_sheet, so_theo_doi_sheet)
    khac = KC.Alone(app_thu.state.engine, 'nen')
    for giu, mong in ((khac, 0), (None, 1)):
        if giu is not None:
            assert giu.is_alone()
        for mod in cac:
            lan, ngu = [], []
            monkeypatch.setattr(mod, 'chay_mot_luot', lan.append)

            def nghi(_, ngu=ngu):
                ngu.append(1)
                if len(ngu) == 2:
                    raise Dung
            monkeypatch.setattr(mod.time, 'sleep', nghi)
            with pytest.raises(Dung):
                (mod._vong if mod is so_theo_doi_sheet else mod._loop)(app_thu)
            monkeypatch.undo()
            assert len(lan) == mong, mod.__name__
        khac.release()
    app_thu.state.background_lock.release()


# ------------------------------------------------------------------------------------------------------------ luồng sự kiện, tuyến nhận tệp
def _gui(dia_chi, dau, than=b''):
    s = socket.create_connection(dia_chi, 10)
    s.sendall(dau.replace('\n', '\r\n').encode() + than)
    return s


def _doc_toi(s, dau_hieu, giay=30):
    """Đọc tới khi thấy dau_hieu (bytes) → mọi thứ đã đọc."""
    s.settimeout(giay)
    nd = b''
    while dau_hieu not in nd:
        khuc = s.recv(65536)
        if not khuc:
            break
        nd += khuc
    return nd


def _dang_trong_giao_dich(engine):
    with engine.connect() as k:
        return k.execute(text("SELECT count(*) FROM pg_stat_activity WHERE datname = current_database() AND state LIKE 'idle in transaction%' "
                              'AND pid <> pg_backend_pid()')).scalar()


def test_nhieu_luong_su_kien_mo_cung_luc_tuyen_khac_van_tra_loi(phien, app_thu, may_khach, dia_chi, vao, dia_ban, engine_thu):
    """100 app mở luồng sự kiện cùng một lúc (máy chủ vừa khởi động lại), bể 10 kết nối: trước đây cả máy chủ đứng tới hết hạn 30 giây."""
    h = vao('a@gmail.com', quyen={dia_ban.id: 'sua'})
    dc = dia_chi(app_thu)
    dau = f'GET /api/v1/su-kien HTTP/1.1\nHost: x\nAuthorization: {h["Authorization"]}\n\n'
    luc = time.monotonic()
    ds = [_gui(dc, dau) for _ in range(100)]
    try:
        do = []
        for _ in range(5):
            t = time.monotonic()
            assert may_khach.get('/api/v1/dia-ban', headers=h).status_code == 200
            do.append(time.monotonic() - t)
        for s in ds:
            assert b'200 OK' in _doc_toi(s, b'\r\n\r\n')
        assert max(do) < 5 and time.monotonic() - luc < 15
        _cho(lambda: _dang_trong_giao_dich(engine_thu) == 0)                    # đang mở mà không giữ giao dịch nào
        for i in range(3):
            with sessionmaker(bind=engine_thu).begin() as p:
                dong_bo.emit(p, 'them', 'thu', i, dia_ban.id)
        for s in ds:
            nd = _doc_toi(s, b'"doi_tuong_id": "2"')
            thu_tu = [json.loads(d[6:])['doi_tuong_id'] for d in nd.decode().splitlines() if d.startswith('data: ')]
            assert thu_tu == ['0', '1', '2']
        phien.execute(text('UPDATE thiet_bi SET thu_hoi_luc = now()'))
        phien.commit()
        for s in ds:
            assert b'event: het_phien' in _doc_toi(s, b'event: het_phien')
    finally:
        for s in ds:
            s.close()


def test_mo_luong_su_kien_kiem_dang_nhap_nhu_moi_tuyen(may_khach, vao, phien, dia_ban):
    assert may_khach.get('/api/v1/su-kien?mot_lan=1').json()['ma'] == 'chua_dang_nhap'
    h = vao('a@gmail.com', quyen={dia_ban.id: 'xem'})
    assert may_khach.get('/api/v1/su-kien?mot_lan=1', headers=h).status_code == 200
    phien.execute(text('UPDATE nguoi_dung SET khoa = true'))
    phien.commit()
    assert may_khach.get('/api/v1/su-kien?mot_lan=1', headers=h).json()['ma'] == 'chua_duoc_cap'


def test_mo_luong_khong_cho_yeu_cau_khac_cua_cung_may(may_khach, vao, engine_thu, phien, dia_ban):
    """Yêu cầu khác của cùng thiết bị đang giữ dòng thiet_bi (vd đồng bộ Sheet hàng chục giây): mốc lần dùng cuối bỏ qua, không chờ."""
    h = vao('a@gmail.com', quyen={dia_ban.id: 'xem'})
    phien.execute(text("UPDATE thiet_bi SET dung_cuoi_luc = now() - interval '1 hour'"))
    phien.commit()
    with engine_thu.connect() as kn:
        kn.execute(text('SELECT id FROM thiet_bi FOR UPDATE'))
        t = time.monotonic()
        assert may_khach.get('/api/v1/su-kien?mot_lan=1', headers=h).status_code == 200
        assert time.monotonic() - t < 5
        kn.rollback()
    assert may_khach.get('/api/v1/toi', headers=h).status_code == 200
    with engine_thu.connect() as kn:
        assert kn.execute(text("SELECT count(*) FROM thiet_bi WHERE dung_cuoi_luc > now() - interval '1 minute'")).scalar() == 1


def test_tuyen_nhan_tep_khong_giu_ket_noi_va_ngat_giua_chung_khong_500(phien, app_thu, may_khach, dia_chi, vao, kho, du_lieu, engine_thu, caplog):  # noqa: F811
    """15 lượt gửi tệp dở dang cùng lúc (mạng chậm) — hơn số kết nối của bể: tuyến khác vẫn trả lời, không giao dịch nào mở; ngắt giữa
    chừng thì máy chủ không ghi lỗi, gửi lại được."""
    db, po = du_lieu
    h = vao('a@gmail.com', 'admin')
    dc = dia_chi(app_thu)
    sha = hashlib.sha256(b'x' * 1000).hexdigest()
    duong = [f'/api/v1/dia-ban/{db.id}/tep/{sha}', f'/api/v1/nhap/tep/{sha}', f'/api/v1/dia-ban/{db.id}/tep-excel?ten=a.xlsx',
             f'/api/v1/dia-ban/{db.id}/ho-so-quet/zip?don_vi=Thon', f'/api/v1/phien-ocr/{po.id}/chia-gop/nap?ten=a.xlsx']
    ds = [_gui(dc, f'PUT {d} HTTP/1.1\nHost: x\nAuthorization: {h["Authorization"]}\nContent-Length: 1000\n\n', b'x' * 10) for d in duong * 3]
    try:
        time.sleep(1.5)
        assert _dang_trong_giao_dich(engine_thu) == 0
        t = time.monotonic()
        assert may_khach.get('/api/v1/dia-ban', headers=h).status_code == 200 and time.monotonic() - t < 5
    finally:
        for s in ds:
            s.close()
    time.sleep(0.5)
    assert may_khach.get('/api/v1/dia-ban', headers=h).status_code == 200
    nhat_ky = '\n'.join(f.read_text('utf-8', 'replace') for f in app_thu.state.cum.thu_muc.glob('*.log')) if HTTP else caplog.text
    assert 'ClientDisconnect' not in nhat_ky
    r = may_khach.put(duong[0], headers=h, content=b'x' * 1000)
    assert r.status_code == 200 and r.json()['moi'] is True, r.text
    assert may_khach.put(duong[2], headers=h, content=b'PK-gia').status_code == 200
    nk = phien.execute(select(M.AuditLog).where(M.AuditLog.doi_tuong == 'tep_dia_ban')).scalar_one()
    assert nk.nguoi_dung_id is not None and nk.email == 'a@gmail.com'           # ngữ cảnh lịch sử còn sau khi trả kết nối
    assert phien.execute(select(M.UploadedFile)).scalars().all()
