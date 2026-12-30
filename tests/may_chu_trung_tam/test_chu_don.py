"""Thông tin chủ theo đơn đã lưu trên máy chủ trung tâm (trung_tam/chu_don.py, routers/doi_chieu_chu.py — trang Nhập đơn của bản web):
lưu đơn tự điền ô Thông tin chủ còn trống của thửa cần quy chủ, đổi tên / trả ô khi sửa / hủy đơn, báo lệch chủ, bảng Đối chiếu chủ
(Dùng tên trên đơn — một dòng và hàng loạt, Giữ nguyên). Ghi vào quy_chu_sua qua chỗ ghi chung của trang Bản đồ. Tên, số là dữ liệu giả."""

import pytest
from sqlalchemy import select

from core import ban_do as BD
from trung_tam import ban_do as BDT
from trung_tam import chu_don
from trung_tam import mo_hinh as M

COT = 'Thông tin chủ'
THUA = {'67': ('Đất khác', ''), '68': ('NN - Chưa có chủ', 'Vắng chủ'), '69': ('Đất ở - Có chủ', ''), '70': ('Đất khác', 'Trần Văn Khác'),
        '71': ('Đất UBND', 'Nguyen Van An'), '72': ('Đất ở - Có chủ', 'Lê Thị Cũ')}


def ma(thua, to='23'):
    return BD.parcel_key(to, thua)


@pytest.fixture
def dia_ban(phien):
    db = M.Locality(ma='tinh_t/xa_c', ten_tinh='Tỉnh Thử', ten_xa='Chủ Thử', ma_xa='99999')
    phien.add(db)
    phien.flush()
    phien.add(M.Hamlet(dia_ban_id=db.id, ten='Một', thu_tu=1))
    phien.commit()
    return db


@pytest.fixture
def buoc_1(phien, dia_ban):
    """Danh sách phân loại Bước 1 của TDP Một trên máy chủ (như day_len đẩy): sáu thửa tờ 23."""
    for i, (thua, (sheet, chu)) in enumerate(THUA.items()):
        phien.add(M.ParcelClassification(dia_ban_id=dia_ban.id, tdp='Một', thu_tu_tdp=1, phien='b1', ma_to_thua=ma(thua),
                                 gia_tri={'Sheet nguồn': sheet, COT: chu, 'Tên chủ': '', 'Diện tích': str(100 + i)}))
    phien.commit()


@pytest.fixture
def kho(app_thu, goc_may_chu):
    from trung_tam.kho_tep import FileStore
    app_thu.state.file_store = FileStore(goc_may_chu / 'kho_tep')


@pytest.fixture
def nv(vao, dia_ban, kho):
    return vao('nv@gmail.com', quyen={dia_ban.id: 'sua'}, thiet_bi={'ten': 'Trình duyệt', 'loai': 'khac'})


def _luu(kh, h, db, ma_khach, ho_ten, thua, **them):
    """Lưu một đơn nhiều thửa làm ở trang Nhập đơn (form.than như thân dựng đơn); mã theo thửa đầu."""
    than = {'mau': 'nnN', 'du_lieu': {'ho_ten': ho_ten, 'cac_thua': [{'to': '23', 'thua': t, 'dia_chi': 'Thôn Một'} for t in thua]}}
    return kh.post(f'/api/v1/dia-ban/{db.id}/don', headers=h, json={
        'ma_khach': ma_khach, 'ma': f'CHUACOGIAY_99999_23_{thua[0]}', 'thon': 'Một', 'ho_ten': ho_ten, 'mau': 'nnN', 'so_thua': len(thua),
        'form': {'than': than}, **them})


def _ttc(phien, db):
    """{thửa: Thông tin chủ} của danh sách phân loại đã phủ quy chủ (nguồn của trang Bản đồ / Tiến độ / Nhập đơn)."""
    phien.expire_all()
    gd1 = BDT.data(phien, db.id, '')['gd1']
    return {t: gd1[ma(t)].get(COT, '') for t in THUA}


def test_dem_thua_ngoai_danh_sach_phan_khai_o_danh_sach_don(may_khach, nv, dia_ban, phien):
    """Dòng đáy cột Theo ngày (20/11/2026): số thửa trên đơn của ngày không có trong danh sách phân khai Bước 1; chưa có Bước 1 → None."""
    assert _luu(may_khach, nv, dia_ban, 'web-n1', 'Nguyễn Văn Thử', ['67', '999']).status_code == 201
    ds = may_khach.get(f'/api/v1/dia-ban/{dia_ban.id}/don', headers=nv).json()
    assert ds['tong']['ngoai_ds'] is None                              # chưa có Bước 1 trên máy chủ: không đếm
    for i, (thua, (sheet, chu)) in enumerate(THUA.items()):
        phien.add(M.ParcelClassification(dia_ban_id=dia_ban.id, tdp='Một', thu_tu_tdp=1, phien='b1', ma_to_thua=ma(thua),
                                 gia_tri={'Sheet nguồn': sheet, COT: chu, 'Tên chủ': '', 'Diện tích': str(100 + i)}))
    phien.commit()
    assert _luu(may_khach, nv, dia_ban, 'web-n2', 'Lê Văn Hai', ['68', '69', '998']).status_code == 201
    ds = may_khach.get(f'/api/v1/dia-ban/{dia_ban.id}/don', headers=nv).json()
    assert ds['tong']['ngoai_ds'] == 2                                 # 999 và 998 (thửa tờ 23 không có trong Bước 1)


def test_luu_don_tu_dien_o_trong_doi_ten_khi_sua_tra_khi_huy(may_khach, nv, dia_ban, buoc_1, phien):
    r = _luu(may_khach, nv, dia_ban, 'web-1', 'Nguyễn Văn Thử', ['67', '68', '69', '70'])
    assert r.status_code == 201, r.text
    j = r.json()
    assert (j['dien_chu'], j['lech_chu']) == (2, 1)                    # 67, 68 trống ở sheet cần quy chủ; 69 sheet Có chủ; 70 đã có tên khác
    assert _ttc(phien, dia_ban) == {'67': 'Nguyễn Văn Thử', '68': 'Nguyễn Văn Thử', '69': '', '70': 'Trần Văn Khác', '71': 'Nguyen Van An',
                                    '72': 'Lê Thị Cũ'}
    don = phien.get(M.RegistrationForm, j['id'])
    assert don.dien_chu == {'ten': 'Nguyễn Văn Thử', 'thua': {ma('67'): '', ma('68'): 'Vắng chủ'}}
    # ghi qua chỗ lưu của trang Bản đồ: quy_chu_sua (cột + lúc sửa + TDP / phiên / sheet), nhật ký trước / sau, sự kiện quy_chu
    sua = phien.execute(select(M.OwnerAssignmentEdit).where(M.OwnerAssignmentEdit.dia_ban_id == dia_ban.id, M.OwnerAssignmentEdit.ma_to_thua == ma('68'))).scalar_one()
    assert sua.gia_tri[COT] == 'Nguyễn Văn Thử' and sua.gia_tri['luc'][COT] and (sua.gia_tri['TDP'], sua.gia_tri['Phiên'], sua.gia_tri['Sheet']) \
        == ('Một', 'b1', 'NN - Chưa có chủ')
    nk = phien.execute(select(M.AuditLog).where(M.AuditLog.doi_tuong == 'quy_chu', M.AuditLog.doi_tuong_id == ma('68'))).scalar_one()
    assert (nk.truoc, nk.sau) == ({COT: 'Vắng chủ'}, {COT: 'Nguyễn Văn Thử'})
    assert phien.execute(select(M.Event).where(M.Event.doi_tuong == 'quy_chu', M.Event.doi_tuong_id == ma('67'))).scalar_one().du_lieu['cot'] == [COT]
    # dấu phân loại cạnh ô Thửa của trang thấy ngay tên vừa điền; day_len kéo cột này về nhật ký quy chủ của máy quản trị
    tra = may_khach.post(f'/api/v1/dia-ban/{dia_ban.id}/nhap-don/thua', headers=nv, json={'thua': [{'to': '23', 'thua': '67'}]}).json()
    assert tra['thua'][0]['chu'] == 'Nguyễn Văn Thử'
    keo = BDT.log_line_from_server(BDT.owner_assignment_edit_list(phien, dia_ban), [])
    assert {(d['Mã tờ-thửa'], d['Cột'], d['Mới']) for d in keo} == {(ma('67'), COT, 'Nguyễn Văn Thử'), (ma('68'), COT, 'Nguyễn Văn Thử')}
    # lưu lại y nguyên: không ghi gì thêm
    r = _luu(may_khach, nv, dia_ban, 'web-1', 'Nguyễn Văn Thử', ['67', '68', '69', '70'])
    assert r.status_code == 200 and (r.json()['dien_chu'], r.json()['lech_chu']) == (0, 1)
    # Lưu thay đổi: đổi họ tên, bỏ thửa 68 → 67 theo tên mới, 68 về giá trị trước
    r = _luu(may_khach, nv, dia_ban, 'web-1', 'Nguyễn Văn Sửa', ['67', '70'])
    assert r.status_code == 200 and r.json()['dien_chu'] == 1, r.text
    assert _ttc(phien, dia_ban)['67'] == 'Nguyễn Văn Sửa' and _ttc(phien, dia_ban)['68'] == 'Vắng chủ'
    assert phien.get(M.RegistrationForm, j['id']).dien_chu == {'ten': 'Nguyễn Văn Sửa', 'thua': {ma('67'): ''}}
    # hủy đơn: ô đơn đã điền về như trước
    r = may_khach.delete(f'/api/v1/don/{j["id"]}?phien_ban={r.json()["phien_ban"]}', headers=nv)
    assert r.status_code == 200 and r.json()['tra_chu'] == 1, r.text
    assert _ttc(phien, dia_ban)['67'] == '' and phien.get(M.RegistrationForm, j['id']).dien_chu is None


def test_o_da_sua_o_noi_khac_khong_bi_tra_va_don_dien_thoai(may_khach, nv, dia_ban, buoc_1, phien):
    j = _luu(may_khach, nv, dia_ban, 'web-1', 'Nguyễn Văn Thử', ['67']).json()
    # đơn điện thoại Bá Nin Quét gửi (form.form — LandFormJson) cũng tự điền
    dt = may_khach.post(f'/api/v1/dia-ban/{dia_ban.id}/don', headers=nv, json={
        'ma_khach': 'dt-1', 'ma': 'CHUACOGIAY_99999_23_68', 'thon': 'Một', 'ho_ten': 'Trần Thị Điện', 'mau': 'nn1', 'so_thua': 1,
        'nguon': 'dien_thoai', 'form': {'form': {'template': 'nn1', 'fullName': 'Trần Thị Điện', 'parcel': {'sheet': ' 23 ', 'number': '68'},
                                                 'parcels': []}, 'hamlet': 'Một'}})
    assert dt.status_code == 201 and dt.json()['dien_chu'] == 1, dt.text
    assert _ttc(phien, dia_ban)['68'] == 'Trần Thị Điện'
    # người khác ghi tên khác vào ô 67 (Đối chiếu chủ của đơn khác…): hủy đơn không trả ô đó nữa
    ai = type('Ai', (), {'nguoi': phien.execute(select(M.User).where(M.User.email == 'nv@gmail.com')).scalar_one(),
                         'thiet_bi': type('ThietBi', (), {'id': None})()})()
    BDT.write_owner_assignment_edit(phien, ai, dia_ban.id, ma('67'), {'TDP': 'Một', 'Phiên': 'b1', 'Sheet': 'Đất khác'}, before={COT: 'Nguyễn Văn Thử'},
                        after={COT: 'Người Khác'})
    phien.commit()
    r = may_khach.delete(f'/api/v1/don/{j["id"]}?phien_ban={j["phien_ban"]}', headers=nv)
    assert r.status_code == 200 and r.json()['tra_chu'] == 0 and _ttc(phien, dia_ban)['67'] == 'Người Khác'


def test_dia_ban_chua_co_buoc_1_khong_ghi_gi(may_khach, nv, dia_ban, phien):
    r = _luu(may_khach, nv, dia_ban, 'web-1', 'Nguyễn Văn Thử', ['67'])
    assert r.status_code == 201 and (r.json()['dien_chu'], r.json()['lech_chu']) == (0, 0)
    assert phien.execute(select(M.OwnerAssignmentEdit)).first() is None
    r = may_khach.get(f'/api/v1/dia-ban/{dia_ban.id}/nhap-don/doi-chieu-chu', headers=nv)
    assert r.status_code == 422 and 'chưa có danh sách phân loại Bước 1' in r.json()['loi']


def test_doi_chieu_chu_dung_ten_don_hang_loat_va_giu_nguyen(may_khach, nv, vao, dia_ban, buoc_1, phien):
    url = f'/api/v1/dia-ban/{dia_ban.id}/nhap-don/doi-chieu-chu'
    a = _luu(may_khach, nv, dia_ban, 'web-a', 'Nguyễn Văn An', ['71', '70']).json()         # 71 khác cách viết, 70 khác người
    b = _luu(may_khach, nv, dia_ban, 'web-b', 'Lê Thị Mới', ['72']).json()                  # khác người (sheet Có chủ cũng so)
    c = _luu(may_khach, nv, dia_ban, 'web-c', 'Phạm Văn Ba', ['69', '70']).json()           # 69 trống (không vào bảng); 70: đơn thứ hai khác tên
    xem = vao('xem@gmail.com', quyen={dia_ban.id: 'xem'}, thiet_bi={'ten': 'Trình duyệt', 'loai': 'khac'})
    assert may_khach.get(url, headers=xem).status_code == 403
    r = may_khach.get(url, headers=nv)
    assert r.status_code == 200 and 'no-store' in r.headers['cache-control'], r.text
    bang = r.json()
    theo = {d['id']: d for d in bang['dong']}
    assert set(theo) == {f'{ma("71")}|{a["id"]}', f'{ma("70")}|{a["id"]}', f'{ma("72")}|{b["id"]}', f'{ma("70")}|{c["id"]}'}
    d71 = theo[f'{ma("71")}|{a["id"]}']
    assert (d71['kieu'], d71['chu_hien'], d71['ten_don'], d71['sheet'], d71['tdp'], d71['to'], d71['thua'], d71['ma_don'], d71['thon']) \
        == ('khac_cach_viet', 'Nguyen Van An', 'Nguyễn Văn An', 'Đất UBND', 'Một', '23', '71', 'CHUACOGIAY_99999_23_71', 'Một')
    assert theo[f'{ma("70")}|{a["id"]}']['kieu'] == 'nhieu_don' and theo[f'{ma("70")}|{a["id"]}']['ten_khac'] == ['Phạm Văn Ba']
    assert bang['dem'] == {'khac_cach_viet': 1, 'chua_nhau': 0, 'khac_nguoi': 1, 'nhieu_don': 2} and bang['da_giu'] == 0 and bang['kieu']
    # cùng địa bàn xem đơn của nhau (24/11/2026 — trước đó đơn của ai người đó thấy): người khác thấy đủ như quản trị viên
    nv2 = vao('nv2@gmail.com', quyen={dia_ban.id: 'sua'}, thiet_bi={'ten': 'Trình duyệt', 'loai': 'khac'})
    assert len(may_khach.get(url, headers=nv2).json()['dong']) == 4
    assert len(may_khach.get(url, headers=vao('sep@gmail.com', vai='admin')).json()['dong']) == 4
    # hai tên cho một thửa trong một lần → 422, chưa ghi gì
    r = may_khach.post(url + '/dung-ten-don', headers=nv, json={'ids': [f'{ma("70")}|{a["id"]}', f'{ma("70")}|{c["id"]}']})
    assert r.status_code == 422 and 'nhiều đơn khác tên' in r.json()['loi'] and phien.execute(select(M.OwnerAssignmentEdit)).first() is None
    assert may_khach.post(url + '/dung-ten-don', headers=xem, json={'ids': [d71['id']]}).status_code == 403
    # áp hàng loạt: hai dòng một đơn + một id không còn trong bảng
    r = may_khach.post(url + '/dung-ten-don', headers=nv, json={'ids': [d71['id'], f'{ma("72")}|{b["id"]}', 'khong|co']})
    assert r.status_code == 200 and r.json() == {'so_thua': 2, 'bo_qua': 1}, r.text
    ttc = _ttc(phien, dia_ban)
    assert ttc['71'] == 'Nguyễn Văn An' and ttc['72'] == 'Lê Thị Mới'
    nk = phien.execute(select(M.AuditLog).where(M.AuditLog.doi_tuong == 'quy_chu', M.AuditLog.doi_tuong_id == ma('72'))).scalar_one()
    assert (nk.truoc, nk.sau) == ({COT: 'Lê Thị Cũ'}, {COT: 'Lê Thị Mới'})
    # ghi đè hẳn: hủy đơn sau đó không trả tên cũ
    assert may_khach.delete(f'/api/v1/don/{b["id"]}?phien_ban={b["phien_ban"]}', headers=nv).json()['tra_chu'] == 0
    assert _ttc(phien, dia_ban)['72'] == 'Lê Thị Mới'
    # Giữ nguyên: dòng ẩn tới khi một trong hai tên đổi; bấm lại không tính
    giu = [f'{ma("70")}|{a["id"]}']
    r = may_khach.post(url + '/giu-nguyen', headers=nv, json={'ids': giu})
    assert r.status_code == 200 and r.json() == {'so_dong': 1, 'bo_qua': 0}
    bang = may_khach.get(url, headers=nv).json()
    assert [d['id'] for d in bang['dong']] == [f'{ma("70")}|{c["id"]}'] and bang['da_giu'] == 1
    assert may_khach.post(url + '/giu-nguyen', headers=nv, json={'ids': giu}).json() == {'so_dong': 0, 'bo_qua': 1}
    assert phien.execute(select(M.ReconcileHold)).scalar_one().ma_to_thua == ma('70')
    # dùng tên đơn c cho thửa 70 → Thông tin chủ đổi: dòng đã giữ của đơn a (khóa theo tên cũ) hiện lại để xem
    assert may_khach.post(url + '/dung-ten-don', headers=nv, json={'ids': [f'{ma("70")}|{c["id"]}']}).json()['so_thua'] == 1
    bang = may_khach.get(url, headers=nv).json()
    assert [(d['id'], d['chu_hien']) for d in bang['dong']] == [(f'{ma("70")}|{a["id"]}', 'Phạm Văn Ba')] and bang['da_giu'] == 0


def test_ghep_quy_chu_cot_thong_tin_chu_theo_luc_sua():
    may = {'1_1': {'TDP': 'A', COT: 'Máy Sau', 'luc': {COT: '2026-11-17 10:00:00'}, 'Thời điểm': '2026-11-17 10:00:00'},
           '1_2': {'TDP': 'A', COT: 'Máy Trước', 'luc': {COT: '2026-11-17 08:00:00'}, 'Thời điểm': '2026-11-17 08:00:00'}}
    may_chu = {'1_1': {COT: 'Máy Chủ', 'luc': {COT: '2026-11-17 09:00:00'}}, '1_2': {COT: 'Máy Chủ', 'luc': {COT: '2026-11-17 09:00:00'}},
               '1_3': {COT: 'Chỉ Máy Chủ', 'luc': {COT: '2026-11-17 09:00:00'}, 'TDP': 'A', 'Phiên': 'b1'}}
    kq = BDT.join_owner_assignment(may, may_chu)
    assert (kq['1_1'][COT], kq['1_2'][COT], kq['1_3'][COT]) == ('Máy Sau', 'Máy Chủ', 'Chỉ Máy Chủ')


def test_thua_cua_don_hai_dang_form():
    don = lambda mau, form: type('Don', (), {'mau': mau, 'form': form})()
    assert chu_don.parcel_of(don('dat_o', {'than': {'mau': 'dat_o', 'du_lieu': {'to': ' 23', 'thua': '67 ', 'cac_thua': []}}})) == [{'to': '23', 'thua': '67'}]
    assert chu_don.parcel_of(don('nnN', {'than': {'mau': 'nnN', 'du_lieu': {'to': '9', 'thua': '9', 'cac_thua': [
        {'to': '1', 'thua': '2'}, {'to': '', 'thua': '', 'dia_chi': 'Thôn Một'}, {'to': '3', 'thua': ''}]}}})) \
        == [{'to': '1', 'thua': '2'}, {'to': '3', 'thua': ''}]
    assert chu_don.parcel_of(don('nnN', {'form': {'parcel': {'sheet': '9', 'number': '9'}, 'parcels': [{'sheet': '4', 'number': '5'}]}})) \
        == [{'to': '4', 'thua': '5'}]
    assert chu_don.parcel_of(don('dat_o', {})) == [] and chu_don.parcel_of(don('dat_o', None)) == []
