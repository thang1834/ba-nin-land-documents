"""ui/core/ra_soat.py (điều hướng theo ID, nhãn mức cảnh báo, thay đổi, khóa widget) và phần đọc JSON hồ sơ của ui/core/images.py."""

import json
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'ui'))

from core import images, ra_soat  # noqa: E402
from ocr import review  # noqa: E402


def _row(_id, **kw):
    r = {c: '' for c, _ in review.DATA_COLUMNS}
    r.update({'_id': _id, '_ma_ho_so': _id.split('#')[0], '_trang_thai': review.STATUS_CHUA, '_ghi_chu_kiem': '',
              '_file_gcn': 'A-GCN.pdf', '_file_gt': 'A-GT.pdf', '_rel': 'Chủ trên GCN', '_phan_loai': 'Đủ C, D, I, J', '_issues': '',
              'C': 'AB 1', 'D': date(2003, 1, 1), 'H': 'A', 'I': '012345678901', 'J': date(1970, 1, 1), 'T': '1', 'U': '2', 'AA': 10.0})
    r.update(kw)
    return r


def test_chi_so_dong_va_dong_ke():
    view = [_row('A#1'), _row('A#2'), _row('B#1')]
    assert ra_soat.chi_so_dong(view, 'A#2') == 1
    assert ra_soat.chi_so_dong(view, 'KHONG', vi_tri_cu=1) == 1        # dòng vừa rời bộ lọc: giữ chỗ → dòng kế trượt vào
    assert ra_soat.chi_so_dong(view, 'KHONG', vi_tri_cu=9) == 2        # kẹp biên
    assert ra_soat.chi_so_dong([], 'A#1') == 0
    assert ra_soat.dong_ke_id(view, 0) == 'A#2' and ra_soat.dong_ke_id(view, 2) is None


def test_nhan_ho_so():
    rows = [_row('A#1'), _row('A#2', _file_gt='', _trang_thai=review.STATUS_DA)]
    assert ra_soat.nhan_ho_so('A', rows) == '🔴 A — 2 dòng · 1/2 đã kiểm'      # chấm = dòng nặng nhất (thiếu GT)
    assert ra_soat.nhan_ho_so('B', [_row('B#1')]).startswith('⚪ B — 1 dòng · 0/1')
    assert ra_soat.nhan_ho_so('A', rows, dang_xem=True) == '👉 🔴 A — 2 dòng · 1/2 đã kiểm'      # hồ sơ đang chọn


def test_tinh_thay_doi():
    row = _row('A#1', E='')
    vals = {'C': 'AB 1', 'E': None, 'H': 'A', 'AA': 10.0, 'D': date(2003, 1, 1)}
    assert ra_soat.tinh_thay_doi(row, vals, review.STATUS_CHUA, '') == {}           # None ≡ '' → không đổi
    vals['C'] = 'AB 2'
    ch = ra_soat.tinh_thay_doi(row, vals, review.STATUS_DA, 'xem ảnh')
    assert ch == {'C': 'AB 2', '_trang_thai': review.STATUS_DA, '_ghi_chu': 'xem ảnh'}


def test_nhan_dong_mau_canh_bao():
    assert ra_soat.nhan_dong(_row('A#1')).startswith('⚪ A#1 — A — Chưa kiểm')
    assert ra_soat.nhan_dong(_row('A#1', _file_gt='')).startswith('🔴')                     # thiếu GT
    assert ra_soat.nhan_dong(_row('A#1', _issues='Cột C đọc mờ | khác')).startswith('🟡')   # chuỗi ' | ' được tách
    assert ra_soat.nhan_dong(_row('A#1', _rel='Chỉ có GT, chưa thấy tên trên GCN')).startswith('🟢')
    assert ra_soat.nhan_dong(_row('A#1', H='')).startswith('🟡 A#1 — (chưa có tên)')


def test_widget_key_va_gia_tri():
    assert ra_soat.widget_key('C', 'A#1', 1700000000.7) == 'C_A#1_1700000000'
    assert ra_soat.gia_tri_widget('D', '') is None and ra_soat.gia_tri_widget('D', date(2003, 1, 1)) == date(2003, 1, 1)
    assert ra_soat.gia_tri_widget('AA', '') is None and ra_soat.gia_tri_widget('AA', '86.3') == 86.3
    assert ra_soat.gia_tri_widget('C', None) == '' and ra_soat.gia_tri_widget('C', 5) == '5'


def test_ho_so_pages_va_jpeg_size(tmp_path):
    from PIL import Image
    (tmp_path / 'ho_so').mkdir()
    (tmp_path / 'ho_so' / 'A_1.json').write_text(json.dumps({'documents': [
        {'file': 'A 1-GCN.pdf', 'pages': [{'page': 1, 'rotation': 90, 'text': 'x', 'text_focus': None}, {'page': 2, 'text': 'y'}]},
        {'file': 'A 1-GT.pdf', 'pages': [{'page': 1, 'rotation': 0, 'text': 'z', 'text_focus': 'ngày 1'}]}]}), encoding='utf-8')
    pg = images.ho_so_pages(images.ho_so_json(tmp_path, 'A 1'))
    assert pg[('A 1-GCN.pdf', 1)] == {'rotation': 90, 'text': 'x', 'text_focus': ''}
    assert pg[('A 1-GCN.pdf', 2)]['rotation'] == 0 and pg[('A 1-GT.pdf', 1)]['text_focus'] == 'ngày 1'
    assert images.page_rotation(tmp_path, 'A 1', 'A 1-GCN.pdf', 1) == 90 and images.page_text(tmp_path, 'A 1', 'A 1-GT.pdf', 1) == 'z'
    assert images.page_rotation(tmp_path, 'KHONG', 'x.pdf', 1) == 0 and images.ho_so_pages(tmp_path / 'khong.json') == {}
    p = tmp_path / 'a.png'
    Image.new('RGB', (60, 40), 'white').save(p)
    data = images.thumb_bytes(p, max_side=30, rotate=90)
    assert images.jpeg_size(data) == (20, 30)        # xoay 90° rồi thu về cạnh dài 30


def test_xep_dong_theo_ma_va_so_thu_tu():
    """Bảng trên kho của phiên nhiều máy: dòng nằm theo thứ tự hồ sơ xong → trang xếp lại theo (Mã, n), dòng tay sau dòng máy."""
    ids = ['HS2#1', 'HS10#1', 'HS1#2', 'HS2#tay1', 'HS1#10', 'HS1#1', 'HS2#2']
    assert [r['_id'] for r in ra_soat.xep_dong([_row(i) for i in ids])] == [
        'HS1#1', 'HS1#2', 'HS1#10', 'HS10#1', 'HS2#1', 'HS2#2', 'HS2#tay1']


def test_ly_do_khong_xoa_giu_dong_may_cuoi_va_dong_cho():
    """Nút 🗑 (02/11/2026): không xóa dòng máy đọc cuối cùng của hồ sơ (Bước 4 OCR lại sẽ thêm lại cả hồ sơ), dòng chờ <Mã>#0, dòng
    không ID; dòng máy đọc còn dòng khác của hồ sơ và dòng thêm tay xóa được."""
    rows = [_row('HS1#1'), _row('HS1#2'), _row('HS1#tay1'), _row('HS2#1'), _row('HS2#tay1'), _row('HS3#0')]
    assert ra_soat.ly_do_khong_xoa(rows, rows[0]) is None and ra_soat.ly_do_khong_xoa(rows, rows[2]) is None
    assert 'dòng máy đọc cuối cùng' in ra_soat.ly_do_khong_xoa(rows, rows[3])     # HS2#tay1 không tính là dòng máy đọc
    assert ra_soat.ly_do_khong_xoa(rows, rows[4]) is None
    assert 'dòng chờ' in ra_soat.ly_do_khong_xoa(rows, rows[5])
    assert 'không có ID' in ra_soat.ly_do_khong_xoa(rows, _row('', _ma_ho_so='HS9'))
    assert 'dòng máy đọc cuối cùng' in ra_soat.ly_do_khong_xoa(rows[1:], rows[1])
