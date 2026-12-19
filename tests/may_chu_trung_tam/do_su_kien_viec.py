"""Đo luồng sự kiện và hàng đợi việc: máy chủ Python và cửa Rust (rust/crates/may_chu) trên cùng CSDL thử. Không phải test của bộ (tên không
bắt đầu bằng test_): chạy tay, cần CSDL thử như bộ test và nhị phân banin-may-chu bản release.

    BANIN_DO_LUONG=500 BANIN_DO_THO=8 python -X utf8 -m pytest tests/may_chu_trung_tam/do_su_kien_viec.py -q -s

- Sự kiện: N app mở luồng cùng lúc → thời gian tới khi cả N nhận header, /dia-ban lúc đang mở (p50 / lớn nhất), 3 sự kiện tới đủ N luồng,
  thu hồi thiết bị → N luồng nhận het_phien, số kết nối CSDL của cửa đang làm gì đó lúc rảnh.
- Việc: T máy thợ (thiết bị `tho` riêng) cùng hỏi việc liên tục trên 25·T việc chờ: mỗi việc nhận → gia hạn ×2 → báo xong. Thời gian
  nhận / gia hạn (p50, p95), tổng thời gian, không việc nào hai máy cùng nhận.

Dữ liệu giả, không PII."""

import os
import socket
import statistics
import threading
import time

import httpx
import pytest
from sqlalchemy import text
from sqlalchemy.orm import sessionmaker

from trung_tam import dong_bo
from trung_tam import mo_hinh as M
from trung_tam.cau_hinh import CauHinh

from . import http_that
from .test_cua_rust import Cua, _nhi_phan, _phien

N_LUONG = int(os.environ.get('BANIN_DO_LUONG', '500'))
N_THO = int(os.environ.get('BANIN_DO_THO', '8'))
VIEC_MOI_THO = 25


@pytest.fixture(scope='module')
def may(engine_thu, url_thu, tmp_path_factory):
    if not _nhi_phan():
        pytest.skip('chưa dựng nhị phân banin-may-chu')
    tm = tmp_path_factory.mktemp('do_su_kien_viec')
    dist = tm / 'dist'
    dist.mkdir()
    (dist / 'index.html').write_text('<html></html>', encoding='utf-8')
    ten = http_that.kiem_csdl_thu(url_thu)
    cau_hinh = CauHinh(db_url=url_thu, web_dist=str(dist), web_dist_cu=str(dist))
    cum = http_that.CumMayChu(tm)
    cua = None
    try:
        cong = cum.cong(cau_hinh)
        cua = Cua(cong, {**http_that.bien_may_chu(cau_hinh, tm), 'BANIN_CUA_TAT': 'rust ghi *'}, tm / 'cua.log')
        yield {'python': f'http://127.0.0.1:{cong}', 'cua': cua.goc, 'engine': engine_thu, 'ten': ten}
    finally:
        if cua is not None:
            cua.dong()
        cum.dong()
        http_that.don_bang(engine_thu, ten)


def _gieo(m, so_tho=0, so_viec=0):
    http_that.don_bang(m['engine'], m['ten'])
    with sessionmaker(bind=m['engine'], expire_on_commit=False).begin() as p:
        admin, nv = M.NguoiDung(email='do.sk@gmail.com', vai='admin'), M.NguoiDung(email='do.nv@gmail.com', vai='nhan_vien')
        db = M.DiaBan(ma='do/su_kien', ten_tinh='Tỉnh', ten_xa='Xã')
        p.add_all([admin, nv, db])
        p.flush()
        p.add(M.QuyenDiaBan(nguoi_dung_id=nv.id, dia_ban_id=db.id, vai='xem'))
        c = {'db': db.id, 'admin': _phien(p, admin), 'nv': _phien(p, nv), 'tho': [_phien(p, admin, 'tho') for _ in range(so_tho)]}
        if so_viec:
            p.execute(text("INSERT INTO viec (dia_ban_id, loai, tham_so) SELECT :d, 'do_thu', '{}' FROM generate_series(1, :n)"),
                      {'d': db.id, 'n': so_viec})
    return c


def _pt(ds, q):
    ds = sorted(ds)
    return ds[min(len(ds) - 1, int(len(ds) * q))] * 1000


# ------------------------------------------------------------------------------------------------------------ luồng sự kiện
class _Luong:
    def __init__(self, s):
        self.s, self.nd = s, b''


def _doc_toi(lu, dau_hieu, het):
    while dau_hieu not in lu.nd:
        lu.s.settimeout(max(het - time.monotonic(), 0.01))
        khuc = lu.s.recv(65536)
        if not khuc:
            raise AssertionError('luồng đóng sớm')
        lu.nd += khuc


def _do_luong(m, ben):
    c = _gieo(m)
    host, cong = m[ben].removeprefix('http://').split(':')
    dau = f'GET /api/v1/su-kien HTTP/1.1\r\nHost: x\r\nAuthorization: Bearer {c["nv"]["chuoi"]}\r\n\r\n'.encode()
    t0 = time.monotonic()
    ds = []
    for _ in range(N_LUONG):
        s = socket.create_connection((host, int(cong)), 30)
        s.sendall(dau)
        ds.append(_Luong(s))
    kq = {}
    try:
        do = []
        with httpx.Client(base_url=m[ben], timeout=60, limits=httpx.Limits(max_keepalive_connections=20, keepalive_expiry=1.0)) as kh:
            for _ in range(10):
                t = time.monotonic()
                assert kh.get('/api/v1/dia-ban', headers={'Authorization': f'Bearer {c["nv"]["chuoi"]}'}).status_code == 200
                do.append(time.monotonic() - t)
        for s in ds:
            _doc_toi(s, b'\r\n\r\n', t0 + 120)
        kq['mo'] = time.monotonic() - t0
        kq['dia_ban'] = (statistics.median(do) * 1000, max(do) * 1000)
        time.sleep(2)
        with m['engine'].connect() as kn:
            kq['ket_noi_cua'] = kn.execute(text("SELECT count(*) FROM pg_stat_activity WHERE application_name = 'banin-may-chu' "
                                                "AND datname = current_database() AND state <> 'idle'")).scalar()
        t1 = time.monotonic()
        with sessionmaker(bind=m['engine']).begin() as p:
            for i in range(3):
                dong_bo.phat(p, 'them', 'do', f'e{i}', c['db'], {'i': i})
        for s in ds:
            _doc_toi(s, b'"e2"', t1 + 60)
        kq['su_kien'] = time.monotonic() - t1
        t2 = time.monotonic()
        with m['engine'].begin() as kn:
            kn.execute(text('UPDATE thiet_bi SET thu_hoi_luc = now() WHERE id = :t'), {'t': c['nv']['tb']})
        for s in ds:
            _doc_toi(s, b'het_phien', t2 + 60)
        kq['het_phien'] = time.monotonic() - t2
    finally:
        for s in ds:
            s.s.close()
    return kq


def test_do_luong_su_kien(may):
    for ben in ('python', 'cua'):
        kq = _do_luong(may, ben)
        print(f'\n{ben}: {N_LUONG} luồng mở xong {kq["mo"]:.2f} s · /dia-ban lúc mở p50 {kq["dia_ban"][0]:.0f} ms, lớn nhất {kq["dia_ban"][1]:.0f} ms'
              f' · 3 sự kiện tới đủ {kq["su_kien"]:.2f} s · het_phien {kq["het_phien"]:.2f} s · kết nối cửa đang làm lúc rảnh {kq["ket_noi_cua"]}')


# ------------------------------------------------------------------------------------------------------------ hàng đợi việc
def _do_viec(m, ben):
    c = _gieo(m, N_THO, N_THO * VIEC_MOI_THO)
    do = {'nhan': [], 'gia_han': [], 'xong': []}
    da_nhan, khoa = [], threading.Lock()

    def tho(ph):
        h = {'Authorization': f'Bearer {ph["chuoi"]}'}
        with httpx.Client(base_url=m[ben], headers=h, timeout=60, limits=httpx.Limits(max_keepalive_connections=20, keepalive_expiry=1.0)) as kh:
            while True:
                t = time.monotonic()
                r = kh.post('/api/v1/viec/nhan', json={'loai': ['do_thu'], 'giay_thue': 300})
                with khoa:
                    do['nhan'].append(time.monotonic() - t)
                assert r.status_code == 200, r.text
                v = r.json()['viec']
                if v is None:
                    return
                with khoa:
                    da_nhan.append(v['id'])
                for i in range(2):
                    t = time.monotonic()
                    r = kh.post(f'/api/v1/viec/{v["id"]}/gia-han', json={'lan_nhan': v['lan_nhan'], 'tien_do': 30 * (i + 1)})
                    assert r.status_code == 200, r.text
                    with khoa:
                        do['gia_han'].append(time.monotonic() - t)
                t = time.monotonic()
                r = kh.post(f'/api/v1/viec/{v["id"]}/xong', json={'lan_nhan': v['lan_nhan'], 'ket_qua': {'ok': True}})
                assert r.status_code == 200, r.text
                with khoa:
                    do['xong'].append(time.monotonic() - t)

    t0 = time.monotonic()
    luong = [threading.Thread(target=tho, args=(ph,)) for ph in c['tho']]
    for t in luong:
        t.start()
    for t in luong:
        t.join()
    tong = time.monotonic() - t0
    assert sorted(da_nhan) == sorted(set(da_nhan)) and len(da_nhan) == N_THO * VIEC_MOI_THO
    return tong, do


def test_do_hang_doi_viec(may):
    for ben in ('python', 'cua'):
        tong, do = _do_viec(may, ben)
        print(f'\n{ben}: {N_THO} máy thợ, {N_THO * VIEC_MOI_THO} việc trong {tong:.2f} s · '
              + ' · '.join(f'{k} p50 {_pt(v, 0.5):.0f} ms p95 {_pt(v, 0.95):.0f} ms' for k, v in do.items()))
