"""Lớp bảo mật chung của máy chủ trung tâm (trung_tam/bao_mat.py): IP thật sau Caddy, giới hạn tần suất đăng nhập (429), chặn thân quá
lớn (413), header bảo mật. Không cần CSDL thử: app thật dựng với engine không kết nối — chỉ gọi tuyến trả lời trước khi chạm CSDL (422, 404, trang đầu)."""

import asyncio
import json

import pytest
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, Response
from fastapi.testclient import TestClient
from sqlalchemy import create_engine

from trung_tam import bao_mat
from trung_tam.bao_mat import CSP_WEB, GioiHan, LopBaoMat, ip_that
from trung_tam.cau_hinh import CauHinh

from .conftest import HTTP

URL_GIA = 'postgresql+psycopg://khong_co@127.0.0.1:1/khong_co'


@pytest.fixture
def app_that(request):
    if HTTP:
        return request.getfixturevalue('khach_moi')
    from trung_tam.ung_dung import tao_ung_dung
    return tao_ung_dung(CauHinh(db_url=URL_GIA), engine=create_engine(URL_GIA))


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
    assert ip_that({'type': 'http', 'client': (client, 1), 'headers': headers}) == ip


# ------------------------------------------------------------------------------------------------------------ giới hạn tần suất
def test_gioi_han_cua_so_truot():
    gio = [0.0]
    gh = GioiHan(so_lan=3, cua_so=60, dong_ho=lambda: gio[0])
    assert [gh.thu('a') for _ in range(3)] == [0, 0, 0]
    assert gh.thu('a') == 60                                    # lần thứ 4 trong cửa sổ: chờ tới khi lần đầu ra khỏi cửa sổ
    assert gh.thu('b') == 0                                     # khóa khác đếm riêng
    gio[0] = 30
    assert gh.thu('a') == 30
    gio[0] = 60
    assert gh.thu('a') == 0                                     # lần đầu đã ra khỏi cửa sổ


def test_dang_nhap_qua_10_lan_mot_phut_thi_429(app_that):
    kh = _khach(app_that)
    a = {'X-Forwarded-For': '203.0.113.7'}
    for _ in range(bao_mat.SO_LAN):
        assert kh.post('/api/v1/dang-nhap/google', json={}, headers=a).status_code == 422
    r = kh.post('/api/v1/dang-nhap/google', json={}, headers=a)
    assert r.status_code == 429
    assert r.json()['ma'] == 'qua_nhieu_lan' and 'đợi' in r.json()['loi']
    assert 1 <= int(r.headers['retry-after']) <= bao_mat.CUA_SO_GIAY
    # IP khác, tuyến đăng nhập khác: đếm riêng
    assert kh.post('/api/v1/dang-nhap/google', json={}, headers={'X-Forwarded-For': '203.0.113.8'}).status_code == 422
    assert kh.post('/api/v1/dang-nhap/ma-ghep', json={}, headers=a).status_code == 422


def test_429_co_header_cors_cho_trang_trong_app(app_that):
    kh = _khach(app_that)
    h = {'X-Forwarded-For': '203.0.113.9', 'Origin': 'http://127.0.0.1:8501'}
    for _ in range(bao_mat.SO_LAN):
        kh.post('/api/v1/dang-nhap/ma-ghep', json={}, headers=h)
    r = kh.post('/api/v1/dang-nhap/ma-ghep', json={}, headers=h)
    assert r.status_code == 429
    assert r.headers['access-control-allow-origin'] == 'http://127.0.0.1:8501'


def test_tuyen_khac_khong_bi_gioi_han(app_that):
    kh = _khach(app_that)
    for _ in range(bao_mat.SO_LAN + 3):
        assert kh.get('/').status_code == 200


# ------------------------------------------------------------------------------------------------------------ cỡ thân
def test_khong_dang_nhap_than_qua_1_mb_thi_413(app_that):
    kh = _khach(app_that)
    r = kh.post('/api/v1/dang-nhap/google', content=b'x' * (bao_mat.TRAN_KHONG_DANG_NHAP + 1),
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

    await LopBaoMat(app_trong)(scope, receive, send)
    dau = [m for m in ra if m['type'] == 'http.response.start']
    assert len(dau) == 1
    than = b''.join(m.get('body', b'') for m in ra if m['type'] == 'http.response.body')
    return dau[0]['status'], than, bool(da_chay)


def test_content_length_qua_300_mb_thi_413_truoc_khi_doc():
    dai = str(bao_mat.TRAN_THAN + 1).encode()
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

    app.add_middleware(LopBaoMat)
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


def test_tra_loi_mang_chuoi_phien_moi_thi_no_store():
    """Trả lời mang chuỗi phiên web mới (xac_thuc._xoay): Cache-Control: no-store đè cái tuyến đặt (ảnh `private, max-age=86400`) —
    trình duyệt không nhớ rồi phát lại chuỗi mới cho phiên sau; trả lời khác giữ Cache-Control của tuyến."""
    app = FastAPI()

    @app.get('/anh/{doi}')
    def anh(doi: int, request: Request):
        if doi:
            request.scope[bao_mat.KHOA_PHIEN_MOI].append(('chuoi-moi', 'abcdef0123456789'))
        return Response(b'x', media_type='image/jpeg', headers={'Cache-Control': 'private, max-age=86400'})

    app.add_middleware(LopBaoMat)
    kh = TestClient(app)
    r = kh.get('/anh/1')
    assert (r.headers['cache-control'], r.headers['x-banin-phien-moi'], r.headers['x-banin-phien-cu']) == \
        ('no-store', 'chuoi-moi', 'abcdef0123456789')
    r = kh.get('/anh/0')
    assert r.headers['cache-control'] == 'private, max-age=86400' and 'x-banin-phien-moi' not in r.headers
