"""So bản Python và bản Rust của `trung_tam/trien_khai/dang_nhap_drive.py` ↔ `banin dang-nhap-drive` (rust/README.md mục Đưa bản lên,
phát hành app). Không nối Google hay máy chủ thật: một máy chủ Google giả trong tiến trình test (`/token`: đổi mã / làm mới token,
`/drive/v3/about`: Gmail của token) — file client OAuth giả trỏ `token_uri` về đó, bản Rust trỏ Drive / làm mới token kho về đó bằng
BANIN_GOOGLE_GOC_THU; trình duyệt không mở (Python: BROWSER là lệnh không làm gì; Rust: BANIN_KHONG_MO_TRINH_DUYET), test đọc dòng
"Please visit this URL…" rồi tự gọi địa chỉ quay về như trình duyệt; `ssh` là chương trình giả `lenh_gia` đầu PATH, ghi lại đối số và
nội dung token nhận qua đầu vào chuẩn.

Hai bản (có --tai-khoan-khac — bản Python gọi Drive thật khi so Gmail kho): cùng mã thoát, dòng in, lệnh ssh, nội dung token (trừ giờ
hết hạn), cùng yêu cầu đổi mã (PKCE S256 đúng). So Gmail kho (token kho mã hóa DPAPI trong .secrets của gốc giả): chỉ bản Rust — trùng
thì gửi, khác thì dừng không gửi, token kho hết hạn thì dừng trước khi mở trình duyệt.

Cần nhị phân: BANIN_LENH_RUST_TEP (hay <CARGO_TARGET_DIR | rust/target>/<release|debug>/banin) và lenh_gia (BANIN_LENH_GIA hay
…/examples/lenh_gia; `cargo build -p banin --bin banin --example lenh_gia`); không có thì bỏ qua."""

import base64
import hashlib
import json
import os
import shutil
import subprocess
import sys
import threading
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

GOC = Path(__file__).resolve().parents[1]
EXE = '.exe' if sys.platform == 'win32' else ''
PHAM_VI = 'https://www.googleapis.com/auth/drive.file'
DICH = '/etc/banin/sao_luu_drive.json'


def _tim(bien, ten, con=''):
    ung = [os.environ.get(bien)]
    ung += [Path(g) / k / con / f'{ten}{EXE}' for g in (os.environ.get('CARGO_TARGET_DIR'), GOC / 'rust' / 'target') if g
            for k in ('release', 'debug')]
    return next((Path(u) for u in ung if u and os.path.isfile(u)), None)


BANIN = _tim('BANIN_LENH_RUST_TEP', 'banin')
GIA = _tim('BANIN_LENH_GIA', 'lenh_gia', 'examples')
pytestmark = [pytest.mark.skipif(BANIN is None or GIA is None,
                                 reason='chưa dựng banin / lenh_gia (cargo build -p banin --bin banin --example lenh_gia)'),
              pytest.mark.skipif(sys.platform != 'win32', reason='máy quản trị Windows (DPAPI, lệnh ssh giả .exe)')]


class GoogleGia:
    """/token và /drive/v3/about giả; ghi lại mọi yêu cầu."""

    def __init__(self, email_moi='kho@gmail.com', lam_moi_kho=200):
        self.vet, self.email_moi, self.lam_moi_kho = [], email_moi, lam_moi_kho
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
                if than.get('grant_type') == 'refresh_token':
                    if gia.lam_moi_kho != 200:
                        return self._tra(gia.lam_moi_kho, {'error': 'invalid_grant', 'error_description': 'Token has been expired or revoked.'})
                    return self._tra(200, {'access_token': 'at-kho', 'expires_in': 3599, 'token_type': 'Bearer'})
                if than.get('code') != 'ma-thu':
                    return self._tra(400, {'error': 'invalid_grant'})
                self._tra(200, {'access_token': 'at-moi', 'expires_in': 3599, 'refresh_token': 'rt-moi', 'scope': PHAM_VI,
                                'token_type': 'Bearer'})

            def do_GET(self):
                gia.vet.append({'duong': self.path, 'auth': self.headers.get('Authorization')})
                email = {'Bearer at-kho': 'Kho@Gmail.com', 'Bearer at-moi': gia.email_moi}.get(self.headers.get('Authorization'))
                if not self.path.startswith('/drive/v3/about') or email is None:
                    return self._tra(401, {'error': {'code': 401}})
                self._tra(200, {'user': {'emailAddress': email}})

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


def _moi(tmp_path, gg, goc_gia=None):
    gia = tmp_path / 'gia'
    gia.mkdir(exist_ok=True)
    shutil.copyfile(GIA, gia / f'ssh{EXE}')
    client = tmp_path / 'client.json'
    client.write_text(json.dumps({'installed': {'client_id': 'id-thu.apps.googleusercontent.com', 'client_secret': 'bi-mat-thu',
                                                'auth_uri': f'{gg.url}/o/oauth2/auth', 'token_uri': f'{gg.url}/token'}}), encoding='utf-8')
    e = {k: v for k, v in os.environ.items() if not k.startswith(('BANIN_LENH_RUST', 'LENH_GIA_'))}
    e.update({'PATH': str(gia) + os.pathsep + os.environ.get('PATH', ''), 'LENH_GIA_SO': str(tmp_path / 'lenh.jsonl'),
              'LENH_GIA_VAO': str(tmp_path / 'vao.json'), 'PYTHONIOENCODING': 'utf-8', 'PYTHONUNBUFFERED': '1',
              'BROWSER': f'"{sys.executable.replace(chr(92), "/")}" -c pass', 'OAUTHLIB_INSECURE_TRANSPORT': '1',
              'BANIN_KHONG_MO_TRINH_DUYET': '1', 'BANIN_GOOGLE_GOC_THU': gg.url, 'BANIN_GOC': str(goc_gia or GOC)})
    return client, e


def chay(ban, tmp_path, gg, *doi_so, goc_gia=None, goi_lai=True, code='ma-thu', state=None, them=None):
    """Chạy một bản; đọc URL đăng nhập rồi gọi địa chỉ quay về như trình duyệt → (mã, stdout, stderr, url đăng nhập)."""
    client, e = _moi(tmp_path, gg, goc_gia)
    for f in ('lenh.jsonl', 'vao.json'):
        (tmp_path / f).unlink(missing_ok=True)
    argv = ['ubuntu@may-thu', '--khoa', 'khoa_thu', '--client', str(client), *doi_so]
    lenh = ([BANIN, 'dang-nhap-drive', *argv] if ban == 'rust' else
            [sys.executable, '-X', 'utf8', str(GOC / 'trung_tam' / 'trien_khai' / 'dang_nhap_drive.py'), *argv])
    p = subprocess.Popen(lenh, cwd=GOC, env=e, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding='utf-8')
    canh = threading.Timer(120, p.kill)                     # treo (chờ yêu cầu quay về mãi): giết, test đỏ thay vì treo cả lượt
    canh.start()
    dong, url = [], None
    for ln in p.stdout:
        dong.append(ln)
        if ln.startswith('Please visit this URL to authorize this application: '):
            url = ln.split(': ', 1)[1].strip()
            if goi_lai:
                q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))
                tham = urllib.parse.urlencode({'state': state or q['state'], 'code': code, 'scope': PHAM_VI, **(them or {})})
                with urllib.request.urlopen(f"{q['redirect_uri']}?{tham}", timeout=30) as r:   # đóng socket ngay, không rò fd/TIME_WAIT (#1164)
                    r.read()
            break
    try:
        ra, loi = p.communicate(timeout=120)
    finally:
        canh.cancel()
    return p.returncode, ''.join(dong) + ra, loi, url


def _ssh(tmp_path):
    f = tmp_path / 'lenh.jsonl'
    return [json.loads(x)['doi_so'] for x in f.read_text(encoding='utf-8').splitlines()] if f.is_file() else []


def _vao(tmp_path):
    f = tmp_path / 'vao.json'
    return f.read_text(encoding='utf-8') if f.is_file() else None


def _bo_url(s):
    return '\n'.join('<url>' if x.startswith('Please visit this URL') else x for x in s.splitlines())


def _pkce_dung(url, than):
    q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))
    tinh = base64.urlsafe_b64encode(hashlib.sha256(than['code_verifier'].encode()).digest()).rstrip(b'=').decode()
    return q['code_challenge_method'] == 'S256' and q['code_challenge'] == tinh and len(than['code_verifier']) == 128


def test_hai_ban_cung_lenh_ssh_cung_token(tmp_path, gg):
    kq = {}
    for ban in ('python', 'rust'):
        gg.vet.clear()
        ma, ra, loi, url = chay(ban, tmp_path, gg, '--tai-khoan-khac')
        assert ma == 0, loi
        token = json.loads(_vao(tmp_path))
        assert token.pop('expiry')
        doi = next(v for v in gg.vet if v['duong'] == '/token')
        q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))
        assert _pkce_dung(url, doi['than'])
        assert {k: q[k] for k in ('response_type', 'client_id', 'scope', 'access_type', 'prompt')} == {
            'response_type': 'code', 'client_id': 'id-thu.apps.googleusercontent.com', 'scope': PHAM_VI, 'access_type': 'offline',
            'prompt': 'consent'}
        assert q['redirect_uri'].startswith('http://localhost:') and len(q['state']) == 30
        doi['than'].pop('code_verifier')
        doi['than']['redirect_uri'] = doi['than']['redirect_uri'].split(':')[0]
        kq[ban] = {'ra': _bo_url(ra), 'loi': loi, 'ssh': _ssh(tmp_path), 'token': token, 'doi': doi,
                   'khoa_json': list(json.loads(_vao(tmp_path)))}
    assert kq['python'] == kq['rust']
    assert kq['rust']['ssh'] == [['-i', 'khoa_thu', '-o', 'BatchMode=yes', 'ubuntu@may-thu',
                                  f"sudo sh -c 'umask 077; cat > {DICH}.tmp && if getent group banin >/dev/null; then chown root:banin "
                                  f"{DICH}.tmp && chmod 640 {DICH}.tmp; fi && mv {DICH}.tmp {DICH}'"]]
    assert kq['rust']['token']['refresh_token'] == 'rt-moi' and kq['rust']['doi']['auth'].startswith('Basic ')


def test_hai_ban_state_sai_thi_dung(tmp_path, gg):
    for ban in ('python', 'rust'):
        ma, _, loi, _ = chay(ban, tmp_path, gg, '--tai-khoan-khac', state='khac')       # state lạ: dừng, không gửi gì
        assert ma == 1 and 'MismatchingStateError' in loi.strip().splitlines()[-1] and _ssh(tmp_path) == []


def _goc_co_kho(tmp_path):
    import win32crypt
    goc = tmp_path / 'goc'
    (goc / '.secrets').mkdir(parents=True)
    info = {'token': 'at-cu', 'refresh_token': 'rt-kho', 'client_id': 'id-kho', 'client_secret': 'bi-mat-kho',
            'token_uri': 'https://oauth2.googleapis.com/token'}
    (goc / '.secrets' / 'google_token_kho.dpapi').write_bytes(
        win32crypt.CryptProtectData(json.dumps(info).encode(), 'GTDD kho', None, None, None, 0))
    return goc


def test_rust_so_gmail_kho_trung_thi_gui(tmp_path, gg):
    ma, ra, loi, _ = chay('rust', tmp_path, gg, goc_gia=_goc_co_kho(tmp_path))
    assert ma == 0, loi
    lam_moi = next(v for v in gg.vet if v['than'].get('grant_type') == 'refresh_token') if gg.vet else None
    assert lam_moi and lam_moi['than']['refresh_token'] == 'rt-kho'          # luôn làm mới token kho trước (kho.refresh)
    assert [v['auth'] for v in gg.vet if v['duong'].startswith('/drive')] == ['Bearer at-kho', 'Bearer at-moi']
    assert len(_ssh(tmp_path)) == 1 and f'Đã ghi token vào {DICH} trên ubuntu@may-thu.' in ra


def test_rust_gmail_khac_kho_thi_dung(tmp_path):
    g = GoogleGia(email_moi='nguoi-khac@gmail.com')
    try:
        ma, _, loi, _ = chay('rust', tmp_path, g, goc_gia=_goc_co_kho(tmp_path))
    finally:
        g.dong()
    assert ma == 1 and loi.strip() == ('Dừng: Gmail vừa chọn không phải Gmail kho của máy này — chạy lại và chọn đúng Gmail kho (không gửi '
                                       'gì lên máy chủ)')
    assert _ssh(tmp_path) == [] and _vao(tmp_path) is None


def test_rust_token_kho_het_han_dung_truoc_trinh_duyet(tmp_path):
    g = GoogleGia(lam_moi_kho=400)
    try:
        ma, ra, loi, url = chay('rust', tmp_path, g, goc_gia=_goc_co_kho(tmp_path))
    finally:
        g.dong()
    assert ma == 1 and url is None and loi.strip().startswith('Dừng: token tài khoản kho trên máy này đã hết hạn')
    assert 'Trình duyệt sẽ mở' not in ra and _ssh(tmp_path) == []


def test_rust_tham_so_la_thi_nhuong(tmp_path, gg):
    _, e = _moi(tmp_path, gg)
    for argv in (['u@m'], ['u@m', '--kho', 'k'], ['u@m', '--khoa', 'k', '--client'], ['-h']):
        assert subprocess.run([BANIN, 'dang-nhap-drive', *argv], env=e, capture_output=True, timeout=30).returncode == 75
    assert subprocess.run([BANIN, 'dang-nhap-drive', 'u@m', '--khoa', 'k', '--client', str(tmp_path / 'khong_co.json')], env=e,
                          capture_output=True, timeout=30).returncode == 75


def test_rust_xet_state_truoc_error_va_bo_ky_tu_dieu_khien(tmp_path, gg):
    # state sai mà có error: báo state (như oauthlib), không tin error của yêu cầu lạ
    ma, _, loi, _ = chay('rust', tmp_path, gg, '--tai-khoan-khac', state='khac', them={'error': 'access_denied'})
    assert ma == 1 and 'MismatchingStateError' in loi and 'access_denied' not in loi and _ssh(tmp_path) == []
    # state đúng, error có ký tự điều khiển: in ra stderr đã bỏ ký tự điều khiển
    esc, cr, lf = chr(27), chr(13), chr(10)
    ma, _, loi, _ = chay('rust', tmp_path, gg, '--tai-khoan-khac', them={'error': f'access_denied{esc}[31m{cr}{lf}GIA'})
    assert ma == 1 and 'AccessDeniedError: (access_denied[31mGIA)' in loi and esc not in loi and _ssh(tmp_path) == []
    assert not any(v['duong'] == '/token' for v in gg.vet)                 # không đổi mã khi Google báo lỗi


def test_rust_client_khong_https_thi_nhuong(tmp_path, gg):
    client, e = _moi(tmp_path, gg)
    e.pop('BANIN_GOOGLE_GOC_THU')                           # không thử: token_uri / auth_uri http:// (cả 127.0.0.1) → nhường
    goi = [BANIN, 'dang-nhap-drive', 'u@m', '--khoa', 'k', '--client', str(client), '--tai-khoan-khac']
    assert subprocess.run(goi, env=e, capture_output=True, timeout=30).returncode == 75
    for token_uri in ('httpfoo://x/token', 'http://oauth2.googleapis.com/token', 'https://'):
        client.write_text(json.dumps({'installed': {'client_id': 'i', 'client_secret': 's', 'auth_uri': 'https://accounts.google.com/o',
                                                    'token_uri': token_uri}}), encoding='utf-8')
        assert subprocess.run(goi, env={**e, 'BANIN_GOOGLE_GOC_THU': gg.url}, capture_output=True, timeout=30).returncode == 75, token_uri


def test_rust_chay_tu_pwsh7_van_so_gmail_kho(tmp_path, gg):
    """Kiểm chéo #959: giải DPAPI token kho bằng powershell 5.1 mang PSModulePath của pwsh 7 từng hỏng → lặng lẽ bỏ bước so Gmail kho.
    Bản Rust bỏ biến đó: vẫn so (làm mới + Drive about bằng token kho) trước khi gửi."""
    try:
        r = subprocess.run(['pwsh', '-NoProfile', '-NonInteractive', '-Command',
                            '[Console]::OutputEncoding = [Text.Encoding]::UTF8; $env:PSModulePath'], capture_output=True, encoding='utf-8',
                           timeout=60)
        p = r.stdout.strip() if r.returncode == 0 else ''
    except (OSError, subprocess.TimeoutExpired):
        p = ''
    if not p:
        pytest.skip('máy không có pwsh 7')
    os.environ['PSModulePath'], cu = p, os.environ.get('PSModulePath')
    try:
        ma, ra, loi, _ = chay('rust', tmp_path, gg, goc_gia=_goc_co_kho(tmp_path))
    finally:
        if cu is None:
            os.environ.pop('PSModulePath', None)
        else:
            os.environ['PSModulePath'] = cu
    assert ma == 0, loi
    assert [v['auth'] for v in gg.vet if v['duong'].startswith('/drive')] == ['Bearer at-kho', 'Bearer at-moi']
