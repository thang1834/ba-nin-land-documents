"""Kiểm chéo tuyến ghi trang Nhập đơn qua cửa Rust (PR #676) — ca riêng, khác cấu trúc chuỗi của test_cua_rust_ghi_nhap_don.py:

- chuỗi thứ hai: đơn / hồ sơ của người khác cùng địa bàn (sửa được — phien_ban cũ 409, hủy 403; 24/11/2026), không quyền 403, đơn đã hủy, đổi tên / đổi thửa (Thông tin chủ đổi
  theo / trả về), đơn nhiều thửa có số, đơn điện thoại (form.form.parcel), đầu vào lạ (số âm, mã đơn đang mở chữ số Unicode, form có
  may_quan_tri không phải dict — Python 500 khi trả đơn, bản Rust phải nhường chứ không lưu);
- lượt lịch sử: các dòng lich_su chia theo `luot` đúng như Python (mỗi yêu cầu một lượt), người / email / nguồn 'tay';
- hai yêu cầu cùng lúc trên một đơn / một mã / một thửa: kết quả (mã trả lời, bảng) như Python."""

import threading
from collections import Counter

import pytest
from sqlalchemy import text

from .test_cua_rust_ghi import GIO, GIO_PHUT, B, _anh, _dien, _so_anh, _so_tra_loi
from .test_cua_rust_ghi_nhap_don import DB, DCC, S, _bo_luc, _don, _gieo_nd, may_nd  # noqa: F401 — fixture dùng lại

D = '/api/v1/don/{%s}'


def _nnn(ma_khach, ma, cac, ho_ten, **kw):
    return {'ma_khach': ma_khach, 'ma': ma, 'thon': 'Beta', 'ho_ten': ho_ten, 'mau': 'nnN',
            'form': {'than': {'mau': 'nnN', 'du_lieu': {'cac_thua': cac}}}, **kw}


BUOC = [
    # đơn của nv: điền 2_1 (Đất UBND trống Thông tin chủ)
    B('a_luu', 'nv', 'POST', DB + '/don', luu='da', json=_don('web-a', 'CC 001', '2', '1', 'Nguyễn  Văn A', tep={'don': S['s1'], 'cccd': S['s6']})),
    # nv3 cùng địa bàn sửa đơn của nv (24/11/2026): phien_ban cũ → 409, hủy → 403 — chưa đổi gì để các bước sau giữ phien_ban
    B('a_nv3_sua', 'nv3', 'POST', DB + '/don', json=_don('web-a', 'CC 001', '2', '1', 'X', phien_ban=0)),
    B('a_nv3_doi_ma', 'nv3', 'POST', DB + '/don', json=_don('web-a', 'CC 009', '2', '1', 'X', phien_ban=0)),
    B('a_nv3_ky_bu', 'nv3', 'POST', D % 'da' + '/ky-bu', json={'phien_ban': 0, 'chu_ky': S['s2'], 'don': S['s3']}),
    B('a_nv3_ky_bu_thieu_tep', 'nv3', 'POST', D % 'da' + '/ky-bu', json={'phien_ban': 1, 'chu_ky': S['s9'], 'don': S['s3']}),
    B('a_nv3_bo_sung', 'nv3', 'POST', D % 'da' + '/bo-sung-cccd', json={'phien_ban': 1, 'cccd': S['s6']}),
    B('a_xem_ky_bu', 'xem', 'POST', D % 'da' + '/ky-bu', json={'phien_ban': 1, 'chu_ky': S['s2'], 'don': S['s3']}),
    B('a_nv2_huy', 'nv2', 'DELETE', D % 'da' + '?phien_ban=1'),
    B('a_nv3_huy', 'nv3', 'DELETE', D % 'da' + '?phien_ban=1'),
    B('a_chua_dang_nhap', None, 'DELETE', D % 'da' + '?phien_ban=1'),
    B('a_ky_bu_tep_dia_ban_khac', 'nv', 'POST', D % 'da' + '/ky-bu', json={'phien_ban': 1, 'chu_ky': S['khac'], 'don': S['s3']}),
    B('a_admin_ky_bu', 'admin', 'POST', D % 'da' + '/ky-bu', khoa='k-a', json={'phien_ban': 1, 'chu_ky': S['s2'], 'don': S['s3']}),
    B('a_khoa_lap_khac', 'admin', 'POST', D % 'da' + '/ky-bu', khoa='k-a', json={'phien_ban': 2, 'chu_ky': S['s2'], 'don': S['s3']}),
    B('a_doi_ten', 'nv', 'POST', DB + '/don', json=_don('web-a', 'CC 001', '2', '1', 'Nguyễn Văn Bê', phien_ban=2)),
    B('a_doi_thua', 'nv', 'POST', DB + '/don', json=_don('web-a', 'CC 001', '177', '1', 'Nguyễn Văn Bê', phien_ban=3)),
    # nv3 cùng thửa 177_1, tên khác → lệch chủ; bảng đối chiếu của nv3 có cả đơn của nv (cùng địa bàn, 24/11/2026)
    B('e_nv3_luu', 'nv3', 'POST', DB + '/don', luu='de', json=_don('web-e', 'CC 005', '177', '1', 'Khác Người')),
    B('e_dcc_nv3', 'nv3', 'GET', DCC),
    B('e_dcc_admin', 'admin', 'GET', DCC),
    B('e_dcc_id_trung', 'nv3', 'POST', DCC + '/giu-nguyen', json={'ids': ['177_1|{de}', '177_1|{de}', '177_1|{da}']}),
    B('e_dcc_id_so', 'nv3', 'POST', DCC + '/giu-nguyen', 'python', json={'ids': [1]}),
    # đơn nhiều thửa (số nguyên / số thực / thửa trống / không phải dict), sửa với số viết mũ
    B('n_luu', 'nv', 'POST', DB + '/don', luu='dn', json=_nnn('web-n', 'CC 010', [
        {'to': 130, 'thua': 1}, {'to': '10', 'thua': 1.0}, {'to': '', 'thua': ''}, 'x', {'to': '2', 'thua': '1'}], 'Vũ  Nhiều')),
    B('n_sua_mu', 'nv', 'POST', DB + '/don', json=_nnn('web-n', 'CC 010', [{'to': 1.3E2, 'thua': 1E0}, {'to': '10', 'thua': 1}],
                                                       'Vũ Nhiều', phien_ban=1)),
    # đơn điện thoại: thửa ở form.form.parcel
    B('p_dt', 'nv', 'POST', DB + '/don', json={'ma_khach': 'dt-p', 'ma': 'CC 020', 'thon': 'Alpha', 'ho_ten': 'Điện Thoại Mới',
                                               'mau': 'dat_o', 'nguon': 'dien_thoai', 'form': {'form': {'parcel': {'sheet': '10', 'number': '1'}}}}),
    # hủy rồi lưu đè / hủy lại / ký bù đơn đã hủy
    B('a_huy', 'nv', 'DELETE', D % 'da' + '?phien_ban=4'),
    B('a_luu_sau_huy', 'nv', 'POST', DB + '/don', json=_don('web-a', 'CC 001', '177', '1', 'Lại')),
    B('a_huy_lai', 'nv', 'DELETE', D % 'da' + '?phien_ban=5'),
    B('a_bo_sung_da_huy', 'nv', 'POST', D % 'da' + '/bo-sung-cccd', json={'phien_ban': 6, 'cccd': S['s6']}),
    B('a_ma_cu_dung_lai', 'nv', 'POST', DB + '/don', json=_don('web-a2', 'cc  001', '2', '1', 'Mã Cũ')),
    # bổ sung CCCD: bản cũ, không có, đơn đã chuyển (gỡ OCR → Python)
    B('b_luu', 'nv', 'POST', DB + '/don', luu='db_', json=_don('web-b', 'CC 002', '1', '9', 'Bê', don_id='00{don_mo}')),
    B('b_bo_sung_ban_cu', 'nv', 'POST', D % 'db_' + '/bo-sung-cccd', json={'phien_ban': 7, 'cccd': S['s6']}),
    B('b_bo_sung', 'nv', 'POST', D % 'db_' + '/bo-sung-cccd', json={'phien_ban': 1, 'cccd': S['s6'], 'sau': S['s5']}),
    B('b_bo_sung_khong_co', 'nv', 'POST', '/api/v1/don/999999/bo-sung-cccd', json={'phien_ban': 1, 'cccd': S['s6']}),
    B('ch_bo_sung', 'nv', 'POST', D % 'don_ch' + '/bo-sung-cccd', 'python', json={'phien_ban': 1, 'cccd': S['s6']}),
    # đầu vào lạ
    B('x_so_thua_am', 'nv', 'POST', DB + '/don', 'python', json={**_don('web-x', 'CC 030', '1', '1', 'X'), 'so_thua': -1}),
    B('x_don_id_unicode', 'nv', 'POST', DB + '/don', 'python', json=_don('web-x', 'CC 030', '1', '1', 'X', don_id='١٢')),
    B('x_don_id_chu', 'nv', 'POST', DB + '/don', json=_don('web-x', 'CC 030', '1', '1', 'X', don_id='12a')),
    B('x_ma_khach_dai', 'nv', 'POST', DB + '/don', json=_don('w' * 81, 'CC 031', '1', '1', 'X')),
    B('x_mqt_chu', 'nv', 'POST', DB + '/don', 'python', bo=('loi', 'ma_loi'),
      json={**_don('web-m', 'CC 040', '1', '1', 'X'), 'form': {'may_quan_tri': 'x'}}),
    B('x_mqt_ds_sua', 'nv', 'POST', DB + '/don', 'python', bo=('loi', 'ma_loi'),
      json={**_don('web-x', 'CC 030', '1', '1', 'X'), 'form': {'may_quan_tri': [1]}}),
    B('x_mqt_rong', 'nv', 'POST', DB + '/don', json={**_don('web-m', 'CC 040', '1', '1', 'X'), 'form': {'may_quan_tri': 0}}),
    B('x_tep_thieu_501', 'nv', 'POST', DB + '/tep/thieu', json={'sha256': [S['s1']] * 501}),
    B('x_tep_thieu_hoa', 'nv', 'POST', DB + '/tep/thieu', json={'sha256': [S['s1'].upper()]}),
    B('x_tep_thieu_xuong_dong', 'nv', 'POST', DB + '/tep/thieu', json={'sha256': [S['s1'] + '\n']}),
    B('x_tep_thieu_so', 'nv', 'POST', DB + '/tep/thieu', 'python', json={'sha256': [1]}),
    B('x_ky_bu_xuong_dong', 'nv', 'POST', D % 'db_' + '/ky-bu', json={'phien_ban': 2, 'chu_ky': S['s2'] + '\n', 'don': S['s3']}),
    B('x_td_phien_ban_lon', 'nv', 'PATCH', '/api/v1/so-theo-doi/{td0}', 'python', json={'phien_ban': 2 ** 40, 'thay_doi': {'Ghi chú': 'a'}}),
    B('x_td_nfd', 'nv', 'PATCH', '/api/v1/so-theo-doi/{td0}', json={'phien_ban': 1, 'thay_doi': {'Ghi chú': 'Nguyễn  ', 'Ghi chú ': 'x'}}),
    B('x_qc_nfd', 'nv', 'PUT', DB + '/ban-do/quy-chu', json={'so_to': '1', 'ma': '1_7', 'gia_tri': {'chu': 'Đồng Mới'},
                                                             'goc': {'chu': 'Cũ hơn'}}),
    B('x_dcc_bang_cuoi', 'admin', 'GET', DCC),
]


def _chay(m, kh):
    c = _gieo_nd(m)
    c['h'][None] = {}
    ra = []
    for b in BUOC:
        dau = dict(c['h'][b['ai']])
        if b['khoa'] is not None:
            dau['Idempotency-Key'] = b['khoa']
        r = kh.request(b['pt'], _dien(b['duong'], c), headers=dau, **{k: _dien(v, c) for k, v in b['kw'].items()})
        if b['luu']:
            assert r.status_code in (200, 201), (b['ten'], r.status_code, r.text[:300])
            c[b['luu']] = r.json()['id']
        ra.append(r)
    with m.engine.connect() as kn:
        dong = kn.execute(text('SELECT id, luot, nguoi_dung_id, email, thiet_bi_id, nguon, bang FROM lich_su ORDER BY id')).all()
    return ra, _bo_luc(_anh(m)), dong


def _nhom_luot(dong):
    """Các dòng lich_su chia theo lượt: [[id…]] (thứ tự lượt theo dòng đầu)."""
    nhom = {}
    for d in dong:
        nhom.setdefault(d.luot, []).append(d.id)
    return sorted(nhom.values())


def test_chuoi_kiem_cheo(may_nd):
    ra_py, anh_py, ls_py = _chay(may_nd, may_nd.py)
    ra_rs, anh_rs, ls_rs = _chay(may_nd, may_nd.rs)
    lech = []
    for b, a, r in zip(BUOC, ra_py, ra_rs):
        if kq := _so_tra_loi(a, r, b['bo']):
            lech.append(f'{b["ten"]}: {", ".join(kq[:6])} | py {a.text[:200]} | rs {r.text[:200]}')
        elif not b['bo'] and 'idempotent-replayed' not in r.headers and GIO_PHUT.sub('GIỜ', GIO.sub('GIỜ', a.text)) != GIO_PHUT.sub('GIỜ', GIO.sub('GIỜ', r.text)):
            lech.append(f'{b["ten"]}: thân khác byte')
        if (ai := r.headers.get('x-banin-cua', 'python')) != b['mong']:
            lech.append(f'{b["ten"]}: {ai} trả lời, mong {b["mong"]}')
    assert not lech, '\n'.join(lech)
    assert not (kq := _so_anh(anh_py, anh_rs)), '\n'.join(kq[:30])
    # lượt lịch sử: cùng cách chia dòng theo yêu cầu; người / email / thiết bị / nguồn như Python
    assert _nhom_luot(ls_py) == _nhom_luot(ls_rs)
    assert [d[2:] for d in ls_py] == [d[2:] for d in ls_rs]
    assert {d.nguon for d in ls_rs if d.nguoi_dung_id is not None} == {'tay'}     # dòng không người: dữ liệu gieo ('khac')
    j = {b['ten']: r for b, r in zip(BUOC, ra_rs)}
    assert [j[k].json()['ma'] for k in ('a_nv3_sua', 'a_nv3_doi_ma', 'a_nv3_ky_bu', 'a_nv3_bo_sung')] == ['du_lieu_doi', 'du_lieu_doi', 'du_lieu_doi',
                                                                                                         'da_co_gt']
    assert (j['a_xem_ky_bu'].status_code, j['a_nv2_huy'].status_code, j['a_nv3_huy'].status_code) == (403, 403, 403)
    assert j['a_nv3_huy'].json()['ma'] == 'khong_du_quyen'
    assert j['a_nv3_ky_bu_thieu_tep'].json()['ma'] == 'thieu_tep'
    assert j['e_nv3_luu'].json()['lech_chu'] == 1 and j['a_huy'].json()['tra_chu'] == 1
    assert j['x_mqt_chu'].status_code == 500 and j['x_mqt_rong'].status_code == 201
    assert {d['don_id'] for d in j['e_dcc_nv3'].json()['dong']} == {d['don_id'] for d in j['e_dcc_admin'].json()['dong']}


# ------------------------------------------------------------------------------------------------------------ hai người cùng lúc
def _cung_luc(kh, yeu_cau):
    """Gửi các yêu cầu cùng lúc (rào chắn) → [(mã, thân)] theo thứ tự gửi."""
    rao = threading.Barrier(len(yeu_cau))
    ra = [None] * len(yeu_cau)

    def chay(i, pt, duong, dau, json):
        rao.wait()
        r = kh.request(pt, duong, headers=dau, json=json)
        ra[i] = (r.status_code, r.headers.get('x-banin-cua', 'python'), r.json().get('ma') if r.status_code >= 400 else None)
    luong = [threading.Thread(target=chay, args=(i, *y)) for i, y in enumerate(yeu_cau)]
    for t in luong:
        t.start()
    for t in luong:
        t.join()
    return ra


def _canh_tranh(m, kh):
    c = _gieo_nd(m)
    nv, nv3 = c['h']['nv'], c['h']['nv3']
    duong = _dien(DB, c) + '/don'
    r = kh.post(duong, headers=nv, json=_don('web-c', 'CC 100', '1', '7', 'Cùng Lúc', tep={'don': S['s1']}))
    assert r.status_code == 201, r.text
    id_ = r.json()['id']
    ket = {
        # cùng mã, hai ma_khach khác nhau: khóa tư vấn theo địa bàn → một 201, một 409 trung_ma
        'cung_ma': _cung_luc(kh, [('POST', duong, nv, _don('web-c1', 'CC 200', '1', '1', 'Một')),
                                  ('POST', duong, nv3, _don('web-c2', 'CC 200', '1', '1', 'Hai'))]),
        # lưu thay đổi cùng phiên bản: FOR UPDATE rồi so phiên bản → một 200, một 409 du_lieu_doi
        'sua': _cung_luc(kh, [('POST', duong, nv, _don('web-c', 'CC 100', '1', '7', 'Sửa Một', phien_ban=1)),
                              ('POST', duong, nv, _don('web-c', 'CC 100', '1', '7', 'Sửa Hai', phien_ban=1))]),
        # ký bù cùng phiên bản
        'ky_bu': _cung_luc(kh, [('POST', f'/api/v1/don/{id_}/ky-bu', nv, {'phien_ban': 2, 'chu_ky': S['s2'], 'don': S['s3']}),
                                ('POST', f'/api/v1/don/{id_}/ky-bu', nv, {'phien_ban': 2, 'chu_ky': S['s4'], 'don': S['s5']})]),
        # dùng tên đơn cho cùng một thửa (khóa theo thửa): người sau thấy dòng đã hết lệch
        'dung_ten': _cung_luc(kh, [('POST', _dien(DCC, c) + '/dung-ten-don', nv, {'ids': [f'1_7|{id_}', 'x']}),
                                   ('POST', _dien(DCC, c) + '/dung-ten-don', nv, {'ids': [f'1_7|{id_}']})]),
    }
    return {k: sorted((s, ma) for s, _, ma in v) for k, v in ket.items()}, ket, _bo_luc(_anh(m))


def test_hai_nguoi_cung_luc(may_nd):
    kq_py, _, anh_py = _canh_tranh(may_nd, may_nd.py)
    kq_rs, tho, anh_rs = _canh_tranh(may_nd, may_nd.rs)
    assert kq_py == kq_rs, (kq_py, kq_rs)
    assert kq_rs['cung_ma'] == [(201, None), (409, 'trung_ma')]
    assert kq_rs['sua'] == [(200, None), (409, 'du_lieu_doi')] and kq_rs['ky_bu'] == [(200, None), (409, 'du_lieu_doi')]
    assert Counter(ai for v in tho.values() for _, ai, _ in v)['rust'] >= 4
    # đơn nào thắng thì tùy nhịp — chỉ so số dòng và những bảng không phụ thuộc người thắng
    for bang in ('don_dkdd', 'nhat_ky', 'su_kien', 'quy_chu_sua', 'khoa_lap', 'lich_su'):
        assert len(anh_py[bang]) == len(anh_rs[bang]), bang
