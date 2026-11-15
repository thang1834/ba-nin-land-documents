"""Bản đồ trên máy chủ trung tâm (GĐ4 — trung_tam/ban_do.py, routers/ban_do.py, phần bản đồ của day_len + routers/nhap.py): một lượt
day_len đưa bộ, tờ, Bước 1, nhật ký quy chủ lên; mọi tuyến đọc trả ĐÚNG như /api/ban-do/… của giao diện trên máy đọc từ cùng thư mục
(cả cách xem theo bộ lẫn tờ 2 cấp, so sánh bộ, lớp tất cả tờ, Cần quy chủ, tìm theo tên). Đẩy lại chỉ tải tờ đổi; bộ / tờ bỏ ở máy quản
trị bị xóa trên máy chủ; đọc theo quyền địa bàn, ghi chỉ quản trị viên. Dữ liệu giả, không PII."""

import base64
import gzip
import json

import pytest
from sqlalchemy import func, select

import quy_chu as QC
from core import ban_do as BD
from test_bao_cao_ngay import _phan_loai_gia
from trung_tam import ban_do as BDT
from trung_tam import day_len
from trung_tam import mo_hinh as M

URL = '/api/ban-do'
QUY_DOI_GIA = {'xa_moi': 'Xã Mới', 'xa_cu': [{'ten': 'Xã Mới', 'to_tu': 1, 'to_den': 30, 'cong': 0},
                                             {'ten': 'Bắc Giả', 'to_tu': 1, 'to_den': 9, 'cong': 10, 'to_doi_thua': [11]},
                                             {'ten': 'Nam Giả', 'to_tu': 1, 'to_den': 9, 'cong': 20}]}


def _thua(so, x0, ma='ODT', chu='A'):
    return {'so_thua': so, 'so_khac': [], 'ma_loai_dat': ma, 'dien_tich': 100.0, 'dien_tich_tinh': 100.0, 'chu': chu, 'dia_chi': '',
            'ghi_chu': '', 'canh_bao': '', 'vn2000': [(x0, 0), (x0 + 10, 0), (x0 + 10, 10), (x0, 10)],
            'wgs84': [(106.1 + x0 / 1e4, 21.2), (106.1 + (x0 + 10) / 1e4, 21.2), (106.1 + (x0 + 10) / 1e4, 21.3)],
            'tam': (106.1 + (x0 + 5) / 1e4, 21.23)}


def _ghi_to(cfg, ma_bo, so, thua, loi=''):
    tm = cfg.thu_muc_bo_ban_do(ma_bo)
    tm['JSON'].mkdir(parents=True, exist_ok=True)
    tj = {'to': so, 'nguon': f'DC{so}.dgn', 'xuat_luc': '2026-10-24T08:00:00', 'level_ranh': '10', 'loi': loi, 'to_ung_vien': [so],
          'thong_ke': {'so_da_giac': len(thua)}, 'thua': thua}
    (tm['JSON'] / f'{so}.json').write_text(json.dumps(tj), encoding='utf-8')


@pytest.fixture
def ban_do_gia(dia_ban_tam, monkeypatch):
    """Địa bàn t/p như Cẩm Lý thật: bảng xã cũ (Xã Mới +0, Bắc Giả +10, Nam Giả +20), bộ Nam Giả-Ở / Nam giả-NN (cùng xã cũ, tờ 5 ở cả
    hai), Xã Mới, Bắc Giả, Sau quy hoạch (bộ chính); Bước 1 theo tờ 2 cấp; nhật ký quy chủ sửa tên chủ 25_3 và ghi chú 1_1; hai thôn."""
    cfg = dia_ban_tam
    monkeypatch.setitem(cfg.QUY_DOI_TO, 't/p', QUY_DOI_GIA)
    for ten in ('Nam Giả-Ở', 'Nam giả-NN', 'Xã Mới', 'Bắc Giả', 'Sau quy hoạch'):
        BD.tao_bo(ten)
    BD.dat_bo_chinh('xa_moi')
    _ghi_to(cfg, 'xa_moi', 1, [_thua(1, 0), _thua(2, 20)])
    _ghi_to(cfg, 'xa_moi', 25, [_thua(3, 40, chu='')])
    _ghi_to(cfg, 'bac_gia', 1, [_thua(1, 0, chu=''), _thua(2, 20)])
    _ghi_to(cfg, 'nam_gia_o', 5, [_thua(1, 0), _thua(2, 20, chu=''), _thua(3, 40, chu='')])
    _ghi_to(cfg, 'nam_gia_nn', 5, [_thua(1, 0, 'CLN'), _thua(2, 20, chu='')])
    _ghi_to(cfg, 'nam_gia_nn', 6, [_thua(1, 0)], loi='thiếu ranh tờ')
    _phan_loai_gia(cfg.thu_muc_dot('p1')['PHAN_LOAI'], '', [('1_1', 'Đất ở - Có chủ', 'Chủ Giả Một'), ('11_1', 'NN - Chưa có chủ', ''),
                                                             ('25_2', 'NN - Chưa có chủ', ''), ('25_3', 'Đất khác', '')])
    QC.ghi_nhat_ky(cfg.BAN_DO_NHAT_KY, [{'TDP': '', 'Phiên': 'p1', 'Sheet': 'Đất khác', 'Mã tờ-thửa': '25_3', 'Cột': 'Tên chủ', 'Cũ': '',
                                         'Mới': 'Đồng Thêm Giả'},
                                        {'TDP': '', 'Phiên': 'p1', 'Sheet': 'Đất ở - Có chủ', 'Mã tờ-thửa': '1_1', 'Cột': 'Ghi chú', 'Cũ': '',
                                         'Mới': 'ghi chú giả'}])
    cfg.luu_thon(['Thôn A', 'Thôn B'], to_ban_do={'Thôn A': '1, 25', 'Thôn B': ['11']})
    return cfg


def _gui(may_khach, h):
    def gui(method, duong, json=None, content=None):
        r = may_khach.request(method, duong, json=json, content=content, headers=h)
        return day_len.tra_loi(r.status_code, r)
    return gui


def _day(may_khach, h, goc, **kw):
    da_in = []
    hong = day_len.day(_gui(may_khach, h), goc, 't/p', in_ra=da_in.append, **kw)
    assert not [m for m, _ in hong if m.startswith('bản đồ') or m == 'địa bàn'], hong
    return da_in


@pytest.fixture
def tren_may_chu(ban_do_gia, tmp_path, phien, may_khach, vao):
    """Đẩy ban_do_gia lên → (header admin, id địa bàn, hàm get(đường, tham) của máy chủ trung tâm)."""
    admin = vao('admin@gmail.com', 'admin')
    _day(may_khach, admin, tmp_path)
    db_id = phien.execute(select(M.DiaBan.id).where(M.DiaBan.ma == 't/p')).scalar_one()

    def get(duong, **tham):
        r = may_khach.get(f'/api/v1/dia-ban/{db_id}/ban-do/{duong}', params=tham, headers=admin)
        assert r.status_code == 200, r.text
        return r.json()
    return admin, db_id, get


def test_moi_tuyen_khop_giao_dien_tren_may(tren_may_chu, may):
    _, _, get = tren_may_chu

    def tren_may(duong, **tham):
        r = may.get(f'{URL}/{duong}', params=tham)
        assert r.status_code == 200, r.text
        return r.json()

    a, b = get('tong-quan'), tren_may('tong-quan')
    assert a['che_do'] == 'trung_tam' and a['dia_ban'] == 't/p'
    for k in ('bo', 'to', 'xa_cu', 'hai_cap', 'tdp', 'co_buoc_1', 'to_thon'):
        assert a[k] == b[k], k
    assert a['bo']['chinh'] == 'xa_moi' and a['to_thon'] == [{'ten': 'Thôn A', 'to': ['1', '25']}, {'ten': 'Thôn B', 'to': ['11']}]
    # một tờ: theo bộ (có / không so sánh, tờ chỉ ở bộ phụ) và tờ 2 cấp (kèm bộ so sánh cùng xã cũ, tờ đánh lại số thửa)
    for tham in ({'so_to': '1'}, {'so_to': '1', 'bo_phu': 'bac_gia'}, {'so_to': '5', 'bo_phu': 'nam_gia_o'}, {'so_to': '25'},
                 {'so_to': '6'}, {'so_to': '25', 'cach': 'hai_cap'}, {'so_to': '25', 'cach': 'hai_cap', 'bo_phu': 'nam_gia_nn'},
                 {'so_to': '11', 'cach': 'hai_cap'}, {'so_to': '26', 'cach': 'hai_cap'}):
        assert get('to', **tham) == tren_may('to', **tham), tham
    d = get('to', so_to='25', cach='hai_cap', bo_phu='nam_gia_nn')
    p = {f['properties']['ma_to_thua']: f['properties'] for f in d['chinh']['features']}
    assert p['25_3']['chu'] == 'Đồng Thêm Giả' and p['25_3']['da_cap_nhat'] and p['25_2']['trang_thai'] == 'Chưa có chủ' and d['bo']['phu']
    assert get('to', so_to='26', cach='hai_cap')['loi'] == ['Tờ 6 (Nam giả-NN): thiếu ranh tờ']
    # lớp tất cả tờ (nhớ đệm: lần hai giống lần một), Cần quy chủ, tìm theo tên
    for tham in ({'so_to': '1,25'}, {'so_to': '1,11,25,26', 'cach': 'hai_cap'}):
        assert get('nhieu-to', **tham) == tren_may('nhieu-to', **tham) == get('nhieu-to', **tham), tham
    for tham in ({}, {'cach': 'hai_cap'}):
        assert get('can-quy-chu', **tham) == tren_may('can-quy-chu', **tham), tham
    for q in ('gia mot', 'đồng thêm', 'GIẢ', 'không ai'):
        assert get('tim-chu', q=q) == tren_may('tim-chu', q=q), q
    assert [r['ma'] for r in get('tim-chu', q='dong them')['ds']] == ['25_3']


@pytest.mark.parametrize('duong, tham', [('to', {'so_to': '99'}), ('to', {'so_to': '1', 'bo_phu': 'xa_moi'}), ('to', {'so_to': '1', 'bo_phu': '..'}),
                                         ('to', {'so_to': '1', 'cach': 'la'}), ('nhieu-to', {'so_to': '5'}), ('nhieu-to', {'so_to': ','.join(['1'] * 41)}),
                                         ('can-quy-chu', {'cach': 'la'})])
def test_dinh_danh_sai_422(tren_may_chu, may_khach, duong, tham):
    admin, db_id, _ = tren_may_chu
    r = may_khach.get(f'/api/v1/dia-ban/{db_id}/ban-do/{duong}', params=tham, headers=admin)
    assert r.status_code == 422 and r.json()['ma'] == 'du_lieu_sai'


def test_quyen_doc_va_ghi(tren_may_chu, may_khach, vao, phien):
    admin, db_id, _ = tren_may_chu
    xem = vao('xem@gmail.com', quyen={db_id: 'xem'})
    la = vao('la@gmail.com')
    for duong in ('tong-quan', 'to?so_to=1', 'nhieu-to?so_to=1', 'can-quy-chu', 'tim-chu?q=a'):
        assert may_khach.get(f'/api/v1/dia-ban/{db_id}/ban-do/{duong}', headers=xem).status_code == 200, duong
        assert may_khach.get(f'/api/v1/dia-ban/{db_id}/ban-do/{duong}', headers=la).status_code == 403, duong
        assert may_khach.get(f'/api/v1/dia-ban/{db_id}/ban-do/{duong}').status_code == 401, duong
    assert may_khach.get('/api/v1/dia-ban/999999/ban-do/tong-quan', headers=admin).status_code == 404
    for method, duong, than in (('PUT', 'bo', {'chinh': None, 'bo': []}), ('POST', 'to-khac', {'theo_bo': {}}),
                                ('PUT', 'phan-loai', {'tdp': [], 'quy_chu': {}})):
        assert may_khach.request(method, f'/api/v1/nhap/dia-ban/{db_id}/ban-do/{duong}', json=than, headers=xem).status_code == 403, duong
    assert phien.execute(select(func.count()).select_from(M.BoBanDo)).scalar() == 5


def test_day_lai_chi_tai_to_doi_bo_va_to_bo_di_bi_xoa(tren_may_chu, ban_do_gia, tmp_path, may_khach, phien):
    admin, db_id, get = tren_may_chu
    da_in = _day(may_khach, admin, tmp_path)
    assert any('tải 0 tờ' in s and '6 tờ không đổi' in s for s in da_in), da_in
    _ghi_to(ban_do_gia, 'xa_moi', 1, [_thua(1, 0, chu='Chủ Bản Vẽ Mới')])
    (ban_do_gia.thu_muc_bo_ban_do('bac_gia')['JSON'] / '1.json').unlink()
    BD.xoa_bo('nam_gia_nn')
    da_in = _day(may_khach, admin, tmp_path)
    assert any('tải 1 tờ' in s for s in da_in), da_in
    tq = get('tong-quan')
    assert [(b['ma'], b['so_to']) for b in tq['bo']['ds']] == [('nam_gia_o', 1), ('xa_moi', 2), ('bac_gia', 0), ('sau_quy_hoach', 0)]
    assert [f['properties']['chu'] for f in get('to', so_to='1')['chinh']['features']] == ['Chủ Giả Một']        # Bước 1 trước bản vẽ
    assert phien.execute(select(func.count()).select_from(M.ToBanDo)).scalar() == 3
    nk = phien.execute(select(M.NhatKy).where(M.NhatKy.doi_tuong == 'ban_do')).scalars().all()
    assert nk and all(n.nguoi_dung_id for n in nk)


def test_to_sai_bi_tu_choi(tren_may_chu, may_khach):
    admin, db_id, _ = tren_may_chu
    sha, nen = BDT.dong_goi_to({'to': 1, 'thua': []})
    duong = f'/api/v1/nhap/dia-ban/{db_id}/ban-do/to'

    def gui(**kw):
        return may_khach.put(duong, json={'to': [{'bo': 'xa_moi', 'so_to': '1', 'sha256': sha, 'noi_dung': base64.b64encode(nen).decode(), **kw}]},
                             headers=admin)
    assert gui(sha256='0' * 64).json()['ma'] == 'sai_sha256'
    assert gui(noi_dung=base64.b64encode(b'khong phai gzip').decode()).status_code == 422
    assert gui(noi_dung='@@').status_code == 422
    assert gui(noi_dung=base64.b64encode(gzip.compress(b'[1, 2]')).decode()).status_code == 422
    assert gui(bo='bo_khong_co').status_code == 404
    assert gui().json() == {'them': 0, 'sua': 1, 'khong_doi': 0} and gui().json()['khong_doi'] == 1
    assert may_khach.put(f'/api/v1/nhap/dia-ban/{db_id}/ban-do/bo', headers=admin,
                         json={'chinh': 'x', 'bo': [{'ma': 'y', 'ten': 'Y', 'mau': '#000'}]}).status_code == 422


def test_dong_goi_to_gon_va_on_dinh():
    """Không cần CSDL: tờ gọn bỏ khóa trang không dùng, cùng tờ cùng bytes / sha256, mở lại đúng."""
    tj = {'to': 81, 'nguon': 'DC81.dgn', 'xuat_luc': 'x', 'thong_ke': {'a': 1}, 'loi': '', 'thua': [{**_thua(1, 0), 'la': 1}]}
    sha, nen = BDT.dong_goi_to(tj)
    assert (sha, nen) == BDT.dong_goi_to(json.loads(json.dumps(tj)))
    sha2, gon = BDT.mo_goi_to(nen)
    assert sha2 == sha and set(gon) == {'to', 'loi', 'thua'} and 'la' not in gon['thua'][0] and gon['thua'][0]['so_thua'] == 1
    with pytest.raises(ValueError):
        BDT.mo_goi_to(b'abc')
