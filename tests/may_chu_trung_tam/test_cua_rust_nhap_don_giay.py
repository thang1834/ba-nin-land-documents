"""Trang Nhập đơn qua cửa Rust — dựng giấy không ghi gì (rust/crates/may_chu/src/tuyen_ghi/nhap_don_giay.rs: xem trước, Word, dấu phân
loại Bước 1; src/tuyen/nhap_don_mac_dinh.rs: danh sách chọn của form) trùng máy chủ Python. Cùng cách so với test_cua_rust_ghi.py (chạy
lần lượt Python rồi cửa trên cùng CSDL thử, so trả lời + ảnh chụp mọi bảng), dữ liệu gieo của test_cua_rust_ghi_nhap_don (Bước 1, đơn
đang mở). HTML so từng byte; file Word so từng phần như tests/test_don_rust.py (XML chuẩn hóa C14N — gói zip của crate `don` chép phần
không đụng, python-docx nén lại)."""

import re

from trung_tam import ra_soat as RS

from .test_cua_rust_ghi import GIO, B, _anh, _dien, _so_anh, _so_tra_loi
from .test_cua_rust_ghi_nhap_don import _gieo_nd, may_nd  # noqa: F401 — fixture dùng chung (kho tệp, CSDL thử)

DOCX = 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'
DB = '/api/v1/dia-ban/{db0}/nhap-don'
DAT_O = {'mau': 'dat_o', 'du_lieu': {'ho_ten': ' nguyễn  văn A ', 'nam_sinh': '1970', 'cccd': '001090000001', 'dia_chi': 'Thôn Alpha',
                                    'to': '1', 'thua': '7', 'dia_chi_thua': 'Xóm 1', 'dien_tich': '120.5', 'dt_chung': '20',
                                    'loai_dat': 'ODT+CLN', 'thoi_diem_ngay': '2000-01-02', 'nguon_goc': 'Nhà nước giao đất để quản lý',
                                    'giay_to': ['CCCD', 'Sổ hộ khẩu', ''], 'x_la': 1}}
NN1 = {'mau': 'nn1', 'du_lieu': {'ho_ten': 'Trần Thị B', 'to': '2', 'thua': '9', 'thoi_diem': 'trước 1980', 'thoi_han': 'Lâu dài',
                                 'dien_tich': 'abc'}}
NNN = {'mau': 'nnN', 'du_lieu': {'ho_ten': 'Lê Văn C\x01', 'cac_thua': [
    {'to': '1', 'thua': '1', 'dien_tich': '100', 'loai_dat': 'LUC'}, {'dia_chi': 'Xóm 2', 'thoi_han': 'Lâu dài'},
    {'to': '3', 'thua': '5a', 'dien_tich': '50,5'}]}}
TB = {**DAT_O, 'giay': 'tb', 'tb': {'so': '12/TB', 'ngay': '2026-11-20', 'ngay_dk': '19/11/2026', 'xac_nhan': 'Đủ điều kiện.',
                                     'noi_nhan': '- Như trên;\n- Lưu.'}}
TB_NNN = {**NNN, 'giay': 'tb'}


def _sua(than, **du_lieu):
    return {**than, 'du_lieu': {**than['du_lieu'], **du_lieu}}


BUOC = [
    # --- danh sách chọn của form
    B('md_db0', 'nv', 'GET', DB + '/mac-dinh?thon=alpha'),
    B('md_db0_ca_xa', 'xem', 'GET', DB + '/mac-dinh'),
    B('md_db1', 'admin', 'GET', '/api/v1/dia-ban/{db1}/nhap-don/mac-dinh?thon=x'),
    B('md_thon_dai', 'nv', 'GET', DB + '/mac-dinh?thon=' + 'a' * 121, 'python'),
    B('md_khong_quyen', 'nv2', 'GET', DB + '/mac-dinh'),
    B('md_khong_db', 'nv', 'GET', '/api/v1/dia-ban/999999/nhap-don/mac-dinh'),
    # --- xem trước
    B('xt_dat_o', 'nv', 'POST', DB + '/xem-truoc', json=DAT_O),
    B('xt_nn1', 'xem', 'POST', DB + '/xem-truoc', json=NN1),
    B('xt_nnN', 'nv', 'POST', DB + '/xem-truoc', 'python', json=NNN),             # trang Danh sách các thửa đất khổ ngang: nhường
    B('xt_tb', 'nv', 'POST', DB + '/xem-truoc', json=TB),
    B('xt_tb_nnN', 'nv', 'POST', DB + '/xem-truoc', json=TB_NNN),
    B('xt_tb_ngay_sai', 'nv', 'POST', DB + '/xem-truoc', json={**TB, 'tb': {**TB['tb'], 'ngay': '2026-13-01'}}),
    B('xt_db1', 'admin', 'POST', '/api/v1/dia-ban/{db1}/nhap-don/xem-truoc', json=NN1),
    B('xt_mau_sai', 'nv', 'POST', DB + '/xem-truoc', json={**DAT_O, 'mau': 'khac'}),
    B('xt_ngoac', 'nv', 'POST', DB + '/xem-truoc', json=_sua(DAT_O, ho_ten='A {{ B }}')),
    B('xt_ngay_tuong_lai', 'nv', 'POST', DB + '/xem-truoc', json=_sua(DAT_O, thoi_diem_ngay='2999-01-01')),
    B('xt_thieu', 'nv', 'POST', DB + '/xem-truoc', json={'giay': 'x', 'tb': None, 'don_id': 'x' * 41}),
    B('xt_du_lieu_null', 'nv', 'POST', DB + '/xem-truoc', json={'mau': 'dat_o', 'du_lieu': None}),
    B('xt_long', 'nv', 'POST', DB + '/xem-truoc', 'python', json=_sua(DAT_O, ho_ten='x' * 501)),
    B('xt_so_chu', 'nv', 'POST', DB + '/xem-truoc', 'python', json={**DAT_O, 'don_rev': '3'}),
    B('xt_don_id_sai', 'nv', 'POST', DB + '/xem-truoc', json={**DAT_O, 'don_id': 'abc'}),
    B('xt_don_id_khong_co', 'nv', 'POST', DB + '/xem-truoc', json={**DAT_O, 'don_id': '999999'}),
    B('xt_don_id_nguoi_xem', 'xem', 'POST', DB + '/xem-truoc', json={**DAT_O, 'don_id': '{don_mo}'}),
    B('xt_don_id_co', 'nv', 'POST', DB + '/xem-truoc', json={**DAT_O, 'don_id': '{don_mo}'}),
    B('xt_don_id_so', 'nv', 'POST', DB + '/xem-truoc', json={**DAT_O, 'don_id': '{don_mo}'}),
    B('xt_chung_quyen', 'nv', 'POST', DB + '/xem-truoc', 'python', json=_sua(DAT_O, chung_quyen=[{'ho_ten': 'B'}])),   # trang 15a: nhường
    B('xt_chung_quyen_null', 'nv', 'POST', DB + '/xem-truoc', json=_sua(NN1, chung_quyen=None)),
    B('xt_khong_quyen', 'nv2', 'POST', DB + '/xem-truoc', json=DAT_O),
    B('xt_khong_db', 'nv', 'POST', '/api/v1/dia-ban/999999/nhap-don/xem-truoc', json=DAT_O),
    B('xt_khong_dang_nhap', None, 'POST', DB + '/xem-truoc', json=DAT_O),
    # --- Word
    B('word_dat_o', 'nv', 'POST', DB + '/word', json=DAT_O),
    B('word_nnN', 'nv', 'POST', DB + '/word', 'python', json=NNN),
    B('word_tb', 'nv', 'POST', DB + '/word', 'python', json=TB),      # Word Thông báo chỉ trùng C14N (kiểm chéo): nhường
    B('word_ten_rong', 'nv', 'POST', DB + '/word', json=_sua(NN1, ho_ten='Ấ', to='', thua='')),
    B('word_sai', 'nv', 'POST', DB + '/word', json={'mau': 'dat_o'}),
    B('word_chung_quyen', 'nv', 'POST', DB + '/word', 'python', json=_sua(NNN, chung_quyen=[])),
    # --- dấu phân loại Bước 1
    B('thua_db0', 'nv', 'POST', DB + '/thua', json={'thua': [{'to': '1', 'thua': '1'}, {'to': '01', 'thua': '7'}, {'to': '1', 'thua': '99'},
                                                             {'to': '', 'thua': '2'}, {'to': '2', 'thua': '1', 'x': 1}]}),
    B('thua_db1', 'admin', 'POST', '/api/v1/dia-ban/{db1}/nhap-don/thua', json={'thua': [{'to': '1', 'thua': '1'}]}),
    B('thua_rong', 'xem', 'POST', DB + '/thua', json={}),
    B('thua_qua_300', 'nv', 'POST', DB + '/thua', json={'thua': [{}] * 301}),
    B('thua_long', 'nv', 'POST', DB + '/thua', 'python', json={'thua': [{'to': 1}]}),
    B('thua_khong_quyen', 'nv2', 'POST', DB + '/thua', json={'thua': []}),
]

#: tuyến ghi của cửa mà chuỗi này phủ (test_cua_rust_ghi bỏ qua khi kiểm "mọi tuyến đã được bản Rust làm").
TUYEN = {('POST', '/api/v1/dia-ban/{id}/nhap-don/xem-truoc'), ('POST', '/api/v1/dia-ban/{id}/nhap-don/word'),
         ('POST', '/api/v1/dia-ban/{id}/nhap-don/thua')}


def _chay(m, kh):
    c = _gieo_nd(m)
    ra = []
    for b in BUOC:
        kw = {k: _dien(v, c) for k, v in b['kw'].items()}
        if isinstance(kw.get('json', {}).get('don_id'), int) and b['ten'] != 'xt_don_id_so':
            kw['json']['don_id'] = str(kw['json']['don_id'])      # _dien đổi chuỗi chỉ có một chỗ thay thành số; xt_don_id_so giữ số (422)
        ra.append(kh.request(b['pt'], _dien(b['duong'], c), headers=c['h'][b['ai']], **kw))
    return ra, _anh(m)


def _so_word(a, b):
    RS.error()
    import loi_rust_tep
    lech = [f'mã {a.status_code} / {b.status_code}'] if a.status_code != b.status_code else []
    bo = {'content-length', 'date', 'server', 'x-banin-cua', 'x-banin-anh-don', 'x-banin-tuyen', 'x-request-id'}     # mã yêu cầu: so_cua._lech_ma; x-banin-tuyen: header nội bộ, bản Python gắn / cửa Rust bỏ (so_cua.BO_HEADER)
    h = [{k: v for k, v in t.headers.items() if k not in bo} for t in (a, b)]
    lech += [f'header {k}: {h[0].get(k)!r} / {h[1].get(k)!r}' for k in sorted(set(h[0]) | set(h[1])) if h[0].get(k) != h[1].get(k)]
    return lech + [f'phần {p}' for p in loi_rust_tep.number_docx(a.content, b.content)]


def test_chuoi_nhap_don_giay_trung_ban_python(may_nd):
    ra_py, anh_py = _chay(may_nd, may_nd.py)
    ra_rs, anh_rs = _chay(may_nd, may_nd.rs)
    lech = []
    for b, a, r in zip(BUOC, ra_py, ra_rs):
        la_word = a.headers.get('content-type') == DOCX
        kq = _so_word(a, r) if la_word else _so_tra_loi(a, r, b['bo'])
        if not kq and not la_word and GIO.sub('GIỜ', a.text) != GIO.sub('GIỜ', r.text):
            kq = ['thân khác byte']
        if kq:
            lech.append(f'{b["ten"]}: {", ".join(kq[:6])}')
        ai = r.headers.get('x-banin-cua', 'python')
        if ai != b['mong']:
            lech.append(f'{b["ten"]}: {ai} trả lời, mong {b["mong"]}')
    assert not lech, '\n'.join(lech)
    assert not (kq := _so_anh(anh_py, anh_rs)), '\n'.join(kq[:30])
    j = {b['ten']: r for b, r in zip(BUOC, ra_rs)}
    assert {j[k].status_code for k in ('xt_dat_o', 'xt_tb', 'word_dat_o', 'thua_db0', 'md_db0')} == {200}
    assert j['xt_dat_o'].headers['cache-control'] == 'private, no-store' and '<html' in j['xt_dat_o'].json()['html']
    assert j['thua_db0'].json()['co_buoc1'] and j['thua_db1'].json()['thua'][0]['co'] is None
    assert {j[k].status_code for k in ('xt_mau_sai', 'xt_thieu', 'xt_tb_ngay_sai', 'xt_don_id_sai', 'thua_qua_300')} == {422}
    da_lam = {(b['pt'], re.sub(r'\{db\d\}|(?<=/)\d+(?=/|$)', '{id}', b['duong'].split('?')[0]))
              for b, r in zip(BUOC, ra_rs) if r.headers.get('x-banin-cua') == 'rust' and r.status_code < 300}
    assert TUYEN <= da_lam, TUYEN - da_lam
    assert ('GET', '/api/v1/dia-ban/{id}/nhap-don/mac-dinh') in da_lam
