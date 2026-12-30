"""Nút Lịch sử (trung_tam/routers/lich_su.py, lich_su_doc.py): xem lịch sử từng ô, ô đã sửa, dòng đã xóa; khôi phục ô / lượt / dòng; quyền."""

from datetime import date

import pytest
from sqlalchemy import select

from trung_tam import lich_su, lich_su_doc
from trung_tam import mo_hinh as M
from trung_tam import ra_soat as RS
from trung_tam.routers import lich_su as RL

MA_DON = 'CHUACOGIAY_01234_5_67'
BANG = 'ra_soat.xlsx'


@pytest.fixture
def po(phien):
    """Phiên OCR có 2 dòng hồ sơ HS1 + 1 dòng đơn, do máy thợ thêm (nguồn ocr)."""
    db = M.Locality(ma='tinh_t/xa_p', ten_tinh='Tỉnh T', ten_xa='Xã P', ma_xa='01234')
    phien.add(db)
    phien.flush()
    po = M.OcrSession(dia_ban_id=db.id, ma='phien_1')
    phien.add(po)
    phien.flush()
    lich_su.set(phien, source='ocr')
    for ma_dong, gt in (('HS1#1', {'C': 'AB 1', 'D': {'ngay': '2003-10-06'}, 'H': 'NGUYỄN VĂN GIẢ', 'T': '12', 'U': '34', 'AA': 86.3}),
                        ('HS1#2', {'C': 'AB 1', 'H': 'TRẦN THỊ GIẢ'}),
                        (f'{MA_DON}#1', {'C': MA_DON, 'H': 'PHẠM VĂN ĐƠN', 'T': '5', 'U': '67', 'V': '5', 'W': '67'})):
        phien.add(M.ReviewRow(phien_ocr_id=po.id, bang=BANG, ma_dong=ma_dong, ma_ho_so=ma_dong.split('#')[0], gia_tri=gt,
                               may={'_rel': 'máy', '_yellow': ['C']}))
    phien.commit()
    return po


@pytest.fixture
def h(vao, po):
    return vao('an@gmail.com', quyen={po.dia_ban_id: 'sua'})


def _bang(kh, h, po):
    return {d['_id']: d for d in kh.get(f'/api/v1/phien-ocr/{po.id}/ra-soat', headers=h).json()['dong']}


def _luu(kh, h, po, ma_dong, form=None, trang_thai='Chưa kiểm', ghi_chu=''):
    d = _bang(kh, h, po)[ma_dong]
    r = kh.patch(f'/api/v1/ra-soat-dong/{d["id"]}', headers=h,
                 json={'phien_ban': d['phien_ban'], 'form': form or {}, 'trang_thai': trang_thai, 'ghi_chu': ghi_chu})
    assert r.status_code == 200, r.text
    return r.json()['dong']


def _xem(kh, h, po, **tham):
    r = kh.get(f'/api/v1/phien-ocr/{po.id}/lich-su', headers=h, params=tham)
    assert r.status_code == 200, r.text
    return r.json()


def _khoi_phuc(kh, h, dong, lich_su_id, o=None, **kw):
    return kh.post(f'/api/v1/ra-soat-dong/{dong["id"]}/khoi-phuc', headers={**h, **kw.pop('header', {})},
                   json={'phien_ban': dong['phien_ban'], 'lich_su_id': lich_su_id, 'o': o, **kw})


def _luot_moi(phien, nguon):
    """Các lần ghi tiếp theo của `phien` thành một lượt riêng → mã lượt."""
    phien.info.pop('lich_su', None)
    lich_su.set(phien, source=nguon)
    return phien.info['lich_su']['luot']


# ------------------------------------------------------------------------------------------------------------ quyền
def test_quyen(phien, may_khach, vao, po, h):
    d = _luu(may_khach, h, po, 'HS1#1', {'H': 'B'})
    khac = M.Locality(ma='tinh_t/xa_q', ten_tinh='Tỉnh T', ten_xa='Xã Q')
    phien.add(khac)
    phien.commit()
    xem, la, o_khac = vao('xem@gmail.com', quyen={po.dia_ban_id: 'xem'}), vao('la@gmail.com'), vao('khac@gmail.com', quyen={khac.id: 'sua'})
    doc = [f'/api/v1/phien-ocr/{po.id}/lich-su', f'/api/v1/phien-ocr/{po.id}/o-da-sua?bang={BANG}',
           f'/api/v1/phien-ocr/{po.id}/dong-da-xoa?bang={BANG}', f'/api/v1/dia-ban/{po.dia_ban_id}/lich-su?loai=quy_chu&ma=1_2',
           f'/api/v1/dia-ban/{po.dia_ban_id}/lich-su?loai=don&ma=x']
    for duong in doc:
        assert may_khach.get(duong).status_code == 401
        assert may_khach.get(duong, headers=la).status_code == 403 and may_khach.get(duong, headers=o_khac).status_code == 403
        assert may_khach.get(duong, headers=xem).status_code == 200
    ls = _xem(may_khach, xem, po, bang=BANG, ma_ho_so='HS1')
    assert ls['duoc_sua'] is False and _xem(may_khach, h, po)['duoc_sua'] is True
    luot = ls['luot'][0]
    ghi = [(f'/api/v1/ra-soat-dong/{d["id"]}/khoi-phuc', {'phien_ban': d['phien_ban'], 'lich_su_id': luot['cac_dong'][0]['lich_su_id']}),
           (f'/api/v1/phien-ocr/{po.id}/khoi-phuc-luot', {'luot': luot['luot']}), (f'/api/v1/phien-ocr/{po.id}/khoi-phuc-dong', {'lich_su_id': 1})]
    for duong, than in ghi:
        for ai in (xem, la, o_khac):
            assert may_khach.post(duong, headers=ai, json=than).status_code == 403
    assert may_khach.get('/api/v1/phien-ocr/999999/lich-su', headers=h).status_code == 404
    assert may_khach.get(f'/api/v1/dia-ban/{khac.id}/lich-su?loai=quy_chu&ma=1', headers=h).status_code == 403
    assert may_khach.get(f'/api/v1/dia-ban/{po.dia_ban_id}/lich-su?loai=la&ma=1', headers=h).status_code == 422
    # lượt / lần sửa của địa bàn khác: không khôi phục qua phiên của mình
    po_khac = M.OcrSession(dia_ban_id=khac.id, ma='phien_1')
    phien.add(po_khac)
    phien.flush()
    ma = M.ReviewRow(phien_ocr_id=po_khac.id, bang=BANG, ma_dong='HS1#1', ma_ho_so='HS1', gia_tri={'H': 'x'}, may={})
    phien.add(ma)
    phien.commit()
    id_ma, ban = ma.id, ma.phien_ban
    r = may_khach.post(f'/api/v1/ra-soat-dong/{id_ma}/khoi-phuc', headers=o_khac,
                       json={'phien_ban': ban, 'lich_su_id': luot['cac_dong'][0]['lich_su_id']})
    assert r.status_code == 404
    assert may_khach.post(f'/api/v1/phien-ocr/{po_khac.id}/khoi-phuc-luot', headers=o_khac, json={'luot': luot['luot']}).status_code == 404


# ------------------------------------------------------------------------------------------------------------ xem
def test_noi_dung_lich_su_mot_ho_so(may_khach, po, h):
    _luu(may_khach, h, po, 'HS1#1', {'D': '2004-01-02', 'AA': '90,5', 'H': 'NGUYỄN VĂN B'}, 'Đã kiểm', 'xem lại')
    ls = _xem(may_khach, h, po, bang=BANG, ma_ho_so='HS1')
    sua, dau = ls['luot']
    assert (sua['email'], sua['ten'], sua['nguon'], sua['thiet_bi'], len(sua['luc'])) == ('an@gmail.com', 'an', 'tay', 'Máy thử', 19)
    d, = sua['cac_dong']
    assert (d['viec'], d['ma_dong'], d['ma_ho_so'], d['nhom']) == ('sua', 'HS1#1', 'HS1', BANG)
    assert d['o'] == [{'cot': 'D', 'ten': 'Ngày cấp GCN', 'cu': '06/10/2003', 'moi': '02/01/2004'},
                      {'cot': 'H', 'ten': 'Họ và tên', 'cu': 'NGUYỄN VĂN GIẢ', 'moi': 'NGUYỄN VĂN B'},
                      {'cot': 'AA', 'ten': 'Diện tích 1', 'cu': '86.3', 'moi': '90.5'},
                      {'cot': 'trang_thai', 'ten': 'Trạng thái', 'cu': 'Chưa kiểm', 'moi': 'Đã kiểm'},
                      {'cot': 'ghi_chu', 'ten': 'Ghi chú người kiểm', 'cu': '', 'moi': 'xem lại'}]
    assert dau['nguon'] == 'ocr' and dau['ten'] == '' and [(x['viec'], x['ma_dong']) for x in dau['cac_dong']] == [('them', 'HS1#2'), ('them', 'HS1#1')]
    o = {x['cot']: x['moi'] for x in dau['cac_dong'][1]['o']}
    assert o['AA'] == '86.3' and o['D'] == '06/10/2003' and not {'bang', 'ma_dong', '_rel', '_yellow', 'phien_ocr_id'} & set(o)
    assert [x['ma_dong'] for y in _xem(may_khach, h, po, bang=BANG, ma_dong='HS1#2')['luot'] for x in y['cac_dong']] == ['HS1#2']
    assert _xem(may_khach, h, po, bang='khac.xlsx')['luot'] == []


def test_phan_may_doi_khong_hien_va_phan_trang(phien, may_khach, po, h):
    bg = phien.execute(select(M.ReviewRow).where(M.ReviewRow.ma_dong == 'HS1#1')).scalar_one()
    bg.may = {'_rel': 'khác'}
    phien.commit()
    assert len(_xem(may_khach, h, po, ma_dong='HS1#1')['luot']) == 1
    for i in range(3):
        _luu(may_khach, h, po, 'HS1#1', {'H': f'TÊN {i}'})
    thay, truoc_id = [], None
    for _ in range(9):
        tham = {'ma_dong': 'HS1#1'} if truoc_id is None else {'ma_dong': 'HS1#1', 'truoc_id': truoc_id}
        kq = _xem(may_khach, h, po, **tham)
        thay += [x['o'][0]['moi'] for y in kq['luot'] for x in y['cac_dong'] if x['viec'] == 'sua']
        truoc_id = kq['truoc_id']
        if truoc_id is None:
            break
    assert thay == ['TÊN 2', 'TÊN 1', 'TÊN 0']
    po_ = phien.get(M.OcrSession, po.id)
    trang = lich_su_doc.passes(phien, lich_su_doc.review_condition(po_, BANG, 'HS1'), limit=2)
    assert len(trang['luot']) == 2 and trang['truoc_id']
    sau = lich_su_doc.passes(phien, lich_su_doc.review_condition(po_, BANG, 'HS1'), trang['truoc_id'], limit=2)
    assert sau['luot'][0]['cac_dong'][0]['o'][0]['moi'] == 'TÊN 0' and sau['truoc_id']


def test_o_da_sua_va_bang_doi_ten(phien, may_khach, po, h):
    _luu(may_khach, h, po, 'HS1#1', {'H': 'B'})
    _luu(may_khach, h, po, 'HS1#1', {'H': 'C', 'T': '13'})
    duong = f'/api/v1/phien-ocr/{po.id}/o-da-sua'
    kq = may_khach.get(duong, headers=h, params={'bang': BANG}).json()
    assert set(kq) == {'HS1#1'} and set(kq['HS1#1']) == {'H', 'T'}
    assert {k: kq['HS1#1']['H'][k] for k in ('ai', 'nguon', 'cu')} == {'ai': 'an', 'nguon': 'tay', 'cu': 'B'}
    assert kq['HS1#1']['T']['cu'] == '12'
    # Ép chạy lại: bảng cũ đổi tên, bảng mới cùng mã dòng — lịch sử, dấu ô đi theo dòng cũ
    for bg in phien.execute(select(M.ReviewRow).where(M.ReviewRow.phien_ocr_id == po.id)).scalars().all():
        bg.bang = 'ra_soat_cu_1.xlsx'
    phien.flush()
    phien.add(M.ReviewRow(phien_ocr_id=po.id, bang=BANG, ma_dong='HS1#1', ma_ho_so='HS1', gia_tri={'H': 'máy đọc lại'}, may={}))
    phien.commit()
    assert may_khach.get(duong, headers=h, params={'bang': BANG}).json() == {}
    assert set(may_khach.get(duong, headers=h, params={'bang': 'ra_soat_cu_1.xlsx'}).json()['HS1#1']) == {'H', 'T'}
    viec = lambda bang: [x['viec'] for y in _xem(may_khach, h, po, bang=bang, ma_dong='HS1#1')['luot'] for x in y['cac_dong']]  # noqa: E731
    assert viec(BANG) == ['them'] and viec('ra_soat_cu_1.xlsx') == ['sua', 'sua', 'them']


def test_lan_sua_cu_khong_ro_phien(phien, may_khach, po, h):
    """Lịch sử chép từ nhat_ky trước 23/11/2026 của dòng không còn: phien_ocr_id trống — hiện khi xem theo hồ sơ, không khôi phục được."""
    phien.add(M.History(bang='ra_soat_dong', viec='xoa', dia_ban_id=po.dia_ban_id, ma='HS1#tay9', ma_ho_so='HS1', truoc={'H': 'CŨ'}, nguon='tay', luot='nk1',
                       email='da_xoa@gmail.com', nguoi_dung_id=999999))
    phien.commit()
    cu = _xem(may_khach, h, po, bang=BANG, ma_ho_so='HS1')['luot'][0]
    assert (cu['ten'], cu['cac_dong'][0]['ma_dong'], cu['cac_dong'][0]['phien_ocr_id']) == ('da_xoa', 'HS1#tay9', None)
    assert _xem(may_khach, h, po, bang=BANG)['luot'][0]['luot'] != 'nk1'
    r = may_khach.post(f'/api/v1/phien-ocr/{po.id}/khoi-phuc-dong', headers=h, json={'lich_su_id': cu['cac_dong'][0]['lich_su_id']})
    assert r.status_code == 404


# ------------------------------------------------------------------------------------------------------------ khôi phục ô
def test_khoi_phuc_o(phien, may_khach, po, h):
    d = _luu(may_khach, h, po, 'HS1#1', {'D': '', 'H': 'B', 'AA': '90'}, 'Đã kiểm')
    lan = _xem(may_khach, h, po, ma_dong='HS1#1')['luot'][0]['cac_dong'][0]['lich_su_id']
    assert _khoi_phuc(may_khach, h, d, lan, ['X']).status_code == 422
    khoa = {'header': {'Idempotency-Key': 'kp-1'}}
    r = _khoi_phuc(may_khach, h, d, lan, ['D', 'H'], **khoa)
    assert r.status_code == 200, r.text
    moi = r.json()['dong']
    assert (moi['D'], moi['H'], moi['AA'], moi['_trang_thai'], moi['phien_ban']) == ('2003-10-06', 'NGUYỄN VĂN GIẢ', '90', 'Đã kiểm', d['phien_ban'] + 1)
    lai = _khoi_phuc(may_khach, h, d, lan, ['D', 'H'], header={'Idempotency-Key': 'kp-1'})
    assert lai.headers.get('Idempotent-Replayed') == 'true' and lai.json() == r.json()
    assert _khoi_phuc(may_khach, h, d, lan, ['AA']).json()['ma'] == 'du_lieu_doi'                    # phien_ban cũ
    dau = _xem(may_khach, h, po, ma_dong='HS1#1')['luot'][0]
    assert dau['nguon'] == 'khoi_phuc' and dau['email'] == 'an@gmail.com'
    assert [(x['cot'], x['moi']) for x in dau['cac_dong'][0]['o']] == [('D', '06/10/2003'), ('H', 'NGUYỄN VĂN GIẢ')]
    phien.expire_all()
    nk = phien.execute(select(M.AuditLog).where(M.AuditLog.doi_tuong == 'ra_soat_dong').order_by(M.AuditLog.id.desc()).limit(1)).scalar_one()
    assert (nk.hanh_dong, nk.nguon, nk.sau['H']) == ('sua', 'khoi_phuc', 'NGUYỄN VĂN GIẢ')
    # cả lần: phần còn lại (AA, trạng thái); lần nữa thì không đổi gì
    r = _khoi_phuc(may_khach, h, moi, lan)
    assert r.status_code == 200 and (r.json()['dong']['AA'], r.json()['dong']['_trang_thai']) == ('86.3', 'Chưa kiểm')
    assert _khoi_phuc(may_khach, h, r.json()['dong'], lan).json()['khong_doi'] is True
    them = _xem(may_khach, h, po, ma_dong='HS1#1')['luot'][-1]['cac_dong'][0]
    assert them['viec'] == 'them' and _khoi_phuc(may_khach, h, r.json()['dong'], them['lich_su_id']).status_code == 404


def test_khoi_phuc_o_da_sua_tiep_thi_hoi(may_khach, po, h, vao):
    _luu(may_khach, h, po, 'HS1#1', {'H': 'B'})
    lan = _xem(may_khach, h, po, ma_dong='HS1#1')['luot'][0]['cac_dong'][0]['lich_su_id']
    binh = vao('binh@gmail.com', quyen={po.dia_ban_id: 'sua'})
    d = _luu(may_khach, binh, po, 'HS1#1', {'H': 'C'})
    r = _khoi_phuc(may_khach, h, d, lan)
    assert r.status_code == 409 and r.json()['ma'] == 'o_da_sua_tiep'
    assert r.json()['o'] == [{'cot': 'H', 'ten': 'Họ và tên', 'hien_tai': 'C', 'sau': 'B'}]
    assert _bang(may_khach, h, po)['HS1#1']['H'] == 'C'
    r = _khoi_phuc(may_khach, h, d, lan, dong_y=True)
    assert r.status_code == 200 and r.json()['dong']['H'] == 'NGUYỄN VĂN GIẢ'


def test_khoi_phuc_dong_don_tinh_lai_c(may_khach, po, h):
    ma = f'{MA_DON}#1'
    d = _luu(may_khach, h, po, ma, {'V': '8', 'W': '9'})
    assert d['C'] == 'CHUACOGIAY_01234_8_9'
    lan = _xem(may_khach, h, po, ma_dong=ma)['luot'][0]['cac_dong'][0]
    assert {x['cot'] for x in lan['o']} == {'C', 'V', 'W'}
    assert _khoi_phuc(may_khach, h, d, lan['lich_su_id'], ['C']).status_code == 422                    # C luôn tự tính
    r = _khoi_phuc(may_khach, h, d, lan['lich_su_id'], ['W'])
    assert r.status_code == 200 and (r.json()['dong']['V'], r.json()['dong']['W'], r.json()['dong']['C']) == ('8', '67', 'CHUACOGIAY_01234_8_67')


def test_khoi_phuc_bi_chan_khi_ep_chay_lai(phien, may_khach, po, h):
    d = _luu(may_khach, h, po, 'HS1#1', {'H': 'B'})
    luot = _xem(may_khach, h, po, ma_dong='HS1#1')['luot'][0]
    phien.add(M.Job(dia_ban_id=po.dia_ban_id, loai='ocr', trang_thai='cho', phien_ocr_id=po.id, khoa_trung=f'ocr:{po.ma}',
                     tham_so={'ghi_de': True}))
    phien.commit()
    r = _khoi_phuc(may_khach, h, d, luot['cac_dong'][0]['lich_su_id'])
    assert r.status_code == 423, r.text
    assert may_khach.post(f'/api/v1/phien-ocr/{po.id}/khoi-phuc-luot', headers=h, json={'luot': luot['luot']}).status_code == 423


# ------------------------------------------------------------------------------------------------------------ dòng đã xóa
def test_dong_da_xoa_va_them_lai(phien, may_khach, po, h):
    d = _luu(may_khach, h, po, 'HS1#2', {'H': 'SỬA RỒI XÓA'}, 'Loại bỏ', 'thừa')
    assert may_khach.delete(f'/api/v1/ra-soat-dong/{d["id"]}?phien_ban={d["phien_ban"]}', headers=h).status_code == 200
    duong = f'/api/v1/phien-ocr/{po.id}/dong-da-xoa'
    kq = may_khach.get(duong, headers=h, params={'bang': BANG}).json()
    x, = kq['dong']
    assert (x['ma_dong'], x['ho_ten'], x['ten'], kq['duoc_sua']) == ('HS1#2', 'SỬA RỒI XÓA', 'an', True)
    assert _xem(may_khach, h, po, bang=BANG, ma_ho_so='HS1')['luot'][0]['cac_dong'][0]['viec'] == 'xoa'
    than = {'lich_su_id': x['lich_su_id']}
    r = may_khach.post(f'/api/v1/phien-ocr/{po.id}/khoi-phuc-dong', headers=h, json=than)
    assert r.status_code == 201, r.text
    phien.expire_all()
    bg = phien.execute(select(M.ReviewRow).where(M.ReviewRow.ma_dong == 'HS1#2')).scalar_one()
    assert (bg.gia_tri, bg.may, bg.trang_thai, bg.ghi_chu, bg.ma_ho_so, bg.bang) == (
        {'C': 'AB 1', 'H': 'SỬA RỒI XÓA'}, {'_rel': 'máy', '_yellow': ['C']}, 'Loại bỏ', 'thừa', 'HS1', BANG)
    r = may_khach.post(f'/api/v1/phien-ocr/{po.id}/khoi-phuc-dong', headers=h, json=than)
    assert r.status_code == 409 and r.json()['ma'] == 'da_co'
    assert may_khach.get(duong, headers=h, params={'bang': BANG}).json()['dong'] == []
    dau = _xem(may_khach, h, po, ma_dong='HS1#2')['luot'][0]
    assert (dau['nguon'], dau['cac_dong'][0]['viec']) == ('khoi_phuc', 'them')


# ------------------------------------------------------------------------------------------------------------ cả lượt
def test_khoi_phuc_ca_luot(phien, may_khach, po, h):
    """Một lượt (như gộp bảng): sửa hai dòng, xóa một, thêm một; sau đó người khác sửa tiếp một ô."""
    luot = _luot_moi(phien, 'gop')
    bg = {d.ma_dong: d for d in phien.execute(select(M.ReviewRow).where(M.ReviewRow.phien_ocr_id == po.id)).scalars()}
    bg['HS1#1'].gia_tri = {**bg['HS1#1'].gia_tri, 'H': 'GỘP', 'T': '99'}
    phien.delete(bg['HS1#2'])
    phien.add(M.ReviewRow(phien_ocr_id=po.id, bang=BANG, ma_dong='HS1#tay1', ma_ho_so='HS1', gia_tri={'H': 'THÊM'}, may={}))
    phien.commit()
    _luu(may_khach, h, po, 'HS1#1', {'T': '100'})
    kq = _xem(may_khach, h, po, bang=BANG, ma_ho_so='HS1')['luot']
    assert [y['nguon'] for y in kq] == ['tay', 'gop', 'ocr'] and kq[1]['luot'] == luot and len(kq[1]['cac_dong']) == 3
    r = may_khach.post(f'/api/v1/phien-ocr/{po.id}/khoi-phuc-luot', headers=h, json={'luot': luot})
    assert r.status_code == 200, r.text
    v = r.json()
    assert (v['so_o'], v['so_dong'], v['them_lai'], v['bo_qua_o']) == (1, 1, 1, 1) and v['dong_giu'] == 1
    m = _bang(may_khach, h, po)
    assert (m['HS1#1']['H'], m['HS1#1']['T'], m['HS1#2']['H'], m['HS1#tay1']['H']) == ('NGUYỄN VĂN GIẢ', '100', 'TRẦN THỊ GIẢ', 'THÊM')
    lai = may_khach.post(f'/api/v1/phien-ocr/{po.id}/khoi-phuc-luot', headers=h, json={'luot': luot}).json()
    assert (lai['so_o'], lai['them_lai']) == (0, 0)
    assert may_khach.post(f'/api/v1/phien-ocr/{po.id}/khoi-phuc-luot', headers=h, json={'luot': 'khong-co'}).status_code == 404


def test_khoi_phuc_luot_tinh_gop_cac_lan_ghi_cua_tung_dong(phien, may_khach, po, h):
    """Một lượt ghi nhiều lần trên cùng dòng: khôi phục so trước lượt với sau lượt, không theo từng lần ghi."""
    luot = _luot_moi(phien, 'gop')
    bg = {d.ma_dong: d for d in phien.execute(select(M.ReviewRow).where(M.ReviewRow.phien_ocr_id == po.id)).scalars()}
    a, b, don = bg['HS1#1'], bg['HS1#2'], bg[f'{MA_DON}#1']
    them = [M.ReviewRow(phien_ocr_id=po.id, bang=BANG, ma_dong=f'HS1#tay{i}', ma_ho_so='HS1', gia_tri={'H': 'A'}, may={}) for i in (1, 2)]
    phien.add_all(them)
    phien.flush()
    for d in them:
        d.gia_tri = {'H': 'B'}
    for v in ('B', 'C'):
        a.gia_tri, b.gia_tri = {**a.gia_tri, 'H': v}, {**b.gia_tri, 'H': v}
        phien.flush()
    for v in ('6', '5'):                                            # đổi rồi đổi lại: trước lượt = sau lượt
        don.gia_tri = {**don.gia_tri, 'T': v}
        phien.flush()
    phien.delete(a)                                                 # sửa rồi xóa; thêm, sửa rồi xóa
    phien.delete(them[1])
    phien.commit()
    _luu(may_khach, h, po, 'HS1#2', {'H': 'B'})                     # người sửa tiếp về đúng giá trị giữa lượt: vẫn là sửa tiếp
    v = may_khach.post(f'/api/v1/phien-ocr/{po.id}/khoi-phuc-luot', headers=h, json={'luot': luot}).json()
    assert (v['so_o'], v['so_dong'], v['them_lai'], v['bo_qua_o'], v['bo_qua_dong'], v['dong_giu']) == (1, 0, 1, 1, 0, 1)
    m = _bang(may_khach, h, po)
    assert set(m) == {'HS1#1', 'HS1#2', 'HS1#tay1', f'{MA_DON}#1'}  # dòng lượt đó thêm rồi xóa không sống lại
    assert (m['HS1#1']['H'], m['HS1#1']['D'], m['HS1#2']['H'], m['HS1#tay1']['H']) == ('NGUYỄN VĂN GIẢ', '2003-10-06', 'B', 'B')


def test_khoi_phuc_tra_lai_cot_bang_khong_co(phien, may_khach, po, h):
    """Cột bảng không có (Bước 5 giữ giá trị máy đọc) khác ô trống (người kiểm đã xóa): khôi phục lần điền ô đó thì cột lại vắng."""
    bg = phien.execute(select(M.ReviewRow).where(M.ReviewRow.ma_dong == 'HS1#1')).scalar_one()
    bg.may = {**bg.may, RS.NO_COLUMN: ['AJ', 'AZ']}
    phien.commit()
    id_ = bg.id

    def vang():
        phien.expire_all()
        return phien.get(M.ReviewRow, id_).may.get(RS.NO_COLUMN)
    for ca_luot in (False, True):
        d = _luu(may_khach, h, po, 'HS1#1', {'AJ': 'ONT'})
        assert vang() == ['AZ']
        lan = _xem(may_khach, h, po, ma_dong='HS1#1')['luot'][0]
        r = (may_khach.post(f'/api/v1/phien-ocr/{po.id}/khoi-phuc-luot', headers=h, json={'luot': lan['luot']}) if ca_luot
             else _khoi_phuc(may_khach, h, d, lan['cac_dong'][0]['lich_su_id']))
        assert r.status_code == 200, r.text
        assert vang() == ['AJ', 'AZ']


def test_luot_qua_lon(phien, may_khach, po, h):
    luot = _luot_moi(phien, 'day_len')
    phien.add_all([M.History(bang='ra_soat_dong', viec='sua', phien_ocr_id=po.id, dia_ban_id=po.dia_ban_id, ma=f'HS#{i}', ma_ho_so='HS', truoc={}, sau={},
                            nguon='day_len', luot=luot) for i in range(RL.MAX_RESTORE_ROWS + 1)])
    phien.commit()
    r = may_khach.post(f'/api/v1/phien-ocr/{po.id}/khoi-phuc-luot', headers=h, json={'luot': luot})
    assert r.status_code == 422 and r.json()['ma'] == 'luot_qua_lon'


# ------------------------------------------------------------------------------------------------------------ sổ theo dõi, quy chủ, đơn
def test_so_theo_doi_va_quy_chu(phien, may_khach, po, h):
    t = M.ParcelTracking(dia_ban_id=po.dia_ban_id, tab='THEO DÕI', ma_to_thua='1_2', thu_tu=0, gia_tri={'Ghi chú': 'a'})
    q = M.OwnerAssignmentEdit(dia_ban_id=po.dia_ban_id, ma_to_thua='1_2', gia_tri={'Tên chủ': 'x', 'luc': {'Tên chủ': '2026'}, 'TDP': 'T'})
    phien.add_all([t, q])
    phien.commit()
    t.gia_tri, q.gia_tri = {'Ghi chú': 'b'}, {'Tên chủ': 'y', 'luc': {'Tên chủ': '2027'}, 'TDP': 'T'}
    phien.commit()
    duong = f'/api/v1/dia-ban/{po.dia_ban_id}/lich-su'

    def o(**tham):
        r = may_khach.get(duong, headers=h, params=tham)
        assert r.status_code == 200, r.text
        return [x['o'] for y in r.json()['luot'] for x in y['cac_dong']]
    assert o(loai='theo_doi', ma='1_2', tab='THEO DÕI') == [[{'cot': 'Ghi chú', 'ten': 'Ghi chú', 'cu': 'a', 'moi': 'b'}],
                                                            [{'cot': 'Ghi chú', 'ten': 'Ghi chú', 'cu': '', 'moi': 'a'}]]
    assert o(loai='theo_doi', ma='1_2', tab='HỒ SƠ OCR') == [] and o(loai='theo_doi', ma='9_9') == []
    assert o(loai='quy_chu', ma='1_2') == [[{'cot': 'Tên chủ', 'ten': 'Tên chủ', 'cu': 'x', 'moi': 'y'}],
                                           [{'cot': 'Tên chủ', 'ten': 'Tên chủ', 'cu': '', 'moi': 'x'}]]


def test_don_chi_o_con_khong_khoa_tep_va_don_nguoi_khac(phien, may_khach, vao, po, h):
    nd = phien.execute(select(M.User).where(M.User.email == 'an@gmail.com')).scalar_one()
    cac_tep = [M.FileRecord(sha256=str(i) * 64, co=1) for i in range(2)]
    phien.add_all(cac_tep)
    phien.flush()
    than = {'mau': 'nnN', 'du_lieu': {'ho_ten': 'A', 'cac_thua': [{'to': '1', 'thua': '2', 'dien_tich': '10'}], 'giay_to': ['CCCD', '', '']}}
    don = M.RegistrationForm(dia_ban_id=po.dia_ban_id, ma_khach='kh-1', ma='D_1', khoa_ma='d1', thon='T', ngay_luu=date(2026, 11, 23), nguon='may_tinh', mau='nnN',
                    nguoi_dung_id=nd.id, form={'than': than, 'o_nhap': {'ho_ten': 'A'}, 'dien_thoai': {'x': 'bí mật'}}, tep_chu_ky_id=cac_tep[0].id)
    phien.add(don)
    phien.commit()
    don.form = {**don.form, 'than': {**than, 'du_lieu': {**than['du_lieu'], 'cac_thua': [{'to': '1', 'thua': '2', 'dien_tich': '12.5'}]}}, 'o_nhap': {'ho_ten': 'B'}}
    don.tep_chu_ky_id = cac_tep[1].id
    don.trang_thai = 'da_chuyen'
    phien.commit()
    duong, don_id = f'/api/v1/dia-ban/{po.dia_ban_id}/lich-su', don.id
    r = may_khach.get(duong, headers=h, params={'loai': 'don', 'ma': 'D_1'})
    sua, them = [x for y in r.json()['luot'] for x in y['cac_dong']]
    assert sorted((x['ten'], x['cu'], x['moi']) for x in sua['o']) == [('Chữ ký', 'Có', 'Đã thay'), ('Dòng thửa 1 · Diện tích', '10', '12.5'),
                                                                      ('Trạng thái', 'Đã lưu', 'Đã chuyển vào OCR')]
    o = {x['ten']: x['moi'] for x in them['o']}
    assert o['Ngày lưu'] == '23/11/2026' and o['Họ và tên'] and o['Giấy tờ nộp kèm'] == 'CCCD' and o['Chữ ký'] == 'Có'
    assert 'bí mật' not in r.text and '0' * 64 not in r.text
    assert len(may_khach.get(duong, headers=h, params={'loai': 'don', 'ma': 'D_1', 'don_id': don_id}).json()['luot']) == len(r.json()['luot'])
    binh = vao('binh@gmail.com', quyen={po.dia_ban_id: 'sua'})                       # cùng địa bàn xem đơn của nhau (24/11/2026)
    assert may_khach.get(duong, headers=binh, params={'loai': 'don', 'ma': 'D_1'}).json()['luot'] == r.json()['luot']
    assert may_khach.get(duong, headers=binh, params={'loai': 'don', 'ma': 'D_1', 'don_id': don_id}).status_code == 200
    assert may_khach.get(duong, headers=vao('la@gmail.com'), params={'loai': 'don', 'ma': 'D_1'}).status_code == 403
    admin = vao('quan_tri@gmail.com', vai='admin')
    assert may_khach.get(duong, headers=admin, params={'loai': 'don', 'ma': 'D_1'}).json()['luot']
