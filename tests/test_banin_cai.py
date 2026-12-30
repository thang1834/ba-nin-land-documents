"""Gói cài một tệp `banin-cai` (28/11/2026 — rust/crates/tho/src/cai.rs): nhị phân thật chạy với một máy chủ giả (ghép bằng mã ghép →
khóa thợ → tải bộ nhị phân máy thợ), LOCALAPPDATA trỏ vào thư mục tạm (không đụng thư mục cài / bộ đệm của máy thợ thật), tác vụ Task
Scheduler tên thử (BANIN_THO_TAC_VU — xóa sau test). Bộ ký như phat_hanh_tho.py bằng khóa thử sinh trong test (BANIN_THO_KHOA_KY_THU:
máy chủ giả là http tới chính máy này). Khóa thợ ghi vào Credential Manager thật ở mục của địa chỉ máy chủ giả
(`khoa tho http://127.0.0.1:<cổng>.BaNin`) — `go` xóa, test dọn lại nếu sót. Không cần CSDL thử.
Cần nhị phân: BANIN_THO_RUST=<banin-tho.exe> có banin-tho-nen.exe và banin-cai.exe cùng thư mục."""

import hashlib
import json
import os
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from trung_tam.trien_khai import phat_hanh_tho

ROOT = Path(__file__).resolve().parents[1]
KHOA_KY = Ed25519PrivateKey.generate()
BIEN = 'BANIN_THO_RUST'
MA = 'Q1w-e_R'
PHIEN = 'phien-tam-cua-bo-cai'
KHOA = 'khoa-tho-moi'

pytestmark = pytest.mark.skipif(sys.platform != 'win32', reason='máy thợ chạy trên Windows')


@pytest.fixture(scope='module')
def bin_dir():
    p = os.environ.get(BIEN, '')
    d = Path(p).parent if p else None
    if not p or not all((d / t).is_file() for t in ('banin-tho.exe', 'banin-tho-nen.exe', 'banin-cai.exe')):
        pytest.skip(f'chưa có nhị phân ({BIEN}=<banin-tho.exe>, cạnh nó banin-tho-nen.exe + banin-cai.exe — cargo build -p tho --release)')
    return d


def _ke(tep):
    return ''.join(f'{hashlib.sha256(b).hexdigest()}  {t}\n' for t, b in tep.items()).encode()


def _bo(bin_dir, ky=True):
    bo = {'banin-tho.exe': (bin_dir / 'banin-tho.exe').read_bytes(), 'banin-tho-nen.exe': (bin_dir / 'banin-tho-nen.exe').read_bytes(),
          'banin-cai.exe': (bin_dir / 'banin-cai.exe').read_bytes(), 'banin.exe': b'MZ banin', 'NGUON': b'commit=c\ncay_rust=r\n'}
    if not ky:
        return bo
    ke = {t: hashlib.sha256(b).hexdigest() for t, b in bo.items()}
    return {**bo, **phat_hanh_tho.sign_manifest(ke, KHOA_KY, phat_hanh_tho.machine_type(bo['banin-tho.exe']), 1764400000)}


class MayChuGia:
    """Mã ghép MA một lần → phiên tạm; /quan-tri/may-tho cần phiên tạm (admin=False → 403); /tho/ban-rust + tệp cần khóa thợ."""

    def __init__(self, bo, admin=True, phat=True, sai=None):
        self.vet, self.bo, self.phat = [], bo, phat
        ms, da_dung = self, []

        class Xu(BaseHTTPRequestHandler):
            protocol_version = 'HTTP/1.1'

            def log_message(self, *_):
                pass

            def _tra(self, ma, j=None, b=None):
                b = json.dumps(j, ensure_ascii=False).encode() if b is None else b
                self.send_response(ma)
                self.send_header('Content-Length', str(len(b)))
                self.end_headers()
                self.wfile.write(b)

            def _lam(self):
                n = int(self.headers.get('Content-Length') or 0)
                than = json.loads(self.rfile.read(n)) if n else None
                p, auth = self.path.split('?')[0], self.headers.get('Authorization', '')
                ms.vet.append((self.command, p, auth, than))
                k = _ke(ms.bo)
                dau = hashlib.sha256(k).hexdigest()
                tep = {**ms.bo, 'SHA256SUMS': k}
                if p == '/api/v1/dang-nhap/ma-ghep':
                    if (than or {}).get('ma') != MA or da_dung:
                        return self._tra(401, {'ma': 'token_sai', 'loi': 'Mã ghép sai, đã dùng hoặc đã hết hạn'})
                    da_dung.append(1)
                    return self._tra(200, {'phien': PHIEN, 'thiet_bi_id': 9, 'nguoi': {'id': 3}})
                if p == '/api/v1/quan-tri/may-tho':
                    if auth != f'Bearer {PHIEN}':
                        return self._tra(401, {'ma': 'chua_dang_nhap', 'loi': 'Chưa đăng nhập.'})
                    if not admin:
                        return self._tra(403, {'ma': 'khong_du_quyen', 'loi': 'Chỉ quản trị viên làm được việc này.'})
                    return self._tra(200, {'khoa': KHOA, 'thiet_bi': {'id': 11, 'ten': (than or {}).get('ten'), 'loai': 'tho'}})
                if p == '/api/v1/dang-xuat':
                    return self._tra(200, {})
                if p.startswith('/api/v1/tho/') or p == '/api/v1/toi':
                    if auth != f'Bearer {KHOA}':
                        return self._tra(401, {'ma': 'chua_dang_nhap', 'loi': 'Chưa đăng nhập.'})
                if p == '/api/v1/toi':
                    return self._tra(200, {'thiet_bi': {'id': 11, 'ten': 'Máy thợ thử'}, 'nguoi': {'id': 3}})
                if p == '/api/v1/viec/nhan':
                    return self._tra(200, {'viec': None})
                if p == '/api/v1/tho/ban-rust':
                    if not ms.phat:
                        return self._tra(404, {'ma': 'khong_co', 'loi': 'Máy chủ chưa phát bộ nhị phân Rust cho máy thợ.'})
                    return self._tra(200, {'ban': dau[:12], 'dau': dau, 'commit': 'c', 'cay_rust': 'r', 'tep': []})
                tien_to = f'/api/v1/tho/ban-rust/{dau[:12]}/tep/'
                if p.startswith(tien_to) and p[len(tien_to):] in tep:
                    ten = p[len(tien_to):]
                    return self._tra(200, b=tep[ten] + (b'x' if ten == sai else b''))
                self._tra(404 if p.startswith('/api/v1/tho/ban-rust') else 200, {})
            do_GET = do_POST = do_PUT = _lam

        self.sv = ThreadingHTTPServer(('127.0.0.1', 0), Xu)
        threading.Thread(target=self.sv.serve_forever, daemon=True).start()
        self.url = f'http://127.0.0.1:{self.sv.server_address[1]}'

    def duong(self):
        return [p for _, p, _, _ in self.vet]

    def dong(self):
        self.sv.shutdown()
        self.sv.server_close()


@pytest.fixture
def moi_truong(tmp_path, bin_dir):
    tac_vu = rf'\BaNin\May tho thu cai {os.getpid()}'
    env = {k: v for k, v in os.environ.items() if k not in ('TRUNG_TAM_KHOA_THO', 'BANIN_GOC', 'BANIN_THO_VO')}
    env.update(LOCALAPPDATA=str(tmp_path / 'may'), BANIN_THO_TAC_VU=tac_vu, PYTHONIOENCODING='utf-8',
               BANIN_THO_KHOA_KY_THU=phat_hanh_tho.public(KHOA_KY).hex())
    # thư mục tạm riêng của test: `go` dời banin-cai.exe đang chạy vào đó (kiểm chéo 28/11 — không để lại banin-cai-go-<pid>.exe trong %TEMP% thật)
    (tmp_path / 'tam').mkdir()
    env.update(TEMP=str(tmp_path / 'tam'), TMP=str(tmp_path / 'tam'))
    dich = []
    yield env, dich
    for url in dich:                                # khóa thợ của máy chủ giả còn sót trong Credential Manager: go trên thư mục rỗng
        subprocess.run([str(bin_dir / 'banin-cai.exe'), 'go', '--thu-muc', str(tmp_path / 'don_khoa'), '--may-chu', url], env=env,
                       capture_output=True)
    subprocess.run(['schtasks', '/Delete', '/TN', tac_vu, '/F'], capture_output=True)


def _chay(exe, args, env, cwd=ROOT):
    r = subprocess.run([str(exe), *args], cwd=cwd, env=env, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=120)
    return r.returncode, r.stdout + r.stderr


def _cai_dat(tmp_path):
    return tmp_path / 'may' / 'BaNin' / 'tho' / 'bin'


def test_cai_bang_ma_ghep_roi_go(tmp_path, bin_dir, moi_truong):
    env, dich = moi_truong
    bo = _bo(bin_dir)
    ms = MayChuGia(bo)
    dich.append(ms.url)
    try:
        ma, ra = _chay(bin_dir / 'banin-cai.exe', ['cai', '--may-chu', ms.url + '/', '--ma-ghep', f'{ms.url}/lam-viec/chup?muc=ho_so&ghep={MA}',
                                                    '--goc', str(ROOT), '--ten', 'Máy thợ thử cài', '--khong-tu-chay'], env)
        assert ma == 0, ra
        d = _cai_dat(tmp_path)
        assert {f.name: f.read_bytes() for f in d.iterdir() if f.is_file() and f.name != 'cai_dat.json'} == {**bo, 'SHA256SUMS': _ke(bo)}
        cd = json.loads((d / 'cai_dat.json').read_text(encoding='utf-8'))
        assert (cd['may_chu'], Path(cd['goc']), cd['ten']) == (ms.url, ROOT, 'Máy thợ thử cài')
        # ghép → cấp khóa bằng phiên tạm → đăng xuất phiên tạm → tải bộ bằng khóa thợ
        assert ms.duong()[:4] == ['/api/v1/dang-nhap/ma-ghep', '/api/v1/quan-tri/may-tho', '/api/v1/dang-xuat', '/api/v1/tho/ban-rust']
        assert ms.vet[0][3]['ma'] == MA and ms.vet[0][3]['thiet_bi']['loai'] == 'windows'
        assert ms.vet[1][3] == {'ten': 'Máy thợ thử cài'} and ms.vet[2][2] == f'Bearer {PHIEN}'
        assert all(a == f'Bearer {KHOA}' for _, p, a, _ in ms.vet if p.startswith('/api/v1/tho/'))
        # cài lại cùng bộ vào cùng thư mục (cách sửa thư mục cài hỏng — kiểm chéo #912): cùng số phát hành vẫn nhận, tệp như cũ
        (d / 'banin.exe').write_bytes(b'hong')
        (d / 'SHA256SUMS').write_bytes(b'hong')
        ma, ra = _chay(bin_dir / 'banin-cai.exe', ['cai', '--may-chu', ms.url, '--goc', str(ROOT), '--khong-tu-chay'], env)
        assert ma == 0 and 'không lùi bản' not in ra, ra
        assert {f.name: f.read_bytes() for f in d.iterdir() if f.is_file() and f.name != 'cai_dat.json'} == {**bo, 'SHA256SUMS': _ke(bo)}
        # máy thợ vừa cài đọc được khóa ở Credential Manager (không đặt TRUNG_TAM_KHOA_THO)
        ms.vet.clear()
        ma, ra = _chay(d / 'banin-tho.exe', ['chay', '--may-chu', ms.url, '--loai', 'doc_ban_do', '--mot-lan'], env)
        assert ma == 0, ra
        assert ('GET', '/api/v1/toi', f'Bearer {KHOA}', None) in ms.vet
        # gỡ bằng chính banin-cai.exe đã cài: tác vụ (tên thử) gỡ, khóa xóa, thư mục cài trống thì bỏ
        (d / 'cua_nguoi_dung.txt').write_text('giữ', encoding='utf-8')
        ma, ra = _chay(d / 'banin-cai.exe', ['go'], env)
        assert ma == 0, ra
        assert [f.name for f in d.iterdir()] == ['cua_nguoi_dung.txt'], 'chỉ xóa tệp của bộ'
        assert 'Đã xóa khóa thợ' in ra
        tho = tmp_path / 'tho_rieng.exe'
        tho.write_bytes(bo['banin-tho.exe'])
        ma, ra = _chay(tho, ['chay', '--may-chu', ms.url, '--mot-lan'], env)
        assert ma == 1 and 'chưa có khóa thợ' in ra, ra
    finally:
        ms.dong()


@pytest.mark.parametrize('ten', ['ma_sai', 'khong_quan_tri', 'goc_sai', 'sai_sha', 'chua_ky', 'khoa_la'])
def test_loi_thi_khong_cai_gi(tmp_path, bin_dir, moi_truong, ten):
    env, dich = moi_truong
    if ten == 'khoa_la':                                # bộ cài không tin khóa nào ngoài khóa nhúng (khoa_ky.txt) và khóa thử của test
        env['BANIN_THO_KHOA_KY_THU'] = phat_hanh_tho.public(Ed25519PrivateKey.generate()).hex()
    ms = MayChuGia(_bo(bin_dir, ky=ten != 'chua_ky'), admin=ten != 'khong_quan_tri', sai='banin.exe' if ten == 'sai_sha' else None)
    dich.append(ms.url)
    try:
        ma, ra = _chay(bin_dir / 'banin-cai.exe', ['cai', '--may-chu', ms.url, '--ma-ghep', 'sai' if ten == 'ma_sai' else MA,
                                                    '--goc', str(tmp_path if ten == 'goc_sai' else ROOT), '--khong-tu-chay'], env)
    finally:
        ms.dong()
    assert ma == 1, ra
    cau = {'ma_sai': 'Mã ghép sai', 'khong_quan_tri': 'Mã ghép phải là mã cài máy thợ do quản trị viên tạo', 'goc_sai': 'không phải thư mục dự án Bá Nin',
           'sai_sha': 'banin.exe tải về sai mã kiểm', 'chua_ky': 'chưa có chữ ký', 'khoa_la': 'không khớp khóa công khai nào'}[ten]
    assert cau in ra, ra
    d = _cai_dat(tmp_path)
    assert not d.exists() or not [f for f in d.iterdir() if f.name != '_cap_nhat'], 'không đặt tệp nào khi lỗi'
    if ten == 'goc_sai':
        assert ms.vet == [], 'kiểm thư mục dự án trước khi gọi máy chủ'
    if ten == 'khong_quan_tri':
        assert '/api/v1/dang-xuat' in ms.duong(), 'phiên tạm vẫn đăng xuất'


def test_chua_phat_roi_cai_lai_khong_can_ma_ghep(tmp_path, bin_dir, moi_truong):
    """Khóa đã cấp lúc máy chủ chưa phát bộ: lần cài sau (không --ma-ghep) dùng khóa đã lưu."""
    env, dich = moi_truong
    bo = _bo(bin_dir)
    ms = MayChuGia(bo, phat=False)
    dich.append(ms.url)
    try:
        ma, ra = _chay(bin_dir / 'banin-cai.exe', ['cai', '--may-chu', ms.url, '--ma-ghep', MA, '--goc', str(ROOT), '--khong-tu-chay'], env)
        assert ma == 1 and 'chưa phát bộ nhị phân máy thợ' in ra, ra
        ms.phat = True
        ms.vet.clear()
        ma, ra = _chay(bin_dir / 'banin-cai.exe', ['cai', '--may-chu', ms.url, '--goc', str(ROOT), '--khong-tu-chay'], env)
        assert ma == 0, ra
        assert '/api/v1/dang-nhap/ma-ghep' not in ms.duong()
        assert (_cai_dat(tmp_path) / 'banin-tho.exe').read_bytes() == bo['banin-tho.exe']
        assert _chay(_cai_dat(tmp_path) / 'banin-cai.exe', ['go'], env)[0] == 0
    finally:
        ms.dong()


def test_dang_ky_tu_chay_task_scheduler(tmp_path, bin_dir, moi_truong):
    """cai không --khong-tu-chay: tác vụ (tên thử, không chạy ngay) chạy vỏ banin-tho-nen.exe của thư mục cài, thư mục làm việc = dự án; go gỡ."""
    env, dich = moi_truong
    ms = MayChuGia(_bo(bin_dir))
    dich.append(ms.url)
    tac_vu = env['BANIN_THO_TAC_VU']
    try:
        ma, ra = _chay(bin_dir / 'banin-cai.exe', ['cai', '--may-chu', ms.url, '--ma-ghep', MA, '--goc', str(ROOT)], env)
        if ma != 0 and 'Task Scheduler' in ra:
            _chay(_cai_dat(tmp_path) / 'banin-cai.exe', ['go'], env)
            pytest.skip(f'máy này không cho đăng ký tác vụ Task Scheduler: {ra[-300:]}')
        assert ma == 0, ra
        r = subprocess.run(['schtasks', '/Query', '/TN', tac_vu, '/XML'], capture_output=True)
        assert r.returncode == 0, r.stderr
        xml = r.stdout.decode('oem', 'replace')              # schtasks in XML theo bảng mã của bàn điều khiển
        assert str(_cai_dat(tmp_path) / 'banin-tho-nen.exe') in xml and f'<WorkingDirectory>{ROOT}</WorkingDirectory>' in xml, xml[:2000]
        assert f'giu-chay --may-chu {ms.url}' in xml
        ma, ra = _chay(_cai_dat(tmp_path) / 'banin-cai.exe', ['go'], env)
        assert ma == 0, ra
        assert subprocess.run(['schtasks', '/Query', '/TN', tac_vu], capture_output=True).returncode != 0
    finally:
        ms.dong()
