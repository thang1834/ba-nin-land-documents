"""Tuyến ghi của cửa Rust cho trang Tiếp nhận, đơn đang mở và chế độ tripod (rust/crates/may_chu/src/tuyen_ghi/{tiep_nhan,don_mo,tripod}.rs)
ghi CSDL và kho tệp đúng như máy chủ Python.

Cách so như test_cua_rust_ghi.py: cùng dữ liệu gieo, cùng chuỗi yêu cầu chạy lần lượt — lần một gọi thẳng Python, lần hai qua cửa (`rust ghi
*`) — rồi so từng trả lời, ảnh chụp mọi bảng và các tệp trong kho tệp. Bước bản Rust phải nhường Python (bìa đổi → đọc mã bìa, hồ sơ đã
chuyển → tự thu hồi, dạng thân lạ) nằm trong chuỗi với mong = 'python'. Hai lượt chờ của tripod (điện thoại hỏi lệnh, máy tính chờ ảnh)
so riêng vì phải chạy song song. Chỉnh 4 góc, Thu hồi, Dọn ảnh cũ, xem ảnh trang: test_cua_rust_tiep_nhan_anh.py. Lịch sử / Hoàn tác (CN-11 — tuyen/tiep_nhan_lich_su.rs,
tuyen_ghi/tiep_nhan_hoan_tac.rs): cuối chuỗi, bước GET lich-su lưu `luot` của thao tác sẽ hoàn tác cho bước POST hoan-tac ngay sau (lượt
khác nhau giữa hai lần chạy nên không viết sẵn được). Bỏ qua khi chưa dựng
nhị phân banin-may-chu hay đang chạy ở chế độ HTTP thật."""

import hashlib
import re
import socket
import threading
import time
from datetime import timedelta
from pathlib import Path

import httpx
import pytest
from sqlalchemy import func, text

from trung_tam import mo_hinh as M
from trung_tam import tiep_nhan as TN
from trung_tam.cau_hinh import Config

from . import http_that, so_cua
from .test_cua_rust import Cua, _nhi_phan
from .test_cua_rust_ghi import (B, _anh, _bo_dem, _dien, _gieo, _so_anh, _so_tra_loi, _tra_bo_dem, sessionmaker_)

JPEG = b'\xff\xd8\xff\xe0' + b'anh mat sau' * 50
JPEG2 = b'\xff\xd8\xff\xe1' + b'anh mat truoc moi' * 40
PNG = b'\x89PNG\r\n\x1a\n' + b'chu ky' * 30
SHA = {k: hashlib.sha256(v).hexdigest() for k, v in (('jpeg', JPEG), ('jpeg2', JPEG2), ('png', PNG))}


class May:
    pass


@pytest.fixture(scope='module')
def may(engine_thu, url_thu, tmp_path_factory):
    """Máy chủ Python + cửa Rust bật mọi tuyến ghi, cùng CSDL thử và cùng thư mục kho tệp."""
    if not _nhi_phan():
        pytest.skip('chưa dựng nhị phân banin-may-chu (cargo build trong rust/)')
    if http_that.bat():
        pytest.skip('chế độ HTTP thật dùng máy chủ khác')
    tm = tmp_path_factory.mktemp('cua_rust_tiep_nhan')
    dist = tm / 'dist'
    dist.mkdir()
    (dist / 'index.html').write_text('<html></html>', encoding='utf-8')
    m = May()
    m.tm, m.engine, m.ten, m.kho = tm, engine_thu, http_that.kiem_csdl_thu(url_thu), tm / 'kho'
    m.kho.mkdir()
    m.cau_hinh = Config(db_url=url_thu, web_dist=str(dist), old_web_dist=str(dist), file_store=str(m.kho))
    m.bien = http_that.bien_may_chu(m.cau_hinh, tm)
    cum = http_that.CumMayChu(tm)
    m.ds_cua = []
    bo_dem_dau = _bo_dem(engine_thu)
    try:
        m.cong_py = cum.cong(m.cau_hinh)
        m.py = httpx.Client(base_url=f'http://127.0.0.1:{m.cong_py}', headers=so_cua.CUNG_HOST, timeout=60, limits=httpx.Limits(max_keepalive_connections=20, keepalive_expiry=1.0))
        m.cua = Cua(m.cong_py, {**m.bien, 'BANIN_CUA_TAT': 'rust ghi *'}, tm / 'cua.log')
        m.ds_cua.append(m.cua)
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


# ------------------------------------------------------------------------------------------------------------ dữ liệu gieo
def _gieo_tn(m):
    """_gieo của test_cua_rust_ghi + hồ sơ tiếp nhận, trang, tệp, đơn đang mở; kho tệp rỗng."""
    for p in sorted(m.kho.rglob('*'), reverse=True):
        p.unlink() if p.is_file() else p.rmdir()
    c = _gieo(m)
    hom_nay = TN.today()
    cu = func.now() - timedelta(hours=1)
    with sessionmaker_(m) as p:
        tep = []
        for i in range(8):
            t = M.FileRecord(sha256=hashlib.sha256(f'tep {i}'.encode()).hexdigest(), co=100 + i)
            p.add(t)
            p.flush()
            tep.append(t.id)
        nv, ad = c['id_nv'], c['id_admin']

        def hs(ten, trang_thai='dang_chup', nguoi=nv, ngay=hom_nay, trang=(), **kw):
            h = M.IntakeDossier(dia_ban_id=c['db0'], ngay=ngay, thon='Alpha', trang_thai=trang_thai, nguoi_dung_id=nguoi, ten_thiet_bi='Máy',
                         tao_luc=cu, sua_luc=cu, **kw)
            p.add(h)
            p.flush()
            c[ten] = h.id
            for j, (loai, stt, ti, cb) in enumerate(trang):
                t = M.IntakePage(ho_so_id=h.id, loai=loai, stt=stt, tep_id=tep[ti], rong=100, cao=150, canh_bao=cb, tao_luc=cu,
                              goc=[[0, 0.1], [1, 0], [1, 1], [0.0, 1.0]] if ti == 7 else None)
                p.add(t)
                p.flush()
                c[f'{ten}_t{j}'] = t.id
        hs('h1', trang=(('GCN', 1, 0, []), ('GCN', 2, 1, ['Ảnh mờ']), ('GT', 1, 2, [])))
        hs('h2', 'cho_chuyen', ma='AA 123456', khoa_ma='AA123456', ma_nguon='tay', trang=(('GCN', 1, 3, []), ('GT', 1, 4, []), ('GT', 2, 5, [])))
        hs('h3', 'da_chuyen', ma='AB 654321', khoa_ma='AB654321', chuyen={'luc': '2026-11-20T10:00:00+07:00', 'ly_do': '', 'tep': []},
           trang=(('GCN', 1, 0, []),))
        hs('h4', 'huy', trang=(('GCN', 1, 0, []), ('GT', 1, 2, [])))
        hs('h5', nguoi=ad, trang=(('GCN', 1, 0, []),))
        hs('h6', 'trung', ma='aa 123456', khoa_ma='AA123456', ma_nguon='rapidocr', can_kiem=True, ly_do_kiem='trung_ngay',
           chuyen={'ly_do': 'Trùng mã.', 'luc': 'x'}, trang=(('GCN', 1, 6, []),))
        hs('h7')
        hs('h8', ngay=hom_nay - timedelta(days=1), trang=(('GT', 1, 4, []),))
        hs('h9', ma='AC 100200', khoa_ma='AC100200', ma_nguon='rapidocr', trang=(('GCN', 1, 7, []), ('GCN', 2, 1, [])))
        hs('h10', trang=(('GT', 1, 2, ['Lóa']), ('GT', 2, 5, [])))
        hs('h11')
        hs('h13', ma_nguon='rapidocr', trang=(('GCN', 1, 0, []),))
        hs('h14', 'da_chuyen', ma='AB 777777', khoa_ma='AB777777', chuyen={'luc': '2026-11-20T10:00:00+07:00', 'ly_do': ''},
           trang=(('GCN', 1, 0, []),))
        hs('h12', 'cho_chuyen', ma='AD 1', ma_nguon='dien_thoai', trang=(('GCN', 1, 0, []), ('GCN', 2, 7, []), ('GT', 1, 2, [])))

        def don(ten, nguoi=nv, dong=False, **kw):
            d = M.OpenForm(dia_ban_id=c['db0'], nguoi_dung_id=nguoi, dong_luc=func.now() if dong else None, **kw)
            p.add(d)
            p.flush()
            c[ten] = d.id
        don('d1', anh={'truoc': {'tep_id': tep[0], 'sha256': 'a' * 64, 'luc': '2026-11-23T08:00:00+07:00'},
                       'chu_ky': {'tep_id': tep[1], 'sha256': 'b' * 64, 'luc': '2026-11-23T08:01:00+07:00'}},
            ket_qua={'anh': {'truoc': {'sha256': 'a' * 64, 'cat': True, 'canh_bao': ['Lệch']}}, 'cccd': {'so': '001', 'ho_ten': 'A', 'nguon': 'qr'}})
        don('d2', dong=True)
        don('d3', nguoi=c['id_nv2'])
        don('d4', sua_luc=func.now() - timedelta(days=2))
        p.commit()
    return c


# ------------------------------------------------------------------------------------------------------------ chuỗi yêu cầu
TN_, HS = '/api/v1/dia-ban/{db0}/tiep-nhan', '/api/v1/tiep-nhan'
DM, TP = '/api/v1/don-mo', '/api/v1/dia-ban/{db0}/tripod'
GIO_HS = ('gio', 'dang_nhan')


def _ls(ten, ai, ho_so, luu, duong=('hoan_tac', 'luot')):
    """GET lich-su của hồ sơ; lưu giá trị ở `duong` của trả lời (mặc định lượt nút Hoàn tác sẽ trả) vào ngữ cảnh `luu` — không có thì
    'khong-co' (bước POST sau nhận 409 như nhau ở hai bản)."""
    return {**B(ten, ai, 'GET', HS + '/{' + ho_so + '}/lich-su', bo=('luot', 'luc')), 'luu_gia_tri': (luu, duong)}


def _ht(ten, ai, ho_so, luot, mong='rust', khoa=None, rev=None):
    du = {'luot': '{' + luot + '}', **({'rev': rev} if rev is not None else {})}
    return B(ten, ai, 'POST', HS + '/{' + ho_so + '}/hoan-tac', mong, khoa=khoa, bo=GIO_HS, json=du)


def _tep(du_lieu, loai, ten='a.jpg', kieu='image/jpeg'):
    return {'files': {'anh': (ten, du_lieu, kieu)}, 'data': {'loai': loai}}


BUOC = [
    # --- hồ sơ tiếp nhận
    B('tn_tao', 'nv', 'POST', TN_, khoa='k-tn', luu='h_moi', bo=GIO_HS, json={'thon': '  Alpha  '}),
    B('tn_tao_lai', 'nv', 'POST', TN_, khoa='k-tn', bo=GIO_HS, json={'thon': '  Alpha  '}),
    B('tn_tao_thon_sai', 'nv', 'POST', TN_, json={'thon': 'Không Có'}),
    B('tn_tao_thieu', 'nv', 'POST', TN_, json={'thon': ''}),
    B('tn_tao_chi_xem', 'xem', 'POST', TN_, json={'thon': 'Alpha'}),
    B('tn_tao_khong_quyen', 'nv2', 'POST', TN_, json={'thon': 'Alpha'}),
    B('tn_tao_khong_dia_ban', 'nv', 'POST', '/api/v1/dia-ban/999999/tiep-nhan', json={'thon': 'Alpha'}),
    B('tn_tao_rong', 'nv', 'POST', TN_, 'python', content=b'', headers={'Content-Type': 'application/json'}),
    B('tn_ma', 'nv', 'PUT', HS + '/{h1}/ma', khoa='k-ma', json={'ma': ' aa  001122 ', 'rev': 1}),
    B('tn_ma_lai', 'nv', 'PUT', HS + '/{h1}/ma', khoa='k-ma', json={'ma': ' aa  001122 ', 'rev': 1}),
    B('tn_ma_rev_cu', 'nv', 'PUT', HS + '/{h1}/ma', json={'ma': 'AB 1', 'rev': 1}),
    B('tn_ma_sai', 'nv', 'PUT', HS + '/{h1}/ma', json={'ma': '***'}),
    B('tn_ma_da_chuyen', 'nv', 'PUT', HS + '/{h3}/ma', json={'ma': 'AB 2'}),
    B('tn_ma_tay_trung', 'nv', 'PUT', HS + '/{h6}/ma', json={'ma': 'AC 111222', 'boi': 'tay'}),
    B('tn_ma_boi_sai', 'nv', 'PUT', HS + '/{h1}/ma', json={'ma': 'A1', 'boi': 'x', 'rev': None}),
    B('tn_ma_rev_chu', 'nv', 'PUT', HS + '/{h1}/ma', 'python', json={'ma': 'A1', 'rev': '2'}),
    B('tn_ma_nguoi_khac', 'nv', 'PUT', HS + '/{h5}/ma', json={'ma': 'A1'}),
    B('tn_ma_khong_co', 'nv', 'PUT', HS + '/999999/ma', json={'ma': 'A1'}),
    B('tn_ma_khong_quyen', 'nv2', 'PUT', HS + '/{h1}/ma', json={'ma': 'A1'}),
    B('tn_ma_chi_xem', 'xem', 'PUT', HS + '/{h1}/ma', json={'ma': 'A1'}),
    B('tn_ma_admin', 'admin', 'PUT', HS + '/{h5}/ma', bo=GIO_HS, json={'ma': 'AE 5'}),
    B('tn_thon', 'nv', 'PUT', HS + '/{h1}/thon', json={'thon': ' Beta ', 'rev': 2}),
    B('tn_thon_sai', 'nv', 'PUT', HS + '/{h1}/thon', json={'thon': 'Gamma'}),
    B('tn_thon_da_chuyen', 'nv', 'PUT', HS + '/{h3}/thon', json={'thon': 'Alpha'}),
    B('tn_thon_trung_ve_cho', 'nv', 'PUT', HS + '/{h6}/thon', json={'thon': 'Beta'}),
    B('tn_hoan_tat', 'nv', 'POST', HS + '/{h1}/hoan-tat', json={}),
    B('tn_hoan_tat_lai', 'nv', 'POST', HS + '/{h1}/hoan-tat', json={'rev': 4}),
    B('tn_hoan_tat_huy', 'nv', 'POST', HS + '/{h4}/hoan-tat', json={}),
    B('tn_hoan_tat_khong_gcn', 'nv', 'POST', HS + '/{h7}/hoan-tat', json={}),
    B('tn_hoan_tat_khong_ma', 'nv', 'POST', HS + '/{h10}/hoan-tat', json={}),
    B('tn_mo_lai', 'nv', 'POST', HS + '/{h1}/mo-lai', json={}),
    B('tn_mo_lai_da_chuyen', 'nv', 'POST', HS + '/{h3}/mo-lai', json={}),
    B('tn_mo_lai_khong_than', 'nv', 'POST', HS + '/{h1}/mo-lai', 'python'),
    B('tn_xoay', 'nv', 'POST', HS + '/{h1}/trang/{h1_t0}/xoay', khoa='k-xoay', json={'do': 90}),
    B('tn_xoay_lai', 'nv', 'POST', HS + '/{h1}/trang/{h1_t0}/xoay', khoa='k-xoay', json={'do': 90}),
    B('tn_xoay_am', 'nv', 'POST', HS + '/{h1}/trang/{h1_t0}/xoay', json={'do': -90}),
    B('tn_xoay_am_lai', 'nv', 'POST', HS + '/{h1}/trang/{h1_t0}/xoay', json={'do': -90}),
    B('tn_xoay_sai', 'nv', 'POST', HS + '/{h1}/trang/{h1_t0}/xoay', json={'do': 45}),
    B('tn_xoay_sai_rev_chu', 'nv', 'POST', HS + '/{h1}/trang/{h1_t0}/xoay', 'python', json={'do': 45, 'rev': 'x'}),
    B('tn_xoay_thieu', 'nv', 'POST', HS + '/{h1}/trang/{h1_t0}/xoay', json={}),
    B('tn_xoay_chu', 'nv', 'POST', HS + '/{h1}/trang/{h1_t0}/xoay', 'python', json={'do': '90'}),
    B('tn_xoay_trang_khac', 'nv', 'POST', HS + '/{h1}/trang/{h2_t0}/xoay', json={'do': 180}),
    B('tn_xoay_huy', 'nv', 'POST', HS + '/{h4}/trang/{h4_t0}/xoay', json={'do': 180}),
    B('tn_sua_xuong', 'nv', 'POST', HS + '/{h1}/trang/{h1_t0}/sua', json={'viec': 'xuong'}),
    B('tn_sua_len_dau', 'nv', 'POST', HS + '/{h1}/trang/{h1_t1}/sua', json={'viec': 'len'}),
    B('tn_sua_xuong_cuoi', 'nv', 'POST', HS + '/{h1}/trang/{h1_t2}/sua', json={'viec': 'xuong'}),
    B('tn_sua_doi_loai', 'nv', 'POST', HS + '/{h1}/trang/{h1_t2}/sua', json={'viec': 'doi_loai'}),
    B('tn_sua_doi_loai_lai', 'nv', 'POST', HS + '/{h1}/trang/{h1_t1}/sua', json={'viec': 'doi_loai'}),
    B('tn_sua_doc_bia', 'nv', 'POST', HS + '/{h9}/trang/{h9_t1}/sua', 'python', json={'viec': 'len'}),
    B('tn_sua_bia_tay', 'nv', 'POST', HS + '/{h12}/trang/{h12_t1}/sua', json={'viec': 'len'}),
    B('tn_sua_het_gcn', 'nv', 'POST', HS + '/{h6}/trang/{h6_t0}/sua', json={'viec': 'doi_loai'}),
    B('tn_sua_viec_sai', 'nv', 'POST', HS + '/{h1}/trang/{h1_t0}/sua', json={'viec': 'xoay'}),
    B('tn_sua_da_chuyen', 'nv', 'POST', HS + '/{h3}/trang/{h3_t0}/sua', json={'viec': 'len'}),
    B('tn_sua_huy', 'nv', 'POST', HS + '/{h4}/trang/{h4_t0}/sua', json={'viec': 'len'}),
    B('tn_sua_khong_co_trang', 'nv', 'POST', HS + '/{h1}/trang/999999/sua', json={'viec': 'len'}),
    B('tn_doi_nhom', 'nv', 'POST', HS + '/{h2}/doi-nhom', json={'rev': 1}),
    B('tn_doi_nhom_rong', 'nv', 'POST', HS + '/{h7}/doi-nhom', json={}),
    B('tn_doi_nhom_het_gcn', 'nv', 'POST', HS + '/{h6}/doi-nhom', json={}),
    B('tn_doi_nhom_het_bia', 'nv', 'POST', HS + '/{h13}/doi-nhom', json={}),
    B('tn_xoa_trang', 'nv', 'DELETE', HS + '/{h2}/trang/{h2_t1}'),
    B('tn_xoa_trang_khong_co', 'nv', 'DELETE', HS + '/{h2}/trang/999999'),
    B('tn_xoa_trang_huy', 'nv', 'DELETE', HS + '/{h4}/trang/{h4_t0}'),
    B('tn_xoa_trang_gcn_cuoi', 'nv', 'DELETE', HS + '/{h6}/trang/{h6_t0}'),
    B('tn_xoa_trang_bia_tay', 'nv', 'DELETE', HS + '/{h12}/trang/{h12_t0}'),
    B('tn_xoa_trang_nguoi_khac', 'nv', 'DELETE', HS + '/{h5}/trang/{h5_t0}'),
    B('tn_gt_tu', 'nv', 'POST', HS + '/{h7}/gt-tu/{h10}', khoa='k-gt', bo=GIO_HS, json={}),
    B('tn_gt_tu_lai', 'nv', 'POST', HS + '/{h7}/gt-tu/{h10}', bo=GIO_HS, json={}),
    B('tn_gt_tu_da_co', 'nv', 'POST', HS + '/{h7}/gt-tu/{h1}', json={}),
    B('tn_gt_tu_chinh_no', 'nv', 'POST', HS + '/{h11}/gt-tu/{h11}', json={}),
    B('tn_gt_tu_khac_ngay', 'nv', 'POST', HS + '/{h11}/gt-tu/{h8}', json={}),
    B('tn_gt_tu_nguon_huy', 'nv', 'POST', HS + '/{h11}/gt-tu/{h4}', json={}),
    B('tn_gt_tu_nguon_nguoi_khac', 'nv', 'POST', HS + '/{h11}/gt-tu/{h5}', json={}),
    B('tn_gt_tu_nguon_khong_gt', 'nv', 'POST', HS + '/{h11}/gt-tu/{h9}', json={}),
    B('tn_gt_tu_nguon_khong_co', 'nv', 'POST', HS + '/{h11}/gt-tu/999999', json={}),
    B('tn_gt_tu_huy', 'nv', 'POST', HS + '/{h4}/gt-tu/{h10}', json={}),
    B('tn_gt_tu_cho_chuyen', 'nv', 'POST', HS + '/{h6}/gt-tu/{h10}', bo=GIO_HS, json={}),
    B('tn_huy', 'nv', 'DELETE', HS + '/{h_moi}', khoa='k-huy', bo=GIO_HS),
    B('tn_huy_lai', 'nv', 'DELETE', HS + '/{h_moi}', khoa='k-huy', bo=GIO_HS),
    B('tn_huy_da_huy', 'nv', 'DELETE', HS + '/{h4}'),
    B('tn_huy_da_chuyen', 'nv', 'DELETE', HS + '/{h3}'),
    # --- đơn đang mở
    B('dm_mo', 'nv', 'POST', '/api/v1/dia-ban/{db0}/don-mo', luu='d_moi', json={}),
    B('dm_mo_lai', 'nv', 'POST', '/api/v1/dia-ban/{db0}/don-mo', json={'id': '{d1}'}),
    B('dm_mo_nguoi_khac', 'nv', 'POST', '/api/v1/dia-ban/{db0}/don-mo', json={'id': '{d3}'}),
    B('dm_mo_het_han', 'nv', 'POST', '/api/v1/dia-ban/{db0}/don-mo', json={'id': '{d4}'}),
    B('dm_mo_chi_xem', 'xem', 'POST', '/api/v1/dia-ban/{db0}/don-mo', json={}),
    B('dm_mo_khong_dia_ban', 'nv', 'POST', '/api/v1/dia-ban/999999/don-mo', json={}),
    B('dm_mo_id_chu', 'nv', 'POST', '/api/v1/dia-ban/{db0}/don-mo', 'python', json={'id': 'x'}),
    B('dm_anh', 'nv', 'POST', DM + '/{d1}/anh', **_tep(JPEG, 'sau')),
    B('dm_anh_thay', 'nv', 'POST', DM + '/{d1}/anh', **_tep(JPEG2, 'truoc')),
    B('dm_anh_lai', 'nv', 'POST', DM + '/{d1}/anh', **_tep(JPEG2, 'truoc')),
    B('dm_anh_png', 'nv', 'POST', DM + '/{d_moi}/anh', **_tep(PNG, 'chu_ky', 'k.png', 'image/png')),
    B('dm_anh_sai', 'nv', 'POST', DM + '/{d1}/anh', **_tep(b'GIF89a...', 'sau', 'a.gif', 'image/gif')),
    B('dm_anh_da_dong', 'nv', 'POST', DM + '/{d2}/anh', **_tep(JPEG, 'sau')),
    B('dm_anh_nguoi_khac', 'nv', 'POST', DM + '/{d3}/anh', **_tep(JPEG, 'sau')),
    B('dm_anh_khong_co', 'nv', 'POST', DM + '/999999/anh', **_tep(JPEG, 'sau')),
    # quyền / đơn kiểm TRƯỚC ảnh (BM-11, 28/11/2026): ảnh sai mà đơn của địa bàn không quyền / không có → 403 / 404, không 415
    B('dm_anh_sai_nguoi_khac', 'nv', 'POST', DM + '/{d3}/anh', **_tep(b'GIF89a...', 'sau', 'a.gif', 'image/gif')),
    B('dm_anh_sai_khong_co', 'nv', 'POST', DM + '/999999/anh', **_tep(b'GIF89a...', 'sau', 'a.gif', 'image/gif')),
    B('dm_anh_chua_dang_nhap', None, 'POST', DM + '/{d1}/anh', **_tep(JPEG, 'sau')),
    B('dm_anh_loai_sai', 'nv', 'POST', DM + '/{d1}/anh', 'python', **_tep(JPEG, 'mat')),
    B('dm_anh_thieu_tep', 'nv', 'POST', DM + '/{d1}/anh', 'python', data={'loai': 'sau'}),
    B('dm_ket_qua', 'nv', 'PUT', DM + '/{d1}/ket-qua', json={
        'anh': {'sau': {'sha256': SHA['jpeg'], 'cat': True, 'canh_bao': ['Mờ', 'Lóa']}, 'chu_ky': {'sha256': '0' * 64}},
        'cccd': {'so': '0123', 'ho_ten': 'Nguyễn Văn A'}, 'thua': 1}),
    B('dm_ket_qua_rong', 'nv', 'PUT', DM + '/{d1}/ket-qua', json={'cccd': None}),
    B('dm_ket_qua_da_dong', 'nv', 'PUT', DM + '/{d2}/ket-qua', json={'anh': {}}),
    B('dm_ket_qua_loai_sai', 'nv', 'PUT', DM + '/{d1}/ket-qua', 'python', json={'anh': {'mat': {'sha256': '0' * 64}}}),
    B('dm_ket_qua_sha_sai', 'nv', 'PUT', DM + '/{d1}/ket-qua', 'python', json={'anh': {'sau': {'sha256': 'x'}}}),
    B('dm_ket_qua_nguoi_khac', 'nv', 'PUT', DM + '/{d3}/ket-qua', json={}),
    B('dm_xoa_anh', 'nv', 'DELETE', DM + '/{d1}/anh/truoc'),
    B('dm_xoa_anh_khong_co', 'nv', 'DELETE', DM + '/{d1}/anh/truoc'),
    B('dm_xoa_anh_chu_ky', 'nv', 'DELETE', DM + '/{d_moi}/anh/chu_ky'),
    B('dm_xoa_anh_loai_sai', 'nv', 'DELETE', DM + '/{d1}/anh/mat', 'python'),
    B('dm_xoa_anh_da_dong', 'nv', 'DELETE', DM + '/{d2}/anh/sau'),
    B('dm_dong', 'nv', 'POST', DM + '/{d1}/dong'),
    B('dm_dong_lai', 'nv', 'POST', DM + '/{d1}/dong'),
    B('dm_dong_nguoi_khac', 'nv', 'POST', DM + '/{d3}/dong'),
    # --- tripod (lượt chờ: test riêng)
    B('tp_bat', 'nv', 'POST', TP + '/bat', json={'rong': 4000, 'cao': -3, 'kieu': 'anh', 'thua': 1}),
    B('tp_bat_may_khac', 'nv_web', 'POST', TP + '/bat', json={'rong': 999999}),
    B('tp_bat_lai', 'nv', 'POST', TP + '/bat', json={'kieu': 'khung', 'rong': None}),
    B('tp_bat_kieu_sai', 'nv', 'POST', TP + '/bat', json={'kieu': 5}),
    B('tp_bat_so_chu', 'nv', 'POST', TP + '/bat', 'python', json={'rong': '5'}),
    B('tp_bat_chi_xem', 'xem', 'POST', TP + '/bat', json={}),
    B('tp_tat_may_khac', 'nv_web', 'POST', TP + '/tat'),
    B('tp_tat', 'nv', 'POST', TP + '/tat'),
    B('tp_tom_tat', 'nv', 'GET', TP),
    B('tp_tom_tat_chua_co', 'admin', 'GET', TP),
    B('tp_chup_chua_san_sang', 'nv_web', 'POST', TP + '/chup', json={'kieu': 'don', 'don_mo_id': '{d_moi}', 'loai': 'truoc'}),
    B('tp_chup_hs_chua_san_sang', 'nv_web', 'POST', TP + '/chup', json={'ho_so_id': '{h1}', 'loai': 'gcn', 'thay': '{h1_t1}'}),
    B('tp_chup_loai_sai', 'nv_web', 'POST', TP + '/chup', json={'kieu': 'don', 'loai': 'chu_ky'}),
    B('tp_chup_thieu_don', 'nv_web', 'POST', TP + '/chup', json={'kieu': 'don', 'loai': 'sau'}),
    B('tp_chup_don_nguoi_khac', 'nv_web', 'POST', TP + '/chup', json={'kieu': 'don', 'loai': 'sau', 'don_mo_id': '{d3}'}),
    B('tp_chup_don_dong', 'nv_web', 'POST', TP + '/chup', json={'kieu': 'don', 'loai': 'sau', 'don_mo_id': '{d2}'}),
    B('tp_chup_hs_loai', 'nv_web', 'POST', TP + '/chup', json={'loai': 'abc', 'ho_so_id': '{h1}'}),
    B('tp_chup_thieu_hs', 'nv_web', 'POST', TP + '/chup', json={'loai': 'GT'}),
    B('tp_chup_hs_khong_co', 'nv_web', 'POST', TP + '/chup', json={'loai': 'GT', 'ho_so_id': 999999}),
    B('tp_chup_hs_nguoi_khac', 'nv_web', 'POST', TP + '/chup', json={'loai': 'GT', 'ho_so_id': '{h5}'}),
    B('tp_chup_hs_da_chuyen', 'nv_web', 'POST', TP + '/chup', json={'loai': 'GT', 'ho_so_id': '{h3}'}),
    B('tp_chup_hs_huy', 'nv_web', 'POST', TP + '/chup', json={'loai': 'GT', 'ho_so_id': '{h4}'}),
    B('tp_chup_thay_khong_co', 'nv_web', 'POST', TP + '/chup', json={'loai': 'GT', 'ho_so_id': '{h1}', 'thay': 999999}),
    B('tp_chup_kieu_sai', 'nv_web', 'POST', TP + '/chup', json={'kieu': 'x', 'loai': 'GT'}),
    B('tp_chup_khong_dia_ban', 'nv_web', 'POST', '/api/v1/dia-ban/999999/tripod/chup', json={'loai': 'GT'}),
    B('tp_loi_het_han', 'nv', 'POST', '/api/v1/tripod/lenh/abc123/loi', json={'loi': 'x'}),
    B('tp_loi_sai', 'nv', 'POST', '/api/v1/tripod/lenh/abc123/loi', json={'loi': None}),
    B('tp_loi_so', 'nv', 'POST', '/api/v1/tripod/lenh/abc123/loi', json={'loi': 5}),
    B('tp_loi_khong_dang_nhap', None, 'POST', '/api/v1/tripod/lenh/abc123/loi', json={}),
    # --- hồ sơ đã chuyển mà điện thoại xóa trang / lấy GT: bản Python tự thu hồi (cuối chuỗi vì đổi hồ sơ h3)
    B('tn_xoa_trang_da_chuyen', 'nv', 'DELETE', HS + '/{h3}/trang/{h3_t0}', 'python'),
    B('tn_gt_tu_da_chuyen', 'nv', 'POST', HS + '/{h14}/gt-tu/{h10}', 'python', bo=GIO_HS, json={}),
    # --- Lịch sử / Hoàn tác (CN-11): h1 lùi qua đổi loại / dời / xoay tới lần Mở lại không đổi gì (không có dòng tn_lich_su → không hoàn
    # tác được); h6 lùi chép GT, đổi thôn, sửa mã (trùng mã về lại); h2 thêm lại trang đã xóa (ảnh có trong kho — _chay đặt); h13 bìa đổi
    # mà máy chủ sẽ đọc mã → nhường; h12 trang xóa mà ảnh không có trên đĩa → nhường; h_moi hoàn tác lần Hủy (người gửi; người chỉ xem
    # thấy lý do); h3 / h14 lượt có Thu hồi → không hoàn tác được
    *[b for i in range(16) for b in (_ls(f'ls_h1_{i}', 'nv', 'h1', f'l_h1_{i}'), _ht(f'ht_h1_{i}', 'nv', 'h1', f'l_h1_{i}'))],
    *[b for i in range(4) for b in (_ls(f'ls_h6_{i}', 'nv', 'h6', f'l_h6_{i}'), _ht(f'ht_h6_{i}', 'nv', 'h6', f'l_h6_{i}'))],
    _ls('ls_h2', 'nv', 'h2', 'l_h2'),
    _ht('ht_h2_them_lai_trang', 'nv', 'h2', 'l_h2', khoa='k-ht'),
    _ht('ht_h2_lai', 'nv', 'h2', 'l_h2', khoa='k-ht'),
    _ht('ht_h2_luot_cu', 'nv', 'h2', 'l_h2'),
    _ls('ls_h13', 'nv', 'h13', 'l_h13'),
    _ht('ht_h13_doc_bia', 'nv', 'h13', 'l_h13', 'python'),
    B('tn_hoan_tat_h13', 'nv', 'POST', HS + '/{h13}/hoan-tat', json={}),
    _ls('ls_h13_ht', 'nv', 'h13', 'l_h13_ht'),
    _ht('ht_h13_hoan_tat', 'nv', 'h13', 'l_h13_ht'),
    B('tn_mo_lai_h12', 'nv', 'POST', HS + '/{h12}/mo-lai', json={}),
    _ls('ls_h12', 'nv', 'h12', 'l_h12'),
    _ht('ht_h12_mo_lai', 'nv', 'h12', 'l_h12'),
    _ls('ls_h12_xoa', 'nv', 'h12', 'l_h12_xoa'),
    _ht('ht_h12_mat_anh', 'nv', 'h12', 'l_h12_xoa', 'python'),
    _ls('ls_huy_xem', 'xem', 'h_moi', 'l_huy_xem', ('thao_tac', 0, 'luot')),
    _ht('ht_huy_chi_xem', 'xem', 'h_moi', 'l_huy_xem'),
    _ls('ls_huy', 'nv', 'h_moi', 'l_huy'),
    _ht('ht_huy_rev_cu', 'nv', 'h_moi', 'l_huy', rev=1),
    _ht('ht_huy', 'nv', 'h_moi', 'l_huy'),
    _ls('ls_huy_sau', 'nv', 'h_moi', 'l_huy_sau', ('thao_tac', -1, 'luot')),
    _ht('ht_tao_khong_duoc', 'nv', 'h_moi', 'l_huy_sau'),
    _ls('ls_h3_thu_hoi', 'nv', 'h3', 'l_h3', ('thao_tac', 0, 'luot')),
    _ht('ht_h3_thu_hoi', 'nv', 'h3', 'l_h3'),
    _ls('ls_h14_thu_hoi', 'nv', 'h14', 'l_h14', ('thao_tac', 0, 'luot')),
    _ht('ht_h14_thu_hoi', 'nv', 'h14', 'l_h14'),
    _ls('ls_h11_chua_co', 'nv', 'h11', 'l_h11'),
    _ls('ls_h5_admin', 'nv', 'h5', 'l_h5'),
    B('ls_khong_co', 'nv', 'GET', HS + '/999999/lich-su'),
    B('ls_khong_quyen', 'nv2', 'GET', HS + '/{h1}/lich-su'),
    B('ht_khong_co', 'nv', 'POST', HS + '/999999/hoan-tac', json={'luot': 'x'}),
    B('ht_khong_quyen', 'nv2', 'POST', HS + '/{h1}/hoan-tac', json={'luot': 'x'}),
    B('ht_thieu_luot', 'nv', 'POST', HS + '/{h1}/hoan-tac', json={'rev': None}),
    B('ht_luot_rong', 'nv', 'POST', HS + '/{h1}/hoan-tac', json={'luot': ''}),
    B('ht_luot_dai', 'nv', 'POST', HS + '/{h1}/hoan-tac', json={'luot': 'x' * 61}),
    B('ht_luot_so', 'nv', 'POST', HS + '/{h1}/hoan-tac', json={'luot': 5}),
]


def _kho(m):
    return {str(p.relative_to(m.kho)).replace('\\', '/'): hashlib.sha256(p.read_bytes()).hexdigest() for p in m.kho.rglob('*') if p.is_file()}


def _chay(m, kh):
    c = _gieo_tn(m)
    anh = m.kho / hashlib.sha256(b'tep 4').hexdigest()[:2]          # ảnh của trang h2_t1 (Hoàn tác thêm lại trang đã xóa — ht_h2_…)
    sha = hashlib.sha256(b'tep 4').hexdigest()
    (anh / sha[2:4]).mkdir(parents=True, exist_ok=True)
    (anh / sha[2:4] / sha).write_bytes(b'tep 4')
    ra = []
    for b in BUOC:
        dau = {**c['h'][b['ai']], **b['kw'].get('headers', {})}
        if b['khoa'] is not None:
            dau['Idempotency-Key'] = b['khoa']
        kw = {k: _dien(v, c) for k, v in b['kw'].items() if k not in ('headers', 'files')}
        if 'files' in b['kw']:
            kw['files'] = b['kw']['files']
        r = kh.request(b['pt'], _dien(b['duong'], c), headers=dau, **kw)
        if b['luu']:
            assert r.status_code in (200, 201), (b['ten'], r.status_code, r.text[:500])
            c[b['luu']] = r.json()['id']
        if b.get('luu_gia_tri'):
            ten, duong = b['luu_gia_tri']
            v = r.json() if r.status_code == 200 else None
            for k in duong:
                try:
                    v = v[k]
                except (KeyError, IndexError, TypeError):
                    v = None
            c[ten] = v or 'khong-co'
        ra.append(r)
    return ra, _che_luot(_anh(m)), _kho(m)


def _che_luot(anh):
    """Mã lượt (uuid mỗi yêu cầu, như cột `luot` mà _anh đã che) còn nằm trong `nhat_ky.sau` của lần Hoàn tác (lượt đã trả) và trong băm
    thân yêu cầu của khóa lặp `k-ht` (thân mang lượt) — che đúng hai chỗ đó."""
    for d in anh['nhat_ky']:
        if d['hanh_dong'] == 'hoan_tac' and d['sau']:
            d['sau'] = re.sub(r'"luot": "[0-9a-f]{32}"', '"luot": "CHE"', d['sau'])
    for d in anh['khoa_lap']:
        if d['khoa'] == 'k-ht':
            d['bam_than'] = 'CHE'
    return anh


def test_chuoi_yeu_cau_trung_ban_python(may):
    t0 = time.perf_counter()
    ra_py, anh_py, kho_py = _chay(may, may.py)
    t1 = time.perf_counter()
    ra_rs, anh_rs, kho_rs = _chay(may, may.rs)
    t2 = time.perf_counter()
    lech = []
    for b, a, r in zip(BUOC, ra_py, ra_rs):
        if kq := _so_tra_loi(a, r, b['bo']):
            lech.append(f'{b["ten"]}: {", ".join(kq[:6])}')
        ai = r.headers.get('x-banin-cua', 'python')
        if ai != b['mong']:
            lech.append(f'{b["ten"]}: {ai} trả lời, mong {b["mong"]}')
    assert not lech, '\n'.join(lech)
    assert not (kq := _so_anh(anh_py, anh_rs)), '\n'.join(kq[:30])
    assert kho_py == kho_rs and {SHA['jpeg'], SHA['jpeg2'], SHA['png']} <= set(kho_py.values()), (kho_py, kho_rs)
    assert all(k == f'{s[:2]}/{s[2:4]}/{s}' for k, s in kho_rs.items())
    ma = {r.status_code for r in ra_rs}
    assert {200, 201, 401, 403, 404, 409, 415, 422} <= ma, ma
    phat_lai = [b['ten'] for b, r in zip(BUOC, ra_rs) if r.headers.get('idempotent-replayed') == 'true']
    assert phat_lai == ['tn_tao_lai', 'tn_ma_lai', 'tn_xoay_lai', 'tn_huy_lai', 'ht_h2_lai'], phat_lai
    # mọi tuyến của ba trang trong bảng của cửa đều được bản Rust làm thành công ít nhất một lần
    da_lam = {(b['pt'], re.sub(r'\{\w+\}|(?<=/)\d+(?=/|$)', '{id}', b['duong'].split('?')[0]).replace('/{db0}', '/{id}'))
              for b, r in zip(BUOC, ra_rs) if r.headers.get('x-banin-cua') == 'rust' and r.status_code < 300}
    da_lam = {(pt, re.sub(r'/anh/\w+$', '/anh/{ma}', d)) for pt, d in da_lam}
    thieu = {t for t in TUYEN if t not in da_lam and t[1] not in ('/api/v1/dia-ban/{id}/tripod/lenh', '/api/v1/dia-ban/{id}/tripod/chup',
                                                                 '/api/v1/tripod/lenh/{ten}/loi')}      # lượt chờ / báo lỗi: test tripod riêng
    assert not thieu, thieu
    print(f'\n{len(BUOC)} yêu cầu: Python {(t1 - t0) * 1000:.0f} ms, qua cửa {(t2 - t1) * 1000:.0f} ms (kể cả gieo)')


def _tuyen_cua_trang():
    """(phương thức, mẫu) các tuyến ghi của ba trang trong bảng của cửa — test_cua_rust_ghi bỏ qua các tuyến này (phủ ở đây)."""
    chu = (Path(__file__).resolve().parents[2] / 'rust/crates/may_chu/src/tuyen_ghi/mod.rs').read_text('utf-8')
    return {(pt, d) for pt, d, ham in re.findall(r'tuyen_ghi!\(\s*(\w+),\s*"([^"]+)",\s*(\w+)::', chu)
            if ham in ('tiep_nhan', 'don_mo', 'tripod', 'tripod_loi', 'tiep_nhan_hoan_tac')}


TUYEN = _tuyen_cua_trang()


# ------------------------------------------------------------------------------------------------------------ tripod: hai lượt chờ
def _song_song(*viec):
    kq = {}
    luong = [threading.Thread(target=lambda i=i, v=v: kq.__setitem__(i, v())) for i, v in enumerate(viec)]
    for t in luong:
        t.start()
    for t in luong:
        t.join(70)
    return [kq.get(i) for i in range(len(viec))]


def _cho_lenh_mo(m, han=10):
    het = time.monotonic() + han
    while not _dem(m, 'SELECT count(*) FROM tripod WHERE lenh_id IS NOT NULL AND NOT lenh_xong'):
        assert time.monotonic() < het, 'máy tính chưa ra lệnh chụp'
        time.sleep(0.05)


def _dem(m, sql):
    with m.engine.connect() as kn:
        return kn.execute(text(sql)).scalar()


def _luot_tripod(m, kh, c):
    """Điện thoại (nv, máy windows) bật tripod; máy tính (nv, web) bấm Chụp mặt sau CCCD của đơn đang mở; điện thoại hỏi lệnh, gửi ảnh
    (tuyến nhận ảnh của lệnh ở Python); lần hai điện thoại báo lỗi. → các trả lời."""
    dt, mt = c['h']['nv'], c['h']['nv_web']
    duong = f'/api/v1/dia-ban/{c["db0"]}/tripod'
    ra = [kh.post(duong + '/bat', headers=dt, json={'rong': 4000, 'cao': 3000})]
    d = kh.post(f'/api/v1/dia-ban/{c["db0"]}/don-mo', headers=mt, json={}).json()['id']
    for lan in ('anh', 'loi'):
        def dien_thoai():
            _cho_lenh_mo(m)
            r = kh.get(duong + '/lenh', headers=dt)
            lenh = r.json()['lenh']
            if lan == 'anh':
                x = kh.post(f'/api/v1/tripod/lenh/{lenh["id"]}/anh', headers=dt, files={'anh': ('a.jpg', JPEG, 'image/jpeg')},
                            data={'kieu': 'anh'})
            else:
                x = kh.post(f'/api/v1/tripod/lenh/{lenh["id"]}/loi', headers=dt, json={'loi': ' hết pin '})
            return r, x
        chup, (lenh, gui) = _song_song(lambda: kh.post(duong + '/chup', headers=mt, json={'kieu': 'don', 'don_mo_id': d, 'loai': 'sau'}),
                                       dien_thoai)
        ra += [lenh, gui, chup]
    ra.append(kh.get(duong, headers=mt))
    return ra


def test_tripod_hoi_lenh_va_chup_nhu_python(may):
    """Hai lượt chờ của bản Rust gặp tuyến nhận ảnh của bản Python và báo lỗi của bản Rust qua bảng tripod: kết quả (cả 502) như khi mọi
    thứ ở Python."""
    ra = {}
    for ten, kh in (('py', may.py), ('rs', may.rs)):
        c = _gieo_tn(may)
        ra[ten] = _luot_tripod(may, kh, c)
    for i, (a, b) in enumerate(zip(ra['py'], ra['rs'])):
        assert not (kq := _so_tra_loi(a, b, ('id', 'luc', 'kb', 'san_sang'))), (i, kq, a.text[:300], b.text[:300])
    ma = [r.status_code for r in ra['rs']]
    assert ma == [200, 200, 200, 200, 200, 200, 502, 200], ma
    assert [r.headers.get('x-banin-cua') for r in ra['rs']] == ['rust', 'rust', None, 'rust', 'rust', 'rust', 'rust', 'rust']
    assert ra['rs'][3].json()['don']['anh']['sau'] == {'cat': False} and ra['rs'][3].json()['thiet_bi'] == 'Máy windows'
    assert ra['rs'][6].json() == {'loi': 'Điện thoại tripod không chụp được: hết pin', 'ma': 'loi_tripod'}
    assert _dem(may, 'SELECT count(*) FROM tripod WHERE lenh_id IS NOT NULL') == 0


@pytest.mark.parametrize('ben', ['py', 'rs'])
def test_tripod_bi_thay_va_khong_lenh(may, ben):
    """Điện thoại khác bật tripod giữa lượt hỏi → 409 bi_thay ngay; chưa có máy nào (CSDL vừa dựng lại) → máy đang hỏi được nhận làm máy
    tripod."""
    kh = getattr(may, ben)
    c = _gieo_tn(may)
    duong = f'/api/v1/dia-ban/{c["db0"]}/tripod'

    def doi_may():
        het = time.monotonic() + 10
        while not _dem(may, 'SELECT count(*) FROM tripod WHERE thiet_bi_id IS NOT NULL'):
            assert time.monotonic() < het
            time.sleep(0.05)
        time.sleep(0.3)
        return kh.post(duong + '/bat', headers=c['h']['nv_web'], json={})
    t0 = time.monotonic()
    hoi, bat = _song_song(lambda: kh.get(duong + '/lenh', headers=c['h']['nv']), doi_may)
    assert time.monotonic() - t0 < 5
    assert (hoi.status_code, hoi.json()['ma'], bat.json()) == (409, 'bi_thay', {'ok': True, 'thay': 'Máy windows'})
    assert (hoi.headers.get('x-banin-cua') == 'rust') == (ben == 'rs')


def test_tripod_lenh_khong_giao_cho_luot_da_ngat(may):
    """Điện thoại mất kết nối giữa lượt hỏi lệnh: lệnh ra sau đó không bị đánh dấu đã giao cho lượt đã chết — lượt hỏi kế tiếp nhận được."""
    c = _gieo_tn(may)
    duong = f'/api/v1/dia-ban/{c["db0"]}/tripod'
    assert may.rs.post(duong + '/bat', headers=c['h']['nv'], json={}).status_code == 200
    host, cong = may.cua.goc.removeprefix('http://').split(':')
    s = socket.create_connection((host, int(cong)), timeout=10)
    s.sendall(f'GET {duong}/lenh HTTP/1.1\r\nHost: so-cua.test\r\nAuthorization: {c["h"]["nv"]["Authorization"]}\r\n\r\n'.encode())
    time.sleep(0.5)
    s.close()
    time.sleep(0.5)

    def dien_thoai():
        _cho_lenh_mo(may)
        time.sleep(0.5)                                              # lượt đã ngắt (nếu còn chạy) có thời gian lấy lệnh
        return may.rs.get(duong + '/lenh', headers=c['h']['nv'])
    chup, hoi = _song_song(lambda: may.rs.post(duong + '/chup', headers=c['h']['nv_web'], json={'ho_so_id': c['h1'], 'loai': 'GT'},
                                               timeout=40), dien_thoai)
    assert hoi.status_code == 200 and hoi.json()['lenh'] is not None, hoi.text
    assert hoi.json()['lenh']['nhan'] == 'Hồ sơ chưa có mã · GT trang 2' and hoi.json()['lenh']['kieu'] == 'ho_so'
    assert chup.status_code == 504 and chup.json()['ma'] == 'khong_tra_loi', chup.text
    assert _dem(may, 'SELECT count(*) FROM tripod WHERE lenh_id IS NOT NULL') == 0
