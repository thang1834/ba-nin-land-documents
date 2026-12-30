"""Đo trang Tiếp nhận / tripod: bản Python và cửa Rust (rust/crates/may_chu) cùng CSDL thử — danh sách theo ngày (300 hồ sơ, 1.500
trang), gửi một trang ảnh 3 MB (tuyến ở lại Python: cửa chỉ chuyển tiếp — đo phần cửa thêm vào), 20 điện thoại cùng gửi, đơn đang mở nhận
ảnh 3 MB (tuyến Rust: lưu nguyên tệp vào kho), 20 điện thoại tripod cùng giữ lượt hỏi lệnh trong lúc máy tính đổi mã hồ sơ. Không phải test
của bộ (tên không bắt đầu bằng test_): chạy tay, cần CSDL thử như bộ test và nhị phân banin-may-chu bản release.

    BANIN_DO_LAN=5 python -X utf8 -m pytest tests/may_chu_trung_tam/do_tiep_nhan.py -q -s

Dữ liệu giả, không PII."""

import io
import os
import statistics
import threading
import time

import httpx
import pytest
from sqlalchemy import text
from sqlalchemy.orm import sessionmaker

from trung_tam import mo_hinh as M
from trung_tam import tiep_nhan as TN
from trung_tam.cau_hinh import Config

from . import http_that, so_cua
from .test_cua_rust import Cua, _nhi_phan, _phien

SO_HO_SO, SO_TRANG, SO_DIEN_THOAI = 300, 5, 20
LAN = int(os.environ.get('BANIN_DO_LAN', '5'))


def _anh_3mb():
    """JPEG thật ~3 MB (nhiễu — nén kém) 3000 × 4000 như ảnh điện thoại."""
    import numpy as np
    from PIL import Image
    rng = np.random.default_rng(1)
    for q in (95, 90, 85, 80, 70):
        b = io.BytesIO()
        Image.fromarray(rng.integers(0, 255, (1600, 1200, 3), dtype=np.uint8)).resize((3000, 4000)).save(b, 'JPEG', quality=q)
        if b.tell() <= 3.3 * 1024 * 1024:
            return b.getvalue()
    return b.getvalue()


def _gieo(p):
    admin = M.User(email='do.tn@gmail.com', vai='admin', ho_ten='Đo')
    db = M.Locality(ma='bac_ninh/do_tn', ten_tinh='Bắc Ninh', ten_xa='Xã Đo')
    p.add_all([admin, db])
    p.flush()
    p.add(M.Hamlet(dia_ban_id=db.id, ten='Thôn 1', thu_tu=0))
    tep = M.FileRecord(sha256='e' * 64, co=1)
    p.add(tep)
    p.flush()
    hom_nay = TN.today()
    p.execute(text("""INSERT INTO tn_ho_so (dia_ban_id, ngay, thon, ma, khoa_ma, trang_thai, nguoi_dung_id, ten_thiet_bi, tao_luc)
        SELECT :db, :ngay, 'Thôn 1', CASE WHEN i % 7 = 0 THEN NULL ELSE 'AB ' || lpad(i::text, 6, '0') END, 'AB' || lpad(i::text, 6, '0'),
               (ARRAY['dang_chup', 'cho_chuyen', 'da_chuyen', 'trung'])[i % 4 + 1], :nd, 'Máy', now() - interval '1 hour'
          FROM generate_series(1, :n) i"""), {'db': db.id, 'ngay': hom_nay, 'nd': admin.id, 'n': SO_HO_SO})
    p.execute(text("""INSERT INTO tn_trang (ho_so_id, loai, stt, tep_id, rong, cao, canh_bao, tao_luc)
        SELECT h.id, CASE WHEN j <= 2 THEN 'GCN' ELSE 'GT' END, CASE WHEN j <= 2 THEN j ELSE j - 2 END, :tep, 3000, 4000,
               CASE WHEN j = 1 THEN '["Ảnh mờ"]'::jsonb ELSE '[]'::jsonb END, now() - interval '1 hour'
          FROM tn_ho_so h, generate_series(1, :t) j WHERE h.dia_ban_id = :db"""), {'db': db.id, 'tep': tep.id, 't': SO_TRANG})
    phien = {'may': _phien(p, admin, 'web')}
    for i in range(SO_DIEN_THOAI):                     # mỗi điện thoại một tài khoản (tripod: mỗi tài khoản một máy)
        nv = M.User(email=f'do.tn{i}@gmail.com', ho_ten=f'Đo {i}')
        p.add(nv)
        p.flush()
        p.add(M.LocalityPermission(nguoi_dung_id=nv.id, dia_ban_id=db.id, vai='sua'))
        phien[i] = _phien(p, nv, 'android')
    p.flush()
    ho_so = p.execute(text('SELECT id FROM tn_ho_so WHERE dia_ban_id = :db AND trang_thai = :tt ORDER BY id'),
                      {'db': db.id, 'tt': 'dang_chup'}).scalars().all()
    return {'db': db.id, 'ho_so': ho_so, 'h': {k: {'Authorization': f'Bearer {v["chuoi"]}'} for k, v in phien.items()}}


@pytest.fixture(scope='module')
def may(engine_thu, url_thu, tmp_path_factory):
    if not _nhi_phan():
        pytest.skip('chưa dựng nhị phân banin-may-chu')
    tm = tmp_path_factory.mktemp('do_tiep_nhan')
    dist = tm / 'dist'
    dist.mkdir()
    (dist / 'index.html').write_text('<html></html>', encoding='utf-8')
    (tm / 'kho').mkdir()
    ten = http_that.kiem_csdl_thu(url_thu)
    http_that.don_bang(engine_thu, ten)
    with sessionmaker(bind=engine_thu).begin() as p:
        du = _gieo(p)
    ch = Config(db_url=url_thu, web_dist=str(dist), old_web_dist=str(dist), file_store=str(tm / 'kho'))
    bien = http_that.bien_may_chu(ch, tm)
    cum = http_that.CumMayChu(tm)
    try:
        cong = cum.cong(ch)
        cua = Cua(cong, {**bien, 'BANIN_CUA_TAT': 'rust ghi *', 'BANIN_CUA_SO_KET_NOI': '10'}, tm / 'cua.log')
        yield {'py': f'http://127.0.0.1:{cong}', 'rs': cua.goc, 'du': du, 'engine': engine_thu}
        cua.dong()
    finally:
        cum.dong()
        http_that.don_bang(engine_thu, ten)


def _giay(ham, lan=LAN):
    ham()                                                # lượt làm nóng
    ra = []
    for _ in range(lan):
        t = time.perf_counter()
        ham()
        ra.append(time.perf_counter() - t)
    return statistics.median(ra)


def _cung_luc(ham, n):
    """n luồng cùng gọi ham(i) một lần → (tổng giây, giây chậm nhất)."""
    t = {}
    bat_dau = threading.Barrier(n)

    def chay(i):
        bat_dau.wait()
        t0 = time.perf_counter()
        ham(i)
        t[i] = time.perf_counter() - t0
    luong = [threading.Thread(target=chay, args=(i,)) for i in range(n)]
    t0 = time.perf_counter()
    for x in luong:
        x.start()
    for x in luong:
        x.join(120)
    return time.perf_counter() - t0, max(t.values())


def test_do(may):
    du, anh = may['du'], _anh_3mb()
    kq = []
    for ten in ('py', 'rs'):
        goc = may[ten]
        kh = httpx.Client(base_url=goc, headers=so_cua.CUNG_HOST, timeout=120, limits=httpx.Limits(max_keepalive_connections=20, keepalive_expiry=1.0))
        h = du['h']['may']
        duong = f'/api/v1/dia-ban/{du["db"]}/tiep-nhan'

        def ds():
            assert kh.get(duong, headers=h).status_code == 200
        dong = {'danh sách theo ngày': _giay(ds)}
        hs = iter(du['ho_so'])

        def gui(i=None):
            k = httpx.Client(base_url=goc, headers=so_cua.CUNG_HOST, timeout=120, limits=httpx.Limits(max_keepalive_connections=20, keepalive_expiry=1.0)) if i is not None else kh
            r = k.post(f'/api/v1/tiep-nhan/{next(hs)}/trang', headers=h,
                       files={'anh': ('a.jpg', anh, 'image/jpeg')}, data={'loai': 'GCN', 'may_tinh': 'true'})
            assert r.status_code == 200, r.text[:300]
        dong['gửi một trang 3 MB'] = _giay(gui, 3)
        dong['20 điện thoại cùng gửi (tổng / chậm nhất)'] = _cung_luc(gui, SO_DIEN_THOAI)
        d = kh.post(f'/api/v1/dia-ban/{du["db"]}/don-mo', headers=h, json={}).json()['id']

        def don():
            r = kh.post(f'/api/v1/don-mo/{d}/anh', headers=h, files={'anh': ('a.jpg', anh, 'image/jpeg')}, data={'loai': 'sau'})
            assert r.status_code == 200 and (ten == 'py') != (r.headers.get('x-banin-cua') == 'rust'), r.text[:300]
        dong['đơn đang mở nhận ảnh 3 MB'] = _giay(don)

        # 20 điện thoại giữ lượt hỏi lệnh (mỗi điện thoại một tài khoản tripod riêng: cùng tài khoản thì máy sau thay máy trước)
        dung = threading.Event()

        def hoi(i):
            k = httpx.Client(base_url=goc, headers=so_cua.CUNG_HOST, timeout=60, limits=httpx.Limits(max_keepalive_connections=20, keepalive_expiry=1.0))
            while not dung.is_set():
                k.get(f'/api/v1/dia-ban/{du["db"]}/tripod/lenh', headers=du['h'][i])
        with may['engine'].begin() as kn:
            kn.execute(text('DELETE FROM tripod'))
        luong = [threading.Thread(target=hoi, args=(i,), daemon=True) for i in range(SO_DIEN_THOAI)]
        for x in luong:
            x.start()
        time.sleep(2)
        h_ma = du['ho_so'][-1]

        def doi_ma():
            assert kh.put(f'/api/v1/tiep-nhan/{h_ma}/thon', headers=h, json={'thon': 'Thôn 1'}).status_code == 200
        dong['đổi thôn một hồ sơ khi 20 điện thoại tripod chờ'] = _giay(doi_ma)
        dong['danh sách khi 20 điện thoại tripod chờ'] = _giay(ds)
        dung.set()
        kq.append(dong)
        kh.close()
    print()
    for k in kq[0]:
        py, rs = kq[0][k], kq[1][k]
        chu = (lambda x: f'{x[0] * 1000:.0f} / {x[1] * 1000:.0f} ms') if isinstance(py, tuple) else (lambda x: f'{x * 1000:.0f} ms')
        print(f'{k}: Python {chu(py)} · qua cửa {chu(rs)}')
