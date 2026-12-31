"""So bản Python và bản Rust của scripts/kho_dang_nhap.py ↔ `banin kho-dang-nhap` (rust/README.md mục Công cụ một lần). Không nối
Google thật, không đụng .secrets/ của kho: một máy chủ Google giả trong tiến trình test (`/token` đổi mã / làm mới, `/drive/v3/about`,
`/revoke`); gốc dự án giả trong tmp_path giữ `.secrets/google_client.json` + `google_token_kho.dpapi`. Bản Python được vá qua
`sitecustomize` (PYTHONPATH riêng của test): `config.STORE_CLIENT_FILE` / `STORE_TOKEN_FILE` trỏ vào gốc giả, `drive_rest.ROOT_URL` /
`xac_thuc.REVOKE_URL` về máy giả; bản Rust: BANIN_GOC + BANIN_GOOGLE_GOC_THU. Trình duyệt không mở (BROWSER không làm gì /
BANIN_KHONG_MO_TRINH_DUYET), test đọc dòng "Mở trang này…" rồi tự gọi địa chỉ quay về.

Hai bản: cùng mã thoát, dòng in, nội dung token đã giải DPAPI (trừ giờ hết hạn), cùng yêu cầu đổi mã (PKCE S256), cùng yêu cầu thu hồi —
đăng nhập (đúng / sai Gmail, Hủy, state lạ, bỏ tích quyền), trạng thái (còn hạn / hết hạn làm mới / làm mới bị từ chối / chưa đăng nhập /
token không giải được), đăng xuất, thu hồi (200 / 503 / chưa đăng nhập), file client thiếu / loại Web / không phải JSON, tham số sai.
Nhường: file client thiếu khóa.

google-auth (2.62) luôn đè `token_uri` của token đã lưu bằng địa chỉ Google thật — `sitecustomize` vá cả
`google.oauth2.credentials._GOOGLE_OAUTH2_TOKEN_ENDPOINT`; HTTPS_PROXY trỏ cổng chết để lời gọi https nào lọt ra ngoài cũng hỏng ngay.

Cần nhị phân: BANIN_LENH_RUST_TEP (hay <CARGO_TARGET_DIR | rust/target>/<release|debug>/banin; `cargo build -p banin --bin banin`);
không có thì bỏ qua. Chỉ Windows (DPAPI)."""

import base64
import hashlib
import json
import os
import subprocess
import sys
import threading
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

GOC = Path(__file__).resolve().parents[1]
SCRIPT = GOC / 'scripts' / 'kho_dang_nhap.py'
TEN = 'banin.exe' if os.name == 'nt' else 'banin'
PHAM_VI = 'https://www.googleapis.com/auth/drive https://www.googleapis.com/auth/spreadsheets'
KHO = 'kho@gmail.com'


def _nhi_phan():
    ung = [os.environ.get('BANIN_LENH_RUST_TEP')]
    ung += [Path(g) / k / TEN for g in (os.environ.get('CARGO_TARGET_DIR'), GOC / 'rust' / 'target') if g for k in ('release', 'debug')]
    return next((str(u) for u in ung if u and os.path.isfile(u)), None)


BANIN = _nhi_phan()
pytestmark = [pytest.mark.skipif(BANIN is None, reason='chưa dựng nhị phân banin (cargo build -p banin --bin banin trong rust/)'),
              pytest.mark.skipif(sys.platform != 'win32', reason='DPAPI chỉ có trên Windows')]

SITECUSTOMIZE = '''
import os, sys
from pathlib import Path
sys.path.insert(0, {scripts!r})
import config
goc = Path(os.environ['KHO_GOC_GIA'])
config.STORE_CLIENT_FILE = goc / '.secrets' / 'google_client.json'
config.STORE_TOKEN_FILE = goc / '.secrets' / 'google_token_kho.dpapi'
from kho import drive_rest, xac_thuc
drive_rest.ROOT_URL = os.environ['BANIN_GOOGLE_GOC_THU'] + '/drive/v3'
xac_thuc.REVOKE_URL = os.environ['BANIN_GOOGLE_GOC_THU'] + '/revoke'
import google.oauth2.credentials as _gc                 # from_authorized_user_info luôn đè token_uri bằng địa chỉ Google thật
_gc._GOOGLE_OAUTH2_TOKEN_ENDPOINT = os.environ['BANIN_GOOGLE_GOC_THU'] + '/token'
'''


class GoogleGia:
    """/token, /drive/v3/about, /revoke giả; ghi lại mọi yêu cầu."""

    def __init__(self, email_moi=KHO, scope=PHAM_VI, lam_moi=200, thu_hoi=200, about_moi=200):
        self.vet, self.email_moi, self.scope, self.lam_moi, self.revoke = [], email_moi, scope, lam_moi, thu_hoi
        self.about_moi = about_moi
        gia = self

        class X(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _tra(self, ma, than):
                b = json.dumps(than).encode()
                self.send_response(ma)
                self.send_header('Content-Type', 'application/json')
                self.send_header('Content-Length', str(len(b)))
                self.end_headers()
                self.wfile.write(b)

            def do_POST(self):
                than = dict(urllib.parse.parse_qsl(self.rfile.read(int(self.headers.get('Content-Length') or 0)).decode()))
                gia.vet.append({'duong': self.path, 'than': than, 'auth': self.headers.get('Authorization')})
                if self.path.startswith('/revoke'):
                    return self._tra(gia.revoke, {})
                if than.get('grant_type') == 'refresh_token':
                    if gia.lam_moi != 200:
                        return self._tra(gia.lam_moi, {'error': 'invalid_grant', 'error_description': 'Token has been expired or revoked.'})
                    return self._tra(200, {'access_token': 'at-lam-moi', 'expires_in': 3599, 'token_type': 'Bearer'})
                if than.get('code') != 'ma-thu':
                    return self._tra(400, {'error': 'invalid_grant'})
                self._tra(200, {'access_token': 'at-moi', 'expires_in': 3599, 'refresh_token': 'rt-moi', 'scope': gia.scope,
                                'token_type': 'Bearer'})

            def do_GET(self):
                gia.vet.append({'duong': self.path, 'auth': self.headers.get('Authorization')})
                email = {'Bearer at-cu': 'Kho@Gmail.com', 'Bearer at-lam-moi': 'Kho@Gmail.com',
                         'Bearer at-moi': gia.email_moi}.get(self.headers.get('Authorization'))
                if not self.path.startswith('/drive/v3/about') or email is None:
                    return self._tra(401, {'error': {'code': 401, 'message': 'Invalid Credentials'}})
                if self.headers.get('Authorization') == 'Bearer at-moi' and gia.about_moi != 200:     # Drive hỏng ngay sau đổi mã
                    return self._tra(gia.about_moi, {'error': {'code': gia.about_moi, 'errors': [{'reason': 'insufficientPermissions'}]}})
                self._tra(200, {'user': {'emailAddress': email}, 'storageQuota': {'usage': '5368709120', 'limit': '5497558138880'}})

        self.sv = ThreadingHTTPServer(('127.0.0.1', 0), X)
        self.url = f'http://127.0.0.1:{self.sv.server_address[1]}'
        threading.Thread(target=self.sv.serve_forever, daemon=True).start()

    def dong(self):
        self.sv.shutdown()
        self.sv.server_close()


@pytest.fixture
def gg():
    g = GoogleGia()
    yield g
    g.dong()


def _goc(tmp_path, ban, gg, client='installed'):
    goc = tmp_path / ban
    (goc / '.secrets').mkdir(parents=True, exist_ok=True)
    noi = {'client_id': 'id-thu.apps.googleusercontent.com', 'client_secret': 'bi-mat-thu', 'auth_uri': f'{gg.url}/o/oauth2/auth',
           'token_uri': f'{gg.url}/token'}
    d = {'installed': noi} if client == 'installed' else {'web': noi} if client == 'web' else client
    if d is not None:
        f = goc / '.secrets' / 'google_client.json'
        f.write_text(d if isinstance(d, str) else json.dumps(d), encoding='utf-8')
    return goc


def _token_kho(goc, gg, het_han='2099-01-01T00:00:00Z'):
    import win32crypt
    info = {'token': 'at-cu', 'refresh_token': 'rt-kho', 'token_uri': f'{gg.url}/token', 'client_id': 'id-kho',
            'client_secret': 'bi-mat-kho', 'scopes': PHAM_VI.split(), 'expiry': het_han}
    (goc / '.secrets' / 'google_token_kho.dpapi').write_bytes(
        win32crypt.CryptProtectData(json.dumps(info).encode(), 'GTDD kho', None, None, None, 0))


def _doc_token(goc):
    import win32crypt
    f = goc / '.secrets' / 'google_token_kho.dpapi'
    if not f.is_file():
        return None
    try:
        return json.loads(win32crypt.CryptUnprotectData(f.read_bytes(), None, None, None, 0)[1])
    except Exception:  # noqa: BLE001 — file rác của ca "không giải được": so nguyên byte
        return f.read_bytes()


def chay(ban, tmp_path, goc, gg, *doi_so, goi_lai=True, state=None, them=None, env=None):
    """Chạy một bản (đọc URL đăng nhập rồi gọi địa chỉ quay về như trình duyệt) → (mã, stdout, stderr, url)."""
    sc = tmp_path / 'sitecustomize'
    sc.mkdir(exist_ok=True)
    (sc / 'sitecustomize.py').write_text(SITECUSTOMIZE.format(scripts=str(GOC / 'scripts')), encoding='utf-8')
    de = {k.upper() for k in (env or {})}                    # Windows: tên biến không phân biệt hoa thường — không để hai khóa
    e = {k: v for k, v in os.environ.items() if not k.startswith(('BANIN_LENH', 'GTDD_')) and k.upper() not in de}
    e.update({'PYTHONIOENCODING': 'utf-8', 'PYTHONUNBUFFERED': '1', 'PYTHONPATH': str(sc), 'KHO_GOC_GIA': str(goc),
              'BROWSER': f'"{sys.executable.replace(chr(92), "/")}" -c pass', 'OAUTHLIB_INSECURE_TRANSPORT': '1',
              'BANIN_KHONG_MO_TRINH_DUYET': '1', 'BANIN_GOOGLE_GOC_THU': gg.url, 'BANIN_GOC': str(goc), 'GTDD_KHO_EMAIL': KHO,
              # lưới an toàn: lời gọi https nào lọt ra ngoài (Google thật) đi qua proxy chết → hỏng ngay; máy giả 127.0.0.1 đi thẳng
              'HTTPS_PROXY': 'http://127.0.0.1:9', 'HTTP_PROXY': 'http://127.0.0.1:9', 'NO_PROXY': '127.0.0.1,localhost',
              **(env or {})})
    argv = ['--kho', *doi_so]
    lenh = [BANIN, 'kho-dang-nhap', *argv] if ban == 'rust' else [sys.executable, '-X', 'utf8', str(SCRIPT), *argv]
    p = subprocess.Popen(lenh, cwd=GOC, env=e, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding='utf-8')
    canh = threading.Timer(120, p.kill)
    canh.start()
    dong, url = [], None
    for ln in p.stdout:
        dong.append(ln)
        if ln.startswith('Mở trang này để đăng nhập Google: '):
            url = ln.split(': ', 1)[1].strip()
            if goi_lai:
                q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))
                tham = urllib.parse.urlencode({'state': state or q['state'], 'code': 'ma-thu', 'scope': PHAM_VI, **(them or {})})
                with urllib.request.urlopen(f"{q['redirect_uri']}?{tham}", timeout=30) as r:   # đóng socket ngay, không rò fd/TIME_WAIT (#1164)
                    r.read()
            break
    try:
        ra, loi = p.communicate(timeout=120)
    finally:
        canh.cancel()
    return p.returncode, ''.join(dong) + ra, loi, url


def _bo_url(s):
    return '\n'.join('<url>' if x.startswith('Mở trang này') else x for x in s.splitlines())


def _hai_ban(tmp_path, gg, *doi_so, dung=None, client='installed', **kw):
    kq = {}
    for ban in ('python', 'rust'):
        goc = _goc(tmp_path, ban, gg, client=client)
        if dung:
            dung(goc)
        gg.vet.clear()
        ma, ra, loi, url = chay(ban, tmp_path, goc, gg, *doi_so, **kw)
        kq[ban] = {'ma': ma, 'ra': _bo_url(ra).replace(str(goc), '<goc>'), 'token': _doc_token(goc), 'url': url,
                   'vet': [dict(v) for v in gg.vet], 'loi': loi}
    return kq


def test_dang_nhap_hai_ban(tmp_path, gg):
    kq = _hai_ban(tmp_path, gg)
    for ban in ('python', 'rust'):
        k = kq[ban]
        assert k['ma'] == 0, k['loi']
        assert k['token'].pop('expiry')
        q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(k['url']).query))
        doi = next(v for v in k['vet'] if v['duong'] == '/token')
        tinh = base64.urlsafe_b64encode(hashlib.sha256(doi['than'].pop('code_verifier').encode()).digest()).rstrip(b'=').decode()
        assert q['code_challenge'] == tinh and q['code_challenge_method'] == 'S256' and len(q['state']) == 30
        assert q['redirect_uri'].startswith('http://127.0.0.1:') and doi['than']['redirect_uri'] == q['redirect_uri']
        k['q'] = {x: q[x] for x in ('response_type', 'client_id', 'scope', 'access_type', 'prompt', 'login_hint')}
        doi['than'].pop('redirect_uri')
        k['doi'] = doi
        k['about'] = [v['auth'] for v in k['vet'] if v['duong'].startswith('/drive')]
        del k['url'], k['vet']
    assert kq['python'] == kq['rust']
    r = kq['rust']
    assert r['ra'] == '<url>\n✓ Đã đăng nhập kho@gmail.com (tài khoản kho); token mã hóa ở google_token_kho.dpapi'
    assert r['token']['refresh_token'] == 'rt-moi' and r['token']['scopes'] == PHAM_VI.split() and r['about'] == ['Bearer at-moi']
    assert r['q']['login_hint'] == KHO and r['doi']['auth'].startswith('Basic ')


LOI_GOOGLE = {'huy': {'error': 'access_denied'}, 'loi_scope': {'error': 'invalid_scope'},
              'loi_mo_ta': {'error': 'server_error', 'error_description': 'Tạm thời lỗi'}, 'loi_request': {'error': 'invalid_request'},
              'loi_la': {'error': 'la_hoan'}}


@pytest.mark.parametrize('ca', ['gmail_khac', 'state_la', 'bo_tich', 'about_hong', *LOI_GOOGLE])
def test_dang_nhap_khong_luu(tmp_path, ca):
    g = GoogleGia(email_moi='nguoi-khac@gmail.com' if ca == 'gmail_khac' else KHO,
                  scope='https://www.googleapis.com/auth/drive' if ca == 'bo_tich' else PHAM_VI, about_moi=403 if ca == 'about_hong' else 200)
    try:
        kq = _hai_ban(tmp_path, g, state='khac' if ca == 'state_la' else None, them=LOI_GOOGLE.get(ca))
    finally:
        g.dong()
    for k in kq.values():
        del k['url'], k['vet'], k['loi']
    assert kq['python'] == kq['rust']
    assert kq['rust']['ma'] == 1 and kq['rust']['token'] is None and kq['rust']['ra'].splitlines()[-1].startswith('✗ ')


@pytest.mark.parametrize('ca', ['con_han', 'het_han', 'lam_moi_hong', 'chua_dang_nhap', 'khong_giai_duoc'])
def test_trang_thai_hai_ban(tmp_path, ca):
    g = GoogleGia(lam_moi=400 if ca == 'lam_moi_hong' else 200)

    def dung(goc):
        if ca == 'khong_giai_duoc':
            (goc / '.secrets' / 'google_token_kho.dpapi').write_bytes(b'khong phai dpapi')
        elif ca != 'chua_dang_nhap':
            _token_kho(goc, g, '2099-01-01T00:00:00Z' if ca == 'con_han' else '2000-01-01T00:00:00Z')
    try:
        kq = _hai_ban(tmp_path, g, '--trang-thai', dung=dung)
    finally:
        g.dong()
    for k in kq.values():
        del k['url'], k['loi']
    assert kq['python'] == kq['rust']
    if ca == 'con_han':
        assert kq['rust']['ra'] == '✓ Tài khoản kho: Kho@Gmail.com — đã dùng 5.0 GB / 5120.0 GB' and kq['rust']['ma'] == 0


@pytest.mark.parametrize('ca', ['co', 'chua'])
def test_dang_xuat_hai_ban(tmp_path, gg, ca):
    kq = _hai_ban(tmp_path, gg, '--dang-xuat', dung=(lambda goc: _token_kho(goc, gg)) if ca == 'co' else None)
    for k in kq.values():
        del k['url'], k['loi']
    assert kq['python'] == kq['rust'] and kq['rust']['ma'] == 0 and kq['rust']['token'] is None


@pytest.mark.parametrize('ca', [200, 400, 503, 'chua'])
def test_thu_hoi_hai_ban(tmp_path, ca):
    g = GoogleGia(thu_hoi=ca if ca != 'chua' else 200)
    try:
        kq = _hai_ban(tmp_path, g, '--thu-hoi', dung=None if ca == 'chua' else (lambda goc: _token_kho(goc, g)))
    finally:
        g.dong()
    for k in kq.values():
        del k['url'], k['loi']
    assert kq['python'] == kq['rust']
    if ca == 503:
        assert kq['rust']['ma'] == 1 and kq['rust']['token'] is not None
    if ca in (200, 400):
        assert kq['rust']['token'] is None and kq['rust']['vet'] == [{'duong': '/revoke', 'than': {'token': 'rt-kho'}, 'auth': None}]


@pytest.mark.parametrize('client', [None, 'web', 'khong json', ['installed']])
def test_file_client_hai_ban(tmp_path, gg, client):
    kq = _hai_ban(tmp_path, gg, client=client)
    for k in kq.values():
        del k['url'], k['loi']
    assert kq['python'] == kq['rust'] and kq['rust']['ma'] == 1 and kq['rust']['vet'] == []


def test_tham_so_sai(tmp_path, gg):
    goc = _goc(tmp_path, 'x', gg)
    for ban in ('python', 'rust'):
        for doi_so in ((), ('--trang-thai', '--dang-xuat')):
            e = {**os.environ, 'BANIN_GOC': str(goc)}
            lenh = ([BANIN, 'kho-dang-nhap', *doi_so] if ban == 'rust' else [sys.executable, '-X', 'utf8', str(SCRIPT), *doi_so])
            if doi_so:
                lenh.insert(len(lenh) - 2, '--kho')
            p = subprocess.run(lenh, env=e, capture_output=True, text=True, encoding='utf-8', timeout=60)
            assert p.returncode == 2 and p.stdout == '' and 'error: ' in p.stderr, (ban, doi_so)


def test_client_thieu_khoa_thi_nhuong(tmp_path, gg):
    goc = _goc(tmp_path, 'x', gg, client={'installed': {'client_id': 'i', 'auth_uri': f'{gg.url}/a', 'token_uri': f'{gg.url}/t'}})
    ghi = tmp_path / 'nhuong.txt'
    ma, ra, _, url = chay('rust', tmp_path, goc, gg, goi_lai=False, env={'BANIN_LENH_NHUONG': str(ghi)})
    assert ma == 75 and ra == '' and url is None and ghi.read_text(encoding='utf-8').startswith('kho-dang-nhap\t')
    # (không thử script bật bản Rust ở đây: run_command đặt BANIN_GOC = gốc kho thật, bản Rust sẽ đọc .secrets/ của kho)


def _ps_module_path_pwsh7():
    """PSModulePath của PowerShell 7 (pwsh) — chạy bản Rust từ pwsh 7 thì powershell 5.1 con thừa hưởng biến này; không có pwsh → None."""
    try:
        r = subprocess.run(['pwsh', '-NoProfile', '-NonInteractive', '-Command',
                            '[Console]::OutputEncoding = [Text.Encoding]::UTF8; $env:PSModulePath'], capture_output=True, encoding='utf-8',
                           timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return r.stdout.strip() if r.returncode == 0 and r.stdout.strip() else None


def test_rust_chay_tu_pwsh7_van_giai_ma_duoc(tmp_path, gg):
    """Kiểm chéo #959: powershell 5.1 (DPAPI) mang PSModulePath của pwsh 7 thì Add-Type / New-Object hỏng ở máy của phiên kiểm chéo —
    bản Rust bỏ biến đó. (Máy chính 01/12/2026 không tái hiện được: test giữ để chặn hồi quy trên máy tái hiện được.)"""
    p = _ps_module_path_pwsh7()
    if not p:
        pytest.skip('máy không có pwsh 7')
    goc = _goc(tmp_path, 'x', gg)
    _token_kho(goc, gg)
    ma, ra, _, _ = chay('rust', tmp_path, goc, gg, '--trang-thai', env={'PSModulePath': p})
    assert ma == 0 and ra.strip() == '✓ Tài khoản kho: Kho@Gmail.com — đã dùng 5.0 GB / 5120.0 GB'
    (goc / '.secrets' / 'google_token_kho.dpapi').unlink()
    ma, ra, loi, _ = chay('rust', tmp_path, goc, gg, env={'PSModulePath': p})                   # đăng nhập: ghi token bằng DPAPI
    assert ma == 0 and _doc_token(goc)['refresh_token'] == 'rt-moi', ra + loi
