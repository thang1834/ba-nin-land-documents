"""Phiên bản web bằng cookie HttpOnly (BM-8 bước hai, 01/12/2026 — trung_tam/xac_thuc.py, bao_mat.py): đăng nhập `cookie: true` → Set-Cookie
`__Host-banin_phien` (HttpOnly; Secure; SameSite=Strict; Path=/), thân không mang chuỗi; yêu cầu ghi đi bằng cookie phải từ chính trang
(Sec-Fetch-Site / Origin) — không thì 403 khac_nguon; đổi chuỗi định kỳ về bằng Set-Cookie; đăng xuất xóa cookie (cả khi phiên đã hết);
phiên cũ gửi bằng header đổi sang cookie (POST /api/v1/phien-web/cookie); máy thợ / app / Bá Nin Quét (header Bearer) không đổi. Dữ liệu
giả."""

from sqlalchemy import select, text

from trung_tam import bao_mat, xac_thuc
from trung_tam import mo_hinh as M

WEB = {'ten': 'Trình duyệt', 'loai': 'web'}
CUNG = {'Sec-Fetch-Site': 'same-origin'}
TEN = bao_mat.NAME_COOKIE


def _ck(chuoi, **them):
    return {'Cookie': f'khac=1; {TEN}={chuoi}', **them}


def _set_cookie(r):
    """→ {thuộc tính (chữ thường): giá trị} của Set-Cookie phiên; '' = tên phiên; None khi không có."""
    for sc in r.headers.get_list('set-cookie'):
        ten, _, gt = sc.split(';', 1)[0].partition('=')
        if ten.strip() == TEN:
            tt = {'': gt}
            for p in sc.split(';')[1:]:
                k, _, v = p.strip().partition('=')
                tt[k.lower()] = v
            return tt
    return None


def _dang_nhap(may_khach, vao, email='a@gmail.com', **them):
    vao(email, thiet_bi=WEB)                                       # tạo người, cài kiem_google giả
    r = may_khach.post('/api/v1/dang-nhap/google', json={'id_token': f'gia:{email}', 'thiet_bi': WEB, 'cookie': True}, headers=CUNG, **them)
    assert r.status_code == 200, r.text
    return r


def _pdn(phien, chuoi):
    phien.expire_all()
    return phien.execute(select(M.LoginSession).where(M.LoginSession.bam == xac_thuc.hash_token(chuoi))).scalar_one()


# ------------------------------------------------------------------------------------------------------------ đăng nhập
def test_dang_nhap_cookie_dat_cookie_httponly_than_khong_co_chuoi(phien, may_khach, vao):
    r = _dang_nhap(may_khach, vao)
    c = _set_cookie(r)
    assert 'phien' not in r.json() and r.json()['nguoi']['email'] == 'a@gmail.com'
    assert {k: c.get(k) for k in ('path', 'secure', 'httponly', 'samesite', 'max-age', 'domain')} == \
        {'path': '/', 'secure': '', 'httponly': '', 'samesite': 'Strict', 'max-age': str(30 * 86400), 'domain': None}
    assert r.headers['cache-control'] == 'no-store' and len(c['']) >= 40
    assert not _pdn(phien, c['']).chi_dien_thoai
    r = may_khach.get('/api/v1/toi', headers=_ck(c['']))
    assert r.status_code == 200 and r.json()['thiet_bi']['loai'] == 'web'


def test_dang_nhap_cookie_chi_ban_web_chi_tu_chinh_trang(may_khach, vao):
    vao('a@gmail.com', thiet_bi=WEB)
    di = {'id_token': 'gia:a@gmail.com', 'thiet_bi': WEB, 'cookie': True}
    for dau in ({}, {'Sec-Fetch-Site': 'cross-site'}, {'Origin': 'https://ke-xau.vn'}):
        r = may_khach.post('/api/v1/dang-nhap/google', json=di, headers=dau)
        assert (r.status_code, r.json()['ma'], _set_cookie(r)) == (403, 'khac_nguon', None), dau
    r = may_khach.post('/api/v1/dang-nhap/google', json={**di, 'thiet_bi': {'ten': 'Máy', 'loai': 'windows'}}, headers=CUNG)
    assert r.status_code == 422 and _set_cookie(r) is None
    r = may_khach.post('/api/v1/dang-nhap/google', json={**di, 'cookie': False})       # không xin cookie: như cũ, chuỗi trong thân
    assert r.status_code == 200 and r.json()['phien'] and _set_cookie(r) is None


def test_dang_nhap_ma_ghep_cookie_la_cookie_phien_trinh_duyet(phien, may_khach, vao):
    h = vao('a@gmail.com')
    ma = may_khach.post('/api/v1/ma-ghep', json={}, headers=h).json()['ma']
    r = may_khach.post('/api/v1/dang-nhap/ma-ghep', json={'ma': ma, 'thiet_bi': WEB, 'cookie': True}, headers=CUNG)
    assert r.status_code == 200 and 'phien' not in r.json()
    c = _set_cookie(r)
    assert 'max-age' not in c and c['samesite'] == 'Strict' and 'httponly' in c       # đóng trình duyệt là hết, như sessionStorage trước đây
    assert _pdn(phien, c['']).chi_dien_thoai
    assert may_khach.get('/api/v1/dia-ban', headers=_ck(c[''])).status_code == 200
    assert may_khach.get('/api/v1/toi', headers=_ck(c[''])).status_code == 403           # phiên điện thoại: vẫn chỉ tuyến của nó


# ------------------------------------------------------------------------------------------------------------ chống CSRF
def test_yeu_cau_ghi_bang_cookie_phai_tu_chinh_trang(may_khach, vao):
    chuoi = _set_cookie(_dang_nhap(may_khach, vao))['']
    for dau, ma in (({}, 403), ({'Sec-Fetch-Site': 'cross-site'}, 403), ({'Sec-Fetch-Site': 'same-site'}, 403),
                    ({'Sec-Fetch-Site': 'none'}, 403), ({'Origin': 'https://ke-xau.vn'}, 403), ({'Origin': 'null'}, 403),
                    ({'Sec-Fetch-Site': 'cross-site', 'Origin': 'http://testserver'}, 403),
                    (CUNG, 201), ({'Origin': 'http://testserver'}, 201)):
        r = may_khach.post('/api/v1/ma-ghep', json={}, headers=_ck(chuoi, **dau))
        assert r.status_code == ma, (dau, r.text)
        if ma == 403:
            assert r.json() == {'loi': xac_thuc.CROSS_ORIGIN_MESSAGE, 'ma': 'khac_nguon'}
    assert may_khach.get('/api/v1/toi', headers=_ck(chuoi, **{'Sec-Fetch-Site': 'cross-site'})).status_code == 200   # đọc: SameSite lo


def test_header_bearer_khong_doi_khong_can_cung_nguon(may_khach, vao):
    """App / máy thợ / Bá Nin Quét / day_len: header Bearer như cũ, không cần Origin; có cả header lẫn cookie thì dùng header."""
    h = vao('b@gmail.com')
    chuoi = _set_cookie(_dang_nhap(may_khach, vao))['']
    assert may_khach.post('/api/v1/ma-ghep', json={}, headers={**h, 'Sec-Fetch-Site': 'cross-site'}).status_code == 201
    r = may_khach.get('/api/v1/toi', headers={**h, **_ck(chuoi)})
    assert r.json()['nguoi']['email'] == 'b@gmail.com'
    assert may_khach.get('/api/v1/toi', headers={'Authorization': 'Bearer ', **_ck(chuoi)}).json()['nguoi']['email'] == 'a@gmail.com'
    assert may_khach.get('/api/v1/toi', headers={'Cookie': f'{TEN}='}).status_code == 401
    assert may_khach.get('/api/v1/toi', headers={'Cookie': f'{TEN[7:]}={chuoi}'}).status_code == 401      # thiếu tiền tố __Host-


# ------------------------------------------------------------------------------------------------------------ đổi chuỗi, đăng xuất
def test_doi_chuoi_bang_set_cookie_khong_header(phien, may_khach, vao):
    cu = _set_cookie(_dang_nhap(may_khach, vao))['']
    p = _pdn(phien, cu)
    phien.execute(text("UPDATE phien_dang_nhap SET tao_luc = now() - interval '25 hours' WHERE id = :i"), {'i': p.id})
    phien.commit()
    r = may_khach.get(xac_thuc.ROTATION_ROUTE, headers=_ck(cu))
    c = _set_cookie(r)
    assert r.status_code == 200 and c[''] not in ('', cu) and c['max-age'] == str(30 * 86400)
    assert 'x-banin-phien-moi' not in r.headers and r.headers['cache-control'] == 'no-store'
    for chuoi in (cu, c['']):                                                    # chuỗi cũ còn 10 phút (thẻ khác, yêu cầu đang bay)
        assert may_khach.get('/api/v1/toi', headers=_ck(chuoi)).status_code == 200


def test_dang_xuat_xoa_cookie_ca_khi_phien_da_het(phien, may_khach, vao):
    chuoi = _set_cookie(_dang_nhap(may_khach, vao))['']
    r = may_khach.post('/api/v1/dang-xuat', headers=_ck(chuoi, **{'Sec-Fetch-Site': 'cross-site'}))
    assert r.status_code == 403 and _set_cookie(r) is None                       # trang lạ: không đăng xuất, không xóa cookie hộ
    r = may_khach.post('/api/v1/dang-xuat', headers=_ck(chuoi, **CUNG))
    c = _set_cookie(r)
    assert r.status_code == 200 and (c[''], c['max-age'], c['path']) == ('', '0', '/') and 'httponly' in c
    assert _pdn(phien, chuoi).ket_thuc_luc is not None
    r = may_khach.post('/api/v1/dang-xuat', headers=_ck(chuoi, **CUNG))             # phiên đã hết: 401 nhưng cookie chết vẫn bị xóa
    assert r.status_code == 401 and _set_cookie(r)['max-age'] == '0'
    assert may_khach.get('/api/v1/toi', headers=_ck(chuoi)).status_code == 401


# ------------------------------------------------------------------------------------------------------------ chuyển phiên cũ
def test_phien_header_cu_doi_sang_cookie(phien, may_khach, vao):
    h = vao('a@gmail.com', thiet_bi=WEB)                                         # giao diện cũ: chuỗi trong localStorage
    cu = h['Authorization'].split(' ', 1)[1]
    assert may_khach.get('/api/v1/toi', headers=h).status_code == 200            # phiên cũ dạng header vẫn dùng được
    r = may_khach.post('/api/v1/phien-web/cookie', headers=h)
    c = _set_cookie(r)
    assert r.status_code == 200 and r.json()['nguoi']['email'] == 'a@gmail.com' and c['max-age'] == str(30 * 86400)
    p = _pdn(phien, c[''])
    assert p.bam_cu == xac_thuc.hash_token(cu)
    assert may_khach.get('/api/v1/toi', headers=_ck(c[''])).status_code == 200
    assert may_khach.get('/api/v1/toi', headers=h).status_code == 200            # chuỗi cũ còn 10 phút
    r = may_khach.post('/api/v1/phien-web/cookie', headers=h)                    # thẻ thứ hai gửi cùng chuỗi cũ: đã đổi rồi, không đổi nữa
    assert (r.status_code, r.json()['ma'], _set_cookie(r)) == (409, 'da_chuyen_cookie', None)
    assert _pdn(phien, c['']).bam_cu == xac_thuc.hash_token(cu)
    assert may_khach.get('/api/v1/toi', headers=_ck(c[''])).status_code == 200
    phien.execute(text("UPDATE phien_dang_nhap SET xoay_luc = now() - interval '11 minutes' WHERE id = :i"), {'i': p.id})
    phien.commit()
    assert may_khach.get('/api/v1/toi', headers=h).status_code == 401            # rồi hết: bản chép trong localStorage vô dụng
    assert may_khach.post('/api/v1/phien-web/cookie', headers=h).status_code == 401


def test_chuyen_cookie_chi_phien_web(phien, may_khach, vao):
    h = vao('a@gmail.com')                                                       # app Windows: phiên app giữ trong Credential Manager
    r = may_khach.post('/api/v1/phien-web/cookie', headers=h)
    assert r.status_code == 422 and _set_cookie(r) is None
    ma = may_khach.post('/api/v1/ma-ghep', json={}, headers=h).json()['ma']
    chuoi = may_khach.post('/api/v1/dang-nhap/ma-ghep', json={'ma': ma, 'thiet_bi': WEB}).json()['phien']    # trang Điện thoại cũ
    r = may_khach.post('/api/v1/phien-web/cookie', headers={'Authorization': f'Bearer {chuoi}'})
    assert r.status_code == 200 and 'max-age' not in _set_cookie(r)


def test_than_lon_bang_cookie_tinh_la_da_dang_nhap():
    from starlette.datastructures import Headers
    assert bao_mat.cookie_of(Headers({'cookie': f'a=1; {TEN}=x; {TEN}=y'})) == 'y'
    assert bao_mat.cookie_of(Headers({'cookie': 'a=1'})) is None
    assert bao_mat.same_origin(Headers({'origin': 'https://Banin.id.vn', 'host': 'banin.id.vn'}))
    assert not bao_mat.same_origin(Headers({'origin': 'https://banin.id.vn'}))
    assert not bao_mat.same_origin(Headers({'sec-fetch-site': 'same-site', 'origin': 'https://banin.id.vn', 'host': 'banin.id.vn'}))


def test_csrf_moi_phuong_thuc_ghi_va_multipart(may_khach, vao):
    """PUT / DELETE / PATCH và thân multipart (tai_len.nhan đọc form SAU xác thực) đi bằng cookie từ trang lạ: 403 khac_nguon trước mọi
    việc khác; từ chính trang thì qua lớp này (tuyến tự xét tiếp — 404 / 422 / 403 quyền, không phải khac_nguon)."""
    chuoi = _set_cookie(_dang_nhap(may_khach, vao))['']
    ca = [('PUT', '/api/v1/tiep-nhan/999999/ma', {'json': {'ma': 'AB 000001'}}), ('DELETE', '/api/v1/tiep-nhan/999999', {}),
          ('PATCH', '/api/v1/quan-tri/nguoi-dung/999999', {'json': {'phien_ban': 1}}),
          ('POST', '/api/v1/tiep-nhan/999999/trang', {'files': {'anh': ('a.jpg', b'\xff\xd8\xff', 'image/jpeg')}, 'data': {'loai': 'gcn'}})]
    for pt, d, than in ca:
        for dau in ({'Sec-Fetch-Site': 'cross-site'}, {'Origin': 'https://ke-xau.vn'}, {}):
            r = may_khach.request(pt, d, headers=_ck(chuoi, **dau), **than)
            assert (r.status_code, r.json()['ma']) == (403, 'khac_nguon'), (pt, d, dau)
        r = may_khach.request(pt, d, headers=_ck(chuoi, **CUNG), **than)
        assert r.json().get('ma') != 'khac_nguon', (pt, d, r.text)
