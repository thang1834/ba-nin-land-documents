"""Tuyến ghi của trang Nhập đơn / Sổ theo dõi / quy chủ qua cửa Rust (rust/crates/may_chu/src/tuyen_ghi: don.rs, chu_don.rs, quy_chu.rs,
so_theo_doi.rs) ghi CSDL đúng như máy chủ Python — cùng cách so với test_cua_rust_ghi.py (chạy lần lượt Python rồi cửa trên cùng CSDL
thử, so trả lời và ảnh chụp mọi bảng), thêm kho tệp giả (tệp trên đĩa, tệp đã tải lên nhưng mất khỏi kho) và dữ liệu Bước 1 / bản đồ của
test_cua_rust._ban_do. Ca bản Rust phải nhường (đơn đã chuyển vào OCR, số pydantic tự đổi kiểu…) nằm trong chuỗi với mong = 'python'."""

import hashlib
import json
import re
from datetime import date, datetime, timezone
from pathlib import Path

import httpx
import pytest
from sqlalchemy import select

from trung_tam import mo_hinh as M
from trung_tam.cau_hinh import Config

from . import http_that, so_cua
from .test_cua_rust import Cua, _ban_do, _nhi_phan, _phien
from .test_cua_rust_ghi import GIO, GIO_PHUT, B, _anh, _bo_dem, _dien, _gieo, _so_anh, _so_tra_loi, _tra_bo_dem, sessionmaker_


class May:
    pass


@pytest.fixture(scope='module')
def may_nd(engine_thu, url_thu, tmp_path_factory):
    """Máy chủ Python + cửa Rust bật mọi tuyến ghi (cả tuyến nạp ảnh + ba tuyến Chỉ in CCCD — chỉ bật bằng dòng đích danh),
    cùng CSDL thử và kho tệp."""
    if not _nhi_phan():
        pytest.skip('chưa dựng nhị phân banin-may-chu (cargo build trong rust/)')
    if http_that.bat():
        pytest.skip('chế độ HTTP thật dùng máy chủ khác')
    tm = tmp_path_factory.mktemp('cua_rust_ghi_nd')
    dist = tm / 'dist'
    dist.mkdir()
    (dist / 'index.html').write_text('<html></html>', encoding='utf-8')
    m = May()
    m.tm, m.engine, m.ten, m.kho = tm, engine_thu, http_that.kiem_csdl_thu(url_thu), tm / 'kho'
    m.cau_hinh = Config(db_url=url_thu, web_dist=str(dist), old_web_dist=str(dist), file_store=str(m.kho))
    m.bien = http_that.bien_may_chu(m.cau_hinh, tm)
    cum = http_that.CumMayChu(tm)
    bo_dem_dau = _bo_dem(engine_thu)
    m.ds_cua = []
    try:
        m.cong_py = cum.cong(m.cau_hinh)
        m.py = httpx.Client(base_url=f'http://127.0.0.1:{m.cong_py}', headers=so_cua.CUNG_HOST, timeout=60,
                            limits=httpx.Limits(max_keepalive_connections=20, keepalive_expiry=1.0))  # keep-alive hạn 1s: WinError 10053 (Kiểm #714/#716/#723)
        m.cua = Cua(m.cong_py, {**m.bien, 'BANIN_CUA_TAT': ('rust ghi *\nrust POST /api/v1/dia-ban/{id}/nhap-don/anh'
                                  '\nrust GET /api/v1/dia-ban/{id}/nhap-don/anh-the/{ten}'
                                  '\nrust POST /api/v1/dia-ban/{id}/nhap-don/chi-in-cccd/pdf'
                                  '\nrust POST /api/v1/dia-ban/{id}/nhap-don/chi-in-cccd/gan')}, tm / 'cua.log')
        m.ds_cua.append(m.cua)
        m.rs = httpx.Client(base_url=m.cua.goc, headers=so_cua.CUNG_HOST, timeout=60,
                            limits=httpx.Limits(max_keepalive_connections=20, keepalive_expiry=1.0))
        yield m
        m.py.close()
        m.rs.close()
    finally:
        for c in m.ds_cua:
            c.dong()
        cum.dong()
        http_that.don_bang(engine_thu, m.ten)
        _tra_bo_dem(engine_thu, bo_dem_dau)


def _sha(b):
    return hashlib.sha256(b).hexdigest()


TEP = {k: f'tep {k}'.encode() for k in ('s1', 's2', 's3', 's4', 's5', 's6', 'mat', 'khac')}
S = {k: _sha(v) for k, v in TEP.items()}
S['s9'] = _sha(b'chua tai len')
NGAY = date(2026, 11, 20)
TAO_LUC = datetime(2026, 11, 20, 1, 2, 3, tzinfo=timezone.utc)     # đơn gieo sẵn: cột Giờ (HH:MM) như nhau ở hai lần gieo


def _gieo_nd(m):
    """_gieo của test_cua_rust_ghi + bản đồ / Bước 1 / quy chủ (test_cua_rust._ban_do), sổ theo dõi, kho tệp, đơn có sẵn, phiên OCR."""
    c = _gieo(m)
    for f in m.kho.rglob('*'):
        if f.is_file():
            f.unlink()
    with sessionmaker_(m) as p:
        nd = {k: p.get(M.User, c[f'id_{k}']) for k in ('admin', 'nv')}
        db = [p.get(M.Locality, c[f'db{i}']) for i in range(5)]
        _ban_do(p, db, nd['admin'], nd['nv'])
        nv3 = M.User(email='nv3@gmail.com', ho_ten='Ba')
        p.add(nv3)
        p.flush()
        p.add(M.LocalityPermission(nguoi_dung_id=nv3.id, dia_ban_id=db[0].id, vai='sua'))
        c['h']['nv3'] = {'Authorization': f'Bearer {_phien(p, nv3)["chuoi"]}'}
        # kho tệp: s1..s6 trên đĩa và đã tải lên ở db0; 'mat' đã tải lên nhưng không còn trong kho; 'khac' tải lên ở địa bàn khác
        for k, noi_dung in TEP.items():
            t = M.FileRecord(sha256=S[k], co=len(noi_dung))
            p.add(t)
            p.flush()
            p.add(M.UploadedFile(dia_ban_id=db[1 if k == 'khac' else 0].id, tep_id=t.id, nguoi_dung_id=nd['nv'].id))
            if k != 'mat':
                f = m.kho / S[k][:2] / S[k][2:4] / S[k]
                f.parent.mkdir(parents=True, exist_ok=True)
                f.write_bytes(noi_dung)
        td = [M.ParcelTracking(dia_ban_id=db[0].id, tab='THEO DÕI', ma_to_thua=ma, thu_tu=i, gia_tri=gt, khoa_tim='', da_nop_gcn=False,
                            da_nop_don=False) for i, (ma, gt) in enumerate((
                                ('1_1', {'Mã tờ-thửa': '1_1', 'Thông tin chủ': 'Nguyễn Văn Một', 'Ghi chú': 'cũ', 'Cột lạ': 'x'}),
                                ('1_2', {'Mã tờ-thửa': '1_2', 'Tình trạng cấp GCN': 'Chưa cấp', 'Hồ sơ GCN/GT': 'AA 1'})))]
        p.add_all(td)
        po = M.OcrSession(dia_ban_id=db[0].id, ma='ocr_cu')
        p.add(po)
        p.flush()
        p.add(M.Dossier(phien_ocr_id=po.id, ma='BB 009'))
        don = {k: M.RegistrationForm(**{'dia_ban_id': db[0].id, 'ngay_luu': NGAY, 'nguoi_dung_id': nd['nv'].id, 'thon': 'Alpha', 'tao_luc': TAO_LUC, **kw}) for k, kw in (
            ('dt', dict(ma_khach='dt-1', ma='DT 001', khoa_ma='dt 001', nguon='dien_thoai', ho_ten='Điện Thoại',
                        form={'o_nhap': {}, 'dien_thoai': {'x': 1, 'y': [1, 2]}})),
            ('ch', dict(ma_khach='ch-1', ma='CH 001', khoa_ma='ch 001', nguon='may_tinh', trang_thai='da_chuyen', ho_ten='Đã Chuyển')),
            ('may', dict(ma_khach='may_quan_tri:7', ma='MQ 001', khoa_ma='mq 001', nguon='may_tinh', nguoi_dung_id=None,
                         form={'may_quan_tri': {'gio_ro': False}})))}
        p.add_all(don.values())
        mo = M.OpenForm(dia_ban_id=db[0].id, nguoi_dung_id=nd['nv'].id,
                     ket_qua={'cccd': {'so': '001090000001', 'ngay_sinh': '01/02/1990', 'ho_ten': 'Thẻ Đọc', 'gioi_tinh': None}})
        p.add(mo)
        p.flush()
        c.update({f'td{i}': t.id for i, t in enumerate(td)})
        c.update({f'don_{k}': d.id for k, d in don.items()})
        c['don_mo'] = mo.id
        p.commit()
    return c


DB = '/api/v1/dia-ban/{db0}'
QC = DB + '/ban-do/quy-chu'
DCC = DB + '/nhap-don/doi-chieu-chu'


def _don(ma_khach, ma, to, thua, ho_ten, **kw):
    return {'ma_khach': ma_khach, 'ma': ma, 'thon': ' Alpha ', 'ho_ten': ho_ten, 'mau': 'dat_o',
            'form': {'than': {'mau': 'dat_o', 'du_lieu': {'to': to, 'thua': thua, 'so': 1.50}}, 'z': [1, None, True]}, **kw}


BUOC = [
    # --- sổ theo dõi
    B('td_sua', 'nv', 'PATCH', '/api/v1/so-theo-doi/{td0}', khoa='k-td',
      json={'phien_ban': 1, 'thay_doi': {'Xác minh chủ': 'Đã xác minh', 'Ghi chú': '  ghí  mới ', 'Tên file GCN': 'x'}}),
    B('td_sua_lai', 'nv', 'PATCH', '/api/v1/so-theo-doi/{td0}', khoa='k-td',
      json={'phien_ban': 1, 'thay_doi': {'Xác minh chủ': 'Đã xác minh', 'Ghi chú': '  ghí  mới ', 'Tên file GCN': 'x'}}),
    B('td_ban_cu', 'nv', 'PATCH', '/api/v1/so-theo-doi/{td0}', json={'phien_ban': 1, 'thay_doi': {'Ghi chú': 'a'}}),
    B('td_khong_doi', 'nv', 'PATCH', '/api/v1/so-theo-doi/{td0}', json={'phien_ban': 2, 'thay_doi': {'Ghi chú': 'ghí  mới'}}),
    B('td_xoa_o', 'nv', 'PATCH', '/api/v1/so-theo-doi/{td1}', json={'phien_ban': 1, 'thay_doi': {'Hồ sơ GCN/GT': ' ', 'Đã thu GCN': 'Không áp dụng'}}),
    B('td_cot_sai', 'nv', 'PATCH', '/api/v1/so-theo-doi/{td0}', json={'phien_ban': 2, 'thay_doi': {'STT': '1', 'Xác minh chủ': 'Không'}}),
    B('td_rong', 'nv', 'PATCH', '/api/v1/so-theo-doi/{td0}', json={'phien_ban': 2, 'thay_doi': {}}),
    B('td_thieu', 'nv', 'PATCH', '/api/v1/so-theo-doi/{td0}', json={'thay_doi': 'x'}),
    B('td_so', 'nv', 'PATCH', '/api/v1/so-theo-doi/{td0}', 'python', json={'phien_ban': 2, 'thay_doi': {'Ghi chú': 5}}),
    B('td_khong_co', 'nv', 'PATCH', '/api/v1/so-theo-doi/999999', json={'phien_ban': 1, 'thay_doi': {'Ghi chú': 'a'}}),
    B('td_chi_xem', 'xem', 'PATCH', '/api/v1/so-theo-doi/{td0}', json={'phien_ban': 2, 'thay_doi': {'Ghi chú': 'a'}}),
    B('td_khong_quyen', 'nv2', 'PATCH', '/api/v1/so-theo-doi/{td0}', json={'phien_ban': 2, 'thay_doi': {'Ghi chú': 'a'}}),
    # --- quy chủ trên thẻ thửa
    B('qc_luu', 'nv', 'PUT', QC, khoa='k-qc', json={'so_to': '1', 'ma': ' 1_1 ', 'gia_tri': {'chu': ' Tên  Mới '},
                                                    'goc': {'chu': 'Nguyễn Văn Một', 'ghi_chu': ''}}),
    B('qc_luu_lai', 'nv', 'PUT', QC, khoa='k-qc', json={'so_to': '1', 'ma': ' 1_1 ', 'gia_tri': {'chu': ' Tên  Mới '},
                                                        'goc': {'chu': 'Nguyễn Văn Một', 'ghi_chu': ''}}),
    B('qc_khong_doi', 'nv', 'PUT', QC, json={'so_to': '1', 'ma': '1_1', 'gia_tri': {'chu': 'x'}, 'goc': {'chu': 'x'}}),
    B('qc_xung_dot', 'nv', 'PUT', QC, json={'so_to': '1', 'ma': '1_1', 'gia_tri': {'chu': 'Khác', 'ghi_chu': 'g'}, 'goc': {}}),
    B('qc_ghi_chu', 'admin', 'PUT', QC, json={'so_to': '1', 'ma': '1_2', 'gia_tri': {'ghi_chu': 'ghi mới'},
                                               'goc': {'chu': 'Quy Chủ Hai', 'ghi_chu': 'sửa web'}}),
    B('qc_ngoai_ds', 'nv', 'PUT', QC, json={'so_to': '1', 'ma': '1_3', 'gia_tri': {'chu': 'Ngoài Ba'}, 'goc': {'chu': ''}}),
    B('qc_ngoai_ds_khong_toa_do', 'nv', 'PUT', QC, json={'so_to': '1', 'ma': '1_8', 'gia_tri': {'chu': 'Tám Mới'}, 'goc': {'chu': 'Ngoài Tám'}}),
    B('qc_tdp_khac', 'nv', 'PUT', QC, json={'so_to': '1', 'ma': '1_1', 'gia_tri': {'chu': 'a'}, 'goc': {}, 'tdp': 'tdp hai'}),
    B('qc_tdp_khong_co', 'nv', 'PUT', QC, json={'so_to': '1', 'ma': '1_1', 'gia_tri': {'chu': 'a'}, 'goc': {}, 'tdp': 'TDP Ba'}),
    B('qc_o_la', 'nv', 'PUT', QC, json={'so_to': '1', 'ma': '1_1', 'gia_tri': {'chu': 'a'}, 'goc': {'x' * 40: ''}}),
    B('qc_dai', 'nv', 'PUT', QC, json={'so_to': '1', 'ma': '1_1', 'gia_tri': {'chu': 'a' * 2001}, 'goc': {}}),
    B('qc_to_sai', 'nv', 'PUT', QC, json={'so_to': '99', 'ma': '1_1', 'gia_tri': {}, 'goc': {}}),
    B('qc_ma_sai', 'nv', 'PUT', QC, json={'so_to': '1', 'ma': '1_99', 'gia_tri': {}, 'goc': {}}),
    B('qc_thieu', 'nv', 'PUT', QC, json={'so_to': '1', 'gia_tri': {}, 'goc': None, 'cach': 'x' * 21}),
    B('qc_chi_xem', 'xem', 'PUT', QC, json={'so_to': '1', 'ma': '1_1', 'gia_tri': {}, 'goc': {}}),
    B('qc_khong_db', 'nv', 'PUT', '/api/v1/dia-ban/999999/ban-do/quy-chu', json={'so_to': '1', 'ma': '1_1', 'gia_tri': {}, 'goc': {}}),
    # --- tệp, đơn
    B('tep_thieu', 'nv', 'POST', DB + '/tep/thieu', json={'sha256': [S['s9'], S['s1'], S['mat'], S['khac'], S['s9']]}),
    B('tep_thieu_sai', 'nv', 'POST', DB + '/tep/thieu', json={'sha256': [S['s1'], 'ABC']}),
    B('tep_thieu_chi_xem', 'xem', 'POST', DB + '/tep/thieu', json={'sha256': []}),
    B('don_luu', 'nv', 'POST', DB + '/don', khoa='k-don', luu='don1',
      json=_don('web-1', ' AA  001 ', '1', '7', ' Đồng  Bảy ', tep={'don': S['s1'], 'chu_ky': S['s2']})),
    B('don_luu_lai', 'nv', 'POST', DB + '/don', khoa='k-don',
      json=_don('web-1', ' AA  001 ', '1', '7', ' Đồng  Bảy ', tep={'don': S['s1'], 'chu_ky': S['s2']})),
    B('don_luu2', 'nv', 'POST', DB + '/don', luu='don2', json=_don('web-2', 'AA 002', '1', '2', 'Trần Thị Hai', don_id='0{don_mo}')),
    B('don_sua2', 'nv', 'POST', DB + '/don', json=_don('web-2', 'AA 002', '1', '2', 'Trần Thị Mới', phien_ban=1, tep={'don': S['s3']})),
    B('don_sua2_ban_cu', 'nv', 'POST', DB + '/don', json=_don('web-2', 'AA 002', '1', '2', 'X', phien_ban=1)),
    B('don_sua2_doi_mau', 'nv', 'POST', DB + '/don', json={**_don('web-2', 'AA 002', '1', '2', 'X'), 'mau': 'nn1'}),
    B('don_trung_ma', 'nv', 'POST', DB + '/don', json=_don('web-x', 'aa 001', '1', '1', 'X')),
    B('don_trung_ma_nguoi_khac', 'nv3', 'POST', DB + '/don', json=_don('web-y', 'AA 001', '1', '1', 'X')),
    B('don_da_ocr', 'nv', 'POST', DB + '/don', json=_don('web-z', 'bb 009', '1', '1', 'X')),
    B('don_thieu_tep', 'nv', 'POST', DB + '/don', json=_don('web-z', 'AA 010', '1', '1', 'X', tep={'don': S['s9'], 'cccd': S['mat'], 'sau': S['khac']})),
    B('don_ma_sai', 'nv', 'POST', DB + '/don', json=_don('web-z', 'A/B', '1', '1', 'X')),
    B('don_thon_sai', 'nv', 'POST', DB + '/don', json={**_don('web-z', 'AA 011', '1', '1', 'X'), 'thon': 'Không Có'}),
    B('don_kieu_sai', 'nv', 'POST', DB + '/don', json={'ma_khach': 'ab', 'ma': '', 'thon': 5, 'form': [], 'tep': None, 'nguon': 'fax'}),
    B('don_tep_sai', 'nv', 'POST', DB + '/don', 'python', json={**_don('web-z', 'AA 012', '1', '1', 'X'), 'tep': {'don': 'ABC'}}),
    B('don_so_chu', 'nv', 'POST', DB + '/don', 'python', json={**_don('web-z', 'AA 012', '1', '1', 'X'), 'so_thua': '3'}),
    B('don_chi_xem', 'xem', 'POST', DB + '/don', json=_don('web-z', 'AA 012', '1', '1', 'X')),
    B('don_dt_gui_lai', 'nv', 'POST', DB + '/don', json={**_don('dt-1', 'DT 001', '1', '1', 'X', nguon='dien_thoai'), 'form': {'y': [1, 2.0], 'x': 1}}),
    B('don_dt_da_sua', 'nv', 'POST', DB + '/don', json={**_don('dt-1', 'DT 001', '1', '1', 'X', nguon='dien_thoai'), 'form': {'x': 2}}),
    B('don_dt_sua_may_tinh', 'nv', 'POST', DB + '/don', json={**_don('dt-1', 'DT 001', '1', '9', 'Điện Thoại Sửa', phien_ban=1),
                                                             'form': {'o_nhap': {'a': 1}, 'than': {'du_lieu': {'to': '1', 'thua': '9'}}}}),
    B('don_may_quan_tri', 'admin', 'POST', DB + '/don', json=_don('may_quan_tri:7', 'MQ 001', '2', '1', 'Máy Sửa', phien_ban=1)),
    B('huy_da_chuyen', 'nv', 'DELETE', '/api/v1/don/{don_ch}?phien_ban=9', 'python'),
    B('ky_bu_da_chuyen', 'nv', 'POST', '/api/v1/don/{don_ch}/ky-bu', 'python', json={'phien_ban': 9, 'chu_ky': S['s4'], 'don': S['s5']}),
    # đơn đã chuyển của nv: nv3 cùng địa bàn đổi mã (phải gỡ kết quả OCR) → Python 403 khong_du_quyen (kiểm chéo #714), bản Rust nhường
    B('don_da_chuyen_nguoi_khac', 'nv3', 'POST', DB + '/don', 'python', json=_don('ch-1', 'CH 002', '1', '1', 'X')),
    B('don_da_chuyen', 'nv', 'POST', DB + '/don', 'python', json=_don('ch-1', 'CH 002', '1', '1', 'X')),
    B('don_da_chuyen_khong_doi', 'nv', 'POST', DB + '/don', json=_don('ch-1', 'CH 001', '1', '1', 'Đã Chuyển Sửa')),
    B('huy_don2', 'nv', 'DELETE', '/api/v1/don/{don2}?phien_ban=2', khoa='k-huy'),
    B('huy_don2_lai', 'nv', 'DELETE', '/api/v1/don/{don2}?phien_ban=2', khoa='k-huy'),
    B('huy_ban_cu', 'nv', 'DELETE', '/api/v1/don/{don1}?phien_ban=9'),
    B('huy_thieu', 'nv', 'DELETE', '/api/v1/don/{don1}'),
    B('huy_chu', 'nv', 'DELETE', '/api/v1/don/{don1}?phien_ban=x', 'python'),
    B('huy_nguoi_khac', 'nv3', 'DELETE', '/api/v1/don/{don1}?phien_ban=1'),
    B('huy_khong_co', 'nv', 'DELETE', '/api/v1/don/999999?phien_ban=1'),
    B('huy_may_nv', 'nv', 'DELETE', '/api/v1/don/{don_may}?phien_ban=2'),
    B('ky_bu', 'nv', 'POST', '/api/v1/don/{don1}/ky-bu', khoa='k-ky', json={'phien_ban': 1, 'chu_ky': S['s4'], 'don': S['s5']}),
    B('ky_bu_ban_cu', 'nv', 'POST', '/api/v1/don/{don1}/ky-bu', json={'phien_ban': 1, 'chu_ky': S['s4'], 'don': S['s5']}),
    B('ky_bu_thieu_tep', 'nv', 'POST', '/api/v1/don/{don1}/ky-bu', json={'phien_ban': 2, 'chu_ky': S['mat'], 'don': S['s5']}),
    B('ky_bu_da_huy', 'nv', 'POST', '/api/v1/don/{don2}/ky-bu', json={'phien_ban': 3, 'chu_ky': S['s4'], 'don': S['s5']}),
    B('ky_bu_sai', 'nv', 'POST', '/api/v1/don/{don1}/ky-bu', json={'phien_ban': 2, 'chu_ky': 'x'}),
    B('bo_sung', 'nv', 'POST', '/api/v1/don/{don1}/bo-sung-cccd', json={'phien_ban': 2, 'cccd': S['s6'], 'truoc': S['s1'], 'sau': None}),
    B('bo_sung_da_co', 'nv', 'POST', '/api/v1/don/{don1}/bo-sung-cccd', json={'phien_ban': 3, 'cccd': S['s6']}),
    B('bo_sung_khong_quyen', 'nv2', 'POST', '/api/v1/don/{don1}/bo-sung-cccd', json={'phien_ban': 3, 'cccd': S['s6']}),
    # --- đối chiếu chủ: 1_2 về trống sau khi hủy đơn 2, đơn 4 điền, đơn 5 / 6 lệch (nhiều đơn), đơn 1 (1_7) lệch "chứa nhau"
    B('don_luu4', 'nv', 'POST', DB + '/don', luu='don4', json=_don('web-4', 'AA 004', '1', '2', 'Lê Văn Khác')),
    B('don_luu5', 'nv', 'POST', DB + '/don', luu='don5', json=_don('web-5', 'AA 005', '1', '2', 'Phạm Năm')),
    B('don_luu6', 'nv', 'POST', DB + '/don', luu='don6', json=_don('web-6', 'AA 006', '1', '2', 'Hoàng Sáu')),
    B('dcc_bang', 'nv', 'GET', DCC),
    B('dcc_bang_xem', 'xem', 'GET', DCC),
    B('dcc_giu', 'nv', 'POST', DCC + '/giu-nguyen', khoa='k-giu', json={'ids': ['1_7|{don1}', '1_7|{don1}', 'khong']}),
    B('dcc_giu_lai', 'nv', 'POST', DCC + '/giu-nguyen', json={'ids': ['1_7|{don1}']}),
    B('dcc_bang_sau_giu', 'admin', 'GET', DCC),
    B('dcc_nhieu_ten', 'nv', 'POST', DCC + '/dung-ten-don', json={'ids': ['1_2|{don5}', '1_2|{don6}']}),
    B('dcc_dung_ten', 'nv', 'POST', DCC + '/dung-ten-don', khoa='k-dung', json={'ids': ['1_2|{don5}', 'x']}),
    B('dcc_dung_ten_lai', 'nv', 'POST', DCC + '/dung-ten-don', khoa='k-dung', json={'ids': ['1_2|{don5}', 'x']}),
    B('dcc_ids_rong', 'nv', 'POST', DCC + '/giu-nguyen', json={'ids': []}),
    B('dcc_id_dai', 'nv', 'POST', DCC + '/giu-nguyen', 'python', json={'ids': ['x' * 201]}),
    B('dcc_chi_xem', 'xem', 'POST', DCC + '/giu-nguyen', json={'ids': ['a']}),
    B('dcc_chua_b1', 'admin', 'POST', '/api/v1/dia-ban/{db1}/nhap-don/doi-chieu-chu/dung-ten-don', json={'ids': ['a']}),
    B('dcc_bang_chua_b1', 'admin', 'GET', '/api/v1/dia-ban/{db1}/nhap-don/doi-chieu-chu'),
    B('huy_don5', 'nv', 'DELETE', '/api/v1/don/{don5}?phien_ban=1'),
    B('dcc_bang_cuoi', 'nv', 'GET', DCC),
]

#: tuyến ghi của cửa mà chuỗi này phủ (test_cua_rust_ghi bỏ qua khi kiểm "mọi tuyến đã được bản Rust làm").
TUYEN = {('PATCH', '/api/v1/so-theo-doi/{id}'), ('PUT', '/api/v1/dia-ban/{id}/ban-do/quy-chu'), ('POST', '/api/v1/dia-ban/{id}/tep/thieu'),
         ('POST', '/api/v1/dia-ban/{id}/don'), ('POST', '/api/v1/don/{id}/ky-bu'), ('POST', '/api/v1/don/{id}/bo-sung-cccd'),
         ('DELETE', '/api/v1/don/{id}'), ('POST', '/api/v1/dia-ban/{id}/nhap-don/doi-chieu-chu/dung-ten-don'),
         ('POST', '/api/v1/dia-ban/{id}/nhap-don/doi-chieu-chu/giu-nguyen')}


def _chay(m, kh):
    c = _gieo_nd(m)
    ra = []
    for b in BUOC:
        dau = {**c['h'][b['ai']], **b['kw'].get('headers', {})}
        if b['khoa'] is not None:
            dau['Idempotency-Key'] = b['khoa']
        kw = {k: _dien(v, c) for k, v in b['kw'].items() if k != 'headers'}
        r = kh.request(b['pt'], _dien(b['duong'], c), headers=dau, **kw)
        if b['luu']:
            assert r.status_code in (200, 201), (b['ten'], r.status_code, r.text[:500])
            c[b['luu']] = r.json()['id']
        ra.append(r)
    return ra, _bo_luc(_anh(m)), sorted(str(f.relative_to(m.kho)) for f in m.kho.rglob('*') if f.is_file())


def _bo_luc(anh):
    """quy_chu_sua.gia_tri.luc ghi giờ tới giây: bản nhanh ghi hai lần trong cùng một giây thì `luc` không đổi nên lich_su không có khóa
    đó — nhịp thời gian, không phải hành vi. Bỏ khóa `luc` ở trước / sau của lich_su trước khi so (giờ đã thay bằng dấu ở _anh)."""
    for d in anh.get('lich_su', ()):
        for k in ('truoc', 'sau'):
            if isinstance(d.get(k), str) and d[k].startswith('{'):
                v = json.loads(d[k])
                v.pop('luc', None) if isinstance(v, dict) else None
                d[k] = json.dumps(v, ensure_ascii=False, sort_keys=True)
    return anh


def test_chuoi_nhap_don_trung_ban_python(may_nd):
    ra_py, anh_py, kho_py = _chay(may_nd, may_nd.py)
    ra_rs, anh_rs, kho_rs = _chay(may_nd, may_nd.rs)
    lech = []
    for b, a, r in zip(BUOC, ra_py, ra_rs):
        if kq := _so_tra_loi(a, r, b['bo']):
            lech.append(f'{b["ten"]}: {", ".join(kq[:6])}')
        # trùng từng byte (giờ thay dấu, gồm `gio` HH:MM của đơn tạo trong chuỗi — hai lượt py/rs qua ranh giới phút
        # thì lệch đúng một phút, như test_cua_rust_ghi_nhap_don_kiem); lần gửi lại trả phản hồi đã lưu dạng chữ của
        # JSONB ở cả hai bản — chỉ so nội dung
        if not kq and 'idempotent-replayed' not in r.headers and GIO_PHUT.sub('GIỜ', GIO.sub('GIỜ', a.text)) != GIO_PHUT.sub('GIỜ', GIO.sub('GIỜ', r.text)):
            lech.append(f'{b["ten"]}: thân khác byte')
        ai = r.headers.get('x-banin-cua', 'python')
        if ai != b['mong']:
            lech.append(f'{b["ten"]}: {ai} trả lời, mong {b["mong"]}')
    assert not lech, '\n'.join(lech)
    assert not (kq := _so_anh(anh_py, anh_rs)), '\n'.join(kq[:30])
    assert kho_py == kho_rs
    ma = {r.status_code for r in ra_rs}
    assert {200, 201, 403, 404, 409, 422} <= ma
    phat_lai = [b['ten'] for b, r in zip(BUOC, ra_rs) if r.headers.get('idempotent-replayed') == 'true']
    assert phat_lai == ['td_sua_lai', 'qc_luu_lai', 'don_luu_lai', 'huy_don2_lai', 'dcc_dung_ten_lai'], phat_lai
    da_lam = {(b['pt'], re.sub(r'\{(db\d|td\d|don\w*)\}|(?<=/)\d+(?=/|$)', '{id}', b['duong'].split('?')[0]))
              for b, r in zip(BUOC, ra_rs) if r.headers.get('x-banin-cua') == 'rust' and r.status_code < 300}
    assert TUYEN <= da_lam, TUYEN - da_lam
    bang = set(re.findall(r'tuyen_ghi!\(\s*(\w+),\s*"([^"]+)"', (Path(__file__).resolve().parents[2] / 'rust/crates/may_chu/src/tuyen_ghi/mod.rs')
                          .read_text('utf-8')))
    assert TUYEN <= bang
    # số liệu chính của chuỗi: tự điền / trả ô Thông tin chủ, bảng đối chiếu
    j = {b['ten']: r.json() for b, r in zip(BUOC, ra_rs) if r.headers.get('content-type', '').startswith('application/json')}
    assert (j['don_luu2']['dien_chu'], j['don_luu']['lech_chu'], j['huy_don2']['tra_chu'], j['dcc_dung_ten']['so_thua']) == (1, 1, 1, 1)
    assert j['dcc_bang_sau_giu']['da_giu'] == 1 and j['dcc_bang']['dem']['nhieu_don'] == 2
    assert j['don_da_chuyen_nguoi_khac']['ma'] == 'khong_du_quyen'
    with sessionmaker_(may_nd) as p:
        assert p.execute(select(M.RegistrationForm.form).where(M.RegistrationForm.ma == 'AA 002')).scalar()['cccd']['ho_ten'] == 'Thẻ Đọc'
