"""Hai tuyến trạng thái đơn của cửa Rust (rust/crates/may_chu/src/tuyen_ghi/trang_thai_don.rs `luu`, `hang_loat`)
so với máy chủ Python (trung_tam/ban_do.py `luu_trang_thai_don`, `chuyen_trang_thai_don_hang_loat`).

1. `test_trang_thai_don_trung_ban_python` — chuỗi yêu cầu chạy lần lượt trên Python rồi qua cửa
   (`rust ghi *` cho PUT; GET là tuyến đọc, mặc định chạy Rust), so từng trả lời (mã, header,
   JSON, thứ tự khóa) và ảnh chụp MỌI bảng. Gồm: GET thẻ (don rỗng / đã đánh dấu), GET tờ
   (thuộc tính GeoJSON có trạng thái đơn), tìm theo chủ (dòng có trạng thái đơn), PUT từng thửa
   (đổi ô, không đổi, 409, 422 giá trị / ô lạ / thửa không có trên tờ, 403, 404), PUT quy-chu
   làm thửa đổi phía ngoài-danh-sách → trong-danh-sách (trạng thái đơn giữ lại, tên cũ bỏ),
   đổi hàng loạt các thửa đã chọn (trạng thái đơn + In lại; đã đúng giá trị / không có thì bỏ qua
   với lý do, 205 thửa một lần — quá 200, 422 rỗng / quá 5000 / trạng thái sai, 403),
   Idempotency-Key.
2. `test_trang_thai_don_ghi_chu_don_dai` — ghi chú đơn quá dài → 422 cả hai bên (rành mạch hơn
   khi tách khỏi chuỗi dài).

Bản đồ gieo trên db0 (Cẩm Lý): bộ cam_ly, tờ 1 có thửa 1, 2, 3, 8 (8 ngoài danh sách phân loại),
tờ 3 có 205 thửa; Bước 1 TDP Một (1_1, 1_2, 1_3, 3_1…3_205) + TDP Hai (2_1); quy_chu_sua gieo
sẵn: 1_2 'đã kiểm, chưa ký', 1_3 ngoài-danh-sách 'đã kiểm, chưa ký' (tên 'Ngoài Ba'),
3_1…3_205 'đã kiểm, chưa ký'.

Bỏ qua khi chưa dựng nhị phân banin-may-chu hay đang chạy ở chế độ HTTP thật.
"""

import httpx
import pytest
from sqlalchemy import insert

from trung_tam import ban_do as BDT
from trung_tam import mo_hinh as M
from trung_tam.cau_hinh import Config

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

BD = '/api/v1/dia-ban/{db0}/ban-do'
THE = BD + '/thua?so_to=1&ma='
PUT = BD + '/trang-thai-don'
HL = BD + '/trang-thai-don/hang-loat'
MA_205 = [f'3_{i}' for i in range(1, 206)]
MA_5001 = [f'x_{i}' for i in range(5001)]

TUYEN = {
    ('PUT', '/api/v1/dia-ban/{id}/ban-do/trang-thai-don'),
    ('PUT', '/api/v1/dia-ban/{id}/ban-do/trang-thai-don/hang-loat'),
}      # test_cua_rust_ghi.py: hai tuyến này phủ ở file này


class May:
    pass


@pytest.fixture(scope='module')
def may(engine_thu, url_thu, tmp_path_factory):
    """Máy chủ Python + cửa Rust bật mọi tuyến ghi, cùng CSDL thử."""
    if not _nhi_phan():
        pytest.skip('chưa dựng nhị phân banin-may-chu (cargo build trong rust/)')
    if http_that.bat():
        pytest.skip('chế độ HTTP thật dùng máy chủ khác')
    tm = tmp_path_factory.mktemp('cua_rust_trang_thai_don')
    dist = tm / 'dist'
    dist.mkdir()
    (dist / 'index.html').write_text('<html></html>', encoding='utf-8')
    m = May()
    m.tm, m.engine, m.ten = tm, engine_thu, http_that.kiem_csdl_thu(url_thu)
    m.cau_hinh = Config(db_url=url_thu, web_dist=str(dist), old_web_dist=str(dist))
    m.bien = http_that.bien_may_chu(m.cau_hinh, tm)
    cum = http_that.CumMayChu(tm)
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


def _thua_gia(so, x0, **kw):
    """Một thửa của tờ JSON gọn (như test_cua_rust._thua_gia)."""
    vn = [[x0, 0], [x0 + 10, 0.5], [x0 + 10, 10], [x0, 10]]
    w = [[106.1 + x0 / 1e4, 21.200000000000003], [106.1 + (x0 + 10) / 1e4, 21.2], [106.10000000000001 + x0 / 1e4, 21.3]]
    t = {'so_thua': so, 'so_khac': [], 'ma_loai_dat': 'ODT', 'dien_tich': 100.0, 'dien_tich_tinh': 99.95, 'chu': 'Chủ Vẽ', 'dia_chi': '',
         'ghi_chu': '', 'canh_bao': '', 'vn2000': vn, 'wgs84': w, 'tam': [106.1 + (x0 + 5) / 1e4, 21.25]}
    t.update(kw)
    return {k: v for k, v in t.items() if v is not ...}


def _gieo_trang_thai_don(m):
    """`_gieo` + bản đồ db0: bộ cam_ly, tờ 1 (thửa 1, 2, 3, 8), tờ 3 (205 thửa), Bước 1 + quy_chu_sua gieo sẵn."""
    c = _gieo(m)
    with sessionmaker_(m) as p:
        db0 = c['db0']
        bo = M.MapSet(dia_ban_id=db0, ma='cam_ly', ten='Cẩm Lý', mau='#e53935', thu_tu=0, chinh=True)
        p.add(bo)
        p.flush()

        def them_to(so, thua):
            sha, nd = BDT.pack_sheet({'to': int(so), 'loi': '', 'thua': thua})
            p.add(M.MapSheet(bo_id=bo.id, so_to=so, sha256=sha, noi_dung=nd, so_thua=len(thua)))

        them_to('1', [_thua_gia(1, 0), _thua_gia(2, 20), _thua_gia(3, 40), _thua_gia(8, 120)])
        them_to('3', [_thua_gia(i, (i - 1) * 20) for i in range(1, 206)])

        def b1(ma, chu=''):
            to_, thua = ma.split('_')
            return {'Mã tờ-thửa': ma, 'Số tờ bản đồ': to_, 'Số thứ tự thửa đất': thua, 'Tên chủ': chu, 'Thông tin chủ': '',
                    'Địa chỉ thửa đất chi tiết': 'Xóm 1', 'Diện tích': '100', 'Mã loại đất': 'ONT', 'Tên loại đất': 'Đất ở', 'Ghi chú': '',
                    'Sheet nguồn': 'Đất ở - Có chủ', 'Lý do rà soát': ''}
        dong = [('TDP Một', 0, 'p1', b1('1_1', 'Nguyễn Văn Một')), ('TDP Một', 0, 'p1', b1('1_2', 'Nguyễn Văn Hai')),
                ('TDP Một', 0, 'p1', b1('1_3', 'Trần Thị Ba')), ('TDP Hai', 1, 'p2', b1('2_1', 'Lê Chín'))]
        dong += [('TDP Một', 0, 'p1', b1(f'3_{i}')) for i in range(1, 206)]
        p.execute(insert(M.ParcelClassification), [{'dia_ban_id': db0, 'tdp': t, 'thu_tu_tdp': i, 'phien': ph, 'ma_to_thua': g['Mã tờ-thửa'],
                                            'gia_tri': g} for t, i, ph, g in dong])
        luc = {'Trạng thái đơn': '2026-11-22 07:00:00'}
        p.add_all([M.OwnerAssignmentEdit(dia_ban_id=db0, ma_to_thua='1_2', nguoi_dung_id=c['id_admin'],
                               gia_tri={'TDP': 'TDP Một', 'Phiên': 'p1', 'Sheet': 'Đất ở - Có chủ',
                                        'Trạng thái đơn': 'đã kiểm, chưa ký', 'luc': luc}),
                   M.OwnerAssignmentEdit(dia_ban_id=db0, ma_to_thua='1_3', nguoi_dung_id=c['id_admin'],
                               gia_tri={'TDP': '', 'Phiên': '', 'Sheet': BDT.OUTSIDE_LIST, 'Tên chủ': 'Ngoài Ba',
                                        'Trạng thái đơn': 'đã kiểm, chưa ký', 'luc': luc})])
        p.execute(insert(M.OwnerAssignmentEdit), [{'dia_ban_id': db0, 'ma_to_thua': f'3_{i}', 'nguoi_dung_id': c['id_admin'],
                                         'gia_tri': {'TDP': 'TDP Một', 'Phiên': 'p1', 'Sheet': 'Đất ở - Có chủ',
                                                     'Trạng thái đơn': 'đã kiểm, chưa ký', 'luc': luc}} for i in range(1, 206)])
        p.commit()
    return c


def _chay_trang_thai_don(m, kh, buoc):
    """Như test_cua_rust_ghi._chay nhưng gieo bản đồ trạng thái đơn."""
    c = _gieo_trang_thai_don(m)
    ra = []
    for b in buoc:
        dau = {**c['h'][b['ai']], **b['kw'].get('headers', {})}
        if b['khoa'] is not None:
            dau['Idempotency-Key'] = b['khoa']
        kw = {k: _dien(v, c) for k, v in b['kw'].items() if k != 'headers'}
        r = kh.request(b['pt'], _dien(b['duong'], c), headers=dau, **kw)
        ra.append(r)
    return ra, _anh(m)


def _so_chuoi_trang_thai_don(m, buoc):
    a, anh_a = _chay_trang_thai_don(m, m.py, buoc)
    b, anh_b = _chay_trang_thai_don(m, m.rs, buoc)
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
GOC_TRONG = {'trang_thai': '', 'in_lai': '', 'ghi_chu_don': ''}
BUOC = [
    # GET thẻ: 1_1 chưa đánh dấu, 1_2 đã 'đã kiểm, chưa ký' (gieo sẵn)
    B('get_the_1_1', 'admin', 'GET', THE + '1_1'),
    B('get_the_1_2', 'admin', 'GET', THE + '1_2'),
    # GET tờ 1: thuộc tính GeoJSON có trạng thái đơn của 1_2
    B('get_to_1', 'admin', 'GET', BD + '/to?so_to=1'),
    # tìm theo chủ: dòng Nguyễn có trạng thái đơn
    B('get_tim_chu', 'admin', 'GET', BD + '/tim-chu?q=Nguyễn'),
    # PUT từng thửa: 1_1 → 'đã kiểm, chưa ký' + ghi chú đơn
    B('put_1_1', 'nv', 'PUT', PUT, json={'so_to': '1', 'ma': '1_1', 'gia_tri': {'trang_thai': 'đã kiểm, chưa ký', 'ghi_chu_don': 'chờ ký'},
                                            'goc': GOC_TRONG}),
    # PUT lại với goc cũ → 409 (giá trị đã đổi)
    B('put_1_1_409', 'nv', 'PUT', PUT, json={'so_to': '1', 'ma': '1_1', 'gia_tri': {'trang_thai': 'đã thu đơn'}, 'goc': GOC_TRONG}),
    # PUT không đổi gì → 200, da_luu rỗng
    B('put_1_1_khong_doi', 'nv', 'PUT', PUT, json={'so_to': '1', 'ma': '1_1',
                                                     'gia_tri': {'trang_thai': 'đã kiểm, chưa ký', 'ghi_chu_don': 'chờ ký'},
                                                     'goc': {'trang_thai': 'đã kiểm, chưa ký', 'in_lai': '', 'ghi_chu_don': 'chờ ký'}}),
    # 422: trạng thái sai, ô lạ, thửa không có trên tờ
    B('put_sai_trang_thai', 'nv', 'PUT', PUT, json={'so_to': '1', 'ma': '1_1', 'gia_tri': {'trang_thai': 'x'}, 'goc': GOC_TRONG}),
    B('put_sai_in_lai', 'nv', 'PUT', PUT, json={'so_to': '1', 'ma': '1_1', 'gia_tri': {'in_lai': 'x'}, 'goc': GOC_TRONG}),
    B('put_o_la', 'nv', 'PUT', PUT, json={'so_to': '1', 'ma': '1_1', 'gia_tri': {'chu': 'x'}, 'goc': GOC_TRONG}),
    B('put_khong_thua', 'nv', 'PUT', PUT, json={'so_to': '1', 'ma': '9_9', 'gia_tri': {'trang_thai': 'đã thu đơn'}, 'goc': GOC_TRONG}),
    # 403 / 404
    B('put_403_xem', 'xem', 'PUT', PUT, json={'so_to': '1', 'ma': '1_1', 'gia_tri': {'trang_thai': 'đã thu đơn'}, 'goc': GOC_TRONG}),
    B('put_403_nv2', 'nv2', 'PUT', PUT, json={'so_to': '1', 'ma': '1_1', 'gia_tri': {'trang_thai': 'đã thu đơn'}, 'goc': GOC_TRONG}),
    B('put_404', 'nv', 'PUT', '/api/v1/dia-ban/999999/ban-do/trang-thai-don',
      json={'so_to': '1', 'ma': '1_1', 'gia_tri': {'trang_thai': 'đã thu đơn'}, 'goc': GOC_TRONG}),
    # PUT 1_2 → 'đã thu đơn' (từ 'đã kiểm, chưa ký')
    B('put_1_2', 'nv', 'PUT', PUT, json={'so_to': '1', 'ma': '1_2', 'gia_tri': {'trang_thai': 'đã thu đơn'},
                                          'goc': {'trang_thai': 'đã kiểm, chưa ký', 'in_lai': '', 'ghi_chu_don': ''}}),
    # PUT 1_2 → 'đất đấu thầu' (trạng thái thứ sáu, 14/12/2026) rồi về 'đã thu đơn'
    B('put_1_2_dau_thau', 'nv', 'PUT', PUT, json={'so_to': '1', 'ma': '1_2', 'gia_tri': {'trang_thai': 'đất đấu thầu'},
                                                  'goc': {'trang_thai': 'đã thu đơn', 'in_lai': '', 'ghi_chu_don': ''}}),
    B('put_1_2_ve_thu_don', 'nv', 'PUT', PUT, json={'so_to': '1', 'ma': '1_2', 'gia_tri': {'trang_thai': 'đã thu đơn'},
                                                     'goc': {'trang_thai': 'đất đấu thầu', 'in_lai': '', 'ghi_chu_don': ''}}),
    # PUT 1_1: in_lai → 'chưa in' (D6: đánh dấu in lại)
    B('put_1_1_in_lai', 'nv', 'PUT', PUT, json={'so_to': '1', 'ma': '1_1', 'gia_tri': {'in_lai': 'chưa in'},
                                                 'goc': {'trang_thai': 'đã kiểm, chưa ký', 'in_lai': '', 'ghi_chu_don': 'chờ ký'}}),
    # Thửa 1_3: thẻ hiện tên Bước 1; quy-chu làm nó đổi phía ngoài-danh-sách → trong-danh-sách:
    # tên cũ ('Ngoài Ba') bỏ, trạng thái đơn ('đã kiểm, chưa ký') giữ lại
    B('get_the_1_3_truoc', 'admin', 'GET', THE + '1_3'),
    B('put_quy_chu_1_3', 'nv', 'PUT', BD + '/quy-chu', json={'so_to': '1', 'ma': '1_3', 'gia_tri': {'chu': 'Tên Mới Ba'},
                                                              'goc': {'chu': 'Trần Thị Ba', 'ghi_chu': ''}}),
    B('get_the_1_3_sau', 'admin', 'GET', THE + '1_3'),
    # Đổi hàng loạt các thửa đã chọn (17/12/2026): 1_1 + 1_3 chuyển, 1_2 đã đúng giá trị thì bỏ qua, 9_9 không có
    B('bulk', 'nv', 'PUT', HL, json={'ma': ['1_1', '1_2', '1_3', '9_9'], 'trang_thai': 'đã thu đơn'}),
    # Đổi riêng In lại cho thửa đã chọn; không chọn cột nào → 422; In lại sai → 422
    B('bulk_in_lai', 'nv', 'PUT', HL, json={'ma': ['1_2'], 'in_lai': 'đã in'}),
    B('bulk_khong_cot', 'nv', 'PUT', HL, json={'ma': ['1_1']}),
    B('bulk_sai_in_lai', 'nv', 'PUT', HL, json={'ma': ['1_1'], 'in_lai': 'x'}),
    # Chuyển hàng loạt 205 thửa một lần (quá 200)
    B('bulk_205', 'nv', 'PUT', HL, json={'ma': MA_205, 'trang_thai': 'đã thu đơn'}),
    # 422 hàng loạt: trạng thái sai, rỗng, quá 5000; 403
    B('bulk_sai', 'nv', 'PUT', HL, json={'ma': ['1_1'], 'trang_thai': 'x'}),
    B('bulk_rong', 'nv', 'PUT', HL, json={'ma': [], 'trang_thai': 'đã thu đơn'}),
    B('bulk_qua_lon', 'nv', 'PUT', HL, json={'ma': MA_5001, 'trang_thai': 'đã thu đơn'}),
    B('bulk_403', 'xem', 'PUT', HL, json={'ma': ['1_1'], 'trang_thai': 'đã thu đơn'}),
    # GET thẻ sau chuỗi: 1_1 đã 'đã thu đơn' + in_lai 'chưa in'
    B('get_the_1_1_sau', 'admin', 'GET', THE + '1_1'),
    # Idempotency-Key: cùng khóa trả đúng phản hồi đã lưu
    B('put_khoa', 'nv', 'PUT', PUT, khoa='k-don', json={'so_to': '1', 'ma': '1_1', 'gia_tri': {'ghi_chu_don': 'ghi mới'},
                                                         'goc': {'trang_thai': 'đã thu đơn', 'in_lai': 'chưa in', 'ghi_chu_don': 'chờ ký'}}),
    B('put_khoa_lai', 'nv', 'PUT', PUT, khoa='k-don', json={'so_to': '1', 'ma': '1_1', 'gia_tri': {'ghi_chu_don': 'ghi mới'},
                                                              'goc': {'trang_thai': 'đã thu đơn', 'in_lai': 'chưa in', 'ghi_chu_don': 'chờ ký'}}),
]


def test_trang_thai_don_trung_ban_python(may):
    _so_chuoi_trang_thai_don(may, BUOC)


# ------------------------------------------------------------------------------------------------------------ test 2: ghi chú đơn dài
def test_ghi_chu_don_dai_422(may):
    _so_chuoi_trang_thai_don(may, [
        B('put_ghi_chu_dai', 'nv', 'PUT', PUT, json={'so_to': '1', 'ma': '1_1', 'gia_tri': {'ghi_chu_don': 'x' * 2001},
                                                     'goc': GOC_TRONG}),
    ])
