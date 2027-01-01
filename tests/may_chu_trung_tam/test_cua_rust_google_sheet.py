"""Nút Mở trên Google Sheets + hộp Chia sẻ qua cửa Rust (rust/crates/may_chu/src/tuyen_ghi/google_sheet.rs) đúng như máy chủ Python —
Sổ theo dõi theo thôn (routers/so_theo_doi.py), Báo cáo ngày (routers/tien_do_bao_cao_ngay.py), Danh sách phân loại (routers/tho.py,
buoc-1/google-sheet). Không gọi Google thật: cả hai bản nối cùng máy chủ Google giả (google_gia.py — Drive v3 + quyền chia sẻ + token);
bản Python qua GOOGLE_GIA (may_chu_thu.py vá requests), cửa qua BANIN_GOOGLE_GOC_THU.

Cách so như test_cua_rust_ghi.py: chạy lần lượt Python rồi cửa (`rust ghi *`) trên cùng CSDL thử, gieo lại và dựng lại Drive giả mỗi lần,
cùng chuỗi yêu cầu; so mã, header, thân (trùng từng byte sau khi đổi id file Drive ra tên), ảnh mọi bảng (nhật ký, sheet_nho,
phan_loai_da_mo…), trạng thái Drive cuối, quyền chia sẻ cuối, túi yêu cầu Drive (bỏ /token), nội dung từng Sheet ô từng ô. Ca phải nhường
nằm trong chuỗi với mong = 'python': file không còn trên đĩa kho tệp, email có sigma hoa. Phường (Sheet chữ TDP, #1677) bản Rust làm. Dữ liệu giả, không PII."""

import functools
import io
import re

import httpx
import openpyxl
import pytest
from sqlalchemy import text

from trung_tam import mo_hinh as M
from trung_tam.cau_hinh import Config

from . import google_gia as GG
from . import http_that, so_cua
from .test_cua_rust import Cua, _nhi_phan
from .test_cua_rust_ghi import GIO, B, _anh, _bo_dem, _dien, _gieo, _so_anh, _tra_bo_dem, sessionmaker_
from .test_drive_sheet_rust import _sha, _xlsx
from .test_kho_drive_rust import he_thong

pytestmark = pytest.mark.nhieu_ket_noi

S = '/api/v1/dia-ban/{%s}/so-theo-doi'
BC = '/api/v1/dia-ban/{%s}/bao-cao-ngay'
PL = '/api/v1/dia-ban/{%s}/buoc-1/google-sheet'
S0, BC0, PL0 = S % 'db0', BC % 'db0', PL % 'db0'
TEN_SO = 'Sổ theo dõi theo thôn — Cẩm Lý'
FILE_BCN = 'bao_cao_ngay/BAO_CAO_CONG_VIEC.xlsx'
LOI_403 = (403, {'error': {'errors': [{'reason': 'insufficientFilePermissions'}], 'code': 403}})
LOI_401 = (401, {'error': {'errors': [{'reason': 'authError'}], 'code': 401}})


class May:
    pass


def _cum(m, cau_hinh, google):
    """Máy chủ Python của cấu hình (Google giả qua biến GOOGLE_GIA lúc bật) + cửa trước nó."""
    with pytest.MonkeyPatch.context() as mp:
        if google:
            mp.setenv('GOOGLE_GIA', m.dia)
        cong = m.cum.cong(cau_hinh)
    bien = {**http_that.bien_may_chu(cau_hinh, m.tm), 'BANIN_CUA_TAT': 'rust ghi *', 'BANIN_GOOGLE_GOC_THU': m.dia}
    cua = Cua(cong, bien, m.tm / f'cua_{len(m.ds_cua)}.log')
    m.ds_cua.append(cua)
    return (httpx.Client(base_url=f'http://127.0.0.1:{cong}', headers=so_cua.CUNG_HOST, timeout=120, limits=httpx.Limits(max_keepalive_connections=20, keepalive_expiry=1.0)),
            httpx.Client(base_url=cua.goc, headers=so_cua.CUNG_HOST, timeout=120, limits=httpx.Limits(max_keepalive_connections=20, keepalive_expiry=1.0)))


@pytest.fixture(scope='module')
def may_gs(engine_thu, url_thu, tmp_path_factory):
    if not _nhi_phan():
        pytest.skip('chưa dựng nhị phân banin-may-chu (cargo build trong rust/)')
    if http_that.bat():
        pytest.skip('chế độ HTTP thật dùng máy chủ khác')
    tm = tmp_path_factory.mktemp('cua_rust_gs')
    dist = tm / 'dist'
    dist.mkdir()
    (dist / 'index.html').write_text('<html></html>', encoding='utf-8')
    m = May()
    m.tm, m.engine, m.ten, m.kho = tm, engine_thu, http_that.kiem_csdl_thu(url_thu), tm / 'kho'
    m.kho.mkdir()
    m.dr = GG.Drive()
    sv = GG.may_chu(m.dr)
    m.dia = f'http://127.0.0.1:{sv.server_address[1]}'
    token = GG.token(tm / 'token.json')
    m.cum, m.ds_cua, kh = http_that.CumMayChu(tm), [], []
    bo_dem_dau = _bo_dem(engine_thu)
    try:
        ch = Config(db_url=url_thu, web_dist=str(dist), old_web_dist=str(dist), file_store=str(m.kho), drive_token=str(token))
        m.py, m.rs = _cum(m, ch, True)
        # không nối Drive (không token), có / không kho tệp
        m.py_kd, m.rs_kd = _cum(m, Config(db_url=url_thu, web_dist=str(dist), old_web_dist=str(dist), file_store=str(m.kho)), False)
        kh = [m.py, m.rs, m.py_kd, m.rs_kd]
        yield m
    finally:
        for k in kh:
            k.close()
        for c in m.ds_cua:
            c.dong()
        m.cum.dong()
        sv.shutdown()
        http_that.don_bang(engine_thu, m.ten)
        _tra_bo_dem(engine_thu, bo_dem_dau)


def _kho(m, nd):
    s = _sha(nd)
    f = m.kho / s[:2] / s[2:4] / s
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_bytes(nd)
    return s


@functools.cache
def _xlsx_bcn():
    """Một lần cho cả module: openpyxl ghi giờ tạo vào gói — hai lần gieo phải cùng byte (cùng sha256 trong bảng tep)."""
    wb = openpyxl.Workbook()
    wb.active.title = 'TỔNG HỢP'
    wb.active.append(['BÁO CÁO CÔNG VIỆC'])
    wb.active.append(['Kỳ theo dõi: tháng 11'])
    b = io.BytesIO()
    wb.save(b)
    return b.getvalue()


@functools.cache
def _xlsx_pl():
    return _xlsx({'NN - Có chủ': [('3_1', 'Ông A', None), ('3_2', None, 'Bà B')], 'Đất ở': [('3_4', None, None)]})


def _doi(x, bang):
    """Thay chuỗi theo bảng (giá trị lồng trong list / tuple / dict / chuỗi JSON)."""
    if isinstance(x, str):
        for k, v in bang.items():
            x = x.replace(k, v)
        return x
    if isinstance(x, (list, tuple)):
        return type(x)(_doi(v, bang) for v in x)
    if isinstance(x, dict):
        return {k: _doi(v, bang) for k, v in x.items()}
    return x


def _tep(p, m, db_id, duong, nd, tren_dia=True):
    s = _kho(m, nd) if tren_dia else _sha(nd)
    t = M.FileRecord(sha256=s, co=len(nd))
    p.add(t)
    p.flush()
    p.add(M.LocalityFile(dia_ban_id=db_id, duong=duong, tep_id=t.id))


def _so(p, db_id, dong):
    for i, (ma, gcn, don, them) in enumerate(dong):
        to, thua = ma.split('_')
        p.add(M.ParcelTracking(dia_ban_id=db_id, tab='THEO DÕI', ma_to_thua=ma, thu_tu=i, khoa_tim='', da_nop_gcn=gcn, da_nop_don=don,
                            gia_tri={'Mã tờ-thửa': ma, 'Số tờ bản đồ': to, 'Số thứ tự thửa đất': thua, **them}))


def _gieo_gs(m):
    """_gieo + Drive giả mới. db0 (Cẩm Lý, cấp Xã; thôn Alpha tờ 3 + thôn cũ, Beta): sổ theo dõi, file Báo cáo ngày, danh sách phân loại
    phiên p1 (+ quy chủ, hồ sơ của sổ); Sheet sổ theo dõi đã có trên Drive với dấu cũ, sheet_nho của Báo cáo ngày trỏ Sheet đã mất.
    db1 (Xã A): không có gì. db2 (Huế D → phường): sổ, file Báo cáo ngày + danh sách phân loại đã rời đĩa. db3 (Huế E, chưa biết cấp): sổ."""
    c = _gieo(m)
    m.dr.__init__()
    he_thong(m.dr)
    for f in m.kho.rglob('*'):
        if f.is_file():
            f.unlink()
    with sessionmaker_(m) as p:
        d0, d2, d3 = c['db0'], c['db2'], c['db3']
        p.execute(text("UPDATE dia_ban SET cau_hinh = '{\"dia_chi_2_cap\": {\"xa_moi\": \"Phường D\", \"tinh_moi\": null}}' WHERE id = :i"),
                  {'i': d2})
        _so(p, d0, [('3_1', False, False, {'Thông tin chủ': 'Chủ A', 'Diện tích': '120.5'}), ('3_2', True, False, {'Hồ sơ GCN/GT': 'AB 1'}),
                    ('7_1', False, False, {'Ghi chú': '=1+1'}), ('9_4', False, True, {})])
        _so(p, d2, [('1_1', False, False, {})])
        _so(p, d3, [('2_1', False, False, {'Thông tin chủ': 'Chủ E'})])
        _tep(p, m, d0, FILE_BCN, _xlsx_bcn())
        _tep(p, m, d2, FILE_BCN, b'da roi dia', tren_dia=False)
        _tep(p, m, d0, 'dot/p1/phan_loai/PHAN_LOAI_DAT.xlsx', _xlsx_pl())
        _tep(p, m, d2, 'dot/p2/phan_loai/PHAN_LOAI_DAT.xlsx', b'roi dia', tren_dia=False)
        p.add_all([M.ParcelClassification(dia_ban_id=d0, tdp='Alpha', phien='p1', ma_to_thua='3_1', gia_tri={}),
                   M.OwnerAssignmentEdit(dia_ban_id=d0, ma_to_thua='3_1', gia_tri={'Ghi chú': 'Đã gặp', 'luc': {'Ghi chú': '2026-11-21 10:00:00'}}),
                   M.SheetCache(khoa='banin_bao_cao_ngay', dia_ban_id=d0, id_sheet='xoa_roi', dau='cu', luc=text('clock_timestamp()'))])
        p.commit()
    m.dr.them(TEN_SO, 'my_drive', loai=GG.SHEET, thuoc_tinh={'banin_so_theo_doi': str(c['db0']), 'banin_sha256': 'cu'})
    return c


def _dat_loi(ten, loi):
    return lambda dr: dr.loi_quyen.update({ten: loi})


def _bo_loi(dr):
    dr.loi_quyen.clear()


BUOC = [
    # --- Sổ theo dõi theo thôn
    B('so_mo_chua_dn', None, 'POST', S0 + '/google-sheet'),
    B('so_mo_khong_db', 'nv', 'POST', '/api/v1/dia-ban/999999/so-theo-doi/google-sheet'),
    B('so_mo_nv2', 'nv2', 'POST', S0 + '/google-sheet'),
    B('so_mo', 'xem', 'POST', S0 + '/google-sheet', content=b'{"bo": 1}', headers={'Content-Type': 'application/json'}),
    B('so_mo_lai', 'xem', 'POST', S0 + '/google-sheet'),
    B('so_xem_xem', 'xem', 'GET', S0 + '/chia-se'),
    B('so_xem', 'nv', 'GET', S0 + '/chia-se'),
    B('so_them_xem', 'xem', 'POST', S0 + '/chia-se', json={'email': 'a@b.vn'}),
    B('so_them_sai', 'nv', 'POST', S0 + '/chia-se', json={'email': 'khong-phai-email'}),
    B('so_them_thieu', 'nv', 'POST', S0 + '/chia-se', json={}),
    B('so_them_ngan', 'nv', 'POST', S0 + '/chia-se', json={'email': 'ab'}),
    B('so_them_kieu', 'nv', 'POST', S0 + '/chia-se', json={'email': 5}),
    B('so_them_dai', 'nv', 'POST', S0 + '/chia-se', json={'email': 'a@' + 'b' * 320}),
    B('so_them_thieu_dn', None, 'POST', S0 + '/chia-se', json={}),
    B('so_them', 'nv', 'POST', S0 + '/chia-se', json={'email': ' Nguoi.Xem@Gmail.com '}),
    B('so_them_lai', 'nv', 'POST', S0 + '/chia-se', json={'email': '\x1cnguoi.xem@gmail.com\t'}),
    B('so_them_dau', 'nv', 'POST', S0 + '/chia-se', json={'email': ' Đ@Gmail.com　'}),
    B('so_them_sigma', 'nv', 'POST', S0 + '/chia-se', 'python', json={'email': 'Σ@gmail.com'}),
    B('so_xem_sau', 'admin', 'GET', S0 + '/chia-se'),
    B('so_bo_thieu', 'nv', 'DELETE', S0 + '/chia-se'),
    B('so_bo_chu', 'nv', 'DELETE', S0 + '/chia-se?email=kho@gmail.com'),
    B('so_bo_khong', 'nv', 'DELETE', S0 + '/chia-se?email=ai@x.vn'),
    B('so_bo_rong', 'nv', 'DELETE', S0 + '/chia-se?email='),
    B('so_bo', 'nv', 'DELETE', S0 + '/chia-se?email=khong@x.vn&email=+NGUOI.XEM%40gmail.com'),
    B('so_db1', 'nv', 'POST', S % 'db1' + '/google-sheet'),
    B('so_db1_sua', 'nv', 'GET', S % 'db1' + '/chia-se'),
    B('so_phuong', 'admin', 'POST', S % 'db2' + '/google-sheet'),   # #1677: Sheet chữ TDP bản Rust dựng, không nhường
    B('so_chua_biet_cap', 'admin', 'POST', S % 'db3' + '/google-sheet'),
    B('so_loi_403', 'nv', 'GET', S0 + '/chia-se', dat=_dat_loi(TEN_SO, LOI_403)),
    B('so_loi_401', 'nv', 'POST', S0 + '/chia-se', dat=_dat_loi(TEN_SO, LOI_401), json={'email': 'c@d.vn'}),
    B('so_het_loi', 'nv', 'GET', S0 + '/chia-se', dat=_bo_loi),
    # --- Báo cáo ngày
    B('bcn_mo_nv2', 'nv2', 'POST', BC0 + '/google-sheet'),
    B('bcn_mo', 'nv', 'POST', BC0 + '/google-sheet'),
    B('bcn_xem', 'nv', 'GET', BC0 + '/chia-se'),
    B('bcn_them', 'nv', 'POST', BC0 + '/chia-se', json={'email': 'a@b.vn'}),
    B('bcn_them_lai', 'admin', 'POST', BC0 + '/chia-se', json={'email': 'A@B.VN'}),
    B('bcn_bo', 'nv', 'DELETE', BC0 + '/chia-se?email=a@b.vn'),
    B('bcn_bo_lai', 'nv', 'DELETE', BC0 + '/chia-se?email=a@b.vn'),
    B('bcn_db1', 'admin', 'POST', BC % 'db1' + '/google-sheet'),
    B('bcn_roi_dia', 'admin', 'GET', BC % 'db2' + '/chia-se', 'python'),
    # --- Danh sách phân loại
    B('pl_mo_thieu', 'nv', 'POST', PL0, json={}),
    B('pl_mo_dai', 'nv', 'POST', PL0, json={'dot': 'x' * 201}),
    B('pl_mo_rong', 'nv', 'POST', PL0, json={'dot': ''}),
    B('pl_mo_khong_db', 'nv', 'POST', '/api/v1/dia-ban/999999/buoc-1/google-sheet', json={'dot': 'p1'}),
    B('pl_mo_khong', 'nv', 'POST', PL0, json={'dot': 'khong'}),
    B('pl_mo_cach', 'nv', 'POST', PL0, json={'dot': '   '}),
    B('pl_mo', 'xem', 'POST', PL0, json={'dot': ' p1 '}),
    B('pl_mo_lai', 'xem', 'POST', PL0, json={'dot': 'p1'}),
    B('pl_xem_thieu', 'nv', 'GET', PL0 + '/chia-se'),
    B('pl_xem_xem', 'xem', 'GET', PL0 + '/chia-se?dot=p1'),
    B('pl_xem', 'nv', 'GET', PL0 + '/chia-se?dot=p1'),
    B('pl_them_thieu', 'nv', 'POST', PL0 + '/chia-se', json={}),
    B('pl_them', 'nv', 'POST', PL0 + '/chia-se?dot=p1', json={'email': 'b@c.vn'}),
    B('pl_bo_thieu', 'nv', 'DELETE', PL0 + '/chia-se'),
    B('pl_bo_khong', 'nv', 'DELETE', PL0 + '/chia-se?dot=p1&email=z@z.vn'),
    B('pl_bo', 'nv', 'DELETE', PL0 + '/chia-se?dot=%20p1&email=b@c.vn'),
    B('pl_roi_dia', 'admin', 'POST', PL % 'db2', 'python', json={'dot': 'p2'}),
]

_D = '/api/v1/dia-ban/{id}/'
TUYEN = {('POST', _D + 'so-theo-doi/google-sheet'), ('POST', _D + 'bao-cao-ngay/google-sheet'), ('POST', _D + 'buoc-1/google-sheet'),
         *[(pt, _D + d + '/chia-se') for d in ('so-theo-doi', 'bao-cao-ngay', 'buoc-1/google-sheet') for pt in ('GET', 'POST', 'DELETE')]}


def _tuyen(pt, duong):
    return pt, re.sub(r'\{db\d\}|(?<=/)\d+(?=/|$)', '{id}', duong.split('?')[0])


def _chay(m, kh):
    c = _gieo_gs(m)
    ra = []
    for b in BUOC:
        kw = dict(b['kw'])
        if (dat := kw.pop('dat', None)) is not None:
            dat(m.dr)
        dau = {**c['h'][b['ai']], **kw.pop('headers', {})}
        ra.append(kh.request(b['pt'], _dien(b['duong'], c), headers=dau, **{k: _dien(v, c) for k, v in kw.items()}))
    m.dr.loi_quyen.clear()
    anh = _anh(m)
    for d in anh['sheet_nho']:
        d['id_sheet'] = m.dr.doi_id(d['id_sheet'])
    than = [m.dr.doi_id(GIO.sub('GIỜ', r.text)) for r in ra]          # id file Drive → tên: hai lượt cấp id khác nhau thì vẫn so được
    # dấu Sheet sổ theo dõi mang giờ sửa của dòng sổ (mỗi lần gieo một giờ) → nhãn theo địa bàn, ở mọi chỗ nó hiện ra
    dau = {d['dau']: f'DAU_SO_{d["dia_ban_id"]}' for d in anh['sheet_nho'] if d['khoa'] == 'banin_so_theo_doi' and d['dau']}
    dr = {'drive': m.dr.anh(), 'quyen': m.dr.quyen_anh(), 'yeu_cau': m.dr.yeu_cau(), 'sheet': GG.sheet_xlsx(m.dr)}
    return ra, than, _doi(anh, dau), _doi(dr, dau)


def test_chuoi_google_sheet_trung_ban_python(may_gs):
    m = may_gs
    ra_py, than_py, anh_py, dr_py = _chay(m, m.py)
    ra_rs, than_rs, anh_rs, dr_rs = _chay(m, m.rs)
    lech = []
    for b, a, r, x, y in zip(BUOC, ra_py, ra_rs, than_py, than_rs):
        if a.status_code != r.status_code:
            lech.append(f'{b["ten"]}: mã {a.status_code} / {r.status_code}')
        h = [{k: v for k, v in t.headers.multi_items() if k not in so_cua.BO_HEADER} for t in (a, r)]
        lech += [f'{b["ten"]}: header {k}' for k in sorted(set(h[0]) | set(h[1])) if h[0].get(k) != h[1].get(k)]
        if x != y:
            lech.append(f'{b["ten"]}: thân khác byte')
        if (ai := r.headers.get('x-banin-cua', 'python')) != b['mong']:
            lech.append(f'{b["ten"]}: {ai} trả lời, mong {b["mong"]}')
    assert not lech, '\n'.join(lech)
    assert not (kq := _so_anh(anh_py, anh_rs)), '\n'.join(kq[:30])
    for k in ('drive', 'quyen', 'yeu_cau', 'sheet'):
        assert dr_py[k] == dr_rs[k], k
    j = {b['ten']: r for b, r in zip(BUOC, ra_rs)}
    # các nhánh chính có mặt
    assert j['so_mo'].json()['url'].startswith('https://docs.google.com/spreadsheets/d/')
    assert [p['email'] for p in j['so_xem'].json()['nguoi']] == ['kho@gmail.com', 'xem@gmail.com']
    assert j['so_them'].json()['cau'].startswith('Đã chia sẻ Google Sheet cho nguoi.xem@gmail.com')
    assert 'đã xem được' in j['so_them_lai'].json()['cau'] and j['so_them_sai'].json()['truong'] == 'email'
    assert j['so_them_thieu'].json()['truong'] == ['email'] and j['pl_them_thieu'].json()['truong'] == ['dot', 'email']
    assert (j['so_bo_chu'].status_code, j['so_bo'].status_code, j['bcn_bo_lai'].status_code) == (404, 200, 404)
    assert (j['so_db1'].json()['ma'], j['bcn_db1'].json()['ma'], j['pl_mo_khong'].json()['ma']) == ('chua_co_so', 'chua_co_file',
                                                                                                    'chua_co_phan_loai')
    assert (j['so_loi_403'].status_code, j['so_loi_403'].json()['ma'], j['so_loi_401'].json()['ma']) == (502, 'loi_drive', 'drive_het_dang_nhap')
    sheet = dr_rs['sheet']
    assert set(sheet) == {TEN_SO, 'Sổ theo dõi theo TDP — D', 'Sổ theo dõi theo thôn — E', 'Báo cáo công việc — Cẩm Lý', 'Danh sách phân loại — Cẩm Lý'}, set(sheet)
    with sessionmaker_(m) as p:
        nk = p.execute(text("SELECT doi_tuong, hanh_dong, coalesce(sau, truoc)::text FROM nhat_ky WHERE doi_tuong LIKE '%chia_se' ORDER BY id")).all()
        da_mo = p.execute(text('SELECT phien FROM phan_loai_da_mo')).scalars().all()
    assert [(d, h) for d, h, _ in nk] == [*[('so_theo_doi_chia_se', h) for h in ('them', 'them', 'them', 'them', 'xoa', 'them', 'them')],
                                         ('bao_cao_ngay_chia_se', 'them'),
                                         ('bao_cao_ngay_chia_se', 'them'), ('bao_cao_ngay_chia_se', 'xoa'),
                                         ('phan_loai_chia_se', 'them'), ('phan_loai_chia_se', 'them'), ('phan_loai_chia_se', 'xoa')], nk
    assert da_mo == ['p1']
    da_lam = {_tuyen(b['pt'], b['duong']) for b, r in zip(BUOC, ra_rs) if r.headers.get('x-banin-cua') == 'rust' and r.status_code < 300}
    assert da_lam == TUYEN, TUYEN ^ da_lam


def _quyen_sigma(m):
    """Sheet sổ theo dõi có thêm một người xem email có sigma hoa (lower() theo ngữ cảnh — bản Rust nhường lúc đọc danh sách quyền)."""
    m.dr.them_quyen(next(i for i, f in m.dr.tep.items() if f['name'] == TEN_SO), 'Σ@gmail.com')


def _so_doi(m):
    """Sổ đổi một dòng: dấu Sheet đổi → lần đồng bộ sau tải bản mới lên (bản Rust tải lên rồi mới nhường)."""
    with m.engine.begin() as kn:
        kn.execute(text("UPDATE theo_doi_thua SET phien_ban = phien_ban + 1, sua_luc = now() WHERE ma_to_thua = '3_1'"))


BUOC_SAU = [
    B('mo', 'xem', 'POST', S0 + '/google-sheet'),
    B('xem_sigma', 'nv', 'GET', S0 + '/chia-se', 'python', dat=(_quyen_sigma, _so_doi)),
    B('them_sigma', 'nv', 'POST', S0 + '/chia-se', 'python', json={'email': 'k@l.vn'}),
    B('bo_sigma', 'nv', 'DELETE', S0 + '/chia-se?email=k@l.vn', 'python'),
    B('bo_lai', 'nv', 'DELETE', S0 + '/chia-se?email=k@l.vn', 'python'),
]


def _chay_sau(m, kh):
    c = _gieo_gs(m)
    moc = m.ds_cua[0].nhat_ky.stat().st_size
    ra, than = [], []
    for b in BUOC_SAU:
        kw = dict(b['kw'])
        for dat in kw.pop('dat', ()):
            dat(m)
        r = kh.request(b['pt'], _dien(b['duong'], c), headers=c['h'][b['ai']], **{k: _dien(v, c) for k, v in kw.items()})
        ra.append(r)
        than.append(m.dr.doi_id(GIO.sub('GIỜ', r.text)))
    anh = _anh(m)
    for d in anh['sheet_nho']:
        d['id_sheet'] = m.dr.doi_id(d['id_sheet'])
    dau = {d['dau']: f'DAU_SO_{d["dia_ban_id"]}' for d in anh['sheet_nho'] if d['khoa'] == 'banin_so_theo_doi' and d['dau']}
    # lệnh ghi Drive (tải lên, tạo, cấp / bỏ quyền); dấu của mỗi lần tải lên mang giờ sửa sổ của lượt → bỏ
    ghi = sorted(re.sub(r'"banin_sha256": "[0-9a-f]{64}"', '"banin_sha256": "DAU"', x) for x in m.dr.yeu_cau() if '"method": "GET"' not in x)
    dr = {'drive': m.dr.anh(), 'quyen': m.dr.quyen_anh(), 'ghi': ghi, 'sheet': GG.sheet_xlsx(m.dr)}
    log = m.ds_cua[0].nhat_ky.read_bytes()[moc:].decode('utf-8', 'replace')
    return ra, than, _doi(anh, dau), _doi(dr, dau), log


def test_nhuong_sau_commit_khi_doc_quyen_trung_python(may_gs):
    """NHUONG_SAU: bản Rust đã commit phần xác thực, đã đồng bộ Sheet (tải bản mới lên), rồi gặp quyền mang email có sigma hoa lúc đọc
    danh sách người xem (Xem / Thêm / Bỏ) → chuyển nguyên yêu cầu sang Python. Trả lời, CSDL, Drive trùng lượt chỉ có Python; lệnh ghi
    Drive không trùng (một lần tải lên, một lần cấp, một lần bỏ quyền); mỗi lệnh một dòng nhật ký."""
    m = may_gs
    ra_py, than_py, anh_py, dr_py, _ = _chay_sau(m, m.py)
    ra_rs, than_rs, anh_rs, dr_rs, log = _chay_sau(m, m.rs)
    lech = []
    for b, a, r, x, y in zip(BUOC_SAU, ra_py, ra_rs, than_py, than_rs):
        if (a.status_code, x) != (r.status_code, y):
            lech.append(f'{b["ten"]}: {a.status_code} / {r.status_code}')
        if (ai := r.headers.get('x-banin-cua', 'python')) != b['mong']:
            lech.append(f'{b["ten"]}: {ai} trả lời, mong {b["mong"]}')
    assert not lech, '\n'.join(lech)
    assert not (kq := _so_anh(anh_py, anh_rs)), '\n'.join(kq[:30])
    for k in ('drive', 'quyen', 'ghi', 'sheet'):
        assert dr_py[k] == dr_rs[k], k
    j = {b['ten']: r for b, r in zip(BUOC_SAU, ra_rs)}
    assert [p['email'] for p in j['xem_sigma'].json()['nguoi']] == ['kho@gmail.com', 'xem@gmail.com', 'σ@gmail.com']
    assert j['them_sigma'].json()['cau'].startswith('Đã chia sẻ') and j['bo_sigma'].status_code == 200 and j['bo_lai'].status_code == 404
    tai_len = [x for x in dr_rs['ghi'] if '/upload/' in x]
    assert len(tai_len) == 2, tai_len                    # lần Mở (dấu cũ) + một lần sau khi sổ đổi — bản Python làm lại không tải nữa
    assert sum('"method": "POST"' in x and '/permissions' in x for x in dr_rs['ghi']) == 2      # xem@ (Mở) + k@l.vn
    assert sum('"method": "DELETE"' in x for x in dr_rs['ghi']) == 1
    with sessionmaker_(m) as p:
        nk = p.execute(text("SELECT hanh_dong, (CASE WHEN hanh_dong = 'xoa' THEN truoc ELSE sau END)->>'email' FROM nhat_ky WHERE doi_tuong = 'so_theo_doi_chia_se' "
                            'ORDER BY id')).all()
    assert [tuple(x) for x in nk] == [('them', 'xem@gmail.com'), ('them', 'k@l.vn'), ('xoa', 'k@l.vn')], nk
    assert log.count('nhường Python sau commit') == 4, log[-2000:]


@pytest.mark.parametrize('duong, ma', [
    (S0 + '/google-sheet', 'chua_co_drive'), (BC0 + '/google-sheet', 'chua_co_drive'), (S % 'db1' + '/chia-se', 'chua_co_drive'),
])
def test_chua_noi_drive_503_nhu_python(may_gs, duong, ma):
    """Máy chủ không đặt TRUNG_TAM_KHO_DRIVE_TOKEN: 503 chua_co_drive trước khi xem sổ / file (bản Rust trả lời, trùng bản Python)."""
    m = may_gs
    c = _gieo_gs(m)
    pt = 'GET' if duong.endswith('chia-se') else 'POST'
    a = m.py_kd.request(pt, _dien(duong, c), headers=c['h']['admin'])
    r = m.rs_kd.request(pt, _dien(duong, c), headers=c['h']['admin'])
    assert (a.status_code, a.text) == (r.status_code, r.text) and a.json()['ma'] == ma and r.headers['x-banin-cua'] == 'rust'


def test_phan_loai_chua_noi_drive(may_gs):
    m = may_gs
    c = _gieo_gs(m)
    for dot, ma in (('p1', 503), ('khong', 404)):
        a = m.py_kd.post(_dien(PL0, c), headers=c['h']['nv'], json={'dot': dot})
        r = m.rs_kd.post(_dien(PL0, c), headers=c['h']['nv'], json={'dot': dot})
        assert (a.status_code, a.text) == (r.status_code, r.text) and a.status_code == ma and r.headers['x-banin-cua'] == 'rust'
