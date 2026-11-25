"""Sổ bàn giao, xếp việc xuất báo cáo Bước 5 và tải báo cáo / thông báo qua cửa Rust (rust/crates/may_chu/src/tuyen_ghi/ban_giao.rs,
bao_cao.rs, tep/bao_cao.rs) trả lời và ghi CSDL đúng như máy chủ Python (routers/so_sach.py, routers/bao_cao.py).

Cách so như test_cua_rust_ghi.py: chạy LẦN LƯỢT cùng chuỗi yêu cầu trên cùng CSDL thử (xóa bảng, bộ đếm về 1, gieo lại, cùng kho tệp
giả) — một lần thẳng Python, một lần qua cửa — rồi so từng trả lời (cả thân và header của tệp tải về) và ảnh chụp mọi bảng (sổ bàn giao,
việc, nhật ký, sự kiện, khoa_lap). Ca bản Rust phải nhường nằm trong chuỗi với mong = 'python'."""

import hashlib
import os
import re
import time
from pathlib import Path

import httpx
import pytest

from trung_tam import mo_hinh as M
from trung_tam.cau_hinh import CauHinh

from . import http_that, so_cua
from .test_cua_rust import Cua, _nhi_phan
from .test_cua_rust_ghi import B, _anh, _bo_dem, _dien, _gieo, _so_anh, _so_tra_loi, _tra_bo_dem, sessionmaker_

GOC = Path(__file__).resolve().parents[2]
# Tuyến của bảng cửa mà test này phủ (test_cua_rust_ghi.py bỏ qua các tuyến này)
TUYEN = {('POST', '/api/v1/dia-ban/{id}/ban-giao'), ('DELETE', '/api/v1/dia-ban/{id}/ban-giao'), ('POST', '/api/v1/bao-cao/{id}/ban-giao'),
         ('DELETE', '/api/v1/bao-cao/{id}/ban-giao'), ('POST', '/api/v1/phien-ocr/{id}/bao-cao'), ('POST', '/api/v1/dia-ban/{id}/bao-cao-gom')}
TUYEN_TEP = {'/api/v1/bao-cao/{id}/tai', '/api/v1/bao-cao/{id}/thong-bao'}
GIO_TEP = int(time.time()) - 60          # giờ sửa của tệp trong kho giả: như nhau ở hai lần gieo (ETag, Last-Modified), chưa quá một giờ


class May:
    pass


@pytest.fixture(scope='module')
def may_bc(engine_thu, url_thu, tmp_path_factory):
    """Máy chủ Python + cửa Rust bật mọi tuyến ghi, cùng CSDL thử và cùng thư mục kho tệp."""
    if not _nhi_phan():
        pytest.skip('chưa dựng nhị phân banin-may-chu (cargo build trong rust/)')
    if http_that.bat():
        pytest.skip('chế độ HTTP thật dùng máy chủ khác')
    tm = tmp_path_factory.mktemp('cua_rust_bao_cao')
    dist = tm / 'dist'
    dist.mkdir()
    (dist / 'index.html').write_text('<html></html>', encoding='utf-8')
    m = May()
    m.tm, m.engine, m.ten, m.kho = tm, engine_thu, http_that.kiem_csdl_thu(url_thu), tm / 'kho'
    m.cau_hinh = CauHinh(db_url=url_thu, web_dist=str(dist), web_dist_cu=str(dist), kho_tep=str(m.kho))
    m.bien = http_that.bien_may_chu(m.cau_hinh, tm)
    cum = http_that.CumMayChu(tm)
    bo_dem_dau = _bo_dem(engine_thu)
    m.ds_cua = []
    try:
        m.cong_py = cum.cong(m.cau_hinh)
        m.py = httpx.Client(base_url=f'http://127.0.0.1:{m.cong_py}', headers=so_cua.CUNG_HOST, timeout=60)
        m.cua = Cua(m.cong_py, {**m.bien, 'BANIN_CUA_TAT': 'rust ghi *'}, tm / 'cua.log')
        m.ds_cua.append(m.cua)
        m.rs = httpx.Client(base_url=m.cua.goc, headers=so_cua.CUNG_HOST, timeout=60)
        yield m
        m.py.close()
        m.rs.close()
    finally:
        for c in m.ds_cua:
            c.dong()
        cum.dong()
        http_that.don_bang(engine_thu, m.ten)
        _tra_bo_dem(engine_thu, bo_dem_dau)


TEP = {'xlsx': b'PK xlsx bao cao 1', 'docx': b'PK docx thong bao', 'mat': b'khong con tren dia'}
S = {k: hashlib.sha256(v).hexdigest() for k, v in TEP.items()}


def _gieo_bc(m):
    """_gieo của test_cua_rust_ghi + phiên OCR đã xong của các thôn, bảng rà soát, báo cáo đã xuất, sổ bàn giao có sẵn, kho tệp."""
    c = _gieo(m)
    for f in m.kho.rglob('*'):
        if f.is_file():
            f.unlink()
    for k in ('xlsx', 'docx'):
        p = m.kho / S[k][:2] / S[k][2:4] / S[k]
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(TEP[k])
        os.utime(p, (GIO_TEP, GIO_TEP))
    from datetime import date
    with sessionmaker_(m) as p:
        def them(x):
            p.add(x)
            p.flush()
            return x
        db0, db1 = c['db0'], c['db1']
        them(M.Thon(dia_ban_id=db0, ten='Gamma', thu_tu=2))
        them(M.Thon(dia_ban_id=db0, ten='Chưa OCR', thu_tu=3))
        po = {k: them(M.PhienOcr(dia_ban_id=d, ma=ma, manifest=mf, tong_ket=tk)) for k, d, ma, mf, tk in (
            ('a', db0, 'ocr_alpha', {'don_vi': 'Alpha'}, {'ho_so': 2}), ('b', db0, 'ocr_beta', {}, {}), ('ddk', db0, 'ddk_alpha', {}, {}),
            ('g', db0, 'ocr_gamma', {}, {}), ('chua', db0, 'ocr_chua_ocr', None, None), ('x', db1, 'ocr_x', {}, {}))}
        c.update({f'po_{k}': v.id for k, v in po.items()})
        for k, bang, ma in (('a', 'ra_soat.xlsx', 'HS1'), ('a', 'ra_soat.xlsx', 'HS2'), ('a', 'ra_soat_cu.xlsx', 'HS1'), ('b', 'ra_soat.xlsx', 'B1'),
                            ('ddk', 'ra_soat.xlsx', 'CHUACOGIAY_1'), ('g', 'khac.xlsx', 'G1'), ('x', 'ra_soat.xlsx', 'X1')):
            them(M.RaSoatDong(phien_ocr_id=po[k].id, bang=bang, ma_dong=f'{ma}#1', ma_ho_so=ma, trang_thai='Đã kiểm', ghi_chu='', gia_tri={},
                              may={}))
        tep = {k: them(M.Tep(sha256=S[k], co=len(TEP[k]))) for k in TEP}
        ho_so = {'HS1': {'phien': 'ocr_alpha', 'thon': 'Alpha', 'dong': 2, 'dau': 'abc'}, 'hs1': {'phien': 'x', 'dong': 9},
                 'ĐĐ 1': {'thon': '', 'dong': None, 'dau': 0}, ' ': {'phien': 'y'}, 'HS2': {}}
        bc = {k: them(M.BaoCao(dia_ban_id=d, phien_ocr_id=pid, ten=ten, duong_dan=dd, tep_id=tep[t].id, kiem=kiem)) for k, d, pid, ten, dd, t, kiem in (
            ('a', db0, po['a'].id, 'Báo cáo Alpha.xlsx', 'dot/ocr_alpha/bao_cao/Báo cáo Alpha.xlsx', 'xlsx',
             {'dong': 3, 'ho_so': ho_so, 'thong_bao': {'tep_id': tep['docx'].id, 'ten': 'Thông báo kết quả.docx'}}),
            ('rong', db0, po['a'].id, 'BC_rong.xlsx', 'dot/ocr_alpha/bao_cao/BC_rong.xlsx', 'xlsx', {'ho_so': {}, 'thong_bao': {'ten': 'x'}}),
            ('tb', db0, None, 'Gom.xlsx', 'bao_cao_ocr/Gom.xlsx', 'xlsx', {'thong_bao': {'tep_id': tep['docx'].id}}),
            ('la', db0, po['a'].id, 'BC_la.xlsx', 'dot/ocr_alpha/bao_cao/BC_la.xlsx', 'mat', {'ho_so': {'Z': {'phien': 5}}}),
            ('x', db1, po['x'].id, 'BC_x.xlsx', 'dot/ocr_x/bao_cao/BC_x.xlsx', 'xlsx', {'ho_so': {'X1': {'dong': 1}}}))}
        c.update({f'bc_{k}': v.id for k, v in bc.items()})
        for ma, bao_cao in (('A1', 'R0'), ('a2', 'R0'), ('HS1', 'dot/ocr_alpha/bao_cao/Báo cáo Alpha.xlsx')):
            them(M.BanGiao(dia_ban_id=db0, bao_cao=bao_cao, ma_ho_so=ma, khoa_ma=ma.lower(), ngay=date(2026, 11, 1), so_dong=1, may='Máy cũ'))
        p.commit()
    return c


DB, BC, PO = '/api/v1/dia-ban', '/api/v1/bao-cao', '/api/v1/phien-ocr'
HO_SO = {'HS 9': {'phien': 'ocr_alpha', 'thon': 'Alpha', 'dong': 3, 'dau': 'd1'}, 'hs 9': {'phien': 'ocr_beta'}, 'Ab': {'dong': 0, 'x': 1},
         'ß': {}, 'SS': {'dau': 'd2'}, 'aB': {'thon': 'Beta'}}
BUOC = [
    # --- POST / DELETE /dia-ban/{id}/ban-giao
    B('danh_dau', 'nv', 'POST', DB + '/{db0}/ban-giao', khoa='k-dd', json={'bao_cao': 'R1', 'ngay': '2026-11-20', 'ghi_chu': '  ghi \t chú\x1f x ',
                                                                         'ho_so': HO_SO}),
    B('danh_dau_lai', 'nv', 'POST', DB + '/{db0}/ban-giao', khoa='k-dd', json={'bao_cao': 'R1', 'ngay': '2026-11-20', 'ghi_chu': '  ghi \t chú\x1f x ',
                                                                             'ho_so': HO_SO}),
    B('danh_dau_khoa_khac_than', 'nv', 'POST', DB + '/{db0}/ban-giao', khoa='k-dd', json={'bao_cao': 'R2', 'ho_so': {'A': {}}}),
    B('danh_dau_thay', 'admin', 'POST', DB + '/{db0}/ban-giao', json={'bao_cao': 'R0', 'ngay': None, 'ho_so': {'A1': {'dong': 7}}}),
    B('danh_dau_hom_nay', 'nv', 'POST', DB + '/{db0}/ban-giao', content=b'{"bao_cao": "R3", "ho_so": {"Q": {"phien": "a"}, "Q": {"thon": "b"}}}',
      headers={'Content-Type': 'application/json'}),
    B('danh_dau_thieu', 'nv', 'POST', DB + '/{db0}/ban-giao', json={'ghi_chu': 5}),
    B('danh_dau_rong', 'nv', 'POST', DB + '/{db0}/ban-giao', json={'bao_cao': '', 'ho_so': {}}),
    B('danh_dau_ho_so_mang', 'nv', 'POST', DB + '/{db0}/ban-giao', json={'bao_cao': 'x' * 501, 'ho_so': ['A']}),
    B('danh_dau_ho_so_null', 'nv', 'POST', DB + '/{db0}/ban-giao', json={'bao_cao': 'R', 'ho_so': None, 'ghi_chu': 'g' * 1001}),
    B('danh_dau_ma_trong', 'nv', 'POST', DB + '/{db0}/ban-giao', json={'bao_cao': 'R4', 'ho_so': {'A': {}, '  ': {}}}),
    B('danh_dau_ma_dai', 'nv', 'POST', DB + '/{db0}/ban-giao', json={'bao_cao': 'R4', 'ho_so': {'M' * 251: {}}}),
    B('danh_dau_ngay_la', 'nv', 'POST', DB + '/{db0}/ban-giao', 'python', json={'bao_cao': 'R5', 'ngay': '20/11/2026', 'ho_so': {'A': {}}}),
    B('danh_dau_dong_chu', 'nv', 'POST', DB + '/{db0}/ban-giao', 'python', json={'bao_cao': 'R5', 'ho_so': {'A': {'dong': '5'}}}),
    B('danh_dau_phien_null', 'nv', 'POST', DB + '/{db0}/ban-giao', 'python', json={'bao_cao': 'R5', 'ho_so': {'A': {'phien': None}}}),
    B('danh_dau_dong_am', 'nv', 'POST', DB + '/{db0}/ban-giao', 'python', json={'bao_cao': 'R5', 'ho_so': {'A': {'dong': -1}}}),
    B('danh_dau_khong_db', 'nv', 'POST', DB + '/999999/ban-giao', json={'bao_cao': 'R', 'ho_so': {'A': {}}}),
    B('danh_dau_chi_xem', 'xem', 'POST', DB + '/{db0}/ban-giao', json={'bao_cao': 'R', 'ho_so': {'A': {}}}),
    B('danh_dau_chua_dang_nhap', None, 'POST', DB + '/{db0}/ban-giao', json={'bao_cao': 'R', 'ho_so': {'A': {}}}),
    B('bo', 'nv', 'DELETE', DB + '/{db0}/ban-giao?bao_cao=R1', khoa='k-bo'),
    B('bo_lai', 'nv', 'DELETE', DB + '/{db0}/ban-giao?bao_cao=R1', khoa='k-bo'),
    B('bo_chua_co', 'nv', 'DELETE', DB + '/{db0}/ban-giao?bao_cao=R9&bao_cao=R+3'),
    B('bo_thieu', 'nv', 'DELETE', DB + '/{db0}/ban-giao'),
    B('bo_khong_quyen', 'nv2', 'DELETE', DB + '/{db0}/ban-giao?bao_cao=R0'),
    B('bo_nul', 'nv', 'DELETE', DB + '/{db0}/ban-giao?bao_cao=%00', 'python', bo=('loi', 'ma_loi')),     # Python 500
    # --- POST / DELETE /bao-cao/{id}/ban-giao
    B('bc_danh_dau', 'nv', 'POST', BC + '/{bc_a}/ban-giao', khoa='k-bc', json={'ngay': '2026-11-21', 'ghi_chu': ' bàn  giao '}),
    B('bc_danh_dau_lai', 'nv', 'POST', BC + '/{bc_a}/ban-giao', khoa='k-bc', json={'ngay': '2026-11-21', 'ghi_chu': ' bàn  giao '}),
    B('bc_danh_dau_thay', 'admin', 'POST', BC + '/{bc_a}/ban-giao', json={}),
    B('bc_rong', 'nv', 'POST', BC + '/{bc_rong}/ban-giao', json={'ghi_chu': 'x'}),
    B('bc_la', 'nv', 'POST', BC + '/{bc_la}/ban-giao', 'python', json={}),
    B('bc_ghi_chu_dai', 'nv', 'POST', BC + '/{bc_a}/ban-giao', json={'ghi_chu': 'g' * 1001}),
    B('bc_khong_co', 'nv', 'POST', BC + '/999999/ban-giao', json={}),
    B('bc_chi_xem', 'nv', 'POST', BC + '/{bc_x}/ban-giao', json={}),
    B('bc_bo', 'nv', 'DELETE', BC + '/{bc_a}/ban-giao', khoa='k-bcbo'),
    B('bc_bo_lai', 'nv', 'DELETE', BC + '/{bc_a}/ban-giao', khoa='k-bcbo'),
    B('bc_bo_chua_co', 'nv', 'DELETE', BC + '/{bc_rong}/ban-giao'),
    B('bc_bo_khong_co', 'nv', 'DELETE', BC + '/999999/ban-giao'),
    B('bc_bo_chi_xem', 'xem', 'DELETE', BC + '/{bc_a}/ban-giao'),
    # --- xếp việc xuất báo cáo một phiên
    B('xuat', 'nv', 'POST', PO + '/{po_a}/bao-cao', khoa='k-xuat', json={}),
    B('xuat_lai', 'nv', 'POST', PO + '/{po_a}/bao-cao', khoa='k-xuat', json={}),
    B('xuat_da_co', 'nv', 'POST', PO + '/{po_a}/bao-cao', json={'bang': 'ra_soat_cu.xlsx'}),
    B('xuat_du', 'admin', 'POST', PO + '/{po_b}/bao-cao', json={'bang': 'ra_soat.xlsx', 'tach_chua_dat': True, 'pham_vi': 'sua-sau-ban-giao',
                                                               'xuat_ho_so': 'chung', 'thong_bao': True, 'tb_so_dau': 12, 'tb_ngay': '2026-11-22'}),
    B('xuat_tb_trong', 'nv', 'POST', PO + '/{po_ddk}/bao-cao', json={'thong_bao': True, 'xuat_ho_so': 'khong', 'pham_vi': 'tat-ca', 'tb_so_dau': None}),
    B('xuat_khong_bang', 'nv', 'POST', PO + '/{po_g}/bao-cao', json={}),
    B('xuat_bang_la', 'nv', 'POST', PO + '/{po_g}/bao-cao', json={'bang': 'khac.xlsx', 'pham_vi': 'tat-ca', 'xuat_ho_so': 'theo-ho-so'}),
    B('xuat_sai', 'nv', 'POST', PO + '/{po_a}/bao-cao', json={'tach_chua_dat': None, 'pham_vi': 'x', 'xuat_ho_so': 1, 'tb_so_dau': 0,
                                                             'bang': 'b' * 201}),
    B('xuat_so_lon', 'nv', 'POST', PO + '/{po_a}/bao-cao', json={'tb_so_dau': 1000000}),
    B('xuat_ngay_la', 'nv', 'POST', PO + '/{po_a}/bao-cao', 'python', json={'tb_ngay': '2026-11-22T00:00:00'}),
    B('xuat_bool_so', 'nv', 'POST', PO + '/{po_a}/bao-cao', 'python', json={'thong_bao': 1}),
    B('xuat_khong_co', 'nv', 'POST', PO + '/999999/bao-cao', json={}),
    B('xuat_chi_xem', 'xem', 'POST', PO + '/{po_a}/bao-cao', json={}),
    B('xuat_xa_khac', 'nv', 'POST', PO + '/{po_x}/bao-cao', json={}),
    # --- báo cáo gom
    B('gom_thieu_bang', 'nv', 'POST', DB + '/{db0}/bao-cao-gom', json={}),
    B('gom_rong', 'nv', 'POST', DB + '/{db0}/bao-cao-gom', json={'thon': []}),
    B('gom_la', 'nv', 'POST', DB + '/{db0}/bao-cao-gom', json={'thon': ['Alpha', 'Chưa OCR', 'Không có', 'Chưa OCR']}),
    B('gom', 'nv', 'POST', DB + '/{db0}/bao-cao-gom', khoa='k-gom', json={'thon': ['Beta', 'Alpha', 'Beta'], 'kem_ddk': True, 'thong_bao': True,
                                                                         'tb_so_dau': 5}),
    B('gom_lai', 'nv', 'POST', DB + '/{db0}/bao-cao-gom', khoa='k-gom', json={'thon': ['Beta', 'Alpha', 'Beta'], 'kem_ddk': True, 'thong_bao': True,
                                                                             'tb_so_dau': 5}),
    B('gom_da_co', 'nv', 'POST', DB + '/{db0}/bao-cao-gom', json={'thon': ['Alpha', 'Beta']}),
    B('gom_mot_phien_da_co', 'nv', 'POST', DB + '/{db0}/bao-cao-gom', json={'thon': ['Alpha'], 'xuat_ho_so': 'theo-ho-so'}),
    B('gom_mot_ddk', 'nv', 'POST', DB + '/{db0}/bao-cao-gom', json={'thon': ['Beta'], 'kem_ddk': True}),
    B('gom_chua_xong', 'nv', 'POST', DB + '/{db1}/bao-cao-gom', json={}),
    B('gom_sai', 'nv', 'POST', DB + '/{db0}/bao-cao-gom', json={'thon': 'Alpha', 'kem_ddk': None, 'pham_vi': None}),
    B('gom_thon_so', 'nv', 'POST', DB + '/{db0}/bao-cao-gom', 'python', json={'thon': [1]}),
    B('gom_khong_db', 'nv', 'POST', DB + '/999999/bao-cao-gom', json={}),
    B('gom_khong_quyen', 'nv2', 'POST', DB + '/{db0}/bao-cao-gom', json={}),
    # --- tải báo cáo / thông báo (GET có nhật ký)
    B('tai', 'nv', 'GET', BC + '/{bc_a}/tai'),
    B('tai_xa_chi_xem', 'nv', 'GET', BC + '/{bc_x}/tai'),
    B('tai_khong_co', 'nv', 'GET', BC + '/999999/tai'),
    B('tai_khong_quyen', 'nv2', 'GET', BC + '/{bc_a}/tai'),
    B('tai_chua_dang_nhap', None, 'GET', BC + '/{bc_a}/tai'),
    B('tai_mat_tep', 'nv', 'GET', BC + '/{bc_la}/tai', 'python'),
    B('tai_range', 'nv', 'GET', BC + '/{bc_a}/tai', 'python', headers={'Range': 'bytes=0-3'}),
    B('thong_bao', 'xem', 'GET', BC + '/{bc_a}/thong-bao'),
    B('thong_bao_ten_mac_dinh', 'nv', 'GET', BC + '/{bc_tb}/thong-bao'),
    B('thong_bao_khong_kem', 'nv', 'GET', BC + '/{bc_rong}/thong-bao'),
    B('thong_bao_khong_kem_2', 'nv', 'GET', BC + '/{bc_x}/thong-bao'),
    B('thong_bao_khong_quyen', 'nv2', 'GET', BC + '/{bc_a}/thong-bao'),
]


def _chay(m, kh):
    c = _gieo_bc(m)
    ra = []
    for b in BUOC:
        dau = {**c['h'][b['ai']], **b['kw'].get('headers', {})}
        if b['khoa'] is not None:
            dau['Idempotency-Key'] = b['khoa']
        kw = {k: _dien(v, c) for k, v in b['kw'].items() if k != 'headers'}
        ra.append(kh.request(b['pt'], _dien(b['duong'], c), headers=dau, **kw))
    return ra, _anh(m)


def test_ban_giao_bao_cao_trung_ban_python(may_bc):
    ra_py, anh_py = _chay(may_bc, may_bc.py)
    ra_rs, anh_rs = _chay(may_bc, may_bc.rs)
    lech = []
    for b, a, r in zip(BUOC, ra_py, ra_rs):
        if kq := _so_tra_loi(a, r, b['bo']):
            lech.append(f'{b["ten"]}: {", ".join(kq[:6])}')
        ai = r.headers.get('x-banin-cua', 'python')
        if ai != b['mong']:
            lech.append(f'{b["ten"]}: {ai} trả lời, mong {b["mong"]}')
    assert not lech, '\n'.join(lech)
    assert not (kq := _so_anh(anh_py, anh_rs)), '\n'.join(kq[:30])
    ma = {r.status_code for r in ra_rs}
    assert {200, 201, 401, 403, 404, 409, 422} <= ma, ma
    phat_lai = [b['ten'] for b, r in zip(BUOC, ra_rs) if r.headers.get('idempotent-replayed') == 'true']
    assert phat_lai == ['danh_dau_lai', 'bo_lai', 'bc_danh_dau_lai', 'bc_bo_lai', 'xuat_lai', 'gom_lai'], phat_lai
    ten = {b['ten']: r for b, r in zip(BUOC, ra_rs)}
    assert ten['tai'].content == TEP['xlsx'] and ten['thong_bao'].content == TEP['docx']
    assert ten['danh_dau'].json()['so_ho_so'] == 3 and ten['bc_danh_dau'].json()['so_ho_so'] == 3
    # mọi tuyến của bảng cửa do test này phủ đều được bản Rust làm thành công ít nhất một lần
    da_lam = {(b['pt'], re.sub(r'\{\w+\}|(?<=/)\d+(?=/|$)', '{id}', b['duong'].split('?')[0])) for b, r in zip(BUOC, ra_rs)
              if r.headers.get('x-banin-cua') == 'rust' and r.status_code < 300}
    assert TUYEN <= da_lam and {('GET', t) for t in TUYEN_TEP} <= da_lam, (TUYEN | {('GET', t) for t in TUYEN_TEP}) - da_lam
    bang = set(re.findall(r'tuyen_ghi!\(\s*(\w+),\s*"([^"]+)"', (GOC / 'rust/crates/may_chu/src/tuyen_ghi/mod.rs').read_text('utf-8')))
    assert TUYEN <= bang
    tep = set(re.findall(r'tuyen_tep!\("([^"]+)",\s*[\w:]+,\s*ghi\)', (GOC / 'rust/crates/may_chu/src/tep/mod.rs').read_text('utf-8')))
    assert tep == TUYEN_TEP, tep


def test_tai_bao_cao_mac_dinh_ve_python(may_bc):
    """Tuyến tải có ghi nhật ký là tuyến ghi của công tắc: không có dòng `rust` thì Python trả lời; `so` cũng là Python."""
    c = _gieo_bc(may_bc)
    for bien in ({}, {'BANIN_CUA_TAT': 'so *'}, {'BANIN_CUA_TAT': 'rust *'}):
        cua = Cua(may_bc.cong_py, {**may_bc.bien, **bien}, may_bc.tm / f'cua_mac_dinh_{len(may_bc.ds_cua)}.log')
        may_bc.ds_cua.append(cua)
        with httpx.Client(base_url=cua.goc, headers=so_cua.CUNG_HOST, timeout=60) as kh:
            r = kh.get(f'{BC}/{c["bc_a"]}/tai', headers=c['h']['nv'])
        assert r.status_code == 200 and 'x-banin-cua' not in r.headers, bien
        cua.dong()
