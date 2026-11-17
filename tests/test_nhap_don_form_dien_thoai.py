"""Đơn app Bá Nin Quét gửi lên máy chủ trung tâm → ô nhập của trang Nhập đơn (ui/core/nhap_don_form.form_dien_thoai, 17/11/2026): bản ghi
đúng dạng LandFormJson.record của app (ba-nin-quet/.../core/form/LandFormSupport.kt) cho ba mẫu, ô app không có để trống, phần không đưa
được vào form báo bằng câu, ngày in trên đơn. Tên, số đều là dữ liệu giả."""

import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'ui'))

from core import nhap_don_form as F  # noqa: E402

KHOA_O_NHAP = {'mau', 'ho_ten', 'nam_sinh', 'cccd', 'dia_chi', 'dien_thoai', 'email', 'thua', 'to', 'dien_tich', 'dt_chung', 'dia_chi_thua',
               'loai', 'thoi_diem', 'thoi_diem_ngay', 'thoi_diem_kieu', 'thoi_han', 'nguon_goc', 'gt', 'bang', 'tb'}   # = `f` của don.ts


def thua_app(**k):
    return {'id': '5F0B6F47-0000-4000-8000-000000000001', 'number': '', 'sheet': '', 'address': '', 'area': '', 'landUse': '', 'term': '',
            'origin': '', **k}


def ban_ghi(template='dat_o', parcel=None, parcels=(), attachments=('CCCD', '', ''), so_cung_thua=None, **form):
    """Bản ghi đơn như app gửi trong trường `form` của POST /api/v1/dia-ban/{id}/don."""
    f = {'template': template, 'fullName': 'Nguyễn  Văn Thử', 'idNumber': '001070000001', 'address': 'Thôn Một, Xã Quế Thử, Tỉnh Thử',
         'phone': '0912345678', 'email': '', 'attachments': list(attachments), 'parcel': parcel or thua_app(), 'since': '',
         'parcels': list(parcels), 'recipient': 'Ủy ban nhân dân xã Quế Thử', 'place': 'Quế Thử', 'day': 5, 'month': 3, 'year': 2026, **form}
    r = {'form': f, 'locality': {'id': '5F0B6F47-0000-4000-8000-0000000000AA', 'level': 'Xã', 'name': 'Quế Thử', 'province': 'Tỉnh Thử',
                                 'communeCode': '99999', 'hamlets': ['Một', 'Hai']}, 'hamlet': 'Một', 'signature': 'chu_ky_1.png'}
    if so_cung_thua is not None:
        r['sameParcelNumber'] = so_cung_thua
    return r


def test_nhan_ra_ban_ghi_app():
    assert F.la_don_dien_thoai(ban_ghi())
    assert not F.la_don_dien_thoai({'than': {}, 'o_nhap': {'mau': 'dat_o'}})                     # đơn làm trên trang
    assert not F.la_don_dien_thoai({**ban_ghi(), 'o_nhap': {'mau': 'dat_o'}, 'dien_thoai': {}})  # đơn điện thoại đã sửa trên máy tính
    assert not F.la_don_dien_thoai({}) and not F.la_don_dien_thoai(None)


def test_dat_o_mot_thua():
    kq = F.form_dien_thoai(ban_ghi(parcel=thua_app(number='67', sheet='23', address='Thôn Một', area='300.5', landUse='CLN', term='Lâu dài',
                                                   origin='Nhà nước giao đất có thu tiền sử dụng đất'), since='1993'))
    o = kq['o_nhap']
    assert set(o) == KHOA_O_NHAP
    assert (o['mau'], o['ho_ten'], o['cccd'], o['dien_thoai']) == ('dat_o', 'Nguyễn Văn Thử', '001070000001', '0912345678')
    assert (o['thua'], o['to'], o['dia_chi_thua'], o['dien_tich'], o['thoi_diem'], o['thoi_han']) == ('67', '23', 'Thôn Một', '300.5', '1993', 'Lâu dài')
    assert o['loai'] == {'dat_o': ['ONT'], 'nn1': [], 'nnN': []}                 # đơn đất ở trên app luôn in ONT
    assert o['thoi_diem_kieu'] == 'Chỉ năm' and o['thoi_diem_ngay'] == '' and o['nam_sinh'] == '' and o['dt_chung'] == ''
    assert o['gt'] == ['CCCD', '', ''] and o['bang'] == [] and o['tb'] == {'so': '', 'ngay': '', 'xac_nhan': '', 'noi_nhan': ''}
    assert kq['ngay_don'] == date(2026, 3, 5) and kq['chua_chuyen'] == []


def test_nn1_ma_loai_dat_ghep_va_go_tay():
    o = F.form_dien_thoai(ban_ghi('nn1', parcel=thua_app(number='5', sheet='2', landUse='luc + cln')))['o_nhap']
    assert o['loai'] == {'dat_o': [], 'nn1': ['LUC', 'CLN'], 'nnN': []}
    o = F.form_dien_thoai(ban_ghi('nn1', parcel=thua_app(landUse='Đất trồng  lúa')))['o_nhap']
    assert o['loai']['nn1'] == ['Đất trồng lúa']


def test_nnN_bang_thua_bo_dong_trong():
    kq = F.form_dien_thoai(ban_ghi('nnN', parcels=[thua_app(number='1', sheet='9', area='120', landUse='luc', term='50 năm'), thua_app(),
                                                   thua_app(number='2', sheet='9', landUse='Đất khác')], since='1990'))
    o = kq['o_nhap']
    assert o['bang'] == [{'thua': '1', 'to': '9', 'dia_chi': '', 'dien_tich': '120', 'loai_dat': 'LUC', 'thoi_han': '50 năm', 'nguon_goc': ''},
                         {'thua': '2', 'to': '9', 'dia_chi': '', 'dien_tich': '', 'loai_dat': 'Đất khác', 'thoi_han': '', 'nguon_goc': ''}]
    assert (o['thua'], o['to'], o['thoi_diem']) == ('', '', '')                 # mẫu nhiều thửa không có ô của từng thửa / thời điểm
    assert o['loai'] == {'dat_o': [], 'nn1': [], 'nnN': []}


def test_phan_khong_chuyen_duoc_bao_ro():
    kq = F.form_dien_thoai(ban_ghi(attachments=['CCCD', 'Giấy A', 'Giấy B', 'Sổ hộ khẩu', ''], so_cung_thua=2))
    assert kq['o_nhap']['gt'] == ['CCCD', 'Giấy A', 'Giấy B']
    assert kq['chua_chuyen'][0] == 'Giấy tờ nộp kèm: trang chỉ có ba dòng — chưa đưa vào form: "Sổ hộ khẩu".'
    assert '"(2)"' in kq['chua_chuyen'][1] and 'sửa đơn này trên điện thoại' in kq['chua_chuyen'][1]
    assert F.form_dien_thoai(ban_ghi(attachments=['CCCD']))['o_nhap']['gt'] == ['CCCD', '', '']


def test_ban_ghi_thieu_hay_sai_kieu_khong_vo():
    kq = F.form_dien_thoai({'form': {'template': 'la', 'fullName': 5, 'parcel': 'x', 'parcels': 'y', 'day': 31, 'month': 2, 'year': 2026}})
    o = kq['o_nhap']
    assert o['mau'] == 'dat_o' and o['ho_ten'] == '' and o['thua'] == '' and o['gt'] == ['CCCD', '', '']   # như app: mẫu lạ → đất ở
    assert kq['ngay_don'] is None                                               # 31/02 không có: trang lấy ngày lưu
    assert F.form_dien_thoai({})['o_nhap']['mau'] == 'dat_o'
