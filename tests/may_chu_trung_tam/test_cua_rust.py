"""Cửa Rust (rust/crates/may_chu, banin-may-chu) trả lời trùng máy chủ Python ở các tuyến đã chuyển (so_cua.py), ghi CSDL đúng như Python
khi xác thực, công tắc và đường lùi về Python. Hai máy chủ thật ở tiến trình riêng trên CSDL thử, dữ liệu giả commit thật rồi xóa. Bỏ qua khi
máy chưa dựng nhị phân (`cargo build` trong rust/). Cả bộ test chạy sau cửa: BANIN_THU_LENH (docs/may-chu-trung-tam.md mục 7)."""

import json
import os
import re
import secrets
import subprocess
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import httpx
import pytest
from sqlalchemy import func, insert, select, text, update
from sqlalchemy.orm import sessionmaker

from trung_tam import ban_do as BDT
from trung_tam import mo_hinh as M
from trung_tam import xac_thuc
from trung_tam.cau_hinh import CauHinh

from . import http_that, so_cua

GOC = Path(__file__).resolve().parents[2]
TEN = 'banin-may-chu' + ('.exe' if os.name == 'nt' else '')
NGUON_APP, NGUON_LA = 'http://tauri.localhost', 'https://la.example'


def _nhi_phan():
    ung = [os.environ.get('BANIN_MAY_CHU_RUST')]
    for goc in (os.environ.get('CARGO_TARGET_DIR'), GOC / 'rust' / 'target'):
        ung += [Path(goc) / k / TEN for k in ('release', 'debug')] if goc else []
    return next((str(u) for u in ung if u and os.path.isfile(u)), None)


class Cua:
    """Một tiến trình banin-may-chu trước máy chủ Python ở cổng cong_py."""

    def __init__(self, cong_py, bien, nhat_ky):
        self.goc, self.nhat_ky = f'http://127.0.0.1:{(cong := http_that._cong_trong())}', nhat_ky
        with open(nhat_ky, 'ab') as f:
            self.tt = subprocess.Popen([_nhi_phan(), '--cong', str(cong), '--python', f'http://127.0.0.1:{cong_py}'], cwd=GOC, env=bien,
                                       stdin=subprocess.DEVNULL, stdout=f, stderr=subprocess.STDOUT)
        het = time.monotonic() + 20
        while True:
            try:
                httpx.get(f'{self.goc}/api/v1/web/ban')
                return
            except httpx.TransportError:
                if self.tt.poll() is not None or time.monotonic() > het:
                    raise RuntimeError(nhat_ky.read_text('utf-8', 'replace')[-2000:]) from None
                time.sleep(0.05)

    def dong(self):
        self.tt.kill()
        self.tt.wait()


class May:
    pass


@pytest.fixture(scope='module')
def may(engine_thu, url_thu, tmp_path_factory):
    """Máy chủ Python + cửa Rust trên cùng CSDL thử, dữ liệu giả đã commit."""
    if not _nhi_phan():
        pytest.skip('chưa dựng nhị phân banin-may-chu (cargo build trong rust/)')
    if http_that.bat():
        pytest.skip('chế độ HTTP thật dùng máy chủ khác')
    tm = tmp_path_factory.mktemp('cua_rust')
    dist = tm / 'dist'
    dist.mkdir()
    (dist / 'index.html').write_text('<html></html>', encoding='utf-8')
    (dist / 'dau_nguon.txt').write_text('abc123DEF456789', encoding='utf-8')
    m = May()
    m.tm = tm
    m.cau_hinh = CauHinh(db_url=url_thu, ban_toi_thieu=100, google_web_client_id=' thu-web ', web_dist=str(dist), web_dist_cu=str(dist))
    m.bien = http_that.bien_may_chu(m.cau_hinh, tm)
    cum = http_that.CumMayChu(tm)
    m.ds_cua = []

    def bat_cua(**bien):
        c = Cua(m.cong_py, {**m.bien, **bien}, tm / f'cua_{len(m.ds_cua)}.log')
        m.ds_cua.append(c)
        return c
    m.bat_cua = bat_cua
    ten = http_that.kiem_csdl_thu(url_thu)
    http_that.don_bang(engine_thu, ten)
    m.nha_may = sessionmaker(bind=engine_thu, expire_on_commit=False)
    try:
        with m.nha_may.begin() as p:
            m.nguoi = _du_lieu(p)
        m.cong_py = cum.cong(m.cau_hinh)
        m.py = httpx.Client(base_url=f'http://127.0.0.1:{m.cong_py}', headers=so_cua.CUNG_HOST, timeout=60)
        m.cua = bat_cua()
        m.rs = httpx.Client(base_url=m.cua.goc, headers=so_cua.CUNG_HOST, timeout=60)
        yield m
        m.py.close()
        m.rs.close()
    finally:
        for c in m.ds_cua:
            c.dong()
        cum.dong()
        http_that.don_bang(engine_thu, ten)


def _phien(p, nd, loai='windows', **kw):
    """Thiết bị + phiên đăng nhập → {chuoi, thiet_bi, phien}."""
    chuoi = secrets.token_urlsafe(24)
    tb = M.ThietBi(nguoi_dung_id=nd.id, ten=f'Máy {loai}', loai=loai)
    p.add(tb)
    p.flush()
    pdn = M.PhienDangNhap(thiet_bi_id=tb.id, bam=xac_thuc.bam(chuoi), **{'het_han_luc': func.now() + timedelta(days=3), **kw})
    p.add(pdn)
    p.flush()
    return {'chuoi': chuoi, 'tb': tb.id, 'pdn': pdn.id, 'nd': nd.id}


def _du_lieu(p):
    def them(x):
        p.add(x)
        p.flush()
        return x
    admin = them(M.NguoiDung(email='admin@gmail.com', vai='admin', ho_ten='Quản Trị "Ấ"'))
    nv = them(M.NguoiDung(email='nv@gmail.com'))
    khoa = them(M.NguoiDung(email='khoa@gmail.com', khoa=True))
    db = [them(M.DiaBan(ma=ma, ten_tinh='Bắc Ninh', ten_xa=xa, ma_xa=mx, cau_hinh=ch, **kw)) for ma, xa, mx, ch, kw in (
        ('bac_ninh/cam_ly', 'Cẩm Lý', '07519', {}, {}),                                          # cấp theo bảng có sẵn của chương trình
        ('bac_ninh/x_a', 'Xã A', None, {'dia_chi_2_cap': None}, {}),                             # cấp tỉnh theo xã cùng tỉnh
        ('bac_giang/b', 'B', None, {'dia_chi_2_cap': {'xa_moi': 'Phường  B', 'tinh_moi': None}}, {}),    # dấu rời; cấp tỉnh theo bảng tỉnh
        ('ha_noi/c', 'C', None, {'dia_chi_2_cap': {'xa_moi': 'đặc khu C', 'tinh_moi': 'tỉnh Hà Nội'}, 'khac': 1}, {}),
        ('hue/d', 'D', None, {}, {}),
        ('hue/da_cat', 'Cất', None, {'dia_chi_2_cap': {'tinh_moi': 'Thành phố Huế'}}, {'cat_luc': func.now()}),
        ('khac/e', 'E', None, {'dia_chi_2_cap': ['lạ']}, {}))]
    p.add_all([M.Tinh(ma='bac_giang', ten='Bắc Giang', cap='Tỉnh'), M.Tinh(ma='khac', ten='Khác', cap='')])
    p.add_all([M.QuyenDiaBan(nguoi_dung_id=nv.id, dia_ban_id=db[i].id, vai=v) for i, v in ((0, 'xem'), (4, 'sua'), (5, 'sua'))])
    p.add_all([M.Thon(dia_ban_id=db[0].id, ten='Zeta', thu_tu=1, to_ban_do=['12', '3'], thon_cu={'Zulu': ['9'], '10': ['1'], '2': [], 'Anh "x"': ['5']}),
               M.Thon(dia_ban_id=db[0].id, ten='Alpha', thu_tu=0), M.Thon(dia_ban_id=db[0].id, ten='Ấp', thu_tu=0)])
    po = [them(M.PhienOcr(dia_ban_id=db[0].id, ma=ma, manifest=mf)) for ma, mf in (
        ('ddk_an_duc', {'don_vi': ' An  Đức. '}), ('ocr_x', None), ('ocr_y', {}), ('ocr_z', {'don_vi': 'A/B:C'}), ('ocr_so', {'don_vi': 5}),
        ('ocr_rong', {'don_vi': ' . '}))]
    for i, (bang, tt) in enumerate([('zz.xlsx', 'Đã kiểm'), ('ra_soat.xlsx', 'Chưa kiểm'), ('ra_soat.xlsx', 'Loại bỏ'), ('Ấ.xlsx', 'Đã kiểm'),
                                    ('ra_soat.xlsx', 'Đã kiểm')]):
        p.add(M.RaSoatDong(phien_ocr_id=po[0].id, bang=bang, ma_dong=f'm#{i}', ma_ho_so='m', trang_thai=tt))
    tho = _phien(p, admin, 'tho')
    luc = datetime(2026, 1, 2, 3, 4, 5, tzinfo=timezone.utc)
    nang = {'ke_hoach': [1], 'ket_qua': {'a': None}, 'giay': 1.50, 'lon': 12345678901234567890123, 'nho': 1e-7, 'tron': 100.0, 'e': 1e20}
    ds_viec = [
        dict(loai='ocr', trang_thai='cho'),
        dict(loai='ocr', trang_thai='dang_lam', han_thue=luc, so_lan_nhan=2, thiet_bi_nhan_id=tho['tb'], bat_dau_luc=luc, tien_do=40, thong_bao='Đang\n"làm"'),
        dict(loai='ocr', trang_thai='dang_lam', han_thue=datetime(2090, 1, 1, tzinfo=timezone.utc)),
        dict(loai='doi_ten', trang_thai='xong', ket_qua=nang, xong_luc=luc + timedelta(microseconds=120000), phien_ocr_id=po[0].id, nguoi_tao_id=nv.id),
        dict(loai='doi_ten', trang_thai='xong', ket_qua={'thu_tu': 1, 'nhat_ky_doi_ten': [], 'rut_gon': 'cũ', 'chữ': '\x01 / \\ 😀'}),
        dict(loai='x', trang_thai='loi', ket_qua=['ke_hoach'], loi='Lỗi "ấ"', khoa_trung='k', khong_truoc=luc),
        dict(loai='x', trang_thai='huy', ket_qua={}, tham_so={'a': [1, 2.0, None, True, {'b': 'đ'}], 'z': 0, 'b': -0.0}),
    ]
    for v in ds_viec:
        them(M.Viec(dia_ban_id=db[0].id, **v))
    them(M.Viec(dia_ban_id=db[1].id, loai='xa_khac'))
    p.add_all([M.NhatKy(luc=luc + timedelta(seconds=i, microseconds=i * 500000), hanh_dong='sua', doi_tuong=dt, doi_tuong_id=di, nguoi_dung_id=ng,
                        dia_ban_id=d, truoc=t, sau=s) for i, (dt, di, ng, d, t, s) in enumerate((
                            ('viec', '1', admin.id, db[0].id, None, {'a': 1.10}), ('đơn ký', None, None, None, {'x': 'Ấ'}, None), ('', '', nv.id, db[1].id, [], 'chữ'),
                            ('ra_soat_dong', '77', nv.id, db[0].id, {'ma_dong': 'HS1#1 vấi', 'C': 'a%_'}, {'C': 'b'}), ('don_dkdd', '78', nv.id, db[0].id, None, {'ma': '50%_x'})))])
    for i, (bc, so) in enumerate((('dot/a/báo cáo.xlsx', None), ('dot/a/báo cáo.xlsx', 3), ('dot/b.xlsx', 0))):
        p.add(M.BanGiao(dia_ban_id=db[0].id, bao_cao=bc, ma_ho_so=f'M {i}', khoa_ma=f'm{i}', ngay=date(2026, 11, 3), so_dong=so, nguoi_dung_id=nv.id if i else None,
                        tao_luc=luc + timedelta(hours=20, microseconds=999999)))
    _ban_do(p, db, admin, nv)
    return {'admin': _phien(p, admin), 'nv': _phien(p, nv), 'web': _phien(p, nv, 'web'), 'tho': tho, 'khoa': _phien(p, khoa),
            'het_han': _phien(p, nv, het_han_luc=func.now() - timedelta(seconds=1)), 'dang_xuat': _phien(p, nv, ket_thuc_luc=func.now()),
            'thu_hoi': _thu_hoi(p, _phien(p, nv))}


def _thua_gia(so, x0, **kw):
    """Một thửa của tờ JSON gọn (BDT.COT_THUA) — tọa độ có số thực in dài, số nguyên; giá trị ... = bỏ khóa đó."""
    vn = [[x0, 0], [x0 + 10, 0.5], [x0 + 10, 10], [x0, 10]]
    w = [[106.1 + x0 / 1e4, 21.200000000000003], [106.1 + (x0 + 10) / 1e4, 21.2], [106.10000000000001 + x0 / 1e4, 21.3]]
    t = {'so_thua': so, 'so_khac': [], 'ma_loai_dat': 'ODT', 'dien_tich': 100.0, 'dien_tich_tinh': 99.95, 'chu': 'Chủ Vẽ', 'dia_chi': '',
         'ghi_chu': '', 'canh_bao': '', 'vn2000': vn, 'wgs84': w, 'tam': [106.1 + (x0 + 5) / 1e4, 21.25]}
    t.update(kw)
    return {k: v for k, v in t.items() if v is not ...}


def _ban_do(p, db, admin, nv):
    """Bản đồ giả: db[0] (bảng quy đổi của chương trình — Cẩm Lý, Vũ Xá +129, Đan Hội +176) bốn bộ đang dùng + một bộ đã bỏ, Bước 1 hai
    TDP + phiên chưa gắn TDP, quy chủ máy quản trị / sửa trên máy chủ / thửa ngoài danh sách; db[1] không có bộ nào; db[4] một bộ, không
    Bước 1."""
    bo = {}
    for i, (ma, ten, mau, xa_cu, chinh, bo_luc) in enumerate((
            ('cam_ly', 'Cẩm Lý', '#e53935', None, True, None), ('vu_xa', 'Vũ Xá', '#1e88e5', 'Vũ Xá', False, None),
            ('dan_hoi_nn', 'Đan hội-NN', '#43a047', None, False, None), ('sau_qh', 'Sau quy hoạch', '#fb8c00', '', False, None),
            ('bo_cu', 'Bộ cũ', '#000000', None, True, func.now()))):
        bo[ma] = M.BoBanDo(dia_ban_id=db[0].id, ma=ma, ten=ten, mau=mau, xa_cu=xa_cu, thu_tu=i, chinh=chinh, bo_luc=bo_luc)
    bo['d'] = M.BoBanDo(dia_ban_id=db[4].id, ma='d', ten='D "một"', mau='#111111', thu_tu=0)
    p.add_all(bo.values())
    p.flush()
    to = {
        ('cam_ly', '1'): [_thua_gia(1, 0, chu=''), _thua_gia(2, 20, dien_tich=120, so_khac=[7, 8.5]), _thua_gia(3, 40, wgs84=[]),
                          _thua_gia(None, 60, canh_bao='không số'), _thua_gia('5a', 80, dien_tich=None, dien_tich_tinh=None), _thua_gia(7, 100),
                          _thua_gia(8, 120, vn2000=...)],
        ('cam_ly', '2'): [_thua_gia(1, 0), _thua_gia(9, 20, chu='Ngô "Ấ"\n')],
        ('cam_ly', '10'): [],
        ('vu_xa', '1'): [_thua_gia(1, 0), _thua_gia(2, 25)],
        ('vu_xa', '2'): [_thua_gia(4, 0)],
        ('dan_hoi_nn', '1'): [_thua_gia(1, 0, ma_loai_dat='CLN')],
        ('dan_hoi_nn', 'A1'): [_thua_gia(1, 0)],
        ('sau_qh', '1'): [_thua_gia(1, 0, ma_loai_dat='CLN', chu='Khác'), _thua_gia(12, 21, dien_tich_tinh=150.5), _thua_gia(13, 300)],
        ('sau_qh', '10'): [_thua_gia(1, 0)],
        ('bo_cu', '1'): [_thua_gia(1, 0)],
        ('d', '3'): [_thua_gia(1, 0, dien_tich=1e20)],
    }
    for (ma, so), thua in to.items():
        tj = {'to': int(so) if so.isdigit() else so, 'loi': 'thiếu ranh tờ' if (ma, so) == ('vu_xa', '2') else '', 'thua': thua}
        sha, nd = BDT.dong_goi_to(tj)
        p.add(M.ToBanDo(bo_id=bo[ma].id, so_to=so, sha256=sha, noi_dung=nd, so_thua=len(thua)))

    def b1(ma, sheet, chu='', **kw):
        to_, thua = ma.split('_')
        return {'Mã tờ-thửa': ma, 'Số tờ bản đồ': to_, 'Số thứ tự thửa đất': thua, 'Tên chủ': chu, 'Thông tin chủ': kw.pop('tt', ''),
                'Địa chỉ thửa đất chi tiết': 'Xóm 1', 'Diện tích': '100', 'Mã loại đất': 'ONT', 'Tên loại đất': 'Đất ở', 'Ghi chú': '',
                'Sheet nguồn': sheet, 'Lý do rà soát': kw.pop('ly_do', ''), **kw}
    dong = [('TDP Một', 0, 'p1', b1('1_1', 'Đất ở - Có chủ', 'Nguyễn Văn Một')), ('TDP Một', 0, 'p1', b1('1_2', 'Đất ở - Chưa có chủ')),
            ('TDP Một', 0, 'p1', b1('1_7', 'Đất khác', 'Đồng Bảy', tt='ông Bảy')), ('TDP Một', 0, 'p1', b1('130_1', 'NN - Chưa có chủ')),
            ('TDP Hai', 1, 'p2', b1('1_2', 'NN - Có chủ', 'Trần Thị Hai')), ('TDP Hai', 1, 'p2', b1('2_1', 'Đất UBND', 'UBND xã')),
            ('TDP Hai', 1, 'p2', b1('2_9', 'Đất ở - Có chủ', 'Lê Chín', ly_do='lệch diện tích')), ('TDP Hai', 1, 'p2', b1('177_1', 'Đất khác')),
            ('', 2, 'p0', b1('10_1', 'NN - Chưa có chủ'))]
    p.execute(insert(M.PhanLoaiThua), [{'dia_ban_id': db[0].id, 'tdp': t, 'thu_tu_tdp': i, 'phien': ph, 'ma_to_thua': g['Mã tờ-thửa'],
                                        'gia_tri': g} for t, i, ph, g in dong])
    p.execute(insert(M.QuyChuThua), [{'dia_ban_id': db[0].id, 'ma_to_thua': m, 'gia_tri': g} for m, g in (
        ('1_2', {'TDP': 'TDP Một', 'Phiên': 'p1', 'Sheet': 'Đất ở - Chưa có chủ', 'Tên chủ': 'Quy Chủ Hai', 'Thời điểm': '2026-11-20 10:00:00'}),
        ('130_1', {'TDP': 'TDP Một', 'Phiên': 'p1', 'Tên chủ': 'Vũ Một', 'Ghi chú': 'ghi', 'luc': {'Tên chủ': '2026-11-21 08:00:00'}}),
        ('1_8', {'TDP': '', 'Phiên': '', 'Sheet': BDT.NGOAI_DS, 'Tên chủ': 'Ngoài Tám', 'Thời điểm': '2026-11-19 09:00:00'}))])
    p.add_all([M.QuyChuSua(dia_ban_id=db[0].id, ma_to_thua='1_2', nguoi_dung_id=admin.id, phien_ban=3,
                           gia_tri={'TDP': 'TDP Một', 'Phiên': 'p1', 'Sheet': 'Đất ở - Chưa có chủ', 'Ghi chú': 'sửa web',
                                    'luc': {'Ghi chú': '2026-11-22 07:00:00'}}),
               M.QuyChuSua(dia_ban_id=db[0].id, ma_to_thua='1_7', nguoi_dung_id=nv.id,
                           gia_tri={'TDP': 'TDP Một', 'Phiên': 'p1', 'Tên chủ': 'Cũ hơn', 'luc': {'Tên chủ': '2020-01-01 00:00:00'}}),
               M.QuyChuSua(dia_ban_id=db[0].id, ma_to_thua='1_8', nguoi_dung_id=nv.id,
                           gia_tri={'Sheet': BDT.NGOAI_DS, 'Ghi chú': 'ngoài', 'luc': {'Ghi chú': '2026-11-22 08:00:00'}})])


def _thu_hoi(p, x):
    p.execute(update(M.ThietBi).where(M.ThietBi.id == x['tb']).values(thu_hoi_luc=func.now()))
    return x


def _h(x):
    return {'Authorization': f'Bearer {x["chuoi"]}'}


def _id(m, mo_hinh):
    with m.nha_may() as p:
        return list(p.execute(select(mo_hinh.id).order_by(mo_hinh.id)).scalars())


def _hai(m, duong, dau):
    """Gọi Python rồi Rust → (trả lời Rust, chỗ lệch)."""
    a = m.py.get(duong, headers=dau)
    b = m.rs.get(duong, headers=dau)
    return b, so_cua.so(a, b)


# ------------------------------------------------------------------------------------------------------------ trả lời trùng
def test_moi_tuyen_trung_ban_python_voi_moi_nguoi(may):
    db, viec = _id(may, M.DiaBan), _id(may, M.Viec)
    lech, cua = [], {}
    for ten in ('admin', 'nv', 'web', 'tho', 'khoa', 'het_han', 'dang_xuat', 'thu_hoi'):
        for d in so_cua.cac_tuyen(db if ten in ('admin', 'nv') else db[:1], viec if ten in ('admin', 'nv') else viec[:1]):
            b, kq = _hai(may, d, _h(may.nguoi[ten]))
            lech += [(ten, d, kq)] if kq else []
            if b.headers.get('x-banin-cua') == 'rust':
                cua.setdefault(re.sub(r'/\d+', '/{id}', d.partition('?')[0]), set()).add(b.status_code)
    assert not lech, ' ; '.join(map(str, lech[:20]))
    # mọi tuyến trong bảng của cửa thật sự do bản Rust trả lời (200) ít nhất một lần
    bang = set(re.findall(r'tuyen!\("([^"]+)"', (GOC / 'rust/crates/may_chu/src/tuyen/mod.rs').read_text('utf-8')))
    assert {d for d, ma in cua.items() if 200 in ma} == bang
    # dữ liệu bản đồ đổi (sửa quy chủ trên máy chủ, đẩy lại Bước 1 của một TDP, bộ chính khác): nhớ đệm của hai bản không trả bản cũ
    ban_do = [d for d in so_cua.cac_tuyen_ban_do(db[:1])]
    with may.nha_may.begin() as p:
        p.execute(update(M.QuyChuSua).where(M.QuyChuSua.ma_to_thua == '1_2').values(
            phien_ban=M.QuyChuSua.phien_ban + 1, gia_tri={'TDP': 'TDP Một', 'Phiên': 'p1', 'Sheet': 'Đất ở - Chưa có chủ', 'Tên chủ': 'Đổi Tên',
                                                         'luc': {'Tên chủ': '2026-11-23 07:00:00'}}))
    lech = [d for d in ban_do if _hai(may, d, _h(may.nguoi['admin']))[1]]
    with may.nha_may.begin() as p:
        cu = p.execute(select(M.PhanLoaiThua).where(M.PhanLoaiThua.ma_to_thua == '2_1')).scalar_one()
        p.execute(insert(M.PhanLoaiThua).values(dia_ban_id=cu.dia_ban_id, tdp=cu.tdp, thu_tu_tdp=cu.thu_tu_tdp, phien='p2b', ma_to_thua='2_5',
                                                gia_tri={**cu.gia_tri, 'Mã tờ-thửa': '2_5', 'Tên chủ': 'Thửa Mới'}))
        p.delete(cu)
        p.execute(update(M.BoBanDo).where(M.BoBanDo.ma.in_(('cam_ly', 'sau_qh'))).values(chinh=M.BoBanDo.ma == 'sau_qh'))
    lech += [d for d in ban_do if _hai(may, d, _h(may.nguoi['admin']))[1]]
    assert not lech, lech[:10]


def test_phien_ocr_don_vi_la_thi_nhuong_python(may):
    """Manifest có đơn vị không phải chữ: bản Rust không đoán."""
    b, kq = _hai(may, f'/api/v1/dia-ban/{_id(may, M.DiaBan)[0]}/phien-ocr', _h(may.nguoi['admin']))
    assert kq == [] and b.status_code == 200 and 'x-banin-cua' not in b.headers
    with may.nha_may.begin() as p:
        p.execute(update(M.PhienOcr).where(M.PhienOcr.ma == 'ocr_so').values(manifest={'don_vi': 'Số'}))
    b, kq = _hai(may, f'/api/v1/dia-ban/{_id(may, M.DiaBan)[0]}/phien-ocr', _h(may.nguoi['admin']))
    assert kq == [] and b.headers['x-banin-cua'] == 'rust'
    assert [b['ten'] for b in b.json()[-1]['bang']] == ['ra_soat.xlsx', 'zz.xlsx', 'Ấ.xlsx']


@pytest.mark.parametrize('dau', [
    {}, {'Authorization': ''}, {'Authorization': 'Bearer'}, {'Authorization': 'Bearer sai'}, {'Authorization': 'Basic x'},
    {'Origin': NGUON_APP}, {'Origin': NGUON_LA}, {'X-BaNin-Ban': '99'}, {'X-BaNin-Ban': 'x'}, {'X-BaNin-Ban': ''},
], ids=str)
def test_chua_dang_nhap_va_header(may, dau):
    for d in ('/api/v1/toi', '/api/v1/web/ban', f'/api/v1/dia-ban/{_id(may, M.DiaBan)[0]}/viec'):
        b, kq = _hai(may, d, dau)
        assert kq == [] and b.headers['x-banin-cua'] == 'rust', d


@pytest.mark.parametrize('dau', [{'X-BaNin-Ban': '99'}, {'X-BaNin-Ban': '100'}, {'X-BaNin-Ban': '99999999999'}, {'Origin': NGUON_APP},
                                 {'Origin': NGUON_LA}, {'Authorization': 'bearer   {chuoi}'}, {'X-BaNin-Ban': '²'.encode('latin-1')}], ids=str)
def test_da_dang_nhap_va_header(may, dau):
    chuoi = may.nguoi['admin']['chuoi']
    dau = {**_h(may.nguoi['admin']), **{k: v.format(chuoi=chuoi) if isinstance(v, str) else v for k, v in dau.items()}}
    for d in ('/api/v1/toi', '/api/v1/dia-ban', '/api/v1/viec/999999999'):
        _, kq = _hai(may, d, dau)
        assert kq == [], d


def test_phuong_thuc_khac_van_la_python(may):
    dau = _h(may.nguoi['admin'])
    for pt in ('HEAD', 'POST', 'PUT', 'DELETE', 'OPTIONS'):
        for d in ('/api/v1/toi', '/api/v1/web/ban'):
            a, b = may.py.request(pt, d, headers=dau), may.rs.request(pt, d, headers=dau)
            assert so_cua.so(a, b) == [] and 'x-banin-cua' not in b.headers, (pt, d)
    truoc = {'Origin': NGUON_APP, 'Access-Control-Request-Method': 'GET', 'Access-Control-Request-Headers': 'authorization'}
    a, b = may.py.options('/api/v1/toi', headers=truoc), may.rs.options('/api/v1/toi', headers=truoc)
    assert a.status_code == 200 and so_cua.so(a, b) == []


def test_ma_ban_web_theo_tep_dang_phuc_vu(may):
    dau = Path(may.cau_hinh.web_dist) / 'dau_nguon.txt'
    cu = dau.read_bytes()
    try:
        assert may.rs.get('/api/v1/web/ban').json() == {'ban_web': 'abc123DEF456'}
        for nd in (b'zzz111\r\n', b'co dau cach', b''):
            dau.write_bytes(nd)
            os.utime(dau, ns=(time.time_ns(), time.time_ns()))
            b, kq = _hai(may, '/api/v1/web/ban', {})
            assert kq == [] and b.headers['x-banin-ban-web'] == b.json()['ban_web']
        dau.unlink()
        assert _hai(may, '/api/v1/web/ban', {})[1] == []
    finally:
        dau.write_bytes(cu)


# ------------------------------------------------------------------------------------------------------------ ghi khi xác thực
def _dat(m, x, dung_cuoi, het_han):
    with m.nha_may.begin() as p:
        p.execute(text('UPDATE thiet_bi SET dung_cuoi_luc = now() - make_interval(secs => :s), ban_app = 1 WHERE id = :i'), {'s': dung_cuoi, 'i': x['tb']})
        p.execute(text('UPDATE phien_dang_nhap SET het_han_luc = now() + make_interval(secs => :s) WHERE id = :i'), {'s': het_han, 'i': x['pdn']})


def _doc(m, x):
    """(giây từ lần dùng cuối, mã bản, giây còn lại của phiên) — làm tròn để so hai bản."""
    with m.nha_may() as p:
        r = p.execute(text("""SELECT extract(epoch FROM now() - t.dung_cuoi_luc), t.ban_app, extract(epoch FROM f.het_han_luc - now())
                                FROM thiet_bi t JOIN phien_dang_nhap f ON f.thiet_bi_id = t.id WHERE t.id = :i"""), {'i': x['tb']}).one()
    return round(float(r[0]) / 30), r[1], round(float(r[2]) / 30)


@pytest.mark.parametrize('ten, duong, dung_cuoi, het_han', [
    ('admin', '/api/v1/toi', 3600, 5000), ('admin', '/api/v1/toi', 240, 5000),          # app: ghi lần dùng cuối, không gia hạn
    ('web', '/api/v1/toi', 3600, 5000), ('web', '/api/v1/toi', 240, 5000),              # web: gia hạn cả khi chưa tới lượt ghi lần dùng cuối
    ('web', '/api/v1/toi', 3600, 168 * 3600 - 1800), ('web', '/api/v1/toi', 240, 168 * 3600 - 1800),    # hạn mới đẩy chưa tới một giờ: thôi
    ('tho', '/api/v1/toi', 3600, 5000), ('tho', '/api/v1/dia-ban', 3600, 5000),         # máy thợ: tuyến ngoài danh sách thì 403, không ghi
    ('khoa', '/api/v1/toi', 3600, 5000),                                                # người bị khóa: không ghi
    ('web', '/api/v1/viec/999999999', 3600, 5000), ('web', '/api/v1/quan-tri/nguoi-dung', 3600, 5000),    # 404, 403: hủy cả lệnh ghi
    ('web', '/api/v1/dia-ban/999999999/viec', 3600, 5000),
])
@pytest.mark.parametrize('dau', [{}, {'X-BaNin-Ban': '107'}], ids=['', 'co_ban'])
def test_ghi_csdl_khi_xac_thuc_trung_ban_python(may, ten, duong, dung_cuoi, het_han, dau):
    x = may.nguoi[ten]
    ra = []
    for kh in (may.py, may.rs):
        _dat(may, x, dung_cuoi, het_han)
        tl = kh.get(duong, headers={**_h(x), **dau})
        ra.append((tl.status_code, _doc(may, x)))
        if tl.status_code == 200:                    # trả lời mang giá trị SAU khi ghi
            assert tl.json()['thiet_bi']['ban_app'] == ra[-1][1][1]
    assert ra[0] == ra[1]
    _dat(may, x, 0, 5000)


# ------------------------------------------------------------------------------------------------------------ công tắc, đường lùi
def test_cong_tac_tung_tuyen_khong_phai_khoi_dong_lai(may):
    tep = may.tm / 'cua_tuyen.txt'
    cua = may.bat_cua(BANIN_CUA_TUYEN=str(tep))

    def ai(d):
        r = httpx.get(cua.goc + d, headers=_h(may.nguoi['admin']))
        assert r.status_code == 200
        return r.headers.get('x-banin-cua', 'python')

    def doi(nd, mong):
        tep.write_text(nd, encoding='utf-8')
        het = time.monotonic() + 5
        while (co := (ai('/api/v1/toi'), ai('/api/v1/dia-ban'))) != mong and time.monotonic() < het:
            time.sleep(0.1)
        assert co == mong
    assert (ai('/api/v1/toi'), ai('/api/v1/dia-ban')) == ('python', 'python')          # đặt file mà chưa có file: mọi tuyến về Python
    doi('# bật hết\n', ('rust', 'rust'))
    doi('GET /api/v1/toi\n', ('python', 'rust'))
    doi('*\nrust GET /api/v1/toi\n', ('rust', 'python'))
    doi('so *\n', ('python', 'python'))
    assert 'LỆCH' not in cua.nhat_ky.read_text('utf-8')


def test_che_do_so_ghi_cho_lech_khong_ghi_gia_tri(may):
    """Python và cửa trỏ vào bản dựng web khác nhau: lệch thật."""
    khac = may.tm / 'dist_khac'
    khac.mkdir(exist_ok=True)
    (khac / 'index.html').write_text('khác', encoding='utf-8')
    cua = may.bat_cua(BANIN_CUA_TAT='so *', TRUNG_TAM_WEB_DIST=str(khac))
    r = httpx.get(cua.goc + '/api/v1/web/ban')
    assert r.json() == may.py.get('/api/v1/web/ban').json() and 'x-banin-cua' not in r.headers
    het = time.monotonic() + 5
    while 'LỆCH GET /api/v1/web/ban: $.ban_web' not in (nk := cua.nhat_ky.read_text('utf-8')) and time.monotonic() < het:
        time.sleep(0.05)
    assert 'LỆCH GET /api/v1/web/ban: $.ban_web' in nk and r.json()['ban_web'] not in nk


def test_che_do_so_khong_ghi_csdl(may):
    cua = may.bat_cua(BANIN_CUA_TAT='so *')
    x = may.nguoi['web']
    _dat(may, x, 3600, 5000)
    assert httpx.get(cua.goc + '/api/v1/toi', headers=_h(x)).status_code == 200        # Python ghi như thường
    assert _doc(may, x)[0] == 0


def test_mat_csdl_thi_nhuong_python(may):
    """Cửa không nối được CSDL (sai mật khẩu / CSDL không có): mọi tuyến vẫn trả lời, do Python."""
    cua = may.bat_cua(TRUNG_TAM_DB_URL='postgresql+psycopg://khong:co@127.0.0.1:1/khong_co')
    r = httpx.get(cua.goc + '/api/v1/toi', headers=_h(may.nguoi['admin']), timeout=30)
    assert r.status_code == 200 and 'x-banin-cua' not in r.headers
    assert 'GET /api/v1/toi nhường Python' in cua.nhat_ky.read_text('utf-8')


def test_bang_dia_chi_2_cap_khop_config():
    """rust/crates/may_chu/src/tuyen/dia_ban.rs DIA_CHI_2_CAP chép từ scripts/config.py."""
    from trung_tam import ra_soat
    ra_soat.loi()
    import config
    rs = (GOC / 'rust/crates/may_chu/src/tuyen/dia_ban.rs').read_text('utf-8')
    hang = re.search(r'const DIA_CHI_2_CAP:[^=]*=\s*\[(.*?)\];', rs, re.S)[1]
    assert re.findall(r'\("([^"]+)", "([^"]+)", "([^"]+)"\)', hang) == [(m, c['xa_moi'], c['tinh_moi']) for m, c in config.DIA_CHI_2_CAP.items()]
    # ban_do.rs: QUY_DOI_TO, BAN_DO_BO_MAU chép từ config.py
    rs = (GOC / 'rust/crates/may_chu/src/tuyen/ban_do.rs').read_text('utf-8')
    assert json.loads(re.search(r'const QUY_DOI_TO: &str = r#"(.*?)"#;', rs)[1]) == config.QUY_DOI_TO
    assert re.findall(r'"(#[0-9a-f]{6})"', re.search(r'const BAN_DO_BO_MAU:[^=]*=\s*\[(.*?)\];', rs, re.S)[1]) == config.BAN_DO_BO_MAU
