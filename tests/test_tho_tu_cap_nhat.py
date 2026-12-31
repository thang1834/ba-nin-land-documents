"""Máy thợ bản Rust tự cập nhật nhị phân (28/11/2026 — rust/crates/tho/src/cap_nhat.rs): nhị phân `banin-tho` THẬT chép vào một thư mục
cài giả (có SHA256SUMS như bộ cài / lần cập nhật trước để lại), chạy dưới dạng máy thợ con của vỏ giu-chay (BANIN_THO_VO, đầu vào chuẩn là
ống), nối một máy chủ giả phát bộ mới (`GET /api/v1/tho/ban-rust` + tệp — trung_tam/ban_tho.py). Bộ mới: chính nhị phân đó thêm vài byte
cuối tệp (vẫn chạy được) + tệp giả, ký như phat_hanh_tho.py (KE_KHAI + KE_KHAI.sig, khóa thử sinh trong test — máy thợ tin qua
BANIN_THO_KHOA_KY_THU vì máy chủ giả là http tới chính máy này). Kiểm: có bản mới thì kiểm chữ ký, tải, kiểm sha256, thay rồi thoát mã 3;
bộ chưa ký / ký bằng khóa lạ / sha256 sai / tải đứt / bản mới không chạy được / máy chủ cũ thì giữ nguyên thư mục cài và chạy tiếp;
đang làm việc thì chờ việc xong mới hỏi; không chạy dưới vỏ hay thư mục không có SHA256SUMS (chạy từ thư mục dựng) thì không bao giờ
hỏi. Không cần CSDL thử. Cần nhị phân: BANIN_THO_RUST=<banin-tho.exe>."""

import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import threading
import time
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from trung_tam.trien_khai import phat_hanh_tho

ROOT = Path(__file__).resolve().parents[1]
BIEN = 'BANIN_THO_RUST'
KHOA_KY = Ed25519PrivateKey.generate()
KHOA_LA = Ed25519PrivateKey.generate()

pytestmark = pytest.mark.skipif(sys.platform != 'win32', reason='máy thợ chạy trên Windows')

SCRIPT_GIA = 'import time\nprint("bắt đầu", flush=True)\ntime.sleep(2)\nprint("✅ xong", flush=True)\n'
VIEC = {'id': 41, 'loai': 'doc_ban_do', 'lan_nhan': 1, 'tham_so': {'bo': 'bo_a'}, 'nguoi_tao_id': 3}


@pytest.fixture(scope='module')
def nhi_phan():
    p = os.environ.get(BIEN, '')
    if not p or not Path(p).is_file():
        pytest.skip(f'chưa có nhị phân banin-tho ({BIEN}=<đường dẫn>, cargo build -p tho --release)')
    return Path(p)


def _ke(tep):
    return ''.join(f'{hashlib.sha256(b).hexdigest()}  {t}\n' for t, b in tep.items()).encode()


class MayChuGia:
    """/toi, /tho/thong-tin, /viec/nhan (việc `viec` ở lần đầu nếu có), gói vùng tạm, bộ nhị phân `bo` ({tên: byte}) ở /tho/ban-rust;
    `hong`: {tên tệp: 'sai' (byte khác) | 'dut' (Content-Length lớn hơn thân rồi đóng)}; `ma_ban`: mã trả cho /tho/ban-rust."""

    def __init__(self, bo, viec=None, tho=None, hong=None, ma_ban=200):
        self.vet, khoa, da_giao = [], threading.Lock(), []
        k = _ke(bo)
        dau = hashlib.sha256(k).hexdigest()
        ban = dau[:12]
        tep = {**bo, 'SHA256SUMS': k}
        hong = hong or {}
        ms = self

        class Xu(BaseHTTPRequestHandler):
            protocol_version = 'HTTP/1.1'

            def log_message(self, *_):
                pass

            def _tra(self, ma, b, kieu='application/json', dai=None):
                self.send_response(ma)
                self.send_header('Content-Type', kieu)
                self.send_header('Content-Length', str(len(b) if dai is None else dai))
                self.end_headers()
                self.wfile.write(b)

            def _lam(self):
                n = int(self.headers.get('Content-Length') or 0)
                if n:
                    self.rfile.read(n)
                p = self.path.split('?')[0]
                with khoa:
                    ms.vet.append(p)
                if p == '/api/v1/toi':
                    return self._tra(200, json.dumps({'thiet_bi': {'id': 7, 'ten': 'Máy thợ thử'}, 'nguoi': {'id': 3}}).encode())
                if p == '/api/v1/viec/nhan':
                    with khoa:
                        v = None if da_giao or not viec else viec
                        da_giao.append(1)
                    return self._tra(200, json.dumps({'viec': v}).encode())
                if p.endswith('/goi'):
                    b = io.BytesIO()
                    with zipfile.ZipFile(b, 'w') as z:
                        z.writestr('_tho.json', json.dumps(tho, ensure_ascii=False))
                    return self._tra(200, b.getvalue(), 'application/zip')
                if p == '/api/v1/tho/ban-rust':
                    if ma_ban != 200:
                        return self._tra(ma_ban, b'{"ma": "khong_co", "loi": "x"}')
                    return self._tra(200, json.dumps({'ban': ban, 'dau': dau, 'commit': 'c', 'cay_rust': 'r',
                                                      'tep': [{'ten': t, 'sha256': hashlib.sha256(b).hexdigest(), 'co': len(b)}
                                                              for t, b in bo.items()]}).encode())
                tien_to = f'/api/v1/tho/ban-rust/{ban}/tep/'
                if p.startswith(tien_to) and p[len(tien_to):] in tep:
                    ten = p[len(tien_to):]
                    b = tep[ten]
                    if hong.get(ten) == 'sai':
                        return self._tra(200, b + b'sua', 'application/octet-stream')
                    if hong.get(ten) == 'dut':
                        self._tra(200, b[:len(b) // 2], 'application/octet-stream', dai=len(b))
                        self.close_connection = True
                        return None
                    return self._tra(200, b, 'application/octet-stream')
                if p.startswith('/api/v1/tho/ban-rust'):
                    return self._tra(404, b'{"ma": "khong_co", "loi": "x"}')
                self._tra(200, b'{}')
            do_GET = do_POST = do_PUT = _lam

        self.sv = ThreadingHTTPServer(('127.0.0.1', 0), Xu)
        threading.Thread(target=self.sv.serve_forever, daemon=True).start()
        self.url = f'http://127.0.0.1:{self.sv.server_address[1]}'
        self.ban = ban

    def dem(self, p):
        return sum(1 for x in list(self.vet) if x == p)

    def dong(self):
        self.sv.shutdown()
        self.sv.server_close()


def _noi_dung(d):
    return {f.name: f.read_bytes() for f in d.iterdir() if f.is_file()}


def _cai(tmp, nhi_phan, ke=True):
    """Thư mục cài giả: banin-tho.exe thật, vỏ + banin giả, một tệp khác (không thuộc bộ), SHA256SUMS của bộ cũ."""
    d = tmp / 'Bá Nin cài'
    d.mkdir()
    shutil.copyfile(nhi_phan, d / 'banin-tho.exe')
    (d / 'banin-tho-nen.exe').write_bytes(b'MZ nen cu')
    (d / 'banin.exe').write_bytes(b'MZ banin cu')
    (d / 'cau_hinh.json').write_text('{}', encoding='utf-8')
    if ke:
        (d / 'SHA256SUMS').write_bytes(_ke({t: (d / t).read_bytes() for t in ('banin-tho.exe', 'banin-tho-nen.exe', 'banin.exe')}))
    return d


def _bo_moi(nhi_phan, chay_duoc=True, khoa=KHOA_KY):
    """Bộ mới, ký bằng `khoa` (None: bộ chưa ký — phat_hanh_tho.py trước VH-8)."""
    tho = nhi_phan.read_bytes() + b'\0BANIN-v2' if chay_duoc else b'MZ khong chay'
    bo = {'banin-tho.exe': tho, 'banin-tho-nen.exe': b'MZ nen moi', 'banin.exe': b'MZ banin moi', 'NGUON': b'commit=c\ncay_rust=r\n'}
    if khoa is None:
        return bo
    kieu = phat_hanh_tho.machine_type(nhi_phan.read_bytes())
    return {**bo, **phat_hanh_tho.sign_manifest({t: hashlib.sha256(b).hexdigest() for t, b in bo.items()}, khoa, kieu, int(time.time()), 'c' * 40)}


def _chay(tmp, cai, ms, vo=True, mot_lan=False, cho=None):
    """Chạy banin-tho chay từ thư mục cài; `cho(ms)` đúng (hay 40 giây) thì đóng ống đầu vào (vỏ chết → máy thợ con tự dừng) → mã thoát."""
    script = tmp / 'script_gia.py'
    script.write_text(SCRIPT_GIA, encoding='utf-8')
    env = {**os.environ, 'LOCALAPPDATA': str(tmp / 'may'), 'TRUNG_TAM_KHOA_THO': 'khoa-thu', 'BANIN_GOC': str(ROOT),
           'BANIN_PYTHON': sys.executable, 'BANIN_THO_GIAY_CAP_NHAT': '0', 'PYTHONIOENCODING': 'utf-8',
           'BANIN_THO_KHOA_KY_THU': phat_hanh_tho.public(KHOA_KY).hex()}
    env.pop('BANIN_THO_VO', None)
    env.pop('BANIN_THO_TU_CAP_NHAT', None)
    if vo:
        env['BANIN_THO_VO'] = '1'
    lenh = [str(cai / 'banin-tho.exe'), 'chay', '--may-chu', ms.url, '--loai', 'doc_ban_do', '--nghi', '0.2', *(['--mot-lan'] if mot_lan else [])]
    p = subprocess.Popen(lenh, cwd=ROOT, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    het = time.time() + 40
    while p.poll() is None and time.time() < het and not (cho and cho(ms)):
        time.sleep(0.2)
    if p.poll() is None:
        p.stdin.close()
        try:
            p.wait(30)
        except subprocess.TimeoutExpired:
            subprocess.run(['taskkill', '/T', '/F', '/PID', str(p.pid)], capture_output=True)
            p.wait(10)
    nk = p.stdout.read().decode('utf-8', 'replace')
    return p.returncode, nk


def test_co_ban_moi_thi_tai_kiem_thay_roi_thoat_3(tmp_path, nhi_phan):
    cai = _cai(tmp_path, nhi_phan)
    bo = _bo_moi(nhi_phan)
    ms = MayChuGia(bo)
    try:
        ma, nk = _chay(tmp_path, cai, ms)
    finally:
        ms.dong()
    assert ma == 3, nk[-3000:]
    assert _noi_dung(cai) == {**bo, 'SHA256SUMS': _ke(bo), 'cau_hinh.json': b'{}'}
    assert f'đã cập nhật nhị phân Rust lên bộ {ms.ban}' in nk
    tai = [x for x in ms.vet if x.startswith('/api/v1/tho/ban-rust')]
    assert tai[:4] == ['/api/v1/tho/ban-rust', f'/api/v1/tho/ban-rust/{ms.ban}/tep/SHA256SUMS', f'/api/v1/tho/ban-rust/{ms.ban}/tep/KE_KHAI',
                       f'/api/v1/tho/ban-rust/{ms.ban}/tep/KE_KHAI.sig'], 'kiểm chữ ký trước khi tải nhị phân'
    assert 'chữ ký hợp lệ (khóa ' + phat_hanh_tho.fingerprint(phat_hanh_tho.public(KHOA_KY)) in nk
    assert sorted(tai[2:]) == sorted(f'/api/v1/tho/ban-rust/{ms.ban}/tep/{t}' for t in bo)
    # bản cũ đang chạy lúc thay nằm lại _cap_nhat/cu; chạy lại bản mới (đã cùng bản) thì dọn và không tải gì
    ms = MayChuGia(bo)
    try:
        ma, nk = _chay(tmp_path, cai, ms, cho=lambda m: m.dem('/api/v1/tho/ban-rust') >= 3)
    finally:
        ms.dong()
    assert ma != 3 and not (cai / '_cap_nhat').exists(), nk[-3000:]
    assert not [x for x in ms.vet if '/tep/' in x]


@pytest.mark.parametrize('ten, hong, chay_duoc, cau', [
    ('chua_ky', {}, True, 'chưa có chữ ký'),
    ('khoa_la', {}, True, 'KE_KHAI.sig không khớp khóa công khai nào'),
    ('sai_sha', {'banin.exe': 'sai'}, True, 'banin.exe tải về sai mã kiểm'),
    ('sai_ke', {'SHA256SUMS': 'sai'}, True, 'SHA256SUMS tải về sai mã kiểm'),
    ('tai_dut', {'banin-tho.exe': 'dut'}, True, 'tải banin-tho.exe không được'),
    ('khong_chay_duoc', {}, False, 'bản mới không chạy được'),
])
def test_hong_thi_giu_ban_cu_va_chay_tiep(tmp_path, nhi_phan, ten, hong, chay_duoc, cau):
    cai = _cai(tmp_path, nhi_phan)
    truoc = _noi_dung(cai)
    ms = MayChuGia(_bo_moi(nhi_phan, chay_duoc, khoa={'chua_ky': None, 'khoa_la': KHOA_LA}.get(ten, KHOA_KY)), hong=hong)
    try:
        ma, nk = _chay(tmp_path, cai, ms, cho=lambda m: m.dem('/api/v1/tho/ban-rust') >= 2 and m.dem('/api/v1/viec/nhan') >= 3)
    finally:
        ms.dong()
    assert ma != 3 and cau in nk, nk[-3000:]
    assert _noi_dung(cai) == truoc
    # _cap_nhat/moi có thể còn tệp tải dở khi test dừng máy thợ giữa một lượt: lần chạy sau dọn (cap_nhat::don)
    assert ms.dem('/api/v1/tho/ban-rust') >= 2                 # vẫn chạy tiếp, hỏi lại lượt sau
    if ten in ('chua_ky', 'khoa_la'):                           # chữ ký hỏng: không tải nhị phân nào
        assert not [x for x in ms.vet if '/tep/' in x and not x.endswith(('/SHA256SUMS', '/KE_KHAI', '/KE_KHAI.sig'))]


def test_dang_lam_viec_thi_cho_viec_xong(tmp_path, nhi_phan):
    cai = _cai(tmp_path, nhi_phan)
    bo = _bo_moi(nhi_phan)
    tho = {'viec_id': 41, 'tham_so': {'bo': 'bo_a'}, 'ma_dia_ban': 'tinh_t/xa_p', 'dia_ban_id': 5, 'script': str(tmp_path / 'script_gia.py'),
           'doi_so': ['{dia_ban}'], 'thu_muc_dia_ban': 'data/t/x', 'tep': [], 'truoc': {}, 'day': ['ket_qua'], 'bo_qua': []}
    ms = MayChuGia(bo, viec=VIEC, tho=tho)
    try:
        ma, nk = _chay(tmp_path, cai, ms)
    finally:
        ms.dong()
    assert ma == 3, nk[-3000:]
    vet = ms.vet
    cuoi_viec = max(i for i, x in enumerate(vet) if '/41/' in x)
    assert vet.index('/api/v1/tho/ban-rust') > cuoi_viec, vet
    assert _noi_dung(cai)['banin-tho.exe'] == bo['banin-tho.exe']


@pytest.mark.parametrize('ten', ['khong_vo', 'khong_ke', 'may_chu_cu'])
def test_khong_hoi_hay_khong_co_ban_thi_thoi(tmp_path, nhi_phan, ten):
    cai = _cai(tmp_path, nhi_phan, ke=ten != 'khong_ke')
    truoc = _noi_dung(cai)
    ms = MayChuGia(_bo_moi(nhi_phan), ma_ban=404 if ten == 'may_chu_cu' else 200)
    try:
        ma, nk = _chay(tmp_path, cai, ms, vo=ten != 'khong_vo', mot_lan=ten == 'khong_vo',
                       cho=lambda m: m.dem('/api/v1/viec/nhan') >= 4)
    finally:
        ms.dong()
    assert ma != 3, nk[-3000:]
    assert _noi_dung(cai) == truoc
    assert ms.dem('/api/v1/viec/nhan') >= 1
    if ten == 'may_chu_cu':                             # máy chủ chưa có tuyến / chưa phát: lặng lẽ thôi
        assert ms.dem('/api/v1/tho/ban-rust') >= 1 and 'không cập nhật được' not in nk
    else:
        assert ms.dem('/api/v1/tho/ban-rust') == 0
    assert not [x for x in ms.vet if '/tep/' in x]
