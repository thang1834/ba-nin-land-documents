"""Tìm toàn cục của bảng lệnh Ctrl K (GET /api/v1/dia-ban/{id}/tim?q= — trung_tam/tim.py): từng kiểu truy vấn (mã GCN, tờ–thửa, tên chủ)
trên bốn nhóm Tiếp nhận / Nhập đơn / Rà soát OCR / Sổ theo dõi, chuẩn hóa mã và tên có dấu (cả chữ dấu rời NFD), giới hạn mỗi nhóm + cờ
còn nữa, quyền theo địa bàn, không lộ dữ liệu địa bàn khác. Dữ liệu dựng bằng `phien` — chạy được cả chế độ HTTP thật."""

import unicodedata
from datetime import date

import pytest

from trung_tam import mo_hinh as M
from trung_tam import theo_doi as TD
from trung_tam import tiep_nhan as TN
from trung_tam import tim as TIM

NGAY = date(2026, 11, 20)


@pytest.fixture
def hai_dia_ban(phien):
    a, b = M.Locality(ma='tinh_t/xa_a', ten_tinh='Tỉnh T', ten_xa='Xã A'), M.Locality(ma='tinh_t/xa_b', ten_tinh='Tỉnh T', ten_xa='Xã B')
    phien.add_all([a, b])
    phien.commit()
    return a, b


def _khoa(ma):
    return TN.error()[0].dossier_code_key(ma)


def _tn(db, ma, trang_thai='cho_chuyen', ngay=NGAY):
    return M.IntakeDossier(dia_ban_id=db.id, ngay=ngay, thon='Thôn Một', ma=ma, khoa_ma=_khoa(ma), trang_thai=trang_thai)


def _don(db, ma, ho_ten, form=None, mau='nn1', trang_thai='da_luu', nguon='may_tinh'):
    return M.RegistrationForm(dia_ban_id=db.id, ma_khach=f'k-{ma}-{ho_ten}', ma=ma, khoa_ma=_khoa(ma), thon='Thôn Một', ho_ten=ho_ten, mau=mau,
                     form=form or {}, ngay_luu=NGAY, trang_thai=trang_thai, nguon=nguon)


def _thua(to, thua):
    return {'than': {'mau': 'nn1', 'du_lieu': {'to': to, 'thua': thua}}}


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


def _tim(kh, h, db_id, q):
    r = kh.get(f'/api/v1/dia-ban/{db_id}/tim', params={'q': q}, headers=h)
    assert r.status_code == 200, r.text
    kq = r.json()
    assert [n['ma'] for n in kq['nhom']] == list(TIM.GROUP)
    return kq['kieu'], {n['ma']: n for n in kq['nhom']}


def _nhan(nhom, ma):
    return [x['nhan'] for x in nhom[ma]['ds']]


def test_quyen_va_chuoi_qua_ngan(may_khach, vao, hai_dia_ban):
    a, b = hai_dia_ban
    xem = vao('xem@gmail.com', quyen={a.id: 'xem'})
    kieu, nhom = _tim(may_khach, xem, a.id, 'ab')                      # quyền xem là đủ; địa bàn trống → mọi nhóm rỗng
    assert kieu == 'ten' and all(n['ds'] == [] and n['con_nua'] is False for n in nhom.values())
    r = may_khach.get(f'/api/v1/dia-ban/{b.id}/tim?q=ab', headers=xem)
    assert (r.status_code, r.json()['ma']) == (403, 'khong_du_quyen')
    assert may_khach.get(f'/api/v1/dia-ban/{a.id}/tim?q=ab').status_code == 401
    assert may_khach.get('/api/v1/dia-ban/999999/tim?q=ab', headers=xem).status_code == 404
    for q in ('', 'a', '  a  '):                                       # dưới 2 ký tự (sau khi gộp khoảng trắng)
        r = may_khach.get(f'/api/v1/dia-ban/{a.id}/tim', params={'q': q}, headers=xem)
        assert (r.status_code, r.json()['ma']) == (422, 'du_lieu_sai'), q
    assert may_khach.get(f'/api/v1/dia-ban/{a.id}/tim', params={'q': 'x' * 101}, headers=xem).status_code == 422
    assert _tim(may_khach, vao('admin@gmail.com', 'admin'), b.id, 'ab')[0] == 'ten'      # quản trị viên: mọi địa bàn


def test_theo_ma_gcn(phien, may_khach, vao, hai_dia_ban):
    a, b = hai_dia_ban
    phien.add_all([_tn(a, 'CS 3000123'), _tn(a, 'CS 300012', 'da_chuyen'), _tn(a, 'CS 300012', 'huy'), _tn(a, 'AB 111111'),
                   _tn(b, 'CS 300012'),                                                           # địa bàn khác
                   _don(a, 'CS 300012', 'Nguyễn Văn Đức'), _don(a, 'CS 300012', 'Đơn đã hủy', trang_thai='huy'), _don(b, 'CS 300012', 'Người xã B'),
                   _so(a, '12_45', 0, **{'Hồ sơ GCN/GT': 'CS 300012', 'Thông tin chủ': 'Nguyễn Văn Đức'}), _so(a, '12_46', 1),
                   _so(b, '12_45', 0, **{'Hồ sơ GCN/GT': 'CS 300012'})])
    po, po_b = _phien_ocr(phien, a), _phien_ocr(phien, b)
    phien.add_all([_rs(po, 'CS 300012', 1, C='CS 300012', H='Nguyễn Văn Đức'), _rs(po, 'HS khac', 1, C='cs300012', H='Trần Thị B'),
                   _rs(po, 'AB 1', 1, C='AB 1', H='Lê C'), _rs(po_b, 'CS 300012', 1, C='CS 300012', H='Người xã B')])
    phien.commit()
    h = vao('xem@gmail.com', quyen={a.id: 'xem'})
    for q in ('cs300012', 'CS 300012', ' cs  300012 '):                # hoa thường, khoảng trắng: cùng một khóa mã
        kieu, nhom = _tim(may_khach, h, a.id, q)
        assert kieu == 'ma'
        assert _nhan(nhom, 'tiep_nhan') == ['CS 300012', 'CS 3000123']   # trùng hẳn trước, khớp một phần sau; đã hủy không ra
        assert nhom['tiep_nhan']['ds'][0]['ngay'] == NGAY.isoformat() and 'Đã chuyển' in nhom['tiep_nhan']['ds'][0]['phu']
        assert _nhan(nhom, 'nhap_don') == ['Nguyễn Văn Đức']
        assert [x['dong'] for x in nhom['ra_soat_ocr']['ds']] == ['CS 300012#1', 'HS khac#1']    # theo mã hồ sơ hoặc ô C
        assert nhom['ra_soat_ocr']['ds'][0] | {'phu': ''} == {'phien': 'ocr_thon_mot', 'bang': 'ra_soat.xlsx', 'dong': 'CS 300012#1',
                                                           'nhan': 'Nguyễn Văn Đức', 'phu': ''}
        assert 'Rà soát Thôn Một' in nhom['ra_soat_ocr']['ds'][0]['phu']
        assert [(x['tab'], x['ma_to_thua'], x['nhan']) for x in nhom['so_theo_doi']['ds']] == [('THEO DÕI', '12_45', 'Tờ 12 thửa 45')]
    _, nhom = _tim(may_khach, h, a.id, '300012')                       # chỉ phần số của mã
    assert len(nhom['tiep_nhan']['ds']) == 2
    ids_b = {x['id'] for x in _tim(may_khach, vao('admin@gmail.com', 'admin'), b.id, 'cs300012')[1]['tiep_nhan']['ds']}
    assert ids_b and not ids_b & {x['id'] for x in nhom['tiep_nhan']['ds']}     # không lộ địa bàn khác (và ngược lại)


def test_theo_to_thua(phien, may_khach, vao, hai_dia_ban):
    a, b = hai_dia_ban
    phien.add_all([_tn(a, 'AB 12045'),
                   _don(a, 'M1', 'Đơn một thửa', _thua('12', '45')), _don(a, 'M2', 'Đơn nhiều thửa', {'than': {'mau': 'nnN', 'du_lieu': {
                       'cac_thua': [{'to': '7', 'thua': '8'}, {'to': '12', 'thua': '45'}]}}}, mau='nnN'),
                   _don(a, 'M3', 'Đơn điện thoại', {'form': {'parcel': {'sheet': 12, 'number': 45}}}, nguon='dien_thoai'),
                   _don(a, 'M4', 'Thửa khác', _thua('12', '456')), _don(a, 'M5', 'Tờ khác', _thua('45', '12')),
                   _don(b, 'M1', 'Xã B', _thua('12', '45')),
                   _so(a, '12_45', 0, **{'Thông tin chủ': 'Nguyễn Văn Đức'}), _so(a, '12_456', 1), _so(a, '112_45', 2), _so(b, '12_45', 0)])
    po = _phien_ocr(phien, a)
    phien.add_all([_rs(po, 'HS1', 1, H='Theo BĐĐC', V='12', W='45'), _rs(po, 'HS2', 1, H='Theo GCN', T='012', U='45'),
                   _rs(po, 'HS3', 1, H='Số', V=12, W=45), _rs(po, 'HS4', 1, H='Lệch', V='12', W='46')])
    phien.commit()
    h = vao('xem@gmail.com', quyen={a.id: 'xem'})
    for q in ('12/45', 'tờ 12 thửa 45', 'TO 12 THUA 45', '12-45', '12_45'):
        kieu, nhom = _tim(may_khach, h, a.id, q)
        assert kieu == 'to_thua', q
        assert nhom['tiep_nhan']['ds'] == []                            # Tiếp nhận không có tờ / thửa
        assert set(_nhan(nhom, 'nhap_don')) == {'Đơn điện thoại', 'Đơn một thửa', 'Đơn nhiều thửa'}
        assert set(_nhan(nhom, 'ra_soat_ocr')) == {'Số', 'Theo BĐĐC', 'Theo GCN'}
        assert [x['ma_to_thua'] for x in nhom['so_theo_doi']['ds']] == ['12_45']
        assert 'Nguyễn Văn Đức' in nhom['so_theo_doi']['ds'][0]['phu']


def test_theo_ten_khong_dau(phien, may_khach, vao, hai_dia_ban):
    a, b = hai_dia_ban
    nfd = unicodedata.normalize('NFD', 'Lê Thị Hoà')                    # chữ dấu rời (gõ / dán từ nguồn khác)
    phien.add_all([_don(a, 'M1', 'Nguyễn Văn Đức'), _don(a, 'M2', 'Trần Văn Đức'), _don(a, 'M3', nfd), _don(b, 'M9', 'Nguyễn Văn Đức'),
                   _so(a, '1_1', 0, **{'Thông tin chủ': 'NGUYỄN VĂN ĐỨC'}), _so(a, '1_2', 1, **{'Chủ sử dụng xác minh': 'Nguyễn Văn Đức'}),
                   _so(a, '1_3', 2, **{'Thông tin chủ': 'Nguyễn Thị Mai'})])
    po = _phien_ocr(phien, a)
    phien.add_all([_rs(po, 'HS1', 1, H='Nguyễn Văn Đức'), _rs(po, 'HS2', 1, H='Người khác', O='nguyễn văn đức'), _rs(po, 'HS3', 1, H='Nguyễn Thị Mai')])
    phien.commit()
    h = vao('xem@gmail.com', quyen={a.id: 'xem'})
    for q in ('nguyen duc', 'NGUYỄN ĐỨC', 'Nguyễn   Đức', unicodedata.normalize('NFD', 'nguyễn đức')):
        kieu, nhom = _tim(may_khach, h, a.id, q)
        assert kieu == 'ten', q
        assert _nhan(nhom, 'nhap_don') == ['Nguyễn Văn Đức'], q          # mọi từ phải có; địa bàn khác không ra
        assert set(_nhan(nhom, 'ra_soat_ocr')) == {'Người khác', 'Nguyễn Văn Đức'}, q    # H hoặc O
        assert [x['ma_to_thua'] for x in nhom['so_theo_doi']['ds']] == ['1_1', '1_2'], q
        assert nhom['tiep_nhan']['ds'] == []
    assert len(_tim(may_khach, h, a.id, 'hoa')[1]['nhap_don']['ds']) == 1    # tên lưu NFD vẫn khớp
    assert len(_tim(may_khach, h, a.id, 'van duc')[1]['nhap_don']['ds']) == 2
    kieu, nhom = _tim(may_khach, h, a.id, '́́')                # chỉ dấu tổ hợp: không còn từ nào → mọi nhóm rỗng
    assert kieu == 'ten' and all(n['ds'] == [] and n['con_nua'] is False for n in nhom.values())


def test_gioi_han_moi_nhom_va_con_nua(phien, may_khach, vao, hai_dia_ban):
    a, _ = hai_dia_ban
    n = TIM.PER_GROUP
    phien.add_all([_tn(a, f'CS {500000 + i}') for i in range(n + 3)] + [_tn(a, f'DD {600000 + i}') for i in range(n)])
    phien.add_all([_so(a, f'2_{i}', i, **{'Thông tin chủ': 'Phạm Văn Sắc'}) for i in range(1, n + 2)])
    phien.commit()
    h = vao('xem@gmail.com', quyen={a.id: 'xem'})
    _, nhom = _tim(may_khach, h, a.id, 'cs 5000')
    assert (len(nhom['tiep_nhan']['ds']), nhom['tiep_nhan']['con_nua']) == (n, True)
    _, nhom = _tim(may_khach, h, a.id, 'dd 6000')
    assert (len(nhom['tiep_nhan']['ds']), nhom['tiep_nhan']['con_nua']) == (n, False)      # vừa đủ: không còn nữa
    _, nhom = _tim(may_khach, h, a.id, 'pham sac')
    assert (len(nhom['so_theo_doi']['ds']), nhom['so_theo_doi']['con_nua']) == (n, True)
    assert [x['ma_to_thua'] for x in nhom['so_theo_doi']['ds']] == [f'2_{i}' for i in range(1, n + 1)]   # theo thứ tự trong sổ


def test_lop_chu_khop_config_khong_dau():
    """Mỗi chữ tiếng Việt có dấu (cả hoa) nằm đúng trong lớp của chữ không dấu mà config.unaccented đổi nó ra; mẫu của một từ có chỗ cho
    dấu tổ hợp rời và thoát ký tự đặc biệt."""
    cfg = TN.error()[0]
    lop = TIM.unaccented_table()
    mau = 'ÀÁẢÃẠĂẰẮẲẴẶÂẦẤẨẪẬĐÈÉẺẼẸÊỀẾỂỄỆÌÍỈĨỊÒÓỎÕỌÔỒỐỔỖỘƠỜỚỞỠỢÙÚỦŨỤƯỪỨỬỮỰỲÝỶỸỴ'
    for c in mau + mau.lower():
        assert c in lop[cfg.unaccented(c)], c
    assert TIM.word_pattern('d.') == f'[d{lop["d"]}]{TIM._COMBINING_MARKS}' + '\\.'
