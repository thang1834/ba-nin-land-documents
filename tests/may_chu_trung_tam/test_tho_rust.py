"""Máy thợ bản Rust (`banin-tho`, rust/crates/tho) so với bản Python (trung_tam/tho.py) trên cùng kịch bản, máy chủ thử chạy thật
(cổng HTTP cục bộ, CSDL thử): một máy chủ chen giữa ghi mọi yêu cầu của máy thợ; script của việc thay bằng một file giả (BANIN_THO_THAY_LENH
— bản Python thay chay_script) ghi đúng thứ script thật ghi. So: thứ tự yêu cầu, đường, thân, mã trả lời (bỏ gia hạn: lúc gửi tùy giờ),
dòng nhật ký trực tiếp gửi lên, dòng lệnh của script, mã thoát, kết quả trên máy chủ. Riêng bản Rust: dang-ky / cai-tu-chay / go-tu-chay
(tên mục Credential Manager và tác vụ thử khác tên thật, xóa sau test), thoát mã 3 khi mã nguồn đổi, khóa một bản chung với bản Python.

Cần nhị phân: BANIN_THO_RUST=<đường dẫn banin-tho.exe> (`cargo build -p tho --release`); không có thì bỏ qua."""

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import httpx
import pytest
from sqlalchemy import select

from trung_tam import day_len, tho
from trung_tam import ho_so_quet as HQ
from trung_tam import mo_hinh as M
from trung_tam import ra_soat as RS

from . import http_that
from .test_ban_do import _thua
from .test_day_len import MA_DB, PHIEN_MAY, _gui, goc, kho  # noqa: F401 — fixture dùng chung
from .test_ho_so import _pdf

pytestmark = pytest.mark.nhieu_ket_noi

ROOT = Path(__file__).resolve().parents[2]
BIEN = 'BANIN_THO_RUST'
LEASE = re.compile(r'/(gia-han|nhat-ky)$')
NHIP_HO_SO = re.compile(r'OCR hồ sơ \d+/\d+$')   # nhịp theo từng hồ sơ: có hay không tùy máy chậm / nhanh so với chu kỳ gia hạn

# Script giả của việc: chạy thay Bước 4 / xuat_ban_do.py / trung_tam.tho_doi_ten (cwd = gốc dự án, như script thật). Kịch bản ở
# BANIN_THO_KICH_BAN; dòng lệnh nhận được ghi nối vào BANIN_THO_GHI_LENH.
SCRIPT_GIA = r'''
import base64, json, os, shutil, subprocess, sys, time
from pathlib import Path
sys.path[:0] = [os.getcwd(), os.path.join(os.getcwd(), 'scripts')]
kb, lenh = os.environ['BANIN_THO_KICH_BAN'], sys.argv[1:]
goc = os.environ.get('GTDD_DATA_ROOT')
with open(os.environ['BANIN_THO_GHI_LENH'], 'a', encoding='utf-8') as f:
    f.write(json.dumps([a.replace(goc, '<goc>') if goc else a for a in lenh], ensure_ascii=False) + '\n')
if kb == 'ocr':
    from trung_tam import so_sach as SS, ra_soat as RS
    cfg, _, _ = SS.loi()
    _, review = RS.loi()
    goc = Path(goc)
    tho_ = json.loads((goc / '_tho.json').read_text(encoding='utf-8'))
    nguon = goc / tho_['thu_muc_nguon']
    dot = cfg.thu_muc_dot(tho_['ma_phien'], dot_dir=cfg.duong_dan(goc, tho_['ma_dia_ban'])['DOT_DIR'])['DOT']
    (nguon / 'HS2').mkdir()
    shutil.move(nguon / 'HS2-GCN.pdf', nguon / 'HS2' / 'HS2-GCN.pdf')
    (dot / 'ho_so' / 'HS2').mkdir()
    shutil.copyfile(nguon / 'HS2' / 'HS2-GCN.pdf', dot / 'ho_so' / 'HS2' / 'HS2-GCN.pdf')
    (dot / 'ho_so' / 'HS2' / 'HS2.json').write_text(json.dumps({'ma_ho_so': 'HS2', 'documents': [], 'rows': [{'_id': 'HS2#1'}]}),
                                                     encoding='utf-8')
    moi = {c: '' for c, _ in review.DATA_COLUMNS}
    moi.update({'_id': 'HS2#1', '_ma_ho_so': 'HS2', 'H': 'LÊ VĂN GIẢ', '_file_gcn': 'HS2-GCN.pdf', '_phan_loai': 'Thiếu', '_issues': [],
                '_fields_src': {}})
    review.noi_review(dot / 'ra_soat.xlsx', [moi], [], {'HS2': (1, 0)})
    review.update_review(dot / 'ra_soat.xlsx', {'HS1#2': {'_trang_thai': review.STATUS_LOAI, '_ghi_chu': 'Đã OCR lại lúc 20:00'}})
    (dot / 'tong_ket.json').write_text(json.dumps({'ho_so': 2}), encoding='utf-8')
    print('   • [1/1] HS2: 1 trang', flush=True)
    print(f'   • [1/1] HS2 xong ({goc})\r\n✅ HOÀN THÀNH')
elif kb == 'ocr_loi':
    print(f'   • kiểm {goc}')
    print('✗ Máy này không gọi được model OCR (9router) — OCR chỉ chạy ở máy có 9router')
    sys.exit(1)
elif kb == 'mat':
    con = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(300)'])
    Path(os.environ['BANIN_THO_DAU']).write_text(str(con.pid), encoding='utf-8')
    for i in range(600):
        print(f'dòng {i}', flush=True)
        time.sleep(0.2)
elif kb == 'ban_do':
    thu_muc = Path(lenh[lenh.index('--dgn') + 1]).parents[3]
    out = thu_muc / 'ban_do' / 'bo_a'
    (out / 'raw').mkdir(parents=True)
    (out / 'raw' / '81.raw.json').write_text('{}', encoding='utf-8')
    (out / 'microstation_1.pid').write_text('1', encoding='utf-8')
    shutil.copyfile(os.environ['BANIN_THO_TO'], out / '81.json')
    print('xong')
elif kb == 'ban_do_loi':
    print(f'   • mở {goc}')
    print('✗ Không mở được MicroStation — kiểm bản cài trên máy thợ')
    print('Traceback (most recent call last):')
    print('RuntimeError: COM')
    sys.exit(2)
elif kb == 'doi_ten':
    ra = lenh[lenh.index('--ra') + 1]
    print('   • [1/1] 061.pdf', flush=True)
    anh = base64.b64encode(b'\xff\xd8anh-ma\xff\xd9').decode()
    Path(ra).write_text(json.dumps({'ke_hoach': [{'ten': '061.pdf', 'khoa': '061.pdf', 'ma': 'CI 540241', 'tinh_trang': 'chac', 'doi': True,
                                                  'anh': anh}], 'nhat_ky': 'nhat_ky_doc_ma.xlsx', 'llm_hong': 0}), encoding='utf-8')
    print(f'đọc {lenh[lenh.index("--thu-muc") + 1]}')
'''


@pytest.fixture
def nhi_phan():
    p = os.environ.get(BIEN, '')
    if not p or not Path(p).is_file():
        pytest.skip(f'chưa có nhị phân banin-tho ({BIEN}=<đường dẫn>, cargo build -p tho --release)')
    return p


class Ghi:
    """Máy chủ HTTP chen giữa máy thợ và máy chủ thử: chuyển nguyên yêu cầu, ghi (phương thức, đường, thân, mã trả lời, có
    Idempotency-Key không)."""

    def __init__(self, dich):
        self.vet = []
        khoa = threading.Lock()
        ghi = self

        class Xu(BaseHTTPRequestHandler):
            protocol_version = 'HTTP/1.1'

            def log_message(self, *_):
                pass

            def _lam(self):
                n = int(self.headers.get('Content-Length') or 0)
                than = self.rfile.read(n) if n else b''
                hd = {k: v for k, v in self.headers.items() if k.lower() in ('authorization', 'idempotency-key', 'content-type')}
                with httpx.Client(base_url=dich, timeout=300) as kh:
                    r = kh.request(self.command, self.path, content=than, headers=hd)
                try:
                    j = json.loads(than) if than else None
                except ValueError:
                    j = {'byte': hashlib.sha256(than).hexdigest()}
                with khoa:
                    ghi.vet.append({'pt': self.command, 'duong': self.path, 'than': j, 'ma': r.status_code,
                                    'lap': any(k.lower() == 'idempotency-key' for k in hd)})
                self.send_response(r.status_code)
                self.send_header('Content-Type', r.headers.get('content-type', 'application/octet-stream'))
                self.send_header('Content-Length', str(len(r.content)))
                self.end_headers()
                self.wfile.write(r.content)
            do_GET = do_POST = do_PUT = do_DELETE = _lam

        self.sv = ThreadingHTTPServer(('127.0.0.1', 0), Xu)
        threading.Thread(target=self.sv.serve_forever, daemon=True).start()
        self.url = f'http://127.0.0.1:{self.sv.server_address[1]}'

    def dong(self):
        self.sv.shutdown()
        self.sv.server_close()


def _bo_bien(j):
    """Thân yêu cầu bỏ phần đổi theo giờ / lượt (giây chạy) và kết quả dò 9router thật của máy (may.llm — lượt Python và lượt Rust dò
    ở hai lúc khác nhau, 9router có thể vừa bật / tắt; chỉ so khóa)."""
    if isinstance(j, dict):
        return {k: (0 if k == 'giay' else sorted(v) if k == 'llm' and isinstance(v, dict) else _bo_bien(v)) for k, v in j.items()}
    if isinstance(j, list):
        return [_bo_bien(x) for x in j]
    return j


def chuan(vet):
    """Vết yêu cầu để so: bỏ gia hạn / lô nhật ký (lúc gửi tùy giờ), số id trong đường → <id>."""
    return [(x['pt'], re.sub(r'/\d+(?=/|$|\?)', '/<id>', x['duong']), _bo_bien(x['than']), x['ma'], x['lap'])
            for x in vet if not LEASE.search(x['duong'].split('?')[0])]


def nhip_chinh(nhip):
    """Chuỗi nhịp tiến độ (tiến độ %, câu) độc lập thời điểm: bỏ nhịp 'OCR hồ sơ i/n' (chỉ phát nếu một chu kỳ gia hạn rơi vào giữa hai
    hồ sơ) và gộp nhịp trùng liên tiếp (gia hạn lặp lại cùng mốc). Còn lại là các mốc chính theo thứ tự."""
    ra = []
    for t, c in nhip:
        if NHIP_HO_SO.fullmatch(c) or (ra and ra[-1] == (t, c)):
            continue
        ra.append((t, c))
    return ra


def nhip_tien_do(vet):
    return [(x['than']['tien_do'], x['than']['thong_bao']) for x in vet if LEASE.search(x['duong'].split('?')[0])]


def kiem_nhip(vet, mong):
    """Chuỗi nhịp thô không giảm, nhịp đầu / cuối = mốc đầu / cuối; chuỗi mốc chính khớp đúng danh sách mong."""
    nhip = nhip_tien_do(vet)
    td = [t for t, _ in nhip]
    assert td == sorted(td), nhip
    chinh = nhip_chinh(nhip)
    assert chinh[0] == mong[0] and chinh[-1] == mong[-1], nhip
    assert chinh == mong, nhip


def dong_nhat_ky(vet):
    """Dòng nhật ký trực tiếp đã gửi (các lô POST …/nhat-ky ghép theo số dòng)."""
    dong = {}
    for x in vet:
        if x['duong'].endswith('/nhat-ky') and x['ma'] == 200:
            for i, d in enumerate(x['than']['dong']):
                dong[x['than']['dau'] + i] = d
    return [dong[k] for k in sorted(dong)]


class Moi:
    """Môi trường chung của một lượt máy thợ: thư mục máy (%LOCALAPPDATA%), script giả, nơi ghi dòng lệnh."""

    def __init__(self, tmp, ten, kich_ban, khoa):
        self.thu_muc = tmp / ten
        self.thu_muc.mkdir()
        self.script = tmp / 'script_gia.py'
        self.script.write_text(SCRIPT_GIA, encoding='utf-8')
        self.lenh = self.thu_muc / 'lenh.jsonl'
        self.bien = {'LOCALAPPDATA': str(self.thu_muc), 'TRUNG_TAM_KHOA_THO': khoa, 'BANIN_THO_KICH_BAN': kich_ban,
                     'BANIN_THO_GHI_LENH': str(self.lenh), 'BANIN_THO_DAU': str(self.thu_muc / 'dau.txt'), 'BANIN_THO_TO': str(tmp / 'to.json')}

    def cac_lenh(self):
        return [json.loads(d) for d in self.lenh.read_text(encoding='utf-8').splitlines()] if self.lenh.is_file() else []


def chay_python(moi, argv):
    """`python -m trung_tam.tho chay …` trong tiến trình test, script của việc thay bằng script giả → mã thoát."""
    with pytest.MonkeyPatch.context() as mp:
        for k, v in moi.bien.items():
            mp.setenv(k, v)
        mp.setattr(tho, 'THU_MUC_DOI_TEN', {})
        mp.setattr(tho, 'CHU', {})
        mp.setattr(tho, '_DEM_9ROUTER', {'luc': None, 'kq': None})
        goc_chay = tho.chay_script
        mp.setattr(tho, 'chay_script', lambda lenh, *a, **kw: goc_chay([str(moi.script), *lenh], *a, **kw))
        return tho.main(['chay', *argv])


def chay_rust(nhi_phan, moi, argv, them=None, timeout=300):
    bien = {**os.environ, **moi.bien, 'BANIN_THO_THAY_LENH': str(moi.script), 'BANIN_PYTHON': sys.executable, 'BANIN_GOC': str(ROOT),
            'PYTHONIOENCODING': 'utf-8', **(them or {})}
    return subprocess.run([nhi_phan, 'chay', *argv], env=bien, cwd=ROOT, capture_output=True, text=True, encoding='utf-8',
                          errors='replace', timeout=timeout)


def _don(phien, engine_thu, url_thu, kho):
    """Về CSDL thử trống + kho tệp trống để lượt sau bắt đầu đúng như lượt trước."""
    phien.rollback()
    phien.expunge_all()
    http_that.don_bang(engine_thu, http_that.kiem_csdl_thu(url_thu))
    shutil.rmtree(kho.goc, ignore_errors=True)
    kho.goc.mkdir(parents=True)


def _admin(vao):
    return vao('admin@gmail.com', 'admin')


def _khoa_tho(may_khach, admin):
    r = may_khach.post('/api/v1/quan-tri/may-tho', json={'ten': 'Máy thợ thử'}, headers=admin)
    assert r.status_code == 200, r.text
    return r.json()['khoa'], r.json()['thiet_bi']['id']


def _day_nguon(may_khach, admin, goc, tep):
    """Như test_may_tho._day_nguon, nhưng PDF đã có thì giữ (lượt sau cùng sha256 với lượt trước)."""
    gui = _gui(may_khach, admin)
    assert day_len.day(gui, goc, MA_DB, [PHIEN_MAY], in_ra=lambda *_: None) == []
    nguon = goc / 'data' / 'tinh_t' / 'xa_p' / 'dau_vao' / 'ho_so_quet' / 'Thôn A'
    for d, (n, mau) in tep.items():
        if not (nguon / d).is_file():
            _pdf(nguon / d, n, mau=mau)
    db_id = next(d['id'] for d in may_khach.get('/api/v1/dia-ban', headers=admin).json() if d['ma'] == MA_DB)
    assert day_len.day_ho_so_quet(gui, db_id, goc, MA_DB, ['Thôn A'], in_ra=lambda *_: None) == []
    return db_id


def _ocr_cho(vao, may_khach, goc, kich_ban_tep):
    admin = _admin(vao)
    db_id = _day_nguon(may_khach, admin, goc, kich_ban_tep)
    khoa, tb_id = _khoa_tho(may_khach, admin)
    r = may_khach.post(f'/api/v1/dia-ban/{db_id}/ocr', json={'don_vi': 'Thôn A'}, headers=admin)
    assert r.status_code == 201, r.text
    return admin, khoa, r.json(), db_id


@pytest.fixture
def may_chu_that(app_thu, dia_chi):
    may, cong = dia_chi(app_thu)
    return f'http://{may}:{cong}'


def _hai_ban(nhi_phan, tmp_path, phien, engine_thu, url_thu, kho, may_chu, chuan_bi, kich_ban, argv, kiem):
    """Cùng kịch bản cho bản Python rồi bản Rust (CSDL + kho tệp dọn giữa hai lượt) → [(mã thoát, vết, dòng lệnh)]; `kiem(viec)` kiểm
    kết quả trên máy chủ sau mỗi lượt."""
    ra = []
    for ban in ('python', 'rust'):
        if ban == 'rust':
            _don(phien, engine_thu, url_thu, kho)
        khoa, viec = chuan_bi()
        g = Ghi(may_chu)
        moi = Moi(tmp_path, ban, kich_ban, khoa)
        try:
            if ban == 'python':
                ma = chay_python(moi, ['--may-chu', g.url, *argv])
            else:
                r = chay_rust(nhi_phan, moi, ['--may-chu', g.url, *argv])
                ma = r.returncode
                assert ma == 0, r.stderr
        finally:
            g.dong()
        kiem(viec)
        ra.append((ma, g.vet, moi.cac_lenh()))
    return ra


def test_ocr_python_rust_cung_yeu_cau_cung_ket_qua(nhi_phan, tmp_path, phien, may_khach, vao, engine_thu, url_thu, goc, kho,
                                                   may_chu_that):
    _, review = RS.loi()
    tep = {'HS1/HS1-GCN.pdf': (2, 'white'), 'HS2-GCN.pdf': (1, 'red')}
    st = {}

    def chuan_bi():
        admin, khoa, viec, db_id = _ocr_cho(vao, may_khach, goc, tep)
        st.update(admin=admin, db_id=db_id)
        return khoa, viec

    def kiem(viec):
        v = may_khach.get(f'/api/v1/viec/{viec["id"]}', headers=st['admin']).json()
        assert v['trang_thai'] == 'xong', v
        assert v['ket_qua']['bang'] == {'ra_soat.xlsx': {'them': 1, 'sua': 1, 'giu_cua_nguoi_khac': 0}}
        assert v['ket_qua']['ho_so'] == {'them': 1, 'sua': 0, 'khong_doi': 0, 'tai': 0, 'byte': 0}
        assert v['ket_qua']['nguon'] == {'bo': 1, 'them': 1, 'giu_cua_nguoi_khac': 0} and str(tmp_path) not in v['ket_qua']['nhat_ky']
        phien.expire_all()
        dong = {b.ma_dong: b for b in RS.doc_bang(phien, viec['phien_ocr_id'], 'ra_soat.xlsx')}
        assert list(dong) == ['HS1#1', 'HS1#2', 'HS2#1'] and dong['HS1#2'].trang_thai == review.STATUS_LOAI
        assert list(HQ.doc(phien, st['db_id'], 'gcn', 'Thôn A')) == ['HS1/HS1-GCN.pdf', 'HS2/HS2-GCN.pdf']

    (py, vet_py, lenh_py), (rs, vet_rs, lenh_rs) = _hai_ban(
        nhi_phan, tmp_path, phien, engine_thu, url_thu, kho, may_chu_that, chuan_bi, 'ocr', ['--loai', 'ocr', '--workers', '2',
                                                                                                         '--mot-lan'], kiem)
    assert (py, rs) == (0, 0)
    assert lenh_py == lenh_rs == [[str(ROOT / 'scripts' / '4_ocr_processor.py'), '--don-vi', 'Thôn A', '--workers', '2']]
    assert chuan(vet_py) == chuan(vet_rs)
    assert [x[1] for x in chuan(vet_rs)][:4] == ['/api/v1/toi', '/api/v1/tho/thong-tin', '/api/v1/viec/nhan', '/api/v1/tho/viec/<id>/goi?lan_nhan=1']
    assert dong_nhat_ky(vet_py) == dong_nhat_ky(vet_rs) == [
        '   • [1/1] HS2: 1 trang', '   • [1/1] HS2 xong ()', '', '✅ HOÀN THÀNH']   # print CR-LF ra ống: hai dòng
    moc = [(1, 'Đang tải vùng tạm từ máy chủ'), (10, 'Đang chạy Bước 4'), (90, 'Đang đẩy kết quả lên máy chủ')]
    kiem_nhip(vet_rs, moc)
    kiem_nhip(vet_py, moc)


def test_ocr_loi_python_rust_cung_cau(nhi_phan, tmp_path, phien, may_khach, vao, engine_thu, url_thu, goc, kho, may_chu_that):
    st = {}

    def chuan_bi():
        admin, khoa, viec, _ = _ocr_cho(vao, may_khach, goc, {'HS2-GCN.pdf': (1, 'red')})
        st['admin'] = admin
        return khoa, viec

    def kiem(viec):
        v = may_khach.get(f'/api/v1/viec/{viec["id"]}', headers=st['admin']).json()
        assert v['trang_thai'] == 'loi' and v['loi'] == 'Máy này không gọi được model OCR (9router) — OCR chỉ chạy ở máy có 9router'
        assert v['ket_qua']['ma_thoat'] == 1 and str(tmp_path) not in v['ket_qua']['nhat_ky']

    (_, vet_py, _), (_, vet_rs, _) = _hai_ban(nhi_phan, tmp_path, phien, engine_thu, url_thu, kho, may_chu_that, chuan_bi,
                                              'ocr_loi', ['--loai', 'ocr', '--mot-lan'], kiem)
    assert chuan(vet_py) == chuan(vet_rs)
    assert [x[1] for x in chuan(vet_rs)][-2:] == ['/api/v1/viec/<id>/loi', '/api/v1/viec/nhan']


def _ton_tai(pid):
    r = subprocess.run(['tasklist', '/FI', f'PID eq {pid}', '/NH'], capture_output=True, text=True, errors='replace')
    return str(pid) in r.stdout


def test_mat_viec_dung_ca_cay_tien_trinh(nhi_phan, tmp_path, phien, may_khach, vao, engine_thu, url_thu, goc, kho, may_chu_that):
    st = {}

    def chuan_bi():
        admin, khoa, viec, _ = _ocr_cho(vao, may_khach, goc, {'HS2-GCN.pdf': (1, 'red')})
        st.update(admin=admin, viec=viec)
        return khoa, viec

    def huy_khi_chay(moi):
        """Luồng phụ: script giả chạy (có file dấu) → quản trị viên hủy việc."""
        dau = Path(moi.bien['BANIN_THO_DAU'])
        het = time.monotonic() + 120
        while not dau.is_file() and time.monotonic() < het:
            time.sleep(0.2)
        time.sleep(1)
        httpx.post(f'{may_chu_that}/api/v1/viec/{st["viec"]["id"]}/huy', headers=st['admin'], timeout=60)

    def kiem(viec):
        assert phien.get(M.Viec, viec['id']).trang_thai == 'huy'

    vet, con = {}, {}
    for ban in ('python', 'rust'):
        if ban == 'rust':
            _don(phien, engine_thu, url_thu, kho)
        khoa, viec = chuan_bi()
        g = Ghi(may_chu_that)
        moi = Moi(tmp_path, ban, 'mat', khoa)
        luong = threading.Thread(target=huy_khi_chay, args=(moi,))
        luong.start()
        try:
            if ban == 'python':
                ma = chay_python(moi, ['--may-chu', g.url, '--loai', 'ocr', '--mot-lan'])
            else:
                r = chay_rust(nhi_phan, moi, ['--may-chu', g.url, '--loai', 'ocr', '--mot-lan'])
                ma = r.returncode
                assert 'mất việc' in r.stderr, r.stderr
        finally:
            luong.join(150)
            g.dong()
        assert ma == 0
        phien.expire_all()
        kiem(viec)
        vet[ban] = g.vet
        con[ban] = int(Path(moi.bien['BANIN_THO_DAU']).read_text(encoding='utf-8'))
    for ban in vet:
        assert not _ton_tai(con[ban]), f'{ban}: tiến trình cháu của script còn chạy'
        lo = [x for x in vet[ban] if LEASE.search(x['duong'])]
        assert lo[-1]['ma'] == 409, ban                                                  # gia hạn / lô nhật ký sau khi hủy: mất việc
        sau = vet[ban][vet[ban].index(lo[-1]) + 1:]
        assert [x['duong'] for x in sau] == ['/api/v1/viec/nhan'], ban                     # không gửi gì thêm cho việc đó
    assert chuan(vet['python']) == chuan(vet['rust'])


@pytest.mark.parametrize('kich_ban', ['ban_do', 'ban_do_loi'])
def test_doc_ban_do_python_rust(kich_ban, nhi_phan, tmp_path, phien, may_khach, vao, engine_thu, url_thu, goc, kho, may_chu_that):
    (tmp_path / 'to.json').write_text(json.dumps({'to': 81, 'loi': '', 'thua': [_thua(1, 0), _thua(2, 20)]}), encoding='utf-8')
    st = {}

    def chuan_bi():
        from .test_buoc_1 import _dua_dia_ban
        admin = _admin(vao)
        db_id = _dua_dia_ban(may_khach, admin, goc, {'dau_vao/ban_do/bo_a/DC81.dgn': b'dgn 81', 'dau_vao/ban_do/bo_a/ghi chu.txt': b'x'})
        assert may_khach.put(f'/api/v1/nhap/dia-ban/{db_id}/ban-do/bo', headers=admin,
                             json={'chinh': 'bo_a', 'bo': [{'ma': 'bo_a', 'ten': 'Bộ A', 'mau': '#000', 'to': []}]}).status_code == 200
        khoa, _ = _khoa_tho(may_khach, admin)
        r = may_khach.post(f'/api/v1/dia-ban/{db_id}/ban-do/doc', json={'bo': 'bo_a'}, headers=admin)
        assert r.status_code == 201, r.text
        st.update(admin=admin, db_id=db_id)
        return khoa, r.json()

    def kiem(viec):
        v = may_khach.get(f'/api/v1/viec/{viec["id"]}', headers=st['admin']).json()
        if kich_ban == 'ban_do_loi':                    # script lỗi mà không ra file: câu ✗ cuối + dong_loi (tom_tat_nhat_ky)
            assert (v['trang_thai'], v['loi']) == ('loi', 'Không mở được MicroStation — kiểm bản cài trên máy thợ'), v
            assert v['ket_qua']['ma_thoat'] == 2 and v['ket_qua']['dong_loi'][0] == '✗ Không mở được MicroStation — kiểm bản cài trên máy thợ'
            return
        assert v['trang_thai'] == 'xong', v
        assert v['ket_qua']['tep'] == ['ban_do/bo_a/81.json'] and v['ket_qua']['to'] == {'them': 1, 'sua': 0, 'khong_doi': 0, 'loi': []}
        phien.expire_all()
        to = phien.execute(select(M.ToBanDo).join(M.BoBanDo, M.BoBanDo.id == M.ToBanDo.bo_id)
                           .where(M.BoBanDo.dia_ban_id == st['db_id'])).scalar_one()
        assert (to.so_to, to.so_thua) == ('81', 2)

    (_, vet_py, lenh_py), (_, vet_rs, lenh_rs) = _hai_ban(nhi_phan, tmp_path, phien, engine_thu, url_thu, kho, may_chu_that,
                                                          chuan_bi, kich_ban, ['--loai', 'doc_ban_do', '--mot-lan'], kiem)
    assert lenh_py == lenh_rs and lenh_rs[0][1:3] == ['--bo', 'bo_a']
    assert chuan(vet_py) == chuan(vet_rs)
    if kich_ban == 'ban_do_loi':
        return
    assert lenh_rs[0][0] == str(ROOT / 'scripts' / 'xuat_ban_do.py') and lenh_rs[0][-1].endswith('/dau_vao/ban_do/bo_a/DC81.dgn')
    assert chuan(vet_py) == chuan(vet_rs)
    tep_xong = next(x for x in vet_rs if x['duong'].endswith('/tep-xong'))
    assert [t['duong'] for t in tep_xong['than']['tep']] == ['ban_do/bo_a/81.json']           # raw/, *.pid không đẩy


def test_doi_ten_python_rust(nhi_phan, tmp_path, phien, may_khach, vao, engine_thu, url_thu, kho, may_chu_that):
    thu_muc = tmp_path / 'Ho so quet'
    (thu_muc / 'Lo 1').mkdir(parents=True)
    (thu_muc / 'Lo 1' / '061.pdf').write_bytes(b'%PDF')
    (thu_muc / '_trung').mkdir()
    anh = b'\xff\xd8anh-ma\xff\xd9'
    sha = hashlib.sha256(anh).hexdigest()
    argv = ['--loai', 'doi_ten_doc', 'doi_ten_doi', '--mot-lan', '--thu-muc-doi-ten', str(thu_muc)]
    ra = {}
    for ban in ('python', 'rust'):
        if ban == 'rust':
            _don(phien, engine_thu, url_thu, kho)
        admin = _admin(vao)
        db = M.DiaBan(ma='t/x', ten_tinh='T', ten_xa='X')
        phien.add(db)
        phien.commit()
        khoa, tb_id = _khoa_tho(may_khach, admin)
        g = Ghi(may_chu_that)
        moi = Moi(tmp_path, ban, 'doi_ten', khoa)
        try:
            # lượt đầu: hàng đợi trống, chỉ báo thư mục; app xếp việc đọc mã nhắm máy này; lượt hai làm việc
            for lan in range(2):
                if lan == 1:
                    r = may_khach.post(f'/api/v1/dia-ban/{db.id}/doi-ten/doc', headers=admin, json={
                        'may_tho': tb_id, 'goc': 'Ho so quet', 'thu_muc': 'Lo 1', 'llm': True, 'song_song': 4, 'doc_lai': True})
                    assert r.status_code == 201, r.text
                    viec = r.json()
                if ban == 'python':
                    ma = chay_python(moi, ['--may-chu', g.url, *argv])
                else:
                    kq = chay_rust(nhi_phan, moi, ['--may-chu', g.url, *argv])
                    ma = kq.returncode
                    assert ma == 0, kq.stderr
                assert ma == 0
        finally:
            g.dong()
        v = may_khach.get(f'/api/v1/viec/{viec["id"]}', headers=admin).json()
        assert v['trang_thai'] == 'xong' and v['ket_qua']['ke_hoach'][0]['anh'] == sha and v['ket_qua']['thu_muc'] == 'Ho so quet/Lo 1'
        assert str(thu_muc) not in v['ket_qua']['nhat_ky_chay']
        assert may_khach.get(f'/api/v1/viec/{viec["id"]}/anh/{sha}', headers=admin).content == anh
        ra[ban] = (g.vet, moi.cac_lenh())
    tam = lambda ds: [[re.sub(r'banin_tho_[^\/]+', 'banin_tho_*', a) for a in d] for d in ds]  # noqa: E731 — thư mục tạm của lượt
    assert tam(ra['python'][1]) == tam(ra['rust'][1])
    lenh = ra['rust'][1][0]
    assert lenh[:3] == ['-m', 'trung_tam.tho_doi_ten', 'doc'] and lenh[lenh.index('--song-song') + 1] == '4'
    assert '--llm' in lenh and '--doc-lai' in lenh and lenh[lenh.index('--thu-muc') + 1] == str(thu_muc / 'Lo 1')
    assert chuan(ra['python'][0]) == chuan(ra['rust'][0])
    thong_tin = next(x for x in ra['rust'][0] if x['duong'] == '/api/v1/tho/thong-tin')['than']
    assert thong_tin['thu_muc_doi_ten'] == [{'goc': 'Ho so quet', 'so_pdf': 0, 'con': [{'ten': 'Lo 1', 'so_pdf': 1}]}]


def _xoa_cred(dich):
    """Xóa mục Generic `dich` của Credential Manager (cmdkey không nhận tên có khoảng trắng qua subprocess)."""
    import ctypes
    ctypes.WinDLL('advapi32', use_last_error=True).CredDeleteW(dich, 1, 0)


def test_rust_dang_ky_cai_go_tu_chay_ten_thu(nhi_phan, phien, may_khach, vao, may_chu_that):
    """dang-ky lưu khóa ở Credential Manager (bản Python đọc lại được); cai-tu-chay / go-tu-chay với tác vụ thử (BANIN_THO_TAC_VU — không
    chạy ngay), cả hai xóa sau test."""
    admin = _admin(vao)
    dich = f'khoa tho {may_chu_that}.BaNin'
    ten = rf'\BaNin thu rust {uuid.uuid4().hex[:8]}'
    bien = {**os.environ, 'TRUNG_TAM_PHIEN': admin['Authorization'].split()[1], 'BANIN_THO_TAC_VU': ten, 'BANIN_GOC': str(ROOT)}
    bien.pop('TRUNG_TAM_KHOA_THO', None)
    chay = lambda *a: subprocess.run([nhi_phan, *a], env=bien, capture_output=True, text=True, encoding='utf-8', errors='replace',  # noqa: E731
                                     timeout=120)
    try:
        r = chay('dang-ky', '--may-chu', may_chu_that + '/', '--ten', 'Máy thợ thử Rust')
        assert r.returncode == 0 and f'mục "{dich}"' in r.stdout, r.stderr
        khoa = day_len.doc_cred(dich)
        assert khoa and may_khach.get('/api/v1/toi', headers={'Authorization': f'Bearer {khoa}'}).json()['thiet_bi']['ten'] == 'Máy thợ thử Rust'
        r = chay('cai-tu-chay', '--may-chu', may_chu_that, '--nghi', '7')
        assert r.returncode == 0, r.stderr
        q = subprocess.run(['schtasks', '/Query', '/TN', ten, '/XML'], capture_output=True, text=True, errors='replace')
        assert q.returncode == 0 and 'banin-tho-nen.exe' in q.stdout and '<ExecutionTimeLimit>PT0S' in q.stdout, q.stdout
        assert f'giu-chay --may-chu {may_chu_that} --workers 4 --nghi 7.0 --loai ocr doc_ban_do doi_ten_doc doi_ten_doi' in q.stdout
        # tác vụ thử không được chạy ngay: vỏ chạy thật ghi nhật ký / dọn bộ đệm ở %LOCALAPPDATA%\BaNin\tho thật của máy thợ đang chạy
        q = subprocess.run(['schtasks', '/Query', '/TN', ten, '/FO', 'CSV', '/NH'], capture_output=True, text=True, errors='replace')
        assert q.returncode == 0 and 'Running' not in q.stdout, q.stdout
        r = chay('go-tu-chay', '--may-chu', may_chu_that)
        assert r.returncode == 0, r.stderr
        assert subprocess.run(['schtasks', '/Query', '/TN', ten], capture_output=True).returncode != 0
        r = chay('go-tu-chay', '--may-chu', may_chu_that)
        assert r.returncode == 1 and r.stderr.startswith('✗ Không gỡ được tác vụ:')
    finally:
        subprocess.run(['schtasks', '/Delete', '/TN', ten, '/F'], capture_output=True)
        _xoa_cred(dich)
    assert day_len.doc_cred(dich) is None


def test_dang_ky_in_khoa_python_rust_cung_cau(nhi_phan, phien, may_khach, vao, may_chu_that):
    """dang-ky --in-khoa (28/11/2026): hai bản in khóa đúng một lần kèm cùng câu dặn, không ghi mục khóa thợ vào Credential Manager; khóa
    in ra dùng được ngay."""
    admin = _admin(vao)
    dich = f'khoa tho {may_chu_that}.BaNin'
    _xoa_cred(dich)
    bien = {**os.environ, 'TRUNG_TAM_PHIEN': admin['Authorization'].split()[1], 'BANIN_GOC': str(ROOT), 'PYTHONIOENCODING': 'utf-8'}
    ra = {}
    for ban, lenh in (('py', [sys.executable, '-X', 'utf8', '-m', 'trung_tam.tho']), ('rs', [nhi_phan])):
        r = subprocess.run([*lenh, 'dang-ky', '--may-chu', may_chu_that, '--ten', f'Máy thợ in khóa {ban}', '--in-khoa'], env=bien, cwd=ROOT,
                           capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=120)
        assert r.returncode == 0, r.stderr
        dong = r.stdout.splitlines()
        khoa = dong[1].strip()
        toi = may_khach.get('/api/v1/toi', headers={'Authorization': f'Bearer {khoa}'}).json()
        assert toi['thiet_bi']['ten'] == f'Máy thợ in khóa {ban}' and r.stdout.count(khoa) == 1 and khoa not in r.stderr
        ra[ban] = [d.replace(khoa, '<khóa>').replace(f'in khóa {ban}', 'in khóa').replace(f'số {toi["thiet_bi"]["id"]})', 'số N)')
                   for d in dong]
    assert ra['py'] == ra['rs'] and len(ra['py']) == 3 and 'TRUNG_TAM_KHOA_THO' in ra['py'][2]
    assert day_len.doc_cred(dich) is None


def test_rust_khoa_mot_ban_chung_voi_python_va_thieu_khoa(nhi_phan, monkeypatch, tmp_path, phien, may_khach, vao, may_chu_that):
    admin = _admin(vao)
    khoa, _ = _khoa_tho(may_khach, admin)
    moi = Moi(tmp_path, 'mot_ban', 'ocr', khoa)
    monkeypatch.setenv('LOCALAPPDATA', moi.bien['LOCALAPPDATA'])
    giu = tho.giu_mot_ban(may_chu_that)
    assert giu is not None
    r = chay_rust(nhi_phan, moi, ['--may-chu', may_chu_that, '--mot-lan', '--loai', 'doc_ban_do'])
    assert (r.returncode, r.stderr.strip()) == (1, 'Máy này đang chạy một máy thợ khác cho máy chủ này — không chạy bản thứ hai.')
    giu.close()
    r = chay_rust(nhi_phan, moi, ['--may-chu', may_chu_that, '--mot-lan', '--loai', 'doc_ban_do'])
    assert r.returncode == 0, r.stderr
    r = chay_rust(nhi_phan, moi, ['--may-chu', may_chu_that, '--mot-lan'], them={'TRUNG_TAM_KHOA_THO': 'khoa-sai'})
    assert r.returncode == 1 and r.stderr.startswith('✗ Máy chủ không nhận khóa thợ:')
    r = chay_rust(nhi_phan, moi, ['--may-chu', may_chu_that, '--loai', 'buoc_1'])
    assert r.returncode == 1 and r.stderr.startswith('--loai không còn loại nào máy thợ làm')


def test_rust_thoat_ma_3_khi_ma_nguon_doi_luc_ranh(nhi_phan, tmp_path, phien, may_khach, vao, may_chu_that):
    admin = _admin(vao)
    khoa, _ = _khoa_tho(may_khach, admin)
    goc_gia = tmp_path / 'goc'
    (goc_gia / 'data' / 'templates').mkdir(parents=True)
    (goc_gia / 'trung_tam').mkdir()
    (goc_gia / 'trung_tam' / 'a.py').write_text('', encoding='utf-8')
    moi = Moi(tmp_path, 'ma_3', 'ocr', khoa)
    g = Ghi(may_chu_that)
    bien = {**os.environ, **moi.bien, 'BANIN_GOC': str(goc_gia)}
    p = subprocess.Popen([nhi_phan, 'chay', '--may-chu', g.url, '--loai', 'doc_ban_do', '--nghi', '0.3'], env=bien, stdout=subprocess.PIPE,
                         stderr=subprocess.PIPE, text=True, encoding='utf-8', errors='replace')
    try:
        het = time.monotonic() + 60
        while sum(x['duong'] == '/api/v1/viec/nhan' for x in g.vet) < 2 and time.monotonic() < het:
            time.sleep(0.1)
        assert p.poll() is None                                       # hàng đợi trống: nghỉ rồi hỏi tiếp
        os.utime(goc_gia / 'trung_tam' / 'a.py', (time.time() + 100, time.time() + 100))
        _, loi = p.communicate(timeout=30)
        assert p.returncode == 3 and 'mã nguồn đã đổi — thoát để nạp bản mới' in loi
    finally:
        if p.poll() is None:
            p.kill()
        g.dong()


@pytest.mark.chi_python('phần Python của máy thợ Rust: không gọi máy chủ')
def test_tho_phu_tom_tat_va_llm(tmp_path, monkeypatch):
    from trung_tam import may_tho as MT
    from trung_tam import tho_phu
    log = '   • a\n✗ Không mở được MicroStation\nTraceback (most recent call last):\nRuntimeError: COM\n'
    (tmp_path / 'nk.txt').write_text(log, encoding='utf-8')
    assert tho_phu.main(['tom-tat', '--nhat-ky', str(tmp_path / 'nk.txt'), '--ra', str(tmp_path / 'ra.json')]) == 0
    assert json.loads((tmp_path / 'ra.json').read_text(encoding='utf-8')) == MT.tom_tat_nhat_ky(log)
    monkeypatch.setattr(tho, 'kiem_9router', lambda: {'ok': False, 'ly_do': 'chưa có khóa NINE_ROUTER_API_KEY'})
    assert tho_phu.main(['llm', '--ra', str(tmp_path / 'llm.json')]) == 0
    assert json.loads((tmp_path / 'llm.json').read_text(encoding='utf-8')) == {'ok': False, 'ly_do': 'chưa có khóa NINE_ROUTER_API_KEY'}


def test_nhip_chinh_bo_nhip_gia_han_theo_thoi_diem():
    moc = [(1, 'a'), (10, 'b'), (90, 'c')]
    assert nhip_chinh(moc) == moc
    them = [(1, 'a'), (1, 'a'), (10, 'b'), (88, 'OCR hồ sơ 1/1'), (88, 'OCR hồ sơ 1/1'), (90, 'c'), (90, 'c')]
    assert nhip_chinh(them) == moc
    assert nhip_chinh([(1, 'a'), (90, 'c'), (10, 'b')]) != moc                   # lệch thứ tự mốc chính
    assert nhip_chinh([(1, 'a'), (10, 'b'), (90, 'khác')]) != moc                # mốc / câu khác
    assert nhip_chinh([(1, 'a'), (10, 'b')]) != moc                              # thiếu mốc cuối
    nguoc = [{'duong': '/v/gia-han', 'than': {'tien_do': t, 'thong_bao': c}} for t, c in [(1, 'a'), (90, 'c'), (10, 'b')]]
    with pytest.raises(AssertionError):
        kiem_nhip(nguoc, moc)                                                    # tiến độ giảm
