"""Hai tuyến lặt vặt qua cửa Rust (rust/crates/may_chu/src/tuyen_ghi: nhat_ky_xuat.rs, tien_do_moc.rs) trùng máy chủ Python — cùng cách
so với test_cua_rust_ghi.py (chạy lần lượt Python rồi cửa trên cùng CSDL thử, so trả lời và ảnh chụp mọi bảng), dữ liệu gieo của
test_cua_rust_ghi_nhap_don (Bước 1 / bản đồ cho mốc Tiến độ) thêm nhật ký + lịch sử phủ các nhánh của nhat_ky_xem._dong_excel.

GET /api/v1/nhat-ky/xuat: so từng phần trong gói xlsx (tên, thứ tự, XML từng byte); chỉ giờ (docProps/core.xml, cột Lúc của dòng nhật ký
chính chuỗi vừa ghi, tên tệp) và byte nén / Content-Length khác. POST /api/v1/tien-do/moc: so JSON + bảng tien_do_moc."""

import io
import re
import zipfile
from datetime import datetime, timezone

import pytest
from sqlalchemy import text

from trung_tam import mo_hinh as M

from .test_cua_rust_ghi import GIO, B, _anh, _dien, _so_anh, _so_tra_loi, sessionmaker_
from .test_cua_rust_ghi_nhap_don import _gieo_nd, may_nd  # noqa: F401 — fixture dùng chung (kho tệp, CSDL thử)

LUC = datetime(2026, 11, 20, 3, 4, 5, tzinfo=timezone.utc)
GIO_XLSX = re.compile(r'\d{2}/\d{2}/\d{4} \d{2}:\d{2}:\d{2}|\d{2}-\d{2}-\d{4}_\d{4}')
XLSX = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'


def _gieo(m):
    c = _gieo_nd(m)
    with sessionmaker_(m) as p:
        tb = p.execute(text('SELECT min(id) FROM thiet_bi')).scalar()

        def nk(**kw):
            p.add(M.AuditLog(**{'luc': LUC, 'nguoi_dung_id': c['id_admin'], 'thiet_bi_id': tb, 'dia_ban_id': c['db0'], 'hanh_dong': 'sua',
                              'doi_tuong': 'ra_soat_dong', 'nguon': 'tay', **kw}))

        def ls(**kw):
            p.add(M.History(**{'luc': LUC, 'bang': 'ra_soat_dong', 'viec': 'sua', 'dia_ban_id': c['db0'], 'nguon': 'tay', **kw}))
        # lượt L1: dòng rà soát 7 (của chính nó), dòng 8 (không dòng nhật ký nào riêng → dưới dòng đầu của lượt), quy chủ x_1 (dòng riêng)
        nk(luot='L1', doi_tuong_id='7', truoc={'ma_dong': 'R7', 'C': 'a'}, sau={'C': 'b'})
        nk(luot='L1', doi_tuong='quy_chu', doi_tuong_id='x_1', ma='x_1', nguon='zzz', hanh_dong='la_lam')
        ls(luot='L1', ban_ghi_id=7, truoc={'C': 'a', 'D': {'ngay': '2026-11-03'}}, sau={'C': 'b', 'E': '=1+1', 'F': '#N/A'})
        ls(luot='L1', ban_ghi_id=8, viec='xoa', ma='R8', truoc={'C': ' cách ', 'G': 'x\r\ny\x01😀', 'H': [1, 2.5, 'á']}, sau=None)
        ls(luot='L1', bang='quy_chu_sua', ma='x_1', viec='them', sau={'chu': 'Tên <A> & B', 'ghi_chu': '-âm'})
        ls(luot='L1', bang='ra_soat_dong', ban_ghi_id=None, viec='them', sau={'C': 'không id'})
        # không lịch sử: tóm tắt trước / sau; người / máy / địa bàn không có; việc / loại lạ
        nk(luot='L2', nguoi_dung_id=999_999, thiet_bi_id=999_999, dia_ban_id=None, hanh_dong='them', doi_tuong='la',
           truoc=None, sau={'a': {'b': [{'c': 1}, {'c': True}]}, 'ma': 'M 1', 'ngay': {'ngay': '2026-01-02'}, 'rong': [], 'x': None})
        nk(luot='L3', nguoi_dung_id=None, thiet_bi_id=None, dia_ban_id=c['db1'], doi_tuong='don_dkdd', doi_tuong_id='5', truoc='chữ', sau=[1, 'a'],
           hanh_dong='xuat_excel')
        # lượt LB trải qua hai lô (500 dòng một lô): lịch sử ra một lần, dưới dòng mới nhất của lượt
        for i in range(520):
            nk(luot='LB', doi_tuong='theo_doi_thua', doi_tuong_id=str(i), hanh_dong='nhap', dia_ban_id=c['db0' if i % 2 else 'db1'])
        ls(luot='LB', bang='theo_doi_thua', ban_ghi_id=3, viec='them', sau={'Ghi chú': 'lô'})
        p.commit()
    return c


NK = '/api/v1/nhat-ky/xuat'
MOC = '/api/v1/tien-do/moc'
BUOC = [
    B('xuat_tat_ca', 'admin', 'GET', NK),
    B('xuat_dia_ban', 'admin', 'GET', NK + '?dia_ban_id={db0}&doi_tuong=ra_soat_dong'),
    B('xuat_tim', 'admin', 'GET', NK + '?tim=x_1&nguon=zzz&hanh_dong=la_lam&luot=L1'),
    B('xuat_nguoi', 'admin', 'GET', NK + '?nguoi_dung_id={id_admin}&tim='),
    B('xuat_rong', 'admin', 'GET', NK + '?luot=khong'),
    B('xuat_nv', 'nv', 'GET', NK),
    B('xuat_khong_dang_nhap', None, 'GET', NK),
    B('xuat_tu_luc', 'admin', 'GET', NK + '?tu_luc=2026-11-01T00:00:00', 'python'),
    B('xuat_so_la', 'admin', 'GET', NK + '?dia_ban_id=x', 'python'),
    B('xuat_lap', 'admin', 'GET', NK + '?luot=a&luot=b', 'python'),
    B('xuat_sau_cung', 'admin', 'GET', NK + '?doi_tuong=nhat_ky'),
    B('moc_nv', 'nv', 'POST', MOC),
    B('moc_admin', 'admin', 'POST', MOC),
    B('moc_admin_lai', 'admin', 'POST', MOC),
    B('moc_xem', 'xem', 'POST', MOC),
    B('moc_nv2', 'nv2', 'POST', MOC),
    B('moc_khong_dang_nhap', None, 'POST', MOC),
    B('moc_tho', 'tho', 'POST', MOC),
]

#: tuyến ghi của cửa mà chuỗi này phủ (test_cua_rust_ghi bỏ qua khi kiểm "mọi tuyến đã được bản Rust làm").
TUYEN = {('GET', NK), ('POST', MOC)}


def _chay(m, kh):
    c = _gieo(m)
    ra = []
    for b in BUOC:
        r = kh.request(b['pt'], _dien(b['duong'], c), headers=c['h'][b['ai']])
        ra.append(r)
    return ra, _anh(m)


def _phan(r):
    z = zipfile.ZipFile(io.BytesIO(r.content))
    ra = []
    for i in z.infolist():
        b = z.read(i.filename).decode()
        ra.append((i.filename, GIO.sub('GIỜ', GIO_XLSX.sub('GIỜ', b))))
    return ra


def _so_xlsx(a, b):
    lech = [f'mã {a.status_code} / {b.status_code}'] if a.status_code != b.status_code else []
    bo = {'content-length', 'date', 'server', 'x-banin-cua', 'x-banin-anh-don', 'x-banin-tuyen', 'x-request-id'}     # mã yêu cầu: so_cua._lech_ma; x-banin-tuyen: header nội bộ, bản Python gắn / cửa Rust bỏ (so_cua.BO_HEADER)
    h = [{k: GIO_XLSX.sub('GIỜ', v) for k, v in t.headers.items() if k not in bo} for t in (a, b)]
    lech += [f'header {k}: {h[0].get(k)!r} / {h[1].get(k)!r}' for k in sorted(set(h[0]) | set(h[1])) if h[0].get(k) != h[1].get(k)]
    pa, pb = _phan(a), _phan(b)
    if [x[0] for x in pa] != [x[0] for x in pb]:
        lech.append(f'phần {[x[0] for x in pa]} / {[x[0] for x in pb]}')
    lech += [f'phần {x[0]} khác' for x, y in zip(pa, pb) if x != y]
    return lech


def test_chuoi_lat_vat_trung_ban_python(may_nd):
    ra_py, anh_py = _chay(may_nd, may_nd.py)
    ra_rs, anh_rs = _chay(may_nd, may_nd.rs)
    lech = []
    for b, a, r in zip(BUOC, ra_py, ra_rs):
        la_tep = a.headers.get('content-type') == XLSX
        kq = _so_xlsx(a, r) if la_tep else _so_tra_loi(a, r, b['bo'])
        if not kq and not la_tep and GIO.sub('GIỜ', a.text) != GIO.sub('GIỜ', r.text):
            kq = ['thân khác byte']
        if kq:
            lech.append(f'{b["ten"]}: {", ".join(kq[:6])}')
        ai = r.headers.get('x-banin-cua', 'python')
        if ai != b['mong']:
            lech.append(f'{b["ten"]}: {ai} trả lời, mong {b["mong"]}')
    assert not lech, '\n'.join(lech)
    assert not (kq := _so_anh(anh_py, anh_rs)), '\n'.join(kq[:30])
    j = {b['ten']: r for b, r in zip(BUOC, ra_rs)}
    assert {j['xuat_nv'].status_code, j['xuat_khong_dang_nhap'].status_code, j['moc_tho'].status_code} == {403, 401}
    assert j['moc_nv'].json() == {'da_chup': ['bac_ninh/cam_ly']} and j['moc_nv2'].json() == {'da_chup': []}
    sheet = dict(_phan(j['xuat_tat_ca']))['xl/worksheets/sheet1.xml']
    assert sheet.count('<row ') > 520 and 's="2"' in sheet
    assert '&#7889;' in sheet and 'xml:space="preserve"' in sheet and '&#13;' in sheet
    da_lam = {(b['pt'], re.sub(r'\?.*', '', b['duong'])) for b, r in zip(BUOC, ra_rs)
              if r.headers.get('x-banin-cua') == 'rust' and r.status_code < 300}
    assert TUYEN <= da_lam, TUYEN - da_lam


def test_qua_50000_o_lich_su_thi_422_khong_ghi_nhat_ky(may_nd):
    """Lịch sử của các lượt trong một lô quá 50.000 ô → 422 như Python, giao dịch bỏ (không có dòng xuat_excel)."""
    ra = []
    for kh in (may_nd.py, may_nd.rs):
        c = _gieo(may_nd)
        with may_nd.engine.begin() as kn:
            kn.execute(text("""INSERT INTO lich_su (luc, bang, viec, ban_ghi_id, luot, nguon, truoc, sau)
                               SELECT now(), 'ra_soat_dong', 'sua', g, 'LQ', 'tay', '{"C": "a", "D": "b"}', '{"C": "c", "D": "d"}'
                               FROM generate_series(1, 25001) g"""))
            kn.execute(text("INSERT INTO nhat_ky (hanh_dong, doi_tuong, luot, dia_ban_id) VALUES ('sua', 'ra_soat_dong', 'LQ', :d)"),
                       {'d': c['db3']})
        r = kh.get(NK, params={'dia_ban_id': c['db3']}, headers=c['h']['admin'])
        with may_nd.engine.connect() as kn:
            n = kn.execute(text("SELECT count(*) FROM nhat_ky WHERE hanh_dong = 'xuat_excel' AND doi_tuong = 'nhat_ky'")).scalar()
        ra.append((r.status_code, r.json(), n, r.headers.get('x-banin-cua')))
    assert ra[0][:3] == ra[1][:3] == (422, {'loi': 'Bộ lọc đang chọn ra hơn 50.000 dòng — thu hẹp khoảng ngày rồi xuất lại.',
                                            'ma': 'du_lieu_sai'}, 0)
    assert ra[1][3] == 'rust'
