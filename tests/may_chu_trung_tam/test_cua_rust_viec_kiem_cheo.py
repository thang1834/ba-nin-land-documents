"""Kiểm chéo cửa Rust: hàng đợi việc, máy thợ, luồng sự kiện (rust/crates/may_chu/src/{tuyen_ghi/viec.rs, tuyen_ghi/tho.rs, su_kien.rs})
so với máy chủ Python (routers/viec.py, routers/tho.py, routers/su_kien.py, trung_tam/viec.py) — ca viết độc lập với test_cua_rust_ghi /
test_cua_rust_su_kien:

- Kịch bản nhiều bước có trạng thái (nhắm máy, hết hạn thuê, số rào, thử lại tới hết lượt, hẹn giờ, việc của máy chủ, quyền từng loại thiết
  bị, đầu vào lạ) chạy hai lần trên cùng dữ liệu gieo — thẳng Python rồi qua cửa — so từng trả lời và ảnh chụp mọi bảng (cả su_kien,
  nhat_ky, lich_su); sau lượt qua cửa so thêm luồng `mot_lan` của hai bản từng byte.
- Tranh việc đồng thời: nhiều máy thợ (xen Python / Rust) cùng nhận một việc; dòng việc đang bị khóa thì nhận việc khác ngay (SKIP LOCKED),
  không chờ; gia hạn và báo xong cùng lúc.
- Luồng sự kiện: ping 15 giây khi bị đánh thức liên tục mà không có gì của mình; khách ngắt giữa chừng thì tác vụ canh thôi hỏi CSDL.

Bỏ qua khi chưa dựng nhị phân banin-may-chu hay đang chạy ở chế độ HTTP thật."""

import json
import socket
import threading
import time

import httpx
import pytest
from sqlalchemy import func, text
from sqlalchemy.orm import Session

from trung_tam import dong_bo
from trung_tam import mo_hinh as M
from trung_tam.cau_hinh import Config

from . import http_that, so_cua
from .test_cua_rust import Cua, _nhi_phan, _phien
from .test_cua_rust_ghi import GIO, _anh, _dat_lai_bo_dem, _so_anh, _so_tra_loi

SK = '/api/v1/su-kien'
JSON = {'Content-Type': 'application/json'}


class May:
    pass


@pytest.fixture(scope='module')
def may(engine_thu, url_thu, tmp_path_factory):
    if not _nhi_phan():
        pytest.skip('chưa dựng nhị phân banin-may-chu (cargo build trong rust/)')
    if http_that.bat():
        pytest.skip('chế độ HTTP thật dùng máy chủ khác')
    tm = tmp_path_factory.mktemp('cua_rust_viec_kc')
    dist = tm / 'dist'
    dist.mkdir()
    (dist / 'index.html').write_text('<html></html>', encoding='utf-8')
    m = May()
    m.engine, m.ten = engine_thu, http_that.kiem_csdl_thu(url_thu)
    cau_hinh = Config(db_url=url_thu, web_dist=str(dist), old_web_dist=str(dist))
    bien = http_that.bien_may_chu(cau_hinh, tm)
    cum = http_that.CumMayChu(tm)
    m.cua = None
    try:
        m.cong_py = cum.cong(cau_hinh)
        m.py_goc = f'http://127.0.0.1:{m.cong_py}'
        m.cua = Cua(m.cong_py, {**bien, 'BANIN_CUA_TAT': 'rust ghi *'}, tm / 'cua.log')
        m.py = httpx.Client(base_url=m.py_goc, headers=so_cua.CUNG_HOST, timeout=60, limits=httpx.Limits(max_keepalive_connections=20, keepalive_expiry=1.0))
        m.rs = httpx.Client(base_url=m.cua.goc, headers=so_cua.CUNG_HOST, timeout=60, limits=httpx.Limits(max_keepalive_connections=20, keepalive_expiry=1.0))
        yield m
        m.py.close()
        m.rs.close()
    finally:
        if m.cua is not None:
            m.cua.dong()
        cum.dong()
        http_that.don_bang(engine_thu, m.ten)


# ------------------------------------------------------------------------------------------------------------ dữ liệu gieo
THIET_BI = (  # tên, người, loại thiết bị, đã thu hồi
    ('tho_a', 'admin', 'tho', False), ('tho_b', 'admin', 'tho', False), ('tho_c', 'admin2', 'tho', False),
    ('tho_ha', 'ha', 'tho', False), ('tho_thu_hoi', 'admin', 'tho', True), ('admin', 'admin', 'windows', False),
    ('nv', 'nv', 'windows', False), ('nv_web', 'nv', 'web', False), ('xem', 'xem', 'windows', False), ('nv_khac', 'nv_khac', 'windows', False),
    ('khoa', 'khoa', 'windows', False), ('tho_khoa', 'khoa_admin', 'tho', False))


def _gieo(m, so_tho_them=0):
    """Xóa bảng, bộ đếm về 1, gieo người / địa bàn / thiết bị → ngữ cảnh. Hai lần gieo cho cùng id."""
    http_that.don_bang(m.engine, m.ten)
    _dat_lai_bo_dem(m.engine)
    c = {}
    with Session(m.engine, expire_on_commit=False) as p:
        nd = {}
        for ten, vai, khoa in (('admin', 'admin', False), ('admin2', 'admin', False), ('ha', 'nhan_vien', False), ('nv', 'nhan_vien', False),
                               ('xem', 'nhan_vien', False), ('nv_khac', 'nhan_vien', False), ('khoa', 'nhan_vien', True),
                               ('khoa_admin', 'admin', True)):
            nd[ten] = M.User(email=f'{ten}@gmail.com', vai=vai, khoa=khoa, ho_ten=f'Người {ten}')
            p.add(nd[ten])
        db = [M.Locality(ma=f'tinh/kc_{i}', ten_tinh='Tỉnh', ten_xa=f'Xã {i}') for i in range(2)]
        p.add_all(db)
        p.flush()
        p.add_all([M.LocalityPermission(nguoi_dung_id=nd[n].id, dia_ban_id=db[i].id, vai=v)
                   for n, i, v in (('nv', 0, 'sua'), ('xem', 0, 'xem'), ('nv_khac', 1, 'sua'))])
        ph = {}
        for ten, nguoi, loai, thu_hoi in THIET_BI:
            ph[ten] = _phien(p, nd[nguoi], loai)
            if thu_hoi:
                p.get(M.Device, ph[ten]['tb']).thu_hoi_luc = func.now()
        for i in range(so_tho_them):
            ph[f'tho_{i}'] = _phien(p, nd['admin'], 'tho')
        p.commit()
    c['nd'] = {k: v.id for k, v in nd.items()}
    c['db'] = [d.id for d in db]
    c['tb'] = {k: v['tb'] for k, v in ph.items()}
    c['chuoi'] = {k: v['chuoi'] for k, v in ph.items()}
    c['h'] = {k: {'Authorization': f'Bearer {v["chuoi"]}'} for k, v in ph.items()}
    return c


def _sql(m, cau, **ts):
    with m.engine.begin() as kn:
        return kn.execute(text(cau), ts)


def _viec_sql(m, dia_ban, loai, **cot):
    """Thêm một việc thẳng vào CSDL (cột viết bằng biểu thức SQL) → id."""
    ten = ['dia_ban_id', 'loai', *cot]
    gt = [':d', ':l', *cot.values()]
    with m.engine.begin() as kn:
        return kn.execute(text(f'INSERT INTO viec ({", ".join(ten)}) VALUES ({", ".join(gt)}) RETURNING id'), {'d': dia_ban, 'l': loai}).scalar()


# ------------------------------------------------------------------------------------------------------------ kịch bản chạy hai lần
class Goi:
    """Gọi một bản (Python thẳng hay qua cửa), ghi lại (tên bước, trả lời, ai mong trả lời)."""

    def __init__(self, m, kh, c, qua_cua):
        self.m, self.kh, self.c, self.qua_cua, self.ra = m, kh, c, qua_cua, []

    def __call__(self, ten, ai, pt, duong, mong='rust', khoa=None, bo=(), headers=None, **kw):
        dau = {**(self.c['h'][ai] if ai else {}), **(headers or {})}
        if khoa is not None:
            dau['Idempotency-Key'] = khoa
        r = self.kh.request(pt, duong, headers=dau, **kw)
        self.ra.append((ten, r, mong, bo))
        return r


def _kich_ban(g):
    """Một chuỗi có trạng thái — trả lời phụ thuộc bước trước; hai bản phải đi y nhau."""
    m, c = g.m, g.c
    db0, db1 = c['db']
    tb = c['tb']
    V = f'/api/v1/dia-ban/{db0}/viec'
    NHAN = '/api/v1/viec/nhan'

    def viec(i, duoi=''):
        return f'/api/v1/viec/{i}{duoi}'

    # --- tạo: nhắm máy thợ b, việc thường có khóa trùng, OCR chỉ tạo bảng (không gọi 9router), khóa trùng 409, quyền
    j1 = g('tao_nham_b', 'admin', 'POST', V, json={'loai': 'doc_ban_do', 'tham_so': {'may_tho': tb['tho_b'], 'so': 12345678901234567890}}).json()['id']
    j2 = g('tao_khoa_trung', 'nv', 'POST', V, khoa='kc-tao', json={'loai': 'doc_ban_do', 'khoa_trung': 'kc:1',
                                                                      'tham_so': {'x': [1.5, 1e-7, {'_s': 1}], 'y': 'é', 'z': None}}).json()['id']
    g('tao_khoa_trung_lai', 'nv', 'POST', V, khoa='kc-tao', json={'loai': 'doc_ban_do', 'khoa_trung': 'kc:1',
                                                                    'tham_so': {'x': [1.5, 1e-7, {'_s': 1}], 'y': 'é', 'z': None}})
    g('tao_khoa_trung_khac_than', 'nv', 'POST', V, khoa='kc-tao', json={'loai': 'doc_ban_do'})
    g('tao_trung_dang_mo', 'admin', 'POST', V, json={'loai': 'khac', 'khoa_trung': 'kc:1'})
    g('tao_trung_dia_ban_khac', 'admin', 'POST', f'/api/v1/dia-ban/{db1}/viec', json={'loai': 'khac', 'khoa_trung': 'kc:1'})
    j4 = g('tao_ocr_chi_bang', 'nv', 'POST', V, json={'loai': 'ocr', 'tham_so': {'chi_tao_ra_soat': True, 'thon': 'A'}}).json()['id']
    g('tao_ocr_llm_nv', 'nv', 'POST', V, json={'loai': 'ocr', 'tham_so': {'chi_tao_ra_soat': 0, 'don_vi': 'X'}})
    g('tao_duong_dan_nv', 'nv', 'POST', V, json={'loai': 'khac', 'tham_so': {'duong_dan': ''}})
    g('tao_doi_ten_llm_rong', 'nv', 'POST', V, json={'loai': 'doi_ten_doc', 'tham_so': {'llm': [], 'llm ': 1}})
    g('tao_doi_ten_llm_lap', 'nv', 'POST', V, content=b'{"loai": "doi_ten_doc", "tham_so": {"llm": 1, "llm": 0}}', headers=JSON)
    g('tao_doi_ten_llm_lap2', 'nv', 'POST', V, content=b'{"loai": "doi_ten_doc", "tham_so": {"llm": 0, "llm": 1}}', headers=JSON)
    g('tao_nv_khac', 'nv_khac', 'POST', V, json={'loai': 'x'})
    g('tao_xem', 'xem', 'POST', V, json={'loai': 'x'})
    g('tao_khong_dia_ban', 'nv_khac', 'POST', '/api/v1/dia-ban/987654/viec', json={'loai': 'x'})
    g('tao_tho', 'tho_a', 'POST', V, json={'loai': 'x'})
    g('tao_web', 'nv_web', 'POST', V, json={'loai': 'web_tao', 'tham_so': {}})
    # --- đầu vào lạ khi tạo
    for i, (than, mong) in enumerate([
            ({'loai': 'x\n'}, 'rust'), ({'loai': 'x' * 41}, 'rust'), ({'loai': 'Ổ'}, 'rust'), ({'loai': ''}, 'rust'), ({'loai': 5}, 'rust'),
            ({'loai': 'x', 'khoa_trung': 'e\u0301' * 101}, 'rust'), ({'loai': 'x', 'khoa_trung': 'é' * 200}, 'rust'),
            ({'loai': 'x', 'tham_so': 'abc'}, 'rust'), ({'loai': 'x', 'tham_so': None}, 'rust'), ({'loai': 'x', 'phien_ocr_id': None}, 'rust'),
            ({'loai': 'x', 'phien_ocr_id': 1.0}, 'python'), ({'loai': 'x', 'phien_ocr_id': True}, 'python'), ({'loai': 'x', 'thua': [1]}, 'rust'),
            ({'loai': 'x', 'tham_so': {'a': 10 ** 30, 'b': -0.0, 'c': 1e300, 'd': 'é\u0301'}}, 'rust')]):
        g(f'tao_la_{i}', 'nv', 'POST', V, mong=mong, json=than)
    for i, (than, mong) in enumerate([
            (b'{"loai": "x", "tham_so": {"a": 1e400}}', 'python'), (b'{"loai": "x", "tham_so": {"a": NaN}}', 'python'),
            (b'{"loai": "x", "tham_so": {"a": "\\u0000"}}', 'python'), (b'{"loai": "x", "tham_so": {"\\ud800": 1}}', 'python'),
            (b'{"loai": "x", "tham_so": {"a": 1.0000000000000001, "b": 0.1e1, "c": 5E-324}}', 'rust'),
            (b'null', 'python'), (b'[]', 'python'), (b'{"loai": "x",}', 'python')]):
        # Python trả 500 ở vài ca (JSONB từ chối) và đóng kết nối: không dùng lại kết nối của bể
        g(f'tao_la_tho_{i}', 'nv', 'POST', V, mong=mong, content=than, headers={**JSON, 'Connection': 'close'})
    g('tao_khong_content_type', 'nv', 'POST', V, mong='python', content=b'{"loai": "x"}')

    # --- nhận: máy a nhận j2 (j1 nhắm máy b); máy b nhận j1; lọc địa bàn; máy của người không còn là quản trị viên; nhân viên
    g('nhan_a', 'tho_a', 'POST', NHAN, khoa='kc-nhan', json={'loai': ['doc_ban_do', 'buoc_1'], 'giay_thue': 30,
                                                            'may': {'ten_may': 'MAY-A', 'ten_may_nb': '', 'llm': {'ok': True, 'ly_do': 'é' * 5}}})
    g('nhan_a_lai', 'tho_a', 'POST', NHAN, khoa='kc-nhan', json={'loai': ['doc_ban_do', 'buoc_1'], 'giay_thue': 30,
                                                                'may': {'ten_may': 'MAY-A', 'ten_may_nb': '', 'llm': {'ok': True, 'ly_do': 'é' * 5}}})
    g('nhan_b', 'tho_b', 'POST', NHAN, json={'loai': ['doc_ban_do'], 'may': {'llm': {}}})
    g('nhan_a_db1', 'tho_a', 'POST', NHAN, json={'loai': ['doc_ban_do'], 'dia_ban_id': db1})
    g('nhan_ha', 'tho_ha', 'POST', NHAN, json={'loai': ['doc_ban_do']})
    g('nhan_nv', 'nv', 'POST', NHAN, json={'loai': ['doc_ban_do']})
    g('nhan_thu_hoi', 'tho_thu_hoi', 'POST', NHAN, json={'loai': ['doc_ban_do']})
    g('nhan_khoa', 'tho_khoa', 'POST', NHAN, json={'loai': ['doc_ban_do']})
    g('nhan_khong_dang_nhap', None, 'POST', NHAN, json={'loai': ['doc_ban_do']})
    g('nhan_admin_may', 'admin', 'POST', NHAN, json={'loai': ['khong_co'], 'may': {'ten_may': 'KHONG-GHI'}})
    for i, (than, mong) in enumerate([
            ({'loai': 'doc_ban_do'}, 'rust'), ({'loai': []}, 'rust'), ({'loai': [1]}, 'python'), ({'loai': ['x'], 'giay_thue': 29}, 'rust'),
            ({'loai': ['x'], 'giay_thue': 3601}, 'rust'), ({'loai': ['x'], 'giay_thue': None}, 'rust'), ({'loai': ['x'], 'dia_ban_id': '1'}, 'python'),
            ({'loai': ['x'], 'may': []}, 'python'), ({'loai': ['x'], 'may': {'ten_may': 'x' * 101}}, 'python'), ({'loai': ['x'], 'may': None}, 'rust'),
            ({'loai': ['x'], 'may': {'llm': {'ok': 1}}}, 'python'), ({'loai': ['x'], 'thua': 1, 'may': {'thua': 2}}, 'rust')]):
        g(f'nhan_la_{i}', 'tho_a', 'POST', NHAN, mong=mong, json=than)

    # --- gia hạn / nhật ký của máy đang giữ; máy khác; sai lần nhận; đầu vào lạ
    g('gia_han_a', 'tho_a', 'POST', viec(j2, '/gia-han'), json={'lan_nhan': 1, 'tien_do': 10, 'thong_bao': 'Bắt đầu'})
    g('gia_han_a_khong_doi', 'tho_a', 'POST', viec(j2, '/gia-han'), json={'lan_nhan': 1, 'tien_do': 10, 'thong_bao': None, 'giay_thue': 30})
    g('gia_han_a_chi_cau', 'tho_a', 'POST', viec(j2, '/gia-han'), json={'lan_nhan': 1, 'thong_bao': ''})
    g('gia_han_b_viec_a', 'tho_b', 'POST', viec(j2, '/gia-han'), json={'lan_nhan': 1})
    g('gia_han_sai_lan', 'tho_a', 'POST', viec(j2, '/gia-han'), json={'lan_nhan': 0})
    g('gia_han_khong_co', 'tho_a', 'POST', viec(987654, '/gia-han'), json={'lan_nhan': 1})
    for i, (than, mong) in enumerate([
            ({'lan_nhan': True}, 'python'), ({'lan_nhan': 1.0}, 'python'), ({'lan_nhan': '1'}, 'python'), ({'lan_nhan': 2 ** 70}, 'python'),
            ({'lan_nhan': -1}, 'rust'), ({'lan_nhan': None}, 'rust'), ({}, 'rust'), ({'lan_nhan': 1, 'tien_do': -1}, 'rust'),
            ({'lan_nhan': 1, 'tien_do': 100, 'giay_thue': 30, 'thong_bao': 'e\u0302\u0323' * 167}, 'rust'),
            ({'lan_nhan': 1, 'thong_bao': 'ệ' * 500}, 'rust'), ({'lan_nhan': 1, 'tien_do': 10.5}, 'python')]):
        g(f'gia_han_la_{i}', 'tho_a', 'POST', viec(j2, '/gia-han'), mong=mong, json=than)
    g('gia_han_than_hong', 'tho_a', 'POST', viec(j2, '/gia-han'), mong='python', content=b'{"lan_nhan": 1', headers=JSON)
    g('gia_han_id_lon', 'tho_a', 'POST', '/api/v1/viec/99999999999999999999/gia-han', mong='python', json={'lan_nhan': 1},
      headers={'Connection': 'close'})
    NK = f'/api/v1/tho/viec/{j2}/nhat-ky'
    g('nhat_ky_1', 'tho_a', 'POST', NK, json={'lan_nhan': 1, 'dau': 1, 'dong': ['một', 'hai'], 'thong_bao': 'Đọc'})
    g('nhat_ky_lap_mot_phan', 'tho_a', 'POST', NK, json={'lan_nhan': 1, 'dau': 2, 'dong': ['hai', 'ba', '']})
    g('nhat_ky_hut', 'tho_a', 'POST', NK, json={'lan_nhan': 1, 'dau': 7, 'dong': ['bảy']})
    g('nhat_ky_rong', 'tho_a', 'POST', NK, json={'lan_nhan': 1, 'dau': 99, 'dong': []})
    g('nhat_ky_dau_lon', 'tho_a', 'POST', NK, json={'lan_nhan': 1, 'dau': 2 ** 62, 'dong': ['x']})
    for i, (than, mong) in enumerate([
            ({'lan_nhan': 1, 'dau': 0, 'dong': []}, 'rust'), ({'lan_nhan': 1, 'dau': 1, 'dong': [None]}, 'python'),
            ({'lan_nhan': 1, 'dau': 1, 'dong': ['\u0000']}, 'python'), ({'lan_nhan': 1, 'dau': 1, 'dong': 'x'}, 'rust'),
            ({'lan_nhan': 1, 'dau': 1, 'dong': ['a'] * 501}, 'rust'), ({'lan_nhan': 1, 'dau': 1}, 'rust'),
            ({'lan_nhan': 1, 'dau': 1, 'dong': [], 'giay_thue': 29}, 'rust')]):
        g(f'nhat_ky_la_{i}', 'tho_a', 'POST', NK, mong=mong, json=than)
    g('nhat_ky_may_b', 'tho_b', 'POST', NK, json={'lan_nhan': 1, 'dau': 1, 'dong': ['b']})
    g('nhat_ky_nv', 'nv', 'POST', NK, json={'lan_nhan': 1, 'dau': 1, 'dong': ['b']})

    # --- hết hạn thuê: máy b lấy lại j2 (lần 2, nhật ký trực tiếp → JSON null); máy a tỉnh lại → mat_viec ở mọi lệnh
    _sql(m, "UPDATE viec SET han_thue = now() - interval '1 minute' WHERE id = :i", i=j2)
    g('nhan_lai_qua_han', 'tho_b', 'POST', NHAN, json={'loai': ['doc_ban_do']})
    g('a_gia_han_mat', 'tho_a', 'POST', viec(j2, '/gia-han'), json={'lan_nhan': 1, 'tien_do': 99})
    g('a_nhat_ky_mat', 'tho_a', 'POST', NK, json={'lan_nhan': 1, 'dau': 9, 'dong': ['muộn']})
    g('a_xong_mat', 'tho_a', 'POST', viec(j2, '/xong'), khoa='kc-a-xong', json={'lan_nhan': 1, 'ket_qua': {'a': 1}})
    g('a_xong_mat_lai', 'tho_a', 'POST', viec(j2, '/xong'), khoa='kc-a-xong', json={'lan_nhan': 1, 'ket_qua': {'a': 1}})
    g('a_loi_mat', 'tho_a', 'POST', viec(j2, '/loi'), json={'lan_nhan': 1, 'loi': 'muộn'})
    g('b_loi_thu_lai', 'tho_b', 'POST', viec(j2, '/loi'), khoa='kc-b-loi', json={'lan_nhan': 2, 'loi': 'Mạng đứt', 'thu_lai': True,
                                                                                 'ket_qua': {'bo_qua': 1}})
    g('b_loi_thu_lai_lai', 'tho_b', 'POST', viec(j2, '/loi'), khoa='kc-b-loi', json={'lan_nhan': 2, 'loi': 'Mạng đứt', 'thu_lai': True,
                                                                                     'ket_qua': {'bo_qua': 1}})
    g('a_nhan_lan_3', 'tho_a', 'POST', NHAN, json={'loai': ['doc_ban_do']})
    g('a_loi_het_luot', 'tho_a', 'POST', viec(j2, '/loi'), json={'lan_nhan': 3, 'loi': 'Vẫn hỏng', 'thu_lai': True, 'ket_qua': {}})
    g('a_huy_viec_loi', 'nv', 'POST', viec(j2, '/huy'))

    # --- xong j1 (máy b) có khóa gửi lại; gửi lại; khác thân; xong lần nữa; ket_qua null khi cột đang trống
    XONG = {'lan_nhan': 1, 'ket_qua': {'giay': 2.0, 'nhat_ky': 'a\nb', 'ke_hoach': [{'x': None}], 'so': 1e2}}
    g('b_nhat_ky_j1', 'tho_b', 'POST', f'/api/v1/tho/viec/{j1}/nhat-ky', json={'lan_nhan': 1, 'dau': 1, 'dong': ['x' * 2500]})
    g('b_xong', 'tho_b', 'POST', viec(j1, '/xong'), khoa='kc-xong', json=XONG)
    g('b_xong_lai', 'tho_b', 'POST', viec(j1, '/xong'), khoa='kc-xong', json=XONG)
    g('b_xong_khac_than', 'tho_b', 'POST', viec(j1, '/xong'), khoa='kc-xong', json={'lan_nhan': 1})
    g('b_xong_lan_nua', 'tho_b', 'POST', viec(j1, '/xong'), json=XONG)
    for i, (than, mong) in enumerate([({'lan_nhan': 1, 'ket_qua': 'x'}, 'rust'), ({'lan_nhan': 1, 'ket_qua': None}, 'rust'),
                                       ({'lan_nhan': 1, 'ket_qua': {'a': '\u0000'}}, 'python')]):
        g(f'xong_la_{i}', 'tho_b', 'POST', viec(j1, '/xong'), mong=mong, json=than)
    # việc đã xong: lỗi kiểm thân (422) trước, thân đúng thì 409 mat_viec (thu_lai 1 → Python đọc thành True)
    for i, (than, mong) in enumerate([
            ({'lan_nhan': 1, 'loi': ''}, 'rust'), ({'lan_nhan': 1, 'loi': 'x' * 1001}, 'rust'), ({'lan_nhan': 1, 'loi': 'x', 'thu_lai': 1}, 'python'),
            ({'lan_nhan': 1, 'loi': 'x', 'thu_lai': None}, 'rust'), ({'lan_nhan': 1, 'loi': 'x', 'ket_qua': [1]}, 'rust'), ({'loi': None}, 'rust')]):
        g(f'loi_la_{i}', 'tho_b', 'POST', viec(j1, '/loi'), mong=mong, json=than)

    # --- việc quá hạn đã nhận đủ 3 lần: lọc địa bàn / loại trước khi đặt `loi`; hẹn giờ; nhắm máy thợ của một người; việc của máy chủ
    j5 = _viec_sql(m, db1, 'doc_ban_do', trang_thai="'dang_lam'", so_lan_nhan='3', han_thue="now() - interval '1 hour'", tien_do='70')
    j6 = _viec_sql(m, db0, 'khac', trang_thai="'dang_lam'", so_lan_nhan='4', han_thue="now() - interval '1 hour'")
    g('nhan_db0_khong_dung_j5', 'tho_a', 'POST', NHAN, json={'loai': ['doc_ban_do'], 'dia_ban_id': db0})
    g('nhan_dat_loi_j5', 'tho_a', 'POST', NHAN, json={'loai': ['doc_ban_do', 'thieu']})
    g('nhan_dat_loi_j6', 'tho_c', 'POST', NHAN, json={'loai': ['khac'], 'dia_ban_id': db0})
    j7 = _viec_sql(m, db0, 'hen', khong_truoc="now() + interval '1 hour'")
    g('nhan_hen_chua_toi', 'tho_a', 'POST', NHAN, json={'loai': ['hen']})
    _sql(m, "UPDATE viec SET khong_truoc = now() - interval '1 second' WHERE id = :i", i=j7)
    g('nhan_hen_da_toi', 'tho_a', 'POST', NHAN, json={'loai': ['hen']})
    _viec_sql(m, db0, 'cua_nguoi', tham_so=f"""'{{"may_tho_cua": {c["nd"]["admin2"]}}}'::jsonb""")
    _viec_sql(m, db0, 'cua_nguoi', tham_so=f"""'{{"may_tho_cua": "{c["nd"]["admin2"]}", "may_tho": null}}'::jsonb""")
    _viec_sql(m, db0, 'cua_nguoi', tham_so="'[1, 2]'::jsonb")
    g('nhan_cua_nguoi_a', 'tho_a', 'POST', NHAN, json={'loai': ['cua_nguoi']})
    g('nhan_cua_nguoi_c', 'tho_c', 'POST', NHAN, json={'loai': ['cua_nguoi']})
    g('nhan_cua_nguoi_c2', 'tho_c', 'POST', NHAN, json={'loai': ['cua_nguoi']})
    g('nhan_cua_nguoi_admin', 'admin', 'POST', NHAN, json={'loai': ['cua_nguoi']})
    _viec_sql(m, db0, 'buoc_1')
    g('nhan_buoc_1_tho', 'tho_a', 'POST', NHAN, json={'loai': ['buoc_1']})
    g('nhan_buoc_1_admin', 'admin', 'POST', NHAN, json={'loai': ['buoc_1']})

    # --- hủy: quyền (404 trước 403), đã kết thúc, đang làm (máy đang làm biết ở lần gia hạn kế)
    g('huy_j4', 'nv', 'POST', viec(j4, '/huy'), khoa='kc-huy')
    g('huy_j4_lai', 'nv', 'POST', viec(j4, '/huy'), khoa='kc-huy')
    g('huy_j4_nua', 'nv', 'POST', viec(j4, '/huy'))
    g('huy_xem', 'xem', 'POST', viec(j7, '/huy'))
    g('huy_nv_khac', 'nv_khac', 'POST', viec(j7, '/huy'))
    g('huy_nv_khac_khong_co', 'nv_khac', 'POST', viec(987654, '/huy'))
    g('huy_tho', 'tho_a', 'POST', viec(j7, '/huy'))
    g('huy_dang_lam', 'nv_web', 'POST', viec(j7, '/huy'), content=b'{"bo": 1}', headers=JSON)
    g('gia_han_sau_huy', 'tho_a', 'POST', viec(j7, '/gia-han'), json={'lan_nhan': 1})
    g('huy_j5_loi', 'admin', 'POST', viec(j5, '/huy'))
    g('huy_j6_admin', 'admin', 'POST', viec(j6, '/huy'))

    # --- thông tin máy thợ: giữ tên máy / 9router báo lúc nhận; chỉ ghi khi đổi; dạng cột lạ
    TT = '/api/v1/tho/thong-tin'
    g('tt_a', 'tho_a', 'PUT', TT, json={'loai': ['ocr'], 'thu_muc_doi_ten': [{'goc': 'D:\\Quét', 'con': [{'ten': 'Thôn Á'}]}], 'ten_may': None})
    g('tt_a_giu', 'tho_a', 'PUT', TT, json={'loai': ['ocr'], 'thu_muc_doi_ten': [{'goc': 'D:\\Quét', 'con': [{'ten': 'Thôn Á'}]}]})
    g('tt_a_doi_ten', 'tho_a', 'PUT', TT, json={'ten_may': 'MAY-A2', 'ten_may_nb': ''})
    _sql(m, "UPDATE thiet_bi SET thong_tin = 'null'::jsonb WHERE id = :t", t=tb['tho_b'])
    g('tt_b_json_null', 'tho_b', 'PUT', TT, json={})
    _sql(m, "UPDATE thiet_bi SET thong_tin = '[]'::jsonb WHERE id = :t", t=tb['tho_c'])
    g('tt_c_mang', 'tho_c', 'PUT', TT, mong='python', json={})
    _sql(m, "UPDATE thiet_bi SET thong_tin = '[]'::jsonb WHERE id = :t", t=tb['tho_c'])
    g('nhan_c_mang', 'tho_c', 'POST', NHAN, mong='python', json={'loai': ['x'], 'may': {'ten_may': 'C'}})
    g('nhan_c_khong_may', 'tho_c', 'POST', NHAN, json={'loai': ['x']})
    for i, (than, mong) in enumerate([
            ({'loai': 'x'}, 'rust'), ({'loai': [1]}, 'python'), ({'thu_muc_doi_ten': [{'goc': ''}]}, 'python'),
            ({'thu_muc_doi_ten': [{'goc': 'x', 'so_pdf': 1.0}]}, 'python'), ({'thu_muc_doi_ten': None}, 'rust'),
            ({'thu_muc_doi_ten': [{'goc': 'x'}] * 51}, 'rust'), ({'ten_may': 'x' * 101, 'loai': None}, 'rust')]):
        g(f'tt_la_{i}', 'tho_a', 'PUT', TT, mong=mong, json=than)
    g('tt_nv', 'nv', 'PUT', TT, json={})
    g('tt_khong_dang_nhap', None, 'PUT', TT, json={})

    # --- cấp khóa máy thợ
    MT = '/api/v1/quan-tri/may-tho'
    g('cap_khoa', 'admin', 'POST', MT, json={'ten': 'Máy thợ Đ\u0301'}, bo=('khoa',))
    for i, than in enumerate([{'ten': ''}, {'ten': 'x' * 201}, {}, {'ten': None}]):
        g(f'cap_khoa_la_{i}', 'admin', 'POST', MT, json=than)
    g('cap_khoa_tho', 'tho_a', 'POST', MT, json={'ten': 'x'})
    g('cap_khoa_nv', 'nv', 'POST', MT, json={'ten': 'x'})
    g('cap_khoa_khoa', 'khoa', 'POST', MT, json={'ten': 'x'})


def _chay(m, kh, qua_cua):
    c = _gieo(m)
    g = Goi(m, kh, c, qua_cua)
    _kich_ban(g)
    return g.ra, _anh(m), c


def test_kich_ban_viec_trung_python(may):
    ra_py, anh_py, _ = _chay(may, may.py, False)
    ra_rs, anh_rs, c = _chay(may, may.rs, True)
    lech = []
    for (ten, a, mong, bo), (_, b, _, _) in zip(ra_py, ra_rs, strict=True):
        if a.status_code == b.status_code == 500 and 'x-banin-cua' not in b.headers:
            pass                        # lỗi không lường trước của chính Python (cửa đã nhường): mã lỗi ngẫu nhiên mỗi lần
        elif kq := _so_tra_loi(a, b, bo):
            lech.append(f'{ten}: {", ".join(kq[:6])} | py {a.status_code} {a.text[:200]} | rs {b.status_code} {b.text[:200]}')
        elif not bo and a.status_code != 500 and GIO.sub('GIỜ', a.content.decode()) != GIO.sub('GIỜ', b.content.decode()):
            lech.append(f'{ten}: thân khác từng byte | py {a.text[:300]} | rs {b.text[:300]}')
        ai = b.headers.get('x-banin-cua', 'python')
        if ai != mong:
            lech.append(f'{ten}: {ai} trả lời, mong {mong} ({b.status_code} {b.text[:200]})')
    assert not lech, '\n'.join(lech)
    assert not (kq := _so_anh(anh_py, anh_rs)), '\n'.join(kq[:30])
    # sự kiện do bản Rust ghi đọc qua hai bản luồng sự kiện: trùng từng byte
    a = may.py.get(f'{SK}?tu=0&mot_lan=1', headers=c['h']['admin'])
    b = may.rs.get(f'{SK}?tu=0&mot_lan=1', headers=c['h']['admin'])
    assert a.status_code == b.status_code == 200 and b.headers['x-banin-cua'] == 'rust'
    assert a.content == b.content and a.content.count(b'event: ') > 20
    # máy thợ ghi với nguồn `ocr`, người ghi với `tay`
    with may.engine.connect() as kn:
        nguon = dict(kn.execute(text("SELECT hanh_dong, string_agg(DISTINCT nguon, ',') FROM nhat_ky WHERE doi_tuong = 'viec' GROUP BY 1")).all())
    assert nguon['nhan'] == 'ocr' and nguon['loi'] == 'ocr' and nguon['xong'] == 'ocr' and nguon['them'] == 'tay' and nguon['huy'] == 'tay', nguon
    ma = {b.status_code for _, b, _, _ in ra_rs}
    assert {200, 201, 401, 403, 404, 409, 422} <= ma, ma


# ------------------------------------------------------------------------------------------------------------ tranh việc đồng thời
def _nhan(goc, chuoi, than):
    return http_that.goi('POST', f'{goc}/api/v1/viec/nhan', headers={**so_cua.CUNG_HOST, 'Authorization': f'Bearer {chuoi}'}, json=than, timeout=60)


def test_nhieu_may_tho_cung_nhan_mot_viec(may):
    """8 máy thợ (4 qua cửa, 4 thẳng Python) cùng lúc xin việc, mỗi vòng chỉ có MỘT việc chờ (vòng chẵn: việc quá hạn thuê cần nhận lại):
    đúng một máy được giao, số lần nhận tăng đúng một, đúng một nhật ký `nhan`, đúng một sự kiện."""
    c = _gieo(may, so_tho_them=8)
    db0 = c['db'][0]
    for vong in range(12):
        if vong % 2:
            j = _viec_sql(may, db0, 'tranh')
        else:
            j = _viec_sql(may, db0, 'tranh', trang_thai="'dang_lam'", so_lan_nhan='1', han_thue="now() - interval '1 second'",
                          thiet_bi_nhan_id=str(c['tb']['tho_a']))
        rao = threading.Barrier(8)
        kq = {}

        def chay(i):
            goc = may.cua.goc if i % 2 else may.py_goc
            rao.wait()
            kq[i] = _nhan(goc, c['chuoi'][f'tho_{i}'], {'loai': ['tranh']})
        ds = [threading.Thread(target=chay, args=(i,)) for i in range(8)]
        for t in ds:
            t.start()
        for t in ds:
            t.join(60)
        assert all(r.status_code == 200 for r in kq.values()), [(r.status_code, r.text[:200]) for r in kq.values()]
        duoc = [i for i, r in kq.items() if r.json()['viec'] is not None]
        assert len(duoc) == 1, (vong, duoc)
        v = kq[duoc[0]].json()['viec']
        assert v['id'] == j and v['lan_nhan'] == (1 if vong % 2 else 2) and v['thiet_bi_nhan_id'] == c['tb'][f'tho_{duoc[0]}']
        assert _dem(may, "SELECT count(*) FROM nhat_ky WHERE doi_tuong = 'viec' AND doi_tuong_id = :i AND hanh_dong = 'nhan'", i=str(j)) == 1
        assert _dem(may, "SELECT count(*) FROM su_kien WHERE doi_tuong = 'viec' AND doi_tuong_id = :i", i=str(j)) == 1
        _sql(may, "UPDATE viec SET trang_thai = 'xong' WHERE id = :i", i=j)


def test_hang_viec_chia_het_khong_trung(may):
    """6 máy thợ qua cửa + 2 thẳng Python rút cạn 60 việc: mỗi việc đúng một máy, không sót."""
    c = _gieo(may, so_tho_them=8)
    db0 = c['db'][0]
    ids = {_viec_sql(may, db0, 'rut') for _ in range(60)}
    nhan = {i: [] for i in range(8)}
    rao = threading.Barrier(8)

    def chay(i):
        goc = may.py_goc if i < 2 else may.cua.goc
        rao.wait()
        while True:
            r = _nhan(goc, c['chuoi'][f'tho_{i}'], {'loai': ['rut']})
            assert r.status_code == 200, r.text
            v = r.json()['viec']
            if v is None:
                return
            nhan[i].append(v['id'])
    ds = [threading.Thread(target=chay, args=(i,)) for i in range(8)]
    for t in ds:
        t.start()
    for t in ds:
        t.join(120)
    tat_ca = [x for v in nhan.values() for x in v]
    assert sorted(tat_ca) == sorted(ids), (len(tat_ca), len(ids))
    assert _dem(may, "SELECT count(*) FROM viec WHERE loai = 'rut' AND so_lan_nhan = 1 AND trang_thai = 'dang_lam'") == 60
    assert sum(len(v) for i, v in nhan.items() if i >= 2) > 0


def _dem(m, sql, **ts):
    with m.engine.connect() as kn:
        return kn.execute(text(sql), ts).scalar()


@pytest.mark.parametrize('ben', ['py', 'rs'])
def test_dong_viec_dang_khoa_thi_nhan_viec_khac_ngay(may, ben):
    """Một giao dịch khác đang khóa dòng việc cũ nhất (FOR UPDATE): nhận việc bỏ qua nó NGAY (SKIP LOCKED) — lấy việc sau, hay null khi chỉ
    còn việc đang khóa; không đứng chờ. Việc quá hạn đủ 3 lần đang bị khóa cũng không bị đặt `loi`."""
    c = _gieo(may)
    db0 = c['db'][0]
    goc = may.cua.goc if ben == 'rs' else may.py_goc
    j1 = _viec_sql(may, db0, 'khoa_dong')
    j2 = _viec_sql(may, db0, 'khoa_dong')
    j3 = _viec_sql(may, db0, 'khoa_hong', trang_thai="'dang_lam'", so_lan_nhan='3', han_thue="now() - interval '1 hour'")
    with may.engine.connect() as giu:
        tx = giu.begin()
        giu.execute(text('SELECT id FROM viec WHERE id IN (:a, :b) FOR UPDATE'), {'a': j1, 'b': j3})
        t = time.monotonic()
        r = _nhan(goc, c['chuoi']['tho_a'], {'loai': ['khoa_dong', 'khoa_hong']})
        assert time.monotonic() - t < 3, 'nhận việc đứng chờ dòng bị khóa'
        assert r.status_code == 200 and r.json()['viec']['id'] == j2, r.text
        r = _nhan(goc, c['chuoi']['tho_b'], {'loai': ['khoa_dong', 'khoa_hong']})
        assert time.monotonic() - t < 6 and r.status_code == 200 and r.json()['viec'] is None, r.text
        assert (r.headers.get('x-banin-cua') == 'rust') == (ben == 'rs')
        tx.rollback()
    assert _dem(may, 'SELECT trang_thai FROM viec WHERE id = :i', i=j3) == 'dang_lam'
    r = _nhan(goc, c['chuoi']['tho_b'], {'loai': ['khoa_dong', 'khoa_hong']})
    assert r.json()['viec']['id'] == j1
    assert _dem(may, 'SELECT trang_thai FROM viec WHERE id = :i', i=j3) == 'loi'


def test_gia_han_va_bao_xong_cung_luc(may):
    """Máy đang giữ việc gửi dồn gia hạn / nhật ký trong lúc báo xong (qua cửa): không lệnh nào 500, sau khi xong mọi lệnh là 409 mat_viec,
    việc kết thúc `xong` với nhật ký trực tiếp đã xóa."""
    c = _gieo(may)
    db0 = c['db'][0]
    for _ in range(5):
        j = _viec_sql(may, db0, 'dua')
        v = _nhan(may.cua.goc, c['chuoi']['tho_a'], {'loai': ['dua']}).json()['viec']
        assert v['id'] == j
        h = {**so_cua.CUNG_HOST, **c['h']['tho_a']}
        kq = []
        rao = threading.Barrier(9)

        def gui(duoi, than):
            rao.wait()
            kq.append((duoi, http_that.goi('POST', f'{may.cua.goc}{duoi}', headers=h, json=than, timeout=60)))
        ds = [threading.Thread(target=gui, args=(f'/api/v1/viec/{j}/gia-han', {'lan_nhan': 1, 'tien_do': i})) for i in range(4)]
        ds += [threading.Thread(target=gui, args=(f'/api/v1/tho/viec/{j}/nhat-ky', {'lan_nhan': 1, 'dau': 1 + i, 'dong': [f'd{i}']}))
               for i in range(4)]
        ds += [threading.Thread(target=gui, args=(f'/api/v1/viec/{j}/xong', {'lan_nhan': 1, 'ket_qua': {'ok': True}}))]
        for t in ds:
            t.start()
        for t in ds:
            t.join(60)
        assert all(r.status_code in (200, 409) for _, r in kq), [(d, r.status_code, r.text[:200]) for d, r in kq]
        assert all(r.json()['ma'] == 'mat_viec' for _, r in kq if r.status_code == 409)
        assert [r.status_code for d, r in kq if d.endswith('/xong')] == [200]
        with may.engine.connect() as kn:
            tt, nk = kn.execute(text('SELECT trang_thai, nhat_ky_truc_tiep::text FROM viec WHERE id = :i'), {'i': j}).one()
        assert tt == 'xong' and nk in (None, 'null'), (tt, nk)


# ------------------------------------------------------------------------------------------------------------ luồng sự kiện
def _mo(goc, chuoi):
    host, cong = goc.removeprefix('http://').split(':')
    s = socket.create_connection((host, int(cong)), 10)
    s.sendall(f'GET {SK} HTTP/1.1\r\nHost: so-cua.test\r\nAuthorization: Bearer {chuoi}\r\n\r\n'.encode())
    return s


def _doc(s, giay):
    """Đọc mọi byte trong `giay` giây (luồng không đóng)."""
    nd, het = b'', time.monotonic() + giay
    while time.monotonic() < het:
        s.settimeout(max(het - time.monotonic(), 0.01))
        try:
            k = s.recv(65536)
        except TimeoutError:
            break
        if not k:
            break
        nd += k
    return nd


def _doc_toi(s, dau_hieu, giay=10):
    nd, het = b'', time.monotonic() + giay
    while dau_hieu not in nd:
        assert time.monotonic() < het, nd[-300:]
        s.settimeout(max(het - time.monotonic(), 0.01))
        k = s.recv(65536)
        if not k:
            break
        nd += k
    return nd


def _bo_khung(nd):
    """Thân của trả lời chunked (bỏ header, khung chunk)."""
    _, _, than = nd.partition(b'\r\n\r\n')
    ra = b''
    while than:
        dai, _, con = than.partition(b'\r\n')
        n = int(dai, 16)
        if n == 0:
            break
        ra, than = ra + con[:n], con[n + 2:]
    return ra


def test_ping_khi_bi_danh_thuc_lien_tuc_ma_khong_co_gi(may):
    """Người không có quyền địa bàn nào: sự kiện của địa bàn khác tới liên tục (luồng bị đánh thức mỗi giây, đọc không thấy gì) → hai bản
    đều chỉ gửi đúng một `: ping`, tới sau 15 giây (±0,9) kể từ lúc mở, không gì khác."""
    c = _gieo(may)
    db0 = c['db'][0]
    luong, mo = {}, {}
    for k, g in (('py', may.py_goc), ('rs', may.cua.goc)):
        mo[k] = time.monotonic()
        luong[k] = _mo(g, c['chuoi']['nv_khac'])
    dung = threading.Event()

    def ban():
        with Session(may.engine) as p:
            while not dung.wait(0.4):
                dong_bo.emit(p, 'them', 'thu', 'x', db0, {'a': 1})
                p.commit()
    t = threading.Thread(target=ban)
    t.start()
    try:
        nd = {}
        kq = {}

        toi = {}

        def doc(k):
            nd[k] = _doc_toi(luong[k], b': ping', 18)
            toi[k] = time.monotonic() - mo[k]
            nd[k] += _doc(luong[k], max(17.5 - toi[k], 0.1))
        ds = [threading.Thread(target=doc, args=(k,)) for k in luong]
        for x in ds:
            x.start()
        for x in ds:
            x.join(30)
        for k in luong:
            kq[k] = _bo_khung(nd[k])
    finally:
        dung.set()
        t.join(10)
        for s in luong.values():
            s.close()
    assert kq['py'] == kq['rs'] == b': ping\n\n', kq
    assert all(14.9 <= x <= 15.9 for x in toi.values()), toi


def _canh_con_hoi(m):
    """Tác vụ canh của cửa vừa hỏi CSDL trong 1,5 giây qua (câu xac_thuc.con_dung_duoc của su_kien.rs)."""
    return _dem(m, "SELECT count(*) FROM pg_stat_activity WHERE application_name = 'banin-may-chu' AND datname = current_database() "
                   "AND query LIKE 'SELECT u.b FROM phien_dang_nhap%' AND query_start > now() - interval '1.5 seconds'")


def test_khach_ngat_giua_chung_tac_vu_canh_thoi_hoi(may):
    """30 luồng qua cửa, khách đóng kết nối (một nửa đóng thường, một nửa RST) khi không có gì để gửi: cửa phải thấy ngay (như Starlette
    nghe http.disconnect) — tác vụ canh thôi hỏi CSDL trong vài giây, không đợi tới lần ping 15 giây."""
    c = _gieo(may)
    ds = [_mo(may.cua.goc, c['chuoi']['admin']) for _ in range(30)]
    for s in ds:
        assert b'200 OK' in _doc_toi(s, b'\r\n\r\n')
    time.sleep(2)
    assert _canh_con_hoi(may) >= 1
    for i, s in enumerate(ds):
        if i % 2:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, b'\x01\x00\x00\x00\x00\x00\x00\x00')
        s.close()
    het = time.monotonic() + 6
    while _canh_con_hoi(may):
        assert time.monotonic() < het, 'tác vụ canh vẫn hỏi CSDL 6 giây sau khi mọi khách đã ngắt'
        time.sleep(0.5)


def test_khoa_nguoi_hay_het_han_giua_luong_thi_het_phien(may):
    """Luồng đang mở (Python và cửa): người bị khóa / phiên hết hạn giữa chừng → cả hai gửi đúng `event: het_phien` rồi đóng, không gửi sự
    kiện nào sau đó."""
    c = _gieo(may)
    db0 = c['db'][0]
    for ten, cau in (('nv', 'UPDATE nguoi_dung SET khoa = true WHERE id = :x'),
                     ('admin', 'UPDATE phien_dang_nhap SET het_han_luc = now() WHERE thiet_bi_id = :x')):
        x = c['nd'][ten] if 'nguoi_dung' in cau else c['tb'][ten]
        luong = {k: _mo(g, c['chuoi'][ten]) for k, g in (('py', may.py_goc), ('rs', may.cua.goc))}
        nd = {k: _doc_toi(s, b'\r\n\r\n') for k, s in luong.items()}
        time.sleep(1.5)
        _sql(may, cau, x=x)
        with Session(may.engine) as p:
            dong_bo.emit(p, 'them', 'thu', 'sau_khoa', db0, {'a': 1})
            p.commit()
        for k, s in luong.items():
            nd[k] += _doc_toi(s, b'event: het_phien')
            nd[k] += _doc(s, 2.5)
            s.close()
        than = {k: _bo_khung(v + b'0\r\n\r\n' if not v.endswith(b'0\r\n\r\n') else v) for k, v in nd.items()}
        assert than['py'] == than['rs'] == b'event: het_phien\ndata: {}\n\n', (ten, than)


def test_nhieu_nguoi_nghe_thu_tu_va_mot_lan_sau_ghi_rust(may):
    """40 luồng (admin / nhân viên địa bàn 0 / nhân viên địa bàn 1) mở qua cửa trong lúc máy thợ qua cửa nhận → gia hạn → xong: mỗi luồng
    nhận đúng các sự kiện việc của mình, theo id tăng dần, không trùng."""
    c = _gieo(may)
    db0, db1 = c['db']
    ai = ['admin', 'nv', 'nv_khac'] * 13 + ['admin']
    ds = [(a, _mo(may.cua.goc, c['chuoi'][a])) for a in ai]
    try:
        for _, s in ds:
            assert b'200 OK' in _doc_toi(s, b'\r\n\r\n')
        time.sleep(1.5)
        for d in (db0, db1):
            _viec_sql(may, d, 'nghe')
            _viec_sql(may, d, 'nghe')
        h = {**so_cua.CUNG_HOST, **c['h']['tho_a']}
        for _ in range(4):
            v = _nhan(may.cua.goc, c['chuoi']['tho_a'], {'loai': ['nghe']}).json()['viec']
            assert http_that.goi('POST', f'{may.cua.goc}/api/v1/viec/{v["id"]}/gia-han', headers=h, json={'lan_nhan': 1, 'tien_do': 50}).status_code == 200
            assert http_that.goi('POST', f'{may.cua.goc}/api/v1/viec/{v["id"]}/xong', headers=h, json={'lan_nhan': 1}).status_code == 200
        time.sleep(3)
        nhan = {}
        for a, s in ds:
            nd = _doc(s, 0.5)
            nhan.setdefault(a, []).append(nd)
    finally:
        for _, s in ds:
            s.close()
    for a, cac in nhan.items():
        for nd in cac:
            dong = [x for x in nd.decode('utf-8', 'replace').split('\n') if x.startswith('id: ') or x.startswith('data: ')]
            ids = [int(x[4:]) for x in dong if x.startswith('id: ')]
            dl = [json.loads(x[6:]) for x in dong if x.startswith('data: ')]
            assert ids == sorted(set(ids)), a
            dia_ban = {d['dia_ban_id'] for d in dl}
            assert len(dl) == {'admin': 12, 'nv': 6, 'nv_khac': 6}[a], (a, len(dl))
            assert dia_ban == {'admin': {db0, db1}, 'nv': {db0}, 'nv_khac': {db1}}[a]


# ------------------------------------------------------------------------------------------------------------ kiểm chéo lượt 2
def _goi(m, ben, chuoi, duong, than, khoa=None):
    h = {**so_cua.CUNG_HOST, 'Authorization': f'Bearer {chuoi}'}
    if khoa is not None:
        h['Idempotency-Key'] = khoa
    goc = m.cua.goc if ben == 'rs' else m.py_goc
    return http_that.goi('POST', f'{goc}{duong}', headers=h, json=than, timeout=60)


def _cung_luc(viec):
    """Chạy các hàm cùng lúc (rào) → kết quả theo thứ tự."""
    rao, kq = threading.Barrier(len(viec)), [None] * len(viec)

    def chay(i, f):
        rao.wait()
        kq[i] = f()
    ds = [threading.Thread(target=chay, args=(i, f)) for i, f in enumerate(viec)]
    for t in ds:
        t.start()
    for t in ds:
        t.join(60)
    return kq


def test_huy_va_bao_xong_cung_luc_dung_mot_ben_thang(may):
    """Người hủy và máy thợ báo xong cùng lúc (xen Python / cửa): đúng một bên 200, bên kia 409 đúng mã (mat_viec / viec_da_ket_thuc);
    trạng thái cuối khớp bên thắng, đúng hai sự kiện của việc (nhận + bên thắng), nhật ký đúng `nhan` rồi bên thắng."""
    c = _gieo(may)
    db0 = c['db'][0]
    for vong in range(8):
        j = _viec_sql(may, db0, f'dua_huy_{vong}')
        ben_tho, ben_nguoi = ('rs', 'py') if vong % 2 else ('py', 'rs')
        if vong % 4 >= 2:
            ben_nguoi = ben_tho
        v = _goi(may, 'rs', c['chuoi']['tho_a'], '/api/v1/viec/nhan', {'loai': [f'dua_huy_{vong}']}).json()['viec']
        assert v['id'] == j
        xong, huy = _cung_luc([
            lambda: _goi(may, ben_tho, c['chuoi']['tho_a'], f'/api/v1/viec/{j}/xong', {'lan_nhan': 1, 'ket_qua': {'v': vong}}),
            lambda: _goi(may, ben_nguoi, c['chuoi']['nv'], f'/api/v1/viec/{j}/huy', None)])
        assert sorted([xong.status_code, huy.status_code]) == [200, 409], (vong, xong.text[:200], huy.text[:200])
        thang = 'xong' if xong.status_code == 200 else 'huy'
        thua = huy if thang == 'xong' else xong
        assert thua.json()['ma'] == ('viec_da_ket_thuc' if thang == 'xong' else 'mat_viec')
        assert thua.json()['hien_tai']['trang_thai'] == thang
        assert _dem(may, 'SELECT trang_thai FROM viec WHERE id = :i', i=j) == thang
        assert _dem(may, "SELECT count(*) FROM su_kien WHERE doi_tuong = 'viec' AND doi_tuong_id = :i", i=str(j)) == 2
        assert _dem(may, "SELECT string_agg(hanh_dong, ',' ORDER BY id) FROM nhat_ky WHERE doi_tuong = 'viec' AND doi_tuong_id = :i",
                    i=str(j)) == f'nhan,{thang}'


def test_gia_han_va_may_khac_nhan_lai_viec_qua_han_cung_luc(may):
    """Việc vừa quá hạn thuê: máy cũ gia hạn đúng lúc máy khác xin việc (xen Python / cửa). Hai kết cục hợp lệ — máy cũ giữ (gia hạn 200,
    máy kia không được gì) hay máy kia lấy (lần nhận 2, máy cũ 409 mat_viec); không bao giờ cả hai cùng giữ."""
    c = _gieo(may)
    db0 = c['db'][0]
    for vong in range(10):
        loai = f'qua_han_{vong}'
        j = _viec_sql(may, db0, loai, trang_thai="'dang_lam'", so_lan_nhan='1', han_thue="now() - interval '1 second'",
                      thiet_bi_nhan_id=str(c['tb']['tho_a']))
        b_a, b_b = ('rs', 'py') if vong % 2 else ('py', 'rs')
        if vong % 4 >= 2:
            b_b = b_a
        gh, nh = _cung_luc([
            lambda: _goi(may, b_a, c['chuoi']['tho_a'], f'/api/v1/viec/{j}/gia-han', {'lan_nhan': 1, 'tien_do': 5}),
            lambda: _goi(may, b_b, c['chuoi']['tho_b'], '/api/v1/viec/nhan', {'loai': [loai]})])
        assert nh.status_code == 200, nh.text
        v = nh.json()['viec']
        tb, lan = _sql(may, 'SELECT thiet_bi_nhan_id, so_lan_nhan FROM viec WHERE id = :i', i=j).one()
        if gh.status_code == 200:
            assert v is None and (tb, lan) == (c['tb']['tho_a'], 1) and gh.json()['tien_do'] == 5, (vong, nh.text)
        else:
            assert gh.status_code == 409 and gh.json()['ma'] == 'mat_viec', gh.text
            assert v['id'] == j and (tb, lan) == (c['tb']['tho_b'], 2), (vong, v)


@pytest.mark.parametrize('ben', ['py', 'rs', 'xen'])
def test_xong_cung_khoa_gui_cung_luc(may, ben):
    """Máy thợ mất mạng gửi lại báo xong cùng Idempotency-Key, hai lần cùng lúc: cả hai 200 cùng thân từng byte (lần sau nhận phản hồi đã
    lưu, không 409 mat_viec), một nhật ký `xong`, một sự kiện xong."""
    c = _gieo(may)
    db0 = c['db'][0]
    for vong in range(4):
        j = _viec_sql(may, db0, f'lap_{ben}_{vong}')
        v = _goi(may, 'py', c['chuoi']['tho_a'], '/api/v1/viec/nhan', {'loai': [f'lap_{ben}_{vong}']}).json()['viec']
        assert v['id'] == j
        b1, b2 = {'py': ('py', 'py'), 'rs': ('rs', 'rs'), 'xen': ('py', 'rs') if vong % 2 else ('rs', 'py')}[ben]
        than = {'lan_nhan': 1, 'ket_qua': {'so': 1.5, 'chu': 'Thôn Ấ', 'ds': [None, True]}}
        k = f'kc2-xong-{ben}-{vong}'
        r1, r2 = _cung_luc([lambda: _goi(may, b1, c['chuoi']['tho_a'], f'/api/v1/viec/{j}/xong', than, k),
                            lambda: _goi(may, b2, c['chuoi']['tho_a'], f'/api/v1/viec/{j}/xong', than, k)])
        assert r1.status_code == r2.status_code == 200, (r1.text[:200], r2.text[:200])
        assert r1.json() == r2.json()
        # phản hồi phát lại (cả bản Python) viết theo thứ tự khóa của JSONB, khác lần đầu; hai bản phát lại trùng từng byte
        r3 = _goi(may, 'py', c['chuoi']['tho_a'], f'/api/v1/viec/{j}/xong', than, k)
        r4 = _goi(may, 'rs', c['chuoi']['tho_a'], f'/api/v1/viec/{j}/xong', than, k)
        assert r3.status_code == r4.status_code == 200 and r4.headers['x-banin-cua'] == 'rust'
        assert r3.content == r4.content and r3.content in (r1.content, r2.content) and r1.content != r2.content
        assert _dem(may, "SELECT count(*) FROM nhat_ky WHERE doi_tuong = 'viec' AND doi_tuong_id = :i AND hanh_dong = 'xong'", i=str(j)) == 1
        assert _dem(may, "SELECT count(*) FROM su_kien WHERE doi_tuong = 'viec' AND doi_tuong_id = :i", i=str(j)) == 2


def test_nhat_ky_gui_lai_cung_luc_khong_trung_dong(may):
    """Máy thợ gửi lại cùng một lô nhật ký nhiều lần cùng lúc (xen Python / cửa): khóa dòng việc giữ cho đuôi nhật ký không trùng — cuối
    cùng đúng `tong` và các dòng của lô, như gửi một lần."""
    c = _gieo(may)
    db0 = c['db'][0]
    j = _viec_sql(may, db0, 'nk_lap')
    assert _goi(may, 'rs', c['chuoi']['tho_a'], '/api/v1/viec/nhan', {'loai': ['nk_lap']}).json()['viec']['id'] == j
    NK = f'/api/v1/tho/viec/{j}/nhat-ky'
    for dot in range(3):
        than = {'lan_nhan': 1, 'dau': 1 + 40 * dot, 'dong': [f'đợt {dot} dòng {i} — é́' for i in range(40)]}
        kq = _cung_luc([lambda b=b: _goi(may, b, c['chuoi']['tho_a'], NK, than) for b in ('py', 'rs') * 4])
        assert all(r.status_code == 200 for r in kq), [r.text[:200] for r in kq]
    nk = _dem(may, 'SELECT nhat_ky_truc_tiep FROM viec WHERE id = :i', i=j)
    assert nk['tong'] == 120 and nk['dong'] == [f'đợt {d} dòng {i} — é́' for d in range(3) for i in range(40)]


def test_khoa_tho_cap_qua_cua_dung_duoc_o_hai_ban(may):
    """Khóa máy thợ cấp qua cửa (POST /quan-tri/may-tho): chuỗi dạng token_urlsafe(32), CSDL chỉ giữ sha256; khóa dùng được ngay để nhận
    việc / gia hạn ở cả hai bản, mọi ghi của nó mang nguồn `ocr`; khóa đó gọi tuyến không phải của máy thợ thì 403 như Python."""
    c = _gieo(may)
    db0 = c['db'][0]
    r = may.rs.post('/api/v1/quan-tri/may-tho', headers=c['h']['admin'], json={'ten': 'Máy thợ kiểm chéo'})
    assert r.status_code == 200 and r.headers['x-banin-cua'] == 'rust', r.text
    khoa, tb = r.json()['khoa'], r.json()['thiet_bi']
    assert len(khoa) == 43 and all(ch.isalnum() or ch in '-_' for ch in khoa)
    assert tb['loai'] == 'tho' and tb['ten'] == 'Máy thợ kiểm chéo'
    assert khoa not in json.dumps(_dem(may, 'SELECT json_agg(p) FROM phien_dang_nhap p WHERE thiet_bi_id = :t', t=tb['id']))
    j = _viec_sql(may, db0, 'khoa_moi')
    v = _goi(may, 'py', khoa, '/api/v1/viec/nhan', {'loai': ['khoa_moi']}).json()['viec']
    assert v['id'] == j and v['thiet_bi_nhan_id'] == tb['id']
    r = _goi(may, 'rs', khoa, f'/api/v1/viec/{j}/xong', {'lan_nhan': 1})
    assert r.status_code == 200 and r.headers['x-banin-cua'] == 'rust'
    assert _dem(may, "SELECT string_agg(nguon, ',' ORDER BY id) FROM nhat_ky WHERE doi_tuong = 'viec' AND doi_tuong_id = :i",
                i=str(j)) == 'ocr,ocr'
    assert _dem(may, "SELECT count(*) FROM nhat_ky WHERE hanh_dong = 'cap_khoa_tho' AND doi_tuong_id = :t AND nguon = 'tay'",
                t=str(tb['id'])) == 1
    for ben in ('py', 'rs'):
        r = _goi(may, ben, khoa, f'/api/v1/dia-ban/{db0}/viec', {'loai': 'x'})
        assert r.status_code == 403 and r.json()['ma'] == 'khong_du_quyen', (ben, r.text)


def test_luong_dong_mo_lien_tuc_khong_ro_ket_noi_csdl(may):
    """Mở / đóng luồng qua cửa liên tục trong lúc sự kiện tới (đóng thường, RST, `mot_lan`, đóng ngay sau khi gửi yêu cầu — lúc cửa còn
    đang kiểm phiên): sau đó không kết nối nào của cửa còn đứng trong giao dịch hay đang chạy câu hỏi, tác vụ canh thôi hỏi."""
    c = _gieo(may)
    db0 = c['db'][0]
    dung = threading.Event()

    def ban():
        with Session(may.engine) as p:
            while not dung.wait(0.05):
                dong_bo.emit(p, 'them', 'thu', 'ro', db0, {'a': 'x' * 2000})
                p.commit()
    t = threading.Thread(target=ban)
    t.start()
    try:
        for vong in range(60):
            kieu = vong % 4
            if kieu == 2:
                r = may.rs.get(f'{SK}?tu=0&mot_lan=1', headers=c['h']['admin'])
                assert r.status_code == 200 and r.headers['x-banin-cua'] == 'rust'
                continue
            s = _mo(may.cua.goc, c['chuoi'][('admin', 'nv', 'nv_web')[vong % 3]])
            if kieu == 0:
                _doc_toi(s, b'\r\n\r\n')
                _doc(s, 0.2)
            if kieu in (1, 3):
                s.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, b'\x01\x00\x00\x00\x00\x00\x00\x00')
            s.close()
    finally:
        dung.set()
        t.join(10)
    het = time.monotonic() + 8
    while True:
        dang = _dem(may, "SELECT count(*) FROM pg_stat_activity WHERE application_name = 'banin-may-chu' AND datname = current_database() "
                         "AND (state <> 'idle' OR xact_start IS NOT NULL)")
        if not dang and not _canh_con_hoi(may):
            break
        assert time.monotonic() < het, f'{dang} kết nối của cửa chưa về nghỉ'
        time.sleep(0.5)
    r = may.rs.get(f'{SK}?mot_lan=1', headers=c['h']['nv'])
    assert r.status_code == 200 and r.headers['x-banin-cua'] == 'rust' and r.content == b''
