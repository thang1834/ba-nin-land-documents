"""Tab Báo cáo ngày qua cửa Rust trên NHIỀU BỘ DỮ LIỆU GIẢ (kiểm chéo PR #735): nhiều thôn, tên thôn / TDP / đơn vị phiên viết NFD lẫn
NFC, Địa chỉ 2 cấp (Phường), bảng quy đổi tờ, thôn cũ, sổ bàn giao; file báo cáo cũ (ngày thực hiện thứ Bảy / ngày lễ, số H tự đếm bị gõ
đè, số nhập tay, kỳ tự ghi / nhập tay) với tóm tắt lượt trước; địa bàn chưa khai thôn mà có file (thôn theo tên sheet); địa bàn có thôn mà
rỗng số liệu. Mỗi bộ: chạy chuỗi yêu cầu trên máy chủ Python rồi trên cửa (gieo lại như nhau), so mã / header / thân, ảnh chụp mọi bảng
và tệp trong kho — xlsx so CHẶT bằng trung_tam/so_xlsx (giá trị, kiểu từng ô, cột, dòng, vùng gộp…), tóm tắt JSON so từng byte sau khi
thay giờ. Dữ liệu giả, không PII."""

import io
import json
import unicodedata
from datetime import datetime

import httpx
import openpyxl
import pytest
from openpyxl.styles import PatternFill
from sqlalchemy import text

from trung_tam import mo_hinh as M
from trung_tam import so_xlsx

from . import so_cua
from .test_cua_rust import Cua
from .test_cua_rust_bao_cao_ngay import FILE, TOM, _bo_tep, _kho, _sha, _than, may_bcn  # noqa: F401 — fixture dùng chung
from .test_cua_rust_ghi import GIO, B, _anh, _dien, _gieo, _so_anh, sessionmaker_

U = '/api/v1/dia-ban/{%s}/bao-cao-ngay'
D0, D1, D2, D3 = (U % f'db{i}' for i in range(4))


def nfd(s):
    return unicodedata.normalize('NFD', s)


THON = [(nfd('Thôn Đông'), ['3', '4'], {nfd('Đông Cũ'): ['1'], 'Tây': ['2']}), ('Xóm Trại', ['5'], {}), ('TDP Số 1', [], {}),
        (nfd('Bến Nội'), ['12'], {})]
QUY_DOI = {'xa_cu': [{'ten': 'Cũ A', 'to_tu': 1, 'to_den': 50, 'cong': 100}, {'ten': '', 'to_tu': 51, 'to_den': 9999, 'cong': 200}]}
# (TDP của phiên Bước 1, phiên, [(Mã tờ-thửa, Sheet nguồn, Tên chủ, Xã 3 cấp, Tờ 3 cấp)])
B1 = [('Thôn Đông', 'p_dong', [('3_1', 'Đất ở - Có chủ', 'NGUYEN A', '', ''), ('3_2', 'Đất ở - Chưa có chủ', '', '', ''),
                               ('4_7', 'NN - Có chủ', 'B', 'Xã Cũ A', '1'), ('4_8', 'NN - Chưa có chủ', '', '', ''),
                               ('3_9', 'Đất UBND', '', '', ''), ('1_5', 'Đất khác', 'C', '', '')]),
      (nfd('Xóm Trại'), 'p_trai', [('5_1', 'Đất ở - Có chủ', 'D', '', ''), ('5_2', 'Đất ở - Có chủ', 'E', '', ''),
                                   ('5_3', 'NN - Có chủ', '', '', ''), ('3_1', 'Đất ở - Có chủ', 'trùng thửa TDP trước', '', '')]),
      ('TDP Số 1', 'p_tdp1', [('60_1', 'NN - Chưa có chủ', '', '', ''), ('60_2', 'Đất khác', 'F', '', '')])]
# (phiên, đơn vị, [(Mã hồ sơ, Trạng thái, C, T, U, V, W, Z)])
RA_SOAT = [(nfd('ocr_Đông'), nfd('Thôn Đông'), [('HD1', 'Đã kiểm', 'AB 1', '', '', '3', '1', 'ONT'), ('HD2', 'Đã kiểm', 'AB 2', '', '', '4', '7', 'LUC'),
                                                ('HD3', 'Chưa kiểm', 'AB 3', '', '', '3', '2', ''), ('HD4', 'Loại bỏ', 'AB 4', '', '', '3', '9', ''),
                                                ('HD5', 'Đã kiểm', 'AB 5', '', '', '77', '1', 'ONT')]),
           ('OCR_trai', 'Xóm Trại', [('HT1', 'Đã kiểm', 'CX 1', '', '', '5', '1', ''), ('HT2', 'Đã kiểm', 'CX 2', '', '', '5', '3', 'BHK')]),
           ('ddk_trai', 'Xóm Trại', [('CHUACOGIAY_07519_5_2', 'Đã kiểm', 'CHUACOGIAY_07519_5_2', '5', '2', '', '', '')]),
           ('ocr_ben', nfd('Bến Nội'), [('HB1', 'Đã kiểm', 'BN 1', '', '', '12', '4', 'ONT')])]
BAN_GIAO = [('HD1', 'ocr_dong'), ('HT1', 'OCR_trai'), ('hd2', 'ocr_dong')]


def _gieo_bo(m, file_cu=None):
    """_gieo + bộ dữ liệu nhiều thôn ở db0; db2 chưa khai thôn (Bước 1 theo TDP trùng tên sheet của file cũ); db3 có thôn, rỗng số
    liệu. file_cu = {(db, đường dẫn): nội dung} gieo sẵn vào kho + cây tệp."""
    c = _gieo(m)
    for f in m.kho.rglob('*'):
        if f.is_file():
            f.unlink()
    with sessionmaker_(m) as p:
        db = [p.get(M.Locality, c[f'db{i}']) for i in range(5)]
        p.execute(text('DELETE FROM thon WHERE dia_ban_id = :d'), {'d': db[0].id})
        db[0].cau_hinh = {'quy_doi_to': QUY_DOI, 'dia_chi_2_cap': {'xa_moi': 'Phường Cẩm Lý', 'tinh_moi': 'Bắc Ninh'}}
        for i, (ten, to, cu) in enumerate(THON):
            p.add(M.Hamlet(dia_ban_id=db[0].id, ten=ten, thu_tu=i, to_ban_do=to, thon_cu=cu))
        for d, tdps in ((db[0], B1), (db[2], B1[:2])):
            for k, (tdp, phien, ds) in enumerate(tdps):
                p.add_all([M.ParcelClassification(dia_ban_id=d.id, tdp=tdp, thu_tu_tdp=k, phien=phien, ma_to_thua=ma,
                                          gia_tri={'Sheet nguồn': sh, 'Tên chủ': chu, 'Thông tin chủ': '', 'Xã 3 cấp': x3,
                                                   'Số tờ bản đồ (3 cấp)': t3})
                           for ma, sh, chu, x3, t3 in ds])
        p.add(M.ParcelOwnerAssignment(dia_ban_id=db[0].id, ma_to_thua='3_9', gia_tri={'Tên chủ': 'UBND XA'}))
        p.add(M.OwnerAssignmentEdit(dia_ban_id=db[0].id, ma_to_thua='4_8', gia_tri={'Tên chủ': 'LE C', 'luc': {'Tên chủ': '2026-11-20 09:00:00'}}))
        p.add(M.ParcelTracking(dia_ban_id=db[0].id, tab='THEO DÕI', ma_to_thua='3_2', thu_tu=0, khoa_tim='', da_nop_gcn=False,
                            da_nop_don=False, gia_tri={'Mã tờ-thửa': '3_2', 'Xã 3 cấp': 'Xã Cũ A', 'Số tờ bản đồ (3 cấp)': '2'}))
        for ma, dv, dong in RA_SOAT:
            po = M.OcrSession(dia_ban_id=db[0].id, ma=ma, tong_ket={'don_vi': dv})
            p.add(po)
            p.flush()
            for i, (hs, tt, *o) in enumerate(dong):
                p.add(M.ReviewRow(phien_ocr_id=po.id, bang='ra_soat.xlsx', ma_dong=f'{hs}#{i}', ma_ho_so=hs, trang_thai=tt,
                                   gia_tri={k: v for k, v in zip('CTUVWZ', o) if v}))
        for hs, ph in BAN_GIAO:
            p.add(M.Handover(dia_ban_id=db[0].id, bao_cao=f'dot/{ph}/bao_cao/a.xlsx', ma_ho_so=hs, khoa_ma=hs.lower(), phien=ph,
                            ngay=datetime(2026, 11, 14).date()))
        p.add_all([M.Hamlet(dia_ban_id=db[3].id, ten=nfd('Một Ấp'), thu_tu=0, to_ban_do=['5']),
                   M.Hamlet(dia_ban_id=db[3].id, ten='Hai', thu_tu=1)])
        for (i, duong), nd in (file_cu or {}).items():
            t = M.FileRecord(sha256=_kho(m, nd), co=len(nd))
            p.add(t)
            p.flush()
            p.add(M.LocalityFile(dia_ban_id=db[i].id, duong=duong, tep_id=t.id))
        p.commit()
    return c


def _tep_kho(m, db_id, duong):
    with sessionmaker_(m) as p:
        s = p.execute(text('SELECT t.sha256 FROM tep_dia_ban d JOIN tep t ON t.id = d.tep_id WHERE d.dia_ban_id = :d AND d.duong = :p'),
                      {'d': db_id, 'p': duong}).scalar()
    return None if s is None else (m.kho / s[:2] / s[2:4] / s).read_bytes()


def _lam_cu(nd, ky):
    """File của một lượt cập nhật bản Python → file "cũ": ngày thực hiện thứ Bảy 21/11/2026 / lễ 02/09/2026, số D dòng đầu lệch (lượt
    sau ghi đè + đổi ngày), ô H tự đếm bị gõ đè (thành nhập tay), ô H nhập tay, ô I bị xóa, phân khai nhập tay, kỳ theo dõi `ky`."""
    wb = openpyxl.load_workbook(io.BytesIO(nd))
    tong = wb['TỔNG HỢP']
    tong['A2'].value = ky
    tong.cell(6, 3).value = 120
    for ws in wb.worksheets[1:]:
        if not isinstance(ws.cell(7, 3).value, int) or not isinstance(ws.cell(7, 4).value, int):
            continue                                            # sheet phụ / thôn chưa có số
        for r in range(7, 14):
            ws.cell(r, 11).value = datetime(2026, 11, 21) if r % 2 else datetime(2026, 9, 2)
            ws.cell(r, 11).number_format = 'dd/mm/yyyy'
        ws.cell(7, 4).value += 1
        if isinstance(ws.cell(7, 8).value, int):
            ws.cell(7, 8).value += 5                            # ô xám, số khác lượt trước: người gõ đè trong Excel
        ws.cell(9, 8).value = 7
        ws.cell(9, 8).fill = PatternFill('solid', fgColor='FFF1D6')
        ws.cell(8, 9).value = None
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _tom_cu(nd):
    tt = json.loads(nd)
    tt.update(luc='2026-11-21T23:00:05', ngay='2026-11-21')
    return json.dumps(tt, ensure_ascii=False, indent=1).encode('utf-8')


@pytest.fixture(scope='module')
def file_cu(may_bcn):
    """Tệp cũ dựng bằng chính máy chủ Python trên bộ dữ liệu (tạo + cập nhật), rồi sửa như người dùng / lượt trước."""
    m = may_bcn
    c = _gieo_bo(m)
    for d in (D0,):
        assert m.py.post(_dien(d + '/tao-file', c), headers=c['h']['nv']).status_code == 200
        r = m.py.post(_dien(d + '/cap-nhat', c), headers=c['h']['nv'])
        assert r.status_code == 200, r.text
    f0, t0 = _tep_kho(m, c['db0'], FILE), _tep_kho(m, c['db0'], TOM)
    return {(0, FILE): _lam_cu(f0, 'Kỳ theo dõi: đến 21/11/2026'), (0, TOM): _tom_cu(t0),
            (2, FILE): _lam_cu(f0, 'Kỳ theo dõi: Quý IV năm 2026')}


NHAP_DONG = {'thon': 'Thôn Đông', 'phan_khai_2026': 9_999_999, 'phan_khai_2027': 0,
             'ban_giao': {'o_co': {'giao_gcn': 3, 'giao_don': 0}, 'nn_co': {'giao_gcn': None, 'giao_don': None},
                          'ngoai': {'giao_don': 2}, 'o_khong': {}}}

BUOC_MOI = [   # bộ 1: chưa có file nào — tạo, cập nhật, nhập tay đè, kỳ đổi qua lại
    B('tt0', 'nv', 'GET', D0 + '/trang-thai'),
    B('tao0', 'nv', 'POST', D0 + '/tao-file'),
    B('cn0', 'nv', 'POST', D0 + '/cap-nhat'),
    B('bc0', 'xem', 'GET', D0 + '/bao-cao'),
    B('nt_dong_nfc', 'nv', 'PUT', D0 + '/nhap-tay', json=NHAP_DONG),
    B('nt_dong_nfd', 'nv', 'PUT', D0 + '/nhap-tay', json={**NHAP_DONG, 'thon': nfd('thôn đông'), 'phan_khai_2026': None}),
    B('nt_trai', 'nv', 'PUT', D0 + '/nhap-tay', json={'thon': nfd('Xóm Trại'), 'ban_giao': {'o_co': {'giao_gcn': 1, 'giao_don': 1}}}),
    B('nt_ben', 'admin', 'PUT', D0 + '/nhap-tay', json={'thon': 'TDP Số 1', 'phan_khai_2027': 5}),
    B('cn1', 'nv', 'POST', D0 + '/cap-nhat'),
    B('ky_tay', 'nv', 'PUT', D0 + '/ky-theo-doi', json={'ky': 'Quý IV'}),
    B('cn2', 'nv', 'POST', D0 + '/cap-nhat'),
    B('bc2', 'nv', 'GET', D0 + '/bao-cao'),
    B('ky_rong', 'nv', 'PUT', D0 + '/ky-theo-doi', json={'ky': ''}),
    B('cn3', 'nv', 'POST', D0 + '/cap-nhat'),
    B('ky_giong_tu_dong', 'nv', 'PUT', D0 + '/ky-theo-doi', json={'ky': 'đến 01/01/2026'}),
    B('cn4', 'nv', 'POST', D0 + '/cap-nhat'),
    B('nt_xoa_tay', 'nv', 'PUT', D0 + '/nhap-tay', json={'thon': 'Thôn Đông', 'ban_giao': {'o_co': {}, 'ngoai': {}}}),
    B('cn5', 'nv', 'POST', D0 + '/cap-nhat'),
    B('bc5', 'nv', 'GET', D0 + '/bao-cao'),
    B('tt5', 'nv', 'GET', D0 + '/trang-thai'),
    B('tai5', 'xem', 'GET', D0 + '/tai-file'),
    # db3: có thôn (NFD), rỗng số liệu
    B('tao_rong', 'admin', 'POST', D3 + '/tao-file'),
    B('cn_rong', 'admin', 'POST', D3 + '/cap-nhat'),
    B('cn_rong2', 'admin', 'POST', D3 + '/cap-nhat'),
    B('bc_rong', 'admin', 'GET', D3 + '/bao-cao'),
    B('nt_rong', 'admin', 'PUT', D3 + '/nhap-tay', json={'thon': 'Một Ấp', 'phan_khai_2026': 3}),
    B('tt_rong', 'admin', 'GET', D3 + '/trang-thai'),
    # db2: chưa khai thôn, chưa có file; db1: chưa khai thôn — cuối chuỗi (_bo_seq)
    B('cn_db2_chua', 'admin', 'POST', D2 + '/cap-nhat'),
    B('cn_db1', 'admin', 'POST', D1 + '/cap-nhat'),
]

BUOC_CU = [    # bộ 2: file cũ + tóm tắt lượt trước (db0), file cũ kỳ nhập tay không có tóm tắt (db2, chưa khai thôn)
    B('tt_cu', 'nv', 'GET', D0 + '/trang-thai'),
    B('bc_cu', 'nv', 'GET', D0 + '/bao-cao'),
    B('cn_cu', 'nv', 'POST', D0 + '/cap-nhat'),
    B('bc_cu1', 'nv', 'GET', D0 + '/bao-cao'),
    B('tt_cu1', 'nv', 'GET', D0 + '/trang-thai'),
    B('nt_cu', 'nv', 'PUT', D0 + '/nhap-tay', json={'thon': nfd('Thôn Đông'), 'ban_giao': {'nn_co': {'giao_gcn': None, 'giao_don': 4}}}),
    B('cn_cu2', 'nv', 'POST', D0 + '/cap-nhat'),
    B('tai_cu', 'nv', 'GET', D0 + '/tai-file'),
    B('tt_db2', 'admin', 'GET', D2 + '/trang-thai'),
    B('bc_db2', 'admin', 'GET', D2 + '/bao-cao'),
    B('cn_db2', 'admin', 'POST', D2 + '/cap-nhat'),
    B('nt_db2', 'admin', 'PUT', D2 + '/nhap-tay', json={'thon': 'Xóm Trại', 'phan_khai_2026': 1}),
    B('cn_db2b', 'admin', 'POST', D2 + '/cap-nhat'),
    B('tt_db2b', 'admin', 'GET', D2 + '/trang-thai'),
    B('tao_db2', 'admin', 'POST', D2 + '/tao-file'),
]


def _chay(m, kh, buoc, file_cu):
    """kh: client, hoặc hàm (số thứ tự bước) → client (chuỗi trộn hai bản)."""
    c = _gieo_bo(m, file_cu)
    ra = []
    for i, b in enumerate(buoc):
        kw = {k: _dien(v, c) for k, v in b['kw'].items()}
        ra.append((kh(i) if callable(kh) else kh).request(b['pt'], _dien(b['duong'], c), headers=c['h'][b['ai']], **kw))
    tep = {}
    with sessionmaker_(m) as p:
        for db_id, duong, s in p.execute(text('SELECT d.dia_ban_id, d.duong, t.sha256 FROM tep_dia_ban d JOIN tep t ON t.id = d.tep_id '
                                              'ORDER BY d.id')).all():
            tep[(db_id, duong)] = (m.kho / s[:2] / s[2:4] / s).read_bytes()
    return ra, _bo_seq(_anh(m)), tep


def _bo_seq(anh):
    """Chỗ khác không phải lỗi giữa hai bản, bỏ khỏi ảnh chụp:
    - bảng `tep` (sha256 / số byte xlsx khác — gói zip) và `tep_dia_ban.tep_id`: nội dung tệp so riêng (so_xlsx / JSON);
    - `phien_ban` của tóm tắt JSON: tóm tắt mang `luc` tới giây — hai lượt Cập nhật trong cùng một giây ra cùng byte (tep_dia_ban.ghi
      giữ, không tăng phiên bản); bản Rust nhanh hơn nên số lần trùng giây khác bản Python.
    Lưu ý (ghi trong báo cáo kiểm chéo): ▶ Cập nhật khi CHƯA có file mà không cập nhật được (422) — bản Python đã ghi file vừa tạo rồi
    rollback (đốt một số của dãy id tep / tep_dia_ban), bản Rust không ghi: id của dòng tạo SAU đó lệch nhau. Chuỗi để các ca đó cuối."""
    anh = _bo_tep(anh)
    anh.pop('tep', None)
    for d in anh.get('tep_dia_ban', ()):
        d['tep_id'] = 'BỎ'
        if d['duong'].endswith('.json'):
            d['phien_ban'] = 'BỎ'
    return anh


def _so_hai_ban(m, buoc, file_cu=None, kh_rs=None):
    ra_py, anh_py, tep_py = _chay(m, m.py, buoc, file_cu)
    ra_rs, anh_rs, tep_rs = _chay(m, kh_rs or m.rs, buoc, file_cu)
    lech = []
    for b, a, r in zip(buoc, ra_py, ra_rs):
        if a.status_code != r.status_code:
            lech.append(f'{b["ten"]}: mã {a.status_code} / {r.status_code} {r.text[:200]}')
        h = [{k: v for k, v in t.headers.multi_items() if k not in so_cua.BO_HEADER} for t in (a, r)]
        lech += [f'{b["ten"]}: header {k}' for k in sorted(set(h[0]) | set(h[1])) if h[0].get(k) != h[1].get(k)]
        if a.content[:2] == b'PK':
            lech += [f'{b["ten"]}: {x}' for x in so_xlsx.number_of(io.BytesIO(a.content), io.BytesIO(r.content))[:20]]
        elif _than(a) != _than(r):
            lech.append(f'{b["ten"]}: thân khác byte\n  py {_than(a)[:600]}\n  rs {_than(r)[:600]}')
        if kh_rs is None and (ai := r.headers.get('x-banin-cua', 'python')) != b['mong']:
            lech.append(f'{b["ten"]}: {ai} trả lời, mong {b["mong"]}')
    if (x := _so_anh(anh_py, anh_rs)):
        lech += x[:30] + [f'py tep_dia_ban {anh_py["tep_dia_ban"]}', f'rs tep_dia_ban {anh_rs["tep_dia_ban"]}']
    if tep_py.keys() != tep_rs.keys():
        lech.append(f'cây tệp: {sorted(tep_py)} / {sorted(tep_rs)}')
    for k in sorted(tep_py.keys() & tep_rs.keys()):
        a, r = tep_py[k], tep_rs[k]
        if a[:2] == b'PK':
            lech += [f'tệp {k}: {x}' for x in so_xlsx.number_of(io.BytesIO(a), io.BytesIO(r))[:20]]
        elif GIO.sub('GIỜ', a.decode('utf-8', 'replace')) != GIO.sub('GIỜ', r.decode('utf-8', 'replace')):
            lech.append(f'tệp {k}: khác byte')
    assert not lech, '\n'.join(lech)
    return {b['ten']: r for b, r in zip(buoc, ra_rs)}


def test_bo_moi_nhieu_thon_nfd_quy_doi(may_bcn):
    j = _so_hai_ban(may_bcn, BUOC_MOI)
    print('cn0', j['cn0'].json())
    assert j['cn0'].json()['so_thon'] >= 2 and j['cn5'].status_code == 200
    assert j['cn_rong'].json()['ma'] == 'khong_cap_nhat_duoc' and j['cn_rong2'].json()['ma'] == 'khong_cap_nhat_duoc'
    assert j['bc2'].json()['ky'] == 'Quý IV'
    assert j['tao_rong'].json()['thon'] == [nfd('Một Ấp'), 'Hai']


def test_bo_file_cu_tom_tat_luot_truoc(may_bcn, file_cu):
    j = _so_hai_ban(may_bcn, BUOC_CU, file_cu)
    assert j['cn_cu'].status_code == 200 and j['cn_db2'].status_code == 200 and j['tao_db2'].status_code == 409
    assert j['bc_db2'].json()['ky'] == 'Quý IV năm 2026'


def test_tron_hai_ban_python_doc_file_rust_dung(may_bcn, file_cu):
    """Lịch 23:00 (Python) và người bấm trên cửa (Rust) cùng sửa một file: bước lẻ chạy bản Python, bước chẵn chạy cửa — kết quả như
    chuỗi toàn Python (Python đọc đúng file / tóm tắt bản Rust dựng và ngược lại)."""
    m = may_bcn
    _so_hai_ban(m, BUOC_MOI, kh_rs=lambda i: m.py if i % 2 else m.rs)
    _so_hai_ban(m, BUOC_CU, file_cu, kh_rs=lambda i: m.rs if i % 2 else m.py)


def test_google_sheet_can_ca_drive_lan_kho_tep(may_bcn):
    """`google_sheet` của trạng thái = _co_drive (token Drive VÀ kho tệp): cửa có token mà chưa đặt kho tệp → false như bản Python."""
    m = may_bcn
    c = _gieo_bo(m)
    cua = Cua(m.cong_py, {**m.bien, 'TRUNG_TAM_KHO_TEP': '', 'TRUNG_TAM_KHO_DRIVE_TOKEN': str(m.tm / 'token_gia.json')},
              m.tm / 'cua_drive_khong_kho.log')
    try:
        with httpx.Client(base_url=cua.goc, headers=so_cua.CUNG_HOST, timeout=60, limits=httpx.Limits(max_keepalive_connections=20, keepalive_expiry=1.0)) as kh:
            r = kh.get(_dien(D0 + '/trang-thai', c), headers=c['h']['nv'])
    finally:
        cua.dong()
    assert r.status_code == 200 and r.headers.get('x-banin-cua') == 'rust', r.text[:300]
    assert r.json()['google_sheet'] is False


def test_ghi_dong_thoi_khong_de_mat_so(may_bcn):
    """Khóa tư vấn của địa bàn: nhiều lệnh nhập tay / kỳ cùng lúc trên cửa (mỗi lệnh đọc – sửa – ghi cả file) không đè mất số của nhau."""
    from concurrent.futures import ThreadPoolExecutor
    m = may_bcn
    c = _gieo_bo(m)
    h = c['h']['nv']
    assert m.rs.post(_dien(D0 + '/tao-file', c), headers=h).status_code == 200
    viec = [('PUT', D0 + '/nhap-tay', {'thon': t, 'phan_khai_2026': 100 + i}) for i, (t, _, _) in enumerate(THON)] * 3
    viec.append(('PUT', D0 + '/ky-theo-doi', {'ky': 'đồng thời'}))
    with ThreadPoolExecutor(len(viec)) as ex:
        ra = list(ex.map(lambda v: m.rs.request(v[0], _dien(v[1], c), headers=h, json=v[2]), viec))
    assert all(r.status_code == 200 and r.headers.get('x-banin-cua') == 'rust' for r in ra), [r.text[:200] for r in ra]
    bc = m.rs.get(_dien(D0 + '/bao-cao', c), headers=h).json()
    assert [t['phan_khai_2026'] for t in bc['tong_hop']] == [100 + i for i in range(len(THON))] and bc['ky'] == 'đồng thời'
