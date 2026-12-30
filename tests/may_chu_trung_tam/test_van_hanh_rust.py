"""So `banin-van-hanh` bản Rust (rust/crates/van_hanh) với trung_tam/trien_khai/van_hanh.py trên cùng kịch bản: lệnh giả trên PATH
(runuser, pg_dump, psql, systemctl, caddy, ss, stat… — ví dụ `lenh_gia` của crate ghi lại từng dòng lệnh), máy chủ HTTP giả cho
Drive / OAuth / ntfy / Healthchecks / API, cây thư mục máy chủ dựng dưới một thư mục tạm. Mỗi kịch bản chạy bản Python
(van_hanh_thu.py vá đường dẫn) rồi bản Rust trên hai bản sao y hệt, so: mã thoát, stdout, dòng cuối stderr, dãy lệnh đã gọi, các yêu
cầu HTTP, cây file sau khi chạy (đã bỏ mốc giờ / cổng / thư mục tạm).

Cần nhị phân: BANIN_VAN_HANH_RUST=<banin-van-hanh(.exe)> (`cargo build -p van_hanh --release --bins --examples`; lệnh giả lấy ở
<thư mục nhị phân>/examples/lenh_gia(.exe)). Không có thì bỏ qua. Không nối máy chủ / Drive / ntfy thật."""

import hashlib
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
from email.parser import BytesParser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest

GOC_REPO = Path(__file__).resolve().parents[2]
VO_PY = Path(__file__).with_name('van_hanh_thu.py')
BIEN = 'BANIN_VAN_HANH_RUST'
EXE = '.exe' if os.name == 'nt' else ''
LENH_GIA = ('runuser', 'pg_dump', 'pg_restore', 'psql', 'createdb', 'dropdb', 'pg_isready', 'systemctl', 'caddy', 'ss', 'stat',
            'kill')


@pytest.fixture(scope='module')
def nhi_phan():
    p = os.environ.get(BIEN)
    if not p or not Path(p).is_file():
        pytest.skip(f'chưa có nhị phân banin-van-hanh ({BIEN}=<đường dẫn>, cargo build -p van_hanh --release --bins --examples)')
    gia = Path(p).parent / 'examples' / f'lenh_gia{EXE}'
    if not gia.is_file():
        pytest.skip(f'chưa có lệnh giả {gia} (cargo build -p van_hanh --release --examples)')
    return Path(p), gia


def _cong_trong():
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        return s.getsockname()[1]


# ---------------------------------------------------------------------------------------------------------------- máy chủ giả
class Drive:
    """Drive v3 tối giản (files.list theo hai dạng q bản Python dùng, lật trang 4 file / trang, tạo thư mục, tải lên multipart /
    nối tiếp, tải về có Range, vào thùng rác), OAuth token, about, ntfy, Healthchecks, /api/v1/suc-khoe."""

    def __init__(self):
        self.tep, self.dem, self.phien_tai = {}, 0, {}
        self.nhat_ky = []
        self.token = 'ok'               # ok | invalid_grant | 503
        self.about = 200
        self.api = {'ok': True}         # dict | 'hong' (500)
        self.khoa = threading.Lock()

    def them(self, ten, cha=None, noi_dung=None, thu_muc=False, thuoc_tinh=None, sha=None):
        with self.khoa:
            self.dem += 1
            i = f'f{self.dem:03d}'
        f = {'id': i, 'name': ten, 'mimeType': 'application/vnd.google-apps.folder' if thu_muc else 'application/octet-stream',
             'parents': [cha] if cha else [], 'properties': thuoc_tinh or {}, 'trashed': False, 'createdTime': f'2026-01-01T00:00:{self.dem:02d}Z',
             'noi_dung': noi_dung if noi_dung is not None else b''}
        f['sha'] = sha
        self.tep[i] = f
        return i

    def tai_nguyen(self, f):
        b = f['noi_dung']
        d = {'id': f['id'], 'name': f['name'], 'mimeType': f['mimeType'], 'parents': f['parents'], 'createdTime': f['createdTime'],
             'properties': f['properties']}
        if f['mimeType'] != 'application/vnd.google-apps.folder':
            d.update(size=str(len(b)), sha256Checksum=f['sha'] or hashlib.sha256(b).hexdigest(), md5Checksum=hashlib.md5(b).hexdigest(),
                     version='3')
        return d

    def ten_id(self, i):
        f = self.tep.get(i)
        return f'id:{f["name"]}' if f else i


def _ten_trong_goi(b):
    import io
    import tarfile
    with tarfile.open(fileobj=io.BytesIO(b)) as t:
        return sorted((m.name, m.type.decode(), m.size) for m in t.getmembers())


# PC-2: bản dump CSDL + gói cấu hình mã hóa (muối ngẫu nhiên mỗi tệp → byte hai bản khác nhau). Cả hai bản dùng chung KHOA_THU; test
# tự mã hóa / giải mã theo dạng tệp ghi ở van_hanh.py (không gọi hàm của nó — bản Rust phải ra đúng dạng đó), so bản rõ.
KHOA_THU = bytes(range(32))
DAU_MA_HOA = b'banin-sao-luu/1\n'


def _van_tay(khoa):
    return hashlib.sha256(b'banin-sao-luu/van-tay\n' + khoa).digest()[:8]


def _aead(khoa, muoi):
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.ciphers.aead import ChaCha20Poly1305
    from cryptography.hazmat.primitives.kdf.hkdf import HKDF
    return ChaCha20Poly1305(HKDF(hashes.SHA256(), 32, muoi, b'banin-sao-luu/1 khoa tep').derive(khoa))


def ma_hoa_thu(noi, khoa=KHOA_THU):
    dau = DAU_MA_HOA + _van_tay(khoa) + os.urandom(16)
    a, khuc = _aead(khoa, dau[24:]), [noi[i:i + (1 << 16)] for i in range(0, len(noi), 1 << 16)] or [b'']
    return dau + b''.join(a.encrypt(i.to_bytes(11, 'big') + bytes([i == len(khuc) - 1]), k, dau) for i, k in enumerate(khuc))


def giai_ma_thu(b, khoa=KHOA_THU):
    dau, than = b[:40], b[40:]
    assert dau.startswith(DAU_MA_HOA) and dau[16:24] == _van_tay(khoa)
    a, n = _aead(khoa, dau[24:]), (1 << 16) + 16
    khuc = [than[i:i + n] for i in range(0, len(than), n)]
    return b''.join(a.decrypt(i.to_bytes(11, 'big') + bytes([i == len(khuc) - 1]), k, dau) for i, k in enumerate(khuc))


def _giai_ma_duoc(b):
    from cryptography.exceptions import InvalidTag
    try:
        return b.startswith(DAU_MA_HOA) and giai_ma_thu(b) is not None
    except (InvalidTag, AssertionError):
        return False


def _noi_dung(ten, b):
    """Nội dung tải lên / ghi đĩa đem so: bản mã hóa → giải mã bằng KHOA_THU (đánh dấu 'enc'); gói .tar.gz → danh sách tệp trong gói
    (tarfile của Python và bản Rust ra byte khác); còn lại sha256."""
    enc = b.startswith(DAU_MA_HOA)
    if enc:
        b, ten = giai_ma_thu(b), ten.removesuffix('.enc')
    nd = _ten_trong_goi(b) if ten.endswith('.tar.gz') else hashlib.sha256(b).hexdigest()
    return ['enc', nd] if enc else nd


def may_chu(dr):
    class Xu(BaseHTTPRequestHandler):
        protocol_version = 'HTTP/1.1'

        def log_message(self, *a):
            pass

        def gui(self, ma, than=b'', kieu='application/json', them=()):
            if isinstance(than, (dict, list)):
                than = json.dumps(than).encode()
            self.send_response(ma)
            self.send_header('Content-Type', kieu)
            self.send_header('Content-Length', str(len(than)))
            for k, v in them:
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(than)

        def than(self):
            n = int(self.headers.get('Content-Length') or 0)
            return self.rfile.read(n) if n else b''

        def ghi(self, **kw):
            with dr.khoa:
                dr.nhat_ky.append({'method': self.command, **kw})

        def do_GET(self):
            self.xu('GET')

        def do_POST(self):
            self.xu('POST')

        def do_PATCH(self):
            self.xu('PATCH')

        def do_PUT(self):
            self.xu('PUT')

        def xu(self, method):
            u = urlsplit(self.path)
            q = {k: v[0] for k, v in parse_qs(u.query, keep_blank_values=True).items()}
            b = self.than()
            duong = u.path
            if duong == '/token':
                form = {k: v[0] for k, v in parse_qs(b.decode()).items()}
                self.ghi(duong='/token', form=form)
                if dr.token == 'ok':
                    return self.gui(200, {'access_token': 'tk', 'expires_in': 3599, 'scope': form.get('scope'), 'token_type': 'Bearer'})
                if dr.token == '503':
                    return self.gui(503, {'error': 'temporarily_unavailable'})
                return self.gui(400, {'error': 'invalid_grant', 'error_description': 'Token has been expired or revoked.'})
            if duong.startswith('/ntfy'):
                self.ghi(duong=duong, json=json.loads(b))
                return self.gui(200, {'id': 'x'})
            if duong.startswith('/hc'):
                self.ghi(duong=duong, than=b.decode('utf-8'))
                return self.gui(200, b'OK', 'text/plain')
            if duong == '/api/v1/suc-khoe':
                if dr.api == 'hong':
                    return self.gui(500, b'loi', 'text/plain')
                return self.gui(200, dr.api)
            if not duong.startswith(('/drive/v3', '/upload/drive/v3')):
                return self.gui(404, b'{}')
            if self.headers.get('Authorization') != 'Bearer tk':
                self.ghi(duong=duong, loi='401')
                return self.gui(401, {'error': {'errors': [{'reason': 'authError'}]}})
            if duong == '/drive/v3/about':
                self.ghi(duong=duong, q=q)
                return self.gui(dr.about, {'user': {'emailAddress': 'kho@x'}} if dr.about == 200 else
                                {'error': {'errors': [{'reason': 'userRateLimitExceeded' if dr.about == 403 else 'x'}]}})
            if duong == '/drive/v3/files' and method == 'GET':
                return self.liet_ke(q)
            if duong == '/drive/v3/files' and method == 'POST':
                meta = json.loads(b)
                i = dr.them(meta['name'], (meta.get('parents') or [None])[0], thu_muc=True, thuoc_tinh=meta.get('properties'))
                self.ghi(duong=duong, q=q, json=meta)
                return self.gui(200, {'id': i})
            m = re.fullmatch(r'/drive/v3/files/(\w+)', duong)
            if m and method == 'PATCH':
                meta = json.loads(b)
                f = dr.tep[m.group(1)]
                f['trashed'] = bool(meta.get('trashed'))
                self.ghi(duong=f'/drive/v3/files/{dr.ten_id(m.group(1))}', q=q, json=meta)
                return self.gui(200, dr.tai_nguyen(f))
            if m and method == 'GET':
                f = dr.tep[m.group(1)]
                if q.get('alt') != 'media':
                    self.ghi(duong=f'/drive/v3/files/{dr.ten_id(m.group(1))}', q=q)
                    return self.gui(200, {'version': '3', 'md5Checksum': hashlib.md5(f['noi_dung']).hexdigest()})
                self.ghi(duong=f'/drive/v3/files/{dr.ten_id(m.group(1))}', q=q, range=self.headers.get('Range'))
                return self.gui(200, f['noi_dung'], 'application/octet-stream')
            if duong == '/upload/drive/v3/files' and q.get('uploadType') == 'multipart':
                kieu = self.headers.get('Content-Type')
                tin = BytesParser().parsebytes(f'Content-Type: {kieu}\r\n\r\n'.encode() + b)
                phan = tin.get_payload()
                meta = json.loads(phan[0].get_payload(decode=True))
                noi = phan[1].get_payload(decode=True)
                self.ghi(duong=duong, q=q, json=meta, mime=phan[1].get_content_type(), sha=_noi_dung(meta['name'], noi))
                return self.gui(200, self.tao_tep(meta, noi))
            if duong == '/upload/drive/v3/files' and q.get('uploadType') == 'resumable' and method == 'POST':
                meta = json.loads(b)
                n = len(dr.phien_tai) + 1
                dr.phien_tai[str(n)] = {'meta': meta, 'b': b''}
                self.ghi(duong=duong, q=q, json=meta, mime=self.headers.get('X-Upload-Content-Type'),
                         dai=self.headers.get('X-Upload-Content-Length'))
                host = self.headers.get('Host')
                return self.gui(200, b'', them=[('Location', f'http://{host}/upload/drive/v3/files?uploadType=resumable&upload_id={n}')])
            if duong == '/upload/drive/v3/files' and method == 'PUT':
                p = dr.phien_tai[q['upload_id']]
                cr = self.headers.get('Content-Range')
                p['b'] += b
                tong = int(cr.rsplit('/', 1)[1])
                # bản mã hóa: byte từng khối khác nhau giữa hai bản → so bản rõ của cả tệp ở khối cuối
                self.ghi(duong=duong, q={'uploadType': 'resumable'}, range=cr,
                         sha=_noi_dung(p['meta']['name'], p['b']) if len(p['b']) >= tong else None)
                if len(p['b']) >= tong:
                    return self.gui(200, self.tao_tep(p['meta'], p['b']))
                return self.gui(308, b'', 'text/plain', them=[('Range', f'bytes=0-{len(p["b"]) - 1}')])
            return self.gui(404, b'{}')

        def tao_tep(self, meta, noi):
            i = dr.them(meta['name'], (meta.get('parents') or [None])[0], noi, thuoc_tinh=meta.get('properties'))
            d = dr.tai_nguyen(dr.tep[i])
            return {k: d[k] for k in ('id', 'name', 'size', 'sha256Checksum')}

        def liet_ke(self, q):
            dk = q['q']
            m = re.fullmatch(r"'(\w+)' in parents and trashed = false", dk)
            if m:
                ds = [f for f in dr.tep.values() if m.group(1) in f['parents'] and not f['trashed']]
            else:
                assert dk == ("mimeType = 'application/vnd.google-apps.folder' and trashed = false and properties has "
                              "{ key='banin_sao_luu' and value='1' }"), dk
                ds = [f for f in dr.tep.values() if f['mimeType'].endswith('folder') and not f['trashed']
                      and f['properties'].get('banin_sao_luu') == '1']
            ds.sort(key=lambda f: f['name'] if q.get('orderBy') == 'name' else f['createdTime'])
            dau = int(q.get('pageToken') or 0)
            trang = ds[dau:dau + 4]
            q_ghi = {k: v for k, v in q.items() if k != 'pageToken'}
            if 'parents' in dk and m:
                q_ghi['q'] = f"'{dr.ten_id(m.group(1))}' in parents and trashed = false"
            self.ghi(duong='/drive/v3/files', q=q_ghi, trang=dau)
            d = {'files': [dr.tai_nguyen(f) for f in trang]}
            if dau + 4 < len(ds):
                d['nextPageToken'] = str(dau + 4)
            return self.gui(200, d)
    s = ThreadingHTTPServer(('127.0.0.1', 0), Xu)
    s.daemon_threads = True
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return s


# ---------------------------------------------------------------------------------------------------------------- dựng thế giới
SHA = [hashlib.sha256(f'tep {i}'.encode()).hexdigest() for i in range(6)]


def tep_kho(goc, i, cu_gio=0):
    sha = SHA[i]
    p = goc / 'var' / 'lib' / 'banin' / 'kho_tep' / sha[:2] / sha[2:4] / sha
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(f'tep {i}'.encode())
    if cu_gio:
        t = time.time() - cu_gio * 3600
        os.utime(p, (t, t))
    return p


def ghi(p, nd, mtime=None):
    p.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(nd, bytes):
        p.write_bytes(nd)
    else:
        p.write_text(nd, encoding='utf-8', newline='\n')
    if mtime is not None:
        os.utime(p, (mtime, mtime))


def token(goc, tuoi_ngay=0):
    ghi(goc / 'etc' / 'banin' / 'sao_luu_drive.json',
        json.dumps({'refresh_token': 'r', 'client_id': 'c', 'client_secret': 's', 'token_uri': 'https://oauth2.googleapis.com/token'}),
        time.time() - tuoi_ngay * 86400)


def hien_van_tay(khoa):
    return '-'.join(_van_tay(khoa).hex()[i:i + 4] for i in range(0, 16, 4))


def env_vh(goc, port, khoa=KHOA_THU, **them):
    """van_hanh.env + tệp khóa mã hóa bản sao lưu (khoa=None: chưa có khóa); SAO_LUU_VAN_TAY mặc định = dấu vân tay của khóa đó (đã cất
    bản sao khóa — kiem-tra không báo)."""
    d = {'TEN_MIEN': '', 'NTFY_URL': f'http://127.0.0.1:{port}/ntfy/banin-thu', 'HC_URL': f'http://127.0.0.1:{port}/hc',
         'SAO_LUU_GIU': '30', **({'SAO_LUU_VAN_TAY': hien_van_tay(khoa)} if khoa is not None else {}), **them}
    ghi(goc / 'etc' / 'banin' / 'van_hanh.env', ''.join(f'{k}={v}\n' for k, v in d.items()))
    if khoa is not None:
        ghi(goc / 'etc' / 'banin' / 'sao_luu_khoa', f'banin-sao-luu-1:{khoa.hex()}\n')


def drive_he_thong(dr, kho=True):
    goc = dr.them('Bá Nin — hệ thống (không sửa)', thu_muc=True, thuoc_tinh={'banin_sao_luu': '1'})
    csdl = dr.them('csdl', goc, thu_muc=True, thuoc_tinh={'banin_sao_luu': '1'})
    tm_kho = dr.them('kho_tep', goc, thu_muc=True, thuoc_tinh={'banin_sao_luu': '1'}) if kho else None
    return goc, csdl, tm_kho


def ban_cu(dr, csdl):
    for d in range(1, 6):
        dr.them(f'banin-2026-10-{d:02d}_0205.dump', csdl, f'dump {d}'.encode(), thuoc_tinh={'loai': 'csdl'})
        dr.them(f'he_thong-2026-10-{d:02d}_0205.tar.gz', csdl, f'goi {d}'.encode(), thuoc_tinh={'loai': 'he_thong'})


CADDY = 'a.vn, b.sslip.io {\n\tencode zstd gzip\n\treverse_proxy 127.0.0.1:8600\n}\n'
CADDY_CUA = ('a.vn {\n\t# banin-cua: bật\n\treverse_proxy 127.0.0.1:8602 127.0.0.1:8600 {\n\t\tlb_policy first\n\t}\n\t# hết banin-cua\n}\n')


def ban_rust(goc, gia, ten='a' * 12, tep=('banin', 'banin-may-chu', 'banin-phu-phan-loai', 'libbanin_loi.so'), ca=True, d=None):
    """Thư mục một bản Rust (nhị phân = lệnh giả; Windows thêm bản .exe để chạy được), NGUON, SHA256SUMS."""
    d = d or goc / 'opt' / 'banin' / 'rust' / ten
    d.mkdir(parents=True, exist_ok=True)
    for t in tep:
        shutil.copyfile(gia, d / t)
        if EXE and t in ('banin', 'banin-may-chu'):
            shutil.copyfile(gia, d / f'{t}{EXE}')
    if ca:
        ghi(d / 'ca' / 'ca.py', 'print(1)\n')
    ghi(d / 'NGUON', f'commit={ten.ljust(40, "0")}\ncay=abc\n')
    dong = [f'{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.relative_to(d).as_posix()}' for p in sorted(d.rglob('*'))
            if p.is_file() and p.name != 'SHA256SUMS']
    ghi(d / 'SHA256SUMS', ''.join(x + '\n' for x in dong))
    return d


def lien_ket(goc, **lk):
    b = {str(goc / 'opt' / 'banin' / 'rust' / k).replace('\\', '/'): v for k, v in lk.items()}
    ghi(goc / '.lien_ket.json', json.dumps(b, ensure_ascii=False, indent=1))


def may_python(goc, gia):
    p = goc / 'opt' / 'banin' / 'venv' / 'bin' / f'python{EXE}'
    p.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(gia, p)


# ---------------------------------------------------------------------------------------------------------------- chạy, chuẩn hóa
def _chuan(s, goc, cong):
    for g in (str(goc), str(goc).replace('\\', '/'), str(goc).replace('\\', '\\\\')):
        s = s.replace(g, '<GOC>')
    s = s.replace('\\', '/')
    for c in cong:
        s = s.replace(f':{c}', ':<CONG>').replace(f' {c}', ' <CONG>').replace(f'({c})', '(<CONG>)')
    s = re.sub(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?\+00:00', '<LUC>', s)
    s = re.sub(r'\d{4}-\d{2}-\d{2}_\d{4}', lambda m: m.group() if m.group().startswith('2026-10-') else '<NHAN>', s)
    s = re.sub(r'\b1[78]\d{8}(\.\d+)?', '<GIO>', s)
    s = re.sub(r'"giay": [\d.]+', '"giay": <G>', s)
    s = re.sub(r'\d+ MB, [\d.]+ MB/giây', '<MB>', s)
    s = re.sub(r'(tmp|banin_cua_)[a-z0-9_]{8}', r'\1XXXX', s)
    s = re.sub(r'/[^ \'"]*?/banin-van-hanh-\d+/[^ \'"]+', '<TAM>', s)
    s = re.sub(r'[^\s\'"]*banin-khoi-phuc-[^\s\'"]+\.list', '<DS_LOC>', s)
    return s


def _cay(goc):
    """{đường dẫn tương đối: nội dung (chữ) | sha256} — bỏ .lien_ket.json (so riêng) và lệnh giả."""
    ra = {}
    for p in sorted(goc.rglob('*')):
        if not p.is_file():
            continue
        r = p.relative_to(goc).as_posix()
        if r.startswith(('bin/', 'nhat_ky', 'kich_ban', 'thu.json')):
            continue
        b = p.read_bytes()
        if b.startswith(DAU_MA_HOA):
            ra[r] = _noi_dung(r, b)
            continue
        if r.endswith('.tar.gz'):
            import tarfile
            with tarfile.open(p) as t:
                ra[r] = sorted(m.name for m in t.getmembers())
            continue
        try:
            # Windows: Python ghi CRLF khi write_text không đặt newline (máy chủ Linux: LF như bản Rust); WindowsPath xếp không
            # phân biệt hoa thường nên SHA256SUMS ra thứ tự khác (Linux: theo byte như bản Rust) → so tập dòng
            ra[r] = b.decode('utf-8').replace('\r\n', '\n')
            if r.endswith('SHA256SUMS'):
                ra[r] = ''.join(sorted(ra[r].splitlines(keepends=True)))
        except UnicodeDecodeError:
            ra[r] = hashlib.sha256(b).hexdigest()
    return ra


def chay(ban, nhi_phan, goc, dr, port, args, lenh=None, cfg=None, timeout=240):
    nhi, gia = nhi_phan
    bin_ = goc / 'bin'
    bin_.mkdir(exist_ok=True)
    for t in LENH_GIA:
        shutil.copyfile(gia, bin_ / f'{t}{EXE}')
    (goc / 'kich_ban.json').write_text(json.dumps(lenh or {}), encoding='utf-8')
    nk = goc / 'nhat_ky.jsonl'
    nk.write_text('', encoding='utf-8')
    c = {'goc': str(goc), 'google': f'http://127.0.0.1:{port}', 'cong_api': port, 'cong_cua': port, 'lien_ket_gia': True,
         'root': False, **(cfg or {})}
    (goc / 'thu.json').write_text(json.dumps(c), encoding='utf-8')
    env = {**os.environ, 'PATH': str(bin_) + os.pathsep + os.environ.get('PATH', ''), 'BANIN_VAN_HANH_THU': str(goc / 'thu.json'),
           'LENH_GIA_NHAT_KY': str(nk), 'LENH_GIA_KICH_BAN': str(goc / 'kich_ban.json'), 'NO_PROXY': '127.0.0.1,localhost',
           'no_proxy': '127.0.0.1,localhost', 'PYTHONUTF8': '1', 'PYTHONUNBUFFERED': '1'}
    for k in ('HTTP_PROXY', 'HTTPS_PROXY', 'http_proxy', 'https_proxy', 'ALL_PROXY'):
        env.pop(k, None)
    dr.nhat_ky.clear()
    lenh_chay = [sys.executable, '-X', 'utf8', str(VO_PY), *args] if ban == 'py' else [str(nhi), *args]
    r = subprocess.run(lenh_chay, capture_output=True, env=env, timeout=timeout, cwd=goc)
    cong = [port, c['cong_api'], c['cong_cua']]
    ra = r.stdout.decode('utf-8', 'replace')
    loi = [x for x in r.stderr.decode('utf-8', 'replace').splitlines() if x.strip()]
    goi = [json.loads(x) for x in nk.read_text(encoding='utf-8').splitlines() if x.strip()]
    http = sorted(json.dumps(x, sort_keys=True, ensure_ascii=False) for x in dr.nhat_ky)
    lk = json.loads((goc / '.lien_ket.json').read_text(encoding='utf-8')) if (goc / '.lien_ket.json').is_file() else {}
    return {
        'ma': r.returncode,
        'ra': _chuan(ra, goc, cong).splitlines(),
        'loi': _chuan(loi[-1], goc, cong) if loi else '',
        'goi': [_chuan(json.dumps(x, ensure_ascii=False), goc, cong) for x in goi],
        'http': [_chuan(x, goc, cong) for x in http],
        'cay': {k: _chuan(v, goc, cong) if isinstance(v, str) else v for k, v in _cay(goc).items()},
        'lien_ket': {_chuan(k, goc, cong): v for k, v in lk.items()},
        'stderr': r.stderr.decode('utf-8', 'replace'),
    }


def hai_ban(nhi_phan, tmp_path, dung, args, lenh=None, cfg=None, may=None):
    """Dựng cùng thế giới hai lần (Python, Rust), chạy, trả hai kết quả. Tham số GUI / APP / BAN / KHO → đường dẫn dưới gốc của
    từng bản."""
    kq = {}
    for ban in ('py', 'rs'):
        goc = tmp_path / ban
        thay = {'GUI': goc / 'gui', 'APP': goc / 'opt' / 'banin' / 'app', 'BAN': goc / 'opt' / 'banin' / 'rust' / ('a' * 12),
                'KHO': goc / 'KHO'}
        a = [str(thay[x]) if x in thay else x for x in args]
        dr = Drive()
        if may:
            may(dr)
        s = may_chu(dr)
        try:
            port = s.server_address[1]
            goc.mkdir()
            (goc / 'opt' / 'banin' / 'app' / 'trung_tam' / 'trien_khai').mkdir(parents=True)
            c = dict(cfg or {})
            if callable(c.get('cong_api')):
                c['cong_api'] = c['cong_api']()
            dung(goc, dr, port)
            kq[ban] = chay(ban, nhi_phan, goc, dr, port, a, lenh, c)
            drv = []
            for f in dr.tep.values():
                ten = _chuan(f['name'], goc, [port])
                b = f['noi_dung']
                if ten.startswith('he_thong-<NHAN>'):
                    nd = 'goi'
                elif _giai_ma_duoc(b):
                    nd = 'enc:' + hashlib.sha256(giai_ma_thu(b)).hexdigest()[:12]
                else:                       # bản thô, hay bản mã hóa test cố ý làm hỏng (byte như nhau ở hai bản)
                    nd = hashlib.sha256(b).hexdigest()[:12]
                drv.append(json.dumps([ten, [_chuan(dr.ten_id(x), goc, [port]) for x in f['parents']], f['trashed'], nd],
                                      ensure_ascii=False))
            kq[ban]['drive'] = sorted(drv)
        finally:
            s.shutdown()
            s.server_close()
    return kq['py'], kq['rs']


def so(py, rs, bo=()):
    import difflib
    for k in ('ma', 'ra', 'loi', 'goi', 'http', 'cay', 'lien_ket', 'drive'):
        if k in bo or py[k] == rs[k]:
            continue
        a, b = py[k], rs[k]
        if isinstance(a, dict):
            a = [f'{x}: {a[x]!r}' for x in sorted(a)]
            b = [f'{x}: {b[x]!r}' for x in sorted(b)]
        if isinstance(a, list):
            lech = '\n'.join(difflib.unified_diff([str(x) for x in a], [str(x) for x in b], 'python', 'rust', lineterm='', n=0))
        else:
            lech = f'Python: {a!r}\nRust:   {b!r}'
        pytest.fail(f'{k} lệch\n{lech[:6000]}\n--- stderr Python:\n{py["stderr"][-1200:]}\n--- stderr Rust:\n{rs["stderr"][-1200:]}')


# ---------------------------------------------------------------------------------------------------------------- kịch bản
PSQL_KHOI_PHUC = [
    {'khop': "datname = 'banin'", 'ra': '1\n'},
    {'khop': 'datname', 'ra': ''},
    {'khop': 'from pg_tables', 'ra': 'alembic_version\nho_so\nviec\n'},
    {'khop': "-d banin_khoi_phuc_thu -c select 'alembic_version'", 'ra': 'alembic_version|1\nho_so|7\nviec|2\n'},
    {'khop': "-d moi -c select 'alembic_version'", 'ra': 'alembic_version|1\nho_so|7\nviec|2\n'},
    {'khop': "-d banin -c select 'alembic_version'", 'ra': 'alembic_version|1\nho_so|9\nviec|2\n'},
    {'khop': '_sqlx_migrations', 'ra': 'sqlx-0007\n'},
]


def test_sao_luu_noi_tiep_kho_tep_bo_ban_cu(nhi_phan, tmp_path):
    def dung(goc, dr, port):
        env_vh(goc, port)
        token(goc)
        _, csdl, kho = drive_he_thong(dr)
        ban_cu(dr, csdl)
        for i in range(5):
            tep_kho(goc, i)
        dr.them(SHA[0], kho, b'tep 0', thuoc_tinh={'loai': 'kho_tep'})
        dr.them(SHA[1], kho, b'tep 1', thuoc_tinh={'loai': 'kho_tep'}, sha='f' * 64)       # Drive lệch nội dung → tải lại
        ghi(goc / 'etc' / 'banin' / 'trung_tam.env', 'TRUNG_TAM_DB_URL=x\n')
        ghi(goc / 'var' / 'lib' / 'banin' / 'ban_app' / 'win' / 'BanNin.zip', b'zip')
        ghi(goc / 'etc' / 'caddy' / 'Caddyfile', CADDY)
    py, rs = hai_ban(nhi_phan, tmp_path, dung, ['sao-luu'],
                     {'pg_dump': [{'ra_byte': 6 * 1024 * 1024 + 123}]})
    assert py['ma'] == 0 and any('"kho_tep"' in x for x in py['ra']), py['stderr']
    assert any('resumable' in x for x in py['http'])
    # tải kho tệp song song: mỗi luồng một phiên HTTP, tự lấy token — số luồng thật sự nhận việc (4 tệp, 6 luồng) tùy lịch chạy
    # của máy ở cả hai bản, nên số dòng /token lệch ngẫu nhiên; so tập dòng /token, các yêu cầu khác so đủ
    for ban in (py, rs):
        tk = [x for x in ban['http'] if '"duong": "/token"' in x]
        ban['http'] = sorted(set(tk)) + [x for x in ban['http'] if x not in tk]
    so(py, rs)
    # PC-2: chỉ bản mã hóa lên Drive (bản dump lớn đi đường nối tiếp, gói cấu hình multipart), gói không mang tệp khóa
    http = [json.loads(x) for x in py['http'] if '/upload/' in x]
    ten = [h['json']['name'] for h in http if 'json' in h]
    assert {'banin-<NHAN>.dump.enc', 'he_thong-<NHAN>.tar.gz.enc'} <= set(ten) and not any(t.endswith(('.dump', '.tar.gz')) for t in ten)
    goi = next(h['sha'] for h in http if h.get('json', {}).get('name', '').startswith('he_thong-'))
    assert goi[0] == 'enc' and 'etc/banin/trung_tam.env' in [m[0] for m in goi[1]] and not any('khoa' in m[0] for m in goi[1])
    assert [h['sha'][0] for h in http if h['method'] == 'PUT' and h['sha']] == ['enc']


def test_sao_luu_drive_trong_tao_thu_muc(nhi_phan, tmp_path):
    def dung(goc, dr, port):
        env_vh(goc, port)
        token(goc)
    py, rs = hai_ban(nhi_phan, tmp_path, dung, ['sao-luu'], {'pg_dump': [{'ra_byte': 2000}]})
    assert py['ma'] == 0, py['stderr']
    so(py, rs)


@pytest.mark.parametrize('kieu', ['pg_dump', 'token', 'invalid_grant'])
def test_sao_luu_hong_ghi_trang_thai_va_bao(nhi_phan, tmp_path, kieu):
    def dung(goc, dr, port):
        env_vh(goc, port)
        if kieu != 'token':
            token(goc)
        ghi(goc / 'var' / 'lib' / 'banin-van-hanh' / 'sao_luu.json', json.dumps({'luc': '2026-11-20T01:02:03+00:00', 'xong': True}))
    py, rs = hai_ban(nhi_phan, tmp_path, dung, ['sao-luu'], {'pg_dump': [{'ma': 1, 'loi': 'pg_dump: lỗi\n'}]},
                     may=(lambda dr: setattr(dr, 'token', 'invalid_grant')) if kieu == 'invalid_grant' else None)
    assert py['ma'] == 1 and 'loi_cuoi' in py['cay']['var/lib/banin-van-hanh/sao_luu.json']
    so(py, rs)


def test_khoi_phuc_liet_ke(nhi_phan, tmp_path):
    def dung(goc, dr, port):
        env_vh(goc, port)
        token(goc)
        _, csdl, kho = drive_he_thong(dr)
        ban_cu(dr, csdl)
        for i in range(3):
            dr.them(SHA[i], kho, f'tep {i}'.encode(), thuoc_tinh={'loai': 'kho_tep'})
    py, rs = hai_ban(nhi_phan, tmp_path, dung, ['khoi-phuc', '--liet-ke'])
    assert py['ma'] == 0 and py['ra'][-1] == 'kho tệp trên Drive: 3 tệp'
    so(py, rs)


@pytest.mark.parametrize('args', [['khoi-phuc', '--csdl', 'moi', '--kho-tep', 'KHO'], ['khoi-phuc', '--csdl', 'banin'],
                                  ['khoi-phuc', '--csdl', 'moi', '--ban', 'banin-2026-10-02_0205.dump'],
                                  ['khoi-phuc', '--kho-tep', 'KHO'], ['khoi-phuc', '--csdl=moi', '--ban', 'khong-co.dump']])
def test_khoi_phuc_vao_csdl_moi_va_kho_tep(nhi_phan, tmp_path, args):
    def dung(goc, dr, port):
        env_vh(goc, port)
        token(goc)
        _, csdl, kho = drive_he_thong(dr)
        ban_cu(dr, csdl)
        for i in range(5):
            dr.them(SHA[i], kho, f'tep {i}'.encode(), thuoc_tinh={'loai': 'kho_tep'})
        ghi(goc / 'KHO' / SHA[2][:2] / SHA[2][2:4] / SHA[2], b'tep 2')                  # đã có: không tải lại
    py, rs = hai_ban(nhi_phan, tmp_path, dung, args, {'psql': PSQL_KHOI_PHUC, 'pg_restore': [{'doc_vao': True}]})
    so(py, rs)
    # Dump thật mang CREATE EXTENSION pg_stat_statements mà pg_restore --role banin không tạo được (thử khôi phục
    # 20/12/2026 hỏng): hai bản tạo trước bằng postgres, sau createdb và trước pg_restore.
    if py['ma'] == 0 and any('createdb' in x for x in py['goi']):
        tao = next(i for i, x in enumerate(py['goi']) if 'createdb' in x)
        ext = next(i for i, x in enumerate(py['goi']) if 'CREATE EXTENSION IF NOT EXISTS pg_stat_statements' in x)
        phuc = next(i for i, x in enumerate(py['goi']) if '--exit-on-error' in x)
        assert tao < ext < phuc, py['goi']


def test_khoi_phuc_loc_comment_extension(nhi_phan, tmp_path):
    """Thử khôi phục 21/12/2026: qua CREATE EXTENSION (tạo trước bằng postgres) nhưng pg_restore --role banin dừng ở
    COMMENT ON EXTENSION pg_stat_statements (`must be owner of extension`, owner là postgres). Hai bản phải đọc danh
    sách `pg_restore -l`, bỏ mục COMMENT - EXTENSION, khôi phục bằng `-L` danh sách đã lọc; mục khác giữ nguyên."""
    def dung(goc, dr, port):
        env_vh(goc, port)
        token(goc)
        _, csdl, _ = drive_he_thong(dr)
        ban_cu(dr, csdl)
    toc = (';\n; Archive created at 2026-12-21 00:06:00\n;\n'
           '5; 3079 16384 EXTENSION - pg_stat_statements postgres\n'
           '3246; 0 0 COMMENT - EXTENSION pg_stat_statements postgres\n'
           '215; 1259 16385 TABLE public ho_so banin\n'
           '3247; 0 0 COMMENT - TABLE public ho_so banin\n')
    # `=-l` khớp đúng toàn bộ tham số: khớp chuỗi con '-l' từng dính vào tên tệp tạm Python `banin-khoi-phuc-l….list`
    # (ký tự ngẫu nhiên đầu là 'l', ~1/36 lượt) khiến lệnh pg_restore thứ hai in lại TOC 7 dòng còn bản Rust (tên tạm
    # toàn số) thì không — flake Kiểm #795 (#1678), subset #796 xanh.
    py, rs = hai_ban(nhi_phan, tmp_path, dung, ['khoi-phuc', '--csdl', 'moi'],
                     {'psql': PSQL_KHOI_PHUC,
                      'pg_restore': [{'khop': '=-l', 'ra': toc, 'doc_vao': True}, {'doc_vao': True}]})
    so(py, rs)
    assert py['ma'] == 0, py['stderr']
    liet_ke = [x for x in py['goi'] if '"-l"' in x and '"lenh": "pg_restore"' in x]
    phuc = [x for x in py['goi'] if '--exit-on-error' in x and '"lenh": "pg_restore"' in x]
    assert len(liet_ke) == 1 and len(phuc) == 1 and '"-L", "<DS_LOC>"' in phuc[0], py['goi']


@pytest.mark.parametrize('args', [['khoi-phuc', '--csdl', 'moi'], ['khoi-phuc', '--csdl', 'moi', '--ban=']])
def test_khoi_phuc_ban_moi_nhat_qua_nho_bat_chon_ro(nhi_phan, tmp_path, args):
    """KT-7: máy mới đã chạy sao-luu → bản mới nhất là của CSDL trống, nhỏ chưa tới một nửa bản lớn nhất: dừng cùng câu, chưa tải gì,
    chưa tạo CSDL; chọn rõ --ban thì khôi phục bản đó."""
    def dung(goc, dr, port):
        env_vh(goc, port)
        token(goc)
        _, csdl, _ = drive_he_thong(dr)
        ban_cu(dr, csdl)
        dr.them('banin-2026-10-06_0205.dump', csdl, b'x', thuoc_tinh={'loai': 'csdl'})
    py, rs = hai_ban(nhi_phan, tmp_path, dung, args, {'psql': PSQL_KHOI_PHUC, 'pg_restore': [{'doc_vao': True}]})
    assert py['ma'] == 1 and py['loi'].startswith('Bản CSDL mới nhất banin-2026-10-06_0205.dump (0.0 MB) chưa bằng một nửa'), py['stderr']
    assert not any('createdb' in x for x in py['goi'])
    so(py, rs)
    (tmp_path / 'ro').mkdir()
    py, rs = hai_ban(nhi_phan, tmp_path / 'ro', dung, [*args[:3], '--ban', 'banin-2026-10-06_0205.dump'],
                     {'psql': PSQL_KHOI_PHUC, 'pg_restore': [{'doc_vao': True}]})
    assert py['ma'] == 0 and 'Đã khôi phục banin-2026-10-06_0205.dump' in py['ra'][-1], py['stderr']
    so(py, rs)


BAN_RO = b'PGDMP ban moi ' * 9000                  # > 1 khúc 64 KiB


@pytest.mark.parametrize('kieu', ['dung', 'thu', 'sai_khoa', 'thu_sai_khoa', 'thu_thieu_khoa', 'thieu_khoa', 'tep_sua',
                                  'duoi_enc_ban_tho'])
def test_khoi_phuc_ban_ma_hoa(nhi_phan, tmp_path, kieu):
    """PC-2: bản mới nhất trên Drive là bản mã hóa (.dump.enc) → hai bản giải mã bằng khóa của máy rồi mới pg_restore (stdin = đúng
    bản rõ); sai khóa / thiếu khóa / tệp bị sửa / tên .enc mà không phải bản mã hóa → dừng cùng câu, không pg_restore. Lượt thử khôi
    phục hằng tuần (--thu) hỏng vì khóa: ghi thu_khoi_phuc.json "hỏng" + báo ntfy (kiểm chéo #904 — trước đó hỏng âm thầm)."""
    ma = ma_hoa_thu(BAN_RO)
    if kieu == 'tep_sua':
        ma = ma[:-1] + bytes([ma[-1] ^ 1])
    if kieu == 'duoi_enc_ban_tho':
        ma = BAN_RO

    def dung(goc, dr, port):
        env_vh(goc, port, khoa=None if kieu.endswith('thieu_khoa') else bytes(32) if kieu.endswith('sai_khoa') else KHOA_THU)
        ghi(goc / 'var' / 'lib' / 'banin-van-hanh' / 'thu_khoi_phuc.json', json.dumps({'luc': '2026-11-22T20:30:00+00:00', 'dat': True}))
        token(goc)
        _, csdl, _ = drive_he_thong(dr)
        ban_cu(dr, csdl)
        dr.them('banin-2026-10-06_0205.dump.enc', csdl, ma, thuoc_tinh={'loai': 'csdl'})
    args = ['khoi-phuc', '--thu', '--mau', '0'] if kieu.startswith('thu') else ['khoi-phuc', '--csdl', 'moi']
    py, rs = hai_ban(nhi_phan, tmp_path, dung, args, {'psql': PSQL_KHOI_PHUC, 'pg_restore': [{'doc_vao': True}]})
    so(py, rs)
    phuc = [x for x in py['goi'] if '--exit-on-error' in x and '"lenh": "pg_restore"' in x]
    mong = {'sai_khoa': 'banin-2026-10-06_0205.dump.enc: mã hóa bằng khóa dấu vân tay',
            'thieu_khoa': 'Chưa có khóa mã hóa bản sao lưu <GOC>/etc/banin/sao_luu_khoa',
            'thu_sai_khoa': 'banin-2026-10-06_0205.dump.enc: mã hóa bằng khóa dấu vân tay',
            'thu_thieu_khoa': 'Chưa có khóa mã hóa bản sao lưu <GOC>/etc/banin/sao_luu_khoa',
            'tep_sua': 'banin-2026-10-06_0205.dump.enc: bản mã hóa hỏng hoặc bị sửa (khúc 1)',
            'duoi_enc_ban_tho': 'banin-2026-10-06_0205.dump.enc: không phải bản mã hóa'}
    if kieu in ('dung', 'thu'):
        assert (kieu == 'thu' or py['ma'] == 0) and len(phuc) == 1, py['stderr']
        assert json.loads(phuc[0])['vao'] == hashlib.sha256(BAN_RO).hexdigest()
    else:
        assert py['ma'] == 1 and py['loi'].startswith(mong[kieu]) and not phuc, (py['loi'], py['goi'])
    tt = json.loads(py['cay']['var/lib/banin-van-hanh/thu_khoi_phuc.json'])
    if kieu.startswith('thu_'):
        # trong JSON đường dẫn Windows ghi "\\" — _chuan đổi thành "//"
        assert tt['dat'] is False and [x.replace('//', '/') for x in tt['loi']] == ['SystemExit: ' + py['loi']], tt
        assert any('thử khôi phục HỎNG' in x for x in py['http'])
    elif kieu != 'thu':
        assert tt == {'luc': '<LUC>', 'dat': True}          # khoi-phuc --csdl không đụng kết quả thử (_chuan: giờ → <LUC>)
    assert not any(k.endswith('.ro') for k in py['cay'])                      # bản giải mã nằm trong thư mục tạm, đã xóa


def test_sao_luu_thieu_khoa_dung_truoc_khi_dump_va_goi_drive(nhi_phan, tmp_path):
    """PC-2: chưa có tệp khóa → hai bản dừng trước pg_dump / Drive (không bao giờ tải bản thô lên), ghi loi_cuoi, báo ntfy."""
    def dung(goc, dr, port):
        env_vh(goc, port, khoa=None)
        token(goc)
    py, rs = hai_ban(nhi_phan, tmp_path, dung, ['sao-luu'], {'pg_dump': [{'ra_byte': 2000}]})
    assert py['ma'] == 1 and py['loi'].startswith('Chưa có khóa mã hóa bản sao lưu'), py['stderr']
    assert not py['goi'] and all('/ntfy' in x for x in py['http']) and py['http'], (py['goi'], py['http'])
    so(py, rs)


def test_thu_khoi_phuc_dat_va_khong_dat(nhi_phan, tmp_path):
    def dung(goc, dr, port):
        env_vh(goc, port)
        token(goc)
        _, csdl, kho = drive_he_thong(dr)
        ban_cu(dr, csdl)
        for i in range(4):
            dr.them(SHA[i], kho, f'tep {i}'.encode(), thuoc_tinh={'loai': 'kho_tep'})
    py, rs = hai_ban(nhi_phan, tmp_path, dung, ['khoi-phuc', '--thu', '--mau', '50'], {'psql': PSQL_KHOI_PHUC, 'pg_restore': [{'doc_vao': True}]})
    assert py['ma'] == 0 and '"lech": {' in '\n'.join(py['ra']), py['stderr']
    so(py, rs)
    shutil.rmtree(tmp_path / 'py')
    shutil.rmtree(tmp_path / 'rs')
    psql = [{'khop': 'datname', 'ra': ''}, {'khop': '-d banin_khoi_phuc_thu', 'ra': ''}, {'khop': 'from pg_tables', 'ra': 'ho_so\n'},
            {'khop': "select 'ho_so'", 'ra': 'ho_so|3\n'}, {'khop': '_sqlx_migrations', 'ra': 'sqlx-0007\n'}]
    py, rs = hai_ban(nhi_phan, tmp_path, dung, ['khoi-phuc', '--thu', '--mau', '0'], {'psql': psql, 'pg_restore': [{'doc_vao': True}]})
    assert py['ma'] == 1 and any('KHÔNG đạt' in x for x in py['http'])
    so(py, rs)



@pytest.mark.parametrize('ten', [r"a\'b", 'x"y|z', 'có dấu'])
def test_thu_khoi_phuc_tu_choi_ten_bang_la(nhi_phan, tmp_path, ten):
    r"""Rà soát bảo mật 28/11/2026: tên bảng lạ (\', ", |, chữ có dấu) không ghép vào câu SQL — hai bản cùng dừng (SystemExit, cùng câu),
    không gửi câu đếm nào."""
    def dung(goc, dr, port):
        env_vh(goc, port)
        token(goc)
        _, csdl, _ = drive_he_thong(dr)
        ban_cu(dr, csdl)
    psql = [{'khop': 'datname', 'ra': ''}, {'khop': 'from pg_tables', 'ra': f'ho_so\n{ten}\n'}, {'khop': 'count(*)', 'ra': 'ho_so|3\n'},
            {'khop': '_sqlx_migrations', 'ra': 'sqlx-0007\n'}]
    py, rs = hai_ban(nhi_phan, tmp_path, dung, ['khoi-phuc', '--thu', '--mau', '0'], {'psql': psql, 'pg_restore': [{'doc_vao': True}]})
    assert py['ma'] == 1 and 'Bảng tên lạ' in py['loi'], (py['loi'], py['goi'])
    assert not any('count(*)' in g for g in py['goi'])
    so(py, rs)


@pytest.mark.parametrize('ma', [0xa0, 0x200b, 0x3000, 0xe000, 0x7f, 0x09, 0x01, 0xff41, 0xff11, 0x1f600, 0x301, 0xfeff, 0x27])
def test_thu_khoi_phuc_ten_bang_la_cau_bao_trung_tung_ky_tu(nhi_phan, tmp_path, ma):
    """Kiểm chéo #777: tên lạ in trong câu báo bằng ascii() (mọi ký tự ngoài ASCII thành dãy thoát) — repr() của Python tùy bảng
    Unicode (str.isprintable: dấu cách không ngắt U+00A0, ký tự không bề rộng U+200B, vùng dùng riêng…) mà bản Rust chỉ làm gần đúng,
    nên câu hai bản lệch đúng ở những tên khó thấy nhất. So cả câu, mã thoát, dãy lệnh (không câu đếm nào)."""
    ten = f'a{chr(ma)}b'

    def dung(goc, dr, port):
        env_vh(goc, port)
        token(goc)
        _, csdl, _ = drive_he_thong(dr)
        ban_cu(dr, csdl)
    psql = [{'khop': 'datname', 'ra': ''}, {'khop': 'from pg_tables', 'ra': f'{ten}\nho_so\n'}, {'khop': '_sqlx_migrations', 'ra': 'sqlx-0007\n'}]
    py, rs = hai_ban(nhi_phan, tmp_path, dung, ['khoi-phuc', '--thu', '--mau', '0'], {'psql': psql, 'pg_restore': [{'doc_vao': True}]})
    so(py, rs)
    cau = f'Bảng tên lạ {ascii(ten)} — không ghép vào câu SQL (chỉ nhận chữ ASCII, số, _)'
    for ban in (py, rs):                    # `loi` đã qua _chuan (\ → /): so thẳng dòng cuối stderr
        assert ban['ma'] == 1 and ban['stderr'].splitlines()[-1] == cau, ban['stderr']
    assert not any('count(*)' in g for g in py['goi'])


@pytest.mark.parametrize('ten', ['banin-moi', "x' or '1'='1", 'moi; drop database banin', '-h', 'bản_mới', '2026', 'a\xa0b', 'a' + chr(39) + chr(34)])
def test_khoi_phuc_ten_csdl_la_dung_truoc_khi_tao(nhi_phan, tmp_path, ten):
    """Kiểm chéo #777: `khoi-phuc --csdl <tên lạ>` dừng ngay — chưa gọi Drive (không tải bản sao lưu về rồi mới từ chối), không psql,
    createdb, pg_restore nào chạy; hai bản cùng câu (tên in bằng ascii()), cùng mã thoát."""
    def dung(goc, dr, port):
        env_vh(goc, port)
        token(goc)
        _, csdl, _ = drive_he_thong(dr)
        ban_cu(dr, csdl)
    py, rs = hai_ban(nhi_phan, tmp_path, dung, ['khoi-phuc', f'--csdl={ten}'], {'psql': PSQL_KHOI_PHUC, 'pg_restore': [{'doc_vao': True}]})
    so(py, rs)
    cau = f'CSDL tên lạ {ascii(ten)} — không ghép vào câu SQL (chỉ nhận chữ ASCII, số, _)'
    for ban in (py, rs):
        assert ban['ma'] == 1 and ban['stderr'].splitlines()[-1] == cau, ban['stderr']
        assert ban['goi'] == [] and ban['http'] == [], (ban['goi'], ban['http'])


def _the_gioi_kiem(goc, port, *, tuoi_sao_luu=1, tuoi_token=1, canh_bao=None, kho_drive=False, caddy=CADDY, **env):
    env_vh(goc, port, **env)
    token(goc, tuoi_token)
    luc = time.strftime('%Y-%m-%dT%H:%M:%S+00:00', time.gmtime(time.time() - tuoi_sao_luu * 3600))
    ghi(goc / 'var' / 'lib' / 'banin-van-hanh' / 'sao_luu.json', json.dumps({'luc': luc, 'xong': True}, indent=1))
    if canh_bao:
        ghi(goc / 'var' / 'lib' / 'banin-van-hanh' / 'canh_bao.json', json.dumps(canh_bao, ensure_ascii=False, indent=1))
    ghi(goc / 'etc' / 'caddy' / 'Caddyfile', caddy)
    if kho_drive:
        ghi(goc / 'etc' / 'banin' / 'trung_tam.env', 'TRUNG_TAM_KHO_DRIVE_TOKEN=/etc/banin/kho.json\n')
        tep_kho(goc, 0, cu_gio=3)
        tep_kho(goc, 1, cu_gio=3)
        tep_kho(goc, 2)
        ghi(goc / 'var' / 'lib' / 'banin' / 'kho_tep' / '.drive' / SHA[1][:2] / SHA[1][2:4] / SHA[1], b'')


def test_kiem_tra_on_va_bao_da_on(nhi_phan, tmp_path):
    t = time.time() - 600
    cb = {'dia': {'tu': t, 'gui': t, 'cau': 'đĩa đã dùng 90.0%'}}
    py, rs = hai_ban(nhi_phan, tmp_path, lambda goc, dr, port: _the_gioi_kiem(goc, port, canh_bao=cb), ['kiem-tra'],
                     {'stat': [{'ra': '1000 600 4096\n'}]})
    assert py['ma'] == 0 and py['ra'][-1] == 'ổn', py['stderr']
    assert any('đã ổn lại' in x for x in py['http']) and any('"/hc"' in x for x in py['http'])
    so(py, rs)


@pytest.mark.parametrize('ra, mong', [
    ('3|0|1|\n', ('3 việc chờ quá 60 phút chưa máy nào nhận, không máy nào đang làm việc', '1 việc đang làm đã hết hạn thuê')),
    ('0|0|2|\n', ('2 việc đang làm',)),
    ('0|2|0|Máy thợ Đông, thợ của người dùng id 7\n',
     ('2 việc chờ quá 60 phút nhắm máy Máy thợ Đông, thợ của người dùng id 7 — chỉ máy đó nhận được',)),
    ('1|1|0|Máy X\n', ('1 việc chờ quá 60 phút chưa máy nào nhận', '1 việc chờ quá 60 phút nhắm máy Máy X')),
    ('x|1|0|\n', ()), ('3|1\n', ()), ('1|2|0|\n3|4|0|\n', ()), ('', ())])
def test_kiem_tra_bao_viec_ton(nhi_phan, tmp_path, ra, mong):
    """PC-1: việc chờ quá 60 phút (không máy nhận được nào đang làm — việc thường / việc nhắm máy, câu báo riêng) / việc đang làm hết hạn
    thuê → kiem-tra báo (ntfy); psql trả lạ thì không báo, hai bản như nhau (cả câu SQL)."""
    py, rs = hai_ban(nhi_phan, tmp_path, lambda goc, dr, port: _the_gioi_kiem(goc, port), ['kiem-tra'],
                     {'stat': [{'ra': '1000 600 4096\n'}], 'psql': [{'khop': 'from viec', 'ra': ra}]})
    assert py['ma'] == 0, py['stderr']
    assert all(m in py['ra'][-1] for m in mong) and (mong or py['ra'][-1] == 'ổn'), py['ra']
    assert any('from viec' in g for g in py['goi'])
    so(py, rs)


@pytest.mark.parametrize('ra, mong', [('2|anh\n', '2 việc ảnh / OCR chờ máy thợ quá 4 giờ'), ('0|anh\n', ''), ('2|x\n', ''), ('2\n', '')])
def test_kiem_tra_bao_viec_anh_cho(nhi_phan, tmp_path, ra, mong):
    """GĐ A đẩy ảnh sang máy thợ: việc ảnh / OCR (viec.LOAI_ANH) chờ quá 4 giờ → kiem-tra báo; psql trả lạ thì không báo, hai bản như nhau."""
    py, rs = hai_ban(nhi_phan, tmp_path, lambda goc, dr, port: _the_gioi_kiem(goc, port), ['kiem-tra'],
                     {'stat': [{'ra': '1000 600 4096\n'}], 'psql': [{'khop': "'anh' from viec", 'ra': ra}, {'khop': 'from viec', 'ra': '0|0|0|\n'}]})
    assert py['ma'] == 0, py['stderr']
    assert (mong in py['ra'][-1]) if mong else py['ra'][-1] == 'ổn', py['ra']
    assert any("'anh' from viec" in g and "interval '4 hours'" in g for g in py['goi'])
    so(py, rs)


def test_kiem_tra_co_chuyen_nhac_lai_va_token_bi_tu_choi(nhi_phan, tmp_path):
    t = time.time() - 7 * 3600
    cb = {'dia': {'tu': t, 'gui': t, 'cau': 'đĩa cũ'}, 'cu': {'tu': t, 'gui': t, 'cau': 'vấn đề đã hết'}}
    lenh = {'systemctl': [{'khop': 'is-active --quiet banin-tho', 'ma': 3}, {'khop': 'is-active --quiet banin-cua', 'ma': 3},
                          {'khop': '--failed', 'ra': 'banin-sao-luu.service loaded failed failed Ba Nin\nx.mount loaded failed failed X\n'}],
            'pg_isready': [{'ma': 2}], 'stat': [{'ra': '1000 40 4096\n'}]}
    py, rs = hai_ban(nhi_phan, tmp_path,
                     lambda goc, dr, port: _the_gioi_kiem(goc, port, tuoi_sao_luu=5, tuoi_token=6, canh_bao=cb, kho_drive=True,
                                                          caddy=CADDY_CUA, TEN_MIEN='khong-co.invalid'),
                     ['kiem-tra'], lenh, may=lambda dr: (setattr(dr, 'token', 'invalid_grant'), setattr(dr, 'api', {'ok': False})))
    assert py['ma'] == 0 and 'invalid_grant' in py['ra'][-1] and 'SẮP ĐẦY' in py['ra'][-1], py['stderr']
    assert any('(vẫn còn)' in x for x in py['http']) and not any('sắp hết hạn' in x for x in py['http'])
    so(py, rs)


@pytest.mark.parametrize('kieu', ['nhac', 'tam', 'api_hong', 'api_tat'])
def test_kiem_tra_nhac_token_loi_tam_api(nhi_phan, tmp_path, kieu):
    def may(dr):
        if kieu == 'tam':
            dr.about = 503
        if kieu == 'api_hong':
            dr.api = 'hong'
    tt = {'moc': 0, 'luc': 0, 'tam': 1, 'cau': None} if kieu == 'tam' else None

    def dung(goc, dr, port):
        _the_gioi_kiem(goc, port, tuoi_token=6)
        if tt:
            ghi(goc / 'var' / 'lib' / 'banin-van-hanh' / 'token_drive.json', '')
            m = os.stat(goc / 'etc' / 'banin' / 'sao_luu_drive.json').st_mtime
            ghi(goc / 'var' / 'lib' / 'banin-van-hanh' / 'token_drive.json', json.dumps({**tt, 'moc': m}, indent=1))
    cfg = {'cong_api': _cong_trong} if kieu == 'api_tat' else None
    py, rs = hai_ban(nhi_phan, tmp_path, dung, ['kiem-tra'], {'stat': [{'ra': '1000 600 4096\n'}]}, cfg=cfg, may=may)
    assert py['ma'] == 0, py['stderr']
    if kieu == 'nhac':
        assert any('sắp hết hạn' in x for x in py['http'])
    if kieu == 'tam':
        assert 'hỏng 2 lượt liền (HTTP 503)' in py['ra'][-1]
    so(py, rs)


@pytest.mark.parametrize('kieu', ['cu', 'moi', 'chi_thu_muc_cu', 'khong_co'])
def test_kiem_tra_bao_ban_sao_may_quan_tri(nhi_phan, tmp_path, kieu):
    """Kiểm chéo #843: có .ban_sao/ mà máy quản trị quá 3 ngày chưa kéo xong (.ban_sao/lan_nhan; chưa có thì giờ sửa .ban_sao/) →
    kiem-tra báo; hai bản cùng câu, cùng chỗ trong dãy vấn đề."""
    def dung(goc, dr, port):
        _the_gioi_kiem(goc, port)
        if kieu == 'khong_co':
            return
        d = goc / 'var' / 'lib' / 'banin' / 'kho_tep' / '.ban_sao'
        cu = time.time() - 4.5 * 86400
        if kieu == 'chi_thu_muc_cu':
            d.mkdir(parents=True)
            os.utime(d, (cu, cu))
        else:
            ghi(d / 'lan_nhan', b'', mtime=cu if kieu == 'cu' else None)
    py, rs = hai_ban(nhi_phan, tmp_path, dung, ['kiem-tra'], {'stat': [{'ra': '1000 600 4096\n'}]})
    assert py['ma'] == 0, py['stderr']
    if kieu in ('moi', 'khong_co'):
        assert py['ra'][-1] == 'ổn', py['ra']
    else:
        assert py['ra'][-1].startswith('máy quản trị chưa kéo bản sao 4 ngày — '), py['ra']
    so(py, rs)


@pytest.mark.parametrize('kieu', ['khop', 'doi', 'chua_ghi', 'thieu', 'dang_la'])
def test_kiem_tra_bao_khoa_ma_hoa(nhi_phan, tmp_path, kieu):
    """PC-2 (kiểm chéo #904): khóa mã hóa bản sao lưu mất / bị thay (dấu vân tay khác SAO_LUU_VAN_TAY) / chưa ghi SAO_LUU_VAN_TAY /
    dạng lạ → kiem-tra báo (ntfy); hai bản cùng câu, cùng chỗ trong dãy vấn đề."""
    def dung(goc, dr, port):
        _the_gioi_kiem(goc, port)
        p = goc / 'etc' / 'banin' / 'sao_luu_khoa'
        if kieu == 'doi':                       # cài lại sinh khóa mới, van_hanh.env còn vân tay khóa cũ
            ghi(p, f'banin-sao-luu-1:{bytes(32).hex()}\n')
        elif kieu == 'thieu':
            p.unlink()
        elif kieu == 'dang_la':
            ghi(p, 'khoa-la\n')
        elif kieu == 'chua_ghi':
            ghi(goc / 'etc' / 'banin' / 'van_hanh.env',
                (goc / 'etc' / 'banin' / 'van_hanh.env').read_text(encoding='utf-8').replace('SAO_LUU_VAN_TAY=', 'X='))
    py, rs = hai_ban(nhi_phan, tmp_path, dung, ['kiem-tra'], {'stat': [{'ra': '1000 600 4096\n'}]})
    assert py['ma'] == 0, py['stderr']
    mong = {'khop': 'ổn', 'doi': 'khóa mã hóa bản sao lưu đã đổi: dấu vân tay ' + hien_van_tay(bytes(32)),
            'chua_ghi': f'chưa ghi SAO_LUU_VAN_TAY={hien_van_tay(KHOA_THU)} vào /etc/banin/van_hanh.env',
            'thieu': 'Chưa có khóa mã hóa bản sao lưu', 'dang_la': 'Tệp khóa <GOC>/etc/banin/sao_luu_khoa dạng lạ'}[kieu]
    assert py['ra'][-1].startswith(mong), py['ra']
    assert kieu == 'khop' or any('máy chủ có chuyện' in x for x in py['http'])
    so(py, rs)


@pytest.mark.parametrize('kieu', ['dat', 'khong_dat', 'hong', 'cu', 'chua_thu'])
def test_kiem_tra_bao_thu_khoi_phuc(nhi_phan, tmp_path, kieu):
    """PC-2 (kiểm chéo #904): lần thử khôi phục hằng tuần gần nhất không đạt / hỏng (thu_khoi_phuc.json `dat: false`), hay quá 8 ngày
    chưa thử lại → kiem-tra báo; chưa thử lần nào (máy mới) thì im."""
    luc = {'cu': 9.5, 'dat': 2, 'khong_dat': 2, 'hong': 0.1}.get(kieu)

    def dung(goc, dr, port):
        _the_gioi_kiem(goc, port)
        if luc is None:
            return
        moc = time.strftime('%Y-%m-%dT%H:%M:%S+00:00', time.gmtime(time.time() - luc * 86400))
        tt = {'luc': moc, 'dat': kieu in ('dat', 'cu'), 'loi': {'khong_dat': ['thiếu bảng: [\'ho_so\']'],
                                                                 'hong': ['SystemExit: Chưa có khóa mã hóa bản sao lưu']}.get(kieu, [])}
        ghi(goc / 'var' / 'lib' / 'banin-van-hanh' / 'thu_khoi_phuc.json', json.dumps(tt, ensure_ascii=False, indent=1))
    py, rs = hai_ban(nhi_phan, tmp_path, dung, ['kiem-tra'], {'stat': [{'ra': '1000 600 4096\n'}]})
    assert py['ma'] == 0, py['stderr']
    mong = {'dat': 'ổn', 'chua_thu': 'ổn', 'cu': 'lần thử khôi phục gần nhất đã 9 ngày',
            'khong_dat': "lần thử khôi phục gần nhất KHÔNG đạt: thiếu bảng: ['ho_so']",
            'hong': 'lần thử khôi phục gần nhất KHÔNG đạt: SystemExit: Chưa có khóa'}[kieu]
    assert py['ra'][-1].startswith(mong), py['ra']
    so(py, rs)


@pytest.mark.parametrize('ra, ma', [('7|ocr|40|đang đọc|2026-11-24 10:00\n8|ban_do|5||2026-11-24 10:05\n', 2), ('', 0)])
def test_dang_chay(nhi_phan, tmp_path, ra, ma):
    lenh = {'psql': [{'ra': ra}], 'ss': [{'ra': 'ESTAB 0 0 127.0.0.1:8600 127.0.0.1:5\nESTAB 0 0 127.0.0.1:8600 127.0.0.1:6\n'}]}
    py, rs = hai_ban(nhi_phan, tmp_path, lambda goc, dr, port: env_vh(goc, port), ['dang-chay'], lenh)
    assert py['ma'] == ma
    so(py, rs)


@pytest.mark.parametrize('co_ntfy', [True, False])
def test_bao_thu(nhi_phan, tmp_path, co_ntfy):
    def dung(goc, dr, port):
        env_vh(goc, port, TEN_MIEN='app.banin.thu', **({} if co_ntfy else {'NTFY_URL': ''}))
    py, rs = hai_ban(nhi_phan, tmp_path, dung, ['bao-thu'])
    assert py['ma'] == (0 if co_ntfy else 1), py['stderr']
    so(py, rs)


# ---------------------------------------------------------------------------------------------------------------- phần Rust
def test_rust_chuan_bi_chuyen_bo_cuc_cu_va_trang_thai(nhi_phan, tmp_path):
    def dung(goc, dr, port):
        env_vh(goc, port)
        ghi(goc / 'opt' / 'banin' / 'rust' / 'banin-phu-phan-loai', b'phu moi')
        ghi(goc / 'opt' / 'banin' / 'rust' / 'banin-phu-phan-loai.cu', b'phu cu')
        ghi(goc / 'etc' / 'banin' / 'trung_tam.env', 'TRUNG_TAM_DB_URL=x\nTRUNG_TAM_PHU_RUST=0\nBANIN_LOI_RUST=so\n')
    py, rs = hai_ban(nhi_phan, tmp_path, dung, ['rust', 'chuan-bi'])
    assert py['ma'] == 0 and 'opt/banin/rust/hien_tai' not in py['cay'], py['stderr']
    so(py, rs)
    for ban in ('py', 'rs'):
        shutil.rmtree(tmp_path / ban)

    def dung2(goc, dr, port):
        env_vh(goc, port)
        ban_rust(goc, nhi_phan[1], 'a' * 12)
        ban_rust(goc, nhi_phan[1], 'b' * 12, tep=('banin-phu-phan-loai',))
        lien_ket(goc, hien_tai='a' * 12, truoc='b' * 12)
        ghi(goc / 'etc' / 'banin' / 'rust.env', 'BANIN_LENH_RUST=buoc-0\nTRUNG_TAM_PHU_RUST=0\nRUST_BACKTRACE=1\n')
        ghi(goc / 'etc' / 'caddy' / 'Caddyfile', CADDY_CUA)
    py, rs = hai_ban(nhi_phan, tmp_path, dung2, ['rust', 'trang-thai'], {'systemctl': [{'khop': 'banin-cua', 'ma': 3}]})
    assert py['ma'] == 0 and any('BẬT' in x for x in py['ra']), py['stderr']
    so(py, rs)


@pytest.mark.parametrize('kieu', ['ca_bo', 'mot_nhi_phan', 'sai_sha', 'thieu', 'chay_thu_hong', 'dang_dung', 'xoa_ban_khac'])
def test_rust_cai(nhi_phan, tmp_path, kieu):
    def dung(goc, dr, port):
        env_vh(goc, port)
        may_python(goc, nhi_phan[1])
        ban_rust(goc, nhi_phan[1], 'a' * 12)
        lien_ket(goc, hien_tai='a' * 12)
        if kieu == 'xoa_ban_khac':
            # doi_ban xóa mọi bản khác current mới / truoc mới: bản trước cũ (b), bản lạ (d); thư mục ẩn (.giu) giữ
            ban_rust(goc, nhi_phan[1], 'b' * 12, tep=('banin-phu-phan-loai',))
            ban_rust(goc, nhi_phan[1], 'd' * 12, tep=('banin-phu-phan-loai',))
            ghi(goc / 'opt' / 'banin' / 'rust' / '.giu' / 'x', 'giu\n')
            lien_ket(goc, hien_tai='a' * 12, truoc='b' * 12)
        gui = goc / 'gui'
        if kieu == 'mot_nhi_phan':
            gui.mkdir()
            shutil.copyfile(nhi_phan[1], gui / 'banin-phu-phan-loai')
        else:
            ban_rust(goc, nhi_phan[1], 'a' * 12 if kieu == 'dang_dung' else 'c' * 12, d=gui,
                     tep=('banin', 'banin-may-chu', 'banin-phu-phan-loai') if kieu == 'thieu' else
                     ('banin', 'banin-may-chu', 'banin-phu-phan-loai', 'libbanin_loi.so'))
            if kieu == 'sai_sha':
                (gui / 'banin-may-chu').write_bytes(b'hong')
    args = ['rust', 'cai', 'GUI', '--ma', 'APP']
    sha = hashlib.sha256(nhi_phan[1].read_bytes()).hexdigest()
    if kieu == 'mot_nhi_phan':
        args += ['--sha256', sha]
    lenh = {'banin': [{'khop': 'buoc-0', 'ma': 1, 'loi': 'lỗi giả buoc-0\n'}]} if kieu == 'chay_thu_hong' else {
        'python': [{'ra': 'Python 3.12.3 120 hàm\n'}], 'banin': [{'ra': 'cách dùng: banin …\n'}]}
    py, rs = hai_ban(nhi_phan, tmp_path, dung, args, lenh, cfg={'cong_api': _cong_trong})
    so(py, rs)
    if kieu == 'xoa_ban_khac':
        assert py['ma'] == 0, py['stderr']
        con = {k.split('/')[3] for k in py['cay'] if k.startswith('opt/banin/rust/')}
        assert con == {'a' * 12, 'c' * 12, '.giu'}, con
    if kieu in ('ca_bo', 'mot_nhi_phan'):
        assert py['ma'] == 0 and py['lien_ket'], py['stderr']
    elif kieu not in ('dang_dung', 'xoa_ban_khac'):
        assert py['ma'] == 1


@pytest.mark.parametrize('args', [['rust', 'kiem'], ['rust', 'kiem', '--thu-muc', 'BAN', '--ma', 'APP'], ['rust', 'bat', 'lenh'],
                                  ['rust', 'bat', 'lenh', 'buoc-0, tinh-trang'], ['rust', 'bat', 'loi', '1'], ['rust', 'bat', 'don'],
                                  ['rust', 'bat', 'phu'], ['rust', 'bat', 'phu', 'x'], ['rust', 'bat', 'lenh', 'buoc-0;ls'],
                                  ['rust', 'tat', 'phu'], ['rust', 'tat', 'lenh'], ['rust', 'tat', 'lenh', '--bat-chap-viec'],
                                  ['rust', 'bat', 'loi', 'co'], ['rust', 'lui'], ['rust', 'lui', '--bat-chap-viec'],
                                  ['rust', 'bat', 'cua'], ['rust', 'tat', 'cua'], ['rust', 'bat', 'cua', 'x'],
                                  ['rust', 'bat', 'quan-tri'], ['rust', 'bat', 'quan-tri', 'so'], ['rust', 'tat', 'quan-tri'],
                                  ['rust', 'bat', 'viec'], ['rust', 'bat', 'viec', 'x'], ['rust', 'tat', 'viec', '--bat-chap-viec']])
def test_rust_bat_tat_kiem_lui(nhi_phan, tmp_path, args):
    def dung(goc, dr, port):
        env_vh(goc, port)
        may_python(goc, nhi_phan[1])
        ban_rust(goc, nhi_phan[1], 'a' * 12)
        ban_rust(goc, nhi_phan[1], 'b' * 12, tep=('banin-phu-phan-loai',))
        lien_ket(goc, hien_tai='a' * 12, truoc='b' * 12, **{'banin-phu-phan-loai': 'hien_tai/banin-phu-phan-loai'})
        ghi(goc / 'etc' / 'banin' / 'rust.env', 'BANIN_LOI_RUST=so\nRUST_BACKTRACE=1\n')
        ghi(goc / 'etc' / 'caddy' / 'Caddyfile', CADDY_CUA if args[1] == 'tat' else CADDY)
    lenh = {'python': [{'ra': 'Python 3.12.3 120 hàm\n'}], 'banin': [{'ra': 'cách dùng\n'}],
            'psql': [{'ra': '1\n' if args[-1] != '--bat-chap-viec' else ''}], 'systemctl': [{'khop': 'is-active', 'ma': 0}]}
    py, rs = hai_ban(nhi_phan, tmp_path, dung, args, lenh, cfg={'cong_api': _cong_trong})
    so(py, rs)


@pytest.mark.parametrize('args', [['rust', 'lui'], ['rust', 'lui', '--bat-chap-viec']])
def test_rust_lui_khi_bat_viec(nhi_phan, tmp_path, args):
    """Kiểm chéo #745: BANIN_VIEC_RUST=1 → rust lui khởi động lại banin-tho (còn việc thì dừng), hai bản như nhau."""
    def dung(goc, dr, port):
        env_vh(goc, port)
        ban_rust(goc, nhi_phan[1], 'a' * 12)
        ban_rust(goc, nhi_phan[1], 'b' * 12)
        lien_ket(goc, hien_tai='a' * 12, truoc='b' * 12)
        ghi(goc / 'etc' / 'banin' / 'rust.env', 'BANIN_VIEC_RUST=1\n')
    lenh = {'psql': [{'ra': '1\n' if args[-1] != '--bat-chap-viec' else ''}], 'systemctl': [{'khop': 'is-active', 'ma': 3}]}
    py, rs = hai_ban(nhi_phan, tmp_path, dung, args, lenh)
    if args[-1] == '--bat-chap-viec':
        assert py['ma'] == 0 and 'restart banin-tho' in _goi_lenh(py, 'systemctl'), py['stderr']
    else:
        assert py['ma'] == 1 and 'restart banin-tho' not in _goi_lenh(py, 'systemctl'), py['stderr']
    so(py, rs)


@pytest.mark.parametrize('hong', [False, True])
def test_rust_kiem_bang_root_qua_runuser_env(nhi_phan, tmp_path, hong):
    """Là root: chạy thử bằng người dùng banin — `runuser -u banin -- env BANIN_GOC=… <lệnh>` (runuser không giữ hết biến)."""
    def dung(goc, dr, port):
        env_vh(goc, port)
        may_python(goc, nhi_phan[1])
        ban_rust(goc, nhi_phan[1], 'a' * 12, tep=('banin', 'banin-phu-phan-loai', 'libbanin_loi.so'))
        lien_ket(goc, hien_tai='a' * 12)
    lenh = {'banin': [{'khop': 'buoc-0', 'ma': 3 if hong else 0, 'ra': 'dòng 1\ndòng cuối\n', 'loi': 'lỗi giả\n' if hong else ''}],
            'python': [{'ra': 'Python 3.12.3 120 hàm\n'}]}
    py, rs = hai_ban(nhi_phan, tmp_path, dung, ['rust', 'kiem', '--ma', 'APP'], lenh, cfg={'root': True, 'cong_api': _cong_trong})
    assert py['ma'] == int(hong) and any('"env", "BANIN_GOC=' in x for x in py['goi']), py['stderr']
    so(py, rs)


def _goi_lenh(kq, *ten):
    """Các dòng lệnh (nối bằng dấu cách) đã gọi tới lệnh giả có tên trong `ten`, theo thứ tự."""
    ra = []
    for g in kq['goi']:
        try:
            x = json.loads(g)
        except ValueError:          # _chuan đổi \ thành / có thể làm hỏng dòng JSON có nháy kép thoát — không phải lệnh cần xem
            continue
        if x['lenh'] in ten:
            ra.append(' '.join(x['doi']))
    return ra


@pytest.mark.parametrize('kieu', ['cua_chet', 'caddy_hong', 'caddy_sua_tay', 'reload_hong'])
def test_rust_bat_cua_hong_tat_lai(nhi_phan, tmp_path, kieu):
    def dung(goc, dr, port):
        env_vh(goc, port)
        ban_rust(goc, nhi_phan[1], 'a' * 12)
        lien_ket(goc, hien_tai='a' * 12)
        ghi(goc / 'etc' / 'caddy' / 'Caddyfile', CADDY + ('b {\n\treverse_proxy 127.0.0.1:8600\n}\n' if kieu == 'caddy_sua_tay' else ''))
    lenh = ({'caddy': [{'ma': 1, 'loi': 'Error: adapting config\n'}]} if kieu == 'caddy_hong' else
            {'systemctl': [{'khop': 'reload caddy', 'ma': 1}]} if kieu == 'reload_hong' else {})
    cfg = {'cong_cua': _cong_trong()} if kieu == 'cua_chet' else None
    py, rs = hai_ban(nhi_phan, tmp_path, dung, ['rust', 'bat', 'cua'], lenh, cfg=cfg)
    assert py['ma'] == 1
    if kieu == 'reload_hong':
        # nạp lại hỏng: Caddyfile trả bản cũ (nạp lại lần nữa), rồi banin-cua tắt lại
        assert py['cay']['etc/caddy/Caddyfile'] == CADDY, py['stderr']
        goi = _goi_lenh(py, 'systemctl')
        assert goi[-3:] == ['reload caddy', 'reload caddy', 'disable -q --now banin-cua'], goi
    so(py, rs)


@pytest.mark.parametrize('kieu', ['on', 'reload_hong', 'khong_co_caddyfile', 'khong_utf8'])
def test_rust_tat_cua_tra_caddy_truoc_roi_moi_dung(nhi_phan, tmp_path, kieu):
    """tat cua: Caddy về Python TRƯỚC rồi mới dừng banin-cua; nạp lại Caddy hỏng → trả Caddyfile cũ, banin-cua KHÔNG dừng (Caddy còn
    trỏ cửa); không có Caddyfile → chỉ dừng banin-cua; Caddyfile không đọc được bằng UTF-8 → dừng, không đụng gì (Python:
    UnicodeDecodeError — bản Rust trước kiểm chéo 24/11/2026 coi như trống rồi dừng banin-cua)."""
    def dung(goc, dr, port):
        env_vh(goc, port)
        if kieu == 'khong_utf8':
            ghi(goc / 'etc' / 'caddy' / 'Caddyfile', CADDY_CUA.encode('utf-8') + b'\t# \xff\n')
        elif kieu != 'khong_co_caddyfile':
            ghi(goc / 'etc' / 'caddy' / 'Caddyfile', CADDY_CUA)
    lenh = {'systemctl': [{'khop': 'reload caddy', 'ma': 1}]} if kieu == 'reload_hong' else {}
    py, rs = hai_ban(nhi_phan, tmp_path, dung, ['rust', 'tat', 'cua'], lenh)
    goi = _goi_lenh(py, 'systemctl', 'caddy')
    if kieu == 'reload_hong':
        assert py['ma'] == 1 and py['cay']['etc/caddy/Caddyfile'] == CADDY_CUA and not any('disable' in x for x in goi), goi
    elif kieu == 'khong_utf8':
        assert py['ma'] == 1 and not goi and 'UnicodeDecodeError' in py['loi'], (goi, py['stderr'])
        assert rs['loi'].startswith('UnicodeDecodeError'), rs['stderr']
    else:
        assert py['ma'] == 0 and goi[-1] == 'disable -q --now banin-cua', goi
    so(py, rs, bo=('loi',) if kieu == 'khong_utf8' else ())


def test_thu_khoi_phuc_csdl_tam_con_sot_va_khoi_phuc_hong(nhi_phan, tmp_path):
    """CSDL tạm còn sót từ lần trước: xóa trước; khôi phục hỏng giữa chừng (ở đây: CSDL tạm vẫn báo đã có) → khối finally vẫn xóa CSDL
    tạm rồi mới báo lỗi; không ghi thu_khoi_phuc.json."""
    def dung(goc, dr, port):
        env_vh(goc, port)
        token(goc)
        _, csdl, kho = drive_he_thong(dr)
        ban_cu(dr, csdl)
    py, rs = hai_ban(nhi_phan, tmp_path, dung, ['khoi-phuc', '--thu'], {'psql': [{'khop': 'datname', 'ra': '1\n'}]})
    goi = _goi_lenh(py, 'runuser')
    assert py['ma'] == 1 and 'đã có' in py['loi'] and sum('dropdb banin_khoi_phuc_thu' in x for x in goi) == 2, (goi, py['stderr'])
    # PC-2: hỏng giữa chừng cũng ghi kết quả "hỏng" (không để "đạt" tuần trước nằm lại) và báo ntfy
    tt = json.loads(py['cay']['var/lib/banin-van-hanh/thu_khoi_phuc.json'])
    assert tt['dat'] is False and tt['loi'][0].startswith('SystemExit: CSDL banin_khoi_phuc_thu đã có'), tt
    assert any('thử khôi phục HỎNG' in x for x in py['http'])
    so(py, rs)


def test_sao_luu_giu_moi_ban_tren_drive(nhi_phan, tmp_path):
    """BM-13 (29/11/2026, "trên drive thì giữ alll"): nhiều bản cũ (trước đây > KEEP_HOUR = 48 bản mỗi loại thì bỏ bớt), kể cả hai bản trùng
    tên, dòng SAO_LUU_GIU còn sót trong van_hanh.env: không bản nào vào thùng rác Drive, ở cả hai bản."""
    def dung(goc, dr, port):
        env_vh(goc, port, SAO_LUU_GIU='5')
        token(goc)
        _, csdl, kho = drive_he_thong(dr)
        for d in range(1, 5):
            for h in range(20):
                dr.them(f'banin-2026-10-{d:02d}_{h:02d}05.dump', csdl, f'dump {d} {h}'.encode(), thuoc_tinh={'loai': 'csdl'})
            if d == 1:
                dr.them('banin-2026-10-01_1905.dump', csdl, b'dump trung ten', thuoc_tinh={'loai': 'csdl'})
        for d in range(1, 4):
            dr.them(f'he_thong-2026-10-{d:02d}_0205.tar.gz', csdl, f'goi {d}'.encode(), thuoc_tinh={'loai': 'he_thong'})
    py, rs = hai_ban(nhi_phan, tmp_path, dung, ['sao-luu'], {'pg_dump': [{'ra_byte': 2000}]})
    assert py['ma'] == 0, py['stderr']
    assert 'bo_vao_thung_rac' not in py['cay']['var/lib/banin-van-hanh/sao_luu.json']
    rac = [json.loads(x) for x in py['drive']]
    assert len(rac) > 80 and not any(x[2] for x in rac), rac
    so(py, rs)


@pytest.mark.parametrize('args', [['khoi-phuc'], ['sao-luu', '--gi', '3'], ['sao-luu', '--giu', '3'], ['rust', 'bat', 'khong-co'], ['-h'],
                                  ['rust'], ['ban-sao', 'liet-ke'], ['ban-sao', 'tai'], ['khoi-phuc', '--csdl', 'moi', '--nguon', '/x'],
                                  ['khoa', 'tao'], ['khoa', 'van-tay'], ['khoa', 'giai-ma', 'a.enc', 'b']])
def test_dong_lenh_la_thi_nhuong_python(nhi_phan, tmp_path, args):
    """Dạng argparse tự xử (lỗi, trợ giúp, viết tắt): bản Rust thoát 75, vỏ chạy bản Python. Bản sao máy quản trị (`ban-sao`,
    `khoi-phuc --nguon` — KT-7) và lệnh `khoa` (PC-2) chỉ có bản Python: cũng nhường."""
    r = subprocess.run([str(nhi_phan[0]), *args], capture_output=True, timeout=30)
    assert r.returncode == 75 and not r.stdout


def _bash():
    """Bash thật (Windows: bash của Git, không lấy bash.exe của WSL trong System32); không có thì bỏ qua — như test_van_hanh._bash."""
    ung_vien = [Path(p) for p in [shutil.which('bash')] if p]
    if sys.platform == 'win32':
        ung_vien = [b for b in ung_vien if 'system32' not in str(b).lower()]
        git = shutil.which('git')
        if git:
            ung_vien += [g / d / 'bash.exe' for g in Path(git).resolve().parents for d in ('bin', 'usr/bin')]
    for b in ung_vien:
        if b.is_file():
            return str(b)
    pytest.skip('không có bash')


@pytest.mark.parametrize('co_rust, ma_rust, mong, ma', [(False, 0, 'py:kiem-tra', 0), (True, 0, 'rs:kiem-tra', 0), (True, 2, 'rs:kiem-tra', 2),
                                                        (True, 75, 'rs:kiem-tra|py:kiem-tra', 0)])
def test_vo_banin_van_hanh_rust_truoc_75_thi_python(tmp_path, co_rust, ma_rust, mong, ma):
    """Vỏ /usr/local/bin/banin-van-hanh do cai_van_hanh.sh ghi: có bản Rust thì chạy nó, giữ mã thoát; 75 → bản Python cùng tham số;
    không có bản Rust (mặc định) → bản Python."""
    bash = _bash()
    sh = (GOC_REPO / 'trung_tam' / 'trien_khai' / 'cai_van_hanh.sh').read_text(encoding='utf-8')
    vo = sh.split("cat > /usr/local/bin/banin-van-hanh <<'EOF'\n")[1].split('\nEOF\n')[0]
    ghi_ra = tmp_path / 'ra.txt'
    rs, py = tmp_path / 'rs.sh', tmp_path / 'py.sh'
    rs.write_text(f'#!/bin/sh\nprintf "rs:%s|" "$*" >> "{ghi_ra.as_posix()}"\nexit {ma_rust}\n', encoding='utf-8', newline='\n')
    py.write_text(f'#!/bin/sh\nshift; shift; printf "py:%s|" "$*" >> "{ghi_ra.as_posix()}"\n', encoding='utf-8', newline='\n')
    if co_rust:
        os.chmod(rs, 0o755)
    vo = vo.replace('/opt/banin/van_hanh/banin-van-hanh-rust', rs.as_posix() if co_rust else (tmp_path / 'khong-co').as_posix())
    vo = vo.replace('exec env PYTHONUTF8=1 PYTHONUNBUFFERED=1 TZ=Asia/Ho_Chi_Minh /opt/banin/venv/bin/python', f'exec sh {py.as_posix()} x')
    tep = tmp_path / 'vo.sh'
    tep.write_text(vo, encoding='utf-8', newline='\n')
    r = subprocess.run([bash, str(tep), 'kiem-tra'], capture_output=True, text=True)
    assert r.returncode == ma, r.stderr
    assert ghi_ra.read_text(encoding='utf-8').rstrip('|') == mong


def test_cai_van_hanh_tuy_chon_rust_python_khong_doi_mac_dinh(tmp_path):
    """Đoạn đọc tham số của cai_van_hanh.sh: tên miền vị trí như cũ, --rust <tệp>, --python; không đưa gì thì không đổi bản."""
    bash = _bash()
    sh = (GOC_REPO / 'trung_tam' / 'trien_khai' / 'cai_van_hanh.sh').read_text(encoding='utf-8').splitlines()
    i = sh.index("TEN_MIEN_DUA=''")
    j = sh.index('TEN_MIEN="$TEN_MIEN_DUA"')
    doc = '\n'.join(sh[i:j + 1]) + '\necho "$TEN_MIEN_DUA|$RUST_DUA|$VE_PYTHON"'
    for doi, mong in ((['a.vn'], 'a.vn||0'), ([], '||0'), (['--rust', '/tmp/b'], '|/tmp/b|0'), (['a.vn', '--python'], 'a.vn||1')):
        r = subprocess.run([bash, '-c', 'set -euo pipefail\n' + doc, 'x', *doi], capture_output=True, text=True)
        assert (r.returncode, r.stdout.strip()) == (0, mong), r.stderr
    dong = '\n'.join(sh)
    assert dong.index('if [ -n "$RUST_DUA" ]; then') < dong.index("cat > /usr/local/bin/banin-van-hanh <<'EOF'")
    assert 'banin-van-hanh-rust.moi khong-co-lenh' in dong and '[ "$ma" -ne 75 ]' in dong                # thử nhị phân trước khi thay


# ---------------------------------------------------------------------------------------------------------------- số đo theo tuyến (PC-1)
def _thu_hai_nay():
    from datetime import datetime, timedelta, timezone
    d = (datetime.now(timezone.utc) + timedelta(hours=7)).date()
    return (d - timedelta(days=d.weekday())).isoformat()


ANH = {'pid': 41, 'tu_luc': 4321.5, 'luc': 4621.0, 'tu_choi': 3,
       'tuyen': {'GET /api/v1/tiep-nhan/{id_}': [120, 7, 2, 5400.25, 900.0], 'POST /api/v1/dia-ban/{id_}/viec': [10, 0, 1, 2600.0, 1300.5],
                 'GET /api/v1/suc-khoe': [400, 0, 0, 120.0, 3.0], 'KHÁC ?': [2, 2, 0, 1.0, 0.5]}}
TT_CUNG = {'pid': 41, 'tu_luc': 4321.5, 'tu_choi': 1,
           'tuyen': {'GET /api/v1/tiep-nhan/{id_}': [100, 1, 2, 4000.0, 900.0], 'GET /api/v1/suc-khoe': [400, 0, 0, 120.0, 3.0]},
           'tuan': 'THU_HAI', 'cong': {'GET /api/v1/tiep-nhan/{id_}': [100, 1, 2, 4000.0, 900.0]}}
CONG_CU = {f'GET /api/v1/t{i:02d}': [i + 1, i % 3, i % 2, 100.0 * (i % 7) + i, 50.0 + i] for i in range(12)}


@pytest.mark.parametrize('ca, anh, tt, env, mong', [
    ('chua_bat', None, None, {}, ()),
    ('lan_dau', ANH, None, {}, ()),                                                     # chỉ ghi mốc, không báo
    ('cung_tien_trinh', ANH, TT_CUNG, {}, ('8 yêu cầu lỗi 5xx từ lần kiểm trước, nhiều nhất GET /api/v1/tiep-nhan/{id_} (6)',
                                           '2 yêu cầu bị trả 503 vì hết chỗ phiên CSDL')),
    ('nguong_0', ANH, TT_CUNG, {'SO_DO_5XX': '0', 'SO_DO_TU_CHOI': '3'}, ()),
    ('khac_tien_trinh', ANH, {**TT_CUNG, 'pid': 7}, {}, ('9 yêu cầu lỗi 5xx', '3 yêu cầu bị trả 503')),
    ('sang_tuan', ANH, {**TT_CUNG, 'tuan': '2026-11-16', 'cong': CONG_CU,
                       'tuan_truoc': {'tuan': '2026-11-09', 'bang': [['GET /x', 1, 0, 0, 2.0, 2.0]]}}, {}, ('8 yêu cầu lỗi 5xx',)),
    ('sai_dang', {**ANH, 'tuyen': {'GET /a': [1, True, 0, 1.0, 1.0]}}, TT_CUNG, {}, ()),
    ('tt_hong', ANH, {**TT_CUNG, 'cong': {'GET /a': [1, 0]}}, {}, ()),               # trạng thái hỏng: như lần đầu
], ids=lambda x: x if isinstance(x, str) else None)
def test_kiem_tra_so_do_tuyen(nhi_phan, tmp_path, ca, anh, tt, env, mong):
    """PC-1: kiem-tra đọc ảnh số đo banin-api ghi (/var/lib/banin/so_do.json) — cùng tiến trình thì trừ ảnh lần trước, khác thì cả ảnh;
    5xx / 503 quá ngưỡng (van_hanh.env, 0 = tắt) → báo; cộng vào tuần (thứ Hai giờ VN); sang tuần mới gửi ntfy bảng 10 tuyến chậm nhất
    tuần trước. Chưa bật / ảnh sai dạng → không báo, không ghi; trạng thái hỏng → như lần đầu. Hai bản cùng câu, cùng byte trạng thái."""
    def dung(goc, dr, port):
        _the_gioi_kiem(goc, port, **env)
        if anh is not None:
            ghi(goc / 'var' / 'lib' / 'banin' / 'so_do.json', json.dumps(anh, ensure_ascii=False))
        if tt is not None:
            x = {**tt, 'tuan': _thu_hai_nay() if tt['tuan'] == 'THU_HAI' else tt['tuan']}
            ghi(goc / 'var' / 'lib' / 'banin-van-hanh' / 'so_do.json', json.dumps(x, ensure_ascii=False, indent=1))
    py, rs = hai_ban(nhi_phan, tmp_path, dung, ['kiem-tra'], {'stat': [{'ra': '1000 600 4096\n'}]})
    assert py['ma'] == 0, py['stderr']
    assert all(m in py['ra'][-1] for m in mong) and (mong or py['ra'][-1] == 'ổn'), py['ra']
    tt_moi = py['cay'].get('var/lib/banin-van-hanh/so_do.json')
    if ca in ('chua_bat', 'sai_dang'):
        assert tt_moi == (None if ca == 'chua_bat' else json.dumps({**TT_CUNG, 'tuan': _thu_hai_nay()}, ensure_ascii=False, indent=1))
    else:
        x = json.loads(tt_moi)
        assert x['tuan'] == _thu_hai_nay() and x['pid'] == 41
        if ca == 'cung_tien_trinh':
            assert x['cong']['GET /api/v1/tiep-nhan/{id_}'] == [120, 7, 2, 5400.25, 900.0]          # 100 cũ + 20 mới
            assert x['cong']['POST /api/v1/dia-ban/{id_}/viec'] == [10, 0, 1, 2600.0, 1300.5]
            assert 'GET /api/v1/suc-khoe' not in x['cong']                                         # không có yêu cầu mới
        if ca == 'sang_tuan':
            tin = [h for h in py['http'] if 'bar_chart' in h]
            assert len(tin) == 1 and '10 tuyến chậm nhất tuần từ 16/11/2026' in tin[0], py['http']
            assert x['tuan_truoc']['tuan'] == '2026-11-16' and len(x['tuan_truoc']['bang']) == 10
            assert x['tuan_truoc']['bang'][0][0] == 'GET /api/v1/t06' and set(x['cong']) == {'GET /api/v1/tiep-nhan/{id_}',
                                                                                           'POST /api/v1/dia-ban/{id_}/viec', 'KHÁC ?'}
        if ca in ('lan_dau', 'tt_hong'):
            assert x['cong'] == {} and 'tuan_truoc' not in x
    so(py, rs)


def test_tuyen_cham_in_bang_ban_rust_nhuong(nhi_phan, tmp_path):
    """`banin-van-hanh tuyen-cham` (chỉ bản Python): in bảng tuần trước và tuần này; chưa có số đo thì chỉ cách bật. Bản Rust nhường (75)."""
    def dung(goc, dr, port):
        _the_gioi_kiem(goc, port)
        ghi(goc / 'var' / 'lib' / 'banin-van-hanh' / 'so_do.json', json.dumps(
            {**TT_CUNG, 'tuan': '2026-11-23', 'tuan_truoc': {'tuan': '2026-11-16', 'bang': [['GET /x', 4, 1, 0, 10.0, 6.0]]}},
            ensure_ascii=False, indent=1))
    py, rs = hai_ban(nhi_phan, tmp_path, dung, ['tuyen-cham'])
    assert py['ma'] == 0 and rs['ma'] == 75, (py['stderr'], rs['stderr'])
    assert py['ra'] == ['Tuần trước, từ 16/11/2026:', '  1. GET /x — 4 lần, tb 3 ms, lớn nhất 6 ms, chậm 0, 5xx 1',
                        'Tuần này (tới lần kiem-tra gần nhất), từ 23/11/2026:',
                        '  1. GET /api/v1/tiep-nhan/{id_} — 100 lần, tb 40 ms, lớn nhất 900 ms, chậm 2, 5xx 1',
                        'Truy vấn SQL chậm nhất: GET /api/v1/quan-tri/truy-van-cham (cần pg_stat_statements — docs/quan-tri-may-chu.md mục 4).']
    (tmp_path / 'trong').mkdir()
    py2, _ = hai_ban(nhi_phan, tmp_path / 'trong', lambda goc, dr, port: _the_gioi_kiem(goc, port), ['tuyen-cham'])
    assert py2['ra'] == ['Chưa có số đo — cửa ghi số đo xuống PostgreSQL mỗi 60 giây (so_do_tuyen / so_do_meta); '
                         'kiem-tra (5 phút / lần) gom số theo tuần (docs/quan-tri-may-chu.md mục 4)']
