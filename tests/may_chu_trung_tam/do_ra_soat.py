"""Đo trang Rà soát OCR trên một bảng giả cỡ thật (400 hồ sơ × 5 = 2.000 dòng, đủ ô như máy đọc ghi, danh sách đã làm 1.500 dòng, sổ theo
dõi có — mỗi lần lưu Đã kiểm hẹn ghi sổ nền): bản Python và cửa Rust (rust/crates/may_chu, tuyến ghi bật) cùng CSDL thử — mở bảng, lưu một
dòng, 20 người cùng lưu (mỗi người một dòng), 20 tab cùng báo đang làm; bộ nhớ đỉnh. Không phải test của bộ (tên không bắt đầu bằng
test_): chạy tay, cần CSDL thử như bộ test và nhị phân banin-may-chu bản release.

    BANIN_DO_LAN=10 BANIN_DO_NGUOI=20 python -X utf8 -m pytest tests/may_chu_trung_tam/do_ra_soat.py -q -s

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
from .do_tien_do import _bo_nho
from .test_cua_rust import Cua, _h, _nhi_phan, _phien

HO_SO, DONG_MOI_HO_SO = 400, 5


def _gieo(p):
    admin = M.User(email='do.rs@gmail.com', vai='admin', ho_ten='Đo')
    db = M.Locality(ma='bac_ninh/do_rs', ten_tinh='Bắc Ninh', ten_xa='Xã Đo', ma_xa='07519')
    p.add_all([admin, db])
    p.flush()
    http_that.cho_xoa_nhat_ky(p)
    p.add_all([M.Hamlet(dia_ban_id=db.id, ten=f'Thôn {k}', thu_tu=k) for k in range(1, 10)])
    po = M.OcrSession(dia_ban_id=db.id, ma='ocr_thon_1', manifest={'don_vi': 'Thôn 1'}, tong_ket={'ho_so': HO_SO})
    p.add(po)
    p.flush()
    a = {'db': db.id, 'po': po.id, 'hs': HO_SO, 'd': DONG_MOI_HO_SO}
    p.execute(text("""INSERT INTO ra_soat_dong (phien_ocr_id, bang, ma_dong, ma_ho_so, trang_thai, gia_tri, may)
        SELECT :po, 'ra_soat.xlsx', 'AB ' || lpad(i::text, 6, '0') || '#' || j, 'AB ' || lpad(i::text, 6, '0'), 'Chưa kiểm',
               jsonb_build_object('C', 'AB ' || lpad(i::text, 6, '0'), 'D', jsonb_build_object('ngay', '2015-03-04'), 'E', 'CH' || i,
                                  'H', 'Nguyễn Văn Người ' || i || '-' || j, 'I', lpad((i * 7 + j)::text, 12, '0'),
                                  'J', jsonb_build_object('ngay', '1960-01-02'), 'K', CASE WHEN j % 2 = 0 THEN 'Nam' ELSE 'Nữ' END,
                                  'L', 'Thôn ' || (i % 9 + 1) || ', Xã Cẩm Lý, Bắc Ninh', 'M', 'Hộ gia đình', 'N', 'Chủ hộ',
                                  'T', (i % 40 + 1)::text, 'U', i::text, 'V', (i % 40 + 1)::text, 'W', i::text,
                                  'X', 'Thôn ' || (i % 9 + 1) || ', Xã Cẩm Lý, Thành phố Bắc Ninh', 'Z', 'ONT', 'AA', 120.5 + i,
                                  'AB', 'Công nhận QSDĐ như giao đất có thu tiền sử dụng đất', 'AE', 'CLN', 'AF', 30)
                     || CASE WHEN i % 10 = 0 THEN '{"AY": "Đất ở"}'::jsonb ELSE '{}'::jsonb END,
               jsonb_build_object('_rel', 'Chủ trên GCN (' || j || ')', '_file_gcn', 'AB ' || i || '/gcn.pdf', '_file_gt', 'AB ' || i || '/gt.pdf',
                                  '_issues', CASE WHEN i % 3 = 0 THEN 'mờ | viết tay' ELSE '' END, '_phan_loai', 'Đất ở', '_so_trang', '4',
                                  '_yellow', CASE WHEN i % 4 = 0 THEN '["H", "C"]'::jsonb ELSE '[]'::jsonb END)
          FROM generate_series(1, :hs) i, generate_series(1, :d) j"""), a)
    p.execute(text("""INSERT INTO da_lam_dong (dia_ban_id, dong, ma, khoa_ma, to_thua, chu)
        SELECT :db, i + 1, 'CD ' || i, 'cd' || i, (i % 40 + 1) || '_' || (i + 5000), 'Chủ ' || i FROM generate_series(1, 1500) i"""), a)
    p.add(M.DoneSource(dia_ban_id=db.id, ten='Biểu 1.xlsx', sheet='Sheet1', so_dong=1500))
    p.add(M.ParcelTracking(dia_ban_id=db.id, tab='THEO DÕI', ma_to_thua='1_1', thu_tu=1, gia_tri={}))
    p.flush()
    ids = p.execute(text("SELECT id FROM ra_soat_dong WHERE phien_ocr_id = :po ORDER BY id"), a).scalars().all()
    return db.id, po.id, ids, _phien(p, admin)


@pytest.fixture(scope='module')
def hai(engine_thu, url_thu, tmp_path_factory):
    if not _nhi_phan():
        pytest.skip('chưa dựng banin-may-chu')
    tm = tmp_path_factory.mktemp('do_ra_soat')
    (tm / 'dist').mkdir()
    (tm / 'dist' / 'index.html').write_text('<html></html>', encoding='utf-8')
    ch = Config(db_url=url_thu, web_dist=str(tm / 'dist'), old_web_dist=str(tm / 'dist'))
    ten = http_that.kiem_csdl_thu(url_thu)
    http_that.don_bang(engine_thu, ten)
    cum = http_that.CumMayChu(tm)
    cua = None
    try:
        with sessionmaker(bind=engine_thu).begin() as p:
            db_id, po_id, ids, ai = _gieo(p)
        cong = cum.cong(ch)
        cua = Cua(cong, {**http_that.bien_may_chu(ch, tm), 'BANIN_CUA_TAT': 'rust ghi *'}, tm / 'cua.log')
        dau = {**so_cua.CUNG_HOST, **_h(ai)}
        pid_py = next(iter(cum._may.values())).tt.pid
        with httpx.Client(base_url=f'http://127.0.0.1:{cong}', headers=dau, timeout=600, limits=httpx.Limits(max_keepalive_connections=20, keepalive_expiry=1.0)) as py, \
                httpx.Client(base_url=cua.goc, headers=dau, timeout=600, limits=httpx.Limits(max_keepalive_connections=20, keepalive_expiry=1.0)) as rs:
            yield db_id, po_id, ids, py, rs, pid_py, cua.tt.pid, tm / 'cua.log'
    finally:
        if cua:
            cua.dong()
        cum.dong()
        http_that.don_bang(engine_thu, ten)


def _goi(kh, pt, d, **kw):
    a = time.perf_counter()
    r = kh.request(pt, d, **kw)
    r.raise_for_status()
    return (time.perf_counter() - a) * 1000, r


def _cung_luc(kh, viec):
    """viec: [(phương thức, đường, kw)] — mỗi việc một người, cùng lúc → (cả đợt, trung vị, lâu nhất (ms), số trả lời do bản Rust)."""
    n = len(viec)
    rao = threading.Barrier(n)
    t, cua, loi = [0.0] * n, [False] * n, []

    def mot(i):
        pt, d, kw = viec[i]
        with httpx.Client(base_url=kh.base_url, headers=kh.headers, timeout=600, limits=httpx.Limits(max_keepalive_connections=20, keepalive_expiry=1.0)) as k:
            rao.wait()
            a = time.perf_counter()
            r = k.request(pt, d, **kw)
            t[i] = (time.perf_counter() - a) * 1000
            if r.status_code >= 300:
                loi.append(r.status_code)
            cua[i] = r.headers.get('x-banin-cua') == 'rust'
    a = time.perf_counter()
    ds = [threading.Thread(target=mot, args=(i,)) for i in range(n)]
    for x in ds:
        x.start()
    for x in ds:
        x.join()
    assert not loi, loi
    return (time.perf_counter() - a) * 1000, statistics.median(t), max(t), sum(cua)


def _luu(id_, i):
    return 'PATCH', f'/api/v1/ra-soat-dong/{id_}', {'json': {'phien_ban': 1, 'form': {'H': f'Người Sửa {i}', 'AA': f'{100 + i},5', 'K': 'Nam'},
                                                             'trang_thai': 'Đã kiểm', 'ghi_chu': 'đo'}}


def test_do(hai):
    db_id, po_id, ids, py, rs, pid_py, pid_rs, nhat_ky = hai
    lan, nguoi = int(os.environ.get('BANIN_DO_LAN') or 10), int(os.environ.get('BANIN_DO_NGUOI') or 20)
    bang = f'/api/v1/phien-ocr/{po_id}/ra-soat'
    print(f'\nbảng {len(ids)} dòng — một người: lần đầu / trung vị {lan} lần sau (ms)')
    for ten, kh in (('Python', py), ('Rust', rs)):
        t = [_goi(kh, 'GET', bang)[0] for _ in range(lan + 1)]
        print(f'mở bảng   {ten:6} {t[0]:7.0f} / {statistics.median(t[1:]):7.0f}')
    a, b = py.get(bang), rs.get(bang)
    print('mở bảng: thân trùng từng byte' if a.content == b.content and b.headers.get('x-banin-cua') == 'rust' else 'mở bảng: KHÁC')
    # lưu một dòng (mỗi lần một dòng khác, phien_ban 1, Đã kiểm → hẹn ghi sổ nền)
    dung = iter(ids)
    for ten, kh in (('Python', py), ('Rust', rs)):
        t = []
        for i in range(lan + 1):
            pt, d, kw = _luu(next(dung), i)
            ms, r = _goi(kh, pt, d, **kw)
            assert (r.headers.get('x-banin-cua') == 'rust') == (kh is rs)
            t.append(ms)
        print(f'lưu 1 dòng {ten:6} {t[0]:7.0f} / {statistics.median(t[1:]):7.0f}')
    print(f'\n{nguoi} người cùng lúc — cả đợt / trung vị / lâu nhất (ms)')
    for _ in range(2):
        for ten, kh in (('Python', py), ('Rust', rs)):
            x = _cung_luc(kh, [_luu(next(dung), i) for i in range(nguoi)])
            print(f'lưu       {ten:6} {"%7.0f / %6.0f / %6.0f" % x[:3]}  ({x[3]}/{nguoi} Rust)')
    for ten, kh in (('Python', py), ('Rust', rs)):
        x = _cung_luc(kh, [('PUT', f'/api/v1/dia-ban/{db_id}/dang-lam', {'json': {'tab': f't{i}', 'phien_ocr_id': po_id, 'ma_ho_so': f'AB {i}'}})
                           for i in range(nguoi)])
        print(f'đang làm  {ten:6} {"%7.0f / %6.0f / %6.0f" % x[:3]}  ({x[3]}/{nguoi} Rust)')
        x = _cung_luc(kh, [('GET', bang, {}) for _ in range(nguoi)])
        print(f'mở bảng   {ten:6} {"%7.0f / %6.0f / %6.0f" % x[:3]}  ({x[3]}/{nguoi} Rust)')
    print(f'\nbộ nhớ đỉnh: Python {_bo_nho(pid_py):.0f} MB, cửa Rust {_bo_nho(pid_rs):.0f} MB')
    nhuong = [x for x in nhat_ky.read_text('utf-8', 'replace').splitlines() if 'nhường' in x]
    print(len(nhuong), 'lượt nhường', nhuong[:3])
