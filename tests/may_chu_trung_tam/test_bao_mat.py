"""Lớp bảo mật chung của máy chủ trung tâm (trung_tam/bao_mat.py): IP thật sau Caddy, giới hạn tần suất đăng nhập (429), chặn thân quá
lớn (413), header bảo mật. Giới hạn đăng nhập đếm ở CSDL (bảng gioi_han_dang_nhap — cần CSDL thử, fixture app_csdl; chạy được sau cửa Rust:
cửa chuyển hai tuyến đăng nhập sang Python); phần còn lại không cần CSDL: app thật dựng với engine không kết nối — chỉ gọi tuyến trả lời
trước khi chạm CSDL (404, trang đầu)."""

import asyncio
import json
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, Response
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text

from trung_tam import bao_mat
from trung_tam import mo_hinh as M
from trung_tam.bao_mat import CSP_WEB, SecurityLayer, real_ip
from trung_tam.cau_hinh import Config

from .conftest import HTTP

URL_GIA = 'postgresql+psycopg://khong_co@127.0.0.1:1/khong_co'


@pytest.fixture
def app_that(request):
    if HTTP:
        return request.getfixturevalue('khach_moi')
    from trung_tam.ung_dung import create_app
    return create_app(Config(db_url=URL_GIA), engine=create_engine(URL_GIA))


@pytest.fixture
def app_csdl(khach_moi, app_thu):
    """Như app_that nhưng trên CSDL thử: tuyến đăng nhập đếm số lần ở CSDL trước khi tới tuyến."""
    return khach_moi if HTTP else app_thu


def _khach(app, ip='127.0.0.1'):
    return app() if HTTP else TestClient(app, raise_server_exceptions=False, client=(ip, 50000))


# ------------------------------------------------------------------------------------------------------------ IP thật
@pytest.mark.parametrize('client, xff, ip', [
    ('127.0.0.1', '203.0.113.7', '203.0.113.7'),
    ('127.0.0.1', '1.1.1.1, 203.0.113.7', '203.0.113.7'),       # phần trước do máy khách tự ghi — chỉ tin phần Caddy thêm (cuối)
    ('::1', '2001:db8::5', '2001:db8::5'),
    ('127.0.0.1', '', '127.0.0.1'),                             # gọi thẳng trên máy (không qua Caddy)
    ('198.51.100.9', '203.0.113.7', '198.51.100.9'),            # không phải proxy tin được → bỏ header giả
])
def test_ip_that(client, xff, ip):
    headers = [(b'x-forwarded-for', xff.encode())] if xff else []
    assert real_ip({'type': 'http', 'client': (client, 1), 'headers': headers}) == ip


# ------------------------------------------------------------------------------------------------------------ giới hạn tần suất
def test_gioi_han_cua_so_truot(phien):
    """Cửa sổ trượt trên giờ của CSDL: lùi các lần đã ghi thay cho chờ đồng hồ chạy."""
    def thu(ip='1.1.1.1'):
        return bao_mat.collect(phien, '/a', ip, number_time=3, of_number=60)

    def lui(giay):
        phien.execute(text("UPDATE gioi_han_dang_nhap SET lan = ARRAY(SELECT x - make_interval(secs => :g) FROM unnest(lan) x), "
                           "luc = luc - make_interval(secs => :g)"), {'g': giay})

    assert [thu() for _ in range(3)] == [0, 0, 0]
    assert thu() == pytest.approx(60, abs=2)                    # lần thứ 4 trong cửa sổ: chờ tới khi lần đầu ra khỏi cửa sổ
    assert thu('2.2.2.2') == 0                                  # IP khác đếm riêng
    assert bao_mat.collect(phien, '/b', '1.1.1.1', number_time=3, of_number=60) == 0       # tuyến khác đếm riêng
    lui(30)
    assert thu() == pytest.approx(30, abs=2)
    lui(31)
    assert thu() == 0                                           # các lần trước đã ra khỏi cửa sổ
    lui(61)
    thu('3.3.3.3')
    bao_mat.clean(phien, of_number=60)                               # dọn dòng có lần cuối đã ra khỏi cửa sổ, giữ dòng vừa ghi
    assert {(g.tuyen, g.ip) for g in phien.query(M.LoginRateLimit)} == {('/a', '3.3.3.3')}


def test_dang_nhap_qua_10_lan_mot_phut_thi_429(app_csdl):
    kh = _khach(app_csdl)
    a = {'X-Forwarded-For': '203.0.113.7'}
    for _ in range(bao_mat.NUMBER_TIME):
        assert kh.post('/api/v1/dang-nhap/google', json={}, headers=a).status_code == 422
    r = kh.post('/api/v1/dang-nhap/google', json={}, headers=a)
    assert r.status_code == 429
    assert r.json()['ma'] == 'qua_nhieu_lan' and 'đợi' in r.json()['loi']
    assert 1 <= int(r.headers['retry-after']) <= bao_mat.OF_NUMBER_SECONDS
    # IP khác, tuyến đăng nhập khác: đếm riêng
    assert kh.post('/api/v1/dang-nhap/google', json={}, headers={'X-Forwarded-For': '203.0.113.8'}).status_code == 422
    assert kh.post('/api/v1/dang-nhap/ma-ghep', json={}, headers=a).status_code == 422


@pytest.mark.nhieu_ket_noi
def test_hai_tien_trinh_dem_chung(khach_moi, may_hai):
    """Hai tiến trình máy chủ trên một CSDL (hai bản Python, hay hai cửa Rust — cửa chuyển tuyến đăng nhập sang Python của nó): giới hạn
    tính chung, không rộng gấp đôi; gửi dồn cùng lúc vào cả hai thì cũng chỉ đúng SO_LAN lần lọt (khóa dòng)."""
    ip = {'X-Forwarded-For': '203.0.113.20'}
    k1, k2 = khach_moi(ip), khach_moi(ip, app=may_hai())

    def goi(kh):
        return kh.post('/api/v1/dang-nhap/google', json={}).status_code
    with ThreadPoolExecutor(8) as ex:
        kq = list(ex.map(goi, [k1, k2] * bao_mat.NUMBER_TIME))
    assert sorted(kq) == [422] * bao_mat.NUMBER_TIME + [429] * bao_mat.NUMBER_TIME
    assert goi(k1) == goi(k2) == 429


def test_429_co_header_cors_cho_trang_trong_app(app_csdl):
    kh = _khach(app_csdl)
    h = {'X-Forwarded-For': '203.0.113.9', 'Origin': 'http://127.0.0.1:8501'}
    for _ in range(bao_mat.NUMBER_TIME):
        kh.post('/api/v1/dang-nhap/ma-ghep', json={}, headers=h)
    r = kh.post('/api/v1/dang-nhap/ma-ghep', json={}, headers=h)
    assert r.status_code == 429
    assert r.headers['access-control-allow-origin'] == 'http://127.0.0.1:8501'


def _dang_nhap(kh, ip, **them):
    return kh.post('/api/v1/dang-nhap/ma-ghep', json={}, headers={'X-Forwarded-For': ip, **them})


def _khoa_dong(kn):
    """Kết nối khác giữ khóa các dòng của tuyến ma-ghep (tới khi kn rollback): lần nào còn đếm ở CSDL thì phải chờ khóa này. Khóa theo
    tuyến, không theo IP: máy khách trong tiến trình (khach_moi) nối từ 'testclient', máy chủ bỏ X-Forwarded-For — mỗi test chỉ một IP."""
    assert kn.execute(text("SELECT count(*) FROM (SELECT 1 FROM gioi_han_dang_nhap WHERE tuyen = '/api/v1/dang-nhap/ma-ghep' "
                           'FOR UPDATE) x')).scalar() == 1


@pytest.mark.nhieu_ket_noi
def test_da_bi_chan_thi_429_ngay_khong_hoi_csdl(khach_moi, engine_thu):
    """Dồn đăng nhập từ một IP đã bị chặn: tiến trình nhớ lúc hết chặn, trả 429 không mở giao dịch CSDL — dòng của IP bị một kết nối khác
    khóa suốt lúc dồn mà không lần nào phải chờ khóa (chờ thì lock_timeout → 503); Retry-After đếm lùi từ số CSDL trả; tuyến khác vẫn chạy."""
    kh, ip = khach_moi(), '203.0.113.30'
    for _ in range(bao_mat.NUMBER_TIME):
        assert _dang_nhap(kh, ip).status_code == 422
    r = _dang_nhap(kh, ip)
    assert r.status_code == 429
    dau = int(r.headers['retry-after'])
    with engine_thu.connect() as kn:
        _khoa_dong(kn)
        with ThreadPoolExecutor(8) as ex:
            kq = list(ex.map(lambda _: _dang_nhap(kh, ip), range(200)))
        assert kh.get('/api/v1/suc-khoe').status_code == 200
        kn.rollback()
    assert {r.status_code for r in kq} == {429}
    assert all(dau - 2 <= int(r.headers['retry-after']) <= dau for r in kq)
    assert {r.json()['ma'] for r in kq} == {'qua_nhieu_lan'}


@pytest.mark.chi_python('đếm câu SQL và lượt vào cổng phiên CSDL trong tiến trình')
@pytest.mark.nhieu_ket_noi
def test_dem_khong_vao_cong_chung_bi_chan_khong_chay_cau_sql(app_thu, khach_moi, monkeypatch):
    """Lần đếm đi cổng riêng (không giữ chỗ của app.state.gate — dồn đăng nhập không làm 503 tuyến khác); IP đã bị chặn thì không câu
    SQL nào chạm bảng đếm."""
    from sqlalchemy import event
    cong, cau = [], []
    goc = app_thu.state.gate.enter

    async def vao(tuyen='?'):
        cong.append(tuyen)
        return await goc(tuyen)
    monkeypatch.setattr(app_thu.state.gate, 'enter', vao)

    def nghe(_kn, _con_tro, cau_sql, *_):
        if 'gioi_han_dang_nhap' in cau_sql:
            cau.append(cau_sql)
    event.listen(app_thu.state.engine, 'before_cursor_execute', nghe)
    try:
        kh, ip = khach_moi(), '203.0.113.32'
        for _ in range(bao_mat.NUMBER_TIME):
            assert _dang_nhap(kh, ip).status_code == 422
        cong.clear()
        cau.clear()
        assert _dang_nhap(kh, ip).status_code == 429             # CSDL trả "bị chặn": có câu đếm, không vào cổng chung
        assert cau and not cong
        cau.clear()
        for _ in range(50):
            assert _dang_nhap(kh, ip).status_code == 429
        assert cau == [] and cong == []
    finally:
        event.remove(app_thu.state.engine, 'before_cursor_execute', nghe)


@pytest.mark.nhieu_ket_noi
def test_cho_khoa_dong_qua_han_thi_503_co_cors(khach_moi, engine_thu):
    """Giao dịch đếm chờ khóa dòng quá lock_timeout → 503 `qua_tai` + Retry-After, có CORS như 429; lần đó không được ghi."""
    kh, ip = khach_moi(), '203.0.113.31'
    assert _dang_nhap(kh, ip).status_code == 422
    with engine_thu.connect() as kn:
        _khoa_dong(kn)
        r = _dang_nhap(kh, ip, Origin='http://127.0.0.1:8501')
        kn.rollback()
    assert r.status_code == 503 and r.json()['ma'] == 'qua_tai' and r.headers['retry-after'] == '3'
    assert r.headers['access-control-allow-origin'] == 'http://127.0.0.1:8501'
    for _ in range(bao_mat.NUMBER_TIME - 1):                         # 1 lần đã ghi + 9 = 10: lần 503 không tính
        assert _dang_nhap(kh, ip).status_code == 422
    assert _dang_nhap(kh, ip).status_code == 429


@pytest.mark.chi_python('app không có CSDL (engine trỏ cổng đóng) — chế độ HTTP thật luôn có CSDL')
def test_khong_toi_duoc_csdl_luc_dem_thi_503_co_cors(app_that):
    r = _khach(app_that).post('/api/v1/dang-nhap/google', json={}, headers={'Origin': 'http://127.0.0.1:8501'})
    assert r.status_code == 503 and r.json()['ma'] == 'csdl_loi' and r.headers['retry-after'] == '3'
    assert r.headers['access-control-allow-origin'] == 'http://127.0.0.1:8501'
    assert set(r.json()) == {'loi', 'ma', 'thu_lai_sau'} and 'psycopg' not in r.json()['loi']


def test_nho_chan_co_tran(monkeypatch):
    """Bộ nhớ (tuyến, IP) đang bị chặn có trần: đầy thì bỏ khóa đã hết hạn trước, chưa đủ thì bỏ khóa nhớ lâu nhất."""
    monkeypatch.setattr(bao_mat, 'CAP_CACHE_BLOCK', 3)
    lop = SecurityLayer(None)
    lop._remember_block(('/a', '1'), -1)                              # đã hết hạn
    lop._remember_block(('/a', '2'), 60)
    lop._remember_block(('/a', '3'), 60)
    lop._remember_block(('/a', '4'), 60)
    assert list(lop._blocked) == [('/a', '2'), ('/a', '3'), ('/a', '4')]
    lop._remember_block(('/a', '5'), 60)
    assert list(lop._blocked) == [('/a', '3'), ('/a', '4'), ('/a', '5')]
    assert lop._still_blocked(('/a', '2')) == 0 and 59 < lop._still_blocked(('/a', '5')) <= 60


def test_tuyen_khac_khong_bi_gioi_han(app_that):
    kh = _khach(app_that)
    for _ in range(bao_mat.NUMBER_TIME + 3):
        assert kh.get('/').status_code == 200


# ------------------------------------------------------------------------------------------------------------ cỡ thân
def test_khong_dang_nhap_than_qua_1_mb_thi_413(app_csdl):
    kh = _khach(app_csdl)
    r = kh.post('/api/v1/dang-nhap/google', content=b'x' * (bao_mat.CAP_NO_SIGN_IN + 1),
                headers={'Content-Type': 'application/json'})
    assert r.status_code == 413
    assert r.json() == {'loi': 'Yêu cầu quá lớn (tối đa 1 MB).', 'ma': 'qua_lon'}


def test_co_dang_nhap_than_2_mb_van_qua_lop_chung(app_that):
    kh = _khach(app_that)
    r = kh.put('/api/v1/khong-co', content=b'x' * (2 * 1024 * 1024), headers={'Authorization': 'Bearer sai'})
    assert r.status_code == 404                                 # tới bộ định tuyến, không bị lớp chung chặn


async def _goi(scope_them, cac_khuc):
    """Gọi thẳng ASGI (kiểm Content-Length giả 301 MB / thân chunked) → (status, thân JSON, app có chạy không)."""
    scope = {'type': 'http', 'method': 'PUT', 'path': '/tai', 'client': ('127.0.0.1', 1), 'query_string': b'', 'root_path': '',
             'scheme': 'http', 'http_version': '1.1', 'server': ('127.0.0.1', 8600), **scope_them}
    tin = [{'type': 'http.request', 'body': k, 'more_body': i < len(cac_khuc) - 1} for i, k in enumerate(cac_khuc)]
    ra = []

    async def receive():
        return tin.pop(0) if tin else {'type': 'http.disconnect'}

    async def send(m):
        ra.append(m)

    da_chay = []

    async def app_trong(scope, receive, send):
        da_chay.append(1)
        req = Request(scope, receive)
        than = await req.body()
        await send({'type': 'http.response.start', 'status': 200, 'headers': []})
        await send({'type': 'http.response.body', 'body': str(len(than)).encode()})

    await SecurityLayer(app_trong)(scope, receive, send)
    dau = [m for m in ra if m['type'] == 'http.response.start']
    assert len(dau) == 1
    than = b''.join(m.get('body', b'') for m in ra if m['type'] == 'http.response.body')
    return dau[0]['status'], than, bool(da_chay)


def test_content_length_qua_300_mb_thi_413_truoc_khi_doc():
    dai = str(bao_mat.CAP_BODY + 1).encode()
    status, than, da_chay = asyncio.run(_goi({'headers': [(b'authorization', b'Bearer x'), (b'content-length', dai)]}, [b'']))
    assert status == 413 and not da_chay
    assert json.loads(than)['ma'] == 'qua_lon'


def test_than_chunked_qua_tran_thi_413():
    khuc = b'x' * (256 * 1024)
    status, than, da_chay = asyncio.run(_goi({'headers': [(b'transfer-encoding', b'chunked')]}, [khuc] * 5))
    assert da_chay and status == 413                            # 1,25 MB không đăng nhập: đọc tới quá 1 MB thì dừng, thay trả lời
    assert json.loads(than) == {'loi': 'Yêu cầu quá lớn (tối đa 1 MB).', 'ma': 'qua_lon'}


def test_than_chunked_duoi_tran_di_qua():
    status, than, _ = asyncio.run(_goi({'headers': [(b'transfer-encoding', b'chunked')]}, [b'ab', b'cd']))
    assert status == 200 and than == b'4'


# ------------------------------------------------------------------------------------------------------------ header
def test_trang_dau_giu_header_rieng(app_that):
    r = _khach(app_that).get('/')
    assert r.status_code == 200
    assert r.headers['content-security-policy'].startswith("default-src 'none'")
    assert r.headers['referrer-policy'] == 'no-referrer'
    assert r.headers['x-content-type-options'] == 'nosniff'


def test_tra_loi_json_co_nosniff_khong_lo_chi_tiet(app_that):
    r = _khach(app_that).get('/api/v1/ban-app/..%2F..%2Fetc/tep/passwd')
    assert r.status_code == 404
    assert r.headers['x-content-type-options'] == 'nosniff' and r.headers['referrer-policy'] == 'same-origin'
    assert set(r.json()) == {'loi', 'ma'} and '/' not in r.json()['loi']


def test_html_chua_co_csp_thi_gan_csp_web():
    """Trang HTML chưa tự đặt CSP (bản web — SPA) nhận CSP_WEB ở mọi đường dẫn / tên miền; tuyến tự đặt CSP giữ của nó; JSON không có CSP."""
    app = FastAPI()

    @app.get('/rieng')
    def rieng():
        return HTMLResponse('<p>riêng</p>', headers={'Content-Security-Policy': "default-src 'none'"})

    @app.get('/api/json')
    def du_lieu():
        return {'ok': True}

    @app.get('/{duong:path}')
    def web(duong: str):
        return HTMLResponse('<p>web</p>')

    app.add_middleware(SecurityLayer)
    kh = TestClient(app)
    r = kh.get('/ra_soat_ocr', headers={'Host': 'banin.id.vn'})
    assert r.headers['content-security-policy'] == CSP_WEB
    assert r.headers['permissions-policy'] == 'camera=(self), microphone=(), geolocation=()'     # Tripod của trang Điện thoại
    assert "frame-ancestors 'none'" in CSP_WEB and 'https://accounts.google.com/gsi/client' in CSP_WEB
    assert 'https://tile.openstreetmap.org' in CSP_WEB                  # ảnh nền trang Bản đồ
    assert kh.get('/lam-viec/').headers['content-security-policy'] == CSP_WEB
    assert kh.get('/rieng').headers['content-security-policy'] == "default-src 'none'"
    j = kh.get('/api/json').headers
    assert 'content-security-policy' not in j and j['x-content-type-options'] == 'nosniff'


def test_csp_web_cho_script_chong_nhay_sang_va_meta_trang_dau():
    """Script nội tuyến chống nháy sáng ở ui/web/index.html (#1047) chỉ chạy nhờ băm SCRIPT_SANG_TOI trong CSP_WEB —
    sửa script mà quên tính lại băm (Python + cửa Rust, test_cua_rust_tep.py khóa hai CSP bằng nhau) thì trang nháy
    trắng khi để tối. Trang đầu không có script: meta color-scheme/theme-color theo hệ thống khớp nền của nó."""
    import base64
    import hashlib
    import re
    from pathlib import Path

    goc = Path(__file__).resolve().parents[2]
    index = (goc / 'ui/web/index.html').read_text(encoding='utf-8')
    noi_tuyen = re.findall(r'<script>(.*?)</script>', index, re.S)
    assert len(noi_tuyen) == 1 and 'gtdd_che_do' in noi_tuyen[0]
    bam = "'sha256-" + base64.b64encode(hashlib.sha256(noi_tuyen[0].encode()).digest()).decode() + "'"
    assert bam == bao_mat.SCRIPT_THEME and bam in CSP_WEB
    assert "'unsafe-inline'" not in CSP_WEB.split('script-src', 1)[1].split(';')[0]
    assert '<meta name="color-scheme" content="light dark" />' in index
    trang_dau = (goc / 'trung_tam/trang_dau.html').read_text(encoding='utf-8')
    assert '<meta name="color-scheme" content="light dark">' in trang_dau
    assert '<meta name="theme-color" media="(prefers-color-scheme: light)" content="#ffffff">' in trang_dau
    assert '<meta name="theme-color" media="(prefers-color-scheme: dark)" content="#0a0a0a">' in trang_dau
    assert '<script' not in trang_dau


def test_tra_loi_mang_chuoi_phien_moi_thi_no_store():
    """Trả lời mang chuỗi phiên web mới (xac_thuc._xoay): Cache-Control: no-store đè cái tuyến đặt (ảnh `private, max-age=86400`) —
    trình duyệt không nhớ rồi phát lại chuỗi mới cho phiên sau; trả lời khác giữ Cache-Control của tuyến."""
    app = FastAPI()

    @app.get('/anh/{doi}')
    def anh(doi: int, request: Request):
        if doi:
            request.scope[bao_mat.NEW_SESSION_KEY].append([(bao_mat.NEW_SESSION_HEADER, 'chuoi-moi'), (bao_mat.OLD_SESSION_HEADER, 'abcdef0123456789')])
        return Response(b'x', media_type='image/jpeg', headers={'Cache-Control': 'private, max-age=86400'})

    app.add_middleware(SecurityLayer)
    kh = TestClient(app)
    r = kh.get('/anh/1')
    assert (r.headers['cache-control'], r.headers['x-banin-phien-moi'], r.headers['x-banin-phien-cu']) == \
        ('no-store', 'chuoi-moi', 'abcdef0123456789')
    r = kh.get('/anh/0')
    assert r.headers['cache-control'] == 'private, max-age=86400' and 'x-banin-phien-moi' not in r.headers
