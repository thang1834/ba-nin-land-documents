"""Phiên web qua cửa Rust (rust/crates/may_chu/src/xac_thuc.rs, su_kien.rs) trùng máy chủ Python (trung_tam/xac_thuc.py — BM-8 bước
một): trần 30 ngày (gia hạn dừng ở trần, quá trần là 401), chuỗi vừa bị đổi còn dùng được 10 phút, tới lượt đổi chuỗi thì cửa nhường
Python đổi và gắn header X-BaNin-Phien-Moi. Header COOP / CORP so ở mọi ca (so_cua.so so cả header). Bỏ qua khi chưa dựng nhị phân."""

from datetime import timedelta

import httpx
from sqlalchemy import select, text

from trung_tam import bao_mat, xac_thuc
from trung_tam import mo_hinh as M

from . import so_cua
from .test_cua_rust import GOC, _doc, _h, _hai, may  # noqa: F401 (fixture)

TUYEN = {('POST', '/api/v1/phien-web/cookie')}      # test_cua_rust_ghi.py: tuyến này phủ ở file này —
        # test_phien_header_cu_doi_sang_cookie_trung_ban_python gọi qua cửa và khẳng định x-banin-cua == 'rust'


def test_hang_so_chep_tay_khop_ban_python():
    """Câu SQL / header của cửa viết thẳng số của Python: trần 30 ngày, đổi chuỗi 24 giờ, giữ chuỗi cũ 10 phút, COOP / CORP."""
    src = GOC / 'rust/crates/may_chu/src'
    xt, sk, tl = ((src / t).read_text('utf-8') for t in ('xac_thuc.rs', 'su_kien.rs', 'tra_loi.rs'))
    assert (xac_thuc.WEB_SESSION_CAP, xac_thuc.ROTATION_INTERVAL, xac_thuc.KEEP_OLD_STRING) == (timedelta(days=30), timedelta(hours=24), timedelta(minutes=10))
    assert xt.count("interval '30 days'") == 4 and "interval '24 hours'" in xt and "interval '10 minutes'" in xt
    assert sk.count("interval '30 days'") == 2 and sk.count("interval '10 minutes'") == 2
    assert f'from_static("{bao_mat.COOP}")' in tl and f'from_static("{bao_mat.CORP}")' in tl
    assert f'const TUYEN_XOAY: &str = "{xac_thuc.ROTATION_ROUTE}";' in xt


def _sua(m, x, gan):
    with m.nha_may.begin() as p:
        p.execute(text(f'UPDATE phien_dang_nhap SET {gan} WHERE id = :i'), {'i': x['pdn']})


def _tra_lai(m, x):
    _sua(m, x, f"bam = '{xac_thuc.hash_token(x['chuoi'])}', bam_cu = NULL, xoay_luc = NULL, tao_luc = now(), het_han_luc = now() + interval '3 days'")


def test_tran_30_ngay_trung_ban_python(may):
    x = may.nguoi['web']
    try:
        ra = []
        for kh in (may.py, may.rs):
            _sua(may, x, "tao_luc = now() - interval '30 days' + interval '2 hours', het_han_luc = now() + interval '30 minutes'")
            tl = kh.get('/api/v1/toi', headers=_h(x))
            ra.append((tl.status_code, _doc(may, x)))
        assert ra[0] == ra[1] and ra[0][0] == 200 and ra[0][1][2] == 240      # hạn đẩy tới trần: còn 2 giờ (đơn vị 30 giây)
        _sua(may, x, "tao_luc = now() - interval '31 days', het_han_luc = now() + interval '3 days'")    # phiên gia hạn trước khi có trần
        for d in ('/api/v1/toi', '/api/v1/dia-ban', '/api/v1/su-kien?mot_lan=1'):
            b, kq = _hai(may, d, _h(x))
            assert kq == [] and b.status_code == 401, d
    finally:
        _tra_lai(may, x)


def test_doi_chuoi_nhuong_python_chuoi_cu_trung_ban_python(may):
    x = may.nguoi['web']
    cu = x['chuoi']
    try:
        _sua(may, x, "tao_luc = now() - interval '25 hours'")
        for d in ('/api/v1/toi', '/api/v1/su-kien?mot_lan=1'):                    # tới lượt nhưng không phải tuyến đổi: cả hai bản không đổi
            b, kq = _hai(may, d, _h(x))
            assert kq == [] and b.status_code == 200 and b.headers['x-banin-cua'] == 'rust', d
            assert 'x-banin-phien-moi' not in b.headers, d
        r = may.rs.get('/api/v1/dia-ban', headers=_h(x))
        assert r.status_code == 200 and 'x-banin-cua' not in r.headers              # tuyến đổi: Python trả lời, đổi chuỗi
        moi = r.headers['x-banin-phien-moi']
        assert moi != cu and r.headers['cross-origin-opener-policy'] == 'same-origin-allow-popups'
        assert r.headers['x-banin-phien-cu'] == xac_thuc.hash_token(cu)[:16] and r.headers['cache-control'] == 'no-store'
        for c in (cu, moi):                                                         # chuỗi cũ trong 10 phút, chuỗi mới: Rust trả lời
            for d in ('/api/v1/toi', '/api/v1/dia-ban', '/api/v1/su-kien?mot_lan=1'):
                b, kq = _hai(may, d, {'Authorization': f'Bearer {c}'})
                assert kq == [] and b.status_code == 200 and b.headers['x-banin-cua'] == 'rust', (c == cu, d)
                assert 'x-banin-phien-moi' not in b.headers
        _sua(may, x, "xoay_luc = now() - interval '11 minutes'")
        for d in ('/api/v1/toi', '/api/v1/su-kien?mot_lan=1'):
            b, kq = _hai(may, d, {'Authorization': f'Bearer {cu}'})
            assert kq == [] and b.status_code == 401, d                             # quá 10 phút: chuỗi cũ hết ở cả hai bản
    finally:
        _tra_lai(may, x)


def test_cookie_phien_web_doc_va_doi_chuoi_trung_ban_python(may):
    """Cookie phiên của bản web (BM-8 bước hai): cửa đọc cookie như Python (cả luồng sự kiện), tới lượt đổi chuỗi thì nhường Python — chuỗi
    mới về bằng Set-Cookie, không header; cookie mới dùng được ngay ở cửa."""
    x = may.nguoi['web']
    ck = {'Cookie': f'a=1; {bao_mat.NAME_COOKIE}={x["chuoi"]}'}
    try:
        for d in ('/api/v1/toi', '/api/v1/dia-ban', '/api/v1/su-kien?mot_lan=1'):
            b, kq = _hai(may, d, ck)
            assert kq == [] and b.status_code == 200 and b.headers['x-banin-cua'] == 'rust', d
        _sua(may, x, "tao_luc = now() - interval '25 hours'")
        r = may.rs.get('/api/v1/dia-ban', headers=ck)
        assert r.status_code == 200 and 'x-banin-cua' not in r.headers and 'x-banin-phien-moi' not in r.headers
        sc = r.headers['set-cookie']
        moi = sc.split(';', 1)[0].split('=', 1)[1]
        assert moi != x['chuoi'] and 'HttpOnly' in sc and 'SameSite=Strict' in sc and r.headers['cache-control'] == 'no-store'
        b, kq = _hai(may, '/api/v1/toi', {'Cookie': f'{bao_mat.NAME_COOKIE}={moi}'})
        assert kq == [] and b.status_code == 200 and b.headers['x-banin-cua'] == 'rust'
    finally:
        _tra_lai(may, x)


def _bam_cu(m, x):
    with m.nha_may.begin() as p:
        return p.execute(select(M.LoginSession.bam_cu).where(M.LoginSession.id == x['pdn'])).scalar_one()


def _cookie(r):
    """{thuộc tính (chữ thường): giá trị} của Set-Cookie phiên; '' = chuỗi."""
    sc = r.headers['set-cookie']
    ten, _, gt = sc.split(';', 1)[0].partition('=')
    assert ten.strip() == bao_mat.NAME_COOKIE
    tt = {'': gt}
    for p in sc.split(';')[1:]:
        k, _, v = p.strip().partition('=')
        tt[k.lower()] = v
    return tt


def test_phien_header_cu_doi_sang_cookie_trung_ban_python(may):
    """POST /api/v1/phien-web/cookie (tuyen_ghi/dang_nhap.rs::doi_sang_cookie): phiên web cũ bằng header → đổi chuỗi mới, trả
    bằng cookie (Set-Cookie + Cache-Control: no-store); gọi lại bằng chuỗi cũ → 409 da_chuyen_cookie. So hai bản phải đặt lại phiên
    giữa hai lượt vì lượt đầu đã đổi chuỗi; chuỗi mới ngẫu nhiên nên chỉ so thuộc tính cookie, không so giá trị."""
    x = may.nguoi['web']
    cu = x['chuoi']
    try:
        ra = []
        for kh in (may.py, may.rs):
            _tra_lai(may, x)
            r = kh.post('/api/v1/phien-web/cookie', headers=_h(x))
            assert r.status_code == 200, r.text
            c = _cookie(r)
            assert len(c['']) >= 40 and c[''] != cu
            assert {k: c.get(k) for k in ('path', 'secure', 'httponly', 'samesite', 'max-age')} == \
                {'path': '/', 'secure': '', 'httponly': '', 'samesite': 'Strict', 'max-age': str(30 * 86400)}
            assert r.headers['cache-control'] == 'no-store'
            assert _bam_cu(may, x) == xac_thuc.hash_token(cu)
            r2 = kh.post('/api/v1/phien-web/cookie', headers=_h(x))          # thẻ thứ hai gửi cùng chuỗi cũ: đã đổi rồi
            assert (r2.status_code, r2.json()['ma']) == (409, 'da_chuyen_cookie') and 'set-cookie' not in r2.headers
            assert _bam_cu(may, x) == xac_thuc.hash_token(cu)
            ra.append(r.json())
        assert ra[0] == ra[1] and ra[0]['ok'] is True and ra[0]['nguoi']['email'] == 'nv@gmail.com'
        for kh in (may.py, may.rs):                                            # phiên app (không phải web): 422, không đổi gì
            r = kh.post('/api/v1/phien-web/cookie', headers=_h(may.nguoi['admin']))
            assert r.status_code == 422 and r.json()['ma'] == 'du_lieu_sai' and 'set-cookie' not in r.headers
    finally:
        _tra_lai(may, x)
    # Bằng chứng cho TUYEN: cửa mặc định của fixture `may` để tuyến ghi về Python (cong_tac.rs — tuyến ghi chỉ chạy bản Rust khi
    # có dòng `rust ghi *`), nên vòng trên không chứng minh được phía trả lời; gọi riêng qua cửa `rust ghi *` và khẳng định
    # x-banin-cua == 'rust' ở cả 200, 409 và 422.
    cua = may.bat_cua(BANIN_CUA_TAT='rust ghi *')
    try:
        with httpx.Client(base_url=cua.goc, headers=so_cua.CUNG_HOST, timeout=60, limits=httpx.Limits(max_keepalive_connections=20, keepalive_expiry=1.0)) as kh:
            _tra_lai(may, x)
            r = kh.post('/api/v1/phien-web/cookie', headers=_h(x))
            assert r.status_code == 200 and r.headers.get('x-banin-cua') == 'rust', (r.status_code, r.text[:300])
            assert _cookie(r)[''] != cu
            r2 = kh.post('/api/v1/phien-web/cookie', headers=_h(x))
            assert r2.status_code == 409 and r2.headers.get('x-banin-cua') == 'rust', (r2.status_code, r2.text[:300])
            r3 = kh.post('/api/v1/phien-web/cookie', headers=_h(may.nguoi['admin']))
            assert r3.status_code == 422 and r3.headers.get('x-banin-cua') == 'rust', (r3.status_code, r3.text[:300])
    finally:
        _tra_lai(may, x)
