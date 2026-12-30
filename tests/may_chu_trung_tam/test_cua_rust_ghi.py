"""Tuyến ghi của cửa Rust (rust/crates/may_chu/src/tuyen_ghi) ghi CSDL đúng như máy chủ Python.

Cách so: CSDL thử chỉ có một (tạo CSDL thứ hai cần quyền CREATEDB — không dùng), nên chạy LẦN LƯỢT trên cùng CSDL: xóa bảng, đặt lại
mọi bộ đếm id về 1, gieo cùng dữ liệu, chạy cùng chuỗi yêu cầu — lần một gọi thẳng Python, lần hai qua cửa (`rust ghi *`) — rồi so từng trả
lời (mã, header, JSON; giờ và chuỗi ngẫu nhiên thay bằng dấu) và ảnh chụp MỌI bảng sau mỗi lần (giữ id: bộ đếm hai lần đi y nhau; giờ,
`luot`, chuỗi băm phiên / mã ghép thay bằng dấu; NULL của SQL khác JSON null). Ca bản Rust phải nhường Python cũng nằm trong chuỗi
(mong = 'python'). Thêm: Idempotency-Key xen kẽ Python / Rust, hai lần gửi cùng lúc, chế độ `so` không chạy lệnh ghi hai lần.
Bỏ qua khi chưa dựng nhị phân banin-may-chu hay đang chạy ở chế độ HTTP thật."""

import json
import re
import socket
import threading
import time
from pathlib import Path

import httpx
import pytest
from sqlalchemy import DateTime, func, select, text

from trung_tam import mo_hinh as M
from trung_tam.cau_hinh import Config

from . import http_that, so_cua
from .test_cua_rust import Cua, _nhi_phan, _phien

KHOA_SU_KIEN = 731_420_001                      # dong_bo.KHOA_SU_KIEN
# Đếm phiên đang CHỜ đúng khóa sự kiện ở đúng CSDL này: pg_locks là của cả cụm PostgreSQL, chạy song song (-n, mỗi tiến trình một
# CSDL _gw*) thì khóa advisory bất kỳ ở CSDL khác cũng lọt vào câu đếm không lọc — _cho tưởng lần gửi đầu đã tới chỗ chờ khóa, thả
# lần hai ra đua giữ chỗ khoa_lap, phía đến sau thành phía gốc, idempotent-replayed đảo phía (rs-py, Kiểm tổng #714). Khóa bigint
# một số: (classid << 32) | objid, objsubid = 1.
CHO_KHOA_SU_KIEN = ("SELECT count(*) FROM pg_locks WHERE locktype = 'advisory' AND NOT granted AND objsubid = 1 "
                    f"AND ((classid::bigint << 32) | objid::bigint) = {KHOA_SU_KIEN} "
                    "AND database = (SELECT oid FROM pg_database WHERE datname = current_database())")
GIO = re.compile(r'\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:[+-]\d{2}(?::?\d{2})?)?')
BO_HEADER = so_cua.BO_HEADER


class May:
    pass


@pytest.fixture(scope='module')
def may(engine_thu, url_thu, tmp_path_factory):
    """Máy chủ Python + cửa Rust bật mọi tuyến ghi, cùng CSDL thử."""
    if not _nhi_phan():
        pytest.skip('chưa dựng nhị phân banin-may-chu (cargo build trong rust/)')
    if http_that.bat():
        pytest.skip('chế độ HTTP thật dùng máy chủ khác')
    tm = tmp_path_factory.mktemp('cua_rust_ghi')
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
        # Keep-alive hạn 1 giây: tắt hẳn cạn cổng ephemeral WinError 10048 (#729), hạn dài hơn 5 giây của uvicorn thì
        # kết nối pool bị máy chủ đóng giữa chuỗi dài gây ReadError 10054 (#1092); không retry yêu cầu ghi không idempotent.
        m.py = httpx.Client(base_url=f'http://127.0.0.1:{m.cong_py}', headers=so_cua.CUNG_HOST, timeout=60,
                            limits=httpx.Limits(max_keepalive_connections=20, keepalive_expiry=1.0))

        def bat_cua(**bien):
            c = Cua(m.cong_py, {**m.bien, **bien}, tm / f'cua_{len(m.ds_cua)}.log')
            m.ds_cua.append(c)
            return c
        m.bat_cua = bat_cua
        m.cua = bat_cua(BANIN_CUA_TAT='rust ghi *')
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
        _tra_bo_dem(engine_thu, bo_dem_dau)          # bộ đếm không lùi so với trước module (máy chủ khác có thể nhớ đệm theo id)


def _bo_dem(engine):
    with engine.connect() as kn:
        return dict(kn.execute(text("SELECT sequencename, coalesce(last_value, 0) FROM pg_sequences WHERE schemaname = 'public'")).all())


def _dat_lai_bo_dem(engine):
    with engine.begin() as kn:
        for ten in _bo_dem(engine):
            kn.execute(text('SELECT setval(:s, 1, false)'), {'s': f'public."{ten}"'})


def _tra_bo_dem(engine, cu):
    moi = _bo_dem(engine)
    with engine.begin() as kn:
        for ten, gt in moi.items():
            kn.execute(text('SELECT setval(:s, :v, true)'), {'s': f'public."{ten}"', 'v': max(gt, cu.get(ten, 0), 1)})


# ------------------------------------------------------------------------------------------------------------ dữ liệu gieo
def _gieo(m):
    """Xóa bảng, bộ đếm về 1, gieo dữ liệu → ngữ cảnh (id, header đăng nhập). Hai lần gieo cho cùng id."""
    http_that.don_bang(m.engine, m.ten)
    _dat_lai_bo_dem(m.engine)
    c = {}
    with sessionmaker_(m) as p:
        def them(x):
            p.add(x)
            p.flush()
            return x
        nd = {ten: them(M.User(email=f'{ten}@gmail.com', vai=vai, ho_ten=ht, khoa=khoa)) for ten, vai, ht, khoa in (
            ('admin', 'admin', 'Quản Trị', False), ('admin2', 'admin', '', False), ('nv', 'nhan_vien', 'Nhân viên', False),
            ('nv2', 'nhan_vien', '', False), ('xem', 'nhan_vien', '', False), ('khoa', 'nhan_vien', '', True))}
        db = [them(M.Locality(ma=ma, ten_tinh=t, ten_xa=x, ma_xa=mx, **kw)) for ma, t, x, mx, kw in (
            ('bac_ninh/cam_ly', 'Bắc Ninh', 'Cẩm Lý', '07519', {}), ('bac_ninh/x_a', 'Bắc Ninh', 'Xã A', None, {}),
            ('hue/d', 'Huế', 'D', None, {}), ('hue/e', 'Huế', 'E', None, {}), ('ha_noi/c', 'Hà Nội', 'C', None, {'cat_luc': func.now()}))]
        p.add_all([M.LocalityPermission(nguoi_dung_id=nd[n].id, dia_ban_id=db[i].id, vai=v) for n, i, v in (
            ('nv', 0, 'sua'), ('nv', 1, 'xem'), ('xem', 0, 'xem'))])
        p.add_all([M.Hamlet(dia_ban_id=db[0].id, ten='Alpha', thu_tu=0, to_ban_do=['3'], thon_cu={'Zulu': ['9'], 'A': ['1']}),
                   M.Hamlet(dia_ban_id=db[0].id, ten='Beta', thu_tu=1)])
        them(M.Job(dia_ban_id=db[2].id, loai='ocr', trang_thai='cho'))
        them(M.Job(dia_ban_id=db[3].id, loai='ocr', trang_thai='xong'))
        # hàng đợi việc: quá hạn thuê đã nhận đủ 3 lần (nhận việc đặt `loi`), quá hạn còn lượt (nhận lại; nhật ký trực tiếp → JSON null)
        qua_han = text("now() - interval '1 hour'")
        them(M.Job(dia_ban_id=db[0].id, loai='doc_ban_do', trang_thai='dang_lam', so_lan_nhan=3, han_thue=qua_han))
        viec_qh = them(M.Job(dia_ban_id=db[0].id, loai='doc_ban_do', trang_thai='dang_lam', so_lan_nhan=1, han_thue=qua_han, tien_do=40,
                              thong_bao='Cũ', ket_qua={'x': 1}, nhat_ky_truc_tiep={'tong': 2, 'dong': ['a', 'b']}))
        phien = {'admin': _phien(p, nd['admin']), 'nv': _phien(p, nd['nv']), 'nv_web': _phien(p, nd['nv'], 'web'),
                 'nv_xuat': _phien(p, nd['nv']), 'nv2': _phien(p, nd['nv2']), 'xem': _phien(p, nd['xem']),
                 'khoa': _phien(p, nd['khoa']), 'tho': _phien(p, nd['admin'], 'tho')}
        p.commit()
    c.update({f'id_{k}': v.id for k, v in nd.items()})
    c.update({f'db{i}': d.id for i, d in enumerate(db)})
    c['tb_nv_web'] = phien['nv_web']['tb']
    c['id_viec_qh'] = viec_qh.id
    c['h'] = {k: {'Authorization': f'Bearer {v["chuoi"]}'} for k, v in phien.items()}
    c['h'][None] = {}
    return c


def sessionmaker_(m):
    from sqlalchemy.orm import Session
    return Session(m.engine, expire_on_commit=False)


# ------------------------------------------------------------------------------------------------------------ chuỗi yêu cầu
def B(ten, ai, pt, duong, mong='rust', khoa=None, luu=None, bo=(), **kw):
    return {'ten': ten, 'ai': ai, 'pt': pt, 'duong': duong, 'mong': mong, 'khoa': khoa, 'luu': luu, 'bo': bo, 'kw': kw}


ND, Q, TB = '/api/v1/quan-tri/nguoi-dung', '/api/v1/quan-tri/nguoi-dung/{id_nv}/quyen', '/api/v1/quan-tri/thiet-bi'
THON_MOI = {'ten': '  Thôn   Mới ', 'to_ban_do': ['012', '12', ' ', '3'], 'thon_cu': {' B ': ['01'], 'A': [], 'B': ['2'], ' ': ['7']}}
JSON = {'Content-Type': 'application/json'}
MA_GHEP = ('ma', 'lien_ket', 'qr')
V_DB, NHAN, TT, MT = '/api/v1/dia-ban/{db0}/viec', '/api/v1/viec/nhan', '/api/v1/tho/thong-tin', '/api/v1/quan-tri/may-tho'
VA, VB, VC, NK = '/api/v1/viec/{id_viec_a}', '/api/v1/viec/{id_viec_b}', '/api/v1/viec/{id_viec_c}', '/api/v1/tho/viec/{id_viec_a}/nhat-ky'
# Việc A phải là loại máy thợ nhận được: doi_ten_doi bị chặn tạo qua tuyến generic (#1027), buoc_1 thuộc CHI_MAY_CHU
# (chỉ máy chủ nhận) — đổi sang buoc_1 ở 41ef436 làm bước nhan không nhận được việc A, xong/xong_lai cùng 409 mat_viec
# hai bên nên không có phản hồi lưu để phát lại (Kiểm #705, #1060). Loại tự đặt viec_thu: không ai khác trong chuỗi nhận.
VIEC_A = b'{"loai": "viec_thu", "tham_so": {"a": 1.10, "b": 1e2, "c": [true, null, -0], "d": "\\u00e9", "a": 2.50}}'
THU_MUC = [{'goc': 'D:/Quét', 'so_pdf': 3, 'con': [{'ten': 'Thôn A', 'so_pdf': 2}]}]
# giay_thue 3600 (trần) ở mọi bước nhận thành công: chuỗi ~300 yêu cầu dưới tải Kiểm tổng có thể chạy quá hạn thuê
# 60–300 giây, việc đang giữ hết hạn giữa chuỗi bị giao lại ở bước nhận sau → thêm su_kien/lan_nhan lệch hai lượt
# (flake #1060, Kiểm #702/#704). Hạn thuê không phải thứ chuỗi này kiểm (test_viec kiểm riêng); han_thue đã che giờ.
MAY_A = {'loai': ['doi_ten_doi', 'viec_thu'], 'dia_ban_id': '{db0}', 'giay_thue': 3600, 'may': {'ten_may': 'MAY-A', 'llm': {'ok': True}}}

BUOC = [
    # --- quản trị người dùng
    B('them', 'admin', 'POST', ND, json={'email': 'Moi.Nguoi@Gmail.com', 'ho_ten': ' Người  Mới', 'vai': 'nhan_vien'}, luu='nd_moi'),
    B('them_email_ky_tu_1f', 'admin', 'POST', ND, json={'email': 'f@gmail.com'}),
    B('them_trung', 'admin', 'POST', ND, json={'email': 'moi.nguoi@gmail.com'}),
    B('them_mac_dinh', 'admin', 'POST', ND, json={'email': 'ba@gmail.com', 'thua': [1, {'x': None}]}),
    B('them_khong_content_type', 'admin', 'POST', ND, 'python', content=b'{"email": "e@gmail.com", "vai": "admin"}'),
    B('them_nv', 'nv', 'POST', ND, json={'email': 'x@gmail.com'}),
    B('them_chua_dang_nhap', None, 'POST', ND, json={'email': 'x@gmail.com'}),
    B('them_khoa', 'khoa', 'POST', ND, json={'email': 'x@gmail.com'}),
    B('them_tho', 'tho', 'POST', ND, json={'email': 'x@gmail.com'}),
    B('them_email_sai', 'admin', 'POST', ND, json={'email': 'khong-a-cong'}),
    B('them_email_dai', 'admin', 'POST', ND, json={'email': 'a@' + 'b' * 320}),
    B('them_thieu', 'admin', 'POST', ND, json={}),
    B('them_kieu_sai', 'admin', 'POST', ND, json={'email': 'c@gmail.com', 'vai': 'sep', 'ho_ten': 5}),
    B('them_null', 'admin', 'POST', ND, json={'email': None, 'ho_ten': None, 'vai': None}),
    B('them_json_hong', 'admin', 'POST', ND, 'python', content=b'{"email": ', headers=JSON),
    B('them_json_hong_chua_dang_nhap', None, 'POST', ND, 'python', content=b'{', headers=JSON),
    B('them_text', 'admin', 'POST', ND, 'python', content=b'{"email": "d@gmail.com"}', headers={'Content-Type': 'text/plain'}),
    B('them_mang', 'admin', 'POST', ND, 'python', json=[1]),
    B('them_rong', 'admin', 'POST', ND, 'python', content=b'', headers=JSON),
    B('them_dau', 'admin', 'POST', ND, 'python', json={'email': 'Đ@gmail.com'}),
    B('them_nul', 'admin', 'POST', ND, 'python', json={'email': 'n@gmail.com', 'ho_ten': 'a\x00b'}, bo=('loi', 'ma_loi')),
    B('sua', 'admin', 'PATCH', ND + '/{id_nv}', json={'phien_ban': 1, 'ho_ten': 'Nhân Viên', 'khoa': False}),
    B('sua_ban_cu', 'admin', 'PATCH', ND + '/{id_nv}', json={'phien_ban': 1, 'ho_ten': 'Khác'}),
    B('sua_khong_co', 'admin', 'PATCH', ND + '/999999', json={'phien_ban': 1}),
    B('sua_tu_khoa', 'admin', 'PATCH', ND + '/{id_admin}', json={'phien_ban': 1, 'khoa': True}),
    B('sua_tu_bo_admin', 'admin', 'PATCH', ND + '/{id_admin}', json={'phien_ban': 1, 'vai': 'nhan_vien'}),
    B('sua_tu_giu', 'admin', 'PATCH', ND + '/{id_admin}', json={'phien_ban': 1, 'vai': 'admin', 'khoa': False}),
    B('sua_so_chu', 'admin', 'PATCH', ND + '/{id_nv}', 'python', json={'phien_ban': '2'}),
    B('sua_thieu', 'admin', 'PATCH', ND + '/{id_nv}', json={'ho_ten': 'x', 'vai': 'sep'}),
    B('sua_null', 'admin', 'PATCH', ND + '/{id_nv}', json={'phien_ban': 3, 'ho_ten': None, 'vai': None, 'khoa': None}),
    B('sua_khoa_nguoi', 'admin', 'PATCH', ND + '/{id_admin2}', json={'phien_ban': 1, 'khoa': True, 'vai': 'nhan_vien'}),
    B('sua_khoa_chu', 'admin', 'PATCH', ND + '/{id_nv2}', 'python', json={'phien_ban': 1, 'khoa': 'yes'}),
    B('sua_nv', 'nv', 'PATCH', ND + '/{id_nv2}', json={'phien_ban': 2}),
    B('quyen_doi', 'admin', 'PUT', Q + '/bac_ninh/x_a', json={'vai': 'sua'}),
    B('quyen_moi', 'admin', 'PUT', ND + '/{nd_moi}/quyen/bac_ninh/cam_ly', json={'vai': 'xem'}),
    B('quyen_giu', 'admin', 'PUT', ND + '/{nd_moi}/quyen/bac_ninh/cam_ly', json={'vai': 'xem'}),
    B('quyen_khong_dia_ban', 'admin', 'PUT', Q + '/khong/co', json={'vai': 'xem'}),
    B('quyen_khong_nguoi', 'admin', 'PUT', ND + '/999999/quyen/bac_ninh/cam_ly', json={'vai': 'xem'}),
    B('quyen_vai_sai', 'admin', 'PUT', Q + '/bac_ninh/cam_ly', json={'vai': 'doc'}),
    B('quyen_ma_hoa', 'admin', 'PUT', Q + '/bac_ninh%2Fx_a', 'python', json={'vai': 'xem'}),
    B('quyen_nv', 'nv', 'PUT', Q + '/bac_ninh/cam_ly', json={'vai': 'sua'}),
    B('bo_quyen', 'admin', 'DELETE', ND + '/{nd_moi}/quyen/bac_ninh/cam_ly'),
    B('bo_quyen_lai', 'admin', 'DELETE', ND + '/{nd_moi}/quyen/bac_ninh/cam_ly'),
    B('bo_quyen_khong_dia_ban', 'admin', 'DELETE', ND + '/{nd_moi}/quyen/khong/co'),
    B('thu_hoi', 'admin', 'POST', TB + '/{tb_nv_web}/thu-hoi', content=b'bo qua', headers={'Content-Type': 'text/plain'}),
    B('thu_hoi_lai', 'admin', 'POST', TB + '/{tb_nv_web}/thu-hoi'),
    B('thu_hoi_khong_co', 'admin', 'POST', TB + '/999999/thu-hoi'),
    B('thu_hoi_nv', 'nv', 'POST', TB + '/{tb_nv_web}/thu-hoi'),
    B('may_da_thu_hoi', 'nv_web', 'POST', '/api/v1/ma-ghep', json={}),
    # --- địa bàn
    B('db_them', 'admin', 'POST', '/api/v1/dia-ban', khoa='k-db', json={'ma': 'tinh_moi/xa_moi', 'ten_tinh': 'Tỉnh Mới', 'ten_xa': 'Xã Mới'}),
    B('db_them_lai', 'admin', 'POST', '/api/v1/dia-ban', khoa='k-db', json={'ma': 'tinh_moi/xa_moi', 'ten_tinh': 'Tỉnh Mới', 'ten_xa': 'Xã Mới'}),
    B('db_them_khoa_khac_than', 'admin', 'POST', '/api/v1/dia-ban', khoa='k-db', json={'ma': 'tinh_moi/xa_moi', 'ten_tinh': 'T', 'ten_xa': 'X'}),
    B('db_khoa_rong', 'admin', 'POST', '/api/v1/dia-ban', khoa='', json={'ma': 'a/b', 'ten_tinh': 'A', 'ten_xa': 'B'}),
    B('db_khoa_dai', 'admin', 'POST', '/api/v1/dia-ban', khoa='x' * 101, json={'ma': 'a/b', 'ten_tinh': 'A', 'ten_xa': 'B'}),
    B('db_khoa_dai_body_sai', 'admin', 'POST', '/api/v1/dia-ban', khoa='x' * 101, json={}),
    B('db_trung', 'admin', 'POST', '/api/v1/dia-ban', json={'ma': 'bac_ninh/cam_ly', 'ten_tinh': 'X', 'ten_xa': 'Y'}),
    B('db_sai', 'admin', 'POST', '/api/v1/dia-ban', json={'ma': 'Bac/x', 'ten_tinh': '', 'ma_xa': '123'}),
    B('db_nv', 'nv', 'POST', '/api/v1/dia-ban', khoa='k-nv', json={'ma': 'a/b', 'ten_tinh': 'A', 'ten_xa': 'B'}),
    B('db_sua', 'admin', 'PATCH', '/api/v1/dia-ban/{db0}', khoa='k-sua', json={'phien_ban': 1, 'ten_xa': 'Cẩm Lý Mới', 'ma_xa': None}),
    B('db_sua_lai', 'admin', 'PATCH', '/api/v1/dia-ban/{db0}', khoa='k-sua', json={'phien_ban': 1, 'ten_xa': 'Cẩm Lý Mới', 'ma_xa': None}),
    B('db_sua_ban_cu', 'admin', 'PATCH', '/api/v1/dia-ban/{db0}', json={'phien_ban': 1, 'ten_tinh': 'X'}),
    B('db_sua_khong_co', 'admin', 'PATCH', '/api/v1/dia-ban/999999', khoa='k-404', json={'phien_ban': 1}),
    B('db_sua_null', 'admin', 'PATCH', '/api/v1/dia-ban/{db0}', 'python', json={'phien_ban': 2, 'ten_tinh': None}, bo=('loi', 'ma_loi')),
    B('db_sua_ma_xa', 'admin', 'PATCH', '/api/v1/dia-ban/{db0}', json={'phien_ban': 2, 'ma_xa': '07520'}),
    # --- thôn
    B('thon_them', 'nv', 'POST', '/api/v1/dia-ban/{db0}/thon', khoa='k-thon', json=THON_MOI, luu='thon_moi'),
    B('thon_them_lai', 'nv', 'POST', '/api/v1/dia-ban/{db0}/thon', khoa='k-thon', json=THON_MOI),
    B('thon_them_chi_xem', 'xem', 'POST', '/api/v1/dia-ban/{db0}/thon', json={'ten': 'X'}),
    B('thon_them_khong_quyen', 'nv2', 'POST', '/api/v1/dia-ban/{db1}/thon', json={'ten': 'X'}),
    B('thon_them_khong_dia_ban', 'nv', 'POST', '/api/v1/dia-ban/999999/thon', json={'ten': 'X'}),
    B('thon_trung', 'nv', 'POST', '/api/v1/dia-ban/{db0}/thon', khoa='k-trung', json={'ten': 'Thôn Mới'}),
    B('thon_long_sai', 'nv', 'POST', '/api/v1/dia-ban/{db0}/thon', 'python', json={'ten': 'X', 'thon_cu': {'a': [1]}}),
    B('thon_rong', 'nv', 'POST', '/api/v1/dia-ban/{db0}/thon', json={'ten': '', 'to_ban_do': 'x', 'thon_cu': []}),
    B('thon_so_chu', 'nv', 'POST', '/api/v1/dia-ban/{db0}/thon', 'python', json={'ten': 'Y', 'thu_tu': '3'}),
    B('thon_lon', 'nv', 'POST', '/api/v1/dia-ban/{db0}/thon', 'python', json={'ten': 'Lớn', 'to_ban_do': ['1'] * 300000}),
    B('thon_sua', 'nv', 'PATCH', '/api/v1/thon/{thon_moi}', json={'phien_ban': 1, 'thon_cu': {'Z': ['1'], 'A': ['02']}, 'thu_tu': 5}),
    B('thon_sua_ban_cu', 'nv', 'PATCH', '/api/v1/thon/{thon_moi}', json={'phien_ban': 1, 'ten': 'X'}),
    B('thon_doi_ten_trung', 'nv', 'PATCH', '/api/v1/thon/{thon_moi}', khoa='k-ten', json={'phien_ban': 2, 'ten': ' Alpha '}),
    B('thon_sua_null', 'nv', 'PATCH', '/api/v1/thon/{thon_moi}', 'python', json={'phien_ban': 2, 'thu_tu': None}),
    B('thon_sua_khong_co', 'nv', 'PATCH', '/api/v1/thon/999999', json={'phien_ban': 1}),
    B('thon_sua_chi_xem', 'xem', 'PATCH', '/api/v1/thon/{thon_moi}', json={'phien_ban': 2}),
    B('thon_sua_rong', 'nv', 'PATCH', '/api/v1/thon/{thon_moi}', json={'phien_ban': 2}),
    B('thon_xoa_ban_cu', 'nv', 'DELETE', '/api/v1/thon/{thon_moi}?phien_ban=1'),
    B('thon_xoa_thieu', 'nv', 'DELETE', '/api/v1/thon/{thon_moi}'),
    B('thon_xoa_chu', 'nv', 'DELETE', '/api/v1/thon/{thon_moi}?phien_ban=abc', 'python'),
    B('thon_xoa', 'nv', 'DELETE', '/api/v1/thon/{thon_moi}?phien_ban=2&phien_ban=3', khoa='k-xoa'),
    B('thon_xoa_lai_404', 'nv', 'DELETE', '/api/v1/thon/{thon_moi}?phien_ban=2&phien_ban=3', khoa='k-xoa'),
    B('thon_xoa_het', 'nv', 'DELETE', '/api/v1/thon/{thon_moi}?phien_ban=3'),
    B('thon_khoa_dai', 'nv', 'POST', '/api/v1/dia-ban/{db0}/thon', khoa='y' * 101, json={'ten': 'Z'}),
    # --- cất địa bàn
    B('cat', 'admin', 'POST', '/api/v1/quan-tri-dia-ban/cat', json={'dia_ban': ' hue/e '}),
    B('cat_lai', 'admin', 'POST', '/api/v1/quan-tri-dia-ban/cat', json={'dia_ban': 'hue/e'}),
    B('cat_dang_co_viec', 'admin', 'POST', '/api/v1/quan-tri-dia-ban/cat', json={'dia_ban': 'hue/d'}),
    B('cat_da_cat_tu_truoc', 'admin', 'POST', '/api/v1/quan-tri-dia-ban/cat', json={'dia_ban': 'ha_noi/c'}),
    B('cat_trong', 'admin', 'POST', '/api/v1/quan-tri-dia-ban/cat', json={}),
    B('cat_kieu_sai', 'admin', 'POST', '/api/v1/quan-tri-dia-ban/cat', json={'dia_ban': 5}),
    B('cat_nv', 'nv', 'POST', '/api/v1/quan-tri-dia-ban/cat', json={'dia_ban': 'hue/d'}),
    # --- đăng xuất, mã ghép
    B('ma_ghep', 'nv', 'POST', '/api/v1/ma-ghep', json={}, bo=MA_GHEP),
    B('ma_ghep_dia_ban', 'nv', 'POST', '/api/v1/ma-ghep', json={'dia_ban_id': '{db0}', 'trang': None}, bo=MA_GHEP),
    B('ma_ghep_khong_quyen', 'nv2', 'POST', '/api/v1/ma-ghep', json={'dia_ban_id': '{db0}'}),
    B('ma_ghep_khong_dia_ban', 'nv', 'POST', '/api/v1/ma-ghep', json={'dia_ban_id': 999999}),
    B('ma_ghep_goc', 'nv', 'POST', '/api/v1/ma-ghep', 'python', json={'goc': 'http://a.b:8000', 'trang': 'chup'}, bo=MA_GHEP),
    B('ma_ghep_goc_sai', 'nv', 'POST', '/api/v1/ma-ghep', json={'goc': 'ftp://x', 'trang': 'x'}),
    B('ma_ghep_tho', 'tho', 'POST', '/api/v1/ma-ghep', json={}),
    # mục đích của mã (BM-5): mã điện thoại cửa tự làm; mã cài máy thợ (kiểm quản trị viên, nhật ký ghi mục đích) nhường Python
    B('ma_ghep_dien_thoai', 'nv', 'POST', '/api/v1/ma-ghep', json={'muc_dich': 'dien_thoai'}, bo=MA_GHEP),
    B('ma_ghep_cai', 'admin', 'POST', '/api/v1/ma-ghep', 'python', json={'muc_dich': 'cai_may_tho'}, bo=MA_GHEP),
    B('ma_ghep_cai_nv', 'nv', 'POST', '/api/v1/ma-ghep', 'python', json={'muc_dich': 'cai_may_tho'}),
    B('ma_ghep_muc_dich_sai', 'nv', 'POST', '/api/v1/ma-ghep', json={'muc_dich': 'quan_tri'}),
    B('ma_ghep_muc_dich_null', 'nv', 'POST', '/api/v1/ma-ghep', json={'muc_dich': None}),
    B('dang_xuat', 'nv_xuat', 'POST', '/api/v1/dang-xuat', content=b'{', headers=JSON),
    B('dang_xuat_lai', 'nv_xuat', 'POST', '/api/v1/dang-xuat'),
    B('dang_xuat_khoa', 'khoa', 'POST', '/api/v1/dang-xuat'),
    # --- hàng đợi việc (routers/viec.py), máy thợ (routers/tho.py)
    B('viec_tao', 'nv', 'POST', V_DB, khoa='k-viec', content=VIEC_A, headers=JSON, luu='id_viec_a'),
    B('viec_tao_lai', 'nv', 'POST', V_DB, khoa='k-viec', content=VIEC_A, headers=JSON),
    B('viec_tao_khoa_trung', 'nv', 'POST', V_DB, json={'loai': 'ocr', 'tham_so': {'chi_tao_ra_soat': True, 'don_vi': 'Zeta'}, 'khoa_trung': 'ocr:Zeta'},
      luu='id_viec_b'),
    B('viec_tao_trung', 'nv', 'POST', V_DB, json={'loai': 'ocr', 'khoa_trung': 'ocr:Zeta'}),
    B('viec_tao_llm_nv', 'nv', 'POST', V_DB, json={'loai': 'ocr', 'tham_so': {'thon': 'A'}}),
    B('viec_tao_llm_doi_ten', 'nv', 'POST', V_DB, json={'loai': 'doi_ten_doc', 'tham_so': {'llm': 1}}),
    B('viec_tao_may_tho_cua', 'nv', 'POST', V_DB, json={'loai': 'x', 'tham_so': {'may_tho_cua': None}}),
    B('viec_tao_llm_admin', 'admin', 'POST', V_DB, json={'loai': 'ocr', 'tham_so': {'don_vi': 'Zeta', 'chi_tao_ra_soat': 0}}, luu='id_viec_c'),
    B('viec_tao_phien_ocr_sai', 'nv', 'POST', V_DB, json={'loai': 'x', 'phien_ocr_id': 999999}),
    B('viec_tao_sai', 'nv', 'POST', V_DB, json={'loai': 'A b', 'tham_so': [1], 'khoa_trung': ''}),
    B('viec_tao_thieu', 'nv', 'POST', V_DB, json={'tham_so': None}),
    B('viec_tao_so_chu', 'nv', 'POST', V_DB, 'python', json={'loai': 'x', 'phien_ocr_id': '5'}),
    B('viec_tao_xem', 'xem', 'POST', V_DB, json={'loai': 'x'}),
    B('viec_tao_khong_dia_ban', 'nv', 'POST', '/api/v1/dia-ban/999999/viec', json={'loai': 'x'}),
    B('viec_tao_tho', 'tho', 'POST', V_DB, json={'loai': 'x'}),
    B('nhan', 'tho', 'POST', NHAN, khoa='k-nhan', json=MAY_A),
    B('nhan_lai', 'tho', 'POST', NHAN, khoa='k-nhan', json=MAY_A),
    B('nhan_het', 'tho', 'POST', NHAN, json={'loai': ['doi_ten_doi'], 'dia_ban_id': '{db0}'}),
    B('nhan_qua_han', 'tho', 'POST', NHAN, json={'loai': ['doc_ban_do'], 'giay_thue': 3600, 'may': {'ten_may': 'MAY-A', 'ten_may_nb': 'may-a', 'llm': None}}),
    B('nhan_admin', 'admin', 'POST', NHAN, json={'loai': ['ocr'], 'dia_ban_id': '{db0}', 'giay_thue': 3600, 'may': {'ten_may': 'X'}}),
    B('nhan_nv', 'nv', 'POST', NHAN, json={'loai': ['ocr']}),
    B('nhan_sai', 'tho', 'POST', NHAN, json={'loai': [], 'giay_thue': 10}),
    B('nhan_thieu', 'tho', 'POST', NHAN, json={}),
    B('nhan_qua_nhieu_loai', 'tho', 'POST', NHAN, json={'loai': ['a'] * 21}),
    B('nhan_may_long_sai', 'tho', 'POST', NHAN, 'python', json={'loai': ['x'], 'may': {'ten_may': 5}}),
    B('nhan_chi_may_chu', 'tho', 'POST', NHAN, json={'loai': ['buoc_1']}),
    B('gia_han', 'tho', 'POST', VA + '/gia-han', json={'lan_nhan': 1, 'tien_do': 50, 'thong_bao': 'Đang đọc'}),
    B('gia_han_giu', 'tho', 'POST', VA + '/gia-han', json={'lan_nhan': 1, 'tien_do': 50, 'thong_bao': 'Đang đọc'}),
    B('gia_han_chi_han', 'tho', 'POST', VA + '/gia-han', json={'lan_nhan': 1, 'giay_thue': 3600}),
    B('gia_han_sai_lan', 'tho', 'POST', VA + '/gia-han', json={'lan_nhan': 2}),
    B('gia_han_may_khac', 'admin', 'POST', VA + '/gia-han', json={'lan_nhan': 1}),
    B('gia_han_sai', 'tho', 'POST', VA + '/gia-han', json={'lan_nhan': 1, 'tien_do': 101, 'thong_bao': 'x' * 501, 'giay_thue': 4000}),
    B('gia_han_khong_co', 'tho', 'POST', '/api/v1/viec/999999/gia-han', json={'lan_nhan': 1}),
    B('gia_han_nv', 'nv', 'POST', VA + '/gia-han', json={'lan_nhan': 1}),
    B('nhat_ky', 'tho', 'POST', NK, json={'lan_nhan': 1, 'dau': 1, 'dong': ['dòng 1', 'dòng 2'], 'tien_do': 60}),
    B('nhat_ky_gui_lai', 'tho', 'POST', NK, json={'lan_nhan': 1, 'dau': 1, 'dong': ['dòng 1', 'dòng 2', 'dòng 3']}),
    B('nhat_ky_cu', 'tho', 'POST', NK, json={'lan_nhan': 1, 'dau': 2, 'dong': ['dòng 2']}),
    B('nhat_ky_hut', 'tho', 'POST', NK, json={'lan_nhan': 1, 'dau': 10, 'dong': ['é' * 2100, '']}),
    B('nhat_ky_sai', 'tho', 'POST', NK, json={'lan_nhan': 1, 'dau': 0, 'dong': 'abc'}),
    B('nhat_ky_qua_lo', 'tho', 'POST', NK, json={'lan_nhan': 1, 'dau': 1, 'dong': ['a'] * 501}),
    B('nhat_ky_mat', 'tho', 'POST', NK, json={'lan_nhan': 9, 'dau': 1, 'dong': ['a']}),
    B('nhat_ky_viec_nhan_lai', 'tho', 'POST', '/api/v1/tho/viec/{id_viec_qh}/nhat-ky', json={'lan_nhan': 2, 'dau': 3, 'dong': ['c']}),
    B('xong', 'tho', 'POST', VA + '/xong', khoa='k-xong', json={'lan_nhan': 1, 'ket_qua': {'giay': 1.5, 'nhat_ky': ['x'], 'ke_hoach': []}}),
    B('xong_lai', 'tho', 'POST', VA + '/xong', khoa='k-xong', json={'lan_nhan': 1, 'ket_qua': {'giay': 1.5, 'nhat_ky': ['x'], 'ke_hoach': []}}),
    B('xong_mat', 'tho', 'POST', VA + '/xong', json={'lan_nhan': 1}),
    B('xong_sai', 'tho', 'POST', VA + '/xong', json={'ket_qua': []}),
    B('xong_so_chu', 'tho', 'POST', VA + '/xong', 'python', json={'lan_nhan': '1'}),
    B('xong_viec_qh', 'tho', 'POST', '/api/v1/viec/{id_viec_qh}/xong', json={'lan_nhan': 2}),
    B('nhan_c', 'tho', 'POST', NHAN, json={'loai': ['ocr'], 'dia_ban_id': '{db0}', 'giay_thue': 3600}),
    B('loi_thu_lai', 'tho', 'POST', VC + '/loi', khoa='k-loi', json={'lan_nhan': 1, 'loi': 'Hỏng mạng', 'thu_lai': True, 'ket_qua': {'nhat_ky': 'a'}}),
    B('loi_thu_lai_lai', 'tho', 'POST', VC + '/loi', khoa='k-loi', json={'lan_nhan': 1, 'loi': 'Hỏng mạng', 'thu_lai': True, 'ket_qua': {'nhat_ky': 'a'}}),
    B('nhan_c2', 'tho', 'POST', NHAN, json={'loai': ['ocr'], 'dia_ban_id': '{db0}', 'giay_thue': 3600}),
    B('loi_het', 'tho', 'POST', VC + '/loi', json={'lan_nhan': 2, 'loi': 'Hỏng hẳn', 'ket_qua': {'nhat_ky': 'b', 's': 0.1}}),
    B('loi_mat', 'tho', 'POST', VC + '/loi', json={'lan_nhan': 2, 'loi': 'x'}),
    B('loi_sai', 'tho', 'POST', VC + '/loi', json={'lan_nhan': 2, 'loi': '', 'thu_lai': None}),
    B('loi_thu_lai_chu', 'tho', 'POST', VC + '/loi', 'python', json={'lan_nhan': 2, 'loi': 'x', 'thu_lai': 'yes'}),
    B('huy', 'nv', 'POST', VB + '/huy', khoa='k-huy'),
    B('huy_lai', 'nv', 'POST', VB + '/huy', khoa='k-huy'),
    B('huy_da_ket_thuc', 'nv', 'POST', VB + '/huy'),
    B('huy_xem', 'xem', 'POST', VA + '/huy'),
    B('huy_khong_co', 'nv', 'POST', '/api/v1/viec/999999/huy'),
    B('huy_tho', 'tho', 'POST', VA + '/huy'),
    B('gia_han_da_huy', 'admin', 'POST', VB + '/gia-han', json={'lan_nhan': 1}),
    B('thong_tin', 'tho', 'PUT', TT, json={'loai': ['ocr', 'doi_ten_doi'], 'thu_muc_doi_ten': THU_MUC, 'ten_may': 'MAY-B'}),
    B('thong_tin_giu', 'tho', 'PUT', TT, json={'loai': ['ocr', 'doi_ten_doi'], 'thu_muc_doi_ten': THU_MUC, 'ten_may': 'MAY-B'}),
    B('thong_tin_dia_ban', 'tho', 'PUT', TT, 'python', json={'loai': ['day_len'], 'thu_muc_doi_ten': [], 'dia_ban': ['tinh_t/xa_p']}),
    B('thong_tin_null', 'tho', 'PUT', TT, json={'ten_may': None, 'ten_may_nb': 'nb'}),
    B('thong_tin_admin', 'admin', 'PUT', TT, json={}),
    B('thong_tin_long_sai', 'tho', 'PUT', TT, 'python', json={'thu_muc_doi_ten': [{'goc': ''}]}),
    B('thong_tin_sai', 'tho', 'PUT', TT, json={'loai': 'x', 'ten_may': 'x' * 101}),
    B('thong_tin_nv', 'nv', 'PUT', TT, json={}),
    B('cap_khoa', 'admin', 'POST', MT, json={'ten': 'Máy thợ MAY-C'}, bo=('khoa',)),
    B('cap_khoa_sai', 'admin', 'POST', MT, json={'ten': ''}),
    B('cap_khoa_tho', 'tho', 'POST', MT, json={'ten': 'x'}),
    B('cap_khoa_nv', 'nv', 'POST', MT, json={'ten': 'x'}),
]


def _dien(x, c):
    """Thay {tên} trong chuỗi / giá trị JSON bằng id của ngữ cảnh (chuỗi chỉ gồm một chỗ thay → số)."""
    if isinstance(x, str):
        if re.fullmatch(r'\{\w+\}', x) and x[1:-1] in c:
            return c[x[1:-1]]
        return re.sub(r'\{(\w+)\}', lambda m: str(c[m[1]]), x)
    if isinstance(x, dict):
        return {k: _dien(v, c) for k, v in x.items()}
    if isinstance(x, list) and len(x) < 1000:
        return [_dien(v, c) for v in x]
    return x


def _chay(m, kh):
    c = _gieo(m)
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
    return ra, _anh(m)


GIO_PHUT = re.compile(r'\d{2}:\d{2}')     # trường `gio` (HH:MM giờ VN, vd đơn ĐKĐĐ): hai lượt py / rs chạy cách nhau có thể qua ranh giới phút
# Câu kiểm trùng mã nhúng giờ chụp HH:MM ("Trùng mã với hồ sơ chụp lúc 19:05 (Alpha, ...)"): tao_luc gieo theo now()-1h ở mỗi
# lượt, hai lượt gieo cách nhau qua ranh giới phút là câu lệch đúng một phút — chuẩn hóa riêng cụm này, phần còn lại vẫn so đủ.
GIO_TRONG_CAU = re.compile(r'(chụp lúc )\d{2}:\d{2}')
# _anh ép JSONB ::text: trường gio HH:MM và cụm chụp lúc nằm trong chuỗi JSON than_phan_hoi (khoa_lap) — chuẩn hóa như _chuan (#1026 tái diễn ở Kiểm #694)
GIO_JSON = re.compile(r'("gio": ")\d{2}:\d{2}(")')


def _chuan(v, bo=()):
    if isinstance(v, dict):
        return {k: ('BỎ' if k in bo else 'GIỜ' if k == 'gio' and isinstance(x, str) and GIO_PHUT.fullmatch(x) else _chuan(x, bo))
                for k, x in v.items()}
    if isinstance(v, list):
        return [_chuan(x, bo) for x in v]
    return GIO_TRONG_CAU.sub(r'\1GIỜ', GIO.sub('GIỜ', v)) if isinstance(v, str) else v


def _so_tra_loi(a, b, bo):
    lech = [f'mã {a.status_code} / {b.status_code}'] if a.status_code != b.status_code else []
    h = [{k: v for k, v in t.headers.multi_items() if k not in BO_HEADER} for t in (a, b)]
    lech += [f'header {k}' for k in sorted(set(h[0]) | set(h[1])) if h[0].get(k) != h[1].get(k)]
    try:
        x, y = a.json(), b.json()
    except ValueError:
        return lech + (['thân'] if a.content != b.content else [])
    lech += so_cua.cho_lech(_chuan(x, bo), _chuan(y, bo))
    # app đọc thứ tự khóa (thôn cũ, câu lỗi…): cùng nội dung mà khác thứ tự cũng là lệch
    if not lech and json.dumps(_chuan(x, bo)) != json.dumps(_chuan(y, bo)):
        lech.append('thứ tự khóa')
    return lech


# ------------------------------------------------------------------------------------------------------------ ảnh chụp bảng
CHE = {'luot', 'bam'}             # lượt lịch sử (uuid mỗi yêu cầu), băm chuỗi phiên / mã ghép (ngẫu nhiên)
# Bảng trigger ghi mà bộ đếm id có thể nhảy ở bản Rust: cửa ghi trang rồi mới thấy phải nhường Python (bìa đổi → Python đọc lại mã bìa),
# lượt đó rollback nhưng số đã cấp của dãy id không trả lại. So theo THỨ TỰ id, id thay bằng số thứ tự — nội dung và thứ tự vẫn phải trùng.
# Trong MỘT lượt, các dòng của những bản ghi khác nhau xếp theo (bảng, id bản ghi): một lệnh xóa / sửa nhiều hàng của cửa Rust (Dọn ảnh,
# đánh số lại trang) đi theo thứ tự vật lý của bảng, không cố định; hoàn tác chỉ cần thứ tự các dòng của CÙNG một bản ghi (giữ nguyên).
ID_THEO_THU_TU = {'tn_lich_su'}


def _xep_luot(dong, luot):
    """dong (theo id) + luot gốc từng dòng → lượt theo dòng đầu của nó, trong lượt theo (bảng, id bản ghi), giữ thứ tự id trong một bản ghi."""
    dau = {}
    for i, l in enumerate(luot):
        dau.setdefault(l, i)
    thu_tu = sorted(range(len(dong)), key=lambda i: (dau[luot[i]], dong[i].get('bang') or '', int(dong[i].get('ban_ghi_id') or 0), i))
    return [{**dong[j], 'id': str(k)} for k, j in enumerate(thu_tu, 1)]


# Số đo theo tiến trình (so_do_meta / so_do_tuyen): mỗi tiến trình (Python / cửa Rust) đếm và ghi xuống theo lịch riêng
# (60 giây / khi đọc so-do / khi tắt) nên hai lượt chạy không so trực tiếp được — test_cua_rust_so_do.py kiểm riêng.
_BO_ANH = {'so_do_meta', 'so_do_tuyen'}


def _chuan_lich_su(v):
    """Chuẩn hóa `truoc` / `sau` của bảng lich_su trước khi so hai lượt py / rs.

    Trigger quy_chu_sua_lich_su ghi diff các khóa gia_tri thay đổi, trong đó có khóa 'luc' ({cột: giờ sửa, độ phân giải
    1 giây}) mỗi khi dict luc đổi. Cùng một chuỗi yêu cầu, lượt nhanh cập nhật một cột trong cùng giây với lần sửa trước
    thì dict luc không đổi nên 'luc' vắng mặt trong diff, lượt chậm qua ranh giới giây thì 'luc' có mặt — hiện diện của
    khóa này là hệ quả tốc độ chạy, không phải lệch nghiệp vụ (CI Kiểm #682, test_trang_thai_don_trung_ban_python:
    lich_su[212] bulk 1_1 và lich_su[419] put_khoa, phía Python có 'luc', phía Rust không). Bỏ khóa 'luc' khi mọi giá
    trị của nó là giờ (đã thay bằng 'GIỜ' ở _anh); luc chứa thứ khác giờ thì giữ nguyên để lệch thật vẫn bị bắt. Trạng
    thái cuối của gia_tri (kể cả khóa luc và các cột trong đó) vẫn được so đầy đủ ở bảng quy_chu_sua. Mọi truoc / sau
    dạng dict đều in lại cùng một kiểu (sort_keys) để phía bị bỏ luc so được với phía vốn không có luc.
    """
    if not isinstance(v, str):
        return v
    try:
        d = json.loads(v)
    except ValueError:
        return v
    if not isinstance(d, dict):
        return v
    luc = d.get('luc')
    if isinstance(luc, dict) and luc and all(x == 'GIỜ' for x in luc.values()):
        del d['luc']
    return json.dumps(d, ensure_ascii=False, sort_keys=True)


def _anh(m):
    """{bảng: [dòng]} — mọi cột dạng chữ của PostgreSQL (NULL → None, JSON null → 'null'), theo khóa chính."""
    ra = {}
    with m.engine.connect() as kn:
        for b in M.Base.metadata.sorted_tables:
            if b.name in _BO_ANH:
                continue
            cot = list(b.columns)
            sql = (f'SELECT {", ".join(f"{chr(34)}{c.name}{chr(34)}::text" for c in cot)} FROM "{b.name}" ORDER BY '
                   + ', '.join(f'"{c.name}"' for c in b.primary_key.columns))
            dong, luot = [], []
            for r in kn.execute(text(sql)):
                d = {}
                luot.append(dict(zip((c.name for c in cot), r)).get('luot'))
                for c, v in zip(cot, r):
                    if v is not None and (isinstance(c.type, DateTime) or c.name in CHE):
                        v = 'CHE'
                    v = GIO_JSON.sub(r'\1GIỜ\2', GIO_TRONG_CAU.sub(r'\1GIỜ', GIO.sub('GIỜ', v))) if isinstance(v, str) else v
                    d[c.name] = _chuan_lich_su(v) if b.name == 'lich_su' and c.name in ('truoc', 'sau') else v
                dong.append(d)
            if b.name == 'su_kien':
                # Sự kiện việc nền (quét việc quá hạn thuê) có thể chen vào giữa hai lượt py/rs ở vị trí khác nhau:
                # id/thứ tự của su_kien không cố định theo chuỗi yêu cầu — so theo nội dung, id đánh lại theo thứ tự đã xếp.
                dong = [{**d, 'id': str(k)} for k, d in enumerate(sorted(dong, key=lambda d: json.dumps({x: y for x, y in d.items() if x != 'id'}, ensure_ascii=False, sort_keys=True)), 1)]
            if b.name in ID_THEO_THU_TU:
                cap = sorted(zip(dong, luot), key=lambda x: int(x[0]['id']))
                dong = _xep_luot([d for d, _ in cap], [l for _, l in cap])
            ra[b.name] = dong
    return ra


def _so_anh(a, b):
    lech = []
    for bang in a:
        x, y = a[bang], b[bang]
        if len(x) != len(y):
            lech.append(f'{bang}: {len(x)} / {len(y)} dòng')
            continue
        lech += [f'{bang}[{d1.get("id", i)}].{k}: {d1[k]!r} / {d2[k]!r}' for i, (d1, d2) in enumerate(zip(x, y)) for k in d1 if d1[k] != d2[k]]
    return lech


# ------------------------------------------------------------------------------------------------------------ test
def test_chuan_lich_su_bo_luc_gio():
    """_chuan_lich_su: bỏ khóa luc toàn giờ (hiện diện tùy ranh giới giây), giữ nguyên mọi lệch khác."""
    co_luc = '{"luc": {"In lại": "GIỜ", "Ghi chú đơn": "GIỜ", "Trạng thái đơn": "GIỜ"}, "Trạng thái đơn": "đã thu đơn"}'
    khong_luc = '{"Trạng thái đơn": "đã thu đơn"}'
    assert _chuan_lich_su(co_luc) == _chuan_lich_su(khong_luc)
    # luc chứa giá trị không phải giờ: không bỏ, lệch vẫn lộ
    assert '"luc"' in _chuan_lich_su('{"luc": {"Trạng thái đơn": "x"}, "Trạng thái đơn": "đã thu đơn"}')
    # khóa khác vẫn so như cũ; không phải dict / không phải JSON thì giữ nguyên
    assert _chuan_lich_su('{"Tên chủ": "A"}') != _chuan_lich_su('{"Tên chủ": "B"}')
    assert _chuan_lich_su('null') == 'null' and _chuan_lich_su(None) is None and _chuan_lich_su('không phải json') == 'không phải json'


def test_chuoi_yeu_cau_ghi_trung_ban_python(may):
    t0 = time.perf_counter()
    ra_py, anh_py = _chay(may, may.py)
    t1 = time.perf_counter()
    ra_rs, anh_rs = _chay(may, may.rs)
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
    # chuỗi có đủ các loại trả lời đã định, và mọi tuyến ghi trong bảng của cửa đều được bản Rust làm ít nhất một lần
    ma = {r.status_code for r in ra_rs}
    assert {200, 201, 401, 403, 404, 409, 422, 423, 500} <= ma
    phat_lai = [b['ten'] for b, r in zip(BUOC, ra_rs) if r.headers.get('idempotent-replayed') == 'true']
    # xóa thôn đã thành công rồi gửi lại cùng khóa: 404 — bản Python tìm thôn (404) TRƯỚC lap_lai, bản Rust giữ đúng thứ tự đó
    assert phat_lai == ['db_them_lai', 'db_sua_lai', 'thon_them_lai', 'viec_tao_lai', 'nhan_lai', 'xong_lai', 'loi_thu_lai_lai', 'huy_lai'], phat_lai
    bang = re.findall(r'tuyen_ghi!\(\s*(\w+),\s*"([^"]+)"', (Path(__file__).resolve().parents[2] / 'rust/crates/may_chu/src/tuyen_ghi/mod.rs')
                      .read_text('utf-8'))
    bang = [x for x in bang if not re.search(r'/ra-soat-dong/|/dang-lam$|/khoi-phuc', x[1])]      # trang Rà soát: test_cua_rust_ra_soat.py
    bang = [x for x in bang if not re.search(r'/quan-tri-ban-do/|/quan-tri-dia-ban/(?!cat$)', x[1])]      # test_cua_rust_ghi_quan_tri.py
    da_lam = {(b['pt'], re.sub(r'\{(id_\w+|nd_moi|tb_nv_web|thon_moi|db\d)\}|(?<=/)\d+(?=/|$)', '{id}', b['duong'].split('?')[0]))
              for b, r in zip(BUOC, ra_rs) if r.headers.get('x-banin-cua') == 'rust' and r.status_code < 300}
    da_lam = {(pt, re.sub(r'/quyen/.*', '/quyen/{ma}', d)) for pt, d in da_lam}
    from .test_cua_rust_ghi_nhap_don import TUYEN as TUYEN_NHAP_DON      # chuỗi riêng (kho tệp, bản đồ, đơn) phủ các tuyến đó
    from .test_cua_rust_tiep_nhan import TUYEN as TIEP_NHAN      # tuyến của trang Tiếp nhận / đơn đang mở / tripod: phủ ở file đó
    from .test_cua_rust_ghi_nhap import TUYEN as NHAP      # máy quản trị đẩy lên (routers/nhap.py): kho tệp, phiên, bản đồ — file đó
    from .test_cua_rust_bao_cao import TUYEN as BAO_CAO      # sổ bàn giao, xếp việc báo cáo Bước 5: kho tệp giả — file đó
    from .test_cua_rust_lat_vat import TUYEN as LAT_VAT      # xuất Excel nhật ký, mốc Tiến độ: test_cua_rust_lat_vat.py
    from .test_cua_rust_bao_cao_ngay import TUYEN as BAO_CAO_NGAY      # tab Báo cáo ngày: test_cua_rust_bao_cao_ngay.py
    from .test_cua_rust_nhap_don_giay import TUYEN as GIAY      # Nhập đơn dựng giấy: test_cua_rust_nhap_don_giay.py
    from .test_cua_rust_nhap_con_lai import TUYEN as NHAP_CON_LAI      # sổ / bảng / báo cáo / Bước 1 máy quản trị đẩy: file đó
    from .test_cua_rust_google_sheet import TUYEN as GOOGLE_SHEET      # Mở trên Google Sheets / Chia sẻ (Drive giả): file đó
    from .test_cua_rust_nhap_don_con_lai import TUYEN as DON_CON_LAI      # Chuyển vào OCR, chữ ký chờ, tải tệp đơn: file đó
    from .test_cua_rust_tiep_nhan_anh import _tuyen_cua_file as tuyen_tiep_nhan_anh      # Chỉnh 4 góc, Thu hồi, Dọn ảnh cũ: file đó
    from .test_cua_rust_tep_excel import TUYEN as TEP_EXCEL      # file TDP lên cây tệp (thân là tệp, kho tệp giả): file đó
    from .test_cua_rust_tho_tep import TUYEN as THO_TEP      # tệp của trang máy thợ (hồ sơ quét, .dgn — kho tệp giả): file đó
    from .test_cua_rust_tho_xep import TUYEN as THO_XEP      # xếp việc máy thợ (máy thợ có thông tin, phiên OCR, .dgn): file đó
    from .test_cua_rust_tho_buoc_1 import TUYEN as THO_BUOC_1      # Bước 1 trên máy chủ (cây tệp, phan_loai.json trong kho): file đó
    from .test_cua_rust_tho_xep_ocr import TUYEN as THO_XEP_OCR      # xếp việc Bước 4 (hồ sơ quét, máy thợ, chia lô): file đó
    from .test_cua_rust_dang_nhap import TUYEN as DANG_NHAP      # đăng nhập Google / mã ghép (khóa ký giả, Google giả): file đó
    from .test_cua_rust_doi_ten_ke_hoach import TUYEN as KE_HOACH_DOI_TEN      # bảng kế hoạch đổi tên (việc đã xong có ket_qua.ke_hoach): file đó
    from .test_cua_rust_nhap_dia_ban_don import TUYEN as DB_DON      # khai báo địa bàn, sổ đơn máy quản trị, ô Tổng hợp thửa: file đó
    from .test_cua_rust_nhap_don_word_phien import TUYEN as WORD_PHIEN      # Word đơn đã lưu, phiên đơn, phiếu kê thửa: file đó
    from .test_cua_rust_nhap_don_luu import TUYEN as DON_LUU      # mở đơn đã lưu, dựng đơn chi_kiem: file đó
    from .test_cua_rust_luu_ho_so import TUYEN as LUU_HO_SO      # Lưu vào hồ sơ đơn ĐKĐĐ (PDF thật trong kho tệp giả): file đó
    from .test_cua_rust_doc_vung import TUYEN as DOC_VUNG      # khoanh vùng đọc mã (banin-ocr giả / thật): file đó
    from .test_cua_rust_don_in import TUYEN as DON_IN      # In cả ngày (PDF ghép bằng lopdf, so cấu trúc): file đó
    from .test_cua_rust_nhap_don_pdf import TUYEN as DON_PDF      # PDF đơn / phiếu in bằng Chromium (so cấu trúc): file đó
    from .test_cua_rust_tripod_anh import TUYEN as TRIPOD_ANH      # ảnh của lệnh tripod (ảnh thật do Pillow dựng): file đó
    from .test_cua_rust_nhap_don_anh import TUYEN as DON_ANH      # ảnh Nhập đơn: thẻ trình duyệt cắt sẵn, QR, chữ ký — file đó
    from .test_anh_may_tho import TUYEN as ANH_XONG      # máy thợ báo xong việc ảnh — tuyến chỉ có bản Rust: file đó
    from .test_doc_phieu_rust import TUYEN_RUST as DOC_PHIEU      # đọc phiếu kê thửa trên máy thợ (trả lời khác bản Python): file đó
    from .test_cua_rust_quan_tri_xoa import TUYEN as QUAN_TRI_XOA      # Hạn lưu: Xóa ảnh đã bàn giao, xem trước Xóa theo hồ sơ: file đó
    from .test_cua_rust_gui_trang import TUYEN as GUI_TRANG      # gửi trang Tiếp nhận (cố ý khác bản Python — so theo cấu trúc): file đó
    from .test_cua_rust_tho_ocr_xong import TUYEN as OCR_XONG      # máy thợ báo xong việc OCR (việc đang giữ, kho tệp giả): file đó
    from .test_cua_rust_tho_tep_xong import TUYEN as TEP_XONG      # máy thợ đọc bản đồ báo xong (tờ JSON trong kho tệp giả): file đó
    from .test_cua_rust_ban_giao_kiem_trung import TUYEN as KIEM_TRUNG      # kiểm trùng có số CCCD (nhật ký tim_cccd): file đó
    from .test_cua_rust_chuyen import TUYEN as CHUYEN      # chuyển hồ sơ Tiếp nhận sang OCR (#1002): file đó
    from .test_cua_rust_trang_thai_don import TUYEN as TRANG_THAI_DON      # trạng thái đơn trên bản đồ (D1–D6): file này
    from .test_cua_rust_chia_gop_a1a2 import TUYEN as CHIA_GOP_A1A2      # chia phiên (A1/A2): file đó
    from .test_cua_rust_chia_gop_a3a4 import TUYEN as CHIA_GOP_A3A4      # cấp vé tải ZIP phần đã chia (A4): file đó
    from .test_cua_rust_chia_gop_a5a6a7 import TUYEN as CHIA_GOP_A5A6A7      # nạp / so sánh / ghi bảng gộp (A5/A6/A7): file đó
    from .test_cua_rust_phien_web import TUYEN as PHIEN_WEB      # phiên web cũ đổi sang cookie: file đó
    from .test_cua_rust_zip_ho_so_quet import TUYEN as ZIP_HO_SO_QUET      # giải nén ZIP hồ sơ quét vào kho: file đó
    from .test_cua_rust_vbdlis_tien_do import TUYEN as VBDLIS_TIEN_DO      # tiến độ VBDLIS đẩy/xem/xuất CSV: file đó (bật đích danh)
    from .test_cua_rust_nhap_don_chi_in import TUYEN as CHI_IN_CCCD      # Chỉ in CCCD anh-the/pdf/gan: file đó (bật đích danh, #1767)
    TDP_SHEET = {('GET', '/api/v1/dia-ban/{id}/ban-do/sheet-drive'), ('POST', '/api/v1/dia-ban/{id}/ban-do/dong-bo-sheet')}  # #1367, CHI_DICH_DANH chưa bật; test_ban_do phủ phía Python, chưa có chuỗi so hai bản riêng
    rieng = (TDP_SHEET | TUYEN_NHAP_DON | TIEP_NHAN | NHAP | BAO_CAO | LAT_VAT | GIAY | BAO_CAO_NGAY | GOOGLE_SHEET | DON_CON_LAI | NHAP_CON_LAI
             | tuyen_tiep_nhan_anh() | DANG_NHAP | DB_DON | WORD_PHIEN | TRIPOD_ANH | THO_TEP | TEP_EXCEL | THO_XEP | THO_BUOC_1 | THO_XEP_OCR | KE_HOACH_DOI_TEN
             | DON_LUU | OCR_XONG | TEP_XONG | ANH_XONG | DON_PDF | DON_IN | LUU_HO_SO | DOC_VUNG | DOC_PHIEU | DON_ANH | KIEM_TRUNG | QUAN_TRI_XOA | GUI_TRANG
             | CHUYEN | TRANG_THAI_DON | CHIA_GOP_A1A2 | CHIA_GOP_A3A4 | CHIA_GOP_A5A6A7 | PHIEN_WEB | ZIP_HO_SO_QUET | VBDLIS_TIEN_DO | CHI_IN_CCCD)
    assert set(bang) - rieng <= da_lam, set(bang) - rieng - da_lam
    print(f'\n{len(BUOC)} yêu cầu: Python {(t1 - t0) * 1000:.0f} ms, qua cửa {(t2 - t1) * 1000:.0f} ms (kể cả gieo)')


def _thon(m, c, ten, khoa, kh, cho=None):
    if cho is not None:
        cho.wait()
    return kh.post(f'/api/v1/dia-ban/{c["db0"]}/thon', headers={**c['h']['nv'], 'Idempotency-Key': khoa}, json={'ten': ten})


def _dem(m, sql, **ts):
    with m.engine.connect() as kn:
        return kn.execute(text(sql), ts).scalar()


@pytest.mark.parametrize('dau, sau', [('py', 'rs'), ('rs', 'py'), ('rs', 'rs')])
def test_idempotency_xen_ke_python_rust(may, dau, sau):
    """Khóa gửi lại dùng chung bảng khoa_lap và cùng cách băm: lần đầu ở bản này, gửi lại ở bản kia vẫn nhận đúng phản hồi đã lưu."""
    c = _gieo(may)
    a = _thon(may, c, 'Thôn K', 'k-xen', getattr(may, dau))
    b = _thon(may, c, 'Thôn K', 'k-xen', getattr(may, sau))
    assert a.status_code == b.status_code == 201 and a.json() == b.json()
    assert b.headers.get('idempotent-replayed') == 'true' and 'idempotent-replayed' not in a.headers
    assert ('x-banin-cua' in a.headers, 'x-banin-cua' in b.headers) == (dau == 'rs', sau == 'rs')
    assert _dem(may, "SELECT count(*) FROM thon WHERE ten = 'Thôn K'") == 1
    assert _dem(may, "SELECT count(*) FROM nhat_ky WHERE doi_tuong = 'thon'") == 1
    khac = _thon(may, c, 'Thôn Khác', 'k-xen', getattr(may, sau))
    assert khac.status_code == 422 and khac.json()['ma'] == 'khoa_lap_khac'


@pytest.mark.parametrize('dau, sau', [('rs', 'rs'), ('py', 'rs'), ('rs', 'py')])
def test_hai_lan_gui_cung_luc(may, dau, sau):
    """Lần đầu giữ chỗ khóa rồi đứng ở khóa phát sự kiện (test giữ khóa đó); lần sau phải chờ ở ràng buộc duy nhất của khoa_lap tới khi
    lần đầu commit, rồi trả đúng phản hồi đã lưu — không thêm thôn thứ hai, không 500."""
    c = _gieo(may)
    with may.engine.connect().execution_options(isolation_level='AUTOCOMMIT') as giu:
        giu.execute(text('SELECT pg_advisory_lock(:k)'), {'k': KHOA_SU_KIEN})
        kq = {}
        luong = [threading.Thread(target=lambda i=i, kh=kh: kq.__setitem__(i, _thon(may, c, 'Thôn Đồng Thời', 'k-dong', kh)))
                 for i, kh in enumerate((getattr(may, dau), getattr(may, sau)))]
        try:
            luong[0].start()
            _cho(may, CHO_KHOA_SU_KIEN, 1)
            luong[1].start()
            # lần sau đứng ở câu giữ chỗ khoa_lap (speculative insertion của ràng buộc duy nhất), không phải khóa Lock bất kỳ nào khác
            _cho(may, "SELECT count(*) FROM pg_stat_activity WHERE wait_event_type = 'Lock' AND datname = current_database() "
                      "AND query ILIKE '%insert into khoa_lap%'", 1)
        finally:
            giu.execute(text('SELECT pg_advisory_unlock(:k)'), {'k': KHOA_SU_KIEN})
        for t in luong:
            t.join(30)
    a, b = kq[0], kq[1]
    assert a.status_code == b.status_code == 201 and a.json() == b.json()
    assert ('idempotent-replayed' in a.headers, b.headers.get('idempotent-replayed')) == (False, 'true')
    assert _dem(may, "SELECT count(*) FROM thon WHERE ten = 'Thôn Đồng Thời'") == 1
    assert _dem(may, "SELECT count(*) FROM su_kien WHERE doi_tuong = 'thon'") == 1


def _cho(m, sql, n, han=10):
    het = time.monotonic() + han
    while _dem(m, sql) < n:
        assert time.monotonic() < het, f'chờ quá {han} giây: {sql}'
        time.sleep(0.02)


@pytest.mark.parametrize('bien', [{}, {'BANIN_CUA_TAT': 'so *\nso ghi *\nso POST /api/v1/dia-ban/{id}/thon'}], ids=['mac_dinh', 'so'])
def test_tuyen_ghi_mac_dinh_va_che_do_so_chi_python_lam(may, bien):
    """Không bật (mặc định) hay chế độ so: chỉ Python làm, một lần — bản Rust không chạy kèm lệnh ghi."""
    cua = may.bat_cua(**bien)
    c = _gieo(may)
    r = http_that.goi('POST', f'{cua.goc}/api/v1/dia-ban/{c["db0"]}/thon', headers=c['h']['nv'], json={'ten': 'Một Lần'})
    assert r.status_code == 201 and 'x-banin-cua' not in r.headers
    time.sleep(0.3)
    assert _dem(may, "SELECT count(*) FROM thon WHERE ten = 'Một Lần'") == 1
    assert _dem(may, "SELECT count(*) FROM nhat_ky WHERE doi_tuong = 'thon'") == 1
    nk = cua.nhat_ky.read_text('utf-8')
    assert 'LỆCH' not in nk and 'nhường' not in nk


def test_dat_ngu_canh_lich_su_nhu_python(may):
    """Trigger điền email / nguồn / lượt của nhat_ky từ biến banin.* bản Rust đặt đầu giao dịch: mỗi yêu cầu một lượt mới."""
    c = _gieo(may)
    for kh in (may.rs, may.rs, may.py):
        r = kh.post('/api/v1/quan-tri-dia-ban/cat', headers=c['h']['admin'], json={'dia_ban': 'hue/e'})
        assert r.status_code in (200, 404)
        kh.post('/api/v1/ma-ghep', headers=c['h']['nv'], json={})
    with may.engine.connect() as kn:
        dong = kn.execute(select(M.AuditLog.email, M.AuditLog.nguon, M.AuditLog.luot, M.AuditLog.nguoi_dung_id).order_by(M.AuditLog.id)).all()
    assert [(e, n) for e, n, _, _ in dong] == [('admin@gmail.com', 'tay'), ('nv@gmail.com', 'tay'), ('nv@gmail.com', 'tay'), ('nv@gmail.com', 'tay')]
    assert len({lu for _, _, lu, _ in dong}) == 4 and all(re.fullmatch(r'[0-9a-f]{32}', lu) for _, _, lu, _ in dong)


def test_nhuong_python_khi_csdl_loi_khong_ghi_gi(may):
    """Cửa không nối được CSDL: tuyến ghi nhường Python (chưa ghi gì), người dùng vẫn nhận trả lời đúng."""
    cua = may.bat_cua(BANIN_CUA_TAT='rust ghi *', TRUNG_TAM_DB_URL='postgresql+psycopg://khong:co@127.0.0.1:1/khong_co')
    c = _gieo(may)
    r = http_that.goi('POST', f'{cua.goc}/api/v1/dia-ban/{c["db0"]}/thon', headers=c['h']['nv'], json={'ten': 'Qua Python'}, timeout=30)
    assert r.status_code == 201 and 'x-banin-cua' not in r.headers
    assert _dem(may, "SELECT count(*) FROM thon WHERE ten = 'Qua Python'") == 1
    assert 'POST /api/v1/dia-ban/{id}/thon nhường Python' in cua.nhat_ky.read_text('utf-8')


def test_han_phien_web_va_lan_dung_cuoi_ghi_cung_giao_dich(may):
    """Lệnh ghi bị từ chối (403): hai lệnh ghi của xác thực cũng hủy theo, như bản Python."""
    c = _gieo(may)
    with may.engine.begin() as kn:
        kn.execute(text("UPDATE thiet_bi SET dung_cuoi_luc = now() - interval '1 hour'"))
    ra = []
    for kh in (may.py, may.rs):
        kh.post('/api/v1/quan-tri-dia-ban/cat', headers=c['h']['nv_web'], json={'dia_ban': 'hue/d'})
        ra.append(_dem(may, f"SELECT extract(epoch FROM now() - dung_cuoi_luc) > 600 FROM thiet_bi WHERE id = {c['tb_nv_web']}"))
    assert ra == [True, True]
    r = may.rs.post('/api/v1/ma-ghep', headers=c['h']['nv_web'], json={})
    assert r.status_code == 201
    assert _dem(may, f"SELECT extract(epoch FROM now() - dung_cuoi_luc) < 60 FROM thiet_bi WHERE id = {c['tb_nv_web']}")


def test_khong_con_phien_dang_xuat_bi_dung_lai(may):
    c = _gieo(may)
    assert may.rs.post('/api/v1/dang-xuat', headers=c['h']['nv']).json() == {'ok': True}
    r = may.rs.post('/api/v1/ma-ghep', headers=c['h']['nv'], json={})
    assert r.status_code == 401 and r.json()['ma'] == 'chua_dang_nhap'
    assert _dem(may, "SELECT count(*) FROM phien_dang_nhap WHERE ket_thuc_luc IS NOT NULL") == 1


def test_cau_cua_da_bo_khong_chay_tiep_trong_csdl(may):
    """Lệnh ghi đứng chờ khóa dòng quá hạn tuyến (15 giây): cửa nhường Python VÀ PostgreSQL hủy câu của cửa (statement_timeout) — không còn
    câu nào của cửa chạy song song với lần làm lại của Python. Python xong khi khóa được nhả, ghi đúng một lần."""
    c = _gieo(may)
    id_ = _dem(may, "SELECT id FROM thon WHERE ten = 'Alpha'")
    cua_cho = "SELECT count(*) FROM pg_stat_activity WHERE application_name = 'banin-may-chu' AND wait_event_type = 'Lock'"
    kq = {}
    with may.engine.connect() as giu:
        gd = giu.begin()
        giu.execute(text('SELECT id FROM thon WHERE id = :i FOR UPDATE'), {'i': id_})
        t = threading.Thread(target=lambda: kq.setdefault('r', may.rs.patch(f'/api/v1/thon/{id_}', headers=c['h']['nv'],
                                                                            json={'phien_ban': 1, 'thu_tu': 9})))
        bat_dau = time.monotonic()
        t.start()
        try:
            _cho(may, cua_cho, 1)
            het = time.monotonic() + 25
            while _dem(may, cua_cho) > 0:
                assert time.monotonic() < het, 'câu của cửa vẫn chờ khóa sau khi cửa đã bỏ'
                time.sleep(0.1)
            assert 14 < time.monotonic() - bat_dau < 25
            assert 'r' not in kq                                   # Python đang chờ cùng khóa
        finally:
            gd.rollback()
        t.join(30)
    r = kq['r']
    assert r.status_code == 200 and 'x-banin-cua' not in r.headers and (r.json()['thu_tu'], r.json()['phien_ban']) == (9, 2)
    assert _dem(may, "SELECT count(*) FROM nhat_ky WHERE doi_tuong = 'thon'") == 1
    assert 'PATCH /api/v1/thon/{id} nhường Python: quá giờ' in may.cua.nhat_ky.read_text('utf-8')


def test_dong_thiet_bi_dang_bi_giu_thi_xac_thuc_khong_cho(may):
    """xac_thuc._nguoi: ghi lần dùng cuối bằng câu con FOR NO KEY UPDATE SKIP LOCKED — dòng thiết bị đang bị giữ thì bỏ qua, không chờ.
    Cả tuyến đọc lẫn tuyến ghi của cửa, như Python."""
    c = _gieo(may)
    tb = c['tb_nv_web']
    with may.engine.begin() as kn:
        kn.execute(text("UPDATE thiet_bi SET dung_cuoi_luc = now() - interval '1 hour' WHERE id = :i"), {'i': tb})
    with may.engine.connect() as giu:
        gd = giu.begin()
        # như một yêu cầu khác đang ghi dòng này (FOR UPDATE thì chặn cả khóa KEY SHARE của khóa ngoại khi thêm ma_ghep)
        giu.execute(text('SELECT id FROM thiet_bi WHERE id = :i FOR NO KEY UPDATE'), {'i': tb})
        try:
            for kh, pt, duong, kw in ((may.py, 'POST', '/api/v1/ma-ghep', {'json': {}}), (may.rs, 'POST', '/api/v1/ma-ghep', {'json': {}}),
                                      (may.rs, 'GET', '/api/v1/toi', {})):
                t0 = time.monotonic()
                r = kh.request(pt, duong, headers=c['h']['nv_web'], timeout=10, **kw)
                assert r.status_code in (200, 201) and time.monotonic() - t0 < 3, (pt, duong, r.status_code)
                assert (kh is may.rs) == (r.headers.get('x-banin-cua') == 'rust')
        finally:
            gd.rollback()
    assert _dem(may, f"SELECT extract(epoch FROM now() - dung_cuoi_luc) > 600 FROM thiet_bi WHERE id = {tb}")


# ------------------------------------------------------------------------------------------------------------ kiểm chéo (PR #656)
CUA_BAN = ("SELECT count(*) FROM pg_stat_activity WHERE application_name = 'banin-may-chu' AND datname = current_database() "
           "AND state IN ('idle in transaction', 'idle in transaction (aborted)')")
CUA_GIU_KHOA = ("SELECT count(*) FROM pg_locks l JOIN pg_stat_activity a ON a.pid = l.pid WHERE a.application_name = 'banin-may-chu' "
                "AND a.datname = current_database() AND l.locktype IN ('advisory', 'tuple', 'transactionid')")


def _cho_cua_sach(m, han=10):
    """Mọi kết nối của cửa đã trả về bể sạch: không giao dịch nào còn mở, không giữ khóa tư vấn / khóa dòng."""
    het = time.monotonic() + han
    while _dem(m, CUA_BAN) or _dem(m, CUA_GIU_KHOA):
        assert time.monotonic() < het, 'kết nối của cửa còn giữ giao dịch / khóa'
        time.sleep(0.05)


@pytest.mark.parametrize('loai', ['application/a/b+json', 'application/json/x'])
def test_content_type_hai_gach_nhu_fastapi(may, loai):
    """FastAPI (email.message) coi Content-Type có hai dấu '/' là text/plain: thân không đọc thành JSON → 422, không ghi. Bản Rust không được
    đọc thân đó như JSON rồi ghi."""
    c = _gieo(may)
    ra = []
    for kh in (may.py, may.rs):
        r = kh.post(f'/api/v1/dia-ban/{c["db0"]}/thon', headers={**c['h']['nv'], 'Content-Type': loai},
                    content=json.dumps({'ten': 'Hai Gạch'}).encode())
        ra.append((r.status_code, r.json()))
    assert ra[0] == ra[1] and ra[0][0] == 422, ra
    assert _dem(may, "SELECT count(*) FROM thon WHERE ten = 'Hai Gạch'") == 0


def test_khoa_lap_qua_48_gio_thi_lam_lai(may):
    """Khóa gửi lại giữ 48 giờ (dong_bo.GIU_KHOA_LAP): chỗ giữ cũ hơn bị dọn rồi làm như lần đầu; trong hạn mà khác thân → 422."""
    c = _gieo(may)
    nv = c['id_nv']
    for kh, ten in ((may.py, 'Hạn P'), (may.rs, 'Hạn R')):
        with may.engine.begin() as kn:
            kn.execute(text("DELETE FROM khoa_lap"))
            kn.execute(text("INSERT INTO khoa_lap (nguoi_dung_id, khoa, bam_than, ma_http, tao_luc) VALUES "
                            "(:n, 'k-cu', 'khac', 201, now() - interval '49 hours'), (:n, 'k-moi', 'khac', 201, now() - interval '47 hours')"),
                       {'n': nv})
        cu = _thon(may, c, ten, 'k-cu', kh)
        moi = _thon(may, c, ten + ' 2', 'k-moi', kh)
        assert (cu.status_code, moi.status_code, moi.json()['ma']) == (201, 422, 'khoa_lap_khac'), (kh, cu.text, moi.text)
        assert ('x-banin-cua' in cu.headers) == (kh is may.rs)
        assert _dem(may, "SELECT count(*) FROM khoa_lap WHERE khoa = 'k-cu' AND ma_http = 201 AND bam_than <> 'khac'") == 1
    _cho_cua_sach(may)


def test_python_va_rust_cung_cho_mot_khoa_su_kien(may):
    """dong_bo.phat: Python và cửa giữ CÙNG khóa tư vấn tới commit — hai giao dịch phát sự kiện xếp hàng, id sự kiện theo thứ tự commit."""
    c = _gieo(may)
    cho_khoa = CHO_KHOA_SU_KIEN          # lọc đúng khóa + đúng CSDL như test_hai_lan_gui_cung_luc, không đếm khóa của tiến trình song song
    kq = {}
    with may.engine.connect().execution_options(isolation_level='AUTOCOMMIT') as giu:
        giu.execute(text('SELECT pg_advisory_lock(:k)'), {'k': KHOA_SU_KIEN})
        luong = [threading.Thread(target=lambda i=i, kh=kh, ten=ten: kq.__setitem__(i, kh.post(
            f'/api/v1/dia-ban/{c["db0"]}/thon', headers=c['h']['nv'], json={'ten': ten})))
            for i, (kh, ten) in enumerate(((may.py, 'Sự Kiện P'), (may.rs, 'Sự Kiện R')))]
        try:
            luong[0].start()
            _cho(may, cho_khoa, 1)
            luong[1].start()
            _cho(may, cho_khoa, 2)                                  # cửa đứng chờ đúng khóa Python đang chờ
        finally:
            giu.execute(text('SELECT pg_advisory_unlock(:k)'), {'k': KHOA_SU_KIEN})
        for t in luong:
            t.join(30)
    assert (kq[0].status_code, kq[1].status_code) == (201, 201)
    assert ('x-banin-cua' in kq[0].headers, kq[1].headers.get('x-banin-cua')) == (False, 'rust')
    with may.engine.connect() as kn:
        ten = kn.execute(text("SELECT du_lieu ->> 'ten' FROM su_kien WHERE doi_tuong = 'thon' ORDER BY id")).scalars().all()
    assert ten == ['Sự Kiện P', 'Sự Kiện R']
    _cho_cua_sach(may)


def test_khach_ngat_giua_chung_khong_ghi_nua_voi(may):
    """Khách ngắt kết nối khi lệnh ghi của cửa đang chờ khóa dòng: hoặc không ghi gì, hoặc ghi trọn một lần (thôn + nhật ký + sự kiện cùng
    nhau) — không nửa vời; kết nối của cửa trả về bể sạch, yêu cầu sau vẫn chạy."""
    c = _gieo(may)
    id_ = _dem(may, "SELECT id FROM thon WHERE ten = 'Alpha'")
    cua_cho = "SELECT count(*) FROM pg_stat_activity WHERE application_name = 'banin-may-chu' AND wait_event_type = 'Lock'"
    than = json.dumps({'phien_ban': 1, 'thu_tu': 7}).encode()
    host, cong = may.cua.goc.removeprefix('http://').split(':')
    with may.engine.connect() as giu:
        gd = giu.begin()
        giu.execute(text('SELECT id FROM thon WHERE id = :i FOR UPDATE'), {'i': id_})
        try:
            s = socket.create_connection((host, int(cong)), timeout=10)
            s.sendall(f'PATCH /api/v1/thon/{id_} HTTP/1.1\r\nHost: so-cua.test\r\nAuthorization: {c["h"]["nv"]["Authorization"]}\r\n'
                      f'Content-Type: application/json\r\nContent-Length: {len(than)}\r\n\r\n'.encode() + than)
            _cho(may, cua_cho, 1)
            s.close()
            time.sleep(1)
        finally:
            gd.rollback()
    time.sleep(1)
    _cho_cua_sach(may)
    pb, sk, nk = (_dem(may, f'SELECT phien_ban FROM thon WHERE id = {id_}'),
                  _dem(may, "SELECT count(*) FROM su_kien WHERE doi_tuong = 'thon'"),
                  _dem(may, "SELECT count(*) FROM nhat_ky WHERE doi_tuong = 'thon'"))
    assert (pb, sk, nk) in ((1, 0, 0), (2, 1, 1)), (pb, sk, nk)
    r = may.rs.patch(f'/api/v1/thon/{id_}', headers=c['h']['nv'], json={'phien_ban': pb, 'thu_tu': 8})
    assert r.status_code == 200 and r.headers.get('x-banin-cua') == 'rust' and r.json()['thu_tu'] == 8


def test_ket_noi_cua_sach_sau_chuoi_yeu_cau(may):
    """Sau đủ loại kết thúc (201, 409 rollback, 422, 404, nhường Python, gửi lại): không kết nối nào của cửa còn giao dịch mở / giữ khóa."""
    c = _gieo(may)
    h = c['h']['nv']
    duong = f'/api/v1/dia-ban/{c["db0"]}/thon'
    for kw in ({'json': {'ten': 'S1'}}, {'json': {'ten': 'S1'}}, {'json': {'ten': ''}}, {'json': {'ten': 'S2', 'thu_tu': '1'}},
               {'json': {'ten': 'S3'}, 'headers': {**h, 'Idempotency-Key': 'k-s'}}, {'json': {'ten': 'S3'}, 'headers': {**h, 'Idempotency-Key': 'k-s'}}):
        may.rs.post(duong, **({'headers': h} | kw))
    id_ = _dem(may, "SELECT id FROM thon WHERE ten = 'Alpha'")
    assert may.rs.patch(f'/api/v1/thon/{id_}', headers=h, json={'phien_ban': 99}).status_code == 409
    assert may.rs.patch('/api/v1/thon/999999', headers=h, json={'phien_ban': 1}).status_code == 404
    _cho_cua_sach(may)


@pytest.mark.parametrize('dau, sau', [('rs', 'py'), ('py', 'rs')])
def test_hai_nguoi_sua_cung_ban_mot_thang_mot_409(may, dau, sau):
    """Khóa lạc quan khi Python và cửa cùng sửa một thôn từ cùng phien_ban: đúng một lần ghi (200), lần kia 409 kèm `hien_tai` = bản vừa ghi."""
    c = _gieo(may)
    id_ = _dem(may, "SELECT id FROM thon WHERE ten = 'Alpha'")
    cho = "SELECT count(*) FROM pg_stat_activity WHERE wait_event_type = 'Lock' AND datname = current_database()"
    kq = {}
    with may.engine.connect() as giu:
        gd = giu.begin()
        giu.execute(text('SELECT id FROM thon WHERE id = :i FOR UPDATE'), {'i': id_})
        luong = [threading.Thread(target=lambda i=i, kh=kh: kq.__setitem__(i, kh.patch(
            f'/api/v1/thon/{id_}', headers=c['h']['nv'], json={'phien_ban': 1, 'thu_tu': 10 + i})))
            for i, kh in enumerate((getattr(may, dau), getattr(may, sau)))]
        try:
            luong[0].start()
            _cho(may, cho, 1)
            luong[1].start()
            _cho(may, cho, 2)
        finally:
            gd.rollback()
        for t in luong:
            t.join(30)
    ma = sorted((kq[0].status_code, kq[1].status_code))
    assert ma == [200, 409], ma
    thang, thua = (kq[0], kq[1]) if kq[0].status_code == 200 else (kq[1], kq[0])
    assert thua.json()['ma'] == 'du_lieu_doi' and thua.json()['hien_tai'] == thang.json()
    assert list(thua.json()['hien_tai']['thon_cu']) == ['Zulu', 'A']
    assert _dem(may, f'SELECT phien_ban FROM thon WHERE id = {id_}') == 2
    assert _dem(may, "SELECT count(*) FROM nhat_ky WHERE doi_tuong = 'thon'") == 1
    assert _dem(may, "SELECT count(*) FROM su_kien WHERE doi_tuong = 'thon'") == 1
    _cho_cua_sach(may)


def test_cookie_phien_web_chong_csrf_trung_ban_python(may):
    """Cookie phiên của bản web (BM-8 bước hai — xac_thuc.rs lay_chuoi / cung_nguon): tuyến ghi của cửa đọc cookie như Python; yêu cầu ghi
    đi bằng cookie không từ chính trang → 403 khac_nguon cùng thân ở hai bản, không ghi gì; từ chính trang thì cửa tự trả lời. Đăng xuất
    có cookie nhường Python (xóa cookie), kể cả khi phiên đã hết."""
    from trung_tam import bao_mat
    c = _gieo(may)
    chuoi = c['h']['nv_web']['Authorization'].split(' ', 1)[1]
    ck = {'Cookie': f'a=1; {bao_mat.NAME_COOKIE}={chuoi}'}
    truoc = _dem(may, 'SELECT count(*) FROM ma_ghep')
    for dau in ({}, {'Sec-Fetch-Site': 'cross-site'}, {'Sec-Fetch-Site': 'same-site', 'Origin': 'http://x'}, {'Origin': 'https://ke-xau.vn'}):
        a, b = (kh.post('/api/v1/ma-ghep', json={}, headers={**ck, **dau}) for kh in (may.py, may.rs))
        assert (a.status_code, a.json()) == (b.status_code, b.json()) == (403, {'loi': 'Yêu cầu không gửi từ trang Bá Nin — tải lại trang rồi thử lại.',
                                                                                 'ma': 'khac_nguon'}), dau
        assert b.headers['x-banin-cua'] == 'rust', dau
    assert _dem(may, 'SELECT count(*) FROM ma_ghep') == truoc
    for dau in ({'Sec-Fetch-Site': 'same-origin'}, {'Origin': f'http://{so_cua.CUNG_HOST["Host"]}'}):
        r = may.rs.post('/api/v1/ma-ghep', json={}, headers={**ck, **dau})
        assert r.status_code == 201 and r.headers['x-banin-cua'] == 'rust', (dau, r.text)
    r = may.rs.get('/api/v1/toi', headers={**ck, 'Sec-Fetch-Site': 'cross-site'})
    assert r.status_code == 200 and r.headers['x-banin-cua'] == 'rust' and r.json()['nguoi']['id'] == c['id_nv']
    cung = {**ck, 'Sec-Fetch-Site': 'same-origin'}
    for ma in (200, 401):                                                   # lần hai: phiên đã hết, cookie chết vẫn bị xóa
        r = may.rs.post('/api/v1/dang-xuat', headers=cung)
        assert r.status_code == ma and 'x-banin-cua' not in r.headers
        assert f'{bao_mat.NAME_COOKIE}=;' in r.headers['set-cookie'] and 'Max-Age=0' in r.headers['set-cookie']


def test_cookie_phien_web_chong_csrf_tuyen_tep_va_xoa(may):
    """Cửa: tuyến nhận tệp (don_tep, nhap_tep, tep_excel — trần thân theo co_phien) và tuyến DELETE đi bằng cookie từ trang lạ → 403
    khac_nguon như bản Python, không ghi gì."""
    from trung_tam import bao_mat
    c = _gieo(may)
    chuoi = c['h']['nv_web']['Authorization'].split(' ', 1)[1]
    ck = {'Cookie': f'{bao_mat.NAME_COOKIE}={chuoi}', 'Sec-Fetch-Site': 'cross-site'}
    sha = 'ab' * 32
    ca = [('PUT', f'/api/v1/dia-ban/{c["db0"]}/tep/{sha}', b'x'), ('PUT', f'/api/v1/nhap/tep/{sha}', b'x'),
          ('PUT', f'/api/v1/dia-ban/{c["db0"]}/tep-excel?ten=a.xlsx', b'x'), ('DELETE', '/api/v1/tiep-nhan/999999', None),
          ('DELETE', f'/api/v1/don/{999999}', None)]
    for pt, d, than in ca:
        a, b = (kh.request(pt, d, headers={**ck, **({'Content-Type': 'application/octet-stream'} if than else {})}, content=than)
                for kh in (may.py, may.rs))
        assert (a.status_code, a.json()) == (b.status_code, b.json()), (pt, d)
        # tep-excel: máy thử không đặt kho tệp → cửa nhường Python ở bước sau co_phien (cookie đã tính là có phiên), Python trả 403
        assert (b.status_code, b.json()['ma'], b.headers.get('x-banin-cua')) == (403, 'khac_nguon', None if 'tep-excel' in d else 'rust'), (pt, d)
