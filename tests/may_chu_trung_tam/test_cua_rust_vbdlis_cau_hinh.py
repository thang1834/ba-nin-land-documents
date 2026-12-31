"""Hai tuyến VBDLIS `cau-hinh` của cửa Rust (rust/crates/may_chu/src/tuyen/dia_ban.rs `cau_hinh_vbdlis`,
tuyen_ghi/quan_tri_dia_ban.rs `sua_vbdlis`) so với máy chủ Python.

1. `test_vbdlis_cau_hinh_trung_ban_python` — chuỗi yêu cầu chạy lần lượt trên Python rồi qua cửa
   (`rust ghi *` cho PUT; GET là tuyến đọc, mặc định chạy Rust), so từng trả lời (mã, header,
   JSON, thứ tự khóa) và ảnh chụp MỌI bảng. Gồm cả đường ghi thành công (PUT đổi cấu hình, PUT
   `{}` đặt lại mặc định) vì phiên bản và nhật ký đều xác định — không có mã theo giờ hay file
   theo sha256 như nhóm A.
2. `test_sua_cau_hinh_nhat_ky_va_phien_ban` — PUT thành công + GET sau PUT + dòng nhật ký,
   so theo cấu trúc (trước / sau, phiên bản cấu hình, `phien_ban` của địa bàn).

Dữ liệu phân biệt (bài học #989): db0 Cẩm Lý (ma_xa 07519) gieo sẵn cấu hình đầy đủ kiểu Cẩm Lý
với `phien_ban_cau_hinh` = 5 (không phải mặc định 1) để lần PUT đầu phải trả 6; db1 Xã A
(ma_xa None) giữ `{}` để PUT có `ma_dvhc` không bị kiểm lệch; db4 đã cất vẫn đọc được.

Chú ý: thân PUT chứa mẫu số biên nhận `KH2959.{ma_dvhc}.{to}.{thua}` — `_chay_vbdlis` KHÔNG
chạy `_dien` lên thân JSON (chỉ lên đường) để không thay nhầm các chỗ `{...}` trong giá trị.

Bỏ qua khi chưa dựng nhị phân banin-may-chu hay đang chạy ở chế độ HTTP thật.
"""

import httpx
import pytest
from sqlalchemy import select

from trung_tam import mo_hinh as M
from trung_tam.cau_hinh import Config
from trung_tam.vbdlis_cau_hinh import CAM_LY_TEMPLATE

from . import http_that, so_cua
from .test_cua_rust import Cua, _nhi_phan
from .test_cua_rust_ghi import (
    B,
    _anh,
    _bo_dem,
    _dien,
    _gieo,
    _so_anh,
    _so_tra_loi,
    _tra_bo_dem,
    sessionmaker_,
)

GET = '/api/v1/dia-ban/{db0}/vbdlis/cau-hinh'
GET1 = '/api/v1/dia-ban/{db1}/vbdlis/cau-hinh'
GET4 = '/api/v1/dia-ban/{db4}/vbdlis/cau-hinh'
PUT = '/api/v1/quan-tri-dia-ban/vbdlis/cau-hinh'

CH_MOI = {**CAM_LY_TEMPLATE, 'thoi_han': {'dat_nn': 'năm 2080', 'dat_o': 'Lâu dài'}, 'phien_ban_cau_hinh': 99}
CH_XA_KHAC = {**CAM_LY_TEMPLATE, 'ma_dvhc': '07777'}


class May:
    pass


@pytest.fixture(scope='module')
def may(engine_thu, url_thu, tmp_path_factory):
    """Máy chủ Python + cửa Rust bật mọi tuyến ghi, cùng CSDL thử."""
    if not _nhi_phan():
        pytest.skip('chưa dựng nhị phân banin-may-chu (cargo build trong rust/)')
    if http_that.bat():
        pytest.skip('chế độ HTTP thật dùng máy chủ khác')
    tm = tmp_path_factory.mktemp('cua_rust_vbdlis_cau_hinh')
    dist = tm / 'dist'
    dist.mkdir()
    (dist / 'index.html').write_text('<html></html>', encoding='utf-8')
    m = May()
    m.tm, m.engine, m.ten = tm, engine_thu, http_that.kiem_csdl_thu(url_thu)
    m.cau_hinh = Config(db_url=url_thu, web_dist=str(dist), old_web_dist=str(dist),
                         file_store=str(tm / 'kho'))
    m.bien = http_that.bien_may_chu(m.cau_hinh, tm)
    cum = http_that.CumMayChu(tm)
    m.cum = cum
    m.ds_cua = []
    bo_dem_dau = _bo_dem(engine_thu)
    try:
        m.cong_py = cum.cong(m.cau_hinh)
        m.py = httpx.Client(base_url=f'http://127.0.0.1:{m.cong_py}', headers=so_cua.CUNG_HOST, timeout=60, limits=httpx.Limits(max_keepalive_connections=20, keepalive_expiry=1.0))

        def bat_cua(**bien):
            c = Cua(m.cong_py, {**m.bien, **bien}, tm / f'cua_{len(m.ds_cua)}.log')
            m.ds_cua.append(c)
            return c

        m.bat_cua = bat_cua
        m.cua = bat_cua(BANIN_CUA_TAT='rust ghi *')
        m.rs = httpx.Client(base_url=m.cua.goc, headers=so_cua.CUNG_HOST, timeout=60, limits=httpx.Limits(max_keepalive_connections=20, keepalive_expiry=1.0))
        yield m
        m.py.close()
        m.rs.close()
    finally:
        for c in m.ds_cua:
            c.dong()
        cum.dong()
        http_that.don_bang(engine_thu, m.ten)
        _tra_bo_dem(engine_thu, bo_dem_dau)


def _gieo_vbdlis(m):
    """`_gieo` + db0 gieo sẵn cấu hình Cẩm Lý với `phien_ban_cau_hinh` = 5 (phân biệt với mặc định 1)."""
    c = _gieo(m)
    with sessionmaker_(m) as p:
        db0 = p.get(M.Locality, c['db0'])
        db0.cau_hinh_vbdlis = {**CAM_LY_TEMPLATE, 'phien_ban_cau_hinh': 5}
        p.commit()
    return c


def _chay_vbdlis(m, kh, buoc):
    """Như `test_cua_rust_ghi._chay` nhưng không `_dien` lên thân JSON (mẫu số biên nhận có `{...}`)."""
    c = _gieo_vbdlis(m)
    ra = []
    for b in buoc:
        dau = {**c['h'][b['ai']], **b['kw'].get('headers', {})}
        if b['khoa'] is not None:
            dau['Idempotency-Key'] = b['khoa']
        kw = {k: v for k, v in b['kw'].items() if k != 'headers'}
        r = kh.request(b['pt'], _dien(b['duong'], c), headers=dau, **kw)
        if b['luu']:
            assert r.status_code in (200, 201), (b['ten'], r.status_code, r.text[:500])
            c[b['luu']] = r.json()['id']
        ra.append(r)
    return ra, _anh(m)


def _so_chuoi_vbdlis(m, buoc):
    a, anh_a = _chay_vbdlis(m, m.py, buoc)
    b, anh_b = _chay_vbdlis(m, m.rs, buoc)
    lech = []
    for x, y, bu in zip(a, b, buoc):
        if kq := _so_tra_loi(x, y, bu['bo']):
            lech.append(f'{bu["ten"]}: {", ".join(kq[:6])}')
        ai = y.headers.get('x-banin-cua', 'python')
        if ai != bu['mong']:
            lech.append(f'{bu["ten"]}: {ai} trả lời, mong {bu["mong"]}')
    assert not lech, '\n'.join(lech)
    assert not (kq := _so_anh(anh_a, anh_b)), '\n'.join(kq[:30])


# ------------------------------------------------------------------------------------------------------------ test 1: chuỗi
BUOC = [
    # GET — 200 đúng hình, dữ liệu phân biệt: db0 có cấu hình đầy đủ (phiên 5), db1 {}, db4 đã cất vẫn đọc
    B('get_200', 'admin', 'GET', GET),
    B('get_200_xem', 'xem', 'GET', GET),
    B('get_200_nv', 'nv', 'GET', GET),
    B('get_200_xa_khac', 'nv', 'GET', GET1),
    B('get_200_da_cat', 'admin', 'GET', GET4),
    B('get_404', 'admin', 'GET', '/api/v1/dia-ban/999999/vbdlis/cau-hinh'),
    B('get_403', 'nv2', 'GET', GET),
    B('get_401', None, 'GET', GET),
    # PUT — 200: đổi cấu hình (phiên gửi 99 bị ghi đè → 6), GET sau PUT, {} đặt lại mặc định (→ 7)
    B('put_200', 'admin', 'PUT', PUT, json={'dia_ban': 'bac_ninh/cam_ly', 'cau_hinh': CH_MOI}),
    B('get_sau_put', 'admin', 'GET', GET),
    B('put_200_rong', 'admin', 'PUT', PUT, json={'dia_ban': 'bac_ninh/cam_ly', 'cau_hinh': {}}),
    # PUT — 200 ở xã không có ma_xa (không kiểm lệch mã ĐVHC), mã có khoảng trắng thì cắt rồi mới tìm (→ 8)
    B('put_200_xa_khac', 'admin', 'PUT', PUT, json={'dia_ban': 'bac_ninh/x_a', 'cau_hinh': CH_XA_KHAC}),
    B('put_200_khoang_trang', 'admin', 'PUT', PUT,
      json={'dia_ban': '  bac_ninh/cam_ly  ', 'cau_hinh': CH_MOI}),
    # PUT — 422 khuôn sai (mã ĐVHC 4 số, mã khác xã, khóa lạ, ngày sai, nhiều lỗi, lỗi lồng)
    B('put_422_ma_sai', 'admin', 'PUT', PUT,
      json={'dia_ban': 'bac_ninh/cam_ly', 'cau_hinh': {**CAM_LY_TEMPLATE, 'ma_dvhc': '7519'}}),
    B('put_422_ma_khac_xa', 'admin', 'PUT', PUT,
      json={'dia_ban': 'bac_ninh/cam_ly', 'cau_hinh': {**CAM_LY_TEMPLATE, 'ma_dvhc': '07777'}}),
    B('put_422_khoa_la', 'admin', 'PUT', PUT,
      json={'dia_ban': 'bac_ninh/cam_ly', 'cau_hinh': {**CAM_LY_TEMPLATE, 'khoa_la': 1}}),
    B('put_422_ngay_sai', 'admin', 'PUT', PUT,
      json={'dia_ban': 'bac_ninh/cam_ly', 'cau_hinh': {**CAM_LY_TEMPLATE, 'ngay_kiem_lai': '2026-13-40'}}),
    B('put_422_nhieu_loi', 'admin', 'PUT', PUT,
      json={'dia_ban': 'bac_ninh/cam_ly', 'cau_hinh': {'ma_dvhc': '1234', 'kieu_chu': 'x', 'zz': 1}}),
    B('put_422_long_nhau', 'admin', 'PUT', PUT,
      json={'dia_ban': 'bac_ninh/cam_ly',
            'cau_hinh': {**CAM_LY_TEMPLATE, 'nguon_goc': {'dat_nn': 5, 'zz': 1},
                         'so_bien_nhan': {'che_do': 'x'}}}),
    # PUT — 422 thân sai kiểu (dia_ban không phải chữ, cau_hinh không phải dict)
    B('put_422_dia_ban_sai_kieu', 'admin', 'PUT', PUT, json={'dia_ban': 5, 'cau_hinh': CH_MOI}),
    B('put_422_cau_hinh_sai_kieu', 'admin', 'PUT', PUT,
      json={'dia_ban': 'bac_ninh/cam_ly', 'cau_hinh': []}),
    # PUT — 404 trước 422 (khóa + tìm địa bàn trước khi kiểm khuôn), 403, 401
    B('put_404', 'admin', 'PUT', PUT, json={'dia_ban': 'x/khong_co', 'cau_hinh': CH_MOI}),
    B('put_404_truoc_422', 'admin', 'PUT', PUT,
      json={'dia_ban': 'x/khong_co', 'cau_hinh': {**CAM_LY_TEMPLATE, 'ma_dvhc': '7519'}}),
    B('put_403', 'nv', 'PUT', PUT, json={'dia_ban': 'bac_ninh/cam_ly', 'cau_hinh': CH_MOI}),
    B('put_401', None, 'PUT', PUT, json={'dia_ban': 'bac_ninh/cam_ly', 'cau_hinh': CH_MOI}),
    # PUT — nhường Python: số pydantic tự đổi kiểu ("5" → 5, 1.5 → 422), thân không phải đối tượng, thiếu Content-Type
    B('put_nhuong_chuoi_so', 'admin', 'PUT', PUT, mong='python',
      json={'dia_ban': 'bac_ninh/cam_ly', 'cau_hinh': {**CAM_LY_TEMPLATE, 'phien_ban_cau_hinh': '5'}}),
    B('put_nhuong_so_thuc', 'admin', 'PUT', PUT, mong='python',
      json={'dia_ban': 'bac_ninh/cam_ly', 'cau_hinh': {**CAM_LY_TEMPLATE, 'phien_ban_cau_hinh': 1.5}}),
    B('put_than_mang', 'admin', 'PUT', PUT, mong='python',
      content=b'[1,2]', headers={'Content-Type': 'application/json'}),
    B('put_khong_content_type', 'admin', 'PUT', PUT, mong='python',
      content=b'{"dia_ban": "bac_ninh/cam_ly", "cau_hinh": {}}'),
]


def test_vbdlis_cau_hinh_trung_ban_python(may):
    _so_chuoi_vbdlis(may, BUOC)


# ------------------------------------------------------------------------------------------------------------ test 2: PUT thành công (so cấu trúc)
def _chay_sua_thanh_cong(m, kh):
    """PUT đổi cấu hình + GET sau PUT → (trả lời, địa bàn, nhật ký)."""
    c = _gieo_vbdlis(m)
    h = c['h']['admin']
    r = kh.put(PUT, headers=h, json={'dia_ban': 'bac_ninh/cam_ly', 'cau_hinh': CH_MOI})
    assert r.status_code == 200, (r.status_code, r.text[:500])
    g = kh.get(f'/api/v1/dia-ban/{c["db0"]}/vbdlis/cau-hinh', headers=h)
    assert g.status_code == 200, (g.status_code, g.text[:300])
    with sessionmaker_(m) as p:
        db = p.get(M.Locality, c['db0'])
        nk = p.execute(select(M.AuditLog).where(M.AuditLog.hanh_dong == 'sua', M.AuditLog.doi_tuong == 'dia_ban',
                                              M.AuditLog.dia_ban_id == c['db0'])
                       .order_by(M.AuditLog.id)).scalars().all()
        assert len(nk) == 1, 'mỗi lần sửa ghi đúng 1 dòng nhật ký sua'
        n = nk[0]
        ra = {
            'tra_loi': r.json(), 'get': g.json(),
            'db': {'cau_hinh_vbdlis': db.cau_hinh_vbdlis, 'phien_ban': db.phien_ban},
            'nk': {'hanh_dong': n.hanh_dong, 'doi_tuong': n.doi_tuong, 'doi_tuong_id': n.doi_tuong_id,
                   'truoc': n.truoc, 'sau': n.sau, 'dia_ban_id': n.dia_ban_id,
                   'nguoi_dung_id': n.nguoi_dung_id},
        }
    return ra


def test_sua_cau_hinh_nhat_ky_va_phien_ban(may):
    a = _chay_sua_thanh_cong(may, may.py)
    b = _chay_sua_thanh_cong(may, may.rs)
    assert a == b
    # phiên gửi lên (99) bị ghi đè bằng phiên cũ (5) + 1; phien_ban của địa bàn tăng 1
    assert a['tra_loi'] == {'ok': True, 'dia_ban': 'bac_ninh/cam_ly', 'phien_ban_cau_hinh': 6}
    assert a['db']['phien_ban'] == 2
    assert a['db']['cau_hinh_vbdlis'] == {**CH_MOI, 'phien_ban_cau_hinh': 6}
    # nhật ký: trước là cấu hình gieo sẵn (phiên 5), sau là cấu hình mới (phiên 6)
    assert a['nk']['truoc'] == {'cau_hinh_vbdlis': {**CAM_LY_TEMPLATE, 'phien_ban_cau_hinh': 5}}
    assert a['nk']['sau'] == {'cau_hinh_vbdlis': {**CH_MOI, 'phien_ban_cau_hinh': 6}}
    assert a['nk']['nguoi_dung_id'] is not None
    # GET sau PUT thấy đúng cấu hình vừa lưu
    assert a['get']['ma'] == 'bac_ninh/cam_ly' and a['get']['ma_xa'] == '07519'
    assert a['get']['cau_hinh'] == {**CH_MOI, 'phien_ban_cau_hinh': 6}
