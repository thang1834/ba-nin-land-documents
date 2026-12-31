"""Cửa Rust: tuyến phát tệp (rust/crates/may_chu/src/tep/) trả lời trùng từng byte bản Python — bản web /lam-viec, trang đầu, bản app,
gói mã, tệp / ảnh của đơn, PDF hồ sơ của sổ theo dõi, tệp kho cho máy thợ; Range để Python; tệp đóng khi người tải ngắt. Dữ liệu CSDL như
test_cua_rust.py (_du_lieu), thêm tệp trong kho, bản dựng giả, bản app, gói mã. Bỏ qua khi chưa dựng nhị phân."""

import dataclasses
import hashlib
import http.client
import json
import os
import re
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from pathlib import Path

import httpx
import pytest
from sqlalchemy import func, select, text
from sqlalchemy.orm import sessionmaker

from trung_tam import mo_hinh as M
from trung_tam.cau_hinh import Config

from . import http_that, so_cua
from .test_cua_rust import GOC, NGUON_APP, NGUON_LA, Cua, _du_lieu, _h, _id, _nhi_phan

INDEX = '<!doctype html>\r\n<html><head><base href="/"><script src="./assets/a-1.js"></script></head><body>Ấ</body></html>\n'
SHA = [f'{i:064x}' for i in range(10)]                  # tep.sha256 của _du_lieu: SHA[1]…SHA[6]
NOI_DUNG = {1: b'%PDF-1.4 ' + bytes(range(256)) * 600, 2: b'%PDF gt', 3: b'\x89PNG\r\n\x1a\nanh', 4: b'\xff\xd8\xff\xe0jpeg',
            5: b'\xff\xd8\xffsau', 6: b'\xff\xd8\xff\xdbcho'}

# bộ nhị phân Rust của máy thợ (trung_tam/ban_tho.py, 28/11/2026): bộ đang phát (NGUON có khoảng trắng / CR / dòng lạ) + một bộ cũ còn giữ
BO_THO = {'banin-tho.exe': b'MZ tho' * 20000, 'banin-tho-nen.exe': b'MZ nen', 'banin.exe': b'MZ banin', 'NGUON': b'commit = c1 \r\ncay_rust=r1\nx\n'}
BO_THO_CU = {'banin-tho.exe': b'MZ tho 0', 'banin-tho-nen.exe': b'MZ nen 0'}


def _ke_tho(tep):
    return ''.join(f'{hashlib.sha256(b).hexdigest()}  {t}\n' for t, b in tep.items()).encode()


BAN_THO, BAN_THO_CU = (hashlib.sha256(_ke_tho(t)).hexdigest()[:12] for t in (BO_THO, BO_THO_CU))


def _ghi(p, nd):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(nd)


def _kho(goc, i, nd):
    _ghi(goc / SHA[i][:2] / SHA[i][2:4] / SHA[i], nd)


def _thu_muc(tm):
    """Bản dựng, bản dựng cũ, kho tệp, bản app, gói mã giả."""
    dist, cu, kho, ban, goi = (tm / x for x in ('dist', 'cu', 'kho', 'ban_app', 'goi_ma'))
    for ten, nd in (('index.html', INDEX.encode()), ('dau_nguon.txt', b'abc123DEF456789'), ('assets/a-1.js', b'console.log(1)\n' * 9000),
                    ('assets/b.css', b'a{}'), ('assets/c.woff2', b'wf'), ('favicon.ico', b'\0ico'), ('robots.txt', b'x'), ('logo.svg', b'<svg/>'),
                    ('LICENSE', b'mit'), ('sub/x.json', b'{}'), ('.an', b'an'), ('a.b.c.JS', b'1')):
        _ghi(dist / ten, nd)
    (dist / 'trong').mkdir()
    _ghi(cu / 'assets' / 'cu-9.js', b'cu')
    _ghi(tm / 'bi_mat.txt', b'BI MAT')
    for i, nd in NOI_DUNG.items():
        _kho(kho, i, nd)
    exe, apk = b'MZ' + b'\0' * 70000, b'PK apk'
    _ghi(ban / 'windows-x86_64' / 'BaNin_0.2.0_x64-setup.exe', exe)
    _ghi(ban / 'windows-x86_64' / 'ban.json', json.dumps({'ban': '0.2.0', 'tep': 'BaNin_0.2.0_x64-setup.exe', 'chu_ky': 'SIG==', 'ghi_chu': 'Ghi "chú" Ấ\n',
                                                          'luc': '2026-11-24T10:00:00+07:00'}, ensure_ascii=False).encode())
    _ghi(ban / 'windows-x86_64-thu' / 'BaNin_0.3.0_x64-setup.exe', exe)                               # kênh thử (VH-7): bản 0.3.0 chưa lên ổn định
    _ghi(ban / 'windows-x86_64-thu' / 'ban.json', json.dumps({'ban': '0.3.0', 'tep': 'BaNin_0.3.0_x64-setup.exe', 'chu_ky': 'SIG-THU==',
                                                              'luc': '2026-11-28T10:00:00+07:00'}).encode())
    _ghi(ban / 'android-apk' / 'BaNinQuet-1.10.apk', apk)
    _ghi(ban / 'android-apk' / 'ban.json', json.dumps({'ban': 'v1.10', 'tep': 'BaNinQuet-1.10.apk', 'sha256': 'ab' * 32, 'co': len(apk), 'ghi_chu': None}).encode())
    _ghi(ban / 'mac-x' / 'ban.json', b'{"ban": "1", "tep": "a.dmg", "co": 5}')                       # cỡ lệch
    _ghi(ban / 'mac-x' / 'a.dmg', b'dmg')
    _ghi(ban / 'linux-x' / 'ban.json', b'{"ban": "1", "tep": "../a"}')                               # tên lạ: nhường
    for ten in ('ma-1.zip', 'py-1.zip', 'rs.zip'):
        _ghi(goi / 'BaNin' / ten, ten.encode() * 100)
    _ghi(goi / 'BaNin' / 'goi.json', json.dumps({
        'loai': 'BaNin', 'ma_nguon': 'abc1234', 'phien_ban_sha': 'f' * 40, 'luc': '2026-11-24', 'thua': [1],
        'ma': {'tep': 'ma-1.zip', 'sha256': 'a' * 64, 'co': 300, 'chu_ky': 'k1', 'khac': 1},
        'python': {'tep': 'py-1.zip', 'sha256': 'b' * 64, 'co': 300, 'chu_ky': 'k2', 'dau': 'd' * 8},
        'rust': {'tep': 'rs.zip', 'chu_ky': 'k3', 'co': None}}, ensure_ascii=False).encode())
    _ghi(goi / 'BaNin_RaSoat' / 'goi.json', b'{"loai": "BaNin_RaSoat", "phien_ban_sha": "x", "ma": {"tep": "m.zip", "chu_ky": "k"}}')
    _ghi(goi / 'BaNin_Drive' / 'goi.json', b'{"loai": "BaNin_Drive", "ma_nguon": 1.5, "phien_ban_sha": "x", "ma": {"tep": "m.zip", "chu_ky": "k"}, '
                                           b'"python": {"tep": "m.zip", "chu_ky": "k"}}')                # số thực: nhường
    _ghi(goi / 'BaNin_Drive' / 'm.zip', b'm')
    for bo, ban_tho in ((BO_THO, BAN_THO), (BO_THO_CU, BAN_THO_CU)):      # không đặt tên `ban`: đè thư mục bản app trả ở dưới (kiểm chéo 28/11)
        for t, nd in bo.items():
            _ghi(goi / 'ban_tho' / ban_tho / t, nd)
        _ghi(goi / 'ban_tho' / ban_tho / 'SHA256SUMS', _ke_tho(bo))
    _ghi(goi / 'ban_tho' / 'HIEN_TAI', f'{BAN_THO}\n'.encode())
    return dict(web_dist=str(dist), old_web_dist=str(cu), file_store=str(kho), app_version_dir=str(ban), package_dir=str(goi))


class May:
    pass


@pytest.fixture(scope='module')
def may(engine_thu, url_thu, tmp_path_factory):
    if not _nhi_phan():
        pytest.skip('chưa dựng nhị phân banin-may-chu (cargo build trong rust/)')
    if http_that.bat():
        pytest.skip('chế độ HTTP thật dùng máy chủ khác')
    tm = tmp_path_factory.mktemp('cua_rust_tep')
    m = May()
    m.tm = tm
    m.cau_hinh = Config(db_url=url_thu, google_web_client_id='thu-web', **_thu_muc(tm))
    m.cum = http_that.CumMayChu(tm)
    m.ds_cua = []
    ten = http_that.kiem_csdl_thu(url_thu)
    http_that.don_bang(engine_thu, ten)
    m.nha_may = sessionmaker(bind=engine_thu, expire_on_commit=False)

    def bat(cau_hinh):
        """Máy chủ Python của cấu hình này + một cửa trước nó → (httpx Python, httpx cửa)."""
        bien = http_that.bien_may_chu(cau_hinh, tm)
        c = Cua(m.cum.cong(cau_hinh), bien, tm / f'cua_{len(m.ds_cua)}.log')
        m.ds_cua.append(c)
        return (httpx.Client(base_url=f'http://127.0.0.1:{m.cum.cong(cau_hinh)}', headers=so_cua.CUNG_HOST, timeout=60, limits=httpx.Limits(max_keepalive_connections=20, keepalive_expiry=1.0)),
                httpx.Client(base_url=c.goc, headers=so_cua.CUNG_HOST, timeout=60, limits=httpx.Limits(max_keepalive_connections=20, keepalive_expiry=1.0)))
    m.bat = bat
    try:
        with m.nha_may.begin() as p:
            m.nguoi = _du_lieu(p)
            db = p.execute(select(M.Locality.id).order_by(M.Locality.id)).scalars().all()
            nv = p.get(M.Device, m.nguoi['nv']['tb']).nguoi_dung_id
            for anh in ({'truoc': {'sha256': SHA[3]}, 'sau': {'sha256': SHA[4], 'luc': 'x'}, 'chu_ky': {'sha256': SHA[9]}},
                        {'truoc': {'sha256': SHA[5]}, 'sau': 'x', 'chu_ky': {'tep_id': 1}}, ['truoc'], 'x', None):
                p.add(M.OpenForm(dia_ban_id=db[4], nguoi_dung_id=nv, anh=anh, ket_qua={}))          # nv được sửa ở db[4]
        m.py, m.rs = bat(m.cau_hinh)
        yield m
    finally:
        for c in m.ds_cua:
            c.dong()
        m.cum.dong()
        http_that.don_bang(engine_thu, ten)


def _so(m, duong, dau, py=None, rs=None):
    """Python rồi cửa → (trả lời cửa, chỗ lệch kể cả từng byte thân)."""
    a, b = (py or m.py).get(duong, headers=dau), (rs or m.rs).get(duong, headers=dau)
    if a.status_code == b.status_code == 500 and 'x-banin-cua' not in b.headers:
        return b, []                                     # lỗi không lường trước của Python, cửa chuyển nguyên: mã lỗi ngẫu nhiên mỗi lần
    return b, so_cua.so(a, b) or (['byte'] if a.content != b.content else [])


KHONG_DANG_NHAP = ['/', '/?ghep=abc', '/lam-viec', '/lam-viec/', '/lam-viec/index.html', '/lam-viec/ra_soat_ocr', '/lam-viec/quan_tri/tt_nguoi',
                   '/lam-viec/assets/a-1.js', '/lam-viec/assets/b.css', '/lam-viec/assets/c.woff2', '/lam-viec/favicon.ico', '/lam-viec/robots.txt',
                   '/lam-viec/logo.svg', '/lam-viec/LICENSE', '/lam-viec/sub/x.json', '/lam-viec/.an', '/lam-viec/a.b.c.JS', '/lam-viec/trong',
                   '/lam-viec/trong/', '/lam-viec/sub', '/lam-viec/assets/cu-9.js', '/lam-viec/assets/khong.js', '/lam-viec/khong.png',
                   '/lam-viec/..%2Fbi_mat.txt', '/lam-viec/a/..%2F..%2Fbi_mat.txt', '/lam-viec//x', '/lam-viec/x.', '/lam-viec/%41',
                   '/api/v1/ban-app/windows-x86_64', '/api/v1/ban-app/windows-x86_64?ban=0.1.9', '/api/v1/ban-app/windows-x86_64?ban=0.2.0',
                   '/api/v1/ban-app/windows-x86_64?ban=v0.10', '/api/v1/ban-app/windows-x86_64?ban=x', '/api/v1/ban-app/windows-x86_64?ban=1&ban=2',
                   '/api/v1/ban-app/windows-x86_64?ban=+0.2.0', '/api/v1/ban-app/windows-x86_64?ban=%200.2.0%20', '/api/v1/ban-app/windows-x86_64?ban',
                   '/api/v1/ban-app/windows-x86_64?ban=0002.0.0', '/api/v1/ban-app/windows-x86_64?ban=0.2.0%00', '/lam-viec/assets/a-1.js?v=1',
                   '/api/v1/ban-app/android-apk?ban=1.9', '/api/v1/ban-app/android-apk?ban=1.10', '/api/v1/ban-app/mac-x', '/api/v1/ban-app/linux-x',
                   '/api/v1/ban-app/khong-co', '/api/v1/ban-app/SAI', '/api/v1/ban-app/windows-x86_64/tep/BaNin_0.2.0_x64-setup.exe',
                   '/api/v1/ban-app/windows-x86_64/tep/khac.exe', '/api/v1/ban-app/android-apk/tep/BaNinQuet-1.10.apk', '/api/v1/ban-app/mac-x/tep/a.dmg',
                   '/api/v1/ban-app/windows-x86_64/bo-cai', '/api/v1/ban-app/android-apk/bo-cai', '/api/v1/ban-app/khong-co/bo-cai',
                   '/api/v1/ban-app/windows-x86_64?ban=0.1.9&kenh=thu', '/api/v1/ban-app/windows-x86_64?ban=0.3.0&kenh=thu',
                   '/api/v1/ban-app/windows-x86_64?ban=0.1.9&kenh=on_dinh', '/api/v1/ban-app/windows-x86_64?kenh=', '/api/v1/ban-app/android-apk?ban=1.9&kenh=thu',
                   '/api/v1/ban-app/windows-x86_64-thu?ban=0.1.9', '/api/v1/ban-app/windows-x86_64-thu/bo-cai',
                   '/api/v1/ban-app/windows-x86_64-thu/tep/BaNin_0.3.0_x64-setup.exe',
                   '/api/v1/goi-ma/BaNin', f'/api/v1/tho/tep/{SHA[1]}']


def _dang_nhap(m):
    """Các tuyến cần đăng nhập, theo id trong CSDL thử."""
    don, don_mo, td = _id(m, M.RegistrationForm), _id(m, M.OpenForm), _id(m, M.ParcelTracking)
    with m.nha_may() as p:
        tep = p.execute(select(M.DossierFile.id)).scalars().all()
    ds = ['/api/v1/goi-ma/BaNin', '/api/v1/goi-ma/BaNin_RaSoat', '/api/v1/goi-ma/BaNin_Drive', '/api/v1/goi-ma/Khac', '/api/v1/goi-ma/BaNin/tep/ma-1.zip',
          '/api/v1/goi-ma/BaNin/tep/rs.zip', '/api/v1/goi-ma/BaNin/tep/khong.zip', '/api/v1/goi-ma/BaNin_Drive/tep/m.zip',
          *[f'/api/v1/tho/tep/{s}' for s in (SHA[1], SHA[6], SHA[9], 'A' * 64, 'x')]]
    ds += ['/api/v1/tho/ban-rust', *[f'/api/v1/tho/ban-rust/{BAN_THO}/tep/{t}' for t in (*BO_THO, 'SHA256SUMS', 'CURRENT', 'khac.exe', '.', 'NGUON.')],
           f'/api/v1/tho/ban-rust/{BAN_THO_CU}/tep/banin-tho.exe', f'/api/v1/tho/ban-rust/{BAN_THO_CU}/tep/banin.exe',
           f'/api/v1/tho/ban-rust/{"0" * 12}/tep/banin.exe', f'/api/v1/tho/ban-rust/{BAN_THO.upper()}/tep/banin.exe', '/api/v1/tho/ban-rust/x/tep/y']
    ds += [f'/api/v1/don/{i}/tep/{loai}' for i in [*don, 999999999] for loai in ('don', 'cccd', 'chu_ky', 'truoc', 'sau', 'chu_ky_cho', 'khac')]
    ds += [f'/api/v1/don-mo/{i}/anh/{loai}' for i in [*don_mo, 999999999] for loai in ('truoc', 'sau', 'chu_ky', 'khac')]
    ds += [f'/api/v1/so-theo-doi/{i}/ho-so/tep/{t}' for i in [*td, 999999999] for t in [*tep, 999999999]]
    return ds


def test_moi_tuyen_tep_trung_tung_byte(may):
    lech, cua = [], {}
    for dau in ({}, {'Origin': NGUON_APP}, {'Origin': NGUON_LA}, {'X-Forwarded-Proto': 'https'}, {'X-Forwarded-Proto': 'ws , x'}, {'X-Forwarded-Proto': 'wss'}):
        for d in KHONG_DANG_NHAP:
            b, kq = _so(may, d, dau)
            lech += [(dau, d, kq)] if kq else []
            if b.headers.get('x-banin-cua') == 'rust':
                cua.setdefault(re.sub(r'/\d+(?=/|$)', '/{id}', d.partition('?')[0]), set()).add(b.status_code)
    for ten in ('admin', 'nv', 'nv2', 'nv3', 'web', 'tho', 'khoa', 'het_han', None):
        for d in _dang_nhap(may):
            b, kq = _so(may, d, _h(may.nguoi[ten]) if ten else {})
            lech += [(ten, d, kq)] if kq else []
            if b.headers.get('x-banin-cua') == 'rust':
                cua.setdefault(re.sub(r'/\d+(?=/|$)', '/{id}', d.partition('?')[0]), set()).add(b.status_code)
    assert not lech, ' ; '.join(map(str, lech[:20]))
    # mọi tuyến trong bảng tuyến tệp thật sự do bản Rust trả lời thành công (200 / 204 / 307) ít nhất một lần
    # tuyến có ghi nhật ký (`, ghi)` — mặc định Python ở công tắc): tải báo cáo ở test_cua_rust_bao_cao.py; xem giấy tờ (BM-7) ở
    # test_xem_giay_to_ghi_nhat_ky_nhu_python dưới và test_cua_rust_tiep_nhan_anh.py
    bang = [d for d, cach in re.findall(r'tuyen_tep!\("([^"]+)",\s*[\w:]+\s*(?:,\s*(\w+))?\)', (GOC / 'rust/crates/may_chu/src/tep/mod.rs')
                                       .read_text('utf-8')) if cach != 'ghi' and d not in (
        '/api/v1/tiep-nhan/{id}/trang/{id}/anh', '/api/v1/viec/{id}/anh/{chu}')]     # ảnh kế hoạch đổi tên: test_cua_rust_tho_tep.py
    mau = [re.compile('^' + re.sub(r'\\\{(id|chu)\\\}', '[^/]+', re.escape(t)).replace(r'\{\*\}', '.*') + '$') for t in bang]
    co = {t for t, r in zip(bang, mau) if any(r.match(d.replace('{id}', '1')) and ma & {200, 204, 307} for d, ma in cua.items())}
    assert co == set(bang), set(bang) - co
    for d in ('/lam-viec/assets/a-1.js', '/lam-viec/assets/b.css', '/lam-viec/LICENSE', '/lam-viec/assets/cu-9.js', '/api/v1/ban-app/android-apk/tep/BaNinQuet-1.10.apk'):
        assert may.rs.get(d).headers.get('x-banin-cua') == 'rust', d               # tệp của bản dựng / bộ cài do bản Rust phát


def test_range_va_head_de_python(may):
    for d, dau in (('/lam-viec/assets/a-1.js', {'Range': 'bytes=0-9'}), ('/lam-viec/assets/a-1.js', {'Range': 'bytes=999999999-'}),
                   ('/api/v1/ban-app/windows-x86_64/tep/BaNin_0.2.0_x64-setup.exe', {'Range': 'bytes=-5', 'If-Range': 'x'}),
                   (f'/api/v1/tho/tep/{SHA[1]}', {'Range': 'bytes=0-1,5-6', **_h(may.nguoi['admin'])})):
        b, kq = _so(may, d, dau)
        assert 'x-banin-cua' not in b.headers and kq in ([], ['header content-type', 'thân']), d   # nhiều khoảng: ranh giới ngẫu nhiên
    a, b = may.py.head('/lam-viec/'), may.rs.head('/lam-viec/')
    assert so_cua.so(a, b) == [] and 'x-banin-cua' not in b.headers
    # tuyến Response(bytes) của Python không nhận Range: cửa (bật tuyến ghi) trả cả tệp như Python — test_xem_giay_to_ghi_nhat_ky_nhu_python


XEM = ('/api/v1/don/{id}/tep/{chu}', '/api/v1/don-mo/{id}/anh/{chu}', '/api/v1/so-theo-doi/{id}/ho-so/tep/{id}')
DONG_XEM = text("SELECT nguoi_dung_id, thiet_bi_id, dia_ban_id, doi_tuong, doi_tuong_id, truoc::text, sau::text, email, nguon, ma FROM nhat_ky "
                "WHERE hanh_dong = 'xem_giay_to' ORDER BY id")


def _get_thu_lai(kh, d, dau):
    """GET xem giấy tờ, thử lại tối đa 3 lượt khi kết nối pool bị đóng giữa chừng
    (httpx.ReadError WinError 10054, Kiểm tổng #736): keep-alive hạn 1 giây vẫn còn
    khe đua lúc máy chủ đóng kết nối rỗi đúng lúc khách tái dùng. GET này idempotent
    và nhật ký xem_giay_to gộp theo người + đối tượng + loại giấy + giờ nên lượt
    thử lại không thêm dòng nhật ký trùng."""
    for lan in range(3):
        try:
            return kh.get(d, headers=dau)
        except httpx.ReadError:
            if lan == 2:
                raise
            time.sleep(0.2)


def test_get_thu_lai_khi_read_error():
    """Hồi quy Kiểm tổng #736: ReadError 10054 ở GET đầu thì thử lại, lỗi khác ném ngay."""
    class Khach:
        def __init__(self, loi):
            self.loi, self.so_lan = loi, 0

        def get(self, d, headers=None):
            self.so_lan += 1
            if self.so_lan == 1:
                raise self.loi
            return 'ok'

    yeu_cau = httpx.Request('GET', 'http://127.0.0.1/api/v1/don/1/tep/don')
    kh = Khach(httpx.ReadError('[WinError 10054] forcibly closed', request=yeu_cau))
    assert _get_thu_lai(kh, '/api/v1/don/1/tep/don', {}) == 'ok' and kh.so_lan == 2
    kh = Khach(httpx.ConnectError('từ chối', request=yeu_cau))
    with pytest.raises(httpx.ConnectError):
        _get_thu_lai(kh, '/api/v1/don/1/tep/don', {})
    assert kh.so_lan == 1


def _chay_xem(m, kh, ds):
    """Xóa dòng xem_giay_to (CSDL thử mới xóa được — lich_su_dang_don), gọi lần lượt `ds` → (trả lời, các dòng xem_giay_to mới)."""
    with m.nha_may.begin() as p:
        p.execute(text("SELECT set_config('banin.don_nhat_ky', 'on', true)"))
        p.execute(text("DELETE FROM nhat_ky WHERE hanh_dong = 'xem_giay_to'"))
    ra = [_get_thu_lai(kh, d, dau) for d, dau in ds]
    with m.nha_may() as p:
        return ra, [tuple(r) for r in p.execute(DONG_XEM)]


def test_xem_giay_to_ghi_nhat_ky_nhu_python(may):
    """BM-7: cửa bật tuyến ghi (`rust ghi *`) — tệp của đơn, ảnh đơn đang mở, PDF hồ sơ của sổ theo dõi: cùng trả lời từng byte và cùng
    các dòng nhật ký `xem_giay_to` (gộp theo người + đối tượng + loại giấy + giờ) như bản Python; cả PDF / ảnh của người khác."""
    cua = Cua(may.cum.cong(may.cau_hinh), {**http_that.bien_may_chu(may.cau_hinh, may.tm), 'BANIN_CUA_TAT': 'rust ghi *'}, may.tm / 'cua_xem.log')
    may.ds_cua.append(cua)
    mau = [re.compile('^' + re.sub(r'\\\{(id|chu)\\\}', '[^/]+', re.escape(t)) + '$') for t in XEM]
    duong = [d for d in _dang_nhap(may) if any(r.match(d) for r in mau)]
    ds = [(d, _h(may.nguoi[ten]) if ten else {}) for _ in range(2) for ten in ('nv', 'admin', 'nv2', 'khoa', None) for d in duong]
    ds += [(f'/api/v1/don/{_id(may, M.RegistrationForm)[0]}/tep/don', {'Range': 'bytes=0-1', **_h(may.nguoi['nv'])})]
    with httpx.Client(base_url=cua.goc, headers=so_cua.CUNG_HOST, timeout=60, limits=httpx.Limits(max_keepalive_connections=20, keepalive_expiry=1.0)) as rs:
        # Nhật ký gộp theo giờ: qua ranh giới giờ giữa lượt py và rs thì số dòng/giờ ghi
        # lệch nhau thật (Kiểm #731 đỏ test này) — chạy lại cả cặp một lần trong cùng giờ.
        for _ in range(2):
            gio_truoc = time.localtime().tm_hour
            ra_py, dong_py = _chay_xem(may, may.py, ds)
            ra_rs, dong_rs = _chay_xem(may, rs, ds)
            if time.localtime().tm_hour == gio_truoc:
                break
    # 500 cả hai phía mà cửa chuyển nguyên (Python lỗi với `anh` dạng lạ của dữ liệu gieo): mã lỗi ngẫu nhiên mỗi lần, như _number
    lech = [(d, kq) for (d, _), a, b in zip(ds, ra_py, ra_rs)
            if not (a.status_code == b.status_code == 500 and 'x-banin-cua' not in b.headers)
            and (kq := so_cua.so(a, b) or (['byte'] if a.content != b.content else []))]
    assert not lech, lech[:10]
    assert dong_py and dong_rs == dong_py, (dong_py, dong_rs)
    assert {x[3] for x in dong_py} == {'don_dkdd', 'don_mo', 'theo_doi_thua'}
    co = {t for t, r in zip(XEM, mau) for (d, _), b in zip(ds, ra_rs) if r.match(d) and b.status_code == 200 and b.headers.get('x-banin-cua') == 'rust'}
    assert co == set(XEM), set(XEM) - co                 # cả ba tuyến bản Rust tự trả lời (và tự ghi) ít nhất một lần
    assert len(dong_py) < sum(b.status_code == 200 for b in ra_py)    # lượt lặp lại trong giờ không thêm dòng


def _tho(kh, duong):
    """GET đường dẫn nguyên văn (httpx chuẩn hóa `..` / `.` trước khi gửi; http.client thì không) → (mã, header, thân)."""
    noi = http.client.HTTPConnection(kh.base_url.host, kh.base_url.port, timeout=60)
    try:
        noi.request('GET', duong, headers=so_cua.CUNG_HOST)
        r = noi.getresponse()
        return r.status, {k.lower(): v for k, v in r.getheaders() if k.lower() not in so_cua.BO_HEADER}, r.read()
    finally:
        noi.close()


def test_duong_dan_tho_khong_ra_ngoai_ban_dung(may):
    """`..`, `.`, `\\`, ổ đĩa, `::$DATA`, `/` cuối gửi nguyên văn: không ra ngoài thư mục bản dựng / bản app / gói mã, trả lời như Python."""
    lech = []
    for d in ('/lam-viec/../bi_mat.txt', '/lam-viec/assets/../../bi_mat.txt', '/lam-viec/./index.html', '/lam-viec/assets/./a-1.js', '/lam-viec/..',
              '/lam-viec/assets\\..\\..\\bi_mat.txt', '/lam-viec/assets/a-1.js/', '/lam-viec/index.html/', '/lam-viec/C:/Windows/win.ini',
              '/lam-viec/assets/a-1.js::$DATA', '/lam-viec/assets/..%2F..%2Fbi_mat.txt', '/lam-viec/assets', '/lam-viec/~x',
              '/api/v1/ban-app/windows-x86_64/tep/..', '/api/v1/ban-app/windows-x86_64/tep/ban.json', '/api/v1/ban-app/windows-x86_64/../android-apk/bo-cai',
              '/api/v1/ban-app/windows-x86_64/tep/.', f'/api/v1/tho/tep/{SHA[1]}/..', '/api/v1/goi-ma/BaNin/tep/goi.json'):
        a, b = _tho(may.py, d), _tho(may.rs, d)
        assert b'BI MAT' not in b[2], d
        lech += [(d, a[0], b[0])] if a != b else []
    assert not lech, lech


def test_dau_dieu_kien_khong_doi_tra_loi(may):
    """FileResponse của Starlette không làm 304 (If-None-Match / If-Modified-Since), không nén (không có GZipMiddleware): cửa cũng vậy."""
    r = may.py.get('/lam-viec/assets/a-1.js')
    lech = []
    for dau in ({'If-None-Match': r.headers['etag']}, {'If-None-Match': '*'}, {'If-Modified-Since': r.headers['last-modified']},
                {'If-Range': r.headers['etag']}, {'Accept-Encoding': 'gzip'}, {'Accept-Encoding': 'br'}):
        for d in ('/lam-viec/assets/a-1.js', '/lam-viec/', '/api/v1/ban-app/windows-x86_64/tep/BaNin_0.2.0_x64-setup.exe'):
            b, kq = _so(may, d, dau)
            assert b.headers.get('x-banin-cua') == 'rust' and b.status_code == 200, (dau, d)
            lech += [(dau, d, kq)] if kq else []
    assert not lech, lech


def test_nhieu_nguoi_tai_cung_luc(may):
    """Nhiều kết nối song song cùng tải một tệp lớn và tệp của đơn: mỗi người nhận đủ, đúng byte."""
    p = Path(may.cau_hinh.file_store) / SHA[8][:2] / SHA[8][2:4] / SHA[8]
    nd = os.urandom(4 << 20)
    _ghi(p, nd)
    h = {**_h(may.nguoi['admin']), **so_cua.CUNG_HOST}
    don = _id(may, M.RegistrationForm)

    def tai(i):
        if i % 2:
            return _so(may, f'/api/v1/don/{don[i % len(don)]}/tep/don', h)[1]
        r = http_that.goi('GET', f'{may.rs.base_url}/api/v1/tho/tep/{SHA[8]}', headers=h, timeout=60)
        return [] if (r.status_code, r.headers.get('x-banin-cua'), r.content == nd) == (200, 'rust', True) else [r.status_code]
    try:
        with ThreadPoolExecutor(12) as ex:
            kq = [k for k in ex.map(tai, range(36)) if k]
        assert not kq, kq
    finally:
        p.unlink()


def test_lien_ket_ra_ngoai_ban_dung(may):
    """Liên kết tượng trưng trong bản dựng trỏ ra ngoài: như Python (resolve rồi kiểm nằm trong thư mục) — không lộ tệp ngoài."""
    dist = Path(may.cau_hinh.web_dist)
    tep, thu_muc = dist / 'assets' / 'ln.js', dist / 'ln_dir'
    try:
        os.symlink(may.tm / 'bi_mat.txt', tep)
        os.symlink(may.tm, thu_muc, target_is_directory=True)
    except OSError:
        tep.unlink(missing_ok=True)
        pytest.skip('máy này không tạo được liên kết tượng trưng (Windows cần Developer Mode)')
    try:
        for d in ('/lam-viec/assets/ln.js', '/lam-viec/ln_dir/bi_mat.txt', '/lam-viec/ln_dir/dist/index.html', '/lam-viec/ln_dir/cu/assets/cu-9.js'):
            b, kq = _so(may, d, {})
            assert b'BI MAT' not in b.content and kq == [], (d, kq)
    finally:
        tep.unlink(missing_ok=True)
        thu_muc.unlink(missing_ok=True)


def test_ten_mien_web_goc(may):
    """TRUNG_TAM_WEB_GOC: mở / hay /lam-viec bằng tên khác → 307 sang tên gốc cùng đường dẫn + truy vấn."""
    py, rs = may.bat(dataclasses.replace(may.cau_hinh, web_origin='https://so-cua.test'))
    lech = []
    for dau in ({}, {'X-Forwarded-Proto': 'https'}, {'X-Forwarded-Proto': 'https', 'Host': 'app.test'}, {'Host': 'App.Test:0443'},
                {'Host': 'a_b.test'}, {'X-Forwarded-Proto': 'https', 'Host': 'so-cua.test:443'}):
        for d in ('/', '/?ghep=x', '/lam-viec', '/lam-viec/', '/lam-viec/ra_soat_ocr?a=1&b=%C3%A1', '/lam-viec/assets/a-1.js', '/lam-viec/x%20y',
                  '/api/v1/ban-app/windows-x86_64', '/api/v1/ban-app/windows-x86_64/bo-cai', '/lam-viec/a;b', "/lam-viec/a'b(c)*!$",
                  '/lam-viec/[x]@y:z,w', '/lam-viec//x', '/lam-viec/~u', '/lam-viec/x?a=b+c&c=/:@', '/lam-viec?', '/?'):
            kq = _so(may, d, dau, py, rs)[1]
            lech += [(dau, d, kq)] if kq else []
    assert not lech, lech[:10]
    b = rs.get('/lam-viec/ra_soat_ocr?a=1', headers={'X-Forwarded-Proto': 'https', 'Host': 'app.test'})
    assert (b.status_code, b.headers['location'], b.headers['x-banin-cua']) == (307, 'https://so-cua.test/lam-viec/ra_soat_ocr?a=1', 'rust')


def test_ban_dung_doi_va_trang_dau_khong_ban_web(may):
    py, rs = may.bat(dataclasses.replace(may.cau_hinh, google_web_client_id='', app_version_dir=''))
    for d in ('/', '/lam-viec/', '/api/v1/ban-app/windows-x86_64'):
        b, kq = _so(may, d, {}, py, rs)
        assert kq == [] and b.headers['x-banin-cua'] == 'rust', d
    index = Path(may.cau_hinh.web_dist) / 'index.html'
    try:
        index.write_bytes(b'<html><head></head></html>')                       # bản dựng cũ (base '/'): 404
        b, kq = _so(may, '/lam-viec/ra_soat_ocr', {})
        assert kq == [] and b.status_code == 404 and b.headers['x-banin-cua'] == 'rust'
        index.write_bytes(b'<base href="/">\xff')                                # không phải UTF-8: Python lỗi 500, cửa nhường
        assert 'x-banin-cua' not in may.rs.get('/lam-viec/').headers
    finally:
        index.write_bytes(INDEX.encode())


def test_kho_cham_lai_gio_sua_nhu_python(may):
    """FileStore.open_file đặt lại giờ sửa của tệp cũ hơn một giờ (thứ tự dọn bộ đệm) — cửa cũng làm; ETag / Last-Modified theo giờ mới."""
    p = Path(may.cau_hinh.file_store) / SHA[2][:2] / SHA[2][2:4] / SHA[2]
    cu = time.time() - 7200
    os.utime(p, (cu, cu))
    b = may.rs.get(f'/api/v1/tho/tep/{SHA[2]}', headers=_h(may.nguoi['admin']))
    assert b.headers['x-banin-cua'] == 'rust' and p.stat().st_mtime > time.time() - 60
    os.utime(p, (cu, cu))
    b, kq = _so(may, f'/api/v1/tho/tep/{SHA[2]}', _h(may.nguoi['admin']))    # Python đặt lại trước, cửa thấy giờ mới
    assert kq == [] and b.headers['x-banin-cua'] == 'rust'


def test_tep_da_roi_dia_drive_hong_cung_cau_hai_ban(may):
    """KT-7: tệp đã rời bộ đệm (chỉ còn dấu .drive/) mà Drive không tải được (token hỏng) → 503 `kho_chua_tai_duoc` "Tệp đang ở kho,
    chưa tải được — thử lại sau." kèm Retry-After, không phải 404; cửa nhường Python nên trả trùng từng byte. Tệp không có ở đâu: vẫn 404."""
    from trung_tam.kho_tep import MESSAGE_NOT_DOWNLOADABLE
    kho = Path(may.cau_hinh.file_store)
    sha = 'e' * 64
    dau = kho / '.drive' / sha[:2] / sha[2:4] / sha
    _ghi(dau, b'id_drive_x')
    try:
        py, rs = may.bat(dataclasses.replace(may.cau_hinh, drive_token=str(may.tm / 'token_hong.json')))
        b, kq = _so(may, f'/api/v1/tho/tep/{sha}', _h(may.nguoi['admin']), py, rs)
        assert kq == [] and 'x-banin-cua' not in b.headers, kq
        assert b.status_code == 503 and b.headers['retry-after'] == '3', b.text
        assert b.json() == {'loi': MESSAGE_NOT_DOWNLOADABLE, 'ma': 'kho_chua_tai_duoc', 'thu_lai_sau': 3}
        b, kq = _so(may, f'/api/v1/tho/tep/{"d" * 64}', _h(may.nguoi['admin']), py, rs)
        assert kq == [] and b.status_code == 404 and b.json()['ma'] == 'chua_co_tep'
    finally:
        dau.unlink()


def _con_mo(pid, p):
    """Tiến trình `pid` còn giữ tệp `p` không. Windows: thử mở độc quyền (share mode 0) — xóa được tệp không đủ để biết, vì Rust mở tệp
    với FILE_SHARE_DELETE (kiểm chéo 24/11: bản cố ý giữ tệp vẫn qua bước xóa); Linux: /proc/<pid>/fd."""
    if os.name == 'nt':
        import ctypes
        k32 = ctypes.WinDLL('kernel32', use_last_error=True)
        k32.CreateFileW.restype = ctypes.c_void_p
        h = k32.CreateFileW(str(p), 0x80000000, 0, None, 3, 0x80, None)
        if h in (None, ctypes.c_void_p(-1).value):
            return ctypes.get_last_error() == 32                     # ERROR_SHARING_VIOLATION
        k32.CloseHandle(ctypes.c_void_p(h))
        return False
    fd = Path(f'/proc/{pid}/fd')
    return any(os.path.realpath(x) == os.path.realpath(p) for x in fd.iterdir()) if fd.is_dir() else False


def test_nguoi_tai_ngat_thi_dong_tep(may):
    """Tệp lớn phát dạng luồng; người tải ngắt giữa chừng thì cửa đóng tệp ngay."""
    p = Path(may.cau_hinh.file_store) / SHA[7][:2] / SHA[7][2:4] / SHA[7]
    _ghi(p, os.urandom(1024 * 1024) * 64)
    pid = may.ds_cua[0].tt.pid
    try:
        with httpx.Client(base_url=str(may.rs.base_url), timeout=60, limits=httpx.Limits(max_keepalive_connections=20, keepalive_expiry=1.0)) as kh:
            with kh.stream('GET', f'/api/v1/tho/tep/{SHA[7]}', headers=_h(may.nguoi['admin'])) as r:
                assert r.status_code == 200 and r.headers['x-banin-cua'] == 'rust' and r.headers['content-length'] == str(64 << 20)
                khuc = r.iter_bytes(65536)                       # giữ bộ lặp: bỏ nó là httpx đóng kết nối ngay
                next(khuc)
                assert _con_mo(pid, p)                           # đang phát: cửa giữ tệp (cách kiểm có tác dụng)
        het = time.monotonic() + 5
        while _con_mo(pid, p):
            assert time.monotonic() < het, 'cửa vẫn giữ tệp sau khi người tải ngắt'
            time.sleep(0.1)
    finally:
        p.unlink()


def test_khoa_tho_chi_tai_tep_cua_viec_dang_giu_trung_ban_python(may):
    """BM-6: khóa máy thợ tải tệp kho — tệp trong gói của việc nó đang giữ thì bản Rust tự phát; tệp ngoài gói, việc hết hạn thuê, việc đã
    xong → cùng 403 như Python, bản Rust tự trả lời (không nhường)."""
    x = may.nguoi['tho']
    with may.nha_may.begin() as p:
        v = M.Job(dia_ban_id=_id(may, M.Locality)[0], loai='doc_ban_do', trang_thai='dang_lam', thiet_bi_nhan_id=x['tb'], so_lan_nhan=1,
                   han_thue=func.now() + timedelta(minutes=5))
        p.add(v)
        p.flush()
        vid = v.id
        p.add_all([M.JobFile(viec_id=vid, sha256=s) for s in (SHA[1], SHA[9])])
    try:
        def ca(sha, ma):
            b, kq = _so(may, f'/api/v1/tho/tep/{sha}', _h(x))
            assert kq == [] and (b.status_code, b.headers.get('x-banin-cua')) == (ma, 'rust' if ma != 404 else None), (sha, b.status_code, b.text[:200])
        ca(SHA[1], 200)                                          # trong gói, có trong kho
        ca(SHA[9], 404)                                          # trong gói, không có trên đĩa: nhường Python (Drive) — 404
        for sha in (SHA[6], 'f' * 64):                           # ngoài gói: có / không có trong kho cùng một câu
            ca(sha, 403)
        for gan in ("han_thue = now() - interval '1 second'", "trang_thai = 'xong', han_thue = now() + interval '5 minutes'"):
            with may.nha_may.begin() as p:
                p.execute(text(f'UPDATE viec SET {gan} WHERE id = :i'), {'i': vid})
            ca(SHA[1], 403)
    finally:
        with may.nha_may.begin() as p:
            p.execute(text('DELETE FROM viec WHERE id = :i'), {'i': vid})


def test_hang_so_chep_tay_khop_ban_python():
    """CSP / dòng trang đầu chép tay trong src/tep/web.rs bằng giá trị bên Python."""
    from trung_tam import bao_mat
    from trung_tam.routers import trang_dau, web
    rs = (GOC / 'rust/crates/may_chu/src/tep/web.rs').read_text('utf-8')

    def hang(ten):
        lit = re.search(rf'const {ten}: &str =\s*"(.*?)";', rs, re.S)[1]
        return re.sub(r'\\\n\s*', '', lit).replace('\\"', '"')
    assert hang('CSP_WEB') == bao_mat.CSP_WEB and hang('PERMISSIONS_WEB') == bao_mat.PERMISSIONS_WEB
    assert hang('CSP_TRANG_DAU') == trang_dau.CSP and hang('DONG_WEB') == trang_dau.TEXTS['vi']['dong_web']
    assert hang('GOC_WEB') == web.GOC_WEB and hang('BASE_DUNG') == web.BASE_DUNG and hang('CHUA_CO') == web.CHUA_CO
    assert hang('META_BAN') == web.META_BAN
