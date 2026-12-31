"""Kiểm chéo #782 (28/11/2026) — hai tuyến bộ nhị phân máy thợ ở CỬA Rust (rust/crates/may_chu/src/tep/ban_tho.rs) so với bản Python,
gửi đường dẫn nguyên văn bằng khóa thợ: `..`, `\\`, NUL, tên thiết bị Windows, tệp có trong thư mục bộ mà không ghi trong SHA256SUMS, liên
kết tượng trưng trỏ ra ngoài, Range, tệp lớn; khóa thợ ở các tuyến tệp khác của cửa (gói mã…) vẫn 403 do chính bản Rust trả; thiết bị thợ
bị thu hồi → 401 ở cửa. Dùng lại máy chủ + dữ liệu của test_cua_rust_tep.py."""

import hashlib
import http.client
import os
from pathlib import Path

import pytest

from . import so_cua
from .test_cua_rust import _h
from .test_cua_rust_tep import BAN_THO, BAN_THO_CU, BO_THO, _ghi, _ke_tho, _so, may  # noqa: F401 — may là fixture


def _tho(kh, duong, dau):
    """GET đường dẫn nguyên văn (httpx chuẩn hóa `..`; http.client thì không) → (mã, header, thân)."""
    noi = http.client.HTTPConnection(kh.base_url.host, kh.base_url.port, timeout=60)
    try:
        noi.request('GET', duong, headers={**so_cua.CUNG_HOST, **dau})
        r = noi.getresponse()
        return r.status, {k.lower(): v for k, v in r.getheaders() if k.lower() not in so_cua.BO_HEADER}, r.read()
    finally:
        noi.close()


def _goc_bo(may):
    return Path(may.cau_hinh.package_dir) / 'ban_tho'


def _bo_moi(may, tep):
    """Đặt thêm một bộ (không đổi HIEN_TAI) → bản."""
    k = _ke_tho(tep)
    ban = hashlib.sha256(k).hexdigest()[:12]
    for t, nd in tep.items():
        _ghi(_goc_bo(may) / ban / t, nd)
    _ghi(_goc_bo(may) / ban / 'SHA256SUMS', k)
    return ban


def test_duong_dan_tho_khong_ra_ngoai_bo(may):
    goc = _goc_bo(may)
    for p in (goc / 'bi_mat.txt', goc / BAN_THO / 'ngoai_ke.txt', goc.parent / 'bi_mat.txt'):
        _ghi(p, b'BI MAT')
    t = f'/api/v1/tho/ban-rust/{BAN_THO}/tep'
    ds = [f'{t}/..', f'{t}/../HIEN_TAI', f'{t}/..%2FHIEN_TAI', f'{t}/..\\HIEN_TAI', f'{t}/..\\..\\bi_mat.txt', f'{t}/%2e%2e', f'{t}/.', f'{t}/',
          f'{t}/banin.exe/', f'{t}/banin.exe/..', f'{t}/banin.exe::$DATA', f'{t}/banin.exe:x', f'{t}/BANIN.EXE', f'{t}/banin.exe.',
          f'{t}/banin.exe%20', f'{t}/banin.exe%00', f'{t}/NUL', f'{t}/CON', f'{t}/COM1', f'{t}/nul.exe', f'{t}/ngoai_ke.txt', f'{t}/sha256sums',
          f'{t}/HIEN_TAI', f'{t}/C:\\Windows\\win.ini', f'{t}/\\\\may\\chia\\x', f'{t}/bi_mat.txt', f'{t}/{"a" * 3000}', f'{t}/~', f'{t}/*',
          f'{t}/banin.exe?x=1', f'{t}/banin.exe?ten=../bi_mat.txt',
          '/api/v1/tho/ban-rust/../tep/bi_mat.txt', '/api/v1/tho/ban-rust/./tep/banin.exe', '/api/v1/tho/ban-rust/%2e%2e/tep/bi_mat.txt',
          '/api/v1/tho/ban-rust/..\\ban_tho/tep/bi_mat.txt', f'/api/v1/tho/ban-rust/{BAN_THO}%00/tep/banin.exe',
          f'/api/v1/tho/ban-rust/{BAN_THO}%0A/tep/banin.exe', f'/api/v1/tho/ban-rust/{BAN_THO} /tep/banin.exe'.replace(' ', '%20'),
          f'/api/v1/tho/ban-rust/{BAN_THO}./tep/banin.exe', f'/api/v1/tho/ban-rust/{BAN_THO.upper()}/tep/SHA256SUMS',
          f'/api/v1/tho/ban-rust/{BAN_THO}/../{BAN_THO}/tep/banin.exe', '/api/v1/tho/ban-rust//tep/banin.exe', '/api/v1/tho/ban-rust/',
          '/api/v1/tho/ban-rust/HIEN_TAI', f'/api/v1/tho/ban-rust/{BAN_THO}', f'/api/v1/tho/ban-rust/{BAN_THO}/tep',
          f'/api/v1/tho/ban-rust/{BAN_THO}/SHA256SUMS', f'/api/v1/tho//ban-rust/{BAN_THO}/tep/banin.exe', '/api/v1/tho/ban-rust?ban=..',
          f'/api/v1/tho/ban-rust/{BAN_THO_CU}/tep/NGUON', f'/api/v1/tho/ban-rust/{BAN_THO_CU}/tep/banin.exe']
    lech, ma = [], {}
    for ten in ('tho', 'admin'):
        dau = _h(may.nguoi[ten])
        for d in ds:
            a, b = _tho(may.py, d, dau), _tho(may.rs, d, dau)
            assert b'BI MAT' not in a[2] and b'BI MAT' not in b[2], d
            lech += [(ten, d[:120], a[0], b[0])] if a != b else []
            ma[d] = b[0]
    assert not lech, lech
    duoc = {d for d, m in ma.items() if m == 200}
    assert duoc == {f'{t}/banin.exe?x=1', f'{t}/banin.exe?ten=../bi_mat.txt', '/api/v1/tho/ban-rust?ban=..'}, duoc
    # tệp thật của bộ vẫn tải được bằng khóa thợ, do chính bản Rust phát
    r = may.rs.get(f'{t}/banin-tho.exe', headers=_h(may.nguoi['tho']))
    assert (r.status_code, r.headers.get('x-banin-cua'), r.content) == (200, 'rust', BO_THO['banin-tho.exe'])


def test_khoa_tho_o_tuyen_tep_khac_cua_cua_van_403(may):
    """Khóa thợ chỉ thêm đúng hai tuyến: gói mã, tệp của đơn / sổ theo dõi, tải báo cáo ở cửa Rust vẫn 403 như Python — bản Rust tự trả.
    Ba tuyến tệp có ghi nhật ký xem giấy tờ (BM-7, #875: tệp đơn, ảnh đơn đang mở, PDF sổ theo dõi) là tuyến ghi — mặc định Python trả."""
    dau = _h(may.nguoi['tho'])
    ghi = {'/api/v1/don/1/tep/don', '/api/v1/don-mo/1/anh/truoc', '/api/v1/so-theo-doi/1/ho-so/tep/1'}
    for d in ('/api/v1/goi-ma/BaNin', '/api/v1/goi-ma/BaNin/tep/ma-1.zip', '/api/v1/goi-ma/BaNin_RaSoat', '/api/v1/don/1/tep/don',
              '/api/v1/don-mo/1/anh/truoc', '/api/v1/so-theo-doi/1/ho-so/tep/1', '/api/v1/dia-ban', '/api/v1/quan-tri/may-tho',
              '/api/v1/quan-tri/nguoi-dung'):
        b, kq = _so(may, d, dau)
        cua = None if d in ghi else 'rust'
        assert kq == [] and (b.status_code, b.json()['ma'], b.headers.get('x-banin-cua')) == (403, 'khong_du_quyen', cua), d
    for d in ('/api/v1/tho/ban-rust', f'/api/v1/tho/ban-rust/{BAN_THO}/tep/SHA256SUMS'):
        b, kq = _so(may, d, dau)
        assert kq == [] and (b.status_code, b.headers.get('x-banin-cua')) == (200, 'rust'), d
        for ten, ma in (('nv', 403), ('web', 403), ('khoa', 403), ('het_han', 401), (None, 401)):
            b, kq = _so(may, d, _h(may.nguoi[ten]) if ten else {})
            assert kq == [] and (b.status_code, b.headers.get('x-banin-cua')) == (ma, 'rust'), (d, ten)
        b, kq = _so(may, d, {'Authorization': 'Bearer ' + 'x' * 43})
        assert kq == [] and b.status_code == 401, d


def test_thiet_bi_tho_bi_thu_hoi_thi_cua_tra_401(may):
    admin = _h(may.nguoi['admin'])
    r = may.py.post('/api/v1/quan-tri/may-tho', json={'ten': 'Máy thợ sắp thu hồi'}, headers=admin)
    assert r.status_code == 200, r.text
    dau, tb = {'Authorization': f'Bearer {r.json()["khoa"]}'}, r.json()['thiet_bi']['id']
    hai = ('/api/v1/tho/ban-rust', f'/api/v1/tho/ban-rust/{BAN_THO}/tep/banin.exe')
    for d in hai:
        b, kq = _so(may, d, dau)
        assert kq == [] and (b.status_code, b.headers.get('x-banin-cua')) == (200, 'rust'), d
    assert may.py.post(f'/api/v1/quan-tri/thiet-bi/{tb}/thu-hoi', headers=admin).status_code == 200
    for d in hai:
        b, kq = _so(may, d, dau)
        assert kq == [] and (b.status_code, b.json()['ma'], b.headers.get('x-banin-cua')) == (401, 'chua_dang_nhap', 'rust'), d


def test_range_va_tep_lon(may):
    nd = os.urandom(1 << 20) * 24
    ban = _bo_moi(may, {**BO_THO, 'banin-ocr.exe': nd})
    d, dau = f'/api/v1/tho/ban-rust/{ban}/tep/banin-ocr.exe', _h(may.nguoi['tho'])
    b, kq = _so(may, d, dau)
    assert kq == [] and (b.status_code, b.headers.get('x-banin-cua'), b.headers['content-length']) == (200, 'rust', str(len(nd)))
    assert hashlib.sha256(b.content).hexdigest() == hashlib.sha256(nd).hexdigest()
    for khoang, ma in (('bytes=0-9', 206), (f'bytes={len(nd) - 5}-', 206), (f'bytes={len(nd)}-', 416), ('bytes=-7', 206), ('bytes=5-2', None),
                       ('bytes=18446744073709551616-', None), ('x', None)):
        b, kq = _so(may, d, {**dau, 'Range': khoang})
        assert kq == [] and 'x-banin-cua' not in b.headers, khoang           # có Range: cửa nhường Python, trả lời y như Python
        assert ma is None or b.status_code == ma, (khoang, b.status_code)
        assert len(b.content) <= 10 or b.status_code != 206, khoang


def test_lien_ket_trong_bo_tro_ra_ngoai(may):
    """Tên ghi trong SHA256SUMS mà là liên kết tượng trưng trỏ ra ngoài thư mục bộ: cả hai bản coi bộ là hỏng (404), không phát tệp đó."""
    ban = _bo_moi(may, {**BO_THO, 'lk.txt': b'BI MAT'})
    lk = _goc_bo(may) / ban / 'lk.txt'
    dau = _h(may.nguoi['tho'])
    b, kq = _so(may, f'/api/v1/tho/ban-rust/{ban}/tep/lk.txt', dau)
    assert kq == [] and b.status_code == 200                                 # tệp thường: phát
    lk.unlink()
    try:
        os.symlink(may.tm / 'bi_mat.txt', lk)
    except OSError:
        _ghi(lk, b'BI MAT')
        pytest.skip('máy này không tạo được liên kết tượng trưng (Windows cần Developer Mode)')
    try:
        for ten in ('lk.txt', 'banin.exe', 'SHA256SUMS'):
            b, kq = _so(may, f'/api/v1/tho/ban-rust/{ban}/tep/{ten}', dau)
            assert kq == [] and b.status_code == 404 and b'BI MAT' not in b.content and b.headers.get('x-banin-cua') == 'rust', ten
    finally:
        lk.unlink(missing_ok=True)
        _ghi(lk, b'BI MAT')


def test_hien_tai_va_nguon_la_nhu_python(may):
    """HIEN_TAI có khoảng trắng kiểu `str.strip()` / byte lạ, NGUON dạng lạ (bản Rust nhường khi có ký tự điều khiển / ngoài ASCII): trả lời
    qua cửa trùng bản Python từng byte."""
    goc, dau = _goc_bo(may), _h(may.nguoi['tho'])
    ban = BAN_THO.encode()
    lech = []
    try:
        for nd, ma in ((b' \t' + ban + b'\x0b\x0c\r\n', 200), (b'\x1c\x1d\x1e\x1f' + ban + b'\x1f', 200), (ban, 200), (ban + b'\n\n', 200),
                       (ban.upper(), 404), (b'\xff' + ban, 404), (ban + b'\xc2\xa0', 404), (ban + b'\x00', 404), (b'', 404), (b'\n', 404),
                       (b'../' + ban, 404), (ban + b'\n' + ban, 404), (b'0' * 12, 404), (BAN_THO_CU.encode() + b'\n', 200)):
            _ghi(goc / 'HIEN_TAI', nd)
            b, kq = _so(may, '/api/v1/tho/ban-rust', dau)
            lech += [('HIEN_TAI', nd, kq, b.status_code)] if kq or b.status_code != ma else []
        (goc / 'HIEN_TAI').unlink()
        b, kq = _so(may, '/api/v1/tho/ban-rust', dau)
        lech += [('không HIEN_TAI', kq, b.status_code)] if kq or b.status_code != 404 else []
        _ghi(goc / 'HIEN_TAI', ban + b'\n')
        for nd, rust in ((b'commit=c1\ncay_rust=r1\n', True), (b'', True), (b'=x\n = \ncommit\n', True), (b'commit=a"b\\c\td \n', True),
                         (b'commit=c1\ncommit=c2\r\ncay_rust = r = 2 \n', True), (b'\xff\xfe', True), (b'commit=\xc3\xa1\n', False),
                         (b'commit=c\x01\n', False), (b'commit=c\x1f\n', False), (b'commit=c\x7f\n', False), (b'commit=c\n\x0c', False)):
            _ghi(goc / BAN_THO / 'NGUON', nd)
            b, kq = _so(may, '/api/v1/tho/ban-rust', dau)
            if kq or b.status_code != 200 or (b.headers.get('x-banin-cua') == 'rust') != rust:
                lech.append(('NGUON', nd, kq, b.status_code, b.headers.get('x-banin-cua')))
        (goc / BAN_THO / 'NGUON').unlink()                      # NGUON ghi trong SHA256SUMS mà không có tệp: bộ hỏng
        b, kq = _so(may, '/api/v1/tho/ban-rust', dau)
        lech += [('không NGUON', kq, b.status_code)] if kq or b.status_code != 404 else []
    finally:
        _ghi(goc / 'HIEN_TAI', ban + b'\n')
        _ghi(goc / BAN_THO / 'NGUON', BO_THO['NGUON'])
    assert not lech, lech


def test_ban_ke_dang_la_nhu_python(may):
    """SHA256SUMS dạng lạ đặt đúng tên thư mục (12 ký tự đầu sha256 của nó): cả hai bản coi bộ là hỏng (404) — `doc_ke` hai bên trùng nhau."""
    goc, dau = _goc_bo(may), _h(may.nguoi['tho'])
    dung = _ke_tho(BO_THO).decode()
    a = 'a' * 64
    lech = []
    for them, ma in (('', 200), (f'{a}  them.bin\n', 200), (f'{a}  them.bin', 200), (f'{a}  a..b-c_d.E\n', 200),
                     ('\n', 404), (f'{a}  them.bin\r\n', 404), (f'{a} *them.bin\n', 404), (f'{a}   them.bin\n', 404), (f'{a}  them.bin \n', 404),
                     (f'{a}\tthem.bin\n', 404), (f'{a}  x/them.bin\n', 404), (f'{a}  x\\them.bin\n', 404), (f'{a}  ..\n', 404),
                     (f'{a}  .them\n', 404), (f'{a}  -them\n', 404), (f'{a}  SHA256SUMS\n', 404), (f'{a}  banin.exe\n', 404),
                     (f'{a.upper()}  them.bin\n', 404), (f'{a}0  them.bin\n', 404), (f'{a[:63]}  them.bin\n', 404), (f'{a}  tên.bin\n', 404),
                     (f'{a}  them.bin\x00\n', 404), (f' {a}  them.bin\n', 404), (f'{a}  them:x\n', 404), (f'{a}  them bin\n', 404)):
        k = (dung + them).encode()
        ban = hashlib.sha256(k).hexdigest()[:12]
        for t, nd in {**BO_THO, 'them.bin': b'them', 'a..b-c_d.E': b'e'}.items():
            _ghi(goc / ban / t, nd)
        _ghi(goc / ban / 'SHA256SUMS', k)
        for ten in ('SHA256SUMS', 'banin-tho.exe'):
            b, kq = _so(may, f'/api/v1/tho/ban-rust/{ban}/tep/{ten}', dau)
            if kq or b.status_code != ma or b.headers.get('x-banin-cua') != 'rust':
                lech.append((them, ten, kq, b.status_code, b.headers.get('x-banin-cua')))
    # thiếu một trong hai nhị phân bắt buộc; bản kê đúng dạng nhưng đặt sai tên thư mục; BOM
    for k, ten_tm in ((''.join(d + '\n' for d in dung.split('\n') if d and 'banin-tho-nen.exe' not in d).encode(), None),
                      (dung.encode(), 'abcdef012345'), (b'\xef\xbb\xbf' + dung.encode(), None)):
        ban = ten_tm or hashlib.sha256(k).hexdigest()[:12]
        for t, nd in BO_THO.items():
            _ghi(goc / ban / t, nd)
        _ghi(goc / ban / 'SHA256SUMS', k)
        b, kq = _so(may, f'/api/v1/tho/ban-rust/{ban}/tep/SHA256SUMS', dau)
        lech += [(ban, kq, b.status_code)] if kq or b.status_code != 404 else []
    assert not lech, lech


def test_chua_dat_goi_ma(may):
    import dataclasses
    for goi in ('', str(may.tm / 'khong_co')):
        py, rs = may.bat(dataclasses.replace(may.cau_hinh, package_dir=goi))
        for d in ('/api/v1/tho/ban-rust', f'/api/v1/tho/ban-rust/{BAN_THO}/tep/banin.exe'):
            b, kq = _so(may, d, _h(may.nguoi['tho']), py, rs)
            assert kq == [] and (b.status_code, b.json()['ma'], b.headers.get('x-banin-cua')) == (404, 'khong_co', 'rust'), (goi, d)
