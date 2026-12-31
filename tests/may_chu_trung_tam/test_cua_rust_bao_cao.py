"""Sổ bàn giao, xếp việc xuất báo cáo Bước 5 và tải báo cáo / thông báo qua cửa Rust (rust/crates/may_chu/src/tuyen_ghi/ban_giao.rs,
bao_cao.rs, tep/bao_cao.rs) trả lời và ghi CSDL đúng như máy chủ Python (routers/so_sach.py, routers/bao_cao.py).

Cách so như test_cua_rust_ghi.py: chạy LẦN LƯỢT cùng chuỗi yêu cầu trên cùng CSDL thử (xóa bảng, bộ đếm về 1, gieo lại, cùng kho tệp
giả) — một lần thẳng Python, một lần qua cửa — rồi so từng trả lời (cả thân và header của tệp tải về) và ảnh chụp mọi bảng (sổ bàn giao,
việc, nhật ký, sự kiện, khoa_lap). Ca bản Rust phải nhường nằm trong chuỗi với mong = 'python'."""

import base64
import hashlib
import io
import json
import os
import re
import time
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx
import pytest
from sqlalchemy import func, text

from trung_tam import mo_hinh as M
from trung_tam.cau_hinh import Config

from . import http_that, so_cua
from .test_cua_rust import Cua, _nhi_phan
from .test_cua_rust_ghi import B, _anh, _bo_dem, _dien, _gieo, _so_anh, _so_tra_loi, _tra_bo_dem, sessionmaker_

GOC = Path(__file__).resolve().parents[2]
# Tuyến của bảng cửa mà test này phủ (test_cua_rust_ghi.py bỏ qua các tuyến này)
TUYEN = {('POST', '/api/v1/dia-ban/{id}/ban-giao'), ('DELETE', '/api/v1/dia-ban/{id}/ban-giao'), ('POST', '/api/v1/bao-cao/{id}/ban-giao'),
         ('DELETE', '/api/v1/bao-cao/{id}/ban-giao'), ('POST', '/api/v1/phien-ocr/{id}/bao-cao'), ('POST', '/api/v1/dia-ban/{id}/bao-cao-gom')}
TUYEN = TUYEN | {('POST', '/api/v1/bao-cao/{id}/ho-so/ve-tai')}
TUYEN_TEP = {'/api/v1/bao-cao/{id}/tai', '/api/v1/bao-cao/{id}/thong-bao', '/api/v1/bao-cao/{id}/ho-so', '/api/v1/tai-zip-ho-so/{chu}',
             '/api/v1/tai-zip-chia/{chu}'}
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
    m.cau_hinh = Config(db_url=url_thu, web_dist=str(dist), old_web_dist=str(dist), file_store=str(m.kho))
    m.bien = http_that.bien_may_chu(m.cau_hinh, tm)
    cum = http_that.CumMayChu(tm)
    bo_dem_dau = _bo_dem(engine_thu)
    m.ds_cua = []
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


TEP = {'xlsx': b'PK xlsx bao cao 1', 'docx': b'PK docx thong bao', 'mat': b'khong con tren dia',
       'pdf1': bytes(range(256)) * 6000, 'pdf2': b'%PDF-1.4 nho', 'rong': b'', 'pdf_mat': b'chua bao gio len kho'}
S = {k: hashlib.sha256(v).hexdigest() for k, v in TEP.items()}
# danh sách tệp của gói hồ sơ xuất kèm (Bước 5 ghi vào kho): [đường dẫn trong gói, sha256, số byte]
DS = {'ds_a': json.dumps([['HS1/GCN.pdf', S['pdf1'], len(TEP['pdf1'])], ['HS1/GT.pdf', S['pdf2'], len(TEP['pdf2'])],
                          ['Đặng Văn Ơ/GCN.pdf', S['pdf2'], len(TEP['pdf2'])], ['HS2/rong.pdf', S['rong'], 0],
                          ['HS3/mat.pdf', S['pdf_mat'], 21]], ensure_ascii=False).encode(),
      'ds_nhieu': json.dumps([[f'm/{i}.pdf', S['rong'], 0] for i in range(65_540)]).encode(),
      'ds_hong': b'\xff\xfe khong phai utf-8', 'ds_mat': b'[]',
      # Chia phiên: chia.json của hai lần chia (lần sau không có goc.xlsx), bảng gốc
      'chia_a': json.dumps({'id': '20261120_101010', 'phien': 'ocr_alpha', 'nguoi': [
          {'ten': 'Lan', 'ma': ['HS1'], 'zip': 'ocr_alpha__Lan.zip', 'gop': None}, {'ten': 'Minh', 'ma': ['HS2'], 'zip': ''}]},
          ensure_ascii=False, indent=1).encode(),
      'chia_b': json.dumps({'id': '20261121_090909', 'nguoi': [{'ten': 'Lan'}]}).encode(), 'goc': b'PK goc xlsx'}
S.update({k: hashlib.sha256(v).hexdigest() for k, v in DS.items()})
TREN_DIA = ('xlsx', 'docx', 'pdf1', 'pdf2', 'rong', 'ds_a', 'ds_nhieu', 'ds_hong', 'chia_a', 'chia_b', 'goc')
GOI_CHIA = {'luc': '2026-11-20T10:10:10', 'muc': [['ocr_alpha__Lan/ra_soat.xlsx', None, base64.b64encode(b'PK bang xlsx dung san').decode()],
                                                ['ocr_alpha__Lan/HS1/GCN.pdf', S['pdf1'], len(TEP['pdf1'])]]}
LUC_XUAT = datetime(2026, 11, 24, 3, 4, 5, 123456, tzinfo=timezone.utc)     # lúc xuất báo cáo: giờ của mục ZIP, ETag
GOI_VE = {'luc': '2026-11-24T10:04:05.123456', 'muc': [['G/a.pdf', S['pdf2'], len(TEP['pdf2'])]]}


def _gieo_bc(m):
    """_gieo của test_cua_rust_ghi + phiên OCR đã xong của các thôn, bảng rà soát, báo cáo đã xuất, sổ bàn giao có sẵn, kho tệp."""
    c = _gieo(m)
    for f in m.kho.rglob('*'):
        if f.is_file():
            f.unlink()
    for k in TREN_DIA:
        p = m.kho / S[k][:2] / S[k][2:4] / S[k]
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes({**TEP, **DS}[k])
        os.utime(p, (GIO_TEP, GIO_TEP))
    from datetime import date
    with sessionmaker_(m) as p:
        def them(x):
            p.add(x)
            p.flush()
            return x
        db0, db1 = c['db0'], c['db1']
        them(M.Hamlet(dia_ban_id=db0, ten='Gamma', thu_tu=2))
        them(M.Hamlet(dia_ban_id=db0, ten='Chưa OCR', thu_tu=3))
        po = {k: them(M.OcrSession(dia_ban_id=d, ma=ma, manifest=mf, tong_ket=tk)) for k, d, ma, mf, tk in (
            ('a', db0, 'ocr_alpha', {'don_vi': 'Alpha'}, {'ho_so': 2}), ('b', db0, 'ocr_beta', {}, {}), ('ddk', db0, 'ddk_alpha', {}, {}),
            ('g', db0, 'ocr_gamma', {}, {}), ('chua', db0, 'ocr_chua_ocr', None, None), ('x', db1, 'ocr_x', {}, {}))}
        c.update({f'po_{k}': v.id for k, v in po.items()})
        for k, bang, ma in (('a', 'ra_soat.xlsx', 'HS1'), ('a', 'ra_soat.xlsx', 'HS2'), ('a', 'ra_soat_cu.xlsx', 'HS1'), ('b', 'ra_soat.xlsx', 'B1'),
                            ('ddk', 'ra_soat.xlsx', 'CHUACOGIAY_1'), ('g', 'khac.xlsx', 'G1'), ('x', 'ra_soat.xlsx', 'X1')):
            them(M.ReviewRow(phien_ocr_id=po[k].id, bang=bang, ma_dong=f'{ma}#1', ma_ho_so=ma, trang_thai='Đã kiểm', ghi_chu='', gia_tri={},
                              may={}))
        tep = {k: them(M.FileRecord(sha256=S[k], co=len(v))) for k, v in {**TEP, **DS}.items()}
        ho_so = {'HS1': {'phien': 'ocr_alpha', 'thon': 'Alpha', 'dong': 2, 'dau': 'abc'}, 'hs1': {'phien': 'x', 'dong': 9},
                 'ĐĐ 1': {'thon': '', 'dong': None, 'dau': 0}, ' ': {'phien': 'y'}, 'HS2': {}}
        bc = {k: them(M.Report(dia_ban_id=d, phien_ocr_id=pid, ten=ten, duong_dan=dd, tep_id=tep[t].id, kiem=kiem, tao_luc=LUC_XUAT))
              for k, d, pid, ten, dd, t, kiem in (
            ('a', db0, po['a'].id, 'Báo cáo Alpha.xlsx', 'dot/ocr_alpha/bao_cao/Báo cáo Alpha.xlsx', 'xlsx',
             {'dong': 3, 'ho_so': ho_so, 'thong_bao': {'tep_id': tep['docx'].id, 'ten': 'Thông báo kết quả.docx'},
              'xuat_ho_so': {'tep_id': tep['ds_a'].id, 'ten': ''}}),
            ('rong', db0, po['a'].id, 'BC_rong.xlsx', 'dot/ocr_alpha/bao_cao/BC_rong.xlsx', 'xlsx', {'ho_so': {}, 'thong_bao': {'ten': 'x'}}),
            ('tb', db0, None, 'Gom.xlsx', 'bao_cao_ocr/Gom.xlsx', 'xlsx',
             {'thong_bao': {'tep_id': tep['docx'].id}, 'xuat_ho_so': {'tep_id': tep['ds_nhieu'].id, 'ten': 'Gói nhiều'}}),
            ('la', db0, po['a'].id, 'BC_la.xlsx', 'dot/ocr_alpha/bao_cao/BC_la.xlsx', 'mat',
             {'ho_so': {'Z': {'phien': 5}}, 'xuat_ho_so': {'tep_id': tep['ds_mat'].id}}),
            ('x', db1, po['x'].id, 'BC_x.xlsx', 'dot/ocr_x/bao_cao/BC_x.xlsx', 'xlsx',
             {'ho_so': {'X1': {'dong': 1}}, 'xuat_ho_so': {'tep_id': tep['ds_hong'].id}}))}
        c.update({f'bc_{k}': v.id for k, v in bc.items()})
        for ma, bao_cao in (('A1', 'R0'), ('a2', 'R0'), ('HS1', 'dot/ocr_alpha/bao_cao/Báo cáo Alpha.xlsx')):
            them(M.Handover(dia_ban_id=db0, bao_cao=bao_cao, ma_ho_so=ma, khoa_ma=ma.lower(), ngay=date(2026, 11, 1), so_dong=1, may='Máy cũ'))
        # vé gieo sẵn: người bị khóa, người không còn quyền, hết hạn, khác loại, gói có mục dựng sẵn (bytes)
        for ve, nd_id, han, loai, goi in (
                ('ve-khoa', c['id_khoa'], 1, 'ho_so', GOI_VE), ('ve-nv2', c['id_nv2'], 1, 'ho_so', GOI_VE), ('ve-het', c['id_nv'], -1, 'ho_so', GOI_VE),
                ('ve-chia', c['id_nv'], 1, 'zip_chia', GOI_VE), ('ve-bytes', c['id_nv'], 1, 'ho_so', {'luc': None, 'muc': [['a.txt', None, 'YWJj']]})):
            them(M.DownloadTicket(bam=hashlib.sha256(ve.encode()).hexdigest(), loai=loai, het_han_luc=func.now() + timedelta(hours=han),
                         du_lieu={'nguoi_id': nd_id, 'bao_cao_id': bc['a'].id, 'ten': 'Gói vé.zip', 'goi': goi}))
        chia = 'dot/ocr_alpha/chia/'
        p.add_all([M.LocalityFile(dia_ban_id=db0, duong=chia + d, tep_id=tep[k].id) for d, k in (
            ('20261120_101010/chia.json', 'chia_a'), ('20261120_101010/goc.xlsx', 'goc'), ('20261121_090909/chia.json', 'chia_b'))])
        for ve, nd_id, ma_chia, phan in (('vc-ok', c['id_nv'], '20261120_101010', ' Lan '), ('vc-minh', c['id_admin'], '20261120_101010', 'Minh'),
                                         ('vc-xem', c['id_xem'], '20261120_101010', 'Lan'), ('vc-khong-goc', c['id_nv'], '20261121_090909', 'Lan'),
                                         ('vc-phan-sai', c['id_nv'], '20261120_101010', 'Khác')):
            them(M.DownloadTicket(bam=hashlib.sha256(ve.encode()).hexdigest(), loai='zip_chia', het_han_luc=func.now() + timedelta(hours=1),
                         du_lieu={'nguoi_id': nd_id, 'phien_ocr_id': po['a'].id, 'ma_chia': ma_chia, 'phan': phan, 'goi': GOI_CHIA,
                                  'thieu': ['HS9', 'HS10']}))
        p.commit()
    return c


DB, BC, PO, ZC = '/api/v1/dia-ban', '/api/v1/bao-cao', '/api/v1/phien-ocr', '/api/v1/tai-zip-chia'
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
    B('xuat_ban_giao', 'nv', 'POST', PO + '/{po_b}/bao-cao', 'python', json={'ban_giao': {'ghi_chu': 'giao VPĐK'}}),       # CN-4: chưa có bản Rust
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
    B('gom_ban_giao', 'nv', 'POST', DB + '/{db0}/bao-cao-gom', 'python', json={'thon': ['Alpha', 'Beta'], 'ban_giao': {}}),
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
    # --- gói hồ sơ xuất kèm: vé, tải có đăng nhập, Range / If-Range / 416, ZIP64 (≥ 65.535 mục)
    B('ve_tai', 'nv', 'POST', BC + '/{bc_a}/ho-so/ve-tai', luu='ve_a', bo=('duong',)),
    B('ve_tai_xem', 'xem', 'POST', BC + '/{bc_a}/ho-so/ve-tai', bo=('duong',)),
    B('ve_tai_khong_kem', 'nv', 'POST', BC + '/{bc_rong}/ho-so/ve-tai'),
    B('ve_tai_khong_co', 'nv', 'POST', BC + '/999999/ho-so/ve-tai'),
    B('ve_tai_khong_quyen', 'nv2', 'POST', BC + '/{bc_a}/ho-so/ve-tai'),
    B('ve_tai_ds_mat', 'nv', 'POST', BC + '/{bc_la}/ho-so/ve-tai', 'python'),
    B('ve_tai_ds_hong', 'nv', 'POST', BC + '/{bc_x}/ho-so/ve-tai'),
    B('ho_so', 'nv', 'GET', BC + '/{bc_a}/ho-so'),
    B('ho_so_dau', 'nv', 'GET', BC + '/{bc_a}/ho-so', headers={'Range': 'bytes=0-99'}),
    B('ho_so_giua', 'nv', 'GET', BC + '/{bc_a}/ho-so', headers={'Range': 'bytes=100-'}),
    B('ho_so_cuoi', 'xem', 'GET', BC + '/{bc_a}/ho-so', headers={'Range': 'bytes=-50'}),
    B('ho_so_if_range_khac', 'nv', 'GET', BC + '/{bc_a}/ho-so', headers={'Range': 'bytes=5-9', 'If-Range': '"khac"'}),
    B('ho_so_416', 'nv', 'GET', BC + '/{bc_a}/ho-so', headers={'Range': 'bytes=999999999-'}),
    B('ho_so_ip_khac', 'nv', 'GET', BC + '/{bc_a}/ho-so', headers={'Range': 'bytes=1000-1600000', 'X-Forwarded-For': '1.2.3.4,  5.6.7.8'}),
    B('ho_so_nhieu_khoang', 'nv', 'GET', BC + '/{bc_a}/ho-so', headers={'Range': 'bytes=0-1,5-6'}),
    B('ho_so_nhieu_muc', 'nv', 'GET', BC + '/{bc_tb}/ho-so', headers={'Range': 'bytes=-200000'}),
    B('ho_so_khong_kem', 'nv', 'GET', BC + '/{bc_rong}/ho-so'),
    B('ho_so_ds_hong', 'nv', 'GET', BC + '/{bc_x}/ho-so'),
    B('ho_so_ds_mat', 'nv', 'GET', BC + '/{bc_la}/ho-so', 'python'),
    B('ho_so_khong_quyen', 'nv2', 'GET', BC + '/{bc_a}/ho-so'),
    B('ho_so_chua_dang_nhap', None, 'GET', BC + '/{bc_a}/ho-so'),
    B('ve', None, 'GET', '{ve_a}'),
    B('ve_giua', None, 'GET', '{ve_a}', headers={'Range': 'bytes=50-'}),
    B('ve_khoa', None, 'GET', '/api/v1/tai-zip-ho-so/ve-khoa'),
    B('ve_nv2', None, 'GET', '/api/v1/tai-zip-ho-so/ve-nv2'),
    B('ve_het', None, 'GET', '/api/v1/tai-zip-ho-so/ve-het'),
    B('ve_chia', None, 'GET', '/api/v1/tai-zip-ho-so/ve-chia'),
    B('ve_khong_co', None, 'GET', '/api/v1/tai-zip-ho-so/khong-co-ve-nay'),
    B('ve_bytes', None, 'GET', '/api/v1/tai-zip-ho-so/ve-bytes'),
    # --- vé ZIP Chia phiên (gói giữ trong vé, có bảng dựng sẵn)
    B('chia', None, 'GET', ZC + '/vc-ok'),
    B('chia_giua', None, 'GET', ZC + '/vc-ok', headers={'Range': 'bytes=5-'}),
    B('chia_416', None, 'GET', ZC + '/vc-ok', headers={'Range': 'bytes=-0'}),
    B('chia_zip_mac_dinh', None, 'GET', ZC + '/vc-minh'),
    B('chia_chi_xem', None, 'GET', ZC + '/vc-xem'),
    B('chia_khong_goc', None, 'GET', ZC + '/vc-khong-goc'),
    B('chia_phan_sai', None, 'GET', ZC + '/vc-phan-sai'),
    B('chia_ve_ho_so', None, 'GET', ZC + '/ve-khoa'),
]


def _chay(m, kh):
    c = _gieo_bc(m)
    ra = []
    for b in BUOC:
        dau = {**c['h'][b['ai']], **b['kw'].get('headers', {})}
        if b['khoa'] is not None:
            dau['Idempotency-Key'] = b['khoa']
        kw = {k: _dien(v, c) for k, v in b['kw'].items() if k != 'headers'}
        r = kh.request(b['pt'], _dien(b['duong'], c), headers=dau, **kw)
        if b['luu']:
            assert r.status_code == 200, (b['ten'], r.status_code, r.text[:300])
            c[b['luu']] = r.json()['duong']
        ra.append(r)
    crc = {str(f.relative_to(m.kho)): f.read_text('ascii') for f in sorted((m.kho / '.crc').rglob('*')) if f.is_file()}
    anh = _anh(m)
    anh['ve_tai'].sort(key=lambda d: json.dumps(d, sort_keys=True))      # khóa chính là băm của vé ngẫu nhiên: thứ tự theo nội dung
    return ra, {**anh, '_crc': [crc]}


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
    # gói hồ sơ: ZIP đọc được, tệp mất khỏi kho bị bỏ; khoảng 206 đúng là một đoạn của cả gói; lượt từ giữa gói cùng IP không ghi thêm
    ca = ten['ho_so'].content
    with zipfile.ZipFile(io.BytesIO(ca)) as z:
        assert z.testzip() is None
        assert z.namelist() == ['Báo cáo Alpha_ho_so/HS1/GCN.pdf', 'Báo cáo Alpha_ho_so/HS1/GT.pdf', 'Báo cáo Alpha_ho_so/Đặng Văn Ơ/GCN.pdf',
                                'Báo cáo Alpha_ho_so/HS2/rong.pdf']
        assert z.read('Báo cáo Alpha_ho_so/HS1/GCN.pdf') == TEP['pdf1']
    assert ten['ho_so_dau'].status_code == 206 and ten['ho_so_dau'].content == ca[:100] and ten['ho_so_giua'].content == ca[100:]
    assert ten['ho_so_ip_khac'].content == ca[1000:1600001] and ten['ve'].content == ca and ten['ve_giua'].content == ca[50:]
    assert ten['ho_so_416'].status_code == 416 and ten['ho_so_nhieu_muc'].status_code == 206
    assert anh_rs['_crc'][0] and anh_rs['_crc'] == anh_py['_crc']
    with zipfile.ZipFile(io.BytesIO(ten['chia'].content)) as z:
        assert z.read('ocr_alpha__Lan/ra_soat.xlsx') == b'PK bang xlsx dung san' and z.testzip() is None
    assert ten['chia_giua'].content == ten['chia'].content[5:] and ten['chia_416'].status_code == 416
    with may_bc.engine.connect() as kn:
        ip = [r[0] for r in kn.execute(text("SELECT sau ->> 'ip' FROM nhat_ky WHERE hanh_dong = 'tai_zip' ORDER BY id"))]
    assert ip == ['127.0.0.1'] * 4 + ['5.6.7.8'] + ['127.0.0.1'] * 6, ip      # ve_giua, ho_so_giua: cùng IP từ giữa gói — không ghi
    assert ten['danh_dau'].json()['so_ho_so'] == 3 and ten['bc_danh_dau'].json()['so_ho_so'] == 3
    # mọi tuyến của bảng cửa do test này phủ đều được bản Rust làm thành công ít nhất một lần
    da_lam = {(b['pt'], re.sub(r'(/tai-zip-(?:ho-so|chia)/)[^/]+$', r'\1{chu}', re.sub(r'(?<=/)\d+(?=/|$)', '{id}', r.request.url.path)))
              for b, r in zip(BUOC, ra_rs) if r.headers.get('x-banin-cua') == 'rust' and r.status_code < 300}
    assert TUYEN <= da_lam and {('GET', t) for t in TUYEN_TEP} <= da_lam, (TUYEN | {('GET', t) for t in TUYEN_TEP}) - da_lam
    bang = set(re.findall(r'tuyen_ghi!\(\s*(\w+),\s*"([^"]+)"', (GOC / 'rust/crates/may_chu/src/tuyen_ghi/mod.rs').read_text('utf-8')))
    assert TUYEN <= bang
    tep = set(re.findall(r'tuyen_tep!\("([^"]+)",\s*[\w:]+,\s*ghi\)', (GOC / 'rust/crates/may_chu/src/tep/mod.rs').read_text('utf-8')))
    xem = {'/api/v1/don/{id}/tep/{chu}', '/api/v1/don-mo/{id}/anh/{chu}', '/api/v1/so-theo-doi/{id}/ho-so/tep/{id}',
           '/api/v1/tiep-nhan/{id}/trang/{id}/anh',       # xem giấy tờ (BM-7): test_cua_rust_tep.py, test_cua_rust_tiep_nhan_anh.py
           '/api/v1/dia-ban/{id}/tep/tai',                # tải tệp cây (#899): test_cua_rust_tho_tep.py
           '/api/v1/phien-ocr/{id}/chia-gop/{chu}/zip',   # tải ZIP phần đã chia (A3, bản Rust trả 200): test_cua_rust_chia_gop_a3a4.py
           '/api/v1/ra-soat-dong/{id}/anh'}               # ảnh trang hồ sơ (bản Rust trả luồng nhúng): test_cua_rust_ra_soat_anh.py
    assert tep == TUYEN_TEP | xem, tep


def test_tai_bao_cao_mac_dinh_ve_python(may_bc):
    """Tuyến tải có ghi nhật ký là tuyến ghi của công tắc: không có dòng `rust` thì Python trả lời; `so` cũng là Python."""
    c = _gieo_bc(may_bc)
    for bien in ({}, {'BANIN_CUA_TAT': 'so *'}, {'BANIN_CUA_TAT': 'rust *'}):
        cua = Cua(may_bc.cong_py, {**may_bc.bien, **bien}, may_bc.tm / f'cua_mac_dinh_{len(may_bc.ds_cua)}.log')
        may_bc.ds_cua.append(cua)
        with httpx.Client(base_url=cua.goc, headers=so_cua.CUNG_HOST, timeout=60, limits=httpx.Limits(max_keepalive_connections=20, keepalive_expiry=1.0)) as kh:
            r = kh.get(f'{BC}/{c["bc_a"]}/tai', headers=c['h']['nv'])
        assert r.status_code == 200 and 'x-banin-cua' not in r.headers, bien
        cua.dong()


# ------------------------------------------------------------------------------------------------------------ kiểm chéo #743
def _bam_ve(ve):
    return hashlib.sha256(ve.encode()).hexdigest()


def _gieo_kc(m):
    """_gieo_bc + vé của quản trị viên (không có dòng quyền địa bàn, tên gói có ký tự phải quote), vé của báo cáo đã mất, vé Chia mang
    60 mã thiếu (nhật ký chỉ giữ 50)."""
    c = _gieo_bc(m)
    han = func.now() + timedelta(hours=1)
    with sessionmaker_(m) as p:
        p.add(M.LocalityPermission(nguoi_dung_id=c['id_khoa'], dia_ban_id=c['db0'], vai='sua'))     # bị khóa mà còn quyền: vé vẫn hết dùng
        for ve, nd_id, bc_id in (('kc-admin', c['id_admin'], c['bc_a']), ('kc-bc-mat', c['id_nv'], 999999), ('kc-khoa', c['id_khoa'], c['bc_a']),
                                 ('kc-xa-xem', c['id_nv'], c['bc_x'])):
            p.add(M.DownloadTicket(bam=_bam_ve(ve), loai='ho_so', het_han_luc=han,
                          du_lieu={'nguoi_id': nd_id, 'bao_cao_id': bc_id, 'ten': 'Gói / ; "x" %.zip', 'goi': GOI_VE}))
        for ve, nd_id, po_id in (('kc-chia-thieu', c['id_nv'], c['po_a']), ('kc-chia-khoa', c['id_khoa'], c['po_a']),
                                 ('kc-chia-xa-xem', c['id_nv'], c['po_x'])):
            p.add(M.DownloadTicket(bam=_bam_ve(ve), loai='zip_chia', het_han_luc=han,
                          du_lieu={'nguoi_id': nd_id, 'phien_ocr_id': po_id, 'ma_chia': '20261120_101010', 'phan': 'Lan',
                                   'goi': GOI_CHIA, 'thieu': [f'T{i}' for i in range(60)]}))
        p.commit()
    return c


HS_A = BC + '/{bc_a}/ho-so'
KC = [   # (tên, ai, đường, header, bên trả lời)
    ('ca_bang_range', 'nv', HS_A, {'Range': 'bytes=0-'}, 'rust'),                 # cả gói qua Range → 200, có nhật ký
    ('range_dao', 'nv', HS_A, {'Range': 'bytes=10-5'}, 'rust'),                   # b < a → cả gói
    ('range_cach', 'nv', HS_A, {'Range': 'BYTES = 3 - 4'}, 'rust'),
    ('range_rong', 'nv', HS_A, {'Range': 'bytes=-'}, 'rust'),
    ('range_don_vi_khac', 'nv', HS_A, {'Range': 'items=0-5'}, 'rust'),
    ('range_so_lon', 'nv', HS_A, {'Range': 'bytes=99999999999999999999-'}, 'python'),     # Python 416
    ('range_cuoi_lon', 'nv', HS_A, {'Range': 'bytes=-99999999999999999999'}, 'python'),   # Python 200 cả gói
    ('if_range_khop', 'nv', HS_A, {'Range': 'bytes=7-20', 'If-Range': '{etag}'}, 'rust'),
    ('if_range_ngay', 'nv', HS_A, {'Range': 'bytes=7-20', 'If-Range': 'Wed, 21 Oct 2015 07:28:00 GMT'}, 'rust'),
    ('ve_admin_giua', None, '/api/v1/tai-zip-ho-so/kc-admin', {'Range': 'bytes=3-'}, 'rust'),   # chưa có dòng nào → ghi
    ('ve_admin_giua_lai', None, '/api/v1/tai-zip-ho-so/kc-admin', {'Range': 'bytes=4-'}, 'rust'),  # cùng IP → không ghi
    ('ve_admin_ip_khac', None, '/api/v1/tai-zip-ho-so/kc-admin', {'Range': 'bytes=4-', 'X-Forwarded-For': '9.9.9.9'}, 'rust'),
    ('ve_bc_mat', None, '/api/v1/tai-zip-ho-so/kc-bc-mat', {}, 'rust'),
    ('ve_phan_tram', None, '/api/v1/tai-zip-ho-so/%6Bc-admin', {}, 'python'),     # Starlette giải %XX trong đường dẫn
    ('ve_rong', None, '/api/v1/tai-zip-ho-so/', {}, 'python'),
    ('chia_thieu', None, ZC + '/kc-chia-thieu', {'Range': 'bytes=0-9'}, 'rust'),
    ('ve_khoa_con_quyen', None, '/api/v1/tai-zip-ho-so/kc-khoa', {}, 'rust'),
    ('ve_xa_chi_xem', None, '/api/v1/tai-zip-ho-so/kc-xa-xem', {'Range': 'bytes=0-0'}, 'rust'),     # quyền xem là đủ
    ('chia_khoa_con_quyen', None, ZC + '/kc-chia-khoa', {}, 'rust'),
    ('chia_xa_chi_xem', None, ZC + '/kc-chia-xa-xem', {}, 'rust'),                                  # Chia cần quyền sửa
]


def _chay_kc(m, kh):
    c = _gieo_kc(m)
    ra = []
    for ten, ai, duong, dau, _ in KC:
        dau = {**c['h'][ai], **{k: v.replace('{etag}', c.get('etag', '')) for k, v in dau.items()}}
        r = kh.get(_dien(duong, c), headers=dau)
        if ten == 'ca_bang_range':
            c['etag'] = r.headers['etag']
        ra.append(r)
    anh = _anh(m)
    anh['ve_tai'].sort(key=lambda d: json.dumps(d, sort_keys=True))
    return ra, anh


def test_kiem_cheo_range_ve_la(may_bc):
    ra_py, anh_py = _chay_kc(may_bc, may_bc.py)
    ra_rs, anh_rs = _chay_kc(may_bc, may_bc.rs)
    lech = []
    for (ten, *_, mong), a, r in zip(KC, ra_py, ra_rs):
        if kq := _so_tra_loi(a, r, ()):
            lech.append(f'{ten}: {", ".join(kq[:6])}')
        if (ai := r.headers.get('x-banin-cua', 'python')) != mong:
            lech.append(f'{ten}: {ai} trả lời, mong {mong}')
    assert not lech, '\n'.join(lech)
    assert not (kq := _so_anh(anh_py, anh_rs)), '\n'.join(kq[:30])
    ten = {k[0]: r for k, r in zip(KC, ra_rs)}
    ca = ten['ca_bang_range'].content
    assert ten['ca_bang_range'].status_code == 200 and ten['range_dao'].content == ca and ten['range_cach'].content == ca[3:5]
    assert ten['if_range_khop'].status_code == 206 and ten['if_range_khop'].content == ca[7:21]
    assert ten['if_range_ngay'].status_code == 200 and ten['ve_bc_mat'].status_code == 404
    assert [ten[k].status_code for k in ('ve_khoa_con_quyen', 've_xa_chi_xem', 'chia_khoa_con_quyen', 'chia_xa_chi_xem')] == [404, 206, 404, 404]
    assert "filename*=UTF-8''G%C3%B3i%20/%20%3B%20%22x%22%20%25.zip" in ten['ve_admin_giua'].headers['content-disposition']
    with may_bc.engine.connect() as kn:
        dong = [(r[0], r[1], r[2]) for r in kn.execute(text(
            "SELECT sau ->> 'tu_byte', sau ->> 'ip', jsonb_array_length(coalesce(sau -> 'thieu_tep', '[]')) FROM nhat_ky "
            "WHERE hanh_dong = 'tai_zip' ORDER BY id"))]
    # từ byte 0 luôn ghi (Range cả gói, b < a, bytes=-, items=, -số lớn, If-Range ngày, vé %XX, Chia); từ giữa gói chỉ khi IP chưa có
    # dòng cho đúng thứ đó: BYTES 3-4 / If-Range khớp (đã có dòng) không ghi, vé admin từ 3 ghi, từ 4 cùng IP không, IP khác ghi
    assert [d[0] for d in dong] == ['0', '0', '0', '0', '0', '0', '3', '4', '0', '0', '0'], dong
    assert dong[7][1] == '9.9.9.9' and dong[-2][2] == 50, dong
