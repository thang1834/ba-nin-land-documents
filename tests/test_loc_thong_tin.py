"""ui/core/loc_thong_tin.py — lọc văn bản OCR một trang thành "thông tin đưa được vào Excel" cho bảng Văn bản của khung ảnh Rà soát OCR."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'ui'))

from core import loc_thong_tin as L  # noqa: E402


def _o(kq):
    return {(x[1], x[3]) for x in kq if x[0] == 'o'}


def test_gcn_nguoi_thua_cap_giay():
    kq = L.filter_info('CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM\nÔng: NGUYỄN VĂN AN, sinh năm 1960\nCCCD số: 024060001234\n'
               'Địa chỉ thường trú: Thôn Triệu, xã Đan Hội\nThửa đất số: 125; Tờ bản đồ số: 12\nDiện tích: 1.410 m²\n'
               'Số vào sổ cấp GCN: CH 01234\nCH 123456', None, 'gcn')
    o = _o(kq)
    assert {('H', 'NGUYỄN VĂN AN'), ('J', '1960'), ('I', '024060001234'), ('L', 'Thôn Triệu, xã Đan Hội'), ('U', '125'), ('T', '12'),
            ('E', 'CH 01234'), ('C', 'CH 123456'), ('', '1410')} <= o
    assert not any('CONG HOA' in L.fold_upper(str(x)) for x in kq)                       # câu in sẵn bị bỏ


def test_the_cccd():
    kq = L.filter_info('CĂN CƯỚC CÔNG DÂN\nSố / No.: 024060001234\nHọ và tên / Full name:\nNGUYỄN THỊ BÌNH\n'
               'Ngày sinh / Date of birth: 05/03/1972\nGiới tính / Sex: Nữ', None, 'gt')
    assert {('I', '024060001234'), ('H', 'NGUYỄN THỊ BÌNH'), ('J', '05/03/1972'), ('K', 'Nữ')} <= _o(kq)


def test_doc_lai_dong_viet_tay_dat_sao_va_len_dau():
    kq = L.filter_info('Ông: TRẦN VĂN CƯỜNG', 'Số vào sổ cấp GCN: 00541', 'gcn')
    assert kq[0][:4] == ['o', 'E', 'Số vào sổ', '00541'] and kq[0][4] == 1


def test_bang_nhieu_thua_moi_o_mot_muc():
    kq = L.filter_info('Thửa đất, nhà ở và tài sản khác gắn liền với đất\nTờ bản đồ số | Thửa đất số | Diện tích | Mục đích sử dụng | Thời hạn\n'
               '12 | 125 | 400,0 | ONT | Lâu dài', None, 'gcn')
    bang = [x for x in kq if x[0] == 'b']
    assert bang and ['T · Tờ', '12'] in bang[0][1] and ['AA · Diện tích', '400.0'] in bang[0][1]


def test_van_ban_trong_hoac_la_khong_nem_loi():
    assert L.filter_info('', None, 'gcn') == [] and L.filter_info(None, None, 'gt') == []
    assert isinstance(L.filter_info('|||\n:::\n' + 'x' * 5000, '???', 'gcn'), list)
