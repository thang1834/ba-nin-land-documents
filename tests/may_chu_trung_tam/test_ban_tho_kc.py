"""Kiểm chéo #782 / #787 (28/11/2026) — quyền của khóa thợ sau khi mở hai tuyến bộ nhị phân Rust (trung_tam/ban_tho.py, routers/goi_ma.py,
xac_thuc.TUYEN_CUA_THO): bảng tuyến của khóa thợ chốt từng dòng (thêm một tuyến = đổi quyền máy chủ, phải sửa bảng ở đây có chủ ý), cửa
Rust không mở cho khóa thợ tuyến nào ngoài bảng đó, khóa thợ bị chặn ở MỌI tuyến cần đăng nhập khác, thu hồi / khóa người / hạ quyền / hết
hạn thì hết tải, đường dẫn lạ không đọc được tệp ngoài bộ. Bộ cài `banin-cai` chạy với máy chủ Python THẬT (mã ghép thật, phiên tạm, khóa thợ)."""

import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest
from sqlalchemy import func, select, update

from trung_tam import ban_tho
from trung_tam import mo_hinh as M
from trung_tam.xac_thuc import WORKER_ROUTE

from .test_ban_tho import TEP, ke, kho_bo, phat  # noqa: F401 — kho_bo là fixture

ROOT = Path(__file__).resolve().parents[2]
RUST = ROOT / 'rust' / 'crates' / 'may_chu' / 'src'

# Mọi tuyến khóa thợ gọi được. Trước 28/11/2026: 15 tuyến nhận / làm việc; #782 thêm ĐÚNG hai tuyến GET bộ nhị phân.
TUYEN_THO_CHOT = {
    ('GET', '/api/v1/toi'),
    ('POST', '/api/v1/viec/nhan'), ('POST', '/api/v1/viec/{id_}/gia-han'), ('POST', '/api/v1/viec/{id_}/xong'), ('POST', '/api/v1/viec/{id_}/loi'),
    ('GET', '/api/v1/tho/viec/{id_}/goi'), ('GET', '/api/v1/tho/tep/{sha256}'), ('POST', '/api/v1/tho/viec/{id_}/ocr-xong'),
    ('POST', '/api/v1/tho/viec/{id_}/tep-xong'), ('PUT', '/api/v1/tho/thong-tin'), ('POST', '/api/v1/tho/viec/{id_}/nhat-ky'),
    ('POST', '/api/v1/nhap/tep/thieu'), ('PUT', '/api/v1/nhap/tep/{sha256}'), ('PUT', '/api/v1/nhap/dia-ban/{id_}/phien-ocr/{ma_phien}'),
    ('PUT', '/api/v1/nhap/phien-ocr/{id_}/ho-so'),
    ('GET', '/api/v1/tho/ban-rust'), ('GET', '/api/v1/tho/ban-rust/{ban}/tep/{ten}'),
}


def _mau(duong):
    return re.sub(r'\{[^}]*\}', '{}', duong)


def test_bang_tuyen_cua_tho_chi_them_dung_hai_tuyen():
    assert WORKER_ROUTE == TUYEN_THO_CHOT, (WORKER_ROUTE ^ TUYEN_THO_CHOT)
    assert len(WORKER_ROUTE) == 17
    # không tuyến nào của khóa thợ chạm gói mã / quản trị / đăng nhập / mã ghép
    assert not [d for _, d in WORKER_ROUTE if re.search(r'goi-ma|quan-tri|dang-nhap|ma-ghep|nguoi-dung|thiet-bi', d)]


def test_cua_rust_khong_mo_cho_tho_tuyen_nao_ngoai_bang_python():
    """Ba bảng tuyến của cửa Rust (đọc, ghi, tệp): tuyến đặt `cho_tho` phải nằm trong TUYEN_CUA_THO của bản Python."""
    doc = re.findall(r'tuyen!\(\s*"([^"]+)",\s*[\w:]+,\s*true\b', (RUST / 'tuyen' / 'mod.rs').read_text('utf-8'))
    ghi = re.findall(r'tuyen_ghi!\(\s*(\w+),\s*"([^"]+)",\s*[\w:]+,\s*\w+,\s*tho\s*\)', (RUST / 'tuyen_ghi' / 'mod.rs').read_text('utf-8'))
    tep = re.findall(r'tuyen_tep!\(\s*"([^"]+)",\s*[\w:]+,\s*true\s*\)', (RUST / 'tep' / 'mod.rs').read_text('utf-8'))
    cua = {('GET', _mau(d)) for d in [*doc, *tep]} | {(pt, _mau(d)) for pt, d in ghi}
    assert ('GET', '/api/v1/toi') in cua and ('POST', '/api/v1/viec/nhan') in cua, 'mẫu đọc bảng tuyến Rust không còn khớp'
    python = {(pt, _mau(d)) for pt, d in WORKER_ROUTE}
    assert cua <= python, cua - python
    assert {('GET', '/api/v1/tho/ban-rust'), ('GET', '/api/v1/tho/ban-rust/{}/tep/{}')} <= cua
    # không còn cách nào khác đặt cho_tho = true (gán thẳng trong struct, macro mới)
    goi_thang = []
    for f in RUST.rglob('*.rs'):
        chu = f.read_text('utf-8')
        assert not re.search(r'cho_tho:\s*true', chu), f
        if f.name != 'xac_thuc.rs':
            goi_thang += [(f.name, m[1]) for m in re.finditer(r'xac_thuc::vao(?:_moi_ban|_ghi)?\(([^;]*?)\)\s*(?:\.await|\))', chu)]
    # tuyến tự gọi xác thực (không qua YeuCau::vao): tham số "cho thợ" chỉ là `false` hay cờ của bảng — gói mã, sự kiện, nhập tệp gõ cứng false.
    # Ngoại lệ duy nhất: nhap_tep.rs gọi vao_ghi(..., true) vì tuyến PUT /api/v1/nhap/tep/{sha} nằm trong TUYEN_CUA_THO
    # (khóa thợ tải kết quả lên được) nhưng chạy ở xu_ly riêng (thân dạng luồng, không qua YeuCau::vao nên không lấy được cờ của bảng);
    # khóa thợ vẫn bị chặn sau đó bởi chi_admin() vì chủ khóa phải là quản trị viên — đổi thành false sẽ làm rớt test_cua_rust_nhap_don_anh
    assert len(goi_thang) >= 7 and all(
        (ten == 'nhap_tep.rs' and re.search(r'\btrue\b', d))
        or (re.search(r'\bfalse\b|cho_tho', d) and not re.search(r'\btrue\b', d))
        for ten, d in goi_thang), goi_thang
    assert [d for ten, d in goi_thang if ten == 'ban_app.rs'] == ['yc.app, yc.dau, false'] * 2, goi_thang
    # gói mã ở cửa Rust: không cho thợ
    assert re.search(r'tuyen_tep!\("/api/v1/goi-ma/\{chu\}",\s*[\w:]+\)', (RUST / 'tep' / 'mod.rs').read_text('utf-8'))
    assert re.search(r'tuyen_tep!\("/api/v1/goi-ma/\{chu\}/tep/\{chu\}",\s*[\w:]+\)', (RUST / 'tep' / 'mod.rs').read_text('utf-8'))


@pytest.fixture
def tho_kc(may_khach, khach_moi, vao):
    admin = vao('admin@gmail.com', 'admin')
    r = may_khach.post('/api/v1/quan-tri/may-tho', json={'ten': 'Máy thợ kiểm chéo'}, headers=admin)
    assert r.status_code == 200, r.text
    return admin, khach_moi({'Authorization': f'Bearer {r.json()["khoa"]}'}), r.json()['thiet_bi']['id']


def _moi_tuyen(routes):
    """APIRoute của app, kể cả trong router đã include (FastAPI mới giữ router con trong `_IncludedRouter.original_router`)."""
    from fastapi.routing import APIRoute
    for r in routes:
        con = getattr(r, 'original_router', None)
        if con is not None:
            yield from _moi_tuyen(con.routes)
        elif isinstance(r, APIRoute):
            yield r


@pytest.mark.chi_python('đi qua app.routes của tiến trình Python')
def test_khoa_tho_bi_chan_o_moi_tuyen_can_dang_nhap_khac(app_thu, may_khach, tho_kc, kho_bo):
    """Quét mọi tuyến của app: tuyến nào không đăng nhập thì 401 (= cần đăng nhập) mà không nằm trong TUYEN_CUA_THO thì khóa thợ phải 403
    khong_du_quyen — kể cả gói mã, quản trị, tạo mã ghép."""
    _, tho, _ = tho_kc
    phat(kho_bo)
    da_kiem, sai = 0, []
    for route in _moi_tuyen(app_thu.routes):
        duong = re.sub(r'\{[^}]*\}', '1', route.path)
        for pt in sorted(route.methods - {'HEAD', 'OPTIONS'}):
            if may_khach.request(pt, duong).status_code != 401 or (pt, route.path) in WORKER_ROUTE:
                continue
            r = tho.request(pt, duong)
            da_kiem += 1
            if r.status_code != 403 or r.json().get('ma') != 'khong_du_quyen':
                sai.append((pt, route.path, r.status_code))
    assert not sai, sai
    assert da_kiem > 150, da_kiem                      # quét thật sự đi qua các tuyến (bản 28/11/2026: hơn 300 tuyến cần đăng nhập)
    for pt, duong in (('GET', '/api/v1/goi-ma/BaNin'), ('GET', '/api/v1/goi-ma/BaNin/tep/ma.zip'), ('POST', '/api/v1/ma-ghep'),
                      ('POST', '/api/v1/quan-tri/may-tho'), ('GET', '/api/v1/quan-tri/nguoi-dung'), ('POST', '/api/v1/dang-xuat')):
        r = tho.request(pt, duong)
        assert (r.status_code, r.json()['ma']) == (403, 'khong_du_quyen'), duong


def test_thu_hoi_khoa_nguoi_ha_quyen_het_han_thi_het_tai(phien, tho_kc, kho_bo):
    _, tho, tb_id = tho_kc
    ban = phat(kho_bo)
    hai = ('/api/v1/tho/ban-rust', f'/api/v1/tho/ban-rust/{ban}/tep/banin-tho.exe')

    def ma():
        return [(r.status_code, r.json().get('ma') if r.status_code != 200 else None) for r in map(tho.get, hai)]
    assert ma() == [(200, None)] * 2
    nd = phien.get(M.User, phien.get(M.Device, tb_id).nguoi_dung_id)
    # người cấp khóa bị hạ xuống nhân viên: khóa thợ của họ không còn tải được bộ (tuyến chỉ quản trị viên + máy thợ)
    nd.vai = 'nhan_vien'
    phien.commit()
    assert ma() == [(403, 'khong_du_quyen')] * 2
    nd.vai, nd.khoa = 'admin', True
    phien.commit()
    assert ma() == [(403, 'chua_duoc_cap')] * 2
    nd.khoa = False
    phien.commit()
    assert ma() == [(200, None)] * 2
    phien.execute(update(M.LoginSession).where(M.LoginSession.thiet_bi_id == tb_id).values(het_han_luc=func.now()))
    phien.commit()
    assert ma() == [(401, 'chua_dang_nhap')] * 2
    phien.execute(update(M.LoginSession).where(M.LoginSession.thiet_bi_id == tb_id).values(het_han_luc=func.now() + func.make_interval(0, 0, 0, 1)))
    phien.commit()
    assert ma() == [(200, None)] * 2
    phien.execute(update(M.Device).where(M.Device.id == tb_id).values(thu_hoi_luc=func.now()))
    phien.commit()
    assert ma() == [(401, 'chua_dang_nhap')] * 2


def test_duong_dan_la_khong_doc_duoc_tep_ngoai_bo(tho_kc, kho_bo):
    """`..`, `\\`, mã hóa %, NUL, tên thiết bị Windows, chữ hoa, dấu chấm / khoảng trắng cuối, luồng phụ, tệp có trong thư mục bộ mà không
    ghi trong SHA256SUMS: 404, không lộ byte nào của tệp ngoài bộ."""
    _, tho, _ = tho_kc
    ban = phat(kho_bo)
    for p in (kho_bo / 'bi_mat.txt', kho_bo / 'ban_tho' / 'bi_mat.txt', kho_bo / 'ban_tho' / ban / 'ngoai_ke.txt',
              kho_bo / 'BaNin' / 'goi.json'):
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b'BI MAT')
    assert tho.get(f'/api/v1/tho/ban-rust/{ban}/tep/banin.exe').content == TEP['banin.exe']
    for ten in ('..%2Fbi_mat.txt', '%2e%2e%2fbi_mat.txt', '..%5Cbi_mat.txt', '%2e%2e', '%2e', 'ngoai_ke.txt', 'HIEN_TAI', '..%2FHIEN_TAI',
                '..%2F..%2Fbi_mat.txt', '..%2F..%2FBaNin%2Fgoi.json', 'BANIN.EXE', 'banin.exe.', 'banin.exe%20', '%20banin.exe', 'banin.exe%00',
                'banin.exe%0A', 'banin.exe::$DATA', 'banin.exe:x', 'NUL', 'CON', 'COM1', 'nul.exe', 'sha256sums', '%2Fetc%2Fpasswd',
                'C:%5CWindows%5Cwin.ini', '%5C%5Cmay%5Cchia%5Cx', 'banin%2Eexe%2F..%2F..%2Fbi_mat.txt', 't%C3%AAn.exe', 'a' * 3000, '~', '*', '%3F'):
        r = tho.get(f'/api/v1/tho/ban-rust/{ban}/tep/{ten}')
        assert r.status_code == 404 and b'BI MAT' not in r.content, (ten, r.status_code)
    for b in ('%2e%2e', '%2e', ban.upper(), ban + '%00', ban + '%0A', '%20' + ban, ban[:11], ban + '0', '%2e%2e%2f' + ban, ban + '%2F..%2F' + ban,
              'HIEN_TAI', '0' * 12, 'g' * 12, '１２３４５６７８９０１２'):
        for ten in ('banin.exe', 'SHA256SUMS', 'bi_mat.txt'):
            r = tho.get(f'/api/v1/tho/ban-rust/{b}/tep/{ten}')
            assert r.status_code == 404 and b'BI MAT' not in r.content, (b, ten, r.status_code)
    # phương thức khác: không có (405), không phải 200
    for pt in ('POST', 'PUT', 'DELETE', 'PATCH'):
        assert tho.request(pt, '/api/v1/tho/ban-rust').status_code == 405
        assert tho.request(pt, f'/api/v1/tho/ban-rust/{ban}/tep/banin.exe').status_code == 405
    # trả lời không mang đường dẫn trên máy chủ
    tra = tho.get('/api/v1/tho/ban-rust')
    assert set(tra.json()) == {'ban', 'dau', 'commit', 'cay_rust', 'tep'} and str(kho_bo) not in tra.text
    assert all(set(t) == {'ten', 'sha256', 'co', 'url'} for t in tra.json()['tep'])


def test_range_tren_tep_cua_bo(tho_kc, kho_bo):
    _, tho, _ = tho_kc
    nd = os.urandom(3 << 20)
    ban = phat(kho_bo, {**TEP, 'banin-ocr.exe': nd})
    duong = f'/api/v1/tho/ban-rust/{ban}/tep/banin-ocr.exe'
    r = tho.get(duong)
    assert r.status_code == 200 and r.content == nd and r.headers['content-length'] == str(len(nd))
    r = tho.get(duong, headers={'Range': 'bytes=1048576-1048585'})
    assert r.status_code == 206 and r.content == nd[1048576:1048586]
    assert tho.get(duong, headers={'Range': f'bytes={len(nd)}-'}).status_code == 416
    assert tho.get(duong, headers={'Range': 'bytes=-99999999999'}).content == nd


def test_doc_bo_dau_vao_la(tmp_path):
    ban = phat(tmp_path)
    d = tmp_path / ban_tho.BUNDLE_DIR
    hien_tai = d / ban_tho.CURRENT_NAME
    for nd, duoc in ((ban.encode() + b'\r\n', True), (b' \t' + ban.encode() + b'\x0b\x0c\n', True), (b'', False), (b'../' + ban.encode(), False),
                     (ban.upper().encode(), False), (b'\xff' + ban.encode(), False), (ban.encode() + b'\n' + ban.encode(), False),
                     (ban.encode() + b'/', False), ('１２３４５６７８９０１２'.encode(), False)):
        hien_tai.write_bytes(nd)
        assert (ban_tho.read_bundle(str(tmp_path)) is not None) == duoc, nd
    hien_tai.unlink()
    assert ban_tho.read_bundle(str(tmp_path)) is None and ban_tho.read_bundle(str(tmp_path), ban)[0]['ban'] == ban
    for la in (ban + '\n', '\n' + ban, ban + '\x00', ban + ' ', '', '.', '..', 'HIEN_TAI'):
        assert ban_tho.read_bundle(str(tmp_path), la) is None, la
    # NGUON không phải UTF-8 / không có: commit rỗng, bộ vẫn phát (NGUON nằm trong SHA256SUMS thì phải có tệp)
    tep = {k: v for k, v in TEP.items() if k != 'NGUON'}
    b2 = phat(tmp_path, tep)
    assert ban_tho.read_bundle(str(tmp_path), b2)[0]['commit'] == ''
    (d / b2 / 'NGUON').write_bytes(b'commit=\xff\n')
    assert ban_tho.read_bundle(str(tmp_path), b2)[0]['commit'] == ''
    (d / b2 / 'NGUON').write_bytes(b'x\n = a\ncommit = c1 = c2 \ncommit=c3\r\n')
    assert ban_tho.read_bundle(str(tmp_path), b2)[0]['commit'] == 'c3'


@pytest.mark.parametrize('dong', ['﻿{a}  x.exe\n', '{a}  x.exe \n', '{a}\tx.exe\n', '{a}  x/y.exe\n', '{a}  x\\y.exe\n', '{a}  ..\n', '{a}  .x\n',
                                  '{a}  -x\n', '{a}  x.exe\n\n', ' {a}  x.exe\n', '{a}  x.exe\n{a}  X.exe\x00\n', '{A}  x.exe\n', '{a}   x.exe\n',
                                  '{a} *x.exe\n', '{a}  x:y\n', '{a}  x y\n', '{a}0  x.exe\n', '{a}  tên.exe\n', '{a}  x.exe\r'])
def test_doc_ke_tu_choi_dong_la(dong):
    a = 'a' * 64
    assert ban_tho.read_plan(dong.format(a=a, A=a.upper()).encode()) is None


def test_ten_trong_ke_la_thu_muc_hay_lien_ket_thi_khong_phat(tmp_path, monkeypatch):
    """Tên ghi trong SHA256SUMS mà trong thư mục bộ là thư mục / liên kết tượng trưng trỏ ra ngoài: cả bộ coi như hỏng (không phát tệp
    ngoài thư mục bộ dù ai đó đặt được liên kết vào đó)."""
    bi_mat = tmp_path / 'bi_mat.txt'
    bi_mat.write_bytes(b'BI MAT')
    tep = {**TEP, 'lk.txt': b'BI MAT'}
    ban = phat(tmp_path, tep)
    bo = tmp_path / ban_tho.BUNDLE_DIR / ban
    assert ban_tho.read_bundle(str(tmp_path), ban) is not None
    (bo / 'lk.txt').unlink()
    (bo / 'lk.txt').mkdir()
    assert ban_tho.read_bundle(str(tmp_path), ban) is None
    (bo / 'lk.txt').rmdir()
    # giả lập (máy Windows không Developer Mode không tạo được liên kết thật): tệp thường mà is_symlink() đúng → không phát
    (bo / 'lk.txt').write_bytes(b'BI MAT')
    that = Path.is_symlink
    with monkeypatch.context() as m:
        m.setattr(Path, 'is_symlink', lambda p: p.name == 'lk.txt' or that(p))
        assert ban_tho.read_bundle(str(tmp_path), ban) is None
    assert ban_tho.read_bundle(str(tmp_path), ban) is not None
    (bo / 'lk.txt').unlink()
    try:
        os.symlink(bi_mat, bo / 'lk.txt')
    except OSError:
        pytest.skip('máy này không tạo được liên kết tượng trưng (Windows cần Developer Mode) — chỉ chạy được ca giả lập ở trên')
    assert (bo / 'lk.txt').read_bytes() == b'BI MAT'
    assert ban_tho.read_bundle(str(tmp_path), ban) is None


# ------------------------------------------------------------------------------------------------ banin-cai với máy chủ Python thật
BIEN = 'BANIN_THO_RUST'


def _khoa_ky():
    """Khóa ký thử (VH-8): bộ phát ký như phat_hanh_tho.py; bộ cài tin khóa này qua BANIN_THO_KHOA_KY_THU (máy chủ thử là http cục bộ)."""
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    return Ed25519PrivateKey.from_private_bytes(bytes(range(32)))


@pytest.fixture
def bo_cai(tmp_path):
    p = os.environ.get(BIEN, '')
    d = Path(p).parent if p else None
    if sys.platform != 'win32' or not p or not all((d / t).is_file() for t in ('banin-tho.exe', 'banin-tho-nen.exe', 'banin-cai.exe')):
        pytest.skip(f'cần Windows + nhị phân ({BIEN}=<banin-tho.exe>, cạnh nó banin-tho-nen.exe + banin-cai.exe)')
    tac_vu = rf'\BaNin\May tho thu kiem cheo {os.getpid()}'
    env = {k: v for k, v in os.environ.items() if k not in ('TRUNG_TAM_KHOA_THO', 'TRUNG_TAM_PHIEN', 'BANIN_GOC', 'BANIN_THO_VO')}
    env.update(LOCALAPPDATA=str(tmp_path / 'may'), BANIN_THO_TAC_VU=tac_vu, PYTHONIOENCODING='utf-8')
    from trung_tam.trien_khai import phat_hanh_tho
    env.update(BANIN_THO_KHOA_KY_THU=phat_hanh_tho.public(_khoa_ky()).hex())
    (tmp_path / 'tam').mkdir()
    env.update(TEMP=str(tmp_path / 'tam'), TMP=str(tmp_path / 'tam'))
    may_chu = []

    def chay(*args, them=None):
        r = subprocess.run([str(d / 'banin-cai.exe'), *args], cwd=tmp_path, env={**env, **(them or {})}, capture_output=True, text=True, encoding='utf-8',
                           errors='replace', timeout=120)
        return r.returncode, r.stdout + r.stderr
    yield d, chay, may_chu
    for url in may_chu:                 # chỉ xóa đúng mục Credential Manager của địa chỉ máy chủ thử (cổng riêng của test này)
        chay('go', '--thu-muc', str(tmp_path / 'don_khoa'), '--may-chu', url)
    subprocess.run(['schtasks', '/Delete', '/TN', tac_vu, '/F'], capture_output=True)


@pytest.mark.chi_python('chạy nhị phân banin-cai với máy chủ trong tiến trình, đọc CSDL bằng phien')
def test_banin_cai_voi_may_chu_python_that(phien, app_thu, may_khach, vao, dia_chi, kho_bo, bo_cai, tmp_path):
    """Giao thức thật (test của tác giả dùng máy chủ giả): mã cài máy thợ của quản trị viên → phiên tạm → khóa thợ → phiên tạm ĐĂNG XUẤT →
    tải bộ bằng khóa thợ. Mã ghép / khóa / phiên không nằm trong đầu ra, cai_dat.json; mã ghép điện thoại (của nhân viên, hay của chính quản
    trị viên — BM-5) → không có khóa thợ, phiên tạm đăng xuất."""
    bin_dir, chay, may_chu = bo_cai
    from trung_tam.trien_khai import phat_hanh_tho
    tep = {t: (bin_dir / t).read_bytes() for t in ('banin-tho.exe', 'banin-tho-nen.exe', 'banin-cai.exe')} | {'NGUON': b'commit=c\ncay_rust=r\n'}
    tep |= phat_hanh_tho.sign_manifest({t: hashlib.sha256(b).hexdigest() for t, b in tep.items()}, _khoa_ky(),
                               phat_hanh_tho.machine_type(tep['banin-tho.exe']), 1764400000)
    ban = phat(kho_bo, tep)
    url = 'http://%s:%s' % dia_chi(app_thu)
    may_chu.append(url)
    (tmp_path / 'du_an' / 'scripts').mkdir(parents=True)
    (tmp_path / 'du_an' / 'data' / 'templates').mkdir(parents=True)
    thu_muc = tmp_path / 'cai'

    def ma_ghep(dau, muc_dich='cai_may_tho'):
        r = may_khach.post('/api/v1/ma-ghep', json={'goc': url, 'trang': 'ho_so', 'muc_dich': muc_dich}, headers=dau)
        assert r.status_code == 201, r.text
        return r.json()

    def thiet_bi(loai):
        phien.expire_all()
        return phien.execute(select(M.Device).where(M.Device.loai == loai).order_by(M.Device.id)).scalars().all()

    def phien_mo(tb_id):
        return phien.execute(select(func.count()).select_from(M.LoginSession).where(M.LoginSession.thiet_bi_id == tb_id,
                                                                                     M.LoginSession.ket_thuc_luc.is_(None))).scalar()
    # mã ghép của nhân viên: không cấp được khóa thợ, không cài gì, phiên tạm của bộ cài đã đăng xuất
    nv = vao('nv@gmail.com')
    mg = ma_ghep(nv, 'dien_thoai')
    ma, ra = chay('cai', '--may-chu', url, '--ma-ghep', mg['lien_ket'], '--goc', str(tmp_path / 'du_an'), '--thu-muc', str(thu_muc), '--khong-tu-chay')
    assert ma == 1 and 'Mã ghép phải là mã cài máy thợ do quản trị viên tạo' in ra, ra
    assert mg['ma'] not in ra and not thu_muc.exists() and thiet_bi('tho') == []
    tam = [tb for tb in thiet_bi('windows') if tb.ten.startswith('Bộ cài máy thợ')]
    assert len(tam) == 1 and phien_mo(tam[0].id) == 0, 'phiên tạm của bộ cài phải đăng xuất cả khi cấp khóa hỏng'
    admin = vao('admin@gmail.com', 'admin')
    # mã ghép ĐIỆN THOẠI của quản trị viên (bộ cài khai `windows`): vẫn chỉ là phiên điện thoại — không cấp được khóa thợ
    mg = ma_ghep(admin, 'dien_thoai')
    ma, ra = chay('cai', '--may-chu', url, '--ma-ghep', mg['ma'], '--goc', str(tmp_path / 'du_an'), '--thu-muc', str(thu_muc), '--khong-tu-chay')
    assert ma == 1 and 'Mã ghép phải là mã cài máy thợ do quản trị viên tạo' in ra, ra
    assert not thu_muc.exists() and thiet_bi('tho') == []
    tam = [tb for tb in thiet_bi('windows') if tb.ten.startswith('Bộ cài máy thợ')]
    assert len(tam) == 2 and all(phien_mo(tb.id) == 0 for tb in tam)
    # khóa vừa cấp không lưu được vào Credential Manager (giả lập): không in khóa, thiết bị thợ vừa cấp bị THU HỒI ngay trên máy chủ
    # (không sót khóa mồ côi còn hiệu lực), phiên tạm đăng xuất, không cài gì
    mg = ma_ghep(admin)
    ma, ra = chay('cai', '--may-chu', url, '--ma-ghep', mg['ma'], '--goc', str(tmp_path / 'du_an'), '--thu-muc', str(thu_muc), '--ten', 'Máy thợ hỏng lưu',
                  '--khong-tu-chay', them={'BANIN_CAI_THU_CRED': 'luu'})
    assert ma == 1 and 'không in ra màn hình và đã thu hồi trên máy chủ' in ra, ra
    hong = thiet_bi('tho')
    assert [(tb.ten, tb.thu_hoi_luc is not None) for tb in hong] == [('Máy thợ hỏng lưu', True)] and not thu_muc.exists()
    bam = set(phien.execute(select(M.LoginSession.bam)).scalars())
    assert mg['ma'] not in ra and not [x for x in re.findall(r'[A-Za-z0-9_-]{30,}', ra) if hashlib.sha256(x.encode()).hexdigest() in bam]
    tam = [tb for tb in thiet_bi('windows') if tb.ten.startswith('Bộ cài máy thợ')]
    assert len(tam) == 3 and all(phien_mo(tb.id) == 0 for tb in tam)
    # Credential Manager hỏng ngay lần thử: mã ghép chưa gửi (vẫn dùng được sau đó)
    mg = ma_ghep(admin)
    ma, ra = chay('cai', '--may-chu', url, '--ma-ghep', mg['ma'], '--goc', str(tmp_path / 'du_an'), '--thu-muc', str(thu_muc), '--khong-tu-chay',
                  them={'BANIN_CAI_THU_CRED': 'thu'})
    assert ma == 1 and 'chưa gửi mã ghép' in ra and len(thiet_bi('tho')) == 1, ra
    # mã ghép của quản trị viên
    ma, ra = chay('cai', '--may-chu', url + '/', '--ma-ghep', mg['lien_ket'], '--goc', str(tmp_path / 'du_an'), '--thu-muc', str(thu_muc),
                  '--ten', 'Máy thợ kiểm chéo cài', '--khong-tu-chay')
    assert ma == 0, ra
    tho = [tb for tb in thiet_bi('tho') if tb.thu_hoi_luc is None]
    assert [tb.ten for tb in tho] == ['Máy thợ kiểm chéo cài'] and phien_mo(tho[0].id) == 1
    tam = [tb for tb in thiet_bi('windows') if tb.ten.startswith('Bộ cài máy thợ')]
    assert len(tam) == 4 and all(phien_mo(tb.id) == 0 for tb in tam), 'phiên tạm của bộ cài phải đăng xuất'
    assert {f.name: f.read_bytes() for f in thu_muc.iterdir() if f.name != 'cai_dat.json'} == {**tep, 'SHA256SUMS': ke(tep)}
    cd = (thu_muc / 'cai_dat.json').read_text('utf-8')
    assert json.loads(cd)['ban'] == ban and json.loads(cd)['may_chu'] == url
    # bí mật không lọt ra đầu ra / tệp cài: mã ghép, và mọi chuỗi phiên / khóa (băm của nó nằm trong CSDL)
    bam = set(phien.execute(select(M.LoginSession.bam)).scalars())
    for chu in (ra, cd):
        assert mg['ma'] not in chu
        assert not [x for x in re.findall(r'[A-Za-z0-9_-]{30,}', chu) if hashlib.sha256(x.encode()).hexdigest() in bam]
    # mã ghép chỉ dùng một lần: chạy lại cùng mã → 401, thư mục cài giữ nguyên
    truoc = {f.name: f.read_bytes() for f in thu_muc.iterdir()}
    ma, ra = chay('cai', '--may-chu', url, '--ma-ghep', mg['ma'], '--goc', str(tmp_path / 'du_an'), '--thu-muc', str(thu_muc), '--khong-tu-chay')
    assert ma == 1 and 'Mã ghép sai, đã dùng hoặc đã hết hạn' in ra and len(thiet_bi('tho')) == 2
    assert {f.name: f.read_bytes() for f in thu_muc.iterdir()} == truoc
    # gỡ: cai_dat.json bị sửa (goc trỏ thư mục khác, thêm khóa lạ) không làm xóa gì ngoài tệp của bộ trong thư mục cài
    giu = tmp_path / 'du_an' / 'scripts' / 'giu.py'
    giu.write_text('x', encoding='utf-8')
    (thu_muc / 'cua_nguoi_dung.txt').write_text('giữ', encoding='utf-8')
    (thu_muc / 'cai_dat.json').write_text(json.dumps({'may_chu': url, 'goc': str(tmp_path / 'du_an' / 'scripts'), 'thu_muc': str(tmp_path / 'du_an'),
                                                      'tep': ['..\\du_an\\scripts\\giu.py']}), encoding='utf-8')
    ma, ra = chay('go', '--thu-muc', str(thu_muc))
    assert ma == 0 and 'Đã xóa khóa thợ' in ra, ra
    assert [f.name for f in thu_muc.iterdir()] == ['cua_nguoi_dung.txt'] and giu.read_text('utf-8') == 'x'
    # khóa đã xóa khỏi Credential Manager: cài lại không --ma-ghep báo chưa có khóa
    ma, ra = chay('cai', '--may-chu', url, '--goc', str(tmp_path / 'du_an'), '--thu-muc', str(thu_muc), '--khong-tu-chay')
    assert ma == 1 and 'chưa có khóa thợ' in ra, ra
