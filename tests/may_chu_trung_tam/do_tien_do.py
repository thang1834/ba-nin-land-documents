"""Đo trang Tiến độ trên một xã giả cỡ thật (Bước 1 28.000 thửa, sổ theo dõi 28.500 dòng, 12 phiên OCR / 3.450 hồ sơ, 17.250 dòng rà soát,
6.300 hồ sơ quét, 1.500 dòng bàn giao, 30 mốc): bản Python và cửa Rust (rust/crates/may_chu) cùng CSDL thử — thời gian một người, 20
người cùng lúc, bộ nhớ đỉnh của hai tiến trình. Không phải test của bộ (tên không bắt đầu bằng test_): chạy tay, cần CSDL thử như bộ test
và nhị phân banin-may-chu bản release.

    BANIN_DO_LAN=5 BANIN_DO_NGUOI=20 python -X utf8 -m pytest tests/may_chu_trung_tam/do_tien_do.py -q -s

Dữ liệu giả, không PII."""

import os
import statistics
import subprocess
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

SO_THON, THUA, HO_SO_MOI_THON, DONG_MOI_HO_SO = 9, 28000, 350, 5
SHEET = ('Đất ở - Có chủ', 'Đất ở - Chưa có chủ', 'NN - Có chủ', 'NN - Chưa có chủ', 'Đất UBND', 'Đất khác')


def _gieo(p):
    admin = M.User(email='do.td@gmail.com', vai='admin', ho_ten='Đo')
    db = M.Locality(ma='bac_ninh/do_td', ten_tinh='Bắc Ninh', ten_xa='Xã Đo')
    p.add_all([admin, db])
    p.flush()
    tep = M.FileRecord(sha256='e' * 64, co=1)
    p.add(tep)
    p.flush()
    http_that.cho_xoa_nhat_ky(p)                     # không ghi lịch sử cho hàng chục nghìn dòng
    a = {'db': db.id, 'n': SO_THON, 'tep': tep.id}
    p.add_all([M.Hamlet(dia_ban_id=db.id, ten=f'Thôn {k}', thu_tu=k, to_ban_do=[str(t) for t in range(k * 5 - 4, k * 5 + 1)],
                      thon_cu={f'Cũ {k}': [str(k)]} if k % 3 == 0 else {}) for k in range(1, SO_THON + 1)])
    p.flush()
    sheet = 'ARRAY[' + ','.join(f"'{s}'" for s in SHEET) + ']'
    p.execute(text(f"""INSERT INTO phan_loai_thua (dia_ban_id, tdp, thu_tu_tdp, phien, ma_to_thua, gia_tri)
        SELECT :db, 'Thôn ' || (i % :n + 1), i % :n, 'p_' || (i % :n + 1), (i / 700 + 1) || '_' || i,
               jsonb_build_object('Mã tờ-thửa', (i / 700 + 1) || '_' || i, 'Sheet nguồn', ({sheet})[i % 6 + 1],
                                  'Tên chủ', CASE WHEN i % 6 IN (1, 3) THEN '' ELSE 'Chủ ' || i END, 'Thông tin chủ', '',
                                  'Xã 3 cấp', CASE WHEN i % 4 = 0 THEN 'Xã Cũ' ELSE '' END, 'Số tờ bản đồ (3 cấp)', (i % 30)::text)
          FROM generate_series(1, {THUA}) i"""), a)
    p.execute(text("""INSERT INTO quy_chu_thua (dia_ban_id, ma_to_thua, gia_tri)
        SELECT :db, (i / 700 + 1) || '_' || i, jsonb_build_object('Tên chủ', 'Quy ' || i, 'Thời điểm', '2026-11-20 10:00:00')
          FROM generate_series(1, :m, 14) i"""), {**a, 'm': THUA})
    p.execute(text("""INSERT INTO theo_doi_thua (dia_ban_id, tab, ma_to_thua, thu_tu, gia_tri)
        SELECT :db, CASE WHEN i <= :m THEN 'THEO DÕI' ELSE 'HỒ SƠ OCR' END, (i / 700 + 1) || '_' || i, i,
               jsonb_build_object('Mã tờ-thửa', (i / 700 + 1) || '_' || i, 'Đã thu GCN', CASE WHEN i % 3 = 0 THEN 'Đã thu GCN' ELSE '' END,
                                  'Đơn ĐKĐĐ', CASE WHEN i % 5 = 0 THEN 'Có' ELSE '' END, 'Hồ sơ GCN/GT', CASE WHEN i % 7 = 0 THEN 'x' ELSE '' END,
                                  'Xã 3 cấp', 'Xã Cũ', 'Số tờ bản đồ (3 cấp)', (i % 30)::text)
          FROM generate_series(1, :m + 500) i"""), {**a, 'm': THUA})
    lan = ','.join(f'{{"thoi_gian": "2026-{10 + j // 6:02d}-{1 + j * 4 % 28:02d}T08:00:00", "ho_so_moi": 35}}' for j in range(10))
    p.execute(text(f"""INSERT INTO phien_ocr (dia_ban_id, ma, tong_ket, tao_luc)
        SELECT :db, CASE WHEN k <= :n THEN 'ocr_thon_' || k ELSE 'ddk_thon_' || (k - :n) END,
               jsonb_build_object('don_vi', 'Thôn ' || CASE WHEN k <= :n THEN k ELSE k - :n END, 'ho_so', CASE WHEN k <= :n THEN :hs ELSE 100 END,
                                  'ocr_ket_thuc', '2026-11-20T09:00:00', 'lan_chay', '[{lan}]'::jsonb), now()
          FROM generate_series(1, :n + 3) k"""), {**a, 'hs': HO_SO_MOI_THON})
    p.execute(text("""INSERT INTO ho_so (phien_ocr_id, ma)
        SELECT po.id, 'HS ' || po.id || '-' || i FROM phien_ocr po, generate_series(1, :hs) i
         WHERE po.dia_ban_id = :db AND (po.ma LIKE 'ocr_%' OR i <= 100)"""), {**a, 'hs': HO_SO_MOI_THON})
    p.execute(text("""INSERT INTO ra_soat_dong (phien_ocr_id, bang, ma_dong, ma_ho_so, trang_thai)
        SELECT h.phien_ocr_id, 'ra_soat.xlsx', h.ma || '#' || j, h.ma,
               (ARRAY['Đã kiểm', 'Chưa kiểm', 'Loại bỏ', 'Đã kiểm'])[(h.id + j) % 4 + 1]
          FROM ho_so h JOIN phien_ocr po ON po.id = h.phien_ocr_id, generate_series(1, :d) j WHERE po.dia_ban_id = :db"""),
              {**a, 'd': DONG_MOI_HO_SO})
    p.execute(text("""INSERT INTO ho_so_quet (dia_ban_id, loai, don_vi, duong, tep_id)
        SELECT :db, 'gcn', 'Thôn ' || k, 'HS ' || k || '-' || i || '/' || f || '.pdf', :tep
          FROM generate_series(1, :n) k, generate_series(1, 350) i, generate_series(1, 2) f"""), a)
    p.execute(text("""INSERT INTO bao_cao (dia_ban_id, phien_ocr_id, ten, duong_dan, tep_id, kiem, tao_luc)
        SELECT :db, CASE WHEN j <= 5 THEN po.id END, 'BaoCao_' || po.ma || '_' || j || '.xlsx', 'dot/' || po.ma || '/' || j, :tep,
               jsonb_build_object('dong', 100, 'kiem_cong_thuc', jsonb_build_object('dat', j % 2 = 0)), now() - j * interval '3 day'
          FROM phien_ocr po, generate_series(1, 6) j WHERE po.dia_ban_id = :db AND (j <= 5 OR po.ma = 'ocr_thon_1')"""), a)
    p.execute(text("""INSERT INTO ban_giao (dia_ban_id, bao_cao, ma_ho_so, khoa_ma, phien, thon, ngay)
        SELECT :db, 'bc' || (i / 100), 'HS x-' || i, 'hs x-' || i, 'ocr_thon_' || (i % :n + 1), 'Thôn ' || (i % :n + 1), current_date
          FROM generate_series(1, 1500) i"""), a)
    p.execute(text("""INSERT INTO tien_do_moc (dia_ban_id, ngay, du_lieu)
        SELECT :db, current_date - i, jsonb_build_object('tong', jsonb_build_object('da_kiem', 1000 - i * 10, 'da_thu_gcn', 500 - i,
               'don_da_nop', 300, 'da_ocr', 3000 - i * 20, 'b1_da_quy_chu', 100))
          FROM generate_series(1, 30) i"""), a)
    p.execute(text("""INSERT INTO nhat_ky (luc, hanh_dong, doi_tuong, dia_ban_id, sau)
        SELECT now(), CASE WHEN k = 0 THEN 'day_len' ELSE 'tho_buoc_1' END, 'ban_do', :db,
               CASE WHEN k = 0 THEN '{"luc": {"p_1": "2026-11-17T10:00:00"}}'::jsonb ELSE jsonb_build_object('phan_loai', jsonb_build_object('phien', 'p_' || k)) END
          FROM generate_series(0, :n) k"""), a)
    return db.id, _phien(p, admin)


def _bo_nho(pid):
    """Bộ nhớ đỉnh (MB) của một tiến trình Windows."""
    r = subprocess.run(['powershell', '-NoProfile', '-Command', f'(Get-Process -Id {pid}).PeakWorkingSet64'], capture_output=True, text=True)
    return int(r.stdout.strip() or 0) / 2 ** 20


@pytest.fixture(scope='module')
def hai(engine_thu, url_thu, tmp_path_factory):
    if not _nhi_phan():
        pytest.skip('chưa dựng banin-may-chu')
    tm = tmp_path_factory.mktemp('do_tien_do')
    (tm / 'dist').mkdir()
    (tm / 'dist' / 'index.html').write_text('<html></html>', encoding='utf-8')
    ch = Config(db_url=url_thu, web_dist=str(tm / 'dist'), old_web_dist=str(tm / 'dist'))
    ten = http_that.kiem_csdl_thu(url_thu)
    http_that.don_bang(engine_thu, ten)
    cum = http_that.CumMayChu(tm)
    cua = None
    try:
        with sessionmaker(bind=engine_thu).begin() as p:
            db_id, ai = _gieo(p)
        cong = cum.cong(ch)
        cua = Cua(cong, http_that.bien_may_chu(ch, tm), tm / 'cua.log')
        dau = {**so_cua.CUNG_HOST, **_h(ai)}
        pid_py = next(iter(cum._may.values())).tt.pid
        with httpx.Client(base_url=f'http://127.0.0.1:{cong}', headers=dau, timeout=600, limits=httpx.Limits(max_keepalive_connections=20, keepalive_expiry=1.0)) as py, \
                httpx.Client(base_url=cua.goc, headers=dau, timeout=600, limits=httpx.Limits(max_keepalive_connections=20, keepalive_expiry=1.0)) as rs:
            yield db_id, py, rs, pid_py, cua.tt.pid, tm / 'cua.log'
    finally:
        if cua:
            cua.dong()
        cum.dong()
        http_that.don_bang(engine_thu, ten)


def _do(kh, d, lan):
    t = []
    for _ in range(lan + 1):
        a = time.perf_counter()
        kh.get(d).raise_for_status()
        t.append((time.perf_counter() - a) * 1000)
    return t[0], statistics.median(t[1:])


def _cung_luc(kh, d, n):
    """n người gọi cùng lúc → (thời gian cả đợt, trung vị, lâu nhất (ms), số trả lời do bản Rust)."""
    rao = threading.Barrier(n)
    t, cua = [0.0] * n, [False] * n

    def mot(i):
        with httpx.Client(base_url=kh.base_url, headers=kh.headers, timeout=600, limits=httpx.Limits(max_keepalive_connections=20, keepalive_expiry=1.0)) as k:
            rao.wait()
            a = time.perf_counter()
            r = k.get(d)
            t[i] = (time.perf_counter() - a) * 1000
            r.raise_for_status()
            cua[i] = r.headers.get('x-banin-cua') == 'rust'
    a = time.perf_counter()
    ds = [threading.Thread(target=mot, args=(i,)) for i in range(n)]
    for x in ds:
        x.start()
    for x in ds:
        x.join()
    return (time.perf_counter() - a) * 1000, statistics.median(t), max(t), sum(cua)


def test_do(hai):
    db_id, py, rs, pid_py, pid_rs, nhat_ky = hai
    lan, ds_nguoi = int(os.environ.get('BANIN_DO_LAN') or 5), [int(x) for x in (os.environ.get('BANIN_DO_NGUOI') or '20').split(',')]
    g = f'/api/v1/dia-ban/{db_id}'
    tuyen = [('tiến độ', f'{g}/tien-do'), ('theo thời gian tuần', f'{g}/tien-do/theo-thoi-gian'),
             ('theo thời gian tháng', f'{g}/tien-do/theo-thoi-gian?ky=thang'), ('mọi địa bàn', '/api/v1/tien-do/tong-quan')]
    print(f'\nmột người — lần đầu / trung vị {lan} lần sau (ms)')
    lech = []
    for ten, d in tuyen:
        t_py, t_rs = _do(py, d, lan), _do(rs, d, lan)
        a, b = py.get(d), rs.get(d)
        if b.headers.get('x-banin-cua') != 'rust':
            lech.append(f'{ten}: Python trả lời')
        elif so_cua.so(a, b) or a.content != b.content:
            lech.append(f'{ten}: khác')
        print(f'{ten:22} Python {"%7.0f / %7.0f" % t_py}   Rust {"%7.0f / %7.0f" % t_rs}')
    for nguoi in ds_nguoi:
        print(f'\n{nguoi} người cùng lúc — cả đợt / trung vị / lâu nhất (ms), số trả lời do bản Rust')
        for ten, d in tuyen[:1] + tuyen[3:]:
            for _ in range(2):
                x, y = _cung_luc(py, d, nguoi), _cung_luc(rs, d, nguoi)
                print(f'{ten:22} Python {"%7.0f / %6.0f / %6.0f" % x[:3]}   Rust {"%7.0f / %6.0f / %6.0f" % y[:3]}  ({y[3]}/{nguoi} Rust)')
    print(f'\nbộ nhớ đỉnh: Python {_bo_nho(pid_py):.0f} MB, cửa Rust {_bo_nho(pid_rs):.0f} MB')
    nhuong = [x for x in nhat_ky.read_text('utf-8', 'replace').splitlines() if 'nhường' in x]
    print('\n'.join(lech) or 'mọi tuyến trùng từng byte', '·', len(nhuong), 'lượt nhường', nhuong[:3])
