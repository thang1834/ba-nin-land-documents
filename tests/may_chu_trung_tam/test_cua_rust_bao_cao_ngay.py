"""Tab Báo cáo ngày qua cửa Rust (rust/crates/may_chu/src/tuyen/bao_cao_ngay, tuyen_ghi/bao_cao_ngay.rs) đúng như máy chủ Python
(trung_tam/routers/tien_do_bao_cao_ngay.py) — cùng cách so với test_cua_rust_ghi.py: chạy lần lượt Python rồi cửa trên cùng CSDL thử (gieo
lại mỗi lần), so mã, header, thân JSON (trùng từng byte sau khi thay giờ phút của lượt chạy) và ảnh chụp mọi bảng. File xlsx bản Rust dựng
khác byte bản openpyxl (gói zip, giờ sửa) nên tệp trong kho so theo nội dung: giá trị từng ô, vùng gộp, nền ô, tên sheet; sha256 / số byte
của bảng `tep` không so. Dữ liệu giả, không PII.

Ca phải nhường nằm trong chuỗi với mong = 'python': tệp không còn trong kho, số pydantic tự đổi kiểu, lỗi lồng trong ban_giao; cửa thứ hai
"nối Drive" (TRUNG_TAM_KHO_DRIVE_TOKEN) nhường lệnh ghi thành công (bản Python hẹn đồng bộ Google Sheet nền), lỗi thì vẫn tự trả lời."""

import hashlib
import io
import json
import re
from datetime import date

import httpx
import openpyxl
import pytest
from sqlalchemy import text

from trung_tam import mo_hinh as M
from trung_tam.cau_hinh import Config

from . import http_that, so_cua
from .test_cua_rust import Cua, _nhi_phan
from .test_cua_rust_ghi import GIO, B, _anh, _bo_dem, _dien, _gieo, _so_anh, _tra_bo_dem, sessionmaker_

U = '/api/v1/dia-ban/{%s}/bao-cao-ngay'
D0, D1, D2, D3, D4 = (U % f'db{i}' for i in range(5))
FILE, TOM = 'bao_cao_ngay/BAO_CAO_CONG_VIEC.xlsx', 'bao_cao_ngay/bao_cao_ngay.json'
PHUT = re.compile(r'\d{2}/\d{2}/\d{4} \d{2}:\d{2}')


class May:
    pass


@pytest.fixture(scope='module')
def may_bcn(engine_thu, url_thu, tmp_path_factory):
    """Máy chủ Python + cửa Rust bật mọi tuyến ghi (và một cửa coi như nối Drive), cùng CSDL thử, cùng kho tệp."""
    if not _nhi_phan():
        pytest.skip('chưa dựng nhị phân banin-may-chu (cargo build trong rust/)')
    if http_that.bat():
        pytest.skip('chế độ HTTP thật dùng máy chủ khác')
    tm = tmp_path_factory.mktemp('cua_rust_bcn')
    dist = tm / 'dist'
    dist.mkdir()
    (dist / 'index.html').write_text('<html></html>', encoding='utf-8')
    m = May()
    m.tm, m.engine, m.ten, m.kho = tm, engine_thu, http_that.kiem_csdl_thu(url_thu), tm / 'kho'
    m.cau_hinh = Config(db_url=url_thu, web_dist=str(dist), old_web_dist=str(dist), file_store=str(m.kho))
    m.bien = http_that.bien_may_chu(m.cau_hinh, tm)
    cum = http_that.CumMayChu(tm)
    bo_dem_dau = _bo_dem(engine_thu)
    m.ds_cua = []
    try:
        m.cong_py = cum.cong(m.cau_hinh)
        m.py = httpx.Client(base_url=f'http://127.0.0.1:{m.cong_py}', headers=so_cua.CUNG_HOST, timeout=60, limits=httpx.Limits(max_keepalive_connections=20, keepalive_expiry=1.0))
        m.cua = Cua(m.cong_py, {**m.bien, 'BANIN_CUA_TAT': 'rust ghi *'}, tm / 'cua.log')
        m.ds_cua.append(m.cua)
        m.rs = httpx.Client(base_url=m.cua.goc, headers=so_cua.CUNG_HOST, timeout=60, limits=httpx.Limits(max_keepalive_connections=20, keepalive_expiry=1.0))
        token = tm / 'token_gia.json'                 # cửa chỉ xem biến có đặt không, không đọc file
        m.cua_drive = Cua(m.cong_py, {**m.bien, 'BANIN_CUA_TAT': 'rust ghi *', 'TRUNG_TAM_KHO_DRIVE_TOKEN': str(token)}, tm / 'cua_drive.log')
        m.ds_cua.append(m.cua_drive)
        m.rs_drive = httpx.Client(base_url=m.cua_drive.goc, headers=so_cua.CUNG_HOST, timeout=60, limits=httpx.Limits(max_keepalive_connections=20, keepalive_expiry=1.0))
        yield m
        for k in (m.py, m.rs, m.rs_drive):
            k.close()
    finally:
        for c in m.ds_cua:
            c.dong()
        cum.dong()
        http_that.don_bang(engine_thu, m.ten)
        _tra_bo_dem(engine_thu, bo_dem_dau)


def _sha(b):
    return hashlib.sha256(b).hexdigest()


def _kho(m, nd):
    s = _sha(nd)
    f = m.kho / s[:2] / s[2:4] / s
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_bytes(nd)
    return s


B1 = [('3_1', 'Đất ở - Có chủ', 'NGUYEN A'), ('3_2', 'Đất ở - Chưa có chủ', ''), ('3_3', 'NN - Có chủ', 'B'), ('3_4', 'Đất UBND', ''),
      ('3_5', 'NN - Chưa có chủ', ''), ('9_1', 'Đất khác', ''), ('3_6', 'Đất khác', 'C')]
# (phiên, đơn vị | None, [(Mã hồ sơ, Trạng thái, C, T, U, V, W, Z)])
RA_SOAT = [('ocr_alpha', 'Alpha', [('HS1', 'Đã kiểm', 'AB 1', '', '', '3', '1', 'ONT'), ('HS2', 'Chưa kiểm', 'AB 2', '', '', '3', '2', ''),
                                   ('HS3', 'Đã kiểm', 'AB 3', '', '', '3', '99', ''), ('HS4', 'Loại bỏ', 'AB 4', '', '', '3', '3', ''),
                                   ('HS5', 'Đã kiểm', 'AB 5', '', '', '', '', 'LUC')]),
           ('ddk_x', None, [('CHUACOGIAY_07519_3_3', 'Đã kiểm', 'CHUACOGIAY_07519_3_3', '3', '3', '', '', '')])]


def _gieo_bcn(m):
    """_gieo + dữ liệu báo cáo ngày: db0 có thôn (Alpha tờ 3 + thôn cũ, Beta), Bước 1, quy chủ sửa, phiên OCR + rà soát, sổ bàn giao, sổ
    theo dõi; db2 có thôn mà chưa có số liệu; db3 có file hỏng + tóm tắt không phải UTF-8; db4 có file đã mất khỏi kho."""
    c = _gieo(m)
    for f in m.kho.rglob('*'):
        if f.is_file():
            f.unlink()
    with sessionmaker_(m) as p:
        db = [p.get(M.Locality, c[f'db{i}']) for i in range(5)]
        p.add_all([M.ParcelClassification(dia_ban_id=db[0].id, tdp='Alpha', phien='p1', ma_to_thua=ma,
                                  gia_tri={'Sheet nguồn': sh, 'Tên chủ': chu, 'Thông tin chủ': '', 'Xã 3 cấp': '', 'Số tờ bản đồ (3 cấp)': ''})
                   for ma, sh, chu in B1])
        p.add(M.OwnerAssignmentEdit(dia_ban_id=db[0].id, ma_to_thua='3_4', gia_tri={'Tên chủ': 'TRAN B', 'luc': {'Tên chủ': '2026-11-17 09:00:00'}}))
        p.add(M.ParcelTracking(dia_ban_id=db[0].id, tab='THEO DÕI', ma_to_thua='3_2', thu_tu=0, khoa_tim='', da_nop_gcn=False, da_nop_don=False,
                            gia_tri={'Mã tờ-thửa': '3_2', 'Xã 3 cấp': 'Cẩm Lý cũ', 'Số tờ bản đồ (3 cấp)': '7'}))
        for ma, dv, dong in RA_SOAT:
            po = M.OcrSession(dia_ban_id=db[0].id, ma=ma, tong_ket={'don_vi': dv} if dv else None)
            p.add(po)
            p.flush()
            for i, (hs, tt, *o) in enumerate(dong):
                p.add(M.ReviewRow(phien_ocr_id=po.id, bang='ra_soat.xlsx', ma_dong=f'{hs}#{i}', ma_ho_so=hs, trang_thai=tt,
                                   gia_tri={k: v for k, v in zip('CTUVWZ', o) if v}))
            p.add(M.ReviewRow(phien_ocr_id=po.id, bang='ra_soat_moi_1.xlsx', ma_dong='HSX#1', ma_ho_so='HSX', trang_thai='Đã kiểm',
                               gia_tri={'C': 'AB X', 'V': '3', 'W': '50'}))
        p.add(M.Handover(dia_ban_id=db[0].id, bao_cao='dot/ocr_alpha/bao_cao/a.xlsx', ma_ho_so='HS1', khoa_ma='hs1', phien='ocr_alpha',
                        ngay=date(2026, 11, 14)))
        p.add(M.Hamlet(dia_ban_id=db[2].id, ten='Một', thu_tu=0, to_ban_do=['5']))
        for d, duong, nd in ((db[3], FILE, b'khong phai zip'), (db[3], TOM, b'\xff\xfe{'), (db[4], FILE, None)):
            s = _kho(m, nd) if nd is not None else _sha(b'da mat')
            t = M.FileRecord(sha256=s, co=len(nd or b''))
            p.add(t)
            p.flush()
            p.add(M.LocalityFile(dia_ban_id=d.id, duong=duong, tep_id=t.id))
        p.commit()
    return c


NHAP = {'thon': 'Alpha', 'phan_khai_2026': 10, 'phan_khai_2027': None, 'ban_giao': {'o_co': {'giao_gcn': 1, 'giao_don': None}, 'nn_co': {}}}

BUOC = [
    B('tt_chua', 'nv', 'GET', D0 + '/trang-thai'),
    B('bc_chua', 'nv', 'GET', D0 + '/bao-cao'),
    B('tai_chua', 'nv', 'GET', D0 + '/tai-file'),
    B('tao_xem', 'xem', 'POST', D0 + '/tao-file'),
    B('tao_nv2', 'nv2', 'POST', D0 + '/tao-file'),
    B('tao_khong_db', 'admin', 'POST', '/api/v1/dia-ban/999999/bao-cao-ngay/tao-file'),
    B('tao', 'nv', 'POST', D0 + '/tao-file'),
    B('tao_lai', 'nv', 'POST', D0 + '/tao-file'),
    B('tt_sau_tao', 'nv', 'GET', D0 + '/trang-thai'),
    B('bc_sau_tao', 'xem', 'GET', D0 + '/bao-cao'),
    B('cn_xem', 'xem', 'POST', D0 + '/cap-nhat'),
    B('cap_nhat', 'nv', 'POST', D0 + '/cap-nhat'),
    B('bc_sau_cn', 'nv', 'GET', D0 + '/bao-cao'),
    B('tt_sau_cn', 'xem', 'GET', D0 + '/trang-thai'),
    B('nhap_tay', 'nv', 'PUT', D0 + '/nhap-tay', json=NHAP),
    B('nhap_tay_la', 'nv', 'PUT', D0 + '/nhap-tay', json={'thon': 'Alpha', 'ban_giao': {'zz': {}, 'aa': {}, 'o_co': {}}}),
    B('nhap_tay_thon_sai', 'nv', 'PUT', D0 + '/nhap-tay', json={'thon': 'Không Có', 'phan_khai_2026': 1}),
    B('nhap_tay_thieu', 'nv', 'PUT', D0 + '/nhap-tay', json={}),
    B('nhap_tay_kieu', 'nv', 'PUT', D0 + '/nhap-tay', json={'thon': 5, 'ban_giao': [], 'x': 1}),
    B('nhap_tay_bg_null', 'nv', 'PUT', D0 + '/nhap-tay', json={'thon': 'Alpha', 'ban_giao': None}),
    B('nhap_tay_dai', 'nv', 'PUT', D0 + '/nhap-tay', json={'thon': 'A' * 121}),
    B('nhap_tay_qua_bay', 'nv', 'PUT', D0 + '/nhap-tay', json={'thon': 'Alpha', 'ban_giao': {f'k{i}': {} for i in range(8)}}),
    B('nhap_tay_so_chu', 'nv', 'PUT', D0 + '/nhap-tay', 'python', json={'thon': 'Alpha', 'phan_khai_2026': '5'}),
    B('nhap_tay_long', 'nv', 'PUT', D0 + '/nhap-tay', 'python', json={'thon': 'Alpha', 'ban_giao': {'o_co': 5}}),
    B('nhap_tay_am', 'nv', 'PUT', D0 + '/nhap-tay', 'python', json={'thon': 'Alpha', 'phan_khai_2027': -1}),
    B('nhap_tay_xem', 'xem', 'PUT', D0 + '/nhap-tay', json=NHAP),
    B('nhap_tay_bo_so', 'nv', 'PUT', D0 + '/nhap-tay', json={'thon': ' alpha ', 'ban_giao': {'o_co': {'giao_gcn': None}}}),
    B('ky_rong', 'admin', 'PUT', D0 + '/ky-theo-doi', json={}),
    B('ky', 'nv', 'PUT', D0 + '/ky-theo-doi', json={'ky': '  tháng   11  năm 2026 '}),
    B('ky_dai', 'nv', 'PUT', D0 + '/ky-theo-doi', json={'ky': 'x' * 81}),
    B('ky_null', 'nv', 'PUT', D0 + '/ky-theo-doi', json={'ky': None}),
    B('ky_nv2', 'nv2', 'PUT', D0 + '/ky-theo-doi', json={'ky': 'a'}),
    B('bc_cuoi', 'nv', 'GET', D0 + '/bao-cao'),
    B('cap_nhat_lai', 'admin', 'POST', D0 + '/cap-nhat'),
    B('tt_cuoi', 'nv', 'GET', D0 + '/trang-thai'),
    B('tai', 'xem', 'GET', D0 + '/tai-file'),
    B('tai_nv2', 'nv2', 'GET', D0 + '/tai-file'),
    B('tt_nv2', 'nv2', 'GET', D0 + '/trang-thai'),
    B('tt_khong_db', 'nv', 'GET', '/api/v1/dia-ban/999999/bao-cao-ngay/trang-thai'),
    # db1: chưa khai thôn (nv chỉ có quyền xem)
    B('tt_db1', 'nv', 'GET', D1 + '/trang-thai'),
    B('tao_db1_xem', 'nv', 'POST', D1 + '/tao-file'),
    B('tao_db1', 'admin', 'POST', D1 + '/tao-file'),
    B('cn_db1', 'admin', 'POST', D1 + '/cap-nhat'),
    B('nhap_db1', 'admin', 'PUT', D1 + '/nhap-tay', json={'thon': 'Alpha'}),
    # db2: có thôn, chưa thôn nào có số liệu — cập nhật không tạo file
    B('cn_db2', 'admin', 'POST', D2 + '/cap-nhat'),
    B('tt_db2', 'admin', 'GET', D2 + '/trang-thai'),
    # db3: file hỏng, tóm tắt không đọc được
    B('tt_db3', 'admin', 'GET', D3 + '/trang-thai'),
    B('bc_db3', 'admin', 'GET', D3 + '/bao-cao'),
    B('nhap_db3', 'admin', 'PUT', D3 + '/nhap-tay', json={'thon': 'Alpha'}),
    B('ky_db3', 'admin', 'PUT', D3 + '/ky-theo-doi', json={'ky': 'a'}),
    B('cn_db3', 'admin', 'POST', D3 + '/cap-nhat'),
    B('tai_db3', 'admin', 'GET', D3 + '/tai-file'),
    B('tao_db3', 'admin', 'POST', D3 + '/tao-file'),
    # db4: tệp đã mất khỏi kho
    B('bc_db4', 'admin', 'GET', D4 + '/bao-cao', 'python'),
    B('tai_db4', 'admin', 'GET', D4 + '/tai-file', 'python'),
    B('cn_db4', 'admin', 'POST', D4 + '/cap-nhat', 'python'),
    B('tt_db4', 'admin', 'GET', D4 + '/trang-thai', 'python'),          # chưa khai thôn: phải đọc tên sheet của tệp đã mất
    # Google Sheet / chia sẻ: máy chủ chưa nối Drive → 503 (bản Rust — tuyen_ghi/google_sheet.rs, đủ ca ở test_cua_rust_google_sheet.py)
    B('sheet', 'nv', 'POST', D0 + '/google-sheet'),
    B('chia_se', 'nv', 'GET', D0 + '/chia-se'),
]

TUYEN = {('GET', '/api/v1/dia-ban/{id}/bao-cao-ngay/trang-thai'), ('GET', '/api/v1/dia-ban/{id}/bao-cao-ngay/bao-cao'),
         ('GET', '/api/v1/dia-ban/{id}/bao-cao-ngay/tai-file'), ('POST', '/api/v1/dia-ban/{id}/bao-cao-ngay/tao-file'),
         ('PUT', '/api/v1/dia-ban/{id}/bao-cao-ngay/nhap-tay'), ('PUT', '/api/v1/dia-ban/{id}/bao-cao-ngay/ky-theo-doi'),
         ('POST', '/api/v1/dia-ban/{id}/bao-cao-ngay/cap-nhat')}


def _xlsx(nd):
    """Nội dung so được của một file xlsx: sheet theo thứ tự, giá trị từng ô, vùng gộp, nền và định dạng số của ô có giá trị."""
    wb = openpyxl.load_workbook(io.BytesIO(nd))
    ra = []
    for ws in wb.worksheets:
        o = [(c.coordinate, c.value, c.fill.fgColor.rgb if c.fill and c.fill.fill_type else None, c.number_format, bool(c.font.b))
             for r in ws.iter_rows() for c in r if c.value is not None]
        ra.append((ws.title, o, sorted(str(v) for v in ws.merged_cells.ranges), ws.freeze_panes))
    return ra, wb.calculation.fullCalcOnLoad, wb.active.title


def _cay_tep(m):
    """{đường dẫn: nội dung so được} của cây tệp mọi địa bàn: xlsx theo nội dung, JSON thay giờ."""
    ra = {}
    with sessionmaker_(m) as p:
        rows = p.execute(text('SELECT d.dia_ban_id, d.duong, t.sha256 FROM tep_dia_ban d JOIN tep t ON t.id = d.tep_id ORDER BY d.id')).all()
    for db_id, duong, s in rows:
        f = m.kho / s[:2] / s[2:4] / s
        nd = f.read_bytes() if f.is_file() else None
        if nd is not None and duong.endswith('.xlsx') and nd[:2] == b'PK':
            ra[(db_id, duong)] = _xlsx(nd)
        elif nd is not None:
            ra[(db_id, duong)] = GIO.sub('GIỜ', nd.decode('utf-8', 'replace'))
        else:
            ra[(db_id, duong)] = None
    return ra


def _bo_tep(anh):
    """Bảng `tep`: sha256 / số byte của xlsx khác giữa hai bản (gói zip) — bỏ."""
    for d in anh.get('tep', ()):
        d['sha256'] = d['co'] = 'BỎ'
    return anh


def _chay(m, kh):
    c = _gieo_bcn(m)
    ra = []
    for b in BUOC:
        kw = {k: _dien(v, c) for k, v in b['kw'].items()}
        ra.append(kh.request(b['pt'], _dien(b['duong'], c), headers=c['h'][b['ai']], **kw))
    return ra, _bo_tep(_anh(m)), _cay_tep(m)


def _than(r):
    return PHUT.sub('PHÚT', GIO.sub('GIỜ', r.text))


def test_chuoi_bao_cao_ngay_trung_ban_python(may_bcn):
    ra_py, anh_py, cay_py = _chay(may_bcn, may_bcn.py)
    ra_rs, anh_rs, cay_rs = _chay(may_bcn, may_bcn.rs)
    lech = []
    for b, a, r in zip(BUOC, ra_py, ra_rs):
        if a.status_code != r.status_code:
            lech.append(f'{b["ten"]}: mã {a.status_code} / {r.status_code}')
        h = [{k: v for k, v in t.headers.multi_items() if k not in so_cua.BO_HEADER} for t in (a, r)]
        lech += [f'{b["ten"]}: header {k}' for k in sorted(set(h[0]) | set(h[1])) if h[0].get(k) != h[1].get(k)]
        xlsx = a.headers.get('content-type', '').startswith('application/vnd.openxml')
        if xlsx and a.content[:2] == b'PK':
            if _xlsx(a.content) != _xlsx(r.content):
                lech.append(f'{b["ten"]}: nội dung xlsx khác')
        elif _than(a) != _than(r):
            lech.append(f'{b["ten"]}: thân khác byte')
        ai = r.headers.get('x-banin-cua', 'python')
        if ai != b['mong']:
            lech.append(f'{b["ten"]}: {ai} trả lời, mong {b["mong"]}')
    assert not lech, '\n'.join(lech)
    assert not (kq := _so_anh(anh_py, anh_rs)), '\n'.join(kq[:30])
    assert cay_py == cay_rs
    j = {b['ten']: r for b, r in zip(BUOC, ra_rs)}
    # số liệu chính: tạo file, cập nhật có số, nhập tay ghi vào file, các nhánh lỗi
    assert j['tao'].json()['thon'] == ['Alpha', 'Beta'] and j['tao_lai'].status_code == 409
    cn = j['cap_nhat'].json()
    assert cn['so_thon'] == 1 and cn['bo_qua'] == ['Beta'] and cn['ma'] == 0
    bc = j['bc_cuoi'].json()
    # nhap_tay ghi phân khai 10, nhap_tay_bo_so (không gửi phân khai) xóa lại về trống — như bản Python
    assert bc['tong_hop'][0]['phan_khai_2026'] is None and bc['ky'] == 'tháng 11 năm 2026' and not bc['chua_cap_nhat']
    assert j['nhap_tay'].json() == {'cau': 'Đã lưu số nhập tay của Alpha.'}
    assert j['tt_sau_cn'].json()['tom_tat']['may'] == 'chủ trung tâm' and j['tt_cuoi'].json()['duoc_sua'] is True
    assert j['tt_nv2'].status_code == 403 and j['tai_nv2'].status_code == 403 and j['tt_db1'].json()['duoc_sua'] is False
    assert j['nhap_tay_la'].json()['loi'] == 'Loại đất không có trong mẫu: aa, zz'
    assert j['cn_db2'].json()['ma'] == 'khong_cap_nhat_duoc' and j['tt_db2'].json()['co_file'] is False
    tt3 = j['tt_db3'].json()
    assert tt3['loi_thon'].startswith('Không đọc được file báo cáo') and tt3['loi_tom_tat']
    assert j['tai_db3'].content == b'khong phai zip' and j['tai'].content[:2] == b'PK'
    assert {j[k].json()['ma'] for k in ('bc_db3', 'cn_db3')} == {'file_hong'} and j['nhap_db3'].json()['ma'] == 'du_lieu_sai'
    da_lam = {(b['pt'], re.sub(r'\{db\d\}', '{id}', b['duong'])) for b, r in zip(BUOC, ra_rs)
              if r.headers.get('x-banin-cua') == 'rust' and r.status_code < 300}
    assert TUYEN <= da_lam, TUYEN - da_lam


def test_noi_drive_thi_lenh_ghi_thanh_cong_nhuong_python(may_bcn):
    """Máy chủ nối Drive: bản Python hẹn việc nền đưa file lên Google Sheet — cửa nhường lệnh ghi thành công, lỗi vẫn tự trả lời."""
    m = may_bcn
    c = _gieo_bcn(m)
    kh = m.rs_drive
    h = c['h']
    for pt, duong, ai, kw, ma, mong in (
            ('POST', D0 + '/tao-file', 'xem', {}, 403, 'rust'),
            ('POST', D1 + '/tao-file', 'admin', {}, 422, 'rust'),
            ('POST', D0 + '/tao-file', 'nv', {}, 200, 'python'),
            ('POST', D0 + '/tao-file', 'nv', {}, 409, 'rust'),
            ('PUT', D0 + '/ky-theo-doi', 'nv', {'json': {'ky': 'a'}}, 200, 'python'),
            ('PUT', D0 + '/nhap-tay', 'nv', {'json': {'thon': 'Khác'}}, 422, 'rust'),
            ('POST', D2 + '/cap-nhat', 'admin', {}, 422, 'rust'),
            ('POST', D0 + '/cap-nhat', 'nv', {}, 200, 'python'),
            ('GET', D0 + '/tai-file', 'nv', {}, 200, 'rust')):
        r = kh.request(pt, _dien(duong, c), headers=h[ai], **kw)
        assert (r.status_code, r.headers.get('x-banin-cua', 'python')) == (ma, mong), (pt, duong, r.text[:300])
    # nhường trước khi ghi: kho chỉ có tệp của bản Python (file, tóm tắt) + tệp gieo sẵn
    with sessionmaker_(m) as p:
        so_tep = p.execute(text('SELECT count(*) FROM tep')).scalar()
    assert sum(1 for f in m.kho.rglob('*') if f.is_file() and not f.name.endswith('.tam')) == so_tep - 1     # db4: tệp gieo đã mất


def test_tai_file_header_va_nhat_ky(may_bcn):
    m = may_bcn
    c = _gieo_bcn(m)
    r = m.rs.post(_dien(D0 + '/tao-file', c), headers=c['h']['nv'])
    assert r.status_code == 200 and r.headers['x-banin-cua'] == 'rust'
    r = m.rs.get(_dien(D0 + '/tai-file', c), headers=c['h']['xem'])
    assert r.headers['x-banin-cua'] == 'rust'
    assert r.headers['content-type'] == 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    # dau_ten_file (#1033): filename ASCII kèm filename*=UTF-8'' cùng tên, cả tên ASCII (Kiểm tổng #760)
    assert r.headers['content-disposition'] == (
        'attachment; filename="BAO_CAO_CONG_VIEC.xlsx"; filename*=UTF-8\'\'BAO_CAO_CONG_VIEC.xlsx')
    wb = openpyxl.load_workbook(io.BytesIO(r.content))
    assert wb.sheetnames[:3] == ['TỔNG HỢP', 'Alpha', 'Beta']
    with sessionmaker_(m) as p:
        nk = p.execute(text(
            "SELECT hanh_dong, sau::text FROM nhat_ky WHERE doi_tuong = 'bao_cao_ngay' ORDER BY id")).all()
    assert [(h, json.loads(s)) for h, s in nk] == [('them', {'thon': ['Alpha', 'Beta']}), ('tai_ve', {'tep': 'BAO_CAO_CONG_VIEC.xlsx'})]
