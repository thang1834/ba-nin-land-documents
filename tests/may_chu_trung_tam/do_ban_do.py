"""Đo trang Bản đồ / Tiến độ trên bộ bản đồ giả cỡ thật (40 tờ bộ chính + 20 tờ bộ cũ, ~30.000 thửa, Bước 1 hai TDP, 2.000 quy chủ): bản
Python và cửa Rust (rust/crates/may_chu) cùng CSDL thử, so thân trả lời rồi in thời gian. Không phải test của bộ (tên không bắt đầu bằng
test_): chạy tay, cần CSDL thử như bộ test và nhị phân banin-may-chu bản release.

    BANIN_DO_LAN=5 BANIN_DO_CHI='mọi tờ,một tờ' python -X utf8 -m pytest tests/may_chu_trung_tam/do_ban_do.py -q -s

Dữ liệu giả, không PII."""

import os
import random
import statistics
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor

import httpx
import pytest
from sqlalchemy import delete, insert
from sqlalchemy.orm import sessionmaker

from trung_tam import ban_do as BDT
from trung_tam import mo_hinh as M
from trung_tam.cau_hinh import Config

from . import http_that, so_cua
from .test_cua_rust import Cua, _h, _nhi_phan, _phien

SO_TO, SO_TO_CU, THUA_MOI_TO = 40, 20, 750
HO = ('Nguyễn', 'Trần', 'Lê', 'Phạm', 'Hoàng', 'Vũ', 'Đặng', 'Bùi')
DEM = ('Văn', 'Thị', 'Đức', 'Minh', 'Ngọc', 'Hữu')
TEN = ('An', 'Bình', 'Cường', 'Dũng', 'Giang', 'Hà', 'Khánh', 'Lan', 'Mai', 'Nam', 'Tuấn', 'Yến')
SHEET = ('Đất ở - Có chủ', 'Đất ở - Chưa có chủ', 'NN - Có chủ', 'NN - Chưa có chủ', 'Đất UBND', 'Đất khác')
QUY_DOI = {'xa_moi': 'Xã Đo', 'xa_cu': [{'ten': 'Xã Đo', 'to_tu': 1, 'to_den': 60, 'cong': 0},
                                        {'ten': 'Bắc Đo', 'to_tu': 1, 'to_den': 20, 'cong': 100, 'to_doi_thua': [105]}]}


def _thua(r, to, so):
    x0, y0 = 590000 + (to % 8) * 900 + (so % 30) * 30 + r.random(), 2350000 + (to // 8) * 900 + (so // 30) * 30 + r.random()
    n = r.randint(4, 8)
    vn = [[round(x0 + 12 * r.random() + (i % 2) * 15, 3), round(y0 + 12 * r.random() + (i // 2) * 9, 3)] for i in range(n)]
    wgs = [[106.0 + (x - 500000) / 1e5, 21.0 + (y - 2300000) / 1e5] for x, y in vn]
    dt = round(abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(vn, vn[1:] + vn[:1]))) / 2, 1)
    return {'so_thua': so, 'so_khac': [so + 1000] if so % 97 == 0 else [], 'ma_loai_dat': r.choice(('ONT', 'CLN', 'LUC', 'ODT')),
            'dien_tich': dt if so % 5 else int(dt), 'dien_tich_tinh': dt + r.random() / 10, 'chu': f'{r.choice(HO)} {r.choice(TEN)}' if so % 3 else '',
            'dia_chi': '', 'ghi_chu': '', 'canh_bao': 'trùng số' if so % 211 == 0 else '', 'vn2000': vn, 'wgs84': wgs,
            'tam': [sum(p[0] for p in wgs) / n, sum(p[1] for p in wgs) / n]}


def _gieo(p):
    r = random.Random(20261123)
    admin = M.User(email='do@gmail.com', vai='admin', ho_ten='Đo')
    db = M.Locality(ma='bac_ninh/do', ten_tinh='Bắc Ninh', ten_xa='Xã Đo', cau_hinh={'quy_doi_to': QUY_DOI})
    p.add_all([admin, db])
    p.flush()
    bo = [M.MapSet(dia_ban_id=db.id, ma='xa_do', ten='Xã Đo', mau='#1565c0', xa_cu='Xã Đo', thu_tu=0, chinh=True),
          M.MapSet(dia_ban_id=db.id, ma='bac_do', ten='Bắc Đo', mau='#c62828', xa_cu='Bắc Đo', thu_tu=1)]
    p.add_all(bo)
    p.flush()
    for b, so_to in ((bo[0], SO_TO), (bo[1], SO_TO_CU)):
        for to in range(1, so_to + 1):
            tj = {'to': to, 'loi': 'thiếu ranh' if to == 7 and b is bo[1] else '', 'thua': [_thua(r, to, s) for s in range(1, THUA_MOI_TO + 1)]}
            sha, nd = BDT.pack_sheet(tj)
            p.add(M.MapSheet(bo_id=b.id, so_to=str(to), sha256=sha, noi_dung=nd, so_thua=THUA_MOI_TO))
    dong, qc = [], []
    for i, tdp in enumerate(('TDP Đông', 'TDP Tây')):
        for to in range(1 + i * 20, 21 + i * 20):
            for s in range(1, THUA_MOI_TO + 1):
                if (to * s) % 23 == 0:
                    continue
                ma = f'{to}_{s}'
                sheet = SHEET[(to + s) % len(SHEET)]
                dong.append({'dia_ban_id': db.id, 'tdp': tdp, 'thu_tu_tdp': i, 'phien': f'p_{i}', 'ma_to_thua': ma, 'gia_tri': {
                    'Mã tờ-thửa': ma, 'Số tờ bản đồ': str(to), 'Số thứ tự thửa đất': str(s), 'Tên chủ': '' if 'Chưa' in sheet else
                    f'{r.choice(HO)} {r.choice(DEM)} {r.choice(TEN)}', 'Thông tin chủ': '', 'Địa chỉ thửa đất chi tiết': f'Xóm {s % 9}',
                    'Diện tích': str(100 + s), 'Mã loại đất': 'ONT', 'Tên loại đất': 'Đất ở', 'Ghi chú': '', 'Sheet nguồn': sheet,
                    'Lý do rà soát': 'lệch diện tích' if s % 101 == 0 else ''}})
                if s % 15 == 0:
                    qc.append({'dia_ban_id': db.id, 'ma_to_thua': ma, 'gia_tri': {'TDP': tdp, 'Phiên': f'p_{i}', 'Sheet': sheet,
                               'Tên chủ': f'{r.choice(HO)} Quy {r.choice(TEN)}', 'Thời điểm': '2026-11-20 10:00:00'}})
    for dau in range(0, len(dong), 2000):
        p.execute(insert(M.ParcelClassification), dong[dau:dau + 2000])
    p.execute(insert(M.ParcelOwnerAssignment), qc)
    p.add_all([M.Hamlet(dia_ban_id=db.id, ten='Đông', thu_tu=0, to_ban_do=[str(t) for t in range(1, 21)]),
               M.Hamlet(dia_ban_id=db.id, ten='Tây', thu_tu=1, to_ban_do=[str(t) for t in range(21, 41)])])
    p.flush()
    return db.id, _phien(p, admin), len(dong)


@pytest.fixture(scope='module')
def hai(engine_thu, url_thu, tmp_path_factory):
    if not _nhi_phan():
        pytest.skip('chưa dựng banin-may-chu')
    tm = tmp_path_factory.mktemp('do_ban_do')
    (tm / 'dist').mkdir()
    (tm / 'dist' / 'index.html').write_text('<html></html>', encoding='utf-8')
    ch = Config(db_url=url_thu, web_dist=str(tm / 'dist'), old_web_dist=str(tm / 'dist'))
    ten = http_that.kiem_csdl_thu(url_thu)
    http_that.don_bang(engine_thu, ten)
    cum = http_that.CumMayChu(tm)
    cua = None
    try:
        with sessionmaker(bind=engine_thu).begin() as p:
            db_id, ai, so_dong = _gieo(p)
        cong = cum.cong(ch)
        cua = Cua(cong, http_that.bien_may_chu(ch, tm), tm / 'cua.log')
        dau = {**so_cua.CUNG_HOST, **_h(ai)}
        with httpx.Client(base_url=f'http://127.0.0.1:{cong}', headers=dau, timeout=600, limits=httpx.Limits(max_keepalive_connections=20, keepalive_expiry=1.0)) as py, \
                httpx.Client(base_url=cua.goc, headers=dau, timeout=600, limits=httpx.Limits(max_keepalive_connections=20, keepalive_expiry=1.0)) as rs:
            def sua(i):                                     # sửa quy chủ một thửa trên máy chủ (như thẻ thửa): mốc dữ liệu ghép đổi
                with sessionmaker(bind=engine_thu).begin() as p:
                    p.execute(delete(M.OwnerAssignmentEdit).where(M.OwnerAssignmentEdit.dia_ban_id == db_id))
                    p.add(M.OwnerAssignmentEdit(dia_ban_id=db_id, ma_to_thua='5_15', phien_ban=i, gia_tri={
                        'TDP': 'TDP Đông', 'Phiên': 'p_0', 'Sheet': 'Đất khác', 'Tên chủ': f'Sửa Lần {i}', 'luc': {'Tên chủ': f'2026-11-23 0{i}:00:00'}}))
            yield db_id, py, rs, so_dong, sua, cua.tt.pid
    finally:
        if cua:
            cua.dong()
        cum.dong()
        http_that.don_bang(engine_thu, ten)


def _tuyen(db_id):
    g = f'/api/v1/dia-ban/{db_id}'
    lo = [','.join(str(t) for t in range(a, min(a + 20, SO_TO + 1))) for a in range(1, SO_TO + 1, 20)]
    lo_hc = [','.join(str(t) for t in range(a, a + 20)) for a in (1, 21, 101)]
    return [('tổng quan', [f'{g}/ban-do/tong-quan']), ('một tờ', [f'{g}/ban-do/to?so_to=12']),
            ('một tờ + so sánh 2 cấp', [f'{g}/ban-do/to?so_to=105&cach=hai_cap']),
            ('mọi tờ (lô 20)', [f'{g}/ban-do/nhieu-to?so_to={x}' for x in lo]),
            ('mọi tờ 2 cấp', [f'{g}/ban-do/nhieu-to?cach=hai_cap&so_to={x}' for x in lo_hc]),
            ('cần quy chủ', [f'{g}/ban-do/can-quy-chu']), ('tìm theo tên', [f'{g}/ban-do/tim-chu?q=nguyen%20van']),
            ('thẻ thửa', [f'{g}/ban-do/thua?so_to=12&ma=12_30']), ('điện thoại: tờ', [f'{g}/ban-do/dien-thoai/to?so_to=1,2,3']),
            ('tiến độ', [f'{g}/tien-do'])]


def _do(kh, ds, lan):
    """→ (lần đầu, trung vị các lần sau) tính bằng ms; mỗi lần gọi hết các đường dẫn của mục."""
    t = []
    for _ in range(lan + 1):
        a = time.perf_counter()
        for d in ds:
            kh.get(d).raise_for_status()
        t.append((time.perf_counter() - a) * 1000)
    return t[0], statistics.median(t[1:])


def _bo_nho(pid, luc):
    """Bộ nhớ đang dùng / đỉnh của tiến trình cửa (Windows)."""
    if os.name == 'nt':
        lenh = f'$p = Get-Process -Id {pid}; "$($p.WorkingSet64) $($p.PeakWorkingSet64)"'
        hien, dinh = (int(x) / 2**20 for x in subprocess.run(['powershell', '-NoProfile', '-Command', lenh], capture_output=True,
                                                            text=True).stdout.split())
        print(f'bộ nhớ cửa {luc}: đang dùng {hien:.0f} MB, đỉnh {dinh:.0f} MB')


def test_do(hai):
    db_id, py, rs, so_dong, sua, pid = hai
    lan = int(os.environ.get('BANIN_DO_LAN') or 5)
    print(f'\n{SO_TO} + {SO_TO_CU} tờ × {THUA_MOI_TO} thửa, Bước 1 {so_dong} dòng; mỗi ô: lần đầu / trung vị {lan} lần sau (ms)')
    lech = []
    chi = os.environ.get('BANIN_DO_CHI')                    # chỉ đo các mục có chữ này (phân cách dấu phẩy)
    for ten, ds in _tuyen(db_id):
        if chi and not any(c in ten for c in chi.split(',')):
            continue
        t_py, t_rs = _do(py, ds, lan), _do(rs, ds, lan)
        for d in ds:
            a, b = py.get(d), rs.get(d)
            if b.headers.get('x-banin-cua') != 'rust':
                lech.append(f'{ten}: Python trả lời')
            elif kq := so_cua.so(a, b):
                lech.append(f'{ten}: {kq[:3]}')
            elif ten != 'tiến độ' and a.content != b.content:
                lech.append(f'{ten}: khác byte')
        print(f'{ten:24} Python {"%7.0f / %7.0f" % t_py}   Rust {"%7.0f / %7.0f" % t_rs}')
    # sửa quy chủ một thửa rồi nạp lại mọi tờ (lô 20) — mỗi lần sửa cả hai bản đều phải tính lại phần đổi
    ds = dict(_tuyen(db_id))['mọi tờ (lô 20)']
    t = {'py': [], 'rs': []}
    for i in range(1, lan + 1):
        sua(i)
        tl = {}
        for ten, kh in (('py', py), ('rs', rs)):
            a = time.perf_counter()
            tl[ten] = [kh.get(d).content for d in ds]
            t[ten].append((time.perf_counter() - a) * 1000)
        lech += [f'sau lần sửa {i}: khác byte'] if tl['py'] != tl['rs'] else []
    print(f'{"sửa 1 thửa → mọi tờ":24} Python {statistics.median(t["py"]):17.0f}   Rust {statistics.median(t["rs"]):17.0f}')
    print('\n'.join(lech) or 'mọi tuyến trùng')
    # 20 người cùng mở trang ngay sau một lần sửa quy chủ (mốc đổi, mọi bản nhớ dữ liệu ghép hết hạn): mỗi người tổng quan + mọi tờ + Cần
    # quy chủ + tìm theo tên; mỗi bản một lượt, đo thời gian cả lượt và bộ nhớ đỉnh của tiến trình cửa
    _bo_nho(pid, 'trước 20 người')
    nguoi = int(os.environ.get('BANIN_DO_NGUOI') or 20)
    mot = [d for ten, ds in _tuyen(db_id) if ten in ('tổng quan', 'mọi tờ (lô 20)', 'cần quy chủ', 'tìm theo tên') for d in ds]
    for ten, kh in (('Python', py), ('Rust', rs)):
        sua(lan + 2 + (ten == 'Rust'))
        a = time.perf_counter()
        with ThreadPoolExecutor(nguoi) as tp:
            ma = list(tp.map(lambda _: [kh.get(d).status_code for d in mot], range(nguoi)))
        assert all(m == 200 for x in ma for m in x)
        print(f'{nguoi} người cùng lúc sau khi sửa ({ten}): {(time.perf_counter() - a) * 1000:.0f} ms')
    _bo_nho(pid, 'sau 20 người')
