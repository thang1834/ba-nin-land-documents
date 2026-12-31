"""Tab Chỉ in CCCD qua cửa Rust (#1767 — rust/crates/may_chu/src/tuyen_ghi/nhap_don_chi_in.rs): GET …/nhap-don/anh-the/{loai}
(ảnh mặt thẻ đã cắt/nắn + nhật ký xem giấy tờ), POST …/nhap-don/chi-in-cccd/pdf (mỗi người một trang A4 hai mặt đúng cỡ thật,
xoay/cắt theo chỉnh), POST …/nhap-don/chi-in-cccd/gan (Lưu kèm người — lượt chép thật bản Rust nhường Python xử lý/đọc lại thẻ,
các lỗi trước đó bản Rust trả).

Cả ba tuyến chỉ bật bằng dòng đích danh (`CHI_DICH_DANH` — fixture may_nd thêm ba dòng `rust …`; `rust ghi *` / `so *` không tự
bật, ca riêng ở cuối file). Cùng cách so với test_cua_rust_nhap_don_pdf.py: mỗi ca gieo lại CSDL + kho tệp + thư mục phiên đơn,
gọi thẳng Python rồi qua cửa, so mã, header, thân từng byte (PDF so theo cấu trúc: số trang, cỡ trang, số ảnh), ảnh chụp mọi
bảng và thư mục phiên đơn trên đĩa. Ca bản Rust nhường có mong = 'python'. Bỏ qua khi chưa dựng nhị phân banin-may-chu; ca PDF
bỏ qua khi máy không có Edge / Chrome."""

import httpx
import pytest

from trung_tam.routers import nhap_don as ND

from . import so_cua
from .test_cua_rust import Cua
from .test_cua_rust_ghi import _anh, _so_anh, _so_tra_loi
from .test_cua_rust_ghi_nhap_don import may_nd  # noqa: F401 — fixture dùng chung
from .test_cua_rust_nhap_don_pdf import _cau_truc, _gieo_pdf, _so_pdf
from .test_cua_rust_nhap_don_word_phien import _thu_muc_phien

TUYEN = {('GET', '/api/v1/dia-ban/{id}/nhap-don/anh-the/{ten}'),
         ('POST', '/api/v1/dia-ban/{id}/nhap-don/chi-in-cccd/pdf'),
         ('POST', '/api/v1/dia-ban/{id}/nhap-don/chi-in-cccd/gan')}

DB = '/api/v1/dia-ban/{db0}/nhap-don'
A, P, G = DB + '/anh-the/', DB + '/chi-in-cccd/pdf', DB + '/chi-in-cccd/gan'
# (tên, người gọi, phương thức, đường dẫn, thân — '{khóa}' thay bằng id của ngữ cảnh, mã mong, bên trả lời)
CA = [
    # --- ảnh mặt thẻ đã cắt
    ('a_truoc', 'nv', 'GET', A + 'truoc?don_id={mo_xong}', None, 200, 'rust'),
    ('a_sau', 'nv', 'GET', A + 'sau?don_id={mo_xong}', None, 200, 'rust'),
    ('a_admin', 'admin', 'GET', A + 'truoc?don_id={mo_xong}', None, 200, 'rust'),
    ('a_nguoi_khac', 'nv3', 'GET', A + 'truoc?don_id={mo_xong}', None, 200, 'rust'),
    ('a_xem', 'xem', 'GET', A + 'truoc?don_id={mo_xong}', None, 403, 'rust'),
    ('a_khong_quyen', 'nv2', 'GET', A + 'truoc?don_id={mo_xong}', None, 403, 'rust'),
    ('a_chua_chup', 'nv', 'GET', A + 'sau?don_id={mo_rong}', None, 404, 'rust'),
    ('a_loi_xu_ly', 'nv', 'GET', A + 'truoc?don_id={mo_loi}', None, 404, 'rust'),
    ('a_don_dong', 'nv', 'GET', A + 'truoc?don_id={mo_dong}', None, 404, 'rust'),
    ('a_don_khong_co', 'nv', 'GET', A + 'truoc?don_id=999999', None, 404, 'rust'),
    ('a_dia_ban_khac', 'admin', 'GET', '/api/v1/dia-ban/{db1}/nhap-don/anh-the/truoc?don_id={mo_xong}', None, 404, 'rust'),
    ('a_khong_db', 'admin', 'GET', '/api/v1/dia-ban/999999/nhap-don/anh-the/truoc?don_id={mo_xong}', None, 404, 'rust'),
    ('a_loai_sai', 'nv', 'GET', A + 'chu_ky?don_id={mo_xong}', None, 422, 'rust'),
    ('a_thieu_don_id', 'nv', 'GET', A + 'truoc', None, 422, 'rust'),
    ('a_don_id_dai', 'nv', 'GET', A + 'truoc?don_id=' + '1' * 41, None, 422, 'rust'),
    ('a_don_id_chu', 'nv', 'GET', A + 'truoc?don_id=abc', None, 422, 'rust'),
    ('a_don_id_rong', 'nv', 'GET', A + 'truoc?don_id=', None, 422, 'rust'),
    ('a_chua_xu_ly', 'nv', 'GET', A + 'truoc?don_id={mo_chua}', None, None, 'python'),
    # --- Lưu kèm người: lỗi bản Rust trả, lượt chép thật nhường Python xử lý/đọc lại
    ('g_chep', 'nv', 'POST', G, {'tu_don_id': '{mo_xong}', 'den_don_id': '{mo_rong}'}, 200, 'python'),
    ('g_chua_co_anh', 'nv', 'POST', G, {'tu_don_id': '{mo_rong}', 'den_don_id': '{mo_xong}'}, 422, 'rust'),
    ('g_tu_khong_co', 'nv', 'POST', G, {'tu_don_id': '999999', 'den_don_id': '{mo_rong}'}, 404, 'rust'),
    ('g_den_khong_co', 'nv', 'POST', G, {'tu_don_id': '{mo_xong}', 'den_don_id': '999999'}, 404, 'rust'),
    ('g_den_dong', 'nv', 'POST', G, {'tu_don_id': '{mo_xong}', 'den_don_id': '{mo_dong}'}, 404, 'rust'),
    ('g_tu_chu', 'nv', 'POST', G, {'tu_don_id': 'abc', 'den_don_id': '{mo_rong}'}, 422, 'rust'),
    ('g_den_rong', 'nv', 'POST', G, {'tu_don_id': '{mo_xong}', 'den_don_id': ''}, 422, 'rust'),
    ('g_thieu_ca_hai', 'nv', 'POST', G, {}, 422, 'rust'),
    ('g_tu_so', 'nv', 'POST', G, {'tu_don_id': 5, 'den_don_id': '{mo_rong}'}, 422, 'rust'),
    ('g_xem', 'xem', 'POST', G, {'tu_don_id': '{mo_xong}', 'den_don_id': '{mo_rong}'}, 403, 'rust'),
    ('g_khong_quyen', 'nv2', 'POST', G, {'tu_don_id': '{mo_xong}', 'den_don_id': '{mo_rong}'}, 403, 'rust'),
    # --- PDF Chỉ in CCCD (lỗi không cần trình duyệt)
    ('p_rong', 'nv', 'POST', P, {'trang': []}, 422, 'rust'),
    ('p_thieu_trang', 'nv', 'POST', P, {}, 422, 'rust'),
    ('p_chua_co_anh', 'nv', 'POST', P, {'trang': [{'don_id': '{mo_rong}'}]}, 422, 'rust'),
    ('p_don_khong_co', 'nv', 'POST', P, {'trang': [{'don_id': '999999'}]}, 404, 'rust'),
    ('p_don_id_chu', 'nv', 'POST', P, {'trang': [{'don_id': 'abc'}]}, 422, 'rust'),
    ('p_don_id_thieu', 'nv', 'POST', P, {'trang': [{}]}, 422, 'rust'),
    ('p_trang_khong_phai_ds', 'nv', 'POST', P, {'trang': 'x'}, 422, 'rust'),
    ('p_trang_null', 'nv', 'POST', P, {'trang': None}, 422, 'rust'),
    ('p_qua_50', 'nv', 'POST', P, {'trang': [{'don_id': '{mo_rong}'}] * 51}, 422, 'rust'),
    ('p_xem', 'xem', 'POST', P, {'trang': [{'don_id': '{mo_xong}'}]}, 403, 'rust'),
    ('p_don_id_so', 'nv', 'POST', P, {'trang': [{'don_id': 5}]}, 422, 'python'),
    ('p_phong_chu', 'nv', 'POST', P, {'trang': [{'don_id': '{mo_xong}', 'truoc': {'phong': '2'}}]}, None, 'python'),
    ('p_chua_xu_ly', 'nv', 'POST', P, {'trang': [{'don_id': '{mo_chua}'}]}, None, 'python'),
]

CA_PDF = [
    ('p_mot_nguoi', 'nv', {'trang': [{'don_id': '{mo_xong}'}]}, 200, 'rust'),
    ('p_hai_nguoi_mot_trong', 'nv', {'trang': [{'don_id': '{mo_xong}'}, {'don_id': '{mo_rong}'}]}, 200, 'rust'),
    ('p_xoay_cat', 'nv', {'trang': [{'don_id': '{mo_xong}', 'truoc': {'xoay': 90, 'phong': 2, 'dx': 0.5, 'dy': 0},
                                     'sau': {'xoay': -90}}]}, 200, 'rust'),
    ('p_admin', 'admin', {'trang': [{'don_id': '{mo_xong}'}]}, 200, 'rust'),
]


def _thay(v, c):
    if isinstance(v, str):
        return v.format(**c) if '{' in v else v
    if isinstance(v, dict):
        return {k: _thay(x, c) for k, x in v.items()}
    if isinstance(v, list):
        return [_thay(x, c) for x in v]
    return v


def _goi(kh, c, ai, pt, duong, than):
    return kh.request(pt, duong.format(**c), headers=c['h'][ai], json=_thay(than, c) if than is not None else None)


@pytest.mark.parametrize('ten, ai, pt, duong, than, ma, ben', CA, ids=[x[0] for x in CA])
def test_nhu_python(may_nd, ten, ai, pt, duong, than, ma, ben):  # noqa: F811
    ra = []
    for kh in (may_nd.py, may_nd.rs):
        c = _gieo_pdf(may_nd)
        r = _goi(kh, c, ai, pt, duong, than)
        ra.append((r, _anh(may_nd), _thu_muc_phien(may_nd)))
    (a, anh_a, tm_a), (b, anh_b, tm_b) = ra
    assert b.headers.get('x-banin-cua', 'python') == ben and (ma is None or b.status_code == ma), \
        (a.status_code, b.status_code, b.text[:300])
    if a.headers.get('content-type') == 'application/pdf':
        assert not (kq := _so_pdf(a, b)), kq
    else:
        assert not (kq := _so_tra_loi(a, b, ())), (kq, a.text[:300], b.text[:300])
        assert a.content == b.content, (a.text[:300], b.text[:300])
    assert not (kq := _so_anh(anh_a, anh_b)), kq[:20]
    assert tm_a == tm_b, [k for k in set(tm_a) | set(tm_b) if tm_a.get(k) != tm_b.get(k)]


@pytest.mark.skipif(not ND.error()[0].find_browser(), reason='máy không có Edge / Chrome để in PDF')
@pytest.mark.parametrize('ten, ai, than, ma, ben', CA_PDF, ids=[x[0] for x in CA_PDF])
def test_pdf_nhu_python(may_nd, ten, ai, than, ma, ben):  # noqa: F811
    ra = []
    for kh in (may_nd.py, may_nd.rs):
        c = _gieo_pdf(may_nd)
        r = kh.post(P.format(**c), headers=c['h'][ai], json=_thay(than, c))
        ra.append((r, _anh(may_nd)))
    (a, anh_a), (b, anh_b) = ra
    assert b.headers.get('x-banin-cua', 'python') == ben and b.status_code == ma, (a.status_code, b.status_code, b.text[:300])
    assert not (kq := _so_pdf(a, b)), kq
    assert _cau_truc(b.content)[0][3] == 2, 'một trang A4 hai mặt thẻ'
    assert not (kq := _so_anh(anh_a, anh_b)), kq[:20]


def test_cong_tac_chung_khong_tu_bat_chi_in_cccd(may_nd):  # noqa: F811
    """`rust ghi *` + `so *` giữ cả ba tuyến ở Python — chỉ dòng đích danh mới bật (CHI_DICH_DANH)."""
    c = _gieo_pdf(may_nd)
    cua = Cua(may_nd.cong_py, {**may_nd.bien, 'BANIN_CUA_TAT': 'rust ghi *\nso *'}, may_nd.tm / 'cua_chi_in.log')
    try:
        with httpx.Client(base_url=cua.goc, headers=so_cua.CUNG_HOST, timeout=60,
                          limits=httpx.Limits(max_keepalive_connections=20, keepalive_expiry=1.0)) as kh:
            r = kh.get((A + 'truoc?don_id={mo_xong}').format(**c), headers=c['h']['nv'])
            assert r.status_code == 200 and 'x-banin-cua' not in r.headers
            r = kh.post(P.format(**c), headers=c['h']['nv'], json={'trang': []})
            assert r.status_code == 422 and 'x-banin-cua' not in r.headers
            r = kh.post(G.format(**c), headers=c['h']['nv'], json={'tu_don_id': '{mo_rong}'.format(**c),
                                                                   'den_don_id': '{mo_xong}'.format(**c)})
            assert r.status_code == 422 and 'x-banin-cua' not in r.headers
    finally:
        cua.dong()


def test_moi_tuyen_co_trong_bang_va_co_ca_rust_thanh_cong():
    """Mỗi tuyến của file này có dòng trong BANG của cửa và ít nhất một ca bản Rust trả lời thành công (gan: ca thành công
    nhường Python xử lý thẻ — bản Rust trả các lỗi, xem đầu file)."""
    import re
    from pathlib import Path
    bang = set(re.findall(r'tuyen_ghi!\(\s*(\w+),\s*"([^"]+)"',
                          (Path(__file__).resolve().parents[2] / 'rust/crates/may_chu/src/tuyen_ghi/mod.rs').read_text('utf-8')))
    assert TUYEN <= bang, TUYEN - bang
    ca = {(pt, re.sub(r'anh-the/(truoc|sau)$', 'anh-the/{ten}', d.split('?')[0].replace('{db0}', '{id}')))
          for _, _, pt, d, _, ma, ben in CA if ben == 'rust' and ma and ma < 300}
    ca |= {('POST', P.replace('{db0}', '{id}'))}
    assert TUYEN - {('POST', '/api/v1/dia-ban/{id}/nhap-don/chi-in-cccd/gan')} <= ca
