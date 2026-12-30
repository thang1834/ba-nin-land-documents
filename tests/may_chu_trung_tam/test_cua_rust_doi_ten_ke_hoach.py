"""Bảng kế hoạch đổi tên tính lại theo ô sửa qua cửa Rust (`POST /viec/{id}/doi-ten/ke-hoach` — rust/crates/may_chu/src/tuyen_ghi/
doi_ten_ke_hoach.rs) trùng từng byte bản Python (may_tho.ke_hoach_doi_ten = doi_ten_gcn.recalculate + _process_duplicates + plan_summary): chắc,
cần kiểm (tick / chưa tick), chưa có mã, chưa đọc, sửa tay, mã gõ sai dạng, đã đúng tên, trùng tên mới, trùng mã chuyển vào _trung (kể cả
tên đã có trong _trung), GCN tách / đã tách, nối -GCN. Không ghi gì: so cả ảnh chụp mọi bảng. Bỏ qua khi chưa dựng nhị phân."""

import re
from pathlib import Path

import pytest

from trung_tam import mo_hinh as M

from .test_cua_rust import _phien
from .test_cua_rust_ghi import GIO, _anh, _so_anh, _so_tra_loi, sessionmaker_
from .test_cua_rust_ghi_nhap import _gieo_nhap, may_nhap  # noqa: F401 — fixture máy chủ Python + cửa `rust ghi *`

GOC = Path(__file__).resolve().parents[2]
TUYEN = {('POST', '/api/v1/viec/{id}/doi-ten/ke-hoach')}


def _n(ten, ma='', khoa=None, tach=False, trang=(), da_doc=True, da_tach='', kiem=False, ghi_chu='', anh='', **kw):
    return {'ten': ten, 'khoa': khoa or ten, 'tach': tach, 'cac_trang': list(trang), 'anh': anh, 'may_doc': 'rapid', 'ma_may': ma,
            'da_doc': da_doc, 'da_tach': da_tach, 'kiem': kiem, 'ghi_chu_may': ghi_chu, **kw}


KE_HOACH = [_n('a.pdf', 'CI 540241', anh='a' * 64), _n('CI540241.pdf', 'CI 540241'), _n('b.pdf', 'AB 123456', kiem=True, ghi_chu='Chỉ một lần đọc ra mã'),
            _n('c.pdf'), _n('d.pdf', da_doc=False), _n('e.pdf', 'CD 111111', khoa='e.pdf|0', tach=True, trang=(3, 4)),
            _n('e.pdf', 'CD 222222', khoa='e.pdf|1', tach=True, trang=(5,), da_tach='CD222222.pdf'), _n('f.pdf', 'CI 540241'),
            _n('g.pdf', 'GH 333333', kiem=True), _n('h.pdf', 'GH 333333'), _n('i.pdf', 'IJ 44444444'), _n('j.pdf', 'K 555555')]


def _gieo(m):
    c = _gieo_nhap(m)
    db0, db1 = c['db0'], c['db1']
    with sessionmaker_(m) as p:
        v = [M.Viec(dia_ban_id=db0, loai='doi_ten_doc', trang_thai='xong', ket_qua={'ke_hoach': KE_HOACH, 'trung_da_co': ['CI540241 (2).PDF']}),
             M.Viec(dia_ban_id=db0, loai='doi_ten_doi', trang_thai='xong', ket_qua={'ke_hoach': KE_HOACH[:4]}),
             M.Viec(dia_ban_id=db0, loai='doi_ten_doc', trang_thai='dang_lam', ket_qua={'ke_hoach': KE_HOACH}),
             M.Viec(dia_ban_id=db0, loai='ocr', trang_thai='xong', ket_qua={'ke_hoach': KE_HOACH}),
             M.Viec(dia_ban_id=db0, loai='doi_ten_doc', trang_thai='xong', ket_qua=None),
             M.Viec(dia_ban_id=db0, loai='doi_ten_doc', trang_thai='xong', ket_qua={'ke_hoach': [{'ten': 'a.pdf', 'khoa': 'a.pdf'}]}),
             M.Viec(dia_ban_id=db0, loai='doi_ten_doc', trang_thai='xong', ket_qua={'ke_hoach': [_n('x.pdf', 'CI 540241', trang=(3.0,), tach=True)]}),
             M.Viec(dia_ban_id=db1, loai='doi_ten_doc', trang_thai='xong', ket_qua={'ke_hoach': KE_HOACH})]
        p.add_all(v)
        dt = _phien(p, p.get(M.NguoiDung, c['id_nv']), 'android', chi_dien_thoai=True)
        c['h']['dt'] = {'Authorization': f'Bearer {dt["chuoi"]}'}
        p.commit()
        c.update({f'v{i}': x.id for i, x in enumerate(v)})
    return c


def _goi(m, kh, ai, duong, than):
    c = _gieo(m)
    r = kh.post(duong.format(**c), headers=c['h'][ai], json=than)
    return r, _anh(m)


K = '/api/v1/viec/{v0}/doi-ten/ke-hoach'
SUA = {'b.pdf': {'doi': True}, 'c.pdf': {'ma': ' ef 123456 '}, 'f.pdf': {'ma': 'x1'}, 'g.pdf': {'doi': None, 'ma': None},
       'j.pdf': {'doi': False}, 'khong_co': {'ma': 'ZZ 999999'}}
CA = [
    ('mac_dinh', 'nv', K, {}, 200, 'rust'),
    ('sua_o', 'nv', K, {'sua': SUA}, 200, 'rust'),
    ('noi_gcn', 'xem', K, {'gcn': True, 'sua': {'g.pdf': {'doi': True}, 'h.pdf': {'ma': 'GH333333'}}}, 200, 'rust'),
    ('bo_tick_file_giu', 'nv', K, {'sua': {'CI540241.pdf': {'doi': False}, 'a.pdf': {'doi': False}}}, 200, 'rust'),
    ('viec_doi', 'nv', '/api/v1/viec/{v1}/doi-ten/ke-hoach', {'sua': {'a.pdf': {'ma': 'CI 540241'}}}, 200, 'rust'),
    ('chua_xong', 'nv', '/api/v1/viec/{v2}/doi-ten/ke-hoach', {}, 409, 'rust'),
    ('khong_phai_doi_ten', 'nv', '/api/v1/viec/{v3}/doi-ten/ke-hoach', {}, 409, 'rust'),
    ('chua_co_ket_qua', 'nv', '/api/v1/viec/{v4}/doi-ten/ke-hoach', {}, 409, 'rust'),
    ('may_tho_cu', 'nv', '/api/v1/viec/{v5}/doi-ten/ke-hoach', {}, 409, 'rust'),
    ('trang_so_thuc', 'nv', '/api/v1/viec/{v6}/doi-ten/ke-hoach', {}, 200, 'python'),
    ('khong_quyen', 'nv2', K, {}, 403, 'rust'),
    ('dia_ban_khac_chi_xem', 'xem', '/api/v1/viec/{v7}/doi-ten/ke-hoach', {}, 403, 'rust'),
    ('dien_thoai', 'dt', K, {}, 403, 'rust'),
    ('khoa_tho', 'tho', K, {}, 403, 'rust'),
    ('chua_dang_nhap', None, K, {}, 401, 'rust'),
    ('khong_co_viec', 'nv', '/api/v1/viec/999999/doi-ten/ke-hoach', {}, 404, 'rust'),
    ('sua_khong_phai_dict', 'nv', K, {'sua': []}, 422, 'rust'),
    ('sua_qua_nhieu', 'nv', K, {'sua': {str(i): {} for i in range(20001)}}, 422, 'rust'),
    ('sua_long_sai', 'nv', K, {'sua': {'a.pdf': 1}}, 422, 'python'),
    ('ma_qua_dai', 'nv', K, {'sua': {'a.pdf': {'ma': 'x' * 61}}}, 422, 'python'),
    ('gcn_so', 'nv', K, {'gcn': 1}, 200, 'python'),
]


@pytest.mark.parametrize('ten, ai, duong, than, ma, ben', CA, ids=[x[0] for x in CA])
def test_nhu_python(may_nhap, ten, ai, duong, than, ma, ben):  # noqa: F811
    (a, anh_a), (b, anh_b) = (_goi(may_nhap, kh, ai, duong, than) for kh in (may_nhap.py, may_nhap.rs))
    assert (b.status_code, b.headers.get('x-banin-cua', 'python')) == (ma, ben), (a.status_code, b.status_code, b.text[:300])
    assert not (kq := _so_tra_loi(a, b, ())), (kq, a.text[:400], b.text[:400])
    assert GIO.sub('GIỜ', a.text) == GIO.sub('GIỜ', b.text), (a.text[:400], b.text[:400])
    assert not (kq := _so_anh(anh_a, anh_b)), kq[:20]


def test_tuyen_co_trong_bang():
    bang = set(re.findall(r'tuyen_ghi!\(\s*(\w+),\s*"([^"]+)"', (GOC / 'rust/crates/may_chu/src/tuyen_ghi/mod.rs').read_text('utf-8')))
    assert TUYEN <= bang
