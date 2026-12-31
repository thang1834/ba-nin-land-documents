"""Đo tuyến ghi trang Nhập đơn / Sổ theo dõi trên một xã giả cỡ thật (Bước 1 28.000 thửa, sổ theo dõi 28.000 dòng, 2.000 đơn đã lưu): bản
Python và cửa Rust (tuyến ghi bật) cùng CSDL thử — lưu một đơn (tự điền Thông tin chủ đọc dữ liệu ghép cả xã), dựng file Word của đơn
(POST …/nhap-don/word — tuyến này còn ở Python, đo để biết phần của nó trong "lưu một đơn kèm dựng docx"), sửa một ô sổ theo dõi,
20 người cùng lưu. Không phải test của bộ: chạy tay, cần CSDL thử như bộ test và nhị phân banin-may-chu bản release.

    BANIN_DO_LAN=10 BANIN_DO_NGUOI=20 python -X utf8 -m pytest tests/may_chu_trung_tam/do_nhap_don.py -q -s

Dữ liệu giả, không PII."""

import os
import statistics
import threading
import time

import httpx
import pytest
from sqlalchemy import text
from sqlalchemy.orm import sessionmaker

from trung_tam import mo_hinh as M
from trung_tam.cau_hinh import Config

from . import http_that, so_cua
from .test_cua_rust import Cua, _h, _nhi_phan, _phien

THUA, DON = 28000, 2000


def _gieo(p):
    admin = M.User(email='do.nd@gmail.com', vai='admin', ho_ten='Đo')
    db = M.Locality(ma='bac_ninh/do_nd', ten_tinh='Bắc Ninh', ten_xa='Xã Đo')
    p.add_all([admin, db])
    p.flush()
    http_that.cho_xoa_nhat_ky(p)
    a = {'db': db.id, 'nd': admin.id}
    p.add(M.Hamlet(dia_ban_id=db.id, ten='Thôn 1', thu_tu=0))
    p.execute(text("""INSERT INTO phan_loai_thua (dia_ban_id, tdp, thu_tu_tdp, phien, ma_to_thua, gia_tri)
        SELECT :db, 'Thôn ' || (i % 9 + 1), i % 9, 'p_' || (i % 9 + 1), (i / 700 + 1) || '_' || i,
               jsonb_build_object('Mã tờ-thửa', (i / 700 + 1) || '_' || i, 'Sheet nguồn',
                                  CASE WHEN i % 3 = 0 THEN 'Đất ở - Chưa có chủ' ELSE 'Đất ở - Có chủ' END,
                                  'Tên chủ', 'Chủ ' || i, 'Thông tin chủ', CASE WHEN i % 3 = 0 THEN '' ELSE 'Chủ ' || i END)
          FROM generate_series(1, :m) i"""), {**a, 'm': THUA})
    p.execute(text("""INSERT INTO quy_chu_thua (dia_ban_id, ma_to_thua, gia_tri)
        SELECT :db, (i / 700 + 1) || '_' || i, jsonb_build_object('Tên chủ', 'Quy ' || i, 'Thời điểm', '2026-11-20 10:00:00')
          FROM generate_series(1, :m, 14) i"""), {**a, 'm': THUA})
    p.execute(text("""INSERT INTO theo_doi_thua (dia_ban_id, tab, ma_to_thua, thu_tu, gia_tri)
        SELECT :db, 'THEO DÕI', (i / 700 + 1) || '_' || i, i, jsonb_build_object('Mã tờ-thửa', (i / 700 + 1) || '_' || i, 'Ghi chú', '')
          FROM generate_series(1, :m) i"""), {**a, 'm': THUA})
    p.execute(text("""INSERT INTO don_dkdd (dia_ban_id, ma_khach, ma, khoa_ma, thon, ho_ten, mau, form, ngay_luu, nguon, nguoi_dung_id)
        SELECT :db, 'cu-' || i, 'CU ' || i, 'cu ' || i, 'Thôn 1', 'Người ' || i, 'dat_o',
               jsonb_build_object('than', jsonb_build_object('mau', 'dat_o', 'du_lieu', jsonb_build_object('to', (i / 700 + 1)::text,
                                  'thua', i::text))), DATE '2026-11-20', 'may_tinh', :nd
          FROM generate_series(1, :n) i"""), {**a, 'n': DON})
    return db.id, _phien(p, admin)


@pytest.fixture(scope='module')
def hai(engine_thu, url_thu, tmp_path_factory):
    if not _nhi_phan():
        pytest.skip('chưa dựng banin-may-chu')
    tm = tmp_path_factory.mktemp('do_nhap_don')
    (tm / 'dist').mkdir()
    (tm / 'dist' / 'index.html').write_text('<html></html>', encoding='utf-8')
    (tm / 'kho').mkdir()
    ch = Config(db_url=url_thu, web_dist=str(tm / 'dist'), old_web_dist=str(tm / 'dist'), file_store=str(tm / 'kho'))
    ten = http_that.kiem_csdl_thu(url_thu)
    http_that.don_bang(engine_thu, ten)
    cum = http_that.CumMayChu(tm)
    cua = None
    try:
        with sessionmaker(bind=engine_thu).begin() as p:
            db_id, ai = _gieo(p)
        cong = cum.cong(ch)
        cua = Cua(cong, {**http_that.bien_may_chu(ch, tm), 'BANIN_CUA_TAT': 'rust ghi *'}, tm / 'cua.log')
        dau = {**so_cua.CUNG_HOST, **_h(ai)}
        with httpx.Client(base_url=f'http://127.0.0.1:{cong}', headers=dau, timeout=600, limits=httpx.Limits(max_keepalive_connections=20, keepalive_expiry=1.0)) as py, \
                httpx.Client(base_url=cua.goc, headers=dau, timeout=600, limits=httpx.Limits(max_keepalive_connections=20, keepalive_expiry=1.0)) as rs:
            yield db_id, py, rs, tm / 'cua.log'
    finally:
        if cua:
            cua.dong()
        cum.dong()
        http_that.don_bang(engine_thu, ten)


DEM = [0]


def _don(i_thua, nhan):
    """i_thua None: thửa 'Đất ở - Chưa có chủ' chưa đơn nào dùng (bộ đếm chung của cả lượt đo)."""
    DEM[0] += 1
    i_thua = 3 * (100 + DEM[0]) if i_thua is None else i_thua
    return {'ma_khach': f'do-{nhan}-{DEM[0]}', 'ma': f'DO {nhan} {DEM[0]}', 'thon': 'Thôn 1', 'ho_ten': f'Người Đo {DEM[0]}', 'mau': 'dat_o',
            'form': {'than': {'mau': 'dat_o', 'du_lieu': {'to': str(i_thua // 700 + 1), 'thua': str(i_thua)}}}}


def _gio(f, lan):
    t = []
    for _ in range(lan + 1):
        a = time.perf_counter()
        f()
        t.append((time.perf_counter() - a) * 1000)
    return t[0], statistics.median(t[1:])


def _cung_luc(kh, g, n, nhan):
    rao = threading.Barrier(n)
    t, cua = [0.0] * n, [False] * n
    than = [_don(None, f'{nhan}{i}') for i in range(n)]

    def mot(i):
        with httpx.Client(base_url=kh.base_url, headers=kh.headers, timeout=600, limits=httpx.Limits(max_keepalive_connections=20, keepalive_expiry=1.0)) as k:
            rao.wait()
            a = time.perf_counter()
            r = k.post(f'{g}/don', json=than[i])
            t[i] = (time.perf_counter() - a) * 1000
            assert r.status_code == 201, r.text[:300]
            cua[i] = r.headers.get('x-banin-cua') == 'rust'
    a = time.perf_counter()
    ds = [threading.Thread(target=mot, args=(i,)) for i in range(n)]
    for x in ds:
        x.start()
    for x in ds:
        x.join()
    return (time.perf_counter() - a) * 1000, statistics.median(t), max(t), sum(cua)


def test_do(hai):
    db_id, py, rs, nhat_ky = hai
    lan, nguoi = int(os.environ.get('BANIN_DO_LAN') or 10), int(os.environ.get('BANIN_DO_NGUOI') or 20)
    g = f'/api/v1/dia-ban/{db_id}'
    print(f'\nmột người — lần đầu / trung vị {lan} lần sau (ms)')
    for ten, kh in (('Python', py), ('Rust', rs)):
        def luu():
            r = kh.post(f'{g}/don', json=_don(None, ten))      # thửa 'Đất ở - Chưa có chủ' trống: tự điền Thông tin chủ
            assert r.status_code == 201 and r.json()['dien_chu'] == 1, r.text[:300]
            assert (r.headers.get('x-banin-cua') == 'rust') == (kh is rs)
        print(f'lưu một đơn       {ten:6} {"%7.0f / %7.0f" % _gio(luu, lan)}')
    word = {'mau': 'dat_o', 'du_lieu': {'ho_ten': 'Người Đo', 'to': '1', 'thua': '3'}, 'giay': 'don'}
    print(f'dựng Word (Python, qua cửa) {"%7.0f / %7.0f" % _gio(lambda: rs.post(f"{g}/nhap-don/word", json=word).raise_for_status(), lan)}')
    for ten, kh in (('Python', py), ('Rust', rs)):
        ban = [0]

        def sua():
            r = kh.get(f'{g}/so-theo-doi?gioi_han=1')
            dong = r.json()['dong'][0]
            ban[0] += 1
            s = kh.patch(f'/api/v1/so-theo-doi/{dong["id"]}', json={'phien_ban': dong['phien_ban'], 'thay_doi': {'Ghi chú': f'{ten} {ban[0]}'}})
            assert s.status_code == 200 and not s.json()['khong_doi'], s.text[:300]
        print(f'sửa một ô sổ (kèm đọc dòng) {ten:6} {"%7.0f / %7.0f" % _gio(sua, lan)}')
    print(f'\n{nguoi} người cùng lưu đơn — cả đợt / trung vị / lâu nhất (ms), số trả lời do bản Rust')
    for lan_thu in range(2):
        x, y = _cung_luc(py, g, nguoi, f'p{lan_thu}'), _cung_luc(rs, g, nguoi, f'r{lan_thu}')
        print(f'Python {"%7.0f / %6.0f / %6.0f" % x[:3]}   Rust {"%7.0f / %6.0f / %6.0f" % y[:3]}  ({y[3]}/{nguoi} Rust)')
    nhuong = [x for x in nhat_ky.read_text('utf-8', 'replace').splitlines() if 'nhường' in x]
    print(len(nhuong), 'lượt nhường', nhuong[:3])
