"""Đăng nhập Google và đăng nhập bằng mã ghép qua cửa Rust (rust/crates/may_chu/src/tuyen_ghi/dang_nhap_vao.rs, giới hạn tần suất
gioi_han.rs) đúng như máy chủ Python (routers/dang_nhap.py, xac_thuc.dang_nhap / kiem_google, bao_mat.LopBaoMat).

Không gọi Google thật: ID token ký bằng khóa RSA giả; máy chủ Google giả của test phát khóa công khai ở /oauth2/v1/certs (chứng thư PEM —
google-auth của bản Python, qua GOOGLE_GIA + BANIN_THU_ID_TOKEN_THAT: gia_lap.py giữ hàm kiểm thật) và /oauth2/v3/certs (JWK — crate google
của cửa, qua BANIN_GOOGLE_GOC_THU). Cách so như test_cua_rust_ghi.py: chạy lần lượt Python rồi cửa (`rust ghi *`) trên cùng CSDL thử, gieo
lại mỗi lần, cùng chuỗi yêu cầu (mỗi yêu cầu một IP riêng qua X-Forwarded-For); so mã, header, thân (chuỗi phiên thay bằng dấu), ảnh mọi bảng
(thiết bị, phiên, nhật ký — cả dòng dang_nhap_hong, mã ghép, bộ đếm gioi_han_dang_nhap) và hạn từng phiên. Ca phải nhường (lỗi lồng trong
thiet_bi, số tự đổi kiểu, thân không phải JSON) nằm trong chuỗi với mong = 'python'. Thêm: một bộ đếm cho cả hai bản, ca nhường chỉ đếm một
lần, hai lần dùng cùng mã ghép cùng lúc (một Python, một Rust) chỉ một lần được. Dữ liệu giả, không PII."""

import base64
import hashlib
import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import httpx
import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cryptography.x509.oid import NameOID
from sqlalchemy import text

from trung_tam import mo_hinh as M
from trung_tam.cau_hinh import Config

from . import http_that, so_cua
from .test_cua_rust import Cua, _nhi_phan
from .test_cua_rust_ghi import _anh, _bo_dem, _dien, _gieo, _so_anh, _so_tra_loi, _tra_bo_dem, sessionmaker_

pytestmark = pytest.mark.nhieu_ket_noi

G, MG = '/api/v1/dang-nhap/google', '/api/v1/dang-nhap/ma-ghep'
TUYEN = {('POST', G), ('POST', MG)}             # test_cua_rust_ghi.py: hai tuyến này phủ ở file này
CLIENT = 'thu'                                  # http_that.bien_may_chu: TRUNG_TAM_GOOGLE_CLIENT_IDS
TB = {'ten': 'Máy thử', 'loai': 'windows'}
MA = {'dt': 'ma-dien-thoai-0000000001', 'cu': 'ma-het-han-000000000002', 'da_dung': 'ma-da-dung-000000000003',
      'cai': 'ma-cai-may-tho-00000004', 'khoa': 'ma-nguoi-khoa-000000005', 'web': 'ma-dien-thoai-0000000006',
      'dong': 'ma-hai-lan-cung-luc-007'}


def _b64(b):
    return base64.urlsafe_b64encode(b).rstrip(b'=').decode()


def _so_b64(n):
    return _b64(n.to_bytes((n.bit_length() + 7) // 8, 'big'))


class Khoa:
    """Hai khóa RSA: k1 phát ra ở máy chủ Google giả, k2 không phát (khóa lạ)."""

    def __init__(self):
        self.k1 = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        self.k2 = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        ten = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, 'google-gia')])
        bay = datetime.now(UTC)
        ct = (x509.CertificateBuilder().subject_name(ten).issuer_name(ten).public_key(self.k1.public_key()).serial_number(1)
              .not_valid_before(bay - timedelta(days=1)).not_valid_after(bay + timedelta(days=1)).sign(self.k1, hashes.SHA256()))
        self.v1 = json.dumps({'k1': ct.public_bytes(serialization.Encoding.PEM).decode()}).encode()
        so = self.k1.public_key().public_numbers()
        self.v3 = json.dumps({'keys': [{'kty': 'RSA', 'alg': 'RS256', 'use': 'sig', 'kid': 'k1', 'n': _so_b64(so.n), 'e': _so_b64(so.e)}]}).encode()

    def token(self, email='nv@gmail.com', khoa=None, header=None, **kw):
        bay = int(time.time())
        payload = {'iss': 'https://accounts.google.com', 'aud': CLIENT, 'sub': '1001', 'email': email, 'email_verified': True,
                   'iat': bay - 10, 'exp': bay + 3600, **kw}
        payload = {k: v for k, v in payload.items() if v is not None}
        h = header if header is not None else {'alg': 'RS256', 'kid': 'k1', 'typ': 'JWT'}
        phan = f'{_b64(json.dumps(h).encode())}.{_b64(json.dumps(payload).encode())}'
        ky = (khoa or self.k1).sign(phan.encode(), padding.PKCS1v15(), hashes.SHA256())
        return f'{phan}.{_b64(ky)}'


def _may_google(k):
    class Xu(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            than = {'/oauth2/v1/certs': k.v1, '/oauth2/v3/certs': k.v3}.get(self.path.split('?')[0])
            self.send_response(200 if than else 404)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Cache-Control', 'no-store')
            self.send_header('Content-Length', str(len(than or b'')))
            self.end_headers()
            self.wfile.write(than or b'')
    sv = ThreadingHTTPServer(('127.0.0.1', 0), Xu)
    threading.Thread(target=sv.serve_forever, daemon=True).start()
    return sv


class May:
    pass


@pytest.fixture(scope='module')
def may_dn(engine_thu, url_thu, tmp_path_factory):
    if not _nhi_phan():
        pytest.skip('chưa dựng nhị phân banin-may-chu (cargo build trong rust/)')
    if http_that.bat():
        pytest.skip('chế độ HTTP thật dùng máy chủ khác')
    tm = tmp_path_factory.mktemp('cua_rust_dn')
    dist = tm / 'dist'
    dist.mkdir()
    (dist / 'index.html').write_text('<html></html>', encoding='utf-8')
    m = May()
    m.tm, m.engine, m.ten = tm, engine_thu, http_that.kiem_csdl_thu(url_thu)
    m.k = Khoa()
    sv = _may_google(m.k)
    dia = f'http://127.0.0.1:{sv.server_address[1]}'
    cum, cua, kh = http_that.CumMayChu(tm), None, []
    bo_dem_dau = _bo_dem(engine_thu)
    try:
        ch = Config(db_url=url_thu, web_dist=str(dist), old_web_dist=str(dist))
        with pytest.MonkeyPatch.context() as mp:
            mp.setenv('GOOGLE_GIA', dia)
            mp.setenv('BANIN_THU_ID_TOKEN_THAT', '1')
            cong = cum.cong(ch)
        cua = Cua(cong, {**http_that.bien_may_chu(ch, tm), 'BANIN_CUA_TAT': 'rust ghi *', 'BANIN_GOOGLE_GOC_THU': dia}, tm / 'cua.log')
        m.py = httpx.Client(base_url=f'http://127.0.0.1:{cong}', headers=so_cua.CUNG_HOST, timeout=60, limits=httpx.Limits(max_keepalive_connections=20, keepalive_expiry=1.0))
        m.rs = httpx.Client(base_url=cua.goc, headers=so_cua.CUNG_HOST, timeout=60, limits=httpx.Limits(max_keepalive_connections=20, keepalive_expiry=1.0))
        kh = [m.py, m.rs]
        yield m
    finally:
        for k in kh:
            k.close()
        if cua:
            cua.dong()
        cum.dong()
        sv.shutdown()
        http_that.don_bang(engine_thu, m.ten)
        _tra_bo_dem(engine_thu, bo_dem_dau)


def _gieo_dn(m):
    """_gieo + các mã ghép (chỉ giữ sha256 như bản thật)."""
    c = _gieo(m)
    han, qua = text("now() + interval '10 minutes'"), text("now() - interval '1 minute'")
    with sessionmaker_(m) as p:
        for ma, nd, kw in (('dt', 'nv', {'dia_ban_id': c['db0']}), ('cu', 'nv', {'het_han_luc': qua}), ('da_dung', 'nv', {'dung_luc': qua}),
                           ('cai', 'admin', {'muc_dich': 'cai_may_tho'}), ('khoa', 'khoa', {}), ('web', 'nv2', {}), ('dong', 'xem', {})):
            p.add(M.PairingCode(bam=hashlib.sha256(MA[ma].encode()).hexdigest(), nguoi_dung_id=c[f'id_{nd}'], **{'het_han_luc': han, **kw}))
        p.commit()
    return c


def B(ten, duong, mong='rust', luu=None, **kw):
    return {'ten': ten, 'duong': duong, 'mong': mong, 'luu': luu, 'kw': kw}


def _buoc(k):
    t = k.token
    J = {'Content-Type': 'application/json'}
    return [
        B('g_moi', G, luu='tb_g1', json={'id_token': t(), 'thiet_bi': TB}, headers={'X-BaNin-Ban': '120'}),
        B('g_dung_lai', G, json={'id_token': t(), 'thiet_bi': {'ten': 'Máy đổi tên', 'loai': 'windows'}, 'thiet_bi_id': '{tb_g1}'}),
        B('g_web_dung_lai', G, json={'id_token': t(), 'thiet_bi': {'ten': 'Trình duyệt', 'loai': 'web'}, 'thiet_bi_id': '{tb_nv_web}'}),
        B('g_khac_loai', G, json={'id_token': t(), 'thiet_bi': {'ten': 'Mac', 'loai': 'mac'}, 'thiet_bi_id': '{tb_nv_web}'}),
        B('g_nguoi_khac_tb', G, luu='tb_admin', json={'id_token': t('admin@gmail.com'), 'thiet_bi': TB, 'thiet_bi_id': '{tb_g1}'}),
        B('g_ten_google', G, json={'id_token': t('admin2@gmail.com', name='Tên Google'), 'thiet_bi': TB}),
        B('g_ten_da_co', G, json={'id_token': t(name='Tên khác'), 'thiet_bi': TB}),
        B('g_email_hoa', G, json={'id_token': t('  NV2@Gmail.COM '), 'thiet_bi': {'ten': 'iPhone', 'loai': 'ios'}}),
        B('g_xac_minh_chu', G, json={'id_token': t('xem@gmail.com', email_verified='true'), 'thiet_bi': TB}),
        B('g_khong_kid', G, json={'id_token': t('xem@gmail.com', header={'alg': 'RS256'}), 'thiet_bi': TB}),
        B('g_chua_cap', G, json={'id_token': t('la@gmail.com'), 'thiet_bi': TB}),
        B('g_khoa', G, json={'id_token': t('khoa@gmail.com'), 'thiet_bi': TB}),
        B('g_chua_xac_minh', G, json={'id_token': t(email_verified=False), 'thiet_bi': TB}),
        B('g_thieu_email', G, json={'id_token': t(email=None), 'thiet_bi': TB}),
        B('g_het_han', G, json={'id_token': t(exp=int(time.time()) - 60), 'thiet_bi': TB}),
        B('g_chua_toi', G, json={'id_token': t(iat=int(time.time()) + 600), 'thiet_bi': TB}),
        B('g_sai_aud', G, json={'id_token': t(aud='khac'), 'thiet_bi': TB}),
        B('g_aud_mang', G, json={'id_token': t(aud=[CLIENT]), 'thiet_bi': TB}),
        B('g_sai_iss', G, json={'id_token': t(iss='https://gia.example'), 'thiet_bi': TB}),
        B('g_sai_chu_ky', G, json={'id_token': t(khoa=k.k2), 'thiet_bi': TB}),
        B('g_kid_la', G, json={'id_token': t(khoa=k.k2, header={'alg': 'RS256', 'kid': 'k2'}), 'thiet_bi': TB}),
        B('g_hs256', G, json={'id_token': t(header={'alg': 'HS256', 'kid': 'k1'}), 'thiet_bi': TB}),
        B('g_rac', G, json={'id_token': 'abc.def.ghi', 'thiet_bi': TB}),
        B('g_mot_doan', G, json={'id_token': 'abcdefghijk', 'thiet_bi': TB}),
        B('g_trang_dau', G, json={'id_token': ' ' + t(), 'thiet_bi': TB}),
        B('g_ngan', G, json={'id_token': 'ngan', 'thiet_bi': TB}),
        B('g_thieu_tb', G, json={'id_token': t()}),
        B('g_loai_tho', G, 'python', json={'id_token': t(), 'thiet_bi': {'ten': 'Thợ', 'loai': 'tho'}}),
        B('g_tb_id_chu', G, 'python', json={'id_token': t(), 'thiet_bi': TB, 'thiet_bi_id': '5'}),
        B('g_khong_json', G, 'python', content=b'id_token=x', headers={'Content-Type': 'text/plain'}),
        B('g_json_hong', G, 'python', content=b'{"id_token": ', headers=J),
        # --- mã ghép
        B('m_dien_thoai', MG, json={'ma': MA['dt'], 'thiet_bi': {'ten': 'Android', 'loai': 'android'}, 'thiet_bi_id': '{tb_g1}'}),
        B('m_dung_lai', MG, json={'ma': MA['dt'], 'thiet_bi': {'ten': 'Android', 'loai': 'android'}}),
        B('m_het_han', MG, json={'ma': MA['cu'], 'thiet_bi': TB}),
        B('m_da_dung', MG, json={'ma': MA['da_dung'], 'thiet_bi': TB}),
        B('m_cai_may_tho', MG, json={'ma': MA['cai'], 'thiet_bi': {'ten': 'Máy thợ mới', 'loai': 'windows'}, 'thiet_bi_id': '{tb_admin}'}),
        B('m_khoa', MG, json={'ma': MA['khoa'], 'thiet_bi': TB}),
        B('m_khong_co', MG, json={'ma': 'khong-co-ma-nay-0000000000', 'thiet_bi': TB}),
        B('m_ngan', MG, json={'ma': 'ngan', 'thiet_bi': TB}),
        B('m_web', MG, json={'ma': MA['web'], 'thiet_bi': {'ten': 'Trình duyệt điện thoại', 'loai': 'web'}}),
        B('m_loai_tho', MG, 'python', json={'ma': MA['dong'], 'thiet_bi': {'ten': 'Thợ', 'loai': 'tho'}}),
    ]


def _chay(m, kh):
    c = _gieo_dn(m)
    ra = []
    for i, b in enumerate(_buoc(m.k)):
        dau = {'X-Forwarded-For': f'203.0.113.{i + 1}', **b['kw'].get('headers', {})}
        kw = {k: _dien(v, c) for k, v in b['kw'].items() if k != 'headers'}
        r = kh.post(b['duong'], headers=dau, **kw)
        if b['luu']:
            assert r.status_code == 200, (b['ten'], r.status_code, r.text[:500])
            c[b['luu']] = r.json()['thiet_bi_id']
        ra.append(r)
    with m.engine.connect() as kn:
        han = kn.execute(text('SELECT id, extract(epoch FROM het_han_luc - tao_luc)::int, chi_dien_thoai, chi_cai_may_tho '
                              'FROM phien_dang_nhap ORDER BY id')).all()
    return ra, _anh(m), [tuple(x) for x in han]


def test_dang_nhap_trung_ban_python(may_dn):
    m = may_dn
    ra_py, anh_py, han_py = _chay(m, m.py)
    ra_rs, anh_rs, han_rs = _chay(m, m.rs)
    lech = []
    for b, a, r in zip(_buoc(m.k), ra_py, ra_rs):
        if kq := _so_tra_loi(a, r, ('phien',)):
            lech.append(f'{b["ten"]}: {", ".join(kq[:6])} — {a.text[:200]} / {r.text[:200]}')
        ai = r.headers.get('x-banin-cua', 'python')
        if ai != b['mong']:
            lech.append(f'{b["ten"]}: {ai} trả lời, mong {b["mong"]}')
    assert not lech, '\n'.join(lech)
    assert not (kq := _so_anh(anh_py, anh_rs)), '\n'.join(kq[:30])
    assert han_py == han_rs
    assert {r.status_code for r in ra_rs} == {200, 401, 403, 422}
    # chuỗi phiên của bản Rust: CSDL giữ đúng sha256 của nó, dùng được ngay
    with m.engine.connect() as kn:
        bam = set(kn.execute(text('SELECT bam FROM phien_dang_nhap')).scalars())
    for b, r in zip(_buoc(m.k), ra_rs):
        if r.status_code == 200:
            assert hashlib.sha256(r.json()['phien'].encode()).hexdigest() in bam, b['ten']
    toi = m.rs.get('/api/v1/toi', headers={'Authorization': f'Bearer {ra_rs[0].json()["phien"]}'})
    assert toi.status_code == 200 and toi.json()['nguoi']['email'] == 'nv@gmail.com'
    # nhật ký lượt hỏng: email chỉ khi đã xác minh, không có token / mã
    hong = [json.loads(d['sau']) | {'email': d['email']} for d in anh_rs['nhat_ky'] if d['hanh_dong'] == 'dang_nhap_hong']
    assert {(h['cach'], h['ly_do'], h['email']) for h in hong} >= {('google', 'chua_duoc_cap', 'la@gmail.com'),
                                                                   ('google', 'token_sai', None), ('ma_ghep', 'token_sai', None),
                                                                   ('ma_ghep', 'chua_duoc_cap', 'khoa@gmail.com')}
    assert not any(MA['dt'] in json.dumps(h) or 'eyJ' in json.dumps(h) for h in hong)


def _so_lan(m, duong, ip):
    with m.engine.connect() as kn:
        return kn.execute(text('SELECT cardinality(lan) FROM gioi_han_dang_nhap WHERE tuyen = :t AND ip = :i'), {'t': duong, 'i': ip}).scalar()


def test_mot_bo_dem_cho_ca_hai_ban(may_dn):
    m = may_dn
    _gieo_dn(m)
    ip = {'X-Forwarded-For': '198.51.100.7'}
    sai = {'id_token': 'abc.def.ghi', 'thiet_bi': TB}
    for kh in [m.py] * 6 + [m.rs] * 4:
        assert kh.post(G, headers=ip, json=sai).status_code == 401
    r_rs = m.rs.post(G, headers=ip, json=sai)
    r_py = m.py.post(G, headers=ip, json=sai)
    assert (r_rs.status_code, r_rs.headers.get('x-banin-cua'), r_py.status_code) == (429, 'rust', 429)
    assert r_rs.json()['ma'] == r_py.json()['ma'] == 'qua_nhieu_lan'
    assert abs(int(r_rs.headers['retry-after']) - int(r_py.headers['retry-after'])) <= 1
    bo = so_cua.BO_HEADER | {'retry-after'}
    assert ({k for k in r_rs.headers if k not in bo} == {k for k in r_py.headers if k not in bo})
    assert _so_lan(m, G, '198.51.100.7') == 10              # lần bị chặn không ghi
    # tuyến khác, IP khác: bộ đếm riêng
    assert m.rs.post(MG, headers=ip, json={'ma': 'khong-co-ma-nay-0000000000', 'thiet_bi': TB}).status_code == 401
    assert m.rs.post(G, headers={'X-Forwarded-For': '198.51.100.8'}, json=sai).status_code == 401


def test_ca_nhuong_chi_dem_mot_lan(may_dn):
    m = may_dn
    _gieo_dn(m)
    ip = {'X-Forwarded-For': '198.51.100.9'}
    nhuong = {'id_token': 'abc.def.ghi', 'thiet_bi': {'ten': 'Thợ', 'loai': 'tho'}}
    for _ in range(3):
        r = m.rs.post(G, headers=ip, json=nhuong)
        assert r.status_code == 422 and 'x-banin-cua' not in r.headers
    for _ in range(2):
        assert m.rs.post(G, headers=ip, json={'id_token': 'abc.def.ghi', 'thiet_bi': TB}).status_code == 401
    assert _so_lan(m, G, '198.51.100.9') == 5


def test_x_forwarded_for_chi_lay_phan_tu_cuoi(may_dn):
    """Phần đầu X-Forwarded-For do máy khách tự ghi (giả được): hai bản đều đếm theo phần tử cuối (Caddy ghi) — đổi phần đầu mỗi lần
    không thoát được giới hạn."""
    m = may_dn
    _gieo_dn(m)
    sai = {'id_token': 'abc.def.ghi', 'thiet_bi': TB}
    for i, kh in enumerate([m.py, m.rs] * 5):
        assert kh.post(G, headers={'X-Forwarded-For': f'10.0.{i}.1, 198.51.100.40'}, json=sai).status_code == 401
    for kh in (m.rs, m.py):
        assert kh.post(G, headers={'X-Forwarded-For': '10.9.9.9, 198.51.100.40'}, json=sai).status_code == 429
    with m.engine.connect() as kn:
        assert kn.execute(text("SELECT array_agg(ip) FROM gioi_han_dang_nhap")).scalar() == ['198.51.100.40']


def test_mot_ma_ghep_hai_lan_cung_luc_chi_mot_lan_duoc(may_dn):
    m = may_dn
    for _ in range(3):
        _gieo_dn(m)
        than = {'ma': MA['dong'], 'thiet_bi': {'ten': 'Android', 'loai': 'android'}}
        with ThreadPoolExecutor(2) as ex:
            kq = list(ex.map(lambda kh: kh.post(MG, headers={'X-Forwarded-For': f'198.51.100.{20 + (kh is m.rs)}'}, json=than),
                             [m.py, m.rs]))
        assert sorted(r.status_code for r in kq) == [200, 401], [r.text for r in kq]
        with m.engine.connect() as kn:
            assert kn.execute(text('SELECT count(*) FROM phien_dang_nhap WHERE chi_dien_thoai')).scalar() == 1
