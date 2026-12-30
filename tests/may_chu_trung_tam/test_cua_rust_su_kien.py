"""Luồng sự kiện GET /api/v1/su-kien qua cửa Rust (rust/crates/may_chu/src/su_kien.rs) trùng máy chủ Python (routers/su_kien.py): mã,
header, từng byte của luồng (`mot_lan`, con trỏ `tu` / Last-Event-ID, trang 200 sự kiện, quyền địa bàn), luồng đang mở nhận sự kiện theo thứ
tự và quyền đọc lại mỗi lần, hết phiên, nhiều luồng cùng lúc không giữ kết nối CSDL; và một vòng của máy thợ thật (trung_tam/tho.py) qua
cửa. Bỏ qua khi chưa dựng nhị phân banin-may-chu."""

import json
import socket
import time

import httpx
import pytest
from sqlalchemy import text
from sqlalchemy.orm import sessionmaker

from trung_tam import dong_bo
from trung_tam import mo_hinh as M
from trung_tam.cau_hinh import Config

from . import http_that, so_cua
from .test_cua_rust import Cua, _nhi_phan, _phien

SK = '/api/v1/su-kien'


class May:
    pass


@pytest.fixture(scope='module')
def may(engine_thu, url_thu, tmp_path_factory):
    if not _nhi_phan():
        pytest.skip('chưa dựng nhị phân banin-may-chu (cargo build trong rust/)')
    if http_that.bat():
        pytest.skip('chế độ HTTP thật dùng máy chủ khác')
    tm = tmp_path_factory.mktemp('cua_rust_su_kien')
    dist = tm / 'dist'
    dist.mkdir()
    (dist / 'index.html').write_text('<html></html>', encoding='utf-8')
    m = May()
    m.engine, m.ten = engine_thu, http_that.kiem_csdl_thu(url_thu)
    m.nha_may = sessionmaker(bind=engine_thu, expire_on_commit=False)
    cau_hinh = Config(db_url=url_thu, web_dist=str(dist), old_web_dist=str(dist))
    bien = http_that.bien_may_chu(cau_hinh, tm)
    cum = http_that.CumMayChu(tm)
    m.cua = None
    try:
        m.cong_py = cum.cong(cau_hinh)
        m.py_goc = f'http://127.0.0.1:{m.cong_py}'
        m.cua = Cua(m.cong_py, {**bien, 'BANIN_CUA_TAT': 'rust ghi *'}, tm / 'cua.log')
        m.py = httpx.Client(base_url=m.py_goc, headers=so_cua.CUNG_HOST, timeout=60, limits=httpx.Limits(max_keepalive_connections=20, keepalive_expiry=1.0))
        m.rs = httpx.Client(base_url=m.cua.goc, headers=so_cua.CUNG_HOST, timeout=60, limits=httpx.Limits(max_keepalive_connections=20, keepalive_expiry=1.0))
        yield m
        m.py.close()
        m.rs.close()
    finally:
        if m.cua is not None:
            m.cua.dong()
        cum.dong()
        http_that.don_bang(engine_thu, m.ten)


# Giá trị JSONB viết lạ (số 1.10, 1e2, -0, chữ điều khiển, khóa có dấu nháy) — json.dumps của Python viết lại; khúc SSE phải trùng từng byte
DU_LIEU = ['{"a": 1.10, "b": [1e2, -0, "x\\u0001é\\n"], "c": null, "d\\"": {"z": 0.000001, "y": 1e-7, "x": 12345678901234567890}}',
           'null', None, '[]', '"chữ"', '{"viec": {"id": 5, "tham_so": {}, "qua_han": false, "giay": 3.0}}']


@pytest.fixture
def du(may):
    """Người, địa bàn, phiên; sự kiện: chung / địa bàn 0 / địa bàn 1 với du_lieu lạ, và 450 sự kiện địa bàn 0 (qua trang 200)."""
    http_that.don_bang(may.engine, may.ten)
    c = {}
    with may.nha_may.begin() as p:
        nd = {}
        for ten, vai, khoa in (('admin', 'admin', False), ('nv', 'nhan_vien', False), ('nv2', 'nhan_vien', False), ('khoa', 'nhan_vien', True)):
            nd[ten] = M.User(email=f'{ten}@gmail.com', vai=vai, khoa=khoa)
            p.add(nd[ten])
        db = [M.Locality(ma=f'tinh/xa_{i}', ten_tinh='Tỉnh', ten_xa=f'Xã {i}') for i in range(2)]
        p.add_all(db)
        p.flush()
        p.add(M.LocalityPermission(nguoi_dung_id=nd['nv'].id, dia_ban_id=db[0].id, vai='xem'))
        phien = {'admin': _phien(p, nd['admin']), 'nv': _phien(p, nd['nv']), 'nv_web': _phien(p, nd['nv'], 'web'), 'nv2': _phien(p, nd['nv2']),
                 'khoa': _phien(p, nd['khoa']), 'tho': _phien(p, nd['admin'], 'tho')}
        for i, dl in enumerate(DU_LIEU):
            for dia_ban in (None, db[0].id, db[1].id):
                p.execute(text('INSERT INTO su_kien (dia_ban_id, loai, doi_tuong, doi_tuong_id, du_lieu) VALUES (:d, :l, :o, :i, CAST(:j AS jsonb))'),
                          {'d': dia_ban, 'l': ('them', 'sua', 'xoa')[i % 3], 'o': 'thu "lạ"\t', 'i': None if i == 2 else f'{i}\n"', 'j': dl})
        p.execute(text("INSERT INTO su_kien (dia_ban_id, loai, doi_tuong, doi_tuong_id, du_lieu) "
                       "SELECT :d, 'sua', 'viec', g::text, jsonb_build_object('so', g, 'thuc', g / 7.0) FROM generate_series(1, 450) g"),
                  {'d': db[0].id})
    c['db'] = [d.id for d in db]
    c['nd'] = {k: v.id for k, v in nd.items()}
    c['h'] = {k: {'Authorization': f'Bearer {v["chuoi"]}'} for k, v in phien.items()}
    c['chuoi'] = {k: v['chuoi'] for k, v in phien.items()}
    c['tb'] = {k: v['tb'] for k, v in phien.items()}
    c['h'][None] = {}
    return c


def _so(may, duong, dau, mong='rust'):
    a, b = may.py.get(duong, headers=dau), may.rs.get(duong, headers=dau)
    lech = so_cua.so(a, b)
    assert not lech, (duong, lech)
    assert a.content == b.content, duong
    assert b.headers.get('x-banin-cua', 'python') == mong, (duong, b.status_code, b.text[:300])
    return b


@pytest.mark.parametrize('ai', ['admin', 'nv', 'nv2', 'nv_web'])
def test_mot_lan_trung_tung_byte(may, du, ai):
    h = du['h'][ai]
    b = _so(may, f'{SK}?tu=0&mot_lan=1', h)
    assert b.headers['content-type'] == 'text/event-stream; charset=utf-8'
    so_su_kien = b.text.count('\nevent: ')
    assert so_su_kien == {'admin': 468, 'nv': 462, 'nv2': 6, 'nv_web': 462}[ai]
    for q in ('?mot_lan=1', '?tu=5&mot_lan=true', '?tu=999999999&mot_lan=1', '?tu=17&mot_lan=1'):
        _so(may, SK + q, h)
    for gt in ('3', '3x', '', 'abc', '-1', '0012'):
        _so(may, f'{SK}?mot_lan=1', {**h, 'Last-Event-ID': gt})
    _so(may, f'{SK}?tu=10&mot_lan=1', {**h, 'Last-Event-ID': '2'})


@pytest.mark.parametrize('ai, duong, mong', [
    (None, f'{SK}?mot_lan=1', 'rust'), ('khoa', f'{SK}?mot_lan=1', 'rust'), ('tho', f'{SK}?mot_lan=1', 'rust'),
    ('admin', f'{SK}?tu=x&mot_lan=1', 'python'), ('admin', f'{SK}?tu=-1&mot_lan=1', 'python'), ('admin', f'{SK}?mot_lan=yes', 'python'),
    ('admin', f'{SK}?tu=1&tu=2&mot_lan=1', 'python'), ('admin', f'{SK}?tu=&mot_lan=1', 'python'),
])
def test_loi_mo_va_dang_la_nhu_python(may, du, ai, duong, mong):
    _so(may, duong, du['h'][ai], mong)


def test_last_event_id_chu_so_la_thi_nhuong(may, du):
    r = http_that.goi('GET', f'{may.cua.goc}{SK}?mot_lan=1', headers={**du['h']['admin'], 'Last-Event-ID': '²'.encode('latin-1')})
    assert 'x-banin-cua' not in r.headers


# ------------------------------------------------------------------------------------------------------------ luồng đang mở
def _mo(goc, chuoi, tu=None, last=None):
    host, cong = goc.removeprefix('http://').split(':')
    s = socket.create_connection((host, int(cong)), 10)
    q = '' if tu is None else f'?tu={tu}'
    them = '' if last is None else f'Last-Event-ID: {last}\r\n'
    s.sendall(f'GET {SK}{q} HTTP/1.1\r\nHost: so-cua.test\r\nAuthorization: Bearer {chuoi}\r\n{them}\r\n'.encode())
    return _Luong(s)


class _Luong:
    """Một kết nối SSE thô: `nd` = mọi byte đã đọc."""

    def __init__(self, s):
        self.s, self.nd = s, b''

    def close(self):
        self.s.close()


def _doc_toi(lu, dau_hieu, giay=15):
    het = time.monotonic() + giay
    while dau_hieu not in lu.nd:
        assert time.monotonic() < het, (dau_hieu, lu.nd[-300:])
        lu.s.settimeout(max(het - time.monotonic(), 0.01))
        khuc = lu.s.recv(65536)
        if not khuc:
            break
        lu.nd += khuc
    return lu.nd


def _du_lieu(nd):
    """Các dòng `data:` của luồng (bỏ khung chunked, ping)."""
    return [json.loads(d[6:]) for d in nd.decode('utf-8', 'replace').split('\n') if d.startswith('data: {"doi_tuong"')]


def _phat(may, *cap):
    with may.nha_may.begin() as p:
        for doi_tuong_id, dia_ban in cap:
            dong_bo.emit(p, 'them', 'thu', doi_tuong_id, dia_ban, {'n': doi_tuong_id, 'x': 1.5})


def test_luong_mo_nhan_theo_thu_tu_quyen_doc_lai_va_het_phien(may, du):
    """Cùng một kịch bản trên luồng mở thẳng vào Python và qua cửa: mọi dòng data trùng nhau."""
    db0, db1 = du['db']
    luong = {k: _mo(g, du['chuoi']['nv']) for k, g in (('py', may.py_goc), ('rs', may.cua.goc))}
    for s in luong.values():
        assert b'200 OK' in _doc_toi(s, b'\r\n\r\n')
    assert b'x-banin-cua: rust' in luong['rs'].nd and b'x-banin-cua' not in luong['py'].nd
    time.sleep(1.5)                                     # luồng canh đã có mốc
    _phat(may, ('a1', db0), ('b1', db1), ('c1', None))
    for s in luong.values():
        _doc_toi(s, b'"c1"')
    # quyền đọc lại ở mỗi lần đọc: thêm quyền địa bàn 1 → sự kiện sau của địa bàn 1 tới ngay
    with may.nha_may.begin() as p:
        p.add(M.LocalityPermission(nguoi_dung_id=du['nd']['nv'], dia_ban_id=db1, vai='xem'))
    _phat(may, ('b2', db1))
    for s in luong.values():
        _doc_toi(s, b'"b2"')
    # tạo việc qua tuyến ghi Python (sự kiện trong cùng giao dịch) rồi qua cửa (bản Rust ghi)
    for kh in (may.py, may.rs):
        r = kh.post(f'/api/v1/dia-ban/{db0}/viec', headers=du['h']['admin'], json={'loai': 'thu', 'tham_so': {'a': 1}})
        assert r.status_code == 201
    het = time.monotonic() + 10
    for s in luong.values():
        while s.nd.count(b'"doi_tuong": "viec"') < 2:
            assert time.monotonic() < het, s.nd[-300:]
            s.s.settimeout(max(het - time.monotonic(), 0.01))
            s.nd += s.s.recv(65536)
    time.sleep(2)
    with may.nha_may.begin() as p:
        p.execute(text('UPDATE thiet_bi SET thu_hoi_luc = now() WHERE id = :t'), {'t': du['tb']['nv']})
    for s in luong.values():
        _doc_toi(s, b'event: het_phien')
    dl = {k: _du_lieu(s.nd) for k, s in luong.items()}
    assert dl['py'] == dl['rs']
    ten = [d['doi_tuong_id'] for d in dl['rs']]
    assert ten[:3] == ['a1', 'c1', 'b2'] and 'b1' not in ten and len([d for d in dl['rs'] if d['doi_tuong'] == 'viec']) == 2
    for s in luong.values():
        s.close()


def test_luong_noi_lai_tu_last_event_id(may, du):
    _phat(may, ('m1', du['db'][0]))
    with may.engine.connect() as kn:
        cuoi = kn.execute(text('SELECT max(id) FROM su_kien')).scalar()
    ra = []
    for goc in (may.py_goc, may.cua.goc):
        s = _mo(goc, du['chuoi']['admin'], last=cuoi - 3)
        _doc_toi(s, f'id: {cuoi}\n'.encode())
        ra.append(_du_lieu(s.nd))
        s.close()
    assert ra[0] == ra[1] and len(ra[1]) == 3


def _cua_dang_giu(may):
    with may.engine.connect() as kn:
        return kn.execute(text("SELECT count(*) FROM pg_stat_activity WHERE application_name = 'banin-may-chu' AND datname = current_database() "
                               "AND state <> 'idle'")).scalar()


def test_nhieu_luong_mo_cung_luc_khong_giu_ket_noi(may, du):
    """100 app mở luồng qua cửa cùng lúc: tuyến khác vẫn trả lời nhanh, không kết nối nào của cửa đứng giữ; sự kiện tới mọi luồng theo
    thứ tự; thu hồi thiết bị → mọi luồng nhận het_phien."""
    luc = time.monotonic()
    ds = [_mo(may.cua.goc, du['chuoi']['nv']) for _ in range(100)]
    try:
        do = []
        for _ in range(5):
            t = time.monotonic()
            assert may.rs.get('/api/v1/dia-ban', headers=du['h']['admin']).status_code == 200
            do.append(time.monotonic() - t)
        for s in ds:
            assert b'200 OK' in _doc_toi(s, b'\r\n\r\n')
        assert max(do) < 2 and time.monotonic() - luc < 10, do
        het = time.monotonic() + 15          # hosted chậm hơn máy chính: chờ cửa nhả kết nối thay vì chốt cứng 1,5 giây (Kiểm tổng #753: còn 1)
        while _cua_dang_giu(may) and time.monotonic() < het:
            time.sleep(0.25)
        assert _cua_dang_giu(may) == 0
        _phat(may, *[(f'n{i}', du['db'][0]) for i in range(3)])
        for s in ds:
            assert [d['doi_tuong_id'] for d in _du_lieu(_doc_toi(s, b'"n2"'))] == ['n0', 'n1', 'n2']
        with may.nha_may.begin() as p:
            p.execute(text('UPDATE thiet_bi SET thu_hoi_luc = now() WHERE id = :t'), {'t': du['tb']['nv']})
        for s in ds:
            _doc_toi(s, b'event: het_phien')
    finally:
        for s in ds:
            s.close()


def test_khach_ngat_thi_bo_dang_ky(may, du):
    """Khách đóng kết nối: luồng của cửa kết thúc (không còn đánh thức / không gửi vào kết nối chết) — yêu cầu sau vẫn bình thường."""
    ds = [_mo(may.cua.goc, du['chuoi']['admin']) for _ in range(20)]
    for s in ds:
        _doc_toi(s, b'\r\n\r\n')
        s.close()
    _phat(may, ('sau', None))
    time.sleep(1.5)
    r = may.rs.get(f'{SK}?tu=0&mot_lan=1', headers=du['h']['nv2'])
    assert r.status_code == 200 and r.headers['x-banin-cua'] == 'rust' and b'"sau"' in r.content
    assert 'luồng sự kiện ngắt' not in may.cua.nhat_ky.read_text('utf-8')


# ------------------------------------------------------------------------------------------------------------ máy thợ thật qua cửa
def test_may_tho_that_mot_vong_qua_cua(may, du, monkeypatch):
    """trung_tam/tho.py (vòng nhận việc của máy thợ) nói chuyện với cửa, mọi tuyến ghi của nó do bản Rust làm: báo thông tin → nhận →
    gia hạn → nhật ký trực tiếp → báo xong; việc hỏng → báo lỗi thử lại tới hết 3 lượt nhận → `loi`."""
    from trung_tam import tho

    db0 = du['db'][0]
    for ts in ({'a': 1}, {'hong': True}):
        r = may.py.post(f'/api/v1/dia-ban/{db0}/viec', headers=du['h']['admin'], json={'loai': 'thu_tho', 'tham_so': ts})
        assert r.status_code == 201

    def lam(mc, v, giu, kho_dem, **_):
        if v['tham_so'].get('hong'):
            raise RuntimeError('hỏng thử')
        giu.report(30, 'Nửa đường')
        giu.extend_lease_now()
        giu.write('dòng 1\n')
        giu.write('dòng 2')
        giu.extend_lease_now()
        mc.done(v, {'ok': True, 'giay': 1.5})
        return 'xong'

    monkeypatch.setitem(tho.HANDLERS, 'thu_tho', lam)
    monkeypatch.setattr(tho, 'machine_name', lambda: {'ten_may': 'MAY-THU'})
    ai_tra_loi = []
    kh = httpx.Client(base_url=may.cua.goc, headers={**so_cua.CUNG_HOST, 'Authorization': f'Bearer {du["chuoi"]["tho"]}'}, timeout=60,
                      event_hooks={'response': [lambda r: ai_tra_loi.append((r.request.method, r.request.url.path, r.status_code,
                                                                               r.headers.get('x-banin-cua', 'python')))]}, limits=httpx.Limits(max_keepalive_connections=20, keepalive_expiry=1.0))
    with kh:
        assert tho.loop(tho.Server(kh), ['thu_tho'], None, one_time=True) == 0
    assert all(ai == 'rust' and ma < 400 for _, _, ma, ai in ai_tra_loi), ai_tra_loi
    duong = {(pt, d.rsplit('/', 1)[-1]) for pt, d, _, _ in ai_tra_loi}
    assert {('PUT', 'thong-tin'), ('POST', 'nhan'), ('POST', 'gia-han'), ('POST', 'nhat-ky'), ('POST', 'xong'), ('POST', 'loi')} <= duong
    with may.engine.connect() as kn:
        viec = kn.execute(text("SELECT tham_so ->> 'hong', trang_thai, so_lan_nhan, ket_qua, nhat_ky_truc_tiep::text, tien_do FROM viec "
                               "WHERE loai = 'thu_tho' ORDER BY id")).all()
        nguon = kn.execute(text("SELECT DISTINCT nguon FROM nhat_ky WHERE doi_tuong = 'viec' AND hanh_dong <> 'them'")).scalars().all()
        thong_tin = kn.execute(text('SELECT thong_tin FROM thiet_bi WHERE id = :t'), {'t': du['tb']['tho']}).scalar()
    assert viec == [(None, 'xong', 1, {'ok': True, 'giay': 1.5}, 'null', 100), ('true', 'loi', 3, None, None, 0)], viec
    assert nguon == ['ocr'] and thong_tin['ten_may'] == 'MAY-THU' and thong_tin['loai'] == ['thu_tho']
