"""Kiểm chéo máy thợ bản Rust `banin-tho` (24/11/2026), khác cấu trúc tests/may_chu_trung_tam/test_tho_rust.py: không cần CSDL thử —
một máy chủ giả trong tiến trình test trả lời theo kịch bản (lỗi 4xx / 5xx, mất kết nối, 409 mất việc, máy chủ cũ không có tuyến nhật
ký, /toi thiếu trường) và ghi mọi yêu cầu; bản Python (`python -m trung_tam.tho`, tiến trình riêng, không thay hàm nào) và bản Rust chạy
cùng kịch bản, phải ra cùng mã thoát, cùng thứ tự yêu cầu / đường / thân / có Idempotency-Key (thử lại giữ đúng khóa), cùng dòng nhật
ký trực tiếp, dừng cả cây tiến trình khi mất việc, không để lại thư mục tạm. Script của việc là file giả mang tên script được phép
(`scripts/xuat_ban_do.py` của một gốc dự án giả: bản Rust qua BANIN_GOC, bản Python đổi hằng PROJECT_ROOT lúc khởi động); vùng tạm nằm
trong thư mục có dấu và khoảng trắng ("Bá Nin tạm"), thư mục kết quả / tên file có chữ NFD. Gói `_tho.json` độc (GOI_DOC: script
ngoài danh sách, đối số / đường dẫn ra ngoài vùng tạm): hai bản cùng từ chối bằng cùng câu, không kéo tệp, không chạy script. Cần nhị
phân: BANIN_THO_RUST=<banin-tho.exe> (không có thì bỏ qua)."""

import hashlib
import io
import json
import os
import re
import subprocess
import sys
import threading
import time
import unicodedata
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
BIEN = 'BANIN_THO_RUST'
LEASE = re.compile(r'/(gia-han|nhat-ky)$')
RUST_THO = ROOT / 'rust' / 'crates' / 'tho' / 'src'

pytestmark = pytest.mark.skipif(sys.platform != 'win32', reason='máy thợ chạy trên Windows (taskkill, Credential Manager)')

SCRIPT_GIA = r'''
import os, subprocess, sys, time, unicodedata
from pathlib import Path
kb, thu_muc, goc = os.environ['KC_KB'], Path(sys.argv[-1]).parents[1], os.environ.get('GTDD_DATA_ROOT', '')
print(f'   • bắt đầu {goc} | {thu_muc}', flush=True)
if kb in ('ok', 'dai'):
    kq = thu_muc / 'ket_qua' / 'tờ A'
    kq.mkdir(parents=True, exist_ok=True)
    (kq / '81.json').write_text('{"to": 81}', encoding='utf-8')
    (kq / unicodedata.normalize('NFD', 'Thửa ghi chú.json')).write_text('{}', encoding='utf-8')
    (kq / 'x.tmp').write_text('tạm', encoding='utf-8')
    (kq / '~$khoa.json').write_text('', encoding='utf-8')
    (thu_muc / 'ket_qua' / 'raw').mkdir(exist_ok=True)
    (thu_muc / 'ket_qua' / 'raw' / 'bo.json').write_text('1', encoding='utf-8')
    print(unicodedata.normalize('NFD', 'Dòng NFD: Thôn Đông, xã Bá Nin'), flush=True)
    print('dài ' + 'ă' * 2500, flush=True)
    sys.stdout.write('tiến độ 1\rtiến độ 2\r\n')
    sys.stdout.flush()
if kb == 'dai':
    for i in range(1500):
        print(f'dòng {i}')
    sys.stdout.flush()
    time.sleep(6)
    print('cuối', flush=True)
if kb == 'loi':                                         # dong_loi (≤ 3 dòng lỗi cuối qua thong_bao.message_from_log_line) của hai bản phải trùng
    print('✗ Lỗi đầu — không vào dong_loi', flush=True)
    print(f'✗ Không đọc được {goc}\\a.dgn — kiểm lại', flush=True)
    print('✗ Lỗi 2: chạy python -X utf8 scripts/xuat_ban_do.py --bo a lại', flush=True)
    print('Traceback (most recent call last):', flush=True)
    print('PermissionError: [Errno 13] không ghi được file', flush=True)
    sys.exit(2)
if kb == 'treo':
    con = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(300)'])
    Path(os.environ['KC_PID']).write_text(f'{con.pid} {os.getpid()}', encoding='utf-8')
    for i in range(600):
        print(f'treo {i}', flush=True)
        time.sleep(0.5)
print('✅ xong', flush=True)
'''

VIEC_BAN_DO = {'id': 41, 'loai': 'doc_ban_do', 'lan_nhan': 1, 'tham_so': {'bo': 'bo_a'}, 'nguoi_tao_id': 3}
MAT_VIEC = {'ma': 'mat_viec', 'loi': 'Việc đã bị hủy'}

# tên: (kịch bản script, luật trả lời [(hậu tố đường, các lần hay None, mã, thân | 'dong' = đóng kết nối)], tham số việc đổi tên hay None)
KICH_BAN = {
    'ok': ('ok', [], None),
    'dai': ('dai', [], None),
    'loi': ('loi', [], None),
    'may_chu_cu_404': ('ok', [('/nhat-ky', None, 404, {'detail': 'Not Found'})], None),
    'thu_lai_502_503': ('ok', [('/viec/nhan', [1], 502, 'x'), ('/tep-xong', [1, 2], 503, {'loi': 'bận'})], None),
    'xong_500': ('ok', [('/tep-xong', None, 500, {'loi': 'Lỗi máy chủ giả'})], None),
    'xong_409': ('ok', [('/tep-xong', None, 409, MAT_VIEC)], None),
    'mat_ket_noi': ('ok', [('/tep-xong', None, 0, 'dong')], None),
    'treo_huy': ('treo', [('/nhat-ky', None, 409, MAT_VIEC)], None),
    'goi_422': ('ok', [('/goi', None, 422, {'loi': 'Không phải lượt nhận này'})], None),
    'toi_401': ('ok', [('/api/v1/toi', None, 401, {'loi': 'Khóa không hợp lệ'})], None),
    'nhan_500': ('ok', [('/viec/nhan', None, 500, {'loi': 'hỏng'})], None),
    'dt_khac_chu': ('ok', [], ({'may_tho': 7, 'goc': '', 'thu_muc': '', 'duong_dan': '<KHAI>'}, 4)),
    'dt_khac_may': ('ok', [], ({'may_tho': 8, 'goc': '', 'thu_muc': '', 'duong_dan': '<KHAI>'}, 3)),
    'dt_tuong_doi': ('ok', [], ({'may_tho': 7, 'goc': '', 'thu_muc': '', 'duong_dan': 'Lô 1'}, 3)),
    'dt_khong_co': ('ok', [], ({'may_tho': 7, 'goc': '', 'thu_muc': '', 'duong_dan': '<KHAI>/không có'}, 3)),
    'dt_chua_khai': ('ok', [], ({'may_tho': 7, 'goc': 'Khác', 'thu_muc': ''}, 3)),
    'dt_ra_ngoai': ('ok', [], ({'may_tho': 7, 'goc': 'Bá Nin quét', 'thu_muc': '../Bá Nin quét 2'}, 3)),
    'dt_ra_ngoai_tuyet_doi': ('ok', [], ({'may_tho': 7, 'goc': 'Bá Nin quét', 'thu_muc': '<KHAI2>'}, 3)),
    'dt_con_khong_co': ('ok', [], ({'may_tho': 7, 'goc': 'Bá Nin quét', 'thu_muc': 'Lô 9'}, 3)),
    # /toi thiếu id: bản Python dừng (KeyError) — bản Rust không được chạy với chủ rỗng rồi nhận việc thư mục bất kỳ
    'toi_thieu_id': ('ok', [('/api/v1/toi', None, 200, {'thiet_bi': {'ten': 'X'}, 'nguoi': {}})],
                     ({'goc': '', 'thu_muc': '', 'duong_dan': '<KHAI>'}, None)),
}


# Gói _tho.json độc: tên → (khóa đổi so với gói lành, lý do từ chối) — máy thợ báo lỗi kèm lý do, không thử lại
GOI_DOC = {
    'goi_script_la': ({'script': '1_process_land_data.py'}, 'gói vùng tạm gọi chương trình lạ: 1_process_land_data.py'),
    'goi_script_ra_ngoai': ({'script': '../scripts/xuat_ban_do.py'}, 'gói vùng tạm gọi chương trình lạ: ../scripts/xuat_ban_do.py'),
    'goi_co_la': ({'doi_so': ['--out', '{dia_ban}/x']}, 'gói vùng tạm có tham số lạ: --out'),
    'goi_doi_so_tuyet_doi': ({'doi_so': ['--dgn', 'C:\\x.dgn']}, 'gói vùng tạm có tham số lạ: C:\\x.dgn'),
    'goi_doi_so_ra_ngoai': ({'doi_so': ['--dgn', '{dia_ban}/../../x.dgn']}, 'gói vùng tạm có đường dẫn lạ: ../../x.dgn'),
    'goi_thu_muc_ra_ngoai': ({'thu_muc_dia_ban': 'data/../../ngoài'}, 'gói vùng tạm có đường dẫn lạ: data/../../ngoài'),
    'goi_day_ra_ngoai': ({'day': ['ket_qua', '../..']}, 'gói vùng tạm có đường dẫn lạ: ../..'),
    'goi_day_tuyet_doi': ({'day': ['/Users']}, 'gói vùng tạm có đường dẫn lạ: /Users'),
    'goi_tep_tuyet_doi': ({'tep': [{'duong': 'C:/ngoài/a.dgn', 'sha256': 'ab' * 32, 'co': 1}]},
                          'gói vùng tạm có đường dẫn lạ: C:/ngoài/a.dgn'),
    'goi_tep_ra_ngoai': ({'tep': [{'duong': 'data/../../a.dgn', 'sha256': 'ab' * 32, 'co': 1}]},
                         'gói vùng tạm có đường dẫn lạ: data/../../a.dgn'),
    'goi_sha_la': ({'tep': [{'duong': 'data/a.dgn', 'sha256': '..\\..\\x', 'co': 1}]}, 'gói vùng tạm có sha256 lạ'),
    'goi_dia_ban_ra_ngoai': ({'ma_dia_ban': '../../x'}, 'gói vùng tạm có đường dẫn lạ: ../../x'),
    # thành phần Win32 đổi nghĩa (chỉ chấm / khoảng trắng, kết thúc bằng khoảng trắng), tên thiết bị Windows, sai kiểu, mục ZIP lạ
    'goi_cach_sau_hai_cham': ({'thu_muc_dia_ban': '.. /.. /ngoài'}, 'gói vùng tạm có đường dẫn lạ: .. /.. /ngoài'),
    'goi_cach_truoc_hai_cham': ({'day': [' ../x']}, 'gói vùng tạm có đường dẫn lạ:  ../x'),
    'goi_toan_cach': ({'day': ['   ']}, 'gói vùng tạm có đường dẫn lạ:    '),
    'goi_ten_thiet_bi': ({'tep': [{'duong': 'data/nul.txt', 'sha256': 'ab' * 32, 'co': 1}]}, 'gói vùng tạm có đường dẫn lạ: data/nul.txt'),
    'goi_day_khong_mang': ({'day': 'ket_qua'}, 'gói vùng tạm có tham số lạ: day'),
    'goi_doi_so_khong_mang': ({'doi_so': '--bo'}, 'gói vùng tạm có tham số lạ: doi_so'),
    'goi_zip_nul': ({}, 'gói vùng tạm có đường dẫn lạ: data/NUL', ['data/NUL']),
}
# bản Python: `python -m trung_tam.tho` với gốc dự án giả (chỉ đổi hằng PROJECT_ROOT, không thay hàm nào)
CHAY_PY = 'import sys; from pathlib import Path; from trung_tam import tho; tho.PROJECT_ROOT = Path(sys.argv[1]); sys.exit(tho.main(sys.argv[2:]))'


@pytest.fixture(scope='module')
def nhi_phan():
    p = os.environ.get(BIEN, '')
    if not p or not Path(p).is_file():
        pytest.skip(f'chưa có nhị phân banin-tho ({BIEN}=<đường dẫn>, cargo build -p tho --release)')
    return p


class MayChuGia:
    """Máy chủ giả: /toi, /tho/thong-tin, /viec/nhan (việc ở lần trả lời được đầu tiên, sau đó hàng đợi trống), gói vùng tạm, kho tệp;
    `luat` đè câu trả lời theo hậu tố đường + lần gọi."""

    def __init__(self, tho, viec, luat, muc_zip=()):
        self.vet, khoa, dem, da_giao = [], threading.Lock(), {}, []
        ms = self

        class Xu(BaseHTTPRequestHandler):
            protocol_version = 'HTTP/1.1'

            def log_message(self, *_):
                pass

            def _tra(self, ma, b, kieu='application/json'):
                self.send_response(ma)
                self.send_header('Content-Type', kieu)
                self.send_header('Content-Length', str(len(b)))
                self.end_headers()
                self.wfile.write(b)

            def _lam(self):
                n = int(self.headers.get('Content-Length') or 0)
                than = self.rfile.read(n) if n else b''
                try:
                    j = json.loads(than) if than else None
                except ValueError:
                    j = {'byte': hashlib.sha256(than).hexdigest()}
                p = self.path.split('?')[0]
                with khoa:
                    dem[p] = lan = dem.get(p, 0) + 1
                    ms.vet.append({'pt': self.command, 'duong': self.path, 'than': j, 'lap': self.headers.get('Idempotency-Key'),
                                   'auth': self.headers.get('Authorization')})
                for hau_to, cac_lan, ma, tra in luat:
                    if p.endswith(hau_to) and (cac_lan is None or lan in cac_lan):
                        if tra == 'dong':
                            self.close_connection = True
                            self.connection.close()
                            return
                        return self._tra(ma, (json.dumps(tra, ensure_ascii=False) if not isinstance(tra, str) else tra).encode())
                tra = {}
                if p == '/api/v1/toi':
                    tra = {'thiet_bi': {'id': 7, 'ten': 'Máy thợ thử'}, 'nguoi': {'id': 3}}
                elif p == '/api/v1/viec/nhan':
                    with khoa:
                        tra = {'viec': None if da_giao else viec}
                        da_giao.append(1)
                elif p.endswith('/goi'):
                    b = io.BytesIO()
                    with zipfile.ZipFile(b, 'w') as z:
                        z.writestr('_tho.json', json.dumps(tho, ensure_ascii=False))
                        for muc in muc_zip:
                            z.writestr(muc, 'x')
                    return self._tra(200, b.getvalue(), 'application/zip')
                elif p == '/api/v1/nhap/tep/thieu':
                    tra = {'thieu': (j or {}).get('sha256', [])}
                self._tra(200, json.dumps(tra, ensure_ascii=False).encode())
            do_GET = do_POST = do_PUT = do_DELETE = _lam

        self.sv = ThreadingHTTPServer(('127.0.0.1', 0), Xu)
        threading.Thread(target=self.sv.serve_forever, daemon=True).start()
        self.url = f'http://127.0.0.1:{self.sv.server_address[1]}'

    def dong(self):
        self.sv.shutdown()
        self.sv.server_close()


def _song(pid):
    r = subprocess.run(['tasklist', '/FI', f'PID eq {pid}', '/NH'], capture_output=True, text=True, errors='replace')
    return str(pid) in r.stdout


def _chay(ban, nhi_phan, tmp, ten):
    kb, luat, dt = KICH_BAN.get(ten) or ('ok', [], None)
    d = tmp / ban
    d.mkdir()
    goc_gia = tmp / 'gốc giả'                           # gốc dự án giả: scripts/xuat_ban_do.py là script giả
    (goc_gia / 'scripts').mkdir(parents=True, exist_ok=True)
    (goc_gia / 'scripts' / 'xuat_ban_do.py').write_text(SCRIPT_GIA, encoding='utf-8')
    khai = tmp / 'Bá Nin quét'
    (khai / 'Lô 1').mkdir(parents=True, exist_ok=True)
    (tmp / 'Bá Nin quét 2').mkdir(exist_ok=True)
    tho_ = {'viec_id': 41, 'tham_so': {'bo': 'bo_a'}, 'ma_dia_ban': 'tinh_t/xa_p', 'dia_ban_id': 5, 'script': 'xuat_ban_do.py',
            'doi_so': ['--bo', 'bo_a', '--dgn', '{dia_ban}/dau_vao/a.dgn'], 'thu_muc_dia_ban': 'data/Bá Nin/xã A', 'tep': [],
            'truoc': {'ket_qua/tờ A/81.json': 'cu'}, 'day': ['ket_qua'], 'bo_qua': ['*/raw/*'], **GOI_DOC.get(ten, ({},))[0]}
    viec, argv = VIEC_BAN_DO, ['--loai', 'doc_ban_do']
    if dt:
        ts = {k: v.replace('<KHAI2>', str(tmp / 'Bá Nin quét 2')).replace('<KHAI>', str(khai)) if isinstance(v, str) else v
              for k, v in dt[0].items()}
        viec = {'id': 42, 'loai': 'doi_ten_doc', 'lan_nhan': 2, 'tham_so': ts, 'nguoi_tao_id': dt[1]}
        argv = ['--loai', 'doi_ten_doi', '--thu-muc-doi-ten', str(khai)]
    goi_doc = GOI_DOC.get(ten, ())
    ms = MayChuGia(tho_, viec, luat, goi_doc[2] if len(goi_doc) > 2 else ())      # phần tử thứ ba: mục thêm vào gói ZIP
    tam = tmp / 'Bá Nin tạm' / ban
    tam.mkdir(parents=True)
    env = {**os.environ, 'LOCALAPPDATA': str(d / 'may'), 'TRUNG_TAM_KHOA_THO': 'khoa-thu', 'KC_KB': kb, 'KC_PID': str(d / 'pid.txt'),
           'TEMP': str(tam), 'TMP': str(tam), 'PYTHONIOENCODING': 'utf-8'}
    env.pop('BANIN_LENH_RUST', None)                    # xuat_ban_do.py ở đây là script giả: không chuyển sang lệnh `banin`
    argv = ['chay', '--may-chu', ms.url, *argv, '--mot-lan']
    if ban == 'py':
        lenh = [sys.executable, '-X', 'utf8', '-c', CHAY_PY, str(goc_gia), *argv]
    else:
        lenh = [nhi_phan, *argv]
        env.update(BANIN_GOC=str(goc_gia), BANIN_PYTHON=sys.executable)
    try:
        r = subprocess.run(lenh, cwd=ROOT, env=env, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=240)
        ma, loi = r.returncode, r.stderr
    except subprocess.TimeoutExpired:                   # máy thợ treo (vd. không dừng được script): vẫn dọn tiến trình script bên dưới
        ma, loi = 'het_gio', ''
    finally:
        ms.dong()
    con_song = []
    if (d / 'pid.txt').is_file():
        time.sleep(1)
        for p in (d / 'pid.txt').read_text(encoding='utf-8').split():
            if _song(p):
                con_song.append(p)
                subprocess.run(['taskkill', '/T', '/F', '/PID', p], capture_output=True)
    return {'ma': ma, 'loi': loi, 'vet': ms.vet, 'con_song': con_song, 'tam_sot': list(tam.iterdir())}


def _bo_bien(j):
    if isinstance(j, dict):
        return {k: 0 if k == 'giay' else _bo_bien(v) for k, v in j.items()}
    if isinstance(j, list):
        return [_bo_bien(x) for x in j]
    return j


def chuan(vet):
    """Yêu cầu trừ gia hạn / lô nhật ký (lúc gửi tùy giờ): (phương thức, đường, thân, có Idempotency-Key)."""
    return [(x['pt'], x['duong'], _bo_bien(x['than']), bool(x['lap'])) for x in vet if not LEASE.search(x['duong'].split('?')[0])]


def nhat_ky(vet):
    dong = {}
    for x in vet:
        if x['duong'].endswith('/nhat-ky'):
            for i, d in enumerate(x['than']['dong']):
                dong[x['than']['dau'] + i] = d
    return [dong[k] for k in sorted(dong)]


@pytest.mark.parametrize('ten', [*KICH_BAN, *GOI_DOC])
def test_python_rust_cung_yeu_cau_qua_may_chu_gia(ten, nhi_phan, tmp_path):
    py, rs = (_chay(b, nhi_phan, tmp_path, ten) for b in ('py', 'rs'))
    assert py['ma'] == rs['ma'], (py['loi'][-2000:], rs['loi'][-2000:])
    assert chuan(py['vet']) == chuan(rs['vet'])
    # treo_huy: lô đầu bị 409, số dòng kịp in tùy giờ khởi động. loi: script thoát ngay, lô nhật ký kịp gửi trước lúc báo lỗi hay không
    # tùy giờ (nhịp lô 5 giây) — chỉ so khi bản Python cũng đã gửi
    if ten != 'treo_huy' and not (ten == 'loi' and not nhat_ky(py['vet'])):
        assert nhat_ky(py['vet']) == nhat_ky(rs['vet'])
    for kq in (py, rs):
        assert not kq['con_song'], f'tiến trình của script còn chạy: {kq["con_song"]}'
        assert not kq['tam_sot'], kq['tam_sot']
        for a, b in zip(kq['vet'], kq['vet'][1:]):      # thử lại liền nhau cùng đường: cùng Idempotency-Key
            if a['duong'] == b['duong'] and a['lap'] and b['lap']:
                assert a['lap'] == b['lap'], a['duong']
        assert all(x['auth'] == 'Bearer khoa-thu' for x in kq['vet'])
    duong = [x[1] for x in chuan(rs['vet'])]
    if ten == 'thu_lai_502_503':
        assert duong.count('/api/v1/viec/nhan') == 3 and duong.count('/api/v1/tho/viec/41/tep-xong') == 3
    if ten in ('xong_409', 'treo_huy'):                 # mất việc: không gửi gì thêm cho việc đó
        assert duong[-1] == '/api/v1/viec/nhan' and not any('/41/loi' in d for d in duong)
    if ten == 'loi':                                    # dong_loi: 3 dòng lỗi cuối (dòng Traceback bỏ), cùng câu với bản Python
        dong_loi = next(x for x in rs['vet'] if x['duong'].endswith('/41/loi'))['than']['ket_qua']['dong_loi']
        assert len(dong_loi) == 2 and dong_loi[0].startswith('✗ Lỗi 2: nhờ quản trị xử lý') and dong_loi[1] == 'không ghi được file'
    if ten == 'toi_thieu_id':
        assert rs['ma'] == 1 and duong == ['/api/v1/toi']
    if ten in GOI_DOC:                                  # từ chối: tải gói rồi báo lỗi không thử lại — không kéo tệp, script không chạy
        assert [d.split('?')[0] for d in duong[-3:]] == ['/api/v1/tho/viec/41/goi', '/api/v1/viec/41/loi', '/api/v1/viec/nhan']
        than = next(x for x in rs['vet'] if x['duong'].endswith('/41/loi'))['than']
        assert than['thu_lai'] is False and than['ket_qua'] is None and than['loi'] == (
            f'Máy thợ từ chối việc này ({GOI_DOC[ten][1]}) — cập nhật máy thợ cho khớp máy chủ; vẫn lỗi thì báo quản trị viên.')
        assert nhat_ky(rs['vet']) == [] and not list(tmp_path.rglob('ngoài')) and not Path('C:/ngoài').exists()
    if ten == 'ok':
        tep = next(x for x in rs['vet'] if x['duong'].endswith('/tep-xong'))['than']['tep']
        assert [(unicodedata.normalize('NFC', t['duong']), t['truoc']) for t in tep] == [
            ('ket_qua/tờ A/81.json', 'cu'), ('ket_qua/tờ A/Thửa ghi chú.json', None)]          # bỏ raw/, *.tmp, ~$…
        assert 'Bá Nin tạm' not in json.dumps(rs['vet'], ensure_ascii=False)


def test_so_trang_pdfium_tien_trinh_con_bang_python(nhi_phan, tmp_path):
    """PDF mà lopdf không chắc (mã hóa, hỏng): bản Rust đếm trang bằng pdfium trong tiến trình con (`banin-tho __so-trang-pdf`) — cùng
    số với `images.page_count` của bản Python (pypdfium2; không mở được → 0)."""
    import pypdf
    sys.path[:0] = [str(ROOT / 'ui'), str(ROOT / 'scripts')]
    from core import images

    def pdf(ten, mat_khau=None, cat=None):
        w = pypdf.PdfWriter()
        for _ in range(3):
            w.add_blank_page(100, 100)
        if mat_khau is not None:
            w.encrypt(user_password=mat_khau, owner_password='chu')
        b = io.BytesIO()
        w.write(b)
        f = tmp_path / ten
        f.write_bytes(b.getvalue()[:cat] if cat else b.getvalue())
        return f

    cac = [pdf('ma_hoa_rong.pdf', ''), pdf('ma_hoa_co_mat_khau.pdf', 'x'), pdf('cut.pdf', cat=-40), pdf('thuong.pdf')]
    (tmp_path / 'rac.pdf').write_bytes(b'khong phai pdf')
    cac.append(tmp_path / 'rac.pdf')
    for f in cac:
        r = subprocess.run([nhi_phan, '__so-trang-pdf', str(ROOT), str(f)], capture_output=True, text=True, timeout=60,
                           env={**os.environ, 'BANIN_PYTHON': sys.executable})  # venv CI nằm ngoài PATH/.venv: chỉ rõ Python có pypdfium2_raw
        assert r.returncode == 0 and int(r.stdout) == images.page_count(f), f.name
    assert images.page_count(cac[0]) == 3                 # có ít nhất một PDF đi đường pdfium thật (lopdf: mã hóa → không chắc)


def _hang_rust(ten, tep):
    m = re.search(rf'\b{ten}\s*:\s*[a-z0-9]+\s*=\s*([0-9_.]+)', (RUST_THO / tep).read_text(encoding='utf-8'))
    assert m, ten
    return float(m[1].replace('_', ''))


def test_hang_so_rust_bang_python():
    """Thời gian thuê / gia hạn, nhịp và trần lô nhật ký, mã thoát đổi mã của bản Rust = trung_tam/tho.py."""
    from trung_tam import tho
    assert _hang_rust('GIAY_THUE', 'may_chu.rs') == tho.LEASE_SECONDS
    assert _hang_rust('NGHI_GIA_HAN', 'giu_viec.rs') == tho.PAUSE_EXTEND_LEASE
    assert _hang_rust('NHIP_NHAT_KY', 'giu_viec.rs') == tho.INTERVAL_LOG
    assert _hang_rust('TRAN_LO_NHAT_KY', 'giu_viec.rs') == tho.CAP_BATCH_LOG
    assert _hang_rust('TRAN_KY_TU_DONG', 'giu_viec.rs') == tho.CAP_SIGN_AUTOMATIC
    assert _hang_rust('GIU_NHAT_KY', 'viec.rs') == tho.KEEP_LOG
    assert _hang_rust('TRAN_WORKERS', 'viec.rs') == tho.CAP_WORKERS
    assert _hang_rust('MA_THOAT_DOI_MA', 'vong.rs') == tho.CODE_EXIT_CHANGE_CODE
