"""Tuyến tệp của trang máy thợ (routers/tho.py) qua cửa Rust đúng như bản Python: đưa tệp đã tải lên địa bàn vào hồ sơ quét chờ OCR (`PUT
/dia-ban/{id}/ho-so-quet` — rust/crates/may_chu/src/tuyen_ghi/tho_cay.rs) và vào cây tệp bộ bản đồ (`PUT /dia-ban/{id}/ban-do/dgn`), tải
một file của cây tệp (`GET /dia-ban/{id}/tep/tai`, mỗi lượt một dòng nhật ký — src/tep/tho.rs), ảnh cắt dòng mã của kế hoạch đổi tên (`GET
/viec/{id}/anh/{sha256}`).

Mỗi ca gieo lại CSDL + kho tệp (test_cua_rust_ghi_nhap._gieo_nhap, thêm tệp đã tải lên địa bàn, việc đổi tên có kế hoạch, cây tệp), gọi một
lần thẳng Python rồi một lần qua cửa (`rust ghi *`), so mã, header, thân (từng byte khi bỏ giờ) và ảnh chụp mọi bảng giữ id. Ca bản Rust phải
nhường nằm trong bảng với bên mong = 'python'. Bỏ qua khi chưa dựng nhị phân banin-may-chu hay đang chạy ở chế độ HTTP thật."""

import os
import re
import time
from pathlib import Path

import pytest
from sqlalchemy import select

from trung_tam import mo_hinh as M

from .test_cua_rust import _phien
from .test_cua_rust_ghi import GIO, _anh, _so_anh, _so_tra_loi, sessionmaker_
from .test_cua_rust_ghi_nhap import S, _gieo_nhap, may_nhap  # noqa: F401 — fixture máy chủ Python + cửa `rust ghi *`

GOC = Path(__file__).resolve().parents[2]
TUYEN = {('PUT', '/api/v1/dia-ban/{id}/ho-so-quet'), ('PUT', '/api/v1/dia-ban/{id}/ban-do/dgn'), ('GET', '/api/v1/dia-ban/{id}/tep/tai'),
         ('GET', '/api/v1/viec/{id}/anh/{chu}')}


def _gieo_tho(m):
    """_gieo_nhap + tệp đã tải lên địa bàn db0 (s1, s2, s3; 'mat' có dòng mà không có trong kho) và db1 (s4), cây tệp có danh sách phân
    loại / tên có dấu / tệp mất / một file .dgn của bộ 'nam', việc đọc mã có kế hoạch (ảnh s3, ảnh 'mat'), việc kế hoạch dạng lạ."""
    c = _gieo_nhap(m)
    db0, db1 = c['db0'], c['db1']
    with sessionmaker_(m) as p:
        tep = dict(p.execute(select(M.FileRecord.sha256, M.FileRecord.id)).all())
        p.add_all([M.UploadedFile(dia_ban_id=d, tep_id=tep[S[k]], nguoi_dung_id=c['id_nv']) for d, k in (
            (db0, 's1'), (db0, 's2'), (db0, 's3'), (db0, 'mat'), (db1, 's4'))])
        p.add_all([M.LocalityFile(dia_ban_id=db0, duong=d, tep_id=tep[S[k]]) for d, k in (
            ('dot/p1/phan_loai/PHAN_LOAI_DAT.xlsx', 's2'), ('dau_vao/excel/Tờ "a" b.xlsx', 's3'), ('dau_vao/excel/mat.xlsx', 'mat'),
            ('dau_vao/ban_do/nam/DC5.dgn', 's1'))])
        ke_hoach = {'ke_hoach': [{'anh': S['s3'], 'ten': 'a.pdf'}, {'anh': None}, {'x': 1}, {'anh': S['mat']}, {'anh': S['s1'].upper()}]}
        v = [M.Job(dia_ban_id=db0, loai='doi_ten_doc', trang_thai='xong', ket_qua=ke_hoach),
             M.Job(dia_ban_id=db0, loai='doi_ten_doc', trang_thai='xong', ket_qua=None),
             M.Job(dia_ban_id=db0, loai='doi_ten_doc', trang_thai='xong', ket_qua={'ke_hoach': {'anh': S['s3']}}),
             M.Job(dia_ban_id=db1, loai='doi_ten_doi', trang_thai='xong', ket_qua=ke_hoach)]
        p.add_all(v)
        dt = _phien(p, p.get(M.User, c['id_nv']), 'android', chi_dien_thoai=True)        # phiên chỉ điện thoại (BM-5)
        c['h']['dt'] = {'Authorization': f'Bearer {dt["chuoi"]}'}
        p.commit()
        c.update({f'viec{i}': x.id for i, x in enumerate(v)})
    c.update({f'S_{k}': v for k, v in S.items()})
    c['S_HOA'] = S['s1'].upper()
    return c


def _goi(m, kh, ai, pt, duong, than, dau, luc):
    """Gieo, đặt cùng giờ sửa `luc` cho mọi tệp kho (ETag / Last-Modified của hai lượt so được; trong vòng một giờ nên FileStore.open_file không
    đặt lại), gọi một yêu cầu → (trả lời, ảnh chụp bảng)."""
    c = _gieo_tho(m)
    for f in m.kho.rglob('*'):
        if f.is_file():
            os.utime(f, (luc, luc))
    kw = {'headers': {**c['h'][ai], **dau}}
    if than is not None:
        kw['json'] = than
    r = kh.request(pt, duong.format(**c), **kw)
    return r, _anh(m)


H = '/api/v1/dia-ban/{db0}/ho-so-quet'
D = '/api/v1/dia-ban/{db0}/ban-do/dgn'
T = '/api/v1/dia-ban/{db0}/tep/tai?duong='
A = '/api/v1/viec/{viec0}/anh/'


def _t(duong, sha='s3', **kw):
    return {'duong': duong, 'sha256': S[sha], **kw}


def _g(ten, sha='s3'):
    return {'ten': ten, 'sha256': S[sha]}


# (tên, người gọi, phương thức, đường dẫn, thân, header thêm, mã mong, bên mong)
CA = [
    # --- hồ sơ quét chờ OCR
    ('hsq_them_thay_giu', 'nv', 'PUT', H, {'don_vi': 'Alpha', 'tep': [
        _t('HS1/a.pdf'), _t('HS9/a.pdf', 's1'), _t('cu.pdf'), _t('\\HS2\\b.pdf', co=5), _t('./HS1//a.pdf', 's2')]}, {}, 200, 'rust'),
    ('hsq_chi_giu', 'nv', 'PUT', H, {'don_vi': 'Alpha', 'tep': [_t('HS9/a.pdf', 's1')]}, {}, 200, 'rust'),
    ('hsq_ddk_don_vi_moi', 'admin', 'PUT', H, {'loai': 'ddk', 'don_vi': 'Beta', 'tep': [_t('Đ 1/don.pdf'), _t('Đ 1/gt.jpg', 's1')]}, {}, 200, 'rust'),
    ('hsq_ten_don_vi_chuan', 'nv', 'PUT', H, {'don_vi': '  alpha   moi ', 'tep': [_t('a.pdf')]}, {}, 200, 'rust'),
    ('hsq_don_vi_sai', 'nv', 'PUT', H, {'don_vi': 'a/b', 'tep': [_t('a.pdf')]}, {}, 422, 'rust'),
    ('hsq_thieu_tep_dia_ban_khac', 'nv', 'PUT', H, {'don_vi': 'Alpha', 'tep': [_t('a.pdf', 's4'), _t('b.pdf', 's9'), _t('c.pdf')]}, {}, 409, 'rust'),
    ('hsq_thieu_tep_mat_khoi_kho', 'nv', 'PUT', H, {'don_vi': 'Alpha', 'tep': [_t('a.pdf', 'mat')]}, {}, 409, 'rust'),
    ('hsq_than_sai', 'nv', 'PUT', H, {'loai': 'x', 'tep': []}, {}, 422, 'rust'),
    ('hsq_don_vi_qua_dai', 'nv', 'PUT', H, {'don_vi': 'x' * 201, 'tep': [_t('a.pdf')]}, {}, 422, 'rust'),
    ('hsq_chi_xem', 'xem', 'PUT', H, {'don_vi': 'Alpha', 'tep': [_t('a.pdf')]}, {}, 403, 'rust'),
    ('hsq_khong_quyen', 'nv2', 'PUT', H, {'don_vi': 'Alpha', 'tep': [_t('a.pdf')]}, {}, 403, 'rust'),
    ('hsq_chua_dang_nhap', None, 'PUT', H, {'don_vi': 'Alpha', 'tep': [_t('a.pdf')]}, {}, 401, 'rust'),
    ('hsq_dia_ban_khong_co', 'admin', 'PUT', '/api/v1/dia-ban/999999/ho-so-quet', {'don_vi': 'Alpha', 'tep': [_t('a.pdf')]}, {}, 404, 'rust'),
    ('hsq_khoa_tho', 'tho', 'PUT', H, {'don_vi': 'Alpha', 'tep': [_t('a.pdf')]}, {}, 403, 'rust'),
    ('hsq_dien_thoai', 'dt', 'PUT', H, {'don_vi': 'Alpha', 'tep': [_t('a.pdf')]}, {}, 403, 'rust'),
    ('hsq_duong_dan_sai', 'nv', 'PUT', H, {'don_vi': 'Alpha', 'tep': [_t('a.pdf'), _t('../b.pdf')]}, {}, 422, 'python'),
    ('hsq_co_am', 'nv', 'PUT', H, {'don_vi': 'Alpha', 'tep': [_t('a.pdf', co=-1)]}, {}, 422, 'python'),
    ('hsq_sha_sai_dang', 'nv', 'PUT', H, {'don_vi': 'Alpha', 'tep': [{'duong': 'a.pdf', 'sha256': 'X'}]}, {}, 422, 'python'),
    # --- file .dgn của bộ bản đồ
    ('dgn_them_thay', 'admin', 'PUT', D, {'bo': 'nam', 'tep': [_g('DC5.dgn'), _g('  Tờ 6.DGN ', 's1'), _g('DC7.dgn', 's2')]}, {}, 200, 'rust'),
    ('dgn_giu', 'admin', 'PUT', D, {'bo': 'nam', 'tep': [_g('DC5.dgn', 's1')]}, {}, 200, 'rust'),
    ('dgn_bo_da_bo', 'admin', 'PUT', D, {'bo': 'bo_cu', 'tep': [_g('a.dgn')]}, {}, 422, 'rust'),
    ('dgn_bo_khong_co', 'admin', 'PUT', D, {'bo': 'khong', 'tep': [_g('a.dgn')]}, {}, 422, 'rust'),
    ('dgn_ten_sai', 'admin', 'PUT', D, {'bo': 'nam', 'tep': [_g('a.pdf'), _g('.an.dgn'), _g('a/b.dgn'), _g('c:.dgn'), _g('ok.dgn')]}, {}, 422, 'rust'),
    ('dgn_thieu_tep', 'admin', 'PUT', D, {'bo': 'nam', 'tep': [_g('a.dgn', 's4')]}, {}, 409, 'rust'),
    ('dgn_than_sai', 'admin', 'PUT', D, {'bo': '', 'tep': []}, {}, 422, 'rust'),
    ('dgn_nhan_vien', 'nv', 'PUT', D, {'bo': 'nam', 'tep': [_g('a.dgn')]}, {}, 403, 'rust'),
    ('dgn_chua_dang_nhap', None, 'PUT', D, {'bo': 'nam', 'tep': [_g('a.dgn')]}, {}, 401, 'rust'),
    ('dgn_dia_ban_khong_co', 'admin', 'PUT', '/api/v1/dia-ban/999999/ban-do/dgn', {'bo': 'nam', 'tep': [_g('a.dgn')]}, {}, 404, 'rust'),
    ('dgn_khoa_tho', 'tho', 'PUT', D, {'bo': 'nam', 'tep': [_g('a.dgn')]}, {}, 403, 'rust'),
    ('dgn_loi_long', 'admin', 'PUT', D, {'bo': 'nam', 'tep': [{'ten': 'a.dgn'}]}, {}, 422, 'python'),
    # --- tải file của cây tệp
    ('tai_excel', 'nv', 'GET', T + 'dau_vao/excel/a.xlsx', None, {}, 200, 'rust'),
    ('tai_ten_co_dau', 'xem', 'GET', T + 'dau_vao/excel/T%E1%BB%9D%20%22a%22%20b.xlsx', None, {}, 200, 'rust'),
    ('tai_phan_loai_khong_phu', 'nv', 'GET', T + 'dot/p1/phan_loai/PHAN_LOAI_DAT.xlsx&phu_quy_chu=false', None, {}, 200, 'rust'),
    ('tai_phu_tep_khac', 'nv', 'GET', T + 'dau_vao/excel/a.xlsx&phu_quy_chu=true', None, {}, 200, 'rust'),
    ('tai_khong_co_file', 'nv', 'GET', T + 'dau_vao/excel/khong.xlsx', None, {}, 404, 'rust'),
    ('tai_khong_chuan_duong', 'nv', 'GET', T + '/dau_vao/excel/a.xlsx', None, {}, 404, 'rust'),
    ('tai_khong_quyen', 'nv2', 'GET', T + 'dau_vao/excel/a.xlsx', None, {}, 403, 'rust'),
    ('tai_chua_dang_nhap', None, 'GET', T + 'dau_vao/excel/a.xlsx', None, {}, 401, 'rust'),
    ('tai_dia_ban_khong_co', 'admin', 'GET', '/api/v1/dia-ban/999999/tep/tai?duong=a', None, {}, 404, 'rust'),
    ('tai_khoa_tho', 'tho', 'GET', T + 'dau_vao/excel/a.xlsx', None, {}, 403, 'rust'),
    ('tai_dien_thoai', 'dt', 'GET', T + 'dau_vao/excel/a.xlsx', None, {}, 403, 'rust'),
    ('tai_tep_mat', 'nv', 'GET', T + 'dau_vao/excel/mat.xlsx', None, {}, 404, 'python'),
    ('tai_bool_la', 'nv', 'GET', T + 'dau_vao/excel/a.xlsx&phu_quy_chu=yes', None, {}, 200, 'python'),
    ('tai_thieu_duong', 'nv', 'GET', '/api/v1/dia-ban/{db0}/tep/tai', None, {}, 422, 'python'),
    ('tai_range', 'nv', 'GET', T + 'dau_vao/excel/a.xlsx', None, {'Range': 'bytes=0-1'}, 206, 'python'),
    # --- ảnh kế hoạch đổi tên
    ('anh_co', 'nv', 'GET', A + '{S_s3}', None, {}, 200, 'rust'),
    ('anh_chi_xem', 'xem', 'GET', A + '{S_s3}', None, {}, 200, 'rust'),
    ('anh_khong_trong_ke_hoach', 'nv', 'GET', A + '{S_s1}', None, {}, 404, 'rust'),
    ('anh_viec_chua_co_ket_qua', 'nv', 'GET', '/api/v1/viec/{viec1}/anh/{S_s3}', None, {}, 404, 'rust'),
    ('anh_khong_quyen', 'nv2', 'GET', A + '{S_s3}', None, {}, 403, 'rust'),
    ('anh_dia_ban_chi_xem_khac', 'xem', 'GET', '/api/v1/viec/{viec3}/anh/{S_s3}', None, {}, 403, 'rust'),
    ('anh_khong_co_viec', 'nv', 'GET', '/api/v1/viec/999999/anh/{S_s3}', None, {}, 404, 'rust'),
    ('anh_khoa_tho', 'tho', 'GET', A + '{S_s3}', None, {}, 403, 'rust'),
    ('anh_dien_thoai', 'dt', 'GET', A + '{S_s3}', None, {}, 403, 'rust'),
    ('anh_sha_chu_hoa_ngoai_ke_hoach', 'nv', 'GET', A + '{S_HOA}x', None, {}, 404, 'rust'),
    ('anh_sha_chu_hoa_trong_ke_hoach', 'nv', 'GET', A + '{S_HOA}', None, {}, 500, 'python'),
    ('anh_mat_khoi_kho', 'nv', 'GET', A + '{S_mat}', None, {}, 404, 'python'),
    ('anh_ke_hoach_dang_la', 'admin', 'GET', '/api/v1/viec/{viec2}/anh/{S_s3}', None, {}, 500, 'python'),
]


@pytest.mark.parametrize('ten, ai, pt, duong, than, dau, ma, ben', CA, ids=[x[0] for x in CA])
def test_nhu_python(may_nhap, ten, ai, pt, duong, than, dau, ma, ben):  # noqa: F811
    luc = int(time.time()) - 60
    (a, anh_a), (b, anh_b) = (_goi(may_nhap, kh, ai, pt, duong, than, dau, luc) for kh in (may_nhap.py, may_nhap.rs))
    assert (b.status_code, b.headers.get('x-banin-cua', 'python')) == (ma, ben), (a.status_code, b.status_code, b.text[:300])
    if ma == 500:
        assert a.status_code == 500 and a.json()['ma'] == 'loi_chuong_trinh'
    else:
        assert not (kq := _so_tra_loi(a, b, ())), (kq, a.text[:300], b.text[:300])
        assert GIO.sub('GIỜ', a.text) == GIO.sub('GIỜ', b.text), (a.text[:300], b.text[:300])     # từng byte, bỏ giờ
    assert not (kq := _so_anh(anh_a, anh_b)), kq[:20]


def test_moi_tuyen_co_trong_bang_va_co_ca_rust_thanh_cong():
    """Mỗi tuyến của file này có dòng trong bảng của cửa (tuyến ghi / tuyến tệp) và ít nhất một ca bản Rust trả lời thành công."""
    ghi = set(re.findall(r'tuyen_ghi!\(\s*(\w+),\s*"([^"]+)"', (GOC / 'rust/crates/may_chu/src/tuyen_ghi/mod.rs').read_text('utf-8')))
    tep = {('GET', d) for d in re.findall(r'tuyen_tep!\("([^"]+)"', (GOC / 'rust/crates/may_chu/src/tep/mod.rs').read_text('utf-8'))}
    assert TUYEN <= ghi | tep, TUYEN - ghi - tep
    ca = {(pt, re.sub(r'/anh/\{S_\w+\}$', '/anh/{chu}', re.sub(r'\{(db0|viec\d)\}', '{id}', d.split('?')[0])))
          for _, _, pt, d, _, _, ma, ben in CA if ben == 'rust' and ma < 300}
    assert TUYEN <= ca, TUYEN - ca
