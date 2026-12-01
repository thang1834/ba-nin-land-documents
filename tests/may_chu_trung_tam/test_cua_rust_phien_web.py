"""Phiên web qua cửa Rust (rust/crates/may_chu/src/xac_thuc.rs, su_kien.rs) trùng máy chủ Python (trung_tam/xac_thuc.py — BM-8 bước
một): trần 30 ngày (gia hạn dừng ở trần, quá trần là 401), chuỗi vừa bị đổi còn dùng được 10 phút, tới lượt đổi chuỗi thì cửa nhường
Python đổi và gắn header X-BaNin-Phien-Moi. Header COOP / CORP so ở mọi ca (so_cua.so so cả header). Bỏ qua khi chưa dựng nhị phân."""

from datetime import timedelta

from sqlalchemy import text

from trung_tam import bao_mat, xac_thuc

from .test_cua_rust import GOC, _doc, _h, _hai, may  # noqa: F401 (fixture)


def test_hang_so_chep_tay_khop_ban_python():
    """Câu SQL / header của cửa viết thẳng số của Python: trần 30 ngày, đổi chuỗi 24 giờ, giữ chuỗi cũ 10 phút, COOP / CORP."""
    src = GOC / 'rust/crates/may_chu/src'
    xt, sk, tl = ((src / t).read_text('utf-8') for t in ('xac_thuc.rs', 'su_kien.rs', 'tra_loi.rs'))
    assert (xac_thuc.TRAN_PHIEN_WEB, xac_thuc.CHU_KY_XOAY, xac_thuc.GIU_CHUOI_CU) == (timedelta(days=30), timedelta(hours=24), timedelta(minutes=10))
    assert xt.count("interval '30 days'") == 4 and "interval '24 hours'" in xt and "interval '10 minutes'" in xt
    assert sk.count("interval '30 days'") == 2 and sk.count("interval '10 minutes'") == 2
    assert f'from_static("{bao_mat.COOP}")' in tl and f'from_static("{bao_mat.CORP}")' in tl
    assert f'const TUYEN_XOAY: &str = "{xac_thuc.TUYEN_XOAY}";' in xt


def _sua(m, x, gan):
    with m.nha_may.begin() as p:
        p.execute(text(f'UPDATE phien_dang_nhap SET {gan} WHERE id = :i'), {'i': x['pdn']})


def _tra_lai(m, x):
    _sua(m, x, f"bam = '{xac_thuc.bam(x['chuoi'])}', bam_cu = NULL, xoay_luc = NULL, tao_luc = now(), het_han_luc = now() + interval '3 days'")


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
        assert r.headers['x-banin-phien-cu'] == xac_thuc.bam(cu)[:16] and r.headers['cache-control'] == 'no-store'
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
    ck = {'Cookie': f'a=1; {bao_mat.TEN_COOKIE}={x["chuoi"]}'}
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
        b, kq = _hai(may, '/api/v1/toi', {'Cookie': f'{bao_mat.TEN_COOKIE}={moi}'})
        assert kq == [] and b.status_code == 200 and b.headers['x-banin-cua'] == 'rust'
    finally:
        _tra_lai(may, x)
