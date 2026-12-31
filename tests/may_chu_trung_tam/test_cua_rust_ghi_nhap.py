"""Tuyến máy quản trị đẩy dữ liệu lên (trung_tam/routers/nhap.py) qua cửa Rust (rust/crates/may_chu/src/tuyen_ghi/nhap.rs, nhap_tep.rs,
tuyen/nhap.rs) ghi CSDL + kho tệp đúng như máy chủ Python — cùng cách so với test_cua_rust_ghi.py (chạy lần lượt Python rồi cửa trên cùng
CSDL thử từ cùng dữ liệu gieo, so trả lời từng byte và ảnh chụp mọi bảng giữ id, so danh sách tệp trong kho). Ca bản Rust phải nhường
nằm trong chuỗi với mong = 'python'. Thêm một lượt `python -m trung_tam.day_len` thật trên cây "máy quản trị" giả (test_day_len_rust.mau)
tới máy chủ Python rồi tới cửa: CSDL + kho tệp + dòng in như nhau."""

import base64
import gzip
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from datetime import date
from pathlib import Path

import httpx
import pytest
from sqlalchemy import func, text

from trung_tam import mo_hinh as M
from trung_tam.cau_hinh import Config

from . import http_that, so_cua
from .test_cua_rust import Cua, _nhi_phan
from .test_cua_rust_ghi import GIO, B, _anh, _bo_dem, _dien, _gieo, _so_anh, _so_tra_loi, _tra_bo_dem, sessionmaker_
from .test_day_len import MA_DB, PHIEN_MAY, goc  # noqa: F401 — fixture dùng chung
from .test_day_len_rust import mau  # noqa: F401
from .test_day_len_so_don import so  # noqa: F401

ROOT = Path(__file__).resolve().parents[2]


class May:
    pass


@pytest.fixture(scope='module')
def may_nhap(engine_thu, url_thu, tmp_path_factory):
    """Máy chủ Python + cửa Rust bật mọi tuyến ghi, cùng CSDL thử và cùng thư mục kho tệp."""
    if not _nhi_phan():
        pytest.skip('chưa dựng nhị phân banin-may-chu (cargo build trong rust/)')
    if http_that.bat():
        pytest.skip('chế độ HTTP thật dùng máy chủ khác')
    tm = tmp_path_factory.mktemp('cua_rust_ghi_nhap')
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
        # Keep-alive hạn 1 giây (như test_cua_rust_ghi #1092): máy khách sống suốt module, khoảng nghỉ gieo/so ảnh giữa hai chuỗi
        # vượt hạn keep-alive của uvicorn (5 giây) thì yêu cầu ghi kế tiếp vỡ WinError 10053 (#716) nếu hạn pool dài hơn; tắt hẳn
        # thì cạn cổng ephemeral WinError 10048 (#729). Hạn 1 giây tránh cả hai.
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


def _sha(b):
    return hashlib.sha256(b).hexdigest()


def _to(thua, them=None):
    """Tờ bản đồ gửi lên: (sha256 của JSON gọn, base64 của gzip)."""
    b = json.dumps({'to': 't', 'thua': thua, **(them or {})}, ensure_ascii=False, separators=(',', ':')).encode()
    return _sha(b), base64.b64encode(gzip.compress(b, mtime=0)).decode()


TEP = {k: f'tep {k}'.encode() for k in ('s1', 's2', 's3', 's4', 'mat')}
S = {k: _sha(v) for k, v in TEP.items()}
S['s9'] = _sha(b'chua tai len')
MOI = b'noi dung tep moi'
S['moi'] = _sha(MOI)
TO5, TO5_MOI, TO6 = _to([{'so_thua': '1'}]), _to([{'so_thua': '1'}, {'so_thua': '2'}]), _to([], {'x': 1.5})
TO_NHAM = _to([{'so_thua': 9, 'so_khac': [2], 'dien_tich': 100.0}])     # #1115: 5_9 không có trong phân loại, 5_2 khớp diện tích
TO_SAI = _to([], {'thua': {}})


def _bang_trong(m):
    """TRUNCATE mọi bảng trước khi gieo (don_bang của _gieo chỉ DELETE): dòng gieo và dòng hai bản máy chủ thêm nằm trong bảng đúng thứ tự
    ghi ở cả hai lượt. Câu không ORDER BY (bộ đang dùng — ban_do.ap_bo / nhap.rs bo_dang_dung) trả theo vị trí vật lý của dòng; sau các module
    gieo hàng trăm lần (test_cua_rust_tho_tep) bảng đầy dòng chết, autovacuum dọn lúc nào thì dòng mới rơi vào chỗ đó → lượt Python và lượt
    cửa khác thứ tự 'xoa' của bo_ghi_de (01/12/2026)."""
    with m.engine.begin() as kn:
        if kn.execute(text('SELECT current_database()')).scalar() != m.ten:
            raise SystemExit('kết nối không ở CSDL thử — dừng, không xóa gì')
        kn.execute(text("SET LOCAL lock_timeout = '20s'"))
        http_that.cho_xoa_nhat_ky(kn)
        kn.execute(text('TRUNCATE ' + ', '.join(f'"{b.name}"' for b in M.Base.metadata.sorted_tables)))


def _gieo_nhap(m):
    """_gieo của test_cua_rust_ghi (trên bảng trống thật — _bang_trong) + kho tệp, phiên OCR có hồ sơ, bộ bản đồ (đang dùng + đã bỏ) có tờ,
    hồ sơ quét, cây tệp, mốc Tiến độ, quy chủ sửa trên máy chủ."""
    _bang_trong(m)
    c = _gieo(m)
    for f in m.kho.rglob('*'):
        if f.is_file():
            f.unlink()
    with sessionmaker_(m) as p:
        db0, admin, nv = c['db0'], c['id_admin'], c['id_nv']
        p.execute(M.Locality.__table__.update().where(M.Locality.id == db0).values(
            cau_hinh={'quy_doi_to': {'cu': {'12': '5'}}, 'so': [1.5, 2, 1e5, 0.1], 'ten': ['Tỉnh', 'Xã "P"']}))
        tep = {}
        for k, nd in TEP.items():
            t = M.FileRecord(sha256=S[k], co=len(nd))
            p.add(t)
            p.flush()
            tep[k] = t.id
            if k != 'mat':
                f = m.kho / S[k][:2] / S[k][2:4] / S[k]
                f.parent.mkdir(parents=True, exist_ok=True)
                f.write_bytes(nd)
        po = M.OcrSession(dia_ban_id=db0, ma='ocr_cu', manifest={'don_vi': 'Alpha', 'n': 1}, tong_ket={'ho_so': 1})
        p.add(po)
        p.flush()
        hs = M.Dossier(phien_ocr_id=po.id, ma='HS0', ket_qua={'ma_ho_so': 'HS0', 'so': 1})
        p.add(hs)
        p.flush()
        p.add_all([M.DossierFile(ho_so_id=hs.id, ten='HS0-GCN.pdf', tep_id=tep['s1'], so_trang=2),
                   M.DossierFile(ho_so_id=hs.id, ten='HS0-GT.pdf', tep_id=tep['s2'], so_trang=1)])
        bo = M.MapSet(dia_ban_id=db0, ma='nam', ten='Nam', mau='#e53935', chinh=True)
        bo_cu = M.MapSet(dia_ban_id=db0, ma='bo_cu', ten='Cũ', mau='#000', bo_luc=func.now())
        xoa_di = M.MapSet(dia_ban_id=db0, ma='xoa_di', ten='Xóa', mau='#333', thu_tu=3)
        p.add_all([bo, bo_cu, xoa_di,
                   M.MapSet(dia_ban_id=db0, ma='web_sua', ten='Web Sửa', mau='#222', thu_tu=1, sua_web_luc=func.now()),
                   M.MapSet(dia_ban_id=db0, ma='web_them', ten='Web Thêm', mau='#444', thu_tu=2, sua_web_luc=func.now()),
                   M.MapSet(dia_ban_id=db0, ma='bo_web', ten='Bỏ Web', mau='#555', bo_luc=func.now(), sua_web_luc=func.now())])
        p.flush()
        p.add(M.MapSheet(bo_id=xoa_di.id, so_to='1', sha256=TO6[0], noi_dung=b'y', so_thua=0))
        p.add_all([M.MapSheet(bo_id=bo.id, so_to='5', sha256=TO5[0], noi_dung=base64.b64decode(TO5[1]), so_thua=1,
                             goc={'nguon': 'DC5.dgn', 'xuat_luc': '', 'sha_nguon': '', 'loi': ''}),
                   M.MapSheet(bo_id=bo_cu.id, so_to='1', sha256=TO6[0], noi_dung=b'x', so_thua=0)])
        p.add_all([M.ScannedDossier(dia_ban_id=db0, loai='gcn', don_vi='Alpha', duong=d, tep_id=tep[k], nguoi_tao_id=nv)
                   for d, k in (('HS9/a.pdf', 's1'), ('cu.pdf', 's2'))])
        p.add(M.LocalityFile(dia_ban_id=db0, duong='dau_vao/excel/a.xlsx', tep_id=tep['s1'], nguoi_sua_id=nv))
        p.add(M.ProgressMilestone(dia_ban_id=db0, ngay=date(2026, 11, 1), du_lieu={'tong': {'a': 0}}))
        p.add(M.ParcelClassification(dia_ban_id=db0, tdp='', thu_tu_tdp=0, phien='p0', ma_to_thua='5_2', gia_tri={'Diện tích': '100'}))
        p.add_all([M.OwnerAssignmentEdit(dia_ban_id=db0, ma_to_thua=ma, gia_tri=g, nguoi_dung_id=n) for ma, g, n in (
            ('5_2', {'Tên chủ': 'Hai', 'luc': {'Tên chủ': '2026-11-02 08:00:00'}, 'TDP': 'Alpha', 'so': 1.0}, admin),
            ('5_10', {'Ghi chú': 'g'}, None), ('5_1', {'Tên chủ': 'Một'}, nv))])
        # danh sách đã làm của db1: một người vừa lưu trên máy chủ (dòng nhật ký 'nhap' có người) — lượt đẩy khác thì giữ bản máy chủ
        db1 = c['db1']
        p.add(M.DoneSource(dia_ban_id=db1, ten='web.xlsx', sheet='S1', so_dong=2))
        p.add_all([M.DoneRow(dia_ban_id=db1, dong=2, ma='AA 1', khoa_ma='aa 1', to_thua='1_1', chu='Một'),
                   M.DoneRow(dia_ban_id=db1, dong=3, ma='', to_thua='1_2', dia_chi='Xóm')])
        p.add(M.AuditLog(nguoi_dung_id=nv, dia_ban_id=db1, hanh_dong='nhap', doi_tuong='da_lam', doi_tuong_id=str(db1), sau={'so_dong': 2}))
        p.commit()
        c['po_cu'] = po.id
    return c


N = '/api/v1/nhap'
DB = N + '/dia-ban/{db0}'
PO = DB + '/phien-ocr/'


def _hs(ma, ket_qua, *tep):
    return {'ma': ma, 'ket_qua': ket_qua, 'tep': [{'ten': t, 'sha256': S[k], **({'so_trang': n} if n is not None else {})} for t, k, n in tep]}


def _tq(*cap):
    return [{'duong': d, 'sha256': S[k]} for d, k in cap]


BUOC = [
    # --- tệp
    B('thieu', 'admin', 'POST', N + '/tep/thieu', json={'sha256': [S['s9'], S['s1'], S['s9'], S['mat'], S['moi']]}),
    B('thieu_sai', 'admin', 'POST', N + '/tep/thieu', json={'sha256': [S['s9'], 'ABC', '']}),
    B('thieu_thieu_truong', 'admin', 'POST', N + '/tep/thieu', json={'x': 1}),
    B('thieu_dai', 'admin', 'POST', N + '/tep/thieu', json={'sha256': [S['s1']] * 2001}),
    B('thieu_so', 'admin', 'POST', N + '/tep/thieu', 'python', json={'sha256': [1]}),
    B('thieu_nv', 'nv', 'POST', N + '/tep/thieu', json={'sha256': []}),
    B('thieu_chua_dang_nhap', None, 'POST', N + '/tep/thieu', json={'sha256': []}),
    B('tep_moi', 'admin', 'PUT', N + '/tep/' + S['moi'], content=MOI),
    B('tep_lai', 'admin', 'PUT', N + '/tep/' + S['moi'], content=MOI),
    B('tep_rong', 'admin', 'PUT', N + '/tep/' + _sha(b''), content=b''),
    B('tep_sai_bam', 'admin', 'PUT', N + '/tep/' + S['s9'], content=b'khac'),
    B('tep_sha_sai_dang', 'admin', 'PUT', N + '/tep/abc', content=b'x'),
    B('tep_nv', 'nv', 'PUT', N + '/tep/' + S['s9'], content=b'chua tai len'),
    B('tep_chua_dang_nhap', None, 'PUT', N + '/tep/' + S['s9'], 'python', content=b'chua tai len'),
    B('tep_ma_hoa', 'admin', 'PUT', N + '/tep/%61bc', 'python', content=b'x'),
    # --- phiên OCR
    B('po_moi', 'admin', 'PUT', PO + 'ocr_moi', luu='po_moi',
      json={'manifest': {'don_vi': 'Alpha', 'x': 'a\u0001b', 'ds': [1, 2.50]}, 'tong_ket': {'ho_so': 1}}),
    B('po_khong_doi', 'admin', 'PUT', PO + 'ocr_moi', json={'manifest': {'ds': [1.0, 2.5], 'x': 'ab', 'don_vi': 'Alpha'}, 'tong_ket': {'ho_so': True}}),
    B('po_doi', 'admin', 'PUT', PO + 'ocr_moi', json={'tong_ket': {'ho_so': 2}, 'manifest': None}),
    B('po_cu', 'admin', 'PUT', PO + 'ocr_cu', json={}),
    B('po_hoa_gach', 'admin', 'PUT', PO + 'Phien_2026-11-24.b', json={'manifest': {}}),
    B('po_cham_cuoi', 'admin', 'PUT', PO + 'ocr.', json={}),
    B('po_dai', 'admin', 'PUT', PO + 'p' * 121, json={}),
    B('po_khong_db', 'admin', 'PUT', N + '/dia-ban/999999/phien-ocr/x', json={}),
    B('po_manifest_kieu', 'admin', 'PUT', PO + 'ocr_moi', 'python', json={'manifest': 5}),
    B('po_ma_hoa', 'admin', 'PUT', PO + 'ocr%20a', 'python', json={}),
    B('po_nv', 'nv', 'PUT', PO + 'ocr_moi', json={}),
    B('po_khong_than', 'admin', 'PUT', PO + 'ocr_moi', 'python'),
    # --- hồ sơ của phiên
    B('hs_them', 'admin', 'PUT', N + '/phien-ocr/{po_moi}/ho-so', json={'ho_so': [
        _hs('HS1', {'ma_ho_so': 'HS1', 'trang': [{'chu': 'x\u0002y'}], 'diem': 0.75}, ('HS1-GCN.pdf', 's1', 2), ('HS1-GT.pdf', 'moi', None)),
        _hs('HS2', {'a': 1})]}),
    B('hs_lai', 'admin', 'PUT', N + '/phien-ocr/{po_moi}/ho-so', json={'ho_so': [
        _hs('HS1', {'diem': 0.75, 'ma_ho_so': 'HS1', 'trang': [{'chu': 'xy'}]}, ('HS1-GCN.pdf', 's1', 5), ('HS1-GT.pdf', 'moi', None)),
        _hs('HS2', {'a': 1.0})]}),
    B('hs_sua', 'admin', 'PUT', N + '/phien-ocr/{po_moi}/ho-so', json={'ho_so': [
        _hs('HS1', {'ma_ho_so': 'HS1'}, ('HS1-GCN.pdf', 's3', 3), ('HS1-ANH.pdf', 's4', 0)), _hs('HS2', {'a': 1}, ('x.pdf', 's2', 1))]}),
    B('hs_cu', 'admin', 'PUT', N + '/phien-ocr/{po_cu}/ho-so', json={'ho_so': [
        _hs('HS0', {'so': 1, 'ma_ho_so': 'HS0'}, ('HS0-GCN.pdf', 's1', 9)), _hs('HS3', {})]}),
    B('hs_thieu', 'admin', 'PUT', N + '/phien-ocr/{po_moi}/ho-so', json={'ho_so': [_hs('HS4', {}, ('a.pdf', 's9', 1), ('b.pdf', 'mat', 1))]}),
    B('hs_trung', 'admin', 'PUT', N + '/phien-ocr/{po_moi}/ho-so', json={'ho_so': [_hs('HS5', {}), _hs('HS5', {})]}),
    B('hs_rong', 'admin', 'PUT', N + '/phien-ocr/{po_moi}/ho-so', json={'ho_so': []}),
    B('hs_khong_po', 'admin', 'PUT', N + '/phien-ocr/999999/ho-so', json={'ho_so': [_hs('HS6', {})]}),
    B('hs_so_chu', 'admin', 'PUT', N + '/phien-ocr/{po_moi}/ho-so', 'python', json={'ho_so': [{**_hs('HS7', {}, ('a.pdf', 's1', 1)),
                                                                                              'tep': [{'ten': 'a.pdf', 'sha256': S['s1'], 'so_trang': '2'}]}]}),
    B('hs_thieu_ket_qua', 'admin', 'PUT', N + '/phien-ocr/{po_moi}/ho-so', 'python', json={'ho_so': [{'ma': 'HS8'}]}),
    B('hs_nv', 'nv', 'PUT', N + '/phien-ocr/{po_moi}/ho-so', json={'ho_so': [_hs('HS9', {})]}),
    # --- mốc trang Tiến độ
    B('moc_them', 'admin', 'PUT', DB + '/tien-do-moc', json={'moc': {'2026-11-01': {'tong': {'a': 1}}, '2026-11-02': {'tong': {}, 'thon': {'A': [1.5]}}}}),
    B('moc_lai', 'admin', 'PUT', DB + '/tien-do-moc', json={'moc': {'2026-11-02': {'tong': {'b': 2}}}}),
    B('moc_rong', 'admin', 'PUT', DB + '/tien-do-moc', json={'moc': {}}),
    B('moc_thieu_tong', 'admin', 'PUT', DB + '/tien-do-moc', json={'moc': {'2026-11-03': {'tong': {}}, '2026-11-04': {'tong': 5}}}),
    B('moc_ngay_la', 'admin', 'PUT', DB + '/tien-do-moc', 'python', json={'moc': {'20261105': {'tong': {}}}}),
    B('moc_ngay_sai', 'admin', 'PUT', DB + '/tien-do-moc', 'python', json={'moc': {'2026-13-01': {'tong': {}}}}),
    B('moc_kieu', 'admin', 'PUT', DB + '/tien-do-moc', json={'moc': []}),
    B('moc_long', 'admin', 'PUT', DB + '/tien-do-moc', 'python', json={'moc': {'2026-11-06': 1}}),
    B('moc_khong_db', 'admin', 'PUT', N + '/dia-ban/999999/tien-do-moc', json={'moc': {}}),
    # --- danh sách đã làm
    B('dl_moi', 'admin', 'PUT', DB + '/da-lam', json={'ten': 'Đã làm.xlsx', 'sheet': 'Sheet1', 'dong': [
        {'dong': 5, 'ma': ' AA  01 ', 'to_thua': '1_1', 'chu': 'Ấ', 'dia_chi': None}, {'dong': 3, 'ma': 'UBND xã', 'to_thua': ''},
        {'dong': 4, 'ma': 0, 'to_thua': '2_1'}, {'dong': 5, 'ma': 'BB 2', 'x': 1}, {'dong': 7, 'ma': 'AA 01'}, {'dong': 8}]}),
    B('dl_lai', 'admin', 'PUT', DB + '/da-lam', json={'ten': 'Đã làm.xlsx', 'sheet': 'Sheet1', 'dong': []}),
    B('dl_giu', 'admin', 'PUT', N + '/dia-ban/{db1}/da-lam', json={'ten': 'may.xlsx', 'sheet': 'S1', 'dong': [{'dong': 2, 'ma': 'AA 1'}]}),
    B('dl_giong', 'admin', 'PUT', N + '/dia-ban/{db1}/da-lam', json={'ten': 'web.xlsx', 'sheet': 'S1', 'dong': [
        {'dong': 3, 'to_thua': '1_2', 'dia_chi': 'Xóm'}, {'dong': 2, 'ma': 'AA 1', 'to_thua': '1_1', 'chu': 'Một'}]}),
    B('dl_ghi_de', 'admin', 'PUT', N + '/dia-ban/{db2}/da-lam', json={'ten': 'a', 'sheet': 'b', 'dong': [{'dong': 1, 'ma': 'X 1'}], 'ghi_de': True}),
    B('dl_thieu_dong', 'admin', 'PUT', DB + '/da-lam', json={'ten': 'a', 'sheet': 'b', 'dong': [{'ma': 'X 1'}]}),
    B('dl_dong_null', 'admin', 'PUT', DB + '/da-lam', json={'ten': 'a', 'sheet': 'b', 'dong': [{'dong': None, 'ma': 'X 1'}]}),
    B('dl_dong_chu', 'admin', 'PUT', DB + '/da-lam', 'python', json={'ten': 'a', 'sheet': 'b', 'dong': [{'dong': '4', 'ma': 'X 1'}]}),
    B('dl_ma_so', 'admin', 'PUT', DB + '/da-lam', 'python', json={'ten': 'a', 'sheet': 'b', 'dong': [{'dong': 4, 'ma': 12}]}),
    B('dl_khong_dict', 'admin', 'PUT', DB + '/da-lam', 'python', json={'ten': 'a', 'sheet': 'b', 'dong': [1]}),
    B('dl_sai', 'admin', 'PUT', DB + '/da-lam', json={'ten': '', 'sheet': 'x' * 101, 'dong': {}}),
    B('dl_khong_db', 'admin', 'PUT', N + '/dia-ban/999999/da-lam', json={'ten': 'a', 'sheet': 'b', 'dong': []}),
    B('dl_nv', 'nv', 'PUT', DB + '/da-lam', json={'ten': 'a', 'sheet': 'b', 'dong': []}),
    # --- bản đồ
    B('to_khac', 'admin', 'POST', DB + '/ban-do/to-khac', json={'theo_bo': {'nam': {'5': TO5[0], '6': 'x', '7': TO5[0]}, 'bo_cu': {'1': 'y'},
                                                                           'khong': {'1': 'z'}, 'nam2': {}}}),
    B('to_khac_thieu', 'admin', 'POST', DB + '/ban-do/to-khac', json={}),
    B('to_khac_long', 'admin', 'POST', DB + '/ban-do/to-khac', 'python', json={'theo_bo': {'nam': {'5': 1}}}),
    B('to_khac_nv', 'nv', 'POST', DB + '/ban-do/to-khac', json={'theo_bo': {}}),
    B('to_khac_khong_db', 'admin', 'POST', N + '/dia-ban/999999/ban-do/to-khac', json={'theo_bo': {}}),
    B('to_them', 'admin', 'PUT', DB + '/ban-do/to', json={'to': [
        {'bo': 'nam', 'so_to': '6', 'sha256': TO6[0], 'noi_dung': TO6[1], 'goc': {'nguon': 'DC6.dgn', 'loi': 'l' * 301, 'khac': 'k'}},
        {'bo': 'nam', 'so_to': '7', 'sha256': TO5[0], 'noi_dung': TO5[1]}]}),
    B('to_goc', 'admin', 'PUT', DB + '/ban-do/to', json={'to': [{'bo': 'nam', 'so_to': '5', 'sha256': TO5[0], 'noi_dung': TO5[1],
                                                               'goc': {'nguon': 'DC5b.dgn'}}]}),
    B('to_goc_nhu_cu', 'admin', 'PUT', DB + '/ban-do/to', json={'to': [{'bo': 'nam', 'so_to': '5', 'sha256': TO5[0], 'noi_dung': TO5[1],
                                                                      'goc': {'loi': '', 'nguon': 'DC5b.dgn'}}]}),
    B('to_sua', 'admin', 'PUT', DB + '/ban-do/to', json={'to': [{'bo': 'nam', 'so_to': '5', 'sha256': TO5_MOI[0], 'noi_dung': TO5_MOI[1]},
                                                               {'bo': 'nam', 'so_to': '7', 'sha256': TO6[0], 'noi_dung': TO6[1], 'goc': {}}]}),
    B('to_lai', 'admin', 'PUT', DB + '/ban-do/to', json={'to': [{'bo': 'nam', 'so_to': '6', 'sha256': TO6[0], 'noi_dung': TO6[1]}]}),
    B('to_nham', 'admin', 'PUT', DB + '/ban-do/to', json={'to': [{'bo': 'nam', 'so_to': '5', 'sha256': TO_NHAM[0],
                                                               'noi_dung': TO_NHAM[1]}]}),
    B('to_bo_khong', 'admin', 'PUT', DB + '/ban-do/to', json={'to': [{'bo': 'bo_cu', 'so_to': '1', 'sha256': TO6[0], 'noi_dung': TO6[1]}]}),
    B('to_sha_sai', 'admin', 'PUT', DB + '/ban-do/to', json={'to': [{'bo': 'nam', 'so_to': '8', 'sha256': TO5[0], 'noi_dung': TO6[1]}]}),
    B('to_thua_sai', 'admin', 'PUT', DB + '/ban-do/to', json={'to': [{'bo': 'nam', 'so_to': '8', 'sha256': TO_SAI[0], 'noi_dung': TO_SAI[1]}]}),
    B('to_b64_sai', 'admin', 'PUT', DB + '/ban-do/to', 'python', json={'to': [{'bo': 'nam', 'so_to': '8', 'sha256': TO6[0], 'noi_dung': '!!'}]}),
    B('to_gzip_sai', 'admin', 'PUT', DB + '/ban-do/to', 'python',
      json={'to': [{'bo': 'nam', 'so_to': '8', 'sha256': TO6[0], 'noi_dung': base64.b64encode(b'xyz').decode()}]}),
    B('to_rong', 'admin', 'PUT', DB + '/ban-do/to', json={'to': []}),
    B('to_nhieu', 'admin', 'PUT', DB + '/ban-do/to', json={'to': [{'bo': 'nam', 'so_to': '8', 'sha256': TO6[0], 'noi_dung': TO6[1]}] * 41}),
    B('to_khong_db', 'admin', 'PUT', N + '/dia-ban/999999/ban-do/to', json={'to': [{'bo': 'nam', 'so_to': '8', 'sha256': TO6[0], 'noi_dung': TO6[1]}]}),
    # --- danh sách bộ
    B('bo_them', 'admin', 'PUT', DB + '/ban-do/bo', json={'chinh': 'nam', 'bo': [
        {'ma': 'nam', 'ten': 'Nam', 'mau': '#e53935', 'to': ['5', '6']}, {'ma': 'bac', 'ten': 'Bắc', 'mau': '#000', 'xa_cu': 'Bắc cũ'},
        {'ma': 'bo_web', 'ten': 'Bỏ Web', 'mau': '#555'}, {'ma': 'web_sua', 'ten': 'Khác', 'mau': '#222', 'to': []}]}),
    B('bo_lai', 'admin', 'PUT', DB + '/ban-do/bo', json={'chinh': 'nam', 'bo': [
        {'ma': 'nam', 'ten': 'Nam', 'mau': '#e53935', 'to': ['5', '6']}, {'ma': 'bac', 'ten': 'Bắc', 'mau': '#000', 'xa_cu': 'Bắc cũ'},
        {'ma': 'bo_web', 'ten': 'Bỏ Web', 'mau': '#555'}, {'ma': 'web_sua', 'ten': 'Khác', 'mau': '#222', 'to': []}]}),
    B('bo_ghi_de', 'admin', 'PUT', DB + '/ban-do/bo', json={'chinh': 'web_sua', 'ghi_de': True, 'bo': [
        {'ma': 'web_sua', 'ten': 'Khác', 'mau': '#222'}, {'ma': 'nam', 'ten': 'Nam', 'mau': '#e53935', 'xa_cu': None, 'to': []}]}),
    B('bo_trung', 'admin', 'PUT', DB + '/ban-do/bo', json={'bo': [{'ma': 'a', 'ten': 'A', 'mau': '#1'}, {'ma': 'a', 'ten': 'B', 'mau': '#2'}]}),
    B('bo_chinh_sai', 'admin', 'PUT', DB + '/ban-do/bo', json={'chinh': 'x', 'bo': [{'ma': 'a', 'ten': 'A', 'mau': '#1'}]}),
    B('bo_ma_sai', 'admin', 'PUT', DB + '/ban-do/bo', 'python', json={'bo': [{'ma': 'A', 'ten': 'A', 'mau': '#1'}]}),
    B('bo_nhieu', 'admin', 'PUT', DB + '/ban-do/bo', json={'bo': [{'ma': f'b{i}', 'ten': 'A', 'mau': '#1'} for i in range(101)]}),
    B('bo_thieu', 'admin', 'PUT', DB + '/ban-do/bo', json={'chinh': None}),
    B('bo_nv', 'nv', 'PUT', DB + '/ban-do/bo', json={'bo': []}),
    B('bo_khong_db', 'admin', 'PUT', N + '/dia-ban/999999/ban-do/bo', json={'bo': []}),
    # --- hồ sơ quét
    B('hq_them', 'admin', 'PUT', DB + '/ho-so-quet', json={'loai': 'gcn', 'don_vi': ' Alpha ', 'tep': _tq(
        ('HS9/a.pdf', 's1'), ('HS9\\b.pdf', 'moi'), ('/HS9/./a.pdf', 's3'))}),
    B('hq_thay', 'admin', 'PUT', DB + '/ho-so-quet', json={'don_vi': 'Alpha', 'bo_khac': True, 'tep': _tq(('HS9/a.pdf', 's3'), ('HS9/b.pdf', 'moi'))}),
    B('hq_lai', 'admin', 'PUT', DB + '/ho-so-quet', json={'don_vi': 'Alpha', 'tep': _tq(('HS9/a.pdf', 's3'))}),
    B('hq_ddk', 'admin', 'PUT', DB + '/ho-so-quet', json={'loai': 'ddk', 'don_vi': 'Beta', 'tep': _tq(('x/don.pdf', 's4'))}),
    B('hq_rong', 'admin', 'PUT', DB + '/ho-so-quet', json={'don_vi': 'Gamma', 'tep': []}),
    B('hq_thieu', 'admin', 'PUT', DB + '/ho-so-quet', json={'don_vi': 'Alpha', 'tep': _tq(('a.pdf', 's9'))}),
    B('hq_don_vi_sai', 'admin', 'PUT', DB + '/ho-so-quet', json={'don_vi': 'a/b', 'tep': _tq(('a.pdf', 's9'))}),
    B('hq_loai_sai', 'admin', 'PUT', DB + '/ho-so-quet', json={'loai': 'x', 'don_vi': 'Alpha', 'tep': []}),
    B('hq_duong_sai', 'admin', 'PUT', DB + '/ho-so-quet', 'python', json={'don_vi': 'Alpha', 'tep': _tq(('../a.pdf', 's1'))}),
    B('hq_khong_db', 'admin', 'PUT', N + '/dia-ban/999999/ho-so-quet', json={'don_vi': 'Alpha', 'tep': []}),
    # --- cây tệp của địa bàn
    B('td_them', 'admin', 'PUT', DB + '/tep', json={'tep': _tq(('dau_vao/excel/a.xlsx', 's1'), ('dau_vao\\excel\\b.xlsx', 's2'), ('dau_vao/excel/b.xlsx', 's2'))}),
    B('td_thay', 'admin', 'PUT', DB + '/tep', json={'tep': _tq(('dau_vao/excel/a.xlsx', 's3')), 'ghi_de_bao_cao_ngay': True}),
    B('td_lai', 'admin', 'PUT', DB + '/tep', json={'tep': _tq(('dau_vao/excel/a.xlsx', 's3'))}),
    B('td_bao_cao_ngay', 'admin', 'PUT', DB + '/tep', 'python', json={'tep': _tq(('bao_cao_ngay/BAO_CAO.xlsx', 's4'))}),
    B('td_thieu', 'admin', 'PUT', DB + '/tep', json={'tep': _tq(('a.xlsx', 's9'), ('b.xlsx', 'mat'))}),
    B('td_rong', 'admin', 'PUT', DB + '/tep', json={'tep': []}),
    B('td_duong_sai', 'admin', 'PUT', DB + '/tep', 'python', json={'tep': _tq(('C:/a.xlsx', 's1'))}),
    B('td_nv', 'nv', 'PUT', DB + '/tep', json={'tep': _tq(('a.xlsx', 's1'))}),
    # --- hai tuyến đọc
    B('kb', 'admin', 'GET', N + '/dia-ban?ma=bac_ninh/cam_ly'),
    B('kb_cat_trang', 'admin', 'GET', N + '/dia-ban?ma=%20hue/d%20'),
    B('kb_khong', 'admin', 'GET', N + '/dia-ban?ma=khong'),
    B('kb_thieu', 'admin', 'GET', N + '/dia-ban'),
    B('kb_nv', 'nv', 'GET', N + '/dia-ban?ma=bac_ninh/cam_ly'),
    B('qcs', 'admin', 'GET', DB + '/ban-do/quy-chu-sua'),
    B('qcs_trong', 'admin', 'GET', N + '/dia-ban/{db1}/ban-do/quy-chu-sua'),
    B('qcs_khong_db', 'admin', 'GET', N + '/dia-ban/999999/ban-do/quy-chu-sua'),
    B('qcs_nv', 'nv', 'GET', DB + '/ban-do/quy-chu-sua'),
]

#: tuyến ghi của cửa mà chuỗi này phủ (test_cua_rust_ghi bỏ qua khi kiểm "mọi tuyến đã được bản Rust làm").
TUYEN = {('POST', '/api/v1/nhap/tep/thieu'), ('PUT', '/api/v1/nhap/tep/{ma}'), ('PUT', '/api/v1/nhap/dia-ban/{id}/phien-ocr/{ten}'),
         ('PUT', '/api/v1/nhap/phien-ocr/{id}/ho-so'), ('PUT', '/api/v1/nhap/dia-ban/{id}/tien-do-moc'),
         ('PUT', '/api/v1/nhap/dia-ban/{id}/ban-do/bo'), ('POST', '/api/v1/nhap/dia-ban/{id}/ban-do/to-khac'), ('PUT', '/api/v1/nhap/dia-ban/{id}/ban-do/to'),
         ('PUT', '/api/v1/nhap/dia-ban/{id}/ho-so-quet'), ('PUT', '/api/v1/nhap/dia-ban/{id}/tep'), ('PUT', '/api/v1/nhap/dia-ban/{id}/da-lam')}


def _kho(m):
    return sorted(str(f.relative_to(m.kho)) for f in m.kho.rglob('*') if f.is_file())


def _chay(m, kh):
    c = _gieo_nhap(m)
    ra = []
    for b in BUOC:
        dau = {**c['h'][b['ai']], **b['kw'].get('headers', {})}
        kw = {k: _dien(v, c) for k, v in b['kw'].items() if k != 'headers'}
        r = kh.request(b['pt'], _dien(b['duong'], c), headers=dau, **kw)
        if b['luu']:
            assert r.status_code == 200, (b['ten'], r.status_code, r.text[:500])
            c[b['luu']] = r.json()['id']
        ra.append(r)
    return ra, _anh(m), _kho(m)


def _mau_duong(d):
    d = re.sub(r'\{(db\d|po_\w+)\}|(?<=/)\d+(?=/|$)', '{id}', d.split('?')[0])
    d = re.sub(r'/tep/[0-9a-f]{64}$', '/tep/{ma}', d)
    return re.sub(r'/phien-ocr/(?!\{id\})[^/]+$', '/phien-ocr/{ten}', d)


def _lech_chuoi(ra_py, ra_rs):
    """Bước nào trong chuỗi lệch py/rs (mã/header/thân đã chuẩn hóa) — để quyết định chạy lại."""
    return [b['ten'] for b, a, r in zip(BUOC, ra_py, ra_rs) if _so_tra_loi(a, r, b['bo'])]


def test_chuoi_nhap_trung_ban_python(may_nhap):
    # Kiểm #730/#731 đỏ ở chuỗi này (một lượt lệch dạng {'ok': False, 'code': 'excel_com_ket'}
    # có/không 'only_detail' — chuỗi đó không tồn tại nguyên văn trong repo, sinh từ trạng thái
    # Excel COM kẹt lúc chạy; #731 huỷ giữa chừng không traceback). Lệch py/rs thì chạy lại
    # cả cặp một lần từ dữ liệu gieo mới: flake theo thời gian/trạng thái máy tự hết, lệch
    # parity thật lặp lại và assert dưới in nguyên bước lệch.
    for luot in (1, 2):
        ra_py, anh_py, kho_py = _chay(may_nhap, may_nhap.py)
        ra_rs, anh_rs, kho_rs = _chay(may_nhap, may_nhap.rs)
        if luot == 1 and _lech_chuoi(ra_py, ra_rs):
            continue
        break
    lech = []
    for b, a, r in zip(BUOC, ra_py, ra_rs):
        if kq := _so_tra_loi(a, r, b['bo']):
            lech.append(f'{b["ten"]}: {", ".join(kq[:6])}')
        if not kq and GIO.sub('GIỜ', a.text) != GIO.sub('GIỜ', r.text):
            lech.append(f'{b["ten"]}: thân khác byte')
        ai = r.headers.get('x-banin-cua', 'python')
        if ai != b['mong']:
            lech.append(f'{b["ten"]}: {ai} trả lời, mong {b["mong"]}')
    assert not lech, '\n'.join(lech)
    assert not (kq := _so_anh(anh_py, anh_rs)), '\n'.join(kq[:30])
    assert kho_py == kho_rs and S['moi'] in ''.join(kho_rs)
    assert {r.status_code for r in ra_rs} >= {200, 401, 403, 404, 409, 422}
    da_lam = {(b['pt'], _mau_duong(b['duong'])) for b, r in zip(BUOC, ra_rs) if r.headers.get('x-banin-cua') == 'rust' and r.status_code < 300}
    assert TUYEN <= da_lam, TUYEN - da_lam
    bang = set(re.findall(r'tuyen_ghi!\(\s*(\w+),\s*"(/api/v1/nhap/[^"]+)"', (ROOT / 'rust/crates/may_chu/src/tuyen_ghi/mod.rs').read_text('utf-8')))
    from .test_cua_rust_nhap_con_lai import TUYEN as CON_LAI      # sổ / bảng / báo cáo / Bước 1: test_cua_rust_nhap_con_lai.py
    from .test_cua_rust_nhap_dia_ban_don import TUYEN as DB_DON   # khai báo địa bàn, sổ đơn: test_cua_rust_nhap_dia_ban_don.py
    assert bang == TUYEN | CON_LAI | {x for x in DB_DON if x[1].startswith('/api/v1/nhap/')}
    # số liệu chính của chuỗi
    j = {b['ten']: r.json() for b, r in zip(BUOC, ra_rs) if r.headers.get('content-type', '').startswith('application/json')}
    assert j['thieu'] == {'thieu': [S['s9'], S['mat'], S['moi']]}
    assert (j['tep_moi']['moi'], j['tep_lai']['moi'], j['tep_sai_bam']['ma']) == (True, False, 'sai_sha256')
    assert (j['hs_them'], j['hs_lai'], j['hs_sua']) == ({'them': 2, 'sua': 0, 'khong_doi': 0}, {'them': 0, 'sua': 0, 'khong_doi': 2},
                                                       {'them': 0, 'sua': 2, 'khong_doi': 0})
    assert j['to_khac'] == {'khac': {'nam': ['6', '7']}} and j['to_them'] == {'them': 2, 'sua': 0, 'khong_doi': 0, 'canh_bao_nham_so_thua': {'so': 0, 'ds': []}}   # hậu kiểm #1115 luôn có trong kết quả (cả hai bản), rỗng khi không nhầm
    assert j['hq_them'] == {'them': 1, 'thay': 0, 'giu': 1, 'bo': 0} and j['hq_thay'] == {'them': 0, 'thay': 1, 'giu': 1, 'bo': 1}
    assert j['bo_them'] == {'them': ['bac'], 'sua': [], 'xoa': ['xoa_di'], 'xoa_to': 1, 'giu_may_chu': [
        {'ma': 'web_them', 'ten': 'Web Thêm', 'ly_do': 'them'}, {'ma': 'bo_web', 'ten': 'Bỏ Web', 'ly_do': 'bo'},
        {'ma': 'web_sua', 'ten': 'Web Sửa', 'ly_do': 'sua'}]}
    assert j['bo_ghi_de']['sua'] == ['web_sua', 'nam'] and j['bo_ghi_de']['xoa_to'] == 2
    assert j['moc_them'] == {'them': 1, 'giu': 1} and j['td_them'] == {'them': 1, 'thay': 0, 'giu': 2}


def test_bo_bi_xoa_theo_id_khong_theo_vi_tri_dong(may_nhap):
    """PUT …/ban-do/bo: thứ tự 'xoa' theo id bộ ở cả hai bản, kể cả khi vị trí dòng trong bảng khác thứ tự id (chèn 'xb' trước 'xa' mang
    id nhỏ hơn). Trước 01/12/2026 câu bộ đang dùng không ORDER BY ở cả hai bản: thứ tự theo vị trí dòng."""
    m = may_nhap
    ra = []
    for kh in (m.py, m.rs):
        c = _gieo_nhap(m)
        with sessionmaker_(m) as p:
            xa, xb = (p.execute(text("SELECT nextval('bo_ban_do_id_seq')")).scalar() for _ in range(2))
            for i, ma in ((xb, 'xb'), (xa, 'xa')):
                p.add(M.MapSet(id=i, dia_ban_id=c['db0'], ma=ma, ten=ma, mau='#111'))
                p.flush()
            p.commit()
            assert list(p.execute(text("SELECT ma FROM bo_ban_do WHERE ma IN ('xa', 'xb') ORDER BY ctid")).scalars()) == ['xb', 'xa']
        r = kh.put(_dien(DB + '/ban-do/bo', c), headers=c['h']['admin'], json={'chinh': 'nam', 'ghi_de': True, 'bo': [{'ma': 'nam', 'ten': 'Nam', 'mau': '#e53935'}]})
        assert r.status_code == 200, r.text
        ra.append(r)
    assert ra[1].headers.get('x-banin-cua') == 'rust'
    assert ra[0].json()['xoa'] == ra[1].json()['xoa'] == ['xoa_di', 'web_sua', 'web_them', 'xa', 'xb']


@pytest.mark.parametrize('lenh', ['py', 'rs'])
def test_day_len_that_qua_cua_ghi_nhu_python(may_nhap, mau, tmp_path, lenh):  # noqa: F811
    """Một lượt day_len thật (cùng cây "máy quản trị" giả, cùng tham số) tới máy chủ Python rồi tới cửa (tuyến ghi bật): CSDL (giữ id), kho
    tệp, dòng in như nhau. `lenh` = bản day_len chạy ở máy quản trị (Python / `banin day-len`)."""
    from test_banin_lenh import nhi_phan
    if lenh == 'rs' and not nhi_phan():
        pytest.skip('chưa dựng nhị phân banin')
    m = may_nhap
    kq = []
    nhat_ky_cua = m.tm / 'cua.log'
    for goc_url in (f'http://127.0.0.1:{m.cong_py}', m.cua.goc):
        dau_log = len(nhat_ky_cua.read_bytes()) if nhat_ky_cua.exists() else 0
        _bang_trong(m)
        c = _gieo(m)
        for f in m.kho.rglob('*'):
            if f.is_file():
                f.unlink()
        noi = tmp_path / 'chay'
        if noi.exists():
            shutil.rmtree(noi)
        shutil.copytree(mau, noi)
        env = {k: v for k, v in os.environ.items() if not k.startswith(('BANIN_LENH_RUST', 'TRUNG_TAM_PHIEN'))}
        env.update({'TRUNG_TAM_PHIEN': c['h']['admin']['Authorization'].split(' ', 1)[1], 'GTDD_DATA_ROOT': str(noi), 'PYTHONIOENCODING': 'utf-8'})
        cmd = [sys.executable, '-X', 'utf8', '-m', 'trung_tam.day_len'] if lenh == 'py' else [nhi_phan(), 'day-len']
        r = subprocess.run([*cmd, MA_DB, '--may-chu', goc_url, '--goc', str(noi), '--phien', PHIEN_MAY, '--don-ddk', 'Thôn A',
                            '--ho-so-quet', 'Thôn A', '--tep', 'dau_vao/excel', 'bao_cao_ngay'],
                           cwd=ROOT, env=env, capture_output=True, timeout=600)
        ra = r.stdout.decode('utf-8').replace('\r\n', '\n')
        kq.append((r.returncode, ra, _anh(m), _kho(m)))
    # lượt qua cửa: tuyến /nhap/ nào bản Rust nhường thì có dòng trong nhật ký cửa — chỉ cây tệp có file bao_cao_ngay/ (hẹn đồng bộ nền)
    nhuong = [d for d in nhat_ky_cua.read_bytes()[dau_log:].decode('utf-8', errors='replace').splitlines() if '/nhap/' in d and 'nhường' in d]
    assert nhuong and all('bao_cao_ngay' in d for d in nhuong), nhuong
    (ma, ra, anh, kho), (ma2, ra2, anh2, kho2) = kq
    assert ma == 0 and 'Xong: đã đẩy hết.' in ra, ra
    assert (ma2, ra2) == (ma, ra)
    assert not (lech := _so_anh(anh, anh2)), '\n'.join(lech[:30])
    assert kho2 == kho and len(kho) >= 5
