"""scripts/don_word.py — hàm điền ba mẫu đơn Word (tách từ Bước 3 khi gỡ Bước 3, 16/11/2026). Dòng Kính gửi / địa danh theo địa bàn và
cả bảng nhiều thửa kiểm ở tests/test_nhap_don.py (qua trang Nhập đơn). Chỉ dữ liệu giả."""

import pytest

from conftest import load_script

DW = load_script('don_word.py')


def test_mac_dinh_chua_chon_dia_ban(monkeypatch):
    """Chưa chọn địa bàn: giữ dòng Kính gửi của mẫu (''), địa danh config.DIA_DANH_KY."""
    import config
    monkeypatch.setattr(config, 'DIA_BAN', None)
    assert DW.kinh_gui_mac_dinh() == '' and DW.dia_danh_mac_dinh() == config.DIA_DANH_KY


@pytest.mark.parametrize('vao, ra', [('100', '100,0'), ('1436.35', '1436,4'), ('1.436,3', '1436,3'), ('150,55', '150,6'),
                                     ('khoảng 100', 'khoảng 100'), ('', '')])
def test_dien_tich_mot_chu_so_thap_phan(vao, ra):
    """Hướng dẫn (6) của mẫu đơn Phụ lục 01: diện tích làm tròn một chữ số thập phân."""
    assert DW.dien_tich_in(vao) == ra


def test_so_ngay_thang_theo_nghi_dinh_30():
    assert (DW.so_ngay(5), DW.so_thang(1), DW.so_thang(2), DW.so_thang(3), DW.so_thang(11)) == ('05', '01', '02', '3', '11')
