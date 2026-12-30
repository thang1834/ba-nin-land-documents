"""Cửa Rust (rust/crates/may_chu, banin-may-chu) trả lời trùng máy chủ Python ở các tuyến đã chuyển (so_cua.py), ghi CSDL đúng như Python
khi xác thực, công tắc và đường lùi về Python. Hai máy chủ thật ở tiến trình riêng trên CSDL thử, dữ liệu giả commit thật rồi xóa. Bỏ qua khi
máy chưa dựng nhị phân (`cargo build` trong rust/). Cả bộ test chạy sau cửa: BANIN_THU_LENH (docs/may-chu-trung-tam.md mục 7)."""

import dataclasses
import hashlib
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
from sqlalchemy import delete, func, insert, select, text, update
from sqlalchemy.orm import sessionmaker

from trung_tam import ban_do as BDT
from trung_tam import mo_hinh as M
from trung_tam import xac_thuc
from trung_tam.cau_hinh import Config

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
        self.nhat_ky = nhat_ky
        # Như _May (http_that): cổng dò trống bị lấy mất trước khi cửa bind (WinError 10048 #1164) thì thử lại tối đa
        # 2 lần nữa với cổng mới, chỉ khi nhật ký của đúng lượt này ghi cổng bị chiếm; chết/quá hạn vì lý do khác ném nguyên.
        for luot in range(3):
            cong = http_that._cong_trong()
            self.goc = f'http://127.0.0.1:{cong}'
            dau_nhat_ky = nhat_ky.stat().st_size if nhat_ky.exists() else 0
            with open(nhat_ky, 'ab') as f:
                self.tt = subprocess.Popen([_nhi_phan(), '--cong', str(cong), '--python', f'http://127.0.0.1:{cong_py}'], cwd=GOC, env=bien,
                                           stdin=subprocess.DEVNULL, stdout=f, stderr=subprocess.STDOUT)
            het = time.monotonic() + 20
            while True:
                try:
                    http_that.goi('GET', f'{self.goc}/api/v1/web/ban')
                    return
                except httpx.TransportError:
                    if self.tt.poll() is not None or time.monotonic() > het:
                        break
                    time.sleep(0.05)
            chet_som = self.tt.poll() is not None
            self.dong()
            if chet_som and luot < 2 and http_that._cong_bi_chiem(nhat_ky.read_bytes()[dau_nhat_ky:].decode('utf-8', 'replace')):
                continue
            raise RuntimeError(nhat_ky.read_text('utf-8', 'replace')[-2000:]) from None

    def dong(self):
        http_that._dong_tien_trinh(self.tt)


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
    m.cau_hinh = Config(db_url=url_thu, min_app_version=100, google_web_client_id=' thu-web ', web_dist=str(dist), old_web_dist=str(dist),
                         file_store=str(tm / 'kho'))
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
            _bao_cao_ngay(p, tm / 'kho')
        m.cum = cum
        m.cong_py = cum.cong(m.cau_hinh)
        m.py = httpx.Client(base_url=f'http://127.0.0.1:{m.cong_py}', headers=so_cua.CUNG_HOST, timeout=60, limits=httpx.Limits(max_keepalive_connections=20, keepalive_expiry=1.0))
        m.cua = bat_cua()
        m.rs = httpx.Client(base_url=m.cua.goc, headers=so_cua.CUNG_HOST, timeout=60, limits=httpx.Limits(max_keepalive_connections=20, keepalive_expiry=1.0))
        yield m
        m.py.close()
        m.rs.close()
    finally:
        for c in m.ds_cua:
            c.dong()
        cum.dong()
        http_that.don_bang(engine_thu, ten)


def _bao_cao_ngay(p, kho):
    """Tab Báo cáo ngày (GET …/bao-cao-ngay/trang-thai, …/bao-cao): file dựng bằng scripts/bao_cao_ngay.py vào kho tệp + cây tệp — db0 có
    thôn và tóm tắt đọc được, db1 chưa khai thôn (thôn theo tên sheet), db4 file hỏng + tóm tắt của mẫu cũ."""
    import io

    import bao_cao_ngay as BCN
    dbs = p.execute(select(M.Locality).order_by(M.Locality.id)).scalars().all()

    def tep(d, duong, nd):
        s = hashlib.sha256(nd).hexdigest()
        f = kho / s[:2] / s[2:4] / s
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(nd)
        t = p.execute(select(M.FileRecord).where(M.FileRecord.sha256 == s)).scalar() or M.FileRecord(sha256=s, co=len(nd))
        p.add(t)
        p.flush()
        p.add(M.LocalityFile(dia_ban_id=d.id, duong=duong, tep_id=t.id))

    def xlsx(thon, ky):
        buf = io.BytesIO()
        BCN.create_template('Cẩm Lý', thon, 'Xã', ky).save(buf)
        return buf.getvalue()
    tom = {'phien_ban': 3, 'luc': '2026-11-20T10:05:09', 'may': 'chủ trung tâm', 'email': 'nv@gmail.com', 'ngay': '2026-11-20', 'tdp': {},
           'bo_qua': ['Ấp'], 'canh_bao': ['thôn "x" chưa có sheet'], 'tinh_lai': {'engine': 'libreoffice', 'loi': ['A!C7 = #REF!'], 'tong': {}}}
    tep(dbs[0], 'bao_cao_ngay/BAO_CAO_CONG_VIEC.xlsx', xlsx(['Alpha', 'Ấp', 'Zeta'], 'tháng 11'))
    tep(dbs[0], 'bao_cao_ngay/bao_cao_ngay.json', json.dumps(tom, ensure_ascii=False, indent=1).encode())
    tep(dbs[1], 'bao_cao_ngay/BAO_CAO_CONG_VIEC.xlsx', xlsx(['Một', 'TDP Hai'], ''))
    tep(dbs[4], 'bao_cao_ngay/BAO_CAO_CONG_VIEC.xlsx', b'khong phai zip')
    tep(dbs[4], 'bao_cao_ngay/bao_cao_ngay.json', json.dumps({**tom, 'phien_ban': 2}).encode())


def _phien(p, nd, loai='windows', **kw):
    """Thiết bị + phiên đăng nhập → {chuoi, thiet_bi, phien}."""
    chuoi = secrets.token_urlsafe(24)
    tb = M.Device(nguoi_dung_id=nd.id, ten=f'Máy {loai}', loai=loai)
    p.add(tb)
    p.flush()
    pdn = M.LoginSession(thiet_bi_id=tb.id, bam=xac_thuc.hash_token(chuoi), **{'het_han_luc': func.now() + timedelta(days=3), **kw})
    p.add(pdn)
    p.flush()
    return {'chuoi': chuoi, 'tb': tb.id, 'pdn': pdn.id, 'nd': nd.id}


def _du_lieu(p):
    def them(x):
        p.add(x)
        p.flush()
        return x
    admin = them(M.User(email='admin@gmail.com', vai='admin', ho_ten='Quản Trị "Ấ"'))
    nv = them(M.User(email='nv@gmail.com'))
    khoa = them(M.User(email='khoa@gmail.com', khoa=True))
    db = [them(M.Locality(ma=ma, ten_tinh='Bắc Ninh', ten_xa=xa, ma_xa=mx, cau_hinh=ch, **kw)) for ma, xa, mx, ch, kw in (
        ('bac_ninh/cam_ly', 'Cẩm Lý', '07519', {}, {}),                                          # cấp theo bảng có sẵn của chương trình
        ('bac_ninh/x_a', 'Xã A', None, {'dia_chi_2_cap': None}, {}),                             # cấp tỉnh theo xã cùng tỉnh
        ('bac_giang/b', 'B', None, {'dia_chi_2_cap': {'xa_moi': 'Phường  B', 'tinh_moi': None}}, {}),    # dấu rời; cấp tỉnh theo bảng tỉnh
        ('ha_noi/c', 'C', None, {'dia_chi_2_cap': {'xa_moi': 'đặc khu C', 'tinh_moi': 'tỉnh Hà Nội'}, 'khac': 1}, {}),
        ('hue/d', 'D', None, {}, {}),
        ('hue/da_cat', 'Cất', None, {'dia_chi_2_cap': {'tinh_moi': 'Thành phố Huế'}}, {'cat_luc': func.now()}),
        ('khac/e', 'E', None, {'dia_chi_2_cap': ['lạ']}, {}))]
    p.add_all([M.Province(ma='bac_giang', ten='Bắc Giang', cap='Tỉnh'), M.Province(ma='khac', ten='Khác', cap='')])
    p.add_all([M.LocalityPermission(nguoi_dung_id=nv.id, dia_ban_id=db[i].id, vai=v) for i, v in ((0, 'xem'), (4, 'sua'), (5, 'sua'))])
    p.add_all([M.Hamlet(dia_ban_id=db[0].id, ten='Zeta', thu_tu=1, to_ban_do=['12', '3'], thon_cu={'Zulu': ['9'], '10': ['1'], '2': [], 'Anh "x"': ['5']}),
               M.Hamlet(dia_ban_id=db[0].id, ten='Alpha', thu_tu=0), M.Hamlet(dia_ban_id=db[0].id, ten='Ấp', thu_tu=0)])
    po = [them(M.OcrSession(dia_ban_id=db[0].id, ma=ma, manifest=mf)) for ma, mf in (
        ('ddk_an_duc', {'don_vi': ' An  Đức. '}), ('ocr_x', None), ('ocr_y', {}), ('ocr_z', {'don_vi': 'A/B:C'}), ('ocr_so', {'don_vi': 5}),
        ('ocr_rong', {'don_vi': ' . '}))]
    for i, (bang, tt) in enumerate([('zz.xlsx', 'Đã kiểm'), ('ra_soat.xlsx', 'Chưa kiểm'), ('ra_soat.xlsx', 'Loại bỏ'), ('Ấ.xlsx', 'Đã kiểm'),
                                    ('ra_soat.xlsx', 'Đã kiểm')]):
        p.add(M.ReviewRow(phien_ocr_id=po[0].id, bang=bang, ma_dong=f'm#{i}', ma_ho_so='m', trang_thai=tt))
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
        them(M.Job(dia_ban_id=db[0].id, **v))
    them(M.Job(dia_ban_id=db[1].id, loai='xa_khac'))
    p.add_all([M.AuditLog(luc=luc + timedelta(seconds=i, microseconds=i * 500000), hanh_dong='sua', doi_tuong=dt, doi_tuong_id=di, nguoi_dung_id=ng,
                        dia_ban_id=d, truoc=t, sau=s) for i, (dt, di, ng, d, t, s) in enumerate((
                            ('viec', '1', admin.id, db[0].id, None, {'a': 1.10}), ('đơn ký', None, None, None, {'x': 'Ấ'}, None), ('', '', nv.id, db[1].id, [], 'chữ'),
                            ('ra_soat_dong', '77', nv.id, db[0].id, {'ma_dong': 'HS1#1 vấi', 'C': 'a%_'}, {'C': 'b'}), ('don_dkdd', '78', nv.id, db[0].id, None, {'ma': '50%_x'})))])
    for i, (bc, so) in enumerate((('dot/a/báo cáo.xlsx', None), ('dot/a/báo cáo.xlsx', 3), ('dot/b.xlsx', 0))):
        p.add(M.Handover(dia_ban_id=db[0].id, bao_cao=bc, ma_ho_so=f'M {i}', khoa_ma=f'm{i}', ngay=date(2026, 11, 3), so_dong=so, nguoi_dung_id=nv.id if i else None,
                        tao_luc=luc + timedelta(hours=20, microseconds=999999)))
    _ban_do(p, db, admin, nv)
    nv2 = _du_lieu_doc(p, db, po, admin, nv)
    nv3 = them(M.User(email='khong.quyen@gmail.com'))                              # không quyền địa bàn nào
    return {'admin': _phien(p, admin), 'nv': _phien(p, nv), 'nv2': _phien(p, nv2), 'nv3': _phien(p, nv3), 'web': _phien(p, nv, 'web'),
            'tho': tho, 'khoa': _phien(p, khoa),
            'dt': _phien(p, nv, 'android', chi_dien_thoai=True), 'dt_web': _phien(p, nv, 'web', chi_dien_thoai=True),   # mã ghép (BM-5)
            'cai': _phien(p, admin, chi_cai_may_tho=True),                              # mã cài máy thợ của quản trị viên (bộ cài)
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
        bo[ma] = M.MapSet(dia_ban_id=db[0].id, ma=ma, ten=ten, mau=mau, xa_cu=xa_cu, thu_tu=i, chinh=chinh, bo_luc=bo_luc)
    bo['d'] = M.MapSet(dia_ban_id=db[4].id, ma='d', ten='D "một"', mau='#111111', thu_tu=0)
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
        sha, nd = BDT.pack_sheet(tj)
        p.add(M.MapSheet(bo_id=bo[ma].id, so_to=so, sha256=sha, noi_dung=nd, so_thua=len(thua)))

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
    p.execute(insert(M.ParcelClassification), [{'dia_ban_id': db[0].id, 'tdp': t, 'thu_tu_tdp': i, 'phien': ph, 'ma_to_thua': g['Mã tờ-thửa'],
                                        'gia_tri': g} for t, i, ph, g in dong])
    p.execute(insert(M.ParcelOwnerAssignment), [{'dia_ban_id': db[0].id, 'ma_to_thua': m, 'gia_tri': g} for m, g in (
        ('1_2', {'TDP': 'TDP Một', 'Phiên': 'p1', 'Sheet': 'Đất ở - Chưa có chủ', 'Tên chủ': 'Quy Chủ Hai', 'Thời điểm': '2026-11-20 10:00:00'}),
        ('130_1', {'TDP': 'TDP Một', 'Phiên': 'p1', 'Tên chủ': 'Vũ Một', 'Ghi chú': 'ghi', 'luc': {'Tên chủ': '2026-11-21 08:00:00'}}),
        ('1_8', {'TDP': '', 'Phiên': '', 'Sheet': BDT.OUTSIDE_LIST, 'Tên chủ': 'Ngoài Tám', 'Thời điểm': '2026-11-19 09:00:00'}))])
    p.add_all([M.OwnerAssignmentEdit(dia_ban_id=db[0].id, ma_to_thua='1_2', nguoi_dung_id=admin.id, phien_ban=3,
                           gia_tri={'TDP': 'TDP Một', 'Phiên': 'p1', 'Sheet': 'Đất ở - Chưa có chủ', 'Ghi chú': 'sửa web',
                                    'luc': {'Ghi chú': '2026-11-22 07:00:00'}}),
               M.OwnerAssignmentEdit(dia_ban_id=db[0].id, ma_to_thua='1_7', nguoi_dung_id=nv.id,
                           gia_tri={'TDP': 'TDP Một', 'Phiên': 'p1', 'Tên chủ': 'Cũ hơn', 'luc': {'Tên chủ': '2020-01-01 00:00:00'}}),
               M.OwnerAssignmentEdit(dia_ban_id=db[0].id, ma_to_thua='1_8', nguoi_dung_id=nv.id,
                           gia_tri={'Sheet': BDT.OUTSIDE_LIST, 'Ghi chú': 'ngoài', 'luc': {'Ghi chú': '2026-11-22 08:00:00'}})])


NGAY = date(2026, 11, 3)


def _du_lieu_doc(p, db, po, admin, nv):
    """Dữ liệu giả của các tuyến đọc: lịch sử, sổ theo dõi, tiếp nhận, đơn, sổ sách, máy thợ, quản trị. → người thứ hai (quyền sửa db[0])."""
    luc, mai = datetime(2026, 11, 2, 18, 30, 5, 120000, tzinfo=timezone.utc), datetime.now(timezone.utc) + timedelta(days=1)

    def them(x, **kw):
        for k, v in kw.items():
            setattr(x, k, v)
        p.add(x)
        p.flush()
        return x
    nv2 = them(M.User(email='anh.hai@gmail.com', ho_ten='  Ấn "B" '))
    ad2 = them(M.User(email='b2@gmail.com', vai='admin', ho_ten='an'))
    p.add(M.LocalityPermission(nguoi_dung_id=nv2.id, dia_ban_id=db[0].id, vai='sua'))
    tep = [them(M.FileRecord(sha256=f'{i:064x}', co=10 * i)).id for i in range(1, 7)]
    tb = them(M.Device(nguoi_dung_id=nv2.id, ten='S22 của Ấn', loai='android'))
    # máy thợ: đang chạy (mốc tương lai), nghỉ lâu, của người khác, đã thu hồi
    for nd, ten, lc, tt, th in ((admin, 'Máy thợ MAY-A', luc, {'ten_may': 'may-a', 'llm': {'ok': True, 'ly_do': None}}, None),
                                (admin, 'Khác', mai, {'ten_may_nb': ' May-D ', 'llm': 'x', 'thu_muc_doi_ten': [{'goc': 'D:\\Quét', 'con': [{'ten': 'Ấ', 'so_pdf': 2}]}]}, None),
                                (ad2, 'Máy thợ may-b', mai, {'llm': {'ok': 0, 'ly_do': 'ấ' * 305}, 'thu_muc_doi_ten': []}, None),
                                (ad2, 'Máy thợ MAY-C', luc, None, None), (admin, 'Máy thợ may-a', mai, {}, luc)):
        them(M.Device(nguoi_dung_id=nd.id, ten=ten, loai='tho', thong_tin=tt, dung_cuoi_luc=lc, thu_hoi_luc=th))
    # ------------------------------------------------------------------ rà soát, lịch sử
    dong = [them(M.ReviewRow(phien_ocr_id=po[1].id, bang='ra_soat.xlsx', ma_dong=f'm#{i}', ma_ho_so='m', gia_tri=gt, trang_thai='Đã kiểm'))
            for i, gt in enumerate(({'C': 'AB 123456', 'AA': 95.0, 'D': {'ngay': '2026-11-03'}}, {'C': ' chuacogiay_07519_1_9 '}, {'H': 'x'}))]

    def ls(viec, truoc, sau, nguon='tay', bang='ra_soat_dong', **kw):
        mac = {'dia_ban_id': db[0].id, 'phien_ocr_id': po[1].id, 'nhom': 'ra_soat.xlsx', 'ma': 'm#0', 'ma_ho_so': 'm', 'ban_ghi_id': dong[0].id, 'nguoi_dung_id': nv.id,
               'email': 'nv@gmail.com', 'thiet_bi_id': tb.id, 'luot': 'luot-1', 'luc': luc}
        them(M.History(bang=bang, viec=viec, truoc=truoc, sau=sau, nguon=nguon, **{**mac, **kw}))
    ls('sua', {'AA': 95.0, 'D': {'ngay': '2026-11-03'}, 'T': 12, 'ghi_chu': None}, {'AA': 3.7606, 'D': '1965', 'T': '12', 'ghi_chu': 'ấ' * 400})
    ls('sua', {'C': 'a', '_issues': 'x'}, {'C': 'b', '_issues': 'y'}, nguon='gop', luot='luot-2', nguoi_dung_id=nv2.id, email=None)
    ls('sua', {'_issues': 'x'}, {'_issues': 'y'}, nguon='ocr', luot='luot-3')                    # chỉ phần máy: không hiện
    ls('sua', {'C': 'a'}, {'C': 'a', 'ma_ho_so': 'x'}, luot='luot-3b')                           # khóa của dòng: có ô nhưng không hiện
    ls('them', None, {'H': 'Mới', 'trang_thai': 'Chưa kiểm', 'AA': 12345678901}, ban_ghi_id=dong[1].id, ma='m#1', nguoi_dung_id=999, thiet_bi_id=None)
    ls('xoa', {'H': 'Ấ cũ', 'gia': 1, 'AK': 0.5}, None, ban_ghi_id=987654, ma='m#xoa', nguoi_dung_id=admin.id, email='admin@gmail.com', nguon='khoi_phuc')
    ls('xoa', {'H': None}, None, ban_ghi_id=987655, ma='m#xoa', nguoi_dung_id=None, email=None)
    ls('xoa', {'H': 'còn'}, None, ban_ghi_id=987656, ma='m#2')                                   # mã dòng nay vẫn có
    ls('sua', {'H': 'a'}, {'H': 'b'}, phien_ocr_id=None, luot='luot-cu', ban_ghi_id=555)         # lần sửa cũ không rõ phiên
    ls('sua', {'H': 'a'}, {'H': 'c'}, ban_ghi_id=777, nhom='ra_soat_moi.xlsx', ma='m#1')
    for i in range(105):                                                                         # quá một trang lịch sử
        ls('sua', {'E': str(i)}, {'E': str(i + 1)}, phien_ocr_id=po[2].id, luot=f'l{i // 3}', ban_ghi_id=dong[2].id, ma='m#2')
    ls('sua', {'D': 1965, 'H': True}, {'D': 1966}, phien_ocr_id=po[3].id, luot='luot-la')        # dạng lạ: nhường Python
    ls('sua', {'A': '1', '_x': 1, 'TDP': 'a'}, {'A': '2', 'B': [1, True, ''], 'TDP': 'b'}, bang='theo_doi_thua', nhom='THEO DÕI', ma='1_1', phien_ocr_id=None, luot='l-td')
    ls('sua', {'A': 1.5}, {'A': {'ngay': '2026-01-02'}}, bang='theo_doi_thua', nhom=None, ma='1_1', phien_ocr_id=None, luot='l-td2')
    ls('them', None, {'Tên chủ': 'Ấ', 'luc': {'a': 1}, 'Phiên': 'x'}, bang='quy_chu_sua', nhom=None, ma='1_1', phien_ocr_id=None, luot='l-qc')
    # ------------------------------------------------------------------ đơn
    than = {'mau': 'nnN', 'du_lieu': {'cac_thua': [{'to': ' 01 ', 'thua': 1}, {'to': '9', 'thua': '9'}, {'to': '', 'thua': '3'}, {}]}}
    don = [them(M.RegistrationForm(dia_ban_id=d.id, ma_khach=f'khach-{i}' if mk is None else mk, ma=f'CHUACOGIAY_07519_{i}_1', khoa_ma=f'chuacogiay_07519_{i}_1', thon='Zeta', nguon=ng,
                          ngay_luu=n, nguoi_dung_id=nd.id if nd else None, tao_luc=luc, **kw))
           for i, (d, nd, mk, ng, n, kw) in enumerate((
               (db[0], nv, None, 'may_tinh', NGAY, dict(ho_ten='Ấ B', mau='nnN', form={'than': than}, so_thua=3, tep_don_id=tep[0], tep_cccd_id=tep[1])),
               (db[0], nv2, None, 'dien_thoai', NGAY, dict(form={'form': {'parcel': {'sheet': '1', 'number': '1'}, 'parcels': None}, 'cccd': {'so': '0'}}, so_thua=1, mau='dat_o',
                                                           tep_chu_ky_id=tep[2], tep_truoc_id=tep[3], tep_sau_id=tep[4], ky_bu_luc=luc, trang_thai='da_chuyen',
                                                           chuyen={'luc': 'x', 'tep': [], 'viec_id': 1})),
               (db[0], None, 'may_quan_tri:a1', 'may_tinh', NGAY, dict(form={'may_quan_tri': {'gio_ro': False}}, chu_ky_cho_tep_id=tep[5], chu_ky_cho_luc=luc, chu_ky_cho_boi='S22')),
               (db[0], None, 'mayXquan_tri:b', 'may_tinh', date(2026, 11, 4), dict(form={'may_quan_tri': {}, 'than': {'du_lieu': {'to': '5', 'thua': '7\x01'}}})),
               (db[0], nv, None, 'may_tinh', NGAY, dict(trang_thai='huy')), (db[0], nv, None, 'may_tinh', date(2099, 1, 1), {}),
               (db[0], admin, None, 'may_tinh', NGAY, dict(form={'than': 5, 'form': {'parcels': []}}, mau='nnN', chuyen=None)),
               (db[1], admin, None, 'may_tinh', NGAY, {}), (db[4], nv, None, 'may_tinh', NGAY, {})))]
    p.add_all([M.ParcelClassification(dia_ban_id=db[0].id, tdp='Zeta', phien='b1', ma_to_thua=m) for m in ('1_1', '5_7')])
    ls('sua', {'tep_don_id': 1, 'ngay_luu': '2026-11-03', 'form.than': {'mau': 'x', 'du_lieu': {'cac_thua': [{'to': '1'}, {'to': '2', 'la': {'sau': 1}}]}}, 'trang_thai': 'da_luu',
               'ky_bu_luc': '2026-11-03T23:30:10.12+00:00', 'so_thua': 1},
       {'tep_don_id': 2, 'trang_thai': 'huy', 'mau': 'nnN', 'nguon': 'khác', 'form.cccd': {'so': '0', 'ngay_sinh': '1965-02-03'}, 'form.o_nhap': 1, 'form.form': [[1], {'parcel': {'sheet': '3'}}],
        'form.than': {'du_lieu': {'cac_thua': [{'to': '1'}]}}, 'form.ngay_don': '2026-11-05', 'so_thua': 2, 'ho_ten': 'Ấ'},
       bang='don_dkdd', nhom=None, ma=don[0].ma, ban_ghi_id=don[0].id, phien_ocr_id=None, luot='l-don')
    ls('them', None, {'ho_ten': 'của nv2', 'ky_bu_luc': 'mai'}, bang='don_dkdd', nhom=None, ma=don[1].ma, ban_ghi_id=don[1].id, phien_ocr_id=None, luot='l-don2', nguoi_dung_id=nv2.id)
    for d, nd, anh, kq, kw in ((db[0], nv2, {'truoc': {'tep_id': tep[0], 'sha256': 'a', 'luc': 'x'}, 'sau': {'sha256': 'b'}, 'chu_ky': {}},
                                {'anh': {'truoc': {'cat': True, 'canh_bao': ['mờ'], 'sha256': 'a'}, 'sau': {'cat': 1, 'sha256': 'cũ'}, 'chu_ky': None},
                                 'cccd': {'so': '0123', 'ho_ten': None}}, dict(sua_luc=mai)),
                               (db[0], nv2, {}, {}, dict(mo_luc=luc, sua_luc=mai)), (db[0], nv2, {}, {}, dict(dong_luc=luc, sua_luc=mai)),
                               (db[4], nv, {}, {'cccd': None, 'anh': None}, dict(sua_luc=luc)), (db[0], admin, {}, {}, dict(sua_luc=luc)), (db[0], nv, {}, {}, dict(sua_luc=mai))):
        them(M.OpenForm(dia_ban_id=d.id, nguoi_dung_id=nd.id, anh=anh, ket_qua=kq, **kw))
    # ------------------------------------------------------------------ tiếp nhận
    hom_nay = datetime.now(timezone(timedelta(hours=7))).date()
    goc = [[0, 0.1], [1, 0.05], [0.98765, 1], [0.0, 1.0]]
    for i, (d, nd, ngay, ma, tt, trang, kw) in enumerate((
            (db[0], nv, NGAY, 'AB 123456', 'cho_chuyen', 'CCTT', {}), (db[0], nv2, NGAY, 'ab  123456', 'da_chuyen', 'CCT', dict(chuyen={'luc': 'x', 'ly_do': None})),
            (db[0], nv2, NGAY, None, 'dang_chup', '', dict(tao_luc=mai, ma_goi_y='CD 1', ma_ung_vien=['CD 1', 'x'])), (db[0], nv, NGAY, 'CHUARO_20261103_1', 'dang_chup', 'C', dict(can_kiem=True)),
            (db[0], nv, NGAY, 'XYZ 12', 'trung', 'T', dict(chuyen={'ly_do': 'đã có.'}, can_kiem=True, ly_do_kiem='mot_phieu')),
            (db[0], nv, NGAY, 'CD 12345678', 'loi_chuyen', 'CCTT', dict(chuyen={}, thiet_bi_id=tb.id, ten_thiet_bi='S22')),
            (db[0], nv2, NGAY, 'AB123456', 'cho_chuyen', 'CCTT', dict(can_kiem=True, ly_do_kiem='trung_ngay', mo_lai=True)),
            (db[0], nv, NGAY, 'AB 123456', 'huy', 'CC', {}), (db[0], None, NGAY, 'S 086448', 'cho_chuyen', 'CCTT', dict(can_kiem=True, ly_do_kiem='la')),
            (db[0], admin, NGAY, 'AB 123456', 'dang_chup', 'CCTTT', dict(chuyen={'ly_do': 'x'})), (db[0], nv, hom_nay, 'ĐĐ 123456', 'dang_chup', 'CC', {}),
            (db[0], nv2, hom_nay, 'EF 654321', 'cho_chuyen', 'CCTT', {}), (db[0], nv, date(2099, 1, 1), 'GH 1', 'huy', '', {}), (db[1], admin, NGAY, 'KL 123456', 'cho_chuyen', 'C', {}),
            (db[0], nv2, NGAY, 'MN 111111', 'cho_chuyen', 'CCTT', {}))):
        h = them(M.IntakeDossier(dia_ban_id=d.id, ngay=ngay, thon='Zeta "x"', ma=ma, khoa_ma=ma and ma.lower(), trang_thai=tt, nguoi_dung_id=nd.id if nd else None,
                          **{'tao_luc': luc + timedelta(minutes=i), 'ten_thiet_bi': 'Máy', **kw}))
        for j, c in enumerate(trang):
            them(M.IntakePage(ho_so_id=h.id, loai='GCN' if c == 'C' else 'GT', stt=j + 1, tep_id=tep[j], rong=100, cao=50, xoay=(i + j) * 90 % 360, goc=goc if j % 2 == 0 else None,
                           canh_bao=['mờ', 'tối'] if j == 1 else [], tao_luc=luc))
    # ------------------------------------------------------------------ tripod (GET …/tripod: máy tính xem điện thoại tripod của chính tài khoản)
    for d, nd, tbi, ten, ts, kw in ((db[0], nv, tb.id, 'S22 "a"', {'rong': 1, 'cao': 2, 'kieu': 'anh'}, dict(lan_cuoi=mai)),
                                    (db[0], admin, None, 'cũ', {}, dict(lan_cuoi=mai, lenh_id='abc', lenh_luc=mai)),
                                    (db[1], nv, tb.id, 'x', {'a': [1.5, 2]}, dict(lan_cuoi=luc, lenh_id='d', lenh_luc=mai, lenh_xong=True))):
        them(M.Tripod(dia_ban_id=d.id, nguoi_dung_id=nd.id, thiet_bi_id=tbi, ten=ten, thong_so=ts, **kw))
    # ------------------------------------------------------------------ sổ theo dõi
    hs = [them(M.Dossier(phien_ocr_id=po[i].id, ma=ma)) for i, ma in ((1, 'AB 123456'), (2, 'ab 123456'), (0, 'CHUACOGIAY_07519_1_1'), (1, 'm'))]
    p.add_all([M.DossierFile(ho_so_id=hs[0].id, ten=t, tep_id=tep[i], so_trang=i) for i, t in enumerate(('b - GT.PDF', 'B - GCN.pdf', 'x.jpg', 'Ấ.pdf'))])
    gcn, pg, dd, pd_ = 'Hồ sơ GCN/GT', 'Phiên GCN/GT', 'Đơn ĐKĐĐ', 'Phiên ĐKĐĐ'
    for i, (d, tab, gt, g, dn) in enumerate((
            (db[0], 'THEO DÕI', {'Mã tờ-thửa': '1_1', 'Số tờ bản đồ': '012', 'Số tờ bản đồ (3 cấp)': '9', 'Thông tin chủ': 'Ông Ấ', 'Diện tích': '1,5', gcn: 'AB 123456', pg: 'OCR_Y'}, True, False),
            (db[0], 'THEO DÕI', {'Mã tờ-thửa': '1_2', 'Số tờ bản đồ': '3', 'Diện tích': '10', 'Thông tin chủ': 'Tờ 10', 'Tình trạng cấp GCN': 'Chưa cấp', 'Đã thu GCN': 'Chưa', dd: 'CHUACOGIAY_07519_1_9'}, False, True),
            (db[0], 'THEO DÕI', {'Mã tờ-thửa': '1_3', 'Số tờ bản đồ': '99', 'Diện tích': '9', 'Thông tin chủ': 'Tờ 2', 'Tình trạng giấy': 'Báo mất', gcn: 'a/b'}, False, False),
            (db[0], 'THEO DÕI', {'Mã tờ-thửa': '1_4', 'Xác minh chủ': 'Đã xác minh', 'Diện tích': 'lạ', gcn: 'KHONG CO', pg: 'ocr_x', dd: 'x'}, True, True),
            (db[0], 'THEO DÕI', {'Mã tờ-thửa': '1_5', gcn: 'ab 123456', pg: 'sai', 'Tình trạng cấp GCN': 'Chưa cấp', 'Đã thu GCN': 'Không áp dụng', 'Ghi chú': None}, False, False),
            (db[0], 'THEO DÕI', {'Mã tờ-thửa': '1_6', dd: 'chuacogiay_07519_1_1', pd_: 'DDK_AN_DUC', 'Số tờ bản đồ': '12', 'Diện tích': '9'}, False, True),
            (db[0], 'HỒ SƠ OCR', {'Mã tờ-thửa': '2_1', gcn: 'M', 'Số tờ bản đồ': '7'}, True, False), (db[0], 'THEO DÕI', {}, False, False),
            (db[4], 'HỒ SƠ OCR', {'Mã tờ-thửa': '1_1'}, False, False), (db[5], 'THEO DÕI', {'Mã tờ-thửa': '1_1', 'Diện tích': 5}, False, False),
            (db[1], 'THEO DÕI', {'Mã tờ-thửa': '1_1', gcn: 'AB 123456'}, False, False))):
        them(M.ParcelTracking(dia_ban_id=d.id, tab=tab, ma_to_thua=gt.get('Mã tờ-thửa', f'trong{i}'), thu_tu=i, gia_tri=gt, khoa_tim=f'goc dau % _ / {i}', da_nop_gcn=g, da_nop_don=dn))
    # ------------------------------------------------------------------ sổ sách, báo cáo, hồ sơ quét, cây tệp, bản đồ, quản trị
    p.add(M.DoneSource(dia_ban_id=db[0].id, ten='Biểu 1.xlsx', sheet='S', so_dong=4, tao_luc=luc))
    p.add_all([M.DoneRow(dia_ban_id=db[0].id, dong=i, ma='x', khoa_ma=k, to_thua=t) for i, (k, t) in enumerate((('a', '1_1'), ('a', '1_2'), (None, '1_2'), ('', '')))])
    p.add(M.DoneSource(dia_ban_id=db[4].id, ten='', sheet=''))
    p.add_all([M.Handover(dia_ban_id=db[0].id, bao_cao='dot/b.xlsx', ma_ho_so='M 0', khoa_ma='khac', ngay=NGAY, tao_luc=luc, may='PC'),
               M.Handover(dia_ban_id=db[0].id, bao_cao='dot/c.xlsx', ma_ho_so='m  0', khoa_ma='k', ngay=NGAY, tao_luc=luc, ghi_chu='Ấ')])
    for i, (d, kiem, cp) in enumerate(((po[1].id, {'dong': 5, 'chua_dat_chuan': None, 'ho_so': {'a': {}, 'b': 1}, 'kiem_cong_thuc': {'dat': True}, 'pham_vi': 'tat-ca',
                                                   'thong_bao': {'tep_id': 3, 'ten': None, 'ho_so': 2, 'cap': [{'so': 12}, 'x', {'so': 3}]},
                                                   'xuat_ho_so': {'tep_id': 1, 'ten': 'gói', 'cach': 'chung', 'ho_so': 2, 'so_tep': 3, 'co': 99, 'thieu': 1}}, []),
                                       (po[1].id, {}, ['a']), (po[1].id, {'ho_so': None, 'thong_bao': {'tep_id': 0}, 'xuat_ho_so': {'tep_id': 2}, 'kiem_cong_thuc': None}, []),
                                       (po[2].id, {'ho_so': [1]}, []), (None, {}, []))):
        them(M.Report(dia_ban_id=db[0].id, phien_ocr_id=d, ten=f'bc{i}.xlsx', duong_dan='dot/b.xlsx' if i == 0 else f'dot/bc{i}.xlsx', tep_id=tep[0], kiem=kiem, cac_phien=cp,
                      tham_so={'b': 1, 'aa': None}, nguoi_tao_id=nv.id, tao_luc=luc))
    p.add_all([M.ScannedDossier(dia_ban_id=d.id, loai=l, don_vi=dv, duong=du, tep_id=tep[i % 6]) for i, (d, l, dv, du) in enumerate((
        (db[0], 'gcn', 'Zeta', 'A/1.pdf'), (db[0], 'gcn', 'Zeta', 'A/2.pdf'), (db[0], 'gcn', 'Zeta', 'roi.pdf'), (db[0], 'gcn', 'alpha', 'A/1.pdf'), (db[0], 'ddk', 'Zeta', 'B/c/1.pdf'),
        (db[1], 'gcn', 'x', 'y/z')))])
    p.add_all([M.LocalityFile(dia_ban_id=db[0].id, duong=du, tep_id=tep[i % 6], sua_luc=luc) for i, du in enumerate((
        'dau_vao/ban_do/a/1.DGN', 'dau_vao/ban_do/a/2.dgn', 'dau_vao/ban_do/a/con/3.dgn', 'dau_vao/ban_do/a%/4.dgn', 'dau_vao/ban_do/a/5.pdf', 'dau_vao/excel/Ấ.xlsx', 'dot/x'))])
    p.add_all([M.MapSet(dia_ban_id=db[0].id, ma=m, ten=m, mau='#fff', thu_tu=t, bo_luc=b) for m, t, b in (('b', 1, None), ('a', 2, None), ('a%', 0, None), ('cu', 0, luc))])
    p.execute(update(M.Locality).where(M.Locality.id == db[3].id).values(cau_hinh={'dia_chi_2_cap': {'xa_moi': 'đặc khu C', 'tinh_moi': 'tỉnh Hà Nội', 'xa_cu': ['Ấ', 'B']}, 'khac': 1,
                                                                               'quy_doi_to': {'xa_cu': [], 'a': 1.50}, 'da_lam': {'file': 'bieu.xlsx'}}))
    # ------------------------------------------------------------------ nhật ký của việc, nhật ký có lượt
    for tt, nk, kq in (('dang_lam', {'tong': 5, 'dong': ['[1/2] x', '✗ lỗi', '  - y']}, None), ('xong', {'tong': 2, 'dong': ['cũ']}, {'canh_bao': '⚠ a', 'nhat_ky': 'b\r\nc\x0bd', 'nhat_ky_chay': 5}),
                       ('loi', {'tong': None, 'dong': ['✓ z']}, {'nhat_ky': ''}), ('huy', {'dong': []}, ['x']), ('cho', {'dong': [1]}, None),
                       ('dang_lam', {'tong': -9223372036854775807, 'dong': ['a', 'b']}, None)):        # tràn i64: bản Rust nhường
        them(M.Job(dia_ban_id=db[0].id, loai='ocr', trang_thai=tt, nhat_ky_truc_tiep=nk, ket_qua=kq, tien_do=7, thong_bao='Ấ'))
    for dt, di, lt, t, s in (('ra_soat_dong', str(dong[0].id), 'luot-1', {'ma_dong': 'm#0', 'C': 'a', 'x': {'y': [{'z': 1}]}}, {'C': 'b', 'D': {'ngay': '2026-11-03'}, 'ds': [1, 2.50, 'b', None]}),
                             ('quy_chu', '1_1', 'l-qc', None, {'Tên chủ': 'Ấ', 'form.a.b': True, 'lon': 12345678901234567890123, 'nho': 1e-7}), ('don_dkdd', str(don[0].id), 'l-don', {}, []),
                             ('khac', '', 'luot-1', {'a': [], 'b': {}, 'c': 0.0, 'e': [{'f': None}, {'f': 'x'}]}, {'a': ['x'], 'b': {'ngay': 'lạ'}, 'c': False, 'e.1.f': 1}),
                             ('theo_doi_thua', 'x', 'khong-co', 'chữ', 5), ('viec', '1', 'l0', {'d': {'ngay': '20261103'}}, None)):
        p.add(M.AuditLog(luc=luc, hanh_dong='sua', doi_tuong=dt, doi_tuong_id=di, nguoi_dung_id=nv.id, dia_ban_id=db[0].id, truoc=t, sau=s, luot=lt))
    _tien_do(p, db, po, tep, luc)
    p.flush()
    return nv2


def _tien_do(p, db, po, tep, luc):
    """Thêm cho trang Tiến độ: phiên đã có tong_ket (lần chạy hỏng / không phải dict, giờ xong), lần chạy trong manifest, phiên OCR thôn
    Alpha có báo cáo chưa đạt, báo cáo gom cả xã trong thư mục ngày, hồ sơ quét bị bỏ (_…), nhật ký Bước 1 của máy quản trị / máy thợ,
    mốc chụp (db[0] ba mốc, db[4] một mốc); db[2] không có gì."""
    po[2].tong_ket = {'don_vi': 'Zeta', 'ho_so': 3, 'ocr_ket_thuc': '2026-11-10T09:45:12', 'lan_chay': [
        {'thoi_gian': '2026-11-02T08:00:00', 'ho_so_moi': 2}, {'thoi_gian': '2026-11-10T09:30:00.250000', 'ho_so_moi': 1},
        {'thoi_gian': 'hỏng', 'ho_so_moi': 5}, 'x', {'thoi_gian': '2026-11-11T07:00:00', 'ho_so_moi': 0}]}
    po[3].tong_ket = {}
    po[4].manifest = {'don_vi': 5, 'lan_chay': [{'thoi_gian': '2026-11-15T10:00:00', 'ho_so_moi': 4}]}
    alpha = M.OcrSession(dia_ban_id=db[0].id, ma='ocr_alpha', tong_ket={'don_vi': 'Alpha', 'ho_so': 1, 'thoi_gian': '2026-10-05T07:10:00',
                                                                       'lan_chay': [{'thoi_gian': '2026-10-05T07:00:00', 'ho_so_moi': 1}]})
    p.add(alpha)
    p.flush()
    p.add_all([M.Dossier(phien_ocr_id=alpha.id, ma='ZZ 1'), M.Dossier(phien_ocr_id=alpha.id, ma='ZZ 2'),
               M.ReviewRow(phien_ocr_id=alpha.id, bang='ra_soat.xlsx', ma_dong='a#1', ma_ho_so='ZZ 1', trang_thai='Đã kiểm'),
               M.ReviewRow(phien_ocr_id=alpha.id, bang='ra_soat.xlsx', ma_dong='a#2', ma_ho_so='ZZ 2', trang_thai='Chưa kiểm')])
    for ten, pid, kiem, lc in (('BaoCao_Alpha.xlsx', alpha.id, {'kiem_cong_thuc': {'dat': False}, 'dong': 2, 'chua_kiem': 1}, luc - timedelta(days=30)),
                               ('bao_cao_ocr/18-11-2026/Gom.xlsx', None, {'kiem_cong_thuc': 'lạ'}, luc + timedelta(days=16, hours=3)),
                               ('a/./', po[2].id, {'kiem_cong_thuc': {'dat': 1}}, luc + timedelta(days=9))):
        p.add(M.Report(dia_ban_id=db[0].id, phien_ocr_id=pid, ten=ten, duong_dan=f'td/{ten}', tep_id=tep[0], kiem=kiem, tao_luc=lc))
    p.add_all([M.ScannedDossier(dia_ban_id=db[0].id, loai='gcn', don_vi=dv, duong=du, tep_id=tep[0]) for dv, du in (
        ('_cu', 'B/1.pdf'), ('Zeta', '_tam/1.pdf'), ('ALPHA', 'ZZ 1/1.pdf'), ('Bêta', 'K/1.pdf'))])
    for hd, sau, lc in (('day_len', {'luc': {'p1': '2026-11-17T10:00:00', 'p2': 'hỏng', 'p0': None}}, luc), ('day_len', {'bo': 'cam_ly'}, luc),
                        ('tho_buoc_1', {'phan_loai': {'phien': 'p2'}}, luc + timedelta(days=15)),
                        ('tho_buoc_1', {'phan_loai': {'phien': 'p1'}}, luc - timedelta(days=1)), ('tho_buoc_1', {'phan_loai': None}, luc),
                        ('tho_buoc_1', None, luc), ('them', {'phan_loai': {'phien': 'p0'}}, luc)):
        p.add(M.AuditLog(luc=lc, hanh_dong=hd, doi_tuong='ban_do', dia_ban_id=db[0].id, sau=sau))
    tong = {'da_kiem': 1, 'chua_kiem': 2, 'loai_bo': 0, 'dong': 3, 'da_ocr': 4, 'da_thu_gcn': None, 'don_da_nop': 1, 'so_thua': 6,
            'ngoai_so_thua': 1, 'ngoai_da_thu_gcn': 0, 'b1_da_quy_chu': 2}
    p.add_all([M.ProgressMilestone(dia_ban_id=db[0].id, ngay=n, du_lieu={'luc': f'{n}T08:00:00', 'tong': {**tong, 'da_kiem': k, 'da_ocr': k + 3}})
               for n, k in ((date(2026, 11, 1), 1), (date(2026, 11, 5), 4), (date(2026, 11, 20), 9))])
    p.add(M.ProgressMilestone(dia_ban_id=db[4].id, ngay=date(2026, 11, 3), du_lieu={'tong': {'da_kiem': 2, 'da_thu_gcn': None, 'da_ocr': 1.5}}))


def _thu_hoi(p, x):
    p.execute(update(M.Device).where(M.Device.id == x['tb']).values(thu_hoi_luc=func.now()))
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
    db, viec = _id(may, M.Locality), _id(may, M.Job)
    lech, cua = [], {}
    ids = {k: _id(may, m) for k, m in (('phien_ocr', M.OcrSession), ('don', M.RegistrationForm), ('don_mo', M.OpenForm), ('tiep_nhan', M.IntakeDossier),
                                       ('theo_doi', M.ParcelTracking), ('nhat_ky', M.AuditLog), ('ra_soat_dong', M.ReviewRow))}
    for ten in ('admin', 'nv', 'nv2', 'nv3', 'web', 'dt', 'dt_web', 'cai', 'tho', 'khoa', 'het_han', 'dang_xuat', 'thu_hoi'):
        du = ten in ('admin', 'nv', 'nv2', 'nv3', 'web', 'dt')
        for d in so_cua.cac_tuyen(db if du else db[:1], viec if du else viec[:1], ids if du else {k: v[:1] for k, v in ids.items()}):
            b, kq = _hai(may, d, _h(may.nguoi[ten]))
            lech += [(ten, d, kq)] if kq else []
            if b.headers.get('x-banin-cua') == 'rust':
                cua.setdefault(re.sub(r'/\d+', '/{id}', d.partition('?')[0]), set()).add(b.status_code)
    assert not lech, ' ; '.join(map(str, lech[:20]))
    # mọi tuyến trong bảng của cửa thật sự do bản Rust trả lời (200) ít nhất một lần
    bang = set(re.findall(r'tuyen!\(\s*"([^"]+)"', (GOC / 'rust/crates/may_chu/src/tuyen/mod.rs').read_text('utf-8')))
    assert {d for d, ma in cua.items() if 200 in ma} == bang
    # dữ liệu bản đồ đổi (sửa quy chủ trên máy chủ, đẩy lại Bước 1 của một TDP, bộ chính khác): nhớ đệm của hai bản không trả bản cũ
    ban_do = [d for d in so_cua.cac_tuyen_ban_do(db[:1])]
    with may.nha_may.begin() as p:
        p.execute(update(M.OwnerAssignmentEdit).where(M.OwnerAssignmentEdit.ma_to_thua == '1_2').values(
            phien_ban=M.OwnerAssignmentEdit.phien_ban + 1, gia_tri={'TDP': 'TDP Một', 'Phiên': 'p1', 'Sheet': 'Đất ở - Chưa có chủ', 'Tên chủ': 'Đổi Tên',
                                                         'luc': {'Tên chủ': '2026-11-23 07:00:00'}}))
    lech = [d for d in ban_do if _hai(may, d, _h(may.nguoi['admin']))[1]]
    with may.nha_may.begin() as p:
        cu = p.execute(select(M.ParcelClassification).where(M.ParcelClassification.ma_to_thua == '2_1')).scalar_one()
        p.execute(insert(M.ParcelClassification).values(dia_ban_id=cu.dia_ban_id, tdp=cu.tdp, thu_tu_tdp=cu.thu_tu_tdp, phien='p2b', ma_to_thua='2_5',
                                                gia_tri={**cu.gia_tri, 'Mã tờ-thửa': '2_5', 'Tên chủ': 'Thửa Mới'}))
        p.delete(cu)
        p.execute(update(M.MapSet).where(M.MapSet.ma.in_(('cam_ly', 'sau_qh'))).values(chinh=M.MapSet.ma == 'sau_qh'))
    lech += [d for d in ban_do if _hai(may, d, _h(may.nguoi['admin']))[1]]
    assert not lech, lech[:10]


def test_tiep_nhan_ho_so_trung_ma_theo_id_khong_theo_vi_tri_dong(may):
    """GET /tiep-nhan/{id}: hồ sơ trùng mã được nêu trong `kiem` là hồ sơ id nhỏ nhất, ở cả hai bản — kể cả khi vị trí dòng trong bảng khác
    thứ tự id (chèn A, C rồi B; dữ liệu không đổi). Trước 01/12/2026 bản Python đọc không ORDER BY (nêu C), bản Rust theo id (nêu B)."""
    luc = datetime(2026, 11, 2, 1, 0, tzinfo=timezone.utc)
    with may.nha_may.begin() as p:
        db = M.Locality(ma=f'kc/tn_{secrets.token_hex(4)}', ten_tinh='Tỉnh', ten_xa='Xã')
        p.add(db)
        p.flush()
        a, b, c = (p.execute(text("SELECT nextval('tn_ho_so_id_seq')")).scalar() for _ in range(3))
        for i, tt, phut in ((a, 'cho_chuyen', 0), (c, 'cho_chuyen', 2), (b, 'da_chuyen', 1)):
            p.add(M.IntakeDossier(id=i, dia_ban_id=db.id, ngay=NGAY, thon='T', ma='AB 123456', khoa_ma='ab 123456', trang_thai=tt,
                           tao_luc=luc + timedelta(minutes=phut)))
            p.flush()
        db_id = db.id
    try:
        with may.nha_may() as p:
            assert list(p.execute(text('SELECT id FROM tn_ho_so WHERE dia_ban_id = :d ORDER BY ctid'), {'d': db_id}).scalars()) == [a, c, b]
        ra, kq = _hai(may, f'/api/v1/tiep-nhan/{a}', _h(may.nguoi['admin']))
        assert not kq and ra.headers.get('x-banin-cua') == 'rust', kq
        trung = [k['cau'] for k in ra.json()['kiem'] if k['cau'].startswith('Trùng mã')]
        assert len(trung) == 1 and trung[0].startswith('Trùng mã với hồ sơ chụp lúc 08:01 (T, Đã chuyển)'), ra.json()['kiem']
    finally:
        with may.nha_may.begin() as p:
            http_that.cho_xoa_nhat_ky(p)
            p.execute(text('DELETE FROM dia_ban WHERE id = :d'), {'d': db_id})


def _tien_do_tam(may, dung):
    """Địa bàn tạm (nv được xem) có dữ liệu do dung(p, db_id, tep_id) thêm → [(người, đường dẫn, bản Rust trả lời, chỗ lệch)] của ba tuyến
    trang Tiến độ (so cả từng byte); xóa địa bàn khi xong."""
    with may.nha_may.begin() as p:
        db = M.Locality(ma=f'kc/td_{secrets.token_hex(4)}', ten_tinh='Tỉnh', ten_xa='Xã')
        p.add(db)
        p.flush()
        p.add(M.LocalityPermission(nguoi_dung_id=may.nguoi['nv']['nd'], dia_ban_id=db.id, vai='xem'))
        dung(p, db.id, p.execute(select(M.FileRecord.id).order_by(M.FileRecord.id)).scalars().first())
        db_id = db.id
    try:
        out = []
        for ten in ('admin', 'nv'):
            for d in (f'/api/v1/dia-ban/{db_id}/tien-do', f'/api/v1/dia-ban/{db_id}/tien-do/theo-thoi-gian',
                      f'/api/v1/dia-ban/{db_id}/tien-do/theo-thoi-gian?ky=thang', '/api/v1/tien-do/tong-quan'):
                a, b = may.py.get(d, headers=_h(may.nguoi[ten])), may.rs.get(d, headers=_h(may.nguoi[ten]))
                kq = so_cua.so(a, b) or (['byte'] if a.content != b.content else [])
                out.append((ten, d.replace(str(db_id), '{id}'), b.headers.get('x-banin-cua') == 'rust', kq))
        return out
    finally:
        with may.nha_may.begin() as p:
            http_that.cho_xoa_nhat_ky(p)
            p.execute(text('DELETE FROM nhat_ky WHERE dia_ban_id = :d'), {'d': db_id})
            p.execute(text('DELETE FROM dia_ban WHERE id = :d'), {'d': db_id})


def _phien_tam(p, db_id, ma='ocr_t', **kw):
    po = M.OcrSession(dia_ban_id=db_id, ma=ma, **kw)
    p.add(po)
    p.flush()
    return po


@pytest.mark.parametrize('ca', [
    # giờ dạng lạ trong JSON: khóa "$gio" là dạng giờ nội bộ của loi::ui_core — Python thấy một dict (không phải giờ)
    'gio_dict_lan_chay', 'gio_dict_ocr_ket_thuc', 'gio_dict_day_len',
    # giờ ISO ít gặp ở nhật ký đẩy Bước 1 / lần chạy Bước 4 (datetime.fromisoformat của Python 3.11+ đọc nhiều dạng)
    *[f'gio_iso_{i}' for i in range(9)],
    # tỷ lệ của thanh nhỏ hơn 1e-4: Python in số thực dạng mũ
    'ty_le_nho',
    # số ở total_result: ho_so là bool / số lớn / âm, ho_so_moi số thực / bool / chữ
    'ho_so_bool', 'ho_so_lon', 'ho_so_am', 'ho_so_moi_la',
    # phiên OCR cùng mã với phiên Bước 1; hồ sơ quét đơn vị trống / đường lạ / tên thôn khác hoa thường
    'phien_trung_ma_b1', 'ho_so_quet_la',
    # mốc chụp: tong rỗng, số thực, chữ, None; báo cáo tên / kiem lạ; tờ của thôn lạ
    'moc_la', 'bao_cao_la', 'to_thon_la',
])
def test_tien_do_du_lieu_la_trung_ban_python(may, ca):
    """Trang Tiến độ với dữ liệu dạng lạ ở CSDL: bản Rust trả trùng từng byte hoặc nhường Python (kiểm chéo PR #662)."""
    luc = datetime(2026, 11, 2, 1, 2, 3, tzinfo=timezone.utc)
    gio_la = ['20261117', '2026-11-17 10:00', '2026-11-17T10', '2026-11-17T10:00:00+07:00', '2026-11-17T10:00:00.5', '2026-W47-1',
              ' 2026-11-17', '2026-11-17T24:00:00', '2026-11-17T10:00:00,123']

    def dung(p, db, tep):
        b1 = [{'dia_ban_id': db, 'tdp': 'TDP A', 'thu_tu_tdp': 0, 'phien': 'p1', 'ma_to_thua': f'1_{i}',
               'gia_tri': {'Mã tờ-thửa': f'1_{i}', 'Sheet nguồn': 'Đất ở - Chưa có chủ' if i % 2 else 'Đất ở - Có chủ', 'Tên chủ': 'A' if i % 3 else ''}}
              for i in range(1, 6)]
        p.execute(insert(M.ParcelClassification), b1)
        p.add(M.Hamlet(dia_ban_id=db, ten='TDP A', thu_tu=0, to_ban_do=['1']))
        if ca.startswith('gio_dict'):
            g = {'$gio': '2026-11-10T09:00:00'}
            if ca == 'gio_dict_day_len':
                p.add(M.AuditLog(luc=luc, hanh_dong='day_len', doi_tuong='ban_do', dia_ban_id=db, sau={'luc': {'p1': g}}))
            else:
                tk = {'don_vi': 'TDP A', 'ho_so': 1, 'ocr_ket_thuc': g if ca == 'gio_dict_ocr_ket_thuc' else '2026-11-10T09:00:00',
                      'lan_chay': [{'thoi_gian': g if ca == 'gio_dict_lan_chay' else '2026-11-09T09:00:00', 'ho_so_moi': 1}]}
                _phien_tam(p, db, tong_ket=tk, tao_luc=luc)
        elif ca.startswith('gio_iso'):
            s = gio_la[int(ca.rsplit('_', 1)[1])]
            p.add(M.AuditLog(luc=luc, hanh_dong='day_len', doi_tuong='ban_do', dia_ban_id=db, sau={'luc': {'p1': s}}))
            _phien_tam(p, db, tong_ket={'don_vi': 'TDP A', 'ho_so': 1, 'lan_chay': [{'thoi_gian': s, 'ho_so_moi': 1}]}, tao_luc=luc)
        elif ca == 'ty_le_nho':
            po = _phien_tam(p, db, tong_ket={'don_vi': 'TDP A', 'ho_so': 1}, tao_luc=luc)
            p.execute(insert(M.ReviewRow), [{'phien_ocr_id': po.id, 'bang': 'ra_soat.xlsx', 'ma_dong': f'h#{i}', 'ma_ho_so': 'h',
                                              'trang_thai': 'Đã kiểm' if i == 0 else 'Chưa kiểm'} for i in range(20001)])
        elif ca.startswith('ho_so_') and ca != 'ho_so_quet_la':
            hs = {'ho_so_bool': True, 'ho_so_lon': 2 ** 62, 'ho_so_am': -3, 'ho_so_moi_la': 2}[ca]
            lc = [{'thoi_gian': '2026-11-09T09:00:00', 'ho_so_moi': x} for x in ((2.7, True, '7', None, -1) if ca == 'ho_so_moi_la' else (1,))]
            _phien_tam(p, db, tong_ket={'don_vi': 'TDP A', 'ho_so': hs, 'lan_chay': lc}, tao_luc=luc)
            p.add_all([M.ScannedDossier(dia_ban_id=db, loai='gcn', don_vi='TDP A', duong=f'M{i}/1.pdf', tep_id=tep) for i in range(2)])
        elif ca == 'phien_trung_ma_b1':
            _phien_tam(p, db, ma='p1', tong_ket={'don_vi': 'TDP A', 'ho_so': 2}, tao_luc=luc)
            p.add(M.AuditLog(luc=luc, hanh_dong='tho_buoc_1', doi_tuong='ban_do', dia_ban_id=db, sau={'phan_loai': {'phien': 'p1'}}))
        elif ca == 'ho_so_quet_la':
            p.add_all([M.ScannedDossier(dia_ban_id=db, loai='gcn', don_vi=dv, duong=du, tep_id=tep) for dv, du in (
                ('', 'A/1.pdf'), ('TDP A', '/x.pdf'), ('TDP A', 'B//c.pdf'), ('tdp  a', 'C/1.pdf'), ('Bêta', 'D/1.pdf'), ('BÊTA', 'E/1.pdf'),
                ('Gamma', 'F/'), ('Gamma', 'g.pdf'))])
            _phien_tam(p, db, ma='ocr_beta', tong_ket={'don_vi': 'bêta', 'ho_so': 1}, tao_luc=luc)
        elif ca == 'moc_la':
            for n, tong in ((date(2026, 11, 1), {}), (date(2026, 11, 3), {'da_kiem': 1.5, 'da_thu_gcn': 0.0, 'da_ocr': None}),
                            (date(2026, 11, 12), {'da_kiem': 4, 'da_thu_gcn': 2, 'don_da_nop': 1, 'da_ocr': 3, 'b1_da_quy_chu': 0})):
                p.add(M.ProgressMilestone(dia_ban_id=db, ngay=n, du_lieu={'tong': tong}))
        elif ca == 'bao_cao_la':
            po = _phien_tam(p, db, tong_ket={'don_vi': 'TDP A', 'ho_so': 1}, tao_luc=luc)
            for i, (ten, kiem) in enumerate((('a/b/../c.xlsx', {'kiem_cong_thuc': {'dat': 'x'}}), ('a/./.', {'kiem_cong_thuc': {'dat': 0.0}}),
                                             ('/', {'kiem_cong_thuc': {'dat': []}}), ('..', {'dong': {'a': 1}}), ('x\\y.xlsx', {}))):
                p.add(M.Report(dia_ban_id=db, phien_ocr_id=po.id if i % 2 else None, ten=ten, duong_dan=f'bc{i}', tep_id=tep, kiem=kiem,
                               tao_luc=luc + timedelta(days=i)))
        elif ca == 'to_thon_la':
            p.add(M.Hamlet(dia_ban_id=db, ten='Thôn B', thu_tu=1, to_ban_do=[12.0, ' 03 ', None, True, '', '12', 7],
                         thon_cu={'Cũ 1': ['5', 6], 'Cũ 2': []}))
    kq = _tien_do_tam(may, dung)
    lech = [x for x in kq if x[3]]
    assert not lech, lech
    # dạng bản Rust đọc được: phải do bản Rust trả lời (không thì ca này không kiểm gì)
    if ca in ('ty_le_nho', 'ho_so_am', 'phien_trung_ma_b1', 'ho_so_quet_la', 'bao_cao_la', 'gio_iso_1', 'gio_iso_3', 'gio_iso_4'):
        assert all(x[2] for x in kq), [x[:3] for x in kq]


_QT_DC = {'xa_moi': 'Phường  Xê', 'tinh_moi': 'Tỉnh Y', 'xa_cu': ['Cũ A', ' ', 5], 'thon_doi': {'Cũ 1': 'Thôn A', 'Cũ 2': ['thôn  a', 'Thôn B']}}
_QT_CA = {
    # quy đổi tờ theo xã cũ (có tên / không tên / cộng 0), tờ chung hai thôn, tờ đã đọc chưa gán, gợi ý đơn vị, Địa chỉ 2 cấp đủ khóa
    'xa_cu': ({'quy_doi_to': {'xa_cu': [{'ten': 'Cũ A', 'to_tu': 1, 'to_den': 50, 'cong': 100}, {'ten': '', 'to_tu': 1, 'to_den': 9999, 'cong': 200},
                                        {'ten': 'Giữ', 'to_tu': 1, 'to_den': 9999, 'cong': 0}]},
               'dia_chi_2_cap': _QT_DC, 'ma_xa': '12345', 'da_lam': {'file': 'x.xlsx'}, 'khac': [1.5, None, {'b': 1, 'a': 2}]},
              [('Thôn A', ['101', '102', '0206'], [{'ten': 'Cũ 1', 'to': ['1', '2']}, {'ten': 'Cũ 2', 'to': []}, {'ten': 'Cũ 1', 'to': ['3']}]),
               ('Thôn B', ['101', '205', 'B7'], []), ('Thôn  C', [], [])], ['7', '101', '300', 'Z']),
    # xa_cu rỗng → mac_dinh; không Địa chỉ 2 cấp (Địa chỉ 2 cấp dạng lạ → như chưa khai)
    'mac_dinh': ({'quy_doi_to': {'xa_cu': [], 'mac_dinh': [{'to_tu': 1, 'to_den': 9999, 'cong': 50}]}, 'dia_chi_2_cap': ['lạ']},
                 [('Một', ['51', '1'], [])], ['60']),
    # không thôn, không bộ, cau_hinh trống
    'trong': ({}, [], []),
    # dạng bản Rust nhường: số trong bảng quy đổi là chữ, tờ của thôn là số, thon_doi giá trị lạ, hai tờ cùng số
    'quy_doi_chu': ({'quy_doi_to': {'mac_dinh': [{'ten': 1, 'to_tu': '1', 'to_den': 9, 'cong': '2'}]}}, [('Một', ['5'], [])], []),
    'to_so': ({}, [('Một', [12, '3', None], [{'ten': 'Cũ', 'to': [4]}])], ['12']),
    'thon_doi_la': ({'dia_chi_2_cap': {'xa_moi': 'Xã Q', 'thon_doi': {'Cũ': 5}}}, [('Một', ['1'], [])], []),       # Python 500
    'to_trung_so': ({}, [('Một', ['03', '3'], [])], ['1']),
}


@pytest.mark.parametrize('ca', list(_QT_CA))
def test_quan_tri_thon_to_cau_hinh_app_trung_ban_python(may, ca):
    """Bảng thôn mọi xã, bảng tờ, cấu hình app của một địa bàn tạm: bản Rust trả trùng từng byte hoặc nhường Python."""
    ch, thon, to_doc = _QT_CA[ca]
    with may.nha_may.begin() as p:
        db = M.Locality(ma=f'kc/qt_{secrets.token_hex(4)}', ten_tinh='Tỉnh "T"', ten_xa='Xã Q', cau_hinh=ch)
        p.add(db)
        p.flush()
        p.add(M.LocalityPermission(nguoi_dung_id=may.nguoi['nv']['nd'], dia_ban_id=db.id, vai='xem'))
        p.add_all([M.Hamlet(dia_ban_id=db.id, ten=t, thu_tu=0, to_ban_do=to, thon_cu={x['ten']: x['to'] for x in cu}) for t, to, cu in thon])
        if to_doc:
            bo = M.MapSet(dia_ban_id=db.id, ma='bo', ten='Bộ', mau='#111111', thu_tu=0, chinh=True)
            bo2 = M.MapSet(dia_ban_id=db.id, ma='bo2', ten='Bộ', mau='#222222', thu_tu=1)
            p.add_all([bo, bo2])
            p.flush()
            for b, so in [(bo, t) for t in to_doc] + [(bo2, to_doc[0])]:
                sha, nd = BDT.pack_sheet({'to': so, 'loi': '', 'thua': []})
                p.add(M.MapSheet(bo_id=b.id, so_to=so, sha256=sha, noi_dung=nd, so_thua=0))
        tep = p.execute(select(M.FileRecord.id).order_by(M.FileRecord.id)).scalars().first()
        p.add_all([M.ScannedDossier(dia_ban_id=db.id, loai=lo, don_vi=dv, duong=du, tep_id=tep) for lo, dv, du in (
            ('gcn', 'Thôn A', 'M1/x.pdf'), ('gcn', 'Thôn A', 'M1/y.pdf'), ('gcn', 'thôn  a', 'M2/z.pdf'), ('gcn', 'Gợi Ý', 'G/1.pdf'),
            ('gcn', 'gợi  ý', 'H/1.pdf'), ('gcn', 'Con', 'C/1.pdf'), ('gcn', ' ', 'D/1.pdf'), ('gcn', 'Rời', 'r.pdf'), ('ddk', 'Đơn', 'E/1.pdf'),
            ('gcn', db.ma.split('/')[1].replace('_', ' '), 'F/1.pdf'))])
        db_id, ma = db.id, db.ma
    try:
        lech, rust = [], set()
        for ten in ('admin', 'nv'):
            for d in (f'/api/v1/quan-tri-dia-ban/to?dia_ban={ma}', '/api/v1/quan-tri-dia-ban/thon-moi-xa', f'/api/v1/dia-ban/{db_id}/cau-hinh-app'):
                a, b = may.py.get(d, headers=_h(may.nguoi[ten])), may.rs.get(d, headers=_h(may.nguoi[ten]))
                kq = so_cua.so(a, b) or (['byte'] if a.status_code == 200 and a.content != b.content and 'cau-hinh-app' not in d else [])
                lech += [(ten, d, kq)] if kq else []
                if b.headers.get('x-banin-cua') == 'rust':
                    rust.add((ten, d.split('?')[0].replace(str(db_id), '{id}')))
        assert not lech, lech
        if ca in ('xa_cu', 'mac_dinh', 'trong'):
            assert len(rust) == 6, rust
        nhuong = {'quy_doi_chu': ['to'], 'to_so': ['to', 'thon-moi-xa'], 'thon_doi_la': ['thon-moi-xa'], 'to_trung_so': ['thon-moi-xa']}
        for x in nhuong.get(ca, []):
            assert ('admin', f'/api/v1/quan-tri-dia-ban/{x}') not in rust, rust
    finally:
        with may.nha_may.begin() as p:
            http_that.cho_xoa_nhat_ky(p)
            p.execute(text('DELETE FROM nhat_ky WHERE dia_ban_id = :d'), {'d': db_id})
            p.execute(text('DELETE FROM dia_ban WHERE id = :d'), {'d': db_id})


_LA = ['gioi_han=1e2', 'gioi_han=%2B5', 'gioi_han=05', 'gioi_han=500', 'gioi_han=1', 'gioi_han=', 'bo_qua=99999999999999999', 'bo_qua=999999999999999999999',
       'truoc_id=0', 'truoc_id=-5', 'truoc_id=99999999999999999999', 'nguoi=00', 'nguoi=9223372036854775807', 'nguoi=9223372036854775808',
       'nguoi=%D9%A3', 'ngay=2026-11-3', 'ngay=%EF%BC%92026-11-03', 'ngay=0001-01-01', 'ngay=9999-12-31', 'ngay=2026-11-03%00', 'cua_toi=True',
       'cua_toi=yes', 'tu=%00', 'tu=%ZZ', 'tu=%C3%28', 'tu=%E2%80%A8', 'tu=%F0%9F%98%80', 'tu=' + 'ấ' * 60, 'tu=' + 'ấ' * 61, 'tim=%25%25',
       'tim=a%5C', 'tim=%F0%9F%98%80', 'tim=' + 'ấ' * 200, 'tim=' + 'ấ' * 201, 'sap=STT%00', 'sap=Di%E1%BB%87n%20t%C3%ADch&sap=STT', 'tab=',
       'thon=', 'theo=', 'giam=TRUE', 'canh_bao=on', 'ma=%E2%80%A8', 'ma=' + 'x' * 300, 'ma=' + 'x' * 301, 'loai=don&ma=%25', 'loai=don&ma=_',
       'loai=theo_doi&ma=1_1&tab=%00', 'bang=%25', 'bang=ra_soat.xlsx&bang=x', 'don_vi=%25', 'tien_to=%25', 'tien_to=%5C', 'sau=0',
       'sau=99999999999999999', 'ten_may=%20MAY-A%20', 'ten_may=' + 'a' * 150, 'dia_ban=%25', 't%69m=a', '=x', '&&', 'x']


@pytest.mark.parametrize('ten', ['admin', 'nv'])
def test_dau_vao_la_trung_ban_python(may, ten):
    """Tham số lạ (số lạ / quá lớn, ngày lạ, chữ điều khiển, %, unicode, lặp, biên độ dài): bản Rust trả trùng hoặc nhường Python, không 500
    của cửa."""
    db, dau = _id(may, M.Locality)[0], _h(may.nguoi[ten])
    ids = {k: _id(may, m) for k, m in (('phien_ocr', M.OcrSession), ('don', M.RegistrationForm), ('don_mo', M.OpenForm), ('tiep_nhan', M.IntakeDossier),
                                       ('theo_doi', M.ParcelTracking), ('nhat_ky', M.AuditLog), ('viec', M.Job), ('ra_soat_dong', M.ReviewRow))}
    bang = [re.compile('^' + re.escape(t).replace(r'\{id\}', r'\d+') + '$')
            for t in re.findall(r'tuyen!\(\s*"([^"]+)"', (GOC / 'rust/crates/may_chu/src/tuyen/mod.rs').read_text('utf-8'))]
    goc = sorted({p for d in so_cua.cac_tuyen([db], ids['viec'][:1], {k: v[:1] for k, v in ids.items()})
                  if not re.search(r'/(0|999999999)(/|$)', p := d.partition('?')[0]) and any(b.match(p) for b in bang)})
    assert len(goc) >= 40
    lech = []
    for d in goc:
        for q in _LA:
            # luồng sự kiện: thêm mot_lan để luồng đóng (không thì cả hai bản giữ kết nối mãi)
            b, kq = _hai(may, f'{d}?{q}' + ('&mot_lan=1' if d == '/api/v1/su-kien' else ''), dau)
            lech += [(d, q, kq)] if kq else []
            assert not (b.status_code >= 500 and b.headers.get('x-banin-cua') == 'rust'), (d, q)
    assert not lech, ' ; '.join(map(str, lech[:20]))


def _bo_trang(b):
    """Thân JSON bỏ khoảng trắng ngoài chuỗi — chữ trong chuỗi (cách thoát) giữ nguyên từng byte."""
    ra, trong, thoat = bytearray(), False, False
    for c in b:
        if trong:
            thoat, trong = (not thoat and c == 0x5C), trong and not (c == 0x22 and not thoat)
        elif c == 0x22:
            trong = True
        elif c in b' \t\r\n':
            continue
        ra.append(c)
    return bytes(ra)


def test_json_chu_dac_biet_trung_tung_byte(may):
    """Chữ điều khiển, \\u2028, ngoài BMP, nháy, gạch chéo trong JSONB và trong chữ bản Rust tự viết (json.dumps của ô nhật ký): trùng từng byte
    với JSONResponse của Python (ensure_ascii=False, không khoảng trắng)."""
    chu = 'a\x01\x08\x0b\x0c\x1f\x7f\t\n\r"\\/</script>  ﻿￿😀𝕏 ấ'
    gt = {chu: chu, 'ds': [chu, 1, -2, 12345678901234567890123, True, None, {'k': chu}], 'o': {'x': {'y': chu}}, '': '', 'ngay': {'ngay': chu}}
    db = _id(may, M.Locality)[0]
    with may.nha_may.begin() as p:
        nk = M.AuditLog(hanh_dong='sua', doi_tuong='quy_chu', doi_tuong_id=chu, dia_ban_id=db, truoc=gt, sau={**gt, 'moi': [chu]}, luot='luot-json')
        td = M.ParcelTracking(dia_ban_id=db, tab='THEO DÕI', ma_to_thua='json_1', thu_tu=9999, gia_tri={'Mã tờ-thửa': chu, 'Thông tin chủ': chu, 'x': gt},
                           khoa_tim='json')
        p.add_all([nk, td])
        p.flush()
        nk_id = nk.id
    try:
        for d in (f'/api/v1/nhat-ky/{nk_id}/chi-tiet', '/api/v1/nhat-ky?luot=luot-json', f'/api/v1/dia-ban/{db}/so-theo-doi?tim=json&gioi_han=500'):
            a, b = may.py.get(d, headers=_h(may.nguoi['admin'])), may.rs.get(d, headers=_h(may.nguoi['admin']))
            assert b.headers['x-banin-cua'] == 'rust' and a.status_code == b.status_code == 200, d
            assert _bo_trang(a.content) == _bo_trang(b.content), d        # JSONB chép nguyên văn mang khoảng trắng của PostgreSQL
    finally:
        with may.nha_may.begin() as p:
            http_that.cho_xoa_nhat_ky(p)
            p.execute(text("DELETE FROM theo_doi_thua WHERE ma_to_thua = 'json_1'"))
            p.execute(text("DELETE FROM nhat_ky WHERE luot = 'luot-json'"))


def _so_ban_do(may, ds, ten='admin'):
    """Gọi Python rồi Rust từng đường dẫn → (chỗ lệch như so_cua.so, thêm 'byte' khi hai thân 200 khác từng byte; số lượt Rust trả 200)."""
    lech, rust = [], 0
    for d in ds:
        a, b = may.py.get(d, headers=_h(may.nguoi[ten])), may.rs.get(d, headers=_h(may.nguoi[ten]))
        kq = so_cua.so(a, b) or (['byte'] if a.status_code == 200 and a.content != b.content else [])
        lech += [(ten, d, kq)] if kq else []
        rust += b.status_code == 200 and b.headers.get('x-banin-cua') == 'rust'
        assert not (b.status_code >= 500 and b.headers.get('x-banin-cua') == 'rust'), d
    return lech, rust


_BAN_DO_LA = ['to?so_to=+1+', 'to?so_to=%EF%BC%91', 'to?so_to=-1', 'to?so_to=1.0', 'to?so_to=%00', 'to?so_to=1&tdp=%00', 'to?so_to=1&tdp=' + 'x' * 200,
              'to?so_to=1&tdp=' + 'x' * 201, 'to?so_to=1&tdp=TDP%20M%E1%BB%99t&cach=hai_cap&bo_phu=vu_xa', 'to?so_to=1&bo_phu=bo_cu',
              'to?so_to=1&tdp=TDP%20Mo%CC%A3%CC%82t', 'nhieu-to?so_to=' + ',' * 2000, 'nhieu-to?so_to=' + ',' * 1999 + '1',
              'nhieu-to?so_to=1,1,1', 'nhieu-to?so_to=2&tdp=tdp%20hai', 'nhieu-to?so_to=%EF%BC%91', 'nhieu-to?so_to=1&cach=HAI_CAP',
              'nhieu-to?so_to=1,2&bo=vu_xa', 'nhieu-to?so_to=1,10&bo=sau_qh', 'nhieu-to?so_to=1&bo=cam_ly', 'nhieu-to?so_to=1&bo=khong',
              'nhieu-to?so_to=1&bo=bo_cu', 'nhieu-to?so_to=1&bo=%20vu_xa%20', 'nhieu-to?so_to=1&bo=%20', 'nhieu-to?so_to=10&bo=vu_xa',
              'nhieu-to?so_to=130,131&cach=hai_cap&bo=vu_xa', 'nhieu-to?so_to=1&cach=hai_cap&bo=vu_xa', 'nhieu-to?so_to=1&bo=' + 'x' * 61,
              'thua?so_to=1&ma=1_5a', 'thua?so_to=1&ma=1_5A', 'thua?so_to=1&ma=1%E2%80%8B_1', 'thua?so_to=1&ma=%EF%BC%91_1', 'thua?so_to=1&ma=1_01',
              'thua?so_to=1&ma=1_3', 'thua?so_to=1&ma=1_1&tdp=TDP%20M%E1%BB%99t', 'thua?so_to=10&ma=10_1', 'thua?so_to=1&ma=' + 'x' * 81,
              'tim-chu?q=%C3%9F', 'tim-chu?q=STRASSE', 'tim-chu?q=nguye%CC%82%CC%83n', 'tim-chu?q=%00', 'tim-chu?q=%C4%91', 'tim-chu?q=%25',
              'tim-chu?q=_', 'tim-chu?q=a%2Bb', 'tim-chu?q=%E2%80%A8', 'tim-chu?q=' + 'đ' * 100, 'tim-chu?q=%F0%9F%98%80', 'tim-chu?q=ngoai',
              'tim-chu?q=TAM', 'tim-chu?q=b%E1%BA%A3y', 'can-quy-chu?tdp=TDP%20HAI', 'can-quy-chu?tdp=x', 'dien-thoai?cach=hai_cap&bo=',
              'dien-thoai?bo=%20cam_ly%20', 'dien-thoai?bo=bo_cu', 'dien-thoai/to?so_to=1&cach=&bo=bo_cu', 'dien-thoai/to?so_to=1,1',
              'dien-thoai/to?so_to=301&cach=hai_cap', 'tong-quan?tdp=x']


@pytest.mark.parametrize('ten', ['admin', 'nv', 'nv2', 'nv3'])
def test_ban_do_trung_tung_byte_va_dau_vao_la(may, ten):
    """Tám tuyến bản đồ: mọi đường dẫn của so_cua + đầu vào lạ (chữ toàn khổ, NFD, ß, rỗng, %, quá dài, TDP lạ, bộ đã bỏ) trùng TỪNG BYTE
    với bản Python khi 200 (json.dumps / Response bytes), mã lỗi trùng khi không; nhân viên không quyền / chỉ xem như Python."""
    db = _id(may, M.Locality)
    ds = so_cua.cac_tuyen_ban_do(db) + [f'/api/v1/dia-ban/{db[0]}/ban-do/{d}' for d in _BAN_DO_LA]
    lech, rust = _so_ban_do(may, ds, ten)
    assert not lech, lech[:10]
    assert rust >= (30 if ten == 'admin' else 0)


def _ve_lai_to(p, db_id, ma_bo, so_to, thua):
    db = p.get(M.Locality, db_id)
    sha, nd = BDT.pack_sheet({'to': int(so_to), 'loi': '', 'thua': thua})
    return BDT.apply_sheet(p, db, ma_bo, so_to, sha, nd)


def test_ban_do_nho_dem_moi_duong_ghi_cua_python(may):
    """Nhớ đệm của cửa (dữ liệu ghép theo mốc, Bước 1 theo mốc, thân từng tờ theo dấu) sau mỗi đường ghi của bản Python ở tiến trình
    khác: lưu quy chủ trên thẻ thửa (qua cửa → Python; thửa trong / ngoài danh sách, TDP đang chọn), máy quản trị đẩy lại tờ khác sha256,
    đổi tên / màu bộ, sửa tờ của thôn, đổi bảng quy đổi tờ (cách xem 2 cấp), đẩy lại nguyên Bước 1 + quy chủ, đổi họ tên người sửa, bỏ
    một TDP — lượt đọc ngay sau trùng từng byte với Python."""
    db = _id(may, M.Locality)[0]
    ds = so_cua.cac_tuyen_ban_do([db]) + [f'/api/v1/dia-ban/{db}/ban-do/{d}' for d in _BAN_DO_LA]
    h = _h(may.nguoi['admin'])
    with may.nha_may.begin() as p:                                              # test trước có thể đã đổi bộ chính
        p.execute(update(M.MapSet).where(M.MapSet.ma.in_(('cam_ly', 'sau_qh'))).values(chinh=M.MapSet.ma == 'cam_ly'))
    nen = {d: may.rs.get(d, headers=h).content for d in ds}                     # nhớ đệm của cửa đã nóng
    lech, doi = [], set()

    def kiem(buoc):
        lo, _ = _so_ban_do(may, ds)
        lech.extend((buoc, *x) for x in lo)
        doi.update(d for d in ds if may.rs.get(d, headers=h).content != nen[d])

    def quy_chu(ma, so_to, o, tdp=''):
        q = f'so_to={so_to}&ma={ma}&tdp={tdp}'
        goc = may.py.get(f'/api/v1/dia-ban/{db}/ban-do/thua?{q}', headers=h).json()['o']
        r = may.rs.put(f'/api/v1/dia-ban/{db}/ban-do/quy-chu', headers=h, json={'so_to': so_to, 'ma': ma, 'gia_tri': o, 'goc': goc, 'tdp': tdp})
        assert r.status_code == 200 and r.json()['da_luu'], r.text

    quy_chu('1_1', '1', {'chu': 'Tên Sửa Một'})
    kiem('quy chủ trong danh sách')
    quy_chu('1_1', '1', {'chu': 'Tên Sửa Lần Hai', 'ghi_chu': 'g2'})
    kiem('quy chủ lần hai')
    quy_chu('1_3', '1', {'chu': 'Ngoài Ba'})
    kiem('quy chủ ngoài danh sách')
    quy_chu('1_2', '1', {'ghi_chu': 'ghi TDP Hai'}, 'TDP Hai')
    kiem('quy chủ theo TDP')
    with may.nha_may.begin() as p:
        w = [[-0.0, 0.0], [0, -0.0], [1e-7, 21], [106.10000000000001, 1e16]]
        assert _ve_lai_to(p, db, 'cam_ly', '2', [
            {'so_thua': 1, 'so_khac': [3, 'b'], 'dien_tich': -0.0, 'dien_tich_tinh': 1e-7, 'chu': 'Vẽ Lại', 'vn2000': [[0, 0], [5, 0], [5, 5]],
             'wgs84': w, 'tam': [0, -0.0]},
            {'so_thua': 9, 'chu': None, 'vn2000': [[9, 9], [10, 9], [10, 10]], 'wgs84': [[106.2, 21.1], [106.3, 21.1], [106.3, 21.2]],
             'tam': [106.25, 21.15], 'dien_tich': 123456789012345, 'dien_tich_tinh': 2.5e-320}]) == 'sua'
    kiem('đẩy lại tờ')
    with may.nha_may.begin() as p:
        p.execute(update(M.MapSet).where(M.MapSet.ma == 'vu_xa').values(ten='Vũ Xá mới', mau='#123456'))
        p.execute(update(M.MapSet).where(M.MapSet.ma == 'cam_ly').values(ten='Cẩm Lý "mới"'))
    kiem('đổi tên / màu bộ')
    with may.nha_may.begin() as p:
        p.execute(update(M.Hamlet).where(M.Hamlet.dia_ban_id == db, M.Hamlet.ten == 'Zeta').values(to_ban_do=['1', '2', '130']))
    kiem('sửa tờ của thôn')
    with may.nha_may.begin() as p:
        d = p.get(M.Locality, db)
        d.cau_hinh = {**(d.cau_hinh or {}), 'quy_doi_to': {'xa_moi': 'Cẩm Lý', 'xa_cu': [
            {'ten': 'Cẩm Lý', 'to_tu': 1, 'to_den': 250, 'cong': 0}, {'ten': 'Vũ Xá', 'to_tu': 1, 'to_den': 47, 'cong': 300, 'to_doi_thua': [301]}]}}
    kiem('đổi bảng quy đổi tờ')
    with may.nha_may.begin() as p:
        dong = p.execute(select(M.ParcelClassification.tdp, M.ParcelClassification.phien, M.ParcelClassification.ma_to_thua, M.ParcelClassification.gia_tri)
                         .where(M.ParcelClassification.dia_ban_id == db).order_by(M.ParcelClassification.thu_tu_tdp, M.ParcelClassification.id)).all()
        cac = {}
        for t, ph, ma, gt in dong:
            cac.setdefault(t, {'tdp': t, 'phien': ph, 'dong': {}})['dong'][ma] = gt
        qc = dict(p.execute(select(M.ParcelOwnerAssignment.ma_to_thua, M.ParcelOwnerAssignment.gia_tri).where(M.ParcelOwnerAssignment.dia_ban_id == db)).all())
        BDT.apply_classification(p, p.get(M.Locality, db), list(cac.values()), qc)
    kiem('đẩy lại nguyên Bước 1 (id mới, nội dung cũ)')
    with may.nha_may.begin() as p:
        cac['TDP Một']['dong']['1_1'] = {**cac['TDP Một']['dong']['1_1'], 'Tên chủ': 'Bước 1 Mới', 'Sheet nguồn': 'Đất ở - Chưa có chủ'}
        qc['1_7'] = {'TDP': 'TDP Một', 'Phiên': 'p1', 'Tên chủ': 'Máy Quản Trị', 'Thời điểm': '2030-01-01 00:00:00'}
        BDT.apply_classification(p, p.get(M.Locality, db), list(cac.values()), qc)
    kiem('đẩy lại Bước 1 + quy chủ khác')
    with may.nha_may.begin() as p:
        p.execute(update(M.User).where(M.User.id == may.nguoi['admin']['nd']).values(ho_ten='Tên Người Sửa Mới'))
    kiem('đổi họ tên người sửa')
    with may.nha_may.begin() as p:
        p.execute(delete(M.ParcelClassification).where(M.ParcelClassification.dia_ban_id == db, M.ParcelClassification.tdp == 'TDP Hai'))
    kiem('bỏ một TDP')
    assert not lech, lech[:10]
    assert len(doi) >= 20                                                       # các lượt ghi thật sự đổi trả lời


def test_khoa_sa_fastapi_bo_thi_nhuong(may):
    """FastAPI (jsonable_encoder) bỏ mọi khóa dict bắt đầu bằng `_sa` ở mọi tầng: JSONB / mã dòng / mã bộ mang khóa đó thì trả lời vẫn trùng."""
    db = _id(may, M.Locality)[0]
    with may.nha_may.begin() as p:
        p.add_all([M.AuditLog(hanh_dong='sua', doi_tuong='khac', dia_ban_id=db, truoc={'_sach': 1}, sau={'a': {'_sau': [1]}, '_s': 2}, luot='luot-sa'),
                   M.MapSet(dia_ban_id=db, ma='_sa1', ten='_sa1', mau='#000', thu_tu=9)])
        p.flush()
        nk = p.execute(select(M.AuditLog.id).where(M.AuditLog.luot == 'luot-sa')).scalar()
    try:
        for d in ('/api/v1/nhat-ky?luot=luot-sa', f'/api/v1/nhat-ky/{nk}/chi-tiet', f'/api/v1/dia-ban/{db}/quan-tri-ban-do/bo'):
            b, kq = _hai(may, d, _h(may.nguoi['admin']))
            assert kq == [] and b.status_code == 200, (d, kq)
    finally:
        with may.nha_may.begin() as p:
            http_that.cho_xoa_nhat_ky(p)
            p.execute(text("DELETE FROM nhat_ky WHERE luot = 'luot-sa'"))
            p.execute(text("DELETE FROM bo_ban_do WHERE ma = '_sa1'"))


def test_so_lon_khach_ngat_giua_chung_khong_ro_ket_noi(may):
    """Sổ theo dõi 30.000 dòng: sắp / lọc trùng bản Python; khách ngắt giữa chừng nhiều lần thì bể kết nối của cửa (2 kết nối) không rò —
    yêu cầu sau vẫn do bản Rust trả lời."""
    import concurrent.futures
    db = _id(may, M.Locality)[6]
    with may.nha_may.begin() as p:
        http_that.cho_xoa_nhat_ky(p)                 # không ghi 30.000 dòng lịch sử
        p.execute(text("""INSERT INTO theo_doi_thua (dia_ban_id, tab, ma_to_thua, thu_tu, gia_tri, khoa_tim, da_nop_gcn, da_nop_don)
                          SELECT :db, 'THEO DÕI', 'l_' || i, i, jsonb_build_object('Mã tờ-thửa', 'l_' || i, 'Thông tin chủ', 'Ông ' || (i * 7919 % 30011),
                                 'Diện tích', ((i * 31) % 997)::text || ',5', 'Số tờ bản đồ', (i % 40)::text,
                                 'Tình trạng cấp GCN', CASE WHEN i % 13 = 0 THEN 'Chưa cấp' ELSE '' END), 'goc ' || i, i % 3 = 0, i % 5 = 0
                            FROM generate_series(1, 30000) i"""), {'db': db})
    try:
        cua = may.bat_cua(BANIN_CUA_SO_KET_NOI='2')
        dau = _h(may.nguoi['admin'])
        goc = f'/api/v1/dia-ban/{db}/so-theo-doi'
        for q in ('?sap=Th%C3%B4ng+tin+ch%E1%BB%A7&giam=true&gioi_han=500', '?canh_bao=true&gioi_han=50&bo_qua=100', '?sap=Di%E1%BB%87n+t%C3%ADch&bo_qua=29990',
                  '?gcn=%C4%90%C3%A3+n%E1%BB%99p&tim=goc+1&sap=STT&giam=1'):
            a, b = may.py.get(goc + q, headers=dau), http_that.goi('GET', cua.goc + goc + q, headers={**dau, **so_cua.CUNG_HOST}, timeout=60)
            assert b.headers.get('x-banin-cua') == 'rust' and so_cua.so(a, b) == [], q

        def ngat(_):
            try:
                http_that.goi('GET', cua.goc + goc + '?sap=Th%C3%B4ng+tin+ch%E1%BB%A7&gioi_han=500', headers=dau, timeout=0.02)
            except httpx.TimeoutException:
                pass
        with concurrent.futures.ThreadPoolExecutor(8) as tp:
            list(tp.map(ngat, range(24)))
        het = time.monotonic() + 30
        while (r := http_that.goi('GET', cua.goc + goc + '?gioi_han=1', headers=dau, timeout=30)).headers.get('x-banin-cua') != 'rust' and time.monotonic() < het:
            time.sleep(0.5)
        assert r.headers.get('x-banin-cua') == 'rust' and r.json()['tong'] == 30000
    finally:
        with may.nha_may.begin() as p:
            http_that.cho_xoa_nhat_ky(p)
            p.execute(text('DELETE FROM theo_doi_thua WHERE dia_ban_id = :db'), {'db': db})


def test_tuyen_qua_15_giay_thi_nhuong_python(may):
    """Bảng sổ theo dõi bị khóa 17 giây: bản Rust bỏ ở giây 15, Python trả lời (sau khi khóa nhả); bể kết nối vẫn dùng được."""
    import threading
    cua = may.bat_cua(BANIN_CUA_SO_KET_NOI='1')
    duong = f'{cua.goc}/api/v1/dia-ban/{_id(may, M.Locality)[0]}/so-theo-doi'
    dau = {**_h(may.nguoi['admin']), **so_cua.CUNG_HOST}
    da_khoa = threading.Event()

    def khoa():
        with may.nha_may.begin() as p:
            p.execute(text('LOCK TABLE theo_doi_thua IN ACCESS EXCLUSIVE MODE'))
            da_khoa.set()
            time.sleep(17)
    t = threading.Thread(target=khoa)
    t.start()
    try:
        da_khoa.wait(10)
        bat_dau = time.monotonic()
        r = http_that.goi('GET', duong, headers=dau, timeout=60)
        assert r.status_code == 200 and 'x-banin-cua' not in r.headers and time.monotonic() - bat_dau >= 15
        nhat_ky = cua.nhat_ky.read_text('utf-8')
        assert 'so-theo-doi nhường Python: quá giờ' in nhat_ky or 'so-theo-doi nhường Python: CSDL — SQLSTATE 57014' in nhat_ky
    finally:
        t.join()
    assert http_that.goi('GET', duong, headers=dau, timeout=60).headers.get('x-banin-cua') == 'rust'


def test_phien_ocr_don_vi_la_thi_nhuong_python(may):
    """Manifest có đơn vị không phải chữ: bản Rust không đoán."""
    b, kq = _hai(may, f'/api/v1/dia-ban/{_id(may, M.Locality)[0]}/phien-ocr', _h(may.nguoi['admin']))
    assert kq == [] and b.status_code == 200 and 'x-banin-cua' not in b.headers
    with may.nha_may.begin() as p:
        p.execute(update(M.OcrSession).where(M.OcrSession.ma == 'ocr_so').values(manifest={'don_vi': 'Số'}))
    b, kq = _hai(may, f'/api/v1/dia-ban/{_id(may, M.Locality)[0]}/phien-ocr', _h(may.nguoi['admin']))
    assert kq == [] and b.headers['x-banin-cua'] == 'rust'
    assert [b['ten'] for b in b.json()[-1]['bang']] == ['ra_soat.xlsx', 'zz.xlsx', 'Ấ.xlsx']


@pytest.mark.parametrize('dau', [
    {}, {'Authorization': ''}, {'Authorization': 'Bearer'}, {'Authorization': 'Bearer sai'}, {'Authorization': 'Basic x'},
    {'Origin': NGUON_APP}, {'Origin': NGUON_LA}, {'X-BaNin-Ban': '99'}, {'X-BaNin-Ban': 'x'}, {'X-BaNin-Ban': ''},
], ids=str)
def test_chua_dang_nhap_va_header(may, dau):
    for d in ('/api/v1/toi', '/api/v1/web/ban', f'/api/v1/dia-ban/{_id(may, M.Locality)[0]}/viec'):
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


def test_ma_yeu_cau_cua_chuyen_sang_python(may):
    """PC-1: tuyến do bản Rust trả lời và tuyến chuyển sang Python mang header X-Request-Id như Python (so_cua._lech_ma: giữ mã hợp lệ
    người gọi gửi, mã lạ thì sinh); cửa sinh mã rồi chuyển sang Python — dòng `yêu cầu chậm` của cả hai bản cùng một mã, không ghi truy vấn."""
    dau = _h(may.nguoi['admin'])
    for gui in ('so-cua.1_A', 'x' * 65, 'a b', None):
        for d, rust in (('/api/v1/toi', True), ('/api/v1/web/ban', True), ('/api/v1/khong-co', False)):
            b, kq = _hai(may, d, {**dau, **({'X-Request-Id': gui} if gui else {})})
            assert kq == [] and (b.headers.get('x-banin-cua') == 'rust') == rust, (d, gui, kq)
            assert (b.headers['x-request-id'] == gui) == (gui == 'so-cua.1_A'), (d, gui)
    ch = dataclasses.replace(may.cau_hinh, cham_ms=1)
    cua = Cua(may.cum.cong(ch), {**http_that.bien_may_chu(ch, may.tm), 'BANIN_CUA_TAT': 'python *'}, may.tm / 'cua_ma_yeu_cau.log')
    may.ds_cua.append(cua)
    r = http_that.goi('GET', cua.goc + '/api/v1/toi?bi_mat=Nguyen', headers={**dau, **so_cua.CUNG_HOST}, timeout=60)
    ma = r.headers['x-request-id']
    assert r.status_code == 200 and 'x-banin-cua' not in r.headers and re.fullmatch('[0-9a-f]{16}', ma), r.headers
    dong = f'yêu cầu chậm .* ms · GET /api/v1/toi → 200 · mã {ma}'
    het = time.monotonic() + 10
    while not any(re.search(dong, p.read_text('utf-8', 'replace')) for p in may.tm.glob('may_chu_*.log')) and time.monotonic() < het:
        time.sleep(0.1)
    py = [p.read_text('utf-8', 'replace') for p in may.tm.glob('may_chu_*.log')]
    assert any(re.search(dong, t) for t in py), 'Python không ghi cùng mã yêu cầu'
    assert re.search('cửa: ' + dong, cua.nhat_ky.read_text('utf-8'))
    assert not any('bi_mat' in t or 'Nguyen' in t for t in [*py, cua.nhat_ky.read_text('utf-8')])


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
    ('tho', '/api/v1/toi', 240, 3650 * 86400), ('tho', '/api/v1/toi', 240, 90 * 86400 - 1800),    # khóa thợ (BM-6): 10 năm rút về 90 ngày; vừa gia hạn: thôi
    ('khoa', '/api/v1/toi', 3600, 5000),                                                # người bị khóa: không ghi
    ('web', '/api/v1/viec/999999999', 3600, 5000), ('web', '/api/v1/quan-tri/nguoi-dung', 3600, 5000),    # 404, 403: hủy cả lệnh ghi
    ('web', '/api/v1/dia-ban/999999999/viec', 3600, 5000),
    ('dt', '/api/v1/dia-ban', 3600, 5000), ('dt_web', '/api/v1/dia-ban', 240, 5000),    # phiên điện thoại: gia hạn 72 giờ (cả app)
    ('dt', '/api/v1/dia-ban', 3600, 72 * 3600 - 1800), ('dt', '/api/v1/toi', 3600, 5000),   # chưa tới một giờ: thôi; ngoài bảng: 403, không ghi
    ('cai', '/api/v1/toi', 3600, 5000), ('cai', '/api/v1/quan-tri/may-tho', 3600, 5000),   # phiên của mã cài máy thợ: ngoài bảng 403
])
@pytest.mark.parametrize('dau', [{}, {'X-BaNin-Ban': '107'}], ids=['', 'co_ban'])
def test_ghi_csdl_khi_xac_thuc_trung_ban_python(may, ten, duong, dung_cuoi, het_han, dau):
    x = may.nguoi[ten]
    ra = []
    for kh in (may.py, may.rs):
        _dat(may, x, dung_cuoi, het_han)
        tl = kh.get(duong, headers={**_h(x), **dau})
        ra.append((tl.status_code, _doc(may, x)))
        if tl.status_code == 200 and duong == '/api/v1/toi':        # trả lời mang giá trị SAU khi ghi
            assert tl.json()['thiet_bi']['ban_app'] == ra[-1][1][1]
    assert ra[0] == ra[1]
    _dat(may, x, 0, 5000)


# ------------------------------------------------------------------------------------------------------------ công tắc, đường lùi
def test_cong_tac_tung_tuyen_khong_phai_khoi_dong_lai(may):
    tep = may.tm / 'cua_tuyen.txt'
    cua = may.bat_cua(BANIN_CUA_TUYEN=str(tep))

    def ai(d):
        r = http_that.goi('GET', cua.goc + d, headers=_h(may.nguoi['admin']))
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
    r = http_that.goi('GET', cua.goc + '/api/v1/web/ban')
    assert r.json() == may.py.get('/api/v1/web/ban').json() and 'x-banin-cua' not in r.headers
    het = time.monotonic() + 5
    while 'LỆCH GET /api/v1/web/ban: $.ban_web' not in (nk := cua.nhat_ky.read_text('utf-8')) and time.monotonic() < het:
        time.sleep(0.05)
    assert 'LỆCH GET /api/v1/web/ban: $.ban_web' in nk and r.json()['ban_web'] not in nk


def test_che_do_so_khong_ghi_csdl(may):
    cua = may.bat_cua(BANIN_CUA_TAT='so *')
    x = may.nguoi['web']
    _dat(may, x, 3600, 5000)
    assert http_that.goi('GET', cua.goc + '/api/v1/toi', headers=_h(x)).status_code == 200        # Python ghi như thường
    assert _doc(may, x)[0] == 0


def test_mat_csdl_thi_nhuong_python(may):
    """Cửa không nối được CSDL (sai mật khẩu / CSDL không có): mọi tuyến vẫn trả lời, do Python."""
    cua = may.bat_cua(TRUNG_TAM_DB_URL='postgresql+psycopg://khong:co@127.0.0.1:1/khong_co')
    r = http_that.goi('GET', cua.goc + '/api/v1/toi', headers=_h(may.nguoi['admin']), timeout=30)
    assert r.status_code == 200 and 'x-banin-cua' not in r.headers
    assert 'GET /api/v1/toi nhường Python' in cua.nhat_ky.read_text('utf-8')


def test_so_theo_doi_bao_da_noi_drive_theo_cau_hinh(may):
    """Python: app.state.drive_store có khi đặt TRUNG_TAM_KHO_DRIVE_TOKEN (ung_dung.create_app)."""
    duong = f'/api/v1/dia-ban/{_id(may, M.Locality)[0]}/so-theo-doi'
    for token, mong in (('x.json', True), ('', False)):
        r = http_that.goi('GET', may.bat_cua(TRUNG_TAM_KHO_DRIVE_TOKEN=token).goc + duong, headers=_h(may.nguoi['nv']))
        assert r.json()['google_sheet'] is mong and r.headers['x-banin-cua'] == 'rust'


def test_so_theo_doi_google_sheet_chi_xet_token_ca_khi_chua_dat_kho_tep(may, engine_thu):
    """Rà soát 28/11/2026: `google_sheet` của sổ theo dõi = `_co_drive` của routers/so_theo_doi.py — chỉ xét token Drive
    (app.state.drive_store), không xét kho tệp (khác tab Báo cáo ngày: token VÀ kho tệp — test_cua_rust_bao_cao_ngay_bo.py). So hai bản
    khi chưa đặt kho tệp: bản Python dựng trong tiến trình với cùng cấu hình, cửa Rust với cùng biến."""
    from dataclasses import replace

    from fastapi.testclient import TestClient

    from trung_tam.ung_dung import create_app
    duong = f'/api/v1/dia-ban/{_id(may, M.Locality)[0]}/so-theo-doi'
    for token in ('x.json', ''):
        app = create_app(replace(may.cau_hinh, file_store='', drive_token=token), engine_thu)
        with TestClient(app, headers=so_cua.CUNG_HOST) as kh:
            py = kh.get(duong, headers=_h(may.nguoi['nv']))
        rs = http_that.goi('GET', may.bat_cua(TRUNG_TAM_KHO_DRIVE_TOKEN=token, TRUNG_TAM_KHO_TEP='').goc + duong, headers=_h(may.nguoi['nv']))
        assert py.status_code == rs.status_code == 200 and rs.headers['x-banin-cua'] == 'rust'
        assert py.json()['google_sheet'] is rs.json()['google_sheet'] is bool(token)


def test_bang_hang_khop_ban_python():
    """src/bang_py.rs sinh từ mã Python; bảng ở Python đổi thì sinh lại: python -X utf8 rust/crates/may_chu/bang_py.py"""
    import importlib.util
    spec = importlib.util.spec_from_file_location('bang_py', GOC / 'rust/crates/may_chu/bang_py.py')
    bang = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(bang)
    assert bang.TEP.read_text('utf-8') == bang.noi_dung()


def test_hang_so_chep_tay_khop_ban_python():
    """Hằng số các tuyến Rust chép tay (không qua bang_py.py) bằng giá trị bên Python."""
    from trung_tam import lich_su_doc, may_tho, nhat_ky_xem, tiep_nhan
    from trung_tam.routers import don_dkdd
    tuyen = GOC / 'rust/crates/may_chu/src/tuyen'

    def hang(tep, ten):
        return re.search(rf'const {ten}: [^=]+= ([^;]+);', (tuyen / tep).read_text('utf-8'))[1]
    for tep, ten, gt in (('lich_su.rs', 'SO_DONG_TRANG', lich_su_doc.ROW_COUNT_PAGE), ('lich_su.rs', 'CHU_TOI_DA', lich_su_doc.MAX_CHARS),
                         ('lich_su.rs', 'DONG_DA_XOA_TOI_DA', lich_su_doc.DELETED_ROW_MAXIMUM), ('nhat_ky.rs', 'TRAN_CHI_TIET', nhat_ky_xem.CAP_DETAIL),
                         ('tho.rs', 'PHUT_HOAT_DONG', may_tho.MINUTE_ACTIVITY), ('don.rs', 'ID_MAY_QUAN_TRI', don_dkdd.ADMIN_MACHINE_ID)):
        assert hang(tep, ten) == str(gt), ten
    for tep, ten, gt in (('don.rs', 'MA_KHACH_MAY', don_dkdd.ADMIN_MACHINE_CLIENT_PREFIX), ('don.rs', 'TEN_MAY_QUAN_TRI', don_dkdd.ADMIN_MACHINE_NAME)):
        assert hang(tep, ten) == f'"{gt}"', ten
    assert re.findall(r'"([^"]+)"', hang('tiep_nhan.rs', 'CHO')) == list(tiep_nhan.WAIT)
    from trung_tam.csdl import escape_like
    # #1031: tiền tố thoát _ của LIKE kèm ESCAPE, như startswith(autoescape=True) bên Python
    mau = escape_like(don_dkdd.ADMIN_MACHINE_CLIENT_PREFIX).replace('\\', '\\\\')   # trong chuỗi Rust, mỗi dấu chéo viết gấp đôi
    assert f"LIKE '{mau}%' ESCAPE '\\\\'" in (tuyen / 'don.rs').read_text('utf-8')
    assert re.findall(r'"([^"]+)"', re.search(r'contains\(&trang_thai\.as_str\(\)\)', (tuyen / 'tho.rs').read_text('utf-8')) and
                      re.search(r'\[("cho", "dang_lam")\]', (tuyen / 'tho.rs').read_text('utf-8'))[1]) == list(__import__('trung_tam.viec').viec.DANG_MO)


def test_bang_dia_chi_2_cap_khop_config():
    """rust/crates/may_chu/src/tuyen/dia_ban.rs DIA_CHI_2_CAP chép từ scripts/config.py."""
    from trung_tam import ra_soat
    ra_soat.error()
    import config
    rs = (GOC / 'rust/crates/may_chu/src/tuyen/dia_ban.rs').read_text('utf-8')
    hang = re.search(r'const DIA_CHI_2_CAP:[^=]*=\s*\[(.*?)\];', rs, re.S)[1]
    assert re.findall(r'\("([^"]+)", "([^"]+)", "([^"]+)"\)', hang) == [(m, c['xa_moi'], c['tinh_moi']) for m, c in config.ADDRESS_2_LEVEL.items()]
    # ban_do.rs: QUY_DOI_TO, BAN_DO_BO_MAU chép từ config.py
    rs = (GOC / 'rust/crates/may_chu/src/tuyen/ban_do.rs').read_text('utf-8')
    assert json.loads(re.search(r'const QUY_DOI_TO: &str = r#"(.*?)"#;', rs)[1]) == config.SHEET_CONVERSION
    assert re.findall(r'"(#[0-9a-f]{6})"', re.search(r'const BAN_DO_BO_MAU:[^=]*=\s*\[(.*?)\];', rs, re.S)[1]) == config.MAP_SET_COLORS
