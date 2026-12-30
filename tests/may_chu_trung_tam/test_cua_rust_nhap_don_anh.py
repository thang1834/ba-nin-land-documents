"""Ảnh của trang Nhập đơn qua cửa Rust (rust/crates/may_chu/src/tuyen_ghi/nhap_don_anh.rs — GĐ5 F của docs/ke-hoach-rust.md, 02/12/2026):
POST /dia-ban/{id}/nhap-don/anh với mặt thẻ trình duyệt đã cắt (JPEG 1012 × 638): bản Rust đọc QR (`anh::read_qr`), giữ đúng byte thẻ trong
phiên, mục ảnh mang `cho` và xếp việc nền `anh_don` cho máy thợ (làm rõ, đọc chữ in khi không có QR); chữ ký chuẩn hóa bằng Rust (điểm ảnh
trùng `cccd.normalize_signature` của Pillow). Ảnh chưa cắt / PDF nhường bản Python (OpenCV). Bản Python đọc lại phiên Rust ghi mà không xử lý lại
(GET …/nhap-don/phien hai bản trả như nhau). Dữ liệu giả: thẻ vẽ bằng Pillow, mã QR segno với số / tên bịa. Bỏ qua khi chưa dựng nhị phân."""

import hashlib
import io
import json

import httpx

import pytest
from PIL import Image, ImageDraw
from sqlalchemy import text

from . import so_cua
from .test_cua_rust import Cua
from .test_cua_rust_ghi_nhap_don import _gieo_nd, may_nd  # noqa: F401 — fixture dùng chung

TUYEN = {('POST', '/api/v1/dia-ban/{id}/nhap-don/anh')}
QR = '001090000001|123456789|Nguyễn  Văn Thử|01011990|Nam|Thôn An Đức, Xã Cẩm Lý|01012021'


def _the(qr=QR, co=(1012, 638), nen=(236, 240, 246)):
    """Thẻ đã cắt giả (JPEG): ô ảnh, dòng chữ, mã QR góc phải trên (qr None → không mã)."""
    the = Image.new('RGB', co, nen)
    d = ImageDraw.Draw(the)
    d.rectangle((40, 180, 260, 500), fill=(170, 180, 195))
    for y in (200, 270, 340, 410):
        d.rectangle((300, y, 700, y + 26), fill=(60, 60, 70))
    if qr:
        segno = pytest.importorskip('segno')
        q = io.BytesIO()
        segno.make(qr, error='m').save(q, kind='png', scale=5, border=2)
        q = Image.open(q).convert('RGB')
        the.paste(q, (co[0] - q.width - 30, 30))
    b = io.BytesIO()
    the.save(b, 'JPEG', quality=92)
    return b.getvalue()


def _ky(co=(400, 160), x=(60, 340)):
    im = Image.new('RGBA', co, (0, 0, 0, 0))
    ImageDraw.Draw(im).line((x[0], co[1] // 2, x[1], co[1] // 2 + 20), fill=(20, 20, 160, 255), width=6)
    b = io.BytesIO()
    im.save(b, 'PNG')
    return b.getvalue()


def _mo(m, c, kh):
    """Đơn đang mở mới của nv (POST …/nhap-don/phien) → id chuỗi."""
    r = kh.post(f'/api/v1/dia-ban/{c["db0"]}/nhap-don/phien', headers=c['h']['nv'], json={})
    assert r.status_code == 200, r.text[:300]
    return r.json()['id']


def _gui(m, c, kh, id_, loai, b, ten='anh.jpg', qr=()):
    tep = [('tep', (ten, b, 'application/octet-stream')), *(('qr', ('qr.jpg', v, 'image/jpeg')) for v in qr)]
    return kh.post(f'/api/v1/dia-ban/{c["db0"]}/nhap-don/anh', headers=c['h']['nv'], data={'don_id': id_, 'loai': loai}, files=tep)


def _the_goc(k=4):
    """Thẻ chụp gốc độ phân giải cao (k lần 1012 × 638) có mã QR ô 3 px — thu về thẻ 1012 px thì ô còn ~0,75 px, không đọc được —
    → (thẻ 1012 px JPEG, vùng phải trên 55 % như cut_page.ts vungQr, JPEG)."""
    segno = pytest.importorskip('segno')
    W, H = 1012 * k, 638 * k
    the = Image.new('RGB', (W, H), (236, 240, 246))
    d = ImageDraw.Draw(the)
    d.rectangle((40 * k, 180 * k, 260 * k, 500 * k), fill=(170, 180, 195))
    q = io.BytesIO()
    segno.make(QR, error='m').save(q, kind='png', scale=3, border=2)
    q = Image.open(q).convert('RGB')
    the.paste(q, (W - q.width - 60 * k, 40 * k))
    nho, vung = io.BytesIO(), io.BytesIO()
    the.resize((1012, 638), Image.Resampling.LANCZOS).save(nho, 'JPEG', quality=92)
    the.crop((int(W * 0.45), 0, W, int(H * 0.55))).save(vung, 'JPEG', quality=92)
    return nho.getvalue(), vung.getvalue()


def _phien(m, id_):
    return m.kho.parent / 'don_web' / '_don' / f'{int(id_):016x}'


def _don(m, id_):
    with m.engine.connect() as kn:
        r = kn.execute(text('SELECT anh::text, ket_qua::text, phien_ban FROM don_mo WHERE id = :i'), {'i': int(id_)}).one()
        v = kn.execute(text("SELECT tham_so::text, trang_thai, dia_ban_id FROM viec WHERE loai = 'anh_don' ORDER BY id")).all()
    return json.loads(r[0]), json.loads(r[1]) if r[1] else None, r[2], [(json.loads(x[0]), x[1], x[2]) for x in v]


def test_the_cat_san_doc_qr_xep_viec_anh_don(may_nd):  # noqa: F811
    m = may_nd
    c = _gieo_nd(m)
    id_ = _mo(m, c, m.rs)
    b = _the()
    r = _gui(m, c, m.rs, id_, 'truoc', b)
    assert (r.status_code, r.headers.get('x-banin-cua')) == (200, 'rust'), r.text[:400]
    j = r.json()
    assert j['anh'] == {'truoc': {'cat': True, 'cho': True}}, j
    assert j['cccd'] == {'so': '001090000001', 'ho_ten': 'Nguyễn Văn Thử', 'ngay_sinh': '01/01/1990', 'nguon': 'qr'}
    assert (j['co_cccd'], j['chua_doc'], j['du'], j['dang_mo']) == (True, False, False, True)
    tm = _phien(m, id_)
    assert (tm / 'truoc.jpg').read_bytes() == b
    sha = hashlib.sha256(b).hexdigest()
    anh, kq, pb, viec = _don(m, id_)
    assert anh['truoc']['sha256'] == sha
    assert kq['anh'] == {'truoc': {'sha256': sha, 'cat': True, 'canh_bao': []}}
    assert kq['cccd'] == {'so': '001090000001', 'ho_ten': 'Nguyễn Văn Thử', 'ngay_sinh': '01/01/1990', 'gioi_tinh': 'Nam',
                          'dia_chi': 'Thôn An Đức, Xã Cẩm Lý', 'nguon': 'qr'}
    assert viec == [({'don_id': int(id_), 'loai': 'truoc', 'sha_goc': sha, 'tep': [sha], 'doc_chu': False}, 'cho', c['db0'])]
    assert j['rev'] == pb
    # bản Python đọc lại phiên Rust ghi: không xử lý lại (phien.json giữ nguyên), trả như bản Rust
    p0 = (tm / 'phien.json').read_bytes()
    q = f'/api/v1/dia-ban/{c["db0"]}/nhap-don/phien?id={id_}'
    a, b2 = m.py.get(q, headers=c['h']['nv']), m.rs.get(q, headers=c['h']['nv'])
    assert (a.status_code, b2.status_code, b2.headers.get('x-banin-cua')) == (200, 200, 'rust'), (a.text[:300], b2.text[:300])
    assert a.json() == b2.json() == j
    assert (tm / 'phien.json').read_bytes() == p0
    # mặt sau không có QR: giữ kết quả QR đã có, việc thứ hai mang tệp của cả hai mặt
    s = _the(qr=None, nen=(220, 225, 235))
    r = _gui(m, c, m.rs, id_, 'sau', s)
    assert (r.status_code, r.headers.get('x-banin-cua')) == (200, 'rust'), r.text[:400]
    assert r.json()['cccd']['nguon'] == 'qr' and r.json()['anh']['sau'] == {'cat': True, 'cho': True}
    viec = _don(m, id_)[3]
    ss = hashlib.sha256(s).hexdigest()
    assert viec[1][0] == {'don_id': int(id_), 'loai': 'sau', 'sha_goc': ss, 'tep': [ss, sha], 'doc_chu': False}


def test_the_khong_qr_cho_may_tho_doc_chu(may_nd):  # noqa: F811
    m = may_nd
    c = _gieo_nd(m)
    id_ = _mo(m, c, m.rs)
    r = _gui(m, c, m.rs, id_, 'truoc', _the(qr=None, nen=(40, 40, 45)))
    assert (r.status_code, r.headers.get('x-banin-cua')) == (200, 'rust'), r.text[:400]
    j = r.json()
    # thẻ tối: lời hướng dẫn chụp lại tính trên thẻ đã cắt; chưa đọc được → trang nhắc, máy thợ đọc chữ in
    assert j['anh']['truoc'] == {'cat': True, 'canh_bao': ['ảnh tối'], 'cho': True}, j
    assert j['chua_doc'] and j['cccd'] == {'so': '', 'ho_ten': '', 'ngay_sinh': '', 'nguon': ''}
    assert _don(m, id_)[3][0][0]['doc_chu'] is True


@pytest.mark.parametrize('ten, b', [
    ('chua_cat', None),                                     # trình duyệt không cắt được thẻ → OpenCV của bản Python
    ('pdf', b'%PDF-1.4\n%%EOF\n'),
    ('khong_phai_anh', b'GIF89a....'),
])
def test_anh_khong_lam_duoc_nhuong_python(may_nd, ten, b):  # noqa: F811
    m = may_nd
    c = _gieo_nd(m)
    id_ = _mo(m, c, m.rs)
    if b is None:
        b = _the(co=(800, 600))
    r = _gui(m, c, m.rs, id_, 'truoc', b)
    assert r.headers.get('x-banin-cua', 'python') == 'python', (r.status_code, r.text[:300])
    assert _don(m, id_)[3] == []


def _diem(b):
    return Image.open(io.BytesIO(b)).convert('RGBA')


@pytest.mark.parametrize('ten, ky', [('nho', _ky()), ('rong', _ky((2600, 300), (20, 2580))), ('nen_trang', None)])
def test_chu_ky_rust_trung_diem_anh_pillow(may_nd, ten, ky):  # noqa: F811
    from may_chu import cccd
    m = may_nd
    c = _gieo_nd(m)
    if ky is None:
        im = Image.new('RGB', (300, 120), (255, 255, 255))
        ImageDraw.Draw(im).line((30, 60, 270, 70), fill=(10, 10, 10), width=4)
        o = io.BytesIO()
        im.save(o, 'JPEG', quality=95)
        ky = o.getvalue()
    id_ = _mo(m, c, m.rs)
    r = _gui(m, c, m.rs, id_, 'chu_ky', ky, 'chu_ky.png')
    assert (r.status_code, r.headers.get('x-banin-cua')) == (200, 'rust'), r.text[:400]
    assert r.json()['anh'] == {'chu_ky': {'cat': False}}
    ra = _diem((_phien(m, id_) / 'chu_ky.png').read_bytes())
    py = _diem(cccd.normalize_signature(ky))
    assert ra.size == py.size and ra.tobytes() == py.tobytes()
    assert _don(m, id_)[3] == []                               # chữ ký không có việc máy thợ


def test_chu_ky_trong_ghi_loi_nhu_python(may_nd):  # noqa: F811
    m = may_nd
    ra = []
    for kh in (m.py, m.rs):
        c = _gieo_nd(m)
        id_ = _mo(m, c, kh)
        r = _gui(m, c, kh, id_, 'chu_ky', _ky_rong(), 'chu_ky.png')
        ra.append((r, _don(m, id_)[1]))
    (a, kq_a), (b, kq_b) = ra
    assert (a.status_code, b.status_code, b.headers.get('x-banin-cua')) == (200, 200, 'rust'), (a.text[:300], b.text[:300])
    assert {k: v for k, v in a.json().items() if k not in ('id', 'rev')} == {k: v for k, v in b.json().items() if k not in ('id', 'rev')}
    assert kq_a == kq_b and kq_b['anh']['chu_ky']['loi'] is True, (kq_a, kq_b)


# ------------------------------------------------------------------------------------------------------------ việc anh_don của máy thợ
NHAN, XONG = '/api/v1/viec/nhan', '/api/v1/tho/viec/{v}/anh-xong'


def _lam_may_tho(m, c, b_moi, cccd=None, **sua):
    """Máy thợ giả: nhận việc anh_don, tải thẻ gốc, tải thẻ đã làm rõ `b_moi` lên kho rồi báo anh-xong → (trả lời, việc)."""
    v = m.rs.post(NHAN, headers=c['h']['tho'], json={'loai': ['anh_don']}).json()['viec']
    assert v and v['loai'] == 'anh_don', v
    ts = v['tham_so']
    assert m.rs.get(f'/api/v1/tho/tep/{ts["sha_goc"]}', headers=c['h']['tho']).status_code == 200
    sha = hashlib.sha256(b_moi).hexdigest()
    r = m.rs.put(f'/api/v1/nhap/tep/{sha}', headers=c['h']['tho'], content=b_moi)
    assert r.status_code < 300, r.text[:300]
    than = {'lan_nhan': v['lan_nhan'], 'don_id': ts['don_id'], 'loai': ts['loai'], 'sha_goc': ts['sha_goc'], 'sha_moi': sha,
            'rong': 1012, 'cao': 638, **({'cccd': cccd} if cccd else {}), **sua}
    return m.rs.post(XONG.format(v=v['id']), headers={**c['h']['tho'], 'Idempotency-Key': f'k-{v["id"]}'}, json=than), v


def test_may_tho_bao_xong_thay_the_va_doc_chu(may_nd):  # noqa: F811
    m = may_nd
    c = _gieo_nd(m)
    id_ = _mo(m, c, m.rs)
    assert _gui(m, c, m.rs, id_, 'truoc', _the(qr=None)).status_code == 200
    q = f'/api/v1/dia-ban/{c["db0"]}/nhap-don/phien?id={id_}'
    rev0 = m.rs.get(q, headers=c['h']['nv']).json()['rev']
    moi = _the(qr=None, nen=(250, 250, 250))
    ocr = {'so': '001090000009', 'ho_ten': 'LÊ VĂN AN', 'ngay_sinh': '02/03/1991', 'nguon': 'ocr'}
    r, v = _lam_may_tho(m, c, moi, ocr)
    assert (r.status_code, r.headers.get('x-banin-cua')) == (200, 'rust'), r.text[:400]
    assert r.json()['trang_thai'] == 'xong' and r.json()['ket_qua'] == {
        'ap': True, 'don_id': int(id_), 'loai': 'truoc', 'sha_moi': hashlib.sha256(moi).hexdigest(), 'doc_the': True}
    assert (_phien(m, id_) / 'truoc.jpg').read_bytes() == moi
    j = m.rs.get(q, headers=c['h']['nv']).json()
    assert j['anh']['truoc'] == {'cat': True} and j['cccd'] == {k: ocr[k] for k in ('so', 'ho_ten', 'ngay_sinh', 'nguon')}
    assert j['rev'] == rev0 + 1 and not j['chua_doc']
    assert _don(m, id_)[1]['cccd'] == {**ocr, 'gioi_tinh': '', 'dia_chi': ''}
    with m.engine.connect() as kn:
        nk = kn.execute(text("SELECT doi_tuong, nguon, sau::text FROM nhat_ky WHERE hanh_dong = 'anh_may_tho'")).all()
    assert [(x[0], x[1]) for x in nk] == [('don_mo', 'tu_dong')] and 'LÊ' not in nk[0][2]
    # bản Python đọc lại phiên: không xử lý lại
    assert m.py.get(q, headers=c['h']['nv']).json() == j


def test_may_tho_khong_de_qr_va_anh_da_thay(may_nd):  # noqa: F811
    m = may_nd
    c = _gieo_nd(m)
    id_ = _mo(m, c, m.rs)
    assert _gui(m, c, m.rs, id_, 'truoc', _the()).status_code == 200            # có QR
    r, _ = _lam_may_tho(m, c, _the(nen=(250, 250, 250)), {'so': '001090000009', 'ho_ten': 'SAI', 'nguon': 'ocr'})
    assert r.json()['ket_qua']['ap'] is True and r.json()['ket_qua']['doc_the'] is False
    assert _don(m, id_)[1]['cccd']['nguon'] == 'qr'
    # ảnh mặt sau bị thay trước khi máy thợ báo xong: không áp, việc vẫn xong
    assert _gui(m, c, m.rs, id_, 'sau', _the(qr=None, nen=(200, 200, 210))).status_code == 200
    v = m.rs.post(NHAN, headers=c['h']['tho'], json={'loai': ['anh_don']}).json()['viec']
    assert _gui(m, c, m.rs, id_, 'sau', _the(qr=None, nen=(190, 190, 200))).status_code == 200
    p0 = (_phien(m, id_) / 'phien.json').read_bytes()
    b = _the(qr=None, nen=(255, 255, 255))
    sha = hashlib.sha256(b).hexdigest()
    m.rs.put(f'/api/v1/nhap/tep/{sha}', headers=c['h']['tho'], content=b)
    ts = v['tham_so']
    r = m.rs.post(XONG.format(v=v['id']), headers=c['h']['tho'], json={'lan_nhan': v['lan_nhan'], 'don_id': ts['don_id'], 'loai': 'sau',
                                                                       'sha_goc': ts['sha_goc'], 'sha_moi': sha, 'rong': 1012, 'cao': 638})
    assert r.status_code == 200 and r.json()['ket_qua'] == {'ap': False, 'ly_do': 'ảnh của đơn đã bị thay', 'don_id': int(id_), 'loai': 'sau',
                                                            'sha_moi': sha, 'doc_the': False}, r.text[:400]
    assert (_phien(m, id_) / 'phien.json').read_bytes() == p0
    # sai dạng: cccd khóa lạ → 422; tệp chưa có trong kho → 409 thieu_tep
    v2 = m.rs.post(NHAN, headers=c['h']['tho'], json={'loai': ['anh_don']}).json()['viec']
    ts = v2['tham_so']
    goc = {'lan_nhan': v2['lan_nhan'], 'don_id': ts['don_id'], 'loai': ts['loai'], 'sha_goc': ts['sha_goc'], 'rong': 1012, 'cao': 638}
    assert m.rs.post(XONG.format(v=v2['id']), headers=c['h']['tho'], json={**goc, 'sha_moi': sha, 'cccd': {'x': '1', 'nguon': 'ocr'}}).status_code == 422
    assert m.rs.post(XONG.format(v=v2['id']), headers=c['h']['tho'], json={**goc, 'sha_moi': '0' * 64}).json()['ma'] == 'thieu_tep'


def _ky_rong():
    im = Image.new('RGBA', (200, 80), (0, 0, 0, 0))
    b = io.BytesIO()
    im.save(b, 'PNG')
    return b.getvalue()


# ------------------------------------------------------------------------------------------------------------ vùng mã QR gốc, máy thợ
@pytest.mark.parametrize('ben', ['py', 'rs'])
def test_vung_qr_goc_doc_duoc_khi_the_1012_khong_doc_duoc(may_nd, ben):  # noqa: F811
    """Người dùng chốt 02/12/2026: trình duyệt gửi kèm vùng mã QR cắt từ ảnh gốc; cả hai bản đọc QR trên đó trước thẻ 1012 px."""
    m = may_nd
    kh = getattr(m, ben)
    nho, vung = _the_goc()
    c = _gieo_nd(m)
    id_ = _mo(m, c, kh)
    r = _gui(m, c, kh, id_, 'truoc', nho)                              # tiền đề: thẻ 1012 px một mình không đọc được mã
    assert r.status_code == 200 and r.json()['cccd']['nguon'] != 'qr', r.text[:300]
    id_ = _mo(m, c, kh)                                                # đơn mới: cùng byte thẻ thì bản Python không xử lý lại
    r = _gui(m, c, kh, id_, 'truoc', nho, qr=[b'khong phai jpeg', vung])   # tệp lạ bỏ qua, vùng thật đọc được
    assert (r.status_code, r.headers.get('x-banin-cua', 'python')) == (200, 'rust' if ben == 'rs' else 'python'), r.text[:300]
    assert r.json()['cccd'] == {'so': '001090000001', 'ho_ten': 'Nguyễn Văn Thử', 'ngay_sinh': '01/01/1990', 'nguon': 'qr'}


def _bat_may_tho(m, loai, phut=0):
    """Máy thợ (thiết bị 'tho' của fixture) báo nhận `loai`, hỏi việc `phut` phút trước."""
    with m.engine.begin() as kn:
        kn.execute(text("UPDATE thiet_bi SET thong_tin = CAST(:t AS jsonb), dung_cuoi_luc = now() - make_interval(mins => :p) "
                        "WHERE loai = 'tho'"), {'t': json.dumps({'loai': loai}), 'p': phut})


def test_may_tho_trong_trang_thai_phien_hai_ban_nhu_nhau(may_nd):  # noqa: F811
    m = may_nd
    c = _gieo_nd(m)
    id_ = _mo(m, c, m.rs)
    q = f'/api/v1/dia-ban/{c["db0"]}/nhap-don/phien?id={id_}'
    assert 'may_tho' not in m.rs.get(q, headers=c['h']['nv']).json()     # chưa có mặt thẻ chờ: không hỏi
    assert _gui(m, c, m.rs, id_, 'truoc', _the(qr=None)).json()['may_tho'] is False
    for loai, phut, mong in ((['ocr'], 0, False), (['ocr', 'anh_don'], 0, True), (['anh_don'], 30, False)):
        _bat_may_tho(m, loai, phut)
        a, b = m.py.get(q, headers=c['h']['nv']), m.rs.get(q, headers=c['h']['nv'])
        assert b.headers.get('x-banin-cua') == 'rust' and a.json() == b.json(), (a.text[:300], b.text[:300])
        assert b.json()['may_tho'] is mong, (loai, phut)


# ------------------------------------------------------------------------------------------------------------ cờ cho trang web
def test_header_anh_don_chi_khi_tuyen_nap_anh_chay_rust(may_nd):  # noqa: F811
    """Người dùng chốt 02/12/2026 "giữ ảnh gốc tới khi bật Rust": cửa gắn X-BaNin-Anh-Don: rust vào mọi trả lời (cả trả lời của bản
    Python qua cửa, cả tuyến đọc) chỉ khi dòng công tắc làm POST …/nhap-don/anh chạy bản Rust; bản Python đứng một mình không gắn;
    dòng công tắc khác (tuyến ghi khác, tuyến đọc) không bật cờ → trang gửi ảnh chụp gốc như trước."""
    m = may_nd
    c = _gieo_nd(m)
    q = f'/api/v1/dia-ban/{c["db0"]}/don-mo'
    assert m.rs.get(q, headers=c['h']['nv']).headers.get('x-banin-anh-don') == 'rust'        # fixture bật đích danh tuyến nạp ảnh
    assert m.rs.get('/api/v1/web/ban').headers.get('x-banin-anh-don') == 'rust'
    assert 'x-banin-anh-don' not in m.py.get(q, headers=c['h']['nv']).headers
    for dong, mong in (('rust POST /api/v1/dia-ban/{id}/nhap-don/phien', None),
                       ('rust ghi *', None),                                   # chỉ dòng đích danh bật (CHI_DICH_DANH)
                       ('rust ghi *,python POST /api/v1/dia-ban/{id}/nhap-don/anh', None),
                       ('rust POST /api/v1/dia-ban/{id}/nhap-don/anh', 'rust')):
        cua = Cua(m.cong_py, {**m.bien, 'BANIN_CUA_TAT': dong}, m.tm / 'cua_anh_don.log')
        m.ds_cua.append(cua)
        with httpx.Client(base_url=cua.goc, headers=so_cua.CUNG_HOST, timeout=60, limits=httpx.Limits(max_keepalive_connections=20, keepalive_expiry=1.0)) as kh:
            assert kh.get(q, headers=c['h']['nv']).headers.get('x-banin-anh-don') == mong, dong
            if mong is None:                     # cờ tắt: trang gửi ảnh chụp gốc → bản Python cắt như trước (tuyến không chạy Rust)
                id_ = _mo(m, c, kh)
                r = _gui(m, c, kh, id_, 'truoc', _the(co=(1012, 638)))
                assert r.status_code == 200 and r.headers.get('x-banin-cua', 'python') == 'python', r.text[:300]
        cua.dong()
        m.ds_cua.remove(cua)
