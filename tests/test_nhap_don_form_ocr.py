"""core/nhap_don_form.form_ocr (18/11/2026 — người dùng: "Đối với các đơn được scan và ocr đã xử lý thì cũng load data ra nhé"): kết
quả đọc một hồ sơ đơn ĐKĐĐ (<Mã>.json Bước 4) → ô nhập của trang Nhập đơn; bấm hồ sơ OCR ở cột Theo ngày nạp vào form như đơn mới."""

from datetime import date

from core import nhap_don_form as F


def _o(value, raw=None):
    return {'raw': value if raw is None else raw, 'value': value, 'status': 'doc_duoc'}


def _thua(so, to, dt, loai=''):
    return {'so_thua': _o(so), 'so_to': _o(to), 'dia_chi': _o('GIỮA ĐỒNG'), 'dien_tich': _o(dt), 'loai_dat': _o(loai),
            'thoi_han': _o(''), 'nguon_goc': _o('')}


def _kq(thua, **don):
    return {'ma_ho_so': 'CHUACOGIAY_07519_125_101',
            'don': {'ho_ten': _o('NGUYỄN THỊ CÚC', 'Nguyễn Thị Cúc'), 'so_cccd': _o(''), 'dia_chi_chu': _o('Thôn Chợ Sa, Xã Cẩm Lý'),
                    'dien_thoai': _o('033.86.75.403'), 'ngay_ky': _o('03/11/2026'), 'thoi_diem': _o(''), 'thua': thua, **don},
            'rows': [{'H': 'NGUYỄN THỊ CÚC', 'I': '024157007571', 'J': '1957-02-01', 'T': '125', 'U': '101', 'X': 'GIỮA ĐỒNG', 'AA': 1016.0}]}


def test_nhieu_thua_thanh_mau_nhieu_thua():
    r = F.form_ocr(_kq([_thua('101', '125', 1016.0), _thua('84', '125', 288.5, 'luc')]))
    o = r['o_nhap']
    assert r['ngay_don'] == date(2026, 11, 3)
    assert (o['mau'], o['ho_ten'], o['nam_sinh'], o['cccd'], o['dia_chi'], o['dien_thoai']) == \
        ('nnN', 'Nguyễn Thị Cúc', '1957', '024157007571', 'Thôn Chợ Sa, Xã Cẩm Lý', '033.86.75.403')
    assert o['bang'] == [{'thua': '101', 'to': '125', 'dia_chi': 'GIỮA ĐỒNG', 'dien_tich': '1016', 'loai_dat': '', 'thoi_han': '', 'nguon_goc': ''},
                         {'thua': '84', 'to': '125', 'dia_chi': 'GIỮA ĐỒNG', 'dien_tich': '288,5', 'loai_dat': 'LUC', 'thoi_han': '', 'nguon_goc': ''}]
    assert o['gt'] == ['CCCD', '', ''] and o['thoi_diem_kieu'] == F.CHI_NAM


def test_mot_thua_dat_o_hay_nong_nghiep():
    o = F.form_ocr(_kq([_thua('12', '5', 200.0, 'ONT+CLN')]))['o_nhap']
    assert (o['mau'], o['thua'], o['to'], o['dien_tich'], o['loai']['dat_o'], o['bang']) == ('dat_o', '12', '5', '200', ['ONT', 'CLN'], [])
    o = F.form_ocr(_kq([_thua('12', '5', 200.0)]))['o_nhap']
    assert (o['mau'], o['loai']['nn1']) == ('nn1', [])


def test_khong_doc_duoc_thua_lay_dong_nguoi_thua_va_khong_hong():
    o = F.form_ocr(_kq([{}], ngay_ky=_o('ngày lạ')))
    assert o['ngay_don'] is None and o['o_nhap']['mau'] == 'nn1' and (o['o_nhap']['thua'], o['o_nhap']['to']) == ('101', '125')
    trong = F.form_ocr(None)
    assert trong['o_nhap']['ho_ten'] == '' and trong['o_nhap']['mau'] == 'nn1' and trong['ngay_don'] is None


def test_bo_dau_cham_dong_ke_va_cho_khong_doc_duoc():
    kq = _kq([_thua('61', '62', '..................')], ho_ten=_o('.....NGUYỄN VĂN KHƯỞNG', '.....Nguyễn Văn Khưởng'),
             dia_chi_chu=_o('....Thôn Chợ Sa, Cẩm Lý.'), dien_thoai=_o('[không đọc được]'))
    o = F.form_ocr(kq)['o_nhap']
    assert (o['ho_ten'], o['dia_chi'], o['dien_thoai'], o['dien_tich']) == ('Nguyễn Văn Khưởng', 'Thôn Chợ Sa, Cẩm Lý', '', '')
