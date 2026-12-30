"""Kiểm trùng xuyên trang (POST /api/v1/dia-ban/{id}/kiem-trung thân JSON, GET ?ma=&sheet_parcel= — trung_tam/kiem_trung.py): từng loại khóa (mã GCN, tờ–thửa, số
CCCD) trên năm nơi Tiếp nhận / Nhập đơn / Rà soát OCR / Sổ theo dõi / Đã làm, chỉ khớp ĐỦ khóa, đơn / hồ sơ đã hủy không tính, CCCD ghi nhật ký (che
số), quyền theo địa bàn, không lộ địa bàn khác, giới hạn mỗi nhóm."""

from datetime import date

import pytest
from sqlalchemy import select

from trung_tam import kiem_trung as KT
from trung_tam import mo_hinh as M
from trung_tam import theo_doi as TD
from trung_tam import tiep_nhan as TN

NGAY = date(2026, 11, 20)
CCCD = '001234567890'


@pytest.fixture
def hai_dia_ban(phien):
    a, b = M.Locality(ma='tinh_t/xa_a', ten_tinh='Tỉnh T', ten_xa='Xã A'), M.Locality(ma='tinh_t/xa_b', ten_tinh='Tỉnh T', ten_xa='Xã B')
    phien.add_all([a, b])
    phien.commit()
    return a, b


def _tn(db, ma, trang_thai='cho_chuyen'):
    return M.IntakeDossier(dia_ban_id=db.id, ngay=NGAY, thon='Thôn Một', ma=ma, khoa_ma=TN.error()[0].dossier_code_key(ma), trang_thai=trang_thai)


def _don(db, ma, ho_ten, form=None, trang_thai='da_luu'):
    return M.RegistrationForm(dia_ban_id=db.id, ma_khach=f'k-{ma}-{ho_ten}', ma=ma, khoa_ma=TN.error()[0].dossier_code_key(ma), thon='Thôn Một', ho_ten=ho_ten, mau='nn1',
                     form=form or {}, ngay_luu=NGAY, trang_thai=trang_thai, nguon='may_tinh')


def _so(db, ma_to_thua, thu_tu, **cot):
    to, _, thua = ma_to_thua.partition('_')
    dong = {'Mã tờ-thửa': ma_to_thua, 'Số tờ bản đồ': to, 'Số thứ tự thửa đất': thua, **cot}
    return M.ParcelTracking(dia_ban_id=db.id, tab='THEO DÕI', ma_to_thua=ma_to_thua, thu_tu=thu_tu, **TD._row_values(dong))


def _phien_ocr(phien, db, ma='ocr_thon_mot'):
    po = M.OcrSession(dia_ban_id=db.id, ma=ma, manifest={'don_vi': 'Thôn Một'})
    phien.add(po)
    phien.flush()
    return po


def _rs(po, ma_ho_so, n, **gia_tri):
    return M.ReviewRow(phien_ocr_id=po.id, bang='ra_soat.xlsx', ma_dong=f'{ma_ho_so}#{n}', ma_ho_so=ma_ho_so, gia_tri=gia_tri)


def _hoi(kh, h, db_id, **tham_so):
    r = kh.post(f'/api/v1/dia-ban/{db_id}/kiem-trung', json=tham_so, headers=h)
    assert r.status_code == 200, r.text
    kq = r.json()
    assert [n['ma'] for n in kq['nhom']] == list(KT.GROUP)
    return kq['khoa'], {n['ma']: n for n in kq['nhom']}


def _nhan(nhom, ma):
    return sorted(x['nhan'] for x in nhom[ma]['ds'])


def test_quyen_va_khoa_sai(may_khach, vao, hai_dia_ban):
    a, b = hai_dia_ban
    xem = vao('xem@gmail.com', quyen={a.id: 'xem'})
    _, nhom = _hoi(may_khach, xem, a.id, ma='AB 111111')               # quyền xem là đủ; địa bàn trống → mọi nhóm rỗng
    assert all(n['ds'] == [] and n['con_nua'] is False for n in nhom.values())
    r = may_khach.get(f'/api/v1/dia-ban/{b.id}/kiem-trung?ma=AB1', headers=xem)
    assert (r.status_code, r.json()['ma']) == (403, 'khong_du_quyen')
    assert may_khach.get(f'/api/v1/dia-ban/{a.id}/kiem-trung?ma=AB1').status_code == 401
    assert may_khach.get('/api/v1/dia-ban/999999/kiem-trung?ma=AB1', headers=xem).status_code == 404
    for tham_so, truong in (({}, 'ma'), ({'ma': '   '}, 'ma'), ({'to_thua': 'abc'}, 'to_thua'), ({'cccd': '12345'}, 'cccd'),
                            ({'cccd': CCCD + '1'}, 'cccd'), ({'cccd': 'abcdefghijkl'}, 'cccd'), ({'cccd': '12345678'}, 'cccd')):
        r = may_khach.post(f'/api/v1/dia-ban/{a.id}/kiem-trung', json=tham_so, headers=xem)
        assert (r.status_code, r.json()['ma'], r.json().get('truong')) == (422, 'du_lieu_sai', truong), tham_so
    # GET giữ mã / tờ–thửa (cùng kết quả như POST); số CCCD không được nằm trong địa chỉ: GET có cccd → 422, không tra
    r = may_khach.get(f'/api/v1/dia-ban/{a.id}/kiem-trung', params={'ma': 'AB 111111', 'to_thua': '1/1'}, headers=xem)
    assert r.status_code == 200 and [n['ma'] for n in r.json()['nhom']] == list(KT.GROUP)
    for tham_so in ({'cccd': CCCD}, {'ma': 'AB 111111', 'cccd': CCCD}, {'cccd': ''}):
        r = may_khach.get(f'/api/v1/dia-ban/{a.id}/kiem-trung', params=tham_so, headers=xem)
        assert (r.status_code, r.json()['ma'], r.json().get('truong')) == (422, 'du_lieu_sai', 'cccd'), tham_so
        assert CCCD not in r.text
    assert may_khach.post(f'/api/v1/dia-ban/{b.id}/kiem-trung', json={'cccd': CCCD}, headers=xem).status_code == 403
    assert may_khach.post(f'/api/v1/dia-ban/{a.id}/kiem-trung', json={'cccd': CCCD}).status_code == 401


def test_theo_ma_gcn_moi_trang(phien, may_khach, vao, hai_dia_ban):
    a, b = hai_dia_ban
    phien.add_all([_tn(a, 'CS 300012', 'da_chuyen'), _tn(a, 'CS 300012', 'huy'), _tn(a, 'CS 3000123'), _tn(b, 'CS 300012'),
                   _don(a, 'CS 300012', 'Nguyễn Văn Đức'), _don(a, 'CS 300012', 'Đơn đã hủy', trang_thai='huy'), _don(a, 'CS 3000123', 'Mã dài hơn'),
                   _don(b, 'CS 300012', 'Người xã B'),
                   _so(a, '12_45', 0, **{'Hồ sơ GCN/GT': 'CS 300012'}), _so(a, '12_46', 1, **{'Đơn ĐKĐĐ': 'cs300012'}), _so(a, '12_47', 2, **{'Hồ sơ GCN/GT': 'CS 3000123'}),
                   _so(b, '12_45', 0, **{'Hồ sơ GCN/GT': 'CS 300012'}),
                   M.DoneRow(dia_ban_id=a.id, dong=5, ma='CS 300012', khoa_ma=TN.error()[0].dossier_code_key('CS 300012'), chu='Nguyễn Văn Đức'),
                   M.DoneRow(dia_ban_id=a.id, dong=6, ma='CS 3000123', khoa_ma=TN.error()[0].dossier_code_key('CS 3000123')),
                   M.DoneRow(dia_ban_id=b.id, dong=5, ma='CS 300012', khoa_ma=TN.error()[0].dossier_code_key('CS 300012'))])
    po, po_b = _phien_ocr(phien, a), _phien_ocr(phien, b)
    phien.add_all([_rs(po, 'CS 300012', 1, C='CS 300012', H='Nguyễn Văn Đức'), _rs(po, 'HS khac', 1, C='cs300012', H='Trần Thị B'),
                   _rs(po, 'CS 3000123', 1, C='CS 3000123', H='Mã dài hơn'), _rs(po_b, 'CS 300012', 1, C='CS 300012', H='Người xã B')])
    phien.commit()
    h = vao('xem@gmail.com', quyen={a.id: 'xem'})
    for ma in ('cs300012', 'CS 300012', ' cs  300012 '):
        khoa, nhom = _hoi(may_khach, h, a.id, ma=ma)
        assert list(khoa) == ['ma']
        assert [x['nhan'] for x in nhom['tiep_nhan']['ds']] == ['CS 300012']                       # khớp đủ, đã hủy / mã dài hơn / xã B không ra
        assert nhom['tiep_nhan']['ds'][0]['khop'] == ['ma'] and 'Đã chuyển' in nhom['tiep_nhan']['ds'][0]['phu']
        assert _nhan(nhom, 'nhap_don') == ['Nguyễn Văn Đức']
        assert sorted(x['dong'] for x in nhom['ra_soat_ocr']['ds']) == ['CS 300012#1', 'HS khac#1']    # mã hồ sơ hoặc ô C
        assert nhom['ra_soat_ocr']['ds'][0]['phien'] == 'ocr_thon_mot'
        assert sorted(x['ma_to_thua'] for x in nhom['so_theo_doi']['ds']) == ['12_45', '12_46']        # mã hồ sơ GCN/GT hoặc mã đơn
        assert [x['dong'] for x in nhom['da_lam']['ds']] == [5]
    ids_b = {x['id'] for x in _hoi(may_khach, vao('admin@gmail.com', 'admin'), b.id, ma='cs300012')[1]['tiep_nhan']['ds']}
    assert ids_b and not ids_b & {x['id'] for x in _hoi(may_khach, h, a.id, ma='cs300012')[1]['tiep_nhan']['ds']}


def test_theo_to_thua_moi_trang(phien, may_khach, vao, hai_dia_ban):
    a, b = hai_dia_ban
    thua = lambda to, th: {'than': {'mau': 'nn1', 'du_lieu': {'to': to, 'thua': th}}}       # noqa: E731
    phien.add_all([_tn(a, 'AB 12045'),
                   _don(a, 'M1', 'Đơn một thửa', thua('12', '45')), _don(a, 'M2', 'Đơn nhiều thửa', {'than': {'mau': 'nnN', 'du_lieu': {
                       'cac_thua': [{'to': '7', 'thua': '8'}, {'to': '12', 'thua': '45'}]}}}),
                   _don(a, 'M3', 'Đơn điện thoại', {'form': {'parcel': {'sheet': 12, 'number': 45}}}), _don(a, 'M4', 'Thửa khác', thua('12', '456')),
                   _don(a, 'M5', 'Đã hủy', thua('12', '45'), trang_thai='huy'), _don(b, 'M1', 'Xã B', thua('12', '45')),
                   _so(a, '12_45', 0), _so(a, '12_456', 1), _so(b, '12_45', 0),
                   M.DoneRow(dia_ban_id=a.id, dong=3, ma='', to_thua='12_45'), M.DoneRow(dia_ban_id=a.id, dong=4, ma='', to_thua='12_456'),
                   M.DoneRow(dia_ban_id=b.id, dong=3, ma='', to_thua='12_45')])
    po = _phien_ocr(phien, a)
    phien.add_all([_rs(po, 'HS1', 1, H='Theo BĐĐC', V='12', W='45'), _rs(po, 'HS2', 1, H='Theo GCN', T='012', U='45'), _rs(po, 'HS4', 1, H='Lệch', V='12', W='46')])
    phien.commit()
    h = vao('xem@gmail.com', quyen={a.id: 'xem'})
    for q in ('12/45', 'tờ 12 thửa 45', '12-45', '12_45'):
        khoa, nhom = _hoi(may_khach, h, a.id, to_thua=q)
        assert khoa == {'to_thua': ['12', '45']}, q
        assert nhom['tiep_nhan']['ds'] == []                            # Tiếp nhận không có tờ / thửa
        assert set(_nhan(nhom, 'nhap_don')) == {'Đơn điện thoại', 'Đơn một thửa', 'Đơn nhiều thửa'}, q
        assert set(_nhan(nhom, 'ra_soat_ocr')) == {'Theo BĐĐC', 'Theo GCN'}, q
        assert [x['ma_to_thua'] for x in nhom['so_theo_doi']['ds']] == ['12_45'], q
        assert [x['dong'] for x in nhom['da_lam']['ds']] == [3], q


def test_cccd_khop_du_so_va_ghi_nhat_ky(phien, may_khach, vao, hai_dia_ban):
    a, b = hai_dia_ban
    phien.add_all([_don(a, 'D1', 'Chủ ở form', {'than': {'mau': 'nn1', 'du_lieu': {'cccd': CCCD}}}),
                   _don(a, 'D2', 'Chủ ở thẻ đọc', {'cccd': {'so': CCCD, 'ho_ten': 'X'}}),
                   _don(a, 'D3', 'Chủ điện thoại', {'form': {'idNumber': CCCD}}),
                   _don(a, 'D4', 'Số khác', {'than': {'mau': 'nn1', 'du_lieu': {'cccd': CCCD[:-1] + '1'}}}),
                   _don(a, 'D5', 'Một phần', {'than': {'mau': 'nn1', 'du_lieu': {'cccd': CCCD + '9'}}}),
                   _don(a, 'D6', 'Đã hủy', {'than': {'mau': 'nn1', 'du_lieu': {'cccd': CCCD}}}, trang_thai='huy'),
                   _don(b, 'D7', 'Xã B', {'than': {'mau': 'nn1', 'du_lieu': {'cccd': CCCD}}})])
    po, po_b = _phien_ocr(phien, a), _phien_ocr(phien, b)
    phien.add_all([_rs(po, 'HS1', 1, H='Dòng I đủ', I='0012 3456 7890'), _rs(po, 'HS2', 1, H='Dòng I thiếu', I='00123456789'),
                   _rs(po, 'HS3', 1, H='Dòng I Chết', I='Chết'), _rs(po_b, 'HS1', 1, H='Xã B', I=CCCD)])
    phien.commit()
    h = vao('xem@gmail.com', quyen={a.id: 'xem'})
    n_truoc = len(phien.scalars(select(M.AuditLog).where(M.AuditLog.hanh_dong == 'tim_cccd')).all())
    khoa, nhom = _hoi(may_khach, h, a.id, cccd='001 234.567-890')      # bỏ khoảng trắng / chấm / gạch
    assert khoa == {'cccd': '********7890'}                            # trả lại số đã che
    assert set(_nhan(nhom, 'nhap_don')) == {'Chủ ở form', 'Chủ ở thẻ đọc', 'Chủ điện thoại'}
    assert _nhan(nhom, 'ra_soat_ocr') == ['Dòng I đủ']
    assert all(nhom[m]['ds'] == [] for m in ('tiep_nhan', 'so_theo_doi', 'da_lam'))
    assert all(x['khop'] == ['cccd'] for x in nhom['nhap_don']['ds'])
    phien.expire_all()
    nk = phien.scalars(select(M.AuditLog).where(M.AuditLog.hanh_dong == 'tim_cccd').order_by(M.AuditLog.id)).all()
    assert len(nk) == n_truoc + 1                                      # đúng MỘT dòng cho một lượt hỏi
    d = nk[-1]
    assert (d.doi_tuong, d.dia_ban_id, d.nguoi_dung_id is not None) == ('kiem_trung', a.id, True)
    assert d.sau == {'so_cccd': '********7890', 'so_ket_qua': 4} and CCCD not in str(d.sau) and CCCD not in str(d.doi_tuong_id)
    _hoi(may_khach, h, a.id, ma='AB 111111')                           # hỏi theo mã / tờ–thửa không ghi dòng CCCD
    phien.expire_all()
    assert len(phien.scalars(select(M.AuditLog).where(M.AuditLog.hanh_dong == 'tim_cccd')).all()) == n_truoc + 1
    r = may_khach.post(f'/api/v1/dia-ban/{a.id}/kiem-trung', json={'cccd': '123'}, headers=h)    # khóa sai: không ghi
    assert r.status_code == 422
    r = may_khach.get(f'/api/v1/dia-ban/{a.id}/kiem-trung', params={'cccd': CCCD}, headers=h)     # CCCD trong địa chỉ: từ chối, không ghi
    assert r.status_code == 422
    phien.expire_all()
    assert len(phien.scalars(select(M.AuditLog).where(M.AuditLog.hanh_dong == 'tim_cccd')).all()) == n_truoc + 1


def test_ket_hop_bo_qua_va_gioi_han(phien, may_khach, vao, hai_dia_ban):
    a, _ = hai_dia_ban
    n = KT.PER_GROUP
    don = _don(a, 'CS 700001', 'Đơn đang mở')
    phien.add_all([don] + [_tn(a, 'CS 700001') for _ in range(n + 1)])
    phien.commit()
    h = vao('xem@gmail.com', quyen={a.id: 'xem'})
    _, nhom = _hoi(may_khach, h, a.id, ma='CS 700001')
    assert (len(nhom['tiep_nhan']['ds']), nhom['tiep_nhan']['con_nua']) == (n, True)
    assert [x['id'] for x in nhom['nhap_don']['ds']] == [don.id]
    _, nhom = _hoi(may_khach, h, a.id, ma='CS 700001', bo_qua_don=don.id, bo_qua_tn=nhom['tiep_nhan']['ds'][0]['id'])
    assert nhom['nhap_don']['ds'] == [] and (len(nhom['tiep_nhan']['ds']), nhom['tiep_nhan']['con_nua']) == (n, False)
    khoa, nhom = _hoi(may_khach, h, a.id, ma='CS 700001', to_thua='1/1', cccd=CCCD)        # nhiều khóa một lượt
    assert khoa['to_thua'] == ['1', '1'] and khoa['cccd'].endswith('7890') and khoa['ma'] == 'cs700001'


def test_dong_loai_bo_o_nhieu_ma_va_so_cccd_co_dau_ngan(phien, may_khach, vao, hai_dia_ban):
    a, _ = hai_dia_ban
    ma = TN.error()[0].dossier_code_key('CS 300012')
    phien.add_all([_so(a, '3_1', 0, **{'Hồ sơ GCN/GT': 'AB 111111, CS 300012'}), _so(a, '3_2', 1, **{'Đơn ĐKĐĐ': 'AB 2222;\nCS 300012 '}),
                   _so(a, '3_3', 2, **{'Hồ sơ GCN/GT': 'CS 3000123'}),
                   _don(a, 'D1', 'Số có cách', {'than': {'mau': 'nn1', 'du_lieu': {'cccd': '001 234.567-890'}}}),
                   _don(a, 'D2', 'Số khác', {'than': {'mau': 'nn1', 'du_lieu': {'cccd': '001 234 567 891'}}}),
                   M.DoneRow(dia_ban_id=a.id, dong=1, ma='CS 300012', khoa_ma=ma)])
    po = _phien_ocr(phien, a)
    phien.add_all([_rs(po, 'HS1', 1, H='Còn hiệu lực', C='CS 300012'), _rs(po, 'HS2', 1, H='Đã loại', C='CS 300012'),
                   _rs(po, 'HS3', 1, H='Hai số', I=f'{CCCD} / 009999999999'), _rs(po, 'HS4', 1, H='Số dính', I='9' + CCCD)])
    phien.flush()
    phien.scalars(select(M.ReviewRow).where(M.ReviewRow.ma_ho_so == 'HS2')).one().trang_thai = 'Loại bỏ'
    phien.commit()
    h = vao('xem@gmail.com', quyen={a.id: 'xem'})
    _, nhom = _hoi(may_khach, h, a.id, ma='CS 300012')
    assert [x['nhan'] for x in nhom['ra_soat_ocr']['ds']] == ['Còn hiệu lực']        # dòng Loại bỏ không tính
    assert sorted(x['ma_to_thua'] for x in nhom['so_theo_doi']['ds']) == ['3_1', '3_2']       # ô nhiều mã: tách từng mã, so đủ
    _, nhom = _hoi(may_khach, h, a.id, cccd=CCCD)
    assert _nhan(nhom, 'nhap_don') == ['Số có cách']                                  # dấu cách / chấm / gạch trong số lưu
    assert _nhan(nhom, 'ra_soat_ocr') == ['Hai số']                                   # nhiều số trong ô I; số dính vào số khác không tính


def test_truy_van_qua_han_tra_503_qua_tai(phien, may_khach, vao, hai_dia_ban, monkeypatch):
    from sqlalchemy import text
    a, _ = hai_dia_ban
    h = vao('xem@gmail.com', quyen={a.id: 'xem'})
    monkeypatch.setattr(KT, 'QUERY_LIMIT', '200ms')
    monkeypatch.setitem(KT._HANDLERS, 'ra_soat_ocr', lambda phien, *_: phien.execute(text('select pg_sleep(3)')) and {})
    r = may_khach.post(f'/api/v1/dia-ban/{a.id}/kiem-trung', json={'cccd': CCCD}, headers=h)
    assert (r.status_code, r.json()['ma'], r.headers.get('Retry-After')) == (503, 'qua_tai', '3')
    phien.expire_all()
    assert phien.scalars(select(M.AuditLog).where(M.AuditLog.hanh_dong == 'tim_cccd')).all() == []     # lượt không xong thì không ghi nhật ký
