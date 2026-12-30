"""`banin day-len` (rust/crates/banin/src/day_len/) thay `python -m trung_tam.day_len` qua công tắc BANIN_LENH_RUST=day-len.

Cùng một cây dữ liệu giả (dựng lại y hệt trước mỗi lượt, cùng đường dẫn), chạy bản Python rồi bản Rust tới một máy chủ HTTP giả ghi lại
từng yêu cầu và trả lời tất định theo yêu cầu: so chuỗi yêu cầu (phương thức, đường, thân từng byte — tờ bản đồ so sau khi giải nén gzip,
byte nén có thể khác zlib của Python), dòng in, stderr, mã thoát, file máy này bị ghi (nhật ký quy chủ, file phân loại khi kéo quy chủ về).
Kịch bản: đẩy đủ mọi thứ (địa bàn, đã làm, hai sổ, sổ đơn, bản đồ, tệp gốc, phiên, báo cáo, mốc, hồ sơ quét, đơn ĐKĐĐ, --tep, --luu-tru),
máy chủ từ chối / giữ bản của nó ở mọi chỗ có câu riêng, máy chủ không tới được, kéo quy chủ về, các cờ bỏ qua. Ca nhường: mã 75, không in,
không gửi; qua công tắc thì bản Python chạy. Thêm một lượt tới máy chủ trung tâm thử thật (CSDL thử): so CSDL + kho tệp sau khi đẩy.

Cần nhị phân banin (`cargo build --release -p banin` trong rust/; bỏ qua khi chưa dựng)."""

import base64
import gzip
import json
import os
import re
import shutil
import subprocess
import sys
import threading
from datetime import date, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import openpyxl
import pytest

import lenh_rust
import quy_chu as QC
from test_banin_lenh import can_nhi_phan, nhi_phan
from test_bao_cao_ngay import _phan_loai_gia

from .test_day_len import MA_DB, PHIEN_MAY, _bao_cao_va_moc, goc, kho  # noqa: F401 — fixture dùng chung
from .test_day_len_so_don import so  # noqa: F401

ROOT = Path(__file__).resolve().parents[2]
PHIEN = 'phien-thu'
pytestmark = can_nhi_phan


# ------------------------------------------------------------------------------------------------------------ máy chủ giả
class MayGia:
    """Máy chủ HTTP giả: ghi lại (phương thức, đường thô, Content-Type, thân) từng yêu cầu; trả lời tất định theo yêu cầu. `doi(method,
    duong, than)` → (mã, JSON) hay None (trả mặc định)."""

    def __init__(self, doi=None):
        self.yc, self.co, self.doi = [], set(), doi
        may = self

        class Xu(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _lam(self):
                n = int(self.headers.get('Content-Length') or 0)
                than = self.rfile.read(n) if n else b''
                may.yc.append((self.command, self.path, self.headers.get('Content-Type'), self.headers.get('Authorization'), than))
                ma, ra = may.tra(self.command, self.path, than)
                b = json.dumps(ra, ensure_ascii=False).encode('utf-8')
                self.send_response(ma)
                self.send_header('Content-Type', 'application/json')
                self.send_header('Content-Length', str(len(b)))
                self.end_headers()
                self.wfile.write(b)
            do_GET = do_PUT = do_POST = _lam

        self.sv = ThreadingHTTPServer(('127.0.0.1', 0), Xu)
        threading.Thread(target=self.sv.serve_forever, daemon=True).start()
        self.url = f'http://127.0.0.1:{self.sv.server_address[1]}'

    def dong(self):
        self.sv.shutdown()
        self.sv.server_close()

    def lam_moi(self):
        self.yc, self.co = [], set()

    def tra(self, method, duong, than):
        la_tep = method == 'PUT' and duong.startswith('/api/v1/nhap/tep/')
        j = json.loads(than) if than and not la_tep else None
        if self.doi:
            kq = self.doi(method, duong, j)
            if kq is not None:
                return kq
        d = re.sub(r'^/api/v1', '', duong)
        if (method, d) == ('PUT', '/nhap/dia-ban'):
            return 200, {'id': 7, 'dia_ban': 'them', 'them': [t['ten'] for t in j['thon']], 'sua': [], 'xoa': []}
        if (method, d) == ('GET', '/dia-ban'):
            return 200, [{'id': 3, 'ma': 'khac/xa'}, {'id': 7, 'ma': MA_DB}]
        if (method, d) == ('POST', '/nhap/tep/thieu'):
            return 200, {'thieu': [s for s in j['sha256'] if s not in self.co]}
        if method == 'PUT' and d.startswith('/nhap/tep/'):
            import hashlib
            sha = d.rsplit('/', 1)[1]
            assert hashlib.sha256(than).hexdigest() == sha
            self.co.add(sha)
            return 200, {'sha256': sha, 'co': len(than)}
        if method == 'PUT' and re.fullmatch(r'/nhap/dia-ban/7/phien-ocr/[^/]+', d):
            return 200, {'id': 11}
        if method == 'PUT' and d == '/nhap/phien-ocr/11/ho-so':
            return 200, {'them': len(j['ho_so']), 'sua': 0, 'khong_doi': 0}
        if method == 'PUT' and d.startswith('/nhap/phien-ocr/11/bang/'):
            return 200, {'so_dong': len(j['dong'])}
        duoi = d.removeprefix('/nhap/dia-ban/7/')
        mac_dinh = {
            ('PUT', 'da-lam'): lambda: {'so_dong': len(j['dong'])},
            ('PUT', 'ban-giao'): lambda: {'so_dong': len(j['dong'])},
            ('PUT', 'so-theo-doi'): lambda: {'so_dong': {t: len(v) for t, v in j['theo_tab'].items()}},
            ('PUT', 'don'): lambda: {'them': len(j['don']), 'sua': 0, 'huy': 0, 'khong_doi': 0, 'bo_qua': 0, 'giu_may_chu': [],
                                     'trung_ma': [], 'loi': []},
            ('GET', 'ban-do/quy-chu-sua'): lambda: [],
            ('PUT', 'ban-do/bo'): lambda: {'giu_may_chu': []},
            ('POST', 'ban-do/to-khac'): lambda: {'khac': {m: list(d) for m, d in j['theo_bo'].items()}},
            ('PUT', 'ban-do/to'): lambda: {'them': len(j['to']), 'sua': 0, 'khong_doi': 0},
            ('PUT', 'ban-do/phan-loai'): lambda: {'so_thua': sum(len(t['dong']) for t in j['tdp']), 'so_tdp': len(j['tdp']),
                                                  'so_quy_chu': len(j['quy_chu']), 'giu_may_chu': []},
            ('PUT', 'tep'): lambda: {'them': len(j['tep']), 'thay': 0, 'giu': 0},
            ('PUT', 'bao-cao'): lambda: {'them': len(j['bao_cao']), 'sua': 0, 'khong_doi': 0, 'giu_may_chu': []},
            ('PUT', 'tien-do-moc'): lambda: {'them': len(j['moc']), 'giu': 0},
            ('PUT', 'ho-so-quet'): lambda: {'them': len(j['tep']), 'thay': 0, 'giu': 0, 'bo': 0},
        }
        if (method, duoi) in mac_dinh:
            return 200, mac_dinh[(method, duoi)]()
        return 404, {'loi': f'không có tuyến {method} {d}'}


@pytest.fixture
def may():
    m = MayGia()
    yield m
    m.dong()


# ------------------------------------------------------------------------------------------------------------ dữ liệu, chạy
def _to(thu_muc, so, thua, loi=''):
    thu_muc.mkdir(parents=True, exist_ok=True)
    tj = {'to': so, 'nguon': f'DC{so}.dgn', 'xuat_luc': '2026-10-24T08:00:00', 'sha_nguon': 'ab' * 32, 'loi': loi, 'to_ung_vien': [so],
          'thong_ke': {'so_da_giac': len(thua)}, 'thua': thua}
    (thu_muc / f'{so}.json').write_text(json.dumps(tj, ensure_ascii=False), encoding='utf-8')


def _thua(so, x0, chu='Chủ Giả'):
    return {'so_thua': so, 'so_khac': [], 'ma_loai_dat': 'ODT', 'dien_tich': 100.5, 'dien_tich_tinh': 100.47, 'chu': chu, 'dia_chi': '',
            'ghi_chu': '', 'canh_bao': '', 'vn2000': [[x0, 0], [x0 + 10, 0.25], [x0 + 10, 10]], 'wgs84': [[106.1 + x0 / 1e4, 21.2]],
            'tam': [106.1, 21.23], 'thong_ke_rieng': 1}


def _them_ban_do_va_nguon(db):
    """Bản đồ (hai bộ, ba tờ, một tờ trống), Bước 1 hai phiên (TDP, chưa gắn), nhật ký quy chủ (trong + ngoài danh sách), hồ sơ quét,
    file trong sao_luu/ raw/ (không đẩy ở phần tệp gốc, có ở lưu trữ), file ẩn."""
    bd = db / 'ban_do'
    bd.mkdir(parents=True, exist_ok=True)
    (bd / 'bo_ban_do.json').write_text(json.dumps({'chinh': 'nam', 'bo': {'nam': {'ten': 'Nam Giả', 'mau': '#e53935', 'xa_cu': 'Nam'},
                                                                            'bac': {'ten': 'Bắc Giả'}}}, ensure_ascii=False), encoding='utf-8')
    _to(bd / 'nam', '5', [_thua('1', 0), _thua('2', 20, chu='')])
    _to(bd / 'nam', '12', [_thua('3', 40)], loi='thiếu ranh tờ')
    _to(bd / 'bac', '1', [])
    (bd / 'bac' / 'raw').mkdir()
    (bd / 'bac' / 'raw' / '1.txt').write_text('raw', encoding='utf-8')
    (bd / 'sao_luu').mkdir()
    (bd / 'sao_luu' / 'cu.json').write_text('{}', encoding='utf-8')
    (db / 'dau_vao' / 'ban_do' / 'nam').mkdir(parents=True)
    (db / 'dau_vao' / 'ban_do' / 'nam' / 'DC5.dgn').write_bytes(b'dgn gia')
    _phan_loai_gia(db / 'dot' / 'b1_thon_a' / 'phan_loai', 'Thôn A', [('5_1', 'Đất ở - Có chủ', 'Chủ Giả Một'), ('5_2', 'NN - Chưa có chủ', '')])
    _phan_loai_gia(db / 'dot' / 'b1_chua_gan' / 'phan_loai', '', [('12_3', 'Đất khác', ''), ('5_1', 'Đất UBND', 'Trùng')])
    # Thứ tự phiên sau keo lấy theo mtime file CLASSIFICATION (mới nhất trước): hai file dựng nối tiếp có thể bằng mtime
    # (độ phân giải giờ file) nên lượt Python/Rust ra thứ tự ngược nhau, kéo theo thứ tự upload + danh sách sha
    # tep/thieu đảo nhau — flake keo_quy_chu Kiểm #682. Đặt mtime lệch nhau rõ ràng (chua_gan mới hơn thon_a một
    # ngày) để thứ tự xác định ở cả hai lượt; copytree giữ nguyên mtime. Nội dung file không đổi.
    for phien, moc in (('b1_thon_a', 1761955200), ('b1_chua_gan', 1761955200 + 86400)):   # 2025-11-01 / 2025-11-02 UTC
        for ten in ('PHAN_LOAI_DAT.xlsx', 'phan_loai.json'):
            tep = db / 'dot' / phien / 'phan_loai' / ten
            if tep.exists():
                os.utime(tep, (moc, moc))
    QC.write_journal(db / 'ban_do' / 'nhat_ky_quy_chu.xlsx', [
        {'Thời điểm': '2026-11-01 08:00:00', 'Máy': 'MAY-GIA', 'TDP': 'Thôn A', 'Phiên': 'b1_thon_a', 'Sheet': 'Đất ở - Có chủ',
         'Mã tờ-thửa': '5_1', 'Cột': 'Tên chủ', 'Cũ': 'Chủ Giả Một', 'Mới': 'Chủ Sửa'},
        {'Thời điểm': '2026-11-02 09:00:00', 'Máy': 'MAY-GIA', 'TDP': '', 'Phiên': '', 'Sheet': QC.OUTSIDE_LIST, 'Mã tờ-thửa': '99_9',
         'Cột': 'Ghi chú', 'Cũ': '', 'Mới': 'ngoài danh sách'}])
    for d, nd in {'dau_vao/ho_so_quet/Thôn A/HS9/a.pdf': b'%PDF a', 'dau_vao/ho_so_quet/Thôn A/b.jpg': b'jpg',
                  'dau_vao/ho_so_quet/Thôn A/.an/c.txt': b'an', 'dau_vao/ho_so_quet/_bo/x.pdf': b'x',
                  'dau_vao/ho_so_quet/Thôn B/HS8.pdf': b'%PDF b', 'bao_cao_ngay/BAO_CAO_CONG_VIEC.xlsx': b'bcn',
                  'dot/b1_thon_a/phan_loai/sao_luu/PHAN_LOAI_DAT_1.xlsx': b'cu'}.items():
        (db / d).parent.mkdir(parents=True, exist_ok=True)
        (db / d).write_bytes(nd)


@pytest.fixture
def mau(tmp_path, goc, so):  # noqa: F811
    """Cây "máy quản trị" mẫu (đủ mọi thứ day_len đẩy) — mỗi lượt chép sang cùng một chỗ."""
    db = _bao_cao_va_moc(goc)
    _them_ban_do_va_nguon(db)
    return goc


def _dung(mau, noi):
    if noi.exists():
        shutil.rmtree(noi)
    shutil.copytree(mau, noi)
    return noi


def _chay(lenh, argv, env_them=None):
    env = {k: v for k, v in os.environ.items() if not k.startswith(('BANIN_LENH_RUST', 'TRUNG_TAM_PHIEN'))}
    env.update({'TRUNG_TAM_PHIEN': PHIEN, 'PYTHONIOENCODING': 'utf-8', **(env_them or {})})
    cmd = [sys.executable, '-X', 'utf8', '-m', 'trung_tam.day_len'] if lenh == 'py' else [nhi_phan(), 'day-len']
    r = subprocess.run([*cmd, *argv], cwd=ROOT, env={k: v for k, v in env.items() if v is not None}, capture_output=True, timeout=600)
    # print của Python ở chế độ văn bản ghi CRLF trên Windows; bản Rust ghi LF (người đọc từng dòng như nhau)
    return r.returncode, _lf(r.stdout), _lf(r.stderr)


def _lf(b):
    return b.decode('utf-8').replace(chr(13) + chr(10), chr(10))


def _yc_so(yc):
    """Yêu cầu để so: thân tờ bản đồ giải nén (byte gzip có thể khác zlib của Python)."""
    ra = []
    for method, duong, loai, xt, than in yc:
        if duong.endswith('/ban-do/to') and than:
            j = json.loads(than)
            for t in j['to']:
                t['noi_dung'] = gzip.decompress(base64.b64decode(t['noi_dung'])).decode('utf-8')
            than = json.dumps(j, ensure_ascii=False).encode('utf-8')
        ra.append((method, duong, loai, xt, than))
    return ra


def _hai_luot(mau, noi, may, argv, env_them=None, sau=None):
    """Chạy bản Python rồi bản Rust trên cùng cây (dựng lại trước mỗi lượt) → (kết quả Python, kết quả Rust); `sau(noi)` đọc thêm file."""
    kq = []
    for lenh in ('py', 'rs'):
        _dung(mau, noi)
        may.lam_moi()
        ma, ra, loi = _chay(lenh, [MA_DB, '--may-chu', may.url + '/', '--goc', str(noi), *argv],
                            {'GTDD_DATA_ROOT': str(noi), **(env_them or {})})
        kq.append({'ma': ma, 'ra': ra, 'loi': loi.strip().splitlines()[-1:] if loi.strip() else [], 'yc': _yc_so(may.yc),
                   'tho': [x[4] for x in may.yc], 'sau': sau(noi) if sau else None})
    return kq


def _so(py, rs):
    assert rs['ra'] == py['ra'], (py['ra'], rs['ra'])
    assert (rs['ma'], rs['loi']) == (py['ma'], py['loi'])
    assert [x[:4] for x in rs['yc']] == [x[:4] for x in py['yc']]
    for a, b in zip(py['yc'], rs['yc']):
        assert b[4] == a[4], (a[1], a[4][:3000], b[4][:3000])
    assert rs['sau'] == py['sau']


# ------------------------------------------------------------------------------------------------------------ so hai bản
def test_day_du_moi_thu_trung_tung_yeu_cau(mau, tmp_path, may):
    py, rs = _hai_luot(mau, tmp_path / 'chay', may, ['--phien', PHIEN_MAY, 'phien_khong_co', '--ho-so-quet', 'Thôn A', 'Thôn X',
                                                      '--moi-ho-so-quet', '--don-ddk', 'Thôn A', '--tep', 'dau_vao/excel', 'khong_co.xlsx',
                                                      'bao_cao_ngay', '--luu-tru'])
    assert py['ma'] == 1 and 'Xong: 3 mục không đẩy được.' in py['ra'], py['ra']
    for c in ('✓ bản đồ: 2 bộ, 3 tờ', '✓ bản đồ — Bước 1:', '✓ sổ đơn (trang Nhập đơn): 3 đơn', f'✓ phiên {PHIEN_MAY} — bảng ra_soat.xlsx',
              '✓ tệp gốc:', '✓ lưu trữ:', '✓ hồ sơ quét Thôn A:', '✓ mốc chụp trang Tiến độ', '✓ báo cáo gom cả xã'):
        assert c in py['ra'], (c, py['ra'])
    _so(py, rs)
    # tờ bản đồ: byte gzip có trùng zlib của Python không (chỉ ghi lại, không bắt buộc)
    print('gzip trùng từng byte:', [a for a, b in zip(py['tho'], rs['tho']) if b'"noi_dung"' in a] ==
          [b for b in rs['tho'] if b'"noi_dung"' in b])


def test_cac_co_bo_qua_va_moi_phien(mau, tmp_path, may):
    _so(*_hai_luot(mau, tmp_path / 'chay', may, ['--moi-phien', '--bo-qua-ban-do', '--bo-qua-tep', '--ghi-de', '--ghi-de-da-lam',
                                                 '--ghi-de-so-don', '--ghi-de-khai-bao', '--go-file-khac', '--ho-so-quet', 'Thôn B']))


def _tu_choi(method, duong, j):
    """Máy chủ từ chối / giữ bản của nó ở mọi chỗ day_len có câu riêng."""
    d = duong.removeprefix('/api/v1/nhap/dia-ban/7/')
    if duong == '/api/v1/nhap/dia-ban':
        return 200, {'id': 7, 'dia_ban': 'sua', 'them': [], 'sua': ['Thôn A'], 'xoa': ['Thôn Cũ'],
                     'giu_may_chu': {'nguoi': '', 'khac': ['tên', 'thôn']}}
    tra = {
        'da-lam': (200, {'so_dong': 2, 'giu_may_chu': {'ten': 'web.xlsx', 'nguoi': 'Người Giả'}}),
        'ban-giao': (409, {'loi': 'Sổ bàn giao đã có dòng trên máy chủ — không nhập đè (thêm --ghi-de)'}),
        'so-theo-doi': (500, {}),
        'don': (200, {'them': 1, 'sua': 0, 'huy': 0, 'khong_doi': 1, 'bo_qua': 1,
                      'giu_may_chu': [{'ma': 'CL 000111', 'ly_do': 'sua_ca_hai', 'nguoi': '', 'luc': '2026-11-14T08:30:12.5'},
                                      {'ma': 'CL 000222', 'ly_do': 'da_chuyen_web', 'nguoi': 'A', 'luc': ''}],
                      'trung_ma': [{'ma': 'CL 1', 'tu_may': True, 'nguon': 'may_tinh', 'ngay': '2026-11-01'},
                                   {'ma': 'CL 2', 'tu_may': False, 'nguon': 'dien_thoai', 'ngay': '2026-11-02'},
                                   {'ma': 'CL 3', 'tu_may': False, 'nguon': 'web', 'ngay': '2026-11-03'}],
                      'loi': [{'ma': 'CL 4', 'cau': 'thôn lạ'}]}),
        'ban-do/bo': (200, {'giu_may_chu': [{'ten': 'Bắc Giả', 'ma': 'bac', 'ly_do': 'sua'}, {'ten': 'X', 'ma': 'x', 'ly_do': 'la'}]}),
        'ban-do/phan-loai': (200, {'so_thua': 3, 'so_tdp': 2, 'so_quy_chu': 2,
                                   'giu_may_chu': [{'tdp': 'Thôn A', 'phien': 'web_1', 'luc': '2026-11-18T10:00:00'}],
                                   'canh_bao_nham_so_thua': {'so': 1, 'ds': [{'bo': 'nam', 'to': '345', 'to_bo': '27', 'so_thua': 246,
                                                                             'so_khac': 249, 'dien_tich': 473.5}]}}),
        'tep': (200, {'them': 1, 'thay': 2, 'giu': 3, 'giu_may_chu': {'nguoi': None, 'tep': ['bao_cao_ngay/BAO_CAO_CONG_VIEC.xlsx']}}),
        'bao-cao': (200, {'them': 0, 'sua': 1, 'khong_doi': 1, 'giu_may_chu': ['a.xlsx']}),
        'tien-do-moc': (403, {'loi': 'Chỉ quản trị viên'}),
    }
    if d in tra and method == 'PUT':
        return tra[d]
    if duong.startswith('/api/v1/nhap/phien-ocr/11/bang/'):
        return 409, {'loi': 'Bảng đã có dòng — không nhập đè'}
    if duong == '/api/v1/nhap/phien-ocr/11/ho-so':
        return 200, {'them': 0, 'sua': 1, 'khong_doi': 0}
    return None


def test_may_chu_tu_choi_va_giu_ban_cua_no(mau, tmp_path):
    may = MayGia(_tu_choi)
    try:
        py, rs = _hai_luot(mau, tmp_path / 'chay', may, ['--phien', PHIEN_MAY, '--tep', 'bao_cao_ngay'])
    finally:
        may.dong()
    assert py['ma'] == 1 and '• bản đồ — bộ "Bắc Giả" (bac)' in py['ra'] and '✗ Báo cáo ngày:' in py['ra'], py['ra']
    assert '⚠ bản đồ — hậu kiểm nhầm số thửa: 1 đa giác' in py['ra'] and 'tờ 345 (bộ nam tờ 27): đang gán thửa 246' in py['ra'], py['ra']
    _so(py, rs)


@pytest.mark.parametrize('hong', ['dia-ban', 'tep-thieu', 'tep-put', 'to-khac', 'to', 'phien', 'ho-so', 'bo', 'quy-chu', 'cay'])
def test_mot_muc_loi_khong_dung_cac_muc_sau(mau, tmp_path, hong):
    def doi(method, duong, j):
        d = duong.removeprefix('/api/v1')
        if {'dia-ban': d == '/nhap/dia-ban', 'tep-thieu': d == '/nhap/tep/thieu', 'tep-put': method == 'PUT' and d.startswith('/nhap/tep/'),
            'to-khac': d.endswith('/to-khac'), 'to': d.endswith('/ban-do/to'), 'phien': '/phien-ocr/' in d and d.startswith('/nhap/dia-ban'),
            'ho-so': d.endswith('/ho-so'), 'bo': d.endswith('/ban-do/bo'), 'quy-chu': d.endswith('/quy-chu-sua'),
            'cay': d == '/nhap/dia-ban/7/tep'}[hong]:
            return 502, {'chi_tiet': 'cổng hỏng'}
        return None
    # chuẩn hóa thứ tự (#1064): khối PUT tep đảo + sha256 đảo → cùng dạng; khác tập phần tử vẫn khác
    _yc = [('POST', '/api/v1/nhap/tep/thieu', None, None, b'{"sha256":["b","a"]}'),
           ('PUT', '/api/v1/nhap/tep/<b1_thon_a/phan_loai.json>', None, None, b'1'),
           ('PUT', '/api/v1/nhap/tep/<b1_chua_gan/PHAN_LOAI_DAT.xlsx>', None, None, b'2')]
    assert _chuan_thu_tu_phan_loai(_xep_cap_phan_loai(_yc)) == _chuan_thu_tu_phan_loai(_xep_cap_phan_loai([_yc[0], _yc[2], _yc[1]]))
    assert _chuan_thu_tu_phan_loai([_yc[0]]) != _chuan_thu_tu_phan_loai(
        [('POST', '/api/v1/nhap/tep/thieu', None, None, b'{"sha256":["a","c"]}')])
    may = MayGia(doi)
    try:
        py, rs = _hai_luot(mau, tmp_path / 'chay', may, ['--phien', PHIEN_MAY, '--don-ddk', 'Thôn A', '--luu-tru'])
    finally:
        may.dong()
    assert py['ma'] == 1, py['ra']
    _so(py, rs)


def test_may_chu_khong_toi_duoc(mau, tmp_path):
    may = MayGia()
    may.dong()                                        # cổng không còn ai nghe
    py, rs = _hai_luot(mau, tmp_path / 'chay', may, ['--tep', 'dau_vao/excel'])
    assert py['ma'] == 1 and 'không tới được máy chủ (ConnectError)' in py['ra'], py['ra']
    _so(py, rs)


def _doc_xlsx(p):
    wb = openpyxl.load_workbook(p, data_only=True)
    try:
        return {ws.title: [[c for c in r] for r in ws.iter_rows(values_only=True)] for ws in wb.worksheets}
    finally:
        wb.close()


def _xep_cap_phan_loai(yc):
    """Sắp mỗi khối PUT /nhap/tep/<...> liên tiếp theo đường dẫn trước khi so.

    Thứ tự upload đi theo thứ tự phiên (mtime file PHAN_LOAI, keo ghi lại file làm mtime đổi) nên hai lượt
    Python/Rust có thể upload cùng một tập file theo thứ tự khác nhau — máy chủ lưu theo sha/đường dẫn nên
    thứ tự trong khối không có ngữ nghĩa (#1064, Kiểm #704; trước chỉ đổi chỗ hai cặp kề đúng mẫu nên
    khối lệch dạng khác vẫn đỏ). Chỉ sắp trong khối PUT tep liên tiếp, giữ nguyên vị trí khối và mọi
    yêu cầu khác; nội dung từng yêu cầu vẫn so đủ.
    """
    ra, i = list(yc), 0
    while i < len(ra):
        if ra[i][0] == 'PUT' and ra[i][1].startswith('/api/v1/nhap/tep/<'):
            j = i
            while j < len(ra) and ra[j][0] == 'PUT' and ra[j][1].startswith('/api/v1/nhap/tep/<'):
                j += 1
            ra[i:j] = sorted(ra[i:j], key=lambda x: x[1])
            i = j
        else:
            i += 1
    return ra


def _chuan_thu_tu_phan_loai(yc):
    """Sắp mảng `tdp` trong body PUT phan-loai theo (tdp, phien) và danh sách `sha256` trong body
    POST tep/thieu trước khi so.

    Cùng gốc với _xep_cap_phan_loai: thứ tự mảng/danh sách đi theo mtime file PHAN_LOAI, mà keo ghi lại
    2 file theo thứ tự khác nhau giữa 2 bản nên có thể đảo — máy chủ lưu theo đường dẫn/sha nên không
    ảnh hưởng ngữ nghĩa. Chỉ chạm hai body đó, giữ nguyên mọi thứ khác; tập phần tử vẫn so đủ.
    """
    import json
    ra = []
    for method, duong, loai, xt, than in yc:
        if duong.endswith('/ban-do/phan-loai') or duong.endswith('/nhap/tep/thieu'):
            try:
                obj = json.loads(than.decode('utf-8'))
            except (ValueError, UnicodeDecodeError):
                ra.append((method, duong, loai, xt, than))
                continue
            if isinstance(obj.get('tdp'), list):
                obj['tdp'] = sorted(obj['tdp'], key=lambda t: (t.get('tdp', ''), t.get('phien', '')))
            if isinstance(obj.get('sha256'), list):
                obj['sha256'] = sorted(obj['sha256'])
            than = json.dumps(obj, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
        ra.append((method, duong, loai, xt, than))
    return ra


def test_keo_quy_chu_ve_nhat_ky_va_file_phan_loai(mau, tmp_path):
    """Quy chủ sửa trên máy chủ → dòng nhật ký mới (một dòng đã có thì bỏ) + ô của file phân loại TDP; TDP không có phiên Bước 1 → ✗."""
    ds = [{'ma': '5_1', 'nguoi': 'Người Web', 'gia_tri': {'Tên chủ': 'Chủ Web', 'Ghi chú': 'gc web', 'TDP': 'Thôn A', 'Phiên': 'b1_thon_a',
                                                           'Sheet': 'Đất ở - Có chủ',
                                                           'luc': {'Ghi chú': '2026-11-20 10:00:00', 'Tên chủ': '2026-11-20 09:00:00'}}},
          {'ma': '12_3', 'nguoi': '', 'gia_tri': {'Thông tin chủ': 'TT', 'TDP': '', 'Phiên': 'b1_chua_gan', 'Sheet': 'Đất khác',
                                                  'luc': {'Thông tin chủ': '2026-11-21 07:00:00', 'Lạ': '2026-11-21 07:00:00'}}},
          {'ma': '7_7', 'nguoi': 'B', 'gia_tri': {'Tên chủ': 'Không TDP', 'TDP': 'Thôn Z', 'Sheet': 'NN - Có chủ',
                                                  'luc': {'Tên chủ': '2026-11-21 08:00:00'}}},
          {'ma': '5_1', 'nguoi': 'X', 'gia_tri': {'Tên chủ': 'Chủ Sửa', 'TDP': 'Thôn A', 'Sheet': 'Đất ở - Có chủ',
                                                  'luc': {'Tên chủ': '2026-11-01 08:00:00'}}},
          {'ma': '99_9', 'nguoi': 'N', 'gia_tri': {'Ghi chú': 'ngoài 2', 'Sheet': QC.OUTSIDE_LIST, 'luc': {'Ghi chú': '2026-11-22 08:00:00'}}}]

    def doi(method, duong, j):
        return (200, ds) if duong.endswith('/ban-do/quy-chu-sua') else None

    def sau(noi):
        import hashlib
        db = noi / 'data' / 'tinh_t' / 'xa_p'
        tep = [db / 'ban_do' / 'nhat_ky_quy_chu.xlsx'] + [db / 'dot' / p / 'phan_loai' / 'PHAN_LOAI_DAT.xlsx' for p in ('b1_thon_a', 'b1_chua_gan')]
        # Hai file phan_loai.json là fixture (keo không ghi lại) nhưng sha của chúng hiện thô trong yêu cầu → cũng thay bằng tên.
        tep_json = [db / 'dot' / p / 'phan_loai' / 'phan_loai.json' for p in ('b1_thon_a', 'b1_chua_gan')]
        return {'o': [_doc_xlsx(f) for f in tep], 'sha': {hashlib.sha256(f.read_bytes()).hexdigest(): f'<{f.parent.parent.name}/{f.name}>'
                                                          for f in tep + tep_json}}
    # chuẩn hóa thứ tự (#1064): khối PUT tep đảo + sha256 đảo → cùng dạng; khác tập phần tử vẫn khác
    _yc = [('POST', '/api/v1/nhap/tep/thieu', None, None, b'{"sha256":["b","a"]}'),
           ('PUT', '/api/v1/nhap/tep/<b1_thon_a/phan_loai.json>', None, None, b'1'),
           ('PUT', '/api/v1/nhap/tep/<b1_chua_gan/PHAN_LOAI_DAT.xlsx>', None, None, b'2')]
    assert _chuan_thu_tu_phan_loai(_xep_cap_phan_loai(_yc)) == _chuan_thu_tu_phan_loai(_xep_cap_phan_loai([_yc[0], _yc[2], _yc[1]]))
    assert _chuan_thu_tu_phan_loai([_yc[0]]) != _chuan_thu_tu_phan_loai(
        [('POST', '/api/v1/nhap/tep/thieu', None, None, b'{"sha256":["a","c"]}')])
    may = MayGia(doi)
    try:
        py, rs = _hai_luot(mau, tmp_path / 'chay', may, [], {'GTDD_MAY': 'MAY-THU'}, sau)
    finally:
        may.dong()
    # Ba file xlsx lượt này ghi: ô như nhau (so ở 'o'), byte khác (openpyxl / crate xlsx); hai file phan_loai.json là fixture → sha trong yêu cầu thay bằng tên file
    for kq in (py, rs):
        doi_sha = kq['sau'].pop('sha')
        yc = []
        for method, duong, loai, xt, than in kq['yc']:
            for sha, ten in doi_sha.items():
                if duong.endswith(sha) and method == 'PUT':
                    than = ten.encode('utf-8')
                duong, than = duong.replace(sha, ten), than.replace(sha.encode(), ten.encode('utf-8'))
            yc.append((method, duong, loai, xt, than))
        kq['yc'] = yc
    # Thứ tự hai cặp thư mục CLASSIFICATION có thể đổi chỗ giữa hai lượt: chuẩn hóa trước khi so (cả thứ tự yêu cầu
    # lẫn thứ tự mảng `tdp` trong body PUT phan-loai — cùng gốc mtime).
    for kq in (py, rs):
        kq['yc'] = _chuan_thu_tu_phan_loai(_xep_cap_phan_loai(kq['yc']))
    assert '✓ quy chủ trên máy chủ: kéo về 5 ô của 4 thửa' in py['ra'] and 'TDP thôn z không có phiên Bước 1' in py['ra'], py['ra']
    _so(py, rs)


@pytest.mark.parametrize('argv', [['--keo-ra-soat', '--moi-phien'], ['--keo-khai-bao'], ['--kiem-nham-so-thua'], ['--kiem-nham-so-thua', '--xuat-csv', 'checklist.csv'], ['--kiem-nham-so-thua', '--so-sanh-csv', 'checklist-cu.csv'],
                                  ['-h'], ['--may', 'x'],
                                  ['--phien'], ['--ghi-de=1']])
def test_dang_chua_lam_thi_nhuong(mau, tmp_path, may, argv):
    noi = _dung(mau, tmp_path / 'chay')
    nk = tmp_path / 'nhuong.txt'
    ma, ra, loi = _chay('rs', [MA_DB, '--may-chu', may.url, '--goc', str(noi), *argv], {'BANIN_LENH_NHUONG': str(nk)})
    assert (ma, ra, loi, may.yc) == (lenh_rust.CODE_YIELD, '', '', [])
    assert nk.read_text(encoding='utf-8').startswith('day-len\t')


def test_nhuong_khi_ma_dia_ban_hay_du_lieu_la(mau, tmp_path, may):
    noi = _dung(mau, tmp_path / 'chay')
    assert _chay('rs', ['Tinh/Xa', '--may-chu', may.url, '--goc', str(noi)])[0] == lenh_rust.CODE_YIELD
    # ô Bước 1 dạng số có số 0 đầu: pandas có thể đọc thành số
    wb = openpyxl.load_workbook(noi / 'data' / 'tinh_t' / 'xa_p' / 'dot' / 'b1_thon_a' / 'phan_loai' / 'PHAN_LOAI_DAT.xlsx')
    wb['Đất ở - Có chủ']['G3'] = '0100'
    wb.save(noi / 'data' / 'tinh_t' / 'xa_p' / 'dot' / 'b1_thon_a' / 'phan_loai' / 'PHAN_LOAI_DAT.xlsx')
    assert _chay('rs', [MA_DB, '--may-chu', may.url, '--goc', str(noi)]) == (lenh_rust.CODE_YIELD, '', '') and may.yc == []
    assert _chay('rs', [MA_DB, '--may-chu', may.url, '--goc', str(noi), '--bo-qua-ban-do'])[0] == 0


def test_chua_dang_nhap(mau, tmp_path, may):
    noi = _dung(mau, tmp_path / 'chay')
    kq = [_chay(lenh, [MA_DB, '--may-chu', may.url, '--goc', str(noi)], {'TRUNG_TAM_PHIEN': None}) for lenh in ('py', 'rs')]
    assert kq[0][0] == 1 and 'Chưa có phiên đăng nhập' in kq[0][2]
    assert kq[1] == (1, '', kq[0][2].strip().splitlines()[-1] + '\n')


def test_cong_tac_python_goi_rust_va_nhuong(mau, tmp_path, may):
    """python -m trung_tam.day_len với BANIN_LENH_RUST=day-len: bản Rust chạy (cùng chữ, cùng yêu cầu); ca Rust nhường thì bản Python chạy."""
    bat = {'BANIN_LENH_RUST': 'day-len', 'BANIN_LENH_RUST_TEP': nhi_phan()}
    noi = _dung(mau, tmp_path / 'chay')
    ma, ra, _ = _chay('py', [MA_DB, '--may-chu', may.url, '--goc', str(noi), '--bo-qua-ban-do'], bat)
    yc_rs = list(may.yc)
    _dung(mau, noi)
    may.lam_moi()
    assert (ma, ra) == _chay('rs', [MA_DB, '--may-chu', may.url, '--goc', str(noi), '--bo-qua-ban-do'])[:2] and yc_rs == may.yc
    # --keo-khai-bao: Rust nhường → bản Python làm (kéo khai báo trên máy chủ về: máy chủ giả không có tuyến → báo lỗi)
    may.lam_moi()
    ma, ra, _ = _chay('py', [MA_DB, '--may-chu', may.url, '--goc', str(noi), '--keo-khai-bao'], bat)
    assert ma == 1 and '✗ khai báo địa bàn tinh_t/xa_p: không lấy được bản của máy chủ về máy này' in ra
    assert [x[:2] for x in may.yc] == [('GET', f'/api/v1/nhap/dia-ban?ma={MA_DB}')]


# ------------------------------------------------------------------------------------------------------------ máy chủ thử thật
def _anh_csdl(phien):
    """Mọi bảng của CSDL thử, bỏ cột id / *_id / giờ, mã lượt lịch sử (ngẫu nhiên mỗi yêu cầu) — so như tập dòng."""
    from sqlalchemy import select

    from trung_tam import mo_hinh as M

    def sach(v):
        if isinstance(v, dict):
            return {k: sach(x) for k, x in v.items() if not (k in ('id', 'luot') or k.endswith('_id'))}
        if isinstance(v, list):
            return [sach(x) for x in v]
        if isinstance(v, (datetime, date)):
            return 'giờ'
        if isinstance(v, bytes) and v[:2] == bytes([0x1F, 0x8B]):
            return gzip.decompress(v).decode('utf-8')      # tờ bản đồ: byte gzip của zlib-rs khác zlib, nội dung như nhau
        return v
    phien.rollback()
    ra = {}
    for bang in M.Base.metadata.sorted_tables:
        if bang.name == 'phien_dang_nhap':                 # phiên đăng nhập của test: mỗi lượt đăng nhập lại
            continue
        cot = [c for c in bang.columns if not (c.name in ('id', 'luot') or c.name.endswith('_id'))]
        dong = [json.dumps(sach(dict(zip([c.name for c in cot], r))), ensure_ascii=False, sort_keys=True, default=str)
                for r in phien.execute(select(*cot))]
        if dong:
            ra[bang.name] = sorted(dong)
    return ra


@pytest.mark.chi_python
@pytest.mark.nhieu_ket_noi
def test_may_chu_trung_tam_thu_csdl_trung(mau, tmp_path, phien, app_thu, vao, dia_chi, kho, engine_thu, url_thu):  # noqa: F811
    """Cùng cây, cùng máy chủ trung tâm thử (CSDL thử, commit thật): lượt Python, dọn mọi bảng, lượt Rust — CSDL, kho tệp, dòng in trùng."""
    from .http_that import don_bang, kiem_csdl_thu
    may, cong = dia_chi(app_thu)
    url = f'http://{may}:{cong}'
    kq = []
    for lenh in ('py', 'rs'):
        phien.rollback()
        don_bang(engine_thu, kiem_csdl_thu(url_thu))
        phien.expire_all()
        shutil.rmtree(kho.root, ignore_errors=True)
        admin = vao('admin@gmail.com', 'admin')
        noi = _dung(mau, tmp_path / 'chay')
        ma, ra, loi = _chay(lenh, [MA_DB, '--may-chu', url, '--goc', str(noi), '--phien', PHIEN_MAY, '--don-ddk', 'Thôn A', '--tep',
                                   'bao_cao_ngay'],
                            {'TRUNG_TAM_PHIEN': admin['Authorization'].split(' ', 1)[1], 'GTDD_DATA_ROOT': str(noi)})
        kq.append((ma, ra, loi, _anh_csdl(phien), sorted(p.name for p in kho.root.rglob('*') if p.is_file())))
    (ma, ra, loi, csdl, tep), rs = kq
    assert ma == 0 and 'Xong: đã đẩy hết.' in ra, (ra, loi)
    assert rs[:2] == (ma, ra) and rs[4] == tep
    for bang in sorted(set(csdl) | set(rs[3])):
        assert rs[3].get(bang) == csdl.get(bang), bang
